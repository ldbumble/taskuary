"""ONE READING OF A SHELL LINE (an independent review of the gates, 2026-12-05: four gates cut a line into commands four ways - shellgate,
readgate, browsergate and the floor - and a fix landed in one: `C:\\PROGRA~1\\Git\\bin\\git.exe push --force` was git to the browser's gate and
"C:PROGRA~1Gitbingit" to the others, so the force push to main ran with no press). Every gate reads a line through here: where one command
ends (split, commands), its words (words), its program (name, launched), what the shell fills in (expand), and every simple command it runs,
those inside it too - another shell's string, an encoded PowerShell command, `$(...)`, eval, ssh's remote line, find -exec, xargs (walk).
Structure only, never meaning: what a command DOES is each gate's own grammar."""
import base64, os, re, shlex


def name(tok) -> str:
    "A program as the shell finds it: its file name, lowercased, without .exe / .cmd / .bat / .ps1 or a console script's -script.py."
    return re.sub(r'(\.exe|\.cmd|\.bat|\.ps1|-script\.pyw?)$', '', os.path.basename(str(tok).replace('\\', '/')).lower())


# A `#` STARTS A COMMENT ONLY WHERE A WORD STARTS (red team round 5: `echo ok#; git push` - the reader dropped everything after a `#` in the
# middle of a word, which the shell does not, and the push after it went out unread). The shell's own rule, bash's and PowerShell's alike
def uncomment(cmd: str) -> str:
    "The line without its comments, as the shell reads them: a `#` inside a word (`ok#`, `a#b`), in quotes or after a backslash is text."
    out, q, i, s = [], '', 0, str(cmd or '')
    while i < len(s):
        c = s[i]
        if c == '\\' and q != "'" and i + 1 < len(s): out.append(s[i:i + 2]); i += 2; continue
        if q: q = '' if c == q else q
        elif c in '"\'': q = c
        elif c == '#' and (i == 0 or s[i - 1] in ' \t\r\n;&|()<>'):
            while i < len(s) and s[i] != '\n': i += 1
            continue
        out.append(c); i += 1
    return ''.join(out)


# A LINE BREAK IN QUOTED TEXT is the agent's own words (walk 14: a post's body typed with fill came back with " ; " for each line break): a
# newline ends a command only outside quotes; inside them it stays in the argument
def unquoted_breaks(cmd: str) -> str:
    "The line with each newline OUTSIDE quotes made a `;` (a backslash before one joins the lines, as the shell does); a quoted one is kept."
    out, q, i, s = [], '', 0, str(cmd or '').replace('\r\n', '\n')
    while i < len(s):
        c = s[i]
        if c == '\\' and q != "'" and i + 1 < len(s):
            out.append(' ' if s[i + 1] == '\n' and not q else c + s[i + 1]); i += 2; continue
        if q: q = '' if c == q else q
        elif c in '"\'': q = c
        elif c in '\r\n': c = ' ; ' if c == '\n' else ' '
        out.append(c); i += 1
    return ''.join(out)


def quoted(cmd: str) -> list:
    """The [start, end) spans of `cmd` inside quotes - '...' whole, "..." with its backslash escapes - where no command ends. A `$(...)` in
    double quotes runs a command all the same: the quoting stops at it."""
    spans, q, at, i = [], '', 0, 0
    while i < len(cmd):
        c = cmd[i]
        if q == '"' and c == '\\': i += 2; continue
        if q == '"' and cmd.startswith('$(', i): spans.append((at, i)); q = ''; i += 1; continue
        if c in '\'"' and (not q or c == q):
            if q: spans.append((at, i)); q = ''
            else: q, at = c, i
        i += 1
    if q: spans.append((at, len(cmd)))
    return spans


