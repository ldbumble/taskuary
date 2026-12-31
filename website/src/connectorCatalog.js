// ONE CATALOGUE, in taskuary/connectorcatalog.json: the working cards and the planned ones, each with
// a group, a line and the words that mean that system. This page reads the planned ones from it; the
// Assistant report reads the same file on the server to suggest what to connect (connectorcatalog.py,
// assistant.connect_evidence) - which it could not do while the roadmap lived only here (2026-09-18).
// Keeping the roadmap in data rather than scattering one-off cards through ConnectorsView makes it
// harder for a category to quietly become empty.
import catalogue from "../../taskuary/connectorcatalog.json" with { type: "json" };
import { plural } from "./timeWords.js";

const grouped = {};
for (const c of catalogue.cards) {
  if (!c.planned) continue;
  (grouped[c.group] ||= []).push({ type: c.type, title: c.title, desc: c.desc });
}
export const PLANNED_CONNECTORS = Object.freeze(grouped);
export const CATALOGUE = Object.freeze(catalogue.cards);
export const plannedFor = (category) => PLANNED_CONNECTORS[category] || [];
// THE CARD THE WORDS NAME (a tester, 2026-10-20: "i want to connect taskuary to linkedin" typed into New's agent job had no way to
// Connections): a working card whose type or title stands in the words as a whole word - read from the catalogue, never a word list.
// Only the catalogue's own names count (a match word is used when it carries the type, "outlook mail"), so "online" is never QuickBooks.
const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
export const connectorNamed = (text, cards = CATALOGUE) => {
  const t = ` ${String(text || "").toLowerCase().replace(/[^a-z0-9]+/g, " ")} `;
  if (!t.trim()) return null;
  // ...and a bare type the card's own title writes in lower case is a plain word, not a name: "on my screen" is no Strategy screen,
  // "the database" no Any database (a New sheet job about a screenshot offered the Strategy screen card, 2026-11-03)
  const plain = (c, n) => n === c.type.replace(/_/g, " ") && ` ${c.title.replace(/[^A-Za-z0-9]+/g, " ")} `.includes(` ${n} `);
  const names = (c) => [c.type.replace(/_/g, " "), c.title.toLowerCase(), ...(c.match || []).map((m) => m.toLowerCase()).filter((m) => m.includes(c.type))]
    .filter((n) => !plain(c, n));
  const hits = cards.filter((c) => !c.planned && names(c).some((n) => new RegExp(` ${esc(n.replace(/[^a-z0-9]+/g, " ").trim())} `).test(t)));
  return hits.sort((a, b) => b.title.length - a.title.length)[0] || null;      // "azure openai" over "openai"
};
// THE CONNECTIONS BOX'S MATCHES (the owner, 2026-10-21: "link" typed, and LinkedIn sat third behind Outlook and WhatsApp, whose
// guides only say "link"): a card whose NAME holds the words leads, then its type, then whatever its guide mentions. Several names
// at once, comma-separated - setup types the Advisor's picks here (FirstRun): "Sage Intacct, QuickBooks Online".
export const matchCards = (groups, q) => {
  const terms = String(q || "").split(",").map((x) => x.trim().toLowerCase()).filter(Boolean);
  if (!terms.length) return [];
  // ...a card whose name starts with it ahead of one that has it inside
  const name = (c) => String(c.title || "").toLowerCase(), rank = (c) => terms.some((x) => name(c).startsWith(x)) ? 0 : terms.some((x) => name(c).includes(x)) ? 0.5
    : terms.some((x) => String(c.channel || "").replace(/_/g, " ").includes(x)) ? 1 : 2;
  const hits = groups.flatMap((g) => g.cards.map((c) => ({ ...c, crumb: g.title })).filter((c) => rank(c) < 2
    || terms.some((x) => String(c.haystack || "").toLowerCase().includes(x))));
  return hits.map((c, i) => [rank(c), c.planned ? 1 : 0, i, c]).sort((a, b) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2]).map((x) => x[3]);
};
// A CARD'S STATE: what it says outright (`state`), else read off its status line. CONNECTED IS SAID, NEVER ASSUMED (the owner,
// 2026-11-10: "it says not added but then green. come on"): any line that did not read as off - a vendor MCP card's "not added", a
// guide card's sentence - fell through to "on" and wore the green ring and the Connected pill. Only a line that says it is on is on:
// a channel card's "on · ...", an agent tool's "added · ...". The page's own cards all say their state outright (2026-12-27).
export const cardState = (c) => (c.state || (c.planned ? "planned" : c.guide ? "guide"
  : /failing|test failed/.test(c.desc) ? "failing"
    : /^on\b|^added\b/.test(c.desc || "") ? "on" : "off"));
