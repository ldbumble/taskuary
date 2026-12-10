// THE BROWSER PANE TAKES ITS OWN PLACE, NEVER THE CHAT'S (a replay, 2026-12-10: a sign-in page open over the right half of a chat and its cards
// for the whole run). The real SessionPane, its page open, drawn at a phone's, a laptop's and a wide width: no card or chat row is under the pane,
// and each stands whole inside the slot. Beside the chat it shares the width; at a phone's width, opened from its chip, it stands above the chat.
// Laid out in a real browser where one is installed; the rule itself (paneFlow) is pinned everywhere. Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { paneFlow, paneLayout, paneShare } from "../src/browserSplit.js";

const OPEN = { sid: "s1", open: true, url: "https://portal.example/sign-in", shown: true };
const WIDTHS = [380, 900, 1400];

test("the rule: the pane's share and the chat's fill the slot together, whatever the width, folded or peeked", () => {
  for (const w of WIDTHS) for (const folded of [false, true]) for (const peek of [false, true]) {
    const layout = paneLayout(w, true, folded), f = paneFlow(layout, paneShare(0.58), peek && layout === "chip");
    const paneOn = layout === "split" || (layout === "chip" && peek);
    assert.equal(f.chat, paneOn ? 1 - paneShare(0.58) : 1, `${w}px folded ${folded} peek ${peek}`);
    assert.equal(f.dir, layout === "chip" && peek ? "column" : "row");
  }
  assert.deepEqual(paneFlow("none", 0.5), { dir: "row", chat: 1 });
});

let pw = null;
try { pw = createRequire(import.meta.url)("playwright"); } catch { /* no browser here: the rule above still holds */ }

const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: `const r = async () => ({ data: ${JSON.stringify(OPEN)} });
    const a = { get: r, post: r, put: r, delete: r, interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } }, create: () => a };
    export default a;` })); } };

test("the real pane open at three widths: no card or chat row is under it", { skip: !pw && "no browser installed" }, async () => {
  const { build } = await import("esbuild");
  const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
    import React from "react"; import { createRoot } from "react-dom/client";
    import { SessionPane } from "./src/TerminalView.jsx";
    const rows = ["Erin asked for the plans by Friday.", "Card: reply to Erin", "Gail Moreno wrote again this morning about the portal sign-in.", "Card: sign in to portal.example"];
    createRoot(document.getElementById("root")).render(<SessionPane sid="s1" height="100%" quiet taskId={7} page={${JSON.stringify(OPEN)}}>
      <div data-tq-chat="" style={{ display: "flex", flexDirection: "column", gap: 8, padding: 8, overflow: "auto" }}>
        {rows.map((t, i) => <div key={i} data-tq-row="" style={{ border: "1px solid #ccc", padding: 8, maxWidth: "100%" }}>{t}</div>)}</div></SessionPane>);` },
    bundle: true, write: false, format: "iife", jsx: "automatic", platform: "browser", logLevel: "silent", plugins: [AXIOS],
    define: { "process.env.NODE_ENV": '"production"' },
    loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
  const browser = await pw.chromium.launch();
  try {
    for (const w of WIDTHS) {
      const page = await browser.newPage({ viewport: { width: w, height: 700 } });
      const errs = []; page.on("pageerror", (e) => errs.push(String(e))); page.on("console", (m) => m.type() === "error" && errs.push(m.text()));
      // ...served from an origin of its own (an about:blank page has no storage, which the pane reads)
      await page.route("http://pane.test/", (r) => r.fulfill({ contentType: "text/html", body: `<!doctype html><body style="margin:0">
        <div id="root" style="display:flex;flex-direction:column;height:700px;width:${w}px"></div><script>${out.outputFiles[0].text.replace(/<\/script/gi, "<\\/script")}</script></body>` }));
      await page.goto("http://pane.test/");
      await page.waitForSelector("[data-tq-row]", { timeout: 5000 }).catch(() => assert.fail(`${w}px: the pane did not draw: ${errs.join(" / ")}`));
      // ...at a phone's width the pane is its chip until pressed: press it, as he would
      if (w < 420) await page.click("button[title*='browser open']");
      await page.waitForSelector("[data-tq-browser-pane]");
      const r = await page.evaluate(() => {
        const box = (e) => { const b = e.getBoundingClientRect(); return { l: b.left, t: b.top, r: b.right, b: b.bottom }; };
        return { pane: box(document.querySelector("[data-tq-browser-pane]")), slot: box(document.querySelector("[data-tq-browser-layout]")),
          rows: [...document.querySelectorAll("[data-tq-row]")].map(box) };
      });
      assert.ok(r.pane.r - r.pane.l > 100 && r.pane.b - r.pane.t > 100, `${w}px: the pane is drawn (${JSON.stringify(r.pane)})`);
      for (const [i, x] of r.rows.entries()) {
        const under = x.l < r.pane.r && x.r > r.pane.l && x.t < r.pane.b && x.b > r.pane.t;
        assert.ok(!under, `${w}px: row ${i} ${JSON.stringify(x)} is under the pane ${JSON.stringify(r.pane)}`);
        assert.ok(x.l >= r.slot.l - 0.5 && x.r <= r.slot.r + 0.5, `${w}px: row ${i} stands whole in the slot`);
      }
      await page.close();
    }
  } finally { await browser.close(); }
});
