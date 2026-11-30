// A CALL THAT WAITS, ON SCREEN (not a test: nothing here runs in CI). node browser/waiting-call.mjs <out folder>
// Another owner's turn stood five minutes on "opened youtube.com" with no word (2026-11-29): a turn at work on a browser open that has waited
// 25 s, shot as the chat draws it - its working line says what it waits on and for how long - and sampled for a few seconds as it counts.
import path from "node:path";
import { mkdir, writeFile } from "node:fs/promises";
import { startHarness } from "./harness.mjs";

const OUT = process.argv[2] || path.resolve("waiting-call-out");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const h = await startHarness({ fresh: true });
const api = (p, body) => fetch(`${h.fixtureApi}${p}`, { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token },
  body: body && JSON.stringify(body) }).then((r) => r.json());
const said = [];
try {
  await api("/api/setup/first-run/ai", { name: "claude" }); await api("/api/setup/dismiss", { dismissed: true });
  const { taskId } = await api("/api/fixture/waiting-call", { secs: 25 });
  await mkdir(OUT, { recursive: true });
  const page = await h.newPage(); await page.setViewport({ width: 1440, height: 900 });
  const errors = []; page.on("pageerror", (e) => errors.push(e.message));
  for (const theme of ["light", "dark"]) {
    await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }]);
    await page.goto(`${h.ui}/#task=${taskId}`, { waitUntil: "domcontentloaded" });
    await page.waitForSelector("[data-tq-working-line]", { visible: true, timeout: 60000 }).catch(() => said.push(`${theme}: no working line`));
    for (let i = 0; i < 4; i += 1) { said.push(`${theme} +${i}s: ${await page.$eval("[data-tq-working-line]", (e) => e.textContent).catch(() => "-")}`); await sleep(1000); }
    await page.screenshot({ path: path.join(OUT, `waiting-call-${theme}.png`) });
    const turn = await page.$("[data-tq-turn='working']"); if (turn) await turn.screenshot({ path: path.join(OUT, `waiting-call-${theme}-turn.png`) });
  }
  said.push(`errors: ${errors.length ? errors.join(" | ") : "none"}`);
} finally {
  await writeFile(path.join(OUT, "waiting-call.txt"), said.join("\n") + "\n");
  console.log(said.join("\n"));
  await h.close();
}
