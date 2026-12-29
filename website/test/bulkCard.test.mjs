import test from "node:test";
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import { aboutOf, bulkBar, countOf, drawnRow, firstOfAct, newest, pressOf, progress, rowOf, rowOpens, rowState, running, sharedWhy, tabsOf, unsure } from "../src/bulkCard.js";
import { proposalPresentation } from "../src/reviewProposal.js";

// ONE CARD FOR A BULK JOB (taskuary/bulkcard.py; the owner, 2026-11-16). Invented people and a stand-in repository.
const mail = (id, to, extra = {}) => ({ ReviewId: id, Kind: "slot", Status: "pending", Batch: "b1", DraftText: "Hello - about Market St.",
  Deliver: JSON.stringify({ to: [to], subject: `Interest in ${id} Market St`, ...extra }) });
const close = (id) => ({ ReviewId: id, Kind: "action", Status: "pending", Batch: "b2", Reason: "the agent proposes to close it",
  DraftText: JSON.stringify({ action: "run_tool", type: "github_close", repo: "northwind/ledger", number: id, comment: "Stale - closing." }) });

test("a row says whom or what it goes to, its one line, and what to check", () => {
  assert.deepEqual(rowOf(mail(1, "owner1@cedar.example")), { id: 1, target: "owner1@cedar.example", line: "Interest in 1 Market St", flags: [] });
  assert.deepEqual(rowOf(mail(2, "owner2@cedar.example", { guessed: ["owner2@cedar.example"] })).flags, ["address guessed"]);
  assert.deepEqual(rowOf(close(7)), { id: 7, target: "northwind/ledger#7", line: "Stale - closing.", flags: [] });
});

test("the one press carries each row as the card drew it, as one card's press carries its own", () => {
  // red team round 7: a row rewritten after it was drawn went at his press (taskuary/bulkcard.unlike_drawn)
  const m = drawnRow(mail(1, "owner1@cedar.example"));
  assert.deepEqual(m, { card: { to: ["owner1@cedar.example"], cc: null, bcc: null, subject: "Interest in 1 Market St", mailbox: null, attachments: [] }, text: "Hello - about Market St." });
  assert.deepEqual(drawnRow(close(7)), { card: JSON.parse(close(7).DraftText) });
});

test("the press says what it does, by the act's own words", () => {
  assert.equal(pressOf([mail(1, "a@cedar.example")], 24), "Send 24 emails");
  assert.equal(pressOf([close(1)], 37), "Close 37 issues");
  // ...a batch's reviewed pull requests merge from one card (taskuary/batch.py merging)
  const pull = (id) => ({ ReviewId: id, Kind: "action", Status: "pending", Batch: "b4", DraftText: JSON.stringify({ action: "merge_pr", repo: "northwind/portal", number: id, title: `#${id} Faster rail`, why: "Right and tested." }) });
  assert.equal(pressOf([pull(1), pull(2)], 2), "Merge all 2"); assert.equal(countOf([pull(1), pull(2)]), "2 pull requests");
  assert.equal(proposalPresentation(pull(1)).why, "Right and tested.");      // ...never "the task closes when it merges": the batch goes on
  assert.deepEqual(rowOf(pull(1)), { id: 1, target: "northwind/portal#1", line: "#1 Faster rail", flags: [] });
  assert.equal(countOf([close(1), close(2)]), "2 issues"); assert.equal(countOf([mail(1, "a@cedar.example")]), "1 email");
  // ...and posts are posts to their network, by its name (the card gallery, 2026-11-25: six LinkedIn posts read "6 steps", each row "linkedin_post")
  const post = (id) => ({ ReviewId: id, Kind: "action", Status: "pending", Batch: "b3", Reason: "the post", DraftText: JSON.stringify({ action: "run_tool", type: "linkedin_post", text: `Tip ${id}: invoices in one place.` }) });
  assert.equal(countOf([post(1), post(2)]), "2 posts"); assert.equal(pressOf([post(1), post(2)], 2), "Post to LinkedIn - all 2");
  assert.deepEqual(rowOf(post(3)), { id: 3, target: "LinkedIn", line: "Tip 3: invoices in one place.", flags: [] });
});

test("each row stands where its run left it, and the bar counts what is over", () => {
  // ...what the run did with a row is on the row itself (`Went`, taskuary/bulkcard.run), where it stands on its card's row
  const run = { state: "running", total: 4, done: 1, failed: 1, left: 0 }, went = { 1: "ok", 2: "issue was deleted" };
  assert.deepEqual([1, 2, 3].map((id) => rowState({ ...close(id), Went: went[id] }, run)), [{ done: true }, { failed: "issue was deleted" }, { waiting: true }]);
  assert.equal(progress(run), 50); assert.ok(running(run)); assert.ok(!running({ state: "finished" }));
  assert.deepEqual(rowState({ ...close(4), Status: "superseded", DecideNote: "set aside when you moved on" }, null), { aside: true });
});

