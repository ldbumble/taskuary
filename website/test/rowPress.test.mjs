import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { transformSync } from "esbuild";
import { JSDOM } from "jsdom";
import React, { act } from "react";
import { createRoot } from "react-dom/client";

test("Run now stops polling after 15 minutes even if reload never delivers a snapshot", (t) => {
  const dom = new JSDOM("<main></main>");
  globalThis.window = dom.window;
  globalThis.IS_REACT_ACT_ENVIRONMENT = true;
  const root = createRoot(window.document.querySelector("main"));
  t.after(() => {
    act(() => root.unmount());
    dom.window.close();
    delete globalThis.window;
    delete globalThis.IS_REACT_ACT_ENVIRONMENT;
  });
  const source = readFileSync(new URL("../src/rowPress.jsx", import.meta.url), "utf8");
  const { code } = transformSync(source, { loader: "jsx", format: "cjs" });
  const mod = {};
  new Function("module", "require", code)(mod, createRequire(import.meta.url));
  let press, tick, now = 0, reads = 0;
  t.mock.method(Date, "now", () => now);
  t.mock.method(globalThis, "setInterval", (fn) => { tick = fn; return 1; });
  t.mock.method(globalThis, "clearInterval", () => { tick = null; });
  const options = { landed: () => false, reload: () => { reads++; } };
  function Row() {
    press = mod.exports.useRowPress(options);
    return press.running(1) ? "Running" : "Run now";
  }
  act(() => root.render(React.createElement(Row)));
  act(() => press.start(1, "old"));
  now = 899000;
  act(() => { tick(); });
  assert.equal(window.document.body.textContent, "Running");
  assert.equal(reads, 1);
  now += 2500;
  act(() => { tick(); });
  assert.equal(window.document.body.textContent, "Run now");
  assert.equal(tick, null);
  assert.equal(reads, 1);
});
