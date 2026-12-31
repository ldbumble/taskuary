// THE REPLAY (the owner, 2026-12-25: "it also hides all the anything secret in there"): a finished task as a film made to be seen by strangers.
// Nothing of the task's own words may reach it - pinned here with a chat whose every string is poison - and its numbers must be true.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { canReplay, filmFacts, headlineOf, HEADLINE_N, lasted, replayFacts } from "../src/replayFacts.js";
import { ICONS, STEP } from "../src/replayKinds.js";
import { FPS, filmOf, frameAt, posterAt } from "../src/replayFilm.js";
import { codecFor, ivf } from "../src/replayVideo.js";

const T0 = 1790000000;
// ...as the server hands a finished turn over (chatlog.detailed): its steps with no time of their own, how long it ran in `ran`
const tool = (id, name, args, more = {}) => ({ k: "tool", id, name, args, text: Object.values(args)[0] || "", status: "completed", ...more });
const turn = (steps, more = {}) => ({ kind: "turn", id: "t:1", state: "done", started: T0, ended: T0 + 600, ran: 600, answer: "comment-1", steps, ...more });
const mail = { kind: "arrival", id: "m:1", channel: "email", who: "Erin Blake", subject: "Invoice 88213", words: "Hi Alex" };
const press = (by) => ({ kind: "card", id: "r:9", what: "draft_reply", status: "sent", row: { DecidedBy: by }, view: { mark: "approved", auto: "" } });

// a canvas that keeps every word drawn on it
function paper() {
  const said = [], grad = { addColorStop() {} };
  const c = new Proxy({ measureText: (s) => ({ width: String(s).length * 20 }), createRadialGradient: () => grad, createLinearGradient: () => grad, fillText: (s) => { said.push(String(s)); }, globalAlpha: 1 },
    { get: (o, k) => (k in o ? o[k] : () => {}), set: (o, k, v) => { if (k === "globalAlpha") assert.ok(Number.isFinite(v), "a faded thing has a number"); o[k] = v; return true; } });
  return { c, said };
}
globalThis.Path2D ||= class { constructor(d) { this.d = d; } };
const wordsOf = (film) => { const { c, said } = paper(); for (let t = 0; t <= film.length; t += 1 / 15) for (const look of ["light", "dark"]) frameAt(c, film, t, look); return said; };

test("no word of the task reaches the film: every string in the chat is poison, and none is drawn", () => {
  const P = ["Erin Blake", "erin@northwind.example", "Northwind", "4111 1111 1111 1111", "sk-live-poison-9999", "$48,200", "12 Harbour Street", "payroll.xlsx", "078-05-1120", "northwind/ledger"], bad = (i) => `ZQX${i} ${P[i % P.length]}`;
  let n = 0; const b = () => bad(n += 1);
  const names = ["Read", "Grep", "Glob", "Bash", "WebFetch", "WebSearch", "Edit", "Write", "Task", "TodoWrite", "mcp__taskuary__read_message", "mcp__taskuary__search_mail", "mcp__taskuary__propose_reply", "mcp__taskuary__show", "mcp__taskuary__run_system", "mcp__ZQXsecret__do_ZQXthing", "ZQXunknown", "review_exchange", "shell", "apply_patch"];
  const steps = names.flatMap((name, i) => [
    tool(b(), name, { command: b(), file_path: b(), path: b(), query: b(), pattern: b(), url: `https://${b()}`, description: b(), title: b(), name: b(), type: b(), prompt: b() }, { file: b(), output: b(), why: b(), outcome: b(), did: b(), text: b(), edit: { parts: [{ old: b(), new: `${b()}\n${b()}` }] } }),
    { k: "said", id: b(), text: b() }, { k: "thought", id: b(), text: b() }, { k: "plan", id: b(), name: b(), items: [{ text: b(), status: b() }] }, { k: "error", id: b(), name: b(), text: b() }, { k: b(), id: b(), text: b() }]);
  const items = [{ ...mail, channel: b(), who: b(), subject: b(), words: b() }, { kind: "line", id: b(), text: b(), files: [b()] }, { kind: "press", id: b(), text: b() }, { kind: b(), text: b() },
    turn(steps, { fail: "", why: b(), sid: b(), cards: [{ kind: "card", id: b(), after: steps[0].id, what: b(), status: b(), was: { text: b() }, row: { DecidedBy: b(), DraftText: b() }, view: { words: b(), auto: b() } }, { ...press("owner"), was: { text: b() }, row: { DecidedBy: "owner", DraftText: b() }, view: { words: b(), auto: "" } }] })];
  const facts = replayFacts(items), film = filmOf(filmFacts(facts));
  assert.ok(facts.steps.length > 20);
  // every value is one of our own words or a number, so there is nowhere for a word to ride
  for (const s of facts.steps) { assert.deepEqual(Object.keys(s).filter((k) => !["k", "at", "add", "del"].includes(k)), []); assert.ok(Object.hasOwn(STEP, s.k), s.k); for (const k of ["at", "add", "del"]) assert.ok(s[k] === undefined || Number.isInteger(s[k])); }
  assert.deepEqual(Object.keys(facts).sort(), ["came", "end", "files", "presses", "secs", "steps", "timed"]);
  const said = wordsOf(film), ours = new Set([...Object.values(STEP).map((s) => s.did), ...film.facts.headline.split(" "), film.facts.made, "Taskuary", "+", "−", "›", "of agent work", "step", "steps", "line written", "lines written", "press from you", "presses from you"]);
  assert.ok(said.length > 1000);
  assert.deepEqual([...new Set(said)].filter((s) => !ours.has(s) && !/^[+−]?[\d,]+( steps?| min|s)?$|^\d+:\d\d(:\d\d)?$|^\d+h \d\dm$/.test(s)), []);
  assert.doesNotMatch(JSON.stringify(film) + said.join("\n"), /ZQX|Erin|example|poison|Harbour|payroll|4111|078-05/);
});

