import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { BOARD, canvasRequestFromHash, hashFor, placeOf } from "../src/canvasLinks.js";

// Every link the app writes still lands once the tabs are gone (the canvas redesign, 2026-09-29).
test("each old link becomes a canvas request", () => {
  assert.deepEqual(canvasRequestFromHash("#task=123", 4), { kind: "task", tid: 123, n: 4 });
  assert.deepEqual(canvasRequestFromHash("#new-task"), { kind: "new", n: 0 });
  assert.deepEqual(canvasRequestFromHash("#report=17").state, { section: "reports", open: 17 });
  // a failed workflow run's Fix with AI, pressed on its task: the workflow opens with the fix asked for
  assert.deepEqual(canvasRequestFromHash("#report=17&fix=9021").state, { section: "reports", open: 17, fix: 9021 });
  assert.deepEqual(canvasRequestFromHash("#report=new").state, { section: "reports", open: "new-report" });
  assert.deepEqual(canvasRequestFromHash("#report=workflows").state, { section: "workflows", open: null });
  assert.deepEqual(canvasRequestFromHash("#report=new-agent").state, { section: "workflows", open: "new-agent" });
  assert.equal(canvasRequestFromHash("#connector=gmail").area, "connections");
  // the Assistant's "Open WhatsApp's Chats": the card, its Chats step searched for the group named - and the link round-trips
  assert.deepEqual(canvasRequestFromHash("#connector=whatsapp&chats=Northwind%20Team").state,
    { section: null, open: null, connector: "whatsapp", chats: "Northwind Team" });
  assert.equal(canvasRequestFromHash("#connector=whatsapp&chats=").state.chats, "");
  assert.equal(hashFor("connections", { connector: "whatsapp", chats: "Northwind Team" }), "#connector=whatsapp&chats=Northwind%20Team");
  assert.equal(canvasRequestFromHash("#connector=gmail").state.chats, undefined);
  assert.equal(canvasRequestFromHash("#cli-agents").area, "connections");
  assert.deepEqual(canvasRequestFromHash("#settings=config&group=Which%20AI%20does%20what").state, { section: "config", open: "Which AI does what" });
  // ...and a link written before the section was renamed (one already said in a chat) lands on it too, its setting held
  assert.deepEqual(canvasRequestFromHash("#settings=config&group=How%20mail%20is%20sorted&key=triage_ai").state,
    { section: "config", open: "Which AI does what", knob: "triage_ai" });
  assert.deepEqual(canvasRequestFromHash("#settings=policies").state, { section: "policies", open: "policies" });
  // "update taskuary" (2026-10-23): Updates comes up with its one button lit, and the link round-trips
  assert.deepEqual(canvasRequestFromHash("#settings=updates&key=update").state, { section: "updates", open: "updates", knob: "update" });
  assert.equal(hashFor("settings", { section: "updates", open: "updates", knob: "update" }), "#settings=updates&key=update");
  assert.equal(hashFor("settings", { section: "updates", open: "updates" }), "#settings=updates");
  // ABOUT YOU (2026-11-06): Docs, Memory and the identity page left Settings - every old link lands there
  const about = (h) => { const r = canvasRequestFromHash(h); return r.area === "about" ? r.state : r; };
  assert.deepEqual(about("#settings=docs"), { section: "docs", open: null }, "Docs opens on its shelf of files");
  assert.deepEqual(about("#settings=about"), { section: "you", open: "you" });
  assert.deepEqual(about("#settings=memory"), { section: "memory", open: null });
  assert.deepEqual(about("#settings=docs&doc=learned"), { section: "memory", open: null }, "LEARNED.md reads as Memory's sentences");
  assert.deepEqual(about("#settings=docs&doc=learned&view=changes"), { section: "docs", open: "d:learned", view: "changes" }, "its What changed list stays");
  assert.deepEqual(about("#settings=docs&doc=soul"), { section: "docs", open: "d:soul" });
  // ...and SKILLS ARE REPORTS' again (the owner, the same day: "it's more about how you work, not about you"): every link to them,
  // About you's few hours' own among them, lands on Reports -> Skills
  const pb = (h) => { const r = canvasRequestFromHash(h); assert.equal(r.area, "reports", h); return r.state; };
  assert.deepEqual(pb("#settings=skills"), { section: "skills", open: null });
  assert.deepEqual(pb("#report=skills"), { section: "skills", open: null });
  assert.deepEqual(pb("#about=skills"), { section: "skills", open: null });
  assert.deepEqual(pb("#about=new-skill"), { section: "skills", open: null, newPb: 1 });
  assert.deepEqual(about("#about"), { section: null, open: null });
  assert.deepEqual(about("#about=bogus"), { section: null, open: null });
  assert.deepEqual(pb("#skill=weekly-close"), { section: "skills", open: "pb:weekly-close" });
  assert.deepEqual(pb("#skill=new:quickbooks"), { section: "skills", open: null, newFor: "quickbooks" }, "a card's New skill");
});

