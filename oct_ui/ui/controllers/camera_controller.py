"""Bridges the camera worker thread and the camera panel."""

from __future__ import annotations

import dataclasses

import numpy as np
from PySide6.QtCore import QObject, Signal

from oct_ui.core.models import CameraFrame, CameraInfo, CameraSettings, Roi
from oct_ui.infrastructure.auto_exposure import auto_exposure_step
from oct_ui.infrastructure.config import AppConfig
from oct_ui.infrastructure.devices.base import CameraDevice
from oct_ui.infrastructure.logging import get_logger
from oct_ui.infrastructure.qt_threads import CameraWorker
from oct_ui.ui.session_state import SessionState
from oct_ui.ui.widgets.camera_panel import CameraPanel

_log = get_logger("camera_ctrl")
_AE_MAX_ITERATIONS = 8


class CameraController(QObject):
    frame_ready = Signal(object)  # CameraFrame (display rate)
    stats_updated = Signal(object)  # dict
    settings_changed = Signal(object)  # CameraSettings (actual values)
    limits_changed = Signal(object)  # {"exposure_range_ms": (lo, hi), "max_fps": float}
    attached_changed = Signal(bool)
    error = Signal(str)  # message key already resolved to text
    failed = Signal(str)  # worker died (connection lost)
    auto_exposure_finished = Signal(float, bool)  # exposure_ms, converged

    def __init__(self, config: AppConfig, session: SessionState, parent: QObject | None = None):
        super().__init__(parent)
        self._cfg = config
        self._session = session
        self._worker: CameraWorker | None = None
        self._camera: CameraDevice | None = None
        self._settings = CameraSettings(
            exposure_ms=config.get("camera.default_exposure_ms", 3.0),
            gain_db=config.get("camera.default_gain_db", 0.0),
        )  # last values reported by the camera
        # What the user asked for last. Edits build on this, never on ``_settings`` (which may
        # still be the reply to an older request), and at most one request is in flight: a
        # burst of edits (arrow keys, shortcuts) collapses to the latest value.
        self._requested = self._settings
        self._sent: CameraSettings | None = None  # request currently being applied
        self._exposure_range = (0.02, 1000.0)
        self._limits: dict = {}
        self._ae_active = False
        self._ae_iteration = 0
        self._ae_expected_ms: float | None = None
        self._panel: CameraPanel | None = None
        self._locked = False

    # ---- state ---------------------------------------------------------------------------
    @property
    def worker(self) -> CameraWorker | None:
        return self._worker

    @property
    def is_attached(self) -> bool:
        return self._worker is not None

    @property
    def settings(self) -> CameraSettings:
        return self._settings

    @property
    def info(self) -> CameraInfo | None:
        return None if self._camera is None else self._camera.info

    @property
    def sensor_size(self) -> tuple[int, int]:
        if self._camera is None:
            return (1280, 1024)
        info = self._camera.info
        return (info.sensor_width, info.sensor_height)

    @property
    def locked(self) -> bool:
        return self._locked

    def set_locked(self, locked: bool) -> None:
        """Manual settings are ignored while a scan uses the camera."""
        self._locked = locked
        self._ae_active = False
        if not locked:  # a scan changed the camera meanwhile: continue from its state
            self._sent = None
            self._requested = self._settings
        if self._panel is not None:
            self._panel.set_locked(locked)

    # ---- lifecycle -----------------------------------------------------------------------
    def attach(self, camera: CameraDevice) -> None:
        self.detach()
        cam_cfg = self._cfg.section("camera")
        worker = CameraWorker(
            camera,
            display_rate_hz=cam_cfg.get("display_rate_hz", 25.0),
            stats_rate_hz=cam_cfg.get("stats_rate_hz", 2.0),
            read_timeout_s=cam_cfg.get("read_timeout_s", 0.2),
            parent=self,
        )
        worker.enable_frame_ack(True)  # at most one display frame queued towards the GUI
        worker.frame_ready.connect(self._on_frame)
        worker.stats_updated.connect(self._on_stats)
        worker.settings_applied.connect(self._on_settings_applied)
        worker.settings_failed.connect(self._on_settings_failed)
        worker.failed.connect(self._on_failed)
        self._camera = camera
        self._worker = worker
        self._sent = None
        self._requested = dataclasses.replace(self._requested, roi=None, frame_rate_fps=None)
        self._flush(force=True)
        worker.start()
        self.attached_changed.emit(True)

    def detach(self) -> None:
        worker, self._worker = self._worker, None
        self._ae_active = False
        self._sent = None
        if worker is not None:
            worker.abort()
            worker.wait(5000)
            worker.deleteLater()
            self.attached_changed.emit(False)

    # ---- settings ------------------------------------------------------------------------
    @property
    def requested_settings(self) -> CameraSettings:
        """The settings asked for last (the camera may still be applying them)."""
        return self._requested

    def apply(self, settings: CameraSettings) -> None:
        if not self._locked:
            self._requested = settings
            self._flush()

    def _flush(self, force: bool = False) -> None:
        """Send the requested settings unless a request is still being applied (``force``:
        also when they equal the last reported ones, e.g. right after connecting)."""
        if self._worker is None or self._locked or self._sent is not None:
            return
        if self._requested == self._settings and not force:
            return
        self._sent = self._requested
        self._worker.apply_settings(self._sent)

    def set_exposure_ms(self, exposure_ms: float) -> None:
        self._ae_active = False
        self.apply(dataclasses.replace(self._requested, exposure_ms=exposure_ms))

    def scale_exposure(self, factor: float) -> None:
        """Exposure x ``factor`` (keyboard shortcuts), coalesced through the camera panel."""
        if self._worker is None or self._locked:
            return
        if self._panel is not None:
            self._panel.scale_exposure(factor)
        else:
            self.set_exposure_ms(self._settings.exposure_ms * factor)

    def set_gain_db(self, gain_db: float) -> None:
        self.apply(dataclasses.replace(self._requested, gain_db=gain_db))

    def set_frame_rate(self, fps: float | None) -> None:
        self.apply(dataclasses.replace(self._requested, frame_rate_fps=fps))

    def set_roi(self, roi: Roi | None) -> None:
        self.apply(dataclasses.replace(self._requested, roi=roi))

    def apply_selected_roi(self) -> None:
        self.set_roi(self._session.roi)

    def reset_roi(self) -> None:
        self._session.set_roi(None)
        self.set_roi(None)

    # ---- auto exposure -------------------------------------------------------------------
    def start_auto_exposure(self) -> None:
        if self._worker is None or self._locked:
            return
        self._ae_active = True
        self._ae_iteration = 0
        self._ae_expected_ms = self._settings.exposure_ms

    def _auto_exposure_on_frame(self, frame: CameraFrame) -> None:
        if self._ae_expected_ms is None or abs(frame.exposure_ms - self._ae_expected_ms) > 1e-6:
            return  # frame was taken with older settings
        measured = float(np.percentile(frame.image, 99.9))
        target = self._cfg.get("camera.auto_exposure_target", 0.7)
        new_ms, converged = auto_exposure_step(
            frame.exposure_ms, measured, self._exposure_range, target_fraction=target
        )
        self._ae_iteration += 1
        if converged or self._ae_iteration >= _AE_MAX_ITERATIONS:
            self._ae_active = False
            self.auto_exposure_finished.emit(frame.exposure_ms, converged)
            return
        self._ae_expected_ms = None  # wait for settings_applied of the new exposure
        self.apply(dataclasses.replace(self._requested, exposure_ms=new_ms))

    # ---- worker signals (main thread) ----------------------------------------------------
    def _on_frame(self, frame: CameraFrame) -> None:
        try:
            if self._ae_active:
                self._auto_exposure_on_frame(frame)
            self.frame_ready.emit(frame)
        finally:
            if self._worker is not None:
                self._worker.frame_handled()

    def _on_stats(self, stats: dict) -> None:
        self.stats_updated.emit(stats)

    def _on_settings_applied(self, settings: CameraSettings, limits: dict) -> None:
        self._settings = settings
        if "exposure_range_ms" in limits:
            self._exposure_range = limits["exposure_range_ms"]
        self._limits = limits
        self.limits_changed.emit(limits)
        superseded = self._sent is not None and self._requested != self._sent
        self._sent = None
        if superseded and not self._locked:
            # a newer request is waiting: do not show this reply (it would make the fields
            # jump back), the settings of the newer request are reported when it is applied
            self._flush()
            return
        self._requested = settings  # continue from the values the camera really uses
        if self._ae_active:
            self._ae_expected_ms = settings.exposure_ms
        self.settings_changed.emit(settings)

    def _on_settings_failed(self, message: str) -> None:
        self._ae_active = False
        self._sent = None
        self._requested = self._settings  # drop the rejected request
        self.error.emit(self._cfg.message("camera_settings_failed", detail=message))

    def _on_failed(self, message: str) -> None:
        _log.error("camera worker failed: %s", message)
        self.failed.emit(message)

    @property
    def limits(self) -> dict:
        return self._limits

    # ---- panel binding -------------------------------------------------------------------
    def bind_panel(self, panel: CameraPanel) -> None:
        self._panel = panel
        panel.exposure_edited.connect(self.set_exposure_ms)
        panel.gain_edited.connect(self.set_gain_db)
        panel.frame_rate_edited.connect(self.set_frame_rate)
        panel.auto_exposure_requested.connect(self.start_auto_exposure)
        panel.roi_apply_requested.connect(self.apply_selected_roi)
        panel.roi_reset_requested.connect(self.reset_roi)
        self.settings_changed.connect(panel.show_settings)
        self.stats_updated.connect(panel.show_stats)
        self.attached_changed.connect(panel.set_active)
        self.limits_changed.connect(panel.set_limits)
