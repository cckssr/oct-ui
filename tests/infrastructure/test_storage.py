from __future__ import annotations

import shutil
import time
from datetime import datetime

import h5py
import numpy as np
import pytest

from oct_ui.core.models import CorrelationMethod, EnvelopeMethod, ProcessingSettings, ScanMode
from oct_ui.core.pipeline import evaluate
from oct_ui.core.serialization import settings_to_dict
from oct_ui.infrastructure.storage import (
    AsyncFrameWriter,
    FrameRow,
    MeasurementWriter,
    initial_attrs,
    measurement_filename,
    new_measurement_path,
    read_measurement,
    save_derived,
)
from tests.synthetic_measurement import make_measurement, write_measurement_file


@pytest.mark.parametrize("mode", [ScanMode.A_SCAN, ScanMode.B_SCAN])
def test_round_trip_preserves_everything(tmp_path, mode):
    m = make_measurement(mode)
    path = tmp_path / "m.h5"
    write_measurement_file(path, m)
    r = read_measurement(path)
    assert r.settings == m.settings and r.plan == m.plan
    assert r.quality == m.quality and r.processing == m.processing
    assert r.method_used is CorrelationMethod.TIMESTAMP
    np.testing.assert_array_equal(r.frame_count, m.frame_count)
    np.testing.assert_array_equal(r.host_time_ns, m.host_time_ns)
    np.testing.assert_allclose(r.cam_timestamp_ns, m.cam_timestamp_ns)
    np.testing.assert_array_equal(r.stage_poll_request_ns, m.stage_poll_request_ns)
    np.testing.assert_allclose(r.stage_poll_position_um, m.stage_poll_position_um)
    np.testing.assert_allclose(r.z_um, m.z_um)
    np.testing.assert_array_equal(r.valid, m.valid)
    np.testing.assert_array_equal(r.placed, m.placed)
    assert set(r.signals) == set(m.signals)
    for name in m.signals:
        np.testing.assert_allclose(r.signals[name], m.signals[name], rtol=1e-6)
    np.testing.assert_allclose(
        r.processed["envelope"], m.processed["envelope"], rtol=1e-5, equal_nan=True
    )
    assert r.attrs["app_version"] == "test" and r.attrs["devices"] == {"stage": "KDC-SIM"}
    assert r.attrs["camera_info"]["serial"] == "SIM1"
    assert r.roi.x0 == m.roi.x0 and not r.aborted


def test_file_structure_follows_concept_layout(tmp_path):
    m = make_measurement()
    path = tmp_path / "m.h5"
    write_measurement_file(path, m)
    with h5py.File(path, "r") as f:
        for name in (
            "camera/frame_count",
            "camera/timestamp_ns",
            "camera/host_time_ns",
            "signal/pixel",
            "signal/region_mean",
            "stage/poll_time_ns",
            "stage/poll_request_ns",
            "stage/poll_reply_ns",
            "stage/poll_position_um",
            "axis/z_um",
            "axis/valid",
            "processed/envelope",
            "processed/signal",
        ):
            assert name in f, name
        assert "camera/frames" not in f
        assert f["camera/frame_count"].chunks is not None
        assert f["camera/frame_count"].maxshape == (None,)
        for key in ("app_version", "created", "mode", "method", "settings", "plan", "aborted"):
            assert key in f.attrs
        assert "a_scan" in f.attrs["mode"]


def test_raw_frames_only_when_requested(tmp_path):
    m = make_measurement()
    raw = np.random.default_rng(0).integers(0, 1023, (m.n_frames, 16, 32), dtype=np.uint16)
    path = tmp_path / "raw.h5"
    write_measurement_file(path, m, raw=raw)
    r = read_measurement(path, load_frames=True)
    np.testing.assert_array_equal(r.frames, raw)
    assert read_measurement(path).frames is None


