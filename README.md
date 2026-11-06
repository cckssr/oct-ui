# OCT-UI

A PySide6 replacement for the Windows software of the **Thorlabs EDU-OCT1(/M)** kit, starting with
**time-domain OCT (TD-OCT)**: live camera, motorised stage, A-scans, B-scans, calibrations and
analysis in one pure-Python application that runs on Windows (lab PCs) and macOS (development).

The key difference to the original software: **every camera frame gets a measured stage position**
(from timestamps or hardware trigger pulses) instead of the assumption `start + i·v/fps`, and all raw
timing data are stored, so a measurement can be re-evaluated later with another method.

## Features

- **ROI and signal source:** mark a rectangle (ROI) or the whole image in the live view and use it as the source of an A-scan (mean) or B-scan (lateral line), or keep the picked pixel / strip.
- **Live view** with exposure, gain and ROI control, saturation indicator, pixel picker,
  line profile, B-scan strip, fringe-contrast tracker and an **automatic white-light fringe search**.
- **Stage control** (MTS25/M-Z8 or MTS50/M-Z8 on a KDC101, detected on connect): homing, go-to, jog steps, continuous move while a key is
  held, immediate stop, named marks; fast positioning moves independent of the scan velocity.
- **A-scan and B-scan** acquisition with three position-correlation methods
  (timestamp, hardware trigger, nominal), pre-run/post-run, plan check before the start
  (frames, duration, Nyquist, fringe contrast, phase step).
- **Processing and analysis**: DC removal, envelopes (position-aware least squares, Hilbert,
  five-step), log/linear display, peaks, FWHM/coherence length, distances, group index,
  spectrum from the interferogram.
- **Calibrations** with the 633 nm alignment laser (stage length scale) and a forward/backward scan
  (timing offset); values are stored with their date and recorded in every measurement.
- **One self-describing HDF5 file per measurement**, written while scanning (an aborted scan is still
  readable); exports to CSV, PNG/TIFF and OME-TIFF; settings presets.
- **Simulation mode** (mock camera and stage with a synthetic sample) for development and for
  preparing at home – no hardware needed.
- **Student profile** (`--profile student`): the same program with only the tabs and fields a lab
  course needs (alignment, A-scan, B-scan, raw data export), see below.
- **German user interface** (all texts in `oct_ui/config.json`), configurable keyboard
  shortcuts, resizable docks that never need horizontal scrolling.

Not yet implemented: volume scans (C-scan) and the spectral-domain / swept-source modes
(see [docs/CONCEPT.md](docs/CONCEPT.md), section 10).

## Hardware

| Part       | Model                                                                     |
| ---------- | ------------------------------------------------------------------------- |
| Camera     | Thorlabs Kiralux **CS135MU**, 1280×1024, 10 bit, USB 3                    |
| Stage      | **MTS25-Z8** (25 mm) or **MTS50-Z8** (50 mm), 34 304 counts/mm (29.15 nm) |
| Controller | **KDC101** K-Cube (DC servo, TRIG ports)                                  |
| Source     | MWHL4 LED + FGL495 (+ filters), alignment laser 633 nm                    |

The camera runs on the own pure-Python driver `tsi_camera` or, on Windows, on the official Thorlabs
Python SDK (`thorlabs_tsi_sdk`, the DLLs of ThorCam), the stage on `pylablib-lightweight`.

## Installation

Python ≥ 3.11 (developed with 3.14).

```bash
# in the project directory
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
# the libusb camera driver is a local checkout next to this repository (not on PyPI):
.venv/bin/pip install -e ../ThorlabsReverseEngineering/Thorlabs_TSI_Camera
```

The camera driver is an optional extra (`pip install -e ".[libusb-camera]"` once `tsi-camera` is
available to pip), so a plain `pip install oct-ui` works for the simulation, the tests and CI.

### Releases

Every tag `v*` (for example `v0.1.0`) triggers `.github/workflows/release.yml`: it checks that the tag
matches the version in `pyproject.toml`, builds the sdist and the wheel and attaches both to a GitHub
release. `.github/workflows/ci.yml` runs `ruff` and `pytest` on Linux, Windows and macOS for every push
to `main` and `feature/**` and for pull requests.

