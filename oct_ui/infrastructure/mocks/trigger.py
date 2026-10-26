"""Simulated KDC101 TRIG1 -> camera trigger input link.

The pulse times are derived from the stage kinematics: a pulse is emitted whenever the
actual stage position crosses ``start + i * step`` (forward) or ``start - i * step``
(backward), for ``i`` in ``range(num_pulses)``.
"""

from __future__ import annotations

import threading
import time

import numpy as np

from oct_ui.core.models import STAGE_NM_PER_COUNT, TriggerSettings
from oct_ui.infrastructure.mocks.kinematics import Trajectory


class TriggerLink:
    """Time-ordered log of trigger pulses (``perf_counter`` seconds)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._settings: TriggerSettings | None = None
        self._times = np.empty(0)

    @property
    def settings(self) -> TriggerSettings | None:
        with self._lock:
            return self._settings

    def configure(self, settings: TriggerSettings | None) -> None:
        with self._lock:
            self._settings = settings
            self._drop_future(time.perf_counter())

    def _drop_future(self, now: float) -> None:
        self._times = self._times[self._times <= now]

    def on_trajectory(self, traj: Trajectory) -> None:
        """Replace all not yet emitted pulses by those of the new trajectory."""
        with self._lock:
            now = time.perf_counter()
            self._drop_future(now)
            s = self._settings
            if s is None or s.num_pulses <= 0:
                return
            step_um = s.step_counts * STAGE_NM_PER_COUNT * 1e-3
            idx = np.arange(s.num_pulses)
            targets = s.start_um + (idx if s.forward else -idx) * step_um
            times = traj.crossing_times(targets, s.forward)
            times = times[times > now - 1e-6]
            self._times = np.concatenate([self._times, times])

    def total(self) -> int:
        """Number of pulses emitted or scheduled so far."""
        with self._lock:
            return len(self._times)

    def emitted(self, now: float | None = None) -> int:
        now = time.perf_counter() if now is None else now
        with self._lock:
            return int(np.searchsorted(self._times, now, side="right"))

    def time_of(self, index: int) -> float | None:
        """Time of pulse ``index`` (0-based), None if not (yet) scheduled."""
        with self._lock:
            return float(self._times[index]) if index < len(self._times) else None
