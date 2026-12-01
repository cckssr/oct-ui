"""Camera adapter on top of the official Thorlabs Python SDK (``thorlabs_tsi_sdk``).

The SDK talks to the camera through Thorlabs' own driver and native DLLs (ThorCam /
"Scientific Camera Support"), so the camera keeps its Thorlabs driver on Windows: no WinUSB
rebind, and ThorCam can still be used on the same PC (not at the same time). Everything is
imported lazily; without the SDK the adapter raises ``DeviceNotAvailableError``.
"""

from __future__ import annotations

import atexit
import dataclasses
import importlib.util
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any

import numpy as np

from oct_ui.core.models import CameraFrame, CameraInfo, CameraSettings, Roi
from oct_ui.core.processing import mosaic_to_mono
from oct_ui.infrastructure.devices.base import DeviceError, DeviceNotAvailableError
from oct_ui.infrastructure.logging import get_logger

_log = get_logger("camera_sdk")

SDK_MODULE = "thorlabs_tsi_sdk"
_DLL_NAME = "thorlabs_tsi_camera_sdk.dll"
# Typical install locations of the native libraries (searched when ``camera.sdk_dll_dir`` is empty).
_DLL_DIRS = (
    r"C:\Program Files\Thorlabs\Scientific Imaging\Scientific Camera Support"
    r"\Scientific Camera Interfaces\SDK\Native Toolkit\dlls\Native_64_lib",
    r"C:\Program Files\Thorlabs\Scientific Imaging\ThorCam",
)

_sdk: Any = None
_sdk_lock = threading.Lock()


def sdk_installed() -> bool:
    """The Python package of the SDK can be imported (the DLLs are not checked)."""
    try:
        return importlib.util.find_spec(SDK_MODULE) is not None
    except (ImportError, ValueError):
        return False


def _add_dll_directory(dll_dir: str | None) -> None:
    """Make the native libraries findable (Windows): the given directory, else the first
    typical install location that contains the SDK DLL."""
    if sys.platform != "win32":
        return
    candidates = [dll_dir] if dll_dir else list(_DLL_DIRS)
    for directory in candidates:
        if directory and (Path(directory) / _DLL_NAME).is_file():
            os.environ["PATH"] = directory + os.pathsep + os.environ.get("PATH", "")
            os.add_dll_directory(directory)
            _log.info("Thorlabs SDK libraries: %s", directory)
            return
    _log.warning(
        "%s not found in %s; relying on PATH (set camera.sdk_dll_dir in config.json)",
        _DLL_NAME,
        candidates,
    )


def _import_sdk() -> Any:
    try:
        from thorlabs_tsi_sdk import tl_camera, tl_camera_enums
    except ImportError as exc:
        raise DeviceNotAvailableError(f"thorlabs_tsi_sdk is not available: {exc}") from exc
    return tl_camera, tl_camera_enums


def get_sdk(dll_dir: str | None = None) -> Any:
    """The process-wide ``TLCameraSDK`` (the SDK allows only one instance at a time)."""
    global _sdk
    with _sdk_lock:
        if _sdk is None:
            _add_dll_directory(dll_dir or None)
            tl_camera, _enums = _import_sdk()
            try:
                _sdk = tl_camera.TLCameraSDK()
            except Exception as exc:  # TLCameraError: DLL not found, SDK already open, ...
                raise DeviceNotAvailableError(f"Thorlabs SDK cannot be opened: {exc}") from exc
            atexit.register(_dispose_sdk)
        return _sdk


def _dispose_sdk() -> None:
    global _sdk
    with _sdk_lock:
        sdk, _sdk = _sdk, None
    if sdk is not None:
        try:
            sdk.dispose()
        except Exception as exc:
            _log.warning("error while closing the Thorlabs SDK: %s", exc)


def list_serials(dll_dir: str | None = None) -> list[str]:
    """Serial numbers of the connected cameras."""
    return [str(s) for s in get_sdk(dll_dir).discover_available_cameras()]


