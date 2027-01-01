// What the search box's answers look like (SearchEverything.jsx; the server's search.py): what each kind of hit is called,
// the order the kinds are listed in, their counts and the matched words picked out of a line.
import { railStatus, rowWhy } from "./railStatus.js";
import { age, band } from "./timeWords.js";
import { canvasRequestFromHash } from "./canvasLinks.js";

export const KINDS = {
  task:    { label: "Task",    group: "Tasks" },
  // ...and the people the To and Cc pickers know (/api/people/search, the same directory - the owner, 2026-10-28): a pick searches their mail
  person:  { label: "Person",  group: "People" },
  email:   { label: "Email",   group: "Email" },
  chat:    { label: "Chat",    group: "Chats" },
  pr:      { label: "PR",      group: "Code" },
  issue:   { label: "Issue",   group: "Code" },
  advisor: { label: "Factory", group: "Factory" },
  report:  { label: "Report",  group: "Reports" },
  ticket:  { label: "Ticket",  group: "Other" },
  note:    { label: "Note",    group: "Other" },
  item:    { label: "Item",    group: "Other" },
  source:  { label: "Source",  group: "Sources" },
  // the app's own places (search.py's registry): a hit opens the page at it
  setting:   { label: "Setting", group: "Settings" },
  connector: { label: "Connection", group: "Connections" },
  skill:     { label: "Skill",   group: "Skills" },
  hub:       { label: "Hub post", group: "Hub" },
  page:      { label: "Page",    group: "Pages" },
};
const low = (s) => String(s || "").toLowerCase();
const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
export const GROUPS = ["Tasks", "People", "Email", "Chats", "Code", "Factory", "Reports", "Skills", "Hub", "Pages", "Connections", "Settings", "Sources", "Other"];
// THE PAGE HE IS ON BREAKS THE TIE (the owner, 2026-12-25: "one unified search that you can find it directly from there too"): of two groups whose
// names answer as well, the ones that page is made of stand first
export function groupsHere(hash) {
  const r = canvasRequestFromHash(hash) || {};
  return r.area === "reports" ? (r.state?.section === "skills" ? ["Skills", "Reports"] : ["Reports", "Skills"]) : { connections: ["Connections"], hub: ["Hub"], settings: ["Settings", "Pages"], about: ["Pages"] }[r.area] || [];
}
export const kindOf = (h) => KINDS[h?.type] || KINDS.item;
// the kinds a group holds, for the filter that shows all of it (searchWords.KIND_WORDS)
export const kindsIn = (group) => Object.keys(KINDS).filter((k) => KINDS[k].group === group);

// the directory's people for the words typed, as hits (peoplesearch.py's rows: {to, name, company, org}) - an address once
export const personHits = (rows, seen = new Set()) => (rows || []).filter((r) => r?.to && !seen.has(String(r.to).toLowerCase()) && seen.add(String(r.to).toLowerCase()))
  .map((r) => ({ type: "person", id: `person:${String(r.to).toLowerCase()}`, title: r.name || r.to, to: r.to, company: r.company || r.org || "" }));

