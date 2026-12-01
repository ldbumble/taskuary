"""A COMMAND LET OUT OF CODEX'S SANDBOX REACHES ONLY HIS OWN SITES (the owner, 2026-11-29: "yes do it" - step 1 of the egress plan).

Codex, and the AI card that runs on it (clis.ADAPTERS mode 'workspace-write'), run an agent's commands in Codex's own sandbox: measured on
his Windows laptop (Codex 0.170) it blocks every socket - curl, a raw IP, Python, PowerShell, DNS. What it blocks, Codex asks to run outside
it (session/request_permission -> gate.tool_call), and the shell's grammar let a "read" out with the whole network behind it: the wall was
only as strong as the blocklist red-team rounds 6 and 7 kept walking past (data riding in a GET's address).

Now such a command goes out only where EVERY host it reaches is on the allowlist (allowed): the addresses his connected cards name, the AI
card's gateway as its connection names it, the package registries, and Taskuary's own loopback. A host off it - or one the command does not
let the gate read: a variable, a script, an interpreter, a program not known here - is one held step on the shell_act card's road
(shellgate.check); his press runs that exact command. The grammar's own holds (a send, a push, a delete) stay on top of it.

What an ask says (codex-acp 2.5.0, CommandReporter.permission): its command and folder; `url` where Codex's managed network asks for one
host; `additionalPermissions` where the model asked for named permissions. A plain escalation never says whether it is for the network or
for a folder, so the command's own grammar does: one that reaches no host (`git commit`, a file written to his Desktop) runs as before, and
an ask for folders alone (additionalPermissions without the network) keeps the sandbox's network wall and is not read here.

Not read, said plainly: what a program let through does on its own - a registry package's install scripts, a git hook or filter, a path a
PowerShell line builds out of characters as it runs.
"""
import contextvars, json, os, re, shlex
from pathlib import Path

REGISTRIES = frozenset('pypi.org files.pythonhosted.org registry.npmjs.org registry.yarnpkg.com github.com codeload.github.com '
                       'objects.githubusercontent.com'.split())
PYPI, NPM, GITHUB = frozenset({'pypi.org', 'files.pythonhosted.org'}), frozenset({'registry.npmjs.org'}), frozenset({'github.com', 'codeload.github.com'})
WALLED = 'workspace-write'          # the adapter mode whose commands run in an OS sandbox with no network (clis.ADAPTERS)


# ── THE ALLOWLIST: one function says it ─────────────────────────────────────────────────────────────────────────────────────────
_URLS = re.compile(r'\b[a-z][\w+.-]*://(?:[^@/\s"\'<>]*@)?(\[[^\]\s]+\]|[^/:\s"\'<>?#]+)', re.I)
_HOSTKEY = re.compile(r'(^|_)(host|hostname|server|domain|site|endpoint|url|instance|base)$', re.I)
_DNS = re.compile(r'^(?:[a-z0-9-]+\.)+[a-z]{2,}$', re.I)
_SERVERKEY = re.compile(r'(^|_)(host|hostname|server|instance)$', re.I)
_ODBC = re.compile(r'(?i)(?:^|;)\s*(?:server|host|data source|address|addr)\s*=\s*([^;]+)')


def loop(h: str) -> bool: return h in ('localhost', '::1') or bool(re.fullmatch(r'127\.\d+\.\d+\.\d+', h))
def _h(h: str) -> str: return str(h or '').strip('[]').rstrip('.').lower()


def card_hosts(c: dict, card: dict = None) -> set:
    """The hosts one connection reaches, by what Taskuary already holds of it: every address in its config (the AI card's gateway is its
    base_url), a host-like field's value, its catalogue card's MCP server and sites, and a code host's own host (shellgate.card_host)."""
    from . import llm, shellgate, vault
    try: cfg = json.loads(c.get('ConfigJson') or '{}')
    except (TypeError, ValueError): cfg = {}
    out = set()
    def walk(k, v):
        if isinstance(v, dict): [walk(a, b) for a, b in v.items()]
        elif isinstance(v, list): [walk(k, b) for b in v]
        elif isinstance(v, str) and not vault.sealed(v):
            out.update(_h(m) for m in _URLS.findall(v))
            if _HOSTKEY.search(str(k)) and _DNS.match(v.strip()): out.add(_h(v.strip()))
            # ...and a database card's server as its client names it: a bare `SQLPROD01`, `tcp:db1,1433`, or an ODBC string's SERVER=
            if _SERVERKEY.search(str(k)) and re.fullmatch(r'[a-z0-9][\w.-]*', h := server(v)): out.add(h)
            out.update(h for m in _ODBC.findall(v) if (h := server(m)))
    walk('', cfg if isinstance(cfg, dict) else {})
    t = c.get('Type') or ''
    if t == 'hipaa_ai':
        try: out.update(_h(m) for m in _URLS.findall(llm.gateway_base(cfg if isinstance(cfg, dict) else {})))
        except ValueError: pass
    if t in ('github', 'gitlab'): h = shellgate.card_host(c); out |= {h, f'api.{h}'}
    card = card or {}
    out.update(_h(m) for m in _URLS.findall(str((card.get('mcp') or {}).get('url') or '')))
    out.update(_h(x) for x in card.get('hosts') or [])
    return {h for h in out if h}


def allowed(store) -> frozenset:
    """THE ALLOWLIST: his active connections' hosts (card_hosts) and the package registries, never typed by hand. Kept on the store until a
    connection is written (change_gen's count): one statement a call, and only for a command that reaches a host off REGISTRIES."""
    if store is None: return REGISTRIES
    try: gen = (store._one("SELECT Gen FROM change_gen WHERE Tbl='connector'") or {}).get('Gen')
    except Exception: gen = None
    got = getattr(store, '_egress', None)
    if got and gen is not None and got[0] == gen: return got[1]
    from . import connectorcatalog
    cards = {c['type']: c for c in connectorcatalog.cards()}
    out = frozenset(REGISTRIES | {h for c in store.list_connectors() or [] if c.get('Active') for h in card_hosts(c, cards.get(c.get('Type')))})
    store._egress = (gen, out)
    return out


# ── WHICH HOSTS A COMMAND REACHES, by each program's own grammar ────────────────────────────────────────────────────────────────
class Blind(Exception):
    """A part of the line whose hosts the gate cannot read - `args[0]`: what it is, in the owner's words; `net`: it is a network client's (an
    HTTP client, git, a package manager, a socket, a proxy setting), `prog` that client's name. Any other is a program the sandbox's own wall
    keeps off the network."""
    def __init__(self, what: str = '', net: bool = False, prog: str = ''): super().__init__(what); self.net, self.prog = net, prog


def host_of(u: str) -> str:
    "The host an address names (its scheme optional, as curl takes it) - Blind when the line fills it in as it runs."
    u = _uq(str(u or '')).strip()
    m = re.match(r'^(?:[a-z][\w+.-]*://)?(?:[^@/\s]*@)?(\[[^\]]*\]|[^:/?#\s;,]*)', u, re.I)
    h = _h(m[1] if m else '')
    if not h or re.search(r'[$`%{}()\\*<>|]', h): raise Blind('an address it builds as it runs')
    return h


def _uq(t: str) -> str: return t[1:-1] if len(t) > 1 and t[0] in '"\'' and t[-1] == t[0] else t
def _name(t: str) -> str:
    from .shellgate import _name
    return re.sub(r'(?<=.)@[^/\\]*$', '', _name(_uq(t)))


_SHELLS = {'bash': ('-c', '-lc'), 'sh': ('-c',), 'zsh': ('-c', '-lc'), 'dash': ('-c',), 'cmd': ('/c', '/k'),
           'powershell': ('-command', '-c'), 'pwsh': ('-command', '-c')}
