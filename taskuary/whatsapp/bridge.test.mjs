import test from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import net from "node:net";
import os from "node:os";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

// The real bridge.mjs, run as its own process, with Baileys swapped for a fake by a resolve hook - no WhatsApp socket is ever
// opened and nothing in the bridge's folder changes (an extra .mjs there would change the code fingerprint Taskuary checks).
const BRIDGE = path.join(path.dirname(fileURLToPath(import.meta.url)), "bridge.mjs");

// What Baileys did on the owner's machine when the laptop woke (2026-10-22): the login completes, its un-awaited CB:success handler
// sends a query, and the socket closes under it - connection.update says "close" and the query rejects with the bare code 1006.
const FAKE = `
import { EventEmitter } from "node:events";
let n = 0;
export const DisconnectReason = { loggedOut: 401, connectionClosed: 428 };
export const useMultiFileAuthState = async () => ({ state: { creds: {}, keys: { set: async () => {} } }, saveCreds: async () => {} });
export const downloadMediaMessage = async () => Buffer.alloc(0);
export const decryptPollVote = () => { throw new Error("no polls here"); };
export default function makeWASocket() {
  const i = ++n, ev = new EventEmitter();
  const sock = { ev, user: { id: "1555000000" + i + ":1@s.whatsapp.net", name: "Fake " + i },
    groupFetchAllParticipating: async () => ({}), resyncAppState: async () => {} };
  const stray = () => new Promise((_, no) => setTimeout(() => no(1006), 5));     // nobody awaits it, as in Baileys
  setTimeout(() => {
    ev.emit("connection.update", { connection: "open" });
    if (i > 1) return;
    setTimeout(() => {
      stray();
      ev.emit("connection.update", { connection: "close",
        lastDisconnect: { error: Object.assign(new Error("Connection Terminated"), { output: { statusCode: 428 } }) } });
      stray();
    }, 50);
  }, 20);
  return sock;
}`;

const freePort = () => new Promise((ok) => { const s = net.createServer().listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => ok(p)); }); });
const status = (port, token) => new Promise((ok) => {
  http.get({ host: "127.0.0.1", port, path: "/status", headers: { "x-bridge-token": token } }, (r) => {
    let b = ""; r.on("data", (c) => (b += c)); r.on("end", () => { try { ok(JSON.parse(b)); } catch { ok(null); } });
  }).on("error", () => ok(null));
});

test("a connection that drops under a pending query reconnects, and the bridge stays up", { timeout: 30_000 }, async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "wa-bridge-test-"));
  const fake = path.join(dir, "fake-baileys.mjs");
  fs.writeFileSync(fake, FAKE);
  const hooks = `export async function resolve(s, c, next) {
    return s === "@whiskeysockets/baileys" ? { url: ${JSON.stringify(pathToFileURL(fake).href)}, shortCircuit: true } : next(s, c); }`;
  const reg = `import { register } from "node:module"; register(${JSON.stringify("data:text/javascript," + encodeURIComponent(hooks))});`;
  const port = await freePort(), token = "test-token";
  const child = spawn(process.execPath, ["--import", "data:text/javascript," + encodeURIComponent(reg), BRIDGE],
    { cwd: dir, env: { ...process.env, WA_BRIDGE_PORT: String(port), WA_BRIDGE_TOKEN: token }, stdio: ["ignore", "pipe", "pipe"] });
  let out = "", exited = null;
  child.stdout.on("data", (c) => (out += c)); child.stderr.on("data", (c) => (out += c));
  child.on("exit", (code) => (exited = code ?? "signal"));
  try {
    let st = null;
    for (let i = 0; i < 100 && exited === null; i++) {          // the first reconnect waits 5s (policy.mjs)
      await new Promise((r) => setTimeout(r, 200));
      st = await status(port, token);
      if (st?.connected && st.me === "Fake 2") break;
    }
    assert.equal(exited, null, `the bridge exited on a dropped connection:\n${out}`);
    assert.equal(st?.me, "Fake 2", `the bridge never reconnected:\n${out}`);
    assert.equal(st.connected, true);
    assert.match(out, /reconnecting in 5s \(attempt 1\)/);
    assert.match(out, /1006/, "the stray rejection is logged, not swallowed");
  } finally {
    if (exited === null) { const gone = new Promise((r) => child.once("exit", r)); child.kill(); await gone; }
    fs.rmSync(dir, { recursive: true, force: true, maxRetries: 5 });     // Windows holds a dead process's cwd a moment
  }
});

// A Baileys that connects and stays up, writing every sendMessage it is handed to sent.jsonl in its folder - a document as its bytes.
const RECORDS = `
import { EventEmitter } from "node:events";
import fs from "node:fs";
export const DisconnectReason = { loggedOut: 401 };
export const useMultiFileAuthState = async () => ({ state: { creds: {}, keys: { set: async () => {} } }, saveCreds: async () => {} });
export const downloadMediaMessage = async () => Buffer.alloc(0);
export const decryptPollVote = () => { throw new Error("no polls here"); };
let n = 0;
export default function makeWASocket() {
  const ev = new EventEmitter();
  const sock = { ev, user: { id: "15550100100:1@s.whatsapp.net", name: "Alex Doyle" }, groupFetchAllParticipating: async () => ({}),
    resyncAppState: async () => {},
    sendMessage: async (jid, content) => {
      fs.appendFileSync("sent.jsonl", JSON.stringify({ jid, ...content, ...(content.document ? { document: content.document.toString("base64") } : {}) }) + "\\n");
      return { key: { id: "OUT" + ++n, remoteJid: jid, fromMe: true } };
    } };
  setTimeout(() => ev.emit("connection.update", { connection: "open" }), 20);
  return sock;
}`;

const post = (port, p, body, headers = {}) => new Promise((ok) => {
  const data = typeof body === "string" ? body : JSON.stringify(body);
  const r = http.request({ host: "127.0.0.1", port, path: p, method: "POST",
    headers: { "content-type": "application/json", "content-length": Buffer.byteLength(data), ...headers } }, (res) => {
    let b = ""; res.on("data", (c) => (b += c));
    res.on("end", () => { try { ok({ code: res.statusCode, body: JSON.parse(b) }); } catch { ok({ code: res.statusCode, body: b }); } });
  });
  r.on("error", (e) => ok({ code: e.code })); r.end(data);
});

