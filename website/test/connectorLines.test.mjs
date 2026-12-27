// A CARD NOT SET UP SAYS WHAT IT IS FOR IN ONE LINE THAT FITS (2026-12-26): it showed the start of its page's text, cut mid-sentence, in a developer's words
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { CATALOGUE, PRESETS } from "../src/connectorCatalog.js";
import { LINE_TYPES, lineOf, MOST } from "../src/connectorLines.js";

const view = readFileSync(new URL("../src/ConnectorsView.jsx", import.meta.url), "utf8");
const keysOf = (name) => { const i = view.indexOf(`const ${name} = {`); return [...view.slice(i, view.indexOf("\n};", i)).matchAll(/^ {2}([a-z_0-9]+): ?\{/gm)].map((m) => m[1]); };

test("every connection has its line", () => {
  const all = [...CATALOGUE.map((c) => c.type), ...Object.keys(PRESETS), ...keysOf("META"), ...keysOf("DATA_META"), "agents"];
  assert.ok(all.length > 400, "the cards were found");
  assert.deepEqual([...new Set(all)].filter((t) => !lineOf(t)), [], "add its line to connectorLines.js: what a person gets by connecting it");
  assert.equal(lineOf("constructor"), ""); assert.equal(new Set(LINE_TYPES).size, LINE_TYPES.length);
});

test("a line fits its card, and is in everyday words", () => {
  for (const t of LINE_TYPES) {
    const l = lineOf(t);
    assert.ok(l.length >= 12 && l.length <= MOST, `${t}: ${l.length} letters: ${l}`);
    assert.doesNotMatch(l, /[—–…/]| - |\.$/, `${t}: ${l}`);
    assert.doesNotMatch(l, /\b(?:MCP|API|CLI|REST|OData|FHIR|IMAP|SMTP|SQL queries|GET|POST|endpoint|token|triage|work rail|agent tool|server's)\b/, `${t}: ${l}`);
    assert.doesNotMatch(l.replace(/\b(?:SFTP|UPS|USPS|HIPAA|LINE|CSV|SAP|NVIDIA|US|SQL)\b/g, ""), /\b[A-Z]{3,}\b/, `${t} shouts: ${l}`);
  }
});

test("the card's line is that one, and the page it opens keeps the long text", () => {
  assert.equal((view.match(/neverSetUp\([^;\n]*lineOf\(/g) || []).length, 3, "a channel's, a data source's and a special card's");
  assert.match(view, /\{m\.desc\}/); assert.match(view, /\{card\.desc\}/);
});
