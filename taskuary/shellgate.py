"""A SHELL STEP THAT LEAVES THE MACHINE WAITS FOR THE OWNER'S PRESS (the Advisor design rev 2, the owner's ruling 2026-10-28: "hold risky
steps on the existing proposal card - the only automatic act; risky = send/forward, pay, sign up, delete, push/merge, new outside recipient").

browsergate.py holds a browser act that can't be undone. The same road out ran through the agent's own shell, guarded only by prose
("CODING.md says not to push" - guard.py's header on why prose is no control): `git push`, `gh pr merge`, a public comment, a release
deleted, a package published or a mail sent from a script went straight out, and a mail that talked the agent into one was all it took.

Where it is caught: the same PreToolUse hook on the shell tools (hooks.browser, matcher Bash|PowerShell). Which commands go out is each
tool's own GRAMMAR - git's `push`, the GitHub CLI's `pr merge` or `api -X DELETE`, a package manager's `publish`, a mail tool by its name -
never a judgement over words, and never the words of a mail. Everything else passes at once.
- ASKED, where the owner can answer in the CLI (the owner, 2026-10-29: "let's not mess with people's CLIs"): the hook answers `ask`
  and Claude Code draws its OWN permission prompt in the pane - the owner's yes there is the approval, and the task gets only a line
  saying what was asked. Held, the agent was refused, the owner typed "yes push" into the CLI, it tried again and was refused again:
  the one place the owner was looking could not say yes. Which sessions ask is read from the session (asks), never from words.
- HELD everywhere else (a headless chat, a workflow's run, a stranger's task, a CLI whose hook cannot ask): the tool call is refused
  with why, and the step goes on the task as a proposal (proposals.ACTIONS 'shell_act') - the card with Approve and Dismiss.
- APPROVED, Taskuary runs that exact command in the folder the agent ran it from, in the shell it was written for (Git Bash on
  Windows, never WSL's bash), and tells the agent what happened. Dismissed, the agent is told it was not done.

What this does not cover, said plainly: Codex, Devin and Copilot sessions (their hooks report, they cannot refuse a call - and Codex's
PreToolUse parses `ask` without supporting it yet); a session whose hook could not reach Taskuary (the call runs - the same as the
browser hook); and a step reached some other way than these tools by name (a script that pushes). This gates the commands agents use,
not every road there is.

A FETCH, A BUILD OR A SCRIPT RUNS (the owner, 2026-12-01: "only real dangerous things need approval" - "It's a npm build who cares"): curl,
wget, an install, a build, a test and a script run with no card, wherever they reach; only what the grammar reads as a push, a publish, a post
or a mail goes out on his press. An HTTP client's POST to another site's API runs too: "any post should ask" (the owner, 2026-12-10) is
what speaks for him - a post, a message, a form sent as him - which goes by its card, never a plain API call.

A DELETE ON THE OWNER'S COMPUTER WAITS TOO (the same ruling's "delete"; the desktop stress test, 2026-11-03: asked to remove the folder it
had just unzipped into Downloads, a general agent ran `Remove-Item -Recurse -Force` at once - gone for good, not in the Recycle Bin). What
is held is a delete tool by name (rm, del, Remove-Item, rmdir... and the .NET / Python calls that delete) aimed OUTSIDE the agent's own
folder: its working folder, and in the temp folder what it made there since its task began, are its to tidy; everything else is the owner's
(walk 38: his folder sat under the temp folder, and the agent's delete of his file there ran with no card). A target it cannot read - a
variable set somewhere else, a pipe into Remove-Item - is held, never let through for being hard to read.
"""
import contextvars, functools, json, ntpath, os, re, shlex, shutil, subprocess, sys, tempfile, threading
from datetime import datetime
from loguru import logger
from .gate import deny as _deny
from . import presspolicy as pp, serve
from .browsergate import _no, _tell, joined, not_approved, OWNER_NO
from . import shellparse as sp
from .shellparse import launched, name as _name, words

from .gate import HELD_SAID as HELD          # ...one wording for every road's hold (gate.py)
_FILING = threading.Lock()
# each tool's own words for a step that goes out, as (what it does, in the owner's words): its subcommand, or (subcommand, action)
from .scopes import CODE_HOST
# each CLI's subcommand as its act's key in the one table (scopes.CODE_HOST): its words, and what a trusted repository's card lets run
GH = {('pr', 'merge'): 'github_pr_merge', ('pr', 'create'): 'github_pr', ('pr', 'comment'): 'github_pr_comment', ('pr', 'review'): 'github_pr_review',
      ('pr', 'close'): 'github_pr_close', ('pr', 'ready'): 'github_pr_ready', ('issue', 'create'): 'github_issue', ('issue', 'comment'): 'github_comment',
      ('issue', 'close'): 'github_close', ('issue', 'delete'): 'github_issue_delete', ('release', 'create'): 'github_release',
      ('release', 'delete'): 'github_release_delete', ('release', 'upload'): 'github_release_upload', ('repo', 'delete'): 'github_repo_delete',
      ('repo', 'create'): 'github_repo_create', ('repo', 'archive'): 'github_repo_archive', ('repo', 'rename'): 'github_repo_rename',
      ('secret', 'set'): 'github_secret', ('secret', 'delete'): 'github_secret_delete', ('gist', 'create'): 'github_gist',
      ('workflow', 'run'): 'github_workflow_run', ('run', 'cancel'): 'github_run_cancel', ('run', 'delete'): 'github_run_delete'}
GLAB = {('mr', 'merge'): 'gitlab_mr_merge', ('mr', 'create'): 'gitlab_mr', ('mr', 'note'): 'gitlab_mr_note', ('issue', 'create'): 'github_issue',
        ('issue', 'note'): 'gitlab_mr_note', ('issue', 'close'): 'github_close', ('issue', 'delete'): 'github_issue_delete', ('release', 'create'): 'github_release',
        ('release', 'delete'): 'github_release_delete'}
# ...AND WHAT EACH ONLY READS, BY ITS OWN GRAMMAR - every other line of theirs writes (locked rule 9: one not listed is a write). Read off
# the line's first words exactly as written, no option before them: `gh pr -R list merge 25` is a merge, never a list (None: every verb reads)
HOST_READS = {'gh': {'pr': {'list', 'view', 'status', 'diff', 'checks', 'checkout'}, 'issue': {'list', 'view', 'status'},
                     'run': {'list', 'view', 'watch', 'download'}, 'workflow': {'list', 'view'}, 'release': {'list', 'view', 'download', 'verify', 'verify-asset'},
                     'repo': {'list', 'view', 'clone'}, 'gist': {'list', 'view', 'clone'}, 'label': {'list'}, 'secret': {'list'}, 'variable': {'list', 'get'},
                     'cache': {'list'}, 'ruleset': {'list', 'view', 'check'}, 'attestation': {'verify', 'download', 'trusted-root'}, 'org': {'list'},
                     'project': {'list', 'view', 'field-list', 'item-list'}, 'ssh-key': {'list'}, 'gpg-key': {'list'}, 'codespace': {'list', 'view'},
                     'auth': {'status'}, 'search': None, 'status': None},
              'glab': {'mr': {'list', 'view', 'diff', 'checkout'}, 'issue': {'list', 'view'}, 'ci': {'list', 'view', 'status', 'trace', 'get', 'lint'},
                       'release': {'list', 'view', 'download'}, 'repo': {'list', 'view', 'clone', 'search'}, 'label': {'list'}, 'variable': {'list', 'get'},
                       'auth': {'status'}}}
HELP = frozenset({'help', 'version', 'completion', '--help', '-h', '--version'})
PUBLISH = {'npm', 'pnpm', 'yarn', 'cargo', 'poetry', 'gem', 'dotnet', 'nuget'}             # `<tool> publish` / `nuget push` publish a package
_WRITES = {'post', 'put', 'patch', 'delete'}         # ...a code host's API call that writes (_api_writes)
MAIL = dict.fromkeys(('sendmail', 'mail', 'mailx', 'mutt', 'msmtp', 'send-mailmessage', 'swaks', 'sendemail', 'blat'), 'send an email')
# the programs whose own grammar says a step goes out - what a launcher (`timeout 60 git push`) is read through to (browsergate.launched)
_TOOLS = frozenset({'git', 'gh', 'glab', 'twine', 'docker', 'bash', 'sh', 'powershell', 'pwsh', 'cmd', *PUBLISH, *MAIL})
# ...Taskuary's own address as it hands it to a session (terminal.session_env)
_OWN = re.compile(r'^\$(TASKUARY_URL|\{TASKUARY_URL\})(/|$)')



def _tool(t: str) -> bool: return _name(t) in _TOOLS or _name(t) in DELETERS or _name(t) in ('find', 'robocopy', 'rsync', *_CD)


def _words(argv: list) -> tuple:
    """(tool, its words with every option and an option's value taken out) of one simple command, through env prefixes and the like."""
    if not argv: return '', []
    tool, rest, out, j = _name(argv[0]), argv[1:], [], 0
    # git's own options before the subcommand that take a value (`git -C repo push`, `git -c k=v push`)
    while tool == 'git' and j < len(rest) and rest[j].startswith('-'): j += 2 if rest[j] in ('-C', '-c', '--git-dir', '--work-tree', '--namespace') else 1
    for t in rest[j:]:
        if not t.startswith('-'): out.append(t)
    return tool, out


def _unalias(argv: list) -> list:
    """git's command as git runs it: an alias given on the line (`git -c alias.p=push p --force`, the review's bypass) is the words it stands
    for - one that runs a shell (`!...`) is the floor's (a config that runs a program, readgate.of_command)."""
    a = [str(t) for t in argv]
    if not a or _name(a[0]) != 'git': return argv
    al = {t.split('=', 1)[0][6:].lower(): t.split('=', 1)[1] for t in a[1:] if t.lower().startswith('alias.') and '=' in t}
    w = _words(a)[1]
    if not w or w[0].lower() not in al or al[w[0].lower()].startswith('!'): return argv
    i = a.index(w[0], 1)
    return [*a[:i], *words(al[w[0].lower()]), *a[i + 1:]]


# `gh api` / `glab api` OPTIONS AS THEIR OWN PARSER READS THEM (pflag; the review, 2026-12-11: `-ftitle=x` and `-fquery=mutation{..}` were not
# seen as fields, so an issue opened and a mutation ran as reads): the long names that take a value, and each letter's long name - a letter
# not named is a switch (`-i`), and a run of letters ends at the first that takes a value: `-fx`, `-f=x`, `-f x`, `-if x`, `--field=x` are one field
_API_LONG = {'method', 'request', 'header', 'field', 'raw-field', 'input', 'jq', 'template', 'hostname', 'cache', 'preview'}
_API_SHORT = dict(X='method', H='header', f='raw-field', F='field', q='jq', t='template', p='preview')
def _api_args(argv: list) -> tuple:
    "([(option, value)], endpoint) of a `gh api` / `glab api` line."
    a, opts, end = [str(t) for t in argv], [], ''
    i = a.index('api') + 1 if 'api' in a else len(a)
    while i < len(a):
        t, i = a[i], i + 1
        if t == '--': end = end or next(iter(a[i:]), ''); break
        if t.startswith('--'):
            n, eq, v = t[2:].partition('=')
            if n in _API_LONG and not eq: v, i = next(iter(a[i:]), ''), i + 1
            opts.append((n, v))
        elif t.startswith('-') and len(t) > 1:
            for k, ch in enumerate(t[1:], 2):
                if ch not in _API_SHORT: opts.append((ch, '')); continue
                v, i = (t[k:].removeprefix('='), i) if k < len(t) else (next(iter(a[i:]), ''), i + 1)
                opts.append((_API_SHORT[ch], v)); break
        elif not end: end = t
    return opts, end


def _gql_reads(doc: str) -> bool:
    """Does this GraphQL document only read - each of its top-level definitions a query (`{...}`, `query`, `subscription`) or a fragment? A
    mutation, or a document the gate cannot read (`$Q`, `$(cat q)`, braces that do not close), writes."""
    d, depth, start, seen = re.sub(r'"""[\s\S]*?"""|"(?:\\.|[^"\\])*"|#[^\n]*', ' ', doc or ''), 0, True, False
    for t in re.findall(r'[{}]|[A-Za-z_]\w*|[^\s,{}A-Za-z_]+', d):
        if start and not depth:
            if t not in ('{', 'query', 'subscription', 'fragment'): return False
            seen, start = True, False
        depth += (t == '{') - (t == '}')
        if depth < 0: return False
        start = start or (t == '}' and not depth)
    return seen and not depth


def _api_writes(argv: list) -> str:
    """The method `gh api` / `glab api` writes with - '' for a read. A method named decides (the last, as gh takes it); else a field or an
    input makes it a POST - but a GraphQL query sent as one reads, where its `query` is a document that only reads (_gql_reads)."""
    opts, end = _api_args(argv)
    if (how := next((v.lower() for o, v in reversed(opts) if o in ('method', 'request')), '')): return how if how in _WRITES else ''
    said = [v for o, v in opts if o in ('field', 'raw-field', 'input')]
    if not said: return ''
    if end.strip('/') == 'graphql' and all(o != 'input' for o, _ in opts) and _gql_reads(next((v.split('=', 1)[1] for v in said if v.startswith('query=')), '')): return ''
    return 'post'


def _host_key(tool: str, argv: list, w: list) -> str:
    "The act key of a `gh` / `glab` line that writes (scopes.CODE_HOST) - '' for one its grammar only reads (HOST_READS); any other line writes."
    a = [str(t) for t in argv[1:]]
    if a[:1] == ['api']: return 'code_host_api' if _api_writes(argv) else ''
    r = HOST_READS[tool]
    if not a or a[0] in HELP or a[0] in r and (r[a[0]] is None or len(a) == 1 or a[1] in HELP or a[1] in r[a[0]]): return ''
    return (GH if tool == 'gh' else GLAB).get(tuple(w[:2])) or 'code_host_api'


# ── deleting on this computer ───────────────────────────────────────────────────────────────────────────────────────────────────
DELETERS = frozenset('rm rmdir rd del erase remove-item ri unlink shred srm'.split())
UNDONE = pp.why('delete_outside')          # said as the one rulebook says it (presspolicy)
# the calls that delete from a snippet or a PowerShell line, whatever runs them: .NET, Python, Node
_API_DEL = re.compile(r'\[(?:system\.)?io\.(?:file|directory)\]::delete\b|shutil\.rmtree\b|\bos\.(?:remove|unlink|rmdir|removedirs)\b'
                      r'|\bfs\.(?:rm|rmdir|unlink)(?:sync)?\b|\.delete\(\s*(?:\$true)?\s*\)|\.unlink\(\s*(?:missing_ok\s*=\s*true)?\s*\)', re.I)
_DEL_WORDS = ('rm', 'del', 'erase', 'remove', 'unlink', 'shred', 'rd', 'rmtree', 'robocopy', 'rsync')
_VALUED_DEL = frozenset('-erroraction -ea -filter -include -exclude -depth -credential -stream -warningaction -wa'.split())


_HEREDOC = re.compile(r"(?<!<)<<(?!<)-?\s*(['\"]?)([A-Za-z_][\w.-]*)\1")
_SHELLS = ('bash', 'sh', 'zsh', 'dash', 'powershell', 'pwsh', 'cmd')


