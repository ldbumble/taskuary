// THE START'S UPDATE POPUP, PRESSED (not a test: nothing here runs in CI). node browser/update-popup.mjs <out folder>
// GitHub and the installer are stood in for at the page's own requests: nothing is downloaded and nothing is swapped.
import path from "node:path";
import { mkdir } from "node:fs/promises";
import { startHarness } from "./harness.mjs";

const OUT = process.argv[2] || path.resolve("update-popup-out"), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const h = await startHarness({ fresh: true });
let bad = 0; const ok = (what, yes, more = "") => { if (!yes) bad += 1; console.log(`${yes ? "ok" : "!!"} ${what} ${more}`); };
const world = { version: "0.5.0.60", started: "2026-12-22 09:00:00", latest: "0.5.0.67", how: "setup", error: null, post: null, posts: 0 };
const opened = async (w, ht, theme = "light") => {
  const page = await h.newPage(); await page.setViewport({ width: w, height: ht }); await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }]);
  page.removeAllListeners("request"); await page.setRequestInterception(true);      // ...the harness answers every request itself: this page's are answered here
  page.on("request", (r) => {
    const p = new URL(r.url()).pathname, say = (body, status = 200) => r.respond({ status, contentType: "application/json", headers: { "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*" }, body: JSON.stringify(body) });
    if (p === "/api/version") return say({ version: world.version, started: world.started });
    if (p !== "/api/update") return r.continue();
    if (r.method() === "OPTIONS") return say({});
    if (r.method() === "GET") return say({ current: world.version, latest: world.latest, newer: world.latest !== world.version, how: world.how, error: world.error, notes: "https://example.com/notes", failed: "" });
    world.posts += 1; return setTimeout(() => (world.post ? say({ detail: world.post }, 422) : say({ restarting: true, how: "setup" })), 600);
  });
  await page.goto(h.ui, { waitUntil: "domcontentloaded" }); await page.waitForSelector("[data-tq-view-switch]", { timeout: 60000 }); await sleep(2000); return page;
};
const up = (page) => page.$eval("[data-tq-update-ask] [role=dialog]", (e) => e.innerText).catch(() => ""), press = (page, k) => page.click(`[data-tq-update-ask] [data-tq-press="${k}"]`);
try {
  await mkdir(OUT, { recursive: true });
  let page = await opened(1440, 900); ok("behind: it asks", /0\.5\.0\.60[\s\S]*0\.5\.0\.67/.test(await up(page))); await page.screenshot({ path: path.join(OUT, "1-asks.png") });
  await press(page, "later"); await sleep(600); ok("Later puts it away", !(await up(page))); ok("and updates nothing", world.posts === 0);
  await page.reload({ waitUntil: "domcontentloaded" }); await sleep(3500); ok("a reload does not ask again", !(await up(page))); await page.close();
  world.started = "2026-12-23 09:00:00"; page = await opened(390, 844, "dark"); ok("the next start asks again (phone, dark)", !!(await up(page))); await page.screenshot({ path: path.join(OUT, "2-phone.png") });
  await page.keyboard.press("Escape"); await sleep(600); ok("Escape puts it away", !(await up(page))); await page.close();
  world.started = "2026-12-24 09:00:00"; world.post = "download stopped short"; page = await opened(1440, 900); await press(page, "update"); await sleep(1200);
  ok("a failed update says why and offers another try", /download stopped short[\s\S]*Try again/.test(await up(page))); await page.screenshot({ path: path.join(OUT, "3-failed.png") });
  world.post = null; await press(page, "update"); await sleep(1000); ok("while it runs it says so", /Reopening/.test(await up(page))); await page.screenshot({ path: path.join(OUT, "4-running.png") });
  await page.keyboard.press("Escape"); await sleep(400); ok("and cannot be put away half way", !!(await up(page)));
  world.version = world.latest; await sleep(6000); ok("the new version opens with nothing to ask", !(await up(page))); await page.close();
  world.version = "0.5.0.60"; world.started = "x1"; world.how = "source"; page = await opened(1440, 900); ok("a source checkout is not asked", !(await up(page))); await page.close();
  world.how = "setup"; world.started = "x2"; world.error = "offline"; page = await opened(1440, 900); ok("nor one that could not check", !(await up(page)));
} finally { await h.close(); }
console.log(bad ? `${bad} found` : "all ok"); process.exit(bad ? 1 : 0);