// The hits in list order - grouped by kind, each group in the server's own order (best match first). `flat` is what the arrow keys walk.
// A MIXED LIST SHOWS A FEW OF EACH KIND (2026-12-25): thirty mails stood between the tasks and everything after them. `few` cuts each group;
// its header says how many there are and shows them all (`is:email`), where nothing is cut
const FEW = { People: 4, Skills: 4, Hub: 4, Pages: 4, Connections: 3, Settings: 4 };
// A NAME BEATS A MENTION (2026-12-25: "mail" on Settings listed six settings whose description says mail, and Mail rules under them): how well a hit's
// own name answers the words - -1 is them exactly ("memory" is the
// Memory page, under every task that starts with the word until 2027-01-01), 0 starts with them, 1 has them all, 2 only its text does. The groups stand in that order, then in GROUPS'. A
// mail's subject is not its name: starting with the word lifts it no higher than having it
const NAMELESS = new Set(["email", "chat", "pr", "issue", "advisor", "ticket", "note", "item"]);
export function nameRank(h, words) {
  if (!words?.length) return 0;
  const t = low(h.title), all = words.every((w) => new RegExp(`(?<![\\p{L}\\p{N}])${esc(low(w))}`, "u").test(t));
  if (t === low(words.join(" ")) && !NAMELESS.has(h.type)) return -1;
  return !all ? 2 : t.startsWith(low(words.join(" "))) && !NAMELESS.has(h.type) ? 0 : 1;
}
export function arrange(hits, few = 0, words = [], here = []) {
  const by = {}, rank = (h) => nameRank(h, words);
  for (const h of hits || []) (by[kindOf(h).group] ||= []).push(h);
  // inside a group too, but for tasks and mail, whose own order says more: what is open first, the newest first
  for (const g of Object.keys(by)) if (!by[g].some((h) => h.mid || h.type === "task")) by[g].sort((a, b) => rank(a) - rank(b));
  const groups = [...new Set([...here, ...GROUPS])].filter((group) => by[group]?.length).map((group) => ({
    group,
    hits: few ? by[group].slice(0, here.includes(group) ? few : FEW[group] || few) : by[group],
  }));
  // A result below the display limit cannot promote its group.
  const best = ({ hits }) => Math.min(...hits.map(rank));
  groups.sort((a, b) => best(a) - best(b));
  return { groups, flat: groups.flatMap((g) => g.hits) };
}

// HOW MANY THERE WERE, not how many came back (the 2026-10-19 UI walk): the list is cut - eight tasks, thirty threads - and the
// footer said "15 of 15" over it. The server counts each type past its cap (search.py `totals`); a group is never fewer than it
// shows, and `capped` - the mail index stopped counting - makes it "30+"
export function totalOf(res, group = "") {
  const t = res?.totals || {}, hits = res?.hits || [];
  const types = new Set([...Object.keys(t), ...hits.map((h) => h.type)].filter((k) => !group || kindOf({ type: k }).group === group));
  const n = [...types].reduce((a, k) => a + Math.max(t[k] || 0, hits.filter((h) => h.type === k).length), 0);
  const mail = [...types].some((k) => !["task", "person", "source", "setting", "connector", "skill", "hub", "page"].includes(k));
  return { n, more: !!res?.capped && mail };
}
export const countWords = ({ n, more }) => `${n}${more ? "+" : ""}`;

// A PERSON OPENED WITH NOTHING ON RECORD (the 2026-10-28 flow walk): Enter on a person puts their address in the box, and for someone who
// never wrote in the list came back as that one person - Enter on them again did the same, a press that led nowhere. Their name, so the
// list can say there is nothing from or about them yet; '' while anything else answers the address
export const aloneAs = (res) => {
  const q = String(res?.q || "").trim().toLowerCase(), hits = res?.hits || [];
  return q.includes("@") && hits.length && hits.every((h) => h.type === "person" && String(h.to || "").toLowerCase() === q) ? hits[0].title || hits[0].to : "";
};
// MESSAGE THEM (the owner's idea, trust audit F6, 2026-10-28): the channels a person can be written on, out of what New's own Send something
// can send to (/api/send-targets) - email to their address, and any chat whose known conversation is theirs, by address or by name. Each is
// {channel, to, name}, the To that New's compose is opened with
export const channelsFor = (person, targets) => {
  const to = String(person?.to || "").trim(), name = String(person?.title || person?.name || "").trim(), low = (s) => String(s || "").trim().toLowerCase();
  return (targets || []).flatMap((t) => {
    if (t.channel === "email") return to.includes("@") ? [{ channel: "email", to, name }] : [];
    const hit = (t.to || []).find((c) => (to && low(c.to) === low(to)) || (name && low(c.name) === low(name)));
    return hit ? [{ channel: t.channel, to: hit.to, name: hit.name || name }] : [];
  });
};
// ...and the link that opens New's Send something with it filled in (canvasLinks reads it back)
export const messageLink = ({ channel, to, name }) => `#new-task&${new URLSearchParams({ kind: "send", channel, to, ...(name ? { name } : {}) })}`;
export const nothingYet = (name) => `Nothing from or about ${name} yet - what they send, and the tasks they are on, come up here.`;

