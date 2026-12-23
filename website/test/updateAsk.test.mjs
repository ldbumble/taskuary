// THE START'S UPDATE POPUP (the owner, 2026-12-22): asked where this install is behind and a press can update it, once a start, again for a newer release
import test from "node:test";
import assert from "node:assert/strict";
import { askOf, canUpdate } from "../src/appQuit.js";

const BEHIND = { current: "0.5.0.60", latest: "0.5.0.67", newer: true, how: "setup", error: null }, AT = "2026-12-22 09:00:00";

test("it asks only where there is something newer and a press can fetch it", () => {
  for (const how of ["setup", "exe", "pip"]) assert.ok(askOf({ ...BEHIND, how }, AT), how);
  for (const no of [null, { ...BEHIND, newer: false }, { ...BEHIND, error: "offline" }, { ...BEHIND, how: "source" }]) { assert.equal(askOf(no, AT), ""); assert.equal(canUpdate(no), false); }
  assert.equal(askOf(BEHIND, ""), "", "never before the start it belongs to is known");
});

test("put away it stays away for this start, and comes back at the next one or for a newer release", () => {
  const put = askOf(BEHIND, AT);
  assert.equal(askOf({ ...BEHIND }, AT), put, "a reload, a second window");
  assert.notEqual(askOf(BEHIND, "2026-12-23 09:00:00"), put, "the next start");
  assert.notEqual(askOf({ ...BEHIND, latest: "0.5.0.68" }, AT), put, "a newer release");
});
