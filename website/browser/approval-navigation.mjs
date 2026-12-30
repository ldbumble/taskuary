// Run with node browser/approval-navigation.mjs. Only the disposable fixture is used.
import assert from "node:assert/strict";
import { startHarness } from "./harness.mjs";

const h = await startHarness({ fresh: true });
try {
  const post = async (path, body) => {
    const res = await fetch(h.fixtureApi + path, { method: "POST",
      headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token },
      body: JSON.stringify(body) });
    assert.ok(res.ok, path);
    return res.json();
  };
  await post("/api/setup/first-run/ai", { name: "claude" });
  await post("/api/setup/dismiss", { dismissed: true });
  await post("/api/fixture/outbox", {});
  const { taskId } = await post("/api/fixture/review-rows", {
    title: "Review a message", own: true, rows: [{ Kind: "slot", Channel: "email",
      DraftText: "Can we meet on Friday?", Deliver: { channel: "email", to: ["ray@example.com"], subject: "Friday" } }],
  });
  const page = await h.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.off("request", page.fixtureRequestGuard);
  page.on("request", (request) => {
    if (new URL(request.url()).pathname === "/api/signature") {
      return request.respond({ status: 200, contentType: "application/json", body: JSON.stringify({
        on: true, animated_email: true, default: "Alex Doyle\nEngineer\nDrafted with Pip, my Taskuary AI assistant",
      }) });
    }
    page.fixtureRequestGuard(request);
  });
  await page.setViewport({ width: 390, height: 900 });
  await page.evaluateOnNewDocument(() => localStorage.setItem("taskuary.assistantMode", "game"));
  await page.goto(h.ui + "/#task=" + taskId, { waitUntil: "domcontentloaded" });
  const card = "[data-tq-review-card]";
  await page.waitForSelector(card + " [data-tq-to-change]", { visible: true });
  const checkSend = async (disabled, text = "Send") => page.waitForFunction((selector, blocked, label) =>
    [...document.querySelectorAll(selector + " button")].some((b) => b.innerText === label && b.disabled === blocked),
    { timeout: 8000 }, card, disabled, text);
  await checkSend(false);
  await page.click(card + " [data-tq-to-change]");
  await checkSend(true);
  await page.focus(card + " [data-tq-to-line] input");
  await page.keyboard.press("Escape");
  await checkSend(false);
  await page.click(card + " [data-tq-add-bcc]");
  await checkSend(true);
  const input = card + " [data-tq-cc-row] input";
  await page.type(input, "alex@example.com");
  await page.keyboard.press("Enter");
  await checkSend(false, "Send · Bcc 1");
  await page.click(card + " [data-tq-add-cc]");
  await page.type(input, "bad@@example.com");
  await page.keyboard.press("Enter");
  await checkSend(true, "Send · Bcc 1");
  await page.keyboard.press("Escape");
  await checkSend(false, "Send · Bcc 1");
  await page.waitForSelector(card + " [data-tq-mail-signature]", { visible: true });
  await page.evaluate(async (selector) => {
    await document.fonts.ready;
    const email = document.querySelector(selector);
    const send = [...email.querySelectorAll("button")].find((b) => b.innerText.startsWith("Send"));
    send.scrollIntoView({ block: "center" });
    window.sendFrames = [];
    const sample = () => {
      const row = document.querySelector(selector);
      window.sendFrames.push([row?.offsetHeight, !!row?.querySelector("[data-tq-mail-signature]")]);
      window.sendFrame = requestAnimationFrame(sample);
    };
    sample();
    send.click();
  }, card);
  await page.waitForSelector(card + '[data-tq-act-state="sent"]', { visible: true });
  await new Promise((resolve) => setTimeout(resolve, 1000));
  const frames = await page.evaluate(() => {
    cancelAnimationFrame(window.sendFrame);
    return window.sendFrames;
  });
  assert.ok(frames.length > 1);
  assert.ok(frames.every(([height, signed]) => signed && Math.abs(height - frames[0][0]) <= 1),
    "the animated signature and card height stay in place from Send through the receipt");
  assert.deepEqual(errors, []);
  console.log("Explicit navigation, recipient edits and signed email delivery passed.");
} finally {
  await h.close();
}
