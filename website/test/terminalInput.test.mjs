import assert from "node:assert/strict";
import test from "node:test";
import { pastedImageFiles, pastedImagePrompt } from "../src/terminalInput.js";

test("terminal paste intercepts image files and leaves ordinary clipboard data alone", () => {
  const png = { name: "screen.png", type: "image/png" };
  const text = { name: "notes.txt", type: "text/plain" };
  const items = [
    { kind: "string", type: "text/plain", getAsFile: () => null },
    { kind: "file", type: "text/plain", getAsFile: () => text },
    { kind: "file", type: "image/png", getAsFile: () => png },
  ];
  assert.deepEqual(pastedImageFiles({ items }), [png]);
  assert.deepEqual(pastedImageFiles(null), []);
});

test("pasted image paths become a prompt the coding CLI can open", () => {
  assert.equal(pastedImagePrompt([]), "");
  assert.equal(pastedImagePrompt(["C:\\shots\\one.png"]),
    'Pasted image - open it with your image/Read tool: "C:\\shots\\one.png"');
  assert.equal(pastedImagePrompt(["a.png", "b.jpg"]),
    'Pasted images - open them with your image/Read tool: "a.png" "b.jpg"');
});

// the owner's live app, 2026-12-07: Claude's sign-in asked for its code, he pasted it into the pane and nothing came - Windows' pseudo-console
// dropped xterm's bracketed paste. One line goes in as typed; several lines stay a paste
test("one pasted line goes in as typed; an image or several lines do not", async () => {
  const { pastedLine } = await import("../src/terminalInput.js");
  const cb = (t) => ({ getData: (k) => (k === "text/plain" ? t : "") });
  assert.equal(pastedLine(cb("w23ccv8rba#w0zIdkzXas\r\n")), "w23ccv8rba#w0zIdkzXas");
  assert.equal(pastedLine(cb("line one\nline two")), "");
  assert.equal(pastedLine(cb("")), "");
});
