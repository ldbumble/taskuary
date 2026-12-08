import test from "node:test";
import assert from "node:assert/strict";

import { SIGN_LABEL, signState } from "../src/videoSignIn.js";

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
