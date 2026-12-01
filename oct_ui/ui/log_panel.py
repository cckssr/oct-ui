"""Shows the application log in a read-only text widget (the log panel at the bottom)."""

from __future__ import annotations

import contextlib
import logging

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QTextCharFormat
from PySide6.QtWidgets import QPlainTextEdit

from oct_ui.infrastructure.logging import LOGGER_NAME


class _QtLogHandler(logging.Handler):
    """Hands every record to a Qt signal, so threads other than the GUI thread can log."""

    def __init__(self, emit_line, level: int) -> None:
        super().__init__(level)
        self._emit_line = emit_line
        self.setFormatter(
            logging.Formatter("%(asctime)s  %(levelname)-7s %(name)s: %(message)s", "%H:%M:%S")
        )

    def emit(self, record: logging.LogRecord) -> None:
        with contextlib.suppress(RuntimeError):  # the panel died while a worker was logging
            self._emit_line(record.levelno, self.format(record).split("\n", 1)[0])


class LogPanel(QObject):
    """Mirrors the ``oct_ui`` logger into ``edit``; warnings and errors are coloured."""

    _line = Signal(int, str)

    def __init__(
        self,
        edit: QPlainTextEdit,
        level: str = "info",
        max_lines: int = 2000,
        warning_color: str = "#c98a00",
        error_color: str = "#d64545",
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._edit = edit
        edit.setMaximumBlockCount(max_lines)
        self._formats = {
            logging.WARNING: self._format(warning_color),
            logging.ERROR: self._format(error_color),
        }
        self._line.connect(self._append, Qt.ConnectionType.QueuedConnection)
        levelno = logging.getLevelName(level.upper())
        handler = _QtLogHandler(
            self._line.emit, levelno if isinstance(levelno, int) else logging.INFO
        )
        self._handler = handler
        logger = logging.getLogger(LOGGER_NAME)
        logger.addHandler(handler)
        self.destroyed.connect(lambda: logger.removeHandler(handler))  # window gone, not closed

    @staticmethod
    def _format(color: str) -> QTextCharFormat:
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(color))
        return fmt

    def _append(self, levelno: int, text: str) -> None:
        cursor = self._edit.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        if not self._edit.document().isEmpty():
            cursor.insertBlock()
        fmt = QTextCharFormat()
        for threshold in sorted(self._formats):
            if levelno >= threshold:
                fmt = self._formats[threshold]
        cursor.insertText(text, fmt)
        bar = self._edit.verticalScrollBar()
        bar.setValue(bar.maximum())

    def detach(self) -> None:
        """Stop listening (the window is closing)."""
        logging.getLogger(LOGGER_NAME).removeHandler(self._handler)