// A SEND THAT DID NOT GO STILL WAITS ON THE CARD (taskuary/bulkcard.summary): its row was drawn failed, with no tick box, and with every other
// row done the press was gone - the card stood in front of the line with nothing to press, the card behind it held for good.
test("a row whose send did not go still waits for the press, its error said beside it", () => {
  const run = { state: "finished", total: 3, done: 2, failed: 1, left: 0 };
  const rows = [{ ...mail(1, "a@cedar.example"), Status: "approved", Went: "ok" }, { ...mail(2, "b@cedar.example"), Status: "approved", Went: "ok" },
    { ...mail(3, "c@cedar.example"), Went: "mailbox refused: over quota" }];
  assert.deepEqual(rows.map((r) => rowState(r, run)), [{ done: true }, { done: true }, { waiting: true, failed: "mailbox refused: over quota" }]);
  assert.deepEqual(rowState({ ...close(4), Status: "superseded", ActError: "issue was deleted", Went: "issue was deleted" }, {}), { failed: "issue was deleted" },
    "an act that failed is off the card");
});

// THE BAR IS PUSHED, NEVER POLLED (design-gaps 6: the card read its run every second and had the page read the whole task again each tick).
// How far the run is rides each item's wake-up (taskuary/bulkcard._push) and the card draws from it; what its card's row serves is where it
// starts. Rendered here with a stand-in React (hooks with their deps, no DOM) and a stand-in socket.
const R = (() => {
  let slots = [], at = 0, props = null, Comp = null, effects = [], tree = null;
  const same = (a, b) => !!a && !!b && a.length === b.length && a.every((x, i) => Object.is(x, b[i]));
  const slot = (make) => { const i = at++; if (!(i in slots)) slots[i] = make(); return slots[i]; };
  const draw = () => {
    at = 0; effects = []; tree = Comp(props);
    for (const e of effects) { e.s.undo?.(); e.s.undo = e.f(); }
  };
  const el = (type, p) => ({ type, props: p || {} });
  return {
    useState: (init) => { const s = slot(() => ({ v: typeof init === "function" ? init() : init }));
      return [s.v, (v) => { s.v = typeof v === "function" ? v(s.v) : v; queueMicrotask(draw); }]; },
    useRef: (v) => slot(() => ({ current: v })),
    useCallback: (f, deps) => { const s = slot(() => ({})); if (!same(s.deps, deps)) Object.assign(s, { f, deps }); return s.f; },
    useMemo: (f, deps) => { const s = slot(() => ({})); if (!same(s.deps, deps)) Object.assign(s, { v: f(), deps }); return s.v; },
    useEffect: (f, deps) => { const s = slot(() => ({})); if (!deps || !same(s.deps, deps)) { s.deps = deps; effects.push({ s, f }); } },
    jsx: el, jsxs: el, Fragment: "Fragment",
    render: (C, p) => { Comp = C; props = p; draw(); },
    root: () => tree,
    reset: () => { slots = []; },          // ...a test of its own: no hook state left by the one before
    // ...the one card's own words are its props (Artifact ReviewCard): its label, what stands over its rows, its press and what is beside it
    text: () => { const out = []; const walk = (n) => { if (n == null || typeof n === "boolean") return; if (Array.isArray(n)) return n.forEach(walk);
      if (typeof n !== "object") return void out.push(String(n));
      if (n.type === "ReviewCard") [n.props.label, n.props.before, (n.props.press || []).map((v) => v.label), n.props.tail].forEach(walk);
      walk(n.props.children); }; walk(tree); return out.join(" "); },
  };
})();

const build = async () => {
  const { build: esb } = await import("esbuild");
  const stub = { "react": "export const { useState, useRef, useCallback, useMemo, useEffect } = globalThis.__R; export default globalThis.__R;",
    "react/jsx-runtime": "export const { jsx, jsxs, Fragment } = globalThis.__R;",
    "@mui/material": "const C = (n) => n; export const Button = C('Button'), Box = C('Box'), LinearProgress = C('LinearProgress'), Typography = C('Typography');",
    "./api": "export default { post: (...args) => globalThis.__api.post(...args), get: (...args) => globalThis.__api.get(...args) };", "./live.js": "export const onLive = (k, fn) => { globalThis.__live = fn; return () => {}; };", "./theme.jsx": "export const DIM = '', FAINT = '';",
    "./ReviewDecision.jsx": "export default 'ReviewDecision'; export const ActReview = 'ActReview'; export const useNewestViews = () => 0;", "./Artifact.jsx": "export const ReviewCard = 'ReviewCard', CardLine = 'CardLine', CardWhy = 'CardWhy', InBulk = { Provider: 'InBulk' }, workWord = () => 'Sending…';",
    "./CopyCorner.jsx": "export const CopyBlock = 'CopyBlock', CopyCorner = 'CopyCorner'; export default 'CopyCorner';",
    "./PassedCard.jsx": "export const MovedPast = ({ children }) => children;" };
  const out = await esb({ entryPoints: [fileURLToPath(new URL("../src/BulkCard.jsx", import.meta.url))], bundle: true, write: false, format: "esm",
    jsx: "automatic", logLevel: "silent", plugins: [{ name: "stubs", setup(b) {
      b.onResolve({ filter: /.*/ }, (a) => (a.path in stub ? { path: a.path, namespace: "stub" } : undefined));
      b.onLoad({ filter: /.*/, namespace: "stub" }, (a) => ({ contents: stub[a.path], loader: "js" })); } }] });
  return (await import(`data:text/javascript;base64,${Buffer.from(out.outputFiles[0].text).toString("base64")}`)).default;
};