_HTTP = frozenset({'curl', 'wget', 'invoke-webrequest', 'iwr', 'invoke-restmethod', 'irm', 'http', 'https', 'xh', 'xhs'})
_OWN = frozenset({'taskuary', 'agent-browser', 'agent-desktop'})           # Taskuary's own: its loopback, and the gated browser and desktop
_TOOLS = frozenset({'git', 'gh', 'pip', 'pip3', 'python', 'python3', 'py', 'uv', 'npm', 'pnpm', 'yarn'})
_GIT_LOCAL = frozenset('status add commit diff log show branch checkout switch restore reset rev-parse merge rebase stash tag config worktree '
                       'init mv rm clean cherry-pick revert apply blame grep ls-files ls-tree describe notes reflog shortlog cat-file hash-object '
                       'update-index write-tree read-tree symbolic-ref for-each-ref rev-list merge-base name-rev show-ref format-patch gc fsck '
                       'prune count-objects check-ignore check-attr version help var diff-tree diff-index diff-files mktree commit-tree '
                       'update-ref range-diff whatchanged am'.split())
_GH = frozenset('auth cache co config gist gpg-key issue label org pr project release repo ruleset run search secret ssh-key status variable '
                'workflow api completion help version'.split())
# the programs and cmdlets that reach no host of their own - any other is read as reaching what the gate cannot see
_LOCAL = frozenset('''echo printf cat head tail less more ls dir pwd cd chdir pushd popd mkdir rmdir rm cp mv ln touch chmod chown stat file find grep
 egrep fgrep rg sed sort uniq wc cut tr tee basename dirname realpath readlink date sleep true false test [ [[ which type export unset set read
 seq tar gzip gunzip zip unzip 7z jq sha1sum sha256sum md5sum base64 xxd od hexdump clear exit return break continue local declare typeset readonly
 shift wait umask du df nproc mktemp iconv dos2unix unix2dos fold column nl paste join split rev tac whoami hostname uname id ps pgrep kill tasklist
 taskkill where attrib findstr copy xcopy robocopy move ren rename del erase md rd cls ver icacls mklink fc tree diff cmp comm truncate fmt shuf
 get-childitem gci get-content gc set-content sc add-content ac out-file clear-content new-item ni remove-item ri copy-item cpi move-item mi
 rename-item rni get-item gi set-item si get-itemproperty gp set-itemproperty sp new-itemproperty remove-itemproperty clear-item test-path
 resolve-path rvpa join-path split-path convert-path get-location gl set-location sl push-location pop-location select-string sls select-object
 select where-object ? foreach-object foreach % sort-object group-object group measure-object measure compare-object compare tee-object
 format-table ft format-list fl format-wide fw format-custom out-string out-null out-host oh write-output write write-host write-error
 write-warning write-verbose write-information write-debug write-progress convertto-json convertfrom-json convertto-csv convertfrom-csv
 convertto-html convertto-xml import-csv export-csv import-clixml export-clixml get-date get-random start-sleep get-process gps get-service gsv
 get-filehash get-acl set-acl compress-archive expand-archive get-member gm new-temporaryfile get-variable gv set-variable sv new-variable nv
 remove-variable rv clear-variable clv get-culture get-unique get-executionpolicy unblock-file get-psdrive get-clipboard set-clipboard test-json
 get-error wait-process stop-process spps out-default select-xml get-uptime get-timezone new-timespan join-string get-itempropertyvalue gpv
 new-guid format-hex'''.split())
_WORDS = frozenset('if elseif else elif then fi for in while until do done case esac try catch finally switch param begin process end throw '
                   'trap not ! default function filter'.split())
_REMOTE_OPT = re.compile(r'^-(computername|cn|session|cimsession|pssession|tosession|fromsession)(:.*)?$', re.I)
_RUNS_OPT = re.compile(r'^--?[\w-]*(command|exec|program)', re.I)
# the .NET types a PowerShell line may call or make with no way to the network; any other [Type]::, New-Object or cast-built object is unread
_SAFE_TYPES = frozenset('''io.file io.path io.directory io.fileinfo io.directoryinfo io.searchoption io.streamreader io.streamwriter io.fileattributes
 io.compression.zipfile io.compression.compressionlevel text.encoding text.utf8encoding text.stringbuilder text.regularexpressions.regex regex
 convert math datetime datetimeoffset timespan guid string char int int32 int64 long double decimal bool boolean byte environment console array
 collections.arraylist collections.hashtable collections.generic.list collections.generic.dictionary collections.generic.hashset linq.enumerable
 globalization.cultureinfo uri stringcomparison stringsplitoptions environmentvariabletarget security.cryptography.sha256 io.memorystream
 pscustomobject psobject object ordered hashtable management.automation.pscustomobject'''.split())
_TYPE_USE = re.compile(r'\[\s*([\w.`]+)(?:\[[^\]]*\])?\s*\]\s*(?:::|@\{)|-as\s*\[\s*([\w.`]+)', re.I)
_PS_RUNS = re.compile(r'\$executioncontext\b|\.invoke\w*\s*\(|-comobject\b|\bgettype\s*\(', re.I)
_PS_URL = re.compile(r'''\b[a-z][\w+.-]*://[^\s'"<>`),;]+''', re.I)
_UNC = re.compile(r'''(?:^|[\s'"(=,;|&])(?:\\\\|//)([^\\/\s'"]*)''')
_ENVSET = re.compile(r'(?:\$env:|(?<![\w-]))([A-Za-z_]*(?:proxy|index_url|registry|git_ssh|git_config|gh_host|curl_home|wgetrc|npm_config|taskuary_url)\w*)\s*=', re.I)
# ...and a heredoc or here-string that EXPANDS runs what its `$(...)` holds as the line runs, though its words are data (shellgate.shell_text)
_HERE_EXPANDS = {False: re.compile(r'<<-?\s*([A-Za-z_][\w.-]*)[^\n]*\n(.*?)\n\s*\1\s*$', re.S | re.M), True: re.compile(r'@"[ \t]*\n(.*?)\n"@', re.S)}


_SENT = contextvars.ContextVar('egress_sent', default=None)
def _sends(what: str):
    if (sent := _SENT.get()) is not None: sent.append(what)


def reaches(cmd: str, cwd: str = '', shell: str = 'Bash') -> tuple:
    """(the hosts a shell line reaches, '' - or what the gate could not read of it, in his words, the network client that was - '' for
    none, and whether any network command on it does more than read - _reads). A program's hosts by its own grammar: an HTTP client's
    addresses, git's remotes (read from the checkout), gh's API, a package manager's registry, the index and lockfile it is pointed at; a
    program known to reach nothing reaches nothing; any other is not read."""
    got, tok = set(), _SENT.set(sent := [])
    try: _line(str(cmd or ''), cwd or None, _name(shell) in ('powershell', 'pwsh'), got, set(), 0)
    except Blind as e: return got, str(e.args[0] if e.args else 'a step it cannot read'), (e.prog or program(cmd, shell)) if e.net else '', True
    finally: _SENT.reset(tok)
    return got, '', '', bool(sent)


# ...A NETWORK COMMAND THAT ONLY READS, BY ITS GRAMMAR (the owner, 2026-12-01: "I can not use the system with current approvals" - a coding task
# on Codex raised card after card for `gh pr list`, `gh api ... | jq` and fetches, each "Taskuary cannot read which sites it reaches"): a fetch,
# a list or view, a GET of an address written out on the line - read, as a connector's read runs (locked rule 9). Anything that sends a body,
# names another method, pushes or opens, changes or comments is not a read, and is held as before; so is an address the line builds as it runs.
_GIT_READS = frozenset({'fetch', 'pull', 'ls-remote', 'clone', 'remote', 'submodule', 'archive'})
_GH_READS = frozenset({'list', 'view', 'status', 'diff', 'checks', 'watch', 'download', 'search'})
_GH_FIELDS = ('-f', '-F', '--field', '--raw-field', '--input')
def _method(a: list, flags: tuple) -> str:
    "The method a client's flags name ('' for none): `-X POST`, `-XPOST`, `--request=PUT`, `-Method Post`."
    for i, t in enumerate(a):
        for f in flags:
            if t.lower() == f.lower(): return (a[i + 1] if i + 1 < len(a) else '').upper()
            if t.lower().startswith(f.lower() + ('=' if f.startswith('--') else ':' if len(f) > 2 else '')) or (len(f) == 2 and t.startswith(f) and len(t) > 2 and f[1].isupper()):
                return t[len(f):].lstrip('=:').upper()
    return ''


