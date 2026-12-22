"""
Tests of the web interface's server with the fake Strata server.
"""

from __future__ import annotations

import http.client
import json
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

import pytest

from create_alt_text import web
from create_alt_text.processor import Settings
from create_alt_text.strata import DEFAULT_PROMPT
from create_alt_text.web import App, Server
from test_processor import KEY, add_photo, strata, texts  # noqa: F401  (strata is a fixture)


class Browser:
    """
    Sends requests as the page would, with headers that tests can change.
    """

    def __init__(self, server):
        """
        Sign in through the private address.
        """
        self.port = server.server_port
        self.host = f"127.0.0.1:{self.port}"
        status, headers, _ = self.send("GET", server.address.partition(self.host)[2], Cookie="")
        assert status == 303
        assert "HttpOnly" in headers["Set-Cookie"] and "SameSite=Strict" in headers["Set-Cookie"]
        self.cookie = headers["Set-Cookie"].split(";")[0]

    def send(self, method, path, body=None, **changes):
        """
        Send one request and return its status, headers and content.
        """
        headers = {"Host": self.host, "Cookie": getattr(self, "cookie", "")}
        if method == "POST":
            headers |= {"Origin": f"http://{self.host}", "Content-Type": "application/json"}
        headers |= {name.replace("_", "-"): value for name, value in changes.items()}
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        connection.request(method, path, None if body is None else json.dumps(body),
                           {name: value for name, value in headers.items() if value})
        response = connection.getresponse()
        content = response.read()
        connection.close()
        return response.status, response.headers, content

    def get(self, path):
        """
        Return JSON.
        """
        return json.loads(self.send("GET", path)[2])

    def post(self, path, **body):
        """
        Send an action and return its status and JSON.
        """
        status, _, content = self.send("POST", path, body)
        return status, json.loads(content)

    def wait(self, check):
        """
        Wait until the state passes a check.
        """
        for _ in range(200):
            state = self.get("/api/state")
            if check(state):
                return state
            time.sleep(0.05)
        raise AssertionError(state)


