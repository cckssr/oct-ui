"""Scan panel, scan flow and result tabs against the simulation."""

from __future__ import annotations

from pathlib import Path

import h5py
import numpy as np
import pytest
from ui_helpers import home

from oct_ui.core.models import CorrelationMethod, EnvelopeMethod, ScanMode
from oct_ui.infrastructure.config import load_config
from oct_ui.infrastructure.storage import read_measurement
from oct_ui.ui.shortcuts import native_text

SURFACE_UM = 12_000.0
SCAN_SIM = {
    "simulation": {"home_duration_s": 0.15, "accel_um_s2": 1e6},
    "stage": {"max_velocity_um_s": 100_000.0},
    "scan": {"positioning_velocity_um_s": 100_000.0},
}


@pytest.fixture
def config():
    return load_config(overrides=SCAN_SIM)


@pytest.fixture
def ready(qtbot, connected, tmp_path):
    """Connected, homed, pixel (640, 512) picked, data folder in tmp_path."""
    ctx = connected.context
    ctx.session.set_data_dir(tmp_path)
    home(qtbot, ctx)
    ctx.session.set_pixel((640, 512))
    ctx.stage.worker.set_velocity(100_000.0)
    return connected


def set_range(panel, start=11_995.0, end=12_005.0, prerun=4.0, exposure=0.5):
    ui = panel.ui
    ui.spinStart.setValue(start)
    ui.spinEnd.setValue(end)
    ui.spinPrerun.setValue(prerun)
    ui.spinExposure.setValue(exposure)


def run_scan(qtbot, window, timeout=40_000):
    ctx = window.context
    with qtbot.waitSignal(ctx.scan.scan_finished, timeout=timeout) as blocker:
        window.ui.scanPanel.ui.buttonStart.click()
    return blocker.args[0]


# ---- panel ------------------------------------------------------------------------------
def test_scan_panel_has_german_strings_and_defaults(window):
    ui = window.ui.scanPanel.ui
    assert window.ui.dockScan.windowTitle() == "Scan-Einrichtung"
    assert window.ui.scanPanel.title() == "Scan"
    assert [ui.comboMode.itemText(i) for i in range(ui.comboMode.count())] == ["A-Scan", "B-Scan"]
    assert [ui.comboMethod.itemText(i) for i in range(ui.comboMethod.count())] == [
        "Zeitstempel",
        "Hardware-Trigger",
        "Nominal",
    ]
    assert ui.buttonStartFromStage.text() == "Aktuelle Position übernehmen"
    assert ui.buttonStart.text() == "Start" and ui.buttonAbort.text() == "Abbrechen"
    assert ui.buttonTriggerTest.text() == "Trigger-Test"
    assert ui.spinStep.value() == pytest.approx(87.45)
    assert not ui.buttonAbort.isEnabled()


def test_start_is_disabled_with_a_reason_at_every_stage(qtbot, window, tmp_path):
    ctx, ui = window.context, window.ui.scanPanel.ui
    assert not ui.buttonStart.isEnabled()
    assert "verbunden" in ui.buttonStart.toolTip()
    assert ui.valueStatus.text().startswith("Start nicht möglich")
    with qtbot.waitSignal(ctx.camera.frame_ready, timeout=10_000):
        window.ui.actionConnect.trigger()
    qtbot.waitUntil(lambda: ctx.stage.status is not None, timeout=5000)
    assert "Referenzfahrt" in ui.buttonStart.toolTip()
    home(qtbot, ctx)
    assert "Pixel" in ui.buttonStart.toolTip()  # A-scan without a picked pixel
    ctx.session.set_pixel((640, 512))
    set_range(window.ui.scanPanel, 11_995.0, 12_005.0)
    assert ui.buttonStart.isEnabled()
    assert ui.buttonStart.toolTip() == f"{ui.buttonStart.text()} ({native_text('Ctrl+Return')})"
    assert ui.valueStatus.text() == "Bereit"
    ui.comboMode.setCurrentIndex(1)  # B-scan: the strip line of the live view is the source
    qtbot.waitUntil(lambda: ctx.session.strip_center is not None, timeout=3000)
    assert ui.buttonStart.isEnabled()
    assert "Streifen horizontal" in ui.valueSource.text()


