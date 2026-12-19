// Draws labels and arrows on the pictures in captures/. See scripts/README.md.
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { pathToFileURL } from "node:url";

const captures = path.resolve(import.meta.dirname, "../captures");
const BAND = 92; // Room for the labels above and below the picture

// Positions are in page pixels, as in the .json file beside each picture.
// Each label: [text, left edge, width, "top" or "bottom", arrow points ending at the target].
const pictures = {
  "setup-arrows": { from: "ready-light", clip: [56, 110, 1088, 354], labels: [
    ["Where your photos are", 270, 190, "top", [[390], [390, 237]]],
    ["Only if Strata uses a key", 640, 210, "top", [[745], [745, 237]]],
    ["What to save: either or both", 960, 184, "top", [[1085], [1085, 218]]],
    ["Shows how many still need descriptions", 310, 224, "bottom", [[422], [422, 365], [262, 365]]],
    ["Checks that the model is ready", 678, 200, "bottom", [[778], [778, 350], [610, 350]]],
    ["Starts, or continues where you stopped", 944, 200, "bottom", [[1100], [1100, 400], [944, 400]]],
  ] },
  "options-arrows": { from: "ready-light", clip: [56, 474, 1088, 304], labels: [
    ["Empty means all. Try 20 first.", 160, 170, "top", [[300], [300, 551]]],
    ["Smaller is faster, but loses detail", 420, 180, "top", [[560], [560, 551]]],
    ["How many photos are sent together", 690, 180, "top", [[830], [830, 551]]],
    ["Keep 1, unless Strata is set up for more", 950, 190, "top", [[1090], [1090, 551]]],
    ["What the model is asked to write. Change it to suit your photos.", 340, 520, "bottom", [[600], [600, 762]]],
  ] },
  "progress-arrows": { from: "running-light", clip: [56, 110, 1088, 328], labels: [
    ["Described so far, in all sessions", 330, 220, "top", [[440], [440, 243]]],
    ["Pause, or stop and continue another day", 730, 220, "top", [[893], [893, 133]]],
    ["Every photo in one list", 976, 168, "top", [[1066], [1066, 133]]],
    ["Recent speed", 81, 195, "bottom", [[178], [178, 415]]],
    ["Average since you pressed Start", 292, 195, "bottom", [[389], [389, 415]]],
    ["Estimated from that average", 503, 195, "bottom", [[600], [600, 415]]],
    ["How fast the model reads", 713, 195, "bottom", [[810], [810, 415]]],
    ["How fast it writes", 924, 195, "bottom", [[1021], [1021, 415]]],
  ] },
};

function draw({ from, clip: [x, y, width, height], labels }) {
  const full = JSON.parse(fs.readFileSync(path.join(captures, `${from}.json`)));
  const arrows = labels.map(([, , , side, points]) => points.map(([px, py]) =>
    [px - x, py === undefined ? (side === "top" ? BAND - 24 : BAND + height + 24) : py - y + BAND].join(",")).join(" "));
  const boxes = labels.map(([text, left, w, side]) => {
    const place = side === "top" ? `bottom:${height + BAND + 24}px` : `top:${height + BAND + 24}px`;
    return `<div style="left:${left - x}px;width:${w}px;${place}"><span>${text}</span></div>`;
  });
  return `<!DOCTYPE html><meta charset="utf-8"><style>
    @font-face { font-family: SG; src: url("${pathToFileURL(path.resolve(captures, "../website/assets/fonts/space-grotesk.woff2"))}"); font-weight: 300 700; }
    body { position: relative; width: ${width}px; height: ${height + 2 * BAND}px; margin: 0; background: #fbfaf7; overflow: hidden; }
    .shot { position: absolute; top: ${BAND}px; width: ${width}px; height: ${height}px; background: url("${from}.png") -${x}px -${y}px / ${full.width}px ${full.height}px; }
    svg { position: absolute; inset: 0; } polyline { fill: none; stroke: #a65335; stroke-width: 3; stroke-linejoin: round; }
    div[style] { position: absolute; text-align: center; }
    span { display: inline-block; padding: 5px 10px; border-radius: 6px; background: #f3dfd5; color: #7d3825; font: 600 16px/1.25 SG, sans-serif; text-wrap: balance; }
  </style><div class="shot"></div><svg width="${width}" height="${height + 2 * BAND}">
    <defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto"><path d="M0 0L10 5L0 10z" fill="#a65335"/></marker></defs>
    ${arrows.map((points) => `<polyline points="${points}" marker-end="url(#a)"/>`).join("")}</svg>${boxes.join("")}`;
}

const chromePath = process.env.CHROME || "C:/Program Files/Google/Chrome/Application/chrome.exe";
const profile = fs.mkdtempSync(path.join(os.tmpdir(), "annotate-"));
for (const [name, picture] of Object.entries(pictures)) {
  const page = path.join(captures, `${name}.html`);
  fs.writeFileSync(page, draw(picture));
  await new Promise((resolve) => spawn(chromePath, ["--headless=new", `--user-data-dir=${profile}`, "--no-first-run",
    "--allow-file-access-from-files", "--hide-scrollbars", "--force-device-scale-factor=2", `--window-size=${picture.clip[2]},${picture.clip[3] + 2 * BAND}`,
    `--screenshot=${path.join(captures, `${name}.png`)}`, pathToFileURL(page).href], { stdio: "ignore" }).on("exit", resolve));
  fs.rmSync(page);
  console.log(name);
}
fs.rmSync(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 300 });
