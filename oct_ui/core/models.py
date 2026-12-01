"""Shared domain models.

This module is the contract between core/, infrastructure/ and ui/. Keep it free of
Qt, hardware and file-format imports.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

import numpy as np

# MTS25-Z8 on KDC101: 512 counts/rev encoder x 67.49:1 gearbox, 1 mm/rev lead screw
# (value used by Thorlabs APT and pylablib).
STAGE_COUNTS_PER_MM = 34_304
STAGE_NM_PER_COUNT = 1e6 / STAGE_COUNTS_PER_MM  # ~29.15 nm

CAMERA_MAX_GRAY = 1023  # CS135MU delivers 10-bit data in uint16 containers


class ScanMode(StrEnum):
    A_SCAN = "a_scan"
    B_SCAN = "b_scan"
    VOLUME = "volume"


class CorrelationMethod(StrEnum):
    """How each camera frame gets its stage position (CONCEPT.md section 4)."""

    TIMESTAMP = "timestamp"  # free-running camera, timestamps + polled stage trajectory
    HW_TRIGGER = "hw_trigger"  # KDC101 position pulses trigger the camera
    NOMINAL = "nominal"  # start + i * v / fps (original EDU-OCT behaviour)


class ScanDirection(StrEnum):
    FORWARD = "forward"  # increasing stage position
    BACKWARD = "backward"


class ScanSource(StrEnum):
    """Where the A-/B-scan signal comes from on the sensor."""

    DEFAULT = "default"  # A-scan: picked pixel (box mean); B-scan: the strip line
    ROI = "roi"  # the user-marked ROI rectangle: A-scan mean, B-scan strip along the ROI
    FULL = "full"  # the whole sensor, same reductions as ROI


class StripOrientation(StrEnum):
    HORIZONTAL = "horizontal"  # strip along x, B-scan is x-z
    VERTICAL = "vertical"  # strip along y, B-scan is y-z


@dataclass(frozen=True)
class Roi:
    """Sensor region, inclusive pixel bounds (same convention as tsi_camera)."""

    x0: int
    y0: int
    x1: int
    y1: int

    @property
    def width(self) -> int:
        return self.x1 - self.x0 + 1

    @property
    def height(self) -> int:
        return self.y1 - self.y0 + 1

    @property
    def shape(self) -> tuple[int, int]:
        """Image shape (rows, cols)."""
        return (self.height, self.width)

    def contains(self, x: int, y: int) -> bool:
        return self.x0 <= x <= self.x1 and self.y0 <= y <= self.y1


@dataclass(frozen=True)
class CameraInfo:
    model: str
    serial: str
    sensor_width: int
    sensor_height: int
    bit_depth: int
    supports_hw_trigger: bool


@dataclass(frozen=True)
class CameraLimits:
    """Static camera constraints used by scan planning (defaults: Kiralux CS135MU).

    The frame-rate model is ``min(fps_cap, 1 / (row_time * (roi_height + overhead_rows)))``,
    i.e. ~165 fps for the full 1024-row frame and ``fps_cap`` for small ROIs.
    """

    sensor_width: int = 1280
    sensor_height: int = 1024
    roi_width_multiple: int = 16
    roi_height_multiple: int = 2  # CS135MU: ROI width in steps of 16, height in steps of 2
    fps_cap: float = 2000.0
    row_time_us: float = 5.82
    overhead_rows: int = 16
    min_exposure_ms: float = 0.03
    readout_overhead_us: float = 50.0  # dead time between exposure end and next trigger

    def max_fps(self, roi_height: int) -> float:
        """Maximum sustained frame rate for an ROI of ``roi_height`` rows."""
        frame_time_s = self.row_time_us * 1e-6 * (roi_height + self.overhead_rows)
        return min(self.fps_cap, 1.0 / frame_time_s)

    @classmethod
    def from_info(cls, info: CameraInfo) -> CameraLimits:
        if info.model.upper().startswith("CS165"):
            # Zelux-family sensor: the camera under-sends (or hangs) at narrow sub-ROIs, so
            # only full-width strips are used. Measured on a CS165CU1: height in steps of 4,
            # ~35 fps for the full frame and ~670 fps for 16 rows.
            return cls(
                sensor_width=info.sensor_width,
                sensor_height=info.sensor_height,
                roi_width_multiple=info.sensor_width,
                roi_height_multiple=4,
                row_time_us=25.6,
                overhead_rows=40,
                fps_cap=673.0,  # the camera clamps small ROIs to this rate
            )
        return cls(sensor_width=info.sensor_width, sensor_height=info.sensor_height)


@dataclass(frozen=True)
class CameraSettings:
    exposure_ms: float
    gain_db: float = 0.0
    roi: Roi | None = None  # None = full sensor
    frame_rate_fps: float | None = None  # None = frame-rate control off (max speed)
    hw_trigger: bool = False  # True = one frame per external trigger pulse
    trigger_polarity_high: bool = True


@dataclass(frozen=True, eq=False)
class CameraFrame:
    """One camera frame plus all timing information needed for correlation."""

    image: np.ndarray  # (rows, cols) uint16
    frame_count: int | None  # camera-side counter, gaps = missed frames
    cam_timestamp_ns: float | None  # camera clock
    host_time_ns: int  # time.perf_counter_ns() when the frame was received
    roi: Roi
    exposure_ms: float


@dataclass(frozen=True)
class StageSample:
    """One polled stage position. Timestamp is the midpoint of request and reply."""

    t_request_ns: int
    t_reply_ns: int
    position_um: float

    @property
    def t_ns(self) -> float:
        return 0.5 * (self.t_request_ns + self.t_reply_ns)


@dataclass(frozen=True)
class StageStatus:
    position_um: float
    is_moving: bool
    is_homed: bool
    is_homing: bool
    velocity_um_s: float
    min_um: float = 0.0
    max_um: float = 25_000.0


@dataclass(frozen=True)
class TriggerSettings:
    """KDC101 position-step trigger output (CONCEPT.md 4.2)."""

    start_um: float
    step_counts: int
    num_pulses: int
    pulse_width_us: float = 150.0  # the camera needs at least 100 us (CS165 manual 3.7.1)
    forward: bool = True

    @property
    def step_nm(self) -> float:
        return self.step_counts * STAGE_NM_PER_COUNT


@dataclass(frozen=True)
class ScanSettings:
    """User input for one TD scan."""

    mode: ScanMode
    method: CorrelationMethod
    start_um: float
    end_um: float
    step_nm: float  # requested sampling step in stage displacement
    exposure_ms: float
    center_wavelength_nm: float = 600.0
    direction: ScanDirection = ScanDirection.FORWARD
    prerun_um: float = 5.0  # extra travel before start/after end (backlash, acceleration)
    pixel: tuple[int, int] | None = None  # A-scan: picked sensor pixel (x, y)
    a_scan_roi_size: int = 16  # A-scan: edge length of the camera ROI around the pixel
    strip_orientation: StripOrientation = StripOrientation.HORIZONTAL
    strip_center: int | None = None  # B-scan: row (horizontal) or column (vertical)
    strip_width: int = 8  # B-scan: pixels averaged across the strip
    camera_roi: Roi | None = None  # volume: user ROI
    save_raw: bool = False
    a_scan_region_px: int = 5  # A-scan: edge length of the box averaged around the picked pixel
    source: ScanSource = ScanSource.DEFAULT
    region: Roi | None = None  # the marked ROI (sensor coordinates), used with source ROI

    # ``start_um`` / ``end_um`` are the lower / upper bound of the scanned range; ``direction``
    # says which end the sweep begins at. The panel works with the sweep (begin -> finish).
    @property
    def sweep_start_um(self) -> float:
        """Position where the sweep begins (the upper bound for a backward scan)."""
        return self.start_um if self.direction is ScanDirection.FORWARD else self.end_um

    @property
    def sweep_end_um(self) -> float:
        """Position where the sweep finishes (the lower bound for a backward scan)."""
        return self.end_um if self.direction is ScanDirection.FORWARD else self.start_um

    @staticmethod
    def bounds_for_sweep(
        sweep_start_um: float, sweep_end_um: float
    ) -> tuple[float, float, ScanDirection]:
        """``(start_um, end_um, direction)`` of a sweep from ``sweep_start_um`` to
        ``sweep_end_um``: it runs backward if the end lies below the start."""
        if sweep_end_um < sweep_start_um:
            return sweep_end_um, sweep_start_um, ScanDirection.BACKWARD
        return sweep_start_um, sweep_end_um, ScanDirection.FORWARD


@dataclass(frozen=True)
class ScanPlan:
    """Derived acquisition parameters and checks for a ScanSettings."""

    settings: ScanSettings
    camera_roi: Roi
    velocity_um_s: float
    frame_rate_fps: float
    effective_step_nm: float  # after quantisation (HW trigger: integer counts)
    trigger: TriggerSettings | None
    n_frames: int
    duration_s: float
    raw_bytes: int
    phase_step_deg: float  # interferometric phase advance per frame at center wavelength
    fringe_frequency_hz: float
    contrast_factor: float  # fringe-contrast loss from exposure integration (sinc), 1 = none
    warnings: tuple[str, ...] = ()  # message keys (config.json "messages")
    errors: tuple[str, ...] = ()  # message keys that block the scan
    region: Roi | None = None  # effective signal region (source ROI / full), sensor coordinates

    @property
    def ok(self) -> bool:
        return not self.errors


@dataclass(frozen=True)
class FrameQuality:
    """Per-scan correlation diagnostics."""

    n_frames: int
    n_missed: int  # camera frame_count gaps or missing triggers
    velocity_mean_um_s: float
    velocity_ripple_rel: float  # std / mean of the velocity along the scan
    position_residual_rms_nm: float  # stage samples vs trajectory model
    clock_drift_ppm: float = 0.0
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class PositionAssignment:
    z_um: np.ndarray  # (N,) stage position of each frame
    valid: np.ndarray  # (N,) bool, False for frames that could not be placed
    quality: FrameQuality
    method: CorrelationMethod
    extras: dict[str, float] = field(default_factory=dict)


class EnvelopeMethod(StrEnum):
    """Envelope detection of CONCEPT section 6."""

    LSQ = "lsq"  # position-aware sliding-window least squares (default)
    HILBERT = "hilbert"  # analytic signal on the resampled uniform grid
    FIVE_STEP = "five_step"  # EDU-OCT compatible 5-frame formula


@dataclass(frozen=True)
class ProcessingSettings:
    """Parameters of the post-scan processing (stored with every result)."""

    envelope_method: EnvelopeMethod = EnvelopeMethod.LSQ
    background_window_um: float = 3.0  # moving-average window of the DC removal
    lsq_window_um: float = 0.6  # window of the least-squares envelope
    a_scan_source: str = "region_mean"  # "region_mean" or "pixel"
    context_um: float = 1.5  # frames this far outside [start, end] still enter the processing


@dataclass(frozen=True)
class Calibration:
    """Stage/camera calibration values (CONCEPT 4.4), stored with every measurement.

    * ``sync_offset_ns``: added to the frame times of the timestamp method.
    * ``length_scale``: true stage displacement per reported displacement (1 = nominal);
      correlation maps positions to ``start + scale * (z - start)``.
    """

    sync_offset_ns: float = 0.0
    length_scale: float = 1.0
    sync_date: str = ""
    length_date: str = ""

    @property
    def date(self) -> str:
        """Date of the most recent calibration step (ISO strings sort chronologically)."""
        return max(self.sync_date, self.length_date)

    def to_dict(self) -> dict[str, Any]:
        return {
            "sync_offset_ns": self.sync_offset_ns,
            "length_scale": self.length_scale,
            "date": self.date,
            "sync_date": self.sync_date,
            "length_date": self.length_date,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Calibration:
        """Missing keys keep their defaults; a lone ``date`` (config.json) dates both values."""
        date = str(d.get("date") or "")
        return cls(
            sync_offset_ns=float(d.get("sync_offset_ns") or 0.0),
            length_scale=float(d.get("length_scale") or 1.0),
            sync_date=str(d.get("sync_date") or date),
            length_date=str(d.get("length_date") or date),
        )


@dataclass(frozen=True, eq=False)
class Measurement:
    """One acquired (or loaded) measurement: raw timing data, signals and derived results.

    Per-frame arrays have length ``N`` (all frames received, including pre-/post-run).
    ``z_um``, ``valid``, ``placed``, ``quality`` and ``processed`` are filled by the
    correlation/processing step and may be recomputed offline from the raw data.

    * ``placed``: the frame got a stage position.
    * ``valid``: placed and inside the scan interval ``[start, end]``.
    * ``processed["signal"]`` / ``["envelope"]``: background-removed signal and envelope,
      same shape as the primary signal, NaN where a frame was not processed.
    """

    settings: ScanSettings
    plan: ScanPlan
    frame_count: np.ndarray  # (N,) int64, -1 = unknown
    cam_timestamp_ns: np.ndarray  # (N,) float64, NaN = unknown
    host_time_ns: np.ndarray  # (N,) int64
    signals: dict[str, np.ndarray]  # A-scan: "pixel", "region_mean" (N,); B-scan: "lines" (N, X)
    stage_poll_request_ns: np.ndarray  # (M,) int64
    stage_poll_reply_ns: np.ndarray  # (M,) int64
    stage_poll_position_um: np.ndarray  # (M,) float64
    processing: ProcessingSettings = field(default_factory=ProcessingSettings)
    z_um: np.ndarray | None = None
    valid: np.ndarray | None = None
    placed: np.ndarray | None = None
    quality: FrameQuality | None = None
    method_used: CorrelationMethod | None = None  # method that produced ``z_um``
    processed: dict[str, np.ndarray] = field(default_factory=dict)
    frames: np.ndarray | None = None  # (N, h, w) raw frames if loaded
    attrs: dict[str, Any] = field(default_factory=dict)  # free-form root attributes
    path: str | None = None
    aborted: bool = False

    @property
    def n_frames(self) -> int:
        return len(self.host_time_ns)

    @property
    def stage_poll_time_ns(self) -> np.ndarray:
        """Midpoint of request and reply (host clock)."""
        return 0.5 * (
            self.stage_poll_request_ns.astype(np.float64)
            + self.stage_poll_reply_ns.astype(np.float64)
        )

    @property
    def primary_signal(self) -> np.ndarray:
        """Signal the processing works on: B-scan lines or the selected A-scan trace."""
        if self.settings.mode is ScanMode.B_SCAN:
            return self.signals["lines"]
        source = self.processing.a_scan_source
        return self.signals[source if source in self.signals else "region_mean"]

    @property
    def lateral_start_px(self) -> int:
        """Sensor pixel of the first B-scan column (x for a horizontal strip, y for vertical)."""
        roi = self.plan.region or self.roi
        horizontal = self.settings.strip_orientation is StripOrientation.HORIZONTAL
        return roi.x0 if horizontal else roi.y0

    @property
    def roi(self) -> Roi:
        """Actual camera ROI of the acquisition."""
        raw = self.attrs.get("roi")
        return Roi(*raw) if raw else self.plan.camera_roi
