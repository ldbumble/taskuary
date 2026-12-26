// ONE SCROLLBAR LOOK (2026-12-26): Chrome and Edge drop the app's own bar (theme.jsx) on any box that sets scrollbar-width or scrollbar-color, and
// draw the browser's gray one with its arrows - the chat of an open task wore it beside the app's
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";

const dir = new URL("../src/", import.meta.url);
test("no box asks for a scrollbar of its own, except where the app's cannot be drawn", () => {
  const bad = [];
  for (const f of readdirSync(dir).filter((x) => /\.(css|jsx?)$/.test(x))) {
    const s = readFileSync(new URL(f, dir), "utf8").replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
    for (const line of s.split("\n")) {
      if (/@supports not selector\(::-webkit-scrollbar\)/.test(line)) continue;
      if (/scrollbar-width:(?!\s*(?:none|auto))|scrollbarWidth:(?!\s*"(?:none|auto))|scrollbar-?[cC]olor:/.test(line)) bad.push(`${f}: ${line.trim().slice(0, 90)}`);
    }
  }
  assert.deepEqual(bad, []);
});