```bash
# bump `version` in pyproject.toml and application.version in oct_ui/config.json, then
git tag -a v0.2.0 -m "OCT-UI 0.2.0" && git push origin v0.2.0
```

### USB drivers

|                                | macOS                                                 | Windows                                                                                                                                                         |
| ------------------------------ | ----------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Camera (`tsi_camera` → libusb) | `brew install libusb`                                 | bind the camera to the **WinUSB** driver (e.g. with Zadig) and provide `libusb-1.0.dll`; the camera is then no longer available to ThorCam / EDU-OCT on that PC |
| Camera (Thorlabs SDK)          | not available                                         | nothing to rebind, see below                                                                                                                                    |
| Stage (KDC101 → FTDI)          | nothing to install: `pyftdi` talks to libusb directly | the **FTDI D2XX** driver, installed with Kinesis/EDU-OCT, used by `pyft232`                                                                                     |

### Camera on Windows with the Thorlabs SDK

The camera can keep its Thorlabs driver. Install ThorCam (or "Scientific Camera Support") from
Thorlabs, then the Python package of the SDK from the toolkit that comes with it (a zip such as
`thorlabs_tsi_camera_python_sdk_package.zip`):

```bash
.venv\Scripts\pip install path\to\thorlabs_tsi_camera_python_sdk_package.zip
```

`camera.backend` in `oct_ui/config.json` is `auto`: the SDK is used on Windows once its package is
installed, otherwise `tsi_camera`. Force one with `thorlabs_sdk` or `tsi_camera`. If the DLLs are not
found, set `camera.sdk_dll_dir` to the directory that contains `thorlabs_tsi_camera_sdk.dll`. Close
ThorCam before connecting (a camera can be open in one program only). The camera timestamps of the two
backends may differ by a constant: repeat the sync-offset calibration after changing the backend.

Each device has its own connect / disconnect button in the devices panel. The stage type is read
from the KDC101; if the controller does not store it, set `stage.model` in `oct_ui/config.json` to
`MTS25-Z8` or `MTS50-Z8`.

The stage transport is chosen automatically; set `stage.backend` in `oct_ui/config.json` to
`pyftdi` or `ft232` to force one. Details: [docs/CONCEPT.md](docs/CONCEPT.md), section 9, and
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), section 2.

## Running

```bash
.venv/bin/python -m oct_ui --simulate     # simulated camera and stage, connects right away
.venv/bin/python -m oct_ui                # real hardware: use "Verbinden" in the toolbar
# equivalent: python main.py, or the installed command `oct-ui`
```

The window starts maximized (`F11` toggles full screen). Set `application.window_mode` in
`oct_ui/config.json` to `fullscreen` or `normal`, or pass `--window-mode` once.

Logs go to `<user data directory>/oct-ui/logs` (rotating file) and the console;
the level is set by `debug.level` in the configuration.

## Student profile

`oct-ui --profile student` (or `application.profile` in `oct_ui/config.json`) starts the reduced
interface for the lab course; `oct-ui` alone starts the full one (profile `expert`). The toolbar
button **Modus wechseln** switches between the two without restarting (the devices are
reconnected; not while a scan runs). Point the desktop link of the lab PCs at
`oct-ui --profile student`.

The student profile shows the tabs **Justage** (live view and fringe finder), **A-Scan** and **B-Scan**
and hides the review and calibration tabs, the correlation method, envelope, pre-run, signal source,
phase step, raw frames, trigger test, frame-rate control and ROI fields. What remains is what the
experiments need: choose a pixel or a strip, set range, step, exposure and wavelength of the source,
scan, and export the raw data (A-scan CSV with position, recorded signal and envelope; B-scan
**Rohdaten (CSV)** with the recorded gray values of every column) plus the B-scan as PNG/TIFF. All
analysis is left to the students.

Profiles live in the `profiles` section of `oct_ui/config.json`: `hidden_tabs`, `hidden_widgets`
(Designer object names per panel or tab id) and `overrides` (renamed texts and other settings merged
over the defaults). Edit `profiles.student` to show or hide more; a test checks that every name exists.

## A first measurement