class ThorlabsSdkCameraDevice:
    """Kiralux CS135MU via ``thorlabs_tsi_sdk`` (same interface as ``TsiCameraDevice``)."""

    def __init__(
        self, serial: str | None = None, buffer_frames: int = 16, dll_dir: str | None = None
    ) -> None:
        self._serial = serial
        self._buffer_frames = buffer_frames
        self._dll_dir = dll_dir
        self._cam: Any = None
        self._enums: Any = None
        self._info: CameraInfo | None = None
        self._lock = threading.RLock()
        self._armed = False
        self._settings = CameraSettings(exposure_ms=3.0)
        self._roi = Roi(0, 0, 1279, 1023)
        self._is_color = False
        self._poll_timeout_ms: int | None = None
        self._last_frame_count: int | None = None
        self._warned_timestamps = False
        self._reset_counters()

    def _reset_counters(self) -> None:
        self._frames_complete = 0
        self._frames_missed = 0
        self._read_errors = 0

    # ---- lifecycle --------------------------------------------------------------------
    @property
    def is_open(self) -> bool:
        return self._cam is not None

    @property
    def info(self) -> CameraInfo:
        if self._info is None:
            raise DeviceError("camera is not open")
        return self._info

    @property
    def settings(self) -> CameraSettings:
        return self._settings

    def open(self) -> None:
        sdk = get_sdk(self._dll_dir)
        _tl_camera, enums = _import_sdk()
        try:
            serials = [str(s) for s in sdk.discover_available_cameras()]
            if self._serial is not None and self._serial not in serials:
                raise DeviceError(f"camera {self._serial} not found (available: {serials})")
            if not serials:
                raise DeviceError("no Thorlabs camera found (is it used by ThorCam?)")
            cam = sdk.open_camera(self._serial or serials[0])
        except DeviceError:
            raise
        except Exception as exc:
            raise DeviceError(f"cannot open camera: {exc}") from exc
        self._cam, self._enums = cam, enums
        try:
            if cam.is_armed:  # left armed by a dead process
                cam.disarm()
            supports_trigger = bool(
                cam.get_is_operation_mode_supported(enums.OPERATION_MODE.HARDWARE_TRIGGERED)
            )
        except Exception:
            supports_trigger = False
        try:
            self._is_color = cam.camera_sensor_type == enums.SENSOR_TYPE.BAYER
        except Exception:
            self._is_color = False
        self._info = CameraInfo(
            model=str(cam.model),
            serial=str(cam.serial_number),
            sensor_width=int(cam.sensor_width_pixels),
            sensor_height=int(cam.sensor_height_pixels),
            bit_depth=int(cam.bit_depth),
            supports_hw_trigger=supports_trigger,
        )
        self._roi = Roi(*(int(v) for v in cam.roi))
        self._poll_timeout_ms = None
        self._warned_timestamps = False
        self._reset_counters()
        _log.info("camera opened (Thorlabs SDK): %s", self._info)
        if self._is_color:
            _log.info("colour sensor: Bayer frames are converted to mono")

    def close(self) -> None:
        with self._lock:
            cam, self._cam = self._cam, None
            was_armed, self._armed = self._armed, False
        if cam is not None:
            try:
                if was_armed:
                    cam.disarm()
                cam.dispose()
            except Exception as exc:
                _log.warning("error while closing camera: %s", exc)

    def _require(self) -> Any:
        if self._cam is None:
            raise DeviceError("camera is not open")
        return self._cam

    # ---- settings ---------------------------------------------------------------------
    def _set_gain_db(self, cam: Any, gain_db: float) -> float:
        try:
            if cam.gain_range.max <= 0:  # no gain control on this model
                return 0.0
            cam.gain = cam.convert_decibels_to_gain(gain_db)
            return float(cam.convert_gain_to_decibels(cam.gain))
        except Exception as exc:
            _log.warning("gain not applied: %s", exc)
            return self._settings.gain_db

    def apply(self, settings: CameraSettings) -> CameraSettings:
        with self._lock:
            cam = self._require()
            mode = self._enums.OPERATION_MODE
            was_armed = self._armed
            if was_armed:
                self.stop()
            try:
                if settings.roi is not None:
                    cam.roi = (settings.roi.x0, settings.roi.y0, settings.roi.x1, settings.roi.y1)
                else:
                    cam.roi = (0, 0, self._info.sensor_width - 1, self._info.sensor_height - 1)
                roi = Roi(*(int(v) for v in cam.roi))  # the camera snaps: always read back
                if self._info.supports_hw_trigger:
                    if settings.hw_trigger:
                        polarity = self._enums.TRIGGER_POLARITY
                        cam.operation_mode = mode.HARDWARE_TRIGGERED
                        cam.trigger_polarity = (
                            polarity.ACTIVE_HIGH
                            if settings.trigger_polarity_high
                            else polarity.ACTIVE_LOW
                        )
                        cam.frames_per_trigger_zero_for_unlimited = 1
                    else:
                        cam.operation_mode = mode.SOFTWARE_TRIGGERED
                        cam.frames_per_trigger_zero_for_unlimited = 0
                fps: float | None = None
                if settings.frame_rate_fps:
                    cam.is_frame_rate_control_enabled = True
                    lo, hi = cam.frame_rate_control_value_range
                    cam.frame_rate_control_value = min(max(settings.frame_rate_fps, lo), hi)
                    fps = float(cam.frame_rate_control_value)
                else:
                    cam.is_frame_rate_control_enabled = False
                lo_us, hi_us = cam.exposure_time_range_us
                cam.exposure_time_us = min(max(round(settings.exposure_ms * 1000), lo_us), hi_us)
                exposure_ms = float(cam.exposure_time_us) / 1000.0
                gain_db = self._set_gain_db(cam, settings.gain_db)
            except DeviceError:
                raise
            except Exception as exc:
                raise DeviceError(f"cannot apply camera settings: {exc}") from exc
            self._roi = roi
            self._settings = dataclasses.replace(
                settings, exposure_ms=exposure_ms, gain_db=gain_db, roi=roi, frame_rate_fps=fps
            )
            if was_armed:
                self.start()
            return self._settings

    def exposure_range_ms(self) -> tuple[float, float]:
        lo, hi = self._require().exposure_time_range_us
        return (lo / 1000.0, hi / 1000.0)

    def max_frame_rate_fps(self) -> float:
        cam = self._require()
        try:
            frame_time_us = float(cam.frame_time_us)
            if frame_time_us > 0:
                return 1e6 / frame_time_us
        except Exception:  # frame_time_us is not supported by every model
            pass
        return float(cam.frame_rate_control_value_range[1])

    # ---- streaming --------------------------------------------------------------------
    def start(self, frames: int = 0) -> None:
        with self._lock:
            cam = self._require()
            if self._armed:
                return
            hw = self._settings.hw_trigger
            try:
                if not hw:
                    cam.operation_mode = self._enums.OPERATION_MODE.SOFTWARE_TRIGGERED
                    cam.frames_per_trigger_zero_for_unlimited = max(0, int(frames))
                cam.arm(self._buffer_frames)
                self._last_frame_count = None
                self._armed = True
                if not hw:  # one software trigger starts the continuous / finite stream
                    cam.issue_software_trigger()
            except Exception as exc:
                self._armed = False
                raise DeviceError(f"cannot start camera: {exc}") from exc

    def stop(self) -> None:
        with self._lock:
            if self._cam is None or not self._armed:
                return
            self._armed = False
            try:
                self._cam.disarm()
            except Exception as exc:
                _log.warning("error while disarming camera: %s", exc)

    def read_frame(self, timeout_s: float = 0.5) -> CameraFrame | None:
        cam = self._cam
        if cam is None or not self._armed:
            time.sleep(min(timeout_s, 0.02))
            return None
        timeout_ms = max(1, round(timeout_s * 1000))
        try:
            if timeout_ms != self._poll_timeout_ms:
                cam.image_poll_timeout_ms = timeout_ms
                self._poll_timeout_ms = timeout_ms
            frame = cam.get_pending_frame_or_null()
        except Exception as exc:
            if not self._armed:  # disarmed concurrently
                return None
            self._read_errors += 1
            raise DeviceError(f"frame read failed: {exc}") from exc
        host_ns = time.perf_counter_ns()
        if frame is None:
            return None
        count = int(frame.frame_count)
        if self._last_frame_count is not None and count > self._last_frame_count + 1:
            self._frames_missed += count - self._last_frame_count - 1
        self._last_frame_count = count
        self._frames_complete += 1
        stamp = frame.time_stamp_relative_ns_or_null
        if stamp is None:
            if not self._warned_timestamps:
                _log.warning("the SDK delivers no frame timestamps: using the host receive time")
                self._warned_timestamps = True
            stamp = host_ns
        return CameraFrame(
            # the SDK reuses its buffer on the next poll: always hand out a copy
            image=mosaic_to_mono(frame.image_buffer)
            if self._is_color
            else np.copy(frame.image_buffer),
            frame_count=count,
            cam_timestamp_ns=int(stamp),
            host_time_ns=host_ns,
            roi=self._roi,
            exposure_ms=self._settings.exposure_ms,
        )

    @property
    def stream_stats(self) -> dict[str, Any]:
        fps: float | None = None
        if self._cam is not None and self._armed:
            try:
                fps = float(self._cam.get_measured_frame_rate_fps())
            except Exception:
                fps = None
        return {
            "frames_complete": self._frames_complete,
            "frames_missed": self._frames_missed,
            "frames_truncated": 0,
            "frames_dropped_by_consumer": 0,  # the SDK queues internally: gaps show as missed
            "read_errors": self._read_errors,
            "measured_frame_rate_fps": fps,
        }
