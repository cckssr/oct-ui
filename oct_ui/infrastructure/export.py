"""Exports: A-scan CSV, B-scan PNG/TIFF, OME-TIFF stacks and settings presets (CONCEPT 7)."""

from __future__ import annotations

import json
import struct
import zlib
from pathlib import Path

import numpy as np
import tifffile

from oct_ui.core.models import (
    Measurement,
    ProcessingSettings,
    ScanMode,
    ScanSettings,
)
from oct_ui.core.pipeline import bscan_image
from oct_ui.core.processing import to_display_8bit, to_log
from oct_ui.core.serialization import (
    processing_from_dict,
    processing_to_dict,
    settings_from_dict,
    settings_to_dict,
)

LOG_DYNAMIC_RANGE_DB = 60.0
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


# ---- A-scan CSV -----------------------------------------------------------------------------
def ascan_table(m: Measurement) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """``(z_um, raw, envelope)`` of the valid frames sorted by z; ``raw`` is the recorded
    (untouched) gray value of the selected A-scan trace."""
    if m.z_um is None or m.valid is None:
        raise ValueError("measurement has no position assignment")
    sel = np.flatnonzero(m.valid & np.isfinite(m.z_um))
    order = sel[np.argsort(m.z_um[sel], kind="stable")]
    envelope = m.processed.get("envelope")
    env = envelope[order] if envelope is not None else np.full(len(order), np.nan)
    return m.z_um[order], m.primary_signal[order], env


def export_ascan_csv(path: Path, m: Measurement) -> Path:
    """Write ``z_um,raw,envelope`` with a ``#`` header of the key settings."""
    if m.settings.mode is not ScanMode.A_SCAN:
        raise ValueError("A-scan CSV export needs an A-scan measurement")
    z, raw, env = ascan_table(m)
    s = m.settings
    header = [
        "OCT-UI A-scan",
        f"created: {m.attrs.get('created', '')}",
        f"file: {Path(m.path).name if m.path else ''}",
        f"correlation_method: {(m.method_used or s.method).value}",
        f"envelope_method: {m.processing.envelope_method.value}",
        f"start_um: {s.start_um}",
        f"end_um: {s.end_um}",
        f"step_nm: {s.step_nm}",
        f"effective_step_nm: {m.plan.effective_step_nm:.3f}",
        f"exposure_ms: {s.exposure_ms}",
        f"center_wavelength_nm: {s.center_wavelength_nm}",
        f"pixel: {s.pixel}",
        f"signal_source: {m.processing.a_scan_source}",
        "columns: z_um (stage position), raw (recorded gray value), envelope (gray value)",
    ]
    with Path(path).open("w", encoding="utf-8", newline="\n") as f:
        f.write("".join(f"# {line}\n" for line in header))
        f.write("z_um,raw,envelope\n")
        for zi, ri, ei in zip(z, raw, env, strict=True):
            f.write(f"{zi:.5f},{ri:.4f},{ei:.4f}\n")
    return Path(path)


def export_bscan_raw_csv(path: Path, m: Measurement) -> Path:
    """Write ``z_um`` and the recorded gray value of every strip column (``x_0 …``) for the
    valid frames sorted by z, with a ``#`` header of the key settings. Nothing is processed."""
    if m.settings.mode is not ScanMode.B_SCAN:
        raise ValueError("B-scan raw export needs a B-scan measurement")
    if m.z_um is None or m.valid is None:
        raise ValueError("measurement has no position assignment")
    sel = np.flatnonzero(m.valid & np.isfinite(m.z_um))
    order = sel[np.argsort(m.z_um[sel], kind="stable")]
    lines = np.asarray(m.primary_signal, dtype=np.float64)[order]
    s, region = m.settings, m.plan.region
    header = [
        "OCT-UI B-scan raw data",
        f"created: {m.attrs.get('created', '')}",
        f"file: {Path(m.path).name if m.path else ''}",
        f"correlation_method: {(m.method_used or s.method).value}",
        f"start_um: {s.start_um}",
        f"end_um: {s.end_um}",
        f"step_nm: {s.step_nm}",
        f"effective_step_nm: {m.plan.effective_step_nm:.3f}",
        f"exposure_ms: {s.exposure_ms}",
        f"strip_orientation: {s.strip_orientation.value}",
        f"strip_center: {s.strip_center}",
        f"strip_width: {s.strip_width}",
        f"region: {region}",
        "columns: z_um (stage position), x_0 ... x_n (recorded gray value per strip column)",
    ]
    names = ",".join(["z_um", *(f"x_{i}" for i in range(lines.shape[1]))])
    with Path(path).open("w", encoding="utf-8", newline="\n") as f:
        f.write("".join(f"# {line}\n" for line in header))
        f.write(names + "\n")
        np.savetxt(
            f,
            np.column_stack([m.z_um[order], lines]),
            fmt=["%.5f", *["%.4f"] * lines.shape[1]],
            delimiter=",",
        )
    return Path(path)


