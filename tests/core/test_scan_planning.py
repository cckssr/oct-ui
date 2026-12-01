from __future__ import annotations

import numpy as np
import pytest

from oct_ui.core.models import (
    STAGE_NM_PER_COUNT,
    CameraInfo,
    CameraLimits,
    CorrelationMethod,
    Roi,
    ScanDirection,
    ScanMode,
    ScanSettings,
    ScanSource,
    StripOrientation,
)
from oct_ui.core.scan_planning import MESSAGE_KEYS, plan_scan, snap_roi

LIMITS = CameraLimits()


def _settings(**kwargs) -> ScanSettings:
    base = {
        "mode": ScanMode.A_SCAN,
        "method": CorrelationMethod.TIMESTAMP,
        "start_um": 11_900.0,
        "end_um": 12_100.0,
        "step_nm": 87.45,
        "exposure_ms": 1.0,
        "pixel": (660, 512),
    }
    return ScanSettings(**{**base, **kwargs})


def test_camera_limits_frame_rate_model():
    assert LIMITS.max_fps(1024) == pytest.approx(165.0, rel=0.01)
    assert LIMITS.max_fps(16) == LIMITS.fps_cap
    assert LIMITS.max_fps(512) > LIMITS.max_fps(1024)


def test_snap_roi_constraints():
    roi = snap_roi(Roi(651, 20, 666, 30), LIMITS)
    assert (roi.x0, roi.x1) == (640, 671) and roi.width % 16 == 0
    assert (roi.y0, roi.y1) == (20, 31) and roi.height % 2 == 0  # rows come in pairs
    edge = snap_roi(Roi(1271, 0, 1290, 3), LIMITS)
    assert edge.x1 == 1279 and edge.x0 % 16 == 0 and edge.width % 16 == 0
    assert snap_roi(Roi(-5, -5, 3000, 3000), LIMITS) == Roi(0, 0, 1279, 1023)


@pytest.mark.parametrize("pixel", [(0, 0), (1279, 1023), (5, 1000), (660, 512)])
def test_a_scan_roi_contains_pixel(pixel):
    plan = plan_scan(_settings(pixel=pixel, a_scan_roi_size=16), LIMITS)
    assert plan.ok
    assert plan.camera_roi.contains(*pixel)
    assert plan.camera_roi.width % 16 == 0
    assert plan.frame_rate_fps == pytest.approx(1.0 / (1e-3 + 50e-6))  # exposure-limited


def test_b_scan_strips():
    horiz = plan_scan(
        _settings(mode=ScanMode.B_SCAN, pixel=None, strip_center=300, strip_width=8), LIMITS
    )
    assert horiz.camera_roi.width == 1280 and horiz.camera_roi.height == 8
    assert horiz.camera_roi.y0 <= 300 <= horiz.camera_roi.y1
    vert = plan_scan(
        _settings(
            mode=ScanMode.B_SCAN,
            pixel=None,
            strip_center=700,
            strip_orientation=StripOrientation.VERTICAL,
            strip_width=8,
        ),
        LIMITS,
    )
    assert vert.camera_roi.height == 1024 and vert.camera_roi.width == 16
    assert vert.camera_roi.contains(700, 0)
    assert vert.frame_rate_fps == pytest.approx(165.0, rel=0.02)


def test_volume_roi_default_and_user():
    full = plan_scan(_settings(mode=ScanMode.VOLUME, pixel=None, step_nm=500.0), LIMITS)
    assert full.camera_roi == Roi(0, 0, 1279, 1023)
    user = plan_scan(
        _settings(mode=ScanMode.VOLUME, pixel=None, camera_roi=Roi(100, 100, 400, 300)), LIMITS
    )
    assert user.camera_roi == Roi(96, 100, 415, 301)  # width in steps of 16, height of 2


