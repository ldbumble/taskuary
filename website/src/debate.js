export function debateChoices(brains) {
  return brains.filter(b => b.pick && !b.signed_out && b.ready !== false)
    .flatMap(b => (b.models?.length ? b.models : [b.model]).filter(Boolean).map(m => {
      const id = typeof m === "string" ? m : m.id;
      return { pick: b.pick, model: id, label: (b.label || b.pick) + " · " + (m.label || id) };
    })).filter(o => o.model);
}

export const same = (a, b) => a?.pick === b?.pick && a?.model === b?.model;
// ...an AI that can lead a swarm (the server's swarm.choose): Claude Code or Codex on its own sign-in, never an AI card
export const canLead = b => b.type === "cli" && ["claude", "codex"].includes(b.cmd) && !!b.pick?.startsWith("cli:") && !b.pick.startsWith("cli:card-") &&
  !b.signed_out && b.ready !== false;
export function swarmChoice(brains, primary) {
  const selected = brains.find(b => b.pick === primary?.pick && canLead(b));
  if (!selected) return null;
  const models = debateChoices([selected]);
  const model = models.find(m => same(m, primary)) || models.find(m => m.model === selected.model);
  return { swarm: true, pick: selected.pick, model: model?.model || "" };
}
// Why the swarm button stands greyed - its AI's sign-in still being asked, or no subscription - "" where it can be pressed or has no place
export const swarmWait = (pick, known) => !pick || known?.ok ? "" : known ? "Agent Swarms needs Claude Code or Codex signed in with a subscription." : "Checking your AI's sign-in…";
export function debateBody(choices, pair) {
  const first = choices.find(c => same(c, pair?.first)), partner = choices.find(c => same(c, pair?.partner));
  if (!first || !partner || same(first, partner)) return null;
  return { pick: first.pick, model: first.model, partner: { pick: partner.pick, model: partner.model } };
}

export function swarmBody(candidate, choice) {
  if (!candidate || !choice?.swarm || candidate.pick !== choice.pick) return null;
  return { ...candidate, vision: (choice.vision || "").trim(), interview: !!choice.interview,
    perspectives: choice.perspectives || [], saveSwarmSkill: !!choice.saveSwarmSkill };
}
