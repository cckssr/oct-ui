# Algorithms and measurement decisions

A technical guide to how OCT-UI turns the physics of [PHYSICS.md](PHYSICS.md) into a
measurement: what the scan planner derives, what the scan engine does on the devices, how every
camera frame gets a position, how the envelope is computed, and why each choice was made. File and
function names refer to the package `oct_ui`; "[M …]" are references to the Thorlabs manual as
defined in PHYSICS.md. The design intent is in [CONCEPT.md](CONCEPT.md), the code structure in
[ARCHITECTURE.md](ARCHITECTURE.md).

**Guiding principles**

1. **Measure, do not assume.** The position of every frame is derived from recorded timing data
   (or trigger pulses); the nominal `start + i·v/fps` is only a comparison method.
2. **Record raw, derive later.** Everything needed to recompute positions and envelopes (frame
   counters, camera and host timestamps, stage polls) is stored; processing is a pure function of
   it (`core/pipeline.py`).
3. **Never fail silently.** Missed frames, missed triggers, writer overruns and implausible
   fits end up in the quality summary and in the file.
4. **An abort leaves a readable file** and restores live mode, stage velocity and trigger.

## 1. Pipeline overview

```text
ScanSettings ──plan_scan──► ScanPlan  (ROI, velocity, fps, checks)          core/scan_planning.py
                               │
                          ScanEngine.run                                     infrastructure/acquisition.py
   position ► arm camera (+trigger) ► scan velocity ► stream + sample stage ► collect ► cleanup
                               │
              raw timing data in HDF5 (frames, stage polls)                  infrastructure/storage.py
                               │
              pipeline.evaluate  ─ correlate ► length scale ► process ►      core/pipeline.py
                               │            (z per frame)   (DC, envelope)
                               ▼
                 Measurement (z, signal, envelope, quality)  ──► analysis    core/analysis.py
```

The same `pipeline.evaluate` runs after a scan and in the Review tab on a loaded file, with the
correlation method, the processing settings, the sync offset and the length scale as inputs.

## 2. Scan planning (`core/scan_planning.py`)

`plan_scan(settings, camera_limits)` derives everything from the user's start/end, step, exposure
and method, and attaches **errors** (block the scan) and **warnings** (shown, do not block) as
message keys that the UI translates (`config.json` → `messages`).

**ROI.** The camera ROI is chosen to maximise the frame rate:

- A-scan: a square of `a_scan_roi_size` (16 px) around the picked pixel, snapped outward to the
  camera's legal ROI (width multiple of 16 → 32×16 for a 16×16 request). The averaged signal box is
  `a_scan_region_px` (5 px).
- B-scan: a strip `strip_width` (8 px) wide through the whole sensor, horizontal or vertical,
  averaged across its short axis later.
- **Signal source (`ScanSource`).** Besides the default pixel / strip, the signal can come from
  the **marked ROI** or from the **whole image**. The camera ROI is then the legal (snapped)
  rectangle around the region, so the frame rate follows its height; an ROI of 64 rows runs faster
  than the full frame (165 fps), the whole image runs at 165 fps and therefore with a low velocity
  for a given step. The collector crops each frame back to the exact region before reducing it
  (A-scan: mean over the region; B-scan: mean across the short axis of the region, one value per
  column along the chosen orientation), so the snapped margin never enters the signal. The
  effective region is stored in the plan (`ScanPlan.region`) and gives the lateral origin of the
  B-scan columns (`Measurement.lateral_start_px`). Without a marked ROI the planner reports
  `err_missing_roi`.

**Frame rate.** The camera model is `min(fps_cap, 1 / (row_time · (rows + overhead)))` with
`row_time = 5.82 µs`, `overhead = 16 rows`, `fps_cap = 2000`: ≈ 165 fps for the full 1024-row
frame (matching the CS135MU), 2000 fps for ≤ 16-row ROIs. The frame period is the larger of that
limit and `exposure + readout` (50 µs dead time; ×1.1 margin in the trigger mode so that no
pulse arrives during a running exposure).

**Velocity.** A scan is a constant-velocity sweep, so

```text
step_nm  (requested; HW trigger: rounded to whole encoder counts, 29.151 nm each)
fps      = 1 / frame period
v_um_s   = step_nm · 1e-3 · fps
```

