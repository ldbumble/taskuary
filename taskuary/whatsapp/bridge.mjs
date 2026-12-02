// The WhatsApp bridge: Baileys (WhatsApp Web protocol) on one side, a tiny localhost HTTP
// API on the other. Taskuary polls GET /messages and posts replies to POST /send (a file: /send-document) - it never
// loads Baileys itself, so the heavy dependency lives here, behind its own `npm install`.
//
//   cd taskuary/whatsapp
//   npm install
//   node bridge.mjs                 pair by QR (printed here), or:
//   node bridge.mjs --phone 15551234567   pair by code (enter it under Linked devices)
//
// Auth persists in ./wa-auth, so pairing is a one-time step. The bridge keeps the last
// MAX_KEPT messages in memory with a sequence number; Taskuary remembers where it got to.
import http from "node:http";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import makeWASocket, { useMultiFileAuthState, DisconnectReason, downloadMediaMessage } from "@whiskeysockets/baileys";
import * as WA from "@whiskeysockets/baileys";          // DEFAULT_CONNECTION_CONFIG, read without requiring it (health.tap)
import { createChatGate, createLidMap, nextReconnect, user, wantsMedia } from "./policy.mjs";
import { createChatRoster } from "./roster.mjs";
import { createHealth } from "./health.mjs";
import { createPolls, pollValues } from "./poll.mjs";
import crypto from "node:crypto";

// Voice notes are saved beside the bridge and handed to Taskuary as a PATH (same machine); it
// transcribes them if a voice connector exists and files them with the reason if not. A
// message with no text used to be dropped here, so a voice note simply never existed.
const MEDIA_DIR = path.resolve("wa-media");

const PORT = Number(process.env.WA_BRIDGE_PORT || 8977);
// Taskuary mints this when it starts the bridge (wabridge.token) and sends it on every request.
// Without it any process on the machine could POST /send; with an Origin header, any web PAGE
// could - a cross-site POST to 127.0.0.1 is a "simple request" browsers let through.
const TOKEN = process.env.WA_BRIDGE_TOKEN || "";
const PHONE = (process.argv.includes("--phone") && process.argv[process.argv.indexOf("--phone") + 1]) || "";
const MAX_KEPT = 500;
const GROUPS_RETRY_MS = Number(process.env.WA_GROUPS_RETRY_MS || 15000);   // the first wait before asking for the groups again; doubles
const RELEASE_MS = Number(process.env.WA_RELEASE_MS || 5000);              // how often Baileys' held events are looked at (connect: release)
// the fingerprint of this code, as Taskuary computes it off disk (wabridge.code): a bridge older than the files
// is replaced at startup instead of adopted - the running copy is detached and outlives an update
const CODE = crypto.createHash("sha1").update(Buffer.concat(fs.readdirSync(path.dirname(fileURLToPath(import.meta.url)))
  .filter((f) => f.endsWith(".mjs") && !f.endsWith(".test.mjs")).sort()
  .map((f) => fs.readFileSync(path.join(path.dirname(fileURLToPath(import.meta.url)), f))))).digest("hex").slice(0, 12);

let sock = null, connected = false, me = "", meJid = "", qr = "", pairingCode = "", seq = 0;
// a new id each start: `seq` counts from 0 again, and Taskuary (messengers.poll_whatsapp) reads all this one holds rather than "after" the last one's number
const BOOT = crypto.randomUUID();
const messages = [];                       // { seq, id, jid, chat, name, text, ts, fromMe }
// WHAT TASKUARY HAS NOT TAKEN YET OUTLIVES THE BRIDGE (2026-12-01: a group's messages "never hit my system"; "when they restart their
// computers the whatsapp thing drops"). A message is acknowledged to WhatsApp - and its id kept in wa-seen.json - the moment it is read
// here, so WhatsApp never hands it over again; it lived only in `messages` until Taskuary polled. A bridge that ended in between - the
// computer shut down while Taskuary was closed, an update restarting the bridge, the link watchdog's restart - took it with it. Every
// message Taskuary has not confirmed is kept in wa-inbox.json beside the pairing, and a bridge that starts holds them again, under its
// new BOOT; Taskuary confirms what it took by asking /messages "after" a number with this bridge's boot.
const INBOX = path.resolve("wa-inbox.json");
let taken = 0;                             // the highest seq Taskuary has confirmed it took (by `after`, with this BOOT)
const keepInbox = () => {
  try { fs.writeFileSync(INBOX + ".tmp", JSON.stringify(messages.filter((m) => m.seq > taken))); fs.renameSync(INBOX + ".tmp", INBOX); }
  catch (e) { console.log("could not keep the messages not yet taken:", e?.message || e); }
};
const hold = (m) => { messages.push({ ...m, seq: ++seq }); while (messages.length > MAX_KEPT) messages.shift(); keepInbox(); };
try {
  const left = JSON.parse(fs.readFileSync(INBOX, "utf8"));
  for (const m of Array.isArray(left) ? left : []) if (m?.id) hold(m);
  if (messages.length) console.log(`${messages.length} message(s) the last bridge read and Taskuary had not taken yet - held again`);
} catch { /* none kept */ }
const taskuarySent = new Set();             // ids sent through localhost /send, never user prompts
// THE MESSAGE A REPLY ANSWERS, as Baileys quotes it (sendMessage's `quoted`): the last MAX_KEPT by id, so a reply from Taskuary reads on the
// phone as an answer to that very line (the owner, 2026-11-08: two answers in one chat, neither said which message it was for)
const originals = new Map();
const remember = (m) => { if (!m?.key?.id || !m.message) return;
  originals.delete(m.key.id); originals.set(m.key.id, { key: m.key, message: m.message });
  while (originals.size > MAX_KEPT) originals.delete(originals.keys().next().value); };
