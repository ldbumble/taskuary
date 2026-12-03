// THE CHIPS BY EVERY PROMPT BOX (suggest.js): drawn over the page beside the box, never in the flow - the box and the chat never move
// for them, and no card around the box clips them - and only for the words now in the box. No spinner, nothing while it asks: chips
// come, or nothing does. Toward the larger side of the window: under a box in its top half (New's, clear of its card's edge), over one in
// its bottom half (a chat's, over the foot of the conversation - never over the bar under the box) - suggest.placeChips.
import React, { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import api from "./api.js";
import { onChipKey, placeChips, rebase, suggester, taken } from "./suggest.js";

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
  // ...a take leaves the others standing for the box it made, until that box's answer replaces them in place (suggest.rebase)
  const take = (c) => { const box = taken(c); setShown({ chips: rebase(chips, c, t, box), for: box }); put(box); focus?.(); };
  const hide = () => { setHid(t); s.cancel(); };
  return { chips, take, hide, onKeyDownCapture: (e) => onChipKey(e, chips, take, hide, () => s.sent(t)) };
}

export function SuggestChips({ chips, take }) {
  const mark = useRef(null), [at, setAt] = useState(null);
  useLayoutEffect(() => {
    if (!chips.length) return undefined;
    const place = () => {
      const box = mark.current?.parentElement; if (!box) return;
      // ...the box's card: its nearest bordered frame (placeChips clears it, or stands by the box where that frame is the page)
      let card = box.parentElement;
      while (card && card !== document.body && !(parseFloat(getComputedStyle(card).borderBottomWidth) > 0)) card = card.parentElement;
      const at = placeChips(box.getBoundingClientRect(), card && card !== document.body ? card.getBoundingClientRect() : null, window.innerHeight);
      setAt((was) => (was && ["left", "width", "top", "bottom"].every((k) => was[k] === at[k]) ? was : at));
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
