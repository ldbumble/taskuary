// METACHAT, LOOKED AT AND PRESSED (not a test: nothing here runs in CI). node browser/metachat.mjs <out folder>
// Three invented tasks in a disposable home - two emails and a question, raised as their agents raise them - then the MetaChat tab in Chrome: what
// it says, Show, a press there read back in the task, a press in the task read back there, the question answered, a question answered in his own
// words. Shots at a desk and a phone width, light and dark; what each step found is printed and kept in README.txt.
import { existsSync } from "node:fs";
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";

const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
process.env.TASKUARY_FIXTURE_GALLERY = "1";
if (process.platform === "win32") { process.env.TASKUARY_BROWSER_PLAIN_ENV ||= "1"; if (existsSync(CHROME)) process.env.TASKUARY_BROWSER_EXECUTABLE ||= CHROME; }
const { startHarness } = await import("./harness.mjs");
const OUT = path.resolve(process.argv[2] || "metachat-out"), said = [], sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const say = (k, v) => { said.push(`${k}: ${typeof v === "string" ? v : JSON.stringify(v)}`); console.log(said.at(-1)); };
await mkdir(OUT, { recursive: true });
const h = await startHarness({ fresh: true });
const api = (p, body, method = body ? "POST" : "GET") => fetch(`${h.fixtureApi}${p}`, { method, headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token }, body: body && JSON.stringify(body) })
  .then(async (r) => { const t = await r.text(); try { return JSON.parse(t); } catch { return t; } });
const fx = async (p, body) => { const r = await api(`/api/fixture/gallery/${p}`, body); if (typeof r === "string" || r?.detail) throw new Error(`fixture ${p}: ${JSON.stringify(r).slice(0, 300)}`); return r; };
const tool = async (t, name, args) => { const r = await fetch(`${h.fixtureApi}/api/mcp?task=${t.taskId}`, { method: "POST", headers: { "Content-Type": "application/json", ...t.headers },
  body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/call", params: { name, arguments: args } }) }).then((x) => x.json()); const res = r.result || {};
  if (res.isError) throw new Error(`${name}: ${res.content?.[0]?.text}`); };
const task = async (title, prompt, name, args, real) => { const t = await fx("task", { title, prompt, real }); await tool(t, name, args); await fx("end", { taskId: t.taskId, text: "It is ready for you.", trace: [] }); await sleep(1100); return t.taskId; };

const page = await h.newPage(), errors = [];
page.on("pageerror", (e) => errors.push(String(e.message).slice(0, 300)));
const look = async (w, theme) => { await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }]); await page.setViewport({ width: w, height: w < 600 ? 860 : 900 }); await sleep(500); };
const shot = async (n) => { await page.screenshot({ path: path.join(OUT, `${n}.png`), captureBeyondViewport: false }); };
const line = () => page.evaluate(() => document.querySelector("[data-tq-meta-line]")?.innerText.replace(/\s+/g, " ").trim());
const card = (id) => page.evaluate((k) => { const e = document.querySelector(`[data-tq-meta-decision="${k}"]`); return e && { h: Math.round(e.querySelector("[data-tq-review-card]")?.getBoundingClientRect().height || 0), lit: [...e.querySelectorAll("button")].filter((b) => !b.disabled).map((b) => b.innerText.trim()).filter(Boolean), words: e.innerText.replace(/\s+/g, " ").slice(0, 420) }; }, id);
const click = async (sel, re) => { const ok = await page.evaluate((s, r) => { const b = [...document.querySelectorAll(s)].find((x) => !x.disabled && x.getBoundingClientRect().width > 0 && (!r || new RegExp(r).test(x.innerText.trim()))); b?.click(); return b ? b.innerText.trim() || "pressed" : ""; }, sel, re?.source || ""); if (!ok) say("NOT FOUND", `${sel} ${re || ""}`); return ok; };
// ...by its address, which its tab opens too
const toMeta = () => page.evaluate(() => { location.hash = "#metachat"; });
const until = (f, ...a) => page.waitForFunction(f, { timeout: 15000 }, ...a).then(() => true, () => false);

