// WHAT TASKUARY KNOWS ABOUT HOW YOU WORK, BY SUBJECT (slice 6 of the memory redesign, 2026-10-25): Visualize drew one LIVE bucket that
// "rides into every prompt" - false since each reader takes its own sections. Now it is the five subjects, each saying who reads it
// (served by /api/learned/graph from the reader matrix, learned_cut.READS), the people lines under the person they are about, and
// what still waits: Watching and Proposed. Pure, so node --test reads it.
export const MARKS = { write: "Write it", edit: "Edit", keep: "Keep", wrong: "Wrong", forget: "Forget" };
export const MARK_HINT = {
  write: "Say what you are working toward - the Factory picks its ideas for it, and nothing rewrites it",
  edit: "Say it in your own words - it is yours from then on, and nothing rewrites it",
  keep: "Keep this line - it is yours from now on, in these words, and nothing rewrites it",
  wrong: "This was never true - it leaves, and Taskuary never writes it back",
  forget: "Not now - it leaves, and comes back only if much more evidence says it again",
};
const PUT_DOWN = new Set(["wrong", "forgotten", "closed", "retired", "dropped"]);

// the moves a line takes: your own line only Forget (it is not something Taskuary learned wrong); a learned one Wrong and Forget - never a
// Keep: nothing asks you to confirm what was learned, your own actions do (the owner, 2026-11-23: "we don't want to have to confirm manually")
export const marksFor = (l) => (!l?.key ? [] : l.own && !l.taught ? ["forget"] : ["wrong", "forget"]);
// ...and a What changed row carries them once, on the newest row of a line that is not already put down
// (an owner's own line - standing "own" - Forget alone; one no longer anywhere - "gone" - nothing)
export const changeMarks = (r) => (!r?.key || !r.newest || PUT_DOWN.has(r.standing) || r.standing === "gone" ? []
  : r.standing === "own" ? ["forget"] : ["wrong", "forget"]);

// people lines under each person (their address), in the order they first appear; lines naming nobody last
export const byPerson = (ls) => {
  const out = new Map();
  for (const l of ls) { const k = l.subject || ""; if (!out.has(k)) out.set(k, []); out.get(k).push(l); }
  return [...out].sort(([a], [b]) => (a === "") - (b === "")).map(([subject, lines]) => ({ subject, lines }));
};

// the four as an older server (or the demo's recorded page) names none: the same words learned_cut.reads_label says. What he promised is
// not one of them: it is owed, on the task it was made on (owed.py, 2026-12-12)
export const SECTIONS = [
  { slug: "people", title: "Your people", reads: "read by triage (priority only) · drafts · the Factory · Taskuary · agents" },
  { slug: "care", title: "What you care about", reads: "read by triage · the Factory · Taskuary · agents" },
  { slug: "work", title: "How you work", reads: "read by triage · drafts · the Factory · Taskuary · agents" },
  { slug: "bring", title: "What to bring up", reads: "read by triage · Taskuary · agents" },
];

// [{slug, title, reads, lines, people?}] - the four subjects in the document's order, then Watching and Proposed
export const groupLines = (g) => {
  const ls = g?.lines || [];
  const subj = (g?.sections?.length ? g.sections : SECTIONS).map((s) => {
    const lines = ls.filter((l) => l.status === "live" && l.section_slug === s.slug);
    // ...and a profile with no goal yet is a line he can write it on (memory.no_goal)
    if (s.slug === "driving") lines.push(...(g?.no_goal || []).map((p) => ({ key: p.key, text: "", profile: p.name, goal: "driving", empty: true })));
    return { ...s, lines, ...(s.slug === "people" ? { people: byPerson(lines) } : {}) };
  });
  return [...subj,
    { slug: "watching", title: "Still being learned", reads: "used once your own actions bear it out", lines: ls.filter((l) => l.status === "hypothesis") },
    { slug: "proposed", title: "Proposed", reads: "your call - each would hide mail", lines: ls.filter((l) => l.status === "proposed") }];
};

// a person's page in the Docs tree (people_pages.py: person-<address>) - linked only where it exists
export const personDoc = (subject, people = []) => {
  const name = subject ? `person-${subject}` : "";
  return name && people.some((p) => (p?.name || p) === name) ? name : "";
};
