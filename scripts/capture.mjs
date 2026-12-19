// Takes screenshots of the running web interface. See scripts/README.md.
// Every request that could start, pause or stop a job is blocked.
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const [url, mode, folder] = process.argv.slice(2);
if (!url || !["running", "setup"].includes(mode)) { console.error("Usage: node scripts/capture.mjs ADDRESS running|setup [FOLDER]"); process.exit(1); }
const out = path.resolve(import.meta.dirname, "../captures");
const profile = fs.mkdtempSync(path.join(os.tmpdir(), "capture-"));
fs.mkdirSync(out, { recursive: true });
const chrome = spawn(process.env.CHROME || "C:/Program Files/Google/Chrome/Application/chrome.exe", ["--headless=new", "--remote-debugging-port=9378", `--user-data-dir=${profile}`, "--no-first-run", "--hide-scrollbars", "about:blank"], { stdio: "ignore" });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let page; for (let i = 0; i < 50 && !page; i++) { await sleep(300); try { page = (await (await fetch("http://127.0.0.1:9378/json")).json()).find((t) => t.type === "page"); } catch {} }
const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise((r) => ws.onopen = r);
let n = 0; const wait = new Map();
const send = (method, params = {}) => new Promise((r) => { const id = ++n; wait.set(id, r); ws.send(JSON.stringify({ id, method, params })); });
ws.onmessage = (e) => { const m = JSON.parse(e.data);
  if (m.id) wait.get(m.id)(m);
  else if (m.method === "Fetch.requestPaused") {
    const { requestId, request } = m.params;
    const ok = request.method === "GET" || (mode === "setup" && /\/api\/(folder|check)$/.test(request.url));
    if (!ok) console.log("BLOCKED", request.method, request.url.split("?")[0]);
    send(ok ? "Fetch.continueRequest" : "Fetch.failRequest", ok ? { requestId } : { requestId, errorReason: "Aborted" });
  } };
const js = async (expression) => { const r = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true }); if (r.result.exceptionDetails) console.log("JS", JSON.stringify(r.result.exceptionDetails).slice(0, 300)); return r.result.result?.value; };
const size = (width, height = 900) => send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 2, mobile: false });
// Positions are in CSS pixels; the pictures have two image pixels for each.
const shot = async (name) => {
  const where = await js(`(() => { const o = {}; for (const e of document.querySelectorAll('main [id], header [id], main h2, main h3, .stat, main section, main details, main summary, main label')) { const r = e.getBoundingClientRect(); if (r.width > 2 && r.height > 2) o[e.id ? '#' + e.id : e.tagName.toLowerCase() + ':' + e.textContent.trim().replace(/\\s+/g, ' ').slice(0, 30)] = [r.x, r.y + scrollY, r.width, r.height].map(Math.round); } return { width: innerWidth, height: document.documentElement.scrollHeight, items: o }; })()`);
  const r = await send("Page.captureScreenshot", { captureBeyondViewport: true, clip: { x: 0, y: 0, width: where.width, height: where.height, scale: 1 } });
  fs.writeFileSync(`${out}/${name}.png`, Buffer.from(r.result.data, "base64")); fs.writeFileSync(`${out}/${name}.json`, JSON.stringify(where, null, 1)); console.log(name, where.width, where.height); };
const theme = (t) => js(`document.documentElement.dataset.theme === '${t}' || document.getElementById('theme').click()`);
await send("Page.enable"); await send("Runtime.enable"); await send("Fetch.enable", { patterns: [{ urlPattern: "*" }] }); await size(1200);
await send("Page.navigate", { url }); await sleep(4000); await theme("light");
if (mode === "setup") {
  await sleep(300); await shot("start-light");
  await js(`document.getElementById('folder').value = ${JSON.stringify(folder)}; document.querySelector('#folder-form [type=submit]').click()`); await sleep(6000);
  await js("document.querySelector('#strata-form button').click()"); await sleep(2500);
  await js("document.querySelector('#setup details').open = true; scrollTo(0, 0)"); await sleep(300);
  await shot("ready-light"); await theme("dark"); await sleep(400); await shot("ready-dark");
} else {
  await sleep(1500); await shot("running-light"); await theme("dark"); await sleep(600); await shot("running-dark");
  await theme("light"); await size(390); await sleep(800); await shot("running-phone");
}
await send("Browser.close"); chrome.kill();
await sleep(1000);
fs.rmSync(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 300 });
process.exit(0);
