// ANYTHING FOR HIS REVIEW IS ONE CARD (the owner, 2026-11-24: "merge the cards into one too"): an email, a reply, a post, a GitHub comment, a Jira
// comment, a bulk job, one that went, one that failed and one moved past - each drawn through the real components, server-rendered, is the one
// ReviewCard (Artifact.jsx) with its kind's fields, its press named by what it does, and its state drawn on itself.
import test from "node:test";
import assert from "node:assert/strict";

// ...no network under a server render: the one client the page talks through, answering nothing
const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: "const a = { get: async () => ({ data: {} }), post: async () => ({ data: {} }), put: async () => ({ data: {} }), interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } } }; export default { ...a, create: () => a };" })); } };
const page = async () => {
  const hold = setInterval(() => {}, 1000);      // ...the loop held open while esbuild works (Node 22 saw an empty loop)
  try {
    const { build } = await import("esbuild");
    const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
      import React from "react"; import { renderToStaticMarkup } from "react-dom/server.browser";
      import { Spreadsheet } from "./src/PublishedPages.jsx";
      export const sheet = (props) => renderToStaticMarkup(<Spreadsheet {...props} />);
      import ReviewDecision, { SentReview } from "./src/ReviewDecision.jsx"; import BulkReview from "./src/BulkCard.jsx";
      import PassedCard from "./src/PassedCard.jsx"; import HeldSteps from "./src/HeldSteps.jsx";
      export const passed = (reviews) => renderToStaticMarkup(<PassedCard reviews={reviews} />);
      export const held = (reviews) => renderToStaticMarkup(<HeldSteps reviews={reviews} />);
      export const card = (review, more = {}) => renderToStaticMarkup(<ReviewDecision review={review} onChanged={() => {}} {...more} />);
      export const bulk = (rows) => renderToStaticMarkup(<BulkReview rows={rows} tid={7} onChanged={() => {}} />);
      export const sent = (p) => renderToStaticMarkup(<SentReview {...p} />);
      import { ReviewCard, Items, InBulk } from "./src/Artifact.jsx";
      export const inBulk = (p) => renderToStaticMarkup(<InBulk.Provider value={true}><ReviewCard {...p} /></InBulk.Provider>);
      export const items = (xs) => renderToStaticMarkup(<Items items={xs} />);
      export const review = (p) => renderToStaticMarkup(<ReviewCard {...p} />);` },
      bundle: true, write: false, format: "esm", jsx: "automatic", platform: "node", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"' },
      loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
    const { writeFileSync } = await import("node:fs"), { join } = await import("node:path"), { pathToFileURL } = await import("node:url");
    const f = join((await import("../browser/tempdirs.mjs")).ownTemp("tq-card-"), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
    return import(pathToFileURL(f).href);
  } finally { clearInterval(hold); }
};
let P_; const P = { then: (a, b) => (P_ ||= page()).then(a, b) };

const act = (p, more = {}) => ({ ReviewId: 41, TaskId: 7, Kind: "action", Status: "pending", DraftText: JSON.stringify(p), CreatedAt: "2026-11-24 09:00:00", ...more });
const reply = (more = {}) => ({ ReviewId: 31, TaskId: 7, Kind: "reply", Status: "pending", Channel: "email", MessageId: 5, FromName: "Erin Blake", FromEmail: "erin@northwind.example",
  DraftText: "Thanks Erin - the plans are attached.", CanSend: 1, Deliver: JSON.stringify({ channel: "email", to: ["erin@northwind.example"], subject: "Re: Plans" }), ...more });
const one = (html) => (html.match(/data-tq-review-card=/g) || []).length;
test("a Teams handoff shows the edited copy and no delivery claim", async () => {
  const { card } = await P;
  const row = reply({ ReviewId: 8801, Channel: "teams", CanSend: false, Deliver: JSON.stringify({ channel: "teams" }) });
  assert.match(card(row), /data-tq-draft-copy/);
  const html = card({ ...row, Status: "copied", FinalText: "Edited report request" });
  assert.match(html, /Edited report request/);
  assert.match(html, /Delivery unconfirmed/);
  assert.doesNotMatch(html, /✓ Sent|Dismissed/);
});
const press = (html) => [...html.matchAll(/<button[^>]*data-tq-press="[^"]*"[^>]*>(?:<span[^>]*>.*?<\/span>)?([^<]*)</g)].map((m) => m[1]);

// A CARD'S VERSIONS ARE VISIBLE CHOICES (the owner, 2026-11-29: "show them as visible choices the same as any card where there are choices"):
// walk 28 J3/J6 hid them behind a "Your words ▾" menu - and read "Your words" on a version he never touched, its box signed and the version not
test("a card's versions are a button each, one a row as a question's choices are (C's rows), the one in the box lit", async () => {
  const { card } = await P, vs = [{ label: "Tuesday", text: "Hi Paula,\n\nTuesday 8-10 works." }, { label: "Thursday", text: "Hi Paula,\n\nThursday 1-3 works." }];
  const html = card(reply({ DraftText: vs[0].text, Versions: JSON.stringify(vs), Signature: "Alex Doyle" }));
  const picks = html.split("<button").slice(1).filter((b) => /data-tq-pick-choice=/.test(b))
    .map((b) => [/class="[^"]*\btq-pick\b/.test(b) ? "row" : "", b.replace(/<style[^<]*<\/style>/g, "").match(/<span[^>]*>([^<]*)<\/span>/)?.[1], b.match(/aria-pressed="(true|false)"/)?.[1]]);
  assert.deepEqual(picks, [["row", "Tuesday", "true"], ["row", "Thursday", "false"]]);
  assert.match(html, /data-tq-picks-rows=""/, "one a row (the owner, 2026-11-30: \"layout options 1. 2. 3 in row after row\")");
  assert.doesNotMatch(html, /data-tq-act-choice="version"|Your words/, "no menu of versions, no 'Your words' on words he never touched");
});

test("an email is the one card: To, Subject and its words editable, its press Send", async () => {
  const { card } = await P, html = card(reply());
  assert.equal(one(html), 1);
  assert.match(html, /data-tq-review-kind="email"/); assert.match(html, /data-tq-act-state="waiting"/);
  assert.match(html, /data-tq-to-line=""/); assert.match(html, /<textarea[^>]*rows="1"[^>]*data-tq-subject=""[^>]*>Re: Plans<\/textarea>/, "one line that wraps where it is long - never an input cut at its start");
  assert.match(html, /<textarea[^>]*data-tq-draft=""[^>]*>Thanks Erin/);
  assert.ok(press(html).some((w) => /^Send/.test(w)), press(html).join("|"));
});

test("a send status arriving before the receipt keeps the edited message on screen", async () => {
  const { card } = await P;
  for (const [i, channel] of ["whatsapp", "teams", "email"].entries()) {
    const row = reply({ ReviewId: 8700 + i, Channel: channel, DraftText: "Original draft",
      Deliver: JSON.stringify({ channel, subject: "Old subject" }),
      OwnerEdit: JSON.stringify({ text: "Edited message", subject: "New subject" }) });
    for (const view of [{ state: "pressed", send: "sending" }, { state: "done", mark: "approved", verb: "edited" }]) {
      const html = card({ ...row, view });
      assert.ok(html.includes("Edited message") && !html.includes("Original draft"), channel + " " + view.state);
      if (channel === "email") assert.ok(html.includes("New subject"));
    }
    const saved = card({ ...row, DeliveryState: "sending", DeliveryEnvelope: JSON.stringify({ body: "Recorded attempt" }) });
    assert.ok(saved.includes("Recorded attempt") && !saved.includes("Edited message"));
    const retry = card({ ...row, DeliveryState: "failed", DeliveryEnvelope: JSON.stringify({ body: "Previous attempt" }),
      view: { state: "pressed", send: "sending" } });
    assert.ok(retry.includes("Edited message") && !retry.includes("Previous attempt"));
  }
});

test("a post keeps the edit until the confirmed post arrives", async () => {
  const { card } = await P;
  const row = act({ action: "run_tool", type: "linkedin_post", text: "Original post" }, {
    ReviewId: 8710, OwnerEdit: JSON.stringify({ text: "Edited post" }), view: { state: "done", mark: "approved" } });
  assert.match(card(row), /<textarea[^>]*>Edited post<\/textarea>/);
  const final = JSON.stringify({ action: "run_tool", type: "linkedin_post", text: "Confirmed post" });
  assert.match(card({ ...row, Status: "edited", FinalText: final }), /<textarea[^>]*>Confirmed post<\/textarea>/);
});

test("a chat reply is the same card, labelled by its channel, its press Send", async () => {
  const { card } = await P, html = card(reply({ Channel: "whatsapp", Deliver: JSON.stringify({ channel: "whatsapp" }) }));
  assert.equal(one(html), 1); assert.match(html, /data-tq-review-label="">Reply on WhatsApp</);
  assert.doesNotMatch(html, /data-tq-subject/, "a chat has no subject");
  assert.ok(press(html).some((w) => /^Send/.test(w)));
});

test("a LinkedIn poll previews its choices and duration and blocks duplicate options", async () => {
  const { card } = await P;
  const post = { action: "run_tool", type: "linkedin_post", text: "Inbox labels" };
  const poll = { ...post, poll_question: "Keep them?", poll_option_1: "Yes", poll_option_2: "Rename" };
  const html = card(act(poll, { ReviewId: 8720 }));
  for (const field of ["question", "option_1", "option_2", "option_3", "option_4"]) assert.ok(html.includes('data-tq-act-line="poll_' + field + '"'));
  assert.match(html, /data-tq-act-choice="poll_duration"/);
  assert.deepEqual(press(html), ["Post to LinkedIn", "Dismiss"], "connected: its connection is its one road");
  assert.equal(press(card(act(poll, { ReviewId: 8723, Connect: { label: "Connect LinkedIn", href: "#connector=linkedin", says: "LinkedIn is not connected" } })))[0], "Post via the browser");
  assert.match(card(act({ ...poll, poll_option_2: "YES" }, { ReviewId: 8721 })), /Give each option a different name/);
  assert.doesNotMatch(card(act(post, { ReviewId: 8722 })), /poll_option_|poll_duration|poll_question/);
});

test("a LinkedIn post is the same card: its words editable, its picks under the label, its press Post to LinkedIn", async () => {
  const { card } = await P, html = card(act({ action: "run_tool", type: "linkedin_post", text: "Three tools, compared." }));
  assert.equal(one(html), 1); assert.match(html, /data-tq-review-kind="post"/);
  assert.match(html, /<textarea[^>]*>Three tools, compared\.<\/textarea>/);
  assert.match(html, /data-tq-act-choice="visibility"/);
  assert.deepEqual(press(html), ["Post to LinkedIn", "Dismiss"]);
});

test("a post on a network not connected is the same card: Post via the browser, its final Post held for him", async () => {
  const { card } = await P, html = card(act({ action: "run_tool", type: "x_post", text: "We shipped." }, { Connect: { label: "Connect X", href: "#connector=x", says: "X is not connected" } }));
  assert.equal(one(html), 1); assert.equal(press(html)[0], "Post via the browser");
  assert.match(html, /Post via the browser is .*own Post of exactly these words/);
});

test("a GitHub comment is the same card: where it goes, its words his to change, its press Comment", async () => {
  const { card } = await P, html = card(act({ action: "comment_issue", repo: "northwind/ledger", number: 12, body: "Fixed in the next build." }));
  assert.equal(one(html), 1); assert.match(html, /northwind\/ledger#12/);
  assert.match(html, /<textarea(?![^>]*readonly)[^>]*>Fixed in the next build\.<\/textarea>/, "editable");
  assert.equal(press(html)[0], "Comment");
});

// The card gallery, 2026-11-25: Comment stood outlined on the GitHub comment card, Approve on a proposal at phone width - the card deferred to
// the task's bar (`toRow`), which draws no card's press. The press named by what it does is the filled one on every card; the rest are not
test("the primary press is the filled button on every card, with the task's bar or without", async () => {
  const { card, held } = await P, filled = (html) => [...html.matchAll(/<button[^>]*class="[^"]*MuiButton-contained[^"]*"[^>]*>(?:<span[^>]*>.*?<\/span>)?([^<]*)</g)].map((m) => m[1]);
  for (const more of [{}, { toRow: true }]) {
    assert.deepEqual(filled(card(act({ action: "comment_issue", repo: "northwind/ledger", number: 12, body: "Fixed." }), more)), ["Comment"]);
    assert.deepEqual(filled(card(act({ action: "settings", changes: [{ name: "poll_minutes", value: 10 }] }), more)), ["Approve"]);
    assert.deepEqual(filled(card(reply(), more)), ["Send"]);
  }
  assert.deepEqual(filled(card(act({ action: "run_tool", type: "jira_comment", item: "OPS-4", body: "Done." }))), ["Post comment"]);
  assert.deepEqual(filled(held([act({ action: "shell_act", sid: "s", command: "git push", about: "Push the fix" })])), ["Approve"]);
});

test("a Jira comment is the same card, its press Post comment", async () => {
  const { card } = await P, html = card(act({ action: "run_tool", type: "jira_comment", item: "OPS-4", body: "Done on our side." }));
  assert.equal(one(html), 1); assert.match(html, /data-tq-review-kind="tracker"/); assert.equal(press(html)[0], "Post comment");
});

test("a bulk job is the same card with its rows, its press doing them all", async () => {
  const { bulk } = await P, rows = [1, 2, 3].map((i) => reply({ ReviewId: 50 + i, Kind: "slot", MessageId: null, Batch: "b1",
    Deliver: JSON.stringify({ channel: "email", to: [`p${i}@vendor.example`], subject: `Renewal ${i}` }) }));
  const html = bulk(rows);
  assert.match(html, /data-tq-review-kind="bulk"/); assert.equal((html.match(/data-tq-bulk-row=/g) || []).length, 3);
  assert.ok(press(html).includes("Send 3 emails"), press(html).join("|"));
  // ...AND THAT ONE PRESS IS ITS ONLY ONE (the owner, 2026-11-29: "bulk cards one press of course"; walk 28 drew Send on each open row AND
  // "Send 8 emails"): a row opened to review is his to edit, its tick box his drop - no row has a Send of its own; the card's Dismiss says no to all
  assert.deepEqual(press(html), ["Send 3 emails", "Dismiss"]); assert.match(html, /<textarea/, "an open row's words are still his to change");
});

test("a reply that went is the same card, its press row turned to what the press did - in place, no second card", async () => {
  const { card, sent } = await P, html = card(reply({ Status: "approved", FinalText: "Thanks Erin - the plans are attached.", DecidedAt: "2026-11-24 09:05:00" }));
  assert.equal(one(html), 1); assert.match(html, /data-tq-act-state="sent"/); assert.match(html, /data-tq-pressed="sent"/);
  assert.match(html, /<textarea[^>]*readonly/i, "its words stand as they went, in the box they stood in, only read"); assert.equal(press(html).length, 0);
  assert.equal(one(sent({ id: 31, text: "Thanks", channel: "email", to: "Erin Blake", subject: "Re: Plans" })), 1, "the record of a send is the same card");
});

test("a post whose press failed keeps its error on the same card", async () => {
  const { card } = await P, html = card(act({ action: "run_tool", type: "linkedin_post", text: "Hi" }, { Status: "superseded", ActError: "LinkedIn refused the token" }));
  assert.equal(one(html), 1); assert.match(html, /data-tq-review-failed=""[^>]*>[\s\S]*LinkedIn refused the token/);
});

test("a card moved past is the same card, greyed, every press off", async () => {
  const { card } = await P, html = card(reply(), { past: true });
  assert.equal(one(html), 1); assert.match(html, /^<fieldset disabled=""/);
});

// A CHANGE TO SOMETHING STORED IS THE SAME ONE CARD (the owner, 2026-11-24, over "prompt: <whole old> -> <whole new>" in the box: "to edit text it
// should show the edited text?" ... "show also where it changed in the full text" ... "it says on top it changes 3 times"): its label once, why in
// one line, the new words whole and his to change, marked in place where they change - never the old -> new dump, never a line saying it again
const routineChange = () => act({ action: "repair_workflow", source_id: 3, title: "Social post drafts", why: "Make future posts short",
  flow: [{ id: "s1", kind: "agent", label: "Agent works it", prompt: "Write three short posts." }], was: [{ id: "s1", kind: "agent", label: "Agent works it", prompt: "Write three long posts." }],
  texts: [{ key: "flow.s1.prompt", label: "The routine will say", was: "Write three long posts.", now: "Write three short posts." }], rows: [],
  changes: "The routine will say: Write three short posts." }, { Reason: 'the agent proposes to change the routine "Social post drafts" - Make future posts short' });
test("a routine's change is the one card: its new words marked where they change, nothing said twice", async () => {
  const { card } = await P, html = card(routineChange());
  assert.equal(one(html), 1);
  assert.match(html, /data-tq-review-label="">Change routine: Social post drafts</);
  assert.match(html, /data-tq-held-lead="[^"]*"[^>]*>Make future posts short\.</, "why, once");
  assert.match(html, /data-tq-change="flow.s1.prompt"/);
  assert.match(html, /<textarea[^>]*data-tq-change-box="flow.s1.prompt"[^>]*>Write three short posts\.<\/textarea>/, "the new words whole, in his box");
  assert.doesNotMatch(html, /<del|<ins|line-through/, "nothing struck through");
  assert.match(html, /data-tq-change-label="">The routine will say</);
  assert.match(html, /data-tq-change-count="">1 sentence changed</);
  assert.match(html, /data-tq-change-before=""[^>]*>Show before</);
  assert.doesNotMatch(html, /Write three long posts/, "the words before are folded");
  assert.doesNotMatch(html, /-&gt;|→/, "no old -> new dump");
  assert.doesNotMatch(html, /only if you approve|saved steps|Agent works it/, "no line that says it again");
  assert.ok(press(html).includes("Approve"), press(html).join("|"));
});

// THE CARD IS THE DOCUMENT, AND THE ROUTINE AS THE PRESS LEAVES IT (the owner, 2026-11-26: an agent grew his post routine's instructions to
// ~3,000 characters and left its goal "for manual posting" and its browser on - "the card that shows the changes should bring up the skill card
// or the instructions and show what the agent is editing"): how long the words were and are, and each key field after the press - a stale one
// said plainly, a changed one beside what it was, never said twice as a row
test("a routine's change says how long its words are and shows the routine as the press leaves it", async () => {
  const { card } = await P, base = JSON.parse(routineChange().DraftText);
  const html = card(act({ ...base, rows: [{ label: "Browser", was: "on", now: "off" }], after: [{ label: "Goal", now: "Drafts for manual posting." },
    { label: "Runs", now: "daily at 09:00" }, { label: "Browser", now: "off", was: "on" }, { label: "Connections", now: "none" }, { label: "Skill", now: "social-posts" }] }));
  assert.equal(one(html), 1);
  assert.match(html, /data-tq-change-length="">24 characters · was 23</);
  assert.match(html, /data-tq-facts="after"/);
  assert.match(html, /data-tq-fact="Goal"[^>]*>Drafts for manual posting\.</, "a stale field is there to see");
  assert.match(html, /data-tq-fact="Browser" data-tq-fact-changed=""[^>]*>off<(?:style[^<]*<\/style>)?<span[^>]*data-tq-fact-was=""[^>]*> · was on<\/span>/);
  assert.match(html, /data-tq-fact="Skill"[^>]*>social-posts</);
  assert.equal((html.match(/>Browser</g) || []).length, 1, "what the facts say is not a row above them too");
  assert.ok(html.indexOf('data-tq-facts="after"') < html.indexOf('data-tq-change="flow.s1.prompt"'), "the facts stand over the long words");
});

const PAGE = "---\nname: social-posts\ndescription: Write the social posts. Use when a post is due.\n---\n# Social posts\n\nOne idea a post. Plain words.\n";
test("a skill's change is its page with the edits marked; a new skill is all added", async () => {
  const { card } = await P;
  const edit = card(act({ action: "save_skill", slug: "social-posts", text: PAGE.replace("Plain words.", "Short, plain words."), was_text: PAGE, used_by: ["Social posts"], why: "punchier" }));
  assert.equal(one(edit), 1);
  assert.match(edit, /data-tq-review-label="">Change skill: Social posts</);
  assert.match(edit, /data-tq-change="draft"/);
  assert.match(edit, /data-tq-change-box="draft"[^>]*>---\nname: social-posts[\s\S]*One idea a post\. Short, plain words\.\n<\/textarea>/, "the page whole, as it will read");
  assert.match(edit, /data-tq-change-count="">1 sentence changed</);
  assert.match(edit, /data-tq-change-length="">\d+ characters · was \d+</);
  assert.match(edit, />Used by</); assert.match(edit, />Social posts</);
  const fresh = card(act({ action: "save_skill", slug: "social-posts", text: PAGE }));
  assert.match(fresh, /data-tq-change="draft"/);
  assert.match(fresh, /data-tq-change-count="">\d+ sentences added</); assert.doesNotMatch(fresh, /data-tq-change-before=/, "nothing before to show");
  assert.match(fresh, /characters · new</);
});

test("a setting's change reads each switch as it is and as it will be, said once", async () => {
  const { card } = await P, html = card(act({ action: "settings", why: "fewer polls", changes: [{ name: "poll_minutes", value: "15", was: "5" }] }));
  assert.match(html, /data-tq-review-label="">Change a setting</);
  assert.match(html, />5 → 15</);
  assert.doesNotMatch(html, /until you approve|>Settings</);
});

test("a held browser step names its site once - in its title where the title says it, else on its On row (walk 19)", async () => {
  const { card } = await P;
  const held = (about) => card(act({ action: "browser_act", about, what: "click @e12", name: "127.0.0.1", command: "agent-browser click @e12" }));
  const named = held('Click the "Sign in" button on 127.0.0.1');
  assert.equal(one(named), 1); assert.match(named, /Sign in&quot; button on 127\.0\.0\.1|Sign in" button on 127\.0\.0\.1/);
  assert.equal((named.match(/127\.0\.0\.1/g) || []).length, 1, "the site said once");
  const bare = held('Click the "Sign in" button');
  assert.match(bare, />On</); assert.equal((bare.match(/127\.0\.0\.1/g) || []).length, 1, "the On row names it");
});

// ...AND A CARD HE PRESSED AND A HELD STEP STAND IN THE ONE FRAME every card of a turn does (the card gallery, 2026-11-25: each drew a flat box of
// its own, the chat's whole width, beside raised cards a column wide - "consistent look, all through the one Artifact frame")
test("a pressed card and a held step are drawn in the one frame", async () => {
  const { passed, held } = await P;
  const said = { action: "comment_issue", repo: "northwind/ledger", number: 12, body: "Fixed.", result: { commented: "northwind/ledger#12" } };
  const went = passed([act(said, { ReviewId: 1, Status: "approved", FinalText: JSON.stringify(said) })]);
  assert.match(went, /<div class="tq-turn-frame[^"]*"[^>]*data-tq-passed="1"/); assert.match(went, /✓ Commented/, "what its press did, in its own word (outcomeOf)");
  const waits = held([act({ action: "shell_act", sid: "run1", turn: 1, command: "curl -X POST https://api.vendor.example/orders", what: "send data to api.vendor.example",
    why: "it leaves this computer", cwd: "C:/work" }, { ReviewId: 2 })]);
  assert.match(waits, /<div class="tq-turn-frame[^"]*"[^>]*data-tq-held-steps="1"/); assert.match(waits, /data-tq-held-approve=""/);
});

// ...A CARD THAT WENT OFFERS NO PRESS (the card gallery, 2026-11-25: a greyed "Attach another" stood beside the files of every sent email): its
// files stay to open, the press to add one is gone with its Send
test("a wide spreadsheet keeps a column header and a cell per field in each row", async () => {
  const { sheet } = await P;
  const head = Array.from({ length: 22 }, (_, i) => "Field " + i);
  const html = sheet({ name: "Inventory", head, rows: [head, head] });
  assert.match(html, /role="region" aria-label="Inventory" tabindex="0"/i);
  assert.equal(html.match(/<th scope="col">/g).length, head.length);
  assert.equal(html.match(/<tr>/g).length, 3);
  assert.equal(html.match(/<td>/g).length, head.length * 2);
  assert.doesNotMatch(html, /class="tbl"/);
});

test("a sent email keeps its files and no Attach", async () => {
  const { card } = await P, files = { channel: "email", to: ["erin@northwind.example"], subject: "Re: Plans", attachments: [{ name: "plans.pdf", size: 2048 }] };
  const waits = card(reply({ Deliver: JSON.stringify(files) }));
  assert.match(waits, /<a[^>]*href="[^"]+"[^>]*aria-label="Open plans\.pdf"[^>]*>.*?>Open<.*?<\/a>\s*<button[^>]*aria-label="Remove plans\.pdf"/s);
  assert.match(waits, /data-tq-reply-file="plans\.pdf"/); assert.match(waits, /Attach another/);
  const went = card(reply({ Status: "approved", FinalText: "Thanks Erin - the plans are attached.", DecidedAt: "2026-11-24 09:05:00", Deliver: JSON.stringify(files) }));
  assert.match(went, /aria-label="Open plans\.pdf"/);
  assert.doesNotMatch(went, /aria-label="Remove plans\.pdf"/);
  assert.match(went, /data-tq-reply-file="plans\.pdf"/); assert.doesNotMatch(went, /Attach (another|a file)/);
});

// THE WALK, 2026-12-07: once his box held no height, a sent email drew 4 px shorter twice over - its To row lost Change and Cc/Bcc, its files'
// row lost Attach. Every option it had stays, greyed; the files' row stands as tall as its Attach was
// ...AND ONCE IT WENT NO PRESS STANDS ON IT (the owner, 2026-12-12: "don't have extra buttons after"): Change, Add another, Cc and Bcc keep their
// room unseen - the card its size, nothing a stop for Tab or a screen reader - and its files' row the height its Attach gave it
test("a new email identifies its mode once and counts both visible and blind copies", async () => {
  const { card } = await P;
  const envelope = { channel: "email", to: ["erin@northwind.example"], subject: "Re: Plans",
    cc: ["gail@northwind.example"], bcc: ["alex@northwind.example"] };
  const html = card(reply({ Deliver: JSON.stringify(envelope) }));
  assert.match(html, /data-tq-kind=""[^>]*>New email</);
  assert.doesNotMatch(html, /data-tq-card-view="email-thread"/);
  assert.match(html, /Send · Cc 1 · Bcc 1/);
  const threaded = card(reply({ Deliver: JSON.stringify({ ...envelope, kind: "reply" }) }));
  assert.match(threaded, /data-tq-card-view="email-thread"/);
});

test("a delivery receipt replaces the optimistic sent text", async () => {
  const { card } = await P;
  const html = card(reply({ Status: "approved", FinalText: "Text from the delivery receipt." }),
    { went: { text: "Original approval text." } });
  assert.match(html, /Text from the delivery receipt/);
  assert.doesNotMatch(html, /Original approval text/);
});

test("a sent email keeps Change, Cc and Bcc's room unseen, and its Attach stood in its foot", async () => {
  const { card } = await P, d = { channel: "email", to: ["erin@northwind.example"], subject: "Re: Plans", attachments: [{ name: "plans.pdf", size: 2048 }] };
  const went = card(reply({ Status: "approved", FinalText: "Thanks Erin.", DecidedAt: "2026-11-24 09:05:00", Deliver: JSON.stringify(d) }));
  // ...its Cc row the same row it waited in, its Add kept unseen once it went (card-design-2: "don't have extra buttons after") - never redrawn as a
  // line of words; on the ticket's stub, its label over its people, its Add at the label's end (docs/card-design-d)
  const cc = { ...d, cc: ["gail@northwind.example"] }, ccOf = (html) => html.match(/>Cc<\/span>[\s\S]*?>(Add)</)?.[1];
  const ccWent = card(reply({ Status: "approved", FinalText: "Thanks Erin.", DecidedAt: "2026-11-24 09:05:00", Deliver: JSON.stringify(cc) }));
  assert.equal(ccOf(card(reply({ Deliver: JSON.stringify(cc) }))), "Add"); assert.equal(ccOf(ccWent), "Add");
  assert.match(ccWent, /aria-hidden="true"[^>]*data-tq-cc-add=""[^>]*>Add</);
  for (const a of ["data-tq-to-change", "data-tq-add-bcc"]) assert.match(ccWent, new RegExp(`${a}="[^"]*"`), a);
  for (const a of ["data-tq-to-change", "data-tq-add-cc", "data-tq-add-bcc"]) assert.match(went, new RegExp(`<(p|span)[^>]*aria-hidden="true"[^>]*${a}="[^"]*"|<(p|span)[^>]*${a}="[^"]*"[^>]*aria-hidden="true"`), a);
  assert.doesNotMatch(went, /data-tq-(to-change|add-cc|add-bcc)="[^"]*"[^>]*tabindex="0"/, "not a stop for Tab");
  // ...ITS ATTACH IS IN ITS FOOT, BESIDE SEND, never a row of the body (the owner, 2026-12-12): waiting, the foot holds it; once it went the foot
  // holds the result alone, and the body never held a room for it to leave blank
  const waits = card(reply({ Deliver: JSON.stringify(d) })), foot = (html) => html.slice(html.search(/data-tq-(press-row|after)=""/));
  assert.match(foot(waits), /data-tq-attach-press=""/, "waiting, Attach in the foot");
  assert.doesNotMatch(went, /data-tq-attach-press=""/, "sent, no Attach");
  assert.doesNotMatch(went.slice(went.indexOf("data-tq-reply-files"), went.search(/data-tq-after=""/)), />Attach/, "no room kept for it in the body");
});

