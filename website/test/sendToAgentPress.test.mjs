// SEND TO AGENT ON A TASK THAT IS ALREADY HERE STARTS ITS AGENT (locked rule 13; the owner, 2026-12-01: "either start agent or put in prompt box for
// me to write something. it did neither?"): the task page's press - nothing typed - posts the task's own dispatch, the door a card's hand-off takes too.
import test from "node:test";
import assert from "node:assert/strict";
import { sendToAgent } from "../src/itemHand.js";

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
