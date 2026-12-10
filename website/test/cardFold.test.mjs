// ONE RULE BOUNDS EVERY CARD'S HEIGHT, EVERY KIND (the owner, 2026-12-09: "all cards are the same code why are they different?" - a routine's
// change card stood 355 x 8101 px, another card held 1526 px of words in a 359 px scroller of its own). Every kind of card with a long field,
// through its real component, waiting and settled: the long field is folded to its first lines with "Show all" (codeBox.FOLD), and nothing in
// the card scrolls on its own. The matrix of kinds and states is test/cardBox.test.mjs (locked); this adds a long field to each. Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import { FOLD, folds } from "../src/codeBox.js";

const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: "const r = async () => ({ data: {} }); const a = { get: r, post: r, put: r, delete: r, interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } }, create: () => a }; export default a;" })); } };
let P_;
const page = () => (P_ ||= (async () => {
  const hold = setInterval(() => {}, 1000);
  try {
    const { build } = await import("esbuild");
    const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
      import React from "react"; import { renderToStaticMarkup } from "react-dom/server.browser";
      import ReviewDecision, { ActReview } from "./src/ReviewDecision.jsx"; import HeldSteps from "./src/HeldSteps.jsx"; import { cardOf } from "./src/actionCard.js";
      export const card = (r) => renderToStaticMarkup(<ReviewDecision review={r} onChanged={() => {}} />);
      export const act = (r) => renderToStaticMarkup(<ActReview row={cardOf(r)} tid={7} onChanged={() => {}} />);
      export const held = (rs) => renderToStaticMarkup(<HeldSteps reviews={rs} />);` },
      bundle: true, write: false, format: "esm", jsx: "automatic", platform: "node", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"' },
      loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
    const { writeFileSync } = await import("node:fs"), { join } = await import("node:path"), { pathToFileURL } = await import("node:url");
    const f = join((await import("../browser/tempdirs.mjs")).ownTemp("tq-cardfold-"), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
    return import(pathToFileURL(f).href);
  } finally { clearInterval(hold); }
})());

// ...words that run long: 60 lines of a routine's instructions, a long letter, a long query
const LONG = Array.from({ length: 60 }, (_, i) => `${i + 1}. Read the ledger export for Northwind and note each vendor's total for the week.`).join("\n");
const action = (id, p, more = {}) => ({ ReviewId: id, TaskId: 7, Kind: "action", Status: "pending", DraftText: JSON.stringify(p), CreatedAt: "2026-12-06 09:00:00", ...more });
const settled = (r) => ({ ...r, Status: "approved", DecidedAt: "2026-12-06 09:05:00", ...(r.Kind === "action" ? { FinalText: JSON.stringify({ ...JSON.parse(r.DraftText), result: { said: "Saved" } }) } : { FinalText: r.DraftText }) });
const KINDS = {
  email: ["card", { ReviewId: 11, TaskId: 7, Kind: "reply", Status: "pending", Channel: "email", MessageId: 5, FromName: "Erin Blake", FromEmail: "erin@northwind.example",
    DraftText: LONG, CanSend: 1, Deliver: JSON.stringify({ channel: "email", to: ["erin@northwind.example"], subject: "Re: Plans" }) }],
  routine: ["card", action(12, { action: "repair_workflow", title: "Weekly vendor totals", why: "you asked for the totals by vendor",
    texts: [{ key: "prompt", label: "Its instructions", was: "Read the ledger.", now: LONG }], after: [{ label: "Instructions", now: LONG, was: "Read the ledger." }] })],
  skill: ["card", action(13, { action: "skill", slug: "weekly-post", title: "Weekly post", text: LONG, was: "Write the weekly post.", why: "you asked for more detail" })],
  // ...a setup's change whose row runs long (reviewProposal.afterOf `rows`): a read row folds by the same rule
  setup: ["card", action(17, { action: "change_setup", title: "Mail rules", why: "you asked", texts: [], rows: [{ label: "Rules", was: "Keep all", now: LONG }] })],
  query: ["card", action(14, { action: "run_tool", type: "mssql", connector_id: 3, query: LONG.replace(/\d+\. /g, "SELECT name FROM vendors -- "), why: "you asked for the vendors" })],
  post: ["act", action(15, { action: "run_tool", type: "linkedin_post", connector_id: 3, text: LONG })],
  held: ["held", [action(16, { action: "shell_act", sid: "s", command: LONG.replace(/\n/g, " && echo "), about: "Run the export", why: "it leaves this computer" })]],
};
const draw = (k, how, r) => (how === "held" ? k.held(r) : k[how](r));
const scrolls = (html) => /overflow(-y)?:\s*(auto|scroll)/.test(html.replace(/<style[^>]*>[^<]*(?:data-tq-shared-dashboard)[^<]*<\/style>/g, ""));

test("the fold's rule: past FOLD.rows rows a field folds, a short one never", () => {
  assert.ok(folds(LONG));
  assert.ok(!folds("Thanks Erin - the plans are attached."));
  assert.ok(folds("x".repeat(FOLD.cols * (FOLD.rows + 1))), "one long line wraps to many rows");
});

test("every kind with a long field is folded to its first lines with Show all, waiting and settled - nothing in it scrolls on its own", async () => {
  const k = await page(), bad = [];
  for (const [name, [how, r]] of Object.entries(KINDS)) for (const [state, row] of [["waiting", r], ["settled", Array.isArray(r) ? r.map(settled) : settled(r)]]) {
    const html = draw(k, how, row);
    if (!html) { bad.push(`${name} ${state}: not drawn`); continue; }
    if (!/data-tq-folded=""/.test(html)) bad.push(`${name} ${state}: its long field is drawn whole`);
    if (!/data-tq-fold-press=""/.test(html)) bad.push(`${name} ${state}: no Show all`);
    if (scrolls(html)) bad.push(`${name} ${state}: a scroller inside the card`);
  }
  if (process.env.DUMP) console.log(bad.join("\n"));
  assert.deepEqual(bad, []);
});
