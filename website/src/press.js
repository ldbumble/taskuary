// THE ONE PRESS (the spine audit, 2026-11-09). A review's verdict was posted from ten places, each with its own patience (none at all, one
// minute, two), its own reading of the answer and its own words when it failed. So an act's card that gave up after two minutes said "nothing
// was posted. Try again" while the server was still posting; a press answered in another window was an error on one card and nothing on the
// next; and six had no patience at all, so behind a stalled server their button spun for ever.
// One post, one patience, one reading of the answer - `kind`, which every card switches on. No React, so it runs under bare node.
import { DECIDE_TIMEOUT, timedOut } from "./sendState.js";
import { savedEdit } from "./heldEdits.js";
import { settle } from "./chatStore.js";

//   ok       it landed
//   partial  it landed, and what rode with it did not (a close-out went, its reply was refused): `why` says so
//   already  decided elsewhere - another window, the chat itself. Nothing failed; the card reads the review again
//   stale    the thread moved under a reply and nothing was sent: `why` is what arrived, and what is written for it is a new card
//   blanks   a blank the server found in the words
//   refused  not now - a close-out its repository's state refuses - with what fits instead (`data.offers`)
//   failed   it answered, and `why` is its reason
//   working  its act is running and the card's own row says so (`data.view`, `data.row`: the server answers a press whose act leaves the computer
//            as its row reads running) - what comes of it is that row, stored and pushed, and the card reads it. No answer in time (`data`
//            null) is this too: never "nothing was sent", the card reads its row again
//   error    the press never arrived, or the request itself was refused (`why`: the server's sentence, if it sent one; `thrown`: the error)
export const outcomeOf = (data, e = null) => e
  ? { kind: timedOut(e) ? "working" : "error", data: null, why: timedOut(e) ? "" : String(e?.response?.data?.detail || ""), thrown: e }
  : { kind: data?.working ? "working" : data?.already ? "already" : data?.stale ? "stale" : data?.blanks?.length ? "blanks" : data?.refused ? "refused"
      : !data?.ok ? "failed" : data.send_error ? "partial" : "ok", data: data || null, why: String(data?.send_error || "") };

// ...AND ITS ANSWER IS ITS CARD'S ROW (server decide `row`): settled in the page's one copy of the chat as it lands (chatStore.settle) - `settled`
// says the copy now reads it, so the card shows what came of the press from the answer alone and its caller reads nothing again (design gap 2)
const post = async (api, url, body, wait) => {
  // ...this page reads its cards' rows as they change, and says so: a press whose act runs on is answered with its row, running (server decide)
  try { const { data } = await api.post(url, body, { timeout: DECIDE_TIMEOUT * Math.max(1, wait), headers: { Prefer: "respond-async" } }); return { ...outcomeOf(data), settled: settle(data?.row) }; }
  catch (e) { return outcomeOf(null, e); } };
// `wait`: how many times the one patience this press is given - an act that runs something takes longer than a reply handed to its provider
// ...what he typed into the card is on the server before its press is (heldEdits.js): a press with no words of its own sends his
export const copyText = async (text, clipboard = navigator.clipboard) => {
  await clipboard.writeText(text);
};

export const copyDraft = async (channel, text, decide, clipboard) => {
  await copyText(text, clipboard);
  if (channel === "teams") await decide("copy");
};

export const press = async (api, rid, body, wait = 1) => {
  try { await savedEdit(rid, body?.final_text); }
  catch (e) { return { kind: "error", data: null, why: e.message, thrown: e }; }
  return post(api, `/api/reviews/${rid}/decide`, { final_text: null, note: null, ...body }, wait);
};
// ...and a turn's held steps, approved or dismissed together: the same decide door, the rest of the card's steps with it (`steps`) - it stops at
// the first that fails, and `why` is that step's
export const pressSteps = async (api, ids, verb, more = {}) => { const o = await press(api, ids[0], { verb, steps: ids, ...more }, ids.length);
  return o.data?.failed ? { ...o, kind: "failed", why: String(o.data.failed.error || "") } : o; };

export const landed = (o) => o.kind === "ok" || o.kind === "partial";
// ...AND AN ANSWERED PRESS IS OVER (the owner's live app, 2026-11-19: a held step ran and its decide answered, and the bar's Approve read
// "running…" until a re-read minutes behind took the bar away): what it did - a press decided elsewhere did it too - or why it did not
export const afterPress = (o, verb) => (landed(o) || o.kind === "already" ? { busy: "", done: verb, err: "" } : { busy: "", done: "", err: failLine(o) });
// ...a yes the server says went: decided (approved, edited, sent) or with its delivery's receipt - what a page may move on from (design round 5, I2)
export const landedSend = (data) => !!data?.ok && !data.send_error && (["approved", "edited", "sent"].includes(data.status) || !!data.sent || data.delivery === "sent");
// what a card says under a press that did not land: the server's reason, else that nothing was `done` ("sent", "posted", "run") - and never
// that while it is going, or may be (verdicts' claim: a second press of a running act or send does nothing)
// ..."STILL GOING" ONLY WHERE ITS STORED CLAIM SAYS SO (gap-review-3, finding 6): the row the server answered with reads it running (its view
// `pressed`); no answer in time is no fact about the act - said as what it is, never as a timer's guess that it runs
export const STILL = "Still going - what comes of it shows on its card. Nothing runs twice.";
export const NO_ANSWER = "No answer yet - what came of it shows on its card. Nothing runs twice.";
export const runs = (o) => o?.data?.view?.state === "pressed";
export const failLine = (o, done = "done") => o.kind === "working" ? (runs(o) ? STILL : NO_ANSWER) : o.why || `It didn't go through - nothing was ${done}. Try again.`;
// ...the line under a card whose press was answered: "" where the row says it - it landed, it runs, it was decided elsewhere
export const whyNot = (o, done) => landed(o) || runs(o) || o.kind === "already" ? "" : failLine(o, done);
// ...for a road that reports what is thrown itself (the game's play, the walk's card): the answer, or the line as an error. A press that
// never arrived throws what the request threw - its reader knows the demo's refusal and a fix the server offered
export const sure = (o, done) => { if (o.kind === "error") throw o.thrown; if (o.kind !== "ok") throw new Error(failLine(o, done)); return o.data; };