test("/send-document sends the very bytes as a WhatsApp document - with the token, never from a page, never past the cap", { timeout: 30_000 }, async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "wa-bridge-test-"));
  const fake = path.join(dir, "fake-baileys.mjs");
  fs.writeFileSync(fake, RECORDS);
  const hooks = `export async function resolve(s, c, next) {
    return s === "@whiskeysockets/baileys" ? { url: ${JSON.stringify(pathToFileURL(fake).href)}, shortCircuit: true } : next(s, c); }`;
  const reg = `import { register } from "node:module"; register(${JSON.stringify("data:text/javascript," + encodeURIComponent(hooks))});`;
  const port = await freePort(), token = "test-token", auth = { "x-bridge-token": token };
  const child = spawn(process.execPath, ["--import", "data:text/javascript," + encodeURIComponent(reg), BRIDGE],
    { cwd: dir, env: { ...process.env, WA_BRIDGE_PORT: String(port), WA_BRIDGE_TOKEN: token }, stdio: ["ignore", "pipe", "pipe"] });
  let out = "", exited = null;
  child.stdout.on("data", (c) => (out += c)); child.stderr.on("data", (c) => (out += c));
  child.on("exit", (code) => (exited = code ?? "signal"));
  try {
    for (let i = 0; i < 100 && exited === null && !(await status(port, token))?.connected; i++) await new Promise((r) => setTimeout(r, 100));
    const bytes = Buffer.from("Account,Debit,Credit\n4000,120.00,\n");
    const doc = { jid: "15550100100@s.whatsapp.net", data: bytes.toString("base64"), mimetype: "text/csv", fileName: "visitor-parking.csv",
      caption: "TQ-0017 · visitor-parking.csv" };
    assert.equal((await post(port, "/send-document", doc)).code, 401, "no token, no send");
    assert.equal((await post(port, "/send-document", doc, { ...auth, origin: "https://page.example" })).code, 403, "never from a web page");
    assert.equal((await post(port, "/send-document", { ...doc, data: "" }, auth)).code, 400);
    const big = await post(port, "/send-document", "{}", { ...auth, "content-length": String(200 * 2 ** 20) });
    assert.ok([413, "ECONNRESET", "EPIPE"].includes(big.code), `an oversized body is refused before it is read: ${JSON.stringify(big)}`);
    const sentOk = await post(port, "/send-document", doc, auth);
    assert.equal(sentOk.code, 200, JSON.stringify(sentOk.body) + out);
    assert.equal(sentOk.body.bytes, bytes.length);
    const sent = fs.readFileSync(path.join(dir, "sent.jsonl"), "utf8").trim().split("\n").map((l) => JSON.parse(l));
    assert.equal(sent.length, 1, "the refused ones sent nothing");
    assert.deepEqual([sent[0].jid, sent[0].fileName, sent[0].mimetype, sent[0].caption], [doc.jid, "visitor-parking.csv", "text/csv", doc.caption]);
    assert.equal(Buffer.from(sent[0].document, "base64").toString(), bytes.toString(), "the very bytes");
  } finally {
    if (exited === null) { const gone = new Promise((r) => child.once("exit", r)); child.kill(); await gone; }
    fs.rmSync(dir, { recursive: true, force: true, maxRetries: 5 });
  }
});

// THE CARD TELLS THE TRUTH (2026-10-23): /status said "connected" from an open socket while chats were turned away, a person written
// to by LID was never heard, and the contact-name sync failed every ten minutes. A Baileys that does what the owner's did: a 1:1 by
// LID from a person picked by NUMBER, a group and a stranger turned away, the owner's own LID heard, the address book's key missing.
const TRUTH = `
import { EventEmitter } from "node:events";
import fs from "node:fs";
export const DisconnectReason = { loggedOut: 401 };
const me = { id: "15550100100:1@s.whatsapp.net", lid: "7000:1@lid", name: "Alex Doyle" };
export const useMultiFileAuthState = async () => ({ state: { creds: { me }, keys: { set: async () => {} } }, saveCreds: async () => {} });
export const downloadMediaMessage = async () => Buffer.alloc(0);
export const decryptPollVote = () => { throw new Error("no polls here"); };
const quiet = () => {};
export const DEFAULT_CONNECTION_CONFIG = { logger: { child: () => ({ info: quiet, warn: quiet, error: quiet, debug: quiet, trace: quiet }) } };
export default function makeWASocket(config) {
  fs.writeFileSync("socket-config.json", JSON.stringify({ fireInitQueries: config.fireInitQueries }));
  const ev = new EventEmitter();
  const sock = { ev, user: me, groupFetchAllParticipating: async () => ({}), resyncAppState: async () => {},
    // Baileys 7.0 keeps the phone <-> LID map itself and asks WhatsApp for a number it lacks; its onWhatsApp answers no LID
    signalRepository: { lidMapping: { getLIDsForPNs: async (pns) => pns.filter((pn) => pn.startsWith("15550100200")).map((pn) => ({ pn, lid: "8000@lid" })) } } };
  setTimeout(() => {
    ev.emit("connection.update", { connection: "open" });
    config.logger.info({ name: "critical_unblock_low", error: "Error: failed to find key" }, "critical_unblock_low blocked on missing key from v3, retrying with snapshot");
    for (const jid of ["120363000000000009@g.us", "9000@lid", "7000:1@lid"]) config.shouldIgnoreJid(jid);
    setTimeout(() => ev.emit("messages.upsert", { type: "notify", messages: [
      { key: { remoteJid: "8000@lid", fromMe: false, id: "IN1" }, message: { conversation: "the export is late" }, pushName: "Ray", messageTimestamp: 1750000000 },
      { key: { remoteJid: "9100@lid", fromMe: true, id: "IN2" }, message: { conversation: "to someone never picked" }, messageTimestamp: 1750000001 }] }), 150);
    // ...and what waited out a dropped connection: WhatsApp hands it over on the reconnect, offline, and Baileys says "append"
    setTimeout(() => ev.emit("messages.upsert", { type: "append", messages: [
      { key: { remoteJid: "8000@lid", fromMe: false, id: "IN3" }, message: { conversation: "sent while the link was down" }, pushName: "Ray", messageTimestamp: 1750000002 }] }), 200);
  }, 20);
  return sock;
}`;

const get = (port, p, token) => new Promise((ok) => {
  http.get({ host: "127.0.0.1", port, path: p, headers: { "x-bridge-token": token } }, (r) => {
    let b = ""; r.on("data", (c) => (b += c)); r.on("end", () => { try { ok(JSON.parse(b)); } catch { ok(null); } });
  }).on("error", () => ok(null));
});

test("/status says how many chats are let in and turned away, when the last message came and what failed; a LID is its number", { timeout: 30_000 }, async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "wa-bridge-test-"));
  const fake = path.join(dir, "fake-baileys.mjs");
  fs.writeFileSync(fake, TRUTH);
  const hooks = `export async function resolve(s, c, next) {
    return s === "@whiskeysockets/baileys" ? { url: ${JSON.stringify(pathToFileURL(fake).href)}, shortCircuit: true } : next(s, c); }`;
  const reg = `import { register } from "node:module"; register(${JSON.stringify("data:text/javascript," + encodeURIComponent(hooks))});`;
  const port = await freePort(), token = "test-token";
  const child = spawn(process.execPath, ["--import", "data:text/javascript," + encodeURIComponent(reg), BRIDGE],
    { cwd: dir, stdio: ["ignore", "pipe", "pipe"], env: { ...process.env, WA_BRIDGE_PORT: String(port), WA_BRIDGE_TOKEN: token,
      WA_BRIDGE_FILTER: JSON.stringify({ allDirect: false, jids: ["15550100200@s.whatsapp.net"] }) } });
  let out = "", exited = null;
  child.stdout.on("data", (c) => (out += c)); child.stderr.on("data", (c) => (out += c));
  child.on("exit", (code) => (exited = code ?? "signal"));
  try {
    let st = null;
    for (let i = 0; i < 100 && exited === null && !((st = await status(port, token))?.lastInboundAt); i++) await new Promise((r) => setTimeout(r, 100));
    await new Promise((r) => setTimeout(r, 300));
    assert.equal(st?.connected, true, out);
    assert.equal(st.admitted, 1);
    assert.equal(st.turnedAway, 3, "the group, a stranger's LID, and the unpicked chat the owner wrote to - never the owner's own LID");
    assert.ok(st.lastInboundAt > 0, "the message from the picked person arrived");
    assert.deepEqual([st.contactSync.failures, st.contactSync.why, st.lastFailure.kind], [1, "missing key", "contacts"]);
    assert.equal(st.loggedOut, false);
    // the props/blocklist/privacy queries timed out (408) on every connect, and nothing reads them (TQ-1251)
    assert.equal(JSON.parse(fs.readFileSync(path.join(dir, "socket-config.json"), "utf8")).fireInitQueries, false);
    assert.ok(st.lidMapped >= 2, "the owner's pair and the looked-up number");
    const { messages, boot } = await get(port, "/messages?after=0", token);
    assert.match(boot, /^[0-9a-f-]{36}$/, "a start-up id: a restarted bridge counts from 0 again, and Taskuary reads all it holds (TQ-1251)");
    assert.deepEqual(messages.map((m) => [m.jid, m.text]), [["15550100200@s.whatsapp.net", "the export is late"],
      ["15550100200@s.whatsapp.net", "sent while the link was down"]],
      "the LID arrives as the number it was picked by; what the owner wrote to an unpicked chat stays out; what waited out a drop comes in");
    const { chats } = await get(port, "/chats", token);
    assert.ok(chats.some((c) => c.jid === "9000@lid" && !c.group), "a turned-away LID can be picked");
  } finally {
    if (exited === null) { const gone = new Promise((r) => child.once("exit", r)); child.kill(); await gone; }
    fs.rmSync(dir, { recursive: true, force: true, maxRetries: 5 });
  }
});

