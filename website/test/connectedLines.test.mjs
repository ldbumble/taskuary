// A CONNECTED CARD SAYS WHAT IT DOES (2026-12-27): "connection ✓ · 0 reports" and "on · brings in work, agents can use it · 1 of 1 users / chat ids on"
// repeated the card's own green border in the settings' words. Every line here is a whole line a card can show. Invented rows.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { cardStatus, dataStatus, NOT_SET_UP, unitOf } from "../src/connectorCatalog.js";
import { lineOf } from "../src/connectorLines.js";

const view = readFileSync(new URL("../src/ConnectorsView.jsx", import.meta.url), "utf8");
const ok = { Active: 1, HasSecret: 1, LastSyncAt: "x", State: { state: "connected", line: "Connected" } };
const srcs = (on, off = 0) => [...Array(on).fill({ Active: 1 }), ...Array(off).fill({ Active: 0 })];
const say = (c, o) => cardStatus(c, { roles: ["trigger", "tool"], checked: "5m ago", ...o });

test("on: what it does, how much it reads, when it last looked", () => {
  assert.equal(say(ok, { srcs: srcs(1), label: "Mailboxes" }), "Brings in work, agents can use it · 1 mailbox · checked 5m ago");
  assert.equal(say(ok, { srcs: srcs(3, 2), label: "Chats" }), "Brings in work, agents can use it · 3 of 5 chats on · checked 5m ago");
  assert.equal(say(ok, { srcs: [], label: "Chats" }), "Brings in work, agents can use it · no chats yet · checked 5m ago");
  assert.equal(say({ ...ok, LastSyncAt: null }, { roles: ["tool"], read: "brought in 4" }), "Agents can use it", "a key that is saved goes without saying");
  assert.equal(say(ok, { roles: [], keyNote: "no key needed" }), "Connected · no key needed · checked 5m ago");
});

test("not on: why comes first, in the server's words, and nothing it would do", () => {
  const st = (state, line) => ({ ...ok, State: { state, line } });
  assert.equal(say(st("signed_out", "Needs sign-in"), { srcs: srcs(1), label: "Mailbox" }), "Needs sign-in · 1 mailbox");
  assert.equal(say({ ...st("failing", "Not answering - open it to fix it"), LastError: "x" }, { srcs: srcs(2), label: "Channel IDs" }), "Not answering - open it to fix it · 2 channels");
  assert.equal(say({ ...ok, Active: 0, State: { state: "off" } }, { srcs: srcs(2), label: "Repositories" }), "Switched off · 2 repositories");
  assert.equal(say({ State: { state: "off" } }, { srcs: null }), "Not set up");
  assert.equal(NOT_SET_UP, "not set up");
});

test("a data source: the reports that read it, else what it is there for", () => {
  const about = lineOf("linkedin");
  assert.equal(dataStatus(ok, { uses: 0, about }), "Posts to your LinkedIn once you approve it");
  assert.equal(dataStatus(ok, { uses: 1, about }), "1 report uses it"); assert.equal(dataStatus(ok, { uses: 3, about }), "3 reports use it");
  assert.equal(dataStatus(ok, { about: lineOf("teams_bot"), tag: "preview" }), `${lineOf("teams_bot")} · preview`);
  assert.equal(dataStatus({ ...ok, State: { state: "signed_out", line: "Needs sign-in" } }, { uses: 2, about }), "Needs sign-in · 2 reports use it");
  assert.equal(dataStatus({ HasSecret: 1, State: { state: "off" } }, { about }), "Switched off");
});

test("what a card reads is named for a person, for every label the settings use", () => {
  const labels = [...new Set([...view.matchAll(/srcLabel: "([^"]+)"/g)].map((m) => m[1]))];
  assert.ok(labels.length > 20);
  for (const l of labels) for (const u of unitOf(l)) assert.doesNotMatch(u, /\bids?\b|names?$|[/—(]|[A-Z]|sss|ys$/, `${l}: ${u}`);
  assert.deepEqual([unitOf("Mailboxes"), unitOf("Repositories"), unitOf("Business"), unitOf("Room IDs"), unitOf("Users / chat ids")],
    [["mailbox", "mailboxes"], ["repository", "repositories"], ["business", "businesses"], ["room", "rooms"], ["person or chat", "people and chats"]]);
});

test("a card's state is said outright, never read off these words", () => {
  assert.doesNotMatch(view, /connection ✓|"on - /);
  assert.match(view, /state: type === "video_use" \? \(c\.Active \? "on" : "off"\) : litOf\(c\)/);
});