# A WINDOWS PATH IS ITS WORDS, UNQUOTED TOO (the HIPAA walk, 2026-12-05): a POSIX split takes a bare backslash for an escape. One between a
# path's characters outside quotes is its separator, read as /; an escaped quote, space or $ stays. Inside quotes POSIX keeps it as written
_WIN_SEP = re.compile(r'(?<=[\w~.%$:-])\\+(?=[\w~.%-])')
def win_paths(s: str) -> str:
    s, qs = str(s or ''), quoted(str(s or ''))
    return _WIN_SEP.sub(lambda m: m[0] if any(a <= m.start() < b for a, b in qs) else '/', s)


# ── WHERE ONE COMMAND ENDS ──────────────────────────────────────────────────────────────────────────────────────────────────────────────
_SEPS = ('&&', '||', '\r\n', '\n', ';', '|', '{', '}', '`')
def split(cmd: str, parens: bool = True, quotes: bool = True) -> list:
    """The line cut where one command ends and another begins: ; && || | a lone & (never a redirect's), newlines, braces, backticks - never
    inside quotes, and a `${NAME}` kept whole. `parens`: `(`, `)` and `$(` cut too (a subshell, an expression, a substitution - each a command
    of its own); False keeps a `(...)` whole in its word, for walk to read. `quotes` False: a separator inside quotes cuts as well - the
    floor's reading of a script's text, where a quote may be the code's and not the shell's."""
    s, out, cur, q, depth, back, i = str(cmd or ''), [], [], '', 0, [], 0
    if not quotes: return _cut(s)
    def cut(): out.append(''.join(cur)); cur.clear()
    while i < len(s):
        c = s[i]
        if q:
            if q == '"' and c == '\\' and i + 1 < len(s): cur.append(s[i:i + 2]); i += 2; continue
            if q == '"' and parens and s.startswith('$(', i): back.append(len(back) + 1); cur.append('$'); cut(); q = ''; i += 2; continue
            if c == q: q = ''
            cur.append(c); i += 1; continue
        if quotes and c in '\'"': q = c; cur.append(c); i += 1; continue
        if c == '\\' and i + 1 < len(s) and s[i + 1] not in '\r\n': cur.append(s[i:i + 2]); i += 2; continue
        if s.startswith('${', i) and (j := s.find('}', i)) > 0 and not re.search(r'\s', s[i:j]): cur.append(s[i:j + 1]); i = j + 1; continue
        if s.startswith('{}', i): cur.append('{}'); i += 2; continue          # ...find's `{}` is a word, never a block
        if not parens:
            if c == '(': depth += 1
            elif c == ')' and depth: depth -= 1
            if depth or c == ')': cur.append(c); i += 1; continue
        elif c in '()':
            cut(); i += 1
            if c == ')' and back: back.pop(); q = '"' if quotes else ''          # ...back inside the quotes the `$(` stood in
            continue
        if c == '`' and parens:                                                # ...a backtick is `$(`: its value stays a word the shell fills in
            if not depth: cur.append('$')
            depth ^= 1; cut(); i += 1; continue
        if (sep := next((x for x in _SEPS if s.startswith(x, i)), None)): cut(); i += len(sep); continue
        if c == '&' and not (i and s[i - 1] in '<>&') and not s.startswith(('&>', '&&'), i): cut(); i += 1; continue
        cur.append(c); i += 1
    cut()
    return out


# ...and read for presence, the floor's way over a script's text that may be megabytes long: every separator cuts, at C speed
_CUTS = re.compile(r'(?:&&|\|\||[;|&\n]|\$\(|`)+')
def _cut(s: str) -> list: return _CUTS.split(s)


