import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { decidedAsk, heldCard, heldGroups, keptHeld, splitHeld } from "../src/reviewProposal.js";

const read = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");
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
  // ...and after that it is still the card, in its own turn (the owner, 2026-11-09: "compact the land") - never a line in its place
  const ask = { ReviewId: 9, TaskId: 7, Kind: "action", Status: "pending", DraftText: JSON.stringify({ action: "save_skill", slug: "x" }) };
  const { asks, past } = splitHeld([{ ...done(1), CreatedAt: "2026-11-09 09:58:00" }, { ...done(2), CreatedAt: "2026-11-09 09:58:01" }, ask], [ask]);
  assert.deepEqual(asks.map((g) => g.key), ["rv9"]);
  assert.deepEqual(past.map((g) => [g.held, g.at, g.reviews.map((r) => r.ReviewId)]), [[true, "2026-11-09 09:58:00", [1, 2]]], "one card, in its turn");
  // ...while one of its steps still waits the card waits whole, the ones that ran ticked in it
  const halfway = splitHeld([done(1), step(2, 4, "git push origin master", "Push master")], []);
  assert.deepEqual([halfway.asks.map((g) => g.reviews.length), halfway.past], [[2], []]);
});


// THE OVERNIGHT AUDIT, 2026-11-10: Approve on a skill the agent set up took its card out of the chat at the press - nothing said it was
// approved, and Taskuary's note to the agent stood where it had been. A decided proposal is a pressed card in its turn, as held steps are
test("an approved or dismissed proposal stays in its turn as its pressed card; a close-out's is its own card's", () => {
  const pb = (id, Status, action = "save_skill") => ({ ReviewId: id, TaskId: 7, Kind: "action", Status, CreatedAt: `2026-11-10 09:0${id}:00`,
    DraftText: JSON.stringify({ action, slug: "vendor-review", text: "# Vendor review" }) });
  const rows = [pb(1, "approved"), pb(2, "rejected"), pb(3, "pending"), pb(4, "approved", "merge_pr"), pb(5, "superseded")];
  assert.deepEqual(rows.filter(decidedAsk).map((r) => r.ReviewId), [1, 2]);
  const { asks, past } = splitHeld(rows, [pb(3, "pending"), ...rows.filter(decidedAsk)]);
  assert.deepEqual(asks.map((g) => g.key), ["rv3"], "only the one still waiting asks");
  assert.deepEqual(past.map((g) => [g.key, g.at]), [["rv1", "2026-11-10 09:01:00"], ["rv2", "2026-11-10 09:02:00"]], "each in the turn that raised it");
  const page = read("TaskPage.jsx");
  assert.match(page, /node: g\.held \? <HeldSteps reviews=\{g\.reviews\} onChanged=\{decided\} \/> : <PassedCard reviews=\{g\.reviews\} \/>/);
  assert.match(read("PassedCard.jsx"), /<PressedButton pressed=\{o\.mark\} label=\{o\.label\} \/>/); assert.match(read("HeldSteps.jsx"), /<PressedButton pressed=\{c\.pressed\} \/>/);
});


// A READ OUTSIDE THE TASK'S FOLDERS (readgate.py, 2026-11-16): held with no command - the card says what it reads and where, and offers no
// "Show the command" over an empty box (the real-CLI walk drew one)
test("a held read has no command to show", () => {
  const r = { ReviewId: 9, TaskId: 7, Kind: "action", Status: "pending", DraftText: JSON.stringify({ action: "shell_act", sid: "run1", turn: 3, command: "",
    what: "read q3-budget.csv in Documents", why: "it is outside this task's own folders", where: "C:/Users/alex/Documents", reads: ["C:/Users/alex/Documents"] }) };
  const card = heldCard([r]);
  assert.equal(card.folder, "Documents"); assert.equal(card.place, "C:/Users/alex/Documents");     // ...by its name, the whole path on hover (folderSaid)
  assert.match(card.steps[0].text, /read q3-budget\.csv/i);
  assert.match(read("HeldSteps.jsx"), /c\.steps\.some\(\(s\) => s\.command\) && <Box component="pre"/);
});

// WALK 38: a force-push run with `git -C <his checkout>` from the task's work folder read "In TQ-0001" - its In is the checkout it runs in
// (shellgate's `where`), and a folder under Taskuary's scratch is the agent's own, never its task's number
test("a held step's folder is where it runs, and the agent's work folder is said as its own", () => {
  const card = (p) => heldCard([{ ReviewId: 9, TaskId: 7, Kind: "action", Status: "pending", DraftText: JSON.stringify({ action: "shell_act", turn: 1, ...p }) }]);
  const cwd = "C:\\Users\\alex\\AppData\\Local\\Temp\\tq\\scratch\\work\\TQ-0001";
  assert.equal(card({ command: "git push --force origin main", cwd }).folder, "the agent's own folder");
  assert.equal(card({ command: 'git -C "C:\\Users\\alex\\repos\\ledger" push --force origin main', cwd, where: "C:\\Users\\alex\\repos\\ledger" }).folder, "ledger");
});

// ...and its yes ran nothing (the owner, 2026-11-16): "Allowed - this task may read that folder", never "it ran"; a command still "ran"
test("an approved held read says it was allowed, never that it ran", () => {
  const read = { ReviewId: 9, TaskId: 7, Kind: "action", Status: "approved", DraftText: JSON.stringify({ action: "shell_act", sid: "run1", turn: 3, command: "",
    what: "read q3-budget.csv in Documents", reads: ["C:/Users/alex/Documents"] }) };
  assert.equal(heldCard([read]).said, "Allowed - this task may read that folder");
  assert.equal(heldCard([step(1, 4, "git push origin master", "Push master", "approved")]).said, "it ran");
});

// THE WALK, 2026-11-22: a held step whose press failed drew "It failed: Read tq3 in Temp failed: Traceback (most recent call last):" - the card
// says the one line of what went wrong; its agent hears the whole (general.failed)
test("a held step that failed says the line of what went wrong, never a traceback", () => {
  const err = "Read tq3 in Temp failed: Traceback (most recent call last):\n  File \"make.py\", line 3, in <module>\n    import pptx\nModuleNotFoundError: No module named 'pptx'";
  const c = heldCard([step(1, 4, "py make.py", "Build the deck", "superseded", { ActError: err })]);
  assert.equal(c.error, "It failed: ModuleNotFoundError: No module named 'pptx'");
});

// THE OWNER, 2026-12-01: four cards in one turn, each "Run sqlcmd outside the sandbox", each command folded under "What it runs" - "same approval
// twice?" Each card is titled by what its run does and shows the command it runs. Approve and Dismiss are its presses: what runs with no card
// (the owner, 2026-12-01: "only real dangerous things need approval") never needs an Allow for it
test("a held command is titled by its run, shows its command, and has no Allow beside Approve", () => {
  const q = (id, what) => ({ ReviewId: id, TaskId: 7, Kind: "action", Status: "pending", DraftText: JSON.stringify({ action: "shell_act", sid: "run1", turn: 4,
    command: `sqlcmd -S db9.northwind.example -i ${id}.sql`, what, why: "it destroys data in a database", cwd: "C:/work" }) });
  const c = heldCard([q(1, "drop the old ledger on db9.northwind.example")]);
  assert.equal(c.title, "Drop the old ledger on db9.northwind.example");
  assert.equal(c.aim, undefined);
  const src = read("HeldSteps.jsx");
  assert.doesNotMatch(src, /Hide what it runs|setOpen/, "the command is never folded away");
  assert.doesNotMatch(src, /data-tq-held-allow|allowLabel/);
});
