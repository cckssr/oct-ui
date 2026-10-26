from __future__ import annotations

import numpy as np

from oct_ui.core.models import Roi
from oct_ui.ui.controllers.fringe_tracker import FringeTracker
from oct_ui.ui.session_state import SessionState, strip_bounds

ROI = Roi(0, 0, 31, 31)


def _frame(value: float, rng: np.random.Generator) -> np.ndarray:
    return (value + rng.normal(0, 0.1, ROI.shape)).astype(np.float64)


def test_contrast_is_temporal_std_of_picked_region():
    tr = FringeTracker(window=32, half_size=2)
    rng = np.random.default_rng(0)
    values = 500 + 50 * np.sin(np.linspace(0, 40, 64))
    out = [
        tr.add_frame(i * 0.04, _frame(v, rng), ROI, (10, 10), 100.0 + i)
        for i, v in enumerate(values)
    ]
    assert out[0] is None  # not enough samples yet
    assert 30 < out[-1] < 40  # std of 50*sin is ~35
    t, c, z = tr.trace(now_s=63 * 0.04)
    assert t[-1] == 0.0 and len(c) == len(z) and z[-1] == 163.0


def test_flat_signal_has_no_contrast():
    tr = FringeTracker(window=16)
    rng = np.random.default_rng(1)
    last = None
    for i in range(40):
        last = tr.add_frame(i * 0.04, _frame(400, rng), ROI, (5, 5), None)
    assert last < 0.5


def test_pixel_outside_roi_and_no_pixel_are_ignored():
    tr = FringeTracker()
    img = np.zeros(ROI.shape)
    assert tr.add_frame(0.0, img, ROI, None, 0.0) is None
    assert tr.add_frame(0.0, img, ROI, (500, 500), 0.0) is None
    assert tr.last_value is None


def test_region_clipped_at_roi_border_and_offset_roi():
    tr = FringeTracker(half_size=2)
    roi = Roi(96, 100, 127, 131)
    img = np.arange(roi.height * roi.width, dtype=float).reshape(roi.shape)
    assert tr.region_mean(img, roi, (96, 100)) == img[0:3, 0:3].mean()
    assert tr.region_mean(img, roi, (112, 116)) == img[14:19, 14:19].mean()


def test_history_is_pruned_and_reset_clears():
    tr = FringeTracker(window=8, history_s=1.0)
    rng = np.random.default_rng(2)
    for i in range(100):
        tr.add_frame(i * 0.1, _frame(i % 3, rng), ROI, (3, 3), 0.0)
    t, _, _ = tr.trace(now_s=9.9)
    assert t.min() >= -1.0 - 1e-9
    tr.reset()
    assert tr.trace(0.0)[0].size == 0


def test_strip_bounds():
    assert strip_bounds(512, 8) == (508, 516)
    assert strip_bounds(10, 1) == (10, 11)


def test_session_marks_persist_and_replace(tmp_path, qtbot):
    f = tmp_path / "marks.json"
    s = SessionState(tmp_path, f)
    s.add_mark("zero OPD", 12_000.0)
    s.add_mark("zero OPD", 12_001.0)  # same name replaces
    s.add_mark("", 5.0)  # unnamed gets a default name
    assert [m.position_um for m in s.marks] == [12_001.0, 5.0]
    again = SessionState(tmp_path, f)
    assert [m.name for m in again.marks][0] == "zero OPD"
    again.remove_mark("zero OPD")
    assert len(again.marks) == 1


def test_session_emits_only_on_change(qtbot):
    s = SessionState(__import__("pathlib").Path("."), None)
    with qtbot.waitSignal(s.pixel_changed, timeout=100):
        s.set_pixel((1, 2))
    with qtbot.assertNotEmitted(s.pixel_changed):
        s.set_pixel((1, 2))


def test_trace_window_limits_the_history_for_the_position_plot():
    tr = FringeTracker(window=8, history_s=60.0)
    rng = np.random.default_rng(3)
    for i in range(300):  # 30 s of frames while the stage travels 3 mm
        tr.add_frame(i * 0.1, _frame(i % 3, rng), ROI, (3, 3), 10.0 * i)
    t_all, _, z_all = tr.trace(now_s=29.9)
    t, c, z = tr.trace(now_s=29.9, window_s=5.0)
    assert len(t_all) > 250 and 45 <= len(t) <= 52
    assert t.min() >= -5.0 - 1e-9 and np.ptp(z) < 0.2 * np.ptp(z_all)
    empty = tr.trace(now_s=1000.0, window_s=5.0)
    assert all(a.size == 0 for a in empty)


def test_min_interval_thins_the_trace_but_not_the_input():
    tr = FringeTracker(window=8, min_interval_s=0.01)
    rng = np.random.default_rng(4)
    for i in range(1000):  # 1 kHz frames
        tr.add_frame(i * 1e-3, _frame(i % 5, rng), ROI, (3, 3), 0.0)
    t, c, _ = tr.trace(now_s=1.0)
    assert 90 <= len(t) <= 101  # ~one point per 10 ms
    assert tr.last_value is not None and tr.last_contrast is not None


def test_tracker_is_safe_to_read_while_another_thread_feeds_it():
    import threading

    tr = FringeTracker(window=8, history_s=1.0)
    stop = threading.Event()
    errors: list[Exception] = []

    def feed():
        rng = np.random.default_rng(5)
        i = 0
        while not stop.is_set():
            tr.add_frame(i * 1e-3, _frame(i % 7, rng), ROI, (3, 3), 1.0)
            i += 1

    thread = threading.Thread(target=feed)
    thread.start()
    try:
        for _ in range(200):
            try:
                tr.trace(now_s=1e9, window_s=1.0)
                tr.trace(now_s=0.0)
            except Exception as exc:  # e.g. "deque mutated during iteration"
                errors.append(exc)
    finally:
        stop.set()
        thread.join()
    assert not errors
