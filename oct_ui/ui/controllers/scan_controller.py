"""Scan setup, start/abort and the scan worker thread; owns the plan shown in the scan panel."""

from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, Signal

from oct_ui.core.models import (
    CameraLimits,
    CameraSettings,
    CorrelationMethod,
    Measurement,
    ProcessingSettings,
    ScanMode,
    ScanPlan,
    ScanSettings,
    ScanSource,
    StageStatus,
    StripOrientation,
)
from oct_ui.core.scan_planning import plan_scan
from oct_ui.infrastructure import export
from oct_ui.infrastructure.acquisition import (
    EngineConfig,
    ProgressFn,
    ScanEngine,
    TriggerTestResult,
)
from oct_ui.infrastructure.config import AppConfig
from oct_ui.infrastructure.logging import get_logger
from oct_ui.infrastructure.qt_threads import ScanWorker
from oct_ui.ui.controllers.camera_controller import CameraController
from oct_ui.ui.controllers.connection_controller import ConnectionController
from oct_ui.ui.controllers.stage_controller import StageController
from oct_ui.ui.session_state import SessionState
from oct_ui.ui.widgets.scan_panel import ScanInputs, ScanPanel

_log = get_logger("scan_ctrl")
IDLE, SCANNING, TESTING = "idle", "scanning", "testing"
CALIBRATING, SEARCHING = "calibrating", "searching"


