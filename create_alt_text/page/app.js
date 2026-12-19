"use strict";

const $ = (id) => document.getElementById(id);
const STATES = {
  ready: "Ready", scanning: "Looking for photos", running: "Running", paused: "Paused",
  finished: "Finished", stopped: "Stopped", unavailable: "Stopped by a problem", error: "Stopped by a problem",
};
const MEASURES = [["images", "Images described"], ["tokens_in", "Tokens in (read)"], ["tokens_out", "Tokens out (written)"]];
let state = null;
// The page itself holds the standard values, which a test keeps the same as the tool's.
const defaults = { prompt: $("prompt").value };
let history = null;
let busy = false;
let closed = false;
let shownResults = "";
let shownErrors = "";

// Saved choices are a convenience, so a browser that refuses storage is fine.
const saved = {
  get(name) { try { return localStorage.getItem(name); } catch { return null; } },
  set(name, value) { try { localStorage.setItem(name, value); } catch { /* not kept */ } },
  remove(name) { try { localStorage.removeItem(name); } catch { /* nothing kept */ } },
};

async function call(path, body) {
  const options = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  };
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error("The tool is not answering. Check that its window is still open.");
  }
  const text = await response.text();
  let data;
  try { data = JSON.parse(text); } catch { throw new Error(text || "Unexpected reply."); }
  if (!response.ok) throw new Error(data.error || "Something went wrong.");
  return data;
}

function notify(message) {
  if ($("notice").textContent !== message) showText($("notice"), message);
  $("notice").hidden = !message;
}

function number(value) {
  return value === null || value === undefined ? "–" : Math.round(value).toLocaleString();
}

function duration(seconds) {
  if (seconds === null || seconds === undefined) return "–";
  const minutes = Math.round(seconds / 60);
  if (minutes < 1) return "< 1 min";
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  return hours < 48 ? `${hours} h ${minutes % 60} min` : `${Math.floor(hours / 24)} d ${hours % 24} h`;
}

function element(name, text, className) {
  const item = document.createElement(name);
  if (text !== undefined) item.textContent = text;
  if (className) item.className = className;
  return item;
}

// Show text that may mention PicCraft, with the name as a link.
function showText(target, text) {
  const pieces = text.split(/\b(PicCraft)\b/).map((piece) => {
    if (piece !== "PicCraft") return piece;
    const link = element("a", piece);
    link.href = "https://peter.beens.ca/PicCraft/";
    link.target = "_blank";
    link.rel = "noopener";
    return link;
  });
  target.replaceChildren(...pieces);
  return target;
}

function showProgress(progress) {
  $("progress").hidden = !progress;
  if (!progress) return;
  const waiting = { pause: "Pausing after this batch", stop: "Stopping after this batch" }[state.waiting_for];
  $("state").textContent = (state.active && waiting) || STATES[progress.state] || progress.state;
  $("job-folder").textContent = state.folder;
  const share = progress.total ? progress.described / progress.total * 100 : 0;
  // Round down, so 100% means that every photo is done.
  $("percent").textContent = `${share < 10 ? Math.floor(share * 10) / 10 : Math.floor(share)}%`;
  $("bar").max = Math.max(progress.total, 1);
  $("bar").value = progress.described;
  const parts = [`${number(progress.described)} of ${number(progress.total)} photos described`, `${number(progress.remaining)} to do`];
  if (progress.failed) parts.push(`${number(progress.failed)} failed`);
  if (progress.blocked) parts.push(`${number(progress.blocked)} in folders that cannot be saved to`);
  $("counts").textContent = parts.join(" · ");
  $("recent").textContent = number(state.recent_per_hour);
  // Until this run has results, the processor reports the average of earlier ones.
  $("average-label").textContent = progress.described_now ? "This run" : "Earlier runs";
  $("average").textContent = number(progress.images_per_hour);
  $("left").textContent = progress.remaining ? duration(progress.seconds_left) : "None";
  const running = state.active && progress.state === "running" && progress.seconds_left;
  $("finish").textContent = running ? "until about " + new Date(Date.now() + progress.seconds_left * 1000)
    .toLocaleString(undefined, { weekday: "short", hour: "numeric", minute: "2-digit" }) : "at the average speed";
  $("tokens-in").textContent = number(progress.tokens_in_per_second);
  $("tokens-out").textContent = number(progress.tokens_out_per_second);
}

function showResults(items) {
  const key = items.map((item) => item.id).join();
  $("latest").hidden = !items.length;
  if (key === shownResults) return;
  shownResults = key;
  $("results").replaceChildren(...items.map((item) => {
    const entry = element("li");
    if (item.image) {
      const image = element("img");
      image.src = `/api/image/${item.id}`;
      image.alt = item.text;
      entry.append(image);
    } else {
      entry.append(element("div", "Same as an earlier photo", "no-image"));
    }
    entry.append(element("p", item.text), element("small", item.path));
    return entry;
  }));
}

