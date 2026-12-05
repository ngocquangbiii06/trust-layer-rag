// Drive headless Edge over CDP (Node 22+ built-in WebSocket) and save the console screenshots.
// Usage, with the demo running on 127.0.0.1:8010:  node docs/assets/app/capture.mjs docs/assets/app
import { spawn } from "node:child_process";
import { writeFileSync, mkdirSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const OUT = process.argv[2] || ".";
const URL = "http://127.0.0.1:8010/";
const EDGE = process.env.EDGE_PATH || "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const PORT = 9333;
const PROFILE = mkdtempSync(join(tmpdir(), "edge-cdp-"));
mkdirSync(OUT, { recursive: true });

const edge = spawn(EDGE, [
  "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
  "--no-default-browser-check", `--user-data-dir=${PROFILE}`,
  `--remote-debugging-port=${PORT}`, "--window-size=1280,800", "about:blank",
], { stdio: "ignore" });

const sleep = ms => new Promise(r => setTimeout(r, ms));

async function target() {
  for (let i = 0; i < 50; i++) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json();
      const page = list.find(t => t.type === "page");
      if (page) return page.webSocketDebuggerUrl;
    } catch {}
    await sleep(200);
  }
  throw new Error("no CDP target");
}

const ws = new WebSocket(await target());
await new Promise(r => ws.addEventListener("open", r, { once: true }));
let id = 0;
const pending = new Map();
ws.addEventListener("message", ev => {
  const msg = JSON.parse(ev.data);
  if (msg.id && pending.has(msg.id)) {
    pending.get(msg.id)(msg);
    pending.delete(msg.id);
  }
});
const send = (method, params = {}) => new Promise((res, rej) => {
  const n = ++id;
  pending.set(n, m => (m.error ? rej(new Error(method + ": " + m.error.message)) : res(m.result)));
  ws.send(JSON.stringify({ id: n, method, params }));
});
const evaluate = async expr => (await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true })).result.value;

async function shot(name, clip) {
  const params = { format: "png" };
  if (clip) Object.assign(params, { clip: { ...clip, scale: 1 }, captureBeyondViewport: true });
  const { data } = await send("Page.captureScreenshot", params);
  writeFileSync(join(OUT, name), Buffer.from(data, "base64"));
  console.log("saved", name);
}

async function waitResult() {
  for (let i = 0; i < 150; i++) {
    const busy = await evaluate(`document.getElementById("out").getAttribute("aria-busy")`);
    const hasLoading = await evaluate(`!!document.querySelector("#out .loading-panel")`);
    if (busy === "false" && !hasLoading) return;
    await sleep(200);
  }
  throw new Error("result timeout");
}

async function clickSampleAndShoot(sampleId, name) {
  await evaluate(`window.scrollTo(0,0); document.querySelector('[data-sample-id="${sampleId}"]').click(); true`);
  await waitResult();
  await sleep(600);
  const box = await evaluate(`(() => { const g = document.getElementById("legal-samples").getBoundingClientRect();
    const r = document.getElementById("out").getBoundingClientRect();
    return { top: g.top + window.scrollY - 44, bottom: r.bottom + window.scrollY + 20 }; })()`);
  const top = Math.max(0, Math.floor(box.top));
  const height = Math.min(Math.ceil(box.bottom - top), 1500);
  await shot(name, { x: 200, y: top, width: 880, height });
  console.log(sampleId, JSON.stringify(box));
}

await send("Page.enable");
await send("Runtime.enable");
await send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });
await send("Page.navigate", { url: URL });
for (let i = 0; i < 50; i++) {
  if (await evaluate(`document.readyState === "complete" && !!document.querySelector('[data-sample-id]')`)) break;
  await sleep(200);
}
await sleep(800);
await shot("01-console-home.png", { x: 200, y: 0, width: 880, height: 770 });
await clickSampleAndShoot("legal-amend", "02-answer-with-citation.png");
await clickSampleAndShoot("legal-abstain", "03-declined-out-of-scope.png");

ws.close();
edge.kill();
process.exit(0);
