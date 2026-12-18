// Takes the tutorial's screenshots in headless Chrome. Run by
// `manage.py tutorial_shots`, which starts the server and writes the job:
// node tutorial_shots.mjs <job.json>. The job: {chrome, base, port, cookies:
// {member, superadmin}, cookie_name, out, places: {placeholder: value},
// setup: [{path, run}], shots: {name: spec}} (core/tutorial.py SETUP and
// SHOTS; "{town}" in a path or script becomes places.town). The setup steps
// run first, once, as the member: each opens its page and runs its script,
// which may submit a form (the next page is waited for). Writes <out>/<name>.webp and <out>/shots.json, keeping the entries
// of shots not taken this time.
import { spawn } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync, existsSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const job = JSON.parse(readFileSync(process.argv[2], "utf-8"));
const WIDTH = 1280, HEIGHT = 1000, SCALE = 2;
const profile = mkdtempSync(join(tmpdir(), "tutorial-shots-"));
const chrome = spawn(job.chrome, ["--headless=new", `--remote-debugging-port=${job.port}`, `--user-data-dir=${profile}`,
  "--force-color-profile=srgb", "--hide-scrollbars", "about:blank"], { stdio: "ignore" });
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

let target;
for (let i = 0; i < 60 && !target; i++) {
  await sleep(250);
  try {
    target = (await (await fetch(`http://127.0.0.1:${job.port}/json/list`)).json()).find((t) => t.type === "page");
  } catch { /* not up yet */ }
}
if (!target) { console.error("Chrome did not start."); chrome.kill(); process.exit(1); }
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((resolve) => ws.addEventListener("open", resolve));
let counter = 0;
const waiting = {}, listeners = [];
ws.addEventListener("message", (event) => {
  const message = JSON.parse(event.data);
  if (message.id && waiting[message.id]) { waiting[message.id](message); delete waiting[message.id]; }
  if (message.method) listeners.forEach((listen) => listen(message));
});
const send = (method, params = {}) => new Promise((resolve) => {
  const n = ++counter;
  waiting[n] = resolve;
  ws.send(JSON.stringify({ id: n, method, params }));
});
const loaded = () => new Promise((resolve) => {
  const listen = (m) => { if (m.method === "Page.loadEventFired") { listeners.splice(listeners.indexOf(listen), 1); resolve(); } };
  listeners.push(listen);
});
const evaluate = async (expression) => {
  const reply = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
  if (reply.result.exceptionDetails) throw new Error(reply.result.exceptionDetails.exception?.description || "script failed");
  return reply.result.result.value;
};

// Runs in the page: the clip and the marks of one shot, in CSS pixels of
// the whole page.
const MEASURE = (spec) => `(async () => {
  await document.fonts.ready;
  const spec = ${JSON.stringify(spec)};
  const find = (selector) => {
    const [base, text] = selector.split("::text=");
    const all = [...document.querySelectorAll(base)];
    const el = text ? all.find((el) => el.textContent.trim().startsWith(text)) : all[0];
    // A hidden element (a folded menu) is as good as missing.
    return el && el.getClientRects().length && el.getBoundingClientRect().width ? el : undefined;
  };
  const box = (el) => { const r = el.getBoundingClientRect();
    return { l: r.left + scrollX, t: r.top + scrollY, r: r.right + scrollX, b: r.bottom + scrollY }; };
  const missing = [];
  const measure = () => spec.clip.map((selector) => find(selector)).filter(Boolean).map(box);
  spec.clip.forEach((selector) => { if (!find(selector)) missing.push(selector); });
  let boxes = measure();
  // Room on the left for the marks when the content starts at the window's
  // edge (a narrow window, where the side menu folds away); not when the
  // side menu itself is in the picture.
  const inMain = spec.clip.map((selector) => find(selector)).filter((el) => el && el.closest("main")).map(box);
  const room = inMain.length === boxes.length ? 50 - Math.min(...boxes.map((b) => b.l)) : 0;
  if (room > 0) {
    const main = document.querySelector("main");
    main.style.paddingLeft = (parseFloat(getComputedStyle(main).paddingLeft) + room) + "px";
    boxes = measure();
  }
  const clip = { l: Math.min(...boxes.map((b) => b.l)) - 46, t: Math.min(...boxes.map((b) => b.t)) - 14,
                 r: Math.max(...boxes.map((b) => b.r)) + 40, b: Math.max(...boxes.map((b) => b.b)) + 14 };
  clip.l = Math.max(0, clip.l); clip.t = Math.max(0, clip.t);
  clip.r = Math.min(document.documentElement.scrollWidth, clip.r);
  if (spec.most) clip.b = Math.min(clip.b, clip.t + spec.most);
  const width = clip.r - clip.l, height = clip.b - clip.t;
  const marks = spec.marks.map(([number, selector, closest, side]) => {
    let el = find(selector);
    if (el && closest) el = el.closest(closest);
    if (!el) { missing.push(selector); return null; }
    const b = box(el);
    const x = side === "before" ? b.l - 24 : side === "after" ? b.r + 24 : side === "end" ? b.r - 16 : (b.l + b.r) / 2;
    const middle = side === "center" || side === "end";
    const y = middle ? (b.t + b.b) / 2 : side === "above" ? b.t - 16 : b.t + Math.min(13, (b.b - b.t) / 2);
    return [number, +(100 * (x - clip.l) / width).toFixed(2), +(100 * (y - clip.t) / height).toFixed(2)];
  }).filter(Boolean);
  return { clip: { x: clip.l, y: clip.t, width, height }, marks, missing };
})()`;

