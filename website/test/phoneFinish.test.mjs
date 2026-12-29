// ON A PHONE AND BY KEYBOARD (2026-12-25): what the 430px and the Tab-key pictures showed squeezed, cut or unlit
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");

test("every box gives its words the whole width, its tools under them - by the one box's own rule, at every width and every door", () => {
  assert.match(read("NewSheet.jsx"), /<Box data-tq-new-agent-box="">/, "New has no look of its own round the shared box");
  const css = read("generalWorkspace.css");
  assert.match(css, /\n\.tq-aui-composer \{[^}]*flex-wrap: wrap/);
  assert.match(css, /\n\.tq-aui-composer > \.tq-aui-input \{ order: -1; flex: 1 0 100%; height: 2lh/);
  assert.match(css, /:has\(> \[data-tq-switch-ai\]\) \{ max-width: calc\(100% - \d+px\)/, "the AI gives way, so Send stays on the tools' own line");
  assert.doesNotMatch(css, /@(media|container)[^{]*\{\s*\.tq-aui-composer/, "one box, one look");
});

// SEVERAL PILLS IN THE BOX (the owner, 2026-12-29): as many as stand whole, the rest behind the last one
test("the pills in the box stand whole, or behind one that counts them", async () => {
  const src = read("promptImages.jsx"), at = src.indexOf("const GAP = 4"), code = src.slice(at, src.indexOf("function useWhole"));
  const { wholeOnes } = await import(`data:text/javascript,${encodeURIComponent(code)}`);
  assert.equal(wholeOnes([100, 100, 100], 400, 3), 3);
  assert.equal(wholeOnes([100, 100, 100], 300, 3), 2, "the third goes behind +1 more, which has its own room");
  assert.equal(wholeOnes([100, 100, 100], 400, 6), 3, "three of six, and +3 more");
  assert.equal(wholeOnes([170, 150, 150], 133, 3), 0, "on a phone: 3 attached");
  assert.equal(wholeOnes([240], 133, 1), 1, "one alone is cut, never gone");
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