test("the steps are the agent's own, in order, each by its kind; a look for tools is one, a retry that failed is none", () => {
  const f = replayFacts([mail, turn([tool("a", "mcp__taskuary__read_message", { id: "4" }), tool("b", "Read", { file_path: "/w/store.py" }), tool("c", "ToolSearch", { query: "x" }),
    tool("d", "Bash", { command: "pytest -q" }), tool("e", "Edit", { file_path: "/w/store.py" }, { file: "/w/store.py", edit: { parts: [{ old: "a", new: "b\nc" }] } }),
    tool("f", "Edit", { file_path: "/w/store.py" }, { file: "/w/store.py", status: "failed", output: "string not found" })])]);
  assert.equal(f.came, "inmail");
  assert.deepEqual(f.steps.map((s) => s.k), ["mail", "read", "data", "run", "edit", "answer"]);
  assert.deepEqual([f.steps[4].add, f.steps[4].del, f.files, f.end], [2, 1, 1, "edit"]);
  assert.equal(headlineOf(f), "Changed 1 file");
});

test("the clock is the agent's work: the hours a card waited for his press are not in it", () => {
  const at = (n) => new Date((T0 + n) * 1000).toLocaleString("sv");            // ...DecidedAt, in the clock's own words
  const steps = [tool("a", "Read", { file_path: "x" }), tool("p", "mcp__taskuary__propose_reply", { text: "" }), tool("z", "Read", { file_path: "y" }), { k: "said", id: "s", text: "Done." }];
  const card = (id, from, to) => ({ ...press("owner"), id, after: "p", at: at(from), row: { DecidedBy: "owner", DecidedAt: at(to) } });      // ...as chatlog._serve hands one over
  const f = replayFacts([mail, turn(steps, { ended: T0 + 7290, ran: 7290, cards: [card("r:9", 60, 7260), card("r:10", 70, 7000)] })]);
  assert.deepEqual([f.secs, f.timed, f.presses], [90, true, 2]);
  assert.equal(f.steps.at(-1).at, 90); assert.ok(f.steps.every((s, i) => !i || s.at >= f.steps[i - 1].at));
  // ...two turns add up, and a turn that never said how long it ran adds nothing
  assert.equal(replayFacts([mail, turn(steps, { ran: 40 }), turn(steps, { id: "t:2", ran: 50 }), turn(steps, { id: "t:3", ran: undefined })]).secs, 90);
});

test("only a file is a file changed: a reply drafted, a meeting or a form set up is none", () => {
  const drafted = replayFacts([mail, turn([tool("p", "mcp__taskuary__propose_reply", { text: "" })], { cards: [{ ...press("owner"), after: "p" }] })]);
  assert.deepEqual([drafted.files, drafted.end, headlineOf(drafted), drafted.steps.map((s) => s.k)], [0, "sent", "Answered an email", ["wrote", "press"]]);
  const set = replayFacts([mail, turn([tool("m", "mcp__taskuary__setup_meeting", {}), tool("s", "mcp__taskuary__share", {}), tool("c", "Bash", { command: 'taskuary --reply "hi"' })])]);
  assert.deepEqual([set.files, set.end, set.steps.map((s) => s.k)], [0, "done", ["tool", "tool", "answer"]]);
  const wrote = replayFacts([mail, turn([tool("w", "Write", { file_path: "/w/a.md" }), tool("e", "Edit", { file_path: "/w/a.md" }), tool("f", "Edit", { file_path: "/w/b.md" })])]);
  assert.deepEqual([wrote.files, wrote.end], [2, "edit"]);
  assert.equal(replayFacts([mail, turn([tool("p", "apply_patch", { changes: [{}, {}, {}] })])]).files, 3);
});

