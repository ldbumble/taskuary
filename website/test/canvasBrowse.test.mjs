import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import test from "node:test";
import assert from "node:assert/strict";

const src = (f) => readFileSync(fileURLToPath(new URL(`../src/${f}`, import.meta.url)), "utf8");

// THE DESIGN WALK (2026-11-20): About you, Settings and Connections opened on their chips over a blank page, and an open connection card sat
// under all 21 chips. A page opens on its first section; a card open collapses the picker to its lit chip, which is the list again.
test("a page opens on its first section", async () => {
  const { sectionOr } = await import("../src/browseSection.js");
  assert.equal(sectionOr(null, ["config", "policies"]), "config");
  assert.equal(sectionOr("policies", ["config", "policies"]), "policies");
  assert.equal(sectionOr("gone", ["config"]), "config");
});
