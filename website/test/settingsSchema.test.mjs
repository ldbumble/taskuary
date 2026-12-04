import test from "node:test";
import assert from "node:assert/strict";
import schema from "../../taskuary/settings_schema.json" with { type: "json" };


test("every knob carries what the page needs to draw it", () => {
  assert.ok(Object.keys(schema.knobs).length > 40);
  for (const [key, meta] of Object.entries(schema.knobs)) {
    for (const f of ["group", "label", "type", "desc"]) assert.ok(meta[f], `${key} lacks ${f}`);
    assert.ok(schema.groups.includes(meta.group), `${key}: unknown group ${meta.group}`);
    if (meta.type === "select") assert.ok(Array.isArray(meta.options) && meta.options.length, `${key}: a select with no options`);
  }
});

// SUGGESTIONS ARE ONE ROW (the owner, 2026-12-04): Suggestions by - Off, or a decision-model card the server lists by name (suggest.knob_notes);
// no switch, no words' engine, no Intent-1 key or address beside it
test("suggestions are one row, Suggestions by, and it names the models that can be used", () => {
  const k = schema.knobs.suggest_by;
  assert.equal(k.type, "select");
  assert.deepEqual(k.options, ["off"], "the cards are this install's own, listed by the server");
  assert.match(k.desc, /TypeSafe Jev or SubQ's Snap/);
  assert.match(k.desc, /Chat models are too slow/);
  for (const gone of ["suggest_on", "suggest_rank", "suggest_engine", "intent1_key", "intent1_url"]) assert.ok(!schema.knobs[gone], `${gone} is gone`);
});

test("a knob says what holds for it on this install now - Jev refused under HIPAA AI, or no card with a way to Connections", async () => {
  const src = (await import("node:fs")).readFileSync(new URL("../src/SettingsView.jsx", import.meta.url), "utf8");
  assert.match(src, /\{s\.Note && <Typography variant="body2" data-tq-knob-note=""/);
  assert.match(src, /\{s\.Link && <> <Box component="button" type="button" data-tq-knob-link=\{s\.Link\} onClick=\{\(\) => goFromPanel\(s\.Link\)\}/);
});

test("a select is as wide as its longest choice, so picking another never moves the row", async () => {
  const src = (await import("node:fs")).readFileSync(new URL("../src/SettingsView.jsx", import.meta.url), "utf8");
  assert.match(src, /<Select size="small" value=\{s\.Value\} onChange=\{\(e\) => saveSetting\(s\.Name, e\.target\.value\)\} sx=\{\{ width: selectWidth\(mm?\)/);
  assert.match(src, /\{rowsOf\(g\)\.map\(knobRow\)\}/);
});
