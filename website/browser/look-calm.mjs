// Throwaway: empty pages, shadows and the Setup button. node browser/look-calm.mjs <out> <old|new> <width> <light|dark>
import { mkdir, writeFile } from "node:fs/promises"; import path from "node:path"; const { startHarness } = await import("./harness.mjs");
const OUT = path.resolve(process.argv[2]), NAME = process.argv[3], W = +process.argv[4], theme = process.argv[5], sleep = (ms) => new Promise((r) => setTimeout(r, ms)); await mkdir(OUT, { recursive: true });
const h = await startHarness(), log = [];
const EMPTY = [["/api/sources", { data: [] }], ["/api/hub/about", {}], ["/api/hub", { data: [], topics: [], count: { posts: 0 } }], ["/api/skills", { data: [], deleted: [] }], ["/api/tasks", { data: [] }], ["/api/board/notes", { data: [] }], ["/api/trash", { data: [] }], ["/api/removed", { data: [] }]];
const open = async (rules, hash = "") => { const page = await h.newPage(); page.on("pageerror", (e) => /localStorage/.test(e.message) || log.push(`pageerror ${e.message}`));
  await page.setViewport({ width: W, height: W < 600 ? 844 : 900, deviceScaleFactor: 2 }); await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }]);
  await page.evaluateOnNewDocument((rs) => { const J = JSON.parse; JSON.parse = (t, r) => { const v = J(t, r); if (v && typeof v === "object" && "developer_mode" in v) v.developer_mode = true; return v; };
    const P = XMLHttpRequest.prototype, op = P.open; P.open = function (m, u, ...a) { this.__u = String(u).split("?")[0]; return op.call(this, m, u, ...a); };
    for (const k of ["responseText", "response"]) { const d = Object.getOwnPropertyDescriptor(P, k); Object.defineProperty(P, k, { ...d, get() { const r = this.readyState === 4 && rs.find(([u]) => (this.__u || "").endsWith(u)); return r ? JSON.stringify(r[1]) : d.get.call(this); } }); } }, rules);
  await page.goto(h.ui, { waitUntil: "domcontentloaded" }); await page.waitForSelector(".tq-chat-body", { timeout: 60000 }); await sleep(2200); if (hash) await go(page, hash); return page; };