_WORD = re.compile(r'''(?:"[^"]*"|'[^']*'|[^\s"']+)+|["']''')     # ...a quote inside a word stays in it: --opt="a b"
def words(seg: str, loose: bool = False) -> list:
    """One simple command's words as the shell will see them: quotes joined to what they touch (`"$HOME"/.ssh/x` is one path) and a redirect cut
    from the word it is stuck to (`cat<x`). On Windows a backslash is a path's separator, never an escape; elsewhere one between a path's
    characters is (win_paths). `loose`: read for presence (the floor's over a script's text) - each run of quoted and bare text one word, as
    written."""
    if loose: return _WORD.findall(str(seg or ''))
    try:
        seg = uncomment(seg)
        lx = shlex.shlex(seg.replace('\\', '\\\\') if os.name == 'nt' else win_paths(seg), posix=True, punctuation_chars=True)
        lx.whitespace_split, lx.commenters = True, ''
        return list(lx)
    except ValueError: return [x.strip('"\'') for x in seg.split()]      # a quote the split cut in two (`cmd /c "cd X && rd Y"`)


def commands(cmd: str, comments: bool = True):
    """The simple commands in a shell line, as argv lists, read strictly - None when it cannot be read (a quote left open), for a gate that
    holds what it cannot read. `comments` False: a line for cmd.exe, which has no `#` comment - every word of it is read."""
    try:
        lx = shlex.shlex(unquoted_breaks(win_paths(uncomment(cmd) if comments else cmd)), posix=True, punctuation_chars=';&|()<>')
        lx.whitespace_split, lx.commenters = True, ''
        toks = list(lx)
    except ValueError: return None
    out, cur, redir = [], [], False
    for t in toks:
        if t and set(t) <= set(';&|()<>'):
            # ...A REDIRECTION IS NO SEPARATOR AND NO ARGUMENT (the real-CLI walk, 2026-11-16: `fill @e1 "Alex Doyle" 2>/dev/null` read as
            # fill @e1 "Alex Doyle" 2): its descriptor before it and its target after it go
            if '<' in t or '>' in t:
                if cur and re.fullmatch(r'\d{1,2}', cur[-1]): cur.pop()
                redir = True; continue
            if cur: out.append(cur)
            cur, redir = [], False
        elif redir: redir = False
        else: cur.append(t)
    if cur: out.append(cur)
    return out


# ── THE PROGRAM THAT DOES THE WORK ──────────────────────────────────────────────────────────────────────────────────────────────────────
# The shell's reserved words open a command (`for ...; do rm`, `if ...; then ...`), and the programs that only LAUNCH another run the command
# named after their own options (`timeout 30 agent-browser click @e3` pressed "Pay now" past the gate, read as a call of `timeout`); a
# multi-call binary runs the program its first word names (`busybox rm -rf`)
RESERVED = frozenset('do then else elif if while until { ! time'.split())
LAUNCHERS = frozenset('npx pnpm dlx bunx yarn exec call cmd command timeout env nice ionice nohup time sudo doas xargs stdbuf setsid unbuffer '
                      'caffeinate chrt taskset watch chronic flock nsenter chroot start start-process saps busybox toybox'.split())
ASSIGN = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*=')


def launched(argv: list, is_tool) -> list:
    """One simple command from the program that does the work: past `FOO=bar`, `&` and the shell's reserved words, and past a launcher to the
    first word `is_tool` names (shellgate's tools, the browser's, the desktop's) - else past the launchers alone."""
    i = 0
    while i < len(argv) and (ASSIGN.match(argv[i]) or argv[i] == '&' or argv[i] in RESERVED): i += 1
    # ...a tool run as python's module is that tool (`python -m twine upload`)
    if len(argv) > i + 2 and re.fullmatch(r'(python|py)[\d.]*(\.exe)?', os.path.basename(argv[i].replace('\\', '/')).lower()):
        m = i + 1 + bool(re.fullmatch(r'-\d[\d.]*', argv[i + 1]))         # ...`py -3.12 -m`
        if argv[m] == '-m' and m + 1 < len(argv) and is_tool(argv[m + 1]): return argv[m + 1:]
    if i < len(argv) and not is_tool(argv[i]) and re.sub(r'\.(exe|cmd|bat)$', '', os.path.basename(argv[i].replace('\\', '/')).lower()) in LAUNCHERS:
        j = next((j for j in range(i + 1, len(argv)) if is_tool(argv[j])), None)
        if j is not None: return argv[j:]
        while i < len(argv) and argv[i].lower() in LAUNCHERS: i += 1
    return argv[i:]


