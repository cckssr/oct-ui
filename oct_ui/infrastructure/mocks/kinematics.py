"""Stage kinematics for the simulation: trapezoidal profile, velocity ripple, encoder counts.

The state is a piecewise-constant-acceleration *trajectory* evaluated analytically at any
``time.perf_counter()`` instant, so the position can be read from any thread at any time
(the camera mock samples it at exposure mid-points, the trigger link inverts it).
"""

from __future__ import annotations

import math
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from oct_ui.core.models import STAGE_NM_PER_COUNT

_EPS = 1e-12


@dataclass(frozen=True)
class Trajectory:
    """Phases of constant acceleration starting at absolute time ``t0`` (seconds)."""

    t0: float
    starts: np.ndarray  # (n,) phase start, relative to t0
    p: np.ndarray  # (n,) ideal position at phase start
    v: np.ndarray  # (n,) velocity at phase start
    a: np.ndarray  # (n,) acceleration
    ripple_rel: float = 0.0
    ripple_hz: float = 7.0

    @classmethod
    def build(
        cls,
        t0: float,
        p0: float,
        v0: float,
        phases: list[tuple[float, float]],
        ripple_rel: float = 0.0,
        ripple_hz: float = 7.0,
    ) -> Trajectory:
        """``phases`` = [(duration_s, acceleration_um_s2), ...]; at rest afterwards."""
        starts, ps, vs, accs = [0.0], [p0], [v0], []
        t, p, v = 0.0, p0, v0
        for duration, a in phases:
            duration = max(duration, 0.0)
            accs.append(a)
            p += v * duration + 0.5 * a * duration**2
            v += a * duration
            t += duration
            starts.append(t)
            ps.append(p)
            vs.append(v)
        accs.append(0.0)
        vs[-1] = 0.0  # numerical noise: at rest after the last phase
        return cls(
            t0,
            np.asarray(starts),
            np.asarray(ps),
            np.asarray(vs),
            np.asarray(accs),
            ripple_rel,
            ripple_hz,
        )

    @property
    def duration_s(self) -> float:
        return float(self.starts[-1])

    @property
    def end_time(self) -> float:
        return self.t0 + self.duration_s

    @property
    def end_position_um(self) -> float:
        return float(self.p[-1])

    def _ideal(self, t: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        tau = np.maximum(np.asarray(t, dtype=np.float64) - self.t0, 0.0)
        idx = np.clip(np.searchsorted(self.starts, tau, side="right") - 1, 0, len(self.starts) - 1)
        dt = tau - self.starts[idx]
        pos = self.p[idx] + self.v[idx] * dt + 0.5 * self.a[idx] * dt**2
        vel = self.v[idx] + self.a[idx] * dt
        return pos, vel

    def evaluate(self, t: np.ndarray | float) -> tuple[np.ndarray, np.ndarray]:
        """Actual (position_um, velocity_um_s) including the velocity ripple."""
        t = np.asarray(t, dtype=np.float64)
        pos, vel = self._ideal(t)
        if self.ripple_rel:
            w = 2.0 * math.pi * self.ripple_hz
            tau = np.maximum(t - self.t0, 0.0)
            pos = pos + self.ripple_rel * vel / w * np.sin(w * tau)
            vel = vel * (1.0 + self.ripple_rel * np.cos(w * tau))
        return pos, vel

    def crossing_times(self, targets_um: np.ndarray, forward: bool) -> np.ndarray:
        """Absolute times at which the actual position crosses each target while moving in
        the given direction (positions never reached or approached the wrong way are skipped)."""
        targets = np.asarray(targets_um, dtype=np.float64)
        found: list[np.ndarray] = []
        for k in range(len(self.starts) - 1):
            lo_t, hi_t = self.t0 + self.starts[k], self.t0 + self.starts[k + 1]
            if hi_t - lo_t < _EPS:
                continue
            p_lo = float(self.evaluate(lo_t)[0])
            p_hi = float(self.evaluate(hi_t)[0])
            if (p_hi > p_lo) != forward or abs(p_hi - p_lo) < _EPS:
                continue
            a_pos, b_pos = (p_lo, p_hi) if forward else (p_hi, p_lo)
            sel = targets[(targets > a_pos) & (targets <= b_pos)]
            if sel.size == 0:
                continue
            lo = np.full(sel.shape, lo_t)
            hi = np.full(sel.shape, hi_t)
            for _ in range(48):
                mid = 0.5 * (lo + hi)
                reached = self.evaluate(mid)[0] >= sel if forward else self.evaluate(mid)[0] <= sel
                hi = np.where(reached, mid, hi)
                lo = np.where(reached, lo, mid)
            found.append(hi)
        return np.sort(np.concatenate(found)) if found else np.empty(0)


def _decel_phase(v0: float, accel: float) -> list[tuple[float, float]]:
    if abs(v0) < _EPS:
        return []
    return [(abs(v0) / accel, -math.copysign(accel, v0))]


def _trapezoid(distance: float, vmax: float, accel: float) -> list[tuple[float, float]]:
    """Phases for a rest-to-rest move over signed ``distance``."""
    s = math.copysign(1.0, distance)
    d = abs(distance)
    if d < _EPS:
        return []
    ramp_d = vmax**2 / accel
    if d <= ramp_d:
        t = math.sqrt(d / accel)
        return [(t, s * accel), (t, -s * accel)]
    t_ramp = vmax / accel
    return [(t_ramp, s * accel), ((d - ramp_d) / vmax, 0.0), (t_ramp, -s * accel)]


class StageKinematics:
    """Simulated MTS25-Z8 motion. All methods are thread-safe."""

    def __init__(
        self,
        *,
        accel_um_s2: float = 4000.0,
        max_velocity_um_s: float = 2600.0,
        velocity_um_s: float = 1000.0,
        ripple_rel: float = 0.02,
        ripple_hz: float = 7.3,
        home_duration_s: float = 2.0,
        min_um: float = 0.0,
        max_um: float = 25_000.0,
        initial_um: float = 1000.0,
        nm_per_count: float = STAGE_NM_PER_COUNT,
    ) -> None:
        self.accel_um_s2 = accel_um_s2
        self.max_velocity_um_s = max_velocity_um_s
        self.velocity_um_s = min(velocity_um_s, max_velocity_um_s)
        self.ripple_rel = ripple_rel
        self.ripple_hz = ripple_hz
        self.home_duration_s = home_duration_s
        self.min_um = min_um
        self.max_um = max_um
        self.nm_per_count = nm_per_count
        self._lock = threading.RLock()
        self._traj = Trajectory.build(time.perf_counter(), initial_um, 0.0, [])
        self._homed = False
        self._homing_until: float | None = None
        #: called as ``listener(trajectory)`` (under the lock) whenever the motion changes
        self.on_trajectory: Callable[[Trajectory], None] | None = None

    # ---- queries ---------------------------------------------------------------------
    def _update_homing(self, now: float) -> None:
        if self._homing_until is not None and now >= self._homing_until:
            self._homed = True
            self._homing_until = None

    def position_at(self, t: float) -> float:
        """True (unquantised) position at absolute time ``t`` (perf_counter seconds)."""
        with self._lock:
            return float(self._traj.evaluate(t)[0])

    def velocity_at(self, t: float) -> float:
        with self._lock:
            return float(self._traj.evaluate(t)[1])

    def quantise_um(self, position_um: float) -> float:
        """Round to the encoder resolution."""
        return round(position_um * 1e3 / self.nm_per_count) * self.nm_per_count * 1e-3

    def encoder_position_um(self, t: float | None = None) -> float:
        t = time.perf_counter() if t is None else t
        return self.quantise_um(self.position_at(t))

    def is_moving(self, now: float | None = None) -> bool:
        now = time.perf_counter() if now is None else now
        with self._lock:
            self._update_homing(now)
            return now < self._traj.end_time

    def is_homing(self) -> bool:
        with self._lock:
            self._update_homing(time.perf_counter())
            return self._homing_until is not None

    def is_homed(self) -> bool:
        with self._lock:
            self._update_homing(time.perf_counter())
            return self._homed

    # ---- commands --------------------------------------------------------------------
    def _snapshot(self, now: float) -> tuple[float, float]:
        """Actual position and ideal velocity (the ripple restarts with every new trajectory)."""
        pos = float(self._traj.evaluate(now)[0])
        vel = float(self._traj._ideal(np.asarray(now))[1])
        return pos, vel

    def _set(self, traj: Trajectory) -> None:
        self._traj = traj
        if self.on_trajectory is not None:
            self.on_trajectory(traj)

    def _build(self, now: float, p0: float, v0: float, phases: list[tuple[float, float]]):
        return Trajectory.build(now, p0, v0, phases, self.ripple_rel, self.ripple_hz)

    def home(self) -> None:
        with self._lock:
            now = time.perf_counter()
            p0, _ = self._snapshot(now)
            duration = max(self.home_duration_s, 1e-3)
            self._homed = False
            self._homing_until = now + duration
            self._set(Trajectory.build(now, p0, -p0 / duration, [(duration, 0.0)]))

    def move_to(self, target_um: float) -> None:
        if not (self.min_um - 1e-9 <= target_um <= self.max_um + 1e-9):
            raise ValueError(f"target {target_um:.3f} um outside [{self.min_um}, {self.max_um}]")
        with self._lock:
            now = time.perf_counter()
            self._update_homing(now)
            if self._homing_until is not None:
                raise RuntimeError("stage is homing")
            p, v = self._snapshot(now)
            phases = _decel_phase(v, self.accel_um_s2)
            p_stop = p + (v * abs(v) / (2.0 * self.accel_um_s2) if phases else 0.0)
            phases += _trapezoid(target_um - p_stop, self.velocity_um_s, self.accel_um_s2)
            self._set(self._build(now, p, v, phases))

    def move_by(self, distance_um: float) -> None:
        with self._lock:
            target = self._traj.end_position_um + distance_um
        self.move_to(target)

    def jog(self, direction: int) -> None:
        self.move_to(self.max_um if direction > 0 else self.min_um)

    def stop(self, immediate: bool = False) -> None:
        """Stop the motion: ``immediate`` halts abruptly at the current position (like the
        KDC101's immediate stop), otherwise the stage decelerates with the profile."""
        with self._lock:
            now = time.perf_counter()
            self._update_homing(now)
            if self._homing_until is not None:
                self._homing_until = None  # aborted: stays un-homed
            p, v = self._snapshot(now)
            if immediate:
                self._set(self._build(now, p, 0.0, []))
            else:
                self._set(self._build(now, p, v, _decel_phase(v, self.accel_um_s2)))

    def set_velocity(self, velocity_um_s: float, accel_um_s2: float | None = None) -> None:
        with self._lock:
            self.velocity_um_s = float(np.clip(velocity_um_s, 1.0, self.max_velocity_um_s))
            if accel_um_s2 is not None:
                self.accel_um_s2 = max(float(accel_um_s2), 1.0)