// THE ONE CANVAS (the owner, 2026-10-20: "it should not take you there regardless"): a link to a message - an idea's "Based on", a
// card's "<name>'s message", the setup list, a bell - is a canvas request for THAT message's card. It used to be left to the rail,
// which opened a second view of the row (Summary / Message / Triage / Agent, "undefined in chat"); that view is gone, and no link may
// resolve to anything but a canvas request.
test("a message link asks the canvas for that message's card, under either spelling", () => {
  assert.deepEqual(canvasRequestFromHash("#msg=12", 3), { kind: "msg", mid: 12, n: 3 });
  assert.deepEqual(canvasRequestFromHash("#message=12"), { kind: "msg", mid: 12, n: 0 });
});

test("a link that is not a page is left alone", () => {
  assert.equal(canvasRequestFromHash(""), null);
  assert.equal(canvasRequestFromHash("#msg=abc"), null);
  assert.equal(canvasRequestFromHash("#report=nonsense").state.open, null, "an unknown report bucket opens the list, not a blank editor");
});

// the final review (2026-09-29): "#settings=foo" crashed the whole app, on every reload - a page the app does not have
// opens the Settings sections instead
test("a settings link to a page that does not exist opens the section list", () => {
  assert.deepEqual(canvasRequestFromHash("#settings=foo").state, { section: null, open: null });
  assert.deepEqual(canvasRequestFromHash("#settings=config&group=Renamed%20group").state, { section: "config", open: "Renamed group" },
    "a group is checked by the view, which knows the groups");
});

// GOING BACK RESTORES WHERE YOU WERE (2026-10-26): a Hub topic and an opened post are steps of their own, and the Board is a place
test("a Hub topic and an open post round-trip through the address, and the Board has one of its own", () => {
  assert.equal(hashFor("hub", {}), "#hub");
  assert.equal(hashFor("hub", { section: "importers", open: null }), "#hub=importers");
  for (const s of [{ section: "importers", open: 7 }, { section: "", open: 7 }, { section: "importers", open: null }])
    assert.deepEqual(canvasRequestFromHash(hashFor("hub", s)).state, s, JSON.stringify(s));
  assert.notEqual(placeOf(hashFor("hub", { section: "", open: 7 })), placeOf("#hub"), "an opened post is a step Back can take");
  assert.equal(placeOf(BOARD), "#board");
  assert.equal(canvasRequestFromHash(BOARD), null, "the Board is no canvas page");
});

