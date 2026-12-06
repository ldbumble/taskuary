// AN AI CLI'S SIGN-IN, RECORDED FROM PRESS TO SIGNED IN (not a test: nothing here runs in CI). node browser/signin-rec.mjs <out folder>
// The owner, 2026-12-06: "this has to be more intuitive. It should open it and if it needs code then the UI should show that". The stand-in
// login (tests/fake_login_cli.py) breaks its link over rows and waits for a code; the card must say the page is open (Taskuary opened it -
// the fixture keeps the list), take the code in its own box, and end signed in. `--device`: a code shown to him instead.
import path from "node:path";
import { mkdir, writeFile } from "node:fs/promises";
import { startHarness } from "./harness.mjs";
import { record } from "./recorder.mjs";

const OUT = process.argv[2] || path.resolve("signin-out"), device = process.argv.includes("--device");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const h = await startHarness({ fresh: true });
const api = (p, body) => fetch(`${h.fixtureApi}${p}`, { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token },
  body: body && JSON.stringify(body) }).then((r) => r.json());
const said = [];
try {
  await api("/api/fixture/signin-cli", { device });
  await mkdir(OUT, { recursive: true });
  const page = await h.newPage(), errors = [];
  page.on("pageerror", (e) => errors.push(e.message)); page.on("console", (m) => { if (m.type() === "error") errors.push(m.text().slice(0, 300)); });
  await page.setViewport({ width: 1000, height: 700 });
  await page.goto(`${h.ui}/browser/signin-preview.html`, { waitUntil: "domcontentloaded" });
  const rec = await record(page, path.join(OUT, device ? "device" : "code"));
  const text = () => page.evaluate(() => document.body.innerText.replace(/\s+/g, " ").trim());
  const press = async (label) => { const b = await page.waitForFunction((l) => [...document.querySelectorAll("button")].find((x) => x.innerText.trim() === l && !x.disabled), { timeout: 30000 }, label); await sleep(500); await b.asElement().click(); };
  await sleep(1200); await press("Sign in to Claude Code");
  if (device) {
    await page.waitForSelector("[data-tq-signin-code]", { timeout: 30000 }); await sleep(2500);
    said.push(`device: ${await text()}`); await page.screenshot({ path: path.join(OUT, "device.png") });
  } else {
    await page.waitForSelector("[data-tq-signin-box]", { timeout: 30000 }); await sleep(1500);
    said.push(`asks: ${await text()}`); await page.screenshot({ path: path.join(OUT, "asks.png") });
    await press("Show details"); await sleep(1500); await page.screenshot({ path: path.join(OUT, "details.png") }); await press("Hide details");
    await page.type("[data-tq-signin-box]", "stand-in-code#0123456789", { delay: 40 }); await sleep(400); await press("Continue");
    await page.waitForSelector("[data-tq-signed-in]", { timeout: 30000 }); await sleep(1500);
    said.push(`after: ${await text()}`); await page.screenshot({ path: path.join(OUT, "signed-in.png") });
  }
  await rec.stop({ sheet: 10 });
  said.push(`opened in his browser: ${JSON.stringify((await api("/api/fixture/signin-opened")).opened)}`, `page errors: ${errors.length ? errors.join(" | ") : "none"}`);
} catch (e) { said.push(`FAILED: ${e.stack || e}`); }
finally { await writeFile(path.join(OUT, `said${device ? "-device" : ""}.txt`), said.join("\n") + "\n"); console.log(said.join("\n")); await h.close(); }
