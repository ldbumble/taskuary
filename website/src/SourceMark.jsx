// WHERE A LINE ON THE RIGHT CAME FROM, SEEN BEFORE IT IS READ (the owner, 2026-12-24: "maybe we should have a logo also on it, on the right side, like
// if it's from you or it's from like a system"): one round mark at the bubble's right, the app's own logo of the place it came in by (logos.jsx), his
// own lines "You", what ran by itself the bolt. One a run - the first of a burst wears it - and named for a screen reader where no
// head beside it says it already (`said`). The one table of what a
// channel looks like in the chat: a line that stands on the left, or inside another, wears the same picture small in its head (HeadMark)
import React from "react";
import MailOutlineIcon from "@mui/icons-material/MailOutline";
import ChatBubbleOutlineIcon from "@mui/icons-material/ChatBubbleOutline";
import AssessmentOutlinedIcon from "@mui/icons-material/AssessmentOutlined";
import BoltIcon from "@mui/icons-material/Bolt";
import AccessTimeIcon from "@mui/icons-material/AccessTime";
import MergeTypeIcon from "@mui/icons-material/MergeType";
import { Logo, hasLogo } from "./logos.jsx";
import { TaskuaryMark } from "./ui.jsx";

const NAME = { email: "Email", whatsapp: "WhatsApp", teams: "Teams", slack: "Slack", telegram: "Telegram", sms: "Text message", you: "You", press: "You", auto: "Automatic",
  routine: "Routine", report: "Report", dashboard: "Dashboard", checkback: "Check-back", fold: "Folded in", agent: "Another agent", assistant: "Taskuary", taskuary: "Taskuary" };
const GLYPH = { auto: BoltIcon, routine: BoltIcon, report: AssessmentOutlinedIcon, dashboard: AssessmentOutlinedIcon, checkback: AccessTimeIcon, fold: MergeTypeIcon };
const kindOf = (channel) => String(channel || "").toLowerCase() || "email";
export const sourceName = (channel) => { const c = kindOf(channel); return NAME[c] || c.charAt(0).toUpperCase() + c.slice(1).replace(/_/g, " "); };
const Picture = ({ kind, size }) => {
  if (kind === "assistant" || kind === "taskuary") return <TaskuaryMark size={size} />;
  if (hasLogo(kind)) return <Logo name={kind} sx={{ fontSize: size }} />;
  const Icon = GLYPH[kind] || (kind === "email" ? MailOutlineIcon : ChatBubbleOutlineIcon);
  return <Icon aria-hidden sx={{ fontSize: size + 1 }} />;
};
export const SourceMark = ({ channel, said = false }) => { const kind = kindOf(channel), you = kind === "you" || kind === "press";
  return <span className="tq-aui-mark" {...(said ? { "aria-hidden": true } : { role: "img", "aria-label": sourceName(kind) })} title={sourceName(kind)} data-tq-mark={you ? "you" : kind}>{!you && <Picture kind={kind} size={16} />}</span>; };
export const HeadMark = ({ channel }) => <span className="tq-aui-head-mark" aria-hidden><Picture kind={kindOf(channel)} size={13} /></span>;
