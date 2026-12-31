// Clicking ChatGPT left every other card on the screen, so it looked like nothing happened; the sign-in was a raw terminal under
// the cards with the pane's theme notes beside it (the owner, 2026-10-15: "you act something happens, show whats next step clearly.
// any error lead them to fix"). The picked card stands alone with its one next step, and the check runs by itself.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";

import { focusOf } from "../src/firstRunFocus.js";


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

test("while the sandbox is being set up no other AI is picked: the check after it would undo that pick and end its sign-in", () => {
  const src = fs.readFileSync(new URL("../src/FirstRun.jsx", import.meta.url), "utf8");
  assert.match(src, /const held = !!busy \|\| walling \|\| !!st\?\.checking;/);
  for (const way of ["go: held ? undefined : () => { setPane(null); pick(ai); }", "go: held || planOn ? undefined", 'onAll={k !== "ai" ? (open ? shutCard : null) : held || noWay ? null', 'noWay ? <Button variant="contained" disableElevation disabled={held}', "!held && !signing"])
    assert.ok(src.includes(way), way);
});

test("a CLI never tested is not said to be signed in, and one that cannot run here is not said to be ready to pick", () => {
  const src = fs.readFileSync(new URL("../src/FirstRun.jsx", import.meta.url), "utf8");
  assert.match(src, /fix\.fix === "check" \? "On this computer - not checked yet"/);
  assert.match(src, /st\.ais\.filter\(\(a\) => a\.installed && a\.runs !== false\)/);
});
