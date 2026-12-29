// Run from website with node browser/connection-tabs.mjs. No backend or credentials.
import assert from "node:assert/strict";
import { build } from "esbuild";
import puppeteer from "puppeteer-core";

const bundle = await build({
  stdin: { resolveDir: process.cwd(), loader: "jsx", contents: `
    import React from "react";
    import { createRoot } from "react-dom/client";
    import ConnectionTabs from "./src/ConnectionTabs.jsx";
    const connectors = ["GitHub", "Taskuary-Github", "GitHub tools", "Office", "Office"].map((Name,i) => ({
      ConnectorId:i+1, Type:["github","github","tools","mail","mail"][i], Name, Active:i!==2, HasSecret:true,
      State:i===2 ? null : {state:"connected",line:"Connected"}
    }));
    const sources = ["example/FanApp","example/TopE","personal/taskuary","Personal/Taskuary"].map((Address,i) => ({
      Address, Channel:"github", Active:true, ConnectorId:i===2 ? 2 : 1
    }));
    function Example() {
      const [id, select] = React.useState(2);
      const [preferred, setPreferred] = React.useState(0);
      window.select = select;
      const conn = connectors[id-1];
      const ways = id>3 ? null : { API: id===3 ? connectors[0] : conn, MCP:connectors[2] };
      return <ConnectionTabs conn={conn} connectors={connectors} ways={ways} onSelect={select}
        sources={sources.map(s => ({...s, GitHubRoute:{ preferred:s.Address.toLowerCase()==="personal/taskuary" ? preferred : 0,
          selected:preferred }}))}
        onRoute={(repo,cid,old) => {
          if (repo !== "personal/taskuary" || old !== preferred) throw Error();
          setPreferred(cid);
        }}>
        <h2>{conn.Name}</h2><output>{id}</output>
      </ConnectionTabs>;
    }
    createRoot(document.body.appendChild(document.createElement("main"))).render(<Example />);
  ` }, bundle:true, write:false, outdir:"fixture", define:{"process.env.NODE_ENV":'"production"'}
});
const browser = await puppeteer.launch(process.env.CHROME_PATH ? {executablePath:process.env.CHROME_PATH} : {channel:"chrome"});
try {
  const page = await browser.newPage();
  await page.setContent('<style>body{font:14px system-ui;background:#fffdfb;margin:20px}main{max-width:980px;margin:auto}</style>');
  for (const file of bundle.outputFiles) {
    if (file.path.endsWith(".css")) await page.addStyleTag({content:file.text});
    else await page.addScriptTag({content:file.text});
  }
  const check = async id => {
    await page.waitForFunction(id => document.querySelector("output")?.textContent === String(id), {}, id);
    assert.ok(await page.evaluate(() => [...document.querySelectorAll('[role=tablist]')].every(row => {
      const chosen = row.querySelectorAll('[aria-selected=true]');
      return chosen.length === 1 && document.getElementById(chosen[0].getAttribute("aria-controls")).getAttribute("aria-labelledby") === chosen[0].id;
    })));
  };
  await check(2);
  assert.equal(await page.$eval('[aria-selected=true] .ct-detail', el => el.textContent), "personal/taskuary");
  assert.match(await page.$eval(".ct-overlap", el => el.textContent), /Choose a connection before writing/);
  await page.click(".ct-route [role=combobox]");
  await page.waitForSelector('[role=option][data-value="2"]'); await page.click('[role=option][data-value="2"]');
  await page.waitForFunction(() => !document.querySelector("[role=listbox]"));
  await page.click(".ct-route button");
  await page.waitForFunction(() => document.querySelector(".ct-route").textContent.includes("Using Taskuary-Github"));
  for (const width of [1060, 360]) {
    await page.setViewport({width,height:430});
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    if (process.env.TABS_SHOT) await page.screenshot({path:process.env.TABS_SHOT + width + ".png"});
  }
  await page.click('[data-tq-tab="MCP"]');
  await check(3);
  assert.equal(await page.$(".ct-overlap"), null);
  assert.equal(await page.$(".ct-accounts"), null);
  await page.keyboard.press("ArrowLeft");
  await check(2);
  await page.click('[data-tq-tab="GitHub"]');
  await check(1);
  assert.equal(await page.$eval(".ct-route input", el => el.value), "2");
  await page.keyboard.press("End");
  await check(2);
  await page.evaluate(() => window.select(4));
  await check(4);
  assert.equal(await page.$(".ct-method"), null);
  await page.click('[data-tq-tab="Office #5"]');
  await check(5);
  console.log("Passed connection tabs, method switching, keyboard, duplicate names and narrow layout");
} finally { await browser.close(); }
