"""Derive acquisition parameters and sanity checks from user scan settings (CONCEPT 5)."""

from __future__ import annotations

import math

import numpy as np

from oct_ui.core.models import (
    STAGE_NM_PER_COUNT,
    CameraLimits,
    CorrelationMethod,
    Roi,
    ScanDirection,
    ScanMode,
    ScanPlan,
    ScanSettings,
    ScanSource,
    StripOrientation,
    TriggerSettings,
)

TRAVEL_MIN_UM = 0.0
TRAVEL_MAX_UM = 25_000.0  # default; the stage type (MTS25 / MTS50) sets the real value
MAX_VELOCITY_UM_S = 2000.0
MIN_VELOCITY_UM_S = 2.0  # below this the DC servo moves in visible steps
LAMBDA_MIN_NM = 495.0  # FGL495 long-pass edge
CONTRAST_MIN = 0.8
LARGE_DATA_BYTES = 4 * 1024**3
BYTES_PER_PIXEL = 2
TRIGGER_MARGIN = 1.1  # pulse interval >= margin * (exposure + readout)
# Triggered, the frame period of the ROI is only reached with a steady pulse train. The stage
# velocity ripples, and pulses that come closer than the camera needs are dropped (measured on
# a CS165CU1: losses from about 500 Hz at 1.5 ms minimum period).
TRIGGER_ROI_MARGIN = 1.5
PHASE_TARGET_DEG = 90.0
PHASE_TOLERANCE_DEG = 20.0
STEP_QUANTISATION_WARN_REL = 0.05

# Message keys in ScanPlan.errors / ScanPlan.warnings. The UI maps them to German texts
# (config.json "messages").
ERROR_KEYS = (
    "err_empty_range",  # start and end are the same position
    "err_out_of_travel",  # start - prerun or end + prerun outside the stage travel
    "err_step_too_small",  # step below one encoder count
    "err_exposure_too_short",  # exposure below the camera minimum
    "err_missing_pixel",  # A-scan without a picked pixel
    "err_pixel_outside_sensor",  # picked pixel not on the sensor
    "err_missing_strip",  # B-scan without a strip position
    "err_missing_roi",  # source ROI without a marked ROI
    "err_velocity_too_high",  # stage velocity above 2000 um/s
)
WARNING_KEYS = (
    "warn_undersampled",  # step > lambda_min / 4
    "warn_contrast_loss",  # sinc contrast factor < 0.8
    "warn_large_data",  # raw data > 4 GB with raw saving on
    "warn_velocity_too_low",  # velocity < 2 um/s
    "warn_phase_step_not_quarter",  # HW trigger: phase step differs > 20 deg from 90 deg
    "warn_step_quantised",  # HW trigger: step rounded to counts by more than 5 %
)
MESSAGE_KEYS = ERROR_KEYS + WARNING_KEYS


