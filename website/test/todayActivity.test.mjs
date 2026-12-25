import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { transformSync } from "esbuild";
import { JSDOM } from "jsdom";
import React, { act } from "react";
import { createRoot } from "react-dom/client";
import { coalesce } from "../src/coalesce.js";
import * as spend from "../src/todaySpend.js";

test("TodayActivity holds its room on an initial timeout, preserves figures on a later timeout, and retries", async () => {
  const dom = new JSDOM("<main></main>", { pretendToBeVisual: true, url: "http://localhost/" });
  globalThis.document = dom.window.document;
  globalThis.window = dom.window;
  globalThis.IS_REACT_ACT_ENVIRONMENT = true;
  const source = readFileSync(new URL("../src/AssistantView.jsx", import.meta.url), "utf8");
  const jsx = source.slice(source.indexOf("function TodayActivity("), source.indexOf("\n}", source.indexOf("function TodayActivity(")) + 2);
  const { code } = transformSync(jsx, { loader: "jsx" });
  const roomSource = readFileSync(new URL("../src/dayRoom.jsx", import.meta.url), "utf8");
  const { code: roomCode } = transformSync(roomSource.replace(/^import .*$/gm, "").replace("export default function", "function"), { loader: "jsx" });
  const ResizeObserver = class { observe() {} disconnect() {} };
  const DayRoom = new Function("React", "useLayoutEffect", "useRef", "ResizeObserver", `${roomCode};return DayRoom`)(
    React, React.useLayoutEffect, React.useRef, ResizeObserver);
  Object.defineProperty(dom.window.HTMLElement.prototype, "clientWidth", { get: () => 640 });
  dom.window.HTMLElement.prototype.getBoundingClientRect = () => ({ height: 180.4 });
  window.localStorage.setItem("taskuary_day_height_live:activity", JSON.stringify({ 640: 180.4 }));
  const timeout = () => Object.assign(new Error(), { code: "ECONNABORTED" });
  let failInitial, refresh, calls = 0;
  const initial = new Promise((_, reject) => { failInitial = reject; });
  const api = { async get(url) {
    assert.equal(url, "/api/since?live=true");
    calls += 1;
    if (calls === 1) return initial;
    if (calls === 3) throw timeout();
    return { data: { spend: {}, usage_models: [{ basis: "hipaa", input: 100, cached: 25, output: calls, model: "sample" }] } };
  }};
  const deps = { React, ...React, ...spend, coalesce, api, onLive: (_, read) => { refresh = read; return () => {}; },
    DayRoom, MailOutlineRounded: "i", TaskAltRounded: "i", AssessmentOutlined: "i", DataUsageRounded: "i" };
  const Card = new Function(...Object.keys(deps), code + ";return TodayActivity")(...Object.values(deps));
  const el = document.querySelector("main"), root = createRoot(el);
  try {
    await act(async () => root.render(React.createElement(Card, { onReading() {} })));
    const room = el.querySelector('[data-tq-day-room="activity"]');
    assert.equal(room.style.minHeight, "180.4px");
    await act(async () => failInitial(timeout()));
    assert.match(el.textContent, /Retry now/);
    assert.ok(el.firstElementChild === room, "the timeout keeps the same activity wrapper");
    assert.equal(room.style.minHeight, "180.4px", "the retry keeps the last successful height");
    await act(async () => el.querySelector("button").click());
    assert.match(el.textContent, /102 tokens/);
    assert.equal(room.style.minHeight, "", "a successful retry releases the reserved height");
    await act(async () => refresh());
    assert.match(el.textContent, /took too long/);
    assert.match(el.textContent, /102 tokens/);
    await act(async () => el.querySelector("button").click());
    assert.match(el.textContent, /104 tokens/);
    assert.doesNotMatch(el.textContent, /Retry now/);
  } finally {
    await act(async () => root.unmount());
    dom.window.close();
  }
});