def test_timestamp_plan_values():
    plan = plan_scan(_settings(), LIMITS)
    assert plan.ok and plan.trigger is None
    assert plan.effective_step_nm == 87.45
    assert plan.velocity_um_s == pytest.approx(87.45e-3 * plan.frame_rate_fps)
    assert plan.n_frames == int(200_000 / 87.45) + 1
    assert plan.duration_s == pytest.approx((200.0 + 2 * 5.0) / plan.velocity_um_s)
    assert plan.raw_bytes == plan.n_frames * plan.camera_roi.width * plan.camera_roi.height * 2
    assert plan.phase_step_deg == pytest.approx(720 * 87.45 / 600.0)
    assert plan.fringe_frequency_hz == pytest.approx(2 * plan.velocity_um_s / 0.6)
    assert plan.contrast_factor == pytest.approx(np.sinc(2 * plan.velocity_um_s * 1e-3 / 0.6))


def test_hw_trigger_quantisation_and_pulse_interval():
    plan = plan_scan(_settings(method=CorrelationMethod.HW_TRIGGER, step_nm=90.0), LIMITS)
    assert plan.ok
    assert plan.trigger is not None and plan.trigger.step_counts == 3
    assert plan.effective_step_nm == pytest.approx(3 * STAGE_NM_PER_COUNT)
    assert plan.trigger.num_pulses == plan.n_frames
    assert plan.trigger.forward and plan.trigger.start_um == 11_900.0
    interval_s = plan.effective_step_nm * 1e-3 / plan.velocity_um_s
    assert interval_s >= 1.1 * (1e-3 + LIMITS.readout_overhead_us * 1e-6) - 1e-12
    assert "warn_phase_step_not_quarter" not in plan.warnings  # 104.9 deg
    far = plan_scan(_settings(method=CorrelationMethod.HW_TRIGGER, step_nm=58.3), LIMITS)
    assert far.trigger is not None and far.trigger.step_counts == 2
    assert "warn_phase_step_not_quarter" in far.warnings  # 70 deg


def test_hw_trigger_backward_starts_at_end():
    plan = plan_scan(
        _settings(method=CorrelationMethod.HW_TRIGGER, direction=ScanDirection.BACKWARD), LIMITS
    )
    assert plan.trigger is not None
    assert not plan.trigger.forward and plan.trigger.start_um == 12_100.0


def test_hw_trigger_step_quantised_warning():
    plan = plan_scan(_settings(method=CorrelationMethod.HW_TRIGGER, step_nm=45.0), LIMITS)
    assert plan.trigger is not None and plan.trigger.step_counts == 2  # 1.54 counts -> 2
    assert "warn_step_quantised" in plan.warnings


@pytest.mark.parametrize(
    ("overrides", "key"),
    [
        ({"end_um": 11_900.0}, "err_empty_range"),
        ({"start_um": 2.0}, "err_out_of_travel"),
        ({"end_um": 25_000.0}, "err_out_of_travel"),
        ({"step_nm": 10.0}, "err_step_too_small"),
        ({"exposure_ms": 0.001}, "err_exposure_too_short"),
        ({"pixel": None}, "err_missing_pixel"),
        ({"pixel": (2000, 10)}, "err_pixel_outside_sensor"),
        ({"mode": ScanMode.B_SCAN, "pixel": None}, "err_missing_strip"),
        ({"step_nm": 30_000.0}, "err_velocity_too_high"),
    ],
)
def test_errors_block_scan(overrides, key):
    plan = plan_scan(_settings(**overrides), LIMITS)
    assert key in plan.errors and not plan.ok
    assert key in MESSAGE_KEYS


@pytest.mark.parametrize(
    ("overrides", "key"),
    [
        ({"step_nm": 200.0}, "warn_undersampled"),
        ({"exposure_ms": 5.0, "step_nm": 500.0}, "warn_contrast_loss"),
        ({"step_nm": 87.45, "exposure_ms": 100.0}, "warn_velocity_too_low"),
        (
            {
                "mode": ScanMode.VOLUME,
                "pixel": None,
                "step_nm": 100.0,
                "save_raw": True,
                "end_um": 12_500.0,
            },
            "warn_large_data",
        ),
    ],
)
def test_warnings(overrides, key):
    plan = plan_scan(_settings(**overrides), LIMITS)
    assert key in plan.warnings, (plan.warnings, plan.errors)
    assert key in MESSAGE_KEYS


