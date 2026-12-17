// A CARD TALLER THAN THE CHAT, SCROLLED SO IT SPANS THE CHAT'S TOP: where its sticky head stands then (screen rule truth.sticky_head_pinned:
// pinned at the chat's top). `sel`: the cards to look among; `i`: which of them (none given: the first that is taller than the chat).
// -> { card, card_top, head_top, pad, own } or null where there is no such card; `own`: the head's place in the card unpinned (under a narrow
// ticket's stub), the least it can stand below the card's top.
(async ({ sel, i = null }) => {
  const all = [...document.querySelectorAll(sel)], view = (c) => c && c.closest(".tq-aui-viewport");
  const c = i === null ? all.find((c) => view(c) && c.querySelector("[data-tq-card-head]") && c.getBoundingClientRect().height > view(c).getBoundingClientRect().height) : all[i];
  const v = view(c), h = c && c.querySelector("[data-tq-card-head]");
  if (!c || !v || !h) return null;
  const vr = v.getBoundingClientRect(), r = c.getBoundingClientRect(); if (r.height <= vr.height) return null;
  v.scrollTop += (r.top - vr.top) + r.height / 2 - vr.height / 2; await new Promise((ok) => setTimeout(ok, 250));
  const b = c.getBoundingClientRect(), hb = h.getBoundingClientRect();
  const was = h.style.position; h.style.position = "static"; const own = Math.round(h.getBoundingClientRect().top - c.getBoundingClientRect().top); h.style.position = was;
  return { card: c.getAttribute("data-tq-review-card") || "", card_top: Math.round(b.top - vr.top), head_top: Math.round(hb.top - vr.top), own,
           pad: parseFloat(getComputedStyle(v).paddingTop) || 0 };
})