def _reads(name: str, a: list) -> bool:
    "Does this one network command only read - by its own grammar, never its meaning?"
    pos = [x for x in a if not x.startswith('-')]
    built = any(re.search(r'[$`]|%\w+%', x) for x in a)
    if name == 'git':
        i = 0
        while i < len(a) and a[i].startswith('-'): i += 2 if a[i] in ('-C', '-c') else 1
        sub = a[i].lower() if i < len(a) else ''
        return not sub or sub in _GIT_LOCAL or sub in _GIT_READS          # ...`remote add` and the like write only this checkout's settings
    if name == 'gh':
        if pos[:1] == ['api']: return _method(a, ('-X', '--method')) in ('', 'GET', 'HEAD') and not any(x == f or (x.startswith(f) and len(f) == 2) or x.startswith(f + '=') for x in a for f in _GH_FIELDS)
        return pos[:1] in (['status'], ['search']) or (len(pos) > 1 and (pos[1] in _GH_READS or pos[:2] in (['repo', 'clone'], ['auth', 'status'])))
    if built: return False
    if name == 'curl':
        if any(x.split('=')[0] in ('--data', '--data-raw', '--data-binary', '--data-urlencode', '--data-ascii', '--form', '--form-string', '--upload-file', '--json', '--post301', '--post302') for x in a): return False
        if any(x.startswith('-') and not x.startswith('--') and set(x[1:x.find('X') if 'X' in x else None]) & set('dFT') for x in a): return False
        return _method(a, ('-X', '--request')) in ('', 'GET', 'HEAD')
    if name == 'wget': return not any(x.split('=')[0] in ('--post-data', '--post-file', '--body-data', '--body-file') for x in a) and _method(a, ('--method',)) in ('', 'GET', 'HEAD')
    if name in ('invoke-webrequest', 'iwr', 'invoke-restmethod', 'irm'):
        if any(re.match(r'^-(bo|inf|fo)', x, re.I) for x in a): return False
        return _method(a, ('-Method',)) in ('', 'GET', 'HEAD')
    if name in ('http', 'https', 'xh', 'xhs'):                       # [METHOD] URL then items: a `k=v`, `k:=v` or `@file` item is a body
        m = pos[0].lower() if pos and pos[0].lower() in ('get', 'head', 'options', 'post', 'put', 'patch', 'delete') else ''
        return m in ('', 'get', 'head') and not any(re.search(r'[=@]', x) for x in pos[2 if m else 1:])
    return False


def program(cmd: str, shell: str = 'Bash') -> str:
    "The program a line starts with, by its own name - else its shell's (a line that opens on a value or a keyword): what a hold on it is called."
    w = (str(cmd or '').strip().split() or [''])[0]
    if (m := re.fullmatch(r'&?\s*["\']?([A-Za-z]:)?([\w.\\/ -]*[\\/])?([A-Za-z][\w.-]*)["\']?', w)) and (n := _name(m[3])) not in _WORDS: return n
    return 'PowerShell' if _name(shell) in ('powershell', 'pwsh') else 'the shell'


def _plain(s: str, esc: bool) -> str:
    "The line without its comments, each newline outside quotes a `;` - `esc`: a backslash escapes (bash), never in PowerShell."
    out, q, i = [], '', 0
    while i < len(s):
        c = s[i]
        if esc and c == '\\' and q != "'" and i + 1 < len(s): out.append(' ' if s[i + 1] == '\n' and not q else s[i:i + 2]); i += 2; continue
        if q: q = '' if c == q else q
        elif c in '"\'': q = c
        elif c == '#' and (i == 0 or s[i - 1] in ' \t\r\n;&|(){}'):
            while i < len(s) and s[i] != '\n': i += 1
            continue
        elif c == '\n': c = ' ; '
        out.append(c); i += 1
    return ''.join(out)


def _line(text: str, here, ps: bool, got: set, funcs: set, depth: int):
    from .shellgate import shell_text, _inner, _HEREDOC
    if depth > 6: raise Blind('a command nested too deep to read')
    for m in _HERE_EXPANDS[ps].finditer(text):
        for inner in _inner(m[m.lastindex]): _line(inner, here, ps, got, funcs, depth + 1)
    text = shell_text(text.replace('\r\n', '\n'))
    # ...each `$(...)` is a command of its own, read as one, and a value where it stands - `$_`, so an address it fills is still one the line
    # builds as it runs (`branch=$(git rev-parse HEAD)` was read as a program named rev-parse)
    while (k := text.find('$(')) >= 0:
        d, j = 1, k + 2
        while j < len(text) and d: d += (text[j] == '(') - (text[j] == ')'); j += 1
        if d: raise Blind('a line whose brackets do not close')
        _line(text[k + 2:j - 1], here, ps, got, funcs, depth + 1); text = text[:k] + '$_' + text[j:]
    if ps: text = re.sub(r'<#.*?#>', ' ', text, flags=re.S)
    text = re.sub(r'\$\{(\w+(?::\w+)?)\}', r'$\1', text)
    if re.search(r'/dev/(tcp|udp)/', text): raise Blind('a raw network socket', True)
    if _ENVSET.search(text): raise Blind('a proxy, registry or address setting it makes on the line', True)
    for m in _UNC.finditer(text):
        if m[1] not in ('?', '.', ''): got.add(host_of(m[1])); _sends('a network path')
        elif not m[1] and re.search(r'''['"](\\\\|//)['"]''', text): raise Blind('a network path it builds as it runs', True)
    if ps:
        bare = re.sub(r'\[[0-9a-f:]*:[0-9a-f:]*\]', '', re.sub(r'\]\s*::', ']', text), flags=re.I)
        if '::' in bare or _PS_RUNS.search(text): raise Blind('PowerShell code that makes or runs what the gate cannot read')
        for m in _TYPE_USE.finditer(text): _safe_type(m[1] or m[2])
        for m in re.finditer(r'\bnew-object\b([^;|\n)]*)', text, re.I):
            for w in m[1].split():
                w = _uq(w).strip('(),')
                if w.startswith('$'): raise Blind('a .NET object it names as it runs')
                if not w.startswith(('-', '@')) and re.fullmatch(r'[A-Za-z_][\w.`]*(\[[^\]]*\])?', w): _safe_type(w)
        text = re.sub(r'`.', '_', text, flags=re.S)                   # ...an escaped quote is no quote (PowerShell's backtick)
    else:                                                             # ...a heredoc's closing word is no command (shell_text keeps it)
        ends = {m[2] for m in _HEREDOC.finditer(text)}
        text = '\n'.join(ln for ln in text.split('\n') if ln.strip() not in ends) if ends else text
    text = re.sub(r'\d*>>?&\d|&>>?|\*>&?\d?', ' ', _plain(text, not ps))
    try:
        lx = shlex.shlex(text, posix=not ps, punctuation_chars=';&|{}')
        lx.whitespace_split, lx.commenters = True, ''
        toks = list(lx)
    except ValueError: raise Blind('a line whose quotes do not close')
    seg, called = [], False
    for t in toks + [';']:
        if t and set(t) <= set(';&|{}'):
            if seg: here = _seg(seg, called, here, ps, got, funcs, depth)
            seg, called = [], t == '&'
        else: seg.append(t)
        if t.startswith("'"): continue
        for inner in _inner(t) + ([] if ps else re.findall(r'`([^`]+)`', t) + re.findall(r'[<>]\(([^)]*)', t)):
            _line(inner, here, ps, got, funcs, depth + 1)


def _safe_type(t: str):
    t = re.sub(r'\[.*$', '', str(t or '').lower().replace('`', '')).removeprefix('system.')
    if t not in _SAFE_TYPES: raise Blind(f'the .NET type {t}', t.startswith('net.'), 'PowerShell')


