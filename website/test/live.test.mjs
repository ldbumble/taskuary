import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { onLive, holdLive, connect, liveUp, taskIdsOf, touches, __testFanout, __testReset } from "../src/live.js";

function FakeWS(url) {
  this.url = url;
  this.readyState = FakeWS.OPEN;
  this.onopen = null; this.onmessage = null; this.onclose = null; this.onerror = null;
  FakeWS.instances.push(this);
}
FakeWS.CONNECTING = 0; FakeWS.OPEN = 1; FakeWS.CLOSING = 2; FakeWS.CLOSED = 3;
FakeWS.instances = [];
FakeWS.prototype.close = function () {
  this.readyState = FakeWS.CLOSED;
  if (this.onclose) this.onclose();
};

async function withSocket(fn) {
  const prev = globalThis.WebSocket;
  FakeWS.instances = [];
  globalThis.WebSocket = FakeWS;
  try { return await fn(); }
  finally {
    __testReset();
    globalThis.WebSocket = prev;
    delete globalThis.localStorage;
    delete globalThis.location;
    delete globalThis.document;
  }
}

function withoutSocket(fn) {
  const prev = globalThis.WebSocket;
  globalThis.WebSocket = undefined;
  try { fn(); }
  finally {
    __testReset();
    globalThis.WebSocket = prev;
    delete globalThis.document;
  }
}

test("a hidden tab defers the event and plays it when shown", () => {
  withoutSocket(() => {
    const listeners = {};
    globalThis.document = {
      visibilityState: "hidden",
      addEventListener: (e, fn) => { listeners[e] = fn; },
      removeEventListener: (e) => { delete listeners[e]; },
    };
    const seen = [];
    const stop = onLive("feed-changed", (ev) => seen.push(ev.type));
    __testFanout({ type: "feed-changed" });
    assert.deepEqual(seen, [], "must not refetch while hidden");
    document.visibilityState = "visible";
    listeners.visibilitychange();
    assert.deepEqual(seen, ["hello"], "showing the tab plays the deferred refresh");
    stop();
    assert.equal(listeners.visibilitychange, undefined);
  });
});

test("a visible tab applies the event immediately", () => {
  withoutSocket(() => {
    const listeners = {};
    globalThis.document = {
      visibilityState: "visible",
      addEventListener: (e, fn) => { listeners[e] = fn; },
      removeEventListener: (e) => { delete listeners[e]; },
    };
    const seen = [];
    const stop = onLive("feed-changed", (ev) => seen.push(ev.type));
    __testFanout({ type: "feed-changed" });
    assert.deepEqual(seen, ["feed-changed"]);
    __testFanout({ type: "run-tail" });
    assert.deepEqual(seen, ["feed-changed"], "other kinds do not wake this subscriber");
    stop();
  });
});

test("hello wakes every subscriber so a reconnect refetches", () => {
  withoutSocket(() => {
    const listeners = {};
    globalThis.document = {
      visibilityState: "visible",
      addEventListener: (e, fn) => { listeners[e] = fn; },
      removeEventListener: (e) => { delete listeners[e]; },
    };
    const seen = [];
    const a = onLive("feed-changed", (ev) => seen.push("a:" + ev.type));
    const b = onLive("task-changed", (ev) => seen.push("b:" + ev.type));
    __testFanout({ type: "hello" });
    assert.deepEqual(seen, ["a:hello", "b:hello"]);
    a(); b();
  });
});

test("a subscriber can listen for more than one kind", () => {
  withoutSocket(() => {
    globalThis.document = {
      visibilityState: "visible",
      addEventListener: () => {},
      removeEventListener: () => {},
    };
    const seen = [];
    const stop = onLive(["feed-changed", "task-changed"], (ev) => seen.push(ev.type));
    __testFanout({ type: "feed-changed" });
    __testFanout({ type: "task-changed" });
    __testFanout({ type: "run-tail" });
    assert.deepEqual(seen, ["feed-changed", "task-changed"]);
    stop();
  });
});

