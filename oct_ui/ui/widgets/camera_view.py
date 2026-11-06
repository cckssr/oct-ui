"""Camera image view: zoom/pan, histogram/levels, pixel picker, strip line and ROI rectangle."""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtWidgets import QMenu, QWidget

from oct_ui.core.models import CAMERA_MAX_GRAY, Roi, StripOrientation
from oct_ui.ui.plot_colors import plot_colors
from oct_ui.ui.session_state import strip_bounds


class CameraView(pg.GraphicsLayoutWidget):
    """Displays the current frame in sensor coordinates.

    Pixel ``(x, y)`` occupies the area ``[x, x+1) x [y, y+1)``.

    Signals:
      pixel_clicked(x, y): left click on the image, or the crosshair was dragged to a pixel
      pixel_clear_requested(): "clear pixel" chosen in the context menu (right click)
      strip_center_changed(center): the strip line was dragged (row or column index)
      roi_selected(Roi): the ROI rectangle was edited
    """

    pixel_clicked = Signal(int, int)
    pixel_clear_requested = Signal()
    strip_center_changed = Signal(int)
    roi_selected = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._sensor = (1280, 1024)
        self._roi_shown: Roi | None = None
        self._auto_levels = False
        self._orientation = StripOrientation.HORIZONTAL
        self._pixel: tuple[int, int] | None = None
        self._clear_text = "Clear pixel"
        self._menu: QMenu | None = None

        self._vb = self.addViewBox(row=0, col=0, lockAspect=True, invertY=True, enableMenu=False)
        colors = plot_colors()
        self._vb.setBackgroundColor(colors.image_background)
        self._img = pg.ImageItem(axisOrder="row-major")
        self._vb.addItem(self._img)
        self._hist = pg.HistogramLUTItem()
        self._hist.setImageItem(self._img)
        self._hist.gradient.loadPreset(plot_colors().gradient("camera_view"))
        self._hist.setLevels(0, CAMERA_MAX_GRAY)
        self._hist.setHistogramRange(0, CAMERA_MAX_GRAY, padding=0)
        self.addItem(self._hist, row=0, col=1)
        self.ci.layout.setColumnStretchFactor(0, 10)
        self.ci.layout.setColumnStretchFactor(1, 1)

        # picked pixel marker: a crosshair that can be dragged to another pixel
        self._marker = pg.TargetItem(
            pos=(0.5, 0.5),
            size=22,
            symbol="crosshair",
            pen=pg.mkPen(colors.pixel_marker, width=2),
            hoverPen=pg.mkPen(colors.pixel_marker_hover, width=2),
            movable=True,
        )
        self._marker.setZValue(8)
        self._marker.setVisible(False)
        self._marker.sigPositionChangeFinished.connect(self._on_marker_dragged)
        self._vb.addItem(self._marker)

        # strip: band + draggable centre line, one pair per orientation
        self._lines: dict[StripOrientation, pg.InfiniteLine] = {}
        self._bands: dict[StripOrientation, pg.LinearRegionItem] = {}
        strip_pen = pg.mkPen(colors.accent, width=2)
        strip_brush = pg.mkBrush(*colors.accent, colors.band_alpha)
        for ori, angle, band_orientation in (
            (StripOrientation.HORIZONTAL, 0, "horizontal"),
            (StripOrientation.VERTICAL, 90, "vertical"),
        ):
            band = pg.LinearRegionItem(
                values=(0, 1), orientation=band_orientation, movable=False, brush=strip_brush
            )
            band.setZValue(5)
            for line in band.lines:
                line.setPen(pg.mkPen(None))
                line.setHoverPen(pg.mkPen(None))
            line = pg.InfiniteLine(angle=angle, movable=True, pen=strip_pen)
            line.setZValue(6)
            line.sigPositionChangeFinished.connect(self._on_line_moved)
            self._vb.addItem(band)
            self._vb.addItem(line)
            self._lines[ori], self._bands[ori] = line, band
        self._apply_orientation_visibility()

        # ROI selection rectangle
        self._roi_item = pg.RectROI(
            (0, 0),
            (100, 100),
            pen=pg.mkPen(colors.trace, width=2),
            snapSize=1.0,
            scaleSnap=True,
            translateSnap=True,
            rotatable=False,
        )
        self._roi_item.addScaleHandle((1, 1), (0, 0))
        self._roi_item.addScaleHandle((0, 0), (1, 1))
        self._roi_item.setZValue(7)
        self._roi_item.setVisible(False)
        self._roi_item.sigRegionChangeFinished.connect(self._on_roi_edited)
        self._vb.addItem(self._roi_item)

        self.scene().sigMouseClicked.connect(self._on_mouse_clicked)

    # ---- image ---------------------------------------------------------------------------
    def set_sensor_size(self, width: int, height: int) -> None:
        self._sensor = (width, height)

    def set_auto_levels(self, on: bool) -> None:
        self._auto_levels = on

    def set_image(self, image: np.ndarray, roi: Roi) -> None:
        """Show ``image`` (rows, cols) located at ``roi`` on the sensor."""
        if roi != self._roi_shown:
            self._roi_shown = roi
            self._img.setImage(image, autoLevels=self._auto_levels)
            self._img.setRect(QRectF(roi.x0, roi.y0, roi.width, roi.height))
            self.reset_view()  # a new ROI (e.g. after a scan) must not stay zoomed on the old one
            return
        self._img.setImage(image, autoLevels=self._auto_levels)

    def reset_view(self) -> None:
        roi = self._roi_shown
        if roi is None:
            self._vb.setRange(QRectF(0, 0, *self._sensor), padding=0.02)
        else:
            self._vb.setRange(QRectF(roi.x0, roi.y0, roi.width, roi.height), padding=0.02)

    @property
    def image_item(self) -> pg.ImageItem:
        return self._img

    # ---- pixel marker --------------------------------------------------------------------
    def set_texts(self, clear_pixel: str) -> None:
        """Text of the context-menu entry (German, from config.json)."""
        self._clear_text = clear_pixel

    def set_pixel(self, pixel: tuple[int, int] | None) -> None:
        self._pixel = pixel
        if pixel is None:
            self._marker.setVisible(False)
            return
        self._marker.blockSignals(True)
        self._marker.setPos(pixel[0] + 0.5, pixel[1] + 0.5)
        self._marker.blockSignals(False)
        self._marker.setVisible(True)

    def _on_marker_dragged(self) -> None:
        """The crosshair was dropped: snap it to the pixel under it (inside the shown ROI)."""
        roi, pos = self._roi_shown, self._marker.pos()
        x, y = int(np.floor(pos.x())), int(np.floor(pos.y()))
        if roi is not None:
            x, y = min(max(x, roi.x0), roi.x1), min(max(y, roi.y0), roi.y1)
        self._marker.blockSignals(True)
        self._marker.setPos(x + 0.5, y + 0.5)
        self._marker.blockSignals(False)
        self.pixel_clicked.emit(x, y)

    def build_context_menu(self) -> QMenu:
        """Right-click menu of the image; the entries are enabled according to the state."""
        menu = QMenu(self)
        clear = menu.addAction(self._clear_text)
        clear.setObjectName("actionClearPixel")
        clear.setEnabled(self._pixel is not None)
        clear.triggered.connect(self.pixel_clear_requested)
        return menu

    def _on_mouse_clicked(self, ev) -> None:
        inside = self._vb.sceneBoundingRect().contains(ev.scenePos())
        if ev.button() == Qt.MouseButton.RightButton and inside:
            self._menu = self.build_context_menu()
            self._menu.popup(ev.screenPos().toPoint())
            return
        if ev.button() != Qt.MouseButton.LeftButton or ev.double() or not inside:
            return
        pos: QPointF = self._vb.mapSceneToView(ev.scenePos())
        roi = self._roi_shown
        x, y = int(np.floor(pos.x())), int(np.floor(pos.y()))
        if roi is not None and roi.contains(x, y):
            self.pixel_clicked.emit(x, y)

    # ---- strip ---------------------------------------------------------------------------
    def _apply_orientation_visibility(self) -> None:
        for ori in StripOrientation:
            on = ori == self._orientation
            self._lines[ori].setVisible(on)
            self._bands[ori].setVisible(on)

    def set_strip(self, orientation: StripOrientation, center: int | None, width: int) -> None:
        self._orientation = orientation
        self._apply_orientation_visibility()
        if center is None:
            return
        lo, hi = strip_bounds(center, width)
        line, band = self._lines[orientation], self._bands[orientation]
        line.blockSignals(True)
        line.setPos(center + 0.5)
        line.blockSignals(False)
        band.setRegion((lo, hi))

    def _on_line_moved(self) -> None:
        line = self._lines[self._orientation]
        limit = (
            self._sensor[1] if self._orientation == StripOrientation.HORIZONTAL else self._sensor[0]
        )
        center = min(max(int(np.floor(line.value())), 0), limit - 1)
        self.strip_center_changed.emit(center)

    # ---- ROI selection -------------------------------------------------------------------
    def show_roi_selection(self, on: bool, roi: Roi | None = None) -> None:
        if on and roi is not None:
            self._roi_item.blockSignals(True)
            self._roi_item.setPos((roi.x0, roi.y0))
            self._roi_item.setSize((roi.width, roi.height))
            self._roi_item.blockSignals(False)
        self._roi_item.setVisible(on)

    def _on_roi_edited(self) -> None:
        pos, size = self._roi_item.pos(), self._roi_item.size()
        w, h = self._sensor
        x0 = min(max(int(round(pos.x())), 0), w - 1)
        y0 = min(max(int(round(pos.y())), 0), h - 1)
        x1 = min(max(x0 + int(round(size.x())) - 1, x0), w - 1)
        y1 = min(max(y0 + int(round(size.y())) - 1, y0), h - 1)
        self.roi_selected.emit(Roi(x0, y0, x1, y1))