def _seg(argv: list, called: bool, here, ps: bool, got: set, funcs: set, depth: int):
    "One simple command: what it reaches goes in `got`; it returns the folder the line is in after it (None: one it could not follow)."
    from .browsergate import launched
    a, skip = [], False
    for t in argv:                                                   # ...a redirection and its file are no words of the command
        if skip: skip = False
        elif re.fullmatch(r'\d*[<>]{1,2}', t): skip = True
        elif not re.match(r'^\d*[<>]{1,2}[^(]', t) and t.strip('()'): a.append(t)
    for i, t in enumerate(a):                                       # ...a command grouped inside the line: `(Get-Content x)`, `@(gci)`
        if i and re.match(r'^@?\(', t): _seg([re.sub(r'^@?\(+', '', t), *a[i + 1:]], False, here, ps, got, funcs, depth)
    if len(a) > 1 and a[1] == '=' and a[0].startswith('$'): a = a[2:]
    elif a and (m := re.match(r'^\$[\w:]+=(.+)$', a[0])): a = [m[1], *a[1:]]
    while a and (kw := re.split(r'\(', _uq(a[0]))[0].lower()) in _WORDS:
        if kw in ('function', 'filter') and len(a) > 1: funcs.add(re.split(r'[({]', _uq(a[1]))[0].lower()); return here
        a = ([a[0][len(kw):]] if a[0][len(kw):].strip('()') else []) + a[1:]
    a = launched(a, lambda t: _known(t, funcs))
    if not a: return here
    head = re.sub(r'^(?:[@$]?\()+', '', a[0]).rstrip(')')
    if called and (head.startswith(('$', '(', '{')) or not head): raise Blind('a command it runs out of a variable')
    if not head or head.startswith(('$', '[', '@', '{', '-')) or re.fullmatch(r'[\d.]+', head):         # ...a value, not a program -
        if ps and (us := [u for t in a for u in _PS_URL.findall(t)]): got.update(map(host_of, us)); _sends('a PowerShell value')   # ...what PowerShell calls on it may load an address
        return here
    if ps and not called and a[0][:1] in '"\'' and not _known(a[0], funcs): return here       # ...a string PowerShell writes out
    if (m := re.fullmatch(r'([\w.-]+)\(\)', head)): funcs.add(m[1].lower()); return here      # ...bash's `name() {`
    name, args = _name(head), [_uq(x.rstrip(')') if x.endswith(')') and '(' not in x else x) for x in a[1:]]
    if name in ('.', 'source'): raise Blind('a script it reads in')
    if name in ('cd', 'chdir', 'set-location', 'sl', 'pushd', 'push-location'): return _cd(here, next((x for x in args if not x.startswith('-')), '~'))
    if name in _SHELLS:
        k = next((i for i, x in enumerate(args) if x.lower() in _SHELLS[name]), None)
        if k is None or k + 1 >= len(args): raise Blind(f'{name} running a script')
        _line(_uq(' '.join(a[k + 2:])) if name == 'cmd' else ' '.join(args[k + 1:]), here, name in ('powershell', 'pwsh'), got, funcs, depth + 1)
        return here
    if name in _OWN: return here
    if name in ('python', 'python3', 'py') and args[:1] == ['-m'] and args[1:2]:
        if args[1] == 'taskuary': return here
        if args[1] not in ('pip', 'pip3'): raise Blind(f'python -m {args[1]}')
    if name in ('git', 'gh', *_HTTP, 'pip', 'pip3', 'uv', 'npm', 'pnpm', 'yarn') and not _reads(name, args) or name in ('python', 'python3', 'py') and args[:1] == ['-m']:
        _sends(name)
    try:                                                             # ...what the gate cannot read of a network client's line is network
        if name == 'git': _git(args, here, got); return here
        if name == 'gh': _gh(args, got); return here
        if name in _HTTP: got.update(_http(name, args)); return here
        if name in ('pip', 'pip3'): _pip(args, here, got); return here
        if name in ('python', 'python3', 'py') and args[:1] == ['-m']: _pip(args[2:], here, got); return here
        if name == 'uv': _uv(args, here, got); return here
        if name in ('npm', 'pnpm', 'yarn'): _npm(name, args, here, got); return here
    except Blind as e: raise Blind(e.args[0], True, e.prog or name) from None
    if name in _LOCAL or name in funcs:
        if any(_REMOTE_OPT.match(x) for x in args): raise Blind(f'{name} on another computer')
        if name == 'find' and (k := next((i for i, x in enumerate(args) if x in ('-exec', '-execdir', '-ok', '-okdir')), None)) is not None:
            return _seg([x for x in args[k + 1:] if x not in ('{}', '+', ';', '\\;')], False, here, ps, got, funcs, depth) or here
        if any(_RUNS_OPT.match(x) for x in args) or (name == 'tar' and any(re.match(r'^[^-/\\][^/\\:]+:', x) for x in args)):
            raise Blind(f'{name} running another program')
        return here
    raise Blind(name)


def _known(t: str, funcs: set) -> bool:
    n = _name(t)
    return n in _LOCAL or n in _HTTP or n in _SHELLS or n in _OWN or n in _TOOLS or n in funcs


def _cd(here, to: str):
    to = _uq(to)
    if not here or re.search(r'[$`(%]', to) or to == '-': return None
    return os.path.normpath(os.path.join(here, os.path.expanduser(to)))


# ── each program's own grammar ──────────────────────────────────────────────────────────────────────────────────────────────────
_CURL_VAL = 'AbcCdDeEFHmoPQrtTuUwXyYz'                      # shellgate's: the short letters that take a value (x and K are below)
_CURL_LONG = frozenset('''--output --data --data-raw --data-binary --data-urlencode --data-ascii --form --form-string --header --user --user-agent
 --referer --request --cookie --cookie-jar --upload-file --max-time --connect-timeout --retry --retry-delay --retry-max-time --write-out --range
 --cacert --capath --cert --key --cert-type --key-type --pass --output-dir --dump-header --trace --trace-ascii --stderr --limit-rate --json
 --oauth2-bearer --max-filesize --max-redirs --time-cond --speed-limit --speed-time --ciphers --tls-max --url-query --variable --hostpubmd5
 --create-file-mode --keepalive-time --expect100-timeout'''.split())
_CURL_BLIND = ('--proxy', '--preproxy', '--socks', '--connect-to', '--resolve', '--doh-url', '--dns-servers', '--config', '--interface', '--next')
_WGET_VAL, _WGET_BLIND = 'OoaPUtTwQlARDIX', 'ieB'
_WGET_LONG = frozenset('''--output-document --output-file --append-output --directory-prefix --user-agent --header --post-data --post-file --body-data
 --body-file --method --user --password --http-user --http-password --load-cookies --save-cookies --tries --timeout --wait --referer --accept
 --reject --level'''.split())
_PS_SWITCH = ('usebasicparsing', 'skipcertificatecheck', 'passthru', 'disablekeepalive', 'usedefaultcredentials', 'allowunencryptedauthentication',
              'skipheadervalidation', 'skiphttperrorcheck', 'noproxy', 'resume', 'preserveauthorizationonredirect', 'allowinsecureredirect',
              'preservehttpmethodonredirect')
_OWN_URL = re.compile(r'^\$(?:env:)?\{?TASKUARY_URL\}?(/|$)', re.I)    # Taskuary's own address as it hands it to a session (terminal.session_env)


