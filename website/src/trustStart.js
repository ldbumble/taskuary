// THE AGENT IS STARTING UNDER HIS TRUST FROM THE PRESS (the owner, 2026-12-03: "You trusted the sender", then nothing for about five seconds, then
// "Agent · working"): as his typed line draws the turn it begins at once (chatStream.withMine), his Trust draws the turn it starts - until the
// chat's own read has one at work (server: chatlog.starting). The press is kept here (trustTask notes it); a turn that has ended never brings
// it back (`trustStarted` spends it).
export const TRUST_CHANGED = "tq-trust-pressed";
const pressed = new Map();                // tid -> when pressed (ms), while its start is on its way
const said = (tid) => { if (typeof window !== "undefined") window.dispatchEvent(new CustomEvent(TRUST_CHANGED, { detail: { tid: Number(tid) } })); };
export const trustPressedAt = (tid) => pressed.get(Number(tid)) || 0;
export const notePressed = (tid) => { pressed.set(Number(tid), Date.now()); said(tid); };
export const trustStarted = (tid) => { if (pressed.delete(Number(tid))) said(tid); };
// ...ONE ROAD FOR EVERY PRESS THAT STARTS ITS AGENT (a walk, 2026-12-05: his Send to agent on a promise drew its working dots only when the
// server's read came back): Trust and Send to agent alike - the turn stands from the press, let go where its answer says nothing started, or it failed
export const pressStarts = (tid, go) => {
  notePressed(tid);
  return go().then((o) => { if (!o?.started) trustStarted(tid); return o; }, (e) => { trustStarted(tid); throw e; });
};

// ...at work by the list's one fact (its `working`, taskstate's - the header's): never worked out again from its turns' rows
export const listAtWork = (list) => !!list?.working;
// ...and it is spent once the list has its own: at work, or a turn begun since the press that has ended already
export const startSeen = (list, at) => listAtWork(list) || (list?.items || []).some((x) => x.kind === "turn" && (x.started || 0) * 1000 >= at - 1000);
// ...AND NO HOLD IS DRAWN UNDER A TURN AT WORK (the owner's live task, 2026-12-08: "working" and its dots, and under them still "You have not
// trusted ... until you do"): the turn his press started - or a read's own at work - is the chat's foot; a hold that still stands is said once it ends
export const heldShown = (list) => (listAtWork(list) ? null : list?.hold || null);
// the chat's list with the turn his press started standing under it, while the list has none at work - the list's own takes its place
export const withPressedStart = (list, at) => {
  if (!at || !list || startSeen(list, at)) return list;
  return { ...list, working: true, items: [...(list.items || []), { id: `t:trust:${at}`, kind: "turn", state: "starting", mine: true, steps: [], text: "", cards: [], started: at / 1000 }] };
};
