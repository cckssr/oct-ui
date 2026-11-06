# OCT-UI — Concept

A PySide6 replacement for the Thorlabs EDU-OCT Windows software, focused first on
**time-domain OCT (TD-OCT)**: A-scans, B-scans and later volume scans with a
camera that is _measurably_ correlated to the motorized stage.

Sources: Thorlabs EDU-OCT1 manual Rev. A (ch. 4, 8, 10–12; formulas and page references in [PHYSICS.md](PHYSICS.md)), a strings-level
analysis of EDU-OCT 0.2.2.27 (`EDU-OCT/Bin`), the `tsi_camera` driver
(`ThorlabsReverseEngineering/Thorlabs_TSI_Camera`) and pylablib's Kinesis driver.

---

## 1. Hardware

| Part            | Model                                          | Relevant facts                                                                                                                                                                                              |
| --------------- | ---------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Camera          | Thorlabs Kiralux **CS135MU**                   | 1280×1024, 10 bit mono, USB 3, up to 165 fps full frame (more with small ROI), camera frame counter + timestamp clock, hardware trigger input (`operation_mode="std"`), ROI snapping (width multiple of 16) |
| Linear stage    | **MTS25(/M)-Z8**                               | 25 mm travel, 34 304 encoder counts/mm → **29.15 nm per count**                                                                                                                                             |
| Controller      | **KDC101** K-Cube (DC servo)                   | APT protocol over FTDI USB; 2 SMA trigger ports (TTL) with modes incl. _position-step pulse output_ (`out_pulse_fw`, `out_pulse_bk`)                                                                        |
| Source          | MWHL4 LED + FGL495 (+ FBH600-10/-40, CT600-40) | λ0 ≈ 600 nm, coherence length ≈ 1.3–21 µm depending on filter                                                                                                                                               |
| Alignment laser | 633 nm (632.8 nm)                              | → usable as a length reference for stage calibration                                                                                                                                                        |

Drivers:

- Camera: `tsi_camera` (own driver, pure libusb, verified on macOS with exactly the CS135MU). Poll-based API (`arm()` → `get_pending_frame_or_null()`), `Frame.frame_count`, `Frame.timestamp_ns`, `stream_stats` with missed/dropped counters.
- Camera on Windows (optional): the official Thorlabs Python SDK `thorlabs_tsi_sdk` with the native DLLs of ThorCam, so the camera keeps its Thorlabs driver (no WinUSB rebind). Same poll API (`arm()` + one software trigger → `get_pending_frame_or_null()`), frame counter and relative timestamp; missed frames are counted from gaps in the frame counter. `camera.backend` selects the driver (`auto`: SDK on Windows when installed).
- Stage: **pylablib** `Thorlabs.KinesisMotor(conn, scale="MTS25-Z8")` — home, move_to/move_by, velocity/acceleration, `get_position()`, `setup_kcube_trigio()` and `setup_kcube_trigpos()` (start, step, count, pulse width in the position-trigger mode). PyMeasure has no Kinesis/APT driver. Same approach as `polarisation-ui`.

---

## 2. What the original software does (and where it fails)

TD workflow in EDU-OCT: stage moves at constant velocity, camera free-runs at a
fixed frame rate, **position of frame _i_ is assumed to be `start + i·v/fps`**.
Volume scans sample every 75 nm (λ0/8 at 600 nm) and combine 5 frames with the
5-step phase-shifting formula; A-scans log one pixel at "points per µm".

Weaknesses that motivate this project:

1. **No measured correlation.** Position is inferred from the frame index. Velocity ripple of the DC servo, start-up transients and _every dropped frame_ silently distort the depth axis (the software only warns "Dropped N frames").
2. **Envelope algorithm assumes an exact π/2 phase step**, which is exactly what an imperfect velocity breaks. Step size is locked to multiples of 75 nm.
3. KDC101 trigger outputs and camera hardware trigger are unused (only the rotation-stage DLL even exports trigger functions).
4. Memory-queued acquisition with frame dropping on slow consumers; raw data off by default; temporary TIFF; huge 8-bit output stacks.
5. No background/DC removal, no windowing; envelope/analysis has to be done in Fiji by hand (markers only in the A-scan view).
6. Proprietary `.btf`+`.tid` split OME-TIFF; parameters in a separate XML; A-scan CSV without timestamps or real positions.
7. Windows-only (.NET 4.6.2 / WPF), mode switch requires restart, UI bugs (unit labels "Exposure Time, s", "Position, s"), hang on loading screen requires replugging.

