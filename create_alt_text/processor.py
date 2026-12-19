"""
Runs a whole folder: scan, descriptions, sidecars and progress.

The GUI and the command line both use `Processor`. While Strata works on one
batch, worker threads prepare the next. All saving happens on the thread that
called `run`.
"""

from __future__ import annotations

import hashlib
import threading
import time
from collections import deque
from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import sidecar
from .catalog import CATALOG_NAME, Catalog, past_rate, survey
from .scanner import Photo, Scan, inside_catalog
from .strata import BadReply, SlowReply, StrataClient, StrataUnavailable, Usage
from .thumbnails import prepare

MAX_FAILED_BATCHES = 3
# One bad photo in a batch of 16 can cause five slow replies in a row on its own.
MAX_SLOW_REPLIES = 6
CSV_SECONDS = 300


@dataclass
class Settings:
    """
    Choices for one run. The defaults come from the benchmark in decisions.md.
    """

    batch_size: int = 8
    requests: int = 1
    max_edge: int = 960
    quality: int = 85
    workers: int = 4
    limit: int = 0
    retry_failed: bool = False
    piccraft: bool = True
    csv: bool = True
    catalog_name: str = CATALOG_NAME


@dataclass
class Progress:
    """
    Counts for the whole folder, including work from earlier sessions.

    The token figures cover this session only. Speeds are averages while Strata
    was reading or writing, per request, and None if Strata does not report them.
    """

    state: str = "scanning"
    message: str = ""
    total: int = 0
    described: int = 0
    described_now: int = 0
    remaining: int = 0
    failed: int = 0
    blocked: int = 0
    images_per_hour: float | None = None
    seconds_left: float | None = None
    tokens_in: int = 0
    tokens_out: int = 0
    tokens_in_per_second: float | None = None
    tokens_out_per_second: float | None = None


@dataclass
class Item:
    """
    A distinct picture waiting for text, with every photo that shares it.
    """

    sha256: str
    thumbnail: bytes
    photos: list[Photo]


@dataclass
class Answer:
    """
    The result of one batch, including whatever worked before a failure.
    """

    texts: list[tuple[Item, str]] = field(default_factory=list)
    failures: list[tuple[Item, str]] = field(default_factory=list)
    fatal: str = ""
    usage: list[Usage] = field(default_factory=list)


