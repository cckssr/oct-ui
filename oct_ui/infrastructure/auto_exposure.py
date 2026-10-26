"""Auto-exposure step: scale the exposure so the brightest pixels reach a target gray level."""

from __future__ import annotations

from oct_ui.core.models import CAMERA_MAX_GRAY


def auto_exposure_step(
    exposure_ms: float,
    measured_gray: float,
    range_ms: tuple[float, float],
    target_fraction: float = 0.7,
    tolerance: float = 0.05,
    max_gray: int = CAMERA_MAX_GRAY,
) -> tuple[float, bool]:
    """Return ``(new_exposure_ms, converged)`` for one measured max-gray value.

    The sensor response is linear in exposure, so the new exposure is the ratio of target to
    measurement. A (nearly) saturated measurement carries no brightness information, so the
    exposure is halved instead.
    """
    target = target_fraction * max_gray
    lo, hi = range_ms
    if abs(measured_gray - target) <= tolerance * max_gray:
        return exposure_ms, True
    if measured_gray >= max_gray - 1:
        factor = 0.5
    else:
        factor = min(max(target / max(measured_gray, 1.0), 0.1), 10.0)
    new = min(max(exposure_ms * factor, lo), hi)
    return new, abs(new - exposure_ms) < 1e-9
