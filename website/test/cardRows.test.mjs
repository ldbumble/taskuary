// THE NOTE AT A CARD'S TOP AND THE JOBS ON AN AI CARD (the owner, 2026-12-31: "timed out, or you want to update the permissions, all this has to be clean", "it's an AI card,
// it's a voice card, you have to be able to choose"): what is said comes from the server's kind, and each kind has the one press that fixes it.
import test from "node:test";
import assert from "node:assert/strict";
import { fixOf, headState, troubleOf, turnsOnAfterCheck } from "../src/cardTrouble.js";
import { jobsFor, jobsValue } from "../src/cardJobs.js";
import { fieldWords } from "../src/fieldWords.js";

const on = { Active: 1, HasSecret: true, LastSyncAt: "2026-12-31 09:00", State: { state: "connected" } };

test("each kind of trouble has the press that fixes it: try again where nothing is his to change, the sign-in where it is", () => {
  for (const kind of ["timeout", "slow", "service", "dropped", "offline", "other"]) assert.equal(fixOf({ kind }).does, "test", kind);
  for (const kind of ["signin", "key", "access", "address", "refused", "model"]) assert.equal(fixOf({ kind }).does, "signin", kind);
  assert.equal(fixOf({ kind: "access" }, true).label, "Update permissions");
  assert.equal(fixOf({ kind: "access" }).label, "Update the key");
  assert.equal(fixOf({ kind: "signin" }, true).label, "Sign in again");
  assert.equal(fixOf(null), null);
});

test("a connected card says nothing; a missing Microsoft permission and a model not picked are said as any other trouble", () => {
  assert.equal(troubleOf(on), null);
  assert.deepEqual(troubleOf({ ...on, Trouble: { kind: "timeout", title: "Timed out", line: "x" } }).kind, "timeout");
  const t = troubleOf(on, { needs: ["Mail.Send"] });
  assert.equal(t.kind, "access"); assert.match(t.line, /Mail\.Send/);
  assert.equal(troubleOf({ ...on }, { noModel: true }).kind, "model");
  assert.equal(troubleOf({ HasSecret: false }, { noModel: true }), null);       // no key yet: the key is the next thing, not its model
});

test("the old key's refusal is not said of a new key, and other trouble still is", () => {
  const bad = { ...on, Trouble: { kind: "key", title: "Key wasn't accepted", line: "x" } };
  assert.equal(troubleOf(bad).kind, "key"); assert.equal(troubleOf(bad, { newKey: true }), null);
  assert.equal(troubleOf({ ...on, Trouble: { kind: "address" } }, { newKey: true }).kind, "address");
});

test("the head says the state in words", () => {
  assert.equal(headState(on, "4m ago"), "Connected · checked 4m ago");
  assert.equal(headState({ ...on, State: { state: "failing" } }), "On, but not answering");
  assert.equal(headState({ State: { state: "off" } }), "Not connected yet");
  assert.equal(headState({ ...on, Active: 0, State: { state: "off" } }), "Off");
});

test("retrying a failed check on an off card preserves its switch", () => {
  const off = { ...on, Active: false, LastError: "timed out", State: { state: "off" } };
  assert.equal(headState(off), "Off");
  assert.equal(turnsOnAfterCheck(off), false);
  assert.equal(turnsOnAfterCheck({ Active: false, LastError: "timed out" }), true);
  assert.equal(turnsOnAfterCheck({ Active: false }, true), false);
  assert.equal(turnsOnAfterCheck(on), false);
  assert.equal(turnsOnAfterCheck(off, true, true), true, "setup has no switch: its Connect turns the card on");
  assert.equal(turnsOnAfterCheck(on, true, true), false);
});

test("an AI card is offered each job Settings hands out, and says who does it now", () => {
  const st = { slots: [{ key: "triage_ai", label: "Sorting new mail", value: "connector:7" }, { key: "default_brain", label: "Coding agent", value: "cli:claude", runs: { brain: "Claude Code" } },
    { key: "judge_ai", label: "Where reports go", value: "" }], agent_options: [{ value: "cli:claude" }] };
  assert.deepEqual(jobsFor(st, { ConnectorId: 7 }).map((j) => [j.key, j.mine]), [["triage_ai", true], ["judge_ai", false]]);       // coding: only where the list has it
  st.agent_options.push({ value: "connector:7" });
  assert.equal(jobsFor(st, { ConnectorId: 7 }).find((j) => j.key === "default_brain").now, "Claude Code");
  assert.deepEqual(jobsFor(st, { ConnectorId: 9 }, true).map((j) => j.key), ["judge_ai"]);                  // a model that only decides
  assert.equal(jobsValue({ PickedFor: [] }), "Nothing yet");
  assert.equal(jobsValue({ PickedFor: ["sorting", "task agents"] }), "Sorting, task agents");
});

test("a box's name fits the box: what explains it is said under it", () => {
  assert.deepEqual(fieldWords("API key", "Kept here."), { label: "API key", help: "Kept here." });
  assert.deepEqual(fieldWords("Slack bot token (a code that starts with xoxb-)"), { label: "Slack bot token", help: "A code that starts with xoxb-." });
  assert.equal(fieldWords("app client id (developer.paypal.com → Apps & Credentials)").help, "developer.paypal.com → Apps & Credentials.");
  assert.equal(fieldWords("refresh token (write-only) — Connect fills it in; it rotates on every use").label, "Refresh token");
  assert.equal(fieldWords("base_url").label, "Base URL");
  assert.equal(fieldWords("company (realm) id — filled in by Connect, once").label, "Company (realm) id");
  assert.equal(fieldWords("site URL (https://yourteam.atlassian.example)").help, "https://yourteam.atlassian.example.");
});

test("a box's name that explains itself is a name and a line under it, brackets and all", () => {
  assert.deepEqual(fieldWords("API key (optional \u2014 a local server rarely needs one)"), { label: "API key (optional)", help: "A local server rarely needs one." });
  assert.deepEqual(fieldWords("secret access key (write-only; blank = this computer's AWS sign-in)", "Kept here."), { label: "Secret access key", help: "Blank = this computer's AWS sign-in. Kept here." });
});
