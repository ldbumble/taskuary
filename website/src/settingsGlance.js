// WHAT A SECTION OF SETTINGS IS SET TO, on its card (the owner, 2026-12-25: each card shows what's actually set, not just "6 settings"). Which knobs a card
// names, and their words, are settings_schema.json's `glance` - the vocabulary is one file. Pure, so node --test reads it.
import schema from "../../taskuary/settings_schema.json" with { type: "json" };

const fill = (say, n, of) => say.replace("{n}", n).replace("{of}", of);
const channels = (f, m, v) => {
  const on = v.split(",").map((x) => x.trim()).filter((x) => m.options.includes(x));
  return !on.length ? f.none : on.length === m.options.length ? f.all : fill(f.some, on.length, m.options.length);
};
// one knob's value in a card's words. `row` is /api/settings' own; a knob it does not send says nothing
export const glanceWord = (f, m, row) => {
  if (!row) return "";
  const v = String(row.Value ?? row.Default ?? "").trim();
  if (f.unset && !row.UpdatedBy) return f.unset;
  if (f.set) return v ? f.set : f.blank;                       // his own words stay on their page
  if (m.type === "channels") return channels(f, m, v);
  if (v === "") return f.blank || "";
  if (m.type === "switch") return v === "1" ? "on" : "off";
  if (f.zero && Number(v) === 0) return f.zero;
  if (f.one && Number(v) === 1) return f.one;
  if (f.say) return fill(f.say, v);
  return f.words?.[v] || m.optionLabels?.[v] || v.replaceAll("_", " ");
};
// a section's card: [{ label, value }]. The labels are known before anything is read, so a card has its size at once and only its values come in
export const glance = (group, rows, slots) => (schema.glance[group] || []).map((f) => ({ label: f.label,
  value: f.slot ? (slots || []).find((s) => s.key === f.slot)?.runs?.brain || "" : glanceWord(f, schema.knobs[f.knob], (rows || []).find((r) => r.Name === f.knob)) }));
