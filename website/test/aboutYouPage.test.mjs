// ONE PAGE ABOUT THE OWNER (the owner, 2026-11-06: "general things you care about, how you do your job, personality, goals"): About you,
// opened from the avatar in the top bar's corner - You, Docs and Memory - with Memory as plain sentences over LEARNED.md, never its tags.
import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import { fromWhere, provenance, sentence } from "../src/memorySentences.js";

const src = (f) => fs.readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");

test("a line's sentence carries no tag, stamp or markdown, and ends like a sentence", () => {
  assert.equal(sentence("prefers short replies"), "Prefers short replies.");
  assert.equal(sentence("- 2026-10-03: answers **Erin** first [s:4 | ev: rv12 | seen: 2026-10-05 | k: ab12]"), "Answers Erin first.");
  assert.equal(sentence("closes the books on the 5th [memory:k9]"), "Closes the books on the 5th.");
  assert.equal(sentence("Wants `weekly` numbers?"), "Wants weekly numbers?");
  assert.equal(sentence("  "), "");
});

test("under it, faint: when it was learned and from what - or that the owner wrote it", () => {
  const l = { evidence: [{ kind: "verdict", date: "2026-10-09 10:00:00" }, { kind: "review", date: "2026-10-03 08:00:00" }, { kind: "verdict", date: null }] };
  assert.match(provenance(l), /^learned Oct 3 from your verdicts and your reviews$/);
  assert.equal(provenance({ own: true }), "you wrote this");
  assert.match(provenance({ own: true, taught: "2026-11-14 22:41:00" }), /^learned Nov 14 from your verdict$/, "the model's words for a press are never 'you wrote this'");
  assert.match(provenance({ evidence: [{ kind: "said" }], seen: "2026-10-03 08:00:00" }), /^learned Oct 3 from what you told your agents$/);
  assert.equal(provenance({ evidence: [], seen: "" }), "");
  assert.equal(fromWhere([{ kind: "message" }, { kind: "task" }, { kind: "idea" }, { kind: "message" }]), "mail you answered, what you did on tasks and more");
});

