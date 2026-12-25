// HOW HIS LINE LANDS (landLine.js; the owner, 2026-12-24: "it gets bigger, and then it gets smaller as it lands ... don't jump it"): it sinks to its
// size where it stands, once and never again, and is painted only
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { JSDOM } from "jsdom";
import { cameIn, floatUp, landed, landing, riseOf, seats, sent, waitedFor } from "../src/landLine.js";

test("his line lands once, where it stands: sent at rest, or heard after its wait here", () => {
  const look = {}; sent("l1"); assert.equal(landing("l1", "Hi"), "sent"); landed("l1"); assert.equal(landing("l1", "Hi"), "", "never again");
  waitedFor(look, 7, ["l2", "l3"]); assert.equal(landing("l2"), "", "still waiting by the box");
  waitedFor(look, 7, ["l3"]); assert.equal(landing("l2", "x".repeat(200)), "heard long"); landed("l2");
  waitedFor(look, 8, []); assert.equal(landing("l3"), "", "heard while he was on another task: drawn as it stands");
  assert.equal(landing("old"), "", "a line of a chat he opens");
});

test("whatever comes in on the right while he has the task open lands the same way, and nothing he opened does", () => {
  const look = {}, wall = {}; cameIn(look, 7, ["m:1", "l9"]); assert.equal(landing("m:1"), "", "there as he opened it");
  cameIn(look, 7, ["m:1", "l9", "m:2", "w:3"]); assert.equal(landing("m:2", "Ok"), "sent"); assert.equal(landing("w:3", "x".repeat(300)), "sent long"); landed("m:2"); landed("w:3");
  cameIn(look, 7, ["m:1", "l9", "m:2", "w:3"]); assert.equal(landing("m:2"), "", "once");
  cameIn(wall, 5, ["m:8"]); cameIn(look, 7, ["m:1", "l9", "m:2", "w:3", "m:9"]); assert.equal(landing("m:9"), "sent", "another chat drawn beside it takes nothing from it"); landed("m:9");
  cameIn(look, 7, ["m:0", "m:1", "l9", "m:2", "w:3", "m:9"]); assert.equal(landing("m:0"), "", "an older one, read later, came in before");
  cameIn(look, 8, ["m:5"]); cameIn(look, 7, ["m:1", "m:6"]); assert.equal(landing("m:6"), "", "came in while he was on another task: drawn as it stands");
  waitedFor(look, 9, ["l4"]); cameIn(look, 9, ["m:7"]); waitedFor(look, 9, []); cameIn(look, 9, ["m:7", "l4"]); assert.equal(landing("l4"), "heard", "his own that waited is heard, not new"); landed("l4");
});

test("his own comes up from behind the box he typed it in, and never a long way", () => {
  assert.deepEqual(riseOf({ top: 630, bottom: 670 }, 690), { by: 70, far: false, over: 0 }, "hidden behind the box at first, whole: a lift larger, and still under its edge");
  assert.deepEqual(riseOf({ top: 700, bottom: 740 }, 690), { by: 0, far: false, over: 0 }, "the chat itself brings it from under there");
  assert.equal(riseOf({ top: 870, bottom: 910 }, 690).over, 170, "and from far up the chat no deeper than that, so it is seen at once"); assert.equal(riseOf({ top: 760, bottom: 800 }, 690).over, 0, "...a little deeper is let be: the chat never steps for it");
  assert.deepEqual(riseOf({ top: 100, bottom: 140 }, 690), { by: 40, far: true, over: 0 }, "a chat with little in it: a short way still, coming into sight");
  assert.deepEqual(riseOf({ top: 560, bottom: 600 }, 690, true), { by: 80, far: false, over: 0 }, "one that waited over the box starts where it waited");
});

