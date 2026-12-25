import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import puppeteer from "puppeteer-core";

const executablePath = process.env.TASKUARY_BROWSER_EXECUTABLE || process.env.PUPPETEER_EXECUTABLE_PATH;
assert.ok(executablePath, "Set TASKUARY_BROWSER_EXECUTABLE to a Chrome or Edge executable.");
const src = (file) => readFile(new URL(`../src/${file}`, import.meta.url), "utf8");
const browser = await puppeteer.launch({ executablePath, headless: true });
try {
  const page = await browser.newPage();
  await page.emulateMediaFeatures([{ name: "prefers-reduced-motion", value: "no-preference" }]);
  await page.setContent(`<!doctype html><main class="tq-aui-thread" style="height: 300px">
    <div class="tq-aui-viewport" id="chat">
      <div class="tq-aui-user-bubble" data-tq-land="sent typed">
        Reconcile the budget <button>Open receipt</button>
      </div>
    </div>
    <div class="tq-aui-composer" style="height: 40px"></div>
  </main>`);
  await page.addStyleTag({ content: await src("generalWorkspace.css") });
  const moduleURL = `data:text/javascript;base64,${Buffer.from(await src("landLine.js")).toString("base64")}`;
  await page.evaluate(async (url) => {
    const { floatUp } = await import(url);
    floatUp(document.querySelector("#chat .tq-aui-user-bubble"), () => {});
    const copy = document.querySelector(".tq-land-air > div > div");
    copy.style.animationPlayState = "paused";
  }, moduleURL);
  const cdp = await page.createCDPSession();
  const { nodes } = await cdp.send("Accessibility.getFullAXTree");
  assert.equal(nodes.filter((n) => !n.ignored && n.role.value === "StaticText" && n.name?.value.trim() === "Reconcile the budget").length, 1);
  assert.equal(nodes.filter((n) => !n.ignored && n.role.value === "button" && n.name?.value === "Open receipt").length, 1);
  await page.keyboard.press("Tab");
  const focused = await page.evaluate(() => ({
    name: document.activeElement.textContent,
    opacity: getComputedStyle(document.querySelector("#chat .tq-aui-user-bubble")).opacity,
    copies: document.querySelectorAll(".tq-land-air").length,
  }));
  assert.deepEqual(focused, { name: "Open receipt", opacity: "1", copies: 0 });
  console.log("The prompt stays accessible and keyboard focus reveals its controls during the animation.");
} finally {
  await browser.close();
}
