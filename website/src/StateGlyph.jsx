// A STATE'S MARK, DRAWN IN THE APP'S OWN LINES (the owner, 2026-12-25, of the round logos in the chat: "it's not clean ... not crazy cool modern"; a task's
// head wore a clipboard emoji in a disc). What a state is marked with stays one table's (taskuary/lanes.json, the hub's kinds) - an emoji, since a phone's
// message can hold nothing else - and a screen draws that mark here: one line icon each, in the colour of the words beside it. A mark with no
// line of its own is drawn as it came. (`copy`: a draft to copy, whose table mark is the clipboard of "on you".) `small`: on a logo's corner, where a line that thin is lost, the flag is filled
// and the hand is the 👋 itself (the owner, 2026-12-25: "update the hand back to what it was" - "the bottom of the hand is cutoff")
import React from "react";
import ArrowForwardIcon from "@mui/icons-material/ArrowForward";
import AssignmentOutlinedIcon from "@mui/icons-material/AssignmentOutlined";
import BackHandOutlinedIcon from "@mui/icons-material/BackHandOutlined";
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
import FlagIcon from "@mui/icons-material/Flag";
import HelpOutlineIcon from "@mui/icons-material/HelpOutline";
import HourglassEmptyIcon from "@mui/icons-material/HourglassEmpty";
import Inventory2OutlinedIcon from "@mui/icons-material/Inventory2Outlined";
import LightbulbOutlinedIcon from "@mui/icons-material/LightbulbOutlined";
import LockOutlinedIcon from "@mui/icons-material/LockOutlined";
import MicNoneIcon from "@mui/icons-material/MicNone";
import OutboxOutlinedIcon from "@mui/icons-material/OutboxOutlined";
import OutlinedFlagIcon from "@mui/icons-material/OutlinedFlag";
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

const LINES = { "👋": BackHandOutlinedIcon, "🙋": HelpOutlineIcon, "⏱": ScheduleOutlinedIcon, "🏁": OutlinedFlagIcon, "📋": AssignmentOutlinedIcon, "📤": OutboxOutlinedIcon, "👀": VisibilityOutlinedIcon,
  "⏳": HourglassEmptyIcon, "⏹": StopCircleOutlinedIcon, "💾": SaveOutlinedIcon, "🛠": BuildOutlinedIcon, "⚠": WarningAmberIcon, "🧵": UpdateIcon, "📄": DescriptionOutlinedIcon, "⚙": SettingsOutlinedIcon,
  "✅": CheckCircleOutlineIcon, "🗂": Inventory2OutlinedIcon, "⛔": BlockIcon, "🚫": BlockIcon, "✍": EditOutlinedIcon, "🎯": TrackChangesIcon, "🔒": LockOutlinedIcon, "💡": LightbulbOutlinedIcon,
  "↩": ReplyOutlinedIcon, "🗑": DeleteOutlineIcon, "🧩": ExtensionOutlinedIcon, "🧭": ExploreOutlinedIcon, "⚖": BalanceOutlinedIcon, "🗄": StorageOutlinedIcon, "👤": PersonOutlineIcon, "📅": EventOutlinedIcon,
  copy: ContentCopyOutlinedIcon, "🔍": SearchIcon, "✓": CheckIcon, "→": ArrowForwardIcon, "🎤": MicNoneIcon };
const FILLED = { "🏁": FlagIcon };
export const lineOf = (mark, small = false) => { const m = String(mark || "").replace(/\uFE0F/g, ""); return (small ? FILLED : LINES)[m] || null; };
export default function StateGlyph({ mark, size = 14, small = false, className }) {
  if (!mark) return null;
  const Icon = lineOf(mark, small);
  return Icon ? <Icon className={className} aria-hidden data-tq-glyph={mark} sx={{ fontSize: size, display: "block", flexShrink: 0 }} /> : <span className={className} aria-hidden>{mark}</span>;
}
