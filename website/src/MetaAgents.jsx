// ALL OF IT IN ONE LOOK, BESIDE THE ONE CONVERSATION (MetaChatView): a picture with its labels, a word or a task's name each and never a sentence - what is said is said in the chat (the
// owner, 2026-12-30: "just visuals of what's going on", then "you need to label things ... it's okay to have words but not long text"). Every agent of his going round one middle - at work
// nearest it, then those that wait for him, then what was done in the last day; under it each at work, its steps running along its line; those that need him; the day, an hour a column; and
// what his inbox holds. To look at only: nothing here is pressed.
import React from "react";
import { dayOf, orbitOf } from "./metachat.js";

const SHAPE = { task: "M4 12.5l5 5L20 6.5", watching: "M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12ZM12 14.6a2.6 2.6 0 1 0 0-5.2 2.6 2.6 0 0 0 0 5.2Z", later: "M12 7v5l3.5 2M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z", reports: "M5 20V11M12 20V4M19 20v-6",
  ideas: "M9 18h6M10 21h4M12 3a6 6 0 0 0-3.6 10.8c.7.5 1.1 1.3 1.1 2.2h5c0-.9.4-1.7 1.1-2.2A6 6 0 0 0 12 3Z", fyi: "M12 11v6M12 7.3v.1M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z" };
const Pic = ({ d, size }) => <svg x={-size / 2} y={-size / 2} viewBox="0 0 24 24" width={size} height={size} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d={d} /></svg>;
const inks = (r) => (r.light ? { "--l": r.light, "--d": r.dark } : undefined);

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

// ...one agent at work: its task and what it does, over the steps it made, which come along its line to the one it is on
const W = 300, H = 34, END = W - 18, GAP = 27, ROOM = Math.floor((END - 24) / GAP);
const Lane = ({ x, i }) => { const trail = (x.trail || []).slice(-ROOM);
  return <li data-tq-meta-agent={x.tid} data-kind="work" style={{ ...inks(x), "--i": i }}>
    <p><b>{x.title}</b><span>{x.did}</span></p>
    <svg className="tq-mt-lane" viewBox={`0 0 ${W} ${H}`} aria-hidden>
      <line className="tq-mt-rail" x1="4" x2={END - 14} y1={H / 2} y2={H / 2} /><line className="tq-mt-flow" x1="4" x2={END - 14} y1={H / 2} y2={H / 2} />
      {trail.map((s, n) => { const back = trail.length - n; return <g key={s.id} className="tq-mt-bead" style={{ ...inks(s), transform: `translate(${END - 6 - back * GAP}px, ${H / 2}px)`, opacity: Math.max(.25, 1 - back * .1) }}><circle r="9" /><Pic d={s.icon} size={10} /></g>; })}
      <g transform={`translate(${END} ${H / 2})`} className="tq-mt-head"><circle className="tq-mt-call" r="13" /><circle r="13" /><Pic key={x.icon} d={x.icon} size={14} /></g>
    </svg></li>; };
// ...as many as there is room for, and how many more
const Part = ({ kind, word, rows, most, draw, all = rows.length }) => rows.length > 0 && <section data-tq-meta-kind={kind}><h2>{word}</h2><ul>{rows.slice(0, most).map(draw)}{all > Math.min(rows.length, most) && <li className="tq-mt-more">{all - Math.min(rows.length, most)} more</li>}</ul></section>;
// ...the day, up to now at its right edge: a mark for each thing done, in its hour, as many as there is room for one on another
const TALL = 5, ROW = 13;
function Day({ done }) {
  const hours = dayOf(done), step = W / 24;
  return <svg className="tq-mt-day" data-tq-meta-day={done.length} viewBox={`0 0 ${W} ${TALL * ROW + 12}`} aria-hidden>
    {hours.map((of, h) => <g key={h} transform={`translate(${h * step + step / 2} ${TALL * ROW})`} data-now={h === 23 ? "" : undefined}><rect className="tq-mt-hour" x={-step / 2 + 1.5} y="5" width={step - 3} height="2.5" rx="1.25" />
      {of.slice(0, TALL).map((tid, n) => <rect key={tid} className="tq-mt-brick" x={-step / 2 + 1.5} y={-n * ROW - 8} width={step - 3} height="10.5" rx="2.5" style={{ "--i": h }} />)}</g>)}
  </svg>;
}

export function Agents({ rows, asks = [], done, doneAll, inbox, onYou = 0 }) {
  const need = Math.max(onYou, asks.length);          // ...the number every surface says: a reply he owes is in it, with no card of its own
  const kinds = [["work", rows.length, "working"], ["asks", need, "need you"], ["done", Math.max(doneAll || 0, done.length), "agents done"]], holds = Object.entries(inbox || {});
  return <aside className="tq-mt-agents" data-tq-meta-now={rows.length} aria-label="All your agents">
    <Sky rows={rows} asks={asks} done={done} />
    <ul className="tq-mt-key">{kinds.map(([k, n, w]) => <li key={k} data-kind={k} data-none={n ? undefined : ""}><i aria-hidden /><b>{n}</b> {w}</li>)}</ul>
    <div className="tq-mt-lanes">
      <Part kind="asks" word="Need you" rows={asks} all={need} most={4} draw={(x, i) => <li key={x.tid} className="tq-mt-ask" data-tq-meta-agent={x.tid} data-kind="asks" style={{ "--i": i }}><i aria-hidden /><b>{x.title}</b></li>} />
      <Part kind="work" word="Working now" rows={rows} most={4} draw={(x, i) => <Lane key={x.tid} x={x} i={i} />} />
    </div>
    <section className="tq-mt-last"><h2>Done in the last 24 hours</h2><Day done={done} /><p aria-hidden><span>24h ago</span><span>now</span></p></section>
    {holds.length > 0 && <ul aria-label="In your inbox" className="tq-mt-tally" data-tq-meta-inbox="">{holds.map(([k, s]) => <li key={k} data-tq-meta-count={k} data-none={s.n ? undefined : ""}><svg viewBox="-12 -12 24 24" width="17" height="17"><Pic d={SHAPE[k] || SHAPE.fyi} size={24} /></svg><b>{s.n}</b><span>{s.n === 1 ? s.word.replace(/s$/, "") : s.word}</span></li>)}</ul>}
  </aside>;
}
