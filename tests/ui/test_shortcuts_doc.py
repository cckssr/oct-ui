"""``docs/SHORTCUTS.md`` is generated from the config defaults and must not drift from them.

Regenerate with ``.venv/bin/python -m oct_ui.ui.shortcuts > docs/SHORTCUTS.md`` followed by
``prettier --write docs/SHORTCUTS.md``."""

from __future__ import annotations

from pathlib import Path

from oct_ui.infrastructure.config import load_config
from oct_ui.ui.shortcuts import (
    display_text,
    render_markdown,
    shortcut_rows,
)
from oct_ui.ui.tabs import TabRegistry

DOC = Path(__file__).resolve().parents[2] / "docs" / "SHORTCUTS.md"
N_TABS = len(TabRegistry.tabs())


def _table_rows(markdown: str) -> list[tuple[str, ...]]:
    """Cells of all table body rows (prettier pads the columns, so compare the cell texts)."""
    rows = []
    for line in markdown.splitlines():
        if not line.startswith("|"):
            continue
        cells = tuple(c.strip().strip("`") for c in line.strip().strip("|").split("|"))
        if set("".join(cells)) <= set("- :") or cells[0] in ("Funktion",):
            continue  # separator and header rows
        rows.append(cells)
    return rows


def _headings(markdown: str) -> list[str]:
    return [line for line in markdown.splitlines() if line.startswith("#")]


def test_shortcuts_doc_is_in_sync_with_the_config_defaults():
    config = load_config()
    generated = render_markdown(config, N_TABS)
    text = DOC.read_text(encoding="utf-8")
    assert _table_rows(text) == _table_rows(generated)
    assert _headings(text) == _headings(generated)


def test_every_configured_shortcut_appears_in_the_doc():
    config = load_config()
    text = DOC.read_text(encoding="utf-8").replace("`", "")
    entries = config.section("shortcuts")
    assert entries
    for name, sequence in entries.items():
        if name.endswith("_modifier"):
            continue  # a modifier, not a key: shown as part of the rows it modifies
        assert display_text(sequence, mac=True) in text, name
        assert display_text(sequence, mac=False) in text, name
    for name in ("jog_fast_modifier", "jog_fine_modifier", "goto_mark_modifier", "tab_modifier"):
        assert name in entries  # the variants are derived from these, see the rows below
    rows = {r.id: r for r in shortcut_rows(config, N_TABS)}
    assert display_text(rows["jog_step_fast"].keys[0], True) in text  # e.g. ⌥⇧←
    assert display_text(rows["jog_step_fine"].keys[0], False) in text
    assert rows["goto_mark"].text(False) in text and rows["switch_tab"].text(True) in text


def test_every_row_has_a_german_label_and_group_name():
    config = load_config()
    texts = config.section("ui")["shortcuts_dialog"]
    for row in shortcut_rows(config, N_TABS):
        assert texts["row_labels"].get(row.id), row.id
        assert texts["group_names"].get(row.group), row.group


def test_macos_notation():
    assert display_text("Alt+Left", mac=True) == "⌥←"
    assert display_text("Alt+Shift+Up", mac=True) == "⌥⇧↑"
    assert display_text("Ctrl+Return", mac=True) == "⌘↵"
    assert display_text("Esc", mac=True) == "⎋"
    assert display_text("Ctrl+Shift+[", mac=True) == "⇧⌘["
    assert display_text("Alt+Left", mac=False) == "Alt+Left"
    assert display_text("Ctrl+Shift+]", mac=False) == "Ctrl+Shift+]"