def test_no_warnings_for_good_scan():
    plan = plan_scan(_settings(step_nm=87.45, exposure_ms=0.5), LIMITS)
    assert plan.ok and plan.warnings == ()


def test_all_emitted_keys_are_documented():
    plans = [plan_scan(_settings(step_nm=s), LIMITS) for s in (5.0, 90.0, 300.0, 40_000.0)]
    for plan in plans:
        assert set(plan.errors + plan.warnings) <= set(MESSAGE_KEYS)


# ---- signal source: marked ROI / whole image ------------------------------------------------
def test_roi_source_uses_the_marked_region_and_snaps_the_camera_roi():
    region = Roi(300, 200, 449, 263)
    plan = plan_scan(_settings(source=ScanSource.ROI, region=region, pixel=None), LIMITS)
    assert plan.ok and plan.region == region
    assert plan.camera_roi == snap_roi(region, LIMITS)
    assert plan.camera_roi.x0 <= region.x0 and plan.camera_roi.x1 >= region.x1
    assert plan.camera_roi.height == 64  # fewer rows than the full sensor: faster than 165 fps
    assert plan.frame_rate_fps > 165.0


def test_roi_source_without_a_marked_region_is_an_error():
    plan = plan_scan(_settings(source=ScanSource.ROI, region=None, pixel=None), LIMITS)
    assert "err_missing_roi" in plan.errors and plan.region is None
    assert "err_missing_roi" in MESSAGE_KEYS


def test_roi_is_clamped_to_the_sensor():
    plan = plan_scan(_settings(source=ScanSource.ROI, region=Roi(-20, -5, 5000, 3000)), LIMITS)
    assert plan.region == Roi(0, 0, 1279, 1023)


def test_full_image_source_scans_slowly_at_the_full_frame_rate():
    s = _settings(mode=ScanMode.B_SCAN, source=ScanSource.FULL, pixel=None, strip_center=None)
    plan = plan_scan(s, LIMITS)
    assert plan.ok and plan.region == Roi(0, 0, 1279, 1023) and plan.camera_roi == plan.region
    assert plan.frame_rate_fps == pytest.approx(165.0, rel=0.02)
    assert plan.velocity_um_s == pytest.approx(87.45e-3 * plan.frame_rate_fps, rel=1e-6)


def test_default_source_ignores_a_marked_region():
    plan = plan_scan(_settings(region=Roi(0, 0, 100, 100)), LIMITS)
    assert plan.region is None and plan.camera_roi.height == 16


def test_travel_of_the_connected_stage_sets_the_limit():
    settings = _settings(start_um=30_000.0, end_um=30_020.0)
    assert "err_out_of_travel" in plan_scan(settings, LIMITS).errors  # MTS25: 25 mm
    assert "err_out_of_travel" not in plan_scan(settings, LIMITS, travel_max_um=50_000.0).errors
    beyond = _settings(start_um=49_990.0, end_um=50_020.0)
    assert "err_out_of_travel" in plan_scan(beyond, LIMITS, travel_max_um=50_000.0).errors


def test_camera_roi_height_is_snapped_to_an_even_number_of_rows():
    # CS135MU: the camera moves odd ROI edges, so the plan has to ask for a legal ROI
    limits = CameraLimits()
    roi = snap_roi(Roi(327, 111, 966, 622), limits)
    assert roi.y0 % 2 == 0 and roi.height % 2 == 0
    assert roi.y0 <= 111 and roi.y1 >= 622


def test_a_cs165_camera_is_planned_with_full_width_strips_only():
    info = CameraInfo("CS165CU1", "1", 1440, 1080, 10, True)
    limits = CameraLimits.from_info(info)
    assert snap_roi(Roi(700, 513, 715, 528), limits) == Roi(0, 512, 1439, 531)
    assert limits.max_fps(16) == pytest.approx(670, rel=0.1)
    assert limits.max_fps(1080) == pytest.approx(34.8, rel=0.05)
