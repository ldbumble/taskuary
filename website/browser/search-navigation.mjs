import assert from "node:assert/strict";
import { startHarness } from "./harness.mjs";

const h = await startHarness({ fresh: true });
try {
  for (const [path, body] of [["first-run/ai", { name: "claude" }], ["dismiss", { dismissed: true }]]) {
    const response = await fetch(h.fixtureApi + "/api/setup/" + path, { method: "POST",
      headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token }, body: JSON.stringify(body) });
    assert.ok(response.ok);
  }
  const page = await h.newPage();
  await page.setViewport({ width: 1024, height: 480 });
  await page.goto(h.ui, { waitUntil: "domcontentloaded" });
  await page.waitForSelector("[data-tq-search-open]", { visible: true });
  await page.keyboard.down("Control");
  await page.keyboard.press("k");
  await page.keyboard.up("Control");
  await page.waitForSelector("[data-tq-search-word]", { visible: true, timeout: 8000 });
  for (const key of ["ArrowUp", "ArrowDown"]) {
    await page.keyboard.press(key);
    const result = await page.evaluate(() => {
      const list = document.querySelector("#tq-search-list");
      const rows = list.querySelectorAll("[data-tq-search-word]");
      const selected = list.querySelector('[aria-selected="true"]');
      const box = list.getBoundingClientRect(), row = selected.getBoundingClientRect();
      return { overflow: list.scrollHeight > list.clientHeight, first: selected === rows[0],
        last: selected === rows[rows.length - 1], visible: row.top >= box.top - 1 && row.bottom <= box.bottom + 1 };
    });
    assert.ok(result.overflow, "Exercise a scrollable list");
    assert.ok(key === "ArrowUp" ? result.last : result.first, key);
    assert.ok(result.visible, key + " should reveal the selected filter");
  }
} finally {
  await h.close();
}
