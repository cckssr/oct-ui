"""HDF5 storage: one self-describing file per measurement (CONCEPT section 7).

Layout::

    / (attrs)               schema_version, app_version, created, mode, method, aborted, settings,
                            plan, camera_info, camera_settings, calibrations, devices, quality,
                            processing, ... (dict-valued attributes are stored as JSON text)
    /camera/frame_count     (N,) int64, -1 = unknown
    /camera/timestamp_ns    (N,) float64, NaN = unknown
    /camera/host_time_ns    (N,) int64
    /camera/frames          (n, h, w) uint16, only with "save raw" (``frames_index`` -> frame row)
    /signal/<name>          (N, ...) float32: A-scan "pixel"/"region_mean", B-scan "lines"
    /stage/poll_request_ns, poll_reply_ns (M,) int64; poll_time_ns, poll_position_um (M,) float64
    /axis/z_um, valid, placed   (N,)
    /processed/signal, envelope (N, ...) float32, attrs: processing parameters

The per-frame and stage datasets are chunked and resizable and are appended while the scan
runs (flushed periodically), so an aborted or crashed scan leaves a readable file.
"""

from __future__ import annotations

import json
import queue
import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import h5py
import numpy as np

from oct_ui.core.models import CorrelationMethod, Measurement
from oct_ui.core.serialization import (
    plan_from_dict,
    plan_to_dict,
    processing_from_dict,
    processing_to_dict,
    quality_from_dict,
    quality_to_dict,
    settings_from_dict,
    settings_to_dict,
)
from oct_ui.infrastructure.logging import get_logger

_log = get_logger("storage")

SCHEMA_VERSION = 1
JSON_ATTRS = frozenset(
    {
        "settings",
        "plan",
        "camera_info",
        "camera_settings",
        "calibrations",
        "devices",
        "quality",
        "processing",
        "correlation_extras",
        "roi",
        "extras",
    }
)
_SCALAR_CHUNK = 4096
_STAGE_CHUNK = 1024
_RAW_CHUNK_BYTES = 1 << 20


def measurement_filename(mode: str, method: str, now: datetime | None = None) -> str:
    """``YYYYMMDD_HHMMSS_<mode>_<method>.h5`` (ASCII only)."""
    stamp = (now or datetime.now()).strftime("%Y%m%d_%H%M%S")
    label = f"{mode}_{method}"
    safe = "".join(c if c.isascii() and (c.isalnum() or c == "_") else "_" for c in label)
    return f"{stamp}_{safe}.h5"


def new_measurement_path(
    data_dir: Path, mode: str, method: str, now: datetime | None = None
) -> Path:
    """Unused path in ``data_dir`` (created if needed); a numeric suffix avoids collisions."""
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / measurement_filename(mode, method, now)
    stem, n = path.stem, 2
    while path.exists():
        path = path.with_name(f"{stem}_{n}.h5")
        n += 1
    return path


def _encode_attr(value: Any) -> Any:
    if isinstance(value, dict | list | tuple):
        return json.dumps(value, default=_json_default)
    return value


def _json_default(obj: Any) -> Any:
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    raise TypeError(f"not JSON serialisable: {type(obj).__name__}")


def _decode_attr(key: str, value: Any) -> Any:
    if isinstance(value, bytes):
        value = value.decode("utf-8")
    if key in JSON_ATTRS and isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return value
    if isinstance(value, np.generic):
        return value.item()
    return value


