"""The updater against a made-up GitHub on this PC."""

import asyncio
import functools
import hashlib
import http.server
import json
import threading
from types import SimpleNamespace

import pytest

from cvbuilder import updater
from cvbuilder.update_view import Updates

DATA = b"MZ installer" * 50_000


@pytest.fixture
def github(monkeypatch, tmp_path):
    """Serves a release; change `release` before asking for it."""
    root = tmp_path / "github"
    file = root / "releases" / "download" / "v9.0.0" / updater.ASSET
    file.parent.mkdir(parents=True)
    file.write_bytes(DATA)

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(root)))
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    monkeypatch.setattr(updater, "REPO", base)
    monkeypatch.setattr(updater, "API", base + "/latest.json")
    monkeypatch.setattr(updater, "FOLDER", root / "update")

    def release(**change):
        asset = {"name": updater.ASSET, "size": len(DATA), "digest": "sha256:" + hashlib.sha256(DATA).hexdigest(),
                 "browser_download_url": f"{base}/releases/download/v9.0.0/{updater.ASSET}"} | change
        (root / "latest.json").write_text(json.dumps({"tag_name": "v9.0.0", "body": "New", "assets": [{"name": "x.zip"}, asset]}))
        return updater.latest()
    yield release
    server.shutdown()
    server.server_close()


def test_versions():
    assert updater.version_key("v1.4") == (1, 4, 0)
    assert updater.version_key("v1.10.0") > updater.version_key("1.9.9")
    assert updater.newer("v99.0") and not updater.newer("v" + updater.__version__) and not updater.newer("") and not updater.newer("v0.9.0")


def test_download(github):
    info, seen = github(), []
    assert updater.newer(info["tag"])
    path = updater.download(info, lambda done, total: seen.append((done, total)))
    assert path.read_bytes() == DATA and seen[-1] == (len(DATA), len(DATA))
    updater.tidy()
    assert not updater.FOLDER.exists()


@pytest.mark.parametrize("change", [{"digest": "sha256:" + "0" * 64}, {"digest": None}, {"size": 5}, {"size": len(DATA) + 1},
                                    {"browser_download_url": "http://127.0.0.1:1/other.exe"}])
def test_bad_download_is_never_kept(github, change):
    with pytest.raises(RuntimeError):
        updater.download(github(**change), lambda *a: None)
    assert not updater.FOLDER.exists()


def test_stop(github):
    with pytest.raises(updater.Stopped):
        updater.download(github(), lambda *a: False)
    assert not updater.FOLDER.exists()


def test_source_code_never_installs():
    assert not updater.installed()


class Page:
    """Keeps the dialogs, and runs Flet's own checks on them."""
    def __init__(self):
        self.dialogs = []

    def show_dialog(self, d):
        self.dialogs.append(d)

    def pop_dialog(self):
        pass

    def update(self):
        pass


def test_offer(github):
    app = SimpleNamespace(page=Page(), toast=lambda *a, **k: None,
                          store=SimpleNamespace(get_state=dict, set_state=lambda **k: None))
    up = Updates(app)
    github()
    asyncio.run(up.check(quiet=True))
    d = app.page.dialogs[-1]
    assert "9.0.0" in d.title.value and len(d.actions) == 2        # from source: only the release page
    github(name="other.exe")
    asyncio.run(up.check(quiet=True))
    assert len(app.page.dialogs) == 2
