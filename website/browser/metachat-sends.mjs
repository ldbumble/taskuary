// METACHAT'S SENDS, IN CHROME (not a test: nothing here runs in CI). node browser/metachat-sends.mjs <out folder>
// Two tabs of one disposable home. A line whose answer is lost on its way back, one that never arrived and is sent again from both tabs, a file from the
// box, an act the Assistant puts to him pressed once, and a held command shown with its agent's words. What each step found is kept in README.txt.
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
const again = "[data-tq-meta-again] button", seen = (p, words) => p.evaluate((w) => [...document.querySelectorAll("[data-tq-metachat] .tq-aui-user-bubble, [data-tq-metachat] [data-tq-chat-line]")].filter((e) => e.innerText.trim() === w && !e.querySelector(".tq-aui-user-bubble")).length, words);
const went = async (tid, words) => { const r = (await api("/api/metachat")).talk; return { heard: (await api(`/api/tasks/${tid}/conversation`)).items.filter((x) => x.kind === "line" && x.text === words).length,
  said: r.filter((x) => x.role === "user" && x.text === words).length, receipts: r.filter((x) => x.role === "receipt" && x.words === words).map((x) => x.state) }; };

try {
  const t = await fx("task", { title: "Offsite agenda", prompt: "Plan the offsite", real: true }), ref = "TQ-0001"; await fx("end", { taskId: t.taskId, text: "The agenda is drafted.", trace: [] });
  const a = await tab(), b = await tab(); let how = "";
  await a.setRequestInterception(true);
  a.on("request", async (r) => { if (!how || r.method() !== "POST" || !r.url().endsWith("/api/metachat/turn")) return void r.continue();
    const was = how; how = ""; if (was === "answer lost") await api("/api/metachat/turn", JSON.parse(r.postData())); r.abort(); });

  const one = `tell ${ref} to add lunch`; how = "answer lost"; await type(a, one); await send(a); await sleep(4000);
  say("the answer was lost: delivered", await went(t.taskId, one)); say("drawn once in each tab", [await seen(a, one), await seen(b, one)]);
  say("Try again offered", [await a.$$(again).then((x) => x.length), await b.$$(again).then((x) => x.length)]); await shot(a, "1-answer-lost");

  const two = `tell ${ref} to book the hall`; how = "never arrived"; await type(a, two); await send(a); await has(a, (s) => document.querySelector(s), again);
  say("it never arrived: delivered", await went(t.taskId, two)); say("the other tab has it, to send again", await has(b, (s) => document.querySelector(s), again)); await shot(a, "2-never-arrived"); await b.bringToFront(); await shot(b, "2-other-tab");
  await Promise.all([a, b].map((p) => p.evaluate((s) => document.querySelector(s)?.click(), again))); await sleep(4000);
  say("sent again from both tabs at once", await went(t.taskId, two)); say("drawn once in each tab", [await seen(a, two), await seen(b, two)]); say("Try again left", [(await a.$$(again)).length, (await b.$$(again)).length]);
  say("kept on their way", await a.evaluate(() => localStorage.getItem("tq-sending"))); await a.bringToFront(); await shot(a, "3-both-tabs");

  const plan = path.join(OUT, "floor-plan.txt"); await writeFile(plan, "Hall A, 40 seats"); const three = `tell ${ref} here is the floor plan`;
  await type(a, three); const pick = await a.evaluateHandle(() => [...document.querySelectorAll("[data-tq-metachat] input[type=file]")].find((e) => e.parentElement.getBoundingClientRect().width > 0));
  await pick.uploadFile(plan); await sleep(1500); await shot(a, "4-file-in-box"); await send(a); await sleep(3500);
  say("with a file: delivered", await went(t.taskId, three)); say("the file on his line there", (await api(`/api/tasks/${t.taskId}/conversation`)).items.filter((x) => x.kind === "line").at(-1)); await shot(a, "5-file-sent");

  const v = await fx("task", { title: "Venue for the team dinner", prompt: "Book the venue" }); await fx("end", { taskId: v.taskId, text: "The venue is booked.", trace: [] });
  await fx("brain", { says: ['Sure.\nCALL: {"kind": "task.complete", "params": {"ref": "TQ-0002"}}'] });
  await type(a, "the venue one is over"); await send(a); await has(a, () => document.querySelector("[data-tq-meta-act=proposed]")); await sleep(600); await shot(a, "6-put-to-him");
  const act = () => a.evaluate(() => { const e = document.querySelector("[data-tq-meta-act]"); return e && { state: e.dataset.tqMetaAct, h: Math.round(e.getBoundingClientRect().height), words: e.innerText.replace(/\s+/g, " "), lit: [...e.querySelectorAll("button")].filter((x) => !x.disabled).length }; });
  const status = async () => { const r = await api(`/api/tasks/${v.taskId}`); return (r.task || r).Status; }; say("put to him", await act()); say("its task before", await status());
  await a.click("[data-tq-meta-yes]"); await a.click("[data-tq-meta-yes]").catch(() => {}); await has(a, () => document.querySelector("[data-tq-meta-act=done]")); await sleep(800);
  say("pressed", await act()); say("its task after", await status()); await shot(a, "7-done");

  const x = await fx("task", { title: "Clear last year's exports", prompt: "Delete last year's exports" }); await fx("hold", { taskId: x.taskId, command: "rm -rf /srv/exports-2025", about: "Delete last year's invoice exports: each is in the archive" });
  await has(a, () => document.querySelector("[data-tq-meta-show]")); await sleep(800); await a.click("[data-tq-meta-show]"); await has(a, () => document.querySelector("[data-tq-held-about]")); await sleep(1200);
  say("a held command, with its agent's words", await a.evaluate(() => [document.querySelector("[data-tq-held-about]")?.innerText, document.querySelector("[data-tq-meta-decision]")?.innerText.replace(/\s+/g, " ").slice(0, 400)])); await shot(a, "8-held-command");
} catch (e) { say("STOPPED", String(e.stack || e).slice(0, 900)); }
say("page errors", errors); if (process.env.LOG) await writeFile(path.join(OUT, "server.log"), h.log()); await writeFile(path.join(OUT, "README.txt"), said.join("\n") + "\n"); await h.close(); process.exit(0);