class Processor:
    """
    Processes one folder once. Call `pause`, `resume` or `stop` from any thread.
    """

    def __init__(self, root: Path, client: StrataClient, settings: Settings | None = None,
                 on_progress: Callable[[Progress], None] = lambda progress: None,
                 on_described: Callable[[Photo, bytes, str], None] = lambda photo, thumbnail, text: None,
                 on_error: Callable[[str, str], None] = lambda path, message: None):
        """
        The callbacks run on the thread that calls `run`, so a GUI should queue them.
        The thumbnail is empty when the text came from an earlier session.
        """
        self.root = Path(root).resolve()
        self.client = client
        self.settings = settings or Settings()
        if min(self.settings.batch_size, self.settings.requests, self.settings.workers, self.settings.max_edge) < 1:
            raise ValueError("Batch size, requests, workers and image size must be at least 1")
        if not (self.settings.piccraft or self.settings.csv):
            raise ValueError("Choose at least one output: PicCraft files or a CSV file.")
        self.progress = Progress()
        self._on_progress = on_progress
        self._on_described = on_described
        self._on_error = on_error
        self._stop = threading.Event()
        self._go = threading.Event()
        self._go.set()
        self._rate: float | None = None
        self._read_ms = self._write_ms = 0.0
        self._active = 0.0
        self._clock: float | None = None
        self._backed_up: set[str] = set()

    def stop(self) -> None:
        """
        Finish the requests already sent, save them, then stop.
        """
        self._stop.set()
        self._go.set()

    def pause(self) -> None:
        """
        Send nothing new until `resume`. Requests already sent are still saved.
        """
        self._go.clear()

    def resume(self) -> None:
        """
        Continue after `pause`.
        """
        self._go.set()

    def run(self) -> Progress:
        """
        Process the folder and return the final counts. A later run continues from here.
        """
        if not self.root.is_dir():
            raise ValueError(f"The folder does not exist: {self.root}")
        if inside_catalog(self.root):
            raise ValueError("This folder belongs to this tool. Choose the photo folder instead.")
        self._report("scanning")
        found = survey(self.root, self.settings.catalog_name, self.settings.piccraft, self._stop.is_set)
        if self._stop.is_set():
            return self._report("stopped")
        self.catalog = Catalog(self.root, self.settings.catalog_name)
        try:
            return self._run(found)
        finally:
            self.catalog.close()

    def _run(self, found: Scan) -> Progress:
        """
        Work through a finished scan.
        """
        catalog, settings = self.catalog, self.settings
        catalog.record_scan(found.described, "described")
        catalog.record_scan(found.pending, "pending")
        catalog.record_scan(found.blocked, "blocked")
        for path, message in found.problems.items():
            self._on_error(path, message)
        catalog.log([{"path": path, "status": "problem", "error": text} for path, text in found.problems.items()])

        skipped = set() if settings.retry_failed else catalog.give_up()
        pending = [photo for photo in found.pending if photo.relative not in skipped]
        self.progress = Progress(
            total=len(found.described) + len(found.pending) + len(found.blocked),
            described=len(found.described), remaining=len(pending), failed=len(skipped), blocked=len(found.blocked))
        self._rate = past_rate(catalog.db)
        if settings.limit:
            pending = pending[:settings.limit]

        catalog.start_run()
        message = ""
        try:
            if pending:
                self.client.check()
                self._report("running")
                message = self._describe_all(pending)
        except StrataUnavailable as exc:
            message = str(exc)
        except BaseException:
            self._save("error")
            raise
        outcome = "unavailable" if message else "stopped" if self._stop.is_set() else "finished"
        self._save(outcome)
        self._write_csv()
        return self._report(outcome, message)

    def _write_csv(self) -> None:
        """
        Refresh the CSV file, which fails harmlessly while Excel has it open.
        """
        self._csv_written = time.monotonic()
        if not self.settings.csv:
            return
        try:
            self.catalog.write_csv()
        except OSError as exc:
            self._on_error("alt-text.csv", f"Could not be updated. Is it open in another program? {exc.strerror}")

    def _describe_all(self, pending: list[Photo]) -> str:
        """
        Run the pipeline. Return a message if Strata became unusable.
        """
        settings = self.settings
        request = hashlib.sha256(f"{self.client.model}\n{self.client.prompt}".encode()).hexdigest()[:16]
        queue = deque(pending)
        preparing: deque[tuple[Photo, str | Future]] = deque()
        self._csv_written = time.monotonic()
        batch: list[Item] = []
        waiting: dict[str, Item] = {}
        sent: set[Future] = set()
        fatal = ""
        bad_batches = 0
        ahead = settings.batch_size * (settings.requests + 1)
        self._clock = time.monotonic()

        with ThreadPoolExecutor(settings.workers) as makers, ThreadPoolExecutor(settings.requests) as senders:
            try:
                while True:
                    halted = bool(fatal) or self._stop.is_set()
                    if halted and not sent:
                        return fatal
                    if not halted and not self._go.is_set() and not sent:
                        self._wait_while_paused()
                        continue
                    working = not halted and self._go.is_set()

                    if working:
                        while queue and len(preparing) + len(batch) < ahead:
                            photo = queue.popleft()
                            preparing.append((photo, self._start_preparing(photo, request, makers)))
                        reused: list[tuple[Item, str]] = []
                        while preparing and len(batch) < settings.batch_size:
                            photo, work = preparing[0]
                            if isinstance(work, Future) and not work.done():
                                break
                            preparing.popleft()
                            self._place(photo, work, request, batch, waiting, reused)
                        if reused:
                            self._commit(reused, request)
                            self._save()
                            self._report("running")
                        last = not queue and not preparing
                        if len(sent) < settings.requests and batch and (len(batch) == settings.batch_size or last):
                            sent.add(senders.submit(self._ask, batch))
                            batch = []
                            continue
                        if last and not batch and not sent:
                            return ""

                    watched = set(sent)
                    if working and len(batch) < settings.batch_size and preparing:
                        watched.add(preparing[0][1])
                    if not watched:
                        continue
                    finished, _ = wait(watched, timeout=0.5, return_when=FIRST_COMPLETED)
                    for future in finished & sent:
                        sent.discard(future)
                        answer: Answer = future.result()
                        self._count_usage(answer.usage)
                        for item, _ in answer.texts + answer.failures:
                            waiting.pop(item.sha256, None)
                        self._commit(answer.texts, request)
                        for item, error in answer.failures:
                            for photo in item.photos:
                                self._fail(photo, error)
                        bad_batches = bad_batches + 1 if answer.failures and not answer.texts else 0
                        fatal = fatal or answer.fatal
                        if bad_batches >= MAX_FAILED_BATCHES:
                            fatal = fatal or ("Several batches in a row failed completely. Check that the loaded model "
                                              f"can read pictures. Last error: {answer.failures[-1][1]}")
                        self._save()
                        if time.monotonic() - self._csv_written > CSV_SECONDS:
                            self._write_csv()
                        self._report("running")
            finally:
                makers.shutdown(wait=False, cancel_futures=True)
                self._stop_clock()

    def _start_preparing(self, photo: Photo, request: str, makers: ThreadPoolExecutor) -> str | Future:
        """
        Return the hash if its text is already known, or start making a thumbnail.
        """
        settings = self.settings
        sha256 = self.catalog.known_hash(photo)
        if sha256 and self.catalog.earlier_text(photo, sha256, request):
            return sha256
        return makers.submit(prepare, self.root / photo.relative, settings.max_edge, settings.quality)

    def _place(self, photo: Photo, work: str | Future, request: str, batch: list[Item],
               waiting: dict[str, Item], reused: list[tuple[Item, str]]) -> None:
        """
        Put a prepared photo in the batch, or pair it with identical ones.
        """
        try:
            sha256, thumbnail = (work, b"") if isinstance(work, str) else work.result()
        except Exception as exc:
            self._fail(photo, f"Photo could not be read: {exc}")
            self._report("running")
            return
        self.catalog.set_hash(photo, sha256)
        if sha256 in waiting:
            waiting[sha256].photos.append(photo)
            return
        item = Item(sha256, thumbnail, [photo])
        text = self.catalog.earlier_text(photo, sha256, request)
        if text:
            reused.append((item, text))
        else:
            waiting[sha256] = item
            batch.append(item)

    def _ask(self, items: list[Item]) -> Answer:
        """
        Describe a batch, splitting it on failure until any bad photo is alone.
        """
        answer = Answer()
        groups = deque([items])
        slow = 0
        while groups:
            group = groups.popleft()
            try:
                texts = self.client.describe([item.thumbnail for item in group], answer.usage.append)
                answer.texts.extend(zip(group, texts, strict=True))
                slow = 0
            except StrataUnavailable as exc:
                answer.fatal = str(exc)
                break
            except (BadReply, OSError) as exc:
                slow = slow + 1 if isinstance(exc, SlowReply) else 0
                if slow >= MAX_SLOW_REPLIES:
                    answer.fatal = "Strata has stopped answering in time"
                    break
                if len(group) == 1:
                    answer.failures.append((group[0], str(exc)))
                else:
                    middle = len(group) // 2
                    groups.extendleft([group[middle:], group[:middle]])
            if self._stop.is_set():
                break
        return answer

    def _count_usage(self, requests: list[Usage]) -> None:
        """
        Store each request's cost and update this session's averages.
        """
        progress, settings = self.progress, self.settings
        for usage in requests:
            self.catalog.add_request(usage, self.client.model, settings.batch_size, settings.requests, settings.max_edge)
            progress.tokens_in += usage.tokens_in
            progress.tokens_out += usage.tokens_out
            self._read_ms += usage.read_ms or 0
            self._write_ms += usage.write_ms or 0
        progress.tokens_in_per_second = progress.tokens_in * 1000 / self._read_ms if self._read_ms else None
        progress.tokens_out_per_second = progress.tokens_out * 1000 / self._write_ms if self._write_ms else None

    def _commit(self, texts: list[tuple[Item, str]], request: str) -> None:
        """
        Save descriptions, writing each folder's sidecar once if PicCraft output is on.
        """
        folders: dict[str, list[tuple[Photo, str, Item]]] = {}
        for item, text in texts:
            self.catalog.save_text(item.sha256, request, text)
            for photo in item.photos:
                folders.setdefault(photo.folder, []).append((photo, text, item))
        rows = []
        for folder, entries in folders.items():
            backup = None
            if folder not in self._backed_up:
                backup = self.catalog.data / "backups" / self.catalog.run_id / folder / sidecar.SIDECAR_NAME
            try:
                added = {photo.name: text for photo, text, _ in entries}
                if self.settings.piccraft:
                    added = sidecar.add_descriptions(self.root / folder, added, backup)
            except (sidecar.SidecarError, OSError) as exc:
                for photo, _, _ in entries:
                    self._fail(photo, f"Description could not be saved: {exc}", count=False)
                continue
            if added:
                self._backed_up.add(folder)
            for photo, text, item in entries:
                self.progress.described += 1
                self.progress.remaining -= 1
                if photo.name not in added:
                    # Text was added by something else during the run, and is kept.
                    self.catalog.db.execute("UPDATE photos SET status = 'described' WHERE path = ?", (photo.relative,))
                    rows.append({"path": photo.relative, "status": "kept-existing"})
                    continue
                self.progress.described_now += 1
                self.catalog.set_described(photo, text, item.sha256 if self.settings.piccraft else None)
                rows.append({"path": photo.relative, "status": "described", "alt_text": text})
                self._on_described(photo, item.thumbnail, text)
        self.catalog.log(rows)

    def _fail(self, photo: Photo, error: str, count: bool = True) -> None:
        """
        Record one photo's failure and carry on.
        """
        self.progress.failed += 1
        self.progress.remaining -= 1
        self.catalog.set_failed(photo, error, count)
        self.catalog.log([{"path": photo.relative, "status": "failed", "error": error}])
        self._on_error(photo.relative, error)

    def _wait_while_paused(self) -> None:
        """
        Hold until resumed or stopped, without counting the time.
        """
        self._stop_clock()
        self._report("paused")
        self._go.wait()
        self._clock = time.monotonic()
        if not self._stop.is_set():
            self._report("running")

    def _stop_clock(self) -> None:
        """
        Add the latest stretch of work to the active time.
        """
        if self._clock is not None:
            self._active += time.monotonic() - self._clock
            self._clock = None

    def _save(self, outcome: str | None = None) -> None:
        """
        Commit the database and refresh progress.json.
        """
        seconds = self._active + (time.monotonic() - self._clock if self._clock is not None else 0.0)
        self.catalog.update_run(self.progress.described_now, seconds, outcome)
        if self.progress.described_now:
            self._rate = self.progress.described_now / max(seconds, 0.001)
        self.progress.state = outcome or "running"
        self._estimate()
        try:
            self.catalog.write_progress(asdict(self.progress))
        except OSError:
            pass  # Another program is reading the file. The next batch updates it.

    def _estimate(self) -> None:
        """
        Estimate the time left, from past sessions until this one has results.
        """
        self.progress.images_per_hour = self._rate * 3600 if self._rate else None
        self.progress.seconds_left = self.progress.remaining / self._rate if self._rate else None

    def _report(self, state: str, message: str = "") -> Progress:
        """
        Send a copy of the current progress to the caller.
        """
        self.progress.state, self.progress.message = state, message
        self._estimate()
        copy = Progress(**asdict(self.progress))
        self._on_progress(copy)
        return copy