def test_plan_summary_follows_the_inputs(qtbot, ready):
    panel = ready.ui.scanPanel
    ctx, ui = ready.context, panel.ui
    set_range(panel, 11_995.0, 12_005.0)
    plan = ctx.scan.plan
    assert plan.ok and ui.valuePlanFrames.text() == str(plan.n_frames)
    assert ui.valuePlanVelocity.text() == f"{plan.velocity_um_s:.1f} µm/s"
    assert ui.valuePlanFps.text().endswith("fps") and "s" in ui.valuePlanDuration.text()
    assert ui.valuePlanPhase.text().startswith("105°")  # 87.45 nm at 600 nm
    assert "MB" in ui.valuePlanSize.text() and "Rohbilder" not in ui.valuePlanSize.text()
    ui.checkSaveRaw.setChecked(True)
    assert "Rohbilder" in ui.valuePlanSize.text()
    ui.checkSaveRaw.setChecked(False)
    # hardware trigger: whole encoder counts
    ui.comboMethod.setCurrentIndex(ui.comboMethod.findData("hw_trigger"))
    ui.spinStep.setValue(100.0)
    assert ctx.scan.plan.trigger.step_counts == 3
    assert "3 Encoder-Schritte = 87.45 nm" in ui.valueStepInfo.text()
    # warning (undersampled) is shown but does not block
    ui.comboMethod.setCurrentIndex(ui.comboMethod.findData("timestamp"))
    ui.spinStep.setValue(400.0)
    assert "unterabgetastet" in ui.valueMessages.text()
    assert ui.buttonStart.isEnabled()
    # error blocks and says why
    ui.spinEnd.setValue(ui.spinStart.value())
    assert not ui.buttonStart.isEnabled()
    assert "nicht dieselbe Position" in ui.valueMessages.text()
    assert "nicht dieselbe Position" in ui.buttonStart.toolTip()


def test_depth_mode_and_current_position(qtbot, ready):
    ctx, ui = ready.context, ready.ui.scanPanel.ui
    ui.spinStart.setValue(11_990.0)
    ui.spinEnd.setValue(12_010.0)
    ui.comboEndMode.setCurrentIndex(ui.comboEndMode.findData("depth"))
    assert ui.spinEnd.value() == pytest.approx(20.0)  # same end, expressed as depth
    ui.spinEnd.setValue(30.0)
    assert ctx.scan.plan.settings.end_um == pytest.approx(12_020.0)
    ctx.stage.move_to(5_000.0)
    qtbot.waitUntil(
        lambda: (
            ctx.stage.status.position_um == pytest.approx(5_000.0, abs=0.05)
            and not ctx.stage.status.is_moving
        ),
        timeout=5000,
    )
    ui.buttonStartFromStage.click()
    assert ui.spinStart.value() == pytest.approx(5_000.0, abs=0.05)


# ---- scans -------------------------------------------------------------------------------
def test_a_scan_in_simulation_appears_in_the_a_scan_tab(qtbot, ready, tmp_path):
    win, ctx = ready, ready.context
    panel, ui = win.ui.scanPanel, win.ui.scanPanel.ui
    set_range(panel)
    states = []
    ctx.scan.state_changed.connect(states.append)
    ui.buttonStart.click()
    # manual controls are locked, only Abbrechen and Stopp work
    assert ctx.scan.state == "scanning" and ui.buttonAbort.isEnabled()
    assert not ui.buttonStart.isEnabled() and not ui.spinStart.isEnabled()
    assert not win.ui.cameraPanel.ui.spinExposure.isEnabled()
    assert not win.ui.stagePanel.ui.buttonGoTo.isEnabled()
    assert not win.ui.stagePanel.ui.buttonHome.isEnabled()
    assert win.ui.stagePanel.ui.buttonStop.isEnabled()
    qtbot.waitUntil(lambda: ctx.scan.state == "idle", timeout=40_000)
    assert states == ["scanning", "idle"]
    m = ctx.scan.last_measurement
    assert m is not None and not m.aborted
    # result shown automatically
    tab = win.tabs["a_scan"]
    assert win.ui.tabWidget.currentWidget() is tab
    assert tab.measurement is m
    env_curve = tab.view.ui.ascanPlot.curves[1]
    xs, ys = env_curve.getData()
    assert len(xs) > 50 and np.nanmax(ys) > 20
    assert xs[np.argmax(ys)] == pytest.approx(SURFACE_UM - 11_995.0, abs=0.6)  # relative to start
    assert tab.view.ui.tablePeaks.rowCount() >= 1
    assert abs(float(tab.view.ui.tablePeaks.item(0, 0).text()) - 5.0) < 0.6
    assert 0.8 < float(tab.view.ui.tablePeaks.item(0, 2).text()) < 2.5  # FWHM = coherence length
    assert "Zeitstempel" in tab.view.ui.valueQualityMethod.text()
    assert tab.view.ui.valueQualityMissed.text() == "0"
    assert "nm" in tab.view.ui.valueQualityResidual.text()
    assert tab.view.ui.valueMarker1.text().endswith("µm")
    # file written and readable
    files = list(tmp_path.glob("*_a_scan_timestamp.h5"))
    assert len(files) == 1 and Path(m.path) == files[0]
    r = read_measurement(files[0])
    assert r.z_um is not None and r.settings.pixel == (640, 512)
    # controls unlocked, live view back to the full sensor
    assert ui.buttonStart.isEnabled() and not ui.buttonAbort.isEnabled()
    assert win.ui.cameraPanel.ui.spinExposure.isEnabled()
    assert win.ui.stagePanel.ui.buttonGoTo.isEnabled()
    qtbot.waitUntil(lambda: ctx.camera.settings.roi.width == 1280, timeout=5000)


