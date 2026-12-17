// A TABLE FITS ITS CARD (the owner, 2026-11-24: "I hate wrapped text" - "elementalsoul/s" broken mid-word; 2026-12-05: a write-up's table ran off
// the screen - "this should never go off the screen"; the real-AI walk, 2026-12-08: a ten-column table 919 px wide in a 612 px chat, scrolled
// sideways inside its card). ONE rule for every artifact's table, markdown or view: a short or numeric column on one line (data-tq-short), a
// column of sentences wrapped at its words in a reading width (appTheme.css), the table at the width that makes - never squeezed mid-word, never
// past its card. Where that is still wider than its box, every column wraps at its words (data-tq-wrap) and the table is its box's width; a
// table whose words alone are wider than its box is stacked, a block a row (data-tq-fit=stack). No word is broken; the frame never widens for it.
import { useLayoutEffect } from "react";

// a short column - every cell a number, one word (a name, a slug, a link) or a few short words - is never wrapped: it shrinks to fit, the text columns take the rest
const NUM = /^\s*[-+]?[$€£¥]?\s*[\d.,]+\s*[%kKmMbB]?\s*$/;
const textsOf = (t) => [...t.rows].map((r) => [...r.cells].map((c) => String(c.innerText ?? "").trim()));
// ...and a column of numbers - every cell that is written one - reads as a report does: right-aligned (`n`, a view table's mark)
const numsOf = (texts) => Array.from({ length: Math.max(0, ...texts.map((r) => r.length)) }, (_, i) => {
  const xs = texts.slice(1).map((r) => r[i] ?? "").filter(Boolean); return xs.length > 0 && xs.every((x) => NUM.test(x)); });
const markWith = (rows, nums) => nums.forEach((on, i) => rows.forEach((r) => r.cells[i]?.classList.toggle("n", on)));
export const markNums = (t, texts = textsOf(t)) => markWith([...t.rows], numsOf(texts));
export const shortColumn = (cells) => cells.every((c) => { const s = String(c ?? "").trim(); return !s || NUM.test(s) || !/\s/.test(s) || s.length <= 20; });

// ...a cell's words on one line, as wide as they stand (`measure`): its contents measured with wrapping held off for that read - every cell of
// every table due a fit in one read. Where a page cannot measure (no layout: a server render, a test's page), nothing is measured and the
// table is drawn with no width set - never not drawn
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

