// ON A PHONE AND BY KEYBOARD (2026-12-25): what the 430px and the Tab-key pictures showed squeezed, cut or unlit
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");

test("New's box gives its words the whole width on a phone, its tools under them", () => {
  const box = read("NewSheet.jsx").match(/data-tq-new-agent-box="" sx=\{\{([\s\S]*?)\}\}>/)?.[1] || "";
  assert.match(box, /max-width: 599\.95px/);
  assert.match(box, /"& \.tq-aui-composer": \{ flexWrap: "wrap" \}/);
  assert.match(box, /"& \.tq-aui-input": \{ order: -1, flex: "1 0 100%" \}/);
  assert.match(box, /:has\(> \[data-tq-switch-ai\]\)": \{ flex: "1 1 0", minWidth: 0/, "the AI gives way, so Send stays on the tools' own line");
});

test("the open tab is brought in whole once the row's arrows have taken their room", () => {
  const src = read("CanvasBrowse.jsx"), at = src.indexOf("const row = useRef(null)");
  assert.ok(at > 0 && at < src.indexOf("if (!live) return null;"), "before the early return, as every hook");
  assert.match(src.slice(at, at + 900), /scrollBy\(\{ left: off/);
  assert.match(src, /\{tabs && <Box ref=\{row\}/);
});

// AND BY KEYBOARD: Tab lit a Material button with a pulsing gray disc and the app's plain ones with the browser's own ring
test("every press wears one ring on keyboard focus, and any rule of its own still wins", () => {
  const css = read("appTheme.css"), ring = "outline: 2px solid var(--tq-link, #55697a); outline-offset: 2px;";
  assert.ok(css.includes(`[tabindex="0"]):focus-visible { ${ring} }`));
  assert.match(css, /\n:where\(button, a, summary,/, "as light as a rule can be, so a press's own ring is kept");
  assert.ok(css.includes(`html .MuiButtonBase-root:where(.Mui-focusVisible) { ${ring} }`));
  assert.ok(css.includes("html .MuiButtonBase-root:where(.Mui-focusVisible) .MuiTouchRipple-root { display: none; }"), "and the pulse is gone");
  assert.doesNotMatch(css, /\.tq-turn-frame \.MuiButtonBase-root\.Mui-focusVisible/, "no second rule for a card: it outranked a switch's inside ring, and the switch cut it off");
  assert.match(css, /html \.MuiLink-root\.Mui-focusVisible \{ outline: 2px solid/, "Material's link asks for the browser's own ring");
});
