"""Fringe-contrast traces: contrast over time and over stage position."""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QVBoxLayout, QWidget

from oct_ui.ui.plot_colors import plot_colors

_MAX_POINTS = 400  # more points than pixels are never visible but cost paint time


def _decimate(*arrays: np.ndarray) -> tuple[np.ndarray, ...]:
    step = -(-len(arrays[0]) // _MAX_POINTS) if len(arrays[0]) else 1
    return tuple(a[::step] for a in arrays) if step > 1 else arrays


class FringePlot(QWidget):
    """Left: contrast (temporal std of the picked pixel) vs. time. Right: vs. stage position.

    While jogging slowly through the white-light fringe region the contrast peaks; the
    position plot shows where.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        colors = plot_colors()
        self._widget = pg.GraphicsLayoutWidget()
        self._time_plot = self._widget.addPlot(row=0, col=0)
        self._pos_plot = self._widget.addPlot(row=0, col=1)
        for plot in (self._time_plot, self._pos_plot):
            plot.showGrid(x=True, y=True, alpha=0.3)
        self._time_curve = self._time_plot.plot(pen=pg.mkPen(colors.trace, width=1.5))
        self._pos_curve = self._pos_plot.plot(
            pen=None,
            symbol="o",
            symbolSize=4,
            symbolPen=None,
            symbolBrush=(*colors.trace, colors.point_alpha),
        )
        self._overlay_curve = self._pos_plot.plot(pen=pg.mkPen(colors.accent, width=1.5))
        self._overlay_line = pg.InfiniteLine(
            angle=90, pen=pg.mkPen(colors.accent, style=Qt.PenStyle.DashLine)
        )
        self._overlay_line.setVisible(False)
        self._pos_plot.addItem(self._overlay_line)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._widget)

    def set_labels(
        self, title: str, time_label: str, position_label: str, contrast_label: str
    ) -> None:
        self._time_plot.setTitle(title)
        self._time_plot.setLabel("bottom", time_label)
        self._time_plot.setLabel("left", contrast_label)
        self._pos_plot.setLabel("bottom", position_label)
        self._pos_plot.setLabel("left", contrast_label)

    def set_data(self, t_s: np.ndarray, contrast: np.ndarray, z_um: np.ndarray) -> None:
        """``t_s`` is relative to now (<= 0). Called at plot rate (a few Hz), not per frame."""
        t_s, contrast, z_um = _decimate(t_s, contrast, z_um)
        self._time_curve.setData(t_s, contrast, skipFiniteCheck=True)
        ok = np.isfinite(z_um)
        self._pos_curve.setData(z_um[ok], contrast[ok], skipFiniteCheck=True)

    def set_overlay(self, z_um: np.ndarray, modulation: np.ndarray, best_um: float | None) -> None:
        """Result of an automatic search: modulation profile over position (orange) and a
        dashed line at the best position; stays until :meth:`clear_overlay`."""
        self._overlay_curve.setData(z_um, modulation)
        if best_um is None or not np.isfinite(best_um):
            self._overlay_line.setVisible(False)
        else:
            self._overlay_line.setPos(best_um)
            self._overlay_line.setVisible(True)

    def clear_overlay(self) -> None:
        self._overlay_curve.setData([], [])
        self._overlay_line.setVisible(False)

    def clear_data(self) -> None:
        self._time_curve.setData([], [])
        self._pos_curve.setData([], [])
