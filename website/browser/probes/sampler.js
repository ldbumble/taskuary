/* HIS SCREEN, SAMPLED AFTER EVERY PAINT THAT CHANGED IT - the one sampler (the owner, 2026-12-06: one rule table, one sampler). Put into the page
   as TEXT before anything of the app loads, by the walk's camera (evals/shots.py, over DevTools) and by CI's demo-world check
   (rule-checks.mjs, puppeteer); the rows of evals/screenrules.py judge what it wrote, wherever it ran. Plain script, no import.

   window.__tqFrames - one frame each time what was painted differs while a task is open (and every 2 s regardless), read after the paint
   (before it a frame can hold a layout an observer still corrects, which he never sees), and only when something changed - a mutation, a
   scroll, a resize, a transition - or 250 ms passed:
     task, hash, theme, L (this load of the page: a reload starts a new one), t (epoch s), cam (1 while the runner itself moved the page)
     items  [id, kind (line | turn | press | item), top, height]            - what the chat holds, in order
     cards  {k, s, w, h, y, item, inert, tab, words, vis, hd, tall}          - each card: key, state, box, its turn, the agent's words beside it
     chat   [left, right] of the chat's own column;  over - px that run past the window, as drawn: what a box over the chat clips is not past it
            (the 220 ms a section opens, its slot clips the chat laid at its full width - TaskPage SLOT - and read "412 px ran past the window")
     cover  px of the chat's width that something of the task's page, not of the chat, is laid over (left out where nothing is): read at the
            chat's right edge, at three heights - a pane drawn over the chat's side, the words and cards under it cut off where it begins
     boxes  [key, kind (line | item | bubble | frame | dashboard | table), left, top, width, height, state, inside (0, 1 a card, 2 a dashboard), hid]
            hid - 1 (else left out) where something over it clips it whole or a shut <details> holds it: there, and not drawn (a fold shut over
            it - Chrome still measures what a shut fold holds: a walk, 2026-12-07, a Write step's diff read as "a table 874 px wide" - a tab's
            pane slid off its card)
     fold   the ids of the items a shut fold holds ("Earlier runs (1)"): put away by design, never gone
     work   1 while the agent is drawn at work;  wk - [left, top] of the working indicator, wo 1 where it is laid over the chat's foot;  rail, head - the rail row's state, the header's
     sc     [scrollTop, scrollHeight, clientHeight]
   Every top is counted from the chat's first line, so a chat that only grows at its foot never changes one. A box's key is its place in its
   own item, never the element: a card React draws again where it stood is the same card. A table's is its element: the tables of a turn come
   and go with its folds, and by place the next one took the name of the one put away (a walk, 2026-12-07: read as "an 874 px table resize").
   window.__tqMarks - his hands, timed where they happen: ["press", t, task, card key, cam, verb] a pointer going down on a card's button,
     ["line", t, task, "", cam, ""] his Enter in the task's box.
   window.__tqErrors - what the page threw.  window.__tqChanged - when the last frame that differed was written (ms). */