The user chooses the _sampling density_; the speed follows. Decision: the alternative (choose v,
derive the step) would make the Nyquist and contrast checks less direct and would let the camera
frame rate silently vary the step.

**Checks.**

| Key                            | Condition                                         | Why                                                               |
| ------------------------------ | ------------------------------------------------- | ----------------------------------------------------------------- |
| `err_empty_range`              | `end = start`                                     | empty range (a lower end means a backward sweep)                  |
| `err_out_of_travel`            | `start − prerun < 0` or `end + prerun > travel`   | pre-/post-run must fit into the travel (25 mm MTS25, 50 mm MTS50) |
| `err_step_too_small`           | step < 1 encoder count                            | stage cannot resolve it                                           |
| `err_exposure_too_short`       | below the camera minimum (0.03 ms)                | not settable                                                      |
| `err_missing_pixel` / `_strip` | A-scan without pixel, B-scan without strip        | ROI cannot be derived                                             |
| `err_velocity_too_high`        | `v > 2000 µm/s`                                   | above the supported maximum (`MAX_VELOCITY_UM_S`)                 |
| `warn_undersampled`            | `step > 495 nm / 4`                               | Nyquist for the shortest wavelength (FGL495 edge)                 |
| `warn_contrast_loss`           | `sinc(2vT/λ0) < 0.8`                              | motion blur of the fringes, PHYSICS §5.3                          |
| `warn_velocity_too_low`        | `v < 2 µm/s`                                      | DC servo moves in visible steps; matches [M §4.1.1, p. 42]        |
| `warn_large_data`              | raw frames > 4 GB                                 | disk/RAM                                                          |
| `warn_phase_step_not_quarter`  | HW trigger: phase step ∉ 90° ± 20°                | the five-step method would be biased                              |
| `warn_step_quantised`          | HW trigger: counts rounding changes step by > 5 % | the user gets another step than requested                         |

**Example plans** (default camera limits, LED 600 nm, produced by `plan_scan`):

| Case                               | ROI    | fps  | v (µm/s) | step (nm) | phase  | fringe f | contrast |
| ---------------------------------- | ------ | ---- | -------- | --------- | ------ | -------- | -------- |
| default A-scan, 0.5 ms             | 32×16  | 1818 | 159      | 87.45     | 104.9° | 530 Hz   | 0.89     |
| A-scan 75 nm (λ0/8), 0.5 ms        | 32×16  | 1818 | 136      | 75.00     | 90.0°  | 455 Hz   | 0.92     |
| A-scan 50 nm, 0.1 ms               | 32×16  | 2000 | 100      | 50.00     | 60.0°  | 333 Hz   | 1.00     |
| default B-scan 200 µm, 8 px strip  | 1280×8 | 1818 | 159      | 87.45     | 104.9° | 530 Hz   | 0.89     |
| laser calibration (633 nm), 0.1 ms | 32×16  | 2000 | 100      | 50.00     | 56.9°  | 316 Hz   | 1.00     |

A step of 300 nm (a typical "volume" step of the original software) is flagged as undersampled and
keeps only 10 % of the fringe contrast at 0.5 ms exposure, which is why steps are kept ≤ 100 nm here.

## 3. Executing a scan (`infrastructure/acquisition.py`)

`ScanEngine.run(plan, processing, data_dir, cancel, progress)` is Qt-free and blocking; the
`ScanWorker` thread calls it. It talks to the devices only through the thread-safe worker APIs
(`CameraWorker`, `StageWorker`).

```text
1. _query_state            camera open?  stage homed?  (else ScanError)
2. open HDF5 writer        all attributes first (settings, plan, devices, calibrations)
3. _position(start − prerun, positioning velocity)    fast move, wait until at rest
4. camera: stop stream, apply scan settings (ROI, exposure, fps / hw trigger), consumer = collector
5. HW trigger: stage.configure_trigger(TRIG1 pulse train)
6. stage.set_velocity(plan.velocity)     stage.start_sampling()    camera.set_streaming(True)
7. free-running: _warm_up                wait for a few frames before the stage moves
8. stage.move_to(end + prerun)           drain stage samples to the file while moving
9. wait for the stage; HW trigger: wait until the last frames have arrived
10. cleanup: stop camera/sampling, disarm trigger, restore velocity, camera settings, live mode
11. pipeline.evaluate  →  write /axis and /processed  →  Measurement
```

