"""Start / end / depth / direction in the scan panel: the sweep runs from Start to End, and the
direction follows from which of the two is lower."""

from __future__ import annotations

import pytest

from oct_ui.core.models import CorrelationMethod, ScanDirection, ScanMode, ScanSettings
from oct_ui.ui.widgets.scan_panel import ScanInputs


def _panel(window):
    return window.ui.scanPanel, window.ui.scanPanel.ui


def test_end_below_start_is_a_backward_sweep_from_start_to_end(window):
    panel, ui = _panel(window)
    ui.spinStart.setValue(12_020.0)
    ui.spinEnd.setValue(12_000.0)
    s = window.context.scan.settings()
    assert s.direction is ScanDirection.BACKWARD
    assert (s.start_um, s.end_um) == (12_000.0, 12_020.0)  # lower / upper bound
    assert (s.sweep_start_um, s.sweep_end_um) == (12_020.0, 12_000.0)
    assert ui.valueDirection.text() == "Rückwärts (−)"
    window.context.session.set_pixel((640, 512))
    assert not window.context.scan.plan.errors  # a backward sweep is a valid range


def test_end_above_start_is_forward(window):
    _, ui = _panel(window)
    ui.spinStart.setValue(12_000.0)
    ui.spinEnd.setValue(12_020.0)
    s = window.context.scan.settings()
    assert s.direction is ScanDirection.FORWARD
    assert (s.sweep_start_um, s.sweep_end_um) == (12_000.0, 12_020.0)
    assert ui.valueDirection.text() == "Vorwärts (+)"


def test_depth_is_relative_to_the_start_and_signed(window):
    _, ui = _panel(window)
    ui.spinStart.setValue(12_000.0)
    ui.comboEndMode.setCurrentIndex(ui.comboEndMode.findData("depth"))
    ui.spinEnd.setValue(20.0)
    s = window.context.scan.settings()
    assert s.direction is ScanDirection.FORWARD and s.end_um == 12_020.0
    ui.spinEnd.setValue(-20.0)  # backward: the sweep ends 20 um below the start
    s = window.context.scan.settings()
    assert s.direction is ScanDirection.BACKWARD
    assert (s.start_um, s.end_um) == (11_980.0, 12_000.0)
    assert (s.sweep_start_um, s.sweep_end_um) == (12_000.0, 11_980.0)
    assert ui.valueDirection.text() == "Rückwärts (−)"


def test_switching_between_end_and_depth_keeps_a_backward_sweep(window):
    _, ui = _panel(window)
    ui.spinStart.setValue(12_000.0)
    ui.spinEnd.setValue(11_950.0)
    ui.comboEndMode.setCurrentIndex(ui.comboEndMode.findData("depth"))
    assert ui.spinEnd.value() == pytest.approx(-50.0)  # not clipped to 0
    ui.comboEndMode.setCurrentIndex(ui.comboEndMode.findData("end"))
    assert ui.spinEnd.value() == pytest.approx(11_950.0)
    assert window.context.scan.settings().direction is ScanDirection.BACKWARD


def test_a_loaded_backward_preset_shows_start_above_end(window):
    panel, ui = _panel(window)
    settings = ScanSettings(
        mode=ScanMode.A_SCAN,
        method=CorrelationMethod.TIMESTAMP,
        start_um=11_900.0,
        end_um=12_100.0,
        step_nm=87.45,
        exposure_ms=1.0,
        direction=ScanDirection.BACKWARD,
    )
    inputs = ScanInputs(
        mode=settings.mode,
        method=settings.method,
        start_um=settings.sweep_start_um,
        end_um=settings.sweep_end_um,
        step_nm=settings.step_nm,
        exposure_ms=settings.exposure_ms,
        wavelength_nm=600.0,
        prerun_um=5.0,
        save_raw=False,
        envelope=window.context.scan.processing.envelope_method,
    )
    panel.set_inputs(inputs)
    assert (ui.spinStart.value(), ui.spinEnd.value()) == (12_100.0, 11_900.0)
    assert window.context.scan.settings().direction is ScanDirection.BACKWARD
    assert ui.valueDirection.text() == "Rückwärts (−)"


def test_sweep_helpers_in_the_core():
    assert ScanSettings.bounds_for_sweep(10.0, 20.0) == (10.0, 20.0, ScanDirection.FORWARD)
    assert ScanSettings.bounds_for_sweep(20.0, 10.0) == (10.0, 20.0, ScanDirection.BACKWARD)
    assert ScanSettings.bounds_for_sweep(5.0, 5.0)[2] is ScanDirection.FORWARD
