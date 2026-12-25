import test from "node:test";
import assert from "node:assert/strict";
import { ROW_MOST, TASK_GROUPS, capRow, foldRow, groupOf, sectionsOf, taskButtons } from "../src/actionRow.js";

const v = (id, extra = {}) => ({ id, label: id, ...extra });
const ids = (list) => list.map((x) => (x.change ? "change" : x.v.id));
const grps = (list) => sectionsOf(list).map((s) => s.grp);

test("the grouping table: Finish, Pass on, Agent, More - every verb in one group, the listed ones where the owner put them", () => {
  assert.deepEqual(TASK_GROUPS.map(([g]) => g), ["finish", "later", "agent", "more"]);
  const all = TASK_GROUPS.flatMap(([, , ks]) => ks);
  assert.equal(new Set(all).size, all.length, "a verb is in one group only");
  for (const [k, g] of [["done", "finish"], ["reopen", "finish"], ["close-note", "finish"], ["hand", "later"], ["remind", "later"], ["nat", "later"],
    ["watch", "later"], ["run-another", "agent"], ["send-general", "agent"], ["diff", "agent"], ["attach", "agent"], ["share", "more"]]) assert.equal(groupOf(v(k)), g, k);
  assert.equal(groupOf("change"), "more");
  // ...a verb not listed goes by its kind, else More; a draft's own verbs (`<rid>:approve`) by their last part
  assert.equal(groupOf(v("coding_agent")), "agent");
  assert.equal(groupOf(v("r12:approve")), "finish");
  assert.equal(groupOf(v("kind")), "more");
  assert.equal(groupOf(v("something-new")), "more");
});

test("the order: by section, then the table's order, gathered off every pane", () => {
  const by = { head: [v("close-note"), v("done")], from: [v("nat"), v("remind"), v("watch")], agent: [v("hand"), v("reply", { tone: "p" }), v("run-another")],
    share: [v("share")], change: [v("kind")] };
  assert.deepEqual(ids(taskButtons(by)), ["done", "close-note", "hand", "remind", "nat", "watch", "run-another", "reply", "share", "change"]);
  assert.deepEqual(grps(taskButtons(by)), ["finish", "later", "agent", "more"]);
  // ...by state: no Hand it to a person, a closed task's Reopen in Mark done's place - the others keep their order
  assert.deepEqual(ids(taskButtons({ ...by, agent: [v("reply")] })), ["done", "close-note", "remind", "nat", "watch", "reply", "share", "change"]);
  assert.deepEqual(ids(taskButtons({ head: [v("close-note"), v("reopen")] })), ["reopen", "close-note"]);
  assert.deepEqual(ids(taskButtons(by, (x) => x.id === "nat")), ["done", "close-note", "hand", "remind", "watch", "run-another", "reply", "share", "change"]);
  assert.deepEqual(ids(taskButtons({ head: [v("done")], agent: [v("done")] })), ["done"], "drawn once");
  assert.deepEqual(ids(taskButtons({ head: [v("x2"), v("x1")] })), ["x2", "x1"], "unlisted ones as they came");
});

test("a hairline only between sections that have something in them", () => {
  assert.deepEqual(grps(taskButtons({ head: [v("done")], share: [v("share")] })), ["finish", "more"], "no Pass on, no Agent: one divider");
  assert.deepEqual(grps(taskButtons({ agent: [v("run-another")] })), ["agent"], "one section: no divider");
  assert.deepEqual(grps([]), []);
  const secs = sectionsOf(taskButtons({ head: [v("done"), v("close-note")], from: [v("remind")] }));
  assert.deepEqual(secs.map((s) => s.items.length), [2, 1]);
});

test("the fold goes from the right - More, then Agent, then Pass on - and never takes Mark done or the lit move", () => {
  const by = { head: [v("done"), v("close-note")], from: [v("remind"), v("nat")], agent: [v("run-another", { tone: "p" }), v("attach")], share: [v("share")], change: [v("kind")] };
  const row = taskButtons(by), fold = (n) => foldRow(row, n);
  assert.deepEqual(ids(fold(0).shown), ids(row));
  assert.deepEqual(ids(fold(2).out), ["share", "change"], "More first");
  assert.deepEqual(ids(fold(3).out), ["attach", "share", "change"], "then Agent - its lit move stays");
  assert.deepEqual(ids(fold(5).out), ["remind", "nat", "attach", "share", "change"], "then Pass on");
  assert.equal(fold(0).loose, 6);
  assert.deepEqual(ids(fold(99).shown), ["done", "run-another"], "Mark done and the lit move never fold");
  assert.deepEqual(ids(foldRow(taskButtons({ head: [v("reopen")], share: [v("share")] }), 9).shown), ["reopen"], "nor Reopen in Mark done's place");
});

