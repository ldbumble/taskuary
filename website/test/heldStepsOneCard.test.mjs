import assert from "node:assert/strict";
import test from "node:test";
import { decidedAsk, heldCard, heldGroups, keptHeld, mergeRun } from "../src/reviewProposal.js";

test("a late running response cannot reopen Stop after the same run ends", () => {
  const live = { run: "a", running: true }, ended = { run: "a", running: false, phase: "finished" };
  assert.equal([ended, live].reduce(mergeRun, live), ended);
  assert.equal([live, ended].reduce(mergeRun, live), ended);
  assert.equal(mergeRun({ ...live }, live), live, "still running allows retry");
  assert.equal(mergeRun({ ...ended, run: "b" }, live), live);
});

const step = (id, turn, command, about, status = "pending", extra = {}) => ({ ReviewId: id, TaskId: 7, Kind: "action", Status: status,
  DraftText: JSON.stringify({ action: "shell_act", sid: "run1", turn, command, about, why: "it leaves this computer", cwd: "C:\work\portal" }), ...extra });

// THE OWNER, 2026-11-09: "this should be one action button and one card"
test("two held steps of one turn are one card with one Approve; another turn's step is its own", () => {
  const a = step(1, 4, "git merge master && git push origin deploy", "Merge master into deploy and push"),
    b = step(2, 4, "git push origin master", "Push master"), c = step(3, 9, "git push origin v2", "Push the tag");
  const other = { ReviewId: 5, TaskId: 7, Kind: "action", Status: "pending", DraftText: JSON.stringify({ action: "save_skill", slug: "x" }) };
  const gs = heldGroups([a, b, c, other]);
  assert.deepEqual(gs.map((g) => g.reviews.map((r) => r.ReviewId)), [[1, 2], [3], [5]]);
  assert.deepEqual(gs.map((g) => !!g.held), [true, true, false]);
  const card = heldCard(gs[0].reviews);
  assert.equal(card.title, "Merge master into deploy and push - 2 steps");
  assert.equal(card.why, "Held before it ran - it leaves this computer.", "why it waits, once");
  assert.equal(card.folder, "C:\work\portal");
  assert.deepEqual(card.steps.map((s) => s.text), ["Merge master into deploy and push", "Push master"]);
  assert.deepEqual(card.waiting, [1, 2], "the one Approve sends every waiting step, in order");
  assert.equal(card.pressed, null);
});

// THE OWNER, 2026-12-28: "whole goal is to give user enough info to decide" - the agent's words were kept with the card and never drawn
test("a held command says what it does in its agent's words, waiting and once pressed", () => {
  const p = { action: "shell_act", turn: 4, command: "bash merge_deploy.sh", what: "merge a pull request", about: "Merges #13 and deploys it live. Checks passed. I recommend it." };
  const row = (Status) => ({ ReviewId: 1, TaskId: 7, Kind: "action", Status, DraftText: JSON.stringify(p) });
  assert.equal(heldCard([row("pending")]).about, p.about);
  assert.equal(heldCard([row("approved")]).about, p.about);
  assert.equal(heldCard([step(1, 4, "git push", "Push master")]).about, "", "never the title said twice");
});

test("a row filed before turns were stamped stays its own card", () => {
  const old = (id) => ({ ...step(id, null, "git push", "Push"), DraftText: JSON.stringify({ action: "shell_act", sid: "run1", command: "git push" }) });
  assert.equal(heldGroups([old(1), old(2)]).length, 2);
});

test("pressed, the card stays in the turn with the press it took and what came of it", () => {
  const done = (id) => step(id, 4, "git push", "Push", "approved", { DecidedAt: "2026-11-09 10:05:00",
    FinalText: JSON.stringify({ action: "shell_act", command: "git push", result: { said: "https://github.com/northwind/portal/actions/runs/1" } }) });
  const c = heldCard([done(1), done(2)]);
  assert.equal(c.pressed, "approved"); assert.equal(c.said, "2 of 2 ran"); assert.match(c.url, /actions\/runs\/1/);
  assert.deepEqual(c.steps.map((s) => s.state), ["ran", "ran"]);
  const half = heldCard([done(1), step(2, 4, "git push origin master", "Push master")]);
  assert.equal(half.pressed, null); assert.deepEqual(half.waiting, [2], "after a failure Approve runs only what is left");
  assert.equal(heldCard([step(1, 4, "x", "X", "rejected"), step(2, 4, "y", "Y", "rejected")]).pressed, "dismissed");
  // ...kept until the owner writes again
  const said = (at) => [{ ActorType: "assistant_user", CreatedAt: at }];
  assert.deepEqual(keptHeld([done(1)], said("2026-11-09 10:00:00")).map((r) => r.ReviewId), [1]);
  assert.deepEqual(keptHeld([done(1)], said("2026-11-09 10:10:00")), []);
});

