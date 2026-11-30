// HIS SKILL, ANYWHERE AN AGENT USES IT, OPENS (the owner, 2026-11-30: "anytime it uses skill it should be hyper text to see it"): the row that read
// it and the words that name it link to Reports -> Skills, by its exact name; a skill the words name that the turn never opened says so.
import test from "node:test";
import assert from "node:assert/strict";
import { linkSkills, skillsNamed, skillTurn } from "../src/skillLinks.js";
import { describeCall } from "../src/agentSteps.js";
import { canvasRequestFromHash } from "../src/canvasLinks.js";

const SKILLS = [{ slug: "vendor-payment-question", title: "Vendor payment question" }, { slug: "website", title: "Website" }];

test("a skill named in the agent's words is a link to it - by its exact name, never a word that only looks like one", () => {
  assert.equal(linkSkills("I'll use the vendor-payment-question skill.", SKILLS),
    "I'll use the [vendor-payment-question](#skill=vendor-payment-question) skill.");
  assert.equal(linkSkills("Following `website` and 'vendor-payment-question'.", SKILLS),
    "Following [`website`](#skill=website) and '[vendor-payment-question](#skill=vendor-payment-question)'.");
  // ...one word alone is a word of the sentence unless marked as a name
  assert.equal(linkSkills("I updated the website copy.", SKILLS), "I updated the website copy.");
  // ...never inside a link, an address, a path or a fence, and never one he has no skill of
  for (const s of ["[the guide](https://x.example/vendor-payment-question)", "see https://x.example/vendor-payment-question now",
    "`skills/vendor-payment-question/SKILL.md`", "```\nvendor-payment-question\n```", "the `payroll-close` skill", "my-vendor-payment-question-2"])
    assert.equal(linkSkills(s, SKILLS), s, s);
  assert.deepEqual(skillsNamed("`website`, then vendor-payment-question, then `website` again", SKILLS), ["website", "vendor-payment-question"]);
  // ...and the link is a place of the app: Reports -> Skills, that one open
  assert.deepEqual(canvasRequestFromHash("#skill=vendor-payment-question").state, { section: "skills", open: "pb:vendor-payment-question" });
});

test("the skills tool's own argument names the skill its row read", () => {
  for (const args of [{ skill: "website" }, { name: "website" }]) {
    const d = describeCall("mcp__taskuary__skills", args);
    assert.equal(d.summary, "Read your skill 'website'"); assert.equal(d.skill, "website");
  }
  assert.equal(describeCall("mcp__taskuary__routines", { routine: "Weekly close" }).summary, "Read your routine 'Weekly close'");
});

test("a turn's skill rows link to the skill read; one named but never opened is said plainly, once the turn is over", () => {
  const read = { id: "k1", kind: "skill", summary: "Read your skill 'vendor-payment-question'", skill: "vendor-payment-question", status: "done" };
  const parts = [{ type: "work", id: "w", steps: [read] }, { type: "said", id: "s", text: "Done, as `vendor-payment-question` says." }];
  const got = skillTurn(parts, "", SKILLS);
  assert.equal(got[0].steps.length, 1, "it read what it named: nothing more to say");
  assert.equal(got[0].steps[0].slug, "vendor-payment-question");
  // ...named in its answer, never opened in this turn
  const none = skillTurn([{ type: "work", id: "w", steps: [{ id: "r", kind: "read", summary: "Read notes.md", status: "done" }] }], "I followed the `website` skill.", SKILLS);
  assert.deepEqual(none[0].steps.map((s) => [s.summary, s.slug || ""]), [["Read notes.md", ""], ["Named your skill 'website' but did not open it", "website"]]);
  // ...not while it works: it may open it yet
  assert.equal(skillTurn([], "I'll follow the `website` skill.", SKILLS, true).length, 0);
  // ...a turn with no work at all still says it
  assert.equal(skillTurn([], "Per `website`.", SKILLS)[0].steps[0].summary, "Named your skill 'website' but did not open it");
  // ...one asked for by a name he has no skill of says so - never "read"
  const miss = skillTurn([{ type: "work", id: "w", steps: [{ ...read, skill: "payroll-close", summary: "Read your skill 'payroll-close'" }] }], "", SKILLS);
  assert.equal(miss[0].steps[0].summary, "Asked for a skill called 'payroll-close' - you have none by that name");
  // ...and with his skills not read yet, the parts are as they were
  assert.equal(skillTurn(parts, "", null), parts);
});
