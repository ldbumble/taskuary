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

// the owner, 2026-12-10: "i cant sign in because i cant paste in the code??" - Ctrl+V in the pane did nothing: xterm read it as the control
// character ^V and cancelled the key, so the browser never pasted; and a right-click's menu is shut in the desktop window
const pane = () => {
  const on = {}, sent = [], pasted = [], t = { sel: "" };
  const term = { attachCustomKeyEventHandler: (f) => { t.key = f; }, paste: (x) => pasted.push(x), focus: () => { t.focused = true; }, getSelection: () => t.sel };
  const el = { addEventListener: (k, f) => { on[k] = f; }, removeEventListener: (k) => { delete on[k]; } };
  const clip = { text: "", wrote: "", readText: async () => clip.text, writeText: async (x) => { clip.wrote = x; } };
  return { on, sent, pasted, t, term, el, clip, send: (m) => sent.push(m) };
};
const key = (o) => ({ type: "keydown", ctrlKey: false, metaKey: false, shiftKey: false, altKey: false, ...o });

test("every paste key is the browser's paste, on every system - never a control character typed at the CLI", async () => {
  const { wirePaste } = await import("../src/terminalInput.js");
  const p = pane(); wirePaste({ ...p, clipboard: p.clip, mac: false });
  // false: xterm leaves the key alone, the browser pastes, and the paste event below carries the text
  assert.equal(p.t.key(key({ key: "v", ctrlKey: true })), false);
  assert.equal(p.t.key(key({ key: "V", ctrlKey: true, shiftKey: true })), false);
  assert.equal(p.t.key(key({ key: "v", metaKey: true })), false);
  assert.equal(p.t.key(key({ key: "Insert", shiftKey: true })), false);
  assert.equal(p.t.key(key({ key: "c", ctrlKey: true })), true);
  assert.equal(p.t.key(key({ key: "v" })), true);
  assert.equal(p.t.key({ ...key({ key: "v", ctrlKey: true }), type: "keyup" }), true);
  // a Mac's Ctrl+V stays the terminal's own (the CLI's picture paste): its paste is Cmd+V
  const m = pane(); wirePaste({ ...m, clipboard: m.clip, mac: true });
  assert.equal(m.t.key(key({ key: "v", ctrlKey: true })), true);
  assert.equal(m.t.key(key({ key: "v", metaKey: true })), false);
});

test("a pasted code goes in as typed, by the keys or the menu; several lines are the terminal's own paste", async () => {
  const { wirePaste } = await import("../src/terminalInput.js");
  const p = pane(); const off = wirePaste({ ...p, clipboard: p.clip, mac: false });
  const code = "w23ccv8rba-4Fq0ZkT1mN7xLp#w0zIdkzXas_9uYh2Bv6Rc3Jd8Sg5Wt1Qe4Ao7Ui0Pl";
  let stopped = 0;
  await p.on.paste({ clipboardData: { items: [], getData: () => `${code}\n` }, preventDefault: () => { stopped += 1; }, stopPropagation: () => {} });
  assert.deepEqual(p.sent, [{ type: "in", data: code }]);
  assert.equal(stopped, 1);
  // the right-click: no menu to open in the desktop window, so it pastes what is on the clipboard...
  p.clip.text = code; stopped = 0;
  p.on.contextmenu({ preventDefault: () => { stopped += 1; } });
  await new Promise((r) => setTimeout(r));
  assert.deepEqual(p.sent, [{ type: "in", data: code }, { type: "in", data: code }]);
  assert.equal(stopped, 1);
  // ...several lines through xterm's paste, which wraps them as the CLI asked (bracketed paste)
  p.clip.text = "line one\nline two";
  p.on.contextmenu({ preventDefault: () => {} });
  await new Promise((r) => setTimeout(r));
  assert.deepEqual(p.pasted, ["line one\nline two"]);
  // ...and over a selection it copies it, as a terminal does
  p.t.sel = "npm run build";
  p.on.contextmenu({ preventDefault: () => {} });
  await new Promise((r) => setTimeout(r));
  assert.equal(p.clip.wrote, "npm run build");
  assert.equal(p.sent.length, 2);
  off(); assert.deepEqual(Object.keys(p.on), []);
});