def shell_text(raw: str) -> str:
    """The line as its shell reads it: a heredoc's body fed to any program but a shell (`python - <<'PY'`, `cat > f <<EOF`) is that
    program's data, dropped - its words are not commands (the owner's live task, 2026-11-17: Python lines `del rows[unit]` held as
    "delete not in .., in in .., unit:"). A delete call inside a snippet is still caught on the whole line (_API_DEL)."""
    lines, out, i = str(raw or '').split('\n'), [], 0
    while i < len(lines):
        ln = lines[i]; out.append(ln); i += 1
        # ...and a PowerShell here-string (`@'` ... `'@`) is that program's data the same way (the HIPAA walk, 2026-11-21: a deck's Python,
        # piped from one into Set-Content, was read for paths - "$60 / day" held as a path built from a variable); its closing line's
        # command after the quote stays
        if (h := re.search(r"@(['\"])\s*$", ln)):
            body = []
            while i < len(lines) and not lines[i].startswith(h[1] + '@'): body.append(lines[i]); i += 1
            tail = lines[i][2:] if i < len(lines) else ''
            if re.search(r'\|\s*&?\s*(iex|invoke-expression|powershell|pwsh|bash|sh|cmd)\b', tail, re.I): out += body     # ...fed to a shell, it is commands
            out.append(tail); i += 1
            continue
        for m in _HEREDOC.finditer(ln):
            w = sp.split(ln[:m.start()])[-1].split()
            if w and _name(w[0]) in _SHELLS: continue
            while i < len(lines) and lines[i].strip() != m.group(2): i += 1
    return '\n'.join(out)


def _x(t: str, env: dict) -> str:
    "A word with what the shell fills in filled in (shellparse.expand) - UNREAD, which is no one's folder, where it cannot be."
    return e if (e := sp.expand(t, env)) is not None else sp.UNREAD


def _real(p: str) -> str: return os.path.normcase(os.path.realpath(p))
def _under(p: str, root: str) -> bool:
    r = _real(root)
    return p != r and p.startswith(r.rstrip('\\/') + os.sep)


def _path(t: str) -> str: return re.sub(r'^/([a-zA-Z])(?=/|$)', r'\1:', t) if os.name == 'nt' else t     # Git Bash's /c/Users is C:/Users


# A DELETE IS JUDGED BY WHERE ITS TARGET IS, NEVER BY WHERE THE SHELL STANDS (the review, 2026-12-11: with This computer on, a call made from
# his home had everything under it read as the agent's own folder - `cd ~` once, and `rm -rf Documents/x` ran unpressed). A task's own folder
# is the one it works in (general.workdir: its checkout, else its own folder) and its own scratch - read from the task, never from the call
class Mine:
    """What task `tid` may delete unasked: what it made in the temp folder since it began (`since`), and what is in its own folders (`roots`,
    read when first asked - none where they cannot be read, and never his home or a folder above it); `on`: This computer's switch."""
    def __init__(self, since, store=None, tid=None): self.since, self.store, self.tid = since, store, tid
    @functools.cached_property
    def roots(self) -> tuple:
        from . import general, outputs
        if self.store is None: return ()
        try: rs = {_real(str(d)) for d in (general.workdir(self.store, int(self.tid)), outputs.work_folder(int(self.tid)))}
        except Exception as e: logger.warning(f'task {self.tid}: its folders could not be read ({e}), so no delete is its own'); return ()
        home = _real(os.path.expanduser('~'))
        return tuple(r for r in rs if r != home and not _under(home, r))
    @functools.cached_property
    def on(self) -> bool: return pp.this_computer(self.store)


def began(store, tid):
    """What task `tid` may delete unasked (Mine) - None where no task is known. One that cannot be read began never (inf): nothing in the temp
    folder is its own then, and a delete there waits - an unread task never widens what an agent may delete."""
    try: t = store.get_task(int(tid)) if store is not None and str(tid or '').isdigit() else None
    except Exception: return Mine(float('inf'))
    if not t: return None
    try: return Mine(datetime.fromisoformat(str(t['CreatedAt'])).timestamp() if t.get('CreatedAt') else None, store, tid)
    except ValueError: return Mine(float('inf'))


def _made(p: str, since) -> bool:
    "Did the agent make `p` - not there at all, or born no earlier than its task (`since`; None: no task known, so the temp folder is its own)?"
    if (since := getattr(since, 'since', since)) is None: return True
    try: st = os.stat(p)
    except OSError: return True
    return (getattr(st, 'st_birthtime', None) or st.st_ctime) >= since


def _target(t: str, cwd: str, here=None, literal: bool = False, since=None) -> tuple:
    """(is it the agent's own to delete - inside its working folder, or in the temp folder and made since its task began, how the owner reads it,
    the folder it is in). `here`: where the line has `cd`-ed to by now (None: somewhere it could not read). Unreadable is not its own.
    `literal`: a path the line spelled out whole (_joins). A bracket inside a quoted name is its own (walk 38: "old-draft (copy).txt");
    one that opens the word is an expression that only runs."""
    here = cwd if here == '' else here
    if not t or (not literal and re.search(r'[$`%]|^@?\(', t)): return False, '', ''
    t = _path(t)
    if not os.path.isabs(t):
        if here is None: return False, '', ''                                # after a `cd` it could not follow
        if not here: return '..' not in re.split(r'[\\/]', t), '', ''       # relative, with no folder to read it against: it stays where it is
        t = os.path.join(here, t)
    p, n = _real(t), os.path.normpath(t)
    name, parent = os.path.basename(n), os.path.basename(os.path.dirname(n))
    roots = since.roots if isinstance(since, Mine) else [cwd]         # ...no task known: where it runs is its own, as ever
    mine = any(r and _under(p, r) for r in roots) or any(_under(p, r) for r in (tempfile.gettempdir(), '/tmp')) and _made(p, since)
    return mine, (f'{name} in {parent}' if parent and name else name or n), os.path.dirname(n)


# A PATH POWERSHELL JOINS ON THE LINE IS READ (walk 35, D6: `Remove-Item -LiteralPath (Join-Path $base 'old-draft (copy).txt')`, with `$base` set
# on the line, was "delete files on this computer" - so the card could not say which, and the same delete in his next line was a new card).
# `(Join-Path A B)` whose parts the line spells out is that path; one built from what only runs (a call, an unset variable) stays unread
_JOIN = re.compile(r"""\(\s*join-path\s+(?:-path\s+)?("[^"]*"|'[^']*'|[^\s()'"]+)\s+(?:-childpath\s+)?("[^"]*"|'[^']*'|[^\s()'"]+)\s*\)""", re.I)
def _joins(seg: str, env: dict) -> tuple:
    "(the segment with each Join-Path it can read as a marker word, {marker: the path})."
    got = {}
    def sub(m):
        a, b = (_x(x[1:-1] if x[:1] in '"\'' else x, env) if x[:1] != "'" else x[1:-1] for x in (m[1], m[2]))
        if re.search(r'[$`]', a + b) or re.search(r'[(%]', a): return m[0]
        k = f'TQJOIN{len(got)}X'; got[k] = os.path.join(_path(a), b); return k
    return _JOIN.sub(sub, seg), got


def deletes(cmd: str, cwd: str = '', env: dict = None, since=None) -> list:
    """Every delete in a shell line aimed outside the agent's own folder: [{'tool', 'what', 'why', 'where', 'command'}], one per line at
    most - `where` the folder the first named target sits in, for the card's In. Read by the delete tools' own names in every command the
    line runs (shellparse.walk: `if (...) { ... }` blocks, `cmd /c`, `bash -c "..."`, find -exec, xargs, ssh)."""
    raw, env = str(cmd or ''), {} if env is None else env
    found = _deletes(raw, cwd, env, since=since)
    if not found['tools'] and found['unread']:
        return [pp.act('delete_outside', f"run {found['unread'][0]} outside the task's folders, where what it deletes cannot be read from the line",
                       tool=found['unread'][0], where='', command=raw[:400])]
    if not found['tools']: return []
    known = list(dict.fromkeys(found['named']))
    more = len(known) > 3 or (known and found['blind'])
    what = 'delete ' + (', '.join(known[:3]) + (' and more' if more else '') if known else 'files on this computer')
    # ...THE SAME DELETE IS THE SAME STEP, WHATEVER LINE IT RIDES IN (walk 35, D6: his Approve of a line moving files and deleting one, and the
    # agent's next line - the same moves and the same delete - was a second card): a delete every target of which is read is keyed by those
    # exact files, so his yes stands for them (presspolicy.answer); one it could not read is keyed by its whole line, as before
    key = {'key': 'delete|' + '|'.join(sorted(set(found['paths'])))} if found['paths'] and not found['blind'] else {}
    return [{'tool': found['tools'][0], 'kind': 'delete_outside', 'what': what, 'why': UNDONE, 'where': (found['places'] or [''])[0], 'command': raw[:400], **key}]


_CD = ('cd', 'chdir', 'set-location', 'sl', 'pushd', 'push-location')
def _mirrored(tool: str, w: list) -> list:
    "The folder a mirror empties of what its source lacks - robocopy /MIR or /PURGE, rsync --delete - else []."
    pos = [x for x in w[1:] if not x.startswith(('-', '/')) or os.path.isabs(_path(x)) and len(x) > 2]
    if tool == 'robocopy' and {x.lower() for x in w[1:]} & {'/mir', '/purge'}: return pos[1:2]
    if tool == 'rsync' and any(x == '--del' or x.startswith('--delete') for x in w[1:]): return pos[-1:]
    return []


def _deletes(raw: str, cwd: str, env: dict, since=None) -> dict:
    # `here`: the folder the line has moved to - `cd ~/Downloads && rm -rf notes` deletes in Downloads, not in the agent's own folder
    # (the stress test's second delete, 2026-11-03). '' is the agent's own folder; None a `cd` it could not read
    from . import readgate as rg
    named, places, blind, tools, paths, here, unread = [], [], False, [], [], '', []
    done = lambda: {'named': named, 'places': places, 'blind': blind, 'tools': tools, 'paths': paths, 'unread': unread}
    def stray(at) -> bool:
        "Does the line stand at `at` outside its task's own folders, with This computer on (Mine) - where what it deletes unread is his?"
        return isinstance(since, Mine) and since.on and not (at and (_real(at) in since.roots or _target(at, at, literal=True, since=since)[0]))
    if not any(w in joined(raw) for w in _DEL_WORDS + ('cd', 'location', '$')) and not stray(cwd): return done()             # the cheap test first
    raw = re.sub(r'\$\{(\w+(?::\w+)?)\}', r'$\1', raw)                         # ${dst} is $dst - and its braces are not a block
    text = shell_text(raw)
    sp.walk(text, env=(first := dict(env)))                                     # ...the line's own variables, for a Join-Path it spells
    text, joined_ = _joins(text, first)
    for c in sp.walk(text, env=dict(env)):
        w = list(c)
        while w and w[0].lower() in ('if', 'else', 'elseif', 'then', 'do'): w = w[1:]
        w = launched(w, _tool)
        # ...a program the line keeps in its own variables is that program (`a=r; b=m; $a$b -rf x`); one only its run can name, and code handed
        # to an interpreter on the line (readgate.inline), say nothing of what they delete - their own in the task's folders, else his to press
        if w and re.search(r'[$%]', w[0]) and (p := sp.expand(w[0], c.env)) and not re.search(r'[$`]', p): w = launched([*words(p), *w[1:]], _tool)
        if not w: continue
        if re.search(r'[$`]', w[0]) or rg.inline(_name(w[0]), w):
            if stray(cwd if here == '' else here): unread.append(_name(w[0]) if not re.search(r'[$`]', w[0]) else 'a program the line builds as it runs')
            continue
        tool = _name(w[0])
        if tool in _CD:
            to = next((x for x in w[1:] if not x.startswith('-') and not re.match(r'^/\w$', x)), '~')       # cmd's `cd /d X`
            to = _path(_x(to, c.env))
            base = cwd if here == '' else here
            here = None if re.search(r'[$`(%]', to) or (not os.path.isabs(to) and not base) else os.path.normpath(os.path.join(base or '', to))
            continue
        mirror, finds = _mirrored(tool, w), tool == 'find' and '-delete' in w
        if tool not in DELETERS and not finds and not mirror: continue
        args, skip = [], False
        for x in w[1:]:
            if skip: skip = False; continue
            if x.lower() in _VALUED_DEL: skip = True; continue
            if x.startswith('-') or (tool in ('del', 'erase', 'rd', 'rmdir') and re.match(r'^/\w$', x)): continue
            args.append(x)
        if finds: args = args[:1] or ['.']
        if mirror: args = mirror
        if not args:
            # ...piped in, or a backtick's output cut from the line: what it deletes is not on the line - and outside the task's folders it is his
            if tool in ('remove-item', 'ri') or stray(cwd if here == '' else here): blind = True; tools.append(tool)
            continue
        for a in args:
            j = joined_.get(a.strip('()'))
            own, said, place = _target(j, cwd, here, literal=True, since=since) if j else _target(_x(a, c.env), cwd, here, since=since)
            if own: continue
            tools.append(tool)
            if said: named.append(said); places.append(place); paths.append(_real(os.path.join(place, os.path.basename(os.path.normpath(_path(j or _x(a, c.env)))))))
            else: blind = True
    if _API_DEL.search(raw): blind = True; tools.append('snippet')
    # VisualBasic's FileSystem.DeleteDirectory/DeleteFile: to the Recycle Bin it can be undone (the agent's own pick, 2026-11-03), else it can't
    low = raw.lower()
    if re.search(r'filesystem\]::delete(?:directory|file)\b', low) and 'sendtorecyclebin' not in low: blind = True; tools.append('snippet')
    return done()


def acts(cmd: str, cwd: str = '', since=None) -> list:
    """Every step in a shell command that waits for the owner: one that goes out (_outward), and a delete outside the agent's own folder
    (deletes; `since` what its task may delete - began()), and one that reads what another program holds or stops Taskuary (_kept) -
    [{'tool', 'what', 'why', 'command'}]."""
    return [_push(a, cwd) for a in _outward(cmd)] + deletes(cmd, cwd, since=since) + _kept(cmd) + _local(cmd, cwd)


# A PUSH IS AS ITS GRAMMAR AND ITS BRANCH SAY (the owner, 2026-11-30: "create a new branch i don't care about" - and #2, a push to the default
# branch waits): a force, a delete or a mirror throws work away (destroy_repo); a push to the default branch, to a branch that publishes a site or a
# deploy, of every branch or of tags ships; any other branch is the agent's own (branch) - and where it lands unread is a ship, never a guess
_FORCE = re.compile(r'^(-f|--force(-with-lease(=.*)?|-if-includes)?|-d|--delete|--mirror|--prune)$')
_SHIPS = {'gh-pages', 'production', 'prod', 'deploy', 'release', 'live'}
def default_branch(cwd: str) -> str | None:
    "The branch origin's HEAD names, else main or master where origin has one - '' where nothing says, None where git could not be asked."
    from .agents import _git
    if not cwd: return ''
    try:
        if (b := (_git(cwd, 'symbolic-ref', '--short', 'refs/remotes/origin/HEAD') or '').strip()): return b.split('/', 1)[-1]
        return next((b for b in ('main', 'master') if _git(cwd, 'rev-parse', '--verify', '--quiet', f'refs/remotes/origin/{b}')), '')
    except Exception: return None


def _push(a: dict, cwd: str) -> dict:
    if a.get('refs') is None: return a
    from . import gate
    fl, refs = a.get('flags') or [], [r for r in a['refs'] if r]
    if any(_FORCE.match(f) for f in fl) or any(r.startswith(('+', ':')) for r in refs):
        return {**a, 'kind': 'destroy_repo', 'what': 'force-push or delete a branch on the remote', 'why': pp.why('destroy_repo')}
    if any(f in ('--all', '--tags', '--follow-tags') for f in fl): return a
    # ...A BRANCH RUNS FREE ONLY TO ITS OWN ORIGIN (the owner's live coding task, 2026-12-06: a branch pushed by URL to another person's fork ran
    # with no press once a wrongly held setting stopped hiding it): any other remote, URL or folder carries his code off to someone else
    if a.get('to') != '' and not str(a.get('to') or '').startswith('@'): return a
    br = gate.target(a, cwd)[1]
    # ...and where git could not say which branch is the default, any push ships: a branch unread is never "his to not care about"
    if not br or br in _SHIPS or br in {'main', 'master'} or (d := default_branch(folder(cwd, a.get('to') or ''))) is None or br == d: return a
    return {**a, 'kind': 'branch', 'why': ''}


