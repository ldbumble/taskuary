// HIS AGENTS BESIDE THE ONE CONVERSATION (MetaChatView): MetaChat at the top, and a line down from it to each at work - its task, the step it is on, what it is
// working with, and the trail of its steps so far, the newest at the right. To look at only: nothing here is pressed.
import React from "react";

const Pic = ({ d, size = 16 }) => <svg viewBox="0 0 24 24" width={size} height={size} fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d={d} /></svg>;
const inks = (r) => ({ "--l": r.light, "--d": r.dark });

const SHOWN = 7;
export function Agents({ rows, done }) {
  const at = rows.slice(0, SHOWN), more = rows.length - at.length;
  return <aside className="tq-mt-agents" data-tq-meta-now={rows.length} aria-label="Your agents at work">
    <p className="tq-mt-core" data-on={rows.length ? "" : undefined}><i aria-hidden />{rows.length ? `${rows.length} ${rows.length === 1 ? "agent" : "agents"} working` : "No agent is working"}</p>
    <ul>
      {at.map((r, i) => <li key={r.tid} className="tq-mt-lane" data-tq-meta-agent={r.tid} style={{ ...inks(r), "--i": i }}>
        <span className="tq-mt-node"><Pic d={r.icon} /></span>
        <b>{r.title}</b><time>{r.at}</time>
        <em key={r.says}>{r.says}</em>
        {r.given && <code key={r.given}>{r.given}</code>}
        <span className="tq-mt-trail" aria-hidden>{r.trail.map((s) => <i key={s.id} style={inks(s)} data-bad={s.bad ? "" : undefined} />)}</span></li>)}
      {more > 0 && <li className="tq-mt-more">{more} more</li>}
      {done.slice(0, 3).map((r) => <li key={`d${r.tid}`} className="tq-mt-lane tq-mt-was"><span className="tq-mt-node"><Pic d={r.icon} size={13} /></span><b>{r.title}</b><time>{r.at}</time></li>)}
    </ul>
  </aside>;
}
