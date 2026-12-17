import React, { useState } from "react";
import { Card } from "./charts.jsx";
import { comparePeriods, matrix, timeline } from "./periods.js";
import { itemLink } from "./slice.js";
import { DASH } from "../words.js";
import "./insights.css";

const day = iso => new Date(iso + "T12:00:00").toLocaleDateString("en-US", { month: "short", day: "numeric" });
const span = b => b.start === b.end ? day(b.start) : day(b.start) + " – " + day(b.end);
const amount = (c, v) => v == null ? "–" : c.fmt(v) + (c.unit && c.unit !== "$" ? " " + c.unit : "");
const empty = <div className="tq-dash-none">{DASH.no_rows}</div>;

function DataTable({ headings, rows }) {
  return <div className="di-scroll"><table><thead><tr>{headings.map((h,i) => <th key={i} scope="col">{h}</th>)}</tr></thead>
    <tbody>{rows.map((row,i) => <tr key={i}>{row.map((v,j) => <td key={j}>{v}</td>)}</tr>)}</tbody></table></div>;
}

export function Heatmap({ c, rows, date, days, now, onDrill, stale }) {
  const [tip, hover] = useState("");
  const m = matrix(rows, c, date, days, now);
  if (!m) return <Card c={c} w={c.w} stale={stale}>{empty}</Card>;
  const { series, bins, peak, step } = m;
  const strongest = series.flatMap(g => g.cells.map((p,i) => ({ ...p, key:g.key, bin:bins[i] })))
    .find(p => peak > 0 && Math.abs(p.value) === peak);
  const describe = p => [p.key, span(p.bin), amount(c,p.value)].join(" · ");
  const table = <DataTable headings={[c.x, ...bins.map(span), "Total"]}
    rows={series.map(g => [g.key, ...g.cells.map(p => amount(c,p.value)), amount(c,g.value)])} />;
  return <Card c={c} w={c.w} stale={stale} table={table} className="di-map">
    <div className="di-caption">
      <span>{step === 1 ? "Daily totals" : "Up to " + step + " days per column"}</span>
      {strongest && <button type="button" className="di-peak" onClick={() => onDrill({ title: describe(strongest), rows: strongest.rows })}>
        Peak · {describe(strongest)}</button>}
    </div>
    <div className="di-readout" aria-live="polite">{tip}</div>
    <div className="di-scroll"><div className="di-grid" style={{ "--cols": bins.length, minWidth: 148 + bins.length * 33 }}>
      <span />{bins.map(b => <small key={b.start} title={span(b)}>{day(b.start)}</small>)}<small>Total</small>
      {series.map(g => <React.Fragment key={g.key}>
        <b title={g.key}>{g.key}</b>
        {g.cells.map((p,i) => {
          const title = [g.key, span(bins[i]), amount(c,p.value)].join(" · ");
          const intensity = peak ? Math.abs(p.value || 0) / peak : 0;
          return <button key={i} type="button" disabled={!p.rows.length} aria-label={title} data-high={intensity > .63}
            style={{ "--heat": (p.rows.length ? 13 + 87 * intensity : 0) + "%", "--tone": p.value < 0 ? "#99472c" : "#17675f" }}
            onFocus={() => hover(title)} onBlur={() => hover("")} onPointerEnter={() => hover(title)} onPointerLeave={() => hover("")}
            onClick={() => onDrill({ title, rows: p.rows })}>{p.rows.length ? amount(c,p.value) : ""}</button>;
        })}
        <button type="button" className="di-total" aria-label={g.key + " total " + amount(c,g.value)}
          onClick={() => onDrill({ title: g.key, rows: g.rows })}>{amount(c,g.value)}</button>
      </React.Fragment>)}
    </div></div>
  </Card>;
}

export function Comparison({ c, all, date, days, now, onDrill, stale }) {
  const { series, hasPrior, max } = comparePeriods(all, c, date, days, now);
  const table = <DataTable headings={[c.x, "Current", "Previous", "Change"]}
    rows={series.map(g => [g.key, ...[g.value, g.was, g.change].map(v => amount(c,v))])} />;
  return <Card c={c} w={c.w} stale={stale} table={table} className="di-compare">
    {!series.length ? empty : <>
      <div className="di-caption">{!days ? "All available dates" : hasPrior ? <>Selected period <span>Previous {days} {days === 1 ? "day" : "days"}</span></> : "No earlier records for comparison"}</div>
      {series.map(g => <div className="di-pair" key={g.key}>
        <div><strong>{g.key}</strong>{g.change != null && <small>{g.change > 0 ? "+" : ""}{amount(c,g.change)}</small>}</div>
        {(hasPrior ? [false,true] : [false]).map(prior => {
          const value = prior ? g.was : g.value, rs = prior ? g.prior : g.rows;
          const title = [g.key, prior ? "Previous" : "Current"].join(" · ");
          return <button key={String(prior)} type="button" disabled={!rs.length} aria-label={title + " · " + amount(c,value)} title={title}
            onClick={() => onDrill({ title, rows: rs })}><span><i data-negative={value < 0 || undefined} style={{width: (max ? Math.abs(value || 0) * 100 / max : 0) + "%"}} /></span>{amount(c,value)}</button>;
        })}
      </div>)}
    </>}
  </Card>;
}

export function Timeline({ c, rows, date, onDrill, onOpen, stale }) {
  const groups = timeline(rows,date,c.limit);
  return <Card c={c} w={c.w} stale={stale} className="di-timeline">
    {!groups.length ? empty : groups.map(([key,records]) =>
      <details key={key} open><summary>{day(key)}<small>{records.length}</small></summary>
        {records.map((r,i) => {
          const go = itemLink(r), title = String(r[c.label] ?? "–");
          return <button key={i} type="button" onClick={() => go ? onOpen(go) : onDrill({ title, rows:[r] })}>
            <span>{title}</span>{c.meta && <small>{String(r[c.meta] ?? "")}</small>}
          </button>;
        })}
      </details>)}
  </Card>;
}
