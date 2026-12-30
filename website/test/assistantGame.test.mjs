// The game's rules (src/assistantGame.js): who stands in the line, what a round is, and what is counted - what was dealt with, never what was looked at.
import { readFileSync } from "node:fs";
import test from "node:test";
import assert from "node:assert/strict";
import { MOVES, ROUND, THINGS, VERB_MOVE, agentSaid, call, cameTo, count, freshRun, freshScore, leave, letWait, lineOf, loadScore, movesFor, nextRound, nextThing, roundOver, roundSays, saveScore, scoreNow,
  shareText, thingsAt, visitorsOf, withHeld } from "../src/assistantGame.js";
import { localDay } from "../src/dates.js";
import { browseLine } from "../src/assistantGame.js";

test("browsing visitors wraps without changing the round or the task at the desk", () => {
  const run = freshRun(), line = lineOf(visitorsOf(["a","b","c"].map((key) => on(key))), run);
  assert.equal(browseLine(line, null, -1), "c");
  assert.equal(browseLine(line, null, 1), "b");
  assert.equal(browseLine(line, "c", 1), "a");
  assert.equal(browseLine([], null, 1), null);
  assert.deepEqual(run, freshRun());
  assert.deepEqual(line.map(v => v.key), ["a","b","c"]);
});

const src = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");
const on = (key, more = {}) => ({ key, kind: "todo", lane: "yours", order_band: 2, title: key, since: "2026-09-20 09:00:00", ...more });
const fyi = (key, more = {}) => ({ key, kind: "fyi", lane: "fyi", order_band: 4, title: key, ...more });
const chip = (...verbs) => verbs.map((verb) => ({ verb, label: verb }));
const now = Date.parse("2026-09-23T10:00:00Z"), keys = (line) => line.map((v) => v.key);
const shelf = (seed = {}) => { const m = new Map(Object.entries(seed)); return { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => m.set(k, v) }; };

test("the line is who waits on you, in the rail's order: then reports, then the FYIs in bundles", () => {
  const items = [on("a"), fyi("f1"), on("theirs", { lane: "theirs" }), on("busy", { lane: "working", kind: "agent" }), { key: "r", kind: "report", lane: "report", order_band: 3 }, on("b", { lane: "asked" }),
    on("put-off", { deferred: true }), fyi("seen", { surfaced: true }), ...["f2", "f3", "f4", "f5", "f6", "f7"].map((k) => fyi(k))];
  const line = visitorsOf(items);
  assert.deepEqual(keys(line), ["a", "b", "r", "fyis:f1", "f7"], "an agent at work, one waiting on somebody else, one put off or one already read stands in nobody's line");
  assert.deepEqual(line[3].item.items.map((i) => i.key), ["f1", "f2", "f3", "f4", "f5", "f6"], "FYIs come up together, read with one press");
  assert.equal(visitorsOf([]).length, 0);
});

test("a draft waiting on a chat that is over, and work an agent finished, stand in the line too: each is a press from done", () => {
  const over = { State: { key: "chat_done", on_you: false } };
  const line = visitorsOf([on("a"), on("draft", { kind: "review", lane: "approve", ...over }), on("made", { kind: "wrapup", ...over }), on("answered", { State: { key: "answered", on_you: false } }),
    on("tomorrow", { kind: "wrapup", deferred: true, ...over })]);
  assert.deepEqual(keys(line), ["a", "draft", "made"]);
});

test("one dealt with is gone, though their task stays open - and is back for something newer than your press", () => {
  const items = [on("a"), on("b")], run = leave(freshRun(), visitorsOf(items)[0], "sent", now);
  assert.deepEqual(keys(lineOf(visitorsOf(items), run)), ["b"], "the reply went and the same person stood there again");
  const wrote = [on("a", { since: "2026-09-23 10:05:00" }), on("b")];
  assert.deepEqual(keys(lineOf(visitorsOf(wrote), run)), ["a", "b"]);
});

test("let them wait: to the back, in the order you sent them; the one in front stays in front while the list is read again", () => {
  const line = visitorsOf([on("a"), on("b"), on("c")]);
  let run = letWait(letWait(freshRun(), "a"), "b");
  assert.deepEqual(keys(lineOf(line, run)), ["c", "a", "b"]);
  run = call(run, "c");
  assert.deepEqual(keys(lineOf([...visitorsOf([on("urgent")]), ...line], run)), ["c", "urgent", "a", "b"], "somebody walked in and took the thing out of your hands");
  assert.equal(run.round.length, 0, "letting one wait deals with nothing");
});