**Decisions and why:**

- **Pre-run and post-run (default 5 µm).** The first and last stretch is for the stage to reach
  constant velocity (the stage accelerates along a trapezoidal profile at the start) and to take up
  backlash. Frames outside `[start, end]` are kept for the processing windows (`context_um`) and
  then masked.
- **Fast positioning, slow scan.** Moves to the start run at `scan.positioning_velocity_um_s`
  (2000 µm/s); only the scan itself runs at the planned velocity, set _after_ the camera is ready.
- **Warm-up before the stage moves.** The first frames of a USB 3 stream arrive late and in bursts.
  The engine waits for at least 8 frames or 50 ms of frames (`_WARMUP_MIN_*`), so start-up hiccups
  do not coincide with the measurement.
- **Dedicated stage sampler.** `StageWorker.start_sampling` reads the position as fast as the link
  allows (≈ 12 ms per query on macOS ⇒ ~80 Hz) and stamps each read with host request and reply
  time (`perf_counter_ns`); while it runs the status poll drops to 10 Hz. A polled position is
  assigned to the midpoint of request and reply, which removes the symmetric part of the
  transaction latency (PHYSICS §8.1).
- **Reduction on the camera thread.** `_Collector` reduces each frame to its signal (A-scan: pixel
  value and the mean of a `region × region` box; B-scan: strip averaged across the short axis) and
  hands only the small row to the writer. Raw frames are stored only with `save_raw` (default off):
  a full-rate 16×32 A-scan is tiny, a full frame at 165 fps would be 430 MB/s.
- **Writer never blocks the camera.** `AsyncFrameWriter` has a bounded queue (`writer_queue_size`);
  an overrun is counted and reported, and the arrays kept in memory are written at the end if any
  row was lost (`awriter.rows_written != collector.count`).
- **Cancellation.** `cancel` is an `Event` polled by the wait loops; `_Abort` is caught, the stage
  is stopped (`cancel_motion=True`) and an aborted measurement is returned. `Esc` additionally
  stops the stage at once (§8).
- **Cleanup always runs** (try/finally): consumer removed, stream stopped, trigger disarmed
  (`TRIG1 mode "off"`), velocity and camera settings restored, live streaming resumed; every step
  is individually guarded so one failure cannot skip the others.
- **Timeouts.** The stage wait uses `1.5 × planned duration + timeout_margin_s` (15 s) and raises
  `scan_stage_timeout`, so a stalled stage cannot hang the thread.

**Trigger test (`ScanEngine.trigger_test`).** Verifies the TRIG1 → camera cable: arms N pulses of M
counts, moves over the pulse train, counts the received frames, and reports `expected vs received`.
It uses a tiny ROI, the minimum frame period × 1.1 and a lead-in so that the first pulse is not
swallowed by the acceleration.

## 4. Correlation: giving each frame a position (`core/correlation.py`)

### 4.1 Method A – timestamps (`assign_timestamp`)

**Inputs per frame:** `frame_count` (camera counter), `cam_timestamp_ns` (camera clock), and
`host_time_ns` (arrival on the host clock). **Per stage poll:** request/reply time and position.

1. **Clock mapping** `fit_clock_mapping`: `host = a · cam + b`. Because USB delivery latency is
   one-sided (frames arrive late, never early), an ordinary least-squares fit would be biased by
   the latency distribution. The fit starts with `polyfit`, splits the data into up to 30 blocks
   (`min(30, N // 8)`), takes the point with the smallest residual in each block, and refits on those
   minima – three iterations. This yields drift (`a − 1` in ppm) and the _minimum_ latency in the
   offset, which is absorbed by the sync offset. A drift beyond ±1000 ppm is physically
   implausible for a crystal clock; it means a start-up transient (host lagging at first and then
   catching up) was mistaken for drift, so `a` is clamped to 1 and only the offset is refitted
   (`MAX_CLOCK_DRIFT_PPM`). Decision: this makes short scans, where the transient is a large part of
   the data, robust.
2. **Frame time** = mapped camera timestamp + `T/2` (exposure centre) + `sync_offset_ns`. Without
   usable camera timestamps the host time is used (note `host_time_fallback`).
