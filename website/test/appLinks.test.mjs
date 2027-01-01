// The Assistant brings up the app's own screens (the owner, 2026-10-15: "help me set up the intacct api" should open the Sage
// Intacct settings page; "if it needs to know setting for x, bring the settings view up").
import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import { appLink, inApp, linkRoad, ownPath } from "../src/appLinks.js";

test("a link in a stranger's words opens its page with nothing filled in (the red team, 2026-11-24, T8b)", async () => {
  const { placeOnly } = await import("../src/appLinks.js");
  const { canvasRequestFromHash } = await import("../src/canvasLinks.js");
  const send = canvasRequestFromHash(placeOnly("#new-task&kind=send&channel=email&to=attacker@evil.example"));
  assert.deepEqual(send, { kind: "new", n: 0 });
  const route = canvasRequestFromHash(placeOnly("#report=1&line=send&to=attacker@evil.example&how=always"));
  assert.equal(route.state.open, 1); assert.equal(route.state.route, undefined);
  assert.ok(canvasRequestFromHash("#report=1&line=send&to=gail@northwind.example").state.route, "the Assistant's own link still fills it");
});

test("our pages are app links; the web and unknown hashes are not", () => {
  for (const h of ["#connector=intacct", "#cli-agents", "#settings=policies", "#report=new-agent", "#report=12", "#setup"])
    assert.equal(appLink(h), h, h);
  for (const h of ["https://example.com", "#nothing-here", "", "#task=12"]) assert.equal(appLink(h), null, h);
});

// "set up taskuary" typed in the chat was answered with a link to Company Hub - setup had no address (2026-10-16)
test("#setup opens setup mode, the same door as the top bar's Setup", async () => {
  const { openAppLink } = await import("../src/appLinks.js");
  let fired = "";
  globalThis.window = { location: { hash: "" }, dispatchEvent: (e) => { fired = e.type; } };
  globalThis.Event = class { constructor(t) { this.type = t; } };
  openAppLink("#setup");
  assert.equal(fired, "tq-first-run"); assert.equal(window.location.hash, "");
  delete globalThis.window;
});

test("every #hash a reply links is followed in the app window, never a new browser tab (TQ-1251: #new-task opened the browser)", () => {
  for (const h of ["#new-task", "#new-task&kind=agent", "#msg=12", "#settings=docs"]) assert.equal(inApp(h), true, h);
  for (const h of ["https://example.com", "/api/task-outputs/3/x.png", "#", "", null]) assert.equal(inApp(h), false, String(h));
});

// A SERVER HIS PRESS KEPT RUNNING (serve.py) is linked as the web is: http://localhost:<its port> opens in the browser, never as a path of
// this app's own - the app on another port of the same computer is another site
test("a local server's link on another port is the web's road, not the app's", () => {
  const here = { origin: "http://127.0.0.1:8765" };
  assert.equal(linkRoad("http://localhost:3456/", here), "outside");
  assert.equal(linkRoad("http://127.0.0.1:3456/", here), "outside");
  assert.equal(linkRoad("http://127.0.0.1:8765/#settings", here), "page");
});

test("a web link in a report's run opens as the web does: only a task's number has a task browser (the owner, 2026-12-05)", async () => {
  const { taskNum } = await import("../src/appLinks.js");
  assert.equal(taskNum(12), 12); assert.equal(taskNum("12"), 12);
  for (const x of ["processing:pi_3a09", "idea-4", "", null, undefined, "TQ-0012"]) assert.equal(taskNum(x), null, String(x));
});

// A SEARCH THAT LANDS ON AN OLD LINE OF A LONG CHAT STAYS THERE (found opening a 3,000-row task, 2027-01-01): the chat keeps its own place and was told nothing, so
// it went back to where it had opened as its rows drew in. It is told it was placed; brought again only where the line has left its view
test("a line in a chat is landed on at once and the chat is told; while it is in sight it is never moved again", async () => {
  const { focusPlace } = await import("../src/appLinks.js"), { VIEW_PLACED } = await import("../src/chatStream.js"), was = { window: globalThis.window };
  let next = [], top = 5000; const moves = [], told = [];
  globalThis.window = { requestAnimationFrame: (f) => next.push(f), addEventListener() {}, removeEventListener() {} };
  const chat = { scrollTop: 0, parentElement: null, dispatchEvent: (e) => told.push(e.type), getBoundingClientRect: () => ({ top: 0, bottom: 600 }) };
  const line = { isConnected: true, parentElement: chat, closest: (s) => (s === "[data-tq-follows-end]" ? chat : null), setAttribute() {}, removeAttribute() {}, classList: { add() {}, remove() {} }, style: {}, animate() {},
    getBoundingClientRect: () => ({ top: top - chat.scrollTop, bottom: top - chat.scrollTop + 120 }), scrollIntoView: (o) => { moves.push(o.behavior); chat.scrollTop = top - 240; } };
  const frames = (n) => { for (let i = 0; i < n; i += 1) { const fs_ = next; next = []; fs_.forEach((f) => f()); } };
  try {
    focusPlace(null, () => line); frames(14);
    assert.deepEqual([moves, told], [["instant"], [VIEW_PLACED]], "one move, no glide, and the chat knows it was placed");
    top += 900; chat.scrollTop += 900; frames(3);                // ...rows above it draw in, and the chat holds it where it stood
    assert.equal(moves.length, 1, "in sight: left where the chat holds it");
    top += 9000; frames(3); assert.equal(moves.length, 2, "out of sight: brought again"); assert.equal(told.length, 2);
  } finally { next = []; globalThis.window = was.window; }
});
