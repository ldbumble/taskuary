// Throwaway: what a person sees, frame by frame, as the app starts and a page opens: a sheet per scene (film-sheet.py).
import { spawn } from "node:child_process"; import { cpSync, mkdirSync, writeFileSync, chmodSync } from "node:fs"; import path from "node:path"; import os from "node:os"; import { fileURLToPath } from "node:url"; import puppeteer from "puppeteer-core";
const here = path.dirname(fileURLToPath(import.meta.url)), repo = path.resolve(here, "..", ".."), sleep = (ms) => new Promise((r) => setTimeout(r, ms)), OUT = process.env.FILM;
const tmp = path.join(os.tmpdir(), "tq-film"), home = path.join(tmp, "home"), user = path.join(tmp, "user"), bin = path.join(tmp, "bin"); for (const d of [user, bin, OUT]) mkdirSync(d, { recursive: true });
const DEMO = !process.env.OPEN_HOME; if (DEMO) mkdirSync(home); else cpSync(process.env.OPEN_HOME, home, { recursive: true });
writeFileSync(path.join(bin, "claude"), `#!/bin/sh\nexec python3 "${path.join(repo, "tests", "fake_claude.py")}" "$@"\n`); chmodSync(path.join(bin, "claude"), 0o755);
const port = 18993, token = "tok", base = `http://127.0.0.1:${port}`;
const env = { ...process.env, PATH: `${bin}:${process.env.PATH}`, HOME: user, TASKUARY_HOME: home, TASKUARY_PORT: String(port), TASKUARY_TOKEN: token, PYTHONUNBUFFERED: "1", ...(DEMO ? { TASKUARY_DEMO: "1" } : { TASKUARY_FIXTURE_FRESH: "1" }) };
const api = (p, body, method = body ? "POST" : "GET") => fetch(base + p, { method, headers: { "Content-Type": "application/json", "X-Taskuary-Token": token }, body: body && JSON.stringify(body) });
spawn("python3", [path.join(here, "fixture_server.py")], { cwd: repo, env, stdio: "ignore" }); for (;;) { try { if ((await api("/api/health")).ok) break; } catch { } await sleep(50); }
await api("/api/setup/first-run/ai", { name: "claude" }); await api("/api/setup/dismiss", { dismissed: true }); await (await api("/api/funnel/pile?fyi=50")).text();
const browser = await puppeteer.launch({ executablePath: "/usr/bin/google-chrome", headless: true, userDataDir: path.join(tmp, "chrome"), args: ["--no-sandbox"] });
const mk = async (w = 1440, h = 900, theme = "light", phone = false) => { const p = await browser.newPage(); await p.setViewport({ width: w, height: h, isMobile: phone, hasTouch: phone, deviceScaleFactor: phone ? 2 : 1 }); await p.evaluateOnNewDocument((t, th) => { if (window === window.top) { localStorage.setItem("taskuary_token", t); localStorage.setItem("taskuary.theme", th); } }, token, theme); return p; };
const film = async (p, name, act, t0, ms = 1600) => { const c = await p.createCDPSession(), got = []; c.on("Page.screencastFrame", (f) => { got.push([f.metadata.timestamp * 1000, f.data]); c.send("Page.screencastFrameAck", { sessionId: f.sessionId }).catch(() => {}); });
  await c.send("Page.startScreencast", { format: "jpeg", quality: 80, everyNthFrame: 1 }); await sleep(120); let t = Date.now(); await act(); t = t0 ? await t0() : t; await sleep(ms); await c.send("Page.stopScreencast"); await c.detach();
  const d = path.join(OUT, name); mkdirSync(d, { recursive: true }); for (const [at, data] of got) if (at - t > -40 && at - t < ms) writeFileSync(path.join(d, `${String(Math.max(0, Math.round(at - t))).padStart(5, "0")}.jpg`), Buffer.from(data, "base64")); console.log("FILM", name, got.map(([at]) => Math.round(at - t)).filter((x) => x > -40).join(" ")); };
const start = async (name, ...how) => { const p = await mk(...how); await p.goto("about:blank"); await film(p, name, () => p.goto(base, { waitUntil: "domcontentloaded" }), () => p.evaluate(() => performance.timeOrigin), 2200); return p; };
const press = async (p, name, sel, n = 0) => { const at = await p.evaluate((s, k) => { const e = [...document.querySelectorAll(s)].filter((x) => x.getBoundingClientRect().width > 0)[k]; const r = e?.getBoundingClientRect(); return r && [r.x + Math.min(r.width / 2, 100), r.y + r.height / 2]; }, sel, n); if (!at) { console.log("FILM nothing to press", sel); return; }
  await p.mouse.move(...at); await sleep(60); await p.mouse.down(); await sleep(60); await film(p, name, () => p.mouse.up(), null, 900); await sleep(400); };
try {
  for (let i = 0; i < 3; i++) { const p = await mk(); await p.goto(base); await sleep(2500); await p.close(); }
  await (await start("1-start-dark", 1440, 900, "dark")).close(); await sleep(800);
  await (await start("2-start-phone", 390, 844, "light", true)).close(); await sleep(800);
  const p = await start("0-start"); await sleep(2500);
  await press(p, "3-new", '[data-tq-sidenav] [data-tq-nav="new"]'); for (const [i, k] of ["reports", "connections", "hub", "settings"].entries()) await press(p, `${i + 4}-${k}`, `[role=tab][data-tq-nav="${k}"]`);
  await press(p, "8-settings-card", '[data-tq-browse="settings"] [data-tq-browse-card]', 1); await press(p, "9-about-you", "[data-tq-profile]"); await press(p, "10-back-to-work", '[data-tq-sidenav] [data-tq-nav="back"]'); await press(p, "11-task", "[data-tq-rail] .tq-pile-row[data-tq-tid]", 2);
} catch (e) { console.log("FILM", e.stack); }
process.exit(0);