test("a reply sent takes its row off the list, and the card still asking whether that was everything stays until you say", () => {
  const [a, b] = visitorsOf([on("a"), on("b")]);
  assert.deepEqual(keys(withHeld([b], a, true)), ["a", "b"], "the next person stepped up over the question");
  assert.deepEqual(keys(withHeld([b], a, false)), ["b"], "one settled elsewhere before you touched it just leaves");
  assert.deepEqual(keys(withHeld([a, b], a, true)), ["a", "b"]);
});

test("a round is five dealt with, or the end of the line - and only what was dealt with marks it", () => {
  let run = freshRun();
  const v = visitorsOf(["a", "b", "c", "d", "e", "f"].map((k) => on(k)));
  run = leave(run, v[5], null, now);
  assert.equal(run.round.length, 0, "a reply an agent is still writing is not a reply sent");
  for (let n = 0; n < ROUND; n += 1) { assert.equal(roundOver(run, 5 - n), false); run = leave(run, v[n], n ? "done" : "sent", now); }
  assert.ok(roundOver(run, 3));
  assert.equal(roundSays(run.round), "1 reply sent, 4 done");
  assert.ok(roundOver(leave(freshRun(), v[0], "done", now), 0), "the last one out ends the round");
  assert.equal(roundOver(freshRun(), 0), false, "an empty line is not a round won");
  assert.equal(nextRound(run).round.length, 0);
});

test("a finished agent's card says what it found: every line since yours, not the ask again", () => {
  const said = (text) => ({ kind: "turn", steps: [{ k: "said", text }, { k: "tool", text: "read a file" }] });
  assert.equal(agentSaid([said("an old answer"), { kind: "line", text: "and the winter?" }, said("Butter goes up."), said("Order early."), { kind: "arrival", words: "the ask" }]), "Butter goes up.\n\nOrder early.");
  assert.equal(agentSaid([]), "");
});

test("every word the server offers ends in a stamp the game has", () => {
  for (const [verb, move] of Object.entries(VERB_MOVE)) assert.ok(MOVES[move], `${verb} ends in ${move}, which has no stamp`);
  assert.equal(VERB_MOVE.mine, "kept", "an idea made into a task is on your list, not done");
});

test("the button that leads: answer who asked, hand over a task, close what is finished - the rest under More", () => {
  const verbs = (m) => [m.lead.map((c) => c.verb), m.more.map((c) => c.verb)], all = chip("next", "regular_agent", "reply", "close", "defer", "not_ours");
  assert.deepEqual(verbs(movesFor(on("a", { lane: "asked" }), all)), [["reply", "regular_agent", "close"], ["defer", "not_ours"]]);
  assert.deepEqual(verbs(movesFor(on("a"), all)), [["regular_agent", "reply", "close"], ["defer", "not_ours"]]);
  assert.deepEqual(verbs(movesFor(on("a", { kind: "wrapup" }), all)), [["close"], ["regular_agent", "reply", "defer", "not_ours"]]);
  assert.deepEqual(verbs(movesFor(on("a", { kind: "idea", lane: "forgotten" }), chip("mine", "not_ours", "not_ours_kind", "next"))), [["mine", "not_ours"], ["not_ours_kind"]], "an idea's card had no button at all");
  assert.deepEqual(verbs(movesFor(on("a"), all, { decided: true }))[0], [], "a second button led beside the draft's own Send");
});

test("the day is the player's own: it turns at their midnight, not at midnight UTC", () => {
  const late = new Date(2026, 8, 23, 23, 50).getTime(), after = new Date(2026, 8, 24, 0, 10).getTime();
  const s = count(count(freshScore(late), late), late);
  assert.equal(s.day, localDay(new Date(late).toISOString()));
  assert.equal(scoreNow(s, late + 60000).today, 2);
  assert.deepEqual([scoreNow(s, after).today, scoreNow(s, after).days], [0, 1], "a new day starts at nothing and keeps the days in a row");
  const next = count(s, after);
  assert.deepEqual([next.today, next.days, next.cleared, next.best], [1, 2, 3, 2]);
  assert.equal(scoreNow(s, new Date(2026, 8, 26, 9).getTime()).days, 0, "a day missed ends the row");
});

