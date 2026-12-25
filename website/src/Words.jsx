// WHAT THE AGENT SAYS, AS IT SAYS IT (wordFlow.js decides; the owner, 2026-12-24): the one box its words stand in, being written and written - so the
// turn's end changes nothing on the page but the words still to come. Nothing here moves: words are added at the end, and the grey they arrive in is
// painted over them (the CSS Highlight API), never a span round each - the page's own elements, his selection and the layout are as they were. A
// browser without it draws them in full colour. Words he has read are never greyed again
import React, { useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { Md } from "./md.jsx";
import { CATCH_UP, FADE, LAST, SHADES, flowTo, greys, paceOf, settled } from "./wordFlow.js";

const still = () => typeof document === "undefined" || document.hidden || !!window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;

let paints = null;
const shades = () => { if (paints || typeof window.Highlight === "undefined" || !globalThis.CSS?.highlights) return paints;
  paints = Array.from({ length: SHADES }, () => new window.Highlight()); paints.forEach((h, i) => CSS.highlights.set(`tq-fresh-${i}`, h)); return paints; };
// ...the characters [from, to) of what a box draws, found from its end, where the new ones are
const rangesOf = (box, total, spans) => {
  const walk = document.createTreeWalker(box, window.NodeFilter.SHOW_TEXT), out = [];
  let node = walk.lastChild(); while (node && walk.lastChild()) node = walk.currentNode;
  const least = spans[0]?.[0] ?? total;
  for (let end = total; node && end > least; node = walk.previousNode()) {
    const start = end - node.length;
    for (const [a, b, shade] of spans) if (a < end && b > start) { const r = new window.Range(); r.setStart(node, Math.max(0, a - start)); r.setEnd(node, Math.min(node.length, b - start)); out.push([shade, r]); }
    end = start;
  }
  return out;
};

// `stood`: the ids of the words this turn has drawn (GeneralWorkspace Turn). What is not among them flows in from nothing; drawn once, it stands whole
// wherever it is drawn again - another level of detail is another place in the page, and never types his answer over again
export const Words = /* @__PURE__ */ React.memo(({ text, live = false, id = "", stood = null }) => {
  const at = useRef(null), box = useRef(null), painted = useRef([]);
  if (!at.current) at.current = { shown: live && stood && !stood.has(id) ? 0 : text.length, marks: [], costs: [0, 0], last: -Infinity };
  useEffect(() => { stood?.add(id); }, []);
  const [, draw] = useState(0), [quiet, setQuiet] = useState(still);
  useEffect(() => {
    if (!live) return undefined;
    const motion = window.matchMedia?.("(prefers-reduced-motion: reduce)");
    const update = () => setQuiet(still());
    update();
    document.addEventListener("visibilitychange", update);
    motion?.addEventListener?.("change", update);
    return () => {
      document.removeEventListener("visibilitychange", update);
      motion?.removeEventListener?.("change", update);
    };
  }, [live]);
  const clear = () => { painted.current.forEach(([i, r]) => paints?.[i]?.delete(r)); painted.current = []; };
  useEffect(() => {
    const s = at.current;
    if (!live) { clear(); s.shown = text.length; s.marks = []; return undefined; }
    let raf = 0;
    if (quiet || still()) { clear(); s.shown = text.length; s.marks = []; draw((n) => n + 1); return undefined; }
    const from = s.shown, t0 = performance.now(), chars = () => box.current?.textContent.length || 0, n0 = chars();
    // ...what stands now is read: only what is drawn from here on arrives in grey, however what stands came to stand (behind another tab, at rest)
    s.marks = [...s.marks.map(([c, when]) => [Math.min(c, n0), when]), [n0, -Infinity]];
    const paint = (now) => { if (!shades() || !box.current) return false;
      clear();
      const total = chars(), spans = greys(s.marks, now);
      painted.current = rangesOf(box.current, total, spans); painted.current.forEach(([i, r]) => paints[i].add(r));
      return spans.length > 0; };
    const tick = () => {
      const now = performance.now(), { gap, whole } = paceOf(s.costs), end = flowTo(text, from, Infinity, now - t0 >= CATCH_UP + LAST), all = whole || now - t0 >= CATCH_UP, to = Math.max(s.shown, all ? end : flowTo(text, from, now - t0));
      let grey = true;
      if (now - s.last >= gap) {
        if (to !== s.shown) { s.shown = to; flushSync(() => draw((n) => n + 1)); s.costs = [s.costs[1], performance.now() - now];
          const n = chars(); s.marks = [...s.marks.map(([c, when]) => [Math.min(c, n), when]), [n, now]];
          while (s.marks.length > 2 && now - s.marks[1][1] > FADE) s.marks.shift(); }
        grey = paint(now); s.last = now;
      }
      if (s.shown < text.length || grey) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [text, live, quiet]);
  useEffect(() => clear, []);
  return <Md boxRef={box} text={!live ? text : settled(text.slice(0, at.current.shown))} data-tq-words="" />;
});
