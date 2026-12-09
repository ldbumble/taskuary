import assert from "node:assert/strict";
import test from "node:test";
import { decidedAsk, heldCard, heldGroups, keptHeld } from "../src/reviewProposal.js";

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
// says the one line of what went wrong; its agent hears the whole (general.failed)
test("a held step that failed says the line of what went wrong, never a traceback", () => {
  const err = "Read tq3 in Temp failed: Traceback (most recent call last):\n  File \"make.py\", line 3, in <module>\n    import pptx\nModuleNotFoundError: No module named 'pptx'";
  const c = heldCard([step(1, 4, "py make.py", "Build the deck", "superseded", { ActError: err })]);
  assert.equal(c.error, "It failed: ModuleNotFoundError: No module named 'pptx'");
});


// HIS LIVE TASK, 2026-12-08: an hour-long job pressed from a chat read "approved" and nothing else - "not sure what it's doing??". A long run is
// a task of its own; its card says where and how far, its time moving between reads, then how it ended; its page's bar is its output's counter
test("a long run's card says where it runs and how far, then how it ended", async () => {
  const { barOf, runSaid } = await import("../src/reviewProposal.js");
  const run = { run: "7-a", phase: "running", running: true, secs: 715, task: 12, progress: { done: 3, of: 5, pct: 60, text: "batch 3/5" } };
  assert.equal(runSaid(run, 5, true), "Running in TQ-0012 · batch 3/5 · 12 min");
  assert.equal(runSaid(run, 3600, true), "Running in TQ-0012 · batch 3/5 · 1 h 11 min", "its time moves on between reads");
  assert.equal(runSaid({ ...run, phase: "finished", running: false, exit: 0, secs: 2820 }, 99, true), "Finished · exit 0 · 47 min");
  assert.equal(runSaid({ ...run, phase: "failed", running: false, exit: 1, secs: 30 }), "Failed · exit 1 · 30 s");
  assert.deepEqual(barOf(run), { variant: "determinate", value: 60, label: "batch 3/5 · 60%" });
  assert.equal(barOf({ ...run, progress: null }).variant, "indeterminate", "nothing countable: a moving bar, the same row");
  assert.equal(barOf({ ...run, phase: "finished", running: false }).value, 100);
  // ...and the card knows its run's task from its press, before its first read
  const done = { ReviewId: 4, TaskId: 7, Kind: "action", Status: "approved", DecidedAt: "2026-12-08 23:03:00",
    DraftText: JSON.stringify({ action: "shell_act", turn: 1, command: "py full_once.py" }),
    FinalText: JSON.stringify({ action: "shell_act", command: "py full_once.py", result: { run: "7-a", task: 12, said: "Started at 23:03" } }), view: { state: "done", mark: "approved", run } };
  const c = heldCard([done]);
  assert.equal(c.run, "7-a"); assert.equal(c.runTask, 12); assert.equal(c.runAt.progress.text, "batch 3/5"); assert.equal(c.said, "", "its run line says it, nothing beside");
});
