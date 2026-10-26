"""Bridges the stage worker thread and the stage panel. Enforces "home before moving"."""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from oct_ui.core.models import StageStatus
from oct_ui.infrastructure.config import AppConfig
from oct_ui.infrastructure.devices.base import StageDevice
from oct_ui.infrastructure.logging import get_logger
from oct_ui.infrastructure.qt_threads import StageWorker
from oct_ui.ui.session_state import SessionState
from oct_ui.ui.widgets.stage_panel import StagePanel

_log = get_logger("stage_ctrl")


class StageController(QObject):
    status_updated = Signal(object)  # StageStatus
    attached_changed = Signal(bool)
    message = Signal(str, str)  # level ("info" | "warning" | "error"), text
    failed = Signal(str)  # worker died (connection lost)
    stop_requested = Signal()  # the user pressed Stop (a running scan listens and aborts)

    def __init__(self, config: AppConfig, session: SessionState, parent: QObject | None = None):
        super().__init__(parent)
        self._cfg = config
        self._session = session
        self._worker: StageWorker | None = None
        self._status: StageStatus | None = None
        self._panel: StagePanel | None = None
        self._locked = False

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
        worker.set_velocity(cfg.get("default_velocity_um_s", 1000.0))
        worker.start()
        self.attached_changed.emit(True)

    def detach(self) -> None:
        worker, self._worker = self._worker, None
        self._status = None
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
        self._worker.move_to(target)  # type: ignore[union-attr]

    def move_by(self, distance_um: float) -> None:
        if not self._guard_move():
            return
        assert self._status is not None
        self.move_to(self._status.position_um + distance_um)

    def jog_start(self, direction: int) -> None:
        if self._guard_move():
            self._worker.jog(direction)  # type: ignore[union-attr]

    def stop(self) -> None:
        self.stop_requested.emit()
        if self._worker is not None and not self._locked:
            self._worker.stop()  # during a scan the scan engine stops the stage itself

    def set_velocity(self, velocity_um_s: float) -> None:
        if self._worker is not None and not self._locked:
            self._worker.set_velocity(velocity_um_s)

    def add_mark_here(self, name: str) -> None:
        if self._status is not None:
            self._session.add_mark(name, self._status.position_um)

    # ---- worker signals (main thread) ----------------------------------------------------
    def _on_status(self, status: StageStatus) -> None:
        self._status = status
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
        panel.jog_stopped.connect(self.stop)
        panel.velocity_edited.connect(self.set_velocity)
        panel.mark_add_requested.connect(self.add_mark_here)
        panel.mark_goto_requested.connect(self.move_to)
        panel.mark_delete_requested.connect(self._session.remove_mark)
        self.status_updated.connect(panel.show_status)
        self.attached_changed.connect(lambda on, p=panel: None if on else p.show_status(None))
        self._session.marks_changed.connect(lambda p=panel: p.set_marks(self._session.marks))
        panel.set_marks(self._session.marks)
