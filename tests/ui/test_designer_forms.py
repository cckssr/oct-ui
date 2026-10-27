"""The Designer forms carry the German strings from config.json and open on their own.

Regenerate out-of-date forms with ``oct_ui/pyqt/pyuic.sh``."""

from __future__ import annotations

import pytest

from oct_ui.infrastructure.config import load_config
from oct_ui.pyqt.preview import build_form
from oct_ui.pyqt.sync_texts import PYQT_DIR, synced_text

FORMS = sorted(path.stem for path in PYQT_DIR.glob("*.ui"))


@pytest.mark.parametrize("form", FORMS)
def test_form_texts_match_config(form: str) -> None:
    path = PYQT_DIR / f"{form}.ui"
    assert synced_text(path, load_config()) == path.read_text(encoding="utf-8")


@pytest.mark.parametrize("form", FORMS)
def test_form_opens_without_logic(qtbot, form: str) -> None:
    widget = build_form(form)
    qtbot.addWidget(widget)
    widget.show()
