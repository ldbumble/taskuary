// THE VIEW ON SCREEN: which root is the page he is looking at (pageView.js), so an agent's button lights there.
import assert from "node:assert/strict";
import test from "node:test";
import { currentRoot } from "../src/pageView.js";

// A DIALOG OVER THE PAGE IS THE PAGE (the owner, 2026-11-02): Search everything, the Hub's Write one and the bell's list sit in a portal
// over a wider page - the widest root in sight was "the page", so the Assistant read the Hub beneath while the owner looked at the dialog
test("a dialog open over the page is the view, the one opened last on top; with none, the root most in sight", () => {
  const el = (name, size, modal = false) => ({ name, parentElement: { closest: () => null }, getClientRects: () => [1],
    closest: (sel) => (modal && sel === ".MuiModal-root" ? {} : null), getBoundingClientRect: () => ({ top: 0, left: 0, bottom: size, right: size }) });
  const was = { document: globalThis.document, window: globalThis.window, getComputedStyle: globalThis.getComputedStyle };
  let roots = [];
  Object.assign(globalThis, { document: { querySelectorAll: () => roots }, window: { innerHeight: 1000, innerWidth: 1000 },
    getComputedStyle: () => ({ visibility: "visible" }) });
  try {
    const hub = el("hub", 900), write = el("hub_write", 400, true), search = el("search", 500, true);
    roots = [hub]; assert.equal(currentRoot().name, "hub");
    roots = [hub, write]; assert.equal(currentRoot().name, "hub_write", "the smaller dialog wins over the wider page beneath");
    roots = [hub, write, search]; assert.equal(currentRoot().name, "search", "the dialog opened last is on top");
  } finally { Object.assign(globalThis, was); }
});