---

## 3. Goals and non-goals

Goals (v1):

- Live camera with exposure/gain/ROI/frame-rate control, saturation and fringe-contrast indicators.
- Full stage control (home, jog, go-to, velocity, stop, reference marks).
- The velocity field sets the continuous-move and scan velocity. Go-to moves (target field, marks, jog steps) run at `stage.positioning_velocity_um_s` instead and put the set velocity back when they are done; the position is reached just as exactly, since the servo does not depend on the travel speed.
- **A-scan and B-scan acquisition with three correlation methods** (section 4), every frame stored with its own position.
- Processing and analysis inside the app: DC removal, envelope, log/linear display, markers, FWHM (coherence length), distances, group index.
- One self-describing data file per measurement (HDF5) + standard exports (CSV, TIFF/OME-TIFF, PNG).
- **Pure Python**, runs on **Windows (lab PCs) and macOS (target/development)**; no .NET, no Kinesis install. The only vendor DLLs are those of the optional Thorlabs SDK camera backend on Windows; otherwise only system-level USB backends are needed (section 9).
- **German UI** (all user-visible strings centralised in `config.json`); code, comments and docs in English.
- Full simulation mode (mock camera + mock stage that produce synthetic interferograms) for development and for students preparing at home.

Later (v2+): volume scan (C-scan) with en-face/orthogonal viewer, MIP, SD-OCT and SS-OCT modes, napari hand-off.

---

## 4. Camera ↔ stage correlation (core of the design)

Every acquired frame gets a **position** `z_i` (stage µm) plus quality
information. The acquisition records _all_ raw timing data so the position
assignment can be recomputed later.

### 4.1 Method A — Timestamp correlation (software)

Camera free-runs with frame-rate control on; stage moves at constant velocity.

Recorded per measurement:

- per frame: `frame_count`, camera `timestamp_ns`, host receive time (`time.perf_counter_ns`)
- stage poll thread (as fast as the APT round-trip allows, ~50–100 Hz): `(t_request, t_reply, position)` → time stamp = midpoint

Position assignment:

