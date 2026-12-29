import test from "node:test";
import assert from "node:assert/strict";
import { createChatGate, createLidMap, nextReconnect, wantsMedia, RECONNECT_DELAYS_MS, STABLE_CONNECTION_MS } from "./policy.mjs";

test("Baileys decrypts only chats Taskuary explicitly authorizes", () => {
  const gate = createChatGate(() => 1_750_000_000_000);
  assert.equal(gate.shouldIgnore("1555@s.whatsapp.net"), true, "closed until Taskuary supplies policy");
  gate.configure({ allDirect: false, jids: ["1555@s.whatsapp.net", "42@g.us"] });
  assert.equal(gate.shouldIgnore("1555@s.whatsapp.net"), false);
  assert.equal(gate.shouldIgnore("42@g.us"), false);
  assert.equal(gate.shouldIgnore("9999@s.whatsapp.net"), true);
  assert.equal(gate.shouldIgnore("99@g.us"), true);
  assert.equal(gate.shouldIgnore("@s.whatsapp.net"), false, "pairing and key traffic remains open");
  assert.deepEqual(gate.blockedChats().map((x) => x.jid), ["9999@s.whatsapp.net", "99@g.us"]);
});

test("the explicit direct-chat wildcard never opens every group", () => {
  const gate = createChatGate();
  gate.configure({ allDirect: true, jids: ["picked@g.us"] });
  assert.equal(gate.shouldIgnore("anyone@s.whatsapp.net"), false);
  assert.equal(gate.shouldIgnore("picked@g.us"), false);
  assert.equal(gate.shouldIgnore("other@g.us"), true);
});

test("reconnects back off, keep trying at the longest wait, and reset after a stable connection", () => {
  let attempt = 0;
  for (const delayMs of RECONNECT_DELAYS_MS) {
    const decision = nextReconnect(attempt, 0);
    assert.equal(decision.paused, false);
    assert.equal(decision.delayMs, delayMs);
    attempt = decision.attempt;
  }
  for (let i = 0; i < 10; i++) {            // a link WhatsApp refuses all afternoon is never given up on (2026-12-01)
    const decision = nextReconnect(attempt, 0);
    assert.deepEqual([decision.paused, decision.delayMs], [false, RECONNECT_DELAYS_MS.at(-1)]);
    attempt = decision.attempt;
  }
  assert.deepEqual(nextReconnect(attempt, STABLE_CONNECTION_MS), {
    paused: false, attempt: 1, delayMs: RECONNECT_DELAYS_MS[0]
  });
});

// A NOTE TO YOURSELF IS STILL A NOTE. Media was skipped for every `fromMe` message, so the owner's
// own voice note arrived with no text and no audio and messengers.py dropped it on the floor - no
// task, and no thumbs-up, because the reaction rides on ingest (the owner, 2026-09-15: "i left
// voice note to create new task on the whatsapp channel myself but it was not picked up").
// What must NOT be fetched is the echo of Taskuary's own outgoing media, which the bridge already
// tracks by message id.
test("your own voice note is fetched; Taskuary's own echo is not", () => {
  const node = { mimetype: "audio/ogg; codecs=opus" };
  assert.equal(wantsMedia(node, { fromMe: true, echo: false }), true, "a note to yourself is a message");
  assert.equal(wantsMedia(node, { fromMe: false, echo: false }), true);
  assert.equal(wantsMedia(node, { fromMe: true, echo: true }), false, "never re-download what we just sent");
  assert.equal(wantsMedia(node, { fromMe: false, echo: true }), false);
});

test("nothing to fetch is not something to fetch", () => {
  assert.equal(wantsMedia(null, { fromMe: false, echo: false }), false);
  assert.equal(wantsMedia(undefined, {}), false);
});

// WhatsApp writes most 1:1 chats to a LID now (2026-10-23). A LID was not a chat to the gate: the message was dropped before
// decryption AND left off the turned-away list, so the picker could not even offer it - and a person picked by phone number was
// never heard once WhatsApp wrote to their LID.
test("a LID chat is turned away like any chat, and a person picked by number is heard at their LID", () => {
  const lids = createLidMap();
  const gate = createChatGate(() => 1_750_000_000_000, lids);
  gate.configure({ jids: ["15550100200@s.whatsapp.net"] });
  assert.equal(gate.shouldIgnore("8000@lid"), true, "unknown LID: closed");
  assert.deepEqual(gate.blockedChats().map((x) => [x.jid, x.group]), [["8000@lid", false]], "and listed, so it can be picked");
  lids.learn("8000@lid", "15550100200@s.whatsapp.net");
  assert.equal(gate.shouldIgnore("8000@lid"), false, "the number's LID is the same person");
  assert.equal(gate.shouldIgnore("8000:3@lid"), false, "on any of their devices");
  assert.equal(gate.canonical("8000@lid"), "15550100200@s.whatsapp.net", "and is passed on under the number they were picked by");
  assert.deepEqual(gate.blockedChats(), [], "no longer turned away");
  assert.equal(gate.shouldIgnore("9000@lid"), true);
  gate.configure({ jids: ["9000@lid"] });
  assert.equal(gate.shouldIgnore("9000@lid"), false, "a LID picked as it is");
  assert.equal(gate.canonical("9000@lid"), "9000@lid");
});