// A SECTION BY THE NAME AN OFFICE MANAGER READS (the audit, 2026-11-15: "Observability" and "Agentic web" on the first run's More
// connections). The catalogue's own group stays the key - links, the rail's pick and connectorcatalog.json name it - and only what is drawn changes
const SECTION_SAID = { Observability: "Monitoring & alerts", "Agentic web": "Web search & reading" };
export const sectionName = (group) => SECTION_SAID[group] || group;
// WHOSE ACCOUNT A CARD IS, as its Profile picker shows it (walk 25: saved as it is picked, the picker read the row its page was opened with,
// which only some cards' reload re-reads - four of five went back to "All profiles" over a tag that was saved). His pick on this card is
// what stands, shown at once; the row's own tag until he picks. `picked`: {id, slug} of the pick made on this page - null before one, or after a save failed
export const profileShown = (conn, picked) => (picked && picked.id === conn?.ConnectorId ? picked.slug : conn?.Workstream) || "";
// WHAT A CONNECTED CARD SAYS (2026-12-27): "on · brings in work, agents can use it · 1 of 1 users / chat ids on · checked 5m ago" and "connection ✓ ·
// 0 reports" said again what the card's border, dot and pill already say, in the settings' own names. A card that is on says what it does, how much it
// reads and when it last looked; one that is not says why first - and a count only where it tells him something. TWO LINES, EACH ONE THOUGHT: run
// together they broke wherever the card ran out ("1 / mailbox", "checked / 4m ago"), so the facts have the second line, each fact kept whole
const ROLE_SAID = { trigger: "brings in work", feed: "shows new items", report: "feeds reports", tool: "agents can use it" };
// ...all three at once ran to a third line on a narrow card (Shopify, WordPress), so the three are said as one
const doesOf = (roles) => (["trigger", "report", "tool"].every((r) => roles.includes(r)) ? "feeds tasks, reports and agents" : roles.map((r) => ROLE_SAID[r] || r).join(", "));
const cap = (t) => t.charAt(0).toUpperCase() + t.slice(1);
const twoLines = (first, ...facts) => [first, facts.filter(Boolean).map((f) => f.replaceAll(" ", "\u00a0")).join(" · ")].map(cap).filter(Boolean).join("\n");
// ...what its sources are, one and many, off the settings' own label: "Mailboxes", "Channel IDs", "Chat IDs — only chats flipped ON become work"
export const unitOf = (label = "") => {
  const u = String(label).split(/ [—(]/)[0].toLowerCase();
  if (u === "users / chat ids") return ["person or chat", "people and chats"];
  const one = u.replace(/ (ids|names)$/, "").replace(/ies$/, "y").replace(/xes$/, "x").replace(/([^s])s$/, "$1");
  return [one, /y$/.test(one) ? one.replace(/y$/, "ies") : /(x|s|sh|ch)$/.test(one) ? `${one}es` : `${one}s`];
};
const countOf = (srcs, label) => {
  const [one, many] = unitOf(label), n = srcs.length, on = srcs.filter((s) => s.Active).length;
  return !n ? `no ${many} yet` : on === n ? plural(n, one, many) : `${on} of ${plural(n, one, many)} on`;
};
// ...why it is not on, in the server's words where it has them (connectorcatalog.state, sent as State), or "" when it is on and answering
const whyNot = (c, held) => { const st = c.State?.state;
  return !c.Active ? (c.HasSecret || held ? "switched off" : NOT_SET_UP) : st && !["connected", "off"].includes(st) ? c.State.line : c.LastError ? "last test failed" : ""; };
// A channel's card and an AI's. `c`: the connector's row; `srcs`: its own sources, or null where it has none; `keyNote`: a card with no sign-in says so
export function cardStatus(c, { roles = [], srcs = null, label = "sources", keyNote = "", hasRead = false, checked = "" } = {}) {
  const why = whyNot(c, srcs?.length), count = srcs ? countOf(srcs, label) : keyNote;
  if (why) return twoLines(why, srcs?.length ? count : "");
  // A connector that has read without its own source has no source count to show.
  return twoLines(doesOf(roles) || "connected", hasRead && srcs && !srcs.length ? "" : count, c.LastSyncAt && `checked ${checked}`);
}
// Match the report runner's typed sources or its legacy flat config. Count a report
// once per connection, even when several of its sources read through that connection.
export const reportUses = (reports, types, id, defaultId) => reports.filter((cfg) => {
  const sources = Array.isArray(cfg?.sources) ? cfg.sources.filter((source) => source?.type) : [];
  return (sources.length ? sources : [cfg]).some((source) => source && types.includes(source.type || "rest")
    && Number(source.connector_id || defaultId) === Number(id));
}).length;
// ...a data source's: the reports that read it, or while none does what it is there for (`about`, connectorLines.js). `tag`: "preview"
export const dataStatus = (c, { uses = 0, about = "", tag = "" } = {}) => {
  const why = whyNot(c, uses), used = uses ? `${plural(uses, "report uses", "reports use")} it` : "";
  return why ? twoLines(why, used) : used ? twoLines(used, tag) : cap([about || "connected", tag].filter(Boolean).join("\u00a0·\u00a0"));
};
// A CARD NEVER SET UP SAYS WHAT IT IS FOR (2026-12-26: nearly every AI card read "not set up · agents can use it · no key yet"): its dot and its plain
// border say it is off, so the two lines it has are its own description, and "not set up" stays in its hover and its name (`status`). Only a
// card with nothing on it - on, switched off, failing or signed out, a card says that
export const neverSetUp = (c, uses = 0) => !(c.Active || c.HasSecret || c.LastSyncAt || c.LastError || uses);
export const describe = (card, about) => (about ? { ...card, state: "off", status: card.desc, desc: about } : card);
// CONNECTIONS OPENS ON WHAT IS CONNECTED (2026-12-26: it opened on 29 AI models, eight things connected): every connection that is on or needs him,
// the ones that need him first, as a section ahead of the catalogue's own - which keep every card, so a link or a search still finds each in
// its place, once. A switch or a guide (`plain`, `guide`) is no connection. Nothing connected: no section, and the catalogue opens as it did
export const CONNECTED = "Connected";
export const connectedFirst = (groups) => {
  const live = ["failing", "on"].flatMap((st) => groups.flatMap((g) => g.cards.filter((c) => !c.plain && !c.guide && cardState(c) === st)));
  return live.length ? [{ title: CONNECTED, cards: live }, ...groups] : groups;
};
// ...and the state a card that is not set up says, one wording for every kind (an MCP card said "not added", a data card "not set up")
export const NOT_SET_UP = "not set up";

// ONE CARD PER SYSTEM, BY THE CATALOGUE'S `system` (the owner, 2026-11-10: "why is there regualr and mcp"): a vendor's MCP entry that
// names another card's type is not a card of its own - the native card stands for the system, and the MCP server is offered inside
// it as one of its two ways in (waysOf below). Where the MCP route is the live one and the native card is not, the one card says so - a connection
// made either way shows as that card connected. With no native card on the page, the MCP card stays, named for the system.
export const oneCardPerSystem = (groups, cards = CATALOGUE) => {
  const sys = Object.fromEntries(cards.filter((c) => c.mcp && c.system).map((c) => [c.type, c.system]));
  const key = (c) => c.type || c.channel, all = groups.flatMap((g) => g.cards);
  const native = new Map();
  for (const c of all) if (!c.planned && !sys[key(c)] && !native.has(key(c))) native.set(key(c), c);
  const folded = new Map();      // native type -> the MCP card folded into it
  for (const c of all) { const s = sys[key(c)]; if (s && native.has(s) && !folded.has(s)) folded.set(s, c); }
  const one = (c) => {
    const m = native.get(key(c)) === c && folded.get(key(c));
    if (!m) return c;
    // ...and one that is set up and failing says that too, never "not set up": left out, the page's Connected had nothing to put first
    const st = cardState(m), live = (st === "on" || st === "failing") && cardState(c) !== "on" && cardState(c) !== "failing";
    return { ...c, haystack: `${c.haystack || ""} ${m.haystack || ""} mcp`, ...(live ? { state: st, desc: m.desc, status: "" } : {}) };
  };
  return groups.map((g) => ({ ...g, cards: g.cards.filter((c) => !(sys[key(c)] && native.has(sys[key(c)]))).map(one) }));
};
// ONE CARD PER SYSTEM, ITS CONNECTIONS TABS ON IT (the owner, 2026-12-14, of two SQL Server tiles side by side: "if you have 2 connectors on one
// card why does it duplicate the card??? it should be tabs on one card ... fix this for every single card"): every connection of one type is
// one tile, named for the system, saying how many and which, lit by the best of them and failing where one fails; its page draws a tab for
// each (ConnectorsView.SystemTabs). `keys`: every connection's own key, so a link to any of them finds this tile. Remove is on each tab's page
export const oneCardPerType = (groups) => {
  const key = (c) => (c.id && !c.planned ? c.type || c.channel : null), of = new Map();
  for (const c of groups.flatMap((g) => g.cards)) if (key(c)) of.set(key(c), [...(of.get(key(c)) || []), c]);
  const one = (c) => {
    const cs = of.get(key(c)) || [c];
    if (cs.length < 2) return c;
    const st = cs.map(cardState), state = st.includes("failing") ? "failing" : st.includes("on") ? "on" : "off";
    return { ...c, title: c.sys || c.title, keys: cs.map((x) => x.key), ids: cs.map((x) => x.id), remove: null, state, status: "",
      desc: `${cs.length} connections · ${cs.map((x) => x.title).join(", ")}`, haystack: cs.map((x) => `${x.title} ${x.haystack || ""}`).join(" ") };
  };
  return groups.map((g) => ({ ...g, cards: g.cards.filter((c) => !key(c) || of.get(key(c))[0] === c).map(one) }));
};
// ...and ON THAT ONE CARD'S PAGE, ITS TWO WAYS IN as two equal choices (the owner, 2026-11-10: "it's mcp vs api for cards. there should be 2
// options.. yes"): the system's own connector and its vendor's MCP server, each row as it is - `byType` the page's pick of a row per type.
// Null where the system has one way: no choice is drawn. Either way can be open; either or both set up
export const WAY_NAMES = ["API", "MCP", "CLI"];
// ...each said so a person who has never heard of MCP knows what it gives (the owner, 2026-11-10: "yes simplify")
export const WAYS = { API: "Taskuary reads this system for you: its items reach your rail, reports and agents.",
  MCP: "Your agents use this system's own tools directly.",
  CLI: "Your agents run its command-line tool, signed in with this card - no sign-in of its own." };
// ...AND ITS COMMAND-LINE TOOL IS A THIRD WAY IN (the owner, 2026-12-19: "one connector you can connect in multiple ways"): a card whose catalogue
// entry names its `cli` (gh, glab, sqlcmd, psql, mysql) is driven from an agent's shell too, on the API card's own sign-in - nothing of its own to
// set up. Every way in is ruled by the one Authority (store.system_scope). Null where the system has one way: no choice is drawn
export const waysOf = (conn, byType, cards = CATALOGUE) => {
  const cat = conn && cards.find((c) => c.type === conn.Type);
  if (!cat) return null;
  const home = cat.mcp && cat.system ? cards.find((c) => c.type === cat.system) : cat;
  const api = cat.mcp ? byType[cat.system] : conn, twin = cards.find((c) => c.mcp && c.system === home?.type)?.type;
  const mcp = cat.mcp ? conn : twin && byType[twin];
  const ways = { ...(api && { API: api }), ...(mcp && { MCP: mcp }), ...(api && home?.cli && { CLI: { cli: home.cli.name, row: api } }) };
  return Object.keys(ways).length > 1 ? ways : null;
};
export const wayState = (w, c) => (w === "CLI" ? wayState("API", c?.row) : (w === "MCP" ? c?.Active : c?.Active || c?.LastSyncAt) ? "set up" : NOT_SET_UP);
// ONE CARD PER SYSTEM: a planned card is dropped where a card for the same type is already on the page - a live one anywhere, or
// the same planned type earlier. The server's planned list (reports.PLANNED) and this catalogue are kept apart, and PointClickCare
// drew twice: once by its catalogue name under Corporate systems, once as a bare "pointclickcare" under Everything else (2026-10-19 UI walk)
export const onceEach = (groups) => {
  const live = new Set(groups.flatMap((g) => g.cards.filter((c) => !c.planned).map((c) => c.type || c.channel))), seen = new Set();
  return groups.map((g) => ({ ...g, cards: g.cards.filter((c) => {
    const t = c.type || c.channel;
    if (!c.planned) return true;
    if (live.has(t) || seen.has(t)) return false;
    seen.add(t); return true; }) }));
};

// WHAT ONE CARD IS, so Add another says what it adds - "Add another Outlook mailbox", "Add another bank" (the owner,
// 2026-10-20). Most read off the catalogue: the card's name (its title, the parenthesis, a "/ ..." or " - ..." tail off)
// and what one card of its section is. The few the name cannot say, say it here; null is a card that is one by nature -
// the phone WhatsApp pairs, this Mac's Messages, the app's own knowledge, a keyless public feed.
const UNIT = { Databases: "database", "AI — agents & models": "key", "AI — voice": "key", "AI — images": "key", "Agentic web": "key",
  "Agent tools": "connection" };
const ONE = { outlook: "Outlook mailbox", gmail: "Gmail account", imap: "IMAP mailbox", teams: "Teams account", slack: "Slack workspace",
  telegram: "Telegram bot", discord: "Discord bot", database: "database", sharepoint: "SharePoint site", smb_file: "file share",
  sftp: "SFTP server", winrm: "Windows machine", azure: "Azure subscription", azdo: "Azure DevOps organization", teller: "bank",
  simplefin: "bank", amazon_sp: "seller account", ollama: "Ollama server", chatgpt: "ChatGPT account", hipaa_ai: "HIPAA AI access code", stt_server: "Whisper server",
  image_server: "image server", prometheus: "Prometheus server", screen: "strategy screen",
  whatsapp: null, imessage: null, knowledge: null, handbook: null, local_whisper: null, tinyasr: null,
  coingecko: null, frankfurter: null, yahoo: null, sec_edgar: null, fred: null };
const BY_TYPE = Object.fromEntries(catalogue.cards.map((c) => [c.type, c]));
const shortName = (t) => t.replace(/\s*\(.*?\)\s*/g, " ").replace(/\s+(\/|-)\s.*$/, "").trim();
/** "Outlook mailbox" for "Add another Outlook mailbox" - null where a second card makes no sense. */
export const oneOf = (type) => {
  if (type in ONE) return ONE[type];
  const c = BY_TYPE[type];
  return c ? `${shortName(c.title)} ${UNIT[c.group] || "account"}` : `${type} connection`;
};

// A MAILBOX PRESET (Fastmail, Yahoo, Proton Mail Bridge, Exchange): a catalogue card whose `preset` is an IMAP card with its servers
// filled in - no protocol of its own. Pressing it makes that card; the card remembers which preset it came from (ConfigJson.preset),
// so its steps say the provider's own words and the preset is not offered again.
export const PRESETS = Object.freeze(Object.fromEntries(catalogue.cards.filter((c) => c.preset).map((c) => [c.type, c])));
const cfgOf = (conn) => { try { return JSON.parse(conn?.ConfigJson || "{}"); } catch { return {}; } };
/** The catalogue card a connection was made from, or null. */
export const presetOf = (conn) => { const p = PRESETS[cfgOf(conn).preset]; return p && p.preset.type === conn.Type ? p : null; };
/** The new card's body for a preset - its type, its name and the servers it starts with. */
export const presetBody = (type) => { const p = PRESETS[type];
  return { Type: p.preset.type, Name: p.title, ConfigJson: JSON.stringify({ ...p.preset.config, preset: type }) }; };
/** The presets still to offer: none already made into a card. */
export const presetsLeft = (types, connectors) => types.filter((t) => PRESETS[t] && !(connectors || []).some((c) => cfgOf(c).preset === t));
// A SOURCE THAT ANSWERS ON ITS OWN THREAD (inboxes.REPLY): what a reply becomes there, and where its card's Replies switch starts - on for a
// helpdesk or a chat, off for a public post (the owner, 2026-11-08). The card's own `replies` / `reply_note` once the owner moved them.
export const repliesOf = (type) => CATALOGUE.find((c) => c.type === type)?.replies || null;
export const repliesOn = (type, cfg = {}) => (cfg.replies == null ? !!repliesOf(type)?.on : [true, 1, "1", "true", "on"].includes(cfg.replies));
// THE CONNECTIONS PAGE'S ONE LINE: how many are connected, and how many cards the catalogue holds - it read "1 more in the catalogue"
// over twenty sections of them, counting only the cards not built yet
export const browseSummary = (connected, cards) => `${connected} connected · ${cards.length} in the catalogue`;

// A CARD FOR ANOTHER PLACE OF A KIND HE HAS (outbound.connect_fix's `add`: an agent needed a server or database no card of his points at - the
// owner, 2026-12-14: "probably new card i assume"): where it points is every field but how it signs in, as the server reads it (docsync.WHO)
const WHO = ["username", "user_id", "sender_id", "auth"];
const said = (v) => String(v ?? "").trim().toLowerCase();
/** {server, database, ...} of a Connect link's place - how it signs in left out. */
export const whereOf = (add) => Object.fromEntries(Object.entries(add || {}).filter(([k]) => !WHO.includes(k)));
/** The card of `type` among `cards` whose saved connection is that place (one his Connect made before, or his own) - null for none. */
export function placedCard(cards, type, add) {
  const w = Object.entries(whereOf(add));
  if (!w.length) return null;
  const cfgOf = (c) => { try { return JSON.parse(c.ConfigJson || "{}") || {}; } catch { return {}; } };
  return (cards || []).find((c) => c.Type === type && w.every(([k, v]) => said(cfgOf(c)[k]) === said(v))) || null;
}
/** "Ledger · nw-sql-prod" - the new card's name, by the place it points at: its last field first, a host by its first label. */
export const cardNameFor = (add) => Object.values(whereOf(add)).map((v) => String(v).replace(/^tcp:/i, "").replace(/,\d+$/, "").split(".")[0]).reverse().join(" · ");
