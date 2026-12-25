// IS THIS YOU?, what is decided from its state alone - plain, so a test reads it without drawing the page (FirstRunAbout.jsx).
// the drafts written from the mail - the server's own list (firstrun.DRAFTS)
export const DRAFTS = ["job", "workstreams", "style", "soul"];
export const FIELDS = ["name", "role", "org", "signature", "systems"];
// what the server has, under what he typed: a box or a draft he touched is his, whatever the mail says since
export const under = (mine, data, touched) => ({ ...mine, ...Object.fromEntries(FIELDS.filter((k) => !touched.has(k) && data[k] !== undefined).map((k) => [k, data[k]])) });
export const textsUnder = (mine, drafts, edited) => ({ ...mine, ...Object.fromEntries(DRAFTS.filter((k) => !edited[k]).map((k) => [k, drafts?.[k]?.text || ""])) });
// ONE BUTTON, BY WHERE THE READ IS (the owner, 2026-12-24: "one page ... press one button"): while anything is still being written his tasks are the way
// on, and the page waits for him; written, it is Looks right
export const writing = (a) => a?.reading?.state === "running" || DRAFTS.some((k) => a?.drafts?.[k]?.state === "running");
// ...what is his alone, sent on: only the boxes he touched, so what the mail guessed is never kept as his word
export const typed = (mine, touched) => Object.fromEntries(FIELDS.filter((k) => touched.has(k)).map((k) => [k, mine[k]]));
// the list as he left it; nothing to say (failed, none, still being read), no call at all
export const wsAnswer = (d, text = "", edited = false) => ((d?.state === "ready" || edited) && String(text || "").trim() ? { doc: "workstreams", text } : null);
// the rows About you sends: only the ones the owner changed - an unanswered proposal left alone stays a proposal
export const changedRows = (was, now) => {
  const old = Object.fromEntries(was.map((r) => [r.slug, JSON.stringify([r.name, !!r.personal, r.keep !== false])]));
  return now.filter((r) => old[r.slug] !== JSON.stringify([r.name, !!r.personal, r.keep !== false]))
    .map((r) => ({ slug: r.slug, name: r.name, personal: !!r.personal, keep: r.keep !== false }));
};
