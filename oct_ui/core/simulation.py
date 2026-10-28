"""Physics of a simulated full-field TD-OCT setup (used by the mock devices and tests).

Model: the sample moves with the stage. Reflector ``k`` is at zero optical path
difference when the stage is at ``z_k(x, y)``; the interference term of a frame
taken at stage position ``z`` is

    2 sqrt(R_ref R_k) * env(z - z_k) * cos(4 pi (z - z_k) / lambda0)

with a Gaussian envelope whose FWHM in stage displacement is the coherence
length. Fringe contrast lost by stage motion during the exposure is applied as
``sinc(2 v T / lambda0)``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np

from oct_ui.core.models import CAMERA_MAX_GRAY, Roi

_FOUR_LN2 = 4.0 * np.log(2.0)
_ENVELOPE_CUTOFF = 6.0  # envelope < 1e-17 beyond this many coherence lengths


@dataclass(frozen=True)
class Reflector:
    """One reflecting interface.

    ``z_um`` is the stage position of zero OPD at the sensor centre; tilts are in
    stage-µm per pixel. ``stripe_period_px`` > 0 modulates the reflectivity with a
    bar pattern along x (crude resolution-target stand-in).
    """

    z_um: float
    reflectivity: float
    tilt_x_um_per_px: float = 0.0
    tilt_y_um_per_px: float = 0.0
    stripe_period_px: float = 0.0
    stripe_contrast: float = 0.0


@dataclass(frozen=True)
class SimulatedWorld:
    reflectors: tuple[Reflector, ...] = field(
        default_factory=lambda: (
            # cover glass, 170 µm, group index 1.55 -> peaks 263.5 µm apart in stage travel
            Reflector(
                z_um=12_000.0,
                reflectivity=0.04,
                tilt_x_um_per_px=0.004,
                stripe_period_px=80.0,
                stripe_contrast=0.6,
            ),
            Reflector(z_um=12_263.5, reflectivity=0.04, tilt_x_um_per_px=0.004),
        )
    )
    reference_reflectivity: float = 0.04
    center_wavelength_nm: float = 600.0
    coherence_length_um: float = 1.5  # envelope FWHM in stage displacement
    sensor_width: int = 1280
    sensor_height: int = 1024
    gray_per_ms: float = 2000.0  # gray value per ms exposure per unit reflectivity (beam centre)
    beam_waist_px: float = 700.0  # 1/e^2 radius of the illumination
    dark_gray: float = 10.0
    read_noise_gray: float = 1.5
    shot_noise_scale: float = 0.3  # gray-value std = scale * sqrt(signal)


def laser_532_world() -> SimulatedWorld:
    """Alignment laser (CPS532-C2): 532 nm, long coherence length, one flat reflector.

    Fringes of period lambda / 2 = 266 nm in stage displacement are visible everywhere
    within about +/- 1 mm of ``z_um`` (envelope FWHM 1 mm).
    """
    return SimulatedWorld(
        reflectors=(Reflector(z_um=12_000.0, reflectivity=0.04),),
        center_wavelength_nm=532.0,
        coherence_length_um=1000.0,
    )


def laser_633_world() -> SimulatedWorld:
    """Alignment laser, 632.8 nm: long coherence length, one flat reflector.

    Fringes of period lambda / 2 = 316.4 nm in stage displacement are visible everywhere
    within about +/- 1 mm of ``z_um`` (envelope FWHM 1 mm).
    """
    return SimulatedWorld(
        reflectors=(Reflector(z_um=12_000.0, reflectivity=0.04),),
        center_wavelength_nm=632.8,
        coherence_length_um=1000.0,
    )


WORLD_PRESETS = {
    "default": SimulatedWorld,
    "laser_532": laser_532_world,
    "laser_633": laser_633_world,
}


def world_preset(name: str) -> SimulatedWorld:
    """Simulated world by preset name: ``"default"`` (LED + cover glass), ``"laser_532"``,
    ``"laser_633"``."""
    try:
        return WORLD_PRESETS[name]()
    except KeyError:
        raise ValueError(f"unknown world preset {name!r}") from None


def _pixel_grid(world: SimulatedWorld, roi: Roi) -> tuple[np.ndarray, np.ndarray]:
    xs = np.arange(roi.x0, roi.x1 + 1, dtype=np.float64) - 0.5 * (world.sensor_width - 1)
    ys = np.arange(roi.y0, roi.y1 + 1, dtype=np.float64) - 0.5 * (world.sensor_height - 1)
    return np.meshgrid(xs, ys)


def interference_intensity(
    world: SimulatedWorld,
    stage_um: float,
    roi: Roi,
    exposure_ms: float = 1.0,
    velocity_um_s: float = 0.0,
) -> np.ndarray:
    """Noise-free relative intensity (units of reflectivity) for one frame."""
    x, y = _pixel_grid(world, roi)
    lam_um = world.center_wavelength_nm * 1e-3
    motion_contrast = float(np.sinc(2.0 * abs(velocity_um_s) * exposure_ms * 1e-3 / lam_um))

    intensity = np.full(x.shape, world.reference_reflectivity, dtype=np.float64)
    for r in world.reflectors:
        refl = np.full(x.shape, r.reflectivity)
        if r.stripe_period_px > 0 and r.stripe_contrast > 0:
            bars = np.sign(np.sin(2.0 * np.pi * x / r.stripe_period_px))
            refl = refl * (1.0 + r.stripe_contrast * 0.5 * (bars - 1.0))
        dz = stage_um - (r.z_um + r.tilt_x_um_per_px * x + r.tilt_y_um_per_px * y)
        envelope = np.exp(-_FOUR_LN2 * dz**2 / world.coherence_length_um**2)
        fringe = np.cos(4.0 * np.pi * dz / lam_um)
        intensity += refl + 2.0 * np.sqrt(world.reference_reflectivity * refl) * (
            envelope * fringe * motion_contrast
        )
    return intensity


@dataclass(frozen=True, eq=False)
class _StaticLayers:
    """Per-(world, roi) quantities that do not depend on the stage position."""

    base_signal: np.ndarray  # float32, gray_per_ms * illumination * DC intensity
    illumination: np.ndarray  # float32
    zero_opd_um: tuple[np.ndarray, ...]  # float64 stage position of zero OPD per pixel
    amplitude: tuple[np.ndarray, ...]  # float32 fringe amplitude per reflector


@lru_cache(maxsize=4)
def _static_layers(world: SimulatedWorld, roi: Roi) -> _StaticLayers:
    x, y = _pixel_grid(world, roi)
    illumination = np.exp(-2.0 * (x**2 + y**2) / world.beam_waist_px**2)
    dc = np.full(x.shape, world.reference_reflectivity)
    zero_opd, amplitude = [], []
    for r in world.reflectors:
        refl = np.full(x.shape, r.reflectivity)
        if r.stripe_period_px > 0 and r.stripe_contrast > 0:
            bars = np.sign(np.sin(2.0 * np.pi * x / r.stripe_period_px))
            refl = refl * (1.0 + r.stripe_contrast * 0.5 * (bars - 1.0))
        dc += refl
        zero_opd.append(r.z_um + r.tilt_x_um_per_px * x + r.tilt_y_um_per_px * y)
        amplitude.append((2.0 * np.sqrt(world.reference_reflectivity * refl)).astype(np.float32))
    return _StaticLayers(
        base_signal=(world.gray_per_ms * illumination * dc).astype(np.float32),
        illumination=illumination.astype(np.float32),
        zero_opd_um=tuple(zero_opd),
        amplitude=tuple(amplitude),
    )


def render_frame(
    world: SimulatedWorld,
    stage_um: float,
    roi: Roi,
    exposure_ms: float,
    velocity_um_s: float = 0.0,
    rng: np.random.Generator | None = None,
) -> np.ndarray:
    """Simulated 10-bit camera image (uint16, shape ``roi.shape``) at a stage position.

    Same model as :func:`interference_intensity`, evaluated in float32 with cached
    per-ROI layers; reflectors whose envelope is negligible are skipped.
    """
    rng = rng if rng is not None else np.random.default_rng()
    layers = _static_layers(world, roi)
    lam_um = world.center_wavelength_nm * 1e-3
    motion = float(np.sinc(2.0 * abs(velocity_um_s) * exposure_ms * 1e-3 / lam_um))
    scale = world.gray_per_ms * exposure_ms
    signal = layers.base_signal * np.float32(exposure_ms)
    for zero_opd, amp in zip(layers.zero_opd_um, layers.amplitude, strict=True):
        dz = stage_um - zero_opd
        if np.min(np.abs(dz)) > _ENVELOPE_CUTOFF * world.coherence_length_um:
            continue
        dz32 = dz.astype(np.float32)
        envelope = np.exp(np.float32(-_FOUR_LN2 / world.coherence_length_um**2) * dz32**2)
        fringe = np.cos(np.float32(4.0 * np.pi / lam_um) * dz32)
        signal += np.float32(scale * motion) * layers.illumination * amp * envelope * fringe
    noise_std = np.sqrt(world.read_noise_gray**2 + world.shot_noise_scale**2 * signal)
    noise = rng.standard_normal(signal.shape, dtype=np.float32)
    gray = world.dark_gray + signal + noise * noise_std
    return np.clip(np.rint(gray), 0, CAMERA_MAX_GRAY).astype(np.uint16)
