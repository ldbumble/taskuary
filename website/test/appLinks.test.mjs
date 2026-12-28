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
