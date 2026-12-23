// An fyi says its thing ONCE, and its two doors are named for what they do.
//
// The card drew the item's title and then its gist under it. Mail has a subject and a body, so two
// lines earn their place - but an assistant's idea has no subject: the funnel files the same
// sentence as title and as gist, so the card printed it twice, truncated at two different points,
// beside two buttons reading "Read" and "Dig in" (the owner, 2026-09-14: "Read/Dig in mean the same
// thing and are hard to read? they eyes don't focus on one thing").
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { gistFor, norm, teamsDisplay } from "../src/fyiRow.js";

test("older Teams updates regain bullets without changing prose or existing lists", () => {
  const intro = "Status this week:\n\n";
  const lines = ["Export: ready", "Open items: reviewed", "Follow-ups: in progress", "Also a new guide."];
  const formatted = intro + lines.map(line => "- " + line).join("\n");
  assert.equal(teamsDisplay(intro + lines.join("\n")), formatted);
  for (const text of [formatted, "Hello\n\nHow are you?", intro + "First line\nSecond line\nLast line"])
    assert.equal(teamsDisplay(text), text);
});

const read = (name) => readFileSync(fileURLToPath(new URL(`../src/${name}`, import.meta.url)), "utf8");

// the row from the owner's screenshot: title and gist are one sentence, cut at 140 and at 240
const IDEA = {
  key: "msg:7001", who: "Assistant",
  title: 'Both Summit Bank contacts auto-replied out at 16:01 on "Riverton Operator LLC" — Jackie on maternity leave. I\'d resend to k',
  preview: 'Both Summit Bank contacts auto-replied out at 16:01 on "Riverton Operator LLC" — Jackie on maternity leave. I\'d resend to klazon/mhayes, the SFTP names Neil\'s re',
};

test("a gist that only restates the line above it is not shown", () => {
  assert.equal(gistFor(IDEA), "");
});

test("an FYI keeps a changed outcome after a shared opening", () => {
  const lead = "The scheduled delivery for the next production cycle is ";
  const title = lead + "confirmed";
  const update = lead + "cancelled";
  for (const field of ["summary", "preview"])
    assert.equal(gistFor({ title, [field]: update }), update);
});

test("mail keeps an update following its subject but hides an exact repeat", () => {
  const mail = { channel: "email", title: "Delivery", subject: "Delivery" };
  for (const field of ["summary", "preview"]) {
    assert.equal(gistFor({ ...mail, [field]: "Delivery cancelled" }), "Delivery cancelled");
    assert.equal(gistFor({ ...mail, [field]: " DELIVERY " }), "");
  }
});

test("a real second fact still gets its line", () => {
  const mail = { title: "PTO True up", preview: "Can you send me the PTO file for the 8/31 payroll?" };
  assert.equal(gistFor(mail), "Can you send me the PTO file for the 8/31 payroll?");
  // summary wins over preview when the server wrote one
  assert.equal(gistFor({ title: "PTO True up", summary: "She needs the 8/31 file.", preview: "Hi, ..." }),
    "She needs the 8/31 file.");
});

test("it compares the words, not the whitespace or the case", () => {
  assert.equal(gistFor({ title: "Both   Summit Bank contacts AUTO-REPLIED out", preview: "both summit bank contacts auto-replied out at 16:01" }), "");
  assert.equal(norm("  A   b \n c "), "a b c");
  assert.equal(gistFor({ title: "", preview: "anything" }), "anything");
  assert.equal(gistFor({ title: "x", preview: "" }), "");
  assert.equal(gistFor(null), "");
});

// THE OWNER, 2026-12-11: "more clear what is this email and subject looks weird. Not sure which button to press to see whole email." An opened
// FYI on a closed task read "<who> wrote on <task> (closed): <first line>" in bold, "Subject: ..." faint under it, the first line again in
// the body, then "Show the whole email" over "open the original"
import { fyiHead } from "../src/fyiRow.js";
import { openIn } from "../src/mailLinks.js";

test("an opened FYI is titled by its own subject, the task it stays on a line apart", () => {
  const kept = { who: "Erin Blake", title: "Re: September numbers", subject: "Re: September numbers", kept_title: "Move the budget review to Friday" };
  assert.deepEqual(fyiHead(kept), { title: "Re: September numbers", within: "in: Move the budget review to Friday" });
  // ...triage's title stands only where the mail had no subject; no task, no line
  assert.deepEqual(fyiHead({ title: "Lunch moved to noon" }), { title: "Lunch moved to noon", within: "" });
  assert.deepEqual(fyiHead({ title: "Budget review moved", subject: "Fwd: calendar" }).title, "Fwd: calendar");
});

test("the opened row draws that head once - no 'Subject:' line under a second title", () => {
  const src = read("assistantCards.jsx");
  const row = src.slice(src.indexOf("export function FyiMessage"), src.indexOf("// AN FYI - one or a handful"));
  assert.match(row, /fyiHead\(item\)/);
  assert.doesNotMatch(row, /Subject: \{/);
});

test("the way out is named for the app it opens, never 'open the original' beside 'Show the whole email'", () => {
  assert.equal(openIn({ SourceApp: "Outlook" }), "Open in Outlook");
  assert.equal(openIn({ SourceApp: "Gmail" }), "Open in Gmail");
  assert.equal(openIn({}), "Open where it came from");
  for (const f of ["assistantCards.jsx", "gameItem.jsx", "TaskPage.jsx"]) assert.doesNotMatch(read(f), />open the original/, f);
});
