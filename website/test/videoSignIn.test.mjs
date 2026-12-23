import test from "node:test";
import assert from "node:assert/strict";

import { connectTool, SIGN_LABEL, signState, toolGuide } from "../src/videoSignIn.js";
import { CATALOGUE } from "../src/connectorCatalog.js";

test("each tool card has setup steps matching its access method", () => {
  for (const card of CATALOGUE.filter(c => c.mcp || c.type === "video_use")) {
    const steps = toolGuide(card);
    assert.ok(steps.length >= 3 && steps.every(s => s && !s.includes("undefined")), card.type);
    assert.match(steps.join(" "), card.mcp?.header ? /personal token/ : card.mcp ? /Connect/ : /Install/);
    if (card.type === "dropbox") assert.match(steps.join(" "), /Taskuary agents cannot/);
  }
});

test("one Connect registers, then requests only missing sign-ins", async () => {
  const calls = [], setup = { url, ready: true, clis: { codex: cli(true) } };
  const api = { post: async path => {
    calls.push(path);
    return { data: path.endsWith("/sign-in") ? { clis: { codex: cli(true, false, true) } } : setup };
  } };
  assert.equal(signState(await connectTool(api, 7, { url }, "")), "signing");
  assert.deepEqual(calls, ["/api/connectors/7/tool", "/api/connectors/7/tool/sign-in"]);
  calls.length = 0;
  setup.clis.codex = cli(true, true);
  await connectTool(api, 7, { url }, "");
  assert.deepEqual(calls, ["/api/connectors/7/tool"]);
});

test("token setup saves the selected account before registering and never opens OAuth", async () => {
  const calls = [];
  const api = { post: async (path, body) => { calls.push([path, body]); return { data: { url, token: true } }; } };
  await connectTool(api, 13, { token: true }, " sample ");
  assert.deepEqual(calls, [["/api/connectors", { ConnectorId: 13, Secret: "sample" }], ["/api/connectors/13/tool", undefined]]);
});

// a video tool card's Sign in (videotools.sign_in): one press, then "Signed in" once every CLI that has the server says so
const url = "https://mcp.vendor.example/mcp", cli = (added, signed_in = false, signing_in = false) => ({ here: true, added, signed_in, signing_in });

test("the button follows what each CLI that has the server says", () => {
  assert.equal(signState({ url, clis: { claude: cli(false), codex: cli(false) } }), "");           // nothing added: no button
  assert.equal(signState({ url, clis: { claude: cli(true), codex: cli(false) } }), "out");
  assert.equal(signState({ url, clis: { claude: cli(true, false, true), codex: cli(true, true) } }), "signing");
  assert.equal(signState({ url, clis: { claude: cli(true, true), codex: cli(false) } }), "in");
  assert.equal(signState({ skill: { name: "video-use" } }), "");                                     // a skill alone signs in nowhere
  assert.equal(signState({ url, demo: true }), "demo");
  assert.deepEqual([SIGN_LABEL.out, SIGN_LABEL.in], ["Sign in", "Signed in"]);
});

test("Taskuary's own sign-in, which every agent reaches the server by, lights Sign in until it is in too", () => {
  assert.equal(signState({ url, clis: { claude: cli(true, true) }, held: cli(true) }), "out");      // his CLI is in, the agents' is not
  assert.equal(signState({ url, clis: {}, held: cli(true) }), "out");                               // no CLI of his needed for it
  assert.equal(signState({ url, clis: { claude: cli(true, true) }, held: cli(true, false, true) }), "signing");
  assert.equal(signState({ url, clis: { claude: cli(true, true) }, held: cli(true, true) }), "in");
});
