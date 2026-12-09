// ONE VIEW OF A CARD, DRAWN BY EVERY COMPONENT (the centralize plan, group A): cardViews.json is what the server sends for one card per state ×
// kind (tests/test_one_card.py writes and checks it). Each component reads the row's `view` through cardView.js - and a row with none (the
// demo world, a test's) is read by the same rules, so the two roads cannot drift: a card set aside read "Dismissed" on one, a press handed
// to its agent read as ran on another.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { actState, built, isPassed, rowState, viewOf } from "../src/cardView.js";
import { cardOf } from "../src/actionCard.js";
import { outcomeOf, decidedAsk } from "../src/reviewProposal.js";

const CELLS = JSON.parse(readFileSync(new URL("./cardViews.json", import.meta.url), "utf-8"));
const bare = ({ view, ...r }) => r;
const at = (k, st) => CELLS.find((c) => c.kind === k && c.state === st)?.row;

test("every cell has its view, and a row without one reads the same by the same rules", () => {
  assert.ok(CELLS.length >= 50, CELLS.length);
  for (const { kind, state, mark, row } of CELLS) {
    assert.equal(viewOf(row).mark, mark, `${kind} ${state}`);
    const b = built(bare(row));
    for (const k of ["state", "verb", "mark", "waits", "doubt", "send"]) assert.deepEqual(b[k], row.view[k], `${kind} ${state}: ${k}`);
    assert.equal(!!b.error, !!row.view.error, `${kind} ${state}: error`);
  }
});

test("a card the chat moved past is greyed as passed on every surface - the page leaving it too - never his no", () => {
  for (const { kind, state, row } of CELLS) {
    const aside = ["set_aside", "page_left", "closed"].includes(state);
    assert.equal(isPassed(row), aside, `${kind} ${state}`);
    if (aside && kind === "post") assert.doesNotMatch(actState(cardOf(row)).said, /dismissed/i, "he dismissed nothing");
    if (aside && kind === "bulk") assert.deepEqual(rowState(row, null), { aside: true });
    if (aside && kind !== "post") assert.equal(decidedAsk(row), false, `${kind}: no pressed card for a card he never pressed`);
  }
  assert.match(actState(cardOf(at("post", "no"))).said, /· dismissed$/, "his own no is dismissed");
});

