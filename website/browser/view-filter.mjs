// From website, run with CHROME_PATH pointing to Chromium. A filter in a view the agent showed, picked in: rows, chart, plot and tiles follow it,
// the card keeps its height, and a view kept from before with a control nothing reads opens without it.
import assert from "node:assert/strict";
import { mkdtemp, readFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { build } from "esbuild";
import puppeteer from "puppeteer-core";

const dir = await mkdtemp(path.join(tmpdir(), "taskuary-filter-"));
const bundle = await build({
  stdin: { loader: "jsx", resolveDir: process.cwd(), contents: `
    import React from "react"; import { createRoot } from "react-dom/client"; import { ThemeProvider } from "@mui/material/styles";
    import { createAppTheme } from "./src/theme.jsx"; import ViewSpec from "./src/ViewSpec.jsx"; import { normalise } from "./src/viewSpec.js";
    const rows = [["Erin Blake","Basic","Referral",12],["Ray Colton","Plus","Website",8],["Gail Moreno","Basic","Website",5]].map(([Contact,Plan,Source,Hours]) => ({Contact,Plan,Source,Hours}));
    const n = (label, src) => ({label, value:{$expr:src}});
    const spec = (select, plot = true) => normalise({title:"Accounts",root:"g",elements:{
      g:{type:"grid",props:{cols:1},children:["f","s","k","c",...(plot ? ["p"] : []),"t"]}, f:{type:"select",props:{label:"Plan",...select}},
      s:{type:"select",props:{label:"Source",column:"Source"}},
      k:{type:"stats",props:{items:[n("Accounts","count()"),n("Hours","sum(hours)"),n("Basic","count(plan == 'Basic')"),{label:"Goal",value:40}]}},
      c:{type:"chart",props:{title:"Hours by contact",rows,x:"Contact",y:"Hours"}},
      p:{type:"plot",props:{title:"Accounts by plan",spec:{data:{values:rows},height:120,mark:"bar",encoding:{y:{field:"Plan",type:"nominal"},x:{aggregate:"count",type:"quantitative"}}}}},
      t:{type:"table",props:{title:"Accounts",rows}}}});
    createRoot(document.querySelector("main")).render(<ThemeProvider theme={createAppTheme()}><div className="tq-aui-agent-body">
      <div id="new"><ViewSpec spec={spec({column:"Plan"})} /></div>
      <div id="old"><ViewSpec spec={spec({value:"status",options:["All","Basic (waiting)"]}, false)} /></div></div></ThemeProvider>);
  ` },
  bundle: true, write: false, loader: { ".css": "empty" }, define: { "process.env.NODE_ENV": '"production"', "import.meta": "{}" },
});
const browser = await puppeteer.launch({ executablePath: process.env.CHROME_PATH });
try {
  const page = await browser.newPage(), errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.setViewport({ width: 1100, height: 1000 });
  await page.setContent('<main class="tq-aui-viewport" style="font-family:Arial"></main>');
  for (const css of ["appTheme", "generalWorkspace", "ticket", "viewSpec", "dashboard/dashboard"]) await page.addStyleTag({ content: await readFile("src/" + css + ".css", "utf8") });
  await page.addScriptTag({ content: bundle.outputFiles[0].text });
  await page.waitForSelector("#new .tq-view-plot svg");
  const rest = () => new Promise((ok) => setTimeout(ok, 900));
  const read = () => page.evaluate(() => { const all = (s) => [...document.querySelectorAll("#new " + s)];
    return { rows: all(".tq-view-table tbody tr").map((r) => r.cells[0].textContent), tiles: all("[data-tq-view-value]").map((e) => e.textContent),
      bars: all(".tq-dash-bars .bar").length, plot: all(".tq-view-plot .mark-rect path").length, height: document.querySelector("#new [data-tq-view]").offsetHeight }; });
  const pick = async (label, value) => { await page.click(`#new [data-tq-view-control="column:${label}"] [role=combobox]`); await page.waitForSelector("[role=listbox]");
    const said = await page.$$eval("[role=option]", (os, v) => { const t = os.map((o) => o.textContent); os.find((o) => o.textContent === v).click(); return t; }, value);
    await page.waitForFunction(() => !document.querySelector("[role=listbox]")); await rest(); return said; };
  await rest();
  const all = await read(); await page.screenshot({ path: path.join(dir, "all.png"), fullPage: true });
  assert.deepEqual([all.rows.length, all.tiles, all.bars, all.plot], [3, ["3", "25", "2", "40"], 3, 2]);
  assert.deepEqual(await pick("plan", "Basic"), ["All", "Basic", "Plus"]);
  const some = await read(); await page.screenshot({ path: path.join(dir, "picked.png"), fullPage: true });
  assert.deepEqual(some, { rows: ["Erin Blake", "Gail Moreno"], tiles: ["2", "17", "2", "40"], bars: 2, plot: 1, height: all.height });
  await pick("plan", "Plus"); await pick("source", "Referral");
  const none = await read(); await page.screenshot({ path: path.join(dir, "none.png"), fullPage: true });
  assert.deepEqual(none, { rows: ["No rows match"], tiles: ["0", "0", "0", "40"], bars: 0, plot: 0, height: all.height });
  await pick("plan", "All"); await pick("source", "All"); assert.deepEqual(await read(), all);
  assert.deepEqual(await page.$$eval("#old [data-tq-view-control]", (es) => es.map((e) => e.dataset.tqViewControl)), ["column:source"], "a control nothing reads is not drawn");
  assert.deepEqual(errors, []);
  console.log(dir, all, some, none);
} finally { await browser.close(); }
