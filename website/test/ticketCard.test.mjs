// CARD DESIGN D, TICKET - WHAT A PRESS DOES TO THE CARD'S LOOK (docs/card-design-d; the owner, 2026-12-11: "The button itself should say sent,
// not a button next to saying sent."; 2026-12-12: "I like D more ... build it"). Through the real components, rendered as the page draws them:
// the stub holds one person a line; a post's picture spans its whole preview; after a press the stub is stamped and the pressed button itself is
// the result - nothing added beside it, nothing else to press, the bar the height it was. Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: "const a = { get: async () => ({ data: {} }), post: async () => ({ data: {} }), put: async () => ({ data: {} }), delete: async () => ({ data: {} }), interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } }, create: () => a }; export default a;" })); } };
const page = async () => {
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
    const f = join((await import("../browser/tempdirs.mjs")).ownTemp("tq-ticket-"), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
    return import(pathToFileURL(f).href);
  } finally { clearInterval(hold); }
};
let P_; const P = { then: (a, b) => (P_ ||= page()).then(a, b) };
const { JSDOM } = await import("jsdom");
// ...the page as drawn, its styles' own text left out (emotion writes a <style> beside a node it styles on the server)
const dom = (html) => { const d = new JSDOM(`<body>${html}</body>`).window.document; d.querySelectorAll("style").forEach((x) => x.remove()); return d; };

// ...an email to two people, copying two, carrying a file - and the same email sent, and the same email the mailbox refused
const env = (more = {}) => JSON.stringify({ channel: "email", to: ["Ray Colton <ray.colton@northwind.example>", "erin@northwind.example"], subject: "Bus for the March offsite",
  cc: ["gail.moreno@northwind.example", "paula@northwind.example"], attachments: [{ name: "offsite-budget.pdf", size: 2048 }], ...more });
const EMAIL = { ReviewId: 11, TaskId: 7, Kind: "slot", Status: "pending", Channel: "email", DraftText: "Hi Ray,\n\nCould you quote a bus for 40 people?\n\nAlex", CanSend: 1, Deliver: env() };
const SENT = { ...EMAIL, Status: "sent", DecidedAt: "2026-12-12 10:42:00", DecidedBy: "owner", FinalText: EMAIL.DraftText, DeliveryState: "sent" };
const FAILED = { ...EMAIL, DeliveryState: "failed", Reason: "Not sent: the mailbox refused it - 550 mailbox unavailable. The draft stays on the task." };
const action = (id, p, more = {}) => ({ ReviewId: id, TaskId: 7, Kind: "action", Status: "pending", DraftText: JSON.stringify(p), CreatedAt: "2026-12-12 10:40:00", ...more });
const POST = { action: "run_tool", type: "linkedin_post", connector_id: 3, text: "We compared three expense tools for a 40-person team.", image: "expense-tools.png" };
const POSTED = action(40, POST, { Status: "approved", DecidedAt: "2026-12-12 10:44:00", FinalText: JSON.stringify({ ...POST, result: { url: "https://www.linkedin.example/p/1" } }) });

const stubOf = (d) => d.querySelector("[data-tq-stub]");
const bar = (d) => d.querySelector(".tq-tk-bar");
// ...what is pressable on the card: every button not in the unseen copy of the row it waited with
const live = (d) => [...d.querySelectorAll("button")].filter((b) => !b.closest("[aria-hidden='true'], [inert]") && !b.disabled);

test("an address is one person a line on the stub: To, then Cc, each whole, in order", async () => {
  const d = dom((await P).card(EMAIL)), stub = stubOf(d);
  assert.ok(stub, "the card has a stub");
  const people = [...stub.querySelectorAll("[data-tq-person-line]")].map((p) => p.textContent.replace(/✕/g, "").trim());
  assert.deepEqual(people, ["Ray Coltonray.colton@northwind.example", "erin@northwind.example", "gail.moreno@northwind.example", "paula@northwind.example"]);
  const ray = stub.querySelector("[data-tq-person-line]");
  assert.equal(ray.querySelector(".tq-tk-name").textContent, "Ray Colton", "a name over its address");
  assert.equal(ray.querySelector(".tq-tk-addr").textContent, "ray.colton@northwind.example", "the address whole, under the name");
  assert.match(stub.querySelector("[data-tq-fact-of='Attached']")?.textContent || "", /offsite-budget\.pdf/, "what rides with it is on the stub");
});

