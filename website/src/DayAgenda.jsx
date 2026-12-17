import React, { useId, useState } from "react";
import CircularProgress from "@mui/material/CircularProgress";
import Popper from "@mui/material/Popper";
import CalendarToday from "@mui/icons-material/CalendarTodayRounded";
import ChevronLeft from "@mui/icons-material/ChevronLeftRounded";
import ChevronRight from "@mui/icons-material/ChevronRightRounded";
import Info from "@mui/icons-material/InfoOutlined";
import { openAppLink } from "./appLinks.js";
import { place } from "./words.js";
import { clock, fmtTime12, tzLabel } from "./dates.js";
import { dayTimeline, duration, relativeMeeting } from "./dayTimeline.js";
import "./dayAgenda.css";

const timeOf = ({ event, start, end }) => event.all_day ? "All day" : !start ? "Time unavailable"
  : fmtTime12(event.start) + (end > start ? " – " + fmtTime12(event.end) : "");
const title = (m) => m.event.subject || "(no title)";
const label = (m) => [timeOf(m), title(m)].join(" · ");

function EmptyDay({ cal, today }) {
  const empty = cal === "empty";
  return <section className="tq-day-pane tq-agenda" data-tq-cal={cal} aria-label="Your day">
    <div className="tq-day-h"><CalendarToday fontSize="inherit" /> Your day · {empty ? "no meetings" : "calendar"}</div>
    <div className="agenda-empty">{empty ? "Nothing on your calendar today." : cal === "error"
      ? <>Your calendar could not be read. {String(today.errors[0])}</>
      : "Connect Microsoft 365 or Gmail and allow calendar access to see today’s meetings here."}</div>
    {!empty && <button type="button" className="tq-linkish" onClick={() => openAppLink(place("mail").href)}>
      {cal === "none" ? "Connect a calendar" : "Open the calendar's card"}</button>}
  </section>;
}

function MeetingDetails({ item, id, anchor }) {
  const { organizer, who, where, about } = item.event;
  return <Popper open anchorEl={anchor} placement="top" sx={{ zIndex: "tooltip", pointerEvents: "none" }}
    modifiers={[{ name: "offset", options: { offset: [0, 7] } }]}>
    <div id={id} role="tooltip" className="tq-agenda-info">
      <strong>{title(item)}</strong>
      <div>{timeOf(item)} {tzLabel()} {item.end > item.start && " · " + duration(item.end - item.start)}</div>
      {where && <div>{where}</div>}
      {organizer && <div><b>Organizer</b> {organizer}</div>}
      {!!who?.length && <div><b>With</b> {who.join(", ")}</div>}
      {about && <p>{about}</p>}
    </div>
  </Popper>;
}

export default function DayAgenda({ today, cal, now }) {
  const [choice, choose] = useState(null);
  const [tip, show] = useState(null);
  const id = useId();
  if (cal === "loading") return <section className="tq-day-pane tq-agenda" data-tq-cal="loading" aria-label="Your day" aria-busy="true">
    <CircularProgress size={20} color="inherit" aria-label="Loading calendar" sx={{ m: "auto" }} />
  </section>;
  if (!today?.events?.length) return <EmptyDay cal={cal} today={today} />;
  const { entries, meetings, current, scheduled, ticks, nowAt, lanes } = dayTimeline(today, now);
  const item = entries.find((m) => m.key === choice?.key) || current;
  const index = entries.indexOf(item);
  const n = meetings.length, other = entries.length - n;
  const counts = [n && n + (n === 1 ? " meeting" : " meetings"), duration(scheduled), other && other + " " +
    (entries.filter((e) => !e.start).every((e) => e.event.all_day) ? "all day" : "other")].filter(Boolean);
  const select = (m) => {
    show(null);
    if (m) choose({ key: m.key, direction: entries.indexOf(m) < index ? -1 : 1 });
  };
  const preview = (m) => ({
    onPointerEnter: (e) => { if (e.pointerType === "mouse") show({ anchor: e.currentTarget, key: m.key }); },
    onFocus: (e) => { if (e.currentTarget.matches(":focus-visible")) show({ anchor: e.currentTarget, key: m.key }); },
    onBlur: () => show(null), onPointerLeave: (e) => { if (e.pointerType === "mouse") show(null); },
    "aria-describedby": tip?.key === m.key ? id : undefined,
  });
  const hovered = entries.find((m) => m.key === tip?.key);
  const { who, organizer, where, join, link } = item.event;
  const context = [where, who?.join(", ") || organizer || item.event.about].filter(Boolean).join(" · ");
  const phase = relativeMeeting(item, now);
  const href = (item.state !== "past" && join) || link;
  return <section className="tq-day-pane tq-agenda" aria-label="Your day" onKeyDown={(e) => {
    if (e.key === "Escape") show(null);
    if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
      e.preventDefault(); select(entries[index + (e.key === "ArrowLeft" ? -1 : 1)]);
    }
  }}>
    <div className="agenda-head">
      <div className="tq-day-h"><CalendarToday fontSize="inherit" /> Your day</div>
      <div className="agenda-summary">{counts.join(" · ")}</div>
      {entries.length > 1 && <div className="agenda-nav">
        <button type="button" disabled={!index} aria-label="Previous calendar event" onClick={() => select(entries[index - 1])}><ChevronLeft /></button>
        {index + 1} / {entries.length}
        <button type="button" disabled={index === entries.length - 1} aria-label="Next calendar event" onClick={() => select(entries[index + 1])}><ChevronRight /></button>
      </div>}
    </div>
    {!!n && <div className="agenda-track" data-tq-day-evs="" style={{ "--lanes": lanes }}>
      {ticks.map((time, i) => <div className="agenda-tick" key={i} style={{ left: i * 25 + "%" }}><span>{time}</span></div>)}
      {meetings.map((m, i) => <button key={i} type="button" aria-label={label(m)} aria-pressed={item === m}
        {...preview(m)} className={"agenda-block " + m.state} onClick={() => select(m)}
        style={{ left: m.left + "%", width: m.width + "%", top: (100 * m.lane / lanes) + "%" }} />)}
      {!!item.start && <div className="agenda-cursor" style={{ left: item.left + "%", width: item.width + "%", top: (100 * item.lane / lanes) + "%" }} />}
      <div className="agenda-now" title={"Now · " + clock(new Date(now))} style={{ left: nowAt + "%" }} />
    </div>}
    <div className="agenda-focus" aria-live="polite" aria-atomic="true">
      <button type="button" className="agenda-details" {...preview(item)} onClick={(e) =>
        show(tip?.anchor === e.currentTarget ? null : { anchor: e.currentTarget, key: item.key })}>
        <div className="agenda-slide" key={item.key} style={{ "--slide": (choice?.direction || 1) * 24 + "px" }}>
          <div className="agenda-time">{phase && <b>{phase}</b>}{timeOf(item)}</div>
          <div className="agenda-title">{title(item)}</div>
          {context && <div className="agenda-context">{context}</div>}
        </div>
        <Info fontSize="inherit" />
      </button>
      {/^https:\/\//i.test(href || "") && <a href={href} target="_blank" rel="noreferrer">
        {href === join ? "Join meeting" : "View invite"}</a>}
    </div>
    {hovered && tip.anchor.isConnected && <MeetingDetails id={id} anchor={tip.anchor} item={hovered} />}
  </section>;
}
