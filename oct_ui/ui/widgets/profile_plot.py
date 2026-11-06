"""Line profile along the B-scan strip (mean across the strip width)."""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtWidgets import QVBoxLayout, QWidget

from oct_ui.core.models import CAMERA_MAX_GRAY
from oct_ui.ui.plot_colors import plot_colors


class ProfilePlot(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._plot = pg.PlotWidget()
        self._plot.showGrid(x=True, y=True, alpha=0.3)
        self._plot.setMouseEnabled(x=True, y=False)
        self._plot.setYRange(0, CAMERA_MAX_GRAY, padding=0.02)
        self._curve = self._plot.plot(pen=pg.mkPen(plot_colors().accent, width=1.5))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._plot)

    def set_labels(self, title: str, x_label: str, y_label: str) -> None:
        self._plot.setTitle(title)
        self._plot.setLabel("bottom", x_label)
        self._plot.setLabel("left", y_label)

    def set_profile(self, x: np.ndarray, y: np.ndarray) -> None:
        self._curve.setData(x, y)

    def clear_profile(self) -> None:
        self._curve.setData([], [])
