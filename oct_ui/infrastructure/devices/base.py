"""Device interfaces implemented by both the real adapters and the mocks."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from oct_ui.core.models import (
    CameraFrame,
    CameraInfo,
    CameraSettings,
    StageSample,
    StageStatus,
    TriggerSettings,
)


class DeviceError(RuntimeError):
    """Raised by device adapters for communication, limit or state errors."""


class DeviceNotAvailableError(DeviceError):
    """The device (or its driver / USB backend) is not available."""


@runtime_checkable
class CameraDevice(Protocol):
    """Camera adapter. ``read_frame`` is called from one thread; control calls may come
    from another, so implementations must serialise ``apply``/``start``/``stop``."""

    @property
    def info(self) -> CameraInfo: ...

    @property
    def is_open(self) -> bool: ...

    @property
    def settings(self) -> CameraSettings:
        """Currently active settings (actual values, ROI always explicit)."""
        ...

    def open(self) -> None: ...

    def close(self) -> None: ...

    def apply(self, settings: CameraSettings) -> CameraSettings:
        """Apply settings and return the *actual* values after snapping/clamping."""
        ...

    def exposure_range_ms(self) -> tuple[float, float]: ...

    def max_frame_rate_fps(self) -> float:
        """Highest frame rate for the current ROI and exposure."""
        ...

    def start(self, frames: int = 0) -> None:
        """Start streaming (``frames`` = 0: continuous, else that many frames)."""
        ...

    def stop(self) -> None: ...

    def read_frame(self, timeout_s: float = 0.5) -> CameraFrame | None:
        """Next frame or None on timeout. ``host_time_ns`` is stamped on receipt."""
        ...

    @property
    def stream_stats(self) -> dict[str, Any]:
        """Counters: frames_complete, frames_missed, frames_dropped_by_consumer,
        frames_truncated, read_errors, measured_frame_rate_fps (None if unknown)."""
        ...


@runtime_checkable
class StageDevice(Protocol):
    """Linear stage adapter, positions in micrometres. Thread-safe."""

    @property
    def model(self) -> str | None:
        """Product name of the connected stage (known after ``open``), None if unknown."""
        ...

    @property
    def is_open(self) -> bool: ...

    def open(self) -> None: ...

    def close(self) -> None: ...

    def home(self) -> None:
        """Start homing (non-blocking; poll ``status().is_homing``)."""
        ...

    def move_to(self, position_um: float) -> None:
        """Start an absolute move (non-blocking)."""
        ...

    def move_by(self, distance_um: float) -> None: ...

    def jog(self, direction: int) -> None:
        """Move continuously towards +1 / -1 until ``stop()`` or the limit."""
        ...

    def stop(self) -> None: ...

    def set_velocity(self, velocity_um_s: float, accel_um_s2: float | None = None) -> None: ...

    def status(self) -> StageStatus: ...

    def sample(self) -> StageSample:
        """Fast position read stamped with request/reply ``perf_counter_ns``."""
        ...

    def configure_trigger(self, settings: TriggerSettings | None) -> None:
        """Arm the position-step trigger output (None disables it)."""
        ...

    def wait_until_stopped(self, timeout_s: float = 60.0) -> bool:
        """Block until no motion/homing is active; False on timeout."""
        ...
