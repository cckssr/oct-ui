"""Calibration runs (CONCEPT 4.4) on top of the scan engine, and the user calibration file.

Both runs execute ordinary A-scans with the timestamp method through :class:`ScanEngine`
(without any stored calibration applied, so the raw behaviour is measured) and evaluate
them with ``core.calibration``. The measurement files go to ``<data_dir>/calibration``.
The result of a calibration is only *proposed*; the user applies it, and it is then written to
the user-level file (``save_calibration``), which is loaded on top of ``config.json``.
"""

from __future__ import annotations

import dataclasses
import json
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np

from oct_ui.core import calibration as calc
from oct_ui.core.models import (
    Calibration,
    CameraLimits,
    CorrelationMethod,
    Measurement,
    ProcessingSettings,
    ScanDirection,
    ScanSettings,
)
from oct_ui.core.pipeline import sorted_valid
from oct_ui.core.scan_planning import plan_scan
from oct_ui.infrastructure.acquisition import (
    CameraControl,
    EngineConfig,
    ProgressFn,
    ScanEngine,
    ScanError,
    StageControl,
)
from oct_ui.infrastructure.config import AppConfig
from oct_ui.infrastructure.logging import get_logger

_log = get_logger("calibration")
CALIBRATION_DIR = "calibration"


@dataclass(frozen=True)
class SyncCalibrationResult:
    sync: calc.SyncResult
    forward: Measurement
    backward: Measurement
    z_fwd_um: np.ndarray  # envelope traces for display
    env_fwd: np.ndarray
    z_bwd_um: np.ndarray
    env_bwd: np.ndarray

    @property
    def offset_ns(self) -> float:
        return self.sync.offset_ns


@dataclass(frozen=True)
class LengthCalibrationResult:
    length: calc.LengthScaleResult
    measurement: Measurement
    z_um: np.ndarray  # DC-free interferogram for display
    signal: np.ndarray


def _raw_engine(camera: CameraControl, stage: StageControl, cfg: EngineConfig) -> ScanEngine:
    """Engine without calibration: the measurement must not depend on the old values."""
    return ScanEngine(camera, stage, dataclasses.replace(cfg, sync_offset_ns=0.0, length_scale=1.0))


def _scaled(progress: ProgressFn | None, lo: float, hi: float) -> ProgressFn | None:
    if progress is None:
        return None
    return lambda frac, frames, pos, phase: progress(lo + (hi - lo) * frac, frames, pos, phase)


def run_sync_calibration(
    camera: CameraControl,
    stage: StageControl,
    cfg: EngineConfig,
    settings: ScanSettings,
    limits: CameraLimits,
    data_dir: Path,
    cancel: threading.Event | None = None,
    progress: ProgressFn | None = None,
) -> SyncCalibrationResult | None:
    """A-scan forward, then backward over the same range; ``None`` if aborted.

    The strongest envelope peak in both scans gives the timing offset
    (:func:`oct_ui.core.correlation.estimate_sync_offset`).
    """
    cancel = cancel or threading.Event()
    engine = _raw_engine(camera, stage, cfg)
    measurements: list[Measurement] = []
    for i, direction in enumerate((ScanDirection.FORWARD, ScanDirection.BACKWARD)):
        s = dataclasses.replace(settings, method=CorrelationMethod.TIMESTAMP, direction=direction)
        m = engine.run(
            plan_scan(s, limits),
            ProcessingSettings(),
            data_dir / CALIBRATION_DIR,
            cancel,
            _scaled(progress, 0.5 * i, 0.5 * (i + 1)),
        )
        if m.aborted:
            return None
        measurements.append(m)
    fwd, bwd = measurements
    try:
        z_f, e_f = sorted_valid(fwd)
        z_b, e_b = sorted_valid(bwd)
        sync = calc.sync_offset_from_peaks(
            calc.strongest_peak_um(z_f, e_f),
            calc.strongest_peak_um(z_b, e_b),
            fwd.plan.velocity_um_s,
        )
    except ValueError as exc:
        raise ScanError("calibration_no_peak", detail=str(exc)) from exc
    return SyncCalibrationResult(sync, fwd, bwd, z_f, e_f, z_b, e_b)


def run_length_calibration(
    camera: CameraControl,
    stage: StageControl,
    cfg: EngineConfig,
    settings: ScanSettings,
    limits: CameraLimits,
    data_dir: Path,
    wavelength_nm: float = calc.LASER_WAVELENGTH_NM,
    window_um: float = 10.0,
    cancel: threading.Event | None = None,
    progress: ProgressFn | None = None,
) -> LengthCalibrationResult | None:
    """A-scan with the alignment laser and the fringe period from the measured positions;
    ``None`` if aborted. ``settings.center_wavelength_nm`` is set to ``wavelength_nm``."""
    s = dataclasses.replace(
        settings,
        method=CorrelationMethod.TIMESTAMP,
        direction=ScanDirection.FORWARD,
        center_wavelength_nm=wavelength_nm,
    )
    m = _raw_engine(camera, stage, cfg).run(
        plan_scan(s, limits), ProcessingSettings(), data_dir / CALIBRATION_DIR, cancel, progress
    )
    if m.aborted:
        return None
    try:
        z, signal = sorted_valid(m, "signal")
        length = calc.measure_length_scale(z, signal, wavelength_nm, window_um)
    except ValueError as exc:
        raise ScanError("calibration_no_fringes", detail=str(exc)) from exc
    return LengthCalibrationResult(length, m, z, signal)


# ---- user-level calibration file ------------------------------------------------------------
def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def load_calibration(config: AppConfig, path: Path | None) -> Calibration:
    """``config.json`` section ``calibration`` overlaid with the user file (if readable)."""
    data = dict(config.section("calibration"))
    if path is not None and path.exists():
        try:
            data.update(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError) as exc:
            _log.warning("cannot read calibration from %s: %s", path, exc)
    return Calibration.from_dict(data)


def save_calibration(path: Path, calibration: Calibration) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(calibration.to_dict(), indent=1), encoding="utf-8")
