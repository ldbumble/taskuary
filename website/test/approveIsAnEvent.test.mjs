import assert from "node:assert/strict";
import test from "node:test";
import { resultOf } from "../src/reviewProposal.js";

const URL_ = "https://github.com/northwind/ledger/pull/12#issuecomment-1";

test("an approved act's card turns into its result in place", () => {
  const p = { action: "shell_act", command: "gh pr comment 12 --body-file -", about: "Comment on the pull request", result: { performed: "public comment", said: URL_ } };
  assert.equal(resultOf({ Kind: "action", Status: "pending", DraftText: JSON.stringify(p) }), null);
  const r = resultOf({ Kind: "action", Status: "approved", FinalText: JSON.stringify(p) });
  assert.deepEqual(r, { said: "Approved · ran", what: "Comment on the pull request", url: URL_, command: p.command });
});
