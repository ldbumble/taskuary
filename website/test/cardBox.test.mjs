// ONE SHELL, ONE BOX, FOR LIFE - THE MATRIX (the owner, 2026-12-03: "All cards never change size from when they're rendered ever regardless of
// what you press, move on etc."; 2026-12-06, after ten fixes each of one row in one state: "all flaws fix like this and then lock"). Every kind
// of card the chat draws, through its real component, in every state it can stand in - waiting, going, done, failed, dismissed, set aside -
// read as the rows it is made of, top to bottom. A state changes only the words and marks inside those rows: the same rows in every state,
// so the same box drawn fresh (a reopen draws it fresh) - a failure included: it is said in the row its presses stand in, beside the way on
// (locked rule 2), never as a row of its own (the rule check, 2026-12-06: a draft that could not post grew 164 -> 264 px). And a settled card
// says what settled it in that row - sent, dismissed, failed, set aside and why - with every option it had, greyed. A kind the cards can be
// is in the matrix, or this fails: ReviewCard's own list (CARD_KINDS) and every act the connector catalogue declares. Locked:
// tests/contract/LOCK. Invented people.
import test from "node:test";
import assert from "node:assert/strict";

const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: "const a = { get: async () => ({ data: {} }), post: async () => ({ data: {} }), put: async () => ({ data: {} }), delete: async () => ({ data: {} }), interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } }, create: () => a }; export default a;" })); } };
const page = async () => {
  const hold = setInterval(() => {}, 1000);
  try {
    const { build } = await import("esbuild");
    const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
      import React from "react"; import { renderToStaticMarkup } from "react-dom/server.browser";
      import ReviewDecision, { ActReview, AskedCard } from "./src/ReviewDecision.jsx"; import HeldSteps from "./src/HeldSteps.jsx"; import BulkReview from "./src/BulkCard.jsx";
      import { CARD_KINDS } from "./src/Artifact.jsx"; import { CATALOGUE } from "./src/connectorCatalog.js"; import { cardOf } from "./src/actionCard.js";
      export { CARD_KINDS, CATALOGUE };
      export const card = (r, past = false) => renderToStaticMarkup(<ReviewDecision review={r} onChanged={() => {}} past={past} />);
      export const act = (r, past = false) => renderToStaticMarkup(<ActReview row={cardOf(r)} tid={7} onChanged={() => {}} past={past} />);
      export const asked = (qs, open) => renderToStaticMarkup(<AskedCard qs={qs} onAnswer={open ? async () => {} : null} />);
      export const held = (rs, past = false) => renderToStaticMarkup(<HeldSteps reviews={rs} past={past} />);
      export const bulk = (rows, past = false) => renderToStaticMarkup(<BulkReview rows={rows} tid={7} onChanged={() => {}} past={past} />);` },
      bundle: true, write: false, format: "esm", jsx: "automatic", platform: "node", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"' },
      loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
    const { writeFileSync } = await import("node:fs"), { join } = await import("node:path"), { pathToFileURL } = await import("node:url");
    const f = join((await import("../browser/tempdirs.mjs")).ownTemp("tq-cardbox-"), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
    return import(pathToFileURL(f).href);
  } finally { clearInterval(hold); }
};
let P_; const P = { then: (a, b) => (P_ ||= page()).then(a, b) };

// ...WHAT A CARD IS MADE OF: its head, then each row its body draws, by the slot it is - the one row of presses or what came of them is one slot
const { JSDOM } = await import("jsdom");
const ROW = new Set(["press-row", "moves", "after", "mark-room", "held-row"]);
const SAYS_WHY = new Set(["send-failed", "review-failed", "act-failed", "held-error"]);
const slotOf = (e) => { const own = [...e.attributes].map((a) => a.name).filter((n) => n.startsWith("data-tq-")).map((n) => n.slice(8));
  return own.find((n) => ROW.has(n)) ? "row" : own.find((n) => SAYS_WHY.has(n)) || (e.getAttribute("role") === "alert" ? "alert" : own[0]) || e.tagName.toLowerCase(); };
const rowsOf = (html) => {
  const d = new JSDOM(`<body>${html}</body>`).window.document, out = [];
  for (const c of d.querySelectorAll("[data-tq-act-state]")) {
    if (c.parentElement?.closest("[data-tq-act-state]")) continue;
    const body = c.querySelector("[data-tq-card-body]") || c, head = c.querySelector("[data-tq-card-head]");
    out.push([...(head ? ["head"] : []), ...[...body.children].filter((e) => e.tagName !== "STYLE" && e.tagName !== "INPUT").map(slotOf)]);
  }
  return out;
};

// ...THE STATES, as the rows the server keeps say them (cardView.built): `past` is the chat moved on past it (MovedPast)
const STATES = ["waiting", "going", "done", "failed", "dismissed", "set aside"];
const as = (r, state, done = {}) => ({
  waiting: r, going: { ...r, DeliveryState: "sending" },
  done: { ...r, Status: "approved", DecidedAt: "2026-12-06 09:05:00", ...done },
  failed: r.Kind === "action" ? { ...r, Status: "superseded", ActError: "The service refused it: the token has expired.", DecidedAt: "2026-12-06 09:05:00" }
    : { ...r, DeliveryState: "failed", Reason: "Not sent: the mailbox refused it - the account is locked." },
  dismissed: { ...r, Status: "rejected", DecidedBy: "owner", DecidedAt: "2026-12-06 09:05:00" },
  "set aside": { ...r, Status: "superseded", DecideNote: "set aside when you moved on", view: { ...ASIDE, id: r.ReviewId } } }[state]);
// ...set aside as he wrote past it, the server's view saying why (card._aside)
const WHY_ASIDE = 'Not sent - you wrote "is Friday right?" after it';
const ASIDE = { state: "set_aside", verb: "", words: "", mark: "aside", error: "", url: "", presses: [], waits: false, lit: false, aside: WHY_ASIDE, doubt: false, send: "", post: "" };
const fin = (p, result) => ({ FinalText: JSON.stringify({ ...p, result }) });
const env = (to, subject, more = {}) => JSON.stringify({ channel: "email", to: [to], subject, ...more });
const action = (id, p, more = {}) => ({ ReviewId: id, TaskId: 7, Kind: "action", Status: "pending", DraftText: JSON.stringify(p), CreatedAt: "2026-12-06 09:00:00", ...more });

// ...EVERY KIND: [how it is drawn, the row it waits as, what its done row adds]
const Q = { action: "questions", questions: [{ question: "Does 11 on Friday work?", choices: ["Yes, 11 works", "No, keep it at 10"] }] };
const SKILL = { action: "skill", slug: "weekly-post", title: "Weekly post", text: "Write the weekly post in two sentences.", why: "you asked for shorter posts" };
// ...a press's receipt keeps what was pressed, his edits in it (proposals.receipt): the proposal whole, and what came of it
const SQL = { action: "run_tool", type: "mssql", connector_id: 3, query: "SELECT TOP 5 name FROM vendors ORDER BY name", why: "you asked for the vendors" };
const CLOSE = { action: "close_item", tracker: "jira", item: "NW-12", status: "Done", text: "Fixed in the ledger export." };
const KINDS = {
  email: ["card", { ReviewId: 11, TaskId: 7, Kind: "reply", Status: "pending", Channel: "email", MessageId: 5, FromName: "Erin Blake", FromEmail: "erin@northwind.example",
    DraftText: "Thanks Erin - the plans are attached.", DraftWhy: "she asked for the plans", CanSend: 1, Deliver: env("erin@northwind.example", "Re: Plans",
      { attachments: [{ name: "plans.pdf", size: 4096 }] }) }, { FinalText: "Thanks Erin - the plans are attached." }],
  reply: ["card", { ReviewId: 12, TaskId: 7, Kind: "draft", Status: "pending", Channel: "whatsapp", MessageId: 6, FromName: "Erin Blake", DraftText: "Yes - on their way, Erin.", CanSend: 1 },
    { FinalText: "Yes - on their way, Erin." }],
  calendar: ["card", { ReviewId: 13, TaskId: 7, Kind: "reply", Status: "pending", Channel: "email", MessageId: 7, FromName: "Gail Moreno", FromEmail: "gail@northwind.example",
    DraftText: "", CanSend: 1, Deliver: env("gail@northwind.example", "Accepted: Tasting", { kind: "calendar", act: "accept", provider: "outlook", event_id: "ev-1" }) }, {}],
  questions: ["card", action(14, Q), fin(Q, { answers: [{ question: Q.questions[0].question, answer: "Yes, 11 works" }] })],
  action: ["card", action(15, SQL), fin(SQL, { said: "5 rows" })],
  skill: ["card", action(16, SKILL), fin(SKILL, { said: "Saved" })],
  closeout: ["card", action(17, CLOSE), fin(CLOSE, { said: "Closed" })],
  bulk: ["bulk", [1, 2].map((i) => ({ ReviewId: 20 + i, TaskId: 7, Kind: "slot", Status: "pending", Channel: "email", Batch: "b1", DraftText: `Hi - tip ${i}.`, CanSend: 1,
    Deliver: env(`p${i}@northwind.example`, "Portal tips") })), {}],
  held: ["held", [action(30, { action: "shell_act", sid: "s", command: "git push origin fix", about: "Push the fix", why: "it leaves this computer" })], fin({ action: "shell_act" }, { said: "ok" })],
  asked: ["asked", [{ request_id: "r1", text: "Which room should I book?", choices: [], open: true, answer: "" }], {}],
};
// ...and every act a connector declares (actionCard.js): its catalogue's own fields, one row of words each
const ACT = (tool) => ({ action: "run_tool", type: tool, connector_id: 3, text: "Ledger export: totals round to cents now.", title: "Totals round to cents",
  subreddit: "accounting", item: "NW-12", vendor: "Payworth", amount: 200, repo: "northwind/ledger" });
const ACTS = (C) => C.flatMap((c) => (c.actions || []).filter((a) => a.tool).map((a) => [`${a.kind}:${a.tool}`,
  ["act", action(40, ACT(a.tool)), fin(ACT(a.tool), { url: "https://example.com/x" })]]));

const draw = (k, how, r, state) => {
  const past = state === "set aside";
  if (how === "card") return k.card(as(r, state, KINDS_DONE.get(r)), past);
  if (how === "act") return k.act(as(r, state, KINDS_DONE.get(r)), past);
  if (how === "held") return k.held(r.map((x) => as(x, state, KINDS_DONE.get(r))), past);
  if (how === "bulk") return k.bulk(r.map((x) => as(x, state)), past);
  if (how === "asked") return k.asked(r.map((q) => ({ ...q, open: state === "waiting", answer: state === "done" ? "North" : "" })), state === "waiting");
  return "";
};
const KINDS_DONE = new Map();
const matrix = (k) => { const all = { ...KINDS, ...Object.fromEntries(ACTS(k.CATALOGUE)) };
  for (const [, [, r, done]] of Object.entries(all)) KINDS_DONE.set(r, done);
  return all; };

test("every kind of card is in the matrix: ReviewCard's list and every act the catalogue declares", async () => {
  const k = await P, all = matrix(k);
  const names = Object.keys(all), covered = (x) => names.some((n) => n === x || n.startsWith(`${x}:`));
  assert.deepEqual([...k.CARD_KINDS].filter((x) => !covered(x)), [], "a kind the shell draws with no row in the matrix");
  for (const [name, [how, r]] of Object.entries(all)) for (const state of STATES) {
    const html = draw(k, how, r, state);
    assert.equal(rowsOf(html).length, 1, `${name} ${state}: drawn as one card`);
    assert.doesNotMatch(html, /data-tq-unlisted-kind="([^"]*)"/, `${name} ${state}: a kind not in CARD_KINDS`);
  }
});

test("every card is the same rows in every state, a failed press included - its reason said in the row its presses stand in", async () => {
  const k = await P, bad = [];
  for (const [name, [how, r]] of Object.entries(matrix(k))) {
    const [want] = rowsOf(draw(k, how, r, "waiting"));
    for (const state of STATES.slice(1)) {
      const [got] = rowsOf(draw(k, how, r, state));
      if (!got) { bad.push(`${name} ${state}: not drawn`); continue; }
      if (JSON.stringify(got) !== JSON.stringify(want)) bad.push(`${name} ${state}: ${want.join(" ")}  ->  ${got.join(" ")}`);
    }
  }
  if (process.env.DUMP) console.log(bad.join("\n"));
  assert.deepEqual(bad, []);
});

// ...WHAT SETTLED IT, IN ITS ROW, WITH EVERY OPTION IT HAD (the owner, 2026-12-04: "You should keep the options that were there just gray them
// out"; the design judge, 2026-12-06: a draft his line set aside drew a grey Send alone - no mark, no reason): the one mark of a press he took,
// a failure's reason, a card set aside saying why (its view's `aside`) - and every button it waited with, greyed
const shown = (html, sel) => [...new JSDOM(`<body>${html}</body>`).window.document.querySelectorAll(sel)].filter((e) => !/display:\s*none/.test(e.getAttribute("style") || "")).length;
const pressesOf = (html) => shown(html, "[data-tq-press], [data-tq-held-approve], [data-tq-held-dismiss]"), keptOf = (html) => shown(html, "[data-tq-kept-press]");
test("a settled card says in its row what settled it - sent, dismissed, failed, set aside and why - with every option it had, greyed", async () => {
  const k = await P, bad = [];
  for (const [name, [how, r]] of Object.entries(matrix(k))) {
    if (how === "bulk") continue;             // ...a bulk card's rows each say their own (bulkCard.rowState); its run says the whole
    const n = pressesOf(draw(k, how, r, "waiting"));
    for (const state of ["done", "dismissed", "set aside"]) {
      if (how === "asked" && state === "dismissed") continue;   // ...a question asked in words is answered or passed by, never dismissed
      const html = draw(k, how, r, state), mark = /data-tq-pressed="([^"]*)"/.exec(html);
      if (!mark) { bad.push(`${name} ${state}: no mark`); continue; }
      if (state === "set aside" && mark[1] !== "aside") bad.push(`${name} set aside: marked ${mark[1]}`);
      if (state === "set aside" && how !== "asked" && !html.replace(/&quot;/g, '"').includes(WHY_ASIDE)) bad.push(`${name} set aside: not why`);
      if (keptOf(html) !== n) bad.push(`${name} ${state}: ${n} options waiting, ${keptOf(html)} kept`);
    }
    if (how !== "asked" && !/data-tq-review-failed=""/.test(draw(k, how, r, "failed"))) bad.push(`${name} failed: its reason not in its row`);
  }
  if (process.env.DUMP) console.log(bad.join("\n"));
  assert.deepEqual(bad, []);
});
