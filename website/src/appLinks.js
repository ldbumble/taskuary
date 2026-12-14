// THE APP'S OWN PAGES, AS LINKS (the owner, 2026-10-15: "if i ask the assistant to help me set up the intacct api, does it just
// open the sage intacct settings page? it should"). The Assistant names a page the way every other link here does - #connector=
// intacct, #settings=policies, #report=new-agent - and the canvas already knows every one of them (canvasLinks.js). This is the
// one reader: is a link one of ours, and open it.
import { canvasRequestFromHash, placeOf } from "./canvasLinks.js";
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

// the page a reply names, as written: [Open the Sage Intacct connection](#connector=intacct) - else the ONE task it points at
// ([TQ-0123](#task=123)); a reply that mentions several tasks in passing opens none of them
// ...and the same for pages (2026-10-19 UI walk): the model is asked for ONE link, and a reply with two opened the first. Setup is
// never opened from a reply: it is a mode that replaces the whole page, so "open my email settings" answered with a #setup link
// swapped the chat - the answer and the composer with it - for the setup screen. Its link stays in the words, to be pressed.
export const firstAppLink = (text) => {
  const links = [...new Set([...String(text || "").matchAll(/\]\((#[^)\s]+)\)/g)].map((m) => m[1]))];
  const pages = links.map(appLink).filter(Boolean);
  if (pages.length) return pages.length === 1 && pages[0] !== SETUP ? pages[0] : null;
  // ...and a report's run (#msg=N, search.places): opened on the table as a Search pick opens it (the owner, 2026-11-03: "open the report
  // should open the report like search") - one item, as one task is
  const tasks = [...new Set(links.filter((h) => /^#task=\d+$/.test(h)))], runs = [...new Set(links.filter((h) => /^#msg=\d+$/.test(h)))];
  return tasks.length ? (tasks.length === 1 ? tasks[0] : null) : runs.length === 1 ? runs[0] : null;
};
// the words an answer linked a page with - "[AP ageing](#msg=10)" names "AP ageing" - for the line that says it was opened
export const linkName = (text, href) => {
  const m = [...String(text || "").matchAll(/\[([^\]]+)\]\((#[^)\s]+)\)/g)].find((x) => x[2] === href);
  // ...the page's own name: a link worded as the press ("Open the Vendor mailbox") read "Opened Open the Vendor mailbox."
  return m ? m[1].trim().replace(/^open(ed)?\s+(?=(the|your|its|this|that)\s)/i, "") : "";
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
  const d = depth();
  window.location.hash = want;
  window.history.replaceState({ ...window.history.state, tqDepth: d + 1 }, "", window.location.href);   // a step of ours: Back may take it
  PLACES[d + 1] = window.location.hash || "";
};

// HOW MANY STEPS OF OURS STAND BEHIND THIS ONE (TQ-1187: "there is no easily accessible back button" - the desktop window has no browser
// bar, so Alt+Left was the only Back). Each step the app pushes carries its count in history.state; the header's Back shows only over
// one, so it never walks out of the app - a page opened cold from a link has nothing of ours behind it
const depth = () => (typeof window === "undefined" ? 0 : Number(window.history.state?.tqDepth) || 0);
export const canGoBack = () => depth() > 0;
// THE PLACES BEHIND: each step of ours keeps the place it holds - what a page's Back says it returns to (navTarget)
// ...AND BACK IS ONE ROAD, THE BROWSER'S OWN STEP (the owner, 2026-12-14: "clicking back is screwy"): the bar's Back and Alt+Left also opened the
// place behind by a second road (a walk move pulled ahead of the address), so they wrote a walk move the window's own Back never did, for a
// task already under the page - and each road drew it its own way. Every Back, Forward and link now moves the address alone, and the one
// listener (onPlace) opens what it names
const PLACES = [];
export const navBack = () => { if (canGoBack()) window.history.back(); };
// a place by name, as the Back that returns to it says it: "TQ-0012" for a task, the page's own name (words.json places) for a page
export const placeLabel = (h) => {
  const at = placeOf(h || ""), t = /^#task=(\d+)$/.exec(at);
  if (t) return `TQ-${t[1].padStart(4, "0")}`;
  return at ? Object.values(NAMED).find((p) => p.href && placeOf(p.href) === at)?.name || "" : "";
};
// WHAT BACK MEANS, DECIDED HERE ALONE (the owner, 2026-11-23: "why is there Back on the first item?? it should be grayed out" and "it can be
// confusing because back can take you from settings to task"). Two kinds of place, by what the view on screen IS, never by how he got there:
//   a ROW of the walk (a rail row on the table, or the walk's end): plain Back, the row directly above (walk.above - the server's word, its
//     move railwalk.back), greyed on the first row; it never goes to a page he came from
//   a PAGE (Settings, Reports, Connections, an item that is no rail row): "Back to <where>", the place he came from (navBack), never out of the app
// Every Back - the bar's, the narrow window's row, Alt+Left - reads this one answer: { kind, to: "above" | "place" | null, key, label, disabled, why }
// (a row's label and hint are the button's own words, buttons.json "back")
export const navTarget = ({ row = false, above = null, history = canGoBack(), from = PLACES[depth() - 1] } = {}) => {
  if (row) return { kind: "row", to: above ? "above" : null, key: above || null, label: "", disabled: !above, why: "nothing above this one" };
  const name = history ? placeLabel(from) : "";
  return { kind: "page", to: history ? "place" : null, key: null, label: name ? `Back to ${name}` : "", disabled: !history, why: "nothing to go back to" };
};
// ...AND A STEP THE ADDRESS MADE ITSELF IS OURS TOO (reproduced on a scratch app, 2026-11-19): a link or a typed address (location.hash = ...)
// makes an entry with no count, and Back onto it read "nothing behind": the corner arrow went and the bar's Back greyed with places still
// behind. Each such entry is counted the moment it is made, one past the entry it was made from
// ...and the entry the page loaded on is counted too, as the first: unmarked, Back onto it was taken for a new step one past the place it
// came from (the skill page's Back, 2026-12-14: landed on the task as step 2 of 2, so a page's Back named the page he had just left)
// ...its address left as it stands (no URL given): a page with no real address of its own - a test's, an embed - is never asked to rewrite one
let lastDepth = 0;
if (typeof window !== "undefined") {
  if (window.history.state?.tqDepth == null) window.history.replaceState({ ...window.history.state, tqDepth: 0 }, "");
  PLACES[depth()] = window.location.hash || ""; lastDepth = depth();
}
if (typeof window !== "undefined") {
  const stamp = () => { const d = window.history.state?.tqDepth;
    if (d == null) window.history.replaceState({ ...window.history.state, tqDepth: lastDepth + 1 }, "");
    lastDepth = Number(window.history.state?.tqDepth) || 0; PLACES[lastDepth] = window.location.hash || ""; };
  window.addEventListener("hashchange", stamp); window.addEventListener("tq-place", () => { lastDepth = depth(); });
  window.addEventListener("popstate", () => { if (window.history.state?.tqDepth != null) lastDepth = depth(); });
}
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
  const push = how === "push";
  window.history[push ? "pushState" : "replaceState"]({ ...window.history.state, tqDepth: depth() + (push ? 1 : 0) }, "", here(want));
  PLACES[depth()] = want || "";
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
        if (still >= STILL || Date.now() - t0 > WAIT) { landed = true; cur = null; mark(e); e.scrollIntoView?.({ block: "center", behavior: "smooth" }); flash(e); }
      } else if (e !== cur || Math.abs(ny - y) > 2) {
        if (Math.abs(ny - y) > 2) e.scrollIntoView?.({ block: "center" });
        if (e !== cur) { mark(e); flash(e); }
        y = ny;
      }
    }
    window.requestAnimationFrame(tick);
  };
  window.requestAnimationFrame(tick);
};