// ...and one that rotated out (or came before a restart) is quoted from the words Taskuary kept of it - a direct chat's line, whose author
// is the chat; a group's needs its author, so it goes unquoted, as does one with no words. Never a reason to fail the send
const quoting = (jid, q) => {
  const id = typeof q === "string" ? q : q?.id;
  if (!id) return undefined;
  const kept = originals.get(id) || messages.find((m) => m.id === id && m.key);
  if (kept?.message) return kept;
  if (kept?.key) return { key: kept.key, message: { conversation: String(kept.text || q?.text || "") } };
  const said = String(q?.text || "").slice(0, 1000);
  return said && !String(jid).endsWith("@g.us") ? { key: { remoteJid: jid, id, fromMe: false }, message: { conversation: said } } : undefined;
};
const lids = createLidMap();                 // phone <-> LID, so a person picked by number is heard when WhatsApp writes by LID
const chatGate = createChatGate(undefined, lids);
const chatRoster = createChatRoster({ canon: chatGate.canonical, alt: lids.alt });   // JIDs/names/recency only; never message bodies
// EVERY MESSAGE ID THE BRIDGE HAS READ, kept on disk beside the pairing: WhatsApp hands a message over again when its ack was lost to a
// dropped connection or a restart, and libsignal refuses the copy - the key was spent on the first one ("Key used already or never
// filled"). A copy of a message already taken is expected and quiet; one never taken is a real loss (health.mjs).
const SEEN = path.resolve("wa-seen.json"), SEEN_MAX = 5000;
const seen = new Set((() => { try { return JSON.parse(fs.readFileSync(SEEN, "utf8")); } catch { return []; } })());
const saw = (ids) => {
  if (!ids.some((id) => !seen.has(id))) return;
  for (const id of ids) { seen.delete(id); seen.add(id); }
  while (seen.size > SEEN_MAX) seen.delete(seen.values().next().value);
  try { fs.writeFileSync(SEEN + ".tmp", JSON.stringify([...seen])); fs.renameSync(SEEN + ".tmp", SEEN); }
  catch (e) { console.log("could not keep the read message ids:", e?.message || e); }
};
// ...and one never taken is asked for again. Baileys sends its own retry receipt for most failures, but a spent key it only refuses
// (messages-recv: NACK, no retry, no event) - so the owner's phone is asked to send that message once more, as Baileys does for one
// that arrives "unavailable" (requestPlaceholderResend). What comes back arrives as an ordinary message with the same id.
const askAgain = (key, spent) => {
  console.error(`WhatsApp message ${key?.id || "?"} could not be read on this computer${spent ? " - asking the phone to send it again" : ""}`);
  if (!spent || !key?.id || !sock?.requestPlaceholderResend) return;
  sock.requestPlaceholderResend(key).catch((e) => console.log("could not ask the phone for the message again:", e?.message || e));
};
const health = createHealth(undefined, {    // the facts the card's status line reads off /status
  known: (k) => seen.has(k?.id) || (!!k?.remoteJid && !chatGate.admits(k.remoteJid)), unreadable: askAgain });
const waLogger = health.tap(WA.DEFAULT_CONNECTION_CONFIG?.logger?.child?.({}));
let loggedOut = false;
const polls = createPolls();                 // the newest poll per chat and its secret: what opens a vote
try {
  if (process.env.WA_BRIDGE_FILTER) chatGate.configure(JSON.parse(process.env.WA_BRIDGE_FILTER));
} catch (e) { console.error("invalid WA_BRIDGE_FILTER; keeping every chat closed:", e?.message || e); }
let reconnectTimer = null, reconnectAttempt = 0, reconnectAt = 0, reconnectPaused = false;
let openedAt = 0, lastDisconnect = "";

// A DROPPED CONNECTION IS NOT A CRASH (2026-10-22). Baileys answers a finished login with an async handler nobody awaits
// (CB:success -> sendPassiveIq("active")); when the socket closes under that query - a laptop waking, the Wi-Fi changing - the
// query rejects with the bare close code 1006 and no one catches it. Node exits on an unhandled rejection, so the bridge died a
// moment after it had scheduled its own reconnect, and nothing brought it back. The close itself still reaches connection.update,
// which reconnects with backoff; this only keeps a stray rejection from killing the process. A thrown exception stays fatal - that
// is a bug here, not the network - and Taskuary starts a bridge that has died (wabridge.supervise).
process.on("unhandledRejection", (reason) => {
  console.error("ignored a stray rejection - the connection's own close drives the reconnect:", reason?.stack || reason);
});

