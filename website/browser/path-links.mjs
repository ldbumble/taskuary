// A PATH IN AN AGENT'S WORDS IS A LINK, WATCHED ON THE REAL PAGE (not a test: nothing here runs in CI). The demo's scripts task (demo.seed_scripts)
// has an agent line naming Downloads\night-scripts, a folder of the demo's own home. Against a running `taskuary --demo` (TASKUARY_TOKEN set):
//   node browser/path-links.mjs <base url> <owner token> <out dir> <label>
// opens that task, records the chat (recorder.mjs), screenshots the line, and - where the path is a link - clicks it and screenshots what it says.
import path from "node:path";
import { mkdir } from "node:fs/promises";
import puppeteer from "puppeteer-core";
import { record, note } from "./recorder.mjs";

const [BASE = "http://127.0.0.1:8791", TOKEN = "", OUT = path.resolve("path-links-out"), LABEL = "after"] = process.argv.slice(2);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const api = (p) => fetch(`${BASE}${p}`, { headers: { "X-Taskuary-Token": TOKEN } }).then((r) => r.json());
await mkdir(OUT, { recursive: true });
const tasks = await api("/api/tasks"), list = Array.isArray(tasks) ? tasks : tasks.data || tasks.tasks || [];
const tid = list.find((t) => t.Title === "Night scripts for the file server")?.TaskId;
if (!tid) throw new Error("the demo has no scripts task - is this the path-links build?");
const browser = await puppeteer.launch({ executablePath: process.env.CHROME || "/opt/pw-browsers/chromium", headless: true, args: ["--no-sandbox"] });
try {
  const page = await browser.newPage();
  await page.setViewport({ width: 1400, height: 860, deviceScaleFactor: 1 });
  await page.evaluateOnNewDocument((t) => { if (window === window.top) localStorage.setItem("taskuary_token", t); }, TOKEN);
  const rec = await record(page, path.join(OUT, `${LABEL}-frames`));
  await page.goto(`${BASE}/#task=${tid}`, { waitUntil: "domcontentloaded" });
  await page.waitForFunction(() => document.body.innerText.includes("Saved and verified both scripts"), { timeout: 60000 });
  await sleep(2500);
  const link = await page.$("[data-tq-home-path]");
  await page.evaluate(() => [...document.querySelectorAll("p, div")].find((e) => e.childElementCount < 8 && e.innerText.includes("Saved and verified"))?.scrollIntoView({ block: "center" }));
  await sleep(500);
  await page.screenshot({ path: path.join(OUT, `${LABEL}.png`) });
  let said = "";
  if (link) {
    await link.hover(); await sleep(800);
    await link.click(); await sleep(1500);
    said = await page.evaluate(() => document.querySelector("[data-tq-home-path-said]")?.innerText || "");
    await page.screenshot({ path: path.join(OUT, `${LABEL}-clicked.png`) });
  }
  await sleep(1000);
  await rec.stop({ sheet: 0 });
  console.log(JSON.stringify({ tid, link: !!link, said }));
} finally { await browser.close(); }