test("the socket carries the page token on the query string", async () => {
  await withSocket(() => {
    globalThis.localStorage = { getItem: () => "s3cret" };
    globalThis.location = { protocol: "https:", host: "desk.example" };
    connect();
    assert.equal(FakeWS.instances.length, 1);
    assert.equal(FakeWS.instances[0].url, "wss://desk.example/api/events/ws?token=s3cret");
  });
});

test("an already-open socket is not replaced", async () => {
  await withSocket(() => {
    globalThis.location = { protocol: "http:", host: "127.0.0.1" };
    connect();
    const first = FakeWS.instances[0];
    connect();
    holdLive();
    assert.equal(FakeWS.instances.length, 1);
    assert.equal(FakeWS.instances[0], first);
  });
});

test("a dropped socket reconnects", async () => {
  await withSocket(async () => {
    globalThis.location = { protocol: "http:", host: "127.0.0.1" };
    const orig = globalThis.setTimeout;
    globalThis.setTimeout = (fn, ms) => orig(fn, Math.min(ms || 0, 5));
    try {
      connect();
      FakeWS.instances[0].close();
      await new Promise((r) => orig(r, 40));
      assert.equal(FakeWS.instances.length, 2, "close must open a second socket");
    } finally {
      globalThis.setTimeout = orig;
    }
  });
});

test("a non-JSON frame is not one of ours", async () => {
  await withSocket(() => {
    globalThis.document = {
      visibilityState: "visible",
      addEventListener: () => {},
      removeEventListener: () => {},
    };
    const seen = [];
    const stop = onLive("feed-changed", (ev) => seen.push(ev.type));
    FakeWS.instances[0].onmessage({ data: "not-json" });
    FakeWS.instances[0].onmessage({ data: '{"type":"feed-changed"}' });
    assert.deepEqual(seen, ["feed-changed"]);
    stop();
  });
});

// A sync lands rows several times a second. Every listener that refetches per row does the same
// expensive read dozens of times - and a plain trailing debounce is starved outright while the rows
// keep coming, which is how a chatty agent left the pile on its 30-second poll (2026-09-10 audit).
test("a burst is one refresh, and a burst that never stops still gets one", async () => {
  await withSocket(async () => {
    globalThis.document = { visibilityState: "visible", addEventListener: () => {}, removeEventListener: () => {} };
    let calls = 0;
    const stop = onLive("feed-changed", () => { calls += 1; }, { wait: 50, max: 200 });
    for (let i = 0; i < 5; i += 1) __testFanout({ type: "feed-changed" });
    assert.equal(calls, 0, "five rows in one tick are not five reads");
    await new Promise((r) => setTimeout(r, 150));
    assert.equal(calls, 1, "the burst settles into exactly one read");

    // ...and now a stream that never lets the timer expire: the ceiling lets one through anyway
    const started = Date.now();
    while (Date.now() - started < 400) { __testFanout({ type: "feed-changed" }); }
    assert.ok(calls >= 2, `the ceiling has to fire during an unbroken stream (calls=${calls})`);
    stop();
  });
});

test("without a wait, onLive still calls straight through", async () => {
  await withSocket(() => {
    globalThis.document = { visibilityState: "visible", addEventListener: () => {}, removeEventListener: () => {} };
    let calls = 0;
    const stop = onLive("feed-changed", () => { calls += 1; });
    __testFanout({ type: "feed-changed" }); __testFanout({ type: "feed-changed" });
    assert.equal(calls, 2);
    stop();
  });
});

