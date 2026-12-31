// "it should be a distinct setup mode vs regular operations mode" (the owner, 2026-10-15): while setting up, the rail is the steps,
// the canvas is setup alone, the chat box and the Advisor line are off, and Finish is the owner's press in the row.
import test from "node:test";
import assert from "node:assert/strict";

// SERVER-SHAPED STATES: which rows are done and open is the server's (firstrun.rail - tests/test_setup_state.py pins it); this file
// tests the page's part - the row on the canvas, Back/Next/Finish, where setup opens
const row = (key, done, open = true) => ({ key, done, open, optional: key === "other", need: `${key} first`, sub: "" });
const rail = (done, open, extra = {}) => ({ rail: ["ai", "mail", "about", "other", "finish"].map((k) => row(k, done.includes(k), open.includes(k))), ...extra });
const AI = rail([], ["ai", "other"], { frontier: "ai" });
const EMAIL = rail(["ai"], ["ai", "mail", "other"], { frontier: "mail" });
const READING = rail(["ai", "mail"], ["ai", "mail", "about", "other"], { frontier: "about" });
const READY = rail(["ai", "mail", "about"], ["ai", "mail", "about", "other", "finish"], { frontier: "other", ready: true });
const FINISHED = rail(["ai", "mail", "about", "finish"], ["ai", "mail", "about", "other", "finish"], { frontier: "other", ready: true, dismissed: true });

test("the steps say what is done and what is next", async () => {
  const { stepsOf } = await import("../src/setupSteps.js");
  const at = (st) => stepsOf(st).find((r) => r.current)?.key;
  assert.equal(at(AI), "ai");
  assert.equal(at(EMAIL), "mail");
  assert.equal(at(READING), "about");
  assert.equal(at(READY), undefined, "all done: nothing left to point at");
  assert.deepEqual(stepsOf({ step: "ai" }), [], "no rail from the server, no rows made up here");
});

// "i went back to change the ai but could not go forward again to my email without clicking the sidebar ... while it's loading the
// email it shows it's up to survey step on left sidebar ... when does it allow you to turn off setup mode? it should be after
// email/ai/survey rest is optional" (the owner, 2026-10-15)
test("the rail marks the step on the canvas, not the first one unfinished", async () => {
  const { stepsOf } = await import("../src/setupSteps.js");
  assert.equal(stepsOf(READING, "mail").find((r) => r.current).key, "mail");
  assert.equal(stepsOf(READING).find((r) => r.current).key, "about");
});

// THE THREE-STEP START (the owner, 2026-12-24): eight rows read as eight things to do, when five of them were optional
test("the strip is three steps, and the agent sandbox only while it is still to set up", async () => {
  const { stepsOf, nextOf, landOn } = await import("../src/setupSteps.js");
  const wall = (up, about = true) => ({ ...READY, ready: up && about, frontier: up ? "other" : "wall", rail: [...READY.rail.filter((r) => r.key !== "about"), row("about", about), row("wall", up)] });
  assert.deepEqual(stepsOf(READY).map((r) => r.key), ["ai", "mail", "about"]);
  assert.deepEqual(stepsOf(wall(false)).map((r) => r.key).sort(), ["about", "ai", "mail", "wall"]); assert.equal(stepsOf(wall(false)).find((r) => r.current).key, "wall");
  assert.deepEqual(stepsOf(wall(true)).map((r) => r.key).sort(), ["about", "ai", "mail"]);
  assert.equal(nextOf("about", wall(false)), "wall"); assert.equal(nextOf("about", wall(true)), "done");
  // ...Setup complete only once it is
  assert.equal(landOn(READY, "done"), "done"); assert.equal(landOn(wall(false), "done"), "wall"); assert.equal(landOn(READING, "done"), "about");
});

test("a sandbox the installer set up is no step, one he set up stays ticked to the end, and it is called what it does", async () => {
  const { stepsOf, wallToDo } = await import("../src/setupSteps.js");
  const wall = (w) => ({ ...READY, wall: w, rail: [...READY.rail, { ...row("wall", w.walled), label: "Agent sandbox" }] }), keys = (...a) => stepsOf(...a).map((r) => r.key).sort();
  const todo = wall({ walled: false, press: "Set up" }), up = wall({ walled: true, press: "" }), looking = wall({ walled: false, press: "" });
  assert.ok(wallToDo(todo)); assert.equal(stepsOf(todo).find((r) => r.key === "wall").label, "Keep your passwords safe");
  assert.deepEqual(keys(up), ["about", "ai", "mail"]); assert.deepEqual(keys(looking), ["about", "ai", "mail"], "still being looked at: nothing to press, so nothing to do");
  for (const at of ["done", "dev"]) assert.deepEqual(keys(up, at, true), ["about", "ai", "mail", "wall"], `${at}: the strip does not lose a step as it is finished`);
});

