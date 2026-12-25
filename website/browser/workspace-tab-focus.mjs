// Run from website with CHROME_PATH pointing to Chromium.
import assert from "node:assert/strict";
import { build } from "esbuild";
import puppeteer from "puppeteer-core";

const bundle = await build({
  stdin: { loader: "jsx", resolveDir: process.cwd(), contents: `
    import React from "react";
    import { createRoot } from "react-dom/client";
    import CanvasBrowse from "./src/CanvasBrowse.jsx";
    window.draw = () => createRoot(document.querySelector("main")).render(<CanvasBrowse live area="new" />);
  ` },
  bundle: true, write: false, logLevel: "error",
  loader: { ".css": "empty", ".svg": "dataurl", ".png": "dataurl", ".woff2": "empty" },
  define: { "process.env.NODE_ENV": '"production"', "import.meta.env": "{}" },
});
const browser = await puppeteer.launch({ executablePath: process.env.CHROME_PATH });
try {
  const page = await browser.newPage();
  await page.setViewport({ width: 320, height: 640 });
  await page.emulateMediaFeatures([{ name: "prefers-reduced-motion", value: "reduce" }]);
  await page.setContent("<main></main>");
  await page.addScriptTag({ content: bundle.outputFiles[0].text });
  await page.evaluate(() => window.draw());
  const selected = '[role="tab"][aria-selected="true"]';
  await page.waitForSelector(selected);
  await page.focus(selected);
  await page.keyboard.press("End");

  const readFocus = () => page.evaluate(() => {
    const tab = document.activeElement;
    const scroller = tab.closest(".MuiTabs-scroller").getBoundingClientRect();
    const rect = tab.getBoundingClientRect();
    const visible = Math.max(0, Math.min(rect.right, scroller.right) - Math.max(rect.left, scroller.left));
    return { name: tab.textContent, clipped: rect.width - visible };
  });
  let focus = await readFocus();
  assert.equal(focus.name, "Settings");
  assert.ok(focus.clipped < 1, "End first brings the focused tab into view");
  await new Promise((resolve) => setTimeout(resolve, 600));
  focus = await readFocus();
  assert.equal(focus.name, "Settings");
  assert.ok(focus.clipped < 1, `the delayed correction clipped ${focus.clipped}px of the focused tab`);
  assert.equal(await page.$eval(selected, (tab) => tab.textContent), "New", "moving focus does not select another tab");
  console.log("Chromium kept the focused workspace tab visible at 320px.");
} finally {
  await browser.close();
}
