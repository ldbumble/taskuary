// Throwaway: every menu, dialog, drawer and pop-up note a press opens, photographed and measured. node browser/look-pops.mjs <out> <name> <theme> <width> <part>
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
const { startHarness } = await import("./harness.mjs");
const [, , out, NAME = "new", theme = "light", w = "1440", part = "0"] = process.argv, OUT = path.resolve(out), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
await mkdir(OUT, { recursive: true });
const h = await startHarness(), page = await h.newPage(), log = [];
page.on("pageerror", (e) => log.push(`pageerror ${e.message}`));
await page.setViewport({ width: +w, height: 900, deviceScaleFactor: 2 }); await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }]);
const POPS = ".MuiPopover-root .MuiPaper-root, .MuiDialog-root .MuiPaper-root, .MuiDrawer-root .MuiPaper-root, .MuiSnackbar-root, .MuiAutocomplete-popper, .MuiPopper-root:not([role=tooltip])";
const SKIP = /quit|delete|send|approve|merge|sign in|log ?in|connect$|restart|wipe|reset|remove|dismiss|forget|upload|attach|export|download|record|voice|open in|folder/i;
const seen = new Set(), t0 = Date.now(); let n = 0;
const go = async (x) => { await page.keyboard.press("Escape"); await page.evaluate((v) => { if (location.hash === `#${v}`) location.hash = "x"; location.hash = v; }, x); await sleep(1500); };
const measure = () => page.evaluate((sel) => [...document.querySelectorAll(sel)].filter((e) => e.getBoundingClientRect().width > 0).map((e) => {
  const c = getComputedStyle(e), b = e.getBoundingClientRect(), at = (q) => { const x = e.querySelector(q); if (!x) return null; const s = getComputedStyle(x), r = x.getBoundingClientRect(); return `${s.fontSize}/${s.fontWeight} pad ${s.padding} h${Math.round(r.height)}`; };
  return { cls: e.className.toString().match(/Mui(Menu|Dialog|Drawer|Popover|Snackbar|Autocomplete|Popper)[\w-]*/)?.[0], box: [b.x, b.y, b.width, b.height].map(Math.round).join(" "), radius: c.borderRadius, shadow: c.boxShadow.slice(0, 70), title: at(".MuiDialogTitle-root"), content: at(".MuiDialogContent-root"), actions: at(".MuiDialogActions-root"),
    items: [...new Set([...e.querySelectorAll("[role=menuitem],[role=option]")].map((x) => `${getComputedStyle(x).fontSize} h${Math.round(x.getBoundingClientRect().height)}`))].slice(0, 6), btn: at(".MuiButton-root"), text: e.innerText.slice(0, 60).replace(/\n/g, " / ") };
}), POPS);
if (part === "9") {
  const log9 = log, shot = async (n) => { await page.mouse.move(1, 1); await sleep(350); log9.push(`${n} | ${JSON.stringify(await measure())}`); await page.screenshot({ path: path.join(OUT, `x-${n}-${theme}-${w}-${NAME}.png`), captureBeyondViewport: false }); };
  const press = async (q) => { const b = typeof q === "string" ? await page.$(q) : await page.evaluateHandle((s) => [...document.querySelectorAll("button,[role=button],[role=combobox],input[type=checkbox]")].find((e) => e.getBoundingClientRect().width > 0 && new RegExp(s, "i").test(`${e.getAttribute("aria-label") || ""}|${e.title || ""}|${e.innerText || ""}`)), q.source); await b.click(); await sleep(500); };
  const step = async (n, f) => { try { await f(); await shot(n); } catch (e) { log.push(`${n}: ${e.message.slice(0, 160)}`); } await page.keyboard.press("Escape"); await sleep(350); };
  try { await page.goto(h.ui, { waitUntil: "domcontentloaded" }); await page.waitForSelector("[data-tq-tid]", { timeout: 60000 }); await sleep(2500);
    const id = await page.evaluate(() => document.querySelector("[data-tq-tid]").getAttribute("data-tq-tid"));
    await step("quit", () => press("[data-tq-quit-open]")); await step("bell", () => press(/failures|failing/)); await step("search", () => press(/^Search everything/)); await step("bug", () => press(/Report a problem/));
    await step("filter", () => press(/Filter the rail/)); await go(`task=${id}`); await step("remind", () => press(/Put the task away/)); await step("change", () => press(/Change ▾|Split or merge/)); await step("ai", () => press(/Working on|hand it/)); await step("share", () => press(/Email this result|Share/));
    await go("hub"); await step("order", () => press(/^most valuable|^.*most valuable/)); await step("export", async () => { await press(/as one zip for another/); await page.evaluate(() => document.querySelector("details summary")?.click()); }); await step("write", () => press(/write one/));
    await go("settings=policies"); await step("rules-menu", () => press(/Ignore — keep it/)); await step("delete", () => press(/delete|remove/)); await go("settings=config"); await step("saved", async () => { await press("input[type=checkbox]"); });
    await go("report=new-agent"); await step("report", () => press(/claude|model|every|daily/)); await go("new-task"); await step("new", () => sleep(10));
  } finally { await writeFile(path.join(OUT, `log-pops-x-${theme}-${NAME}.txt`), `${log.join("\n")}\n`); await h.close(); } process.exit(0);
}
const ROUTES = [["", "tasks", "board"], ["TASK0", "TASK1", "TASK2", "TASK3"], ["settings", "settings=config", "settings=agents", "settings=docs", "settings=policies", "settings=usage"], ["connector=github", "connector=outlook", "connector=gmail", "hub", "reports", "report=new-agent", "new-task"]][+part];
try {
  await page.goto(h.ui, { waitUntil: "domcontentloaded" }); await page.waitForSelector("[data-tq-tid]", { timeout: 60000 }); await sleep(2500);
  const ids = await page.evaluate(() => [...new Set([...document.querySelectorAll("[data-tq-tid]")].map((e) => e.getAttribute("data-tq-tid")))]);
  for (const r0 of ROUTES) {
    const r = r0.startsWith("TASK") ? `task=${ids[+r0.slice(4) * 2]}` : r0; await go(r);
    for (let i = 0; i < 70 && Date.now() - t0 < 900000; i++) {
      const b = await page.evaluate((i, sel) => { const all = [...document.querySelectorAll("button,[role=button],[role=combobox]")].filter((e) => { const x = e.getBoundingClientRect(); return x.width > 0 && x.height > 0 && x.y >= 0 && x.y < innerHeight && !e.disabled && !e.closest(sel); });
        const e = all[i]; if (!e) return null; const x = e.getBoundingClientRect(); return { l: (e.getAttribute("aria-label") || e.title || e.innerText || e.getAttribute("role") || "?").slice(0, 50).replace(/\n/g, " "), x: x.x + x.width / 2, y: x.y + x.height / 2, row: !!e.closest("[data-tq-tid]") }; }, i, POPS);
      if (!b) break;
      const key = `${b.l}`; if (seen.has(key) || SKIP.test(b.l)) continue; seen.add(key);
      try {
        const h0 = await page.evaluate(() => location.hash); await page.mouse.click(b.x, b.y); await sleep(550);
        const m = await measure();
        if (m.length) { const name = `${String(++n).padStart(2, "0")}-${b.l.replace(/[^\w]+/g, "-").slice(0, 28)}`; await page.mouse.move(1, 1); await sleep(150);
          await page.screenshot({ path: path.join(OUT, `p${part}-${name}-${theme}-${w}-${NAME}.png`), captureBeyondViewport: false }); log.push(`${r || "home"} | ${name} | ${JSON.stringify(m)}`);
          await page.keyboard.press("Escape"); await sleep(300); if ((await measure()).length) { await page.keyboard.press("Escape"); await sleep(300); } }
        if ((await page.evaluate(() => location.hash)) !== h0 || !m.length) await go(r);
      } catch (e) { log.push(`${r} ${b.l}: ${e.message.slice(0, 120)}`); await go(r).catch(() => {}); }
    }
  }
} finally { await writeFile(path.join(OUT, `log-pops-${part}-${theme}-${NAME}.txt`), `${log.join("\n")}\n`); console.log(log.length, "notes"); await h.close(); }
