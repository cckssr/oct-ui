from __future__ import annotations

import struct
import zlib

import numpy as np
import pytest
import tifffile

from oct_ui.core.models import EnvelopeMethod, ProcessingSettings, ScanMode
from oct_ui.infrastructure.export import (
    ascan_table,
    bscan_image,
    export_ascan_csv,
    export_bscan_png,
    export_bscan_raw_csv,
    export_bscan_tiff,
    export_ome_tiff,
    load_preset,
    save_preset,
    write_png_gray8,
)
from tests.synthetic_measurement import make_measurement


def test_ascan_csv_has_header_columns_and_sorted_valid_rows(tmp_path):
    m = make_measurement()
    out = export_ascan_csv(tmp_path / "a.csv", m)
    lines = out.read_text(encoding="utf-8").splitlines()
    header = [line for line in lines if line.startswith("#")]
    assert any("start_um: 11996.0" in line for line in header)
    assert any("correlation_method: timestamp" in line for line in header)
    assert any("pixel: (640, 512)" in line for line in header)
    rows = [line for line in lines if not line.startswith("#")]
    assert rows[0] == "z_um,raw,envelope"
    data = np.array([[float(v) for v in r.split(",")] for r in rows[1:]])
    assert len(data) == int(m.valid.sum())
    assert np.all(np.diff(data[:, 0]) > 0)
    assert abs(data[np.argmax(data[:, 2]), 0] - 12_000.0) < 0.4
    assert 150 < data[:, 1].mean() < 250  # raw gray values, not background-removed
    z, raw, env = ascan_table(m)
    np.testing.assert_allclose(data[:, 0], z, atol=1e-5)


def test_ascan_csv_rejects_b_scan(tmp_path):
    with pytest.raises(ValueError):
        export_ascan_csv(tmp_path / "x.csv", make_measurement(ScanMode.B_SCAN))


def test_bscan_raw_csv_has_the_recorded_lines_sorted_by_z(tmp_path):
    m = make_measurement(ScanMode.B_SCAN)
    out = export_bscan_raw_csv(tmp_path / "b_raw.csv", m)
    lines = out.read_text(encoding="utf-8").splitlines()
    header = [line for line in lines if line.startswith("#")]
    assert any("start_um: 11996.0" in line for line in header)
    assert any("strip_orientation:" in line for line in header)
    rows = [line for line in lines if not line.startswith("#")]
    names = rows[0].split(",")
    assert names[:3] == ["z_um", "x_0", "x_1"] and len(names) == 1 + 48
    data = np.array([[float(v) for v in r.split(",")] for r in rows[1:]])
    assert len(data) == int(m.valid.sum()) and data.shape[1] == len(names)
    assert np.all(np.diff(data[:, 0]) > 0)
    sel = np.flatnonzero(m.valid & np.isfinite(m.z_um))
    order = sel[np.argsort(m.z_um[sel], kind="stable")]
    np.testing.assert_allclose(data[:, 1:], m.primary_signal[order], atol=5e-5)  # untouched
    assert not np.allclose(data[:, 1:], bscan_image(m)[1][: len(data)])  # not the envelope


def test_bscan_raw_csv_rejects_a_scan(tmp_path):
    with pytest.raises(ValueError):
        export_bscan_raw_csv(tmp_path / "x.csv", make_measurement())


def test_bscan_image_is_uniform_in_z_and_log_is_db():
    m = make_measurement(ScanMode.B_SCAN)
    z, lin = bscan_image(m)
    _, log = bscan_image(m, log=True)
    assert lin.shape == (len(z), 48) and np.allclose(np.diff(z), np.diff(z)[0])
    np.testing.assert_allclose(log, 20 * np.log10(np.maximum(lin, 1e-6)))
    assert abs(z[np.argmax(lin[:, 0])] - 11_999.0) < 0.4
    assert abs(z[np.argmax(lin[:, 20])] - 12_000.0) < 0.4


