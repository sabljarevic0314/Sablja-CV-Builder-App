# Sablja CV Builder

[![Support on Ko-fi](https://img.shields.io/badge/Support%20on-Ko--fi-FF5E5B?logo=ko-fi&logoColor=white)](https://ko-fi.com/sabljarevic)

Windows desktop app (Python 3.14 + Flet 1.1, same stack as Sablja Fitness / Manga Reader) that builds a CV
and exports it as a PDF (ReportLab). Live preview while you edit; every CV autosaves to `data/cvs/`.

## Install

Download **`SabljaCVBuilder-Setup.exe`** from the [latest release](../../releases/latest) and run it.
Your CVs are stored in `%LOCALAPPDATA%\Sablja CV Builder`.

## Run from source
```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python main.py
.venv\Scripts\python -m pytest -q tests
```
`SABLJA_DATA_DIR=<dir>` runs against another data folder.

## What's modular
- **Content**: sections you can add, duplicate, hide, reorder, retitle, move between main/side column; items are
  collapsible, duplicable and hideable. `**bold**` / `*italic*` work in text. Per-section skill display and 1-3 columns.
- **Layouts** (visual gallery with thumbnails of *your* CV): single column, banner header, banner + two columns,
  header + two columns, colour sidebar, sidebar with name. Side column left/right, adjustable width.
- **Photo / photo-less**: one switch; every layout looks right either way. Shape, size, position, ring, zoom + focus
  crop. "New CV" can make a photo-less (or with-photo) copy so you keep both versions.
- **Presets** (17, visual gallery): keep your photo choice, language and page size when applied.
- **Style**: 12 palettes + any hex, Windows system fonts, sizes/spacing, 8 heading styles, date placement/look,
  bullets, divider lines, accent stripe on the page edge, justified text, skills as tags / bars / dots / list,
  footer, A4/Letter, fit to 1-2 pages, section titles in EN/HR/DE/FR/ES.
- Undo/redo (Ctrl+Z / Ctrl+Y), multiple CVs, duplicate, rename, JSON import/export, light/night theme.
- Icon: `tools/make_icon.py` (S + sabre skewering CV pages) -> `assets/icon.ico` / `icon.png`.

## Build the installer
Needs Inno Setup 6, plus `pip install pyinstaller flet-cli==1.1.2` in the venv.
```
.\build.ps1        # -> dist\SabljaCVBuilder-Setup.exe
```

## Licence
Free for personal, non-commercial use - see [LICENSE](LICENSE).
