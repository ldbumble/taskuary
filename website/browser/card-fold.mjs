// Run from website with node browser/card-fold.mjs. Synthetic drafts only.
import assert from "node:assert/strict";
import { build } from "esbuild";
import puppeteer from "puppeteer-core";

const bundle = await build({
  stdin: { resolveDir: process.cwd(), loader: "jsx", contents: `
    import React from "react";
    import { createRoot } from "react-dom/client";
    import { ReviewCard, InBulk } from "./src/Artifact.jsx";
    import "./src/ticket.css";
    function Query({ id }) {
      const [value, onChange] = React.useState(Array.from({length:30}, (_, i) => "SELECT " + i + ";").join("\\n"));
      return <ReviewCard id={id} kind="action" label="Review query"
        fields={[{key:"query",type:"text",value,onChange,code:true,editable:true,label:"Query"}]}/>;
    }
    createRoot(document.querySelector("main")).render(<><Query id={1}/>
      <ReviewCard kind="bulk" id={2}><InBulk.Provider value><Query id={3}/></InBulk.Provider></ReviewCard></>);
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
  for (const width of [960,390]) {
    await page.setViewport({width,height:800});
    for (const id of [1,3]) {
      const root = '[data-tq-review-card="' + id + '"]';
      const toggle = root + ' button[data-tq-fold-press]';
      await page.waitForSelector(toggle, {timeout:4000});
      await page.click(toggle);
      const editor = root + ' textarea[data-tq-draft]';
      await page.waitForSelector(editor, {timeout:4000});
      const gap = await page.$eval(toggle, (b, sel) => b.getBoundingClientRect().top -
        document.querySelector(sel).closest(".MuiInputBase-root").getBoundingClientRect().bottom, editor);
      assert.ok(gap >= 4, "Toggle overlaps editor, gap " + gap);
      await page.focus(editor);
      await page.keyboard.type("x");
      const value = await page.$eval(editor, e => e.value);
      assert.ok(value.includes("x"));
      await page.focus(toggle);
      await page.keyboard.press("Enter");
      await page.waitForSelector(toggle + '[aria-expanded="false"]', {timeout:3000});
      await page.click(toggle);
      assert.equal(await page.$eval(editor, e => e.value), value);
      await page.click(toggle);
      console.log({width,id,gap});
    }
  }
} finally { await browser.close(); }

