import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { POST_PICTURE, actionFor, cardOf, changed, faceOf, fieldsOf, hasBox, headOf, isCardReview, postHead, pressable, shownOf, textKey, valuesOf, wordsOf } from "../src/actionCard.js";
import { actState as stateOf } from "../src/cardView.js";

const read = (name) => readFileSync(fileURLToPath(new URL(`../src/${name}`, import.meta.url)), "utf8");
const rv = (p, extra = {}) => ({ ReviewId: 7, Kind: "action", Status: "pending", DraftText: JSON.stringify(p), ...extra });
const POST = { action: "run_tool", type: "linkedin_post", connector_id: 3, text: "Gas rose 4 cents.", image: "gas.png", visibility: "CONNECTIONS", publish: "now" };

// EACH CONNECTOR DECLARES ITS ACT'S CARD (the owner, 2026-11-05): the catalogue's `actions`, read here; one card draws whatever is declared
test("a run_tool on a tool a connector declares a card for is a card; another tool run is not", () => {
  assert.ok(isCardReview(rv(POST)));
  assert.ok(isCardReview(rv({ action: "run_tool", type: "jira_comment", item: "NW-12", body: "Done." })));
  assert.ok(!isCardReview(rv({ action: "run_tool", type: "sharepoint_save" })));
  assert.ok(!isCardReview({ Kind: "reply", DraftText: "hi" }));
  assert.equal(cardOf(rv(POST)).network, "LinkedIn");
});

test("the card's fields map from the declaration: values from the proposal, else the catalogue's default; editable only while it waits", () => {
  const act = actionFor("linkedin_post");
  const f = fieldsOf(act, { ...POST, visibility: undefined, publish: undefined }, true);
  assert.deepEqual(f.map((x) => [x.key, x.type, x.value]), [["text", "text", "Gas rose 4 cents."], ["image", "image", "gas.png"],
    ["visibility", "choice", "PUBLIC"], ["publish", "choice", "now"]]);
  assert.deepEqual(f.filter((x) => x.editable).map((x) => x.key), ["text", "visibility", "publish"]);
  assert.deepEqual(fieldsOf(act, POST, undefined).filter((x) => x.editable), []);       // an older turn's card is read-only, live unsaid included
  assert.equal(textKey(actionFor("jira_comment")), "body");
  assert.equal(textKey(act), "text");
});

// THE CARD COUNTS AS ITS NETWORK DOES (the owner's live task, 2026-11-25: an X post X would take read "314 of 280 characters", its Post greyed)
test("a post's words count against its network's limit as that network counts them: a link on X is 23", async () => {
  const { lengthOf } = await import("../src/actionCard.js");
  const box = (t) => actionFor(t).fields.find((f) => f.key === "text"), link = `https://news.example/${"a".repeat(90)}`;
  assert.equal(lengthOf(box("x_post"), `Did you buy? ${link}`), 13 + 23);
  assert.equal(lengthOf(box("linkedin_post"), `Did you buy? ${link}`), 13 + link.length);   // ...where the network counts every letter
  assert.ok(lengthOf(box("x_post"), `${"w".repeat(240)} ${link}`) <= box("x_post").max);
});

test("the press's words follow the pick: Post to LinkedIn, or Save as draft", () => {
  const act = actionFor("linkedin_post");
  assert.deepEqual(wordsOf(act, valuesOf(act, POST)), { press: "Post to LinkedIn", busy: "Posting…", done: "Posted", undone: "Not posted" });
  assert.equal(wordsOf(act, { ...valuesOf(act, POST), publish: "draft" }).press, "Save as draft");
  assert.equal(wordsOf(actionFor("bluesky_post"), {}).press, "Post to Bluesky");
  assert.equal(wordsOf(actionFor("jira_comment"), {}).press, "Post comment");
});

test("only the choices the owner moved go with the press", () => {
  const act = actionFor("linkedin_post");
  assert.deepEqual(changed(act, POST, valuesOf(act, POST)), {});
  assert.deepEqual(changed(act, POST, { ...valuesOf(act, POST), publish: "draft" }), { publish: "draft" });
  assert.deepEqual(changed(act, { ...POST, visibility: undefined }, { ...valuesOf(act, POST), visibility: "PUBLIC" }), {});   // the default, unmoved
});

test("waiting is live only on the newest turn; done keeps its words and link; an older one reads not posted", () => {
  const row = (Status, post = POST) => ({ Status, post });
  assert.deepEqual(stateOf(row("pending"), true), { live: true });
  assert.equal(stateOf(row("pending"), false).said, "Not posted");
  const done = cardOf(rv(POST, { Status: "approved", FinalText: JSON.stringify({ ...POST, result: { url: "https://www.linkedin.com/feed/update/x" } }) }));
  assert.deepEqual(stateOf(done, false), { done: true, said: "Posted", url: "https://www.linkedin.com/feed/update/x" });
  assert.equal(stateOf(row("approved", { ...POST, publish: "draft" })).said, "Saved as a draft");
  assert.equal(stateOf(row("rejected"), true).said, "Not posted · dismissed");
  // ...handed for the site: "handed" only once the agent has it (the owner, 2026-12-02: "Never leave user hanging..") - by the server's state
  // (cardqueue.post_state, sent as its view's `post`), never worked out here and never its words
  const via = (post) => cardOf(rv(POST, { Status: "approved", FinalText: JSON.stringify({ ...POST, result: { browser: true } }),
    view: { state: "handed", mark: "handed", words: "", post } }));
  for (const post of ["handing", "posting", "handed", "unconfirmed"]) assert.equal(stateOf(via(post)).post, post);
});


