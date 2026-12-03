// EVERY BUTTON DOES SOMETHING OR SAYS WHY ON ITSELF (the owner, 2026-12-03: "Trust <sender>" was pressed and no request was sent at all). The
// toolbar's moves in every state of a task, held to it: a move drawn pressable runs a handler; one the page gave no handler stands greyed and
// says so - never a button over nothing.
import test from "node:test";
import assert from "node:assert/strict";
import { calMoves, taskMoves, NOT_WIRED } from "../src/taskMoves.js";

const words = { label: (k, s) => `${k}${s ? `:${s}` : ""}`, hint: () => "", doneHint: "", natTitle: "", repo: "Pick", repoHint: "" };
const FLAGS = ["closed", "live", "reopening", "finishing", "waitingDraft", "watching", "invite", "own", "manual"];
const PARTS = [{}, { trust: { label: "Trust Gail Moreno" } }, { trust: { label: "Trust Gail Moreno", busy: true } }, { repo: { held: true } }, { repo: { can: true } }, { closedWith: "done" }];
// ...every state the page can hand the toolbar: each flag on or off, with each held part
const states = () => PARTS.flatMap((p) => Array.from({ length: 2 ** FLAGS.length }, (_, n) => ({ ...Object.fromEntries(FLAGS.map((f, i) => [f, !!(n >> i & 1)])), ...p })));
// ...the page's handlers, whatever move asks for one: each says it ran
const table = () => { const ran = []; return [new Proxy({}, { get: (_, k) => () => ran.push(k) }), ran]; };
const all = (s, run) => [...taskMoves(s, run, words), ...calMoves({ invite: true }, run, words), ...calMoves({}, run, words)];

test("in every state, each move drawn pressable runs its handler when pressed", () => {
  for (const s of states()) {
    const [run, ran] = table();
    for (const v of all(s, run)) {
      if (v.disabled) { assert.ok(v.why, `${v.id}: a greyed move says why`); continue; }
      const n = ran.length; v.run({}, null);
      assert.equal(ran.length, n + 1, `${v.id} ran nothing in ${JSON.stringify(s)}`);
    }
  }
});

test("a move the page gave no handler for is greyed and says so - never pressable over nothing", () => {
  for (const s of states()) for (const v of all(s, {})) assert.ok(v.disabled && v.why, `${v.id} is pressable with nothing behind it`);
  assert.equal(taskMoves({ trust: { label: "Trust Gail Moreno" } }, {}, words).find((v) => v.id === "trust").why, NOT_WIRED);
});
