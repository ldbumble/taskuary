import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
const read = (n) => fs.readFileSync(path.join(process.cwd(), "src", n), "utf8");
import { browseSummary, CATALOGUE, PLANNED_CONNECTORS, onceEach, plannedFor, profileShown } from "../src/connectorCatalog.js";
import { AI_SHELF } from "../src/aiShelf.js";

const CATEGORIES = [
  "AI — agents & models", "AI — voice", "Email", "Messaging", "Developer",
  "Project management", "Databases", "Cloud & infrastructure", "Corporate systems",
  "Markets & finance", "Observability", "Agentic web", "SEO", "Files & sheets", "Everything else",
  // Social arrived last because it had NO roadmap at all until Bluesky and Mastodon were built
  // (2026-09-22) - a category holding two working cards and nothing else reads as a finished
  // subject. The order is the catalogue's own, by where each group's first planned card sits.
  "Social",
];

// A category is never empty - but its roadmap may run out: the owner, 2026-11-08, "all the ones that say coming soon just add them
// now". So the guard is that each category holds cards, working or planned, and the roadmap names no category the page lacks.
test("every connector category holds cards, and the roadmap stays inside the categories", () => {
  for (const category of CATEGORIES) assert.ok(CATALOGUE.some((c) => c.group === category), `${category} should not look empty`);
  for (const category of Object.keys(PLANNED_CONNECTORS)) assert.ok(CATEGORIES.includes(category), category);
  assert.equal(plannedFor("AI — agents & models").length, 0);      // every model provider on the roadmap now has a card
});

test("Everything else is a useful catalog rather than an empty bucket", () => {
  const all = CATALOGUE.filter((c) => c.group === "Everything else");
  assert.ok(all.length >= 10);
  // stripe was the example here until it was built (2026-11-01); shopify until it was (2026-11-08)
  assert.ok(all.some((c) => c.type === "shopify" && !c.planned));
  // ...and docusign until it was (2026-11-08): it signs in by OAuth now (oauth.py)
  assert.ok(all.some((c) => c.type === "docusign" && !c.planned));
});

test("Ahrefs is one SEO card with API and MCP setup", async () => {
  const { waysOf, oneCardPerSystem } = await import("../src/connectorCatalog.js");
  const { READ_META } = await import("../src/apiReads.js");
  const api = { ConnectorId: 901, Type: "ahrefs" };
  const mcp = { ConnectorId: 902, Type: "ahrefs_mcp" };
  assert.equal(CATALOGUE.find(row => row.type === api.Type).group, "SEO");
  assert.equal(READ_META.ahrefs.secretLabel, "Ahrefs API v3 key (write-only)");
  assert.deepEqual(waysOf(api, { ahrefs: api, ahrefs_mcp: mcp }), { API: api, MCP: mcp });
  const [group] = oneCardPerSystem([{ cards: [{ channel: api.Type }, { channel: mcp.Type }] }]);
  assert.equal(group.cards.length, 1);
});

test("catalog identifiers are unique and every card has searchable copy", () => {
  const entries = Object.values(PLANNED_CONNECTORS).flat();
  assert.equal(new Set(entries.map((c) => c.type)).size, entries.length);
  for (const entry of entries) {
    assert.match(entry.type, /^[a-z][a-z0-9_]*$/);
    assert.ok(entry.title.trim());
    assert.ok(entry.desc.trim());
  }
});

test("every card in the catalogue, working or planned, has a one-line description", () => {
  const blank = CATALOGUE.filter((c) => !String(c.desc || "").trim()).map((c) => c.type);
  assert.deepEqual(blank, []);
  const multiline = CATALOGUE.filter((c) => /\n/.test(c.desc)).map((c) => c.type);
  assert.deepEqual(multiline, []);
});

test("unknown categories safely return no entries", () => {
  assert.deepEqual(plannedFor("not a category"), []);
});

test("a card's Profile picker shows his pick at once, whatever row its page still holds - and the row's own tag until he picks", () => {
  const stale = { ConnectorId: 4, Workstream: "" };                    // the row a card's page was opened with: its reload did not re-read it
  assert.equal(profileShown(stale, null), "");
  assert.equal(profileShown(stale, { id: 4, slug: "harbor-bakery" }), "harbor-bakery");
  assert.equal(profileShown({ ConnectorId: 4, Workstream: "harbor-bakery" }, { id: 4, slug: "" }), "", "back to All profiles is a pick too");
  assert.equal(profileShown({ ConnectorId: 5, Workstream: "northwind" }, { id: 4, slug: "harbor-bakery" }), "northwind", "another card's pick is not this one's");
  assert.equal(profileShown({ ConnectorId: 4, Workstream: "northwind" }, null), "northwind", "a failed save falls back to what is stored");
});