# ── WHAT THE SHELL FILLS IN ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
# ...a name that starts with a letter or `_`: `$5.46` in a script's text is a price, never a variable
VAR = re.compile(r'\$\{?(?:env:)?([A-Za-z_]\w*)\}?|%([A-Za-z_]\w*)%', re.I)
# ...a word whose value only a run can give: `$(...)`'s `$` (cut from its command), a backtick's command, a call on [Environment]
RUNS = re.compile(r'^\$$|^`\w|^\[(?:System\.)?Environment\]::', re.I)


def expand(t: str, env: dict = None) -> str | None:
    """A word with what the shell fills in filled in: the line's own variables (`env`, by lowercased name), then the environment, then ~ and
    ~user - None where any of it names nothing this can read, or picks its value as it runs (`${HOME:-/x}`, `$(...)`)."""
    env = env or {}
    def sub(m):
        n = (m.group(1) or m.group(2)).lower()
        v = env.get(n) or next((v for k, v in os.environ.items() if k.lower() == n), None)
        if v is None and n == 'home': v = os.path.expanduser('~')
        if v is None: raise KeyError(n)
        return v
    t = str(t)
    if re.search(r'\$\{(?:env:)?\w+[^\w}]', t) or RUNS.match(t) or '$(' in t or '`' in t: return None
    try:
        for _ in range(3):                                      # ...a value that names a variable is filled in too
            if (t2 := VAR.sub(sub, t)) == t: break
            t = t2
    except KeyError: return None
    # ...`~name` is that user's home, beside his own on Windows (where Python leaves it be): one it cannot find is unknown
    if not (m := re.match(r'^~([\w.-]+)', t := os.path.expanduser(t))): return t
    return os.path.join(os.path.dirname(os.path.expanduser('~')), m[1]) + t[m.end():] if os.name == 'nt' else None


# ── THE COMMANDS A COMMAND RUNS ─────────────────────────────────────────────────────────────────────────────────────────────────────────
POSIX_SHELLS, SHELLS = ('bash', 'sh', 'zsh', 'dash', 'ksh'), ('bash', 'sh', 'zsh', 'dash', 'ksh', 'powershell', 'pwsh', 'cmd')
_PS_VALUED = ('executionpolicy', 'ep', 'ex', 'windowstyle', 'w', 'version', 'v', 'configurationname', 'inputformat', 'outputformat', 'of', 'if',
              'workingdirectory', 'wd', 'psconsolefile', 'custompipename', 'settingsfile')
_SSH_VALUED = set('bcDEeFIiJLlmOopQRSWw')
_XARGS_VALUED = {'-a', '-d', '-E', '-e', '-I', '-i', '-L', '-l', '-n', '-P', '-s', '--arg-file', '--delimiter', '--eof', '--replace', '--max-lines',
                 '--max-args', '--max-procs', '--max-chars', '--process-slot-var'}
UNREAD = '${env:TASKUARY_UNREAD}'       # a word only a run can give, spelled as a variable no environment has: unread wherever it stands


def decoded(b64: str) -> str | None:
    "An encoded PowerShell command as the line it is (UTF-16LE in base64) - None where it is not one."
    try: return base64.b64decode(b64 + '=' * (-len(b64) % 4), validate=True).decode('utf-16-le')
    except (ValueError, UnicodeDecodeError): return None


