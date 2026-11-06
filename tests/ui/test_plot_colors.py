"""The plot colour set comes from ``plot_colors`` in config.json."""

from __future__ import annotations

import logging

import pytest

from oct_ui.infrastructure.config import load_config
from oct_ui.ui.plot_colors import PlotColors, plot_colors, set_plot_colors
from oct_ui.ui.widgets.ascan_plot import AScanPlot
from oct_ui.ui.widgets.bscan_view import BScanView
from oct_ui.ui.widgets.calibration_plot import CalibrationPlot
from oct_ui.ui.widgets.camera_view import CameraView
from oct_ui.ui.widgets.fringe_plot import FringePlot
from oct_ui.ui.widgets.profile_plot import ProfilePlot
from oct_ui.ui.widgets.spectrum_plot import SpectrumPlot


@pytest.fixture(autouse=True)
def reset_colors():
    yield
    set_plot_colors(None)


def _rgb(pen) -> tuple[int, int, int]:
    return pen.color().getRgb()[:3]


def test_packaged_config_defines_every_colour(caplog):
    with caplog.at_level(logging.WARNING, logger="oct_ui"):
        colors = PlotColors.from_config(load_config())
    assert not [r for r in caplog.records if "plot_colors" in r.getMessage()]
    assert colors.signal == (31, 119, 180)  # matplotlib's tab:blue
    assert colors.accent == (255, 127, 14)  # tab:orange
    assert len(colors.markers) >= 3 and len(colors.series) >= 2


def test_widgets_use_the_configured_colours(qtbot):
    config = load_config(
        overrides={"plot_colors": {"signal": [1, 2, 3], "accent": [4, 5, 6], "peak": [7, 8, 9]}}
    )
    set_plot_colors(PlotColors.from_config(config))
    plot = AScanPlot()
    qtbot.addWidget(plot)
    assert _rgb(plot._signal.opts["pen"]) == (1, 2, 3)
    assert _rgb(plot._envelope.opts["pen"]) == (4, 5, 6)
    assert plot._peaks.opts["brush"].color().getRgb()[:3] == (7, 8, 9)
    profile = ProfilePlot()
    qtbot.addWidget(profile)
    assert _rgb(profile._curve.opts["pen"]) == (4, 5, 6)


def test_every_plot_widget_builds_with_the_default_colours(qtbot):
    for widget in (
        AScanPlot(),
        BScanView(),
        CalibrationPlot(),
        CameraView(),
        FringePlot(),
        ProfilePlot(),
        SpectrumPlot(),
    ):
        qtbot.addWidget(widget)


def test_the_main_window_applies_its_config(qtbot):
    from oct_ui.ui.windows.main_window import MainWindow

    config = load_config(overrides={"plot_colors": {"accent": [10, 20, 30]}})
    win = MainWindow(config, simulate=True, persist=False)
    qtbot.addWidget(win)
    assert plot_colors().accent == (10, 20, 30)


def test_a_malformed_entry_falls_back_to_grey_and_is_logged(caplog):
    config = load_config(overrides={"plot_colors": {"signal": [1, 2], "markers": "red"}})
    with caplog.at_level(logging.WARNING, logger="oct_ui"):
        colors = PlotColors.from_config(config)
    assert colors.signal == (160, 160, 160) and colors.markers == ((160, 160, 160),)
    assert colors.marker(2) == (160, 160, 160)  # fewer markers than needed: the last is reused
    assert colors.accent == (255, 127, 14)
    messages = " ".join(r.getMessage() for r in caplog.records)
    assert "plot_colors.signal" in messages and "plot_colors.markers" in messages


def test_colours_may_be_rgb_hex_or_matplotlib_names(caplog):
    config = load_config(
        overrides={
            "plot_colors": {
                "signal": [1, 2, 3],
                "accent": "#0a0b0c",
                "trace": "tab:red",
                "spectrum": "C2",
                "markers": ["C0", "tab:gray"],
            }
        }
    )
    with caplog.at_level(logging.WARNING, logger="oct_ui"):
        colors = PlotColors.from_config(config)
    assert not caplog.records
    assert colors.signal == (1, 2, 3) and colors.accent == (10, 11, 12)
    assert colors.trace == (214, 39, 40) and colors.spectrum == (44, 160, 44)
    assert colors.markers == ((31, 119, 180), (127, 127, 127))


def test_an_unknown_colour_name_falls_back_to_grey(caplog):
    config = load_config(overrides={"plot_colors": {"signal": "tab:magenta", "peak": "C10"}})
    with caplog.at_level(logging.WARNING, logger="oct_ui"):
        colors = PlotColors.from_config(config)
    assert colors.signal == colors.peak == (160, 160, 160)
    assert len(caplog.records) == 2


def test_the_tab10_table_matches_matplotlib():
    mpl = pytest.importorskip("matplotlib")
    from oct_ui.ui.plot_colors import TAB10

    cycle = mpl.rcParamsDefault["axes.prop_cycle"].by_key()["color"]
    assert [hex_ for _name, hex_ in TAB10] == cycle


def _gradient_colors(hist) -> list:
    return hist.gradient.colorMap().getColors().tolist()


def _preset_colors(name: str) -> list:
    import pyqtgraph as pg

    hist = pg.HistogramLUTItem()
    hist.gradient.loadPreset(name)
    return _gradient_colors(hist)


def test_image_views_use_the_configured_gradient_presets(qtbot):
    colors = PlotColors.from_config(load_config())
    assert colors.gradient("camera_view") == "greyclip"  # saturated pixels show up
    assert colors.gradient("bscan_view") == "grey"
    config = load_config(
        overrides={"gradient_presets": {"camera_view": "Gray_Clipped", "bscan_view": "viridis"}}
    )
    custom = PlotColors.from_config(config)
    assert custom.gradient("camera_view") == "greyclip"  # tolerant spelling
    set_plot_colors(custom)
    camera, bscan = CameraView(), BScanView()
    qtbot.addWidget(camera)
    qtbot.addWidget(bscan)
    assert _gradient_colors(camera._hist) == _preset_colors("greyclip")
    assert _gradient_colors(bscan._hist) == _preset_colors("viridis")


def test_an_unknown_gradient_preset_falls_back_to_grey(caplog):
    config = load_config(overrides={"gradient_presets": {"camera_view": "rainbow-unicorn"}})
    with caplog.at_level(logging.WARNING, logger="oct_ui"):
        colors = PlotColors.from_config(config)
    assert colors.gradient("camera_view") == "grey"
    assert any("gradient_presets.camera_view" in r.getMessage() for r in caplog.records)
