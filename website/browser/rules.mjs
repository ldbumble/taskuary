/* THE OWNER'S STANDING SCREEN RULES, ONE ROW EACH (2026-12-06: "I need this perfect ... only general fixes, don't sprawl code" - he kept finding
   regressions of things he had already ruled on). `SAMPLER` reads the chat's boxes inside the page on every painted frame; each row of `RULES`
   judges what a scene of rule-checks.mjs recorded and answers every way it is broken ([] when right). Geometry and timing only - never a word
   the agent wrote. A new ruling is a new row here; the runner does not change. */
import { bubblePx, cardPx } from "../src/chatLayout.js";

export const WIDTHS = [[1400, 900], [1000, 800]];
const PX = 1.5;                                   // a rounding's worth
const GUTTER = 8;                                 // a frame stands inside its turn's own few px of gutter: "70% of the chat" within this
const ANSWERS_IN = 300, OPENS_IN = 1000;          // ms: a press or a line is answered on screen; a task's chat is drawn

/* In the page, before anything of the app loads. One frame each time what was PAINTED differs (read after the paint: before it a frame can hold a
   layout an observer still corrects, which he never sees): `chat` the chat's own left and right edge, `boxes`
   everything drawn in it - [key, kind, left, top (from the chat's first line, so a chat that only grows at its foot never changes one), width,
   height, state] - `work` the working indicator's box, `over` what runs past the window. A key is the thing's place in its own item, never the
   element: a card React draws again where it stood is the same card. */
export function SAMPLER() {
  if (window.__rc || window !== window.top) return;
  const R = Math.round, rc = (window.__rc = { frames: [], marks: {}, t0: 0 });
  let last = "";
  const snap = () => {
    const vp = document.querySelector("[data-tq-task-page] .tq-aui-viewport");
    const f = { hash: location.hash, theme: document.documentElement.getAttribute("data-theme") || "", chat: null, boxes: [], work: null,
      over: Math.max(0, document.documentElement.scrollWidth - innerWidth) };
    if (vp) {
      const v = vp.getBoundingClientRect(), cs = getComputedStyle(vp), y0 = v.top - vp.scrollTop, n = {};
      f.chat = [R(v.left + parseFloat(cs.paddingLeft)), R(v.right - parseFloat(cs.paddingRight))];
      f.over = Math.max(f.over, vp.scrollWidth - vp.clientWidth, R(v.right - innerWidth));
      for (const e of vp.querySelectorAll("[data-tq-item], .tq-turn-frame, .tq-aui-user-bubble, table")) {
        const item = e.closest("[data-tq-item]"), id = item?.getAttribute("data-tq-item") || "";
        const kind = e === item ? (e.classList.contains("tq-aui-user") ? "line" : "item") : e.matches(".tq-aui-user-bubble") ? "bubble"
          : e.matches("table") ? "table" : e.matches(".tq-turn-wide") ? "dashboard" : "frame";
        const b = (kind === "table" && e.closest("[data-tq-fit]") || e).getBoundingClientRect();
        if (!b.width && !b.height) continue;
        const k = kind === "item" || kind === "line" ? id : `${id}/${kind}${(n[`${id}/${kind}`] = (n[`${id}/${kind}`] || 0) + 1)}`;
        f.boxes.push([k, kind, R(b.left), R(b.top - y0), R(b.width), R(b.height), e.getAttribute("data-tq-act-state") || "", e.closest(".tq-turn-frame") !== e && !!e.closest(".tq-turn-frame")]);
      }
      const w = [...vp.querySelectorAll("[data-tq-working], [data-tq-working-line], [data-tq-pending-turn]")].map((e) => e.getBoundingClientRect()).find((b) => b.width && b.height);
      if (w) f.work = [R(w.left), R(w.top - y0)];
    }
    const k = JSON.stringify(f);
    if (k !== last) { last = k; f.t = R(performance.now() - rc.t0); rc.frames.push(f); }
  };
  const ch = new MessageChannel(), frame = () => requestAnimationFrame(() => ch.port2.postMessage(0));
  ch.port1.onmessage = () => { snap(); frame(); };
  // ...his press and his Enter, timed where they happen
  addEventListener("pointerdown", () => { rc.marks.press ??= R(performance.now() - rc.t0); }, true);
  addEventListener("keydown", (e) => { if (e.key === "Enter") rc.marks.line ??= R(performance.now() - rc.t0); }, true);
  rc.reset = () => { rc.frames = []; rc.marks = {}; rc.t0 = performance.now(); last = ""; };
  frame();
}

