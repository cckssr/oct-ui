from __future__ import annotations

import sys

import pytest

from oct_ui.infrastructure.devices import kinesis_link
from oct_ui.infrastructure.devices.kinesis_link import KinesisPort


def test_auto_backend_is_pyftdi_outside_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")
    assert kinesis_link.resolve_backend("auto") == "pyftdi"


def test_explicit_backend_is_kept() -> None:
    assert kinesis_link.resolve_backend("ft232") == "ft232"


def test_unknown_backend_rejected() -> None:
    with pytest.raises(ValueError):
        kinesis_link.resolve_backend("visa")


def test_pyftdi_connection_url() -> None:
    port = KinesisPort("27265948", 0xFAF0, "Brushed Motor Controller")
    backend, params = kinesis_link.connection_for(port, "pyftdi")
    assert backend == "serial"
    assert params["port"] == "ftdi://0x0403:0xfaf0:27265948/1"
    assert params["baudrate"] == 115_200
    # registering the custom product twice must not fail
    kinesis_link.connection_for(port, "pyftdi")


def test_ft232_connection_is_serial_number() -> None:
    port = KinesisPort("27265948", 0xFAF0, "KDC101")
    assert kinesis_link.connection_for(port, "ft232") == "27265948"
