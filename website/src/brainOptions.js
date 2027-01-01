// Normalize the brain catalogue at the UI boundary as well as on the server. A browser may be
// reloaded against a Taskuary process that has not restarted yet; older /api/brains responses
// contain one CLI row per profile (coding, researcher, analyst...) even though those are all the
// same Claude executable. Keep a selected legacy value when possible, but show each CLI once.

import { canLead } from "./debate.js";

export function normalizeBrainOptions(rows = [], agentModels = {}, selected = []) {
  const wanted = new Map((selected || []).filter(Boolean).map((v, i) => [v, i]));
  const ordered = [...(rows || [])].sort((a, b) =>
    (wanted.get(a.value) ?? Number.MAX_SAFE_INTEGER) - (wanted.get(b.value) ?? Number.MAX_SAFE_INTEGER));
  const seen = new Set();
  return ordered.flatMap((row) => {
    if (!String(row.value || "").startsWith("cli:")) return [row];
    const profile = String(row.value).slice(4);
    const info = agentModels[profile] || {};
    // New servers provide info.cli. The label prefix is the compatibility road for an old one:
    // "claude · coding" and "claude (your CLI)" both reduce to "claude".
    const cli = info.cli || info.cmd || String(row.label || profile).split(/\s(?:·|\()/, 1)[0] || profile;
    const identity = `cli:${cli}`;
    if (seen.has(identity)) return [];
    seen.add(identity);
    // ...said in plain words: "(your CLI)" stood on the agent card as code-speak (the walk's WORDS, 2026-10-18)
    // ...BY ITS ONE NAME, the server's (clis.name_of: "Claude Code", decided 2026-11-12) - never "claude (on this computer)" beside "Claude Code"
    // on the next screen; an old server's "claude · coding" is its command
    return [{ ...row, label: /\s(?:·|\()/.test(row.label || "") || !row.label ? cli : row.label, cli,
      models: row.models?.length ? row.models : (info.choices || []) }];
  });
}

// HAND THE TASK TO ANOTHER AI (the owner, 2026-11-18: "we need button on top of every task to change the backend of this both model, and
// provider of whatever is available in app"): every AI ready here - a coding task's coding_options, any other's general brains - each with
// its models, the one at work marked (`now`). `current` is its pick (`cli:<key>` / `connector:<id>`), `model` the model it runs.
// `why` is the reason the control is greyed: there is nothing else to hand it to.
export const SHOWN = 3;
const cardId = (pick) => /^connector:(\d+)$/.exec(String(pick || ""))?.[1] || "";
// ...the AI cards a chooser lists, by id: whose own lists it reads (ModelPick.useCardModels)
export const cardsOf = ({ coding = false, codingOptions = [], generalBrains = [] } = {}) =>
  (coding ? codingOptions.map((o) => o.value) : generalBrains.map((b) => b.pick)).map(cardId).filter(Boolean);
const modelRows = (ms = []) => ms.map((m) => (typeof m === "string" ? { id: m, label: m } : { id: m?.id, label: m?.label || m?.id })).filter((m) => m.id);
// `named`: the AI's own name where its pick is not one of the rows (the server's willRun / ranOn brain) - the pill says it rather than nothing
// `auto`: a start not yet made (New's box) - its first row is Auto, what routing picks ({brain, model}: the server's general_runs), ticked
// until another is chosen. `live`: an AI card's own list as its provider serves it ({<id>: [...]}, ModelPick.useCardModels) - a card lists no
// models of its own, so HIPAA AI's gemini-4-astra was never a choice (the owner, 2026-11-24)
export function switchChoices({ coding = false, codingOptions = [], generalBrains = [], brainModels = {}, current = "", model = "", read = true, named: own = "",
  auto = null, live = {} } = {}) {
  const cardModels = (pick) => { const ms = generalBrains.find((b) => b.pick === pick)?.models; return ms?.length ? ms : live[cardId(pick)]; };
  const ais = coding
    ? codingOptions.filter((o) => o.ready !== false).map((o) => ({ pick: o.value, label: o.label,
        models: modelRows(o.kind === "cli" ? brainModels[o.key]?.models || brainModels[o.key]?.choices : cardModels(o.value)) }))
    : generalBrains.map((b) => ({ pick: b.pick, label: b.label, note: b.signed_out ? "not signed in" : "", models: modelRows(cardModels(b.pick)) }));
  const on = ais.find((a) => a.pick === current), named = on?.models.some((m) => m.id === model) ? model : "";
  // ...EACH AI ITS FEW MODELS (the 2026-11-18 walk: sixteen model names for one AI): its default and the first SHOWN of the list, the one at
  // work always - the rest `more`, folded under the AI's own "More models" until asked for
  const rows = ais.flatMap((a) => [{ pick: a.pick, model: "", label: a.label, ...(a.note ? { note: a.note } : {}), now: a === on && !named },
    ...a.models.map((m, i) => ({ pick: a.pick, model: m.id, label: m.label, ai: a.label, now: a === on && m.id === named,
      ...(i >= SHOWN && !(a === on && m.id === named) ? { more: true } : {}) }))]);
  // ...and THE PILL NAMES THE MODEL ITS TICK MARKS (the owner, 2026-11-23: "why does this say both claude and codex????" - Codex ticked at its
  // default under a pill reading "Codex · claude-sonnet"): a model its AI does not list is that AI's default; with no list read, as given
  const shown = on?.models.length ? named : model;
  const runs = auto && [auto.brain, auto.model].filter(Boolean).join(" · ");
  const said = on ? `${on.label}${shown ? ` · ${shown}` : ""}` : own ? `${own}${model ? ` · ${model}` : ""}` : auto ? `Auto${runs ? ` · ${runs}` : ""}` : "";
  const why = !read ? "Reading which AIs are ready…" : !ais.length ? "No AI is connected - connect one under Connections."
    : rows.length === 1 || rows.every((r) => r.now) ? "Only one AI is ready - connect another under Connections to hand this to it." : "";
  return { rows: auto ? [{ pick: "", model: "", label: "Auto", note: runs || "what routing picks", now: !on }, ...rows] : rows, said, why };
}

// THE AI OF A TASK, as every box that speaks to its agent reads it (the chat's, Continue's): the one that ran it last, else the one that will (the
// server's willRun) - of a swarm, its lead. null where there is no one AI to pick: two agents share the task
export const LEADS = "The AI that leads this swarm. It assigns its own helpers.";
export function taskAi({ task, detail = null, term = null, agents = {} }) {
  if (!task || task.AgentPair) return null;
  // ...picked while its agent works: the AI his next prompt goes to (the server's general.next_ai), the one at work finishing what it began
  const next = term?.next_ai || detail?.nextAi || null;
  const ran = term?.pick || (term?.alive && term?.cli ? `cli:${term.cli}` : "") || detail?.ranOn?.pick || "", swarm = !!task.SwarmPick;
  const will = ran ? null : swarm ? { ...(detail?.willRun?.pick === task.SwarmPick ? detail.willRun : {}), pick: task.SwarmPick } : detail?.willRun || null, { codingOptions = [], generalBrains = [], brainModels = {}, agentsRead = false } = agents;
  return { coding: ["coding", "cli"].includes(String(task.Kind || "").toLowerCase()), codingOptions, generalBrains: swarm ? generalBrains.filter(canLead) : generalBrains, brainModels,
    current: next?.pick || ran || will?.pick || "", model: next ? next.model || "" : term?.model || detail?.ranOn?.model || will?.model || "", read: agentsRead,
    named: next ? "" : will?.brain || detail?.ranOn?.brain || "", later: !!next };
}

export function confirmProviderSwitch(options, from, next) {
  if (!from || !next?.pick || from === next.pick) return true;
  const current = options?.find(b => b.pick === from);
  const subscription = (from.startsWith("cli:") && !from.startsWith("cli:card-")) ||
    from === "connector:chatgpt" || current?.type === "chatgpt";
  return !subscription || window.confirm(
    `Switch from ${current?.label || from} to ${next.label || next.pick}? The new provider may bill separately.`);
}
