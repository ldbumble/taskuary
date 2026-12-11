// A STANDING CARD NEVER CHANGES ITS WIDTH (a replay of a real task, 2026-12-11: card 1178 went 614 -> 355 px while it stood). The frame had only a
// cap (max-width), so wherever it was laid out to fit its content - and its kept width (Artifact useKeptWidth) was not there on a redraw - its
// width was its words', its tabs', its result line's or a loading picture's. The chat sets it (rule 14: "a drop wider than half the chat, never
// past it"): every frame but a dashboard is --tq-turn-item wide, whatever is in it.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const css = readFileSync(new URL("../src/appTheme.css", import.meta.url), "utf-8").replace(/\/\*[\s\S]*?\*\//g, "");
const rules = [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)].map(([, sel, body]) => [sel.trim(), Object.fromEntries(body.split(";")
  .map((d) => d.split(":")).filter((d) => d.length > 1).map(([k, ...v]) => [k.trim(), v.join(":").trim()]))]);
const widthOf = (pick) => rules.filter(([sel]) => pick(sel)).map(([, d]) => d.width).filter(Boolean).pop();

test("a card's frame is the chat's card width, never its content's", () => {
  assert.equal(widthOf((sel) => /^\.tq-turn-frame(\.tq-turn-frame)?$/.test(sel)), "var(--tq-turn-item)",
    "the frame sets its width from the chat: with a cap alone, a frame laid out to fit its content narrows to its words");
});

test("only a dashboard frame takes another width - the chat's whole", () => {
  const other = rules.filter(([sel, d]) => /tq-turn-frame/.test(sel) && d.width && d.width !== "var(--tq-turn-item)");
  assert.deepEqual(other.map(([sel, d]) => [sel, d.width]), [[".tq-turn-frame.tq-turn-wide.tq-turn-wide", "100%"]]);
});