# ---- B-scan images --------------------------------------------------------------------------
def _lateral_resolution(m: Measurement, lateral_um_per_px: float | None) -> float | None:
    return lateral_um_per_px if lateral_um_per_px else m.attrs.get("lateral_um_per_px")


def export_bscan_tiff(
    path: Path, m: Measurement, log: bool = False, lateral_um_per_px: float | None = None
) -> Path:
    """32-bit float TIFF (ImageJ-compatible), rows = z, columns = x; resolution in pixel/um."""
    z, image = bscan_image(m, log)
    dz = float(z[1] - z[0]) if len(z) > 1 else 1.0
    dx = _lateral_resolution(m, lateral_um_per_px) or 1.0
    tifffile.imwrite(
        path,
        image.astype(np.float32),
        imagej=True,
        resolution=(1.0 / dx, 1.0 / dz),
        metadata={"unit": "um", "spacing": dz, "axes": "YX", "z_start_um": float(z[0])},
    )
    return Path(path)


def write_png_gray8(path: Path, image: np.ndarray) -> Path:
    """Minimal Qt-free writer for an 8-bit grayscale PNG."""
    img = np.ascontiguousarray(image, dtype=np.uint8)
    if img.ndim != 2:
        raise ValueError("expected a 2-D array")
    h, w = img.shape

    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    raw = b"".join(b"\x00" + img[row].tobytes() for row in range(h))
    png = (
        _PNG_SIGNATURE
        + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 6))
        + chunk(b"IEND", b"")
    )
    Path(path).write_bytes(png)
    return Path(path)


def export_bscan_png(
    path: Path,
    m: Measurement,
    log: bool = False,
    levels: tuple[float, float] | None = None,
) -> Path:
    """8-bit PNG of the B-scan; ``levels`` are in the displayed domain (gray value or dB),
    default: 0..99.5th percentile (linear) or the top 60 dB (log)."""
    _z, image = bscan_image(m, log=False)
    if levels is None:
        if log:
            top = float(to_log(np.nanmax(image)))
            levels = (top - LOG_DYNAMIC_RANGE_DB, top)
        else:
            levels = (0.0, float(np.nanpercentile(image, 99.5)))
    return write_png_gray8(path, to_display_8bit(image, levels[0], levels[1], log=log))


def export_ome_tiff(
    path: Path,
    m: Measurement,
    kind: str = "envelope",
    lateral_um_per_px: float | None = None,
) -> Path:
    """OME-TIFF with physical sizes (um) readable by Fiji/napari.

    ``kind="envelope"``: the B-scan image (axes YX, Y = z). ``kind="raw"``: the stored raw
    frames in acquisition order (axes ZYX, Z = median stage step; needs ``m.frames``).
    """
    dx = _lateral_resolution(m, lateral_um_per_px) or 1.0
    if kind == "raw":
        if m.frames is None:
            raise ValueError("raw frames are not loaded (save_raw was off?)")
        step_um = (
            float(np.median(np.abs(np.diff(m.z_um[m.valid]))))
            if m.z_um is not None and m.valid is not None and m.valid.sum() > 1
            else m.plan.effective_step_nm * 1e-3
        )
        tifffile.imwrite(
            path,
            m.frames,
            ome=True,
            metadata={
                "axes": "ZYX",
                "PhysicalSizeX": dx,
                "PhysicalSizeXUnit": "µm",
                "PhysicalSizeY": dx,
                "PhysicalSizeYUnit": "µm",
                "PhysicalSizeZ": step_um,
                "PhysicalSizeZUnit": "µm",
            },
        )
    else:
        z, image = bscan_image(m, log=False)
        dz = float(z[1] - z[0]) if len(z) > 1 else 1.0
        tifffile.imwrite(
            path,
            image.astype(np.float32),
            ome=True,
            metadata={
                "axes": "YX",
                "PhysicalSizeX": dx,
                "PhysicalSizeXUnit": "µm",
                "PhysicalSizeY": dz,
                "PhysicalSizeYUnit": "µm",
            },
        )
    return Path(path)


# ---- presets --------------------------------------------------------------------------------
def save_preset(path: Path, settings: ScanSettings, processing: ProcessingSettings) -> Path:
    data = {
        "oct_ui_preset": 1,
        "settings": settings_to_dict(settings),
        "processing": processing_to_dict(processing),
    }
    Path(path).write_text(json.dumps(data, indent=2), encoding="utf-8")
    return Path(path)


def load_preset(path: Path) -> tuple[ScanSettings, ProcessingSettings]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return settings_from_dict(data["settings"]), processing_from_dict(data.get("processing"))
