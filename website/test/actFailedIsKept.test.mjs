// THE SPINE AUDIT, 2026-11-09: an act whose press failed said so only from that press's own answer. After a reload its card stood as if never
// pressed - the review now keeps what it failed on (store.review_act_failed, ActError) and every card that draws an act reads it from there.
// And a yes the page refused read "ran on the page". Invented people.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { heldCard, resultOf } from "../src/reviewProposal.js";
import { failureHead, failureWhy, savedSendFailure } from "../src/sendState.js";

const read = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");
const WHY = "GitHub refused it: the token may not comment on northwind/ledger";
const step = (id, command, about, status = "pending", extra = {}) => ({ ReviewId: id, TaskId: 7, Kind: "action", Status: status,
  DraftText: JSON.stringify({ action: "shell_act", sid: "run1", turn: 4, command, about, why: "it leaves this computer", cwd: "C:\\work\\ledger" }), ...extra });

test("an act that failed is said on its card after a reload, as its own sentence", () => {
  const r = { Kind: "action", Status: "pending", ActError: WHY, DraftText: JSON.stringify({ action: "comment_issue", body: "Fixed." }) };
  const f = savedSendFailure(r);
  assert.deepEqual(f, { message: WHY, unknown: false, saved: true });
  assert.equal(`${failureHead(f, true)} ${failureWhy(f)}`.trim(), WHY, "no reply was drafted, so nothing says one was not sent");
  // answered since, or an attempt open right now: the line is that press's, never the old one's
  for (const x of [{ ...r, Status: "approved" }, { ...r, Status: "rejected" }, { ...r, DeliveryClaim: "p1" }, { ...r, ActError: null }]) assert.equal(savedSendFailure(x), null);
  // ...and a send that failed still reads as a send
  assert.equal(savedSendFailure({ Status: "pending", DeliveryState: "failed", Reason: "Not sent: refused.", ActError: WHY }).message, "refused.");
  // ...waiting (a close-out) or settled by the failure (the owner, 2026-11-16: no Try again - its agent sets up what goes next)
  assert.match(read("ReviewDecision.jsx"), /\["pending", "superseded"\]\.includes\(row\?\.Status\) && row\?\.ActError/, "a connector's act card reads it off its row");
});

test("a held step that failed says which, and the card still waits with Approve", () => {
  const ran = step(1, "git push origin fix-export", "Push the fix", "approved", { FinalText: JSON.stringify({ action: "shell_act", result: { said: "pushed" } }) });
  const bad = step(2, "gh pr create --fill", "Open the pull request", "pending", { ActError: "The held step failed: remote: Permission to northwind/ledger denied" });
  const c = heldCard([ran, bad, step(3, "gh pr comment 12 --body done", "Say it is up")]);
  assert.equal(c.pressed, null); assert.deepEqual(c.waiting, [2, 3]);
  assert.equal(c.error, "Step 2 failed: remote: Permission to northwind/ledger denied", "said once - never \"failed: The held step failed:\"");
  assert.equal(heldCard([bad]).error, "It failed: remote: Permission to northwind/ledger denied", "one step needs no number");
  assert.equal(heldCard([ran, step(3, "x", "X")]).error, "");
  // a step that failed and then ran keeps the word on its row; the card no longer says it
  assert.equal(heldCard([{ ...ran, ActError: "The held step failed: exit 1" }]).error, "");
  assert.match(read("HeldSteps.jsx"), /\(live \|\| c\.pressed === "failed"\) && c\.error/);
});

// THE OWNER, 2026-11-10: "no idea what this is. it's broken" - "1 of 2 ran - the rest wait" with Approve lit under "Step 2 failed: The held
// step failed: <raw git output>". A step whose press failed is settled (shellgate.approve_steps): the card is its record, never pressable
test("a held step that failed is over: the card says which and why once, and that the agent has it", () => {
  const ran = step(1, "git commit -am fix", "Commit the fix", "approved", { FinalText: JSON.stringify({ action: "shell_act", result: { said: "ok" } }) });
  const bad = step(2, "git push origin master", "Push it", "superseded", { ActError: "The held step failed: error: failed to push some refs" });
  const c = heldCard([ran, bad, step(3, "gh pr create", "Open the pull request", "superseded")]);
  assert.equal(c.pressed, "failed"); assert.deepEqual(c.waiting, [], "nothing to press");
  assert.deepEqual(c.steps.map((s) => s.state), ["ran", "failed", "dismissed"]);
  assert.equal(c.said, "1 of 3 ran, step 2 failed - the agent was told and goes on from there");
  assert.equal(c.error, "Step 2 failed: error: failed to push some refs");
  assert.doesNotMatch(c.said, /the rest wait/);
});

// WALK 21: the post's first step failed on its quoting, the agent's retry joined the same card, the second Approve posted it once - and the
// card read "Failed - 1 of 2 ran, step 1 failed" while the agent said the post was sent. WALK 30: the same join stacked a second step of one
// name on the failed card, above the agent's words "I queued it as a new action card". The retry, held after his press, is its own card:
// the one he pressed says it failed, where it stands, and the retry says what came of it
test("a step held after his press failed is its own card, each saying its own outcome", async () => {
  const { heldGroups } = await import("../src/reviewProposal.js");
  const bad = step(1, "curl -d '{\"text\":\"hi\"}' https://chirp.example/api", "Send data to chirp.example", "superseded",
    { ActError: "The held step failed: The string is missing the terminator", CreatedAt: "2026-11-29 13:40:20", DecidedAt: "2026-11-29 13:41:02" });
  const again = step(2, "Invoke-RestMethod -Method Post https://chirp.example/api", "Send data to chirp.example", "pending", { CreatedAt: "2026-11-29 13:41:30" });
  const gs = heldGroups([bad, again]);
  assert.deepEqual(gs.map((g) => g.reviews.map((r) => r.ReviewId)), [[1], [2]], "two cards, never two steps of one");
  assert.equal(heldCard(gs[0].reviews).pressed, "failed");
  assert.deepEqual(heldCard(gs[1].reviews).waiting, [2], "the new one waits for his press");
  const went = heldCard([{ ...again, Status: "approved", DecidedAt: "2026-11-29 13:42:00", FinalText: JSON.stringify({ action: "shell_act", result: { said: "ok" } }) }]);
  assert.equal(went.pressed, "approved"); assert.equal(went.error, "");
  // ...and steps held together before any press stay one card, whatever is pressed after
  const two = [step(3, "git add -A", "Stage it", "pending", { CreatedAt: "2026-11-29 13:50:00" }), step(4, "git push", "Push it", "pending", { CreatedAt: "2026-11-29 13:50:01" })];
  assert.equal(heldGroups(two).length, 1);
  assert.equal(heldGroups([{ ...two[0], Status: "approved", DecidedAt: "2026-11-29 13:51:00" }, { ...two[1], Status: "superseded", ActError: "x", DecidedAt: "2026-11-29 13:51:00" }]).length, 1);
});

test("a yes the page refused reads as not done, with the one plain line", () => {
  const said = "vendor.example did not take it - something on the page covers that control. The agent was told and goes on another way.";
  const p = { action: "browser_act", command: "click @e4", what: "Press Submit on the order", result: { performed: null, refused: said } };
  assert.deepEqual(resultOf({ Kind: "action", Status: "approved", FinalText: JSON.stringify(p) }), { said: "Approved · not done", what: said, url: "", command: "click @e4" });
});
