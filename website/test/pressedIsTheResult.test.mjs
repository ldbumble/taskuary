// THE PRESSED BUTTON IS THE RESULT (the owner, 2026-12-12: "check the ui/ux after each press is the same and don't have extra buttons after";
// docs/CARD-DESIGN-OWNER.md; drawn as card design D, docs/card-design-d): through the real card, waiting and settled - sent, dismissed, failed. Once
// settled the card's bar shows one thing where its buttons stood: the press he took, as its result ("✓ Sent"), no button beside it, no second word
// for it, no line saying again whom it went to. A failure says "Not sent" in the bar and its reason whole under it, never cut, the way past it beside
// it. To, Cc and Bcc list one address a line; a card's picture is the card's width. Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: "const a = { get: async () => ({ data: {} }), post: async () => ({ data: {} }), put: async () => ({ data: {} }), delete: async () => ({ data: {} }), interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } }, create: () => a }; export default a;" })); } };
let P_;
const page = () => (P_ ||= (async () => {
  const hold = setInterval(() => {}, 1000);
  try {
    const { build } = await import("esbuild");
    const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
      import React from "react"; import { renderToStaticMarkup } from "react-dom/server.browser";
      import ReviewDecision from "./src/ReviewDecision.jsx"; import { CARD_MEDIA } from "./src/Artifact.jsx"; import { addressLines } from "./src/replyDelivery.js";
      export { CARD_MEDIA, addressLines };
      export const card = (r) => renderToStaticMarkup(<ReviewDecision review={r} onChanged={() => {}} />);` },
      bundle: true, write: false, format: "esm", jsx: "automatic", platform: "node", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"' },
      loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
    const { writeFileSync } = await import("node:fs"), { join } = await import("node:path"), { pathToFileURL } = await import("node:url");
    const f = join((await import("../browser/tempdirs.mjs")).ownTemp("tq-pressedresult-"), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
    return import(pathToFileURL(f).href);
  } finally { clearInterval(hold); }
})());
const { JSDOM } = await import("jsdom");
const doc = (html) => { const d = new JSDOM(`<body>${html}</body>`).window.document; d.querySelectorAll("style").forEach((e) => e.remove()); return d; };
const env = (more = {}) => JSON.stringify({ channel: "email", to: ["erin@northwind.example"], cc: ["gail@northwind.example", "ray@northwind.example"], subject: "Re: Plans", ...more });
const reply = (more = {}) => ({ ReviewId: 11, TaskId: 7, Kind: "reply", Status: "pending", Channel: "email", MessageId: 5, FromName: "Erin Blake", FromEmail: "erin@northwind.example",
  DraftText: "Thanks Erin - the plans are attached.", CanSend: 1, Deliver: env(), ...more });
const DONE = "2026-12-12 09:05:00";
const STATES = {
  sent: reply({ Status: "approved", FinalText: "Thanks Erin - the plans are attached.", DecidedAt: DONE }),
  dismissed: reply({ Status: "rejected", DecidedBy: "owner", DecidedAt: DONE }),
};
// ...what the eye finds in the card's foot: every element in it not kept out of sight (hidden, or out of the row's flow)
const unseen = (e) => { for (let x = e; x && !x.classList?.contains("tq-tk-bar"); x = x.parentElement) {
  const st = x.getAttribute?.("style") || ""; if (/visibility:\s*hidden|display:\s*none/.test(st) || x.getAttribute?.("aria-hidden") === "true") return true; } return false; };
const footOf = (html) => doc(html).querySelector(".tq-tk-bar");

test("settled, the press he took is the one thing in the card's foot - its result in its place, no button beside it", async () => {
  const k = await page();
  for (const [name, r] of Object.entries(STATES)) {
    const foot = footOf(k.card(r)); assert.ok(foot, `${name}: a foot`);
    const shown = [...foot.querySelectorAll("button")].filter((b) => !unseen(b));
    assert.deepEqual(shown.map((b) => b.textContent), [], `${name}: no button stands after the press`);
    const marks = foot.querySelectorAll("[data-tq-pressed]");
    assert.equal(marks.length, 1, `${name}: one result`);
    assert.equal(marks[0].textContent, { sent: "✓ Sent", dismissed: "Dismissed" }[name], `${name}: the pressed button's own word, then its tick`);
    const seen = [...foot.querySelectorAll(".tq-tk-row:not([data-tq-kept-row])")].map((r) => r.textContent).join(" ");
    assert.doesNotMatch(seen, /erin@|gail@|copying/, `${name}: nothing beside it says again whom it went to`);
  }
});

test("waiting, the bar is the presses; settled, the same bar - the same rows, so the card keeps its size", async () => {
  const k = await page(), rows = (html) => [...doc(html).querySelector("[data-tq-card-body]").children].map((e) => e.tagName);
  const bar = (html) => [...doc(html).querySelector(".tq-turn-frame").children].map((e) => e.className.split(" ")[0]);
  const waits = rows(k.card(reply()));
  for (const [name, r] of Object.entries(STATES)) { assert.deepEqual(rows(k.card(r)), waits, `${name}: the rows it waited with`);
    assert.deepEqual(bar(k.card(r)), bar(k.card(reply())), `${name}: the ticket's parts it waited with`); }
  // ...and one height for the bar in every state: its presses and the result that stands in for them are one box (ticket.css)
  const css = readFileSync(new URL("../src/ticket.css", import.meta.url), "utf8");
  assert.match(css, /\.tq-tk-bar \.MuiButton-root \{[^}]*height: 44px/); assert.match(css, /\.tq-tk-bar \.tq-tk-result\.tq-tk-result \{[^}]*height: 44px/);
});

test("a press that failed reads Not sent in its bar, its stub stamped, its reason whole under the bar and the way past it beside it", async () => {
  const k = await page(), why = "Not sent: the mailbox refused it - the account is locked until an administrator opens it again; nothing left this computer.";
  const d = doc(k.card(reply({ DeliveryState: "failed", Reason: why }))), bar = d.querySelector(".tq-tk-bar"), said = d.querySelector("[data-tq-review-failed]");
  const mark = bar.querySelector('[data-tq-pressed="failed"]');
  assert.ok(mark && said, "its mark in the bar and its reason");
  assert.match(mark.textContent, /^Not sent$/);
  assert.equal(d.querySelector("[data-tq-stamp]")?.textContent, "Not sent", "its stub stamped");
  assert.ok(bar.compareDocumentPosition(said) & 4, "the reason under the bar");
  assert.ok(bar.querySelector("[data-tq-press]"), "the way past it in the bar");
  assert.ok(said.textContent.includes("until an administrator opens it again"), "read whole");
  assert.equal(d.querySelector("[data-tq-fail-more]"), null, "never a click away");
  assert.ok([...bar.querySelectorAll("[data-tq-press]")].every((b) => /MuiButton-text/.test(b.className)), "the way past it quiet - never a lit row of buttons again");
});

test("pending and sent cards keep each full display name with its own address", async () => {
  const k = await page(), long = "Long".repeat(40);
  const to = ["erin@northwind.example", '"Colton, Ray, Jr." <ray@northwind.example>', "gail@northwind.example", long + " <p@northwind.example>"];
  for (const state of [reply(), STATES.sent]) {
    const d = doc(k.card({ ...state, FromName: "Blake @ East, Erin at Northwind", Deliver: env({ to, cc: [to[1], to[2]], bcc: [to[1]] }) }));
    // ...each one line, cut with "…" where too long and the whole of it on hover (the owner, 2026-12-14: "card pixels should be .... show the whole
    // thing on hover"): the full words are kept, in the line and in its title
    assert.deepEqual([...d.querySelectorAll("[data-tq-cc-row] .tq-tk-addr .tq-tk-clip")].map(a => [a.textContent, a.getAttribute("title")]),
      [["ray@northwind.example", "ray@northwind.example"], ["ray@northwind.example", "ray@northwind.example"]]);
    const people = [...d.querySelectorAll("[data-tq-to-line] [data-tq-person-line]")];
    assert.ok(people.every(p => [...p.querySelectorAll(".tq-tk-clip")].every(s => s.getAttribute("title") === s.textContent)), "the whole of each on hover");
    assert.deepEqual(people.map(p => [...p.querySelectorAll(".tq-tk-clip")].map(s => s.textContent)), [
      ["Blake @ East, Erin at Northwind", to[0]], ["Colton, Ray, Jr.", "ray@northwind.example"],
      [to[2]], [long, "p@northwind.example"],
    ]);
  }
});

test("To, Cc and Bcc list one address a line", async () => {
  const k = await page(), d = doc(k.card(reply({ Deliver: env({ to: ["erin@northwind.example", "paula@northwind.example"] }) })));
  const to = d.querySelector("[data-tq-to-line]"), cc = d.querySelector("[data-tq-cc-row]");
  // ...a person's lines: its name, then its address (each one line, cut with its whole value on hover - ticketCard.test)
  const lines = (e) => [...e.querySelectorAll("[data-tq-person-line]")].map((p) => [...p.children].map((x) => x.textContent.replace(/✕/g, "")).join(" <") + (p.children.length > 1 ? ">" : ""));
  assert.deepEqual(lines(to), ["Erin Blake <erin@northwind.example>", "paula@northwind.example"]);
  assert.deepEqual(lines(cc), ["gail@northwind.example", "ray@northwind.example"]);
  assert.deepEqual(k.addressLines("Blake, Erin <erin@northwind.example>, gail@northwind.example"), ["Blake, Erin <erin@northwind.example>", "gail@northwind.example"],
    "a comma in a name stays its name's");
});

test("a card's picture is the card's whole width, one shape from its first frame", async () => {
  const { CARD_MEDIA } = await page();
  assert.equal(CARD_MEDIA.width, "100%"); assert.equal(CARD_MEDIA.aspectRatio, "1.91 / 1"); assert.equal(CARD_MEDIA.objectFit, "contain");
});