// A bridge that must never reach WhatsApp: the fake marks connected.txt the moment anything calls makeWASocket.
const MARKS = `
import { EventEmitter } from "node:events";
import fs from "node:fs";
export const DisconnectReason = { loggedOut: 401 };
export const useMultiFileAuthState = async () => ({ state: { creds: {}, keys: { set: async () => {} } }, saveCreds: async () => {} });
export const downloadMediaMessage = async () => Buffer.alloc(0);
export const decryptPollVote = () => { throw new Error("no polls here"); };
export default function makeWASocket() {
  fs.writeFileSync("connected.txt", "yes");
  const ev = new EventEmitter();
  setTimeout(() => ev.emit("connection.update", { connection: "open" }), 20);
  return { ev, user: { id: "15550100100:1@s.whatsapp.net", name: "Alex Doyle" }, groupFetchAllParticipating: async () => ({}), resyncAppState: async () => {} };
}`;

// Run bridge.mjs on `port` in `dir` with MARKS for Baileys; resolves {code, out} when it exits, or after `ms` (then killed, code null).
const runBridge = (dir, port, ms = 8000) => new Promise((ok) => {
  const fake = path.join(dir, "fake-baileys.mjs");
  fs.writeFileSync(fake, MARKS);
  const hooks = `export async function resolve(s, c, next) {
    return s === "@whiskeysockets/baileys" ? { url: ${JSON.stringify(pathToFileURL(fake).href)}, shortCircuit: true } : next(s, c); }`;
  const reg = `import { register } from "node:module"; register(${JSON.stringify("data:text/javascript," + encodeURIComponent(hooks))});`;
  const child = spawn(process.execPath, ["--import", "data:text/javascript," + encodeURIComponent(reg), BRIDGE],
    { cwd: dir, env: { ...process.env, WA_BRIDGE_PORT: String(port), WA_BRIDGE_TOKEN: "t" }, stdio: ["ignore", "pipe", "pipe"] });
  let out = "";
  child.stdout.on("data", (c) => (out += c)); child.stderr.on("data", (c) => (out += c));
  const t = setTimeout(() => { child.kill(); }, ms);
  child.on("exit", (code) => { clearTimeout(t); ok({ code, out }); });
});
const until = async (f, ms = 8000) => { for (let i = 0; i < ms / 100 && !f(); i++) await new Promise((r) => setTimeout(r, 100)); return f(); };

// Like Baileys, register the pre-decryption handler inside makeWASocket, before the bridge can
// register its metadata observer. No onWhatsApp lookup or roster happens to know this pair yet.
const INBOUND = `
import { EventEmitter } from "node:events";
export const DisconnectReason = { loggedOut: 401 };
export const useMultiFileAuthState = async () => ({ state: { creds: {}, keys: { set: async () => {} } }, saveCreds: async () => {} });
export const downloadMediaMessage = async () => Buffer.from("synthetic media");
export const decryptPollVote = () => { throw new Error("no polls here"); };
export const normalizeMessageContent = (m) => {
  for (let i = 0; m && i < 5; i++) {
    const inner = m.ephemeralMessage || m.documentWithCaptionMessage;
    if (!inner) break;
    m = inner.message;
  }
  return m;
};
export default function makeWASocket(config) {
  const ev = new EventEmitter(), ws = new EventEmitter();
  ws.on("CB:message", (node) => {
    if (config.shouldIgnoreJid(node.attrs.from)) return;
    ev.emit("messages.upsert", { type: "notify", messages: [{ key: { remoteJid: node.attrs.from, id: node.attrs.id },
      message: { conversation: "first message from the picked number" } }] });
  });
  const sock = { ev, ws, user: { id: "15550100100:1@s.whatsapp.net" },
    groupFetchAllParticipating: async () => ({}), resyncAppState: async () => {} };
  setTimeout(() => {
    ev.emit("connection.update", { connection: "open" });
    ws.emit("CB:message", { attrs: { from: "8000@lid", sender_pn: "15550100200@s.whatsapp.net", id: "FIRST" } });
    ws.emit("CB:message", { attrs: { from: "9000@lid", sender_pn: "15550100999@s.whatsapp.net", id: "STRANGER" } });
    const wrap = (message) => ({ ephemeralMessage: { message } });
    const make = (id, message, jid = "42@g.us") => ({ key: { remoteJid: jid, id }, message, messageTimestamp: 1750000000 });
    ev.emit("messages.upsert", { type: "append", messages: [
      make("TEXT", wrap({ extendedTextMessage: { text: "the group export is ready", contextInfo: { quotedMessage: wrap({ conversation: "which export?" }) } } })),
      make("VOICE", wrap({ audioMessage: { mimetype: "audio/ogg", ptt: true, seconds: 3 } })),
      make("PHOTO", wrap({ imageMessage: { caption: "the chart", mimetype: "image/png" } })),
      make("DOC", wrap({ documentWithCaptionMessage: { message: { documentMessage: { fileName: "export.csv", caption: "the figures", mimetype: "text/csv" } } } })),
      make("CLOSED", wrap({ conversation: "not authorized" }), "99@g.us")
    ] });
  }, 30);
  return sock;
}`;

const withInboundBridge = async (check) => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "wa-inbound-test-"));
  const fake = path.join(dir, "fake-baileys.mjs");
  fs.writeFileSync(fake, INBOUND);
  const hooks = `export async function resolve(s, c, next) {
    return s === "@whiskeysockets/baileys" ? { url: ${JSON.stringify(pathToFileURL(fake).href)}, shortCircuit: true } : next(s, c); }`;
  const reg = `import { register } from "node:module"; register(${JSON.stringify("data:text/javascript," + encodeURIComponent(hooks))});`;
  const port = await freePort(), token = "test-token";
  const child = spawn(process.execPath, ["--import", "data:text/javascript," + encodeURIComponent(reg), BRIDGE],
    { cwd: dir, env: { ...process.env, WA_BRIDGE_PORT: String(port), WA_BRIDGE_TOKEN: token,
      WA_BRIDGE_FILTER: JSON.stringify({ jids: ["15550100200@s.whatsapp.net", "42@g.us"] }) }, stdio: ["ignore", "pipe", "pipe"] });
  let out = "";
  child.stdout.on("data", (c) => (out += c)); child.stderr.on("data", (c) => (out += c));
  try {
    for (let i = 0; i < 100 && !(await status(port, token))?.connected; i++) await new Promise((r) => setTimeout(r, 50));
    assert.equal((await status(port, token))?.connected, true, out);
    for (let i = 0; i < 100 && (await get(port, "/messages", token))?.messages?.length < 4; i++) await new Promise((r) => setTimeout(r, 50));
    await check((await get(port, "/messages", token)).messages, dir);
  } finally {
    if (child.exitCode === null) { const gone = new Promise((r) => child.once("exit", r)); child.kill(); await gone; }
    fs.rmSync(dir, { recursive: true, force: true, maxRetries: 5 });
  }
};

