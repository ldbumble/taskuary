// Run from website with CHROME_PATH pointing to Chromium.
import assert from "node:assert/strict";
import { build } from "esbuild";
import puppeteer from "puppeteer-core";
import { CATCH_UP, FADE } from "../src/wordFlow.js";

const bundle = await build({
  stdin: { loader: "jsx", resolveDir: process.cwd(), contents: `
    import React from "react";
    import { createRoot } from "react-dom/client";
    import { Words } from "./src/Words.jsx";
    Object.defineProperty(document, "hidden", { get: () => !!window.testHidden });
    const root = createRoot(document.querySelector("main"));
    window.draw = (text, live = true, id = "reply") => {
      const stood = new Set();
      root.render(<Words key={id} text={text} live={live} id={id} stood={stood} />);
    };
  ` },
  bundle: true, write: false,
  loader: { ".css": "empty", ".svg": "dataurl", ".png": "dataurl", ".woff2": "empty" },
  define: { "process.env.NODE_ENV": '"production"', "import.meta.env": "{}" },
});
const browser = await puppeteer.launch({ executablePath: process.env.CHROME_PATH });
try {
  const page = await browser.newPage();
  await page.setContent("<main></main>");
  await page.addScriptTag({ content: bundle.outputFiles[0].text });
  await page.evaluate(() => window.draw("The **grand total"));
  await page.waitForSelector("[data-tq-words] strong");
  await new Promise((resolve) => setTimeout(resolve, 2200));
  assert.equal(await page.$eval("main", (el) => el.textContent), "The grand total");
  await page.evaluate(() => window.draw("The **grand total** is $20.", false));
  await page.waitForFunction(() => document.querySelector("main").textContent.endsWith("is $20."));

  const text = `${"The ledger has another row. ".repeat(20)}End.`;
  for (const mode of ["motion", "hidden"]) {
    await page.evaluate(([text, id, until]) => {
      window.draw(text, true, id);
      window.deadline = performance.now() + until;
    }, [text, mode, CATCH_UP + FADE]);
    await page.waitForFunction(() => document.querySelector("main").textContent.length > 0);
    assert.ok((await page.$eval("main", (el) => el.textContent.length)) < text.length);
    if (mode === "motion") await page.emulateMediaFeatures([{ name: "prefers-reduced-motion", value: "reduce" }]);
    else await page.evaluate(() => { window.testHidden = true; document.dispatchEvent(new Event("visibilitychange")); });
    await page.waitForFunction((complete) => document.querySelector("main").textContent === complete &&
      [...CSS.highlights.values()].every((ranges) => ranges.size === 0), {}, text);
    assert.ok(await page.evaluate(() => performance.now() < window.deadline), `${mode} took effect during the turn`);
    if (mode === "motion") await page.emulateMediaFeatures([{ name: "prefers-reduced-motion", value: "no-preference" }]);
  }
  console.log("Partial Markdown, reduced motion and a hidden tab passed in Chromium.");
} finally {
  await browser.close();
}
