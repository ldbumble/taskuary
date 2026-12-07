// Clicking ChatGPT left every other card on the screen, so it looked like nothing happened; the sign-in was a raw terminal under
// the cards with the pane's theme notes beside it (the owner, 2026-10-15: "you act something happens, show whats next step clearly.
// any error lead them to fix"). The picked card stands alone with its one next step, and the check runs by itself.
import test from "node:test";
import assert from "node:assert/strict";

import { focusOf } from "../src/firstRunFocus.js";
import { signinView } from "../src/cliSetup.js";


test("the card being checked, or the one whose fix is open, stands alone - unless the owner asked to see them all", () => {
  const st = { step: "ai", fix: { name: "codex", fix: "signin" } };
  assert.equal(focusOf(st, "", false), "cli-codex");
  assert.equal(focusOf({ step: "ai" }, "claude", false), "cli-claude");
  assert.equal(focusOf(st, "", true), null);
  assert.equal(focusOf({ step: "email", fix: st.fix }, "", false), null);
  assert.equal(focusOf({ step: "ai" }, "", false), null);
  // ChatGPT signs in in the browser: its card stands alone while it does, and a plan that failed its test is found by its key
  assert.equal(focusOf({ step: "ai" }, "", false, "c7"), "c7");
  assert.equal(focusOf({ step: "ai", fix: { key: "c7", name: "chatgpt", fix: "retry" } }, "", false), "c7");
});


// THE SIGN-IN ON ITS CARD (the owner, 2026-12-06: "It should open it and if it needs code then the UI should show that"): the words say only
// what happened, and the card offers the one thing asked of him - a code to enter on the page, or a box for the code the page gave him.
test("the sign-in card says what really happened and asks only what the CLI asks", () => {
  const st = { title: "Claude Code", alive: true, url: "https://login.vendor.example/oauth/authorize?state=x", opened: true, code: "", asks: false, sent: false };
  assert.deepEqual(signinView({ ...st, url: "", opened: false }), { wait: true, line: "Starting Claude Code's sign-in…" });
  assert.match(signinView(st).line, /^Claude Code's sign-in page is open in your browser - sign in there/);
  assert.match(signinView({ ...st, opened: false }).line, /sign-in page is ready/);                  // never "open" before it was opened
  const ask = signinView({ ...st, asks: true });
  assert.equal(ask.ask, true); assert.match(ask.line, /paste the code it gives you here/);
  assert.deepEqual(signinView({ ...st, sent: true }), { wait: true, line: "Signing in to Claude Code with your code…" });
  assert.match(signinView({ ...st, sent: true, asks: true }).line, /asks for the code again/);
  const dev = signinView({ ...st, code: "WDJB-MJHT" });
  assert.equal(dev.code, "WDJB-MJHT"); assert.equal(dev.ask, undefined);
  assert.equal(signinView({ ...st, alive: false }).line, "Checking the sign-in…");
});

// the owner's live app, 2026-12-07: Claude asked "Paste code here" before its link was read, and no box came - he pasted into the terminal,
// where nothing happened. The ask alone draws the box
test("a CLI that asks for its code has the box, its link read or not", () => {
  const v = signinView({ title: "Claude Code", alive: true, url: "", opened: false, code: "", asks: true, sent: false });
  assert.equal(v.ask, true); assert.match(v.line, /paste the code it gives you here/);
});
