"""Device discovery and device factory (real or simulated)."""

from __future__ import annotations

import sys
from dataclasses import dataclass

from oct_ui.infrastructure.config import AppConfig
from oct_ui.infrastructure.devices.base import CameraDevice, StageDevice
from oct_ui.infrastructure.logging import get_logger

_log = get_logger("discovery")


@dataclass(frozen=True)
class FoundDevice:
    serial: str
    description: str


CAMERA_BACKENDS = ("tsi_camera", "thorlabs_sdk")


def _is_windows() -> bool:
    return sys.platform == "win32"


def camera_backend(config: AppConfig) -> str:
    """Camera driver to use: ``camera.backend`` of the config. ``auto`` picks the official
    Thorlabs SDK on Windows when its Python package is installed (the camera keeps its Thorlabs
    driver) and the own libusb driver ``tsi_camera`` everywhere else."""
    from oct_ui.infrastructure.devices import thorlabs_sdk_camera

    choice = str(config.get("camera.backend", "auto"))
    if choice in CAMERA_BACKENDS:
        return choice
    if choice != "auto":
        _log.warning("unknown camera.backend %r, using auto", choice)
    return "thorlabs_sdk" if _is_windows() and thorlabs_sdk_camera.sdk_installed() else "tsi_camera"


def list_cameras(config: AppConfig | None = None) -> list[FoundDevice]:
    """Connected Thorlabs scientific cameras (empty if the driver/backend is unavailable)."""
    try:
        if config is not None and camera_backend(config) == "thorlabs_sdk":
            from oct_ui.infrastructure.devices.thorlabs_sdk_camera import list_serials

            dll_dir = config.get("camera.sdk_dll_dir") or None
            return [FoundDevice(s, f"Thorlabs ({s})") for s in list_serials(dll_dir)]
        from tsi_camera import discover_available_cameras

        return [FoundDevice(str(s), f"{m} ({s})") for _pid, s, m in discover_available_cameras()]
    except Exception as exc:
        _log.warning("camera discovery failed: %s", exc)
        return []


def list_stages(backend: str = "auto") -> list[FoundDevice]:
    """Connected KDC101 serial numbers (empty if pylablib/FTDI is unavailable)."""
    try:
        from oct_ui.infrastructure.devices import kinesis_link

        return [
            FoundDevice(p.serial, f"{p.description} ({p.serial})")
            for p in kinesis_link.list_ports(backend)
        ]
    except Exception as exc:
        _log.warning("stage discovery failed: %s", exc)
        return []


@dataclass
class DeviceSet:
    """Unopened camera + stage (+ the simulation bench when simulating)."""

    camera: CameraDevice
    stage: StageDevice
    simulated: bool
    bench: object | None = None


def create_devices(config: AppConfig, simulate: bool) -> DeviceSet:
    """Build the (not yet opened) devices. Real adapters are only imported when needed."""
    if simulate:
        from oct_ui.core.simulation import world_preset
        from oct_ui.infrastructure.mocks import SimulationBench

        sim = config.section("simulation")
        bench = SimulationBench(
            world=world_preset(sim.get("world_preset", "default")),
            stage_scale=1.0 + float(sim.get("stage_scale_error_rel", 0.0)),
            stage_kwargs={
                "home_duration_s": sim.get("home_duration_s", 2.0),
                "accel_um_s2": sim.get("accel_um_s2", 4000.0),
                "ripple_rel": sim.get("ripple_rel", 0.02),
                "velocity_um_s": config.get("stage.default_velocity_um_s", 1000.0),
                "max_velocity_um_s": config.get("stage.max_velocity_um_s", 2600.0),
                "min_um": config.get("stage.min_um", 0.0),
                "max_um": config.get("stage.max_um", 25_000.0),
            },
            camera_kwargs={"large_roi_fps": sim.get("large_roi_fps", 40.0)},
        )
        return DeviceSet(bench.make_camera(), bench.make_stage(), True, bench)

    from oct_ui.infrastructure.devices.kdc101_stage import Kdc101Stage

    return DeviceSet(
        create_camera(config),
        Kdc101Stage(
            min_um=config.get("stage.min_um", 0.0),
            max_um=config.get("stage.max_um", 25_000.0),
            default_velocity_um_s=config.get("stage.default_velocity_um_s", 1000.0),
            backend=config.get("stage.backend", "auto"),
            model=config.get("stage.model", "auto"),
        ),
        False,
    )


def create_camera(config: AppConfig) -> CameraDevice:
    """The real camera adapter of the configured backend (not yet opened)."""
    buffer_frames = config.get("camera.buffer_frames", 16)
    backend = camera_backend(config)
    _log.info("camera backend: %s", backend)
    if backend == "thorlabs_sdk":
        from oct_ui.infrastructure.devices.thorlabs_sdk_camera import ThorlabsSdkCameraDevice

        return ThorlabsSdkCameraDevice(
            buffer_frames=buffer_frames, dll_dir=config.get("camera.sdk_dll_dir") or None
        )
    from oct_ui.infrastructure.devices.tsi_camera_device import TsiCameraDevice

    return TsiCameraDevice(buffer_frames=buffer_frames)
