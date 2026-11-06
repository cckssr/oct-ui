"""Bridges the stage worker thread and the stage panel. Enforces "home before moving"."""

from __future__ import annotations

import dataclasses
import time

from PySide6.QtCore import QObject, Signal

from oct_ui.core.models import StageStatus
from oct_ui.infrastructure.config import AppConfig
from oct_ui.infrastructure.devices.base import StageDevice
from oct_ui.infrastructure.logging import get_logger
from oct_ui.infrastructure.qt_threads import StageWorker
from oct_ui.ui.session_state import SessionState
from oct_ui.ui.widgets.stage_panel import StagePanel

_log = get_logger("stage_ctrl")
_TARGET_GRACE_S = 0.5  # a "not moving" status this soon after a move command may be stale


class StageController(QObject):
    status_updated = Signal(object)  # StageStatus
    attached_changed = Signal(bool)
    travel_changed = Signal(float, float)  # min_um, max_um of the connected stage
    message = Signal(str, str)  # level ("info" | "warning" | "error"), text
    failed = Signal(str)  # worker died (connection lost)
    stop_requested = Signal()  # the user pressed Stop (a running scan listens and aborts)

    def __init__(self, config: AppConfig, session: SessionState, parent: QObject | None = None):
        super().__init__(parent)
        self._cfg = config
        self._session = session
        self._worker: StageWorker | None = None
        self._status: StageStatus | None = None
        self._travel: tuple[float, float] | None = None
        self._panel: StagePanel | None = None
        self._locked = False
        # Last commanded target while a move is under way: rapid relative steps (key repeat)
        # add up on it instead of on the lagging polled position.
        self._target_um: float | None = None
        self._target_t = 0.0
        # The velocity field of the panel is the scan / continuous-move velocity. Plain
        # positioning moves (go-to, marks, steps) run faster; the device velocity is put back
        # once such a move is over, and until then the status reports the user's velocity.
        self._user_velocity_um_s = float(self._cfg.get("stage.default_velocity_um_s", 1000.0))
        self._fast_active = False
        self._velocity_pending = False  # status velocity may still be the fast one (not yet reset)

    # ---- state ---------------------------------------------------------------------------
    @property
    def worker(self) -> StageWorker | None:
        return self._worker

    @property
    def is_attached(self) -> bool:
        return self._worker is not None

    @property
    def status(self) -> StageStatus | None:
        return self._status

    @property
    def moves_allowed(self) -> bool:
        s = self._status
        return s is not None and s.is_homed and not s.is_homing

    @property
    def locked(self) -> bool:
        return self._locked

    def set_locked(self, locked: bool) -> None:
        """Manual moves, homing and velocity changes are ignored while a scan owns the stage."""
        self._locked = locked
        if locked:
            self._fast_active = self._velocity_pending = False  # the scan sets its velocities
        if self._panel is not None:
            self._panel.set_locked(locked)

    # ---- lifecycle -----------------------------------------------------------------------
    def attach(self, stage: StageDevice) -> None:
        self.detach()
        cfg = self._cfg.section("stage")
        worker = StageWorker(
            stage,
            poll_idle_s=cfg.get("poll_idle_s", 0.1),
            poll_moving_s=cfg.get("poll_moving_s", 0.05),
            parent=self,
        )
        worker.status_updated.connect(self._on_status)
        worker.command_failed.connect(self._on_command_failed)
        worker.failed.connect(self._on_failed)
        self._worker = worker
        self._fast_active = self._velocity_pending = False
        worker.set_velocity(self._user_velocity_um_s)
        worker.start()
        self.attached_changed.emit(True)

    def detach(self) -> None:
        worker, self._worker = self._worker, None
        self._status = None
        self._travel = None
        if worker is not None:
            worker.abort()
            worker.wait(5000)
            worker.deleteLater()
            self.attached_changed.emit(False)

    # ---- commands ------------------------------------------------------------------------
    def _guard_move(self) -> bool:
        if self._worker is None or self._locked:
            return False
        if not self.moves_allowed:
            self.message.emit("warning", self._cfg.message("home_required"))
            return False
        return True

    def home(self) -> None:
        if self._worker is not None and not self._locked:
            self._worker.home()
            self.message.emit("info", self._cfg.message("homing_started"))

    def move_to(self, position_um: float) -> None:
        if not self._guard_move():
            return
        assert self._status is not None
        target = min(max(position_um, self._status.min_um), self._status.max_um)
        self._target_um, self._target_t = target, time.monotonic()
        fast = self._positioning_velocity_um_s()
        if fast > self._user_velocity_um_s:
            self._fast_active = self._velocity_pending = True
            self._worker.move_to(target, fast)  # type: ignore[union-attr]
        else:
            self._worker.move_to(target)  # type: ignore[union-attr]

    def _positioning_velocity_um_s(self) -> float:
        st = self._cfg.section("stage")
        return float(
            min(
                st.get("positioning_velocity_um_s", 2600.0),
                st.get("max_velocity_um_s", 2600.0),
            )
        )

    def _restore_velocity(self) -> None:
        """Put the user's velocity back on the device after fast positioning moves."""
        if self._fast_active and self._worker is not None:
            self._fast_active = False
            self._worker.set_velocity(self._user_velocity_um_s)

    def move_by(self, distance_um: float) -> None:
        if not self._guard_move():
            return
        assert self._status is not None
        base = self._status.position_um
        if self._target_um is not None:
            base = self._target_um
        self.move_to(base + distance_um)

    def jog_step(self, direction: int, factor: float = 1.0) -> None:
        """One jog step (the panel's step size times ``factor``) in ``direction`` (+1 / -1)."""
        if self._panel is None:
            return
        st = self._cfg.section("stage")
        step = min(
            max(self._panel.jog_step_um() * factor, st.get("jog_step_min_um", 0.03)),
            st.get("jog_step_max_um", 5000.0),
        )
        self.move_by(direction * step)

    def goto_mark(self, number: int) -> bool:
        """Move to mark ``number`` (1-based, in list order); False if there is no such mark."""
        marks = self._session.marks
        if not 1 <= number <= len(marks) or not self._guard_move():
            return False
        if self._panel is not None:
            self._panel.select_mark(number - 1)
        self.move_to(marks[number - 1].position_um)
        return True

    def jog_start(self, direction: int) -> None:
        if self._guard_move():
            self._target_um = None
            self._restore_velocity()
            self._worker.jog(direction)  # type: ignore[union-attr]

    def jog_stop(self) -> None:
        """End of a continuous move (button or key released): stops the stage at once."""
        self._target_um = None
        if self._worker is not None and not self._locked:
            self._worker.stop()

    def stop(self) -> None:
        """Stop the stage immediately and abort a running scan / calibration / search."""
        self._target_um = None
        if self._worker is not None and not self._locked:
            self._worker.stop()  # priority path: never queued behind other commands
        self.stop_requested.emit()  # a running job stops the stage itself

    def set_velocity(self, velocity_um_s: float) -> None:
        if self._worker is not None and not self._locked:
            self._user_velocity_um_s = velocity_um_s
            if not self._fast_active:  # otherwise it is restored when the fast move is over
                self._worker.set_velocity(velocity_um_s)

    def add_mark_here(self, name: str) -> None:
        if self._status is not None:
            self._session.add_mark(name, self._status.position_um)

    # ---- worker signals (main thread) ----------------------------------------------------
    def _on_status(self, status: StageStatus) -> None:
        settled = not status.is_moving and time.monotonic() - self._target_t > _TARGET_GRACE_S
        if settled:
            self._target_um = None
            self._restore_velocity()
        user = self._user_velocity_um_s
        back_at_user_velocity = abs(status.velocity_um_s - user) <= max(0.5, 0.02 * user)
        if self._velocity_pending and not self._fast_active and back_at_user_velocity:
            self._velocity_pending = False
        if self._velocity_pending:
            status = dataclasses.replace(status, velocity_um_s=user)
        self._status = status
        if self._travel != (status.min_um, status.max_um):  # another stage type was connected
            self._travel = (status.min_um, status.max_um)
            self.travel_changed.emit(*self._travel)
        self.status_updated.emit(status)

    def _on_command_failed(self, text: str) -> None:
        self.message.emit("error", self._cfg.message("stage_command_failed", detail=text))

    def _on_failed(self, text: str) -> None:
        _log.error("stage worker failed: %s", text)
        self.failed.emit(text)

    # ---- panel binding -------------------------------------------------------------------
    def bind_panel(self, panel: StagePanel) -> None:
        self._panel = panel
        panel.home_requested.connect(self.home)
        panel.stop_requested.connect(self.stop)
        panel.goto_requested.connect(self.move_to)
        panel.jog_step_requested.connect(self.move_by)
        panel.jog_started.connect(self.jog_start)
        panel.jog_stopped.connect(self.jog_stop)
        panel.velocity_edited.connect(self.set_velocity)
        panel.mark_add_requested.connect(self.add_mark_here)
        panel.mark_goto_requested.connect(self.move_to)
        panel.mark_delete_requested.connect(self._session.remove_mark)
        self.status_updated.connect(panel.show_status)
        self.attached_changed.connect(lambda on, p=panel: None if on else p.show_status(None))
        self._session.marks_changed.connect(lambda p=panel: p.set_marks(self._session.marks))
        panel.set_marks(self._session.marks)
