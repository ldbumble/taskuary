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
      import { ReviewCard } from "./src/Artifact.jsx"; import { CardsCtx, ConvTurn } from "./src/GeneralWorkspace.jsx";
      export const turn = (t, cards) => renderToStaticMarkup(<CardsCtx.Provider value={new Map([[t.id, new Map(Object.entries(cards).map(([k, v]) => [+k, [<div key={k} data-tq-card-stub="">{v}</div>]]))]])}><ConvTurn t={t} name="Agent" /></CardsCtx.Provider>);
      export const card = (r, past = false) => renderToStaticMarkup(<ReviewDecision review={r} onChanged={() => {}} past={past} />);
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

test("a questions card answered keeps every choice, greyed, the picked one marked - and ONE green mark, its result", async () => {
  const { card } = await P;
  const Q = { action: "questions", title: "Before I book the room", questions: [{ question: "Which day?", choices: ["Tuesday", "Thursday"] }, { question: "How long?", choices: ["30 min", "1 hour"] }] };
  const waits = card(act(Q)), done = card(act(Q, { Status: "approved", FinalText: JSON.stringify({ ...Q, result: { answers: [{ question: "Which day?", answer: "Thursday" }, { question: "How long?", answer: "1 hour" }] } }) }));
  const before = choices(waits, "data-tq-ask-choice"), after = choices(done, "data-tq-ask-choice");
  assert.deepEqual(after.map((c) => c.label), before.map((c) => c.label), "the same choices");
  assert.ok(after.every((c) => c.off), "all greyed");
  assert.deepEqual(after.filter((c) => c.on).map((c) => c.label), ["Thursday", "1 hour"], "the picked ones marked");
  assert.deepEqual(kept(done).map(text), live(waits), "the same buttons");
  assert.deepEqual(kept(done).map(text), ["Dismiss"], "its picks were its press: no Send drawn, before or after");
  assert.deepEqual(took(done), [], "no button marked as pressed"); assert.ok(allOff(done), "nothing to press");
  assert.equal((done.match(/data-tq-pressed="approved"[^>]*>✓ Answered</g) || []).length, 1, "its one result mark");
});

test("a question asked in words keeps its choices and Send once answered", async () => {
  const { asked } = await P, Q = [{ request_id: "r9", text: "Which room?", choices: ["North", "South"], open: true, answer: "" }];
  const waits = asked(Q, async () => {}), done = asked([{ ...Q[0], open: false, answer: "South" }], null);
  assert.deepEqual(choices(done, "data-tq-ask-choice").map((c) => [c.label, c.off, c.on]), [["North", true, false], ["South", true, true]]);
  assert.deepEqual(kept(done).map(text), live(waits)); assert.ok(allOff(done));
});

