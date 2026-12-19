"""
The web interface: a small server that only this computer's browser can use.

It can read photos and start work, so every request must name this server as
its host and carry a private cookie. The cookie is set by the address that is
opened at the start. Changes must also come from the page itself.
"""

from __future__ import annotations

import hmac
import json
import os
import secrets
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
from collections import deque
from dataclasses import asdict
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .catalog import CATALOG_NAME, history, past_rate, reading, recent_rate, survey
from .processor import Processor, Progress, Settings
from .scanner import inside_catalog
from .strata import DEFAULT_PROMPT, StrataClient, StrataUnavailable

DEFAULT_PORT = 8750
PAGE_FOLDER = Path(__file__).parent / "page"
PAGE_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/charts.js": ("charts.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}
# For each chart range: the bucket length and how many buckets to show.
RANGES = {"hour": (300, 12), "day": (3600, 24), "month": (86400, 30)}
RECENT_SECONDS = 600
MAX_BODY = 100_000

PICK_FOLDER = """
import sys, tkinter
from tkinter import filedialog
window = tkinter.Tk()
window.withdraw()
window.attributes("-topmost", True)
print(filedialog.askdirectory(parent=window, title="Choose a photo folder", initialdir=sys.argv[1] or None), end="")
"""


def pick_folder(start: str) -> str:
    """
    Show the system's folder dialog in a separate process, and return the choice.
    """
    result = subprocess.run([sys.executable, "-X", "utf8", "-c", PICK_FOLDER, start],
                            capture_output=True, encoding="utf-8")
    if result.returncode:
        raise ValueError("The folder window could not be opened. Type the folder's path instead.")
    return os.path.normpath(result.stdout) if result.stdout else ""


