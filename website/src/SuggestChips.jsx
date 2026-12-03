// THE CHIPS BY EVERY PROMPT BOX (suggest.js): drawn over the page beside the box, never in the flow - the box and the chat never move
// for them, and no card around the box clips them - and only for the words now in the box. No spinner, nothing while it asks: chips
// come, or nothing does. Toward the larger side of the window: under a box in its top half (New's), over one in its bottom half (a
// chat's, over the foot of the conversation - never over the bar under the box).
import React, { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import api from "./api.js";
import { onChipKey, suggester, taken } from "./suggest.js";

// `text`: the words in the box; `put(words)`: set them (none: no suggestions); `where`: 'new' | 'task' | 'box'; `taskId` when the box is a task's
export function useSuggest({ text = "", put = null, where = "box", taskId = null, focus = null } = {}) {
  const [shown, setShown] = useState({ chips: [], for: "" }), [hid, setHid] = useState(null);
  const ctx = useRef({ where, taskId }); ctx.current = { where, taskId };
  const s = useMemo(() => suggester({
    post: (words, signal) => api.post("/api/suggest", { text: words, where: ctx.current.where, task_id: ctx.current.taskId }, { signal }).then((r) => r.data),
    show: (chips, words) => setShown((was) => (!chips.length && !was.chips.length ? was : { chips, for: words })),
  }), []);
  const t = String(text ?? "");
  useEffect(() => { if (put) s.typed(t); }, [s, t, !!put]);       // ...a box with nothing to put into asks nothing
  useEffect(() => () => s.cancel(), [s]);
  const chips = shown.for === t && hid !== t ? shown.chips : [];
  const take = (c) => { put(taken(c)); focus?.(); }, hide = () => { setHid(t); s.cancel(); };
  return { chips, take, hide, onKeyDownCapture: (e) => onChipKey(e, chips, take, hide) };
}

export function SuggestChips({ chips, take }) {
  const mark = useRef(null), [at, setAt] = useState(null);
  useLayoutEffect(() => {
    if (!chips.length) return undefined;
    const place = () => {
      const r = mark.current?.parentElement?.getBoundingClientRect(); if (!r) return;
      const below = r.top + r.height / 2 < window.innerHeight / 2;        // ...toward the larger side of the window
      setAt({ left: r.left + 8, width: Math.max(0, r.width - 16), ...(below ? { top: r.bottom + 6 } : { bottom: window.innerHeight - r.top + 6 }) });
    };
    place(); window.addEventListener("resize", place); window.addEventListener("scroll", place, true);
    return () => { window.removeEventListener("resize", place); window.removeEventListener("scroll", place, true); };
  }, [chips]);
  return <span ref={mark} hidden data-tq-suggest-mark="">
    {chips.length && at ? createPortal(<div className="tq-suggest" data-tq-suggest="" role="listbox" aria-label="Suggestions - Tab takes the first" style={at}>
      {chips.map((c, i) => <button key={c.text} type="button" role="option" aria-selected={i === 0} className="tq-suggest-chip" data-tq-suggest-chip={i}
        title={i === 0 ? "Tab or click adds this - Esc hides" : "Click adds this"} onMouseDown={(e) => e.preventDefault()} onClick={() => take(c)}>
        {i === 0 && <kbd>Tab</kbd>}{c.text}</button>)}
    </div>, document.body) : null}</span>;
}
