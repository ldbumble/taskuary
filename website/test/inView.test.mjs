// A LIT MOVE IS ONE THE OWNER CAN SEE (the Advisor matrix's phone pass, 2026-10-20): at 390px a refused send's Redraft stood under the
// phone's docked strip and row - in view by its box, covered by the dock. What covers it is read off the screen and scrolled clear.
import test from "node:test";
import assert from "node:assert/strict";
import { bringIntoView, coverOf, floorOf, rowAcross, shiftFor } from "../src/inView.js";

test("a move that is not drawn (its drawer shut) is never brought into view: nothing scrolls for it (the walk's SEEN, 2026-10-27)", () => {
  const was = globalThis.document;
  let touched = 0;
  globalThis.document = { elementFromPoint: () => { touched += 1; return {}; } };
  try {
    const el = { getBoundingClientRect: () => ({ top: 0, height: 0, bottom: 0 }), getClientRects: () => [], scrollIntoView: () => { touched += 1; }, parentElement: null };
    bringIntoView(el);
    assert.equal(touched, 0);
  } finally { globalThis.document = was; }
});

const box = (top, height) => ({ top, height, bottom: top + height });

test("a move under a dock is scrolled up past it, one under a pinned head down from it - read off the screen, not the move", () => {
  // the phone's case: a 275px dock whose middle stands ABOVE the Redraft at its foot - still a dock, below
  assert.equal(shiftFor(box(688, 30), box(464, 275), 844), 688 + 30 - 464 + 8);
  assert.equal(shiftFor(box(40, 30), box(0, 56), 844), -(56 - 40 + 8), "a head over the top half sends it down");
});

test("the cover is the box that holds its place while the page scrolls under it, else what was hit", () => {
  const dock = { nodeType: 1, pos: "sticky" }, row = { nodeType: 1, pos: "static", parentElement: dock }, chip = { nodeType: 1, pos: "static", parentElement: row };
  const el = { nodeType: 1 };
  assert.equal(coverOf(chip, el, (e) => ({ position: e.pos })), dock);
  const plain = { nodeType: 1, pos: "static", parentElement: null };
  assert.equal(coverOf(plain, el, (e) => ({ position: e.pos })), plain);
});

test("a held move's floor is the dock's top inside the scroller, else the scroller's foot", () => {
  const body = { getBoundingClientRect: () => box(144, 601) };
  const withDock = { querySelector: () => ({ getBoundingClientRect: () => box(470, 275) }) };
  assert.equal(floorOf(body, withDock), 470);
  assert.equal(floorOf(body, { querySelector: () => null }), 745, "no dock - the desktop's is outside the conversation");
  assert.equal(floorOf(body, { querySelector: () => ({ getBoundingClientRect: () => box(900, 40) }) }), 745, "a dock below the scroller does not cover it");
});

test("the row standing across a scroller's top edge is found - a line-sized box, never the draft's tall text (the owner, 2026-10-26)", () => {
  const node = (top, height, parentElement = null) => ({ parentElement, getBoundingClientRect: () => box(top, height) });
  const p = { ...node(200, 500), contains: () => true };
  const section = node(180, 500, p), head = node(190, 22, section), word = node(192, 16, head);
  assert.equal(rowAcross(p, word), head, "\"Result\" half under the edge is the row, not the section round it");
  const draft = node(100, 400, p);
  assert.equal(rowAcross(p, draft), null, "a tall draft cut by the edge scrolls as text does");
  const clear = node(204, 22, section);
  assert.equal(rowAcross(p, clear), null, "a row wholly below the edge is not cut");
});

// THE CARD HELD WHERE HE SEES IT, WHEN WHAT IS UNDER IT GOES (the intent-box recording, Settings > Assistant: Intent-1's key and address
// taken off under the picker at the foot of the page - the body clamped and the picker slid 83px down under the pointer)
test("a body too short to put the held card back is given exactly the room it lacks, and none once it has enough", async () => {
  const { slackFor } = await import("../src/inView.js");
  // the card held at 531, the rows under it taken off: the body is 1057 tall in a 609 view - it reaches 448, 83 short
  assert.equal(slackFor({ want: 531, scrollHeight: 1057, clientHeight: 609, slack: 0 }), 83);
  // ...the rows come back: 1238 tall, plus the 83 it was given, reaches 629 - the room goes
  assert.equal(slackFor({ want: 531, scrollHeight: 1321, clientHeight: 609, slack: 83 }), 0);
  assert.equal(slackFor({ want: 200, scrollHeight: 1238, clientHeight: 609, slack: 0 }), 0, "room enough: nothing added");
  const av = (await import("node:fs")).readFileSync(new URL("../src/AssistantView.jsx", import.meta.url), "utf8");
  assert.match(av, /room\(slackFor\(\{ want, scrollHeight: el\.scrollHeight, clientHeight: el\.clientHeight, slack \}\)\)/);
  assert.match(av, /const release = \(\) => \{ pin\.current = false; remember\(\); \};/, "his press: held from where he sees it then");
  assert.match(av, /const bar = \(e\) => \{ if \(e\.target === el\) own\(\); else release\(\); \};/);
});