def test_a_scan_tab_calculators_and_zero_selection(qtbot, ready):
    from tests.synthetic_measurement import make_measurement

    win = ready
    tab = win.tabs["a_scan"]
    m = make_measurement(peaks_um=(12_000.0, 12_263.5), span_um=290.0)
    tab.set_measurement(m)
    ui = tab.view.ui
    assert ui.tablePeaks.rowCount() == 2
    rel = [float(ui.tablePeaks.item(r, 0).text()) for r in range(2)]
    assert rel[1] - rel[0] == pytest.approx(263.5, abs=0.3)
    # markers sit on the two peaks: Δz and the geometric thickness with n_G = 1.55
    assert float(ui.valueDelta12.text().split()[0]) == pytest.approx(263.5, abs=0.3)
    ui.spinGroupIndex.setValue(1.55)
    assert float(ui.valueGeometric.text().split()[0]) == pytest.approx(170.0, abs=0.3)
    # group index calculator, Eq. 66 and 67
    ui.buttonFromMarkers.click()
    ui.spinMechanical.setValue(170.0)
    assert float(ui.valueNg66.text().replace(",", ".")) == pytest.approx(1.55, abs=0.003)
    ui.spinOuter.setValue(300.0)
    ui.spinAir.setValue(263.5 - 170.0 + 0.0)
    assert ui.valueNg67.text() != "–"
    ui.buttonApplyIndex.click()
    assert ui.spinGroupIndex.value() == pytest.approx(1.55, abs=0.003)
    # wavelength from the fringe count: lambda = 2 x / N
    ui.spinFringes.setValue(2 * 263.5 / 0.6)
    assert float(ui.valueWavelength.text().split()[0]) == pytest.approx(600.0, abs=1.0)
    # third marker
    ui.checkMarker3.setChecked(True)
    assert ui.ascanPlot.marker_position(2) is not None and ui.valueMarker3.text() != "–"
    # spectrum: centroid near 600 nm, measured coherence length near the simulated 1.5 um
    assert float(ui.valueCentroid.text().split()[0]) == pytest.approx(600.0, abs=25.0)
    assert 0.8 < float(ui.valueLcMeasured.text().split()[0]) < 2.5
    # zero selection: first peak -> markers keep their absolute position
    before = ui.ascanPlot.marker_position(0) + 11_996.0
    ui.comboZero.setCurrentIndex(ui.comboZero.findData("first_peak"))
    assert float(ui.tablePeaks.item(0, 0).text()) == pytest.approx(0.0, abs=1e-6)
    assert ui.ascanPlot.marker_position(0) + 12_000.0 == pytest.approx(before, abs=0.3)
    # log display swaps the signal for the envelope in dB
    ui.checkLog.setChecked(True)
    assert not ui.ascanPlot.curves[0].isVisible()
    # CSV export
    out = tab.export_csv(Path(win.context.session.data_dir) / "a.csv")
    assert out.read_text(encoding="utf-8").splitlines()[-1].count(",") == 2


def test_a_scan_zero_can_be_a_stage_mark(qtbot, ready):
    from tests.synthetic_measurement import make_measurement

    win = ready
    win.context.session.add_mark("Glas oben", 12_000.0)
    tab = win.tabs["a_scan"]
    index = tab.view.ui.comboZero.findText("Marke: Glas oben")
    assert index >= 0
    tab.set_measurement(make_measurement())
    tab.view.ui.comboZero.setCurrentIndex(index)
    assert float(tab.view.ui.tablePeaks.item(0, 0).text()) == pytest.approx(0.0, abs=0.4)


