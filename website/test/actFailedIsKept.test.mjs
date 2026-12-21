// THE SPINE AUDIT, 2026-11-09: an act whose press failed said so only from that press's own answer. After a reload its card stood as if never
// pressed - the review now keeps what it failed on (store.review_act_failed, ActError) and every card that draws an act reads it from there.
// And a yes the page refused read "ran on the page". Invented people.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { githubAccessHelp, heldCard, resultOf } from "../src/reviewProposal.js";
import { failureHead, failureWhy } from "../src/sendState.js";
import { savedSendFailure } from "../src/cardView.js";

const read = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");
const WHY = "GitHub refused it: the token may not comment on northwind/ledger";
test("a denied check lookup inside a merge script links to the checks without guessing a token permission", () => {
  const cmd = '$pr = gh pr view 31 -R team/project --json statusCheckRollup\ngh pr merge 31 -R team/project';
  const error = "GraphQL: Resource not accessible by personal access token (repository.pullRequest.statusCheckRollup.nodes.0.commit.statusCheckRollup)";
  const expected = { repo: "team/project", checks: true, checksUrl: "https://github.com/team/project/pull/31/checks" };
  assert.deepEqual(githubAccessHelp(cmd, error), expected);
  const lookup = "gh pr checks 31 --repo team/project --json name,workflow,bucket";
  const denied = "GraphQL: Resource not accessible by personal access token (node.statusCheckRollup.nodes.0.commit.statusCheckRollup.contexts.nodes.0)";
  assert.deepEqual(githubAccessHelp(lookup, denied), expected);
  assert.equal(githubAccessHelp(lookup + "\ngh pr checks 32 -R team/project", denied).checksUrl, undefined);
  assert.doesNotMatch(read("HeldSteps.jsx"), /Commit statuses/);
  assert.deepEqual(githubAccessHelp("gh repo view --repo=team/other\n" + cmd, error),
    { repo: undefined, checks: true });
  assert.equal(githubAccessHelp(cmd, "Required check failed"), null);
});
const step = (id, command, about, status = "pending", extra = {}) => ({ ReviewId: id, TaskId: 7, Kind: "action", Status: status,
  DraftText: JSON.stringify({ action: "shell_act", sid: "run1", turn: 4, command, about, why: "it leaves this computer", cwd: "C:\\work\\ledger" }), ...extra });

test("a denied PR explains the token permission, including on saved cards", () => {
  const error = "GraphQL: Resource not accessible by personal access token (createPullRequest)";
  const failed = (error) => heldCard([step(21, "gh pr create --repo team/project", "Open PR", "superseded",
    { view: { state: "failed", mark: "failed", error } })]);
  assert.deepEqual(failed(error).accessHelp, { repo: "team/project", permission: "Pull requests", access: "Read and write" });
  assert.match(failed("GitHub connection Personal (#2). " + error).error, /Personal/);
  assert.equal(failed("A pull request already exists").accessHelp, null);
});

// THE OWNER'S REPORT, 2026-12-18, as its shape: his press ran the agent's `gh pr merge`, GitHub refused the connected token, and the card read
// "Held before it ran" over the failure with GitHub's words and no way past. A card that ran and failed says that, and how to get past it
test("a merge his press ran and GitHub refused never reads held before it ran, and carries its way past", () => {
  const error = "GitHub connection Personal (#2). Merge the pull request failed: GraphQL: Resource not accessible by personal access token (mergePullRequest)";
  const c = heldCard([step(31, "gh pr merge 12 --squash --repo northwind/portal", "Merge the pull request", "superseded",
    { view: { state: "failed", mark: "failed", error } })]);
  assert.equal(c.pressed, "failed");
  assert.doesNotMatch(`${c.why} ${c.said} ${c.error}`, /held before/i);
  assert.match(c.error, /mergePullRequest/); assert.match(c.error, /Personal/);
  assert.deepEqual(c.accessHelp, { repo: "northwind/portal" });
  const script = "gh pr create --repo northwind/portal\ngh pr merge 12 --repo northwind/portal";
  const saved = step(33, script, "Open and merge", "superseded", { view: { state: "failed", mark: "failed", error } });
  assert.deepEqual(heldCard([JSON.parse(JSON.stringify(saved))]).accessHelp, c.accessHelp);
  // ...while it waits, why it waits is still said
  assert.match(heldCard([step(32, "gh pr merge 12 --repo northwind/portal", "Merge the pull request")]).why, /^Held before it ran/);
});

test("approval, running and an interrupted press never get a Ran stamp or a second approval", () => {
  for (const [execution, label] of [["released", "Approved"], ["running", "Running"], ["unknown", "Not confirmed"]]) {
    const r = step(42, "git push origin main", "Push", execution === "unknown" ? "pending" : "approved",
      { view: { execution, state: "done", mark: "approved", error: "" } });
    const item = heldCard([r]);
    assert.equal(item.stamp, label);
    assert.equal(item.pressed, "handed");
    assert.deepEqual(item.waiting, []);
    assert.doesNotMatch(item.said, /it ran/i);
    assert.equal(resultOf(r).said, label);
  }
});

// THE OWNER, 2026-11-10: "no idea what this is. it's broken" - "1 of 2 ran - the rest wait" with Approve lit under "Step 2 failed: The held
// step failed: <raw git output>". A step whose press failed is settled (shellgate.approve_steps): the card is its record, never pressable
test("a failed step identifies the failure without assuming the agent was notified", () => {
  const ran = step(1, "git commit -am fix", "Commit the fix", "approved", { FinalText: JSON.stringify({ action: "shell_act", result: { said: "ok" } }) });
  const bad = step(2, "git push origin master", "Push it", "superseded", { ActError: "The held step failed: error: failed to push some refs" });
  const c = heldCard([ran, bad, step(3, "gh pr create", "Open the pull request", "superseded")]);
  assert.equal(c.pressed, "failed"); assert.deepEqual(c.waiting, [], "nothing to press");
  assert.deepEqual(c.steps.map((s) => s.state), ["ran", "failed", "dismissed"]);
  assert.equal(c.said, "1 of 3 ran, step 2 failed");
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
