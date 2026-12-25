// THE ONE READING OF A CARD (the centralize plan, group A; taskuary/card.py view): where a review's card stands - its state, the press it took
// (`mark`), what became of it (`words`), its error, whether it waits on him, why it stands greyed - is the server's, sent as `view` on every
// review row (the task, the chat, the rail, the phone, the Assistant's cards). Every component reads it here, never off the raw row: two
// readings of one row drifted (a card set aside read "Dismissed" on one surface, a press handed to its agent read "ran" on another).
// A row with no `view` - the demo world's scripted rows (demoApi, which change as he presses), a test's - is read here by the server's own rules (`built`).
import { actionFor, wordsOf } from "./actionCard.js";
import { label } from "./buttons.js";

// ── the server's rules, for a row that came without its view (taskuary/card.py state_of, view; proposals.passed; cardqueue.handed) ──
const PASSED = ["set aside when you moved on", "not needed - the agent finished without it", "replaced by the routine's next run"];
// ...and one his close put down (card.closed_with): he pressed nothing on it
const CLOSED = "the owner closed the task";
const FAILED = ["it failed - the agent was told and goes on from there", "not run - a step before it failed"];
const REPLACED = "superseded - a later turn's reply took its place";
export const REPLACED_SAID = "Replaced by the agent's later reply";
// ...one set aside with no why of its own, in the server's words (card._aside)
export const ASIDE_SAID = "Greyed - the chat moved past it";
const TAKERS = ["agent", "assistant", "taskuary"], VERBS = { copied: "copy", approved: "yes", sent: "yes", edited: "edited", rejected: "no", no_reply: "no", closed_unsent: "no" };
const MARKS = { failed: "failed", handed: "handed", set_aside: "aside", withdrawn: "withdrawn" };
const parse = (v) => { try { return (typeof v === "string" ? JSON.parse(v || "{}") : v) || {}; } catch { return {}; } };
const result = (r) => parse(r?.FinalText)?.result || {};
const handedRow = (r) => r?.Kind === "action" && ["approved", "edited"].includes(r?.Status) && ["handing", "posting", "handed", "unconfirmed"].includes(r?.Post);
const stateOfRow = (r) => {
  const s = r?.Status, n = String(r?.DecideNote || "");
  if (["pending", "held"].includes(s)) return r.DeliveryClaim || r.DeliveryState === "sending" ? "pressed" : "pending";
  if (handedRow(r)) return "handed";
  if (s === "superseded" && PASSED.includes(n) || n === CLOSED) return "set_aside";
  if (s === "superseded" && (FAILED.includes(n) || !!r.ActError)) return "failed";
  if (["approved", "edited", "sent"].includes(s)) return "done";
  return ["copied", "rejected", "no_reply", "closed_unsent"].includes(s) && !TAKERS.includes(r?.DecidedBy) ? "done" : "withdrawn";
};
const errorOf = (r) => { const d = r?.DeliveryState, why = String(r?.Reason || "").replace(/^Not sent:\s*/, "").trim();
  return String(r?.ActError || "") || (d === "failed" ? why || "the send was refused" : d === "unknown" ? why || "the provider has not confirmed it" : ""); };
export const HANDING = "Handing it over to the agent…";
// ...a row read by those rules: the demo world's, a test's - and what a press answered before the next read brings its view
export const built = (r) => {
  if (!r) return EMPTY;
  const state = stateOfRow(r), verb = ["done", "handed"].includes(state) ? VERBS[r.Status] ?? null : null;
  const mark = state === "done" ? (verb === "copy" ? "copied" : verb === "no" ? "dismissed" : "approved") : MARKS[state] || "";
  const waits = state === "pending" && r.Status === "pending";
  return { id: r.ReviewId, state, verb, words: "", mark, error: errorOf(r), url: String(result(r).url || ""), presses: [],
    waits, lit: waits, aside: mark === "withdrawn" && r.DecideNote === REPLACED ? REPLACED_SAID : mark === "aside" ? asideOf(r) : "",
    doubt: ["unknown", "sending"].includes(r.DeliveryState) || !!r.DeliveryClaim, send: String(r.DeliveryState || ""), post: "" };      // ...where a post he pressed stands is the server's alone (cardqueue.post_state)
};
const asideOf = (r) => ({ "not needed - the agent finished without it": "Not needed - the agent finished without it", [CLOSED]: "Set aside - the task was closed with it waiting",
  "replaced by the routine's next run": "Replaced by the routine's next run - nothing of it was done" })[r.DecideNote] || "";
