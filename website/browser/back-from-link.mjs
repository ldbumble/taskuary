// BACK FROM A PAGE A TASK'S STEP LINKED, WATCHED ON THE REAL PAGE (not a test: nothing here runs in CI). The demo's bakery chat reads his skill
// on its first turn (demo.seed_bakery); its name on the step's row opens Reports -> Skills. Opens the task, presses the link, presses Back, and
// shoots each - the task after Back must be drawn as it was before the press: the same box, the prompt at the same height.
//   node browser/back-from-link.mjs <out dir> <label> [skill|connector]
import path from "node:path";
import { mkdir, writeFile } from "node:fs/promises";
import { startHarness } from "./harness.mjs";
import { record } from "./recorder.mjs";

const [OUT = path.resolve("back-from-link-out"), LABEL = "after"] = process.argv.slice(2);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
await mkdir(OUT, { recursive: true });
const h = await startHarness();
try {
  // SKILLS=n: as many more skills of his beside it, so Reports -> Skills is as long as a real library's
  for (let i = 0; i < Number(process.env.SKILLS || 0); i++) {
    const d = path.join(h.home, "skills", `job-${i}`); await mkdir(d, { recursive: true });
    await writeFile(path.join(d, "SKILL.md"), `---\nname: job-${i}\ndescription: How kind of job number ${i} is done, and when to use it.\n---\nDo it the usual way.\n`);
  }
  const api = (p) => fetch(`${h.fixtureApi}${p}`, { headers: { "X-Taskuary-Token": h.token } }).then((r) => r.json());
  const tasks = await api("/api/tasks"), list = Array.isArray(tasks) ? tasks : tasks.data || tasks.tasks || [];
  const tid = list.find((t) => /^Bakery/.test(t.Title))?.TaskId;
  if (!tid) throw new Error("the demo has no bakery task");
  // CLOSED=1: the task is done and off the rail - its view is a page, opened by its link, as a search pick or a task link opens one
  if (process.env.CLOSED) await fetch(`${h.fixtureApi}/api/tasks/${tid}`, { method: "PATCH", headers: { "X-Taskuary-Token": h.token, "Content-Type": "application/json" }, body: JSON.stringify({ Status: "done" }) });
  const page = await h.newPage();
  // SLOW=ms: every /api read after the link is pressed answers that much later, as a big store does - what Back draws while it waits
  let slow = 0;
  const guard = page.fixtureRequestGuard;
  page.off("request", guard);
  const asked = [];
  page.on("request", (r) => { if (r.url().includes("/api/") && r.method() !== "GET") asked.push(`${r.method()} ${new URL(r.url()).pathname}`);
    if (slow && r.url().includes("/api/")) setTimeout(() => guard(r), slow); else guard(r); });
  // the geometry of what the task is drawn in: every box from the prompt up, and the rail
  const geo = () => page.evaluate(() => {
    const box = (s) => { const e = document.querySelector(s); if (!e) return null; const r = e.getBoundingClientRect(); return { top: Math.round(r.top), bottom: Math.round(r.bottom), h: Math.round(r.height) }; };
    const ta = [...document.querySelectorAll("textarea")].filter((t) => t.offsetParent).pop(), r = ta?.getBoundingClientRect();
    return { hash: location.hash, prompt: r ? { top: Math.round(r.top), bottom: Math.round(r.bottom) } : null, vh: innerHeight, docH: document.documentElement.scrollHeight,
      scrollY, rail: box("[data-tq-rail]"), card: box("[data-tq-canvas-item]"), body: box(".tq-chat-body"),
      pad: document.querySelector(".tq-chat-body")?.style.paddingBottom || "", top: document.querySelector(".tq-chat-body")?.scrollTop,
      steps: [history.length, history.state?.tqDepth], rows: [...document.querySelectorAll("[data-tq-rail] li, [data-tq-row]")].filter((e) => e.offsetParent).length };
  });
  const runs = (process.env.RUNS || "1440x1000:bar").split(",");
  const all = [];
  for (const run of runs) {
    const [vw, how] = run.split(":"), [w, hh] = vw.split("x").map(Number), L = `${LABEL}-${w}x${hh}-${how}`;
    await page.setViewport({ width: w, height: hh, deviceScaleFactor: 1 });
    await page.goto(`${h.ui}/#task=${tid}`, { waitUntil: "domcontentloaded" }); await page.reload({ waitUntil: "domcontentloaded" });
    await page.waitForSelector("[data-tq-skill-link]", { timeout: 90000 });
    await sleep(2500);
    const before = await geo();
    await page.screenshot({ path: path.join(OUT, `${L}-1-task.png`) });
    // ...his wheel up the chat to the turn, his press on its folded steps ("1 step - read your skill ..."), his press on the link
    await page.mouse.move(900, 500);
    for (let i = 0; i < 12; i++) { await page.mouse.wheel({ deltaY: -300 }); await sleep(150); }
    await sleep(800);
    const at = (sel) => page.evaluate((s) => { const e = document.querySelector(s), r = e?.getBoundingClientRect(); return r ? { x: r.left + Math.min(30, r.width / 2), y: r.top + r.height / 2, open: !!e.closest("details")?.open } : null; }, sel);
    const fold = await at("details.tq-aui-working-fold > summary");
    if (fold && !(await page.evaluate(() => document.querySelector("details.tq-aui-working-fold")?.open))) { await page.mouse.click(fold.x, fold.y); await sleep(900); }
    await page.screenshot({ path: path.join(OUT, `${L}-1b-open.png`) });
    const r = await at("[data-tq-skill-link]");
    await page.mouse.click(r.x, r.y);
    console.log(`clicked at ${Math.round(r.y)}`);
    await sleep(3000);
    slow = Number(process.env.SLOW || 0);
    // SCROLL=1: he reads down the page before he goes back
    if (process.env.SCROLL) { await page.mouse.move(900, 600); for (let i = 0; i < 10; i++) { await page.mouse.wheel({ deltaY: 400 }); await sleep(100); } await sleep(800); }
    const linked = await geo();
    await page.screenshot({ path: path.join(OUT, `${L}-2-skill.png`) });
    const rec = await record(page, path.join(OUT, `${L}-frames`));
    asked.length = 0;
    if (how === "alt") await page.keyboard.down("Alt"), await page.keyboard.press("ArrowLeft"), await page.keyboard.up("Alt");
    else if (how === "history") await page.goBack();
    else { const back = await page.evaluateHandle(() => [...document.querySelectorAll("button")].find((b) => /^Back/.test(b.innerText.trim()) && b.offsetParent));
      await back.asElement().click(); }
    await sleep(Math.max(3500, slow * 3));
    slow = 0;
    await rec.stop({ sheet: 12 });
    const after = await geo();
    await page.screenshot({ path: path.join(OUT, `${L}-3-back.png`) });
    // ...what Back asked the server to DO (anything but a read): going back to a page writes nothing
    all.push({ run, before, linked, after, wrote: [...asked], depth: await page.evaluate(() => [history.length, history.state?.tqDepth]) });
  }
  const res = { tid, all };
  await writeFile(path.join(OUT, `${LABEL}.json`), JSON.stringify(res, null, 1));
  console.log(JSON.stringify(res));
} finally { await h.close(); }