@pytest.fixture
def browser(strata):  # noqa: F811
    """
    Provide a signed-in browser for a running server.
    """
    server = Server(App(strata.url, KEY), 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    result = Browser(server)
    result.app, result.server = server.app, server
    yield result
    server.app.finish()
    server.shutdown()
    server.server_close()


def test_whole_job(tmp_path, strata, browser):  # noqa: F811
    """
    Choose, start, watch, and see results, pictures, speeds and history.
    """
    for number in range(10):
        add_photo(tmp_path / f"{number}.jpg", number)
    before = sorted(tmp_path.iterdir())
    assert browser.post("/api/folder", folder=str(tmp_path))[0] == 200
    state = browser.get("/api/state")
    assert (state["progress"]["state"], state["progress"]["remaining"]) == ("ready", 10)
    assert sorted(tmp_path.iterdir()) == before
    assert browser.post("/api/check") == (200, {"model": "fake-model"})
    assert browser.post("/api/start", batch_size=4)[0] == 200
    state = browser.wait(lambda state: not state["active"])
    assert (state["progress"]["state"], state["progress"]["described"]) == ("finished", 10)
    assert state["recent_per_hour"] > 0 and state["csv"] is True
    assert len(texts(tmp_path)) == 10
    newest = state["latest"][0]
    status, headers, image = browser.send("GET", f"/api/image/{newest['id']}")
    assert (status, headers["Content-Type"], image[:2]) == (200, "image/jpeg", b"\xff\xd8")
    for name in web.RANGES:
        history = browser.get(f"/api/history?range={name}")
        assert sum(row["images"] for row in history["rows"]) == 10
        starts = [history["start"] + i * history["bucket"] for i in range(history["count"])]
        assert all(row["start"] in starts for row in history["rows"])


def test_pause_resume_and_stop(tmp_path, strata, browser):  # noqa: F811
    """
    The controls act after the current batch, and the next job continues.
    """
    for number in range(12):
        add_photo(tmp_path / f"{number}.jpg", number)
    browser.post("/api/folder", folder=str(tmp_path))
    gate = threading.Semaphore(0)
    strata.on_request = lambda: gate.acquire(timeout=10)
    browser.post("/api/start", batch_size=4)
    browser.wait(lambda state: state["progress"]["state"] == "running")
    assert browser.post("/api/start")[0] == 400
    assert browser.post("/api/folder", folder=str(tmp_path))[0] == 400
    browser.post("/api/pause")
    assert browser.get("/api/state")["waiting_for"] == "pause"
    gate.release()
    state = browser.wait(lambda state: state["progress"]["state"] == "paused")
    assert (state["waiting_for"], state["progress"]["described"]) == ("", 4)
    browser.post("/api/resume")
    browser.wait(lambda state: len(strata.batches) == 2)
    browser.post("/api/stop")
    gate.release()
    state = browser.wait(lambda state: not state["active"])
    assert (state["progress"]["state"], state["progress"]["described"]) == ("stopped", 8)
    gate.release()
    browser.post("/api/start")
    assert browser.wait(lambda state: not state["active"])["progress"]["described"] == 12


def test_problems_are_shown(tmp_path, strata, browser):  # noqa: F811
    """
    Bad input, a wrong key and unreadable photos give messages.
    """
    assert "does not exist" in browser.post("/api/folder", folder="nowhere")[1]["error"]
    assert "Choose a photo folder" in browser.post("/api/start")[1]["error"]
    (tmp_path / "bad.jpg").write_bytes(b"damaged")
    browser.post("/api/folder", folder=str(tmp_path))
    assert "whole number" in browser.post("/api/start", batch_size="8")[1]["error"]
    browser.post("/api/start")
    state = browser.wait(lambda state: not state["active"])
    assert (state["error_count"], state["errors"][0]["path"]) == (1, "bad.jpg")
    assert "API key" in browser.post("/api/check", key="wrong")[1]["error"]
    add_photo(tmp_path / "good.jpg", 1)
    browser.post("/api/start")
    assert "API key" in browser.wait(lambda state: not state["active"])["problem"]


def test_other_sites_and_programs_are_refused(tmp_path, browser):
    """
    The host, cookie and origin must all be right.
    """
    for path in ["/", "/app.js", "/api/state", "/api/image/1"]:
        assert browser.send("GET", path, Cookie="")[0] == 403
        assert browser.send("GET", path, Cookie=browser.cookie[:-1] + "!")[0] == 403
        assert browser.send("GET", path, Host="evil.example")[0] == 403
    assert browser.send("GET", "/?token=wrong", Cookie="")[0] == 403
    body = {"folder": str(tmp_path)}
    for change in [{"Origin": "http://evil.example"}, {"Origin": ""}, {"Cookie": ""}, {"Host": "evil.example"}]:
        assert browser.send("POST", "/api/folder", body, **change)[0] == 403
    assert browser.send("POST", "/api/folder", body, Content_Type="text/plain")[0] == 400
    assert browser.get("/api/state")["folder"] == ""


def test_only_the_page_files_are_served(browser):
    """
    No other file can be fetched, and the key is never sent.
    """
    for path in ["/", "/app.js", "/charts.js", "/style.css"]:
        status, headers, content = browser.send("GET", path)
        assert status == 200 and content
        assert "default-src 'none'" in headers["Content-Security-Policy"]
    for path in ["/web.py", "/../web.py", "/page/index.html", "/api/image/x", "/api/image/999"]:
        assert browser.send("GET", path)[0] == 404
    assert KEY.encode() not in browser.send("GET", "/api/state")[2]


def test_folder_dialog(tmp_path, browser, monkeypatch):
    """
    A chosen folder is counted, and cancelling changes nothing.
    """
    add_photo(tmp_path / "a.jpg", 1)
    monkeypatch.setattr(web, "pick_folder", lambda start: str(tmp_path))
    browser.post("/api/pick")
    monkeypatch.setattr(web, "pick_folder", lambda start: "")
    assert browser.post("/api/pick")[0] == 200
    assert browser.get("/api/state")["progress"]["total"] == 1


def test_quit_saves_the_current_batch(tmp_path, strata, browser):  # noqa: F811
    """
    Closing the tool stops a job gently.
    """
    for number in range(8):
        add_photo(tmp_path / f"{number}.jpg", number)
    browser.post("/api/folder", folder=str(tmp_path))
    release = threading.Event()
    strata.on_request = lambda: release.wait(10)
    browser.post("/api/start", batch_size=4)
    browser.wait(lambda state: state["progress"]["state"] == "running")
    thread = browser.app.thread
    assert browser.post("/api/quit")[0] == 200
    release.set()
    thread.join(10)
    assert not thread.is_alive()
    assert len(texts(tmp_path)) == 4


def test_output_choices(tmp_path, strata, browser):  # noqa: F811
    """
    The page's boxes decide what is written and what counts as done.
    """
    add_photo(tmp_path / "a.jpg", 1)
    browser.post("/api/folder", folder=str(tmp_path), piccraft=False)
    assert "at least one output" in browser.post("/api/start", piccraft=False, csv=False)[1]["error"]
    browser.post("/api/start", piccraft=False, csv=True)
    browser.wait(lambda state: not state["active"])
    assert not (tmp_path / ".piccraft.json").exists()
    for piccraft, remaining in [(False, 0), (True, 1)]:
        browser.post("/api/folder", folder=str(tmp_path), piccraft=piccraft)
        assert browser.get("/api/state")["progress"]["remaining"] == remaining


def test_page_shows_the_standard_options(browser):
    """
    The values written in the page match the tool's own defaults.
    """
    page = browser.send("GET", "/")[2].decode("utf-8")
    assert re.search(r'<textarea id="prompt"[^>]*>(.*?)</textarea>', page, re.S)[1] == DEFAULT_PROMPT
    assert re.search(r'id="batch_size"[^>]* value="(\d+)"', page)[1] == str(Settings.batch_size)
    assert re.search(r'id="requests"[^>]* value="(\d+)"', page)[1] == str(Settings.requests)
    assert re.search(r'id="max_edge">\s*<option value="(\d+)"', page)[1] == str(Settings.max_edge)
    assert 'href="https://github.com/pbeens/create-alt-text-using-strata/tree/main/create_alt_text">Source code</a>' in page
    assert 'href="https://github.com/pbeens/create-alt-text-using-strata">Repository</a>' in page


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js is not installed")
@pytest.mark.parametrize("name", ["app.js", "charts.js"])
def test_page_scripts_are_complete(name):
    """
    The page's scripts have no syntax errors.
    """
    subprocess.run(["node", "--check", str(Path(web.__file__).parent / "page" / name)], check=True)
