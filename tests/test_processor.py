"""
End-to-end tests of the processing module with a fake Strata server and generated photos.
"""

from __future__ import annotations

import base64
import csv
import io
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from PIL import Image

from create_alt_text import scanner, sidecar
from create_alt_text.paths import fs
from create_alt_text.catalog import Catalog, CatalogError, history, reading
from create_alt_text.processor import Processor, Settings
from create_alt_text.strata import BadReply, StrataClient, StrataUnavailable, parse_reply

KEY = "secret-test-key"


class FakeStrata:
    """
    A local server whose replies describe each image's colour.
    """

    def __init__(self):
        """
        Start on a free port.
        """
        self.batches: list[int] = []
        self.payloads: list[dict] = []
        self.active = self.most_active = 0
        self.lock = threading.Lock()
        self.change = lambda items, colours: items
        self.status = lambda colours: 200
        self.on_request = lambda: None
        self.inputs = ["text", "image"]
        fake = self

        class Handler(BaseHTTPRequestHandler):
            """
            Answers the two endpoints that the tool uses.
            """

            def log_message(self, *args):
                """
                Stay quiet.
                """

            def send(self, status, body):
                """
                Send JSON.
                """
                content = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)

            def do_GET(self):
                """
                List the model.
                """
                if self.headers.get("Authorization") != f"Bearer {KEY}":
                    return self.send(401, {})
                self.send(200, {"data": [{"id": "fake-model", "architecture": {"input_modalities": fake.inputs}}]})

            def do_POST(self):
                """
                Describe the images.
                """
                payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                with fake.lock:
                    fake.active += 1
                    fake.most_active = max(fake.most_active, fake.active)
                colours = []
                for part in payload["messages"][0]["content"]:
                    if part["type"] == "image_url":
                        data = base64.b64decode(part["image_url"]["url"].split(",")[1])
                        with Image.open(io.BytesIO(data)) as image:
                            colours.append(image.getpixel((5, 5)))
                with fake.lock:
                    fake.batches.append(len(colours))
                    fake.payloads.append(payload)
                fake.on_request()
                items = [{"index": i, "alt_text": describe(c)} for i, c in enumerate(colours, 1)]
                text = "\n".join(f"{item['index']}: {item['alt_text']}" for item in fake.change(items, colours))
                status = fake.status(colours)
                with fake.lock:
                    fake.active -= 1
                if status != 200:
                    return self.send(status, {"error": "refused for " + self.headers["Authorization"]})
                self.send(status, {
                    "choices": [{"message": {"content": text}}],
                    "usage": {"prompt_tokens": 110 * len(colours), "completion_tokens": 10 * len(colours)},
                    "timings": {"cache_n": 10 * len(colours), "prompt_n": 100 * len(colours),
                                "prompt_ms": 200 * len(colours), "predicted_ms": 500 * len(colours)}})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


def describe(colour) -> str:
    """
    Turn a colour into text. Rounding absorbs JPEG changes.
    """
    return "Colour " + "-".join(str(round(value / 10)) for value in colour)