// ONE BRIDGE PER PAIRING (#269). Taskuary moves the bridge to another port when a program it cannot name holds 8977 - and that
// program may be an old bridge of ours whose command line Windows would not show. Two copies connected with one wa-auth knock each
// other off WhatsApp in turn ("connection replaced"), so the pairing is claimed before connecting: wa-auth.lock holds the pid of
// the bridge using it, and a second copy finds that pid alive, says so and exits 75. A lock whose bridge is gone (killed with no
// chance to clean up) is taken over; a pid since reused by another program Taskuary sees by its command line and clears.
const LOCK = path.resolve("wa-auth.lock");
const alive = (pid) => { try { process.kill(pid, 0); return true; } catch (e) { return e?.code === "EPERM"; } };
// ...STAMPED WITH WHEN THE COMPUTER STARTED (2026-12-01). A bridge ended by a shutdown never clears its claim, and after the restart Windows
// hands its pid to some other program soon enough - which "alive" took for the old bridge: the new one exited 75 and stayed off WhatsApp
// until Taskuary could name that program. A claim from before this boot is nobody's, whoever has its pid now. "<pid>@<boot second>";
// a bare pid (an older bridge's claim) is judged by its pid alone.
const BOOTED = Math.round(Date.now() / 1000 - os.uptime());
const claim = (file) => {
  for (let i = 0; i < 3; i++) {
    try {
      fs.writeFileSync(file, `${process.pid}@${BOOTED}`, { flag: "wx" });
      process.on("exit", () => { try { if (Number(fs.readFileSync(file, "utf8").split("@")[0]) === process.pid) fs.unlinkSync(file); } catch {} });
      return 0;
    } catch (e) {
      if (e?.code !== "EEXIST") throw e;
      let held = 0, booted = 0;
      try { [held, booted] = fs.readFileSync(file, "utf8").trim().split("@").map((x) => Number(x) || 0); } catch {}
      // the boot second moves only as far as the clock is corrected; a boot before this one is at least its own uptime away
      const before = booted && Math.abs(booted - BOOTED) > 300;
      if (held && held !== process.pid && !before && alive(held)) return held;
      fs.rmSync(file, { force: true });
    }
  }
  return -1;
};
// ...AND PER PAIRING, NOT PER FOLDER (2026-11-10). wa-auth.lock sits in the folder the bridge runs in, and a pairing copied to another
// folder (carried over from the package folder, or the folder copied by hand) is the same login: a bridge left running there connected
// beside the new one, each spending message keys the other's copy of the session still expects. The pairing is named by its identity
// key (creds.json) and claimed in one place for the whole user; a second claimant says who holds it in wa-auth.held-by, where Taskuary
// (wabridge._unlock) reads it and ends that bridge when it can prove it is one of ours.
const PAIRINGS = process.env.WA_PAIRING_LOCKS || path.join(os.tmpdir(), "taskuary-wa-pairings");
const pairingId = () => {
  try {
    const k = JSON.parse(fs.readFileSync(path.resolve("wa-auth", "creds.json"), "utf8"))?.signedIdentityKey?.public;
    return k ? crypto.createHash("sha1").update(JSON.stringify(k)).digest("hex").slice(0, 16) : "";
  } catch { return ""; }       // not paired yet: a fresh identity no other folder has
};
const lockPairing = () => {
  const held = claim(LOCK), id = held ? "" : pairingId();
  if (held || !id) return held;
  fs.mkdirSync(PAIRINGS, { recursive: true });
  const file = path.join(PAIRINGS, `${id}.lock`), other = claim(file);
  if (other > 0) fs.writeFileSync(path.resolve("wa-auth.held-by"), JSON.stringify({ pid: other, lock: file }));
  else fs.rmSync(path.resolve("wa-auth.held-by"), { force: true });
  return other;
};
for (const sig of ["SIGTERM", "SIGINT"]) process.on(sig, () => process.exit(0));     // so the lock goes with a plain stop

// Disappearing messages and captioned documents arrive inside envelopes, including nested ones.
// Read the same content Baileys downloads; otherwise the bridge forwards an empty message that Python drops.
const content = (m) => WA.normalizeMessageContent?.(m) || m || {};
const text = (m) => {
  m = content(m);
  return m.conversation || m.extendedTextMessage?.text
    || m.imageMessage?.caption || m.videoMessage?.caption || m.documentMessage?.caption || "";
};
const context = (m) => Object.values(content(m)).find((v) => v?.contextInfo)?.contextInfo;
// WhatsApp names one person twice: by phone in a direct chat and, in a group, often by LID. Whichever form the key's
// sender is not, Baileys may carry beside it - sent on as `senderAlt`, so Taskuary knows the group member it answered
// for weeks is the person it talks with directly, not a stranger (2026-10-20).
const senderAlt = (k) => {
  const s = k.participant || k.remoteJid || "";
  return [k.participantPn, k.participantLid, k.senderPn, k.senderLid].find((x) => x && x !== s) || "";
};

const reconnectStatus = () => ({
  attempt: reconnectAttempt, paused: reconnectPaused, at: reconnectAt, reason: lastDisconnect
});

function scheduleReconnect(reason) {
  if (reconnectTimer || reconnectPaused) return;
  lastDisconnect = String(reason || "connection closed").slice(0, 160);
  const decision = nextReconnect(reconnectAttempt, openedAt ? Date.now() - openedAt : 0);
  openedAt = 0;
  reconnectAttempt = decision.attempt;
  reconnectAt = Date.now() + decision.delayMs;
  console.log(`reconnecting in ${Math.ceil(decision.delayMs / 1000)}s (attempt ${reconnectAttempt})...`);
  reconnectTimer = setTimeout(() => {
    reconnectTimer = null;
    reconnectAt = 0;
    connect().catch((e) => {
      console.error("reconnect failed:", e?.message || e);
      scheduleReconnect(e?.message || e);
    });
  }, decision.delayMs);
}

// the owner's own addresses, both forms: always heard at the gate (policy.mjs setSelf), and one person in the map
const learnSelf = (...jids) => { chatGate.setSelf(jids.filter(Boolean)); lids.learn(...jids.filter(Boolean).slice(0, 2)); };
const learnContact = (c = {}) => { lids.learn(c.id, c.lid); lids.learn(c.id, c.jid); lids.learn(c.lid, c.jid); };
// A NUMBER THE OWNER PICKED, ASKED FOR ITS LID. WhatsApp writes most 1:1 chats to a LID now; a person saved as a source by phone
// was never let in. onWhatsApp(number) answers with both forms in Baileys 6.7 - asked on connect and whenever the list changes.
const lookupLids = (s) => {
  const pns = chatGate.snapshot().jids.map(user).filter((j) => j.endsWith("@s.whatsapp.net") && !lids.alt(j)).slice(0, 50);
  if (!pns.length || s !== sock || !connected || typeof s.onWhatsApp !== "function") return;
  s.onWhatsApp(...pns).then((rows) => { for (const r of rows || []) lids.learn(r.jid, r.lid); })
    .catch((e) => console.log("could not look up WhatsApp LIDs:", e?.message || e));
};

