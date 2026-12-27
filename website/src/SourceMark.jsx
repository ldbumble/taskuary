// WHERE A LINE CAME FROM, SEEN BEFORE IT IS READ (the owner, 2026-12-24: "maybe we should have a logo also on it"; and of the round marks that stood beside
// each box, 2026-12-25: "it's not clean ... maybe it should just be the outline of the actual input"): the app's own logo of the place it came in by
// (logos.jsx), small and bare in its head, before the name - his own lines wear none, and that says whose they are: every box is one grey (generalWorkspace.css).
// The one table of what a channel looks like in the chat
import React from "react";
import MailOutlineIcon from "@mui/icons-material/MailOutline";
import ChatBubbleOutlineIcon from "@mui/icons-material/ChatBubbleOutline";
import AssessmentOutlinedIcon from "@mui/icons-material/AssessmentOutlined";
import BoltIcon from "@mui/icons-material/Bolt";
import AccessTimeIcon from "@mui/icons-material/AccessTime";
import MergeTypeIcon from "@mui/icons-material/MergeType";
import { Logo, hasLogo } from "./logos.jsx";
import { TaskuaryMark } from "./ui.jsx";

const GLYPH = { auto: BoltIcon, routine: BoltIcon, report: AssessmentOutlinedIcon, dashboard: AssessmentOutlinedIcon, checkback: AccessTimeIcon, fold: MergeTypeIcon };
const kindOf = (channel) => String(channel || "").toLowerCase() || "email";
const Picture = ({ kind, size }) => {
  if (kind === "assistant" || kind === "taskuary") return <TaskuaryMark size={size} />;
  if (hasLogo(kind)) return <Logo name={kind} sx={{ fontSize: size }} />;
  const Icon = GLYPH[kind] || (kind === "email" ? MailOutlineIcon : ChatBubbleOutlineIcon);
  return <Icon aria-hidden sx={{ fontSize: size + 1 }} />;
};
// ...a press of his that let a turn go on is his own act: its head says so, and no place's logo stands before it
export const HeadMark = ({ channel }) => { const kind = kindOf(channel);
  return kind === "press" || kind === "you" ? null : <span className="tq-aui-head-mark" aria-hidden data-tq-mark={kind}><Picture kind={kind} size={14} /></span>; };