class ScanController(QObject):
    """States: ``idle``, ``scanning``, ``testing`` (trigger test), ``calibrating``,
    ``searching`` (automatic fringe search). While not idle the manual camera and stage
    controls are locked; the helpers run their jobs through :meth:`run_exclusive`."""

    plan_changed = Signal(object)  # ScanPlan
    state_changed = Signal(str)
    progress = Signal(float, int, float, str)  # fraction, frames, position_um, phase
    scan_finished = Signal(object)  # Measurement (aborted scans included: ``aborted=True``)
    trigger_test_finished = Signal(object)  # TriggerTestResult
    message = Signal(str, str)  # level, text
    job_failed = Signal(str, str)  # message key and detail of a failed job (after it ended)

    def __init__(
        self,
        config: AppConfig,
        session: SessionState,
        camera: CameraController,
        stage: StageController,
        connection: ConnectionController,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._cfg = config
        self._session = session
        self._camera = camera
        self._stage = stage
        self._connection = connection
        self._panel: ScanPanel | None = None
        self._worker: ScanWorker | None = None
        self._state = IDLE
        self.last_job_state = IDLE  # state of the most recent (possibly finished) job
        self._plan: ScanPlan | None = None
        self._blocker: str | None = None
        self.last_measurement: Measurement | None = None
        session.pixel_changed.connect(self._update_plan)
        session.strip_changed.connect(self._update_plan)
        session.roi_selected.connect(self._update_plan)
        stage.status_updated.connect(self._on_stage_status)
        stage.travel_changed.connect(self._update_plan)
        stage.attached_changed.connect(self._on_attached_changed)
        camera.attached_changed.connect(self._on_attached_changed)
        stage.stop_requested.connect(self._on_stage_stop)

    # ---- state ---------------------------------------------------------------------------
    @property
    def state(self) -> str:
        return self._state

    @property
    def is_busy(self) -> bool:
        return self._state != IDLE

    @property
    def plan(self) -> ScanPlan | None:
        return self._plan

    @property
    def start_blocker(self) -> str | None:
        """Why *Start* is disabled (German text) or ``None`` if a scan can be started."""
        return self._blocker

    @property
    def processing(self) -> ProcessingSettings:
        scan = self._cfg.section("scan")
        envelope = self._inputs().envelope if self._panel is not None else None
        defaults = ProcessingSettings()
        return ProcessingSettings(
            envelope_method=envelope or defaults.envelope_method,
            background_window_um=scan.get("background_window_um", defaults.background_window_um),
            lsq_window_um=scan.get("lsq_window_um", defaults.lsq_window_um),
        )

    def _inputs(self) -> ScanInputs:
        assert self._panel is not None
        return self._panel.inputs()

    # ---- panel binding -------------------------------------------------------------------
    def bind_panel(self, panel: ScanPanel) -> None:
        self._panel = panel
        panel.inputs_changed.connect(self._update_plan)
        panel.start_requested.connect(self.start_scan)
        panel.abort_requested.connect(self.abort)
        panel.take_position_requested.connect(self._take_position)
        panel.trigger_test_requested.connect(self.start_trigger_test)
        # the exposure field and the camera panel show the same value
        panel.exposure_edited.connect(self._camera.set_exposure_ms)
        self._camera.settings_changed.connect(self._on_camera_settings)
        self._camera.limits_changed.connect(self._on_camera_limits)
        self._update_plan()

    def _on_camera_settings(self, settings: CameraSettings) -> None:
        if self._panel is not None and self._panel.show_exposure(settings.exposure_ms):
            self._update_plan()

    def _on_camera_limits(self, limits: dict) -> None:
        if self._panel is not None and "exposure_range_ms" in limits:
            self._panel.set_exposure_range(*limits["exposure_range_ms"])

    def _take_position(self) -> None:
        status = self._stage.status
        if status is not None and self._panel is not None:
            self._panel.set_start_um(status.position_um)

    # ---- presets -------------------------------------------------------------------------
    def save_preset(self, path: Path) -> Path:
        """Write the current scan settings and processing options as a JSON preset."""
        return export.save_preset(path, self.settings(), self.processing)

    def load_preset(self, path: Path) -> None:
        """Apply a JSON preset to the panel (and the pixel / strip of the session)."""
        if self._panel is None:
            return
        settings, processing = export.load_preset(path)
        s = self._session
        if settings.region is not None:
            s.set_roi(settings.region)
        if settings.pixel is not None:
            s.set_pixel(settings.pixel)
        if settings.strip_center is not None:
            s.set_strip(settings.strip_orientation, settings.strip_center, settings.strip_width)
        self._panel.set_inputs(
            ScanInputs(
                mode=settings.mode,
                method=settings.method,
                start_um=settings.sweep_start_um,
                end_um=settings.sweep_end_um,
                step_nm=settings.step_nm,
                exposure_ms=settings.exposure_ms,
                wavelength_nm=settings.center_wavelength_nm,
                prerun_um=settings.prerun_um,
                save_raw=settings.save_raw,
                envelope=processing.envelope_method,
                source=settings.source,
            )
        )
        self._camera.set_exposure_ms(settings.exposure_ms)

    # ---- plan ----------------------------------------------------------------------------
    def settings(self) -> ScanSettings:
        """Scan settings from the panel plus the pixel / strip of the session state."""
        i = self._inputs()
        s, scan = self._session, self._cfg.section("scan")
        start_um, end_um, direction = ScanSettings.bounds_for_sweep(i.start_um, i.end_um)
        return ScanSettings(
            mode=i.mode,
            method=i.method,
            start_um=start_um,
            end_um=end_um,
            step_nm=i.step_nm,
            exposure_ms=i.exposure_ms,
            center_wavelength_nm=i.wavelength_nm,
            direction=direction,
            prerun_um=i.prerun_um,
            pixel=s.pixel,
            a_scan_roi_size=scan.get("a_scan_roi_size", 16),
            strip_orientation=s.strip_orientation,
            strip_center=s.strip_center,
            strip_width=s.strip_width,
            save_raw=i.save_raw,
            a_scan_region_px=scan.get("a_scan_region_px", 5),
            source=i.source,
            region=s.roi,
        )

    def camera_limits(self) -> CameraLimits:
        info = self._camera.info
        return CameraLimits.from_info(info) if info is not None else CameraLimits()

    def _source_text(self) -> str:
        cfg, s = self._cfg, self._session
        inputs = self._inputs()
        if inputs.source is not ScanSource.DEFAULT:
            region = self._plan.region if self._plan is not None else None
            if inputs.source is ScanSource.FULL:
                return cfg.text("scan_panel.source_full")
            if s.roi is None or region is None:
                return cfg.text("scan_panel.source_no_roi")
            return cfg.text(
                "scan_panel.source_roi_format",
                x0=region.x0,
                y0=region.y0,
                w=region.width,
                h=region.height,
            )
        if inputs.mode is ScanMode.A_SCAN:
            if s.pixel is None:
                return cfg.text("scan_panel.source_no_pixel")
            return cfg.text("scan_panel.source_pixel_format", x=s.pixel[0], y=s.pixel[1])
        orientation = cfg.text(
            "scan_panel.orientation_horizontal"
            if s.strip_orientation is StripOrientation.HORIZONTAL
            else "scan_panel.orientation_vertical"
        )
        return cfg.text(
            "scan_panel.source_strip_format",
            orientation=orientation,
            center=s.strip_center if s.strip_center is not None else "–",
            width=s.strip_width,
        )

    def _compute_blocker(self, plan: ScanPlan) -> str | None:
        cfg = self._cfg
        if self.is_busy:
            return cfg.message("scan_running")
        if not (self._camera.is_attached and self._stage.is_attached):
            return cfg.message("scan_not_connected")
        if not self._stage.moves_allowed:
            return cfg.message("scan_not_homed")
        info = self._camera.info
        if (
            plan.settings.method is CorrelationMethod.HW_TRIGGER
            and info is not None
            and not info.supports_hw_trigger
        ):
            return cfg.message("scan_no_hw_trigger")
        if plan.errors:
            return cfg.message(plan.errors[0])
        return None

    def travel_max_um(self) -> float:
        """End of the travel of the connected stage (the configured one if none is)."""
        status = self._stage.status
        return status.max_um if status is not None else self._cfg.get("stage.max_um", 25_000.0)

    def _update_plan(self, *_args: object) -> None:
        panel = self._panel
        if panel is None:
            return
        plan = plan_scan(self.settings(), self.camera_limits(), self.travel_max_um())
        self._plan = plan
        self._blocker = self._compute_blocker(plan)
        messages = [("error", self._cfg.message(k)) for k in plan.errors]
        messages += [("warning", self._cfg.message(k)) for k in plan.warnings]
        panel.show_source(self._source_text())
        panel.show_plan(plan, messages)
        panel.set_start_state(self._blocker is None, self._blocker or "")
        panel.set_trigger_test_enabled(
            not self.is_busy
            and self._camera.is_attached
            and self._stage.moves_allowed
            and bool(self._camera.info and self._camera.info.supports_hw_trigger)
        )
        self.plan_changed.emit(plan)

    def _on_stage_status(self, _status: StageStatus) -> None:
        self._update_plan()

    def _on_attached_changed(self, attached: bool) -> None:
        if not attached and self.is_busy and self._worker is not None:
            self._worker.abort()
        self._update_plan()

    def _on_stage_stop(self) -> None:
        if self.is_busy:
            self.abort()

    # ---- running -------------------------------------------------------------------------
    def engine_config(self) -> EngineConfig:
        """Engine settings incl. the active calibration (which every measurement records)."""
        cfg, calibration = self._cfg, self._session.calibration
        scan = cfg.section("scan")
        devices: dict[str, str] = {}
        ds = self._connection.devices
        if ds is not None:
            devices = {"simulated": str(ds.simulated)}
            if ds.camera.is_open:
                info = ds.camera.info
                devices |= {"camera_model": info.model, "camera_serial": info.serial}
            if ds.stage.is_open:
                devices |= {
                    "stage_serial": str(getattr(ds.stage, "serial", "") or ""),
                    "stage_model": str(ds.stage.model or ""),
                }
        return EngineConfig(
            positioning_velocity_um_s=min(
                scan.get("positioning_velocity_um_s", 2000.0),
                cfg.get("stage.max_velocity_um_s", 2600.0),
            ),
            app_version=str(cfg.get("application.version", "")),
            writer_queue=scan.get("writer_queue_size", 4096),
            flush_interval_s=scan.get("flush_interval_s", 1.0),
            timeout_margin_s=scan.get("timeout_margin_s", 15.0),
            sync_offset_ns=calibration.sync_offset_ns,
            length_scale=calibration.length_scale,
            calibrations=calibration.to_dict(),
            devices=devices,
            lateral_um_per_px=cfg.get("optics.lateral_um_per_px"),
        )

    def _begin(self, state: str, worker: ScanWorker) -> None:
        self._state = state
        self.last_job_state = state
        self._worker = worker
        worker.progress.connect(self._on_progress)
        worker.job_failed.connect(self._on_failed)
        self._camera.set_locked(True)
        self._stage.set_locked(True)
        if self._panel is not None:
            self._panel.set_busy(True)
            self._panel.reset_progress()
        self.state_changed.emit(state)
        self._update_plan()
        worker.start()

    def _end(self) -> None:
        worker, self._worker = self._worker, None
        if worker is not None:
            worker.wait(5000)
            worker.deleteLater()
        self._state = IDLE
        self._camera.set_locked(False)
        self._stage.set_locked(False)
        if self._panel is not None:
            self._panel.set_busy(False)
        self.state_changed.emit(IDLE)
        self._update_plan()

    def start_scan(self) -> None:
        """Start the scan described by the panel (refused with a message if not possible)."""
        self._update_plan()
        if self._blocker is not None or self._plan is None:
            self.message.emit("warning", self._blocker or "")
            return
        cam_worker, stage_worker = self._camera.worker, self._stage.worker
        assert cam_worker is not None and stage_worker is not None
        engine = ScanEngine(cam_worker, stage_worker, self.engine_config())
        plan, processing, data_dir = self._plan, self.processing, self._session.data_dir
        worker = ScanWorker(
            lambda cancel, report: engine.run(plan, processing, data_dir, cancel, report),
            parent=self,
        )
        worker.job_finished.connect(self._on_scan_finished)
        self.message.emit("info", self._cfg.message("scan_started"))
        self._begin(SCANNING, worker)

    def start_trigger_test(self) -> None:
        """Pulse test of the KDC101 -> camera trigger cable (CONCEPT 4.2)."""
        if self.is_busy or self._panel is None:
            return
        cam_worker, stage_worker = self._camera.worker, self._stage.worker
        if cam_worker is None or stage_worker is None or not self._stage.moves_allowed:
            self.message.emit("warning", self._cfg.message("scan_not_homed"))
            return
        test = self._cfg.section("scan").get("trigger_test", {})
        engine = ScanEngine(cam_worker, stage_worker, self.engine_config())
        worker = ScanWorker(
            lambda cancel, report: engine.trigger_test(
                cancel,
                report,
                n_pulses=test.get("pulses", 50),
                step_counts=test.get("step_counts", 3),
                exposure_ms=test.get("exposure_ms", 0.2),
            ),
            parent=self,
        )
        worker.job_finished.connect(self._on_trigger_test_finished)
        self._panel.show_trigger_test("", None)
        self.message.emit("info", self._cfg.message("trigger_test_started"))
        self._begin(TESTING, worker)

    def workers(self) -> tuple[Any, Any]:
        """``(CameraWorker, StageWorker)`` for helpers that build their own engine."""
        cam_worker, stage_worker = self._camera.worker, self._stage.worker
        assert cam_worker is not None and stage_worker is not None
        return cam_worker, stage_worker

    def run_exclusive(
        self,
        state: str,
        job: Callable[[threading.Event, ProgressFn], Any],
        on_finished: Callable[[Any], None],
    ) -> bool:
        """Run ``job(cancel, progress)`` on a worker with the manual controls locked.

        ``on_finished(result)`` is called on the main thread after the controller is idle
        again; failures arrive through ``job_failed``. Returns ``False`` (with a message) if
        another job runs or the devices are not ready.
        """
        if self.is_busy:
            self.message.emit("warning", self._cfg.message("scan_running"))
            return False
        if not (self._camera.is_attached and self._stage.is_attached):
            self.message.emit("warning", self._cfg.message("scan_not_connected"))
            return False
        if not self._stage.moves_allowed:
            self.message.emit("warning", self._cfg.message("scan_not_homed"))
            return False
        worker = ScanWorker(job, parent=self)

        def finished(result: Any) -> None:
            self._end()
            on_finished(result)

        worker.job_finished.connect(finished)
        self._begin(state, worker)
        return True

    def abort(self) -> None:
        if self._worker is not None:
            self._worker.abort()
            if self._panel is not None:
                self._panel.show_status_text(self._cfg.text("scan_panel.phase_aborting"))

    # ---- worker signals (main thread) ----------------------------------------------------
    def _on_progress(self, fraction: float, frames: int, position_um: float, phase: str) -> None:
        if self._panel is not None and not (self._worker and self._worker.aborting):
            text = (
                self._cfg.text("scan_panel.phase_scanning_format", frames=frames)
                if phase == "scanning"
                else self._cfg.text(f"scan_panel.phase_{phase}")
            )
            self._panel.show_progress(fraction, text)
        self.progress.emit(fraction, frames, position_um, phase)

    def _on_scan_finished(self, m: Measurement) -> None:
        self._end()
        self.last_measurement = m
        cfg = self._cfg
        if self._panel is not None:
            self._panel.show_progress(0.0 if m.aborted else 1.0, cfg.text("scan_panel.phase_done"))
        if m.aborted:
            self.message.emit("warning", cfg.message("scan_aborted", path=m.path))
        else:
            self.message.emit("info", cfg.message("scan_finished", path=m.path))
            n_missed = m.quality.n_missed if m.quality is not None else 0
            if n_missed:
                self.message.emit("warning", cfg.message("scan_missed_frames", n=n_missed))
            overruns = int(m.attrs.get("writer_overruns", 0) or 0)
            if overruns:
                self.message.emit("warning", cfg.message("scan_writer_overruns", n=overruns))
        self.scan_finished.emit(m)

    def _on_trigger_test_finished(self, result: TriggerTestResult) -> None:
        self._end()
        key = "trigger_test_ok" if result.ok else "trigger_test_failed"
        text = self._cfg.message(
            key, received=result.received, expected=result.expected, missed=result.missed
        )
        if self._panel is not None:
            self._panel.show_trigger_test(text, result.ok)
            self._panel.show_progress(1.0, self._cfg.text("scan_panel.phase_done"))
        self.message.emit("info" if result.ok else "warning", text)
        self.trigger_test_finished.emit(result)

    def _on_failed(self, key: str, detail: str) -> None:
        self._end()
        text = self._cfg.message(key, detail=detail)
        if self._panel is not None:
            self._panel.show_progress(0.0, text)
        self.message.emit("error", text)
        self.job_failed.emit(key, detail)

    def shutdown(self) -> None:
        """Abort a running job and wait for it (application exit)."""
        worker = self._worker
        if worker is not None:
            worker.abort()
            worker.wait(15_000)
