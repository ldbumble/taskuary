// WHAT THE AGENT DID, in the owner's words - one step model every backend maps into.
//
// The general agent's canvas drew its trace as the machine wrote it: a row per tool call reading "Read C:\Users\...\StatusBoard.js",
// a whole shell script with the token header in it, and then an "Agent progress" box saying the same commands again with a Python key
// list under them (the owner, 2026-10-21: "make the output on the general agent canvas more readable, not some greps and gets").
//
// Every backend already arrives as the same trace events - tool_call {name, args}, tool_result, progress, live - from claude's
// stream-json, codex's JSONL, opencode, kimi, an ACP CLI (agents.acp_tracer) and an API connector's own web searches (llm.watching).
// Here each becomes a step {kind, summary, detail, status}: the summary is built mechanically from the tool's name and its arguments -
// a file name instead of a path, the search's query, a page's host, a task's id - and never by guessing intent from words. The raw call
// and its output stay in `detail`, which the canvas keeps behind the row's disclosure for debugging.
import { plural } from "./timeWords.js";
import ownTools from "../../taskuary/owntools.json" with { type: "json" };
import proposeKinds from "../../taskuary/proposekinds.json" with { type: "json" };
import { forOwner, notDoneOf } from "./stepWhy.js";
import { CATALOGUE } from "./connectorCatalog.js";
import { FED, FETCH, GREPS, HEREDOC, HERESTRING, LEAD, LISTS, QUIET, READERS, SHELLS, SNIPPET, prog, segments, unwrap, words } from "./shellLine.js";
import { madeOf } from "./callTitles.js";
import { attempt, learn, looked, sayCommand, spoken, tense } from "./commandWords.js";

const flat = (s) => String(s || "").split(/\s+/).join(" ").trim();
const clip = (s, n = 90) => { const t = flat(s); return t.length > n ? `${t.slice(0, n - 1)}…` : t; };
// A CONNECTION A STEP USED OPENS FROM ITS ROW, as his skill does (the owner, 2026-12-14: "if it uses connector card like skills it should be
// clickable in the agent chat"): the system by its card's name, `link` the words on the row that open it - that connection, or the type's card
const sysName = (t) => (CATALOGUE.find((c) => c.type === String(t || "").toLowerCase())?.title || String(t || "").replace(/[_-]+/g, " ")).replace(/\s*\(.*\)\s*$/, "");
const usedSystem = (t, id) => { const n = clip(sysName(t), 40);
  return { kind: "data", summary: `Looked up data in ${n}`, link: { words: n, href: `#connector=${id || String(t).toLowerCase()}` } }; };
// ...by the tool the call ran where its arguments name no system: "linkedin_me" is LinkedIn's (the owner, 2026-12-31: "Looked up data in a connected system")
const systemOf = (tool) => { const t = String(tool || "").replace(/^mcp[._]+taskuary[._]+/, "").toLowerCase();
  return CATALOGUE.map((c) => c.type).filter((c) => t === c || t.startsWith(`${c}_`)).sort((a, b) => b.length - a.length)[0] || ""; };
