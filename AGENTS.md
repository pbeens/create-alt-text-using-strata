# AGENTS

## Purpose

A Windows desktop utility that writes alt text for a folder of JPEGs using a vision model running locally in Strata, and saves it in PicCraft sidecars.

## Scope and deliverables

- Processing module, command line, local web GUI, tests, public documentation and a website.
- JPEG only. Pillow is the only runtime dependency.
- Must handle hundreds of thousands of photos over many sessions.

## Folder map

- `create_alt_text/`: application code. The web interface (`web.py` and `page/`) and command line (`cli.py`) both call `processor.py`.
- `start.cmd`: opens the web interface with a double-click.
- `images/`: screenshots for the README and website. Use only pictures that the owner has approved.
- `tests/`: automated tests with a fake Strata server and generated images.
- `scripts/`: make the website's pictures. `captures/` holds the originals, ignored by git.
- `website/`: Quarto source. Run `quarto render` there to rebuild `docs/`, which is generated; never edit it by hand. Update it when `README.md` changes.

## Safety rules

- Never modify, move, rename, delete or convert a source photo or its metadata.
- In source folders, write only `.piccraft.json`, its backup, short-lived temporary files, and the one catalog folder.
- Never write to a sidecar that is invalid or has a version above 1.
- Preserve existing fields. Replace non-empty `alt_text` only on explicit request.
- Contact only Strata on the local machine by default.
- Never store the API key in the repository, logs or progress files. The server never sends it to the web page. The page may keep a key typed there in the browser's local storage, while **Remember this key** is ticked.
- The web server listens on this computer only. Keep its host, cookie and origin checks on every request.
- Never change folder permissions without asking.
- Never commit photos, thumbnails, sidecars, logs, keys or personal details.
- Ask before using the GPU, creating a remote or pushing.

## Working rules

- Read this file first, then `tasks.md` when work is active.
- Plan non-trivial work in `tasks.md`. Get approval for substantial, risky or structural changes, then record the outcome after verifying it.
- Check `decisions.md` before consequential changes, and record new ones there.
- Log program-related prompts in `prompts.md`: newest first, paraphrased, with timestamp, goal, summary, hostname and agent.
- Follow `DESIGN.md` for the web interface and website. Record intentional differences in `DESIGN.local.md`.
- Keep this file concise and durable. It is not a session log or changelog.
- Update `README.md` and this file when behavior or structure changes, and link new documents from the nearest index.

## Conventions

- In public text and the web page, link PicCraft to <https://peter.beens.ca/PicCraft/>.
- Docstrings use multi-line triple-quoted format.
- Folder names are lowercase kebab-case; Python packages use underscores.
- Shared utilities go in `scripts/`, reusable workflows in `skills/`, and builds in `dist/`. Create each only when needed, with a README.
- Suggest a new skill when a work pattern keeps recurring.

> [!NOTE]
> This project was initialized using the agentic master prompt provided by [AgenticProjectInitializer](https://github.com/pbeens/AgenticProjectInitializer/blob/main/master-prompt.md).
