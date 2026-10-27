"""Go-to moves use the fast positioning velocity; the velocity field stays the scan velocity."""

from __future__ import annotations

import pytest

from oct_ui.infrastructure.config import load_config
from tests.ui.ui_helpers import home

SIM = {
    "simulation": {"home_duration_s": 0.15, "accel_um_s2": 40_000.0},
    "stage": {"default_velocity_um_s": 5.0, "positioning_velocity_um_s": 2600.0},
}


@pytest.fixture
def config():
    return load_config(overrides=SIM)


def _kin(win):
    return win.context.connection.devices.bench.kinematics


def test_goto_runs_at_the_positioning_velocity_and_restores_the_set_velocity(qtbot, connected):
    ctx, kin = connected.context, _kin(connected)
    home(qtbot, ctx)
    ctx.stage.set_velocity(5.0)
    qtbot.waitUntil(lambda: kin.velocity_um_s == pytest.approx(5.0), timeout=2000)

    ctx.stage.move_to(3000.0)  # 3000 um at 5 um/s would take 10 minutes
    qtbot.waitUntil(lambda: kin.velocity_um_s == pytest.approx(2600.0), timeout=2000)
    assert ctx.stage.status.velocity_um_s == pytest.approx(5.0)  # what the panel shows
    qtbot.waitUntil(
        lambda: ctx.stage.status.position_um > 2999 and not ctx.stage.status.is_moving,
        timeout=8000,
    )
    qtbot.waitUntil(lambda: kin.velocity_um_s == pytest.approx(5.0), timeout=2000)
    assert ctx.stage.status.velocity_um_s == pytest.approx(5.0)


def test_continuous_move_uses_the_set_velocity_after_a_fast_goto(qtbot, connected):
    ctx, kin = connected.context, _kin(connected)
    home(qtbot, ctx)
    ctx.stage.set_velocity(5.0)
    ctx.stage.move_to(500.0)
    qtbot.waitUntil(lambda: kin.velocity_um_s == pytest.approx(2600.0), timeout=2000)
    ctx.stage.jog_start(+1)  # while the fast move is still under way
    qtbot.waitUntil(lambda: kin.velocity_um_s == pytest.approx(5.0), timeout=2000)
    ctx.stage.jog_stop()


def test_a_velocity_change_during_a_fast_goto_applies_afterwards(qtbot, connected):
    ctx, kin = connected.context, _kin(connected)
    home(qtbot, ctx)
    ctx.stage.set_velocity(5.0)
    ctx.stage.move_to(2000.0)
    qtbot.waitUntil(lambda: kin.velocity_um_s == pytest.approx(2600.0), timeout=2000)
    ctx.stage.set_velocity(40.0)
    assert kin.velocity_um_s == pytest.approx(2600.0)
    qtbot.waitUntil(lambda: kin.velocity_um_s == pytest.approx(40.0), timeout=8000)