test("draft options keep their space but only a waiting reply promises a send", async () => {
  const { card } = await P, { JSDOM } = await import("jsdom");
  const two = (more) => reply({ DraftText: "First", Versions: JSON.stringify([{ text: "First" }, { text: "Second" }]), ...more });
  for (const [r, seen, past = false] of [[two(), "visible"], [two(), "hidden", true],
    [two({ Status: "approved", FinalText: "Second", DecidedAt: "2026-12-04 09:05:00" }), "hidden"],
    [two({ Status: "rejected" }), "hidden"], [two({ Status: "superseded" }), "hidden"]]) {
    const { window } = new JSDOM(card(r, past)), picks = window.document.querySelector('[data-tq-picks="version"]');
    assert.equal(picks.querySelectorAll("[data-tq-pick-choice]").length, 2, r.Status);
    const hint = [...picks.querySelectorAll("span")].find((e) => e.textContent === "Only the draft below will be sent.");
    assert.equal(window.getComputedStyle(hint).visibility, seen, r.Status);
  }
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

test("a bulk card done keeps its presses, greyed, its Send marked", async () => {
  const { bulk } = await P, mail = (i) => reply({ ReviewId: 50 + i, Batch: "b1", FromEmail: `p${i}@northwind.example`, Deliver: JSON.stringify({ channel: "email", to: [`p${i}@northwind.example`], subject: "Hi" }) });
  const rows = [1, 2, 3].map(mail), waits = bulk(rows), done = bulk(rows.map((r) => ({ ...r, Status: "approved" })));
  assert.deepEqual(live(waits), ["Send 3 emails", "Dismiss"]); assert.deepEqual(kept(done).map(text), live(waits)); assert.deepEqual(took(done), [live(waits)[0]]);
});

test("one shared settled row: a card drawn with no press once settled shows the press it had while it waited", async () => {
  const { review } = await P, press = [{ id: "approve", label: "Run it", tone: "p", run() {} }, { id: "reject", label: "Dismiss", tone: "x", run() {} }];
  review({ id: "k1", press });
  const done = review({ id: "k1", press: [], after: { mark: "dismissed", label: "✗ Dismissed" } });
  assert.deepEqual(kept(done).map(text), ["Run it", "Dismiss"]); assert.deepEqual(took(done), ["Dismiss"]); assert.ok(allOff(done));
  assert.match(done, /data-tq-kept-presses=""[^>]*aria-hidden="true"/, "not a stop for Tab or a screen reader: the mark beside it says it");
});

// A SETTLED CARD KEEPS ITS WHOLE BODY (the owner, 2026-12-04: "Keep the cards the same. Never change them." - a query he approved stood as its
// title and ✓ Done in a tall empty box): every text its body showed while it waited - the command, the query, an email's to, subject and words,
// a post's words and picture, a form's values, a question - is on it once pressed or dismissed, read-only. And code is drawn whole: wrapped,
// never a sideways scroll bar ("there was a scroll bar with a query that was cut off"), the same waiting and settled.
const decode = (s) => String(s).replace(/&#x27;/g, "'").replace(/&quot;/g, '"').replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&");
const seen = (html) => decode(strip(html).replace(/<button[\s\S]*?<\/button>/g, " ").replace(/<[^>]+>/g, " ")).replace(/\s+/g, " ");
const keepsBody = (waits, done, body, what) => {
  for (const b of body) {
    assert.ok(seen(waits).includes(b), `${what}: the waiting card shows "${b}"`);
    assert.ok(seen(done).includes(b), `${what}: the settled card still shows "${b}"`);
  }
  assert.ok(!/\{&quot;action&quot;/.test(done), `${what}: never its JSON in its place`);
};
// ...every element drawn as code: wrapped, nothing sideways, and the whole command inside it
const codeOf = (html) => [...strip(html).matchAll(/<(pre|textarea)\b([^>]*data-tq-code=""[^>]*)>([\s\S]*?)<\/\1>/g)].map((m) => ({ attrs: m[2], text: decode(m[3].replace(/<[^>]+>/g, "")) }));
const drawnWhole = (html, command, what) => {
  const cs = codeOf(html).filter((c) => c.text.includes(command));
  assert.equal(cs.length, 1, `${what}: the command is drawn as code once`);
  const style = /style="([^"]*)"/.exec(cs[0].attrs)?.[1] || "";
  assert.match(style, /white-space:\s*pre-wrap/, `${what}: wrapped`); assert.match(style, /overflow-wrap:\s*anywhere/, `${what}: a long word breaks`);
  assert.doesNotMatch(style, /overflow-x:\s*(auto|scroll)|overflow:\s*(auto|scroll)|white-space:\s*(pre|nowrap)\b(?!-)/, `${what}: never a sideways scroll`);
};

const QUERY = "SELECT TOP 10 name, total FROM orders WHERE region = 'North' AND total > 1000 ORDER BY total DESC";
const SQL = { action: "run_tool", type: "mssql", connector_id: 3, query: QUERY };

test("a query card approved or dismissed keeps its query whole, drawn as code - never only its title and ✓", async () => {
  const { card } = await P;
  const waits = card(act(SQL, { Title: "Run a query on the orders database" }));
  drawnWhole(waits, QUERY, "waiting");
  for (const [how, more] of [["approved", { Status: "approved", FinalText: JSON.stringify({ ...SQL, result: { said: "10 rows" } }), DecidedAt: "2026-12-04 09:05:00" }],
    ["dismissed", { Status: "rejected", DecidedAt: "2026-12-04 09:05:00" }]]) {
    const done = card(act(SQL, { Title: "Run a query on the orders database", ...more }));
    keepsBody(waits, done, [QUERY], how); drawnWhole(done, QUERY, how);
    assert.ok(allOff(done) && kept(done).length >= 2, `${how}: its buttons greyed`);
  }
});

test("a held command pressed keeps the command it showed, drawn whole the same way", async () => {
  const { held } = await P, CMD = `sqlcmd -S db.northwind.example -d ledger -Q "${QUERY}"`;
  const step = act({ action: "shell_act", sid: "s", command: CMD, what: "run a query on the ledger database" });
  const waits = held([step]);
  for (const st of ["approved", "rejected"]) {
    const done = held([{ ...step, Status: st, DecidedAt: "2026-12-04 09:05:00" }]);
    keepsBody(waits, done, [CMD, "Run a query on the ledger database"], st); drawnWhole(waits, CMD, "waiting"); drawnWhole(done, CMD, st);
  }
});

// WHAT WAITS FOR HIS PRESS IS DRAWN AS IT WILL RUN (locked rules 2 and 11; "he would press Approve on a command he could not see"): a query of a
// few statements stood re-laid-out by a formatter and folded to its first three lines, its WHERE under the fold and its own text a press away.
// The source is the card's face, whole up to the one bound every card keeps (codeBox.FOLD); the formatted reading is a view he asks for.
test("a query of several statements, or a command of several lines, waits exactly as it will run: never re-laid-out or folded short", async () => {
  const { card, held } = await P;
  const LONG = "SET NOCOUNT ON; UPDATE orders SET total = 3 WHERE region = 'North' AND id = 1; SELECT name, total FROM orders WHERE region = 'North' AND total > 1000 ORDER BY total DESC";
  const p = { ...SQL, query: LONG }, waits = card(act(p)), done = card(act(p, { Status: "approved", FinalText: JSON.stringify({ ...p, result: { said: "1 row" } }), DecidedAt: "2026-12-04 09:05:00" }));
  for (const [html, what] of [[waits, "waiting"], [done, "approved"]]) {
    assert.deepEqual(codeOf(html).map((c) => c.text), [LONG], `${what}: the query, character for character, and nothing else drawn as code`);
    assert.doesNotMatch(html, /data-tq-folded/, `${what}: whole`);
  }
  assert.match(waits, /<textarea[^>]*data-tq-code=""/, "his to change where it stands, with no press before it");
  assert.match(waits, /<button[^>]*data-tq-code-format=""[^>]*aria-pressed="false"/, "the formatted reading is a press away");
  assert.ok(allOff(done), "settled: every button greyed, that one too");
  const CMD = ["cd reports", "python build.py --month 11", "git add out", "git commit -m november", "git push origin reports"].join(" &&\n");
  const step = act({ action: "shell_act", sid: "s", command: CMD, what: "publish the month's report" });
  for (const html of [held([step]), held([{ ...step, Status: "approved", DecidedAt: "2026-12-04 09:05:00" }])]) {
    assert.deepEqual(codeOf(html).map((c) => c.text), [CMD]); assert.doesNotMatch(html, /data-tq-folded/, "five lines are under the bound: all of them drawn");
  }
});

// A POST'S VIDEO NEVER RESIZES ITS CARD (the owner, 2026-12-03: "All cards never change size from when they're rendered ever"): the player took its
// height from the video once that loaded, so the card grew a beat after it was drawn. It stands in the one box a post's picture stands in, from
// its first frame; and its Full screen is a press as any other - greyed once the card is settled.
test("a post's video stands in the picture's fixed box, and its Full screen is greyed once the card settled", async () => {
  const { card } = await P, POST = { action: "run_tool", type: "linkedin_post", connector_id: 3, text: "The depot tour, in a minute.", image: "tour.mp4", visibility: "CONNECTIONS", publish: "now" };
  const waits = card(act(POST)), done = card(act(POST, { Status: "approved", FinalText: JSON.stringify({ ...POST, result: { url: "https://www.linkedin.com/feed/update/x" } }) }));
  const full = (html) => buttons(html).filter((b) => /data-tq-video-expand/.test(b));
  for (const html of [waits, done]) {
    const cls = /<video[^>]*class="([^"]*)"/.exec(html)?.[1].split(" ") || [], css = [...html.matchAll(/\.([\w-]+)\{([^}]*)\}/g)].filter((m) => cls.includes(m[1])).map((m) => m[2]).join(";");
    assert.match(css, /aspect-ratio:\s*4\s*\/\s*5/, "the box has its shape before the video has loaded"); assert.match(css, /max-height:\s*var\(--tq-post-height,\s*75dvh\)/);
    assert.equal(full(html).length, 1, "Full screen stays on the card");
  }
  assert.doesNotMatch(full(waits)[0], /disabled=""/); assert.match(full(done)[0], /disabled=""/, "settled: greyed with every other button");
});