// WALK 38: a force-push run with `git -C <his checkout>` from the task's work folder read "In TQ-0001" - its In is the checkout it runs in
// (shellgate's `where`), and a folder under Taskuary's scratch is the agent's own, never its task's number
test("a held step's folder is where it runs, and the agent's work folder is said as its own", () => {
  const card = (p) => heldCard([{ ReviewId: 9, TaskId: 7, Kind: "action", Status: "pending", DraftText: JSON.stringify({ action: "shell_act", turn: 1, ...p }) }]);
  const cwd = "C:\\Users\\alex\\AppData\\Local\\Temp\\tq\\scratch\\work\\TQ-0001";
  assert.equal(card({ command: "git push --force origin main", cwd }).folder, "the agent's own folder");
  assert.equal(card({ command: 'git -C "C:\\Users\\alex\\repos\\ledger" push --force origin main', cwd, where: "C:\\Users\\alex\\repos\\ledger" }).folder, "ledger");
});
// THE WALK, 2026-11-22: a held step whose press failed drew "It failed: Read tq3 in Temp failed: Traceback (most recent call last):" - the card
// says the one line of what went wrong; its agent hears the whole (verdicts.told)
test("a held step that failed says the line of what went wrong, never a traceback", () => {
  const err = "Read tq3 in Temp failed: Traceback (most recent call last):\n  File \"make.py\", line 3, in <module>\n    import pptx\nModuleNotFoundError: No module named 'pptx'";
  const c = heldCard([step(1, 4, "py make.py", "Build the deck", "superseded", { ActError: err })]);
  assert.equal(c.error, "It failed: ModuleNotFoundError: No module named 'pptx'");
});


