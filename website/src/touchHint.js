// ONE HINT, FOR A HAND, A MOUSE AND THE KEYBOARD. A hint is a control's `title` said in the app's own dark bubble (HINT: the Tooltip's own look, theme.jsx).
// ON A LONG PRESS (owner-approved, 2026-10-20): on a touch screen a tap opened a tooltip over the drawer it
// had just opened (2026-10-19 UI walk), so the theme turned them off for touch - and with them every hint a phone had, the `title`s
// included, which a touch screen never shows. A finger held still on a control for HOLD_MS now shows that control's hint, and the
// press is a question, not a press: the click its release would fire is swallowed. A tap is a tap, exactly as before.
// UNDER A MOUSE (2026-12-31): some two hundred plain elements carry a bare `title`, and the browser drew each in its own box beside the app's Tooltips. The pointer
// resting on one shows the same bubble, and the browser's box never comes: while it is there the title stands empty (which also stops the browser reaching for
// an outer one), its words lent to `aria-label` or `aria-description` so a screen reader is told the same, and it is put back as the pointer leaves
// FROM THE KEYBOARD it shows only where Tab has just landed - never on a focus the page moved by itself
export const HOLD_MS = 500, SLOP = 10, SHOW_MS = 1800;
// a mouse's: how long it rests first (the Tooltip's own, theme.jsx), how long once a hint has just been up beside it, and the gap under the control
export const REST_MS = 350, NEXT_MS = 80, NEAR_MS = 500, GAP = 14;
export const HINT = { backgroundColor: "var(--tq-text, #262521)", color: "var(--tq-canvas, #f6f4f1)", fontSize: 11.5, fontWeight: 500, lineHeight: 1.45, borderRadius: 6, padding: "6px 10px",
  maxWidth: 300, overflowWrap: "anywhere" };
