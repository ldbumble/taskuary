// Run from website with CHROME_PATH set to a local Chromium executable.
import assert from "node:assert/strict";
import { mkdtemp, readFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { build } from "esbuild";
import puppeteer from "puppeteer-core";
import { record } from "./recorder.mjs";

const dir = await mkdtemp(path.join(tmpdir(), "taskuary-question-"));
const bundle = await build({
  stdin: { loader: "jsx", resolveDir: process.cwd(), contents: `
    import React from "react";
    import {createRoot} from "react-dom/client";
    import {ReviewCard} from "./src/Artifact.jsx";
    import {askFields} from "./src/questionsCard.js";
    import {usePromptImages} from "./src/promptImages.jsx";
    const proposal = {action:"questions", questions:[{question:"Which time works?", choices:["Morning", "Afternoon"], other:"Another time"}]};
    function Question() {
      const [value, set] = React.useState(""), [done, settle] = React.useState(false);
      const pics = usePromptImages({files:true});
      window.settle = () => settle(true);
      return <ReviewCard id="2" kind="questions" state={done ? "done" : "waiting"}
        after={done ? {mark:"approved", label:"Answered"} : null}
        fields={askFields(proposal, [value], done ? null : (_,v) => set(v), false, pics)} />;
    }
    createRoot(document.querySelector("main")).render(<Question/>);
  ` },
  bundle: true, write: false, loader: { ".css": "empty" },
  define: { "process.env.NODE_ENV": '"production"', "import.meta": "{\"env\":{}}" },
});
const browser = await puppeteer.launch({ executablePath: process.env.CHROME_PATH });
try {
  for (const width of [632, 320]) {
    const page = await browser.newPage();
    page.on("pageerror", e => console.error(e.message));
    await page.setViewport({width: width + 40, height: 850});
    await page.setContent(`<main style="--tq-turn-item:${width}px;font-family:Arial"></main>`);
    await page.addStyleTag({content: await readFile("src/ticket.css", "utf8") + "\n*{box-sizing:border-box}"});
    const recorder = await record(page, path.join(dir, String(width)));
    try {
      await page.addScriptTag({content: bundle.outputFiles[0].text});
      const choice = '[data-tq-ask-choice="tq:own-words"]';
      await page.waitForSelector(choice, {timeout: 5000});
      const size = async () => {
        await new Promise(resolve => setTimeout(resolve, 250));
        return page.$eval("[data-tq-review-card]", el => [el.offsetWidth, el.offsetHeight]);
      };
      const initial = await size();
      await page.click(choice);
      assert.deepEqual(await size(), initial);
      await page.type("[data-tq-ask-own]", "Tuesday after two");
      assert.deepEqual(await size(), initial);
      await page.evaluate(() => window.settle());
      await page.waitForSelector("[data-tq-ask-answer]", {timeout: 5000});
      assert.equal(await page.$eval("[data-tq-ask-answer]", e => e.textContent), "Tuesday after two");
      assert.deepEqual(await size(), initial);
      console.log(width, initial, dir);
    } finally { await recorder.stop(); await page.close(); }
  }
} finally { await browser.close(); }

