// METACHAT'S SENDS, IN CHROME (not a test: nothing here runs in CI). node browser/metachat-sends.mjs <out folder>
// Two tabs of one disposable home. A line whose answer is lost on its way back, one that never arrived and is sent again from both tabs, a file from the
// box, an act he asks for shown where its own button is, new work opened in New with his words, and a held command shown with its agent's words. What each step found is kept in README.txt.
import { existsSync } from "node:fs";
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";

const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
process.env.TASKUARY_FIXTURE_GALLERY = "1";
if (process.platform === "win32") { process.env.TASKUARY_BROWSER_PLAIN_ENV ||= "1"; if (existsSync(CHROME)) process.env.TASKUARY_BROWSER_EXECUTABLE ||= CHROME; }
const { startHarness } = await import("./harness.mjs");
const OUT = path.resolve(process.argv[2] || "metachat-sends-out"), said = [], sleep = (ms) => new Promise((r) => setTimeout(r, ms));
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

const errors = [], tab = async () => { const p = await h.newPage(); p.on("pageerror", (e) => errors.push(String(e.message).slice(0, 300))); await p.setViewport({ width: 1440, height: 900 });
  await p.goto(`${h.ui}#metachat`, { waitUntil: "domcontentloaded" }); await p.waitForSelector("[data-tq-meta-words]", { timeout: 60000 }); await sleep(1500); return p; };
const shot = (p, n) => p.screenshot({ path: path.join(OUT, `${n}.png`), captureBeyondViewport: false });
const has = (p, f, ...a) => p.waitForFunction(f, { timeout: 15000 }, ...a).then(() => true, () => false);
const type = async (p, text) => { await p.bringToFront(); await p.click("[data-tq-meta-words]"); await p.type("[data-tq-meta-words]", text); }, send = (p) => p.click("[data-tq-meta-send]");
const again = "[data-tq-meta-again]", seen = (p, words) => p.evaluate((w) => [...document.querySelectorAll("[data-tq-metachat] .tq-aui-user-bubble, [data-tq-metachat] [data-tq-chat-line]")].filter((e) => e.innerText.trim() === w && !e.querySelector(".tq-aui-user-bubble")).length, words);
const went = async (tid, words) => { const r = (await api("/api/metachat")).talk; return { heard: (await api(`/api/tasks/${tid}/conversation`)).items.filter((x) => x.kind === "line" && x.text === words).length,
  said: r.filter((x) => x.role === "user" && x.text === words).length, states: r.filter((x) => x.role === "user" && x.text === words).map((x) => x.state) }; };