const B = ([key, kind, x, y, w, h, state, inside]) => ({ key, kind, x, y, w, h, state, inside, r: x + w, b: y + h });
const boxes = (f, ...kinds) => f.boxes.map(B).filter((b) => !kinds.length || kinds.includes(b.kind));
const says = (b) => `${b.kind} ${b.key} at ${b.x},${b.y} ${b.w}x${b.h}`;

// NOTHING ALREADY DRAWN MOVES OR RESIZES: once a thing stands, its left, top and width never change, and its height only where it is the item
// at the chat's foot (a turn growing as it works) - a card, a view, a table and his bubble never change at all - and nothing drawn goes away.
// One thing may leave its place: a view shown again under its id (pillar 6) is drawn once, under the newest reply - so what goes away must
// stand again, whole, in that same frame, and what stood under its old place moves up by one and the same step.
function still(frames) {
  const seen = new Map(), bad = [], same = (a, b) => a.kind === b.kind && Math.abs(a.w - b.w) <= PX && (a.kind === "item" || Math.abs(a.h - b.h) <= PX);
  for (const f of frames.filter((f) => f.chat)) {
    const here = boxes(f), foot = here.filter((b) => b.kind === "item" || b.kind === "line").at(-1)?.key, now = new Set(here.map((b) => b.key));
    const fresh = here.filter((b) => !seen.has(b.key)), left = [...seen.values()].filter((b) => !now.has(b.key));
    for (const was of left) { if (!fresh.some((b) => same(was, b))) bad.push(`at ${f.t} ms ${says(was)} went away`); seen.delete(was.key); }
    const from = Math.min(...left.map((b) => b.y)), under = here.find((b) => seen.get(b.key)?.y > from), step = under ? under.y - seen.get(under.key).y : 0;
    for (const b of here) {
      const was = seen.get(b.key), dy = was && was.y > from ? step : 0;
      if (was && (Math.abs(was.x - b.x) > PX || Math.abs(was.y + dy - b.y) > PX || Math.abs(was.w - b.w) > PX || (!(b.kind === "item" && b.key === foot) && Math.abs(was.h - b.h) > PX)))
        bad.push(`at ${f.t} ms ${says(was)} became ${b.x},${b.y} ${b.w}x${b.h}${was.state !== b.state ? ` (${was.state} -> ${b.state})` : ""}`);
      seen.set(b.key, b);
    }
  }
  return [...new Set(bad)].slice(0, 6);
}
const last = (frames) => frames.filter((f) => f.chat).at(-1);
const each = (chats, check) => chats.flatMap((c) => { const f = last(c.frames); return f ? check(f, f.chat[1] - f.chat[0]).map((why) => `task ${c.tid}: ${why}`) : [`task ${c.tid}: no chat drawn`]; }).slice(0, 6);