// The listener that refetches on a burst is told when the burst happened, so it can decline a
// refetch that a forced load which began after the newest event has already made redundant.
test("a coalesced callback is told when its burst began and when its newest event arrived", async () => {
  await withSocket(async () => {
    globalThis.document = { visibilityState: "visible", addEventListener: () => {}, removeEventListener: () => {} };
    const seen = [];
    const t0 = Date.now();
    const stop = onLive("feed-changed", (ev, meta) => { seen.push(meta); }, { wait: 20, max: 200 });
    __testFanout({ type: "feed-changed" });
    await new Promise((r) => setTimeout(r, 8));
    __testFanout({ type: "feed-changed" });
    await new Promise((r) => setTimeout(r, 40));
    assert.equal(seen.length, 1);
    const meta = seen[0];
    assert.ok(meta.firstAt >= t0 && meta.lastAt >= meta.firstAt && meta.lastAt <= Date.now(), JSON.stringify(meta));
    stop();
  });
});

test("without a wait the callback still gets a meta, and hello gets none", async () => {
  await withSocket(async () => {
    globalThis.document = { visibilityState: "visible", addEventListener: () => {}, removeEventListener: () => {} };
    const metas = [];
    const stop = onLive("feed-changed", (ev, meta) => { metas.push(meta); });
    __testFanout({ type: "feed-changed" });
    assert.equal(metas.length, 1);
    assert.ok(metas[0].lastAt > 0 && metas[0].firstAt === metas[0].lastAt);
    stop();
  });
});

// The Assistant's 30 s pile poll runs only while this is false: an open socket already pushes every write.
test("liveUp is true only while the socket is open", () => withSocket(() => {
  assert.equal(liveUp(), false);
  connect();
  assert.equal(liveUp(), true);
  FakeWS.instances[0].close();
  assert.equal(liveUp(), false);
}));

test("an event names every task its window touched, or none - and then it is about all of them (the intake walk, 2026-10-26)", () => {
  assert.deepEqual(taskIdsOf({ type: "task-changed", task_id: 42 }), [42]);
  assert.deepEqual(taskIdsOf({ type: "task-changed", task_id: 42, task_ids: [32, 42] }), [32, 42]);
  assert.equal(taskIdsOf({ type: "task-changed" }), null);
  assert.equal(touches({ task_id: 42 }, 32), false, "mail on other work does not re-read the open task");
  assert.equal(touches({ task_id: 42, task_ids: [32, 42] }, 32), true);
  assert.equal(touches({ type: "hello" }, 32), true, "an event that names no task is about every one");
  assert.equal(touches({ task_id: "32" }, 32), true);
});

// A SERVER BACK FROM A RESTART IS HEARD WITHIN A SECOND (locked rule 7; both engines' eval round: his press after a restart reached its card 18 s
// late - the retry had doubled out to 15 s while the server was down)
test("a dropped socket is tried again at least every second, however long the server was down", async () => {
  const { reconnectIn, RECONNECT_MAX } = await import("../src/live.js");
  assert.ok(RECONNECT_MAX <= 1000);
  const waits = Array.from({ length: 12 }, (_, n) => reconnectIn(n));
  assert.ok(waits.every((ms) => ms > 0 && ms <= 1000), `every retry within a second: ${waits}`);
  assert.ok(waits[0] < 500, "the first at once");
});

// A PRESS IS READ ONCE (the owner, 2026-12-09: "accept invite on calendar invites is broken ... whole thing flickers"): his Accept's writes - the
// card decided, the calendar told, the turn it woke - came as ten task-changed pokes in five seconds, and the chat read /conversation (twice, by
// two listeners) and /assistant at each one. The live shape, timing included: one read after the burst; another task's pokes never read it;
// another tab's write is read at once
test("a burst of this tab's own writes on a task is one read of it, after the burst; anyone else's is read at once", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout", "Date"] });
  const { onTask, OWN_BURST_MS } = await import("../src/live.js"), { TAB } = await import("../src/liveSeq.js");
  withoutSocket(() => {
    let reads = 0;
    const stop = onTask(7, ["task-changed", "run-tail"], () => { reads += 1; });
    for (let i = 0; i < 10; i += 1) {
      __testFanout({ type: "task-changed", task_ids: [7], by: TAB, seq: 100 + i });
      __testFanout({ type: "task-changed", task_ids: [9], seq: 200 + i });          // mail landing on other work
      t.mock.timers.tick(450);
    }
    assert.equal(reads, 0, "nothing read while his press's writes still land");
    t.mock.timers.tick(OWN_BURST_MS);
    assert.equal(reads, 1, "one read of the stored result once they stop");
    __testFanout({ type: "task-changed", task_ids: [7], by: "another-tab", seq: 300 });
    assert.equal(reads, 2, "a write that is not his press is read at once");
    stop();
  });
});

