// Setting a coding CLI up from inside Taskuary: the button is drawn only where there is a road,
// what opens is the CLI running its own onboarding, and the pane is the session the Board shows.
import test from "node:test";
import assert from "node:assert/strict";
import { canSetup, setupTitle, watchLogin } from "../src/cliSetup.js";

test("the button is drawn only for an installed CLI Taskuary knows how to set up", () => {
  assert.equal(canSetup({ installed: true, setup: "claude" }), true);
  assert.equal(canSetup({ installed: false, setup: "claude" }), false);   // install it first
  assert.equal(canSetup({ installed: true, setup: "" }), false);          // aider: an API key, no walk
  assert.equal(canSetup(null), false);
});

test("the title says what will happen, and names the CLI", () => {
  assert.match(setupTitle({ label: "Claude Code", setup: "claude" }), /Claude Code/);
});

// The three tests that used to live here ("installing a CLI opens its setup instead of testing a
// CLI that has never been run", "the test after a sign-in saves the absolute path, not the bare
// name", "a passing test moves the wizard on, and leaves Done to the owner") checked CliPicker's
// install/sign-in/test sequence *inside SetupWizard.jsx*. The onboarding-walk rewrite deleted that
// duplicate from the panel on purpose (Task 8: "point instead of pretend") - the AI CLI agents
// page (AgentsPanel.jsx) is the only place that sequence runs now, and "the agents page offers it
// on a row Taskuary can set up" below already covers it.



function fixture(read) {
  const updates = [], verified = [];
  const w = watchLogin(read, x => updates.push(x), () => verified.push(true), () => 0, () => {});
  return { w, updates, verified };
}
const settle = () => new Promise(resolve => setImmediate(resolve));

test("a socket close while login is alive does not verify, exit plus focus verifies once", async () => {
  let alive = true;
  const { w, updates, verified } = fixture(async () => ({ alive }));
  await settle();
  await w.poll();
  assert.equal(updates.length, 2);
  assert.equal(verified.length, 0);
  alive = false;
  await Promise.all([w.poll(), w.poll()]);
  w.finish();
  assert.equal(verified.length, 1);
});

test("status success can precede terminal exit and a missing session gets the real setup check", async () => {
  for (const read of [async () => ({ alive: true, ready: true }), async () => { throw { response: { status: 404 } }; }]) {
    const { verified } = fixture(read);
    await settle();
    assert.equal(verified.length, 1);
  }
});

test("cancel and manual verification ignore late replies, including after a switch of AI", async () => {
  for (const manual of [true, false]) {
    let resolve;
    const { w, verified } = fixture(() => new Promise(r => { resolve = r; }));
    if (manual) w.finish();
    w.stop();
    resolve({ alive: false });
    await settle();
    assert.equal(verified.length, Number(manual));
  }
});

test("temporary disconnect is shown then recovers without a second sign-in", async () => {
  let n = 0;
  const { w, updates, verified } = fixture(async () => {
    if (++n <= 3) throw new Error("offline");
    return { alive: false };
  });
  await settle();
  await w.poll();
  await w.poll();
  assert.deepEqual(updates, [{ lost: true }]);
  await w.poll();
  assert.equal(verified.length, 1);
});
