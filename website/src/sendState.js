// One statement of "can this reply be sent, and is there a draft to send" for every surface
// that shows a review - Review, the task panel, the assistant's cards (PW-044, PW-046).
// The server decides CanSend (outbound.can_reply) and says why in SendBlock; a draft that
// could not be written carries its reason in DraftError. The UI repeats those facts and never
// invents its own: hiding a button is not authorization, and a missing draft is not an fyi.
import { label } from "./buttons.js";

// A SEND THAT NEVER ANSWERS (2026-10-23): the decide POST had no timeout, so behind a stalled server the button read "Sending…"
// for minutes. After a minute the press lets go and the card reads the review again: the server keeps the attempt's delivery state,
// so the card shows its own Sending… / Check delivery state - never a second free send and never a sentence of our own.
export const DECIDE_TIMEOUT = 60000;
export const timedOut = (e) => e?.code === "ECONNABORTED" || e?.code === "ETIMEDOUT";

const FALLBACK_BLOCK ={ github: "GitHub replies are off (GitHub card)" };

export function replyEnvelope(review) {
  try {
    const env = typeof review?.Deliver === "string" ? JSON.parse(review.Deliver) : review?.Deliver;
    if (env?.kind !== "reply") return null;
    return { ...env, to: Array.isArray(env.to) ? env.to.filter((v) => typeof v === "string") : [],
      cc: Array.isArray(env.cc) ? env.cc.filter((v) => typeof v === "string") : [],
      // what RIDES with the words (verdicts.attach) - a card that does not show these is a card
      // that looks identical whether two workbooks are going or none are
      attachments: Array.isArray(env.attachments) ? env.attachments.filter((f) => f && f.name) : [] };
  } catch { return null; }
}

export function replySendFailure(data) {
  const message = data?.send_error || data?.reply?.send_error;
  const unknown = [data?.delivery, data?.reply?.delivery].some(state => state === "unknown" || state === "sending");
  const fix = data?.send_fix || data?.reply?.send_fix;
  return message ? { message, unknown, ...(fix ? { fix } : {}) } : null;
}

// THE FAILURE'S HEADLINE: a reply that did not go says so; a PROPOSAL that failed sent no reply at all - an approved push that failed
// read "The reply was not sent. it ran and failed: ..." (2026-10-29) - so its own sentence stands alone ("The held step failed: ...")
// ...and its reason is a sentence of its own after it: "The reply was not sent. the mail server refused..." read as one run-on line
export const failureWhy = (failure) => String(failure?.message || "").trim().replace(/^./, (c) => c.toUpperCase());
export const failureHead = (failure, act = false) =>
  failure?.unknown ? "Delivery has not been confirmed." : act ? "" : "The reply was not sent.";

export function sendBlockLine(rv) {
  if (!rv || rv.CanSend !== false) return "";
  const why = rv.SendBlock || FALLBACK_BLOCK[String(rv.Channel || "").toLowerCase()] || `replies cannot go out on ${rv.Channel || "this channel"}`;
  return `Cannot send from here: ${why}. The draft stays here to copy or edit.`;
}

// AN EMPTY DRAFT IS SAID, never a blank box under a grey Send (2026-11-04): the server refuses an empty write and keeps the text before it,
// with this as its DraftError (store.EMPTY_DRAFT) - and an agent's reply with no words is the same thing
export const EMPTY_DRAFT = "the draft came back empty";
export const EMPTY_LINE = "The draft came back empty - Redraft, or tell me what to say.";
export function draftState(rv) {
  const drafted = rv?.HasDraft === 1 || (rv?.HasDraft == null && !!String(rv?.DraftText || "").trim());
  const err = String(rv?.DraftError || "");
  // ...and a rewrite that failed over a draft that stands says so: the draft in the box is the one before it
  if (drafted && err) return { state: "kept", line: `The rewrite didn't come back - ${err.startsWith(EMPTY_DRAFT) ? "it was empty" : err}. The draft below is the one before it.`, retry: true };
  if (drafted) return { state: "drafted", line: "", retry: false };
  if (err.startsWith(EMPTY_DRAFT) || (!err && !rv?.DraftNeeds && String(rv?.DraftBy || "").startsWith("agent:"))) return { state: "empty", line: EMPTY_LINE, retry: true };
  // THE WRITER SAID WHAT IT NEEDS (store.set_review_draft_needs): no failure - a plain line, whole, and the Advisor lights Send to agent /
  // Continue. It came as a DraftError: red, cut mid-word, "New task to fix this" (walk 2026-10-29)
  if (rv?.DraftNeeds) { const s = String(rv.DraftNeeds).trim(); return { state: "needs", line: s.charAt(0).toUpperCase() + s.slice(1), retry: true }; }
  if (rv?.DraftError) return { state: "failed", line: `Draft failed: ${rv.DraftError}. Ask its agent in the task's box, or write the answer yourself.`, retry: true };
  return { state: "undrafted", line: "No draft yet — ask its agent in the task's box, or write the answer.", retry: true };
}
// A CHAT DRAWS A REPLY CARD ONCE ITS AGENT HAS WRITTEN IT (the owner, 2026-11-27: "Agents don't just draw boxes unless it needs approval to send
// email? why would it draw anything before that"): its words, for his press - never an empty box, whatever its record says of why it is empty.
// That a reply is owed is the task's state (the pill, the rail). The server's list keeps the same one out (conversation.unwritten)
export const replyCardShown = (rv) => ["drafted", "kept"].includes(draftState(rv).state);

// A REPLY OWED IS NOT A SUGGESTED REPLY (the owner's stress run, 2026-11-05): while the agent worked, the chat drew "Suggested reply" over a
// bare "To Ray Colton" with nothing under it - the envelope of a reply nobody had written yet. In the chat the reply's place stands once there
// is a reply in it: a draft waiting, or one that was sent - one that did not go is greyed in its own turn
export const chatReplyShown = ({ replyMessage, pendingReview, sentReview } = {}) =>
  !!replyMessage && !!(pendingReview || sentReview);
