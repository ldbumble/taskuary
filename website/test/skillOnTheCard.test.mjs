// A SKILL ON ONE CARD (the owner's live task, 2026-12-04: a routine for a skill he keeps in his own Claude was raised with words telling him to
// import the skill first). A routine that carries the skill it uses says on its own card that this press adds it, its SKILL.md its box (texts),
// never a box of raw fields (add_skill alone saves a new one at once; a change to one of his is its own card). Invented people.
import assert from "node:assert/strict";
import test from "node:test";
import { proposalPresentation, reviewText } from "../src/reviewProposal.js";

test("a scheduled routine shows its instructions once and its completion evidence separately", () => {
  const p = { action: "save_routine", title: "Weekly review", prompt: "Inspect the directory.", done_when: "An editable review card." };
  assert.equal(reviewText(card(p)), p.prompt);
  assert.equal(proposalPresentation(card(p)).destination, p.done_when);
  assert.equal(proposalPresentation(card({ ...p, done_when: p.prompt })).destination, "");
});

const SKILL = { slug: "user-review", title: "User review", description: "Review the directory's user accounts.", text: "---\nname: user-review\n---\nList them.\n",
  files: [{ name: "notes.md", size: 20 }], ignored: [], shown: "abc", src: [{ name: "notes.md", data: "bGVhdmVycw==" }] };
const card = (p) => ({ Kind: "action", ReviewId: 1, Status: "pending", DraftText: JSON.stringify(p) });

test("a routine that carries the skill it uses says this one press adds it - and never asks him to import it", () => {
  const p = proposalPresentation(card({ action: "save_routine", title: "Weekly user review", prompt: "Run it.", runs: "every Monday at 09:00", skill: "user-review", adds_skill: SKILL }));
  assert.match(p.leadWhy, /uses the skill user-review, added to your skills by this press/);
  assert.doesNotMatch(JSON.stringify(p), /[Ii]mport/);
  const boxed = proposalPresentation(card({ action: "save_routine", title: "Weekly user review", prompt: "Run it.", adds_skill: SKILL,
    texts: [{ key: "skill", label: "The skill user-review", was: "", now: SKILL.text }] }));
  assert.equal(boxed.texts[0].now, SKILL.text, "the skill the routine's press adds is on its card too");
});

// THE OWNER, 2026-12-10, on a skill change drawn as its marked words over an empty box: "card for edit should not have box". A card's words in
// their own boxes (texts) are its only box; a card with no words he could change draws none; one with words, or his to write, keeps its box.
test("a card never draws an empty box: its words in their own boxes are its box, and none where it has no words", () => {
  const ch = card({ action: "save_routine", title: "Weekly user review", adds_skill: { ...SKILL, into: "user-review" }, texts: [{ key: "skill", label: "The skill user-review", was: "List.\n", now: SKILL.text }] });
  assert.equal(proposalPresentation(ch).bare, true, "a skill change's words are its marked box - no second, empty one under it");
  assert.equal(proposalPresentation(card({ action: "deploy_site" })).bare, true, "a held act with no words draws no box");
  assert.equal(proposalPresentation(card({ action: "comment_issue", repo: "northwind/portal", text: "Fixed in the next build." })).bare, false, "words he can change keep their box");
});

// THE OWNER, 2026-12-17: "don't ever edit skills automatically". A change to one of his skills is its own card: his SKILL.md beside the new one
// in its one box, the skill's other files read off, and Approve its one save.
test("a change to one of his skills is one card showing his words beside the new ones, saved only by its press", () => {
  const p = proposalPresentation(card({ action: "change_skill", adds_skill: { ...SKILL, into: "user-review" },
    texts: [{ key: "skill", label: "Your skill user-review, as it will read", was: "List.\n", now: SKILL.text }] }));
  assert.equal(p.lead, "Change skill: user-review");
  assert.deepEqual(p.texts.map((t) => [t.was, t.now]), [["List.\n", SKILL.text]]);
  assert.equal(p.bare, true, "its words are its box - no second one");
  assert.deepEqual(p.rows, [{ label: "With it", now: "notes.md" }]);
  assert.match(p.context, /only if you approve/);
});