const quoted = (s) => { const t = clip(s, 60); return /'/.test(t) ? `“${t}”` : `'${t}'`; };
// ...A PATTERN WRITTEN IN A SEARCH'S OWN SYNTAX is no words to him (design round 4, 2026-11-19: "Searched files for 'import.*spawn|def run\(|...'"):
// only plain words are quoted
const plainPat = (p) => !!p && !/[|\()[\]{}^$*+?]/.test(String(p));
// ...and where it looked, where it was told ("Searched src for 'round'"), as a search typed in a shell is said (commandWords.looked)
const searched = (p, where = "", glob = "") => { const w = plainPat(p) ? quoted(p) : looked(p), at = where && !/^\.{0,2}[\\/]*$/.test(where) && named(where) ? baseName(where) : "", of = globEnd(glob);
  return `Searched ${at || (of ? `the ${of} files` : "files")}${w ? ` for ${w}` : ""}${at && of ? ` in ${of} files` : ""}`; };
const globEnd = (g) => (/^(?:.*[\\/])?\*(\.\w{1,8})$/.exec(String(g || "")) || [])[1] || "";
// ...and a file pattern by the words in it (design round 5, 2026-11-19: "Looked for files matching '**/*sync*'"): an ending is the kind of file,
// any other word what its name holds
const globSaid = (g) => { const w = String(g || "").split(/[\/]/).pop().replace(/[*?[\]{}]+/g, " ").trim();
  return /^\.\w{1,8}$/.test(w) ? `Looked for ${w} files` : w && !/\s/.test(w) ? `Looked for files named like ${quoted(w)}` : "Looked for files"; };
const parts = (p) => String(p || "").replace(/[\\/]+$/, "").split(/[\\/]+/).filter(Boolean);
export const baseName = (p) => parts(p).pop() || String(p || "");
// `$d`, `$env:TEMP`, `%TEMP%`: the shell fills these in, so they name nothing a person can read ("Listed the files in $d", 2026-11-03)
const named = (p) => !!p && !/\$|%\w+%/.test(String(p));
// A FILE TASKUARY SEEDED FOR THE TASK reads as what is in it, never its name (the walk, 2026-11-17: "Reading TQ-0006.stranger.md"):
// origin.stranger_file_path names it, and it holds the sender's own words
const seeded = (f) => /^TQ-\d+\.stranger\.md$/i.test(baseName(f));
// what reading a file said, by whichever tool read it - a Read call or a `cat` in a shell
const readSaid = (f) => (seeded(f) ? "Read what the sender wrote" : named(f) ? `Read ${baseName(f)}` : "Read a file");
const parent = (p) => { const x = parts(p); return x.length > 1 ? x[x.length - 2] : ""; };
// ...past any `user:password@` the address carries: a host is all a person needs, and a sign-in in a URL is a secret
// ...A VALUE THE SHELL FILLS IN AS IT RUNS ("$q" in a loop, "${TERM}", "%Q%") is none the step can say: "Searching your mail for '$q'" stood in
// the steps (design round 6, D3). A price ("$519") is a value all the same
const filled = (v) => (/\$\{?[A-Za-z_]|%[A-Za-z_]\w*%/.test(String(v || "")) ? "" : v);
// ...and never one the shell fills in as it runs ("127.0.0.$i" in a loop - the walk, 2026-11-19): none a step can say (filled)
const hostOf = (u) => filled((/^https?:\/\/(?:[^/@\s]*@)?(?:www\.)?([^/?#:@]+)/i.exec(String(u || "")) || [])[1] || "");
// WHERE A FETCH WENT, host and path (the owner, 2026-11-05: "it has to show what it's working on ... like pulling from url's"): never its query
// string or fragment, where tokens ride, nor a path segment that reads as a key (long, letters and digits mixed)
const KEYLIKE = /^(?=.*\d)(?=.*[A-Za-z])[\w~.=-]{24,}$/;
const unesc = (p) => { try { return decodeURIComponent(p); } catch { return p; } };
export const pageOf = (u) => {
  const m = /^https?:\/\/(?:[^/@\s]*@)?(?:www\.)?([^/?#:@]+)(?::\d+)?([^?#\s]*)/i.exec(String(u || "").trim());
  if (!m || !filled(m[1])) return "";
  const path = m[2].split("/").filter(Boolean).map((p) => (KEYLIKE.test(p) ? "…" : unesc(p))).join("/");
  return clip(path ? `${m[1]}/${path}` : m[1], 64);
};
const key = (name) => String(name || "").toLowerCase().replace(/[^a-z0-9]/g, "");
// WHAT A FILE COMMAND DID, in words (ACP step 1, 2026-11-06: an agent's own PowerShell read "Ran remove-item notes.txt", "Ran rename-item
// README.md"). Its targets are its words that are not options. A delete, move or copy is the least step in a line (`minor`: below even
// a snippet - `mkdir out && cp a out && python build.py` reads as the build, as it did when cp was QUIET), but alone it says what it did
const DELETES = new Set(["rm", "del", "erase", "rmdir", "rd", "remove-item", "ri", "unlink"]);
const MOVES = new Set(["mv", "move", "move-item", "mi", "ren", "rename", "rename-item", "rni"]);
const COPIES = new Set(["cp", "copy", "copy-item", "cpi"]);
const APPENDS = new Set(["add-content", "ac"]), WRITES = new Set(["set-content", "sc", "out-file", "new-item", "ni"]);
// where a move went: its new name, or - the same name in another folder - that folder ("Moved README.md to docs/")
const whither = (f, t) => (baseName(f) === baseName(t) && parent(t) ? `${parent(t)}/` : baseName(t));
const fileStep = (p, plain) => {
  const t = plain.filter((x) => !/^\d+$/.test(x)), [a, b] = t, n = (x) => (named(x) ? baseName(x) : "a file");
  if (DELETES.has(p)) return { kind: "delete", summary: t.length > 1 ? `Deleted ${t.length} files` : a ? `Deleted ${n(a)}` : "Deleted a file", file: a, minor: true };
  if (MOVES.has(p)) {
    const renamed = /^ren/.test(p) || (a && b && parent(a) === parent(b));
    return { kind: "move", summary: a && b ? `${renamed ? "Renamed" : "Moved"} ${n(a)} to ${named(b) ? whither(a, b) : "a file"}` : a ? `Moved ${n(a)}` : "Moved a file", file: a, minor: true };
  }
  if (COPIES.has(p)) return { kind: "move", summary: a && b ? `Copied ${n(a)} to ${named(b) ? whither(a, b) : "a file"}` : "Copied a file", file: a, minor: true };
  if (APPENDS.has(p) || WRITES.has(p)) return { kind: "edit", summary: a && named(a) ? `${APPENDS.has(p) ? "Edited" : "Wrote"} ${baseName(a)}` : "Wrote a file", file: a, vague: !named(a) };
  return null;
};

const taskuaryCall = (path, cmd) => {
  const [where, query = ""] = path.split("?");
  const bits = where.split("/").filter(Boolean);
  const param = (k) => { const m = new RegExp(`(?:^|&)${k}=([^&]*)`).exec(query); try { return m ? decodeURIComponent(m[1].replace(/\+/g, " ")) : ""; } catch { return m[1]; } };
  if (bits[0] === "search") { const q = filled(param("q")); return { kind: "mail", summary: q ? `Searched your mail for ${quoted(q)}` : "Searched your mail", q }; }
  if (bits[0] === "tasks" && /^\d+$/.test(bits[1] || "")) return { kind: "task", summary: `Opened TQ-${bits[1].padStart(4, "0")}` };
  if (bits[0] === "tasks") return { kind: "task", summary: "Looked at your task list" };
  if (bits[0] === "messages" && /^\d+$/.test(bits[1] || "")) return { kind: "mail", summary: `Opened message ${bits[1]}` };
  if (bits[0] === "tools" && bits[1] === "run") { const t = (/"type"\s*:\s*"([\w.-]+)"/.exec(cmd) || [])[1]; return t ? usedSystem(t) : { kind: "data", summary: "Looked up data in a connected system" }; }
  return { kind: "data", summary: `Looked up ${(bits[0] || "data").replace(/[-_]/g, " ")} in Taskuary` };
};

// ...and TASKUARY'S OWN COMMAND, by its flags (cli.py's grammar): "Running taskuary, and 4 more" stood in the steps (the 2026-11-18 walk) - the
// app's own name is never the step, what was asked of it is
const OWN_CLI = { "--search": (v) => ({ kind: "mail", summary: v ? `Searched your mail for ${quoted(v)}` : "Searched your mail" }),
  "--message": () => ({ kind: "mail", summary: "Read a message in full" }), "--memory": () => ({ kind: "data", summary: "Read what you have told it to keep" }),
  "--remember": () => ({ kind: "data", summary: "Kept a fact you told it" }), "--reply": () => ({ kind: "edit", summary: "Drafted the reply" }),
  "--reply-file": () => ({ kind: "edit", summary: "Drafted the reply" }), "--draft": () => ({ kind: "edit", summary: "Drafted an email" }),
  "--draft-file": () => ({ kind: "edit", summary: "Drafted an email" }),
  "--check-back": () => ({ kind: "task", summary: "Set a check-back" }),
  "--learned": () => ({ kind: "data", summary: "Posted to the Hub" }), "--sign-form": () => ({ kind: "edit", summary: "Filled in a form" }) };
// ...the agent's own note on the wall (--note) is ITS words for what the line is doing: the step, whatever else ran with it (`own`)
OWN_CLI["--note"] = (v) => (v ? { kind: "plan", summary: clip(v, 120), own: true } : { kind: "plan", summary: "Left a note on the wall" });
OWN_CLI["--board"] = () => ({ kind: "data", summary: "Read what earlier agents left on the wall" });
// ...EVERY FLAG OF ITS GRAMMAR SAYS WHAT IT DID (the walk, 2026-11-19: "Looked something up in Taskuary" said nothing)
Object.assign(OWN_CLI, { "--withdraw-draft": () => ({ kind: "edit", summary: "Took back its draft" }),
  "--reply-not-needed": () => ({ kind: "task", summary: "Said no reply is needed" }), "--no-reply": () => ({ kind: "task", summary: "Said no reply is needed" }),
  "--waiting-on": () => ({ kind: "task", summary: "Said what the task waits on" }), "--follow-up": () => ({ kind: "task", summary: "Picked the task up again" }),
  "--propose": () => ({ kind: "task", summary: "Proposed a step for your yes" }), "--slot": () => ({ kind: "edit", summary: "Drafted an email" }),
  "--use-repo": () => ({ kind: "task", summary: "Picked the repository to work in" }), "--guide": (v) => ({ kind: "data", summary: v ? `Read the ${v.replace(/[_-]+/g, " ")} guide` : "Read its instructions" }),
  "--prompts": () => ({ kind: "data", summary: "Read its instructions" }), "--browser": () => ({ kind: "page", summary: "Used the browser" }),
  "--upvote": () => ({ kind: "data", summary: "Voted on a Hub post" }), "--downvote": () => ({ kind: "data", summary: "Voted on a Hub post" }),
  "--comment": () => ({ kind: "data", summary: "Commented on a Hub post" }) });
Object.assign(OWN_CLI, { "--tick": () => ({ kind: "plan", summary: "Ticked a to-do" }), "--untick": () => ({ kind: "plan", summary: "Unticked a to-do" }),
  "--find-tools": (v) => ({ kind: "data", summary: `Looked for tools${asked(v)}` }), "--find": (v) => ({ kind: "data", summary: `Looked for tools${asked(v)}` }) });
const ownCli = (args) => { const i = args.findIndex((a) => OWN_CLI[a]), flag = args.find((a) => /^--[a-z]/.test(a));
  return i < 0 ? { kind: "data", summary: flag ? `Asked Taskuary for ${flag.slice(2).replace(/-/g, " ")}` : "Ran Taskuary's command" } : OWN_CLI[args[i]](args[i + 1] && !args[i + 1].startsWith("-") ? filled(args[i + 1]) : ""); };

// AGENT-BROWSER IN WORDS, from its own fixed grammar (browsergate.LOOKS / TYPES lists the same verbs): Codex and Gemini read "Ran
// agent-browser click" with no page or target, while Claude was saved only by its own Bash description (2026-10-25)
const AB_VALUED = new Set(["--session", "--profile", "--state", "--args", "--user-agent", "--proxy", "--executable-path", "--cdp",
  "--idle-timeout", "--headers", "--timeout", "--restore", "--device", "--color-scheme", "--download-path"]);
const AB_LOOKS = new Set(["snapshot", "get", "read", "screenshot", "is", "wait", "console", "errors", "tabs", "tab", "highlight", "hover"]);
const AB_ACTIONS = new Set(["click", "dblclick", "press", "fill", "type", "check", "uncheck", "hover", "focus", "select"]);
const AB_SAID = { back: "Went back a page", forward: "Went forward a page", reload: "Reloaded the page", scroll: "Scrolled the page",
  scrollintoview: "Scrolled the page", close: "Closed the browser", click: "Clicked on the page", dblclick: "Clicked on the page",
  press: "Pressed a key on the page", fill: "Typed into a box", type: "Typed into a box", check: "Ticked a box", uncheck: "Unticked a box",
  select: "Chose an option", upload: "Uploaded a file", keyboard: "Typed on the page", pdf: "Saved the page as a PDF",
  eval: "Ran a script on the page", skills: "Read how to use the browser" };
export const browserStep = (args) => {
  const a = [];
  for (let i = 0; i < args.length; i += 1) {
    if (AB_VALUED.has(args[i])) { i += 1; continue; }
    if (!String(args[i]).startsWith("-")) a.push(args[i]);
  }
  const [verb = "", ...rest] = a.map(String), v = verb.toLowerCase();
  const step = (summary, more = {}) => ({ kind: "page", summary, browser: true, ...more });
  if (["open", "goto", "navigate"].includes(v)) { const host = hostOf(rest[0]) || hostOf(`https://${rest[0] || ""}`); return step(host ? `Opened ${host} in the browser` : "Opened a page in the browser", { host, doing: host ? `Opening ${host} in the browser` : "Opening a page in the browser" }); }
  if (AB_LOOKS.has(v)) return step("Looked at the page");
  if (v === "find") {
    // find <locator> <value> <action> [text]: a role's own name may sit before the action ("button "Pay now" click") or after it
    const ai = rest.findIndex((w, i) => i >= 2 && AB_ACTIONS.has(w.toLowerCase())), act = ai >= 0 ? rest[ai].toLowerCase() : "";
    const value = (ai > 2 && rest.slice(2, ai).join(" ")) || (rest[0] !== "role" && rest[1]) || (ai >= 0 && rest.slice(ai + 1).join(" ")) || rest[1];
    if (["fill", "type"].includes(act)) return step(value ? `Typed into ${quoted(value)}` : "Typed into a box");
    if (["click", "dblclick", "press"].includes(act)) return step(value ? `Clicked ${quoted(value)}` : "Clicked on the page");
    return step(value ? `Looked for ${quoted(value)} on the page` : "Looked at the page");
  }
  return step(AB_SAID[v] || (v ? `Used the browser (${v})` : "Used the browser"));
};

// ...a call that sends is no look at Taskuary's own answers: another app's address on this computer read "Looked up orders in Taskuary"
const SENDS = (args) => args.some((a) => /^(-[a-z]*X|-[a-z]*d|--data.*|--request|--json|-method)$/i.test(a));
const OURS = /^(search|tasks|messages|tools)\b/;
const andList = (xs) => (xs.length < 2 ? xs.join("") : xs.length === 2 ? `${xs[0]} and ${xs[1]}` : `${xs.slice(0, 2).join(", ")} and ${plural(xs.length - 2, "more file")}`);
const commandStep = (cmd, depth = 0) => {
  const found = [], made = new Set();
  for (const seg of segments(cmd)) {
    let w = words(seg.text);
    // ...a piped segment only filters what came before it, and a script handed on (a heredoc, a here-string) is no command of its own
    if (seg.piped || (w[0] === FED && w.length === 1)) continue;
    w = w.filter((x) => x !== FED);
    if (/^[A-Za-z_]\w*=\(/.test(w[0] || "")) continue;                       // an array being set up: H=(-H "...")
    while (w.length && (LEAD.has(w[0]) || /^[A-Za-z_]\w*=/.test(w[0]))) w = w.slice(1);
    if (/^\$[\w:]+$/.test(w[0] || "") && w[1] === "=") w = w.slice(2);       // PowerShell's `$landing = agent-browser snapshot`
    // ...a function the line defines is no step, nor a call of it: its body's commands are (design round 5, 2026-11-19)
    if (prog(w[0]) === "function") { if (w[1]) made.add(prog(w[1])); continue; }
    if (w.length && /^\(+[\w-]/.test(w[0])) w = [w[0].replace(/^\(+/, ""), ...w.slice(1)];       // `(Get-ChildItem ...).Count`
    if (!w.length || !/^[\w.:\/\\~+-]+$/.test(w[0]) || !/[A-Za-z]/.test(w[0])) continue;   // only a word that can name a program (C:\...\cmd.exe too)
    const p = prog(w[0]), args = w.slice(1), plain = args.filter((a) => !a.startsWith("-"));
    if (made.has(p)) continue;
    if (SHELLS.has(p) && depth < 2) {
      const at = args.findIndex((a) => /^(-l?c|-command|\/c)$/i.test(a));
      const inner = at >= 0 ? args.slice(at + 1).join(" ") : "";
      if (inner) { const s = commandStep(inner, depth + 1); if (s) found.push(s); continue; }
    }
    const f = fileStep(p, plain);
    if (f) { found.push(f); continue; }
    if (QUIET.has(p)) continue;
    if (p === "agent-browser" || (["npx", "pnpm", "bunx"].includes(p) && prog(plain[0]) === "agent-browser")) {
      found.push(browserStep(p === "agent-browser" ? args : args.slice(args.indexOf(plain[0]) + 1))); continue;
    }
    if (p === "taskuary") { found.push(ownCli(args)); continue; }
    if (FETCH.has(p)) {
      const url = args.find((a) => /^https?:\/\//i.test(a) || a.includes("/api/"));
      if (!url) { found.push({ kind: "run", summary: `Ran ${p}` }); continue; }
      const api = url.indexOf("/api/"), host = hostOf(url);
      if (api >= 0 && (OURS.test(url.slice(api + 5)) || !SENDS(args)) && (!host || /^(localhost|127\.0\.0\.1)$/i.test(host))) found.push(taskuaryCall(url.slice(api + 5), seg.text));
      else { const at = pageOf(url); found.push({ kind: "page", summary: at ? `Read ${at}` : "Read a web page", doing: at ? `Reading ${at}` : "Reading a web page", host }); }
      continue;
    }
    // `cat > desk.svg` WRITES desk.svg: it read "Read <<EOF" (the stress test, 2026-11-02)
    const to = args.findIndex((a) => /^>>?$/.test(a)), into = to >= 0 ? args[to + 1] : (args.find((a) => /^>>?[^>&]/.test(a)) || "").replace(/^>+/, "");
    if (READERS.has(p) && into && !/^(\/dev\/null|nul|\$null)$/i.test(into)) { found.push({ kind: "edit", summary: named(into) ? `Wrote ${baseName(into)}` : "Wrote a file", file: into, vague: !named(into) }); continue; }
    // ...its file, never the line count it was given (`Get-Content totals.py -TotalCount 290` read "Read 290")
    const files = plain.filter((a) => !/^\d+$/.test(a));
    if (READERS.has(p) && files.length) { const f = files[files.length - 1]; found.push({ kind: "read", summary: readSaid(f), file: f, vague: !named(f) }); continue; }
    if (GREPS.has(p) || (p === "git" && args[0] === "grep")) {
      const e = args.indexOf("-e"), from = p === "git" ? 1 : 0, pat = e >= 0 ? args[e + 1] : plain[from], where = plain.slice(e >= 0 ? from : from + 1).filter((a) => a !== pat && !/^\d+$/.test(a));
      found.push({ kind: "search", summary: searched(pat, where.length === 1 ? where[0] : ""), pattern: pat, asked: plain }); continue;
    }
    if (LISTS.has(p)) {
      // ...and a pattern (`-Filter 'notes*'`, `ls *.zip`) is what it looked for, never a folder: "Listed the files in notes*" (2026-11-03)
      const d = plain.find((a) => !/[*?]/.test(a)), g = plain.find((a) => /[*?]/.test(a));
      if (g) { found.push({ kind: "list", summary: globSaid(g), vague: true, asked: plain }); continue; }
      // ...and `ls -la notes.zip` looked at one file: "Listed the files in notes.zip" read the zip as a folder
      if (d && named(d) && /\.[A-Za-z0-9]{1,5}$/.test(baseName(d))) { found.push({ kind: "list", summary: `Looked at ${baseName(d)}`, vague: true, asked: plain }); continue; }
      found.push({ kind: "list", summary: !d || d === "." ? "Listed the files here" : named(d) ? `Listed the files in ${baseName(d)}` : "Listed the files", vague: !!d && !named(d), asked: plain });
      continue;
    }
    // ...anything else it ran is shown as the command itself (ranCmd): here it only weighs against the line's other steps - a snippet least
    found.push({ kind: "run", summary: `Ran ${seg.text}`, filler: !!SNIPPET[p] });
  }
  // ...the agent's own words for the line (a wall note) say what all of it was for
  const own = found.find((s) => s.own);
  if (own) return own;
  // a snippet that only reshapes what a fetch brought back is not a step of its own
  const real = found.filter((s) => !s.filler && !s.minor), more = found.filter((s) => !s.minor);
  // ...and the same words once: two looks at the page are "Looked at the page", never "..., and 1 more"
  const all = real.length ? real : more.length ? more : found, use = all.filter((s, i) => all.findIndex((x) => x.summary === s.summary) === i);
  if (!use.length) return null;
  // ...files it read in one line are named together: "Read totals.py and notes.sql"
  const reads = use[0].kind === "read" ? use.filter((s) => s.kind === "read" && !s.vague) : [], rest = use.length - Math.max(reads.length, 1);
  const lead = reads.length > 1 ? `Read ${andList([...new Set(reads.map((s) => baseName(s.file)))])}` : use[0].summary;
  return { ...use[0], summary: rest > 0 ? `${lead}, and ${rest} more` : lead };
};

// A COMMAND WITH NO WORDS OF ITS OWN IS SHOWN AS ITSELF (the owner, 2026-11-19: "Ran a command", "Ran git", "Ran foreach, and 1 more" - "If not exact
// detail show what it's doing? other chats do this description thing much better"): the line the shell was handed, short, in a code span
// (`code`); a script of many lines by its language and length - the language of the program that runs it, read off the command, never its words
const LANG = { ...SNIPPET, bash: "Bash", sh: "shell", zsh: "Zsh", powershell: "PowerShell", pwsh: "PowerShell", cmd: "batch" };
const ranCmd = (cmd, tool) => {
  const { text, shell } = unwrap(cmd), t = text.replace(/\r/g, "").trim(), lines = t.split("\n").filter((l) => l.trim());
  if (!t) return { kind: "run", summary: "Ran a command it did not show" };
  if (lines.length === 1) return { kind: "run", summary: `Ran ${t}`, code: t };            // ...whole, as it ran: its row clamps it (agentStepRows.css)
  // ...a script fed to a program (a heredoc, a here-string piped on, `python -c "..."`) is in that program's language, and only its body counts
  const fedTo = (/^['"]@\s*\|\s*(\S+)/m.exec(t) || [])[1], first = prog(words(lines[0])[0] || ""), body = t.match(HEREDOC) || t.match(HERESTRING);
  const lang = LANG[prog(fedTo || "")] || (SNIPPET[first] && LANG[first]) || LANG[shell] || LANG[first] || LANG[key(tool)];
  const n = body ? body[0].split("\n").length - 2 : lines.length;
  return { kind: "run", summary: `Ran ${lang ? `a ${lang} script` : "a script"} (${plural(n, "line")})` };
};

// ── a tool call, by its name and arguments ───────────────────────────────────────────────────────
const fileOf = (a) => a.file_path || a.filePath || a.absolute_path || a.path || a.file || a.notebook_path || "";
const firstUrl = (s) => (/https?:\/\/[^\s"')]+/.exec(String(s || "")) || [])[0] || "";
const TOOLS = {
  read: ["read", "readfile", "view", "readmanyfiles", "openfile", "catfile", "fileread"],
  search: ["grep", "searchfilecontent", "searchtext", "rg", "codebasesearch", "grepsearch", "semanticsearch"],
  list: ["glob", "ls", "listdirectory", "listdir", "list", "find", "findfiles", "fileslist"],
  web: ["websearch", "googlewebsearch", "searchweb", "googlesearch", "webquery"],
  page: ["webfetch", "fetch", "fetchurl", "readurl", "browse", "openurl"],
  run: ["bash", "shell", "runshellcommand", "execute", "shellcommand", "powershell", "terminal", "execcommand", "runcommand", "localshell"],
  edit: ["edit", "multiedit", "replace", "strreplace", "strreplacebasededittool", "applypatch", "notebookedit", "filechange", "patch", "fileedit", "editfile"],
  write: ["write", "writefile", "createfile", "filewrite"],
  helper: ["task", "agent", "subagent", "dispatchagent"],
  // ACP's own kinds for a tool call (agents.ACPSteps names a call by its kind when the agent gives no tool name)
  delete: ["delete", "deletefile", "removefile"],
  move: ["move", "movefile", "renamefile"],
  think: ["think"],
  plan: ["todowrite", "updateplan", "plan", "todoread"],
  sync: ["syncmessages"],
};
const PROPOSED = proposeKinds.kinds;
const SHOWN = { table: "a table", chart: "a chart", checklist: "a checklist", list: "a list", steps: "the steps", stats: "the figures" };
const asked = (w) => (w ? ` for ${quoted(w)}` : "");
const OWN = {
  // ...BY WHAT THE CALL READ (the real-AI walk, 2026-12-08: "looked at the task's emails" over a read of its brief alone)
  mytask: () => ({ kind: "task", summary: "Read the task's brief" }),
  searchmessages: (a) => ({ kind: "mail", stem: "Searched your mail", summary: `Searched your mail${asked(a.words || a.query || a.subject || a.sender)}`, q: a.words || a.query || a.subject || a.sender || "" }),
  readmailbox: (a) => ({ kind: "mail", stem: "Read your mailbox", summary: `Read your mailbox${asked(a.words || a.who || a.folder)}`, q: a.words || a.who || "" }),
  readchathistory: (a) => ({ kind: "mail", stem: "Searched chat history", summary: `Searched chat history${asked(a.query || a.subject || a.sender)}`, q: a.query || a.subject || a.sender || "" }),
  readmessage: () => ({ kind: "mail", summary: "Read a message" }),
  readattachment: () => ({ kind: "read", summary: "Read an attachment" }),
  searchtasks: (a) => ({ kind: "task", summary: `Searched your tasks${asked(a.words)}` }),
  person: (a) => ({ kind: "mail", summary: a.name ? `Looked up ${clip(a.name, 40)} in your mail` : "Looked up a person in your mail" }),
  searchknowledge: (a) => ({ kind: "read", summary: `Searched your documents${asked(a.text)}` }),
  ownermemory: () => ({ kind: "data", summary: "Read what Taskuary has learned about you" }),
  calendar: () => ({ kind: "data", summary: "Looked at your calendar" }),
  listsystems: () => ({ kind: "data", summary: "Looked at your connected systems", link: { words: "connected systems", href: "#connections" } }),
  runsystem: (a) => (a.type || systemOf(a.ran || a.query) ? usedSystem(a.type || systemOf(a.ran || a.query), a.connector_id) : { kind: "data", summary: "Looked up data in a connected system" }),
  // ...THE BROWSER TOOL reads as the same step its acts read as on the page (browserStep): one wording for a page act, whichever road drove it
  browser: (a) => a.act === "signup" ? { kind: "page", summary: "Signed up on the page", browser: true }
    : browserStep([{ read: "snapshot" }[a.act] || a.act || "snapshot", ...(a.act === "open" ? [a.url || ""] : [])]),
  // ...THE ONE REVIEW TOOL by its kind (agenttools propose); its old names, in a kept session's steps, read as their kind
  proposereply: (a) => OWN.propose({ ...a, kind: "reply" }),
  proposeemail: (a) => OWN.propose({ ...a, kind: "email" }),
  proposepost: (a) => OWN.propose({ ...a, kind: "post" }),
  replynotneeded: () => ({ kind: "plan", summary: "Marked the reply as not needed" }),
  signform: () => ({ kind: "edit", summary: "Filled in and signed a form" }),
  drawimage: () => ({ kind: "edit", summary: "Drew a picture" }),
  // ...by its kind's own step line in propose's one registry (proposekinds.json - the owner, 2026-12-09: a reply card read "Asked for your
  // yes"); a post by the network's own card title ("X (Twitter)" is X), the catalogue's - never a second list of names here
  propose: (a) => { const k = PROPOSED[a.kind || (a.network ? "post" : "")], w = String(a.network || "").trim(),
      card = CATALOGUE.find((c) => c.type === w.toLowerCase()), n = card ? card.title.replace(/\s*\(.*\)\s*$/, "") : clip(w, 30);
    if (!k) return { kind: "plan", summary: "Set up a card for you" };
    // ...one that may run with no press (`steps`, by its `how`: a draft pull request on a repo he connected) never says it asked his yes
    const line = k.steps?.[a.how] || k.step;
    return { kind: line.startsWith("Drafted") ? "edit" : "plan", summary: k === PROPOSED.post && n ? `${line} for ${n}` : line }; },
  // ...a view by what it shows - its own title, the file it put up, its kind - never "a view" (the walk, 2026-11-17: "Showing you a view")
  requestreview: () => ({ kind: "plan", summary: "Asked for an independent review" }),
  show: (a) => { const el = a.elements?.[a.root] || {}, t = a.title || el.props?.title, fs = [a.files || []].flat().filter(Boolean);
    return { kind: "plan", summary: t ? `Showed you ${quoted(t)}` : fs.length ? `Showed you ${baseName(fs[0])}${fs.length > 1 ? `, and ${fs.length - 1} more` : ""}`
      : SHOWN[el.type] ? `Showed you ${SHOWN[el.type]}` : "Laid it out for you" }; },
  // ...and where it works (repochoice.py): the one line the chat shows for the agent's pick - "Working in northwind/ledger - <why>"
  userepo: (a) => { const w = String(a.path_or_name || "").trim(), at = /[\\/]/.test(w) && !/^[\w.-]+\/[\w.-]+$/.test(w) ? baseName(w) : w;
    return { kind: "plan", summary: `Working in ${at || "a checkout"}${a.why ? ` - ${clip(a.why, 100)}` : ""}` }; },
  findrepos: (a) => ({ kind: "list", summary: `Looked for the code on this computer${asked(a.query)}` }),
  // ...AND EVERY OTHER TOOL OF ITS OWN, by what it did (design round 4, 2026-11-19): the rest fell to "Used <name> (taskuary) on ..."
  guide: () => ({ kind: "read", summary: "Read how Taskuary does it" }),
  remember: () => ({ kind: "data", summary: "Kept a fact you told it" }),
  persontasks: (a) => ({ kind: "read", summary: a.who ? `Looked up ${clip(a.who, 40)}'s other tasks` : "Looked up their other tasks" }),
  pastfigures: (a) => ({ kind: "read", summary: a.who || a.vendor_or_person ? `Looked up past figures for ${clip(a.who || a.vendor_or_person, 40)}` : "Looked up past figures" }),
  pastwork: (a) => ({ kind: "read", summary: `Looked through your past work${asked(a.query)}` }),
  todos: () => ({ kind: "plan", summary: "Updated the to-do list" }),
  checkback: (a) => ({ kind: "task", summary: a.when ? `Set itself to look again ${clip(a.when, 30)}` : "Set itself to look again later" }),
  remind: (a) => ({ kind: "task", summary: a.when ? `Set a reminder for ${clip(a.when, 30)}` : "Set a reminder" }),
  newtask: (a) => ({ kind: "task", summary: a.title ? `Started a task: ${clip(a.title, 60)}` : "Started a task of its own" }),
  askstronger: () => ({ kind: "plan", summary: "Asked for a second opinion" }),
  notepeers: () => ({ kind: "plan", summary: "Left a note for another agent" }),
  addtotask: (a) => ({ kind: "plan", summary: a.task ? `Added a note to ${clip(a.task, 20)}` : "Added a note to another task" }),
  notelead: () => ({ kind: "plan", summary: "Told the Advisor something it noticed" }),
  proposeland: () => ({ kind: "plan", summary: "Set up how the work lands" }),
  withdrawdraft: () => ({ kind: "plan", summary: "Took back something it had set up" }),
  keepcard: () => ({ kind: "plan", summary: "Brought back a card as it was" }),
  answerinvite: (a) => ({ kind: "edit", summary: a.answer ? `Set up the answer to the invite (${clip(a.answer, 20)})` : "Set up the answer to the invite",
  }),
  setupmeeting: () => ({ kind: "edit", summary: "Set up a meeting" }),
  share: () => ({ kind: "edit", summary: "Set up a share" }),
  // ...and the tools the prompt rebuild made of its protocols (2026-11-23): its one question, the skills it reads, a step it hands him
  // ...its `withdraw` takes the question BACK (walk 19, S7: "asked you a question" over a turn that had withdrawn it - no question drawn)
  askowner: (a) => (a.withdraw === true ? { kind: "plan", summary: "Took back its question" } : { kind: "plan", summary: "Asked you a question" }),
  // ...and ONE HE NAMED IS THE SKILL THE TURN USED, a row of its own kind (walk 25, 2026-11-26: read among "read 3 files", and no AI's words
  // said which skill did the job): never counted with the files, and first on the turn's one line (chatStream.foldLine)
  // ...by the tool's own `skill` as by `name` (round 36: a call made exactly as the tool says read "Read your skills"); `skill` is the name it asked
  // for, which the chat links to that skill where it is one of his (skillLinks.skillTurn)
  skills: (a) => { const n = a.skill || a.name; return n ? { kind: "skill", summary: `Read your skill ${quoted(n)}`, skill: String(n) } : { kind: "read", summary: "Read your skills" }; },
  routines: (a) => { const n = a.routine || a.name; return { kind: "read", summary: n ? `Read your routine ${quoted(n)}` : "Read your routines" }; },
  // ...`apart`: a step handed to him is its own row, never one of the pages read beside it (2026-12-31: two of them read "Read 2 web pages")
  handover: (a) => ({ kind: "page", summary: `Handed you a step${hostOf(a.url) ? ` on ${hostOf(a.url)}` : " on the page"}`, apart: true }),
  // ...NOTHING AN AGENT DOES IS HIDDEN (the owner, 2026-12-31: "we should not hide anything the model is doing"): its look at how one of
  // Taskuary's own tools works, a to-do ticked, a skill loaded and a wait are said too, in words
  findtools: (a) => ({ kind: "data", summary: OWN_NAMES.has(String(a.query || "").trim()) ? `Read how the ${String(a.query).trim().replace(/_/g, " ")} tool works` : `Looked for tools${asked(a.query)}` }),
  tick: (a) => ({ kind: "plan", summary: a.item || a.id ? `${a.done === false ? "Unticked" : "Ticked"} a to-do` : "Updated the to-do list" }),
  apidocs: (a) => ({ kind: "read", summary: a.system || a.query ? `Looked up what ${sysName(a.system || a.query)}'s API can do` : "Looked up what an API can do" }),
  reportitem: (a) => ({ kind: "plan", summary: a.item ? `Noted what it found on item ${a.item}` : "Noted what it found on an item" }),
};
// ...AND AN AI CARD'S OWN HANDS (apiagent.py) in the words the CLI's take (design round 5, 2026-11-19: the API walk read "Used browser open on ..."):
// its browser through the browser's own grammar, the sign-up and its tool finder by what they did
const API_HANDS = {
  browseropen: (a) => browserStep(["open", a.url || ""]), browserlook: () => browserStep(["snapshot"]), browserclick: () => browserStep(["click"]),
  browserfill: () => browserStep(["fill"]), browserpress: () => browserStep(["press"]), browserscreenshot: () => browserStep(["screenshot"]),
  browsersignup: () => ({ kind: "page", summary: "Sent the sign-up form", browser: true }),
  findtools: (a) => OWN.findtools(a),
};
// THE HANDS A CODING TOOL HAS BESIDE FILES AND COMMANDS, by what each is for (2026-12-29: "BashOutput", "Ready to code?", "Create task: ..." stood as steps)
const ran = (summary) => () => ({ kind: "run", summary }), plans = (summary) => () => ({ kind: "plan", summary });
const CLI_HANDS = {
  viewimage: (a) => ({ kind: "read", summary: named(fileOf(a)) ? `Looked at ${baseName(fileOf(a))}` : "Looked at a picture", file: fileOf(a) }),
  findinpage: (a) => ({ kind: "page", summary: `Looked for ${quoted(a.pattern)} on ${a.url ? pageOf(a.url) : "the page"}`, host: hostOf(a.url) }),
  bashoutput: ran("Checked on a command still running"), taskoutput: ran("Checked on work still running"), writestdin: ran("Checked on a command still running"),
  killshell: ran("Stopped a command"), killbash: ran("Stopped a command"), taskstop: ran("Stopped work still running"),
  monitor: (a) => ({ kind: "run", summary: a.description ? `Watched ${clip(a.description, 80)}` : "Watched for a change" }),
  askuserquestion: plans("Asked you a question"), requestuserinput: plans("Asked you a question"), enterplanmode: plans("Started on a plan"), exitplanmode: plans("Finished its plan"),
  taskcreate: (a) => ({ kind: "plan", summary: a.subject ? `Added to its to-do list: ${clip(a.subject, 70)}` : "Added to its to-do list" }),
  taskupdate: plans("Updated its to-do list"), tasklist: plans("Checked its to-do list"), taskget: plans("Checked its to-do list"),
  toolsearch: (a) => ({ kind: "data", summary: `Looked for tools${asked(String(a.query || "").replace(/^select:/, "").replace(/mcp__taskuary__/g, "").replace(/_/g, " "))}` }),
  skill: (a) => ({ kind: "read", summary: a.skill || a.name || a.command ? `Read the skill ${quoted(a.skill || a.name || a.command)}` : "Read a skill" }),
  wait: plans("Waited for its helpers"), waitagent: plans("Waited for its helpers"), endturn: plans("Ended its turn"),
  reportintent: (a) => ({ kind: "plan", summary: a.intent ? `Said what is next: ${clip(a.intent, 70)}` : "Said what is next" }),
  sendmessage: plans("Sent a message to another agent"), schedulewakeup: plans("Set itself to look again later"),
  enterworktree: ran("Made a second checkout"), exitworktree: ran("Left its second checkout"), readlints: ran("Checked the code for problems"), guardianreview: plans("Had the step checked for risk"),
};
// A ROW ONCE DRAWN IS NEVER TAKEN AWAY (locked rule 10; the design judge, 2026-12-07: a second `propose` stood as a row over a waiting card, was
// refused after his press and vanished, and the card moved up 26 px). One of Taskuary's own tools that answered with a refusal - {ok: false}, an
// error - did nothing, and its row says so where it stands, quietly (`refused`: "not run"): never "failed", never the act it would have been
// (HIPAA walk 6: a refused `show` read "showed you 'Print Run Cost Comparison'"). The exact fix is the agent's. One never answered is no refusal
// ...in the present, never the past of an act that did not happen: "Showing you 'Run sheet'" beside "not run"
const failedAs = (s) => { if (!s.own || s.never) return "error"; s.summary = s.doing || present(s.summary); return "refused"; };
const idle = (s) => s.status === "notdone" || s.status === "refused";
// ...said for what it is, never what it would do (the visual check, 2026-12-01: "clicked on the page" over a held Submit that had not clicked)
export const HELD_SAY = "Held for your press";
const refusedOwn = (out) => { try { const j = JSON.parse(String(out || "")); return !!j && typeof j === "object" && j.ok === false; } catch { return false; } };
const KIND = Object.fromEntries(Object.entries(TOOLS).flatMap(([k, names]) => names.map((n) => [n, k])));

// ...and every label is built from PARSED arguments: a call whose arguments came as a JSON string (Codex's function_call, an OpenAI-style
// tool call) read as none, so a draft fell through to "Running a command" and a write to its own text (the walk, 2026-11-17)
const parsed = (x) => { if (typeof x !== "string") return x && typeof x === "object" ? x : {}; try { const j = JSON.parse(x); return j && typeof j === "object" ? j : {}; } catch { return {}; } };
// a server's tool by its own name: Claude's mcp__server__tool, and Codex's server__tool
const serverOf = (name) => /^(?:mcp__)?(.+?)__(.+)$/.exec(String(name || ""));
// ...and whether a call is one of Taskuary's own tools: its server is taskuary, or a bare name of the tool table (owntools.json, pinned to
// agenttools.TOOLS: the general agent's calls carry no server) - the one kind of step whose output is a Taskuary refusal, with the agent's own
// NEXT_STEP line (stepWhy.whyFailed). Never OWN: that is the labels this page has words for, and 14 tools had none (the robustness judge)
const OWN_NAMES = new Set(ownTools.tools);
export const ownTool = (name) => { const mcp = serverOf(name); return mcp ? key(mcp[1]) === "taskuary" : OWN_NAMES.has(String(name || "")); };
const SHELL_KINDS = new Set(["read", "edit", "search", "list", "page", "delete", "move"]);
export const describeCall = (name, args = {}) => {
  const mcp = serverOf(name), tool = mcp ? mcp[2] : name;
  // ...A TITLE THAT IS ONLY THE TOOL'S OWN NAME IS NO TITLE (the walk, 2026-11-21: "showed you 'show', showed you 'mcp__taskuary__show'"): an ACP
  // adapter titles a call by its tool (agents.ACPSteps puts it in `title`), and it read as the title of the view - on every road, one rule
  const raw = parsed(args), t = raw.title, a = typeof t === "string" && key(serverOf(t)?.[2] || t) === key(tool) ? { ...raw, title: "" } : raw;
  // TASKUARY'S OWN TOOLS (agenttools.TOOLS), by what each one is for, BEFORE any guess from its arguments: a draft kept without them was
  // read as a command ("Running a command" for an email, 2026-11-17)
  const own = OWN[key(mcp ? mcp[2] : name)];
  if (!mcp && (API_HANDS[key(name)] || CLI_HANDS[key(name)])) return (API_HANDS[key(name)] || CLI_HANDS[key(name)])(a);
  if (own && (!mcp || key(mcp[1]) === "taskuary")) return own(a);
  let kind = KIND[key(mcp ? mcp[2] : name)] || "";
  // ...a helper an ACP agent started names itself by where it runs (codex-acp's "Start subagent history_probe", agentPath /root/history_probe)
  if (!kind && a.agentPath) return { kind: "helper", summary: `Handed part of the work to a helper: ${clip(baseName(a.agentPath).replace(/[_-]+/g, " "), 60)}` };
  // an ACP "search" is either kind, and says which by what it was given: a pattern searches files, a query searches the web
  if (kind === "search" && a.query && !a.pattern) kind = "web";
  if (key(name) === "search" && !kind) kind = a.pattern ? "search" : "web";
  const cmd = a.command || a.cmd || a.script;
  if (kind === "run" || (!kind && cmd)) {
    // ...A LINE CUT SHORT FOR THE CHAT (sessionrecord.ARG_N, its "…") IS NOT READ AS IF IT WERE WHOLE (walk 8, 2026-11-20: a script's edits, cut
    // mid-quote, read 'Read f"Headcount {hc} (…'): its own words say it, else the line itself
    const line = Array.isArray(cmd) ? cmd.join(" ") : String(cmd), s = line.endsWith("…") ? null : commandStep(line);
    // ...Claude's own words for a browser step ("Press the pay button for invoice INV-1001") say more than the verb does
    // ...and so do its words for a step whose file or folder the shell had yet to fill in ($d)
    // ...`sh`, the line itself, rides on what a shell ran: its row's words are read off it (activityLabel) and it stands beside them (lineOf) - and
    // `words`, the agent's own for it, where ours would name one of several things or no pattern a person can read
    const sh = { sh: unwrap(cmd).text };
    if (s && s.kind !== "run" && !((s.browser || s.vague) && a.description)) return s.browser || s.own || s.link || !SHELL_KINDS.has(s.kind) ? s
      : { ...s, ...sh, ...(a.description && (s.kind === "search" || / \d+ more$/.test(s.summary)) ? { words: clip(a.description) } : {}) };
    if (a.description) return { kind: s?.browser ? "page" : s?.vague ? s.kind : "run", summary: spoken(clip(a.description), "done"), doing: spoken(clip(a.description), "running"), ...(s?.vague && s.asked ? { asked: s.asked } : {}), ...(s?.browser ? {} : { ...sh, words: clip(a.description) }) };
    return { ...ranCmd(cmd, name), ...sh };
  }
  if (kind === "read") { const f = fileOf(a), said = f ? readSaid(f) : "Read a file"; return { kind, summary: f && a.from ? said.replace(/^Read /, `Read ${a.to ? `lines ${a.from} to ${a.to}` : `from line ${a.from}`} of `) : said, file: f }; }
  if (kind === "search") { const pat = a.pattern || a.query || a.regex; return { kind, summary: searched(pat, a.path || a.dir_path, a.glob || a.include), pattern: pat }; }
  if (kind === "list") { const g = a.pattern || a.glob, d = a.path || a.dir_path || a.directory; const inside = d && !/^\.{0,2}[\\/]*$/.test(d) && named(d) ? ` in ${baseName(d)}` : ""; return { kind, summary: g ? `${globSaid(g)}${inside}` : d ? `Listed the files in ${baseName(d)}` : "Listed the files" }; }
  if (kind === "web") { const q = a.query || a.q || a.search_term;
    return { kind, summary: q ? `Searched the web for ${quoted(q)}` : "Searched the web", q }; }
  if (kind === "page") { const u = a.url || firstUrl(a.prompt), at = pageOf(u);
    return { kind, summary: at ? `Read ${at}` : "Read a web page", doing: at ? `Reading ${at}` : "Reading a web page", host: hostOf(u) }; }
  if (kind === "edit" || kind === "write") {
    const changes = Array.isArray(a.changes) ? a.changes : [];
    if (changes.length > 1) return { kind: "edit", summary: changes.every((c) => named(c?.path)) ? `Edited ${andList([...new Set(changes.map((c) => baseName(c.path)))])}` : `Changed ${changes.length} files` };
    const f = fileOf(a) || changes[0]?.path || "";
    return { kind: "edit", summary: f ? `${kind === "write" ? "Wrote" : "Edited"} ${baseName(f)}` : "Changed a file", file: f };
  }
  if (kind === "delete") { const f = fileOf(a); return { kind, summary: named(f) ? `Deleted ${baseName(f)}` : "Deleted a file", file: f }; }
  if (kind === "move") {
    const f = fileOf(a) || a.source || a.from, t = a.to || a.destination || a.new_path || a.newPath;
    return { kind, summary: named(f) && named(t) ? `Moved ${baseName(f)} to ${whither(f, t)}` : named(f) ? `Moved ${baseName(f)}` : "Moved a file", file: f };
  }
  // a model's planning step: the agent's own title for it says what it thought about ("Planning the budget summary")
  if (kind === "think") return { kind: "plan", summary: a.title && !/^think$/i.test(a.title) ? clip(a.title, 80) : "Thought it through" };
  if (kind === "helper") return { kind, summary: a.description ? `Handed part of the work to a helper: ${clip(a.description, 70)}` : "Handed part of the work to a helper" };
  if (kind === "plan") { const n = (a.todos || a.plan || []).length; return { kind, summary: n ? `Updated its plan (${n} steps)` : "Updated its plan" }; }
  // ...whatever channel the task came in on - a WhatsApp task read "Checking for new mail" (the owner, 2026-11-05: "this is not mail")
  if (kind === "sync") return { kind, summary: a.new ? `Found ${plural(a.new, "new message")} on the thread` : "Checked the thread for new messages" };
  // ...an ACP call named only by its title is in words already - the agent's own ("Checking the build output"), never "Used <them>"
  // - kept as its name (conversation.acp_steps) or beside the kind "other" (agents.ACPSteps)
  const titled = a.title || (/\s/.test(String(name || "").trim()) && !Object.values(a).some(Boolean) ? name : "");
  if (!mcp && titled && ["other", key(titled)].includes(key(name))) return { kind: "tool", summary: spoken(clip(titled), "done"), doing: spoken(clip(titled), "running") };
  // anything else: its own name in words, and the one argument a person would want - a query, a host, a file
  const label = String(mcp ? mcp[2] : a.title || name || "a tool").replace(/[_-]+/g, " ").replace(/([a-z])([A-Z])/g, "$1 $2").trim();
  const target = a.query ? quoted(a.query) : hostOf(a.url) || (fileOf(a) ? baseName(fileOf(a)) : "");
  const card = mcp && key(mcp[1]) !== "taskuary" && CATALOGUE.find((c) => key(c.type) === key(mcp[1])), via = mcp ? (card ? sysName(card.type) : mcp[1].replace(/[_-]+/g, " ")) : "";
  return { kind: "tool", summary: mcp ? through(label, via, target) : `Used ${label}${target ? ` on ${target}` : ""}`,
    ...(card ? { link: { words: via.replace(/^./, (c) => c.toUpperCase()), href: `#connector=${card.type}` } } : {}) };
};

// A SERVER'S TOOL BY WHAT ITS NAME SAYS IT DOES (2026-12-29: "mcp__github__get_pull_request"): its verb first, where its name has one - "Looked up the
// pull request in GitHub", "Created an issue in GitHub" - else its name as it is
function through(label, server, target) {
  const via = server.replace(/^./, (c) => c.toUpperCase()), all = label.toLowerCase().split(" ").filter((x) => x !== via.toLowerCase()), past = (x) => spoken(x.replace(/^./, (c) => c.toUpperCase()), "done");
  // ...past a word that only says whose hand it is ("browser click")
  const w = all.length > 1 && past(all[0]).toLowerCase() === all[0] && !/^new$/.test(all[0]) && past(all[1]).toLowerCase() !== all[1] ? all.slice(1) : all, [v = "", ...rest] = w, what = rest.join(" ");
  const on = target ? (/^['“]/.test(target) ? ` for ${target}` : `: ${target}`) : "", many = /s$/.test(what) || !what;
  if (/^(get|fetch|retrieve|read|describe|view|find|lookup|query)$/.test(v)) return `Looked up ${what ? `${many ? "" : "the "}${what}` : "data"} in ${via}${on}`;
  if (/^(create|new)$/.test(v) && what) return `Created ${many ? "" : /^[aeiou]/.test(what) ? "an " : "a "}${what} in ${via}${on}`;
  const said = v && past(v), known = said && said.toLowerCase() !== v;
  return known ? `${said}${what ? ` ${many || /^(search|list)$/.test(v) ? "" : "the "}${what}` : ""} in ${via}${on}` : `Used ${via}: ${w.join(" ")}${on}`;
}

// WHAT IT IS DOING NOW, said as it happens (the owner, 2026-11-05: "look how other chat libraries show intermediately the tool calls"): a step's
// own `doing` where its words differ ("Searching the web for "…""), else its summary's verb in the present - "Read notes.md" is "Reading notes.md"
export const present = (s) => tense(String(s || ""), "running");
// the row's words: what it is doing while it runs, what it did once done
export const stepLabel = (s) => (s?.status === "running" ? s.doing || present(s.summary) : s?.summary || "");

// ── THE AGENT'S OWN WORDS FOR A CALL (the owner, 2026-11-23: adopt the open-source model) ───────────────────────────────────────────

// ...where it gave none, what the command did is said by its own grammar (commandWords.js), and the command stands beside the words on its row (`line`):
// "Ran a command", "Ran git" said nothing (the owner, 2026-12-26: "It's just too general ... It's got to say more than that"). `sh`, the line a
// shell was handed, rides on every step one ran
learn({ page: (u) => pageOf(u), browser: (args) => browserStep(args).summary, cli: (args) => ownCli(args).summary,
  file: (p, plain) => fileStep(p, plain)?.summary || "",
  // ...Taskuary's own address by what was read there; any other app on this computer is a page like another
  own: (args, raw) => { const url = args.find((a) => /^https?:\/\//i.test(a) || a.includes("/api/")), api = url ? url.indexOf("/api/") : -1, host = hostOf(url);
    return api >= 0 && OURS.test(url.slice(api + 5)) && (!host || /^(localhost|127\.0\.0\.1)$/i.test(host)) ? { did: taskuaryCall(url.slice(api + 5), raw).summary } : null; } });
// ...the command as its row shows it, on one line: the shell around it, the folder it stepped into first and its own comment left behind the row. A
// script is its length, a line of several its first with "…"
const oneLine = (sh) => {
  const t = unwrap(sh).text.replace(/\r/g, "").replace(/^[ \t]*#[^\n]*\n/gm, "").trim().replace(/^(?:cd|pushd|Set-Location|sl)\s+("[^"]*"|'[^']*'|[^\s&;]+)\s*(?:&&|;|\n)\s*/i, "");
  const fed = t.match(HEREDOC) || t.match(HERESTRING), first = t.split("\n")[0], asks = /^(.*?)\s+(?:-m\s+|--body\s+)?["']?\$\(cat\s*<</.exec(first);
  if (asks) return `${asks[1]} …`;
  if (fed && !/^\S*(cat|tee)\b/.test(first)) return plural(fed[0].split("\n").length - 2, "line");
  return clip(first, 400) + (t.includes("\n") ? " …" : "");
};
// ...AND ONLY WHERE THE WORDS ARE NO MORE THAN THE PROGRAM'S NAME (the owner, 2026-12-29, of every command standing beside its words: "very wide", "still
// not clean"): "Ran ledgerctl reconcile" `--month 2026-11` - what tells one run of it from the next. Every other row's words say what it did, and the
// command, whole, is behind the row. A hidden key is three dots
export const lineOf = (step) => {
  const line = (step.shs || [step.sh]).filter(Boolean).map(oneLine).filter(Boolean).join("   ").replace(HID, "•••"), t = activityLabel(step);
  if (!line || line === "•••" || step.words || step.titled) return "";
  if (/^(Ran|Running) a short command/.test(t)) return line;
  const said = /^(?:Ran|Running) (.+)$/.exec(t)?.[1];
  const i = said ? ` ${line}`.search(new RegExp(`(?<=[\\s\\\\/])${said.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")} `)) : -1;
  return i < 0 ? "" : line.slice(i + said.length).trim(); };

// Keep the provider's full title in the disclosure.
const HIDDEN = /^\[redacted:command\]$/;
const HID = /\[redacted:[\w-]+\]/g;
// ...ONE THAT FAILED IS SAID AS THE TRY IT WAS (commandWords.attempt); where its words are the agent's own the row says it after them (`stumbled`)
const fell = (step) => step.outcome === "failed" && !["running", "held", "refused", "recovered"].includes(step.status);
export const activityLabel = (step) => { if (step.unfinished) return labelOf({ ...step, status: "running" }); const t = labelOf(step); return (fell(step) && attempt(t)) || t; };
// ...what came of a CARD is the card's to say, under it: its call's row stays the act it was, never the record's words for the agent ("Rv1966 was never answered (set aside...")
const onCard = (out) => { try { return Number(JSON.parse(String(out || "")).review) > 0; } catch { return false; } };
export const stumbled = (step) => fell(step) && !attempt(labelOf(step));
function labelOf(step) {
  const text = stepLabel(step);
  const running = step.status === "running";
  if (step.status === "refused") return text;
  if (step.spoke) return spoken(step.summary, step.status);
  if ((step.sh || step.code) && !step.titled) {
    const all = step.shs || [step.sh || step.code], times = step.n > 1 && all.length === 1 ? ` (${step.n} times)` : "";
    if (step.words) return spoken(step.words, step.status) + times;
    // ...an old row's command, hidden whole: its key could not be told from the rest (chatlog._shown)
    if (HIDDEN.test(all.join("\n"))) return tense("Ran a command that holds a key", step.status) + times;
    const { said, more } = sayCommand(all.join("\n"), step.status || "done");
    // ...a line that did nothing this page has words for is short, and its row shows it
    return (said.join(" · ").replace(HID, "•••") + (more ? ` · ${more} more` : "") || tense("Ran a short command", step.status)) + times;
  }
  const match = /^(read|reading|find|finding|search|searching|edit|editing|edited|write|writing|wrote|open|opening|opened|list|listing|listed)\s+["']?((?:[A-Za-z]:[\\/]|\\\\|\/|~\/).+?)["']?$/i.exec(text);
  if (!match) return text;
  const [, action, path] = match;
  const name = baseName(path);
  const verb = action.toLowerCase();
  if (/^(find|finding|search|searching)$/.test(verb)) {
    const pattern = (name.match(/\s(\*.*)$/)?.[1] || name).replace(/^\*+|\*+$/g, "");
    const target = pattern && pattern !== "." ? " for “" + pattern + "”" : "";
    return (running ? "Searching files" : "Searched files") + target;
  }
  if (/^(read|reading)$/.test(verb)) return (running ? "Reading " : "Read ") + name;
  return action + " " + name;
}

// An ACP agent names each call itself - its `title`, upgraded as the call goes ("Read File", then "Read budget.py"), its `kind`, its files
// (conversation.acp_steps) - and the row is that, as Zed, Toad and agent-shell draw it: the title (its back-ticks off), an icon by its kind, the
// files it names that the title does not. Our own words only for Taskuary's own tools (the product's copy), a helper's work, and a road that
// gives no title (describeCall): nothing of the command is read here for an agent that already said what it does
const ACP_KIND = { read: "read", edit: "edit", delete: "edit", move: "edit", search: "search", execute: "run", fetch: "page", think: "tool", other: "tool", switch_mode: "tool" };
// ...A TITLE THAT SAYS ONLY THAT SOMETHING RAN SAYS NOTHING ("Run command", "Shell", "Terminal", "Ran git" - the owner, 2026-12-26: "it just says ran
// command, ran git"): the command itself says it. And where the title is all there is, the command is in it - Cursor's `git diff`, Gemini's
// "git status [current working directory /x] (Check the state of the repo)"
const ONLY_RAN = /^(?:(?:run|ran|running|execut(?:e|ed|ing))\s+)?(?:(?:a|the|in)\s+)?(?:shell|terminal|bash|zsh|sh|powershell|pwsh|cmd|console|command(?: line)?|script|(?:shell|terminal|bash|powershell) (?:command|script)|exec(?:ute)?|run|local shell|run_?(?:shell_?)?command|exec_?command|shell_?command)$/i;
const RAN_ONE = /^(?:run|ran|running|execut(?:e|ed|ing))\s+[a-z][\w.-]*$/i;
const inTitle = (raw) => { const t = String(raw || "").replace(/\s+/g, " ").trim(), g = /^`?(.+?)`?\s\[(?:in|current working directory)\s[^\]]*\](?:\s\((.+)\))?$/.exec(t) || /^`([^`]+)`(?:\s\((.+)\))?$/.exec(t) || /^([a-z][\w./-]*\s.+?)\s\(([A-Z][^()]{4,})\)$/.exec(t);
  return g ? { command: g[1], ...(g[2] ? { description: g[2] } : {}) } : null; };
const agentWords = (e) => {
  const d = e.detail || {}, title = String(d.title || "").replace(/`/g, "").replace(/\s+/g, " ").trim();
  if (!title || ownTool(e.name) || CLI_HANDS[key(e.name)]) return null;
  const ours = describeCall(e.name, d.args || {});
  if (ours.kind === "helper") return null;                 // ...a helper's row reads by the work it was given, its steps under it (tidy)
  // ...and a browser call by what it acted on (browserStep, then the gate's own `did`): its title is the command (walk 11: "agent-browser click '@e79'")
  if (ours.browser) return null;
  // ...and a call whose title is its own command text said nothing of what it does (walk 16, Codex: rows read "$reply = @' Hi Erin ..."): ours
  const byCommand = () => (KIND[key(e.name)] === "run" ? null : describeCall("Bash", d.args));          // ...a command is said by its own words, whatever kind it was filed as
  const cmd = flat([d.args?.command ?? d.args?.cmd ?? ""].flat().join(" ").replace(/`/g, "")), cut = title.replace(/(…|\.\.\.)$/, "").trim(), bare = cmd && flat(unwrap(d.args.command ?? d.args.cmd).text.replace(/`/g, ""));
  if (cmd && cut && (cmd.startsWith(cut) || bare.startsWith(cut) || title.includes(cmd) || title.includes(bare))) return byCommand();
  if (d.tool_kind === "execute" || cmd) {
    if (ONLY_RAN.test(title) || (cmd && RAN_ONE.test(title))) return null;
    const got = !cmd && inTitle(d.title); if (got) return describeCall("Bash", got);
    // ...a command standing as its own title, with nothing beside it (Gemini's `npm test`): words of the agent's open with a capital
    if (!cmd && !/^[A-Z][a-z]/.test(title) && sayCommand(title).said.length) return describeCall("Bash", { command: title });
  }
  // ...A TITLE MADE OF THE TOOL AND WHAT IT WAS HANDED is said in our words, the call's own arguments first (callTitles.madeOf) - its row still its own
  const made = madeOf(title, d.tool_kind), tool = made ? made.name : KIND[key(title)] || CLI_HANDS[key(title)] ? title : (key(title) === key(e.name) && !/\s/.test(title)) || serverOf(title) ? e.name : "";
  if (tool) { if (cmd) return byCommand();
    const given = Object.fromEntries(Object.entries(d.args || {}).filter(([k, v]) => v && k !== "title")), told = fileOf(given) || given.pattern || given.query || given.url;
    // ...what the call was handed over what its title made of it, but for the lines it read, which only the title says
    const got = describeCall(tool === "ls" && given.pattern ? "grep" : tool, { ...(told ? { from: made?.args.from, to: made?.args.to, changes: made?.args.changes } : made?.args), ...given, ...(!fileOf(given) && !made?.args.file_path && d.paths?.[0] ? { file_path: d.paths[0] } : {}) });
    return { ...got, doing: got.doing || present(got.summary), titled: true, file: got.file || (d.paths || [])[0] || "" }; }
  // ...else they are the agent's own words, kept as it wrote them; the row says them in its own tense (activityLabel), but for two that may name a thing
  const kind = ACP_KIND[d.tool_kind] || ours.kind || "tool", summary = title;
  const chips = [...new Set((d.paths || []).map(baseName).filter(Boolean))].filter((b) => !summary.includes(b)).slice(0, 3);
  return { kind, summary, doing: summary, titled: true, spoke: !!cmd || /^\w+ing\b/.test(title) || title.split(" ").length > 2, ...(cmd ? { sh: unwrap(d.args.command ?? d.args.cmd).text } : {}), file: (d.paths || [])[0] || "", ...(kind === "run" ? { code: summary } : {}), ...(chips.length ? { chips } : {}) };
};

// a mail search's own answer says how many it found - read off the JSON it returned, when it is JSON
const countOf = (out) => {
  let j; try { j = JSON.parse(String(out || "").replace(/ ⏎ /g, "\n")); } catch { return null; }
  const list = Array.isArray(j) ? j : ["data", "results", "items", "messages", "hits"].map((k) => j?.[k]).find(Array.isArray);
  return list ? list.length : null;
};
const rawOf = (name, args) => {
  const a = parsed(args);
  const cmd = a.command || a.cmd;
  if (cmd) return `$ ${Array.isArray(cmd) ? cmd.join(" ") : cmd}`;
  return `${name} ${JSON.stringify(a, null, 2)}`;
};

// A LOOK THAT FOUND NOTHING ANSWERED (the desktop stress test, 2026-11-03): `ls notes*` with no match exits non-zero, and red "failed"
// read as something gone wrong. A list or search step that says nothing past its exit code, or whose every line is the OS saying the
// very thing it was asked for is not there, found none. Any other line - a flag it did not take, a folder it was not asked about, and
// a refusal like Permission denied even on the path it was asked for (the owner, 2026-11-03) - is a failure
const NOT_THERE = /no such file or directory|cannot find (the )?(path|file)|does not exist|file not found|no matches found/i;
const foundNone = (s) => {
  if (!["list", "search"].includes(s.kind)) return false;
  const lines = s.output.split(/\r?\n| ⏎ /).map((l) => l.trim()).filter((l) => l && !/^exit code -?\d+$/i.test(l));
  const asked = (s.asked || []).map((a) => String(a).replace(/^['"]|['"]$/g, "")).filter((a) => a.length > 1);
  return lines.every((l) => NOT_THERE.test(l) && asked.some((a) => l.includes(a) || l.includes(baseName(a))));
};

// ── the trace, as steps ──────────────────────────────────────────────────────────────────────────
const ECHO = /^(→ |· |✗ |session started\b)/;            // agents._live_line's own rows for a tool call, its result, the init line
const RETRY = /^Can't reach Claude's servers right now/;      // agents._live_line's line for Claude's own api_retry
// `broke`: its turn was stopped or failed, so a call with no end was cut off in the middle - never "Pushed main to origin" over a push nobody saw land
export function stepsOf(trace, { keepStart = true, broke = false } = {}) {
  const events = trace || [];
  // A structured backend says everything twice: its tool call and text as events, and the same again as readable `live` lines for
  // the terminal pane. Only a CLI that streams nothing structured is read off its lines - decided over the whole trace, not by
  // which came first, so the line written before the first tool call no longer slipped into the box as raw text.
  const structured = events.some((e) => e?.type === "tool_call" || e?.type === "progress");
  const steps = [], byId = new Map(), called = new Set();
  // ...each by the id its row has in the log (chatlog.feed: the agent's own message id), so a row is the same row on every read
  const say = (kind, text, id = "") => {
    const t = String(text || "").trim();
    if (!t) return;
    const last = steps[steps.length - 1];
    // ...and Claude's retries while it cannot reach its servers are ONE line, the newest try's: each was appended to the last, seven
    // "Can't reach Claude's servers ... (n of 10)" run together under Taskuary (the desktop run, 2026-11-04)
    if (RETRY.test(t)) {
      const was = steps.find((x) => x.retry);
      if (was) was.summary = t; else steps.push({ id: `retry-${steps.length}`, kind: "note", summary: t, detail: "", status: "done", retry: true });
      return;
    }
    if (kind === "said" && last?.kind === "said" && last.live) { last.summary += `\n${t}`; return; }
    steps.push({ id: id || `${kind}-${steps.length}`, kind, summary: t, detail: "", status: "done", live: kind === "said" && !structured, src: String(text) });
  };
  for (const e of events) {
    if (!e) continue;
    if (e.type === "tool_call") {
      const args = e.detail?.args || e.detail || {};
      called.add(e.name);
      const id = e.detail?.tool_call_id || `${e.name}-${steps.length}`;
      // ...A BROWSER CALL SAYS WHAT IT ACTED ON (the owner, 2026-11-23: "Clicked on the page, and 1 more"): the words the gate wrote where it read the
      // page (browsergate.did - "Clicked the "Post" button on x.example"), carried on the step (`did`), over any reading of the command here
      const d = { ...(agentWords(e) || describeCall(e.name, e.detail?.title ? { ...parsed(args), ran: e.detail.title } : args)), ...(e.detail?.did ? { summary: e.detail.did } : {}) };
      // ...its outcome in a few words and the same call made again, as the server's one reading of the turn says (chatlog.tool_rows)
      const step = { id, ...d, tool: e.name, raw: rawOf(e.name || "tool", args), output: String(e.detail?.output || ""), status: "running", own: ownTool(e.name),
        ...(e.detail?.outcome ? { outcome: e.detail.outcome } : {}), ...(e.detail?.why ? { why: e.detail.why } : {}), ...(e.detail?.times > 1 ? { times: e.detail.times } : {}),
        // ...the agent's own id for the call
        ...(e.detail?.call ? { call: e.detail.call } : {}), ...(e.detail?.at ? { at: e.detail.at } : {}), ...(e.detail?.end ? { end: e.detail.end } : {}), ...(e.detail?.cut ? { cut: e.detail.cut, more: e.detail.more } : {}),
        ...(d.kind === "helper" ? { task: args.description ? clip(args.description, 90) : "", said: e.detail?.said || "" } : {}) };
      // A HELPER'S OWN CALLS GO UNDER ITS ROW (the owner, 2026-11-06: "it's spinning but not the last thing ... shouldn't it be in order? unless
      // it's in parallel"): a call naming the helper call it runs under (`parent`: stream-json's parent_tool_use_id, ACP's parentToolUseId)
      // is that helper's step, never one of the main agent's interleaved with it
      // ...by the agent's own id for it: a row of the chat goes by its key in the log, and a helper's steps named a call no row answered to -
      // each stood loose among the main agent's (2026-12-29)
      const host = e.detail?.parent && byId.get(e.detail.parent);
      byId.set(id, step); if (step.call) byId.set(step.call, step);
      if (host) (host.kids ||= []).push(step); else steps.push(step);
    } else if (e.type === "tool_result") {
      const step = byId.get(e.detail?.tool_call_id || e.name);
      if (!step) continue;
      step.output = String(e.detail?.result || "") || step.erred || "";
      if (step.own && key(serverOf(step.tool)?.[2] || step.tool) === "readmessage") {
        // The result names the channel. A request carries only the message id.
        const channel = /"channel"\s*:\s*"([a-z]+)"/i.exec(step.output)?.[1]?.toLowerCase();
        const label = { whatsapp: "a WhatsApp message", teams: "a Teams message", slack: "a Slack message",
          telegram: "a Telegram message", sms: "a text message", email: "an email" }[channel];
        if (typeof label === "string") step.summary = `Read ${label}`;
      }
      if (step.erred) continue;
      if (e.detail?.never) { step.never = true; step.end = Infinity; if (broke) step.unfinished = true; }           // ...it ended with its turn: what ran beside it still did (`beside`)
      // ...one held at its card waits for his press - never failed, never done before he pressed (chatStream.eventsOf)
      // ...but the call that raised that card itself did what it says (walk 38: "held for your press" over a question): only a step Taskuary held is held
      if (e.detail?.held) { if (e.detail.held === "raised") step.status = "done"; else [step.status, step.summary] = ["held", HELD_SAY]; continue; }
      // a step Taskuary HELD for the owner's yes (shellgate, browsergate) did not fail: it waits - red "failed" over a held delete read
      // as something gone wrong (the desktop stress test, 2026-11-03); a call the server marked as put to the owner says how it stands (`state`)
      step.status = e.detail?.state || (!e.detail?.is_error && !(step.own && refusedOwn(step.output)) ? "done" : /Taskuary held this for the owner/.test(step.output) ? "held" : foundNone(step) ? "none" : failedAs(step));
      if (step.status === "held") step.summary = HELD_SAY;
      // A STEP'S LINE IS ITS OUTCOME (the tools judge, 2026-12-06: "Looked at your calendar" over "Not done: no calendar is connected, so nothing
      // was read"): one of Taskuary's own that answered it did nothing reads what it said, never the act it would have been
      const nd = step.status === "done" && step.own && notDoneOf(step.output);
      if (nd) [step.status, step.summary, step.doing] = ["notdone", onCard(step.output) ? step.summary : nd.replace(/^./, (c) => c.toUpperCase()), undefined];
      // ...read off its answer - or, where the chat left a long answer out (chatlog._cut), the count the server read off it
      if (step.kind === "mail" && step.q !== undefined && step.status !== "notdone") { const n = e.detail?.count ?? countOf(step.output); if (n !== null) step.count = n; }
    } else if (e.type === "progress" && e.detail) {
      const name = String(e.name || "");
      // ...A MODEL'S PRIVATE REASONING IS NO STEP (the owner, 2026-11-23: "Locating account menu", "Awaiting final approval" in italics among what
      // it did): his screen shows what happened and what the agent said - the thought being written is the working line's (chatlog._now)
      if (name === "thinking" || name === "reasoning") continue;
      if (name === "text" || name === "agent_message") say("said", e.detail, e.id);
      else say("note", e.detail);
    } else if (e.type === "live" && (e.name === "writing" || e.name === "thinking")) {
      // ...the answer as it streams, and a thought being written, are the turn's line of what it is doing (chatlog._now), never rows
    } else if (e.type === "live" && !structured && e.detail && !ECHO.test(String(e.detail))) {
      say("said", e.detail);
    } else if (e.type === "start" && keepStart) {
      steps.push({ id: `start-${steps.length}`, kind: "note", summary: `Started ${e.session?.provider || "the selected agent"}`, detail: "", status: "done" });
    } else if (e.type === "error") {
      // ...A FAILED CALL IS ITS OWN STEP, FAILED: one plain line, its output folded under it (design round 4, 2026-11-19: a filed turn kept the
      // failure as a note of its own, "⚠ Exit code 127 ⏎ which: no python3 in (...a PATH 600 characters long)", red under "Ran which python3")
      const call = e.name && [...byId.values()].reverse().find((s) => s.tool === e.name && !["error", "refused"].includes(s.status));
      // ...whichever comes first: the chat hands a turn's results in after its calls (chatStream.turnParts), so the result never undoes it
      if (call) { call.status = failedAs(call); call.erred = String(e.detail?.result || e.error || ""); call.output = call.erred || call.output; continue; }
      // ...A TOOL'S REFUSAL IS THE AGENT'S (design round 5, 2026-11-19: a tick refused for a missing argument stood in the chat as "⚠ ``` `item`
      // was not given Next: call tick again ... The input schema is: {...}"): one a call of this turn names - a plumbing call no row stands
      // for, or one already failed - reaches the agent only; he sees at most its row, retried
      if (e.name && called.has(e.name)) continue;
      // ...one no call names says what happened, never the agent's next step (stepWhy.forOwner)
      steps.push({ id: `error-${steps.length}`, kind: "error", summary: `⚠ ${forOwner(e.detail?.result || e.error, ownTool(e.name)) || "Taskuary could not answer."}`, detail: "", status: "error" });
    }
  }
  // A RETRY THAT WORKED IS NO FAILURE (the stress test, 2026-11-02): the agent's own retried steps wore red "failed" though it recovered.
  // A failed call the same step later did without error is `recovered` - a quiet word; red stays for a failure nothing made good
  const firstError = steps.findIndex((s) => s.status === "error" && "raw" in s);
  if (firstError >= 0) {
    const succeeded = new Set();
    for (let i = steps.length - 1; i >= firstError; i--) {
      const s = steps[i];
      if (!("raw" in s) || (s.status !== "done" && s.status !== "error")) continue;
      // Labels can omit folders, page queries or the script behind a line count.
      const target = ["read", "edit", "run", "page", "search", "list"].includes(s.kind) ? s.raw : s.did || s.summary;
      const key = JSON.stringify([s.kind, s.tool, target]);
      if (s.status === "done") succeeded.add(key);
      else if (succeeded.has(key)) { s.status = "recovered"; s.summary = s.did || s.summary; }
    }
  }
  // ...and a call STILL AT WORK has no end yet, whatever its turn does next (`beside`)
  for (const s of byId.values()) if (s.status === "running") s.end = Infinity;
  // ...and WHAT IT SAID STAYS WHERE IT SAID IT, at work and filed alike: the answer's own repeat of it is the server's to leave out (chatlog `tail`)
  return group(steps).map(tidy);
}
const tidy = ({ src, raw, output, live, q, host, file, pattern, count, asked, retry, kids, task, never, stem, said, ...s }) => {
  if (s.kind !== "helper") return s;
  // ...a helper reads by its own work, at it and done alike (walk 5, 2026-11-19: "helper: … (done)" said the machinery, not the work), its steps
  // under it, what it is at or what it found on the line below (helperLine)
  const summary = task || s.summary, report = s.status === "running" ? "" : said || firstSaid(output);
  return { ...s, summary, doing: task || s.doing, spoke: !!task, ...(report ? { report } : {}), ...(kids?.length ? { kids: group(kids).map(tidy) } : {}) };
};
// what a report opens on: its first line of words, its marks off - never a heading over them
const firstSaid = (text) => { const ls = String(text || "").split(/\r?\n| ⏎ /).map((l) => l.trim()).filter((l) => /[\p{L}\p{N}]/u.test(l) && !/^(```|#|\|)/.test(l));
  return clip((ls[0] || "").replace(/^([-*•]|\d+[.)])\s+/, "").replace(/\*\*|__|`/g, ""), 160); };
// WHAT A HELPER IS AT, or what it came back with, and how much it did: the line under its name. `on`: its turn is still at work
export const helperLine = (s) => {
  const ks = (s.kids || []).filter(isWork), n = ks.reduce((t, k) => t + (k.n || 1), 0), now = s.status === "running" ? ks.findLast((k) => k.status === "running") || ks.at(-1) : null;
  const what = now ? activityLabel(now).replace(/^[A-Z](?![A-Z])/, (c) => c.toLowerCase()) : s.status === "running" ? "starting" : s.status === "error" || s.outcome === "failed" ? "it did not finish" : s.report || "";
  return [what, n ? plural(n, "step") : ""].filter(Boolean).join(" · ") || "done";
};

// WHAT RAN SIDE BY SIDE (the owner, 2026-12-29: "a better way of showing what's running, especially things running in parallel"): rows next to each
// other where each began before one above it had ended, read off the server's own clock (`at`, `end`: chatlog) - so it reads the same while they
// work, once they are done and after a reload, and no row moves for it. -> each row's place in its run, null for one that ran alone
const APART = 0.1;            // ...seconds: a call told of in the beat its last one ended followed it
export const beside = (steps) => {
  const out = steps.map(() => null), on = (s) => s.status === "running";
  for (let i = 0; i < steps.length;) {
    let j = i + 1, till = steps[i].at ? steps[i].end || 0 : 0;
    for (; j < steps.length && steps[j].at && steps[j].at < till - APART; j += 1) till = Math.max(till, steps[j].end || 0);
    const run = steps.slice(i, j), many = (rs) => rs.reduce((n, s) => n + (s.n || 1), 0);
    if (run.length > 1) run.forEach((s, k) => { out[i + k] = { first: !k, last: k === run.length - 1, n: many(run), done: many(run.filter((x) => !on(x))), live: run.some(on),
      helpers: run.every((x) => x.kind === "helper"), at: run[0].at, end: till }; });
    i = j;
  }
  return out;
};

// ── consecutive calls of one kind read as one line ───────────────────────────────────────────────
const listOf = (xs, n = 3) => { const u = [...new Set(xs.filter(Boolean))]; return u.length > n ? `${u.slice(0, n).join(", ")} and ${u.length - n} more` : u.join(", "); };
const together = (run) => {
  const k = run[0].kind, n = run.length;
  // ...by their names, never the folder they sit in (walk 8: "Read 2 files in TQ-0001/" - the task's own outputs folder, Taskuary's word)
  // ...only files it named are files: a read of anything else is said by its own line (walk 2: reads of his documents were "Read 2 files")
  if (k === "read" && run.every((s) => named(s.file))) return `Read ${andList([...new Set(run.map((s) => baseName(s.file)))])}`;
  if (k === "search") { const ws = listOf(run.map((s) => plainPat(s.pattern) && quoted(s.pattern))); return ws ? `Searched files for ${ws}` : "Searched files"; }
  // ...a search given no words says none (the walk, 2026-11-21: "searched your mail for , searched your documents")
  if (k === "web") { const ws = listOf(run.map((s) => s.q && quoted(s.q))); return ws ? `Searched the web for ${ws}` : "Searched the web"; }
  // ...pages read, never the agent's own browser at work: two looks at its page read "Read 2 web pages" (design round 5, 2026-11-19)
  if (k === "page" && !run.some((s) => s.browser)) { const h = [...new Set(run.map((s) => s.host).filter(Boolean))]; return h.length === 1 ? `Read ${n} pages on ${h[0]}` : h.length ? `Read ${n} pages (${listOf(h)})` : `Read ${n} web pages`; }
  // ...one tool's mail calls by that tool's own words ("Read your mailbox", "Searched your mail"), their words listed (walk 2: three mailbox reads in a
  // row read "Searched your mail")
  if (k === "mail" && run.every((s) => s.q !== undefined)) { const ws = listOf(run.map((s) => s.q && !s.q.includes("$") && quoted(s.q))), own = run[0].stem;
    return own ? `${own}${ws ? ` for ${ws}` : ""}` : null; }
  // ...by the files it changed, each once: three edits of one file were "Changed 3 files"
  if (k === "edit" && run.every((s) => named(s.file))) return `Changed ${andList([...new Set(run.map((s) => baseName(s.file)))])}`;
  return run.every((s) => s.summary === run[0].summary) ? `${run[0].summary} (${n} times)` : null;
};
const statusOf = (run) => run.some((s) => s.status === "running") ? "running" : run.some((s) => s.status === "error") ? "error"
  : run.some((s) => s.status === "held") ? "held" : run.some((s) => s.status === "refused") ? "refused" : run.some((s) => s.status === "recovered") ? "recovered" : run.every((s) => s.status === "none") ? "none"
  : run.every((s) => s.status === "notdone") ? "notdone" : "done";
// ...a refusal's words - the exact fix, the agent's next step - are the agent's (stepWhy): its row is its one line, nothing behind it
const detailOf = (s) => (s.status === "refused" ? "" : [s.raw, s.output && `→ ${s.output.length > 1500 ? `${s.output.slice(0, 1500)}…` : s.output}`].filter(Boolean).join("\n"));
// A ROW WHOSE OUTPUT THE CHAT LEFT OUT (chatlog._cut: a finished turn's long output, fetched when he opens the row) carries where it is fetched
// (`more`) and each call it stands for (`outs`); `withOutputs` is its detail once the outputs came - the same words detailOf says of a whole one
const cutOf = (run) => (run.some((x) => x.cut) ? { more: run.find((x) => x.more)?.more, outs: run.map((x) => ({ id: x.id, raw: x.raw, output: x.output })) } : {});
// ...trimmed as a row's own output is (chatStream.eventsOf)
export const withOutputs = (outs, got) => outs.map((p) => detailOf({ raw: p.raw, output: got?.[p.id] !== undefined ? String(got[p.id]).trim() : p.output })).join("\n\n");
// A COMMAND AT WORK SHOWS ITS OUTPUT AS IT COMES (the owner, 2026-11-23: Zed and Toad draw a running command's terminal): its newest lines,
// behind its row's own disclosure while it runs (AgentStepRows: the same row it will be, never a block that opens and shuts by itself)
export const TAIL_LINES = 8;
export const tailOf = (out, n = TAIL_LINES) => String(out || "").replace(/\r\n?/g, "\n").replace(/\x1b\[[0-9;?]*[A-Za-z]/g, "").trimEnd().split("\n").slice(-n).join("\n");
const withCount = (summary, run) => run[0].kind === "mail" && run.every((s) => s.count !== undefined)
  ? `${summary} (${plural(run.reduce((t, s) => t + s.count, 0), "result")})` : summary;

function group(steps) {
  const out = [];
  for (let i = 0; i < steps.length;) {
    const s = steps[i];
    if (!("raw" in s) || s.kids?.length) { out.push(s); i += 1; continue; }
    let j = i + 1, end = s.end || 0;
    while (j < steps.length && s.kind !== "helper" && !(steps[j].at && steps[j].at < end - APART) && "raw" in steps[j] && !steps[j].kids?.length && steps[j].kind === s.kind
           // ..."(2 times)" only for the same command: two scripts of one length are two - and a call the agent titled stands as its own row,
           // in its own words, never merged into ours ("Read a.ts, b.ts and 2 more"): only the same title again is "(2 times)"
           // ...and only calls of ONE tool: a kind is a guess, a tool is what it is (walk 2: a read of his documents joined "Read 2 files")
           && steps[j].tool === s.tool && !s.apart
           && (["read", "search", "web", "page", "edit"].includes(s.kind) && !s.titled && !steps[j].titled
               || (steps[j].summary === s.summary && (s.kind !== "run" || steps[j].raw === s.raw))
               || (s.kind === "mail" && s.q !== undefined && steps[j].q !== undefined))
           // ...and a call that did nothing never joins one that did: each reads its own outcome
           && idle(steps[j]) === idle(s)) { end = Math.max(end, steps[j].end || 0); j += 1; }
    const run = steps.slice(i, j);
    const summary = run.length > 1 ? together(run) : null;
    // ...and a run still under way is doing its NEWEST call: "Reading 3 files" said less than "Reading BudgetTable.js"
    const last = run[run.length - 1], doing = last.status === "running" ? last.doing || present(last.summary) : present(summary || "");
    // ...KEYED BY ITS FIRST CALL, whatever joins it after (the owner, 2026-11-23: Zed, Toad keep a row's key for good): keyed by every call in it,
    // the row was a new one each time the run grew - drawn again from nothing, its open output shut - `n` says how many it holds
    if (run.length > 1 && summary) out.push({ ...s, unfinished: run.some((x) => x.unfinished) || undefined, ...(s.sh && run.some((x) => x.sh !== s.sh) ? { shs: [...new Set(run.map((x) => x.sh))], words: undefined } : {}), id: s.id, n: run.length, summary: withCount(summary, run), doing, status: statusOf(run), ...(s.at ? { end: run.every((x) => x.end) ? Math.max(...run.map((x) => x.end)) : undefined } : {}), detail: run.map(detailOf).join("\n\n"), ...cutOf(run),
      // ...and the server's why of the newest try that failed rides on the merged row (say.step_why) - the page's reading is the fallback only
      ...(run.some((x) => x.why) ? { why: run.filter((x) => x.why).at(-1).why } : {}) });
    else for (const x of run) out.push({ ...x, summary: withCount(x.summary, [x]), detail: detailOf(x), ...cutOf([x]), ...(x.status === "running" && x.output ? { tail: tailOf(x.output) } : {}) });
    i = j;
  }
  return out;
}

// the steps that are the agent's WORK - what the canvas folds into rows; prose stands on its own
export const isWork = (s) => !["said", "note", "error", "thought"].includes(s.kind);
