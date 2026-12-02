import test from "node:test";
import assert from "node:assert/strict";
import { CHAT_CONNECTORS, CHAT_POLL_SECONDS, isPollField, pollSecondsField } from "../src/pollFields.js";

// PW-003/PW-004: one description of the chat connectors' fast clock, shared by every chat card,
// and it has to say what the server actually does (server._quick_due / quick_forever).

test("every chat connector offers the fast-poll interval, mail does not", () => {
  assert.deepEqual(CHAT_CONNECTORS, ["teams", "slack", "telegram", "whatsapp", "imessage", "discord"]);
  for (const type of CHAT_CONNECTORS) {
    const f = pollSecondsField(type), [label, key, placeholder] = f;
    assert.equal(key, "poll_seconds", type);
    assert.ok(isPollField(f), type);
    assert.match(label, /every \(seconds\)/i);
    assert.equal(placeholder, String(CHAT_POLL_SECONDS), `${type} shows the real default`);
  }
  assert.equal(pollSecondsField("outlook"), null);
  assert.equal(pollSecondsField("gmail"), null);
});

// the setup sweep, 2026-10-28: a cut-off label and a five-line hint - one short label, one line of hint
test("the label is short and the hint is one line that still says blank, zero and what still reads it", () => {
  for (const type of CHAT_CONNECTORS) {
    const [label, , , helper] = pollSecondsField(type);
    assert.ok(label.length <= 40, `${type}: ${label}`);
    assert.ok(helper.length <= 100 && !helper.includes("\n"), `${type}: ${helper}`);
    assert.match(helper, /Blank = 30/, type);
    assert.match(helper, /0 = no fast check/, type);
    assert.match(helper, /background sync and Sync now still read it/, type);
  }
});

