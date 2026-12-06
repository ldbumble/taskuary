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

// ...a cell's words on one line, as wide as they stand (`measure`): its contents measured with wrapping held off for that read. Where a page cannot
// measure (no layout: a server render, a test's page), nothing is measured and the table is drawn with no width set - never not drawn
const oneLine = (cells) => {
  const none = cells.map(() => null);
  if (typeof document === "undefined" || typeof getComputedStyle === "undefined") return none;
  // ...and its padding and border where the cell's width counts them (border-box): a width that left them out wrapped its last word
  const edge = (c) => { const s = getComputedStyle(c); return s.boxSizing !== "border-box" ? 0
    : ["paddingLeft", "paddingRight", "borderLeftWidth", "borderRightWidth"].reduce((n, k) => n + (parseFloat(s[k]) || 0), 0); };
  cells.forEach((c) => { c.style.whiteSpace = "nowrap"; });
  try {
    const ws = cells.map((c) => { const r = document.createRange(); r.selectNodeContents(c); const w = r.getBoundingClientRect?.().width; return w > 0 ? w + edge(c) : null; });
    return ws.every((w) => w == null) ? none : ws;
  } catch { return none; } finally { cells.forEach((c) => { c.style.whiteSpace = ""; }); }
};

const emOf = (c) => (typeof getComputedStyle === "undefined" || !c ? 14 : parseFloat(getComputedStyle(c).fontSize) || 14);

// ...marked where it is drawn (`wrap`: the table's own box): each short column no-wrap, and whether the table is wider than its box (`scroll`).
// A COLUMN OF WORDS IS AS WIDE AS ITS LONGEST CELL NEEDS, AT MOST THE READING WIDTH (the render check, 2026-12-05: "Holiday cake (pre-order)"
// held a 28em column and pushed a four-column table's last column out of its card): `--tq-read` on its cells, the 28em cap in appTheme.css.
// It scrolls only where even its columns of words at 12em do not fit
export function fitIn(wrap, measure = oneLine) {
  const t = wrap.querySelector("table");
  if (!t) return;
  const rows = [...t.rows], n = Math.max(0, ...rows.map((r) => r.cells.length));
  const short = Array.from({ length: n }, (_, i) => shortColumn(rows.slice(1).map((x) => x.cells[i]?.innerText)));
  rows.forEach((r) => [...r.cells].forEach((c, i) => c.toggleAttribute("data-tq-short", short[i])));
  // ...and where the columns so set would not fit its box, the columns of words give way - wrapping more, never under 12em - before it scrolls
  const cols = Array.from({ length: n }, (_, i) => rows.map((r) => r.cells[i]).filter(Boolean));
  const need = cols.map((col) => { const ws = measure(col).filter((w) => w != null); return ws.length ? Math.ceil(Math.max(...ws)) + 1 : null; });
  if (n && need.every((w) => w != null)) {
    const em = cols.map((col) => emOf(col[0])), w = need.map((x, i) => (short[i] ? x : Math.min(x, 28 * em[i])));
    const give = w.map((x, i) => (short[i] ? 0 : Math.max(0, x - 12 * em[i]))), over = w.reduce((a, b) => a + b, 0) - wrap.clientWidth, all = give.reduce((a, b) => a + b, 0);
    cols.forEach((col, i) => { if (short[i]) return; const x = Math.floor(w[i] - (over > 0 && all > 0 ? give[i] * Math.min(1, over / all) : 0));
      col.forEach((c) => c.style?.setProperty("--tq-read", `${x}px`)); });
  }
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
