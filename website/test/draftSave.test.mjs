import test from "node:test";
import assert from "node:assert/strict";
import { flushEdit, heldEdit, holdEdit, keepEdits, onHeld, onSaveChange, savedEdit, saveFailed, unsaved } from "../src/heldEdits.js";
import { press } from "../src/press.js";
import { savedBatch, MOVED_ERROR } from "../src/heldEdits.js";

test("bulk approval rechecks a saved row after the last row finishes saving", async (t) => {
  const fast = 8105, slow = 8106, sent = [];
  let release, stored;
  const blocked = new Promise((resolve) => { release = resolve; });
  t.after(() => keepEdits(null));
  keepEdits(async (id, edit) => {
    if (id === slow) await blocked;
    else stored = edit.text;
  });
  const approve = async () => { await savedBatch([fast, slow]); sent.push(stored); };
  holdEdit(fast, { text: "A" });
  await flushEdit(fast);
  holdEdit(slow, { text: "Other" });
  const first = approve();
  holdEdit(fast, { text: "B" });
  await flushEdit(fast);
  release();
  await assert.rejects(first, { message: MOVED_ERROR });
  assert.deepEqual(sent, []);
  await approve();
  assert.deepEqual(sent, ["B"]);
});

test("typing updates copies of this review without notifying the rest of a long thread", (t) => {
  const seen = [];
  for (let i = 1; i <= 100; i++) t.after(onHeld(() => seen.push(i), i));
  t.after(onHeld(() => seen.push("copy"), 8));
  holdEdit(8, { text: "A" });
  assert.deepEqual(seen, [8, "copy"]);
});

test("a failed post save keeps the title and body, blocks approval and can be retried", async (t) => {
  const id = 8101, draft = { fields: { title: "My title", flair: "Demo" }, text: "My text" };
  const changes = [], off = onSaveChange(() => changes.push(saveFailed(id)));
  t.after(() => { off(); keepEdits(null); });
  keepEdits(async () => { throw new Error("offline"); });
  holdEdit(id, draft);
  assert.equal(await flushEdit(id), false);
  assert.ok(unsaved(id) && saveFailed(id));
  assert.deepEqual(heldEdit(id), draft);
  const calls = [], api = { post: async (url) => { calls.push(url); return { data: { ok: true } }; } };
  keepEdits(async () => ({ data: { ok: false } }));
  const refused = await press(api, id, { verb: "approve" });
  assert.equal(refused.kind, "error");
  assert.match(refused.why, /not saved/);
  assert.deepEqual(calls, []);
  const writes = [];
  keepEdits(async (_, edit) => { writes.push(edit); return { data: { ok: true } }; });
  holdEdit(id, { text: "Corrected again" });
  await savedEdit(id);
  assert.deepEqual(writes, [{ ...draft, text: "Corrected again" }]);
  assert.equal(unsaved(id), false);
  assert.equal(changes.at(-1), false);
  assert.equal(calls.length, 0, "saving never posts");
});

test("an approval waits for the newest edit, even during an earlier in-flight save", async (t) => {
  const id = 8102, writes = [];
  let release;
  const blocked = new Promise((resolve) => { release = resolve; });
  t.after(() => keepEdits(null));
  keepEdits(async (_, edit) => { writes.push(edit.text); if (writes.length === 1) await blocked; });
  holdEdit(id, { text: "First" });
  const first = flushEdit(id);
  await Promise.resolve();
  assert.ok(unsaved(id));
  holdEdit(id, { text: "Final" });
  const approve = press({ post: async () => { writes.push("approved"); return { data: { ok: true } }; } }, id, { verb: "approve" });
  await Promise.resolve();
  assert.deepEqual(writes, ["First"]);
  release();
  await Promise.all([first, approve]);
  assert.deepEqual(writes, ["First", "Final", "approved"]);
  assert.equal(unsaved(id), false);
});

test("an edit landing while an approval waits on the save sends nothing until he presses again, then exactly the new words", async (t) => {
  const id = 8103, sent = [];
  let release;
  const blocked = new Promise((resolve) => { release = resolve; });
  t.after(() => keepEdits(null));
  keepEdits(async () => { await blocked; return { data: { ok: true } }; });
  const api = { post: async (url, body) => { sent.push(body.final_text); return { data: { ok: true } }; } };
  holdEdit(id, { text: "A" });
  const approve = press(api, id, { verb: "approve", final_text: "A" });
  await Promise.resolve();
  holdEdit(id, { text: "B" });       // a second copy of the card, edited while the press waits
  release();
  const o = await approve;
  assert.equal(o.kind, "error");
  assert.match(o.why, /changed while it was saving/);
  assert.deepEqual(sent, []);
  assert.equal((await press(api, id, { verb: "approve", final_text: heldEdit(id).text })).kind !== "error", true);
  assert.deepEqual(sent, ["B"]);
});

test("an action approval without explicit text needs a fresh press if a field changes during save", async (t) => {
  const id = 8104, sent = [];
  let release, stored;
  const blocked = new Promise((resolve) => { release = resolve; });
  t.after(() => keepEdits(null));
  keepEdits(async (_, edit) => { await blocked; stored = edit; });
  const api = { post: async () => { sent.push(stored.fields.title); return { data: { ok: true } }; } };
  const approve = () => press(api, id, { verb: "approve", final_text: null });
  holdEdit(id, { text: "Body", fields: { title: "A" } });
  const first = approve();
  await Promise.resolve();
  holdEdit(id, { fields: { title: "B" } });
  release();
  const result = await first;
  assert.deepEqual(sent, []);
  assert.match(result.why, /changed while it was saving/);
  assert.equal(stored.fields.title, "B");
  assert.equal((await approve()).kind, "ok");
  assert.deepEqual(sent, ["B"]);
});
