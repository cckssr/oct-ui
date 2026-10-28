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


# ---- profiles ----------------------------------------------------------------------------
def test_the_default_profile_is_the_expert_one_and_hides_nothing():
    cfg = load_config()
    assert cfg.profile == "expert" and cfg.profile_name == "Experte"
    assert cfg.hidden_tabs() == [] and cfg.hidden_widgets() == {}
    assert cfg.text("tabs.live") == "Live"
    assert cfg.profile_names == ["expert", "student"]


def test_the_student_profile_merges_its_overrides_over_the_defaults():
    cfg = load_config(profile="student")
    assert cfg.profile == "student" and cfg.profile_name == "Praktikum"
    assert cfg.text("tabs.live") == "Justage"
    assert cfg.text("tabs.a_scan") == "A-Scan"  # not overridden: the default stays
    assert cfg.hidden_tabs() == ["analysis", "calibration"]
    assert "comboMethod" in cfg.hidden_widgets()["scan_panel"]
    assert cfg.get("camera.default_exposure_ms") == 3.0  # untouched sections stay


def test_the_profile_can_come_from_the_application_section(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(
        '{"application": {"profile": "lab"}, "profiles": {"lab": {"name": "Labor",'
        ' "overrides": {"camera": {"default_gain_db": 6.0}}}}}',
        encoding="utf-8",
    )
    cfg = load_config(path)
    assert cfg.profile == "lab" and cfg.get("camera.default_gain_db") == 6.0
    assert load_config(path, profile="expert").profile == "expert"  # explicit argument wins


def test_an_unknown_profile_falls_back_to_the_default(caplog):
    with caplog.at_level(logging.WARNING):
        cfg = load_config(profile="nonsense")
    assert cfg.profile == "expert" and cfg.hidden_tabs() == []
    assert any("nonsense" in r.message for r in caplog.records)


def test_caller_overrides_win_over_the_profile_and_keep_it():
    cfg = load_config(profile="student", overrides={"ui": {"tabs": {"live": "Bild"}}})
    assert cfg.text("tabs.live") == "Bild" and cfg.profile == "student"
    assert cfg.with_overrides({"camera": {"default_gain_db": 3.0}}).profile == "student"


def test_every_profile_text_override_replaces_an_existing_key():
    base = load_config().data["ui"]
    for name in load_config().profile_names:
        overrides = load_config().get(f"profiles.{name}.overrides.ui", {})
        for section, texts in overrides.items():
            for key in texts:
                assert key in base[section], f"{name}: ui.{section}.{key} does not exist"
