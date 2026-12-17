// Run with node browser/canvas-navigation.mjs. Only uses the isolated fixture server.
import assert from "node:assert/strict";
import { clickNav, startHarness } from "./harness.mjs";

async function exercise(fresh, run) {
  const h = await startHarness({ fresh });
  try {
    const page = await h.newPage();
    if (!fresh) {
      // Enable Board only in this isolated profile. Supply a deterministic Hub suggestion.
      const response = await fetch(h.fixtureApi + "/api/settings", { method: "PATCH",
        headers: { "X-Taskuary-Token": h.token, "Content-Type": "application/json" },
        body: JSON.stringify({ name: "developer_mode", value: "1" }) });
      assert.ok(response.ok);
      page.off("request", page.fixtureRequestGuard);
      page.on("request", (request) => {
        if (request.url() !== h.ui + "/api/suggest") return page.fixtureRequestGuard(request);
        const { text } = JSON.parse(request.postData());
        return request.respond({ status: 200, contentType: "application/json", body: JSON.stringify({
          chips: [{ kind: "note", id: "note-1", label: "Sample Hub note", span: [0, text.length], match: text }],
        }) });
      });
    }
    const errors = [];
    page.on("pageerror", (error) => errors.push(error.message));
    const see = (selector) => page.waitForSelector(selector, { visible: true, timeout: 15000 });
    const click = async (selector) => { await see(selector); await page.click(selector); };
    await page.setViewport({ width: 1152, height: 720 });
    await page.goto(h.ui, { waitUntil: "domcontentloaded" });
    await run(page, see, click);
    assert.deepEqual(errors, []);
  } finally {
    await h.close();
  }
}

const entry = "[data-tq-sidenav] [data-tq-nav=new]";
const back = "[data-tq-sidenav] [data-tq-nav=back]";
await exercise(false, async (page, see, click) => {
  await see(entry);
  assert.equal(await page.$$eval("[data-tq-sidenav] [data-tq-nav]", (buttons) => buttons.length), 1);
  await see("[data-tq-sidenav] [data-tq-filter]");
  assert.equal(await page.$eval("[data-tq-filter]", (button) => button.innerText), "");
  await click("[data-tq-key]:nth-child(2)");
  const item = "[data-tq-canvas-item]";
  await see(item);
  const key = await page.$eval(item, (el) => el.dataset.tqCanvasItem);
  await see(".tq-rail-walk [data-tq-next]");
  assert.equal(await page.$(".tq-chat-head [data-tq-next]"), null);
  const railPosition = () => page.$eval(".tq-rail-walk [data-tq-next]", (el) => {
    const { x, y } = el.getBoundingClientRect();
    return [x, y];
  });
  const position = await railPosition();
  assert.equal(await page.$eval(".tq-rail-walk [data-tq-next]", (el) => el.offsetHeight), 26);
  // Collapse the scrolling sections while keeping the walk active.
  const collapse = await page.addStyleTag({ content: "[data-tq-run=reports], [data-tq-run=fyi] { display:none!important }" });
  assert.deepEqual(await railPosition(), position);
  await collapse.evaluate((el) => el.remove());
  await page.waitForFunction(() => document.querySelector(".tq-compose")?.offsetHeight === 0);
  await click(entry);
  await see(back);
  const draft = "[data-tq-new] textarea";
  await see(draft);
  assert.equal(await page.$("[role=dialog] [data-tq-new]"), null);
  await page.type(draft, "Review this sample");
  for (const label of ["Reports", "Connections", "Hub", "Settings"]) {
    await clickNav(page, label);
    await see(`[data-tq-browse="${label.toLowerCase()}"]`);
    assert.equal(await page.$eval("[data-tq-nav][aria-selected=true]", (el) => el.innerText), label);
  }
  await click("[role=tab][data-tq-nav=new]");
  await see(draft);
  assert.equal(await page.$eval(draft, (el) => el.value), "Review this sample");
  await click(back);
  await see(entry);
  await see(item);
  assert.equal(await page.$eval(item, (el) => el.dataset.tqCanvasItem), key);
  await see(".tq-rail-walk [data-tq-next]");
  assert.deepEqual(await railPosition(), position);
  await clickNav(page, "Reports");
  await see("[data-tq-browse=reports]");
  await click(back);
  await see(entry);
  await see(item);
  for (const view of ["game", "board"]) {
    await click(entry);
    await see(draft);
    await page.type(draft, "sample");
    await see("[data-tq-suggest]");
    await click(`[data-tq-view="${view}"]`);
    await see(`[data-tq-view-switch="${view}"]`);
    assert.equal(await page.$("[data-tq-suggest]"), null);
    await click("[data-tq-view=chat]");
    await see('[data-tq-view-switch="chat"]');
    if (await page.$(back)) await click(back);
    await see(entry);
  }
  await click(entry);
  await see(draft);
  await page.type(draft, "sample");
  await see("[data-tq-suggest]");
  await page.keyboard.press("Tab");
  await page.waitForFunction((sel) => document.querySelector(sel)?.value.trim() === "Sample Hub note", {}, draft);
  await click(back);
  await see(item);
});

await exercise(true, async (page, see, click) => {
  await click("[data-tq-setup-return]");
  await see(entry);
  await click("[data-tq-setup-open], [data-tq-setup-chip]");
  await click("[data-tq-setup-return]");
  await see(entry);
});
