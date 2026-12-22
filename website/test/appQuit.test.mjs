// QUIT AND A WAITING UPDATE (the owner, 2026-10-25): Quit on the browser's top line - not in the desktop window, which has the tray's -
// with no box asking, the hover saying what stops; the page left behind says it has stopped; Update now with work running says what it
// waits for; and the Assistant's Updates link lights the real button.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { howLine, inDesktop, quitTitle, stoppedLines } from "../src/appQuit.js";

const src = (f) => fs.readFileSync(path.join(import.meta.dirname, "..", "src", f), "utf8");

test("Quit is for the browser: the desktop window has the tray's", () => {
  assert.equal(inDesktop({ pywebview: {} }), true);
  assert.equal(inDesktop({}), false);
  assert.equal(inDesktop(null), false);
});

test("the page left behind says it has stopped, and what stopped with it", () => {
  assert.deepEqual(stoppedLines([])[0], "Taskuary has stopped");
  assert.match(stoppedLines([])[1], /Nothing is lost/);
  assert.match(stoppedLines(["TQ-0012", "TQ-0014"])[1], /^The work on TQ-0012, TQ-0014 stopped with it/);
});

test("Quit's press shows the closing screen at once and says the window closes by itself (the owner, 2026-12-21: hung, not responding)", () => {
  assert.equal(stoppedLines([], false)[0], "Closing Taskuary…");
  assert.match(stoppedLines(["TQ-0012"], false)[1], /^Stopping the work on TQ-0012 and what Taskuary started - the window closes by itself/);
});
