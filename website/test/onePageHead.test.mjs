// THE PAGES BEHIND THE TABS SHARE ONE HEAD, AND THE APP ONE SEARCH (2026-12-25): each page drew its own search box, so it seemed to jump from tab to
// tab, and Skills and Reports had none (the owner: "it's a little weird. We gotta make one unified one").
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { groupsHere } from "../src/searchHits.js";

const src = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");

test("no page draws a search of its own: the one on the top line finds its things, and names its page first", () => {
  for (const f of ["SettingsView.jsx", "ConnectorsView.jsx", "HubView.jsx", "ReportsView.jsx", "CanvasBrowse.jsx"])
    assert.doesNotMatch(src(f), /BrowseSearch|data-tq-browse-search|\bsearch: </, f);
  const here = (hash) => groupsHere(hash)[0];
  assert.deepEqual([here("#settings"), here("#connector=github"), here("#hub"), here("#report=reports"), here("#report=skills"), here("#skill=month-end"), here("#task=4"), here("")],
    ["Settings", "Connections", "Hub", "Reports", "Skills", "Skills", undefined, undefined]);
});

test("a group of chips with nothing in it is not drawn, so the first chip stands on the page's edge", () =>
  assert.match(src("CanvasBrowse.jsx"), /\[true, false\]\.filter\(\(shelf\) => sections\.some\(/));