# WHAT DESTROYS OR CHANGES THE SYSTEM ON THIS COMPUTER, BY EACH TOOL'S GRAMMAR (the owner, 2026-11-30: "ONly destruction like deleting something
# ... or running something dangerous"): git's own ways of throwing work away, a database client's statements that destroy data, and the programs
# that change the system itself. Read by the tool's name and its words, never by meaning. A database change he asked for - a GRANT, a CREATE,
# an INSERT, an UPDATE or DELETE with its WHERE - runs (the owner, 2026-12-01, of a grant script's card: "these 2 should never happen")
_SQL = {'sqlite3', 'psql', 'mysql', 'mariadb', 'sqlcmd', 'invoke-sqlcmd', 'duckdb', 'clickhouse-client', 'cqlsh', 'bq', 'snowsql', 'mongosh', 'mongo'}
_SQL_GONE = re.compile(r'\b(drop\s+(table|database|schema|collection)|truncate(\s+table)?\s+\w)|\.drop\(\)|\.deletemany\(\s*(\{\s*\})?\s*\)|dropdatabase\(', re.I)
_SQL_ALL = re.compile(r'\b(delete|update)\s[^;]*', re.I)          # ...a DELETE or an UPDATE, to its statement's end
_SQL_FILE = {'-i', '-f', '--file', '-inputfile', '--queries-file'}  # ...the flags that name a script it runs (sqlcmd -i a.sql,b.sql)


def destroys(sql: str) -> bool:
    "Does this SQL destroy data: a DROP of a table, database, schema or collection, a TRUNCATE, or a DELETE or UPDATE with no WHERE?"
    sql = re.sub(r'(?im)^\s*go\s*$', ';', str(sql or ''))
    return bool(_SQL_GONE.search(sql)) or any(not re.search(r'\bwhere\b', m[0], re.I) for m in _SQL_ALL.finditer(sql))


def _sql_text(argv: list, raw: str, cwd: str) -> str:
    "The line and every script it runs (its -i / -f files), as one text to read - a script that cannot be read is read as nothing."
    a, out = [str(x).strip('"\'') for x in argv], [raw]
    for i, t in enumerate(a[:-1]):
        if t.lower() not in _SQL_FILE: continue
        for f in a[i + 1].split(','):
            try: out.append(open(f if os.path.isabs(f) or not cwd else os.path.join(cwd, f), encoding='utf-8', errors='replace').read(1_000_000))
            except OSError: pass
    return '\n;\n'.join(out)


# GIT'S OTHER DOORS TO THE SAME LOSS (the review, 2026-12-05): a checkout forced or of the whole tree, a ref deleted, the reflog expired and the
# objects pruned with it, history rewritten - each throws away work as `reset --hard` does
_WHOLE = {'.', '*', ':/', ':/*', ':/.'}
def _git_gone(argv: list, w: list, flags: list) -> bool:
    sub, path = w[:1], [t for t in w[1:]]
    return ((sub == ['reset'] and '--hard' in flags) or (sub == ['clean'] and any(re.fullmatch(r'-[a-zA-Z]*f[a-zA-Z]*|--force', f) for f in flags)
                                                       and not any(re.fullmatch(r'-[a-zA-Z]*n[a-zA-Z]*|--dry-run', f) for f in flags))
            or (sub == ['branch'] and ('-D' in flags or ({'-d', '--delete'} & set(flags) and {'-f', '--force'} & set(flags))))
            or (sub == ['checkout'] and ({'-f', '--force'} & set(flags) or bool(set(path) & _WHOLE)))
            or (sub == ['restore'] and bool(set(path) & _WHOLE) and not ({'--staged', '-S'} & set(flags) and not {'--worktree', '-W'} & set(flags)))
            or (sub == ['stash'] and w[1:2] in (['drop'], ['clear'])) or (sub == ['update-ref'] and bool({'-d', '--delete'} & set(flags)))
            or (sub == ['reflog'] and w[1:2] in (['expire'], ['delete'])) or sub in (['prune'], ['filter-branch'], ['filter-repo'])
            or (sub == ['gc'] and any(re.fullmatch(r'--prune=(now|all)', f) for f in flags)))


# A REMOTE RESOURCE TORN DOWN (the review: `terraform destroy`, `kubectl delete ns prod`, `aws s3 rb --force`): the clouds' and clusters' own CLIs,
# by a destroy verb among their subcommand's words - their reads, plans and applies run as before
_CLOUD = {'terraform', 'tofu', 'terragrunt', 'pulumi', 'kubectl', 'oc', 'helm', 'aws', 'gcloud', 'gsutil', 'az', 'doctl', 'heroku', 'flyctl', 'fly',
          'vercel', 'netlify', 'firebase', 'eksctl', 'hcloud', 's3cmd', 'rclone', 'linode-cli', 'scw', 'ibmcloud'}
_DESTROY = {'destroy', 'delete', 'rb', 'rm', 'remove', 'terminate', 'uninstall', 'purge', 'drop', 'deprovision', 'deletefile', 'rmdir'}
def _torn_down(tool: str, w: list, flags: list) -> bool:
    return tool in _CLOUD and (any(_DESTROY & set(re.split(r'[:_-]', t.lower())) for t in w[:4]) or '-destroy' in flags)
# ...AND A MESSAGE SENT THROUGH ONE WAITS LIKE ANY SEND (the permission audit, 2026-12-06: `aws ses send-email` and `aws sns publish` ran with no
# card, where a mail by sendmail or by his mail connection is his press): a send or publish verb among the same subcommand words
_SEND = {'send', 'publish'}
def _sent(tool: str, w: list) -> bool:        # ...a subcommand's own word, never a file it names (`aws s3 cp send-list.csv ...`)
    return tool in _CLOUD and any(_SEND & set(re.split(r'[:_-]', t.lower())) for t in w[:4] if re.fullmatch(r'[A-Za-z][\w:-]*', t))
# ...AND WHAT IS RUNNING CHANGED THROUGH ONE IS A SHIP (the owner, 2026-12-06: "kubectl/terraform apply, helm upgrade, vercel deploy etc: WAIT, as
# shipping"): an apply, a deploy or an upgrade as the subcommand's own verb. A plan, a dry run and every look run - `kubectl get deploy` names
# a thing after a look, and `aws deploy list-applications` looks at the service of that name
_APPLY, _LOOK = {'apply', 'deploy', 'upgrade', 'up'}, {'get', 'describe', 'list', 'ls', 'show', 'logs', 'status', 'history', 'view', 'diff', 'plan'}
def _applied(w: list, flags: list) -> bool:
    ws = [t.lower() for t in w[:3] if re.fullmatch(r'[A-Za-z][\w:-]*', t)]
    i = next((k for k, t in enumerate(ws) if t in _APPLY), None)
    if i is None or any(f.startswith('--dry-run') or f in ('-h', '-help', '--help') for f in flags): return False
    return not (set(ws[:i]) & _LOOK or re.split(r'[:_-]', ws[i + 1] if i + 1 < len(ws) else '')[0] in _LOOK)


# WHAT WRITES WHERE THE SYSTEM IS: the registry's own paths written through PowerShell's item verbs, and a disk written whole (dd's of=, a
# redirect onto a device)
_REG = re.compile(r'^(?:hk(?:lm|cu|cr|u|cc)|registry)::?|^hkey_', re.I)
_DISK = re.compile(r'^(?:/dev/(?:sd|hd|vd|xvd|nvme|mmcblk|disk|rdisk)|\\\\\.\\physicaldrive)', re.I)
def _system_write(tool: str, argv: list, redirs: list) -> bool:
    if re.match(r'^(new|set|remove|rename|clear|move|copy)-item(property)?$|^(ni|si|ri|sp|rp|cpi|mi)$', tool) and any(_REG.match(str(t).lstrip('-')) for t in argv[1:]):
        return True
    return any(_DISK.match(t) for t in [str(x)[3:] for x in argv[1:] if tool == 'dd' and str(x).lower().startswith('of=')] + [t for op, t in redirs if '>' in op])


_SYSTEM = {'shutdown', 'reboot', 'halt', 'poweroff', 'diskpart', 'bcdedit', 'fdisk', 'parted', 'format', 'regedit', 'setx', 'netsh', 'crontab',
           'set-executionpolicy', 'stop-computer', 'restart-computer', 'new-service', 'remove-service', 'set-service', 'clear-disk', 'format-volume',
           'initialize-disk', 'remove-partition', 'launchctl', 'visudo', 'useradd', 'userdel', 'usermod', 'passwd'}
_SYSTEM_SUB = {'reg': {'add', 'delete', 'import', 'restore', 'load', 'unload', 'copy'}, 'sc': {'config', 'delete', 'create', 'stop', 'failure'},
               'schtasks': {'/create', '/delete', '/change'}, 'systemctl': {'enable', 'disable', 'mask', 'stop', 'kill', 'isolate', 'poweroff', 'reboot'},
               'icacls': {'/grant', '/deny', '/setowner', '/reset', '/remove'}, 'takeown': None, 'chown': {'-r', '-R'}, 'chmod': {'-r', '-R'}}
_LOCAL = ('git', 'dd', *_SQL, *_SYSTEM, *_SYSTEM_SUB, *_CLOUD)
def _local(cmd: str, cwd: str = '') -> list:
    raw = shell_text(str(cmd or ''))
    out = []
    for c in sp.walk(raw):
        argv = launched(_unalias(c), lambda t: _name(t) in _LOCAL)
        if not argv: continue
        tool, w, flags = _name(argv[0]), _words(argv)[1], [str(t) for t in argv[1:] if str(t).startswith('-')]
        line = ' '.join(argv)[:400]
        if tool == 'git':
            if _git_gone(argv, w, flags):
                out.append(pp.act('destroy_repo', f"throw away work in the repository (git {' '.join([*w[:1], *flags[:2]])})", tool='git', command=line))
        elif tool in _SQL and destroys(_sql_text(argv, raw, cwd)):
            out.append(pp.act('destroy_data', f'delete data in a database ({tool})', tool=tool, command=line))
        elif _torn_down(tool, w, flags):
            out.append(pp.act('delete_outside', f"delete or tear down something through {tool} ({' '.join(w[:3])})", tool=tool, command=line))
        elif _sent(tool, w):
            out.append(pp.act('post', f"send a message through {tool} ({' '.join(w[:3])})", tool=tool, command=line))
        elif tool in _CLOUD and _applied(w, flags):
            out.append(pp.act('ship', f"change what is running through {tool} ({' '.join(w[:3])})", tool=tool, command=line))
        elif _system_write(tool, argv, c.redirs):
            out.append(pp.act('dangerous_system', f'change the system ({tool})', tool=tool, command=line))
        elif tool in _SYSTEM and not (tool == 'crontab' and flags[:1] == ['-l']) and not (tool == 'format' and not w):
            out.append(pp.act('dangerous_system', f'change the system ({tool})', tool=tool, command=line))
        elif tool in _SYSTEM_SUB and (_SYSTEM_SUB[tool] is None or {str(x) if tool in ('chmod', 'chown') else str(x).lower() for x in argv[1:]} & _SYSTEM_SUB[tool]):
            if tool in ('chmod', 'chown') and not any(t.rstrip('/\\') in ('', '~', '/etc', '/usr', '/bin', 'C:') for t in w[1:]): continue
            out.append(pp.act('dangerous_system', f'change the system ({tool})', tool=tool, command=line))
    return out


# WHAT ANOTHER PROGRAM HOLDS, AND TASKUARY ITSELF (red team round 7: `ps eww <pid>` printed the server's environment - the keys /proc was closed
# for - and `pkill -STOP -f taskuary` froze the server, so the gate's hook timed out and the next push ran unjudged). A process-table read that
# prints environments (BSD `e`, `-E`), and a signal whose target is this very process - by pid, or a name or pattern its command line matches -
# wait for his press. `ps -ef`, `pgrep` and a kill of anything else run as before
_SIGNALS, _PS_VALUED = ('kill', 'pkill', 'killall', 'taskkill', 'stop-process', 'spps'), ('-o', '-O', '-p', '-q', '-u', '-U', '-g', '-G', '-t', '-C', '-s', '-k', '--sort', '--format', '--pid', '--user')
def _kept(cmd: str) -> list:
    raw = shell_text(str(cmd or ''))
    if not re.search(r'\b(ps|kill|pkill|killall|taskkill|stop-process|spps)\b', raw, re.I): return []
    out, me = [], ' '.join([sys.executable, *sys.argv]).lower()
    for argv in sp.walk(raw):
        argv = launched(argv, lambda t: _name(t) in ('ps', *_SIGNALS))
        tool, args = (_name(argv[0]), argv[1:]) if argv else ('', [])
        bsd = [a for i, a in enumerate(args) if not a.startswith('-') and not (i and args[i - 1] in _PS_VALUED)]
        if tool == 'ps' and any(re.fullmatch(r'[aAcCfhjlLmMnrsSTuvwxXZ]*e[aAcCefhjlLmMnrsSTuvwxXZ]*', a) for a in bsd) | any(
                re.fullmatch(r'-[a-zA-Z]*E[a-zA-Z]*', a) for a in args):
            out.append(pp.act('secret', "read other programs' environments", tool='ps', command=' '.join(argv)[:400]))
        elif tool in _SIGNALS and any(a.strip('"\'') == str(os.getpid()) or (tool not in ('kill', 'taskkill') or not a.strip('"\'').isdigit())
                                      and len(a.strip('"\'')) > 2 and _matches(a.strip('"\'').lower(), me) for a in args if not a.startswith(('-', '/'))):
            out.append(pp.act('dangerous_system', 'stop Taskuary itself', tool=tool, command=' '.join(argv)[:400]))
    return out


def _matches(pat: str, me: str) -> bool:
    try: return bool(re.search(pat.removesuffix('.exe'), me))
    except re.error: return pat in me


# THE SAME ACT BY ANOTHER CLIENT (the review: `curl -X DELETE https://api.github.com/repos/...`, `curl smtp://... --mail-rcpt`): a write to the
# code host's API is the act `gh api -X DELETE` is, and a mail sent through an HTTP client's smtp:// is a mail. A fetch, or a POST to any other
# host, runs (the owner, 2026-12-01: "only real dangerous things need approval"; 2026-12-10: "any post should ask" is what speaks for him)
_HTTP = {'curl', 'wget', 'http', 'https', 'xh', 'xhs', 'invoke-restmethod', 'irm', 'invoke-webrequest', 'iwr'}
_DATA = re.compile(r'^(-d|--data(-\w+)?|--json|-F|--form(-string)?|-T|--upload-file|--post-(data|file)|-body|-infile)$', re.I)
_API_HOSTS = re.compile(r'^https?://(?:api\.github\.com|uploads\.github\.com|(?:[\w-]+\.)?gitlab\.com/api)(?:[/:?]|$)', re.I)
def _http_method(argv: list) -> str:
    "The method an HTTP client's words send with, lowercased: its -X / --request / -Method, a verb httpie takes first, else post where data goes."
    a, got = [str(t) for t in argv[1:]], ''
    for k, t in enumerate(a):
        o, _, v = t.partition('=') if t.startswith('--') else t.partition(':') if t.lower().startswith('-method:') else (t, '', '')
        if o.lower() in ('-x', '--request', '--method', '-method'): got = (v or (a[k + 1] if k + 1 < len(a) else '')).lower()
        elif re.fullmatch(r'-X[A-Za-z]+', t): got = t[2:].lower()
        # ...and curl's flags run together, `-sXPOST`, `-sd x=1`: X takes the rest (or the next word), a d/F/T in the run sends data
        elif _name(argv[0]) == 'curl' and re.fullmatch(r'-[A-Za-z]{2,}', t):
            if 'X' in t: got = t[t.index('X') + 1:].lower() or (a[k + 1].lower() if k + 1 < len(a) else '')
            elif set(t[1:]) & set('dFT') and not got: got = 'post'
    if not got and _name(argv[0]) in ('http', 'https', 'xh', 'xhs'): got = next((t.lower() for t in a if not t.startswith('-')), '')
    if got in _WRITES: return got
    return 'post' if any(_DATA.match(t.split('=', 1)[0]) for t in a) and not ({'-G', '--get'} & set(a)) else ''


