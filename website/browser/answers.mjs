// AN ANSWER TYPED IN A TASK'S BOX, LOOKED AT (not a test: nothing here runs in CI). node browser/answers.mjs <out folder>
// Invented tasks in a disposable home: a terminal agent's question answered from the box - on its way, delivered, one that did not get there with its
// Try again - and a chat's question whose turn could not start, which comes back. The shots, and what each step found, are kept in <out folder>.
import { existsSync } from "node:fs";
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";

const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
process.env.TASKUARY_FIXTURE_GALLERY = "1";
if (process.platform === "win32") { process.env.TASKUARY_BROWSER_PLAIN_ENV ||= "1"; if (existsSync(CHROME)) process.env.TASKUARY_BROWSER_EXECUTABLE ||= CHROME; }
const { startHarness } = await import("./harness.mjs");
const OUT = path.resolve(process.argv[2] || "answers-out"), said = [], sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const say = (k, v) => { said.push(`${k}: ${typeof v === "string" ? v : JSON.stringify(v)}`); console.log(said.at(-1)); };
await mkdir(OUT, { recursive: true });
const h = await startHarness({ fresh: true });
const pane = async (body) => { const r = await fetch(`${h.fixtureApi}/api/fixture/gallery/pane`, { method: "POST", headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token }, body: JSON.stringify(body) }).then((x) => x.json());
  if (!r.taskId) throw new Error(JSON.stringify(r).slice(0, 300)); return r; };
const page = await h.newPage(), errors = []; page.on("pageerror", (e) => errors.push(String(e.message).slice(0, 300)));
const shot = (n) => page.screenshot({ path: path.join(OUT, `${n}.png`) });
const BOX = "[data-tq-task-page] textarea:not(.xterm-helper-textarea):not([aria-hidden])";
const open = async (tid) => { await page.goto(`${h.ui}/#task=${tid}`, { waitUntil: "domcontentloaded" }); await page.reload({ waitUntil: "domcontentloaded" }); await page.waitForSelector(BOX, { timeout: 60000 }); await sleep(2500); };
const type = async (t) => { await page.click(BOX); await page.keyboard.type(t); await sleep(200); };
const see = () => page.evaluate(() => { const p = document.querySelector("[data-tq-task-page]"), c = [...p.querySelectorAll("[data-tq-turn-asked]")].at(-1);
  return { card: c?.innerText.replace(/\s+/g, " ").trim(), height: c && Math.round(c.getBoundingClientRect().height), again: !!p.querySelector("[data-tq-try-again]"), failed: p.querySelector("[data-tq-line-failed]")?.innerText || "",
    box: p.querySelector("textarea:not(.xterm-helper-textarea):not([aria-hidden])")?.value, waiting: [...p.querySelectorAll("[data-tq-waiting], [data-tq-pending]")].map((e) => e.innerText.slice(0, 90)) }; });
try {
  await page.setViewport({ width: 1440, height: 900 });
  const a = await pane({ title: "Renew the expense tool", question: "Which plan should I renew?", goes: "" });
  await open(a.taskId); say("1 asked", await see()); await shot("1-asked");
  await type("Basic, the yearly one"); await page.keyboard.press("Enter"); await sleep(1800); say("2 on its way", await see()); await shot("2-on-its-way");
  say("typed", (await pane({ taskId: a.taskId, goes: "yes" })).typed); await sleep(2000); say("3 delivered", await see()); await shot("3-delivered");
  const b = await pane({ title: "Book the venue", question: "Which day should I book?", goes: "no" });
  await open(b.taskId); await type("Thursday, after lunch"); await page.keyboard.press("Enter"); await sleep(2200); say("4 did not get there", await see()); await shot("4-failed");
  await pane({ taskId: b.taskId, goes: "yes" });
  const again = await page.$("[data-tq-try-again]"); if (again) await again.click(); else { await type("Thursday, after lunch"); await page.keyboard.press("Enter"); }
  await sleep(2200); say(`5 ${again ? "Try again" : "typed again"}`, await see()); await shot("5-again");
  const c = await pane({ kind: "general", title: "Plan the offsite", question: "Which venue should I ask first?", choices: ["The lake house", "The city loft"] });
  await open(c.taskId); say("6 a chat asks", await see()); await shot("6-chat-asks");
  const pick = () => page.evaluate(() => { const b = [...document.querySelectorAll("[data-tq-task-page] button")].find((x) => /lake house/.test(x.innerText)); b?.click(); return !!b; });
  say("picked", await pick()); await sleep(700); say("just pressed", await see()); await shot("6b-pressed"); await sleep(6000);
  say("7 it could not start: asked again", await see()); await shot("7-comes-back");
  await page.setViewport({ width: 430, height: 860 }); await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: "dark" }]); await sleep(900); await shot("8-comes-back-phone-dark");
} catch (e) { say("STOPPED", String(e.stack || e).slice(0, 900)); await shot("stopped").catch(() => {}); }
say("page errors", errors); if (process.env.LOG) await writeFile(path.join(OUT, "server.log"), h.log()); await writeFile(path.join(OUT, "README.txt"), said.join("\n") + "\n"); await h.close(); process.exit(0);
