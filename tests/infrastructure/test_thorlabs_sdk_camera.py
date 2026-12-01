"""The Thorlabs SDK camera adapter, against a fake ``thorlabs_tsi_sdk`` (no hardware, no DLLs)."""

from __future__ import annotations

import enum
import sys
import types
from collections import namedtuple

import numpy as np
import pytest

from oct_ui.core.models import CameraSettings, Roi
from oct_ui.infrastructure.config import load_config
from oct_ui.infrastructure.devices import discovery
from oct_ui.infrastructure.devices import thorlabs_sdk_camera as sdk_camera
from oct_ui.infrastructure.devices.base import DeviceError, DeviceNotAvailableError
from oct_ui.infrastructure.devices.thorlabs_sdk_camera import ThorlabsSdkCameraDevice

Range = namedtuple("Range", "min max")
ROI = namedtuple(
    "ROI", "upper_left_x_pixels upper_left_y_pixels lower_right_x_pixels lower_right_y_pixels"
)


class OperationMode(enum.IntEnum):
    SOFTWARE_TRIGGERED = 0
    HARDWARE_TRIGGERED = 1
    BULB = 2


class TriggerPolarity(enum.IntEnum):
    ACTIVE_HIGH = 0
    ACTIVE_LOW = 1


class SensorType(enum.IntEnum):
    MONOCHROME = 0
    BAYER = 1


class FakeFrame:
    def __init__(self, image, count, stamp_ns):
        self.image_buffer = image
        self.frame_count = count
        self.time_stamp_relative_ns_or_null = stamp_ns


class FakeCamera:
    model = "CS135MU"
    serial_number = "SN1"
    sensor_width_pixels = 1280
    sensor_height_pixels = 1024
    bit_depth = 10
    gain_range = Range(0, 480)
    exposure_time_range_us = Range(20, 1_000_000)
    frame_rate_control_value_range = Range(0.1, 165.0)
    frame_time_us = 8000

    def __init__(self):
        self.is_armed = False
        self.calls: list[str] = []
        self._roi = ROI(0, 0, 1279, 1023)
        self._exposure = 3000
        self._gain = 0
        self.gain = 0
        self.operation_mode = OperationMode.SOFTWARE_TRIGGERED
        self.trigger_polarity = TriggerPolarity.ACTIVE_HIGH
        self.frames_per_trigger_zero_for_unlimited = 0
        self.is_frame_rate_control_enabled = False
        self.frame_rate_control_value = 0.0
        self._poll_timeout = 0
        self.timeout_sets = 0
        self.queue: list[FakeFrame] = []
        self.disposed = False

    @property
    def roi(self):
        return self._roi

    @roi.setter
    def roi(self, roi):
        x0, y0, x1, y1 = roi
        x1 = x0 + (x1 - x0 + 1) // 16 * 16 - 1  # the camera snaps the width to multiples of 16
        self._roi = ROI(x0, y0, x1, y1)

    @property
    def image_poll_timeout_ms(self):
        return self._poll_timeout

    @image_poll_timeout_ms.setter
    def image_poll_timeout_ms(self, value):
        self._poll_timeout = int(value)
        self.timeout_sets += 1

    @property
    def exposure_time_us(self):
        return self._exposure

    @exposure_time_us.setter
    def exposure_time_us(self, value):
        self._exposure = int(value)

    def convert_decibels_to_gain(self, db):
        return round(db * 10)

    def convert_gain_to_decibels(self, gain):
        return gain / 10

    def get_is_operation_mode_supported(self, mode):
        return True

    def arm(self, frames_to_buffer):
        self.calls.append(f"arm({frames_to_buffer})")
        self.is_armed = True

    def issue_software_trigger(self):
        self.calls.append("software_trigger")

    def disarm(self):
        self.calls.append("disarm")
        self.is_armed = False

    def get_pending_frame_or_null(self):
        return self.queue.pop(0) if self.queue else None

    def get_measured_frame_rate_fps(self):
        return 123.0

    def dispose(self):
        self.disposed = True