// ...marked where it is drawn (`wrap`: the table's own box): each short column no-wrap, and whether the table is wider than its box (`stack`).
// A COLUMN OF WORDS IS AS WIDE AS ITS LONGEST CELL NEEDS, AT MOST THE READING WIDTH (the render check, 2026-12-05: "Holiday cake (pre-order)"
// held a 28em column and pushed a four-column table's last column out of its card): `--tq-read` on its cells, the 28em cap in appTheme.css.
// EVERY TABLE DUE A FIT IS FIT TOGETHER, ALL ITS READS BEFORE ITS WRITES (his live app, 2026-12-15: Next onto a chat of twenty tables held the page
// 4 s - each table read its cells, wrote, read again, each read a layout of the whole page): each step below is one read of every table, then one
// write. A table is fit as it was alone, its steps in the same order - only never a layout per cell. `nums`: its columns of numbers marked once it is fit
export const fitIn = (wrap, measure = oneLine, nums = false) => fitAll([[wrap, nums]], measure);
export function fitAll(due, measure = oneLine) {
  const ts = due.map(([wrap, nums]) => { const t = wrap.querySelector("table"); if (!t) return null;
    const rows = [...t.rows], n = Math.max(0, ...rows.map((r) => r.cells.length)), texts = textsOf(t);
    return { wrap, nums, t, rows, n, texts, short: Array.from({ length: n }, (_, i) => shortColumn(texts.slice(1).map((x) => x[i]))),
      cols: Array.from({ length: n }, (_, i) => rows.map((r) => r.cells[i]).filter(Boolean)) }; }).filter(Boolean);
  ts.forEach((x) => x.rows.forEach((r) => [...r.cells].forEach((c, i) => c.toggleAttribute("data-tq-short", x.short[i]))));
  // ...and where the columns so set would not fit its box, the columns of words give way - wrapping more, never under 12em - before it stacks
  const flat = ts.flatMap((x) => x.cols.flat()), ws = flat.length ? measure(flat) : [];
  let at = 0;
  ts.forEach((x) => { x.need = x.cols.map((col) => { const w = ws.slice(at, at += col.length).filter((v) => v != null); return w.length ? Math.ceil(Math.max(...w)) + 1 : null; });
    x.em = x.cols.map((col) => emOf(col[0])); x.box = x.wrap.clientWidth; });
  ts.forEach(({ wrap, short, cols, need, em, box, n }) => {
    if (n && need.every((w) => w != null)) {
      const w = need.map((x, i) => (short[i] ? x : Math.min(x, 28 * em[i])));
      const give = w.map((x, i) => (short[i] ? 0 : Math.max(0, x - 12 * em[i]))), over = w.reduce((a, b) => a + b, 0) - box, all = give.reduce((a, b) => a + b, 0);
      cols.forEach((col, i) => { if (short[i]) return; const x = Math.floor(w[i] - (over > 0 && all > 0 ? give[i] * Math.min(1, over / all) : 0));
        col.forEach((c) => c.style?.setProperty("--tq-read", `${x}px`)); });
    }
    // ...measured as it is drawn marked (appTheme.css [data-tq-fit]): a first fit read the table squeezed to its box, unmarked, and said it fit
    wrap.dataset.tqCols = String(n); wrap.dataset.tqFit = "fit";
    delete wrap.dataset.tqWrap;
  });
  // ...and where it is still wider, its columns of words wrap first (data-tq-wrap=""), its short ones - a name, a slug - kept on one line; only
  // where that does not fit either does every column wrap ("all"): "chrome-devtools-mcp" broke at its hyphens while the sentences beside it had room
  // (the owner's morning report, 2026-12-08)
  // ...and where even that is wider than its box, it is STACKED (2026-12-08, his morning report in a 420 px card: scrolled, its column of sentences
  // hidden at the right and every row tall with it): a block a row, its first cell its head, each other cell under it as "Header: value", wrapped
  // at its words - nothing hidden, nothing broken, never sideways. Measured as a table each run, so a box that widens draws a table again
  const over = (x) => x.t.offsetWidth > x.wrap.clientWidth + 1;
  let wide = ts.filter(over); wide.forEach((x) => { x.wrap.dataset.tqWrap = ""; });
  wide = wide.filter(over); wide.forEach((x) => { x.wrap.dataset.tqWrap = "all"; });
  wide.filter(over).forEach(({ wrap, rows, texts }) => {
    const head = texts[0] || [];
    // ...a first column of numbers (a rank, a row's #) heads its block with the cell after it: "1. northwind/ledger"
    const rank = texts.slice(1).every((r) => NUM.test(r[0] ?? ""));
    rows.slice(1).forEach((r) => [...r.cells].forEach((c, i) => { c.setAttribute?.("data-tq-head", head[i] || ""); if (rank && !i) c.setAttribute?.("data-tq-rank", ""); else c.removeAttribute?.("data-tq-rank"); }));
    wrap.dataset.tqFit = "stack";
  });
  ts.forEach((x) => { if (x.nums) markWith(x.rows, numsOf(x.texts)); });
  return ts;
}

