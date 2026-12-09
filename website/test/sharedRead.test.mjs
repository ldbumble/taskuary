import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { sharedRead } from "../src/sharedRead.js";

const held = () => { const asks = []; return { asks, get: () => new Promise((ok, no) => asks.push({ ok, no })) }; };
const beat = () => new Promise((r) => setTimeout(r, 0));

test("views mounting before the first answer share one read, and each hears it", async () => {
  const { asks, get } = held(), r = sharedRead(get, 60000), a = [], b = [], c = [];
  r.hear((v) => a.push(v)); r.hear((v) => b.push(v)); r.hear((v) => c.push(v));       // ...a load's first frame: three views, no answer yet
  assert.equal(asks.length, 1);
  asks[0].ok("agents"); await beat();
  assert.deepEqual([a, b, c], [["agents"], ["agents"], ["agents"]]);
  r.hear(() => {});                                                                    // ...a view opened after: what is known is young
  assert.equal(asks.length, 1); assert.equal(r.last(), "agents");
});

test("a change asked mid-read is the read after it, once", async () => {
  const { asks, get } = held(), r = sharedRead(get, 60000), got = [];
  r.hear((v) => got.push(v));
  r.read(); r.read();                                                                  // ...a setting moved twice while the first read was out
  assert.equal(asks.length, 1);
  asks[0].ok("before"); await beat();
  assert.equal(asks.length, 2);
  asks[1].ok("after"); await beat();
  assert.deepEqual(got, ["before", "after"]); assert.equal(asks.length, 2);
});

test("a read that failed is asked again by the next view", async () => {
  const { asks, get } = held(), r = sharedRead(get, 60000);
  r.hear(() => {}); asks[0].no(new Error("down")); await beat();
  r.hear(() => {});
  assert.equal(asks.length, 2);
});

test("an aged answer is read again by the next view", async () => {
  const { asks, get } = held(), r = sharedRead(get, -1);
  r.hear(() => {}); asks[0].ok(1); await beat();
  r.hear(() => {});
  assert.equal(asks.length, 2);
});

test("every view's agents come from that one read", () => {
  const src = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");
  assert.equal(src("ui.jsx").match(/api\.get\("\/api\/agents"\)/g).length, 1);
  assert.match(src("ui.jsx"), /sharedRead\(/);
  assert.doesNotMatch(src("SettingsView.jsx"), /\/api\/agents/);
});