def test_aborted_file_is_readable_without_closing(tmp_path):
    """A crash/abort leaves flushed chunks behind: copy the file while the writer is still open."""
    m = make_measurement()
    s_dict = settings_to_dict(m.settings)
    assert s_dict["mode"] == "a_scan"
    attrs = initial_attrs(
        m.settings,
        m.plan,
        app_version="t",
        camera_info={},
        camera_settings={},
        devices={},
        calibrations={},
        roi=list(m.attrs["roi"]),
    )
    w = MeasurementWriter(
        tmp_path / "live.h5",
        attrs,
        signal_tails={"pixel": (), "region_mean": ()},
        flush_interval_s=0.0,
    )
    n = 40
    w.append_frames(
        m.frame_count[:n],
        m.cam_timestamp_ns[:n],
        m.host_time_ns[:n],
        {"pixel": m.signals["pixel"][:n], "region_mean": m.signals["region_mean"][:n]},
    )
    w.append_stage(
        m.stage_poll_request_ns[:5], m.stage_poll_reply_ns[:5], m.stage_poll_position_um[:5]
    )
    w.flush()
    shutil.copy(tmp_path / "live.h5", tmp_path / "copy.h5")
    w.update_attrs({"aborted": True})
    w.close()
    r = read_measurement(tmp_path / "copy.h5")
    assert r.n_frames == n and len(r.stage_poll_position_um) == 5
    assert r.z_um is None and r.processed == {} and r.quality is None
    np.testing.assert_allclose(r.signals["pixel"], m.signals["pixel"][:n], rtol=1e-6)
    assert read_measurement(tmp_path / "live.h5").aborted


def test_save_derived_rewrites_axis_and_processed(tmp_path):
    m = make_measurement()
    path = tmp_path / "m.h5"
    write_measurement_file(path, m)
    loaded = read_measurement(path)
    again = evaluate(
        loaded,
        CorrelationMethod.NOMINAL,
        ProcessingSettings(envelope_method=EnvelopeMethod.HILBERT),
    )
    save_derived(again)
    r = read_measurement(path)
    assert r.method_used is CorrelationMethod.NOMINAL
    assert r.processing.envelope_method is EnvelopeMethod.HILBERT
    np.testing.assert_allclose(r.z_um, again.z_um)
    np.testing.assert_allclose(
        r.processed["envelope"], again.processed["envelope"], rtol=1e-5, equal_nan=True
    )
    assert r.settings == m.settings  # raw settings untouched


def test_async_writer_writes_rows_and_counts_overruns(tmp_path):
    m = make_measurement()
    attrs = {"mode": "a_scan"}
    w = MeasurementWriter(tmp_path / "a.h5", attrs, signal_tails={"pixel": ()})
    aw = AsyncFrameWriter(w, max_queue=8, batch_interval_s=0.2)
    aw.start()
    accepted = sum(
        aw.put(FrameRow(i, i, float(i), i, {"pixel": float(m.signals["pixel"][i])}))
        for i in range(100)
    )
    aw.close()
    w.close()
    assert aw.overruns == 100 - accepted > 0
    assert aw.rows_written == accepted
    with h5py.File(tmp_path / "a.h5", "r") as f:
        assert len(f["signal/pixel"]) == accepted


def test_async_writer_reports_failure_without_blocking(tmp_path):
    w = MeasurementWriter(tmp_path / "e.h5", {}, signal_tails={"pixel": ()})
    aw = AsyncFrameWriter(w, batch_interval_s=0.01)
    aw.start()
    aw.put(FrameRow(0, 0, 0.0, 0, {"unknown_signal": 1.0}))  # no such dataset
    deadline = time.time() + 3
    while aw.error is None and time.time() < deadline:
        time.sleep(0.01)
    assert aw.error
    assert aw.put(FrameRow(1, 1, 0.0, 1, {"pixel": 1.0}))  # keeps accepting, no deadlock
    aw.close()
    w.close()


def test_file_names_are_ascii_and_collision_free(tmp_path):
    now = datetime(2026, 10, 26, 9, 5, 7)
    assert measurement_filename("a_scan", "timestamp", now) == "20261026_090507_a_scan_timestamp.h5"
    assert measurement_filename("b_scan", "hw trigger ä", now).isascii()
    d = tmp_path / "new" / "folder"
    p1 = new_measurement_path(d, "a_scan", "nominal", now)
    assert d.is_dir()
    p1.touch()
    p2 = new_measurement_path(d, "a_scan", "nominal", now)
    assert p2 != p1 and p2.name.endswith("_2.h5")
