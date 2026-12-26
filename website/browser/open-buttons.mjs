// Throwaway: what a person sees, frame by frame, as the app starts and a page opens: a sheet per scene (film-sheet.py).
import { spawn } from "node:child_process"; import { cpSync, mkdirSync, writeFileSync, chmodSync } from "node:fs"; import path from "node:path"; import os from "node:os"; import { fileURLToPath } from "node:url"; import puppeteer from "puppeteer-core";
const here = path.dirname(fileURLToPath(import.meta.url)), repo = path.resolve(here, "..", ".."), sleep = (ms) => new Promise((r) => setTimeout(r, ms)), OUT = process.env.FILM;
const tmp = path.join(os.tmpdir(), "tq-film"), home = path.join(tmp, "home"), user = path.join(tmp, "user"), bin = path.join(tmp, "bin"); for (const d of [user, bin]) mkdirSync(d, { recursive: true });
const FILMX=0, DEMO = !process.env.OPEN_HOME; if (DEMO) mkdirSync(home); else cpSync(process.env.OPEN_HOME, home, { recursive: true });
writeFileSync(path.join(bin, "claude"), `#!/bin/sh\nexec python3 "${path.join(repo, "tests", "fake_claude.py")}" "$@"\n`); chmodSync(path.join(bin, "claude"), 0o755);
const port = 18993, token = "tok", base = `http://127.0.0.1:${port}`;
const env = { ...process.env, PATH: `${bin}:${process.env.PATH}`, HOME: user, TASKUARY_HOME: home, TASKUARY_PORT: String(port), TASKUARY_TOKEN: token, PYTHONUNBUFFERED: "1", ...(DEMO ? { TASKUARY_DEMO: "1" } : { TASKUARY_FIXTURE_FRESH: "1" }) };
const api = (p, body, method = body ? "POST" : "GET") => fetch(base + p, { method, headers: { "Content-Type": "application/json", "X-Taskuary-Token": token }, body: body && JSON.stringify(body) });
spawn("python3", [path.join(here, "fixture_server.py")], { cwd: repo, env, stdio: "ignore" }); for (;;) { try { if ((await api("/api/health")).ok) break; } catch { } await sleep(50); }
await api("/api/setup/first-run/ai", { name: "claude" }); await api("/api/setup/dismiss", { dismissed: true }); await (await api("/api/funnel/pile?fyi=50")).text();
const browser = await puppeteer.launch({ executablePath: "/usr/bin/google-chrome", headless: true, userDataDir: path.join(tmp, "chrome"), args: ["--no-sandbox"] });
const mk = async (w = 1440, h = 900, theme = "light", phone = false) => { const p = await browser.newPage(); await p.setViewport({ width: w, height: h, isMobile: phone, hasTouch: phone, deviceScaleFactor: phone ? 2 : 1 }); await p.evaluateOnNewDocument((t, th) => { if (window === window.top) { localStorage.setItem("taskuary_token", t); localStorage.setItem("taskuary.theme", th); } }, token, theme); return p; };

const pg = await mk(); await pg.goto(base); await sleep(3500);
const open = async (n) => {
  const at = await pg.evaluate((k) => { const e = document.querySelectorAll("[data-tq-rail] .tq-pile-row[data-tq-tid]")[k]; const r = e.getBoundingClientRect(); window.__rh = []; window.__bt = []; return [r.x + 80, r.y + 8]; }, n);
  await pg.mouse.move(...at); await sleep(80); await pg.mouse.down(); await sleep(50);
  await pg.evaluate(() => { document.addEventListener("click", () => { const t0 = window.__t0 = performance.now(); let last = "";
    const look = () => { const b = [...document.querySelectorAll("[data-tq-verb]")].filter((x) => x.getBoundingClientRect().width > 0).map((x) => x.dataset.tqVerb + (x.disabled ? "-" : "+")).join(" "); if (b !== last) { last = b; window.__bt.push([Math.round(performance.now() - t0), b]); } if (performance.now() - t0 < 2000) requestAnimationFrame(look); }; look(); }, { once: true, capture: true }); });
  await pg.mouse.up(); await sleep(2300);
  const [bt, rh] = await pg.evaluate(() => [window.__bt, (window.__rh || []).map(([t, ...r]) => [Math.round(t - window.__t0), ...r])]);
  console.log("PROF task row", n); for (const x of bt) console.log("PROF   buttons", ...x); let l = ""; for (const [t, ...r] of rh) { const k = JSON.stringify(r); if (k !== l) console.log("PROF   hold", t, k.slice(0, 420)); l = k; } };
for (const n of [2, 5, 7, 3]) await open(n);
process.exit(0);
