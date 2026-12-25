import { createPortal } from "react-dom";
import { busyButton } from "./busyButton.js";
// THE ONE ROW ABOVE THE CHAT LINE (layout B): whatever is on the table, its verbs are here - the decision first, the session's verbs
// next, the rare ones behind More; Nav - Back and Next - is FIRST (the owner, 2026-09-30; Back beside Next 2026-10-27). The card registers them (actionRow.js); this only draws. Centred over the composer,
// ONE filled button at most - the task's own recommended move - and a greyed decision says why it is greyed.
import React, { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Menu, MenuItem, useMediaQuery } from "@mui/material";
import { NAV, deadBar, ROW_HOLD_MS, ROW_STUCK_MS, TYPES, fitRow, navShort, press, shortParts, putSpineVerbs, railNavigation, rowOf, lightOnCard, sameRow, heldOff, heldRow, splitRow, laidOf, useHosted, useRowVerbs } from "./actionRow.js";
import { label } from "./buttons.js";
import { PressLabel } from "./pressResult.js";
const shortNext = (w) => (w === label("next", "batch") ? label("next", "batch_short") : w);   // a squeezed desk bar's word for a batch's Next

// ONE PILL: the moves the width holds, and its own ▾ for the rest (foldsOf) - the move pill unlabelled, Change with its one quiet word
const PILL = { move: "What to do", change: "Change the task", more: "More" };
const foldWord = (g) => `${g.label || "More"} ▾`;
function Cluster({ g, btn, act = press }) {
  const [at, setAt] = useState(null);
  return (
    <div className="tq-cl" role="group" aria-label={g.label || PILL[g.type] || "This one"} data-tq-type={g.type}>
      {g.label && <span className="tq-cl-h" aria-hidden="true">{g.label}</span>}
      <div className="tq-cl-b">
        {g.shown.map(btn)}
        {g.rest.length > 0 && <>
          {/* ...NAMED, never a bare ▾ (the owner, 2026-11-23): "More ▾", or the pill's own name */}
          <button type="button" className="tq-ab s tq-cl-more" aria-haspopup="menu" aria-expanded={!!at}
            data-tq-more={g.type} disabled={heldOff(g.rest)} aria-disabled={heldOff(g.rest) || undefined} onClick={(e) => setAt(e.currentTarget)}>{foldWord(g)}</button>
          <Menu open={!!at} anchorEl={at} onClose={() => setAt(null)} anchorOrigin={{ vertical: "top", horizontal: "center" }} transformOrigin={{ vertical: "bottom", horizontal: "center" }}
            slotProps={{ paper: { sx: { minWidth: 200, borderRadius: 2 } } }}>
            {g.rest.map((v) => (
              <MenuItem key={v.id} dense disabled={v.disabled} data-tq-inert={v.inert ? "" : undefined} title={(v.disabled && v.why) || v.title || undefined} data-tq-verb={v.id} data-tq-for={v.at} {...busyButton(v.spin || v.busy, v.label)}
                onClick={(e) => { const a = at; setAt(null); act(v.id, e, a, v.of); }} sx={{ fontSize: 13 }}>{v.label}</MenuItem>
            ))}
          </Menu></>}
      </div>
    </div>
  );
}