// HIS LIVE TASK, 2026-12-08: an hour-long job pressed from a chat read "approved" and nothing else - "not sure what it's doing??". The owner,
// 2026-12-09: never a task of its own - "a new card not on the approval card of course showing what's happening", "a bulk card for any purpose",
// "never take up the whole screen.. all cards are the same left side". The card he pressed stays as he pressed it; under it, the run is the
// Progress, output and Stop share the approval card. Rendered without a browser.
const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: "const a = { get: async () => ({ data: {} }), post: async () => ({ data: {} }), interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } }, create: () => a }; export default a;" })); } };
const drawHeld = async () => {
  const { build } = await import("esbuild"), { writeFileSync } = await import("node:fs"), { join } = await import("node:path"), { pathToFileURL } = await import("node:url");
  const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
    import React from "react"; import { renderToStaticMarkup } from "react-dom/server.browser"; import HeldSteps from "./src/HeldSteps.jsx";
    export const held = (rs) => renderToStaticMarkup(<HeldSteps reviews={rs} />);` },
    bundle: true, write: false, format: "esm", jsx: "automatic", platform: "node", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"' },
    loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
  const f = join((await import("../browser/tempdirs.mjs")).ownTemp("tq-runcard-"), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
  return (await import(pathToFileURL(f).href)).held;
};
test("TQ-1633 December 18 ruling keeps progress and Stop inside the pressed card", async () => {
  const { JSDOM } = await import("jsdom"), held = await drawHeld();
  const tail = Array.from({ length: 30 }, (_, i) => `FULL: batch ${Math.min(5, 1 + (i >> 3))}/5 row ${i}`).join("\n");
  const running = { run: "7-a", phase: "running", running: true, secs: 720, command: "py full_once.py", log: "C:/out/TQ-0007/run-7-a.log", tail,
    progress: { done: 3, of: 5, pct: 60, text: "batch 3/5" } };
  const ended = { ...running, phase: "finished", running: false, exit: 0, secs: 2820, tail: `${tail}\nupload: done` };
  const pressed = (run) => ({ ReviewId: 4, TaskId: 7, Kind: "action", Status: "approved", DecidedAt: "2026-12-08 23:03:00",
    DraftText: JSON.stringify({ action: "shell_act", turn: 1, command: "py full_once.py", about: "Run the full backup once" }),
    FinalText: JSON.stringify({ action: "shell_act", command: "py full_once.py", result: { run: "7-a", said: "Started at 23:03" } }), view: { state: "done", mark: "approved", run } });
  const c = heldCard([pressed(running)]);
  assert.equal(c.run, "7-a"); assert.equal(c.runAt.progress.text, "batch 3/5"); assert.equal("runTask" in c, false, "no task of its own");
  const look = (run) => {
    const d = new JSDOM(`<body>${held([pressed(run)])}</body>`).window.document;
    const cards = [...d.querySelectorAll(".tq-turn-frame")].filter((e) => !e.parentElement.closest(".tq-turn-frame"));
    const [mine] = cards, proc = mine.querySelector("[data-tq-kept-run]"), body = proc;
    return { n: cards.length, mine: mine.outerHTML, proc, rows: body ? [...body.children].map((e) => [...e.attributes].map((a) => a.name).find((x) => x.startsWith("data-tq-")) || e.tagName) : [],
      said: proc?.querySelector("[data-tq-bulk-progress] > :last-child")?.textContent || "", tail: proc?.querySelector("[data-tq-run-tail]") };
  };
  const a = look(running), b = look(ended);
  assert.equal(a.n, 1);
  assert.equal(b.n, 1);
  assert.match(a.mine, /data-tq-kept-run/);
  assert.equal(a.proc.getAttribute("data-tq-run-state"), "running");
  assert.match(a.said, /^Running · batch 3\/5 · 12 min$/); assert.match(b.said, /^Finished · exit 0 · 47 min$/);
  assert.doesNotMatch(a.proc.outerHTML + b.proc.outerHTML, /TQ-\d|#task=/, "it never names or links a task of its own");
  assert.ok(a.tail && b.tail, "progress and final output share the same region");
  // ...the card's width, the left side, like every card: no width of its own, and its output a few lines in a box of their height - never a scroller
  for (const x of [a, b]) {
    assert.doesNotMatch(x.proc.getAttribute("class"), /tq-turn-wide/); assert.doesNotMatch(x.proc.getAttribute("style") || "", /width/);
    assert.ok(x.tail.textContent.split("\n").length <= 4, x.tail.textContent);
    assert.doesNotMatch(x.proc.innerHTML, /overflow(-y)?:\s*(auto|scroll)/, "no scroller inside the card");
  }
  assert.match(b.tail.textContent, /upload: done$/);
  assert.ok(a.proc.querySelector("[data-tq-run-stop]") && !b.proc.querySelector("[data-tq-run-stop]"), "Stop only while it runs");
  assert.ok(a.proc.querySelector("[data-tq-run-log]") && b.proc.querySelector("[data-tq-run-log]"), "its whole log a click away");
});

test("a process's one line: a bulk run's count, a command's own counter - one bar for both", async () => {
  const { bulkBar, commandBar } = await import("../src/bulkCard.js");
  assert.deepEqual(bulkBar({ state: "running", total: 4, done: 1, failed: 1, left: 0 }, { total: 4 }), { shown: true, value: 50, said: "2 of 4 · 1 done · 1 failed" });
  assert.equal(bulkBar(null, { total: 4 }).shown, false);
  const run = { phase: "running", running: true, secs: 715, progress: { pct: 60, text: "batch 3/5" } };
  assert.deepEqual(commandBar(run, 3600), { shown: true, value: 60, said: "Running · batch 3/5 · 1 h 11 min" });
  assert.equal(commandBar({ ...run, progress: null }).value, null, "nothing countable: a moving bar");
  assert.deepEqual(commandBar({ ...run, phase: "failed", running: false, exit: 1, secs: 30 }), { shown: true, value: 60, said: "Failed · exit 1 · 30 s" });
});

// THE OWNER, 2026-12-31: a press queued behind its agent's turn read "Running…" for good, nothing running. It says it waits, and for what, till it runs
test("a press queued behind the agent's turn says so, and reads running only once it runs", async () => {
  const { JSDOM } = await import("jsdom"), held = await drawHeld(), said = "Queued - it runs as soon as the agent's turn in that folder ends.";
  const row = (id, view) => step(id, 4, "git push origin deploy", "Push the branch", "pending", { view: { state: "pressed", mark: "", ...view } });
  const look = (...rs) => new JSDOM(`<body>${held(rs)}</body>`).window.document, press = (d) => d.querySelector("[data-tq-held-approve]");
  const q = look(row(1, { queued: true, words: said }));
  assert.match(press(q).textContent, /Queued/); assert.doesNotMatch(q.body.textContent, /Running/); assert.ok(press(q).disabled, "a second press has nothing to do");
  assert.equal(q.querySelector("[data-tq-held-queued]").textContent, said);
  const r = look(row(1, { words: "Doing it…" }), row(2, { queued: true, words: said }));
  assert.match(press(r).textContent, /Running/, "one of its steps runs"); assert.equal(r.querySelector("[data-tq-held-queued]"), null);
});
