import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { GUIDE_KEYS, stepParts, unbound } from "../src/guideValues.js";
import { READ_META } from "../src/apiReads.js";
import { WAITING_META } from "../src/waitingMeta.js";

// every guide the Connections page draws: ConnectorsView's own cards (its `howto` / `agent` arrays, read as the literals they are),
// the API-read rows, the waiting sources and the catalogue's presets
const src = fs.readFileSync(path.join(process.cwd(), "src", "ConnectorsView.jsx"), "utf8");
const arrays = (text) => {
  const out = [];
  for (const m of text.matchAll(/\b(howto|agent): \[/g)) {
    let i = m.index + m[0].length - 1, depth = 0, q = null;
    for (let j = i; j < text.length; j++) {
      const ch = text[j];
      if (q) { if (ch === "\\") j++; else if (ch === q) q = null; continue; }
      if (ch === '"' || ch === "'" || ch === "`") q = ch;
      else if (ch === "[") depth++;
      else if (ch === "]" && --depth === 0) { out.push([m[1], text.slice(i, j + 1), text.slice(0, m.index).split("\n").length]); break; }
    }
  }
  return out;
};
const viewSteps = arrays(src).flatMap(([kind, a, line]) => {
  let v; try { v = Function(`"use strict"; return (${a});`)(); } catch { return []; }   // a computed one (a spread, a call) is read where it is built
  return v.filter((s) => typeof s === "string").map((s) => ({ where: `ConnectorsView.jsx:${line} ${kind}`, s }));
});
const cat = JSON.parse(fs.readFileSync(path.join(process.cwd(), "..", "taskuary", "connectorcatalog.json"), "utf8"));
const metaSteps = (m, name) => Object.entries(m).flatMap(([t, c]) => [...(c.howto || []), ...(c.agent || [])].map((s) => ({ where: `${name} ${t}`, s })));
const ALL = [...viewSteps, ...metaSteps(READ_META, "apiReads"), ...metaSteps(WAITING_META, "waitingMeta"),
  ...cat.cards.flatMap((c) => (c.preset?.howto || []).map((s) => ({ where: `catalogue ${c.type}`, s })))];

test("the guides were all read - the scan is not passing over nothing", () => {
  assert.ok(viewSteps.length > 400, `only ${viewSteps.length} steps read from ConnectorsView`);
  assert.ok(ALL.some((o) => /linkedin/i.test(o.s)));
});

// the owner, 2026-12-01: "It says use this host exactly but does not say what host" - a step that points at a value carries it
test("a guide step that points at a value carries that value, bound to what the sign-in uses", () => {
  const bad = ALL.filter((o) => unbound(o.s)).map((o) => `${o.where}: ${o.s.slice(0, 140)}`);
  assert.deepEqual(bad, []);
});

test("a step names only values the server fills, and draws each as its value", () => {
  for (const { where, s } of ALL) for (const m of s.matchAll(/\{(\w+)\}/g))
    if (/^(redirect|ms_|scope|push|callback|host|webhook)/.test(m[1])) assert.ok(GUIDE_KEYS.includes(m[1]), `${where}: {${m[1]}} is not a value the server fills`);
  const li = ALL.filter((o) => /howto/.test(o.where) && /Authorized redirect URLs/.test(o.s));
  assert.equal(li.length, 1);
  assert.deepEqual(stepParts(li[0].s, { redirect_uri: "http://localhost:7787/api/linkedin/callback" }).filter((p) => typeof p === "object"),
    [{ key: "redirect_uri", value: "http://localhost:7787/api/linkedin/callback" }]);
});

test("a step's words and values come apart in order, and an unknown {word} stays words", () => {
  assert.deepEqual(stepParts("Add {redirect_uri} then POST {base}/x", { redirect_uri: "http://h/cb" }),
    ["Add ", { key: "redirect_uri", value: "http://h/cb" }, " then POST {base}/x"]);
  assert.deepEqual(stepParts("{push_path}"), [{ key: "push_path", value: "" }]);
  assert.ok(unbound("On the Auth tab, add the redirect URL shown here EXACTLY"));
  assert.ok(!unbound("Create a script app (any redirect URL)"));
});