for (const action of ["run", "reject"]) for (const reconnect of [false, true]) test(
  `a delayed ${action} reply keeps Stop on the live retry${reconnect ? " after reconnect" : ""}`, async () => {
  globalThis.__R = R; R.reset();
  const rows = [mail(1, "a@example.org"), mail(2, "b@example.org")];
  const start = { key: "b1", id: "A", state: "running", total: 2, done: 0 };
  const retry = { ...start, id: "B", done: 1 };
  const calls = [];
  globalThis.__api = { post: async url => {
    calls.push(url);
    if (calls.length === 1) {
      globalThis.__live({ batch: { ...start, state: "finished", done: 1, failed: 1 } });
      globalThis.__live({ batch: retry });
      if (reconnect) globalThis.__live({ type: "hello" });
      return { data: start };
    }
    return { data: { ...retry, state: "cancelling" } };
  } };
  const BulkCard = await build();
  R.render(BulkCard, { rows, run: null, tid: 7 });
  const press = id => R.root().props.children.props.press.find(p => p.id === id).run();
  await press(action);
  assert.match(calls[0], action === "run" ? /\/run$/ : /\/dismiss$/);
  R.render(BulkCard, { rows, run: retry, tid: 7 });
  await press("stop");
  assert.match(calls[1], /run_id=B$/);
});

test("a settled row no longer counts as a pending exclusion after refresh", async () => {
  globalThis.__R = R; R.reset();
  const BulkCard = await build(), rows = [close(1), close(2), close(3)];
  const card = () => R.root().props.children.props;
  R.render(BulkCard, { rows });
  card().items[0].onCheck();
  card().items[1].onCheck();
  await Promise.resolve();
  assert.match(R.text().replace(/\s+/g, " "), /2 left out/);
  const updated = [{ ...rows[0], Status: "approved", Went: "ok" }, ...rows.slice(1)];
  R.render(BulkCard, { rows: updated });
  assert.equal(card().items[0].struck, false);
  assert.match(R.text().replace(/\s+/g, " "), /1 left out/);
  let body;
  globalThis.__api = { post: async (_, data) => { body = data; return { data: {} }; } };
  await card().press.find(p => p.id === "run").run();
  assert.deepEqual(body.skip, [2]);
  assert.deepEqual(Object.keys(body.shown), ["2", "3"]);
  R.reset();
  R.render(BulkCard, { rows: [updated[0], { ...rows[1], Status: "rejected", Went: "left" }, rows[2]] });
  assert.deepEqual(card().items.map(item => item.struck), [false, true, false]);
  assert.doesNotMatch(R.text(), /left out/);
});

test("a delayed start response cannot put a finished batch back to work", async () => {
  globalThis.__R = R; R.reset();
  const rows = [mail(1, "a@example.org"), mail(2, "b@example.org")];
  const start = { key: "b1", id: "A", state: "running", total: 2, done: 0 };
  globalThis.__api = { post: async () => {
    globalThis.__live({ batch: { ...start, state: "finished", done: 1, failed: 1 } });
    return { data: start };
  } };
  R.render(await build(), { rows, run: null, tid: 7 });
  const card = () => R.root().props.children.props;
  await card().press.find(p => p.id === "run").run();
  assert.match(R.text(), /2 of 2.*finished/);
  assert.ok(!card().press.some(p => p.id === "stop"));
});

for (const reverse of [false, true]) test(reverse ? "a late Stop cannot erase the retry's confirmed Stop" : "a late Stop response cannot disable Stop on the retry", async () => {
  globalThis.__R = R; R.reset();
  const run = { key: "b1", id: "A", state: "running", total: 2 }, calls = [];
  let reply;
  globalThis.__api = { post: url => {
    calls.push(url);
    return new Promise(resolve => { reply = id => resolve({ data: { ...run, id, state: "cancelling" } }); });
  } };
  const BulkCard = await build(), rows = [mail(1, "a@example.org"), mail(2, "b@example.org")];
  const page = run => R.render(BulkCard, { rows, run, tid: 7 });
  const stop = () => R.root().props.children.props.press.find(p => p.id === "stop");
  page(run);
  const first = stop().run();
  const replyA = reply;
  globalThis.__live({ batch: { ...run, state: "stopped" } });
  const retry = { ...run, id: "B" };
  globalThis.__live({ batch: retry });
  page(retry);
  if (!reverse) { replyA("A"); await first; page(retry); }
  assert.equal(stop().disabled, false);
  const second = stop().run();
  reply("B"); await second; page(retry);
  assert.match(calls[1], /run_id=B$/);
  assert.equal(stop().disabled, true);
  if (reverse) {
    replyA("A"); await first; page(retry);
    assert.equal(stop().disabled, true);
  }
  R.reset();
});