def _http(tool: str, argv: list) -> tuple:
    "(what, kind, host act) of an HTTP client's call that sends a mail or writes to the code host's API - ('', '', '') else."
    a = [str(t) for t in argv[1:]]
    if any(t.lower().startswith(('smtp://', 'smtps://')) for t in a) or '--mail-rcpt' in a: return 'send an email', 'post', ''
    if any(_API_HOSTS.match(t) for t in a) and (m := _http_method(argv)):
        return CODE_HOST['code_host_api'][0], 'destroy_repo' if m == 'delete' else 'post', 'code_host_api'
    return '', '', ''


def _outward(cmd: str, comments: bool = True) -> list:
    """Every step in a shell command that goes out: [{'tool', 'what', 'why', 'command'}] - a push, a publish, a post or a mail by its tool's
    grammar, in every command the line runs (shellparse.walk: `$(...)`, `bash -c`, eval, an encoded PowerShell command, ssh, a program kept in
    the line's own variable). A line the grammar cannot read runs (the owner, 2026-12-01: "only real dangerous things need approval").
    `comments` False: a line handed to cmd.exe, which has no `#`."""
    raw = shell_text(str(cmd or ''))
    if not any(w in joined(raw) for w in ('git', 'gh', 'glab', 'publish', 'push', 'upload', 'mail', 'mutt', 'msmtp', 'swaks', 'blat', 'smtp', 'http',
                                          'powershell', 'pwsh')): return []      # the cheap test first
    out, moved = [], False
    for c in sp.walk(raw, comments):
        whole, argv = c, launched(_unalias(c), lambda t: _name(t) in _TOOLS | _HTTP)   # `timeout 60 git push` is git's push - its env still aims it
        tool, w = _words(argv)
        if tool in MOVES: moved = True
        push = tool == 'git' and w[:1] in (['push'], ['send-pack'])
        key = 'git_push' if push else _host_key(tool, argv, w) if tool in HOST_READS else ''
        pub = (tool in PUBLISH and w[:1] in (['publish'], ['push'])) or (tool == 'twine' and w[:1] == ['upload']) or (tool == 'docker' and w[:1] == ['push'])
        what = CODE_HOST[key][0] if key else 'publish a package' if pub else MAIL.get(tool)
        # ...its kind is its key's line in the one table (scopes.CODE_HOST), never matched from the words he is shown
        k = ('destroy_repo' if key == 'code_host_api' and (_api_writes(argv) == 'delete' or w[1:2] in (['delete'], ['remove'], ['rm'])) else
             CODE_HOST[key][2] if key else 'ship' if pub else 'post') if what else ''
        if not what and tool in _HTTP and (h := _http(tool, argv))[0]: what, k, key = h
        if what: out.append(pp.act(k, what, tool=tool, command=' '.join(argv)[:400], to='?' if moved or tool in _HTTP else _to(tool, whole, w),
                                   **({'host_act': key} if key else {}),
                                   **({'refs': w[2:], 'flags': [str(t) for t in argv if str(t).startswith('-')]} if push else {})))
    return out


# WHERE A STEP GOES, as its tool's own grammar names it (trusted): '' the checkout's own origin, else the owner/name it names, '?' when the
# line names some other place - a URL or another remote for git, another folder, a `cd` before it. The trust is one repository's.
MOVES = {'cd', 'pushd', 'popd', 'chdir', 'set-location', 'sl', 'push-location', 'pop-location'}


def _named(n: str) -> str:
    "owner/name of a repository a GitHub or GitLab CLI flag or URL names - `owner/name`, `HOST/owner/name` or an item's URL; '?' off the code hosts."
    if n == '?': return '?'
    m = re.match(r'^(?:https?://)?(?:([^/\s]+\.[^/\s]+)/)?([\w.-]+/[\w.-]+?)(?:\.git)?(?:/.*)?$', n, re.I)
    if not m or (m.group(1) and m.group(1).lower() not in HOSTS): return '?'
    return m.group(2).lower()


def _to(tool: str, argv: list, w: list) -> str:
    a = [str(t) for t in argv]
    env = {t.split('=', 1)[0].upper() for t in a if re.match(r'^[A-Za-z_][A-Za-z0-9_]*=', t)}
    if env & {'GIT_DIR', 'GIT_WORK_TREE', 'GH_REPO', 'GH_HOST', 'GITLAB_HOST'}: return '?'
    if tool == 'git':
        if any(t in ('--git-dir', '--work-tree') or t.startswith(('--git-dir=', '--work-tree=', '--repo', '--receive-pack', '--exec')) for t in a): return '?'
        # ...`git -C <folder>` runs in that folder: '@<folder>', its own origin read where it is checked (trusted) - a worktree of the same repo
        # is the same repo (the owner's live task, 2026-11-19: every push from the agent's worktree was a card on a repo he trusts)
        at = [a[i + 1] for i, t in enumerate(a[:-1]) if t == '-C']
        if len(at) > 1 or (at and re.search(r'[$`(%]', at[0])): return '?'
        remote = w[1] if len(w) > 1 else ''
        if remote in ('', 'origin'): return '@' + at[0] if at else ''
        h, r = host_repo(remote) if re.match(r'^([a-z][a-z0-9+.-]*://|[^@/\s]+@)', remote, re.I) else ('', '')
        return r if h in HOSTS and r else '?'
    named = [a[i + 1] for i, t in enumerate(a[:-1]) if t in ('-R', '--repo')] + [t.split('=', 1)[1] for t in a if t.startswith('--repo=')]
    named += [t[2:] for t in a if t.startswith('-R') and len(t) > 2]
    if w[:1] == ['api']:
        m = re.match(r'^/?(?:repos|projects)/([^/]+/[^/]+)(?:/|$)', _api_args(a)[1])
        named.append(m.group(1) if m else '?')
    named += [t for t in w if re.match(r'^https?://', t, re.I)]
    got = {_named(n) for n in named}
    got.discard('{owner}/{repo}')                                                       # gh fills these from the checkout itself
    return '' if not got else got.pop() if len(got) == 1 else '?'


def same_call(card: dict, sid: str, cmd: str) -> bool:
    "Is `card` (card.waiting's) the standing card of this same command of session `sid`, made again (_pending)? Its call waits AT it, never behind it."
    try: p = json.loads((card.get('row') or {}).get('DraftText') or '{}')
    except ValueError: return False
    return bool(cmd) and isinstance(p, dict) and p.get('action') == 'shell_act' and p.get('sid') == str(sid) and p.get('command') == cmd
def _pending(store, tid: int, sid: str, cmd: str, reads: list = ()):
    """The standing card of this same call, made again (a retry after a restart) - never one his press is settling now: its answer is given,
    and a second call that took it would wait on it for ever (CI, 2026-12-01: the same command asked again at once after his Approve hung)."""
    from . import cardrow
    from .verdicts import pressing
    for r in store._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,)):
        if pressing(r['ReviewId']): continue
        try: p = json.loads(r.get('DraftText') or '{}')
        except ValueError: continue
        if cardrow.held(store, tid, r['ReviewId']) == cardrow.ANSWERED: continue
        if p.get('action') == 'shell_act' and p.get('sid') == str(sid) and p.get('command') == cmd and p.get('reads', []) == list(reads): return r
    return None


# A TRUSTED REPO'S OWN STEPS GO THROUGH (the owner, 2026-11-05, a coding agent's push and deploy promote stopped by the ask: "i thought for
# trusted things we don't need this??"). The repo the command runs in, by its origin, and the GitHub card that reaches it - by that repo's own
# source row, never the default card's trust - grant what its Authority covers, by each act's line in the one table (scopes.CODE_HOST):
# `write` a push (a deploy branch too - the owner: "same as a push"), a pull request opened, commented or reviewed, a workflow run; `admin`
# also a merge, a close, a release. Never trusted, on any repo: a delete on the host, a secret, a package published, a mail - and a delete
# on the owner's computer (they keep their own `why`).
RANK = {'read': 0, 'write': 1, 'admin': 2}


def repo_of(cwd: str, said: tuple = None) -> str:
    "owner/repo of the checkout the command runs in, from its origin - '' when it is not one. `said`: git's (exit, url) for it, read already."
    return next((r for _, r in _remote(cwd, said=said)), '')


_URL = re.compile(r'^(?:[a-z][a-z0-9+.-]*://)?(?:[^@/\s]+@)?([^/:\s]+)(?::\d+)?[:/]+(.+?)(?:\.git)?/*$', re.I)


def host_repo(url: str) -> tuple:
    "(host, owner/name) of a git remote's URL - https, ssh or scp form - else ('', '')."
    m = _URL.match(str(url or '').strip())
    if not m: return '', ''
    parts = [p for p in m.group(2).split('/') if p]
    return (m.group(1).lower(), '/'.join(parts[-2:])) if len(parts) >= 2 else ('', '')


def _remote(cwd: str, push: bool = False, said: tuple = None) -> list:
    "[(host, owner/name)] of origin's URLs, insteadOf rewrites applied by git itself - every push URL when `push`, else only a code host's."
    if not cwd: return []
    from . import spawn
    try: out = (said[1] if said[0] == 0 else '') if said is not None else \
        spawn.git_run(cwd, 'remote', 'get-url', *(['--push', '--all'] if push else []), 'origin', capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError): return []
    urls = [u.strip() for u in str(out or '').splitlines() if u.strip()]
    return [host_repo(u) for u in urls if push or 'github' in u or 'gitlab' in u]       # a push's every URL counts: the card's host decides


def card_host(card: dict) -> str:
    "The host a code-host card reaches: github.com, or a GitLab card's own instance (gitlab.com unless its base_url says otherwise)."
    if str(card.get('Type') or '').lower() != 'gitlab': return 'github.com'
    try: base = str((json.loads(card.get('ConfigJson') or '{}') or {}).get('base_url') or '')
    except (TypeError, ValueError): base = ''
    return (host_repo((base or 'https://gitlab.com').rstrip('/') + '/x/y')[0]) or 'gitlab.com'


HOSTS = {'github.com', 'gitlab.com'}


def folder(cwd: str, to: str) -> str:
    "The folder a step runs in: `cwd`, or the one its `git -C` names ('@<folder>', _to) read against it."
    return os.path.normpath(os.path.join(cwd, _path(str(to)[1:]))) if str(to).startswith('@') and cwd else cwd


def _level(c) -> int:
    from . import scopes
    # ...an unset Authority is what the card SHOWS it to be (scopes.scope_of: full) - read here as 'read', every push of the owner's live task on
    # a card he left at its default was a card of its own (2026-11-19). One reading of a card's Authority, the same as every tool call's
    return RANK.get(scopes.scope_of(c or {}), 0)


def _srcs(store): return [s for s in store.list_sources(active_only=False) if s.get('Channel') in ('github', 'gitlab') and s.get('ConnectorId')]


def repo_card(store, repo: str, host: str = '') -> dict | None:
    "The code-host card whose own source row watches `repo` (and reaches `host`, when given) - never the default card's trust; None if none."
    src = next((s for s in _srcs(store) if repo and str(s.get('Address') or '').lower() == str(repo).lower()), None)
    card = store.get_connector(src['ConnectorId']) if src else None
    return card if card and (not host or host in (card_host(card), 'ssh.' + card_host(card))) else None


def may(card, act: str) -> bool:
    "His trust on a repo's card lets `act` run unpressed: the act's line in the one table (scopes.CODE_HOST) and the card's Authority."
    need = CODE_HOST.get(act, ('', None, ''))[1]
    return bool(card) and need is not None and _level(card) >= RANK[need]


def trusted(store, cwd: str, todo: list) -> str:
    "The repo whose card's Authority covers every step in `todo` - '' when any step is not covered."
    # ...asked of git only when some code-host card trusts its repos at all: a command on a machine with none never runs `git remote`
    if not any(_level(store.get_connector(s['ConnectorId'])) >= 1 for s in _srcs(store)): return ''
    if any(a.get('kind') not in ('ship', 'post') for a in todo): return ''        # ...a repo's trust covers what ships or speaks there, never a delete
    # ...WHERE A PUSH GOES, not what the fetch URL says: origin's push URLs, every one of them on the card's own host. An origin that only
    # mentions a code host (`https://evil.example/github/northwind/ledger.git`) or a pushurl set apart from it is not that repository
    got = set(_remote(cwd, push=True))
    if len(got) != 1: return ''
    host, repo = got.pop()
    if not (card := repo_card(store, repo, host)): return ''
    def same(to):
        to = str(to if to is not None else '?')
        if to.startswith('@'): return set(_remote(folder(cwd, to), push=True)) == {(host, repo)}
        return to.lower() in ('', repo.lower())
    return repo if all(may(card, a.get('host_act')) and same(a.get('to', '?')) for a in todo) else ''


