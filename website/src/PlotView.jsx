// A PLOT THE AGENT SHOWED (viewspec `plot`): its Vega-Lite spec compiled and drawn by Vega as SVG, in the app's own palette and type (the
// dashboards' --d-* colours, light or dark as the app is), hover reading any mark. Loaded only when a view holds one (ViewSpec.jsx's lazy
// import), so no page and no task open carries it. Safe as the server checked it (viewspec._vl): its data inline, and here nothing it draws
// can load anything (the loader refuses every load) and its expressions run in Vega's interpreter - never eval, never new Function.
import React, { useEffect, useRef, useState } from "react";
import { View, parse, loader as vegaLoader } from "vega";
import { compile } from "vega-lite";
import { expressionInterpreter } from "vega-interpreter";
import { Handler } from "vega-tooltip";
import { plotBinds, plotBox } from "./viewSpec.js";

const refuse = () => Promise.reject(new Error("a plot loads nothing"));
const LOADER = { ...vegaLoader(), load: refuse, sanitize: refuse, http: refuse, file: refuse };

// the app's palette, read off the view's own frame (.tq-dash), so a theme switch redraws it in the other one - each colour as the browser
// works it out (a view's grid is a color-mix of its ink and surface), so Vega is handed plain rgb
function configOf(el) {
  const frame = el.closest(".tq-dash") || el, cs = getComputedStyle(frame), probe = document.createElement("i");
  probe.style.display = "none"; frame.append(probe);
  const v = (n, d) => { probe.style.color = ""; probe.style.color = `var(${n}, ${d})`; return getComputedStyle(probe).color || d; };
  const ink = v("--d-ink", "#262521"), ink2 = v("--d-ink2", "#4d4a43"), muted = v("--d-muted", "#6e685f"), grid = v("--d-grid", "#eeeae4"), axis = v("--d-axis", "#d3ccc0");
  const series = [1, 2, 3, 4, 5, 6].map((i) => v(`--d-s${i}`, "#3f77b3")), font = cs.fontFamily || "sans-serif";
  const text = { labelColor: muted, titleColor: ink2, labelFont: font, titleFont: font, labelFontSize: 11, titleFontSize: 11, titleFontWeight: 600 };
  probe.remove();
  return {
    background: null, font, view: { stroke: null }, padding: 4,
    range: { category: series, ordinal: { scheme: "blues" } },
    mark: { color: series[0] }, bar: { color: series[0] }, line: { color: series[0], strokeWidth: 2 }, area: { color: series[0], opacity: 0.25 },
    point: { color: series[0] }, rule: { color: axis }, text: { color: ink, font },
    axis: { ...text, gridColor: grid, domainColor: axis, tickColor: axis, labelPadding: 4 },
    legend: { ...text, orient: "bottom", symbolType: "circle" },
    title: { color: ink, font, fontSize: 13, fontWeight: 600, anchor: "start" },
    header: { labelColor: ink2, titleColor: ink2, labelFont: font, titleFont: font },
  };
}
// a mark's tooltip as words in a small table - never a picture (vega-tooltip's own formatter draws an `image` field as an <img>, a load)
const esc = (x) => String(x).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const said = (v) => (v && typeof v === "object" ? `<table>${Object.entries(v).filter(([k]) => k !== "image").map(([k, x]) => `<tr><td class="key">${esc(k)}</td><td class="value">${esc(x && typeof x === "object" ? JSON.stringify(x) : x)}</td></tr>`).join("")}</table>` : esc(v));
const dark = () => document.documentElement.dataset.theme === "dark";
// ...as wide as its card, where the spec gives no width of its own and one width can fill it
const fills = (s) => s.width == null && !["hconcat", "vconcat", "concat", "facet", "repeat"].some((k) => k in s);

export default function PlotView({ spec }) {
  const ref = useRef(null), [err, setErr] = useState(""), [theme, setTheme] = useState(0);
  // ...redrawn when the app's theme changes, so its colours are the theme's
  useEffect(() => { const mo = new MutationObserver(() => setTheme((n) => n + 1));
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme", "class"] }); return () => mo.disconnect(); }, []);
  useEffect(() => {
    const el = ref.current; if (!el) return undefined;
    let view = null, gone = false;
    try {
      // Include the axes and legend inside the reserved height. Otherwise the last labels sit below a scrollbar.
      const fitHeight = Number.isFinite(spec.height) && !spec.encoding?.row && !spec.encoding?.column;
      const fit = { width: "container", ...(fitHeight ? { height: plotBox(spec) - plotBinds(spec) } : {}),
        autosize: { type: fitHeight ? "fit" : "fit-x", contains: "padding", resize: true } };
      const vl = { ...spec, ...(fills(spec) ? fit : {}), config: { ...configOf(el), ...(spec.config || {}) } };
      const vg = compile(vl).spec;
      view = new View(parse(vg, null, { ast: true }), { expr: expressionInterpreter, loader: LOADER, renderer: "svg", container: el, hover: true,
        tooltip: new Handler({ theme: dark() ? "dark" : "light", formatTooltip: said }).call, logLevel: 0 });
      view.runAsync().then(() => !gone && setErr("")).catch((e) => !gone && setErr(String(e?.message || e)));
    } catch (e) { setErr(String(e?.message || e)); }
    return () => { gone = true; view?.finalize(); };
  }, [spec, theme]);
  // ...IN THE BOX ITS WAIT HELD (viewSpec.plotBox), drawn or not: what Vega draws is laid in it, never the box grown to it
  return <div className="tq-view-plot" data-tq-view-plot="" style={{ height: plotBox(spec), overflow: "auto" }}>
    {err ? <div className="tq-view-err" role="note">This plot could not be drawn: {err}</div>
      : <div ref={ref} className="tq-view-plot-draw" style={{ width: "100%" }} />}
  </div>;
}
