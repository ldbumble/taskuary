// WHERE IT WENT (viewspec `flow`): a Sankey - each node a bar as tall as what passes through it, each link a band as wide as its value, from
// sources on the left to outcomes on the right; hover a band or a node to read its amount. Laid out by d3-sankey, drawn as SVG in the
// dashboards' palette (--d-*). Loaded only when a view holds one (ViewSpec.jsx's lazy import)
import React, { useLayoutEffect, useMemo, useRef, useState } from "react";
import { sankey, sankeyLinkHorizontal, sankeyJustify } from "d3-sankey";
import { fmtAs, nodesOf } from "./viewSpec.js";
import { fmtNum } from "./reportRows.js";

const H_NODE = 26, H_MIN = 140;
export function layout(links, w, h) {
  const names = nodesOf(links), at = Object.fromEntries(names.map((n, i) => [n, i]));
  return sankey().nodeWidth(10).nodePadding(10).nodeAlign(sankeyJustify).extent([[1, 4], [w - 1, h - 4]])({
    nodes: names.map((name) => ({ name })), links: links.map((l) => ({ source: at[l.source], target: at[l.target], value: l.value })) });
}

export default function FlowView({ links, format }) {
  const ref = useRef(null), [w, setW] = useState(560);
  useLayoutEffect(() => { const el = ref.current; if (!el) return undefined;
    const fit = () => setW(Math.max(240, el.clientWidth || 560)); fit();
    if (typeof ResizeObserver !== "function") return undefined;
    const ro = new ResizeObserver(fit); ro.observe(el); return () => ro.disconnect(); }, []);
  const count = nodesOf(links).length, h = Math.max(H_MIN, Math.min(480, count * H_NODE));
  const g = useMemo(() => layout(links, w, h), [links, w, h]);
  const f = (n) => (format ? fmtAs(n, format) : fmtNum(n, (String(n).split(".")[1] || "").length));
  const color = (n) => `var(--d-s${(n.index % 6) + 1})`, path = sankeyLinkHorizontal(), mid = w / 2;
  return <div ref={ref} className="tq-view-flow" data-tq-view-flow="">
    <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} role="img" aria-label={`A flow of ${links.length} links`}>
      <g fill="none">{g.links.map((l, i) => <path key={i} d={path(l)} stroke={color(l.source)} strokeOpacity={0.32} strokeWidth={Math.max(1, l.width)} className="link">
        <title>{`${l.source.name} → ${l.target.name}: ${f(l.value)}`}</title></path>)}</g>
      <g>{g.nodes.map((n) => <g key={n.name}>
        <rect x={n.x0} y={n.y0} width={n.x1 - n.x0} height={Math.max(1, n.y1 - n.y0)} fill={color(n)} rx={2}><title>{`${n.name}: ${f(n.value)}`}</title></rect>
        <text x={n.x0 < mid ? n.x1 + 6 : n.x0 - 6} y={(n.y0 + n.y1) / 2} dy="0.35em" textAnchor={n.x0 < mid ? "start" : "end"}>
          {n.name}<tspan className="v"> {f(n.value)}</tspan></text></g>)}</g>
    </svg>
  </div>;
}
