// EACH SETTINGS CARD SAYS WHAT IS SET (the owner, 2026-12-25): "6 settings" told him nothing he could use
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import schema from "../../taskuary/settings_schema.json" with { type: "json" };
import { glance, glanceWord } from "../src/settingsGlance.js";

const src = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");
const own = new Set(["text", "lines", "signature", "block"]);
const said = (group, knob, row) => glance(group, [{ Name: knob, ...row }]).find((f, i) => schema.glance[group][i].knob === knob).value;

test("every section Settings lists has a card of two or three facts, each a knob of that section", () => {
  const listed = schema.groups.filter((g) => g !== "Assistant on your phone" && Object.values(schema.knobs).some((k) => k.group === g));
  assert.deepEqual(Object.keys(schema.glance).sort(), [...listed].sort());
  for (const [g, facts] of Object.entries(schema.glance)) {
    assert.ok(facts.length > 1 && facts.length < 4, `${g}: ${facts.length}`);
    for (const f of facts) {
      assert.ok(f.label && f.label.length <= 22, `${g}: ${f.label} fits a card`);
      const m = schema.knobs[f.knob || f.slot];
      assert.equal(m?.group, g, f.knob || f.slot);
      if (f.words) assert.ok(Object.keys(f.words).every((w) => m.options.includes(w)), `${f.knob}: words for choices it has`);
      if (m.type === "channels") assert.ok(f.all && f.none && f.some, f.knob);
    }
  }
});

test("a card never prints his own text, and never a key or a password", () => {
  for (const f of Object.values(schema.glance).flat().filter((x) => x.knob)) {
    if (own.has(schema.knobs[f.knob].type)) assert.ok(f.set && f.blank, `${f.knob} says only that it is there`);
    assert.doesNotMatch(f.knob, /key|secret|token|password/i);
  }
  assert.equal(said("Replies", "email_signature", { Value: "Dana Wells\n555 0100" }), "saved");
  assert.equal(said("Replies", "email_signature", { Value: "" }), "not saved");
});

test("a value is said in his words", () => {
  assert.equal(said("Sync & startup", "poll_minutes", { Value: "4" }), "every 4 min");
  assert.equal(said("Sync & startup", "poll_minutes", { Value: "1" }), "every minute");
  assert.equal(said("Sync & startup", "poll_minutes", { Value: "0" }), "off");
  assert.equal(said("Sync & startup", "disk_cap_gb", { Value: "0" }), "no cap");
  assert.equal(said("Coding agent", "git_flow", { Value: "pr" }), "draft pull request");
  assert.equal(said("Coding agent", "ci_watch", { Value: "off" }), "off");
  assert.equal(said("Agent permissions", "agents_spend_limit", { Value: "" }), "never");
  assert.equal(said("Agent permissions", "agents_spend_limit", { Value: "5" }), "over $5 a task");
  assert.equal(said("Agent permissions", "agents_spend_limit", { Value: "0" }), "always");
  assert.equal(said("Agents", "auto_sessions", { Value: "", Default: "4" }), "4", "an emptied box runs on the default");
  assert.equal(said("Display", "timezone", { Value: "America/New_York" }), "America/New York");
  assert.equal(said("Display", "timezone", { Value: "" }), "this computer's");
  assert.equal(said("Assistant", "fyi_batch", { Value: "4" }), "as many as fit", "nobody chose it: the screen does");
  assert.equal(said("Assistant", "fyi_batch", { Value: "4", UpdatedBy: "owner" }), "4 at a time");
  const all = schema.knobs.reply_channels.options.join(",");
  assert.equal(said("Replies", "reply_channels", { Value: all }), "every channel");
  assert.equal(said("Replies", "reply_channels", { Value: "email,slack" }), "2 of 8 channels");
  assert.equal(said("Replies", "reply_channels", { Value: "" }), "nowhere");
  assert.equal(said("Notifications", "hand_desktop", { Value: "1" }), "on");
});

test("which AI does a job is the server's own answer, by name", () => {
  const slots = [{ key: "triage_ai", runs: { brain: "Claude Code", model: "haiku" } }];
  assert.deepEqual(glance("Which AI does what", [], slots).map((f) => f.value), ["Claude Code", "", ""]);
  assert.equal(glance("Which AI does what", [], [{ key: "triage_ai", runs: { brain: "" } }])[0].value, "not set up", "no AI is said, never left empty");
});

test("a card has its lines before its values are read, and says nothing it was not told", () => {
  const f = glance("Agents", []);
  assert.deepEqual(f.map((x) => x.label), ["Agents at once", "Start by themselves", "Use skills"]);
  assert.ok(f.every((x) => x.value === ""));
  assert.equal(glanceWord({ label: "x" }, { type: "number" }, undefined), "");
});

test("the list draws them, reads them whenever it is what stands there, and a change made on a section comes back with its save", () => {
  const view = src("SettingsView.jsx");
  assert.match(view, /facts: glance\(g, saved, slots\)/);
  assert.doesNotMatch(view, /\} settings`/, "a count says nothing");
  assert.match(view, /if \(!listed\) return;\s+readSaved\(\);/);
  // Settings opened from its tab names no section: what is read goes by the section drawn, or every card stood empty (the review of 322)
  assert.match(view, /const listed = !!browse && section === "config" && !GROUPS\.includes\(browseState\.open\);/);
  assert.match(view, /section = sectionOr\(asked, mine\);[\s\S]*const listed =/);
  assert.match(view, /<AiDefaults [^>]*onSlots=\{onSlots\}/); assert.match(view, /onSlots=\{setSlots\}/);
  assert.match(src("AiDefaults.jsx"), /onSlots\?\.\(data\?\.slots \|\| \[\]\)/);
  assert.match(view, /onRows\?\.\(s\.data\.data \|\| \[\]\)/); assert.match(view, /onRows=\{setSaved\}/);
  assert.match(src("CanvasBrowse.jsx"), /data-tq-browse-facts=""/);
});

test("the public demo's cards are all filled in", () => {
  const demo = JSON.parse(readFileSync(new URL("../src/demoFixtures.json", import.meta.url), "utf8"));
  for (const g of Object.keys(schema.glance)) for (const f of glance(g, demo["/api/settings"].data, demo["/api/ai/defaults"].slots))
    assert.ok(f.value && f.value !== "not set up", `${g}: ${f.label}`);
  assert.match(readFileSync(new URL("../demo_fixtures.mjs", import.meta.url), "utf8"), /"\/api\/ai\/defaults"/, "the next recording keeps it");
});
