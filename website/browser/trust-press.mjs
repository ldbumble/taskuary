// TRUST ON A CLOSED TASK A STRANGER REOPENED, PRESSED (not a test: nothing here runs in CI). node browser/trust-press.mjs <out folder>
// The live shape (2026-12-03): his task was marked done, a sender he never trusted replied on its thread, ingest reopened it held; the row
// lit "Trust <them>" and thirty presses sent nothing. Here: the same timeline in a disposable home, the press by the mouse, and every
// request the page makes after it.
import path from "node:path";
import { mkdir, writeFile } from "node:fs/promises";
import { startHarness } from "./harness.mjs";

const OUT = process.argv[2] || path.resolve("trust-press-out");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const h = await startHarness({ fresh: true });
const api = (p, body) => fetch(`${h.fixtureApi}${p}`, { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token },
  body: body && JSON.stringify(body) }).then((r) => r.json());
const said = [];
try {
  await api("/api/setup/first-run/ai", { name: "claude" }); await api("/api/setup/dismiss", { dismissed: true });
  const { taskId } = await api("/api/fixture/mail-task", { conversation: "email:thread-1", owed: true });
  const op = await api("/api/operations", { kind: "task.complete", target: taskId, params: {} });
  said.push(`close: ${JSON.stringify(await api(`/api/operations/${op.id}/execute`, { version: op.version })).slice(0, 200)}`);
  said.push(`arrive: ${JSON.stringify(await api("/api/fixture/incoming", { conversation: "email:thread-1", from_name: "Paula Vance", from_email: "paula@vendor.example",
    subject: "RE: Your review of the tool?", body: "Hi Alex, can you also send the pricing sheet? Paula",
    verdict: { intent: "task", kind: "general", why: "asks for the pricing sheet", asks_owner: true, sender_class: "person" } }))}`);
  const d = await api(`/api/tasks/${taskId}`);
  said.push(`task now: ${d.task?.Status || d.Status} origin ${JSON.stringify(d.origin)}`);
  await mkdir(OUT, { recursive: true });
  const page = await h.newPage(), errors = [], reqs = [];
  page.on("pageerror", (e) => errors.push(e.message)); page.on("console", (m) => { if (m.type() === "error") errors.push(m.text().slice(0, 300)); });
  page.on("request", (r) => { if (r.method() !== "GET") reqs.push(`${r.method()} ${new URL(r.url()).pathname}`); });
  await page.setViewport({ width: 1440, height: 1000 });
  await page.goto(`${h.ui}/#task=${taskId}`, { waitUntil: "domcontentloaded" });
  await sleep(8000);
  await page.screenshot({ path: path.join(OUT, "0-held.png") });
  said.push(`kept copy on first open: ${await page.evaluate(() => !!document.querySelector("[data-tq-kept]"))}`);
  // ...a REVISIT: another task, then back - drawn from the last read (a kept copy) until the fresh one lands
  const other = (await api("/api/fixture/mail-task", { title: "Another thread", conversation: "email:thread-2" })).taskId;
  await page.evaluate((id) => { window.location.hash = `#task=${id}`; }, other); await sleep(4000);
  await page.evaluate((id) => { window.location.hash = `#task=${id}`; }, taskId);
  const look = [];
  for (let i = 0; i < 30; i++) { look.push(await page.evaluate(() => (document.querySelector("[data-tq-kept]") ? "K" : ".") + (/trust/i.test([...document.querySelectorAll("button")].map((b) => b.innerText).join("|")) ? "t" : "-"))); await sleep(200); }
  said.push(`revisit, every 200ms (K kept copy, t trust drawn): ${look.join(" ")}`);
  await sleep(2000);
  const btns = await page.evaluate(() => [...document.querySelectorAll("button")].filter((b) => /trust/i.test(b.innerText)).map((b) => {
    const r = b.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2, top = document.elementFromPoint(x, y);
    return { text: b.innerText.trim(), disabled: b.disabled, x, y, onTop: !!top && (top === b || b.contains(top)), top: top ? `${top.tagName}.${top.className}`.slice(0, 120) : "" }; }));
  said.push(`trust buttons: ${JSON.stringify(btns)}`);
  said.push(`page: ${(await page.evaluate(() => document.body.innerText)).replace(/\s+/g, " ").slice(0, 900)}`);
  const b = btns.find((x) => !x.disabled);
  if (b) {
    reqs.length = 0;
    await page.mouse.move(b.x, b.y, { steps: 8 }); await sleep(200); await page.mouse.down(); await sleep(90); await page.mouse.up();
    await sleep(4000);
    said.push(`after press, requests: ${JSON.stringify(reqs)}`);
    await page.screenshot({ path: path.join(OUT, "1-after-press.png") });
    said.push(`after: ${(await page.evaluate(() => document.body.innerText)).replace(/\s+/g, " ").slice(0, 600)}`);
  }
  // ...THE SAME ON A BIG HOME (the owner's: a task's read took 7-18 s): a second such task, seen once, left, and come back to while its read is slow
  const { taskId: t2 } = await api("/api/fixture/mail-task", { title: "Contract renewal", conversation: "email:thread-3", owed: true });
  const op2 = await api("/api/operations", { kind: "task.complete", target: t2, params: {} });
  await api(`/api/operations/${op2.id}/execute`, { version: op2.version });
  await api("/api/fixture/incoming", { conversation: "email:thread-3", from_name: "Omar Keller", from_email: "omar@keller.example", subject: "RE: Contract renewal",
    body: "Hi Alex, one more question on the renewal. Omar", verdict: { intent: "task", kind: "general", why: "asks a question", asks_owner: true, sender_class: "person" } });
  await page.evaluate((id) => { window.location.hash = `#task=${id}`; }, t2); await sleep(5000);
  // ...past the two minutes a task's read is held fresh (taskDetail TTL): the revisit draws the last read, a kept copy, until the slow one lands
  await page.evaluate((id) => { window.location.hash = `#task=${id}`; }, other); await sleep(125000);
  await api("/api/fixture/slow-reads", { secs: 8 });
  await page.evaluate((id) => { window.location.hash = `#task=${id}`; }, t2);
  reqs.length = 0;
  const seen2 = [];
  for (let i = 0; i < 36; i++) {
    const st = await page.evaluate(() => { const b = [...document.querySelectorAll("button")].find((x) => /^Trust /.test(x.innerText.trim()));
      const r = b?.getBoundingClientRect(); return { k: !!document.querySelector("[data-tq-kept]"), b: !!b, x: r ? r.left + r.width / 2 : 0, y: r ? r.top + r.height / 2 : 0 }; });
    seen2.push(`${st.k ? "K" : "."}${st.b ? "t" : "-"}`);
    if (i === 6 && st.b) { await page.mouse.click(st.x, st.y); seen2.push("PRESS"); }
    await sleep(500);
  }
  said.push(`slow revisit, every 500ms (K kept copy, t trust drawn), pressed at 3 s: ${seen2.join(" ")}`);
  said.push(`requests from that press: ${JSON.stringify(reqs)}`);
  await page.screenshot({ path: path.join(OUT, "2-slow-revisit.png") });
  await api("/api/fixture/slow-reads", { secs: 0 });
  said.push(`errors: ${JSON.stringify(errors)}`);
} catch (e) { said.push(`FAILED ${e.stack}`); }
finally { await writeFile(path.join(OUT, "said.txt"), said.join("\n\n")); console.log(said.join("\n\n")); await h.close(); }
