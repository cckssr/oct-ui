"""Calibrations (sync offset, length scale) and the automatic fringe search against the
simulation bench (real worker threads, mock devices)."""

from __future__ import annotations

import threading
import time

import numpy as np
import pytest
from test_acquisition import SURFACE_UM, Rig

from oct_ui.core.calibration import (
    LASER_WAVELENGTH_NM,
    measure_length_scale,
    strongest_peak_um,
)
from oct_ui.core.fringe_search import FringeSearchParams
from oct_ui.core.models import Calibration, CameraLimits, ScanDirection
from oct_ui.core.pipeline import evaluate, sorted_valid
from oct_ui.core.simulation import world_preset
from oct_ui.infrastructure.acquisition import EngineConfig, ScanError
from oct_ui.infrastructure.calibration import (
    load_calibration,
    run_length_calibration,
    run_sync_calibration,
    save_calibration,
)
from oct_ui.infrastructure.config import load_config
from oct_ui.infrastructure.storage import read_measurement

SCALE_ERROR = 1.003
ENGINE = {"positioning_velocity_um_s": 100_000.0}
FAST_SEARCH = FringeSearchParams(fps_cap=2000.0, fine_step_um=0.1, fine_half_range_um=10.0)


@pytest.fixture(scope="module")
def rig(qapp):
    r = Rig()
    r.home()
    yield r
    r.close()


@pytest.fixture(scope="module")
def laser_rig(qapp):
    """Alignment-laser world with a deliberate 0.3 % stage scale error."""
    r = Rig({"world": world_preset("laser_633"), "stage_scale": SCALE_ERROR})
    r.home()
    yield r
    r.close()


def _move(rig, z_um: float) -> None:
    rig.sw.set_velocity(100_000.0).result(timeout=5)
    rig.sw.move_to(z_um).result(timeout=5)
    deadline = time.time() + 5
    while rig.stage.status().is_moving and time.time() < deadline:
        time.sleep(0.01)
    time.sleep(0.15)  # let the polled status catch up


# ---- sync offset ------------------------------------------------------------------------
def test_sync_calibration_forward_backward_removes_the_direction_difference(rig, tmp_path):
    progress = []
    result = run_sync_calibration(
        rig.cw,
        rig.sw,
        EngineConfig(**ENGINE),
        rig.settings(),
        CameraLimits(),
        tmp_path,
        progress=lambda *a: progress.append(a),
    )
    assert result is not None
    assert result.forward.settings.direction is ScanDirection.FORWARD
    assert result.backward.settings.direction is ScanDirection.BACKWARD
    assert (
        abs(result.sync.z_fwd_um - SURFACE_UM) < 0.5
        and abs(result.sync.z_bwd_um - SURFACE_UM) < 0.5
    )
    assert -2e6 < result.offset_ns < 0  # frames are stamped ~1 ms too late
    assert abs(result.sync.z_fwd_um - result.sync.z_bwd_um) > 0.15
    assert (tmp_path / "calibration").is_dir()
    assert [p[0] for p in progress] == sorted(p[0] for p in progress)  # one continuous bar
    assert progress[-1][0] > 0.9

    # the proposed offset makes the two directions agree (recomputed from the files)
    def peak(m):
        return strongest_peak_um(*sorted_valid(m))

    fwd = evaluate(read_measurement(result.forward.path), sync_offset_ns=result.offset_ns)
    bwd = evaluate(read_measurement(result.backward.path), sync_offset_ns=result.offset_ns)
    assert abs(peak(fwd) - peak(bwd)) < 0.05


def test_sync_calibration_is_abortable(rig, tmp_path):
    cancel = threading.Event()
    cancel.set()
    result = run_sync_calibration(
        rig.cw, rig.sw, EngineConfig(**ENGINE), rig.settings(), CameraLimits(), tmp_path, cancel
    )
    assert result is None
    assert not rig.stage.status().is_moving


# ---- length scale -----------------------------------------------------------------------
@pytest.fixture(scope="module")
def length_result(laser_rig, tmp_path_factory):
    settings = laser_rig.settings(start_um=11_950.0, end_um=12_050.0, step_nm=60.0, exposure_ms=0.1)
    return run_length_calibration(
        laser_rig.cw,
        laser_rig.sw,
        EngineConfig(**ENGINE),
        settings,
        CameraLimits(),
        tmp_path_factory.mktemp("length"),
    )


def test_length_scale_error_is_recovered_within_005_percent(length_result):
    length = length_result.length
    assert abs(length.scale - SCALE_ERROR) < 5e-4
    period_nm = LASER_WAVELENGTH_NM / 2.0
    assert length.expected_period_nm == pytest.approx(period_nm)
    assert length.period_nm == pytest.approx(period_nm / SCALE_ERROR, rel=5e-4)
    assert length.n_fringes > 300 and length.span_um == pytest.approx(100.0, abs=3.0)
    # uniformity along the travel: the stage has no real velocity error, only ripple/noise
    assert len(length.local_z_um) >= 10 and length.uniformity_rel < 0.01
    assert not length_result.measurement.aborted


