// WHAT IS TYPED AND NOT SENT STAYS IN ITS TASK'S BOX (the owner, 2026-11-10: "Back on the task, text kept"): a reload, a restart of the app
// or the chat pane drawn afresh emptied the box under a half-written line. Kept per task, in this browser only - the words were never sent,
// so they are nobody's but the page's. A browser that keeps nothing (private mode, storage blocked) keeps them in the box alone, as before.
const boxes = new Map();     // the composer that stands on each task now
const key = (id) => `tq-unsent:${id}`;
export const unsent = (id, store = globalThis.localStorage) => { try { return (id && store?.getItem(key(id))) || ""; } catch { return ""; } };
export const keepUnsent = (id, text, store = globalThis.localStorage) => {
  try { if (!id) return; if (String(text || "").trim()) store?.setItem(key(id), text); else store?.removeItem(key(id)); } catch { /* the box still has them */ }
};
// ...a COMPOSER that stays while its task changes under it (the Assistant's walk moves from one task to the next in the same pane): its box
// shows the new task's own words - never the last task's, which were then kept as the new one's draft too. `c`: assistant-ui's composer
// ({ getState, setText, subscribe }), `was`: a ref of the task the box last held. Returns the unsubscribe
export const holdUnsent = (c, id, was, store = globalThis.localStorage) => {
  if (was.current !== id) { was.current = id; c.setText(unsent(id, store)); }
  else if (!c.getState().text && unsent(id, store)) c.setText(unsent(id, store));     // ...put back into an empty box only
  boxes.set(id, c);
  const off = c.subscribe(() => keepUnsent(id, c.getState().text, store));
  return () => { off(); if (boxes.get(id) === c) boxes.delete(id); };
};
// A LINE ON ITS WAY, WHOLE - whom it is for, its words, its files - kept before it is posted and until what came of it is on record, so a reload or an
// answer that never came back loses none of it: it is asked about again by the name it had, in whichever tab, and the server holds one
// ...each under a key of its own, so two tabs never write over each other's. -> was it kept?
const SENDING = "tq-sending:";
export const sending = (store = globalThis.localStorage) => { try {
  return Object.fromEntries(Array.from({ length: store?.length || 0 }, (_, i) => store.key(i)).filter((k) => k?.startsWith(SENDING)).map((k) => [k.slice(SENDING.length), JSON.parse(store.getItem(k))]).filter(([, l]) => l)); } catch { return {}; } };
export const keepSending = (id, line, store = globalThis.localStorage) => { try { if (!store) return false; if (line) store.setItem(SENDING + id, JSON.stringify(line)); else store.removeItem(SENDING + id); return true; } catch { return false; } };
// ...and a line that never went comes back to its task's box, over what he has typed there since - on his screen, or kept for when he opens it
export const putBack = (id, line, store = globalThis.localStorage) => {
  const c = boxes.get(id), text = [line, c ? c.getState().text : unsent(id, store)].filter(Boolean).join("\n");
  if (c) c.setText(text); else keepUnsent(id, text, store);
};
