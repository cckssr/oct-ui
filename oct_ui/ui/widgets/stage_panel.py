"""Stage control panel: position, homing, go-to, jog, velocity and named marks."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt, Signal
from PySide6.QtWidgets import QGroupBox, QListWidgetItem, QWidget

from oct_ui.core.models import StageStatus
from oct_ui.infrastructure.config import AppConfig
from oct_ui.pyqt.stage_panel_ui import Ui_StagePanel
from oct_ui.ui.i18n import apply_strings
from oct_ui.ui.session_state import StageMark

_STATE_COLORS = {"unhomed": "#d03030", "busy": "#c08000", "ready": "#208040", "off": ""}


class StagePanel(QGroupBox):
    """View only: emits user intents, shows the live stage status."""

    home_requested = Signal()
    stop_requested = Signal()
    goto_requested = Signal(float)
    jog_step_requested = Signal(float)  # signed distance in um
    jog_started = Signal(int)  # +1 / -1, while the button is held
    jog_stopped = Signal()
    velocity_edited = Signal(float)
    mark_add_requested = Signal(str)
    mark_goto_requested = Signal(float)
    mark_delete_requested = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ui = Ui_StagePanel()
        self.ui.setupUi(self)
        self._config: AppConfig | None = None
        ui = self.ui
        ui.buttonHome.clicked.connect(self.home_requested)
        ui.buttonStop.clicked.connect(self.stop_requested)
        ui.buttonGoTo.clicked.connect(self._on_goto)
        ui.spinTarget.editingFinished.connect(self._on_target_enter)
        ui.spinTarget.installEventFilter(self)  # Enter in the field starts the move
        ui.editMarkName.returnPressed.connect(
            lambda: self.mark_add_requested.emit(ui.editMarkName.text())
        )
        ui.buttonJogMinus.clicked.connect(
            lambda: self.jog_step_requested.emit(-ui.spinJogStep.value())
        )
        ui.buttonJogPlus.clicked.connect(
            lambda: self.jog_step_requested.emit(ui.spinJogStep.value())
        )
        ui.buttonJogContMinus.pressed.connect(lambda: self.jog_started.emit(-1))
        ui.buttonJogContPlus.pressed.connect(lambda: self.jog_started.emit(+1))
        ui.buttonJogContMinus.released.connect(self.jog_stopped)
        ui.buttonJogContPlus.released.connect(self.jog_stopped)
        ui.spinVelocity.valueChanged.connect(self.velocity_edited)
        ui.buttonMarkAdd.clicked.connect(
            lambda: self.mark_add_requested.emit(ui.editMarkName.text())
        )
        ui.buttonMarkGoto.clicked.connect(self._on_mark_goto)
        ui.buttonMarkDelete.clicked.connect(self._on_mark_delete)
        ui.listMarks.itemDoubleClicked.connect(lambda _i: self._on_mark_goto())
        self._user_edited_target = False
        self._active = False
        self._homed = False
        self._locked = False
        self.set_active(False)

    def set_travel_range(self, min_um: float, max_um: float) -> None:
        """Limits of the connected stage for the target position."""
        self.ui.spinTarget.blockSignals(True)
        self.ui.spinTarget.setRange(min_um, max_um)
        self.ui.spinTarget.blockSignals(False)

    def apply_config(self, config: AppConfig) -> None:
        self._config = config
        apply_strings(self, config.section("ui").get("stage_panel", {}))
        st = config.section("stage")
        ui = self.ui
        ui.spinTarget.setRange(st.get("min_um", 0.0), st.get("max_um", 25_000.0))
        ui.spinJogStep.setValue(st.get("jog_step_um", 50.0))
        ui.spinJogStep.setRange(st.get("jog_step_min_um", 0.03), st.get("jog_step_max_um", 5000.0))
        ui.spinVelocity.setRange(
            st.get("min_velocity_um_s", 1.0), st.get("max_velocity_um_s", 2600.0)
        )
        ui.spinVelocity.blockSignals(True)
        ui.spinVelocity.setValue(st.get("default_velocity_um_s", 1000.0))
        ui.spinVelocity.blockSignals(False)
        font = ui.valuePosition.font()
        font.setPointSize(font.pointSize() + 8)
        font.setBold(True)
        ui.valuePosition.setFont(font)
        self.show_status(None)

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802
        """Enter / Return in the target field moves there, like the *Fahren* button."""
        if (
            obj is self.ui.spinTarget
            and event.type() == QEvent.Type.KeyPress
            and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)  # type: ignore[attr-defined]
            and not (event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier)  # type: ignore[attr-defined]
        ):
            self.ui.spinTarget.interpretText()
            self._on_goto()
            self.ui.spinTarget.selectAll()
            return True
        return super().eventFilter(obj, event)

    # ---- keyboard shortcut support ---------------------------------------------------------
    def jog_step_um(self) -> float:
        return self.ui.spinJogStep.value()

    def focus_target(self) -> None:
        """Put the cursor into the target field with its text selected (type, Enter = go)."""
        spin = self.ui.spinTarget
        if spin.isEnabled():
            spin.setFocus(Qt.FocusReason.ShortcutFocusReason)
            spin.selectAll()
            self._user_edited_target = True  # keep the status updates away from the field

    def focus_mark_name(self) -> None:
        edit = self.ui.editMarkName
        if edit.isEnabled():
            edit.setFocus(Qt.FocusReason.ShortcutFocusReason)
            edit.selectAll()

    def show_continuous_key(self, direction: int) -> None:
        """Show the continuous-move button as pressed while its key is held (0: none)."""
        self.ui.buttonJogContPlus.setDown(direction > 0)
        self.ui.buttonJogContMinus.setDown(direction < 0)

    def select_mark(self, index: int) -> None:
        if 0 <= index < self.ui.listMarks.count():
            self.ui.listMarks.setCurrentRow(index)

    def _on_goto(self) -> None:
        self._user_edited_target = False
        self.goto_requested.emit(self.ui.spinTarget.value())

    def _on_target_enter(self) -> None:
        self._user_edited_target = True

    def _on_mark_goto(self) -> None:
        item = self.ui.listMarks.currentItem()
        if item is not None:
            self.mark_goto_requested.emit(item.data(Qt.ItemDataRole.UserRole + 1))

    def _on_mark_delete(self) -> None:
        item = self.ui.listMarks.currentItem()
        if item is not None:
            self.mark_delete_requested.emit(item.data(Qt.ItemDataRole.UserRole))

    def set_locked(self, locked: bool) -> None:
        """While a scan owns the stage only *Stopp* stays usable (it aborts the scan)."""
        self._locked = locked
        self.set_active(self._active, self._homed)

    def set_active(self, active: bool, homed: bool = False) -> None:
        """Enable controls; motion controls additionally need a homed stage."""
        self._active, self._homed = active, homed
        ui = self.ui
        stop_enabled = active
        if self._locked:
            active = False
        for w in (ui.buttonHome, ui.buttonStop, ui.spinVelocity, ui.spinJogStep):
            w.setEnabled(active)
        ui.buttonStop.setEnabled(stop_enabled)
        for w in (
            ui.spinTarget,
            ui.buttonGoTo,
            ui.buttonJogMinus,
            ui.buttonJogPlus,
            ui.buttonJogContMinus,
            ui.buttonJogContPlus,
            ui.buttonMarkGoto,
        ):
            w.setEnabled(active and homed)
        for w in (ui.buttonMarkAdd, ui.buttonMarkDelete, ui.editMarkName, ui.listMarks):
            w.setEnabled(active)

    def show_status(self, status: StageStatus | None) -> None:
        cfg = self._config
        if cfg is None:
            return
        ui = self.ui
        if status is None:
            ui.valuePosition.setText("-")
            ui.valueHomeState.setText(cfg.text("states.disconnected"))
            ui.valueHomeState.setStyleSheet("")
            self.set_active(False)
            return
        ui.valuePosition.setText(cfg.text("stage_panel.position_format", v=status.position_um))
        if status.is_homing:
            key, color = "stage_panel.state_homing", "busy"
        elif not status.is_homed:
            key, color = "stage_panel.state_unhomed", "unhomed"
        elif status.is_moving:
            key, color = "stage_panel.state_moving", "busy"
        else:
            key, color = "stage_panel.state_ready", "ready"
        ui.valueHomeState.setText(cfg.text(key))
        css = f"color: {_STATE_COLORS[color]}; font-weight: bold;" if _STATE_COLORS[color] else ""
        ui.valueHomeState.setStyleSheet(css)
        self.set_active(True, homed=status.is_homed and not status.is_homing)
        ui.buttonHome.setEnabled(not status.is_homing and not self._locked)
        if not ui.spinVelocity.hasFocus():
            ui.spinVelocity.blockSignals(True)
            ui.spinVelocity.setValue(status.velocity_um_s)
            ui.spinVelocity.blockSignals(False)
        if not self._user_edited_target and not ui.spinTarget.hasFocus():
            ui.spinTarget.blockSignals(True)
            ui.spinTarget.setValue(status.position_um)
            ui.spinTarget.blockSignals(False)

    def set_target(self, position_um: float) -> None:
        self.ui.spinTarget.setValue(position_um)

    def set_marks(self, marks: list[StageMark]) -> None:
        cfg = self._config
        lst = self.ui.listMarks
        lst.clear()
        for m in marks:
            text = (
                cfg.text("stage_panel.mark_format", name=m.name, v=m.position_um) if cfg else m.name
            )
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, m.name)
            item.setData(Qt.ItemDataRole.UserRole + 1, m.position_um)
            lst.addItem(item)