class MeasurementWriter:
    """Incremental HDF5 writer. Not thread-safe: use :class:`AsyncFrameWriter` during scans."""

    def __init__(
        self,
        path: Path,
        attrs: dict[str, Any],
        *,
        signal_tails: dict[str, tuple[int, ...]],
        raw_shape: tuple[int, int] | None = None,
        flush_interval_s: float = 1.0,
        _mode: str = "w",
    ) -> None:
        self.path = Path(path)
        self._flush_interval_s = flush_interval_s
        self._last_flush = time.monotonic()
        self._file = h5py.File(self.path, _mode)
        self._n_frames = 0
        self._n_raw = 0
        self._n_stage = 0
        if _mode == "w":
            self._create(attrs, signal_tails, raw_shape)

    @classmethod
    def open_existing(cls, path: Path) -> MeasurementWriter:
        """Open a finished file for re-writing derived data (axis, processed, attrs)."""
        return cls(path, {}, signal_tails={}, _mode="r+")

    # ---- creation ------------------------------------------------------------------------
    def _resizable(
        self, name: str, tail: tuple[int, ...], dtype: Any, chunk_rows: int = _SCALAR_CHUNK
    ) -> None:
        self._file.create_dataset(
            name,
            shape=(0, *tail),
            maxshape=(None, *tail),
            chunks=(chunk_rows, *tail),
            dtype=dtype,
        )

    def _create(
        self,
        attrs: dict[str, Any],
        signal_tails: dict[str, tuple[int, ...]],
        raw_shape: tuple[int, int] | None,
    ) -> None:
        f = self._file
        f.attrs["schema_version"] = SCHEMA_VERSION
        self.update_attrs(attrs)
        self._resizable("camera/frame_count", (), np.int64)
        self._resizable("camera/timestamp_ns", (), np.float64)
        self._resizable("camera/host_time_ns", (), np.int64)
        for name, tail in signal_tails.items():
            rows = max(1, min(_SCALAR_CHUNK, 262_144 // max(1, int(np.prod(tail or (1,))))))
            self._resizable(f"signal/{name}", tail, np.float32, rows)
        if raw_shape is not None:
            h, w = raw_shape
            rows = max(1, _RAW_CHUNK_BYTES // (2 * h * w))
            self._resizable("camera/frames", (h, w), np.uint16, rows)
            self._resizable("camera/frames_index", (), np.int64)
        for name, dtype in (
            ("poll_request_ns", np.int64),
            ("poll_reply_ns", np.int64),
            ("poll_time_ns", np.float64),
            ("poll_position_um", np.float64),
        ):
            self._resizable(f"stage/{name}", (), dtype, _STAGE_CHUNK)
        self.flush()

    # ---- attributes ----------------------------------------------------------------------
    def update_attrs(self, attrs: dict[str, Any]) -> None:
        for key, value in attrs.items():
            if value is None:
                self._file.attrs.pop(key, None)
            else:
                self._file.attrs[key] = _encode_attr(value)

    # ---- helpers -------------------------------------------------------------------------
    def _append(self, name: str, data: np.ndarray, start: int) -> None:
        ds = self._file[name]
        n = len(data)
        ds.resize(start + n, axis=0)
        ds[start : start + n] = data

    def flush(self, force: bool = True) -> None:
        now = time.monotonic()
        if force or now - self._last_flush >= self._flush_interval_s:
            self._file.flush()
            self._last_flush = now

    # ---- incremental appends -------------------------------------------------------------
    def append_frames(
        self,
        frame_count: np.ndarray,
        cam_timestamp_ns: np.ndarray,
        host_time_ns: np.ndarray,
        signals: dict[str, np.ndarray],
        raw: np.ndarray | None = None,
        raw_index: np.ndarray | None = None,
    ) -> None:
        """Append ``n`` frames (rows of every per-frame dataset)."""
        i = self._n_frames
        self._append("camera/frame_count", frame_count, i)
        self._append("camera/timestamp_ns", cam_timestamp_ns, i)
        self._append("camera/host_time_ns", host_time_ns, i)
        for name, data in signals.items():
            self._append(f"signal/{name}", data, i)
        self._n_frames += len(frame_count)
        if raw is not None and len(raw):
            assert raw_index is not None
            self._append("camera/frames", raw, self._n_raw)
            self._append("camera/frames_index", raw_index, self._n_raw)
            self._n_raw += len(raw)
        self.flush(force=False)

    def append_stage(
        self, request_ns: np.ndarray, reply_ns: np.ndarray, position_um: np.ndarray
    ) -> None:
        if len(request_ns) == 0:
            return
        i = self._n_stage
        self._append("stage/poll_request_ns", np.asarray(request_ns, dtype=np.int64), i)
        self._append("stage/poll_reply_ns", np.asarray(reply_ns, dtype=np.int64), i)
        mid = 0.5 * (np.asarray(request_ns, dtype=np.float64) + np.asarray(reply_ns, np.float64))
        self._append("stage/poll_time_ns", mid, i)
        self._append("stage/poll_position_um", np.asarray(position_um, dtype=np.float64), i)
        self._n_stage += len(request_ns)
        self.flush(force=False)

    # ---- complete (re)writes -------------------------------------------------------------
    def _replace_resizable(self, name: str, data: np.ndarray) -> None:
        ds = self._file[name]
        ds.resize(len(data), axis=0)
        if len(data):
            ds[...] = data

    def write_frame_arrays(
        self,
        frame_count: np.ndarray,
        cam_timestamp_ns: np.ndarray,
        host_time_ns: np.ndarray,
        signals: dict[str, np.ndarray],
    ) -> None:
        """Overwrite the per-frame datasets with the complete in-memory arrays (used to repair
        rows that the bounded writer queue had to drop)."""
        self._replace_resizable("camera/frame_count", np.asarray(frame_count, dtype=np.int64))
        self._replace_resizable("camera/timestamp_ns", np.asarray(cam_timestamp_ns, np.float64))
        self._replace_resizable("camera/host_time_ns", np.asarray(host_time_ns, dtype=np.int64))
        for name, data in signals.items():
            self._replace_resizable(f"signal/{name}", np.asarray(data, dtype=np.float32))
        self._n_frames = len(frame_count)

    def write_stage(
        self, request_ns: np.ndarray, reply_ns: np.ndarray, position_um: np.ndarray
    ) -> None:
        req = np.asarray(request_ns, dtype=np.int64)
        rep = np.asarray(reply_ns, dtype=np.int64)
        self._replace_resizable("stage/poll_request_ns", req)
        self._replace_resizable("stage/poll_reply_ns", rep)
        self._replace_resizable(
            "stage/poll_time_ns", 0.5 * (req.astype(np.float64) + rep.astype(np.float64))
        )
        self._replace_resizable("stage/poll_position_um", np.asarray(position_um, np.float64))
        self._n_stage = len(req)

    def _replace_fixed(self, group: str, name: str, data: np.ndarray, dtype: Any) -> None:
        grp = self._file.require_group(group)
        if name in grp:
            del grp[name]
        grp.create_dataset(
            name,
            data=np.asarray(data, dtype=dtype),
            compression="gzip" if data.size > 4096 else None,
        )

    def write_axis(self, z_um: np.ndarray, valid: np.ndarray, placed: np.ndarray) -> None:
        self._replace_fixed("axis", "z_um", z_um, np.float64)
        self._replace_fixed("axis", "valid", valid, np.uint8)
        self._replace_fixed("axis", "placed", placed, np.uint8)

    def write_processed(self, processed: dict[str, np.ndarray], params: dict[str, Any]) -> None:
        """(Re)write ``/processed``; previous arrays are replaced."""
        if "processed" in self._file:
            del self._file["processed"]
        grp = self._file.require_group("processed")
        for name, data in processed.items():
            self._replace_fixed("processed", name, data, np.float32)
        for key, value in params.items():
            grp.attrs[key] = _encode_attr(value)

    def clear_derived(self) -> None:
        for group in ("axis", "processed"):
            if group in self._file:
                del self._file[group]

    # ---- lifecycle -----------------------------------------------------------------------
    @property
    def n_frames_written(self) -> int:
        return self._n_frames

    def close(self) -> None:
        if self._file:
            self._file.flush()
            self._file.close()

    def __enter__(self) -> MeasurementWriter:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


@dataclass(frozen=True, eq=False)
class FrameRow:
    """One frame as handed to the writer thread."""

    index: int  # row number in the in-memory collection
    frame_count: int
    cam_timestamp_ns: float
    host_time_ns: int
    signals: dict[str, np.ndarray]  # per-name array of the frame's signal (scalar or line)
    raw: np.ndarray | None = None


class AsyncFrameWriter:
    """Writes :class:`FrameRow` items on its own thread through a bounded queue.

    ``put`` never blocks: if the queue is full the row is dropped and counted in
    ``overruns`` (the acquisition keeps the row in memory and repairs the file at the end).
    """

    def __init__(
        self,
        writer: MeasurementWriter,
        max_queue: int = 4096,
        max_batch: int = 1024,
        batch_interval_s: float = 0.1,
    ) -> None:
        self._writer = writer
        self._batch_interval_s = batch_interval_s
        self._queue: queue.Queue[FrameRow | None] = queue.Queue(maxsize=max_queue)
        self._max_batch = max_batch
        self._thread = threading.Thread(target=self._run, name="oct-writer", daemon=True)
        self.overruns = 0
        self.error: str | None = None
        self.rows_written = 0

    def start(self) -> None:
        self._thread.start()

    def put(self, row: FrameRow) -> bool:
        try:
            self._queue.put_nowait(row)
        except queue.Full:
            self.overruns += 1
            return False
        return True

    def close(self, timeout_s: float = 30.0) -> None:
        """Drain the queue, stop the thread (blocks until everything queued is written)."""
        self._queue.put(None)
        self._thread.join(timeout_s)

    def _run(self) -> None:
        done = False
        while not done:
            rows: list[FrameRow] = []
            first = self._queue.get()
            if first is None:
                break
            rows.append(first)
            # collect rows for a while: many tiny writes would fight the camera thread for
            # the GIL and delay the frames
            time.sleep(self._batch_interval_s)
            while len(rows) < self._max_batch:
                try:
                    item = self._queue.get_nowait()
                except queue.Empty:
                    break
                if item is None:
                    done = True
                    break
                rows.append(item)
            if self.error is None:
                try:
                    self._write(rows)
                except Exception as exc:
                    _log.exception("writer failed")
                    self.error = str(exc) or type(exc).__name__

    def _write(self, rows: Sequence[FrameRow]) -> None:
        signals = {
            name: np.stack([np.asarray(r.signals[name], dtype=np.float32) for r in rows])
            for name in rows[0].signals
        }
        raw_rows = [r for r in rows if r.raw is not None]
        self._writer.append_frames(
            np.array([r.frame_count for r in rows], dtype=np.int64),
            np.array([r.cam_timestamp_ns for r in rows], dtype=np.float64),
            np.array([r.host_time_ns for r in rows], dtype=np.int64),
            signals,
            raw=np.stack([r.raw for r in raw_rows]) if raw_rows else None,  # type: ignore[misc]
            raw_index=np.array([r.index for r in raw_rows], dtype=np.int64) if raw_rows else None,
        )
        self.rows_written += len(rows)


# ---- reading --------------------------------------------------------------------------------
def _read(group: h5py.Group, name: str, dtype: Any) -> np.ndarray | None:
    return np.asarray(group[name][...], dtype=dtype) if name in group else None


def read_measurement(path: Path | str, load_frames: bool = False) -> Measurement:
    """Load a measurement file (also an aborted one)."""
    path = Path(path)
    with h5py.File(path, "r") as f:
        attrs = {k: _decode_attr(k, v) for k, v in f.attrs.items()}
        settings = settings_from_dict(attrs["settings"])
        plan = plan_from_dict(attrs["plan"], settings)
        frame_count = _read(f, "camera/frame_count", np.int64)
        cam_ts = _read(f, "camera/timestamp_ns", np.float64)
        host = _read(f, "camera/host_time_ns", np.int64)
        assert frame_count is not None and cam_ts is not None and host is not None
        n = len(host)
        signals: dict[str, np.ndarray] = {}
        if "signal" in f:
            for name, ds in f["signal"].items():
                signals[name] = np.asarray(ds[...][:n], dtype=np.float64)
        empty_i, empty_f = np.empty(0, dtype=np.int64), np.empty(0)
        req = _read(f, "stage/poll_request_ns", np.int64)
        rep = _read(f, "stage/poll_reply_ns", np.int64)
        pos = _read(f, "stage/poll_position_um", np.float64)
        z = valid = placed = None
        if "axis" in f:
            z = _read(f["axis"], "z_um", np.float64)
            raw_valid = _read(f["axis"], "valid", np.uint8)
            raw_placed = _read(f["axis"], "placed", np.uint8)
            valid = None if raw_valid is None else raw_valid.astype(bool)
            placed = None if raw_placed is None else raw_placed.astype(bool)
        processed: dict[str, np.ndarray] = {}
        if "processed" in f:
            for name, ds in f["processed"].items():
                processed[name] = np.asarray(ds[...], dtype=np.float64)
        frames = None
        if load_frames and "camera/frames" in f and len(f["camera/frames"]) == n:
            frames = np.asarray(f["camera/frames"][...])
    quality = quality_from_dict(attrs.pop("quality", None))
    processing = processing_from_dict(attrs.pop("processing", None))
    method_used = attrs.get("method_used")
    return Measurement(
        settings=settings,
        plan=plan,
        frame_count=frame_count,
        cam_timestamp_ns=cam_ts,
        host_time_ns=host,
        signals=signals,
        stage_poll_request_ns=req if req is not None else empty_i,
        stage_poll_reply_ns=rep if rep is not None else empty_i,
        stage_poll_position_um=pos if pos is not None else empty_f,
        processing=processing,
        z_um=z,
        valid=valid,
        placed=placed,
        quality=quality,
        method_used=CorrelationMethod(method_used) if method_used else None,
        processed=processed,
        frames=frames,
        attrs=attrs,
        path=str(path),
        aborted=bool(attrs.get("aborted", False)),
    )


def measurement_attrs(m: Measurement) -> dict[str, Any]:
    """Attributes describing the derived state of ``m`` (what changes on re-processing)."""
    attrs: dict[str, Any] = {
        "quality": quality_to_dict(m.quality),
        "processing": processing_to_dict(m.processing),
        "method_used": m.method_used.value if m.method_used else None,
        "correlation_extras": m.attrs.get("correlation_extras"),
        "sync_offset_ns": m.attrs.get("sync_offset_ns"),
        "length_scale": m.attrs.get("length_scale"),
    }
    return attrs


def save_derived(m: Measurement, path: Path | None = None) -> None:
    """Write the (re)computed axis, processed arrays and attributes of ``m`` into its file."""
    target = Path(path or m.path or "")
    if m.z_um is None or m.valid is None or m.placed is None:
        raise ValueError("measurement has no derived data to save")
    with MeasurementWriter.open_existing(target) as w:
        w.write_axis(m.z_um, m.valid, m.placed)
        w.write_processed(
            m.processed,
            {
                "processing": processing_to_dict(m.processing),
                "method_used": m.method_used.value if m.method_used else "",
            },
        )
        w.update_attrs(measurement_attrs(m))


def initial_attrs(
    settings_obj: Any,
    plan_obj: Any,
    *,
    app_version: str,
    camera_info: dict[str, Any],
    camera_settings: dict[str, Any],
    devices: dict[str, Any],
    calibrations: dict[str, Any],
    roi: list[int],
    extras: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Root attributes known before the scan starts."""
    return {
        "app_version": app_version,
        "created": datetime.now().astimezone().isoformat(timespec="seconds"),
        "mode": settings_obj.mode.value,
        "method": settings_obj.method.value,
        "aborted": False,
        "settings": settings_to_dict(settings_obj),
        "plan": plan_to_dict(plan_obj),
        "camera_info": camera_info,
        "camera_settings": camera_settings,
        "devices": devices,
        "calibrations": calibrations,
        "roi": roi,
        "extras": extras or {},
    }


__all__ = [
    "AsyncFrameWriter",
    "FrameRow",
    "MeasurementWriter",
    "initial_attrs",
    "measurement_filename",
    "new_measurement_path",
    "read_measurement",
    "save_derived",
]
