// Throwaway: the search, photographed. node browser/look-search.mjs <out> <name> <width> <theme>
import { mkdir, writeFile } from "node:fs/promises"; import path from "node:path";
const { startHarness } = await import("./harness.mjs");
const [, , out, NAME, W, theme] = process.argv, OUT = path.resolve(out), w = +W, sleep = (ms) => new Promise((r) => setTimeout(r, ms)); await mkdir(OUT, { recursive: true });
const h = await startHarness(), log = [], page = await h.newPage(); page.on("pageerror", (e) => log.push(`pageerror ${e.message}`));
await page.setViewport({ width: w, height: w < 600 ? 844 : 860, deviceScaleFactor: 2 }); await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }]);
const shot = async (n) => { await page.screenshot({ path: path.join(OUT, `s-${n}-${w}-${theme}-${NAME}.png`), captureBeyondViewport: false }); };
const step = async (n, f) => { try { await f(); await shot(n); } catch (e) { log.push(`${n}: ${e.message.slice(0, 200)}`); await shot(`${n}-FAILED`); } };
const box = "[data-tq-search-input]", clear = async (q) => { await page.focus(q); await page.keyboard.down("Control"); await page.keyboard.press("a"); await page.keyboard.up("Control"); await page.keyboard.press("Backspace"); await sleep(200); };
const type = async (t, q = box) => { await clear(q); await page.keyboard.type(t, { delay: 45 }); await sleep(900); };
try {
  await page.evaluateOnNewDocument(() => { try { localStorage.setItem("tq_dev_mode", "1"); } catch {} });
  await page.goto(h.ui, { waitUntil: "domcontentloaded" }); await page.waitForSelector("[data-tq-search-open]", { timeout: 60000 }); await sleep(2500); await shot("home");
  await step("empty", async () => { await page.click("[data-tq-search-open]"); await page.waitForSelector(box); await page.mouse.move(1, 1); await sleep(700); });
  for (const [n, t] of [["today", "tod"], ["word", "budget"], ["person", "erin"], ["common", "invoice"], ["open", "is:open "], ["mail", "is:email invoice"], ["value", "from:"], ["none", "zebra quartz"]]) await step(n, () => type(t));
  await step("picked", async () => { await type("tod"); await page.keyboard.press("Tab"); await sleep(900); });
  await step("showall", async () => { await type("a"); await page.evaluate(() => document.querySelector("[data-tq-search-all=Email]")?.click()); await sleep(900); });
  await step("slash", async () => { await page.keyboard.press("Escape"); await sleep(400); await page.evaluate(() => document.activeElement?.blur()); await page.keyboard.press("/"); await sleep(600); });
  // ...how long from the last key to the rows for it
  for (const t of ["invoice", "budget", "erin"]) { await clear(box); await page.keyboard.type(t.slice(0, -1), { delay: 40 }); await sleep(900);
    const ms = await page.evaluate(async (k) => { const i = document.querySelector("[data-tq-search-input]"), el = i.matches("input") ? i : i.querySelector("input"), t0 = performance.now();
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(el, el.value + k); el.dispatchEvent(new Event("input", { bubbles: true }));
      await new Promise((r) => setTimeout(r, 0));
      while (performance.now() - t0 < 5000) { if (document.querySelector("[data-tq-search-settled=true]")) break; await new Promise((r) => requestAnimationFrame(r)); } return performance.now() - t0; }, t.slice(-1)); log.push(`settled ${t} ${Math.round(ms)} ms`); }
  await page.keyboard.press("Escape"); await sleep(400);
  await page.evaluate(() => fetch("/api/hub", { method: "POST", headers: { "Content-Type": "application/json", "X-Taskuary-Token": localStorage.getItem("taskuary_token") || "" }, body: "{}" }).catch(() => {}));
  log.push("dev " + await page.evaluate(() => fetch("/api/settings", { method: "PATCH", headers: { "Content-Type": "application/json", "X-Taskuary-Token": localStorage.getItem("taskuary_token") || "" }, body: JSON.stringify({ name: "developer_mode", value: "1" }) }).then((r) => String(r.status))));
  const own = "[data-tq-browse-search]", tops = [];
  for (const [k, words] of [["settings", ["mail", "is:", "is:changed ", "zzqxv"]], ["connections", ["goo", "conn", "is:connected ", "weaveworth"]], ["hub", ["import", "is:gotcha "]], ["report=reports", ["weekly", "is:dashboard "]], ["report=skills", ["quarter", "zzqxv"]], ["settings=audit", ["is:"]]]) {
    await page.evaluate((x) => { location.hash = x; }, k); await sleep(2200); const n = k.replace(/^(report|settings)=/, ""); await shot(`page-${n}`);
    tops.push(`${n} ${await page.evaluate((q) => [...document.querySelectorAll(q)].map((e) => { const r = e.parentElement.parentElement.getBoundingClientRect(); return `${Math.round(r.left)},${Math.round(r.top)} ${Math.round(r.width)}x${Math.round(r.height)}`; }).join(" | "), own)}`);
    await step(`own-${n}-focus`, async () => { await page.focus(own); await sleep(500); });
    for (const t of words) await step(`own-${n}-${t.replace(/\W/g, "")}`, () => type(t, own));
    if (["settings", "skills"].includes(n)) await step(`own-${n}-onward`, async () => { await page.focus(own); await type("invoice", own); await page.evaluate(() => document.querySelector("[data-tq-search-on]")?.click()); await sleep(1200); await page.keyboard.press("Escape"); });
    await clear(own).catch(() => {}); await page.evaluate(() => document.activeElement?.blur()); await sleep(300);
    if (n !== "audit") for (const t of [n === "connections" ? "sql" : n === "hub" ? "import" : "mail"]) { await step(`on-${n}-${t}`, async () => { await page.keyboard.press("/"); await page.waitForSelector(box, { timeout: 4000 }); await type(t); }); await page.keyboard.press("Escape"); await sleep(500); } }
  log.push(...tops);
  // ...plain words and Enter: the first thing found, not the filter
  for (const t of ["mail", "tod"]) await step(`fast-${t}`, async () => { await page.evaluate(() => { location.hash = "settings"; }); await sleep(1500); await page.keyboard.press("/"); await page.waitForSelector(box, { timeout: 4000 }); await page.keyboard.type(t, { delay: 20 }); await page.keyboard.press("Enter"); await sleep(2500); log.push(`fast ${t} -> ${await page.evaluate(() => location.hash)}`); });
  // ...and Enter lands on the thing itself
  for (const [n, t, want] of [["setting", "is:setting signature", "settings="], ["skill", "is:skill", "skill="], ["hubpost", "is:hub pyodbc", "hub"], ["connection", "is:connection github", "connector="], ["report", "is:report ageing", ""], ["pagename", "is:page phone", "settings=phone"]])
    await step(`enter-${n}`, async () => { await page.evaluate(() => document.activeElement?.blur()); await page.keyboard.press("/"); await page.waitForSelector(box, { timeout: 4000 }); await type(t); await page.keyboard.press("ArrowDown"); await page.keyboard.press("ArrowUp"); await page.keyboard.press("Enter"); await sleep(2200);
      const at = await page.evaluate(() => location.hash); log.push(`enter ${t} -> ${at}${at.includes(want) ? "" : " WRONG"}`); });
} catch (e) { log.push(`FAILED ${e.message}`); } finally { await writeFile(path.join(OUT, `log-${NAME}-${w}-${theme}.txt`), log.join("\n") + "\n"); console.log(log.join("\n")); await h.close(); }