test("the first LID stanza learns its phone number before Baileys decides to discard it", { timeout: 15_000 }, async () => {
  await withInboundBridge(async (messages) => {
    assert.equal(messages.find((m) => m.id === "FIRST")?.jid, "15550100200@s.whatsapp.net");
    assert.ok(!messages.some((m) => m.id === "STRANGER" || m.id === "CLOSED"), "unpicked chats stay closed");
  });
});

test("disappearing group messages retain text, quotes and media through nested envelopes", { timeout: 15_000 }, async () => {
  await withInboundBridge(async (messages, dir) => {
    const byId = Object.fromEntries(messages.map((m) => [m.id, m]));
    assert.equal(byId.TEXT.text, "the group export is ready");
    assert.equal(byId.TEXT.quoted, "which export?");
    assert.equal(byId.VOICE.voice, true); assert.equal(byId.VOICE.seconds, 3);
    assert.equal(byId.PHOTO.text, "the chart"); assert.equal(byId.DOC.text, "the figures");
    assert.equal(byId.DOC.docName, "export.csv");
    for (const [id, field] of [["VOICE", "audio"], ["PHOTO", "image"], ["DOC", "doc"]]) {
      assert.ok(byId[id][field], `${id} has its media`);
      assert.equal(path.dirname(byId[id][field]), path.join(dir, "wa-media"));
      assert.equal(fs.readFileSync(byId[id][field], "utf8"), "synthetic media");
    }
  });
});

// WhatsApp HANDS A MESSAGE OVER AGAIN when its ack was lost (2026-11-10: a burst of MessageCounterError "Key used already or never filled"
// on the owner's own lines, right after a reconnect). libsignal refuses the copy and Baileys only logs it and NACKs - no retry, no event.
// TAKEN was read in this run, BEFORE in the last one (wa-seen.json); LOST never was, so the phone is asked for it and it comes back.
const REPLAY = `
import { EventEmitter } from "node:events";
import fs from "node:fs";
export const DisconnectReason = { loggedOut: 401 };
export const useMultiFileAuthState = async () => ({ state: { creds: {}, keys: { set: async () => {} } }, saveCreds: async () => {} });
export const downloadMediaMessage = async () => Buffer.alloc(0);
export const decryptPollVote = () => { throw new Error("no polls here"); };
const put =(lvl) => (o, msg) => fs.appendFileSync("log.jsonl", JSON.stringify([lvl, o?.key?.id || "", String(msg || o)]) + "\\n");
export const DEFAULT_CONNECTION_CONFIG = { logger: { child: () => ({ info: put("info"), warn: put("warn"), error: put("error"), debug: put("debug") }) } };
export default function makeWASocket(config) {
  const ev = new EventEmitter(), chat = "15550100200@s.whatsapp.net";
  const msg = (id, text) => ({ key: { remoteJid: chat, fromMe: true, id }, message: { conversation: text }, messageTimestamp: 1750000000 });
  const spent = (id) => config.logger.error({ key: { remoteJid: chat, fromMe: true, id },
    err: Object.assign(new Error("Key used already or never filled"), { name: "MessageCounterError" }) }, "failed to decrypt message");
  const sock = { ev, user: { id: "15550100100:1@s.whatsapp.net" }, groupFetchAllParticipating: async () => ({}), resyncAppState: async () => {},
    requestPlaceholderResend: async (key) => { fs.appendFileSync("asked.txt", key.id + "\\n");
      setTimeout(() => ev.emit("messages.upsert", { type: "notify", messages: [msg(key.id, "sent again by the phone")] }), 20); } };
  setTimeout(() => {
    ev.emit("connection.update", { connection: "open" });
    ev.emit("messages.upsert", { type: "notify", messages: [msg("TAKEN", "on my way")] });
    setTimeout(() => { spent("TAKEN"); spent("BEFORE"); spent("LOST"); }, 50);
  }, 20);
  return sock;
}`;

test("a message WhatsApp delivers again is quiet and loses nothing; one never read is asked for again and comes in", { timeout: 30_000 }, async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "wa-bridge-test-"));
  const fake = path.join(dir, "fake-baileys.mjs");
  fs.writeFileSync(fake, REPLAY);
  fs.writeFileSync(path.join(dir, "wa-seen.json"), JSON.stringify(["BEFORE"]));
  const hooks = `export async function resolve(s, c, next) {
    return s === "@whiskeysockets/baileys" ? { url: ${JSON.stringify(pathToFileURL(fake).href)}, shortCircuit: true } : next(s, c); }`;
  const reg = `import { register } from "node:module"; register(${JSON.stringify("data:text/javascript," + encodeURIComponent(hooks))});`;
  const port = await freePort(), token = "test-token";
  const child = spawn(process.execPath, ["--import", "data:text/javascript," + encodeURIComponent(reg), BRIDGE],
    { cwd: dir, stdio: ["ignore", "pipe", "pipe"], env: { ...process.env, WA_BRIDGE_PORT: String(port), WA_BRIDGE_TOKEN: token,
      WA_BRIDGE_FILTER: JSON.stringify({ allDirect: false, jids: ["15550100200@s.whatsapp.net"] }) } });
  let out = "";
  child.stdout.on("data", (c) => (out += c)); child.stderr.on("data", (c) => (out += c));
  try {
    let ms = [];
    for (let i = 0; i < 150 && ms.length < 2; i++) { ms = (await get(port, "/messages", token))?.messages || []; await new Promise((r) => setTimeout(r, 100)); }
    assert.deepEqual(ms.map((m) => [m.id, m.text]), [["TAKEN", "on my way"], ["LOST", "sent again by the phone"]], out);
    const log = fs.readFileSync(path.join(dir, "log.jsonl"), "utf8").trim().split("\n").map((l) => JSON.parse(l));
    assert.deepEqual(log.filter(([lvl]) => lvl === "error").map(([, id]) => id), ["LOST"], "a repeat of a message already taken is not an error");
    assert.deepEqual(log.filter(([lvl]) => lvl === "debug").map(([, id]) => id), ["TAKEN", "BEFORE"], "one debug line each");
    assert.equal(fs.readFileSync(path.join(dir, "asked.txt"), "utf8"), "LOST\n", "only the message never read is asked for");
    assert.match(out, /WhatsApp message LOST could not be read on this computer - asking the phone to send it again/);
    assert.doesNotMatch(out, /message (TAKEN|BEFORE) could not be read/);
    const st = await status(port, token);
    assert.equal(st.unreadable.count, 0, "the message came back: the link reads");
    assert.deepEqual(JSON.parse(fs.readFileSync(path.join(dir, "wa-seen.json"), "utf8")), ["BEFORE", "TAKEN", "LOST"], "kept for the next start");
  } finally {
    if (child.exitCode === null) { const gone = new Promise((r) => child.once("exit", r)); child.kill(); await gone; }
    fs.rmSync(dir, { recursive: true, force: true, maxRetries: 5 });
  }
});

