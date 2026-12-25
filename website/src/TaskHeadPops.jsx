import React, { useEffect, useRef, useState } from "react";
import { IconButton, Menu, MenuItem, Popover, Tooltip } from "@mui/material";
import MoreHorizIcon from "@mui/icons-material/MoreHoriz";

// A QUIET CORNER BUTTON IN THE TASK'S HEADER (the owner, 2026-11-06: "AI used" and "Talk to this agent from…" must not sit at the bottom of the
// chat): an icon with its tooltip beside Expand and the X, its content in a popover under it
// ...`wide`: a popover with code in it (Changes) - a diff at 380px is a column of wrapped lines
// ...AND WHILE IT STANDS OPEN NOTHING UNDER IT SCROLLS BY ITSELF (walk 4, 2026-11-19: Chat detail opened, the task's header went from y=133 to
// y=468 as the canvas scrolled to the cards above it, twice in three tries, its cause never caught on a scratch app): every scroller around the
// button and in the task's chat is held where it stood until it shuts - his own wheel or key moves it, as anywhere
const heldScrolls = (btn) => {
  const els = new Set();
  for (let e = btn?.parentElement; e && e !== document.body; e = e.parentElement) if (e.scrollHeight > e.clientHeight + 1) els.add(e);
  btn?.closest?.("[data-tq-task-page]")?.querySelectorAll(".tq-aui-viewport").forEach((e) => els.add(e));
  const at = new Map([...els].map((e) => [e, e.scrollTop]));
  let his = false;
  const mine = () => { his = true; }, keep = (ev) => { const e = ev.target; if (!his && at.has(e) && e.scrollTop !== at.get(e)) e.scrollTop = at.get(e); else at.set(e, e.scrollTop); };
  els.forEach((e) => e.addEventListener("scroll", keep, { passive: true }));
  ["wheel", "touchmove", "keydown"].forEach((k) => window.addEventListener(k, mine, { capture: true, passive: true }));
  return () => { els.forEach((e) => e.removeEventListener("scroll", keep)); ["wheel", "touchmove", "keydown"].forEach((k) => window.removeEventListener(k, mine, { capture: true })); };
};
// ...held from the press itself, before anything opens, until it is shut
const useHeadPop = () => {
  const [at, setAt] = useState(null), held = useRef(null);
  useEffect(() => () => held.current?.(), []);
  const drop = () => { held.current?.(); held.current = null; };
  return { at, open: (btn) => { drop(); held.current = heldScrolls(btn); setAt(btn); }, shut: () => { drop(); setAt(null); } };
};
function HeadPop({ id, icon, title, children, wide = false }) {
  const { at, open, shut } = useHeadPop();
  return <>
    <Tooltip title={title}><IconButton size="small" data-tq-head-pop={id} aria-label={title} aria-haspopup="dialog" aria-expanded={!!at}
      onClick={(e) => open(e.currentTarget)} sx={{ color: "var(--tq-link, #41525f)", flexShrink: 0 }}>{icon}</IconButton></Tooltip>
    <HeadPopBody id={id} at={at} wide={wide} onShut={shut}>{children}</HeadPopBody>
  </>;
}
// ...and opening it moves nothing under it (walk 2, 2026-11-19: Chat detail threw the canvas down half a screen): no scroll lock - it
// turned the page's body into a scroller of its own (overflow hidden over the app's clip) - and the focus kept where it was
function HeadPopBody({ id, at, wide = false, onShut, children }) {
  return <Popover open={!!at} anchorEl={at} onClose={onShut} disableScrollLock disableAutoFocus disableRestoreFocus anchorOrigin={{ vertical: "bottom", horizontal: "right" }}
    transformOrigin={{ vertical: "top", horizontal: "right" }} slotProps={{ paper: { "data-tq-head-pop-body": id, sx: { p: 1.5, width: wide ? 760 : 380, maxWidth: "92vw", maxHeight: wide ? "75vh" : "60vh", overflowY: "auto" } } }}>
    {at && children}</Popover>;
}
// THE HEAD'S CORNER BUTTONS, each its popover - and where the head is a phone's (`slim`) one "More" that lists them by name: side by side
// they ran off its right edge with the X (2026-12-25). `said`: what the row had no room for, said at the list's top; `acts`: a control of the head's
// that stands in the list there ({ id, title, icon, off, press }); `btn`: the More button, for a menu of theirs to open under
export default function HeadPops({ slim, pops, said = "", acts = [], btn = null }) {
  return slim ? <CompactHeadPops pops={pops} said={said} acts={acts} btn={btn} /> : pops.map(({ body, ...p }) => <HeadPop key={p.id} {...p}>{body}</HeadPop>);
}

// Crossing the width threshold unmounts this menu and releases any held scroll positions.
function CompactHeadPops({ pops, said, acts, btn }) {
  const [menu, setMenu] = useState(null), [id, setId] = useState(null), { at, open, shut } = useHeadPop(), own = useRef(null), more = btn || own;
  const shown = pops.find((p) => p.id === id);
  return <>
    <IconButton ref={more} size="small" aria-label="More about this task" aria-haspopup="menu" aria-expanded={!!menu} data-tq-head-more="" onClick={(e) => setMenu(e.currentTarget)}
      sx={{ color: "var(--tq-link, #41525f)", flexShrink: 0 }}><MoreHorizIcon sx={{ fontSize: 16 }} /></IconButton>
    <Menu anchorEl={menu} open={!!menu} onClose={() => setMenu(null)} disableScrollLock>
      {!!said && <MenuItem disabled data-tq-menu-note="" data-tq-head-said="" sx={{ fontSize: 11.5, fontWeight: 600, "&.Mui-disabled": { opacity: 1, color: "var(--tq-muted, #6e685f)" } }}>{said}</MenuItem>}
      {acts.map((a) => <MenuItem key={a.id} data-tq-head-act={a.id} disabled={!!a.off} onClick={() => { setMenu(null); a.press(); }} sx={{ gap: 1 }}>{a.icon}{a.title}</MenuItem>)}
      {pops.map((p) => <MenuItem key={p.id} data-tq-head-pop={p.id} onClick={() => { setMenu(null); setId(p.id); open(more.current); }} sx={{ gap: 1 }}>{p.icon}{p.title}</MenuItem>)}</Menu>
    <HeadPopBody id={shown?.id} at={shown ? at : null} wide={shown?.wide} onShut={shut}>{shown?.body}</HeadPopBody>
  </>;
}