def _http(name: str, a: list) -> set:
    "The hosts an HTTP client is pointed at: every address it takes - a flag's value it only sends (a header, a body, a file) is not one."
    urls, i = [], 0
    while i < len(a):
        t, nxt = a[i], (a[i + 1] if i + 1 < len(a) else '')
        if name in ('invoke-webrequest', 'iwr', 'invoke-restmethod', 'irm') and t.startswith('-') and len(t) > 1:
            k, col, v = t[1:].partition(':'); k = k.lower()
            if len(k) >= 2 and 'uri'.startswith(k): urls.append(v or nxt); i += not col
            elif len(k) >= 3 and k.startswith('pro'): raise Blind(f'{name} through a proxy')
            elif not any(s.startswith(k) for s in _PS_SWITCH) and not col: i += 1
        elif name == 'curl' and t.startswith('--'):
            k, eq, v = t.partition('='); k = k.lower()
            if k.startswith(_CURL_BLIND): raise Blind(f'curl {k}')
            if k == '--url': urls.append(v or nxt); i += not eq
            elif k in _CURL_LONG and not eq: i += 1
        elif name == 'curl' and t.startswith('-') and len(t) > 1:
            for j, c in enumerate(t[1:], 1):
                if c in 'xK': raise Blind(f'curl -{c}')
                if c in _CURL_VAL: i += j == len(t) - 1; break
        elif name == 'wget' and t.startswith('--'):
            k = t.split('=', 1)[0].lower()
            if k in ('--input-file', '--base', '--execute', '--use-askpass', '--config') or 'proxy' in k: raise Blind(f'wget {k}')
            if '=' not in t and k in _WGET_LONG: i += 1
        elif name == 'wget' and t.startswith('-') and len(t) > 1:
            if any(c in _WGET_BLIND for c in t[1:]): raise Blind(f'wget {t}')
            if t[-1] in _WGET_VAL: i += 1
        elif t.startswith('-') and len(t) > 1 and name not in ('curl', 'wget'):       # httpie / xh: -a, -A, -o, -p take a value
            if 'proxy' in t.lower(): raise Blind(f'{name} through a proxy')
            i += t[-1] in 'aAop' and not t.startswith('--')
        elif not t.startswith('-'): urls.append(t)
        i += 1
    if name in ('http', 'https', 'xh', 'xhs'):                         # [METHOD] URL then items: only the URL is an address
        if len(urls) > 1 and urls[0].lower() in ('get', 'head', 'options', 'post', 'put', 'patch', 'delete'): urls = urls[1:]
        urls = ['localhost' + u if u.startswith(':') else u for u in urls[:1]]
    if not urls: raise Blind(f'{name} with no address on the line')
    return {'localhost' if _OWN_URL.match(_uq(u)) else host_of(u) for u in urls}


_GIT_CONF = r'^(remote\..+\.(url|pushurl|lfsurl|proxy)|url\..+\.(insteadof|pushinsteadof)|lfs\.url|https?\.proxy|http\..+\.proxy|core\.(sshcommand|gitproxy))$'


def _config_files(here) -> str:
    """The settings _remotes asks git for, read from the checkout's own config and his global one, in `git config --get-regexp`'s shape -
    Blind where they include another file or the checkout cannot be found."""
    d, cfgs = os.path.abspath(here), [os.path.expanduser('~/.gitconfig'), os.path.expanduser('~/.config/git/config')]
    while not os.path.exists(os.path.join(d, '.git')):
        if os.path.dirname(d) == d: raise Blind("git, whose settings could not be read")
        d = os.path.dirname(d)
    g = os.path.join(d, '.git')
    if os.path.isfile(g):                                            # ...a worktree's `.git` names its folder, whose commondir holds the config
        g = os.path.join(d, _read(g).split('gitdir:', 1)[-1].strip())
        g = os.path.join(g, _read(os.path.join(g, 'commondir')).strip() or '.')
    out = []
    for p in [os.path.join(g, 'config'), *cfgs]:
        sec = ''
        for ln in _read(p).splitlines():
            ln = re.sub(r'\s[#;].*$', '', ln).strip()
            if (m := re.match(r'^\[\s*([\w.-]+)(?:\s+"([^"]*)")?\s*\]$', ln)): sec = m[1].lower() + (f'.{m[2]}' if m[2] is not None else ''); continue
            k, eq, v = ln.partition('=')
            if not eq or not sec: continue
            key = f'{sec}.{k.strip().lower()}'
            if sec.split('.')[0] in ('include', 'includeif'): raise Blind("git, whose settings include another file")
            if re.match(_GIT_CONF, key, re.I): out.append(f'{key} {v.strip().strip(chr(34))}')
    return '\n'.join(out)


def _remotes(here) -> tuple:
    "({remote: [urls]}, the hosts a rewrite, an LFS address or a proxy names) of the checkout `here`, as git reads its config."
    from . import spawn
    if not here: raise Blind('git in a folder it cannot follow')
    try: out = spawn.run(['git', '-C', here, 'config', '--get-regexp', _GIT_CONF], capture_output=True, text=True, timeout=10).stdout
    except Exception: out = _config_files(here)        # ...git this process cannot start (not on its PATH): its settings read as files
    rem, more = {}, set()
    for ln in str(out or '').splitlines():
        k, _, v = ln.partition(' '); k = k.lower()
        if k.startswith('core.'): raise Blind(f'git through the program its {k} names')
        if (m := re.match(r'^remote\.(.+)\.(url|pushurl)$', k)): rem.setdefault(m[1], []).append(v.strip())
        elif (m := re.match(r'^url\.(.+)\.(insteadof|pushinsteadof)$', k)): more.add(_git_host(m[1]))
        else: more.add(_git_host(v.strip()) or host_of(v.strip()))
    return rem, {h for h in more if h}


def _git_host(u: str) -> str:
    "The host a git address reaches - '' for a folder on this computer (a path, file://)."
    u = _uq(str(u or '')).strip()
    if re.match(r'^[a-z][\w+.-]*://', u, re.I): return '' if u.lower().startswith('file://') else host_of(u)
    if (m := re.match(r'^(?:[^@/\\\s]+@)?([^/\\:\s]+):(?![\\/])', u)) and len(m[1]) > 1: return host_of(m[1])        # scp form; never C:\
    return ''


_GIT_SAFE_C = re.compile(r'^(color\.[\w.]+|advice\.\w+|core\.(quotepath|autocrlf|longpaths|safecrlf)|user\.(name|email)|safe\.directory|init\.defaultbranch|'
                         r'i18n\.\w+|column\.\w+)=', re.I)
def _git(a: list, here, got: set):
    i = 0
    while i < len(a) and a[i].startswith('-'):
        if a[i] == '-C' and i + 1 < len(a): here = _cd(here, a[i + 1]); i += 2; continue
        # ...a setting on the line that only shapes what git prints or who it says committed runs no program and names no address
        if a[i] == '-c' and i + 1 < len(a) and _GIT_SAFE_C.match(a[i + 1]): i += 2; continue
        if a[i] in ('-c', '--config-env', '--exec-path', '--git-dir', '--work-tree') or a[i].startswith(('--config-env=', '--exec-path=', '--git-dir=', '--work-tree=')):
            raise Blind('git with settings of its own on the line')
        i += 1
    sub, rest = (a[i].lower(), a[i + 1:]) if i < len(a) else ('', [])
    pos = [x for x in rest if not x.startswith('-')]
    if not sub or sub in _GIT_LOCAL: return
    if sub not in ('fetch', 'pull', 'push', 'clone', 'ls-remote', 'submodule', 'lfs', 'remote', 'archive'): raise Blind(f'git {sub}')
    # ...`-u` is a program of its own only where it is --upload-pack (clone, ls-remote): on a push it is --set-upstream (the visual check,
    # 2026-12-01: `git push -u origin fix-rounding` read as unreadable on HIPAA AI and became a Push card, while it ran free on Claude)
    if any(x.startswith(('--upload-pack', '--receive-pack', '--exec', '--config', '--bundle-uri')) or x == '-c' or x == '-u' and sub in ('clone', 'ls-remote') for x in rest):
        raise Blind(f'git {sub} running a program of its own')
    if sub == 'remote' and (not pos or pos[0] not in ('update', 'show', 'prune') or '-n' in rest): return
    if sub == 'archive' and not any(x.startswith('--remote') for x in rest): return
    if sub == 'lfs' and (not pos or pos[0] not in ('fetch', 'pull', 'push', 'clone', 'checkout')): return
    if sub == 'clone':
        if any(x in ('--recurse-submodules', '--recursive') or x.startswith('--recurse-submodules=') for x in rest): raise Blind('git clone with its submodules')
        vals, src, j = ('-b', '--branch', '-o', '--origin', '--depth', '--reference', '--template', '--separate-git-dir', '-j', '--jobs', '--filter',
                        '--shallow-since', '--shallow-exclude', '--server-option', '--reference-if-able'), None, 0
        while j < len(rest) and src is None:
            if rest[j] in vals: j += 2; continue
            if not rest[j].startswith('-'): src = rest[j]
            j += 1
        if src and (h := _git_host(src)): got.add(h)
        return
    if sub == 'submodule':
        if not pos or pos[0] in ('status', 'summary', 'deinit', 'absorbgitdirs', 'set-branch', 'set-url'): return
        if pos[0] == 'foreach': raise Blind('git submodule foreach')
        if pos[0] == 'add': got.update(h for h in map(_git_host, pos[1:2]) if h); return
        if not here or not os.path.isfile(os.path.join(here, '.gitmodules')): raise Blind('git submodule with no .gitmodules it can read')
        got.update(h for h in map(_git_host, re.findall(r'(?m)^\s*url\s*=\s*(\S+)', _read(os.path.join(here, '.gitmodules')))) if h)
        names = []
    else: names = pos[1:] if sub in ('remote', 'lfs') else pos[:1]
    rem, more = _remotes(here)
    every = not names or '--all' in rest or '--multiple' in rest
    for n in (list(rem) if every else names): got.update(h for h in (map(_git_host, rem[n]) if n in rem else [_git_host(n)]) if h)
    got.update(more)


