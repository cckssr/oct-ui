"""Application entry point: ``python -m oct_ui [--simulate]``."""

from __future__ import annotations

import argparse
import sys

from oct_ui.infrastructure.config import load_config
from oct_ui.infrastructure.logging import exception_hook, get_logger, setup_logging


def parse_args(argv: list[str]) -> tuple[argparse.Namespace, list[str]]:
    parser = argparse.ArgumentParser(description="OCT-UI: time-domain OCT control and analysis")
    parser.add_argument(
        "--simulate", action="store_true", help="start in simulation mode and connect right away"
    )
    parser.add_argument(
        "--profile",
        help="UI profile from config.json (expert, student); default: application.profile",
    )
    parser.add_argument(
        "--window-mode",
        choices=("fullscreen", "maximized", "normal"),
        help="how the window starts (default: application.window_mode in config.json)",
    )
    return parser.parse_known_args(argv)


def main(argv: list[str] | None = None) -> int:
    args, qt_args = parse_args(sys.argv[1:] if argv is None else argv)
    config = load_config(profile=args.profile)
    setup_logging(config.get("debug.level", "info"))
    sys.excepthook = exception_hook
    log = get_logger()

    from PySide6.QtWidgets import QApplication

    from oct_ui.ui.launcher import Launcher

    app = QApplication([sys.argv[0], *qt_args])
    app.setApplicationName(config.get("application.name", "OCT-UI"))
    launcher = Launcher(
        profile=config.profile, window_mode=args.window_mode, simulate=args.simulate, parent=app
    )
    window = launcher.start()
    log.info("OCT-UI started (profile=%s, simulate=%s)", config.profile, args.simulate)
    if args.simulate:
        window.context.connection.connect_devices(True)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
