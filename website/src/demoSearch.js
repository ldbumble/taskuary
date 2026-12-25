// THE SEARCH IN THE PUBLIC DEMO: the same words over the recording, no server to ask (search.py is the real one). The pages' own boxes used to
// filter what they had drawn; with the one search in their place (2026-12-25) the demo has to answer it.
import { DAY_FILTERS, everythingWords, passes, readWords } from "./searchWords.js";
import { settingHref } from "./canvasLinks.js";

const CHAT = ["teams", "whatsapp", "slack", "telegram", "discord", "imessage"];
const short = (s) => String(s || "").replace(/\s+/g, " ").trim().slice(0, 150);
const closed = (s) => ["done", "dropped"].includes(s);

function rows(state, knobs) {
  const data = (k) => state[k]?.data || [], tasks = new Map(data("/api/tasks").map((t) => [t.TaskId, t])), cfg = (s) => { try { return JSON.parse(s.ConfigJson || "{}"); } catch { return {}; } };
  const kind = (m) => (m.Channel === "github" ? (/\/pull\//.test(m.SourceLink || "") ? "pr" : "issue") : CHAT.includes(m.Channel) ? "chat" : ["email", "report"].includes(m.Channel) ? m.Channel : "note");
  return [
    ...[...tasks.values()].map((t) => ({ type: "task", id: `task:${t.TaskId}`, tid: t.TaskId, ref: `TQ-${String(t.TaskId).padStart(4, "0")}`, title: t.Title, snippet: short(t.Summary), status: t.Status, at: t.UpdatedAt, when: t.UpdatedAt })),
    ...data("/api/feed").map((m) => ({ type: kind(m), id: `msg:${m.MessageId}`, mid: m.MessageId, tid: m.TaskId || undefined, title: m.Subject || short(m.Preview), who: m.FromName, channel: m.Channel, snippet: short(m.Preview), at: m.SentAt, when: m.SentAt, status: tasks.get(m.TaskId)?.Status })),
    ...data("/api/sources").filter((s) => s.Channel === "report").map((s) => ({ type: "report", id: `report:${s.SourceId}`, title: cfg(s).title || s.Address, href: `#report=${s.SourceId}` })),
    ...data("/api/hub").map((p) => ({ type: "hub", id: `hub:${p.LoreId}`, title: p.Title, sub: p.Topic, snippet: short(p.Body), href: `#hub&post=${p.LoreId}` })),
    ...data("/api/connectors").map((c) => ({ type: "connector", id: `con:${c.ConnectorId}`, title: c.Name || c.Type, sub: c.Active ? "connected" : "not connected", href: `#connector=${c.ConnectorId}`, more_words: c.Type })),
    ...Object.entries(knobs).map(([k, m]) => ({ type: "setting", id: `set:${k}`, title: m.label, where: m.group, snippet: short(m.desc), href: settingHref(m.group, k) })),
    ...data("/api/people").map((p) => ({ type: "person", id: `person:${p.Email}`, title: p.Name, to: p.Email, company: "" })),
  ];
}

export const demoWords = (state) => ({ channels: [...new Set((state["/api/feed"]?.data || []).map((m) => m.Channel))], people: (state["/api/people"]?.data || []).map((p) => ({ name: p.Name, to: p.Email })) });
export function demoSearch(state, q, knobs = {}) {
  const { on, plain } = readWords(q, everythingWords(demoWords(state))), asked = plain.toLowerCase().split(/\s+/).filter(Boolean);
  if (!on.length && !asked.length) return { q, hits: [], totals: {} };
  const says = (w) => (h) => w.key === "in" ? h.channel === w.value : w.key === "from" ? String(h.who || "").toLowerCase().includes(w.value.toLowerCase()) : w.key === "when" ? DAY_FILTERS[w.value]?.(String(h.at || "").slice(0, 10))
    : w.value === "open" || w.value === "closed" ? !!h.status && closed(h.status) === (w.value === "closed") && (h.type === "task" || on.some((o) => o.key === "is" && o !== w)) : h.type === w.icon;
  // how it stands and what it is are two questions, though both are `is:`
  const ask = on.map((w) => ({ ...w, key: ["open", "closed"].includes(w.value) ? "stands" : w.key, test: says(w) }));
  const text = (h) => [h.title, h.who, h.to, h.sub, h.where, h.snippet, h.ref, h.more_words].join(" ").toLowerCase(), names = (h) => asked.every((w) => String(h.title || "").toLowerCase().includes(w));
  const hits = rows(state, knobs).filter((h) => passes(ask, h) && asked.every((w) => new RegExp(`(^|[^a-z0-9])${w.replace(/[^\w@-]/g, "\\$&")}`).test(text(h)))).sort((a, b) => names(b) - names(a));
  // ...counted whole, and no more of a kind than the server sends (search.N_KIND)
  const totals = {};
  return { q, hits: hits.filter((h) => (totals[h.type] = (totals[h.type] || 0) + 1) <= 40), totals };
}