test("an email sent or dismissed keeps its to, subject and words", async () => {
  const { card } = await P, WORDS = "Thanks Erin - the plans are attached.";
  const waits = card(reply());
  for (const more of [{ Status: "approved", FinalText: WORDS, DecidedAt: "2026-12-04 09:05:00" }, { Status: "rejected" }])
    keepsBody(waits, card(reply(more)), ["erin@northwind.example", "Re: Plans", WORDS], more.Status);
});

test("a post posted or dismissed keeps its words", async () => {
  const { card } = await P, POST = { action: "run_tool", type: "linkedin_post", connector_id: 3, text: "Gas rose 4 cents at the Northwind depot this week.", visibility: "CONNECTIONS", publish: "now" };
  const waits = card(act(POST));
  for (const more of [{ Status: "approved", FinalText: JSON.stringify({ ...POST, result: { url: "https://www.linkedin.com/feed/update/x" } }) }, { Status: "rejected" }])
    keepsBody(waits, card(act(POST, more)), [POST.text], more.Status);
});

test("a held form press keeps the values it sends and the command it runs", async () => {
  const { card } = await P, FORM = { action: "browser_act", sid: "s", command: "agent-browser click @e12", what: "press Submit",
    fields: [{ t: "text", v: "Northwind Supply" }, { t: "text", v: "Gail Moreno" }, { t: "textarea", v: "Our order for the spring catalogue, as agreed." }] };
  const waits = card(act(FORM));
  for (const more of [{ Status: "approved", FinalText: JSON.stringify({ ...FORM, result: { said: "Submitted" } }) }, { Status: "rejected" }]) {
    const done = card(act(FORM, more));
    keepsBody(waits, done, ["Northwind Supply", "Gail Moreno", "Our order for the spring catalogue, as agreed."], more.Status);
    assert.ok(seen(done).includes("agent-browser click @e12"), `${more.Status}: what it ran is on it`);
  }
});

