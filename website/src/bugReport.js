// The GitHub issue, built from exactly the text the popup shows (the person may have edited it).
// The tracker link carries everything in the query string, so it has a ceiling: past `max` encoded
// characters the technical parts go first - Log, then Error - and only then the explanation's tail.
// The title and the start of "What happened" are what a maintainer needs to triage, so they stay.
const NEW = "https://github.com/ldbumble/taskuary/issues/new", NOTE = "(cut - the full report was copied to your clipboard)";

export const issueBody = (d) => `### What happened
${d.explanation}

### Where
${d.where}

### Error
${d.error}

### Environment
${d.env}

<details><summary>Log lines</summary>

${d.log}
</details>

fingerprint: ${d.fingerprint}
`;

export const fullReport = (title, body) => `${title}\n\n${body}`;

// a wish is labelled as one; GitHub keeps `labels` only for a maintainer, so the title says it too (bugreport.PREFIX)
const link = (title, body, kind) => `${NEW}?${new URLSearchParams({ title, body, labels: kind === "feature" ? "enhancement" : "bug" })}`;

// a slice that never ends in half a surrogate pair (it would encode as U+FFFD)
const head = (s, n) => { const t = s.slice(0, n); return /[\ud800-\udbff]$/.test(t) ? t.slice(0, -1) : t; };
const LOG = "<details><summary>Log lines</summary>";
const SCRIPT = "\n### Agent script\n\n";

export function issueUrl(title, body, max = 7500, kind = "bug") {
  const link_ = (t, b) => link(t, b, kind), ok = (t, b) => link_(t, b).length <= max, done = (t, b) => ({ url: link_(t, b), cut: true });
  // the longest n for which f(n) still holds (encoded length only grows with n)
  const fit = (n, f) => { let lo = 0, hi = n; while (lo < hi) { const m = (lo + hi + 1) >> 1; if (f(m)) lo = m; else hi = m - 1; } return lo; };
  if (ok(title, body)) return { url: link_(title, body), cut: false };
  let b = body;
  // Never put a partial command or a broken script into an issue. Copy keeps the entire report.
  const script = b.lastIndexOf(SCRIPT);
  if (script >= 0 && /^    /.test(b.slice(script + SCRIPT.length))) {
    b = b.slice(0, script) + SCRIPT + NOTE;
    if (ok(title, b)) return done(title, b);
  }
  const i = b.lastIndexOf(LOG), j = i < 0 ? -1 : b.indexOf("</details>", i);     // the last one: an Error may quote the tag
  if (j >= 0) b = `${b.slice(0, i)}${LOG}\n\n${NOTE}\n${b.slice(j)}`;
  if (!ok(title, b)) b = b.replace(/### Error\n[\s\S]*?(?=\n### Environment|$)/, `### Error\n${NOTE}\n`);
  if (ok(title, b)) return done(title, b);
  const m = b.match(/(### What happened\n)([\s\S]*?)(\n\n### |$)/);          // then the explanation's tail
  if (m) {
    const at = m.index + m[1].length, mk = (n) => `${b.slice(0, at)}${head(m[2], n)}\n${NOTE}${b.slice(at + m[2].length)}`;
    const n = fit(m[2].length, (k) => ok(title, mk(k)));
    if (ok(title, mk(n))) return done(title, mk(n));
  }
  const mkb = (n) => `${head(b, n)}\n${NOTE}`;                                 // headings edited away or other parts huge: cut the body itself
  b = mkb(fit(b.length, (k) => ok(title, mkb(k))));
  if (ok(title, b)) return done(title, b);
  return done(head(title, fit(title.length, (k) => ok(head(title, k), b))), b);
}

// The popup edits the explanation and the technical part apart; the technical part keeps its headings so issueUrl can still
// cut by them. The screenshot line is its own section: inside "What happened" the explanation's cut could take it.
export const SHOT = "Paste the screenshot here.";
// ...a wish has no error, log or place it broke: only the version it was asked of
export const techOf = (d) => {
  if (d.kind === "feature") return `### Environment\n${d.env}\n`;
  const log = d.actions?.length ? `Recent actions: ${d.actions.join(" · ")}\n\n${d.log}` : d.log, b = issueBody({ ...d, log, explanation: "" });
  return b.slice(b.indexOf("### Where"));
};
export const joinBody = (explanation, tech, shot = false, kind = "bug", analysis = "", script = "") => {
  const section = kind !== "feature" && analysis.trim() ? `### Agent analysis\n${analysis.trim()}\n\n` : "";
  // Indent every line as literal code. A command or agent message can contain arbitrary Markdown.
  const trace = kind !== "feature" && script.trim() ? SCRIPT + script.replace(/\r\n?/g, "\n").replace(/^/gm, "    ") : "";
  return `### ${kind === "feature" ? "The request" : "What happened"}\n${explanation}\n\n${section}${shot ? `### Screenshot\n${SHOT}\n\n` : ""}${tech}${trace}`;
};