try {
  const t = await fx("task", { title: "Offsite agenda", prompt: "Plan the offsite", real: true }), ref = "TQ-0001"; await fx("end", { taskId: t.taskId, text: "The agenda is drafted.", trace: [] });
  const a = await tab(), b = await tab(); const lose = (how) => a.evaluate((v) => { window.__lose = v; }, how);
  // ...lost inside the page (the harness answers every request itself): the server never hears it, or hears it and its answer is dropped
  await a.evaluate(() => { const open = XMLHttpRequest.prototype.open, send = XMLHttpRequest.prototype.send; XMLHttpRequest.prototype.open = function (m, u, ...r) { this.__to = `${m} ${u}`.toLowerCase(); return open.call(this, m, u, ...r); };
    XMLHttpRequest.prototype.send = function (b) { const how = /^post .*\/api\/metachat\/turn$/.test(this.__to) && window.__lose; if (!how) return send.call(this, b); window.__lose = "";
      const fail = this.onerror; this.onloadend = this.onerror = null; if (how === "never arrived") return void setTimeout(() => fail.call(this, new ProgressEvent("error")), 50);
      this.addEventListener("loadend", () => fail.call(this, new ProgressEvent("error"))); return send.call(this, b); }; });

  const one = `tell ${ref} to add lunch`; await lose("answer lost"); await type(a, one); await send(a); await sleep(4000);
  say("the answer was lost: delivered", await went(t.taskId, one)); await b.bringToFront(); await sleep(2500); say("drawn once in each tab", [await seen(a, one), await seen(b, one)]); await a.bringToFront();
  say("Try again offered", [await a.$$(again).then((x) => x.length), await b.$$(again).then((x) => x.length)]); await shot(a, "1-answer-lost");

  const two = `tell ${ref} to book the hall`; await lose("never arrived"); await type(a, two); await send(a); await has(a, (s) => document.querySelector(s), again);
  say("it never arrived: delivered", await went(t.taskId, two)); await shot(a, "2-never-arrived"); await b.reload({ waitUntil: "domcontentloaded" }); await b.bringToFront(); say("the other tab, opened again, has it to send", await has(b, (s) => document.querySelector(s), again)); await shot(b, "2-other-tab");
  await Promise.all([a, b].map((p) => p.evaluate((s) => document.querySelector(s)?.click(), again))); await sleep(4000);
  say("sent again from both tabs at once", await went(t.taskId, two)); say("drawn once in each tab", [await seen(a, two), await seen(b, two)]); say("Try again left", [(await a.$$(again)).length, (await b.$$(again)).length]);
  say("kept on their way", await a.evaluate(() => Object.keys(localStorage).filter((k) => k.startsWith("tq-sending:")))); await a.bringToFront(); await shot(a, "3-both-tabs");

  const plan = path.join(OUT, "floor-plan.txt"); await writeFile(plan, "Hall A, 40 seats"); const three = `tell ${ref} here is the floor plan`;
  await type(a, three); const pick = await a.evaluateHandle(() => [...document.querySelectorAll("[data-tq-metachat] input[type=file]")].find((e) => e.parentElement.getBoundingClientRect().width > 0));
  await pick.uploadFile(plan); await sleep(1500); await shot(a, "4-file-in-box"); await send(a); await sleep(3500);
  say("with a file: delivered", await went(t.taskId, three)); say("the file on his line there", (await api(`/api/tasks/${t.taskId}/conversation`)).items.filter((x) => x.kind === "line").at(-1)); await shot(a, "5-file-sent");

  const v = await fx("task", { title: "Venue for the team dinner", prompt: "Book the venue" }); await fx("end", { taskId: v.taskId, text: "The venue is booked.", trace: [] });
  await fx("brain", { says: ['Sure.\nCALL: {"kind": "task.complete", "params": {"ref": "TQ-0002"}}'] });
  const brought = () => a.evaluate(() => { const l = [...document.querySelectorAll("[data-tq-meta-history] a")].at(-1); return [l?.textContent, l?.getAttribute("href"), location.hash]; }), pressIt = () => a.evaluate(() => [...document.querySelectorAll("[data-tq-meta-history] a")].at(-1).click());
  await type(a, "the venue one is over"); await send(a); await sleep(3500); await shot(a, "6-asked-to-close");
  say("asked to close it: its link, and where the page is", await brought()); say("its task", await api(`/api/tasks/${v.taskId}`).then((r) => (r.task || r).Status));
  await pressIt(); await sleep(2500); say("pressed: the page is at", await a.evaluate(() => location.hash)); await shot(a, "6-link-pressed");
  await a.goto(`${h.ui}#metachat`, { waitUntil: "domcontentloaded" }); await a.waitForSelector("[data-tq-meta-words]", { timeout: 60000 }); await sleep(1500);
  await fx("brain", { says: ['Sure.\nCALL: {"kind": "task.create_from_text", "params": {"kind": "general", "text": "x"}}'] });
  await type(a, "look into a second hall"); await send(a); await sleep(3500); say("asked for new work: its link, and where the page is", await brought()); await pressIt(); await sleep(2500); await shot(a, "7-new-with-his-words");
  say("new work: the box in New holds", await a.evaluate(() => [...document.querySelectorAll('[data-tq-new] textarea:not([aria-hidden]), [data-tq-new] [contenteditable="true"]')].map((e) => e.value ?? e.innerText).filter(Boolean)));
  await a.goto(`${h.ui}#metachat`, { waitUntil: "domcontentloaded" }); await a.waitForSelector("[data-tq-meta-words]", { timeout: 60000 }); await sleep(1500);
  await fx("brain", { says: ['Sure.\nCALL: {"kind": "agent.tell", "params": {"ref": "TQ-0001", "text": "x"}}'] }); const four = "have the offsite agent add dinner";
  await type(a, four); await send(a); await has(a, () => document.querySelector("[data-tq-meta-pick]")); await shot(a, "7-whom-it-is-for"); await b.reload({ waitUntil: "domcontentloaded" }); await b.bringToFront(); await has(b, () => document.querySelector("[data-tq-meta-pick]"));
  await Promise.all([a, b].map((p) => p.evaluate((n) => document.querySelectorAll("[data-tq-meta-pick]")[n]?.click(), p === a ? 0 : 1))); await sleep(3500);
  say("two recipients pressed at once, from two tabs", [await went(t.taskId, four), await went(v.taskId, four)]); await a.bringToFront(); await shot(a, "7-one-of-them");

  const x = await fx("task", { title: "Clear last year's exports", prompt: "Delete last year's exports" }); await fx("hold", { taskId: x.taskId, command: "rm -rf /srv/exports-2025", about: "Delete last year's invoice exports: each is in the archive" });
  await has(a, () => document.querySelector("[data-tq-meta-show]")); await sleep(800); await a.click("[data-tq-meta-show]"); await has(a, () => document.querySelector("[data-tq-held-about]")); await sleep(1200);
  say("a held command, with its agent's words", await a.evaluate(() => [document.querySelector("[data-tq-held-about]")?.innerText, document.querySelector("[data-tq-meta-decision]")?.innerText.replace(/\s+/g, " ").slice(0, 400)])); await shot(a, "8-held-command");
} catch (e) { say("STOPPED", String(e.stack || e).slice(0, 900)); }
say("page errors", errors); if (process.env.LOG) await writeFile(path.join(OUT, "server.log"), h.log()); await writeFile(path.join(OUT, "README.txt"), said.join("\n") + "\n"); await h.close(); process.exit(0);