test("a post whose press failed is over: no box, no button, its error the line", async () => {
  const st = stateOf({ Status: "superseded", ActError: "the network refused the post", post: { type: "linkedin_post" } });
  assert.equal(st.live, undefined); assert.equal(st.failed, true); assert.equal(st.done, false);
});

// ...ITS CONNECTION NOT MADE, SAID ON EVERY ROAD (the card round, 2026-11-18): the review the page reads carries `Connect` (server
// _review_connect), and the card drawn from it - a review list, a batch - lost it, so its Post was lit where the chat's card said Connect
test("a card read from its review keeps the review's Connect", () => {
  const fix = { says: "Jira isn't connected", label: "Connect Jira", href: "#connector=jira" };
  assert.deepEqual(cardOf(rv({ action: "run_tool", type: "jira_comment", item: "NW-12", body: "Done." }, { Connect: fix })).connect, fix);
  assert.equal(cardOf(rv(POST)).connect, null);
  assert.equal(cardOf(rv(POST, { Connect: fix, Status: "approved" })).connect, null);
  // ...and a press that failed is said as failed, never "Not posted · dismissed" - he dismissed nothing
  const failed = cardOf(rv(POST, { Status: "superseded", ActError: "the network refused the post" }));
  assert.equal(stateOf(failed).failed, true);
  // ...AND A FAILED ONE HIS TRY AGAIN COULD GET PAST keeps it too, as the chat's card does (card.post: pending or retryable - walk 11: a tab
  // refused 401 drew "Try again" alone, its Connect dropped, while the server named Connect LinkedIn for it)
  const again = { Status: "superseded", DecideNote: "failed", ActError: "401 Client Error: Unauthorized", ActRetry: 1, Connect: fix };
  assert.deepEqual(cardOf(rv(POST, again)).connect, fix);
  assert.equal(cardOf(rv(POST, { ...again, ActRetry: null })).connect, null);
});

// AN ACT WHOSE WORDS ARE OPTIONAL IS NOT HELD ON AN EMPTY BOX (the stress round, 2026-11-18): an agent set up "close northwind/ledger#12"
// with no comment - the executor takes none (github.run_github_close) - and the card drew Close issue greyed over its empty box, a press
// nothing could light. A comment the agent wrote and the owner emptied still holds it: an empty box is never sent as the agent's words.
test("Close issue with no comment proposed can be pressed; a comment or a post the box needs cannot go empty", async () => {
  const { pressable } = await import("../src/actionCard.js");
  const close = actionFor("github_close"), CLOSE = { action: "run_tool", type: "github_close", repo: "northwind/ledger", number: 12 };
  assert.ok(pressable(close, CLOSE, ""));
  assert.ok(pressable(close, CLOSE, "Fixed in the last release."));
  assert.ok(!pressable(close, { ...CLOSE, comment: "Fixed." }, "  "));
  assert.ok(pressable(actionFor("github_issue"), { action: "run_tool", type: "github_issue", repo: "northwind/ledger", title: "Totals off" }, ""));
  assert.ok(!pressable(actionFor("jira_comment"), { action: "run_tool", type: "jira_comment", item: "NW-12" }, ""));
  assert.ok(!pressable(actionFor("linkedin_post"), { ...POST, text: "" }, ""));
});

// THE CARD'S FACE BY THE ONE RULE A FACE READS (design round 6, D3: the X card's avatar read "X(" - the first mark of "(Twitter)")
test("a post card's avatar is the account's initials by profileAvatar's rule, never a bracket", async () => {
  const { initialsOf } = await import("../src/profileAvatar.js");
  assert.equal(initialsOf("X (Twitter)"), "X");
  assert.equal(initialsOf("Northwind Social"), "NS");
  assert.equal(faceOf({ as: "Northwind Social", network: "LinkedIn" }), "NS");
});

// walk 7, 2026-11-23: a Reddit post card wore LinkedIn's "in"
test("a post card's face is its own network's, never another's", () => {
  assert.equal(faceOf({ network: "Reddit", as: "" }), "R");
  assert.equal(faceOf({ network: "X (Twitter)" }), "X");
  assert.equal(faceOf({ network: "LinkedIn", as: "Alex Doyle" }), "AD");
});

