"""Real camera adapter on top of the own ``tsi_camera`` driver (imported lazily)."""

from __future__ import annotations

import dataclasses
import threading
import time
from typing import Any

import numpy as np

from oct_ui.core.models import CameraFrame, CameraInfo, CameraSettings, Roi
from oct_ui.core.processing import mosaic_to_mono
from oct_ui.infrastructure.devices.base import DeviceError, DeviceNotAvailableError
from oct_ui.infrastructure.logging import get_logger

_log = get_logger("camera")


def _import_driver() -> Any:
    try:
        import tsi_camera
    except ImportError as exc:  # driver or pyusb/libusb missing
        raise DeviceNotAvailableError(f"tsi_camera is not available: {exc}") from exc
    return tsi_camera


class TsiCameraDevice:
    """Kiralux CS135MU via ``tsi_camera`` (poll API ``arm()`` / ``get_pending_frame_or_null``)."""

    def __init__(self, serial: str | None = None, buffer_frames: int = 16) -> None:
        self._serial = serial
        self._buffer_frames = buffer_frames
        self._cam: Any = None
        self._info: CameraInfo | None = None
        self._lock = threading.RLock()
        self._armed = False
        self._settings = CameraSettings(exposure_ms=3.0)
        self._roi = Roi(0, 0, 1279, 1023)
        self._is_color = False
        self._driver_mono = False  # the driver itself delivers the brightness image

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
        driver = _import_driver()
        try:
            cam = driver.TsiCamera.open_camera(serial=self._serial)
            if cam.state != "stopped":
                cam.commands.stop()  # left running by a dead process
        except Exception as exc:
            raise DeviceError(f"cannot open camera: {exc}") from exc
        self._cam = cam
        try:
            supports_trigger = bool(cam.is_operation_mode_supported)
        except Exception:
            supports_trigger = False
        try:
            self._is_color = bool(cam.is_color)
        except Exception:
            self._is_color = False
        self._driver_mono = False
        if self._is_color:
            self._driver_mono = self._request_mono(driver, cam)
        width, height = cam.sensor_width_pixels, cam.sensor_height_pixels
        self._info = CameraInfo(
            model=str(cam.model),
            serial=str(cam.serial_number),
            sensor_width=int(width),
            sensor_height=int(height),
            bit_depth=int(cam.bit_depth),
            supports_hw_trigger=supports_trigger,
        )
        self._roi = Roi(*(int(v) for v in cam.roi))
        _log.info("camera opened: %s", self._info)
        if self._is_color:
            how = "by the driver" if self._driver_mono else "by the adapter (2x2 mean)"
            _log.info("colour sensor: frames are converted to mono %s", how)

    def close(self) -> None:
        with self._lock:
            cam, self._cam = self._cam, None
            self._armed = False
        if cam is not None:
            try:
                cam.close()
            except Exception as exc:
                _log.warning("error while closing camera: %s", exc)

    def _require(self) -> Any:
        if self._cam is None:
            raise DeviceError("camera is not open")
        return self._cam

    # ---- settings ---------------------------------------------------------------------
    def _set_gain_db(self, cam: Any, gain_db: float) -> float:
        try:
            table = cam.commands.get_gain_table()
            if table:  # CS series: gain is an index into a table of 0.1 dB steps
                target = round(gain_db * 10)
                index = min(range(len(table)), key=lambda i: abs(table[i] - target))
                cam.gain = index
            else:
                cam.gain = round(gain_db * 10)
            return float(cam.commands.get_gain_db())
        except Exception as exc:
            _log.warning("gain not applied: %s", exc)
            return self._settings.gain_db

    def apply(self, settings: CameraSettings) -> CameraSettings:
        with self._lock:
            cam = self._require()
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
                        cam.operation_mode = "std"
                        cam.trigger_polarity = "hi" if settings.trigger_polarity_high else "lo"
                        cam.frames_per_trigger_zero_for_unlimited = 1
                    else:
                        cam.operation_mode = "none"
                        cam.frames_per_trigger_zero_for_unlimited = 0
                fps: float | None = None
                if settings.frame_rate_fps:
                    cam.is_frame_rate_control_enabled = True
                    lo, hi = cam.frame_rate_control_value_range
                    cam.frame_rate_control_value = min(max(settings.frame_rate_fps, lo), hi)
                    fps = float(cam.frame_rate_control_value)
                else:
                    cam.is_frame_rate_control_enabled = False
                cam.exposure_time_us = round(settings.exposure_ms * 1000)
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
        except Exception:
            pass
        return float(cam.frame_rate_control_value_range[1])

    # ---- streaming --------------------------------------------------------------------
    def start(self, frames: int = 0) -> None:
        with self._lock:
            cam = self._require()
            if self._armed:
                return
            try:
                if not self._settings.hw_trigger:
                    cam.frames_per_trigger_zero_for_unlimited = max(0, int(frames))
                cam.arm(frames_to_buffer=self._buffer_frames)
            except Exception as exc:
                raise DeviceError(f"cannot start camera: {exc}") from exc
            self._armed = True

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
        try:
            frame = cam.get_pending_frame_or_null(timeout=timeout_s)
        except Exception as exc:
            if not self._armed:  # disarmed concurrently
                return None
            raise DeviceError(f"frame read failed: {exc}") from exc
        host_ns = time.perf_counter_ns()
        if frame is None:
            return None
        return CameraFrame(
            image=self._to_mono(frame.image),
            frame_count=frame.frame_count,
            cam_timestamp_ns=frame.timestamp_ns,
            host_time_ns=host_ns,
            roi=self._roi,
            exposure_ms=self._settings.exposure_ms,
        )

    @staticmethod
    def _request_mono(driver: Any, cam: Any) -> bool:
        """Let the driver turn a colour sensor's frames into one brightness channel. Falls back
        to the raw mosaic (converted here) on drivers without ``ColorSettings``."""
        for mode in ("mono", "raw"):
            try:
                cam.color_settings = driver.ColorSettings(mode=mode)
            except Exception:  # older driver: it only ever sends the raw mosaic
                return False
            if mode == "mono" and cam.color_format == "mono":
                return True
        return False

    def _to_mono(self, image: np.ndarray) -> np.ndarray:
        """Mono image of a frame: a Bayer mosaic (colour sensor) is averaged, an RGB image that
        a driver set to demosaic delivers is averaged over its channels."""
        if image.ndim == 3:
            return image.mean(axis=2).round().astype(image.dtype)
        if self._is_color and not self._driver_mono:
            return mosaic_to_mono(image)
        return image

    @property
    def stream_stats(self) -> dict[str, Any]:
        stats = self._cam.stream_stats if self._cam is not None else None
        if stats is None:
            return {
                "frames_complete": 0,
                "frames_missed": 0,
                "frames_truncated": 0,
                "frames_dropped_by_consumer": 0,
                "read_errors": 0,
                "measured_frame_rate_fps": None,
            }
        return {
            "frames_complete": stats.frames_complete,
            "frames_missed": stats.frames_missed,
            "frames_truncated": stats.frames_truncated,
            "frames_dropped_by_consumer": stats.frames_dropped_by_consumer,
            "read_errors": stats.read_errors,
            "measured_frame_rate_fps": stats.measured_frame_rate_fps,
        }