(() => {
  if (window !== window.top || window.__tqSampler) return; window.__tqSampler = 1;
  const CAP = 6000, IDLE = 250, BEAT = 2000, HOT = 300;
  const F = (window.__tqFrames = []), M = (window.__tqMarks = []), E = (window.__tqErrors = []);
  const L = Math.random().toString(36).slice(2, 8), R = Math.round, now = () => R(performance.timeOrigin + performance.now()) / 1000;
  let last = "", wrote = 0, read = -1e9, dirty = true, hot = 0, tables = 0;
  const T = new WeakMap(), tableNo = (e) => T.get(e) || (T.set(e, ++tables), tables);
  const tidNow = () => { const m = /task=(\d+)/.exec(location.hash || ""), p = m ? null : document.querySelector("[data-tq-task-page]");
    return m ? +m[1] : p ? +p.getAttribute("data-tq-task-page") || null : null; };
  // ...each card that stands by itself (never one drawn inside another), under the key the records know it by
  const cardsOf = (vp) => { const out = []; let i = 0;
    for (const c of vp.querySelectorAll("[data-tq-act-state]")) {
      if (c.parentElement && c.parentElement.closest("[data-tq-act-state]")) continue; i++;
      out.push([c, String(c.getAttribute("data-tq-review-card") || c.getAttribute("data-tq-passed") || (c.hasAttribute("data-tq-held-steps") ? "held:" + c.getAttribute("data-tq-held-steps") : "") || "#" + i)]);
    } return out; };
  const snap = () => {
    read = performance.now(); dirty = false;
    const tid = tidNow(); if (!tid) return;
    const page = document.querySelector(`[data-tq-task-page="${tid}"]`), vp = page && page.querySelector(".tq-aui-viewport");
    const f = { task: tid, cam: window.__tqCam ? 1 : 0, items: [], cards: [], work: 0, rail: null, head: null, sc: null, hash: location.hash,
      theme: document.documentElement.getAttribute("data-theme") || "", chat: null, boxes: [], wk: null, over: Math.max(0, document.documentElement.scrollWidth - innerWidth) };
    const r = document.querySelector(`[data-tq-tid="${tid}"] [data-tq-status]`); f.rail = r ? r.getAttribute("data-tq-status") : null;
    const h = page && page.querySelector("[data-tq-task-head] [data-tq-status-pill]"); f.head = h ? h.getAttribute("data-tq-status-pill") : null;
    if (vp) {
      // ...the chat glides to where it is scrolled (chatGlide.js): all of it is painted `by` px off for a beat, and its first line with it. A row that
      // moves by itself while it does still changes its top
      const conv = vp.querySelector(".tq-conv"), by = +(/^matrix\((?:[^,]+,){5}([^)]+)\)$/.exec((conv && getComputedStyle(conv).transform) || "") || [])[1] || 0;
      const vr = vp.getBoundingClientRect(), cs = getComputedStyle(vp), y0 = vr.top - vp.scrollTop + by, n = {}, clips = new Map();
      // ...what clips its insides, and where (read once a frame)
      const clip = (p) => { if (!clips.has(p)) { const o = getComputedStyle(p); clips.set(p, o.overflowX !== "visible" || o.overflowY !== "visible" ? p.getBoundingClientRect() : null); } return clips.get(p); };
      const hid = (e, b) => { const d = e.parentElement && e.parentElement.closest("details:not([open])"); if (d && vp.contains(d) && !e.closest("summary")) return true;
        for (let p = e.parentElement; p && p !== vp; p = p.parentElement) { const c = clip(p);
        if (c && (b.right <= c.left || b.left >= c.right || b.bottom <= c.top || b.top >= c.bottom)) return true; } return false; };
      const fold = [...vp.querySelectorAll("details:not([open]) [data-tq-item]")].map((e) => String(e.getAttribute("data-tq-item")));
      if (fold.length) f.fold = fold;
      f.sc = [R(vp.scrollTop), R(vp.scrollHeight), R(vp.clientHeight)];
      f.chat = [R(vr.left + parseFloat(cs.paddingLeft)), R(vr.right - parseFloat(cs.paddingRight))];
      // ...and the scrollbar the window draws in it (his, TASKUARY_SHOW_SCROLLBARS): his bubbles stand at its left, so read from the outer edge
      // every one stood "10 px off the right" (the real-data audit, 2026-12-08: 145 frames a width). A card's width is of the outer box still
      const bar = R(vr.width - vp.clientLeft - vp.clientWidth - parseFloat(cs.borderRightWidth)); if (bar > 0) f.bar = bar;
      let right = vr.right; for (let p = vp.parentElement; p; p = p.parentElement) { const c = clip(p); if (c) right = Math.min(right, c.right); }
      f.over = Math.max(f.over, vp.scrollWidth - vp.clientWidth, R(right - innerWidth));
      const lid = [8, vr.height / 2, vr.height - 8].map((y) => document.elementFromPoint && document.elementFromPoint(vr.right - parseFloat(cs.paddingRight) - 1, vr.top + y))
        .map((e) => { if (!e || !page.contains(e) || vp.contains(e) || e.contains(vp)) return 0;
          while (!e.parentElement.contains(vp)) e = e.parentElement;          // ...the whole of what is laid there, not the part of it under the point
          return R(vr.right - Math.max(vr.left, e.getBoundingClientRect().left)); });
      if (Math.min(...lid) > 0) f.cover = Math.min(...lid);
      for (const e of vp.querySelectorAll("[data-tq-item], .tq-turn-frame, .tq-aui-user-bubble, table")) {
        const item = e.closest("[data-tq-item]"), id = String(item ? item.getAttribute("data-tq-item") : ""), own = e === item;
        if (own && e.parentElement && e.parentElement.closest("[data-tq-item]")) continue;
        const kind = own ? (e.classList.contains("tq-aui-user") ? "line" : "item") : e.matches(".tq-aui-user-bubble") ? "bubble" : e.matches("table") ? "table" : e.matches(".tq-dash-canvas.tq-turn-wide") ? "dashboard" : "frame";
        let b = ((kind === "table" && e.closest("[data-tq-fit]")) || e).getBoundingClientRect();
        // ...a line of his landing is painted larger and on its way up for a second (the owner, 2026-12-25) and laid out where it lands, at its own size: that is its box
        if (kind === "bubble" && e.hasAttribute("data-tq-land")) b = { left: b.right - e.offsetWidth, right: b.right, top: (item ? item.getBoundingClientRect().top + e.offsetTop - item.offsetTop : b.top), width: e.offsetWidth, height: e.offsetHeight };
        if (!b.width && !b.height) continue;
        if (own) f.items.push([id, kind === "line" ? "line" : e.hasAttribute("data-tq-turn") ? "turn" : e.classList.contains("tq-aui-press") ? "press" : "item", R(b.top - y0), R(b.height)]);
        const fr = e.closest(".tq-turn-frame"), outer = fr === e ? e.parentElement && e.parentElement.closest(".tq-turn-frame") : fr;
        const k = own ? id : kind === "table" ? `${id}/table${tableNo(e)}` : `${id}/${kind}${(n[`${id}/${kind}`] = (n[`${id}/${kind}`] || 0) + 1)}`;
        f.boxes.push([k, kind, R(b.left), R(b.top - y0), R(b.width), R(b.height), e.getAttribute("data-tq-act-state") || "", outer ? (outer.matches(".tq-dash-canvas.tq-turn-wide") ? 2 : 1) : 0,
                      ...(!own && hid(e, b) ? [1] : [])]);
      }
      for (const [c, key] of cardsOf(vp)) {
        const b = c.getBoundingClientRect();
        if (!b.width && !b.height) continue;
        const it = c.closest("[data-tq-item]"), hd = c.querySelector("[data-tq-card-head]");
        const tab = c.querySelector('[data-tq-tab-state][aria-selected="true"], [data-tq-tab][aria-selected="true"]');
        // ...THE AGENT'S WORDS RIGHT BESIDE THIS CARD, IN ITS TURN, WHATEVER ITEM HOLDS THEM (an eval, 2026-12-06: "I'll put the confirmation to Gail
        // on a reply card for your approval." stood over a waiting card and read 0 - its words a step of the turn, drawn unmarked): its answer
        // ([data-tq-said]) and its words between steps ([data-tq-words]), read as the turn's blocks in order across the card's own item and the
        // items just above and below it of the same turn (one turn's items share the id before its "+"). Only words that touch the card count:
        // the block of words right over it with no step between them, and every word under it - an opening line with work between it and the
        // card is no word beside it (walk 2, 2026-12-07: "I'll check the slip ..., then prepare the reply" over its steps, then the card)
        const turnOf = (e) => String(e && e.getAttribute("data-tq-item") || "").split("+")[0];
        const near = (x) => x && (x.matches("[data-tq-item]") ? x : x.querySelector && x.querySelector("[data-tq-item]"));
        const same = (x) => x && x.hasAttribute("data-tq-turn") && turnOf(x) === turnOf(it);
        const items = it ? [near(it.previousElementSibling), it, near(it.nextElementSibling)].filter((x) => x === it || same(x)) : [];
        const blocks = items.flatMap((x) => { const body = x.querySelector(".tq-aui-agent-body"); return body ? [...body.children].filter((e) => e.tagName !== "STYLE") : []; });
        const isSaid = (e) => e.matches("[data-tq-said], [data-tq-words]"), len = (e) => (isSaid(e) ? (e.innerText || e.textContent || "").trim().length : 0);
        const at = blocks.findIndex((e) => e.contains(c));
        let words = 0;
        const question = c.matches(".tq-qc") || !!c.querySelector("[data-tq-qc-chip]");
        if (at >= 0) { if (!question) for (let i = at - 1; i >= 0 && isSaid(blocks[i]); i--) words += len(blocks[i]); for (const e of blocks.slice(at + 1)) words += len(e); }
        f.cards.push({ k: key, s: c.getAttribute("data-tq-act-state") || "", w: R(b.width), h: R(b.height), y: R(b.top - y0), item: it ? String(it.getAttribute("data-tq-item")) : "",
                       inert: c.closest("[inert]") ? 1 : 0, tab: tab ? (tab.textContent || "").trim().slice(0, 40) : "", question, words,
                       vis: b.bottom > vr.top && b.top < vr.bottom ? 1 : 0, hd: hd ? R(hd.getBoundingClientRect().top - vr.top - by) : null, tall: b.height > vr.height ? 1 : 0 });
      }
      f.work = page.querySelector('[data-tq-working], [data-tq-working-line], [data-tq-turn="working"], [data-tq-turn="starting"]') ? 1 : 0;
      // ...wherever it stands: in the chat, or over its foot (Transient.jsx - `wo`: 1, laid over the chat, so it stands in no place in it)
      const WK = "[data-tq-working], [data-tq-working-line], [data-tq-pending-turn]";
      const we = [...vp.querySelectorAll(WK), ...page.querySelectorAll(WK.split(", ").map((x) => `[data-tq-dots-host] ${x}`).join(", "))].find((e) => { const b = e.getBoundingClientRect(); return b.width && b.height; });
      if (we) { const w = we.getBoundingClientRect(); f.wk = [R(w.left), R(w.top - y0)]; if (we.closest("[data-tq-dots-host]")) f.wo = 1; }
    }
    const k = JSON.stringify(f), same = k === last;
    if (same && Date.now() - wrote < BEAT) return;
    last = k; wrote = Date.now(); f.t = now(); f.L = L;
    if (!same) window.__tqChanged = wrote;
    if (F.length < CAP) F.push(f);
  };
  const touched = () => { dirty = true; hot = performance.now() + HOT; };
  // ...ONLY WHAT WAS PAINTED IS READ: a change written after the last frame has not been laid out and painted yet - read then, a row React had
  // just put up measured without what the page's own ResizeObservers add before the paint (an arrival's Show all, 23 px), a resize no one saw
  // (truth.chat_only_grows on CI, 2026-12-16). The next frame paints it, and its read follows
  let unpainted = false;
  const ch = new MessageChannel(), next = () => requestAnimationFrame(() => { unpainted = false; ch.port2.postMessage(0); });
  // ...but never starved: a page that writes in every frame (a stream) is read at the third frame skipped
  let skipped = 0;
  ch.port1.onmessage = () => { const t = performance.now(); if (dirty || t < hot || t - read >= IDLE) { if (!unpainted || ++skipped > 2) { skipped = 0; snap(); } } next(); };
  setInterval(() => { if (!unpainted && performance.now() - read >= IDLE) snap(); }, IDLE);          // ...a page that paints nothing is still read
  new MutationObserver(() => { unpainted = true; touched(); }).observe(document, { subtree: true, childList: true, attributes: true, characterData: true });
  for (const ev of ["scroll", "load", "transitionrun", "transitionend", "animationstart", "animationend"]) document.addEventListener(ev, touched, true);
  for (const ev of ["hashchange", "resize"]) addEventListener(ev, touched);
  const mark = (kind, key, verb) => { if (M.length < 2000) M.push([kind, now(), tidNow(), key, window.__tqCam ? 1 : 0, verb || ""]); touched(); };
  addEventListener("pointerdown", (e) => { const b = e.target.closest && e.target.closest("[data-tq-press]"), vp = b && b.closest(".tq-aui-viewport");
    const hit = vp && cardsOf(vp).find(([c]) => c.contains(b)); if (hit) mark("press", hit[1], b.getAttribute("data-tq-press")); }, true);
  addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing && e.target.matches && e.target.matches("[data-tq-task-page] textarea") && e.target.value.trim()) mark("line", ""); }, true);
  const threw = (m) => { m = String(m || "").slice(0, 200); if (m && !m.startsWith("ResizeObserver loop") && E.length < 50) E.push(m); };
  addEventListener("error", (e) => threw(e.message)); addEventListener("unhandledrejection", (e) => threw(e.reason && (e.reason.message || e.reason)));
  next();
})();