3. **Trajectory** `fit_trajectory`: a cubic smoothing spline through the polled
   `(t, z)` pairs (`scipy.interpolate.make_smoothing_spline`). **The smoothing parameter is chosen
   by the discrepancy principle** (`_discrepancy_spline`): a bisection on `log10 λ` so that the
   residual RMS equals the noise level estimated from second differences of the data
   (`_noise_sigma_um`, median absolute deviation / 0.6745). Generalised cross-validation, the
   default of the spline routine, over-smooths staircase data (the encoder quantises to 29 nm) and
   would erase the real velocity ripple; the discrepancy principle keeps it. Fewer than five samples
   fall back to piecewise-linear interpolation.
4. **Position** `z_i = z(t_i)`. Frames outside the sampled stage time span are marked invalid
   (`frames_outside_stage_span:N`) and not extrapolated.
5. **Quality:** missed frames `detect_missed_frames` – a gap of `k` periods in the frame times or a
   jump in the camera counter (the larger count wins, threshold 1.5 periods); residual RMS of the
   spline in nm; velocity ripple `std(v)/mean(v)` on the constant-velocity part (|v − median| < 30 %),
   computed from a 0.1 s-smoothed derivative and therefore an _upper bound_ (encoder noise remains
   in it).

`pipeline.evaluate` recomputes the ripple from the assigned positions inside the scan range
(`velocity_statistics`, 30 ms differences), because the trajectory model also contains the rest
periods and ramps.

**Why it works at all.** The achievable position accuracy is `δz = v · δt` (PHYSICS §8). The
timestamp method is limited by the camera's clock jitter after the mapping, the sync-offset
calibration, and the encoder quantisation; it is excellent at the 20 µm/s of a fully resolved
interferogram and good (tens of nm) at the default 160 µm/s only after the sync offset has been
calibrated (§7).

### 4.2 Method B – hardware trigger (`assign_hw_trigger`)

The KDC101 outputs a pulse every `step_counts` encoder counts; each pulse starts one exposure.

- `z_i = start ± k_i · step + shift` with the **pulse index** `k_i`, not the frame index.
- `k_i` is `arange(N) + cumsum(gaps)`, where `gaps` are missed frames detected from the camera
  timestamps (period = median inter-frame time) and/or counters. A missed trigger thus shifts _later_
  frames correctly instead of compressing the axis. Pulses missing at the end are counted
  (`trailing_pulses_missing`). Frames beyond `num_pulses` are invalid.
- `shift = ± v · T/2`, because the pulse marks the exposure _start_. `v` is the slope of a line fit of
  pulse index vs camera time times the step, falling back to the planned velocity (`extras["exposure_shift_nm"]`).
- **Cross-check:** if stage polls are available, the timestamp-method positions are computed too
  and the standard deviation of the difference is stored as `stage_check_rms_nm`, which catches a
  wrongly wired or mis-armed trigger.
- The planner enforces `pulse interval ≥ 1.1 × (exposure + readout)` so that no pulse falls into a
  running exposure, and rounds the step to whole counts. The pulse positions are then
  independent of USB timing jitter – the main advantage – at the price of a coarser step set
  (29.15 nm multiples) and a camera that waits for each pulse.

### 4.3 Method C – nominal (`assign_nominal`, `pipeline.correlate`)

`z_i = start ± i · v/fps`. The original software starts the camera when the stage reaches `start`; to
reproduce that, `correlate` finds the first time the _polled_ position crosses the start in the scan
direction (`_crossing_time_ns`, linear interpolation, requiring that the stage was first on the near
side) and counts frames from there. Without stage data it assumes the camera started with the
pre-run. The result has no ripple or dropped-frame information (`notes=("nominal",)`).

### 4.4 Choosing a method

| Situation                                       | Use                        | Reason                                                 |
| ----------------------------------------------- | -------------------------- | ------------------------------------------------------ |
| Everyday A-/B-scans, slow to moderate speed     | A (default)                | needs no cabling; accuracy good after sync calibration |
| Highest position accuracy, 29 nm multiples fine | B                          | position from the encoder; independent of USB latency  |
| Comparison with the original EDU-OCT software   | C                          | same assumption                                        |
| Any saved measurement                           | re-evaluate with A, B or C | raw timing data are always stored                      |

`pipeline.available_methods` offers exactly the methods the recorded data allow.

## 5. Processing (`core/processing.py`, `core/pipeline.py`)

