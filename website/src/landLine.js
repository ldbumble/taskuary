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
// HIS OWN LINE FLOATS UP OUT OF THE BOX (the owner, 2026-12-25: "it should almost like float from what you text into"): from the box's own line to its
// place, and never a long way - in a chat with little in it that place is far over the box, and a line that crossed the page was turned down ("I don't
// want it to move on the canvas", 2026-12-24)
const RISE = 96;                  // px
export const riseOf = (place, box) => Math.round(Math.max(0, Math.min(RISE, (box.top + box.bottom - place.top - place.bottom) / 2)));
// ...IT FLIES AS A COPY OVER THE CHAT, its own place kept for it, empty: moved inside the scroller it made the chat longer for as long as it was under its
// end, and everything he was reading slid down as it rose (watched on video, 2026-12-25). The copy keeps to that place: where the agent's first row
// comes in under it, the chat steps up at once and the copy glides there. `done` once it stands on it. Returns what takes it out of the air
export const floatUp = (el, done) => {
  const chat = el?.closest(".tq-aui-thread"), view = el?.closest(".tq-aui-viewport"), box = chat?.querySelector(".tq-aui-composer");
  if (!view || !box || matchMedia("(prefers-reduced-motion: reduce)").matches) return null;
  const c = chat.getBoundingClientRect(), v = view.getBoundingClientRect(), at = () => el.offsetWidth && el.getBoundingClientRect();
  el.setAttribute("data-tq-in-air", ""); const from = at(), rise = from && riseOf(from, box.getBoundingClientRect());
  if (!rise) { el.removeAttribute("data-tq-in-air"); return null; }      // ...drawn over by nothing, or not drawn at all: it settles where it stands
  const air = document.createElement("div"), seat = document.createElement("div"), copy = el.cloneNode(true);
  air.className = "tq-land-air tq-aui-user"; air.setAttribute("aria-hidden", "true"); air.inert = true; air.style.top = `${v.top - c.top}px`;
  Object.assign(seat.style, { left: `${from.left - c.left}px`, top: `${from.top - v.top}px`, width: `${from.width}px` });
  copy.removeAttribute("data-tq-in-air"); copy.style.setProperty("--tq-land-rise", `${rise}px`);
  Object.assign(copy.style, { width: "100%", maxWidth: "none" });      // ...the seat is the width his bubble was just measured at
  seat.append(copy); air.append(seat); chat.append(air);
  let by = 0, over = false, frame = 0;
  // ...its landing comes off with it: left on for the draw that ends it, his line began to land all over again, gone for a frame (on video, 2026-12-25)
  const down = () => {
    cancelAnimationFrame(frame); clearTimeout(late); air.remove();
    el.removeEventListener("focusin", finish);
    el.removeAttribute("data-tq-land"); el.removeAttribute("data-tq-in-air");
  };
  const finish = () => { down(); done(); };
  const step = () => { const to = el.isConnected ? at().top - from.top : by, left = to - by;
    by = Math.abs(left) < .5 ? to : by + left * .22; seat.style.transform = by ? `translateY(${by}px)` : "";
    if (over && by === to) finish(); else frame = requestAnimationFrame(step); };
  copy.addEventListener("animationend", (e) => { if (e.target === copy && e.animationName === "tqLand") over = true; });
  const late = setTimeout(finish, 2500);      // ...a tab put behind another draws no frame: its line is there when he comes back
  // Show the real controls as soon as focus enters the prompt.
  el.addEventListener("focusin", finish);
  frame = requestAnimationFrame(step);
  return down;
};
export const landed = (id) => { lines.delete(String(id)); };