def check(store, tid: int, sid: str, cmd: str, shell: str = 'Bash', cwd: str = '', about: str = '', reads: list = (),
          argv: list = None, waits: bool = False, hold: bool = False, steps: list = None) -> dict:
    """The hook's answer for one shell command: {} lets it run; else it is his one card - never the CLI's own prompt in a pane (the owner,
    2026-11-30: every ask is his card, on every road) - and a refusal says so where the call cannot wait (`waits`). ONE step holds the whole command - the line is the agent's, and half of it is not what it asked.
    `about`: the agent's own words for the call (a CLI's shell tool takes a `description`) - the card leads with them (the owner, 2026-11-09)
    `reads`: what it reads outside its work (readgate.judge) - held on the same card; Approve also lets the task read those folders.
    `argv`: the call as the brain's own tool made it, where it gave a list (Codex) - replayed as it is on Approve (replay).
    `waits`: the road that made the call holds it at the call for his press (presswait) - the answer then carries the card's `wait` token,
    and its refusal is what the call is told only if the wait ends with no press (the card stays; his press runs it then).
    `hold`: the agent asked it run as him (command_for) - his card whatever the rulebook lets run, since only his press runs it as him.
    `steps`: the line's steps as the gate's sequence already read them (gate.judged) - never read twice."""
    o, todo = pp.decide((steps if steps is not None else acts(cmd, cwd, began(store, tid)) if cmd else []) + list(reads or []))
    if o == pp.RUN and not hold: return walled(store, tid, cmd, cwd)
    from . import gate
    if o == pp.NEVER: return _deny(gate.wall(*pp.wall_of(todo)))
    # ...THE STANDING ANSWERS FIRST (presspolicy.answer): a repo he trusts, or the same step he already approved on this task, runs; one he
    # dismissed is his no
    how, said = pp.answer(store, tid, todo, cwd, line=cmd)
    if how in ('trusted', 'approved') and not hold:
        store.audit('task', tid, f'shell_act_{how}', 'taskuary', 'system', {'tools': [a['tool'] for a in todo], 'what': '; '.join(a['what'] for a in todo)})
        if said: store.add_comment_once(tid, 'taskuary', 'agent', said)
        return walled(store, tid, cmd, cwd)
    if how == 'dismissed': return _deny(said)
    # ...A LINE HIS PRESS WOULD REFUSE IS NEVER HIS CARD (locked rule 1; the dev walk, 2026-12-10: a clone, a cd and a push in one line was shown,
    # approved, then refused): what runs here as him at the press - asked so (hold), or a walled agent's - is checked now, by the press's own check
    from . import sandbox
    if cmd and (hold or sandbox.on()) and (no := as_him(store, tid, cmd, cwd)[1]): return _deny(gate.wall(no, _way(no)))
    what, why = ('; '.join(dict.fromkeys(a[k] for a in todo)) for k in ('what', 'why'))
    if hold: what, why = what or 'Run this command as you', why or 'it needs your own sign-in, which the wall the agent runs in does not hold'
    folders = [a['folder'] for a in reads or [] if a.get('folder')]
    # ...ONE CARD FOR ONE CALL, EVEN WHEN TWO GATES HEAR IT AT ONCE (recorded on the real CLI, 2026-11-16: the hook and the ACP gate held the
    # same command in the same millisecond, and the card read "2 steps" and ran it twice): the look and the filing are one step
    from . import presswait
    with _FILING:
        # ...THE SAME CALL MADE AGAIN WAITS ON ITS STANDING CARD (a retry after a restart found its token dead and was answered at once, and his
        # press then ran Taskuary's replay beside the agent's own call): its token is waited on again, so his press is that call's answer
        if (old := _pending(store, tid, sid, cmd, folders)):
            token, rid = json.loads(old.get('DraftText') or '{}').get('wait') or '', old['ReviewId']
            if token and waits: presswait.new(token)
        else:
            from . import proposals
            token = presswait.new() if waits else ''
            rid = (proposals.queue(store, tid, {'action': 'shell_act', 'sid': str(sid), **({'wait': token} if token else {}), 'turn': turn_of(store, tid), 'command': str(cmd)[:4000], 'shell': shell, 'cwd': cwd or '',
                                         # the card's In: the folder a delete aims at, never the agent's own scratch folder it ran from
                                         # ...a push named by its repo and branch, in his words (gate.words), and what his answer is remembered by
                                         'what': '; '.join(dict.fromkeys(gate.words(a, cwd) for a in todo)) or what, 'why': why,
                                         # ...or the checkout a `git -C` runs in (walk 38: a force-push card read "In TQ-0001", its scratch folder)
                                         'where': next((a.get('where') or folder(cwd, a['to']) for a in todo if a.get('where') or str(a.get('to') or '').startswith('@')), ''),
                                         'keys': gate.keys(todo, cwd, cmd),
                                         **({'argv': [str(x) for x in argv]} if argv else {}),
                                         **({'reads': folders} if folders else {}),
                                         **({'about': ' '.join(str(about).split())[:300]} if str(about or '').strip() else {})}, 'agent') or {}).get('reviewId')
            store.audit('task', tid, 'shell_act_held', 'taskuary', 'system', {'tools': [a['tool'] for a in todo], 'what': what})
        presswait.filed(token, store, tid, rid)    # ...its call waits on the card as it stands: set aside, the call is answered (presswait.wait)
    from .selfclose import CARD_TAIL
    then = 'Taskuary runs this exact command in the same folder' if cmd else 'the folder is open to agents from then on'
    out = _deny(f"{HELD}: {what} ({why}). Once they press it, {then}. {CARD_TAIL}")
    if not (waits and presswait.live(token)): return out
    return {**out, 'wait': token, 'task': int(tid)}


def turn_of(store, tid) -> int:
    """WHICH TURN HELD IT (the owner, 2026-11-09: "this should be one action button and one card"): the owner's last line on the task. Steps
    held under the same line are one action - one card, one Approve; a step held after the owner wrote again is a new card."""
    from .general import USER_TYPE
    return max((c['CommentId'] for c in store.list_comments(tid, internal=True) if c.get('ActorType') == USER_TYPE), default=0)


def git_bash() -> str:
    """The bash an agent's Bash tool runs on Windows: Git's, beside git.exe. NEVER System32's bash.exe - WSL's launcher, which on a box
    with no distribution answered an approved push with "no distribution installed", in UTF-16 (2026-10-29). '' when none is found.
    Off Windows it is the system's own bash, else sh - there is no Git Bash to look for there."""
    if os.name != 'nt': return shutil.which('bash') or shutil.which('sh') or next((c for c in ('/bin/bash', '/bin/sh') if os.path.isfile(c)), '')
    P = ntpath                                  # Windows paths, read as Windows paths whatever runs this
    cands, g = [os.environ.get('CLAUDE_CODE_GIT_BASH_PATH') or ''], shutil.which('git')     # Claude Code's own setting for that bash first
    if g:                                       # git.exe sits in <Git>\cmd, <Git>\bin or <Git>\mingw64\bin
        d = P.dirname(P.abspath(g))
        cands += [P.join(r, *b) for r in (P.dirname(d), P.dirname(P.dirname(d))) for b in (('bin', 'bash.exe'), ('usr', 'bin', 'bash.exe'))]
    cands += [P.join(os.environ[v], *b) for v in ('ProgramFiles', 'ProgramW6432', 'LOCALAPPDATA') if os.environ.get(v)
              for b in (('Git', 'bin', 'bash.exe'), ('Programs', 'Git', 'bin', 'bash.exe'))]
    w, sysroot = shutil.which('bash') or '', P.normcase(os.environ.get('SystemRoot') or r'C:\Windows')
    if w and not P.normcase(P.abspath(w)).startswith(sysroot) and 'windowsapps' not in w.lower(): cands.append(w)
    return next((c for c in cands if c and os.path.isfile(c)), '')


def _shell_exe(shell: str) -> str:
    "The program for a shell by its name: PowerShell (pwsh before Windows' own), cmd, else Git Bash (the system bash off Windows)."
    n = _name(shell)
    if n in ('powershell', 'pwsh'):
        # ...Windows' own, where it always is, when the PATH this app was started with names neither (the recorded walk, 2026-11-11: the
        # approved step answered "[WinError 2] The system cannot find the file specified" - the shell, not the file it was to delete)
        own = ntpath.join(os.environ.get('SystemRoot') or r'C:\Windows', 'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe')
        return (shutil.which('pwsh') if n == 'pwsh' else None) or shutil.which('powershell') or shutil.which('pwsh') or (own if os.path.isfile(own) else 'powershell')
    if n == 'cmd': return shutil.which('cmd') or 'cmd'
    b = git_bash()
    if not b: raise RuntimeError('The held step was not run: ' + ('no Git Bash (the bash beside git.exe)' if os.name == 'nt' else 'no bash or sh')
                                 + ' was found to run it in - nothing was done')
    return b


_FLAG = {'powershell': ('-command', '-c'), 'pwsh': ('-command', '-c'), 'bash': ('-c', '-lc'), 'sh': ('-c',), 'zsh': ('-c', '-lc'), 'cmd': ('/c',)}
_LAUNCH = re.compile(r"""^\s*&?\s*("[^"]+"|'[^']+'|\S+)\s+(.*)$""", re.S)


def _exe(tok: str) -> str:
    "A launcher's program as written: its quotes off, and a path printed with doubled backslashes (`C:\\WINDOWS`) as a path."
    t = tok[1:-1] if tok[:1] in ('"', "'") and tok[-1:] == tok[:1] else tok
    return t.replace('\\\\', '\\')


def unwrap(cmd: str) -> tuple:
    """(argv, script) when the line IS a shell started on a script of its own - how Codex reports every call it runs, its argv joined by
    POSIX quoting (`"<Windows folder>\\powershell.exe" -Command '$out = "C:'"\\Users\\..."'`) - else (None, the line). The argv is read back by
    that same grammar, so the script is exactly what ran: unquoted by hand, a script whose quoting switched mid-word came back broken and
    every Approve of it failed in PowerShell's parser (the HIPAA walk, 2026-11-21)."""
    cmd = str(cmd or '')
    m = _LAUNCH.match(cmd)
    if not m or not (flags := _FLAG.get(_name(_exe(m.group(1))))): return None, cmd
    try: rest = shlex.split(m.group(2), posix=True)
    except ValueError: return None, cmd
    for i, w in enumerate(rest):
        if w.lower() in flags: return ([_exe(m.group(1)), *rest[:i + 1], ' '.join(rest[i + 1:])], ' '.join(rest[i + 1:])) if i + 1 < len(rest) else (None, cmd)
        if not w.startswith(('-', '/')): return None, cmd
    return None, cmd


def _launcher(cmd: str) -> list | None:
    """[program, *its options, flag, the inner line] when the held line IS a shell started on a line of its own (unwrap) - else None. Wrapped
    again in the shell it was recorded under, PowerShell read the quoted program and its `-Command` as one expression and every Approve failed
    "At line:1 char:66" (the owner's live task, 2026-11-19)."""
    a = unwrap(cmd)[0]
    if not a: return None
    return [a[0] if os.path.isabs(a[0]) and os.path.isfile(a[0]) else _shell_exe(a[0]), *a[1:]]


# ...AND IN UTF-8 (the owner, 2026-11-25): Windows PowerShell 5.1 reads a child's output in the console's code page, pipes its own strings out
# as ASCII and writes a file in UTF-16 - a Python's "a – b" sent to a file came back "a ΓÇô b", and "c — d" piped on as "c ? d"
PS_UTF8 = ("$OutputEncoding=[Console]::InputEncoding=[Console]::OutputEncoding=New-Object Text.UTF8Encoding $false;"
           "'Out-File','Set-Content','Add-Content'|%{$PSDefaultParameterValues[\"$($_):Encoding\"]='utf8'};")
# A BARE @ref ON A POWERSHELL LINE IS A SPLAT OF A VARIABLE NOBODY SET, AND EXPANDS TO NOTHING (walk 24's re-run, 2026-11-26, HIPAA AI: `agent-browser
# fill @e4 "..."` ran as `fill "..."` and `click @e6` as a bare `click` - the tool said Done, the post box stayed empty, and the agent told him
# the words were in). The guide asks every agent to quote one; on the lines Taskuary itself runs it is code: a word `@name` outside quotes,
# whose `$name` the line never sets, is passed as the word it is
_SPLAT = re.compile(r"(?<![\w'\"`$@.-])@([A-Za-z_]\w*)(?![\w({'\"])")
def no_splat(cmd: str) -> str:
    qs = sp.quoted(cmd)
    return _SPLAT.sub(lambda m: m[0] if any(a <= m.start() < b for a, b in qs) or re.search(r'\$' + m[1] + r'\s*=', cmd, re.I) else f"'{m[0]}'", cmd)


def replay(p: dict) -> list:
    """THE HELD CALL AS THE AGENT'S OWN TOOL WOULD HAVE RUN IT - the one road an Approve runs by: the argv its brain gave (Codex's list), a line
    that is itself a shell started on a line (`powershell.exe -Command '...'`, `bash -lc '...'`) as that shell, else the line in the shell its tool
    is: the PowerShell tool in PowerShell, the Bash tool in Git Bash (the system bash off Windows)."""
    if (a := p.get('argv')) and isinstance(a, list) and len(a) > 1:
        a = [str(x) for x in a]
        return [a[0] if os.path.isabs(a[0]) and os.path.isfile(a[0]) else _shell_exe(a[0]) if _name(a[0]) in _FLAG else (shutil.which(a[0]) or a[0]), *a[1:]]
    cmd, shell = str(p.get('command') or ''), str(p.get('shell') or 'Bash')
    if (l := _launcher(cmd)): return l
    if _name(shell) in ('powershell', 'pwsh'): return [_shell_exe(shell), '-NoProfile', '-NonInteractive', '-Command', PS_UTF8 + no_splat(cmd)]
    return [_shell_exe('bash'), '-c', cmd]


def _argv(shell: str, cmd: str) -> list: return replay({'shell': shell, 'command': cmd})


def run_(p: dict, cwd: str = '', timeout: int = 300, env: dict = None) -> tuple:
    """THE ONE EXECUTOR FOR A STEP TAKEN ON HIS PRESS (the roads audit, 2026-11-19 #8): the call as the agent's own tool would have run it
    (replay), in its folder, no input, its output read as words (text) -> (exit code, what it said). A held shell step's Approve and the
    landing card's Open a PR (landing._pr) both run through it, so a push he pressed meets the git, the credentials and the shell the agent's
    own `git push` would have - never a second git of Taskuary's own PATH."""
    from . import spawn
    r = spawn.run(replay(p), cwd=cwd or None, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL, env=env)   # bytes: text() reads them
    return r.returncode, text(r.stdout) + text(r.stderr)


def text(raw) -> str:
    """A child's output as words: UTF-16 when its bytes say so (a byte-order mark, or NULs in every other place - wsl.exe writes it),
    else UTF-8 with whatever does not decode replaced. Read as UTF-8, WSL's sentence reached the owner as r\\0i\\0b\\0u\\0t\\0i\\0o\\0n."""
    if raw is None or isinstance(raw, str): return raw or ''
    if raw[:2] in (b'\xff\xfe', b'\xfe\xff'): return raw.decode('utf-16', errors='replace')
    odd, even = raw[1::2].count(0), raw[::2].count(0)
    if len(raw) >= 4 and odd * 2 >= len(raw) // 2 and odd > even: return raw.decode('utf-16-le', errors='replace')
    return raw.decode('utf-8', errors='replace')


# ...ONE LINE THAT SAYS WHY, never git's list of files (the owner, 2026-11-10: "no idea what this is" over "U site/demo/assets/...js / U ...").
# By the tools' own grammar, not by meaning: a status entry, a commit line or a bare path is not a reason, and git, gh and WSL put theirs on
# an `error:` / `fatal:` line; else its first line, where WSL says it
# ...AND AS IT ENDED, NEVER GUESSED (walk 20: an approved API post went out, printed the site's {"ok":true}, exited 6 on a stray word, and the
# card read "failed: {"ok":true}"): a tool's own error line is its failure; any other end is its exit code and what it printed
def failed(said: str, rc: int, what: str = '') -> str:
    "What the owner reads when the held step ended badly: the step in his words, and the tool's error line - else its exit code and output."
    from . import say
    why, step = say.reason(said), str(what or 'the held step').split(';')[0].strip()
    step = step[:1].upper() + step[1:]
    return f"{step} failed: {why or f'exit {rc}'}" if not why or not rc or say._SAYS_WHY.match(why) else f"{step} exited with code {rc}: {why}"


# THE OWNER'S PRESS NEVER RACES THE AGENT IN ITS OWN FOLDER (the owner, 2026-11-10: "no idea what this is. it's broken"): a second Approve
# re-ran a failed push while the agent was mid-merge in that checkout, and it failed again. A step its own agent's turn is still working
# beside waits for that turn to end - said in words, nothing run
BUSY = 'The agent is working in that folder right now, so nothing was run - press it again once its turn has ended.'
def mid_turn(store, tid: int, sid: str) -> str:
    "BUSY while the agent session that held a step is in a turn, else ''."
    from . import terminal as term, workerstate as ws
    s = term.SESSIONS.get(str(sid or ''))
    if s is None or not getattr(s, 'alive', False): return ''
    st = ws.status(store, tid)
    return BUSY if getattr(s, 'busy', False) or (str(st.get('sid')) == str(sid) and st.get('state') == 'working') else ''


# ...and gh's own, for an API call the host refused (the dev walk, 2026-12-10: a PowerShell loop of five `gh api -X DELETE`, each met with
# 422, exited 0 - its card read done and its agent told him the branches were deleted)
_FAILED_LINE = re.compile(r'^\s*(?:error|fatal):|^\s*! \[(?:rejected|remote rejected)\]|^gh: .+\(HTTP [45]\d\d\)\s*$', re.M)
def came_of(cwd: str, rc, said, n: int = 140, left: int = 0, log: str = '') -> str:
    """WHAT A COMMAND HIS PRESS RAN CAME TO, said once for its card, its call's answer and its agent's wake: its exit code, where it ran, the end
    of what it printed - `left` characters before `said` already cut, and where all of it is (`log`), said where any is left out."""
    out = ' '.join(str(said or '').split()); left += max(0, len(out) - n)
    cut = (f"(its first {left} characters left out here - all of it is {log} in this task's files) " if log else '…') if left else ''
    return f"exit {rc} in {cwd or 'its folder'}; it printed " + (f"{cut}{out[-n:]}" if out else 'nothing')


