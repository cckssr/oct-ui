"""Application-wide keyboard shortcuts (see ``docs/SHORTCUTS.md``).

Why an application event filter instead of ``QShortcut``/``QAction``: line edits and spin boxes
claim many key combinations (Alt+Arrows move the cursor by words, arrows step the value) by
accepting the ``ShortcutOverride`` event, so a ``QShortcut`` never fires while one of them has
the focus. The filter sees the event before the widget, accepts the override for its own
bindings and acts on the key press, so every binding works with any widget focused.

Key presses and releases are matched on ``event.key()`` and the modifiers (never on the text,
which is composed on macOS when Option is held); auto-repeat is ignored for everything except
the exposure keys. The *continuous move* is bound to the physical key: the stage stops the
moment the key (or one of its modifiers) is released, the window loses the focus or Esc is hit.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QGuiApplication, QKeyEvent
from PySide6.QtWidgets import QApplication, QWidget

from oct_ui.infrastructure.config import AppConfig
from oct_ui.infrastructure.logging import get_logger
from oct_ui.ui.context import AppContext
from oct_ui.ui.shortcuts import (
    Chord,
    canonical_key,
    chord_for_key,
    chord_from_event,
    chord_from_string,
    modifier_key,
    modifier_value,
)

_log = get_logger("shortcut_ctrl")
_K = Qt.Key
_M = Qt.KeyboardModifier


@dataclass(frozen=True)
class _Binding:
    chord: Chord
    action: str
    arg: Any = None


@dataclass
class _Hold:
    """A continuous move that lasts while its key is held."""

    key: int
    release_keys: tuple[int, ...]  # the key and the modifier keys of the binding
    direction: int


class ShortcutController(QObject):
    """Installs the application event filter and dispatches the bindings of the config.

    ``host`` is the main window: it provides ``ui`` (panels, tab widget) and the helpers
    ``select_tab``, ``toggle_dock``, ``open_measurement``, ``save_preset_dialog``,
    ``toggle_shortcut_help``, ``focus_stage_target`` and ``focus_mark_name``.
    """

    def __init__(
        self, config: AppConfig, context: AppContext, host: QWidget, parent: QObject | None = None
    ) -> None:
        super().__init__(parent if parent is not None else host)
        self._cfg = config
        self._ctx = context
        self._host = host
        self._hold: _Hold | None = None
        self._installed = False
        self._bindings: dict[Chord, _Binding] = {}
        self._actions: dict[str, tuple[Callable[[Any], None], Callable[[], bool]]] = {}
        self._register_actions()
        self._build_bindings()

    # ---- life cycle ----------------------------------------------------------------------
    def install(self) -> None:
        app = QApplication.instance()
        if app is not None and not self._installed:
            app.installEventFilter(self)
            QGuiApplication.instance().applicationStateChanged.connect(self._on_app_state)  # type: ignore[union-attr]
            self._installed = True

    def uninstall(self) -> None:
        self._end_hold()
        app = QApplication.instance()
        if app is not None and self._installed:
            app.removeEventFilter(self)
            QGuiApplication.instance().applicationStateChanged.disconnect(self._on_app_state)  # type: ignore[union-attr]
        self._installed = False

    @property
    def holding(self) -> bool:
        """A continuous move started by a key is in progress."""
        return self._hold is not None

    # ---- bindings ------------------------------------------------------------------------
    def _register_actions(self) -> None:
        ctx = self._ctx
        host: Any = self._host

        def always() -> bool:
            return True

        def stage_idle() -> bool:
            return ctx.stage.is_attached and not ctx.stage.locked and not ctx.scan.is_busy

        def can_move() -> bool:
            return stage_idle() and ctx.stage.moves_allowed

        def can_set_mark() -> bool:
            return stage_idle() and ctx.stage.status is not None

        def can_edit_camera() -> bool:
            return ctx.camera.is_attached and not ctx.camera.locked and not ctx.scan.is_busy

        self._actions = {
            "stop": (lambda _a: self._do_stop(), always),
            "jog_step": (lambda a: ctx.stage.jog_step(*a), can_move),
            "hold_move": (lambda a: self._begin_hold(*a), can_move),
            "home": (lambda _a: ctx.stage.home(), stage_idle),
            "goto_target": (lambda _a: host.focus_stage_target(), can_move),
            "set_mark": (lambda _a: host.focus_mark_name(), can_set_mark),
            "goto_mark": (lambda n: ctx.stage.goto_mark(n), can_move),
            "exposure": (lambda f: ctx.camera.scale_exposure(f), can_edit_camera),
            "auto_exposure": (lambda _a: ctx.camera.start_auto_exposure(), can_edit_camera),
            "start_scan": (lambda _a: ctx.scan.start_scan(), lambda: not ctx.scan.is_busy),
            "switch_tab": (lambda i: host.select_tab(i), always),
            "toggle_dock": (lambda which: host.toggle_dock(which), always),
            "open_measurement": (lambda _a: host.open_measurement(), always),
            "save_preset": (lambda _a: host.save_preset_dialog(), always),
            "toggle_fullscreen": (lambda _a: host.toggle_fullscreen(), always),
            "help": (lambda _a: host.toggle_shortcut_help(), always),
        }

    def _bind(self, text: str | None, action: str, arg: Any = None, extra_mods: int = 0) -> None:
        chord = chord_from_string(text) if text else None
        if chord is None:
            if text:
                _log.warning("shortcut %r for %s is not a valid key sequence", text, action)
            return
        chord = chord.with_mods(extra_mods)
        if chord in self._bindings:
            _log.warning("shortcut %r is bound twice (%s)", text, action)
            return
        self._bindings[chord] = _Binding(chord, action, arg)

    def _build_bindings(self) -> None:
        c = self._cfg.section("shortcuts")
        camera = self._cfg.section("camera")
        fast, fine = c.get("jog_fast_modifier", "Shift"), c.get("jog_fine_modifier", "Ctrl")
        self._bind(c.get("stop"), "stop")
        for key, direction in (("jog_minus", -1), ("jog_plus", +1)):
            self._bind(c.get(key), "jog_step", (direction, 1.0))
            self._bind(c.get(key), "jog_step", (direction, 10.0), modifier_value(fast))
            self._bind(c.get(key), "jog_step", (direction, 0.1), modifier_value(fine))
        self._bind(c.get("move_continuous_plus"), "hold_move", (+1, c.get("move_continuous_plus")))
        self._bind(
            c.get("move_continuous_minus"), "hold_move", (-1, c.get("move_continuous_minus"))
        )
        self._bind(c.get("home"), "home")
        self._bind(c.get("goto_target"), "goto_target")
        self._bind(c.get("set_mark"), "set_mark")
        fine_factor = float(camera.get("exposure_fine_factor", 1.1))
        coarse_factor = float(camera.get("exposure_coarse_factor", 2.0))
        self._bind(c.get("exposure_up"), "exposure", fine_factor)
        self._bind(c.get("exposure_down"), "exposure", 1.0 / fine_factor)
        self._bind(c.get("exposure_double"), "exposure", coarse_factor)
        self._bind(c.get("exposure_half"), "exposure", 1.0 / coarse_factor)
        self._bind(c.get("auto_exposure"), "auto_exposure")
        self._bind(c.get("start_scan"), "start_scan")
        self._bind(c.get("toggle_left_dock"), "toggle_dock", "left")
        self._bind(c.get("toggle_right_dock"), "toggle_dock", "right")
        self._bind(c.get("open_measurement"), "open_measurement")
        self._bind(c.get("save_preset"), "save_preset")
        self._bind(c.get("toggle_fullscreen"), "toggle_fullscreen")
        self._bind(c.get("help"), "help")
        mark_mods = modifier_value(c.get("goto_mark_modifier", "Alt"))
        tab_mods = modifier_value(c.get("tab_modifier", "Ctrl"))
        for n in range(1, 10):
            digit = chord_for_key(_K(_K.Key_0.value + n))
            self._bindings.setdefault(
                digit.with_mods(mark_mods), _Binding(digit.with_mods(mark_mods), "goto_mark", n)
            )
            if digit.with_mods(tab_mods) in self._bindings:
                _log.warning("tab shortcut %d collides with another binding", n)
            else:
                self._bindings[digit.with_mods(tab_mods)] = _Binding(
                    digit.with_mods(tab_mods), "switch_tab", n - 1
                )

    def bound_chords(self) -> dict[Chord, str]:
        return {chord: b.action for chord, b in self._bindings.items()}

    # ---- actions -------------------------------------------------------------------------
    def _do_stop(self) -> None:
        """Esc: stop the stage at once and abort a running scan / calibration / search."""
        self._end_hold(stop_stage=False)
        self._ctx.stage.stop()

    def _begin_hold(self, direction: int, sequence: str) -> None:
        if self._hold is not None:
            return
        chord = chord_from_string(sequence)
        assert chord is not None
        self._hold = _Hold(chord.key, (chord.key, *modifier_key(chord.mods)), direction)
        self._ctx.stage.jog_start(direction)
        self._host.ui.stagePanel.show_continuous_key(direction)  # type: ignore[attr-defined]

    def _end_hold(self, stop_stage: bool = True) -> None:
        hold, self._hold = self._hold, None
        if hold is None:
            return
        self._host.ui.stagePanel.show_continuous_key(0)  # type: ignore[attr-defined]
        if stop_stage:
            self._ctx.stage.jog_stop()

    def _on_app_state(self, state: Qt.ApplicationState) -> None:
        if state != Qt.ApplicationState.ApplicationActive:
            self._end_hold()  # the key release would go to another application

    # ---- event filter --------------------------------------------------------------------
    def _belongs_to_host(self, obj: QObject) -> bool:
        w = obj.window() if isinstance(obj, QWidget) else None
        while w is not None:
            if w is self._host:
                return True
            w = w.parentWidget()
        return False

    @staticmethod
    def _overlay_open() -> bool:
        """A popup (combo list, menu) or a modal dialog is open: only Esc still acts."""
        app = QApplication
        return app.activePopupWidget() is not None or app.activeModalWidget() is not None

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802
        etype = event.type()
        if etype not in (
            QEvent.Type.ShortcutOverride,
            QEvent.Type.KeyPress,
            QEvent.Type.KeyRelease,
        ):
            return False
        if not isinstance(obj, QWidget) or not self._belongs_to_host(obj):
            return False
        assert isinstance(event, QKeyEvent)
        if etype == QEvent.Type.KeyRelease:
            return self._on_release(event)
        chord = chord_from_event(event)
        hold = self._hold
        if hold is not None and chord.key == hold.key and event.isAutoRepeat():
            event.accept()
            return True  # the held key repeating (possibly with changed modifiers)
        binding = self._bindings.get(chord)
        if binding is None:
            return False
        action, guard = self._actions[binding.action]
        is_stop = binding.action == "stop"
        if not is_stop and (self._overlay_open() or not guard()):
            return False
        if etype == QEvent.Type.ShortcutOverride:
            if is_stop and self._overlay_open():
                return False
            event.accept()
            return True
        if event.isAutoRepeat() and binding.action != "exposure":
            return True  # one move per key press: repeats would only queue up moves
        try:
            action(binding.arg)
        except Exception:
            _log.exception("shortcut action %s failed", binding.action)
        return not (is_stop and self._overlay_open())

    def _on_release(self, event: QKeyEvent) -> bool:
        hold = self._hold
        if hold is None or event.isAutoRepeat():
            return False
        if canonical_key(event.key()) in hold.release_keys or event.key() in hold.release_keys:
            self._end_hold()
            return True
        # a modifier of the binding vanished from the event (macOS delivers no modifier release
        # when the window changed focus in between)
        return False
