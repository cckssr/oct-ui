"""Live tab: camera image, pixel picker, B-scan strip, ROI, line profile, fringe contrast."""

from __future__ import annotations

import numpy as np
from PySide6.QtWidgets import QWidget

from oct_ui.core.fringe_search import FringeSearchResult
from oct_ui.core.models import CameraFrame, Roi, StripOrientation
from oct_ui.pyqt.live_tab_ui import Ui_LiveTab
from oct_ui.ui.context import AppContext
from oct_ui.ui.i18n import apply_strings
from oct_ui.ui.session_state import strip_bounds
from oct_ui.ui.tabs.registry import TabBase, TabRegistry


@TabRegistry.register
class LiveTab(TabBase):
    tab_id = "live"
    title_key = "tabs.live"
    order = 10

    def __init__(self, context: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(context, parent)
        self.ui = Ui_LiveTab()
        self.ui.setupUi(self)
        cfg, session = context.config, context.session
        apply_strings(self, cfg.section("ui").get("live_tab", {}))
        ui = self.ui
        ui.profilePlot.set_labels(
            cfg.text("live_tab.profile_title"),
            cfg.text("live_tab.profile_x"),
            cfg.text("live_tab.profile_y"),
        )
        ui.fringePlot.set_labels(
            cfg.text("live_tab.fringe_title"),
            cfg.text("live_tab.fringe_time"),
            cfg.text("live_tab.fringe_position"),
            cfg.text("live_tab.fringe_contrast"),
        )
        ui.spinStripWidth.setValue(session.strip_width)
        ui.splitterMain.setSizes([620, 340])
        ui.spinSearchRange.setValue(cfg.get("live.search_range_um", 500.0))
        ui.valueSearch.setText(cfg.text("live_tab.search_idle"))
        self._on_roi_changed(session.roi)
        self._pixel_text = cfg.text("live_tab.no_pixel")
        ui.valuePicked.setText(self._pixel_text)

        # view -> session
        ui.cameraView.pixel_clicked.connect(self._on_pixel_clicked)
        ui.cameraView.pixel_clear_requested.connect(self.clear_pixel)
        ui.cameraView.set_texts(clear_pixel=cfg.text("live_tab.menu_clear_pixel"))
        ui.buttonClearPixel.clicked.connect(self.clear_pixel)
        ui.cameraView.strip_center_changed.connect(self._on_strip_dragged)
        ui.cameraView.roi_selected.connect(session.set_roi)
        ui.radioStripHorizontal.toggled.connect(self._on_orientation_toggled)
        ui.spinStripWidth.valueChanged.connect(lambda w: session.set_strip(width=w))
        ui.checkAutoLevels.toggled.connect(ui.cameraView.set_auto_levels)
        ui.checkSelectRoi.toggled.connect(self._on_select_roi_toggled)
        ui.buttonRoiFull.clicked.connect(self._on_roi_full)
        ui.buttonRoiClear.clicked.connect(self._on_roi_clear)
        session.roi_selected.connect(self._on_roi_changed)
        # session -> view
        session.pixel_changed.connect(self._on_pixel_changed)
        session.strip_changed.connect(self._sync_strip)
        # controllers -> view
        context.camera.frame_ready.connect(self._on_frame)
        context.camera.attached_changed.connect(self._on_camera_attached)
        context.live.trace_updated.connect(ui.fringePlot.set_data)
        context.live.pixel_value_updated.connect(self._on_pixel_value)
        # fringe finder
        ui.buttonFringeSearch.clicked.connect(
            lambda: context.live.start_search(ui.spinSearchRange.value())
        )
        ui.buttonFringeAbort.clicked.connect(context.live.abort_search)
        ui.buttonStoreZero.clicked.connect(context.live.store_zero_mark)
        context.scan.state_changed.connect(self._update_search_controls)
        context.scan.progress.connect(self._on_search_progress)
        context.live.search_finished.connect(self._on_search_finished)
        context.stage.status_updated.connect(self._update_search_controls)
        context.camera.attached_changed.connect(self._update_search_controls)
        self._update_search_controls()
        self._on_camera_attached(False)

    # ---- helpers -------------------------------------------------------------------------
    def _default_strip_center(self) -> int:
        w, h = self.context.camera.sensor_size
        ori = self.context.session.strip_orientation
        return (h if ori == StripOrientation.HORIZONTAL else w) // 2

    def _sync_strip(self) -> None:
        s = self.context.session
        if s.strip_center is None:
            s.set_strip(center=self._default_strip_center())
            return
        self.ui.cameraView.set_strip(s.strip_orientation, s.strip_center, s.strip_width)

    # ---- view -> session -----------------------------------------------------------------
    def clear_pixel(self) -> None:
        """Forget the picked pixel: marker, fringe tracking and the A-scan source are reset."""
        self.context.session.set_pixel(None)

    def _on_pixel_clicked(self, x: int, y: int) -> None:
        self.context.session.set_pixel((x, y))

    def _on_strip_dragged(self, center: int) -> None:
        self.context.session.set_strip(center=center)

    def _on_orientation_toggled(self, horizontal: bool) -> None:
        ori = StripOrientation.HORIZONTAL if horizontal else StripOrientation.VERTICAL
        s = self.context.session
        s.set_strip(orientation=ori, center=None)
        s.set_strip(center=self._default_strip_center())  # re-centre for the new axis
        self._sync_strip()

    def _on_select_roi_toggled(self, on: bool) -> None:
        s = self.context.session
        if on and s.roi is None:
            cam_roi = self.context.camera.settings.roi
            w, h = self.context.camera.sensor_size
            x0, y0 = (cam_roi.x0, cam_roi.y0) if cam_roi else (0, 0)
            width, height = (cam_roi.width, cam_roi.height) if cam_roi else (w, h)
            s.set_roi(
                Roi(
                    x0 + width // 4,
                    y0 + height // 4,
                    x0 + 3 * width // 4 - 1,
                    y0 + 3 * height // 4 - 1,
                )
            )
        self.ui.cameraView.show_roi_selection(on, s.roi)

    def _on_roi_full(self) -> None:
        """Mark the whole sensor as the ROI (and show it for editing)."""
        w, h = self.context.camera.sensor_size
        self.context.session.set_roi(Roi(0, 0, w - 1, h - 1))
        self.ui.checkSelectRoi.setChecked(True)
        self.ui.cameraView.show_roi_selection(True, self.context.session.roi)

    def _on_roi_clear(self) -> None:
        self.context.session.set_roi(None)
        self.ui.checkSelectRoi.setChecked(False)
        self.ui.cameraView.show_roi_selection(False)

    def _on_roi_changed(self, roi: object) -> None:
        """Session ROI changed (drawn, set to the full image, loaded from a preset)."""
        cfg, ui = self.context.config, self.ui
        ui.buttonRoiClear.setEnabled(roi is not None)
        if roi is None:
            ui.valueRoi.setText(cfg.text("live_tab.roi_none"))
            return
        assert isinstance(roi, Roi)
        ui.valueRoi.setText(
            cfg.text("live_tab.roi_format", x0=roi.x0, y0=roi.y0, w=roi.width, h=roi.height)
        )
        if ui.checkSelectRoi.isChecked():
            ui.cameraView.show_roi_selection(True, roi)

    # ---- session -> view -----------------------------------------------------------------
    def _on_pixel_changed(self, pixel: object) -> None:
        self.ui.cameraView.set_pixel(pixel)  # type: ignore[arg-type]
        self.ui.buttonClearPixel.setEnabled(pixel is not None)
        if pixel is None:
            self.ui.valuePicked.setText(self._pixel_text)
        self.ui.fringePlot.clear_data()
        self.ui.fringePlot.clear_overlay()
        self.ui.buttonStoreZero.setEnabled(False)

    # ---- fringe finder -------------------------------------------------------------------
    def _update_search_controls(self, *_args: object) -> None:
        ctx, ui = self.context, self.ui
        searching = ctx.live.is_searching
        if searching:
            ui.fringePlot.clear_overlay()
        idle = not ctx.scan.is_busy
        ready = idle and ctx.camera.is_attached and ctx.stage.moves_allowed
        ui.buttonFringeSearch.setEnabled(ready)
        ui.buttonFringeAbort.setEnabled(searching)
        ui.spinSearchRange.setEnabled(idle)
        result = ctx.live.last_search
        ui.buttonStoreZero.setEnabled(idle and result is not None and result.found)

    def _on_search_progress(self, fraction: float, _frames: int, _pos: float, phase: str) -> None:
        if not self.context.live.is_searching:
            return
        cfg, ui = self.context.config, self.ui
        ui.progressSearch.setValue(round(100 * fraction))
        ui.progressSearch.setFormat(cfg.text(f"scan_panel.phase_{phase}") + " (%p %)")

    def _on_search_finished(self, result: FringeSearchResult) -> None:
        cfg, ui = self.context.config, self.ui
        ui.progressSearch.setValue(0 if result.aborted else 100)
        ui.progressSearch.setFormat(cfg.text("scan_panel.phase_done"))
        profile = result.fine if result.fine is not None else result.coarse
        if profile is not None and not result.aborted:
            ui.fringePlot.set_overlay(
                profile.z_um, profile.modulation, result.position_um if result.found else None
            )
        if result.aborted:
            text = cfg.text("live_tab.search_aborted")
        elif result.found:
            text = cfg.text(
                "live_tab.search_found_format",
                position=result.position_um,
                delta=result.position_um - result.start_um,
                snr=(result.fine or result.coarse).snr,  # type: ignore[union-attr]
            )
        else:
            text = cfg.text("live_tab.search_not_found_format", range=result.range_um)
        ui.valueSearch.setText(text)
        self._update_search_controls()

    def _on_pixel_value(self, gray: object, contrast: object) -> None:
        pixel = self.context.session.pixel
        if pixel is None or gray is None:
            return
        cfg = self.context.config
        text = cfg.text("live_tab.pixel_format", x=pixel[0], y=pixel[1], gray=gray)
        if contrast is not None:
            text += cfg.text("live_tab.contrast_format", contrast=contrast)
        self.ui.valuePicked.setText(text)

    def _on_camera_attached(self, attached: bool) -> None:
        w, h = self.context.camera.sensor_size
        self.ui.cameraView.set_sensor_size(w, h)
        if attached:
            self.ui.cameraView.reset_view()
            self._sync_strip()

    # ---- frames --------------------------------------------------------------------------
    def _on_frame(self, frame: CameraFrame) -> None:
        self.ui.cameraView.set_image(frame.image, frame.roi)
        self._update_profile(frame)

    def _update_profile(self, frame: CameraFrame) -> None:
        s = self.context.session
        if s.strip_center is None:
            return
        img, roi = frame.image, frame.roi
        lo, hi = strip_bounds(s.strip_center, s.strip_width)
        if s.strip_orientation == StripOrientation.HORIZONTAL:
            r0, r1 = max(lo, roi.y0) - roi.y0, min(hi, roi.y1 + 1) - roi.y0
            if r1 <= r0:
                self.ui.profilePlot.clear_profile()
                return
            y = img[r0:r1].mean(axis=0)
            x = np.arange(roi.x0, roi.x1 + 1)
        else:
            c0, c1 = max(lo, roi.x0) - roi.x0, min(hi, roi.x1 + 1) - roi.x0
            if c1 <= c0:
                self.ui.profilePlot.clear_profile()
                return
            y = img[:, c0:c1].mean(axis=1)
            x = np.arange(roi.y0, roi.y1 + 1)
        self.ui.profilePlot.set_profile(x, y)
