export function debateChoices(brains) {
  return brains.filter(b => ["cli:codex", "cli:claude"].includes(b.pick) && !b.signed_out && b.ready !== false)
    .flatMap(b => (b.models || []).map(m => {
      const id = typeof m === "string" ? m : m.id;
      return { pick: b.pick, model: id, label: (b.pick === "cli:claude" ? "Claude" : "Codex") + " · " + (m.label || id) };
    })).filter(o => o.model);
}

export const same = (a, b) => a?.pick === b?.pick && a?.model === b?.model;
export function debateBody(choices, pair) {
  const builder = choices.find(c => same(c, pair?.builder)), reviewer = choices.find(c => same(c, pair?.reviewer));
  if (!builder || !reviewer || same(builder, reviewer)) return null;
  return { pick: builder.pick, model: builder.model, reviewer: { pick: reviewer.pick, model: reviewer.model } };
}