// THE WHATSAPP WEB VERSION THE BRIDGE LOGS IN AS (2026-12-01). Baileys is pinned to an exact release (wabridge._pins), and with it the
// web-client version baked into that release; once WhatsApp stops taking that version it refuses the login ("Connection Failure", 405)
// on every connect, on every machine running the pin - all reconnects fail alike. The current one is asked for at connect (WhatsApp Web's
// own, else Baileys' published one), kept a few hours, asked again at once when a login is refused, and the baked-in one serves offline.
const VERSION_TTL_MS = 6 * 3600_000;
let waVersion, waVersionAt = 0;
const newer = (a, b) => { for (let i = 0; i < 3; i++) if ((a[i] || 0) !== (b?.[i] || 0)) return (a[i] || 0) > (b?.[i] || 0); return false; };
async function loginVersion() {
  if (waVersionAt && Date.now() - waVersionAt < VERSION_TTL_MS) return waVersion;
  const built = WA.DEFAULT_CONNECTION_CONFIG?.version;
  waVersionAt = Date.now(); waVersion = undefined;
  for (const ask of [WA.fetchLatestWaWebVersion, WA.fetchLatestBaileysVersion].filter((f) => typeof f === "function")) {
    try {
      const r = await ask({ timeout: 8000 });
      if (r?.isLatest && Array.isArray(r.version) && r.version.length === 3) {
        if (newer(r.version, built)) { waVersion = r.version; console.log(`logging in as WhatsApp Web ${r.version.join(".")}`); }
        break;
      }
    } catch (e) { console.log("could not ask for the current WhatsApp Web version:", e?.message || e); }
  }
  return waVersion;
}

