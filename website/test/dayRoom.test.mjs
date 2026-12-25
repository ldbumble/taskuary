// THE HOME PAGE OPENS IN ITS PLACE (2026-12-25): each pane of the day holds the height it had last time until what it draws is in
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { transformSync } from "esbuild";
import { JSDOM } from "jsdom";
import React, { act } from "react";
import { createRoot } from "react-dom/client";

const read = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");

test("a loading pane stands at its last height, a settled one at its own, and an opened tokens list is never the height kept", async () => {
  const dom = new JSDOM("<main></main>", { pretendToBeVisual: true, url: "http://localhost/" });
  globalThis.window = dom.window; globalThis.document = dom.window.document; globalThis.IS_REACT_ACT_ENVIRONMENT = true;
  let tall = 180.4;
  Object.defineProperty(dom.window.HTMLElement.prototype, "clientWidth", { get: () => 640 });
  dom.window.HTMLElement.prototype.getBoundingClientRect = () => ({ height: tall });
  const RO = class { observe() {} disconnect() {} };
  const { code } = transformSync(read("dayRoom.jsx").replace(/^import .*$/gm, "").replace("export default function", "function"), { loader: "jsx" });
  const Room = new Function("React", "useLayoutEffect", "useRef", "ResizeObserver", `${code};return DayRoom`)(React, React.useLayoutEffect, React.useRef, RO);
  const el = document.querySelector("main");
  const draw = async (props, child = "words") => { const root = createRoot(el); await act(async () => root.render(React.createElement(Room, props, child)));
    const h = el.firstChild.style.minHeight; await act(async () => root.unmount()); return h; };
  try {
    assert.equal(await draw({ name: "activity", settled: false }), "", "a first load has no height to hold");
    assert.equal(await draw({ name: "activity", settled: true }), "", "settled, its own height");
    assert.equal(await draw({ name: "activity", settled: false }), "180.4px", "the next load holds the last one");
    assert.equal(await draw({ name: "agenda", settled: false }), "", "each pane its own");
    tall = 0;
    await draw({ name: "tasks", settled: true }, null);
    assert.equal(await draw({ name: "tasks", settled: false }), "", "an empty pane holds nothing the next time");
    tall = 900;
    await draw({ name: "activity", settled: true }, React.createElement("details", { open: true }));
    assert.equal(await draw({ name: "activity", settled: false }), "180.4px", "opened to read, it is not the next load's height");
  } finally { dom.window.close(); }
});

test("each pane of the day that lands late is in its own room", () => {
  assert.match(read("AssistantView.jsx"), /<DayRoom name="activity" settled=\{!!data\}>/);
  // ...and the room outlives its pane, or a pane gone for good is held at its old height for ever
  assert.match(read("assistantCards.jsx"), /\n +<DayRoom name="agenda" settled=\{cal !== "loading"\}>\{cal && /);
  assert.match(read("assistantCards.jsx"), /\n +<DayRoom name="tasks" settled=\{!loading\}>\{waits && /);
});
