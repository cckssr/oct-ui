# CLAUDE.md

PySide6 replacement for the Thorlabs EDU-OCT1 Windows software, time-domain OCT first.
Read `docs/CONCEPT.md` before working on anything; it is the specification.

## Hardware

- Camera: Thorlabs Kiralux CS135MU via the own pure-Python driver `tsi_camera` (local checkout `../ThorlabsReverseEngineering/Thorlabs_TSI_Camera`, see its `API.md`). On Windows the camera can instead run on the official Thorlabs Python SDK (`thorlabs_tsi_sdk`, vendor DLLs of ThorCam) so it keeps its Thorlabs driver: `infrastructure/devices/thorlabs_sdk_camera.py`, chosen by `camera.backend` (`auto`: SDK on Windows if installed, otherwise `tsi_camera`). That is the only vendor DLL the app may load; the stage never uses DLLs.
- Stage: MTS25-Z8 on a KDC101 via `pylablib.devices.Thorlabs.KinesisMotor(..., scale="MTS25-Z8")` from `pylablib-lightweight` (no PyQt5; needs `numba`). 34 304 counts/mm = 29.15 nm per count. USB transport is chosen in `infrastructure/devices/kinesis_link.py`: `pyftdi` over libusb on macOS/Linux, pyft232 + FTDI D2XX on Windows.
- Pure Python; targets Windows (lab) and macOS (development).

## Architecture (follows `../polarisation-ui/ARCHITECTURE.md`)

```text
ui/ → infrastructure/ → core/        (ui/ may also import core/ directly)
```

- `oct_ui/core/`: pure Python + numpy/scipy. No Qt, no hardware SDKs, no h5py. Models, scan planning, correlation, processing, analysis, simulation physics.
- `oct_ui/infrastructure/`: device adapters, mocks, storage, acquisition. Qt only inside `infrastructure/qt_threads.py`.
- `oct_ui/ui/`: widgets, controllers, windows. Visual structure in Qt Designer `.ui` files under `oct_ui/pyqt/` (generated `*_ui.py` via `pyside6-uic`); pyqtgraph widgets are promoted custom widgets. Python only wires signals.
- Mocks live in `infrastructure/mocks/` and expose the same interface as the real adapters; the simulation physics is `core/simulation.py`.
- Signals carry primitives, numpy arrays or frozen dataclasses from `core/models.py`.

## Conventions

- User-visible UI strings are **German** and live in `oct_ui/config.json`; code, comments, docstrings, logs, tests and docs are English.
- Keyboard shortcuts live in `config.json` (`shortcuts`, Qt key strings) and are handled by one application event filter (`ui/controllers/shortcut_controller.py`), so they work while a spin box or line edit has the focus. `docs/SHORTCUTS.md` is generated: `.venv/bin/python -m oct_ui.ui.shortcuts > docs/SHORTCUTS.md`, then `prettier --write`; a test keeps it in sync.
- Units in names: `_um`, `_nm`, `_ms`, `_us`, `_ns`, `_fps`, `_um_s`.
- Type hints everywhere, `from __future__ import annotations`, ruff clean (`.venv/bin/ruff check .`).
- Tests: `.venv/bin/pytest` (core → unit tests, infrastructure → against mocks, ui → pytest-qt). Hardware is never required for tests.

## Environment

- venv: `.venv` (Python 3.14). Run tools as `.venv/bin/python`, `.venv/bin/pytest`, `.venv/bin/ruff`.
- Run the app: `.venv/bin/python -m oct_ui --simulate`.