for (const state of ["cancelling", "stopped"]) test(`a late Stop push preserves progress while ${state} before the page refreshes`, async () => {
  globalThis.__R = R; R.reset();
  const rows = [mail(1, "a@example.org"), mail(2, "b@example.org")];
  const run = { key: "b1", id: "A", state: "running", total: 2, done: 0 };
  const BulkCard = await build();
  const page = () => R.render(BulkCard, { rows, run, tid: 7 });
  page();
  globalThis.__live({ batch: { ...run, state, done: 1 } });
  globalThis.__live({ batch: { ...run, state: "cancelling" } });
  page();
  assert.match(R.text(), state === "stopped" ? /1 of 2 · 1 done · stopped/ : /1 of 2 · 1 done · stopping after this one/);
  globalThis.__live({ batch: { ...run, id: "B", done: 1 } });
  page();
  assert.match(R.text(), /Stop the rest/);
  R.reset();
});

test("the row in flight can finish while Stop stays confirmed", () => {
  const retry = { id: "A", state: "cancelling", total: 2, failed: 2 };
  assert.equal(newest(retry, { ...retry, failed: 1 }, { bothPushed: true }).failed, 1);
  const stop = { id: "A", state: "cancelling", total: 2, done: 0, failed: 0 };
  const landed = { ...stop, state: "running", done: 1 };
  for (const run of [newest(stop, landed), newest(landed, stop)]) {
    assert.equal(run.state, "cancelling");
    assert.equal(bulkBar(run).value, 50);
  }
});

test("a retry clearing a prior failure cannot re-enable a confirmed Stop", async () => {
  globalThis.__R = R; R.reset();
  const run = { key: "b1", id: "B", state: "running", total: 2, failed: 2 };
  const stopping = { ...run, state: "cancelling", failed: 1 };
  globalThis.__api = { post: async () => ({ data: stopping }) };
  const BulkCard = await build(), rows = [mail(1, "a@example.org"), mail(2, "b@example.org")];
  const page = () => R.render(BulkCard, { rows, run, tid: 7 });
  const stop = () => R.root().props.children.props.press.find(p => p.id === "stop");
  page();
  await stop().run();
  page();
  assert.equal(stop().disabled, true);
  globalThis.__live({ batch: { ...stopping, state: "stopped", done: 1 } });
  page();
  assert.equal(stop(), undefined);
  R.reset();
});

test("a pending Stop takes one press and unlocks on failure", async () => {
  globalThis.__R = R; R.reset();
  const run = { key: "b1", id: "A", state: "running", total: 2 };
  let fail, calls = 0;
  globalThis.__api = { post: () => { calls++; return new Promise((_, reject) => { fail = reject; }); } };
  const BulkCard = await build(), rows = [mail(1, "a@example.org"), mail(2, "b@example.org")];
  const page = () => R.render(BulkCard, { rows, run, tid: 7 });
  const stop = () => R.root().props.children.props.press.find(p => p.id === "stop");
  page();
  const first = stop().run();
  page();
  if (!stop().disabled) stop().run();
  assert.equal(calls, 1);
  fail(Error("offline")); await first; page();
  assert.equal(stop().disabled, false);
  assert.match(R.text(), /Stop was not confirmed/);
  R.reset();
});

test("a failed launch belongs to the stopped press, even when its reply arrives late", async () => {
  globalThis.__R = R; R.reset();
  const rows = [mail(1, "a@example.org")], run = { key: "b1", state: "stopped", total: 1 };
  let fail;
  globalThis.__api = { post: () => new Promise((_, reject) => {
    fail = id => reject({ response: { status: 409, data: { detail: "It did not start - try again", run_id: id } } });
  }) };
  const BulkCard = await build();
  const page = run => R.render(BulkCard, { rows, run, tid: 7 });
  page(null);
  for (const id of ["A", "B", "C"]) {
    const pending = R.root().props.children.props.press.find(p => p.id === "run").run();
    await new Promise(resolve => setImmediate(resolve));
    globalThis.__live({ batch: { ...run, id } });
    const current = id === "C" ? { ...run, id: "D", state: "running" } : { ...run, id };
    if (id === "C") globalThis.__live({ batch: current });
    fail(id); await pending;
    page(current);
    assert.equal(R.text().includes("It did not start"), id !== "C");
  }
  assert.match(R.text(), /Stop the rest/);
  R.reset();
});

