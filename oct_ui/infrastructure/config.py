"""Application configuration: tunables and all (German) user-visible strings from config.json."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from oct_ui.infrastructure.logging import get_logger

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.json"
DEFAULT_PROFILE = "expert"
_log = get_logger("config")


def _merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _merge(base[key], value)
        else:
            base[key] = value
    return base


class AppConfig:
    """Read-only view on the parsed config.json with dotted-path access.

    ``profile`` names the entry of the ``profiles`` section that is active: its ``overrides``
    are already merged into the data, ``hidden_tabs`` / ``hidden_widgets`` are read by the UI.
    """

    def __init__(self, data: dict[str, Any], profile: str = DEFAULT_PROFILE) -> None:
        self._data = data
        self.profile = profile

    @property
    def data(self) -> dict[str, Any]:
        return self._data

    def get(self, path: str, default: Any = None) -> Any:
        """Look up ``"section.key.subkey"``; ``default`` if any part is missing."""
        node: Any = self._data
        for part in path.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def section(self, name: str) -> dict[str, Any]:
        value = self._data.get(name, {})
        return value if isinstance(value, dict) else {}

    def text(self, path: str, **fmt: Any) -> str:
        """German UI string at ``ui.<path>``; falls back to the path itself (visible, not fatal)."""
        value = self.get(f"ui.{path}", path)
        text = value if isinstance(value, str) else path
        return text.format(**fmt) if fmt else text

    def message(self, key: str, **fmt: Any) -> str:
        """Message (status/warning/error) by key from the ``messages`` section."""
        value = self._data.get("messages", {}).get(key, key)
        return value.format(**fmt) if fmt else value

    def with_overrides(self, overrides: dict[str, Any]) -> AppConfig:
        """Copy with a nested dict merged on top (used by tests and ``--simulate`` tweaks)."""
        return AppConfig(_merge(copy.deepcopy(self._data), overrides), self.profile)

    # ---- profiles ------------------------------------------------------------------------
    @property
    def profile_name(self) -> str:
        """German display name of the active profile."""
        return str(self.get(f"profiles.{self.profile}.name", self.profile))

    @property
    def profile_names(self) -> list[str]:
        return list(self.section("profiles"))

    def hidden_tabs(self) -> list[str]:
        """Tab ids the active profile leaves out."""
        return list(self.get(f"profiles.{self.profile}.hidden_tabs", []))

    def hidden_widgets(self) -> dict[str, list[str]]:
        """Designer object names the active profile hides, per root (a panel or a tab id)."""
        value = self.get(f"profiles.{self.profile}.hidden_widgets", {})
        return (
            {root: list(names) for root, names in value.items()} if isinstance(value, dict) else {}
        )


def load_config(
    path: Path | None = None,
    overrides: dict[str, Any] | None = None,
    profile: str | None = None,
) -> AppConfig:
    """Load config.json (UTF-8); a missing or broken file yields an empty config (logged).

    ``profile`` (default: ``application.profile``) selects the entry of ``profiles`` whose
    ``overrides`` are merged over the defaults; ``overrides`` of the caller come last. An unknown
    profile is logged and replaced by the default one.
    """
    cfg_path = path or CONFIG_PATH
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        _log.error("Cannot load %s: %s", cfg_path, exc)
        data = {}
    profiles = data.get("profiles", {})
    name = profile or data.get("application", {}).get("profile", DEFAULT_PROFILE)
    if name not in profiles and name != DEFAULT_PROFILE:
        _log.warning("unknown profile %r, using %r", name, DEFAULT_PROFILE)
        name = DEFAULT_PROFILE
    profile_overrides = profiles.get(name, {}).get("overrides", {})
    if profile_overrides:
        _merge(data, copy.deepcopy(profile_overrides))
    if overrides:
        _merge(data, overrides)
    return AppConfig(data, name)
