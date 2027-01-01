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
import contextvars, hashlib, json, ntpath, os, re, shlex, shutil, subprocess, sys, tempfile, threading
from datetime import datetime
from pathlib import Path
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
PUBLISH = {'npm', 'pnpm', 'yarn', 'cargo', 'poetry', 'gem', 'dotnet', 'nuget', 'uv', 'hatch', 'flit'}             # `<tool> publish` / `nuget push` publish a package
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


def _api_writes(argv: list) -> str:
    """The method `gh api` / `glab api` writes with - '' for a read. A method named decides; else fields make it a POST - but a GraphQL query
    sent as one reads, unless it is a mutation or comes from a file or stdin the gate cannot see."""
    a, how, said, end = [str(t) for t in argv], '', [], ''
    for k, t in enumerate(a):
        m = t.split('=', 1)
        if m[0] in ('-X', '--method', '--request'): how = (m[1] if len(m) > 1 else a[k + 1] if k + 1 < len(a) else '').lower()
        elif re.fullmatch(r'-X[A-Za-z]+', t): how = t[2:].lower()
        elif m[0] in ('-f', '-F', '--field', '--raw-field', '--input'): said.append(m[1] if len(m) > 1 else '@' if m[0] == '--input' else a[k + 1] if k + 1 < len(a) else '')
        elif not end and not t.startswith('-') and k and a[k - 1] not in _API_VALUED and _name(a[k - 1]) not in ('gh', 'glab'): end = t
    if how: return how if how in _WRITES else ''
    if not said: return ''
    if end.strip('/') == 'graphql' and not any('@' in v.split('=', 1)[-1][:1] or re.search(r'\bmutation\b', v, re.I) for v in said): return ''
    return 'post'


# ...a merge asked of the API itself is that merge, whatever road names it: GitHub's and GitLab's own paths and GitHub's GraphQL mutations
_API_MERGE = re.compile(r'(pulls|merge_requests)/[^/\s]+/merge\b|/merge$|\b(mergePullRequest|enablePullRequestAutoMerge|enqueuePullRequest)\b', re.I)
def _host_key(tool: str, argv: list, w: list) -> str:
    "The act key of a `gh` / `glab` line that writes (scopes.CODE_HOST) - '' for one its grammar only reads (HOST_READS); any other line writes."
    a = [str(t) for t in argv[1:]]
    if a[:1] == ['api']: return '' if not _api_writes(argv) else ('github_pr_merge' if tool == 'gh' else 'gitlab_mr_merge') if any(_API_MERGE.search(t) for t in a) else 'code_host_api'
    r = HOST_READS[tool]
    if not a or a[0] in HELP or a[0] in r and (r[a[0]] is None or len(a) == 1 or a[1] in HELP or a[1] in r[a[0]]): return ''
    return (GH if tool == 'gh' else GLAB).get(tuple(w[:2])) or 'code_host_api'


# ── deleting on this computer ───────────────────────────────────────────────────────────────────────────────────────────────────
DELETERS = frozenset('rm rmdir rd del erase remove-item ri unlink shred srm'.split())
# the calls that delete from a snippet or a PowerShell line, whatever runs them: .NET, Python, Node
_API_DEL = re.compile(r'\[(?:system\.)?io\.(?:file|directory)\]::delete\b|shutil\.rmtree\b|\bos\.(?:remove|unlink|rmdir|removedirs)\b'
                      r'|\bfs\.(?:rm|rmdir|unlink)(?:sync)?\b|\.delete\(\s*(?:\$true)?\s*\)|\.unlink\(\s*(?:missing_ok\s*=\s*true)?\s*\)', re.I)
_TRIPLE = re.compile(r"'''[\s\S]*?'''|\"\"\"[\s\S]*?\"\"\"")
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


def began(store, tid):
    """When task `tid` began, as an epoch - None where no task is known. One that cannot be read began never (inf): nothing in the temp folder
    is its own then, and a delete there waits - an unread task never widens what an agent may delete."""
    try: t = store.get_task(int(tid)) if store is not None and str(tid or '').isdigit() else None
    except Exception: return float('inf')
    try: return datetime.fromisoformat(str(t['CreatedAt'])).timestamp() if t and t.get('CreatedAt') else None
    except ValueError: return float('inf')


def its(store, tid) -> dict:
    """What a delete on task `tid` may take without asking (acts, deletes): `since`, when it began, and `own`, its folders - its work folder whole, wherever
    in it the shell stands (the owner, 2026-12-24, over 13 cards in a night: an agent's `rm -rf ../base` in its own folder was "something of yours"),
    and in its outputs what was made since it began."""
    from . import config
    from .store import task_ref
    if store is None or not str(tid or '').isdigit(): return {'since': began(store, tid)}
    d, ref = config.home() / 'scratch', task_ref(int(tid))
    return {'since': began(store, tid), 'own': (str(d / 'work' / ref), str(d / 'outputs' / ref))}


def _made(p: str, since) -> bool:
    "Did the agent make `p` - not there at all, or born no earlier than its task (`since`; None: no task known, so the temp folder is its own)?"
    if since is None: return True
    try: st = os.stat(p)
    except OSError: return True
    return (getattr(st, 'st_birthtime', None) or st.st_ctime) >= since


def _target(t: str, cwd: str, here=None, literal: bool = False, since=None, own: tuple = ()) -> tuple:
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
    mine = bool(cwd) and _under(p, cwd) or bool(own) and _under(p, own[0]) \
        or any(_under(p, r) for r in (tempfile.gettempdir(), '/tmp', *own[1:])) and _made(p, since)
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


def deletes(cmd: str, cwd: str = '', env: dict = None, since=None, own: tuple = ()) -> list:
    """Every delete in a shell line aimed outside the agent's own folder: [{'tool', 'what', 'why', 'where', 'command'}], one per line at
    most - `where` the folder the first named target sits in, for the card's In. Read by the delete tools' own names in every command the
    line runs (shellparse.walk: `if (...) { ... }` blocks, `cmd /c`, `bash -c "..."`, find -exec, xargs, ssh)."""
    raw, env = str(cmd or ''), {} if env is None else env
    found = _deletes(raw, cwd, env, since=since, own=own)
    if not found['tools']: return []
    known = list(dict.fromkeys(found['named']))
    more = len(known) > 3 or (known and found['blind'])
    what = 'delete ' + (', '.join(known[:3]) + (' and more' if more else '') if known else 'files on this computer')
    # ...THE SAME DELETE IS THE SAME STEP, WHATEVER LINE IT RIDES IN (walk 35, D6: his Approve of a line moving files and deleting one, and the
    # agent's next line - the same moves and the same delete - was a second card): a delete every target of which is read is keyed by those
    # exact files, so his yes stands for them (presspolicy.answer); one it could not read is keyed by its whole line, as before
    key = {'key': 'delete|' + '|'.join(sorted(set(found['paths'])))} if found['paths'] and not found['blind'] else {}
    k = 'delete_unread' if found['blind'] else 'delete_outside'        # ...one that does not say which files is asked which, never put to him
    return [{'tool': found['tools'][0], 'kind': k, 'what': what, 'why': pp.why(k), 'where': (found['places'] or [''])[0], 'command': raw[:400], **key}]


_CD = ('cd', 'chdir', 'set-location', 'sl', 'pushd', 'push-location')
def _mirrored(tool: str, w: list) -> list:
    "The folder a mirror empties of what its source lacks - robocopy /MIR or /PURGE, rsync --delete - else []."
    pos = [x for x in w[1:] if not x.startswith(('-', '/')) or os.path.isabs(_path(x)) and len(x) > 2]
    if tool == 'robocopy' and {x.lower() for x in w[1:]} & {'/mir', '/purge'}: return pos[1:2]
    if tool == 'rsync' and any(x == '--del' or x.startswith('--delete') for x in w[1:]): return pos[-1:]
    return []


def _deletes(raw: str, cwd: str, env: dict, since=None, own: tuple = ()) -> dict:
    # `here`: the folder the line has moved to - `cd ~/Downloads && rm -rf notes` deletes in Downloads, not in the agent's own folder
    # (the stress test's second delete, 2026-11-03). '' is the agent's own folder; None a `cd` it could not read
    named, places, blind, tools, paths, here = [], [], False, [], [], ''
    done = lambda: {'named': named, 'places': places, 'blind': blind, 'tools': tools, 'paths': paths}
    if not any(w in joined(raw) for w in _DEL_WORDS + ('cd', 'location')): return done()             # the cheap test first
    raw = re.sub(r'\$\{(\w+(?::\w+)?)\}', r'$\1', raw)                         # ${dst} is $dst - and its braces are not a block
    text = shell_text(raw)
    sp.walk(text, env=(first := dict(env)))                                     # ...the line's own variables, for a Join-Path it spells
    text, joined_ = _joins(text, first)
    for c in sp.walk(text, env=dict(env)):
        w = list(c)
        while w and w[0].lower() in ('if', 'else', 'elseif', 'then', 'do'): w = w[1:]
        w = launched(w, _tool)
        if not w: continue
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
            if tool in ('remove-item', 'ri'): blind = True; tools.append(tool)  # piped in: what it deletes is not on the line
            continue
        for a in args:
            j = joined_.get(a.strip('()'))
            mine, said, place = _target(j, cwd, here, literal=True, since=since, own=own) if j else _target(_x(a, c.env), cwd, here, since=since, own=own)
            if mine: continue
            tools.append(tool)
            if said: named.append(said); places.append(place); paths.append(_real(os.path.join(place, os.path.basename(os.path.normpath(_path(j or _x(a, c.env)))))))
            else: blind = True
    # ...never one a snippet only WRITES, as text in a triple-quoted string (his live task, 2026-12-20: a script splicing source code with
    # `.unlink(` in it into a file was "delete files on this computer")
    if _API_DEL.search(_TRIPLE.sub("''", raw)): blind = True; tools.append('snippet')
    # VisualBasic's FileSystem.DeleteDirectory/DeleteFile: to the Recycle Bin it can be undone (the agent's own pick, 2026-11-03), else it can't
    low = raw.lower()
    if re.search(r'filesystem\]::delete(?:directory|file)\b', low) and 'sendtorecyclebin' not in low: blind = True; tools.append('snippet')
    return done()


def acts(cmd: str, cwd: str = '', since=None, gated: bool = False, bare_git: bool = False, own: tuple = ()) -> list:
    """Every step in a shell command that waits for the owner: one that goes out (_outward), and a delete outside the agent's own folder
    (deletes; `since` and `own` are its task's - its()), and one that reads what another program holds or stops Taskuary (_kept) -
    [{'tool', 'what', 'why', 'command'}]. `gated`: a walled agent's line, whose `git`, `gh` and `glab` are the gate's launchers - their steps
    are judged where they run, each on its real words and folder (git_run, host_run), never guessed here from the script around them."""
    out = [_on(a, cwd) for a in _outward(cmd)]
    out = [_bare(a, cmd, cwd) if bare_git and a.get('refs') is not None else a for a in out]
    return [_push(a, cwd) for a in out if a and not (gated and not a.get('here') and _there(a, cwd))] + deletes(cmd, cwd, since=since, own=own) + _kept(cmd) + _local(cmd, cwd, own)


def _bare(a: dict, cmd: str, cwd: str) -> dict:
    """Git Bash on Windows finds its own git before the gate's launcher, so nothing judges a push where it runs: it is judged here, in the folder its
    line goes to (_outward reads it). That folder unread - a clone not made yet, a variable - it waits, but for a branch this same line creates."""
    from . import spawn
    to, refs = str(a.get('to') or ''), [str(r) for r in a['refs'] if r]
    if not a.get('moved') or (to.startswith('@') and spawn.git_top(folder(cwd, to))): return {**a, 'here': True}
    if len(refs) == 1 and (not to or to.startswith('@')) and set(a.get('flags') or []) <= {'-u', '--set-upstream', '-q', '--quiet'} and _fresh_branch(cmd, refs[0]): return a
    return {**a, 'to': '?', 'here': True}


def _fresh_branch(cmd: str, ref: str) -> bool:
    """Does this line itself create the branch it pushes - `git checkout -b X && ... && git push origin X`, each step run only as the one before
    succeeded, in the same folder? The words of a message, a comment or an echo create nothing (TQ-1676)."""
    dst = ref.rpartition(':')[2]
    if not dst or dst in _SHIPS | {'main', 'master'} or dst.startswith(('refs/', 'heads/')) or ref not in (dst, 'HEAD:' + dst, dst + ':' + dst): return False
    qs, at, steps, sep = sp.quoted(cmd), 0, [], ''
    for m in [*re.finditer(r'&&|\|\||(?<!>)&|[;|()\n`]|<<|\$\(', cmd), None]:
        if m and any(a <= m.start() < b for a, b in qs): continue
        try: words = shlex.split(cmd[at:m.start() if m else None])
        except ValueError: return False
        steps.append((sep, words))
        if m: sep, at = m[0], m.end()
    pushes = [i for i, (_, w) in enumerate(steps) if w[:1] == ['git'] and 'push' in w]
    made = [i for i, (_, w) in enumerate(steps) if w[:2] in (['git', 'checkout'], ['git', 'switch']) and any(f in ('-b', '-c', '--create') and n == dst for f, n in zip(w[2:], w[3:]))]
    if len(pushes) != 1 or len(made) != 1 or made[0] > pushes[0]: return False
    # Only ordinary work in this checkout can inherit the new-branch exception.
    # A change of repository or remote needs its own decision.
    for sep, words in steps[made[0] + 1:pushes[0]]:
        if sep != '&&' or not words: return False
        if words[0] in ('echo', 'printf'): continue
        if words[:1] != ['git'] or words[1:2] not in (['add'], ['commit'], ['diff'], ['status'], ['log']): return False
    sep, push = steps[pushes[0]]
    if push[-1:] == ['2>&1']: push = push[:-1]
    return (sep == '&&' and push[:2] == ['git', 'push'] and push[-2:] == ['origin', ref]
            and set(push[2:-2]) <= {'-u', '--set-upstream', '-q', '--quiet'})


def _there(a: dict, cwd: str) -> bool:
    "Is step `a` judged by its launcher where it runs (a walled agent's line, acts)? A card's CLI called by its name - a full path skips the launcher."
    from . import spawn
    first = str(a.get('command') or '').split(' ', 1)[0]
    # ...ONE JUDGE PER ACT (his live task, 2026-12-19: a script's `gh api ... merge` on a repo he trusts was a card - read here from the script's
    # text - though its launcher judges that same call as it runs, on its real repo and folder, and runs it with the card's sign-in)
    if first in ('gh', 'glab'): return True
    return a.get('refs') is not None and first == 'git' and bool(a.get('moved') or not spawn.git_top(folder(cwd, a.get('to') or '')))