test("a lost approval reply never asks for another send once the run is known", async () => {
  globalThis.__R = R; R.reset();
  const rows = [mail(1, "a@example.org")], run = { key: "b1", id: "A", state: "running", total: 1 };
  let changed = 0;
  globalThis.__api = { post: async () => { throw Error("offline"); } };
  const BulkCard = await build();
  const page = run => R.render(BulkCard, { rows, run, tid: 7, onChanged: () => changed++ });
  page(null);
  await R.root().props.children.props.press.find(p => p.id === "run").run();
  page(null);
  assert.equal(changed, 1);
  assert.doesNotMatch(R.text(), /did not start/);
  page({ key: "b1", id: null, state: "idle", total: 1 });
  assert.match(R.text(), /Start was not confirmed/);
  page(run);
  assert.match(R.text(), /Stop the rest/);
  assert.doesNotMatch(R.text(), /Start was not confirmed|try again/);
  page({ ...run, state: "finished", done: 1 });
  assert.doesNotMatch(R.text(), /Start was not confirmed|try again/);
  R.reset();
});

test("an unconfirmed Stop warns only on that run and allows a retry", async () => {
  globalThis.__R = R; R.reset();
  const run = { key: "b1", id: "A", state: "running", total: 2 }, calls = [];
  let changed = 0;
  globalThis.__api = { post: async url => {
    calls.push(url);
    if (calls.length === 1) throw Error("offline");
    return { data: { ...run, state: "cancelling" } };
  } };
  const BulkCard = await build(), rows = [mail(1, "a@example.org"), mail(2, "b@example.org")];
  const page = id => R.render(BulkCard, { rows, run: { ...run, id }, tid: 7, onChanged: () => changed++ });
  const stop = () => R.root().props.children.props.press.find(p => p.id === "stop");
  page("A"); await stop().run(); page("A");
  assert.match(R.text(), /Stop was not confirmed/);
  assert.equal(changed, 1);
  page("B"); assert.doesNotMatch(R.text(), /Stop was not confirmed/);
  page("A"); await stop().run(); page("A");
  assert.deepEqual(calls, Array(2).fill("/api/reviews/batch/b1/cancel?run_id=A"));
  assert.doesNotMatch(R.text(), /Stop was not confirmed/);
  assert.equal(stop().disabled, true);
  R.reset();
});

test("the bar follows each pushed count with no read of its own and no timer, while the page redraws around it", async (t) => {
  try { t.mock.timers.enable({ apis: ["setInterval", "setTimeout"] }); } catch { t.mock.timers.enable(["setInterval", "setTimeout"]); }
  const flush = async () => { for (let i = 0; i < 5; i++) await new Promise((r) => setImmediate(r)); };
  const rows = Array.from({ length: 25 }, (_, i) => mail(i + 1, `owner${i + 1}@cedar.example`));
  let reads = 0, changed = 0;
  const run = { key: "b1", state: "running", total: 25, done: 0, failed: 0, left: 0 };
  globalThis.__R = R;
  globalThis.__api = { get: async () => { reads += 1; return { data: run }; }, post: async () => ({ data: run }) };
  const BulkCard = await build();
  const page = () => R.render(BulkCard, { rows, run, tid: 7, onChanged: () => { changed += 1; } });     // the task page: a new arrow on every render
  page(); await flush();
  assert.match(R.text(), /0 of 25/, "drawn from what its card's row serves");
  for (let done = 3; done <= 9; done += 3) { globalThis.__live({ type: "task-changed", task_id: 7, batch: { ...run, done } }); await flush(); t.mock.timers.tick(1000); page(); await flush(); }
  assert.match(R.text(), /9 of 25 · 9 done/, "the bar is where the last push put it");
  globalThis.__live({ type: "task-changed", task_id: 7, batch: { ...run, key: "another", done: 20 } }); await flush();
  assert.match(R.text(), /9 of 25/, "another card's run is not this one's");
  assert.deepEqual([reads, changed], [0, 0], "no read of the run and no re-read of the task: 3 s, three pushes, three redraws");
});

test("what is served wins once it has gone further than the last push, and a push is never set back by an older read", () => {
  const at = (done, state = "running") => ({ key: "b1", state, total: 5, done, failed: 0, left: 0 });
  assert.equal(newest(at(2), null).done, 2);
  assert.equal(newest(at(2), at(4)).done, 4, "a read that began before the push never draws the bar back");
  assert.equal(newest(at(5, "finished"), at(4)).state, "finished");
  assert.equal(newest(at(2, "stopped"), at(2)).state, "running", "his second press: the run it started is newer than the read that says stopped");
});

test("old retry failures cannot hide a newly completed or skipped row", () => {
  const old = { key: "b1", id: "B", state: "running", total: 3, done: 0, left: 0, failed: 3 };
  for (const field of ["done", "left"]) {
    const advanced = { ...old, failed: 0, [field]: 1 };
    assert.equal(newest(old, advanced), advanced);
    assert.equal(newest(advanced, old), advanced);
  }
});