test("a post's title and content warning are his to change while it waits, and go with the press; where it goes and its link stay", () => {
  const act = actionFor("reddit_post"), P = { action: "run_tool", type: "reddit_post", subreddit: "strollers", title: "Strollers then and now", text: "A short history.", flair: "History" };
  assert.deepEqual(fieldsOf(act, P, true).filter((x) => x.editable).map((x) => x.key), ["title", "text", "flair"]);
  assert.deepEqual(changed(act, P, { ...valuesOf(act, P), title: "Strollers, then and now", flair: "" }), { title: "Strollers, then and now", flair: "" });
  assert.deepEqual(fieldsOf(act, P, false).filter((x) => x.editable), [], "gone or past, it reads what went");
  const m = actionFor("mastodon_post");
  assert.deepEqual(changed(m, { type: "mastodon_post", text: "Hi" }, { ...valuesOf(m, { text: "Hi" }), spoiler: "spoilers ahead" }), { spoiler: "spoilers ahead" });
});

// A POST'S PICTURE AT ITS FEED SIZE (the owner, 2026-11-23: "the size it would look like on LinkedIn, the same size as the text"): a 220px-tall
// thumbnail at the card's left stood beside its words; it is the words' width, its own shape, the feed's ratio held until it loads
test("a post's picture is as wide as its words, at its own shape, with its room held before it loads", () => {
  assert.equal(POST_PICTURE.width, "calc(100% - 24px)");          // the words' column: the card's 12px each side
  assert.equal(POST_PICTURE.mx, 1.5);
  assert.equal(POST_PICTURE.height, "auto");
  assert.match(POST_PICTURE.aspectRatio, /^auto /, "its own ratio once loaded, the feed's before");
  assert.ok(POST_PICTURE.borderRadius);
  for (const t of ["linkedin_post", "bluesky_post", "mastodon_post"]) assert.equal(actionFor(t)?.kind, "post", `${t} is a post card - it draws the same picture`);
});

// A WRITE ON HIS BOOKS IS SAID IN PLAIN WORDS (the card gallery, 2026-11-25: "Write quickbooks bill on QuickBooks Online", "amount: 200" and
// "vendor: Payworth (id 58)" in one box): its title from its declared head, money as money, each thing by name with its id, no box of words
test("a declared write reads as labelled lines under a plain title", () => {
  const act = actionFor("quickbooks_bill"), p = { vendor: "Payworth", vendor_id: "58", amount: 200, account: "Software subscriptions", account_id: "7" };
  assert.equal(headOf(act, p), "Bill for Payworth - $200.00 on QuickBooks");
  assert.deepEqual(act.fields.filter((f) => shownOf(f, p)).map((f) => [f.label, shownOf(f, p)]),
    [["Vendor", "Payworth (id 58)"], ["Amount", "$200.00"], ["Account", "Software subscriptions (id 7)"]]);
  assert.equal(shownOf(act.fields[1], { amount: "1,200.5" }), "$1,200.50");
  assert.ok(!hasBox(act) && pressable(act, p, "", {}), "no words of its own: its press is lit by its lines");
  assert.ok(hasBox(actionFor("jira_comment")) && !pressable(actionFor("jira_comment"), {}, "", {}));
});

// WALK 28: the X card's head read "X (Twitter) · X" (its card's own default name where a person belongs) and another "Your X (Twitter) account ·
// X (Twitter)" (the catalogue's title where the post names its network) - the network is said once, by the name the post gives it
test("a post card's head says who it goes out as, and its network once", () => {
  assert.equal(postHead({ as: "Alex Doyle", network: "LinkedIn" }), "Alex Doyle · LinkedIn");
  assert.equal(postHead({ as: "", network: "X" }), "Your X account");
  const c = cardOf({ Kind: "action", ReviewId: 3, Status: "pending", DraftText: JSON.stringify({ action: "run_tool", type: "x_post", network: "X", text: "Open Monday" }) });
  assert.equal(postHead(c), "Your X account");
});
// HIS SIGNATURE IS A PART OF THE POST'S CARD OF ITS OWN (a replay, 2026-12-09: folded into the words, a post for a forum that takes no promotion
// had no way to leave it off): its value his to change or empty, sent with the press as he left it, counted under the words, and never drawn
// twice once the words that went carry it. Invented people.
test("a post's signature is its own part of the card: his to empty, sent as he left it, counted under the words", async () => {
  const { SIG, boxWords, postWords, pressOf } = await import("../src/actionCard.js");
  const act = actionFor("linkedin_post"), sig = "-- Alex Doyle, Northwind", p = { ...POST, signature: sig };
  assert.equal(valuesOf(act, p)[SIG], sig);
  assert.equal(valuesOf(act, POST)[SIG], undefined, "a card with no signature part draws none");
  assert.deepEqual(changed(act, p, valuesOf(act, p)), {});
  assert.deepEqual(pressOf("approve", act, p, p.text, { ...valuesOf(act, p), [SIG]: "" }).fields, { signature: "" }, "emptied, the press sends it empty");
  assert.equal(postWords(p.text, sig), `${p.text}\n\n${sig}`);
  assert.equal(postWords(p.text, ""), p.text);
  assert.equal(boxWords(true, "", { text: `${p.text}\n\n${sig}`, signature: sig }, "text"), p.text, "the words that went, drawn without the part beside them");
});
