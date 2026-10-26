"""Live-view helpers: fringe-contrast tracking of the picked pixel and the automatic fringe search.

While a pixel is picked the tracker is fed with *every* camera frame through the camera worker's
monitor callback, on the camera thread, where only the few pixels around the pixel are sliced
(the frame is never copied). The GUI thread only sees coalesced updates of the latest tracker
values: one timer at ``live.ui_update_hz`` for the readout and a slower one for the plots
(``live.fringe_plot_hz``), so there is no queue of per-frame signals that could pile up.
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
    tracking_changed = Signal(bool)  # every camera frame feeds the tracker (pixel picked)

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
            min_interval_s=live.get("fringe_trace_interval_s", 0.01),
        )
        self._window_s = live.get("fringe_position_window_s", 15.0)
        self._session = session
        self._camera = camera
        self._stage = stage
        self._scan = scan
        self._z_um: float | None = None
        self._tracking = False
        self._seen_version = -1
        self.last_search: FringeSearchResult | None = None
        ui_hz = live.get("ui_update_hz", 25.0)
        self._plot_every = max(1, round(ui_hz / live.get("fringe_plot_hz", 8.0)))
        self._ticks = 0
        self._timer = QTimer(self)
        self._timer.setInterval(round(1000.0 / ui_hz))
        self._timer.timeout.connect(self._emit_update)
        session.pixel_changed.connect(self._on_pixel_changed)
        camera.settings_changed.connect(self._update_tracking)
        camera.attached_changed.connect(self._update_tracking)
        stage.status_updated.connect(self._on_status)
        scan.state_changed.connect(self._update_tracking)
        session.pixel_changed.connect(self._update_tracking)

    # ---- tracking ------------------------------------------------------------------------
    @property
    def tracking(self) -> bool:
        """Whether every camera frame feeds the tracker (a pixel inside the camera ROI is
        picked, the devices are idle)."""
        return self._tracking

    def _tracking_wanted(self) -> bool:
        pixel, roi = self._session.pixel, self._camera.settings.roi
        return (
            self._camera.worker is not None
            and not self._scan.is_busy
            and pixel is not None
            and roi is not None
            and roi.contains(*pixel)
        )

    def _update_tracking(self, *_args: object) -> None:
        want = self._tracking_wanted()
        worker = self._camera.worker
        if want == self._tracking:
            return
        self._tracking = want
        if worker is not None:
            worker.set_monitor(self._monitor if want else None)
        if want:
            self._ticks = 0
            self._timer.start()
        else:
            self._timer.stop()
        self.tracking_changed.emit(want)

    def _monitor(self, frame: CameraFrame) -> None:
        """Camera thread, every frame: keep this cheap (slice a few pixels, no copies, no
        signals)."""
        pixel = self._session.pixel
        if pixel is None:
            return
        try:
            tracker = self.tracker
            value = tracker.region_mean(frame.image, frame.roi, pixel)
            if value is not None:
                tracker.add_value(frame.host_time_ns * 1e-9, value, self._z_source(frame))
        except Exception:
            _log.exception("fringe tracker failed on a frame")

    def _z_source(self, frame: CameraFrame):
        host_ns = frame.host_time_ns

        def z_at() -> float | None:
            worker = self._stage.worker
            z = worker.position_at(host_ns) if worker is not None else None
            return self._z_um if z is None else z

        return z_at

    def _emit_update(self) -> None:
        """GUI thread, timer: publish the latest readout, the plots at a lower rate."""
        tracker = self.tracker
        if tracker.version == self._seen_version:
            return  # no new frame since the last tick
        self._seen_version = tracker.version
        self.pixel_value_updated.emit(tracker.last_value, tracker.last_contrast)
        self._ticks += 1
        if self._ticks % self._plot_every == 0:
            self.trace_updated.emit(*tracker.trace(time.perf_counter(), self._window_s))

    def _on_pixel_changed(self, _pixel: object) -> None:
        self.tracker.reset()
        self._seen_version = -1
        self.trace_updated.emit(*self.tracker.trace(0.0))

    def _on_status(self, status: StageStatus) -> None:
        self._z_um = status.position_um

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
