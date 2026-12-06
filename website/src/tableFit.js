// A TABLE NEVER WRAPS WHILE THERE IS ROOM (the owner, 2026-11-24, a report's table in its frame - "elementalsoul/s" broken mid-word, tall
// rows: "I hate wrapped text ... make font smaller"), AND NEVER TAKES MORE THAN ITS CARD (the owner, 2026-12-05: a write-up's table ran off the
// screen - "this should never go off the screen"; every artifact but a dashboard is the card's width, chatLayout.js). ONE rule for every
// artifact's table, markdown or view, in this order: (1) as it is, where it fits its frame; (2) its font a notch down; (3) wrapped at word
// boundaries, a short or numeric column never; (4) last, it scrolls inside its own box. The frame never widens for it.
import { useLayoutEffect } from "react";

export const SMALLER = 12;                       // ...the one notch down (14 / 13.5 / 12.5 -> 12), never below it
// `need`: the table's width with nothing wrapped, at `font`; `least`: its width with every text column wrapped at its words; `room`: its box's
// width -> { font, wrap, scroll }
export function fitTable({ need, least = need, room, font }) {
  if (need <= room) return { font, wrap: false, scroll: false };
  const k = font > SMALLER ? SMALLER / font : 1, small = font * k;
  if (need * k <= room) return { font: small, wrap: false, scroll: false };
  return { font: small, wrap: true, scroll: least * k > room };
}

// a short column - every cell a number, one word (a name, a slug, a link) or a few short words - is never wrapped: it shrinks to fit, the text columns take the rest
const NUM = /^\s*[-+]?[$€£¥]?\s*[\d.,]+\s*[%kKmMbB]?\s*$/;
export const shortColumn = (cells) => cells.every((c) => { const s = String(c ?? "").trim(); return !s || NUM.test(s) || !/\s/.test(s) || s.length <= 20; });

// ...measured where it is drawn (`wrap`: the table's own box): the table at its natural width, then with its text columns wrapped; the table
// told its font, each short column marked no-wrap. Only the table changes: its box stays the card's width, so a fit run again answers the same
export function fitIn(wrap) {
  const t = wrap.querySelector("table");
  if (!t) return;
  const rows = [...t.rows], n = Math.max(0, ...rows.map((r) => r.cells.length));
  const short = Array.from({ length: n }, (_, i) => shortColumn(rows.slice(1).map((x) => x.cells[i]?.innerText)));
  rows.forEach((r) => [...r.cells].forEach((c, i) => c.toggleAttribute("data-tq-short", short[i])));
  if (!wrap.dataset.tqFit) wrap.dataset.tqFit = "fit";         // ...measured under the fit's own layout: under the chat's fixed one a table is its box's width
  t.style.fontSize = ""; const font = parseFloat(getComputedStyle(t).fontSize) || 13;
  t.style.width = "max-content"; t.style.maxWidth = "none"; t.style.minWidth = "0"; const need = t.offsetWidth;
  t.style.width = "min-content"; const least = t.offsetWidth; t.style.width = t.style.maxWidth = t.style.minWidth = "";
  const f = fitTable({ need, least, room: wrap.clientWidth, font });
  if (f.font !== font) t.style.fontSize = `${f.font}px`;
  wrap.dataset.tqFit = f.scroll ? "scroll" : f.wrap ? "wrap" : "fit"; wrap.dataset.tqCols = String(n);
}

export function useTableFit(ref, deps = []) {
  useLayoutEffect(() => {
    const wrap = ref.current, t = wrap?.querySelector("table");
    if (!t) return undefined;
    const fit = () => fitIn(wrap);
    fit();
    // ...and again when its font has loaded after the first measure: a dark-theme shot measured
    // it in the fallback face, too narrow, and three rows wrapped)
    let live = true; document.fonts?.ready?.then(() => { if (live) fit(); });
    if (typeof ResizeObserver === "undefined") return () => { live = false; };
    // ...and when its box's width changes (the chat narrowed, the browser pane opened beside it): never for its own table, which only the font changes
    let last = wrap.clientWidth;
    const ro = new ResizeObserver(() => { const w = wrap.clientWidth; if (w !== last) { last = w; fit(); } });
    ro.observe(wrap);
    return () => { live = false; ro.disconnect(); };
  }, deps);    // eslint-disable-line react-hooks/exhaustive-deps
}