test("one system connected twice is one card saying how many, and a link to either connection finds it", async () => {
  const { oneCardPerType } = await import("../src/connectorCatalog.js");
  const groups = [{ title: "Databases", cards: [
    { key: "s1", id: 1, type: "mssql", channel: "mssql", sys: "Microsoft SQL Server", title: "Northwind ledger", desc: "1 report uses it", state: "on", remove: {} },
    { key: "s2", id: 2, type: "mssql", channel: "mssql", sys: "Microsoft SQL Server", title: "Northwind portal", state: "failing", desc: "connection: not answering", haystack: "portal" },
    { key: "d3", id: 3, type: "postgresql", channel: "postgresql", title: "PostgreSQL", desc: "not set up" },
    { key: "pgraphql", type: "graphql", channel: "graphql", title: "graphql", planned: true }]}];
  const [g] = oneCardPerType(groups);
  assert.deepEqual(g.cards.map((c) => c.key), ["s1", "d3", "pgraphql"], "two SQL Server connections drew as two cards");
  const [sql] = g.cards;
  assert.equal(sql.title, "Microsoft SQL Server");
  assert.deepEqual(sql.ids, [1, 2]); assert.deepEqual(sql.keys, ["s1", "s2"]);
  assert.equal(sql.desc, "2 connections · Northwind ledger, Northwind portal");
  assert.equal(sql.state, "failing", "one of them failing shows on the one card");
  assert.equal(sql.remove, null, "Remove is each connection's own, on its tab");
  assert.ok(sql.haystack.includes("portal"), "searching the second connection's name finds the card");
  assert.equal(oneCardPerType([{ title: "x", cards: [g.cards[1]] }])[0].cards[0], g.cards[1], "a system connected once is untouched");
});

test("one card, every way in: API, its vendor's MCP server and its command-line tool are tabs of the one card", async () => {
  const { waysOf, wayState } = await import("../src/connectorCatalog.js");
  const api = { ConnectorId: 3, Type: "github", Name: "GitHub", Active: 1 }, mcp = { ConnectorId: 9, Type: "github_mcp", Active: 0 };
  const all = waysOf(api, { github: api, github_mcp: mcp });
  assert.deepEqual(Object.keys(all), ["API", "MCP", "CLI"]);
  assert.equal(all.CLI.cli, "gh"); assert.equal(all.CLI.row, api);
  assert.deepEqual(Object.keys(waysOf(mcp, { github: api, github_mcp: mcp })), ["API", "MCP", "CLI"]);     // ...opened from its MCP door too
  assert.deepEqual(Object.keys(waysOf(api, { github: api })), ["API", "CLI"]);                             // ...no MCP set up: still its CLI
  assert.equal(wayState("CLI", all.CLI), "set up");
  assert.notEqual(wayState("CLI", { cli: "gh", row: { Active: 0 } }), "set up");                       // ...its sign-in is the API card's
  const jira = { ConnectorId: 16, Type: "jira" };
  assert.deepEqual(Object.keys(waysOf(jira, { jira, atlassian: { ConnectorId: 194, Type: "atlassian" } })), ["API", "MCP"]);
  assert.equal(waysOf({ ConnectorId: 5, Type: "notion" }, {}), null);                                    // ...one way in: no tabs
});

test("Vercel keeps its existing MCP connection and uses the API token for CLI on one card", async () => {
  const { waysOf, wayState, oneCardPerSystem } = await import("../src/connectorCatalog.js");
  const api = { ConnectorId: 201, Type: "vercel_api", Active: 0 };
  const mcp = { ConnectorId: 198, Type: "vercel", Active: 1 };
  const byType = { vercel_api: api, vercel: mcp };
  for (const row of [mcp, api]) {
    const ways = waysOf(row, byType);
    assert.deepEqual(ways, { API: api, MCP: mcp, CLI: { cli: "vercel", row: api } });
    assert.notEqual(wayState("CLI", ways.CLI), "set up");
  }
  const [group] = oneCardPerSystem([{ cards: [{ channel: api.Type }, { channel: mcp.Type, state: "on" }] }]);
  assert.equal(group.cards.length, 1);
  assert.equal(group.cards[0].state, "on");
  api.Active = 1;
  assert.equal(wayState("CLI", waysOf(mcp, byType).CLI), "set up");
});
