"""Shared simulation bench: one world, one stage kinematics, one trigger link."""

from __future__ import annotations

import numpy as np

from oct_ui.core.simulation import SimulatedWorld, world_preset
from oct_ui.infrastructure.mocks.kinematics import StageKinematics
from oct_ui.infrastructure.mocks.trigger import TriggerLink


class SimulationBench:
    """Connects MockStage and MockCamera: the camera renders what the stage kinematics say.

    ``stage_kwargs`` go to :class:`StageKinematics` (accel_um_s2, ripple_rel, home_duration_s,
    ...), ``camera_kwargs`` to :class:`MockCamera`.
    """

    def __init__(
        self,
        world: SimulatedWorld | None = None,
        *,
        seed: int | None = None,
        stage_kwargs: dict | None = None,
        camera_kwargs: dict | None = None,
        sample_latency_s: float = 0.004,
        stage_scale: float = 1.0,
    ) -> None:
        self.world = world if world is not None else SimulatedWorld()
        #: true displacement per displacement reported by the stage (deliberate scale error)
        self.stage_scale = stage_scale
        self.rng = np.random.default_rng(seed)
        self.kinematics = StageKinematics(**(stage_kwargs or {}))
        self.trigger = TriggerLink()
        self.kinematics.on_trajectory = self.trigger.on_trajectory
        self.camera_kwargs = dict(camera_kwargs or {})
        self.sample_latency_s = sample_latency_s

    def set_world_preset(self, name: str) -> None:
        """Swap the simulated world (e.g. ``"laser_633"``); the next frame shows it."""
        self.world = world_preset(name)

    def make_stage(self):
        from oct_ui.infrastructure.mocks.mock_stage import MockStage

        return MockStage(self)

    def make_camera(self):
        from oct_ui.infrastructure.mocks.mock_camera import MockCamera

        return MockCamera(self, **self.camera_kwargs)
