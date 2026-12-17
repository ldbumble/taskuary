import React from "react";
import { MdLine } from "./md.jsx";
import "./briefDashboard.css";

// The illustration has no data encoding. The segmented bar below it counts only
// items in the saved report, so opening last Tuesday never shows today's activity.
function Horizon() {
  return <svg aria-hidden="true" className="tq-brief-horizon" viewBox="0 0 310 100" preserveAspectRatio="xMaxYMax meet">
    <circle cx="220" cy="52" r="48" fill="#fff1d4" opacity=".13" />
    <circle cx="220" cy="52" r="32" fill="#fff1d4" opacity=".19" />
    <circle cx="220" cy="52" r="22" fill="#ffe5ad" />
    <path fill="currentColor" opacity=".52" d="M0 100Q50 46 111 53T220 66T310 23V100Z" />
    <path fill="currentColor" opacity=".74" d="M0 100Q53 89 99 65T212 72T310 49V100Z" />
    <path fill="currentColor" d="M0 100Q80 64 140 86T250 79T310 64V100Z" />
    <path fill="none" stroke="white" opacity=".8" strokeLinecap="round" d="M123 31q4-1 7 3q2-5 6-6M149 23q4 0 6 3q2-4 6-4" />
  </svg>;
}

const titleOf = (g) => g.title.replace(/^[\p{Extended_Pictographic}\uFE0F\s]+/u, "") || "Highlights";
const withoutMarks = (s) => s.replace(/[✅🔍📅]\uFE0F?\s*/gu, "");

function EveningRow({ item }) {
  const { who, what, gist, status } = item;
  return <>
    <div className="tq-brief-subject">
      <strong><MdLine text={what || who || item.text} /></strong>
      {what && who && <span><MdLine text={who} /></span>}
      {status.includes("meeting") && <small>Meeting</small>}
    </div>
    {(who || what) && gist && <div className="tq-brief-detail"><MdLine text={gist} /></div>}
  </>;
}

export default function BriefDashboard({ morning = false, period, groups, metrics = [], notes = [], rollups = [], closing = [], renderItem }) {
  const total = groups.reduce((sum, group) => sum + group.items.length, 0);
  if (!total) return period || null;
  return <div data-tq-brief={morning ? "morning" : "evening"} className="tq-brief">
    <header>
      <Horizon />
      <div>{period && <div className="tq-brief-period">{period}</div>}
        <h2>{morning ? "Morning brief" : "Day in review"}</h2>
      </div>
    </header>
    {notes.map((note, i) => <div role="note" className="tq-brief-alert" key={i}><MdLine text={note} /></div>)}
    {metrics.length > 0 && <dl className="tq-brief-stats">{metrics.map(([label, count]) =>
      <div key={label}><dt>{label}</dt><dd>{count}</dd></div>)}</dl>}
    {rollups.length > 0 && <div className="tq-brief-leads">{rollups.map(([label, value], i) =>
      <div key={i}><strong>{label}</strong><div><MdLine text={withoutMarks(value)} /></div></div>)}</div>}
    <div className="tq-brief-overview">
      <span>{total} {total === 1 ? "item" : "items"} in this brief</span>
      <div aria-hidden="true">{groups.map((g, i) => <i key={i} style={{ flex: g.items.length }} />)}</div>
    </div>
    <div className="tq-brief-groups">{groups.map((g, i) =>
      <details open key={i}>
        <summary><span>{titleOf(g)}</span><b>{g.items.length}</b></summary>
        <ol>{g.items.map((item, j) => <li key={j}>
          <span className="tq-brief-index" aria-hidden="true">{String(j + 1).padStart(2, "0")}</span>
          <div>{renderItem ? renderItem(item) : <EveningRow item={item} />}</div>
        </li>)}</ol>
      </details>)}</div>
    {closing.length > 0 && <footer><MdLine text={closing.join(" ")} /></footer>}
  </div>;
}
