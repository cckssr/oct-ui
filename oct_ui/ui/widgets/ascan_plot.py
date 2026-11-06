"""A-scan plot: background-free interferogram and envelope vs stage position, peaks, markers."""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QVBoxLayout, QWidget

from oct_ui.core.processing import to_log
from oct_ui.ui.plot_colors import plot_colors

N_MARKERS = 3


class AScanPlot(QWidget):
    """``z`` values given to the plot are already relative to the chosen zero.

    Signals:
      markers_changed(): a marker was dragged (read the positions with ``marker_positions``)
    """

    markers_changed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        colors = plot_colors()
        self._plot = pg.PlotWidget()
        self._plot.showGrid(x=True, y=True, alpha=0.3)
        self._legend = self._plot.addLegend(offset=(10, 10))
        self._signal = self._plot.plot(pen=pg.mkPen(colors.signal, width=1))
        self._envelope = self._plot.plot(pen=pg.mkPen(colors.accent, width=2))
        self._peaks = pg.ScatterPlotItem(
            symbol="t1", size=11, pen=pg.mkPen(None), brush=pg.mkBrush(colors.peak)
        )
        self._plot.addItem(self._peaks)
        self._log = False
        self._markers: list[pg.InfiniteLine] = []
        for i in range(N_MARKERS):
            line = pg.InfiniteLine(
                angle=90,
                movable=True,
                pen=pg.mkPen(colors.marker(i), width=1.5),
                label=f"M{i + 1}",
                labelOpts={"position": 0.95 - 0.07 * i, "color": colors.marker(i)},
            )
            line.setVisible(False)
            line.sigPositionChanged.connect(self.markers_changed)
            self._plot.addItem(line)
            self._markers.append(line)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._plot)

    # ---- labels --------------------------------------------------------------------------
    def set_labels(
        self,
        title: str,
        x_label: str,
        y_label: str,
        signal_name: str,
        envelope_name: str,
        marker_names: list[str] | None = None,
    ) -> None:
        self._plot.setTitle(title)
        self._plot.setLabel("bottom", x_label)
        self._plot.setLabel("left", y_label)
        for item in (self._signal, self._envelope):
            self._legend.removeItem(item)
        self._legend.addItem(self._signal, signal_name)
        self._legend.addItem(self._envelope, envelope_name)
        for line, name in zip(self._markers, marker_names or [], strict=False):
            line.label.setFormat(name)

    def set_y_label(self, text: str) -> None:
        self._plot.setLabel("left", text)

    def set_x_label(self, text: str) -> None:
        self._plot.setLabel("bottom", text)

    # ---- data ----------------------------------------------------------------------------
    def set_data(
        self,
        z_signal: np.ndarray,
        signal: np.ndarray,
        z_envelope: np.ndarray,
        envelope: np.ndarray,
        log: bool = False,
    ) -> None:
        """Linear: interferogram and envelope; log: envelope in dB only."""
        self._log = log
        env = to_log(envelope) if log else envelope
        self._envelope.setData(z_envelope, env)
        self._signal.setData(z_signal, signal)
        self._signal.setVisible(not log)
        if log:
            self._legend.removeItem(self._signal)
        self._plot.enableAutoRange()

    def clear_data(self) -> None:
        self._signal.setData([], [])
        self._envelope.setData([], [])
        self._peaks.setData([], [])

    def set_peaks(self, z: np.ndarray, amplitude: np.ndarray) -> None:
        y = to_log(amplitude) if self._log else np.asarray(amplitude, dtype=float)
        self._peaks.setData(np.asarray(z, dtype=float), y)

    @property
    def curves(self) -> tuple[pg.PlotDataItem, pg.PlotDataItem]:
        return self._signal, self._envelope

    # ---- markers -------------------------------------------------------------------------
    def set_marker(self, index: int, position: float | None) -> None:
        """Show marker ``index`` at ``position`` (``None`` hides it); no signal is emitted."""
        line = self._markers[index]
        line.blockSignals(True)
        if position is not None:
            line.setPos(position)
        line.blockSignals(False)
        line.setVisible(position is not None)

    def marker_position(self, index: int) -> float | None:
        line = self._markers[index]
        return float(line.value()) if line.isVisible() else None

    def view_range(self) -> tuple[float, float]:
        (x0, x1), _ = self._plot.getPlotItem().viewRange()
        return float(x0), float(x1)