def _snap_axis(lo: int, hi: int, multiple: int, size: int) -> tuple[int, int]:
    """Snap inclusive bounds outward to ``multiple`` and shift into ``[0, size)``."""
    max_extent = max(multiple, size // multiple * multiple)
    start = max(0, lo) // multiple * multiple
    extent = math.ceil((min(hi, size - 1) - start + 1) / multiple) * multiple
    extent = min(max(extent, multiple), max_extent)
    start = min(start, (size - extent) // multiple * multiple)
    return start, start + extent - 1


def snap_roi(roi: Roi, limits: CameraLimits) -> Roi:
    """Smallest camera-legal ROI that contains ``roi`` (clamped to the sensor)."""
    x0, x1 = _snap_axis(roi.x0, roi.x1, limits.roi_width_multiple, limits.sensor_width)
    y0, y1 = _snap_axis(roi.y0, roi.y1, limits.roi_height_multiple, limits.sensor_height)
    return Roi(x0, y0, x1, y1)


def full_roi(limits: CameraLimits) -> Roi:
    return Roi(0, 0, limits.sensor_width - 1, limits.sensor_height - 1)


def effective_region(settings: ScanSettings, limits: CameraLimits) -> tuple[Roi | None, list[str]]:
    """Sensor region the signal is taken from (source ROI / full image), ``None`` for the
    default pixel / strip, plus input errors."""
    if settings.mode is ScanMode.VOLUME or settings.source is ScanSource.DEFAULT:
        return None, []
    if settings.source is ScanSource.FULL:
        return full_roi(limits), []
    region = settings.region
    if region is None:
        return None, ["err_missing_roi"]
    x0, y0 = max(region.x0, 0), max(region.y0, 0)
    x1, y1 = min(region.x1, limits.sensor_width - 1), min(region.y1, limits.sensor_height - 1)
    if x1 < x0 or y1 < y0:
        return None, ["err_missing_roi"]
    return Roi(x0, y0, x1, y1), []


def camera_roi_for_scan(settings: ScanSettings, limits: CameraLimits) -> tuple[Roi, list[str]]:
    """Camera ROI for the scan mode plus input errors that prevent deriving it."""
    region, region_errors = effective_region(settings, limits)
    if region_errors:
        return full_roi(limits), region_errors
    if region is not None:
        return snap_roi(region, limits), []
    if settings.mode is ScanMode.A_SCAN:
        if settings.pixel is None:
            return full_roi(limits), ["err_missing_pixel"]
        px, py = settings.pixel
        if not (0 <= px < limits.sensor_width and 0 <= py < limits.sensor_height):
            return full_roi(limits), ["err_pixel_outside_sensor"]
        size = max(1, settings.a_scan_roi_size)
        x0, y0 = px - size // 2, py - size // 2
        return snap_roi(Roi(x0, y0, x0 + size - 1, y0 + size - 1), limits), []
    if settings.mode is ScanMode.B_SCAN:
        if settings.strip_center is None:
            return full_roi(limits), ["err_missing_strip"]
        width = max(1, settings.strip_width)
        lo = settings.strip_center - width // 2
        hi = lo + width - 1
        if settings.strip_orientation is StripOrientation.HORIZONTAL:
            roi = Roi(0, lo, limits.sensor_width - 1, hi)
        else:
            roi = Roi(lo, 0, hi, limits.sensor_height - 1)
        return snap_roi(roi, limits), []
    roi = settings.camera_roi if settings.camera_roi is not None else full_roi(limits)
    return snap_roi(roi, limits), []


def quantise_step_counts(step_nm: float) -> int:
    """Nearest integer number of encoder counts (at least 1)."""
    return max(1, round(step_nm / STAGE_NM_PER_COUNT))


def frame_period_s(
    exposure_ms: float,
    roi: Roi,
    limits: CameraLimits,
    margin: float = 1.0,
    roi_margin: float = 1.0,
) -> float:
    """Shortest frame period: ``roi_margin`` times the ROI frame-time limit or
    ``margin * (exposure + readout)``."""
    exposure_s = max(exposure_ms, limits.min_exposure_ms) * 1e-3
    exposure_limit_s = margin * (exposure_s + limits.readout_overhead_us * 1e-6)
    return max(exposure_limit_s, roi_margin / limits.max_fps(roi.height))


def contrast_factor(velocity_um_s: float, exposure_ms: float, wavelength_nm: float) -> float:
    """Fringe contrast kept after integrating over the exposure: sinc(2 v T / lambda0)."""
    return float(np.sinc(2.0 * abs(velocity_um_s) * exposure_ms * 1e-3 / (wavelength_nm * 1e-3)))


def phase_step_deg(step_nm: float, wavelength_nm: float) -> float:
    """Interferometric phase advance per frame (double pass: lambda/2 per fringe)."""
    return 720.0 * step_nm / wavelength_nm


def fringe_frequency_hz(velocity_um_s: float, wavelength_nm: float) -> float:
    return 2.0 * abs(velocity_um_s) / (wavelength_nm * 1e-3)


def count_frames(span_um: float, step_nm: float) -> int:
    if span_um <= 0 or step_nm <= 0:
        return 0
    return int(math.floor(span_um * 1e3 / step_nm + 1e-9)) + 1


def _trigger_for(settings: ScanSettings, step_counts: int, n_frames: int) -> TriggerSettings:
    forward = settings.direction is ScanDirection.FORWARD
    return TriggerSettings(
        start_um=settings.sweep_start_um,
        step_counts=step_counts,
        num_pulses=n_frames,
        forward=forward,
    )


def plan_scan(
    settings: ScanSettings, camera_limits: CameraLimits, travel_max_um: float = TRAVEL_MAX_UM
) -> ScanPlan:
    """Derive ROI, velocity, frame rate and checks for ``settings``.

    ``n_frames`` counts the frames between ``start_um`` and ``end_um``; ``duration_s``
    additionally covers the pre-run before and the post-run after the scan range.
    """
    limits = camera_limits
    errors: list[str] = []
    warnings: list[str] = []
    roi, roi_errors = camera_roi_for_scan(settings, limits)
    errors += roi_errors
    region, _ = effective_region(settings, limits)

    exposure_ms = max(settings.exposure_ms, limits.min_exposure_ms)
    if settings.exposure_ms < limits.min_exposure_ms:
        errors.append("err_exposure_too_short")
    if settings.step_nm < STAGE_NM_PER_COUNT:
        errors.append("err_step_too_small")

    hw = settings.method is CorrelationMethod.HW_TRIGGER
    step_nm_req = max(settings.step_nm, STAGE_NM_PER_COUNT)
    step_counts = quantise_step_counts(step_nm_req)
    step_nm = step_counts * STAGE_NM_PER_COUNT if hw else step_nm_req
    period_s = frame_period_s(
        exposure_ms,
        roi,
        limits,
        TRIGGER_MARGIN if hw else 1.0,
        TRIGGER_ROI_MARGIN if hw else 1.0,
    )
    fps = 1.0 / period_s
    velocity_um_s = step_nm * 1e-3 * fps

    span_um = settings.end_um - settings.start_um
    prerun_um = max(settings.prerun_um, 0.0)
    if span_um <= 0:
        errors.append("err_empty_range")
    if settings.start_um - prerun_um < TRAVEL_MIN_UM or settings.end_um + prerun_um > travel_max_um:
        errors.append("err_out_of_travel")
    if velocity_um_s > MAX_VELOCITY_UM_S:
        errors.append("err_velocity_too_high")

    n_frames = count_frames(span_um, step_nm)
    duration_s = max(span_um + 2.0 * prerun_um, 0.0) / velocity_um_s
    raw_bytes = n_frames * roi.width * roi.height * BYTES_PER_PIXEL
    phase_deg = phase_step_deg(step_nm, settings.center_wavelength_nm)
    contrast = contrast_factor(velocity_um_s, exposure_ms, settings.center_wavelength_nm)

    if step_nm > LAMBDA_MIN_NM / 4.0:
        warnings.append("warn_undersampled")
    if contrast < CONTRAST_MIN:
        warnings.append("warn_contrast_loss")
    if settings.save_raw and raw_bytes > LARGE_DATA_BYTES:
        warnings.append("warn_large_data")
    if velocity_um_s < MIN_VELOCITY_UM_S:
        warnings.append("warn_velocity_too_low")
    if hw:
        if abs(phase_deg - PHASE_TARGET_DEG) > PHASE_TOLERANCE_DEG:
            warnings.append("warn_phase_step_not_quarter")
        if abs(step_nm - step_nm_req) > STEP_QUANTISATION_WARN_REL * step_nm_req:
            warnings.append("warn_step_quantised")

    return ScanPlan(
        settings=settings,
        camera_roi=roi,
        velocity_um_s=velocity_um_s,
        frame_rate_fps=fps,
        effective_step_nm=step_nm,
        trigger=_trigger_for(settings, step_counts, n_frames) if hw else None,
        n_frames=n_frames,
        duration_s=duration_s,
        raw_bytes=raw_bytes,
        phase_step_deg=phase_deg,
        fringe_frequency_hz=fringe_frequency_hz(velocity_um_s, settings.center_wavelength_nm),
        contrast_factor=contrast,
        warnings=tuple(warnings),
        errors=tuple(errors),
        region=region,
    )
