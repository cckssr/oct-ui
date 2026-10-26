"""Source spectrum recovered from an interferogram (Fourier-transform spectroscopy)."""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QVBoxLayout, QWidget


class SpectrumPlot(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._plot = pg.PlotWidget()
        self._plot.showGrid(x=True, y=True, alpha=0.3)
        self._curve = self._plot.plot(pen=pg.mkPen(120, 255, 120, width=1.5))
        dashed = pg.mkPen(255, 170, 0, style=Qt.PenStyle.DashLine)
        self._centroid = pg.InfiniteLine(angle=90, pen=dashed)
        self._centroid.setVisible(False)
        self._plot.addItem(self._centroid)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._plot)

    def set_labels(self, title: str, x_label: str, y_label: str) -> None:
        self._plot.setTitle(title)
        self._plot.setLabel("bottom", x_label)
        self._plot.setLabel("left", y_label)

    def set_spectrum(
        self, wavelength_nm: np.ndarray, density: np.ndarray, centroid_nm: float | None = None
    ) -> None:
        self._curve.setData(wavelength_nm, density)
        if centroid_nm is None:
            self._centroid.setVisible(False)
        else:
            self._centroid.setPos(centroid_nm)
            self._centroid.setVisible(True)

    def clear_data(self) -> None:
        self._curve.setData([], [])
        self._centroid.setVisible(False)
