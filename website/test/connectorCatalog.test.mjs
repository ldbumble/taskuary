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
  "Markets & finance", "Observability", "Agentic web", "Files & sheets", "Everything else",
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