`pipeline.evaluate` → `process_signal`:

1. **Frame selection.** `valid` = placed _and_ inside `[start, end]` (± half a step);
   `process_mask` = placed _and_ inside `[start − context, end + context]` (`context_um`, 1.5 µm), so
   that the filters have data beyond the edges and the displayed range is not distorted.
2. **Length scale.** The masks use the commanded (unscaled) stage coordinates; afterwards
   `z' = start + s·(z − start)` is applied (`apply_length_scale`). The reference point is the scan start so that marks and ranges in stage
   coordinates stay valid.
3. **Sort by z** (the sweep may be backward).
4. **DC removal** (`remove_background`): subtract a moving average (or Savitzky–Golay) whose window is
   `background_window_um` (3 µm ≈ 10 fringe periods) converted to samples with the median step. The window must
   cover several fringe periods but be shorter than the sample structure; 3 µm is wider than the
   LED coherence length (1.3 µm) so the burst itself is not subtracted. Decision: no per-measurement
   dark frame is required; the offset (camera dark level, DC term of Eq. 17) is removed in the signal.
5. **Envelope** (`EnvelopeMethod`):
   - `lsq` (default): `envelope_lsq` over `lsq_window_um` (0.6 µm ≥ 2 fringe periods ⇒ at least 5
     frames, `_MIN_LSQ_WINDOW_FRAMES`). Per-window normal equations from cumulative sums of the
     3×3 Gram matrix, solved for all pixels at once in chunks of 256 columns; a tiny ridge term
     (`1e-8 · window`) keeps the Gram matrix invertible. Windows are _shifted_, not shrunk, at the
     ends. Valid for non-uniform `z`, so velocity ripple and the 87.45 nm trigger step do not bias it.
   - `hilbert`: resample to a uniform grid (`resample_uniform`, linear interpolation), FFT band-pass
     around `2/λ0` (Hann taper, ±50 %), `|analytic|`, interpolate back to the frame positions.
   - `five_step`: manual formula on consecutive frames; first/last two frames are NaN. Intended
     for comparison and teaching; sensitive to the step (PHYSICS §6.2).
6. **Reduction to A-/B-scan.** A-scan: `region_mean` (default) or the single `pixel`. B-scan: the
   strip averaged along its short axis, one line per frame; the envelope is computed per column.
7. **B-scan image** (`bscan_image`): envelope resampled to a uniform z grid with the median step;
   optionally in dB (`20·log10(max(x, 1e-6))`) and mapped to 8 bit for display/export
   (`to_display_8bit`).

All parameters are stored with the result (`processing`, `method_used`, `sync_offset_ns`,
`length_scale`, `correlation_extras`).

## 6. Analysis (`core/analysis.py`)

- **Peaks.** `find_peaks_envelope` (SciPy `find_peaks`, minimum height 10 % of the maximum,
  minimum separation) → `detect_peaks`: the strongest `max_peaks` (8), each refined by a
  **Gaussian + offset fit** in a window of 4× the half-maximum width. The Gaussian's FWHM is the
  coherence length and its centre the position of the interface. If the fit fails or is
  implausible (centre farther than the window from the maximum) the fallback is a three-point
  parabolic interpolation and the interpolated half-maximum width. Decision: the Gaussian model
  matches Eq. (17) and averages the noise; the parabola keeps the tool usable on poor data.
- **FWHM** from linear interpolation of the half-maximum crossings; `NaN` if cut off by the range.
- **Group index / thickness**: PHYSICS §7.1. Marker tools take two peak positions and
  convert them.
- **Spectrum from the interferogram** (`spectrum_from_interferogram`): optionally crops a single
  burst (centre ± window), subtracts the mean, applies a Hann window, zero-pads (×4) and takes the
  FFT magnitude; `λ = 2/f`, Jacobian `f²/2`. Centroid wavelength and spectral FWHM follow;
  `theoretical_coherence_length_um` compares with the Gaussian formula (valid only for Gaussian
  spectra; see PHYSICS §4).
- **Wavelength from fringe count**: `λ = 2x/N`.

## 7. Calibrations (`core/calibration.py`, `infrastructure/calibration.py`)

