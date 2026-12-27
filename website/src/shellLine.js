// A SHELL LINE, TAKEN APART - its commands, their words, the shell it was handed to. Structure only (quotes, operators, a heredoc's body): what a
// command did in words is commandWords.js, and a step's row agentSteps.js.
export const prog = (w) => String(w || "").split(/[\\/]/).pop().toLowerCase().replace(/\.(exe|cmd|bat|ps1)$/, "");
// ── a shell command, read the way a person skims it ─────────────────────────────────────────────
// Split at the operators outside quotes; a segment after a pipe only filters what came before it.
// ...and a heredoc's body is the file being written, not commands: its lines read as "and 3 more" steps, its quotes broke the split
export const HEREDOC = /<<-?[ \t]*(['"]?)(\w+)\1([^\n]*)\n[\s\S]*?\n[ \t]*\2[ \t]*(?=\n|$)/g;
// ...and a PowerShell here-string (@'...'@ | python -) is the script piped on, never its lines as commands ("Ran from", "Ran import")
export const HERESTRING = /@(['"])\r?\n[\s\S]*?\r?\n\1@/g, FED = "__script__";
const FUNCTION = /^(?:function\s+[\w:-]+(?:\s*\(\s*\))?|[\w:-]+\s*\(\s*\))$/i;
export const segments = (cmd, { skipFunctions = false } = {}) => {
  const out = []; let cur = "", q = null, piped = false, depth = 0, opener = "", closer = "";
  // ...`next`: what stands after it - "&&", "||", "|", a block's brace, or ";" (a new line and the end of it too)
  const push = (nextPiped, next = ";") => {
    if (cur.trim()) out.push({ text: cur.trim(), piped, next });
    cur = ""; piped = nextPiped;
  };
  const s = String(cmd || "").replace(HEREDOC, `$3 ${FED}`).replace(HERESTRING, FED);
  for (let i = 0; i < s.length; i += 1) {
    const c = s[i];
    if (q) { if (c === q) q = null; else if (c === "\\" && q === '"') { if (!depth) cur += c + (s[i + 1] || ""); i += 1; continue; } if (!depth) cur += c; continue; }
    if (c === '"' || c === "'") { q = c; if (!depth) cur += c; continue; }
    if (depth) {
      if (c === "\\" || c === "`") i += 1;
      else if (c === "#" && /[\s;|&]/.test(s[i - 1] || "")) { while (i + 1 < s.length && s[i + 1] !== "\n") i += 1; }
      else if (c === opener) depth += 1;
      else if (c === closer) depth -= 1;
      continue;
    }
    if (skipFunctions && (c === "{" || c === "(")) {
      const header = cur.trim(), previous = out.at(-1);
      const declaration = header || (previous?.next === ";" ? previous.text : "");
      if (FUNCTION.test(declaration) && (c === "{" || declaration.endsWith(")"))) {
        if (!header) out.pop();
        cur = ""; piped = false; depth = 1; opener = c; closer = c === "{" ? "}" : ")";
        continue;
      }
    }
    if (c === "\\" && s[i + 1] === "\n") { i += 1; continue; }
    if ((c === "&" || c === "|") && s[i + 1] === c) { push(false, c + c); i += 1; continue; }
    if (c === ";" || c === "\n") { push(false); continue; }
    if (c === "|") { push(true, "|"); continue; }
    // ...and a block's braces (`foreach (...) { agent-browser tab $t }`, `if (...) { ... }`): the commands inside are steps of
    // their own, the line opening it none (design round 5, 2026-11-19: "Ran foreach (2 times)", "Running function Inspect-VendorForm") - never a
    // `${var}` or a `{}` an argument carries
    if (c === "{" && /^\s?$/.test(s[i + 1] || "") && /^[\s)]?$/.test(s[i - 1] || "")) { push(false, "{"); continue; }
    if (c === "}" && /^[\s;]?$/.test(s[i - 1] || "") && /^[\s;)]?$/.test(s[i + 1] || "")) { push(false); continue; }
    // `2>&1`, `>&2`, `&>`: a redirect, not a command running in the background - its `1` read as a step of its own ("and 1 more")
    if (c === "&" && (s[i - 1] === ">" || s[i + 1] === ">")) { cur += c; continue; }
    if (c === "&") { push(false); continue; }
    cur += c;
  }
  push(false);
  return out;
};
export const words = (seg) => {
  const out = []; let cur = "", q = null, has = false;
  for (let i = 0; i < seg.length; i += 1) {
    const c = seg[i];
    if (q) { if (c === q) q = null; else cur += c; continue; }
    if (c === '"' || c === "'") { q = c; has = true; continue; }
    if (/\s/.test(c)) { if (cur || has) out.push(cur); cur = ""; has = false; continue; }
    cur += c;
  }
  if (cur || has) out.push(cur);
  return out;
};
export const SHELLS = new Set(["bash", "sh", "zsh", "dash", "powershell", "pwsh", "cmd"]);
export const QUIET = new Set(["cd", "pushd", "popd", "export", "set", "echo", "printf", "true", "false", "sleep", "mkdir", "for", "while",
  "if", "fi", "done", "local", "source", ".", "test", "[", "read", "rm", "cp", "mv", "touch", "trap", "unset", "clear", "write-host",
  // ...and PowerShell's own words around a command, and its echo
  "foreach", "elseif", "switch", "try", "catch", "finally", "param", "return", "write-output"]);
export const READERS = new Set(["cat", "type", "head", "tail", "sed", "less", "more", "get-content", "gc", "nl", "bat", "awk"]);
export const GREPS = new Set(["rg", "grep", "egrep", "fgrep", "findstr", "ag", "ack", "select-string", "sls"]);
export const LISTS = new Set(["ls", "dir", "find", "tree", "get-childitem", "gci", "fd"]);
export const FETCH = new Set(["curl", "wget", "iwr", "invoke-webrequest", "irm", "invoke-restmethod", "http", "https"]);
export const SNIPPET = { python: "Python", python3: "Python", py: "Python", node: "Node", deno: "Deno", ruby: "Ruby", perl: "Perl" };
export const LEAD = new Set(["do", "then", "else", "time", "sudo", "env", "!", "{", "(", "exec", "nohup", "xargs"]);
export const unq = (t) => (/^"[\s\S]*"$/.test(t) ? t.slice(1, -1).replace(/\\"/g, '"') : /^'[\s\S]*'$/.test(t) ? t.slice(1, -1) : t);
// ...the shell it was handed to is no part of it: Codex's `powershell.exe -Command "..."`, `bash -lc '...'`, `cmd /c ...`, as a string or an array
export const unwrap = (cmd) => {
  const xs = Array.isArray(cmd) ? cmd.map(String) : null, at = xs ? xs.findIndex((a) => /^(-l?c|-command|\/c)$/i.test(a)) : -1;
  if (xs && at > 0 && SHELLS.has(prog(xs[0]))) return { text: xs.slice(at + 1).join(" "), shell: prog(xs[0]) };
  const s = xs ? xs.join(" ") : String(cmd || "");
  const m = /^\s*("[^"]+"|'[^']+'|\S+)(?:\s+-(?!l?c\b|command\b)\w+)*\s+(-l?c|-command|\/c)\s+([\s\S]+)$/i.exec(s), sh = m && prog(unq(m[1]));
  return m && SHELLS.has(sh) ? { text: unq(m[3].trim()), shell: sh } : { text: s, shell: "" };
};