function showErrors(items, count) {
  const key = `${count}:${items.length}`;
  $("problems").hidden = !items.length;
  if (key === shownErrors) return;
  shownErrors = key;
  $("problems-title").textContent = `Problems (${count.toLocaleString()})`;
  $("errors").replaceChildren(...items.map((item) => {
    const entry = element("li");
    entry.append(element("strong", item.path), showText(element("span"), item.message));
    return entry;
  }));
}

function showControls() {
  const progress = state.progress;
  const active = state.active;
  const paused = active && (progress?.state === "paused" || state.waiting_for === "pause");
  $("setup").hidden = active;
  $("start-note").textContent = !progress ? "Choose a photo folder first."
    : progress.remaining ? `${number(progress.remaining)} photos need descriptions.`
      : progress.total ? "No photos are waiting for descriptions." : "No JPEG photos were found in this folder.";
  const anyOutput = $("piccraft").checked || $("csv-output").checked;
  if (!anyOutput) $("start-note").textContent = "Choose at least one output.";
  $("close-note").hidden = !$("piccraft").checked;
  $("start").disabled = busy || !anyOutput || !progress?.remaining;
  $("start").textContent = progress?.described && progress.remaining ? "Continue" : "Start";
  $("pause").hidden = $("stop").hidden = !active;
  $("pause").textContent = paused ? "Resume" : "Pause";
  $("pause").dataset.action = paused ? "resume" : "pause";
  $("pause").disabled = $("stop").disabled = state.waiting_for === "stop";
  $("csv").hidden = !state.csv;
  $("retry").hidden = active || !anyOutput;
  for (const form of ["folder-form", "strata-form"]) {
    for (const control of $(form).elements) control.disabled = active || busy;
  }
  $("key").placeholder = state.has_key ? "A key is already set" : "Paste the key from Strata";
}

function show(next) {
  const folderChanged = next.folder !== state?.folder;
  state = next;
  if (folderChanged && next.folder) $("folder").value = next.folder;
  notify(next.active ? "" : next.problem || "");
  showProgress(next.progress);
  showResults(next.latest);
  showErrors(next.errors, next.error_count);
  showControls();
  if (folderChanged) loadHistory();
}

function bucketLabel(seconds, bucket) {
  const date = new Date(seconds * 1000);
  return bucket >= 86400 ? date.toLocaleDateString(undefined, { month: "short", day: "numeric" })
    : date.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
}

function showHistory() {
  const any = history && history.rows.length;
  $("history").hidden = !state?.folder || !history;
  if (!history) return;
  const found = new Map(history.rows.map((row) => [row.start, row]));
  const unit = { 300: "per 5 minutes", 3600: "per hour", 86400: "per day" }[history.bucket];
  const times = Array.from({ length: history.count }, (_, index) => history.start + index * history.bucket);
  const charts = $("charts");
  charts.replaceChildren();
  if (!any) {
    charts.append(element("p", "Nothing was processed in this period.", "muted"));
  } else {
    Charts.drawAll(charts, MEASURES.map(([name, title]) => ({
      title: `${title}, ${unit}`,
      points: times.map((time) => ({ label: bucketLabel(time, history.bucket), value: found.get(time)?.[name] || 0 })),
    })));
  }
  const head = element("tr");
  for (const title of ["Starting", ...MEASURES.map((measure) => measure[1])]) {
    const cell = element("th", title);
    cell.scope = "col";
    head.append(cell);
  }
  $("history-table").replaceChildren(head, ...history.rows.map((row) => {
    const line = element("tr");
    line.append(element("td", bucketLabel(row.start, history.bucket)));
    for (const [name] of MEASURES) line.append(element("td", row[name].toLocaleString()));
    return line;
  }));
}

async function loadHistory() {
  try {
    history = await call(`/api/history?range=${$("range").value}`);
    // Redrawing would remove a tooltip that someone is reading.
    if (!document.querySelector(".chart svg:hover")) showHistory();
  } catch { /* the state request reports connection problems */ }
}

async function refresh() {
  if (closed) return;
  try {
    show(await call("/api/state"));
  } catch (error) {
    if (!closed) notify(error.message);
  }
}

// Run one action, with the buttons off, then show the result or the problem.
async function act(work) {
  if (busy) return;
  busy = true;
  if (state) showControls();
  let message = "";
  try { await work(); } catch (error) { message = error.message; }
  busy = false;
  await refresh();
  if (message) notify(message);
}