async function connect() {
  const { state, saveCreds } = await useMultiFileAuthState("wa-auth");
  learnSelf(state.creds?.me?.id, state.creds?.me?.lid);
  const version = await loginVersion();
  const thisSock = makeWASocket({
    ...(waLogger ? { logger: waLogger } : {}),
    ...(version ? { version } : {}),
    auth: state,
    printQRInTerminal: false,
    markOnlineOnConnect: false,
    // Taskuary needs new messages, never a copy of the account. Specify both controls so a
    // Baileys upgrade cannot silently change its defaults and download chat history.
    syncFullHistory: false,
    shouldSyncHistoryMessage: () => false,
    // NO INIT QUERIES (TQ-1251). On every connect Baileys asks for WhatsApp's feature props, the blocklist and the privacy settings - "parity
    // with WA Web" - and the props query timed out (408) on every connection on every machine, a minute after it opened. Nothing here reads any
    // of the three; the bridge needs messages, names and the pairing.
    fireInitQueries: false,
    // Ignored JIDs are acknowledged before decryption. Taskuary supplies the active source list.
    shouldIgnoreJid: chatGate.shouldIgnore
  });
  sock = thisSock;
  // THE OWNER'S SAVED NAMES. WhatsApp sends the address book as app-state ("critical_unblock_low"), and
  // Baileys only syncs app-state as part of a history sync - which is off - so no contact ever got the
  // name the owner saved, and the picker found a person only by their number (2026-10-21). The roster
  // lives in memory, so each connect forgets the stored version and asks for the whole list again;
  // nothing but names comes back. A fresh pairing has no key to read it yet: the key-share retries.
  const syncContactNames = (why) => {
    if (thisSock !== sock || !connected || !state.creds.myAppStateKeyId) return;
    state.keys.set({ "app-state-sync-version": { critical_unblock_low: null } })
      .then(() => thisSock.resyncAppState(["critical_unblock_low"], true))
      .catch((e) => console.log(`could not load WhatsApp contact names (${why}):`, e?.message || e));
  };
  thisSock.ev.on("creds.update", () => saveCreds().catch((e) => console.error("could not save the pairing:", e?.message || e)));
  thisSock.ev.on("creds.update", (u) => {
    if (u?.me) learnSelf(u.me.id, u.me.lid);
    if (u?.myAppStateKeyId) syncContactNames("new key");
  });
  thisSock.ev.on("connection.update", async (u) => {
    if (thisSock !== sock) return;
    if (u.qr) {
      qr = u.qr;
      if (PHONE && !state.creds.registered) {
        // a pairing request on a socket that closes under it rejects; the close reconnects and asks again
        try {
          pairingCode = await thisSock.requestPairingCode(PHONE.replace(/\D/g, ""));
          console.log(`pair by code: enter ${pairingCode} on your phone (Settings > Linked devices)`);
        } catch (e) { console.log("could not request a pairing code:", e?.message || e); }
      } else {
        console.log("scan this QR from WhatsApp > Linked devices (also served at /status):\n");
        try { (await import("qrcode-terminal")).default.generate(qr, { small: true }); }
        catch { console.log(qr, "\n(npm install qrcode-terminal to render it as a scannable block)"); }
      }
    }
    if (u.connection === "open") {
      connected = true; qr = ""; pairingCode = ""; loggedOut = false;
      learnSelf(thisSock.user?.id, thisSock.user?.lid);
      reconnectAt = 0; reconnectPaused = false; openedAt = Date.now();
      me = thisSock.user?.name || thisSock.user?.id || "";
      meJid = thisSock.user?.id || "";                   // 15551234567:12@s.whatsapp.net - the number is who the owner IS here
      console.log(`connected as ${me}`);
      // Baileys exposes every group this linked account is still participating in without a
      // message-history download. This gives compose a real account roster even when a group has
      // never been allowed into Taskuary's inbound timeline.
      // ...ASKED AGAIN WHEN IT FAILS (2026-11-02, "we lost the names"). It was asked once per connect, and a query sent the moment the
      // socket opens times out often (the props query did on every connect). The roster lives in memory, so a bridge restarted by an
      // update whose one ask timed out had no group at all until the next drop: every group the owner switched on was a bare id.
      const fetchGroups = (tries = 0) => thisSock.groupFetchAllParticipating().then((groups) => {
        if (thisSock !== sock) return;
        // every participant carries its phone and its LID side by side: the widest map 6.7 hands over without asking
        for (const g of Object.values(groups || {})) for (const p of g?.participants || []) { lids.learn(p.id, p.lid); lids.learn(p.jid, p.lid); }
        chatRoster.replaceGroups(Object.values(groups || {}));
      }).catch((e) => {
        const wait = GROUPS_RETRY_MS * 2 ** tries, again = tries < 5 && thisSock === sock && connected;
        console.log("could not refresh WhatsApp group roster:", e?.message || e, again ? `- asking again in ${Math.round(wait / 1000)}s` : "");
        if (again) setTimeout(() => { if (thisSock === sock && connected) fetchGroups(tries + 1); }, wait).unref?.();
      });
      fetchGroups();
      syncContactNames("connect");
      lookupLids(thisSock);
      // WHAT WHATSAPP HANDED OVER IS TAKEN, WHETHER OR NOT IT SAID IT WAS DONE (2026-12-02: a group the owner let in went quiet for two
      // days). Baileys holds every event from login until WhatsApp says it has handed over what waited (`ib offline`); a live message
      // releases them, a waiting one does not. Logged in as the newer web version, WhatsApp sent the waiting messages and never that word,
      // nor anything live after: they were decrypted, receipted to their senders, held - and gone with the socket at its next drop. Events
      // held across two looks are released here; Baileys' own releases come within one node, so this only ever takes what was stuck.
      let stuck = false, said = false;
      const release = setInterval(() => {
        if (thisSock !== sock || !connected) return clearInterval(release);
        const held = !!thisSock.ev.isBuffering?.();
        if (held && stuck) {
          if (!said) { said = true; console.log("WhatsApp has not said it finished handing over waiting messages - taking what it sent"); }
          thisSock.ev.flush?.();
        }
        stuck = held && !stuck;
      }, RELEASE_MS);
      release.unref?.();
    }
    if (u.connection === "close") {
      connected = false;
      const code = u.lastDisconnect?.error?.output?.statusCode;
      // ...with its code: "Connection Failure" alone said nothing of WHY WhatsApp refused the login, on the card or in the log
      const why = `${u.lastDisconnect?.error?.message || "WhatsApp closed the socket"}${code ? ` (${code})` : ""}`;
      if (code === 405) waVersionAt = 0;             // a refused client version: the next connect asks for the current one
      if (code !== DisconnectReason.loggedOut) scheduleReconnect(why);
      else {
        reconnectPaused = true; lastDisconnect = "logged out"; loggedOut = true; health.fail("auth", "logged out");
        console.log("logged out - delete ./wa-auth and pair again");
      }
    }
  });
  thisSock.ev.on("contacts.upsert", (contacts) => {
    if (thisSock === sock) for (const contact of contacts || []) { learnContact(contact); chatRoster.upsertContact(contact); }
  });
  thisSock.ev.on("contacts.update", (contacts) => {
    if (thisSock === sock) for (const contact of contacts || []) { learnContact(contact); chatRoster.upsertContact(contact); }
  });
  // every message stanza, picked chat or not, before Baileys' own handler decides to ignore it: the sender's push name and
  // other id off its attributes (roster.observeStanza) - the body is never touched here
  // Baileys registered its own synchronous shouldIgnoreJid check inside makeWASocket. An ordinary
  // .on runs AFTER that check has acknowledged and discarded the first unknown LID's message.
  thisSock.ws?.prependListener?.("CB:message", (node) => {
    if (thisSock !== sock) return;
    try {
      const a = node?.attrs || {}, who = (String(a.from || "").endsWith("@g.us") ? a.participant : a.from) || "";
      lids.learn(who, a.participant_pn || a.sender_pn); lids.learn(who, a.participant_lid || a.sender_lid);
      const mine = new Set([meJid, thisSock.user?.id, thisSock.user?.lid].map(user).filter(Boolean));
      chatRoster.observeStanza(a, (j) => mine.has(user(j)));
    } catch { /* a name never breaks the bridge */ }
  });
  thisSock.ev.on("chats.phoneNumberShare", ({ lid, jid } = {}) => { if (thisSock === sock) lids.learn(lid, jid); });
  thisSock.ev.on("chats.upsert", (chats) => {
    if (thisSock === sock) for (const chat of chats || []) chatRoster.upsertChat(chat);
  });
  thisSock.ev.on("chats.update", (chats) => {
    if (thisSock === sock) for (const chat of chats || []) chatRoster.upsertChat(chat);
  });
  thisSock.ev.on("chats.delete", (jids) => {
    if (thisSock === sock) chatRoster.remove(jids);
  });
  thisSock.ev.on("groups.upsert", (groups) => {
    if (thisSock === sock) for (const group of groups || []) chatRoster.upsertChat(group);
  });
  thisSock.ev.on("groups.update", (groups) => {
    if (thisSock === sock) for (const group of groups || []) chatRoster.upsertChat(group);
  });
  // Kept for Baileys configurations that permit a metadata/history sync. Taskuary's bridge has
  // history sync disabled, and even here only chat/contact metadata is observed.
  thisSock.ev.on("messaging-history.set", ({ chats = [], contacts = [] }) => {
    if (thisSock !== sock) return;
    for (const contact of contacts) { learnContact(contact); chatRoster.upsertContact(contact); }
    for (const chat of chats) chatRoster.upsertChat(chat);
  });
  thisSock.ev.on("messages.upsert", (u) => onMessages(u).catch((e) => console.error("could not take in a message:", e?.message || e)));
  const onMessages = async ({ messages: ms, type }) => {
    if (thisSock !== sock) return;
    // WHAT WAITED OUT A DROPPED CONNECTION IS NEW WORK (TQ-1251). Baileys hands a message the server held while the link was down over as
    // "append" (messages-recv: node.attrs.offline), and this dropped every one: on a connection that fell over every half hour, nothing
    // ever came in. History sync is off (shouldSyncHistoryMessage), so no "append" here is history; a repeat is dropped by its id downstream.
    if (type !== "notify" && type !== "append") return;
    // what was read (a stub Baileys keeps for one it could not decrypt has no message): a copy of it later is a repeat, not a loss
    const read = ms.filter((m) => m?.key?.id && m.message);
    saw(read.map((m) => m.key.id));
    // ...and only a message somebody wrote ends a stretch of unreadable ones: the phone's own key shares decrypt on a link that reads nothing else
    for (const m of read) { const c = content(m.message); health.arrived(m.key.id, !!(text(m.message) || c.audioMessage || c.imageMessage || c.documentMessage)); }
    for (const m of ms) {
      const k = m.key || {};
      // the author's other form, when the stanza carried it; a 1:1 chat's own LID only from the other side's message
      lids.learn(k.participant, k.participantPn); lids.learn(k.participant, k.participantLid);
      if (!k.fromMe) { lids.learn(k.remoteJid, k.senderPn); lids.learn(k.remoteJid, k.senderLid); }
      // the gate opens for the owner's own address (key shares); what that lets through about an unpicked chat stops here
      if (!chatGate.admits(k.remoteJid)) { chatGate.shouldIgnore(k.remoteJid); continue; }
      chatRoster.observeMessage(m);
      remember(m);
      // A VOTE on the Assistant's poll is the owner picking one of its choices: it goes on as that choice's
      // own words, the same as typing them. A vote on anything else (another poll, an older one) is nothing.
      const inner = content(m.message);
      const pu = inner.pollUpdateMessage;
      if (pu) {
        const mine = [meJid, thisSock.user?.id, thisSock.user?.lid];
        const picked = polls.vote(pu, { creators: mine, voters: [m.key.participant, m.key.remoteJid, ...(m.key.fromMe ? mine : [])] });
        // ...a real pick on an OLDER list of ours is not nothing: it never fires (its choices are gone), but the owner is
        // told so - a silent tap read as the assistant freezing (2026-09-29). It goes on as a marked, wordless message.
        const who = { creators: mine, voters: [m.key.participant, m.key.remoteJid, ...(m.key.fromMe ? mine : [])] };
        const stale = picked ? "" : polls.stale(pu, who);
        // ...and a second pick on the newest one, already spent (2026-10-02): told the same way, never run
        const spent = picked || stale ? "" : polls.spent(pu, who);
        // ...and a pick on one of ours sent before this bridge restarted: unreadable, never run, told (poll.mjs lost)
        const lost = picked || stale || spent || !m.key.fromMe || !polls.lost(pu) ? "" : chatGate.canonical(m.key.remoteJid);
        if (picked || stale || spent || lost) hold({ id: m.key.id, jid: picked || lost ? chatGate.canonical(m.key.remoteJid) : stale || spent, sender: m.key.participant || m.key.remoteJid,
          group: m.key.remoteJid?.endsWith("@g.us"), name: m.pushName || "", text: picked, poll: true, quoted: "",
          ...(stale ? { stalePoll: true } : spent ? { stalePoll: true, spentPoll: true } : lost ? { stalePoll: true, lostPoll: true } : {}),
          ts: Number(m.messageTimestamp) || Math.floor(Date.now() / 1000), fromMe: !!m.key.fromMe, taskuary: false });
        continue;
      }
      const body = text(m.message || {}), quoted = text(context(m.message || {})?.quotedMessage || {}), quotedId = context(m.message || {})?.stanzaId || "";
      if (!body && !m.message) continue;
      const am = inner.audioMessage, im = inner.imageMessage;
      // ...and a DOCUMENT. Only audio and images were ever fetched, so a .docx dropped into
      // the chat had no text, no audio and no image - and messengers.py, which requires one
      // of those three, discarded the whole message. A file somebody sent you simply never
      // existed. (documentWithCaptionMessage is the same thing wearing a caption.)
      const dm = inner.documentMessage;
      // A PHOTO is the message. Downloading only the audio meant a screenshot arrived as its
      // caption or as nothing at all - "on my laptop, words look weird" with the picture of the
      // broken words dropped on the floor, and triage ruling on a sentence about nothing.
      const grab = async (node, fallbackMime, ext) => {
        if (!wantsMedia(node, { echo: taskuarySent.has(m.key.id) })) return ["", ""];
        try {
          const buf = await downloadMediaMessage(m, "buffer", {}, { reuploadRequest: thisSock.updateMediaMessage });
          fs.mkdirSync(MEDIA_DIR, { recursive: true });
          const mt = String(node.mimetype || fallbackMime).split(";")[0];
          const file = path.join(MEDIA_DIR, `${m.key.id}.${ext(mt)}`);
          fs.writeFileSync(file, buf);
          return [file, mt];
        } catch (e) { console.log("media download failed:", e?.message || e); return ["", ""]; }
      };
      const [audio, mime] = await grab(am, "audio/ogg",
        (mt) => (mt.includes("ogg") ? "ogg" : mt.includes("mp4") ? "m4a" : "bin"));
      const [image, imageMime] = await grab(im, "image/jpeg",
        (mt) => (mt.includes("png") ? "png" : mt.includes("webp") ? "webp" : "jpg"));
      // keep the sender's own extension where there is one: "Homepage Copy.docx" is the name the
      // owner will look for, and a .bin they cannot open is barely better than losing it
      const [doc, docMime] = await grab(dm, "application/octet-stream",
        () => (String(dm?.fileName || "").split(".").pop() || "bin").slice(0, 8).toLowerCase());
      if ((body || am || im || dm) && !taskuarySent.has(m.key.id)) health.inbound();
      // ...and what could NOT be fetched is said, not dropped: a file with no caption whose download failed had no text, no doc and no
      // audio, and messengers.py discarded the whole message - the sender's file never existed (2026-12-01)
      const missed = taskuarySent.has(m.key.id) ? [] : [[am, audio, "voice note"], [im, image, "picture"], [dm, doc, "file"]].filter(([n, got]) => n && !got).map(([, , k]) => k);
      // under the form the owner picked it by: a person saved by number keeps that number when WhatsApp writes by LID
      hold({ id: m.key.id, jid: chatGate.canonical(m.key.remoteJid),
        sender: m.key.participant || m.key.remoteJid, senderAlt: senderAlt(m.key), group: m.key.remoteJid?.endsWith("@g.us"),
        name: m.pushName || "", text: body, ts: Number(m.messageTimestamp) || Math.floor(Date.now() / 1000),
        fromMe: !!m.key.fromMe, quoted, quotedId, key: m.key, // quote routes phone answers; key is for read receipts
        audio, mime, seconds: Number(am?.seconds) || 0, voice: !!am?.ptt, image, imageMime,
        doc, docMime, docName: dm?.fileName || "", ...(missed.length ? { missed } : {}), taskuary: taskuarySent.has(m.key.id) });
    }
  };
}

