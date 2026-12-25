// Throwaway: what runs while the app starts, a page opens and the Game is left. Reads an unminified build.
import { spawn } from "node:child_process"; import { cpSync, mkdirSync, writeFileSync, chmodSync } from "node:fs"; import path from "node:path"; import os from "node:os"; import { fileURLToPath } from "node:url"; import puppeteer from "puppeteer-core";
const here = path.dirname(fileURLToPath(import.meta.url)), repo = path.resolve(here, "..", ".."), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const tmp = path.join(os.tmpdir(), "tq-prof"), home = path.join(tmp, "home"), user = path.join(tmp, "user"), bin = path.join(tmp, "bin"); for (const d of [user, bin]) mkdirSync(d, { recursive: true }); cpSync(process.env.OPEN_HOME, home, { recursive: true });
writeFileSync(path.join(bin, "claude"), `#!/bin/sh\nexec python3 "${path.join(repo, "tests", "fake_claude.py")}" "$@"\n`); chmodSync(path.join(bin, "claude"), 0o755);
const port = 18991, token = "tok", base = `http://127.0.0.1:${port}`;
const env = { ...process.env, PATH: `${bin}:${process.env.PATH}`, HOME: user, TASKUARY_HOME: home, TASKUARY_PORT: String(port), TASKUARY_TOKEN: token, PYTHONUNBUFFERED: "1", TASKUARY_FIXTURE_FRESH: "1" };
let log = "", server; const api = (p, body, method = body ? "POST" : "GET") => fetch(base + p, { method, headers: { "Content-Type": "application/json", "X-Taskuary-Token": token }, body: body && JSON.stringify(body) });
const up = async () => { const t = Date.now(); server = spawn("python3", [path.join(here, "fixture_server.py")], { cwd: repo, env }); server.stdout.on("data", (d) => { log += d; }); server.stderr.on("data", (d) => { log += d; }); for (;;) { try { if ((await api("/api/health")).ok) break; } catch { } await sleep(20); } console.log(`PROF server up in ${Date.now() - t} ms`); };
await up(); await api("/api/setup/first-run/ai", { name: "claude" }); await api("/api/setup/dismiss", { dismissed: true });
const browser = await puppeteer.launch({ executablePath: "/usr/bin/google-chrome", headless: true, userDataDir: path.join(tmp, "chrome"), args: ["--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });
const mk = async () => { const page = await browser.newPage(); await page.setViewport({ width: 1440, height: 900 }); await page.evaluateOnNewDocument((t) => { if (window === window.top) localStorage.setItem("taskuary_token", t);
  window.__ev = []; const seen = new Set(); const f = () => { const s = (n, c) => { if (c && !seen.has(n)) { seen.add(n); window.__ev.push(`${Math.round(performance.now())} ${n}`); } };
    s("shell", document.querySelector("#tqTopNav")); s("rail box", document.querySelector("[data-tq-rail]")); s("rail rows", document.querySelector(".tq-pile-row")); s("home panes", document.querySelector(".tq-day-pane")); s("chat box", document.querySelector(".tq-chat-body textarea, .tq-aui-composer"));
    const n = document.querySelectorAll(".MuiCircularProgress-indeterminate").length; if (n !== window.__n) { window.__n = n; window.__ev.push(`${Math.round(performance.now())} spinners ${n}`); } requestAnimationFrame(f); }; requestAnimationFrame(f); }, token); return page; };
const waterfall = async (page, title) => { const r = await page.evaluate(() => ({ ev: window.__ev, nav: performance.getEntriesByType("navigation").map((n) => `html ${Math.round(n.responseStart)}-${Math.round(n.responseEnd)} dcl ${Math.round(n.domContentLoadedEventEnd)}`), fcp: performance.getEntriesByName("first-contentful-paint")[0]?.startTime,
  res: performance.getEntriesByType("resource").map((e) => [Math.round(e.startTime), Math.round(e.requestStart), Math.round(e.responseStart), Math.round(e.responseEnd), e.name.replace(location.origin, "").slice(0, 90), e.encodedBodySize]) }));
  console.log(`PROF == ${title}: ${r.nav} fcp ${Math.round(r.fcp)}`); for (const e of r.ev) console.log(`PROF   ${e}`); for (const e of r.res) console.log(`PROF   ${e[0]} sent ${e[1]} first ${e[2]} done ${e[3]}  ${e[5]} B ${e[4]}`); };
const prof = async (page, title, act, ms) => { const c = await page.createCDPSession(); await c.send("Profiler.enable"); await c.send("Profiler.setSamplingInterval", { interval: 500 }); await c.send("Profiler.start"); await act(); await sleep(ms); const { profile } = await c.send("Profiler.stop"); await c.detach();
  const byId = new Map(profile.nodes.map((n) => [n.id, n])), parent = new Map(); for (const n of profile.nodes) for (const k of n.children || []) parent.set(k, n.id);
  const self = new Map(), total = new Map(), nm = (n) => `${n.callFrame.functionName || "(anon)"} ${n.callFrame.url.split("/").pop()}:${n.callFrame.lineNumber + 1}`;
  profile.samples.forEach((id, i) => { const dt = (profile.timeDeltas[i + 1] ?? 0) / 1000, n = byId.get(id); self.set(nm(n), (self.get(nm(n)) || 0) + dt); const seen = new Set(); for (let k = id; k; k = parent.get(k)) { const x = nm(byId.get(k)); if (!seen.has(x)) { seen.add(x); total.set(x, (total.get(x) || 0) + dt); } } });
  const top = (m, n) => [...m].filter(([k]) => !/^\((idle|root)/.test(k)).sort((a, b) => b[1] - a[1]).slice(0, n).map(([k, v]) => `PROF   ${v.toFixed(0).padStart(6)} ${k}`).join("\n");
  console.log(`PROF == ${title} SELF\n${top(self, 28)}\nPROF == ${title} TOTAL\n${top(total, 60)}`); };
const trace = async (page, title, act, ms) => { const f = path.join(tmp, "trace.json"); await page.tracing.start({ path: f, categories: ["devtools.timeline", "v8", "disabled-by-default-v8.compile", "loading", "blink.user_timing"] }); await act(); await sleep(ms); await page.tracing.stop();
  const { traceEvents: E } = JSON.parse((await import("node:fs")).readFileSync(f, "utf8")); const main = E.filter((e) => e.name === "EvaluateScript" && e.ph === "X").sort((a, b) => b.dur - a.dur)[0]; const pid = main?.pid, tid = main?.tid;
  const nav = E.filter((e) => e.name === "navigationStart" && e.pid === pid).pop()?.ts || E.find((e) => e.ts)?.ts; console.log(`PROF == ${title} TRACE`);
  for (const e of E.filter((e) => e.ph === "X" && e.pid === pid && e.dur > 6000 && !/^(RunTask|ThreadControllerImpl|Scheduler)/.test(e.name)).sort((a, b) => a.ts - b.ts)) console.log(`PROF   ${((e.ts - nav) / 1000).toFixed(0).padStart(5)} +${(e.dur / 1000).toFixed(0).padStart(4)} ${e.tid === tid ? "main" : "off "} ${e.name} ${JSON.stringify(e.args?.data?.url || e.args?.data?.functionName || e.args?.data?.cacheConsumeOptions || e.args?.fileName || "").slice(0, 90)} ${e.args?.data?.cacheRejected ?? ""}`); };
try {
  for (let i = 0; i < 3; i++) { const p = await mk(); await p.goto(base, { waitUntil: "domcontentloaded" }); await sleep(2500); await p.close(); }
  { const p = await mk(); await p.goto("about:blank"); await trace(p, "start", () => p.goto(base, { waitUntil: "domcontentloaded" }), 2000); await p.close(); }
  for (const t of ["very first start", "second", "third"]) { const p = await mk(); await p.goto(base, { waitUntil: "domcontentloaded" }); await sleep(t === "very first start" ? 7000 : 3500); await waterfall(p, t); await p.close(); }
  { const p = await mk(); await p.goto("about:blank"); await prof(p, "start", () => p.goto(base, { waitUntil: "domcontentloaded" }), 2500);
    const press = (s) => p.evaluate((x) => { const e = [...document.querySelectorAll(x)].find((y) => y.getBoundingClientRect().width > 0); e?.click(); return !!e; }, s);
    await press('[data-tq-sidenav] [data-tq-nav="new"]'); await sleep(600);
    for (const k of ["reports", "connections", "hub", "settings"]) await prof(p, `open ${k}`, () => press(`[role=tab][data-tq-nav="${k}"]`), 700);
    await press('[data-tq-sidenav] [data-tq-nav="back"]'); await sleep(500);
    await prof(p, "game", () => press('[data-tq-view="game"]'), 5000); await prof(p, "leave game", () => press('[data-tq-view="chat"]'), 4000); await p.close(); }
  server.kill("SIGKILL"); await sleep(300); await up(); { const p = await mk(); await p.goto(base, { waitUntil: "domcontentloaded" }); await sleep(6000); await waterfall(p, "start right after the server started"); }
} catch (e) { console.log("PROF", e.stack); }
console.log(log.split("\n").filter((l) => /\((\d{3,})ms\)/.test(l)).slice(0, 40).map((l) => `PROF SLOW ${l.slice(60, 200)}`).join("\n"));
process.exit(0);