class FakeSdk:
    instances = 0

    def __init__(self):
        FakeSdk.instances += 1
        if FakeSdk.instances > 1:
            raise RuntimeError("TLCameraSDK is already in use")
        self.camera = FakeCamera()
        self.disposed = False

    def discover_available_cameras(self):
        return ["SN1"]

    def open_camera(self, serial):
        return self.camera

    def dispose(self):
        self.disposed = True
        FakeSdk.instances = 0


@pytest.fixture
def fake_sdk(monkeypatch):
    FakeSdk.instances = 0
    package = types.ModuleType("thorlabs_tsi_sdk")
    tl_camera = types.ModuleType("thorlabs_tsi_sdk.tl_camera")
    tl_camera.TLCameraSDK = FakeSdk
    enums = types.ModuleType("thorlabs_tsi_sdk.tl_camera_enums")
    enums.OPERATION_MODE = OperationMode
    enums.TRIGGER_POLARITY = TriggerPolarity
    enums.SENSOR_TYPE = SensorType
    package.tl_camera, package.tl_camera_enums = tl_camera, enums
    for name, module in (
        ("thorlabs_tsi_sdk", package),
        ("thorlabs_tsi_sdk.tl_camera", tl_camera),
        ("thorlabs_tsi_sdk.tl_camera_enums", enums),
    ):
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setattr(sdk_camera, "_sdk", None)
    monkeypatch.setattr(sdk_camera.atexit, "register", lambda fn: fn)
    yield FakeSdk
    sdk_camera._dispose_sdk()


@pytest.fixture
def camera(fake_sdk):
    device = ThorlabsSdkCameraDevice(buffer_frames=8)
    device.open()
    yield device
    device.close()


def _cam(device) -> FakeCamera:
    return device._cam


def _frame(count, stamp=1_000, value=7):
    return FakeFrame(np.full((16, 16), value, dtype=np.uint16), count, stamp)


# ---- opening and settings ---------------------------------------------------------------
def test_open_reports_the_camera_info(camera):
    info = camera.info
    assert (info.model, info.serial, info.bit_depth) == ("CS135MU", "SN1", 10)
    assert (info.sensor_width, info.sensor_height) == (1280, 1024)
    assert info.supports_hw_trigger
    assert camera.is_open


def test_opening_without_the_sdk_package_is_reported_as_unavailable(monkeypatch):
    monkeypatch.setattr(sdk_camera, "_sdk", None)
    monkeypatch.setitem(sys.modules, "thorlabs_tsi_sdk", None)  # import raises ImportError
    with pytest.raises(DeviceNotAvailableError):
        ThorlabsSdkCameraDevice().open()


def test_a_sdk_that_cannot_be_opened_is_reported_as_unavailable(fake_sdk):
    fake_sdk.instances = 1  # another instance is active: TLCameraSDK() raises
    with pytest.raises(DeviceNotAvailableError, match="cannot be opened"):
        ThorlabsSdkCameraDevice().open()


def test_two_adapters_share_the_single_sdk_instance(fake_sdk):
    first, second = ThorlabsSdkCameraDevice(), ThorlabsSdkCameraDevice()
    first.open()
    second.open()
    assert fake_sdk.instances == 1
    assert sdk_camera.get_sdk() is sdk_camera.get_sdk()


def test_apply_reads_the_snapped_values_back(camera):
    actual = camera.apply(
        CameraSettings(
            exposure_ms=2.5004, gain_db=6.04, roi=Roi(0, 100, 1279, 115), frame_rate_fps=200.0
        )
    )
    assert actual.exposure_ms == pytest.approx(2.5)  # whole microseconds
    assert actual.gain_db == pytest.approx(6.0)
    assert actual.roi == Roi(0, 100, 1279, 115)
    assert actual.frame_rate_fps == pytest.approx(165.0)  # clamped to the camera maximum
    assert _cam(camera).is_frame_rate_control_enabled
    assert camera.settings == actual


def test_exposure_is_clamped_to_the_camera_range(camera):
    assert camera.apply(CameraSettings(exposure_ms=0.001)).exposure_ms == pytest.approx(0.02)
    assert camera.exposure_range_ms() == (0.02, 1000.0)


