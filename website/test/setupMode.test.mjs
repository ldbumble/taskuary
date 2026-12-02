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
  assert.equal(at(READY), "finish");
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

test("Finish is open once AI, email and About your work are done - the rest is optional - and says so until then", async () => {
  const { stepsOf, navMoves } = await import("../src/setupSteps.js");
  // on Setup complete the rail points at its Go to my day
  assert.equal(stepsOf(READY, "finish").find((r) => r.key === "finish").sub, "ready - Go to my day");
  assert.equal(navMoves(READY, "other").find((m) => m.id === "finish").disabled, false);
  assert.equal(navMoves(READING, "other").find((m) => m.id === "finish").disabled, true);
});

test("every step has Back and Next; Back greys on the first; Next waits for the step to be done; the last step is All ready", async () => {
  const { navMoves, frontierOf, nextOf, prevOf } = await import("../src/setupSteps.js");
  const ids = (st, v, r) => navMoves(st, v, r).map((m) => m.id + (m.disabled ? "-" : ""));
  assert.deepEqual(ids(AI, "ai"), ["back-", "next-"]);
  assert.equal(navMoves(AI, "ai")[1].why, "ai first", "Next says what it waits for, in the server's words");
  assert.deepEqual(ids(EMAIL, "ai"), ["back-", "next"]);
  assert.deepEqual(ids(EMAIL, "mail"), ["back", "next-"]);
  assert.deepEqual(ids(READING, "mail"), ["back", "next"]);
  assert.deepEqual(ids(READING, "about"), ["back", "next-"]);
  // no Walk me through my tasks in setup: it is the day's move once setup is finished (the owner, 2026-10-15)
  assert.deepEqual(ids(READY, "other"), ["back", "finish"]);
  assert.deepEqual(ids(READING, "other"), ["back", "finish-"]);
  // ...and reopened, no "Back to my day" on every step: Back, Next, and All ready on the last (the owner, 2026-11-03)
  assert.deepEqual(ids(FINISHED, "mail", true), ["back", "next"]);
  assert.deepEqual(ids(FINISHED, "other", true), ["back", "finish"]);
  // ...but a setup put away before its main source is in is not ready because it was put away (the design walk, 2026-11-20): All ready
  // greys and says what is left in the server's words, the ones the top bar says
  const AWAY = { ...READING, dismissed: true, todo: "connect your main source" };
  assert.deepEqual(ids(AWAY, "other", true), ["back", "finish-"]);
  assert.equal(navMoves(AWAY, "other", true)[1].why, "Still to do: connect your main source");
  assert.equal(frontierOf(EMAIL), "mail"); assert.equal(frontierOf(READING), "about"); assert.equal(frontierOf(null), "ai");
  assert.equal(nextOf("mail"), "about"); assert.equal(prevOf("about"), "mail"); assert.equal(prevOf("ai"), "ai");
});