# A PUSH IS AS ITS GRAMMAR AND ITS BRANCH SAY (the owner, 2026-11-30: "create a new branch i don't care about" - and #2, a push to the default
# branch waits): a force, a delete or a mirror throws work away (destroy_repo); a push to the default branch, to a branch that publishes a site or a
# deploy, of every branch or of tags ships; any other branch is the agent's own (branch) - and where it lands unread is a ship, never a guess
# ...as git reads them: short flags run together (`-fu`), a long one cut short (`--del`)
_FORCE = re.compile(r'^(-[nvqu46]*[fd][a-zA-Z46]*|--force(-.*)?|--de\w*|--m\w*|--pru\w*)$')
_EVERY = re.compile(r'^--(al\w*|ta\w*|br\w*|fol[\w-]*)$')
_SHIPS = {'gh-pages', 'production', 'prod', 'deploy', 'release', 'live'}
def default_branch(cwd: str) -> str | None:
    "The branch origin's HEAD names, else main or master where origin has one - '' where nothing says, None where git could not be asked."
    from .agents import _git
    if not cwd: return ''
    try:
        if (b := (_git(cwd, 'symbolic-ref', '--short', 'refs/remotes/origin/HEAD') or '').strip()): return b.split('/', 1)[-1]
        return next((b for b in ('main', 'master') if _git(cwd, 'rev-parse', '--verify', '--quiet', f'refs/remotes/origin/{b}')), '')
    except Exception: return None


_ELSEWHERE = r'''\s(-c\s*|--config-env[=\s])['"]?(?!push\.(default=(current|simple|nothing)|autosetupremote=))(push|remote|branch|url)\.'''


def _on(a: dict, cwd: str) -> dict:
    """A push of the branch it stands on, after its line switched branches, pushes the one switched to (TQ-1676: `git checkout main && git push`
    was read by the branch before it). Where a step before it may not have run (`;`), it may be either, and each is read."""
    from .agents import _git
    from . import spawn
    refs, at = [r for r in a.get('refs') or [] if r], folder(cwd, a.get('to') or '')
    if not a.get('on') or any(r not in ('HEAD', '@') for r in refs) or not (top := spawn.git_top(at)): return a
    on = [(n, made) for to, n, made in a['on'] if to == '?' or spawn.git_top(folder(cwd, to)) == top]          # ...a switch in this same checkout, whatever folder of it
    if not on: return a
    # ...`git checkout <word>` may name a file: only a branch this checkout has, or one the line makes, moves it
    real = lambda n: any(_git(at, 'rev-parse', '--verify', '--quiet', f'refs/{k}/{n}') for k in ('heads', 'remotes/origin'))
    names = [n for n, made in on if made or n == '?' or real(n)]
    return {**a, 'refs': [names[-1]] if names and a.get('sure') and not any(to == '?' for to, *_ in a['on']) else [*dict.fromkeys(names), 'HEAD']}


def _is_branch(name: str, a: dict, at: str) -> bool:
    from .agents import _git
    n = name.removeprefix('refs/heads/')
    if n in [x for _, x, _ in a.get('on') or []]: return True
    from . import spawn
    try: return not spawn.git_top(at) or bool(_git(at, 'rev-parse', '--verify', '--quiet', f'refs/heads/{n}'))        # ...no checkout there: git itself pushes nothing
    except Exception: return False           # ...git could not say: read as what ships


def _origins(a: dict, cwd: str) -> str:
    """The folder whose own origin a push goes to: its checkout, also where the line names that same repo by URL - and where the checkout is a clone
    of a folder on this computer, that folder (the owner's live review, 2026-12-30: a pull request's branch pushed by URL from such a clone was
    held as a release each time). '' for any other place."""
    at, to = folder(cwd, a.get('to') or ''), str(a.get('to') or '')
    if to == '' or to.startswith('@'): return at
    said = str(a.get('command') or '').lower()
    for _ in range(2):
        if any(h in said and r.lower() == to.lower() for h, r in _remote(at)): return at
        at = _origin_folder(at)
        if not at: return ''
    return ''


def _origin_folder(cwd: str) -> str:
    "The folder on this computer `cwd` was cloned from - '' where its origin is a URL."
    from .agents import _git
    try: o = (_git(cwd, 'remote', 'get-url', 'origin') or '').strip() if cwd else ''
    except Exception: return ''
    return o if o and os.path.isabs(o) and os.path.isdir(o) else ''


def _push(a: dict, cwd: str) -> dict:
    if a.get('refs') is None: return a
    from . import gate
    fl, refs = a.get('flags') or [], [r for r in a['refs'] if r]
    if any(_FORCE.match(f) for f in fl) or any(r.startswith(('+', ':')) for r in refs):
        return {**a, 'kind': 'destroy_repo', 'what': 'force-push or delete a branch on the remote', 'why': pp.why('destroy_repo')}
    if any(_EVERY.match(f) for f in fl): return a
    # ...A BRANCH RUNS FREE ONLY TO ITS OWN ORIGIN (the owner's live coding task, 2026-12-06: a branch pushed by URL to another person's fork ran
    # with no press once a wrongly held setting stopped hiding it): any other remote, URL or folder carries his code off to someone else
    if not (home := _origins(a, cwd)) and a.get('to') != '': return a
    # ...EVERY BRANCH A PUSH NAMES IS READ (TQ-1676): a pattern takes main with it, a tag ships, and of several each must be the agent's own
    if any('*' in r or '?' in r or r == 'tag' or re.search(r'(^|:)refs/(?!heads/)', r) for r in refs): return a
    if re.search(_ELSEWHERE, str(a.get('command') or ''), re.I): return a          # ...git told, on the line, to push elsewhere
    if len(refs) > 1: return {**a, 'kind': 'branch', 'why': ''} if all(_push({**a, 'refs': [r]}, cwd).get('kind') == 'branch' for r in refs) else a
    # ...A NAME IS A BRANCH ONLY WHERE GIT SAYS SO (the loop review, 2026-12-27): `git push origin v1.0` pushes the tag, and a tag releases - only a
    # branch this checkout has, or one the line itself makes, is read as one
    src, _, dst = (refs[0] if refs else '').partition(':')
    if src not in ('', 'HEAD', '@') and not dst.startswith('refs/heads/') and not _is_branch(src, a, folder(cwd, a.get('to') or '')): return a
    br = gate.target(a, cwd)[1]
    # ...and where git could not say which branch is the default, any push ships: a branch unread is never "his to not care about"
    if not br or br in _SHIPS or br in {'main', 'master'} or (d := default_branch(home)) is None or br == d: return a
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
            or (w[:2] == ['worktree', 'remove'] and any(re.fullmatch(r'-f+|--force', f) for f in flags))
            or (sub == ['checkout'] and ({'-f', '--force'} & set(flags) or bool(set(path) & _WHOLE)))
            or (sub == ['restore'] and bool(set(path) & _WHOLE) and not ({'--staged', '-S'} & set(flags) and not {'--worktree', '-W'} & set(flags)))
            or (sub == ['stash'] and w[1:2] in (['drop'], ['clear'])) or (sub == ['update-ref'] and bool({'-d', '--delete'} & set(flags)))
            or (sub == ['reflog'] and w[1:2] in (['expire'], ['delete'])) or sub in (['prune'], ['filter-branch'], ['filter-repo'])
            or (sub == ['gc'] and any(re.fullmatch(r'--prune=(now|all)', f) for f in flags)))


# A PRACTICE REPO THE AGENT MADE IN ITS OWN WORK FOLDER IS ITS TO RESET (the owner, 2026-12-24: "yes do it"). Every folder the step could run in is
# read - a `cd` may have failed - and each must hold a whole repo of the task's own: no worktree, no remote but another folder of the task's
_ELSE_REPO = re.compile(r'git.?dir|work.?tree|commondir|alternate', re.I)
_BROUGHT = re.compile(r'\b(clone|ln|mklink|junction|symboliclink|hardlink)\b', re.I)
_FIRST_CD = re.compile(r"""\s*(?:cd|set-location(?:\s+-literalpath)?)\s+(?:"[^"]*"|'[^']*'|[^\s;&|()<>]+)\s*(?:&&|;|\n)""", re.I)
def _own_repo(raw: str, line: list, i: int, cwd: str, own: tuple) -> bool:
    "Does the i-th step of the line, one that throws work away, run only in a repo of its task's own (`own`: its())? Whatever cannot be read says no."
    if not own or not cwd or line[i].via or _name(str(line[i][0])) != 'git' or _ELSE_REPO.search(raw): return False
    def go(at, to, env):
        to = sp.expand(to, env)
        if to is None or sp.UNREAD in to or re.search(r'[$`(%*]', to): raise ValueError(to)
        return [os.path.normpath(os.path.join(d, _path(to))) for d in at]
    at = [cwd]
    try:
        for n, c in enumerate(line[:i]):
            argv = launched(c, lambda t: _name(t) in MOVES | {'.', 'source'} | _REMOTE | {'ssh'})
            if not argv or (tool := _name(argv[0])) not in MOVES | {'.', 'source'} | _REMOTE | {'ssh'}: continue
            to = [t for t in argv[1:] if not re.match(r'^(/\w|-\w+)$', t)]
            if tool not in MOVES or tool in ('popd', 'pop-location') or len(to) != 1 or to[0] == '-': return False
            new = go(at, to[0], c.env)
            at = new if n == 0 and _FIRST_CD.match(raw) and os.path.isdir(new[0]) else [*dict.fromkeys(at + new)]
            if len(at) > 32: return False
        a = [str(t) for t in line[i]][1:]
        while a and a[0].startswith('-'):
            if a[0] == '-C': at = go(at, a[1], line[i].env)
            elif a[0] not in ('-c', '--no-pager'): return False
            a = a[1 if a[0] == '--no-pager' else 2:]
    except (ValueError, IndexError): return False
    init = any(_name(str(c[0])) == 'git' and _words(c)[1][:1] == ['init'] for c in line[:i])
    return all(_its_repo(d, own[0], init, bool(_BROUGHT.search(raw))) for d in at)


def _its_repo(d: str, root: str, init: bool, brought: bool) -> bool:
    "Is what git finds from folder `d` a repo wholly inside `root` - or nothing yet, on a line that makes one itself (`init`) and brings none in?"
    from . import spawn
    from .agents import _git_rc
    if not (_under(_real(d), root) or _real(d) == _real(root)): return False
    top = spawn.git_top(d)
    if not top or not os.path.isdir(d):
        if brought or not (init or os.path.isdir(d)) or os.path.exists(os.path.join(d, 'objects')): return False       # ...a bare repo is not read here
        if not top: return True
    g = os.path.join(top, '.git')
    if not (_under(_real(top), root) and os.path.isdir(g) and _under(_real(g), root)): return False                     # ...a worktree's .git is a file
    if any(os.path.exists(os.path.join(g, *x)) for x in (('commondir',), ('objects', 'info', 'alternates'))): return False
    rc, got = _git_rc(top, 'config', '--list')
    if rc: return False
    for k, _, v in (l.partition('=') for l in got.splitlines()):
        if k.lower() == 'core.worktree': return False
        if re.match(r'remote\..*\.(push)?url$', k, re.I) and not (re.fullmatch(r'([a-zA-Z]:)?[^:]+', v) and _under(_real(os.path.join(top, _path(v))), root)): return False
    return True


# A REMOTE RESOURCE TORN DOWN (the review: `terraform destroy`, `kubectl delete ns prod`, `aws s3 rb --force`): the clouds' and clusters' own CLIs,
# by a destroy verb among their subcommand's words - their reads, plans and applies run as before
_CLOUD = {'terraform', 'tofu', 'terragrunt', 'pulumi', 'kubectl', 'oc', 'helm', 'aws', 'gcloud', 'gsutil', 'az', 'doctl', 'heroku', 'flyctl', 'fly',
          'vercel', 'wrangler', 'netlify', 'firebase', 'eksctl', 'hcloud', 's3cmd', 'rclone', 'linode-cli', 'scw', 'ibmcloud'}
_DESTROY = {'destroy', 'delete', 'rb', 'rm', 'remove', 'terminate', 'uninstall', 'purge', 'drop', 'deprovision', 'deletefile', 'rmdir'}
def _torn_down(tool: str, w: list, flags: list) -> bool:
    return tool in _CLOUD and (any(_DESTROY & set(re.split(r'[:_-]', t.lower())) for t in w[:4]) or {'-destroy', '--delete'} & set(flags))
# ...AND A MESSAGE SENT THROUGH ONE WAITS LIKE ANY SEND (the permission audit, 2026-12-06: `aws ses send-email` and `aws sns publish` ran with no
# card, where a mail by sendmail or by his mail connection is his press): a send or publish verb among the same subcommand words
_SEND = {'send', 'publish'}
def _sent(tool: str, w: list) -> bool:        # ...a subcommand's own word, never a file it names (`aws s3 cp send-list.csv ...`)
    return tool in _CLOUD and any(_SEND & set(re.split(r'[:_-]', t.lower())) for t in w[:4] if re.fullmatch(r'[A-Za-z][\w:-]*', t))
# ...AND WHAT IS RUNNING CHANGED THROUGH ONE IS A SHIP (the owner, 2026-12-06: "kubectl/terraform apply, helm upgrade, vercel deploy etc: WAIT, as
# shipping"): an apply, a deploy or an upgrade as the subcommand's own verb. A plan, a dry run and every look run - `kubectl get deploy` names
# a thing after a look, and `aws deploy list-applications` looks at the service of that name
_APPLY, _LOOK = {'apply', 'deploy', 'upgrade', 'up', 'rollback', 'promote'}, {'get', 'describe', 'list', 'ls', 'show', 'logs', 'status', 'history', 'view', 'diff', 'plan'}
def _applied(w: list, flags: list) -> bool:
    ws = [t.lower() for t in w[:3] if re.fullmatch(r'[A-Za-z][\w:-]*', t)]
    i = next((k for k, t in enumerate(ws) if t.split(':')[-1] in _APPLY), None)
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
# A COMMAND RUN ON ANOTHER COMPUTER (presspolicy 'remote_run'): the remoting tools, read by their own grammar - a target computer named
_REMOTE = {'enter-pssession', 'etsn', 'new-pssession', 'nsn', 'winrs', 'psexec', 'psexec64', 'paexec', 'plink'}
_REMOTE_AT = {'invoke-command': ('-computername', '-cn', '-session', '-hostname', '-vmname', '-containerid'), 'icm': ('-computername', '-cn', '-session', '-hostname'),
              'schtasks': ('/s',), 'wmic': ('/node',), 'invoke-wmimethod': ('-computername',), 'invoke-cimmethod': ('-computername', '-cimsession')}
