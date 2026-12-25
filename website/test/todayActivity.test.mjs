import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { transformSync } from "esbuild";
import { JSDOM } from "jsdom";
import React, { act } from "react";
import { createRoot } from "react-dom/client";
import { coalesce } from "../src/coalesce.js";
import * as spend from "../src/todaySpend.js";

test("TodayActivity fetches usage, keeps the last figures on timeout and retries", async () => {
  const dom = new JSDOM("<main></main>", { pretendToBeVisual: true });
  globalThis.document = dom.window.document;
  globalThis.window = dom.window;
  globalThis.IS_REACT_ACT_ENVIRONMENT = true;
  const source = readFileSync(new URL("../src/AssistantView.jsx", import.meta.url), "utf8");
  const jsx = source.slice(source.indexOf("function TodayActivity("), source.indexOf("\n}", source.indexOf("function TodayActivity(")) + 2);
  const { code } = transformSync(jsx, { loader: "jsx" });
  let refresh, calls = 0;
  const api = { async get(url) {
    assert.equal(url, "/api/since?live=true");
    if (++calls === 2) throw Object.assign(new Error(), { code: "ECONNABORTED" });
    return { data: { spend: {}, usage_models: [{ basis: "hipaa", input: 100, cached: 25, output: calls, model: "sample" }] } };
  }};
  const deps = { React, ...React, ...spend, coalesce, api, onLive: (_, read) => { refresh = read; return () => {}; },
    DayRoom: "div", MailOutlineRounded: "i", TaskAltRounded: "i", AssessmentOutlined: "i", DataUsageRounded: "i" };
  const Card = new Function(...Object.keys(deps), code + ";return TodayActivity")(...Object.values(deps));
  const el = document.querySelector("main"), root = createRoot(el);
  try {
    await act(async () => root.render(React.createElement(Card, { onReading() {} })));
    assert.match(el.textContent, /101 tokens/);
    await act(async () => refresh());
    assert.match(el.textContent, /took too long/);
    assert.match(el.textContent, /101 tokens/);
    await act(async () => el.querySelector("button").click());
    assert.match(el.textContent, /103 tokens/);
    assert.doesNotMatch(el.textContent, /Retry now/);
  } finally {
    await act(async () => root.unmount());
    dom.window.close();
  }
});