test("a refresh advances the same run even when no more rows landed", () => {
  const active = { key: "b1", id: "run1", state: "running", total: 2, done: 0 };
  const stopping = { ...active, state: "cancelling" }, stopped = { ...active, state: "stopped" };
  const last = { ...active, done: 2 }, finished = { ...last, state: "finished" };
  for (const [before, after] of [[active, stopping], [active, stopped], [stopping, stopped], [last, finished]]) {
    assert.equal(newest(after, before), after);
    assert.equal(newest(before, after), after);
  }
  assert.equal(running(newest(stopped, active)), false);
});

test("a retry's run at work is never drawn over by the read of the run before it, which had counted further", () => {
  const was = { key: "b1", id: "run1", state: "finished", total: 5, done: 3, failed: 2, left: 0 }, now = { ...was, id: "run2", state: "running", failed: 0 };
  assert.equal(bulkBar(newest(was, now), { total: 5 }).said, "3 of 5 · 3 done", "his second press tries the two that failed: at work, not finished");
  assert.equal(newest({ ...now, done: 4 }, now).done, 4, "the same run served further on still wins");
});

// A STOPPED RUN HE THEN WROTE PAST: the rest was set aside, greyed, and the bar still said "stopped - the rest still waits"
test("a stopped run whose rest the chat moved past never says the rest still waits", async () => {
  const flush = async () => { for (let i = 0; i < 5; i++) await new Promise((r) => setImmediate(r)); };
  const aside = { Status: "superseded", DecideNote: "set aside when you moved on" };
  const rows = [1, 2, 3, 4].map((i) => ({ ...mail(i, `owner${i}@cedar.example`), ...(i <= 2 ? { Status: "approved", Went: "ok" } : aside) }));
  const run = { key: "b1", state: "stopped", total: 4, done: 2, failed: 0, left: 0 };
  globalThis.__R = R; R.reset();
  Object.assign(globalThis.__api ||= {}, { get: async () => ({ data: run }), post: async () => ({ data: run }) });
  const BulkCard = await build();
  R.render(BulkCard, { rows, run, tid: 7, onChanged: () => {} }); await flush();
  assert.match(R.text(), /2 of 4 · 2 done/);
  assert.doesNotMatch(R.text(), /the rest still waits/);
});

// A BULK CARD THE CHAT MOVED PAST IS THE SAME CARD, ITS BUTTONS GREYED (the owner, 2026-11-18: "don't need reason. just keep it with buttons but
// the buttons grayed out once you moved on"): its rows with their tick boxes, its one press - all under MovedPast - and no line saying why
test("a bulk card the chat moved past is the same card with its press, greyed, and no reason line", async () => {
  const flush = async () => { for (let i = 0; i < 5; i++) await new Promise((r) => setImmediate(r)); };
  const aside = { Status: "superseded", DecideNote: "set aside when you moved on" };
  const rows = [1, 2].map((i) => ({ ...mail(i, `owner${i}@cedar.example`), ...aside }));
  globalThis.__R = R; R.reset();
  Object.assign(globalThis.__api ||= {}, { get: async () => ({ data: {} }), post: async () => ({ data: {} }) });
  const BulkCard = await build();
  R.render(BulkCard, { rows, tid: 7, onChanged: () => {} }); await flush();
  assert.deepEqual([R.root().type.name, R.root().props.on], ["MovedPast", true]);
  assert.match(R.text(), /Send 2 emails/); assert.doesNotMatch(R.text(), /Not done|moved on/);
  // ...and greyed from the frame his line is drawn, before the server sets it aside: the chat hands it `past`
  R.reset(); R.render(BulkCard, { rows: rows.map((r) => ({ ...r, Status: "pending", DecideNote: null })), tid: 7, onChanged: () => {}, past: true }); await flush();
  assert.deepEqual([R.root().type.name, R.root().props.on], ["MovedPast", true]);
  R.reset(); R.render(BulkCard, { rows: rows.map((r) => ({ ...r, Status: "pending", DecideNote: null })), tid: 7, onChanged: () => {} }); await flush();
  assert.equal(R.root().props.on, false);
});

