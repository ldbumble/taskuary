// A CONNECTION'S CARD IS A HEAD AND ROWS (the owner, 2026-12-31: "it's just not clean the way it's 1, 2, 3, 4, 5, 6. It has to be cleaner"). The head says what it is and
// whether it is on; one note under it says what stands in the way, with the press that fixes it; and each row says what it is set to and opens on a press.
// A ROW OPENS AND CLOSES BY ITS OWN PRESS, AND MOVES NOTHING ABOVE IT: the numbered steps opened one by closing another, so the heading just pressed slid away
// under the pointer, and an open one never closed. website/browser/card-motion.mjs presses every row of every kind of card and holds it to that.
import React, { useId, useMemo, useState } from "react";
import { Box, Button, CircularProgress, Collapse, Typography } from "@mui/material";
import ChevronRightIcon from "@mui/icons-material/ChevronRight";
import ErrorOutlineIcon from "@mui/icons-material/ErrorOutline";
import ScheduleIcon from "@mui/icons-material/Schedule";
import LockOutlinedIcon from "@mui/icons-material/LockOutlined";
import CheckIcon from "@mui/icons-material/Check";
import { BORDER, DIM, FAINT, INK, PANEL } from "./theme.jsx";
import { Tick } from "./ConnectorDraft.jsx";
import { SIGN_KINDS, WAIT_KINDS } from "./cardTrouble.js";

const EASE = "cubic-bezier(.2, 0, 0, 1)", MS = 200;
const still = () => typeof window !== "undefined" && !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

// the one open and close on a card - every row, and what folds inside one
// `keep`: closed, it stays there unseen - a sign-in waiting on another tab goes on waiting
export const Fold = ({ open, keep = false, children, ...rest }) => (
  <Collapse in={open} timeout={still() ? 0 : MS} easing={EASE} unmountOnExit={!keep} {...rest}>{children}</Collapse>
);

// ...and what takes another's place whole - setup's card for the shelf it was picked from, and the shelf again - comes in the same way, both ways
export const LAND = { "@keyframes tqCardIn": { from: { opacity: 0, transform: "translateY(4px)" } }, animation: `tqCardIn ${MS}ms ${EASE}`, "@media (prefers-reduced-motion: reduce)": { animation: "none" } };

// which rows are open: `show(id)` opens one, `only(id)` leaves that one alone open - a step done, on to the next
export function useRows(first) {
  const [open, setOpen] = useState(() => new Set([typeof first === "function" ? first() : first].filter(Boolean)));
  return useMemo(() => ({ open,
    toggle: (id) => setOpen((o) => { const n = new Set(o); if (n.has(id)) n.delete(id); else n.add(id); return n; }),
    show: (id) => setOpen((o) => (o.has(id) ? o : new Set(o).add(id))),
    only: (id) => setOpen(new Set([id].filter(Boolean))) }), [open]);
}

function Row({ row, open, onToggle, first, onUse, said, bare }) {
  const id = useId(), px = { xs: 1.75, sm: bare ? 2.5 : 2.25 };      // ...in line with the box it is in
  return (
    <Box data-tq-row={row.id} data-open={open || undefined} onPointerDownCapture={onUse} onFocusCapture={onUse} sx={{ borderTop: first ? 0 : `1px solid ${BORDER}` }}>
      <Box component="button" type="button" id={`${id}h`} aria-expanded={open} aria-controls={open ? id : undefined} onClick={onToggle}
        sx={{ all: "unset", boxSizing: "border-box", width: "100%", cursor: "pointer", display: "flex", alignItems: "center", gap: 1.25, px, minHeight: 48, py: 1,
          transition: "background-color .12s", "&:hover": { bgcolor: "color-mix(in srgb, var(--tq-ink, #2b2a26) 3%, transparent)" },
          "&:focus-visible": { boxShadow: "inset 0 0 0 2px var(--tq-link, #55697a)", borderRadius: "10px" } }}>
        <Box sx={{ flex: 1, minWidth: 0, display: "flex", flexDirection: { xs: "column", sm: "row" }, alignItems: { xs: "flex-start", sm: "center" }, columnGap: 2, rowGap: 0.125 }}>
          <Typography component="span" sx={{ flexShrink: 0, color: INK, fontSize: 14, fontWeight: 600, lineHeight: "20px" }}>{row.label}{said}</Typography>
          {row.value && <Typography component="span" noWrap data-tq-row-value="" title={typeof row.value === "string" ? row.value : undefined}
            sx={{ minWidth: 0, maxWidth: "100%", ml: { xs: 0, sm: "auto" }, fontSize: 13, lineHeight: "20px", color: row.bad ? "var(--tq-danger, #8a3646)" : DIM }}>{row.value}</Typography>}
        </Box>
        <ChevronRightIcon aria-hidden="true" sx={{ fontSize: 18, color: FAINT, flexShrink: 0, transform: open ? "rotate(90deg)" : "none",
          transition: still() ? "none" : `transform ${MS}ms ${EASE}` }} />
      </Box>
      <Fold open={open} keep={row.keep}>
        <Box id={id} role="region" aria-labelledby={`${id}h`} sx={{ px, pt: 0.5, pb: 2.25, "& a:not(.MuiButton-root)": { color: "var(--tq-link, #41525f)" } }}>{row.body}</Box>
      </Fold>
    </Box>
  );
}

