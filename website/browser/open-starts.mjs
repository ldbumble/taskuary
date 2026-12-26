// Throwaway: what a person sees, frame by frame, as the app starts and a page opens: a sheet per scene (film-sheet.py).
import { spawn } from "node:child_process"; import { cpSync, mkdirSync, writeFileSync, chmodSync } from "node:fs"; import path from "node:path"; import os from "node:os"; import { fileURLToPath } from "node:url"; import puppeteer from "puppeteer-core";

// Throwaway: the app opened again and again, the master's and the branch's turn about in one Chrome on one computer, filmed: when a person first
// sees anything, and when the screen is as it stays (film-starts.py reads the frames)
const here = path.dirname(fileURLToPath(import.meta.url)), sleep = (ms) => new Promise((r) => setTimeout(r, ms)), OUT = process.env.FILM, CPU = +(process.env.CPU || 1), N = +(process.env.REPEATS || 8);
const repos = { old: process.env.OLD, new: process.env.NEW }, tmp = path.join(os.tmpdir(), "tq-starts"), token = "tok", DEMO = !process.env.OPEN_HOME; let port = 18993;
const mkbase = async (k) => {
  const home = path.join(tmp, k, "home"), user = path.join(tmp, k, "user"), bin = path.join(tmp, k, "bin"), repo = repos[k], p = (port += 1), base = `http://127.0.0.1:${p}`; for (const d of [user, bin]) mkdirSync(d, { recursive: true });
  if (DEMO) mkdirSync(home); else cpSync(process.env.OPEN_HOME, home, { recursive: true });
  writeFileSync(path.join(bin, "claude"), `#!/bin/sh\nexec python3 "${path.join(repo, "tests", "fake_claude.py")}" "$@"\n`); chmodSync(path.join(bin, "claude"), 0o755);
  const env = { ...process.env, PATH: `${bin}:${process.env.PATH}`, HOME: user, PYTHONPATH: repo, TASKUARY_HOME: home, TASKUARY_PORT: String(p), TASKUARY_TOKEN: token, PYTHONUNBUFFERED: "1", ...(DEMO ? { TASKUARY_DEMO: "1" } : { TASKUARY_FIXTURE_FRESH: "1" }) };
  const api = (u, b) => fetch(base + u, { method: b ? "POST" : "GET", headers: { "Content-Type": "application/json", "X-Taskuary-Token": token }, body: b && JSON.stringify(b) });
  spawn("python3", [path.join(repo, "website/browser/fixture_server.py")], { cwd: repo, env, stdio: "ignore" }); for (;;) { try { if ((await api("/api/health")).ok) break; } catch { } await sleep(50); }
  await api("/api/setup/first-run/ai", { name: "claude" }); await api("/api/setup/dismiss", { dismissed: true }); await (await api("/api/funnel/pile?fyi=50")).text(); return base; };
const bases = { old: await mkbase("old"), new: await mkbase("new") };
const browser = await puppeteer.launch({ executablePath: "/usr/bin/google-chrome", headless: true, userDataDir: path.join(tmp, "chrome"), args: ["--no-sandbox"] });
const once = async (k, n, keep) => {
  const p = await browser.newPage(); await p.setViewport({ width: 1440, height: 900 }); await p.evaluateOnNewDocument((t) => { if (window === window.top) localStorage.setItem("taskuary_token", t); }, token);
  if (CPU > 1) await p.emulateCPUThrottling(CPU); await p.goto("about:blank"); const c = await p.createCDPSession(), got = [];
  c.on("Page.screencastFrame", (f) => { got.push([f.metadata.timestamp * 1000, f.data]); c.send("Page.screencastFrameAck", { sessionId: f.sessionId }).catch(() => {}); });
  await c.send("Page.startScreencast", { format: "jpeg", quality: 70, everyNthFrame: 1 }); await sleep(150); if (process.env.SLOW) { const net = await p.createCDPSession(); await net.send("Fetch.enable", { patterns: [{ urlPattern: "*/api/funnel/pile*", requestStage: "Response" }] }); net.on("Fetch.requestPaused", (e) => setTimeout(() => net.send("Fetch.continueRequest", { requestId: e.requestId }).catch(() => {}), +process.env.SLOW)); } await p.goto(bases[k], { waitUntil: "domcontentloaded" }); const t0 = await p.evaluate(() => performance.timeOrigin); await sleep(CPU > 1 ? 6500 : 3500); await c.send("Page.stopScreencast");
  if (keep) { const d = path.join(OUT, `${k}-${String(n).padStart(2, "0")}`); mkdirSync(d, { recursive: true }); for (const [at, data] of got) if (at >= t0) writeFileSync(path.join(d, `${String(Math.round(at - t0)).padStart(5, "0")}.jpg`), Buffer.from(data, "base64")); }
  await p.close(); await sleep(600); };
for (const k of ["old", "new", "old", "new"]) await once(k, 0, false);
for (let n = 0; n < N; n++) for (const k of n % 2 ? ["old", "new"] : ["new", "old"]) await once(k, n, true);
process.exit(0);
