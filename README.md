# Create Alt Text Using Strata

A Windows utility that writes short alt-text descriptions for a folder of JPEGs, using a vision model that runs on your own computer in [Strata](https://github.com/Niko1221/Strata). Photos are not sent to an outside service.

**Website:** [peter.beens.ca/create-alt-text-using-strata](https://peter.beens.ca/create-alt-text-using-strata/), with a guide, help and more pictures.

![The web interface during a job, showing progress, speed, time left, and the latest photos with their descriptions](images/progress.png)

## What it does

1. Finds every `.jpg` and `.jpeg` in a folder and its subfolders.
2. Makes a small copy of each photo in memory and sends it to the local model. The copy is not saved.
3. Gets back a one-sentence description.
4. Saves it in either or both of these: a [PicCraft](https://peter.beens.ca/PicCraft/) file (`.piccraft.json`) beside the photo, and one CSV file for the whole folder.

It never changes your photos, and it never replaces alt text that is already there.

## What you need

- Windows 10 or 11
- [Python](https://www.python.org/downloads/) 3.12 or later
- [Strata](https://github.com/Niko1221/Strata) with a model that can read pictures (see step 1)

> [!WARNING]
> The model can use most of your graphics card's memory, depending on the card and the model. Other programs may run slowly during a job.

## Set up (once)

### 1. Install Strata and a model

Skip this if Strata already runs on your computer.

1. Open Strata's [latest release](https://github.com/Niko1221/Strata/releases/latest), then download and run the Windows installer. Its name ends in `windows-x64-setup.exe`.
2. Open Strata. The first time, it shows the engine for your graphics card. Choose **Download**.
3. Choose a model that can read pictures, and leave pictures turned on. Models are large, so the download can take a while.
4. Load the model, and keep Strata open while you use this tool.

This tool was tested with **Qwen4-35B-A3B, Strata Compact** on an NVIDIA RTX 3060 with 12 GB of graphics memory. For other computers, see Strata's guide to [which model fits](https://github.com/Niko1221/Strata/blob/main/docs/MODELS.md#pick-by-memory).

For supported graphics cards, the terminal version and other help, see Strata's [install guide](https://github.com/Niko1221/Strata/blob/main/docs/INSTALL.md) and [troubleshooting](https://github.com/Niko1221/Strata/blob/main/docs/TROUBLESHOOTING.md).

### 2. Download this tool

Choose one way.

**ZIP file (simplest)**

1. On the [project page](https://github.com/pbeens/create-alt-text-using-strata), select **Code**, then **Download ZIP**.
2. Right-click the downloaded file, select **Extract All**, and choose where to keep it.

**GitHub Desktop (easy updates)**

1. Install [GitHub Desktop](https://desktop.github.com/).
2. On the [project page](https://github.com/pbeens/create-alt-text-using-strata), select **Code**, then **Open with GitHub Desktop**.
3. Choose where to keep it, then select **Clone**. To update later, select **Fetch origin**, then **Pull origin**.

**Command line**

With [Git](https://git-scm.com/downloads) installed:

```powershell
git clone https://github.com/pbeens/create-alt-text-using-strata.git
cd create-alt-text-using-strata
```

To update later, run `git pull` in that folder.

### 3. Install what it needs

Open the tool's folder in File Explorer, the one that contains `README.md`. Right-click an empty area, select **Open in Terminal**, and run:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Run it

Run these commands from the project folder, with your own photo folder in place of `D:\Pictures\2026`.

1. Start Strata and wait until the model has loaded. Close [PicCraft](https://peter.beens.ca/PicCraft/).

2. If Strata uses an API key, paste it into the web page when it opens and select **Check Strata**. The browser remembers the key for next time, as plain text in your browser profile. To delete it, clear **Remember this key**. Or set the key in PowerShell before you start the tool there:

   ```powershell
   $env:STRATA_API_KEY = 'paste-the-key-here'
   ```

   This lasts until you close the window. If you started the model with Strata's terminal version, `strata launch --show-key` prints the key. Never save the key in this project.

3. Double-click `start.cmd` in the project folder to open the web interface. You can also start it from PowerShell:

   ```powershell
   .\.venv\Scripts\python.exe -m create_alt_text
   ```

   Your browser opens a page where you choose the folder, start, pause and stop, and see the latest descriptions, the speed and any problems. If it doesn't open, copy the address from the window that the tool runs in. You can close the browser tab while a job runs, but keep that window open.

The page can be opened only on this computer, through the private address that the tool prints.

### If the tool cannot reach Strata

The tool expects Strata at `http://127.0.0.1:47831/v1`, which the desktop app used in our tests. Strata's terminal version normally uses port 8080. Check the address that Strata shows, and add it to the command:

```powershell
.\.venv\Scripts\python.exe -m create_alt_text web --url http://127.0.0.1:8080/v1
```

The `check` and `run` commands below accept `--url` too.

## Or use the terminal

Do steps 1 and 2 above, then:

1. Check that Strata is ready:

   ```powershell
   .\.venv\Scripts\python.exe -m create_alt_text check
   ```

2. See how many photos need descriptions. This changes nothing:

   ```powershell
   .\.venv\Scripts\python.exe -m create_alt_text status "D:\Pictures\2026"
   ```

3. Try a few photos first:

   ```powershell
   .\.venv\Scripts\python.exe -m create_alt_text run "D:\Pictures\2026" --limit 16
   ```

4. Describe the rest:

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
| `--no-piccraft` | Do not write PicCraft files beside the photos. Use it with `status` too | Off |
| `--no-csv` | Do not write the CSV file | Off |
| `--prompt "..."` | Your own instructions for the model | General alt text, with each image treated independently |
| `--retry-failed` | Try again with photos that failed in three sessions | Off |
| `--quiet` | Show progress without each description | Off |

Add `--help` after `run` to see them all.

The standard instructions ask the model to describe each image on its own, without comparing it with the other images in the same request. If a model still refers to another image, set **Photos per request** to `1` (or use `--batch-size 1`).

## Large collections

Stop at any time and start again later, over as many sessions as you need. The tool keeps track of which photos are already described and continues with the rest, including any photos you have added. Moved or renamed photos keep their descriptions, as long as they stay inside the folder you choose.

## What it writes

One `_alt-text` folder inside the folder you choose, not one per subfolder:

| Item | Purpose |
|---|---|
| `alt-text.csv` | Every photo with its status and description, refreshed every few minutes. Optional |
| `_data/` | Catalog database with speed history, results log, progress and sidecar backups |

With [PicCraft](https://peter.beens.ca/PicCraft/) output on, it also writes `.piccraft.json`, its backup `.piccraft.json.bak`, and short-lived temporary files beside your photos. Close [PicCraft](https://peter.beens.ca/PicCraft/) while the tool is running. With it off, nothing is written beside your photos. If you turn it on later, the descriptions you already have are saved there without using the model again.

## Development

After the setup above:

```powershell
.\.venv\Scripts\python.exe -m pip install pytest
.\.venv\Scripts\python.exe -m pytest
```

The tests use a fake Strata server and generated images, so they need no model or graphics card.

See [AGENTS.md](AGENTS.md) for project rules, [tasks.md](tasks.md) for current work, [decisions.md](decisions.md) for design decisions and [DESIGN.md](DESIGN.md) for the website design standard.

The website's source is in [website/](website/README.md), and the tools that make its pictures are in [scripts/](scripts/README.md).

## Licence

[MIT](LICENSE)
