// Which card a connection's setup is, as the Connections page draws it (connectSetup.cardKind). A card's Connect opens that page (the owner,
// 2026-12-03: no form ever opens inside a card).
import assert from "node:assert/strict";
import test from "node:test";
import { cardKind } from "../src/connectSetup.js";

// ...and the setup under the card is THAT connection's own kind of card, as the Connections page draws it: LinkedIn's Connect brought up the
// mail form (no fields, a greyed Connect) for a card whose setup is its keys, its Sign in with LinkedIn and its Test
test("the setup a card's Connect brings up is the card the Connections page draws for that type; only a mailbox gets the short form", () => {
  const tables = { data: { linkedin: {}, bluesky: {}, jira: {} }, tools: new Set(["notion_mcp"]) };
  for (const inline of [false, true]) {
    for (const t of ["linkedin", "bluesky", "jira"]) assert.equal(cardKind(t, tables, inline), "data", t);
    assert.equal(cardKind("notion_mcp", tables, inline), "tool");
    assert.equal(cardKind("mssql", tables, inline), "mssql");
    for (const t of ["slack", "telegram", "whatsapp"]) assert.equal(cardKind(t, tables, inline), "channel", t);
  }
  for (const t of ["outlook", "gmail", "imap"]) { assert.equal(cardKind(t, tables, true), "mail", t); assert.equal(cardKind(t, tables), "channel", t); }
});
