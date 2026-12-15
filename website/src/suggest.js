// WHAT HE CAN PICK AS HE TYPES (the owner, 2026-12-03: "it's not just suggesting next word but also action cards, like email something ...
// where you can select action or people while typing"): one controller behind every prompt box (AgentSummary.OneBox, SuggestChips).
// TYPING NEVER WAITS ON IT (the owner, 2026-12-04: "the typing is now slowed down since it's calculating for prompt completion. Don't like
// it." - "Prompt completion only on pause.."): a keystroke only re-arms a timer. At his pause (PAUSE ms) POST /api/suggest is asked once, in
// the decision model's order (suggest.py (b); its plain order where there is none) - never a request while he types. Typing again cancels it;
// only the answer for the box as it stands now is ever drawn. Nothing here writes his words: an answer draws the list, never the box.
// A pick is a TOKEN in his words - one unit - and nothing here sends, writes or runs: Enter sends his line, and the tokens in it
// go with it as {kind, id, label} for the server to read again (suggest.facts).
export const PAUSE = 250;
export const TARGET_MS = 300;        // a list within this of a pause feels live
const QUIET_MS = 60000;             // the server said off: nothing is asked for a minute
export const KIND_WORDS = { action: "Act", person: "Person", system: "Connection", object: "In it", task: "Task", file: "File", note: "Hub note",
  skill: "Skill", routine: "Routine" };
// ...a thing that carries its own word by it - a system's object ('Table', 'Project', 'Repo', 'Folder'), a routine's kind ('Report',
// 'Dashboard') - every other kind by its kind
export const kindWord = (c) => (c?.word ? c.word[0].toUpperCase() + c.word.slice(1) : KIND_WORDS[c?.kind] || c?.kind);

// ...each answer's time, kept for the walk and the bench: `ms` change-to-list in the page, `server` the server's own
export const timings = [];
const keep = (t) => { timings.push(t); if (timings.length > 200) timings.shift(); if (typeof window !== "undefined") window.__tqSuggest = timings; };
export function pct(xs, p) { const s = [...xs].sort((a, b) => a - b); return s.length ? s[Math.min(s.length - 1, Math.floor((p / 100) * s.length))] : 0; }

// ---- tokens: a thing he picked, one unit in his words ---------------------------------------------------------------------------
// A token is {start, end, kind, id, label}: his text between start and end is its label, drawn as a chip behind his words (TokenLayer).

// Where a chip's words stand in the box now: its span where it still holds what it matched, else the nearest such words before the caret
export function locate(chip, text, caret = text.length) {
  const [s, e] = Array.isArray(chip?.span) ? chip.span : [];
  const m = String(chip?.match ?? "");
  if (Number.isInteger(s) && Number.isInteger(e) && text.slice(s, e) === m) return [s, e];
  if (!m) return Number.isInteger(e) && e <= text.length ? [e, e] : null;      // ...found by meaning only: his words stay, the token after them
  const at = text.lastIndexOf(m, Math.max(0, caret - m.length));
  return at >= 0 ? [at, at + m.length] : null;
}

// WHAT STILL FITS AS HE TYPES ON (the owner, 2026-12-07: "if you continue typing it should stop showing the completion if it doesn't fit anymore
// like normal completion. It feels janky"): the list asked at his last pause stands only where each row still completes his words - what he typed
// from where its words start is the start of a word of its label (as the server matched it, suggest._fit: 'tea' -> Microsoft Teams, never
// mid-word), or still exactly the words it matched. A row found by meaning has no words to fit; one an earlier word found goes at his next word.
export function fits(chip, text, caret = text.length) {
  const m = String(chip?.match ?? "");
  if (!m) return chip?.kind !== "object" || chip.span?.[0] === caret;
  const at = locate(chip, text, caret);
  if (!at) return false;
  const typed = text.slice(at[0], Math.max(at[1], caret)).toLowerCase(), label = String(chip.label ?? "").toLowerCase();
  if (chip.word === "table") return label.includes(typed);
  return typed === m.toLowerCase() || [...label.matchAll(/(?:^|[^a-z0-9])(?=[a-z0-9])/g)].some((x) => label.startsWith(typed, x.index + x[0].length));
}
export const standing = (chips, text, caret) => (String(text ?? "").trim() ? chips.filter((c) => fits(c, text, caret)) : []);

// The box once a chip is picked: a thing swaps the words it matched for its label - a token, a space after it - and the tokens after it move.
// -> {text, toks, caret} or null where its words are no longer there
export function pick(text, toks, chip, caret = text.length) {
  if (!chip) return null;
  const at = locate(chip, text, caret);
  if (!at) return null;
  const [s, e] = at, label = String(chip.label ?? ""), tail = text.slice(e), sep = /^\s/.test(tail) ? "" : " ";
  const pre = s === e && s > 0 && !/\s$/.test(text.slice(0, s)) ? " " : "";       // ...a token put after his word stands apart from it
  const now = text.slice(0, s) + pre + label + sep + tail, d = now.length - text.length;
  const kept = (toks || []).filter((t) => t.end <= s || t.start >= e).map((t) => (t.start >= e ? { ...t, start: t.start + d, end: t.end + d } : t));
  const tok = { start: s + pre.length, end: s + pre.length + label.length, kind: chip.kind, id: chip.id, label };
  // ...the caret where he left it - after the words he typed since (a thing picked for an earlier word), else just past the token
  return { text: now, toks: [...kept, tok].sort((a, b) => a.start - b.start), caret: caret > e ? caret + d : tok.end + 1 };
}

