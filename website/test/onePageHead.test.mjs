// THE PAGES BEHIND THE TABS SHARE ONE HEAD (2026-12-25): each drew its own search box and Settings' chips stood 8px off its edge, so the page
// seemed to jump from tab to tab.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { groupsHere } from "../src/searchHits.js";

const src = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");

test("Settings, Connections, Hub and Reports search with the one box", () => {
  for (const f of ["SettingsView.jsx", "ConnectorsView.jsx", "HubView.jsx", "ReportsView.jsx"]) {
    assert.match(src(f), /search: (about \? null : )?<BrowseSearch name=("Search \w+"|\{section === "skills")/, f);
    assert.doesNotMatch(src(f), /data-tq-browse-search/, `${f}: no box of its own`);
  }
  assert.equal(src("BrowseSearch.jsx").match(/data-tq-browse-search=""/g)?.length, 1);
});

test("a group of chips with nothing in it is not drawn, so the first chip stands on the page's edge", () =>
  assert.match(src("CanvasBrowse.jsx"), /\[true, false\]\.filter\(\(shelf\) => visibleSections\.some\(/));

test("the search for everything knows the page under it, and offers what that page is made of first", () => {
  const here = (hash) => groupsHere(hash)[0];
  assert.deepEqual([here("#settings"), here("#connector=github"), here("#hub"), here("#report=reports"), here("#report=skills"), here("#skill=month-end"), here("#task=4"), here("")],
    ["Settings", "Connections", "Hub", "Reports", "Skills", "Skills", undefined, undefined]);
});
