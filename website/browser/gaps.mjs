/* EMPTY SPACE IN A BOX, FOUND BY MEASURING (the owner's screenshot, round 35: a 12-line diff stood in a fixed-height file box, a blank band
   between its lines and "Show all" - every assertion passed and nobody saw it). For every card, file box, view and turn frame on the screen:
   where its drawn content ends against where its box ends. A box whose content stops more than `px` above its bottom, or leaves more than
   `frac` of it blank, is a finding - written to the run's report by the recorder (gaps.txt) and the card gallery (README.txt), so every walk
   and UI fix sees it. A box that scrolls is full by definition; a frame (an iframe's page) cannot be read and counts as filled. */
export const BOXES = [".tq-turn-frame", "[data-tq-turn-file]", ".tq-published-page > :not(.tq-published-row)", "[data-tq-review-card]", "[data-tq-card-view]",
  "[data-tq-held-steps]", "[data-tq-passed]", "[data-tq-task-page] [data-tq-fyi]", ".tq-published-textview"].join(", ");

// runs in the page: plain DOM, no imports
function measure({ sel, px, frac }) {
  const seen = (r) => r.width > 0 && r.height > 0, name = (e) => `${e.tagName.toLowerCase()}${e.className && typeof e.className === "string" ? "." + e.className.trim().split(/\s+/).slice(0, 2).join(".") : ""}`
    + [...e.attributes].filter((a) => a.name.startsWith("data-tq-")).slice(0, 2).map((a) => `[${a.name}${a.value ? `=${a.value.slice(0, 30)}` : ""}]`).join("");
  const LEAF = "img, video, canvas, svg, iframe, input, textarea, select, button, hr, progress, [role=progressbar]";
  const out = [];
  for (const e of document.querySelectorAll(sel)) {
    const b = e.getBoundingClientRect(), cs = getComputedStyle(e);
    if (!seen(b) || b.height < 60 || cs.visibility === "hidden") continue;
    if (e.scrollHeight > e.clientHeight + 2 && /auto|scroll/.test(cs.overflowY)) continue;
    let bottom = b.top + (parseFloat(cs.borderTopWidth) || 0) + (parseFloat(cs.paddingTop) || 0);
    const w = document.createTreeWalker(e, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT, { acceptNode: (n) => n.nodeType === 1 && getComputedStyle(n).visibility === "hidden"
      ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT });
    for (let n = w.nextNode(); n; n = w.nextNode()) {
      if (n.nodeType === 3) { if (!n.textContent.trim()) continue; const r = document.createRange(); r.selectNodeContents(n);
        for (const x of r.getClientRects()) if (seen(x)) bottom = Math.max(bottom, Math.min(x.bottom, b.bottom)); continue; }
      const c = getComputedStyle(n);
      if (n.matches("svg *")) continue;
      // ...a thing drawn by itself - a picture, a control, a small filled or bordered mark (a chip, a rule) - is content to its own edge; a
      // larger box is walked into, never counted whole, or a fixed-height body with a border would count its own blank as content
      const r = n.getBoundingClientRect(), mark = r.height < 60 && (c.backgroundColor !== "rgba(0, 0, 0, 0)" || parseFloat(c.borderBottomWidth) > 0 || c.backgroundImage !== "none");
      if ((n.matches(LEAF) || mark) && seen(r)) bottom = Math.max(bottom, Math.min(r.bottom, b.bottom));
    }
    const inner = b.bottom - (parseFloat(cs.borderBottomWidth) || 0) - (parseFloat(cs.paddingBottom) || 0), gap = Math.round(inner - bottom);
    if (gap > px || (gap > 24 && gap / b.height > frac)) out.push({ box: name(e), height: Math.round(b.height), gap, at: Math.round(b.top) });
  }
  // ...a box inside one already flagged for the same blank is the same finding: the innermost is kept
  return out.filter((g) => !out.some((o) => o !== g && o.height < g.height && o.gap >= g.gap - 4 && o.at >= g.at && o.at + o.height <= g.at + g.height + 1));
}

export const gaps = (page, { px = 120, frac = 0.4, sel = BOXES } = {}) => page.evaluate(measure, { sel, px, frac }).catch((e) => [{ box: `NOT MEASURED - ${e.message.slice(0, 120)}`, height: 0, gap: 0, at: 0 }]);
export const gapWords = (list) => list.length ? list.map((g) => `EMPTY SPACE ${g.gap}px of ${g.height}px at y=${g.at}: ${g.box}`).join("\n") : "no empty space over the threshold";