test("a menu on a held form is its words, and a menu the form does not send is not on the card", async () => {
  const { card } = await P, html = card(act({ action: "browser_act", sid: "s", command: "agent-browser click @e12", what: "press Submit",
    fields: [{ t: "text", v: "Northwind" }, { t: "select-one", v: "42", l: "Office software" }, { t: "select-one", v: "-1", l: "Select Category", aside: true }] }));
  assert.ok(seen(html).includes("Office software") && !seen(html).includes("42") && !seen(html).includes("-1") && !seen(html).includes("Select Category"));
});

test("a questions card answered keeps every question's words", async () => {
  const { card } = await P, Q = { action: "questions", title: "Before I book the room", questions: [{ question: "Which day suits the review?", choices: ["Tuesday", "Thursday"] }] };
  const waits = card(act(Q)), done = card(act(Q, { Status: "approved", FinalText: JSON.stringify({ ...Q, result: { answers: [{ question: "Which day suits the review?", answer: "Thursday" }] } }) }));
  keepsBody(waits, done, ["Which day suits the review?"], "answered");
});

// A SETTLED CARD SAYS WHAT CAME OF IT ONCE (the owner, 2026-12-04, over an answered card with a greyed "✓ Send answers" AND "✓ Answered", both
// green: "think through all cards that green sent is not shown in 2 places"): every kind, through the real component, pressed - exactly one
// success mark (data-tq-pressed, green, ✓), its pressed button kept greyed like the rest, never tinted or ticked a second time. Invented people.
const successes = (html) => [...strip(html).matchAll(/data-tq-pressed="(?!dismissed|discard|failed)[^"]*"[^>]*>([^<]*)</g)].map((m) => m[1]);
const secondMarks = (html) => kept(html).filter((b) => /✓|tint-sage|tq-success/.test(b)).map(text);
const ok = (more) => ({ Status: "approved", DecidedAt: "2026-12-04 09:05:00", ...more });
const done = (p, result) => act(p, ok({ FinalText: JSON.stringify({ ...p, result }) }));
const SETTLED = {
  "a reply sent": (k) => k.card(reply(ok({ FinalText: "Thanks Erin - the plans are attached." }))),
  "a post posted": (k) => k.card(done({ action: "run_tool", type: "linkedin_post", connector_id: 3, text: "Three expense tools, compared.", visibility: "CONNECTIONS", publish: "now" }, { url: "https://www.linkedin.com/feed/update/x" })),
  "a bill entered": (k) => k.card(done({ action: "run_tool", type: "quickbooks_bill", connector_id: 4, vendor: "Payworth", amount: 200 }, { said: "Bill entered" })),
  "a form pressed on a page": (k) => k.card(done({ action: "browser_act", sid: "s", command: "agent-browser click @e12", what: "press Submit", fields: [{ t: "text", v: "Gail Moreno" }] }, { said: "Submitted" })),
  "a query run": (k) => k.card(done(SQL, { said: "10 rows" })),
  "a routine saved": (k) => k.card(done({ action: "save_routine", name: "Weekly vendor summary", steps: [{ kind: "ai", text: "Sum the week's invoices" }] }, { said: "Saved" })),
  "a skill saved": (k) => k.card(done({ action: "save_skill", name: "vendor-renewal", content: "1. Check the plan.\n2. Renew it." }, { said: "Saved" })),
  "a pull request opened": (k) => k.card(done({ action: "open_pr", repo: "northwind/ledger", title: "Fix the rounding", branch: "fix-rounding" }, { url: "https://github.example/northwind/ledger/pull/7" })),
  "a questions card answered by its picks": (k) => k.card(done({ action: "questions", questions: [{ question: "Which day?", choices: ["Tuesday", "Thursday"] }, { question: "How long?", choices: ["30 min", "1 hour"] }] },
    { answers: [{ question: "Which day?", answer: "Thursday" }, { question: "How long?", answer: "1 hour" }] })),
  "a questions card answered by his line": (k) => k.card(done({ action: "questions", questions: [{ question: "Which vendors?" }, { question: "How long?", choices: ["30 min"] }] },
    { answers: [{ question: "Which vendors?", answer: "Payworth" }, { question: "How long?", answer: "30 min" }], by_line: true })),
  "a question asked in words, answered": (k) => k.asked([{ request_id: "r9", text: "Which room?", choices: ["North", "South"], open: false, answer: "South" }], null),
  "a held step run": (k) => k.held([act({ action: "shell_act", sid: "s", command: "git push", about: "Push the fix" }, { Status: "approved" })]),
  "a bulk card done": (k) => k.bulk([1, 2, 3].map((i) => reply({ ReviewId: 70 + i, Batch: "b2", Status: "approved", FromEmail: `p${i}@northwind.example`,
    Deliver: JSON.stringify({ channel: "email", to: [`p${i}@northwind.example`], subject: "Hi" }) }))),
  "a card drawn by another component once settled": (k) => { const press = [{ id: "approve", label: "Run it", tone: "p", run() {} }, { id: "reject", label: "Dismiss", tone: "x", run() {} }];
    k.review({ id: "k9", press }); return k.review({ id: "k9", press: [], after: { mark: "approved", label: "✓ Done" } }); },
};
for (const [what, draw] of Object.entries(SETTLED)) test(`settled, one success mark: ${what}`, async () => {
  const html = draw(await P);
  assert.equal(successes(html).length, 1, `exactly one result mark, got: ${JSON.stringify(successes(html))}`);
  assert.deepEqual(secondMarks(html), [], "its pressed button stays greyed like the rest - never a second green or ✓");
  assert.doesNotMatch(strip(html), /data-tq-ask-said=/, "never a tick per question beside it");
});

// A CARD KEEPS ITS BOX FOR LIFE, WHEREVER IT IS DRAWN (the owner, 2026-12-03/04: a card never changes size; settled is the same body greyed). An
// eval's frames, 2026-12-06: an answered question card stood at 248 px while the page that answered it was open and at 224 px the next time
// the task was opened - its lead ("1 question · your pick goes to the agent") was taken away on the press, only the kept box hid it. Read by
// what the box is made of, top to bottom: its head, its lead, each question, its one row of presses or its result - the same rows waiting and
// settled, so the same height drawn fresh. Invented people.
const rows = (html) => [...strip(html).matchAll(/data-tq-(card-head|held-lead|review-reason|ask|field-row|reply-files|press-row|after|mark-room)="/g)]
  .map((m) => (["press-row", "after", "mark-room"].includes(m[1]) ? "row" : m[1]));
const leadOf = (html) => decode(/data-tq-held-lead=""[^>]*>([\s\S]*?)<\/span>/.exec(strip(html))?.[1] || "").replace(/<[^>]+>/g, "");

test("a card is drawn with the same rows waiting and settled - its lead stays, every kind", async () => {
  const { card, asked } = await P;
  const ans = (Q, a) => ({ Status: "approved", FinalText: JSON.stringify({ ...Q, result: { answers: Q.questions.map((q, i) => ({ question: q.question, answer: a[i] })) } }) });
  const PICK = { action: "questions", questions: [{ question: "Does 11 work on Friday?", choices: ["Yes, 11 works", "No, keep it at 10"] }] };
  const BOX = { action: "questions", questions: [{ question: "What should the toast say?" }] };
  const POST = { action: "run_tool", type: "linkedin_post", connector_id: 3, text: "Gas rose 4 cents.", visibility: "CONNECTIONS", publish: "now", why: "you asked for the weekly post" };
  const pairs = {
    "a question picked": [card(act(PICK)), card(act(PICK, ans(PICK, ["Yes, 11 works"])))],
    "a question dismissed": [card(act(PICK)), card(act(PICK, { Status: "rejected" }))],
    "a question the box answered": [card(act(BOX)), card(act(BOX, ans(BOX, ["Well done, Gail"])))],
    "a post posted": [card(act(POST)), card(act(POST, { Status: "approved", FinalText: JSON.stringify({ ...POST, result: { url: "https://www.linkedin.com/feed/update/x" } }) }))],
    "a reply with its why, sent": [card(reply({ Reason: "Erin asked for the plans" })), card(reply({ Reason: "Erin asked for the plans", Status: "approved", FinalText: "Thanks Erin - the plans are attached." }))],
    "a question asked in words": [asked([{ request_id: "r1", text: "Which room?", choices: [], open: true, answer: "" }], async () => {}),
      asked([{ request_id: "r1", text: "Which room?", choices: [], open: false, answer: "North" }], null)],
    "a question asked in words, set aside": [asked([{ request_id: "r2", text: "Which room?", choices: [], open: true, answer: "" }], async () => {}),
      asked([{ request_id: "r2", text: "Which room?", choices: [], open: false, answer: "" }], null)],
  };
  for (const [what, [waits, done]] of Object.entries(pairs)) {
    assert.deepEqual(rows(done), rows(waits), `${what}: the same rows`);
    // ...a question with nothing to press is C's card (docs/card-design-d): its chip says where it stands, no row under it in either state
    assert.equal(rows(waits).filter((r) => r === "row").length, /data-tq-qc-chip/.test(waits) && !/data-tq-press="/.test(strip(waits)) ? 0 : 1, `${what}: one row its presses or its result stand in`);
  }
  // ...C's question card has no count line under its chip (docs/card-design-d): whatever it leads with, the answered card leads with the same
  assert.equal(leadOf(pairs["a question picked"][1]), leadOf(pairs["a question picked"][0]), "the answered card keeps its lead");
  // ...a sent email's subject read in the box it was typed in - its padding and its rule - never a bare line 6 px shorter
  const pad = (html) => /data-tq-(?:subject|act-line-read="subject")[^>]*class="([^"]*)"|class="([^"]*)"[^>]*data-tq-(?:subject|act-line-read="subject")/.test(strip(html));
  assert.ok(pad(pairs["a reply with its why, sent"][0]) && pad(pairs["a reply with its why, sent"][1]));
  assert.match(pairs["a reply with its why, sent"][1], /data-tq-act-line-read="subject"/);
});

// ...AND A PRESS DRAWS NOTHING INTO THE TURN THAT RAISED THE CARD (an eval's frames, 2026-12-06: at his Send the turn grew 28 px for one frame -
// the agent's dots under the card, as it went back to work - and was back 0.1 s later, the dots gone under what his press released below it).
// The card says what its press is doing; the turn is the same rows before and after the press, until the agent writes its next step.
test("a press adds nothing to the turn of its card: no working dots under a card, waiting or pressed", async () => {
  const { turn } = await P;
  const at = { id: "t:9", started: 1796600000, at: "2026-12-06 09:00:00", steps: [{ id: "s1", k: "said", text: "I drafted the reply to Erin." }] };
  const drawn = (state, status) => turn({ ...at, state, cards: [{ id: 5, after: "s1", status }] }, { 5: "the reply card" });
  const dots = (html) => (html.match(/data-tq-working=""/g) || []).length;
  assert.equal(dots(drawn("working", "pending")), 0, "a card that waits: no dots under it");
  assert.equal(dots(drawn("working", "approved")), 0, "pressed, its agent back at work: still none under it");
  assert.equal(dots(drawn("working", "rejected")), 0, "dismissed: none");
  // ...nor under its next step: the dots are never in a turn - they stand over the chat's foot (test/transientOverlay.test.mjs)
  const next = turn({ ...at, state: "working", steps: [...at.steps, { id: "s2", k: "said", text: "Sent. Now the calendar." }], cards: [{ id: 5, after: "s1", status: "approved" }] }, { 5: "the reply card" });
  assert.equal(dots(next), 0, "under its next step, none in the turn either");
});

// ...AND NOTHING ON IT IS HIS TO TYPE IN ANY MORE (the owner, 2026-12-09: an invite he Accepted drew "✓ Accepted" over its empty note box with a
// caret in it, "some weird box"): every kind, every way it settles - sent, dismissed, set aside - its words where they stood, greyed, and no
// box on it takes the focus. A note he typed is what the box holds once it went
test("a settled card of every kind has no box that takes the focus, and holds what went", async () => {
  const { card } = await P, { JSDOM } = await import("jsdom");
  const open = (html) => [...new JSDOM(`<body>${html}</body>`).window.document.querySelectorAll("textarea, input, [contenteditable], [tabindex]")]
    .filter((e) => !e.hasAttribute("disabled") && e.getAttribute("tabindex") !== "-1" && !e.hasAttribute("hidden") && e.getAttribute("type") !== "hidden" && !e.hasAttribute("aria-hidden")
      && (["TEXTAREA", "INPUT"].includes(e.tagName) || e.hasAttribute("contenteditable") || e.getAttribute("role") === "textbox"));
  const invite = (more = {}) => reply({ ReviewId: 33, MessageId: 9, FromName: "Gail Moreno", FromEmail: "gail@northwind.example", DraftText: "",
    Deliver: JSON.stringify({ channel: "email", to: ["gail@northwind.example"], subject: "Accepted: Tasting", kind: "calendar", act: "accept", provider: "outlook", event_id: "ev-1" }), ...more });
  const P_ = { action: "questions", questions: [{ question: "Build it as planned?", choices: ["Yes"] }] };
  const KINDS = { invite: invite(), email: reply(), chat: reply({ ReviewId: 34, Kind: "draft", Channel: "whatsapp", Deliver: null }), questions: act(P_),
    skill: act({ action: "skill", slug: "weekly-post", title: "Weekly post", text: "Write the weekly post in two sentences." }, { ReviewId: 43 }) };
  const SETTLED = { sent: { Status: "approved", DecidedAt: "2026-12-09 09:05:00" }, dismissed: { Status: "rejected", DecidedAt: "2026-12-09 09:05:00" }, "set aside": "past" };
  const bad = [];
  for (const [kind, r] of Object.entries(KINDS)) {
    if (!open(card(r)).length && kind !== "questions") bad.push(`${kind} waiting: no box to type in - the matrix tests nothing`);
    for (const [how, s] of Object.entries(SETTLED)) {
      const got = open(s === "past" ? card(r, true) : card({ ...r, ...s }));
      if (got.length) bad.push(`${kind} ${how}: ${got.map((e) => e.outerHTML.slice(0, 80)).join(" | ")}`);
    }
  }
  assert.deepEqual(bad, []);
  const noted = new JSDOM(`<body>${card(invite({ Status: "approved", FinalText: "See you there, Gail.", DecidedAt: "2026-12-09 09:05:00" }))}</body>`).window.document;
  assert.deepEqual([...noted.querySelectorAll("textarea[data-tq-draft]")].map((e) => [e.textContent, e.hasAttribute("disabled")]), [["See you there, Gail.", true]],
    "the note he typed, greyed where it stood");
});
