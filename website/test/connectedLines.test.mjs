// A CONNECTED CARD SAYS WHAT IT DOES (2026-12-27): "connection ✓ · 0 reports" and "on · brings in work, agents can use it | 1 of 1 users / chat ids on"
// repeated the card's own green border in the settings' words. Every line here is a whole line a card can show. Invented rows.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { cardStatus, dataStatus, reportUses, NOT_SET_UP, unitOf } from "../src/connectorCatalog.js";
import { lineOf } from "../src/connectorLines.js";

const view = readFileSync(new URL("../src/ConnectorsView.jsx", import.meta.url), "utf8");
const ok = { Active: 1, HasSecret: 1, LastSyncAt: "x", State: { state: "connected", line: "Connected" } };
const srcs = (on, off = 0) => [...Array(on).fill({ Active: 1 }), ...Array(off).fill({ Active: 0 })];
// ...a line break is " | " here, and a fact's own spaces do not break
const flat = (l) => l.replaceAll("\u00a0", " ").replaceAll("\n", " | ");
const say = (c, o) => flat(cardStatus(c, { roles: ["trigger", "tool"], checked: "5m ago", ...o })), data = (c, o) => flat(dataStatus(c, o));

test("on: what it does, how much it reads, when it last looked", () => {
  assert.equal(say(ok, { srcs: srcs(1), label: "Mailboxes" }), "Brings in work, agents can use it | 1 mailbox · checked 5m ago");
  assert.equal(say(ok, { srcs: srcs(3, 2), label: "Chats" }), "Brings in work, agents can use it | 3 of 5 chats on · checked 5m ago");
  assert.equal(say(ok, { srcs: [], label: "Chats" }), "Brings in work, agents can use it | No chats yet · checked 5m ago");
  assert.equal(say({ ...ok, LastSyncAt: null }, { roles: ["tool"] }), "Agents can use it", "a key that is saved goes without saying");
  assert.equal(say(ok, { roles: ["trigger", "report", "tool"], srcs: srcs(1), label: "Shops" }), "Feeds tasks, reports and agents | 1 shop · checked 5m ago", "all three fit one line");
  assert.equal(say(ok, { roles: [], keyNote: "no key needed" }), "Connected | No key needed · checked 5m ago");
});

test("cards keep their capabilities after the first read, and a fact never breaks in two", () => {
  assert.equal(say(ok, { hasRead: true, srcs: srcs(1), label: "Mailbox" }), "Brings in work, agents can use it | 1 mailbox · checked 5m ago");
  assert.equal(say(ok, { hasRead: true, srcs: [], label: "Mailbox" }), "Brings in work, agents can use it | Checked 5m ago", "a connector that reads without its own sources has no source count");
  assert.match(cardStatus(ok, { roles: ["tool"], srcs: srcs(1), label: "Mailbox", checked: "5m ago" }), /\n1\u00a0mailbox · checked\u00a05m\u00a0ago$/);
  assert.match(view, /whiteSpace: "pre-line"/);
});

test("not on: why comes first, in the server's words, and nothing it would do", () => {
  const st = (state, line) => ({ ...ok, State: { state, line } });
  assert.equal(say(st("signed_out", "Needs sign-in"), { srcs: srcs(1), label: "Mailbox" }), "Needs sign-in | 1 mailbox");
  assert.equal(say({ ...st("failing", "Not answering - open it to fix it"), LastError: "x" }, { srcs: srcs(2), label: "Channel IDs" }), "Not answering - open it to fix it | 2 channels");
  assert.equal(say({ ...ok, Active: 0, State: { state: "off" } }, { srcs: srcs(2), label: "Repositories" }), "Switched off | 2 repositories");
  assert.equal(say({ State: { state: "off" } }, { srcs: null }), "Not set up");
  assert.equal(say(st("signed_out", "Needs sign-in"), { srcs: [], label: "Mailbox" }), "Needs sign-in", "nothing chosen yet is not the thing to fix");
  assert.equal(NOT_SET_UP, "not set up");
});

test("a data source: the reports that read it, else what it is there for", () => {
  const about = lineOf("linkedin");
  assert.equal(data(ok, { uses: 0, about }), "Posts to your LinkedIn once you approve it");
  assert.equal(data(ok, { uses: 1, about }), "1 report uses it"); assert.equal(data(ok, { uses: 3, about }), "3 reports use it");
  assert.equal(data(ok, { about: lineOf("teams_bot"), tag: "preview" }), `${lineOf("teams_bot")} · preview`);
  assert.equal(data({ ...ok, State: { state: "signed_out", line: "Needs sign-in" } }, { uses: 2, about }), "Needs sign-in | 2 reports use it");
  assert.equal(data({ HasSecret: 1, State: { state: "off" } }, { about }), "Switched off");
});

test("report usage follows source connection IDs and the legacy default", () => {
  const reports = [
    { type: "cloudwatch_logs", connector_id: "20" },
    { sources: [{ type: "cloudwatch_logs", connector_id: 20 }, { type: "s3_object", connector_id: 20 }, { type: "mssql", connector_id: 10 }] },
    { type: "cloudwatch_logs", sources: [{ type: "s3_object", connector_id: 21 }] },
    { type: "s3_object", sources: [{}] },
    { type: "mssql", connector_id: 20 },
    { type: "s3_object", connector_id: 99 },
    null,
  ];
  const types = ["aws", "cloudwatch_logs", "s3_object"];
  assert.equal(reportUses(reports, types, 20, 21), 2);
  assert.equal(reportUses(reports, types, 21, 21), 2);
  assert.equal(reportUses(reports, types, 22, 21), 0);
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

test("a name that does not fit beside its dot gives way to its first words, never to half of one", () => {
  const re = new RegExp(/= \/(\^\(\.\+\?\)[^;]*)\/\.exec\(c\.title/.exec(view)[1]);
  assert.deepEqual(re.exec("Gmail / Google Workspace").slice(1), ["Gmail", " / Google Workspace"]);
  assert.deepEqual(re.exec("Sales / Ops mail").slice(1), ["Sales / Ops mail", undefined], "a name he gave it stands as he wrote it");
});
