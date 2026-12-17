import {record} from "./recorder.mjs";
import path from "node:path";
// Run from website with node browser/card-press-sql.mjs <output directory>. Synthetic drafts only.
import assert from "node:assert/strict";
import { build } from "esbuild";
import puppeteer from "puppeteer-core";

const bundle = await build({
  stdin: { resolveDir: process.cwd(), loader: "jsx", contents: `
    import React from "react";
    import { createRoot } from "react-dom/client";
    import ReviewDecision from "./src/ReviewDecision.jsx";
    import api from "./src/api";
    import "./src/ticket.css";
    const proposal = {action:"run_tool",type:"mssql",connector_id:3,query:Array.from({length:30},(_,i)=>"SELECT "+i+";").join("\\n"),why:"Check the report"};
    const row = {ReviewId:123,TaskId:7,Kind:"action",Status:"pending",DraftText:JSON.stringify(proposal)};
    const root = createRoot(document.querySelector("main"));
    api.post = async () => {window.draw("pressed");await new Promise(r=>setTimeout(r,750));return {data:{ok:true,status:"approved"}}};
    window.draw=(state)=>root.render(<ReviewDecision key={row.ReviewId} review={state==="done"?{...row,Status:"approved",FinalText:JSON.stringify({...proposal,result:{said:"Saved"}})}
      :state==="pressed"?{...row,view:{state:"pressed",presses:[]}}:{...row}} onChanged={()=>window.draw("done")}/>);
    window.fresh=()=>{row.ReviewId++;window.draw("waiting")};
    window.draw("waiting");
  ` }, bundle:true, write:false, outdir:"fixture", jsx:"automatic", define:{"process.env.NODE_ENV":'"production"', "import.meta":'{"env":{}}'},
  loader:{".woff2":"empty",".svg":"dataurl",".png":"dataurl"}
});
const browser = await puppeteer.launch(process.env.CHROME_PATH ? {executablePath:process.env.CHROME_PATH} : {channel:"chrome"});
try {
  const page = await browser.newPage();
  page.on("pageerror", e => console.error(e.message));
  await page.setContent("<style>body{font:14px system-ui;margin:12px}</style><main></main>");
  for (const file of bundle.outputFiles) {
    if (file.path.endsWith(".css")) await page.addStyleTag({content:file.text});
    else if (file.path.endsWith(".js")) await page.addScriptTag({content:file.text});
  }
  await page.waitForSelector("[data-tq-fold-press]",{timeout:4000});
  for (const mode of ["closed","open"]) {
    if(mode==="open") {
      await page.evaluate(()=>window.fresh());
      await new Promise(r=>setTimeout(r,300));
      await page.click("[data-tq-fold-press]");
    }
    await new Promise(r=>setTimeout(r,400));
    const film=await record(page,path.join(process.argv[2],mode),{fps:14,secs:10,mb:12});
    await page.evaluate(()=>{
      window.sizes=[]; window.raw=false;
      cancelAnimationFrame(window.measureFrame);
      function measure(){
        const c=document.querySelector("[data-tq-review-card]"), b=document.querySelector("[data-tq-fold-press]");
        const value=[c?.offsetHeight,c?.dataset.tqActState,b?.ariaExpanded,c?.querySelector("textarea")?.value?.length].join("/");
        if(window.sizes.at(-1)!==value)window.sizes.push(value);
        if (c?.textContent.includes('"run_tool"') || c?.querySelector("textarea")?.value?.includes('"run_tool"')) window.raw=true;
        window.measureFrame=requestAnimationFrame(measure);
      }
      measure();
    });
    const btn=await page.evaluateHandle(()=>[...document.querySelectorAll("button")].find(x=>x.textContent.includes("Approve")));
    if(!btn.asElement())throw Error(await page.evaluate(()=>document.body.innerText.slice(-160)));
    await btn.asElement().click();
    await new Promise(r=>setTimeout(r,1800));
    console.log(mode,await page.evaluate(()=>window.sizes),await page.evaluate(()=>document.body.innerText.slice(-90)));
    await film.stop({sheet:6});
    const {sizes,raw}=await page.evaluate(()=>({sizes:window.sizes,raw:window.raw}));
    assert.ok(sizes.some(s=>s.includes("/going/")) && sizes.some(s=>s.includes("/done/")),sizes.join(" "));
    assert.equal(raw,false);
    assert.equal(new Set(sizes.map(s=>s.split("/")[0])).size,1,sizes.join(" "));
  }
} finally {await browser.close()}