test("three moves and More at any width: what never folds, then the ones pressed most, in the row's own order", () => {
  const by = { head: [v("close-note"), v("done")], from: [v("nat"), v("remind"), v("watch")], agent: [v("hand"), v("reply"), v("run-another")], share: [v("share")], change: [v("kind"), v("priority")] };
  const { up, tucked } = capRow(taskButtons(by));
  assert.deepEqual(ids(up), ["done", "remind", "reply"]);
  assert.deepEqual(tucked.map((x) => x.id), ["close-note", "hand", "nat", "watch", "run-another", "share", "kind", "priority"], "nothing is lost: the rest are in More");
  assert.deepEqual(ids(capRow(taskButtons({ ...by, from: [v("nat", { tone: "p" }), v("remind")] })).up), ["done", "nat", "reply"], "the lit move is always in view");
  // ...what this task alone asks of him comes before any everyday move, and one he cannot take now gives up its place
  assert.deepEqual(ids(capRow(taskButtons({ ...by, agent: [v("reply"), v("diff"), v("7:fix", { group: "decide" })] })).up), ["done", "reply", "7:fix"], "a failed send's fix is a button, not a line in a menu");
  const shut = { disabled: true, why: "it is closed" }, closed = { head: [v("reopen")], from: [v("remind", shut), v("watch", shut)], share: [v("share")], change: [v("kind", shut)] };
  assert.deepEqual(ids(capRow(taskButtons(closed)).up), ["reopen", "share"]);
  assert.deepEqual(ids(capRow(taskButtons({ ...closed, from: [v("remind", { ...shut, inert: true }), v("watch", { ...shut, inert: true })] })).up), ["reopen", "remind", "watch"], "a row held for a beat keeps its places");
  const four = taskButtons({ head: [v("done")], from: [v("remind")], agent: [v("reply")], share: [v("share")] });
  assert.equal(capRow(four).up.length, ROW_MOST + 1, "one left over stands where More would"); assert.equal(capRow(four, [v("hand")]).up.length, ROW_MOST);
});

// A HELD TASK'S ONE WAY ON IS THE ROW'S FIRST MOVE, FILLED (walk 15 H2): Trust went through the row as an unlisted verb, lost its fill and
// sat in More ▾ while the chat said "no agent works on this until you do"
test("held for a sender: Trust stands first on the row, filled, and never folds - on the desk's strip and the phone's row alike", async () => {
  const { taskMoves } = await import("../src/taskMoves.js"), { rowOf, splitRow, pillsOf, phoneRow } = await import("../src/actionRow.js");
  const w = { label: (k) => k, hint: () => "", doneHint: "", natTitle: "", repo: "Choose where the code is", repoHint: "" }, run = new Proxy({}, { get: () => () => {} });
  const verbs = taskMoves({ trust: { label: "Trust PhishGuard" }, repo: {} }, run, w);
  const row = taskButtons(splitRow(rowOf({ list: verbs, ref: "" }), { open: "agent" }).by), first = row[0];
  assert.equal(first.v.id, "trust");
  assert.equal(first.v.tone, "p", "filled");
  assert.equal(first.grp, "finish");
  assert.ok(foldRow(row, 99).shown.some((x) => x.v?.id === "trust"), "never folded into More");
  const phone = rowOf({ list: verbs, ref: "" });
  assert.equal(pillsOf(phone).lead?.id, "trust", "the phone's lead");
  assert.equal(phoneRow(phone).shown[0]?.id, "trust", "first on the phone's row too");
  // ...a start held for its repository is the same: the task's one way on
  const held = taskMoves({ repo: { held: true, can: true } }, run, w), r2 = taskButtons(splitRow(rowOf({ list: held, ref: "" }), { open: "agent" }).by);
  assert.deepEqual([r2[0].v.id, r2[0].v.tone], ["repo", "p"]);
});

