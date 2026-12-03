// WALK 6's WIDTH JUMP, REPRODUCED (not a test). node browser/width-repro.mjs [out.json]
// A chat task whose agent handed him a sign-in on its page, opened afresh (a reload): the chat's width read every frame for 8 s from the
// first paint. The browser's read answers 600 ms late, as a real Chrome's can. More than one width is the finding (walk 6: 811 -> 361 px).
import { existsSync } from "node:fs";
import { writeFile } from "node:fs/promises";

const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
process.env.TASKUARY_FIXTURE_GALLERY = "1";
if (process.platform === "win32") { process.env.TASKUARY_BROWSER_PLAIN_ENV ||= "1"; if (existsSync(CHROME)) process.env.TASKUARY_BROWSER_EXECUTABLE ||= CHROME; }
const { startHarness } = await import("./harness.mjs");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const h = await startHarness({ fresh: true });
const fx = (p, body) => fetch(`${h.fixtureApi}/api/fixture/gallery/${p}`, { method: "POST", headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token },
  body: JSON.stringify(body) }).then((r) => r.json());
try {
  const t = await fx("task", { title: "Download the October statement", ask: "Get the October statement from the vendor portal." }); await sleep(1100);
  await fx("session", { taskId: t.taskId, url: "https://portal.vendor.example/login" });
  await fx("signin", { taskId: t.taskId, site: "portal.vendor.example", name: "Vendor portal" });
  const page = await h.newPage();
  page.off("request", page.fixtureRequestGuard);
  page.on("request", (r) => (/\/api\/terminals\/[^/]+\/browser$/.test(new URL(r.url()).pathname) ? setTimeout(() => page.fixtureRequestGuard(r), 600) : page.fixtureRequestGuard(r)));
  await page.setViewport({ width: 1280, height: 900 });
  await page.evaluateOnNewDocument(() => {
    window.__w = []; const t0 = performance.now();
    const f = () => { const v = document.querySelector("[data-tq-task-page] .tq-aui-viewport");
      const layout = document.querySelector("[data-tq-browser-layout]")?.getAttribute("data-tq-browser-layout") || "";
      if (v) { const w = Math.round(v.getBoundingClientRect().width), last = window.__w[window.__w.length - 1];
        if (!last || last.w !== w || last.layout !== layout) window.__w.push({ t: Math.round(performance.now() - t0), w, layout }); }
      requestAnimationFrame(f); };
    requestAnimationFrame(f);
  });
  await page.goto(`${h.ui}/#task=${t.taskId}`, { waitUntil: "domcontentloaded" }); await sleep(6000);
  await page.reload({ waitUntil: "domcontentloaded" }); await sleep(8000);
  const got = await page.evaluate(() => window.__w), widths = [...new Set(got.map((x) => x.w))];
  console.log(widths.length === 1 ? `ONE WIDTH ${widths[0]} (${got[0].layout})` : `JUMPED ${got.map((x) => `${x.t}ms:${x.w}(${x.layout})`).join(" -> ")}`);
  if (process.argv[2]) await writeFile(process.argv[2], JSON.stringify(got, null, 1));
} finally { await h.close(); }
