// A TITLE AN AGENT'S PROGRAM MADE OF ITS TOOL'S NAME AND WHAT THE TOOL WAS HANDED IS NO WORD OF THE AGENT'S (the owner, 2026-12-29: the words of each
// step on the canvas "I need that to be perfect"): `grep -n "round" src/`, "Find **/*.csv", "Edit src/totals.py", "Searching for: sales tax", "Tool:
// github/get_pull_request", a bare `read`, a page's whole address with the key in its query. Each adapter writes its own (claude-agent-acp, codex-acp,
// Gemini, OpenCode, Cursor, Copilot), so one act read six ways, in no tense, half of them in a program's syntax. Here such a title is taken apart
// into the tool and what it was given, by its SHAPE alone - never by which agent sent it - and describeCall says it, one wording for all of them.
// A title in no such shape is the agent's own words, and stays.
const unquote = (s) => String(s || "").trim().replace(/^(["'`])([\s\S]*)\1$/, "$2").trim();
// a path or a file as such: a separator in it, an ending, or a dot file - one word of a sentence is none ("Read the notes")
const PATH = String.raw`["']?((?:[A-Za-z]:)?[^"'\s:]*[\\/][^"':]*?|[^"'\s:]+\.[A-Za-z0-9]{1,10}|\.[\w.-]+)["']?`;
const at = (re, flags = "i") => new RegExp(`^(?:${re})$`, flags);
const files = (s) => { const f = s.split(/,\s+/).map(unquote); return { file_path: f[0], ...(f.length > 1 ? { changes: f.map((path) => ({ path })) } : {}) }; };
const SPAN = String.raw`(?:\s+\((?:from line )?(\d+)(?:\s*-\s*(\d+))?\))?`;
const FILES = String.raw`(${PATH}(?:,\s+${PATH})*)`;
const URL_ = String.raw`(https?:\/\/\S+)`;

// each shape -> [the tool, what it was given]; `kind`, ACP's own, where the words alone could be either
const SHAPES = [
  [at(String.raw`(?:read(?:ing)?|view(?:ing|ed)?|open(?:ing|ed)?)\s+(?:file\s+)?${PATH}${SPAN}`), (m) => ["read", { file_path: m[1], ...(m[2] ? { from: m[2], to: m[3] || "" } : {}) }]],
  [at(String.raw`view\s+image\s+(.+)`), (m) => ["viewimage", { file_path: unquote(m[1]) }]],
  [at(String.raw`(?:edit(?:ing|ed)?|updat(?:e|ing|ed)|patch(?:ing|ed)?)\s+(?:file\s+)?${FILES}`), (m) => ["edit", files(m[1])]],
  [at(String.raw`(?:writ(?:e|ing)(?:\s+to)?|creat(?:e|ing))\s+(?:file\s+)?${PATH}`), (m) => ["write", { file_path: m[1] }]],
  [at(String.raw`delet(?:e|ing)\s+(?:file\s+)?${PATH}`), (m) => ["delete", { file_path: m[1] }]],
  [at(String.raw`${PATH}:\s[\s\S]*\s=>\s[\s\S]*`), (m) => ["edit", { file_path: m[1] }]],                                  // Gemini: "a.py: old => new"
  [at(String.raw`list(?:ing)?\s+(?:files\s+in\s+)?(\.|${PATH})`), (m) => ["ls", { path: m[2] || m[1] }]],
  [at(String.raw`(?:fetch(?:ing)?|open(?:ing)?(?:\s+page)?|read(?:ing)?)\s*:?\s+${URL_}`), (m) => ["webfetch", { url: m[1] }]],
  [at(String.raw`${URL_}(?:\s+\(.*\))?`), (m) => ["webfetch", { url: m[1] }]],
  [at(String.raw`(?:finding|find\s+in\s+page):\s+([\s\S]+?)(?:\s+in\s+${URL_})?`), (m) => ["findinpage", { pattern: unquote(m[1]), url: m[2] || "" }]],
  [at(String.raw`processing urls and instructions from prompt:\s+([\s\S]+)`), (m) => ["webfetch", { prompt: m[1] }]],
  [at(String.raw`(?:searching\s+for|web\s+search|search(?:ing)?\s+the\s+web(?:\s+for)?)(?::\s*|\s+(?=["']))([\s\S]+)`), (m) => ["websearch", { query: unquote(m[1]) }]],
  [at(String.raw`(?:web\s+search|google\s*search|search(?:ing)?\s+the\s+web)`), () => ["websearch", {}]],
  [at(String.raw`"([\s\S]+)"`), (m, kind) => (["fetch", "search"].includes(kind) ? ["websearch", { query: m[1] }] : null)],              // claude-agent-acp's web search
  [at(String.raw`grep\s[\s\S]*`), (m, kind) => (kind === "search" ? ["grep", { pattern: (/"([\s\S]*?)"(?:\s|$)(?!.*")/.exec(m[0]) || [])[1] || "" }] : null)],
  [at(String.raw`find(?:\s+([\s\S]+))?`), (m, kind) => (kind === "search" ? ["glob", m[1] ? { pattern: m[1] } : {}] : null)],
  [at(String.raw`'([^']+)'(?:\s+in\s+(\S+))?(?:\s+(?:within|across)\s+(\S+))?`), (m, kind) => (kind === "search" ? (/[*?]/.test(m[1]) && !m[2] ? ["glob", { pattern: m[1], path: m[3] }] : ["grep", { pattern: m[1], glob: m[2], path: m[3] }]) : null)],
  [at(String.raw`search(?:ing)?\s+(?!(?:the\s+)?web\b)(?:for\s+)?([\s\S]+?)(?:\s+in\s+(\S+))?`), (m, kind) => (kind === "search" ? ["grep", { pattern: unquote(m[1]), path: m[2] }] : null)],
  [at(String.raw`(?:mcp\.|tool:\s*)([\w-]+)[./]([\w.-]+)`), (m) => [`mcp__${m[1]}__${m[2]}`, {}]],
  [at(PATH), (m, kind) => (["read", "edit"].includes(kind) ? [kind, { file_path: m[1] }] : kind === "search" ? ["ls", { path: m[1] }] : null)],
  [at(String.raw`[\w.-]+`), (m, kind) => (kind === "search" && !/^(?:grep|glob|find|search|rg)$/i.test(m[0]) ? ["ls", { path: m[0] }] : null)],
];
// ...several acts in one title ("Read totals.py, Read notes.md", codex-acp over one command) are that shape, act by act
const SEVERAL = /,\s+(?=(?:Read|List|Search|Edit)\s)/;
export const madeOf = (title, kind = "") => {
  const t = String(title || "").replace(/\s+/g, " ").trim();
  const one = (x) => { for (const [re, to] of SHAPES) { const m = re.exec(x), got = m && to(m, kind); if (got) return { name: got[0], args: Object.fromEntries(Object.entries(got[1]).filter(([, v]) => v)) }; } return null; };
  const acts = t.split(SEVERAL);
  if (acts.length > 1) { const all = acts.map(one); return all.every(Boolean) ? { ...all[0], more: all.slice(1) } : null; }
  return one(t);
};
