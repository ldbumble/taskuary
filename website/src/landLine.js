import { EASE, STEP, gliderOf } from "./chatGlide.js";

// A LINE ON THE RIGHT LANDS WHERE IT STANDS (the owner, 2026-12-24: "it gets bigger, and then it gets smaller as it lands ... don't move it, don't jump it"):
// drawn in its own place a little larger, it settles to its size - and one that waited for the agent, grey over the box until it was heard, fills in as
// it does. HE HAS TO SEE IT (the owner, 2026-12-25: "it's still a little too quick, and like no one even would see it"): one slow float, larger and
// lifted off the page, that settles without a bounce. EVERY LINE ON THAT SIDE LANDS THE SAME WAY (the owner, 2026-12-24: "what about emails ... any right side landing thing"): a mail, a Teams
// line, a routine's, a check-back that came in while he has the task open. Only its paint is scaled (generalWorkspace.css data-tq-land), so nothing round it moves. ONCE A LINE: kept here by its id from his send, from
// its wait on this page or from its coming in, and taken as its row is first drawn - so a reload, or the task opened again, draws it as it stands
const lines = new Map();          // id -> "sent" | "waited"
const LONG = 60;                  // characters: a wide bubble grown as much as a short one would reach past the chat's edge
export const sent = (id) => { lines.set(String(id), "sent"); };
// ...`look`: what one open chat has seen, kept by that chat (GeneralWorkspace) - several stand side by side on the wall, and none tells another's rows.
// What waits by the box now (`ids`): a wait seen here and heard here lands here, any other is forgotten
export const waitedFor = (look, task, ids) => {
  const now = new Set(ids.map(String));
  if (look.waited === task) look.waits.forEach((id) => { if (!now.has(id)) lines.set(id, "waited"); });
  look.waited = task; look.waits = now;
};
// ...what stands on the right of the chat now (`ids`, oldest first): what is new since the last look, and stands under all he had, came in before his
// eyes. The first look is the chat as he opened it, and an older line drawn above what he has is no arrival
export const cameIn = (look, task, ids) => {
  const now = ids.map(String), had = look.has;
  if (look.came === task) now.slice(now.findLastIndex((id) => had.has(id)) + 1).forEach((id) => { if (!had.has(id) && !lines.has(id)) lines.set(id, "sent"); });
  look.came = task; look.has = new Set(now);
};
export const landing = (id, text = "") => { const how = lines.get(String(id)); return how ? `${how === "waited" ? "heard" : "sent"}${String(text).length > LONG ? " long" : ""}` : ""; };
// HIS OWN LINE FLOATS UP OUT OF THE BOX (the owner, 2026-12-25: "it should almost like float from what you text into"): it comes up from behind the box
// he typed it in, whole and solid from its first frame - half seen through over the box, its words stood on the mic and on "Message the agent…". And
// never a long way: in a chat with little in it that place is far over the box, and a line that crossed the page was turned down ("I don't want it
// to move on the canvas", 2026-12-24) - there it comes up the last stretch, seen as it does
const RISE = 40, REACH = 160, EDGE = 6;                  // px: ...the last stretch; the most it comes from behind the box; what of a lift shows over it
// -> how far under its place it starts, and whether it is hidden there. `place`: where its row is drawn as the chat begins to make room for it;
// `top`: the top of the box as he sent it, `heard`: it waited over the box, and starts where it waited
export const riseOf = (place, top, heard = false) => { const tall = place.bottom - place.top;
  const by = Math.round(heard ? Math.min(REACH, top - tall - 10 - place.top) : top + tall * .1 + EDGE - place.top);
  return by > REACH ? { by: RISE, far: true } : { by: Math.max(0, by), far: false }; };