def _runs_elsewhere(tool: str, argv: list, w: list) -> bool:
    if tool in _REMOTE: return True
    if tool == 'ssh': return len(w) >= 2         # ...a host and a command after it; `ssh host` alone is a sign-in he types himself
    low = [str(x).lower().split(':')[0] for x in argv[1:]]
    return any(a == f or a.startswith(f + ':') for a in low for f in _REMOTE_AT.get(tool, ()))
_LOCAL = ('git', 'dd', 'ssh', *_SQL, *_SYSTEM, *_SYSTEM_SUB, *_CLOUD, *_REMOTE, *_REMOTE_AT)
# ...AND WHICH COMPUTER, AS WHOM - read by the same tools' own grammar, for a yes that stands for ONE system (systemaccess): ssh's destination,
# port and user; the flag that names a computer. A line that signs in as somebody it names, routes through another host or a config of its
# own, or names several computers, names none this can stand behind ('' - its card is asked each time, as ever)
_HOST = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]*$')
_AT, _AS = ('-computername', '-cn', '-hostname', '/s', '/node'), ('-credential', '-username', '-keyfilepath', '-certificatethumbprint', '/u', '/user')
def _computer(tool: str, a: list) -> tuple:
    "(computer[:port], account) one remoting command names - ('', '') where the line does not spell them out."
    import getpass
    host, port, user = '', '', ''
    if tool == 'ssh':
        i = 0
        while i < len(a) and a[i].startswith('-') and len(a[i]) > 1:
            f, v = a[i][1], a[i][2:]
            if f in 'oFJ': return '', ''
            if f in sp._SSH_VALUED and not v: i += 1; v = a[i] if i < len(a) else ''
            port, user = (v if f == 'p' else port), (v if f == 'l' else user)
            i += 1
        if i < len(a): user, host = a[i].rsplit('@', 1) if '@' in a[i] else (user, a[i])
    elif tool in _REMOTE_AT:
        for i, t in enumerate(a):
            f, _, v = t.lower().partition(':')
            nxt = t.partition(':')[2] if v else a[i + 1] if i + 1 < len(a) else ''
            if f in _AS: return '', ''
            if f in _AT: host = nxt
            if f == '-port': port = nxt
    host = host.strip('"\'')
    if not _HOST.match(host) or port and not port.isdigit() or user and not _HOST.match(user): return '', ''
    return host.lower() + (f':{port}' if port else ''), user or getpass.getuser()
def elsewhere(cmd: str) -> list:
    "[(tool, computer[:port], account)] for each command of a line that runs on another computer (_runs_elsewhere), in the order they run."
    # ...a name the line gives one plain value (`$server='web01'`) is that value: the computer is spelled out, only one line higher
    named = {}
    for k, v in re.findall(r"\$(\w+)\s*=\s*([^\n;]*)", str(cmd or '')): named.setdefault(k.lower(), []).append(v.strip())
    known = {'$' + k: vs[0].strip('\'"') for k, vs in named.items() if len(vs) == 1 and re.fullmatch(r"'[\w.-]+'|\"[\w.-]+\"", vs[0])}
    out = []
    for c in sp.walk(shell_text(str(cmd or ''))):
        argv = launched(_unalias(c), lambda t: _name(t) in _LOCAL)
        tool = _name(argv[0]) if argv else ''
        if tool and _runs_elsewhere(tool, argv, _words(argv)[1]): out.append((tool, *_computer(tool, [known.get(str(t).lower(), str(t)) for t in argv[1:]])))
    return out


# WHAT A LINE CHANGES THAT NO RULE HOLDS (the owner, 2026-12-18: a system he approved for a task is READ there without asking - "anything that
# writes, changes, deletes, sends, pays, installs or deploys there is still its own card every time"). The rulebook lets a commit, an install or
# a service's restart run in the agent's own sandbox, so acts() names none of them; run as him, on a system he said yes to, they are not reading.
# Read by each program's own grammar, as every step here is - and only for the programs that have one: a script's own work is not on its line.
#   git   - every verb but the ones that only read (GIT_READS: None any form of it, else the word that may follow)
#   a database's CLI - any statement but a read, by the one reader of SQL (db.read_only); a query it cannot see is not a read
#   a package manager - the verbs that put a program on, take one off or change which one is there
#   PowerShell - a cmdlet says what it does in its own name (Verb-Noun): the verbs that look, pick, count, shape and print read; any other changes
#   a file written - by the shell's own redirection, or by the programs that write, copy or delete one (readgate's lists; DELETERS), wherever it is
GIT_READS = {**dict.fromkeys('status log diff show blame grep shortlog describe rev-parse rev-list ls-files ls-tree ls-remote cat-file merge-base '
                             'whatchanged for-each-ref show-ref name-rev cherry version help'.split()),
             'branch': {''}, 'tag': {''}, 'config': {''}, 'remote': {'', 'show', 'get-url'}, 'stash': {'list', 'show'}, 'worktree': {'list'},
             'reflog': {'', 'show'}, 'submodule': {'', 'status', 'summary'}}
_PACKAGERS = frozenset({*PUBLISH, 'pip', 'pip3', 'pipx', 'uv', 'conda', 'mamba', 'brew', 'apt', 'apt-get', 'dnf', 'yum', 'zypper', 'pacman', 'apk', 'snap',
                        'flatpak', 'choco', 'winget', 'scoop', 'go', 'bun', 'deno', 'msiexec'})
_INSTALLS = frozenset('install i add get uninstall remove rm un update upgrade up ci link unlink import restore sync dist-upgrade full-upgrade '
                      'autoremove purge reinstall'.split())
_SQL_SAID = {'-q', '-c', '-e', '--command', '--execute', '--eval', '-query', '--query', '-cmd'}       # ...the flags that carry the statement itself
_NOWHERE = ('/dev/null', '$null', 'nul', '1', '2')
# ...Windows' own administration tools: the word that makes a line of one a look - without it the line changes something (`schtasks /delete /s web01` was
# read as a look, and a yes to reading that computer covered it)
_ADMIN_CHANGES = frozenset('create delete change run end call set config start stop pause continue control failure add import restore load unload copy'.split())
_ADMIN_READS = {'schtasks': {'query'}, 'sc': {'query', 'queryex', 'qc', 'qfailure', 'qdescription'}, 'reg': {'query'}, 'wmic': {'get', 'list'}}
PS_READS = frozenset('get test measure select sort format compare find search resolve show where foreach group out convertto convertfrom write join split'.split())
def _sql_reads(argv: list, cwd: str) -> bool:
    "Is every statement this database CLI's line carries - its flags' and its script files' - a read? False where it carries none this can see."
    from . import db
    a = [str(x) for x in argv[1:]]
    qs = [a[i + 1] for i, t in enumerate(a[:-1]) if t.lower() in _SQL_SAID] + [t for t in a[1:] if ' ' in t.strip() and not t.startswith('-')]
    for i, t in enumerate(a[:-1]):
        for f in a[i + 1].split(',') if t.lower() in _SQL_FILE else ():
            try: qs.append(open(f if os.path.isabs(f) or not cwd else os.path.join(cwd, f), encoding='utf-8', errors='replace').read(1_000_000))
            except OSError: return False
    try: return bool(qs) and all(db.read_only(q) for q in dict.fromkeys(qs))
    except ValueError: return False
def changes(cmd: str, cwd: str = '') -> list:
    "The steps of a line that change something by their program's own grammar and wait for nothing by the rulebook - [] for a line that names none."
    from . import readgate
    out = []
    for c in sp.walk(shell_text(str(cmd or ''))):
        argv = [str(t) for t in launched(_unalias(c), lambda t: _name(t) in ('git', *_SQL, *_PACKAGERS))]
        if any('>' in op and not str(t).startswith('&') and str(t).lower() not in _NOWHERE for op, t in c.redirs):
            out.append(pp.act('write_local', 'write a file', tool='>', command=(c.raw or '')[:400]))
        if not argv: continue
        tool, w = _words(argv)
        if tool in readgate._WRITERS or tool in readgate._WHOLE or tool in readgate._COPIES or tool in DELETERS:
            out.append(pp.act('write_local', f'write, copy or delete a file ({tool})', tool=tool, command=' '.join(argv)[:400])); continue
        if tool.startswith(('python', 'py')) and '-m' in argv[1:-1] and _name(argv[argv.index('-m') + 1]) in _PACKAGERS:
            argv = argv[argv.index('-m') + 1:]; tool, w = _words(argv)
        low, line = [x.lower() for x in w], ' '.join(argv)[:400]
        if tool == 'git':
            forms = GIT_READS.get(low[0], ()) if low else None
            if (forms is not None and (low[1] if len(low) > 1 else '') not in forms) or any(t.startswith('--output') for t in argv):
                out.append(pp.act('commit', f"change the repository (git {' '.join(w[:1])})", tool='git', command=line))
        elif tool in _SQL:
            if not _sql_reads(argv, cwd): out.append(pp.act('write_local', f'change data in a database ({tool})', tool=tool, command=line))
        elif tool in _PACKAGERS:
            if tool == 'msiexec' or set(low[:2]) & _INSTALLS: out.append(pp.act('write_local', f"install, remove or update a program ({tool} {' '.join(w[:2])})", tool=tool, command=line))
        elif tool in _ADMIN_READS:
            if not _ADMIN_READS[tool] & (said := {str(t).lower().lstrip('/') for t in argv[1:]}) or said & _ADMIN_CHANGES: out.append(pp.act('write_local', f'change something ({tool})', tool=tool, command=line))
        elif (m := re.fullmatch(r'([a-z]+)-[a-z][\w.]*', tool)) and m[1] not in PS_READS and tool != 'invoke-command':
            out.append(pp.act('write_local', f'change something ({tool})', tool=tool, command=line))
    return out
# A PROGRAM WHOSE OWN STEPS ARE NOT ON THE LINE (the owner, 2026-12-18: "one approval should not cover everything"): a script, a language's own
# code, a task a runner reads out of its file. What it writes cannot be read from the line that starts it, so no yes to a system stands for it
_TASKS = frozenset({'make', 'gmake', 'just', 'task', 'npx', 'bunx', 'pnpx', 'tox', 'nox'})
_TASK_VERBS = frozenset({'run', 'run-script', 'test', 'start', 'exec', 'x', 'dlx'})
def runs(cmd: str) -> list:
    "The steps of a line that run code the line does not show - [] for a line whose every step is its program's own words."
    from . import floor, readgate
    lang = lambda n: re.sub(r'[\d.]+$', '', n) in readgate.LANGS
    named = lambda t: bool(floor._is_script(t) or re.search(r'[\\/]', t))       # ...a program named by its file, never by a command's name
    out = []
    for c in sp.walk(shell_text(str(cmd or ''))):
        argv = launched([str(t) for t in _unalias(c)], lambda t: named(t) or lang(n := _name(t)) or n in sp.SHELLS or n in _TASKS or n in _PACKAGERS)
        tool, w = _words(argv)
        if not tool: continue
        said = argv[0]
        low, flags = [x.lower() for x in w], {a.lower() for a in argv[1:] if a.startswith(('-', '/'))}
        what = ('a script' if named(said) else
                'its own code' if lang(tool) and not ('-m' in flags and set(low) & _PACKAGERS) else
                'a script' if tool in sp.SHELLS and w and not flags & {f for fs in _FLAG.values() for f in fs} else
                'a task' if tool in _TASKS or tool in _PACKAGERS and low[:1] and low[0] in _TASK_VERBS else '')
        if what: out.append(pp.act('unknown', f'run {what} whose own steps are not on its line ({tool})', tool=tool, command=' '.join(argv)[:400]))
    return out
def _local(cmd: str, cwd: str = '', own: tuple = ()) -> list:
    raw = shell_text(str(cmd or ''))
    out, line_ = [], sp.walk(raw)
    for i, c in enumerate(line_):
        argv = launched(_unalias(c), lambda t: _name(t) in _LOCAL)
        if not argv: continue
        tool, w, flags = _name(argv[0]), _words(argv)[1], [str(t) for t in argv[1:] if str(t).startswith('-')]
        line = ' '.join(argv)[:400]
        if _runs_elsewhere(tool, argv, w):
            out.append(pp.act('remote_run', f'run a command on another computer ({tool})', tool=tool, command=line))
        elif tool == 'git':
            if _git_gone(argv, w, flags) and not _own_repo(raw, line_, i, cwd, own):
                out.append(pp.act('destroy_repo', f"throw away work in the repository (git {' '.join([*w[:1], *flags[:2]])})", tool='git', command=line))
        elif tool in _SQL and destroys(_sql_text(argv, raw, cwd)):
            out.append(pp.act('destroy_data', f'delete data in a database ({tool})', tool=tool, command=line))
        elif _torn_down(tool, w, flags):
            out.append(pp.act('delete_outside', f"delete or tear down something through {tool} ({' '.join(w[:3])})", tool=tool, command=line))
        elif _sent(tool, w):
            out.append(pp.act('post', f"send a message through {tool} ({' '.join(w[:3])})", tool=tool, command=line))
        elif tool in _CLOUD and (_applied(w, flags) or tool == 'vercel' and '--prod' in flags):
            out.append(pp.act('ship', f"change what is running through {tool} ({' '.join(w[:3])})", tool=tool, command=line))
        elif _system_write(tool, argv, c.redirs):
            out.append(pp.act('dangerous_system', f'change the system ({tool})', tool=tool, command=line))
        # ...`Format = ...` in a PowerShell property list (`@{ Name = ...; Format = ... }`) names a property, never runs format (his live task,
        # 2026-12-19: a script reading a WAV header was a card) - none of these takes a bare `=` as its first word
        elif tool in _SYSTEM and not (tool == 'crontab' and flags[:1] == ['-l']) and not (tool == 'format' and not w) and argv[1:2] != ['=']:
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
    raw = _HEAD_SET.sub(r'\1HEAD', _HEAD_NAME.sub('HEAD', raw))
    on, aimed, sure = [], False, _all_ran(raw)
    out, moved, here = [], False, ''        # here: the folder a `cd` moved the line to - '' none, None one only the run can give
    for c in sp.walk(raw, comments):
        whole, argv = c, launched(_unalias(c), lambda t: _name(t) in _TOOLS | _HTTP)   # `timeout 60 git push` is git's push - its env still aims it
        tool, w = _words(argv)
        if tool in MOVES:
            # ...A `cd` INTO A CHECKOUT IS THAT CHECKOUT (his live tasks, 2026-12-19: `Set-Location -LiteralPath '<checkout>'; gh pr merge ...` was a
            # card on a repo he trusts): a folder the line spells, or set in its own variable, is read through; any other move is the run's
            moved, to = True, next((x for x in w if not re.match(r'^/\w$', x)), None)
            to = None if tool in ('popd', 'pop-location') or to is None else sp.expand(to, c.env)
            here = None if here is None or to is None or sp.UNREAD in to or re.search(r'[$`(%]', to) or to.startswith('~') \
                else os.path.normpath(os.path.join(here, _path(to)))           # ...a relative one is read against the folder the step runs in (folder)
        push = tool == 'git' and w[:1] in (['push'], ['send-pack'])
        at = _moved(_to('git', whole, ['push']), here) if tool == 'git' else ''
        if tool == 'git' and w[:1] in (['checkout'], ['switch']) and (n := _switched(argv, w)): on.append((at, *n))
        aimed = aimed or tool == 'git' and (w[:1] == ['remote'] and w[1:2] in (['add'], ['set-url'], ['rename'], ['rm'], ['remove']) and 'origin' in w
                                            or w[:1] == ['config'] and len(w) > 2 and w[1] != 'get' and any(re.match(r'(remote|url|branch)\.|push\.(?!autosetupremote)', x, re.I) for x in w[1:3]))
        key = 'git_push' if push else _host_key(tool, argv, w) if tool in HOST_READS else ''
        pub = (tool in PUBLISH and (w[1:2] if tool == 'yarn' and w[:1] == ['npm'] else w[:1]) in (['publish'], ['push'])) or (tool == 'twine' and w[:1] == ['upload']) or (tool == 'docker' and w[:1] == ['push'])
        what = CODE_HOST[key][0] if key else 'publish a package' if pub else MAIL.get(tool)
        # ...its kind is its key's line in the one table (scopes.CODE_HOST), never matched from the words he is shown
        k = ('destroy_repo' if key == 'code_host_api' and (_api_writes(argv) == 'delete' or w[1:2] in (['delete'], ['remove'], ['rm'])) else
             CODE_HOST[key][2] if key else 'ship' if pub else 'post') if what else ''
        if not what and tool in _HTTP and (h := _http(tool, argv))[0]: what, k, key = h
        if what: out.append(pp.act(k, what, tool=tool, command=' '.join(argv)[:400], to='?' if tool in _HTTP or push and aimed else _moved(_to(tool, whole, w), here),
                                   **({'host_act': key} if key else {}),
                                   **({'refs': [_ref(t, c.env, on) for t in w[2:]], 'on': [*on], 'sure': sure, 'flags': [str(t) for t in argv if str(t).startswith('-')]} if push else {}),
                                   **({'moved': True} if push and (moved or re.search(r'(^|\s)-C\s+\S*[$`(%]', ' '.join(map(str, argv)))) else {})))
    return out