const EMPTY = { id: null, state: "", verb: "", words: "", mark: "", error: "", url: "", presses: [], waits: false, lit: false, aside: "", doubt: false, send: "", post: "" };

// ── THE VIEW, and what each surface reads of it ──
// ...THE NEWEST WORD ON EACH CARD, WHICHEVER READ BROUGHT IT (eval round 3, both engines: a press settled a tab and the queue drew the next card
// at the chat's foot - read by one of the page's reads - while the tab, read by another still on its way, stood waiting beside it; and an X post
// pressed from the phone read waiting 6 s, its own read asleep under the agent's turn). Every read the page makes of a task hands its cards'
// views in (noteRead) with when it was ASKED: a read asked later saw the server as it was then, so its word on a card stands over one asked
// before it, and every card drawn from any read is redrawn with it (hearViews). A row no read handed in - the demo world's, a press's own
// answer, a test's - reads its own view.
const NEWEST = new Map(), OF = new WeakMap(), EARS = new Set();
let heard = 0;
const idOf = (o) => (o && typeof o === "object" && o.view && typeof o.view === "object" ? o.ReviewId ?? (o.kind === "card" ? o.review : null) : null);
export const noteRead = (data, asked = 0) => {
  let moved = false;
  const put = (id, v) => {
    if (id == null || !v || typeof v !== "object") return;
    const k = String(id), was = NEWEST.get(k);
    if (!OF.has(v)) OF.set(v, asked);
    if (was && was.asked > asked) return;
    if (!was || (was.v !== v && JSON.stringify(was.v) !== JSON.stringify(v))) moved = moved || !!was;
    NEWEST.set(k, { v, asked });
  };
  const walk = (o, depth) => {
    if (!o || typeof o !== "object" || depth > 4) return;
    if (Array.isArray(o)) { o.forEach((x) => walk(x, depth + 1)); return; }
    put(idOf(o), o.view);
    // ...a card of many rows carries each row's view (chatlog: `views`)
    if (o.views && typeof o.views === "object" && !Array.isArray(o.views)) Object.entries(o.views).forEach(([id, v]) => put(id, v));
    for (const [k, x] of Object.entries(o)) if (k !== "view" && k !== "views" && x && typeof x === "object") walk(x, depth + 1);
  };
  walk(data, 0);
  if (moved) { heard += 1; EARS.forEach((f) => f()); }
};
export const hearViews = (f) => { EARS.add(f); return () => { EARS.delete(f); }; };
export const viewsHeard = () => heard;
export const viewOf = (r) => {
  const own = r?.view;
  if (!own) return built(r);
  const at = OF.get(own), n = at === undefined ? null : NEWEST.get(String(r.ReviewId));
  return n && n.asked > at ? n.v : own;
};
// WHERE A REVIEW'S CARD STANDS, AS EVERY LIST OF THE PAGE ASKS IT (centralize, group A): off its view, never its raw Status - his to press or
// his press under way (a draft parked while its agent works, store.hold_reviews, is neither); his yes went; put down unsent
export const isOpen = (r) => !viewOf(r).execution && ["pending", "pressed"].includes(viewOf(r).state) && r?.Status !== "held";
export const isWent = (r) => ["approved", "handed"].includes(viewOf(r).mark);
export const isUnsent = (r) => ["dismissed", "aside", "withdrawn", "failed"].includes(viewOf(r).mark);
export const isPassed = (r) => viewOf(r).state === "set_aside";
export const isFailed = (r) => viewOf(r).state === "failed";
export const isReplaced = (r) => viewOf(r).aside === REPLACED_SAID && !!String(r?.DraftText || "").trim();
// ...a proposal he pressed, kept as its pressed card (PassedCard): approved, dismissed by him, or failed - never a held step or a close-out's
// (an act taken back by a no reads as one dismissed, as it always drew)
export const decided = (r) => { const v = viewOf(r); return r?.Kind === "action" && (["approved", "handed", "dismissed", "failed"].includes(v.mark) || v.mark === "withdrawn" && ["rejected", "no_reply", "closed_unsent"].includes(r.Status)); };
// ...A MOVED-PAST CARD IS DRAWN AS IT STOOD WHILE IT WAITED: its review read as pending, nothing of how it was settled
export const asLive = (r) => (r ? { ...r, Status: "pending", DecidedAt: null, DecideNote: null, ActError: null, FinalText: null,
  view: { ...viewOf(r), state: "pending", verb: "", words: "", mark: "", error: "", url: "", waits: false, lit: false, aside: "" } } : r);
