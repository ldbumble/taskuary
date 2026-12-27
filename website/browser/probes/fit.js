// WHAT IS DRAWN BADLY INSIDE A BOX (the owner, 2026-12-07: "agents saying weird things, displaying images/emails with white space or with weird
// scroll bars"): measured on whatever page stands - his real chats in the real-data audit (real-audit.mjs) - never judged by a scene's script.
//   inner-scroll   a box that scrolls inside something that already scrolls (a scrollbar in the chat); -x where it scrolls sideways
//   clipped        words a box cuts off past its edge with no way to the rest;  clamped - a line clamp with no "more" beside it
//   image-blank    a picture drawn in a box much bigger than the picture (empty bands round it); image-stretched, broken-image
//   spill          a thing that runs out past the side of the card it stands in
// Each finding's element is marked [data-audit-flag=n] for its screenshot. `root`: where to look; `px`: the blank a picture may leave.
(({ root = "[data-tq-task-page] .tq-aui-viewport", px = 40, max = 60 } = {}) => {
  const R = Math.round, out = [], seen = (r) => r.width > 1 && r.height > 1;
  for (const e of document.querySelectorAll("[data-audit-flag]")) e.removeAttribute("data-audit-flag");
  const name = (e) => `${e.tagName.toLowerCase()}${typeof e.className === "string" && e.className.trim() ? "." + e.className.trim().split(/\s+/).filter((c) => !/^css-/.test(c)).slice(0, 2).join(".") : ""}`
    + [...e.attributes].filter((a) => a.name.startsWith("data-tq-")).slice(0, 2).map((a) => `[${a.name}${a.value ? `=${a.value.slice(0, 24)}` : ""}]`).join("");
  const CARD = "[data-tq-review-card], [data-tq-card-view], [data-tq-passed], [data-tq-held-steps], .tq-turn-frame, [data-tq-turn-file]";
  const holder = (e) => { const c = e.closest(CARD), i = e.closest("[data-tq-item]");
    return { card: c ? name(c) : "", item: i ? i.getAttribute("data-tq-item") : "" }; };
  const scrolls = (cs, ax) => /auto|scroll/.test(cs[ax]);
  const hidden = (e, cs) => cs.display === "none" || cs.visibility === "hidden" || e.closest('[aria-hidden="true"], details:not([open]) > :not(summary)');
  // ...a way to the rest beside the cut: a button or a link in the box or its parent that is not the box's own words
  // ArrivedWords renders a separate toggle immediately after each clamped quote or body.
  const usable = (b) => !b.matches(':disabled, [aria-disabled="true"], [aria-expanded="true"]')
    && seen(b.getBoundingClientRect()) && !hidden(b, getComputedStyle(b));
  const titled = (e) => {
    const title = e.closest("[title]")?.getAttribute("title");
    if (!title) return false;
    const words = (e.innerText || e.textContent || "").trim().replace(/\s+/g, " ");
    return !!words && title.replace(/\s+/g, " ").includes(words);
  };
  const controls = (button, e) => {
    const ids = button.getAttribute("aria-controls")?.trim();
    return !ids || ids.split(/\s+/).some(id => document.getElementById(id)?.contains(e));
  };
  const more = (e) => e.matches(".tq-aui-arrived-words, .tq-aui-arrived-reply")
    ? e.nextElementSibling?.matches('button[data-tq-arrived-expand]') && usable(e.nextElementSibling)
    : titled(e) || [e.parentElement, e.parentElement && e.parentElement.parentElement].some((p) => p && [...p.querySelectorAll("button, a, [role=button], summary")]
    .some((x) => !e.contains(x) && /\b(?:more|all|expand|show|open|full|lines)\b/i.test(x.innerText || x.getAttribute("aria-label") || "") && controls(x, e) && usable(x)));
  const text = (e) => [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
  let n = 0;
  const add = (kind, e, said) => { if (out.length >= max) return; const b = e.getBoundingClientRect(); e.setAttribute("data-audit-flag", ++n);
    out.push({ kind, el: name(e), ...holder(e), said, flag: n, box: [R(b.left), R(b.top), R(b.width), R(b.height)], words: (e.innerText || e.alt || "").trim().slice(0, 80).length }); };
  for (const v of document.querySelectorAll(root)) {
    for (const e of v.querySelectorAll("*")) {
      const b = e.getBoundingClientRect(); if (!seen(b)) continue;
      const cs = getComputedStyle(e); if (hidden(e, cs)) continue;
      const inside = () => { for (let p = e.parentElement; p; p = p.parentElement) { const c = getComputedStyle(p); if (scrolls(c, "overflowY") || p === v && v.matches(".tq-aui-viewport")) return true; } return false; };
      if (e.matches("textarea, input, select, .xterm, .xterm *")) continue;           // a box he types in or a terminal scrolls by design
      if (scrolls(cs, "overflowY") && e.scrollHeight > e.clientHeight + 2 && inside()) add("inner-scroll", e, `${e.scrollHeight} px of content in a ${e.clientHeight} px box that scrolls`);
      else if (scrolls(cs, "overflowX") && e.scrollWidth > e.clientWidth + 2) add("inner-scroll-x", e, `${e.scrollWidth} px wide content in a ${e.clientWidth} px box that scrolls sideways`);
      const clamp = cs.webkitLineClamp && cs.webkitLineClamp !== "none";
      if (clamp && e.scrollHeight > e.clientHeight + 2 && !more(e)) add("clamped", e, `cut at ${cs.webkitLineClamp} lines (${e.scrollHeight} px of ${e.clientHeight}) with no way to the rest`);
      else if (!clamp && /hidden|clip/.test(cs.overflowY) && e.scrollHeight > e.clientHeight + 8 && e.clientHeight > 16 && (text(e) || e.querySelector("p, li, pre, td, span")) && !more(e))
        add("clipped", e, `${e.scrollHeight - e.clientHeight} px of its content cut off below (box ${e.clientHeight} px, overflow ${cs.overflowY})`);
      else if (/hidden|clip/.test(cs.overflowX) && cs.textOverflow !== "ellipsis" && e.scrollWidth > e.clientWidth + 8 && e.clientWidth > 40 && text(e))
        add("clipped", e, `${e.scrollWidth - e.clientWidth} px of its words cut off at the side`);
      if (e.tagName === "IMG") {
        // ...a picture from off this computer is the runner's to block (harness.mjs lets no request out): never the product's broken picture
        if (e.complete && !e.naturalWidth) { const src = e.getAttribute("src") || "", off = /^https?:/i.test(src) && new URL(src, location.href).origin !== location.origin;
          if (!off) add("broken-image", e, `picture did not load: ${src.slice(0, 60)}`); continue; }
        if (!e.naturalWidth) continue;
        const fit = cs.objectFit, ar = e.naturalWidth / e.naturalHeight, w = e.clientWidth, h = e.clientHeight;
        if (/contain|scale-down/.test(fit)) {
          const dw = Math.min(w, h * ar, fit === "scale-down" ? e.naturalWidth : 1e9), dh = Math.min(h, w / ar, fit === "scale-down" ? e.naturalHeight : 1e9);
          const band = Math.max(h - dh, w - dw); if (band > px) add("image-blank", e, `${R(dw)}x${R(dh)} picture in a ${w}x${h} box: ${R(band)} px empty`);
        } else if (fit === "fill" && Math.abs(w / h / ar - 1) > 0.08 && w > 24) add("image-stretched", e, `${e.naturalWidth}x${e.naturalHeight} picture drawn ${w}x${h}`);
        // ...a box that holds only this picture, much taller than it
        const p = e.parentElement, pb = p && p.getBoundingClientRect();
        if (p && p.children.length === 1 && !p.innerText.trim() && pb.height - b.height > 120 && !p.matches(CARD)) add("image-blank", p, `holds one ${R(b.width)}x${R(b.height)} picture in ${R(pb.width)}x${R(pb.height)}`);
      }
    }
    // ...and what runs out past the side of its own card, where nothing clips it
    for (const c of v.querySelectorAll(CARD)) {
      const cb = c.getBoundingClientRect(); if (!seen(cb) || c.parentElement && c.parentElement.closest(CARD)) continue;
      const far = [...c.querySelectorAll("*")].find((e) => { const b = e.getBoundingClientRect(); if (!seen(b) || b.right <= cb.right + 2) return false;
        for (let p = e.parentElement; p && p !== c; p = p.parentElement) { const s = getComputedStyle(p); if (s.overflowX !== "visible") return false; } return !hidden(e, getComputedStyle(e)); });
      if (far) add("spill", far, `runs ${R(far.getBoundingClientRect().right - cb.right)} px past the right of its card`);
    }
  }
  return out;
})
