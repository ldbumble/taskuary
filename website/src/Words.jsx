// WHAT THE AGENT SAYS, AS IT SAYS IT (wordFlow.js decides; the owner, 2026-12-24): the one box its words stand in, being written and written - so the
// turn's end changes nothing on the page but the words still to come. Nothing here moves: words are added at the end, and the grey they arrive in is
// painted over them (the CSS Highlight API), never a span round each - the page's own elements, his selection and the layout are as they were. A
// browser without it draws them in full colour. Words he has read are never greyed again
import React, { useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { Md } from "./md.jsx";
import { CATCH_UP, FADE, LAST, REST, SHADES, flowTo, greys, settled } from "./wordFlow.js";

const LEAST = 33;                 // ms between two draws; a long answer's take longer, and are spaced by what the last one took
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

export const Words = /* @__PURE__ */ React.memo(({ text, live = false, born = false }) => {
  const at = useRef(null), box = useRef(null), painted = useRef([]);
  if (!at.current) at.current = { shown: born && live ? 0 : text.length, marks: [], gap: LEAST, last: -Infinity };
  const [, draw] = useState(0), [rested, setRested] = useState(null);
  const clear = () => { painted.current.forEach(([i, r]) => paints?.[i]?.delete(r)); painted.current = []; };
  useEffect(() => {
    const s = at.current;
    if (!live) { clear(); s.shown = text.length; s.marks = []; return undefined; }
    let raf = 0; const timers = [];
    // ...nothing came after: its last word stands, then the marks nothing closed, as they are
    const rest = () => timers.push(setTimeout(() => { s.shown = text.length; draw((n) => n + 1); }, LAST), setTimeout(() => { s.shown = text.length; setRested(text); }, REST));
    if (still()) { s.shown = text.length; draw((n) => n + 1); rest(); return () => timers.forEach(clearTimeout); }
    const from = s.shown, t0 = performance.now();
    let waits = false;
    const chars = () => box.current?.textContent.length || 0;
    if (!s.marks.length) s.marks = [[chars(), -Infinity]];      // ...what stood before is read already
    const paint = (now) => { if (!shades() || !box.current) return false;
      clear();
      const total = chars(), spans = greys(s.marks, now);
      painted.current = rangesOf(box.current, total, spans); painted.current.forEach(([i, r]) => paints[i].add(r));
      return spans.length > 0; };
    const tick = () => {
      // ...an answer so long that a draw takes much of the time to the next push is drawn as far as it goes each time: never behind
      const now = performance.now(), end = flowTo(text, from, Infinity), to = s.gap > CATCH_UP / 3 ? end : flowTo(text, from, now - t0), all = to >= end;
      let grey = true;
      if (now - s.last >= s.gap) {
        if (to !== s.shown) { s.shown = to; flushSync(() => draw((n) => n + 1)); s.gap = Math.max(LEAST, 6 * (performance.now() - now));
          const n = chars(); s.marks = [...s.marks.map(([c, when]) => [Math.min(c, n), when]), [n, now]];
          while (s.marks.length > 2 && now - s.marks[1][1] > FADE) s.marks.shift(); }
        grey = paint(now); s.last = now;
      }
      if (all && s.shown === to && !waits) { waits = true; rest(); }
      if (!all || s.shown !== to || grey) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => { cancelAnimationFrame(raf); timers.forEach(clearTimeout); };
  }, [text, live]);
  useEffect(() => clear, []);
  return <Md boxRef={box} text={!live || rested === text ? text : settled(text.slice(0, at.current.shown))} data-tq-words="" />;
});
