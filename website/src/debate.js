export function debateChoices(brains) {
  return brains.filter(b => b.pick && !b.signed_out && b.ready !== false)
    .flatMap(b => (b.models?.length ? b.models : [b.model]).filter(Boolean).map(m => {
      const id = typeof m === "string" ? m : m.id;
      return { pick: b.pick, model: id, label: (b.label || b.pick) + " · " + (m.label || id) };
    })).filter(o => o.model);
}

export const same = (a, b) => a?.pick === b?.pick && a?.model === b?.model;
export function debateBody(choices, pair) {
  const first = choices.find(c => same(c, pair?.first)), partner = choices.find(c => same(c, pair?.partner));
  if (!first || !partner || same(first, partner)) return null;
  return { pick: first.pick, model: first.model, partner: { pick: partner.pick, model: partner.model } };
}
