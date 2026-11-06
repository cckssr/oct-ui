"""Calibrations (CONCEPT 4.4): sync offset and length scale. Runs the measurements through the
scan controller (controls locked, abortable), keeps the *pending* result and applies it on
request to the session's active calibration (persisted in the user-level file)."""

from __future__ import annotations

import dataclasses

from PySide6.QtCore import QObject, Signal

from oct_ui.core.calibration import LASER_WAVELENGTH_NM
from oct_ui.core.models import Calibration, CorrelationMethod, ScanMode, ScanSettings
from oct_ui.core.scan_planning import plan_scan
from oct_ui.infrastructure.calibration import (
    LengthCalibrationResult,
    SyncCalibrationResult,
    now_iso,
    run_length_calibration,
    run_sync_calibration,
)
from oct_ui.infrastructure.config import AppConfig
from oct_ui.ui.controllers.connection_controller import ConnectionController
from oct_ui.ui.controllers.scan_controller import CALIBRATING, ScanController
from oct_ui.ui.session_state import SessionState


class CalibrationController(QObject):
    sync_finished = Signal(object)  # SyncCalibrationResult
    length_finished = Signal(object)  # LengthCalibrationResult
    aborted = Signal()
    failed = Signal(str, str)  # message key, detail
    applied = Signal(object)  # the new active Calibration

    def __init__(
        self,
        config: AppConfig,
        session: SessionState,
        scan: ScanController,
        connection: ConnectionController,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._cfg = config
        self._session = session
        self._scan = scan
        self._connection = connection
        self.pending_sync: SyncCalibrationResult | None = None
        self.pending_length: LengthCalibrationResult | None = None
        scan.job_failed.connect(self._on_job_failed)

    @property
    def calibration(self) -> Calibration:
        return self._session.calibration

    @property
    def wavelength_nm(self) -> float:
        return float(self._cfg.get("calibration.laser_wavelength_nm", LASER_WAVELENGTH_NM))

    # ---- measurements --------------------------------------------------------------------
    def _a_scan_settings(self, **changes: object) -> ScanSettings:
        return dataclasses.replace(
            self._scan.settings(),
            mode=ScanMode.A_SCAN,
            method=CorrelationMethod.TIMESTAMP,
            **changes,  # type: ignore[arg-type]
        )

    def _check(self, settings: ScanSettings) -> bool:
        plan = plan_scan(settings, self._scan.camera_limits(), self._scan.travel_max_um())
        if plan.errors:
            self._session.message.emit("warning", self._cfg.message(plan.errors[0]))
            return False
        return True

    def start_sync(self) -> bool:
        """Forward and backward A-scan over the range of the scan panel."""
        settings = self._a_scan_settings()
        if not self._check(settings):
            return False
        cam, stg = self._scan.workers()
        cfg, limits, data_dir = (
            self._scan.engine_config(),
            self._scan.camera_limits(),
            self._session.data_dir,
        )
        self.pending_sync = None

        def job(cancel, report):
            return run_sync_calibration(cam, stg, cfg, settings, limits, data_dir, cancel, report)

        return self._scan.run_exclusive(CALIBRATING, job, self._on_sync_done)

    def start_length(self, start_um: float, end_um: float, step_nm: float) -> bool:
        """Laser A-scan over ``[start_um, end_um]`` (exposure and pixel from the scan panel)."""
        settings = self._a_scan_settings(
            start_um=start_um,
            end_um=end_um,
            step_nm=step_nm,
            center_wavelength_nm=self.wavelength_nm,
        )
        if not self._check(settings):
            return False
        cam, stg = self._scan.workers()
        cfg, limits, data_dir = (
            self._scan.engine_config(),
            self._scan.camera_limits(),
            self._session.data_dir,
        )
        wavelength = self.wavelength_nm
        self.pending_length = None

        def job(cancel, report):
            return run_length_calibration(
                cam, stg, cfg, settings, limits, data_dir, wavelength, 10.0, cancel, report
            )

        return self._scan.run_exclusive(CALIBRATING, job, self._on_length_done)

    def abort(self) -> None:
        if self._scan.state == CALIBRATING:
            self._scan.abort()

    def _on_sync_done(self, result: SyncCalibrationResult | None) -> None:
        if result is None:
            self.aborted.emit()
            return
        self.pending_sync = result
        self.sync_finished.emit(result)

    def _on_length_done(self, result: LengthCalibrationResult | None) -> None:
        if result is None:
            self.aborted.emit()
            return
        self.pending_length = result
        self.length_finished.emit(result)

    def _on_job_failed(self, key: str, detail: str) -> None:
        if self._scan.last_job_state == CALIBRATING:
            self.failed.emit(key, detail)

    # ---- applying ------------------------------------------------------------------------
    def apply_sync(self) -> bool:
        """Store the pending sync offset: used by all following timestamp scans."""
        if self.pending_sync is None:
            return False
        cal = dataclasses.replace(
            self.calibration, sync_offset_ns=self.pending_sync.offset_ns, sync_date=now_iso()
        )
        self._apply(cal)
        return True

    def apply_length(self) -> bool:
        """Store the pending length scale: applied to the positions of all following scans."""
        if self.pending_length is None:
            return False
        cal = dataclasses.replace(
            self.calibration, length_scale=self.pending_length.length.scale, length_date=now_iso()
        )
        self._apply(cal)
        return True

    def reset(self) -> None:
        """Back to the nominal calibration (offset 0, scale 1)."""
        self._apply(Calibration(sync_date=now_iso(), length_date=now_iso()))

    def _apply(self, calibration: Calibration) -> None:
        self._session.set_calibration(calibration)
        self._session.message.emit(
            "info",
            self._cfg.message(
                "calibration_applied",
                offset=calibration.sync_offset_ns * 1e-3,
                scale=calibration.length_scale,
            ),
        )
        self.applied.emit(calibration)

    # ---- simulation ----------------------------------------------------------------------
    @property
    def simulated(self) -> bool:
        devices = self._connection.devices
        return devices is not None and devices.simulated

    def set_simulation_world(self, preset: str) -> None:
        """Simulation only: swap the simulated world (e.g. ``"laser_633"``)."""
        devices = self._connection.devices
        if devices is not None and devices.bench is not None:
            devices.bench.set_world_preset(preset)  # type: ignore[attr-defined]
