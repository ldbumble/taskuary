// THE BOARD'S CARDS AT A GLANCE (2026-12-27): title first, the agent and its state said once, nothing under 11px, and each column in the colour its state
// has in the Tasks list. And picking a task there never changes its row's size.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
const read = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");
const board = read("BoardView.jsx"), ui = read("ui.jsx"), tasks = read("TasksView.jsx");
const face = board.slice(board.indexOf("{COLS.map((col) =>"), board.indexOf("New's own \"Give an agent a job\""));
const pane = ui.slice(ui.indexOf("export const WorkPane = "), ui.indexOf("export const WorkLine = "));

test("the card: title first, one line of who, and no letter under 11px", () => {
  assert.ok(face.indexOf("{t.Title}") > 0 && face.indexOf("{t.Title}") < face.indexOf("{t.ref}"));
  assert.doesNotMatch(face, /open →|label=\{t\.Kind\}|agentBadge/);
  for (const [n, src] of [["card", face], ["pane", pane], ["queued", read("QueuedStart.jsx")]])
    for (const [, px] of src.matchAll(/fontSize: (?:compact \? )?(\d+(?:\.\d+)?)/g)) assert.ok(Number(px) >= 11, `${n}: ${px}px`);
  assert.match(board, /const SMALL = 11\b/);
});

test("the card says a state only when it is not its column's", () => {
  const src = /export const stateWord = ([\s\S]*?);\n/.exec(board)[1], stateWord = new Function(`return ${src}`)();
  const t = (key, word, column, more = {}) => ({ State: { key, word, column }, ...more });
  assert.equal(stateWord(t("working", "agent working", "working"), "agent working"), "");
  assert.equal(stateWord(t("saved", "stopped and saved", "left"), "agent stopped"), "stopped and saved");
  assert.equal(stateWord(t("held", "trust required", "queued"), "waiting to start"), "trust required");
  assert.equal(stateWord(t("start_failed", "couldn't start", "queued", { Queued: {} }), "waiting to start"), "", "its queued start says why");
  assert.equal(stateWord(t("approve", "ready to send", "agentdone", { ReviewStatus: "pending" }), "agent finished"), "", "its draft's chip says it");
  assert.equal(stateWord(t("closed", "done", "agentdone"), "agent finished"), "");
  assert.equal(stateWord({}, "agent working"), "");
});

test("a column's mark and colour are the Tasks list's own, off one table", () => {
  assert.match(board, /ink: ROLES\[m\.role\]\.mark/);
  assert.doesNotMatch(board.slice(board.indexOf("const COLS = ["), board.indexOf("const titleOf")), /#[0-9a-f]{6}|ALERT/);
  assert.match(ui, /key: "working", label: WORD\.working, solid: ROLES\.working\.solid/, "...and the \"in progress\" pill's");
});

test("picking a task draws its ring inside the row", () => {
  const row = tasks.slice(tasks.indexOf('data-tq-task-row=""'), tasks.indexOf("THE TITLE FIRST"));
  assert.match(row, /border: `1px solid \$\{sel \?/); assert.match(row, /borderLeft: `3px solid/); assert.match(row, /inset 0 0 0 1px/);
});
