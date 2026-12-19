# Scripts

Tools for making the website's pictures. They need Node.js 22 or later and Google Chrome. Set the `CHROME` environment variable if Chrome is somewhere unusual.

`captures/` is ignored by git, because screenshots can show private photos. Look at every picture before you publish it.

| Script | Purpose |
|---|---|
| `node scripts/capture.mjs "ADDRESS" running` | Photographs a running job. ADDRESS is the private address that the tool prints. Nothing is changed |
| `node scripts/capture.mjs "ADDRESS" setup "D:\Pictures\2026"` | Photographs the setup steps, after counting the folder and checking Strata. Use a tool with no job running |
| `node scripts/annotate.mjs` | Adds labels and arrows, which are listed at the top of the script |
| `python scripts/pictures.py` | Cuts the pictures for the website |

Each capture has two image pixels per page pixel. The `.json` file beside it lists the position of every control as `[left, top, width, height]` in page pixels, so a video can draw its own arrows.