test("a held port is said in one line and exits 98 before WhatsApp is touched", { timeout: 30_000 }, async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "wa-bridge-test-"));
  const port = await freePort(), holder = net.createServer().listen(port, "127.0.0.1");
  await new Promise((r) => holder.once("listening", r));
  try {
    const { code, out } = await runBridge(dir, port);
    assert.equal(code, 98, out); assert.match(out, new RegExp(`EADDRINUSE: port ${port} is in use`));
    assert.ok(!fs.existsSync(path.join(dir, "connected.txt")), "a losing copy never connects with the shared pairing");
  } finally { holder.close(); fs.rmSync(dir, { recursive: true, force: true, maxRetries: 5 }); }
});

test("a pairing a live bridge holds is refused with 75; a lock whose bridge is gone is taken over", { timeout: 30_000 }, async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "wa-bridge-test-"));
  try {
    fs.writeFileSync(path.join(dir, "wa-auth.lock"), String(process.pid));          // this test runner: alive, holding the pairing
    const held = await runBridge(dir, await freePort());
    assert.equal(held.code, 75, held.out); assert.match(held.out, new RegExp(`WA_AUTH_LOCKED: .* bridge pid ${process.pid}`));
    assert.ok(!fs.existsSync(path.join(dir, "connected.txt")), "two bridges never connect with one pairing");
    assert.equal(fs.readFileSync(path.join(dir, "wa-auth.lock"), "utf8"), String(process.pid), "the holder's lock is left alone");
    const gone = spawn(process.execPath, ["-e", ""]); await new Promise((r) => gone.once("exit", r));
    fs.writeFileSync(path.join(dir, "wa-auth.lock"), String(gone.pid));             // a bridge killed with no chance to clean up
    const run = runBridge(dir, await freePort());
    assert.ok(await until(() => fs.existsSync(path.join(dir, "connected.txt"))), "a stale lock does not keep the bridge off WhatsApp");
    assert.notEqual(fs.readFileSync(path.join(dir, "wa-auth.lock"), "utf8"), String(gone.pid));
    await run;
  } finally { fs.rmSync(dir, { recursive: true, force: true, maxRetries: 5 }); }
});

// A COMPUTER RESTART (2026-12-01): the bridge that ran before it never cleared its claim, and its pid now belongs to some other program -
// here this test runner, alive. A claim stamped with an earlier boot is nobody's; one stamped with this boot still holds.
test("a claim left from before the computer restarted does not keep the bridge off WhatsApp, whoever has its pid now", { timeout: 30_000 }, async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "wa-bridge-test-"));
  const booted = Math.round(Date.now() / 1000 - os.uptime());
  try {
    fs.writeFileSync(path.join(dir, "wa-auth.lock"), `${process.pid}@${booted}`);
    const held = await runBridge(dir, await freePort());
    assert.equal(held.code, 75, `a claim from this boot holds:\n${held.out}`);
    fs.writeFileSync(path.join(dir, "wa-auth.lock"), `${process.pid}@${booted - 86_400}`);
    const run = runBridge(dir, await freePort());
    assert.ok(await until(() => fs.existsSync(path.join(dir, "connected.txt"))), "the claim from yesterday's boot is taken over");
    assert.match(fs.readFileSync(path.join(dir, "wa-auth.lock"), "utf8"), /^\d+@\d+$/);
    await run;
  } finally { fs.rmSync(dir, { recursive: true, force: true, maxRetries: 5 }); }
});

test("one pairing copied into two folders runs one bridge: the second names the first and stays off WhatsApp", { timeout: 40_000 }, async () => {
  const [a, b, claims] = [0, 1, 2].map(() => fs.mkdtempSync(path.join(os.tmpdir(), "wa-bridge-test-")));
  const was = process.env.WA_PAIRING_LOCKS;
  process.env.WA_PAIRING_LOCKS = claims;                               // runBridge's children inherit it
  try {
    for (const d of [a, b]) {          // the same login in both: a pairing carried over, or the folder copied
      fs.mkdirSync(path.join(d, "wa-auth"));
      fs.writeFileSync(path.join(d, "wa-auth", "creds.json"), JSON.stringify({ signedIdentityKey: { public: { type: "Buffer", data: "c3ludGhldGlj" } } }));
    }
    const first = runBridge(a, await freePort(), 12_000);
    assert.ok(await until(() => fs.existsSync(path.join(a, "connected.txt"))), "the first bridge connects");
    const holder = Number(fs.readFileSync(path.join(claims, fs.readdirSync(claims)[0]), "utf8").split("@")[0]);   // "<pid>@<boot second>"
    const second = await runBridge(b, await freePort());
    assert.equal(second.code, 75, second.out);
    assert.match(second.out, new RegExp(`WA_AUTH_LOCKED: .* bridge pid ${holder}`));
    assert.ok(!fs.existsSync(path.join(b, "connected.txt")), "never two bridges on one login");
    assert.equal(JSON.parse(fs.readFileSync(path.join(b, "wa-auth.held-by"), "utf8")).pid, holder, "Taskuary is told whom to end");
    await first;                                                       // ended (killed: no chance to clean its claim up)
    const third = runBridge(b, await freePort());
    assert.ok(await until(() => fs.existsSync(path.join(b, "connected.txt"))), "with the first gone, the pairing is this one's");
    assert.ok(!fs.existsSync(path.join(b, "wa-auth.held-by")));
    await third;
  } finally {
    if (was === undefined) delete process.env.WA_PAIRING_LOCKS; else process.env.WA_PAIRING_LOCKS = was;
    for (const d of [a, b, claims]) fs.rmSync(d, { recursive: true, force: true, maxRetries: 5 });
  }
});

// "We lost the names" (2026-11-02): the group roster was asked for once per connect, and a bridge restarted by an update whose one
// ask timed out listed no group at all - every switched-on group a bare id until the next drop. The first ask fails here; the next names it.
const SLOW_GROUPS = `
import { EventEmitter } from "node:events";
export const DisconnectReason = { loggedOut: 401 };
export const useMultiFileAuthState = async () => ({ state: { creds: {}, keys: { set: async () => {} } }, saveCreds: async () => {} });
export const downloadMediaMessage = async () => Buffer.alloc(0);
export const decryptPollVote = () => { throw new Error("no polls here"); };
let asked = 0;
export default function makeWASocket() {
  const ev = new EventEmitter();
  setTimeout(() => ev.emit("connection.update", { connection: "open" }), 20);
  return { ev, user: { id: "15550100100:1@s.whatsapp.net", name: "Alex Doyle" }, resyncAppState: async () => {},
    groupFetchAllParticipating: async () => {
      if (++asked === 1) throw new Error("Timed Out");
      return { "120363000000000007@g.us": { id: "120363000000000007@g.us", subject: "Northwind ops", participants: [{ id: "15550100123@s.whatsapp.net" }] } };
    } };
}`;

