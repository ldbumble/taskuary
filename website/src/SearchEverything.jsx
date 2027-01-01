// ONE SEARCH OVER EVERYTHING (the owner, 2026-10-13: "i want to be able to search for anything so search would bring up
// tasks/emails/chats/pr etc etc with little pill on it for channel/task/email"). The rail's filter found a task by its
// words and a source by its name, and a mail no task held was findable from nowhere. This is the one box: the bar at
// the top of the rail (or Ctrl+K anywhere) opens it, and every hit wears its kind's or its channel's mark, under its kind's name (searchHits.js).
// ...AND IT KNOWS ITS FILTER WORDS (the owner, 2026-12-25, of GitHub's: "I love that search as well"): typed or picked in the one box, nothing
// beside it - the row of chips, Done today among them, is `is:closed when:today` now (searchWords.js).
import { label as buttonLabel } from "./buttons.js";
import React, { useEffect, useMemo, useRef, useState } from "react";
import { Box, Button, Dialog, IconButton, Tooltip } from "@mui/material";
import SearchIcon from "@mui/icons-material/Search";
import CloseIcon from "@mui/icons-material/Close";
import api from "./api";
import { OPEN_SEARCH, focusPlace, openAppLink } from "./appLinks.js";
import { prefetchTask } from "./taskDetail.js";
import { aloneAs, arrange, asks, channelsFor, countWords, groupsHere, hitAge, kindOf, kindsIn, lineOf, marks, messageLink, meta, nothingMatches, nothingYet, personHits, terms, totalOf } from "./searchHits.js";
import { KIND_WORDS, added, everythingWords, parts } from "./searchWords.js";
import { SearchLine, SearchMark, WordRows, useWords } from "./SearchField.jsx";
import { BORDER, DIM, FAINT, INK, PANEL, REST } from "./theme.jsx";
import { useOverlay } from "./overlays.js";
import { NoCard } from "./NoCard.jsx";

// the matched words, heavier and in full ink - no wash behind them: on a list of a dozen the highlighter was all one saw (2026-12-25)
const Marked = ({ text, words }) => marks(text, words).map((p, i) => (p.hit
  ? <Box key={i} component="mark" sx={{ bgcolor: "transparent", color: INK, fontWeight: 700 }}>{p.t}</Box>
  : <React.Fragment key={i}>{p.t}</React.Fragment>));

const Kbd = ({ children }) => (
  <Box component="kbd" sx={{ fontFamily: "inherit", fontSize: 11, color: FAINT, minWidth: 18, height: 18, px: 0.5, display: "inline-flex", alignItems: "center", justifyContent: "center", boxSizing: "border-box",
    borderRadius: "5px", border: `1px solid ${BORDER}`, whiteSpace: "nowrap" }}>{children}</Box>
);

// The bar on the TOP LINE of the app (the owner, 2026-10-14: "it should be on top line not on top of the work rail"): it looks
// like a box and opens the real one, wherever the dialog is mounted (FeedView listens for OPEN_SEARCH).
export { OPEN_SEARCH };
export const openSearch = () => window.dispatchEvent(new Event(OPEN_SEARCH));
// THE KEY THAT OPENS IT, everywhere: "/" as on GitHub, pressed where nothing is being typed - in a box, a terminal or a dialog it is a slash - and
// Ctrl+K from anywhere, as before
export const isSearchKey = (e) => (e.key === "/" && !e.ctrlKey && !e.metaKey && !e.altKey ? !e.target?.closest?.("input, textarea, select, [contenteditable=true], .MuiModal-root")
  : (e.ctrlKey || e.metaKey) && !e.altKey && String(e.key).toLowerCase() === "k");
