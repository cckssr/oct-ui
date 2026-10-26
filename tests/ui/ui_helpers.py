"""Helpers shared by the UI tests."""

from __future__ import annotations


def home(qtbot, ctx) -> None:
    """Run the (fast, simulated) homing and wait until moves are allowed."""
    ctx.stage.home()
    qtbot.waitUntil(lambda: ctx.stage.moves_allowed, timeout=5000)