test("a group roster ask that times out at connect is asked again, and the groups come back named", { timeout: 30_000 }, async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "wa-bridge-test-"));
  const fake = path.join(dir, "fake-baileys.mjs");
  fs.writeFileSync(fake, SLOW_GROUPS);
  const hooks = `export async function resolve(s, c, next) {
    return s === "@whiskeysockets/baileys" ? { url: ${JSON.stringify(pathToFileURL(fake).href)}, shortCircuit: true } : next(s, c); }`;
  const reg = `import { register } from "node:module"; register(${JSON.stringify("data:text/javascript," + encodeURIComponent(hooks))});`;
  const port = await freePort(), token = "test-token";
  const child = spawn(process.execPath, ["--import", "data:text/javascript," + encodeURIComponent(reg), BRIDGE],
    { cwd: dir, env: { ...process.env, WA_BRIDGE_PORT: String(port), WA_BRIDGE_TOKEN: token, WA_GROUPS_RETRY_MS: "200" }, stdio: ["ignore", "pipe", "pipe"] });
  let out = "", exited = null;
  child.stdout.on("data", (c) => (out += c)); child.stderr.on("data", (c) => (out += c));
  child.on("exit", (code) => (exited = code ?? "signal"));
  try {
    let chats = [];
    for (let i = 0; i < 100 && exited === null && !chats.length; i++) {
      await new Promise((r) => setTimeout(r, 100));
      chats = (await get(port, "/chats", token))?.chats || [];
    }
    assert.deepEqual(chats.map((c) => [c.jid, c.name, c.group]), [["120363000000000007@g.us", "Northwind ops", true]], out);
    assert.match(out, /could not refresh WhatsApp group roster: Timed Out - asking again/);
  } finally {
    if (exited === null) { const gone = new Promise((r) => child.once("exit", r)); child.kill(); await gone; }
    fs.rmSync(dir, { recursive: true, force: true, maxRetries: 5 });
  }
});

// A REPLY QUOTES THE LINE IT ANSWERS (the owner, 2026-11-08): two lines came in on one chat, and each answer goes as a WhatsApp reply to its
// own - from the message the bridge kept, else (a restart) from the words Taskuary sends; a group's line it never saw goes unquoted.
const QUOTES = RECORDS.replace("sendMessage: async (jid, content) => {", "sendMessage: async (jid, content, opts) => {")
  .replace("JSON.stringify({ jid, ...content,", "JSON.stringify({ jid, quoted: opts?.quoted || null, ...content,")
  .replace(`setTimeout(() => ev.emit("connection.update", { connection: "open" }), 20);`, `setTimeout(() => {
    ev.emit("connection.update", { connection: "open" });
    ev.emit("messages.upsert", { type: "notify", messages: ["the export is late", "and the invoice too"].map((t, i) => (
      { key: { remoteJid: "15550100200@s.whatsapp.net", fromMe: false, id: "IN" + (i + 1) }, message: { conversation: t }, pushName: "Ray", messageTimestamp: 1750000000 + i })) });
  }, 20);`);

test("/send with a quote sends it as a reply to that message; an unknown one is quoted from its words, or not at all", { timeout: 30_000 }, async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "wa-bridge-test-"));
  const fake = path.join(dir, "fake-baileys.mjs");
  fs.writeFileSync(fake, QUOTES);
  const hooks = `export async function resolve(s, c, next) {
    return s === "@whiskeysockets/baileys" ? { url: ${JSON.stringify(pathToFileURL(fake).href)}, shortCircuit: true } : next(s, c); }`;
  const reg = `import { register } from "node:module"; register(${JSON.stringify("data:text/javascript," + encodeURIComponent(hooks))});`;
  const port = await freePort(), token = "test-token", auth = { "x-bridge-token": token }, jid = "15550100200@s.whatsapp.net";
  const child = spawn(process.execPath, ["--import", "data:text/javascript," + encodeURIComponent(reg), BRIDGE],
    { cwd: dir, stdio: ["ignore", "pipe", "pipe"], env: { ...process.env, WA_BRIDGE_PORT: String(port), WA_BRIDGE_TOKEN: token,
      WA_BRIDGE_FILTER: JSON.stringify({ allDirect: false, jids: [jid] }) } });
  let out = "", exited = null;
  child.stdout.on("data", (c) => (out += c)); child.stderr.on("data", (c) => (out += c));
  child.on("exit", (code) => (exited = code ?? "signal"));
  try {
    for (let i = 0; i < 100 && exited === null && ((await get(port, "/messages", token))?.messages || []).length < 2; i++) await new Promise((r) => setTimeout(r, 100));
    for (const [quote, t] of [["IN2", "sent the invoice"], ["IN1", "export is on its way"], [{ id: "OLD9", text: "can you call me" }, "calling now"],
      [{ id: "OLD8" }, "no words to quote"], [{ id: "G1", text: "who has the keys" }, "I do"]])
      assert.equal((await post(port, "/send", { jid: quote.id === "G1" ? "120363000000000007@g.us" : jid, text: t, quote }, auth)).code, 200, out);
    assert.equal((await post(port, "/send", { jid, text: "plain" }, auth)).code, 200);
    const sent = fs.readFileSync(path.join(dir, "sent.jsonl"), "utf8").trim().split("\n").map((l) => JSON.parse(l));
    const q = sent.map((s) => s.quoted && [s.quoted.key.id, s.quoted.key.remoteJid, s.quoted.message.conversation]);
    assert.deepEqual(q, [["IN2", jid, "and the invoice too"], ["IN1", jid, "the export is late"], ["OLD9", jid, "can you call me"], null, null, null]);
  } finally {
    if (exited === null) { const gone = new Promise((r) => child.once("exit", r)); child.kill(); await gone; }
    fs.rmSync(dir, { recursive: true, force: true, maxRetries: 5 });
  }
});

// THE OWNER'S OWN REPLY FROM THEIR PHONE (2026-11-08: spoken into a group between the other side's lines, never on the task): a line the
// owner's account sent from another device comes back from /messages as theirs - fromMe, its voice note fetched - and only a line Taskuary
// itself sent through /send is marked Taskuary's, though Baileys hands both over the same way
const OWN = RECORDS.replace("sendMessage: async (jid, content) => {", `sendMessage: async (jid, content) => {
      const echo = "OUT" + (n + 1);
      setTimeout(() => ev.emit("messages.upsert", { type: "append", messages: [
        { key: { remoteJid: jid, fromMe: true, id: echo }, message: { conversation: content.text }, messageTimestamp: 1750000009 }] }), 0);`)
  .replace(`setTimeout(() => ev.emit("connection.update", { connection: "open" }), 20);`, `setTimeout(() => {
    ev.emit("connection.update", { connection: "open" });
    const g = "120363000000000042@g.us", at = (i) => 1750000000 + i;
    ev.emit("messages.upsert", { type: "notify", messages: [
      { key: { remoteJid: g, participant: "8000@lid", fromMe: false, id: "IN1" }, message: { conversation: "is the van booked?" }, pushName: "Ray", messageTimestamp: at(0) },
      { key: { remoteJid: g, participant: "7000@lid", fromMe: true, id: "ME1" }, message: { audioMessage: { mimetype: "audio/ogg; codecs=opus", seconds: 4, ptt: true } }, messageTimestamp: at(1) },
      { key: { remoteJid: g, participant: "7000@lid", fromMe: true, id: "ME2" }, message: { conversation: "for Friday" }, messageTimestamp: at(2) }] });
  }, 20);`);

