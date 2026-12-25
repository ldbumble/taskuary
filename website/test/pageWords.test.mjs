// EACH PAGE'S FILTER WORDS (the owner, 2026-12-25: "do it both for settings and then ... all searches"): made of what the page holds, read by the
// one grammar (searchWords.js), and each says yes to the items it names and no to the rest. Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import { connectionWords, hubWords, logWords, reportWords, settingsWords } from "../src/pageWords.js";
import { passes, readWords, suggest } from "../src/searchWords.js";

const keep = (text, words, items) => { const said = readWords(text, words); return items.filter((x) => passes(said.on, x)).map((x) => x.id); };
const labels = (text, words) => suggest(text, text.length, words).map((w) => w.label);

test("settings: on, off, changed by you, and the section", () => {
  const W = settingsWords(["Email", "Notifications"]), sw = (group, value, changed = false) => ({ id: `${group}-${value}`, m: { type: "switch", group }, value, changed });
  const items = [sw("Email", "1", true), sw("Email", "0"), sw("Notifications", "1"), { id: "words", m: { type: "text", group: "Email" }, value: "1" }];
  assert.deepEqual(keep("is:on", W, items), ["Email-1", "Notifications-1"], "a line of text that says 1 is not a switch that is on");
  assert.deepEqual(keep("is:off in:email", W, items), ["Email-0"]);
  assert.deepEqual(keep("is:changed", W, items), ["Email-1"]);
  assert.deepEqual(labels("noti", W), ["Notifications"]);
});

test("connections: by the state the card itself says, and no state offered that no card is in", () => {
  const groups = [{ title: "Observability", cards: [{ id: "a", state: "on", crumb: "Observability" }, { id: "b", state: "off", crumb: "Observability" }] }, { title: "Chat", cards: [{ id: "c", state: "on", crumb: "Chat" }] }];
  const W = connectionWords(groups), items = groups.flatMap((g) => g.cards);
  assert.deepEqual(keep("is:connected", W, items), ["a", "c"]);
  assert.deepEqual(keep('in:"monitoring & alerts"', W, items), ["a", "b"], "a section goes by the name the page draws");
  assert.deepEqual(labels("is:", W), ["Connected", "Not set up"], "nothing needs attention, so it is not offered");
});

test("reports: its shelves, on and off, and a last run that failed only when one did", () => {
  const items = [{ id: 1, kind: "report", on: true, failed: true }, { id: 2, kind: "skill", on: false, failed: false }], W = reportWords(items);
  assert.deepEqual(keep("is:skill", W, items), [2]); assert.deepEqual(keep("is:failed", W, items), [1]); assert.deepEqual(keep("is:off", W, items), [2]);
  assert.deepEqual(labels("", W), ["Reports", "Skills", "Switched on", "Switched off", "Last run failed"], "no dashboards here, so none offered");
  assert.ok(!labels("", reportWords([{ id: 3, kind: "report", on: true, failed: false }])).includes("Last run failed"));
});

test("the hub: its kinds and its systems, for the server to answer", () => {
  const W = hubWords({ new_idea: { label: "new idea" }, gotcha: { label: "gotcha" } }, [{ Topic: "Ledger import" }]);
  assert.equal(readWords("is:new-idea fees", W).on[0].kind, "new_idea"); assert.equal(readWords("is:new-idea fees", W).plain, "fees");
  assert.equal(readWords('in:"ledger import"', W).on[0].topic, "Ledger import");
});

test("the activity log: who, what and which day, from its own rows", () => {
  const d = new Date(), today = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const rows = [{ id: 1, Actor: "erin", EntityType: "task", CreatedAt: `${today} 09:00:00` }, { id: 2, Actor: "triage", EntityType: "setting", CreatedAt: "2020-01-01 09:00:00" }];
  const W = logWords(rows, (r) => r.Actor);
  assert.deepEqual(keep("when:today", W, rows), [1]); assert.deepEqual(keep("by:triage", W, rows), [2]); assert.deepEqual(keep("is:setting", W, rows), [2]);
  assert.deepEqual(labels("eri", W), ["By erin"]);
});