def _gh(a: list, got: set):
    pos = [x for x in a if not x.startswith('-')]
    sub = pos[0] if pos else ''
    if sub and sub not in _GH: raise Blind(f'gh {sub}')
    if (h := next((a[i + 1] for i, x in enumerate(a[:-1]) if x == '--hostname'), None)): got.add(host_of(h)); return
    got.add('api.github.com')
    if sub in ('repo', 'release', 'gist', 'pr', 'co'): got.add('github.com')
    if sub == 'api': got.update(host_of(x) for x in pos[1:] if re.match(r'^https?://', x, re.I))


def _read(p) -> str:
    try: return Path(p).read_text(encoding='utf-8', errors='replace')[:4_000_000]
    except OSError: return ''


def _hosts_in(text: str) -> set: return {host_of(m) for m in _URLS.findall(text or '')}
def _at(here, f: str) -> str: return os.path.join(here, f)


def _local_path(x: str, here) -> bool:
    return x in ('.', '..') or x.startswith(('./', '../', '.\\', '..\\', '/', '~')) or bool(re.match(r'^[A-Za-z]:[\\/]', x)) or (
        bool(here) and os.path.exists(os.path.join(here, x)))


_PIP_VAL = frozenset('-t --target --prefix --root --platform --python-version --implementation --abi --trusted-host --cert --client-cert --timeout '
                     '--retries --src --upgrade-strategy --progress-bar --log --cache-dir --no-binary --only-binary --report --config-settings -C '
                     '--python -p --exclude-newer --index-strategy --keyring-provider --resolution --prerelease -d --dest -w --wheel-dir'.split())


def _pip(a: list, here, got: set):
    pos = [x for x in a if not x.startswith('-')]
    sub = pos[0] if pos else ''
    if sub in ('list', 'show', 'freeze', 'uninstall', 'check', 'cache', 'debug', 'inspect', 'hash', 'help', 'config', 'tree') or not pos and a[:1] in (['--version'], ['-V']): return
    if sub not in ('install', 'download', 'wheel', 'index', 'search', 'compile', 'sync'): raise Blind(f'pip {sub}'.strip())
    got.update(PYPI); _pip_conf(got)
    i = a.index(sub) + 1
    while i < len(a):
        t, nxt = a[i], (a[i + 1] if i + 1 < len(a) else '')
        k, eq, v = t.partition('=') if t.startswith('--') else (t, '', '')
        v, n = (v, 1) if eq else (nxt, 2)
        if k == '--proxy': raise Blind('pip through a proxy')
        if k in ('-i', '--index-url', '--extra-index-url', '-f', '--find-links', '--index', '--default-index'):
            if not _local_path(v, here): got.add(host_of(v.split('=', 1)[-1]))
            i += n; continue
        if k in ('-r', '--requirement', '-c', '--constraint', '--overrides'): _reqs(_at(here, v) if here else None, got, 0); i += n; continue
        if k in ('-e', '--editable'): raise Blind(f'pip building and running the package in {v or "its folder"}')
        if k in _PIP_VAL: i += n; continue
        if not t.startswith('-') and t != '@': _req(t, here, got)
        i += 1


def _req(x: str, here, got: set):
    if '://' in x: got.add(host_of(x.split('@', 1)[-1].strip() if ' @ ' in x or re.match(r'^[\w.-]+\s*@', x) else re.sub(r'^\w+\+', '', x)))
    elif _local_path(x, here) and not x.lower().endswith('.whl'): raise Blind(f'pip building and running the package in {x}')


def _reqs(p, got: set, depth: int):
    "Every address a requirements file names, and the files it names in turn."
    if not p or depth > 3 or not os.path.isfile(p): raise Blind('pip with a requirements file it cannot read')
    for ln in _read(p).splitlines():
        ln = re.sub(r'(^|\s)#.*$', '', ln).strip()
        if not ln: continue
        w = ln.split()
        if w[0] in ('-r', '--requirement', '-c', '--constraint') and len(w) > 1: _reqs(os.path.join(os.path.dirname(p), w[1]), got, depth + 1)
        elif w[0] in ('-e', '--editable'): raise Blind('pip building and running a package its requirements name')
        elif w[0].startswith('-'): got.update(_hosts_in(ln))
        else: _req(ln, os.path.dirname(p), got)


def _pip_conf(got: set):
    "pip's own config files: an index they name is reached; a proxy they set is not read."
    env = os.environ
    for p in filter(None, (env.get('PIP_CONFIG_FILE'), env.get('APPDATA') and os.path.join(env['APPDATA'], 'pip', 'pip.ini'),
                           env.get('PROGRAMDATA') and os.path.join(env['PROGRAMDATA'], 'pip', 'pip.ini'), os.path.expanduser('~/.pip/pip.conf'),
                           os.path.expanduser('~/.config/pip/pip.conf'), '/etc/pip.conf')):
        t = _read(p)
        if re.search(r'(?mi)^\s*proxy\s*[=:]', t): raise Blind('pip through the proxy its settings name')
        for m in re.finditer(r'(?mi)^\s*(?:index-url|extra-index-url|find-links)\s*[=:]\s*(.+)$', t): got.update(_hosts_in(m[1]))


def _uv(a: list, here, got: set):
    pos = [x for x in a if not x.startswith('-')]
    sub = pos[0] if pos else ''
    if sub == 'pip': return _pip(a[a.index('pip') + 1:], here, got)
    if not pos and a[:1] in (['--version'], ['-V']): return
    if sub not in ('add', 'sync', 'lock', 'remove', 'export', 'tree', 'venv'): raise Blind(f'uv {sub}'.strip())
    if not here: raise Blind('uv in a folder it cannot follow')
    if os.path.exists(_at(here, 'setup.py')): raise Blind('uv building and running the project in its folder')
    got.update(PYPI | _hosts_in(_read(_at(here, 'uv.lock'))) | _hosts_in(_read(_at(here, 'uv.toml'))))
    for m in re.finditer(r'(?mi)^\s*(?:url|index-url|extra-index-url|find-links|default-index)\s*=\s*(.+)$', _read(_at(here, 'pyproject.toml'))):
        got.update(_hosts_in(m[1]))
    for i, t in enumerate(a):
        k, eq, v = t.partition('=')
        if k in ('--index', '--index-url', '--default-index', '--extra-index-url', '--find-links', '-f', '-i'):
            got.add(host_of(v if eq else (a[i + 1] if i + 1 < len(a) else '')))


_NPM_NET = frozenset('install i ci add update up upgrade outdated view info show audit isntall'.split())
_NPM_LOCKS = ('package-lock.json', 'npm-shrinkwrap.json', 'yarn.lock', 'pnpm-lock.yaml')
_RESOLVED = re.compile(r'''(?:resolved|tarball)["']?\s*[:=]?\s*["']?([a-z][\w+.-]*://[^"'\s,]+)''', re.I)     # ...never a lockfile's funding links
_INSTALL_SCRIPTS = ('preinstall', 'install', 'postinstall', 'prepare', 'prepublish')