// ONE WAY TO SAY NOTHING WAS FOUND, on every page with a box (the 2026-10-19 UI walk: each said it its own way, and none said where
// else to look). A page names what it searched, and offers the same words to the search for everything (CanvasBrowse)
export const nothingMatches = (q, where = "") =>
  `Nothing matches “${String(q || "").trim()}”${where ? ` in ${where}` : ""}.`;

// The words typed, as the server reads them, for marking matches. A word is matched as a prefix of a word in the line,
// the way the index matched it - "digic" marks the start of "DigiCert", not every "ic".
// ...without the filters among them - `is:open`, `from:erin` - which are no word of any line (searchWords.js; search.read)
const FILTER = /(?<!\S)(?:is|in|from|when|status|done):(?:"[^"]*"?|\S*)/gi;
export const terms = (q) => (String(q || "").replace(FILTER, " ").match(/[\w@.\-]+/g) || []).filter((w) => w.length > 1 || /\d/.test(w));
// is there anything to ask the server for: a word, or a filter with something after it
export const asks = (q) => terms(q).length > 0 || (String(q || "").match(FILTER) || []).some((f) => /:"?[^"\s]/.test(f));
export function marks(text, words) {
  const s = String(text || "");
  if (!s || !words?.length) return [{ t: s, hit: false }];
  const re = new RegExp(`(?<![\\p{L}\\p{N}])(${words.map(esc).sort((a, b) => b.length - a.length).join("|")})`, "giu");
  const out = [];
  let at = 0;
  for (const m of s.matchAll(re)) {
    if (m.index > at) out.push({ t: s.slice(at, m.index), hit: false });
    out.push({ t: m[0], hit: true }); at = m.index + m[0].length;
  }
  if (at < s.length) out.push({ t: s.slice(at), hit: false });
  return out;
}

// the small grey line under a title: who, where, and the task it is on when the title is not already the task
export function meta(h) {
  // ...a task found by a line of its agent chat says so, and whose line it was (search.py _chat, F28)
  // ...and one still on the rail says what its rail row says (`row`, search.py: the rail's own item, read by the rail's own functions) -
  // "ready to send", never its kind and source (the audit, 2026-11-15: "reply · email" beside a row that said "ready to send")
  if (h.type === "task") return [(h.row && (railStatus(h.row)?.word || rowWhy(h.row))) || h.sub, h.tag, h.who, h.status && ["done", "dropped"].includes(h.status) ? (h.status === "done" ? "closed" : "dropped") : ""].filter(Boolean);
  // a WhatsApp source is titled by its name or number; its JID is the small line (search.py `sub`)
  if (h.type === "source") return [h.channel, h.sub].filter(Boolean);
  if (h.type === "person") return [h.to, h.company].filter(Boolean);
  // ...the page it is on stands over its group already: "Settings · Agents" is "Agents"
  if (h.href) return [String(h.where || "").replace(/^(Settings|Connections)( · |$)/, ""), h.sub].filter(Boolean);
  return [h.who, h.where && h.where !== h.who ? h.where : ""].filter(Boolean);
}
// ...and its age is the rail's: when it arrived, in the gutter's own short form (timeWords.band) - any other hit, when it was sent or closed
export const hitAge = (h, now) => (h?.row ? band(h.row.arrived_at, now) : h?.when ? age(h.when, now) : "");
// the chat line a hit was found in (GeneralWorkspace data-tq-chat-line): the task opens scrolled to it - "" for any other hit
export const lineOf = (h) => (/^comment-\d+$/.test(String(h?.line || "")) ? `[data-tq-chat-line="${h.line}"]` : "");
