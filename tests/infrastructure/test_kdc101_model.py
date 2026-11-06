"""The KDC101 adapter tells an MTS25 from an MTS50 (stage ID stored in the controller)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from oct_ui.infrastructure.devices import kdc101_stage
from oct_ui.infrastructure.devices.kdc101_stage import Kdc101Stage


class FakeMotor:
    def __init__(self, stage_name: str | None) -> None:
        self._stage_name = stage_name

    def flush_comm(self) -> None: ...

    def _autodetect_stage(self) -> str | None:
        return self._stage_name

    def setup_velocity(self, **_kw):
        return SimpleNamespace(max_velocity=1e-3)

    def close(self) -> None: ...


@pytest.fixture
def open_stage(monkeypatch):
    def make(stage_name: str | None, **kwargs) -> Kdc101Stage:
        motor = FakeMotor(stage_name)
        thorlabs = SimpleNamespace(KinesisMotor=lambda _conn, scale: motor)
        monkeypatch.setattr(kdc101_stage, "_import_thorlabs", lambda: thorlabs)
        port = SimpleNamespace(serial="27000001")
        monkeypatch.setattr(kdc101_stage.kinesis_link, "list_ports", lambda _b: [port])
        monkeypatch.setattr(kdc101_stage.kinesis_link, "connection_for", lambda _p, _b: "conn")
        stage = Kdc101Stage(**kwargs)
        stage.open()
        return stage

    return make


@pytest.mark.parametrize(
    ("stage_id", "label", "travel_um"),
    [("MTS25-Z8", "MTS25/M-Z8", 25_000.0), ("MTS50-Z8", "MTS50/M-Z8", 50_000.0)],
)
def test_model_and_travel_come_from_the_controller(open_stage, stage_id, label, travel_um):
    stage = open_stage(stage_id)
    assert stage.model == label
    assert stage._max_um == travel_um


def test_unknown_stage_keeps_the_configured_travel(open_stage):
    stage = open_stage(None, max_um=12_000.0)
    assert stage.model is None
    assert stage._max_um == 12_000.0


def test_config_model_replaces_the_detection(open_stage):
    stage = open_stage(None, model="MTS50-Z8")
    assert stage.model == "MTS50/M-Z8"
    assert stage._max_um == 50_000.0


def test_travel_is_reset_when_another_stage_is_opened(open_stage):
    stage = open_stage("MTS50-Z8", max_um=25_000.0)
    stage.close()
    stage._detect_model = lambda _motor: None  # type: ignore[method-assign]
    stage.open()
    assert stage._max_um == 25_000.0
