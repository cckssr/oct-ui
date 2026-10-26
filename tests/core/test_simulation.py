from __future__ import annotations

import time

import numpy as np

from oct_ui.core.models import Roi
from oct_ui.core.simulation import SimulatedWorld, interference_intensity, render_frame


def test_render_frame_matches_reference_model():
    world = SimulatedWorld(read_noise_gray=0.0, shot_noise_scale=0.0)
    roi = Roi(600, 500, 700, 520)
    xs = np.arange(roi.x0, roi.x1 + 1) - 0.5 * (world.sensor_width - 1)
    ys = np.arange(roi.y0, roi.y1 + 1) - 0.5 * (world.sensor_height - 1)
    illumination = np.exp(-2.0 * (xs[None, :] ** 2 + ys[:, None] ** 2) / world.beam_waist_px**2)
    for z in (11_990.0, 12_000.2, 12_263.7):
        intensity = interference_intensity(world, z, roi, 1.0, 5.0)
        reference = world.dark_gray + world.gray_per_ms * illumination * intensity
        frame = render_frame(world, z, roi, 1.0, 5.0)
        assert frame.dtype == np.uint16 and frame.shape == roi.shape
        assert np.abs(frame - np.clip(np.rint(reference), 0, 1023)).max() <= 1


def test_full_frame_render_is_fast():
    world, roi = SimulatedWorld(), Roi(0, 0, 1279, 1023)
    rng = np.random.default_rng(0)
    render_frame(world, 12_000.0, roi, 1.0, 0.0, rng)  # fills the layer cache
    start = time.perf_counter()
    render_frame(world, 12_000.1, roi, 1.0, 0.0, rng)
    assert time.perf_counter() - start < 0.25