const fill = (text) => text.replace(/\{(\w+)\}/g, (all, key) => (key in job.places ? String(job.places[key]) : all));
const settle = (promise, ms) => Promise.race([promise, sleep(ms)]);

const file = join(job.out, "shots.json");
const result = existsSync(file) ? JSON.parse(readFileSync(file, "utf-8")) : {};
let failed = false;
await send("Page.enable");
await send("Network.enable");
await send("Emulation.setDeviceMetricsOverride", { width: WIDTH, height: HEIGHT, deviceScaleFactor: SCALE, mobile: false });
await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value: "light" }] });
for (const step of job.setup || []) {
  await send("Network.clearBrowserCookies");
  await send("Network.setCookie", { name: job.cookie_name, value: job.cookies.member, url: job.base + "/" });
  let done = loaded();
  await send("Page.navigate", { url: job.base + fill(step.path) });
  await done;
  await sleep(400);
  if (step.run) {
    done = loaded();
    await evaluate(fill(step.run));
    await settle(done, 60000);  // a form sent: wait for the next page
    await sleep(400);
  }
  console.log(`set up: ${fill(step.path)}`);
}
for (const [name, spec] of Object.entries(job.shots)) {
  await send("Network.clearBrowserCookies");
  await send("Emulation.setDeviceMetricsOverride", { width: spec.width || WIDTH, height: HEIGHT, deviceScaleFactor: SCALE,
                                                     mobile: false });
  await send("Network.setCookie", { name: job.cookie_name, value: job.cookies[spec.as || "member"], url: job.base + "/" });
  const done = loaded();
  await send("Page.navigate", { url: job.base + fill(spec.path) });
  await done;
  await sleep(600);
  // The floating page arrows are not part of any page's content.
  await evaluate("document.head.insertAdjacentHTML('beforeend', '<style>.page-arrows{display:none!important}</style>')");
  if (spec.prepare) { await evaluate(fill(spec.prepare)); await sleep(spec.wait || 700); }
  const measured = await evaluate(MEASURE(spec));
  if (measured.missing.length) {
    console.error(`${name}: not found on the page: ${measured.missing.join(", ")}`);
    failed = true;
    continue;
  }
  const shot = await send("Page.captureScreenshot", { format: "webp", quality: 88, captureBeyondViewport: true,
                                                      clip: { ...measured.clip, scale: 1 } });
  writeFileSync(join(job.out, `${name}.webp`), Buffer.from(shot.result.data, "base64"));
  result[name] = { image: `tutorial/${name}.webp`, width: Math.round(measured.clip.width),
                   height: Math.round(measured.clip.height), marks: measured.marks };
  console.log(`${name}: ${Math.round(measured.clip.width)} x ${Math.round(measured.clip.height)}, ${measured.marks.length} marks`);
}
writeFileSync(file, JSON.stringify(result, null, 1) + "\n");
ws.close();
chrome.kill();
await sleep(500);
try { rmSync(profile, { recursive: true, force: true }); } catch { /* Chrome may still hold it */ }
process.exit(failed ? 1 : 0);
