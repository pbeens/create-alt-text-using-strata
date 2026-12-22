# Tasks

## Current focus

Stage 6: video

## Next tasks

- [ ] 6. Video, made with Remotion from `captures/`.

## Ideas for later

- Edit descriptions in the browser
- Queue several folders
- A double-click `.exe`
- Optional XMP/XML sidecar output: if the target files are XMP, update only existing sidecars and write `Iptc4xmpCore:AltTextAccessibility` while preserving every other field. Never create missing files; reject malformed or unknown XML, refuse non-empty fields unless explicitly overridden, use backups and atomic verified replacement. Evaluate Rust `craft-metadata` (which merges XMP safely but would need integration) versus an optional ExifTool helper. Confirm the exact XML schema first if the files are not XMP.

## Recently completed

- 2026-12-19: Stage 5, the website, live at <https://peter.beens.ca/create-alt-text-using-strata/>.
- 2026-12-19: Stage 4, the owner tried the web interface and confirmed that it works. Unneeded files and entries were removed.
- 2026-12-19: Stage 3, the local web interface, tested in Chrome with a fake Strata server.
- 2026-12-19: Real test on 177 photos: all described, no errors, originals unchanged. Benchmark results are in `decisions.md`.
- 2026-12-19: Stage 2, the command line (`run`, `status`, `check`).
- 2026-12-19: Stage 1, the processing module, with tests using a fake Strata server and generated photos.