def test_no_roi_means_the_whole_sensor(camera):
    camera.apply(CameraSettings(exposure_ms=1.0, roi=Roi(0, 0, 63, 15)))
    assert camera.apply(CameraSettings(exposure_ms=1.0)).roi == Roi(0, 0, 1279, 1023)
    assert not _cam(camera).is_frame_rate_control_enabled


def test_max_frame_rate_uses_the_frame_time(camera):
    assert camera.max_frame_rate_fps() == pytest.approx(125.0)


# ---- streaming ---------------------------------------------------------------------------
def test_continuous_start_arms_and_issues_one_software_trigger(camera):
    camera.apply(CameraSettings(exposure_ms=1.0))
    camera.start()
    cam = _cam(camera)
    assert cam.operation_mode is OperationMode.SOFTWARE_TRIGGERED
    assert cam.frames_per_trigger_zero_for_unlimited == 0  # unlimited
    assert cam.calls == ["arm(8)", "software_trigger"]
    camera.start()  # already running
    assert cam.calls == ["arm(8)", "software_trigger"]
    camera.stop()
    assert cam.calls[-1] == "disarm" and not cam.is_armed


def test_a_finite_start_sets_the_frame_count(camera):
    camera.apply(CameraSettings(exposure_ms=1.0))
    camera.start(frames=25)
    assert _cam(camera).frames_per_trigger_zero_for_unlimited == 25


def test_hardware_trigger_mode_waits_for_pulses(camera):
    camera.apply(CameraSettings(exposure_ms=0.2, hw_trigger=True, trigger_polarity_high=False))
    cam = _cam(camera)
    assert cam.operation_mode is OperationMode.HARDWARE_TRIGGERED
    assert cam.trigger_polarity is TriggerPolarity.ACTIVE_LOW
    assert cam.frames_per_trigger_zero_for_unlimited == 1
    camera.start()
    assert cam.calls == ["arm(8)"]  # no software trigger: the KDC101 pulses start the frames
    camera.apply(CameraSettings(exposure_ms=0.2))  # back to free running
    assert cam.operation_mode is OperationMode.SOFTWARE_TRIGGERED


def test_apply_while_streaming_restarts_the_stream(camera):
    camera.apply(CameraSettings(exposure_ms=1.0))
    camera.start()
    camera.apply(CameraSettings(exposure_ms=2.0))
    assert _cam(camera).calls == [
        "arm(8)",
        "software_trigger",
        "disarm",
        "arm(8)",
        "software_trigger",
    ]


# ---- frames ------------------------------------------------------------------------------
def test_read_frame_copies_the_sdk_buffer_and_keeps_the_camera_timestamp(camera):
    camera.apply(CameraSettings(exposure_ms=1.5))
    camera.start()
    cam = _cam(camera)
    cam.queue.append(_frame(5, stamp=123_456))
    frame = camera.read_frame(0.25)
    assert frame is not None
    cam.queue.append(_frame(6))
    original = frame.image.copy()
    cam.queue[0].image_buffer[:] = 99  # the SDK reuses its buffer for the next frame
    assert np.array_equal(frame.image, original)
    assert frame.frame_count == 5 and frame.cam_timestamp_ns == 123_456
    assert frame.exposure_ms == pytest.approx(1.5) and frame.roi == Roi(0, 0, 1279, 1023)
    assert frame.host_time_ns > 0


def test_missing_timestamps_fall_back_to_the_host_time(camera):
    camera.start()
    _cam(camera).queue.append(_frame(1, stamp=None))
    frame = camera.read_frame()
    assert frame.cam_timestamp_ns == frame.host_time_ns


def test_the_poll_timeout_is_only_set_when_it_changes(camera):
    camera.start()
    cam = _cam(camera)
    camera.read_frame(0.2)
    camera.read_frame(0.2)
    assert cam.image_poll_timeout_ms == 200 and cam.timeout_sets == 1
    camera.read_frame(0.5)
    assert cam.image_poll_timeout_ms == 500 and cam.timeout_sets == 2