// The tokens after an edit of the box (`old` -> `now`) made by his typing: the ones before the edit stay, the ones after it move, one the edit
// touched is words again - and any whose words are no longer exactly its label goes
const NONE = Object.freeze([]);
export function reconcile(toks, old, now) {
  if (!toks?.length) return NONE;                 // ...the same empty list every time: nothing behind his words redraws for it
  if (old === now) return toks;
  let p = 0; while (p < old.length && p < now.length && old[p] === now[p]) p++;
  let q = 0; while (q < old.length - p && q < now.length - p && old[old.length - 1 - q] === now[now.length - 1 - q]) q++;
  const oe = old.length - q, d = now.length - old.length;
  return toks.flatMap((t) => (t.end <= p ? [t] : t.start >= oe ? [{ ...t, start: t.start + d, end: t.end + d }] : []))
    .filter((t) => now.slice(t.start, t.end) === t.label);
}

// BACKSPACE AND DELETE TAKE A TOKEN WHOLE: at its end (Backspace) or its start (Delete), inside it, or a selection that reaches into it - the
// whole token goes with what was selected. -> {text, toks, caret} or null where no token is touched (the box's own key)
export function cut(key, text, toks, s, e = s) {
  if ((key !== "Backspace" && key !== "Delete") || !toks?.length) return null;
  let a = s, b = e;
  if (a === b) {
    const t = toks.find((t) => (key === "Backspace" ? t.end === a : t.start === a)) || toks.find((t) => t.start < a && a < t.end);
    if (!t) return null;
    a = t.start; b = t.end;
  } else {
    for (const t of toks) if (t.start < b && t.end > a) { a = Math.min(a, t.start); b = Math.max(b, t.end); }
    if (a === s && b === e) return null;
  }
  const d = b - a;
  return { text: text.slice(0, a) + text.slice(b), caret: a,
    toks: toks.filter((t) => t.end <= a || t.start >= b).map((t) => (t.start >= b ? { ...t, start: t.start - d, end: t.end - d } : t)) };
}

// What his line carries when it is sent: each token as the server reads it again (suggest.facts) - never an address the page made up
export const picked = (toks) => (toks || []).map(({ kind, id, label }) => ({ kind, id, label }));
// ...and where they stand, so the server never matches their words again
export const skipOf = (toks) => (toks || []).map((t) => [t.start, t.end]);

// The box in pieces for the layer behind it: words, tokens, and a mark where the caret is (its place on screen places the list)
export function segments(text, toks, caret = null) {
  const pieces = []; let at = 0;
  for (const tk of [...(toks || [])].sort((a, b) => a.start - b.start)) {
    if (tk.start < at || tk.end > text.length) continue;
    if (tk.start > at) pieces.push({ t: text.slice(at, tk.start), at });
    pieces.push({ t: text.slice(tk.start, tk.end), tok: tk, at: tk.start }); at = tk.end;
  }
  if (at < text.length) pieces.push({ t: text.slice(at), at });
  if (caret == null) return pieces.map(({ at: _a, ...p }) => p);
  const out = []; let put = false;
  for (const p of pieces) {
    const end = p.at + p.t.length;
    if (!put && caret <= p.at) { out.push({ caret: true }); put = true; }
    if (!put && !p.tok && caret < end) { out.push({ t: p.t.slice(0, caret - p.at) }, { caret: true }, { t: p.t.slice(caret - p.at) }); put = true; continue; }
    out.push(p.tok ? { t: p.t, tok: p.tok } : { t: p.t });
    if (!put && p.tok && caret < end) { out.push({ caret: true }); put = true; }     // ...inside a token: at its end
  }
  if (!put) out.push({ caret: true });
  return out;
}

// '@' or '/' starting a word before the caret: he is picking a person or an act on purpose - Enter takes the one lit, as Tab does
export const TRIGGER = /(?:^|\s)[@/][^\s@/]*(?: [^\s@/]+){0,2}$/;
export const picking = (text, caret = text.length) => TRIGGER.test(String(text ?? "").slice(0, caret));

// WHERE THE LIST STANDS: under the caret where the box is in the window's top half, over it in the bottom half (a chat's box at the foot) -
// beside his caret, inside the window. `caret`: the caret's rect, `box`: the box's
// THE LAYER BEHIND HIS WORDS IS LAID OVER THE BOX AGAIN ONCE A LINE OF HIS (SuggestChips.TokenLayer; walk 11: a long line crashed the page,
// "Maximum update depth exceeded" - each correction a render, the box moving again under it): `held` keeps the line last corrected
export const relayOnce = (held, text, box, layer) => {
  if (!(Math.abs(box.top - layer.top) > 0.5 || Math.abs(box.left - layer.left) > 0.5) || held.current === text) return false;
  held.current = text; return true;
};

