// WHAT CHANGED IN WORDS, SENTENCE BY SENTENCE (the owner, 2026-12-11, of the word diff a routine's change card drew: "It's hard to show exactly
// what changed. You made it like a diff, but that's only for code...")
import test from "node:test";
import assert from "node:assert/strict";
import { changeSaid, lengthSaid, sentenceChange, sentences, tints } from "../src/textDiff.js";

// The owner, 2026-11-26: a routine's instructions grew to ~3,000 characters behind a card that never said how long they were or had been
test("how long the words are, and were where that changed", () => {
  assert.equal(lengthSaid("x".repeat(1204), "y".repeat(2950)), "2,950 characters · was 1,204");
  assert.equal(lengthSaid("Keep it short.", "Keep it brief."), "14 characters", "the same length is said once");
  assert.equal(lengthSaid("", "A new page."), "11 characters · new");
  assert.equal(lengthSaid(undefined, "a"), "1 character · new");
});

test("a text is its sentences, each a span of it: a list's lines are a sentence each", () => {
  const t = "Write three posts a week. Keep each short!\n\n1. Open with the lesson\n2. End with a question.";
  assert.deepEqual(sentences(t).map((x) => t.slice(x.start, x.end)), ["Write three posts a week.", "Keep each short!", "1. Open with the lesson", "2. End with a question."]);
  assert.deepEqual(sentences("  \n "), []);
});

const WAS = "Write three posts a week about what Northwind learned. Each post should be long and detailed, around 300 words. Add a story. Add three lessons. End with a question.";
const NOW = "Write three posts a week about what Northwind learned. Each post should be short, under 80 words. Use no hashtags. End with a question.";
test("changed, added and removed sentences, each where it stands, said in one line", () => {
  const c = sentenceChange(WAS, NOW);
  assert.deepEqual(c.now.map((x) => x.t), ["same", "changed", "added", "same"]);
  assert.deepEqual(c.was.map((x) => x.t), ["same", "changed", "removed", "removed", "same"]);
  assert.equal(changeSaid(c), "1 sentence changed, 1 added, 2 removed");
  assert.deepEqual(tints(c.now).map(([a, b]) => NOW.slice(a, b)), ["Each post should be short, under 80 words.", "Use no hashtags."], "only what changed is tinted");
  assert.deepEqual(tints(c.was).map(([a, b]) => WAS.slice(a, b)), ["Each post should be long and detailed, around 300 words.", "Add a story.", "Add three lessons."]);
  assert.equal(changeSaid(sentenceChange("A. B. C.", "A. X y z. Q r s. C.")), "2 sentences added, 1 removed");
});

test("identical text, or one whose spaces and line breaks alone changed, is no change", () => {
  for (const now of [WAS, `${WAS}\n`, WAS.replaceAll(". ", ".\n"), WAS.replaceAll(" ", "  ")]) {
    const c = sentenceChange(WAS, now);
    assert.equal(changeSaid(c), "No change", JSON.stringify(now));
    assert.deepEqual(tints(c.now), []); assert.deepEqual(tints(c.was), []);
  }
});

test("a new text against nothing is all added; a text emptied is all removed", () => {
  assert.equal(changeSaid(sentenceChange("", "One. Two.")), "2 sentences added");
  assert.equal(changeSaid(sentenceChange("One.", "")), "1 sentence removed");
});

// CODE AND CONFIG KEEP THEIR LINE DIFF (a query, a script): the same reading in lines, an indent part of a line, said in lines
test("a query or a script is read line by line: a changed line, an added one, an indent that moved", async () => {
  const { sentenceChange, changeSaid, tints } = await import("../src/textDiff.js");
  const was = "SELECT site, count(*)\nFROM staff\nGROUP BY site", now = "SELECT site, count(*) AS n\nFROM staff\nWHERE active = 1\n  GROUP BY site";
  const c = sentenceChange(was, now, "line");
  assert.deepEqual(c.now.map((x) => x.t), ["changed", "same", "added", "changed"]);
  assert.equal(changeSaid(c), "2 lines changed, 1 added");
  assert.deepEqual(tints(c.now).map(([a, b]) => now.slice(a, b)), ["SELECT site, count(*) AS n", "WHERE active = 1", "GROUP BY site"]);
  assert.equal(changeSaid(sentenceChange("a. b.", "a. b.", "line")), "No change");
  assert.equal(sentenceChange("x = 1\n  y = 2", "x = 1\ny = 2", "line").changed, 1, "an indent is part of code");
});
