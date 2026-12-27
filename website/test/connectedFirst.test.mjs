// CONNECTIONS OPENS ON WHAT IS CONNECTED, AND A CARD NEVER SET UP SAYS WHAT IT IS FOR (2026-12-26): the page opened on 29 AI models with eight
// things connected, and nearly every card on it read "not set up · agents can use it · no key yet"
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { CONNECTED, cardState, connectedFirst, describe, matchCards, neverSetUp, oneCardPerSystem } from "../src/connectorCatalog.js";
import { connectionWords } from "../src/pageWords.js";
import { sectionOr } from "../src/browseSection.js";

const view = readFileSync(new URL("../src/ConnectorsView.jsx", import.meta.url), "utf8");
const card = (key, state, more = {}) => ({ key, type: key, channel: key, title: key, state, desc: `${key} line`, ...more });
const groups = [{ title: "AI", cards: [card("agents", "on"), card("openai", "off")] },
  { title: "Email", cards: [card("gmail", "failing"), card("outlook", "on")] },
  { title: "Agent tools", cards: [card("this-computer", "on", { plain: true }), card("guide", undefined, { guide: true }), card("later", undefined, { planned: true })] }];

test("the first section holds every connection, the ones that need him first", () => {
  const [first, ...rest] = connectedFirst(groups);
  assert.equal(first.title, CONNECTED);
  assert.deepEqual(first.cards.map((c) => c.key), ["gmail", "agents", "outlook"], "a switch, a guide and a planned card are no connections");
  assert.equal(rest.length, 3); assert.equal(rest[0], groups[0], "the catalogue's own sections keep every card");
  assert.equal(sectionOr(null, connectedFirst(groups).map((g) => g.title)), CONNECTED);
  assert.equal(sectionOr("Email", connectedFirst(groups).map((g) => g.title)), "Email", "a link to a section still lands in it");
});

test("with nothing connected there is no such section, and the page opens as it did", () => {
  const none = [{ title: "AI", cards: [card("openai", "off")] }];
  assert.equal(connectedFirst(none), none);
  assert.equal(sectionOr(CONNECTED, none.map((g) => g.title)), "AI", "...and an old address of it opens the first there is");
});

test("a search, its words and a card's link read the catalogue, so no card is found twice", () => {
  assert.match(view, /matchCards\(groups, said\.plain\)/); assert.match(view, /connectionWords\(groups\)/); assert.match(view, /groupsRef\.current = groups;/);
  assert.match(view, /const shelves = connectedFirst\(groups\);/);
  assert.equal(matchCards(groups, "gmail").length, 1);
  assert.ok(!connectionWords(groups).some((w) => w.key === "in" && w.label === CONNECTED));
});

test("a card never set up says what it is for, and keeps its state and its status line", () => {
  assert.ok(neverSetUp({ Active: 0 })); assert.ok(!neverSetUp({ Active: 0 }, 2), "reports already read through it");
  for (const has of [{ Active: 1 }, { HasSecret: true }, { LastError: "401" }, { LastSyncAt: "2026-12-26" }]) assert.ok(!neverSetUp(has), JSON.stringify(has));
  const c = describe({ desc: "not set up · agents can use it · no key yet" }, "On your own machine, failing nobody.");
  assert.equal(c.desc, "On your own machine, failing nobody."); assert.equal(c.status, "not set up · agents can use it · no key yet");
  assert.equal(cardState(c), "off", "its state is said, never read out of a description");
  const on = { desc: "on · checked 5 min ago" }; assert.equal(describe(on, ""), on, "a card with something on it says its status");
  assert.match(view, /title=\{\[tail && c\.title, c\.status\]/, "the status is in its hover");
});

test("a native card lit by its MCP road says that road's line, with no stale status", () => {
  const [g] = oneCardPerSystem([{ title: "x", cards: [{ key: "c1", type: "jira", ...describe({ desc: "not set up" }, "Jira issues come in.") },
    { key: "s2", type: "atlassian", state: "on", desc: "on - connected to Taskuary" }] }], [{ type: "atlassian", mcp: { url: "x" }, system: "jira" }]);
  assert.equal(g.cards.length, 1); assert.equal(g.cards[0].desc, "on - connected to Taskuary"); assert.equal(g.cards[0].status, "");
});

test("a system whose MCP road fails is in Connected, first, and one that works its own way is not put out by it", () => {
  const cat = [{ type: "atlassian", mcp: { url: "x" }, system: "jira" }], road = { key: "s2", type: "atlassian", state: "failing", desc: "signed out" };
  const page = (jira) => connectedFirst(oneCardPerSystem([{ title: "x", cards: [card("outlook", "on"), { key: "c1", type: "jira", ...jira }, road] }], cat))[0].cards;
  const [first] = page({ state: "off", desc: "Jira issues come in.", status: "not set up" });
  assert.deepEqual([first.key, cardState(first), first.desc, first.status], ["c1", "failing", "signed out", ""]);
  assert.equal(cardState(page({ state: "on", desc: "on" }).find((c) => c.key === "c1")), "on");
});

test("the AI CLI agents card is connected from the first frame only for a CLI that starts here", () => {
  assert.match(view, /setClisOn\(c\.data\.clis \|\| 0\)/); assert.match(view, /clis \? cliCardOf\(clis\) : clisOn \? \{ state: "on" \} : \{\}/);
});