export function placeList(caret, box, winH, winW, width = 360, gap = 6) {
  const below = box.top + (box.bottom - box.top) / 2 < winH / 2;
  const left = Math.max(8, Math.min(Math.round(caret.left) - 14, winW - width - 8));
  return { left, width: Math.min(width, winW - 16), ...(below ? { top: Math.round(caret.bottom) + gap } : { bottom: Math.round(winH - caret.top) + gap }) };
}

// ---- the asks ---------------------------------------------------------------------------------------------------------------
// `post(body, signal)` -> {chips, ms, ranker, why}; `show(chips, key, ranked)` draws them for the box `key` ([] hides). `clock` for tests.
export const boxKey = (text, caret) => `${caret}\u0000${text}`;
export function suggester({ post, show, pause = PAUSE, clock = () => (typeof performance !== "undefined" ? performance.now() : Date.now()),
  timer = setTimeout, untimer = clearTimeout }) {
  let wait = null, flights = [], seq = 0, quietUntil = 0, went = null, ranked = {}, armed = null;
  const cancel = () => { if (wait) untimer(wait); wait = null; armed = null; flights.forEach((c) => c.abort()); flights = []; };
  const ask = (mine, body, k, at) => {
    const ctrl = typeof AbortController !== "undefined" ? new AbortController() : { abort() {}, signal: null };
    flights.push(ctrl);
    Promise.resolve(post(body, ctrl.signal)).then((r) => {
      flights = flights.filter((c) => c !== ctrl);
      if (mine !== seq) return;                                   // he typed on: this answer is nobody's
      if (String(r?.why || "").startsWith("off")) quietUntil = clock() + QUIET_MS;
      if (!body.rank && ranked[k]) return;                         // ...a plain answer never overwrites the decision model's order for the same box
      if (body.rank) ranked = { [k]: true };
      const chips = Array.isArray(r?.chips) ? r.chips.filter((c) => c && c.kind && c.label) : [];
      keep({ ms: Math.round(clock() - at), server: r?.ms ?? null, ranker: r?.ranker || "", rank: !!body.rank, n: chips.length });
      show(chips, k, !!body.rank);
      // A cold catalogue may finish after the pause. Cancel with the same box sequence.
      if (r?.loading && mine === seq && clock() - at < 30000) {
        wait = timer(() => { wait = null; if (mine === seq) ask(mine, body, k, at); }, 600);
      }
    }, () => { flights = flights.filter((c) => c !== ctrl); });     // ...an ask that failed leaves what stands
  };
  return {
    // `more`: {picked, skip} - the tokens already in the box
    typed(text, caret = String(text ?? "").length, more = {}) {
      const t = String(text ?? ""), k = boxKey(t, caret);
      if (armed === k) return;                                     // ...the same box asked again (a keyup after its change): the timers stand
      cancel(); const mine = ++seq;
      if (!t.trim() || t === went) { show([], k, false); return; }  // ...the words he sent, even put back by a start that was refused: until he types
      went = null;
      if (clock() < quietUntil) return;
      armed = k;
      const at = clock(), body = { text: t, caret, ...more };
      // ...nothing while he types (the owner, 2026-12-04: "Typing should never be slow.. Prompt completion only on pause.."): one ask, at his pause
      wait = timer(() => { wait = null; if (mine === seq) ask(mine, { ...body, rank: true }, k, at); }, pause);
    },
    cancel,
    // ...he sent these words: the list goes, and nothing is drawn or asked for them again until the box holds other words
    sent(text) { cancel(); seq++; went = String(text ?? ""); show([], boxKey(went, went.length), false); },
    get pending() { return !!(wait || flights.length); },
  };
}

// Keys on the box while the list shows: arrows move the lit row, Tab takes it, Esc hides the list. Enter sends the box, as it always did,
// and the list goes with it - except while he is picking on purpose ('@' or '/'), where Enter takes the lit row as Tab does.
// `true` = the key was the list's own
export function onListKey(e, list, { active = 0, move, take, hide, sent, trigger = false }) {
  if (e.nativeEvent?.isComposing) return false;
  const plain = !e.shiftKey && !e.altKey && !e.ctrlKey && !e.metaKey;
  if (e.key === "Enter" && !e.shiftKey) {
    if (trigger && list.length && plain) { e.preventDefault(); e.stopPropagation(); take(list[active] || list[0]); return true; }
    sent(); return false;
  }
  if (!list.length) return false;
  if ((e.key === "ArrowDown" || e.key === "ArrowUp") && plain) { e.preventDefault(); move(e.key === "ArrowDown" ? 1 : -1); return true; }
  if (e.key === "Tab" && plain) { e.preventDefault(); take(list[active] || list[0]); return true; }
  if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); hide(); return true; }
  return false;
}