1. **Clock mapping camera → host.** Fit `t_host = a·t_cam + b` on the lower envelope of the arrival times (USB latency is only ever positive, so a robust lower-envelope / quantile fit removes jitter and also estimates the clock drift `a`).
2. **Exposure centre.** Frame time = mapped timestamp + `exposure/2` (sign/offset of the camera's timestamp origin is a calibration constant, see 4.4).
3. **Stage trajectory model** `z(t)`: smoothing spline (or piecewise-linear fit) through the polled positions. Constant-velocity residuals are logged as a quality metric (velocity ripple, start-up transient).
4. `z_i = z(t_i)`. Frame gaps from `frame_count` are detected and handled (no index shift possible because every frame carries its own time).

Accuracy: at the TD scan speeds (≈ 10–20 µm/s) a 1 ms timing error is 10–20 nm, i.e. below one encoder count. The limiting factors are the encoder resolution (29 nm) and the poll rate vs. servo ripple.

### 4.2 Method B — Hardware trigger (position-locked)

KDC101 TRIG OUT in _position-step pulse_ mode → CS135MU trigger input, camera in `operation_mode="std"` with 1 frame per trigger.

- `setup_kcube_trigpos(start_fw, step_fw, num_fw, width)` → one pulse every `step` counts while moving forward (backward analogue for reverse scans).
- `z_i = start + i·step`, exact in encoder counts. The pulse marks the exposure _start_, so the frame position is shifted by `direction·v·T_exp/2` to the exposure centre (stored in the correlation extras as `exposure_shift_nm`).
- Step must be an **integer number of encoder counts**: 1 count = 29.15 nm, 2 = 58.3 nm, 3 = 87.5 nm. The UI offers counts, shows the resulting nm and phase step at λ0.
- The UI enforces `v ≤ step / (exposure + readout)` (from the camera's frame-time at the chosen ROI) so no trigger falls into a running exposure.
- Timestamps and stage polls are **recorded as well** (same as method A) for cross-checking: a missed trigger shows up as a doubled inter-frame time and is flagged/repaired instead of shifting the rest of the scan.
- Wiring (cable to be built): KDC101 TRIG1/TRIG2 (SMA, TTL) → CS135MU auxiliary I/O (12-pin Hirose) trigger input. Polarity and pulse width configurable in the app; a "trigger test" (stage jog with N expected pulses → count frames) verifies the cable.

Open hardware risks to test: minimum reliable pulse spacing of the KDC101 at 1–3 counts, pulse timing jitter vs. servo dithering at constant velocity.

### 4.3 Method C — Nominal (compatibility)

`z_i = start + i·v/fps` exactly as the original software. Kept only for comparison and as a fallback; data are still stored with timestamps so A/B can be re-run offline.

(Optional method D, cheap to add: **step-and-shoot** — move, settle, average N frames. Slow, but robust for coarse scans and for teaching.)

### 4.4 Calibrations

- **Sync offset.** Scan the same feature forward and backward (method A): a timing offset Δt shifts the two results by ±v·Δt → solve for Δt, store it in the config.
- **Length scale with the 633 nm laser.** Fringe period in stage displacement is λ/2 = 316.4 nm → checks the counts/mm scale and the velocity uniformity along the travel (the manual's "Task 1" in reverse). Result stored and applied as a correction factor.
- Both calibrations are written with their date to a **user-level file** (`calibration.json` in the user data dir), which is loaded on top of the defaults in `config.json`; the Calibration tab shows the active values and proposes, but never applies, a measured result without confirmation. They are recorded in the root attrs of every measurement file (`calibrations`, `sync_offset_ns`, `length_scale`).
- The sync offset is added to the frame times of the timestamp method. The length scale is applied in `pipeline.evaluate` to the assigned positions as `z' = start + scale·(z − start)` (scan start as the fixed reference, so marks and commanded ranges stay valid); the correlation itself and the raw data stay untouched, so a measurement can be re-evaluated with other values.

---

## 5. Scan modes (TD)

Full-field TD-OCT: the camera sees the sample, the stage moves the sample (z). Each frame is an en-face image at one depth.

| Mode        | Camera ROI                                                                                      | Signal per frame                                                                                                              | Result                            |
| ----------- | ----------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- | --------------------------------- |
| **A-scan**  | small ROI around a picked pixel (e.g. 16×16 → very high fps)                                    | picked pixel and ROI mean stored; analysis uses one pixel or a mean of a sub-region (full ROI frames only with raw saving on) | interferogram + envelope vs. z    |
| **B-scan**  | horizontal or vertical _strip_ (e.g. 1280×16) through a drawn line, or an ROI / the whole image | strip (ROI, whole image) averaged across its short axis → one line per frame                                                  | x–z image                         |
| Volume (v2) | user ROI                                                                                        | full image                                                                                                                    | stack (z, y, x) + envelope volume |

Scan parameters (per mode): start position, end position _or_ signed depth relative to the start (the sweep runs from start to end; an end below the start means a backward scan, so there is no separate direction setting), sampling step (nm, or encoder counts for HW trigger), exposure, correlation method. The app derives velocity and frame rate and shows **estimated frames, duration, data size and Nyquist/phase-step check** before starting:

- sampling: step < λ_min/4 (≈ 124 nm for 495 nm) to sample all fringes
- fringe frequency `f = 2v/λ0`; exposure ≪ 1/f, else the fringe contrast is washed out (sinc factor, manual §11.6, p. 290) → warning
- pre-run distance before `start` to reach constant velocity and remove backlash; post-run after `end`

Helpers:

- **Fringe finder:** live view of the temporal standard deviation of the ROI while jogging, plus an automatic coarse search (slow sweep, stop at maximum modulation). Replaces "find the white-light fringe by eye".
- **Reference marks:** store named stage positions (e.g. "zero OPD", "glass top") and go back to them.

---

## 6. Processing and analysis

All in `core/` (NumPy/SciPy, no Qt), unit-tested against synthetic data.

Pre-processing:

- background/DC removal (moving average or high-pass along z), optional dark frame subtraction
- resampling of the interferogram onto a uniform z-grid using the measured positions

Envelope (selectable):

- **Hilbert / quadrature demodulation** on the resampled signal (default for A/B-scans)
- **Position-aware least-squares phase shifting:** in a sliding window fit `I = a + b·cos(2k0z) + c·sin(2k0z)` with the _measured_ `z_i` → amplitude `√(b²+c²)`. Works for arbitrary step sizes (incl. the 87.5 nm HW-trigger step) and streams well (default for volumes).
- classic **5-step** formula (EDU-OCT compatibility, for teaching/comparison)

Analysis (A-scan view):

- two/three movable markers with Δz (stage), optical/geometric thickness conversion
- envelope peak detection, **FWHM / Gaussian fit → coherence length**
- **FFT of the interferogram → source spectrum** (Fourier-transform spectroscopy with real positions), centre wavelength, bandwidth, theoretical l_c = 2 ln2/π · λ0²/Δλ for comparison
- wavelength from fringe count (manual Task 1)
- group index from peak positions (manual Eq. 66/67) with input of the mechanical thickness

Analysis (B-scan view): linear/log display, contrast, markers with Δz, depth profile along a column, export.

All processing steps and parameters are stored with the result; raw data stay untouched.

---

## 7. Data

One **HDF5** file per measurement (`h5py`), written incrementally during acquisition (chunked, so an aborted scan is still readable):

```text
/attrs                      app version, timestamp, operator/group, mode, correlation method, all settings, calibrations, device serials
/camera/frames              (N, h, w) uint16, chunked — only with "save raw frames" on (default off)
/signal/...                 per-frame reduced signal, always: A-scan pixel/ROI-mean trace, B-scan line per frame
/camera/frame_count         (N,)
/camera/timestamp_ns        (N,)
/camera/host_time_ns        (N,)
/stage/poll_time_ns         (M,)
/stage/poll_position_um     (M,)
/axis/z_um                  (N,) assigned positions (+ /axis/quality flags)
/processed/...              envelope, B-scan image, analysis results (re-computable)
```

Exports: A-scan CSV (`z_um, raw, envelope`), B-scan PNG/TIFF (lin/log), stack OME-TIFF via `tifffile` (Fiji/napari readable, physical sizes set), settings as JSON. Settings presets (save/load) as JSON.

Data rate check (shown before start): full frame 1280×1024×2 B ≈ 2.6 MB/frame; 165 fps → 430 MB/s. A-/B-scans are small (strip/ROI), volumes need ROI reduction or envelope-only storage.

---

## 8. User interface

Single main window, no restart for mode changes (TD now; SD/SS later as further tabs).

```text
┌────────────────────────────────────────────────────────────────────────────┐
│ Toolbar: Connect | Simulation ☐ | Preset load/save | Data folder | Help    │
├──────────────┬──────────────────────────────────────────────┬──────────────┤
│ Devices      │  [Live] [A-scan] [B-scan] [Volume] [Review]  │ Scan setup   │
│  ● Camera    │                                              │  mode        │
│  ● Stage     │   Live: camera image (zoom/pan, ROI, pixel   │  start / end │
│ Camera       │   picker, B-scan line), histogram, line      │  step, dir   │
│  exposure    │   profile, fringe-contrast trace             │  correlation │
│  gain, fps   │                                              │   A/B/C      │
│  ROI         │   A-scan: raw + envelope vs z, markers,      │  → v, fps,   │
│  max / sat % │   FWHM, spectrum                             │  frames, t,  │
│ Stage        │                                              │  size, ✓/⚠   │
│  pos, go     │   B-scan: x–z image, lin/log, markers        │  [Start]     │
│  jog ±step   │                                              │  [Abort]     │
│  velocity    │   Review: open HDF5, reprocess, compare      │  progress    │
│  home, stop  │                                              │              │
│  marks       │                                              │              │
├──────────────┴──────────────────────────────────────────────┴──────────────┤
│ Status: camera fps, missed/dropped frames, stage state, disk free | log    │
└────────────────────────────────────────────────────────────────────────────┘
```

UI rules:

- Every number shows its unit (µm, nm, ms, fps); stage position always live.
- Start button disabled with a reason until devices are connected, stage homed and the parameter check passes.
- During a scan, manual stage/camera controls are locked; Abort always works and leaves a readable file.
- After a scan: quality summary (missed frames, velocity ripple, position residuals, method used).
- Colour/LED status per device; reconnect without restart.
- Keyboard shortcuts for stage, exposure, scan and windows (Esc always stops the stage and aborts a running job); see `docs/SHORTCUTS.md`, configurable in `config.json`.
- The exposure of the camera panel and of the scan panel is one value: editing either field drives the camera (debounced), and a burst of edits is sent as the latest value only.
- The application starts maximized (`application.window_mode`, F11 toggles full screen).

### 8.1 Profiles

The lab course has a simpler interface than the full application: **profiles** (`profiles` in `config.json`) hide tabs and widgets and rename texts, with no second code path. `student` ("Praktikum") shows alignment (Justage), A-scan and B-scan only, fixes the correlation method, envelope and pre-run to their defaults, hides phase step, raw frames, trigger test, ROI and frame-rate controls, and leaves analysis out of the program: the students get the raw data (A-scan CSV, B-scan raw CSV, PNG/TIFF) and evaluate it themselves. Experiments: A-scan of a laser and an LED (compare the coherence), A-scan of an OCT sample, B-scans of several OCT samples with raw data export. `expert` is the full interface. Selected by `--profile` / `application.profile`; the toolbar switches at run time (devices are reconnected).

---

## 9. Software architecture

Follows `polarisation-ui/ARCHITECTURE.md` (three layers, controllers, Qt threads in one file, mocks next to drivers, Designer `.ui` files, `config.json`).

```text
oct_ui/
├── core/                   # pure Python: models, correlation, processing, analysis, scan planning
├── infrastructure/
│   ├── devices/            # camera (tsi_camera or Thorlabs SDK), stage (pylablib KinesisMotor)
│   ├── mocks/              # mock camera/stage sharing a simulated "world" (interferogram generator)
│   ├── acquisition.py      # scan engine: arms camera, moves stage, collects streams
│   ├── storage.py          # HDF5 writer/reader, exports
│   └── qt_threads.py       # camera loop, stage poll loop, writer, processing workers
├── pyqt/                   # .ui sources
└── ui/                     # main window, controllers, tabs (live, a-scan, b-scan, review)
```

Threads:

- **Camera thread:** polls `get_pending_frame_or_null`, stamps host time, forwards frames to writer and (decimated, ~25 Hz) to the display.
- **Stage thread:** owns the `KinesisMotor`; command queue + position polling (fast during scans, slow when idle).
- **Writer thread:** HDF5 appends, never blocks the camera thread (bounded queue, overrun is counted and reported, not silent).
- **Processing:** after the scan (A/B are small); streaming for volumes later.

The mock world simulates a sample (layer stack with refractive indices, reflectivities), LED spectrum, stage velocity ripple, encoder quantisation, frame drops and the trigger link — so correlation methods and processing can be tested end-to-end without hardware.

Dependencies: Python ≥ 3.11, PySide6, pyqtgraph, numpy, scipy, h5py, tifffile, pylablib, `tsi_camera` (optional path dependency) or `thorlabs_tsi_sdk` (Windows, optional). Tests: pytest, pytest-qt.

Platform notes (pure Python, Windows + macOS):

|                                      | macOS                                                                                                                                                            | Windows                                                                                                                                                                                        |
| ------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Camera (`tsi_camera` → pyusb/libusb) | `brew install libusb`; verified                                                                                                                                  | camera must be bound to **WinUSB** (Zadig) + `libusb-1.0.dll`; binding removes the camera from ThorCam/EDU-OCT on that PC. Alternative: the **Thorlabs SDK backend** (below), no driver change |
| Camera (`thorlabs_tsi_sdk`)          | not available (the SDK ships Windows and Linux libraries only)                                                                                                   | ThorCam / Scientific Camera Support installed, `pip install` of the SDK's Python package; the camera stays on the Thorlabs driver and can still be used by ThorCam (not at the same time)      |
| Stage (pylablib → FTDI)              | `pyftdi` (pure Python, libusb) plugged into pylablib's pyserial backend via an `ftdi://` URL; verified with the lab KDC101 (fw 2.2.6), ~12 ms per position query | pyft232 + FTDI D2XX driver (installed with Kinesis/EDU-OCT); `stage.backend` in config.json selects `auto`/`pyftdi`/`ft232`                                                                    |

The device layer hides these differences; the rest of the app is identical. Packaging: `uv`/venv per platform; a frozen app (PyInstaller) only if needed later.

---

## 10. Implementation phases

- [x] ~~_P1 Project skeleton, config, logging, mock world, device adapters, live view, camera + stage panels_~~ [26.10.2026]
- [x] ~~_P2 Scan engine with method A (timestamp) + C (nominal), A-scan mode, HDF5 writer, A-scan processing & analysis view_~~ [26.10.2026]
- [x] ~~_P3 B-scan mode (strip ROI), B-scan view, exports_~~ [26.10.2026]
- [ ] P4 Method B (hardware trigger) incl. trigger test; verify on hardware once the cable exists
- [ ] P5 Calibrations (sync offset, 633 nm length scale), fringe finder, review tab
- [ ] P6 Volume scan, streaming envelope, slice viewer/MIP, OME-TIFF export
- [ ] P7 (optional) SD-OCT / SS-OCT modes
