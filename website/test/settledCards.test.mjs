// A SETTLED CARD KEEPS EVERY OPTION IT HAD, GREYED (the owner, 2026-12-04: "this card looks insane. You should keep the options that were there
// just gray them out.. Keep the cards the same. Never change them."): each card kind, drawn through its real component while it waits and once
// pressed, dismissed or answered - the same choices and the same buttons, every one disabled, the one he took marked, and its result beside them.
// Invented people.
import test from "node:test";
import assert from "node:assert/strict";

const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: "const a = { get: async () => ({ data: {} }), post: async () => ({ data: {} }), put: async () => ({ data: {} }), interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } } }; export default { ...a, create: () => a };" })); } };
const page = async () => {
  const hold = setInterval(() => {}, 1000);
  try {
    const { build } = await import("esbuild");
    const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
      import React from "react"; import { renderToStaticMarkup } from "react-dom/server.browser";
      import ReviewDecision, { AskedCard } from "./src/ReviewDecision.jsx"; import HeldSteps from "./src/HeldSteps.jsx"; import BulkReview from "./src/BulkCard.jsx";
      import { ReviewCard } from "./src/Artifact.jsx";
      export const card = (r) => renderToStaticMarkup(<ReviewDecision review={r} onChanged={() => {}} />);
      export const asked = (qs, onAnswer) => renderToStaticMarkup(<AskedCard qs={qs} onAnswer={onAnswer} />);
      export const held = (rs) => renderToStaticMarkup(<HeldSteps reviews={rs} />);
      export const bulk = (rows) => renderToStaticMarkup(<BulkReview rows={rows} tid={7} onChanged={() => {}} />);
      export const review = (p) => renderToStaticMarkup(<ReviewCard {...p} />);` },
      bundle: true, write: false, format: "esm", jsx: "automatic", platform: "node", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"' },
      loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
    const { writeFileSync } = await import("node:fs"), { join } = await import("node:path"), { pathToFileURL } = await import("node:url");
    const f = join((await import("../browser/tempdirs.mjs")).ownTemp("tq-settled-"), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
    return import(pathToFileURL(f).href);
  } finally { clearInterval(hold); }
};
let P_; const P = { then: (a, b) => (P_ ||= page()).then(a, b) };

const strip = (s) => String(s).replace(/<style[^>]*>[\s\S]*?<\/style>/g, "");
const buttons = (html) => strip(html).split("<button").slice(1).map((b) => b.slice(0, b.indexOf("</button>")));
const text = (b) => b.replace(/^[^>]*>/, "").replace(/<span[^>]*data-tq-pick-n[^>]*>[^<]*<\/span>/, "").replace(/<[^>]+>/g, "").replace(/^✓\s*/, "").replace(/✓$/, "").trim();
// ...the live presses of a waiting card, and the kept ones of a settled card, by their words
const live = (html) => buttons(html).filter((b) => /data-tq-press="/.test(b)).filter((b) => !/display:\s*none/.test(b)).map(text);
const kept = (html) => buttons(html).filter((b) => /data-tq-kept-press="/.test(b)).filter((b) => !/display:\s*none/.test(b));
const choices = (html, attr) => buttons(html).filter((b) => b.includes(attr)).map((b) => ({ label: text(b), off: /disabled=""/.test(b), on: /aria-pressed="true"/.test(b) }));
const allOff = (html) => buttons(html).every((b) => /disabled=""/.test(b));
const took = (html) => kept(html).filter((b) => /data-tq-kept-took/.test(b)).map(text);

const act = (p, more = {}) => ({ ReviewId: 41, TaskId: 7, Kind: "action", Status: "pending", DraftText: JSON.stringify(p), CreatedAt: "2026-12-04 09:00:00", ...more });
const reply = (more = {}) => ({ ReviewId: 31, TaskId: 7, Kind: "reply", Status: "pending", Channel: "email", MessageId: 5, FromName: "Erin Blake", FromEmail: "erin@northwind.example",
  DraftText: "Thanks Erin - the plans are attached.", CanSend: 1, Deliver: JSON.stringify({ channel: "email", to: ["erin@northwind.example"], subject: "Re: Plans" }), ...more });

test("a questions card answered keeps every choice, greyed, the picked one marked, and its Send greyed", async () => {
  const { card } = await P;
  const Q = { action: "questions", title: "Before I book the room", questions: [{ question: "Which day?", choices: ["Tuesday", "Thursday"] }, { question: "How long?", choices: ["30 min", "1 hour"] }] };
  const waits = card(act(Q)), done = card(act(Q, { Status: "approved", FinalText: JSON.stringify({ ...Q, result: { answers: [{ question: "Which day?", answer: "Thursday" }, { question: "How long?", answer: "1 hour" }] } }) }));
  const before = choices(waits, "data-tq-ask-choice"), after = choices(done, "data-tq-ask-choice");
  assert.deepEqual(after.map((c) => c.label), before.map((c) => c.label), "the same choices");
  assert.ok(after.every((c) => c.off), "all greyed");
  assert.deepEqual(after.filter((c) => c.on).map((c) => c.label), ["Thursday", "1 hour"], "the picked ones marked");
  assert.deepEqual(kept(done).map(text), live(waits), "the same buttons");
  assert.deepEqual(took(done), ["Send answers"]); assert.ok(allOff(done), "nothing to press");
  assert.match(done, /data-tq-pressed="approved"/, "and what came of it");
});

test("a question asked in words keeps its choices and Send once answered", async () => {
  const { asked } = await P, Q = [{ request_id: "r9", text: "Which room?", choices: ["North", "South"], open: true, answer: "" }];
  const waits = asked(Q, async () => {}), done = asked([{ ...Q[0], open: false, answer: "South" }], null);
  assert.deepEqual(choices(done, "data-tq-ask-choice").map((c) => [c.label, c.off, c.on]), [["North", true, false], ["South", true, true]]);
  assert.deepEqual(kept(done).map(text), live(waits)); assert.ok(allOff(done));
});

test("an email that went keeps Send and Dismiss, greyed, Send marked", async () => {
  const { card } = await P;
  const waits = card(reply()), went = card(reply({ Status: "approved", FinalText: "Thanks Erin - the plans are attached.", DecidedAt: "2026-12-04 09:05:00" }));
  assert.deepEqual(kept(went).map(text), live(waits));
  assert.equal(took(went).length, 1); assert.match(took(went)[0], /^Send/);
  assert.ok(kept(went).every((b) => /disabled=""/.test(b))); assert.match(went, /data-tq-pressed="sent"/);
  const no = card(reply({ Status: "rejected" }));
  assert.deepEqual(kept(no).map(text), live(waits)); assert.deepEqual(took(no), ["Dismiss"], "his no marked on Dismiss");
});

test("an action card pressed keeps its press and Dismiss, greyed", async () => {
  const { card } = await P, POST = { action: "run_tool", type: "linkedin_post", connector_id: 3, text: "Gas rose 4 cents.", visibility: "CONNECTIONS", publish: "now" };
  const waits = card(act(POST)), done = card(act(POST, { Status: "approved", FinalText: JSON.stringify({ ...POST, result: { url: "https://www.linkedin.com/feed/update/x" } }) }));
  assert.ok(live(waits).length >= 2, live(waits).join("|"));
  assert.deepEqual(kept(done).map(text), live(waits)); assert.equal(took(done).length, 1); assert.ok(allOff(done) || kept(done).every((b) => /disabled=""/.test(b)));
});

test("a held step pressed keeps Approve and Dismiss, greyed, the press marked", async () => {
  const { held } = await P, step = act({ action: "shell_act", sid: "s", command: "git push", about: "Push the fix" });
  const waits = held([step]), done = held([{ ...step, Status: "approved" }]);
  const was = buttons(waits).filter((b) => /data-tq-held-(approve|dismiss)/.test(b)).map(text);
  assert.deepEqual(kept(done).map(text), was); assert.deepEqual(took(done), [was[0]]); assert.ok(allOff(done));
});

test("a bulk card done keeps its one press, greyed", async () => {
  const { bulk } = await P, mail = (i) => reply({ ReviewId: 50 + i, Batch: "b1", FromEmail: `p${i}@northwind.example`, Deliver: JSON.stringify({ channel: "email", to: [`p${i}@northwind.example`], subject: "Hi" }) });
  const rows = [1, 2, 3].map(mail), waits = bulk(rows), done = bulk(rows.map((r) => ({ ...r, Status: "approved" })));
  assert.deepEqual(kept(done).map(text), live(waits)); assert.deepEqual(took(done), live(waits));
});

test("one shared settled row: a card drawn with no press once settled shows the press it had while it waited", async () => {
  const { review } = await P, press = [{ id: "approve", label: "Run it", tone: "p", run() {} }, { id: "reject", label: "Dismiss", tone: "x", run() {} }];
  review({ id: "k1", press });
  const done = review({ id: "k1", press: [], after: { mark: "dismissed", label: "✗ Dismissed" } });
  assert.deepEqual(kept(done).map(text), ["Run it", "Dismiss"]); assert.deepEqual(took(done), ["Dismiss"]); assert.ok(allOff(done));
  assert.match(done, /data-tq-kept-presses=""[^>]*aria-hidden="true"/, "not a stop for Tab or a screen reader: the mark beside it says it");
});
