# Architecture

How OCT-UI is organised and the rules that keep it maintainable. It follows the blueprint of
`../polarisation-ui/ARCHITECTURE.md` (three layers, controllers, one place for Qt threads, mocks
next to drivers, Designer forms, one configuration file). What the software computes is described
in [PHYSICS.md](PHYSICS.md) and [ALGORITHMS.md](ALGORITHMS.md); the requirements are in
[CONCEPT.md](CONCEPT.md).

## 1. Three layers

```text
ui/  ──►  infrastructure/  ──►  core/          (ui/ may also import core/ directly)
```

| Layer                    | Contains                                                                                        | Must not import                     |
| ------------------------ | ----------------------------------------------------------------------------------------------- | ----------------------------------- |
| `oct_ui/core/`           | models, scan planning, correlation, processing, analysis, calibration maths, simulation physics | Qt, hardware SDKs, `h5py`, file I/O |
| `oct_ui/infrastructure/` | device adapters and mocks, scan engine, HDF5 storage, exports, configuration, logging           | Qt, except in `qt_threads.py`       |
| `oct_ui/ui/`             | widgets, controllers, tabs, main window                                                         | –                                   |

```text
oct_ui/
├── core/                    pure Python + NumPy/SciPy, unit-tested against synthetic data
│   ├── models.py            dataclasses shared by all layers (the contract between them)
│   ├── scan_planning.py     ScanSettings → ScanPlan (ROI, velocity, fps, errors/warnings)
│   ├── correlation.py       frame ↔ stage position: timestamp / hardware trigger / nominal
│   ├── processing.py        DC removal, envelopes (lsq, Hilbert, five-step), reductions
│   ├── pipeline.py          correlate + process a Measurement (after a scan and in Review)
│   ├── analysis.py          peaks, FWHM, Gaussian fit, spectrum, group index
│   ├── calibration.py       sync offset and length scale
│   ├── fringe_search.py     white-light fringe search planning and locating
│   ├── simulation.py        physics of the simulated setup (shared by mocks and tests)
│   └── serialization.py     JSON-friendly conversion of settings, plan, quality
├── infrastructure/
│   ├── devices/             base.py (protocols), tsi_camera_device.py, thorlabs_sdk_camera.py, kdc101_stage.py,
│   │                        kinesis_link.py (USB transport), discovery.py (factory)
│   ├── mocks/               mock camera/stage on one simulated bench
│   ├── acquisition.py       the scan engine (Qt-free, blocking, runs on a worker thread)
│   ├── calibration.py       calibration runs on top of the engine; user calibration file
│   ├── storage.py           HDF5 writer/reader (appended while scanning)
│   ├── export.py            CSV, PNG/TIFF/OME-TIFF, presets
│   ├── qt_threads.py        ALL Qt threads: camera, stage, scan, connect workers
│   ├── config.py, logging.py, auto_exposure.py
├── pyqt/                    Qt Designer .ui files and generated *_ui.py (pyside6-uic)
└── ui/
    ├── context.py           AppContext: config, session and controllers handed to tabs
    ├── session_state.py     shared state: picked pixel, strip, ROI, marks, data folder, calibration
    ├── controllers/         bridges between workers and widgets (see §3)
    ├── tabs/                Live, A-scan, B-scan, Review, Calibration (registry pattern)
    ├── profile.py           hides the tabs/widgets of the active profile (§8)
    ├── launcher.py          owns the main window, rebuilds it when the profile is switched
    ├── widgets/             panels and plots; thin Python on top of the Designer forms
    ├── windows/main_window.py
    ├── shortcuts.py         key-string handling and the generated shortcut documentation
    └── i18n.py              applies the German strings from config.json to Designer widgets
```

**Why this layout.** The numerical heart (`core/`) can be tested without Qt, devices or files and
reused in scripts and notebooks; devices can be swapped for mocks behind one protocol; the UI never
sees a driver object, only controllers and frozen dataclasses. The dependency direction is enforced
by convention and by review (`core/` is importable with only NumPy and SciPy installed).

**Signals carry primitives, NumPy arrays or frozen dataclasses from `core/models.py`** – never
device objects – so queued connections across threads are safe and cheap.

## 2. Devices behind protocols

`infrastructure/devices/base.py` defines `CameraDevice` and `StageDevice` as runtime-checkable
`Protocol`s; both the real adapters and the mocks implement them.

| Device | Real adapter                                                                       | Mock                           | Notes                                                                                                                        |
| ------ | ---------------------------------------------------------------------------------- | ------------------------------ | ---------------------------------------------------------------------------------------------------------------------------- |
| Camera | `TsiCameraDevice` (`tsi_camera`) or `ThorlabsSdkCameraDevice` (`thorlabs_tsi_sdk`) | `mocks.mock_camera.MockCamera` | poll API; frames carry counter, camera timestamp, host receive time; `camera.backend` = `auto \| tsi_camera \| thorlabs_sdk` |
| Stage  | `Kdc101Stage` (pylablib `KinesisMotor`)                                            | `mocks.mock_stage.MockStage`   | positions in µm; one lock around every device call; stop never queues behind a poll                                          |