// A WATCHED TASK IS SOMEBODY ELSE'S TO HANDLE (the owner, 2026-11-25: "Trust <name>" stood lit on a thread a colleague is answering): its Trust
// is no move owed - it waits unlit, and the watch's own move stands on the row
test("watched, though held for a sender: nothing filled, Stop watching on the row, Trust unlit", async () => {
  const { calMoves, taskMoves } = await import("../src/taskMoves.js"), { rowOf, splitRow, pillsOf } = await import("../src/actionRow.js");
  const w = { label: (k, s) => (k === "watch" && s === "on" ? "Stop watching" : k), hint: () => "", doneHint: "", natTitle: "", repo: "", repoHint: "" };
  const run = new Proxy({}, { get: () => () => {} });
  const verbs = taskMoves({ trust: { label: "Trust Gail" }, watching: true, repo: {} }, run, w);
  const row = taskButtons(splitRow(rowOf({ list: verbs, ref: "" }), { open: "agent" }).by);
  assert.ok(!row.some((x) => x.v?.tone === "p"), "nothing lit as owed");
  assert.ok(!row.some((x) => x.v?.unblocks), "Trust unblocks no work of his");
  const phone = rowOf({ list: verbs, ref: "" });
  // ...as a coding task at work asks for a time too: the desk's three moves still hold it
  const live = [...calMoves({ invite: false }, run, w), { id: "diff", group: "agent", label: "Review changes" }, ...verbs];
  assert.deepEqual(ids(capRow(taskButtons(splitRow(rowOf({ list: live, ref: "" }), { open: "agent" }).by)).up), ["done", "watch", "find_time"]);
  assert.ok(phone.decide.some((x) => x.label === "Stop watching"), "the watch's move stands on the row, out of More");
  assert.ok(phone.more.some((x) => x.id === "trust"), "Trust waits in More");
  assert.notEqual(pillsOf(phone).lead?.id, "trust", "nor leads the phone's row");
});

test("a task he made himself offers no Watch it; one he is watching can still stop it", async () => {
  const { taskMoves } = await import("../src/taskMoves.js");
  const w = { label: (k) => k, hint: () => "", natTitle: "" }, ids = (s) => taskMoves(s, {}, w).map((v) => v.id);
  assert.ok(!ids({ own: true }).includes("watch"));
  assert.ok(ids({ own: false }).includes("watch"));
  assert.ok(ids({ own: true, watching: true }).includes("watch"));
});

// WALK 25 (2026-11-26): a calendar invite's task said "Accept, decline or propose a new time" and lit Mark done, Close with a note, Remind me,
// Not for me, Watch it - Accept and Decline sat inside More ▾ at 1280 px, on all three roads. The owner: "for calendar invites it should just
// show accept/decline button". They are the row's first moves, lit, and no fold takes them
test("a calendar invite: Accept and Decline stand first on the row, lit, and never fold; Mark done is not the lit one", async () => {
  const { calMoves, taskMoves } = await import("../src/taskMoves.js"), { rowOf, splitRow } = await import("../src/actionRow.js");
  const w = { label: (k) => k, hint: () => "", doneHint: "", natTitle: "", repo: "", repoHint: "" }, run = new Proxy({}, { get: () => () => {} });
  const verbs = [...calMoves({ invite: true }, run, w), ...taskMoves({ invite: true, repo: {} }, run, w)];
  const row = taskButtons(splitRow(rowOf({ list: verbs, ref: "" }), { open: "from" }).by);
  assert.deepEqual(row.slice(0, 2).map((x) => [x.v.id, x.v.tone, x.grp]), [["accept_invite", "p", "finish"], ["decline_invite", "p", "finish"]]);
  const folded = foldRow(row, 99).shown.map((x) => x.v?.id);
  assert.ok(folded.includes("accept_invite") && folded.includes("decline_invite"), "never folded into More");
  assert.notEqual(row.find((x) => x.v?.id === "done").v.tone, "p", "Mark done is not what the invite asks");
  // ...while an agent works the task they stand greyed with why, and a thread asking for a time lights nothing
  assert.ok(calMoves({ invite: true }, run, w, { disabled: true, why: "an agent is working on it" }).every((v) => v.disabled && v.why));
  assert.deepEqual(calMoves({ invite: false, meet: true }, run, w).map((v) => [v.id, v.tone]), [["find_time", "s"]]);
  assert.deepEqual(calMoves(null, run, w), []);
});
