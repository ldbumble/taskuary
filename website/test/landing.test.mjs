import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { HOW, landingFiles, landingWords } from "../src/landing.js";

test("the landing card says the branch's stat and the agent's pick", () => {
  const w = landingWords({ own: true, ahead: 2, changed: 3, plus: 40, minus: 12, proposal: { how: "merge", why: "the base moved" } });
  assert.equal(w.stat, "3 files changed, +40 −12 · 2 commits ahead");
  assert.equal(w.proposal, "The agent proposes Merge commit — the base moved.");
  // ...on the shared base its own commits, never "since the task started" - the branch's whole history (the owner's live coding task, 2026-11-08)
  const shared = landingWords({ own: false, shared: true, base: "master", commits: 2, changed: 1, plus: 1, minus: 0 });
  assert.equal(shared.stat, "1 file changed, +1 −0 · 2 commits of its own");
  assert.match(shared.shared, /^master is shared with other agents and releases - this counts only this task's own commits and edits/);
});

test("the four answers are the server's and discard asks once more before it goes", () => {
  assert.deepEqual(Object.keys(HOW), ["rebase", "merge", "pr", "discard"], "a push is the agent's own git push, never a button here");
  const body = fs.readFileSync(path.join(process.cwd(), "src", "LandingCard.jsx"), "utf8");
  assert.match(body, /how === "discard" && !sure/);
  assert.match(body, /\/api\/tasks\/\$\{taskId\}\/landing/);
});


test("the card's list folds the generated files and says how many more, apart from See the diff", () => {
  const { src, gen } = landingFiles([{ path: "taskuary/landing.py" }, { path: "website/package-lock.json" }, { path: "taskuary/static/assets/index-AbCd1234.js" }]);
  assert.deepEqual(src.map((f) => f.path), ["taskuary/landing.py"]);
  assert.equal(gen.length, 2);
  const body = fs.readFileSync(path.join(process.cwd(), "src", "LandingCard.jsx"), "utf8");
  assert.match(body, /sx=\{\{ display: "block", color: FAINT \}\}>and \{src\.length - SHOWN\} more<\/Typography>/, "its own line: never \"510 moreSee the diff\"");
  assert.match(body, /<Dialog open=\{open\}.*fullWidth maxWidth=\{false\}/, "the whole diff opens the window wide");
});


// A PUSH IS ONE ROAD (the owner, 2026-12-01: "everything else should be one way always"): work on the shared base is no Push button - its
// own `git push` is held, where the rulebook says, on a card showing that command
test("work on the shared base asks nothing here, and a press posts its how to the landing road", () => {
  const s = { own: false, shared: true, base: "master", branch: "master", commits: 1, changed: 5, plus: 116, minus: 9, answers: [] };
  assert.equal(landingWords(s).title, "Worked on master - 5 files");
  assert.deepEqual([landingWords(s).first, landingWords(s).second], ["", ""]);
  assert.equal(landingWords({ own: true, ask: true, answers: [] }).question, "How should it land?");
  const body = fs.readFileSync(path.join(process.cwd(), "src", "LandingCard.jsx"), "utf8");
  assert.match(body, /data-tq-land=\{h\}[\s\S]*onClick=\{\(\) => answer\(h\)\}/);
  assert.match(body, /api\.post\(`\/api\/tasks\/\$\{taskId\}\/landing`, \{ how \}\)/);
  assert.doesNotMatch(fs.readFileSync(path.join(process.cwd(), "src", "landing.js"), "utf8"), /Push & deploy|s\.push\b|noRemote/);
});

// the owner, 2026-11-09: "compact the land" - 26 files listed over its buttons; then the card went once pressed
test("the landing card is one title, the files folded, one filled button and the other beside it - and stays pressed once it landed", () => {
  const own = { own: true, branch: "fix-export", base: "master", ahead: 2, commits: 2, changed: 4, ask: true,
    answers: ["rebase", "merge", "pr", "discard"].map((how) => ({ how, label: HOW[how] })) };
  assert.equal(landingWords(own).title, "Land fix-export into master - 2 commits, 4 files");
  assert.deepEqual([landingWords(own).first, landingWords(own).second], ["rebase", "merge"]);
  assert.equal(landingWords({ ...own, proposal: { how: "merge" } }).second, "rebase", "never Discard as the second");
  const done = landingWords({ ...own, ask: false, answers: [], landed: { how: "merge", sha: "3a1b9a81c0ffee" } });
  assert.equal(done.done, "✓ Merged");
  assert.equal(done.doneLine, "3a1b9a8");
  assert.equal(done.title, "Land fix-export into master - 2 commits, 4 files", "it keeps the title it asked with");
  const body = fs.readFileSync(path.join(process.cwd(), "src", "LandingCard.jsx"), "utf8");
  assert.match(body, /\{filesOpen && <Box data-tq-landing-list=""/, "the file list waits behind Show the files");
  assert.match(body, /<PressedButton pressed=\{s\.landed\.how\} label=\{w\.done\} \/>/, "the press it took stays drawn");
  assert.doesNotMatch(body, /LAND THE BRANCH/);
});

// NO NOT NOW (the owner, 2026-11-10: "why ddo we need not now card? just hit next and you go to the next task and it stays on the rail"): the
// landing card the agent raised is passed like every card once the conversation moves on (proposals.move_on) - greyed, nothing to press
// ...AND A PASSED ONE IS THE SAME CARD, ITS BUTTONS GREYED, NO REASON (the owner, 2026-11-18: "don't need reason. just keep it with buttons but
// the buttons grayed out once you moved on")
test("the landing card has no Not now; a passed one is the same card with its buttons greyed and no reason line", () => {
  const s = { own: true, branch: "fix-export", base: "master", ahead: 1, commits: 1, changed: 5, plus: 116, minus: 9, ask: false, passed: true,
    answers: [{ how: "pr", label: "Open a PR" }] };
  assert.equal(landingWords(s).title, landingWords({ ...s, passed: false, ask: true }).title, "the title it asked with");
  assert.equal(landingWords(s).passed, undefined);
  const body = fs.readFileSync(path.join(process.cwd(), "src", "LandingCard.jsx"), "utf8");
  assert.doesNotMatch(body, /landing\/hold|data-tq-land-hold|Not now|s\.held/);
  assert.match(body, /data-tq-act-state=\{s\.passed \? "passed" : s\.ask \? "waiting"/);
  assert.match(body, /return \(<MovedPast on=\{s\.passed\}>\n\s+<Frame data-tq-landing=""/);      // ...in the chat, the one frame (Artifact)
  assert.doesNotMatch(body, /w\.passed|!s\.passed &&/);
});

// INSIDE A TASK ONLY ITS AGENT RECOMMENDS (the owner, 2026-11-27): no Review changes lit on the row by Taskuary's own rule (rulebook
// changes_waiting) - the work left to review is the agent's to hand over
test("the task's row lights no Review changes of its own", async () => {
  const { readFileSync } = await import("node:fs");
  const page = readFileSync(new URL("../src/TaskPage.jsx", import.meta.url), "utf8");
  assert.doesNotMatch(page, /filled\("review_changes"\)|LANDING_DIFF/);
});

// THE WORK'S CARD IS PART OF THE AGENT TURN THAT DID IT, OR NOT THERE (the owner, 2026-11-13: "stop putting worked on master at the bottom.
// i told you this 20 times.. it's part of the agent turn or doesn't belong at all. we have diff thing in the logo on top")
