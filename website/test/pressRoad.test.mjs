// A press answered "working" settles with what the push brings (src/pressRoad.js; server pressroad.py) - or, where the push was missed, with
// what GET /api/presses/<id> holds. Never twice, never left waiting.
import test, { mock } from "node:test";
import assert from "node:assert/strict";
import { __testFanout, __testReset as resetLive, holdLive, liveUp } from "../src/live.js";
import { due, hear, isPress, pressed, working, __testReset } from "../src/pressRoad.js";

const fresh = (answers = {}) => {
  __testReset();
  const asked = [];
  hear((id) => { asked.push(id); return Promise.resolve(answers[id] || { status: 202, data: { working: true, press: id } }); });
  return asked;
};

test("only a write's 202 with a press id is a press still working", () => {
  const data = { working: true, press: "p1" };
  assert.equal(working({ status: 202, data, config: { method: "post" } }), true);
  assert.equal(working({ status: 202, data, config: { method: "get" } }), false, "the read of a press is never one itself");
  assert.equal(working({ status: 202, data: { queued: true }, config: { method: "post" } }), false, "a start that waits is its own answer");
  assert.equal(working({ status: 200, data, config: { method: "post" } }), false);
  assert.equal(isPress({ method: "post", responseType: "blob" }), false, "a file is read by its request");
});

test("the push settles the press with its status and answer, once", async () => {
  const asked = fresh();
  const p = pressed("p1");
  __testFanout({ type: "press", id: "other", status: 200, body: { ok: false } });
  __testFanout({ type: "press", id: "p1", status: 422, body: { detail: "The card changed after it was shown." } });
  __testFanout({ type: "press", id: "p1", status: 200, body: { ok: true } });
  assert.deepEqual(await p, { status: 422, data: { detail: "The card changed after it was shown." } });
  assert.deepEqual(asked, []);
});

test("a result that beat its own 202 to the page is not lost", async () => {
  fresh();
  __testFanout({ type: "press", id: "p2", status: 200, body: { ok: true } });
  assert.deepEqual(await pressed("p2"), { status: 200, data: { ok: true } });
});

test("an answer too big to ride the push, and a push the page missed, are read", async () => {
  const asked = fresh({ p3: { status: 200, data: { rows: 9000 } }, p4: { status: 410, data: { code: "lost" } } });
  const big = pressed("p3"), missed = pressed("p4"), running = pressed("p5");
  __testFanout({ type: "press", id: "p3", status: 200 });
  assert.deepEqual(await big, { status: 200, data: { rows: 9000 } });
  __testFanout({ type: "hello" });
  assert.deepEqual(await missed, { status: 410, data: { code: "lost" } });
  assert.ok(asked.includes("p5"), "one still running is asked, and waits on");
  __testFanout({ type: "press", id: "p5", status: 200, body: { ok: true } });
  assert.deepEqual(await running, { status: 200, data: { ok: true } });
  __testReset(); resetLive();
});

// a real walk, 2026-12-10: a walk move was answered 202, its push never reached the page, the socket stood up the whole time - so nothing read
// the press, its move never ended, and every rail click behind it was lost for 17 minutes
test("a push lost while the socket is up is read all the same: no press waits on its push alone", async () => {
  assert.equal(due(false, 1), true, "the socket down: read at every tick");
  assert.equal(due(true, 1), false, "the socket up: the push is the fast road");
  assert.equal(due(true, 5), true, "...and a press still waiting after ten seconds is read");
  mock.timers.enable({ apis: ["setInterval"] });
  const asked = fresh({ p9: { status: 200, data: { ok: true } } });
  const real = globalThis.WebSocket;
  globalThis.WebSocket = class { constructor() { this.readyState = 1; } close() {} };
  try {
    holdLive();
    assert.equal(liveUp(), true);
    const p = pressed("p9");
    mock.timers.tick(8000); assert.deepEqual(asked, [], "not before its time");
    mock.timers.tick(2000);
    assert.deepEqual(await p, { status: 200, data: { ok: true } });
  } finally { mock.timers.reset(); globalThis.WebSocket = real; __testReset(); resetLive(); }
});
