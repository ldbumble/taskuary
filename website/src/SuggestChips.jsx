// WHAT HE CAN PICK, BY EVERY PROMPT BOX (suggest.js): a list under his caret of things from his world - acts his connections take,
// people with their addresses, his tasks, files, notes, and words where he set an engine - drawn over the page, never in the flow, so the
// box and the chat never move for it. No spinner: the list comes, or nothing does; while new words are asked for, what stands stays.
// A pick is a TOKEN: its words drawn as a chip behind the box's own text (TokenLayer), one unit - Backspace takes it whole. Nothing here
// sends or writes: Enter sends the box, and its tokens go with the line as `picks.list` for the door that sends it.
import React, { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import api from "./api.js";
import { KIND_WORDS, boxKey, cut, onListKey, pick, picked, picking, placeList, reconcile, relayOnce, segments, skipOf, suggester } from "./suggest.js";

// The tokens a box's line carries, for the door that sends it: `list` is what is in the box now ({kind, id, label}), read at the send
export function usePicks() { return useRef({ list: [] }).current; }

const boxOf = (mark) => mark?.parentElement || null;
const fieldOf = (mark) => boxOf(mark)?.querySelector("textarea") || null;
const setCaret = (mark, at, then) => requestAnimationFrame(() => { const el = fieldOf(mark); if (el && document.activeElement === el) el.setSelectionRange(at, at); then?.(); });

// `text`: the words in the box; `put(words)`: set them (none: nothing offered); `where`: 'new' | 'task' | 'box'; `taskId` for a task's box;
// `picks` (usePicks): the door carries tokens - without it only words are offered, since nothing would tell the agent what a token was
export function useSuggest({ text = "", put = null, where = "box", taskId = null, picks = null } = {}) {
  const mark = useRef(null);
  const [shown, setShown] = useState({ chips: [], key: "" }), [hid, setHid] = useState(null), [active, setActive] = useState(0);
  const t = String(text ?? "");
  // ...his tokens follow his words: an edit before one moves it, an edit into one makes it words again (suggest.reconcile)
  const tk = useRef({ text: t, toks: [] });
  if (tk.current.text !== t) tk.current = { text: t, toks: reconcile(tk.current.toks, tk.current.text, t) };
  const toks = tk.current.toks;
  if (picks) picks.list = picked(toks);
  const [, setTick] = useState(0), moved = () => setTick((n) => n + 1);     // ...a caret moved by a key or a click draws again
  const ctx = useRef({}); ctx.current = { where, taskId, things: !!picks };
  const s = useMemo(() => suggester({
    post: (body, signal) => api.post("/api/suggest", { ...body, where: ctx.current.where, task_id: ctx.current.taskId }, { signal }).then((r) => r.data),
    show: (chips, key) => setShown((was) => {
      const keep = ctx.current.things ? chips : chips.filter((c) => c.kind === "word");
      return !keep.length && !was.chips.length ? was : { chips: keep, key };
    }),
  }), []);
  // ...where his caret is, read off the box as it stands - never a place kept from before his last key (a stale one asked for 'email e' as
  // if the caret still followed the space, and the list blinked off for a frame - the intent-box recording)
  useEffect(() => {
    const el = fieldOf(mark.current); if (!el) return undefined;
    const on = moved;
    el.addEventListener("click", on); el.addEventListener("keyup", on); el.addEventListener("select", on);
    return () => { el.removeEventListener("click", on); el.removeEventListener("keyup", on); el.removeEventListener("select", on); };
  });
  const el0 = fieldOf(mark.current), at = el0 && el0.value === t ? Math.min(el0.selectionStart ?? t.length, t.length) : t.length;
  useEffect(() => { if (put) { setActive(0); s.typed(t, at, picks ? { picked: picked(toks), skip: skipOf(toks) } : {}); } }, [s, t, at, !!put]);
  useEffect(() => () => s.cancel(), [s]);
  // ...the list that stands: the answer for this box, or the one before it while this one is asked for - never a blank beat between keys
  const list = t.trim() && hid !== boxKey(t, at) ? shown.chips : [];
  const take = (c) => {
    const got = pick(t, toks, c, at);
    if (!got || !put) return;
    tk.current = { text: got.text, toks: got.toks };
    setShown({ chips: [], key: "" }); put(got.text); setCaret(mark.current, got.caret, moved);
  };
  const hide = () => { setHid(boxKey(t, at)); s.cancel(); };
  const onKeyDownCapture = (e) => {
    const el = fieldOf(mark.current);
    if (put && el && e.target === el && (e.key === "Backspace" || e.key === "Delete") && !e.nativeEvent?.isComposing) {
      const got = cut(e.key, t, toks, el.selectionStart, el.selectionEnd);
      if (got) { e.preventDefault(); tk.current = { text: got.text, toks: got.toks }; put(got.text); setCaret(mark.current, got.caret, moved); return true; }
    }
    return onListKey(e, list, { active, take, hide, sent: () => s.sent(t), trigger: picking(t, at),
      move: (d) => setActive((i) => (i + d + list.length) % list.length) });
  };
  // ...the list stands at the start of the words it is for, not at the caret: it stays put while he types the word (the recording: it slid
  // right with every key)
  const starts = list.map((c) => c.span?.[0]).filter((x) => Number.isInteger(x) && x <= t.length);
  const anchor = starts.length ? Math.min(at, ...starts) : at;
  return { mark, list, active: Math.min(active, Math.max(0, list.length - 1)), setActive, take, hide, onKeyDownCapture, toks, anchor, text: t, on: !!put };
}

// THE LAYER BEHIND THE BOX'S WORDS: the same words, laid out as the box lays them out, invisible but for each token's chip - so a token reads
// as one unit while the words stay the box's own (the caret, the selection, the undo). Its mark - where the list's words start - places the list.
function TokenLayer({ sg, onCaret }) {
  const layer = useRef(null), caretMark = useRef(null), refit = useRef(null), fixed = useRef(null), [box, setBox] = useState(null);
  useLayoutEffect(() => {
    const el = fieldOf(sg.mark.current); if (!el) return undefined;
    // ...laid over the box by where both stand on screen: the layer moved by how far it is drawn from the box (an offset alone left it a line low)
    const fit = () => setBox((was) => {
      const cs = getComputedStyle(el), r = el.getBoundingClientRect(), l = was && layer.current ? layer.current.getBoundingClientRect() : null;
      const at = { left: l ? Math.round(was.left + r.left - l.left) : el.offsetLeft, top: l ? Math.round(was.top + r.top - l.top) : el.offsetTop,
        width: el.clientWidth, height: el.clientHeight, font: cs.font, letterSpacing: cs.letterSpacing, padding: cs.padding, lineHeight: cs.lineHeight, scroll: el.scrollTop };
      return was && Object.keys(at).every((k) => was[k] === at[k]) ? was : at;
    });
    refit.current = fit; fit();
    const ro = new ResizeObserver(fit); ro.observe(el); el.addEventListener("scroll", fit);
    return () => { ro.disconnect(); el.removeEventListener("scroll", fit); };
  }, [sg.text]);
  useLayoutEffect(() => {
    const el = fieldOf(sg.mark.current);
    if (!layer.current || !box || !el) return;
    layer.current.scrollTop = box.scroll;
    const r = el.getBoundingClientRect(), l = layer.current.getBoundingClientRect();
    if (relayOnce(fixed, sg.text, r, l)) refit.current?.();
  });
  useLayoutEffect(() => { if (caretMark.current) onCaret(caretMark.current.getBoundingClientRect()); });
  if (!box) return null;
  return <div ref={layer} aria-hidden="true" className="tq-tok-layer" data-tq-tok-layer=""
    style={{ left: box.left, top: box.top, width: box.width, height: box.height, font: box.font, letterSpacing: box.letterSpacing, padding: box.padding, lineHeight: box.lineHeight }}>
    {segments(sg.text, sg.toks, sg.anchor).map((p, i) => (p.caret ? <span key={i} ref={caretMark}>{"​"}</span>
      : p.tok ? <span key={i} className="tq-tok" data-tq-token={p.tok.kind} title={p.tok.kind === "person" ? p.tok.id : undefined}>{p.t}</span>
        : <span key={i}>{p.t}</span>))}{"​"}
  </div>;
}

export function SuggestChips({ sg }) {
  const [at, setAt] = useState(null), caretAt = useRef(null);
  const place = () => {
    const c = caretAt.current, b = boxOf(sg.mark.current);
    if (!c || !b) return;
    const where = placeList(c, b.getBoundingClientRect(), window.innerHeight, window.innerWidth);
    setAt((was) => (was && ["left", "width", "top", "bottom"].every((k) => was[k] === where[k]) ? was : where));
  };
  useEffect(() => {
    if (!sg.list.length) return undefined;
    window.addEventListener("resize", place); window.addEventListener("scroll", place, true);
    return () => { window.removeEventListener("resize", place); window.removeEventListener("scroll", place, true); };
  }, [sg.list]);
  return <span ref={sg.mark} hidden={!sg.on} data-tq-suggest-mark="" style={{ display: "contents" }}>
    {sg.on && <TokenLayer sg={sg} onCaret={(r) => { caretAt.current = r; if (sg.list.length) place(); }} />}
    {sg.list.length && at ? createPortal(<div className="tq-suggest" data-tq-suggest="" role="listbox"
      aria-label="Things you can pick - Tab or a click puts one in, Esc hides" style={at}>
      {sg.list.map((c, i) => <button key={`${c.kind}:${c.id}`} type="button" role="option" aria-selected={i === sg.active}
        className={`tq-suggest-row${i === sg.active ? " on" : ""}`} data-tq-suggest-chip={i} data-tq-kind={c.kind}
        title={c.kind === "word" ? "Adds these words" : "Puts this in your line as one piece - Backspace takes it out"}
        onMouseDown={(e) => e.preventDefault()} onMouseEnter={() => sg.setActive(i)} onClick={() => sg.take(c)}>
        <span className="tq-suggest-kind">{KIND_WORDS[c.kind] || c.kind}</span>
        <span className="tq-suggest-label">{c.label}</span>
        {c.sub && c.kind !== "word" && <span className="tq-suggest-sub">{c.sub}</span>}
        {i === sg.active && <kbd>Tab</kbd>}
      </button>)}
    </div>, document.body) : null}
  </span>;
}
