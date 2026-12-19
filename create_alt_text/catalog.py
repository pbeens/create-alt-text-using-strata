"""
The catalog folder: the database that remembers past sessions, logs, backups and CSV.
"""

from __future__ import annotations

import csv
import io
import json
import os
import sqlite3
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from .paths import atomic_write, fs
from .scanner import MARKER_NAME, Photo, Scan, scan
from .strata import Usage

CATALOG_NAME = "_alt-text"
MAX_ATTEMPTS = 3

SCHEMA = """
CREATE TABLE IF NOT EXISTS photos (
    path TEXT PRIMARY KEY, size INTEGER, modified INTEGER, sha256 TEXT,
    status TEXT NOT NULL, alt_text TEXT NOT NULL DEFAULT '', written_for TEXT,
    attempts INTEGER NOT NULL DEFAULT 0, error TEXT, seen TEXT);
CREATE TABLE IF NOT EXISTS descriptions (
    sha256 TEXT, request TEXT, alt_text TEXT NOT NULL, PRIMARY KEY (sha256, request));
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY, started TEXT, ended TEXT, outcome TEXT,
    described INTEGER NOT NULL DEFAULT 0, seconds REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS requests (
    run TEXT, finished REAL, model TEXT, batch_size INTEGER, parallel INTEGER, max_edge INTEGER,
    images INTEGER, tokens_in INTEGER, tokens_out INTEGER, seconds REAL, read_ms REAL, write_ms REAL);
CREATE INDEX IF NOT EXISTS requests_finished ON requests (finished);
"""


class CatalogError(Exception):
    """
    The catalog folder cannot be used.
    """


def now() -> str:
    """
    Return the local time in ISO format.
    """
    return datetime.now().astimezone().isoformat(timespec="seconds")


def past_rate(db: sqlite3.Connection) -> float | None:
    """
    Return photos per second over the last five useful sessions.
    """
    described, seconds = db.execute(
        "SELECT SUM(described), SUM(seconds) FROM (SELECT * FROM runs WHERE described > 0 ORDER BY id DESC LIMIT 5)"
    ).fetchone()
    return described / seconds if described and seconds else None


def recent_rate(db: sqlite3.Connection, since: float) -> float | None:
    """
    Return photos per second while Strata was working since a given time.
    """
    images, seconds = db.execute(
        "SELECT SUM(images), SUM(seconds / parallel) FROM requests WHERE finished >= ?", (since,)).fetchone()
    return images / seconds if images and seconds else None


def history(db: sqlite3.Connection, since: float, bucket: int, offset: int = 0) -> list[dict]:
    """
    Return images and tokens per time bucket, across sessions, for charts.

    `offset` is the local clock's distance from UTC in seconds, so that days
    start at midnight. Buckets with no requests are left out.
    """
    rows = db.execute(
        "SELECT CAST((finished + ?1) / ?2 AS INTEGER) * ?2 - ?1, SUM(images), SUM(tokens_in), SUM(tokens_out) "
        "FROM requests WHERE finished >= ?3 GROUP BY 1 ORDER BY 1", (offset, bucket, since))
    return [dict(zip(("start", "images", "tokens_in", "tokens_out"), row)) for row in rows]


@contextmanager
def reading(folder: Path) -> Iterator[sqlite3.Connection | None]:
    """
    Open a catalog folder's database for reading only, or give None if there is none.

    This works during a run, including one in another window.
    """
    path = folder / "_data" / "catalog.db"
    if not path.exists():
        yield None
        return
    db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        yield db
    finally:
        db.close()


def survey(root: Path, name: str = CATALOG_NAME, piccraft: bool = True,
           stopped: Callable[[], bool] = lambda: False, probe: bool = True) -> Scan:
    """
    Scan a folder and decide what is done.

    With PicCraft output, a photo is done when its sidecar has text. Without it,
    text in the database also counts, if the photo has not changed since.
    """
    found = scan(root, stopped, probe, piccraft)
    if piccraft:
        return found
    with reading(root / name) as db:
        rows = db.execute("SELECT path, size, modified, alt_text FROM photos WHERE alt_text != ''") if db else ()
        saved = {row[0]: row[1:] for row in rows}
    pending = []
    for photo in found.pending:
        size, modified, text = saved.get(photo.relative, (None, None, ""))
        if (size, modified) == (photo.size, photo.modified):
            photo.alt_text = text
            found.described.append(photo)
        else:
            pending.append(photo)
    found.pending = pending
    return found