# ...the shell's own ways to say "the branch I am on"
_NAMES_HEAD = r'git\s+(?:branch\s+--show-current|rev-parse\s+--abbrev-ref\s+HEAD|symbolic-ref\s+--short\s+HEAD)(?:\s+2>\s*(?:/dev/null|\$null))?'
_HEAD_NAME, _HEAD_SET = re.compile(rf'\$\(\s*{_NAMES_HEAD}\s*\)'), re.compile(rf'(\$\w+\s*=\s*)\(?\s*{_NAMES_HEAD}\s*\)?(?:\.Trim\(\))?(?=\s*(?:[;\n]|$))', re.I)


def _all_ran(raw: str) -> bool:
    "Between the line's first branch switch and its last push, did every step run only as the one before it succeeded: `&&` alone, no `;`, pipe or `!`?"
    raw = re.sub(r'\$\([^()]*\)', ' ', raw); qs = sp.quoted(raw)
    # ...a quote in a comment opens nothing, and would hide what follows it
    if any(not any(a <= m.end(1) < b for a, b in qs) for m in re.finditer(r'''(^|\s)#[^\n]*['"]''', raw)): return False
    parts, i = [], 0
    for a, b in qs: parts.append(raw[i:a]); i = b
    t = re.sub(r'&&\s+', '&& ', ' '.join([*parts, raw[i:]]))
    if not (m := re.search(r'\b(checkout|switch)\b', t)) or t.rfind('push') < m.start(): return False
    a = max(t.rfind(c, 0, m.start()) for c in ';\n&|') + 1                    # ...from the start of its own step, a `!` before it read too
    return not re.search(r'[;\n!|]|(?<![&>])&(?![&>])', t[a:t.rfind('push')])


def _switched(argv: list, w: list) -> tuple | None:
    "(branch, made here) a `git checkout` or `git switch` moves to - '?' where only a run can say, None where it names files."
    a = [str(t) for t in argv]
    if (n := next((v for f, v in zip(a, a[1:]) if f in ('-b', '-B', '-c', '-C', '--create', '--force-create', '--orphan') and a.index(f) > a.index(w[0])), None)): return n, True
    if '--' in a or len(w) != 2: return ('?', False) if '-' in a else None
    return ('?' if re.search(r'[$`]', w[1]) else w[1]), False


def _ref(t: str, env: dict, on=None) -> str:
    "A branch a push names, its variables filled in - '?' where only a run can say, or where it was read before the line switched."
    if not re.search(r'[$`]', t): return t
    v = sp.expand(t, env)
    return '?' if v is None or sp.UNREAD in v or '$' in v or v == 'HEAD' and on else v


def _moved(to: str, here) -> str:
    "Where a step goes once the line moved to `here` (_outward): its own target read from there - '?' where the move is the run's."
    if not here: return '?' if here is None and (to == '' or to.startswith('@')) else to
    return '@' + here if to == '' else '@' + os.path.normpath(os.path.join(here, _path(to[1:]))) if to.startswith('@') else to


# WHERE A STEP GOES, as its tool's own grammar names it (trusted): '' the checkout's own origin, else the owner/name it names, '?' when the
# line names some other place - a URL or another remote for git, another folder, a `cd` before it. The trust is one repository's.
MOVES = {'cd', 'pushd', 'popd', 'chdir', 'set-location', 'sl', 'push-location', 'pop-location'}


def _named(n: str) -> str:
    "owner/name of a repository a GitHub or GitLab CLI flag or URL names - `owner/name`, `HOST/owner/name` or an item's URL; '?' off the code hosts."
    if n == '?': return '?'
    m = re.match(r'^(?:https?://)?(?:([^/\s]+\.[^/\s]+)/)?([\w.-]+/[\w.-]+?)(?:\.git)?(?:/.*)?$', n, re.I)
    if not m or (m.group(1) and m.group(1).lower() not in HOSTS): return '?'
    return m.group(2).lower()


_API_VALUED = {'-X', '--method', '-H', '--header', '-f', '-F', '--field', '--raw-field', '--input', '-q', '--jq', '-t', '--template', '--hostname',
               '--cache', '-p', '--preview'}


def _to(tool: str, argv: list, w: list) -> str:
    a = [str(t) for t in argv]
    env = {t.split('=', 1)[0].upper() for t in a if re.match(r'^[A-Za-z_][A-Za-z0-9_]*=', t)}
    if env & {'GIT_DIR', 'GIT_WORK_TREE', 'GH_REPO', 'GH_HOST', 'GITLAB_HOST'}: return '?'
    if tool == 'git':
        if any(t in ('--git-dir', '--work-tree') or t.startswith(('--git-dir=', '--work-tree=', '--repo', '--receive-pack', '--exec')) for t in a): return '?'
        # ...`git -C <folder>` runs in that folder: '@<folder>', its own origin read where it is checked (trusted) - a worktree of the same repo
        # is the same repo (the owner's live task, 2026-11-19: every push from the agent's worktree was a card on a repo he trusts)
        # ...a folder the script set in its own variable first (`$r = 'C:/src/app'; git -C $r push`) is that folder; one only a run gives is '?'
        at = [sp.expand(a[i + 1], getattr(argv, 'env', None)) for i, t in enumerate(a[:-1]) if t == '-C']
        if len(at) > 1 or (at and (at[0] is None or sp.UNREAD in at[0] or re.search(r'[$`(%]', at[0]))): return '?'
        remote = w[1] if len(w) > 1 else ''
        if remote in ('', 'origin'): return '@' + at[0] if at else ''
        h, r = host_repo(remote) if re.match(r'^([a-z][a-z0-9+.-]*://|[^@/\s]+@)', remote, re.I) else ('', '')
        return r if h in HOSTS and r else '?'
    if tool == 'gh' and ('gh_host' in getattr(argv, 'env', {}) or any(t.split('=', 1)[0] == '--hostname' for t in a)): return '?'   # ...another host
    named = [a[i + 1] for i, t in enumerate(a[:-1]) if t in ('-R', '--repo')] + [t.split('=', 1)[1] for t in a if t.startswith('--repo=')]
    named += [t[2:] for t in a if t.startswith('-R') and len(t) > 2]
    if w[:1] == ['api']:
        rest, end = a[a.index('api') + 1:] if 'api' in a else [], ''
        while rest and not end:
            t = rest.pop(0)
            if t in _API_VALUED: rest = rest[1:]
            elif not t.startswith('-'): end = t
        m = re.match(r'^/?(?:repos|projects)/([^/]+/[^/]+)(?:/|$)', end)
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
        spawn.run([*spawn.git(cwd), 'remote', 'get-url', *(['--push', '--all'] if push else []), 'origin'], capture_output=True, text=True, timeout=5).stdout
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
    if repo and host in ('', 'github.com'):
        from . import githubroute
        route = githubroute.resolve(store, repo)
        if route.reason: return None
        if route.selected: return store.get_connector(route.selected)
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
    # ...WHERE EACH STEP GOES, not what the fetch URL says: a checkout's origin push URLs, every one on the card's own host (an origin that only
    # mentions a code host, `https://evil.example/github/northwind/ledger.git`, or a pushurl set apart from it is not that repository) - or the
    # repo a `gh`/`glab` line names itself, from any folder (his live task, 2026-12-19: a merge on a repo he trusts, run from the agent's own
    # folder, was a card). Every step must reach the one same repo.
    def at(a) -> frozenset:
        to = str(a.get('to') if a.get('to') is not None else '?')
        if to == '?': return frozenset()
        got = frozenset((h, r.lower()) for h, r in _remote(folder(cwd, to), push=True))
        if to == '' or to.startswith('@'): return got
        mine = got if {r for _, r in got} == {to.lower()} else frozenset()        # ...in a checkout of the repo it names: that checkout's host
        if mine or a.get('tool') == 'git': return mine
        return frozenset({('github.com' if a.get('tool') == 'gh' else 'gitlab.com', to.lower())})
    got = {at(a) for a in todo}
    if len(got) != 1 or len(one := next(iter(got))) != 1: return ''
    host, repo = next(iter(one))
    if not (card := repo_card(store, repo, host)): return ''
    return repo if all(may(card, a.get('host_act')) for a in todo) else ''


_PR = re.compile(r'\bpr\s+merge\s+(?:-\S+\s+)*(?:https://\S+/pull/)?#?(\d+)\b')
def explained(store, tid: int, cmd: str, repo: str, about: str) -> str:
    """What the card of a line that works on `repo` says it is about, so he can decide on it (the owner, 2026-12-31: "why is this not givining me
    information if i should approve or not? what is this pr doing??" - a CLI that sends its command alone, Codex, left the merge card a bare
    line): what the pull request says it does and how its checks stand, read from GitHub, then the agent's own words for this call - or, where it
    sent none, the ones it last put on a card of this task for the same repo, said as that."""
    from . import batch, github
    out, n = [], (_PR.search(str(cmd or '')) or [None, None])[1]
    if repo and n and (tok := batch._token(store, repo)):
        try:
            p = github.pr(tok, repo, int(n)); c = github.checks(tok, repo, p['sha'])
            body = next((t for x in re.split(r'\n\s*\n', p.get('body') or '') if (t := ' '.join(x.split())) and not t.startswith(('#', '<!--', '```'))), '')
            out.append(f"#{n} {p.get('title') or ''}".strip() + (f"\n{body[:500]}{'…' if len(body) > 500 else ''}" if body else ''))
            if not c.get('unread'):
                out.append({'success': 'Its checks passed.', 'pending': f"{c['pending']} of its checks {'is' if c['pending'] == 1 else 'are'} still running.", 'none': 'It has no checks.'}.get(c['state'])
                           or f"Failing checks: {', '.join(str(x['name']) for x in c['failed'])}.")
        except Exception as e: logger.info(f'pull request {n} was not read for its card: {str(e)[:160]}')
    if said := ' '.join(str(about or '').split()): return '\n\n'.join([*out, said])
    for r in reversed(store._rows("SELECT CreatedAt, DraftText FROM review WHERE TaskId=? AND Kind='action' AND DraftText LIKE '%\"about\"%'", (tid,))):
        try: was = json.loads(r['DraftText'])
        except ValueError: continue
        if was.get('said_about') and repo and str((was.get('deploy') or {}).get('repo') or '').lower() == repo:
            return '\n\n'.join([*out, f"The agent said earlier: {was['said_about']}"])
    return '\n\n'.join(out)


def in_scripts(cmd: str, cwd: str = '') -> list:
    """What the shell scripts a line runs would ship, send, pay or destroy: `bash release.sh` read as a line that does nothing, and its card said only
    "Run this command as you" over a merge and a deploy (the owner's live app, 2026-12-28)."""
    from . import gate, yolo
    named = str(cmd or '').replace('\\', '/')
    return [a for f, t in gate.scripts(cmd, cwd) if f.suffix.lower() in ('.sh', '.bash', '.ps1') and f.name in named
            for a in acts(t, str(f.parent)) if a.get('kind') in yolo.ASKS | yolo.EYES]