function wholeNumber(id) {
  const text = $(id).value.trim();
  if (!text) return undefined;
  const value = Number(text);
  if (!Number.isInteger(value)) throw new Error("Options must be whole numbers.");
  return value;
}

function start(retry) {
  return act(async () => {
    await call("/api/start", {
      limit: wholeNumber("limit"), batch_size: wholeNumber("batch_size"), requests: wholeNumber("requests"),
      max_edge: Number($("max_edge").value), prompt: $("prompt").value, retry_failed: retry,
      piccraft: $("piccraft").checked, csv: $("csv-output").checked,
    });
    saved.set("prompt", $("prompt").value === defaults.prompt ? "" : $("prompt").value);
  });
}

// Offer the standard instructions only after they have been changed.
function showPromptButton() {
  $("reset-prompt").hidden = $("prompt").value.trim() === defaults.prompt;
}

function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  $("theme").setAttribute("aria-pressed", String(theme === "dark"));
}

$("theme").addEventListener("click", () => {
  const theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  setTheme(theme);
  saved.set("theme", theme);
});
$("pick").addEventListener("click", () => act(() => {
  $("folder-note").textContent = "Choose a folder in the window that opens. It may be behind this one.";
  return call("/api/pick", { piccraft: $("piccraft").checked }).finally(() => { $("folder-note").textContent = "Subfolders are included. Your photos are never changed."; });
}));
$("folder-form").addEventListener("submit", (event) => {
  event.preventDefault();
  act(() => call("/api/folder", { folder: $("folder").value, piccraft: $("piccraft").checked }));
});
// Send a key to the tool, and keep it in this browser only once Strata has accepted it.
function checkStrata(key) {
  return act(async () => {
    $("strata-note").textContent = "Checking…";
    try {
      const { model } = await call("/api/check", { key });
      if (key && $("remember-key").checked) saved.set("key", key);
      $("key").value = "";
      $("strata-note").textContent = `Strata is ready. Model: ${model}`;
    } catch (error) {
      $("strata-note").textContent = error.message;
    }
  });
}
$("strata-form").addEventListener("submit", (event) => {
  event.preventDefault();
  checkStrata($("key").value.trim());
});
$("remember-key").checked = saved.get("remember-key") !== "off";
$("remember-key").addEventListener("change", () => {
  saved.set("remember-key", $("remember-key").checked ? "on" : "off");
  if (!$("remember-key").checked) saved.remove("key");
});
for (const id of ["piccraft", "csv-output"]) {
  $(id).checked = saved.get(id) !== "off";
  $(id).addEventListener("change", () => {
    saved.set(id, $(id).checked ? "on" : "off");
    if (state) showControls();
    // What counts as done depends on whether PicCraft files are wanted.
    if (id === "piccraft" && state?.folder) act(() => call("/api/folder", { folder: state.folder, piccraft: $(id).checked }));
  });
}
$("start").addEventListener("click", () => start(false));
$("retry").addEventListener("click", () => start(true));
$("pause").addEventListener("click", () => act(() => call(`/api/${$("pause").dataset.action}`, {})));
$("stop").addEventListener("click", () => act(() => call("/api/stop", {})));
$("csv").addEventListener("click", () => act(() => call("/api/csv", {})));
$("reset-prompt").addEventListener("click", () => {
  $("prompt").value = defaults.prompt;
  saved.set("prompt", "");
  showPromptButton();
  $("prompt").focus();
});
$("prompt").addEventListener("input", showPromptButton);
$("range").addEventListener("change", loadHistory);
$("quit").addEventListener("click", async () => {
  if (!confirm("Close the tool? A running job stops after its current batch, and you can continue it later.")) return;
  try {
    await call("/api/quit", {});
    closed = true;
    notify("The tool is closing. You can close this tab.");
  } catch (error) { notify(error.message); }
});
let resizing;
window.addEventListener("resize", () => { clearTimeout(resizing); resizing = setTimeout(showHistory, 150); });

showText($("close-note"), $("close-note").textContent);
setTheme(saved.get("theme") || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"));
$("prompt").value = saved.get("prompt") || defaults.prompt;
showPromptButton();
if (location.protocol === "file:") {
  // Opened as a file, the page has no tool behind it, so say how to start it.
  for (const control of document.querySelectorAll("main button, main input, main select, main textarea")) control.disabled = true;
  $("quit").hidden = true;
  notify("This is only the page's file, so it cannot do anything. Double-click start.cmd in the project folder to open the working page.");
} else {
  refresh().then(() => {
    // A key that the tool already has, such as one set in PowerShell, comes first.
    if (state && !state.has_key && saved.get("key")) checkStrata(saved.get("key"));
  });
  setInterval(() => { if (!busy) refresh(); }, 1500);
  setInterval(() => { if (state?.active) loadHistory(); }, 15000);
}
