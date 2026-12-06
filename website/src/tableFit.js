// A TABLE KEEPS ITS COLUMNS AND SCROLLS IN ITS CARD (the owner, 2026-11-24: "I hate wrapped text" - "elementalsoul/s" broken mid-word; 2026-12-05:
// a write-up's table ran off the screen - "this should never go off the screen"). ONE rule for every artifact's table, markdown or view: a short
// or numeric column on one line (data-tq-short), a column of sentences wrapped at its words in a reading width (appTheme.css), the table at the
// width that makes - never squeezed to its box, never past its card - and, wider than its box, scrolled sideways inside it with its scrollbar
// in view. No cell is cut without a way to see it; the frame never widens for it.
import { useLayoutEffect } from "react";

// a short column - every cell a number, one word (a name, a slug, a link) or a few short words - is never wrapped: it shrinks to fit, the text columns take the rest
const NUM = /^\s*[-+]?[$€£¥]?\s*[\d.,]+\s*[%kKmMbB]?\s*$/;
// ...and a column of numbers - every cell that is written one - reads as a report does: right-aligned (`n`, a view table's mark)
export function markNums(t) {
  const rows = [...t.rows], n = Math.max(0, ...rows.map((r) => r.cells.length));
  for (let i = 0; i < n; i++) {
    const xs = rows.slice(1).map((r) => String(r.cells[i]?.innerText ?? "").trim()).filter(Boolean), on = xs.length > 0 && xs.every((x) => NUM.test(x));
    rows.forEach((r) => r.cells[i]?.classList.toggle("n", on));
  }
}
export const shortColumn = (cells) => cells.every((c) => { const s = String(c ?? "").trim(); return !s || NUM.test(s) || !/\s/.test(s) || s.length <= 20; });

// ...marked where it is drawn (`wrap`: the table's own box): each short column no-wrap, and whether the table is wider than its box (`scroll`)
export function fitIn(wrap) {
  const t = wrap.querySelector("table");
  if (!t) return;
  const rows = [...t.rows], n = Math.max(0, ...rows.map((r) => r.cells.length));
  const short = Array.from({ length: n }, (_, i) => shortColumn(rows.slice(1).map((x) => x.cells[i]?.innerText)));
  rows.forEach((r) => [...r.cells].forEach((c, i) => c.toggleAttribute("data-tq-short", short[i])));
  wrap.dataset.tqCols = String(n);
  wrap.dataset.tqFit = t.offsetWidth > wrap.clientWidth + 1 ? "scroll" : "fit";
}

export function useTableFit(ref, deps = []) {
  useLayoutEffect(() => {
    const wrap = ref.current, t = wrap?.querySelector("table");
    if (!t) return undefined;
    const fit = () => fitIn(wrap);
    fit();
    let live = true; document.fonts?.ready?.then(() => { if (live) fit(); });       // ...its font loaded after the first measure
    if (typeof ResizeObserver === "undefined") return () => { live = false; };
    // ...and when its box's width changes (the chat narrowed, the browser pane opened beside it)
    let last = wrap.clientWidth;
    const ro = new ResizeObserver(() => { const w = wrap.clientWidth; if (w !== last) { last = w; fit(); } });
    ro.observe(wrap);
    return () => { live = false; ro.disconnect(); };
  }, deps);    // eslint-disable-line react-hooks/exhaustive-deps
}