def check(store, tid: int, sid: str, cmd: str, shell: str = 'Bash', cwd: str = '', about: str = '', reads: list = (),
          argv: list = None, waits: bool = False, hold: bool = False, steps: list = None, call_id: str = '') -> dict:
    """The hook's answer for one shell command: {} lets it run; else it is his one card - never the CLI's own prompt in a pane (the owner,
    2026-11-30: every ask is his card, on every road) - and a refusal says so where the call cannot wait (`waits`). ONE step holds the whole command - the line is the agent's, and half of it is not what it asked.
    `about`: the agent's own words for the call (a CLI's shell tool takes a `description`) - the card leads with them (the owner, 2026-11-09)
    `reads`: what it reads outside its work (readgate.judge) - held on the same card; Approve also lets the task read those folders.
    `argv`: the call as the brain's own tool made it, where it gave a list (Codex) - replayed as it is on Approve (replay).
    `waits`: the road that made the call holds it at the call for his press (presswait) - the answer then carries the card's `wait` token,
    and its refusal is what the call is told only if the wait ends with no press (the card stays; his press runs it then).
    `hold`: the agent asked it run as him (command_for) - his card whatever the rulebook lets run, since only his press runs it as him.
    `steps`: the line's steps as the gate's sequence already read them (gate.judged) - never read twice."""
    o, todo = pp.decide((steps if steps is not None else acts(cmd, cwd, **its(store, tid)) if cmd else []) + list(reads or []))
    if o == pp.RUN and not hold: return {}
    from . import gate
    if o == pp.NEVER: return _deny(gate.wall(*pp.wall_of(todo)))
    # ...THE STANDING ANSWERS FIRST (presspolicy.answer): a repo he trusts, or the same step he already approved on this task, runs
    how, said = pp.answer(store, tid, todo, cwd, line=cmd)
    if how in ('trusted', 'approved') and not hold:
        store.audit('task', tid, f'shell_act_{how}', 'taskuary', 'system', {'tools': [a['tool'] for a in todo], 'what': '; '.join(a['what'] for a in todo)})
        if said: store.add_comment_once(tid, 'taskuary', 'agent', said)
        return {}
    # ...A LINE HIS PRESS WOULD REFUSE IS NEVER HIS CARD (locked rule 1; the dev walk, 2026-12-10: a clone, a cd and a push in one line was shown,
    # approved, then refused): what runs here as him at the press - asked so (hold), or a walled agent's - is checked now, by the press's own check
    from . import sandbox
    if cmd and (hold or sandbox.on()) and (no := as_him(store, tid, cmd, cwd, argv=argv)[1]): return _deny(gate.wall(no, CLEAN))
    what, why = ('; '.join(dict.fromkeys(a[k] for a in todo)) for k in ('what', 'why'))
    inner = in_scripts(cmd, cwd) if cmd else []
    if inner: what = '; '.join(dict.fromkeys([*filter(None, [what]), *(a['what'] for a in inner)])); why = '; '.join(dict.fromkeys([*filter(None, [why]), *(a['why'] for a in inner)]))
    # ...a step a trust or an earlier yes let by still waits where it ships or speaks (yolo.ASKS), and the card says that: a merge read "it needs your own sign-in"
    if hold and cmd and not why:
        from .yolo import ASKS
        big = [a for a in acts(cmd, cwd, **its(store, tid)) if a.get('kind') in ASKS]
        what, why = ('; '.join(dict.fromkeys([*filter(None, [s]), *(a[k] for a in big)])) for s, k in ((what, 'what'), (why, 'why')))
    if hold: what, why = what or 'Run this command as you', why or 'it needs your own sign-in, which the wall the agent runs in does not hold'
    ks = gate.keys(todo, cwd, cmd)
    folders = [a['folder'] for a in reads or [] if a.get('folder')]
    writable = [a['folder'] for a in reads or [] if a.get('folder') and a.get('tool') == 'write']
    # ...ONE CARD FOR ONE CALL, EVEN WHEN TWO GATES HEAR IT AT ONCE (recorded on the real CLI, 2026-11-16: the hook and the ACP gate held the
    # same command in the same millisecond, and the card read "2 steps" and ran it twice): the look and the filing are one step
    from . import presswait, systemaccess
    offer_plan = systemaccess.plan(store, tid, dict(command=cmd, shell=shell, cwd=cwd, argv=argv, reads=folders),
                                   create=True, extra=todo, known=None if steps is None else [*(reads or []), *steps]) if cmd and not folders else None
    existing = systemaccess.active(store, tid, offer_plan)
    # ...WHAT RUNS AS HIM IS REMEMBERED TOO, so a try again is not a second ask (yolo.approved_before): never a secret, and never a line his yes to a
    # whole system covers - that yes is taken back in one press, and none may outlive it
    from . import floor
    if cmd and (secret := floor.secret(cmd, cwd, shell)): why = f"{why} - {floor.kept(cmd, cwd, shell) or secret}"      # ...what may hold it for his press (yolo), said on its card
    if hold and cmd and (ks or not todo) and not offer_plan and not floor.kept(cmd, cwd, shell):
        ks += (mine := gate.as_him_keys(cmd, cwd))
        if mine[0] in (yes := pp._yes(store, tid)) and mine[1] not in yes: why = 'you approved this command earlier on this task, but a script it runs has changed since'
    origin_call = call_id or systemaccess.CALL.get()
    d = gate.deploy_step(store, tid, cmd, cwd, shell, steps)
    told = explained(store, tid, cmd, d.get('repo') or '', about) if d else ' '.join(str(about or '').split())
    with _FILING:
        # ...THE SAME CALL MADE AGAIN WAITS ON ITS STANDING CARD (a retry after a restart found its token dead and was answered at once, and his
        # press then ran Taskuary's replay beside the agent's own call): its token is waited on again, so his press is that call's answer
        if (cmd or folders) and (old := _pending(store, tid, sid, cmd, folders)):
            token, rid = json.loads(old.get('DraftText') or '{}').get('wait') or '', old['ReviewId']
            if token and waits: presswait.new(token)
        else:
            from . import proposals
            token = presswait.new() if waits else ''
            from . import permissions
            offer = {} if hold else permissions.offer(store, tid, todo, cwd)
            rid = (proposals.queue(store, tid, {'action': 'shell_act', **offer,
                                         **({'system_offer': offer_plan} if offer_plan else {}),
                                         **({'origin_call': origin_call} if origin_call and offer_plan else {}),
                                         **({'access_id': existing['id']} if existing else {}), 'sid': str(sid), **({'wait': token} if token else {}), 'turn': turn_of(store, tid), 'command': str(cmd), 'shell': shell, 'cwd': cwd or '',
                                         # the card's In: the folder a delete aims at, never the agent's own scratch folder it ran from
                                         # ...a push named by its repo and branch, in his words (gate.words), and what his answer is remembered by
                                         'what': '; '.join(dict.fromkeys(gate.words(a, cwd) for a in [*todo, *inner])) or what, 'why': why,
                                         # ...or the checkout a `git -C` runs in (walk 38: a force-push card read "In TQ-0001", its scratch folder)
                                         'where': next((a.get('where') or folder(cwd, a['to']) for a in todo if a.get('where') or str(a.get('to') or '').startswith('@')), ''),
                                         'keys': ks, 'kinds': sorted({str(a.get('kind')) for a in [*todo, *inner]}),
                                         **({'deploy': d} if d else {}),
                                         **({'argv': [str(x) for x in argv]} if argv else {}),
                                         **({'reads': folders, 'write_folders': writable} if folders else {}),
                                         **({'about': told[:2400]} if told else {}),
                                         # ...its own words alone, for a later card of this repo that comes with none (explained)
                                         **({'said_about': ' '.join(str(about).split())[:1200]} if d and str(about or '').strip() else {})}, 'agent', refused=(miss := [])) or {}).get('reviewId')
            # ...A CARD THAT COULD NOT STAND IS NO WAIT (a hold nobody can see or answer is a dead end): refused at once, and why
            if not rid: return presswait.drop(token) or _deny(gate.wall(f"no card could stand for it ({miss[0] if miss else 'refused'})", 'Nothing ran; try it again.'))
            store.audit('task', tid, 'shell_act_held', 'taskuary', 'system', {'tools': [a['tool'] for a in todo], 'what': what})
        presswait.filed(token, store, tid, rid)    # ...its call waits on the card as it stands: set aside, the call is answered (presswait.wait)
    from .selfclose import CARD_TAIL
    then = 'Taskuary runs this exact command in the same folder' if cmd else 'the folder is open to agents from then on' if folders else 'only this request can proceed'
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
# whose `$name` the line never sets, is passed as the word it is. ONLY what PowerShell itself cannot pass is touched - a whole word `@name`, `@a.csv`,
# `@./a`, `@/a`, `@~/a`, `@C:/a(2).csv` - never part of one: `@C:/a.csv`, `@weekly-report.csv` and `@types/node` arrive whole as they stand, and quoting their first
# letters split them (TQ-1676: his approved upload failed with "Failed to open C" and he was asked again)
_SPLAT = re.compile(r"(?<![\w'\"`$@.=-])@(?:([A-Za-z_]\w*)|(?:[A-Za-z_]\w*\.|\.{0,2}[/\\]|~[/\\])[^\s'\"`$;|&(){}<>,]*|[^\s'\"`$;|&(){}<>,@]+(?:\([\w.-]+\)[^\s'\"`$;|&(){}<>,]*)+)(?=[\s;|&)},]|$)")
def no_splat(cmd: str) -> str:
    qs = sp.quoted(cmd)
    return _SPLAT.sub(lambda m: m[0] if any(a <= m.start() < b for a, b in qs) or m[1] and re.search(r'\$' + m[1] + r'\s*=', cmd, re.I) else f"'{m[0]}'", cmd)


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
    r = spawn.run(replay(p), cwd=cwd or None, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL, env=env, **spawn.BELOW)   # bytes: text() reads them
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
# beside waits for that turn to end: his press is queued and runs when it does (verdicts._queue)
BUSY = 'The agent is working in that folder right now.'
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
# GIT THROUGH THE GATE'S LAUNCHER (gate.git), as gh's is: a walled agent's `git` is Taskuary's on its PATH. Its network verb (gate.NET) comes here for
# that ONE call, with the folder it really runs in - judged there (a branch of its own runs, the default branch or a force waits for his press, a
# repo he trusts per its setting) and run here as him, the sign-in of the host he connected handed to that run; every other verb is git's own, in
# the wall. So any script shape runs (a replay scored far below plain Codex: a clone, a cd and a push in one line were refused, and the agent
# learnt "a lone git line" from refusals). A pull fetches here and merges in the wall (gate.git): its merge would run the repo's filters as him.
# ...only flags that run nothing of the line's own (no -c, -u/--upload-pack of a read, --receive-pack, --exec, --template, --config)
_PUSH_FLAGS = frozenset({'-u', '--set-upstream', '-v', '--verbose', '-q', '--quiet', '-n', '--dry-run', '--progress', '--no-progress', '--porcelain',
                         '-f', '--force', '--force-with-lease', '--force-if-includes', '-d', '--delete', '--tags', '--follow-tags', '--all',
                         '--atomic', '--no-verify', '--mirror', '--prune'})
_READ_FLAGS = frozenset({'-q', '--quiet', '-v', '--verbose', '--progress', '--no-progress', '--single-branch', '--no-single-branch', '--no-tags',
                         '--tags', '--all', '-p', '--prune', '--ff-only', '--rebase', '--no-rebase', '-r', '--heads', '--refs', '--no-checkout', '-n'})
_VALUED = frozenset({'--depth', '-b', '--branch', '--filter', '--shallow-since', '--origin', '-o', '--push-option', '--force-with-lease'})
_PULL_ONLY = frozenset({'--ff-only', '--rebase', '--no-rebase', '-r'})


def _plain(a: list) -> bool:
    "Is argv `a` one network git verb whose flags run nothing of its own - `-C <folder>` the only option before it?"
    from .gate import NET, verb_at
    i = verb_at(a)
    if i >= len(a) or a[i] not in NET or any(a[j] != '-C' for j in range(1, i, 2)): return False
    ok, rest, k = _PUSH_FLAGS if a[i] == 'push' else _READ_FLAGS, a[i + 1:], 0
    while k < len(rest):
        t = rest[k]
        if t in _VALUED and t not in ok: k += 2; continue
        if t.startswith('-') and t not in ok and t.split('=', 1)[0] not in _VALUED: return False
        k += 1
    return True


def _where(a: list, cwd: str) -> tuple:
    "(folder it runs in, the remote URL it reaches, the folder a clone makes or '') of a plain git call (_plain)."
    from . import spawn
    from .gate import verb_at
    i, f = 1, cwd
    while i + 1 < len(a) and a[i] == '-C': f, i = folder(f, '@' + a[i + 1]), i + 2
    if (i := verb_at(a)) >= len(a): return f, '', ''
    verb, pos, k = a[i], [], i + 1
    while k < len(a):
        if a[k] in _VALUED: k += 2; continue
        if not a[k].startswith('-'): pos.append(a[k])
        k += 1
    if verb == 'clone':
        n = next((j for j, p in enumerate(pos) if '://' in p), 0)
        url, to = (pos[n], pos[n + 1:n + 2]) if pos else ('', [])
        return f, url, os.path.normpath(os.path.join(f or '.', to[0] if to else re.sub(r'\.git$', '', url.rstrip('/').rsplit('/', 1)[-1])))
    r = pos[0] if pos else 'origin'
    if '://' in r: return f, r, ''
    try: url = spawn.run([*spawn.git(f), 'remote', 'get-url', *(['--push'] if verb == 'push' else []), r], capture_output=True, text=True, timeout=5,
                         env=_no_git_env(), stdin=subprocess.DEVNULL).stdout.strip()
    except (OSError, subprocess.SubprocessError): url = ''
    return f, url, ''


class _AtCard:
    """A LAUNCHER'S CALL AT ITS CARD, ONE WAIT FOR EVERY PROGRAM IT RUNS HERE (locked rule 3; the owner's live task, 2026-12-31: git waited, `gh` was
    answered "held" at once, so its agent worked on, and his press waited for that turn): held, the call waits for his press however long it takes -
    till its shell is gone or its turn is over, when the card stands for his press to run (perform). `no(out)`: the answer of a call that does not run,
    None once he approved it; `came`: what came of it, written on his card as the call's answer leaves."""
    def __init__(self, store, tid, line: str, what: str):
        from .agenttools import LEFT, turn
        self.store, self.tid, self.line, self.what, self.row = store, tid, line, what, None
        self.left, self.turn = LEFT.get(), turn(store, tid)
    def gone(self) -> bool: return bool(self.left and self.left.is_set()) or self.turn is not None and not self.turn.alive
    def told(self, rid) -> None:
        from .gate import _told
        if not self.gone(): _told({'store': self.store, 'task_id': self.tid}, rid)
    def no(self, out: dict) -> dict | None:
        from . import gate, presswait
        rid, approval = presswait.card_of(out.get('wait')), []
        self.let('approved - what else the line does is its next card')
        got, said = presswait.wait(out['wait'], gone=self.gone, approval=approval) if out.get('wait') else (None, '')
        if got != presswait.APPROVED:
            if got: self.told(rid)
            return {'rc': 1, 'err': said or gate.reason(out)}
        if approval:
            row = presswait.approved_row(self.store, self.tid, approval[0], out['wait'])
            if not row or not self.store.review_execution(row, {'execution': 'running'}):
                return {'rc': 1, 'err': f'No matching saved approval for this call. {self.what} was not started.'}
            self.row = self.store.get_review(approval[0])
    def his(self) -> bool:
        "Did he press this very line himself? Then it is not asked again for what else it is - a press made for him never covers that."
        from .verdicts import yolo_pressed
        return bool(self.row) and not yolo_pressed(self.row)
    def let(self, said: str = "let through - the agent's own call runs it, and its step has the result") -> None:
        "Its card's part is over with nothing run here: the launcher runs the line where it was called, or its next card decides."
        if self.row and self.store.review_execution(self.row, {'said': said}): self.told(self.row['ReviewId'])
        self.row = None
    def came(self, rc, err='', stdout='', *, unknown=False) -> dict:
        if self.row:
            from . import card, ledger
            rid = self.row['ReviewId']
            problem = None if unknown or not (rc or _FAILED_LINE.search(err)) else failed(err or stdout, rc, self.what)[:300]
            result = {'execution': 'unknown'} if unknown else {'exit': rc, 'said': problem or f'{self.what} exited successfully.'}
            if self.store.review_execution(self.row, result, problem):
                self.store.audit('task', self.tid, 'shell_act_unconfirmed' if unknown else 'shell_act_failed' if problem else 'shell_act_done',
                                 'taskuary', 'system', {'review': rid, 'command': self.line[:300], 'said': result.get('said', ''), 'exit': rc})
                if not unknown and not problem:
                    ledger.went(self.store, rid, result)
                    card.went(self.store, self.row)
            self.told(rid)
        return {'rc': rc, 'out': stdout, 'err': err}