// THE WALK, 2026-12-07: Don't send took a 334 px email away and drew a 101 px "Not sent" note in its place. His no is the same card: every
// row it waited with, its words, Send and Don't send greyed, Don't send the one marked (as Sent marks Send) - the chat draws it (cardNodes)
test("an email he said no to is the same card, every row kept, its presses greyed and Don't send marked", async () => {
  const { card } = await P, d = JSON.stringify({ channel: "email", to: ["erin@northwind.example"], subject: "Re: Plans" });
  const rows = (html) => [...html.matchAll(/data-tq-(card-head|to-line|field-row|draft-box|reply-files|press-row|after|mark-room)="/g)].map((m) => m[1]).join(" ");
  const waits = card(reply({ Deliver: d })), no = card(reply({ Deliver: d, Status: "rejected", DecidedBy: "owner", DecidedAt: "2026-11-24 09:05:00" }));
  assert.equal(rows(no).replace("after", "press-row"), rows(waits)); assert.match(no, /Thanks Erin/);
  const kept = [...no.matchAll(/<button[^>]*data-tq-kept-press="([^"]*)"[^>]*>/g)];
  assert.deepEqual(kept.map((m) => m[1]), ["approve", "reject"]); assert.ok(kept.every((m) => /disabled=""/.test(m[0])));
  assert.deepEqual(kept.filter((m) => /data-tq-kept-took/.test(m[0])).map((m) => m[1]), ["reject"]);
  assert.doesNotMatch(no, /Not sent - you said don't send/);
});

test("a bulk card's row opened to review draws no row of its own under it, waiting or done - the row's mark says it", async () => {
  const { inBulk } = await P;
  for (const done of [false, true]) assert.doesNotMatch(inBulk({ id: 71, kind: "email", press: [], ...(done ? { after: { mark: "sent", label: "✓ Sent" } } : {}) }), /data-tq-(after|mark-room|press-row)=""/);
});

// ...AND A PRESS THAT OPENS SOMETHING UNDER ITS CARD SAYS SO (data-tq-opens-under), so the chat keeps the card where it stood (GeneralWorkspace's
// fold): a bulk row's Open. CONNECT OPENS NOTHING IN ITS CARD (the owner, 2026-12-03: it opens the connection's own page, as from Settings - its
// setup under the card took a 442 px post to 1088)
test("a bulk row's Open is a press that opens under what was pressed; Connect opens nothing in its card", async () => {
  const { card, bulk } = await P;
  const post = act({ action: "run_tool", type: "linkedin_post", network: "LinkedIn", text: "Three tools, compared." }, { connect: { label: "Connect LinkedIn", href: "#connector=linkedin", says: "LinkedIn isn't connected" },
    Connect: { label: "Connect LinkedIn", href: "#connector=linkedin", says: "LinkedIn isn't connected" } });
  assert.match(card(post), /<button[^>]*data-tq-act-connect=""[^>]*>(?:<span[^>]*>.*?<\/span>)?Connect LinkedIn/);
  assert.doesNotMatch(card(post), /<button[^>]*data-tq-opens-under=""[^>]*>(?:<span[^>]*>.*?<\/span>)?Connect LinkedIn/);
  const letter = (id) => reply({ ReviewId: id, Kind: "slot", Batch: "b1", MessageId: null, Deliver: JSON.stringify({ channel: "email", to: [`owner${id}@vendor.example`], subject: "Renewal" }) });
  assert.match(bulk([letter(1), letter(2), letter(3)]), /<button[^>]*data-tq-opens-under=""[^>]*aria-expanded="true"[^>]*>Hide/);
});

// ONE CARD, ITS ACT AND DISMISS (the owner, 2026-11-27: "reply card should have mark done, remind me those should be on the task"): a reply
// card's presses are Send and Dismiss - whatever the page around it hands it, no Send and close, Mark done, Remind me, Redraft or Copy
test("a reply card presses Send and Dismiss, nothing of the task's", async () => {
  const { card } = await P, page = { onSent: () => {}, onMarkDone: () => {}, onRemind: () => {}, closeOnSend: true };
  assert.deepEqual(press(card(reply(), page)).map((w) => w.trim()), ["Send", "Dismiss"]);
  assert.deepEqual(press(card(reply({ Stale: 1 }), page)).map((w) => w.trim()), ["Send", "Dismiss"], "a stale draft is sent or dismissed - no Redraft on it");
  const html = card(reply({ DraftText: "We meet in [ROOM]." }), page);
  assert.doesNotMatch(html, /data-tq-blank-ask|Send anyway/, "a blank is the raise's to refuse - never a second press");
});

// THE FOLD WALK, 2026-12-02: a letter the chat moved past was drawn greyed where it stood - and said it still waited (data-tq-act-state), so the
// chat's own reading of what waits (chatStream.comeForward) and anything that counts waiting cards read it as his to press
test("a card the chat moved past says it is passed, never waiting, though drawn as it stood", async () => {
  const { card } = await P;
  const passed = { Status: "superseded", DecideNote: "set aside when you moved on", DecidedBy: "owner" };
  for (const [kind, r] of [["letter", reply(passed)], ["act", act({ action: "run_tool", type: "jira_comment", item: "NW-12", body: "Fixed in the ledger totals." }, passed)]]) {
    const html = card(r, { past: true });
    assert.doesNotMatch(html, /data-tq-act-state="waiting"/, kind); assert.match(html, /data-tq-act-state="passed"/, kind);
  }
});

// WALK 42: a post's press answered "LinkedIn is signed out - press Connect LinkedIn on this card first", and the card had no Connect until the
// task was opened again. The connection a press's answer names is drawn on the card at once, first, the card's own press after it - once
test("a press whose answer names a Connect draws it on the card at once, first, and never twice", async () => {
  const { review } = await P, approve = { id: "approve", label: "Post to LinkedIn", tone: "p", run: () => {} }, dismiss = { id: "dismiss", label: "Dismiss", tone: "x", run: () => {} };
  const connect = { label: "Connect LinkedIn", href: "#connector=linkedin", says: "LinkedIn is signed out" };
  const html = review({ id: 41, kind: "post", press: [approve, dismiss], failed: "LinkedIn is signed out - press Connect LinkedIn on this card first. Nothing was sent.", connect });
  assert.deepEqual(press(html), ["Connect LinkedIn", "Post to LinkedIn", "Dismiss"]);
  assert.equal((html.match(/data-tq-act-connect=""/g) || []).length, 1);
  const own = review({ id: 41, kind: "post", press: [{ id: "connect", label: "Connect LinkedIn", tone: "p", run: () => {}, attrs: { "data-tq-act-connect": "" } }, dismiss], connect });
  assert.deepEqual(press(own), ["Connect LinkedIn", "Dismiss"], "a card that draws its own Connect draws it once");
});

// A CARD'S WIDTH IS THE CHAT'S SHARE, NEVER A PX IT REMEMBERS (the owner's live app, 2026-12-11: a card drawn beside the browser pane kept that narrow
// px once it folded - test/cardFollowsChat.test.mjs). ITS HEIGHT IS ITS CONTENT'S (walk, 2026-12-07: a height held from the first draw cut a sent
// email's "✓ Sent" row off, and a reload drew it 403 -> 278 px): no height, nothing in it scrolled - the chat scrolls, and its head sticks there
test("a card holds no width or height of its own in any state, nothing in it scrolled", async () => {
  const { review } = await P, frame = (html) => html.match(/<div[^>]*data-tq-review-card="[^"]*"[^>]*>/)[0];
  for (const state of ["waiting", "done", "passed"]) {
    const html = review({ id: 61, kind: "post", state, label: "Post to LinkedIn", press: [] }), f = frame(html);
    assert.doesNotMatch(f, /width/, `${state}: the frame's width is the CSS share: ${f}`);
    assert.doesNotMatch(f, /height|overflow|data-tq-kept-box/, `${state}: a height of its own: ${f}`);
    assert.match(html, /data-tq-card-body="" style="display:contents"/, `${state}: its body is its rows, never a box that scrolls`);
  }
});

// WALK, 2026-12-07: a six-email bulk card cut its second email under a 420 px cap and an inner scrollbar. Its rows stand whole - open or not -
// and never in a scroller of their own inside the chat's (the real-data audit, 2026-12-08: 965 px of rows in a box held at the window's height)
test("a bulk card's rows stand whole, never in a scroller inside the chat's", async () => {
  const { items } = await P, rule = (html) => { const cls = (html.match(/<ul[^>]*data-tq-review-items=""[^>]*class="([^"]+)"/)?.[1] || html.match(/<ul class="([^"]+)"[^>]*data-tq-review-items/)?.[1] || "").split(" ");
    return [...html.matchAll(/<style[^>]*>([^<]*)<\/style>/g)].map((m) => m[1]).join("").split("}").find((r) => cls.some((c) => c && r.includes(`.${c}{`))) || ""; };
  for (const open of [false, true]) {
    const r = rule(items([1, 2, 3, 4, 5, 6].map((i) => ({ id: i, target: `p${i}@northwind.example`, line: "Portal tips", open: open && i < 3, body: "Hi - tips." }))));
    assert.doesNotMatch(r, /max-height|overflow/, r);
  }
});

// WALK 11 (.43): a settled card's head stuck 14-18 px under the chat's top - the scroller's own top padding - and the card's words scrolled
// into that band over it ("To erin@...", "Hi Erin and Gail," above "Reply"). A sticky head sticks at the scroller's padding edge, so its `top`
// takes that padding back: the chat's top padding is one variable, and every head's top is minus it, on every chat that sets one
test("a card's sticky head stands at the chat's very top: its top takes back the chat's own top padding", async () => {
  const { readFileSync } = await import("node:fs"), css = (n) => readFileSync(new URL(`../src/${n}`, import.meta.url), "utf8");
  const head = css("appTheme.css").match(/\[data-tq-card-head\], \[data-tq-line-head\] \{([^}]*)\}/)[1];
  assert.match(head, /top:\s*calc\(-1 \* var\(--tq-vp-top, 0px\)\)/, head);
  for (const rule of css("generalWorkspace.css").match(/[^}\n]*\.tq-aui-viewport \{[^}]*padding:[^}]*\}/g))
    assert.match(rule, /padding:\s*var\(--tq-vp-top\)/, `a chat whose top padding is not the variable the head takes back: ${rule}`);
});