// ...WHAT A TABLE CAME TO IS KEPT (the owner, 2026-12-15: "opening a task must be just a read and a draw"): by its words and its box's width, every
// mark and width the fit set - a table drawn again (the task opened again, its row back on screen) is given them, nothing measured
const kept = new Map(), KEEP = 500;
const keyOf = (wrap, t, w) => `${w}|${wrap.className}|${t.textContent}`;
const MARKS = ["data-tq-short", "data-tq-head", "data-tq-rank"];
const planOf = ({ wrap, rows }) => ({ data: { ...wrap.dataset }, cells: rows.map((r) => [...r.cells].map((c) => [MARKS.map((k) => c.getAttribute(k)),
  c.style?.getPropertyValue("--tq-read") || "", c.classList.contains("n")])) });
const give = (wrap, t, { data, cells }) => {
  for (const k of ["tqCols", "tqFit", "tqWrap"]) { if (k in data) wrap.dataset[k] = data[k]; else delete wrap.dataset[k]; }
  [...t.rows].forEach((r, i) => [...r.cells].forEach((c, j) => { const [at, read, n] = cells[i]?.[j] || [[], "", false];
    MARKS.forEach((k, m) => { if (at[m] == null) c.removeAttribute(k); else c.setAttribute(k, at[m]); });
    if (read) c.style.setProperty("--tq-read", read); else c.style.removeProperty("--tq-read"); c.classList.toggle("n", n); }));
};
// ...fit as it is laid out, and only then: ONE watcher for every table (a ResizeObserver tells each box's size once it is laid out, before it is
// painted - a row the browser skips, far off screen, is not laid out and not measured), each time a box's width changes (the chat narrowed,
// the browser pane opened beside it); every table it tells of at once, fit together - or given what it came to before
const watched = new Map();
// ...THE WATCHER STANDS BEFORE ANY CHAT'S OWN (made as the page loads, never at the first table): observers are told in the order they were made,
// so every table is fit before a chat reads where its rows came to (GeneralWorkspace) - made at the first table of a chat whose rows are drawn
// after it opened (lateRows.js), the chat read a table not fit yet, and what he was reading moved by the difference a frame later
const ro = typeof ResizeObserver === "undefined" ? null : new ResizeObserver((es) => fitThese(es.map((e) => e.target).filter((w) => watched.get(w)?.last !== w.clientWidth)));
const fitThese = (wraps, fresh = false) => {
  const due = [], seen = wraps.map((wrap) => [wrap, watched.get(wrap), wrap.querySelector("table"), wrap.clientWidth]).filter(([, x, t]) => x && t);
  for (const [wrap, x, t, w] of seen) { const key = keyOf(wrap, t, w), plan = !fresh && kept.get(key);
    x.last = w; x.key = key;
    if (plan) give(wrap, t, plan); else due.push([wrap, x.nums]); }
  if (!due.length) return;
  for (const f of fitAll(due)) { const k = watched.get(f.wrap)?.key; if (!k) continue;
    kept.delete(k); kept.set(k, planOf(f)); if (kept.size > KEEP) kept.delete(kept.keys().next().value); }
};
const watch = (wrap, nums) => {
  if (!ro) { fitAll([[wrap, nums]]); return () => {}; }
  watched.set(wrap, { nums, last: null, key: "" }); ro.observe(wrap);
  return () => { watched.delete(wrap); ro.unobserve(wrap); };
};
// ...and its font loaded after it was first fit: every table measured again, once
let fonts = false;
const afterFonts = () => { if (fonts || typeof document === "undefined" || !document.fonts?.ready) return; fonts = true;
  if (document.fonts.status !== "loaded") document.fonts.ready.then(() => { kept.clear(); fitThese([...watched.keys()].filter((w) => watched.get(w).last != null), true); }); };

// `nums`: its columns of numbers right-aligned (markNums), set as it is fit
export function useTableFit(ref, deps = [], nums = false) {
  useLayoutEffect(() => {
    const wrap = ref.current;
    if (!wrap?.querySelector("table")) return undefined;
    afterFonts();
    return watch(wrap, nums);
  }, deps);    // eslint-disable-line react-hooks/exhaustive-deps
}
