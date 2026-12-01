"""The KDC101 position trigger only fires when its parameters are written in the right order."""

from __future__ import annotations

import pytest

from oct_ui.core.models import TriggerSettings
from oct_ui.infrastructure.devices.kdc101_stage import Kdc101Stage


class RecordingMotor:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    def setup_kcube_trigpos(self, **kw) -> None:
        self.calls.append(("trigpos", kw))

    def setup_kcube_trigio(self, **kw) -> None:
        self.calls.append(("trigio", kw))


@pytest.fixture
def stage():
    s = Kdc101Stage()
    s._motor = RecordingMotor()
    return s


def test_the_position_parameters_are_written_before_the_pulse_mode(stage):
    stage.configure_trigger(TriggerSettings(start_um=1000.0, step_counts=3, num_pulses=50))
    assert [name for name, _ in stage._motor.calls] == ["trigpos", "trigio"]


def test_one_cycle_is_requested_because_zero_cycles_send_no_pulse(stage):
    stage.configure_trigger(TriggerSettings(start_um=1000.0, step_counts=3, num_pulses=50))
    assert stage._motor.calls[0][1]["ncycles"] == 1


def test_backward_scans_use_the_reverse_pulse_mode(stage):
    stage.configure_trigger(
        TriggerSettings(start_um=1000.0, step_counts=3, num_pulses=50, forward=False)
    )
    assert stage._motor.calls[-1] == ("trigio", {"trig1_mode": "out_pulse_bk", "trig1_pol": True})


def test_disabling_the_trigger_switches_the_output_off(stage):
    stage.configure_trigger(None)
    assert stage._motor.calls == [("trigio", {"trig1_mode": "off"})]


def test_the_default_pulse_is_long_enough_for_the_camera():
    assert TriggerSettings(start_um=0.0, step_counts=1, num_pulses=1).pulse_width_us >= 100.0