// ...A PRESS THAT FAILED WHERE A SECOND TRY COULD GET PAST IT offers Try again on its failed card, once (the owner, 2026-11-26; ActRetry 1:
// proposals.retryable). Any other failure is its agent's to get round
export const triesAgain = (row) => isFailed(row) && row?.ActRetry === 1;

// WHERE AN ACT'S CARD STANDS (ActionCard): waiting on the press, gone with its words and link, or not gone (`live` false: a caller that only
// reads it) - each in the act's own words from its catalogue (wordsOf), keyed on the press it took
export const actState = (row, live = true) => {
  const v = viewOf(row), w = wordsOf(actionFor(row?.post?.type), row?.post || {}), post = v.post || "";
  if (v.execution) return { done: true, said: v.words, url: "" };
  // ...A POST HE PRESSED FOR THE BROWSER STANDS WHERE ITS STATE SAYS (card.view `post`), in the server's words - posting on its card (sitepost),
  // handing or handed to its agent, sent and not yet seen - never "Posted" before it went up, and never read off its words (the code judge, 2026-12-02)
  // ...and one whose Post ran that the site never showed: not confirmed, in its own words, its Check the way on (the owner, 2026-12-13)
  if (["posting", "handing", "handed", "unconfirmed", "not_seen"].includes(post) || v.state === "handed") return { done: true, post: post || "handing", said: v.words, url: "" };
  if (v.mark === "approved") return { done: true, ...(post ? { post } : {}), said: post === "posted" && v.words || w.done, url: v.url };
  if (v.state === "pending" && live) return { live: true };
  // ...HIS PRESS RUNNING, FROM WHATEVER ROAD IT CAME (card.state_of `pressed`: the phone, another screen, a press a restart made slow): working on
  // its card until it comes to something - never "dismissed" for a press still going
  if (v.state === "pressed") return { done: false, going: true, said: v.words };
  // ...a press that failed is over: its error is the card's line (ActionCard), and its agent hears it (verdicts.told)
  if (v.state === "failed") return { done: false, failed: true, said: "" };
  // ...ONE TASKUARY SET ASIDE SAYS WHAT SET IT ASIDE, never "dismissed" - he dismissed nothing (walk 30); only his own no is "dismissed"
  const aside = ASIDE.find((a) => v.aside.startsWith(a));
  return { done: false, said: aside ? `${aside} - ${w.undone.toLowerCase()}` : v.mark === "dismissed" ? `${w.undone} · dismissed` : w.undone };
};
const ASIDE = ["Replaced by the routine's next run", "Not needed - the agent finished without it"];
// ...THE STATE AN ACT'S CARD IS DRAWN IN (ActionCard's data-tq-act-state): over once the chat moved past it, settled once his press went - a page
// step of putting it up then drawn on it as its next step keeps it settled (both engines' eval round: a posted X tab went back to waiting at
// its sign-in, shrank 16 px and was lit again above his newest line) - waiting while it is his to press, else not done
export const cardState = ({ past = false, gone = false, live = false, going = false } = {}) => (past ? "passed" : gone ? "done" : going ? "going" : live ? "waiting" : "not-done");

// WHAT A PRESS DID, said on every pressed card (PassedCard, ReviewDecision): its failed or dismissed mark - the approved one is the act's own
// (reviewProposal.outcomeOf names it in the act's word)
export const notDone = (r) => (isFailed(r) ? { mark: "failed", label: "✗ Failed", line: viewOf(r).error, url: "" } : { mark: "dismissed", label: "✗ Dismissed", line: "Nothing was done.", url: "" });

// A HELD STEP'S STATE in its card (reviewProposal.heldCard): waiting, ran, failed or dismissed, with its error
export const stepState = (r) => { const v = viewOf(r);
  return ["pending", "pressed"].includes(v.state) ? "waiting" : ["approved", "handed"].includes(v.mark) ? "ran" : v.state === "failed" ? "failed" : "dismissed"; };

