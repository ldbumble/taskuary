// WHAT A COMMAND DID, IN PLAIN WORDS (the owner, 2026-12-26: "when like it says ran git, ran command ... It's just too general. It's not saying what
// it's doing ... It's got to say more than that"). An agent that gives no words of its own for a command (Codex above all) is said here, by each
// program's own grammar: "Committed “Fix the totals”", "Compared with origin/master", "Ran tests for totals". Never by guessing what it meant:
// a program this page has no words for is said by its name and its first plain word ("Ran terraform plan"), and its row shows the command itself.
// NOTHING IS CLAIMED THAT THE LINE DOES NOT PROVE: a push whose answer went through a pipe "ran", it did not "push"; what stands after a `&&` in a
// line that went on regardless is said "if it got that far", and after a `||` "if needed". No variable, no option's value and nothing cut short
// is ever lifted into the words.
import { FED, FETCH, GREPS, LEAD, LISTS, READERS, SHELLS, prog, segments, unwrap, words } from "./shellLine.js";

const last = (p) => String(p || "").replace(/[\\/]+$/, "").split(/[\\/]+/).filter(Boolean).pop() || "";
const clip = (t, n) => { const s = String(t || "").replace(/\s+/g, " ").trim(); return s.length > n ? `${s.slice(0, n - 1).trimEnd()}…` : s; };
// a word that names a thing as it stands: no variable, pattern, quote or key-like run (letters and digits, 24 and longer)
const KEYLIKE = /^(?=.*\d)(?=.*[A-Za-z])[\w~.=+-]{24,}$/;
const plain = (w) => !!w && !/[$%`*?"'<>(){}[\]|;…\n]/.test(w) && !w.includes("[redacted") && !w.startsWith("-") && w !== FED && !KEYLIKE.test(w);
const SHA = /^[0-9a-f]{7,40}$/i;
// a branch, a commit or a place in git: whole, a commit by its first seven
const ref = (w) => (!w ? "" : SHA.test(w) && /\d/.test(w) ? w.slice(0, 7) : /^HEAD([~^]\d*)*$/.test(w) ? (w === "HEAD" ? "the last commit" : "an earlier commit") : plain(w) ? clip(w, 48) : "");
const FILE = /^[\w@+ .-]{0,60}\.[A-Za-z][A-Za-z0-9]{0,9}$/;
// a file by its name - and only a word that looks like one
const file = (w) => { const f = String(w || "").split("::")[0]; return plain(f) && !/^https?:/i.test(f) && (FILE.test(last(f)) || /^\.?[A-Z][A-Za-z]+file$|^\.[\w.-]+$/.test(last(f))) ? last(f) : ""; };
const place = (w) => (plain(w) && !/^https?:/i.test(w) ? (/^\.{1,2}[\\/]*$/.test(w) ? "" : clip(last(w), 40)) : "");
const list = (xs, n = 2) => { const u = [...new Set(xs.filter(Boolean))], more = u.length - n;
  return more > 0 ? `${u.slice(0, n).join(", ")} and ${more} more` : u.length > 1 ? `${u.slice(0, -1).join(", ")} and ${u.at(-1)}` : u.join(""); };
const quote = (t, n = 60) => { const s = clip(t, n); return /'/.test(s) ? `“${s}”` : `'${s}'`; };
const HELP = (args) => args.some((a) => a === "--help" || a === "-h" || a === "/?");
const option = (args, ...names) => { const i = args.findIndex((a) => names.includes(a)); if (i >= 0) return args[i + 1] || "";
  const eq = args.find((a) => names.some((n) => n.startsWith("--") && a.startsWith(`${n}=`))); return eq ? eq.slice(eq.indexOf("=") + 1) : ""; };
const has = (args, ...names) => args.some((a) => names.includes(a) || names.some((n) => n.startsWith("--") && a.startsWith(`${n}=`)));
// the words that are no option and no option's value (`valued`: the options that take one)
const bare = (args, valued = []) => { const out = [];
  for (let i = 0; i < args.length; i += 1) { if (valued.includes(args[i])) { i += 1; continue; } if (!args[i].startsWith("-") && !/^\d*>|^<|^&>/.test(args[i])) out.push(args[i]); else if (/^\d*>>?$/.test(args[i])) i += 1; }
  return out; };

// `did`: what it did, its verb first and in the past. `proof`: words that say it worked, so only where the line proves it did (else `Ran <name>`)
const did = (text, more = {}) => ({ did: text, ...more });
const act = (text, more = {}) => ({ did: text, proof: true, ...more });

const GIT_VALUED = ["-C", "-c", "--git-dir", "--work-tree", "--namespace"];
const git = (all, raw) => {
  let i = 0; while (i < all.length && all[i].startsWith("-")) i += GIT_VALUED.includes(all[i]) ? 2 : 1;
  const [op = "", ...args] = all.slice(i), dash = args.indexOf("--"), paths = (dash >= 0 ? args.slice(dash + 1) : []).map((p) => file(p) || place(p));
  const b = bare(dash >= 0 ? args.slice(0, dash) : args, ["-m", "-F", "-n", "--format", "--pretty", "--author", "--since", "--until", "-S", "-G", "-b", "-B", "-c", "-o", "--output", "-u"].filter((x) => x !== "-u" || op !== "push"));
  const files = paths.length ? paths : b.filter((x) => !/\.\./.test(x)).map(file).filter(Boolean), on = files.length ? list(files) : "", r = b.filter((x) => !file(x)).map(ref).filter(Boolean);
  if (!op) return all.includes("--version") ? did("Checked the Git version") : null;
  if (HELP(args)) return did(`Read the help for git ${op}`);
  const N = Number(option(args, "-n", "--max-count") || (args.map((a) => /^-(\d+)$|^-n(\d+)$/.exec(a)).find(Boolean) || []).slice(1).find(Boolean)) || 0;
  switch (op) {
    case "status": return did("Checked which files changed");
    case "log": case "shortlog": case "reflog": return did(on ? `Read the history of ${on}` : N === 1 ? "Read the last commit" : N ? `Read the last ${N} commits` : /\.\./.test(b[0] || "") ? `Read the commits in ${ref(b[0]) || "a range"}` : r[0] ? `Read the history of ${r[0]}` : "Read the commit history");
    case "diff": {
      const what = has(args, "--cached", "--staged") ? "the staged changes" : "";
      const range = (b.find((x) => /\.\./.test(x)) || "").split(/\.{2,3}/).filter(Boolean).map(ref).filter(Boolean);
      const sides = range.length ? range : r;
      if (what) return did(on ? `Checked the staged changes in ${on}` : "Checked the staged changes");
      if (on) return did(`Checked the changes in ${on}`);
      return did(!sides.length ? "Checked the code changes" : sides.length === 1 || /last commit/.test(sides[1]) ? `Compared the code with ${sides[0]}` : `Compared ${sides[0]} with ${sides[1]}`);
    }
    case "show": { const at = /^([^:]+):(.+)$/.exec(b[0] || ""); if (at && file(at[2])) return did(`Read ${file(at[2])}${ref(at[1]) ? ` as of ${ref(at[1])}` : " from an earlier commit"}`);
      return did(r[0] && !/commit/.test(r[0]) ? `Read ${SHA.test(b[0]) ? "commit " : ""}${r[0]}` : /earlier/.test(r[0] || "") ? "Read an earlier commit" : "Read the last commit"); }
    case "add": return did(has(args, "-A", "--all", ".") || b.includes(".") ? "Staged every change" : on ? `Staged ${on}` : r.length ? `Staged ${list(b.map(place))}` : "Staged changes");
    case "commit": {
      const typed = option(args, "-m", "--message", "-am"), said = typed && !/[$`]|…$|__script__/.test(typed) ? typed.split("\n")[0]
        : (/<<-?[ \t]*['"]?(\w+)['"]?[^\n]*\n\s*([^\n]+)/.exec(raw) || [])[2] || "";
      if (has(args, "--dry-run")) return did("Checked what a commit would hold");
      const amend = has(args, "--amend"), words = said.trim() && !/[$`]/.test(said) ? quote(said) : "";
      return act(amend ? `Amended the last commit${words && `: ${words}`}` : `Committed ${words || "its changes"}`, { ran: `Ran git commit${words && ` ${words}`}` });
    }
    case "push": {
      const to = /:\/\/|@/.test(b[0] || "") ? (/^(?:\w+:\/\/)?(?:[^@/]*@)?([\w.-]+)/.exec(b[0]) || [])[1] || "" : plain(b[0]) ? b[0] : "", spec = (b[1] || "").replace(/^\+/, ""), br = ref(spec.split(":").pop().replace(/^refs\/heads\//, "")), named = br && !/commit/.test(br) ? br : "";
      if (has(args, "--dry-run", "-n")) return did("Tried out a push without sending it");
      if (has(args, "--delete", "-d") || /^:/.test(spec)) return act(named ? `Deleted ${named} on ${to || "the remote"}` : "Deleted a branch on the remote");
      if (has(args, "--tags")) return act("Pushed the tags");
      return act(`${has(args, "-f", "--force", "--force-with-lease") || (b[1] || "").startsWith("+") ? "Force-pushed" : "Pushed"} ${named || "its commits"}${to ? ` to ${clip(to, 30)}` : ""}`, { ran: `Ran git push${to ? ` to ${clip(to, 30)}` : ""}${named ? `, ${named}` : ""}` });
    }
    case "fetch": return has(args, "--dry-run") ? did("Checked for new commits without fetching them") : act(b[1] && ref(b[1]) ? `Fetched ${ref(b[1])} from ${(!/:\/\/|@/.test(b[0]) && ref(b[0])) || "the remote"}` : ref(b[0]) && !/:\/\/|@/.test(b[0]) ? `Fetched the latest from ${ref(b[0])}` : "Fetched the latest commits");
    case "pull": return act(b[1] && ref(b[1]) ? `Pulled the latest ${ref(b[1])}` : "Pulled the latest commits");
    case "clone": { const n = place(String(b[0] || "").replace(/\.git$/, "").replace(/^https?:\/\/(?:[^/@]*@)?/i, "")); return act(n ? `Cloned ${n}` : "Cloned a repository"); }
    case "checkout": case "switch": {
      const made = option(args, "-b", "-B", "-c", "-C", "--create", "--orphan");
      if (made) return act(ref(made) ? `Created the branch ${ref(made)}` : "Created a branch");
      if (dash >= 0 || (on && op === "checkout")) return act(on ? `Put back ${on}` : "Put back files");
      return act(r[0] && !/commit/.test(r[0]) ? `Switched to ${r[0]}` : "Switched branch");
    }
    case "restore": return act(has(args, "--staged") ? `Unstaged ${on || "changes"}` : `Put back ${on || "files"}`);
    case "reset": return act(has(args, "--hard") ? `Reset the code to ${r[0] || "the last commit"}` : on ? `Unstaged ${on}` : `Moved back to ${r[0] || "the last commit"}`);
    case "branch":
      if (has(args, "-d", "-D", "--delete")) return act(ref(b[0]) ? `Deleted the branch ${b.map(ref).filter(Boolean).slice(0, 2).join(", ")}` : "Deleted a branch");
      if (has(args, "-m", "-M", "--move")) return act(ref(b.at(-1)) ? `Renamed the branch to ${ref(b.at(-1))}` : "Renamed the branch");
      if (has(args, "--show-current")) return did("Checked the current branch");
      return b.length && !has(args, "-a", "-r", "-v", "-vv", "--list", "-l", "--contains", "--merged", "--no-merged", "--format", "--sort") ? act(`Created the branch ${ref(b[0]) || "it needed"}`) : did("Listed the branches");
    case "merge": return has(args, "--abort") ? act("Called off the merge") : has(args, "--continue") ? act("Finished the merge") : act(r[0] ? `Merged ${r[0]}` : "Merged a branch");
    case "rebase": return has(args, "--abort") ? act("Called off the rebase") : has(args, "--continue", "--skip") ? act("Continued the rebase") : act(r[0] ? `Rebased onto ${r[0]}` : "Rebased its commits");
    case "cherry-pick": return act(r[0] ? `Copied over commit ${r[0]}` : "Copied over a commit");
    case "revert": return act(r[0] ? `Undid ${/commit/.test(r[0]) ? r[0] : `commit ${r[0]}`}` : "Undid a commit");
    case "stash": return /^(pop|apply)$/.test(b[0]) ? act("Brought back the changes set aside") : b[0] === "list" || b[0] === "show" ? did("Checked the changes set aside") : b[0] === "drop" || b[0] === "clear" ? act("Dropped the changes set aside") : act("Set its changes aside");
    case "worktree": return b[0] === "add" ? act(place(b[1]) ? `Made a second checkout, ${place(b[1])}` : "Made a second checkout") : b[0] === "remove" ? act(place(b[1]) ? `Removed the checkout ${place(b[1])}` : "Removed a checkout") : did("Listed the checkouts");
    case "tag": return !b.length || has(args, "-l", "--list", "--sort", "--points-at") ? did("Listed the tags") : act(has(args, "-d", "--delete") ? `Deleted the tag ${ref(b[0])}` : `Tagged ${ref(b[0])}`.trim());
    case "remote": return /^(add|set-url|remove|rm|rename)$/.test(b[0]) ? act("Changed the remotes") : did("Checked where it pushes to");
    case "rev-parse": return did(has(args, "--show-toplevel") ? "Found the repository's folder" : has(args, "--abbrev-ref") ? "Checked the current branch" : r[0] && !/commit/.test(r[0]) ? `Looked up the commit of ${r[0]}` : "Looked up the current commit");
    case "rev-list": return did(has(args, "--count") ? "Counted the commits" : "Listed the commits");
    case "merge-base": return did("Found where the branches split");
    case "ls-files": return did(on ? `Checked that Git tracks ${on}` : "Listed the files Git tracks");
    case "ls-remote": return did("Checked the branches on the remote");
    case "ls-tree": return did("Listed the files in a commit");
    case "blame": return did(on ? `Checked who changed ${on}` : "Checked who changed a file");
    case "describe": return did("Checked the version tag");
    case "grep": return null;
    case "archive": return has(args, "--list", "-l") ? did("Listed the archive formats") : act("Created an archive of the code");
    case "config": return b.length > 1 && !has(args, "--get", "--list", "-l", "--get-all") ? act("Changed a Git setting") : did("Checked the Git settings");
    case "apply": case "am": return has(args, "--check", "--stat") ? did("Checked a patch") : act("Applied a patch");
    case "clean": return has(args, "-n", "--dry-run") ? did("Checked for files Git does not track") : act("Deleted files Git does not track");
    case "init": return act("Started a repository");
    case "rm": return act(on ? `Deleted ${on}` : "Deleted files");
    case "mv": return act(on ? `Moved ${file(b[0]) || "a file"}` : "Moved files");
    case "submodule": return /^(update|init|add|sync)$/.test(b[0]) ? act("Updated the submodules") : did("Checked the submodules");
    case "check-ignore": return did(on ? `Checked if Git ignores ${on}` : "Checked what Git ignores");
    case "cat-file": case "hash-object": case "for-each-ref": case "show-ref": case "name-rev": return did("Looked something up in Git");
    default: return null;
  }
};

// GitHub's and GitLab's own command: a thing, then what was done with it
const HUB = { pr: "pull request", mr: "merge request", issue: "issue", run: "GitHub run", pipeline: "pipeline", ci: "pipeline", release: "release", repo: "repository", workflow: "workflow", gist: "gist", label: "label" };
const HUB_DID = { create: "Opened", close: "Closed", reopen: "Reopened", merge: "Merged", comment: "Commented on", edit: "Edited", review: "Reviewed", approve: "Approved", ready: "Marked ready", delete: "Deleted", note: "Commented on", update: "Edited", rerun: "Ran again", cancel: "Stopped", upload: "Added files to", run: "Started" };
const hub = (name) => (all) => {
  const where = name === "gh" ? "GitHub" : "GitLab", b = bare(all, ["-R", "--repo", "--json", "-q", "--jq", "-t", "--title", "-b", "--body", "-F", "-f", "-X", "--method", "-H", "-L", "--limit", "--state", "-s", "--search", "--template", "--head", "--base", "--author", "--label", "-l", "--body-file", "--input"]);
  const [thing = "", verb = "", id = ""] = b, noun = HUB[thing], n = /^#?\d{1,9}$/.test(id) ? ` ${id.replace("#", "")}` : "";
  if (HELP(all)) return did(`Read the help for ${name}${plain(thing) ? ` ${thing}` : ""}`);
  if (thing === "auth") return did(`Checked the ${where} sign-in`);
  if (thing === "search") return did(`Searched ${where}`);
  if (thing === "api") { const way = option(all, "-X", "--method").toUpperCase(), sends = way ? way !== "GET" : has(all, "-f", "-F", "--field", "--raw-field", "--input");
    const at = plain(verb) ? clip(verb.replace(/^\//, "").split("?")[0], 48) : ""; return sends ? act(`Sent a change to ${where}${at ? ` at ${at}` : ""}`, { ran: `Sent a request to ${where}${at ? ` at ${at}` : ""}` }) : did(at ? `Read ${at} on ${where}` : `Asked ${where} for data`); }
  if (!noun) return null;
  const title = verb === "create" && option(all, "-t", "--title"), said = title && plain(title.replace(/[()'"?]/g, "")) ? ` ${quote(title)}` : "";
  if (verb === "list" || verb === "ls" || !verb) return did(`Listed the ${noun === "repository" ? "repositories" : `${noun}s`}`);
  // ...a run on GitHub by what was asked of it: how it goes, what it printed, why it failed
  if (thing === "run" && verb === "view") return did(has(all, "--log-failed") ? "Read why a GitHub run failed" : has(all, "--log") ? "Read what a GitHub run printed" : "Checked how a GitHub run is going");
  if (thing === "run" && verb === "watch") return did("Waited for a GitHub run to finish");
  if (verb === "view" || verb === "get") return did(n || !/^(a|e|i)/.test(noun) || thing === "pr" ? `Read ${n ? `${noun}${n}` : thing === "repo" ? `the ${noun}` : `the ${noun}`}` : `Read the ${noun}`);
  if (verb === "watch" || verb === "checks" || verb === "status") return did(thing === "pr" || thing === "mr" ? `Checked the tests of ${n ? `${noun}${n}` : `the ${noun}`}` : `Watched the ${noun}${n}`);
  if (verb === "diff") return did(`Read the changes in ${n ? `${noun}${n}` : `the ${noun}`}`);
  if (verb === "checkout") return act(`Switched to ${n ? `${noun}${n}` : `the ${noun}`}`);
  if (verb === "clone") return act(`Cloned ${place(id) || "a repository"}`);
  if (verb === "download") return act(`Downloaded the ${noun}'s files`);
  if (verb === "create") return act(`${thing === "repo" || thing === "release" || thing === "label" ? "Created" : "Opened"} ${/^[aeiou]/.test(noun) ? "an" : "a"} ${noun}${said}`);
  if (verb === "ready") return act(`Marked ${n ? `${noun}${n}` : `the ${noun}`} ready for review`);
  if (HUB_DID[verb]) return act(verb === "rerun" ? `Started ${noun}${n} again` : `${HUB_DID[verb]} ${n ? `${noun}${n}` : `the ${noun}`}`, { ran: `Ran ${name} ${thing} ${verb}${n && `, ${noun}${n}`}` });
  return null;
};

// A TEST RUN BY WHAT IT TESTS: "Ran tests for totals and notes" - a test file's own name, its `test_` or `.test` off
const tested = (args) => { const fs = [...new Set(args.map(file).filter((f) => /\.(py|[cm]?[jt]sx?|rs|go|rb|php|cs|java|kt)$/i.test(f)))], of = fs.map((f) => (/^test_(\w+)\.\w+$|^([\w.-]+?)[._-](?:test|spec|tests)\.\w+$/i.exec(f) || []).slice(1).find(Boolean));
  const say = (xs) => (xs.length > 2 ? `${xs.slice(0, 2).join(", ")} and more` : xs.join(" and "));
  return !fs.length ? "" : of.every(Boolean) ? ` for ${say(of.map((x) => x.replace(/[_-]+/g, " ")))}` : ` in ${say(fs)}`; };
const pytest = (args, name = "pytest") => {
  const before = args.slice(0, args.includes("--") ? args.indexOf("--") : args.length);
  if (HELP(before)) return did(`Read the help for ${name}`);
  if (has(before, "--version") || (name === "pytest" && before.includes("-V"))) return did(`Checked the ${name} version`);
  if (name === "pytest" && has(before, "--collect-only", "--collectonly", "--co", "--fixtures", "--fixtures-per-test")) return did(`Listed the tests${tested(args)}`);
  if (name === "pytest" && has(before, "--setup-plan", "--setupplan", "--setup-only", "--setuponly")) return did("Checked how the tests set up");
  return did(tested(args) ? `Ran tests${tested(args)}` : "Ran the Python tests");
};
const python = (args, raw) => {
  let i = 0; while (i < args.length && /^-/.test(args[i]) && !/^-(m|c|)$/.test(args[i])) i += /^-[WX]$/.test(args[i]) ? 2 : 1;
  const a = args.slice(i);
  if (has(args, "--version", "-V")) return did("Checked the Python version");
  if (a[0] === "-m") {
    const m = a[1] || "", rest = a.slice(2);
    if (["pytest", "unittest"].includes(m)) return pytest(rest, m);
    if (TOOLS[m] && m !== "python") return TOOLS[m](rest, raw);
    if (m === "venv") return act("Set up a Python environment");
    if (m === "http.server") return did("Started a small web server");
    if (m === "json.tool") return did(`Checked the JSON${file(rest[0]) ? ` in ${file(rest[0])}` : ""}`);
    if (m === "py_compile" || m === "compileall") return did(rest.map(file).some(Boolean) ? `Checked that ${list(rest.map(file))} compiles` : "Checked that the Python code compiles");
    return plain(m) ? did(`Ran the Python module ${clip(m, 40)}`) : null;
  }
  if (a[0] === "-c") return did(`Ran a short Python script${touched(a[1])}`);
  if (!a.length || a[0] === "-" || a[0] === FED) return did(`Ran a Python script${touched(raw)}`);
  const f = file(a[0]);
  if (f === "manage.py" && plain(a[1])) return did(`Ran manage.py ${a[1]}`);
  return f ? did(`Ran ${f}`) : null;
};
// ...a script typed on the line, by the files it names: "Ran a Python script on totals.csv"
const DATA = /["']([^"'\n$%{}*]{1,120}\.(?:csv|tsv|xlsx?|json|jsonl|md|txt|html?|css|py|[cm]?[jt]sx?|ya?ml|toml|sql|db|sqlite3?|pdf|docx?|pptx?|png|jpe?g|svg|xml|log|ini|parquet))["']/gi;
const touched = (text) => { const f = [...new Set([...String(text || "").matchAll(DATA)].map((m) => file(m[1])).filter(Boolean))]; return f.length ? ` on ${list(f)}` : ""; };
const node = (args, raw) => {
  if (has(args, "--version", "-v")) return did("Checked the Node.js version");
  if (args.includes("--test")) return did(`Ran tests${tested(args) || " with Node.js"}`);
  if (has(args, "-e", "--eval", "-p", "--print")) return did(`Ran a short Node.js script${touched(raw)}`);
  if (has(args, "--check", "-c")) return did(`Checked the syntax of ${list(args.map(file)) || "a file"}`);
  const f = file(args.find((a) => !a.startsWith("-"))); return f ? did(`Ran ${f}`) : args.includes(FED) || !args.length ? did(`Ran a Node.js script${touched(raw)}`) : null;
};

const SCRIPTS = { test: "Ran the project's tests", tests: "Ran the project's tests", build: "Built the project", lint: "Checked the code style", typecheck: "Checked the types", "type-check": "Checked the types", format: "Formatted the code", dev: "Started the app", start: "Started the app", serve: "Started the app", preview: "Started the app" };
const npm = (name) => (args, raw) => {
  const sep = args.indexOf("--"), mine = sep < 0 ? args : args.slice(0, sep), b = bare(mine, ["-w", "--workspace", "--prefix", "-C", "--filter", "--registry"]), [task = "", sub = ""] = b;
  if (mine.some((a) => a === "-h" || a === "--help")) return did(`Read the help for ${name}`);
  if (mine.some((a) => ["-v", "--version", "--versions"].includes(a))) return did(`Checked the ${name} version`);
  const pk = (xs) => xs.filter(plain).map((x) => clip(x.replace(/(.)@[^/]*$/, "$1"), 30)), run = ["run", "run-script"].includes(task) ? sub : task;
  if (["install", "i", "add", "ci"].includes(task)) return act(pk(b.slice(1)).length ? `Installed ${list(pk(b.slice(1)))}` : "Installed the project's packages");
  if (["uninstall", "remove", "rm", "un"].includes(task)) return act(`Removed ${list(pk(b.slice(1))) || "a package"}`);
  if (task === "exec" || task === "dlx" || task === "x") return nested(args.slice(args.indexOf(task) + 1).filter((a) => a !== "--"), raw);
  if (["ls", "list", "outdated", "why", "explain", "ll"].includes(task)) return did("Checked the project's packages");
  if (task === "audit") return did("Checked the packages for known problems");
  if (["view", "info", "show"].includes(task)) return did(pk([sub]).length ? `Looked up the package ${pk([sub])[0]}` : "Looked up a package");
  if (task === "publish") return has(args, "--dry-run") ? did("Tried out a publish without sending it") : act("Published the package");
  if (task === "pack") return act("Packed the project");
  if (task === "init") return act("Started a project");
  if (!run) return name === "npm" ? null : act("Installed the project's packages");
  if (["config", "cache", "whoami", "root", "bin", "prefix", "link", "version", "update", "up", "upgrade", "prune", "rebuild"].includes(task)) return task.startsWith("up") ? act("Updated the project's packages") : null;
  const text = Object.hasOwn(SCRIPTS, run) ? SCRIPTS[run] : plain(run) ? `Ran the project's ${clip(run, 40)} script` : "Ran one of the project's scripts";
  return mine.some((a) => a.startsWith("--if-present")) ? did(plain(run) ? `Ran npm run ${clip(run, 40)}, if the project has it` : "Ran a script, if the project has it") : Object.hasOwn(SCRIPTS, run) && /^Built/.test(text) ? act(text, { ran: "Ran the project's build" }) : did(text);
};
// a tool started by another (`npx vitest`, `uv run pytest`, `poetry run mypy`): it is the tool that did the work
const nested = (args, raw) => { const at = args.findIndex((a) => !a.startsWith("-") && !/^[A-Za-z_]\w*=/.test(a)); return at < 0 ? null : say1(args.slice(at), raw) || (plain(args[at]) ? did(`Ran ${prog(args[at])}`) : null); };
const runner = (args, raw) => nested(args[0] === "run" ? args.slice(1) : args, raw);

// A DATABASE'S OWN QUESTION, by its first verb and the table it names
const SQLISH = /\b(select|insert\s+into|update|delete\s+from|create\s+(?:or\s+replace\s+)?(?:table|view|index)|alter\s+table|drop\s+(?:table|view|index)|exec(?:ute)?|with)\b/i;
const sql = (raw) => {
  const m = SQLISH.exec(raw); if (!m) return null;
  const v = m[1].toLowerCase().split(/\s+/)[0], rest = raw.slice(m.index), t = (v === "select" || v === "with" ? /\bfrom\s+([\w.[\]"]+)/i : /(?:into|update|from|table|view|index)\s+(?:if\s+(?:not\s+)?exists\s+)?([\w.[\]"]+)/i).exec(rest);
  const n = t ? last(t[1].replace(/["[\]]/g, "").split(".").pop()) : "", of = n ? ` ${clip(n, 32)}` : "";
  if (v === "select" || v === "with") return did(of ? `Looked up${of} in the database` : "Asked the database");
  return act({ insert: `Added rows to${of || " a table"}`, update: `Updated rows in${of || " a table"}`, delete: `Deleted rows from${of || " a table"}`, create: `Created${of || " a table"} in the database`, alter: `Changed the table${of}`, drop: `Dropped${of || " a table"} from the database` }[v] || "Ran a database procedure", { ran: "Ran a database change" });
};
const database = (args, raw) => sql(raw) || did(/\.(schema|tables)|\\d/.test(raw) ? "Checked the database's tables" : args.some((a) => /\.sql$/i.test(a)) ? `Ran ${file(args.find((a) => /\.sql$/i.test(a))) || "a SQL file"} on the database` : "Opened the database");

const on = (verb, what, args) => { const f = args.filter((a) => !a.startsWith("-")).map((a) => file(a) || place(a)).filter(Boolean); return `${verb} ${f.length ? list(f) : what}`; };
const things = (text, valued = []) => (args) => { const said = (what) => text.split("%").join(what); const f = bare(args, valued).map((a) => file(a) || place(a)).filter(Boolean);
  return did(f.length ? said(list(f)) : / in %$/.test(text) ? text.slice(0, -5) : said(/installed/.test(text) ? "a program" : "a file")); };
const DOCKER = { ps: "Listed the running containers", images: "Listed the container images", logs: "Read a container's log", inspect: "Looked at a container", stats: "Checked the running containers", version: "Checked the Docker version", info: "Checked Docker" };
const DOCKER_ACT = { build: "Built a container image", run: "Started a container", start: "Started a container", stop: "Stopped a container", restart: "Restarted a container", rm: "Deleted a container", rmi: "Deleted a container image", pull: "Pulled a container image", push: "Pushed a container image", up: "Started the containers", down: "Stopped the containers", exec: "Ran a command in a container", kill: "Stopped a container", prune: "Cleaned up Docker", cp: "Copied files with a container", login: "Signed in to the container registry" };
const docker = (args) => { const b = bare(args, ["-f", "--file", "-p", "--project-name", "-t", "--tag", "--name", "-e", "-v", "--network"]); const v = ["compose", "container", "image", "volume", "network", "system", "buildx"].includes(b[0]) ? b[1] : b[0];
  return DOCKER[v] ? did(DOCKER[v]) : DOCKER_ACT[v] ? act(DOCKER_ACT[v]) : v === "ls" ? did("Listed what Docker holds") : null; };
const kubectl = (args) => { const b = bare(args, ["-n", "--namespace", "-o", "-f", "-l", "--context", "-c", "--dry-run"]), [v, k] = b, of = plain(k) ? ` ${clip(k, 30)}` : "";
  if (v === "diff" || (has(args, "--dry-run") && !args.includes("--dry-run=none"))) return did("Previewed a cluster change");
  return { get: did(`Listed the cluster's${of || " resources"}`), describe: did(`Looked at the cluster's${of || " resources"}`), logs: did("Read a pod's log"), apply: act("Applied a change to the cluster"), delete: act(`Deleted the cluster's${of || " resources"}`), rollout: did("Checked a rollout"), exec: did("Ran a command in a pod") }[v] || null; };
const steps = (name, map) => (args) => { const v = args.find((a) => !a.startsWith("-")); return HELP(args) ? did(`Read the help for ${name}`) : Object.hasOwn(map, v) ? (Array.isArray(map[v]) ? act(...map[v]) : did(map[v])) : null; };
const fixes = (check, fix, ...flags) => (args) => { const f = args.map(file).filter(Boolean), where = f.length ? ` in ${list(f)}` : ""; return has(args, ...flags) ? act(`${fix}${where}`) : did(`${check}${where}`); };
const NETS = (args) => { const u = args.find((a) => !a.startsWith("-") && /[.:]/.test(a) && plain(a)); return u ? ` ${clip(u.replace(/^\w+:\/\//, "").split("/")[0].split("@").pop(), 40)}` : ""; };

// one program's words, by its name
const patched = (raw) => { const f = [...raw.matchAll(/^\*\*\* (Add|Update|Delete) File: (.+)$/gm)]; return !f.length ? null : act(`${f.every((m) => m[1] === "Add") ? "Wrote" : f.every((m) => m[1] === "Delete") ? "Deleted" : "Edited"} ${list(f.map((m) => file(m[2].trim()) || "a file"), 3)}`, { ran: "Ran a patch" }); };
const TOOLS = {
  bundle: (a, raw) => (a[0] === "exec" ? nested(a.slice(1), raw) : a[0] === "install" ? act("Installed the project's packages") : null), composer: steps("composer", { install: ["Installed the project's packages"], update: ["Updated the project's packages"], require: ["Installed a package"] }), man: (a) => (plain(a.at(-1)) ? did(`Read the manual for ${clip(a.at(-1), 30)}`) : null),
  apply_patch: (a, raw) => patched(raw), applypatch: (a, raw) => patched(raw),
  git, gh: hub("gh"), glab: hub("glab"), pytest: (a) => pytest(a), python, node,
  npm: npm("npm"), pnpm: npm("pnpm"), yarn: npm("yarn"), bun: npm("bun"), npx: nested, bunx: nested, pnpx: nested, uv: (a, raw) => (a[0] === "pip" ? TOOLS.pip(a.slice(1)) : a[0] === "sync" ? act("Installed the project's packages") : a[0] === "add" ? TOOLS.pip(["install", ...a.slice(1)]) : runner(a, raw)), uvx: nested, poetry: (a, raw) => (a[0] === "install" ? act("Installed the project's packages") : runner(a, raw)), pipenv: runner, pipx: runner, "cross-env": nested, dotenv: nested,
  pip: (a) => { const b = bare(a, ["-r", "--requirement", "-e", "-c", "--index-url", "-i", "--target", "-t"]), names = b.slice(1).filter(plain).map((x) => clip(x.split(/[=<>~![]/)[0], 30)).filter((x) => !/^\.+$/.test(x));
    return b[0] === "install" ? act(names.length ? `Installed ${list(names)}` : file(option(a, "-r", "--requirement")) ? `Installed the packages in ${file(option(a, "-r", "--requirement"))}` : "Installed the project's packages")
      : b[0] === "uninstall" ? act(`Removed ${list(names) || "a package"}`) : ["list", "show", "freeze", "check", "index"].includes(b[0]) ? did(b[0] === "show" && names.length ? `Checked which version of ${names[0]} is installed` : "Checked the installed packages") : null; },
  tsc: () => did("Checked the types"), mypy: things("Checked the types in %"), pyright: things("Checked the types in %"), eslint: fixes("Checked the code style", "Fixed the code style", "--fix"), stylelint: fixes("Checked the code style", "Fixed the code style", "--fix"),
  ruff: (a) => (a[0] === "format" ? (has(a, "--check", "--diff") ? did(on("Checked the format of", "the code", a.slice(1))) : act(on("Formatted", "the code", a.slice(1)))) : has(a, "--fix") && !has(a, "--diff") ? act("Fixed the code style") : did(a.slice(1).map(file).some(Boolean) ? `Checked the code style in ${list(a.slice(1).map(file))}` : "Checked the code style")), flake8: things("Checked the code style in %"), pylint: things("Checked the code style in %"), black: (a) => (has(a, "--check", "--diff") ? did("Checked the code format") : act(on("Formatted", "the code", a))), isort: (a) => act(on("Sorted the imports in", "the code", a)),
  prettier: (a) => (has(a, "--write", "-w") ? act(on("Formatted", "the code", a)) : did("Checked the code format")),
  jest: (a) => did(`Ran tests${tested(a) || " with Jest"}`), vitest: (a) => did(`Ran tests${tested(a) || " with Vitest"}`), mocha: (a) => did(`Ran tests${tested(a) || " with Mocha"}`), playwright: (a) => (a[0] === "install" ? act("Installed the test browsers") : did(`Ran browser tests${tested(a)}`)), cypress: (a) => did(`Ran browser tests${tested(a)}`), rspec: (a) => did(`Ran tests${tested(a)}`), phpunit: (a) => did(`Ran tests${tested(a)}`), tox: () => did("Ran the project's tests"),
  vite: (a) => (a[0] === "build" ? act("Built the app") : did("Started the app")), webpack: () => act("Built the app"), rollup: () => act("Built the app"), esbuild: () => act("Built the app"), next: (a) => (a[0] === "build" ? act("Built the app") : did("Started the app")), storybook: () => did("Started Storybook"), "ts-node": node, tsx: node,
  cargo: steps("cargo", { build: ["Built the project"], check: "Checked that the project compiles", test: "Ran the project's tests", run: "Ran the project", clippy: "Checked the code style", fmt: ["Formatted the code"], add: ["Added a package"], doc: ["Built the docs"], bench: "Timed the project" }),
  go: steps("go", { build: ["Built the project"], test: "Ran the project's tests", run: "Ran the project", vet: "Checked the code", fmt: ["Formatted the code"], mod: ["Updated the project's packages"], get: ["Installed a package"], version: "Checked the Go version" }),
  dotnet: steps("dotnet", { build: ["Built the project"], test: "Ran the project's tests", run: "Ran the project", restore: ["Installed the project's packages"], publish: ["Built the project for release"], add: ["Added a package"], format: ["Formatted the code"] }),
  mvn: steps("mvn", { test: "Ran the project's tests", package: ["Built the project"], install: ["Built the project"], compile: ["Built the project"], clean: ["Cleaned the build"], verify: "Ran the project's checks" }), gradle: steps("gradle", { test: "Ran the project's tests", build: ["Built the project"], assemble: ["Built the project"], clean: ["Cleaned the build"], check: "Ran the project's checks" }), gradlew: (a) => TOOLS.gradle(a),
  make: (a) => { const t = bare(a, ["-C", "-f", "-j"]).filter((x) => !/=/.test(x))[0]; return !t ? did("Ran the project's Makefile") : did(Object.hasOwn(SCRIPTS, t) && t !== "build" ? SCRIPTS[t] : plain(t) ? `Ran make ${clip(t, 40)}` : "Ran the project's Makefile"); }, just: (a) => (plain(a[0]) ? did(`Ran just ${clip(a[0], 40)}`) : null), cmake: () => act("Prepared the build"), ninja: () => act("Built the project"),
  docker, podman: docker, "docker-compose": docker, kubectl, helm: steps("helm", { install: ["Installed a chart on the cluster"], upgrade: ["Upgraded a chart on the cluster"], list: "Listed the cluster's charts", template: "Drew up a chart" }),
  terraform: steps("terraform", { plan: "Checked what Terraform would change", apply: ["Applied the Terraform changes"], init: ["Set up Terraform"], validate: "Checked the Terraform files", fmt: ["Formatted the Terraform files"], destroy: ["Deleted what Terraform had made"], output: "Read the Terraform outputs", show: "Read the Terraform state" }),
  systemctl: steps("systemctl", { status: "Checked a service", start: ["Started a service"], stop: ["Stopped a service"], restart: ["Restarted a service"], enable: ["Turned on a service"], disable: ["Turned off a service"] }), service: () => did("Checked a service"), journalctl: () => did("Read the system log"),
  sqlite3: database, psql: database, mysql: database, sqlcmd: database, "invoke-sqlcmd": database, duckdb: database, bq: database, redis: () => did("Asked Redis"), "redis-cli": () => did("Asked Redis"), mongosh: () => did("Asked the database"), pg_dump: () => act("Saved a copy of the database"),
  jq: things("Read values from %", ["--arg", "--argjson", "-f"]), yq: things("Read values from %"), xmllint: things("Checked the XML in %"),
  ps: () => did("Checked what is running"), top: () => did("Checked what is running"), tasklist: () => did("Checked what is running"), "get-process": () => did("Checked what is running"), gps: () => did("Checked what is running"), pgrep: () => did("Checked what is running"), "get-service": () => did("Checked the services"),
  kill: () => act("Stopped a program"), pkill: () => act("Stopped a program"), killall: () => act("Stopped a program"), taskkill: () => act("Stopped a program"), "stop-process": () => act("Stopped a program"), "start-process": (a) => did(on("Started", "a program", a.slice(0, 2).filter((x) => !x.startsWith("-")))),
  lsof: () => did("Checked which programs hold a file or port"), netstat: () => did("Checked the open ports"), ss: () => did("Checked the open ports"), "get-nettcpconnection": () => did("Checked the open ports"),
  df: () => did("Checked the free disk space"), du: things("Measured the size of %", ["-d", "--max-depth"]), free: () => did("Checked the free memory"), uptime: () => did("Checked how busy the computer is"), "get-psdrive": () => did("Checked the free disk space"),
  which: things("Checked if % is installed"), where: things("Checked if % is installed"), "where.exe": things("Checked if % is installed"), "get-command": things("Checked if % is installed"), gcm: things("Checked if % is installed"), command: (a) => (has(a, "-v", "-V") ? TOOLS.which(a) : nested(a)),
  whoami: () => did("Checked who is signed in"), hostname: () => did("Checked the computer's name"), uname: () => did("Checked the system"), id: () => did("Checked who is signed in"), pwd: () => did("Checked which folder it is in"), "get-location": () => did("Checked which folder it is in"), gl: () => did("Checked which folder it is in"), date: () => did("Checked the date"), "get-date": () => did("Checked the date"), printenv: () => did("Checked the settings it runs with"), nproc: () => did("Checked the system"), ver: () => did("Checked the system"), "get-computerinfo": () => did("Checked the system"),
  wc: things("Counted the lines in %"), "measure-object": () => did("Counted the results"), sort: things("Sorted %", ["-k", "-t"]), uniq: things("Checked % for repeats"), cut: things("Read columns of %", ["-d", "-f"]), column: things("Read %"), strings: things("Read the text in %"), xxd: things("Read the bytes of %"), hexdump: things("Read the bytes of %"), od: things("Read the bytes of %"),
  diff: things("Compared %"), "compare-object": things("Compared %"), fc: things("Compared %"), cmp: things("Compared %"), stat: things("Checked the details of %", ["-c", "-f", "--format"]), file: things("Checked what kind of file % is"), realpath: things("Checked where % is"), readlink: things("Checked where % points"), "resolve-path": things("Checked where % is"), basename: () => null, dirname: () => null, "test-path": things("Checked if % exists"), "get-item": things("Checked the details of %"), "get-itemproperty": things("Checked the details of %"), "get-filehash": things("Checked the fingerprint of %"), md5sum: things("Checked the fingerprint of %"), sha256sum: things("Checked the fingerprint of %"), shasum: things("Checked the fingerprint of %", ["-a"]), certutil: () => did("Checked a file's fingerprint"),
  "import-csv": things("Read %"), "convertfrom-json": () => did("Read JSON"), "export-csv": (a) => act(on("Wrote", "a file", a.slice(0, 2))), "invoke-expression": () => null,
  tar: (a) => { const f = a.map(file).filter(Boolean)[0], v = (a[0] || "").replace(/^-/, ""); return /t/.test(v) && !/[xc]/.test(v) ? did(f ? `Listed what is in ${f}` : "Listed an archive") : /x/.test(v) || has(a, "--extract") ? act(f ? `Unpacked ${f}` : "Unpacked an archive") : act(f ? `Packed files into ${f}` : "Packed files"); }, zip: (a) => act(file(a.find((x) => !x.startsWith("-"))) ? `Packed files into ${file(a.find((x) => !x.startsWith("-")))}` : "Packed files"), unzip: (a) => { const f = file(a.find((x) => !x.startsWith("-"))); return has(a, "-l", "-t") ? did(f ? `Listed what is in ${f}` : "Listed an archive") : act(f ? `Unpacked ${f}` : "Unpacked an archive"); }, gzip: (a) => act(on("Packed", "a file", a)), gunzip: (a) => act(on("Unpacked", "a file", a)), "compress-archive": () => act("Packed files"), "expand-archive": (a) => act(on("Unpacked", "an archive", a.slice(0, 2))),
  chmod: (a) => act(on("Changed who may use", "a file", a.slice(1))), chown: (a) => act(on("Changed the owner of", "a file", a.slice(1))), ln: () => act("Made a link to a file"), touch: (a) => did(on("Created", "a file", a)), mkdir: (a) => did(on("Created the folder", "", a).trim()), md: (a) => did(on("Created the folder", "", a).trim()), mktemp: () => act("Made a temporary file"), tee: (a) => act(on("Wrote", "a file", a)),
  ssh: (a) => did(`Ran a command on${NETS(bare(a, ["-i", "-p", "-o", "-L"])) || " another computer"}`), scp: () => act("Copied files to or from another computer"), rsync: () => act("Copied files"), sftp: () => act("Copied files to or from another computer"), ping: (a) => did(`Checked that${NETS(a) || " a computer"} answers`), nslookup: (a) => did(`Looked up the address of${NETS(a) || " a site"}`), dig: (a) => did(`Looked up the address of${NETS(a) || " a site"}`), "test-netconnection": (a) => did(`Checked that${NETS(a) || " a computer"} answers`), openssl: () => did("Checked a certificate or key"),
  open: (a) => did(on("Opened", "a file", a)), start: (a) => did(on("Opened", "a file", a)), "xdg-open": (a) => did(on("Opened", "a file", a)), code: (a) => did(on("Opened", "the editor", a)), explorer: () => did("Opened a folder"),
  timeout: (a, raw) => nested(a.slice(a.findIndex((x) => /^\d/.test(x)) + 1), raw), watch: nested, brew: steps("brew", { install: ["Installed a program"], list: "Listed the installed programs", upgrade: ["Updated the installed programs"], services: "Checked the services" }), apt: steps("apt", { install: ["Installed a program"], update: "Checked for new programs", list: "Listed the installed programs" }), "apt-get": (a) => TOOLS.apt(a), winget: steps("winget", { install: ["Installed a program"], list: "Listed the installed programs", search: "Searched for a program" }), choco: steps("choco", { install: ["Installed a program"], list: "Listed the installed programs" }),
  ffmpeg: (a) => act(on("Converted", "a video", a.slice(-1)).replace("Converted", "Made")), ffprobe: things("Checked the details of %"), convert: (a) => act(on("Made", "a picture", a.slice(-1))), magick: (a) => act(on("Made", "a picture", a.slice(-1))), pandoc: (a) => act(`Made ${file(option(a, "-o", "--output")) || "a document"}`), pdftotext: things("Read the text of %"), pdfinfo: things("Checked the details of %"), soffice: () => act("Converted a document"), libreoffice: () => act("Converted a document"),
  az: (a) => (plain(a[0]) ? did(`Asked Azure about ${clip(a[0], 30)}`) : null), aws: (a) => (plain(a[0]) ? did(`Asked AWS about ${clip(a[0], 30)}`) : null), gcloud: (a) => (plain(a[0]) ? did(`Asked Google Cloud about ${clip(a[0], 30)}`) : null), wrangler: steps("wrangler", { deploy: ["Deployed to Cloudflare"], dev: "Started the app", tail: "Read the live log" }), vercel: () => act("Deployed to Vercel", { ran: "Ran vercel" }), netlify: () => act("Deployed to Netlify", { ran: "Ran netlify" }),
};
for (const [a, b] of [["py", "python"], ["python3", "python"], ["python2", "python"], ["pip3", "pip"], ["nodejs", "node"], ["wsl", "timeout"]]) if (a !== "wsl") TOOLS[a] = TOOLS[b];

// ...the commands that read, look and fetch
const lines = (args) => { const m = /^(\d+)(?:,(\d+))?p$/.exec(args.find((a) => /^\d+(,\d+)?p$/.test(a)) || ""); return m ? (m[2] ? `lines ${m[1]} to ${m[2]} of ` : `line ${m[1]} of `) : ""; };
const PLAINPAT = (p) => !!p && !/[$`…]|__script__/.test(p) && p.length < 60;
// ...a pattern by the plain words it looks for: `foo|bar\(` is “foo” and “bar”; one that is all syntax names none
export const looked = (p) => { if (!PLAINPAT(p)) return ""; const xs = p.split(/\\?\|/).map((x) => x.replace(/\\[bsSwWd][+*?]?/g, " ").replace(/^\^|\$$/g, "").replace(/\\([^\w])/g, "$1").replace(/[(:=\s]+$/, "").trim());
  const ok = xs.map((x) => x.replace(/\.[*+]\??/g, "…")).filter((x) => /^[\w@#.,:/ …-]*[A-Za-z0-9][\w@#.,:/ ()…-]*$/.test(x) && x.length > 1); return ok.length === xs.length && ok.length ? ok.slice(0, 2).map((x) => quote(x, 32)).join(ok.length > 2 ? ", " : " and ") + (ok.length > 2 ? ` and ${ok.length - 2} more` : "") : ""; };
const GREP_VALUED = ["-A", "-B", "-C", "-m", "-g", "--glob", "-t", "--type", "--include", "--exclude", "--exclude-dir", "-f", "--max-count", "-e", "--regexp", "-T", "-path", "-pattern", "-context", "-Path", "-Pattern", "-Context", "-Include"];
const search = (args) => {
  const low = args.map((a) => a.toLowerCase()), at = (n) => { const i = low.indexOf(n); return i >= 0 ? args[i + 1] : ""; }, given = at("-e") || at("--regexp") || at("-pattern");
  const b = bare(args, GREP_VALUED), pat = given || b[0], where = [...(at("-path") ? at("-path").split(",") : []), ...b.slice(given ? 0 : 1)];
  if (has(args, "--files")) return did(`Listed the files${place(b[0]) ? ` in ${place(b[0])}` : ""}`);
  const inside = list(where.map((x) => (/[*?]/.test(x) ? place(x.replace(/[\\/][^\\/]*[*?].*$/, "")) : file(x) || place(x))).filter(Boolean)), w = looked(pat);
  return { did: `Searched ${inside || "the files"}${w ? ` for ${w}` : ""}`, search: true };
};
const reads = (p, args) => {
  const inplace = p === "sed" && args.some((a) => /^-i|^--in-place/.test(a)), b = bare(args, ["-n", "-c", "-TotalCount", "-Tail", "-First", "-Encoding", "-totalcount", "-tail", "-F", "-v"].filter((x) => !(x === "-n" && p === "sed")));
  const f = b.filter((a) => !/^\d+$/.test(a)).filter((a, i) => !(["sed", "awk"].includes(p) && i === 0 && !has(args, "-e", "-f"))).map(file).filter(Boolean);
  const to = args.findIndex((a) => /^>>?$/.test(a)), into = to >= 0 ? args[to + 1] : (args.find((a) => /^>>?[^>&]/.test(a)) || "").replace(/^>+/, "");
  if (into && !/^(\/dev\/null|nul|\$null)$/i.test(into)) return act(file(into) ? `Wrote ${file(into)}` : "Wrote a file");
  if (inplace) return act(f.length ? `Edited ${list(f)}` : "Edited a file");
  return { did: `Read ${p === "sed" && f.length === 1 ? lines(args) : ""}${f.length ? list(f) : "a file"}`, reads: f.length && !(p === "sed" && lines(args)) ? f : null };
};
const lists = (p, given) => {
  const args = p === "dir" ? given.filter((a) => !/^\/\w/.test(a)) : given;
  const b = bare(args, ["-maxdepth", "-mindepth", "-type", "-name", "-iname", "-path", "-newer", "-mtime", "-size", "-exec", "-printf", "-Filter", "-filter", "-Include", "-include", "-Depth", "-e", "-d", "-L", "-I"]);
  const pat = option(args, "-name", "-iname", "-Filter", "-filter", "-Include", "-include", "-e") || b.find((a) => /[*?]/.test(a)) || "", kind = /^(?:.*[\\/])?\*+(\.\w{1,8})$/.exec(pat), named = last(pat).replace(/[*?]+/g, " ").trim();
  const ds = b.filter((a) => !/[*?]/.test(a) && place(a)), d = ds[0], inside = d ? ` in ${list(ds.map(place))}` : "";
  if (/^env:/i.test(b[0] || "")) return did("Checked the settings it runs with");
  if (has(args, "-delete") || (args.includes("-exec") && /^(rm|del)$/.test(option(args, "-exec")))) return act(`Deleted files${inside}`);
  if (pat) return did(kind ? `Looked for ${kind[1]} files${inside}` : plain(named) && named.length > 1 ? `Looked for ${quote(named, 32)} files${inside}` : `Looked for files${inside}`);
  return did(d && ds.every((x) => file(x) && /\.\w+$/.test(x)) ? `Checked ${list(ds.map(file))}` : `Listed the files${inside || (b.some((a) => !/^\.[\\/]?$/.test(a)) ? " in a folder" : " here")}`);
};
const fetches = (args, raw, page) => {
  const low = args.map((a) => a.toLowerCase()), url = args.find((a) => /^https?:\/\//i.test(a) || /^(localhost|127\.0\.0\.1)[:/]/.test(a)), at = url && page(/^https?:/i.test(url) ? url : `http://${url}`);
  const local = /^(localhost|127\.0\.0\.1|0\.0\.0\.0)\b/i.test(at || ""), where = local ? `this computer's own server${/\//.test(at) ? ` at /${clip(at.split("/").slice(1).join("/"), 40)}` : ""}` : at || "a web page";
  const flag = (x) => args.findIndex((a) => new RegExp(`^-[a-zA-Z]*${x}$`).test(a) && !/^-(out|method|uri|head)/i.test(a)), after = (x) => (flag(x) >= 0 ? args[flag(x) + 1] || "" : "");
  const way = (after("X") || option(args, "--request") || (low.indexOf("-method") >= 0 ? args[low.indexOf("-method") + 1] : "")).toUpperCase(), sends = way ? !/^(GET|HEAD)$/.test(way) : args.some((a) => /^(-[a-zA-Z]*d|--data.*|-F|--form|--json|-T|--upload-file)(=|$)/.test(a) && a !== "--head");
  if (sends) return act(way === "DELETE" ? `Deleted something at ${where}` : `Sent data to ${where}`, { ran: `Sent a request to ${where}` });
  if (raw.trimStart().startsWith("wget") && !has(args, "-qO-", "-O-", "--spider") && file((at || "").split("/").pop()) && !after("O")) return act(`Downloaded ${file(at.split("/").pop())} from ${at.split("/")[0]}`, { ran: `Asked ${where} for a file` });
  const o = after("o") || option(args, "-O") || option(args, "--output", "-OutFile", "-outfile"); if (file(o)) return act(`Downloaded ${file(o)}${at && !local ? ` from ${at.split("/")[0]}` : ""}`, { ran: `Asked ${where} for a file` });
  return did(flag("I") >= 0 || args.includes("--head") || local ? `Checked ${where}` : `Read ${where}`);
};

// one command's words, or null where this page has none
let help = {};
export const learn = (x) => { help = x; };       // ...the words agentSteps already has: a file moved, the browser, Taskuary's own command, a page's address
const say1 = (w, raw) => {
  const p = prog(w[0]), args = w.slice(1);
  if (GREPS.has(p) || (p === "git" && args[0] === "grep")) return search(p === "git" ? args.slice(1) : args);
  if (READERS.has(p)) return HELP(args) ? did(`Read the help for ${p}`) : reads(p, args);
  if (LISTS.has(p)) return lists(p, args);
  if (FETCH.has(p)) return help.own?.(args, raw) || fetches(args, raw, help.page || (() => ""));
  if (p === "agent-browser") return did(help.browser?.(args) || "Used the browser");
  if (p === "taskuary") return did(help.cli?.(args) || "Asked Taskuary");
  if (/^(new-item|ni)$/.test(p) && args.some((a) => /^directory$/i.test(a))) return did(on("Created the folder", "", args.filter((a) => !/^(directory)$/i.test(a))).trim());
  const moved = help.file?.(p, args.filter((a) => !a.startsWith("-") && !/^\d*>/.test(a))); if (moved) return did(moved);
  if (Object.hasOwn(TOOLS, p)) return TOOLS[p](args, raw);
  if (/^(--version|-version|-V)$/.test(args[0]) || (args.length === 1 && args[0] === "version")) return did(`Checked the ${clip(p, 30)} version`);
  if (args.length === 1 && HELP(args)) return did(`Read the help for ${clip(p, 30)}`);
  const script = args.find((a) => !a.startsWith("-")); if (/^(java|ruby|perl|php|lua|rscript|julia|swift|kotlin|scala|deno|bash)$/.test(p) && /\.\w+$/.test(script || "") && file(script)) return did(`Ran ${file(script)}`);
  if (/\.(sh|py|js|mjs|ts|rb|pl|ps1|bat|cmd)$/i.test(w[0]) && file(w[0])) return did(`Ran ${file(w[0])}`);
  return null;
};
// ...and its name where there are none: the program and its first plain word, where that word is one ("Ran terraform plan") - never an option's value
// an option that has a program only say what it would do (`--dry-run`, `-check`, `-WhatIf`, `rsync -n`): nothing was changed, whatever the program
const DRY = /^--?(?:dry-?run|check|whatif|simulate|just-print|no-act)(?:=(?!none|false)[\s\S]*)?$/i, DIFFS = new Set(["isort", "black", "ruff", "prettier", "gofmt"]);
// ...and words that claim no change stand as they are ("Tried out a push without sending it", "Ran build.js")
const SAW = /^(?:Checked|Tried|Previewed|Read|Ran|Listed|Looked|Compared|Searched|Counted|Measured|Started|Printed)\b/;
const preview = (w) => { const p = prog(w[0]), a = w.slice(1);
  return a.some((x) => DRY.test(x)) || (DIFFS.has(p) && a.includes("--diff")) || (a.some((x) => /^-[a-zA-Z]*n[a-zA-Z]*$/.test(x)) && (["rsync", "make"].includes(p) || (p === "git" && a[0] === "add"))); };
const nameOf = (w) => { const p = prog(w[0]), sub = w[1]; return [clip(p, 40), sub && /^[a-z][a-z:-]{1,24}$/.test(sub) ? sub : ""].filter(Boolean).join(" "); };

// words that only set the scene: a line made of these alone did nothing to say, beside something else none is said
const SCENE = new Set(["cd", "pushd", "popd", "set-location", "push-location", "pop-location", "sl", "export", "set", "setx", "source", ".", "unset", "trap", "true", "false", ":", "clear", "cls", "echo", "printf", "write-host", "write-output", "read", "test", "[", "[[", "for", "foreach", "while", "until", "if", "elseif", "elif", "switch", "case", "esac", "try", "catch", "finally", "param", "return", "exit", "break", "continue", "fi", "done", "local", "function", "declare", "typeset", "shopt", "ulimit", "umask", "wait", "sleep", "start-sleep", "set-strictmode", "import-module", "add-type", "chcp", "out-null", "out-string", "select-object", "where-object", "foreach-object", "format-table", "format-list", "sort-object"]);
// ...past the words that only lead to a command (sudo, time, a variable set for it, xargs and its options)
const led = (words_) => { let w = words_;
  while (w.length && (LEAD.has(w[0]) || /^[A-Za-z_]\w*=/.test(w[0]))) { const x = w[0]; w = w.slice(1); if (x === "xargs") while (/^-/.test(w[0] || "")) w = w.slice(/^-[aIdLnPs]$/.test(w[0]) ? 2 : 1); }
  return w; };
// ...what a piped command did, where it did more than pass its lines on
const passed = (texts, raw) => (texts || []).flatMap((t) => { const w = led(words(t)), p = prog(w[0]);
  if (SHELLS.has(p) || /^(iex|invoke-expression)$/.test(p) || (/^(python3?|node|perl|ruby)$/.test(p) && (w.length < 2 || w[1] === "-"))) return [{ did: "Ran what it fetched as a script", shell: true }];
  if (/^(psql|mysql|mariadb|sqlite3|sqlcmd|duckdb)$/.test(p) && !sql(t)) return [{ did: "Ran it on the database" }];
  const s = w.length && /^[\w.:\/\\~+@-]+$/.test(w[0]) && !SCENE.has(p) ? say1(w, raw) : null; return s?.proof || (s && /^(Deleted|Moved|Copied|Renamed|Wrote|Created|Installed)\b/.test(s.did)) ? [{ ...s, did: s.did.replace(/ a file$/, words(t)[0] === "xargs" ? " files" : " a file") }] : []; });
const FOLDER = /^(cd|pushd|set-location|push-location|sl)$/;
// ...and what a line made of nothing else did
const alone = (p, w) => (FOLDER.test(p) ? `Went to ${place(w[1]) ? `the folder ${place(w[1])}` : "another folder"}` : /^(echo|printf|write-host|write-output)$/.test(p) ? "Printed a line" : /^(export|set|setx|unset|local|declare)$/.test(p) || /^\$/.test(w[0]) ? "Set a value for its commands"
  : /^(sleep|start-sleep|wait)$/.test(p) ? (/^\d{1,5}$/.test(w.at(-1)) ? `Waited ${w.at(-1)} second${w.at(-1) === "1" ? "" : "s"}` : "Waited") : /^(test|\[|\[\[|if)$/.test(p) ? (file(w.find((x, i) => /^-[efds]$/.test(w[i - 1]))) ? `Checked if ${file(w.find((x, i) => /^-[efds]$/.test(w[i - 1])))} exists` : "Checked a condition") : "");

const MOST = 4;
// ── the whole line: each command it ran, in order, said once ────────────────────────────────────
// `state`: running, held, done or error. -> {said: [..], more, note} - `said` empty where the command must show itself
export function sayCommand(cmd, state = "done") {
  const { text } = unwrap(cmd), cut = /…\s*$/.test(text);
  // ...the agent's own note over its line (`# Compare the totals`) says what the line is for, in its own words
  const own = (/^\s*#(?!!)\s*([A-Za-z][^\n]{3,})\n/.exec(text) || [])[1];
  // ...PowerShell's "stop here if that failed" is its `&&`: the line went on only where the command worked
  const body = text.replace(/^[ \t]*#[^\n]*$/gm, "").replace(/[;\s]*\bif\s*\(\s*\$LASTEXITCODE(?:\s+-ne\s+0)?\s*\)\s*\{\s*exit\s+\$LASTEXITCODE\s*;?\s*\}[;\s]*(?=\S)/gi, " && ");
  const segs = segments(body, { skipFunctions: true }), pipes = [];
  for (const s of segs) if (s.piped && pipes.length) { pipes.at(-1).next = s.next; pipes.at(-1).fed = true; } else pipes.push({ ...s });
  // a script handed to a program (`@'...'@ | python -`): the program after the pipe did the work
  // ...and what a pipe is handed to is no filter where it acts: `curl … | bash` ran what it fetched, `… | xargs rm` deleted
  let k = -1; for (const s of segs) { if (!s.piped || k < 0) { k += 1; continue; } (pipes[k].into ||= []).push(s.text); }
  segs.forEach((s, i) => { if (s.text === FED && segs[i + 1]?.piped) { const p = pipes.find((x) => x.text === FED); if (p) p.text = segs[i + 1].text; } });
  const pure = (i) => pipes.slice(i).every((p, k, a) => p.next === "&&" || (k === a.length - 1 && p.next !== "||")), out = [], went = state !== "error";
  let branch = false, real = 0, folder = true, scene = "";
  pipes.forEach((p, i) => {
    let w = words(p.text), up = i ? pipes[i - 1].next : ";";
    if (cut && i === pipes.length - 1) w = [...w.slice(0, -1), ...(w.at(-1).includes("::") ? [w.at(-1).split("::")[0]] : [])];           // the end of a line cut short is half a word
    if (/^(if|elseif|elif|catch|case|switch)$/i.test(w[0] || "")) branch = true;
    const then = /^(then|else)$/.test(w[0] || "") || (branch && up === "{");
    if (/^(fi|esac)$/.test(w[0] || "") || (branch && up !== "{" && !then && !/^(if|elif|elseif)$/i.test(w[0] || ""))) branch = false;
    if (/^[A-Za-z_]\w*=\(/.test(w[0] || "")) return;
    if (w[0] === "env" && w.length === 1) w = ["printenv"];
    w = led(w);
    if (/^\$[\w:]+$/.test((w[0] || "").split("=")[0]) && (/=/.test(w[0]) || w[1] === "=")) { scene ||= alone("", w); if (/^\$[\w:]+\s*\+?=\s*['"@$[\d{]/.test(p.text)) return; w = /=/.test(w[0]) ? [w[0].slice(w[0].indexOf("=") + 1), ...w.slice(1)].filter(Boolean) : w.slice(2); }
    if (w[0] === "&") w = w.slice(1);
    if (w.length && /^\(+[\w-]/.test(w[0])) w = [w[0].replace(/^\(+/, ""), ...w.slice(1)];
    if (!w.length || (!/^[\w.:\/\\~+@-]+$/.test(w[0]) && !/^[^"'$]+[\\/][^"'$]+\.exe$/i.test(w[0])) || !/[A-Za-z]/.test(w[0]) || w[0] === FED) return;
    if (/\)$/.test(w.at(-1)) && !w.at(-1).includes("(")) w = [...w.slice(0, -1), w.at(-1).replace(/\)+$/, "")].filter(Boolean);
    const name = prog(w[0]);
    if (SHELLS.has(name)) { const f = w.slice(1).map(file).find(Boolean), at = w.findIndex((a) => /^(-l?c|-command|\/c)$/i.test(a)), inner = at > 0 && sayCommand(w.slice(at + 1).join(" "), state);
      if (inner) { out.push(...inner.said.map((t) => ({ t }))); real += 1; } else if (f) { out.push({ t: tense(`Ran ${f}`, state) }); real += 1; } return; }
    const to = /^(echo|printf|write-output|write-host)$/.test(name) && /(?:^|\s)(?:>>?|\d>>?)\s*(\S+)\s*$/.exec(p.text), then_ = passed(p.into, text);
    if (to && !/^(\/dev\/null|&\d|\$null|nul)$/i.test(to[1])) { real += 1; out.push({ t: tense(file(to[1]) ? `Wrote ${file(to[1])}` : "Wrote a file", state) }); return; }
    if (SCENE.has(name) && then_.length) { real += 1; for (const x of then_) out.push({ t: tense(x.did, state), act: true }); return; }
    if (SCENE.has(name)) { if (!FOLDER.test(name)) folder = folder && name === "true" ? false : folder; if (up === "||") folder = false; scene ||= alone(name, w); return; }
    // did it run? The first command did, and one after a `;`. One after a `&&` did where the line ended well and nothing after it could have hidden a stop
    const first = real === 0 && folder && pipes.slice(0, i).every((q) => q.next === "&&" && FOLDER.test(prog(words(q.text)[0])));
    const sure = !then && up !== "||" && (up !== "&&" || (pure(i) && (went || first))), ended = went && !p.fed && !cut && pure(i);
    const found = say1(w, `${p.text}\n${text}`) || { did: `Ran ${nameOf(w)}`, bare: true };
    const s = (found.proof || found.bare || name === "make" || !SAW.test(found.did)) && preview(w) ? did(`Checked what ${nameOf(w)} would do`) : found;
    real += 1;
    const t = s.proof && !(ended && sure) && state !== "running" && state !== "held" ? s.ran || `Ran ${nameOf(w)}` : s.did;
    out.push({ t: tense(t, state), if: sure || state === "running" || state === "held" ? "" : up === "||" || then ? ", if needed" : ", if it got that far", ...(sure && s.reads ? { reads: s.reads } : {}), bare: s.bare, act: !!s.proof });
    for (const x of then_) out.push({ t: tense(x.shell || !x.proof || state === "running" || state === "held" ? x.did : x.ran || x.did, state), act: true });
  });
  if (own && !/[$`]/.test(own)) return { said: [clip(own.replace(/^./, (c) => c.toUpperCase()), 110)], more: 0, own: true };
  // files read in one line are named together, and the same words said once
  const files = out.flatMap((x) => x.reads || []), done = []; let read = false;
  // ...and what hangs on the same turn is one thing said, so its "if" covers all of it
  for (let i = out.length - 1; i > 0; i -= 1) if (out[i].if && out[i].if === out[i - 1].if && out[i].t !== out[i - 1].t) { out[i - 1].t += ` and ${out[i].t.replace(/^./, (c) => c.toLowerCase())}`; out.splice(i, 1); }
  for (const x of out) if (x.if) x.t += x.if;
  for (const x of out) {
    if (x.reads && out.filter((y) => y.reads).length > 1) { if (!read) done.push(tense(`Read ${list(files, 3)}`, state)); read = true; }
    else if (!done.includes(x.t)) done.push(x.t);
  }
  if (!done.length && scene) done.push(tense(scene, state));
  // ...at most four things, what changed something before what only looked: a push is never the "2 more"
  const acts = new Set(out.filter((x) => x.act).map((x) => x.t)), commits = done.some((t) => /^(Committ|Commit|Ran git commit)/.test(t)), all = done.filter((t) => !(commits && /^Stag/.test(t)));
  const keep = new Set([...all.filter((t) => acts.has(t)), ...all.filter((t) => !acts.has(t))].slice(0, MOST));
  return { said: all.filter((t) => keep.has(t)), more: Math.max(0, all.length - MOST) };
}

// its verb as the step stands: past, under way ("Pushing ..."), or still to come ("Push ...")
const VERBS = Object.fromEntries(`Signed/Signing/Sign Printed/Printing/Print Read/Reading/Read Ran/Running/Run Searched/Searching/Search Listed/Listing/List Checked/Checking/Check Compared/Comparing/Compare Staged/Staging/Stage Committed/Committing/Commit Amended/Amending/Amend Pushed/Pushing/Push Force-pushed/Force-pushing/Force-push Tried/Trying/Try Deleted/Deleting/Delete Fetched/Fetching/Fetch Pulled/Pulling/Pull Cloned/Cloning/Clone Created/Creating/Create Put/Putting/Put Switched/Switching/Switch Unstaged/Unstaging/Unstage Reset/Resetting/Reset Moved/Moving/Move Renamed/Renaming/Rename Merged/Merging/Merge Called/Calling/Call Finished/Finishing/Finish Rebased/Rebasing/Rebase Continued/Continuing/Continue Copied/Copying/Copy Undid/Undoing/Undo Brought/Bringing/Bring Dropped/Dropping/Drop Set/Setting/Set Made/Making/Make Removed/Removing/Remove Tagged/Tagging/Tag Changed/Changing/Change Found/Finding/Find Looked/Looking/Look Counted/Counting/Count Applied/Applying/Apply Started/Starting/Start Updated/Updating/Update Opened/Opening/Open Closed/Closing/Close Reopened/Reopening/Reopen Commented/Commenting/Comment Edited/Editing/Edit Reviewed/Reviewing/Review Approved/Approving/Approve Marked/Marking/Mark Stopped/Stopping/Stop Added/Adding/Add Sent/Sending/Send Asked/Asking/Ask Watched/Watching/Watch Downloaded/Downloading/Download Installed/Installing/Install Published/Publishing/Publish Packed/Packing/Pack Unpacked/Unpacking/Unpack Built/Building/Build Formatted/Formatting/Format Fixed/Fixing/Fix Sorted/Sorting/Sort Cleaned/Cleaning/Clean Timed/Timing/Time Prepared/Preparing/Prepare Restarted/Restarting/Restart Upgraded/Upgrading/Upgrade Drew/Drawing/Draw Turned/Turning/Turn Saved/Saving/Save Measured/Measuring/Measure Wrote/Writing/Write Waited/Waiting/Wait Converted/Converting/Convert Deployed/Deploying/Deploy Used/Using/Use Went/Going/Go Clicked/Clicking/Click Typed/Typing/Type Pressed/Pressing/Press Scrolled/Scrolling/Scroll Reloaded/Reloading/Reload Drafted/Drafting/Draft Said/Saying/Say Kept/Keeping/Keep Left/Leaving/Leave Posted/Posting/Post Filled/Filling/Fill Took/Taking/Take Picked/Picking/Pick Proposed/Proposing/Propose Voted/Voting/Vote Uploaded/Uploading/Upload Ticked/Ticking/Tick Unticked/Unticking/Untick Chose/Choosing/Choose Showed/Showing/Show Verified/Verifying/Verify Inspected/Inspecting/Inspect Tested/Testing/Test Confirmed/Confirming/Confirm Got/Getting/Get Viewed/Viewing/View Located/Locating/Locate Identified/Identifying/Identify Examined/Examining/Examine Investigated/Investigating/Investigate Extracted/Extracting/Extract Killed/Killing/Kill Reproduced/Reproducing/Reproduce Generated/Generating/Generate Regenerated/Regenerating/Regenerate Rendered/Rendering/Render Queried/Querying/Query Polled/Polling/Poll Monitored/Monitoring/Monitor Debugged/Debugging/Debug Rebuilt/Rebuilding/Rebuild Reran/Rerunning/Rerun Re-ran/Re-running/Re-run Captured/Capturing/Capture Replaced/Replacing/Replace Dumped/Dumping/Dump Previewed/Previewing/Preview Validated/Validating/Validate Explored/Exploring/Explore Compiled/Compiling/Compile Collected/Collecting/Collect Cleared/Clearing/Clear Synced/Syncing/Sync Loaded/Loading/Load Launched/Launching/Launch Parsed/Parsing/Parse Resolved/Resolving/Resolve Traced/Tracing/Trace Summarized/Summarizing/Summarize Summarised/Summarising/Summarise Executed/Executing/Execute Linted/Linting/Lint Displayed/Displaying/Display Retrieved/Retrieving/Retrieve Configured/Configuring/Configure Profiled/Profiling/Profile Diagnosed/Diagnosing/Diagnose Scanned/Scanning/Scan Analyzed/Analyzing/Analyze Analysed/Analysing/Analyse Computed/Computing/Compute Calculated/Calculating/Calculate Enabled/Enabling/Enable Disabled/Disabling/Disable Imported/Importing/Import Exported/Exporting/Export Triggered/Triggering/Trigger Double-checked/Double-checking/Double-check Determined/Determining/Determine Evaluated/Evaluating/Evaluate Patched/Patching/Patch Refactored/Refactoring/Refactor Restored/Restoring/Restore Reverted/Reverting/Revert Simulated/Simulating/Simulate Saw/Seeing/See Diffed/Diffing/Diff Stashed/Stashing/Stash Probed/Probing/Probe Booted/Booting/Boot Seeded/Seeding/Seed Migrated/Migrating/Migrate Bumped/Bumping/Bump Backed/Backing/Back Thought/Thinking/Think Laid/Laying/Lay Told/Telling/Tell Handed/Handing/Hand Answered/Answering/Answer Tracked/Tracking/Track Assigned/Assigning/Assign Navigated/Navigating/Navigate Reported/Reporting/Report Commented/Commenting/Comment Noted/Noting/Note Benchmarked/Benchmarking/Benchmark Hid/Hiding/Hide Split/Splitting/Split Ended/Ending/End Compacted/Compacting/Compact`.split(" ").map((v) => v.split("/")).map(([was, now, next]) => [was, [now, next]]));
const FORMS = new Map(Object.entries(VERBS).flatMap(([was, [now, next]]) => [was, now, next, /(?:s|sh|ch|x|z|o)$/.test(next) ? `${next}es` : /[^aeiou]y$/.test(next) ? `${next.slice(0, -1)}ies` : `${next}s`].map((f) => [f.toLowerCase(), was])));
const verbOf = (t) => { const m = /^([A-Z][a-z]+(?:-[a-z]+)?)\b/.exec(t), v = m && VERBS[m[1]]; return v ? [m[1], v] : null; };
export const tense = (t, state) => { const [was, v] = (state === "running" || state === "held") && verbOf(t) || []; return was ? v[state === "running" ? 0 : 1] + t.slice(was.length) : t; };
// ...ONE THAT DID NOT WORK SAYS WHAT IT WAS FOR (the owner, 2026-12-29: "Read the check run - failed" read as the check having failed, over a command
// that could not ask): "Tried to check how a GitHub run is going". "" where its words have no verb of ours, or say only that it ran - it did run
export const attempt = (t) => { const [was, v] = verbOf(t) || []; return was && was !== "Ran" ? `Tried to ${v[1].toLowerCase()}${t.slice(was.length)}` : ""; };
// ...THE AGENT'S OWN WORDS, IN THE TENSE OF THE STEP THEY STAND ON (2026-12-29): it writes a call's words before it makes it ("Check CI run status"), and
// they read the same while it ran, once it had and after it failed. Its first verb is turned, and one joined to it ("Run the tests and show the
// failures"); where a word after an "and" could as well be a thing ("the build and test results"), the words stay as it wrote them
const NOUNY = /^(?:build|test|run|list|commit|change|push|release|post|type|time|log|report|format|patch|query|release|view|export|import|display|trace|profile|tag|stash|draft|answer|back|dump|load|start|set|use|trigger|preview|mark|turn|clean|clear|diff|move|move|copy|merge|print|sort|measure|search|update|read|write|scan|poll|map|trace|filter)$/i;
const LEADS_IN = "the|a|an|its|their|all|any|each|every|if|whether|that|how|what|which|it|them|this|these";
export const spoken = (text, state) => {
  const t = String(text || ""), w = /^([A-Za-z]+(?:-[a-z]+)?)\b/.exec(t)?.[1], was = w && FORMS.get(w.toLowerCase());
  if (!was) return t;
  const [now, next] = VERBS[was], put = (past, ing, base) => (state === "running" ? ing : state === "held" ? base : past);
  let sure = true;
  const rest = t.slice(w.length).replace(/((?:,? and(?: then)?|, then|;) )([a-z]+(?:-[a-z]+)?)(?=(\s+\S+)?)/g, (all, join, x, after) => {
    const of = FORMS.get(x), v = of && VERBS[of], held = new RegExp(`^\\s+(?:${LEADS_IN})$`, "i");
    if (!v || x !== v[1].toLowerCase()) { if (after && held.test(after) && !v) sure = false; return all; }
    if (NOUNY.test(x) && after && !held.test(after)) { sure = false; return all; }
    return join + put(of, v[0], v[1]).toLowerCase(); });
  return sure ? put(was, now, next) + rest : t;
};