test("the owner's own lines from their phone come back as theirs, a voice note fetched; only a /send is Taskuary's", { timeout: 30_000 }, async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "wa-bridge-test-"));
  const fake = path.join(dir, "fake-baileys.mjs");
  fs.writeFileSync(fake, OWN);
  const hooks = `export async function resolve(s, c, next) {
    return s === "@whiskeysockets/baileys" ? { url: ${JSON.stringify(pathToFileURL(fake).href)}, shortCircuit: true } : next(s, c); }`;
  const reg = `import { register } from "node:module"; register(${JSON.stringify("data:text/javascript," + encodeURIComponent(hooks))});`;
  const port = await freePort(), token = "test-token", g = "120363000000000042@g.us";
  const child = spawn(process.execPath, ["--import", "data:text/javascript," + encodeURIComponent(reg), BRIDGE],
    { cwd: dir, stdio: ["ignore", "pipe", "pipe"], env: { ...process.env, WA_BRIDGE_PORT: String(port), WA_BRIDGE_TOKEN: token,
      WA_BRIDGE_FILTER: JSON.stringify({ allDirect: false, jids: [g] }) } });
  let out = "", exited = null;
  child.stdout.on("data", (c) => (out += c)); child.stderr.on("data", (c) => (out += c));
  child.on("exit", (code) => (exited = code ?? "signal"));
  const held = async (k) => { for (let i = 0; i < 100 && exited === null; i++) {
    const ms = (await get(port, "/messages", token))?.messages || []; if (ms.length >= k) return ms; await new Promise((r) => setTimeout(r, 100)); } return []; };
  try {
    await held(3);
    assert.equal((await post(port, "/send", { jid: g, text: "Booked for Friday." }, { "x-bridge-token": token })).code, 200, out);
    const ms = await held(4), by = Object.fromEntries(ms.map((m) => [m.id, m]));
    assert.deepEqual(ms.map((m) => m.id), ["IN1", "ME1", "ME2", "OUT1"], out);
    assert.deepEqual(["IN1", "ME1", "ME2", "OUT1"].map((i) => [by[i].fromMe, by[i].taskuary]), [[false, false], [true, false], [true, false], [true, true]]);
    assert.ok(by.ME1.audio && by.ME1.voice && by.ME1.jid === g, "the owner's own voice note is fetched, in its group");
    assert.equal(by.ME2.text, "for Friday");
  } finally {
    if (exited === null) { const gone = new Promise((r) => child.once("exit", r)); child.kill(); await gone; }
    fs.rmSync(dir, { recursive: true, force: true, maxRetries: 5 });
  }
});

// Run bridge.mjs in `dir` with `src` for Baileys; stop() ends it the way a shutdown or a restart does - killed, no chance to clean up.
const launch = (dir, src, env = {}) => {
  const fake = path.join(dir, "fake-baileys.mjs");
  fs.writeFileSync(fake, src);
  const hooks = `export async function resolve(s, c, next) {
    return s === "@whiskeysockets/baileys" ? { url: ${JSON.stringify(pathToFileURL(fake).href)}, shortCircuit: true } : next(s, c); }`;
  const reg = `import { register } from "node:module"; register(${JSON.stringify("data:text/javascript," + encodeURIComponent(hooks))});`;
  const child = spawn(process.execPath, ["--import", "data:text/javascript," + encodeURIComponent(reg), BRIDGE],
    { cwd: dir, stdio: ["ignore", "pipe", "pipe"], env: { ...process.env, WA_BRIDGE_TOKEN: "test-token", ...env } });
  const run = { out: "", exited: null };
  child.stdout.on("data", (c) => (run.out += c)); child.stderr.on("data", (c) => (run.out += c));
  child.on("exit", (code) => (run.exited = code ?? "signal"));
  run.stop = async () => { if (run.exited === null) { const gone = new Promise((r) => child.once("exit", r)); child.kill("SIGKILL"); await gone; } };
  return run;
};

// THE OWNER'S GROUP, 2026-12-01: a short line, then a minute later a link and an .html file - and none of it "hit my system". The bridge
// read them (acknowledged to WhatsApp, which never hands them over again) and was ended before Taskuary took them: a restart, an update,
// the computer shutting down while Taskuary was closed. The file's download failed too, which used to drop a caption-less file whole.
const GROUP = `
import { EventEmitter } from "node:events";
export const DisconnectReason = { loggedOut: 401 };
export const useMultiFileAuthState = async () => ({ state: { creds: {}, keys: { set: async () => {} } }, saveCreds: async () => {} });
export const downloadMediaMessage = async () => { throw new Error("media host refused: 403"); };
export const decryptPollVote = () => { throw new Error("no polls here"); };
export default function makeWASocket() {
  const ev = new EventEmitter(), g = "120363000000000077@g.us", from = { remoteJid: g, participant: "15550100321@s.whatsapp.net", fromMe: false };
  setTimeout(() => {
    ev.emit("connection.update", { connection: "open" });
    if (process.env.FAKE_QUIET) return;
    ev.emit("messages.upsert", { type: "notify", messages: [
      { key: { ...from, id: "G1" }, message: { conversation: "numbers for the board, see below" }, pushName: "Erin Blake", messageTimestamp: 1750000000 }] });
    setTimeout(() => ev.emit("messages.upsert", { type: "notify", messages: [
      { key: { ...from, id: "G2" }, message: { extendedTextMessage: { text: "https://portal.example/board" } }, pushName: "Erin Blake", messageTimestamp: 1750000060 },
      { key: { ...from, id: "G3" }, message: { documentMessage: { fileName: "board-pack.html", mimetype: "text/html" } }, pushName: "Erin Blake",
        messageTimestamp: 1750000061 }] }), 50);
  }, 20);
  return { ev, user: { id: "15550100100:1@s.whatsapp.net", name: "Alex Doyle" }, groupFetchAllParticipating: async () => ({}), resyncAppState: async () => {} };
}`;

test("what the bridge read and Taskuary had not taken outlives the bridge; a file it could not fetch is said, not dropped", { timeout: 40_000 }, async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "wa-bridge-test-"));
  const g = "120363000000000077@g.us", filter = JSON.stringify({ allDirect: false, jids: [g] });
  const msgs = async (port, q, k) => { for (let i = 0; i < 100; i++) {
    const r = await get(port, `/messages?${q}`, "test-token"); if ((r?.messages || []).length >= k) return r; await new Promise((ok) => setTimeout(ok, 100)); } return null; };
  let first, second;
  try {
    const p1 = await freePort();
    first = launch(dir, GROUP, { WA_BRIDGE_PORT: String(p1), WA_BRIDGE_FILTER: filter });
    const all = await msgs(p1, "after=0", 3);
    assert.ok(all, `the bridge never held the group's three messages:\n${first.out}`);
    const by = Object.fromEntries(all.messages.map((m) => [m.id, m]));
    assert.deepEqual(by.G3.missed, ["file"], "a file whose download failed says so");
    assert.equal(by.G3.docName, "board-pack.html");
    // Taskuary took the first line and confirmed it on its next poll - "after" its number, with this bridge's boot. A number from another
    // boot confirms nothing.
    await get(p1, `/messages?after=${by.G2.seq}&boot=another-bridge`, "test-token");
    await get(p1, `/messages?after=${by.G1.seq}&boot=${all.boot}`, "test-token");
    await first.stop();                                            // ...and the bridge ended before it took the rest
    const p2 = await freePort();
    second = launch(dir, GROUP, { WA_BRIDGE_PORT: String(p2), WA_BRIDGE_FILTER: filter, FAKE_QUIET: "1" });
    const again = await msgs(p2, "after=0", 2);
    assert.ok(again, `nothing came back after the restart:\n${second.out}`);
    assert.notEqual(again.boot, all.boot, "a new bridge, so Taskuary reads it from the start");
    assert.deepEqual(again.messages.map((m) => [m.id, m.jid, m.group, m.name]), [["G2", g, true, "Erin Blake"], ["G3", g, true, "Erin Blake"]],
      "only what was not taken, in order, under its group");
    assert.deepEqual(again.messages.map((m) => m.seq), [1, 2]);
    assert.equal(again.messages[0].text, "https://portal.example/board");
    // ...and once this bridge's boot confirms them, a third start holds nothing
    await get(p2, `/messages?after=2&boot=${again.boot}`, "test-token");
    assert.deepEqual(JSON.parse(fs.readFileSync(path.join(dir, "wa-inbox.json"), "utf8")), []);
  } finally {
    await first?.stop(); await second?.stop();
    fs.rmSync(dir, { recursive: true, force: true, maxRetries: 5 });
  }
});

