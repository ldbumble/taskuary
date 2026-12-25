import test from "node:test";
import assert from "node:assert/strict";
import { actions, fixLine, progress, railShort, stateWord } from "../src/batchItems.js";

// A batch (batch.py): one repository's ranked arrivals as one task, worked top-down by a read-only agent.
const PR = "https://github.com/northwind/portal/pull/";
const items = [
  { Place: 1, State: "ended", EndedWhy: "You merged it on GitHub.", Link: PR + "1" },
  { Place: 2, State: "done", Link: PR + "2" },
  { Place: 3, State: "needs_you", Result: "Duplicate of 1.", Link: PR + "3", reviewed: true },
  { Place: 4, State: "waiting", Link: PR + "4" },
];

test("the progress line counts what the agent reviewed: all of it goes together on one card at the end", () => {
  assert.equal(progress(items), "3 of 4 reviewed");
  const all = (State) => [1, 2, 3].map((Place) => ({ Place, State, Result: "Right." }));
  assert.equal(progress(all("needs_you")), "All 3 reviewed · ready for your OK"); assert.equal(progress(all("done")), "All 3 done");
  assert.equal(progress([]), "");
});

test("the filled button is what the agent proposed; a duplicate it says to close never wears a filled Merge", () => {
  const filled = (i) => actions(i).filter((a) => a.primary).map((a) => a.action);
  assert.deepEqual(filled({ ...items[2], Propose: "close" }), ["close"]);
  assert.deepEqual(actions({ ...items[2], Propose: "close" }).map((a) => a.action), ["close", "merge", "settle"]);
  assert.deepEqual(filled({ ...items[2], Propose: "merge" }), ["merge"]);
  assert.deepEqual(filled({ ...items[2], Propose: "changes" }), ["fix"], "changes asked: Fix it, with Ask for changes beside it");
  assert.deepEqual(filled(items[2]), [], "no proposal, nothing filled");
});

test("merge is offered only on a reviewed pull request; a settled line can only be opened again", () => {
  assert.deepEqual(actions(items[2]).map((a) => a.action), ["merge", "close", "settle"]);
  assert.deepEqual(actions({ ...items[2], reviewed: false }).map((a) => a.action), ["close", "settle"]);
  assert.deepEqual(actions({ ...items[2], Link: "https://jira.example/browse/X-1" }).map((a) => a.action), ["settle"]);
  assert.deepEqual(actions(items[0]).map((a) => a.action), ["reopen"]);
  assert.deepEqual(actions(items[3]).map((a) => a.action), ["settle"]);
});

test("an ended item says how it ended", () => {
  assert.equal(stateWord(items[0]), "merged");
  assert.equal(stateWord({ State: "ended", EndedWhy: "You closed it on GitHub without merging." }), "closed");
  assert.equal(stateWord(items[2]), "reviewed");
});

test("the rail row counts reviewed items of all", () => {
  assert.equal(railShort(["done", "waiting", "needs_you", "ended"]), "3/4");
});

test("Fix it where the review asked for changes; while it runs nothing else; when done Merge merges the fix", () => {
  // the owner, 2026-10-12: an outside pull request is fixed in GitHub's cloud (cloudfix.py)
  const asked = { ...items[2], Propose: "changes" };
  assert.deepEqual(actions(asked).map((a) => a.action), ["fix", "open", "merge", "close", "settle"]);
  assert.deepEqual(actions({ ...asked, Fix: "running", State: "working" }), [], "no second press while it runs");
  assert.equal(fixLine({ Fix: "running" }), "Being fixed in GitHub's cloud…");
  const done = { ...items[2], Propose: "merge", Fix: "done", FixLink: PR + "9" };
  assert.deepEqual(actions(done).filter((a) => a.primary).map((a) => a.label), ["Merge the fix"]);
  assert.ok(actions(done).some((a) => a.action === "open-fix" && a.href === PR + "9"));
  assert.equal(actions({ ...asked, Fix: "failed" })[0].label, "Fix it again");
  // an outsider's, with cloud fixes off: no button that can only refuse - Ask for changes is the move
  const off = actions({ ...asked, canFix: false });
  assert.ok(!off.some((a) => a.action === "fix"));
  assert.deepEqual(off.filter((a) => a.primary).map((a) => a.action), ["open"]);
});

test("a reviewed item something came on since says so, on its line and over the list", () => {
  const back = { ...items[3], Result: "dev wrote on it since - before that: Right." };
  assert.equal(stateWord(back), "changed since"); assert.equal(stateWord(items[3]), "not yet read");
  assert.equal(progress([...items.slice(0, 3), back]), "3 of 4 reviewed · 1 changed since");
});
