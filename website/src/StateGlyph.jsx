// A STATE'S MARK, DRAWN IN THE APP'S OWN LINES (the owner, 2026-12-25, of the round logos in the chat: "it's not clean ... not crazy cool modern"; a task's
// head wore a clipboard emoji in a disc). What a state is marked with stays one table's (taskuary/lanes.json, the hub's kinds) - an emoji, since a phone's
// message can hold nothing else - and a screen draws that mark here: one line icon each, in the colour of the words beside it. A mark with no
// line of its own is drawn as it came. (`copy`: a draft to copy, whose table mark is the clipboard of "on you".)
// THE HAND AND THE FLAG ARE THE APP'S OWN, drawn for twelve pixels (the owner, 2026-12-25: "cut off a little bit ... not clean enough"): the icon set's hand fills its box to the
// edge, so its side was cut on a logo's corner, and its fingers are thinner than a pixel there. Here a finger is two pixels wide with one between, and nothing meets the edge.
// `edge`: on a logo, the same shape a little wider under it, in the colour of what the row stands on (statusMark.css) - the logo keeps its own shape round it
import React from "react";
import ArrowForwardIcon from "@mui/icons-material/ArrowForward";
import AssignmentOutlinedIcon from "@mui/icons-material/AssignmentOutlined";
import BalanceOutlinedIcon from "@mui/icons-material/BalanceOutlined";
import BlockIcon from "@mui/icons-material/Block";
import BuildOutlinedIcon from "@mui/icons-material/BuildOutlined";
import CheckIcon from "@mui/icons-material/Check";
import CheckCircleOutlineIcon from "@mui/icons-material/CheckCircleOutline";
import ContentCopyOutlinedIcon from "@mui/icons-material/ContentCopyOutlined";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutline";
import DescriptionOutlinedIcon from "@mui/icons-material/DescriptionOutlined";
import EditOutlinedIcon from "@mui/icons-material/EditOutlined";
import EventOutlinedIcon from "@mui/icons-material/EventOutlined";
import ExploreOutlinedIcon from "@mui/icons-material/ExploreOutlined";
import ExtensionOutlinedIcon from "@mui/icons-material/ExtensionOutlined";
import HelpOutlineIcon from "@mui/icons-material/HelpOutline";
import HourglassEmptyIcon from "@mui/icons-material/HourglassEmpty";
import Inventory2OutlinedIcon from "@mui/icons-material/Inventory2Outlined";
import LightbulbOutlinedIcon from "@mui/icons-material/LightbulbOutlined";
import LockOutlinedIcon from "@mui/icons-material/LockOutlined";
import MicNoneIcon from "@mui/icons-material/MicNone";
import OutboxOutlinedIcon from "@mui/icons-material/OutboxOutlined";
import PersonOutlineIcon from "@mui/icons-material/PersonOutline";
import ReplyOutlinedIcon from "@mui/icons-material/ReplyOutlined";
import SaveOutlinedIcon from "@mui/icons-material/SaveOutlined";
import ScheduleOutlinedIcon from "@mui/icons-material/ScheduleOutlined";
import SearchIcon from "@mui/icons-material/Search";
import SettingsOutlinedIcon from "@mui/icons-material/SettingsOutlined";
import StopCircleOutlinedIcon from "@mui/icons-material/StopCircleOutlined";
import StorageOutlinedIcon from "@mui/icons-material/StorageOutlined";
import TrackChangesIcon from "@mui/icons-material/TrackChanges";
import UpdateIcon from "@mui/icons-material/Update";
import VisibilityOutlinedIcon from "@mui/icons-material/VisibilityOutlined";
import WarningAmberIcon from "@mui/icons-material/WarningAmber";

const FINGERS = "M4 7V3M7 7V2M10 7V3M3.6 8.6 1.4 6.6", PALM = "M3 6h8v1.4A3.6 3.6 0 0 1 7.4 11c-1.8 0-2.9-.8-3.8-2.2L3 7.7z";
const POLE = "M2.75 1.75v8.5", CLOTH = "M2.75 1.75c1.5-.7 2.8-.55 4.1 0s2.3.6 3.6.1c.2-.1.3 0 .3.2v4.4c0 .2-.1.35-.3.45-1.2.55-2.3.4-3.6-.1s-2.6-.6-4.1.1z";
const EDGE = 3;                                    // the row's own ground round the mark: a pixel and a half on every side
const drawn = (name, line, wide, fill, soft) => function Drawn({ size, edge, className, mark }) {
  const at = (more, color) => <g stroke={color} strokeLinecap="round" strokeLinejoin="round"><path d={line} fill="none" strokeWidth={wide + more} /><path d={fill} fill={color} strokeWidth={soft + more} /></g>;
  return <svg className={className} viewBox="0 0 12 12" width={size} height={size} aria-hidden data-tq-glyph={mark} data-tq-drawn={name} style={{ display: "block", flexShrink: 0, overflow: "visible" }}>
    {edge && at(EDGE, "var(--tq-mark-on, var(--tq-panel, #fffdfb))")}{at(0, "currentColor")}</svg>;
};
const OWN = { "👋": drawn("hand", FINGERS, 2, PALM, 0), "🏁": drawn("flag", POLE, 1.5, CLOTH, 0.5) };

const LINES = { "🙋": HelpOutlineIcon, "⏱": ScheduleOutlinedIcon, "📋": AssignmentOutlinedIcon, "📤": OutboxOutlinedIcon, "👀": VisibilityOutlinedIcon,
  "⏳": HourglassEmptyIcon, "⏹": StopCircleOutlinedIcon, "💾": SaveOutlinedIcon, "🛠": BuildOutlinedIcon, "⚠": WarningAmberIcon, "🧵": UpdateIcon, "📄": DescriptionOutlinedIcon, "⚙": SettingsOutlinedIcon,
  "✅": CheckCircleOutlineIcon, "🗂": Inventory2OutlinedIcon, "⛔": BlockIcon, "🚫": BlockIcon, "✍": EditOutlinedIcon, "🎯": TrackChangesIcon, "🔒": LockOutlinedIcon, "💡": LightbulbOutlinedIcon,
  "↩": ReplyOutlinedIcon, "🗑": DeleteOutlineIcon, "🧩": ExtensionOutlinedIcon, "🧭": ExploreOutlinedIcon, "⚖": BalanceOutlinedIcon, "🗄": StorageOutlinedIcon, "👤": PersonOutlineIcon, "📅": EventOutlinedIcon,
  copy: ContentCopyOutlinedIcon, "🔍": SearchIcon, "✓": CheckIcon, "→": ArrowForwardIcon, "🎤": MicNoneIcon };
const bare = (mark) => String(mark || "").replace(/\uFE0F/g, "");
export const lineOf = (mark) => OWN[bare(mark)] || LINES[bare(mark)] || null;
export default function StateGlyph({ mark, size = 14, edge = false, className }) {
  if (!mark) return null;
  const Own = OWN[bare(mark)], Icon = LINES[bare(mark)];
  if (Own) return <Own mark={mark} size={size} edge={edge} className={className} />;
  return Icon ? <Icon className={className} aria-hidden data-tq-glyph={mark} sx={{ fontSize: size, display: "block", flexShrink: 0 }} /> : <span className={className} aria-hidden>{mark}</span>;
}