test("after a press the stub is stamped and the pressed button itself reads the result - the time where the other stood, nothing else to press", async () => {
  const k = await P, before = dom(k.card(EMAIL)), after = dom(k.card(SENT));
  assert.equal(stubOf(before).querySelector("[data-tq-stamp]"), null, "waiting, no stamp");
  assert.equal(stubOf(before).getAttribute("data-result"), "");
  const stamp = stubOf(after).querySelector("[data-tq-stamp]");
  assert.equal(stamp?.textContent, "Sent", "the stub is stamped with the result");
  assert.equal(stubOf(after).getAttribute("data-result"), "ok", "and turns green");
  const results = after.querySelectorAll(".tq-tk-result");
  assert.equal(results.length, 1, "one result, in the pressed button's place");
  assert.match(results[0].textContent, /Sent/);
  assert.deepEqual(live(after).map((b) => b.textContent), [], "no button to press after it went");
  assert.match(bar(after).querySelector("[data-tq-sent-line]")?.textContent || "", /\d/, "its time where the other button stood");
  // ...and a press that failed: stamped NOT SENT, red, its reason whole under the bar - the presses over it the way on
  const failed = dom(k.card(FAILED));
  assert.equal(stubOf(failed).querySelector("[data-tq-stamp]")?.textContent, "Not sent");
  assert.equal(stubOf(failed).getAttribute("data-result"), "fail");
  const why = failed.querySelector(".tq-tk-why");
  assert.match(why?.textContent || "", /550 mailbox unavailable\. The draft stays on the task\./, "the reason whole, never cut");
  assert.ok(live(failed).some((b) => /^Send/.test(b.textContent)), "Send is still there to press again");
});

test("the card keeps its size through a press: the same stub, the same bar - the result in the box the press stood in", async () => {
  const k = await P, before = dom(k.card(EMAIL)), after = dom(k.card(SENT));
  const facts = (d) => [...stubOf(d).querySelectorAll("[data-tq-fact-of], [data-tq-to-line], [data-tq-cc-row]")].map((f) => f.getAttribute("data-tq-fact-of") || f.getAttribute("data-tq-cc-row") || "To");
  assert.deepEqual(facts(after), facts(before), "the stub's facts are the same before and after");
  assert.equal(stubOf(after).querySelectorAll("[data-tq-person-line]").length, stubOf(before).querySelectorAll("[data-tq-person-line]").length);
  assert.equal(bar(after).children.length, 1, "the bar: the one row it waited in, its pressed button now the result");
  // ...every press it had is still there, greyed and seen, but the one he took (the owner, 2026-12-27: "when you hit approve it should never remove the buttons")
  const had = [...bar(before).querySelectorAll("[data-tq-press]")], kept = [...bar(after).querySelectorAll("[data-tq-kept-press]")];
  assert.equal(kept.length, had.length);
  assert.deepEqual(kept.filter((b) => b.style.visibility === "hidden").map((b) => b.hasAttribute("data-tq-kept-took")), [true], "only the press he took gives its place, to its result");
  assert.ok(kept.every((b) => b.disabled), "nothing left to press");
  // ...the result box is the press's box: the same height and floor, laid over it (ticket.css)
  const css = readFileSync(new URL("../src/ticket.css", import.meta.url), "utf8"), rule = (sel) => css.match(new RegExp(`${sel.replace(/[.*+?^${}()|[\]\\/>]/g, "\\$&")} \\{([^}]*)\\}`))?.[1] || "";
  assert.match(rule(".tq-tk-bar .MuiButton-root"), /height: 44px/);
  assert.match(rule(".tq-tk-bar .tq-tk-result.tq-tk-result"), /height: 44px/);
  assert.match(rule(".tq-tk-bar .MuiButton-contained"), /min-width: 180px/);
  assert.match(rule(".tq-tk-bar .tq-tk-result.tq-tk-result"), /min-width: 180px/);
  assert.match(rule(".tq-tk-bar > *"), /grid-area: 1 \/ 1/, "the result stands over the row it waited with, in one cell");
  // ...a held step the same: Approve itself becomes what came of it
  const STEP = action(30, { action: "shell_act", sid: "s", command: "git push origin fix", about: "Push the fix", why: "it leaves this computer" });
  const ran = dom(k.held([{ ...STEP, Status: "approved", DecidedAt: "2026-12-12 10:45:00", FinalText: JSON.stringify({ action: "shell_act", result: { said: "pushed" } }) }]));
  assert.equal(ran.querySelectorAll(".tq-tk-result").length, 1);
  assert.deepEqual(live(ran).map((b) => b.textContent), [], "nothing to press once it ran");
});