// THE REPLAY, 2026-12-09: an answered question card scrolled so its head stuck, and the line under its title ("1 question · ...") drew half cut
// straight under the title's letters, unreadable - the head's gap to its body was a margin, which is not the head's: see-through, so what
// scrolled under the head showed in it. The gap is the head's own padding, painted in its ground: what scrolls under it is covered whole
test("a card's sticky head owns the gap under its title: what scrolls under it never shows against the title", async () => {
  const { review } = await P, html = review({ id: 9, kind: "questions", label: "The agent has a question", before: "1 question" });
  const cls = (html.match(/<div[^>]*data-tq-card-head=""[^>]*class="([^"]+)"/)?.[1] || html.match(/<div class="([^"]+)"[^>]*data-tq-card-head/)?.[1] || "").split(" ").filter(Boolean);
  const rule = [...html.matchAll(/<style[^>]*>([^<]*)<\/style>/g)].map((m) => m[1]).join("").split("}").find((r) => cls.some((c) => r.includes(`.${c}{`))) || "";
  assert.ok(cls.length && rule, html.slice(0, 400));
  assert.doesNotMatch(rule, /margin-bottom/, rule);
  assert.match(rule, /padding-bottom:\s*[1-9]/, rule);
  const { readFileSync } = await import("node:fs"), css = readFileSync(new URL("../src/appTheme.css", import.meta.url), "utf8");
  assert.match(css.match(/\[data-tq-card-head\], \[data-tq-line-head\] \{([^}]*)\}/)[1], /background:\s*var\(--tq-frame-bg\)/);
});

