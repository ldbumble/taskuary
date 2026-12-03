// SUGGESTIONS AS HE TYPES (the owner, 2026-12-03: "try intent-1 ... you can try it with our own ai and see if it feels quick enough"):
// one controller behind every prompt box (AgentSummary.OneBox). After a pause in his typing (PAUSE ms) the box's words go to
// POST /api/suggest once; typing again cancels the wait and the call in flight, and only the answer for the words now in the box is
// ever drawn. An empty, too-short or unchanged box asks nothing. A chip only edits his words - nothing here sends or runs anything:
// Enter sends exactly what is in the box (locked rule 12).
export const PAUSE = 120;
export const MIN_CHARS = 3;
export const TARGET_MS = 300;        // chips within this of a pause feel live (Intent-1's own aim is 200-300 ms)
const QUIET_MS = 60000;             // the server said off / no AI: nothing is asked for a minute

// ...each answer's time, kept for the walk and Settings: `ms` keystroke-pause-to-chips in the page, `server` the server's own
export const timings = [];
const keep = (t) => { timings.push(t); if (timings.length > 200) timings.shift(); if (typeof window !== "undefined") window.__tqSuggest = timings; };

export function pct(xs, p) { const s = [...xs].sort((a, b) => a - b); return s.length ? s[Math.min(s.length - 1, Math.floor((p / 100) * s.length))] : 0; }

// The box once a chip is taken: the server's `insert`, which is his words and the chip's (suggest.joined)
export const taken = (chip) => String(chip?.insert ?? "");
// ...and the chips a take leaves standing: each one's own words after the old box, now after the new one (`box` -> `now`). One whose insert is
// not the old box plus its words goes - it could not say what its press would make
export const rebase = (chips, took, box, now) => {
  const base = String(box ?? "").trimEnd();
  return (chips || []).filter((c) => c !== took && c && String(c.insert ?? "").startsWith(base))
    .map((c) => ({ ...c, insert: String(now ?? "") + String(c.insert).slice(base.length) }));
};

// WHERE THE CHIPS STAND (SuggestChips): toward the larger side of the window - under a box in its top half, over one in its bottom half - and
// clear of the box's card: where the box sits in a bordered card that is less than half the window (New's), past that card's edge, never
// through it. A card as tall as the page (a chat's column) is not one to clear: they stand by the box. `box`, `card`: rects; `card` may be null
export function placeChips(box, card, winH, gap = 6) {
  const below = box.top + (box.bottom - box.top) / 2 < winH / 2;
  const edge = card && card.bottom - card.top < winH / 2 ? card : box;
  return { left: box.left + 8, width: Math.max(0, box.width - 16), ...(below ? { top: edge.bottom + gap } : { bottom: winH - edge.top + gap }) };
}

// ...an unchanged box is never asked twice: the words last answered are drawn again from what came back
// `post(text, signal)` -> {chips, ms, why}; `show(chips, text)` draws them for that text ([] hides). `clock` for tests
export function suggester({ post, show, pause = PAUSE, clock = () => (typeof performance !== "undefined" ? performance.now() : Date.now()),
  timer = setTimeout, untimer = clearTimeout }) {
  let wait = null, flight = null, seq = 0, answered = null, quietUntil = 0, now = "", went = null;
  const cancel = () => { if (wait) untimer(wait); wait = null; if (flight) flight.abort(); flight = null; };
  return {
    // ...no empty set is drawn for new words while their answer comes: the view shows chips only for the words now in the box, so the
    // ones a take left standing stay until this answer replaces them (or, empty, takes them away) - no blank beat between
    typed(text) {
      now = String(text ?? "");
      cancel();
      if (!now.trim() || now === went) return;            // ...the words he sent, even put back by a start that was refused: until he types
      went = null;
      if (answered && answered.text === now) { show(answered.chips, now); return; }     // back to the words already answered
      if (now.trim().length < MIN_CHARS || clock() < quietUntil) return;
      const at = clock();
      wait = timer(() => {
        wait = null;
        const mine = ++seq, words = now, ctrl = typeof AbortController !== "undefined" ? new AbortController() : { abort() {}, signal: null };
        flight = ctrl;
        Promise.resolve(post(words, ctrl.signal)).then((r) => {
          if (mine !== seq || words !== now) return;              // a newer request, or he typed on: this answer is nobody's
          flight = null;
          if (/^(off|no AI)/.test(String(r?.why || ""))) quietUntil = clock() + QUIET_MS;
          const chips = Array.isArray(r?.chips) ? r.chips.filter((c) => c && c.text && typeof c.insert === "string") : [];
          answered = { text: words, chips };
          keep({ ms: Math.round(clock() - at), server: r?.ms ?? null, engine: r?.engine || "", n: chips.length });
          show(chips, words);
        }, () => { if (mine === seq) flight = null; });
      }, pause);
    },
    cancel,
    // ...he sent these words: their chips go, and nothing is drawn or asked for them again until the box holds other words
    sent(text) { cancel(); went = String(text ?? ""); show([], went); },
    get pending() { return !!(wait || flight); },
  };
}

// Keys on the box while chips show: Tab takes the first, Esc hides them. Enter is never held - it sends the box, as it always did - and the
// chips go with it, so nothing stands over what answers his send. `true` = the key was the chips' own
// `sent` (default `hide`): what Enter does to them - the box goes, so they go and stay gone for those words (suggester.sent)
export function onChipKey(e, chips, take, hide, sent = hide) {
  if (e.nativeEvent?.isComposing) return false;
  if (e.key === "Enter" && !e.shiftKey) { sent(); return false; }         // ...chips on the way for these words too
  if (!chips.length) return false;
  if (e.key === "Tab" && !e.shiftKey && !e.altKey && !e.ctrlKey && !e.metaKey) { e.preventDefault(); take(chips[0]); return true; }
  if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); hide(); return true; }
  return false;
}
