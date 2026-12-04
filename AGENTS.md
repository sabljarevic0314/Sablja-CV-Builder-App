# Sablja CV Builder — Agent Instructions

## Token, Output & Git Rules
- **Replies:** after code work, 1–3 lines (changed files, check result, bug/blocker); no tool narration or diffs. Questions get a direct, complete answer.
- **Read narrowly:** `cvbuilder/ui.py` and `cvbuilder/render.py` (~65 KB each) are never read whole—grep the `def`/class/layout name and read ±60 lines. Never open `data/`, `build/`, `dist/`, `assets/`, `.venv/` or `tools/icon_preview.png`. `README.md` is for end users.
- **Quiet commands:** cap output (`| Select-Object -Last 20`). Don't re-read a file just edited. No subagents unless asked.
- **Fast quiet verification:** Run `.venv\Scripts\python -m pytest -q --tb=short tests` after edits. Never test via Flet web mode (`flet-web` is not shipped). **Never** run `.\build.ps1` unless explicitly asked.
- **1-Turn Visual PDF Self-Check:** When modifying PDF layouts/spacing/headers in `render.py`, render a sample CV to PDF + PNG via `pypdfium2` in a temp path and inspect the PNG with the Read tool before replying so text overlaps/clipping are caught on try #1.
- **Git:** Commit with the configured git author; never change it. Always ask before committing or releasing.

## Architecture Map (Python 3.14 + Flet 1.1.2 + ReportLab + pypdfium2)
- `main.py` — Entry point (`SABLJA_DATA_DIR` overrides `%LOCALAPPDATA%\Sablja CV Builder`)
- `cvbuilder/__init__.py` — `__version__` (single source of truth read by `build.ps1`)
- `cvbuilder/model.py` — Data dataclasses (`Style`, CV sections, Cover Letter, Undo/Redo state) + JSON persistence
- `cvbuilder/presets.py` — 22 one-click presets, 18 palettes, starter templates, 7 languages (EN/HR/DE/FR/ES/IT/PT)
- `cvbuilder/tips.py` — CV writing tips
- `cvbuilder/render.py` — ReportLab PDF engine (`build()`): 10 CV layouts, standalone/combined Cover Letter, multi-page & auto-fit (1–3 pages), photo cropping
- `cvbuilder/ui.py` — Flet desktop UI: live `pypdfium2` preview, visual layout gallery, `style_tab`, CV readiness audit + 1-click fixes, light/night mode
- `tests/test_cv.py`, `tests/test_ui.py` — PDF rendering & UI unit tests

## Extension & Flet 1.1.2 Rules
- **Adding a style option:** Add field + default on `Style` (`model.py`) -> add control in `style_tab` (`ui.py`) -> apply in `render.py` (`build()`).
- **Flet 1.1.2 gotchas:** Pass image bytes to `ft.Image(src=...)`; never put `expand=True` inside `Row(wrap=True)`; pass `async def` handlers directly or via `page.run_task` (never bare `lambda e: self._async_fn(arg)`).

## On-Demand Task Guide
- Packaging `SabljaCVBuilder.exe` & `SabljaCVBuilder-Setup.exe` -> `.agents/skills/release/SKILL.md`
