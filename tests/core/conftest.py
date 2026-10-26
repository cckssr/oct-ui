from __future__ import annotations

import numpy as np
import pytest
from synth_data import render_frames

from oct_ui.core.models import Roi
from oct_ui.core.processing import envelope_hilbert, reduce_a_scan, remove_background
from oct_ui.core.simulation import SimulatedWorld

STEP_UM = 0.08745  # 3 encoder counts
ROI = Roi(640, 500, 655, 515)  # 16 x 16 on one stripe of reflector 1
PIXEL_IN_ROI = (8, 8)


@pytest.fixture(scope="session")
def world() -> SimulatedWorld:
    return SimulatedWorld()


@pytest.fixture(scope="session")
def a_scan(world):
    """Both reflectors of the default world, ROI-mean interferogram."""
    z = 11_995.0 + np.arange(3150) * STEP_UM
    frames = render_frames(world, z, ROI)
    signal = reduce_a_scan(frames, PIXEL_IN_ROI, region=None)
    return z, remove_background(signal, z, 3.0)


@pytest.fixture(scope="session")
def a_scan_envelope(a_scan, world):
    z, signal = a_scan
    return envelope_hilbert(signal, STEP_UM, world.center_wavelength_nm)