test("a turned-away LID whose number is known is listed once, under the number", () => {
  const lids = createLidMap();
  const gate = createChatGate(() => 1_750_000_000_000, lids);
  gate.configure({ jids: [] });
  gate.shouldIgnore("15550100300@s.whatsapp.net"); gate.shouldIgnore("8100@lid");
  lids.learn("15550100300@s.whatsapp.net", "8100@lid");
  assert.deepEqual(gate.blockedChats().map((x) => x.jid), ["15550100300@s.whatsapp.net"]);
});

test("the owner's own addresses are always heard - their phone's key shares come from there - and are never 'turned away'", () => {
  const gate = createChatGate();
  gate.configure({ jids: ["42@g.us"] });
  assert.equal(gate.shouldIgnore("15550100100@s.whatsapp.net"), true);
  gate.setSelf(["15550100100:12@s.whatsapp.net", "7000:12@lid"]);
  assert.equal(gate.shouldIgnore("15550100100@s.whatsapp.net"), false);
  assert.equal(gate.shouldIgnore("7000:3@lid"), false);
  assert.deepEqual(gate.blockedChats(), []);
  assert.equal(gate.admits("7000@lid"), false, "heard at the gate is not a picked chat: the bridge drops what it says about others");
  assert.equal(gate.admits("42@g.us"), true);
});

test("the map keeps one partner per side and ignores what is not a phone/LID pair", () => {
  const lids = createLidMap(2);
  assert.equal(lids.learn("8000@lid", "15550100200@s.whatsapp.net"), true);
  assert.equal(lids.learn("15550100200:4@s.whatsapp.net", "8000:4@lid"), false, "same pair, any device");
  assert.equal(lids.learn("42@g.us", "8000@lid"), false);
  assert.equal(lids.learn("8000@lid", undefined), false);
  assert.equal(lids.alt("15550100200@s.whatsapp.net"), "8000@lid");
  lids.learn("8000@lid", "15550100999@s.whatsapp.net");
  assert.equal(lids.alt("15550100200@s.whatsapp.net"), "", "a number re-assigned forgets the old pair");
  lids.learn("8001@lid", "15550100201@s.whatsapp.net"); lids.learn("8002@lid", "15550100202@s.whatsapp.net");
  assert.equal(lids.size(), 2, "capped");
});

// A CONTACT'S STATUS POST IS ANSWERED PLAINLY (2026-12-28: a link that read "connected" took nothing in for two hours). WhatsApp sends one as a
// <status> stanza and holds every message behind it until it is answered; Baileys 7.0.0 answered none, and an error counts as no answer.
// The real library, no socket: what it would send back is read off its own log. Skipped where it is not installed, as in this repo's checkout.
test("a status post and a message of a chat nobody picked are both answered with no error", async (t) => {
  const lib = await import("@whiskeysockets/baileys").catch(() => null);
  if (!lib) return t.skip("Baileys is not installed here");
  const sent = [], quiet = () => {}, logger = { level: "debug", child: () => logger, trace: quiet, info: quiet, warn: quiet, error: quiet, debug: (o, m) => { if (m === "sent ack") sent.push(o.sent); } };
  const gate = createChatGate(); gate.configure({ jids: ["120363000000000001@g.us"] });
  const stray = (e) => assert.match(String(e?.message || e), /Connection|WebSocket|ECONNREFUSED/); process.on("unhandledRejection", stray);
  const sock = lib.default({ logger, waWebSocketUrl: "ws://127.0.0.1:9", fireInitQueries: false, shouldIgnoreJid: gate.shouldIgnore,
    auth: { creds: { ...lib.initAuthCreds(), me: { id: "15550100100:1@s.whatsapp.net", lid: "7000:1@lid" } }, keys: { get: async () => ({}), set: async () => {} } } });
  const node = (tag, from) => ({ tag, attrs: { id: "S1", from, type: "text", t: "1750000000", participant: "15550100200@s.whatsapp.net" }, content: [] });
  sock.ws.emit("CB:status", node("status", "status@broadcast")); sock.ws.emit("CB:message", node("message", "120363000000000009@g.us"));
  for (let i = 0; i < 50 && sent.length < 2; i++) await new Promise((r) => setTimeout(r, 50));
  sock.end?.(undefined); await new Promise((r) => setTimeout(r, 100)); process.off("unhandledRejection", stray);
  assert.deepEqual(sent.map((a) => [a.class, a.error]), [["status", undefined], ["message", undefined]]);
});
