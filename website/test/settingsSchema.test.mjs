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

// SETTINGS > ASSISTANT (recordings/intent-box/NOTES.md): the suggestions switch, its engine, then Intent-1's key and address - together, in
// that order, and the key and address only while Intent-1 is the engine. A knob's `under` places it after another; `when` shows it only at a value
test("a knob under another sits right after it, and one shown only at a value is drawn only then", async () => {
  const { knobRows } = await import("../src/settingsMap.js");
  const meta = (n) => schema.knobs[n] || {};
  const rows = (engine) => Object.keys(schema.knobs).filter((n) => schema.knobs[n].group === schema.knobs.suggest_on.group).sort()       // the server lists them by name
    .map((Name) => ({ Name, Value: Name === "suggest_engine" ? engine : "" }));
  const names = (engine, asked) => knobRows(rows(engine), meta, asked).map((r) => r.Name);
  const own = names("own"), i1 = names("intent1");
  assert.deepEqual(i1.slice(i1.indexOf("suggest_on"), i1.indexOf("suggest_on") + 4), ["suggest_on", "suggest_engine", "intent1_key", "intent1_url"]);
  assert.deepEqual(own.slice(own.indexOf("suggest_on"), own.indexOf("suggest_on") + 2), ["suggest_on", "suggest_engine"]);
  assert.ok(!own.includes("intent1_key") && !own.includes("intent1_url"), "own AI: no Intent-1 fields");
  assert.ok(names("own", "intent1_key").includes("intent1_key"), "...unless a link asked for that knob");
  for (const [k, m] of Object.entries(schema.knobs)) if (m.under) assert.ok(schema.knobs[m.under], `${k}: under an unknown knob ${m.under}`);
  // ...and what ranks the list stands with them: Ranked by (TypeSafe Jev, or none), under the switch
  assert.ok(own.indexOf("suggest_rank") > own.indexOf("suggest_on") && own.indexOf("suggest_rank") - own.indexOf("suggest_on") <= 2);
  assert.deepEqual(schema.knobs.suggest_rank.options, ["decision", "none"]);
  assert.deepEqual(schema.knobs.suggest_engine.options, ["none", "own", "intent1"], "words only from an engine he picks");
});

test("a knob says what holds for it on this install now - Jev refused under HIPAA AI, or no card - and that choice is not offered", async () => {
  const src = (await import("node:fs")).readFileSync(new URL("../src/SettingsView.jsx", import.meta.url), "utf8");
  assert.match(src, /\{s\.Note && <Typography variant="body2" data-tq-knob-note=""/);
  assert.match(src, /disabled=\{\(s\.Unavailable \|\| \[\]\)\.includes\(o\) && o !== s\.Value\}/);
});

test("a select is as wide as its longest choice, so picking another never moves the row", async () => {
  const src = (await import("node:fs")).readFileSync(new URL("../src/SettingsView.jsx", import.meta.url), "utf8");
  assert.match(src, /<Select size="small" value=\{s\.Value\} onChange=\{\(e\) => saveSetting\(s\.Name, e\.target\.value\)\} sx=\{\{ width: selectWidth\(mm?\)/);
  assert.match(src, /\{knobRows\(rowsOf\(g\), meta, only\?\.knob\)\.map\(knobRow\)\}/);
});