- **Vendor DLLs only for the optional Windows camera backend.** The camera uses the own driver
  (`tsi_camera`) or, on Windows, the official Thorlabs SDK (`thorlabs_sdk_camera.py`; one
  process-wide `TLCameraSDK`, the DLL directory is found automatically or set in
  `camera.sdk_dll_dir`); the stage uses `pylablib-lightweight`
  (no PyQt5, which would clash with PySide6). The KDC101's USB transport is `pyftdi` over libusb on
  macOS/Linux and `pyft232` with the FTDI D2XX driver on Windows (`kinesis_link.py`,
  `stage.backend` = `auto | pyftdi | ft232`).
- **Lazy imports.** Driver packages are imported inside `open()` so the application starts, and the
  simulation works, on a machine without them (`DeviceNotAvailableError`).
- **Mocks live next to the drivers, not in tests.** `SimulationBench` ties a `SimulatedWorld`
  (`core/simulation.py`), a `StageKinematics` (analytic trapezoidal trajectory with ripple and
  encoder quantisation) and a `TriggerLink` together: the mock camera renders exactly what the
  stage kinematics say at each exposure instant, so correlation can be tested against ground truth.
  The user can run the whole application with `--simulate`.
- **Discovery and creation** are in `discovery.py` (`create_devices(config, simulate)` returns a
  `DeviceSet`), which keeps the connection controller independent of concrete classes.

## 3. Controllers

A controller is a `QObject` owned by the application context. It owns **one** worker (or
service), translates the worker's signals into widget updates and the widget's requests into
worker calls, and holds the policy for its device.

| Controller              | Owns / bridges                                | Policy                                                                                     |
| ----------------------- | --------------------------------------------- | ------------------------------------------------------------------------------------------ |
| `ConnectionController`  | `ConnectWorker`, camera and stage controllers | per-device states `disconnected / connecting / connected / error`; simulation switch; LEDs |
| `CameraController`      | `CameraWorker` ↔ camera panel                 | exposure/gain/ROI, debounce, auto exposure, locked during scans                            |
| `StageController`       | `StageWorker` ↔ stage panel                   | home before moving; fast go-to vs. scan velocity; stop; marks                              |
| `LiveController`        | fringe tracker, fringe search                 | monitor callback on the camera thread; coalesced GUI updates                               |
| `ScanController`        | `ScanWorker`, scan panel, `ScanPlan`          | states `idle / scanning / testing / calibrating / searching`; locks manual controls; abort |
| `CalibrationController` | sync/length runs through the scan controller  | keeps a pending result; applies only on request                                            |
| `ShortcutController`    | one application event filter                  | all key bindings from `config.json` (see §8)                                               |

`SessionState` is the single place where a value shared by several tabs lives (picked pixel,
B-scan strip, ROI, marks, data folder, active calibration), emitting change signals: the pixel
picked in the Live tab _is_ the A-scan pixel.

**Rules.**

1. A controller talks to **one** worker; cross-device policy lives in the `ScanController`
   (it locks camera and stage controllers while a job runs).
2. Widgets never call workers; they emit signals that the controller binds (`bind_panel`).
3. Controllers do not know widgets beyond the panel interface they bind to.
4. Guard first: a controller refuses commands that are not allowed in the current state (stage not
   homed, controls locked, no device) and reports through a `message(level, text)` signal rather
   than raising.

## 4. Threads

All `QThread` subclasses are in `infrastructure/qt_threads.py`. Everything else (core, scan engine,
adapters) is plain Python and thread-safe by documentation. Cross-thread communication is by queued
signals and by explicit thread-safe methods.

| Thread  | Class                                | Does                                                                                                                                                                |
| ------- | ------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| GUI     | main thread                          | widgets, controllers, plots                                                                                                                                         |
| Camera  | `CameraWorker`                       | reads frames, stamps host time, feeds the scan consumer with **every** frame, decimated display frames (~25 Hz), stats; owns a command queue (settings, start/stop) |
| Stage   | `StageWorker`                        | executes queued commands in order, polls the status (10 Hz idle / 20 Hz moving), fast position samples during scans; `stop()` is a priority path                    |
| Scan    | `ScanWorker`                         | runs `ScanEngine.run(...)` / calibration / fringe search with a cancel event                                                                                        |
| Connect | `ConnectWorker`                      | opens devices (slow USB) off the GUI thread                                                                                                                         |
| Writer  | `AsyncFrameWriter` (in `storage.py`) | appends rows to HDF5 via a bounded queue; overruns are counted, not blocking                                                                                        |