class App:
    """
    Holds the current job and everything the page shows. Safe to use from many threads.
    """

    def __init__(self, url: str, key: str = "", model: str = "", allow_remote: bool = False):
        """
        The key stays in memory, and is never sent to the page.
        """
        self.url, self.key, self.model, self.allow_remote = url, key, model, allow_remote
        self.lock = threading.RLock()
        self.dialog = threading.Lock()
        self.folder: Path | None = None
        self.progress: Progress | None = None
        self.processor: Processor | None = None
        self.thread: threading.Thread | None = None
        self.waiting_for = ""
        self.problem = ""
        self.options: dict = {}
        self.clear_results()

    def clear_results(self) -> None:
        """
        Forget the results shown from the last job.
        """
        self.latest: deque[dict] = deque(maxlen=8)
        self.images: dict[int, bytes] = {}
        self.errors: deque[dict] = deque(maxlen=200)
        self.error_count = 0
        self.next_id = 1

    @property
    def active(self) -> bool:
        """
        Whether a job is running or paused.
        """
        return self.thread is not None and self.thread.is_alive()

    def client(self, prompt: str = DEFAULT_PROMPT) -> StrataClient:
        """
        Make a client with the current key.
        """
        return StrataClient(self.key, self.url, self.model, prompt, allow_remote=self.allow_remote)

    def state(self) -> dict:
        """
        Return what the page needs to draw itself.
        """
        with self.lock:
            folder = self.folder
            result = {
                "folder": str(folder or ""), "active": self.active, "waiting_for": self.waiting_for,
                "problem": self.problem, "progress": asdict(self.progress) if self.progress else None,
                "latest": list(self.latest)[::-1], "errors": list(self.errors)[::-1],
                "error_count": self.error_count, "has_key": bool(self.key), "recent_per_hour": None, "csv": False,
            }
        if folder:
            result["csv"] = (folder / CATALOG_NAME / "alt-text.csv").exists()
            with reading(folder / CATALOG_NAME) as db:
                rate = db and recent_rate(db, time.time() - RECENT_SECONDS)
            result["recent_per_hour"] = rate * 3600 if rate else None
        return result

    def choose(self, path: str, piccraft: bool = True) -> None:
        """
        Select a folder and count its photos. Changes nothing on disk.
        """
        root = Path(path.strip().strip('"'))
        if not root.is_absolute() or not root.is_dir():
            raise ValueError("That folder does not exist. Give its full path, such as D:\\Photos\\2026.")
        root = root.resolve()
        if inside_catalog(root):
            raise ValueError("This folder belongs to this tool. Choose the photo folder instead.")
        self.require_idle()
        found = survey(root, piccraft=piccraft, probe=False)
        with reading(root / CATALOG_NAME) as db:
            rate = db and past_rate(db)
        with self.lock:
            self.require_idle()
            self.folder = root
            self.problem = ""
            self.clear_results()
            for place, message in found.problems.items():
                self.add_error(place, message)
            self.progress = Progress(
                state="ready", total=len(found.described) + len(found.pending) + len(found.blocked),
                described=len(found.described), remaining=len(found.pending), blocked=len(found.blocked),
                images_per_hour=rate * 3600 if rate else None, seconds_left=len(found.pending) / rate if rate else None)

    def require_idle(self) -> None:
        """
        Refuse to continue while a job is active.
        """
        if self.active:
            raise ValueError("A job is already running. Stop it first.")

    def start(self, options: dict) -> None:
        """
        Start describing the chosen folder in the background.
        """
        with self.lock:
            self.require_idle()
            if not self.folder:
                raise ValueError("Choose a photo folder first.")
            prompt = str(options.get("prompt") or "").strip() or DEFAULT_PROMPT
            settings = Settings(
                limit=whole(options, "limit", 0, 0, 10_000_000), batch_size=whole(options, "batch_size", 8, 1, 64),
                requests=whole(options, "requests", 1, 1, 16), max_edge=whole(options, "max_edge", 960, 200, 4000),
                retry_failed=options.get("retry_failed") is True,
                piccraft=options.get("piccraft") is not False, csv=options.get("csv") is not False)
            self.processor = Processor(self.folder, self.client(prompt), settings,
                                       self.on_progress, self.on_described, self.add_error)
            self.clear_results()
            self.waiting_for = self.problem = ""
            self.thread = threading.Thread(target=self.work, args=(self.processor,), daemon=True)
            self.thread.start()

    def work(self, processor: Processor) -> None:
        """
        Run one job, keeping any failure for the page to show.
        """
        try:
            message = processor.run().message
        except Exception as exc:
            traceback.print_exc()
            message = str(exc) or type(exc).__name__
            with self.lock:
                if self.progress:
                    self.progress.state = "unavailable"
        with self.lock:
            self.problem = message
            self.waiting_for = ""

    def control(self, action: str) -> None:
        """
        Pause, resume or stop the current job.
        """
        with self.lock:
            if not self.active or not self.processor:
                raise ValueError("No job is running.")
            getattr(self.processor, action)()
            self.waiting_for = {"pause": "pause", "stop": "stop"}.get(action, "")

    def on_progress(self, progress: Progress) -> None:
        """
        Keep the latest counts.
        """
        with self.lock:
            self.progress = progress
            if progress.state == "paused" and self.waiting_for == "pause":
                self.waiting_for = ""

    def on_described(self, photo, thumbnail: bytes, text: str) -> None:
        """
        Keep the latest pictures, in memory only.
        """
        with self.lock:
            if len(self.latest) == self.latest.maxlen:
                self.images.pop(self.latest[0]["id"], None)
            self.latest.append({"id": self.next_id, "path": photo.relative, "text": text, "image": bool(thumbnail)})
            if thumbnail:
                self.images[self.next_id] = thumbnail
            self.next_id += 1

    def add_error(self, path: str, message: str) -> None:
        """
        Keep recent problems, and count them all.
        """
        with self.lock:
            self.errors.append({"path": path, "message": message})
            self.error_count += 1

    def history(self, name: str) -> dict:
        """
        Return chart data for the chosen folder, over all its sessions.
        """
        if name not in RANGES:
            raise ValueError("Unknown range.")
        bucket, count = RANGES[name]
        # Align days and hours with the local clock.
        offset = time.localtime().tm_gmtoff
        start = (int(time.time() + offset) // bucket - count + 1) * bucket - offset
        rows = []
        if self.folder:
            with reading(self.folder / CATALOG_NAME) as db:
                rows = history(db, start, bucket, offset) if db else []
        return {"start": start, "bucket": bucket, "count": count, "rows": rows}

    def open_csv(self) -> None:
        """
        Open the CSV file in the default program.
        """
        path = self.folder and self.folder / CATALOG_NAME / "alt-text.csv"
        if not path or not path.exists():
            raise ValueError("There is no CSV file for this folder yet.")
        os.startfile(path)

    def finish(self) -> None:
        """
        Stop any job after its current batch, and wait for it to save.
        """
        if self.active and self.processor and self.thread:
            self.processor.stop()
            self.thread.join()


def whole(options: dict, name: str, default: int, low: int, high: int) -> int:
    """
    Read a whole number from the page's options.
    """
    value = options.get(name, default)
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name.replace('_', ' ').capitalize()} must be a whole number from {low} to {high}.")
    return value