// THE CARD GALLERY'S SIZE CHECK, 2026-12-12: a settled card marks every field `over: true`, and the draft box drew that `true` as an empty line
// under itself - every email grew 2 px at its press. Settled, the box draws no line of its own; words past a count are still said
test("a settled email's draft box draws no empty line under it - the card is the height it waited at", async () => {
  const { card } = await P, d = { channel: "email", to: ["erin@northwind.example"], subject: "Re: Plans" };
  const went = card(reply({ Status: "approved", FinalText: "Thanks Erin.", DecidedAt: "2026-11-24 09:05:00", Deliver: JSON.stringify(d) }));
  const box = went.slice(went.indexOf("data-tq-draft-box"));
  assert.doesNotMatch(box.slice(0, box.indexOf("data-tq-reply-files")), /<p class="[^"]*MuiTypography[^"]*"[^>]*><\/p>/, "no empty line under the box");
});

// ...AND A STEP ON A PAGE KEEPS ITS WORDS ONCE SETTLED (the card gallery's size check, 2026-12-12: dismissed, its line of what to do was taken
// away and the card shrank 149 -> 115 px): the same words, faded, nothing in them to press
test("a step on a page, dismissed, keeps its line of what to do where it stood - plain words, no link to press", async () => {
  const { card } = await P, step = { action: "page_step", what: "Sign in to the vendor portal", site: "portal.vendor.example" };
  const row = (more) => ({ ReviewId: 61, TaskId: 7, Kind: "action", Status: "pending", DraftText: JSON.stringify(step), CreatedAt: "2026-12-06 09:00:00", ...more });
  const waiting = card(row()), gone = card(row({ Status: "rejected", DecidedBy: "owner", DecidedAt: "2026-12-06 09:05:00" }));
  assert.match(waiting, /data-tq-page-line="(open|closed)"/);
  assert.match(gone, /data-tq-page-line="settled"/, "its line stays");
  const line = gone.slice(gone.indexOf('data-tq-page-line="settled"'));
  assert.doesNotMatch(line.slice(0, line.indexOf("</span></span>")), /<a |role="button"|tabindex="0"/, "nothing in it to press");
});