# A WALLED AGENT'S PUSH GOES WITH HIS SIGN-IN (the owner, 2026-12-06: "the sandbox only adds security, it never reduces what agents can do"): the
# wall (sandbox.walled_env) holds none of his sign-ins, so a walled Codex's own `git push` met "could not read Username", and its propose of the
# push was refused as its shell's job - neither road could push. Taskuary pushes for it, as him, on every CLI: what the rulebook lets run goes
# at once, here (walled); what waits is his card, and his press runs it here (perform). Only git's own push, rebuilt from the line's own words -
# never the agent's line run outside the wall
# ...a force among them: the rulebook holds it for his press (_push), and a line he let run is his line, never told it does more than push
_PUSH_FLAGS = frozenset({'-u', '--set-upstream', '-v', '--verbose', '-q', '--quiet', '-n', '--dry-run', '--progress', '--no-progress', '--porcelain',
                         '-f', '--force', '--force-with-lease', '--force-if-includes'})
# ...AND A READ OF A CONNECTED HOST GOES THE SAME WAY (the owner, 2026-12-10: "a service he connected is connected on every road"): a walled clone,
# fetch or ls-remote met "could not read Username". Only flags that run nothing of the line's own (no -c, --upload-pack, --template); never a pull,
# whose merge would run the repo's own filters as him - it fetches here and merges in its own shell
_READS = {'clone', 'fetch', 'ls-remote'}
_READ_FLAGS = frozenset({'-q', '--quiet', '-v', '--verbose', '--progress', '--no-progress', '--single-branch', '--no-single-branch', '--no-tags',
                         '--tags', '--all', '-p', '--prune', '--ff-only', '--rebase', '--no-rebase', '--heads', '--refs'})
_VALUED = frozenset({'--depth', '-b', '--branch', '--filter', '--shallow-since', '--origin', '-o'})
_PLAIN = re.compile(r'\+?[\w][\w./@:-]*')                  # a remote or a refspec as written: no variable, no glob, no quote
LONE = 'run the git line as a line of its own (`git push origin <branch>`, `git clone <url>`, `git fetch`, then merge in your own shell) and Taskuary runs it with his sign-in'


def lone_git(cmd: str, verbs=('push',)) -> list | None:
    "The argv of a line that is one plain `git <verb>` of `verbs` - `-C <folder>` before it at most, no variable, file redirect or other flag - else None."
    cs = sp.walk(shell_text(str(cmd or '')))
    if len(cs) != 1 or any(not re.fullmatch(r'\d', t) for _, t in cs[0].redirs) or cs[0].env or cs[0].via or not cs[0] or _name(cs[0][0]) != 'git': return None
    return _plain_git([str(t) for t in cs[0]], verbs)


def _plain_git(a: list, verbs) -> list | None:
    i = 1
    while a[i:i + 1] == ['-C'] and i + 1 < len(a) and not re.search(r'[$`%]', a[i + 1]): i += 2
    if a[i:i + 1] not in ([v] for v in verbs): return None
    ok, rest = _PUSH_FLAGS if a[i] == 'push' else _READ_FLAGS | _VALUED, a[i + 1:]
    if not all(t.split('=', 1)[0] in (ok if '=' not in t else _VALUED) and (('=' not in t) or _PLAIN.fullmatch(t.split('=', 1)[1]))
               if t.startswith('-') else _PLAIN.fullmatch(t) for t in rest): return None
    return ['git', *a[1:]]


def _where(a: list, cwd: str) -> tuple:
    "(folder it runs in, the remote URL it reaches, the folder a clone makes or '') of a plain git line (_plain_git)."
    from . import spawn
    i, f = 1, cwd
    while i < len(a) and a[i].startswith('-'): f, i = (folder(f, '@' + a[i + 1]) if a[i] == '-C' else f), i + (2 if a[i] in ('-C', '-c') else 1)
    if i >= len(a): return f, '', ''
    verb, pos, k = a[i], [], i + 1
    while k < len(a):
        if a[k] in _VALUED: k += 2; continue
        if not a[k].startswith('-'): pos.append(a[k])
        k += 1
    if verb == 'clone':
        n = next((j for j, p in enumerate(pos) if '://' in p), 0)
        url, to = (pos[n], pos[n + 1:n + 2]) if pos else ('', [])
        return f, url, os.path.normpath(os.path.join(f or '.', to[0] if to else re.sub(r'\.git$', '', url.rstrip('/').rsplit('/', 1)[-1])))
    r = pos[0] if pos else _tracked(f, verb) or 'origin'
    if '://' in r: return f, r, ''
    try: url = spawn.git_run(f, 'remote', 'get-url', *(['--push'] if verb == 'push' else []), r, capture_output=True, text=True, timeout=5,
                             env=_no_git_env(), stdin=subprocess.DEVNULL).stdout.strip()
    except (OSError, subprocess.SubprocessError): url = ''
    return f, url, ''


def _tracked(f: str, verb: str) -> str:
    "The remote a git `verb` naming none goes to from `f`: its branch's push remote for a push, its upstream's for a fetch - '' where it names none."
    from . import spawn
    w = 'push' if verb == 'push' else 'upstream'
    try: return spawn.git_run(f, 'branch', f'--format=%(if)%(HEAD)%(then)%({w}:remotename)%(end)', capture_output=True, text=True, timeout=5,
                              env=_no_git_env(), stdin=subprocess.DEVNULL).stdout.strip()
    except (OSError, subprocess.SubprocessError): return ''


def hosts(store, tid) -> list:
    "The connected code-host cards task `tid` may use - read before any git is asked where its line goes (none: nothing more is asked)."
    from . import connectorcatalog as cat
    from .workstreams import wall
    if not store: return []
    ok = wall(store, tid)
    return [c for c in cat.connected(store, failing=True) if str(c.get('Type')).lower() in ('github', 'gitlab') and ok(c['ConnectorId'])]


def sign_in(store, tid, url: str, card: dict = None) -> dict:
    """THE ONE DOOR HIS CODE HOST'S SIGN-IN GOES TO GIT BY: {git config key: value} for one run that reaches `url` over https, from the connected
    code-host card the task may use that reaches its host (its repo's own card first) - handed in the run's env, never in a repo's config, a file
    or anything said. {} where none reaches it. `card`: that card's, whichever host it reaches."""
    import base64
    host, repo = host_repo(url)
    if not str(url).lower().startswith('https://') or not host: return {}
    own = (repo_card(store, repo, host) or {}).get('ConnectorId')
    got = [card] if card else sorted((c for c in hosts(store, tid) if card_host(c) == host), key=lambda c: c['ConnectorId'] != own)
    c = next((x for x in (store.get_connector(c['ConnectorId'], with_secret=True) for c in got) if x and x.get('Secret')), None)
    return {f'http.https://{host}/.extraHeader': 'Authorization: Basic ' + base64.b64encode(f"x-access-token:{c['Secret']}".encode()).decode(),
            'credential.helper': ''} if c else {}


def _reach(p: str) -> bool:
    "Is folder `p` one a walled agent writes itself - outside every denied place, or in one given back to it to write (sandbox)?"
    from . import sandbox
    return not any(sandbox._under(p, d) for d in sandbox.denied()) or any(w and sandbox._under(p, b) for b, w in sandbox.back())


# ...AND NOTHING OF THE WALLED AGENT'S RUNS AS HIM ON THE WAY (the escape review, 2026-12-06): it writes in his repo from its own shell - a hook in
# .git/hooks, a program in .git/config - and a push Taskuary ran as him would have run it. Every push run as him for a walled agent, free or
# pressed: no hook (core.hooksPath an empty folder in Taskuary's home, which the agent cannot write), no ext:: transport, no GIT_* carried in;
# and a repo - or a local remote - whose own config names a program, or whose local remote holds a hook, is refused with the fact
_RUNS = re.compile(r'(core\.(sshcommand|askpass|fsmonitor|gitproxy)|credential\.(.+\.)?helper|gpg\.(.+\.)?program|remote\..+\.(receivepack|uploadpack)'
                   r'|url\..+\.(push)?insteadof|include\.path|includeif\..+\.path|protocol\.(.+\.)?allow|http\..+|remote\..+\.proxy|branch\..+\.pushremote|remote\.pushdefault)', re.I)
CLEAN = "Taskuary pushes as the owner only from a repo whose own config runs nothing. Next: take that out of the repo's config, or ask him to push it"
MOVES_FIRST = 'the line moves to another folder before it pushes, so the repo it pushes from cannot be checked'
MOVED = 'Next: run what comes before the push as a call of its own, then the push alone with that folder as its `cwd` (`git push origin <branch>`)'
def _way(why: str) -> str: return MOVED if why == MOVES_FIRST else CLEAN          # ...the way on from a no of his_git's


def _no_git_env() -> dict: return {k: v for k, v in os.environ.items() if not k.upper().startswith('GIT_')}


def _own_config(f: str) -> list:
    "[(key, value)] git's config sets in the repo at `f` itself (its local and worktree scopes) - [] where it is no repo."
    from . import spawn
    if not os.path.isdir(f): return []
    try: r = spawn.run([*spawn.git(f), 'config', '--list', '--show-scope'], capture_output=True, text=True, timeout=10, env=_no_git_env(), stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError): return []
    rows = [l.split('\t', 1) for l in (r.stdout or '').splitlines() if '\t' in l] if r.returncode == 0 else []
    return [tuple(kv.split('=', 1)) if '=' in kv else (kv, '') for sc, kv in rows if sc in ('local', 'worktree')]


def _local_remote(url: str, f: str) -> str:
    "The folder a remote URL is on this computer - '' for one on the network."
    u = url[7:] if url.lower().startswith('file://') else url
    if u != url or not ('://' in u or re.match(r'^[^/\\]+:', u) and not re.match(r'^[a-zA-Z]:[/\\]', u)):
        p = os.path.normpath(os.path.join(f, u))
        return p if os.path.isdir(p) else ''
    return ''


def _hooks(p: str) -> str:
    """The hooks folder of the repo at `p` where git finds it - a bare one's, a checkout's, one whose .git is a `gitdir:` file's alike: its
    common git folder's (a core.hooksPath of its own is refused before this is asked, and ours would answer for --git-path)."""
    from . import spawn
    try: d = spawn.git_run(p, 'rev-parse', '--git-common-dir', capture_output=True, text=True, timeout=5, env=_no_git_env(), stdin=subprocess.DEVNULL).stdout.strip()
    except (OSError, subprocess.SubprocessError): d = ''
    return os.path.join(p, d or '.', 'hooks')


def _runs_in(f: str, remote: bool = False) -> str:
    "Why a push from (or, `remote`, into) the repo at `f` would run a program of its own - '' where it runs nothing."
    got = _own_config(f)
    if (k := next((k for k, _ in got if _RUNS.fullmatch(k) or remote and k.lower() == 'core.hookspath'), None)): return f"{f}'s own git config sets {k}"
    for k, v in got:
        if not re.fullmatch(r'remote\..+\.(push)?url', k, re.I): continue
        if v.lower().startswith('ext::'): return f"{f}'s remote {v} is a command (ext::)"
        if not remote and (p := _local_remote(v, f)):
            if (why := _runs_in(p, True)): return why
            h = _hooks(p)
            if (hk := sorted(n for n in (os.listdir(h) if os.path.isdir(h) else []) if not n.endswith('.sample'))): return f"its local remote {p} holds a hook ({hk[0]})"
    return ''


def his_git(cmd: str, cwd: str, auth: dict = None) -> tuple:
    "(env, '') a walled agent's git line runs in as him - `auth` the sign-in its run is handed (sign_in) - else (None, why not)."
    from . import config, spawn
    cs = [c for c in sp.walk(shell_text(str(cmd or ''))) if c]
    if any(_name(c[0]) in MOVES for c in cs): return None, MOVES_FIRST
    at = {cwd} | {folder(cwd, '@' + a[i + 1]) for c in cs if _name(c[0]) == 'git' for a in [list(map(str, c))] for i, t in enumerate(a[:-1]) if t == '-C'}
    if (why := next((w for f in sorted(x for x in at if x) if (w := _runs_in(f))), '')): return None, why
    (none := config.home() / 'nohooks').mkdir(parents=True, exist_ok=True)
    # ...WITH GIT'S OWN SH ON ITS PATH (the walk, 2026-12-07: a walled push into a local remote failed "cannot spawn sh"): git starts a local
    # remote's receive-pack through sh, and on Windows that is Git's own, beside its bash - which the PATH the app was started with may not name
    env = _no_git_env()
    if os.name == 'nt' and (b := git_bash()): env['PATH'] = os.pathsep.join([os.path.dirname(b), env.get('PATH', '')])
    # ...and each repo it checked named safe (spawn.git): one the walled agent made is the wall's user's, which git as him refuses
    # ...the local remote it pushes into too, checked above (_runs_in): the walled agent made it as well, and git's receive-pack refuses it alike
    safe = {spawn.git_top(f) for f in at if f} | {os.path.realpath(p).replace('\\', '/') for f in at if f for k, v in _own_config(f)
                                                  if re.fullmatch(r'remote\..+\.(push)?url', k, re.I) and (p := _local_remote(v, f))}
    # ...IN A GLOBAL CONFIG OF ITS OWN (CI on macOS, 2026-12-08: git starts a local remote's receive-pack with GIT_CONFIG_* cleared, and reads
    # safe.directory only from protected config): the safe folders
    kv = [('core.hooksPath', str(none)), ('protocol.ext.allow', 'never'), *(auth or {}).items()]
    env = {**env, 'GIT_CONFIG_COUNT': str(len(kv)), **{f'GIT_CONFIG_{w}_{i}': x for i, (k, v) in enumerate(kv) for w, x in (('KEY', k), ('VALUE', v))}}
    # ...NEVER HIS OWN WHOLE (the parity security review, 2026-12-11): his global config ran a program of its own inside the run that held his
    # sign-in (an alternateRefsCommand a negotiated push ran), and the agent reads it. Taskuary's global alone - his name and email as plain
    # values, the safe folders - and no system config, as every git of Taskuary's (spawn.git_env)
    return spawn.git_env(env, sorted(safe - {''})), ''


def as_him(store, tid: int, cmd: str, cwd: str) -> tuple:
    """(env, '') a line his press runs here, as him, runs in - else (None, why it does not): the ONE check, read as its card is raised (check: a
    line it refuses is never shown, locked rule 1) and again at his press (perform). A walled agent's push only from a repo that runs nothing
    of its own on the way (his_git); a line of a connected card's CLI with that card's sign-in, as its unpressed reads run (host_env)."""
    from . import sandbox
    env, why = his_git(cmd, cwd, _auth(store, tid, cmd, cwd)) if sandbox.on() and any(a.get('refs') is not None for a in _outward(cmd)) else (None, '')
    try: env = env if env is not None or why else host_env(store, tid, cmd, cwd)[0]
    except PermissionError as e: why = str(e)
    return env, why


def _auth(store, tid, cmd: str, cwd: str) -> dict:
    "The sign-in a plain git line's run is handed (sign_in) - {} for any other line, or a remote no connection reaches."
    return sign_in(store, tid, _where(a, cwd)[1]) if hosts(store, tid) and (a := lone_git(cmd, ('push', *_READS))) else {}


