from __future__ import annotations

import logging

from oct_ui.core.scan_planning import MESSAGE_KEYS
from oct_ui.infrastructure.config import load_config
from oct_ui.infrastructure.logging import get_logger, setup_logging


def test_defaults_from_config_json():
    cfg = load_config()
    assert cfg.get("camera.default_exposure_ms") == 3.0
    assert cfg.get("stage.default_velocity_um_s") == 1000.0
    assert cfg.get("stage.jog_step_um") == 50.0
    assert cfg.get("camera.display_rate_hz") == 25.0
    assert cfg.get("does.not.exist", 42) == 42


def test_ui_strings_are_german():
    cfg = load_config()
    assert cfg.text("main_window.actionConnect") == "Verbinden"
    assert cfg.text("stage_panel.state_unhomed") == "Referenzfahrt erforderlich"
    assert cfg.text("missing.key") == "missing.key"  # visible fallback, never an exception
    assert "µm" in cfg.text("stage_panel.position_format", v=1.0)


def test_all_core_message_keys_have_german_text():
    cfg = load_config()
    for key in MESSAGE_KEYS:
        assert cfg.message(key) != key, key


def test_overrides_merge_nested():
    cfg = load_config().with_overrides({"simulation": {"home_duration_s": 0.1}})
    assert cfg.get("simulation.home_duration_s") == 0.1
    assert cfg.get("simulation.ripple_rel") == 0.02  # untouched sibling


def test_broken_file_yields_empty_config(tmp_path):
    bad = tmp_path / "config.json"
    bad.write_text("{not json", encoding="utf-8")
    assert load_config(bad).data == {}


def test_message_formatting():
    cfg = load_config()
    assert "5.00" in cfg.message("auto_exposure_done", exposure=5.0)


def test_logging_writes_file(tmp_path):
    log_file = setup_logging("debug", log_dir=tmp_path, console=False)
    get_logger("test").info("hello file log")
    for h in logging.getLogger("oct_ui").handlers:
        h.flush()
    assert log_file is not None and "hello file log" in log_file.read_text(encoding="utf-8")
    setup_logging("info", log_dir=tmp_path, console=False)
