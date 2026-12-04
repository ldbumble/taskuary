// TYPING NEVER WAITS ON SUGGESTIONS (the owner, 2026-12-04: "the typing is now slowed down since it's calculating for prompt completion"):
// keystroke-to-paint in the one prompt box (AgentSummary.OneBox) over four 40-character bursts at 30 ms a key, CPU slowed 4x, suggestions
// on vs off, and how many POST /api/suggest each run sent. On must read as off. Run: node browser/typing-bench.mjs
import { build } from "esbuild";
import { writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { ownTemp } from "./tempdirs.mjs";
const WEB = fileURLToPath(new URL("..", import.meta.url)).replace(/[\/]$/, ""), OUT = ownTemp("tq-typing-");
const require = createRequire(WEB + "/package.json");
const STUB = { name: "stub", setup(b) {
  b.onResolve({ filter: /^\.\/api\.js$/ }, () => ({ path: "api", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: `let n = 0; window.__posts = 0;
    const chips = [{ kind: "person", id: "erin@northwind.example", label: "Erin Blake", sub: "erin@northwind.example", span: [6, 8], match: "er" },
      { kind: "action", id: "email", label: "Email", sub: "on Gmail", span: [0, 5], match: "email" }];
    const api = { post: (u, b) => { window.__posts++; return new Promise((r) => setTimeout(() => r({ data: { chips, ms: 3 } }), 8)); },
      get: async () => ({ data: {} }), put: async () => ({ data: {} }), delete: async () => ({ data: {} }) };
    export default api;` }));
} };
const out = await build({ stdin: { resolveDir: WEB, loader: "jsx", contents: `
  import React, { useState } from "react"; import { createRoot } from "react-dom/client";
  import { OneBox } from "./src/AgentSummary.jsx"; import { usePicks } from "./src/SuggestChips.jsx";
  function Box({ on }) { const [text, setText] = useState(""), picks = usePicks();
    return <OneBox onFiles={() => {}} input={<textarea id="box" className="tq-aui-input" rows={1} value={text} onChange={(e) => setText(e.target.value)} />}
      suggest={on ? { text, put: setText, where: "box", picks } : null} />; }
  window.mount = (on) => createRoot(document.getElementById("root")).render(<Box on={on} />);` },
  bundle: true, write: false, format: "iife", jsx: "automatic", platform: "browser", logLevel: "error", plugins: [STUB], define: { "process.env.NODE_ENV": '"production"' },
  loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
writeFileSync(OUT + "/b.js", out.outputFiles[0].text);
const { chromium } = require("playwright");
const browser = await chromium.launch();
const run = async (on) => {
  const page = await browser.newPage();
  await page.setContent(`<div id="root" style="position:relative;width:600px;margin:40px"></div>`);
  await page.addScriptTag({ path: OUT + "/b.js" });
  const cdp = await page.context().newCDPSession(page); await cdp.send("Emulation.setCPUThrottlingRate", { rate: 4 });
  await page.evaluate((on) => { window.mount(on); }, on);
  await page.waitForSelector("#box");
  await page.evaluate(() => { window.__lat = []; const el = document.getElementById("box");
    el.addEventListener("keydown", (e) => { const t0 = performance.now(); requestAnimationFrame(() => setTimeout(() => window.__lat.push(performance.now() - t0), 0)); }, true); });
  await page.focus("#box");
  const line = "email erin about the plans for tuesday ok".slice(0, 40);
  for (let k = 0; k < 4; k++) { await page.keyboard.type(line, { delay: 30 }); await page.waitForTimeout(400); await page.keyboard.press("Enter"); await page.keyboard.press("Control+A"); await page.keyboard.press("Delete"); await page.waitForTimeout(200); }
  await page.waitForTimeout(600);
  const r = await page.evaluate(() => ({ lat: window.__lat.filter((x, i) => true), posts: window.__posts, value: document.getElementById("box").value }));
  await page.close(); return r;
};
const stat = (xs) => { const s = [...xs].sort((a, b) => a - b); return { p50: +s[Math.floor(s.length / 2)].toFixed(1), p95: +s[Math.floor(s.length * 0.95)].toFixed(1), max: +s.at(-1).toFixed(1) }; };
for (const on of [false, true, false, true, false, true]) { const r = await run(on); console.log(on ? "suggest ON " : "suggest OFF", JSON.stringify(stat(r.lat)), "posts:", r.posts); }
await browser.close();
