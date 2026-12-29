// COMPUTER USE, AS THE OWNER MEETS IT (the computer-use walk, 2026-10-25): a browser step reads as what it did whichever AI ran it, the
// brain menu says which AI can use the browser and be held, and the pane says when it starts, closes, or is being signed in. The JSX
// never loads under node --test, so the components are pinned by their source; the arithmetic and the words by their functions.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { browserStep, describeCall } from "../src/agentSteps.js";
import { viewportFor } from "../src/browserSplit.js";

const src = (name) => fs.readFileSync(path.join(process.cwd(), "src", name), "utf8").replace(/\r\n/g, "\n");

test("a Codex or Gemini browser step reads as what it did, not 'Ran agent-browser click'", () => {
  const say = (command) => describeCall("shell", { command }).summary;
  assert.equal(say("agent-browser open https://billing.vendor.example/invoices"), "Opened billing.vendor.example in the browser");
  assert.equal(say("agent-browser snapshot -i -c"), "Looked at the page");
  assert.equal(say("agent-browser click '@e2'"), "Clicked on the page");
  assert.equal(say('agent-browser find role button "Pay now" click'), "Clicked 'Pay now'");
  assert.equal(say('agent-browser find label "Email" fill "alex@northwind.example"'), "Typed into 'Email'");
  assert.equal(say('agent-browser fill @e1 "Northwind"'), "Typed into a box");
  assert.equal(say("agent-browser --session tq-1 back"), "Went back a page");
  assert.equal(browserStep(["frobnicate"]).summary, "Used the browser (frobnicate)");
});

test("Claude's own description of a browser step still wins over the verb, in the tense of the step", () => {
  const s = describeCall("Bash", { command: "agent-browser click '@e12'", description: "Press the pay button for invoice INV-1001" });
  assert.equal(s.summary, "Pressed the pay button for invoice INV-1001");
  assert.equal(s.kind, "page");
});

test("a laptop's pane draws the page at a readable scale", () => {
  assert.equal(viewportFor(538, 347).w, 980);       // 1366x768: was 1200, the page at ~45%
  assert.equal(viewportFor(900, 600).w, 1200);      // a desktop pane keeps the desktop width
});

