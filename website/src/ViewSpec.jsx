// A VIEW THE AGENT SHOWED, DRAWN (agenttools `show`, viewSpec.js): each block a card of its own after json-render's look (viewSpec.css) -
// tiles side by side, a grid that sets a chart beside its table, the dashboard's bars and line (dashboard/charts.jsx), words through Md.
// A button lights the real one on the task page (pageView's `point`: never pressed) or opens an app page - nothing here sends, pays or closes.
// Its buttons are never the page's own (data-tq-view-skip): the reader that lights one never finds this copy instead.
// A VIEW IS DRAWN, NEVER ITS JSON (the owner, 2026-11-15): a spec the page cannot read is no view (viewSpec.viewOf - it stays a step), and one
// that throws while drawing says so in a line - a view never takes the chat down with it.
import React, { Suspense, createContext, useContext, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { useTableFit } from "./tableFit.js";
import { Button, MenuItem, Slider, Switch, TextField } from "@mui/material";
import PickedIcon from "@mui/icons-material/CheckRounded";
import PlanDone from "@mui/icons-material/CheckBoxRounded";
import NowIcon from "@mui/icons-material/IndeterminateCheckBoxRounded";
import PlanTodo from "@mui/icons-material/CheckBoxOutlineBlankRounded";
import DoneIcon from "@mui/icons-material/CheckCircleRounded";
import TodoIcon from "@mui/icons-material/RadioButtonUncheckedRounded";
import UpIcon from "@mui/icons-material/TrendingUp";
import DownIcon from "@mui/icons-material/TrendingDown";
import FlatIcon from "@mui/icons-material/TrendingFlat";
import InfoIcon from "@mui/icons-material/InfoOutlined";
import OkIcon from "@mui/icons-material/CheckCircleOutlineRounded";
import WarnIcon from "@mui/icons-material/WarningAmberRounded";
import "./dashboard/dashboard.css";
import "./diffView.css";
import "./viewSpec.css";
import { Bars, Line, PieBody, Stacked } from "./dashboard/charts.jsx";
import { Md } from "./md.jsx";
import { fmtNum, isCode, numOf, places, reportShape } from "./reportRows.js";
import { point } from "./pageView.js";
import { openAppLink } from "./appLinks.js";
import api from "./api.js";
import Artifact from "./Artifact.jsx";
import { ALL, ROWS, asks, buttonOf, colName, columnsOf, evalExpr, fillIn, filtered, filtersOf, flowBox, fmtAs, labels, pickKey, placesOf, plotBox, settled } from "./viewSpec.js";
import { overlap, rangeLabel, ticksOf, timeLabel } from "./availability.js";

// ── A VIEW HE CAN WORK WITH (after json-render's state and actions): its values (the spec's `state`), moved by its controls on his screen
// alone; every value written {$expr} is worked out from them as they move (viewSpec.evalExpr - no eval), and one that cannot be is said
// in plain words where it stands. His pick on a choice, or a button's answer, goes to the agent once as his press (viewspec.answer) and
// stays on what he pressed; nothing in a view sends or pays.
const ViewCtx = createContext({ state: {}, filters: [], set: () => {}, picks: {}, answer: null, was: null });
const useView = () => useContext(ViewCtx);
// a value as it stands now: {value}, or {error} where its expression cannot be worked out
const now = (v, scope) => (v && typeof v === "object" && "$expr" in v ? evalExpr(v.$expr, scope) : { value: v });
const Err = ({ e }) => (e ? <div className="tq-view-err" role="note" data-tq-view-err="">Could not work out {e}</div> : null);

// A CHECKLIST: done ticked, the one being done marked, the rest open - the agent's plan (GeneralWorkspace) is drawn by the same row
const PLAN_ICON = { done: PlanDone, now: NowIcon, todo: PlanTodo };
export const PlanRow = ({ p, label = "The agent's plan" }) => (
  <ul className="tq-cc-plan" data-tq-plan="" aria-label={label}>{p.items.map((x, i) => { const Icon = PLAN_ICON[x.state] || PlanTodo;
    return <li key={i} data-tq-plan-item={x.state}><Icon aria-hidden sx={{ fontSize: 15 }} /><span>{x.text}</span></li>; })}</ul>);

// EVERY BLOCK ON ITS OWN CARD (after json-render's): a hairline edge, a soft shadow, its title and the line under it. Stats and a grid have
// no card of their own - their tiles and children are the cards, never a card round cards. `flush` runs a table to the card's edges.
const Head = ({ p, aside }) => (p.title || p.description || aside
  ? <header className="tq-view-head"><div>{p.title && <h4>{p.title}</h4>}{p.description && <p>{p.description}</p>}</div>{aside}</header> : null);
const Block = ({ p, aside, flush, children }) => (
  <section className={`tq-view-card${flush ? " flush" : ""}`} aria-label={p.title || undefined}><Head p={p} aside={aside} />{children}</section>);

// a table reads its numbers as a report does: right-aligned in tabular figures, one count of decimals a column - or in the column's own
// format (money, a count, a percent), when the agent named one
const withSym = (raw, n) => { const m = typeof raw === "string" && raw.trim().match(/^-?\s*([$€£¥])/); return !m ? n : n.startsWith("-") ? `-${m[1]}${n.slice(1)}` : `${m[1]}${n}`; };
const NONE = "No rows match";          // ...two filters can leave none
function Table({ columns, rows }) {
  const names = useMemo(() => labels(columns), [columns]), fmts = useMemo(() => columns.map((c) => c.format || null), [columns]);
  const objs = useMemo(() => rows.map((r) => Object.fromEntries(names.map((c, i) => [c, r[i]]))), [names, rows]);
  // ...a column of codes (reportRows.isCode) is no measure: written as it is, never grouped, unless the agent named its format
  const nums = useMemo(() => new Set([...reportShape(objs).nums.filter((c) => !isCode(objs, c)), ...names.filter((c, i) => fmts[i] && objs.every((r) => r[c] == null || numOf(r[c]) !== null))]), [objs, names, fmts]);
  const p = useMemo(() => Object.fromEntries(names.map((c, i) => [c, fmts[i] ? placesOf(objs.map((r) => numOf(r[c])), fmts[i]) : places(objs, c)])), [names, objs, fmts]);
  // ...and a cell written with its money's symbol keeps it (round 4, 2026-11-22: "$1,234" read as a number drew as "1,234" - the price lost its "$")
  const show = (r, c, i) => (r[c] == null ? "" : !nums.has(c) ? String(r[c]) : fmts[i] ? fmtAs(numOf(r[c]), fmts[i], p[c]) : withSym(r[c], fmtNum(numOf(r[c]), p[c])));
  return <TableBox deps={[names, objs]}>
    <thead><tr>{names.map((c) => <th key={c} scope="col" className={nums.has(c) ? "n" : ""}>{c}</th>)}</tr></thead>
    <tbody>{objs.map((r, j) => <tr key={j}>{names.map((c, i) => <td key={c} className={nums.has(c) ? "n" : ""} title={show(r, c, i)}>{show(r, c, i)}</td>)}</tr>)}
      {!objs.length && <tr><td colSpan={names.length}>{NONE}</td></tr>}</tbody>
  </TableBox>;
}
// ...A TABLE WIDER THAN ITS CARD KEEPS ITS COLUMNS AND SCROLLS INSIDE IT (the owner, 2026-12-05: "this should never go off the screen"), by the
// one rule every table fits by (tableFit.js); `nums`: its columns of numbers marked
function TableBox({ deps, nums = false, children }) {
  const ref = useRef(null);
  useTableFit(ref, deps, nums);
  return <div className="tq-view-table" ref={ref}><table>{children}</table></div>;
}
// Markdown uses the same card width and table fitting as a structured view.
// Fill the frame, keeping all rows and the original links visible.
export const WordsTable = ({ children }) => (
  <Artifact as="section" fill className="tq-dash tq-view tq-words-table" data-tq-view="" aria-label="A table from the agent">
    <div className="tq-view-el" data-tq-view-el="table"><section className="tq-view-card flush"><TableBox deps={[children]} nums>{children}</TableBox></section></div>
  </Artifact>);

// ...its cells worked out against the view's values and their own row's columns (lower case, _ for a space: viewSpec.colName)
function TableNow({ columns, rows }) {
  const { state } = useView(), names = labels(columns);
  let err = null;
  const got = rows.map((r) => { const scope = { ...state };
    names.forEach((c, i) => { if (!(r[i] && typeof r[i] === "object")) scope[colName(c)] = r[i]; });
    return r.map((c) => { const x = now(c, scope); if (x.error) { err ||= x.error; return "—"; } return x.value; }); });
  return <><Table columns={columns} rows={got} /><Err e={err} /></>;
}

// a tile: its label, the number large, and how it moved - the arrow and its colour say which way, the words say by how much
const TREND = { up: UpIcon, down: DownIcon, neutral: FlatIcon };
const tileValue = (t) => (typeof t.value !== "number" ? String(t.value) : t.format ? fmtAs(t.value, t.format) : fmtNum(t.value, (String(t.value).split(".")[1] || "").length));
function Stats({ items }) {
  const { state } = useView();
  return <div className="tq-view-tiles">{items.map((t, i) => { const Icon = t.trend && TREND[t.trend.dir], v = now(t.value, state);
    return <div key={i} className="tq-view-card tq-view-tile">
      <div className="lbl">{t.label}</div>
      <div className="val" data-tq-view-value="">{v.error ? "—" : tileValue({ ...t, value: v.value })}</div>
      <Err e={v.error} />
      {t.trend && <div className={`trend ${t.trend.dir}`}><Icon aria-hidden sx={{ fontSize: 16 }} /><span>{t.trend.text || t.trend.dir}</span></div>}
      {t.note && <div className="note">{t.note}</div>}
    </div>; })}</div>;
}

// a chart from its points alone: no rows behind a mark, so nothing to drill into, and no table twin (the points are the whole of it). The
// dashboard's own bars and line, each value at its bar's end in the view's format, one point picked out where the agent highlighted it
// ...and a run of short labels as columns (viewSpec.columnsOf), the chart's height whatever their count
// ...a pie: the dashboards' own (charts.PieBody) - each slice its share, its colour the series', the legend its label, value and share
function ChartNow(p) {
  const { state } = useView();
  let err = null;
  const points = p.points.map((x) => { const v = now(x.value, state); if (v.error || typeof v.value !== "number") err ||= v.error || `"${x.value.$expr}" - it does not come to a number`;
    return { ...x, value: typeof v.value === "number" ? v.value : 0 }; });
  if (!points.length) return <p>{NONE}</p>;
  return <>{!err && <><Chart {...p} points={points} />
    <Figures records={points.map(({ label, value }) => ({ Label: label, Value: value }))} /></>}<Err e={err} /></>;
}
const Chart = ({ kind, title = "", format, points }) => {
  const nf = format ? (n) => fmtAs(n, format, placesOf(points.map((x) => x.value), format)) : undefined;
  const c = { kind: kind === "line" || kind === "area" ? kind : "bars", title, x: "label", y: "value", w: 2, twin: false, inline: true, fmt: nf, h: 160 };
  const marks = points.map((x, i) => ({ key: x.label || `#${i + 1}`, value: x.value, rows: [], on: !!x.highlight }));
  if (kind === "pie") return <PieBody groups={marks} f={nf || ((n) => fmtNum(n, 0))} />;
  if (kind === "line" || kind === "area") return <Line c={c} points={marks} onDrill={() => {}} />;      // ...an area: the line over its soft fill
  const st = columnsOf(marks);
  return st ? <Stacked c={c} st={st} slots={{ value: 0 }} onDrill={() => {}} /> : <Bars c={c} groups={marks} onDrill={() => {}} />;
};

// a checklist under how far along it is: "2 of 6" beside its title and a bar across
function Checklist({ p }) {
  const n = p.items.filter((x) => x.done).length, all = p.items.length;
  return <Block p={p} aside={<span className="tq-view-count">{n} of {all}</span>}>
    <div className="tq-view-progress" role="progressbar" aria-valuemin={0} aria-valuemax={all} aria-valuenow={n} aria-label={`${n} of ${all} done`}>
      <div style={{ width: `${(n / all) * 100}%` }} /></div>
    <ul className="tq-view-checks" aria-label={p.title || "Checklist"}>{p.items.map((x, i) => (
    <li key={i} data-done={x.done || undefined}>{x.done ? <DoneIcon aria-hidden sx={{ fontSize: 18 }} /> : <TodoIcon aria-hidden sx={{ fontSize: 18 }} />}
      <span>{x.text}{x.done && <span className="sr"> (done)</span>}</span></li>))}</ul></Block>;
}

// WHO CAN MAKE WHICH TIMES: a row a person, their ranges as bars on one axis of the days side by side; under them how many are free in each
// stretch; the best slot (the most people for the meeting's length) banded down every row, said over it with its count. All of it worked out
// here from the ranges (availability.overlap) - the view carries no count. Shown again as replies come (the same `id`), the bars grow in, the
// band slides to the new best slot and the count climbs; still for prefers-reduced-motion
const still = () => typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
function useCount(to, ms = 650, from = 0) {
  const [v, setV] = useState(() => (still() ? to : from)), at = useRef(v);
  useEffect(() => {
    const a = at.current; let raf = 0, t0 = 0;
    if (a === to || still()) { at.current = to; setV(to); return undefined; }
    const step = (t) => { t0 ||= t; const k = Math.min(1, (t - t0) / ms), x = Math.round(a + (to - a) * (1 - (1 - k) ** 3));
      at.current = x; setV(x); if (k < 1) raf = requestAnimationFrame(step); };
    raf = requestAnimationFrame(step); return () => cancelAnimationFrame(raf);
  }, [to, ms]);
  return v;
}
const PAD = 0.05;       // a day's hours stand inside its column, this share of it clear at each edge
// ...AND SHOWN AGAIN IT MOVES FROM WHAT IT WAS (the owner, 2026-11-26): the view it replaces (`was`, the same element of the spec before) is
// drawn for one frame, then this one - so a bar that changed slides, a new one grows in beside those that stay, the band travels to the new
// best slot and the count goes on from where it stood, never back to nothing
function Availability({ p: now, id }) {
  const old = useView().was?.elements?.[id], from = old?.type === "availability" && !still() ? old.props : null;
  const [p, setP] = useState(from || now), kept = useRef(null);
  useEffect(() => { if (p === now) return undefined; let b = 0; const a = requestAnimationFrame(() => { b = requestAnimationFrame(() => setP(now)); });
    return () => { cancelAnimationFrame(a); cancelAnimationFrame(b); }; }, [now]);
  const bk = useView().booked, o = useMemo(() => overlap(p.people, p.minutes, bk), [p.people, p.minutes, bk]), b = o.best;
  if (from && !kept.current) kept.current = new Set(o.rows.flatMap((r) => Object.entries(r.days).flatMap(([d, rs]) => rs.map((_, j) => `${r.name}:${d}:${j}`))));
  const stays = (k) => (kept.current?.has(k) ? " kept" : "");
  const nd = o.days.length || 1, span = o.hi - o.lo, di = Object.fromEntries(o.days.map((d, i) => [d.day, i]));
  const x = (i, m) => ((i + PAD + ((m - o.lo) / span) * (1 - 2 * PAD)) / nd) * 100;
  const at = (i, a, z) => ({ left: `${x(i, a)}%`, width: `${x(i, z) - x(i, a)}%` });
  const n = useCount(b?.n || 0, 650, from ? b?.n || 0 : 0), ticks = ticksOf(o.lo, o.hi, nd), replied = o.total - o.waiting.length;
  const was = useRef(null); if (b) was.current = b;          // ...with no best slot any more, its band fades where it stood
  const band = b || was.current, said = (r) => Object.entries(r.days).map(([d, rs]) => `${o.days[di[d]].label} ${rs.map(([a, z]) => rangeLabel(a, z)).join(", ")}`).join("; ");
  return <div className="tq-avl" data-tq-availability="" data-best={b ? `${b.day} ${b.from}-${b.to} ${b.n}/${o.total}` : ""}>
    <div className="tq-avl-best" role="status">
      <div><span className="lbl">{b?.booked ? "The invite's time" : b ? "Best time" : "No shared time yet"}</span>
        <span className="when">{b ? `${b.label} · ${rangeLabel(b.from, b.to)}` : `${replied} of ${o.total} replied`}</span></div>
      {b && <div className="fit" aria-label={`${b.n} of ${o.total} can make it`}><b key={b.n} data-tq-avl-count="">{n}</b><span>of {o.total}<br />can make it</span></div>}
    </div>
    <div className="tq-avl-grid">
      <div className="tq-avl-lay under" style={{ gridRow: `2 / span ${o.rows.length + 1}` }} aria-hidden>
        {o.days.flatMap((d, i) => ticks.map((m) => <i key={`${d.day}:${m}`} style={{ left: `${x(i, m)}%` }} />))}
        {o.days.slice(1).map((d, i) => <i key={d.day} className="sep" style={{ left: `${((i + 1) / nd) * 100}%` }} />)}
      </div>
      <span /><div className="tq-avl-track head">{o.days.map((d, i) => <span key={d.day} style={{ left: `${(i / nd) * 100}%`, width: `${100 / nd}%` }}>{d.label}</span>)}</div>
      {o.rows.map((r) => { const st = !r.replied ? "wait" : b?.who.includes(r.name) ? "fit" : "out", none = r.replied && !Object.keys(r.days).length;
        return <React.Fragment key={r.name}>
          <span className={`tq-avl-name ${st}`} title={r.name}>{r.name}</span>
          <div className={`tq-avl-track ${st}`} role="img" aria-label={`${r.name}: ${!r.replied ? "no reply yet" : none ? "none of these times" : said(r)}`}>
            {(!r.replied || none) && <em>{none ? "none of these times" : "no reply yet"}</em>}
            {Object.entries(r.days).flatMap(([d, rs]) => rs.map(([a, z], j) => <i key={`${d}:${j}`} className={`tq-avl-bar${stays(`${r.name}:${d}:${j}`)}`} style={at(di[d], a, z)}
              title={`${r.name}: ${o.days[di[d]].label} ${rangeLabel(a, z)}`} />))}
          </div></React.Fragment>; })}
      <span className="tq-avl-name sum">People free</span>
      <div className="tq-avl-track sum">{o.days.flatMap((d, i) => d.segs.map((s) => <i key={`${d.day}:${s.from}`} style={{ ...at(i, s.from, s.to), "--k": s.n / o.total }}
        className={`tq-avl-seg${b && d.day === b.day && s.n === b.n && s.from < b.to && s.to > b.from ? " best" : ""}`}
        title={`${d.label} ${rangeLabel(s.from, s.to)}: ${s.who.join(", ")}`}>{s.n}</i>))}</div>
      <span /><div className="tq-avl-track axis" aria-hidden>{o.days.flatMap((d, i) => ticks.map((m) => <span key={`${d.day}:${m}`} style={{ left: `${x(i, m)}%` }}>{timeLabel(m)}</span>))}</div>
      <div className="tq-avl-lay over" style={{ gridRow: `2 / span ${o.rows.length + 1}` }} aria-hidden>
        {band && <i className="tq-avl-band" data-on={b ? "" : undefined} style={at(di[band.day] ?? 0, band.from, band.to)} />}
      </div>
    </div>
    {/* ...who cannot make it and who has not replied: its line held as replies come and go (nothing drawn changes size) */}
    <p className="tq-avl-who" data-tq-avl-who="" style={b?.out.length || o.waiting.length ? undefined : { visibility: "hidden" }}>
      {!!b?.out.length && <span>Can't make it: {b.out.join(", ")}</span>}{!!o.waiting.length && <span>No reply yet: {o.waiting.join(", ")}</span>}
      {!(b?.out.length || o.waiting.length) && <span>Everyone replied</span>}</p>
  </div>;
}

// ANY PICTURE OF NUMBERS (viewspec `plot`, a Vega-Lite spec) and WHERE IT WENT (`flow`, a Sankey): each drawn by a module of its own, fetched
// only when a view holds one - Vega and d3-sankey never ride the page's own bundle, and a task open never waits on them. Its room is held
// while it comes, so nothing below it jumps
const PlotView = React.lazy(() => import("./PlotView.jsx")), FlowView = React.lazy(() => import("./FlowView.jsx"));
const Held = ({ h, children }) => <Suspense fallback={<div className="tq-view-plot-wait" style={{ height: h }} aria-busy="true" />}>{children}</Suspense>;

const NOTE = { info: InfoIcon, success: OkIcon, warning: WarnIcon };
const Note = ({ p }) => { const tone = p.tone || "info", Icon = NOTE[tone];
  return <aside className={`tq-view-note ${tone}`} role="note"><Icon aria-hidden sx={{ fontSize: 18 }} />
    <div>{p.title && <h4>{p.title}</h4>}<Md text={p.text} />{p.description && <p>{p.description}</p>}</div></aside>; };

function ViewButton({ p, on, id }) {
  const v = useView(), act = on?.press;
  if (act?.action === "answer") return <Answer id={id} asked={p.label} options={[p.label]} pickOf={() => fillIn(act.params.text, v.state)} one />;
  if (act?.action === "setState") return <Button size="small" variant="outlined" className="tq-view-button" data-tq-view-button="setState"
    onClick={() => { const x = now(act.params.value, v.state); if (!x.error) v.set(act.params.statePath, x.value); }}>{p.label}</Button>;
  const b = buttonOf(p);
  const press = () => (b.verb ? point(b.lights) : openAppLink(b.open));
  return <Button size="small" variant="outlined" className="tq-view-button" data-tq-view-button={b.verb || b.open}
    title={b.verb ? `Shows you ${b.lights} - you press it` : undefined} onClick={press}>{b.label}</Button>;
}

// HIS ANSWER: each option a button; pressed, the pick goes to the agent once (viewspec.answer) and stands here, the rest greyed. Pressed
// again anywhere - a second tab - the server says the first pick, and that is what stands. Off a task (a report, the Assistant) there is
// no agent to answer, and the buttons say so
function Answer({ id, asked, options, pickOf = (o) => ({ value: o }), one }) {
  const { picks, answer } = useView(), [going, setGoing] = useState(""), [err, setErr] = useState("");
  const picked = picks[id];
  const press = async (o) => {
    const got = pickOf(o); if (got.error) return setErr(`Could not work out ${got.error}`);
    setGoing(o); setErr("");
    try { await answer(id, got.value, asked); } catch (e) { setErr(e?.response?.data?.detail || e?.message || "It did not reach the agent."); } finally { setGoing(""); }
  };
  const mine = (o) => picked != null && (one || picked === o);
  return <div className="tq-view-answer" data-tq-view-answer={id}>
    {/* ...a choice's options one a row, numbered, as every card's choices are (Artifact Picks; the owner, 2026-11-30: "layout options 1. 2. 3 in
        row after row") - a view's own buttons stay a row of buttons */}
    <div className="tq-view-buttons" {...(one ? {} : { "data-tq-picks-rows": "", style: { display: "flex", flexDirection: "column", alignItems: "stretch", gap: 10 } })}>
      {/* ...a choice's options are C's question rows (docs/card-design-d: "a view's choice uses C's question rows" - Artifact Picks, .tq-pick) */}
      {options.map((o) => one ? <Button key={o} size="small" variant={mine(o) ? "contained" : "outlined"} disableElevation
      className="tq-view-button" data-tq-view-pick={o} disabled={!answer || picked != null || !!going} aria-pressed={mine(o)}
      title={!answer ? "Answer in the chat - this view is not on a task" : undefined} startIcon={mine(o) ? <PickedIcon /> : undefined}
      onClick={() => press(o)}>{o}</Button>
        : <Button key={o} variant="text" disableElevation disableRipple fullWidth className="tq-view-button tq-pick" data-tq-view-pick={o} disabled={!answer || picked != null || !!going}
      aria-pressed={mine(o)} title={!answer ? "Answer in the chat - this view is not on a task" : undefined} onClick={() => press(o)}>
        <span style={{ minWidth: 0, overflowWrap: "anywhere" }}>{o}</span>{mine(o) && <span data-tq-pick-took="" aria-label="picked">✓</span>}</Button>)}</div>
    {/* ...ITS LINE IS THERE FROM THE FIRST FRAME (the owner, 2026-12-03: nothing drawn changes size): his pick, or why it did not go, said in it
        - drawn again, his pick read back a beat later fills the line it held, never one that grows under the buttons */}
    {/* ...and while it waits that line says what a pick does - held unseen, it stood as 44 px of nothing under the options (the design judge, 2026-12-11) */}
    <div className={err ? "tq-view-err" : "tq-view-said"} role={err ? "alert" : "status"} data-tq-view-said="" style={picked == null && !err && !answer ? { visibility: "hidden" } : undefined}>
      {err || (picked != null ? `${one ? "You answered" : "You picked"}: ${picked}` : answer ? `Your ${one ? "answer" : "pick"} goes to the agent` : "You picked")}</div>
  </div>;
}

// A CONTROL moves one of the view's values, on his screen alone - what is worked out from it changes as it moves
function Control({ type, p }) {
  const { state, set, filters } = useView(), name = p.column ? pickKey(p) : p.value, v = state[name];
  if (type === "slider") return <div className="tq-view-control" data-tq-view-control={p.value}>
    <div className="tq-view-control-head"><span>{p.label}</span><b data-tq-view-now="">{typeof v === "number" ? (p.format ? fmtAs(v, p.format) : fmtNum(v, (String(v).split(".")[1] || "").length)) : ""}</b></div>
    <Slider size="small" value={typeof v === "number" ? v : p.min} min={p.min} max={p.max} step={p.step || (p.max - p.min > 20 ? 1 : (p.max - p.min) / 100)}
      onChange={(_, x) => set(p.value, x)} aria-label={p.label} valueLabelDisplay="off" /></div>;
  if (type === "toggle") return <label className="tq-view-control row" data-tq-view-control={p.value}>
    <Switch size="small" checked={!!v} onChange={(e) => set(p.value, e.target.checked)} /><span>{p.label}</span></label>;
  // ...a filter's options are its column's values (viewSpec.filtersOf), never a list of its own
  if (type === "select") { const options = filters.find((f) => p.column && f.key === name)?.options || p.options;
    return <TextField select size="small" label={p.label} value={options.includes(v) ? v : options[0]}
      onChange={(e) => set(name, e.target.value)} className="tq-view-control" data-tq-view-control={name}>
      {options.map((o) => <MenuItem key={o} value={o}>{o}</MenuItem>)}</TextField>; }
  return <TextField type="date" size="small" label={p.label} value={typeof v === "string" ? v : ""} onChange={(e) => set(p.value, e.target.value)}
    className="tq-view-control" data-tq-view-control={p.value} InputLabelProps={{ shrink: true }} />;
}

// Source rows stay local. Render only the open page, even for a thousand-point plot.
function Figures({ records }) {
  const [open, setOpen] = useState(false), [page, setPage] = useState(0);
  if (!Array.isArray(records) || !records.length || !records.every((r) => r && typeof r === "object" && !Array.isArray(r))) return null;
  const cols = [...new Set(records.flatMap((r) => Object.keys(r)))];
  if (!cols.length || cols.length > 24) return null;
  const size = 10, last = Math.ceil(records.length / size) - 1, current = Math.min(page, last), start = current * size;
  const cell = (v) => v && typeof v === "object" ? JSON.stringify(v) : v;
  return <details className="tq-view-figures" onToggle={(e) => setOpen(e.currentTarget.open)}>
    <summary>Source data <span>{records.length} {records.length === 1 ? "row" : "rows"}</span></summary>
    {open && <>
      <Table columns={cols} rows={records.slice(start, start + size).map((r) => cols.map((c) => Object.hasOwn(r, c) ? cell(r[c]) : null))} />
      {last > 0 && <div className="tq-view-pages">
        <button type="button" disabled={!current} onClick={() => setPage(current - 1)} aria-label="Previous page" title="Previous page">‹</button>
        <span aria-live="polite">{start + 1}&ndash;{Math.min(start + size, records.length)} of {records.length}</span>
        <button type="button" disabled={current === last} onClick={() => setPage(current + 1)} aria-label="Next page" title="Next page">›</button>
      </div>}
    </>}
  </details>;
}

function viewLabel(e) {
  if (e.type === "plot") {
    const { mark, encoding } = e.props.spec;
    const kind = typeof mark === "string" ? mark : mark?.type;
    if (encoding?.xOffset) return "Grouped comparison";
    if (kind === "bar" && encoding?.color) return "Contribution";
    if (kind === "bar") return encoding?.x2 ? (encoding.x?.type === "temporal" ? "Timeline" : "Range") : encoding?.x?.bin ? "Distribution" : "Comparison";
    return ({ line: "Trend", area: "Trend", arc: "Breakdown", circle: "Scatter plot", rect: "Heatmap", boxplot: "Distribution" })[kind] || "Chart";
  }
  return ({ chart: "Chart", flow: "Flow", table: "Table", stats: "Overview", checklist: "Checklist", steps: "Steps",
    availability: "Availability", choice: "Choice", grid: "Overview" })[e.type] || "View";
}

const DRAW = {
  table: (p) => <Block p={p} flush><TableNow columns={p.columns} rows={p.rows} /></Block>,
  stats: (p) => <><Head p={p} /><Stats items={p.items} /></>,
  chart: (p) => <Block p={p}><ChartNow {...p} /></Block>,
  plot: (p) => <Block p={p}><Held h={plotBox(p.spec)}><PlotView spec={p.spec} /></Held><Figures records={p.spec.data?.values} /></Block>,
  flow: (p) => <Block p={p}>{p.rows.length ? <Held h={flowBox(p.rows)}><FlowView links={p.rows} format={p.format} /></Held> : <p>{NONE}</p>}<Figures records={p.rows} /></Block>,
  list: (p) => <Block p={p}><ul className="tq-view-list">{p.items.map((x, i) => <li key={i}>{x}</li>)}</ul></Block>,
  steps: (p) => <Block p={p}><ol className="tq-view-list steps">{p.items.map((x, i) => <li key={i}><b>{i + 1}</b><span>{x}</span></li>)}</ol></Block>,
  checklist: (p) => <Checklist p={p} />,
  availability: (p, e, id) => <Block p={p}><Availability p={p} id={id} /></Block>,
  // ...words alone are words in the chat; given a title they are a card like the rest
  // ...`fold`: the page's own, never an agent's to send - its words wait behind their line
  text: (p) => (p.fold ? <details className="tq-view-fold" data-tq-fold=""><summary>{p.fold}</summary><Md text={p.text} /></details> : p.title || p.description ? <Block p={p}><Md text={p.text} /></Block> : <Md text={p.text} />),
  grid: (p) => <Head p={p} />,
  badge: (p) => <span className={`tq-view-badge ${p.variant || "default"}`} title={p.title || p.description || undefined}>{p.text}</span>,
  note: (p) => <Note p={p} />,
  button: (p, e, id) => <ViewButton p={p} on={e.on} id={id} />,
  slider: (p) => <Control type="slider" p={p} />, toggle: (p) => <Control type="toggle" p={p} />,
  select: (p) => <Control type="select" p={p} />, date: (p) => <Control type="date" p={p} />,
  choice: (p, e, id) => <Block p={{ ...p, title: p.title || p.label }}><Answer id={id} asked={p.label} options={p.options} /></Block>,
};
// an element, then its children: under it, side by side in a grid (stacking where the chat is narrow), and a run of badges and buttons on one line
const INLINE = new Set(["button", "badge"]);
const Node = ({ els, id }) => {
  const e = els[id], kids = e.children || [], cols = e.type === "grid" ? e.props.cols || Math.min(kids.length, 4) : 0;
  const cls = cols ? "tq-view-grid" : kids.every((k) => INLINE.has(els[k].type)) ? "tq-view-buttons" : "tq-view-kids";
  return <div className="tq-view-el" data-tq-view-el={e.type}>{DRAW[e.type](e.props, e, id)}
    {!!kids.length && <div className={cls} data-cols={cols || undefined}>{kids.map((k) => <Node key={k} els={els} id={k} />)}</div>}</div>;
};

class Guard extends React.Component {
  constructor(props) { super(props); this.state = { bad: false }; }
  static getDerivedStateFromError() { return { bad: true }; }
  componentDidCatch(err) { console.warn("view could not be drawn:", err); }
  render() { return this.state.bad ? <p className="tq-aui-hint" data-tq-view-failed="">This view could not be drawn here.</p> : this.props.children; }
}

// `taskId`: the task whose agent showed it - where his answers go. A view off a task draws its answer buttons greyed
// `booked`: the slot an invite beside the view holds (availability.bookedOf) - its grid bands and names that time, not a longer stretch
// ...A CARD'S WIDTH, WHATEVER IS IN IT (the owner, 2026-12-22: "nothing should be more than 70% unless it's real dashboard"): a grid of elements
// took the chat's whole width, and so did every report and idea laid out as one. A saved dashboard is drawn by its own card (.tq-dash-canvas)
export default function ViewSpec({ spec, taskId, was = null, booked = null }) {
  const [moved, setState] = useState(() => ({ ...(spec?.state || {}) })), [picks, setPicks] = useState({}), frame = useRef(null);
  // ...A FILTER'S PICK MOVES THE ROWS THEMSELVES (viewSpec.filtered), once, for every element drawn from them and every figure worked out over them
  const filters = useMemo(() => filtersOf(spec?.elements), [spec]), base = settled(moved, filters);
  const on = JSON.stringify(filters.filter((f) => base[f.key] !== ALL).map((f) => [f.col, base[f.key]]));
  const { rows, els } = useMemo(() => filtered(spec?.elements || {}, JSON.parse(on)), [spec, on]);
  const state = useMemo(() => ({ ...settled(moved, filters), [ROWS]: rows }), [moved, filters, rows]);
  // ...in the box it had with every row in it: fewer rows never pull the chat up under his pointer
  const hold = () => { if (filters.length && on === "[]" && frame.current) frame.current.style.minHeight = `${frame.current.offsetHeight}px`; };
  useLayoutEffect(() => { if (on === "[]" && frame.current) frame.current.style.minHeight = ""; }, [on]);
  const answering = !!(spec && taskId && spec.id && asks(spec.elements));
  // ...what he answered already, so the view drawn again (a reload, the phone) shows his pick, never the buttons lit again
  useEffect(() => { if (!answering) return undefined;
    let on = true; api.get(`/api/tasks/${taskId}/view-answers`).then(({ data }) => on && setPicks((p) => ({ ...(data?.[spec.id] || {}), ...p }))).catch(() => {});
    return () => { on = false; }; }, [answering, taskId, spec?.id]);
  const ctx = useMemo(() => ({ state, filters, picks, was, booked, set: (k, v) => { hold(); setState((s) => ({ ...s, [k]: v })); },
    answer: answering ? async (el, pick, asked) => {
      try { await api.post(`/api/tasks/${taskId}/view-answer`, { view: spec.id, el, pick, asked }); setPicks((p) => ({ ...p, [el]: pick })); }
      catch (e) { const d = String(e?.response?.data?.detail || "");      // ...answered already (a second tab): the first pick is what stands
        if (e?.response?.status === 409) setPicks((p) => ({ ...p, [el]: d.replace(/^answered already:\s*/, "") })); else throw e; }
    } : null }), [state, filters, on, picks, was, booked, answering, taskId, spec?.id]);
  if (!spec) return null;
  return <Guard><ViewCtx.Provider value={ctx}><Artifact as="section" frameRef={frame} className="tq-dash tq-view" data-tq-view="" data-tq-view-skip="" aria-label={spec.title || "A view from the agent"}>
    {/* ...A TICKET'S BAND OVER IT (docs/card-design-d): its kind in small caps, its title in the display face - its blocks the card's whole width */}
    {spec.title && <header className="tq-tk-headband" data-tq-stub=""><b data-tq-kind="">{viewLabel(spec.elements[spec.root])}</b><h3 className="tq-view-title">{spec.title}</h3></header>}
    <Node els={els} id={spec.root} />
  </Artifact></ViewCtx.Provider></Guard>;
}