test("it flies over the chat, never in it: its place is kept, goes with the chat, and is his line again once it stands on it", async () => {
  const { window } = new JSDOM(`<main class="tq-aui-thread"><div class="tq-aui-viewport"><div data-tq-item="l1"><p data-tq-land="sent typed">Order 6 cases</p></div></div><div class="tq-aui-composer"></div></main>`, { pretendToBeVisual: true });
  const { document } = window, el = document.querySelector("p"), chat = document.querySelector("main"); let top = 600, still = false, done = 0;
  const was = Object.fromEntries(["document", "matchMedia"].map((k) => [k, globalThis[k]]));
  Object.assign(globalThis, { document, matchMedia: () => ({ matches: still }) });
  window.HTMLElement.prototype.getBoundingClientRect = function () { return this === el ? { left: 700, top, bottom: top + 40, width: 90 } : this.matches(".tq-aui-composer") ? { top: 690, bottom: 730 } : { left: 0, top: 0, bottom: 780, width: 800 }; };
  Object.defineProperty(el, "offsetWidth", { get: () => 90 });
  const air = () => document.querySelector(".tq-land-air");
  try {
    still = true; assert.equal(floatUp(el, () => done++), null); assert.equal(air(), null, "still where motion is turned down"); still = false;
    floatUp(el, () => done++, 690);
    assert.equal(air().parentElement.className, "tq-aui-thread", "over the chat"); assert.equal(document.querySelectorAll(".tq-aui-viewport .tq-land-air").length, 0, "nothing added to what scrolls");
    assert.equal(air().style.bottom, "56px", "cut off behind the box, never seen under it");
    const copy = air().querySelector("p").style; assert.equal(copy.getPropertyValue("--tq-land-rise"), "100px"); assert.equal(copy.getPropertyValue("--tq-land-seen"), "1", "solid from its first frame");
    assert.ok(el.hasAttribute("data-tq-in-air"), "its place is kept, empty"); assert.equal(air().getAttribute("aria-hidden"), "true");
    top = 540; assert.equal(seats(chat)[0].style.top, "540px", "the chat stepped up: it lands there");
    assert.equal(done, 0); air().querySelector("p").dispatchEvent(Object.assign(new window.Event("animationend"), { animationName: "tqLand" }));
    assert.equal(done, 1); assert.equal(air(), null); assert.equal(seats(chat).length, 0); assert.equal(el.hasAttribute("data-tq-in-air"), false, "his line, on the spot"); assert.equal(el.hasAttribute("data-tq-land"), false, "and never landing twice");
  } finally { Object.assign(globalThis, was); window.close(); }
});

test("painted only, one slow float with no bounce, and nothing moves where motion is turned down", () => {
  const css = readFileSync(new URL("../src/generalWorkspace.css", import.meta.url), "utf8"), i = css.indexOf("[data-tq-land]");
  assert.ok(css.slice(0, i).trimEnd().endsWith("@media (prefers-reduced-motion: no-preference) {"));
  assert.match(css.slice(i, css.indexOf("}", i)), /transform-origin: 100% 100%/, "its right edge stands still: never past the chat's");
  const frames = css.slice(css.indexOf("@keyframes tqWaitIn"), css.indexOf("/* WHOSE WORDS THEY ARE"));
  assert.deepEqual([...new Set([...frames.matchAll(/[{;]\s*([a-z-]+):/g)].map((m) => m[1]))].sort(), ["opacity", "scale", "translate"], "nothing that lays the page out again, or paints it");
  assert.deepEqual([...css.match(/@keyframes tqLand \{.*\}/)[0].matchAll(/scale: ([^;]+);/g)].map((m) => m[1]), ["var(--tq-land-from)", "1"], "larger, then its size: it never dips under it");
  // ...and coming up from behind the box it casts no shadow till it clears it: it showed down the box's side (on video, 2026-12-25)
  assert.match(css, /\.tq-land-air \[data-tq-land\]:not\(\[data-tq-in-air\]\)::after \{ animation-name: tqLandClears; \}/);
  assert.match(css, /@keyframes tqLandClears \{ from, 18% \{ opacity: 0; \}/);
  // ...long enough to see, short enough never to be waited for (the owner, 2026-12-25: "still a little too quick", "not too slow")
  const secs = +css.match(/--tq-land-time: ([\d.]+)s/)[1]; assert.ok(secs >= 0.8 && secs <= 1, `${secs} s`);
});
