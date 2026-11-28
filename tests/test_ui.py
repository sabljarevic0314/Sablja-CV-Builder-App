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


@pytest.mark.parametrize("tab", ["content", "cover", "style", "tips"])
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


def test_donate_dialog_and_preview_modes(app):
    app.build()
    app.open_donate()
    assert app.page.show_dialog.called
    for mode in ("cover", "combined", "cv"):
        app.set_preview_mode(mode)
        assert app.preview_mode == mode


def test_audit_quick_fixes(app):
    app.cv.style.text_color = "#CCCCCC"
    app.cv.style.page_bg = "#FFFFFF"
    app._apply_fix("fix_contrast")
    assert app.cv.style.text_color == "#1A1A1A"
    app._apply_fix("fit_1")
    assert app.cv.style.fit_pages == 1
    app._apply_fix("open_cover")
    assert app.tab == "cover"


def test_unknown_language_does_not_crash(app):
    app.cv.style.language = "zz"
    app.open_sections = {s.id for s in app.cv.sections}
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