export const RULES = [
  { id: "startup", rule: "Nothing is selected on the rail or the home at startup", scene: "home",
    check: (d) => [d.rows ? "" : "the rail drew no rows", d.current ? `${d.current} rail row(s) stand selected` : "", d.task ? `task ${d.task} is open` : "",
      d.stop > 0 ? `the rail's tab stop is row ${d.stop + 1}, not the first` : ""].filter(Boolean) },

  { id: "sides", rule: "His lines are right-side bubbles; what comes back stands on the left", scene: "chats",
    check: (d) => each(d, (f, chat) => [
      ...boxes(f, "bubble").filter((b) => Math.abs(b.r - f.chat[1]) > PX || b.x <= f.chat[0] || b.w > bubblePx(chat) + PX).map((b) => `his ${says(b)} is not a right-side bubble (chat ${f.chat})`),
      ...boxes(f, "frame", "dashboard").filter((b) => b.x - f.chat[0] > GUTTER || b.x < f.chat[0] - PX).map((b) => `${says(b)} does not stand on the left (chat ${f.chat})`)]) },

  { id: "width", rule: "Every card, artifact and table is the card's width (70% of the chat, at least 420 px, never wider than the chat); only a dashboard is wider", scene: "chats",
    check: (d) => each(d, (f, chat) => [
      ...boxes(f, "frame").filter((b) => !b.inside && (b.w > cardPx(chat) + PX || b.w < cardPx(chat) - GUTTER)).map((b) => `${says(b)} is not the card's ${Math.round(cardPx(chat))} px`),
      ...boxes(f, "table").filter((b) => b.w > cardPx(chat) + PX).map((b) => `${says(b)} is wider than a card`)]) },

  { id: "on-screen", rule: "Nothing is off screen, at 1400 and at 1000 px", scene: "chats",
    check: (d) => each(d, (f) => [f.over > PX ? `${f.over} px run past the window` : "",
      ...boxes(f).filter((b) => b.r > f.chat[1] + PX || b.x < f.chat[0] - PX).map((b) => `${says(b)} runs out of the chat (${f.chat})`)].filter(Boolean)) },

  { id: "one-card", rule: "Only one action card waits on screen", scene: "all",
    check: (d) => [...new Set(d.flatMap((f) => { const n = boxes(f, "frame").filter((b) => b.state === "waiting" && !b.inside); return n.length > 1 ? [`${f.hash}: ${n.length} cards wait at once`] : []; }))] },

  { id: "line-answered", rule: `After his line the working indicator shows under it within ${ANSWERS_IN} ms, and nothing draws above his newest line`, scene: "line",
    check: ({ frames, marks, before }) => {
      const had = new Set(before), at = (f) => boxes(f, "line").filter((b) => !had.has(b.key)).at(-1);
      const drawn = frames.find(at), worked = frames.find((f) => at(f) && f.work && f.work[1] >= at(f).b - PX);
      if (!drawn || marks.line == null) return ["his line was never drawn"];
      const mine = boxes(drawn, "bubble").find((b) => b.key.startsWith(at(drawn).key + "/"));
      return [worked && worked.t - marks.line <= ANSWERS_IN ? "" : `the working indicator stood under his line ${worked ? `${worked.t - marks.line} ms after Enter` : "never"}`,
        mine && Math.abs(mine.r - drawn.chat[1]) <= PX ? "" : "his new line is not a right-side bubble",
        ...frames.filter(at).flatMap((f) => [...boxes(f).filter((b) => !had.has(b.key) && b.y < at(f).y - PX).map((b) => `at ${f.t} ms ${says(b)} was drawn above his line`),
          f.work && f.work[1] < at(f).b - PX ? `at ${f.t} ms the working indicator stood above his line` : ""])].filter(Boolean).slice(0, 6);
    } },

  { id: "press-answered", rule: `After his press the card shows it is at work within ${ANSWERS_IN} ms`, scene: "press",
    check: ({ frames, marks }) => { const f = frames.find((f) => f.t >= marks.press && boxes(f, "frame").some((b) => b.state && b.state !== "waiting") && !boxes(f, "frame").some((b) => b.state === "waiting"));
      return f && f.t - marks.press <= ANSWERS_IN ? [] : [`the card left "waiting" ${f ? `${f.t - marks.press} ms after the press` : "never"}`]; } },

  { id: "still-line", rule: "Nothing already drawn moves or resizes during and after his line's turn", scene: "line", check: (d) => still(d.frames) },
  { id: "still-press", rule: "A card keeps its place and size from waiting to settled, and so does everything around it", scene: "press", check: (d) => still(d.frames) },
  { id: "still-turns", rule: "Nothing already drawn moves or resizes while an agent's turns work, raise a card and end", scene: "live",
    check: (d) => [d.turns < 2 ? `only ${d.turns} turn(s) played` : "", d.frames.some((f) => boxes(f, "frame").some((b) => b.state === "waiting")) ? "" : "no card was raised", ...still(d.frames)].filter(Boolean) },

  { id: "links", rule: "A link in a chat or a report opens its target", scene: "links",
    check: (d) => d.filter((l) => !l.opened).map((l) => `${l.href} from ${l.from} opened ${l.got || "nothing"}`).concat(["task", "report"].filter((k) => !d.some((l) => l.href.startsWith(`#${k}=`))).map((k) => `the demo offered no link to a ${k}`)) },

  { id: "opens-fast", rule: `Opening a task draws its chat in under ${OPENS_IN} ms, with one read of the chat`, scene: "open",
    check: (d) => [d.ms <= OPENS_IN ? "" : `the chat was drawn after ${d.ms} ms`, d.reads.length === 1 ? "" : `the chat was read ${d.reads.length} times: ${d.reads.join(" ")}`].filter(Boolean) },

  { id: "themes", rule: "Light and dark both render", scene: "themes",
    check: (d) => ["light", "dark"].flatMap((t) => { const x = d[t]; return [x.theme === t ? "" : `${t}: the page stands in "${x.theme}"`, x.frames ? "" : `${t}: no card drawn`,
      (t === "dark") === (x.page < 0.5) ? "" : `${t}: the page's background is ${x.page.toFixed(2)} bright`, x.contrast >= 3 ? "" : `${t}: a card's words stand ${x.contrast.toFixed(1)}:1 on it`, ...x.errors.map((e) => `${t}: ${e}`)].filter(Boolean); }) },
];