// `head` and `note` stand over the rows in the same box; `bare` draws no box of its own (the first run's, which is in one already)
// `st`: what the card's last save said (ConnectorDraft) - by the row it was made in; the head's own switch says only a refusal
export function CardRows({ rows, at, head = null, note = null, bare = false, st = null }) {
  const shown = rows.filter(Boolean), [used, setUsed] = useState("");
  return (
    <Box data-tq-rows="" sx={bare ? { mx: { xs: -1.75, sm: -2.5 }, borderTop: `1px solid ${BORDER}`, mt: 1.5, mb: -2, overflow: "hidden", borderRadius: "0 0 10px 10px" }
      : { border: `1px solid ${BORDER}`, borderRadius: 2.5, bgcolor: PANEL, overflow: "hidden" }}>
      <Box onPointerDownCapture={() => setUsed("")} onFocusCapture={() => setUsed("")}>{head}{note}
        {!used && st?.state === "error" && <Box sx={{ px: { xs: 0.75, sm: 1.25 }, pb: 1.25, mt: -0.5 }}><Tick st={st} /></Box>}</Box>
      {shown.map((r, i) => <Row key={r.id} row={r} bare={bare} open={at.open.has(r.id)} onToggle={() => at.toggle(r.id)} onUse={() => setUsed(r.id)} said={used === r.id && st ? <Tick st={st} /> : null} first={!i && !head && !note} />)}
    </Box>
  );
}

// THE STEPS ON SOMEBODY ELSE'S SITE, the one list of them on every card and in setup: a quiet number, then the step, with room between them
export const StepList = ({ children, ...rest }) => (
  <Box component="ol" {...rest} sx={{ m: 0, p: 0, listStyle: "none", counterReset: "step", maxWidth: 680, display: "flex", flexDirection: "column", gap: 1.125, color: INK, fontSize: 13.5, lineHeight: 1.55,
    "& > li": { position: "relative", pl: "22px", counterIncrement: "step", overflowWrap: "anywhere", "&::before": { content: "counter(step)", position: "absolute", left: 0, color: FAINT, fontVariantNumeric: "tabular-nums" } },
    "& a": { color: "var(--tq-link, #41525f)" } }}>{children}</Box>
);

// what the card is, how it is, and its one switch
export const CardHead = ({ logo, name, desc, dot, state, action = null }) => (
  <Box data-tq-conn-head="" sx={{ display: "flex", alignItems: "flex-start", gap: 1.5, px: { xs: 1.75, sm: 2.25 }, py: 1.75 }}>
    {logo}
    <Box sx={{ flex: 1, minWidth: 0 }}>
      <Typography component="h2" noWrap sx={{ m: 0, color: INK, fontSize: 15.5, fontWeight: 600, lineHeight: "22px" }}>{name}</Typography>
      <Box data-tq-card-state="" role="status" sx={{ display: "flex", alignItems: "flex-start", gap: 0.75, minWidth: 0 }}>
        <Box aria-hidden="true" sx={{ mt: "7px", width: 7, height: 7, borderRadius: "50%", bgcolor: dot, flexShrink: 0, transition: "background-color .2s" }} />
        <Typography sx={{ color: DIM, fontSize: 13, lineHeight: "20px" }}>{state}</Typography>
      </Box>
      {desc && <Typography sx={{ color: DIM, fontSize: 13, lineHeight: 1.5, mt: 0.75, maxWidth: 680, display: { xs: "none", sm: "block" } }}>{desc}</Typography>}
    </Box>
    {action}
  </Box>
);

