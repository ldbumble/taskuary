import test from "node:test";
import assert from "node:assert/strict";
import { heldShown, listAtWork, pressStarts, rowTrust, startSeen, trustPressedAt, trustStarted, withPressedStart } from "../src/trustStart.js";

test("a duplicate Trust does not uncover the old hold while a start is on its way", async () => {
  const list = { items: [], hold: { line: "Held" } };
  const drawn = () => withPressedStart(list, trustPressedAt(7));
  let finish;
  const first = pressStarts(7, () => new Promise(resolve => { finish = resolve; }));
  await pressStarts(7, async () => ({ started: "" }));
  assert.equal(heldShown(drawn()), null);
  finish({ started: true });
  await first;
  await assert.rejects(pressStarts(7, async () => { throw Error("offline"); }));
  assert.equal(drawn().items.length, 1);
  trustStarted(7);
  assert.equal(drawn(), list);
});

// The owner, 2026-12-03: he pressed Trust and the chat said "You trusted the sender", then nothing for about five seconds, then "Agent · working".
// His Trust draws the turn it starts from the press, as his typed line does, until the chat's own read has one at work.
const said = { id: "p:41", kind: "press", text: "You trusted the sender" };

test("the turn his Trust starts stands under it from the press, while the chat's read has none at work", () => {
  const got = withPressedStart({ items: [said], pending: [] }, 1_796_330_000_000);
  assert.deepEqual(got.items.map((x) => [x.kind, x.state || ""]), [["press", ""], ["turn", "starting"]]);
});

test("the chat's own turn takes its place, and with no press nothing is added", () => {
  const own = { items: [said, { id: "t:9", kind: "turn", state: "starting" }], pending: [], working: true };
  assert.equal(withPressedStart(own, 1_796_330_000_000), own, "the server's turn, never a second");
  assert.ok(listAtWork(own));
  const rest = { items: [said], pending: [] };
  assert.equal(withPressedStart(rest, 0), rest);
  assert.ok(!listAtWork({ items: [said, { id: "t:9", kind: "turn", state: "done" }] }), "an ended turn is not at work");
  // ...at work by the list's one fact, never its rows read again: a turn row the server drew waiting on him is not at work
  assert.ok(!listAtWork({ items: [said, { id: "t:9", kind: "turn", state: "working" }], working: false }), "the list's `working`, the header's");
});

test("a turn begun since the press that has ended already spends it: the drawn start never outlives the real one", () => {
  const at = 1_796_330_000_000, done = { items: [said, { id: "t:9", kind: "turn", state: "done", started: at / 1000 + 2 }], pending: [] };
  assert.ok(startSeen(done, at));
  assert.equal(withPressedStart(done, at), done);
  assert.ok(!startSeen({ items: [said, { id: "t:8", kind: "turn", state: "done", started: at / 1000 - 600 }] }, at), "an older turn is not its start");
});

// The owner's live task, 2026-12-08: he pressed Trust on the row; the chat drew "Agent · working" and its dots, and under them still "You have
// not trusted ... until you do. Press Trust ... at the top of this task to start it." - the list the page held (a read asked before his press)
// still carried the hold, and the turn his press started stood over it.
test("a hold is never drawn under a turn at work: his press takes it off in the frame its turn appears", () => {
  const hold = { line: "You have not trusted Omar Keller yet, so the agent hears nothing more from this thread until you do.", person: "Trust Omar" };
  const before = { items: [{ id: "m:7", kind: "arrival" }], pending: [], hold, working: false };
  assert.equal(heldShown(before), hold, "held, nothing at work: its line and its Trust");
  const at = 1_796_756_677_000, drawn = withPressedStart(before, at);
  assert.ok(listAtWork(drawn)); assert.equal(heldShown(drawn), null, "the turn his press started, never the hold under it");
  assert.equal(heldShown({ ...before, working: true, items: [...before.items, { id: "t:9", kind: "turn", state: "working" }] }), null, "nor under a read's own turn at work");
  assert.equal(heldShown({ ...before, items: [...before.items, { id: "t:9", kind: "turn", state: "done" }] }), hold, "said again once a turn has ended and it still stands");
});

// THE OWNER, 2026-12-24: the Trust beside the note that asks for it. The page once left it off the row wherever the chat was open - and mid-turn, when
// the chat draws no hold, a stranger's mail stood with no Trust anywhere
test("one Trust on the page and always one: the row has it whenever the chat's own line does not", () => {
  const hold = { line: "Held", person: "Trust Omar" }, verbs = [{ id: "trust" }, { id: "done" }, { id: "remind" }];
  for (const list of [{ items: [], hold, working: false }, { items: [], hold: null, working: true }, null]) {
    const inChat = !!heldShown(list), onRow = rowTrust(verbs, inChat).some((v) => v.id === "trust");
    assert.equal(Number(inChat) + Number(onRow), 1, JSON.stringify(list));
  }
  assert.deepEqual(rowTrust(verbs, true).map((v) => v.id), ["done", "remind"], "nothing else leaves with it");
});