// a hit was picked: the page around the search (TaskHubPage) brings Chat up, which is where a pick is drawn
export const SEARCH_PICKED = "tq-search-picked";
export const searchPicked = () => window.dispatchEvent(new Event(SEARCH_PICKED));
// ...AND AN ITEM PICKED IS BROUGHT BACK (the owner, 2026-12-01: "if you search to bring back it resets the status to back on rail"): the pick's
// own open carries `back` (railwalk.open) - an FYI, a report, an idea off the rail comes back onto it unread and stays until he reads it. Said
// by the open itself, never a clock: a link, a card's Based on, a rail click open with no `back`
export const PICK = { back: true };
// ...and AT A PHONE'S WIDTH THE SAME BUTTON, as its icon (the 2026-10-19 UI walk, G13): the bar was display:none there, so a
// phone had no search at all
export function SearchBar({ onOpen }) {
  return (
    <Box component="button" type="button" onClick={onOpen} data-tq-search-open="true" aria-label="Search everything (/)" aria-keyshortcuts="/ Control+K"
      sx={{ display: "flex", alignItems: "center", justifyContent: { xs: "center", sm: "flex-start" }, gap: 0.9,
        width: { xs: 32, sm: "100%" }, height: 32, px: { xs: 0, sm: 1.1 }, cursor: "text",
        border: `1px solid ${BORDER}`, borderRadius: "9px", bgcolor: PANEL, fontFamily: "inherit", textAlign: "left",
        transition: "border-color .15s, box-shadow .15s",
        "&:hover": { borderColor: "var(--tq-border, #cfc7bb)", boxShadow: REST } }}>
      <SearchIcon sx={{ fontSize: 16, color: FAINT }} />
      <Box component="span" sx={{ flex: 1, fontSize: 12.5, color: FAINT, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis",
        display: { xs: "none", sm: "block" } }}>Search everything</Box>
      <Box component="span" sx={{ display: { xs: "none", sm: "inline-flex" } }}><Kbd>/</Kbd></Box>
    </Box>
  );
}

// MESSAGE THEM (the owner's idea, trust audit F6, 2026-10-28): a person found is someone to write to - on the channels New's own Send something
// can reach them on (searchHits.channelsFor), and the pick opens that compose already addressed, the way the New button's does
const CHANNEL_WORDS = { email: "Email", teams: "Teams", whatsapp: "WhatsApp", telegram: "Telegram", imessage: "iMessage", discord: "Discord", slack: "Slack" };
function MessageThem({ person, onGo, sx }) {
  const [ways, setWays] = useState(null);
  const ask = () => api.get("/api/send-targets").then(({ data }) => setWays(channelsFor(person, data?.data))).catch(() => setWays([]));
  const btn = { font: "inherit", fontSize: 12, color: "var(--tq-link, #55697a)", bgcolor: "transparent", border: 0, p: 0, cursor: "pointer", "&:hover": { textDecoration: "underline" } };
  return (
    <Box data-tq-message-them={person.to} onMouseDown={(e) => e.preventDefault()} onClick={(e) => e.stopPropagation()}
      sx={{ display: "flex", alignItems: "center", gap: 0.6, flexWrap: "wrap", flexShrink: 0, ...sx }}>
      {ways === null ? <Box component="button" type="button" data-tq-message-open="" onClick={ask} sx={btn}>Message them</Box>
        : !ways.length ? <Box component="span" sx={{ fontSize: 11.5, color: FAINT }}>Nothing here can reach them yet</Box>
        : <>{ways.length > 1 && <Box component="span" sx={{ fontSize: 11.5, color: FAINT }}>on</Box>}
          {ways.map((w) => <Box key={w.channel} component="button" type="button" data-tq-message-channel={w.channel} onClick={() => onGo(w)} sx={btn}>
            {ways.length > 1 ? CHANNEL_WORDS[w.channel] || w.channel : `Message them on ${CHANNEL_WORDS[w.channel] || w.channel}`}</Box>)}</>}
    </Box>
  );
}

