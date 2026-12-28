// EVERY OLD LINK STILL LANDS (the canvas redesign, docs/superpowers/specs/2026-09-29-assistant-canvas-redesign-design.md):
// the tabs are gone, so a link that named one - a notification, the digest, a card's "change the judge", a bookmark -
// becomes a request for the assistant canvas: open this task's view, or post this browse card at this place.
// Pure, so test/canvasLinks.test.mjs can hold every link the app writes. `n` numbers the request; null = not ours.
import { PHONE_GROUP } from "./phoneChats.js";
// Configuration sections renamed: {old name: new} - "How mail is sorted" became one page for every AI job (the owner, 2026-11-23)
const MOVED = { "How mail is sorted": "Which AI does what" };
const REPORT_BUCKETS = ["workflows", "new-invoices", "new-agent"];
// Settings' pages (SettingsView NAV): a link to any other opens the section list - "#settings=foo" crashed the app on
// every reload (the final review, 2026-09-29)
// ...and Phone & chats (the owner, 2026-11-06), which holds the "Assistant on your phone" group: a link to that group lands there
export const SETTINGS_PAGES = ["config", "policies", "phone", "audit", "updates"];
// ABOUT YOU's sections (the owner, 2026-11-06): You, Docs and Memory left Settings for one page of their own; every old link to them
// lands here (aboutAt). `you` is the identity page, opened at once
// ...and SKILLS WENT BACK TO REPORTS the same day (the owner: "it's more about how you work, not about you"): pbAt
export const ABOUT_PAGES = ["you", "docs", "memory"];
const aboutAt = (section, n, more = {}) => ({ kind: "browse", area: "about",
  state: { section: ABOUT_PAGES.includes(section) ? section : null, open: section === "you" ? "you" : null, ...more }, n });
// a document by name: LEARNED.md's own view is Memory's sentences, its What changed list is still the document's
const pbAt = (n, more = {}) => ({ kind: "browse", area: "reports", state: { section: "skills", open: null, ...more }, n });
const docAt = (doc, view, n) => (doc === "learned" && !view ? aboutAt("memory", n) : aboutAt("docs", n, { open: `d:${doc}`, ...(view ? { view } : {}) }));

// WHO A REPORT IS SENT TO, ASKED IN THE CHAT (the owner, 2026-11-02: "send this report to gail@northwind.example every run"): the
// Assistant brings the builder up as #report=<id>&line=send&to=<address>[&how=always] (concierge.report_page) and the route card's box is
// filled for the owner's Save - an act the link asks for once, like &fix=, never a place
export function routeOfHash(hash) {
  const q = new URLSearchParams(String(hash || "").split("&").slice(1).join("&"));
  const line = q.get("line"), to = (q.get("to") || "").trim(), how = q.get("how");
  return ["send", "alert"].includes(line) && to ? { line, to, ...(["always", "never"].includes(how) ? { how } : {}) } : null;
}

// a link to one task - opened over setup, never under it (AssistantView's first read of setup)
export const opensTask = (hash) => canvasRequestFromHash(hash)?.kind === "task";

