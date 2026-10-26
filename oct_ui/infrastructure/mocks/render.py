"""Fast frame rendering for the mock camera: exact for small ROIs, decimated for large ones."""

from __future__ import annotations

import dataclasses

import numpy as np

from oct_ui.core.models import Roi
from oct_ui.core.simulation import SimulatedWorld, render_frame


def _scaled_world(world: SimulatedWorld, d: int) -> SimulatedWorld:
    """World whose pixel ``j`` samples the full-resolution world at the centre of block ``j``.

    With ``x_full = d * x_reduced`` all per-pixel quantities scale accordingly.
    """
    reflectors = tuple(
        dataclasses.replace(
            r,
            tilt_x_um_per_px=r.tilt_x_um_per_px * d,
            tilt_y_um_per_px=r.tilt_y_um_per_px * d,
            stripe_period_px=r.stripe_period_px / d,
        )
        for r in world.reflectors
    )
    return dataclasses.replace(
        world,
        reflectors=reflectors,
        sensor_width=world.sensor_width // d,
        sensor_height=world.sensor_height // d,
        beam_waist_px=world.beam_waist_px / d,
    )


def render_fast(
    world: SimulatedWorld,
    stage_um: float,
    roi: Roi,
    exposure_ms: float,
    velocity_um_s: float,
    rng: np.random.Generator,
    max_pixels: int = 400_000,
) -> np.ndarray:
    """Like ``render_frame`` but renders ROIs above ``max_pixels`` on a decimated grid
    (block centres) and upsamples by pixel replication. Small ROIs are exact."""
    n = roi.width * roi.height
    d = 1
    while n // (d * d) > max_pixels and d < 8:
        d *= 2
    if d == 1 or world.sensor_width % d or world.sensor_height % d:
        return render_frame(world, stage_um, roi, exposure_ms, velocity_um_s, rng)
    bx0, by0 = roi.x0 // d, roi.y0 // d
    bx1, by1 = roi.x1 // d, roi.y1 // d
    small = render_frame(
        _scaled_world(world, d), stage_um, Roi(bx0, by0, bx1, by1), exposure_ms, velocity_um_s, rng
    )
    big = np.repeat(np.repeat(small, d, axis=0), d, axis=1)
    oy, ox = roi.y0 - by0 * d, roi.x0 - bx0 * d
    return np.ascontiguousarray(big[oy : oy + roi.height, ox : ox + roi.width])
