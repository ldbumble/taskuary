// THE ONE SEARCH FIELD (2026-12-25): a line to type in that knows its page's filter words (searchWords.js). A word it knows is tinted where it
// stands, the way GitHub's box does it: the real input's own letters go clear and the same letters are drawn behind them, so the caret, the
// selection and every key stay the browser's. Only with a filter in it - plain words are the plain input.
import React, { useLayoutEffect, useMemo, useRef, useState } from "react";
import { Box } from "@mui/material";
import TodayIcon from "@mui/icons-material/CalendarTodayOutlined";
import OpenIcon from "@mui/icons-material/RadioButtonUnchecked";
import DoneIcon from "@mui/icons-material/CheckCircleOutline";
import TaskAltIcon from "@mui/icons-material/CheckBoxOutlined";
import MailOutlineIcon from "@mui/icons-material/MailOutline";
import ChatBubbleOutlineIcon from "@mui/icons-material/ChatBubbleOutline";
import CallMergeIcon from "@mui/icons-material/CallMerge";
import AdjustIcon from "@mui/icons-material/Adjust";
import PsychologyOutlinedIcon from "@mui/icons-material/PsychologyOutlined";
import BarChartIcon from "@mui/icons-material/BarChart";
import DescriptionOutlinedIcon from "@mui/icons-material/DescriptionOutlined";
import EditIcon from "@mui/icons-material/EditOutlined";
import ErrorIcon from "@mui/icons-material/ErrorOutline";
import DashboardIcon from "@mui/icons-material/DashboardOutlined";
import RoutineIcon from "@mui/icons-material/AccountTreeOutlined";
import PowerOutlinedIcon from "@mui/icons-material/PowerOutlined";
import TuneIcon from "@mui/icons-material/Tune";
import MenuBookIcon from "@mui/icons-material/MenuBookOutlined";
import HubIcon from "@mui/icons-material/TravelExplore";
import PersonOutlineIcon from "@mui/icons-material/PersonOutline";
import { complete, parts, suggest, wordOf } from "./searchWords.js";
import { FAINT, INK } from "./theme.jsx";
import { ChannelIcon } from "./ui.jsx";

const MARKS = { day: TodayIcon, open: OpenIcon, closed: DoneIcon, task: TaskAltIcon, email: MailOutlineIcon, chat: ChatBubbleOutlineIcon, pr: CallMergeIcon, issue: AdjustIcon, advisor: PsychologyOutlinedIcon,
  report: BarChartIcon, source: PowerOutlinedIcon, connector: PowerOutlinedIcon, setting: TuneIcon, person: PersonOutlineIcon, skill: MenuBookIcon, hub: HubIcon,
  changed: EditIcon, attention: ErrorIcon, dashboard: DashboardIcon, routine: RoutineIcon };
export const SearchMark = ({ name, channel = "", sx }) => (channel ? <ChannelIcon channel={channel} sx={{ width: 16, height: 16, fontSize: 16, ...sx }} />
  : React.createElement(MARKS[name] || DescriptionOutlinedIcon, { "aria-hidden": true, sx: { fontSize: 17, color: FAINT, ...sx } }));

// the letters behind the input: a filter on the brand's pale tint, its key quieter - shadow and not padding, so no letter moves
function tinted(text, words) {
  const out = []; let at = 0;
  for (const p of parts(text)) {
    if (!wordOf(p, words)) continue;
    out.push(text.slice(at, p.at), <span key={p.at} style={{ color: "var(--tq-link, #41525f)", background: "var(--tq-tint-slate, #e4e9ee)", boxShadow: "0 0 0 2px var(--tq-tint-slate, #e4e9ee)", borderRadius: 3 }}>
      <span style={{ opacity: 0.7 }}>{p.key}:</span>{p.t.slice(p.key.length + 1)}</span>);
    at = p.end;
  }
  return out.length ? <>{out}{text.slice(at)}</> : null;
}

