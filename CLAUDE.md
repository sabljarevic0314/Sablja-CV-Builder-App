# Sablja CV Builder
Python 3.14 + Flet 1.1.2 desktop app; PDF via ReportLab; preview via pypdfium2. See README.md.
- `cvbuilder/model.py` data + JSON store; `render.py` PDF engine (layouts = `build()`); `presets.py`; `ui.py` Flet UI.
- New style option = field in `Style` + control in `ui.style_tab` + use in `render.py`.
- Tests: `.venv/Scripts/python -m pytest -q tests`. Don't test via Flet web mode in the shipped deps (flet-web not required).
