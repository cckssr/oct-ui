"""Live-view helpers: fringe-contrast tracking of the picked pixel and the automatic fringe search.

With a small camera ROI around the picked pixel the tracker is fed with *every* camera frame
(through the camera worker's monitor callback, on the camera thread) while the UI updates at
display rate; with a large ROI it falls back to the 25 Hz display frames.
"""

from __future__ import annotations

import time

from PySide6.QtCore import QObject, QTimer, Signal

from oct_ui.core.fringe_search import FringeSearchParams, FringeSearchResult
from oct_ui.core.models import CameraFrame, StageStatus
from oct_ui.infrastructure.acquisition import ScanEngine
from oct_ui.infrastructure.config import AppConfig
from oct_ui.infrastructure.logging import get_logger
from oct_ui.ui.controllers.camera_controller import CameraController
from oct_ui.ui.controllers.fringe_tracker import FringeTracker
from oct_ui.ui.controllers.scan_controller import SEARCHING, ScanController
from oct_ui.ui.controllers.stage_controller import StageController
from oct_ui.ui.session_state import SessionState

_log = get_logger("live_ctrl")


class LiveController(QObject):
    #: (t_rel_s, contrast, z_um) arrays, time relative to now; only the last
    #: ``live.fringe_position_window_s`` seconds
    trace_updated = Signal(object, object, object)
    #: gray value of the picked region (float) and fringe contrast (float or None)
    pixel_value_updated = Signal(object, object)
    search_finished = Signal(object)  # FringeSearchResult
    fast_path_changed = Signal(bool)  # every frame is tracked (small ROI around the pixel)

    def __init__(
        self,
        config: AppConfig,
        session: SessionState,
        camera: CameraController,
        stage: StageController,
        scan: ScanController,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._cfg = config
        live = config.section("live")
        self.tracker = FringeTracker(
            window=live.get("fringe_window_frames", 32),
            history_s=live.get("fringe_history_s", 60.0),
            half_size=live.get("fringe_region_half_size_px", 2),
        )
        self._window_s = live.get("fringe_position_window_s", 15.0)
        self._fast_max_pixels = live.get("fast_roi_max_pixels", 16_384)
        self._trace_interval_s = live.get("fringe_trace_interval_s", 0.01)
        self._session = session
        self._camera = camera
        self._stage = stage
        self._scan = scan
        self._z_um: float | None = None
        self._fast = False
        self.last_search: FringeSearchResult | None = None
        self._timer = QTimer(self)
        self._timer.setInterval(round(1000.0 / live.get("ui_update_hz", 25.0)))
        self._timer.timeout.connect(self._emit_fast_update)
        session.pixel_changed.connect(self._on_pixel_changed)
        camera.frame_ready.connect(self._on_frame)
        camera.settings_changed.connect(self._update_fast_path)
        camera.attached_changed.connect(self._update_fast_path)
        stage.status_updated.connect(self._on_status)
        scan.state_changed.connect(self._update_fast_path)
        session.pixel_changed.connect(self._update_fast_path)

    # ---- tracking ------------------------------------------------------------------------
    @property
    def fast_path(self) -> bool:
        """Whether every camera frame (not only the display frames) feeds the tracker."""
        return self._fast

    def _fast_path_wanted(self) -> bool:
        pixel, roi = self._session.pixel, self._camera.settings.roi
        return (
            self._camera.worker is not None
            and not self._scan.is_busy
            and pixel is not None
            and roi is not None
            and roi.contains(*pixel)
            and roi.width * roi.height <= self._fast_max_pixels
        )

    def _update_fast_path(self, *_args: object) -> None:
        want = self._fast_path_wanted()
        worker = self._camera.worker
        if want == self._fast:
            return
        self._fast = want
        self.tracker.min_interval_s = self._trace_interval_s if want else 0.0
        if worker is not None:
            worker.set_monitor(self._monitor if want else None)
        if want:
            self._timer.start()
        else:
            self._timer.stop()
        self.fast_path_changed.emit(want)

    def _monitor(self, frame: CameraFrame) -> None:
        """Camera thread: feed the tracker with one frame (must stay cheap)."""
        try:
            worker = self._stage.worker
            z = worker.position_at(frame.host_time_ns) if worker is not None else None
            self.tracker.add_frame(
                frame.host_time_ns * 1e-9, frame.image, frame.roi, self._session.pixel, z
            )
        except Exception:
            _log.exception("fringe tracker failed on a frame")

    def _emit_fast_update(self) -> None:
        self.pixel_value_updated.emit(self.tracker.last_value, self.tracker.last_contrast)
        self.trace_updated.emit(*self.tracker.trace(time.perf_counter(), self._window_s))

    def _on_pixel_changed(self, _pixel: object) -> None:
        self.tracker.reset()
        self.trace_updated.emit(*self.tracker.trace(0.0))

    def _on_status(self, status: StageStatus) -> None:
        self._z_um = status.position_um

    def _on_frame(self, frame: CameraFrame) -> None:
        if self._fast:
            return  # the monitor sees all frames
        t = frame.host_time_ns * 1e-9
        worker = self._stage.worker
        z = worker.position_at(frame.host_time_ns) if worker is not None else None
        contrast = self.tracker.add_frame(
            t, frame.image, frame.roi, self._session.pixel, self._z_um if z is None else z
        )
        if self._session.pixel is None:
            return
        self.pixel_value_updated.emit(self.tracker.last_value, contrast)
        if contrast is not None:
            self.trace_updated.emit(*self.tracker.trace(t, self._window_s))

    # ---- automatic fringe search ---------------------------------------------------------
    def search_params(self) -> FringeSearchParams:
        c = self._cfg.section("fringe_search")
        d = FringeSearchParams()
        return FringeSearchParams(
            wavelength_nm=c.get("wavelength_nm", d.wavelength_nm),
            step_um=c.get("step_um", d.step_um),
            fine_step_um=c.get("fine_step_um", d.fine_step_um),
            fine_half_range_um=c.get("fine_half_range_um", d.fine_half_range_um),
            fps_cap=c.get("fps_cap", d.fps_cap),
            min_contrast=c.get("min_contrast", d.min_contrast),
            coarse_window_um=c.get("coarse_window_um", d.coarse_window_um),
            fine_window_um=c.get("fine_window_um", d.fine_window_um),
            min_snr=c.get("min_snr", d.min_snr),
        )

    @property
    def is_searching(self) -> bool:
        return self._scan.state == SEARCHING

    def start_search(self, range_um: float) -> bool:
        """Sweep ``current position +/- range_um`` for the fringes at the picked pixel. The
        manual controls are locked meanwhile; returns ``False`` if it cannot start."""
        cfg, session = self._cfg, self._session
        pixel = session.pixel
        cam, stg = self._camera.worker, self._stage.worker
        if pixel is None:
            session.message.emit("warning", cfg.message("search_no_pixel"))
            return False
        if cam is None or stg is None:
            session.message.emit("warning", cfg.message("scan_not_connected"))
            return False
        scan_cfg = cfg.section("scan")
        engine = ScanEngine(cam, stg, self._scan.engine_config())
        params = self.search_params()
        region, roi_size = scan_cfg.get("a_scan_region_px", 5), scan_cfg.get("a_scan_roi_size", 16)

        def job(cancel, report):
            return engine.fringe_search(pixel, range_um, cancel, report, params, region, roi_size)

        started = self._scan.run_exclusive(SEARCHING, job, self._on_search_finished)
        if started:
            self.tracker.reset()
            self.last_search = None
            session.message.emit("info", cfg.message("search_started", range=range_um))
        return started

    def abort_search(self) -> None:
        if self.is_searching:
            self._scan.abort()

    def _on_search_finished(self, result: FringeSearchResult) -> None:
        cfg = self._cfg
        self.last_search = result
        if result.aborted:
            self._session.message.emit("warning", cfg.message("search_aborted"))
        elif result.found:
            self._session.message.emit(
                "info",
                cfg.message(
                    "search_found",
                    position=result.position_um,
                    delta=result.position_um - result.start_um,
                ),
            )
        else:
            self._session.message.emit("warning", cfg.message("search_not_found"))
        self.search_finished.emit(result)

    def store_zero_mark(self) -> bool:
        """Store the last found fringe position as the mark "Nullpunkt (OPD = 0)"."""
        result = self.last_search
        if result is None or not result.found:
            return False
        name = self._cfg.get("fringe_search.mark_name", "Nullpunkt (OPD = 0)")
        self._session.add_mark(name, result.position_um)
        self._session.message.emit(
            "info", self._cfg.message("search_mark_stored", name=name, position=result.position_um)
        )
        return True
