// THE SWARM AT WORK (the owner, 2026-12-27: "i want way to see the agent swarms working and what they are doing ... right now it looks like regular
// chat"): one lane a helper on one shared clock - who it is, a tick for every step where it happened, what it is doing now - over the box, so
// nothing is ever written above a newer line of the chat ("be careful with not typing backwards"). A lane opens on what it found and every step
// it took. Its size changes only as a helper joins or by his press: finished, it stands as it was - folded to one line the next time the task opens.
import React, { useEffect, useMemo, useState } from "react";
import { Popover } from "@mui/material";
import api from "./api.js";
import { AgentSteps } from "./AgentStepRows.jsx";
import { Md } from "./md.jsx";
import { clock, headOf, lanesOf } from "./swarmLanes.js";
import "./swarmStrip.css";

const EVERY = 1500;
// ...a lane may be at work more than once (`bars`), and mark where it stands though it is not at work (`head`) - MetaChat's threads (metachat.threadsOf)
export const Track = ({ lane }) => <span className="tq-sw-track" aria-hidden>
  {(lane.bars || [lane]).map((b, i) => <span key={i} className={b.live ? "tq-sw-bar tq-sw-flow" : "tq-sw-bar"} style={{ left: `${b.left}%`, width: `${b.width}%` }} />)}
  {lane.ticks.map((t) => <i key={t.id} title={t.label} className={t.bad ? "tq-sw-tick tq-sw-bad" : "tq-sw-tick"} style={{ left: `${t.x}%`, "--l": t.color.light, "--d": t.color.dark }} />)}
  {(lane.head != null || lane.state === "working") && <b className="tq-sw-head" style={{ left: `${lane.head ?? Math.min(100, lane.left + lane.width)}%` }} />}
</span>;

export function SwarmLanes({ data, all = lanesOf(data), onPick, picked = "", folded = false, onFold }) {
  if (!all.lanes.length) return null;
  const live = all.working > 0, shut = folded && !live;
  return <section className="tq-sw" data-tq-swarm={live ? "working" : "done"} aria-label="Agent swarm">
    <button type="button" className="tq-sw-top" disabled={live} aria-expanded={!shut} onClick={onFold}>
      <span className={live ? "tq-sw-mark tq-sw-live" : "tq-sw-mark"} aria-hidden>{all.lanes.slice(0, 6).map((l) => <i key={l.id} data-seat={l.seat} data-state={l.state} />)}</span>
      <strong>{headOf(all)}</strong><span className="tq-sw-time">{clock(all.took)}</span>
      {!live && <span className="tq-sw-more">{shut ? "Show" : "Hide"}</span>}
    </button>
    {!shut && <div className="tq-sw-lanes">{all.lanes.map((l) => <button type="button" key={l.id} className="tq-sw-lane" data-seat={l.seat} data-state={l.state} data-tq-swarm-lane={l.state}
      aria-pressed={picked === l.id} aria-label={`${l.name}: ${l.word}. ${l.doing}`} onClick={(e) => onPick?.(l.id, e.currentTarget)}>
      <span className="tq-sw-who"><i aria-hidden /><span>{l.name}</span></span><Track lane={l} />
      <span className="tq-sw-doing" key={l.doing} title={l.doing}>{l.doing}</span>
      <span className="tq-sw-n">{l.n} {l.n === 1 ? "step" : "steps"} · {clock(l.took)}</span></button>)}</div>}
  </section>;
}

export function LaneDetail({ lane }) {
  return <div className="tq-sw-detail" data-seat={lane.seat}>
    <header><i aria-hidden /><strong>{lane.name}</strong><span>{lane.word} · {lane.n} {lane.n === 1 ? "step" : "steps"} · {clock(lane.took)}</span></header>
    {!!lane.said && lane.state !== "working" && <div className="tq-sw-found"><h4>What it found</h4><Md text={lane.said} /></div>}
    <h4>What it did</h4>
    {lane.steps.length ? <AgentSteps data={{ steps: lane.steps }} /> : <p>Nothing yet - it is reading its part of the job.</p>}
  </div>;
}

export default function SwarmStrip({ taskId, working }) {
  const [data, setData] = useState(null), [pick, setPick] = useState(null), [folded, setFolded] = useState(!working);
  useEffect(() => {
    let live = true, t = 0;
    const read = async () => {
      try { const r = await api.get(`/api/tasks/${taskId}/swarm`); if (live) setData(r.data); } catch { /* the lanes he has stay; the next read tries again */ }
      if (live && working) t = setTimeout(read, EVERY);
    };
    read(); return () => { live = false; clearTimeout(t); };
  }, [taskId, working]);
  const all = useMemo(() => lanesOf(data), [data]);
  const lane = pick && all.lanes.find((l) => l.id === pick.id);
  return <><SwarmLanes all={all} picked={pick?.id} folded={folded} onFold={() => setFolded((f) => !f)} onPick={(id, at) => setPick({ id, at })} />
    <Popover open={!!lane} anchorEl={pick?.at} onClose={() => setPick(null)} anchorOrigin={{ vertical: "top", horizontal: "left" }} transformOrigin={{ vertical: "bottom", horizontal: "left" }}>
      {lane && <LaneDetail lane={lane} />}</Popover></>;
}
