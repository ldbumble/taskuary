// METACHAT'S TOP, LOOKED AT (docs/design/metachat-stage-1.md): nothing waiting, five agents, just after a press, eight agents, a phone - light and dark -
// on the real app over its fixture, the hour behind each agent written as its chat's own rows (gallery/hour). Invented people.
//   node browser/metachat-now.mjs <out folder>
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const OUT = path.resolve(process.argv[2] || path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "metachat-now"));
process.env.TASKUARY_FIXTURE_GALLERY = "1";
const { startHarness } = await import("./harness.mjs");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms)), said = [], say = (k, v) => { said.push(`${k}: ${typeof v === "string" ? v : JSON.stringify(v)}`); console.log(said.at(-1)); };
await mkdir(OUT, { recursive: true });
const h = await startHarness({ fresh: true }), page = await h.newPage(), errors = [];
page.on("pageerror", (e) => errors.push(String(e.message).slice(0, 300)));
const post = async (p, body, headers = {}) => { const r = await fetch(`${h.fixtureApi}${p}`, { method: "POST", headers: { "Content-Type": "application/json", ...headers }, body: JSON.stringify(body) }); const t = await r.text(); if (!r.ok) throw new Error(`${p}: ${t.slice(0, 300)}`); return JSON.parse(t); };
const fx = (p, body) => post(`/api/fixture/gallery/${p}`, body, { "X-Taskuary-Token": h.token });
const agent = async (title, turns, ask, asked) => { const t = await fx("task", { title }); if (ask) await post(`/api/mcp?task=${t.taskId}`, { jsonrpc: "2.0", id: 1, method: "tools/call", params: { name: ask[0], arguments: ask[1] } }, t.headers);
  await fx("hour", { taskId: t.taskId, turns, asked }); return t.taskId; };
const look = async (w, theme) => { await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }]); await page.setViewport({ width: w, height: w < 600 ? 860 : 900 }); await sleep(600); };
const shot = (n) => page.screenshot({ path: path.join(OUT, `${n}.png`), captureBeyondViewport: false });
const four = async (n) => { for (const [w, th] of [[1440, "light"], [1440, "dark"], [430, "light"], [430, "dark"]]) { await look(w, th); await shot(`${n}-${w}-${th}`); } await look(1440, "light"); };
const top = () => page.evaluate(() => ({ head: document.querySelector("[data-tq-meta-head]").innerText, tall: Math.round(document.querySelector("[data-tq-meta-now]").getBoundingClientRect().height), rows: [...document.querySelectorAll("[data-tq-meta-thread]")].map((e) => e.getAttribute("aria-label")),
  next: document.querySelector("[data-tq-meta-line]").innerText.trim(), page: [document.documentElement.scrollHeight - innerHeight, document.documentElement.scrollWidth - innerWidth] }));