def colour_of(number: int):
    """
    Give each photo number its own easily separated colour.
    """
    return (20 + number % 6 * 40, 20 + number // 6 % 6 * 40, 100)


def add_photo(path, number: int, **options):
    """
    Create a plain JPEG and return its expected text.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (400, 300), colour_of(number)).save(path, "JPEG", **options)
    return describe(colour_of(number))


def texts(folder) -> dict:
    """
    Read the alt text in one folder's sidecar.
    """
    data = json.loads((folder / ".piccraft.json").read_text(encoding="utf-8"))
    return {name: entry.get("alt_text") for name, entry in data["photos"].items()}


@pytest.fixture
def strata():
    """
    Provide a fake server for one test.
    """
    fake = FakeStrata()
    yield fake
    fake.server.shutdown()
    fake.server.server_close()


def make(root, strata, key=KEY, **options):
    """
    Build a processor with small thumbnails, collecting its errors.
    """
    errors = {}
    settings = Settings(**{"batch_size": 4, "max_edge": 80, **options})
    worker = Processor(root, StrataClient(key, strata.url), settings, on_error=errors.__setitem__)
    worker.errors = errors
    return worker


def test_whole_tree(tmp_path, strata):
    """
    Every eligible photo gets its own text and CSV row, no photo changes, and no image is created.
    """
    expected = {}
    for number, name in enumerate(["a.jpg", "b.JPG", "c.JPEG", "Trip/d.jpg", "Trip/Día 2/é.jpg", "Trip/Día 2/f.jpg"]):
        expected[name] = add_photo(tmp_path / name, number)
    for name in [".picasaoriginals/x.jpg", "Lightroom/y.jpg", "Trip/lightroom/z.jpg"]:
        add_photo(tmp_path / name, 30)
    (tmp_path / "._a.jpg").write_bytes(b"not a photo")
    (tmp_path / "raw.dng").write_bytes(b"raw")
    before = {path: path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()}

    result = make(tmp_path, strata).run()

    assert (result.state, result.total, result.described, result.remaining) == ("finished", 6, 6, 0)
    assert {path: path.read_bytes() for path in before} == before
    for name, text in expected.items():
        photo = tmp_path / name
        assert texts(photo.parent)[photo.name] == text
    assert not [path for path in (tmp_path / "_alt-text").rglob("*") if path.suffix.lower() in (".jpg", ".jpeg")]
    with open(tmp_path / "_alt-text/alt-text.csv", encoding="utf-8-sig", newline="") as stream:
        assert {row["photo"]: row["alt_text"] for row in csv.DictReader(stream)} == expected
    assert not list(tmp_path.rglob("*.tmp"))
    assert strata.payloads[0]["reasoning_effort"] == "none"
    raw = (tmp_path / ".piccraft.json").read_bytes()
    assert raw.startswith(b'{\n  "version": 1')


def test_own_folder_is_never_scanned(tmp_path, strata):
    """
    Catalogs are skipped when renamed and from a parent folder, even with images inside.
    """
    add_photo(tmp_path / "Year/a.jpg", 1)
    make(tmp_path / "Year", strata).run()
    add_photo(tmp_path / "Year/_alt-text/old thumbnail.jpg", 2)
    (tmp_path / "Year/_alt-text").rename(tmp_path / "Year/renamed")
    result = make(tmp_path, strata).run()
    assert result.total == 1
    with pytest.raises(ValueError, match="belongs to this tool"):
        make(tmp_path / "Year/renamed", strata).run()


def test_unrelated_folder_is_refused(tmp_path, strata):
    """
    A folder the user already has is neither used nor changed.
    """
    add_photo(tmp_path / "_alt-text/mine.jpg", 1)
    with pytest.raises(CatalogError, match="not made by this tool"):
        make(tmp_path, strata).run()
    assert [path.name for path in (tmp_path / "_alt-text").iterdir()] == ["mine.jpg"]


def test_replies_are_matched_by_index(tmp_path, strata):
    """
    Text returned in another order still lands on the right photo.
    """
    strata.change = lambda items, colours: items[::-1]
    expected = {f"{n}.jpg": add_photo(tmp_path / f"{n}.jpg", n) for n in range(4)}
    make(tmp_path, strata).run()
    assert texts(tmp_path) == expected
    assert strata.batches == [4]


@pytest.mark.parametrize("reply", [
    "", "1: a", "1: a\n1: b", "1: a\n3: b", "0: a\n1: b", "1: a\n2:", "1: a\nb", "Here you go\n1: a\n2: b",
    "1: a\n2: b\n3: c", '[{"index": 1, "alt_text": "a"}]',
])
def test_doubtful_replies_are_rejected(reply):
    """
    A reply must have each image number exactly once, with text.
    """
    with pytest.raises(BadReply):
        parse_reply(reply, 2)


def test_one_bad_photo_costs_only_itself(tmp_path, strata):
    """
    Splitting isolates the photo that Strata cannot handle.
    """
    bad = describe(colour_of(5))
    strata.status = lambda colours: 500 if bad in map(describe, colours) else 200
    for number in range(8):
        add_photo(tmp_path / f"{number}.jpg", number)
    worker = make(tmp_path, strata, batch_size=8)
    result = worker.run()
    assert (result.described, result.failed, result.remaining) == (7, 1, 0)
    assert list(worker.errors) == ["5.jpg"]
    assert "5.jpg" not in texts(tmp_path)
    assert strata.batches == [8, 4, 4, 2, 1, 1, 2]


def test_unreadable_photo_does_not_stop_the_run(tmp_path, strata):
    """
    A damaged file is logged, retried in later sessions, then left alone until asked.
    """
    add_photo(tmp_path / "good.jpg", 1)
    (tmp_path / "bad.jpg").write_bytes(b"damaged")
    worker = make(tmp_path, strata)
    assert worker.run().described == 1
    assert "could not be read: it is empty, damaged or not really a JPEG" in worker.errors["bad.jpg"]
    for _ in range(2):
        worker = make(tmp_path, strata)
        assert worker.run().failed == 1
        assert "bad.jpg" in worker.errors
    worker = make(tmp_path, strata)
    result = worker.run()
    assert (result.failed, result.remaining, worker.errors) == (1, 0, {})
    add_photo(tmp_path / "bad.jpg", 2)
    assert make(tmp_path, strata, retry_failed=True).run().described == 2


def test_existing_data_is_preserved(tmp_path, strata):
    """
    Other fields and existing text survive, and the pre-run original is kept twice.
    """
    for number in range(9):
        add_photo(tmp_path / f"{number}.jpg", number)
    original = json.dumps({"version": 1, "folder": {"title": "Été"}, "future": [1], "photos": {
        "0.jpg": {"alt_text": "Mine", "rating": 5}, "1.jpg": {"tags": ["x"], "alt_text": ""}, "gone.jpg": {"rating": 2},
    }}).encode("utf-8-sig")
    (tmp_path / ".piccraft.json").write_bytes(original)
    make(tmp_path, strata, batch_size=2).run()
    data = json.loads((tmp_path / ".piccraft.json").read_bytes().decode("utf-8"))
    assert data["folder"] == {"title": "Été"} and data["future"] == [1]
    assert data["photos"]["0.jpg"] == {"alt_text": "Mine", "rating": 5}
    assert data["photos"]["1.jpg"] == {"tags": ["x"], "alt_text": describe(colour_of(1))}
    assert data["photos"]["gone.jpg"] == {"rating": 2}
    assert (tmp_path / ".piccraft.json.bak").read_bytes() == original
    backups = list((tmp_path / "_alt-text/_data/backups").rglob(".piccraft.json"))
    assert [path.read_bytes() for path in backups] == [original]


@pytest.mark.parametrize("content", [
    "{broken", "[]", '{"version": 2, "photos": {}}', '{"version": "1"}', '{"photos": []}',
    '{"photos": {"a.jpg": "text"}}', '{"photos": {}, "photos": {}}',
])
def test_doubtful_sidecars_are_never_written(tmp_path, strata, content):
    """
    The folder is reported and skipped, and other folders continue.
    """
    add_photo(tmp_path / "bad/a.jpg", 1)
    add_photo(tmp_path / "good/b.jpg", 2)
    (tmp_path / "bad/.piccraft.json").write_text(content)
    worker = make(tmp_path, strata)
    result = worker.run()
    assert (result.described, result.blocked) == (1, 1)
    assert list(worker.errors) == ["bad"]
    assert (tmp_path / "bad/.piccraft.json").read_text() == content
    assert sorted(path.name for path in (tmp_path / "bad").iterdir()) == [".piccraft.json", "a.jpg"]


def test_folder_that_refuses_files_is_found_before_strata_is_used(tmp_path, strata, monkeypatch):
    """
    Photos in such a folder are reported and never sent.
    """
    add_photo(tmp_path / "a.jpg", 1)
    add_photo(tmp_path / "locked/b.jpg", 2)
    monkeypatch.setattr(scanner, "can_write", lambda folder: folder.name != "locked")
    worker = make(tmp_path, strata)
    result = worker.run()
    assert (result.described, result.blocked, strata.batches) == (1, 1, [1])
    assert "does not allow new files" in worker.errors["locked"]


def test_text_added_during_the_run_is_kept(tmp_path, strata):
    """
    The sidecar is read again just before writing.
    """
    add_photo(tmp_path / "a.jpg", 1)
    strata.on_request = lambda: (tmp_path / ".piccraft.json").write_text('{"photos": {"a.jpg": {"alt_text": "Mine"}}}')
    result = make(tmp_path, strata).run()
    assert texts(tmp_path) == {"a.jpg": "Mine"}
    assert (result.described, result.described_now) == (1, 0)


def test_duplicates_are_described_once(tmp_path, strata):
    """
    Identical files share text within a batch, across batches and across sessions.
    """
    for name in ["a.jpg", "b.jpg", "x/c.jpg"]:
        add_photo(tmp_path / name, 1)
    for number in range(2, 6):
        add_photo(tmp_path / f"m{number}.jpg", number)
    make(tmp_path, strata, batch_size=2).run()
    assert sum(strata.batches) == 5
    text = add_photo(tmp_path / "later.jpg", 1)
    make(tmp_path, strata).run()
    assert sum(strata.batches) == 5
    assert texts(tmp_path)["later.jpg"] == texts(tmp_path / "x")["c.jpg"] == text


def test_removed_text_is_generated_again(tmp_path, strata):
    """
    Deleting a poor description asks for a new one.
    """
    add_photo(tmp_path / "a.jpg", 1)
    make(tmp_path, strata).run()
    (tmp_path / ".piccraft.json").unlink()
    make(tmp_path, strata).run()
    assert strata.batches == [1, 1]


def test_sessions_continue_where_the_last_one_stopped(tmp_path, strata):
    """
    Stopping saves the current batch, and the next session does only the rest.
    """
    expected = {f"{n:02}.jpg": add_photo(tmp_path / f"{n:02}.jpg", n) for n in range(12)}
    worker = make(tmp_path, strata)
    strata.on_request = worker.stop
    result = worker.run()
    assert (result.state, result.described, result.remaining) == ("stopped", 4, 8)
    assert len((tmp_path / "_alt-text/_data/results.jsonl").read_text().splitlines()) == 4

    seen = []
    strata.on_request = lambda: None
    worker = make(tmp_path, strata)
    worker._on_progress = seen.append
    result = worker.run()
    assert strata.batches == [4, 4, 4]
    assert texts(tmp_path) == expected
    started = next(progress for progress in seen if progress.state == "running")
    assert (started.total, started.described, started.remaining) == (12, 4, 8)
    assert started.seconds_left > 0
    assert (result.described, result.described_now) == (12, 8)


def test_limit(tmp_path, strata):
    """
    A limit counts only photos that still need text.
    """
    for number in range(6):
        add_photo(tmp_path / f"{number}.jpg", number)
    assert make(tmp_path, strata, limit=2).run().described == 2
    assert make(tmp_path, strata, limit=2).run().described == 4


def test_pause_and_resume(tmp_path, strata):
    """
    Nothing is sent while paused.
    """
    for number in range(8):
        add_photo(tmp_path / f"{number}.jpg", number)
    worker = make(tmp_path, strata)
    strata.on_request = worker.pause
    sent_while_paused = []

    def watch(progress):
        """
        Resume once the pause is reported.
        """
        if progress.state == "paused":
            sent_while_paused.append(len(strata.batches))
            strata.on_request = lambda: None
            worker.resume()

    worker._on_progress = watch
    assert worker.run().described == 8
    assert sent_while_paused == [1]


def test_simultaneous_requests(tmp_path, strata):
    """
    Two batches run together when asked, with every text on the right photo.
    """
    expected = {f"{n}.jpg": add_photo(tmp_path / f"{n}.jpg", n) for n in range(8)}
    together = threading.Barrier(2, timeout=10)
    strata.on_request = together.wait
    make(tmp_path, strata, requests=2).run()
    assert strata.most_active == 2
    assert texts(tmp_path) == expected


def test_strata_problems_stop_the_run(tmp_path, strata):
    """
    A wrong key, missing server or repeated failure leaves photos pending, not failed.
    """
    for number in range(12):
        add_photo(tmp_path / f"{number}.jpg", number)
    result = make(tmp_path, strata, key="wrong").run()
    assert (result.state, result.failed, result.remaining) == ("unavailable", 0, 12)
    assert "API key" in result.message
    strata.status = lambda colours: 503 if len(strata.batches) > 1 else 200
    result = make(tmp_path, strata).run()
    assert (result.state, result.described, result.failed, result.remaining) == ("unavailable", 4, 0, 8)
    strata.server.shutdown()
    strata.server.server_close()
    with pytest.raises(StrataUnavailable, match="could not be reached"):
        StrataClient(KEY, strata.url).check()


def test_run_stops_when_every_batch_fails(tmp_path, strata):
    """
    A model that cannot read pictures does not burn through the whole folder.
    """
    strata.status = lambda colours: 400
    for number in range(12):
        add_photo(tmp_path / f"{number}.jpg", number)
    result = make(tmp_path, strata, batch_size=2).run()
    assert (result.state, result.failed, result.remaining) == ("unavailable", 6, 6)


def test_failed_save_does_not_need_strata_again(tmp_path, strata, monkeypatch):
    """
    Text that could not be saved is kept for the next session.
    """
    text = add_photo(tmp_path / "a.jpg", 1)
    with monkeypatch.context() as patch:
        def refuse(*args):
            """
            Act like a locked file.
            """
            raise PermissionError("in use")
        patch.setattr(sidecar, "add_descriptions", refuse)
        assert make(tmp_path, strata).run().failed == 1
    assert make(tmp_path, strata).run().described == 1
    assert texts(tmp_path) == {"a.jpg": text}
    assert strata.batches == [1]


def test_interrupted_sidecar_write_leaves_the_original(tmp_path, monkeypatch):
    """
    A failed replacement changes nothing and leaves no temporary file.
    """
    (tmp_path / ".piccraft.json").write_text('{"version": 1, "photos": {}}')

    def refuse(*args):
        """
        Act like a crash at the last step.
        """
        raise OSError("failed")
    monkeypatch.setattr("create_alt_text.paths.os.replace", refuse)
    with pytest.raises(OSError):
        sidecar.add_descriptions(tmp_path, {"a.jpg": "text"}, None)
    assert [path.name for path in tmp_path.iterdir()] == [".piccraft.json"]
    assert (tmp_path / ".piccraft.json").read_text() == '{"version": 1, "photos": {}}'


def test_rotated_photo_is_upright_without_private_data(tmp_path, strata):
    """
    Orientation is applied, and EXIF is left out of what Strata receives.
    """
    exif = Image.Exif()
    exif[0x0112] = 6
    exif[0x010F] = "Camera"
    add_photo(tmp_path / "a.jpg", 1, exif=exif)
    make(tmp_path, strata).run()
    sent = strata.payloads[0]["messages"][0]["content"][-1]["image_url"]["url"]
    with Image.open(io.BytesIO(base64.b64decode(sent.split(",")[1]))) as image:
        assert image.size == (60, 80)
        assert not image.getexif()


def test_multi_picture_files(tmp_path, strata):
    """
    Cameras that store two pictures in one JPEG file are supported.
    """
    first = Image.new("RGB", (400, 300), colour_of(3))
    first.save(tmp_path / "a.jpg", "MPO", save_all=True, append_images=[Image.new("RGB", (400, 300), "white")])
    make(tmp_path, strata).run()
    assert texts(tmp_path) == {"a.jpg": describe(colour_of(3))}


def test_second_run_on_the_same_folder_is_refused(tmp_path, strata):
    """
    Two runs cannot write to one catalog together.
    """
    add_photo(tmp_path / "a.jpg", 1)
    catalog = Catalog(tmp_path)
    with pytest.raises(CatalogError, match="already using"):
        make(tmp_path, strata).run()
    catalog.close()
    assert make(tmp_path, strata).run().described == 1


def test_long_paths(tmp_path, strata):
    """
    Photos and sidecars beyond 260 characters work.
    """
    root = tmp_path / "root"
    root.mkdir()
    folder = Path(fs(root / ("d" * 150) / ("e" * 150)))
    text = add_photo(folder / "a.jpg", 1)
    assert make(root, strata).run().described == 1
    assert texts(folder) == {"a.jpg": text}


def test_key_is_never_saved(tmp_path, strata):
    """
    The key appears in no file, even when the server repeats it.
    """
    strata.status = lambda colours: 400
    add_photo(tmp_path / "a.jpg", 1)
    worker = make(tmp_path, strata)
    worker.run()
    assert "[key]" in worker.errors["a.jpg"]
    for path in tmp_path.rglob("*"):
        if path.is_file():
            assert KEY.encode() not in path.read_bytes()


def test_benchmarks(tmp_path, strata):
    """
    Speeds are averaged for the session, and history covers every session.
    """
    for number in range(8):
        add_photo(tmp_path / f"{number}.jpg", number)
    make(tmp_path, strata, limit=4).run()
    result = make(tmp_path, strata).run()
    assert (result.tokens_in, result.tokens_out) == (400, 40)
    assert (result.tokens_in_per_second, result.tokens_out_per_second) == (500, 20)
    assert result.images_per_hour > 0
    with reading(tmp_path / "_alt-text") as db:
        rows = history(db, 0, 3600)
    assert sum(row["images"] for row in rows) == 8
    assert sum(row["tokens_in"] for row in rows) == 800


def test_failed_requests_count_their_tokens(tmp_path, strata):
    """
    A rejected reply still used the model, but described no images.
    """
    add_photo(tmp_path / "a.jpg", 1)
    strata.change = lambda items, colours: []
    result = make(tmp_path, strata).run()
    assert (result.failed, result.tokens_in) == (1, 100)
    with reading(tmp_path / "_alt-text") as db:
        assert history(db, 0, 3600)[0]["images"] == 0


@pytest.mark.parametrize("url", ["http://example.com/v1", "http://192.168.1.5/v1", "http://127.0.0.1.example.com/v1"])
def test_only_this_computer_is_contacted(url):
    """
    Other addresses need an explicit choice.
    """
    with pytest.raises(ValueError, match="not on this computer"):
        StrataClient(KEY, url)
    StrataClient(KEY, url, allow_remote=True)


def test_model_without_pictures_is_refused(strata):
    """
    The problem is reported before any photo is sent.
    """
    strata.inputs = ["text"]
    with pytest.raises(StrataUnavailable, match="without picture reading"):
        StrataClient(KEY, strata.url).check()


def test_system_proxy_is_ignored(strata, monkeypatch):
    """
    Proxy settings never receive the request.
    """
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:9")
    monkeypatch.setenv("NO_PROXY", "")
    assert StrataClient(KEY, strata.url).check() == "fake-model"


def test_same_filename_in_different_folders(tmp_path, strata):
    """
    Photos that share a filename keep separate text and CSV rows.
    """
    names = ["IMG_0001.jpg", "Trip/IMG_0001.jpg", "Trip/Day 2/IMG_0001.jpg"]
    expected = {name: add_photo(tmp_path / name, number) for number, name in enumerate(names)}
    make(tmp_path, strata).run()
    for name in names:
        assert texts((tmp_path / name).parent) == {"IMG_0001.jpg": expected[name]}
    with open(tmp_path / "_alt-text/alt-text.csv", encoding="utf-8-sig", newline="") as stream:
        assert {row["photo"]: row["alt_text"] for row in csv.DictReader(stream)} == expected


def test_added_and_moved_photos(tmp_path, strata):
    """
    A later session describes only new photos, and a moved one keeps its text.
    """
    for number in range(6):
        add_photo(tmp_path / f"{number}.jpg", number)
    make(tmp_path, strata).run()
    sent = sum(strata.batches)
    new = add_photo(tmp_path / "2.5.jpg", 8)
    also_new = add_photo(tmp_path / "New trip/a.jpg", 9)
    (tmp_path / "Moved").mkdir()
    (tmp_path / "3.jpg").rename(tmp_path / "Moved/renamed.jpg")
    result = make(tmp_path, strata).run()
    assert (result.total, result.described, result.described_now) == (8, 8, 3)
    assert sum(strata.batches) == sent + 2
    assert texts(tmp_path)["2.5.jpg"] == new and texts(tmp_path / "New trip") == {"a.jpg": also_new}
    assert texts(tmp_path / "Moved") == {"renamed.jpg": describe(colour_of(3))}


def test_csv_is_refreshed_during_a_run(tmp_path, strata, monkeypatch):
    """
    A long run does not leave the CSV until the end.
    """
    monkeypatch.setattr("create_alt_text.processor.CSV_SECONDS", 0)
    for number in range(8):
        add_photo(tmp_path / f"{number}.jpg", number)
    seen = []
    strata.on_request = lambda: seen.append((tmp_path / "_alt-text/alt-text.csv").exists())
    make(tmp_path, strata).run()
    assert seen == [False, True]


def test_csv_only_restarts_and_leaves_photo_folders_alone(tmp_path, strata):
    """
    Without PicCraft output, the database alone remembers what is done.
    """
    expected = {f"Trip/{n}.jpg": add_photo(tmp_path / f"Trip/{n}.jpg", n) for n in range(6)}
    (tmp_path / "Trip/.piccraft.json").write_text("{damaged")
    before = {path: path.read_bytes() for path in (tmp_path / "Trip").iterdir()}
    assert make(tmp_path, strata, piccraft=False, limit=4).run().described == 4
    result = make(tmp_path, strata, piccraft=False).run()
    assert (result.described, result.described_now, sum(strata.batches)) == (6, 2, 6)
    assert {path: path.read_bytes() for path in (tmp_path / "Trip").iterdir()} == before
    with open(tmp_path / "_alt-text/alt-text.csv", encoding="utf-8-sig", newline="") as stream:
        assert {row["photo"]: row["alt_text"] for row in csv.DictReader(stream)} == expected
    Image.new("RGB", (300, 400), "red").save(tmp_path / "Trip/0.jpg")
    assert make(tmp_path, strata, piccraft=False).run().described_now == 1


def test_piccraft_files_can_be_added_later(tmp_path, strata):
    """
    Turning PicCraft output on reuses the saved text, even with a new prompt.
    """
    expected = {f"{n}.jpg": add_photo(tmp_path / f"{n}.jpg", n) for n in range(5)}
    make(tmp_path, strata, piccraft=False).run()
    sent = len(strata.batches)
    worker = make(tmp_path, strata)
    worker.client.prompt = "Another prompt."
    assert worker.run().described == 5
    assert len(strata.batches) == sent
    assert texts(tmp_path) == expected


def test_csv_is_optional(tmp_path, strata):
    """
    PicCraft files alone are enough, but one output is needed.
    """
    add_photo(tmp_path / "a.jpg", 1)
    make(tmp_path, strata, csv=False).run()
    assert texts(tmp_path) and not (tmp_path / "_alt-text/alt-text.csv").exists()
    with pytest.raises(ValueError, match="at least one output"):
        make(tmp_path, strata, csv=False, piccraft=False)