// WHERE EACH ROW OF A BULK CARD STANDS (bulkCard): done, failed (its error), left out, set aside as the chat moved on, or waiting.
// `run`: where the card's run stands; what it did with each row is on the row itself (`Went`: ok | left | why it did not go - taskuary/bulkcard.run)
export const running = (run) => ["running", "cancelling"].includes(run?.state);
export const rowState = (r, run) => {
  const v = viewOf(r), said = r.Went, open = ["pending", "pressed"].includes(v.state);
  if (["running", "queued", "released"].includes(v.execution)) return { working: true };
  if (v.execution === "unknown") return { failed: "Outcome unknown" };
  if (said === "ok" || ["approved", "handed"].includes(v.mark)) return { done: true };
  if (said === "left") return { left: true };
  // ...a send that did not go still waits on the card (bulkcard.summary): once the run is over, ticked for the next press, its error beside it
  if (said) return open && !running(run) ? { waiting: true, failed: said } : { failed: said };
  if (v.mark === "aside") return { aside: true };
  if (v.state === "failed") return { failed: v.error };
  return open ? { waiting: true } : { left: true };
};
export const handed = (r) => viewOf(r).state === "handed";

// a reply whose send failed (taskLifecycle)
export const sendFailed = (r) => viewOf(r).send === "failed";

// THE FAILURE A RELOAD READS (the agent walk, 2026-11-09): the review's own record of a send that did not go (store.finish_review_delivery:
// its delivery failed, the reason, the fix in the envelope) - and an ACT whose press failed and left it standing (store.review_act_failed).
// Not while an attempt is open or unconfirmed: that state has its own line (deliveryState)
export function savedSendFailure(review) {
  const v = viewOf(review), env = parse(review?.Deliver);
  if (v.state !== "pending" || !v.error || (v.doubt && (v.send || env?.delivery) !== "failed")) return null;
  const fix = (v.send || env?.delivery) === "failed" && env?.fix?.href ? env.fix : null;
  return { message: v.error, unknown: false, ...(fix ? { fix } : {}), saved: true };
}
// THE PLACE THAT FIXES A FAILED SEND (outbound.Fixable): from the answer just now, else from the envelope a reload reads
export function sendFix(review, failure) {
  if (failure?.fix?.href) return failure.fix;
  const env = parse(review?.Deliver);
  return (viewOf(review).send || env?.delivery) === "failed" && env?.fix?.href ? env.fix : null;
}
// An uncertain send keeps the exact attempted payload. Checking it is a different action from authorizing a new send, and a live claim never
// offers another one.
export function deliveryState(review) {
  const v = viewOf(review), saved = parse(review?.DeliveryEnvelope), envelope = parse(review?.Deliver);
  const state = v.send || envelope?.delivery || "";
  const active = v.state === "pressed" || state === "sending";
  const frozen = active || state === "unknown";
  // A status update can reach the card before the row containing the attempted message.
  // On retry the old row still carries the previous failed attempt.
  const previousFailed = (review?.DeliveryState || envelope.delivery) === "failed";
  const awaitingAttempt = active && state !== "unknown" &&
    (previousFailed || (!saved.envelope && saved.body == null && review?.FinalText == null));
  return { state, active, frozen, awaitingAttempt, canCheck: state === "unknown" && !active,
    body: frozen ? saved?.body ?? review?.FinalText ?? review?.DraftText ?? "" : null,
    envelope: frozen ? saved?.envelope || envelope || {} : null,
    label: active ? state === "unknown" ? "Checking delivery…" : label("approve", "busy") : label("approve", "check"),
    line: active ? "Delivery is in progress. The attempted text, recipients and attachments are kept unchanged while the provider responds."
      : state === "unknown" ? "The provider has not confirmed this attempt. Check delivery to look for the original reply. A missing receipt will not send it again. The attempted text, recipients and attachments stay unchanged." : "" };
}


// WHAT A CARD'S COPY PRESS TAKES (the owner, 2026-12-07: "every card if it's a sql query or email should have a copy emoji to copy text in corner"):
// its words as they stand on it - the body he may have edited, a query, a command, a post - each once, in its order; '' where it has none
// (a card of only facts or choices draws no copy press)
export const cardCopyText = (fields = []) => fields
  .filter((f) => !f.hide && !f.hidden && (!f.type || f.type === "change") && typeof f.value === "string" && f.value.trim())
  .map((f) => f.value).join(String.fromCharCode(10, 10));
