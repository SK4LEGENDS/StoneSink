import json
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import server  # noqa: E402


@pytest.fixture
def get(tmp_path, monkeypatch):
    dist, runs = tmp_path / "dist", tmp_path / "runs"
    (dist / "assets").mkdir(parents=True)
    runs.mkdir()
    (dist / "index.html").write_text("page")
    (dist / "assets" / "a.js").write_text("code")
    (dist / "assets" / "hills.webp").write_text("image")
    (tmp_path / "secret.js").write_text("secret")
    monkeypatch.setattr(server, "DIST", dist)
    monkeypatch.setattr(server, "RUNS", runs)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def fetch(path, host=None):
        r = urllib.request.Request(f"http://127.0.0.1:{srv.server_port}{path}", headers={"Host": host} if host else {})
        try:
            with urllib.request.urlopen(r) as a:
                return a.status, a.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()
    fetch.root = tmp_path
    yield fetch
    srv.shutdown()
    srv.server_close()


def test_pages_and_assets(get):
    for p in ("/", "/forecast", "/about", "/about/"):
        assert get(p) == (200, "page")
    assert get("/assets/a.js") == (200, "code")
    assert get("/assets/hills.webp") == (200, "image")
    assert get("/nothing")[0] == 404


@pytest.mark.parametrize("path", ["/../secret.js", "/assets/../../secret.js", "/..%2fsecret.js", "//secret.js", "/C:/Windows/win.ini"])
def test_files_outside_the_site_stay_closed(get, path):
    assert get(path)[0] == 404


def test_other_hosts_refused(get):
    assert get("/", host="evil.example")[0] == 403


def test_unbuilt_site_says_what_to_do(get):
    (get.root / "dist" / "index.html").unlink()
    code, text = get("/about")
    assert code == 503 and "npm" in text


def test_scores_prefer_validation_and_never_show_held_out(get):
    runs = get.root / "runs"
    (runs / "scores_test.json").write_text('{"scores": {}}')
    (runs / "scores_monsoon.json").write_text('{"scores": {}}')
    assert json.loads(get("/api/scores")[1]) == {"kind": None}
    for kind in ("trial", "val"):
        (runs / f"scores_{kind}.json").write_text('{"scores": {}}')
        assert json.loads(get("/api/scores")[1])["kind"] == kind
