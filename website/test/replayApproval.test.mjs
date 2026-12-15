import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mismatch } from "../browser/replay-approval.mjs";

test("history only replays the exact decision, reply target, recipients and edit", () => {
  const hash = x => createHash("sha256").update(x).digest("hex");
  const row = { Kind: "draft_reply", DraftText: "first", Deliver: JSON.stringify({ to: ["erin@northwind.example"] }), Status: "pending", MessageId: 42 };
  const msg = { ExternalId: "replay:origin:100-1:mail-2" };
  const m = { act: "approve", kind: row.Kind, edit: "second", expected: { kind: row.Kind, draft: hash("first"), final: hash("second"), delivery: hash(row.Deliver), message: hash("mail-2") } };
  assert.equal(mismatch(m, row, msg), "");
  for (const change of [{ Kind: "action" }, { Deliver: "{}" }, { DraftText: "other" }, { Batch: "group" }, { Stale: true }])
    assert.ok(mismatch(m, { ...row, ...change }, msg));
  assert.ok(mismatch(m, row, { ExternalId: "mail-3" }));
  assert.ok(mismatch({ ...m, edit: "third" }, row, msg));
  assert.ok(mismatch({ ...m, expected: null }, row, msg));
});

test("a replay cannot change the draft while declining, or approve a changed action", () => {
  const hash = x => createHash("sha256").update(x).digest("hex");
  const row = {Kind: "action", DraftText: '{"action":"open_pr","revision":"a"}', Status: "pending"};
  const m = {act: "approve", kind: "action", expected: {kind: "action", delivery: hash(""), message: null, draft: hash(row.DraftText), final: hash(row.DraftText)}};
  assert.equal(mismatch(m, row), "");
  assert.ok(mismatch(m, {...row, DraftText: row.DraftText.replace('"a"', '"b"')}));
  assert.ok(mismatch({...m, act: "reject", edit: "other"}, row));
});
