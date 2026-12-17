// WHAT HE TYPED INTO A CARD IS KEPT BY THE CARD'S REVIEW, NOT BY WHERE THE CARD IS DRAWN (the owner, 2026-11-26: "things on chat don't go
// away" - a card set down under a later turn is drawn anew there, and the words he had typed into a post were gone with the old one; 10-27:
// a look at another row lost an edited reply). One store for every card that takes his words - a reply's text, CC, BCC and subject, a
// post's words and picks, a change's boxes, his answers - the card drawn again, anywhere, reads its edit back.
// ...AND NOTHING BUT HIS OWN HAND TAKES IT BACK (the owner, 2026-11-26: "never even overwrite an edit of a text for any card"): an edit was
// held against the words it was made over, so a draft written again under it - the thread moved, the agent filed other words - dropped it,
// and the box, and his Send, went back to generated words. It is held by the review alone now, and kept on the server as he types
// (POST /api/reviews/{id}/held): there no draft is written over it, and it is read back after a reload, a restart or on another screen.
const edits = new Map(), heard = new Map(), known = new Set();
// One writer per review. A slow request must finish before a newer draft can reach the server.
const pending = new Map(), listeners = new Set();
const warn = (e) => { e.preventDefault(); e.returnValue = true; };
export const onSaveChange = (f) => { listeners.add(f); return () => listeners.delete(f); };
export const saveFailed = (id) => !!pending.get(id)?.failed;
const changed = () => listeners.forEach((f) => f());
const schedule = (id) => {
  if (!pending.size) globalThis.addEventListener?.("beforeunload", warn);
  const job = pending.get(id) || { version: 0 };
  pending.set(id, job);
  job.version++;
  clearTimeout(job.timer);
  job.timer = setTimeout(() => flushEdit(id), 400);
};
let save = null;
export const heldEdit = (id) => edits.get(id) || null;
// ...the edit the server kept for a card this page has not typed into (the review row's OwnerEdit), read once: his later taking it back
// here is never undone by a row read before that was saved
export const seedEdit = (id, stored) => {
  if (id == null || known.has(id)) return heldEdit(id);
  let e = stored;
  if (typeof e === "string") { try { e = JSON.parse(e); } catch { e = null; } }
  if (e && typeof e === "object" && Object.values(e).some((v) => v != null)) { known.add(id); edits.set(id, e); }
  return heldEdit(id);
};
// ...AND WHAT A CARD SHOWS OF HIS EDIT, live or greyed (locked rule 11; walk 27: a mail that greyed his reply drew the agent's words over the
// PS he had typed): every card reads it here, and a greyed one shows the words he left on it, not the ones it was filed with
export const cardEdit = (r) => seedEdit(r?.ReviewId, r?.OwnerEdit);
// his words on review `r`'s card where he has typed any - null for a card as filed. Every surface that sends a card reads it
export const hisText = (r) => seedEdit(r?.ReviewId, r?.OwnerEdit)?.text ?? null;
// ...`part`: the fields he changed ({text}, {cc}, {vals}, ...) - null takes one back; with none left, nothing is held. Every card drawn on the
// same review hears it (onHeld), so two cards of one draft read the same
export const holdEdit = (id, part) => {
  const e = { ...(edits.get(id) || {}), ...part };
  known.add(id);
  if (Object.values(e).every((v) => v == null)) edits.delete(id); else edits.set(id, e);
  if (save) schedule(id);
  heard.get(id)?.forEach((f) => f(id));
  heard.get(null)?.forEach((f) => f(id));
};
// A long conversation can contain hundreds of cards. Notify only copies of this draft.
export const onHeld = (f, id = null) => {
  const group = heard.get(id) || new Set();
  group.add(f);
  heard.set(id, group);
  return () => { group.delete(f); if (!group.size) heard.delete(id); };
};
// ...kept on the server a moment after he stops typing, and at once where something is about to read it there (flushEdit: his own Redraft)
export const keepEdits = (f) => { save = f; };
export const unsaved = (id) => pending.has(id);
// ...and before any press on it: one that carries no words of its own (the rail's, a list's one press) sends the ones kept there
export const SAVE_ERROR = "Draft not saved. Retry saving before continuing.";
export const MOVED_ERROR = "The draft changed while it was saving - press again to send it.";
// A press carries the words shown when it was pressed: an edit landing while it waited for the save is a new draft, pressed anew.
export const savedEdit = async (id, text) => {
  // holdEdit replaces the whole edit, including fields a press may leave for the server to read.
  const pressed = heldEdit(id);
  if (unsaved(id) && !(await flushEdit(id))) throw new Error(SAVE_ERROR);
  if (heldEdit(id) !== pressed) throw new Error(MOVED_ERROR);
  const now = heldEdit(id)?.text;
  if (text != null && now != null && now !== text) throw new Error(MOVED_ERROR);
};
// A row can change after its own save finishes while another row is still saving.
export const savedBatch = async (ids) => {
  const pressed = ids.map(heldEdit);
  await Promise.all(ids.map((id) => savedEdit(id)));
  if (ids.some((id, i) => heldEdit(id) !== pressed[i])) throw new Error(MOVED_ERROR);
};
export const flushEdit = (id) => {
  const job = pending.get(id);
  if (!job) return Promise.resolve(true);
  if (job.writing) return job.writing;
  job.writing = Promise.resolve().then(async () => {
    for (;;) {
      clearTimeout(job.timer);
      const version = job.version;
      try {
        const result = await save(id, heldEdit(id));
        if (result?.data?.ok === false) throw new Error(SAVE_ERROR);
      } catch {
        if (version !== job.version) continue;
        job.writing = null;
        job.failed = true;
        changed();
        return false;
      }
      if (version !== job.version) continue;
      pending.delete(id);
      if (!pending.size) globalThis.removeEventListener?.("beforeunload", warn);
      if (job.failed) changed();
      return true;
    }
  });
  return job.writing;
};