test("a yes is his only where he pressed it", () => {
  const by = (who) => replayFacts([mail, turn([], { cards: [press(who)] })]);
  assert.deepEqual([by("owner").presses, by("owner").end, by("owner").steps.map((s) => s.k)], [1, "sent", ["wrote", "press"]]);
  for (const who of ["taskuary", "agent", undefined]) assert.deepEqual([by(who).presses, by(who).end], [0, "wrote"]);
  // ...nor one pressed for him, on a task that runs without asking
  assert.equal(replayFacts([mail, turn([], { cards: [{ ...press("owner"), view: { auto: "Runs without asking" } }] })]).presses, 0);
});

test("there is a replay once an agent has finished, and none while one works", () => {
  assert.equal(replayFacts([mail]), null); assert.equal(replayFacts(undefined), null); assert.equal(canReplay([turn([])]), true);
  assert.equal(replayFacts([mail, turn([]), turn([], { id: "t:2", state: "working" })]), null);
  // ...and a turn that failed or was stopped is no success to show
  assert.equal(replayFacts([mail, turn([], { fail: "No AI is connected" })]), null); assert.equal(replayFacts([mail, turn([], { state: "stopped" })]), null);
});

test("his own sentence ends it, on one line and no longer than it can stand", () => {
  const f = replayFacts([mail, turn([], { cards: [press("owner")] })]);
  assert.equal(filmFacts(f).headline, "Answered an email");
  assert.equal(filmFacts(f, "  Done \n before  coffee ").headline, "Done before coffee");
  assert.equal(filmFacts(f, "x".repeat(200)).headline.length, HEADLINE_N);
  assert.deepEqual([lasted(48), lasted(840), lasted(7500)], ["48s", "14 min", "2h 05m"]);
});

test("one step or three thousand, it is a short film: ten seconds or so, every frame drawn, the last one standing", () => {
  for (const n of [1, 2, 7, 60, 3000]) {
    const film = filmOf(filmFacts({ came: "you", steps: Array.from({ length: n }, (_, i) => ({ k: ["read", "edit", "run"][i % 3], at: i, add: 3 })), timed: true, secs: n, files: 1, presses: 0, end: "edit" }));
    assert.ok(film.length > 7 && film.length < 16, `${n} steps: ${film.length.toFixed(1)}s`);
    for (let i = 1; i < film.at.length; i += 1) assert.ok(film.at[i] > film.at[i - 1]);
    const { c, said } = paper(); for (let t = 0; t < film.length; t += 0.21) frameAt(c, film, t, "light"); said.length = 0; frameAt(c, film, posterAt(film), "dark");
    assert.ok(said.includes(n.toLocaleString("en")) && said.includes("Changed"));
  }
});

test("every kind has words, two colours and a drawing", () => {
  for (const [k, s] of Object.entries(STEP)) { assert.ok(ICONS[s.icon], k); assert.match(s.light + s.dark, /^(#[0-9a-f]{6}){2}$/); assert.ok(s.did.length < 26); }
});

test("the video is wrapped as IVF, and H.264 is asked for first", async () => {
  const b = ivf("VP80", [1920, 1080], FPS, [new Uint8Array([1, 2, 3]), new Uint8Array([4])]), v = new DataView(b.buffer);
  assert.equal(String.fromCharCode(...b.slice(0, 4), ...b.slice(8, 12)), "DKIFVP80");
  assert.deepEqual([v.getUint16(6, true), v.getUint16(12, true), v.getUint16(14, true), v.getUint32(16, true), v.getUint32(20, true), v.getUint32(24, true), v.getUint32(32, true), v.getUint32(47, true), v.getUint32(51, true), b.length], [32, 1920, 1080, 60, 1, 2, 3, 1, 1, 60]);
  const w = (...ok) => ({ VideoFrame() {}, VideoEncoder: Object.assign(function () {}, { isConfigSupported: async (c) => ({ supported: ok.includes(c.codec.slice(0, 3)) }) }) });
  assert.equal((await codecFor(w("avc", "vp8"))).four, "H264"); assert.equal((await codecFor(w("vp8"))).four, "VP80"); assert.equal(await codecFor(w()), null); assert.equal(await codecFor({}), null);
});

test("one road: Share and Report a problem open the same popup, which sends the server nothing but the film", () => {
  const src = (f) => fs.readFileSync(path.join(import.meta.dirname, "../src", f), "utf8");
  for (const f of ["TaskPage.jsx", "AgentScript.jsx"]) assert.match(src(f), /openReplay\(/);
  assert.match(src("TaskHubPage.jsx"), /REPLAY_EVENT[\s\S]*<Replay task=/);
  assert.deepEqual([...src("Replay.jsx").matchAll(/api\.(post|put|patch)\(([^,]+), (\w+)/g)].map((m) => m[3]), ["bytes"]);
});