// ...AND WHERE THE SITE KEEPS SEVERAL SAVED ACCOUNTS, HIS PICK IS ON THAT CARD (the owner, 2026-12-17: each account is kept; where its agent named
// none, which goes in is his): a press for each by its user name, and settled the same words where they stood, nothing in them to press
test("a sign-in card of a site with several saved accounts offers each by name, and settled keeps the words with nothing to press", async () => {
  const { card } = await P, names = ["alex@northwind.example", "billing@northwind.example"];
  const step = { action: "page_step", what: "Sign in to bank.example to continue", site: "bank.example", fill: true, accounts: names };
  const row = (more) => ({ ReviewId: 62, TaskId: 7, Kind: "action", Status: "pending", DraftText: JSON.stringify(step), CreatedAt: "2026-12-18 09:00:00", ...more });
  const waiting = card(row()), done = card(row({ Status: "approved", DecidedBy: "taskuary", DecidedAt: "2026-12-18 09:05:00" }));
  for (const n of names) assert.match(waiting, new RegExp(`<a [^>]*data-tq-signin-as="${n}"`), `${n} is his to press`);
  const text = (html) => html.slice(html.indexOf("data-tq-signin-accounts")).split("</span></span>")[0].replace(/<[^>]+>/g, "");
  assert.doesNotMatch(done.slice(done.indexOf("data-tq-signin-accounts")).split("</span></span>")[0], /<a |role="button"/, "settled: nothing to press");
  for (const n of names) assert.ok(text(done).includes(`Sign in as ${n}`) && text(waiting).includes(`Sign in as ${n}`), "the same words, waiting and settled");
  assert.doesNotMatch(card(row({ DraftText: JSON.stringify({ ...step, accounts: [] }) })), /data-tq-signin-accounts/, "one account or none: no pick is drawn");
});

