// SEND TO AGENT ON A TASK THAT IS ALREADY HERE STARTS ITS AGENT (locked rule 13; the owner, 2026-12-01: "either start agent or put in prompt box for
// me to write something. it did neither?"): the task page's press - nothing typed - posts the task's own dispatch, the door a card's hand-off takes too.
import test from "node:test";
import assert from "node:assert/strict";
import { sendToAgent } from "../src/itemHand.js";
import { trustPressedAt, trustStarted } from "../src/trustStart.js";
import { heldTask, openRead } from "../src/taskDetail.js";

const fakeApi = (outcome) => {
  const posted = [];
  return { posted, post: async (url, body) => {
    posted.push([url, body]);
    return url === "/api/operations" ? { data: { id: "op1", version: 1 } } : { data: { status: "done", outcome } };
  } };
};

test("the press on a task starts its agent through its dispatch - never only a section opened", async () => {
  const api = fakeApi({ dispatch: "assistant", started: true, taskId: 41 });
  const out = await sendToAgent(api, 41);
  assert.deepEqual(api.posted, [["/api/operations", { kind: "dispatch.prepare", target: 41, params: { kind: "general", instructions: null } }],
    ["/api/operations/op1/execute", { version: 1 }]]);
  assert.equal(out.started, true);
});

test("his words, when he gave any, ride as the start's own; a card's chosen kind and agent with them", async () => {
  const api = fakeApi({ started: true });
  await sendToAgent(api, 7, { kind: null, agent: "a1", text: "  find the Q3 numbers  " });
  assert.deepEqual(api.posted[0][1].params, { kind: null, instructions: "find the Q3 numbers", agent: "a1" });
});

test("a start the server refused says so, with its outcome - never a press that did nothing", async () => {
  const api = { post: async (url) => (url === "/api/operations" ? { data: { id: "op2", version: 1 } }
    : { data: { status: "error", error: "No AI is connected", outcome: { retry: true } } }) };
  await assert.rejects(sendToAgent(api, 9), (e) => e.message === "No AI is connected" && e.outcome.retry === true);
});

// A walk, 2026-12-05: his Send to agent drew the chat, then its working dots only when the server's read came back - his Trust and his typed
// line draw them from the press. One road (trustStart.pressStarts): the turn it starts stands from the press, let go where nothing started
test("the press draws its turn at work from the moment it is made, and lets go of it where nothing started or the start failed", async () => {
  let during = 0;
  const api = (outcome) => ({ post: async (url) => { if (url === "/api/operations") { during = trustPressedAt(51); return { data: { id: "o", version: 1 } }; }
    return { data: { status: "done", outcome } }; } });
  await sendToAgent(api({ started: true }), 51);
  assert.ok(during > 0, "drawn before the server answers"); assert.ok(trustPressedAt(51) > 0, "kept until the chat's own read has its turn");
  trustStarted(51);
  await sendToAgent(api({ dispatch: "held", started: false }), 51);
  assert.equal(trustPressedAt(51), 0, "a start the door held draws nothing at work");
  const no = { post: async (url) => (url === "/api/operations" ? { data: { id: "o", version: 1 } } : { data: { status: "error", error: "No AI is connected" } }) };
  await assert.rejects(sendToAgent(no, 51)); assert.equal(trustPressedAt(51), 0, "nor a start refused");
});

// ...and the chat opens on the start's own answer (server execute_operation `open`): the lines the start wrote - his ask, "You stopped watching
// it" - stand with the turn at work under them in the first frame, so nothing drawn moves when they land (a walk, 2026-12-05: the dots went down 75 px)
test("the start's answer is held as the task's open read: the chat draws its lines and turn from it and asks none again", async () => {
  const items = [{ id: "a:61", kind: "line", text: "Schema sign-off" }, { id: "p:8", kind: "press", text: "You stopped watching it" },
    { id: "t:1", kind: "turn", state: "starting", steps: [] }];
  const open = { task: { task: { TaskId: 61 } }, conversation: { rev: "r1", items, pending: [], chat: { State: "working" } } };
  const api = { post: async (url) => (url === "/api/operations" ? { data: { id: "o", version: 1 } } : { data: { status: "done", outcome: { started: true, taskId: 61 }, open } }) };
  const out = await sendToAgent(api, 61);
  assert.equal(out.started, true);
  assert.deepEqual(openRead(61, "conv").items.map((x) => x.id), ["a:61", "p:8", "t:1"]);
  assert.equal(openRead(61, "conv").chat.State, "working"); assert.equal(heldTask(61).task.TaskId, 61);
  trustStarted(61);
});