def _npm(name: str, a: list, here, got: set):
    pos = [x for x in a if not x.startswith('-')]
    sub = pos[0] if pos else ('install' if name == 'yarn' and '--version' not in a else '')
    if sub in ('ls', 'list', 'uninstall', 'remove', 'rm', 'un', 'prune', 'config', 'help', 'why', 'root', 'prefix', 'bin') or a[:1] in (['--version'], ['-v']): return
    if sub not in _NPM_NET: raise Blind(f'{name} {sub}'.strip())
    if not here: raise Blind(f'{name} in a folder it cannot follow')
    got.update(NPM | ({'registry.yarnpkg.com'} if name == 'yarn' else set()))
    for i, t in enumerate(a):
        k, eq, v = t.partition('=')
        if k == '--registry': got.add(host_of(v if eq else (a[i + 1] if i + 1 < len(a) else '')))
        if 'proxy' in k.lower(): raise Blind(f'{name} through a proxy')
    for p in (_at(here, '.npmrc'), os.path.expanduser('~/.npmrc'), _at(here, '.yarnrc'), _at(here, '.yarnrc.yml')):
        t = _read(p)
        if re.search(r'(?mi)^\s*(?:https?-)?proxy\s*[=:\s]|httpProxy|httpsProxy', t): raise Blind(f'{name} through the proxy its settings name')
        for m in re.finditer(r'(?mi)(?:registry|npmRegistryServer)["\']?\s*[=:\s]\s*["\']?(\S+?)["\']?\s*$', t): got.update(_hosts_in(m[1]))
    for f in _NPM_LOCKS: got.update(host_of(u) for u in _RESOLVED.findall(_read(_at(here, f))))
    ignore, looks = '--ignore-scripts' in a, sub in ('outdated', 'view', 'info', 'show', 'audit')
    try: pkg = json.loads(_read(_at(here, 'package.json')) or '{}')
    except ValueError: raise Blind(f'{name} with a package.json it cannot read')
    deps = [str(v) for k in ('dependencies', 'devDependencies', 'optionalDependencies', 'peerDependencies') for v in ((pkg.get(k) or {}) if isinstance(pkg, dict) else {}).values()]
    for d in deps + pos[1:]:
        if '://' in d: got.add(host_of(re.sub(r'^\w+\+', '', d)))
        elif d.startswith(('github:', 'git@github.com')) or re.fullmatch(r'[\w.-]+/[\w.-]+(#\S*)?', d): got.update(GITHUB)
        elif not looks and not ignore and (d.startswith(('file:', 'link:')) or d in pos[1:] and _local_path(d, here)): raise Blind(f'{name} running the scripts of {d}')
    if not looks and not ignore and isinstance(pkg, dict) and set(_INSTALL_SCRIPTS) & set(pkg.get('scripts') or {}):
        raise Blind(f"{name} running this project's own install scripts")


# ── THE ONE QUESTION THE GATE ASKS ──────────────────────────────────────────────────────────────────────────────────────────────
def leaves(cli: str, raw: dict) -> bool:
    """Does this ask let a command out past the sandbox's network wall: a CLI whose adapter runs it in the sandbox (WALLED), asking to run
    it outside - never an ask for folders alone (additionalPermissions with no network), which keeps the wall up."""
    from .clis import ADAPTERS
    if (ADAPTERS.get(str(cli or '')) or {}).get('mode') != WALLED: return False
    raw = raw if isinstance(raw, dict) else {}
    if isinstance(ap := raw.get('additionalPermissions'), dict) and not raw.get('url'): return bool((ap.get('network') or {}).get('enabled'))
    return True


# ...A LINE THE GATE CANNOT READ, ASKED OUT, IS HIS CARD - NEVER A NO (the owner's live task, 2026-11-30: "it can't say I can't do something. if
# it needs permission ask for it" - `python check_key.py` failed inside the sandbox with no network, Codex asked to run it outside, the gate
# answered "run it again inside" and the agent ended on "I couldn't verify whether the key works"). A script that needs nothing outside runs
# inside and never asks (its folders are the sandbox's own: agents.codex_roots, the MXC sandbox); one that asks to leave needs what only the
# owner's yes can give, so it is one card, saying what can be read of it: the sites its line and its script name, and that the rest cannot be
_SCRIPT = re.compile(r'''[^\s'"=]+\.(?:py|pyw|js|mjs|cjs|ts|ps1|psm1|sh|bash|rb|pl|php|cmd|bat)(?=$|[\s'";|)])''', re.I)
def scripts(cmd: str, cwd: str = '') -> list:
    "The script files on this computer a line runs or names - read as text only for the addresses they hold."
    out = []
    for t in _SCRIPT.findall(str(cmd or '')):
        p = t if os.path.isabs(t) or not cwd else os.path.join(cwd, t)
        if os.path.isfile(p) and p not in out: out.append(p)
    return out[:4]
# ...the ways a program reaches the network, by the names its code calls them (structure: a module, a client, a launcher that fetches)
_NET_CODE = re.compile(r'\b(socket|urllib\d?|requests|httpx|aiohttp|http\.client|httplib\d?|ftplib|smtplib|imaplib|poplib|telnetlib|paramiko|'
                       r'websockets?|fetch|XMLHttpRequest|WebClient|HttpClient|WebRequest|RestMethod|Net\.Sockets|TcpClient|UdpClient|'
                       r'Invoke-WebRequest|Invoke-RestMethod|Start-BitsTransfer|Send-MailMessage|axios|node-fetch|net\.connect|https?\.(get|request)|'
                       r'curl|wget|ssh|scp|sftp|ftp|npx|bunx|dlx|uvx|pipx|selenium|playwright|puppeteer|boto3|googleapiclient)\b', re.I)
ANY = '*'                 # ...a grant on a tool whose sites cannot be read: any site, in this task alone (presspolicy.allow)


_INTERP = frozenset({'python', 'python3', 'py', 'pythonw', 'node', 'ruby', 'perl', 'php', 'rscript', 'pwsh', 'powershell'})   # ...whose code is text to read


def quiet(cmd: str, cwd: str = '') -> bool:
    "Can a line the gate cannot fully read reach no network: every script it names is here to read, and none of it names a site or a way to one?"
    found = scripts(cmd, cwd)
    if len(found) < len({t.lower() for t in _SCRIPT.findall(str(cmd or ''))}): return False
    return not named(cmd, cwd) and not _NET_CODE.search(str(cmd or '') + ''.join('\n' + _read(p) for p in found))


def named(cmd: str, cwd: str = '') -> list:
    "Every site off this computer the line and its scripts name, in their own text: a fact for his card, never a verdict on what it reaches."
    text = str(cmd or '') + ''.join('\n' + _read(p) for p in scripts(cmd, cwd))
    return sorted(h for h in {_h(m) for m in _URLS.findall(text)} if h and not loop(h))


# WHAT A HELD COMMAND DOES, READ BY ITS GRAMMAR (the owner, 2026-12-01: four identical cards, "Run sqlcmd outside the sandbox", in one turn -
# "same approval twice?" ... "it can't ask for permission 100 times"): the program, the server it connects to and the script or statement it
# runs, by each database client's own flags - structure, never meaning. Its card is titled by what THIS run does (says), and a database
# client's statements are judged as every connector's are (databases.kind): a read of one of his connected systems runs, as a connector's does.
_DB = {  # program: (its server's flags, its statement's flags, its script file's flags)
    'sqlcmd': ('-S', '-Q -q', '-i'), 'invoke-sqlcmd': ('-serverinstance -hostname', '-query', '-inputfile'),
    'psql': ('-h --host', '-c --command', '-f --file'), 'mysql': ('-h --host', '-e --execute', ''), 'mariadb': ('-h --host', '-e --execute', ''),
    'clickhouse-client': ('-h --host', '-q --query', '--queries-file')}
_CDS = frozenset({'cd', 'chdir', 'set-location', 'sl', 'pushd', 'push-location'})
# ...a client's own scripting inside a statement (sqlcmd's `:r`, `!!`, `$(var)`; psql's `\` commands and `:var`) is not SQL, so it is not read
_SCRIPTING = re.compile(r'''(?m)^\s*(?::|!!|\\)|\$\(|(?<![:\w]):['"A-Za-z_{]''')
_NO_OP = re.compile(r'(?is)\s*(use(\s+\w+)?|set\s+nocount\s+(on|off))\s*')
_GO = re.compile(r'(?im);|^\s*go\s*(?:\d+\s*)?$')