test("a post shows as its network will: its picture across the whole preview, and stamped POSTED once it went", async () => {
  const k = await P, d = dom(k.act(action(40, POST)));
  const preview = d.querySelector(".tq-tk-main.tq-tk-post");
  assert.ok(preview, "the post's preview is the content");
  assert.ok(preview.querySelector("[data-tq-act-image]"), "its picture in the preview");
  assert.deepEqual([...stubOf(d).querySelectorAll("[data-tq-fact-of]")].map((f) => f.getAttribute("data-tq-fact-of")).filter((x) => x !== "With"), ["On", "As"]);
  const css = readFileSync(new URL("../src/ticket.css", import.meta.url), "utf8");
  const img = css.match(/\.tq-tk-main\.tq-tk-post \[data-tq-act-image\], [^{]*\{([^}]*)\}/)?.[1] || "";
  assert.match(img, /width: 100%/, "the picture spans the preview");
  assert.match(img, /height: auto/, "at its own shape");
  assert.match(img, /border-radius: 8px/);
  const went = dom(k.act(POSTED));
  assert.equal(stubOf(went).querySelector("[data-tq-stamp]")?.textContent, "Posted");
  assert.equal(went.querySelectorAll(".tq-tk-result").length, 1);
  assert.match(went.querySelector(".tq-tk-result").textContent, /Posted/);
});

// POSTING, THEN POSTED ONLY ONCE THE SITE SHOWS IT (the owner's written OK, 2026-12-13: "press post should say posting and then check if it went then
// status should be posted"): the pressed button reads Posting… while its Post runs or ran unseen; a turn that ended with nothing seen reads Not
// confirmed where its result stands, its one press Check
test("busy controls have a reversing highlight with a static reduced-motion state", () => {
  const css = readFileSync(new URL("../src/ticket.css", import.meta.url), "utf8");
  assert.match(css, /\[data-tq-busy\]::after\s*\{[^}]*animation:\s*tq-busy-sweep[^}]*infinite alternate/);
  assert.match(css, /@keyframes tq-busy-sweep/);
  assert.match(css, /prefers-reduced-motion: reduce\)\s*\{\s*\[data-tq-busy\]::after\s*\{[^}]*animation: none/);
});

test("a post through the browser reads Posting… on its pressed button, then Not confirmed with Check - never Posted before the site shows it", async () => {
  const k = await P, X = { action: "run_tool", type: "x_post", text: "Invoices in one place - live Monday." };
  const via = (post, words) => action(41, X, { Status: "approved", DecidedAt: "2026-12-12 10:44:00", FinalText: JSON.stringify({ ...X, result: {} }), Post: post,
    view: { state: post === "not_seen" ? "done" : "handed", mark: post === "not_seen" ? "approved" : "handed", words, post } });
  for (const post of ["posting", "unconfirmed"]) {
    const d = dom(k.act(via(post, "Posting - its Post ran; not yet seen on the site.")));
    assert.ok(bar(d).hasAttribute("data-tq-after-working"), `${post}: the pressed button works`);
    assert.equal(bar(d).querySelector(".tq-tk-result")?.textContent.trim(), "Posting…", post);
    assert.ok(bar(d).querySelector('.tq-tk-result[data-tq-busy][aria-busy="true"]'));
    assert.equal(bar(d).querySelector('[role="progressbar"]'), null);
    assert.ok(!stubOf(d).querySelector("[data-tq-stamp]"), `${post}: no stamp - nothing is posted yet`);
    assert.equal(live(d).length, 0, `${post}: nothing to press while it runs`);
  }
  const d = dom(k.act(via("not_seen", "Not confirmed - its Post ran, but the post was not seen on the site. Check has the agent look; nothing is posted again.")));
  assert.equal(stubOf(d).querySelector("[data-tq-stamp]")?.textContent, "Not confirmed");
  assert.deepEqual(live(d).map((b) => b.textContent), ["Check"], "its one press is Check");
  assert.ok(!/Posted/.test(d.body.textContent), "never posted on no proof");
});

// ...THE OWNER, 2026-12-14, of a reply copying one: "this is not pixel perfect. extra space on bottom" - and a long display name broke in the stub,
// its last word alone on a line. A reply on its task drew a line under the bar that every chat hid, and its empty room stayed a blank band under
// Send; a name and an address are each one line, cut with the whole of it on hover
const REPLY = { ...EMAIL, ReviewId: 12, Kind: "reply", Deliver: env({ to: ['"Moreno-Blake, Gail D. at NORTHWIND HOLDINGS" <gail.moreno-blake@holdings.northwind.example>'], cc: ["erin@northwind.example"] }) };
test("a reply ends at its bar: nothing drawn under Send to leave a band of blank card", async () => {
  const d = dom((await P).card(REPLY)), frame = d.querySelector("[data-tq-review-card]");
  assert.ok(bar(d), "the reply has its bar");
  assert.equal(d.querySelector("[data-tq-then-line]"), null, "no line under the bar for a chat to hide");
  const under = frame.querySelector(":scope > .tq-tk-under");
  assert.ok(!under || !under.children.length, "nothing under the bar - its room is drawn only for what it holds");
});