// WHAT STANDS IN THE CARD'S WAY, SAID ONCE, WITH THE PRESS THAT FIXES IT (the owner, 2026-12-31: "timed out, or you want to update the permissions, all this has to be
// clean. Like the feedback to the user is not great"). `open` false folds it away: the trouble is over, or the press just made says how it went
const ICONS = { wait: ScheduleIcon, sign: LockOutlinedIcon, bad: ErrorOutlineIcon };
export function CardNote({ trouble, open = true, children }) {
  const [last, setLast] = useState(trouble);
  if (trouble && trouble !== last) setLast(trouble);          // ...folding away, it keeps its words till it is gone
  const t = trouble || last;
  if (!t) return null;
  const wait = WAIT_KINDS.includes(t.kind), soft = wait || t.kind === "model", Icon = ICONS[wait ? "wait" : t.kind === "model" ? "bad" : SIGN_KINDS.includes(t.kind) ? "sign" : "bad"];
  const tone = soft ? "var(--tq-warning, #7a5a1f)" : "var(--tq-danger, #8a3646)";
  return (
    <Fold open={!!trouble && open}>
      <Box role="alert" data-tq-trouble={t.kind} sx={{ display: "flex", alignItems: "flex-start", gap: 1.25, mx: { xs: 1.25, sm: 1.5 }, mb: 1.5, px: 1.5, py: 1.25, borderRadius: 2,
        bgcolor: `color-mix(in srgb, ${tone} 7%, transparent)`, flexWrap: { xs: "wrap", sm: "nowrap" } }}>
        <Icon aria-hidden="true" sx={{ fontSize: 18, color: tone, mt: "1px", flexShrink: 0 }} />
        <Box sx={{ flex: "1 1 220px", minWidth: 0 }}>
          <Typography sx={{ color: INK, fontSize: 13.5, fontWeight: 600, lineHeight: "20px" }}>{t.title}</Typography>
          {t.line && <Typography sx={{ color: DIM, fontSize: 13, lineHeight: 1.5, overflowWrap: "anywhere" }}>{t.line}</Typography>}
        </Box>
        {children && <Box sx={{ display: "flex", gap: 0.75, flexShrink: 0, alignSelf: { sm: "center" }, pl: { xs: 3.75, sm: 0 } }}>{children}</Box>}
      </Box>
    </Fold>
  );
}

// ONE PRESS CONNECTS IT, and says how it went beside itself. Once connected the same press checks it again. `quiet`: the box above is what needs him, so it is not the lit press (connectorStep)
export const ConnectPress = ({ connected, quiet = false, busy, disabled = false, why = "", onClick, again = "Test", children = null }) => (
  <Box sx={{ display: "flex", alignItems: "center", gap: 1.25, flexWrap: "wrap" }}>
    <Button variant={connected || quiet ? "outlined" : "contained"} disableElevation disabled={busy || disabled} data-tq-connect="" title={why || undefined} onClick={onClick} sx={{ minWidth: 104 }}
      startIcon={busy ? <CircularProgress size={13} color="inherit" /> : null}>{busy ? "Checking…" : connected ? again : "Connect"}</Button>
    {children}
  </Box>
);

export const DoneMark = ({ children }) => (
  <Box component="span" sx={{ display: "inline-flex", alignItems: "center", gap: 0.5, color: "var(--tq-success, #47654a)", fontSize: 13, fontWeight: 600 }}>
    <CheckIcon aria-hidden="true" sx={{ fontSize: 16 }} />{children}</Box>
);
