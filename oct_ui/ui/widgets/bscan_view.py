"""B-scan view: x-z image with physical axes, levels, depth markers and a column profile."""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtWidgets import QWidget

from oct_ui.ui.plot_colors import plot_colors

LOG_RANGE_DB = 60.0
N_MARKERS = 2


def default_levels(image: np.ndarray, log: bool) -> tuple[float, float]:
    """Linear: 0 to the 99.5th percentile; log: the top 60 dB."""
    finite = image[np.isfinite(image)]
    if finite.size == 0:
        return 0.0, 1.0
    if log:
        top = float(finite.max())
        return top - LOG_RANGE_DB, top
    return 0.0, max(float(np.percentile(finite, 99.5)), 1e-9)


class BScanView(pg.GraphicsLayoutWidget):
    """Image ``(n_z, n_x)`` on top, the A-scan of the selected column below.

    Signals:
      column_selected(int): image column chosen by a click or by dragging the column line
      markers_changed(float, float): depth positions (z) of the two markers
    """

    column_selected = Signal(int)
    markers_changed = Signal(float, float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._image: np.ndarray | None = None
        self._z: np.ndarray | None = None
        self._x0 = 0.0
        self._dx = 1.0
        self._log = False
        self._column = 0
        self._profile_title = "{column}"
        colors = plot_colors()

        self._plot = self.addPlot(row=0, col=0)
        self._plot.invertY(True)
        self._plot.showGrid(x=True, y=True, alpha=0.2)
        self._img = pg.ImageItem(axisOrder="row-major")
        self._plot.addItem(self._img)
        self._hist = pg.HistogramLUTItem()
        self._hist.setImageItem(self._img)
        self._hist.gradient.loadPreset(plot_colors().gradient("bscan_view"))
        self.addItem(self._hist, row=0, col=1)

        self._column_line = pg.InfiniteLine(
            angle=90, movable=True, pen=pg.mkPen(colors.accent, width=1.5)
        )
        self._column_line.setZValue(10)
        self._column_line.setVisible(False)
        self._column_line.sigPositionChangeFinished.connect(self._on_column_dragged)
        self._plot.addItem(self._column_line)
        self._markers: list[pg.InfiniteLine] = []
        for i in range(N_MARKERS):
            color = colors.marker(i)
            line = pg.InfiniteLine(
                angle=0,
                movable=True,
                pen=pg.mkPen(color, width=1.5),
                label=f"M{i + 1}",
                labelOpts={"position": 0.05, "color": color},
            )
            line.setZValue(10)
            line.setVisible(False)
            line.sigPositionChanged.connect(self._on_marker_moved)
            self._plot.addItem(line)
            self._markers.append(line)

        self._profile = self.addPlot(row=1, col=0)
        self._profile.showGrid(x=True, y=True, alpha=0.3)
        self._profile_curve = self._profile.plot(pen=pg.mkPen(colors.accent, width=1.5))
        self.ci.layout.setRowStretchFactor(0, 4)
        self.ci.layout.setRowStretchFactor(1, 2)
        self.ci.layout.setColumnStretchFactor(0, 10)
        self.ci.layout.setColumnStretchFactor(1, 1)
        self.scene().sigMouseClicked.connect(self._on_mouse_clicked)

    # ---- labels --------------------------------------------------------------------------
    def set_labels(
        self,
        title: str,
        x_label: str,
        y_label: str,
        profile_title: str,
        profile_x: str,
        profile_y: str,
    ) -> None:
        """``profile_title`` may contain ``{column}``."""
        self._plot.setTitle(title)
        self._plot.setLabel("bottom", x_label)
        self._plot.setLabel("left", y_label)
        self._profile_title = profile_title
        self._profile.setLabel("bottom", profile_x)
        self._profile.setLabel("left", profile_y)
        self._update_profile()

    def set_profile_y_label(self, text: str) -> None:
        self._profile.setLabel("left", text)

    # ---- image ---------------------------------------------------------------------------
    def set_image(
        self,
        z_um: np.ndarray,
        image: np.ndarray,
        x_origin: float,
        x_step: float,
        log: bool,
        levels: tuple[float, float] | None = None,
    ) -> None:
        """``image`` is ``(n_z, n_x)`` in the displayed domain (gray values or dB); column ``i``
        covers ``x_origin + i * x_step`` ... ``+ x_step`` (pixels or micrometres)."""
        self._image, self._z, self._x0, self._dx, self._log = image, z_um, x_origin, x_step, log
        dz = float(z_um[1] - z_um[0]) if len(z_um) > 1 else 1.0
        n_z, n_x = image.shape
        self._img.setImage(image, autoLevels=False)
        self._img.setRect(QRectF(x_origin, float(z_um[0]) - 0.5 * dz, n_x * x_step, n_z * dz))
        self._hist.setLevels(*(levels if levels is not None else default_levels(image, log)))
        finite = image[np.isfinite(image)]
        if finite.size:
            self._hist.setHistogramRange(float(finite.min()), float(finite.max()), padding=0.05)
        self._plot.autoRange()
        self._column_line.setVisible(True)
        for i, line in enumerate(self._markers):
            line.setVisible(True)
            line.blockSignals(True)
            line.setPos(float(z_um[0]) + (0.35 + 0.3 * i) * float(z_um[-1] - z_um[0]))
            line.blockSignals(False)
        self.select_column(min(self._column, n_x - 1) if self._column else n_x // 2)
        self._on_marker_moved()

    def clear_image(self) -> None:
        self._image = self._z = None
        self._img.clear()
        self._profile_curve.setData([], [])
        self._column_line.setVisible(False)
        for line in self._markers:
            line.setVisible(False)

    def auto_levels(self) -> None:
        if self._image is not None:
            self._hist.setLevels(*default_levels(self._image, self._log))

    def levels(self) -> tuple[float, float]:
        lo, hi = self._hist.getLevels()
        return float(lo), float(hi)

    @property
    def image_item(self) -> pg.ImageItem:
        return self._img

    # ---- column profile ------------------------------------------------------------------
    @property
    def column(self) -> int:
        return self._column

    def select_column(self, column: int, emit: bool = True) -> None:
        if self._image is None:
            return
        self._column = int(min(max(column, 0), self._image.shape[1] - 1))
        self._column_line.blockSignals(True)
        self._column_line.setPos(self._x0 + (self._column + 0.5) * self._dx)
        self._column_line.blockSignals(False)
        self._update_profile()
        if emit:
            self.column_selected.emit(self._column)

    def _update_profile(self) -> None:
        if self._image is None or self._z is None:
            self._profile.setTitle(None)
            return
        self._profile_curve.setData(self._z, self._image[:, self._column])
        self._profile.setTitle(self._profile_title.format(column=self._column))

    def _on_column_dragged(self) -> None:
        if self._image is None:
            return
        column = int(np.floor((self._column_line.value() - self._x0) / self._dx))
        self.select_column(column)

    def _on_mouse_clicked(self, ev) -> None:
        if ev.button() != Qt.MouseButton.LeftButton or ev.double() or self._image is None:
            return
        vb = self._plot.vb
        if not vb.sceneBoundingRect().contains(ev.scenePos()):
            return
        pos: QPointF = vb.mapSceneToView(ev.scenePos())
        column = int(np.floor((pos.x() - self._x0) / self._dx))
        if 0 <= column < self._image.shape[1]:
            self.select_column(column)

    # ---- markers -------------------------------------------------------------------------
    def marker_positions(self) -> tuple[float, float]:
        return float(self._markers[0].value()), float(self._markers[1].value())

    def _on_marker_moved(self) -> None:
        if self._image is not None:
            self.markers_changed.emit(*self.marker_positions())