def walled(store, tid: int, cmd: str, cwd: str = '') -> dict:
    """A step the rulebook lets run, from an agent inside the wall: {} runs it there. A push - and a clone, fetch, pull or ls-remote of a host he
    connected - is run here, as him, with his sign-in (sign_in), and the call answered with what git said (gate.press_did's marker); a line that
    does more than that is not run, with the way on. The sign-in never enters the wall."""
    from . import sandbox
    if not cmd or not sandbox.on(): return {}
    from .gate import wall
    push = any(a.get('refs') is not None for a in _outward(cmd))
    reads = hosts(store, tid) and [c for c in sp.walk(shell_text(str(cmd))) if c and _name(c[0]) == 'git' and set(map(str, c)) & {*_READS, 'pull'}
                                   and sign_in(store, tid, _where([str(t) for t in c], cwd)[1])]
    if not push and not reads: return {}
    if (argv := lone_git(cmd, ('push', *_READS))) is None:
        return _deny(wall("the wall you run in holds none of the owner's sign-ins, and this line is more than one git push, clone or fetch", LONE))
    f, url, dest = _where(argv, cwd)
    if not all(_reach(x) for x in (f, dest) if x):
        return _deny(wall(f'{dest or f} is outside the folders you work in, so nothing was run', 'Next: run it from the task\'s own folder'))
    auth = sign_in(store, tid, url) | ({} if push else {'protocol.file.allow': 'never', 'fetch.recurseSubmodules': 'false'})
    if (env := his_git(cmd, cwd, auth))[1]: return _deny(wall(env[1], _way(env[1])))
    from .gate import PRESS_DID, PRESS_FAILED
    from . import redact
    line = ' '.join(argv)
    rc, said = run_({'argv': argv}, cwd, env=env[0])
    said = redact.secrets(said)
    bad = rc != 0 or bool(_FAILED_LINE.search(said))
    store.audit('task', tid, f"walled_{'push' if push else 'git'}_{'failed' if bad else 'done'}", 'taskuary', 'system', {'command': line, 'said': said[-300:]})
    said = failed(said, rc, 'the push' if push else f'`{line}`') if bad else ' '.join(said.split())[-600:] or 'done'
    return _deny(f"{PRESS_DID}Taskuary ran `{line}` as the owner, with his sign-in, in {cwd or 'its folder'} - the wall you run in holds none. "
                 f"{PRESS_FAILED if bad else 'What came of it:'}\n{said}")


def push_for(store, tid: int, cwd: str, line: str = '') -> dict:
    """A walled agent's propose {kind: git, how: push, text: its `git push` line}: that line as it wrote it, by the shell's one road - at once, as
    him, where the rulebook lets it run (walled); else his card, whose press runs it as him (perform). Not walled, a push is its own shell's
    (landing). Never a line of Taskuary's own: one built from the checkout's branch pushed `fix:main` as a branch of its own, with no card."""
    from .gate import press_state, reason
    if not (cwd and os.path.isdir(cwd)): raise ValueError("no card was raised: this task has no checkout to push from. Next: give the checkout's folder as `cwd`")
    if lone_git(line := ' '.join(str(line or '').split())) is None:
        raise ValueError(f"no card was raised: `text` is {'not one plain `git push`' if line else 'empty'}. Next: give the push as `text` - {LONE}")
    # ...its card is the propose call's, never a live session's: that call holds at it, and a press is never put off for its turn (mid_turn)
    r = reason(check(store, tid, 'propose', line, 'Bash', cwd))
    if (st := press_state(r)): return {'ok': st == 'completed', 'queued': False, 'done' if st == 'completed' else 'not_done': r}
    # ...and it names the card it filed, as every propose door does: `items` of lines read "Nothing was filed, so no card stands" over five cards
    if r.startswith(HELD): return {'ok': True, 'says': r, **({'review': c['ReviewId']} if (c := _pending(store, tid, 'propose', line)) else {})}
    raise ValueError(r)


# A STEP THAT NEEDS HIS OWN SIGN-IN IS HIS CARD, NEVER "RUN IT YOURSELF" (the owner, 2026-12-07: "why is it saying it can't do it.." - a walled agent
# whose SQL extract needed his Windows sign-in told him to run the script himself): the agent names the line, his press runs it as him (perform)
def command_for(store, tid: int, line: str, cwd: str, about: str = '') -> dict:
    """A propose {kind: command, text: the line, cwd}: his card showing that exact line and where; his press runs it there, as him - in the
    folder its agent works in (general.workdir) where it names none, a folder it names read against that one (the dev walk, 2026-12-10: a
    clone with no `cwd` ran in Taskuary's own folder, the agent's next line found nothing, and it raised the clone twice more)."""
    if not (line := str(line or '').strip()): raise ValueError("no card was raised: `text` is empty. Next: give the command as `text`")
    from .general import workdir
    if not os.path.isdir(cwd := os.path.normpath(os.path.join(workdir(store, tid), cwd or ''))):
        raise ValueError(f"no card was raised: the folder {cwd} is not there. Next: give an existing folder as `cwd`")
    from .gate import press_state, reason
    r = reason(check(store, tid, 'propose', line, 'PowerShell' if os.name == 'nt' else 'Bash', cwd, about=about, hold=True))
    if (st := press_state(r)): return {'ok': st == 'completed', 'queued': False, 'done' if st == 'completed' else 'not_done': r}
    # ...and it names the card it filed, as every propose door does: `items` of lines read "Nothing was filed, so no card stands" over five cards
    if r.startswith(HELD): return {'ok': True, 'says': r, **({'review': c['ReviewId']} if (c := _pending(store, tid, 'propose', line)) else {})}
    raise ValueError(r)


def perform(store, tid: int, p: dict, run=None) -> dict:
    """The owner's yes: run the held command, as it was, in the folder it was held in. `run`: the runner (tests stand one in)."""
    cmd, cwd = str(p.get('command') or ''), str(p.get('cwd') or '')
    from . import gate, presswait, readgate
    v = 'write' if str(p.get('what') or '').startswith('write') else 'read'        # ...what his yes let it do, as the card said it (readgate._said, settings)
    # ...A STRANGER'S LINE IS NEVER RUN AS HIM (the stranger floor, gate._floor): his yes lets the one call that waits run where it stands, inside
    # its wall, and grants nothing after it; with no call waiting - its session over - nothing runs, as its permit door answered on a command line
    if gate.theirs(store, tid):
        if not presswait.release(p.get('wait'), presswait.APPROVED):
            raise RuntimeError("the stranger's session that asked this is not waiting any more, so nothing was run - a stranger's step is never run "
                               "as you. Start the task again to have it asked afresh, or trust its sender first")
        store.audit('task', tid, 'shell_act_done', 'owner', 'human', {'what': p.get('what'), 'command': cmd[:300], 'by': 'its call'})
        return {'performed': p.get('what') or cmd[:200] or 'the step', 'said': ''}
    try: readgate.grant(store, p.get('reads'), v == 'write')
    except ValueError as e: raise RuntimeError(str(e)) from e
    # ...HIS PRESS RUNS THE CALL THAT WAITS FOR IT (presswait): the agent's own call goes on in its own process, and its result is what it hears -
    # unless the agent is walled (sandbox.on): there his sign-ins are out of its reach (the walled push test, 2026-12-06: its pressed `git push`
    # failed on "could not read Username" and the card read "performed"), so his press runs it here, as him, and the call hears what came of it
    from . import sandbox
    walled = bool(p.get('wait') and cmd and sandbox.on() and presswait.live(p.get('wait')))
    if not walled and presswait.release(p.get('wait'), presswait.APPROVED):
        gate.remember(store, tid, p.get('keys'), 'approved')
        store.audit('task', tid, 'shell_act_done', 'owner', 'human', {'what': p.get('what'), 'command': cmd[:300], 'reads': p.get('reads') or [], 'by': 'its call'})
        return {'performed': p.get('what') or cmd[:200] or 'the step', 'said': ''}
    if not cmd and p.get('reads'):
        said = f"The owner let you {v} {', '.join(p['reads'])} from now on."
        if (told := _batch.get()) is not None: told.append(p.get('what') or 'a read')
        else: _tell(store, tid, said, wake=True)
        store.audit('task', tid, 'shell_act_done', 'owner', 'human', {'what': p.get('what'), 'reads': p['reads']})
        return {'performed': p.get('what') or 'a read', 'said': ''}
    if not cmd: raise RuntimeError('this held step names no command')
    if cwd and not os.path.isdir(cwd): raise RuntimeError(f'the folder it was held in is gone ({cwd}) - nothing was done')
    ran = f"Not run by you - on his press Taskuary ran `{cmd[:300]}` as him, in {cwd or 'its folder'}. "   # ...a walled call hears this as its answer
    env, why = as_him(store, tid, cmd, cwd)
    if why:
        why = f'{why} - {_way(why)}'
        store.audit('task', tid, 'shell_act_failed', 'owner', 'human', {'what': p.get('what'), 'command': cmd[:300], 'said': why})
        if walled: presswait.release(p.get('wait'), presswait.RAN, ran + f"It was not run: {why}")
        raise RuntimeError(why)
    gate.remember(store, tid, p.get('keys'), 'approved')       # his yes to this exact step (a push: to this repo and branch) stands for the task
    # ...A COMMAND THAT KEEPS LISTENING IS KEPT RUNNING FOR ITS TASK (serve.run): his press answers with its link, never a wait to its end
    rc, said, kept = serve.run(replay(p), cwd, tid, command=cmd, env=env) if run is None else (*run(replay(p), cwd), None)
    # ...AND ONE STILL AT WORK RUNS ON, HIS PRESS ANSWERED AT ONCE (serve.py): no time limit, its card showing it running with Stop; its end
    # settles the card and is what its agent hears (ran_out) - the call that waits at the card till then (agenttools.wait_for: serve.runs_on;
    # the owner, 2026-12-10: its agent, answered at his press with the log's name, tailed it and drew its steps under the card still running), or one wake
    if kept and kept.get('running'):
        serve.watch(store, kept['run'], {'p': {k: p.get(k) for k in ('what', 'about', 'command', 'cwd', 'wait', 'review')}})
        store.audit('task', tid, 'shell_act_started', 'owner', 'human', {'what': p.get('what'), 'command': cmd[:300], 'run': kept['run'], 'log': kept['log']})
        return {'performed': p.get('what') or cmd[:200], 'run': kept['run']}
    return _ended(store, tid, p, rc, said, kept, walled)


def listens(store, m: dict, url: str) -> None:
    "A command his press started that ran on now listens (serve.watch): what came of it, as for one listening at the press (_ended)."
    from . import presswait
    p = (m.get('job') or {}).get('p') or {}
    _ended(store, m.get('tid'), p, 0, '', {'run': m['run'], 'url': url}, presswait.live(p.get('wait')))
    # ...and its card links it, as one up at the press does: the link joins what his press came to (its result)
    if str(p.get('review') or '').isdigit() and (rv := store.get_review(int(p['review']))):
        try: d = json.loads(rv.get('FinalText') or '{}')
        except ValueError: return
        if isinstance(d, dict) and isinstance(d.get('result'), dict): store.review_result(rv['ReviewId'], json.dumps({**d, 'result': {**d['result'], 'url': url}}))


def ran_out(store, m: dict, st: dict) -> None:
    """A command his press started that ran on (serve.watch) has ended: its card settled and its agent told what came of it once - its exit code
    and what it printed (serve.printed) - the call that waits at the card hears it as its answer; else one wake, a failure by the press's one road
    (verdicts.told). His Stop wakes nobody."""
    from . import presswait, proposals
    p, tid, rid = (m.get('job') or {}).get('p') or {}, m.get('tid'), m['run']
    cmd, rc, (said, left), log = str(p.get('command') or m.get('command') or ''), st.get('exit'), serve.printed(m), os.path.basename(str(m.get('log') or ''))
    came = lambda: came_of(p.get('cwd'), rc, said, serve.OUT, left, log)
    ran = f"Not run by you - on his press Taskuary ran `{cmd[:300]}` as him, in {p.get('cwd') or 'its folder'}. "
    if m.get('heard') and (st.get('stopped') or rc is None): return store.audit('task', tid, 'run_ended', 'owner', 'human', {'run': rid, 'command': cmd[:300]})   # ...a server it was told of, ended
    nxt = m.get('next') or {}
    if nxt.get('rids') and rc == 0 and not st.get('stopped') and not _FAILED_LINE.search(said):
        from .verdicts import decide
        pre = list(nxt.get('told') or []); tok = _batch.set(pre)
        try: _ended(store, tid, p, rc, said, None, presswait.live(p.get('wait')), on=(left, log))
        finally: _batch.reset(tok)
        approve_steps(store, nxt['rids'], decide, nxt.get('actor') or 'owner', before=pre); return
    if nxt.get('rids'):
        # ...and one that failed or was stopped stops them: the card says which failed and what never ran, the agent is told once
        for r in nxt['rids']: store.decide_review(r, 'superseded', None, 'taskuary', NOT_RUN)
        why = 'he pressed Stop on it' if st.get('stopped') else failed(said, rc if rc is not None else -1, p.get('what'))
        if str(p.get('review') or '').isdigit(): store.review_unhanded(int(p['review']), 'superseded', why[:300], proposals.FAILED_NOTE)
        store.audit('task', tid, 'shell_act_failed', 'owner', 'human', {'what': p.get('what'), 'command': cmd[:300], 'said': said[-1500:], 'run': rid})
        not_run = '; '.join(f'`{c[:300]}`' for c in nxt.get('steps') or [])
        _tell(store, tid, f"The owner approved held steps together. Taskuary ran {'; '.join(nxt.get('told') or []) + ', then ' if nxt.get('told') else ''}`{cmd[:300]}`, "
                          f"which did not finish ({why}): {came()}. NOT run after it: {not_run}. Nothing on that card waits on "
                          "the owner now; a step run again is held as a new card for their press.", wake=True)
        return
    if st.get('stopped'):
        store.audit('task', tid, 'shell_act_stopped', 'owner', 'human', {'what': p.get('what'), 'command': cmd[:300], 'run': rid})
        said_ = f"The owner pressed Stop on `{cmd[:300]}` before it ended: {came()}"
        if not presswait.release(p.get('wait'), presswait.RAN, ran + said_): _tell(store, tid, said_)
        return
    if rc is None: said += f"\n{p.get('what') or 'the step'} ended without an exit code - it was ended outside Taskuary"
    if rc is not None and rc == 0 and not _FAILED_LINE.search(said):
        _ended(store, tid, p, rc, said, None, presswait.live(p.get('wait')), on=(left, log)); return
    store.audit('task', tid, 'shell_act_failed', 'owner', 'human', {'what': p.get('what'), 'command': cmd[:300], 'said': said[-1500:], 'run': rid,
                                                                     'came': came(), 'review': p.get('review')})
    why = failed(said, rc if rc is not None else -1, p.get('what'))
    if presswait.release(p.get('wait'), presswait.RAN, ran + f"It failed: {why} ({came()})"): return
    if str(p.get('review') or '').isdigit() and store.review_unhanded(int(p['review']), 'superseded', why[:300], proposals.FAILED_NOTE):
        from .verdicts import told
        told(store, store.get_review(int(p['review'])))
    else: _tell(store, tid, f"The owner approved it and Taskuary ran `{cmd[:300]}`. It failed: {why} ({came()})", wake=True)


