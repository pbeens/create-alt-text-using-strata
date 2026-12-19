# Decisions

Newest first. Current code and newer instructions win if an entry is stale.

## 2026-12-19: The browser may remember the API key

- **Context:** typing the key in every session is tedious.
- **Decision:** after Strata accepts a key typed in the page, keep it in the browser's local storage. A checkbox turns this off and deletes the key. The server still keeps it in memory only.
- **Risk:** it is plain text in the browser profile, and belongs to one port. Another program serving pages at the same address could read it.
- **Alternatives:** Windows Credential Manager, which needs more code.

## 2026-12-19: PicCraft files and CSV are both optional

- **Context:** not everyone uses PicCraft, and the CSV was never read back.
- **Decision:** either output can be turned off, but not both. With PicCraft output on, sidecars decide what is done, as before. With it off, the catalog database does, and nothing is written beside the photos.
- **Consequence:** deleting `_alt-text` after a CSV-only job loses its progress.

## 2026-12-19: Thumbnails are not kept

- **Context:** the owner decided that saved thumbnails are not needed, which reverses the starting brief.
- **Decision:** make thumbnails in memory only. The catalog folder is now `_alt-text`, holding the CSV and the database. This replaces the `_thumbnails` entry below; the marker file and its rules stay.
- **Alternatives for tracking progress:** a JSON file, which must be rewritten in full after every batch and is slow and fragile at 100,000 photos.
- **Revisit if:** other tools need thumbnails.

## 2026-12-19: Default speed settings

- **Context:** benchmark on 48 copied photos, RTX 3060 12 GB, `qwen4-35b-a3b-compact`, thinking off, one Strata request slot. Single runs, so small differences may be noise.

| Image size | Per request | At once | Reply | Seconds per photo |
|---|---|---|---|---|
| 960 | 16 | 1 | JSON | 3.56 |
| 960 | 8 | 1 | JSON | 3.09 |
| 960 | 4 | 1 | JSON | 2.90 |
| 640 | 16 | 1 | JSON | 2.77 |
| 640 | 8 | 2 | JSON | 2.40 |
| 480 | 16 | 1 | JSON | 2.30 |
| 960 | 1 | 1 | Lines | 3.59 |
| 960 | 4 | 1 | Lines | 2.84 |
| 640 | 4 | 1 | Lines | 2.27 |
| 960 | 8 | 1 | Lines | 2.23, 2.17 |
| 960 | 8 | 2 | Lines | 2.34 |

- **Decision:** 960 pixels, 8 photos per request, one request at a time, and numbered lines instead of JSON. Writing takes most of the time, so fewer output tokens help most. Images of 640 and 480 pixels lost details such as readable titles.
- **Full run:** 177 photos took 8 min 17 s, 2.81 seconds each (1,281 per hour), slower than the benchmark.
- **Revisit if:** Strata, the model or the hardware changes. A smaller model that fits the card may be faster.

## 2026-12-19: Local web GUI instead of Tkinter

- **Context:** the GUI must show many thumbnails, follow `DESIGN.md`, and chart speed over time.
- **Decision:** Python's built-in web server on this computer only, opened in the browser. It must check the host, origin and a private token, because it can read photos and start work. A native Windows dialog picks the folder.
- **Alternatives:** Tkinter, which is plainer and weaker at images and charts.
- **Revisit if:** users find a browser tab confusing.

## 2026-12-19: Keep benchmark data for every request

- **Context:** throughput matters, and charts should cover many sessions.
- **Decision:** store images, tokens in and out, timings and speed settings per request in the catalog database. Show images per hour and average tokens per second.

## 2026-12-19: SQLite catalog, with sidecars as the source of truth

- **Context:** collections may hold hundreds of thousands of photos and take many sessions.
- **Decision:** a photo is done when its sidecar has `alt_text`. A SQLite file remembers hashes, generated text, failures and past speed.
- **Alternatives:** an append-only JSONL manifest, which is slow to reload at this size.
- **Revisit if:** the database causes trouble on network drives.

## 2026-12-19: Catalog folder is `_thumbnails`, identified by a marker file

- **Context:** the tool must not scan its own output, or take over a folder that belongs to the user.
- **Decision:** mirror the source tree inside `_thumbnails`. Skip any folder containing the marker file, whatever its name, and refuse to use an existing unmarked folder.
- **Alternatives:** `_alt-text-catalog`; skipping by folder name.
- **Status:** replaced in part by "Thumbnails are not kept" above.

## 2026-12-19: Tune throughput by measurement

- **Context:** below 24 GB of graphics memory, Strata reads images on the processor, and the model thinks at high effort unless told otherwise.
- **Decision:** turn thinking off per request, prepare thumbnails while Strata works, and make image size, batch size and simultaneous requests adjustable. Choose defaults from a benchmark of speed and description quality.
- **Revisit if:** Strata or the model changes.

## 2026-12-19: CSV output as well as sidecars

- **Context:** not everyone uses PicCraft.
- **Decision:** write `alt-text.csv` in the catalog folder.

## 2026-12-19: Python and Pillow; MIT licence

- **Context:** other people should be able to install the tool easily.
- **Decision:** Pillow is the only dependency. The licence matches PicCraft.
