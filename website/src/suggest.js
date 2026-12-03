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

// ...an unchanged box is never asked twice: the words last answered are drawn again from what came back
// `post(text, signal)` -> {chips, ms, why}; `show(chips, text)` draws them for that text ([] hides). `clock` for tests
export function suggester({ post, show, pause = PAUSE, clock = () => (typeof performance !== "undefined" ? performance.now() : Date.now()),
  timer = setTimeout, untimer = clearTimeout }) {
  let wait = null, flight = null, seq = 0, answered = null, quietUntil = 0, now = "";
  const cancel = () => { if (wait) untimer(wait); wait = null; if (flight) flight.abort(); flight = null; };
  return {
    typed(text) {
      now = String(text ?? "");
      cancel();
      if (answered && answered.text === now) { show(answered.chips, now); return; }     // back to the words already answered
      show([], now);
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
    get pending() { return !!(wait || flight); },
  };
}

// Keys on the box while chips show: Tab takes the first, Esc hides them. Enter is never held - it sends the box, as it always did - and the
// chips go with it, so nothing stands over what answers his send. `true` = the key was the chips' own
export function onChipKey(e, chips, take, hide) {
  if (e.nativeEvent?.isComposing) return false;
  if (e.key === "Enter" && !e.shiftKey) { hide(); return false; }         // ...chips on the way for these words too
  if (!chips.length) return false;
  if (e.key === "Tab" && !e.shiftKey && !e.altKey && !e.ctrlKey && !e.metaKey) { e.preventDefault(); take(chips[0]); return true; }
  if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); hide(); return true; }
  return false;
}