// The owner, 2026-11-26: the same post for three networks is ONE card with a tab each; one act to many is the list card, never tabs - which
// it is, the server says (each row's `Tab`, taskuary/cardqueue.py sets), never a count
test("a tab whose press failed reads failed: settled, with its own mark", () => {
  const row = (id, Tab, extra = {}) => ({ ReviewId: id, Kind: "action", Status: "pending", Batch: "k1", Tab, DraftText: "{}", ...extra });
  const tabs = tabsOf([row(1, "LinkedIn", { Status: "superseded", ActError: "LinkedIn answered 500" }), row(2, "X"), row(3, "Reddit")], null);
  assert.deepEqual(tabs.map((t) => [t.name, t.done, !!t.failed, t.front]), [["LinkedIn", true, true, false], ["X", false, false, true], ["Reddit", false, false, false]]);
  // ...and one handed to its agent for the site is not done until it went up: the card stays on it, as the server's sets reads it
  const via = (done) => row(2, "X", { Status: "approved", FinalText: JSON.stringify({ text: "x", result: done ? { done: "posted" } : {} }), Post: done ? "posted" : "handing" });
  assert.deepEqual(tabsOf([row(1, "LinkedIn"), via(false)], null).map((t) => t.done), [false, false]);
  assert.deepEqual(tabsOf([row(1, "LinkedIn"), via(true)], null).map((t) => t.done), [false, true]);
});

// Round-3 walk, F4 (rule 10): a settled four-tab card showed X - the tab settled last - and after a reload Reddit, the last in the row. A card
// that is over is drawn as it settled: in front, the tab its last press settled, read off what each row kept (its DecidedAt)
test("a set that is over shows the tab settled last, after a reload as before it", () => {
  const row = (id, Tab, Status, DecidedAt) => ({ ReviewId: id, Kind: "action", Status, Batch: "k1", Tab, DraftText: "{}", DecidedAt });
  const tabs = tabsOf([row(1, "X", "approved", "2026-12-03 00:33:40"), row(2, "Bluesky", "rejected", "2026-12-03 00:31:02"),
    row(3, "LinkedIn", "rejected", "2026-12-03 00:31:20"), row(4, "Reddit", "rejected", "2026-12-03 00:32:05")], null);
  assert.deepEqual(tabs.map((t) => [t.name, t.front]), [["X", true], ["Bluesky", false], ["LinkedIn", false], ["Reddit", false]]);
  // ...pressed first and handed for the site, it settled when it went up - after the others were dismissed
  const went = row(1, "X", "approved", "2026-12-03 00:30:00");
  went.FinalText = JSON.stringify({ result: { done: "posted", at: "2026-12-03 00:33:40" } }); went.Post = "posted";
  assert.equal(tabsOf([went, row(2, "Reddit", "rejected", "2026-12-03 00:32:05")], null).find((t) => t.front).name, "X");
});

test("a set under tabs is read off its rows' own tab names; a list card has none", () => {
  const row = (id, Tab, Status = "pending") => ({ ReviewId: id, Kind: "action", Status, Batch: "k1", ...(Tab ? { Tab } : {}), DraftText: "{}" });
  assert.equal(tabsOf([row(1), row(2), row(3)], null), null, "one act to many: the list");
  assert.deepEqual(tabsOf([row(1, "LinkedIn", "approved"), row(2, "X", "rejected"), row(3, "Bluesky")], null),
    [{ key: "1", name: "LinkedIn", done: true, front: false }, { key: "2", name: "X", done: true, front: false, no: true }, { key: "3", name: "Bluesky", done: false, front: true }]);
  assert.equal(tabsOf([row(1, "LinkedIn"), row(2, "X")], null)[0].front, true, "the first that waits is in front");
  // ...walk 25, 2026-11-26: a sign-in handed over on the X tab he had pressed was drawn nowhere - the tab its step is on waits again, in front
  assert.deepEqual(tabsOf([row(1, "X", "approved"), row(2, "LinkedIn", "approved")], null, { review: 9, card: 1 }).map((t) => [t.name, t.done, t.front]),
    [["X", false, true], ["LinkedIn", true, false]]);
});

// A REPLAY: ten emails as one bulk card drew 'Send 10 emails' and no Dismiss - he could not say no, and the call waited at the card for good
test("a bulk card waiting draws Dismiss beside its press, and its run at work reads Sending… with Stop beside it", async () => {
  const flush = async () => { for (let i = 0; i < 5; i++) await new Promise((r) => setImmediate(r)); };
  const rows = [1, 2, 3].map((i) => mail(i, `owner${i}@cedar.example`)), posted = [];
  globalThis.__R = R; R.reset();
  Object.assign(globalThis.__api ||= {}, { get: async () => ({ data: {} }), post: async (u) => { posted.push(u); return { data: { key: "b1", state: "idle" } }; } });
  const BulkCard = await build(), card = () => { const f = (n) => (n?.type === "ReviewCard" ? n : f(n?.props?.children)); return f(R.root()); };
  R.render(BulkCard, { rows, tid: 7, onChanged: () => {} }); await flush();
  const no = card().props.press.find((v) => v.id === "reject");
  assert.deepEqual([no.label, no.tone, no.title, no.attrs["data-tq-press"], !!no.disabled], ["Dismiss", "q", "Dismisses it - nothing runs and nothing is sent", "reject", false]);
  await no.run(); await flush();
  assert.deepEqual(posted, ["/api/reviews/batch/b1/dismiss"], "his no is the one dismiss route, nothing run");
  R.reset(); R.render(BulkCard, { rows, run: { key: "b1", state: "running", total: 3, done: 1, failed: 0, left: 0 }, tid: 7, onChanged: () => {} }); await flush();
  assert.deepEqual(card().props.press.map((v) => v.label), ["Sending…", "Stop the rest"], "while it runs: its press reads what it does, Stop where Dismiss stood");
});

