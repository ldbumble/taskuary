// A PRESS ON A KEPT COPY IS HELD, NEVER LOST (the owner's live app, 2026-12-03: a task closed, a sender he had not trusted wrote on its thread and
// reopened it, and thirty presses of the row's "Trust <them>" sent nothing). A revisit draws the task's last read - a kept copy, seen and never
// pressed (the owner, 2026-11-20) - until the fresh read lands, and on a big home that read took 7-18 s: every button stood lit and took no
// press, with nothing said. Now the press is taken and waits: once the fresh read has replaced the copy it runs on what the fresh read drew -
// the same move of the same task - and never on a card, whose words he has not seen yet (a card changed after it was shown does not run).
// `el`: what the press landed on, as { verb (data-tq-verb), text, card (its review card's id, if inside one), now (a press that acts on the task as
// it stands on the server - trustTask.TRUST_PRESS, the row's Trust), disabled }.
// ...AND NONE IS SWALLOWED (the owner's live app, 2026-12-03, again: Trust pressed on a held task and nothing reached the server): only a press
// held back here is one this page replays, so only that kind is held - a card's press goes through to its card (the server refuses one changed
// since it was shown, and the card says so), a press that acts on the task as the server has it goes through as it is
export const holds = (el) => !!el && !el.disabled && !el.card && !el.now;
export const keptKey = (el, tid) => (holds(el) ? { tid, verb: el.verb || "", text: String(el.text || "").trim() } : null);
// ...and on the fresh read, the one button it presses: the same task's same move, lit - by its verb where the button names one, else its words
export const keptAgain = (key, tid, els) => (!key || key.tid !== tid ? null
  : els.find((e) => !e.disabled && !e.card && (key.verb ? e.verb === key.verb : String(e.text || "").trim() === key.text)) || null);
