// A REPLY NO LONGER NEEDED IS GONE (the owner, 2026-11-09, said ~40 times: "if we respond show on left side and then agent reevaluates if action
// still required"). The agent's re-think says so in one line and retires the draft (verdicts.not_needed: closed unsent, under Not sent). The card
// once kept it with "Not needed - <why>", and the page an orange "You already answered <who> at <time>" over it - both with Send under them.
// Invented people only.
import test from "node:test";
import assert from "node:assert/strict";
import { nextSteps } from "../src/agentSummary.js";
import { pendingReplyReview } from "../src/taskLifecycle.js";
import * as ask from "../src/agentDraftAsk.js";

// the draft as the server hands it back once the owner answered Erin themselves and the agent re-thought: retired, its words kept
const retired = { ReviewId: 7, Kind: "draft_reply", Status: "closed_unsent", DraftText: "Hi Erin, yes - come over for the meeting.",
  NotNeeded: "Alex answered Erin on WhatsApp", DecideNote: "withdrawn - Alex answered Erin on WhatsApp", turn: "comment-2" };

test("(c) the re-evaluated turn shows one line and no card", () => {
  const n = nextSteps({ summary: { did: "You answered Erin yourself - no new response needed.", nothing_left: true }, reviews: [retired] });
  assert.deepEqual([n.drafts, n.onYou, n.held, n.nothing], [[], [], [], true]);
});