test("the bulk warning follows exact guessed recipients across To, Cc and Bcc", () => {
  const guessed = ["copy@cedar.example"];
  for (const field of ["cc", "bcc"]) {
    const row = mail(3, "owner@cedar.example", { [field]: guessed, guessed });
    assert.deepEqual(rowOf(row).flags, ["address guessed"], field);
    assert.deepEqual(drawnRow(row).card[field], guessed);
  }
  assert.deepEqual(rowOf(mail(3, "othercopy@cedar.example", { guessed })).flags, []);
});

test("a blind copy appears in the list and the approval snapshot", () => {
  const r = mail(1, "owner1@cedar.example");
  r.Deliver = JSON.stringify({ ...JSON.parse(r.Deliver), bcc: ["copy@cedar.example"] });
  assert.equal(rowOf(r).target, "owner1@cedar.example · Bcc copy@cedar.example");
  const both = mail(2, "to@example.test", { cc: ["cc@example.test"], bcc: ["blind@example.test"] });
  assert.equal(rowOf(both).target, "to@example.test · Cc cc@example.test · Bcc blind@example.test");
  assert.deepEqual(drawnRow(r).card.bcc, ["copy@cedar.example"]);
});

test("a card of different acts says each, and each row what he decides it by", () => {
  // the owner, 2026-12-26: three reviewed, two rows on the card, and nothing on either saying what the change was for
  const act = (id, p, found = "", said = []) => ({ ReviewId: id, Kind: "action", Status: "pending", Batch: "b5", About: { found, said },
    DraftText: JSON.stringify({ repo: "northwind/portal", number: id, why: "Both were read whole.", ...p }) });
  const rows = [act(1, { action: "merge_pr" }, "Counts match the view now."), act(2, { action: "merge_pr" }), act(3, { action: "comment_issue", body: "10% of tenants?" }, "One line is unclear.", [{ who: "review-bot", text: "P1" }])];
  assert.equal(countOf(rows), "2 to merge, 1 to comment on");
  assert.equal(pressOf(rows, 3), "Merge 2, comment on 1");
  assert.equal(pressOf(rows, 2, rows.slice(0, 2)), "Merge all 2", "only what is ticked");
  assert.deepEqual(rows.map((_, i) => firstOfAct(rows, i)), [true, false, true], "the comment to post stands open, wherever it is in the list");
  const shared = "Both were read whole.";
  assert.deepEqual(aboutOf(rows[0], shared), { found: "Counts match the view now.", note: "", said: [], link: "" });
  assert.match(aboutOf(rows[1], shared).found, /no explanation/, "never the shared words as its own, and never blank");
  assert.deepEqual(aboutOf(rows[2], shared).said, [{ who: "review-bot", text: "P1" }]);
  // ...and what its agent wrote for one on the card is that row's, over its note on the item - alone on its card too, where it was dropped
  const own = act(4, { action: "merge_pr", why: "Safe: it only changes the count. Merge it." }, "Counts match the view now.");
  assert.equal(sharedWhy([...rows, own]), shared, "said by several: the card's, though one row has its own");
  assert.equal(aboutOf(own, shared).found, "Safe: it only changes the count. Merge it.");
  assert.equal(aboutOf(own).found, "Safe: it only changes the count. Merge it.");
  // ...a pull request that is a task of its own says it over its card
  const lone = { ReviewId: 9, Kind: "action", Status: "pending", DraftText: JSON.stringify({ action: "merge_pr", repo: "northwind/ledger", number: 31, closeout: true, why: "Keeps cents. Tests pass." }) };
  assert.equal(proposalPresentation(lone).why, "Keeps cents. Tests pass.");
  assert.equal(proposalPresentation({ ...lone, About: { found: "", said: [] } }).why, "", "an item's card says it once, in its own place");
  // ...any kind of item: an email or a close whose own note differs says it on its row
  assert.equal(aboutOf({ ...mail(4, "owner4@cedar.example"), DraftWhy: "Asked twice; the lease ends Friday." }, "").note, "Asked twice; the lease ends Friday.");
});

test("an email nobody can say went offers to look again, never to send as if it were new", () => {
  const r = { ...mail(1, "a@cedar.example"), DeliveryState: "unknown" }, fresh = mail(2, "b@cedar.example");
  assert.equal(pressOf([r, fresh], 1, [r]), "Check delivery"); assert.ok(unsure([r]));
  assert.equal(pressOf([r, fresh], 2, [r, fresh]), "Send 2 emails"); assert.ok(!unsure([r, fresh]) && !unsure([]));
});