// ...IT FLIES AS A COPY OVER THE CHAT AND UNDER THE BOX, its own place kept for it, empty: moved inside the scroller it made the chat longer for as
// long as it was under its end. The copy sits on that place and goes with the chat's own glide (chatGlide `riders`). `done` once it has landed.
// Returns what takes it out of the air
const aloft = new WeakMap();              // a chat -> its lines in the air: the seat -> the row it lands on
export const seats = (chat) => [...(aloft.get(chat) || [])].map(([seat, el]) => { if (el.isConnected) seat.style.top = `${el.getBoundingClientRect().top - seat.parentElement.getBoundingClientRect().top}px`; return seat; });
export const floatUp = (el, done, top = null) => {
  const chat = el?.closest(".tq-aui-thread"), view = el?.closest(".tq-aui-viewport"), box = chat?.querySelector(".tq-aui-composer"), g = gliderOf(view);
  if (!view || !box || matchMedia("(prefers-reduced-motion: reduce)").matches) return null;
  const c = chat.getBoundingClientRect(), v = view.getBoundingClientRect(), b = box.getBoundingClientRect(), heard = el.matches('[data-tq-land~="heard"]');
  el.setAttribute("data-tq-in-air", ""); const under = g?.left() || 0, at = () => el.getBoundingClientRect(), to = el.offsetWidth && (g ? g.bare(at) : at());
  if (!to) { el.removeAttribute("data-tq-in-air"); return null; }      // ...not drawn at all: it settles where it stands
  const { by, far } = riseOf({ top: to.top + under, bottom: to.bottom + under }, top ?? b.top, heard);
  const air = document.createElement("div"), seat = document.createElement("div"), copy = el.cloneNode(true);
  air.className = "tq-land-air tq-aui-user"; air.setAttribute("aria-hidden", "true"); air.inert = true;
  Object.assign(air.style, { top: `${v.top - c.top}px`, bottom: `${Math.max(0, c.bottom - b.bottom + EDGE)}px` });
  Object.assign(seat.style, { left: `${to.left - c.left}px`, top: `${to.top - v.top}px`, width: `${to.width}px` });
  copy.removeAttribute("data-tq-in-air"); copy.style.setProperty("--tq-land-rise", `${by}px`); copy.style.setProperty("--tq-land-seen", far ? "0" : heard ? ".55" : "1");
  Object.assign(copy.style, { width: "100%", maxWidth: "none" });      // ...the seat is the width his bubble was just measured at
  seat.append(copy); air.append(seat); chat.append(air);
  if (globalThis.__landTyped && !heard) { const ta = box.querySelector("textarea")?.getBoundingClientRect() || b; air.style.zIndex = 4; air.style.bottom = "0"; copy.style.setProperty("--tq-land-rise", "0px");
    seat.append(copy); copy.animate([{ translate: `${ta.left - 9 - to.left}px ${(top ?? b.top) - to.top - under}px` }, { translate: "0 0" }], { duration: 850, easing: EASE }); }
  if (!aloft.has(chat)) aloft.set(chat, new Map()); aloft.get(chat).set(seat, el); g?.lands(); g?.go(0);
  // ...its landing comes off with it: left on for the draw that ends it, his line began to land all over again, gone for a frame (on video, 2026-12-25)
  const down = () => {
    clearTimeout(late); aloft.get(chat)?.delete(seat); air.remove();
    el.removeEventListener("focusin", finish);
    el.removeAttribute("data-tq-land"); el.removeAttribute("data-tq-in-air");
  };
  const finish = () => { down(); done(); };
  copy.addEventListener("animationend", (e) => { if (e.target === copy && e.animationName === "tqLand") finish(); });
  const late = setTimeout(finish, 2500);      // ...a tab put behind another draws no frame: its line is there when he comes back
  // Show the real controls as soon as focus enters the prompt.
  el.addEventListener("focusin", finish);
  return down;
};
// THE BOX GIVES BACK ITS LINES WITHOUT A SNAP: a long prompt sent, it went from four lines to one in a frame, and its mic and Send with it. It is one
// line at once, ready for his next words; what is drawn draws in to that size. `was`: the box as he sent it
export const boxDrawsIn = (box, was) => {
  const now = box?.getBoundingClientRect(), by = was && now ? was.height - now.height : 0;
  if (by < 4 || !box.animate || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const foot = box.parentElement, f = foot.getBoundingClientRect(), shell = document.createElement("div"), over = { duration: STEP, easing: EASE };
  shell.className = "tq-box-shell"; shell.setAttribute("aria-hidden", "true");
  Object.assign(shell.style, { left: `${now.left - f.left}px`, width: `${now.width}px`, bottom: `${f.bottom - now.bottom}px`, height: `${now.height}px` });
  foot.prepend(shell); box.setAttribute("data-tq-draws-in", "");
  [...box.children].forEach((e) => e.animate([{ translate: `0 ${-by / 2}px` }, { translate: "0 0" }], over));
  const end = () => { shell.remove(); if (!foot.querySelector(".tq-box-shell")) box.removeAttribute("data-tq-draws-in"); };
  shell.animate([{ height: `${was.height}px` }, { height: `${now.height}px` }], over).finished.then(end, end);
};
export const landed = (id) => { lines.delete(String(id)); };