// `caret` is handed up (onCaret) so what is suggested follows where he types; `put` places it after a pick
export const SearchLine = React.forwardRef(function SearchLine({ value, onChange, words, onCaret, put = null, sx, ...rest }, ref) {
  const own = useRef(null), back = useRef(null), el = ref || own;
  const drawn = tinted(value, words), level = () => { if (back.current && el.current) back.current.scrollLeft = el.current.scrollLeft; };
  useLayoutEffect(() => { if (put && el.current) { el.current.focus(); el.current.setSelectionRange(put.at, put.at); el.current.scrollLeft = el.current.scrollWidth; } }, [put]);
  useLayoutEffect(level);
  const type = { display: "block", width: "100%", height: "100%", m: 0, p: 0, border: 0, boxSizing: "border-box", font: "inherit", letterSpacing: "inherit", whiteSpace: "pre", overflow: "hidden", bgcolor: "transparent" };
  return (
    <Box sx={{ position: "relative", flex: 1, minWidth: 0, color: INK, ...sx }}>
      {drawn && <Box ref={back} aria-hidden data-tq-search-tint="" sx={{ ...type, position: "absolute", inset: 0, display: "flex", alignItems: "center", pointerEvents: "none" }}><span>{drawn}</span></Box>}
      <Box component="input" ref={el} type="text" enterKeyHint="search" autoComplete="off" autoCorrect="off" autoCapitalize="off" spellCheck={false} value={value} {...rest}
        onChange={(e) => { onChange(e.target.value); onCaret?.(e.target.selectionStart); }} onSelect={(e) => { onCaret?.(e.target.selectionStart); level(); }} onScroll={level}
        sx={{ ...type, position: "relative", outline: "none", color: drawn ? "transparent" : INK, caretColor: INK, "&::placeholder": { color: "var(--tq-muted, #767168)", opacity: 1 },
          "&::selection": { background: "color-mix(in srgb, var(--tq-link, #55697a) 28%, transparent)" } }} />
    </Box>
  );
});

// the suggestions, one a line: its mark, its plain name, and faint at the right the word it writes - which is how anyone comes to type it. A list
// none of whose words has a mark of its own is drawn without that column: one icon eight times over says nothing
export function WordRows({ rows, at, onPick, onHover, id }) {
  const marks = rows.some((w) => w.icon || w.channel);
  return rows.map((w, i) => (
    <Box key={w.text + w.label} id={`${id}-${i}`} role="option" aria-selected={i === at} data-tq-search-word={w.text} data-tq-view-press="" onMouseDown={(e) => e.preventDefault()} onClick={() => onPick(w)} onMouseMove={() => i !== at && onHover?.(i)}
      sx={{ display: "flex", alignItems: "center", gap: 1.25, height: 36, "@media (max-width: 599.95px)": { height: 40 }, px: 1.25, mx: 0.75, borderRadius: "8px", cursor: "pointer", bgcolor: i === at ? "var(--tq-inset, #f0ebe3)" : "transparent" }}>
      {marks && <Box sx={{ width: 20, display: "flex", justifyContent: "center", flexShrink: 0 }}>{(w.icon || w.channel) && <SearchMark name={w.icon} channel={w.channel} />}</Box>}
      <Box component="span" sx={{ fontSize: 13, color: INK, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{w.label}</Box>
      <Box component="span" sx={{ ml: "auto", pl: 2, flexShrink: 99, minWidth: 0, fontSize: 12, color: FAINT, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{w.note || (w.open ? `${w.key}:` : w.text)}</Box>
    </Box>
  ));
}

// a field and its suggestions, for whoever draws them: what is offered now, and what a pick does
export function useWords(value, onChange, words, max) {
  const [caret, setCaret] = useState(0), [put, setPut] = useState(null);
  const rows = useMemo(() => suggest(value, Math.min(caret, value.length), words, max), [value, caret, words, max]);
  const pick = (w) => { const next = complete(value, Math.min(caret, value.length), w); onChange(next.text); setCaret(next.caret); setPut({ at: next.caret }); };
  const set = (text) => { onChange(text); setCaret(text.length); setPut({ at: text.length }); };
  // `keyed`: a filter is being finished - is:op - so what is offered is what Enter means
  const keyed = rows.length > 0 && words.some((w) => w.key === parts(value).find((p) => p.at < caret && caret <= p.end)?.key);
  return { rows, keyed, pick, set, line: { value, onChange, words, put, onCaret: setCaret } };
}