const NOT = "input, textarea, select, [contenteditable=''], [contenteditable='true'], .xterm";
// the words: a titled element's title, else a control's own name (MUI's Tooltip hands a string title to its child as aria-label)
export const hintOf = (el) => {
  if (!el?.closest || el.closest(NOT)) return "";
  const h = el.closest("[title]") || el.closest("button[aria-label], a[aria-label], [role='button'][aria-label], [role='option'][aria-label]");
  return h ? String(h.getAttribute("title") || h.getAttribute("aria-label") || "").trim() : "";
};
// where the bubble goes: above the finger, kept on the screen
export const placeHint = (at, w, h, vw) => {
  const left = Math.max(8, Math.min(vw - w - 8, at.x - w / 2)), above = at.y - h - 28;
  return { left, top: above >= 8 ? above : at.y + 28 };
};
// ...and a mouse's: centred under the control, as a Tooltip is, over it where the screen ends. Something wide or tall - a row, a card - has it by the pointer
export const placeUnder = (box, at, w, h, vw, vh) => {
  const wide = at && box.width > 240, tall = at && box.height > 64;
  const x = wide ? at.x : box.left + box.width / 2, top = tall ? at.y - 6 : box.top, bottom = tall ? at.y + 10 : box.bottom;
  const under = bottom + GAP, over = top - GAP - h;
  return { left: Math.max(8, Math.min(vw - w - 8, x - w / 2)), top: under + h <= vh - 8 || over < 8 ? Math.max(8, Math.min(under, vh - h - 8)) : over };
};
const TIP = ".MuiTooltip-popper", CONTROL = "button, a[href], [role='button'], [role='option'], [role='tab'], [role='menuitem'], [role='switch'], [role='checkbox']";
// ...what a screen reader calls it without its title
const named = (el) => el.hasAttribute("aria-label") || el.hasAttribute("aria-labelledby") || !!el.labels?.length || !!el.getAttribute("alt") || !!el.textContent?.trim();
export const installTouchHints = (doc = globalThis.document, { hold = HOLD_MS, rest = REST_MS, timers = globalThis } = {}) => {
  if (!doc || doc.__tqTouchHints) return () => {};
  doc.__tqTouchHints = true;
  let timer = 0, gone = 0, at = null, shown = null, swallow = false;
  let on1 = null, tabbed = false, last = -Infinity, hand = null;   // on1: what the mouse is on - { el, key, text, lent, mo }; hand: where it was last
  const now = () => (timers.performance || globalThis.performance).now();
  const hide = () => { timers.clearTimeout(gone); if (shown) last = now(); shown?.remove(); shown = null; };
  const cancel = () => { timers.clearTimeout(timer); timer = 0; at = null; };
  const show = (text, place) => {
    hide();
    const el = doc.createElement("div"), win = doc.defaultView || {}, px = (v) => (typeof v === "number" ? `${v}px` : v);
    el.className = "tq-touch-hint"; el.setAttribute("role", "tooltip"); el.textContent = text;
    Object.assign(el.style, { ...HINT, fontSize: px(HINT.fontSize), borderRadius: px(HINT.borderRadius), lineHeight: String(HINT.lineHeight), fontWeight: String(HINT.fontWeight),
      position: "fixed", left: "0", top: "0", width: "max-content", maxWidth: `min(${HINT.maxWidth}px, calc(100vw - 16px))`, maxHeight: "calc(100vh - 16px)", overflow: "hidden",
      whiteSpace: "pre-line", zIndex: "2000", pointerEvents: "none", animation: "tq-late 120ms ease-out" });
    doc.body.appendChild(el);
    const r = el.getBoundingClientRect?.() || { width: 0, height: 0 }, pos = place(r.width, r.height, win.innerWidth || 360, win.innerHeight || 640);
    el.style.left = `${pos.left}px`; el.style.top = `${pos.top}px`;
    shown = el;
  };

  // ── a mouse ──
  // a Tooltip of the page's own that is up or coming up (one on its way out is faded to nothing)
  const tipUp = () => [...(doc.querySelectorAll?.(`${TIP} .MuiTooltip-tooltip`) || [])].some((t) => t.style.opacity !== "0");
  const lend = (o) => { const { el, text } = o;
    const as = !named(el) ? "aria-label" : el.textContent?.trim() !== text && !el.hasAttribute("aria-description") ? "aria-description" : "";
    if (as) { el.setAttribute(as, text); o.lent = as; }
    el.setAttribute("title", ""); };
  const back = (o) => { if (o.lent && o.el.getAttribute(o.lent) === o.text) o.el.removeAttribute(o.lent); o.lent = ""; };
  const take = (o) => { const t = o.el.getAttribute("title"); if (!t) return false; back(o); o.text = t.trim(); o.raw = t; if (o.text) lend(o); return true; };
  const leave = () => {
    const o = on1; on1 = null; if (!o) return;
    cancel(); hide(); o.mo?.disconnect(); back(o);
    if (o.el.getAttribute("title") === "") o.el.setAttribute("title", o.raw);   // ...unless the page has since changed it, or taken it away
  };
  const say = (o) => show(o.text, (w, h, vw, vh) => placeUnder(o.el.getBoundingClientRect(), o.at, w, h, vw, vh));
  const due = (o) => { cancel(); timer = timers.setTimeout(() => { timer = 0;
    if (on1 !== o || !o.text || o.pressed || o.el.isConnected === false || tipUp()) return;
    say(o); }, now() - last < NEAR_MS ? NEXT_MS : rest); };
  const over = (e) => {
    const t = e.target, el = t?.closest?.(".xterm, iframe") ? null : t?.closest?.("[title]");
    const own = el && t.closest(CONTROL), key = own && el.contains(own) ? own : el;
    if (el && on1?.el === el) {   // ...still on it: onto a button inside it, whose own Tooltip may be coming
      on1.at = { x: e.clientX, y: e.clientY };
      if (on1.key !== key) { on1.key = key; on1.pressed = false; hide(); due(on1); }
      return;
    }
    leave();
    if (!el || !el.getAttribute("title")) return;
    const o = { el, key, at: { x: e.clientX, y: e.clientY }, text: "", raw: "", lent: "" };
    on1 = o; take(o);
    const MO = doc.defaultView?.MutationObserver;
    if (MO) { o.mo = new MO((list) => { if (on1 !== o) return;
      if (list.some((m) => [...(m.addedNodes || [])].some((n) => n.matches?.(TIP)))) hide();
      if (!list.some((m) => m.type === "attributes")) return;
      // the page gave it other words under the pointer (Copy, then Copied): ours says them too, and the browser's box stays away. Taken off it: so is ours
      if (!take(o)) { back(o); o.text = o.raw = ""; hide(); return; }
      o.mo.takeRecords();   // ...our own writes, not the page's
      if (shown && o.text) say(o);
    }); o.mo.observe(el, { attributes: true, attributeFilter: ["title"] }); o.mo.observe(doc.body, { childList: true }); }
    // ...what the page drew under a pointer that has not moved says nothing until it does
    if (hand && hand.x === e.clientX && hand.y === e.clientY) o.still = true; else due(o);
  };

  const on = {
    pointerover: (e) => { if (e.pointerType === "touch") return; over(e); },
    pointerout: (e) => { if (e.pointerType !== "touch" && !e.relatedTarget) leave(); },   // off the window; onto anything else, `pointerover` says
    pointerdown: (e) => {
      hide(); cancel(); swallow = false; tabbed = false;
      if (e.pointerType !== "touch") { if (on1) on1.pressed = true; return; }   // ...a press takes it down, and it stays down until the pointer comes back
      leave();
      const text = hintOf(e.target);
      if (!text) return;
      const p = { x: e.clientX, y: e.clientY };
      at = p; timer = timers.setTimeout(() => { timer = 0; show(text, (w, h, vw) => placeHint(p, w, h, vw)); swallow = true; }, hold);
    },
    pointermove: (e) => { if (e.pointerType !== "touch") { hand = { x: e.clientX, y: e.clientY };
      if (on1 && !shown) on1.at = hand; if (on1?.still) { on1.still = false; due(on1); } return; }
      if (at && Math.hypot(e.clientX - at.x, e.clientY - at.y) > SLOP) cancel(); },
    pointerup: () => { if (on1) return; cancel(); if (shown) gone = timers.setTimeout(hide, SHOW_MS); },
    pointercancel: () => { cancel(); if (shown) gone = timers.setTimeout(hide, SHOW_MS); },
    // ...the release of a held press fires no button, and the browser's own long-press menu does not open over the hint
    click: (e) => { if (!swallow) return; swallow = false; e.preventDefault(); e.stopPropagation(); },
    contextmenu: (e) => { if (!on1 && (shown || timer)) e.preventDefault(); },
    // ...a mouse's or a key's goes only with what it is on: words arriving in the chat scroll it, and a button in the top bar has not moved
    scroll: (e) => { const el = on1?.el || tabbed?.el; if (el && e.target?.contains && !e.target.contains(el)) return; cancel(); hide(); },
    keydown: (e) => { if (!on1 && !shown && !timer && e.key !== "Tab") { tabbed = false; return; } cancel(); hide(); if (on1) on1.pressed = true; tabbed = e.key === "Tab"; },
    focusin: (e) => {
      const el = e.target, text = tabbed === true && !el?.closest?.(NOT) ? String((on1?.el === el ? on1.raw : el.getAttribute?.("title")) || "").trim() : "";
      tabbed = text ? { el } : false; if (!text) return;
      const mine = tabbed; cancel();
      timer = timers.setTimeout(() => { timer = 0; if (tabbed === mine && el.isConnected !== false && !tipUp()) show(text, (w, h, vw, vh) => placeUnder(el.getBoundingClientRect(), null, w, h, vw, vh)); }, rest);
    },
    focusout: () => { if (tabbed?.el) { tabbed = false; cancel(); hide(); } },
  };
  for (const [k, f] of Object.entries(on)) doc.addEventListener(k, f, true);
  return () => { leave(); cancel(); hide(); doc.__tqTouchHints = false; for (const [k, f] of Object.entries(on)) doc.removeEventListener(k, f, true); };
};