const go = async (page, x, wait = 1800) => { await page.evaluate((v) => { location.hash = v; }, x); await sleep(wait); await page.mouse.move(1, 1); await sleep(200); };
const shot = (page, n, clip) => page.screenshot({ path: path.join(OUT, `${n}-${W}-${theme}-${NAME}.png`), captureBeyondViewport: false, ...(clip ? { clip } : {}) });
const step = async (n, f) => { try { await f(); } catch (e) { log.push(`${n}: ${e.message.slice(0, 200)}`); } };
const box = (page, sel, pad = 14) => page.evaluate((s, p) => { const e = [...document.querySelectorAll(s)].find((x) => x.getBoundingClientRect().width > 0 && x.getBoundingClientRect().top >= 0 && x.getBoundingClientRect().bottom <= innerHeight); if (!e) return null; const r = e.getBoundingClientRect(); return { x: Math.max(0, r.x - p), y: Math.max(0, r.y - p), width: Math.min(r.width + 2 * p, 460), height: Math.min(r.height + 2 * p, 260), cx: r.x + r.width / 2, cy: r.y + r.height / 2, shadow: getComputedStyle(e).boxShadow }; }, sel, pad);
const clip = ({ x, y, width, height }) => ({ x, y, width, height });
const search = async (page, words) => { const i = await page.evaluateHandle(() => [...document.querySelectorAll("input,[role=combobox],[contenteditable=true]")].find((e) => /^Search (Connections|Settings|Reports|Hub)/.test(e.getAttribute("aria-label") || e.placeholder || "") && e.getBoundingClientRect().width > 0)); await i.asElement().click(); await page.keyboard.type(words, { delay: 15 }); await sleep(1500); };
try {
  let page = await open(EMPTY);
  for (const [n, x] of [["hub", "hub"], ["reports", "report"], ["routines", "report=workflows"], ["dashboards", "report=dashboards"], ["skills", "report=skills"]]) await step(n, async () => { await go(page, x); await shot(page, `a-${n}`); });
  await step("conn-none", async () => { await go(page, "connections"); await search(page, "zorblatt billing"); await shot(page, "a-conn-none"); });
  await step("settings-none", async () => { await go(page, "settings"); await search(page, "zorblatt"); await shot(page, "a-settings-none"); });
  await step("tasks", async () => { await go(page, "tasks", 2500); await shot(page, "a-tasks");
    for (const f of ["Later", "Upcoming", "Put away", "Done"]) { const b = await page.evaluateHandle((t) => [...document.querySelectorAll("div,button,span")].find((e) => e.children.length <= 1 && new RegExp(`^${t}\\b`).test(e.textContent.trim()) && e.getBoundingClientRect().width > 0 && e.getBoundingClientRect().width < 160 && e.getBoundingClientRect().left < 420 && getComputedStyle(e).cursor === "pointer"), f); if (!b.asElement()) continue; await b.asElement().click(); await sleep(900); await shot(page, `a-tasks-${f.toLowerCase().replace(" ", "-")}`); } });
  await step("wall", async () => { await go(page, "board", 2500); const b = await page.evaluateHandle(() => [...document.querySelectorAll("div,button")].find((e) => /^(Notes|Wall|Agent notes)$/.test(e.textContent.trim()) && e.getBoundingClientRect().width > 0)); if (b.asElement()) { await b.asElement().click(); await sleep(1200); } await shot(page, "a-wall"); });
  await page.close();
  for (const [n, st] of [["left", { left: 2, todo: "connect your email", dismissed: false }], ["away", { left: 2, todo: "connect your email", dismissed: true }], ["done", { left: 0 }]]) await step(`setup-${n}`, async () => {
    page = await open([["/api/setup", st]]); const bar = { x: W < 600 ? 0 : W - 760, y: 0, width: W < 600 ? W : 760, height: 64 }; await shot(page, `c-setup-${n}`, bar);
    log.push(`setup ${n} ${JSON.stringify(await box(page, "[data-tq-setup-open],[data-tq-setup-chip]", 0))}`);
    let hit = -1; for (let i = 0; i < 30 && hit < 0; i++) { await page.keyboard.press("Tab"); if (await page.evaluate(() => !!document.activeElement?.closest("[data-tq-setup-open],[data-tq-setup-chip]"))) hit = i + 1; } log.push(`setup ${n} reached by Tab: ${hit}`);
    if (hit > 0) { await sleep(200); await shot(page, `c-setup-${n}-focus`, bar); if (n === "done") { await page.keyboard.press("Enter"); await sleep(2500); await shot(page, "c-setup-opened"); await shot(page, "c-setup-return", bar); } } await page.close(); });
  page = await open([]);
  for (const [n, hash, sel] of [["conn-card", "connections=Email", "[data-tq-card]"], ["button", "report", ".MuiButton-contained"], ["report-row", "report", "[data-tq-report-row],[data-tq-source]"], ["doc", "about=docs", "[data-tq-card]"]]) await step(`hover-${n}`, async () => {
    await go(page, hash, 2200); const b = await box(page, sel, 22); if (!b) throw Error("none"); await shot(page, `d-${n}-rest`, clip(b)); await page.mouse.move(b.cx, b.cy); await sleep(500); const o = await box(page, sel, 22); log.push(`hover ${n} ${b.shadow} -> ${o.shadow}`); await shot(page, `d-${n}-hover`, clip(b)); });
  for (const x of ["about", "about=docs", "about=memory", "reports", "hub"]) await step(`page-${x}`, async () => { await go(page, x); await shot(page, `e-${x.replace("=", "-")}`); });
} catch (e) { log.push(`FAILED ${e.stack}`); } finally { await writeFile(path.join(OUT, `log-${W}-${theme}-${NAME}.txt`), `${log.join("\n")}\n`); console.log(log.join("\n")); await h.close(); }
