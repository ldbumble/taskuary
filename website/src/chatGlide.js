// THE CHAT MAKES ROOM IN ONE GLIDE, NEVER A SNAP (the owner, 2026-12-24: "don't jump it"; 2026-12-25, of the landing: "very, very clean"): held at its
// end, everything he was reading went up a line or a card in a single frame as a line of his, or the agent's answer, came in under it. The chat is
// still placed at once, by the rules it had (GeneralWorkspace, chatStream) - what is drawn starts where it stood and glides there, so nothing that
// reads a place waits for it. Painted only: the rows are moved inside a sheet that is clipped at the scroller's end (.tq-sheet), so the chat is
// never a pixel longer for it
export const EASE = "cubic-bezier(.3, .3, .15, 1)", LAND = 850, STEP = 360; const FAR = 260;      // ms, ms, px
const calm = () => typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
const gliders = new WeakMap();
export const gliderOf = (view) => gliders.get(view) || null;

// `riders`: what flies over the chat and lands on a row of it (landLine): placed on that row, and carried by the same glide
export const glider = (view, conv, { find = (el) => (el?.isConnected ? el : null), riders = () => [] } = {}) => {
  let runs = [], mark = null, until = -Infinity, off = null;      // `off`: how far it was from its place as the glide was put off (bare)
  // ...the last row that is drawn: one not born yet stands in the page and has no place on it
  const foot = () => [...conv.querySelectorAll("[data-tq-item]")].findLast((r) => r.getClientRects().length) || null;
  // Sending a reply can remove the banner above the chat while the scroll offset
  // changes. Animate only the distance the row actually moved on screen.
  const top = (el) => el.getBoundingClientRect().top;
  // ...what is laid out, whatever is painted: every place is read with the glide off, and it goes on where it was
  const painted = () => { if (!runs.length) return 0; const m = /matrix\(([^)]*)\)/.exec(getComputedStyle(conv).transform || ""); return m ? Number(m[1].split(",")[5]) || 0 : 0; };
  const left = () => (off ?? painted());
  const bare = (f) => { if (off != null) return f(); const was = runs, on = was.map((a) => a.effect?.target); off = painted(); was.forEach((a) => { if (a.effect) a.effect.target = null; });
    try { return f(); } finally { off = null; if (was === runs) was.forEach((a, i) => { if (a.effect) a.effect.target = on[i]; }); } };
  const stop = () => { runs.forEach((a) => a.cancel()); runs = []; };
  const go = (by) => {
    if (!conv.animate || calm()) return;
    const now = performance.now(), from = Math.max(-FAR, Math.min(FAR, left() + by)), over = Math.max(now < until ? LAND : STEP, runs.length ? (runs[0].effect.getTiming().duration - (runs[0].currentTime || 0)) : 0);
    stop();
    if (Math.abs(from) < 1) return;
    const mine = [conv, conv.nextElementSibling, ...riders()].filter(Boolean).map((el) => el.animate([{ transform: `translateY(${from}px)` }, { transform: "none" }], { duration: over, easing: EASE }));
    runs = mine; if (off != null) off = from; mine[0].onfinish = () => { if (runs === mine) runs = []; };
  };
  const g = { bare, left, stop, go,
    // ...he sent a line: what makes room for it moves in step with its rise
    lands: () => { until = performance.now() + 250; },
    landing: () => performance.now() < until,
    // ...where the last row stands now, and - `moves` - how far that carried it since the last look
    look: (moves = false) => bare(() => { const was = mark, el = was && find(was.el); mark = ((r) => (r ? { el: r, y: top(r) } : null))(foot()); return moves && el?.getClientRects().length ? was.y - top(el) : 0; }),
    // ...HIS OWN SCROLL TAKES IT AS IT IS SEEN: what is left of the glide is given to the scroller, and nothing under his finger moves by itself
    yield: () => { const by = left(); until = -Infinity; stop(); if (by) view.scrollTop -= by; return by; },
    end: () => { stop(); gliders.delete(view); } };
  gliders.set(view, g);
  return g;
};
