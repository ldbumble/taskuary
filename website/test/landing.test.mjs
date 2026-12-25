import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { HOW, landingFiles, landingWords } from "../src/landing.js";

test("the landing card says the branch's stat and the agent's pick", () => {
  const w = landingWords({ own: true, ahead: 2, changed: 3, plus: 40, minus: 12, proposal: { how: "merge", why: "the base moved" } });
  assert.equal(w.stat, "3 files changed, +40 −12 · 2 commits ahead");
  assert.equal(w.proposal, "The agent proposes Merge commit — the base moved.");
  // ...on the shared base its own commits, never "since the task started" - the branch's whole history (the owner's live coding task, 2026-11-08)
  const shared = landingWords({ own: false, shared: true, base: "master", commits: 2, changed: 1, plus: 1, minus: 0 });
  assert.equal(shared.stat, "1 file changed, +1 −0 · 2 commits of its own");
  assert.match(shared.shared, /^master is shared with other agents and releases - this counts only this task's own commits and edits/);
});

test("a pull request opened with no press of his says so on its card", () => {
  const on = (landed) => landingWords({ own: true, branch: "fix-rounding", base: "master", landed: { how: "pr", sha: "abc1234def", ...landed } });
  assert.deepEqual([on({ unasked: true }).done, on({ unasked: true }).doneLine], ["✓ PR opened", "Opened by itself, as a draft"]);
  assert.equal(on({}).doneLine, "abc1234", "his own press: the commit, as before");
});

// THE WORK'S CARD IS PART OF THE AGENT TURN THAT DID IT, OR NOT THERE (the owner, 2026-11-13: "stop putting worked on master at the bottom.
// i told you this 20 times.. it's part of the agent turn or doesn't belong at all. we have diff thing in the logo on top")

// ONE READ AS A TASK OPENS (the owner's live app, 2026-12-05: "pr task took 15 seconds to load??" - its landing card asked /landing 11 times in
// 26 s, each 1-3 s of git, once for every line the agent's turn streamed, and twice on mount). The card rendered with a stand-in React (hooks
// with their deps, no DOM) fed what the chat feeds it, poll by poll: read as it opens, again only when the turn ends or its land card moves.
const R = (() => {
  let slots = [], at = 0, props = null, Comp = null, effects = [];
  const same = (a, b) => !!a && !!b && a.length === b.length && a.every((x, i) => Object.is(x, b[i]));
  const slot = (make) => { const i = at++; if (!(i in slots)) slots[i] = make(); return slots[i]; };
  const draw = () => { at = 0; effects = []; Comp(props); for (const e of effects) { e.s.undo?.(); e.s.undo = e.f(); } };
  const el = (type, p) => ({ type, props: p || {} });
  return {
    useState: (init) => { const s = slot(() => ({ v: typeof init === "function" ? init() : init })); return [s.v, (v) => { s.v = typeof v === "function" ? v(s.v) : v; }]; },
    useRef: (v) => slot(() => ({ current: v })),
    useEffect: (f, deps) => { const s = slot(() => ({})); if (!deps || !same(s.deps, deps)) { s.deps = deps; effects.push({ s, f }); } },
    jsx: el, jsxs: el, Fragment: "Fragment",
    render: (C, p) => { Comp = C; props = p; draw(); },
    reset: () => { slots = []; },
  };
})();

test("a task's landing card reads once as it opens, never again for each line its agent's turn streams", async () => {
  const { build } = await import("esbuild");
  const { fileURLToPath } = await import("node:url");
  const mui = "const C = (n) => n; export const Box = C('Box'), Button = C('Button'), CircularProgress = C('CircularProgress'), Dialog = C('Dialog'), "
    + "DialogContent = C('DialogContent'), IconButton = C('IconButton'), Typography = C('Typography');";
  const stub = { "react": "export const { useState, useRef, useEffect } = globalThis.__R; export default globalThis.__R;",
    "react/jsx-runtime": "export const { jsx, jsxs, Fragment } = globalThis.__R;", "@mui/material": mui, "@mui/icons-material/Close": "export default 'Close';",
    "./api": "export default { get: (...a) => globalThis.__landApi.get(...a), post: (...a) => globalThis.__landApi.post(...a) };", "./DiffView.jsx": "export default 'DiffView';", "./Artifact.jsx": "export default 'Artifact'; export const Result = 'Result', Ticket = 'Ticket'; export const stampFor = () => null, wordOf = () => '';",
    "./PassedCard.jsx": "export const KeptPresses = 'K', MovedPast = 'M', PressedButton = 'P';", "./theme.jsx": "export const ALERT_INK = '', BORDER = '', DIM = '', FAINT = '', INK = '', mono = {};" };
  const out = await build({ entryPoints: [fileURLToPath(new URL("../src/LandingCard.jsx", import.meta.url))], bundle: true, write: false, format: "esm",
    jsx: "automatic", logLevel: "silent", plugins: [{ name: "stubs", setup(b) {
      b.onResolve({ filter: /.*/ }, (a) => (a.path in stub ? { path: a.path, namespace: "stub" } : undefined));
      b.onLoad({ filter: /.*/, namespace: "stub" }, (a) => ({ contents: stub[a.path], loader: "js" })); } }] });
  globalThis.__R = R;
  const LandingCard = (await import(`data:text/javascript;base64,${Buffer.from(out.outputFiles[0].text).toString("base64")}`)).default;
  const { landingKey } = await import("../src/landing.js");
  let reads = 0; const state = { own: true, ahead: 1, changed: 2, plus: 5, minus: 1 };
  globalThis.__landApi = { get: async () => { reads += 1; return { data: { data: state } }; } };
  const flush = async () => { for (let i = 0; i < 5; i++) await new Promise((r) => setImmediate(r)); };
  // ...the chat as its polls bring it: each a new rev while the turn streams its lines
  const turn = (n, working, cards = []) => ({ rev: `r${n}`, working, items: [{ id: "t1", kind: "turn", state: working ? "working" : "done", text: "x".repeat(n), cards }] });
  const page = (list, initial) => R.render(LandingCard, { taskId: 7, inChat: true, rev: landingKey(list), ...(initial ? { initial } : {}) });
  R.reset(); page(turn(0, true)); await flush();
  assert.equal(reads, 1, "opening it is one read");
  for (let n = 1; n <= 11; n++) { page(turn(n, true)); await flush(); }
  assert.equal(reads, 1, `${reads - 1} more reads while the turn streamed eleven lines`);
  page(turn(12, false)); await flush();
  assert.equal(reads, 2, "the turn ended: what it did is read once");
  page(turn(13, false, [{ id: "land", kind: "card", what: "land", status: "pending" }])); await flush();
  assert.equal(reads, 3, "the agent raised its land card: read once");
  // ...and drawn afresh where it stands (its turn found), with what it read: nothing asked again
  R.reset(); page(turn(13, false, [{ id: "land", kind: "card", what: "land", status: "pending" }]), state); await flush();
  assert.equal(reads, 3, "drawn again in its turn, it asked again");
});