test("a press handed to its agent is said as handed, in the server's words - never that it ran", () => {
  const row = at("post", "handed"), o = outcomeOf(row), st = actState(cardOf(row));
  assert.equal(o.mark, "handed"); assert.doesNotMatch(o.label, /ran|posted/i);
  assert.equal(st.said, row.view.words); assert.match(st.said, /^Handed to the agent - .*Nothing is posted until the site's own Post goes\.$/);
});

test("each pressed card says its press as the view marks it", () => {
  for (const k of ["act", "held", "closeout"]) {
    assert.equal(outcomeOf(at(k, "failed")).mark, "failed", k); assert.equal(outcomeOf(at(k, "failed")).line, at(k, "failed").view.error, k);
    assert.equal(outcomeOf(at(k, "no")).mark, "dismissed", k);
  }
  assert.deepEqual(rowState(at("bulk", "failed"), null), { failed: at("bulk", "failed").view.error });
  assert.deepEqual(rowState(at("bulk", "done"), null), { done: true });
  assert.deepEqual(rowState(at("bulk", "pending"), null), { waiting: true });
});

// ...AND THE SAME ROWS THROUGH THE COMPONENTS THEMSELVES, server-rendered (as oneReviewCard.test.mjs draws them): every cell draws, and a
// pressed card wears the press the view marks
const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: "const a = { get: async () => ({ data: {} }), post: async () => ({ data: {} }), put: async () => ({ data: {} }), interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } } }; export default { ...a, create: () => a };" })); } };
const page = async () => {
  const hold = setInterval(() => {}, 1000);
  try {
    const { build } = await import("esbuild");
    const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
      import React from "react"; import { renderToStaticMarkup } from "react-dom/server.browser";
      import ReviewDecision from "./src/ReviewDecision.jsx"; import BulkReview from "./src/BulkCard.jsx"; import PassedCard from "./src/PassedCard.jsx";
      import HeldSteps from "./src/HeldSteps.jsx";
      export const passed = (r) => renderToStaticMarkup(<PassedCard reviews={[r]} />);
      export const held = (r, past = false) => renderToStaticMarkup(<HeldSteps reviews={[r]} past={past} />);
      export const card = (r, past = false) => renderToStaticMarkup(<ReviewDecision review={r} past={past} onChanged={() => {}} />);
      export const bulk = (r) => renderToStaticMarkup(<BulkReview rows={[r]} tid={r.TaskId} onChanged={() => {}} />);` },
      bundle: true, write: false, format: "esm", jsx: "automatic", platform: "node", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"' },
      loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
    const { writeFileSync } = await import("node:fs"), { join } = await import("node:path"), { pathToFileURL } = await import("node:url");
    const f = join((await import("../browser/tempdirs.mjs")).ownTemp("tq-views-"), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
    return import(pathToFileURL(f).href);
  } finally { clearInterval(hold); }
};

test("every cell draws through its component, and a pressed card wears the press its view marks", async () => {
  const P = await page();
  for (const { kind, state, mark, row } of CELLS) {
    const html = kind === "bulk" ? P.bulk(row) : kind === "held" ? P.held(row, isPassed(row)) : P.card(row, isPassed(row));
    assert.ok(html.length > 50, `${kind} ${state} draws`);
    if (["act", "closeout"].includes(kind) && ["approved", "dismissed", "failed"].includes(mark)) assert.match(P.passed(row), new RegExp(`data-tq-act-state="${mark}"`), `${kind} ${state}`);
  }
});

test("a card's newest word stands, whichever of the page's reads brought it (eval round 3: a settled tab stood waiting beside the next card)", async () => {
  const { noteRead, hearViews, viewsHeard } = await import("../src/cardView.js");
  const waits = { id: 9101, state: "pending", mark: "", waits: true }, failed = { id: 9101, state: "failed", mark: "failed", waits: false };
  // ...the task's read, asked first, holds the tab waiting; the chat's read, asked after his press, says it failed - on the set's card (`views`)
  const tab = { ReviewId: 9101, Status: "pending", view: waits };
  noteRead({ reviews: [tab] }, 1000);
  assert.equal(viewOf(tab).state, "pending");
  let told = 0; const off = hearViews(() => { told += 1; }), was = viewsHeard();
  noteRead([{ id: "r:9100", kind: "card", review: 9100, view: { id: 9100, state: "done" }, views: { 9101: failed } }], 2000);
  assert.equal(viewOf(tab).state, "failed", "the tab drawn from the older read reads the newer word");
  assert.ok(told === 1 && viewsHeard() > was, "every card drawn is told to draw again");
  // ...and a read asked before that one, landing after it, never takes it back
  noteRead({ reviews: [{ ReviewId: 9101, Status: "pending", view: { ...waits } }] }, 1500);
  assert.equal(viewOf(tab).state, "failed");
  // ...a row no read handed in reads its own view (a press's answer, the demo world)
  assert.equal(viewOf({ ReviewId: 9101, Status: "pending", view: { ...waits } }).state, "pending");
  off();
});

test("a card's copy press takes its words as they stand - the body, a query - and nothing of its facts or choices", async () => {
  const { cardCopyText } = await import("../src/cardView.js");
  assert.equal(cardCopyText([{ key: "to", type: "to", value: "erin@northwind.example" }, { key: "draft", value: "Hi Erin,\n\nThe totals are attached." }]),
    "Hi Erin,\n\nThe totals are attached.");
  assert.equal(cardCopyText([{ key: "sql", code: true, value: "SELECT 1" }, { key: "why", type: "facts", value: "x" }]), "SELECT 1");
  assert.equal(cardCopyText([{ key: "c", type: "choice", value: "a" }, { key: "d", value: "  " }]), "");
});

// THE RECORD LISTS THE PRESSES ITS CARD DRAWS, FOR EVERY KIND (taskuary/card.py presses): the agent's questions card was recorded with an
// Approve, and drew his picks and Dismiss - the phone offered a press no card had. Each waiting cell's yes, as drawn (Approve, Send, a bulk
// card's one run, a held step's), its Connect and its Copy are the ones its view lists - and a card whose press is his answer draws his picks,
// a post whose network is not connected its own road (Post via the browser, locked rule 1), a connector's act not set up no Approve at all.
test("every waiting card draws the presses its record lists - the agent's questions his picks, never an Approve", async () => {
  const P = await page();
  let n = 0;
  for (const { kind, state, row } of CELLS) {
    if (state !== "pending") continue;
    const html = kind === "bulk" ? P.bulk(row) : kind === "held" ? P.held(row, false) : P.card(row, false);
    const ids = [...html.matchAll(/data-tq-press="([^"]*)"/g)].map((m) => m[1]);
    const drawn = [
      ...(ids.some((i) => ["approve", "run"].includes(i)) || html.includes("data-tq-held-approve") ? ["approve"] : []),
      ...(html.includes("data-tq-picks-rows") ? ["answer"] : []), ...(ids.includes("browser") ? ["browser"] : []),
      ...(ids.includes("connect") ? [`connect:${row.Connect?.label}`] : []), ...(ids.includes("copy") ? ["copy"] : [])];
    assert.deepEqual(drawn.sort(), [...row.view.presses].sort(), `${kind}: its record and its card`); n += 1;
  }
  assert.ok(n === new Set(CELLS.map((c) => c.kind)).size && at("questions", "pending").view.presses.join() === "answer", "every kind, the questions card among them");
});
