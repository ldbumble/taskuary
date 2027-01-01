// The jobs an AI card can be given, from /api/ai/defaults (aidefaults.state), and whether it has each. Pure, so node --test reads it.
// A model that only decides (`decides`) can hold one: where reports go.
// ...the Assistant's job is named after the app, which says nothing on a card
const SAID = { concierge_ai: "Talking with you in the chat" };
export function jobsFor(st, conn, decides = false) {
  const me = `connector:${conn?.ConnectorId}`, may = (list) => (list || []).some((o) => (o?.value ?? o) === me);
  return (st?.slots || []).filter((s) => (decides ? s.key === "judge_ai" : s.key !== "default_brain" || s.value === me || may(st.agent_options)))
    .map((s) => ({ key: s.key, label: SAID[s.key] || s.label, mine: s.value === me, now: s.key === "judge_ai" && !s.value ? "Each report's own AI" : s.runs?.brain || s.display || "" }));
}
// the row's words, closed: what it does now (dependents.picked_for, the server's own list)
export const jobsValue = (conn) => (conn?.PickedFor?.length ? conn.PickedFor.map((w, i) => (i ? w : w[0].toUpperCase() + w.slice(1))).join(", ") : "Nothing yet");