class Catalog:
    """
    One catalog folder. Use it from a single thread, and close it when finished.
    """

    def __init__(self, root: Path, name: str = CATALOG_NAME):
        """
        Open or create the catalog, and lock it against a second run.
        """
        self.folder = root / name
        self.data = self.folder / "_data"
        marker = self.folder / MARKER_NAME
        if not os.path.exists(fs(marker)):
            if os.path.exists(fs(self.folder)) and os.listdir(fs(self.folder)):
                raise CatalogError(f"{self.folder} already exists and was not made by this tool")
            os.makedirs(fs(self.folder), exist_ok=True)
            atomic_write(marker, json.dumps({"tool": "create-alt-text-using-strata", "created": now()}).encode())
        os.makedirs(fs(self.data), exist_ok=True)
        self._lock = open(fs(self.data / "run.lock"), "a+b")
        try:
            self._take_lock()
        except OSError:
            self._lock.close()
            raise CatalogError("Another run is already using this folder") from None
        self.db = sqlite3.connect(self.data / "catalog.db")
        self.db.executescript(SCHEMA)
        self.run_id = datetime.now().strftime("%Y%m%d-%H%M%S-%f")

    def _take_lock(self) -> None:
        """
        Take a lock that the operating system releases even after a crash.
        """
        if sys.platform == "win32":
            import msvcrt
            self._lock.seek(0)
            msvcrt.locking(self._lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(self._lock, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def close(self) -> None:
        """
        Save, and release the lock.
        """
        self.db.commit()
        self.db.close()
        self._lock.close()

    def record_scan(self, photos: list[Photo], status: str) -> None:
        """
        Bring the database up to date with the folder. A changed photo starts afresh.
        """
        self.db.executemany(
            """INSERT INTO photos (path, size, modified, status, alt_text, seen) VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT (path) DO UPDATE SET
                sha256 = CASE WHEN size = excluded.size AND modified = excluded.modified THEN sha256 END,
                attempts = CASE WHEN size = excluded.size AND modified = excluded.modified THEN attempts ELSE 0 END,
                size = excluded.size, modified = excluded.modified, status = excluded.status,
                alt_text = excluded.alt_text, seen = excluded.seen""",
            ((p.relative, p.size, p.modified, status, p.alt_text, self.run_id) for p in photos))
        self.db.commit()

    def give_up(self) -> set[str]:
        """
        Mark and return pending photos that failed in several sessions and have not changed since.
        """
        rows = self.db.execute("UPDATE photos SET status = 'failed' WHERE attempts >= ? AND status = 'pending' "
                               "AND seen = ? RETURNING path", (MAX_ATTEMPTS, self.run_id)).fetchall()
        return {row[0] for row in rows}

    def set_hash(self, photo: Photo, sha256: str) -> None:
        """
        Remember a photo's hash.
        """
        self.db.execute("UPDATE photos SET sha256 = ? WHERE path = ?", (sha256, photo.relative))

    def known_hash(self, photo: Photo) -> str | None:
        """
        Return the hash from an earlier session, if the photo has not changed since.
        """
        return self.db.execute("SELECT sha256 FROM photos WHERE path = ?", (photo.relative,)).fetchone()[0]

    def earlier_text(self, photo: Photo, sha256: str, request: str) -> str | None:
        """
        Return text generated for an identical photo, if possible with the same model and prompt.

        If this photo's sidecar already received text that is now gone, the user
        removed it, so it gets a new description.
        """
        row = self.db.execute("SELECT written_for FROM photos WHERE path = ?", (photo.relative,)).fetchone()
        if row and row[0] == sha256:
            return None
        row = self.db.execute("SELECT alt_text FROM descriptions WHERE sha256 = ? "
                              "ORDER BY request = ? DESC, rowid DESC LIMIT 1", (sha256, request)).fetchone()
        return row[0] if row else None

    def save_text(self, sha256: str, request: str, text: str) -> None:
        """
        Keep generated text, so a failed save does not need the model again.
        """
        self.db.execute("INSERT OR REPLACE INTO descriptions VALUES (?, ?, ?)", (sha256, request, text))

    def set_described(self, photo: Photo, text: str, written_for: str | None) -> None:
        """
        Record a photo's text. `written_for` is its hash if the sidecar was written too.
        """
        self.db.execute("UPDATE photos SET status = 'described', alt_text = ?, written_for = COALESCE(?, written_for), attempts = 0, "
                        "error = NULL WHERE path = ?", (text, written_for, photo.relative))

    def set_failed(self, photo: Photo, error: str, count: bool) -> None:
        """
        Record a failure. `count` is False when the photo itself is not to blame.
        """
        self.db.execute("UPDATE photos SET status = 'failed', error = ?, attempts = attempts + ? WHERE path = ?",
                        (error, int(count), photo.relative))

    def log(self, rows: list[dict]) -> None:
        """
        Append results at once, so an interrupted run keeps them.
        """
        if not rows:
            return
        with open(fs(self.data / "results.jsonl"), "a", encoding="utf-8", newline="\n") as stream:
            for row in rows:
                stream.write(json.dumps({"time": now(), "run": self.run_id, **row}, ensure_ascii=False) + "\n")

    def write_progress(self, progress: dict) -> None:
        """
        Replace progress.json with the latest counts.
        """
        content = json.dumps({"updated": now(), "run": self.run_id, **progress}, ensure_ascii=False, indent=2)
        atomic_write(self.data / "progress.json", content.encode("utf-8"), flush=False)

    def start_run(self) -> None:
        """
        Record the start of this session.
        """
        self.db.execute("INSERT INTO runs (id, started) VALUES (?, ?)", (self.run_id, now()))
        self.db.commit()

    def update_run(self, described: int, seconds: float, outcome: str | None = None) -> None:
        """
        Save this session's totals and commit everything so far.
        """
        self.db.execute("UPDATE runs SET described = ?, seconds = ?, outcome = ?, ended = ? WHERE id = ?",
                        (described, seconds, outcome, now(), self.run_id))
        self.db.commit()

    def add_request(self, usage: Usage, model: str, batch_size: int, parallel: int, max_edge: int) -> None:
        """
        Keep one request's cost and settings, for benchmarks and charts.
        """
        self.db.execute("INSERT INTO requests VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (
            self.run_id, time.time(), model, batch_size, parallel, max_edge, usage.images, usage.tokens_in,
            usage.tokens_out, usage.seconds, usage.read_ms, usage.write_ms))

    def write_csv(self) -> None:
        """
        Write every photo seen in the latest scan, in a form that Excel opens correctly.
        """
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(["photo", "status", "alt_text", "error"])
        writer.writerows(self.db.execute(
            "SELECT path, status, alt_text, CASE status WHEN 'failed' THEN error END FROM photos "
            "WHERE seen = ? ORDER BY path COLLATE NOCASE", (self.run_id,)))
        atomic_write(self.folder / "alt-text.csv", output.getvalue().encode("utf-8-sig"))
