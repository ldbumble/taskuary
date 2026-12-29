// ONE CARD, ONE PRODUCER (the owner, 2026-12-06: "How many times have i told you to centralize code only. Why is cards and visual 2 ways"). The
// task page drew a review's card from eight lists, each with its own test of the row - the reply that waits (by its Status), the cards the chat
// moved past (by its view), the replaced, the unsent, the pressed, the asks, the letters, what went - and the chat picked among whatever they
// made. A row the page's two reads disagreed on for a beat (his line set a waiting reply aside: the chat's read said set aside, the task's
// still said pending) passed two of those tests, and the card stood twice. Here every review is read ONCE, by its view first (cardView: the
// newest word of either read), and is exactly one node or none: {key, rid, type, reviews, past, waits, ask, went}. `key` is the card's for
// life - waiting, pressed, set aside - so the card he pressed is the card that says what came of it, never one taken down and built again.
import { isCardReview } from "./actionCard.js";
import { isOpen, isPassed, isReplaced, isWent, viewOf } from "./cardView.js";
import { decidedAsk, heldGroups, isHeldStep } from "./reviewProposal.js";
import { isUnsentReply } from "./taskLifecycle.js";

// `reviews`: the task's, none of a set (a set is its own one card: BulkReview). `reply`: the reply that waits, written, where the chat has
// turns. `asks`: the proposals that wait on him. `inTurns`: the chat has turns (a to-do no agent touched keeps its letters in its list).
// `sentId`: the reply the page says went in a box of its own.
export const cardNodes = ({ reviews = [], reply = null, asks = [], inTurns = true, sentId = null } = {}) => {
  const asked = new Set(asks.map((r) => r.ReviewId)), pending = isOpen;
  const one = (r) => {
    if (isPassed(r)) return { type: r.Kind === "slot" ? "letter" : "review", past: true };
    if (isReplaced(r)) return { type: "review", past: true };
    // ...ONE HE SAID NO TO IS STILL ITS CARD (the owner, 2026-12-04: a settled card keeps every option, greyed, his choice marked): Don't send
    // marked where it stood, never a note of another size in its place. EVERY PRESS OF HIS KEEPS IT, by its state and never by a list of verbs:
    // Copy was in no such list, on the server and then here, and its card left the chat both times (his live app, 2026-12-28, 2026-12-29)
    const pressed = viewOf(r).state === "done" || r.Status === "rejected";        // ...and one turned down by anybody, as it always did
    if (r.Kind === "slot") return isWent(r) || pressed || (inTurns && pending(r)) ? { type: "letter", waits: pending(r) } : null;
    if (r.Kind === "action") return isCardReview(r) ? null : asked.has(r.ReviewId) ? { type: "review", waits: true, ask: true } : decidedAsk(r) ? { type: "review" } : null;
    if (reply && r.ReviewId === reply.ReviewId) return { type: "reply", waits: true };
    if (isUnsentReply(r)) return { type: "review", past: true };
    return isWent(r) && r.ReviewId !== sentId ? { type: "review", went: true } : pressed && !isWent(r) ? { type: "review" } : null;
  };
  // ...a turn's held steps are one card (heldGroups): those the chat moved past, and those it did not
  const steps = reviews.filter(isHeldStep), group = (rs, past) => heldGroups(rs).map((g) => ({ type: "held", reviews: g.reviews, past, waits: !past && g.reviews.some(pending), ask: !past && g.reviews.some(pending) }));
  const out = [...group(steps.filter(isPassed), true), ...group(steps.filter((r) => !isPassed(r)), false),
    ...reviews.filter((r) => !isHeldStep(r)).flatMap((r) => { const n = one(r); return n ? [{ ...n, reviews: [r] }] : []; })];
  return out.map((n) => ({ past: false, waits: false, ask: false, went: false, ...n, rid: n.reviews[0].ReviewId, key: `${n.type === "held" ? "held" : "rv"}:${n.reviews[0].ReviewId}` }))
    .sort((a, b) => a.rid - b.rid);
};