// ...A FIELD'S `over` IS TWO THINGS (the card design pass, 2026-12-12): true, the card settled - its box greyed; words, a post past its network's
// count - said under the box, and the box still his to shorten (disabled by those words, he could not type back under the limit)
test("words over a post's count are said under its box, and the box stays his to type in", async () => {
  const { review } = await P, f = { key: "text", type: "text", label: "Post", value: "x".repeat(300), editable: true, box: true, onChange: () => {} };
  const over = review({ id: "o1", kind: "action", label: "Post", fields: [{ ...f, over: "300 of 280 characters" }], press: [{ id: "approve", label: "Post", tone: "p", run() {} }] });
  assert.match(over, /300 of 280 characters/);
  assert.doesNotMatch(over.slice(over.indexOf("data-tq-draft-box")), /<textarea[^>]*disabled=""/, "its box is not disabled");
});
// ...AND A SETTLED CARD NEVER KEEPS A ROW CAUGHT MID-PRESS (the card gallery, 2026-12-11: a sent card stood "Sending…" greyed beside "✓ Sent")
test("a press row drawn while it works is never the row a settled card keeps", async () => {
  const { review } = await P, press = (label) => [{ id: "approve", label, tone: "p", run() {} }, { id: "reject", label: "Dismiss", tone: "q", run() {} }];
  review({ id: "k1", kind: "email", label: "Email", press: press("Send") });
  review({ id: "k1", kind: "email", label: "Email", press: press("Checking delivery…") });
  const settled = review({ id: "k1", kind: "email", label: "Email", press: press("Checking delivery…"), settled: "approved" });
  assert.match(settled, /data-tq-kept-press="approve"[^>]*>Send</, "its Send, as it waited");
  assert.doesNotMatch(settled, /data-tq-kept-press="approve"[^>]*>Checking delivery/);
});