**Worker contract.**

- Commands return a `Future`; `run_in_thread(fn)` runs a callable on the device's own thread for
  anything that needs the device object.
- The stage's motion commands carry an **epoch**: `stop()` increments it under a motion lock, so a
  move queued before the stop can never start the stage afterwards.
- A failing command emits `command_failed(str)` and the loop continues; a failing _poll_ ends the
  loop with `failed(str)` after three failures in a row, and the connection controller shows the
  device as lost.
- **Back-pressure instead of queues.** The display path allows one frame in flight (acknowledged by
  the GUI); the scan path is a plain consumer callback on the camera thread that does only the
  reduction (§5 of ALGORITHMS.md).
- Workers are `abort()`ed and `wait()`ed in the controller's `detach()`.

## 5. The scan engine

`infrastructure/acquisition.py` holds `ScanEngine`, deliberately Qt-free. It depends on two small
protocols, `CameraControl` and `StageControl`, which `CameraWorker` and `StageWorker` satisfy and
which the tests satisfy with fakes. All its errors are `ScanError(key, **fmt)` with message
**keys**, never German text; `ScanController` maps keys to `config.json → messages`.

Operations: `run` (A-/B-scan), `trigger_test`, `fringe_search`; the calibration runs in
`infrastructure/calibration.py` are built from `run`. See ALGORITHMS.md §3 for the sequence.

## 6. Data flow of a measurement

```text
Scan panel ─► ScanController.plan ─► core.plan_scan ─► ScanPlan (shown, errors disable Start)
Start ─► ScanWorker ─► ScanEngine.run
          │   camera thread:  _Collector(frame) ─► reduce ─► AsyncFrameWriter ─► HDF5
          │   stage thread:   samples (t_req, t_rep, z) ─► HDF5
          ▼
    core.pipeline.evaluate(Measurement) ─► z per frame, envelope, quality
          ▼
ScanController.scan_finished(Measurement) ─► A-scan / B-scan tab (plots, markers, analysis)
```

The `Measurement` dataclass (core/models.py) holds raw timing arrays, signals and (after
`evaluate`) `z_um`, `valid`, `placed`, processed arrays and quality; the Review tab constructs the
same object from a file and can re-evaluate it with other methods.

## 7. User interface

- **Visual structure comes from Qt Designer.** The `.ui` files in `oct_ui/pyqt/` are the source of
  truth; `*_ui.py` are generated with `pyside6-uic` (`oct_ui/pyqt/pyuic.sh`) and never edited. pyqtgraph
  plots are promoted custom widgets. Python code only wires signals and applies state.
- **German texts in Designer.** At run time `ui/i18n.py` applies the strings of `config.json` to the
  forms, which therefore carry no text of their own. So that Qt Creator shows labels and buttons,
  `oct_ui/pyqt/sync_texts.py` copies the same strings into the `.ui` properties (`pyuic.sh` runs it first,
  a test keeps them in sync); `config.json` stays the source of truth and Designer edits of those
  texts are overwritten. `python -m oct_ui.pyqt.preview <form> [--watch]` opens a single form without
  controllers or devices.
- **Window.** A tab widget in the centre, a left dock ("Steuerung": devices, camera, stage), a right
  dock ("Scan": scan panel), a toolbar and a status bar (camera fps, missed/dropped frames, state).
  Both docks are scrollable and collapsible; their minimum width comes from content so that the
  side panels never need horizontal scrolling.
- **Tabs are plug-ins.** `TabBase` subclasses set `tab_id`, `title_key`, `order` and register with
  `@TabRegistry.register`; the main window builds whatever is registered:
  `live` (10), `a_scan` (20), `b_scan` (30), `analysis` (40, "Auswertung"/Review), `calibration` (50).
  A new tab needs no change in the main window. Tabs receive the `AppContext`.
- **Shared A-scan analysis.** `ui/widgets/ascan_analysis_view.py` (`AScanAnalysisView`, form
  `ascan_analysis_view.ui`) holds the A-scan plot, spectrum and the marker / peak / group-index
  column. The A-scan tab and the Review tab each embed one instance and call `bind(context)`.
- **Locking.** While a job runs, `ScanController` locks camera and stage panels; the stop key and
  button always work and abort the job.
- **Responsiveness.** No per-frame signals reach the GUI thread except the decimated display frame;
  plots are updated from timers at 8–25 Hz; the fringe tracker runs on the camera thread.

## 8. Configuration, language and shortcuts