// a link written while skills were called playbooks - in a comment on a task, a bookmark, an old card - opens the same place
const renamed = (h) => h.replace(/^#playbook=/, "#skill=").replace(/^#(report|about|settings)=(new-)?playbook(s?)(?=$|&)/, "#$1=$2skill$3");

export function canvasRequestFromHash(hash, n = 0) {
  const h = renamed(String(hash || ""));
  let m;
  if ((m = /^#task=(\d+)/.exec(h))) return { kind: "task", tid: Number(m[1]), n };
  // a message by id - a card's "<name>'s message", a bell, the setup list, a digest line: ITS card on the table, the one the walk shows
  // for it (AssistantView.openMsgCard pulls msg:N). It opened a second view of the row - Summary / Message / Triage / Agent - that the
  // owner had taken for gone (2026-10-20: "it should not take you there regardless"); there is no other place a message opens.
  if ((m = /^#(?:msg|message)=(\d+)/.exec(h))) return { kind: "msg", mid: Number(m[1]), n };
  // ...and New's Send something already addressed (Message them, a People hit in the search - trust audit F6): #new-task&kind=send&channel=&to=
  if ((m = /^#new-task(?:&(.*))?/.exec(h))) {
    const q = new URLSearchParams(m[1] || ""), state = Object.fromEntries(["kind", "channel", "to", "name", "text"].filter((k) => q.get(k)).map((k) => [k, q.get(k)]));
    return { kind: "new", n, ...(Object.keys(state).length ? { state } : {}) };
  }
  if ((m = /^#report=([^&]+)/.exec(h))) {
    const v = decodeURIComponent(m[1]);
    // a draft New built (draftHandoff): its kind's shelf, the draft open
    const state = v === "new" ? { section: "reports", open: "new-report" }
      : v === "draft" ? { section: "reports", open: "draft" } : v === "draft-workflow" ? { section: "workflows", open: "draft" }
      // the dashboards' shelf: the list, a new one being described, or a draft New built (dashboards.py)
      : v === "dashboards" ? { section: "dashboards", open: null } : v === "new-dashboard" ? { section: "dashboards", open: "new-dashboard" }
      : v === "draft-dashboard" ? { section: "dashboards", open: "draft" }
      : v === "workflows" ? { section: "workflows", open: null } : v === "skills" ? { section: "skills", open: null }
        // ...and New skill asked for (New's Skill tab): the shelf, its dialog open - `newPb` numbers the ask, so a second one opens it again
        : v === "new-skill" ? { section: "skills", open: null, newPb: n + 1 }
        : REPORT_BUCKETS.includes(v) ? { section: "workflows", open: v }
          : /^\d+$/.test(v) ? { section: "reports", open: Number(v), ...(/&fix=(\d+)/.test(h) ? { fix: Number(/&fix=(\d+)/.exec(h)[1]) } : {}),
            ...(routeOfHash(h) ? { route: routeOfHash(h) } : {}) }
            : { section: "reports", open: null };
    return { kind: "browse", area: "reports", state, n };
  }
  // THE LINK CARRIES ITS TARGET (the 2026-10-19 UI walk): the connector rode in the hash, and its card read the hash once, when it
  // loaded - a link followed while Connections was already open opened nothing. `connector` is the card asked for; the view opens it
  if (/^#cli-agents$/.test(h)) return { kind: "browse", area: "connections", state: { section: null, open: null, connector: "cli-agents" }, n };
  // ...and &step=1: the Assistant brought it up to connect it - the card lights its first step (connectorStep.js)
  // ...and &chats=<name>: its Chats step open with that name searched (troubleshoot.chat_check: "the team group isn't switched on - here")
  // ...and &add=<its place, as JSON>: a NEW card of that kind, filled in with where it points (outbound.connect_fix: an agent's card for a
  // server or database no card of his points at - "Add another", its secret his to type on it)
  if ((m = /^#connector=([\w-]*)/.exec(h))) {
    const chats = m[1] ? /&chats=([^&]*)/.exec(h) : null;
    const add = m[1] ? addOf(/&add=([^&]*)/.exec(h)?.[1]) : null;
    return { kind: "browse", area: "connections", state: { section: null, open: null, ...(m[1] ? { connector: m[1] } : {}),
      ...(m[1] && /&step=1\b/.test(h) ? { step: true } : {}), ...(chats ? { chats: decodeURIComponent(chats[1]) } : {}), ...(add ? { add } : {}) }, n };
  }
  // one section of Connections, its cards open ("#connections=AI — voice": the crossed-out mic's Set up voice AI)
  if ((m = /^#connections=([^&]+)/.exec(h))) return { kind: "browse", area: "connections", state: { section: decodeURIComponent(m[1]), open: null }, n };
  if (/^#connections$/.test(h)) return { kind: "browse", area: "connections", state: { section: null, open: null }, n };
  // About you, and one section of it (#about=docs&doc=soul[&view=changes]); its few hours' Skills (#about=skills, #about=new-skill)
  // land on Reports again
  if ((m = /^#about(?:=([\w-]*))?(?:&doc=(\w+))?(?:&view=(\w+))?/.exec(h))) {
    if (m[1] === "docs" && m[2]) return docAt(m[2], m[3], n);
    return m[1] === "new-skill" ? pbAt(n, { newPb: n + 1 }) : m[1] === "skills" ? pbAt(n) : aboutAt(m[1] || "", n);
  }
  if (/^#settings$/.test(h)) return { kind: "browse", area: "settings", state: { section: null, open: null }, n };
  // ...and a topic and an open post on it (#hub=<topic>&post=<id>): Back from an opened post left the Hub entirely - the address said
  // #hub whatever was open, so the post's opening was no step of history (2026-10-26)
  if ((m = /^#hub(?:=([^&]*))?(?:&post=(\d+))?$/.exec(h))) {
    const section = m[1] ? decodeURIComponent(m[1]) : "", open = m[2] ? Number(m[2]) : null;
    return { kind: "browse", area: "hub", state: section || open != null ? { section, open } : {}, n };
  }
  // one document, and the view to open it on (the opening screen's "learned this week" -> LEARNED.md, What changed)
  // ...on About you now (2026-11-06)
  if ((m = /^#settings=docs&doc=(\w+)(?:&view=(\w+))?/.exec(h))) return docAt(m[1], m[2], n);
  if ((m = /^#settings=([^&]*)(?:&group=([^&]*))?/.exec(h))) {
    // ...a section renamed keeps its old links working: one already said in a chat still lands (MOVED)
    const asked = decodeURIComponent(m[1] || "config") || "config", g = m[2] ? MOVED[decodeURIComponent(m[2])] || decodeURIComponent(m[2]) : "";
    // the phone's knobs left Configuration for Phone & chats: search and the Assistant still say their group, and land on the page
    const [page, group] = asked === "config" && g === PHONE_GROUP ? ["phone", ""] : [asked, g];
    // SKILLS LEFT SETTINGS for the Reports page
    // (the owner, 2026-10-21) - an old link to them still lands, on their new shelf
    // ...and About you took them, with Docs, Memory and the identity page (2026-11-06)
    if (page === "skills") return pbAt(n);
    if (page === "docs" || page === "memory") return aboutAt(page, n);
    if (page === "about") return aboutAt("you", n);
    if (!SETTINGS_PAGES.includes(page)) return { kind: "browse", area: "settings", state: { section: null, open: null }, n };
    // Docs is a shelf of files: its link opens the shelf, not whichever document happens to be first
    // ...and &key=<knob>: the one setting the Assistant brought the page up for (concierge._route), outlined and in view
    // ...and on a page of its own, its one button (#settings=updates&key=update: "update taskuary" brings Updates up with its button lit)
    const knob = (page !== "config" || group) && /&key=([^&]+)/.test(h) ? decodeURIComponent(/&key=([^&]+)/.exec(h)[1]) : "";
    return { kind: "browse", area: "settings", state: { section: page, open: page === "config" ? (group || null) : page, ...(knob ? { knob } : {}) }, n };
  }
  // a connector card's "new skill for this connection" (#skill=new:<type>): the Skills shelf, its New skill asked for that card
  if ((m = /^#skill=new:([\w-]+)/.exec(h))) return pbAt(n, { newFor: m[1] });
  // a skill: Reports -> Skills, that one open in its editor (#skill=new is a new one)
  if ((m = /^#skill=([\w.-]+)/.exec(h))) return pbAt(n, { open: `pb:${m[1]}` });
  return null;
}

// THE ADDRESS OF A PLACE ON THE CANVAS - canvasRequestFromHash read backwards (the 2026-10-19 UI walk: the URL was never written, so
// the browser's Back left the app and a reload reopened a task the walk had moved past). What it cannot name - an open document on
// a shelf, a guide card - is written as the section it sits in; reading the address back lands there.
const enc = encodeURIComponent;
// ONE ADDRESS FOR A SETTING, the twin of settings_schema.href: Python's quote(safe='') escapes !'()* where encodeURIComponent does not, and
// both are held to the same cases (website/test/settingHref.cases.json) - a group named "Mail / routing" opened the wrong anchor from one road
/** A Connect link's place - {server, database, ...} of short words, never more - or null for none or one that is not that shape. */
export function addOf(raw) {
  if (!raw) return null;
  try {
    const o = JSON.parse(decodeURIComponent(raw));
    const ok = o && typeof o === "object" && !Array.isArray(o) ? Object.entries(o).filter(([k, v]) => /^\w{1,40}$/.test(k) && ["string", "number"].includes(typeof v) && String(v).length <= 120) : [];
    return ok.length ? Object.fromEntries(ok.map(([k, v]) => [k, String(v)])) : null;
  } catch { return null; }
}
const q = (s) => enc(String(s)).replace(/[!'()*]/g, (c) => `%${c.charCodeAt(0).toString(16).toUpperCase()}`);
export const settingHref = (group, key) => `#settings=config&group=${q(group)}${key ? `&key=${q(key)}` : ""}`;
export function hashFor(area, s = {}) {
  s = s || {};
  if (area === "new") return "#new-task";
  if (area === "hub") return `#hub${s.section ? `=${enc(s.section)}` : ""}${s.open != null && /^\d+$/.test(String(s.open)) ? `${s.section ? "" : "="}&post=${s.open}` : ""}`;
  if (area === "connections") return s.connector === "cli-agents" ? "#cli-agents"
    : s.connector ? `#connector=${s.connector}${s.chats != null ? `&chats=${enc(s.chats)}` : ""}${s.add ? `&add=${enc(JSON.stringify(s.add))}` : ""}`
    : s.section ? `#connections=${enc(s.section)}` : "#connections";
  if (area === "about") {
    const p = s.section;
    if (p === "docs") return /^d:\w+$/.test(String(s.open || "")) ? `#about=docs&doc=${s.open.slice(2)}${s.view ? `&view=${s.view}` : ""}` : "#about=docs";
    return ABOUT_PAGES.includes(p) ? `#about=${p}` : "#about";
  }
  if (area === "settings") {
    const p = s.section;
    if (!p) return "#settings";
    if (p === "config") return s.open ? settingHref(s.open, s.knob) : "#settings=config";
    return `#settings=${p}${s.knob ? `&key=${enc(s.knob)}` : ""}`;
  }
  if (area === "reports") {
    if (s.section === "skills") return /^pb:[\w.-]+$/.test(String(s.open || "")) ? `#skill=${s.open.slice(3)}` : "#report=skills";
    if (s.section === "workflows") return s.open === "draft" ? "#report=draft-workflow" : REPORT_BUCKETS.includes(s.open) ? `#report=${s.open}` : "#report=workflows";
    if (s.section === "dashboards") return typeof s.open === "number" ? `#report=${s.open}` : s.open === "draft" ? "#report=draft-dashboard"
      : s.open === "new-dashboard" ? "#report=new-dashboard" : "#report=dashboards";
    // ...a run's Fix with AI (&fix=) is an act the link asks for once, not a place: Back to it must not ask again
    return typeof s.open === "number" ? `#report=${s.open}` : s.open === "new-report" ? "#report=new"
      : s.open === "draft" ? "#report=draft" : "#report=reports";
  }
  return "";
}
// the one place an address names - "#connector=" and "#connections" are both the Connections landing, "#skill=x" is Skills -
// so two spellings of the same place are never two steps of history; "" for an address that is no place of the canvas
// ...and the full-screen views, the Board and MetaChat, each by its own address: no canvas request, so nothing else reads one as a page
export const BOARD = "#board", METACHAT = "#metachat";
// METACHAT'S TAB, NOT IN THE MENU YET: true draws it. Its address opens it either way (#metachat), for a look before it is
export const METACHAT_TAB = false;
// ...and which of the top bar's views are drawn there: the Board in Developer mode alone, MetaChat never in the website's demo, which has no recording of it
export const inMenu = (k, { dev = false, demo = false, meta = METACHAT_TAB } = {}) => (k !== "board" || dev) && (k !== "metachat" || meta && !demo);
export const VIEW_AT = { [BOARD]: "Board", [METACHAT]: "MetaChat" }, ADDRESS_OF = { Board: BOARD, MetaChat: METACHAT };
export function placeOf(hash) {
  const own = String(hash || "").trim(); if (VIEW_AT[own]) return own;
  const r = canvasRequestFromHash(hash);
  return !r ? "" : r.kind === "task" ? `#task=${r.tid}` : r.kind === "msg" ? `#msg=${r.mid}` : r.kind === "new" ? "#new-task" : hashFor(r.area, r.state);
}
// THE DAY'S OPENER CLEARS THE TABLE (welcome.arrive) - but not the place the page opened at: the page's first arrive at an address that
// names one asks the server to keep it (`keep`). A reload on #task=1 after a night away drew "Good morning" with Back greyed and the task
// he was on gone (the screen walk, 2026-12-02); kept on the server, so a walk the page opened before the greeting landed is not put down
export const keepsPlace = ({ opening, hash }) => !!(opening && placeOf(hash));
