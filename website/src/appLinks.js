// THE APP'S OWN PAGES, AS LINKS (the owner, 2026-10-15: "if i ask the assistant to help me set up the intacct api, does it just
// open the sage intacct settings page? it should"). The Assistant names a page the way every other link here does - #connector=
// intacct, #settings=policies, #report=new-agent - and the canvas already knows every one of them (canvasLinks.js). This is the
// one reader: is a link one of ours, and open it.
import { VIEW_AT, canvasRequestFromHash, placeOf } from "./canvasLinks.js";
import { VIEW_PLACED } from "./chatStream.js";
import { PLACES as NAMED, placeHref } from "./words.js";
import { reading } from "./wrote.js";

// SETUP IS A MODE, not a page the canvas opens: its link asks for it the way the top bar's Setup does (TaskHubPage's openSetup).
// Without one, "set up taskuary" typed in the chat was answered with a link to Company Hub (2026-10-16)
const SETUP = "#setup";
// the event that opens Search everything (SearchEverything.jsx re-exports it; FeedView listens), its words in `detail.q`
export const OPEN_SEARCH = "tq-search-open";

// an in-app page link - one the canvas opens - or null (a web address, a task link handled elsewhere, anything unknown)
export const appLink = (href) => {
  const h = String(href || "").trim();
  if (h === SETUP) return h;
  if (!h.startsWith("#") || /^#task=/.test(h)) return null;
  const req = canvasRequestFromHash(h);
  return req && req.kind === "browse" ? h : null;
};

// ...a link in someone else's words (md.jsx's Outside: a message's body) opens the page it names and nothing it asks to fill: its first part
// alone - #new-task&kind=send&to=<them> opened a send ready-addressed, #report=1&line=send&to=<them> a report's recipient (the red team, T8b)
export const placeOnly = (h) => String(h || "").split("&")[0];

// EVERY "#..." LINK IS THE APP'S OWN (TQ-1251: the Assistant's "Open the request" - #new-task - opened the system browser on the desktop app):
// only pages counted as ours, so New, a message or any hash the canvas reads another way got a new tab, which the desktop window hands
// to the browser. A hash never leaves the window: it is followed in place, and the canvas opens what it knows
// ...and A TASK IS A NUMBER: a report's run or an item drawn in a task's view carries an id of its own (processing:pi_...), and a web link
// pressed there was sent to /api/tasks/<that id>/browser/open - refused, the link dead with the server's 422 beside it (the owner, 2026-12-05)
export const taskNum = (tid) => (/^\d+$/.test(String(tid ?? "").trim()) ? Number(tid) : null);
export const inApp = (href) => /^#\S/.test(String(href || "").trim());

// OUTSIDE LINKS GO TO THE SYSTEM BROWSER, THE APP'S OWN STAY IN THE WINDOW (the owner, 2026-11-02). The desktop window hands a new tab
// (target=_blank) to the system browser, so the web alone gets one. `ownPath`: a link to this app - a path of its own, or its address
// written out whole (http://127.0.0.1:<port>/#settings) - as the path, query and hash; null for anything else
const loc = () => (typeof window === "undefined" ? null : window.location);
export const ownPath = (href, here = loc()) => {
  const h = String(href || "").trim();
  if (/^\/(?!\/)/.test(h)) return h;
  if (!here?.origin || !/^https?:\/\//i.test(h)) return null;
  try { const u = new URL(h); return u.origin === here.origin ? `${u.pathname}${u.search}${u.hash}` : null; } catch { return null; }
};
// ...and the road a reply's link takes: `task` (opens it), `page` (the canvas opens it), `app` (the app itself, reloaded in the window),
// `file` (any other path of ours - an /api/ file: saved where it is, never a raw page the window has no Back from) or `outside` (the
// system browser)
export const linkRoad = (href, here = loc()) => {
  const h = String(href || "").trim(), own = ownPath(h, here), root = /^\/?(?:\?[^#]*)?$/;
  const at = own ? own.indexOf("#") : -1, hash = own ? (at >= 0 && root.test(own.slice(0, at)) ? own.slice(at) : "") : h;
  if (/^#task=\d+/.test(hash)) return "task";
  if (appLink(hash) || inApp(hash)) return "page";
  if (own === null) return "outside";
  return root.test(at >= 0 ? own.slice(0, at) : own) ? "app" : "file";
};

// A TASK OPENED ON ITS "WHICH CODE IS THIS ABOUT?" PICKER (failures.pick_repo_href, B24): the link opens the task as #task=N does and
// asks its page for the picker - the same one its repository pill opens. Held here until that task's page takes it (takeRepoPick)
export const PICK_REPO = "tq-pick-repo";
let pickFor = 0;
export const takeRepoPick = (tid) => { if (!tid || Number(tid) !== pickFor) return false; pickFor = 0; return true; };

// open it on the canvas - the same road a bell or a bookmark takes; the same link twice still opens it again
export const openAppLink = (h) => {
  let want = String(h || "").replace(/^#/, "");
  if (!want) return;
  const pick = /^task=(\d+)&pick=repo$/.exec(want);
  if (pick) { want = `task=${pick[1]}`; pickFor = Number(pick[1]); setTimeout(() => window.dispatchEvent(new CustomEvent(PICK_REPO, { detail: { tid: pickFor } })), 0); }
  if (`#${want}` === SETUP) { window.dispatchEvent(new Event("tq-first-run")); return; }
  // ...and SEARCH is a dialog over any view, not a place: its link opens it with the words in its box (concierge.page_href)
  const s = /^search(?:=(.*))?$/.exec(want);
  if (s) { window.dispatchEvent(new CustomEvent(OPEN_SEARCH, { detail: { q: s[1] ? decodeURIComponent(s[1]) : "" } })); return; }
  // ...the same link again is cleared without a step of its own (it was a hash of its own, a bare "#" for Back to land on)
  if (window.location.hash.replace(/^#/, "") === want) window.history.replaceState(window.history.state, "", here(""));
  // ...and what it names opens by the address alone (onPlace), as Back does: ONE ROAD FOR EVERY MOVE (the owner, 2026-11-20)
  window.location.hash = want;
};

// a place by name: "TQ-0012" for a task, a full-screen view's own name, a page's (words.json places)
export const placeLabel = (h) => {
  const at = placeOf(h || ""), t = /^#task=(\d+)$/.exec(at);
  if (t) return `TQ-${t[1].padStart(4, "0")}`;
  return VIEW_AT[at] || (at ? Object.values(NAMED).find((p) => p.href && placeOf(p.href) === at)?.name || "" : "");
};
// ...the address moved: a link, the window's own Back or Forward, the canvas saying where it is
const STEPS = ["popstate", "hashchange", "tq-place"];
export const onStep = (fn) => { STEPS.forEach((e) => window.addEventListener(e, fn)); return () => STEPS.forEach((e) => window.removeEventListener(e, fn)); };

// ONE ROUTER (the 2026-10-19 UI walk, G2): links came in, but nothing the owner did on the canvas was ever written back - Back left
// the app, and #task=11 stood in the address after the walk moved on, so a reload reopened it. The canvas says where it is
// (recordPlace), the browser's Back and Forward and every followed link come back through one listener (onPlace).
const here = (h) => `${window.location.pathname}${window.location.search}${h}`;
//   how: "push"    the owner went somewhere - a page, a section, a task picked - and Back returns
//        "replace" the same step said more exactly, the walk's Next, the server's word, a link already in the address
export const recordPlace = (want, how = "replace") => {
  if (typeof window === "undefined" || placeOf(window.location.hash) === placeOf(want)) return;
  window.history[how === "push" ? "pushState" : "replaceState"](window.history.state, "", here(want));
  window.dispatchEvent?.(new Event("tq-place"));
};
// a followed link fires hashchange (and popstate with it); Back and Forward fire popstate (and hashchange when the hash differs):
// one call per step. `back` is true for a step of history - the only way an address with no place ("") is asked for
export const onPlace = (fn) => {
  let last = null;
  const go = (e) => {
    const h = window.location.hash || "";
    if (last === h) return;
    last = h; setTimeout(() => { last = null; }, 0);
    fn(h, e.type === "popstate");
  };
  window.addEventListener("popstate", go); window.addEventListener("hashchange", go);
  return () => { window.removeEventListener("popstate", go); window.removeEventListener("hashchange", go); };
};

// WHERE A SETTING IS SAVED, as a link (aidefaults.owner_link): a place of words.json, or one connector's card - the claude connection
// lives on Connections' AI CLI agents page (the 2026-10-19 UI walk)
export const ownerHref = (link) => {
  const l = String(link || "");
  return l.startsWith("connector:") ? `#connector=${l.slice(10)}` : l ? placeHref(l) : "";
};

// THE THING A LINK NAMED, IN VIEW AND SHOWN: scrolled to the middle and outlined for a moment (assistantView.css .tq-flash) - a
// knob two screens down the group it opened was a link that seemed to do nothing
const flash = (el) => {
  el.classList?.remove("tq-flash"); void el.offsetWidth; el.classList?.add("tq-flash");
  clearTimeout(el.tqFlash); el.tqFlash = setTimeout(() => el.classList?.remove("tq-flash"), 1800);   // shown again: an earlier timer must not cut it
};
// ...AND KEPT THERE WHILE THE PAGE FINISHES DRAWING (verify, 2026-10-19): one scroll on arrival was undone by whatever loaded above it
// afterwards - Which AI does what's AI panel stands up from a spinner over its rows, so a backups hit landed at the top
// of its group with the setting 1,700px down. The thing's place in the page (its top plus every scroll above it, so a scroll does not
// count as a move) is watched each frame; when the page above it moves, it is brought back. It is marked [data-tq-held] too, so the
// chat's own hold on the card (AssistantView keepTable) holds IT rather than the card's top - two holds on one scroll fought. The
// owner's own scroll, click or key lets go of both at once - a page never pulls back from under them; else the watch ends after HOLD.
const HOLD = 8000, owner = ["wheel", "touchstart", "keydown", "pointerdown"];
const layoutTop = (el) => {
  let y = el.getBoundingClientRect().top;
  for (let p = el.parentElement; p; p = p.parentElement) y += p.scrollTop || 0;   // <html> among them: the window's own scroll
  return y;
};
let letGo = () => {};
// ...LANDED ON IN ONE MOVE (the owner, 2026-12-07, a search hit in Settings: "the whole thing jumped 3 times"): scrolled to at once, then
// brought back each time the panel above it stood up, then lost to the card's own hold. The page is let finish first - nothing on its way
// from the server and the place standing still for STILL frames (WAIT at most) - and only then is it scrolled to, once, and marked held
const STILL = 8, WAIT = 2500;
// ...AND A CHAT IS TOLD IT WAS PLACED (VIEW_PLACED): it keeps its own place (`data-tq-follows-end`), so a search that landed on an old line of a long chat was
// pulled back to where the chat had opened as its rows drew in. At once there, never a glide over rows that are still being drawn - and from then on the
// chat holds the line where it stands (GeneralWorkspace `hold`): brought again (`again`) only where it is out of sight
const bring = (e, how = {}, again = false) => { const chat = e.closest?.("[data-tq-follows-end]"), r = chat && e.getBoundingClientRect(), v = chat?.getBoundingClientRect();
  if (again && chat && r.bottom > v.top && r.top < v.bottom) return;
  e.scrollIntoView?.({ block: "center", ...(chat ? { behavior: "instant" } : how) }); chat?.dispatchEvent(new Event(VIEW_PLACED)); };
// `find` looks it up again each frame: a row redrawn is a new element, and a panel card that stands up late is not there at first
export const focusPlace = (el, find = null) => {
  if (!el && !find) return;
  letGo();
  if (typeof window === "undefined" || !window.requestAnimationFrame) { if (el) { el.scrollIntoView?.({ block: "center" }); flash(el); } return; }
  const t0 = Date.now();
  let cur = null, y = 0, still = 0, landed = false, watching = true;
  const mark = (e) => { cur?.removeAttribute?.("data-tq-held"); cur = e; e.setAttribute?.("data-tq-held", ""); };
  const stop = () => { watching = false; cur?.removeAttribute?.("data-tq-held"); owner.forEach((e) => window.removeEventListener(e, stop, true)); };
  letGo = stop;
  owner.forEach((e) => window.addEventListener(e, stop, true));
  const tick = () => {
    if (!watching || Date.now() - t0 > HOLD) return;                                  // the watch ends; the mark stays till the owner acts
    const e = (find && find()) || (el?.isConnected ? el : null) || (cur?.isConnected ? cur : null);
    if (e) {                                                                            // a row redrawn: between the two it is in neither
      const ny = layoutTop(e);
      if (!landed) {
        still = e === cur && Math.abs(ny - y) <= 2 && !reading() ? still + 1 : 0; cur = e; y = ny;
        if (still >= STILL || Date.now() - t0 > WAIT) { landed = true; cur = null; mark(e); bring(e, { behavior: "smooth" }); flash(e); }
      } else if (e !== cur || Math.abs(ny - y) > 2) {
        if (Math.abs(ny - y) > 2) bring(e, {}, true);
        if (e !== cur) { mark(e); flash(e); }
        y = ny;
      }
    }
    window.requestAnimationFrame(tick);
  };
  window.requestAnimationFrame(tick);
};