def test_abort_leaves_aborted_file_and_unlocks_controls(qtbot, ready, tmp_path):
    win, ctx = ready, ready.context
    panel = win.ui.scanPanel
    set_range(panel, 11_900.0, 12_100.0)
    seen = []
    ctx.scan.progress.connect(lambda f, n, p, phase: seen.append((f, n, phase)))
    messages = []
    ctx.scan.message.connect(lambda lvl, txt: messages.append((lvl, txt)))
    panel.ui.buttonStart.click()
    qtbot.waitUntil(lambda: any(s[2] == "scanning" and s[1] > 100 for s in seen), timeout=20_000)
    with qtbot.waitSignal(ctx.scan.scan_finished, timeout=20_000) as blocker:
        panel.ui.buttonAbort.click()
    m = blocker.args[0]
    assert m.aborted and m.z_um is None
    assert ctx.scan.state == "idle" and panel.ui.buttonStart.isEnabled()
    assert any(lvl == "warning" and "abgebrochen" in txt for lvl, txt in messages)
    with h5py.File(m.path, "r") as f:
        assert bool(f.attrs["aborted"]) and len(f["signal/pixel"]) > 100
    assert read_measurement(m.path).aborted
    assert win.ui.tabWidget.currentWidget() is win.tabs["live"]  # no result to show


def test_stop_button_during_scan_aborts_it(qtbot, ready):
    win, ctx = ready, ready.context
    set_range(win.ui.scanPanel, 11_900.0, 12_100.0)
    win.ui.scanPanel.ui.buttonStart.click()
    qtbot.waitUntil(lambda: ctx.scan.state == "scanning", timeout=3000)
    with qtbot.waitSignal(ctx.scan.scan_finished, timeout=20_000) as blocker:
        win.ui.stagePanel.ui.buttonStop.click()
    assert blocker.args[0].aborted


def test_b_scan_in_simulation_appears_in_the_b_scan_tab(qtbot, ready, tmp_path):
    win, ctx = ready, ready.context
    panel = win.ui.scanPanel
    panel.ui.comboMode.setCurrentIndex(1)
    qtbot.waitUntil(lambda: ctx.session.strip_center is not None, timeout=3000)
    set_range(panel)
    m = run_scan(qtbot, win)
    assert m.settings.mode is ScanMode.B_SCAN
    tab = win.tabs["b_scan"]
    assert win.ui.tabWidget.currentWidget() is tab and tab.measurement is m
    view = tab.ui.bscanView
    image = view.image_item.image
    assert image is not None and image.shape[1] == 1280 and image.shape[0] > 50
    rect = view.image_item.sceneBoundingRect()
    assert rect.width() > 0
    # physical axes: x in sensor pixels, z in um around the surface
    assert tab.ui.valueInfo.text().startswith("Zeitstempel")
    z_rows = np.argmax(image, axis=0)
    assert image.shape[0] > z_rows.max() > 0
    # column profile follows a click and shows the A-scan of that column
    view.select_column(300)
    assert view.column == 300
    xs, ys = view._profile_curve.getData()
    assert len(xs) == image.shape[0]
    np.testing.assert_allclose(ys, image[:, 300])
    assert "300" in view._profile.titleLabel.text
    # markers with Δz readout
    assert "Δz" in tab.ui.valueMarkers.text()
    # exports
    d = Path(ctx.session.data_dir)
    assert tab.export_png(d / "b.png").stat().st_size > 100
    assert tab.export_tiff(d / "b.tif").stat().st_size > 1000
    assert tab.export_ome(d / "b.ome.tif").stat().st_size > 1000
    tab.ui.checkLog.setChecked(True)
    assert view.levels()[1] - view.levels()[0] == pytest.approx(60.0, abs=1.0)
    tab.ui.checkLog.setChecked(False)