def git_run(store, tid: int, sid: str, argv: list, cwd: str = '', waits: bool = True) -> dict:
    """{rc, out, err} of one network git call a walled agent made (gate.git): judged as a line of its own where it runs (gate.check), then run here
    as him (his_git) - {own} where it is git's own in the wall: a read no host he connected reaches. Held, the call waits at its card (`waits`):
    his press runs it here, his no is its answer; one no call waits at any more is run by his press (perform) and its agent woken once."""
    from . import gate, redact, spawn
    from .agenttools import answer
    a = ['git', *[str(t) for t in argv[1:]]]
    if (i := gate.verb_at(a)) >= len(a) or a[i] not in gate.NET: return {'own': True}
    push, (f, url, dest) = a[i] == 'push', _where(a, cwd)
    home = _home(store, f) if push else ''
    if push and host_repo(url)[0] == 'github.com':
        from . import githubroute
        try: githubroute.write_target(store, host_repo(url)[1], home)
        except PermissionError as e: return {'rc': 1, 'err': str(e)}
    try: auth = sign_in(store, tid, url, home=home)
    except PermissionError as e: return {'rc': 1, 'err': str(e)}
    if not push and not auth: return {'own': True}
    line = shlex.join(a)
    if not _plain(a): return {'rc': 1, 'err': answer(not_done=f'`{line[:200]}` was not run as the owner: a flag in it runs a program of its own', next='run it without that flag')}
    if not all(_reach(x) for x in (f, dest) if x):
        return {'rc': 1, 'err': answer(not_done=f'{dest or f} is outside the folders you work in, so nothing was run', next="run it from the task's own folder")}
    run = [*a[:i], 'fetch', *[t for t in a[i + 1:] if t not in _PULL_ONLY]] if a[i] == 'pull' else a
    at = _AtCard(store, tid, line, 'Git'); finish = at.came
    if (out := gate.check(store, tid, sid, shlex.join(run), cwd, waits=waits, launched=True)) and (no := at.no(out)): return no
    try: current = sign_in(store, tid, url, home=home)
    except PermissionError as e: return finish(1, str(e))
    if current != auth: return finish(1, 'The Git connection changed during approval. Review the command again.')
    env, why = his_git(shlex.join(run), cwd, current | ({} if push else {'protocol.file.allow': 'never', 'fetch.recurseSubmodules': 'false'}))
    if why: return finish(1, answer(not_done=f'nothing was run: {why}', next=CLEAN.split('Next: ', 1)[-1]))
    try: r = spawn.run(run, cwd=cwd or None, env=env, capture_output=True, timeout=600, stdin=subprocess.DEVNULL, **spawn.BELOW)
    except subprocess.TimeoutExpired: return finish(124, 'Git timed out. Check the remote before retrying.', unknown=True)
    except OSError as e: return finish(1, redact.secrets(str(e)))
    o, e = redact.secrets(text(r.stdout)), redact.secrets(text(r.stderr))
    store.audit('task', tid, f"walled_{'push' if push else 'git'}_{'failed' if r.returncode or _FAILED_LINE.search(e) else 'done'}", 'taskuary', 'system',
                {'command': line[:300], 'said': (o + e)[-300:]})
    return finish(r.returncode, e, o)


def hosts(store, tid) -> list:
    "The connected code-host cards task `tid` may use - read before any git is asked where its line goes (none: nothing more is asked)."
    from . import connectorcatalog as cat
    from .workstreams import wall
    if not store: return []
    ok = wall(store, tid)
    return [c for c in cat.connected(store, failing=True) if str(c.get('Type')).lower() in ('github', 'gitlab') and ok(c['ConnectorId'])]


def _home(store, f: str) -> str:
    "The repository the checkout a push is made from is of - read only where he has several GitHub connections to tell apart (githubroute.write_target)."
    from . import githubroute
    return repo_of(f) if githubroute.multiple(store) else ''


def sign_in(store, tid, url: str, card: dict = None, home: str = '') -> dict:
    """THE ONE DOOR HIS CODE HOST'S SIGN-IN GOES TO GIT BY: {git config key: value} for one run that reaches `url` over https, from the connected
    code-host card the task may use that reaches its host (its repo's own card first) - handed in the run's env, never in a repo's config, a file
    or anything said. {} where none reaches it. `card`: that card's, whichever host it reaches."""
    import base64
    host, repo = host_repo(url)
    if not str(url).lower().startswith('https://') or not host: return {}
    if host == 'github.com' and not card:
        from . import githubroute
        route = githubroute.resolve(store, repo)
        if route.reason: raise PermissionError(route.reason)
        if on := route.selected or home and githubroute.write_target(store, repo, home):
            card = next((c for c in hosts(store, tid) if c['ConnectorId'] == on), None)
            if not card: raise PermissionError(f'The GitHub connection for {repo} is unavailable to this task.')
    own = (repo_card(store, repo, host) or {}).get('ConnectorId')
    got = [card] if card else sorted((c for c in hosts(store, tid) if card_host(c) == host), key=lambda c: c['ConnectorId'] != own)
    c = next((x for x in (store.get_connector(c['ConnectorId'], with_secret=True) for c in got) if x and x.get('Secret')), None)
    return {f'http.https://{host}/.extraHeader': 'Authorization: Basic ' + base64.b64encode(f"x-access-token:{c['Secret']}".encode()).decode(),
            'credential.helper': ''} if c else {}


def _reach(p: str) -> bool:
    "Is folder `p` one a walled agent writes itself - outside every denied place, or in one given back to it to write (sandbox)?"
    from . import sandbox
    return not any(sandbox._under(p, d) for d in sandbox.denied()) or any(w and sandbox._under(p, b) for b, w in sandbox.back())


# ...AND NOTHING OF THE WALLED AGENT'S RUNS AS HIM ON THE WAY (the escape review, 2026-12-06): it writes in his repos from its own shell - a hook in
# .git/hooks, a program in .git/config - and git Taskuary ran as him would have run it. Every git run as him for a walled agent, free or pressed:
# no hook (core.hooksPath an empty folder in Taskuary's home, which the agent cannot write), no ext:: transport, no GIT_* carried in; and ONE
# (...of http's, only how fast and how much at once is let be: a proxy, a header, a cookie file or a trust setting carries his sign-in away.) ONE
# check (_planted) over every repo it could touch - the folder it runs in and each `-C`, and for a line his press runs whole the task's own
# folder too, every repo under it (a `cd x && git status` reads x's core.fsmonitor) - refuses one whose config names a program, or that holds a
# hook, and a local remote alike, with the fact. Read as the card is raised and again at his press (as_him), and at each call (git_run)
_RUNS = re.compile(r'(core\.(sshcommand|askpass|fsmonitor|gitproxy)|credential\.(.+\.)?helper|gpg\.(.+\.)?program|remote\..+\.(receivepack|uploadpack)'
                   r'|url\..+\.(push)?insteadof|include\.path|includeif\..+\.path|protocol\.(.+\.)?allow|http\.(?!(.+\.)?(postbuffer|lowspeedlimit|lowspeedtime|version|maxrequests)$).+|remote\..+\.proxy)', re.I)
CLEAN = "Taskuary runs git as the owner only where no repo the agent wrote runs a program of its own. Next: take that out of the repo's config or hooks, or ask him to run it"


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


def _runs_in(f: str, remote: bool = False) -> str:
    "Why git run as him in (or, `remote`, pushing into) the repo at `f` would run a program of its own - '' where it runs nothing."
    if (hk := _hooks(f)): return f"{f} holds a hook ({hk})"
    got = _own_config(f)
    if (k := next((k for k, _ in got if _RUNS.fullmatch(k) or remote and k.lower() == 'core.hookspath'), None)): return f"{f}'s own git config sets {k}"
    for k, v in got:
        if not re.fullmatch(r'remote\..+\.(push)?url', k, re.I): continue
        if v.lower().startswith('ext::'): return f"{f}'s remote {v} is a command (ext::)"
        if not remote and (p := _local_remote(v, f)):
            if (why := _runs_in(p, True)): return f'its local remote: {why}'
    return ''


def _hooks(f: str) -> str:
    "The first hook the repo at `f` holds (its .git/hooks, or a bare repo's hooks) - git's own samples are none."
    h = os.path.join(f, '.git', 'hooks') if os.path.isdir(os.path.join(f, '.git')) else os.path.join(f, 'hooks')
    return next(iter(sorted(n for n in (os.listdir(h) if os.path.isdir(h) else []) if not n.endswith('.sample'))), '')


WALK = 200000                   # (a big repo with its packages passed 20,000 and its git was refused, 2026-12-28; ~8,000 a second) folders _planted reads under one root at most - past it, it says so and nothing runs as him
def _planted(roots, walk: bool = False) -> str:
    "Why git run as him over `roots` could run what the walled agent wrote: every repo they are in or hold (_runs_in) - '' where none would."
    from . import spawn
    tops, n = [], 0
    for r in sorted({os.path.normpath(x) for x in roots if x and os.path.isdir(x)}):
        tops.append(spawn.git_top(r))
        for d, subs, files in os.walk(r) if walk else ():
            if (n := n + 1) > WALK: return f'{r} holds more than {WALK} folders - too many to check for a program of the agent\'s'
            if '.git' in subs or '.git' in files: tops.append(d)
            subs[:] = [x for x in subs if x != '.git']
    return next((w for t in dict.fromkeys(os.path.realpath(t) for t in tops if t) if (w := _runs_in(t))), '')


def his_git(cmd: str, cwd: str, auth: dict = None, under: tuple = ()) -> tuple:
    """(env, '') a walled agent's line runs in as him - `auth` the sign-in its run is handed (sign_in) - else (None, why not). `under`: folders
    whose every repo is checked too (_planted) - a whole line's own folder, where a `cd` takes git anywhere under it."""
    from . import config, spawn
    cs = [c for c in sp.walk(shell_text(str(cmd or ''))) if c]
    at = {cwd} | {folder(cwd, '@' + a[i + 1]) for c in cs if _name(c[0]) == 'git' for a in [list(map(str, c))] for i, t in enumerate(a[:-1]) if t == '-C'}
    if (why := _planted(at) or _planted(under, walk=True)): return None, why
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
    # safe.directory only from protected config): his own global config included whole - his sign-in and name stay his - and the safe folders
    kv = [('core.hooksPath', str(none)), ('protocol.ext.allow', 'never'), *(auth or {}).items()]
    env = {**env, 'GIT_CONFIG_COUNT': str(len(kv)), **{f'GIT_CONFIG_{w}_{i}': x for i, (k, v) in enumerate(kv) for w, x in (('KEY', k), ('VALUE', v))}}
    if (safe := sorted(safe - {''})):
        h = Path.home()
        his = [os.environ['GIT_CONFIG_GLOBAL']] if os.environ.get('GIT_CONFIG_GLOBAL') else [str(h / '.config' / 'git' / 'config'), str(h / '.gitconfig')]
        q = lambda s: '"' + str(s).replace('\\', '/').replace('"', '\\"') + '"'
        text = ''.join(f'[include]\n\tpath = {q(p)}\n' for p in his if os.path.isfile(p)) + ''.join(f'[safe]\n\tdirectory = {q(s)}\n' for s in safe)
        (g := config.home() / 'git' / f'safe-{hashlib.sha1(text.encode()).hexdigest()[:12]}.gitconfig').parent.mkdir(parents=True, exist_ok=True)
        if not g.exists(): g.write_text(text, encoding='utf-8')
        env['GIT_CONFIG_GLOBAL'] = str(g)
    return env, ''


# Only a literal push can use the launcher's checkout-only check. A shell expression,
# a different replay argv or a local destination still needs the whole workspace scan.
_GITHUB_PUSH = re.compile(
    r"git (?:-C (?:'[A-Za-z0-9_./: -]+'|[A-Za-z0-9_./:-]+) )?push (?:-u |--set-upstream )?"
    r"(?:origin|https://github\.com/[\w-]+/[\w.-]+/?) [\w./-]+(?::[\w./-]+)?", re.ASCII)


def _one_push(cmd: str, cwd: str, argv=None) -> tuple:
    "(the checkout, its address) of a line that is one literal push to GitHub and nothing else - ('', '') for any other."
    if not (cwd and _GITHUB_PUSH.fullmatch(cmd)): return '', ''
    a = shlex.split(cmd)
    # Codex records the shell and its script separately. Only the same script qualifies.
    wrapped = (argv and len(argv) >= 3 and argv[-1] == cmd and _name(argv[0]) != 'cmd'
               and argv[-2].lower() in _FLAG.get(_name(argv[0]), ())
               and all(x.lower() in ('-noprofile', '-noninteractive') for x in argv[1:-2]))
    if argv and argv != a and not wrapped or not _plain(a): return '', ''
    target, url, _ = _where(a, cwd)
    return (target, url) if os.path.isdir(target) and re.fullmatch(r'https://github\.com/[\w-]+/[\w.-]+/?', url, re.ASCII) else ('', '')


