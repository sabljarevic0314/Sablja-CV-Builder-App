"""Updates from this project's GitHub releases (the windows are in update_view.py).

Only a copy made by the installer updates itself; the portable one and the source code just open the release page.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

from . import __version__
from .model import data_dir

REPO = "https://github.com/sabljarevic0314/Sablja-CV-Builder-App"
API = "https://api.github.com/repos/sabljarevic0314/Sablja-CV-Builder-App/releases/latest"
ASSET = "SabljaCVBuilder-Setup.exe"
FOLDER = data_dir() / "update"
DAY = 86400


class Stopped(Exception):
    """The user stopped the download."""


def version_key(v):
    """'v1.4' -> (1, 4, 0)"""
    nums = [int(n) for n in re.findall(r"\d+", str(v or ""))][:3]
    return tuple(nums + [0] * (3 - len(nums)))


def newer(tag):
    return version_key(tag) > version_key(__version__)


def installed():
    """True for a copy made by the installer: its uninstaller is next to the exe."""
    return bool(getattr(sys, "frozen", False)) and (Path(sys.executable).parent / "unins000.exe").is_file()


def get(url, timeout):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": f"SabljaCVBuilder/{__version__}"}), timeout=timeout)


def latest():
    """The newest release: tag, notes and its installer (or {})."""
    with get(API, 12) as r:
        j = json.load(r)
    asset = next((a for a in j.get("assets") or [] if a.get("name") == ASSET), {})
    return {"tag": str(j.get("tag_name") or ""), "notes": str(j.get("body") or "").strip()[:6000], "asset": asset}


def download(info, step):
    """Fetch the installer; step(done, total) returns False to stop. It is kept only when its size and SHA-256 are the ones
    GitHub lists."""
    asset = info["asset"]
    url, digest, size = str(asset.get("browser_download_url") or ""), str(asset.get("digest") or ""), int(asset.get("size") or 0)
    if not url.startswith(f"{REPO}/releases/download/"):
        raise RuntimeError("unexpected download address")
    if not digest.startswith("sha256:") or not size:
        raise RuntimeError("the release has no checksum")
    tidy()
    FOLDER.mkdir(parents=True)
    path, h, done = FOLDER / ASSET, hashlib.sha256(), 0
    try:
        with get(url, 60) as r, open(path, "wb") as f:
            while chunk := r.read(1 << 18):
                f.write(chunk)
                h.update(chunk)
                done += len(chunk)
                if done > size:
                    break
                if step(done, size) is False:
                    raise Stopped
        if done != size or h.hexdigest() != digest.split(":", 1)[1].lower():
            raise RuntimeError("the download does not match the release")
    except BaseException:
        tidy()
        raise
    return path


def install(path):
    """Start the installer over this copy. The caller closes the app; the installer opens the new one."""
    subprocess.Popen([str(path), "/SILENT", "/SP-", "/NORESTART", "/relaunch=1", f"/DIR={Path(sys.executable).parent}"],
                     cwd=str(path.parent.parent), env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"})


def tidy():
    """Remove a downloaded installer (at the next start, or before a new download)."""
    shutil.rmtree(FOLDER, ignore_errors=True)