1. **Verbinden** (or start with `--simulate`), then **Referenzfahrt** (homing). Moves are only
   allowed after homing.
2. In the **Live** tab set the exposure so that the image is not saturated (`Alt+A` for automatic
   exposure) and pick a pixel in the image.
3. Move to the interference position: jog with `Alt+←/→`, or let the **fringe search** find the
   white-light fringes; store the position as a mark.
4. In the scan panel choose A-scan or B-scan, start/end position, step and exposure. The plan shows
   frames, duration, velocity and warnings; **Start** (`Ctrl+Enter`) is disabled with a reason as long as
   the plan has errors.
   For a signal from an area, draw an **ROI** in the Live tab (`ROI zeichnen` or `Ganzes Bild`) and
   choose **Signalquelle** = ROI / Ganzes Bild in the scan panel.
5. The result appears in the **A-Scan** / **B-Scan** tab: interferogram and envelope, markers,
   FWHM, group index, spectrum. Previous measurements are opened in the **Auswertung** tab, which has the same
   A-scan measurement tools (markers, peaks, spectrum, group index) and can re-run correlation and
   processing.
6. Optional but recommended once per setup: **Kalibrierung** tab – length scale with the 633 nm
   laser and timing offset with a forward/backward scan.

All keyboard shortcuts are listed in [docs/SHORTCUTS.md](docs/SHORTCUTS.md) (also `F1` in the program).
`Esc` always stops the stage and aborts a running scan.

## Data

Measurements are saved as `<data folder>/YYYYMMDD_HHMMSS_<mode>_<method>.h5`, with the data folder
selectable in the toolbar. Layout and rationale: [docs/ALGORITHMS.md](docs/ALGORITHMS.md), section 10.
Load them in Python with `h5py`, or in the **Auswertung** tab; `core.pipeline.evaluate` re-computes
positions and envelopes from the stored raw timing data.

## Documentation

| Document                                     | Content                                                                                        |
| -------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| [docs/CONCEPT.md](docs/CONCEPT.md)           | requirements and design intent (the specification)                                             |
| [docs/PHYSICS.md](docs/PHYSICS.md)           | all formulas with references to the EDU-OCT1 manual (Rev. A, DOC-105021)                       |
| [docs/ALGORITHMS.md](docs/ALGORITHMS.md)     | scan planning, acquisition, correlation, processing, calibration and the decisions behind them |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | layers, controllers, threads, devices, configuration, testing                                  |
| [docs/SHORTCUTS.md](docs/SHORTCUTS.md)       | keyboard shortcuts (generated from the configuration)                                          |

The manual itself (`Thorlabs EDU-OCT1 Manual A4.pdf`) and the original software (`EDU-OCT/`) are
kept next to the sources for reference and are not part of the repository.

## Development

```bash
.venv/bin/pytest                           # core: unit, infrastructure: against mocks, ui: pytest-qt
.venv/bin/ruff check . && .venv/bin/ruff format .
.venv/bin/python -m oct_ui.ui.shortcuts > docs/SHORTCUTS.md && prettier --write docs/SHORTCUTS.md
oct_ui/pyqt/pyuic.sh                       # after editing a Designer .ui file: copy the config texts into it, regenerate *_ui.py
.venv/bin/python -m oct_ui.pyqt.preview main_window --watch   # show a .ui form alone (no logic, German texts); omit the name to list forms
```

Conventions: user-visible texts are German and live in `oct_ui/config.json`; code, comments, docs,
logs and tests are English; units appear in names (`_um`, `_nm`, `_ms`, `_fps`, `_um_s`); type hints and
`from __future__ import annotations` everywhere. Hardware is never required for tests. The
architecture rules are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md); `CLAUDE.md` summarises them
for coding assistants.

## Repository layout

```text
oct_ui/core/             algorithms and models (no Qt, no hardware)
oct_ui/infrastructure/   devices, mocks, scan engine, storage, threads, configuration
oct_ui/ui/               controllers, tabs, widgets, main window
oct_ui/pyqt/             Qt Designer forms and generated code
oct_ui/config.json       tunables, shortcuts and all German UI texts
docs/                    concept, physics, algorithms, architecture, shortcuts
tests/                   core, infrastructure and ui tests
```