class Server(ThreadingHTTPServer):
    """
    Listens on this computer only.
    """

    daemon_threads = True
    # On Windows, reusing the address would let another program share the port.
    allow_reuse_address = False

    def __init__(self, app: App, port: int = DEFAULT_PORT):
        """
        Use another free port if the usual one is taken.
        """
        self.app = app
        self.token = secrets.token_urlsafe(32)
        try:
            super().__init__(("127.0.0.1", port), Handler)
        except OSError:
            super().__init__(("127.0.0.1", 0), Handler)
        self.origins = {f"http://{name}:{self.server_port}" for name in ("127.0.0.1", "localhost")}
        self.cookie = f"alt-text-{self.server_port}"

    @property
    def address(self) -> str:
        """
        The private address that signs the browser in.
        """
        return f"http://127.0.0.1:{self.server_port}/?token={self.token}"


class Handler(BaseHTTPRequestHandler):
    """
    Answers the page's requests.
    """

    server: Server

    def log_message(self, *args) -> None:
        """
        Keep the terminal quiet.
        """

    def reply(self, status: int, content: bytes, kind: str, **headers: str) -> None:
        """
        Send a response that the browser may not cache, frame or mix with other sites.
        """
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; "
                         "img-src 'self'; connect-src 'self'; form-action 'none'; base-uri 'none'; "
                         "frame-ancestors 'none'")
        for name, value in headers.items():
            self.send_header(name.replace("_", "-"), value)
        self.end_headers()
        self.wfile.write(content)

    def send_json(self, value: object, status: int = 200) -> None:
        """
        Send JSON.
        """
        self.reply(status, json.dumps(value, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def refuse(self, message: str) -> None:
        """
        Refuse a request.
        """
        self.reply(403, message.encode("utf-8"), "text/plain; charset=utf-8")

    def known_host(self) -> bool:
        """
        Check the host name, which stops other sites that point their own name at this computer.
        """
        return f"http://{self.headers.get('Host', '')}" in self.server.origins

    def signed_in(self) -> bool:
        """
        Check the private cookie.
        """
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", "")).get(self.server.cookie)
        except CookieError:
            return False
        return cookie is not None and hmac.compare_digest(cookie.value.encode(), self.server.token.encode())

    def do_GET(self) -> None:
        """
        Serve the page, its data and recent pictures.
        """
        if not self.known_host():
            return self.refuse("Unknown host.")
        url = urlsplit(self.path)
        query = parse_qs(url.query)
        token = query.get("token", [""])[0]
        if url.path == "/" and token and hmac.compare_digest(token.encode(), self.server.token.encode()):
            return self.reply(303, b"", "text/plain", Location="/", Set_Cookie=(
                f"{self.server.cookie}={self.server.token}; Path=/; HttpOnly; SameSite=Strict"))
        if not self.signed_in():
            return self.refuse("Open the full address shown in the PowerShell window where the tool was started.")
        app = self.server.app
        if url.path == "/favicon.ico":
            return self.reply(204, b"", "image/x-icon")
        if url.path in PAGE_FILES:
            name, kind = PAGE_FILES[url.path]
            return self.reply(200, (PAGE_FOLDER / name).read_bytes(), kind)
        try:
            if url.path == "/api/state":
                return self.send_json(app.state())
            if url.path == "/api/defaults":
                return self.send_json({"prompt": DEFAULT_PROMPT, "batch_size": Settings.batch_size,
                                       "requests": Settings.requests, "max_edge": Settings.max_edge})
            if url.path == "/api/history":
                return self.send_json(app.history(query.get("range", [""])[0]))
        except Exception as exc:
            return self.send_json({"error": str(exc) or type(exc).__name__}, 400)
        if url.path.startswith("/api/image/"):
            number = url.path.rpartition("/")[2]
            image = app.images.get(int(number)) if number.isascii() and number.isdigit() else None
            if image:
                return self.reply(200, image, "image/jpeg")
        self.send_json({"error": "Not found."}, 404)

    def do_POST(self) -> None:
        """
        Carry out one action from the page.
        """
        if not self.known_host() or not self.signed_in() or self.headers.get("Origin") not in self.server.origins:
            return self.refuse("This request did not come from the tool's own page.")
        length = self.headers.get("Content-Length", "")
        if self.headers.get_content_type() != "application/json" or not length.isdigit() or int(length) > MAX_BODY:
            return self.send_json({"error": "Unexpected request."}, 400)
        try:
            body = json.loads(self.rfile.read(int(length)))
            if not isinstance(body, dict):
                raise ValueError("Unexpected request.")
            self.send_json(self.act(urlsplit(self.path).path, body))
        except (ValueError, StrataUnavailable) as exc:
            self.send_json({"error": str(exc)}, 400)
        except Exception as exc:
            traceback.print_exc()
            self.send_json({"error": str(exc) or type(exc).__name__}, 500)

    def act(self, path: str, body: dict) -> dict:
        """
        Run an action and return its result.
        """
        app = self.server.app
        piccraft = body.get("piccraft") is not False
        if path == "/api/pick":
            if not app.dialog.acquire(blocking=False):
                raise ValueError("The folder window is already open. It may be behind this one.")
            try:
                chosen = pick_folder(str(app.folder or ""))
            finally:
                app.dialog.release()
            if chosen:
                app.choose(chosen, piccraft)
        elif path == "/api/folder":
            app.choose(str(body.get("folder", "")), piccraft)
        elif path == "/api/check":
            key = str(body.get("key") or "").strip()
            if key:
                app.key = key
            return {"model": app.client().check()}
        elif path == "/api/start":
            app.start(body)
        elif path in ("/api/pause", "/api/resume", "/api/stop"):
            app.control(path.rpartition("/")[2])
        elif path == "/api/csv":
            app.open_csv()
        elif path == "/api/quit":
            threading.Thread(target=self.quit, daemon=True).start()
        else:
            raise ValueError("Unknown action.")
        return {}

    def quit(self) -> None:
        """
        Save the current batch, then close the server.
        """
        self.server.app.finish()
        self.server.shutdown()


def serve(app: App, port: int = DEFAULT_PORT, open_browser: bool = True) -> None:
    """
    Run the web interface until it is closed.
    """
    with Server(app, port) as server:
        print(f"The web interface is running. Open this private address in your browser:\n\n  {server.address}\n\n"
              "You can close the browser tab and come back later. Keep this window open.\n"
              "Press Ctrl+C here to stop.", flush=True)
        if open_browser:
            webbrowser.open(server.address)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("Stopping after the current batch. Press Ctrl+C again to stop now.", flush=True)
            app.finish()
    print("Closed.")
