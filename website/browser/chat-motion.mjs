// node browser/chat-motion.mjs [recording directory]
// Exercise a chat that changes width as the browser pane opens, then send
// a single line and a wrapped prompt. All requests use the isolated fixture.
import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import path from "node:path";
import { record } from "./recorder.mjs";

process.env.TASKUARY_FIXTURE_GALLERY = "1";
if (process.platform === "win32") {
  process.env.TASKUARY_BROWSER_PLAIN_ENV ||= "1";
  const chrome = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
  if (existsSync(chrome)) process.env.TASKUARY_BROWSER_EXECUTABLE ||= chrome;
}
const { startHarness } = await import("./harness.mjs");
const h = await startHarness({ fresh: true });
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const post = async (route, body) => {
  const response = await fetch(h.fixtureApi + "/api/" + route, { method: "POST", body: JSON.stringify(body),
    headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token } });
  assert.ok(response.ok, route);
  return response.json();
};
const gallery = (name, body) => post("fixture/gallery/" + name, body);
const viewport = "[data-tq-task-page] .tq-aui-viewport";
try {
  await post("setup/first-run/ai", { name: "claude" });
  await post("setup/dismiss", { dismissed: true });
  const page = await h.newPage();
  await page.setViewport({ width: 1360, height: 760 });
  await page.goto(h.ui, { waitUntil: "domcontentloaded" });
  await sleep(2500);
  for (const kind of ["short", "wrapped"]) {
    const { taskId } = await gallery("task", { title: "Review the announcement", ask: "Check this announcement. ".repeat(80) });
    await sleep(1100);
    await gallery("session", { taskId, url: "https://portal.vendor.example/login" });
    await gallery("signin", { taskId, site: "portal.vendor.example", name: "Vendor portal" });
    const rec = process.argv[2] && await record(page, path.resolve(process.argv[2], kind + "-" + Date.now()), { fps: 60 });
    try {
      await page.evaluate(id => { location.hash = "task=" + id; }, taskId);
      await page.waitForSelector(viewport + " [data-tq-review-card]", { visible: true });
      await sleep(1700);
      // Restore the end without a pointer event. A delayed scroll notification
      // used to animate the distance a second time after the chat opened.
      const offsets = await page.$eval(viewport, async v => {
        const frame = () => new Promise(resolve => requestAnimationFrame(resolve));
        v.scrollTop -= 140;
        await frame(); await frame();
        v.scrollTop = v.scrollHeight;
        const samples = [];
        for (let i = 0; i < 30; i++) {
          await frame();
          samples.push(v.querySelector("[data-tq-review-card]").getBoundingClientRect().top);
        }
        return samples;
      });
      assert.ok(Math.max(...offsets) - Math.min(...offsets) <= 1, "chat moved after scroll restoration");
      const box = await page.$('[data-tq-task-page] .tq-aui-composer textarea:not([aria-hidden])');
      await box.click();
      await page.keyboard.type("Please change the date to next Tuesday." +
        (kind === "wrapped" ? " Include the updated cost estimate and the tentative schedule.".repeat(4) : ""));
      await sleep(200);
      await page.$eval(viewport, v => {
        const top = el => el?.getBoundingClientRect().top;
        window.motion = [];
        const sample = () => {
          const copy = document.querySelector(".tq-land-air .tq-aui-user-bubble");
          const real = [...v.querySelectorAll(".tq-aui-user-bubble")].at(-1);
          const sent = real?.textContent.startsWith("Please change");
          window.motion.push([top(v.querySelector("[data-tq-review-card]")), top(copy || (sent && !real.hasAttribute("data-tq-land") ? real : null))]);
          if (!window.motionDone) requestAnimationFrame(sample);
        };
        window.motionDone = false;
        sample();
      });
      await page.keyboard.press("Enter");
      await sleep(2400);
      const frames = await page.evaluate(() => { window.motionDone = true; return window.motion; });
      for (const [index, label] of ["existing card", "new message"].entries()) {
        const positions = frames.map(row => row[index]).filter(Number.isFinite);
        assert.ok(positions.length > 5, label + " missing");
        let highest = Infinity;
        for (const y of positions) {
          highest = Math.min(highest, y);
          assert.ok(y <= highest + 1, kind + " " + label + " bounced down " + (y - highest) + "px");
        }
      }
      console.log(kind, frames.length, "frames passed");
    } finally { await rec?.stop({ sheet: 0 }); }
  }
} finally { await h.close(); }