// THE LOGIN WHATSAPP REFUSED (2026-12-01: "stopped reconnecting - restarting it" every 13 minutes all afternoon, then "link dropped (Connection
// Failure)"). Every connect logged in as the web version baked into the pinned Baileys; this one is refused with 405 until the current
// version is asked for. The bridge asks at connect, asks again when a login is refused, says the code, and keeps trying.
const REFUSED = `
import { EventEmitter } from "node:events";
import fs from "node:fs";
export const DisconnectReason = { loggedOut: 401 };
export const useMultiFileAuthState = async () => ({ state: { creds: {}, keys: { set: async () => {} } }, saveCreds: async () => {} });
export const downloadMediaMessage = async () => Buffer.alloc(0);
export const decryptPollVote = () => { throw new Error("no polls here"); };
export const DEFAULT_CONNECTION_CONFIG = { version: [2, 3000, 1000] };
let asked = 0;
export const fetchLatestWaWebVersion = async () => ({ version: [2, 3000, 1000 + ++asked], isLatest: true });
export default function makeWASocket(config) {
  fs.appendFileSync("versions.txt", JSON.stringify(config.version || null) + "\\n");
  const ev = new EventEmitter(), refused = !config.version || config.version[2] < 1002;
  setTimeout(() => ev.emit("connection.update", refused
    ? { connection: "close", lastDisconnect: { error: Object.assign(new Error("Connection Failure"), { output: { statusCode: 405 } }) } }
    : { connection: "open" }), 20);
  return { ev, user: { id: "15550100100:1@s.whatsapp.net", name: "Alex Doyle" }, groupFetchAllParticipating: async () => ({}), resyncAppState: async () => {} };
}`;

test("a login WhatsApp refuses for its version is retried as the current version, and the reason carries its code", { timeout: 30_000 }, async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "wa-bridge-test-"));
  const port = await freePort(), run = launch(dir, REFUSED, { WA_BRIDGE_PORT: String(port) });
  try {
    let st = null, said = "";
    for (let i = 0; i < 100 && run.exited === null && !st?.connected; i++) {
      await new Promise((r) => setTimeout(r, 200));
      st = await status(port, "test-token");
      said ||= st?.reconnect?.reason || "";
    }
    assert.equal(st?.connected, true, `never connected:\n${run.out}`);
    assert.equal(said, "Connection Failure (405)");
    const versions = fs.readFileSync(path.join(dir, "versions.txt"), "utf8").trim().split("\n").map((l) => JSON.parse(l));
    assert.deepEqual(versions, [[2, 3000, 1001], [2, 3000, 1002]], "the refused login asked for the current version again");
  } finally { await run.stop(); fs.rmSync(dir, { recursive: true, force: true, maxRetries: 5 }); }
});

// BAILEYS 7.0 NAMES A PERSON'S OTHER FORM IN NEW PLACES (2026-12-02, the pin moved from 6.7.24 for WhatsApp's current protocol): a message
// key's participantAlt (group) / remoteJidAlt (direct chat), a contact's and a group participant's phoneNumber, and "lid-mapping.update"
// for every pair it learns (chats.phoneNumberShare is gone). People picked by NUMBER who write by LID are heard under that number.
const SEVEN = `
import { EventEmitter } from "node:events";
export const DisconnectReason = { loggedOut: 401 };
export const useMultiFileAuthState = async () => ({ state: { creds: {}, keys: { set: async () => {} } }, saveCreds: async () => {} });
export const downloadMediaMessage = async () => Buffer.alloc(0);
export const decryptPollVote = () => { throw new Error("no polls here"); };
export default function makeWASocket() {
  const ev = new EventEmitter(), g = "120363000000000088@g.us";
  const msg = (key, text) => ({ key: { fromMe: false, ...key }, message: { conversation: text }, pushName: "x", messageTimestamp: 1750000000 });
  setTimeout(() => {
    ev.emit("connection.update", { connection: "open" });
    ev.emit("contacts.upsert", [{ id: "8200@lid", phoneNumber: "15550100400@s.whatsapp.net", name: "Paula Vance" }]);
    ev.emit("lid-mapping.update", { lid: "8300@lid", pn: "15550100500@s.whatsapp.net" });
    ev.emit("messages.upsert", { type: "notify", messages: [
      msg({ remoteJid: g, participant: "8100@lid", participantAlt: "15550100321@s.whatsapp.net", id: "S1" }, "minutes from Tuesday attached"),
      msg({ remoteJid: "8200@lid", id: "S2" }, "known by the address book"),
      msg({ remoteJid: "8300@lid", id: "S3" }, "known by a mapping WhatsApp sent"),
      msg({ remoteJid: "8400@lid", remoteJidAlt: "15550100600@s.whatsapp.net", id: "S4" }, "known by its own key")] });
  }, 20);
  return { ev, user: { id: "15550100100:1@s.whatsapp.net", name: "Alex Doyle" }, resyncAppState: async () => {},
    groupFetchAllParticipating: async () => ({ [g]: { id: g, subject: "Board", participants: [{ id: "8700@lid", phoneNumber: "15550100700@s.whatsapp.net" }] } }) };
}`;

test("Baileys 7.0's LID fields: a key's Alt, a contact's and a participant's phoneNumber, and lid-mapping.update all let a picked number in", { timeout: 30_000 }, async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "wa-bridge-test-"));
  const g = "120363000000000088@g.us", port = await freePort(), pns = ["400", "500", "600"].map((n) => `15550100${n}@s.whatsapp.net`);
  const run = launch(dir, SEVEN, { WA_BRIDGE_PORT: String(port), WA_BRIDGE_FILTER: JSON.stringify({ allDirect: false, jids: [g, ...pns] }) });
  try {
    let r = null;
    for (let i = 0; i < 50 && run.exited === null && (r?.messages || []).length < 4; i++) {
      await new Promise((ok) => setTimeout(ok, 200));
      r = await get(port, "/messages?after=0", "test-token");
    }
    assert.deepEqual((r?.messages || []).map((m) => [m.id, m.jid]), [["S1", g], ["S2", pns[0]], ["S3", pns[1]], ["S4", pns[2]]], run.out);
    const s1 = r.messages[0];
    assert.deepEqual([s1.sender, s1.senderAlt, s1.group], ["8100@lid", "15550100321@s.whatsapp.net", true], "a group member's number rides beside their LID");
    assert.equal(r.messages[3].senderAlt, "15550100600@s.whatsapp.net");
    assert.ok((await status(port, "test-token")).lidMapped >= 5, "the participant's pair is learned from the roster too");
  } finally { await run.stop(); fs.rmSync(dir, { recursive: true, force: true, maxRetries: 5 }); }
});
