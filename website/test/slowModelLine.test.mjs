// A MODEL ANSWERING SLOWER THAN ITS USUAL IS SAID ON THE WORKING LINE (the owner, 2026-12-04: a hard model at 45-60 s a call read as stuck):
// the task's status says it (taskstate `slow`, aiusage.pace), the chat's working line carries it, and it goes once the status drops it
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { workingLine } from "../src/chatStream.js";

const slow = "HIPAA AI's hard model (gemini-4-neon) is answering slowly right now - about 47 s a call, usually 3 s";
const label = (st) => st.label || "";

test("the working line names the model's pace beside what it is doing", () => {
  assert.equal(workingLine([], label, { slow }), slow);
  const parts = [{ type: "work", steps: [{ status: "running", label: "Reading budget.md" }] }];
  assert.equal(workingLine(parts, label, { slow, open: false }), `Reading budget.md · ${slow}`);
});

test("back to usual, the line is what it was", () => {
  assert.equal(workingLine([], label, {}), "");
  assert.equal(workingLine([], label, { slow: "" }), "");
});

test("a wait on him is said alone", () => {
  assert.equal(workingLine([], label, { slow, ask: "Waiting for you to sign in" }), "Waiting for you to sign in");
});

test("the chat reads it from the task's status", () => {
  const src = fs.readFileSync(path.join(import.meta.dirname, "../src/GeneralWorkspace.jsx"), "utf8");
  assert.match(src, /SlowCtx\.Provider value=\{list\?\.State\?\.slow/);
  assert.match(src, /slow(: | = )React\.useContext\(SlowCtx\)/);   // ...read on every render (ConvTurn), handed to the working line
});

test("a call whose card he answered never says it asks for his yes: what his press runs, else no words", () => {
  const parts = [{ type: "work", steps: [{ status: "running", label: "Asking for your yes", at: 1 }] }, { type: "card" }], now = 1663000;
  assert.match(workingLine(parts, label, { now }), /^Asking for your yes - 27m/);
  assert.equal(workingLine(parts, label, { now, pressed: "Running the command" }), "Running the command");
  assert.equal(workingLine(parts, label, { now, pressed: "" }), "");
});
