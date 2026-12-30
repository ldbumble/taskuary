// CONNECTIONS ON A PHONE (2026-12-27): its 21 section chips stood in eleven lines, and what is connected began at the foot of the screen. Past a
// handful, a page's sections are one row there that slides, the lit chip in view; a desk, and a page with a few, wrap as they did.
import { readFileSync } from "node:fs";
import test from "node:test";
import assert from "node:assert/strict";
const src = readFileSync(new URL("../src/CanvasBrowse.jsx", import.meta.url), "utf8");

test("only a phone's width slides, and only a page of many sections", () => {
  assert.match(src, /const MANY = 8, slideSx = \{ "@media \(max-width: 599\.95px\)": \{ flexWrap: "nowrap", overflowX: "auto"/);
  assert.match(src, /many = sections\.length > MANY/);
  assert.match(src, /const slides = many && !folded && !compact/, "a card open and the Connections category picker can wrap");
  assert.match(src, /\.\.\.\(slides \? slideSx : \{\}\)/);
});

test("more to come is seen: the row fades out on the side that has more, and on no other", () => {
  assert.match(src, /maskImage: "linear-gradient\(90deg, transparent, [^"]*#000 var\(--tq-more-left, 0px\), #000 calc\(100% - var\(--tq-more-right, 56px\)\), [^"]*transparent\)"/);
  const at = src.indexOf("const FADE = 56"), edges = new Function(`${src.slice(at, src.indexOf("\n\n", at))} return edges;`)();
  const seen = (scrollLeft) => { const put = {}; edges({ scrollLeft, scrollWidth: 2900, clientWidth: 300, style: { setProperty: (k, v) => { put[k] = v; } } }); return [put["--tq-more-left"], put["--tq-more-right"]]; };
  assert.deepEqual([seen(0), seen(20), seen(1300), seen(2600)], [["0px", "56px"], ["20px", "56px"], ["56px", "56px"], ["56px", "0px"]]);
  assert.match(src, /"@media \(pointer: coarse\)": \{ scrollbarWidth: "none"/, "a finger needs no bar; a mouse keeps the app's own");
});

test("the lit chip is brought to the middle by moving the row, never the page", () => {
  const at = src.indexOf("const chips = useRef(null)"), move = src.slice(at, src.indexOf("return (\n", at));
  assert.match(move, /useLayoutEffect\(/); assert.match(move, /box\.scrollTo\(\{ left: /); assert.doesNotMatch(move, /scrollIntoView|top:/);
  assert.match(move, /prefers-reduced-motion: reduce/); assert.match(move, /\[slides, section, folded, sections\.length\]/);
  assert.match(move, /new ResizeObserver\(\(\) => \{ if \(box\.clientWidth !== width\) \{ width = box\.clientWidth; place\("auto"\); \} \}\)/, "and again when the phone is turned");
});

test("the open tab above it is made whole a second time, unless the row was pressed meanwhile", () => {
  assert.match(src, /setTimeout\(\(\) => bring\(false\), 360\), u = setTimeout\(\(\) => bring\(true\), 1200\)/);
  assert.match(src, /his = \(\) => clearTimeout\(u\);\s*strip\?\.addEventListener\("pointerdown", his\)/);
});