def test_hw_trigger_scan_and_trigger_test_from_the_panel(qtbot, ready, tmp_path):
    win, ctx = ready, ready.context
    panel = win.ui.scanPanel
    # trigger test
    assert panel.ui.buttonTriggerTest.isEnabled()
    with qtbot.waitSignal(ctx.scan.trigger_test_finished, timeout=30_000) as blocker:
        panel.ui.buttonTriggerTest.click()
    assert blocker.args[0].ok
    assert "50 von 50 Pulsen" in panel.ui.valueTriggerTest.text()
    assert panel.ui.buttonStart.isEnabled()
    # hardware-trigger A-scan
    panel.ui.comboMethod.setCurrentIndex(panel.ui.comboMethod.findData("hw_trigger"))
    set_range(panel)
    m = run_scan(qtbot, win)
    assert m.settings.method is CorrelationMethod.HW_TRIGGER and m.quality.n_missed == 0
    assert list(tmp_path.glob("*_a_scan_hw_trigger.h5"))
    assert win.tabs["a_scan"].measurement is m


def test_scan_failure_is_reported_in_german(qtbot, ready):
    win, ctx = ready, ready.context
    set_range(win.ui.scanPanel)
    messages = []
    ctx.scan.message.connect(lambda lvl, txt: messages.append((lvl, txt)))
    original = ctx.camera.worker.apply_settings

    def failing(settings):
        raise RuntimeError("Kamera hakt")

    ctx.camera.worker.apply_settings = failing
    try:
        win.ui.scanPanel.ui.buttonStart.click()
        qtbot.waitUntil(lambda: ctx.scan.state == "idle", timeout=20_000)
    finally:
        ctx.camera.worker.apply_settings = original
    assert any(lvl == "error" and "Scan fehlgeschlagen: Kamera hakt" in t for lvl, t in messages)
    assert win.ui.scanPanel.ui.buttonStart.isEnabled()


# ---- Auswertung -------------------------------------------------------------------------
def test_analysis_tab_opens_file_reprocesses_and_exports(qtbot, window, tmp_path):
    from tests.synthetic_measurement import make_measurement, write_measurement_file

    m = make_measurement(peaks_um=(12_000.0,))
    path = tmp_path / "m.h5"
    write_measurement_file(path, m)
    tab = window.tabs["analysis"]
    assert window.ui.tabWidget.tabText(3) == "Auswertung"
    assert not tab.ui.buttonRecompute.isEnabled()
    assert tab.open_file(path)
    ui = tab.ui
    assert "m.h5" in ui.valueFile.text() and "A-Scan" in ui.textInfo.toPlainText()
    assert ui.stackedResult.currentIndex() == 1
    # only methods the recorded data allow are selectable
    enabled = [
        ui.comboCorrelation.itemData(i)
        for i in range(ui.comboCorrelation.count())
        if ui.comboCorrelation.model().item(i).isEnabled()
    ]
    assert enabled == ["timestamp", "nominal"]
    assert ui.comboCorrelation.currentData() == "timestamp"
    # reprocess with another correlation + envelope method
    ui.comboCorrelation.setCurrentIndex(ui.comboCorrelation.findData("nominal"))
    ui.comboEnvelope.setCurrentIndex(ui.comboEnvelope.findData("hilbert"))
    new = tab.recompute()
    assert new.method_used is CorrelationMethod.NOMINAL
    assert new.processing.envelope_method is EnvelopeMethod.HILBERT
    assert "Nominal" in ui.textInfo.toPlainText() and "Hilbert" in ui.textInfo.toPlainText()
    # save back, raw data untouched
    assert tab.save_result()
    r = read_measurement(path)
    assert r.method_used is CorrelationMethod.NOMINAL
    np.testing.assert_array_equal(r.host_time_ns, m.host_time_ns)
    # exports; wrong mode is refused with a German message
    assert tab.export("csv", tmp_path / "x.csv").exists()
    with pytest.raises(ValueError, match="Messmodus"):
        tab.export("png", tmp_path / "x.png")


def test_analysis_tab_has_the_a_scan_measurement_tools(qtbot, window, tmp_path):
    from tests.synthetic_measurement import make_measurement, write_measurement_file

    m = make_measurement(peaks_um=(12_000.0, 12_263.5), span_um=290.0)
    path = tmp_path / "two_peaks.h5"
    write_measurement_file(path, m)
    tab = window.tabs["analysis"]
    view = tab.ui.ascanView
    assert tab.open_file(path)
    assert tab.ui.stackedResult.currentWidget() is tab.ui.pageAScan
    assert tab.ui.tabsSide.isTabVisible(1)  # the tools tab next to the file controls
    # markers sit on the two peaks and give their distance; peaks and spectrum are filled
    plot = view.ui.ascanPlot
    z1, z2 = plot.marker_position(0), plot.marker_position(1)
    assert z1 is not None and z2 is not None
    assert abs(abs(z2 - z1) - 263.5) < 0.5
    assert view.ui.valueDelta12.text() != "–"
    assert view.ui.tablePeaks.rowCount() >= 2
    assert view.ui.valueCentroid.text() != "–"
    # a dragged marker updates the read-out
    plot.set_marker(1, z1 + 3.0)
    plot.markers_changed.emit()
    assert view.ui.valueDelta12.text() == "3.00 µm"
    # re-evaluating the same file keeps the markers where the user put them
    tab.ui.comboEnvelope.setCurrentIndex(tab.ui.comboEnvelope.findData("hilbert"))
    tab.recompute()
    assert plot.marker_position(0) == pytest.approx(z1)
    assert plot.marker_position(1) == pytest.approx(z1 + 3.0)
    # the A-scan tab keeps its own, independent view
    assert window.tabs["a_scan"].view is not view