test("the office fills as you deal with things, and nothing is worth more for being quick", () => {
  assert.deepEqual(THINGS.map((t) => t.at), [...THINGS.map((t) => t.at)].sort((a, b) => a - b));
  assert.deepEqual(thingsAt(12).map((t) => t.key), ["plant", "lamp"]);
  assert.equal(nextThing(12).key, "coffee"); assert.equal(nextThing(9999), null);
  const fast = count(count(freshScore(now), now), now + 1), slow = count(count(freshScore(now), now), now + 600000);
  assert.equal(fast.cleared, slow.cleared);
});

test("what the first game's moves dealt with comes along; a broken store never breaks the game", () => {
  assert.equal(loadScore(shelf({ "taskuary.assistantGame.v1": JSON.stringify({ xp: 900, by: { approve: 7, done: 4, look: 50, combo: 9 } }) }), now).cleared, 11, "looking at a thing was never dealing with it");
  const store = shelf(); saveScore({ ...freshScore(now), cleared: 42 }, store);
  assert.equal(loadScore(store, now).cleared, 42);
  const bad = { getItem: () => { throw new Error("blocked"); }, setItem: () => { throw new Error("blocked"); } };
  assert.equal(loadScore(bad, now).cleared, 0);
  assert.doesNotThrow(() => saveScore(freshScore(now), bad));
  assert.equal(loadScore(shelf({ "taskuary.line.v1": "{" }), now).cleared, 0);
});

test("the copied result is counts, never a name or a subject", () => {
  const run = leave(freshRun(), visitorsOf([on("a", { title: "Invoice 88213", who: "Tom Alvarez" })])[0], "sent", now), said = shareText(run.round, count(freshScore(now), now));
  assert.equal(said, "Cleared 1 thing in Taskuary: 1 reply sent. 1 today.");
});

test("no key sends: the game's keys press its row of buttons and let one wait, and Send is the draft's own", () => {
  const card = src("gameItem.jsx"), keys = card.slice(card.indexOf('const f = (e) =>'), card.indexOf('window.addEventListener("keydown"'));
  assert.doesNotMatch(keys, /approve|"sent"|decide/);
  assert.match(card, /if \(asleep \|\| went \|\| locked\) return undefined;/, "W over 'Is that everything?' sent them to the back and the reply was never counted");
  assert.match(card, /showLead = !review/, "the keys are live while a draft is on the card");
});

test("a long letter scrolls and its Send does not", () => {
  // ...the frame it sticks in must stay a clip: a scroll box of its own would hold the row and carry Send out of view again
  assert.match(src("gameItem.jsx"), /"& \.tq-tk-cols \+ \.tq-tk-bar": \{ position: "sticky", bottom: "-16px"/, "a dashboard to share stood on the card with its Send under the fold");
  assert.match(src("appTheme.css"), /\.tq-turn-frame \{[^}]*overflow: clip/);
});

test("a press that failed is never stamped: its card stays, with its way on", () => {
  const act = (more) => ({ ReviewId: 1, Kind: "action", ...more });
  assert.equal(cameTo(act({ Status: "approved" })), "went");
  assert.equal(cameTo(act({ Status: "superseded", DecideNote: "it failed - the agent was told and goes on from there", ActError: "the site said no" })), "stays", "a failed post read as Approved and counted");
  assert.equal(cameTo(act({ Status: "pending", DeliveryState: "sending" })), "stays", "a press still running is not one that went");
  assert.equal(cameTo({ ReviewId: 2, Kind: "draft", Status: "rejected", DecidedBy: "owner" }), "over");
  assert.equal(cameTo(null), "over");
  // ...and every operation goes down the one road that reads the server's answer: an error comes back as a 200
  const card = src("gameItem.jsx");
  assert.equal(card.match(/\/execute`/g).length, 1, "a second way to execute, which may not read what came of it");
});

test("the game kept behind another page hears no key", () => {
  const game = src("AssistantGame.jsx");
  assert.match(game, /asleep=\{n > 0 \|\| !active \|\| !!target/, "the hidden game and a card behind a visitor selection ignore shortcuts");
  assert.match(game, /const browsing = active && !stamp && !over && !office && !locked/);
});

test("a reply that went asks once whether the task is done: sending closes nothing by itself", () => {
  const card = src("gameItem.jsx");
  assert.match(card, /Is that everything\?/);
  assert.match(card, /Keep it open/);
});