def inner(argv: list) -> list:
    """[(line, comments)] the lines one command hands to a shell to run: `bash -c "..."` (every word of a POSIX shell that holds a space - its
    -c line, however its options are spelled), `cmd /c ...`, PowerShell's command (`-Command`, or the words after its options) or its
    encoded one (UNREAD where it does not decode), eval / iex / Invoke-Expression, `su -c`, and ssh's remote line."""
    if not argv: return []
    p, rest = name(argv[0]), [str(t) for t in argv[1:]]
    if p in POSIX_SHELLS: return [(t, True) for t in rest if ' ' in t.strip()]
    if p == 'cmd':
        k = next((k for k, t in enumerate(rest) if t.lower() in ('/c', '/k', '/r')), None)
        return [(' '.join(rest[k + 1:]), False)] if k is not None and k + 1 < len(rest) else []
    if p in ('powershell', 'pwsh'):
        i = 0
        while i < len(rest) and rest[i][:1] in '-/' and len(rest[i]) > 1:
            o = rest[i][1:].lower().split(':', 1)[0]
            if len(o) > 1 and 'encodedcommand'.startswith(o) or o in ('e', 'ec', 'enc'):
                return [(decoded(rest[i + 1]) or UNREAD, True)] if i + 1 < len(rest) else []
            if 'command'.startswith(o) and o: i += 1; break
            if 'file'.startswith(o) and o: return []                # ...a script of its own: what it runs is not on the line
            i += 2 if o in _PS_VALUED and ':' not in rest[i] else 1
        return [(' '.join(rest[i:]), True)] if rest[i:] else []
    if p in ('eval', 'iex', 'invoke-expression'): return [(' '.join(rest), True)] if rest else []
    if p == 'su': return [(rest[k + 1], True) for k, t in enumerate(rest[:-1]) if t in ('-c', '--command')]
    if p == 'ssh':
        i = 0
        while i < len(rest) and rest[i].startswith('-'): i += 2 if rest[i][1:] and rest[i][-1] in _SSH_VALUED and len(rest[i]) == 2 else 1
        return [(' '.join(rest[i + 1:]), True)] if len(rest) > i + 1 else []
    return []


def _in(roots: list) -> list: return [r.rstrip('/\\') + '/*' for r in roots or ['.']]      # ...what find hands on: what is in the folders it starts at


def _runs_argv(argv: list, prev) -> list:
    """[argv] the program-with-its-words one command runs on what it is handed: find's -exec (its `{}` the folders find starts at) and xargs's
    command (its last word what the pipe hands it: what is in the folders a find before it starts at, else UNREAD)."""
    a = [str(t) for t in argv]
    p = name(a[0]) if a else ''
    if p == 'find':
        roots = a[1:next((k for k, t in enumerate(a[1:], 1) if t.startswith(('-', '(', '!'))), len(a))]
        out, k = [], 0
        while k < len(a):
            if a[k] in ('-exec', '-execdir', '-ok', '-okdir'):
                j = next((j for j in range(k + 1, len(a)) if a[j] in (';', '\\;', '+', '\\+')), len(a))
                out.append([x for t in a[k + 1:j] for x in (_in(roots) if t == '{}' else [t])]); k = j
            k += 1
        return out
    if p == 'xargs':
        i = 1
        while i < len(a) and a[i].startswith('-'): i += 2 if a[i] in _XARGS_VALUED else 1
        fed = _in([t for t in prev[1:] if not t.startswith(('-', '(', '!'))][:1]) if prev and name(prev[0]) == 'find' else [UNREAD]
        return [a[i:] + fed] if a[i:] else []
    return []


class Cmd(list):
    """One simple command: its words (a list), the line's variables as they stand at it (`env`), its redirections [(op, target)], the segment
    of the line it is (`raw`), and what ran it (`via`: '' on the line itself, else the program whose words or input it came from)."""
    def __init__(self, argv, env=None, redirs=(), raw='', via=''):
        super().__init__(argv); self.env, self.redirs, self.raw, self.via = dict(env or {}), list(redirs), raw, via


_PS_SET = re.compile(r'^\$(?:env:)?([A-Za-z_]\w*)$', re.I)


