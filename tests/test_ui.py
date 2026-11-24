"""Builds every editor screen headlessly (no window) so wrong Flet arguments fail in CI, not at runtime."""
import asyncio
from unittest.mock import MagicMock

import pytest

from cvbuilder import model as M
from cvbuilder import ui


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("SABLJA_DATA_DIR", str(tmp_path))
    page = MagicMock()
    page.services = []
    page.run_task = lambda *a, **k: None
    return ui.App(page)


@pytest.mark.parametrize("tab", ["content", "style"])
@pytest.mark.parametrize("template", [t for t, _ in ui.TEMPLATES])
def test_build_tabs(app, tab, template):
    app.cv.style.template = template
    app.tab = tab
    app.open_sections = {s.id for s in app.cv.sections}
    app.open_items = {i.id for s in app.cv.sections for i in s.items}
    app.open_groups = {"Layout", "Presets", "Colours", "Typography", "Name & header", "Section headings", "Entries",
                       "Skills & languages", "Photo", "Page & extras"}
    app.build()
    assert app.editor.controls


def test_thumbnails_render(app):
    app.tab = "style"
    app.build_editor()
    # build_editor consumes the thumbnail jobs; re-create them to render a few
    app._jobs = []
    app.style_tab()
    jobs = app._jobs
    assert len(jobs) >= len(ui.TEMPLATES) + len(ui.PRESETS)
    asyncio.run(app._fill_thumbs(jobs[:3], app._thumb_token))
    assert all(img.src != ui.TINY_PNG for img, _ in jobs[:3])


def test_undo_redo(app):
    app.cv.profile.name = "A"
    app.changed()
    app._snap = M.cv_to_dict(app.cv)  # what the render loop does after each burst
    app._last_change -= 5  # next edit is a new burst
    app.cv.profile.name = "B"
    app.changed()
    assert app.undo
    app.do_undo()
    assert app.cv.profile.name == "A"
    app.do_redo()
    assert app.cv.profile.name == "B"