def test_analysis_tab_shows_b_scan_and_handles_broken_files(qtbot, window, tmp_path):
    from tests.synthetic_measurement import make_measurement, write_measurement_file

    m = make_measurement(ScanMode.B_SCAN)
    path = tmp_path / "b.h5"
    write_measurement_file(path, m)
    tab = window.tabs["analysis"]
    messages = []
    window.context.session.message.connect(lambda lvl, txt: messages.append((lvl, txt)))
    assert tab.open_file(path) and tab.ui.stackedResult.currentIndex() == 2
    # the thickness between the markers M1 and M2 is shown as in the B-scan tab
    z1, z2 = tab.ui.bscanView.marker_positions()
    assert f"Δz = {abs(z2 - z1):.2f} µm" in tab.ui.valueMarkers.text()
    tab.ui.bscanView._markers[1].setPos(z2 + 5.0)
    assert f"Δz = {abs(z2 + 5.0 - z1):.2f} µm" in tab.ui.valueMarkers.text()
    assert tab.export("png", tmp_path / "b.png").exists()
    assert tab.export("tiff", tmp_path / "b.tif").exists()
    assert tab.export("ome", tmp_path / "b.ome.tif").exists()
    with pytest.raises(ValueError):
        tab.export("csv", tmp_path / "b.csv")
    bad = tmp_path / "bad.h5"
    bad.write_bytes(b"not an hdf5 file")
    assert not tab.open_file(bad)
    assert any(lvl == "error" and "Datei konnte nicht gelesen werden" in t for lvl, t in messages)


def test_open_in_analysis_button_switches_tab(qtbot, window):
    from tests.synthetic_measurement import make_measurement

    m = make_measurement()
    window.tabs["a_scan"].set_measurement(m)
    window.tabs["a_scan"].ui.buttonOpenAnalysis.click()
    assert window.ui.tabWidget.currentWidget() is window.tabs["analysis"]
    assert window.tabs["analysis"].measurement is m


def test_preset_round_trip_through_the_toolbar_actions(qtbot, window, tmp_path):
    ui = window.ui.scanPanel.ui
    window.context.session.set_pixel((100, 200))
    ui.comboMode.setCurrentIndex(0)
    ui.comboMethod.setCurrentIndex(ui.comboMethod.findData("hw_trigger"))
    ui.spinStart.setValue(2000.0)
    ui.spinEnd.setValue(2040.0)
    ui.spinStep.setValue(58.3)
    ui.spinExposure.setValue(0.8)
    ui.comboEnvelope.setCurrentIndex(ui.comboEnvelope.findData("hilbert"))
    ui.checkSaveRaw.setChecked(True)
    path = tmp_path / "preset.json"
    assert window.save_preset(path)
    assert '"hw_trigger"' in path.read_text(encoding="utf-8")
    # change everything, then load
    ui.comboMethod.setCurrentIndex(ui.comboMethod.findData("nominal"))
    ui.spinStart.setValue(10.0)
    ui.checkSaveRaw.setChecked(False)
    window.context.session.set_pixel((5, 5))
    assert window.load_preset(path)
    assert ui.comboMethod.currentData() == "hw_trigger" and ui.spinStart.value() == 2000.0
    assert ui.spinEnd.value() == 2040.0 and ui.checkSaveRaw.isChecked()
    assert ui.comboEnvelope.currentData() == "hilbert"
    assert window.context.session.pixel == (100, 200)
    assert window.context.scan.plan.settings.method is CorrelationMethod.HW_TRIGGER
    bad = tmp_path / "bad.json"
    bad.write_text("{}", encoding="utf-8")
    assert not window.load_preset(bad)
