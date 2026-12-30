// ALL OF IT IN ONE LOOK, BESIDE THE ONE CONVERSATION (MetaChatView): every agent of his going round one middle - at work nearest it, each on a line that runs in to it, then those that wait
// for him, then what was done in the last day - what his inbox holds, a number each, and under that a line each by name. Whatsup at a glance (the owner, 2026-12-30): what an agent runs or
// reads is in its task, never here. To look at only: nothing here is pressed.
import React from "react";
import { orbitOf } from "./metachat.js";

const Pic = ({ d, size }) => <svg x={-size / 2} y={-size / 2} viewBox="0 0 24 24" width={size} height={size} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d={d} /></svg>;
const inks = (r) => (r.light ? { "--l": r.light, "--d": r.dark } : undefined);
const Lines = ({ kind, word, rows }) => rows.length > 0 && <section data-tq-meta-kind={kind}><h2>{word}</h2><ul>
  {rows.map((r) => <li key={r.tid} className="tq-mt-line" data-tq-meta-agent={r.tid} style={inks(r)}><i aria-hidden /><b title={r.title}>{r.title}</b><time>{r.at}</time></li>)}</ul></section>;

function Sky({ rows, asks, done }) {
  const rounds = orbitOf([{ key: "work", rows, room: 34 }, { key: "asks", rows: asks, room: 22 }, { key: "done", rows: done, room: 14 }]), half = Math.max(...rounds.map((o) => o.r)) + 20, works = rounds[0];
  return <svg className="tq-mt-sky" viewBox={`${-half} ${-half} ${2 * half} ${2 * half}`} aria-hidden data-on={rows.length ? "" : undefined}>
    <circle className="tq-mt-halo" r={works.r - 22} />
    {rounds.map((o) => <circle key={o.key} className="tq-mt-path" r={o.r} />)}
    {works.of.map((x, i) => <g key={x.tid} style={{ ...inks(x), "--i": i }}><line className="tq-mt-beam" x1={x.x * .69} y1={x.y * .69} x2={x.x * .4} y2={x.y * .4} /></g>)}
    {rounds[2].of.map((x, i) => <circle key={x.tid} data-kind="done" cx={x.x} cy={x.y} r="4" style={{ "--i": i }} />)}
    {rounds[1].of.map((x, i) => <g key={x.tid} data-kind="asks" transform={`translate(${x.x} ${x.y})`} style={{ "--i": i }}><circle className="tq-mt-call" r="7" /><circle r="7" /></g>)}
    {works.of.map((x, i) => <g key={x.tid} className="tq-mt-star" transform={`translate(${x.x} ${x.y})`} style={{ ...inks(x), "--i": i }}><g><circle r="14" /><Pic d={x.icon} size={15} /></g></g>)}
    <text className="tq-mt-n" y="8">{rows.length}</text>
  </svg>;
}

export function Agents({ rows, asks = [], done, doneAll, inbox }) {
  const kinds = [["work", rows.length, "working"], ["asks", asks.length, "waiting for you"], ["done", Math.max(doneAll || 0, done.length), "done"]];
  return <aside className="tq-mt-agents" data-tq-meta-now={rows.length} aria-label="All your agents">
    <Sky rows={rows} asks={asks} done={done} />
    <ul className="tq-mt-key">{kinds.map(([k, n, w]) => <li key={k} data-kind={k} data-none={n ? undefined : ""}><i aria-hidden /><b>{n}</b> {w}</li>)}</ul>
    {!!inbox && Object.keys(inbox).length > 0 && <dl className="tq-mt-tally" data-tq-meta-inbox="">{Object.entries(inbox).map(([k, s]) => <div key={k} data-tq-meta-count={k} data-none={s.n ? undefined : ""}><dd>{s.n}</dd><dt>{s.word}</dt></div>)}</dl>}
    <div className="tq-mt-all">
      <Lines kind="work" word="Working" rows={rows} />
      <Lines kind="asks" word="Waiting for you" rows={asks} />
      <Lines kind="done" word="Done in the last 24 hours" rows={done} />
    </div>
  </aside>;
}
