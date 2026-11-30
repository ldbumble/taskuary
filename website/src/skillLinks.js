// HIS SKILL, NAMED ANYWHERE AN AGENT USES IT, OPENS (the owner, 2026-11-30: "anytime it uses skill it should be hyper text to see it"): the
// skill read on a step's row, and a skill named in the agent's own words - by its exact name, one of his skills (structure: a known name, never
// a reading of what the words mean) - link to it on Reports -> Skills (#skill=<slug>, canvasLinks). And a skill the words name that the turn
// never opened says so on its steps: the brief every agent carries lists his skills by name only, so naming one is not having read it.
// Pure, so test/skillLinks.test.mjs holds it. `skills`: [{ slug, title }] as /api/skills lists them.
export const skillHref = (slug) => `#skill=${slug}`;
// ...a name as the server finds it (skills.key): the folder of that exact name, else its slug
const slugify = (t) => String(t || "").toLowerCase().replace(/[^a-z0-9]+/g, "-").slice(0, 60).replace(/^-+|-+$/g, "") || "skill";
export const skillOf = (name, skills) => {
  const n = String(name || "").trim();
  return !n ? null : (skills || []).find((b) => b.slug === n) || (skills || []).find((b) => b.slug === slugify(n)) || null;
};

// A NAME IN HIS AGENT'S WORDS, AS WRITTEN: in a code span or in quotes, whole - or bare where it is a name of several words joined ("vendor-
// payment-question"); one word alone ("website") is a word of the sentence as often as a name, and is linked only marked as one. Never inside
// a fence, a link or a web address
const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const SKIP = /(```[\s\S]*?(?:```|$)|\[[^\]\n]*\]\([^)\n]*\)|<?https?:\/\/[^\s>)]+>?)/;
const named = (skills) => {
  const all = (skills || []).map((b) => b.slug).filter(Boolean).sort((a, b) => b.length - a.length);
  if (!all.length) return null;
  const any = all.map(esc).join("|"), joined = all.filter((x) => x.includes("-")).map(esc).join("|");
  return new RegExp(`(\`[^\`\\n]*\`)|(['"‘“])(${any})(['"’”])${joined ? `|(?<![\\w\\-/#=.@])(${joined})(?![\\w\\-])` : ""}`, "g");
};
const each = (text, skills, f) => {
  const re = named(skills);
  if (!re) return String(text || "");
  return String(text || "").split(SKIP).map((seg, i) => (i % 2 ? seg : seg.replace(re, (all, code, q1, inQ, q2, bare) => {
    const n = code ? code.slice(1, -1) : inQ || bare, b = (skills || []).find((x) => x.slug === n);
    return b ? f(b.slug, all, { code: !!code, q1, q2 }) : all;
  }))).join("");
};
// the slugs of his skills a text names, each once, in order
export const skillsNamed = (text, skills) => { const out = []; each(text, skills, (slug, all) => { if (!out.includes(slug)) out.push(slug); return all; }); return out; };
// ...and the text with each one a link to it
export const linkSkills = (text, skills) => each(text, skills, (slug, all, { code, q1, q2 }) => (code ? `[${all}](${skillHref(slug)})`
  : q1 ? `${q1}[${slug}](${skillHref(slug)})${q2}` : `[${slug}](${skillHref(slug)})`));

// A TURN'S SKILLS, AS IT USED THEM: a skill row of his (the `skills` tool, or another door the server reads as it - skills.read_by) carries the
// slug it links to; one asking for a skill he has none of says so; and once the turn is over, each skill its words name that it never opened is a
// row saying so (`said`: the turn's answer, beside the words among its steps). The same parts back where nothing of his is named or read
const q = (s) => `'${String(s).length > 60 ? `${String(s).slice(0, 59)}…` : s}'`;
export function skillTurn(parts, said, skills, live = false) {
  if (!skills?.length) return parts;
  const read = new Set();
  let changed = false;
  const out = (parts || []).map((p) => (p.type !== "work" ? p : { ...p, steps: p.steps.map((s) => {
    if (s.kind !== "skill" || !s.skill) return s;
    const b = skillOf(s.skill, skills); changed = true;
    if (b) { read.add(b.slug); return { ...s, slug: b.slug }; }
    return { ...s, kind: "read", summary: `Asked for a skill called ${q(s.skill)} - you have none by that name` };
  }) }));
  const text = [...(parts || []).filter((p) => p.type === "said").map((p) => p.text), said || ""].join("\n\n");
  const unread = live ? [] : skillsNamed(text, skills).filter((slug) => !read.has(slug));
  if (!unread.length) return changed ? out : parts;
  const rows = unread.map((slug) => ({ id: `named:${slug}`, kind: "skill", summary: `Named your skill ${q(slug)} but did not open it`, slug, status: "done", unread: true }));
  const w = out.findLastIndex((p) => p.type === "work");
  return w < 0 ? [...out, { type: "work", id: "named-skills", steps: rows }] : out.map((p, i) => (i === w ? { ...p, steps: [...p.steps, ...rows] } : p));
}
