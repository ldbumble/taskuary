// EVERYTHING AT WORK BREATHES THE SAME (2026-12-25): dots blinked on and off or pulsed at four paces, and three different movements shared the
// name tqPulse, so the last one on the page moved them all. One slow fade, still for anyone who asked for less motion.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";

const src = new URL("../src/", import.meta.url);
const files = readdirSync(src).filter((f) => /\.(jsx|css)$/.test(f)).map((f) => [f, readFileSync(new URL(f, src), "utf8")]);

test("a movement's name stands for one movement across the app", () => {
  const seen = new Map();
  for (const [f, text] of files) for (const [, name] of text.matchAll(/@keyframes ([\w-]+)/g)) {
    assert.ok(!seen.has(name), `${name} is drawn in ${seen.get(name)} and again in ${f}`);
    seen.set(name, f);
  }
  assert.ok(seen.has("tq-breathe"));
});

test("nothing blinks hard on and off", () => {
  for (const [f, text] of files) assert.doesNotMatch(text, /animation[^;}\n]*step-end infinite/, f);
});

test("the breath stops for prefers-reduced-motion", () => {
  assert.match(files.find(([f]) => f === "theme.jsx")[1], /export const breathe = \{ animation: "tq-breathe [^}]*prefers-reduced-motion: reduce\)": \{ animation: "none" \} \}/);
  assert.match(files.find(([f]) => f === "agentStepRows.css")[1], /prefers-reduced-motion: reduce\) \{ \.tq-aui-tool-running \.tq-aui-tool-dot \{ animation: none; \} \}/);
});

test("the feed's Sync icon uses the shared motion while fetching", () => {
  const feed = files.find(([f]) => f === "FeedView.jsx")[1];
  const icon = feed.match(/<SyncIcon data-tq-sync-icon[\s\S]*?\/>/)?.[0] || "";
  assert.match(icon, /\? breathe : \{\}/);
  assert.doesNotMatch(feed, /tqSyncSpin/);
});