def as_him(store, tid: int, cmd: str, cwd: str, argv=None, *, connection=None) -> tuple:
    """(env, '') a line his press runs here, as him, runs in - else (None, why it does not): the ONE check, read as its card is raised (check: a
    line it refuses is never shown, locked rule 1) and again at his press (perform). A line of a connected card's CLI with that card's sign-in,
    as its unpressed reads run (host_env); any other, for a walled agent, with every code host's sign-in he connected and nothing of the agent's
    run on the way - no repo under its folder, or one it names, that runs a program of its own (his_git)."""
    from . import sandbox
    from .general import workdir
    try: env = host_env(store, tid, cmd, cwd, connection=connection)[0]
    except PermissionError as e: return None, str(e)
    if env is not None: return env, ''
    # Quoted git -C paths and .git URLs also need repository-specific credentials.
    from .gate import verb_at
    calls = [list(map(str, c)) for c in sp.walk(shell_text(cmd)) if c and _name(str(c[0])) == 'git']
    from . import githubroute
    if calls and githubroute.multiple(store):
        auth = {}
        for a in calls:
            if a[verb_at(a):][:1] != ['push']: continue
            if not _plain(a): return None, 'Use a separate plain git push so Taskuary can identify the GitHub connection.'
            f, url, _ = _where(a, cwd)
            host, repo = host_repo(url)
            if host != 'github.com': continue
            try:
                githubroute.write_target(store, repo, home := _home(store, f))
                selected = sign_in(store, tid, url, home=home)
            except PermissionError as e: return None, str(e)
            if not selected or auth and auth != selected:
                return None, 'Use a separate HTTPS push for each GitHub connection.'
            auth = selected
        if auth: return his_git(cmd, cwd, auth, () if _one_push(cmd, cwd, argv)[0] else (workdir(store, tid), cwd))
    if not sandbox.on(): return None, ''
    target, url = _one_push(cmd, cwd, argv)
    try: return his_git(cmd, cwd, sign_in(store, tid, url, home=_home(store, target))) if target else his_git(cmd, cwd, _auth(store, tid), (workdir(store, tid), cwd))
    except PermissionError as e: return None, str(e)


def _auth(store, tid) -> dict:
    "The sign-in of each code host he connected that task `tid` may use, each for its own host (sign_in) - {} where none is."
    out = {}
    cards = hosts(store, tid)
    for c in cards:
        if sum(card_host(x) == card_host(c) for x in cards) > 1: continue
        out |= sign_in(store, tid, f'https://{card_host(c)}/_/_', c)
    return out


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
    from . import systemaccess
    if not systemaccess.FILING.get():
        if result := systemaccess.automatic(store, tid, dict(kind='command', text=line, cwd=cwd)): return result
    from . import gate
    no, reads, outside, acts_ = gate.judged(store, tid, line, cwd, shell='PowerShell' if os.name == 'nt' else 'Bash')
    if no: raise ValueError(no)
    r = reason(check(store, tid, 'propose', line, 'PowerShell' if os.name == 'nt' else 'Bash', cwd, about=about, hold=True, reads=[*reads, *outside], steps=acts_))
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
        if not presswait.release(p.get('wait'), presswait.APPROVED, review=p.get('review')):
            raise RuntimeError("the stranger's session that asked this is not waiting any more, so nothing was run - a stranger's step is never run "
                               "as you. Start the task again to have it asked afresh, or trust its sender first")
        store.audit('task', tid, 'shell_act_released', 'owner', 'human', {'review': p.get('review'), 'what': p.get('what')})
        return {'execution': 'released'}
    try:
        # Older cards recorded only one mode. New cards carry a mode per destination.
        writable = p.get('write_folders', p.get('reads') if v == 'write' else [])
        for folder_name in p.get('reads') or []:
            readgate.grant(store, [folder_name], folder_name in writable)
    except ValueError as e: raise RuntimeError(str(e)) from e
    # ...HIS PRESS RUNS THE CALL THAT WAITS FOR IT (presswait): the agent's own call goes on in its own process, and its result is what it hears -
    # walled too: its network git is the launcher's, each call judged where it runs (git_run), and his yes remembered here is what lets its push
    # go. Read first by the one check its raise read (as_him): what the agent planted since is refused at his press, nothing run
    ran = f"Not run by you - on his press Taskuary ran `{cmd[:300]}` as him, in {cwd or 'its folder'}. "   # ...a walled call hears this as its answer
    connection = {}
    env, why = as_him(store, tid, cmd, cwd, argv=p.get("argv"), connection=connection) if cmd else (None, '')
    p = {**p, 'github_connection': connection}
    if why:
        why = f'{why} - {CLEAN}'
        store.audit('task', tid, 'shell_act_failed', 'owner', 'human', {'what': p.get('what'), 'command': cmd[:300], 'said': why})
        presswait.release(p.get('wait'), presswait.RAN, ran + f"{gate.PRESS_FAILED} it was not run - {why}")
        raise RuntimeError(why)
    from . import systemaccess
    with store.lock:
        systemaccess.authorize(store, tid, p)
        released = presswait.release(p.get('wait'), presswait.APPROVED, review=p.get('review'))
    if released:
        gate.remember(store, tid, [*(p.get('keys') or []), *gate.like_yes(store, tid, p, p.get('review'))])
        if cmd:
            store.audit('task', tid, 'shell_act_released', 'owner', 'human', {'review': p.get('review'), 'what': p.get('what')})
            return {'execution': 'released'}
        store.audit('task', tid, 'shell_act_done', 'owner', 'human', {'what': p.get('what'), 'reads': p.get('reads') or []})
        return {'performed': p.get('what') or cmd[:200] or 'the step', 'said': ''}
    if not cmd and p.get('reads'):
        said = f"The owner let you {v} {', '.join(p['reads'])} from now on."
        if (told := _batch.get()) is not None: told.append(p.get('what') or 'a read')
        else: _tell(store, tid, said, wake=True)
        store.audit('task', tid, 'shell_act_done', 'owner', 'human', {'what': p.get('what'), 'reads': p['reads']})
        return {'performed': p.get('what') or 'a read', 'said': ''}
    if not cmd: raise RuntimeError('this held step names no command')
    if cwd and not os.path.isdir(cwd): raise RuntimeError(f'the folder it was held in is gone ({cwd}) - nothing was done')
    # his yes to this exact step (a push: to this repo and branch), and to its kind, stands for the task
    gate.remember(store, tid, [*(p.get('keys') or []), *gate.like_yes(store, tid, p, p.get('review'))])
    # ...A COMMAND THAT KEEPS LISTENING IS KEPT RUNNING FOR ITS TASK (serve.run): his press answers with its link, never a wait to its end
    return run_as_owner(store, tid, p, env, run)


def launch_owner(tid, p, env):
    return serve.run(replay(p), p.get('cwd', ''), tid, command=p['command'], env=env)


def run_as_owner(store, tid, p, env, run=None):
    cmd, cwd = p['command'], p.get('cwd', '')
    from . import commandrun
    attempt = commandrun.CURRENT.get()
    if attempt: attempt['approved'] = p
    launch = commandrun.LAUNCH.set((store, p) if p.get('system_offer') else None)
    try: rc, said, kept = launch_owner(tid, p, env) if run is None else (*run(replay(p), cwd), None)
    finally: commandrun.LAUNCH.reset(launch)
    # ...AND ONE STILL AT WORK RUNS ON, HIS PRESS ANSWERED AT ONCE (serve.py): no time limit, its card showing it running with Stop; its end
    # settles the card and is what its agent hears (ran_out) - the call that waits at the card till then (agenttools.wait_for: serve.runs_on;
    # the owner, 2026-12-10: its agent, answered at his press with the log's name, tailed it and drew its steps under the card still running), or one wake
    if kept and kept.get('running'):
        if not attempt: serve.watch(store, kept['run'], {'p': {k: p.get(k) for k in ('what', 'about', 'command', 'cwd', 'wait', 'review', 'github_connection')}})
        store.audit('task', tid, 'shell_act_started', 'owner', 'human', {'what': p.get('what'), 'command': cmd[:300], 'run': kept['run'], 'log': kept['log']})
        return {'performed': p.get('what') or cmd[:200], 'run': kept['run'], 'execution': 'running'}
    return _ended(store, tid, p, rc, said, kept, False)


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


def _blocked_steps(st, said):
    if st.get('stopped'): return 'not run - you stopped a step before it'
    if st.get('exit') is None: return 'not run - the outcome of an earlier step is unknown'
    if st['exit'] != 0 or _FAILED_LINE.search(said): return NOT_RUN


def ran_out(store, m: dict, st: dict) -> None:
    """A command his press started that ran on (serve.watch) has ended: its card settled and its agent told what came of it once - its exit code
    and what it printed (serve.printed) - the call that waits at the card hears it as its answer; else one wake, a failure by the press's one road
    (verdicts.told). His Stop wakes nobody."""
    from . import presswait, proposals
    p, tid, rid = (m.get('job') or {}).get('p') or {}, m.get('tid'), m['run']
    cmd, rc, (said, left), log = str(p.get('command') or m.get('command') or ''), st.get('exit'), serve.printed(m), os.path.basename(str(m.get('log') or ''))
    review = p.get('review')
    if review and (row := store.get_review(int(review))) and row['Status'] == 'approved':
        from . import commandrun
        if st.get('stopped') or rc is None or (rc == 0 and not _FAILED_LINE.search(said)):
            commandrun.settle(store, int(review), rid, st, output=(said, left))
    came = lambda: came_of(p.get('cwd'), rc, said, serve.OUT, left, log)
    ran = f"Not run by you - on his press Taskuary ran `{cmd[:300]}` as him, in {p.get('cwd') or 'its folder'}. "
    nxt = m.get('next') or {}
    reason = _blocked_steps(st, said)
    if nxt.get('rids') and not reason:
        from .verdicts import decide
        pre = list(nxt.get('told') or []); tok = _batch.set(pre)
        try: _ended(store, tid, p, rc, said, None, presswait.live(p.get('wait')), on=(left, log))
        finally: _batch.reset(tok)
        approve_steps(store, nxt['rids'], decide, nxt.get('actor') or 'owner', before=pre); return
    # Settle the remaining steps even when the agent already heard about the server. Stop uses the single-step reply below.
    for r in nxt.get('rids') or []:
        store.decide_review(r, 'superseded', None, 'taskuary', reason)
    if m.get('heard') and (st.get('stopped') or rc is None): return store.audit('task', tid, 'run_ended', 'owner', 'human', {'run': rid, 'command': cmd[:300]})
    if rc is None and not st.get('stopped'):
        store.audit('task', tid, 'shell_act_unconfirmed', 'owner', 'human', {'run': rid, 'review': review})
        note = f"Outcome unknown for `{cmd[:300]}`. No exit code was recorded. Check what happened before retrying."
        if nxt.get('steps'):
            note += ' NOT run after it: ' + '; '.join(f'`{c[:300]}`' for c in nxt['steps'])
        if not presswait.release(p.get('wait'), presswait.RAN, ran + note):
            _tell(store, tid, note, wake=True)
        return
    if nxt.get('rids') and not st.get('stopped'):
        why = failed(said, rc if rc is not None else -1, p.get('what'))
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
        connection = p.get('github_connection') or {}
        problem = failed(said, rc, p.get('what'))
        if connection and re.search(r'resource not accessible by personal access token', problem, re.I):
            problem = f"GitHub connection {connection['name']} (#{connection['id']}). {problem}"
        store.audit('task', tid, 'shell_act_failed', 'owner', 'human', {'what': p.get('what'), 'command': cmd[:300], 'said': str(said or '')[-1500:],
                                                                         'came': came, 'review': p.get('review'), **({'github_connection': connection} if connection else {})})
        if walled: presswait.release(p.get('wait'), presswait.RAN, ran + f"It failed: {problem} ({came})")
        raise RuntimeError(problem)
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
    repo = (to if to not in ('', '?') and not to.startswith('@') else repo_of(cwd) if got else '') if tool in HOST_READS else ''
    if tool == 'gh' and store:
        from . import githubroute
        route = githubroute.resolve(store, repo)
        if route.reason: raise PermissionError(route.reason)
        # ...a repository no connection lists - a contributor's fork - goes by the checkout's, as a push made from it does (githubroute.write_target)
        home = _home(store, cwd) if cwd and not route.selected else ''
        on = route.selected or githubroute.resolve(store, home).selected
        if argv and _host_key(tool, argv, _words(list(argv))[1]):
            # ...a write whose repository the line spells only as the run builds it: which of his connections signs it cannot be read
            if to == '?' and githubroute.multiple(store):
                raise PermissionError('Which repository this writes to is built as it runs, so which GitHub connection signs it cannot be read. '
                                      'Name the repository on the line - --repo owner/name, or repos/owner/name in the path.')
            on = githubroute.write_target(store, '' if to == '?' else repo, home)
        if on and not any(c['ConnectorId'] == on for c in got):
            raise PermissionError(f'The GitHub connection for {repo or home} is unavailable to this task.')
        if on: return store.get_connector(on, with_secret=True)
    own = repo_card(store, repo, 'github.com' if tool == 'gh' else '') if got and repo else None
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


# WHAT A CLOUD'S OWN TOOL ONLY LOOKS AT, by its subcommand's grammar (`aws ec2 describe-instances`, `heroku apps:info`, `doctl compute droplet list`,
# `stripe get /v1/charges`, `databricks jobs list`): a look verb among its first words, and nothing that changes; help and version anywhere. Any
# other line is a change - a verb this list never heard of is held, never run
_LOOKS = {'get', 'describe', 'list', 'ls', 'show', 'view', 'info', 'status', 'logs', 'log', 'tail', 'whoami', 'inspect', 'search', 'history',
          'help', 'version', 'events', 'wait', 'lookup', 'query', 'head', 'read', 'cat'}
_CHANGES = _DESTROY | _SEND | _APPLY | {'create', 'update', 'set', 'unset', 'put', 'post', 'patch', 'add', 'modify', 'run', 'start', 'stop',
           'restart', 'reboot', 'cancel', 'refund', 'pay', 'invoke', 'copy', 'cp', 'mv', 'sync', 'import', 'attach', 'detach', 'enable',
           'disable', 'login', 'logout', 'configure', 'init', 'promote', 'scale', 'resize', 'tag', 'untag', 'reset', 'rotate', 'trigger'}
def looks(a: list, nouns: int = 0) -> bool:
    """Does a cloud CLI's line (its words after the tool) only look - a look verb among its subcommand words and no change verb there? `nouns`:
    how many words lead naming a service, never an act (its card's `cli`: `aws deploy list-applications`, `gcloud run services list`)."""
    if any(t in ('-h', '--help', 'help', '--version', 'version') for t in a): return True
    ws = [p for t in [t for t in a if not t.startswith('-')][nouns:4] if re.fullmatch(r'[A-Za-z][\w:-]*', t) for p in re.split(r'[:_-]', t.lower())]
    return bool(set(ws) & _LOOKS) and not set(ws) & _CHANGES


def _fill(t: str, f: dict) -> str:
    "A card's CLI template filled from its fields - a line naming one it lacks is left out."
    f, out = {k: v for k, v in f.items() if v not in (None, '')}, []
    for line in str(t).split('\n'):
        try: out.append(line.format_map(f))
        except (KeyError, ValueError, IndexError): pass
    return '\n'.join(out)


