/* A CARD MEASURED TO THE PIXEL (the owner, 2026-12-14, of an email card: "this is not pixel perfect. extra space on bottom"). For every ticket
   and question card on the screen, what a reader's eye catches and an assertion never did:
   - the action bar: the room over its controls against the room under them, and nothing of the card left blank under its last control;
   - the stub: a name, an address or a value on more than one line (a word alone on a line of its own);
   - the grid: the stub's kind and the content's title on one top line, every line of a fact on one left edge, a Remove centred on its line,
     the stub and the content ending together at the bar's rule.
   Runs in the page (plain DOM, no imports): `pixels(page)` answers a list of findings in words, empty where the card is right. Used by the card
   gallery (PIXELS=1) and read into its README.txt beside each shot. */
function measure() {
  const out = [], r = (e) => e.getBoundingClientRect(), seen = (e) => { const b = r(e); return b.width > 0 && b.height > 0 && getComputedStyle(e).visibility !== "hidden"; };
  const px = (v) => Math.round(v * 10) / 10;
  // ...the boxes of the text an element holds (its own words, never a button's box beside them)
  const texts = (e) => { const out = [], w = document.createTreeWalker(e, NodeFilter.SHOW_TEXT); for (let n = w.nextNode(); n; n = w.nextNode()) { if (!n.textContent.trim()) continue;
    const g = document.createRange(); g.selectNodeContents(n); out.push(...[...g.getClientRects()].filter((x) => x.width > 0.5)); } return out; };
  const lines = (e) => texts(e).map((x) => x.bottom).sort((a, b) => a - b).reduce((n, y, i, all) => n + (i && y - all[i - 1] < 3 ? 0 : 1), 0);
  // ...where a line of words stands to the eye: its baseline, and the top of its capitals (the font's own metrics, read by a canvas)
  const cv = document.createElement("canvas").getContext("2d"), font = (e) => { const c = getComputedStyle(e); cv.font = `${c.fontWeight} ${c.fontSize} ${c.fontFamily}`; return cv; };
  const base = (e) => { const m = font(e).measureText("H"), box = e.matches("textarea, input") ? e : e.querySelector("textarea, input");
    // ...a box he types in holds no text node: its first line is its padding, then the line's half-leading, then the font's ascent
    if (box) { const c = getComputedStyle(box), lh = parseFloat(c.lineHeight) || parseFloat(c.fontSize) * 1.2, fm = font(box).measureText("H");
      return r(box).top + parseFloat(c.borderTopWidth) + parseFloat(c.paddingTop) + (lh - fm.fontBoundingBoxAscent - fm.fontBoundingBoxDescent) / 2 + fm.fontBoundingBoxAscent; }
    const t = texts(e)[0]; return t ? t.top + m.fontBoundingBoxAscent : r(e).bottom; };
  const capTop = (e) => { const box = e.matches("textarea, input") ? e : e.querySelector("textarea, input") || e; return base(e) - font(box).measureText("H").actualBoundingBoxAscent; };
  // ...the foot of what an element draws: its words, its pictures and controls, a filled mark - nothing for an empty or unseen box
  const drawn = (e) => { let b = -Infinity; for (const t of texts(e)) b = Math.max(b, t.bottom);
    for (const n of e.querySelectorAll("img, svg, video, canvas, button, input, textarea, select, iframe, [role=progressbar]")) if (seen(n) && !n.closest("[aria-hidden=true]")) {
      // ...a box he types in ends where its words do: its padding is room, not ink
      const c = n.matches("textarea, input") && getComputedStyle(n); b = Math.max(b, r(n).bottom - (c ? parseFloat(c.paddingBottom) + parseFloat(c.borderBottomWidth) : 0)); }
    // ...and a filled box (a block of code, a chip) is drawn to its own edge
    for (const n of e.querySelectorAll("*")) { if (!seen(n) || n.closest("[aria-hidden=true], .MuiInputBase-root")) continue; const c = getComputedStyle(n);
      if (c.backgroundColor !== "rgba(0, 0, 0, 0)" && c.backgroundColor !== "transparent") b = Math.max(b, r(n).bottom); }
    return b; };
  const cards = [...document.querySelectorAll(".tq-turn-frame.tq-tk, .tq-turn-frame.tq-qc")].filter((c) => seen(c) && !c.parentElement.closest(".tq-turn-frame.tq-tk-set .tq-turn-frame"));
  cards.forEach((c, i) => {
    const say = (w) => out.push(`card ${i + 1} (${c.getAttribute("data-tq-review-kind") || c.className.split(" ").find((k) => k.startsWith("tq-") && k !== "tq-turn-frame") || "card"}): ${w}`);
    // ...the card's own room at its foot counts as the bar's (a question card's bar sits in its 28px padding, a ticket's has its own)
    const cb = r(c), bw = (parseFloat(getComputedStyle(c).borderBottomWidth) || 0) + (parseFloat(getComputedStyle(c).paddingBottom) || 0);
    // THE BAR: its room over and under its controls the same; the card ending where the bar (or what stands under it: a reason) ends
    const after = (bb) => [...c.children].filter((e) => seen(e) && r(e).top >= bb.bottom - 1 && drawn(e) > -Infinity);
    for (const bar of c.querySelectorAll(":scope > .tq-tk-bar, :scope > [data-tq-after].tq-tk-bar")) {
      if (!seen(bar)) continue;
      const bb = r(bar), cs = getComputedStyle(bar), top = bb.top + (parseFloat(cs.borderTopWidth) || 0);
      const ctl = [...bar.querySelectorAll("button, .tq-tk-result, [role=button], .tq-tk-when")].filter((e) => seen(e) && !e.closest("[data-tq-kept-row], [aria-hidden=true]") && r(e).height > 8);
      if (!ctl.length) continue;
      const hi = Math.min(...ctl.map((e) => r(e).top)), lo = Math.max(...ctl.map((e) => r(e).bottom)), over = hi - top, under = bb.bottom - lo + (after(bb).length ? 0 : bw);
      if (Math.abs(over - under) > 1.5) say(`bar: ${px(over)}px over its controls, ${px(under)}px under them`);
      // ...and under the bar only what is drawn: a reason, a line - a box that holds nothing seen is blank card
      const ink = after(bb).map(drawn).filter((y) => y > -Infinity);
      const end = ink.length ? Math.max(...ink) + 14 : bb.bottom;
      if (cb.bottom - bw - end > 1.5) say(`${px(cb.bottom - bw - end)}px of blank card under its last row`);
    }
    // THE STUB: every name, address and value on one line
    const stub = c.querySelector(":scope > .tq-tk-cols > .tq-tk-stub");
    if (stub) {
      for (const e of stub.querySelectorAll(".tq-tk-name, .tq-tk-addr, .tq-tk-label, .tq-tk-kind > b")) if (seen(e) && lines(e) > 1) say(`stub: "${e.textContent.trim()}" wraps onto ${lines(e)} lines`);
      for (const e of stub.querySelectorAll(".tq-tk-name, .tq-tk-addr")) if (seen(e) && e.scrollWidth > e.clientWidth + 1 && !e.title && !e.closest("[title]")) say(`stub: "${e.textContent.trim()}" is cut with no title to read it whole`);
      // ...one left edge: a fact's label and every line under it
      for (const f of stub.querySelectorAll(".tq-tk-fact")) {
        const xs = [...f.querySelectorAll(".tq-tk-label, .tq-tk-name, .tq-tk-addr, .tq-tk-val")].filter(seen).map((e) => { const g = document.createRange(); g.selectNodeContents(e);
          const q = [...g.getClientRects()].filter((x) => x.width > 0.5); return q.length ? Math.min(...q.map((x) => x.left)) : r(e).left; });
        if (xs.length > 1 && Math.max(...xs) - Math.min(...xs) > 1) say(`stub: the lines of ${f.querySelector(".tq-tk-label")?.textContent.trim() || "a fact"} start ${px(Math.min(...xs))} to ${px(Math.max(...xs))}px - not one edge`);
        // ...a press at the label's end (Change, Bcc, Add) on the label's own baseline
        const lab = f.querySelector(".tq-tk-label");
        for (const e of [...(f.querySelector(".tq-tk-label-row")?.querySelectorAll("[data-tq-to-change], [data-tq-cc-add], [data-tq-add-bcc], [data-tq-add-cc]") || [])].filter(seen))
          if (lab && Math.abs(base(e) - base(lab)) > 1) say(`stub: "${e.textContent.trim()}" stands ${px(base(e) - base(lab))}px off the ${lab.textContent.trim()} label's baseline`);
        // ...a Remove centred on the line it removes
        for (const x of f.querySelectorAll("button[aria-label^='Remove']")) { if (!seen(x)) continue; const line = x.closest(".tq-tk-addr, .tq-tk-name, [data-tq-person-line]"); if (!line) continue;
          const txt = line.querySelector(".tq-tk-clip") || line, g = document.createRange(); g.selectNodeContents(txt); const q = [...g.getClientRects()].filter((y) => y.width > 0.5);
          if (!q.length) continue; const mid = (q[0].top + q[0].bottom) / 2, xm = (r(x).top + r(x).bottom) / 2;
          if (Math.abs(mid - xm) > 1.5) say(`stub: the ✕ beside "${txt.textContent.trim()}" stands ${px(xm - mid)}px off its line's middle`); }
      }
      // ...THE TOP LINE: the stub's kind and the content's first line start together
      const main = c.querySelector(":scope > .tq-tk-cols > .tq-tk-main"), kind = stub.querySelector(".tq-tk-kind"), cols = c.querySelector(":scope > .tq-tk-cols");
      const first = main && [...main.querySelectorAll("[data-tq-card-head], [data-tq-card-why], [data-tq-act-text], [data-tq-sent-text], textarea, p, img")].find(seen);
      const stacked = cols && getComputedStyle(cols).flexDirection === "column";
      if (!stacked && kind && first) { const t = first.querySelector(".tq-tk-title, [data-tq-review-label]") || first, k = capTop(kind.querySelector("b")), tt = capTop(t);
        if (Math.abs(k - tt) > 1) say(`the stub's kind's capitals start ${px(k - cb.top)}px down, the content's first line's ${px(tt - cb.top)}px`); }
      // ...the content's last line its column's own room off the bar - never a box's padding more (a draft's MUI box stood 16.5px under its words)
      // ...unless the stub is the taller column and holds it open
      const held = !stacked && drawn(stub) + parseFloat(getComputedStyle(stub).paddingBottom) >= r(cols).bottom - 2;
      if (main && !held) { const pb = parseFloat(getComputedStyle(main).paddingBottom), gap = r(main).bottom - drawn(main);
        if (gap - pb > 6) say(`the content's last line stands ${px(gap)}px over its column's foot, ${px(pb)}px its own room`); }
      // ...the stub and the content end together, at the bar's rule
      if (!stacked && main) { const sb = r(stub).bottom, mb = r(main).bottom, cl = r(cols).bottom; if (Math.abs(sb - cl) > 1 || Math.abs(mb - cl) > 1) say(`the stub ends ${px(cl - sb)}px and the content ${px(cl - mb)}px above the bar`); }
    }
  });
  return out;
}
export const pixels = (page) => page.evaluate(measure);
