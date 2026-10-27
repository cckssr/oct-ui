"""JSON-friendly conversion of the settings/plan/quality dataclasses (storage, presets)."""

from __future__ import annotations

import dataclasses
from typing import Any

from oct_ui.core.models import (
    CameraInfo,
    CorrelationMethod,
    EnvelopeMethod,
    FrameQuality,
    ProcessingSettings,
    Roi,
    ScanDirection,
    ScanMode,
    ScanPlan,
    ScanSettings,
    ScanSource,
    StripOrientation,
    TriggerSettings,
)


def _roi_to_list(roi: Roi | None) -> list[int] | None:
    return None if roi is None else [roi.x0, roi.y0, roi.x1, roi.y1]


def _roi_from_list(raw: list[int] | None) -> Roi | None:
    return None if raw is None else Roi(*(int(v) for v in raw))


def settings_to_dict(s: ScanSettings) -> dict[str, Any]:
    return {
        "mode": s.mode.value,
        "method": s.method.value,
        "start_um": s.start_um,
        "end_um": s.end_um,
        "step_nm": s.step_nm,
        "exposure_ms": s.exposure_ms,
        "center_wavelength_nm": s.center_wavelength_nm,
        "direction": s.direction.value,
        "prerun_um": s.prerun_um,
        "pixel": None if s.pixel is None else list(s.pixel),
        "a_scan_roi_size": s.a_scan_roi_size,
        "strip_orientation": s.strip_orientation.value,
        "strip_center": s.strip_center,
        "strip_width": s.strip_width,
        "camera_roi": _roi_to_list(s.camera_roi),
        "save_raw": s.save_raw,
        "a_scan_region_px": s.a_scan_region_px,
        "source": s.source.value,
        "region": _roi_to_list(s.region),
    }


def settings_from_dict(d: dict[str, Any]) -> ScanSettings:
    pixel = d.get("pixel")
    return ScanSettings(
        mode=ScanMode(d["mode"]),
        method=CorrelationMethod(d["method"]),
        start_um=float(d["start_um"]),
        end_um=float(d["end_um"]),
        step_nm=float(d["step_nm"]),
        exposure_ms=float(d["exposure_ms"]),
        center_wavelength_nm=float(d.get("center_wavelength_nm", 600.0)),
        direction=ScanDirection(d.get("direction", "forward")),
        prerun_um=float(d.get("prerun_um", 5.0)),
        pixel=None if pixel is None else (int(pixel[0]), int(pixel[1])),
        a_scan_roi_size=int(d.get("a_scan_roi_size", 16)),
        strip_orientation=StripOrientation(d.get("strip_orientation", "horizontal")),
        strip_center=d.get("strip_center"),
        strip_width=int(d.get("strip_width", 8)),
        camera_roi=_roi_from_list(d.get("camera_roi")),
        save_raw=bool(d.get("save_raw", False)),
        a_scan_region_px=int(d.get("a_scan_region_px", 5)),
        source=ScanSource(d.get("source", "default")),
        region=_roi_from_list(d.get("region")),
    )


def trigger_to_dict(t: TriggerSettings | None) -> dict[str, Any] | None:
    return None if t is None else dataclasses.asdict(t)


def trigger_from_dict(d: dict[str, Any] | None) -> TriggerSettings | None:
    return None if d is None else TriggerSettings(**d)


def plan_to_dict(p: ScanPlan) -> dict[str, Any]:
    """All plan fields except the nested settings (stored separately)."""
    return {
        "camera_roi": _roi_to_list(p.camera_roi),
        "velocity_um_s": p.velocity_um_s,
        "frame_rate_fps": p.frame_rate_fps,
        "effective_step_nm": p.effective_step_nm,
        "trigger": trigger_to_dict(p.trigger),
        "n_frames": p.n_frames,
        "duration_s": p.duration_s,
        "raw_bytes": p.raw_bytes,
        "phase_step_deg": p.phase_step_deg,
        "fringe_frequency_hz": p.fringe_frequency_hz,
        "contrast_factor": p.contrast_factor,
        "warnings": list(p.warnings),
        "errors": list(p.errors),
        "region": _roi_to_list(p.region),
    }


def plan_from_dict(d: dict[str, Any], settings: ScanSettings) -> ScanPlan:
    roi = _roi_from_list(d["camera_roi"])
    assert roi is not None
    return ScanPlan(
        settings=settings,
        camera_roi=roi,
        velocity_um_s=float(d["velocity_um_s"]),
        frame_rate_fps=float(d["frame_rate_fps"]),
        effective_step_nm=float(d["effective_step_nm"]),
        trigger=trigger_from_dict(d.get("trigger")),
        n_frames=int(d["n_frames"]),
        duration_s=float(d["duration_s"]),
        raw_bytes=int(d["raw_bytes"]),
        phase_step_deg=float(d["phase_step_deg"]),
        fringe_frequency_hz=float(d["fringe_frequency_hz"]),
        contrast_factor=float(d["contrast_factor"]),
        warnings=tuple(d.get("warnings", ())),
        errors=tuple(d.get("errors", ())),
        region=_roi_from_list(d.get("region")),
    )


def quality_to_dict(q: FrameQuality | None) -> dict[str, Any] | None:
    if q is None:
        return None
    d = dataclasses.asdict(q)
    d["notes"] = list(q.notes)
    return d


def quality_from_dict(d: dict[str, Any] | None) -> FrameQuality | None:
    if d is None:
        return None
    return FrameQuality(
        n_frames=int(d["n_frames"]),
        n_missed=int(d["n_missed"]),
        velocity_mean_um_s=float(d["velocity_mean_um_s"]),
        velocity_ripple_rel=float(d["velocity_ripple_rel"]),
        position_residual_rms_nm=float(d["position_residual_rms_nm"]),
        clock_drift_ppm=float(d.get("clock_drift_ppm", 0.0)),
        notes=tuple(d.get("notes", ())),
    )


def processing_to_dict(p: ProcessingSettings) -> dict[str, Any]:
    d = dataclasses.asdict(p)
    d["envelope_method"] = p.envelope_method.value
    return d


def processing_from_dict(d: dict[str, Any] | None) -> ProcessingSettings:
    if not d:
        return ProcessingSettings()
    base = ProcessingSettings()
    return ProcessingSettings(
        envelope_method=EnvelopeMethod(d.get("envelope_method", base.envelope_method.value)),
        background_window_um=float(d.get("background_window_um", base.background_window_um)),
        lsq_window_um=float(d.get("lsq_window_um", base.lsq_window_um)),
        a_scan_source=str(d.get("a_scan_source", base.a_scan_source)),
        context_um=float(d.get("context_um", base.context_um)),
    )


def camera_info_to_dict(info: CameraInfo) -> dict[str, Any]:
    return dataclasses.asdict(info)