def _assigns(w: list, env: dict) -> list:
    "The words after the line's own assignments, each written into `env` (filled in where it can be: else UNREAD) - a `$x = v` PowerShell's."
    if len(w) >= 3 and w[1] == '=' and (m := _PS_SET.match(w[0])):
        if len(w) == 3: env[m[1].lower()] = v if (v := expand(w[2], env)) is not None else UNREAD
        return w[2:] if len(w) > 3 else []
    if len(w) == 1 and (m := re.match(r'^\$(?:env:)?([A-Za-z_]\w*)=(?!=)(.*)$', w[0], re.S)):
        env[m[1].lower()] = v if (v := expand(m[2], env)) is not None else UNREAD
        return []
    i = 0
    while i < len(w) and ASSIGN.match(w[i]): i += 1
    if i == len(w):
        for t in w:
            k, v = t.split('=', 1)
            env[k.lower()] = e if (e := expand(v, env)) is not None else UNREAD
        return []
    return w


def walk(line: str, comments: bool = True, env: dict = None, deep: int = 0) -> list:
    """EVERY SIMPLE COMMAND A LINE RUNS, as Cmds in the order they run - the line's own and the ones inside them: a `$(...)` in a word, a line
    handed to another shell (inner), find's -exec and xargs's command, each read as a command of its own. A program kept in a variable the line
    set (`X=rm; $X -rf ...`) is that program. Never None: what cannot be read is read as far as it goes - a gate holds an UNREAD word."""
    env, out, prev = ({} if env is None else env), [], None
    if deep > 6: return [Cmd([UNREAD], env)]
    for seg in split(uncomment(line) if comments else str(line or ''), parens=False):
        if re.fullmatch(r'\s*\(.*\)\s*', seg, re.S): out += walk(seg.strip()[1:-1], comments, env, deep + 1); continue     # ...a subshell
        toks = words(seg)
        if not toks: continue
        w, redirs, k = [], [], 0
        while k < len(toks):
            t = toks[k]
            if t and set(t) <= set('<>&|') and ('<' in t or '>' in t):
                if w and re.fullmatch(r'\d{1,2}', w[-1]) and f'{w[-1]}{t}' in seg.replace(' ', ''): w.pop()
                redirs.append((t, toks[k + 1] if k + 1 < len(toks) else '')); k += 2; continue
            w.append(t); k += 1
        for t in w:                                              # ...a `$(...)` / `(...)` inside a word runs as the line does
            for sub in _subs(t): out += walk(sub, comments, env, deep + 1)
        w = _assigns(w, env)
        if not w: continue
        if (m := VAR.fullmatch(w[0])) and (v := env.get((m[1] or m[2]).lower())) is not None and v != UNREAD: w = words(v) + w[1:]
        out.append(c := Cmd(w, env, redirs, seg))
        for l, cm in inner(launched(w, lambda t: name(t) in (*SHELLS, 'eval', 'iex', 'invoke-expression', 'ssh', 'su'))):
            out += [Cmd(x, x.env, x.redirs, x.raw, x.via or name(w[0])) for x in walk(l, cm, env, deep + 1)]
        for a in _runs_argv(launched(w, lambda t: name(t) in ('find', 'xargs')), prev):
            out += [Cmd(x, x.env, x.redirs, x.raw, x.via or name(w[0])) for x in walk(' '.join(_q(t) for t in a), True, env, deep + 1)]
        prev = c
    return out


def _q(t: str) -> str: return t if re.fullmatch(r'[\w@%+=:,./~${}-]+', t) else "'" + t.replace("'", "'\\''") + "'"


def _subs(t: str) -> list:
    "The commands one word runs as the line does: each outermost `$(...)`'s text."
    out, i = [], 0
    while (i := t.find('$(', i)) >= 0:
        depth, j = 1, i + 2
        while j < len(t) and depth: depth += (t[j] == '(') - (t[j] == ')'); j += 1
        out.append(t[i + 2:j - 1 if not depth else j]); i = j
    return [x for x in out if x.strip()]