def server(v: str) -> str:
    r"The host a client's server value names - past `tcp:`, a `,port` or `:port` and a `\instance` - '' where it is built as the line runs."
    v = re.sub(r'^(tcp|np|lpc|admin):', '', _uq(str(v or '')).strip(), flags=re.I)
    h = _h(re.sub(r':\d+$', '', re.split(r'[\\,]', v)[0]))
    return '' if not h or re.search(r'[$`%{}()*<>|\s]', h) else 'localhost' if h in ('.', '(local)') else h


def statements(texts: list) -> str:
    "What a client's statements do, by the connectors' own reader (databases.kind): 'read', 'write_data', 'destroy_data' - '' where unread."
    from . import databases
    from .db import _QUOTED
    ks = set()
    for t in texts:
        if t is None: return ''
        q = _QUOTED.sub(' ', t)
        if _SCRIPTING.search(q): return ''
        for st in _GO.split(q):
            if not st.strip() or _NO_OP.fullmatch(st): continue
            k = databases.kind({'query': st})
            ks.add('read' if k == 'read' else 'destroy_data' if k == 'destroy_data' else 'write_data')
    return '' if not ks else 'destroy_data' if 'destroy_data' in ks else 'write_data' if 'write_data' in ks else 'read'


def target(cmd: str, cwd: str = '', shell: str = 'Bash') -> dict:
    """{tool, server, files, statements, db} of a line that is ONE program at work (past `cd`), by its grammar - {} for any other. A database
    client's server, script files and statements by its own flags (statements: what they do, '' where they cannot be read); any other
    program's server is the one address it is given, and its file the script it runs."""
    from .browsergate import _segments, launched
    from .shellgate import unwrap
    segs = [a for a in (_segments(unwrap(cmd)[1], True) or []) if a and _name(a[0]) not in _CDS]
    if len(segs) != 1 or re.match(r'^[A-Za-z_]\w*=', segs[0][0]): return {}
    argv = launched(segs[0], lambda t: _name(t) in _DB)
    if not argv: return {}
    tool, a = _name(argv[0]), [_uq(x) for x in argv[1:]]
    if tool not in _DB:
        urls = [x for x in a if _URLS.search(x)]
        try: h = host_of(urls[0]) if len(urls) == 1 else ''
        except Blind: h = ''
        return {'tool': tool, 'server': h, 'files': [os.path.basename(x) for x in a if _SCRIPT.fullmatch(x)][:1], 'statements': '', 'db': False}
    fl, low = [f.split() for f in _DB[tool]], (str.lower if tool == 'invoke-sqlcmd' else str)
    srv, qs, files, i = [], [], [], 0
    while i < len(a):
        t, i = a[i], i + 1
        k, eq, v = t.partition('=') if t.startswith('--') else (t, '', '')
        for got, names in zip((srv, qs, files), fl):
            hit = low(k) in names
            if not hit and not eq and tool != 'invoke-sqlcmd' and len(t) > 2 and t[:2] in names: hit, v, eq = True, t[2:], '='   # sqlcmd's -Sdb1
            if not hit: continue
            if not eq and i < len(a): v, i = a[i], i + 1
            got.extend(v.split(',') if got is files and tool == 'sqlcmd' else [v])
            break
    if not srv: srv = [x for x in a if not x.startswith('-') and _URLS.search(x)][:1] or ['localhost']
    try: h = host_of(srv[0]) if '://' in srv[0] else server(srv[0])
    except Blind: h = ''
    paths = [f if os.path.isabs(f) or not cwd else os.path.join(cwd, f) for f in files if f]
    texts = [*qs, *[(_read(p) or None) if os.path.isfile(p) and os.path.getsize(p) < 1_000_000 else None for p in paths]]
    return {'tool': tool, 'server': h, 'files': [os.path.basename(f) for f in files if f], 'statements': statements(texts), 'db': True, 'queries': bool(qs)}


def says(t: dict, prog: str = '') -> str:
    "What this run does, in his words - the one wording every held command's card takes its title from."
    t = t or {}
    tool, srv, fs = t.get('tool') or prog or 'the shell', t.get('server') or '', t.get('files') or []
    if fs: return f"run {', '.join(fs)}" + (f' on {srv}' if srv else '')
    if t.get('db'): return f'query {srv}' if t.get('queries') and srv else f'run {tool}' + (f' on {srv}' if srv else '')
    return f'reach {srv} with {tool}' if srv else f'run {tool}'


def _db(store, t: dict, cmd: str) -> list:
    """A database client let out of the sandbox, judged as a connector's statement is: its server one of his connections - or one he allowed on
    this task (presspolicy.allow, read off the step's `aim`) - and every statement a read, it runs. Else a step for each thing that waits."""
    from . import presspolicy as pp
    what, h, out, c = says(t), t['server'], [], cmd[:400]
    if not h: out.append(pp.act('unknown', what, why='it runs outside the sandbox, and Taskuary cannot read which server it reaches', tool='sandbox', command=c))
    elif not loop(h) and h not in allowed(store):
        out.append(pp.act('network_unlisted', what, why=f'{h} is not one of your connected systems', tool='sandbox', command=c, aim={'tool': t['tool'], 'server': h}))
    if not (k := t['statements']): out.append(pp.act('unknown', what, why='Taskuary cannot read the statements it runs', tool=t['tool'], command=c))
    elif k != 'read': out.append(pp.act(k, what, tool=t['tool'], command=c))
    return out


def held(store, cli: str, raw: dict, cmd: str, cwd: str = '', shell: str = 'Bash') -> list:
    """The step a command let out of the sandbox waits on - [] where every host it reaches is allowed, else one step for the shell_act
    card (shellgate.check), titled by what this run does (says): the sites off the list it reaches, or what the gate cannot read of it - a
    network client, a script, an interpreter, a program it does not know - with the sites its line and its scripts name, said as why it
    waits. A database client is judged by its server and its statements (_db)."""
    if not cmd or not leaves(cli, raw): return []
    t = target(cmd, cwd, shell)
    if t.get('db') and not (raw or {}).get('url'): return _db(store, t, str(cmd))
    got, why, net, sends = reaches(cmd, cwd, shell)
    if (raw or {}).get('url'):
        try: got.add(host_of(raw['url']))
        except Blind as e: why, net = why or e.args[0], net or program(cmd, shell)
    off = sorted(h for h in got if not loop(h) and h not in REGISTRIES)
    off = [h for h in off if h not in allowed(store)] if off else []
    from . import presspolicy as pp
    if why:
        # ...ONLY WHAT CAN REACH THE NETWORK WAITS (the owner, 2026-12-01: "I need all approvals to be seamless and very little" - only
        # destruction, money or danger): a program or script the gate cannot read, whose line and scripts it CAN read and that name no site
        # and no way to one, runs; one that can reach out is his card, and his "Allow <tool> for this task" asks it once
        if not net and pp.this_computer(store) and (_name(why) in _INTERP or why.startswith(('the .NET type', 'PowerShell code'))) and quiet(cmd, cwd): return []
        if not t.get('files') and (s := scripts(cmd, cwd)): t = {**t, 'files': [os.path.basename(s[0])]}
        ns, prog = sorted({*off, *named(cmd, cwd)}), net or program(cmd, shell)
        return [pp.act('unknown', says({**t, 'server': ''} if t.get('files') or not net else {'tool': net}, program(cmd, shell)), tool='sandbox',
                       command=str(cmd)[:400], why=f"it runs outside the sandbox{', and names ' + ', '.join(ns[:4]) + (' and more' if len(ns) > 4 else '') if ns else ''}"
                                                   " - Taskuary cannot read which sites it reaches",
                       **({'aim': {'tool': prog, 'server': pp.ANY}} if prog not in ('PowerShell', 'the shell') else {}))]
    # ...a line whose every network command only reads (_reads) runs wherever it reads from - what it sends waits as ever
    if not off or not sends: return []
    one = len(off) == 1 and t.get('server') == off[0]
    what = says(t) if one else f"reach {', '.join(off[:4])}{' and more' if len(off) > 4 else ''} from outside the sandbox"
    return [pp.act('network_unlisted', what, tool='sandbox', command=str(cmd)[:400], **({'aim': {'tool': t['tool'], 'server': off[0]}} if one else {}))]
