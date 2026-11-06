"""Plot of calibration results: envelope curves with peak lines, or the local fringe period."""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QVBoxLayout, QWidget

from oct_ui.ui.plot_colors import plot_colors


class CalibrationPlot(QWidget):
    """Up to two curves (with legend), vertical and horizontal reference lines."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._colors = plot_colors()
        self._plot = pg.PlotWidget()
        self._plot.showGrid(x=True, y=True, alpha=0.3)
        self._legend = self._plot.addLegend(offset=(-5, 5))
        self._curves = [
            self._plot.plot(pen=pg.mkPen(color, width=1.5), symbol=None)
            for color in self._colors.series[:2]
        ]
        self._lines: list[pg.InfiniteLine] = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._plot)

    def set_labels(self, title: str, x_label: str, y_label: str) -> None:
        self._plot.setTitle(title)
        self._plot.setLabel("bottom", x_label)
        self._plot.setLabel("left", y_label)

    def set_curve(self, index: int, x: np.ndarray, y: np.ndarray, name: str, dots: bool = False):
        curve = self._curves[index]
        curve.setData(x, y)
        if dots:
            curve.setSymbol("o")
            curve.setSymbolSize(5)
            curve.setSymbolBrush(self._colors.series[index])
            curve.setSymbolPen(None)
            curve.setPen(None)
        self._legend.removeItem(curve)
        if name:
            self._legend.addItem(curve, name)

    def set_lines(self, vertical: list[float], horizontal: list[float] = ()) -> None:
        """Dashed reference lines (colour by order: curve colours, then the reference colour)."""
        for line in self._lines:
            self._plot.removeItem(line)
        self._lines = []
        for i, (angle, pos) in enumerate(
            [(90, v) for v in vertical] + [(0, h) for h in horizontal]
        ):
            series = self._colors.series
            colour = series[i] if i < min(len(series), 2) else self._colors.reference
            line = pg.InfiniteLine(
                pos=pos, angle=angle, pen=pg.mkPen(colour, style=Qt.PenStyle.DashLine)
            )
            self._plot.addItem(line)
            self._lines.append(line)

    def clear_data(self) -> None:
        for curve in self._curves:
            curve.setData([], [])
            self._legend.removeItem(curve)
        self.set_lines([])

    @property
    def n_lines(self) -> int:
        return len(self._lines)