- **One file, `oct_ui/config.json`.** Sections: `application`, `debug`, `camera`, `stage`, `simulation`,
  `live`, `scan`, `optics`, `calibration`, `analysis`, `fringe_search`, `shortcuts`, `messages`, `ui`.
  Tunables and all user-visible strings are there; `AppConfig` offers `get("a.b.c")`, `section()`,
  `text()` and `message(key, **fmt)`. User-level calibration (`calibration.json`) is overlaid from
  the per-user data directory. Tests use `load_config(overrides=...)`.
- **Profiles.** `profiles.<name>` in `config.json` describes a variant of the UI: `hidden_tabs`
  (tab ids that are not built), `hidden_widgets` (Designer object names per root: `main_window`,
  a dock panel or a tab id, hidden by `ui/profile.py`) and `overrides` (merged over the defaults by
  `load_config(profile=...)`, so renamed texts and other settings need no code). `student` is the
  reduced lab-course interface, `expert` (default) the full one. The `Launcher` owns the window:
  switching closes it (scan engine stopped, devices released), builds a new one for the other profile
  and reconnects. Hidden widgets keep working (their defaults apply); a test checks every name.
- **Language.** User-visible UI strings are **German** and live in `config.json`
  (`ui.<form>.<objectName>[@tooltip|@suffix|…]`, applied by `ui/i18n.py`); code, comments,
  docstrings, logs, tests and docs are English. Errors carry keys, not texts.
- **Units in names:** `_um`, `_nm`, `_ms`, `_us`, `_ns`, `_fps`, `_um_s`.
- **Shortcuts.** Bindings are configured as Qt key strings in `config.json → shortcuts` and handled
  by **one application event filter** (`ui/controllers/shortcut_controller.py`), because line
  edits and spin boxes accept `ShortcutOverride` for many combinations and `QShortcut` would never
  fire while they have the focus. Arrows belong to the stage, letters to the camera and the
  application (`Alt+E/D` exposure, `Alt+A` auto exposure); `Esc` always stops the stage and aborts
  the running job; continuous moves are bound to the physical key and stop on release or focus
  loss. `docs/SHORTCUTS.md` is generated (`python -m oct_ui.ui.shortcuts > docs/SHORTCUTS.md`) and
  a test keeps it in sync.

## 9. Resilience and diagnostics

- **Connection state machine** in `ConnectionController` (one owner); each device has its own
  state, LED and connect / disconnect button in the devices panel; a device that fails at runtime
  leaves the other usable; reconnect without restart. The stage adapter reads the stage type
  (MTS25/M-Z8 or MTS50/M-Z8) from the KDC101, shows it next to "Verbunden" and sets the travel
  (25 / 50 mm), which the position inputs and the scan plan follow; `stage.model` in config.json
  overrides the detection.
- **Unsolicited controller messages** and transient poll errors are absorbed in the stage adapter
  and worker (ALGORITHMS.md §8).
- **Crash-safe data.** HDF5 appended and flushed during a scan; aborted scans are readable; the
  quality block and `aborted`/`error` attributes say what happened.
- **Logging.** `get_logger(name)` children of one application logger; console plus a rotating file
  in the per-user data directory (`<user data>/logs`); an excepthook logs uncaught exceptions;
  `debug.level` in the config.
- **Quality, never silence.** Missed frames/triggers, writer overruns and implausible fits are
  surfaced as notes in `FrameQuality` and shown after the scan.

## 10. Testing

`.venv/bin/pytest`; hardware is never required.

| Directory               | What                                                                                     |
| ----------------------- | ---------------------------------------------------------------------------------------- |
| `tests/core/`           | unit tests of the algorithms against synthetic ground truth (`synth_data.py`)            |
| `tests/infrastructure/` | engine, storage, exports, workers and adapters against the mocks / fake motors           |
| `tests/ui/`             | `pytest-qt` tests of the window, controllers, shortcuts, scan flow, small-screen layouts |

Lint with `.venv/bin/ruff check .` (line length 100, rules `E F W I UP B SIM`); generated
`*_ui.py` and the vendor folder `EDU-OCT/` are excluded. Docs and JSON are formatted with
`prettier`.

## 11. Extending

- **New scan mode or correlation method:** add the model fields in `core/models.py`, the
  maths in `core/` with tests, planning checks in `scan_planning.py` (new message keys also go to
  `config.json → messages`), the execution branch in `ScanEngine`, and storage attributes if
  needed. The volume scan (`ScanMode.VOLUME`) and the SD/SS-OCT modes are planned this way.
- **New tab:** subclass `TabBase`, register it; build its form in Qt Designer.
- **New device:** implement the protocol in `base.py`, add a mock on the bench, extend
  `create_devices`.
- **New user-visible text:** add the German string to `config.json`; never hard-code it.
- **New shortcut:** add it to `shortcuts` in `config.json`, register the action in
  `ShortcutController._register_actions`, regenerate `docs/SHORTCUTS.md`.
