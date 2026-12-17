// WHAT HE CAN PICK, BY EVERY PROMPT BOX (suggest.js): a list under his caret of things from his world - acts his connections take,
// people with their addresses, his tasks, files, notes - drawn over the page, never in the flow, so the
// box and the chat never move for it. No spinner: the list comes, or nothing does; while new words are asked for, what stands stays.
// A pick is a TOKEN: its words drawn as a chip behind the box's own text (TokenLayer), one unit - Backspace takes it whole. Nothing here
// sends or writes: Enter sends the box, and its tokens go with the line as `picks.list` for the door that sends it.
import React, { useCallback, useDeferredValue, useEffect, useLayoutEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { createPortal } from "react-dom";
import api from "./api.js";
import { cut, kindWord, onListKey, pick, picked, picking, placeList, reconcile, relayOnce, segments, skipOf, standing, suggester } from "./suggest.js";

// The tokens a box's line carries, for the door that sends it: `list` is what is in the box now ({kind, id, label}), read at the send
export function usePicks() { return useRef({ list: [] }).current; }

const boxOf = (mark) => mark?.parentElement || null;
const fieldOf = (mark) => boxOf(mark)?.querySelector("textarea") || null;
// The chat stays mounted behind Game, Board and other pages. Its list lives on
// document.body, so it must check the actual editor before it can appear.
const focused = (mark) => !!mark && fieldOf(mark) === document.activeElement;
const setCaret = (mark, at, then) => requestAnimationFrame(() => { const el = fieldOf(mark); if (el && document.activeElement === el) el.setSelectionRange(at, at); then?.(); });

// WHAT IS ASKED AND SHOWN LIVES BESIDE THE BOX, NEVER IN IT (the owner, 2026-12-04: "the typing is now slowed down since it's calculating
// for prompt completion"): the list, the row lit and where it stands are a small store only the list subscribes to - an answer, an arrow or
// a caret moved redraws the list alone, never the box his words are in, and never writes those words
export const store = (init) => {
  let v = init; const subs = new Set();
  return { get: () => v, sub: (f) => { subs.add(f); return () => subs.delete(f); },
    set: (f) => { const n = typeof f === "function" ? f(v) : f; if (n !== v) { v = n; subs.forEach((x) => x()); } } };
};
// HIS WORDS LIVE IN THE BOX, NOT IN WHAT HOLDS IT (the owner, 2026-12-07: "Typing should never ever be slow"): a prompt box's words are a store
// ({get, set, sub}) its holder makes once and reads at the press - his key redraws his words alone, never the chat, the sheet or the item around
// it. `useWordsOf(w, f)`: what a holder draws from them (f of the words - a primitive or a kept object), redrawn only when that changes
export function useWords(init = "") { return useState(() => store(String(init ?? "")))[0]; }
const NO_WORDS = store("");
export const useWordsOf = (w, f = (t) => t) => { const read = () => f((w || NO_WORDS).get()); return useSyncExternalStore((w || NO_WORDS).sub, read, read); };
const EMPTY = { chips: [], key: "", active: 0 };
const idle = (f) => { const w = typeof window !== "undefined" ? window : {};
  if (typeof w.requestIdleCallback === "function") { const id = w.requestIdleCallback(f, { timeout: 120 }); return () => w.cancelIdleCallback(id); }
  const id = setTimeout(f, 30); return () => clearTimeout(id); };
const caretIn = (key) => { const n = parseInt(String(key), 10); return Number.isFinite(n) ? n : null; };

// `words`: the box's words (useWords); `on`: things are offered (off: the box is only a box); `where`: 'new' | 'task' | 'box'; `taskId` for a
// task's box; `picks` (usePicks): the door carries tokens - without it only words are offered, since nothing would tell the agent what a token was
// HIS KEY NEVER REDRAWS THE BOX AROUND HIS WORDS (the owner, 2026-12-07: "Typing should never ever be slow"): what this hands the box is made
// once and reads his words as they stand when it is called; only the list beside them (SuggestChips) follows them as he types
export function useSuggest(words, { on = false, where = "box", taskId = null, picks = null } = {}) {
  const ctx = useRef({}); ctx.current = { where, taskId, things: on && !!picks, put: on && words ? words.set : null, picks, words };
  const st = useMemo(() => store(EMPTY), []);
  const sg = useMemo(() => {
    const mark = { current: null };
    // ...his tokens follow his words: an edit before one moves it, an edit into one makes it words again (suggest.reconcile)
    let tk = { text: "", toks: [] };
    const now = () => {
      const c = ctx.current, t = String(c.words?.get() ?? "");
      if (tk.text !== t) tk = { text: t, toks: reconcile(tk.toks, tk.text, t) };
      if (c.picks) c.picks.list = picked(tk.toks);
      return tk;
    };
    const s = suggester({
      post: (body, signal) => api.post("/api/suggest", { ...body, where: ctx.current.where, task_id: ctx.current.taskId }, { signal }).then((r) => r.data),
      show: (chips, key) => st.set((was) => {
        const keep = ctx.current.things && focused(mark.current) ? chips : [];
        return !keep.length && !was.chips.length ? was : { chips: keep, key, active: 0 };
      }),
    });
    // ...where his caret is, read off the box as it stands - never a place kept from before his last key (a stale one asked for 'email e' as
    // if the caret still followed the space, and the list blinked off for a frame - the intent-box recording)
    const caretNow = () => { const el = fieldOf(mark.current), v = now().text; return el && el.value === v ? Math.min(el.selectionStart ?? v.length, v.length) : v.length; };
    const ask = () => { const { text, toks } = now(), c = ctx.current; if (!c.put || !focused(mark.current)) return; s.typed(text, caretNow(), c.picks ? { picked: picked(toks), skip: skipOf(toks) } : {}); };
    // ...a caret moved by a key or a click asks for what is under it - the same quiet timer, no redraw of the box
    const onCaret = (e) => { if (e.target === fieldOf(mark.current)) ask(); };
    // ...the list that stands: the answer for this box, or the one before it while this one is asked for - never a blank beat between keys
    const listNow = () => standing(st.get().chips, now().text, caretNow());
    const take = (c) => {
      const { text, toks } = now(), set = ctx.current.put, got = pick(text, toks, c, caretNow());
      if (!got || !set) return;
      tk = { text: got.text, toks: got.toks };
      st.set(EMPTY); set(got.text); setCaret(mark.current, got.caret, ask);
    };
    const hide = () => { s.cancel(); st.set(EMPTY); };
    const onKeyDownCapture = (e) => {
      const el = fieldOf(mark.current), { text, toks } = now(), set = ctx.current.put;
      if (set && el && e.target === el && (e.key === "Backspace" || e.key === "Delete") && !e.nativeEvent?.isComposing) {
        const got = cut(e.key, text, toks, el.selectionStart, el.selectionEnd);
        if (got) { e.preventDefault(); tk = { text: got.text, toks: got.toks }; set(got.text); setCaret(mark.current, got.caret, ask); return true; }
      }
      if (!el || e.target !== el || !focused(mark.current)) return false;
      const list = listNow(), { active } = st.get();
      return onListKey(e, list, { active: Math.min(active, Math.max(0, list.length - 1)), take, hide, sent: () => s.sent(text), trigger: picking(text, caretNow()),
        move: (d) => st.set((v) => ({ ...v, active: (v.active + d + list.length) % list.length })) });
    };
    return { mark, st, s, now, caretNow, ask, take, hide, onKeyDownCapture, onCaret, setActive: (i) => st.set((v) => (v.active === i ? v : { ...v, active: i })) };
  }, [st]);
  useEffect(() => () => sg.s.cancel(), [sg]);
  return sg;
}

// THE LAYER BEHIND THE BOX'S WORDS: the same words, laid out as the box lays them out, invisible but for each token's chip - so a token reads
// as one unit while the words stay the box's own (the caret, the selection, the undo). Its mark - where the list's words start - places the list.
// OFF THE KEYSTROKE: it is drawn from his words a beat behind them (useDeferredValue) and only its spans change, never the layer itself; where
// it stands on screen is measured when the box moves or resizes, and checked in the frame after a draw - never inside the keystroke's own
const TokenLayer = React.memo(function TokenLayer({ mark, layer: lay, anchor, onCaret }) {
  const layer = useRef(null), caretMark = useRef(null), refit = useRef(null), fixed = useRef(null), probe = useRef(null), [box, setBox] = useState(null);
  // ...the box beside it, found from its own place before the mark around it is attached (a child's first effect runs before its parent's ref)
  const field = () => fieldOf(mark.current) || fieldOf(probe.current?.parentElement) || fieldOf(layer.current?.parentElement);
  useLayoutEffect(() => {
    const el = field(); if (!el) return undefined;
    // ...laid over the box by where both stand on screen: the layer moved by how far it is drawn from the box (an offset alone left it a line low)
    const fit = () => setBox((was) => {
      const cs = getComputedStyle(el), r = el.getBoundingClientRect(), l = was && layer.current ? layer.current.getBoundingClientRect() : null;
      const at = { left: l ? Math.round(was.left + r.left - l.left) : el.offsetLeft, top: l ? Math.round(was.top + r.top - l.top) : el.offsetTop,
        width: el.clientWidth, height: el.clientHeight, font: cs.font, letterSpacing: cs.letterSpacing, padding: cs.padding, lineHeight: cs.lineHeight, scroll: el.scrollTop };
      return was && Object.keys(at).every((k) => was[k] === at[k]) ? was : at;
    });
    refit.current = fit; fit();
    const ro = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(fit); ro?.observe(el); el.addEventListener("scroll", fit);
    return () => { ro?.disconnect(); el.removeEventListener("scroll", fit); };
  }, [mark]);
  useEffect(() => {
    const el = field();
    if (!layer.current || !box || !el) return undefined;
    layer.current.scrollTop = box.scroll;
    // ...in the browser's idle time, never in the frame his character is painted in
    const f = idle(() => {
      if (!layer.current) return;
      if (relayOnce(fixed, lay.text, el.getBoundingClientRect(), layer.current.getBoundingClientRect())) refit.current?.();
      if (caretMark.current) onCaret(caretMark.current);
    });
    return f;
  });
  if (!box) return <span ref={probe} hidden />;
  return <div ref={layer} aria-hidden="true" className="tq-tok-layer" data-tq-tok-layer=""
    style={{ left: box.left, top: box.top, width: box.width, height: box.height, font: box.font, letterSpacing: box.letterSpacing, padding: box.padding, lineHeight: box.lineHeight }}>
    {segments(lay.text, lay.toks, anchor).map((p, i) => (p.caret ? <span key={i} ref={caretMark}>{"​"}</span>
      : p.tok ? <span key={i} className="tq-tok" data-tq-token={p.tok.kind} title={p.tok.kind === "person" ? p.tok.id : undefined}>{p.t}</span>
        : <span key={i}>{p.t}</span>))}{"​"}
  </div>;
});

// `words` the box's (useWords), `on`: things are offered. THE ONE PART BESIDE THE BOX THAT FOLLOWS HIS WORDS: his key redraws this, never the box
export function SuggestChips({ sg, words, on }) {
  const text = String(useWordsOf(words) ?? ""), layer = sg.now();
  useEffect(() => { sg.ask(); }, [sg, text, on]);     // ...one quiet timer re-armed (suggest.suggester): nothing asked while he types
  const v = useSyncExternalStore(sg.st.sub, sg.st.get, sg.st.get);
  // ...the layer is drawn again only where it shows something - a token behind his words, or a list it places: words alone redraw nothing
  const held = useRef(layer); if (layer.toks.length || held.current.toks.length || v.chips.length) held.current = layer;
  const lay = useDeferredValue(held.current);
  const list = lay.text.trim() ? standing(v.chips, text, sg.caretNow()) : [], active = Math.min(v.active, Math.max(0, list.length - 1));
  const [at, setAt] = useState(null), caretAt = useRef(null);
  // ...the list stands at the start of the words it is for, not at the caret: it stays put while he types the word (the recording: it slid
  // right with every key)
  const asked = caretIn(v.key), starts = list.map((c) => c.span?.[0]).filter((x) => Number.isInteger(x) && x <= lay.text.length);
  const anchor = Math.min(asked ?? lay.text.length, lay.text.length, ...starts);
  const place = () => {
    const c = caretAt.current?.getBoundingClientRect?.(), b = boxOf(sg.mark.current);
    if (!c || !b || !focused(sg.mark.current) || !b.getClientRects().length || !c.height) {
      setAt(null);
      return;
    }
    const where = placeList(c, b.getBoundingClientRect(), window.innerHeight, window.innerWidth, list.some(c => c.word === "table") ? 520 : 360);
    setAt((was) => (was && ["left", "width", "top", "bottom"].every((k) => was[k] === where[k]) ? was : where));
  };
  const placeRef = useRef(place); placeRef.current = place;
  const has = on && list.length > 0, hasRef = useRef(has); hasRef.current = has;
  const onCaret = useCallback((el) => { caretAt.current = el; if (hasRef.current) placeRef.current(); }, []);
  useLayoutEffect(() => {
    if (!has) { setAt(null); return undefined; }
    const field = fieldOf(sg.mark.current);
    if (!field || !focused(sg.mark.current)) { sg.hide(); return undefined; }
    const update = () => {
      if (!focused(sg.mark.current) || !field.getClientRects().length) sg.hide();
      else placeRef.current();
    };
    update();
    const observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(update);
    observer?.observe(field);
    field.addEventListener("blur", sg.hide);
    window.addEventListener("resize", update); window.addEventListener("scroll", update, true);
    return () => {
      observer?.disconnect();
      field.removeEventListener("blur", sg.hide);
      window.removeEventListener("resize", update); window.removeEventListener("scroll", update, true);
    };
  }, [has, sg]);
  return <span ref={sg.mark} hidden={!on} data-tq-suggest-mark="" style={{ display: "contents" }}>
    {on && <TokenLayer mark={sg.mark} layer={lay} anchor={anchor} onCaret={onCaret} />}
    {has && at ? createPortal(<div className="tq-suggest" data-tq-suggest="" role="listbox"
      aria-label="Things you can pick - Tab or a click puts one in, Esc hides" style={at}>
      {list.map((c, i) => <button key={`${c.kind}:${c.id}`} type="button" role="option" aria-selected={i === active}
        className={`tq-suggest-row${i === active ? " on" : ""}`} data-tq-suggest-chip={i} data-tq-kind={c.kind}
        title={c.word === "table" ? [c.label, c.sub].join(" - ") : "Puts this in your line as one piece - Backspace takes it out"}
        onMouseDown={(e) => e.preventDefault()} onMouseEnter={() => sg.setActive(i)} onClick={() => sg.take(c)}>
        <span className="tq-suggest-kind">{kindWord(c)}</span>
        <span className="tq-suggest-label" style={c.word === "table" ? { flex: "1 1 auto", whiteSpace: "normal", overflowWrap: "anywhere" } : undefined}>{c.word === "table" ? c.label.replace(/^table /, "") : c.label}</span>
        {c.sub && <span className="tq-suggest-sub" style={c.word === "table" ? { flex: "0 1 110px" } : undefined}>{c.sub}</span>}
        {i === active && <kbd>Tab</kbd>}
      </button>)}
    </div>, document.body) : null}
  </span>;
}