test("the chat reads its task by the one task road, never a listener of its own per poke", async () => {
  const src = (await import("node:fs")).readFileSync(new URL("../src/GeneralWorkspace.jsx", import.meta.url), "utf8");
  assert.doesNotMatch(src, /onLive\(\s*\[?[^)]*"task-changed"/, "every task-changed read of the chat goes through onTask");
  assert.equal((src.match(/onTask\([^)]*"task-changed"/g) || []).length, 1, "one listener wakes its one list - the agent's state rides in it (server _chat_read)");
});

// THE LOAD WALK (2026-12-10): a page just loaded heard the socket's hello as "everything moved" and asked every read of its start again
test("a page's first hello wakes nobody where every read began under the socket; an older read, an unstamped hello or a socket back does", async () => {
  const { __testOldest } = await import("../src/liveSeq.js");
  const { asked, answered } = await import("../src/wrote.js");
  const src = readFileSync(new URL("../src/main.jsx", import.meta.url), "utf8");
  assert.ok(src.indexOf("holdLive();") > 0 && src.indexOf("holdLive();") < src.indexOf("root.render("), "the socket is held before anything draws or reads");
  assert.ok(!/holdLive/.test(readFileSync(new URL("../src/TaskHubPage.jsx", import.meta.url), "utf8")), "...in one place");
  const run = (oldest, hellos, w = {}) => withSocket(() => {
    Object.assign(globalThis, w); __testOldest(oldest);
    const seen = [];
    onLive(["feed-changed"], (ev) => seen.push(ev.type));
    for (const h of hellos) FakeWS.instances[0].onmessage({ data: JSON.stringify(h) });
    delete globalThis.__tqSeq;
    return seen;
  });
  assert.deepEqual(await run(44, [{ type: "hello", seq: 41 }]), [], "every read began after the socket came up: nothing is read again");
  assert.deepEqual(await run(41, [{ type: "hello", seq: 41 }]), [], "...or with nothing written between");
  assert.deepEqual(await run(40, [{ type: "hello", seq: 41 }]), ["hello"], "a read older than a write the socket never told of");
  assert.deepEqual(await run(44, [{ type: "hello", seq: 41 }], { __tqSeq: 40 }), ["hello"], "...the rail's, asked before the bundle ran");
  assert.deepEqual(await run(44, [{ type: "hello", seq: 41 }], { __tqSeq: null }), ["hello"], "...or not back yet: where it began is not known");
  assert.deepEqual(await run(44, [{ type: "hello", seq: 41 }], { __tqSeq: 41 }), []);
  assert.deepEqual(await run(44, [{ type: "hello" }]), ["hello"], "an unstamped hello is never covered");
  assert.deepEqual(await run(44, [{ type: "hello", seq: 41 }, { type: "hello", seq: 41 }]), ["hello"], "a socket that came back is news: what it missed carries no stamp");
  // ...and it is judged once the reads on their way are back - one of them may be the older one
  await withSocket(() => {
    __testOldest(44);
    const seen = [];
    onLive(["feed-changed"], (ev) => seen.push(ev.type));
    asked();
    FakeWS.instances[0].onmessage({ data: JSON.stringify({ type: "hello", seq: 41 }) });
    assert.deepEqual(seen, []);
    __testOldest(40); answered();
    assert.deepEqual(seen, ["hello"], "the read that was out began before the socket");
  });
  __testOldest(Infinity);
});
