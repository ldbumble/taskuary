import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import test from "node:test";
import assert from "node:assert/strict";

const src = (f) => readFileSync(fileURLToPath(new URL(`../src/${f}`, import.meta.url)), "utf8");

// The canvas redesign's sidebar (docs/superpowers/specs/2026-09-29-assistant-canvas-redesign-design.md):
// buttons on top, then the filter taking the whole row (the Work | Timeline selector it sat beside is gone, the owner
// 2026-10-15: "replace it with the filter being a little larger"), then the counts line.
test("the sidebar's buttons are New, Reports, Connections, Hub, Settings, in that order", async () => {
  const { SIDE_NAV } = await import("../src/sideNav.js");
  assert.deepEqual(SIDE_NAV.map((n) => n.key), ["new", "reports", "connections", "hub", "settings"]);
  assert.ok(!SIDE_NAV.some((n) => n.key === "about"), "About you is the avatar in the top bar's corner (2026-11-06)");
  for (const n of SIDE_NAV) assert.ok(n.label && n.hint, n.key);
});