@pytest.mark.parametrize("log", [False, True])
def test_bscan_tiff_float32_with_resolution(tmp_path, log):
    m = make_measurement(ScanMode.B_SCAN)
    path = export_bscan_tiff(tmp_path / "b.tif", m, log=log, lateral_um_per_px=2.0)
    with tifffile.TiffFile(path) as tf:
        page = tf.pages[0]
        data = page.asarray()
        assert data.dtype == np.float32
        assert page.tags["XResolution"].value[0] / page.tags["XResolution"].value[1] == (
            pytest.approx(0.5, rel=1e-3)
        )
        assert tf.imagej_metadata["unit"] == "um"
    _, expected = bscan_image(m, log=log)
    np.testing.assert_allclose(data, expected.astype(np.float32), rtol=1e-5)


def _read_png(path):
    raw = path.read_bytes()
    assert raw[:8] == b"\x89PNG\r\n\x1a\n"
    pos, idat, size = 8, b"", None
    while pos < len(raw):
        (n,) = struct.unpack(">I", raw[pos : pos + 4])
        tag, body = raw[pos + 4 : pos + 8], raw[pos + 8 : pos + 8 + n]
        (crc,) = struct.unpack(">I", raw[pos + 8 + n : pos + 12 + n])
        assert crc == zlib.crc32(tag + body)
        if tag == b"IHDR":
            size = struct.unpack(">II", body[:8])
        elif tag == b"IDAT":
            idat += body
        pos += 12 + n
    w, h = size
    rows = np.frombuffer(zlib.decompress(idat), dtype=np.uint8).reshape(h, w + 1)
    assert not rows[:, 0].any()
    return rows[:, 1:]


def test_png_writer_round_trip(tmp_path):
    img = np.random.default_rng(0).integers(0, 256, (13, 29), dtype=np.uint8)
    np.testing.assert_array_equal(_read_png(write_png_gray8(tmp_path / "x.png", img)), img)


@pytest.mark.parametrize("log", [False, True])
def test_bscan_png_uses_display_levels(tmp_path, log):
    m = make_measurement(ScanMode.B_SCAN)
    png = _read_png(export_bscan_png(tmp_path / "b.png", m, log=log))
    _, lin = bscan_image(m)
    assert png.shape == lin.shape
    if not log:
        assert png.max() == 255 and png.min() == 0
    assert png[np.unravel_index(np.argmax(lin), lin.shape)] > 200
    custom = _read_png(export_bscan_png(tmp_path / "c.png", m, log=False, levels=(0.0, 1e6)))
    assert custom.max() < 2


def test_ome_tiff_has_physical_sizes(tmp_path):
    m = make_measurement(ScanMode.B_SCAN)
    path = export_ome_tiff(tmp_path / "b.ome.tif", m, lateral_um_per_px=2.5)
    with tifffile.TiffFile(path) as tf:
        assert tf.is_ome
        series = tf.series[0]
        assert series.axes == "YX"
        ome = tf.ome_metadata
        assert 'PhysicalSizeX="2.5"' in ome and 'PhysicalSizeXUnit="µm"' in ome
        assert "PhysicalSizeY=" in ome


def test_ome_tiff_raw_stack_needs_frames_and_sets_z_spacing(tmp_path):
    import dataclasses

    m = make_measurement()
    with pytest.raises(ValueError):
        export_ome_tiff(tmp_path / "r.ome.tif", m, kind="raw")
    frames = np.zeros((m.n_frames, 4, 16), dtype=np.uint16)
    path = export_ome_tiff(tmp_path / "r.ome.tif", dataclasses.replace(m, frames=frames), "raw")
    with tifffile.TiffFile(path) as tf:
        assert tf.series[0].axes == "ZYX" and tf.series[0].shape == frames.shape
        assert 'PhysicalSizeZ="0.087' in tf.ome_metadata


def test_preset_round_trip(tmp_path):
    m = make_measurement()
    proc = ProcessingSettings(envelope_method=EnvelopeMethod.FIVE_STEP, background_window_um=4.0)
    path = save_preset(tmp_path / "p.json", m.settings, proc)
    settings, loaded = load_preset(path)
    assert settings == m.settings and loaded == proc
