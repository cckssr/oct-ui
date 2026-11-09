"""Full scans against the simulation bench (real worker threads, mock devices)."""

from __future__ import annotations

import dataclasses
import threading
import time
from collections import deque

import h5py
import numpy as np
import pytest

from oct_ui.core.models import (
    CameraLimits,
    CorrelationMethod,
    ProcessingSettings,
    Roi,
    ScanDirection,
    ScanMode,
    ScanSettings,
    ScanSource,
    StripOrientation,
)
from oct_ui.core.pipeline import evaluate, sorted_valid
from oct_ui.core.scan_planning import plan_scan
from oct_ui.infrastructure.acquisition import EngineConfig, ScanEngine, ScanError
from oct_ui.infrastructure.mocks import SimulationBench
from oct_ui.infrastructure.qt_threads import CameraWorker, StageWorker
from oct_ui.infrastructure.storage import read_measurement

START_UM, END_UM = 11_995.0, 12_005.0
SURFACE_UM = 12_000.0  # first reflector of the default simulated world
TILT_UM_PER_PX = 0.004


class ArchivingTruth(deque):
    """MockCamera.truth that survives the camera restart after the scan."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.archive: list[list[tuple[int, int, float]]] = []

    def clear(self):
        self.archive.append(list(self))
        super().clear()


class Rig:
    def __init__(self, bench_kwargs=None, **camera_kwargs):
        self.bench = SimulationBench(
            **(bench_kwargs or {}),
            seed=5,
            stage_kwargs={
                "home_duration_s": 0.1,
                "accel_um_s2": 1e6,
                "max_velocity_um_s": 100_000.0,
            },
            camera_kwargs=camera_kwargs,
        )
        self.camera = self.bench.make_camera()
        self.camera.truth = ArchivingTruth(maxlen=200_000)
        self.stage = self.bench.make_stage()
        self.camera.open()
        self.stage.open()
        self.cw = CameraWorker(self.camera, display_rate_hz=20.0)
        self.sw = StageWorker(self.stage, poll_idle_s=0.02, poll_moving_s=0.01)
        self.cw.start()
        self.sw.start()

    def home(self) -> None:
        self.sw.home().result(timeout=5)
        deadline = time.time() + 5
        while not (self.sw.last_status and self.sw.last_status.is_homed):
            assert time.time() < deadline, "homing timed out"
            time.sleep(0.02)

    def engine(self, **config) -> ScanEngine:
        cfg = {"positioning_velocity_um_s": 100_000.0, **config}
        return ScanEngine(self.cw, self.sw, EngineConfig(**cfg))

    def settings(self, mode=ScanMode.A_SCAN, method=CorrelationMethod.TIMESTAMP, **kw):
        base = {
            "start_um": START_UM,
            "end_um": END_UM,
            "step_nm": 87.45,
            "exposure_ms": 0.5,
            "pixel": (640, 512),
            "strip_center": 512,
            "strip_width": 8,
            "prerun_um": 4.0,
        }
        return ScanSettings(mode, method, **{**base, **kw})

    def plan(self, **kw):
        return plan_scan(self.settings(**kw), CameraLimits())

    def scan(self, tmp_path, cancel=None, progress=None, config=None, **kw):
        engine = self.engine(**(config or {}))
        return engine.run(self.plan(**kw), ProcessingSettings(), tmp_path, cancel, progress)

    def truth_of_last_scan(self) -> dict[int, float]:
        """Exposure-centre stage position by frame_count of the most recent scan."""
        return {count: z for count, _t, z in self.camera.truth.archive[-1]}

    def z_error_um(self, m) -> np.ndarray:
        truth = self.truth_of_last_scan()
        z_true = np.array([truth.get(int(c), np.nan) for c in m.frame_count])
        return (m.z_um - z_true)[m.valid & np.isfinite(z_true)]

    def close(self) -> None:
        for w in (self.cw, self.sw):
            w.abort()
            w.wait(3000)
        self.camera.close()
        self.stage.close()


@pytest.fixture(scope="module")
def rig(qapp):
    r = Rig()
    r.home()
    yield r
    r.close()


@pytest.fixture(scope="module")
def a_scans(rig, tmp_path_factory):
    """One forward A-scan per correlation method with its position error vs ground truth."""
    out = {}
    for method in CorrelationMethod:
        m = rig.scan(tmp_path_factory.mktemp(method.value), method=method)
        out[method] = (m, rig.z_error_um(m))
    return out


def _stats_nm(err_um: np.ndarray) -> tuple[float, float]:
    return float(np.mean(err_um) * 1e3), float(np.std(err_um) * 1e3)


@pytest.mark.parametrize("method", list(CorrelationMethod))
def test_a_scan_envelope_peak_at_glass_surface(a_scans, method):
    m, _ = a_scans[method]
    z, env = sorted_valid(m)
    # the nominal start index depends on frame latency (CPU load), so it gets a wide margin
    tolerance = 3.0 if method is CorrelationMethod.NOMINAL else 0.5
    assert abs(z[np.argmax(env)] - SURFACE_UM) < tolerance
    assert env.max() > 20  # fringe amplitude in gray values
    assert not m.aborted and m.method_used is method
    expected = m.plan.n_frames
    assert abs(int(m.valid.sum()) - expected) <= max(3, 0.04 * expected)
    if method is not CorrelationMethod.HW_TRIGGER:  # only free-running cameras see the pre-run
        assert m.n_frames > expected  # pre-/post-run frames are kept, flagged by ``valid``
    assert (m.z_um[m.valid] >= START_UM - 0.05).all() and (m.z_um[m.valid] <= END_UM + 0.05).all()


def test_hw_trigger_positions_are_exact_up_to_exposure_offset(a_scans):
    m, err = a_scans[CorrelationMethod.HW_TRIGGER]
    bias_nm, std_nm = _stats_nm(err)
    assert m.n_frames == m.plan.n_frames and m.valid.all()
    assert m.quality.n_missed == 0 and "missed_triggers" not in " ".join(m.quality.notes)
    # z_i = start + i*step is the position at the trigger (exposure start); the correlation
    # moves it to the exposure centre, only the trigger latency (~3 nm) is left
    assert std_nm < 3.0
    assert abs(bias_nm) < 10.0
    assert m.attrs["correlation_extras"]["exposure_shift_nm"] > 20.0
    assert np.allclose(np.diff(m.z_um), m.plan.effective_step_nm * 1e-3)
    assert m.plan.effective_step_nm == pytest.approx(87.45, abs=0.05)  # 3 encoder counts


def test_timestamp_beats_nominal_and_hw_beats_both(a_scans):
    stats = {meth: _stats_nm(err) for meth, (_m, err) in a_scans.items()}
    ts_bias, ts_std = stats[CorrelationMethod.TIMESTAMP]
    nom_bias, nom_std = stats[CorrelationMethod.NOMINAL]
    hw_bias, hw_std = stats[CorrelationMethod.HW_TRIGGER]
    # velocity ripple (2 % at 7 Hz) is invisible to the nominal method, not to the others
    assert ts_std < 25.0 and nom_std > 3.0 * ts_std
    assert hw_std < ts_std
    # constant offsets (frame latency, calibratable) stay small in all methods
    assert abs(ts_bias) < 300.0 and abs(nom_bias) < 3000.0
    print(
        "position error vs truth (bias / std in nm):",
        {k.value: (round(b), round(s, 1)) for k, (b, s) in stats.items()},
    )


def test_sync_offset_calibration_with_forward_and_backward_scan(rig, a_scans, tmp_path):
    """CONCEPT 4.4: the same feature forward/backward gives the timing offset; recomputing
    the stored scans with it removes the constant latency bias."""
    from oct_ui.core.analysis import detect_peaks
    from oct_ui.core.correlation import estimate_sync_offset

    fwd, _ = a_scans[CorrelationMethod.TIMESTAMP]
    bwd = rig.scan(tmp_path, direction=ScanDirection.BACKWARD)
    err_bwd = rig.z_error_um(bwd)
    assert np.mean(err_bwd) < 0 < np.mean(a_scans[CorrelationMethod.TIMESTAMP][1])  # opposite signs

    def peak(m):
        z, env = sorted_valid(m)
        return detect_peaks(z, env, 20.0)[0].position_um

    offset = estimate_sync_offset(peak(fwd), peak(bwd), fwd.plan.velocity_um_s)
    assert -2e6 < offset < 0  # a frame time that is too late by ~1 ms
    assert abs(peak(fwd) - peak(bwd)) > 0.15  # uncalibrated: the two directions disagree
    # recompute offline from the stored files
    fwd_again = evaluate(read_measurement(fwd.path), sync_offset_ns=offset)
    bwd_again = evaluate(read_measurement(bwd.path), sync_offset_ns=offset)
    assert bwd_again.attrs["sync_offset_ns"] == offset
    assert abs(peak(fwd_again) - peak(bwd_again)) < 0.05
    assert abs(np.mean(rig.z_error_um(bwd_again)) * 1e3) < 60.0  # truth of the last scan


@pytest.mark.parametrize("method", [CorrelationMethod.TIMESTAMP, CorrelationMethod.HW_TRIGGER])
def test_backward_scan_positions_decrease(rig, tmp_path, method):
    m = rig.scan(tmp_path, method=method, direction=ScanDirection.BACKWARD)
    placed = m.z_um[m.valid]
    assert placed[0] > placed[-1] and np.all(np.diff(placed) < 0)
    assert np.std(rig.z_error_um(m)) * 1e3 < 25.0
    z, env = sorted_valid(m)
    assert abs(z[np.argmax(env)] - SURFACE_UM) < 0.5


@pytest.mark.parametrize("method", list(CorrelationMethod))
def test_b_scan_shows_tilted_surface(rig, tmp_path, method):
    m = rig.scan(tmp_path, mode=ScanMode.B_SCAN, method=method, exposure_ms=1.0)  # ~950 fps
    assert m.signals["lines"].shape == (m.n_frames, 1280)
    z, env = sorted_valid(m)
    assert env.shape[1] == 1280
    # surface depth per column, restricted to columns with a clear peak
    peak_z = z[np.argmax(env, axis=0)]
    cols = np.arange(1280)
    good = env.max(axis=0) > 0.3 * env.max()
    slope, offset = np.polyfit(cols[good], peak_z[good], 1)
    assert slope == pytest.approx(TILT_UM_PER_PX, abs=0.0012)
    # the nominal method inherits the start-time jitter of the camera thread
    tolerance = 3.0 if method is CorrelationMethod.NOMINAL else 0.5
    assert offset + slope * 639.5 == pytest.approx(SURFACE_UM, abs=tolerance)


def test_scan_restores_live_mode_trigger_and_velocity(rig, tmp_path):
    rig.sw.set_velocity(1234.0).result(timeout=5)
    rig.scan(tmp_path, method=CorrelationMethod.HW_TRIGGER)
    assert rig.bench.trigger.settings is None
    deadline = time.time() + 3
    while rig.camera.settings.hw_trigger and time.time() < deadline:
        time.sleep(0.02)
    s = rig.camera.settings
    assert not s.hw_trigger and s.frame_rate_fps is None
    assert (s.roi.width, s.roi.height) == (1280, 1024)
    assert rig.stage.status().velocity_um_s == pytest.approx(1234.0)
    assert not rig.stage.status().is_moving


def test_progress_is_reported(rig, tmp_path):
    reports = []
    rig.scan(tmp_path, progress=lambda *a: reports.append(a))
    phases = [r[3] for r in reports]
    assert phases[0] == "positioning" and "scanning" in phases and phases[-1] == "processing"
    fractions = [r[0] for r in reports if r[3] == "scanning"]
    assert fractions == sorted(fractions) and fractions[-1] > 0.8
    assert max(r[1] for r in reports) > 100


def test_raw_frames_are_stored_only_on_request(rig, tmp_path):
    m = rig.scan(tmp_path, save_raw=True)
    r = read_measurement(m.path, load_frames=True)
    assert r.frames is not None and r.frames.shape == (m.n_frames, *m.roi.shape)
    assert r.frames.dtype == np.uint16
    with h5py.File(m.path, "r") as f:
        np.testing.assert_array_equal(f["camera/frames_index"][...], np.arange(m.n_frames))
    # the reduced signal is the mean of the stored pixels
    px = m.settings.pixel
    region = r.frames[
        :, px[1] - m.roi.y0 - 2 : px[1] - m.roi.y0 + 3, px[0] - m.roi.x0 - 2 : px[0] - m.roi.x0 + 3
    ]
    np.testing.assert_allclose(region.mean(axis=(1, 2)), r.signals["region_mean"], atol=1e-3)
    plain = rig.scan(tmp_path)
    with h5py.File(plain.path, "r") as f:
        assert "camera/frames" not in f


def test_scan_file_is_complete_and_self_describing(rig, tmp_path):
    m = rig.scan(tmp_path)
    assert m.path.endswith("_a_scan_timestamp.h5") and m.path.isascii()
    r = read_measurement(m.path)
    assert r.settings == m.settings and r.plan == m.plan
    assert r.attrs["camera_info"]["serial"] == "SIM0001"
    assert r.attrs["camera_settings"]["hw_trigger"] is False
    assert r.attrs["camera_settings"]["roi"] is not None
    assert r.quality.n_frames == m.n_frames
    np.testing.assert_allclose(r.z_um, m.z_um)
    np.testing.assert_allclose(
        r.processed["envelope"], m.processed["envelope"], rtol=1e-5, equal_nan=True
    )
    assert len(r.stage_poll_position_um) > 20
    assert (r.stage_poll_reply_ns >= r.stage_poll_request_ns).all()
    assert np.isfinite(r.cam_timestamp_ns).all() and (r.frame_count >= 0).all()


def test_abort_leaves_readable_file_and_idle_devices(rig, tmp_path):
    cancel = threading.Event()
    engine = rig.engine()
    plan = rig.plan(start_um=11_900.0, end_um=12_100.0)  # ~1.3 s of scanning
    result: list = []
    reports: list = []

    def progress(*args):
        reports.append(args)
        if args[3] == "scanning" and args[1] > 150:
            cancel.set()

    thread = threading.Thread(
        target=lambda: result.append(
            engine.run(plan, ProcessingSettings(), tmp_path, cancel, progress)
        )
    )
    thread.start()
    thread.join(20)
    assert result and result[0].aborted
    m = result[0]
    assert m.z_um is None and m.n_frames > 100
    assert m.signals["region_mean"].shape == (m.n_frames,)
    r = read_measurement(m.path)
    assert r.aborted and r.n_frames == m.n_frames and len(r.stage_poll_position_um) > 20
    assert r.z_um is None
    # devices are back in live mode and the stage stopped well before the planned end
    deadline = time.time() + 3
    while rig.stage.status().is_moving and time.time() < deadline:
        time.sleep(0.02)
    assert rig.stage.status().position_um < plan.settings.end_um
    assert not rig.camera.settings.hw_trigger


def test_abort_of_hw_trigger_scan_disables_trigger(rig, tmp_path):
    cancel = threading.Event()
    plan = rig.plan(method=CorrelationMethod.HW_TRIGGER, start_um=11_900.0, end_um=12_100.0)
    seen = []

    def progress(*args):
        seen.append(args)
        if args[3] == "scanning" and args[2] > 11_950:
            cancel.set()

    m = rig.engine().run(plan, ProcessingSettings(), tmp_path, cancel, progress)
    assert m.aborted
    assert rig.bench.trigger.settings is None
    assert read_measurement(m.path).aborted


def test_missed_frames_are_detected_and_do_not_shift_positions(qapp, tmp_path):
    rig = Rig(missed_frame_prob=0.03)
    try:
        rig.home()
        m = rig.scan(tmp_path)
        assert m.quality.n_missed > 0
        assert np.diff(m.frame_count).max() > 1
        assert np.std(rig.z_error_um(m)) * 1e3 < 25.0  # every frame carries its own time
    finally:
        rig.close()


def test_writer_overruns_are_reported_and_file_is_repaired(rig, tmp_path):
    m = rig.scan(tmp_path, config={"writer_queue": 4})
    assert m.attrs["writer_overruns"] > 0
    assert any(n.startswith("writer_overruns:") for n in m.quality.notes)
    r = read_measurement(m.path)
    assert r.n_frames == m.n_frames  # all rows are in the file despite the dropped queue items
    np.testing.assert_array_equal(r.host_time_ns, m.host_time_ns)


def test_invalid_plan_and_unhomed_stage_are_refused(qapp, tmp_path):
    rig = Rig()
    try:
        with pytest.raises(ScanError) as exc:
            rig.engine().run(rig.plan(end_um=START_UM - 1), ProcessingSettings(), tmp_path)
        assert exc.value.key == "scan_invalid_plan"
        with pytest.raises(ScanError) as exc:
            rig.scan(tmp_path)
        assert exc.value.key == "scan_not_homed"
        assert list(tmp_path.iterdir()) == []  # nothing was created
    finally:
        rig.close()


def test_hw_trigger_scan_requires_trigger_capable_camera(rig, tmp_path):
    original = rig.camera.__class__.info
    info = dataclasses.replace(rig.camera.info, supports_hw_trigger=False)
    rig.camera.__class__.info = property(lambda self: info)
    try:
        with pytest.raises(ScanError) as exc:
            rig.scan(tmp_path, method=CorrelationMethod.HW_TRIGGER)
        assert exc.value.key == "scan_no_hw_trigger"
    finally:
        rig.camera.__class__.info = original


def test_trigger_test_counts_frames_for_pulses(rig):
    result = rig.engine().trigger_test(n_pulses=50, step_counts=3)
    assert result.expected == 50 and result.received == 50 and result.ok
    assert result.missed == 0 and result.step_nm == pytest.approx(87.45, abs=0.05)
    assert rig.bench.trigger.settings is None
    assert not rig.camera.settings.hw_trigger


# ---- signal source: marked ROI / whole image ------------------------------------------------
def test_b_scan_along_a_roi_covers_only_the_roi_columns(rig, tmp_path):
    region = Roi(300, 400, 689, 559)  # 390 x 160 px: not on the camera's 16 px grid
    m = rig.scan(
        tmp_path,
        mode=ScanMode.B_SCAN,
        exposure_ms=1.0,
        source=ScanSource.ROI,
        region=region,
        strip_center=None,
    )
    assert m.plan.region == region and m.plan.camera_roi.width % 16 == 0
    assert m.signals["lines"].shape == (m.n_frames, region.width)
    assert m.lateral_start_px == region.x0
    z, env = sorted_valid(m)
    assert env.shape[1] == region.width
    # the same tilted surface as in the strip B-scan, seen only inside the ROI columns
    peak_z = z[np.argmax(env, axis=0)]
    cols = np.arange(region.x0, region.x1 + 1)
    good = env.max(axis=0) > 0.3 * env.max()
    slope, _ = np.polyfit(cols[good], peak_z[good], 1)
    assert slope == pytest.approx(TILT_UM_PER_PX, abs=0.0015)
    # the file records the region, so a loaded measurement keeps the lateral origin
    again = read_measurement(m.path)
    assert again.plan.region == region and again.lateral_start_px == region.x0


def test_vertical_roi_b_scan_runs_along_y(rig, tmp_path):
    region = Roi(600, 100, 679, 899)
    m = rig.scan(
        tmp_path,
        mode=ScanMode.B_SCAN,
        exposure_ms=1.0,
        source=ScanSource.ROI,
        region=region,
        strip_orientation=StripOrientation.VERTICAL,
        strip_center=None,
    )
    assert m.signals["lines"].shape == (m.n_frames, region.height)
    assert m.lateral_start_px == region.y0


def test_vertical_roi_b_scan_with_odd_edges_keeps_every_row(rig, tmp_path):
    # the camera moves odd ROI edges (height multiple of 2); the planned ROI has to cover the region
    region = Roi(327, 111, 966, 622)
    m = rig.scan(
        tmp_path,
        mode=ScanMode.B_SCAN,
        exposure_ms=1.0,
        source=ScanSource.ROI,
        region=region,
        strip_orientation=StripOrientation.VERTICAL,
        strip_center=None,
    )
    assert m.signals["lines"].shape == (m.n_frames, 512)
    assert m.plan.camera_roi.y0 % 2 == 0 and m.plan.camera_roi.height % 2 == 0


def test_a_scan_from_a_roi_is_the_mean_over_the_roi(rig, tmp_path):
    region = Roi(630, 500, 661, 523)
    m = rig.scan(tmp_path, source=ScanSource.ROI, region=region, pixel=None)
    assert m.plan.region == region
    z, env = sorted_valid(m)
    assert abs(z[np.argmax(env)] - SURFACE_UM) < 0.5
    # the ROI mean is less noisy than the single pixel of the same scan
    assert np.std(np.diff(m.signals["region_mean"])) < np.std(np.diff(m.signals["pixel"]))


def test_full_image_b_scan_uses_the_whole_sensor(rig, tmp_path):
    m = rig.scan(
        tmp_path,
        mode=ScanMode.B_SCAN,
        source=ScanSource.FULL,
        strip_center=None,
        exposure_ms=2.0,
        start_um=11_998.0,
        end_um=12_002.0,
        prerun_um=2.0,
    )
    assert m.plan.region == Roi(0, 0, 1279, 1023)
    assert m.signals["lines"].shape == (m.n_frames, 1280)
    assert m.lateral_start_px == 0
