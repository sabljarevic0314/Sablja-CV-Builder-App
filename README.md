# Sablja CV Builder

[![Support on Ko-fi](https://img.shields.io/badge/Support%20on-Ko--fi-FF5E5B?logo=ko-fi&logoColor=white)](https://ko-fi.com/sabljarevic)

**100% Free, Offline, Open-Source & Donation-Based** Windows desktop CV & Cover Letter builder (Python + Flet + ReportLab).
No subscriptions, no paywalls, no watermarks, no account required — your data stays privately on your computer.

<p align="center"><img src="assets/screenshot.png" alt="Sablja CV Builder"></p>

## Download & Install

Grab the latest release from [GitHub Releases](../../releases/latest) or itch.io:
- **`SabljaCVBuilder.exe`** — Portable single-file executable (great for itch.io / USB / no install needed).
- **`SabljaCVBuilder-Setup.exe`** — Windows installer with Start Menu & optional Desktop shortcut.

Your CVs are saved locally in `%LOCALAPPDATA%\Sablja CV Builder`. The app goes online only to ask GitHub, once a day, for a newer version (you can turn this off under Updates).

## Features (v2.0)

- **10 Distinct Layouts** (live visual gallery showing thumbnails of *your* CV):
  Single column, Banner header, Banner + two columns, Header + two columns, Divider + two columns,
  Colour sidebar, Sidebar with name, Accent card header, Executive timeline, and Modular cards.
- **22 One-Click Presets & 18 Accent Palettes** (plus full custom hex colours for accent, text, muted text, sidebar, banner/card, headings, and page background).
- **Matching Cover Letter Builder**:
  Draft a Cover Letter with 4 built-in starter templates, live preview it side-by-side, and export it **standalone** or **combined (Cover Letter + CV)** in one cohesive PDF matching your CV's exact fonts, colours, and header.
- **Flexible Multi-Page CVs (Optional)**:
  Natural multi-page flow or auto-fit to 1, 2, or 3 pages; per-section **"Start on new page"** toggle; and choice of clean **full-width Page 2+** or **continuous sidebar** across pages.
- **Deep Customization**:
  System fonts (separate body & heading fonts), sizes, line/section/entry/paragraph spacing, heading letter spacing, 8 heading styles, 4 date placements & styles, 7 bullet styles, 7 skill displays (filled tags, outlined pills, level bars, dots, 5-star ratings, plain list, one-line), 3 contact styles (icons, icon pills, text), header dividers, page borders, accent edge stripes, corner roundness, justified text, footers, A4/Letter, and 7 languages (EN / HR / DE / FR / ES / IT / PT).
- **Photo & Photo-less Modes**:
  One-click toggle; every layout looks balanced either way. Circle/rounded/square shape, size, position, ring, zoom + crop focus.
- **Live CV Audit & Tips & Tricks**:
  Real-time CV readiness score checking contact info, summary length, quantified bullet impact, strong action verbs, contrast, and page length — with **1-click fixes** and curated guides (ATS tips, XYZ formula, power verbs bank, photo norms by country, cover letter guide).
- **User-Friendly Extras**:
  Undo/Redo (`Ctrl+Z` / `Ctrl+Y`), quick Save (`Ctrl+S`), quick Export (`Ctrl+E`), multiple CVs, JSON import/export, light/night mode, and an in-app **Donate** button to support free software on [Ko-fi](https://ko-fi.com/sabljarevic).

## Run from source

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python main.py
.venv\Scripts\python -m pytest -q tests
```

`SABLJA_DATA_DIR=<dir>` runs against another data folder.

## Build the executables

Needs Inno Setup 6, plus `pip install pyinstaller flet-cli==1.1.2` in the venv.

```powershell
.\build.ps1        # -> dist\SabljaCVBuilder.exe  &  dist\SabljaCVBuilder-Setup.exe
```

## Support

Sablja CV Builder is completely free and supported by voluntary donations. If it helped you land an interview, consider supporting development on [Ko-fi](https://ko-fi.com/sabljarevic)!

## Licence

Free for personal, non-commercial use — see [LICENSE](LICENSE).