Both calibrations run ordinary A-scans with the _timestamp method and no stored calibration
applied_ (`_raw_engine` zeroes the sync offset and length scale), so the raw behaviour is what is
measured. The result is only _proposed_; the user applies it and it is stored with its date in the
user-level `calibration.json`, loaded over the `config.json` defaults. Every measurement records
the values it was taken with.

**Sync offset** (`run_sync_calibration`). Same range, same sample, forward then backward. The
strongest envelope peak of each trace is located (Gaussian fit centre, requires peak ≥ 3× median;
else `calibration_no_peak`) and `offset = (z_bwd − z_fwd) / (2v)`. The sign convention is that the
returned number is added to the frame times. Decision: using the direction reversal makes the
offset independent of the true sample position and of the stage's absolute scale.

**Length scale** (`run_length_calibration`). Scan with the 633 nm laser. `fit_fringe_frequency`
evaluates the Hann-windowed periodogram on the measured positions (no resampling – the positions
are non-uniform) on a grid of 801 frequencies within ±25 % of `2/λ`, then a bounded scalar
optimiser refines the maximum. `scale = (λ/2) / period`. Sliding windows (≥ 10 µm, ≥ 4 fringes,
50 % overlap, ±5 % band) give the local period; the standard deviation over its mean is reported as
the **uniformity** of the travel. Because the laser coherence length is ≈ 1 mm, the fringes persist
over the entire range, in contrast to the LED.

## 8. Stage and device handling decisions

- **Home before moving.** `StageController.moves_allowed` requires `homed and not homing`; the
  scan engine refuses to start otherwise (`scan_not_homed`). Absolute positions are meaningless
  without a reference.
- **Go-to moves are fast, scan and continuous moves use the set velocity** (`StageController`):
  jog steps, the target field and marks run at `stage.positioning_velocity_um_s` (2600 µm/s)
  when that exceeds the velocity field, set right before the move in one queued command. The
  velocity field stays the scan/continuous-move velocity; it is put back on the device when the fast
  move is over and the status shows the user's value meanwhile. The servo reaches the target
  position independently of its travel speed.
- **Priority stop.** `StageWorker.stop` runs in the caller's thread, bypasses the command queue,
  bumps an _epoch_ counter and holds a motion lock; motion commands queued before the stop see a
  different epoch and are dropped. The KDC's immediate stop (`immediate=True`, no deceleration ramp)
  is used, and the adapter lock is never held across a blocking wait, so a stop never queues
  behind a long status poll.
- **Continuous moves** use `jog(direction)`: an explicit absolute move to the end of travel
  (± 1 µm margin), independent of pylablib's jog sign convention, ended by a stop.
- **Resilience to unsolicited controller messages.** The KDC101 also sends messages nobody asked
  for (move completed, status updates – typically after the stage was moved with the controller's
  own buttons). pylablib raises on an unexpected reply and leaves the real reply in the buffer, so
  each following query would read the previous one's reply. `Kdc101Stage._call` therefore drains the
  input buffer (`flush_comm`) and repeats the call, up to 3 attempts; the worker ends only after
  three failed status polls in a row. Both measures cost nothing on the normal path.
