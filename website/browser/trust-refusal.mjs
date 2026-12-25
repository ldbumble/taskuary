// Run from website with CHROME_PATH pointing to Chromium.
import assert from "node:assert/strict";
import { build } from "esbuild";
import puppeteer from "puppeteer-core";

const bundle = await build({
  stdin: { loader: "jsx", resolveDir: process.cwd(), contents: `
    import React from "react";
    import { createRoot } from "react-dom/client";
    import { GeneralWorkspace } from "./src/GeneralWorkspace.jsx";
    const task = { TaskId: 21, Title: "Review the delivery date", Kind: "general", Status: "open" };
    const list = { items: [], pending: [], hold: { person: "Trust Paula", line: "This task is held for an unfamiliar sender." } };
    createRoot(document.querySelector("main")).render(<GeneralWorkspace task={task} chat made={{ list }} />);
  ` },
  bundle: true, write: false,
  loader: { ".css": "empty", ".svg": "dataurl", ".png": "dataurl", ".woff2": "empty" },
  define: { "process.env.NODE_ENV": '"production"', "import.meta.env": "{}" },
});
const browser = await puppeteer.launch({ executablePath: process.env.CHROME_PATH });
try {
  const page = await browser.newPage();
  const refusal = "Trust could not be saved. Try again.";
  const trust = '[data-tq-held-start] [data-tq-trust-sender]';
  let pending, requests = 0;
  await page.setRequestInterception(true);
  page.on("request", (request) => {
    const { pathname } = new URL(request.url());
    if (request.isNavigationRequest()) return request.respond({ contentType: "text/html", body: "<main></main>" });
    if (request.method() === "POST" && pathname === "/api/tasks/21/trust") {
      requests += 1;
      pending = request;
      return;
    }
    return request.respond({ contentType: "application/json", body: "{}" });
  });
  await page.goto("http://taskuary.test/");
  await page.addScriptTag({ content: bundle.outputFiles[0].text });
  await page.waitForSelector(trust, { visible: true });
  await page.click(trust);
  await page.waitForSelector(trust, { hidden: true });
  assert.equal(requests, 1);
  await pending.respond({ status: 422, contentType: "application/json", body: JSON.stringify({ detail: refusal }) });
  await page.waitForSelector(`${trust}:enabled`);
  await page.waitForSelector('[data-tq-held-start] [role="alert"]');
  assert.equal(await page.$eval('[data-tq-held-start] [role="alert"]', (el) => el.textContent), refusal);
  console.log("The held chat restores Trust and shows the refusal in Chromium.");
} finally {
  await browser.close();
}
