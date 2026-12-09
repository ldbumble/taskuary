// ONE READ OF A TASK'S CONVERSATION AT A TIME (the owner's live app, 2026-11-16: six identical GETs of one task's list in the same second, every few
// seconds): every view and listener reads through one shared read per task
import assert from "node:assert/strict";

import test from "node:test";
import { latest, shared } from "../src/singleFlight.js";

// THE REAL-DATA WALK (2026-12-08): the turn read ended, its held step's card was put a beat after the read its review's poke began, and the card's
// own poke joined that read - the open page drew no card until a fresh read. A read asked while one is on its way is the read after it
test("a read asked while one is on its way reads what was written since, once for every ask meanwhile", async () => {
  const inflight = new Map(), log = { cards: [] }, ends = [];
  let calls = 0;
  const start = () => { calls += 1; const seen = [...log.cards]; return new Promise((r) => { ends.push(() => r(seen)); }); };
  const first = latest(inflight, 7, start);                    // ...the poke of the card's review: the log holds no card yet
  await Promise.resolve();
  log.cards.push("r:1");                                        // ...the worker puts the card's row
  const late = [latest(inflight, 7, start), latest(inflight, 7, start)];      // ...its poke, and another, while the first read is on its way
  ends.shift()();
  assert.deepEqual(await first, []);
  await new Promise((r) => setTimeout(r, 0));
  assert.equal(calls, 2, "one read after the first, for both asks");
  ends.shift()();
  const got = await Promise.all(late);
  assert.ok(got.every((g) => g.includes("r:1")), "the card is in the read the late asks get");
});

test("reads asked while one is on its way join it; the next after it lands is its own", async () => {
  const inflight = new Map(); let calls = 0, done;
  const start = () => { calls += 1; return new Promise((r) => { done = r; }); };
  const six = Array.from({ length: 6 }, () => shared(inflight, 7, start));
  await Promise.resolve();
  assert.equal(calls, 1);
  done({ data: { rev: "a" } });
  const got = await Promise.all(six);
  assert.ok(got.every((g) => g === got[0]));
  shared(inflight, 7, start); await Promise.resolve(); assert.equal(calls, 2, "a read after the first landed is a new one");
  shared(inflight, 8, start); await Promise.resolve(); assert.equal(calls, 3, "another task's read is its own");
});
