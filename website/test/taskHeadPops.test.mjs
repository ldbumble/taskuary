import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { transformSync } from "esbuild";
import { JSDOM } from "jsdom";
import React, { act } from "react";
import { createRoot } from "react-dom/client";

test("a wider task head closes the compact menu and releases the chat scroll position", (t) => {
  const dom = new JSDOM("<main></main>", { pretendToBeVisual: true });
  const { window } = dom;
  const { document } = window;
  for (const key of ["window", "document", "HTMLElement", "DocumentFragment"]) globalThis[key] = window[key];
  globalThis.IS_REACT_ACT_ENVIRONMENT = true;
  t.mock.method(window.HTMLElement.prototype, "getBoundingClientRect", () => new window.DOMRect(10, 10, 24, 24));
  const root = createRoot(document.querySelector("main"));
  t.after(() => {
    act(() => root.unmount());
    window.close();
    for (const key of ["window", "document", "HTMLElement", "DocumentFragment", "IS_REACT_ACT_ENVIRONMENT"]) delete globalThis[key];
  });

  const source = readFileSync(new URL("../src/TaskHeadPops.jsx", import.meta.url), "utf8");
  const { code } = transformSync(source, { loader: "jsx", format: "cjs" });
  const mod = {};
  new Function("module", "require", code)(mod, createRequire(import.meta.url));
  const HeadPops = mod.exports.default;
  const pops = [{ id: "chat-detail", title: "Chat detail", body: "Detail options" }];
  const render = (slim) => act(() => root.render(React.createElement("section", { "data-tq-task-page": "" },
    React.createElement("div", { className: "tq-aui-viewport" }),
    React.createElement(HeadPops, { slim, pops }))));
  const find = (selector) => document.querySelector(selector);
  const scrollTo = (top) => {
    const viewport = find(".tq-aui-viewport");
    viewport.scrollTop = top;
    viewport.dispatchEvent(new window.Event("scroll"));
    return viewport.scrollTop;
  };

  render(true);
  act(() => find("[data-tq-head-more]").click());
  assert.ok(find('[role="menuitem"][data-tq-head-pop="chat-detail"]'));
  render(false);
  render(true);
  assert.equal(find("[data-tq-head-more]").getAttribute("aria-expanded"), "false");

  act(() => find("[data-tq-head-more]").click());
  act(() => find('[role="menuitem"][data-tq-head-pop="chat-detail"]').click());
  assert.ok(find("[data-tq-head-pop-body=chat-detail]"));
  assert.equal(scrollTo(50), 0);
  render(false);
  assert.equal(scrollTo(60), 60);
  render(true);
  assert.equal(find("[data-tq-head-pop-body=chat-detail]"), null);
});
