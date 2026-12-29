// HIS AGENTS IN THE ONE CONVERSATION (MetaChatView): one that needs him or is done says so in it, a line each, and those at work share one gray row over
// his box, each its own line running into it. A press opens that row where it stands into a row per agent, and folds it again.
import React, { useEffect, useLayoutEffect, useRef, useState } from "react";
import { label } from "./buttons.js";
import { fanOf } from "./metachat.js";

const Pic = ({ d, size = 18, ...at }) => <svg viewBox="0 0 24 24" width={size} height={size} fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden {...at}><path d={d} /></svg>;
const inks = (r) => ({ "--l": r.light, "--d": r.dark });

// 0 folded to 1 open, there in GLIDE ms: the box, its lines and their pictures are all drawn from this one number, so none runs ahead of another
const GLIDE = 280, ease = (x) => 1 - (1 - x) ** 3, calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
function useGlide(open) {
  const [t, setT] = useState(open ? 1 : 0), at = useRef(t); at.current = t;
  useEffect(() => { const to = open ? 1 : 0, from = at.current; if (from === to) return undefined; if (calm()) { setT(to); return undefined; }
    let f = 0, t0 = 0; const tick = (now) => { t0 ||= now; const x = Math.min(1, (now - t0) / GLIDE); setT(from + (to - from) * ease(x)); if (x < 1) f = requestAnimationFrame(tick); };
    f = requestAnimationFrame(tick); return () => cancelAnimationFrame(f); }, [open]);
  return t;
}

const HEAD = 44, PAD = 6;
export function AtWork({ rows, open, onOpen, onOpenTask }) {
  const box = useRef(null), [left, setLeft] = useState(0), t = useGlide(open && rows.length > 1), n = rows.length, one = n === 1 ? rows[0] : null, now = one || rows.reduce((a, r) => (r.moved > a.moved ? r : a));
  // ...the room beside the box is the lines' own: with none (a phone) the row says who works by their pictures
  useLayoutEffect(() => { const size = () => setLeft(Math.round(box.current.offsetLeft)); size(); const o = new ResizeObserver(size); o.observe(box.current.parentElement); return () => o.disconnect(); }, []);
  const lines = left >= 110, high = !lines ? 48 : n > 8 ? 30 : 34, all = n * high + PAD, tall = Math.min(all, Math.max(150, window.innerHeight * 0.45)), whole = all <= tall, h = HEAD + t * tall;
  const press = one ? { "data-tq-meta-open": one.tid, onClick: () => onOpenTask(one.tid) } : { "data-tq-meta-fold": "", "aria-expanded": open, onClick: onOpen };
  return <section ref={box} className="tq-mt-work" data-tq-meta-now="" data-narrow={lines ? undefined : ""} aria-label="At work" style={{ height: h }}>
    {lines && <Lines rows={rows} left={left} t={t} mid={h - HEAD / 2} high={high} fade={whole ? 1 : 1 - t} pics={!one && (n < 7 || left >= 180)} />}
    {!one && t > 0 && <div className="tq-mt-all" data-tq-meta-all="" style={{ height: t * tall, opacity: t, overflowY: whole ? "hidden" : "auto" }}>
      {rows.map((r) => <button key={r.tid} type="button" className="tq-mt-row" data-tq-meta-open={r.tid} title={`${r.title}\n${r.says}`} style={{ height: high, ...inks(r) }} onClick={() => onOpenTask(r.tid)}>
        <span>{(!lines || !whole) && <Pic d={r.icon} />}</span><b>{r.title}</b><i key={r.says} className="tq-shimmer">{r.says}</i><time>{r.at}</time></button>)}</div>}
    <button type="button" className="tq-mt-head" {...press} title={one ? `${one.title}\n${one.says}` : undefined}>
      {lines && !one ? <em>{n}</em> : <span className="tq-mt-pics">{rows.slice(0, 4).map((r) => <span key={r.tid} style={inks(r)}><Pic d={r.icon} /></span>)}</span>}
      <b>{one ? one.title : lines ? "agents working" : `${n} working`}</b><i key={now.says} className="tq-shimmer" style={{ opacity: 1 - t }}>{now.says}</i>{one ? <time>{one.at}</time> : <u aria-hidden />}</button>
  </section>;
}
// EACH AGENT'S LINE, in from the page's edge with the picture of what it is at: all into the one row, or each to its own
function Lines({ rows, left, t, mid, high, fade, pics }) {
  return <svg className="tq-mt-lines" width={left + 48} height="1" style={{ left: -left, opacity: fade }} aria-hidden>
    {fanOf(rows.length, { left, t, mid, high, pics }).map(({ d, x, y }, i) => { const r = rows[i]; return <g key={r.tid} style={{ ...inks(r), "--i": i }}>
      <linearGradient id={`tq-mt-ink-${r.tid}`} gradientUnits="userSpaceOnUse" x1="0" x2={left}><stop offset="0" stopColor="currentColor" stopOpacity="0" /><stop offset="1" stopColor="currentColor" stopOpacity=".7" /></linearGradient>
      <path d={d} stroke={`url(#tq-mt-ink-${r.tid})`} /><path d={d} pathLength="100" className="tq-mt-glint" />
      <Pic d={r.icon} size={16 + 2 * t} x={x - 8 - t} y={y - 8 - t} opacity={pics ? 1 : t} /></g>; })}
  </svg>;
}

// WHAT AN AGENT SAYS TO HIM: whose task, its words, and the one press - `r.d` opens its card in this conversation, work that is done opens where it stands (`children`)
export function Says({ r, down, open, onPress, onOpenTask, children }) {
  return <section className="tq-mt-says" data-kind={r.d ? "you" : "done"} {...(r.d ? { "data-tq-meta-line": r.id } : { "data-tq-meta-done": r.tid })} {...(down ? { "data-tq-meta-down": r.id } : {})}>
    <Pic d={r.icon} size={20} /><h2>{r.title}</h2><time>{r.at}</time>
    <p>{!open && <span>{r.says}</span>} <button type="button" {...(r.d ? { "data-tq-meta-show": r.id } : { "aria-expanded": !!open })} onClick={onPress}>{r.d ? (r.d.kind === "question" ? label("answer_agent") : r.mail ? "Read it" : "Look") : open ? "Fold it" : "See its work"}</button>
      {open && <button type="button" data-tq-meta-open={r.tid} onClick={() => onOpenTask(r.tid)}>Open the task</button>}</p>
    {open && <div>{children}</div>}
  </section>;
}