def test_no_frame_before_start_or_after_stop(camera):
    _cam(camera).queue.append(_frame(1))
    assert camera.read_frame(0.01) is None  # not armed
    camera.start()
    camera.stop()
    assert camera.read_frame(0.01) is None


def test_missed_frames_are_counted_from_gaps_in_the_frame_count(camera):
    camera.start()
    cam = _cam(camera)
    for count in (10, 11, 15, 16):  # frames 12, 13, 14 never arrived
        cam.queue.append(_frame(count))
        assert camera.read_frame() is not None
    stats = camera.stream_stats
    assert stats["frames_complete"] == 4 and stats["frames_missed"] == 3
    assert stats["measured_frame_rate_fps"] == pytest.approx(123.0)
    camera.stop()
    camera.start()  # a new stream starts counting gaps from scratch
    cam.queue.append(_frame(1))
    camera.read_frame()
    assert camera.stream_stats["frames_missed"] == 3


def test_a_failing_poll_raises_a_device_error(camera):
    camera.start()

    def boom():
        raise RuntimeError("usb")

    _cam(camera).get_pending_frame_or_null = boom
    with pytest.raises(DeviceError, match="frame read failed"):
        camera.read_frame()
    assert camera.stream_stats["read_errors"] == 1


def test_close_disarms_and_disposes_the_camera(camera):
    camera.start()
    cam = _cam(camera)
    camera.close()
    assert cam.disposed and "disarm" in cam.calls and not camera.is_open
    with pytest.raises(DeviceError):
        camera.apply(CameraSettings(exposure_ms=1.0))


# ---- backend selection -------------------------------------------------------------------
def test_an_explicit_backend_wins():
    for choice in discovery.CAMERA_BACKENDS:
        config = load_config(overrides={"camera": {"backend": choice}})
        assert discovery.camera_backend(config) == choice


@pytest.mark.parametrize(
    ("windows", "installed", "expected"),
    [
        (True, True, "thorlabs_sdk"),
        (True, False, "tsi_camera"),  # no SDK package: the own driver
        (False, True, "tsi_camera"),  # macOS / Linux always use the own driver
        (False, False, "tsi_camera"),
    ],
)
def test_auto_picks_the_official_sdk_on_windows_only(monkeypatch, windows, installed, expected):
    monkeypatch.setattr(discovery, "_is_windows", lambda: windows)
    monkeypatch.setattr(sdk_camera, "sdk_installed", lambda: installed)
    assert discovery.camera_backend(load_config()) == expected


def test_an_unknown_backend_is_treated_as_auto(monkeypatch):
    monkeypatch.setattr(discovery, "_is_windows", lambda: False)
    config = load_config(overrides={"camera": {"backend": "directshow"}})
    assert discovery.camera_backend(config) == "tsi_camera"


def test_create_camera_builds_the_adapter_of_the_backend():
    sdk = discovery.create_camera(load_config(overrides={"camera": {"backend": "thorlabs_sdk"}}))
    assert isinstance(sdk, ThorlabsSdkCameraDevice)
    own = discovery.create_camera(load_config(overrides={"camera": {"backend": "tsi_camera"}}))
    assert type(own).__name__ == "TsiCameraDevice"


def test_list_cameras_asks_the_sdk_for_its_backend(fake_sdk):
    config = load_config(overrides={"camera": {"backend": "thorlabs_sdk"}})
    found = discovery.list_cameras(config)
    assert [d.serial for d in found] == ["SN1"]


def test_a_colour_sensor_delivers_a_mono_frame_without_the_bayer_checkerboard(camera):
    _cam(camera).camera_sensor_type = SensorType.BAYER
    camera.close()
    camera.open()
    camera.start()
    cam = _cam(camera)
    mosaic = np.zeros((1024, 1280), dtype=np.uint16)
    mosaic[0::2, 0::2], mosaic[0::2, 1::2] = 100, 300  # R and G
    mosaic[1::2, 0::2], mosaic[1::2, 1::2] = 300, 500  # G and B
    cam.queue.append(FakeFrame(mosaic, 1, 1))
    frame = camera.read_frame(0.25)
    assert frame is not None and frame.image.shape == mosaic.shape
    assert np.all(frame.image[:-1, :-1] == 300)
