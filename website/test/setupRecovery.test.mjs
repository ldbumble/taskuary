import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { watchLogin } from "../src/cliSetup.js";

test("an unresponsive login relay ends in a single verification", async (t) => {
  let next, checks = 0, now = 0;
  t.mock.method(Date, "now", () => now);
  const watcher = watchLogin(async () => ({ alive: true }), () => {}, () => checks++, f => { next = f; }, () => {});
  await Promise.resolve();
  now = 901000;
  await next();
  watcher.finish();
  assert.equal(checks, 1);
});

test("a delayed poll cannot undo an AI result or clear a newer poll", async () => {
  const code = readFileSync(new URL("../src/firstRunState.js", import.meta.url), "utf8")
    .replace('import api from "./api";', 'const api = { get: (_, options) => new Promise(resolve => calls.push({resolve, options})) }; export const calls = [];');
  const { calls, readFirstRun, publishFirstRun, onFirstRun } = await import("data:text/javascript," + encodeURIComponent(code));
  let seen = 0;
  const stop = onFirstRun(() => seen++);
  for (let n = 0; n < 1000; n++) {
    const old = readFirstRun();
    const result = { step: "email", n };
    publishFirstRun(result);
    const fresh = readFirstRun();
    const stale = calls.shift();
    assert.ok(stale.options.timeout > 0);
    stale.resolve({ data: { step: "ai" } });
    assert.equal(await old, result);
    assert.equal(readFirstRun(), fresh);
    calls.shift().resolve({ data: result });
    assert.equal(await fresh, result);
  }
  stop();
  assert.equal(seen, 2000);
});
