"""Shared session state: picked pixel, strip line, selected ROI, stage marks, data folder,
calibration.

Other tabs (A-scan, B-scan) read and write the same state, so the pixel picked in the live
view is the A-scan pixel and the strip line is the B-scan strip.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from oct_ui.core.models import Calibration, Roi, StripOrientation
from oct_ui.infrastructure.calibration import save_calibration
from oct_ui.infrastructure.logging import get_logger

_log = get_logger("session")


@dataclass(frozen=True)
class StageMark:
    """Named stage position (e.g. "zero OPD", "glass top")."""

    name: str
    position_um: float


def strip_bounds(center: int, width: int) -> tuple[int, int]:
    """Pixel indices ``[lo, hi)`` covered by a strip of ``width`` pixels around ``center``."""
    lo = center - width // 2
    return lo, lo + width


class SessionState(QObject):
    pixel_changed = Signal(object)  # (x, y) sensor pixel or None
    strip_changed = Signal()  # orientation, centre or width changed
    roi_selected = Signal(object)  # user-drawn Roi (sensor coordinates) or None
    marks_changed = Signal()
    data_dir_changed = Signal(object)  # Path
    analysis_requested = Signal(object)  # Measurement: open it in the "Auswertung" tab
    calibration_changed = Signal(object)  # Calibration
    message = Signal(str, str)  # level ("info" | "warning" | "error"), text for the status bar

    def __init__(
        self,
        data_dir: Path,
        marks_file: Path | None = None,
        parent=None,
        calibration: Calibration | None = None,
        calibration_file: Path | None = None,
    ) -> None:
        super().__init__(parent)
        self._calibration = calibration or Calibration()
        self._calibration_file = calibration_file
        self._pixel: tuple[int, int] | None = None
        self._orientation = StripOrientation.HORIZONTAL
        self._strip_center: int | None = None
        self._strip_width = 8
        self._roi: Roi | None = None
        self._marks: list[StageMark] = []
        self._data_dir = data_dir
        self._marks_file = marks_file
        self._load_marks()

    # ---- pixel (A-scan) ------------------------------------------------------------------
    @property
    def pixel(self) -> tuple[int, int] | None:
        return self._pixel

    def set_pixel(self, pixel: tuple[int, int] | None) -> None:
        if pixel != self._pixel:
            self._pixel = pixel
            self.pixel_changed.emit(pixel)

    # ---- strip (B-scan) ------------------------------------------------------------------
    @property
    def strip_orientation(self) -> StripOrientation:
        return self._orientation

    @property
    def strip_center(self) -> int | None:
        return self._strip_center

    @property
    def strip_width(self) -> int:
        return self._strip_width

    def set_strip(
        self,
        orientation: StripOrientation | None = None,
        center: int | None = None,
        width: int | None = None,
    ) -> None:
        new = (
            orientation if orientation is not None else self._orientation,
            center if center is not None else self._strip_center,
            max(1, width) if width is not None else self._strip_width,
        )
        if new != (self._orientation, self._strip_center, self._strip_width):
            self._orientation, self._strip_center, self._strip_width = new
            self.strip_changed.emit()

    # ---- ROI -----------------------------------------------------------------------------
    @property
    def roi(self) -> Roi | None:
        return self._roi

    def set_roi(self, roi: Roi | None) -> None:
        if roi != self._roi:
            self._roi = roi
            self.roi_selected.emit(roi)

    # ---- marks ---------------------------------------------------------------------------
    @property
    def marks(self) -> list[StageMark]:
        return list(self._marks)

    def add_mark(self, name: str, position_um: float) -> None:
        name = name.strip() or f"#{len(self._marks) + 1}"
        self._marks = [m for m in self._marks if m.name != name] + [StageMark(name, position_um)]
        self._save_marks()
        self.marks_changed.emit()

    def remove_mark(self, name: str) -> None:
        self._marks = [m for m in self._marks if m.name != name]
        self._save_marks()
        self.marks_changed.emit()

    def _load_marks(self) -> None:
        if self._marks_file is None or not self._marks_file.exists():
            return
        try:
            raw = json.loads(self._marks_file.read_text(encoding="utf-8"))
            self._marks = [StageMark(str(m["name"]), float(m["position_um"])) for m in raw]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            _log.warning("cannot read marks from %s: %s", self._marks_file, exc)

    def _save_marks(self) -> None:
        if self._marks_file is None:
            return
        try:
            self._marks_file.parent.mkdir(parents=True, exist_ok=True)
            data = [{"name": m.name, "position_um": m.position_um} for m in self._marks]
            self._marks_file.write_text(json.dumps(data, indent=1), encoding="utf-8")
        except OSError as exc:
            _log.warning("cannot write marks to %s: %s", self._marks_file, exc)

    # ---- calibration ---------------------------------------------------------------------
    @property
    def calibration(self) -> Calibration:
        """Active calibration (config.json overlaid with the user file); used by all scans."""
        return self._calibration

    def set_calibration(self, calibration: Calibration) -> None:
        """Make ``calibration`` active and persist it in the user-level file."""
        self._calibration = calibration
        if self._calibration_file is not None:
            try:
                save_calibration(self._calibration_file, calibration)
            except OSError as exc:
                _log.warning("cannot write calibration to %s: %s", self._calibration_file, exc)
        self.calibration_changed.emit(calibration)

    # ---- data folder ---------------------------------------------------------------------
    @property
    def data_dir(self) -> Path:
        return self._data_dir

    def set_data_dir(self, path: Path) -> None:
        if path != self._data_dir:
            self._data_dir = path
            self.data_dir_changed.emit(path)