const run = (c) => ["Bash", { command: c }], read = (f) => ["Read", { file_path: f }], mail = (to, subject, text) => ["propose", { kind: "email", to, subject, text }];
try {
  await page.goto(`${h.ui}/#metachat`, { waitUntil: "domcontentloaded" }); await page.waitForSelector("[data-tq-meta-head]", { timeout: 60000 }); await sleep(1500);
  await four("0-nothing"); say("nothing", await top());
  await agent("March invoices", [{ began: 38, steps: [[35, ...run("ls statements")], [32, ...read("march.pdf")], [22, ...run("python totals.py")], [18, ...read("feb.pdf")], [10, ...run("python totals.py --feb")], [5, ...read("notes.md")], [1, ...read("payworth-statement.pdf")]] }]);
  await agent("Release notes", [{ began: 15, steps: [[11, ...run("git log --oneline")], [5, ...read("CHANGELOG.md")], [1, "Edit", { file_path: "docs/release-2.4.md", old_string: "a", new_string: "b" }]] }]);
  await agent("Badges for the offsite", [{ began: 31, ended: 12, steps: [[27, ...read("people.csv")], [20, ...run("python badges.py")]] }]);
  const a = await agent("Offsite agenda", [{ began: 47, ended: 4, steps: [[43, ...read("agenda.md")], [36, ...run("ls")], [30, ...read("rooms.md")], [25, ...run("python plan.py")], [18, ...read("bus.md")], [11, ...read("menu.md")]] }], mail("gail@northwind.example", "Offsite agenda", "Hi Gail - the agenda is below. We start at 9 and the bus leaves at 4. Alex"), 4);
  await agent("Weekly vendor summary", [{ began: 25, ended: 2, steps: [[21, ...read("vendors.csv")], [13, ...run("python vendors.py")], [7, ...read("last-week.md")]] }], ["ask_owner", { question: "Who should the summary go to?", choices: ["Paula", "Paula and Ray"] }], 2);
  // ...the menu as it is with its tab off or on, and a permission a terminal stands on: its row, and what Show brings
  say("the views in the menu", await page.evaluate(() => [...document.querySelectorAll("[data-tq-view]")].map((e) => e.innerText.trim() || e.getAttribute("aria-label"))));
  const p = (await fx("pane", { title: "Portal login fix", question: "Run npm install?", permit: "Run npm install" })).taskId; await sleep(2500); await four("1-folded"); say("folded", await top()); await page.click("[data-tq-meta-fold]"); await page.waitForSelector("[data-tq-meta-thread]"); await four("6-permission"); say("with a permission", await top());
  await page.click(`[data-tq-meta-thread="${p}"]`); await page.waitForSelector("[data-tq-meta-over]"); await sleep(700); await four("7-permission-shown"); say("what Show says", await page.evaluate(() => document.querySelector("[data-tq-meta-decision]").innerText));
  await sleep(2500); await four("1-five"); const was = await top(); say("five", was);
  await page.click(`[data-tq-meta-thread="${a}"]`); await page.waitForSelector("[data-tq-meta-decision] [data-tq-review-card]"); await sleep(900); await four("2-card"); say("its card on the table", await top());
  const tall = () => page.evaluate(() => Math.round(document.querySelector("[data-tq-meta-decision] [data-tq-review-card]").getBoundingClientRect().height)), before = await tall();
  await look(430, "light"); const phone = (await top()).tall; await look(1440, "light");
  await page.evaluate(() => [...document.querySelectorAll("[data-tq-meta-decision] button")].find((b) => /^Don.t send/.test(b.innerText.trim())).click()); await sleep(2500);
  await four("3-pressed"); const now = await top(); say("just after a press", now); say("card, before and after", [before, await tall()]); await look(430, "light"); say("the top kept its height, desk and phone", [was.tall === now.tall, phone === (await top()).tall]); await look(1440, "light");
  for (const [i, [t, c]] of [["Ledger export", "python export.py"], ["Login fix", "pytest tests"], ["Vendor renewals", "python renewals.py"], ["Training plan", "ls courses"]].entries()) await agent(t, [{ began: 9 + i * 8, steps: [[7 + i * 8, ...read("notes.md")], [2 + i, ...run(c)]] }]);
  await sleep(2500); await four("4-eight"); say("eight and more", await top());
  await look(1440, "light"); await page.click("[data-tq-meta-more]"); await sleep(400); await shot("5-all-1440"); await page.click("[data-tq-meta-more]"); await look(430, "light"); await page.click("[data-tq-meta-more]"); await sleep(400); await shot("5-all-430");
  await page.focus("[data-tq-meta-thread]"); say("keyboard on a row", await page.evaluate(() => document.activeElement.getAttribute("aria-label")));
} catch (e) { say("STOPPED", String(e.stack || e).slice(0, 900)); await shot("stopped").catch(() => {}); }
say("page errors", errors); if (process.env.LOG) await writeFile(path.join(OUT, "server.log"), h.log()); await writeFile(path.join(OUT, "README.txt"), said.join("\n") + "\n"); await h.close(); process.exit(0);