const json = (res, code, obj) => { res.writeHead(code, { "content-type": "application/json" }); res.end(JSON.stringify(obj)); };
// A document's ceiling: WhatsApp itself takes far larger files, but this one is base64 in a JSON body held in memory, and a
// phone on mobile data should not be handed a 2 GB file by a tap. Taskuary checks the same number first (messengers.WA_FILE_MAX).
const DOC_MAX = 64 * 2 ** 20, DOC_BODY_MAX = Math.ceil(DOC_MAX / 3) * 4 + 64 * 1024;
// ...said before the body is read, and the connection closed after it: what was sent is not drained into memory
const tooBig = (req, res) => {
  res.writeHead(413, { "content-type": "application/json", connection: "close" });
  res.end(JSON.stringify({ error: `the file is over ${DOC_MAX / 2 ** 20} MB` }), () => req.destroy());
};

http.createServer(async (req, res) => {
  const url = new URL(req.url, `http://127.0.0.1:${PORT}`);
  try {
    if (req.headers.origin !== undefined) return json(res, 403, { error: "browsers may not call the bridge" });
    if (TOKEN && req.headers["x-bridge-token"] !== TOKEN) return json(res, 401, { error: "bridge token missing or wrong" });
    if (req.method === "GET" && url.pathname === "/status")
      // ...and what the card's one line says beyond "the socket is open": how many chats are let in, how many were turned away,
      // when the last message arrived, and the last thing that failed (health.mjs)
      return json(res, 200, { connected, me, jid: meJid, qr, pairingCode, seq, kept: messages.length, code: CODE,
        filter: chatGate.snapshot(), reconnect: reconnectStatus(), loggedOut,
        admitted: chatGate.snapshot().jids.length, turnedAway: chatGate.blockedChats().length, lidMapped: lids.size(), ...health.status() });
    if (req.method === "POST" && url.pathname === "/filter") {
      const chunks = []; for await (const c of req) chunks.push(c);
      const policy = JSON.parse(Buffer.concat(chunks).toString() || "{}");
      const filter = chatGate.configure(policy);
      lookupLids(sock);
      return json(res, 200, { ok: true, filter });
    }
    // PAIR AGAIN, step one: unlink this device on the phone, so the fresh pairing is the only one listed (wabridge.pair_again
    // then stops the bridge, sets the old auth folder aside and starts it, and the card shows the new QR)
    if (req.method === "POST" && url.pathname === "/logout") {
      let unlinked = false;
      if (sock && connected) { try { await sock.logout(); unlinked = true; } catch (e) { console.log("could not unlink on the phone:", e?.message || e); } }
      return json(res, 200, { ok: true, unlinked });
    }
    if (req.method === "GET" && url.pathname === "/messages") {
      const after = Number(url.searchParams.get("after") || 0);
      // "after N" from a Taskuary that names THIS bridge's boot: everything up to N is taken (its own wa_seq, written once it had filed
      // them) and need not outlive this bridge. Without the boot it is no such word - an older Taskuary, the chat list, or a number left
      // from the bridge before this one.
      if (url.searchParams.get("boot") === BOOT && after > taken) { taken = Math.min(after, seq); keepInbox(); }
      return json(res, 200, { seq, boot: BOOT, messages: messages.filter((m) => m.seq > after),
        blockedChats: chatGate.blockedChats() });
    }
    if (req.method === "GET" && url.pathname === "/chats") {
      const blocked = chatGate.blockedChats();
      // No snippet for a chat we never opened. It used to carry "not opened - chat is not
      // authorized", which on a real account is printed beside almost every row - the same
      // sentence forty times over, saying nothing the row does not already say by being there
      // and having no source mark (the owner, 2026-09-17).
      return json(res, 200, { chats: chatRoster.list(blocked).map((chat) => ({ ...chat, snippet: "" })) });
    }
    // blue ticks for what the hub has already taken in - ids come back from /messages, and
    // the key we kept with them is what Baileys needs. Unknown ids (rotated out of the
    // kept window) are simply skipped: a missed receipt is never worth a failed poll.
    if (req.method === "POST" && url.pathname === "/read") {
      const chunks = []; for await (const c of req) chunks.push(c);
      const { ids } = JSON.parse(Buffer.concat(chunks).toString() || "{}");
      if (!connected) return json(res, 503, { error: "not connected to WhatsApp" });
      const want = new Set(ids || []);
      const keys = messages.filter((m) => want.has(m.id) && m.key).map((m) => m.key);
      if (keys.length) await sock.readMessages(keys);
      return json(res, 200, { ok: true, marked: keys.length });
    }
    // A THUMB UP THE MOMENT WE TAKE IT. The owner types into a chat that then goes quiet while a
    // model thinks, with no sign the hub even heard them (the owner, 2026-09-15: "can we also
    // automatically do thumbs up to know the ai agent got the whatsapp"). Same shape as /read: the
    // key we kept with the message is what Baileys reacts to, and an id that has rotated out of the
    // window is skipped rather than failing the turn that is already answering.
    if (req.method === "POST" && url.pathname === "/react") {
      const chunks = []; for await (const c of req) chunks.push(c);
      const { id, emoji } = JSON.parse(Buffer.concat(chunks).toString() || "{}");
      if (!connected) return json(res, 503, { error: "not connected to WhatsApp" });
      if (!id) return json(res, 400, { error: "id is required" });
      const m = messages.find((x) => x.id === id && x.key);
      if (!m) return json(res, 200, { ok: true, reacted: 0 });
      await sock.sendMessage(m.key.remoteJid, { react: { text: String(emoji || "\u{1F44D}"), key: m.key } });
      return json(res, 200, { ok: true, reacted: 1 });
    }
    if (req.method === "POST" && url.pathname === "/send") {
      const chunks = []; for await (const c of req) chunks.push(c);
      const { jid, text: t, poll, quote } = JSON.parse(Buffer.concat(chunks).toString() || "{}");
      if (!connected) return json(res, 503, { error: "not connected to WhatsApp" });
      if (!jid || !t) return json(res, 400, { error: "jid and text are required" });
      const keep = (id) => {
        taskuarySent.add(id);
        // Baileys may emit messages.upsert before sendMessage resolves. Mark that already-kept
        // echo as ours as well, closing the race without relying on visible magic text.
        const echo = messages.find((m) => m.id === id);
        if (echo) { echo.taskuary = true; keepInbox(); }
        if (taskuarySent.size > MAX_KEPT * 2) taskuarySent.delete(taskuarySent.values().next().value);
      };
      const q = quoting(jid, quote);
      const sent = await sock.sendMessage(jid, { text: t }, ...(q ? [{ quoted: q }] : []));
      const id = sent?.key?.id || "";
      if (id) keep(id);
      // ...and the choices as a POLL under it, tappable. The secret is ours so the vote can be opened.
      const values = pollValues(poll?.values);
      let pollId = "";
      if (values.length > 1) {
        try {
          const secret = crypto.randomBytes(32);
          const p = await sock.sendMessage(jid, { poll: { name: String(poll.name || "Pick one").slice(0, 255), values, selectableCount: 1, messageSecret: secret } });
          pollId = p?.key?.id || "";
          if (pollId) { keep(pollId); polls.remember(jid, pollId, secret, values); }
        } catch (e) { console.log("poll send failed:", e?.message || e); }
      }
      return json(res, 200, { ok: true, id, poll: pollId });
    }
    // A FILE AN AGENT MADE FOR A TASK, sent to the owner's own chat as a document (A14, 2026-10-22: a workbook was named on the
    // phone and could not be fetched). Taskuary picks the file - only one inside that task's outputs folder - and the chat, and
    // sends the BYTES: the bridge never opens a path it was handed. Capped at DOC_MAX before anything is read into memory.
    if (req.method === "POST" && url.pathname === "/send-document") {
      if (Number(req.headers["content-length"] || 0) > DOC_BODY_MAX) return tooBig(req, res);
      const chunks = []; let size = 0;
      for await (const c of req) { size += c.length; if (size <= DOC_BODY_MAX) chunks.push(c); }
      if (size > DOC_BODY_MAX) return json(res, 413, { error: `the file is over ${DOC_MAX / 2 ** 20} MB` });
      const { jid, data, mimetype, fileName, caption, quote } = JSON.parse(Buffer.concat(chunks).toString() || "{}");
      if (!connected) return json(res, 503, { error: "not connected to WhatsApp" });
      if (!jid || !data || !fileName) return json(res, 400, { error: "jid, data and fileName are required" });
      const doc = Buffer.from(String(data), "base64");
      if (!doc.length) return json(res, 400, { error: "the file is empty" });
      if (doc.length > DOC_MAX) return json(res, 413, { error: `the file is over ${DOC_MAX / 2 ** 20} MB` });
      const q = quoting(jid, quote);
      const sent = await sock.sendMessage(jid, { document: doc, mimetype: String(mimetype || "application/octet-stream"),
        fileName: String(fileName).slice(0, 255), ...(caption ? { caption: String(caption).slice(0, 1000) } : {}) }, ...(q ? [{ quoted: q }] : []));
      const id = sent?.key?.id || "";
      if (id) { taskuarySent.add(id); const echo = messages.find((m) => m.id === id); if (echo) { echo.taskuary = true; keepInbox(); } }
      return json(res, 200, { ok: true, id, bytes: doc.length });
    }
    json(res, 404, { error: "unknown path" });
  } catch (e) { json(res, 500, { error: String(e?.message || e) }); }
}).on("error", (e) => {
  // A PORT SOMEBODY HOLDS (#269): said in one line Taskuary can read off the log, and the exit code it checks (EADDRINUSE's
  // errno on Linux) - not a stack trace. Before WhatsApp is touched: this copy shares wa-auth with whatever bridge holds the
  // port, and connecting with it first would knock that one's session off WhatsApp ("connection replaced").
  console.error(e?.code === "EADDRINUSE" ? `EADDRINUSE: port ${PORT} is in use - another program holds 127.0.0.1:${PORT}`
    : `the bridge could not listen on 127.0.0.1:${PORT}: ${e?.message || e}`);
  process.exit(e?.code === "EADDRINUSE" ? 98 : 1);
}).listen(PORT, "127.0.0.1", () => {
  console.log(`bridge listening on http://127.0.0.1:${PORT}`);
  const held = lockPairing();
  if (held) {
    console.error(`WA_AUTH_LOCKED: the pairing in ./wa-auth is in use by bridge pid ${held} - not connecting a second copy with it`);
    process.exit(75);
  }
  connect().catch((e) => {
    console.error("could not connect:", e?.message || e);
    scheduleReconnect(e?.message || e);
  });
});