try {
  await page.goto(h.ui, { waitUntil: "domcontentloaded" }); await page.waitForSelector("[data-tq-view-switch]", { timeout: 60000 }); await sleep(1500);
  const kept = await page.evaluate(() => localStorage.getItem("taskuary.assistantMode"));
  await toMeta(); await page.waitForSelector("[data-tq-metachat]"); await sleep(1200);
  say("empty", await page.evaluate(() => document.querySelector("[data-tq-metachat]").innerText.replace(/\s+/g, " "))); await shot("0-empty");

  const mail = (to, subject) => ({ kind: "email", to, subject, text: "Hello Gail,\n\nThe agenda for Thursday is below. Tell me if anything is missing.\n\nAlex" });
  const a = await task("Offsite agenda", "Send Gail the agenda for the offsite", "propose", mail("gail@northwind.example", "Offsite agenda"));
  const b = await task("Venue for the team dinner", "Ask Erin to book the venue", "propose", mail("erin@northwind.example", "Venue for the team dinner"));
  const q = await task("Renew the expense tool", "Renew the expense tool", "ask_owner", { question: "Which plan should I renew? I would take Basic - the approval flow is the same.", choices: ["Basic - $200/mo", "Pro - $540/mo", "Let it lapse"] });
  await until(() => document.querySelector("[data-tq-meta-show]")); await sleep(1500);
  const ds = (await api("/api/metachat")).decisions; say("decisions", ds.map((d) => `${d.id} ${d.kind} ${d.what}`));
  const id = (t) => ds.find((d) => d.tid === t)?.id;
  say("line, pushed with no reload", await line());
  say("nothing on the table until he asks", await page.evaluate(() => document.querySelectorAll("[data-tq-meta-decision]").length === 0));
  for (const [w, th] of [[1440, "light"], [430, "light"], [1440, "dark"], [430, "dark"]]) { await look(w, th); await shot(`1-waiting-${w}-${th}`); }
  await page.waitForSelector("[data-tq-meta-all]"); say("his agents, beside it", await page.evaluate(() => document.querySelector("[data-tq-meta-all]").innerText.replace(/\s+/g, " "))); await shot("2-overview-1440"); await look(430, "dark"); await page.click("[data-tq-meta-fold]"); await shot("2-overview-430-dark"); await page.click("[data-tq-meta-fold]"); await look(1440, "light");

  await click(`[data-tq-meta-line] [data-tq-meta-show="${id(a)}"]`); await until((k) => document.querySelector(`[data-tq-meta-decision="${k}"] [data-tq-review-card]`), id(a)); await sleep(900);
  const was = await card(id(a)); say("shown", was); say("focus on it", await page.evaluate(() => !!document.activeElement?.closest("[data-tq-meta-decision]"))); say("line now", await line());
  for (const [w, th] of [[1440, "light"], [430, "light"], [1440, "dark"], [430, "dark"]]) { await look(w, th); await shot(`3-card-${w}-${th}`); }
  await look(1440, "light");

  // ...a no here, seen in the task
  await click(`[data-tq-meta-decision="${id(a)}"] button`, /^(Don.t send|Dismiss)/); await sleep(2500);
  say("pressed in MetaChat", await card(id(a))); await shot("4-pressed-1440"); say("its reviews", (await api(`/api/tasks/${a}`)).reviews?.map((r) => r.Status) || "");
  await click(`[data-tq-meta-decision="${id(a)}"] button`, /Open the task/); await until((t) => location.hash.includes(`task=${t}`), a); await sleep(3000); await shot("5-seen-in-task");
  say("in the task", await page.evaluate(() => [...document.querySelectorAll("[data-tq-task-page] [data-tq-review-card]")].map((e) => e.innerText.replace(/\s+/g, " ").slice(-160))));

  // ...the other pressed in its task while it stands in MetaChat
  await toMeta(); await sleep(900); say("history kept", await page.evaluate(() => document.querySelectorAll("[data-tq-meta-decision]").length));
  await click(`[data-tq-meta-line] [data-tq-meta-show="${id(b)}"]`); await sleep(1500);
  await click(`[data-tq-meta-decision="${id(b)}"] button`, /Open the task/); await until((t) => location.hash.includes(`task=${t}`), b); await sleep(3000);
  await click("[data-tq-task-page] button", /^(Don.t send|Dismiss)/); await sleep(2500); await toMeta(); await sleep(1500);
  say("pressed in the task, seen in MetaChat", await card(id(b))); await shot("6-pressed-in-task-1440");

  // ...the question, put down unanswered for nothing else, then answered by its choice
  await click(`[data-tq-meta-line] [data-tq-meta-show="${id(q)}"]`); await sleep(1500); say("question", await card(id(q))); await shot("7-question-1440"); await look(430, "light"); await shot("7-question-430"); await look(1440, "dark"); await shot("7-question-1440-dark"); await look(1440, "light");
  const q2 = await task("Weekly vendor summary", "Send the weekly vendor summary", "ask_owner", { question: "Who should the weekly vendor summary go to this time?" }, true); await sleep(1500);
  say("a new one arrives while he is on the question", await line()); say("still on the question", await page.evaluate(() => [...document.querySelectorAll("[data-tq-meta-decision]")].at(-1)?.getAttribute("data-tq-meta-decision")));
  const id2 = (await api("/api/metachat")).decisions.find((d) => d.tid === q2)?.id;
  await click(`[data-tq-meta-line] [data-tq-meta-show="${id2}"]`); await sleep(1500); await shot("8-put-down-1440"); say("the first put down, waiting", await page.evaluate(() => document.querySelector("[data-tq-meta-down]")?.innerText));
  await page.type("[data-tq-meta-words]", "Send it to Paula and Ray."); say("the box speaks to", await page.evaluate(() => document.querySelector("[data-tq-meta-to]")?.innerText)); await shot("8-typing-1440"); await click("[data-tq-meta-send]"); await sleep(800);
  // ...its task takes his line by the product's own road (`real`)
  await sleep(2500); say("answered in his words", await card(id2)); const conv = await api(`/api/tasks/${q2}/conversation`); say("its waiting line", conv.pending); say("its chat", conv.items.map((x) => [x.kind, x.text, (x.cards || []).map((c) => c.status)])); await shot("9-own-words-1440");
  await click(`[data-tq-meta-line] [data-tq-meta-show="${id(q)}"]`); await sleep(1200); await click(`[data-tq-meta-decision="${id(q)}"] button, [data-tq-meta-decision="${id(q)}"] [role=button], [data-tq-meta-decision="${id(q)}"] [role=radio]`, /Basic/); await sleep(3000);
  say("answered by its choice", await card(id(q))); await shot("10-answered-1440"); await look(430, "dark"); await shot("10-answered-430-dark");
  // ...Show pressed ON the phone's width: the card he asked for is whole in view, above the waiting line
  const q3 = await task("Signage order", "Order the signs", "ask_owner", { question: "Which size should the signs be?" }, true); await sleep(1500);
  const id3 = (await api("/api/metachat")).decisions.find((d) => d.tid === q3)?.id; await look(430, "light"); await page.click("[data-tq-meta-fold]"); await click(`[data-tq-meta-line] [data-tq-meta-show="${id3}"]`); await sleep(2000);
  say("Show on a phone, its card in view", await page.evaluate((i) => { const r = document.querySelector(`[data-tq-meta-decision="${i}"]`).getBoundingClientRect(), h = document.querySelector("[data-tq-meta-history]").getBoundingClientRect();
    return { top: Math.round(r.top - h.top), below: Math.round(r.bottom - h.bottom) }; }, id3)); await shot("11-shown-on-phone"); await click("[data-tq-meta-aside]");
  // ...and a line to MetaChat itself, no AI connected: kept, and answered with why
  await look(1440, "light"); await page.type("[data-tq-meta-words]", "What is left for today?"); await click("[data-tq-meta-send]"); await sleep(3500);
  say("his conversation", (await api("/api/metachat")).talk.map((r) => [r.role, r.text || r.words, r.state || ""].join(" | "))); await shot("12-talk-1440"); await look(430, "light"); await shot("12-talk-430"); await look(1440, "dark"); await shot("12-talk-1440-dark");
  say("line at the end", await line()); say("startup preference untouched", kept === await page.evaluate(() => localStorage.getItem("taskuary.assistantMode")));
  say("a line on its way, over", await page.evaluate(() => sessionStorage.getItem("tq-meta-box:")));
  await page.reload({ waitUntil: "domcontentloaded" }); await sleep(3500); say("a reload of #metachat opens it with nothing on the table", await page.evaluate(() => `${location.hash} ${!!document.querySelector("[data-tq-metachat]")} ${document.querySelectorAll("[data-tq-meta-decision]").length}`));
  await click("[data-tq-meta-new]"); await sleep(1500); say("+ New opens New", await page.evaluate(() => `${location.hash} ${!!document.querySelector("[data-tq-new-sheet], [data-tq-new]")}`)); await shot("13-new");
} catch (e) { say("STOPPED", String(e.stack || e).slice(0, 900)); await shot("stopped").catch(() => {}); }
say("page errors", errors); if (process.env.LOG) await writeFile(path.join(OUT, "server.log"), h.log()); await writeFile(path.join(OUT, "README.txt"), said.join("\n") + "\n"); await h.close(); process.exit(0);
