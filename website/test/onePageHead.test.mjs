// THE PAGES BEHIND THE TABS SHARE ONE HEAD (2026-12-25): each drew its own search box and Settings' chips stood 8px off its edge, so the page
// seemed to jump from tab to tab.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const src = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");

test("Settings, Connections and Hub search with the one box", () => {
  for (const f of ["SettingsView.jsx", "ConnectorsView.jsx", "HubView.jsx"]) {
    assert.match(src(f), /search: (about \? null : )?<BrowseSearch name="Search \w+"/, f);
    assert.doesNotMatch(src(f), /data-tq-browse-search/, `${f}: no box of its own`);
  }
  assert.equal(src("BrowseSearch.jsx").match(/data-tq-browse-search=""/g)?.length, 1);
});

test("a group of chips with nothing in it is not drawn, so the first chip stands on the page's edge", () =>
  assert.match(src("CanvasBrowse.jsx"), /\[true, false\]\.filter\(\(shelf\) => sections\.some\(/));
