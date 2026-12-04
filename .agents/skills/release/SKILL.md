---
name: release
description: >-
  Use this skill ONLY when the user explicitly asks to build SabljaCVBuilder.exe,
  compile SabljaCVBuilder-Setup.exe, or cut a release for Sablja CV Builder.
---

# Sablja CV Builder — Build & Release Workflow

1. Bump `__version__` in `cvbuilder/__init__.py` (`build.ps1` reads this automatically and passes `/DAppVersion` to Inno Setup).
2. Run tests: `.venv\Scripts\python -m pytest -q --tb=short tests`
3. Build portable `.exe` + Inno Setup installer (needs `pyinstaller`, `flet-cli==1.1.2`, and Inno Setup 6):
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1
   ```
   Outputs `dist\SabljaCVBuilder.exe` (portable / itch.io) and `dist\SabljaCVBuilder-Setup.exe` (installer).
4. Ask user before committing, tagging `vX.Y.Z`, or uploading to GitHub Releases / itch.io.