// the row says what to do, by type - not which task or how long it waited: the card above says both (the owner, 2026-10-13)
export default function ActionRow({ inline = false, walkHost = null, advised: given = null, hold = false, early = true, says = "" }) {
  // `hold` (actionRow.useRowHold, its number): the new row is not whole yet - the row drawn last stays up as it was, and its presses do
  // nothing, until it is; with none drawn yet (a reload) there is no row until then. Never hidden, never drawn twice - and a held button
  // that would do nothing is greyed while it would (heldRow)
  // ...and at most ROW_HOLD_MS from the moment the held row is kept off one that may be drawn (`early`: the new item's own verbs are up)
  // - counted once for a run of holds, a click on another row before this one was whole included - then the live one until the holding
  // is over - and ROW_STUCK_MS from the first difference in one hold, whatever the live row is. The lit pick drawn is the held one: the press that
  // starts a walk move puts the Advisor's light out (busy) a render before the old verbs go
  const now = useRowVerbs(), seen = useRef(null), since = useRef(0), first = useRef({ n: 0, t: 0 }), [, wake] = useState(0);
  if (!hold || first.current.n !== hold) first.current = { n: hold, t: 0 };
  if (!hold) since.current = 0;
  const off = !!hold && (seen.current ? !sameRow(seen.current.verbs, now) : now.list.length > 0), t0 = performance.now();
  if (off && !first.current.t) first.current.t = t0;
  if (off && early && !since.current) since.current = t0;
  const late = (early && !!since.current && t0 - since.current >= ROW_HOLD_MS) || (!!first.current.t && t0 - first.current.t >= ROW_STUCK_MS);
  const free = !hold || late, apart = !free && off;
  useEffect(() => {
    if (!first.current.t || late) return undefined;
    const due = Math.min(since.current ? since.current + ROW_HOLD_MS : Infinity, first.current.t + ROW_STUCK_MS) - performance.now();
    const t = setTimeout(() => wake((n) => n + 1), Math.max(0, due) + 1);
    return () => clearTimeout(t);
  });
  if (free || !apart) seen.current = { verbs: now, advised: free || !seen.current ? given : seen.current.advised };
  const { verbs: kept, advised } = seen.current || { verbs: { list: [], ref: "" }, advised: null };
  // ...all but the walk's Back and Next, which stand as they do now: greyed from a press until its move lands (the owner, 2026-11-03: one move
  // at a time) - a held row drew them live over the move, and a click on them then did nothing
  // ...and LIT as they are now too (the owner, 2026-11-04: "i clicked a watching task and there is no next/back thing yet? took a long time
  // to light up"): the held row's own Nav was drawn, greyed where the live one was lit - a click from the top row kept Back grey, and from a
  // row with no Nav none stood, until the hold let go (up to ROW_HOLD_MS after the new item's verbs, ROW_STUCK_MS at worst)
  // ...and a held button whose press would do nothing stands greyed until it would (actionRow.heldRow)
  const { verbs, liveOf } = heldRow(kept, now);
  const act = verbs === now ? press : (id, e, a) => { const v = liveOf(id); return v ? press(v.id, e, a, v.of) : undefined; };
  // a "none" answer - nothing decided on - lights Next
  const pick = advised?.none ? { verb: "next" } : advised;
  // ...LESS THE STAGE MOVES where the task lays its panes: those ride on their pane (actionRow.splitRow) - and on the desk's bar, every move but
  // Back and Next: the rest ride the item's own row (the owner, 2026-11-10: "on bottom the only buttons should be nav")
  const hosted = useHosted();
  const { row, by: held } = splitRow(rowOf(walkHost ? railNavigation(verbs) : verbs, pick), laidOf(verbs.list) || verbs.lay || null, !inline && !hosted);
  // ...and the pane's spine presses as the bar does (CI, 0.3.10.5: Send to agent on a folded Agent spine pressed while the row held did
  // nothing - its button still named the card that drew it before the task page's card was registered again, and press found no verb there)
  const spineBy = verbs === now ? held : Object.fromEntries(Object.entries(held).map(([k, vs]) => [k, vs.map((v) => ({ ...v, of: liveOf(v.id)?.of ?? v.of }))]));
  useEffect(() => { putSpineVerbs(spineBy); });
  // ...the row's line: a greyed head's reason, else - nothing lit - the state's own sentence (`says`, railStatus.rowWhy). ON THE ITEM'S OWN
  // ROW ONLY (the owner, 2026-11-11: "never ever do put text there"): the bar under the page is its buttons and nothing else - a sentence
  // under Back and Next read as theirs, and the task above already says it
  const { ref, decide, agent, more, next, back } = row, why = inline ? row.why || says : "";
  // ...a phone's row is Nav, Mark done, as many moves as fit and one ▾ (foldsOf.phone) - the width the page calls a phone (AssistantView)
  const phone = useMediaQuery("(max-width:600px)");
  // the card's own move, advised, is lit on the card (rowOf's `lit`); only the row that is drawn says which
  const drawn = inline || !hosted;
  useEffect(() => { if (drawn) lightOnCard(row.lit); }, [drawn, row.lit]);
  useEffect(() => () => { if (drawn) lightOnCard(""); }, [drawn]);
  // ONE LINE, ALWAYS (the owner, 2026-10-23, foldsOf): the row's width and every part it can draw are measured, and the widest
  // layout that fits is drawn - on a resize, a verb arriving or a label changing ("Drafting…" -> "Redraft"), and once the fonts land
  const [box, setBox] = useState(null), ghost = useRef(null);
  const [m, setM] = useState(null), [avail, setAvail] = useState(0), [over, setOver] = useState({ at: "", n: 0 }), [fonts, setFonts] = useState(0);
  const narrow = useMediaQuery("(max-width:1099px)");   // the row's own breakpoint (assistantView.css): pills lose their min-width
  const parts = JSON.stringify([next?.label || "", back?.label || "", [...decide, ...agent, ...more].map((v) => [v.id, v.label, v.tone])]);
  useEffect(() => { let on = true; document.fonts?.ready?.then(() => on && setFonts((n) => n + 1)); return () => { on = false; }; }, []);
  // ...and again where the chat leaves the bar for its corner (760px, AssistantView deskChat): the pills' looks change there, and a measure
  // taken at 640 kept a 1024 bar on its short Nav once the same task stayed on the table through the resize
  const cornered = useMediaQuery("(min-width:760px)");
  useLayoutEffect(() => { if (box && ghost.current) setM(measure(ghost.current, box)); }, [box, parts, narrow, phone, cornered, fonts]);
  useLayoutEffect(() => {
    if (!box) return undefined;
    // ...ON A DESK THE BAR IS AS WIDE AS WHAT IT HOLDS (the owner, 2026-10-29: the room it frees goes to the chat): its own box then says only
    // what it drew, so the room is the dock's lane - the composer's width, less its sides, the ask bar's own fixed width (--tq-ask-w, read
    // off the drawn unit: it is a clamp) and the gap, and the bar's own edges - and the bar folds into ▾ against that, as it did against its own width
    // ...read at each measure: a window grown past 760 with the same task on the table puts the chat in its corner under a bar measured without it
    const comp = box.closest(".tq-compose");
    const f = () => {
      const lane = box.closest(".tq-compose[data-tq-desk-chat]");
      if (!lane) { setAvail(box.clientWidth); return; }
      const cs = getComputedStyle(lane), dock = box.closest(".tq-dock") || box;
      const ask = lane.querySelector(":scope > .tq-chat-unit")?.offsetWidth || 0, gap = parseFloat(cs.columnGap) || 0;
      setAvail(Math.floor(lane.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight) - ask - gap - (dock.offsetWidth - box.clientWidth)));
    };
    f();
    if (typeof ResizeObserver === "undefined") return undefined;
    const ro = new ResizeObserver(f);
    ro.observe(box); if (comp) ro.observe(comp);
    return () => ro.disconnect();
  }, [box]);
  // ...and if the drawn line still runs past its box (a width the parts did not add up to), one more group folds - until the parts are
  // measured again: an overflow drawn off a measure taken before the fonts landed folded a row that fit, and kept it folded
  const sig = `${parts}|${avail}|${phone}|${JSON.stringify(m)}`, extra = over.at === sig ? over.n : 0;
  // ...and a desk bar too narrow for even its narrowest layout with the worded Nav draws the phone's short one (actionRow.navShort)
  const short = phone || navShort(row, m, avail);
  const fit = fitRow(walkHost ? { ...row, next: null, back: null } : row, short && !phone ? shortParts(m) : m, avail, phone, extra);
  // ...and there an FYI batch's "All read, next" says "All read", its arrow left off (the owner, 2026-11-03): at 900-960 it ran ~20px past the bar's end
  const navCompact = short && !walkHost;
  const nextWord = next && navCompact && !phone ? shortNext(next.label) : next?.label;
  useLayoutEffect(() => { if (box && fit.level < fit.last && box.scrollWidth > box.clientWidth + 1) setOver({ at: sig, n: extra + 1 }); });
  if (!inline && hosted) return null;                  // a phone's task view carries its own row
  if (!decide.length && !agent.length && !more.length && !next && !back) return null;
  // ...nor a phone's bar whose one button is a greyed Back (its home, before any step): it held the line for nothing, and squeezed the box to "Ask..."
  if (deadBar(row, { phone, inline, hold })) return null;
  // ONE NAME PER BUTTON (buttons.json, the owner, 2026-10-17): the bar says the same words the hover, the Advisor and the menu say -
  // a short bar word ("Snooze", "Stop") beside a long hover one was two names for one button
  const btn = (v) => (
    <button key={v.id} type="button" className={`tq-ab ${v.tone}`} disabled={v.disabled} aria-disabled={v.disabled || undefined} data-tq-inert={v.inert ? "" : undefined} data-tq-verb={v.id} data-tq-for={v.at} {...busyButton(v.spin || v.busy, v.label)}
      title={(v.disabled && v.why) || v.title || (fit.tight ? v.label : undefined)} onClick={(e) => act(v.id, e, e.currentTarget, v.of)}><PressLabel v={v} /></button>
  );
  const navigation = (next || back) && <div className="tq-cl tq-cl-next" role="group" aria-label={NAV} data-tq-type="nav">
          {/* ...no "NAV" tag over it (audit, 2026-11-05: a label nobody had explained); on a phone and a squeezed desk bar (navShort) Back is its
              arrow alone, its name on it for a reader */}
          <div className="tq-cl-b">
            {back && <button type="button" className={`tq-ab ${back.tone} next`} data-tq-back="" data-tq-walk-back="" data-tq-short={navCompact ? "" : undefined}
              aria-label={back.label} title={back.title || back.label} disabled={back.disabled} aria-disabled={back.disabled || undefined}
              onClick={(e) => act(back.id, e, e.currentTarget, back.of)}>{navCompact ? "" : back.label}</button>}
            {next && <button type="button" className={`tq-ab ${next.tone} next`} data-tq-next="" data-tq-bare={next.startsWalk || nextWord !== next.label ? "" : undefined} {...(String(next.id).endsWith(":back") ? { "data-tq-back": "" } : {})} title={next.title || undefined} disabled={next.disabled} aria-disabled={next.disabled || undefined}
              onClick={(e) => act(next.id, e, e.currentTarget, next.of)}>{nextWord}</button>}</div></div>;
  return <>
    {walkHost && createPortal(navigation, walkHost)}
    {(!walkHost || fit.groups.length > 0) && <div className={inline ? "tq-arow inline" : "tq-arow"} role="toolbar" aria-label={ref ? `What to do with ${ref}` : "What to do with this one"} data-tq-row=""
      aria-busy={hold || undefined}>
      <div className={fit.tight ? "tq-arow-verbs tight" : "tq-arow-verbs"} ref={setBox} data-tq-fold={fit.level}>
        {!walkHost && navigation}
        {fit.groups.map((g) => <Cluster key={g.type} g={g} btn={btn} act={act} />)}
      </div>
      {why && <div className="tq-arow-why" role="status" data-tq-row-why="">{why}</div>}
      {/* every part the row can draw, unseen, in the row's own classes - what fitRow adds up */}
      <div className="tq-arow-ghost" ref={ghost} aria-hidden="true">
        <div className="tq-cl">
          {TYPES.map(([t, l]) => <span key={t} className="tq-cl-h" data-tq-wl={t}>{l}</span>)}
          <div className="tq-cl-b">
            {next && <span className={`tq-ab ${next.tone} next`} data-tq-wn="">{next.label}</span>}
            {next && <span className={`tq-ab ${next.tone} next`} data-tq-wns="" data-tq-bare={shortNext(next.label) !== next.label ? "" : undefined}>{shortNext(next.label)}</span>}
            {back && <span className={`tq-ab ${back.tone} next`} data-tq-back="" data-tq-wbk="" data-tq-short={phone ? "" : undefined}>{phone ? "" : back.label}</span>}
            {back && <span className={`tq-ab ${back.tone} next`} data-tq-back="" data-tq-wbs="" data-tq-short=""></span>}
            {[...decide, ...agent, ...more].map((v) => <span key={v.id} className={`tq-ab ${v.tone}`} data-tq-w={v.id}>{v.label}</span>)}
            <span className="tq-ab s tq-cl-more" data-tq-wm="">{foldWord({})}</span>
          </div>
        </div>
      </div>
    </div>}
  </>;
}

// the parts' widths off the hidden copy, and the gaps off the row's own styles - rounded up, so a fit is never a fraction short
function measure(ghost, box) {
  const w = (el) => (el ? Math.ceil(el.getBoundingClientRect().width) : 0), px = (el, k) => (el ? parseFloat(getComputedStyle(el)[k]) || 0 : 0);
  const cl = ghost.querySelector(".tq-cl"), b = ghost.querySelector(".tq-cl-b"), btn = {}, label = {};
  ghost.querySelectorAll("[data-tq-w]").forEach((el) => { btn[el.dataset.tqW] = w(el); });
  ghost.querySelectorAll("[data-tq-wl]").forEach((el) => { label[el.dataset.tqWl] = w(el); });
  return { btn, label, more: w(ghost.querySelector("[data-tq-wm]")), next: w(ghost.querySelector("[data-tq-wn]")), nextShort: w(ghost.querySelector("[data-tq-wns]")), back: w(ghost.querySelector("[data-tq-wbk]")), backShort: w(ghost.querySelector("[data-tq-wbs]")),
    pad: px(cl, "paddingLeft") + px(cl, "paddingRight"), clGap: px(cl, "columnGap"), bGap: px(b, "columnGap"), rowGap: px(box, "columnGap") };
}