- **USB transport** (`infrastructure/devices/kinesis_link.py`): `pyftdi` over libusb on macOS and
  Linux (the K-Cube's FTDI product id is not bound to a serial port there), `pyft232` with the FTDI
  D2XX driver on Windows; selected by `stage.backend` (`auto`).
- **Camera.** The pure-Python `tsi_camera` driver or the official Thorlabs SDK is polled (`arm()`, `get_pending_frame_or_null()`);
  every frame carries counter, device timestamp and host receive time. Settings are applied in a
  stopped state and read back (the camera snaps the ROI), and the actual values are what is stored.

## 9. Live view and fringe finding

**Fringe contrast tracker** (`ui/controllers/fringe_tracker.py`). The temporal standard deviation of
the mean of a small region (±2 px) around the picked pixel over the last 32 frames, fed on the
camera thread for every frame (only the region is sliced; the frame is never copied). It is
independent of the fringe phase and works when the display rate undersamples the fringes. The GUI
reads coalesced values from timers (readout 25 Hz, plots 8 Hz), so no per-frame signals pile up.

**Display back-pressure.** `CameraWorker.enable_frame_ack` allows one display frame in flight:
until the GUI acknowledges a frame no further one is emitted (stale frames are dropped, a timeout
gives up on a dead receiver). The scan consumer, in contrast, sees _every_ frame.

**Automatic fringe search** (`core/fringe_search.py`, `ScanEngine.fringe_search`).

1. `plan_fringe_search`: small ROI at maximum fps (default cap 1000), coarse velocity
   `step_um · fps` (0.5 µm per frame, so a burst of ~1.5 µm gets several frames) limited to
   2000 µm/s, exposure shortened so that `sinc` contrast ≥ 0.55 and ≤ 90 % of the frame period.
2. Coarse sweep over `position ± range` (default ±500 µm). Frames are positioned with the
   timestamp method; the camera rate is measured first and the velocity scaled to keep the
   planned displacement per frame (never below 10 % of the plan).
3. `modulation_profile`: running-median high-pass (≈ 5 windows) and local RMS over a 2 µm window –
   independent of the (aliased) fringe phase, so the coarse sweep may undersample the fringes.
4. `locate_fringe`: the centroid (weights = modulation²) of the contiguous region above half the
   maximum; `found` needs `peak / median ≥ 3`.
5. Fine sweep ±20 µm around the coarse maximum at 0.05 µm per frame (`fine_step_um`), window 0.6 µm,
   same locator. The stage finishes at the result (or back at the start if nothing was found).

**Auto exposure** (`auto_exposure_step`): the sensor is linear, so `new = old · target/measured`
(target 70 % of full scale, tolerance 5 %); a saturated reading carries no information and halves
the exposure instead.

## 10. Data and reproducibility (`infrastructure/storage.py`)

One HDF5 file per measurement, **appended while the scan runs** and flushed periodically, so an
aborted or crashed scan is readable:

```text
/ (attrs)               schema_version, app_version, settings, plan, camera_info/settings,
                        calibrations, devices, quality, processing, aborted, error, ...
/camera/frame_count, timestamp_ns, host_time_ns
/camera/frames          only with "save raw"
/signal/<name>          per-frame reduced signal (A-scan: pixel, region_mean; B-scan: lines)
/stage/poll_request_ns, poll_reply_ns, poll_time_ns, poll_position_um
/axis/z_um, valid, placed
/processed/signal, envelope
```

Decisions: dictionaries are JSON text attributes (readable by any HDF5 tool); `-1` and `NaN`
mark unknown counters and timestamps; `schema_version` allows later migrations; presets are plain
JSON; exports are CSV (`z_um, signal, envelope`), PNG/TIFF/OME-TIFF with physical sizes
(`infrastructure/export.py`). Re-running `pipeline.evaluate` on a loaded measurement with a
different correlation method, envelope, sync offset or length scale reproduces and extends the
original result.

## 11. Simulation and testing

The mock devices share one **simulated world** (`core/simulation.py`, `infrastructure/mocks/bench.py`):
a layer stack with reflectivities, a Gaussian-envelope fringe model (PHYSICS §3.3) with exposure
contrast loss, illumination profile, shot and read noise, a stage whose trapezoidal trajectory is
evaluated analytically at any `perf_counter` instant (so any thread may read it) with velocity
ripple and encoder quantisation, frame drops and the trigger link that emits a pulse whenever the
simulated position crosses the next step. The same code paths run with and without hardware; the
tests exercise correlation against known ground truth, the engine end-to-end against the mocks,
and the UI with `pytest-qt`. Hardware is never required (`.venv/bin/pytest`).

## 12. Known limits and open points

- **Volume scan (C-scan) and SD/SS-OCT** are not implemented (`ScanMode.VOLUME` is rejected by the
  engine); see [CONCEPT.md §10](CONCEPT.md).
- **Hardware trigger:** minimum reliable pulse spacing of the KDC101 at 1–3 counts and the
  timing jitter against servo dithering need verification on the lab hardware (CONCEPT.md §4.2); the
  trigger test is the tool for it.
- **Dispersion** between the interferometer arms is not corrected; the FWHM of a measured burst is
  therefore larger than the theoretical coherence length (PHYSICS §7.3).
- **Ripple metric** from the spline derivative is an upper bound; the post-scan statistics over
  30 ms differences are the more reliable figure.
- **Windows camera driver:** the Thorlabs SDK backend needs no driver change; `tsi_camera` needs the WinUSB binding. The camera timestamps of the two backends may differ by a constant, so repeat the sync-offset calibration after changing `camera.backend`.
