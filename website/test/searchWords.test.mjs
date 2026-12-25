// THE FILTER WORDS (the owner, 2026-12-25: "if you search for today, it should say today or open or close or like email"): what the box suggests as
// it is typed, what a pick writes, and that plain words are never read as filters. Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import { added, complete, everythingWords, parts, passes, readWords, suggest, word, wordOf } from "../src/searchWords.js";

const W = everythingWords({ channels: ["email", "teams", "report"], people: [{ name: "Erin Blake", to: "erin@northwind.example" }, { name: "Ray Colton", to: "ray@vendor.example" }] }, { teams: "Teams" });
const says = (text, caret = text.length, ...a) => suggest(text, caret, W, ...a).map((w) => w.label);

test("the words he named come up as they are typed", () => {
  for (const [typed, label] of [["tod", "Today"], ["today", "Today"], ["open", "Open"], ["clos", "Closed"], ["done", "Closed"], ["email", "Email"], ["mail", "Email"], ["chat", "Chats"], ["team", "Teams"], ["week", "Past 7 days"]])
    assert.ok(says(typed).includes(label), `${typed}: ${says(typed)}`);
  assert.deepEqual(says("budget"), [], "an ordinary word is offered nothing");
  assert.deepEqual(says("erin"), [], "a person is not a filter until from: asks who - they are found as a person");
  assert.deepEqual(says("budget tod"), ["Today"], "in the middle of a search too, for the word at the caret");
  assert.deepEqual(says("budget tod", 3), []);
});

test("nothing typed offers the few to start with; a key offers its values, a person by name or address", () => {
  assert.deepEqual(says(""), ["Today", "Open", "Closed", "Email", "Chats", "Reports", "Skills", "Hub", "Connections", "Settings", "From someone"]);
  assert.deepEqual(says("when:"), ["Today", "Yesterday", "Past 7 days", "Past 30 days"]);
  assert.deepEqual(says("from:"), ["Erin Blake", "Ray Colton"]); assert.deepEqual(says("from:bl"), ["Erin Blake"]); assert.deepEqual(says("from:ray@"), ["Ray Colton"]);
  assert.deepEqual(says("is:op"), ["Open"]); assert.deepEqual(says("is:open"), [], "finished: nothing left to offer");
  assert.ok(!says("is:open is:").includes("Open"), "one already on is not offered twice");
});

test("on a page, what the page is made of is offered first", () => {
  assert.deepEqual(suggest("", 0, everythingWords(null, {}, ["skill", "report"])).map((w) => w.label).slice(0, 3), ["Skills", "Reports", "Today"]);
  assert.equal(suggest("", 0, everythingWords(null, {}, ["skill", "report"])).filter((w) => w.label === "Skills").length, 1, "and not twice");
});

test("no pull requests where nothing ever came from a code host", () => {
  assert.deepEqual(says("pull"), []);
  assert.deepEqual(suggest("pull", 4, everythingWords({ channels: ["github"] })).map((w) => w.text), ["is:pr"]);
  assert.ok(everythingWords(null).length > 10, "before the server says what there is, the words that are always true");
});

test("a pick is written in place of what was typed, the caret after it", () => {
  const pick = (text, label, caret = text.length) => complete(text, caret, suggest(text, caret, W).find((w) => w.label === label));
  assert.deepEqual(pick("tod", "Today"), { text: "when:today ", caret: 11 });
  assert.deepEqual(pick("budget ema", "Email"), { text: "budget is:email ", caret: 16 });
  assert.deepEqual(pick("ope budget", "Open", 3), { text: "is:open budget", caret: 8 });
  assert.deepEqual(pick("", "From someone"), { text: "from:", caret: 5 }, "it still wants its who, so no space - and the people come up");
  assert.deepEqual(pick("from:eri", "Erin Blake"), { text: 'from:"Erin Blake" ', caret: 18 });
});

test("read back: filters apart from the plain words, a half-typed one in neither", () => {
  const r = readWords('is:open budget from:"Erin Blake" is:em', W);
  assert.deepEqual([r.on.map((w) => w.text), r.plain], [["is:open", 'from:"Erin Blake"'], "budget"]);
  assert.deepEqual(readWords("today open 10:30 re:invoice", W), { on: [], plain: "today open 10:30 re:invoice" }, "plain words stay words");
  assert.equal(parts('a "b c" d').length, 3); assert.equal(wordOf(parts("in:nowhere")[0], W), null);
});

test("two of a kind are either, two kinds are both; one added from a group's head stands once", () => {
  const on = [word("is", "on", "On", { test: (x) => x.on }), word("is", "off", "Off", { test: (x) => !x.on }), word("in", "Mail", "Mail", { test: (x) => x.g === "Mail" })];
  assert.ok(passes(on, { on: true, g: "Mail" })); assert.ok(!passes(on, { on: true, g: "Phone" })); assert.ok(passes([], {}));
  assert.equal(added("budget", W.find((w) => w.text === "is:email")), "budget is:email "); assert.equal(added("is:email x", W.find((w) => w.text === "is:email")), "is:email x");
});
