import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { JSDOM } from "jsdom";
import { EASE, LAND, STEP, glider, gliderOf } from "../src/chatGlide.js";

// THE CHAT MAKES ROOM IN ONE GLIDE (the owner, 2026-12-24: "don't jump it"): it is placed at once, and drawn from where it stood
const chat = () => {
  const { window } = new JSDOM('<div class="tq-aui-viewport"><div class="tq-sheet"><div class="tq-conv"><p data-tq-item="1"></p></div><i></i></div></div>', { pretendToBeVisual: true }), { document } = window;
  const view = document.querySelector(".tq-aui-viewport"), conv = document.querySelector(".tq-conv"), ran = []; let at = { 1: 400 }, shown = 0;
  const live = () => ran.filter((a) => !a.off && a.effect.target === conv);
  window.HTMLElement.prototype.getBoundingClientRect = function () { return { top: this === view ? 0 : (at[this.dataset.tqItem] ?? 0) + (live().length ? shown : 0) }; };
  window.HTMLElement.prototype.getClientRects = function () { return this.dataset.tqItem in at ? [1] : []; };
  window.HTMLElement.prototype.animate = function (frames, o) { shown = +/-?[\d.]+/.exec(frames[0].transform)[0]; const a = { el: this, from: shown, o, currentTime: 0, effect: { target: this, getTiming: () => o }, cancel() { this.off = true; } }; ran.push(a); return a; };
  const was = Object.fromEntries(["getComputedStyle", "matchMedia"].map((k) => [k, globalThis[k]]));
  Object.assign(globalThis, { getComputedStyle: () => ({ transform: live().length ? `matrix(1, 0, 0, 1, 0, ${shown})` : "none" }), matchMedia: () => ({ matches: false }) });
  return { window, view, conv, ran, live, move: (o) => { at = { ...at, ...o }; }, paint: (y) => { shown = y; }, end: () => { Object.assign(globalThis, was); window.close(); } };
};

test("what was read starts where it stood, and what comes in as it glides joins the one glide", () => {
  const c = chat(); try {
    const g = glider(c.view, c.conv); g.look(); c.move({ 1: 340 });
    const by = g.look(true); assert.equal(by, 60); g.go(by);
    assert.deepEqual(c.ran.map((a) => [a.el.className, a.from, a.o.duration, a.o.easing]), [["tq-conv", 60, STEP, EASE], ["", 60, STEP, EASE]], "the rows, and the working line under them, together");
    c.paint(25); c.move({ 1: 320 }); g.go(g.look(true));
    assert.equal(c.live()[0].from, 45, "20 more, from what was left of the first: it never goes back, and never jumps"); assert.equal(c.live().length, 1);
  } finally { c.end(); }
});

test("sending a reply glides only the net screen movement when the banner above the chat disappears", () => {
  const c = chat(); try {
    let viewportTop = 267;
    c.view.getBoundingClientRect = () => ({ top: viewportTop });
    const g = glider(c.view, c.conv); g.look();
    viewportTop -= 62;
    c.move({ 1: 379 });
    const by = g.look(true);
    assert.equal(by, 21);
    g.go(by);
    assert.equal(c.conv.firstElementChild.getBoundingClientRect().top, 400);
    viewportTop -= 30;
    assert.equal(g.look(true), 0, "a stationary row stays still");
  } finally { c.end(); }
});

test("a row that is in the page and not drawn yet is no place to go by", () => {
  const c = chat(); try {
    const g = glider(c.view, c.conv); c.conv.append(Object.assign(c.window.document.createElement("p"), { innerHTML: "" })); c.conv.lastChild.dataset.tqItem = "unborn"; g.look();
    c.move({ 1: 360, unborn: 500 }); assert.equal(g.look(true), 40, "by the row that was drawn"); c.move({ 1: 300, unborn: 440 }); assert.equal(g.look(true), 60, "and by the new one from then on");
  } finally { c.end(); }
});

test("places are read as they are laid out, whatever is painted", () => {
  const c = chat(); try {
    const g = glider(c.view, c.conv); g.look(); g.go(80); const top = () => c.conv.firstElementChild.getBoundingClientRect().top;
    assert.equal(top(), 480); g.bare(() => { assert.equal(top(), 400); assert.equal(g.left(), 80); g.bare(() => assert.equal(top(), 400)); }); assert.equal(top(), 480, "and the glide goes on where it was");
  } finally { c.end(); }
});

test("a line of his moves the chat in step with its rise, and his own scroll takes over at once", () => {
  const c = chat(); try {
    const g = glider(c.view, c.conv); assert.equal(gliderOf(c.view), g); g.lands(); assert.ok(g.landing()); g.go(60); assert.equal(c.live()[0].o.duration, LAND);
    c.view.scrollTop = 500; c.paint(30); assert.equal(g.yield(), 30); assert.equal(c.view.scrollTop, 470, "nothing moves under his finger"); assert.equal(c.live().length, 0);
    assert.equal(g.landing(), false, "the next layout cannot restart the interrupted landing");
    globalThis.matchMedia = () => ({ matches: true }); g.go(60); assert.equal(c.live().length, 0, "still where motion is turned down");
  } finally { c.end(); }
});

test("the rise and the glide are one motion, and the sheet adds nothing to the chat's length", () => {
  const css = readFileSync(new URL("../src/generalWorkspace.css", import.meta.url), "utf8");
  assert.equal(+css.match(/--tq-land-time: ([\d.]+)s/)[1] * 1000, LAND); assert.ok(css.match(/\.tq-land-air \[data-tq-land\] \{[^}]*\}/)[0].includes(EASE));
  const sheet = css.match(/\.tq-sheet \{[^}]*\}/)[0]; assert.match(sheet, /overflow-y: clip/);
const room = sheet.match(/margin-bottom: calc\(-1 \* \((.*?)\)\);/)[1];
  assert.equal(sheet.match(/padding-bottom: calc\((.*?)\);/)[1], `${room} + var(--tq-foot-gap)`, "it reaches into the foot room, and takes none but what the box gives it");
  assert.match(css, /\.tq-aui-thread > \.tq-aui-footer \{[^}]*margin-top: calc\(-1 \* var\(--tq-foot-gap\)\)/, "and that room the box's strip gives back");
});
