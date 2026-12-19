# Create Alt Text Using Strata

A Windows utility that writes short alt-text descriptions for a folder of JPEGs, using a vision model that runs on your own computer in [Strata](https://github.com/Niko1221/Strata). Photos are not sent to an outside service.

**Status:** in development. The command line works; the web interface and user guide come next.

## What it does

1. Finds every `.jpg` and `.jpeg` in a folder and its subfolders.
2. Makes a small copy of each photo in memory and sends it to the local model. The copy is not saved.
3. Gets back a one-sentence description.
4. Saves it as `alt_text` in a PicCraft sidecar (`.piccraft.json`) beside the photo, and in a CSV file.

It never changes your photos, and it never replaces alt text that is already there.

## What you need

- Windows 10 or 11
- [Python](https://www.python.org/downloads/) 3.12 or later
- [Strata](https://github.com/Niko1221/Strata), running with a model that can read pictures. It has been tested with Qwen4-35B-A3B Compact on a 12 GB graphics card.

## Set up (once)

Download this project, open PowerShell in its folder, and run:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Run it

Run these commands from the project folder, with your own photo folder in place of `D:\Photos\2026`.

1. Start Strata and wait until the model has loaded. Close PicCraft.

2. Give the tool your Strata key. If you started the model with Strata's terminal tool, `strata launch --show-key` prints it.

   ```powershell
   $env:STRATA_API_KEY = 'paste-the-key-here'
   ```

   This lasts until you close the window. If you skip it, the tool asks for the key each time. Never save the key in this project.

3. Check that Strata is ready:

   ```powershell
   .\.venv\Scripts\python.exe -m create_alt_text check
   ```

4. See how many photos need descriptions. This changes nothing:

   ```powershell
   .\.venv\Scripts\python.exe -m create_alt_text status "D:\Pictures\2026"
   ```

5. Try a few photos first:

   ```powershell
   .\.venv\Scripts\python.exe -m create_alt_text run "D:\Pictures\2026" --limit 16
   ```

6. Describe the rest:

   ```powershell
   .\.venv\Scripts\python.exe -m create_alt_text run "D:\Pictures\2026"
   ```

Press Ctrl+C to stop after the current batch. Run the same command again to continue, or after adding photos.

Descriptions come from an AI model and can be wrong, so review them before you rely on them.

### Options for `run`

| Option | Purpose | Default |
|---|---|---|
| `--limit 100` | Describe at most this many photos | No limit |
| `--image-size 640` | Longest image edge sent to the model. Smaller is faster but loses detail | 960 |
| `--batch-size 4` | Photos per request | 8 |
| `--requests 2` | Requests at the same time, if Strata is set up for it | 1 |
| `--prompt "..."` | Your own instructions for the model | General alt text |
| `--retry-failed` | Try again with photos that failed in three sessions | Off |
| `--quiet` | Show progress without each description | Off |

Add `--help` after `run` to see them all.

## Large collections

Stop at any time and start again later, over as many sessions as you need. Each session checks the sidecars to see which photos are already described, then continues with the rest, including any photos you have added. Moved or renamed photos keep their descriptions, as long as they stay inside the folder you choose.

## What it writes

One `_alt-text` folder inside the folder you choose, not one per subfolder:

| Item | Purpose |
|---|---|
| `alt-text.csv` | Every photo with its status and description, refreshed every few minutes |
| `_data/` | Catalog database with speed history, results log, progress and sidecar backups |

Beside your photos it writes only `.piccraft.json`, its backup `.piccraft.json.bak`, and short-lived temporary files. Close PicCraft while the tool is running.

## Development

After the setup above:

```powershell
.\.venv\Scripts\python.exe -m pip install pytest
.\.venv\Scripts\python.exe -m pytest
```

The tests use a fake Strata server and generated images, so they need no model or graphics card.

See [AGENTS.md](AGENTS.md) for project rules, [tasks.md](tasks.md) for current work, [decisions.md](decisions.md) for design decisions and [DESIGN.md](DESIGN.md) for the website design standard.

## Licence

[MIT](LICENSE)
