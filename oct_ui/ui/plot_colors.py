"""Colour set of the plots (``plot_colors`` in config.json).

Roles: ``signal`` raw interferogram, ``accent`` envelopes, profiles, strip and overlays, ``trace``
time traces and the ROI rectangle, ``spectrum`` spectrum curve, ``peak`` peak symbols,
``pixel_marker`` / ``pixel_marker_hover`` picked-pixel crosshair, ``image_background`` behind the
camera image, ``reference`` extra reference lines. ``markers`` are the draggable depth markers
M1..M3, ``series`` the curves of the calibration plot.

A colour is ``[r, g, b]`` (0-255), a hex string (``"#1f77b4"``) or a name of matplotlib's default
colour cycle (``tab10``): ``"tab:blue"`` ... ``"tab:cyan"`` or ``"C0"`` ... ``"C9"``. The default
colour set of config.json is ``tab10``; matplotlib itself is not needed.

``gradient_presets`` (separate config section) names the pyqtgraph gradient preset of the
histogram / LUT of each image view (``camera_view``, ``bscan_view``): ``grey``, ``greyclip`` (grey,
saturated pixels in red), ``viridis``, ``inferno``, ``plasma``, ``magma``, ``turbo``, ``thermal``,
``flame``, ``yellowy``, ``bipolar``, ``spectrum``, ``cyclic``. Case, ``-`` / ``_`` and the spelling
``gray`` / ``clipped`` do not matter (``gray_clipped`` is ``greyclip``).

Plot widgets are created by the Designer forms, before any config is applied to them, so they ask
:func:`plot_colors` while they are built. ``MainWindow`` calls :func:`set_plot_colors` first.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from oct_ui.infrastructure.config import AppConfig, load_config
from oct_ui.infrastructure.logging import get_logger

_log = get_logger("plot_colors")

Rgb = tuple[int, int, int]
DEFAULT_GRADIENT = "grey"
GRADIENT_VIEWS = ("camera_view", "bscan_view")
_FALLBACK: Rgb = (160, 160, 160)  # used (and logged) for a missing or malformed entry

# matplotlib's default colour cycle ("tab10"), in cycle order: C0 ... C9
TAB10 = (
    ("tab:blue", "#1f77b4"),
    ("tab:orange", "#ff7f0e"),
    ("tab:green", "#2ca02c"),
    ("tab:red", "#d62728"),
    ("tab:purple", "#9467bd"),
    ("tab:brown", "#8c564b"),
    ("tab:pink", "#e377c2"),
    ("tab:gray", "#7f7f7f"),
    ("tab:olive", "#bcbd22"),
    ("tab:cyan", "#17becf"),
)
_NAMED = {name: hex_ for name, hex_ in TAB10} | {f"C{i}": hex_ for i, (_, hex_) in enumerate(TAB10)}
_HEX = re.compile(r"#[0-9a-fA-F]{6}")


def _rgb(value: Any, key: str) -> Rgb:
    if isinstance(value, str):
        text = _NAMED.get(value, value)
        if _HEX.fullmatch(text):
            return (int(text[1:3], 16), int(text[3:5], 16), int(text[5:7], 16))
    elif (
        isinstance(value, (list, tuple))
        and len(value) == 3
        and all(isinstance(c, int) and not isinstance(c, bool) and 0 <= c <= 255 for c in value)
    ):
        return (value[0], value[1], value[2])
    _log.warning(
        "plot_colors.%s must be [r, g, b], '#rrggbb', 'tab:<name>' or 'C0'-'C9', got %r", key, value
    )
    return _FALLBACK


def _rgb_list(value: Any, key: str) -> tuple[Rgb, ...]:
    if not isinstance(value, (list, tuple)) or not value:
        _log.warning("plot_colors.%s must be a list of [r, g, b], got %r", key, value)
        return (_FALLBACK,)
    return tuple(_rgb(v, f"{key}[{i}]") for i, v in enumerate(value))


def _alpha(value: Any, key: str) -> int:
    if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 255:
        return value
    _log.warning("plot_colors.%s must be an integer 0-255, got %r", key, value)
    return 255


def gradient_name(value: Any, key: str) -> str:
    """The pyqtgraph gradient preset called ``value`` (tolerant spelling), else ``grey``."""
    from pyqtgraph.graphicsItems.GradientEditorItem import Gradients

    if isinstance(value, str):
        text = (
            re.sub(r"[\s_-]+", "", value.lower()).replace("gray", "grey").replace("clipped", "clip")
        )
        if text in Gradients:
            return text
    _log.warning("gradient_presets.%s must be one of %s, got %r", key, ", ".join(Gradients), value)
    return DEFAULT_GRADIENT


@dataclass(frozen=True)
class PlotColors:
    signal: Rgb
    accent: Rgb
    trace: Rgb
    spectrum: Rgb
    peak: Rgb
    pixel_marker: Rgb
    pixel_marker_hover: Rgb
    image_background: Rgb
    reference: Rgb
    markers: tuple[Rgb, ...]
    series: tuple[Rgb, ...]
    band_alpha: int
    point_alpha: int
    gradients: dict[str, str] = field(default_factory=dict)  # image view -> gradient preset

    @classmethod
    def from_config(cls, config: AppConfig) -> PlotColors:
        """Colours of ``config``; a missing or malformed entry becomes grey (logged)."""
        section = config.section("plot_colors")
        presets = config.section("gradient_presets")
        rgb = {
            name: _rgb(section.get(name), name)
            for name in (
                "signal",
                "accent",
                "trace",
                "spectrum",
                "peak",
                "pixel_marker",
                "pixel_marker_hover",
                "image_background",
                "reference",
            )
        }
        return cls(
            **rgb,
            markers=_rgb_list(section.get("markers"), "markers"),
            series=_rgb_list(section.get("series"), "series"),
            band_alpha=_alpha(section.get("band_alpha"), "band_alpha"),
            point_alpha=_alpha(section.get("point_alpha"), "point_alpha"),
            gradients={
                view: gradient_name(presets.get(view, DEFAULT_GRADIENT), view)
                for view in GRADIENT_VIEWS
            },
        )

    def gradient(self, view: str) -> str:
        """Gradient preset of the image view ``view`` (``camera_view`` / ``bscan_view``)."""
        return self.gradients.get(view, DEFAULT_GRADIENT)

    def marker(self, index: int) -> Rgb:
        """Colour of marker ``index`` (the last one is reused if there are fewer)."""
        return self.markers[min(index, len(self.markers) - 1)]


_current: PlotColors | None = None


def set_plot_colors(colors: PlotColors | None) -> None:
    """Colour set for plot widgets created from now on (None: the packaged default)."""
    global _current
    _current = colors


def plot_colors() -> PlotColors:
    """The active colour set; the colours of the packaged config.json if none was set."""
    global _current
    if _current is None:
        _current = PlotColors.from_config(load_config())
    return _current
