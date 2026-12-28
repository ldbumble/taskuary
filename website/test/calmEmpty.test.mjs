// NOTHING HERE, SAID ONE WAY; ONE WARM SHADOW; SETUP IS A BUTTON (2026-12-28)
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import words from "../../taskuary/words.json" with { type: "json" };

const dir = new URL("../src/", import.meta.url), read = (f) => readFileSync(new URL(f, dir), "utf8");
const pages = readdirSync(dir).filter((f) => /\.(jsx|css|js)$/.test(f));

test("an empty page says what stands and what comes next as two lines, never run together", () => {
  // the board's columns are their own piece of work
  for (const f of pages.filter((x) => x.endsWith(".jsx") && x !== "BoardView.jsx"))
    for (const [, line] of read(f).matchAll(/<Empty>([^<{]*)<\/Empty>/g)) assert.doesNotMatch(line, / [—-] |\. \S/, `${f}: ${line.trim()}`);
  for (const f of ["TasksView.jsx", "TaskPage.jsx", "AgentWall.jsx", "AdvisorRuns.jsx", "ReportsView.jsx"]) assert.match(read(f), /<Empty title="/, f);
  assert.deepEqual(Object.keys(words.dashboard.empty), ["title", "line"]);
  assert.match(read("CanvasBrowse.jsx"), /data-tq-browse-empty=""[^>]*><Empty words=\{none\}/, "a canvas page says it the same way");
  assert.doesNotMatch(read("HubView.jsx"), /1px dashed[^\n]*p: 4/, "no box of its own round an empty Hub");
});

test("in the rail green is All done's alone", () => {
  const css = read("assistantView.css"), rule = (sel) => css.match(new RegExp(`^${sel.replaceAll(".", "\\.")} \\{([^}]*)\\}`, "m"))?.[1] || "";
  assert.doesNotMatch(rule(".tq-pile-empty b") + rule(".tq-pile-empty .mark"), /success/);
  assert.match(rule(".tq-all-done .mark, .tq-all-done b"), /--tq-success/);
});

test("no shadow is green, and the three on the page are set for light and for dark", () => {
  // BoardView's own is changed with its cards
  for (const f of pages.filter((x) => x !== "BoardView.jsx")) assert.doesNotMatch(read(f), /rgba?\((47,? ?107,? ?79|30,? ?50,? ?38)/, f);
  for (const v of ["--tq-rest", "--tq-picked", "--tq-rise"]) assert.equal(read("appTheme.css").split(`${v}:`).length, 3, v);
});

test("Setup is a real button each way it stands, one height with the search box", () => {
  const s = read("SetupWizard.jsx"), chip = s.slice(s.indexOf("const setupChip"), s.indexOf("const FORMS"));
  assert.doesNotMatch(chip, /role="button"/);
  assert.equal(chip.match(/component="button" type="button"/g).length, 3);
  assert.equal(chip.match(/\.\.\.setupChip/g).length, 3);
  assert.match(chip, /height: 32/);
});

test("an empty Hub says so under its two cards, and Back is its arrow alone on a phone", () => {
  assert.match(read("HubView.jsx"), /d && !posts\.length \? \[\{ key: "none-yet", node: <Empty /);
  assert.match(read("SetupWizard.jsx"), /&larr;<Box component="span" sx=\{\{ display: \{ xs: "none", sm: "inline" \} \}\}>\{buttonLabel\("back"\)\}/);
});