// ONE LINE OF WHAT IT IS, ONE OF WHY (2026-12-25): the mark it came by, its title, then who, where and the words around the match on one line;
// its task and its age stand quiet at the right. A task's mark says whether it is closed
function Row({ hit, words, on, id, onPick, onTask, onHover, onMessage }) {
  const closed = ["done", "dropped"].includes(hit.status), task = hit.type === "task", m = meta(hit).filter((x) => !(task && closed && x === "closed"));
  const ref = useRef(null), age = hitAge(hit);
  useEffect(() => { if (on) ref.current?.scrollIntoView({ block: "nearest" }); }, [on]);
  const under = [...m, hit.why, hit.snippet].filter(Boolean).join(" · ");
  return (
    // ...named by its title and kind, and a press to the Assistant (pageView data-tq-view-press): "open the first hit" clicks it here
    <Box ref={ref} id={id} role="option" aria-selected={on} data-tq-search-hit={hit.id} aria-label={`${hit.title || "untitled"} (${kindOf(hit).label}${closed ? ", closed" : ""})`}
      onClick={() => onPick(hit)} onMouseMove={onHover} onMouseDown={(e) => e.preventDefault()}
      sx={{ display: "flex", gap: 1.25, alignItems: "center", px: 1.25, py: 0.85, mx: 0.75, borderRadius: "8px", cursor: "pointer", bgcolor: on ? "var(--tq-inset, #f0ebe3)" : "transparent" }}>
      <Box sx={{ width: 20, display: "flex", justifyContent: "center", flexShrink: 0 }}>
        <SearchMark name={task ? (closed ? "closed" : "open") : hit.type} channel={!task && hit.mid && !["advisor", "report"].includes(hit.type) ? hit.channel : ""} sx={task && closed ? { color: "var(--tq-success, #5f7a5f)" } : undefined} /></Box>
      <Box sx={{ flex: 1, minWidth: 0 }}>
        <Box sx={{ display: "flex", alignItems: "baseline", gap: 0.75, minWidth: 0 }}>
          <Box sx={{ fontSize: 13.5, fontWeight: 500, color: INK, lineHeight: 1.4, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}><Marked text={hit.title} words={words} /></Box>
          {hit.more > 0 && <Box component="span" sx={{ fontSize: 11.5, color: FAINT, flexShrink: 0 }}>+{hit.more}</Box>}
        </Box>
        {/* the sender and the place are marked too, and a match nothing on the row shows is said (search.py `why`) */}
        {!!under && <Box sx={{ fontSize: 12, color: DIM, lineHeight: 1.45, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}><Marked text={under} words={words} /></Box>}
      </Box>
      {hit.type === "person" && onMessage && <MessageThem person={hit} onGo={(w) => onMessage(w)} />}
      {hit.ref && (
        <Tooltip title={task ? (closed ? "Closed - open it to read or reopen it" : "Open the task") : "Open the task it is on"}>
          <Box component="button" type="button" data-tq-search-task={hit.tid} onMouseDown={(e) => e.preventDefault()} onClick={(e) => { e.stopPropagation(); onTask(hit.tid); }}
            sx={{ display: { xs: "none", sm: "block" }, flexShrink: 0, font: "inherit", fontSize: 11.5, color: FAINT, bgcolor: "transparent", border: 0, p: 0, cursor: "pointer", "&:hover": { color: "var(--tq-link, #55697a)", textDecoration: "underline" } }}>{hit.ref}</Box>
        </Tooltip>
      )}
      {!!age && <Box component="span" sx={{ flexShrink: 0, minWidth: 28, textAlign: "right", fontSize: 11.5, color: FAINT, fontVariantNumeric: "tabular-nums" }}>{age}</Box>}
    </Box>
  );
}

// FOCUS GOES TO WHAT WAS OPENED (the 2026-10-19 UI walk): the dialog gave it back to the search bar, a screen away from the task.
// ...AND STAYS THERE WHILE IT LANDS (verify, 2026-10-20): a task already on the table was focused on the first frame, its card drew
// again and focus fell to the page; a setting or a connection was never focused at all. `find` is asked each frame - a box redrawn is
// a new element, a knob stands up after its group - and focus is put back on it until it has held still for HOLD; the owner's own
// key, click or scroll lets go at once (appLinks.focusPlace holds the scroll the same way). Its own terminal keeps the keys.
const ITEM = "[data-tq-canvas-item]", HOLD = 1500, OWNER = ["keydown", "pointerdown", "wheel", "touchstart"];
const focusOpened = (find) => {
  if (typeof window === "undefined" || !window.requestAnimationFrame) return;
  const t0 = Date.now();
  let on = true, last = null, since = 0;
  const stop = () => { on = false; OWNER.forEach((e) => window.removeEventListener(e, stop, true)); };
  OWNER.forEach((e) => window.addEventListener(e, stop, true));
  const tick = () => {
    if (!on) return;
    const el = find(), now = Date.now();
    if (el !== last) { last = el; since = now; }
    if (el && !el.contains(document.activeElement)) {
      // a knob's row takes focus without joining the Tab order, as the canvas's boxes do (CanvasItem tabIndex -1)
      if (!el.hasAttribute("tabindex")) { el.setAttribute("tabindex", "-1"); el.style.outline = "none"; }
      el.focus({ preventScroll: true });
    }
    if (now - t0 < 5000 && (!el || now - since < HOLD)) window.requestAnimationFrame(tick); else stop();
  };
  window.requestAnimationFrame(tick);
};
// what each kind of pick opened: the box holding the task; for a mail no task holds, the box that was not on the table before; for
// a setting or a connection, the place its link names (focusPlace's [data-tq-held] - a knob) else the open card it landed on
const fresh = (sel, before) => [...document.querySelectorAll(sel)].find((e) => !before.has(e));
const opened = (h) => {
  const before = new Set(document.querySelectorAll(`${ITEM}, [data-tq-held]`));
  if (h.href) return () => fresh("[data-tq-held]", before) || document.querySelector("[data-tq-browse-one]");
  if (h.tid) return () => document.querySelector(`${ITEM} [data-tq-task-page="${Number(h.tid)}"]`)?.closest(ITEM);
  return () => fresh(ITEM, before);
};

// AN ANSWER AS SOON AS THERE IS ONE (measured 2026-12-25: 180 ms of waiting for a pause, then the hits held back until Microsoft's and Google's
// directories had answered too): asked 60 ms after a key, the ask before it dropped, and words already answered are drawn at once
const ASK_MS = 60, LATE_MS = 400;
const isStart = (text) => !String(text || "").trim();

export default function SearchEverything({ open, onClose, onOpenTask, onOpenMessage, onPickSource, query = "" }) {
  const [retry, setRetry] = useState(0);
  const [q, setQ] = useState(""), [res, setRes] = useState(null), [late, setLate] = useState(null), [known, setKnown] = useState(null);
  useOverlay(open, onClose);              // ...one overlay at a time, shut when the page under it moves (overlays.js)
  const [at, setAt] = useState(null);     // the row he moved to; null, the one Enter means by itself (`first`)
  const kept = useRef(new Map());
  // the page under it, read as it opens: its own things lead, in what is offered and in what is found
  const here = useMemo(() => (open ? groupsHere(window.location.hash) : []), [open]);
  const filterWords = useMemo(() => everythingWords(known, CHANNEL_WORDS, here.flatMap(kindsIn)), [known, here]);
  const change = (v) => { typed.current = v; if (held.current !== v.trim()) held.current = ""; setQ(v); setAt(null); };
  // ENTER OPENS WHAT WAS TYPED (the 2026-10-19 UI walk, G9): Enter straight after typing opened the LAST query's top hit - the rows
  // on screen were still the old words' - or, before any answer, did nothing. The rows count only when they answer the words in
  // the box (`settled`); an Enter before that is held for these words and spent on their answer's first row
  const typed = useRef(""), held = useRef("");
  const box = useWords(q, change, filterWords, isStart(q) ? 99 : 5), offered = box.rows;
  const settled = !!res && res.q === q.trim();
  useEffect(() => { if (!open) { setQ(""); setRes(null); setLate(null); setAt(null); kept.current.clear(); typed.current = held.current = ""; }
    else api.get("/api/search/words").then(({ data }) => setKnown(data)).catch(() => {}); }, [open]);
  // ...and opened by the chat's link with words (appLinks #search=): they stand in the box, searched as if typed
  useEffect(() => { if (open && query) { typed.current = query; box.set(query); } }, [open, query]);
  useEffect(() => {
    const t = q.trim();
    setLate(null);
    if (!asks(t)) { setRes(null); held.current = ""; return undefined; }
    // ...a directory is asked only for a name nobody here has, and what it finds stands under the rest: rows on screen never move for it
    let alive = true, wait = 0;
    const stop = new AbortController();
    const show = (r) => { if (!alive) return; setRes(r); setAt(null);
      if (!r.failed && t.length > 2 && terms(t).join(" ") === t && !r.hits.some((h) => h.type === "person")) wait = setTimeout(() => api.get("/api/people/search", { params: { q: t }, signal: stop.signal })
        .then(({ data }) => { if (alive) setLate(personHits(data?.data).slice(0, 4)); }).catch(() => {}), LATE_MS); };
    const had = kept.current.get(t);
    if (had) show(had);
    else wait = setTimeout(() => api.get("/api/search", { params: { q: t }, signal: stop.signal })
      .then(({ data }) => { const r = { ...data, hits: data?.hits || [], q: t }; kept.current.set(t, r); show(r); })
      .catch(() => show({ q: t, hits: [], failed: true })), ASK_MS);
    return () => { alive = false; stop.abort(); clearTimeout(wait); };
  }, [q, retry]);
  const hits = res?.hits || [];
  // ...one kind asked for by name is shown whole; everything at once, a few of each
  const whole = parts(q).some((p) => p.key === "is" && !["open", "closed"].includes(p.value));
  const words = useMemo(() => terms(res?.q), [res]);
  const shown = useMemo(() => arrange(hits, whole ? 0 : 6, words, here), [hits, whole, words, here]);
  const book = late?.length ? late : [], rows = [...offered, ...shown.flat, ...book];
  // ...no card for the system he looked for, over Connections or asked for as one: what works today, and a card asked for (NoCard.jsx)
  const noCard = settled && !res.failed && words.length > 0 && !hits.some((h) => h.type === "connector") && (here.includes("Connections") || parts(q).some((p) => p.key === "is" && /^connect/.test(p.value)));
  // WHAT ENTER MEANS: the first thing found, always, for plain words - someone typing "mail" and Enter wants what it found, and a filter that stepped in
  // ahead of it (2026-12-25) was a surprise. The filter is Tab, a click or one arrow up; Enter takes it where a key is being finished (is:op) or
  // where nothing was found
  const first = isStart(q) ? -1 : box.keyed || (settled && !shown.flat.length && offered.length) ? 0 : offered.length, now = at ?? first;
  // the highlighted hit's task is read while it is highlighted, so Enter opens it whole - not an empty frame first (taskDetail.js, G8)
  const aheadTid = settled && now >= offered.length ? rows[now]?.tid || 0 : 0;
  useEffect(() => { if (aheadTid) prefetchTask(api, aheadTid, true); }, [aheadTid]);

  // ...Message them: the search goes, and New's Send something opens on the canvas, addressed (CanvasBrowse -> NewSheet)
  const message = (w) => { onClose(); searchPicked(); openAppLink(messageLink(w)); };
  const pick = (h) => {
    if (!h) return;
    // ...a person stays in the box: their address becomes the words, and what they sent and the tasks they are on come up
    if (h.type === "person") { box.set(h.to); return; }
    const find = h.type === "source" ? null : opened(h);
    onClose();
    // ...a report's run (its link names the message) opens as a message hit does, so its open is the pick's own
    const mid = /^#msg=(\d+)$/.exec(h.href || "")?.[1];
    if (mid && onOpenMessage?.(Number(mid), h, PICK)) { /* opened, brought back */ }
    // a setting or a connection: the page that holds it, by its link - the road every in-app link takes, which brings it to view
    else if (h.href) { searchPicked(); openAppLink(h.href); }
    // A task pick reopens a closed task as part of the walk move.
    // ...and one found by a line of its agent chat, scrolled to that line (search.py _chat)
    else if (h.type === "task") { onOpenTask?.(h.tid, h, PICK); if (lineOf(h)) focusPlace(null, () => document.querySelector(lineOf(h))); }
    else if (h.type === "source") onPickSource?.(h.pick);
    else if (!onOpenMessage?.(h.mid, h, PICK) && h.tid) onOpenTask?.(h.tid, h, PICK);
    if (find) focusOpened(find);
  };
  // the held Enter, spent when its words' answer lands - on nothing, when they found nothing (the empty line says so)
  useEffect(() => {
    if (!held.current || !settled || held.current !== res.q) return;
    held.current = ""; if (shown.flat.length) pick(shown.flat[0]); else if (offered.length) box.pick(offered[0]);
  });
  const key = (e) => {
    if (e.nativeEvent?.isComposing) return;
    const n = rows.length;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!n) return setAt(null);
      const next = e.key === "ArrowDown" ? (now + 1) % n : now < 1 ? n - 1 : now - 1;
      setAt(next);
      // Result rows reveal themselves. Reveal filters only on keyboard navigation, never on hover.
      if (next < offered.length) document.getElementById(`tq-search-${next}`)?.scrollIntoView({ block: "nearest" });
    } else if (e.key === "Tab" && !e.shiftKey && offered.length) { e.preventDefault(); box.pick(offered[now >= 0 && now < offered.length ? now : 0]); }
    else if (e.key === "Enter") {
      e.preventDefault();
      const t = typed.current.trim();
      if (now >= 0 && now < offered.length) box.pick(offered[now]);
      else if (settled && res.q === t) pick(rows[now]);
      else if (asks(t)) held.current = t;
    }
  };
  // "8 of 23" where a group is cut, and the press that shows them all
  const all = totalOf(res), count = !hits.length ? "" : all.n > shown.flat.length || all.more ? `${shown.flat.length} of ${countWords(all)}` : `${all.n} found`;
  let i = offered.length - 1;
  const line = (h) => { i += 1; const n = i; return (
    <Row key={h.id} id={`tq-search-${n}`} hit={h} words={words} on={n === now} onPick={pick} onHover={() => n !== now && setAt(n)} onMessage={aloneAs(res) ? null : message}
      onTask={(tid) => { const find = opened({ tid }); onClose(); onOpenTask?.(tid, null, PICK); focusOpened(find); }} />); };
  const head = (name, n, more) => (
    <Box sx={{ display: "flex", alignItems: "baseline", gap: 0.75, px: 2, pt: 1.5, pb: 0.5, fontSize: 12, color: FAINT }}>
      <Box component="span" sx={{ fontWeight: 600 }}>{name}</Box>{n}
      {more && <Box component="button" type="button" data-tq-search-all={name} onMouseDown={(e) => e.preventDefault()} onClick={more}
        sx={{ ml: "auto", p: 0, border: 0, bgcolor: "transparent", cursor: "pointer", font: "inherit", color: "var(--tq-link, #55697a)", "&:hover": { textDecoration: "underline" } }}>Show all</Box>}
    </Box>
  );
  return (
    // no disableRestoreFocus (verify, 2026-10-20): Esc left focus on the page, and words typed next went nowhere - a cancel gives it
    // back to where it was (the chat's composer); a pick moves it on from there, to what it opened (focusOpened)
    // ...a view of its own to the Assistant (pageView.js: a dialog over the page is the page): its box to type in, its hits to press
    // ...and a pick puts it away in the frame that draws what it opened: fading out, it stood over the task already drawn under it (2026-11-18)
    <Dialog open={open} onClose={onClose} data-tq-search="true" data-tq-view="search" data-tq-view-label={q.trim() ? `Search everything, for “${q.trim()}”` : "Search everything"}
      sx={{ "& .MuiDialog-container": { alignItems: "flex-start" }, ...(open ? {} : { visibility: "hidden" }) }}
      PaperProps={{ "aria-label": "Search everything", sx: { mt: { xs: "8px", sm: "9vh" }, width: 640, maxWidth: { xs: "calc(100vw - 16px)", sm: "calc(100vw - 32px)" }, bgcolor: PANEL, overflow: "hidden", m: { xs: 1, sm: 2 } } }}>
      <Box sx={{ display: "flex", alignItems: "center", gap: 1.25, pl: 2, pr: 1, height: 52, borderBottom: `1px solid ${BORDER}`, fontSize: 16 }}>
        <SearchIcon aria-hidden sx={{ fontSize: 20, color: FAINT, flexShrink: 0 }} />
        <SearchLine {...box.line} autoFocus onKeyDown={key} placeholder="Search or type a filter" aria-label="Search everything" data-tq-search-input="true" sx={{ height: 28 }}
          role="combobox" aria-expanded={rows.length > 0} aria-controls="tq-search-list" aria-autocomplete="list" aria-activedescendant={now >= 0 && rows[now] ? `tq-search-${now}` : undefined} />
        {!isStart(q) && <Box component="button" type="button" data-tq-search-clear="" onMouseDown={(e) => e.preventDefault()} onClick={() => box.set("")}
          sx={{ border: 0, bgcolor: "transparent", font: "inherit", fontSize: 12, color: FAINT, cursor: "pointer", px: 0.75, py: 0.5, borderRadius: "6px", "&:hover": { color: INK } }}>Clear</Box>}
        <Tooltip title="Close (Esc)"><IconButton size="small" aria-label="Close search" data-tq-search-close="" onClick={onClose}><CloseIcon sx={{ fontSize: 18, color: FAINT }} /></IconButton></Tooltip>
      </Box>
      {/* ONE HEIGHT, whatever is in it: the box grew and shrank under the words at every key. Rows that still answer the words before are drawn
          faint only when their answer is slow in coming - they are not what Enter opens */}
      <Box id="tq-search-list" role="listbox" aria-label="Suggestions and results" data-tq-search-settled={settled ? "true" : "false"} sx={{ height: { xs: "min(66dvh, 432px)", sm: "min(54vh, 404px)" }, overflowY: "auto", py: 0.75 }}>
        <WordRows rows={offered} at={now} id="tq-search" onPick={box.pick} onHover={setAt} />
        <Box sx={{ opacity: res && !settled ? 0.5 : 1, transition: res && !settled ? "opacity .15s .35s" : "none" }}>
          {settled && !rows.length && !noCard && <Box data-tq-search-none="" sx={{ px: 3, pt: 8, textAlign: "center", fontSize: 13, color: DIM }}>
            {res.failed ? <><span role="alert">Search failed. </span>
              <Button size="small" onClick={() => { setRes(null); setRetry((n) => n + 1); }}>{buttonLabel("try_again")}</Button></> : words.length ? nothingMatches(res.q) : "Nothing here fits that."}</Box>}
          {shown.groups.map((g) => { const t = totalOf(res, g.group), cut = t.n > g.hits.length || t.more, by = kindsIn(g.group).map((k) => KIND_WORDS[k]).filter(Boolean);
            return <Box key={g.group}>{head(g.group, cut ? `${g.hits.length} of ${countWords(t)}` : g.hits.length, cut && !whole && by.length ? () => box.set(added(q, ...by)) : null)}{g.hits.map(line)}</Box>; })}
          {noCard && <Box sx={{ px: 2, pt: 2, pb: 1 }}><NoCard q={words.join(" ")} onSignins={() => { onClose(); searchPicked(); openAppLink("#connections=Sign-ins"); }} onDone={onClose} /></Box>}
          {settled && !!book.length && <Box data-tq-search-late="">{head("From your address book", book.length)}{book.map(line)}</Box>}
        </Box>
        {settled && aloneAs(res) && <Box data-tq-search-alone="" sx={{ px: 2.5, py: 1.25, fontSize: 12.5, color: DIM }}>{nothingYet(aloneAs(res))}
          <MessageThem person={hits[0]} onGo={message} sx={{ mt: 0.9 }} /></Box>}
      </Box>
      {/* the keys are a keyboard's, and each group says its own count: a phone keeps the room */}
      <Box sx={{ display: { xs: "none", sm: "flex" }, alignItems: "center", gap: 2, px: 2, height: 36, borderTop: `1px solid ${BORDER}`, fontSize: 11.5, color: FAINT }}>
        <Box data-tq-search-keys="" sx={{ display: "flex", alignItems: "center", gap: 2, flexShrink: 0 }}>
          <Box sx={{ display: "flex", alignItems: "center", gap: 0.5 }}><Kbd>↑</Kbd><Kbd>↓</Kbd>Move</Box>
          <Box sx={{ display: "flex", alignItems: "center", gap: 0.5 }}><Kbd>↵</Kbd>Open</Box>
          {offered.length > 0 && <Box sx={{ display: "flex", alignItems: "center", gap: 0.5 }}><Kbd>Tab</Kbd>Add filter</Box>}
        </Box>
        <Box sx={{ flex: 1 }} />
        {!!count && <Box data-tq-search-count="" sx={{ whiteSpace: "nowrap" }}>{count}</Box>}
      </Box>
    </Dialog>
  );
}
