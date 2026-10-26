"""Central tabs. Importing this package registers the built-in tabs."""

from oct_ui.ui.tabs import analysis_tab, ascan_tab, bscan_tab, calibration_tab, live_tab  # noqa: F401
from oct_ui.ui.tabs.registry import TabBase, TabRegistry

__all__ = ["TabBase", "TabRegistry"]