def test_applying_the_scale_restores_the_nominal_fringe_period(length_result):
    scale = length_result.length.scale
    m = read_measurement(length_result.measurement.path)
    corrected = evaluate(m, length_scale=scale)
    z, y = sorted_valid(corrected, "signal")
    again = measure_length_scale(z, y)
    assert abs(again.scale - 1.0) < 5e-4
    assert corrected.attrs["length_scale"] == scale
    # the reference (scan start) stays, displacements are scaled
    raw = evaluate(m)
    start = m.settings.start_um
    ok = corrected.valid & raw.valid
    np.testing.assert_allclose(
        corrected.z_um[ok] - start, scale * (raw.z_um[ok] - start), rtol=0, atol=1e-9
    )


def test_calibration_is_recorded_in_the_measurement_and_applied(rig, tmp_path):
    cal = Calibration(-0.9e6, 1.002, "2026-10-26T10:00:00+02:00", "2026-10-26T11:00:00+02:00")
    cfg = {
        **ENGINE,
        "sync_offset_ns": cal.sync_offset_ns,
        "length_scale": cal.length_scale,
        "calibrations": cal.to_dict(),
    }
    m = rig.scan(tmp_path, config=cfg)
    stored = read_measurement(m.path)
    assert stored.attrs["calibrations"]["length_scale"] == 1.002
    assert stored.attrs["calibrations"]["date"] == "2026-10-26T11:00:00+02:00"
    assert stored.attrs["sync_offset_ns"] == -0.9e6 and stored.attrs["length_scale"] == 1.002
    plain = evaluate(stored, sync_offset_ns=-0.9e6)
    start = m.settings.start_um
    ok = plain.valid & m.valid
    np.testing.assert_allclose(m.z_um[ok] - start, 1.002 * (plain.z_um[ok] - start), atol=1e-9)
    assert abs(sorted_valid(m)[0][np.argmax(sorted_valid(m)[1])] - SURFACE_UM) < 0.5


def test_calibration_file_is_loaded_on_top_of_the_config(tmp_path):
    config = load_config(overrides={"calibration": {"sync_offset_ns": -1.0, "date": "2025-01-01"}})
    assert load_calibration(config, tmp_path / "none.json").sync_offset_ns == -1.0
    path = tmp_path / "sub" / "calibration.json"
    save_calibration(path, Calibration(-2e5, 1.0021, "2026-10-26", "2026-10-27"))
    loaded = load_calibration(config, path)
    assert loaded == Calibration(-2e5, 1.0021, "2026-10-26", "2026-10-27")
    path.write_text("{broken", encoding="utf-8")
    assert load_calibration(config, path).sync_offset_ns == -1.0  # falls back to the config


# ---- fringe search ----------------------------------------------------------------------
def test_fringe_search_finds_the_glass_surface_300_um_away(rig):
    _move(rig, SURFACE_UM - 300.0)
    reports = []
    result = rig.engine(**ENGINE).fringe_search(
        (640, 512), 400.0, progress=lambda *a: reports.append(a), params=FAST_SEARCH
    )
    assert result.found and not result.aborted
    assert abs(result.position_um - SURFACE_UM) < 0.3
    assert result.plan.contrast_factor > 0.5 and result.plan.exposure_ms < 1.0
    assert result.coarse.found and result.fine is not None and result.fine.found
    assert abs(result.fine.position_um - result.coarse.position_um) < 3.0
    assert result.plan.fps == 2000.0
    assert result.start_um == pytest.approx(SURFACE_UM - 300.0, abs=0.1)
    # stage ends at the maximum, live mode is restored
    deadline = time.time() + 3
    while rig.stage.status().is_moving and time.time() < deadline:
        time.sleep(0.02)
    assert abs(rig.stage.status().position_um - result.position_um) < 0.1
    phases = [r[3] for r in reports]
    assert phases[0] == "positioning" and "search_coarse" in phases and "search_fine" in phases
    assert [r[0] for r in reports] == sorted(r[0] for r in reports) and reports[-1][0] == 1.0
    time.sleep(0.2)
    s = rig.camera.settings
    assert (s.roi.width, s.roi.height) == (1280, 1024) and s.frame_rate_fps is None


def test_fringe_search_rejects_a_pixel_outside_the_sensor(rig):
    with pytest.raises(ScanError) as exc:
        rig.engine(**ENGINE).fringe_search((5000, 512), 100.0)
    assert exc.value.key == "scan_invalid_plan"