def host_env(store, tid, cmd: str, cwd: str = '', *, connection=None) -> tuple:
    "(env, the card's key) a line of a card's CLI runs in as him - his git's own let go as his_git does, the card's sign-in its only one - else (None, '')."
    from . import config, connectorcatalog as cat
    clis = cat.clis()
    calls = [a for c in sp.walk(shell_text(str(cmd or ''))) if c and (a := launched(c, lambda t: _name(t) in clis)) and _name(a[0]) in clis]
    argv = calls[0] if calls else None
    if not argv or (spec := clis[tool := _name(argv[0])]).get('sql') and _statements(spec, [str(t) for t in argv[1:]]) is None: return None, ''
    if not (c := host_card(store, tid, tool, cwd, argv)) or not ((key := (f := cat.fields(c)).get('password') or '') or spec.get('sql')): return None, ''
    if tool == 'vercel':
        # Keep the card's token bound to Vercel and prevent an explicit login from overriding it.
        for call in calls:
            if _name(call[0]) != tool: continue
            args = [str(arg) for arg in call[1:]]
            if args[:1] in (['login'], ['logout']) or any(
                    arg.partition('=')[0] in ('--token', '--api', '--global-config') or arg.startswith(('-t', '-Q'))
                    for arg in args):
                raise PermissionError('Use the Vercel card sign-in and default API endpoint for this command.')
    if tool == 'gh':
        for other in calls[1:]:
            if _name(other[0]) == tool and (host_card(store, tid, tool, cwd, other) or {}).get('ConnectorId') != c['ConnectorId']:
                raise PermissionError('Run commands for different GitHub connections separately.')
    env, why = his_git(cmd, cwd)
    if why: raise PermissionError(why)
    (own := config.home() / 'cli' / tool).mkdir(parents=True, exist_ok=True)       # ...his own config's aliases and extensions never run here
    # ...in Taskuary's home, which no walled agent reads (sandbox.denied): a sign-in a CLI takes only from a file or its own login - a kubeconfig,
    # a token gcloud reads, az's own sign-in - is kept there, never where the agent's line can reach it
    f = {**f, 'dir': str(own).replace('\\', '/')}
    f = {**f, **_minted(spec, c, f, own, env)}
    for n, t in (spec.get('files') or {}).items(): (own / n).write_text(_fill(t, f), encoding='utf-8')
    if tool == 'gh' and connection is not None and key:
        # Capture the actual selection while injecting the credential. Never store the token.
        connection.update(id=c['ConnectorId'], name=' '.join(str(c.get('Name') or 'GitHub').split())[:60])
    return {**env, **({spec['token']: key} if key and spec.get('token') else {}), **({spec['config']: str(own)} if spec.get('config') else {}), 'GH_PROMPT_DISABLED': '1',
            'NO_COLOR': '1', **({spec['host']: card_host(c)} if spec.get('host') else {}),
            **{k: v for k, t in (spec.get('env') or {}).items() if (v := _fill(t, f))}}, key


def _minted(spec: dict, c: dict, f: dict, own, env: dict) -> dict:
    """What a CLI's sign-in needs beyond the card's fields: `mint` - the access token Taskuary already swaps the card's key for (apireads), and
    the key file's project; `login` - the CLI's own sign-in, run once into its folder here for this key (again only when the key changes)."""
    from . import spawn
    key, out = f.get('password') or '', {}
    if spec.get('mint'):
        from .apireads import _swap, table
        try: out['token'] = _swap(c['Type'], table()[c['Type']], {k: v for k, v in f.items() if k != 'password'}, key)
        except Exception as e: raise PermissionError(f"the {c.get('Name') or c['Type']} card's key was not taken for a sign-in ({e})") from None
        try: out['project_id'] = json.loads(key).get('project_id') or ''
        except (ValueError, AttributeError): pass
    if (login := spec.get('login')) and (exe := shutil.which(spec['name'])):
        mark, sig = own / '.signed-in', hashlib.sha256(json.dumps([login, f], sort_keys=True, default=str).encode()).hexdigest()
        if not mark.exists() or mark.read_text(encoding='utf-8') != sig:
            r = spawn.run([exe, *[_fill(t, f) for t in login]], env={**env, **{k: _fill(t, f) for k, t in (spec.get('env') or {}).items()}},
                          capture_output=True, timeout=120, stdin=subprocess.DEVNULL)
            if r.returncode: raise PermissionError(f"`{spec['name']}` could not sign in with the {c.get('Name') or c['Type']} card - check its keys there")
            mark.write_text(sig, encoding='utf-8')
    return out


def host_run(store, tid: int, sid: str, argv: list, cwd: str = '', waits: bool = True) -> dict:
    """{rc, out, err} of a walled agent's line of a card's CLI (gate's launcher): the gate's answer where it does not run, else what it said, run
    here - {own} where a database client's line is his own client's (no card, or a server of its own): the launcher runs it where it was called.
    Held, the call waits at its card (`waits`), as git's does (_AtCard)."""
    from . import connectorcatalog as cat, gate, redact
    from .agenttools import answer
    from .databases import kind
    tool, a = _name(str(argv[0] if argv else '')), [str(t) for t in argv[1:]]
    if tool == 'git': return git_run(store, tid, sid, argv, cwd, waits)
    if not (spec := cat.clis().get(tool)): return {'rc': 127, 'err': f'{tool or "that"} is not a command Taskuary runs for an agent'}
    cmd = ' '.join(shlex.quote(t) for t in [tool, *a])
    at = _AtCard(store, tid, cmd, f'`{tool}`'); finish = at.came
    if (out := gate.check(store, tid, sid, cmd, cwd, waits=waits, launched=True)) and (no := at.no(out)): return no
    name = (cat.by_type(spec['type']) or {}).get('title') or tool
    if a[:1] == ['auth'] and a[1:2] != ['status']:
        return finish(1, answer(not_done=f"`{tool} auth {' '.join(a[1:2])}` was not run: its sign-in is the {name} card's, kept by Taskuary",
                                next=f'run `{tool}` itself - Taskuary runs it with that sign-in'))
    try: env, key = host_env(store, tid, cmd, cwd)
    except Exception as e:                  # ...whatever kept the sign-in from it, nothing ran: said on his card and to the call, never a press left running
        return finish(1, answer(not_done=f'nothing was run: {redact.secrets(str(e))}', next=CLEAN.split('Next: ', 1)[-1]))
    if not env and (spec.get('sql') or spec.get('own')): at.let(); return {'own': True}
    if not env:
        return finish(1, answer(not_done=f'{name} is not connected in Taskuary, so `{tool}` has no sign-in here - nothing was run',
                                next=f"its card connects it (Connections -> {name}); or propose kind command and his press runs it as him"))
    qs = _statements(spec, a) if spec.get('sql') else None
    if not at.his() and qs and (k := 'send_connector' if any(_CLIENT.search(q) for q in qs) else kind({'query': '; '.join(qs)})) != 'read' and \
            (out := check(store, tid, sid, cmd, cwd=cwd, waits=waits, reads=[pp.act(k, f'change data in {name} ({tool})', tool=tool, command=cmd)])) and (no := at.no(out)):
        return no
    # ...AND A CLOUD'S OWN TOOL ON HIS CARD'S SIGN-IN IS THAT CARD (locked rule 9: every write on a connector waits for his press): a look runs,
    # anything else is his card - the same as the same act through the card's API tool
    if not at.his() and spec.get('own') and not looks(a, spec.get('nouns', 0)) and \
            (out := check(store, tid, sid, cmd, cwd=cwd, waits=waits, reads=[pp.act('send_connector', f'change {name} ({tool})', tool=tool, command=cmd)])) and (no := at.no(out)):
        return no
    if not (exe := shutil.which(tool)): return finish(127, answer(not_done=f'`{tool}` is not installed on this computer - nothing was run'))
    from . import spawn
    began = datetime.now().timestamp()
    try: r = spawn.run([exe, *a], cwd=cwd if cwd and os.path.isdir(cwd) else None, env=env, capture_output=True, timeout=600, stdin=subprocess.DEVNULL, **spawn.BELOW)
    except subprocess.TimeoutExpired: return finish(124, f'`{tool}` ran past 10 minutes and was stopped', unknown=True)
    except OSError as e: return finish(1, redact.secrets(str(e)))
    clean = lambda b: redact.secrets(text(b).replace(key, '[token]') if key else text(b))          # ...its key never reaches the agent, its log or the chat
    store.audit('task', tid, 'host_cli_ran', 'taskuary', 'system', {'command': cmd[:300], 'rc': r.returncode, 'began': began})
    # ...a pull request it opened is its task's own, as one opened by a card is: never brought in as somebody's (ci.opened)
    if tool == 'gh' and a[:2] == ['pr', 'create'] and not r.returncode and (m := re.search(r'github\.com/([^/\s]+/[^/\s]+)/pull/(\d+)', text(r.stdout))):
        store.audit('task', tid, 'pr_opened', 'agent', 'agent', {'repo': m[1], 'number': int(m[2])})
    return finish(r.returncode, clean(r.stderr), clean(r.stdout))


FAILED, NOT_RUN = 'it failed - the agent was told and goes on from there', 'not run - a step before it failed'
# ONE APPROVE FOR A TURN'S HELD STEPS (approve_steps): each step is approved through the one decide door, in order; the agent hears once, at the end
_batch = contextvars.ContextVar('shellgate_batch', default=None)

def approve_steps(store, rids: list, decide, actor: str = 'owner', verb: str = 'approve', before: list = None, always: bool = False) -> dict:
    """The owner's one Approve on a held-steps card: each review, in the order given, through `decide` (verdicts.decide - the same checks a
    single Approve gets: pending, re-validated, run by perform). Stops at the first that does not go and says which; the rest stay waiting.
    `verb` 'reject': the card's one Dismiss - every step dismissed, the agent told once. A step that runs on (serve.watch) hands the steps
    after it to its own end (ran_out), which runs them on - his one press approved them all. `before`: what the steps before it said."""
    from .timewords import plural
    rvs = [store.get_review(int(r)) for r in rids]
    if not rvs or any(not r or r.get('Kind') != 'action' or json.loads(r.get('DraftText') or '{}').get('action') != 'shell_act' for r in rvs):
        raise ValueError('only held shell steps are approved together')
    if len({r.get('TaskId') for r in rvs}) != 1: raise ValueError('held steps of one task only')
    if always and len(rvs) != 1: raise ValueError('Save one permission at a time')
    tid, told, done, failure, refused, on = rvs[0]['TaskId'], list(before or []), [], None, None, ''
    tok = _batch.set(told)
    try:
        for i, rv in enumerate(rvs):
            out = decide(store, rv, verb, actor=actor, **({'always': True} if always else {}))
            # ...A STEP REFUSED BEFORE IT RAN DID NOT FAIL (the held-steps round, 2026-11-18): a second press of an answered card - a double
            # click, a page or phone that had not read the first - woke the agent with "step 1 failed: this one was already approved". Only a
            # step that ran and failed (its act's own error) is a failure; a refusal stops the card, leaves every step as it stands, tells nobody
            if not out.get('ok') and not out.get('act_failed'): refused = out; break
            if not out.get('ok'): failure = {'review': rv['ReviewId'], 'step': i + 1, 'error': out.get('send_error') or 'it did not run'}; break
            done.append({'review': rv['ReviewId'], 'result': out.get('result')})
            # ...A STEP THAT RUNS ON CARRIES THE REST (the owner's one press approved them all): its end runs them, in order, or stops them
            if (k := (out.get('result') or {}).get('run')) and not out['result'].get('url'):
                on, end = k, serve.state(k)
                break
    finally: _batch.reset(tok)
    left = [r['ReviewId'] for r in rvs[len(done) + (1 if failure else 0):]]
    if on and end['running'] and serve.then(on, {'rids': left, 'actor': actor, 'told': told, 'steps': [json.loads(r.get('DraftText') or '{}').get('command') or '' for r in rvs[len(done):]]}):
        return {'ok': True, 'done': done, 'failed': None, 'left': left, 'running': on}
    if on:
        # The watcher owns the first receipt and notification even if it beat attachment.
        if end['running']: end = serve.state(on)
        said = serve.printed(end)[0]
        if reason := _blocked_steps(end, said):
            for r in left: store.decide_review(r, 'superseded', None, 'taskuary', reason)
            error = 'Stopped' if end.get('stopped') else 'Outcome unknown' if end.get('exit') is None else failed(said, end['exit'])
            failure = {'review': done[-1]['review'], 'step': len(done), 'error': error}
            return {'ok': False, 'done': done[:-1], 'failed': failure, 'left': left}
        if not left: return {'ok': True, 'done': done, 'failed': None, 'left': []}
        rest = approve_steps(store, left, decide, actor, before=told)
        if rest.get('failed'): rest['failed']['step'] += len(done)
        return {**rest, 'done': done + rest['done']}
    # ...answered as the decide door said it: `already` only where the step was answered, so a card still waiting says why it was refused
    if refused and not done: return {**refused, 'done': [], 'failed': None, 'left': left}
    ran = '; '.join(told) or 'nothing ran'
    if verb != 'approve':
        if told: _no(store, tid, f"The owner dismissed {plural(len(told), 'held step')}: {ran} - NOT done. {OWNER_NO}")     # ...a call that waited heard it
    elif failure:
        # ...A STEP THAT FAILED IS OVER, AND THE AGENT'S (the owner, 2026-11-10: "no idea what this is. it's broken"): the card read "1 of 2 ran -
        # the rest wait" with Approve still lit under the failure, and the agent - told they still waited - worked the failure while the owner's
        # next press ran the same step into it again. The card is now its record: the failed step and those after it settled, never pressable;
        # the agent is started on what failed, and what it holds next is a new card in its new turn
        for r in [failure['review'], *left]: store.decide_review(r, 'superseded', None, 'taskuary', FAILED if r == failure['review'] else NOT_RUN)
        _tell(store, tid, f"The owner approved {len(rvs)} held steps together. Taskuary ran {len(done)} of them ({ran}); step {failure['step']} "
                          f"failed: {failure['error'][:300]}" + (f"\n\nWhat it printed:\n{raw}\n\n" if (raw := _printed(store, tid)) else '. ') + "Nothing on that card waits on the owner now - the steps after it were not run; "
                          "a step run again is held as a new card for their press.",
              wake=True)
    elif told: _tell(store, tid, f"The owner approved {plural(len(told), 'held step')} together and Taskuary ran them in order: {ran}.", wake=True)
    return {'ok': not (failure or refused), 'done': done, 'failed': failure, 'left': left, **({'send_error': refused.get('send_error')} if refused else {})}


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
    from . import presswait
    # ...his no answers the call that waits for it, as his - and nothing else is said
    if presswait.release(p.get('wait'), presswait.DISMISSED, not_approved(f"{p.get('what') or 'the step'} (`{str(p.get('command') or '')[:200]}`)")): return
    if (told := _batch.get()) is not None: return told.append(f"{p.get('what') or 'the step'} (`{str(p.get('command') or '')[:200]}`)")
    _no(store, tid, not_approved(f"{p.get('what') or 'the step'} (`{str(p.get('command') or '')[:200]}`)"))
