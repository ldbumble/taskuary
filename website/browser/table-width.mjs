// From website, run with CHROME_PATH pointing to Chromium. Exercise the real Markdown renderer.
import assert from "node:assert/strict";
import { mkdtemp, readFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { build } from "esbuild";
import puppeteer from "puppeteer-core";
import { cardPx } from "../src/chatLayout.js";
import { record } from "./recorder.mjs";

const dir = await mkdtemp(path.join(tmpdir(), "taskuary-table-"));
const bundle = await build({
  stdin: { loader: "jsx", resolveDir: process.cwd(), contents: `
    import React from "react";
    import {createRoot} from "react-dom/client";
    import {LocalFiles, Md} from "./src/md.jsx";
    import {AgentSteps} from "./src/AgentStepRows.jsx";
    import {ReviewCard} from "./src/Artifact.jsx";
    const command = "print " + "sample ".repeat(44);
    const text = ["Here are the details. ".repeat(42), "", "~~~", command, "~~~", "", "| Location | What the team sees |", "|---|---|",
      ...Array.from({length: 12}, (_,i) => "| **Site " + i + "** | The welcome letter contains a link and a long " + "identifier".repeat(6) + " |"),
      "", "More details below."].join("\\n");
    createRoot(document.querySelector("main")).render(<><div className="tq-aui-agent-body">
      <ReviewCard kind="email" id="1" fields={[{key:"subject", type:"line", label:"Subject", value:"Review"}]} />
      <LocalFiles.Provider value={{tid:1}}><Md text={text} data-tq-words=""/><AgentSteps data={{steps:[{id:1,kind:"run",summary:"Ran "+command,code:command,status:"done",detail:command}]}}/></LocalFiles.Provider>
      <div className="tq-dash-canvas tq-turn-frame tq-turn-wide" data-tq-dash-canvas="">Dashboard</div>
    </div><div className="tq-aui-message tq-aui-user"><div className="tq-aui-user-bubble">{command.repeat(3)}</div></div></>);
  ` },
  bundle: true, write: false, loader: { ".css": "empty" },
  define: { "process.env.NODE_ENV": '"production"', "import.meta": "{}" },
});
const browser = await puppeteer.launch({ executablePath: process.env.CHROME_PATH });
try {
  const page = await browser.newPage();
  page.on("pageerror", e => console.error(e.message));
  await page.setViewport({ width: 1420, height: 850 });
  await page.setContent('<main class="tq-aui-viewport" style="font-family:Arial;padding:0;--tq-working-row:0px;--tq-step-gap:0px"></main>');
  for (const css of ["appTheme", "generalWorkspace", "agentStepRows", "ticket", "viewSpec", "dashboard/dashboard"])
    await page.addStyleTag({content: await readFile("src/" + css + ".css", "utf8")});
  const recorder = await record(page, path.join(dir, "frames"));
  const readings = [];
  try {
    await page.addScriptTag({content: bundle.outputFiles[0].text});
    await page.waitForSelector(".tq-words-table", {timeout: 5000});
    await page.click(".tq-aui-step summary");
    for (const width of [1306, 900, 390, 1306]) {
      await page.$eval("main", (el, w) => el.style.width = w + "px", width);
      await new Promise(resolve => setTimeout(resolve, 300));
      readings.push(await page.evaluate(() => {
        const rect = s => document.querySelector(s).getBoundingClientRect();
        return { chat: document.querySelector("main").clientWidth, card: rect(".tq-tk").width,
          step: rect(".tq-aui-step").width, prose: rect("[data-tq-words] p").width,
          code: rect("[data-tq-words] pre").width, bubble: rect(".tq-aui-user-bubble").width,
          detail: rect(".tq-aui-step pre").right - rect(".tq-aui-step").left,
          table: rect(".tq-words-table").width, dashboard: rect(".tq-dash-canvas").width,
          body: rect(".tq-aui-agent-body").width - 6, rows: document.querySelectorAll(".tq-words-table tbody tr").length };
      }));
    }
  } finally { await recorder.stop(); }
  console.log(dir, readings);
  for (const r of readings) {
    assert.ok(Math.abs(r.card - Math.min(r.body, cardPx(r.chat))) < 1);
    assert.equal(r.table, r.card);
    assert.equal(r.step, r.card);
    assert.ok(r.detail > 0 && r.detail <= r.card);
    assert.ok(r.prose <= r.card && r.code <= r.card);
    assert.ok(Math.abs(r.bubble - r.chat * 0.7) < 1);
    assert.equal(r.dashboard, r.body);
    assert.equal(r.rows, 12);
  }
} finally { await browser.close(); }

