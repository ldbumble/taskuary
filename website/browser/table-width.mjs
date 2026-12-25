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
    import HeldSteps from "./src/HeldSteps.jsx";
    import {ThemeProvider} from "@mui/material/styles";
    import {createAppTheme} from "./src/theme.jsx";
    import {ReviewCard} from "./src/Artifact.jsx";
    import ViewSpec from "./src/ViewSpec.jsx";
    import {ideaView, reportView} from "./src/madeTask.js";
    import TurnFiles from "./src/TurnFiles.jsx";
    import {normalise} from "./src/viewSpec.js";
    const file = (name, preview, type) => [{id:"output:"+name,path:name,name,kind:"output",preview,content_type:type,size:20480,url:"/x/"+name}];
    const rows = {type:"table",props:{columns:["Vendor","Spend"],rows:[["Payworth",1200],["Trainly",300]]}};
    const grid = normalise({title:"Vendor spend",root:"g",elements:{g:{type:"grid",props:{cols:"2"},children:["a","b"]},a:rows,b:rows}});
    const command = "print " + "sample ".repeat(44);
    const text = ["Here are the details. ".repeat(42), "", "~~~", command, "~~~", "", "| Location | What the team sees |", "|---|---|",
      ...Array.from({length: 12}, (_,i) => "| **Site " + i + "** | The welcome letter contains a link and a long " + "identifier".repeat(6) + " |"),
      "", "More details below."].join("\\n");
    const root = createRoot(document.querySelector("main"));
    const theme = createAppTheme();
    window.draw = (busy = false) => root.render(<ThemeProvider theme={theme}><div className="tq-aui-agent-body">
      <ReviewCard kind="email" id="1" label="Update on the weekly report" word="Email"
        facts={[{label:"To",value:"Sam Example"}, {label:"Cc",value:"Pat Example"}]}
        fields={[{key:"body",type:"text",label:"Body",value:"Hello,\\n\\n"+("The report shows the totals for the team. ".repeat(6)+"\\n\\n").repeat(3)+"Thanks,\\nSam"}]}
        press={[{id:"send",tone:"p",label:busy ? "Sending..." : "Send",spin:busy,run:() => window.draw(true)}]} />
      <HeldSteps reviews={[{ReviewId:2,TaskId:1,Kind:"action",Status:"pending",DraftText:JSON.stringify({
        action:"shell_act",sid:"a",command,what:"Review the report",why:"The agent needs access",cwd:"/work"})}]} />
      <LocalFiles.Provider value={{tid:1}}><Md text={text} data-tq-words=""/><AgentSteps data={{steps:[{id:1,kind:"run",summary:"Ran "+command,code:command,status:"done",detail:command}]}}/></LocalFiles.Provider>
      <LocalFiles.Provider value={{tid:1}}>
        <div data-report=""><ViewSpec spec={reportView("# Weekly report\\n\\n| Team | Result |\\n|---|---|\\n| Support | Complete |", "Weekly report").spec} /></div>
        <div data-idea=""><ViewSpec spec={ideaView({title:"Renewals",action:{type:"note",why:"Two renewals land in one week. ".repeat(12)}})} /></div>
      </LocalFiles.Provider>
      <LocalFiles.Provider value={{tid:1}}><ViewSpec spec={grid} /><TurnFiles files={file("spend.html","page","text/html")} /><TurnFiles files={file("spend.csv","table","text/csv")} /></LocalFiles.Provider>
      <div className="tq-dash-canvas tq-turn-frame tq-turn-wide" data-tq-dash-canvas="">Dashboard</div>
    </div><div className="tq-aui-message tq-aui-user"><div className="tq-aui-user-bubble">{command.repeat(3)}</div></div></ThemeProvider>);
    window.draw();
  ` },
  bundle: true, write: false, loader: { ".css": "empty" },
  define: { "process.env.NODE_ENV": '"production"', "import.meta": "{}" },
});
const browser = await puppeteer.launch({ executablePath: process.env.CHROME_PATH });
try {
  const page = await browser.newPage();
  page.on("pageerror", e => console.error(e.message));
  await page.setViewport({ width: 1366, height: 768 });
  await page.setContent('<main class="tq-aui-viewport" style="font-family:Arial;padding:0;--tq-working-row:0px;--tq-step-gap:0px"></main>');
  for (const css of ["appTheme", "generalWorkspace", "agentStepRows", "ticket", "viewSpec", "dashboard/dashboard"])
    await page.addStyleTag({content: await readFile("src/" + css + ".css", "utf8")});
  const recorder = await record(page, path.join(dir, "frames"));
  const readings = [];
  try {
    await page.addScriptTag({content: bundle.outputFiles[0].text});
    await page.waitForSelector(".tq-words-table", {timeout: 5000});
    await page.click(".tq-aui-step summary");
    for (const width of [1306, 1100, 900, 390, 1306]) {
      await page.$eval("main", (el, w) => el.style.width = w + "px", width);
      await new Promise(resolve => setTimeout(resolve, 300));
      readings.push(await page.evaluate(() => {
        const rect = s => document.querySelector(s).getBoundingClientRect();
        return { chat: document.querySelector("main").clientWidth, card: rect(".tq-tk").width,
          emailH: rect(".tq-tk").height, commandH: rect("[data-tq-held-steps]").height,
          bodyFont: getComputedStyle(document.querySelector("[data-tq-sent-text]")).fontSize,
          step: rect(".tq-aui-step").width, prose: rect("[data-tq-words] p").width,
          code: rect("[data-tq-words] pre").width, bubble: rect(".tq-aui-user-bubble").width,
          detail: rect(".tq-aui-step pre").right - rect(".tq-aui-step").left,
          table: rect(".tq-words-table").width, dashboard: rect(".tq-dash-canvas").width,
          reportTable: rect("[data-report] .tq-words-table").width, reportBody: rect("[data-report] h1").width,
          report: rect("[data-report] .tq-turn-frame").width, idea: rect("[data-idea] .tq-turn-frame").width,
          frames: [...document.querySelectorAll(".tq-aui-agent-body .tq-turn-frame:not(.tq-dash-canvas)")].map(e => e.getBoundingClientRect().width),
          grid: rect("[aria-label='Vendor spend']").width, page: rect(".tq-turn-page").width,
          body: rect(".tq-aui-agent-body").width - 6, rows: document.querySelector(".tq-words-table").querySelectorAll("tbody tr").length };
      }));
      const { reportTable, reportBody, report, idea, card, grid, page: made, frames } = readings.at(-1);
      assert.deepEqual([grid, made], [card, card], "A grid an agent draws and a page it built are a card's width too");
      assert.ok(frames.length >= 8 && Math.max(...frames) <= card, `Nothing but a saved dashboard is wider than a card: ${frames}`);
      assert.deepEqual([report, idea], [card, card], "A report and an Advisor idea are a card's width; only a dashboard is wider");
      assert.equal(reportTable, reportBody, "A nested table fills the report's content area");
    }
    const send = ".tq-tk [data-tq-press=send]";
    const button = () => page.$eval(send, el => {
      const css = getComputedStyle(el), band = getComputedStyle(el, "::after");
      return { color: css.backgroundColor, w: el.offsetWidth, busy: el.getAttribute("aria-busy"), disabled: el.disabled,
        name: band.animationName, direction: band.animationDirection, label: el.getAttribute("aria-label"), ink: css.webkitTextFillColor };
    });
    const idle = await button();
    await page.click(send);
    await page.waitForSelector(send + "[aria-busy=true]");
    const pending = await button();
    assert.equal(pending.color, idle.color);
    assert.equal(pending.w, idle.w);
    assert.ok(pending.disabled && pending.label === "Sending...");
    assert.equal(pending.name, "tq-busy-sweep");
    assert.equal(pending.direction, "alternate");
    assert.notEqual(pending.ink, "rgba(0, 0, 0, 0)", "its label stays readable under the sweep");
    await new Promise(resolve => setTimeout(resolve, 2400));
    await page.emulateMediaFeatures([{name:"prefers-reduced-motion", value:"reduce"}]);
    const still = await button();
    assert.equal(still.name, "none");
    assert.equal(still.ink, pending.ink);
    await page.evaluate(() => window.draw(false));
    await page.waitForSelector(send + ":enabled");
    assert.equal((await button()).name, "none");
  } finally { await recorder.stop(); }
  console.log(dir, readings);
  for (const r of readings) {
    assert.ok(Math.abs(r.card - Math.min(r.body, cardPx(r.chat))) < 1);
    assert.equal(r.table, r.card);
    assert.equal(r.step, r.card);
    assert.equal(r.bodyFont, "13px");
    if (r.chat >= 900) assert.ok(r.emailH <= 512 && r.commandH <= 320);
    assert.ok(r.detail > 0 && r.detail <= r.card);
    assert.ok(r.prose <= r.card && r.code <= r.card);
    assert.ok(Math.abs(r.bubble - Math.max(r.chat * 0.5, Math.min(r.chat * 0.7, 300))) < 1);
    assert.equal(r.dashboard, r.body);
    assert.equal(r.rows, 12);
  }
} finally { await browser.close(); }