// THE LINE EVERY AGENT READS (taskuary/words.py LINK_LINE, the owner 2026-11-07): each address it teaches lands on the canvas - a task, or a
// page - and #connector=<type> opens that ONE card, so "connect your books" can be the QuickBooks card itself
test("every address the agents' link line teaches opens in place", () => {
  const py = fs.readFileSync(path.join(process.cwd(), "..", "taskuary", "words.py"), "utf8");
  const line = /LINK_LINE = \(([\s\S]*?)\)\r?\n/.exec(py)[1].replace(/#settings=<page>|#report=<id>/g, "");
  const addrs = [...line.matchAll(/#[\w=&%.:/-]+/g)].map((m) => m[0].replace(/\.$/, ""));
  assert.ok(addrs.length >= 6, addrs.join(" "));
  for (const h of addrs) assert.ok(["task", "browse"].includes(canvasRequestFromHash(h)?.kind), h);
  assert.equal(canvasRequestFromHash("#connector=quickbooks").state.connector, "quickbooks");
  assert.equal(canvasRequestFromHash("#connector=quickbooks&step=1").state.step, true);
});

test("a link kept from when skills were called playbooks opens the same place", () => {
  assert.deepEqual(canvasRequestFromHash("#report=playbooks", 3), canvasRequestFromHash("#report=skills", 3));
  assert.deepEqual(canvasRequestFromHash("#playbook=weekly-close", 3), canvasRequestFromHash("#skill=weekly-close", 3));
  assert.deepEqual(canvasRequestFromHash("#report=new-playbook", 3), canvasRequestFromHash("#report=new-skill", 3));
  assert.equal(canvasRequestFromHash("#playbook=weekly-close", 3).state.open, "pb:weekly-close");
});

// THE SCREEN WALK (2026-12-02): a reload on #task=1 after a night away opened "Good morning" with Back greyed - the day's opener cleared
// the table over the address the page had just opened at. The greeting clears only an opening with no place, or a later return.
test("the day's opener keeps the place a page opened at, and clears it on a later return", async () => {
  const { keepsPlace } = await import("../src/canvasLinks.js");
  assert.equal(typeof keepsPlace, "function");
  assert.equal(keepsPlace({ opening: true, hash: "#task=1" }), true);
  assert.equal(keepsPlace({ opening: true, hash: "" }), false);
  assert.equal(keepsPlace({ opening: false, hash: "#task=1" }), false);
});

// AN AGENT'S CONNECT FOR ANOTHER PLACE OF A KIND HE HAS (outbound.connect_fix, the owner 2026-12-14): its link carries the place, which opens
// the card pointing there or a new one filled in with it - where it points matched as the server matches it, how it signs in aside
test("a Connect link for another database carries its place, and finds the card that points there", async () => {
  const { placedCard, cardNameFor, whereOf } = await import("../src/connectorCatalog.js");
  const add = { server: "nw-sql-prod.database.windows.net", database: "Ledger", auth: "entra" };
  const h = `#connector=mssql&add=${encodeURIComponent(JSON.stringify(add))}`;
  assert.deepEqual(canvasRequestFromHash(h).state, { section: null, open: null, connector: "mssql", add });
  assert.equal(hashFor("connections", { connector: "mssql", add }), h);
  assert.equal(canvasRequestFromHash("#connector=mssql&add=%7Bnot-json").state.add, undefined, "a link that is not a place opens the card alone");
  assert.equal(canvasRequestFromHash(`#connector=mssql&add=${encodeURIComponent(JSON.stringify({ server: { $gt: 1 } }))}`).state.add, undefined);
  assert.deepEqual(whereOf(add), { server: "nw-sql-prod.database.windows.net", database: "Ledger" });
  assert.equal(cardNameFor(add), "Ledger · nw-sql-prod");
  const local = { ConnectorId: 8, Type: "mssql", ConfigJson: JSON.stringify({ server: "NW-SQL01", database: "UserDb", auth: "windows" }) };
  const azure = { ConnectorId: 9, Type: "mssql", ConfigJson: JSON.stringify({ server: "NW-SQL-PROD.database.windows.net", database: "ledger", auth: "sql" }) };
  assert.equal(placedCard([local], "mssql", add), null, "his one card points elsewhere: a new card");
  assert.equal(placedCard([local, azure], "mssql", add), azure, "one made before, signing in another way, is that card");
  assert.equal(placedCard([local], "mssql", { auth: "sql" }), null, "no place named is no card");
});
