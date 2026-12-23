import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { FIRST_DAYS, afterFetch, backChoices, broughtLine, syncFace, syncLine, syncRowStatus, syncStatusDelay } from "../src/syncTiming.js";

test("a refused Sync survives idle refreshes until a newer full fetch restores the receipt", () => {
  let result = { syncErr: "Refused" };
  for (const at of [10, 10, null, 9, 10]) {
    result = afterFetch(result, at);
    assert.equal(syncRowStatus(result).label, "Sync failed");
  }
  result = afterFetch(result, 11);
  assert.equal(syncRowStatus({ ...result, brought: { n: 2 } }).label, "brought in 2");
  assert.equal(syncRowStatus(afterFetch(result, 11)).label, syncRowStatus({}).label);
  const initial = afterFetch({}, null);
  assert.equal(afterFetch({ ...initial, syncErr: "Refused" }, 1).syncErr, "");
});

test("the rail keeps progress short and preserves the full sync detail", () => {
  const run = { busy: true, phase: "fetching", back: 72 };
  assert.equal(syncRowStatus(run).label, "Last 3 days");
  const progress = syncRowStatus({ ...run, landed: 37 });
  assert.equal(progress.label, "bringing in 37…");
  assert.match(progress.detail, /3 days/);
  assert.equal(syncRowStatus({ brought: { n: 37, hours: 72 } }).label, "brought in 37");
});

test("the rail keeps errors inline and preserves simultaneous causes", () => {
  assert.equal(syncRowStatus({ busy: true, syncErr: "Refused" }).label, "Sync failed");
  const retry = syncRowStatus({ busy: true, syncErr: "Refused", feedErr: "Timed out" });
  assert.equal(retry.label, "Feed error · Retry");
  assert.match(retry.detail, /Timed out.*Refused/);
});

test("an idle page never reads the sync status by the clock: the socket says when a sync starts and ends", () => {
  assert.equal(syncStatusDelay({ nextAt: 600_000, now: 0 }), null);
  assert.equal(syncStatusDelay({ nextAt: 20_000, now: 0 }), null);
  assert.equal(syncStatusDelay({ nextAt: 10_000, now: 20_000 }), null);
});

test("an observed running sync is followed every two seconds", () => {
  assert.equal(syncStatusDelay({ running: true, nextAt: 600_000, now: 0 }), 2000);
});

test("the sync clock reads the same on the Timeline and in the pipe", () => {
  const at = new Date(2026, 8, 3, 10, 42);
  const face = { every: 10, lastAt: at, nextIn: 271 };
  assert.equal(syncFace(face), "synced 10:42 AM · next in 4:31");
  assert.equal(syncFace({ ...face, terse: true }), "synced 10:42 AM");
  assert.equal(syncFace({ ...face, nextIn: 0 }), "synced 10:42 AM · next sync due now");
});

test("a running sync and a disabled one say so in both faces", () => {
  assert.equal(syncFace({ busy: true, what: "reading Outlook" }), "reading Outlook");
  assert.equal(syncFace({ busy: true, what: "reading Outlook", terse: true }), "syncing…");
  assert.equal(syncFace({ every: 0 }), "background sync off");
  assert.equal(syncFace({ every: 0, terse: true }), "sync off");
});

test("no poll yet never invents a time", () => {
  assert.equal(syncFace({ every: 10, lastAt: null, nextIn: null }), "synced —");
});

test("a first sync says how far back it goes and what it brings in, then what it brought (the owner, 2026-11-10)", () => {
  const run = { busy: true, phase: "fetching", what: "syncing · reading outlook" };
  assert.equal(syncLine({ ...run, back: 72 }), "going back 3 days…");                                     // starting
  assert.equal(syncLine({ ...run, back: 72, landed: 37 }), "going back 3 days · bringing in 37…");       // N so far
  assert.equal(syncLine({ ...run, phase: "triaging", what: "syncing · processing messages · 4 left", back: 72, landed: 212 }),
    "brought in 212 · processing messages · 4 left");                                                     // judging what came
  assert.equal(syncLine({ brought: { n: 212, hours: 72 } }), "brought in 212 from the last 3 days");     // done, for a moment
  assert.equal(syncLine({ brought: { n: 5, hours: 24 } }), "brought in 5 from the last day");
});

test("an ordinary sync says a count only when it has one, and nothing of its own otherwise", () => {
  const run = { busy: true, phase: "fetching", what: "syncing · reading outlook" };
  assert.equal(syncLine(run), "");                                       // the clock's own words stand
  assert.equal(syncLine({ ...run, landed: 3 }), "bringing in 3…");
  assert.equal(syncLine({ ...run, phase: "checking", what: "syncing" }), "");
  assert.equal(syncLine({ brought: { n: 3, hours: 0 } }), "brought in 3");
  assert.equal(syncLine({}), "");
  assert.equal(broughtLine(0, 0), "");
});