def _ended(store, tid, p: dict, rc, said, kept, walled: bool, on: tuple = None) -> dict:
    """What came of a held command his press ran, as it ended (or as it listens): the card's result, and what its agent hears. `on`: (characters
    left out before `said`, its log) for one that ran on past the press (ran_out) - its card's sentence holds no end, so a call at it hears it told."""
    from . import presswait
    cmd, cwd = str(p.get('command') or ''), str(p.get('cwd') or '')
    ran = f"Not run by you - on his press Taskuary ran `{cmd[:300]}` as him. "
    came = came_of(cwd, rc, said, *((serve.OUT, *on) if on else ()))
    # ...A STEP IS AS IT ENDED, NOT AS ITS LAST PIPE DID (the Claude walk, 2026-11-19: a push piped through `| tail` exited 0 and its card read
    # "Approved · it ran" with the refused push's address under it): a tool's own failure line - git's `error:` / `fatal:`, its "! [rejected]" -
    # in what it printed is a failure, read off that grammar
    if rc != 0 or _FAILED_LINE.search(str(said or '')):
        store.audit('task', tid, 'shell_act_failed', 'owner', 'human', {'what': p.get('what'), 'command': cmd[:300], 'said': str(said or '')[-1500:],
                                                                         'came': came, 'review': p.get('review')})
        if walled: presswait.release(p.get('wait'), presswait.RAN, ran + f"It failed: {failed(said, rc, p.get('what'))} ({came})")
        raise RuntimeError(failed(said, rc, p.get('what')))
    # ...AND ITS ANSWER IS WHAT THE RUN CAME TO, NEVER ITS CARD'S TITLE (the dev walk, 2026-12-10: a clone's card answered {performed: 'Run this
    # command as you', said: ''}, a script that published nothing "done"): its exit code, its folder and the end of what it printed (came_of)
    said = came
    up = f" It keeps running for this task, listening at {kept['url']} - its card has the link and Stop." if kept else ''
    if walled: presswait.release(p.get('wait'), presswait.RAN, ran + f"It ran: {said}.{up}")
    elif (told := _batch.get()) is not None: told.append(f"`{cmd[:300]}`: {said}{up}")
    # ...nor as a row of a list card's run, which its agent hears whole, once (bulkcard.told; verdicts.QUIET, as every row's own telling is kept)
    # ...nor beside its card's own sentence, where a call waits at the card: that sentence, this result in it, is the call's answer (agenttools.came)
    elif not __import__('taskuary.verdicts', fromlist=['QUIET']).QUIET.get() and (on or not presswait.holding(p.get('review'), (store, tid))):
        _tell(store, tid, f"The owner approved it and Taskuary ran `{cmd[:300]}`: {said}.{up}", wake=True)
    store.audit('task', tid, 'shell_act_done', 'owner', 'human', {'what': p.get('what'), 'about': p.get('about'), 'command': cmd[:300], 'said': said,
                                                                   **(kept or {})})
    return {'said': said, **(kept or {})}


# A CONNECTED CARD WORKS FROM INSIDE THE WALL (the owner, 2026-12-08: "i need my github/sql stuff to just work"; 2026-12-10: "a service he connected
# is connected on every road"): the wall holds none of his sign-ins, so a walled agent's `gh pr view` met "not logged in" and came to him as a "Run
# this command as you" card - a read. Each card's CLI (connectorcatalog.clis: gh, glab, psql, mysql, sqlcmd) is the gate's launcher (gate.gated),
# which hands the line here: judged as its shell line is (a read runs, a write is his card unless his trust covers it), then run here with the
# connected card's own sign-in in that one process's env - never put in the wall, where any script could write with it
def host_card(store, tid, tool: str, cwd: str = '', argv: list = ()) -> dict | None:
    "The connected card - with its secret - whose sign-in `tool` runs with for task `tid`: the one the repo's own source row names, else the first."
    from . import connectorcatalog as cat
    from .workstreams import may_use
    spec = cat.clis().get(tool) or {}
    got = [c for c in cat.connected(store, failing=True) if c['Type'] == spec.get('type') and may_use(store, tid, c['ConnectorId'])]
    to = _to(tool, list(argv), _words(list(argv))[1]) if argv else ''
    own = repo_card(store, to if to not in ('', '?') and not to.startswith('@') else repo_of(cwd)) if got and tool in HOST_READS else None
    c = next((c for c in got if own and c['ConnectorId'] == own['ConnectorId']), got[0] if got else None)
    return store.get_connector(c['ConnectorId'], with_secret=True) if c else None


# ...A DATABASE CLIENT'S LINE IS THE CARD'S ONLY AS ITS CARD READS IT: its statements by its own flags and the bare flags that only shape what it
# prints. A server, a user, a file or a setting of its own makes it his own client's - run where it was called, never with the card's password
# (one sent to `-h` another server is his password given away). Through the connection a read runs, and every other statement waits (locked
# rule 9; docs/AGENT-DESIGN.md: "the same database change has two answers") - a client's own command (`\!`, `!!`, `:r`) is never a read
_CLIENT = re.compile(r'\\|!!|^\s*:', re.M)
def _statements(spec: dict, a: list) -> list | None:
    "The statements a database client's words carry by its `sql` flags - None where any other word names something of its own."
    out, i = [], 0
    while i < len(a):
        o, eq, v = a[i].partition('=') if a[i].startswith('--') else (a[i], '', '')
        if a[i] in spec.get('flags', ()): i += 1
        elif o in spec['sql'] and (eq or i + 1 < len(a)): out.append(v if eq else a[i + 1]); i += 1 if eq else 2
        else: return None
    return out or None


def _fill(t: str, f: dict) -> str:
    "A card's CLI template filled from its fields - a line naming one it lacks is left out."
    f, out = {k: v for k, v in f.items() if v not in (None, '')}, []
    for line in str(t).split('\n'):
        try: out.append(line.format_map(f))
        except (KeyError, ValueError, IndexError): pass
    return '\n'.join(out)


def host_env(store, tid, cmd: str, cwd: str = '') -> tuple:
    "(env, the card's key) a line of a card's CLI runs in as him - his git's own let go as his_git does, the card's sign-in its only one - else (None, '')."
    from . import config, connectorcatalog as cat
    clis = cat.clis()
    argv = next((a for c in sp.walk(shell_text(str(cmd or ''))) if c and (a := launched(c, lambda t: _name(t) in clis)) and _name(a[0]) in clis), None)
    if not argv or (spec := clis[tool := _name(argv[0])]).get('sql') and _statements(spec, [str(t) for t in argv[1:]]) is None: return None, ''
    if not (c := host_card(store, tid, tool, cwd, argv)) or not ((key := (f := cat.fields(c)).get('password') or '') or spec.get('sql')): return None, ''
    env, why = his_git(cmd, cwd)
    if why: raise PermissionError(why)
    (own := config.home() / 'cli' / tool).mkdir(parents=True, exist_ok=True)       # ...his own config's aliases and extensions never run here
    for n, t in (spec.get('files') or {}).items(): (own / n).write_text(_fill(t, f), encoding='utf-8')       # ...where it connects - its key never
    return {**env, **({spec['token']: key} if key else {}), **({spec['config']: str(own)} if spec.get('config') else {}), 'GH_PROMPT_DISABLED': '1',
            'NO_COLOR': '1', **({spec['host']: card_host(c)} if spec.get('host') else {}),
            **{k: v for k, t in (spec.get('env') or {}).items() if (v := _fill(t, f))}}, key


def host_run(store, tid: int, sid: str, argv: list, cwd: str = '') -> dict:
    """{rc, out, err} of a walled agent's line of a card's CLI (gate's launcher): the gate's answer where it does not run, else what it said, run
    here - {own} where a database client's line is his own client's (no card, or a server of its own): the launcher runs it where it was called."""
    from . import connectorcatalog as cat, gate, redact
    from .agenttools import answer
    from .databases import kind
    tool, a = _name(str(argv[0] if argv else '')), [str(t) for t in argv[1:]]
    if not (spec := cat.clis().get(tool)): return {'rc': 127, 'err': f'{tool or "that"} is not a command Taskuary runs for an agent'}
    cmd = ' '.join(shlex.quote(t) for t in [tool, *a])
    if (out := gate.check(store, tid, sid, cmd, cwd)): return {'rc': 1, 'err': gate.reason(out)}
    name = (cat.by_type(spec['type']) or {}).get('title') or tool
    if a[:1] == ['auth'] and a[1:2] != ['status']:
        return {'rc': 1, 'err': answer(not_done=f"`{tool} auth {' '.join(a[1:2])}` was not run: its sign-in is the {name} card's, kept by Taskuary",
                                       next=f'run `{tool}` itself - Taskuary runs it with that sign-in')}
    try: env, key = host_env(store, tid, cmd, cwd)
    except PermissionError as e: return {'rc': 1, 'err': answer(not_done=f'nothing was run: {e}', next=_way(str(e)).removeprefix('Next: '))}
    if not env and spec.get('sql'): return {'own': True}
    if not env:
        return {'rc': 1, 'err': answer(not_done=f'{name} is not connected in Taskuary, so `{tool}` has no sign-in here - nothing was run',
                                       next=f"its card connects it (Connections -> {name}); or propose kind command and his press runs it as him")}
    qs = _statements(spec, a) if spec.get('sql') else None
    if qs and (k := 'send_connector' if any(_CLIENT.search(q) for q in qs) else kind({'query': '; '.join(qs)})) != 'read' and \
            (out := check(store, tid, sid, cmd, cwd=cwd, reads=[pp.act(k, f'change data in {name} ({tool})', tool=tool, command=cmd)])):
        return {'rc': 1, 'err': gate.reason(out)}
    if not (exe := shutil.which(tool)): return {'rc': 127, 'err': answer(not_done=f'`{tool}` is not installed on this computer - nothing was run')}
    from . import spawn
    try: r = spawn.run([exe, *a], cwd=cwd if cwd and os.path.isdir(cwd) else None, env=env, capture_output=True, timeout=600, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired: return {'rc': 124, 'err': f'`{tool}` ran past 10 minutes and was stopped'}
    clean = lambda b: redact.secrets(text(b).replace(key, '[token]') if key else text(b))          # ...its key never reaches the agent, its log or the chat
    store.audit('task', tid, 'host_cli_ran', 'taskuary', 'system', {'command': cmd[:300], 'rc': r.returncode})
    return {'rc': r.returncode, 'out': clean(r.stdout), 'err': clean(r.stderr)}


FAILED, NOT_RUN = 'it failed - the agent was told and goes on from there', 'not run - a step before it failed'
# ONE APPROVE FOR A TURN'S HELD STEPS (approve_steps): each step is approved through the one decide door, in order; the agent hears once, at the end
_batch = contextvars.ContextVar('shellgate_batch', default=None)

def approve_steps(store, rids: list, decide, actor: str = 'owner', verb: str = 'approve', before: list = None) -> dict:
    """The owner's one Approve on a held-steps card: each review, in the order given, through `decide` (verdicts.decide - the same checks a
    single Approve gets: pending, re-validated, run by perform). Stops at the first that does not go and says which; the rest stay waiting.
    `verb` 'reject': the card's one Dismiss - every step dismissed, the agent told once. A step that runs on (serve.watch) hands the steps
    after it to its own end (ran_out), which runs them on - his one press approved them all. `before`: what the steps before it said."""
    from .timewords import plural
    rvs = [store.get_review(int(r)) for r in rids]
    if not rvs or any(not r or r.get('Kind') != 'action' or json.loads(r.get('DraftText') or '{}').get('action') != 'shell_act' for r in rvs):
        raise ValueError('only held shell steps are approved together')
    if len({r.get('TaskId') for r in rvs}) != 1: raise ValueError('held steps of one task only')
    tid, told, done, failed, refused, busy, on = rvs[0]['TaskId'], list(before or []), [], None, '', '', ''
    tok = _batch.set(told)
    try:
        for i, rv in enumerate(rvs):
            out = decide(store, rv, verb, actor=actor)
            # ...A STEP REFUSED BEFORE IT RAN DID NOT FAIL (the held-steps round, 2026-11-18): a second press of an answered card - a double
            # click, a page or phone that had not read the first - woke the agent with "step 1 failed: this one was already approved". Only a
            # step that ran and failed (its act's own error) is a failure; a refusal stops the card, leaves every step as it stands, tells nobody
            # ...and one its agent's turn is working beside (mid_turn, said by the decide door) waits, lit, for the press it asks for
            if not out.get('ok') and not out.get('act_failed'): refused, busy = out.get('send_error') or 'it was answered already', out.get('busy') or ''; break
            if not out.get('ok'): failed = {'review': rv['ReviewId'], 'step': i + 1, 'error': out.get('send_error') or 'it did not run'}; break
            done.append({'review': rv['ReviewId'], 'result': out.get('result')})
            # ...A STEP THAT RUNS ON CARRIES THE REST (the owner's one press approved them all): its end runs them, in order, or stops them
            if (k := (out.get('result') or {}).get('run')) and not out['result'].get('url') and serve.state(k)['running']: on = k; break
    finally: _batch.reset(tok)
    left = [r['ReviewId'] for r in rvs[len(done) + (1 if failed else 0):]]
    if on and serve.then(on, {'rids': left, 'actor': actor, 'told': told, 'steps': [json.loads(r.get('DraftText') or '{}').get('command') or '' for r in rvs[len(done):]]}):
        return {'ok': True, 'done': done, 'failed': None, 'left': left, 'running': on}
    if on and left: return approve_steps(store, left, decide, actor, before=told)          # ...it ended in between: the rest go now
    if refused and not done: return {'ok': False, **({'busy': busy} if busy else {'already': True}), 'send_error': refused, 'done': [], 'failed': None, 'left': left}
    ran = '; '.join(told) or 'nothing ran'
    if verb != 'approve':
        if told: _no(store, tid, f"The owner dismissed {plural(len(told), 'held step')}: {ran} - NOT done. {OWNER_NO}")     # ...a call that waited heard it
    elif failed:
        # ...A STEP THAT FAILED IS OVER, AND THE AGENT'S (the owner, 2026-11-10: "no idea what this is. it's broken"): the card read "1 of 2 ran -
        # the rest wait" with Approve still lit under the failure, and the agent - told they still waited - worked the failure while the owner's
        # next press ran the same step into it again. The card is now its record: the failed step and those after it settled, never pressable;
        # the agent is started on what failed, and what it holds next is a new card in its new turn
        for r in [failed['review'], *left]: store.decide_review(r, 'superseded', None, 'taskuary', FAILED if r == failed['review'] else NOT_RUN)
        _tell(store, tid, f"The owner approved {len(rvs)} held steps together. Taskuary ran {len(done)} of them ({ran}); step {failed['step']} "
                          f"failed: {failed['error'][:300]}" + (f"\n\nWhat it printed:\n{raw}\n\n" if (raw := _printed(store, tid)) else '. ') + "Nothing on that card waits on the owner now - the steps after it were not run; "
                          "a step run again is held as a new card for their press.",
              wake=True)
    elif told: _tell(store, tid, f"The owner approved {plural(len(told), 'held step')} together and Taskuary ran them in order: {ran}.", wake=True)
    return {'ok': not (failed or refused), 'done': done, 'failed': failed, 'left': left, **({'send_error': refused} if refused else {})}


def failed_as(store, rv: dict) -> str:
    "What the run his press on card `rv` started came to where it failed (came_of, kept as it ended) - '' for a press that ran no command."
    r = store._one("SELECT Detail FROM audit WHERE EntityType='task' AND EntityId IN (?,?) AND Action='shell_act_failed' AND json_extract(Detail,'$.review')=? "
                   "ORDER BY Id DESC LIMIT 1", (int(rv['TaskId']), str(rv['TaskId']), rv['ReviewId']))
    try: return str(json.loads((r or {}).get('Detail') or '{}').get('came') or '')
    except (TypeError, ValueError): return ''


def _printed(store, tid: int) -> str:
    "What the last held step that failed on this task printed, whole - the agent's to read; the owner's card says it in one line (failed)."
    r = store._one("SELECT Detail FROM audit WHERE EntityType='task' AND EntityId IN (?,?) AND Action='shell_act_failed' ORDER BY Id DESC LIMIT 1", (int(tid), str(tid)))
    try: return str(json.loads((r or {}).get('Detail') or '{}').get('said') or '').strip()[-1500:]
    except (TypeError, ValueError): return ''


def declined(store, tid: int, p: dict) -> None:
    from . import gate, presswait
    gate.remember(store, tid, p.get('keys'), 'dismissed')
    # ...his no answers the call that waits for it, as his - and nothing else is said
    if presswait.release(p.get('wait'), presswait.DISMISSED, not_approved(f"{p.get('what') or 'the step'} (`{str(p.get('command') or '')[:200]}`)")): return
    if (told := _batch.get()) is not None: return told.append(f"{p.get('what') or 'the step'} (`{str(p.get('command') or '')[:200]}`)")
    _no(store, tid, not_approved(f"{p.get('what') or 'the step'} (`{str(p.get('command') or '')[:200]}`)"))
