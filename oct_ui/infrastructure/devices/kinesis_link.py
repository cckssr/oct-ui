"""USB transport selection for Thorlabs Kinesis controllers (KDC101) under pylablib.

pylablib talks to Kinesis devices through pyft232, which needs the FTDI D2XX library
(``ftd2xx.dll``, installed with the FTDI/Kinesis driver on Windows). On macOS the
K-Cube's custom FTDI product id is not bound to a serial port and no D2XX library is
installed, so there the pure-Python ``pyftdi`` (on top of libusb, like the camera) is
plugged into pylablib's pyserial backend through an ``ftdi://`` URL.
"""

from __future__ import annotations

import contextlib
import sys
from dataclasses import dataclass
from typing import Any

FTDI_VENDOR_ID = 0x0403
# Thorlabs-specific FTDI product ids (K-Cubes / T-Cubes)
KINESIS_PRODUCT_IDS = (0xFAF0, 0xFAF1)
_BAUDRATE = 115_200

BACKENDS = ("auto", "pyftdi", "ft232")


@dataclass(frozen=True)
class KinesisPort:
    serial: str
    product_id: int
    description: str


def resolve_backend(backend: str) -> str:
    """Map ``"auto"`` to ``"ft232"`` on Windows (D2XX driver present) and ``"pyftdi"`` elsewhere."""
    if backend not in BACKENDS:
        raise ValueError(f"unknown Kinesis backend {backend!r}, expected one of {BACKENDS}")
    if backend != "auto":
        return backend
    if sys.platform == "win32":
        try:
            import ft232  # noqa: F401
        except (ImportError, OSError, NameError):
            return "pyftdi"
        return "ft232"
    return "pyftdi"


def list_ports(backend: str = "auto") -> list[KinesisPort]:
    """Connected Kinesis controllers for the given backend."""
    if resolve_backend(backend) == "ft232":
        from pylablib.devices import Thorlabs

        return [
            KinesisPort(str(serial), KINESIS_PRODUCT_IDS[0], str(desc))
            for serial, desc in Thorlabs.list_kinesis_devices()
        ]
    import usb.core

    ports = []
    for pid in KINESIS_PRODUCT_IDS:
        for dev in usb.core.find(find_all=True, idVendor=FTDI_VENDOR_ID, idProduct=pid):
            try:
                serial, product = dev.serial_number, dev.product
            except (ValueError, usb.core.USBError):
                continue  # no access to string descriptors (device busy or no permission)
            ports.append(KinesisPort(str(serial), pid, str(product)))
    return ports


def connection_for(port: KinesisPort, backend: str = "auto") -> Any:
    """pylablib ``conn`` argument for ``Thorlabs.KinesisMotor``."""
    if resolve_backend(backend) == "ft232":
        return port.serial
    import pyftdi.serialext  # noqa: F401  (registers the ftdi:// pyserial URL handler)
    from pyftdi.ftdi import Ftdi

    with contextlib.suppress(ValueError):  # already registered
        Ftdi.add_custom_product(FTDI_VENDOR_ID, port.product_id, f"kinesis_{port.product_id:04x}")
    url = f"ftdi://{FTDI_VENDOR_ID:#06x}:{port.product_id:#06x}:{port.serial}/1"
    return ("serial", {"port": url, "baudrate": _BAUDRATE, "rtscts": True})