test("every step has Back and Next; Back greys on the first; Next waits for the step to be done", async () => {
  const { navMoves, frontierOf, nextOf, openAt, prevOf } = await import("../src/setupSteps.js");
  const ids = (st, v) => navMoves(st, v).map((m) => m.id + (m.disabled ? "-" : ""));
  assert.deepEqual(ids(AI, "ai"), ["back-", "next-"]);
  assert.equal(navMoves(AI, "ai")[1].why, "ai first", "Next says what it waits for, in the server's words");
  assert.deepEqual(ids(EMAIL, "ai"), ["back-", "next"]);
  assert.deepEqual(ids(EMAIL, "mail"), ["back", "next-"]);
  assert.deepEqual(ids(READING, "mail"), ["back", "next"]);
  assert.deepEqual(ids(READING, "about"), ["back", "next-"]);
  // no Walk me through my tasks in setup: it is the day's move once setup is finished (the owner, 2026-10-15)
  // ...off Setup complete, where nothing has to be done, Next is there at once: Developer mode had Back alone, and no way to be done with it (2026-12-31)
  assert.deepEqual(ids(READY, "other"), ["back", "next"]); assert.deepEqual(ids(READY, "dev"), ["back", "next"]); assert.equal(nextOf("dev", READY), "done");
  assert.deepEqual(ids(READY, "done"), ["back"]); assert.equal(prevOf("done", READY), "about");
  // ...and reopened, no "Back to my day" on every step (the owner, 2026-11-03), and it opens where the AI or the mailbox is changed
  assert.deepEqual(ids(FINISHED, "mail"), ["back", "next"]);
  assert.equal(openAt(FINISHED, true), "ai"); assert.equal(openAt(READY), "done"); assert.equal(openAt(READING, true), "about");
  assert.equal(frontierOf(EMAIL), "mail"); assert.equal(frontierOf(READING), "about"); assert.equal(frontierOf(null), "ai");
  assert.equal(nextOf("mail"), "about"); assert.equal(prevOf("about"), "mail"); assert.equal(prevOf("ai"), "ai");
});


// SETUP ENDS ON REAL WORK (2026-12-25, firsttask.py): the last page names the first task an agent worked on - the server says where it stands, the page
// says it in words with one press, and with none to show it says what came in and never more than is true
test("setup's last page says where the first task stands, with one press each", async () => {
  const { saidOf, moving, worked } = await import("../src/firstTask.js");
  const ready = (card) => saidOf({ state: "ready", card });
  assert.equal(ready({ kind: "reply", to: "Erin Blake", text: "Hi" }).title, "Your reply to Erin Blake is already written");
  assert.match(ready({ kind: "reply", to: "Erin Blake", text: "Hi" }).line, /Nothing goes out until you send it/);
  assert.equal(ready({ kind: "email", to: "Erin Blake, Gail Moreno", text: "Hi" }).title, "Your email is already written", "a list of people is on the card, not in the title");
  assert.equal(ready({ kind: "act", what: "Close the ticket" }).press, "Take a look");
  const said = ["ready", "done", "asks", "working", "next", "held"].map((state) => saidOf({ state }));
  assert.equal(new Set(said.map((s) => s.title)).size, 6); assert.ok(said.every((s) => s.press && s.line));
  assert.deepEqual(["ready", "asks", "working", "next", "held"].map((state) => moving({ state })), [false, false, true, true, false]);
  assert.ok(moving({ state: "none", sorting: 2 }) && !moving({ state: "none" }) && !moving(null));
  assert.ok(worked({ state: "working" }) && !worked({ state: "held" }) && !worked({ state: "none" }), "only an agent's work stops him on his way into his day");
});

test("a failed read leaves the task shown, and one whose agent stopped gives way at the second read", async () => {
  const { moving, stillShown } = await import("../src/firstTask.js");
  const at = { state: "working", tid: 4 }, none = { state: "none", came: 2 };
  assert.equal(stillShown(at, null).tid, 4); assert.equal(stillShown(stillShown(at, null), none).tid, 4);
  assert.equal(stillShown(stillShown(at, none), none), none);
  assert.equal(stillShown(stillShown(at, none), { state: "ready", tid: 4 }).state, "ready");
  assert.equal(stillShown(undefined, at), at);
  const missed = stillShown(undefined, null);
  assert.ok(missed.state === "none" && moving(missed), "a first read that failed is tried again, never taken for an empty inbox");
  assert.ok(!moving(stillShown(missed, none)) && stillShown(missed, at) === at);
});

test("with no task to show it says what came in, and why no agent starts here", async () => {
  const { noneSaid } = await import("../src/firstTask.js");
  assert.equal(noneSaid({ came: 5, waiting: 0 }), "5 messages read and sorted. When one needs an agent, it starts by itself.");
  assert.equal(noneSaid({ came: 1, waiting: 1, why: "agents don't run on Linux yet" }), "1 message read and sorted, 1 waiting in your day. Agents don't run on Linux yet.");
  assert.match(noneSaid({ came: 0 }), /^Nothing new has come in yet/);
  assert.match(noneSaid({ came: 3, sorting: 4 }), /4 to go/);
  assert.match(noneSaid({ state: "none" }), /Your day fills in as it reads/, "a read that failed says nothing it does not know");
});

test("the agent's steps take three lines at most, in the words the task's chat says them in", async () => {
  const { stepsSaid } = await import("../src/firstTask.js");
  const read = (n, status = "completed") => ({ k: "tool", name: "Bash", args: { command: `run ${n}` }, id: `c${n}`, ...(status === "completed" ? { output: "ok", status } : {}) });
  const few = stepsSaid({ state: "done", steps: [read(1)] });
  assert.equal(few.before, 0); assert.ok(few.rows.length === 1 && few.rows[0].text);
  const said = (i) => ({ k: "said", text: `part ${i}`, id: `s${i}` });
  const many = stepsSaid({ state: "done", steps: [1, 2, 3, 4, 5].flatMap((i) => [read(i), said(i)]) });
  assert.ok(many.rows.length + (many.before ? 1 : 0) <= 3, JSON.stringify(many));
  assert.deepEqual(stepsSaid({ state: "next" }), { rows: [], before: 0 });
});
