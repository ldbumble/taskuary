import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dangerLine, dangerOf, heldPointer, strangerLine, trustInBox } from "../src/strangerLine.js";

// walk 28 J7: "Press Trust Vendor, first on the task's row." - a system's name read as a person's, in words nobody says (senders.trust_offer
// names a system by nothing: "Trust this sender")
test("the held line points at its Trust button the way a person would say it", () => {
  assert.equal(heldPointer({ person: "Trust this sender" }), "Press “Trust this sender” at the top of this task to start it.");
  assert.equal(heldPointer({}), "Press “Trust them” at the top of this task to start it.");
});

// B3 (the email walk, 2026-10-29): a phishing mail triage caught was filed FYI under its own subject with no warning - the danger line is
// drawn wherever message.Danger is set, whoever sent it: the task page, the FYI card (FyiMessage / the card's note) and the rail row
test("the danger line is said for any sender, and nothing without a danger", () => {
  assert.equal(dangerLine("asks for your password on a fake page"), "⚠ Reads as an attempt to steer the agent: asks for your password on a fake page");
  assert.equal(dangerLine(""), null); assert.equal(dangerLine(null), null);
  assert.equal(dangerOf({ origin: { origin: "trusted", danger: "x" } }), "x", "a known sender's mail can be the phish too");
  assert.equal(dangerOf({ origin: { origin: "owner" } }), null);
});


test("a stranger's task gets the one line in plain words, with the reason for the tooltip", () => {
  const l = strangerLine({ origin: { origin: "stranger", why: "sent by someone not in your people" } });
  assert.equal(l.text, "From someone you haven't worked with here yet - anything risky waits for your OK");
  assert.equal(l.trust, "Trust them");
  assert.equal(l.why, "sent by someone not in your people");
  assert.doesNotMatch(l.text, /auto mode|stranger/i, "no coding-tool words for someone who never ran one");
});
// THE RESTRICTED TASK SAYS WHY, WITH ITS TRUST (the owner, 2026-11-27: "it says no trust on own system"): an idea's task ran without his mail,
// memory or history, and the page showed neither the reason nor a press - the server's trust offer is null (no sender), so nothing drew one
test("words Taskuary wrote from what it read are not 'someone', and say what its agent goes without, with Trust", () => {
  const l = strangerLine({ origin: { origin: "stranger", why: "written by Taskuary's report from 'Industry news', which is not marked as your own system", trust: null } });
  assert.equal(l.text, "Taskuary wrote this from a report, so its agent works without your mail, memory or history");
  assert.equal(l.why, "written by Taskuary's report from 'Industry news', which is not marked as your own system");
  assert.equal(l.trust, "Trust this task");
  assert.equal(l.trustOrg, null, "no organisation behind Taskuary's own words");
  assert.equal(strangerLine({ origin: { origin: "stranger", why: "written by Taskuary's assistant from what it read", held: true } }), null);
});
test("owner, trusted and missing origin say nothing", () => {
  for (const o of ["owner", "trusted"]) assert.equal(strangerLine({ origin: { origin: o, why: "x" } }), null);
  assert.equal(strangerLine({}), null);
  assert.equal(strangerLine(null), null);
});
test("a stranger's task carries what its words read as trying to make an agent do, and only a stranger's", () => {
  assert.equal(strangerLine({ origin: { origin: "stranger", danger: "asks the agent to run a script from a link" } }).danger,
    "asks the agent to run a script from a link");
  assert.equal(strangerLine({ origin: { origin: "stranger" } }).danger, null);
  assert.equal(strangerLine({ origin: { origin: "trusted", danger: "x" } }), null);
});
test("the presses are the server's words for this sender, and no organisation where there is none to name (2026-10-26)", () => {
  const l = (trust) => strangerLine({ origin: { origin: "stranger", why: "x", trust } });
  const erin = l({ person: "Trust Erin", org: "Trust everyone at vendor.example" });
  assert.deepEqual([erin.trust, erin.trustOrg], ["Trust Erin", "Trust everyone at vendor.example"]);
  assert.equal(l({ person: "Trust Gail", org: "Trust Vendor Co" }).trustOrg, "Trust Vendor Co");
  assert.equal(l({ person: "Trust Omar", org: null }).trustOrg, null);
  assert.equal(l(undefined).trustOrg, null, "never an organisation button the server could not name");
});
test("the held box carries the presses; Came from then carries none (one place, one wording)", () => {
  assert.equal(trustInBox({ kind: "held", line: "Waiting for you.", trust: { person: "Trust Erin", org: null } }), true);
  assert.equal(trustInBox({ kind: "held", line: "Waiting for you." }), false, "a hold that is not the sender's (no repository) offers no trust");
  assert.equal(trustInBox({ kind: "idle", line: "Not started yet.", trust: { person: "Trust Erin" } }), false);
  const page = readFileSync(new URL("../src/TaskPage.jsx", import.meta.url), "utf8");
  assert.match(page, /const trustBoxed = trustInBox\(story\) && \["line", "story"\]\.includes\(storyAt\)/);
  assert.match(page, /\{!trustBoxed && strangerLine\(detail\)\.trust && <>/);
  assert.match(page, /runOperation\(api, "task\.trust", selected, scope \? \{ scope \} : undefined\)/);
});

// ONE HOLD, ONE SENTENCE, ONE TRUST (the owner, 2026-11-11: "Trust only on the task"; the audit, 2026-11-15): a held task's chat says "You have
// not trusted Tom Alvarez yet" with its Trust - Came from said it again in other words, with two more buttons
test("while the task is held for its sender the chat says it - Came from has no line and no Trust of its own", () => {
  const held = { origin: { origin: "stranger", why: "sent by someone not in your people", held: true, trust: { person: "Trust Tom", org: "Trust everyone at vendor.example" } } };
  assert.equal(strangerLine(held), null);
  assert.ok(strangerLine({ origin: { ...held.origin, held: false } }).trust, "a stranger's task nothing holds keeps its line and its presses");
  const fs = readFileSync(new URL("../../taskuary/server.py", import.meta.url), "utf8");
  assert.match(fs, /\*\*\(\{'held': True\} if o\['origin'\] == 'stranger' and origin\.hold\(store, task_id\) else \{\}\)/, "the one function that says a task is held");
});

// WALK 25 (2026-11-26): a "Trust them" chip stood beside a stranger's calendar invite - which holds nothing and is answered by Accept or
// Decline. The server offered no trust for it (senders.trust_offer: null); the line's fallback word drew a press anyway
test("where the server offers no trust the line draws no press", () => {
  const l = strangerLine({ origin: { origin: "stranger", why: "sent by someone not in your people", trust: null }, calendar: { invite: true } });
  assert.equal(l.trust, null); assert.equal(l.trustOrg, null);
  assert.equal(strangerLine({ origin: { origin: "stranger", trust: { person: "Trust Jo", org: null } } }).trust, "Trust Jo");
});