test("a name and an address are each one line on the stub: cut where too long, the whole of it on hover, never broken after the @", async () => {
  const d = dom((await P).card(REPLY)), gail = stubOf(d).querySelector("[data-tq-person-line]");
  const name = gail.querySelector(".tq-tk-name .tq-tk-clip"), addr = gail.querySelector(".tq-tk-addr .tq-tk-clip");
  assert.equal(name?.getAttribute("title"), "Moreno-Blake, Gail D. at NORTHWIND HOLDINGS", "the whole name on hover");
  assert.equal(addr?.getAttribute("title"), "gail.moreno-blake@holdings.northwind.example", "the whole address on hover");
  assert.equal(stubOf(d).querySelectorAll("wbr").length, 0, "no place to break an address");
  const css = readFileSync(new URL("../src/ticket.css", import.meta.url), "utf8"), rule = (sel) => css.match(new RegExp(`(?:^|\\n)${sel.replace(/[.*+?^${}()|[\]\\/>]/g, "\\$&")} \\{([^}]*)\\}`))?.[1] || "";
  assert.match(rule(".tq-tk-name, .tq-tk-addr"), /white-space: nowrap/, "one line each");
  assert.match(rule(".tq-tk-clip"), /text-overflow: ellipsis/, "cut with an ellipsis");
  assert.doesNotMatch(rule(".tq-tk-name") + rule(".tq-tk-addr"), /overflow-wrap/, "never wrapped");
  // ...and its Remove beside the line, centred on it
  const cc = [...stubOf(d).querySelectorAll("[data-tq-cc-row] [data-tq-person-line]")].pop();
  assert.ok(cc.querySelector(".tq-tk-name > button[aria-label^='Remove'], .tq-tk-addr > button[aria-label^='Remove']"), "the Remove is on the address's own line");
  assert.match(rule(".tq-tk-name, .tq-tk-addr"), /align-items: center/);
});

// THE CARDS' FINISH (2026-12-25): what the pictures of every card showed crooked, held by the values that drew it
const cssOf = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");
test("a stamp never cuts the kind it stands beside: COMMENT holds a second line for COMMENTED, not COMM... beside it", async () => {
  const act = { action: "comment_issue", repo: "northwind/ledger", number: 12, body: "Fixed in the totals branch." };
  const d = dom((await P).card(action(50, act, { Status: "approved", DecidedAt: "2026-12-12 10:44:00", FinalText: JSON.stringify({ ...act, result: { said: "commented" } }) })));
  const head = stubOf(d).querySelector(".tq-tk-kind"), kind = head.querySelector("[data-tq-kind]").textContent, stamp = head.querySelector("[data-tq-stamp]").textContent;
  assert.equal(stamp, "Commented", "the stamp is the result's own word");
  assert.ok(head.hasAttribute("data-long"), `"${kind}" and "${stamp}" are wider than a 190px stub's 159px, so the kind holds a second line`);
  // ...from its first frame, waiting: the card is the same height before and after
  assert.ok(stubOf(dom((await P).card(action(51, act)))).querySelector(".tq-tk-kind").hasAttribute("data-long"), "waiting too");
});

test("the small-caps labels read at 4.5:1 on every tint a stub takes, light and dark", () => {
  const css = cssOf("ticket.css"), [light, dark] = [css.match(/:root \{([\s\S]*?)\n\}/)[1], css.match(/html\[data-theme="dark"\] \{([\s\S]*?)\n\}/)[1]];
  const lum = (h) => { const [r, g, b] = [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  for (const [name, vars] of [["light", light], ["dark", dark]]) {
    const v = (k) => vars.match(new RegExp(`--${k}: (#[0-9A-Fa-f]{6})`))[1];
    for (const k of ["tk-label", "tk-muted", "tk-kind"]) for (const bg of ["tk-mail", "tk-post", "tk-ask", "tk-ok-bg", "tk-fail-bg", "tk-no-bg"]) {
      const [a, b] = [lum(v(k)), lum(v(bg))], ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
      assert.ok(ratio >= 4.5, `${name}: ${k} on ${bg} is ${ratio.toFixed(2)}:1`);
    }
  }
});

test("a sheet on a narrow card scrolls sideways and breaks no word", () => {
  const css = cssOf("publishedPages.css");
  assert.match(css.match(/\.tq-published-table\.tq-sheet-grid table \{([^}]*)\}/)[1], /max-width: none/, "as wide as its columns, past the chat's 100%");
  assert.doesNotMatch(css.match(/\.tq-published-table\.tq-sheet-grid :is\(th, td\) \{([^}]*)\}/)[1], /overflow-wrap: anywhere/, "never inside a word");
});
