"""LANDING A CODING TASK'S BRANCH (the owner, 2026-11-06: "rebase fast forward is a question on each one and they can ask").

Agents share the checkout (no copy per task - "let the agents figure it out"), so what a task changed is read off git against where it
started: `mark_start` notes the checkout, its branch and HEAD when the task's first session opens, and the close-out shows its work - its own
branch against where it left the base, or on a shared base only the commits and edits its own calls made (`own`) - and asks ONE question per task - Rebase and fast-forward, Merge commit, Open a PR - plus Discard, offered only when the agent made a
branch of its own (discarding the base would throw away what it shares with everyone).

Nothing lands half-done: a rebase or merge that conflicts is aborted, the checkout is as it was, and the conflict goes to the agent as its
next turn ("resolve these conflicts, then say done"). A merge commit onto a base nobody has checked out is written without touching the
working tree (merge-tree + commit-tree + a compare-and-swap of the branch ref), so the agents working in the checkout are not disturbed.

The agent may PROPOSE how (propose_land); the same question shows with its pick marked, and only the owner's answer lands anything.

A PUSH IS THE AGENT'S OWN `git push` (the owner, 2026-12-01: "everything else should be one way always"): work on the shared base has no
card here - the agent pushes from its shell, and where the rulebook holds it (the default branch, a force, a delete) the card shows that exact
command for his press (shellgate). Asked as a card (propose kind git, how push), it is told so and pushes there.
"""
from .timewords import plural
import bisect, json, os, re, shlex, time, uuid
from pathlib import Path
from loguru import logger

from .store import task_ref

KEY = 'landing'                      # :<tid> -> {cwd, base, start, branch, proposal?, landed?}
HOW = {'rebase': 'Rebase and fast-forward', 'merge': 'Merge commit', 'pr': 'Open a PR', 'discard': 'Discard'}     # a branch of its own lands
DIFF_CAP = 400_000


def _run(cwd, *args, timeout=60) -> tuple:
    "(exit code, stdout, stderr) - landing reads git's own exit, never an empty string; -1 where git could not be run at all."
    from . import spawn
    try:
        p = spawn.run([*spawn.git(cwd), *args], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout)
        return p.returncode, (p.stdout or '').strip(), (p.stderr or '').strip()
    except Exception as e: return -1, '', str(e)


def _push_as_agent(store, tid, cwd, *args, timeout=180) -> tuple:
    """A push his press makes, run as the agent's own `git push` would run (shellgate.run_: its shell, its git, its credentials) - never
    Taskuary's own git, which on his machine is not always the one that can push. -> (exit code, what git said, '')."""
    from .shellgate import as_him, run_
    line = 'git ' + ' '.join(shlex.quote(str(a)) for a in args)
    # ...WALLED, BY THE ONE ROAD EVERY PUSH RUN AS HIM GOES (as_him): no hook, no program of the repo's own - the agent wrote that repo - and
    # the connected card's sign-in for its host
    env, why = as_him(store, tid, line, cwd)
    if why: return 1, why, ''
    try: rc, said = run_({'command': line, 'shell': 'Bash'}, cwd, timeout, env=env)
    except Exception as e: return 1, '', str(e)
    return rc, said.strip(), ''


def _git(cwd, *args) -> str: return _ok(_run(cwd, *args))
def _ok(r: tuple) -> str: return r[1] if r[0] == 0 else ''


def head_branch(cwd) -> str:
    b = _said(cwd, 'rev-parse', '--abbrev-ref', 'HEAD')
    return '' if b in ('', 'HEAD') else b


def sha(cwd, ref) -> str: return _said(cwd, 'rev-parse', '--verify', '--quiet', f'{ref}^{{commit}}')
# ...by name, never by `status --porcelain`'s columns: _git strips its output, and the first line's " M " lost a character of the file's name
def dirty(cwd) -> list:
    return [l for l in [*_git(cwd, 'diff', '--name-only', 'HEAD').splitlines(), *_git(cwd, 'ls-files', '--others', '--exclude-standard').splitlines()] if l.strip()]
def is_ancestor(cwd, a, b) -> bool: return _fixed(cwd, 'merge-base', '--is-ancestor', a, b)[0] == 0


_FIXED, _SHA = {}, re.compile(r'[0-9a-f]{40}')
def _fixed(cwd, *args) -> tuple:
    """`_run`, kept where every ref it names is a commit's own sha: what git says of those never changes. A coding task's card asked git the
    same eight questions of its commits on every poll, ~0.1 s a process on Windows (the owner's live app, 2026-11-19: /landing 23 s)."""
    refs = [x for x in args if not x.startswith('-')][1:]
    if not refs or not all(_SHA.fullmatch(x.removeprefix('^')) for x in refs): return _run(cwd, *args)
    k = (_path(cwd), args)
    if k not in _FIXED and (got := _run(cwd, *args))[0] in (0, 1): _FIXED[k] = got        # ...an answer, never a failure to give one
    return _FIXED.get(k) or _run(cwd, *args)
def conflicted(cwd) -> list: return [l for l in _git(cwd, 'diff', '--name-only', '--diff-filter=U').splitlines() if l.strip()]


# ── WHAT GIT SAID OF A CHECKOUT, KEPT WHILE IT HOLDS STILL (the owner's live app, 2026-12-01: GET /landing 14.8 s a poll). A card's every read
# asked git a dozen questions, ~0.1 s a process on Windows, about refs nobody had moved. An answer is kept against what it rests on, read off
# the files themselves: refs, HEAD and config for a ref's answer; with `paths`, the index, those files and the ignores over them too. Nothing
# is kept while any of it changed in the last RACY seconds: a second write in one tick of the file clock would read as no change.
_DIRS, _KEPT, RACY = {}, {}, 1.0
def _path(p) -> str: return os.path.normcase(os.path.abspath(p))


def _st(p):
    try: s = os.stat(p); return s.st_mtime_ns, s.st_size
    except OSError: return None


def _dirs(cwd):
    "(git dir, common git dir, top folder) of `cwd`'s checkout, asked once - None where it is none."
    if (k := _path(cwd)) not in _DIRS:
        ls = _git(cwd, 'rev-parse', '--git-dir', '--git-common-dir', '--show-toplevel').splitlines()
        if len(ls) != 3: return None
        _DIRS[k] = tuple(_path(os.path.join(cwd, x)) for x in ls)
    return _DIRS[k]


def _mark(cwd, paths=None):
    "What git's answers on `cwd` rest on, as the files say it now (see above) - None where it cannot be told, or moved too lately to tell."
    if not (d := _dirs(cwd)): return None
    g, c, top = d
    fs = [os.path.join(g, 'HEAD'), os.path.join(c, 'packed-refs'), os.path.join(c, 'config'), os.path.join(g, 'config.worktree'),
          os.path.expanduser('~/.gitconfig')]
    for root in dict.fromkeys(os.path.join(d, x) for x in ('refs', 'reftable') for d in (c, g)):
        for r, _, ns in os.walk(root): fs += [os.path.join(r, n) for n in ns]
    if paths is not None:
        ign = {os.path.join(top, '.gitignore'), os.path.join(c, 'info', 'exclude'), os.path.expanduser('~/.config/git/ignore')}
        for p in paths:
            at = _path(os.path.dirname(os.path.join(cwd, p)))
            while at.startswith(top):
                ign.add(os.path.join(at, '.gitignore'))
                if at == top or (up := os.path.dirname(at)) == at: break
                at = up
        fs += [os.path.join(g, 'index'), *(os.path.join(cwd, p) for p in paths), *sorted(ign)]
    got = tuple((f, _st(f)) for f in fs)
    if time.time() - max((s[0] for _, s in got if s), default=0) / 1e9 < RACY: return None
    return got


def _held(cwd, key, read, paths=None, ok=lambda got: True):
    "`read()`, its answer kept under `key` while what it rests on holds still (_mark) - `paths` for an answer about those files of the tree."
    if (m := _mark(cwd, paths)) is None: return read()
    k = (_path(cwd), key, tuple(paths) if paths is not None else None)
    if (hit := _KEPT.get(k)) and hit[0] == m: return hit[1]
    got = read()
    if ok(got):
        if len(_KEPT) > 2000: _KEPT.clear()
        _KEPT[k] = (m, got)
    return got
# ...git's answer, never a failure to give one (-1: git not run; 128: it could not read the checkout)
def _kept(cwd, *args, paths=None) -> tuple: return _held(cwd, args, lambda: _run(cwd, *args), paths, lambda got: got[0] in (0, 1, 2))
def _said(cwd, *args, paths=None) -> str: return _ok(_kept(cwd, *args, paths=paths))


def record(store, tid: int) -> dict:
    try: return json.loads(store.get_setting(f'{KEY}:{int(tid)}') or '{}') or {}
    except (TypeError, ValueError): return {}


def _save(store, tid: int, r: dict):
    store.set_setting(f'{KEY}:{int(tid)}', json.dumps(r), 'system')
    from . import chatlog                           # ...its card's row written by this write, as every card's is (chatlog.raise_land), never at a read
    chatlog.raise_land(store, int(tid)); chatlog.advance_soon(store, int(tid))
def keep(store, tid: int, k: str, v: str):
    "What the landing question just raised carries from its call (card.raising): `then`, the agent's own step after his press; `found` - '' for none."
    if (r := record(store, tid)).get('proposal'):
        r['proposal'] = {**{x: y for x, y in r['proposal'].items() if x != k}, **({k: v} if v else {})}; _save(store, tid, r)


def mark_start(store, tid: int, cwd: str) -> dict | None:
    """Where this task's work starts from: the checkout, its branch and its HEAD - once, at its first session; a Continue keeps the first."""
    if record(store, tid).get('start') or not cwd or not os.path.isdir(cwd): return None
    start, base = sha(cwd, 'HEAD'), head_branch(cwd)
    if not start or not base: return None                      # not a git checkout, or a detached HEAD: nothing to land later
    r = {'cwd': cwd, 'base': base, 'start': start, 'at': time.strftime('%Y-%m-%d %H:%M:%S')}
    _save(store, tid, r)
    return r


def top(cwd) -> str: return _git(cwd, 'rev-parse', '--show-toplevel') if cwd and os.path.isdir(cwd) else ''


def named(store, tid: int) -> list:
    "The git checkouts the owner named in his own words on the task - each its top folder."
    from . import readgate
    return list(dict.fromkeys(t for d in readgate.named(store, tid) if (t := top(d))))


def checkout(store, tid: int) -> str:
    """WHERE THIS TASK'S WORK IS, WITH NO FOLDER GIVEN (the design audit, 2026-11-27: a pull request refused for no `cwd` four times, on a task whose
    checkout he had named): the one its work started in, else the one he named, else the one its session works in - '' for none."""
    from . import agentchannels
    ns = named(store, tid)
    return record(store, tid).get('cwd') or (ns[0] if len(ns) == 1 else '') or top(agentchannels.cwd_of(store, tid))


def shown(store, tid: int) -> bool:
    "The landing card is drawn: Developer mode on, or the work is in a checkout the owner named on this task."
    from . import agents
    return agents.developer_mode(store) or bool(record(store, tid).get('named'))


def has_checkout(store, tid: int, cwd: str = '') -> bool:
    """CODE THINGS ONLY WHERE THERE IS CODE (the owner, 2026-11-06: "diff shows up if there is branch or checkout stuff available"): the task's
    work started in a checkout (mark_start), or a session of it works in a folder inside a git repo - whatever kind the task is."""
    if record(store, tid).get('start'): return True
    return bool(cwd) and os.path.isdir(cwd) and in_repo(cwd)


def in_repo(cwd) -> bool:
    "Is `cwd` inside a git checkout - a .git (folder, or a worktree's file) here or above, read off the disk: a task's open runs no git."
    at = Path(os.path.abspath(cwd))
    return any((p / '.git').exists() for p in (at, *at.parents))


def seen(store, tid: int) -> dict:
    """The agent's branch, as the checkout shows it now - kept, so another agent switching the shared checkout later does not lose it."""
    r = record(store, tid)
    if not r.get('cwd') or not os.path.isdir(r['cwd']): return r
    b = head_branch(r['cwd'])
    # the first branch it is seen on is its own; another is taken only once that one is gone (renamed, or deleted by the agent)
    if b and b != r.get('base') and b != r.get('branch') and not r.get('landed') and not (r.get('branch') and sha(r['cwd'], f"refs/heads/{r['branch']}")):
        r['branch'] = b; _save(store, tid, r)
    return r


def _alone(tid, cwd) -> bool:
    "No other task's live session works in this checkout."
    from . import peers
    from .blackboard import norm
    return not any(t.task_id != tid and norm(t.cwd) == norm(cwd) for t in peers.working())


def _stat(cwd, a, b) -> list:
    out = []
    for l in _said(cwd, 'diff', '--numstat', a, b).splitlines():
        p = l.split('\t')
        if len(p) >= 3: out.append({'path': p[2], 'plus': int(p[0]) if p[0].isdigit() else 0, 'minus': int(p[1]) if p[1].isdigit() else 0})
    return out


# ── WHAT IS THIS TASK'S OWN (the owner's live coding task, 2026-11-08: "518 files changed, +17417 -5334 since the task started" - every commit
# other agents and two releases made on the shared master since its first session, counted as its work). A task's changes are what ITS agent
# did: the commits its own commit calls made, and the files its own edit calls wrote, still uncommitted - read off the calls themselves (the
# ACP record kept beside the task, codingchat.record_update; the hooks a pty's CLI sends, hooks.receive -> saw), never off the branch's history.
# A commit call is matched to git's history by its time - the commits made on a local branch while it ran - as `git commit -q` prints no sha
_COMMIT = re.compile(r'''\bgit\b(?:\s+-[cC]\s+(?:"[^"]*"|'[^']*'|\S+))*\s+(?:commit|cherry-pick|revert|am)\b''')
_PATCHED = re.compile(r'^\*\*\* (?:Update|Add) File: (.+)$', re.M)
_EDITS = {'Edit', 'Write', 'MultiEdit', 'NotebookEdit', 'apply_patch', 'edit', 'write', 'create', 'str_replace_editor'}
SLACK = 3                           # seconds either side of a commit call: git's clock and ours are one machine's, read a beat apart
HOOK_RUN = 120                      # a hook says when a call ENDED, not when it began: its commits are the newest made within this


def _cmd(x) -> str: return ' '.join(map(str, x)) if isinstance(x, list) else str(x or '')
def _epoch(at) -> float:
    try: return time.mktime(time.strptime(str(at)[:19].replace('T', ' '), '%Y-%m-%d %H:%M:%S'))
    except (TypeError, ValueError): return 0.
def _stamp(t) -> str: return time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(t)) if t else ''


def _rel(cwd, p) -> str:
    "A path as the checkout names it - '' for one outside it."
    p = str(p or '').strip()
    if not p: return ''
    try: r = os.path.relpath(p if os.path.isabs(p) else os.path.join(cwd, p), cwd)
    except ValueError: return ''                                 # another drive
    return '' if r.startswith('..') or os.path.isabs(r) else r.replace(os.sep, '/')


def saw(store, tid: int, tool: str, args: dict, at: float = None):
    """One finished tool call of the task's own agent (a hook's PostToolUse): a commit call is a window to find its commits in, an edit call
    the file it wrote. Anything else, or a task that never started in a checkout, changes nothing."""
    r = record(store, tid)
    if not r.get('cwd') or not isinstance(args, dict): return
    at, got = at or time.time(), False
    if (n := len(_COMMIT.findall(_cmd(args.get('command') or args.get('cmd'))))):
        r['calls'] = [*r.get('calls', []), {'t0': at - HOOK_RUN, 't1': at, 'n': n}][-500:]; got = True
    paths = [args.get(k) for k in ('file_path', 'notebook_path', 'path') if args.get(k)] if str(tool) in _EDITS else []
    for p in filter(None, (_rel(r['cwd'], x) for x in [*paths, *_PATCHED.findall(str(args.get('input') or args.get('patch') or ''))])):
        r.setdefault('paths', {})[p] = at; got = True
    if got: _save(store, tid, r)


def _seen_fold(st: tuple, u: dict):
    "One update into ([{t0, t1, n}], {path: at}, {call id: its start and command}) - read once, as it is appended (codingchat.follow)."
    c, p, calls = st
    if u.get('sessionUpdate') not in ('tool_call', 'tool_call_update'): return
    t = _epoch(u.get('_at'))
    o = calls.setdefault(str(u.get('toolCallId') or ''), {'t0': t, 'cmd': ''})
    if (cmd := _cmd((u.get('rawInput') or {}).get('command'))): o['cmd'] = cmd
    for b in u.get('content') or []:
        if isinstance(b, dict) and b.get('type') == 'diff' and b.get('path'): p[str(b['path'])] = t
    for l in (u.get('locations') or []) if u.get('kind') == 'edit' else []:
        if isinstance(l, dict) and l.get('path'): p[str(l['path'])] = t
    if u.get('status') in ('completed', 'failed') and (n := len(_COMMIT.findall(o['cmd']))): c.append({'t0': o['t0'] or t, 't1': t, 'n': n}); o['cmd'] = ''


def _acp_seen(tid: int) -> tuple:
    "([{t0, t1, n}], {path: at}) - the commit calls and the edits of every ACP session of the task, read off its kept record."
    from . import codingchat, session_artifacts
    calls, paths = [], {}
    for f in sorted((session_artifacts.root() / str(int(tid))).glob('acp-*.jsonl')):
        c, p = codingchat.follow(f, _seen_fold, lambda: ([], {}, {}), lambda st: (list(st[0]), dict(st[1])))
        calls += c; paths.update(p)
    return calls, paths


def own(store, tid: int, r: dict = None) -> dict:
    """{'commits': [sha, ...] oldest first, 'paths': {path: at}, 'at'} - the task's own commits (still on a local branch) and the files its
    edits wrote. Each commit call takes the newest commits made while it ran, as many as it made: never one from before it or after it."""
    r = r if r is not None else record(store, tid)
    cwd = r.get('cwd') or ''
    if not cwd or not os.path.isdir(cwd): return {'commits': [], 'paths': {}, 'at': ''}
    calls, seen_ = _acp_seen(tid)
    calls, paths = [*calls, *r.get('calls', [])], {**{q: t for k, t in seen_.items() if (q := _rel(cwd, k))}, **r.get('paths', {})}
    hist = [(x[0], int(x[1])) for l in _said(cwd, 'log', '--branches', '-n', '5000', '--format=%H %ct').splitlines()
            if len(x := l.split()) == 2 and x[1].isdigit()] if calls else []
    # ...each call's window found by its times, never by reading the whole history again (600 calls x 5,000 commits: 0.25 s a read)
    mine, by = {}, sorted(range(len(hist)), key=lambda i: hist[i][1])
    ts = [hist[i][1] for i in by]
    for c in calls:
        got = sorted(by[bisect.bisect_left(ts, c['t0'] - SLACK):bisect.bisect_right(ts, c['t1'] + SLACK)])     # ...in the history's order: newest first
        mine.update([hist[i] for i in got if hist[i][0] not in mine][:c['n']])
    return {'commits': [h for h, _ in sorted(mine.items(), key=lambda x: x[1])], 'paths': paths, 'at': _stamp(max([*mine.values(), *paths.values()], default=0))}


def _numstat(out: str, got: dict = None) -> dict:
    got = {} if got is None else got
    for l in out.splitlines():
        p = l.split('\t')
        if len(p) < 3: continue
        f = got.setdefault(p[2], {'path': p[2], 'plus': 0, 'minus': 0})
        f['plus'] += int(p[0]) if p[0].isdigit() else 0; f['minus'] += int(p[1]) if p[1].isdigit() else 0
    return got


def _edited(cwd, paths) -> list:
    "Of the files the task's edits wrote, those still uncommitted in the checkout."
    if not paths: return []
    # ...the whole tree's changes asked, the answer kept by those files alone: what is dirty of them is all it says
    return _held(cwd, 'edited', lambda: (lambda d: [p for p in paths if p in d])(set(dirty(cwd))), paths)


def _untracked(cwd, paths) -> list:
    return [l for l in _said(cwd, 'ls-files', '--others', '--exclude-standard', '--', *paths, paths=paths).splitlines() if l.strip()][:NEW_N] if paths else []


def _new_diff(cwd, f) -> str: return _run(cwd, 'diff', '--no-index', '--', '/dev/null', f)[1]    # git exits 1 when they differ: its output is the diff


_EACH = '\x01\x02'
def _each(cwd, commits, *opts, n=200) -> dict:
    """{sha: what `git show <opts> --format= <sha>` says} for every commit of `commits`, asked in one process a few hundred at a time: a
    process a commit was ~0.1 s each, and a task of 600 commits sat 55 s on its first read after a restart. Where git refuses a part, its
    commits are left out: the caller asks each of those alone, as before."""
    got, hs = {}, [h for h in dict.fromkeys(commits) if _SHA.fullmatch(h)]
    for i in range(0, len(hs), n):
        rc, out, _ = _run(cwd, 'show', *opts, '--format=%x01%x02%H', *(asked := hs[i:i + n]))
        if rc != 0: continue
        for part in out.split(_EACH)[1:]:
            h, _, rest = part.partition('\n')
            if h.strip() in asked: got[h.strip()] = rest.strip()
    return got


def _shown(cwd, commits):
    "Every commit's `show --numstat` not yet known (_fixed), known now - asked together (_each)."
    key = lambda h: (_path(cwd), ('show', '--numstat', '--format=', h))
    for h, out in _each(cwd, [h for h in commits if key(h) not in _FIXED], '--numstat').items(): _FIXED[key(h)] = (0, out, '')


def _own_files(cwd, o) -> list:
    got, ed = {}, _edited(cwd, list(o['paths']))
    _shown(cwd, o['commits'])
    for h in o['commits']: _numstat(_ok(_fixed(cwd, 'show', '--numstat', '--format=', h)), got)
    if ed: _numstat(_said(cwd, 'diff', '--numstat', 'HEAD', '--', *ed, paths=ed), got)
    for n in _untracked(cwd, ed):
        try:
            with open(os.path.join(cwd, n), encoding='utf-8', errors='replace') as f: lines = sum(1 for _ in f)
        except OSError: lines = 0
        got.setdefault(n, {'path': n, 'plus': lines, 'minus': 0})
    return list(got.values())


def merged(diffs) -> str:
    """Several unified diffs as one, each file once: a file two commits touched is its first header with every part under it, in order - the
    way a pull request lists a file once however many commits changed it."""
    heads, parts = {}, {}
    for d in diffs:
        for blk in re.split(r'(?m)^(?=diff --git )', d or ''):
            if not blk.startswith('diff --git '): continue
            head, at, body = blk.partition('\n@@')
            k = blk.split('\n', 1)[0]
            heads.setdefault(k, head.rstrip('\n') + '\n'); parts.setdefault(k, [])
            if at: parts[k].append('@@' + body if body.endswith('\n') else '@@' + body + '\n')
    return ''.join(heads[k] + ''.join(parts[k]) for k in heads)


def _own_diff(cwd, o) -> str:
    ed = _edited(cwd, list(o['paths']))
    ps = _each(cwd, o['commits'], '-p')
    return merged([*(ps[h] if h in ps else _git(cwd, 'show', '--format=', '-p', h) for h in o['commits']), _git(cwd, 'diff', 'HEAD', '--', *ed) if ed else '',
                   *(_new_diff(cwd, f) for f in _untracked(cwd, ed))])


def _fork(cwd, base, br, start) -> str:
    "Where the agent's own branch left its base - what a pull request of it starts from; the task's start where git cannot say."
    return _said(cwd, 'merge-base', base, br) or start


def state(store, tid: int, full: bool = False) -> dict | None:
    """What the task's work is, and the question to land it - None when no session of it started in a checkout. On a branch of its own: that
    branch against where it left its base. On the base itself, shared with every other agent and release: only its own commits and edits."""
    r = record(store, tid)
    # the checkout's HEAD is this task's branch only while its agent is the one in there: with a peer in the same checkout it may be the
    # peer's, so it is read then only at this task's own close (wrapup -> seen)
    if r.get('cwd') and _alone(tid, r['cwd']): r = seen(store, tid)
    cwd, base, start = r.get('cwd'), r.get('base'), r.get('start')
    if not (cwd and base and start and os.path.isdir(cwd)): return None
    br = r.get('branch') or ''
    mine = bool(br) and bool(sha(cwd, f'refs/heads/{br}'))
    o = None if mine else own(store, tid, r)
    files = (_stat(cwd, _fork(cwd, base, br, start), br) if mine else _own_files(cwd, o)) if sha(cwd, br if mine else base) else []
    ahead = int(_said(cwd, 'rev-list', '--count', f'{base}..{br}') or 0) if mine else 0
    out = {'task': task_ref(tid), 'cwd': cwd, 'repo': _repo(cwd), 'base': base, 'branch': br if mine else base, 'own': mine, 'ahead': ahead,
           'shared': not mine, 'commits': ahead if mine else len(o['commits']),
           # ...WHERE IT STANDS IN THE CHAT: when its newest change came in - and once pushed on the shared base, where none of its own is
           # left to date it by, when it landed (the card gallery, 2026-11-25: the Push card had no place from its press on and was gone
           # from the chat - a line under the turn said what the card should have)
           'at': _stamp(int(_said(cwd, 'log', '-1', '--format=%ct', br) or 0)) if mine else o['at'] or (r.get('landed') or {}).get('at', ''),
           'files': files, 'changed': len(files), 'plus': sum(f['plus'] for f in files), 'minus': sum(f['minus'] for f in files),
           'landed': r.get('landed'), 'proposal': r.get('proposal')}
    out['name'] = out['repo'] or os.path.basename(os.path.normpath(cwd))      # ...the card names the repository it pushes to
    # ...WORK NOT LANDED IS THE CHECKOUT'S FACT (`owed`, said in `line`), AND ITS CARD IS THE AGENT'S (the owner, 2026-11-27: "only the agent
    # raises cards"): the question stands only where the agent raised it (its proposal, nothing landed since) - none stood by itself any more
    p_ = r.get('proposal') or {}
    out['owed'] = mine and ahead > 0 and not r.get('landed')
    out['ask'] = out['owed'] and bool(p_.get('at')) and str((r.get('landed') or {}).get('at') or '') < str(p_['at'])
    # ...a question the agent RAISED is passed once the conversation moves on (proposals.move_on): greyed, nothing pressable, until the agent
    # raises it again - every card greys in place as an input comes after it, one rule (proposals._older)
    from . import proposals
    from .conversation import ep
    since, moved = ep(p_.get('at') or out.get('at')), max(float(r.get('moved') or 0), proposals.moved_on(store, tid))
    out['passed'] = bool(out['ask'] and not r.get('landed') and (p_.get('passed') or since and moved > since))
    if out['passed']: out['ask'] = False
    # ...and a passed one keeps its answers: the page draws it as the card it was, its buttons greyed (the owner, 2026-11-18) - a press still
    # needs `ask` (land), so nothing it names can go
    hows = tuple(HOW) if mine and (out['owed'] or out['passed']) else ()
    # ...and no Open a PR where its origin is no GitHub repository: a button whose press could only fail (the re-walk on Codex, 2026-11-25)
    if not out['repo']: hows = tuple(k for k in hows if k != 'pr')
    out['answers'] = [{'how': k, 'label': HOW[k]} for k in hows]
    out['line'] = said(out)
    # ...WHAT A PRESS OF THIS CARD IS FOR (land's `shown`): this ask, at this commit - the one its press lands
    out['tip'] = sha(cwd, out['branch'])
    out['shown'] = f"{p_.get('rev') or p_.get('at') or ''}@{out['tip']}"
    if full: out['diff'] = (_git(cwd, 'diff', _fork(cwd, base, br, start), br) if mine else _own_diff(cwd, o))[:DIFF_CAP]
    return out


NEW_N = 40                           # new files read into one Changes diff: past this, the agent made a tree, not a fix


def changes(store, tid: int) -> dict | None:
    """THE TASK'S WORK SO FAR, AS ONE DIFF (the owner, 2026-11-06: "where is the diff button to see code changed?"): its own branch since it left
    the base - committed or not, new files too, while the agent works - or, on the shared base, its own commits and edits alone (own). None
    when no session of it started in a checkout."""
    r = record(store, tid)
    # ...its own branch as the checkout shows it, read as state() reads it: only while no peer's session is in the same checkout
    alone = bool(r.get('cwd')) and _alone(tid, r['cwd'])
    if alone: r = seen(store, tid)
    cwd, start, base, br = r.get('cwd'), r.get('start'), r.get('base'), r.get('branch') or ''
    if not (cwd and start and os.path.isdir(cwd) and sha(cwd, start)): return None
    mine = bool(br) and bool(sha(cwd, f'refs/heads/{br}'))
    if not mine: diff = _own_diff(cwd, own(store, tid, r))
    # ...the working tree is its own branch's only while that branch is checked out and no peer works in it - else what it committed is its
    elif alone and head_branch(cwd) == br:
        new = [l for l in _git(cwd, 'ls-files', '--others', '--exclude-standard').splitlines() if l.strip()][:NEW_N]
        diff = '\n'.join([_git(cwd, 'diff', _fork(cwd, base, br, start)), *(_new_diff(cwd, f) for f in new)])
    else: diff = _git(cwd, 'diff', _fork(cwd, base, br, start), br)
    return {'base': base, 'start': start[:7], 'since': r.get('at'), 'shared': not mine, 'diff': diff[:DIFF_CAP], 'cut': len(diff) > DIFF_CAP}




def said(s: dict) -> str:
    "One line: what changed and what is asked."
    if not s: return ''
    n = f"{plural(s['changed'], 'file')} changed, +{s['plus']} -{s['minus']}"
    if s.get('landed'): return f"{s['branch']} landed ({HOW.get(s['landed'].get('how'), s['landed'].get('how'))}) - {n}."
    if s['owed']: return f"{s['branch']} is {plural(s['ahead'], 'commit')} ahead of {s['base']}: {n}. How should it land?"
    if s['own']: return f"{s['branch']} has nothing {s['base']} does not already have."
    return (f"The agent worked on {s['base']} itself, shared with other agents - {n} by its own commits and edits; there is no branch of its own "
            "to land - its own `git push` sends it.")


def _repo(cwd) -> str:
    from . import shellgate
    return shellgate.repo_of(cwd, said=_kept(cwd, 'remote', 'get-url', 'origin'))


NO_GITHUB = "this checkout's origin is not a GitHub repository"          # ...one sentence for the raise (propose) and the press (_pr)
def propose(store, tid: int, how: str, why: str = '', actor: str = 'agent') -> dict:
    """The agent's own read of how its branch should land: the close-out's question shows it marked. It lands nothing - a draft pull request on a
    repo he connected is opened at once (_draft_pr), and is still his to merge. A push is never
    asked here - it is the agent's own `git push` (PUSHED_BY_SHELL). `how` '': it asked to land with no pick of its own, and none is marked."""
    how = str(how or '').strip().lower()
    if how in ('push', 'deploy'): raise pushed_by_shell()
    if how and how not in HOW: raise ValueError(f"how is one of: {', '.join(HOW)}")
    r = record(store, tid)
    # ...raised again after it was passed (pass_over): asking is the agent's to judge, never refused - its card is live again
    prev = dict(r.get('proposal') or {})
    # ...asked now, it is after every input it heard - in that input's own second too (`moved`, pass_over)
    if [(r.get('proposal') or {}).pop('passed', None), r.pop('moved', None)] != [None, None]: _save(store, tid, r)
    s = state(store, tid)
    if not s:
        from .agenttools import refusal
        raise ValueError(refusal('no session of this task started in a git checkout - there is nothing to land yet',
                                 'work in the checkout the change belongs in - use_repo picks it (find_repos lists them)'))
    if not shown(store, tid):                     # ...a card the page would not draw is never told to its agent as on his screen (round 6, D1)
        from .agenttools import refusal
        raise ValueError(refusal('no Push card can be drawn here: Developer mode is off and this is not a checkout the owner named on this task',
                                 'ask him in one question for the folder of his checkout this work belongs in'))
    if not s['owed']: raise ValueError(s['line'])
    # ...AND A PULL REQUEST NO PRESS COULD OPEN IS NEVER RAISED (the re-walk on Codex, 2026-11-25: the checkout's origin pushed to a local folder;
    # the Open a PR card stood, and his press failed with what was known when it was raised) - the press's own refusal (_pr), said now
    if how == 'pr' and s['own'] and not s['repo']:
        from .agenttools import refusal
        raise ValueError(refusal(NO_GITHUB, "point the checkout's origin at its GitHub repository (git remote set-url origin <url>) and ask again; "
                                            'where you do not know it, ask him for it in one question'))
    if how and how not in {a['how'] for a in s['answers']}: raise ValueError(f"how is one of: {', '.join(a['how'] for a in s['answers'])} here - {s['line']}")
    r, named = record(store, tid), HOW.get(how) or 'landing'
    # ...and asked again while it still stands (a press refused, a better why) it keeps its place in the line of cards (cardqueue): recorded
    # on the real CLI, 2026-11-16 - a Push refused and raised again went behind the email announcing it, and the agent took the email back
    stands = prev.get('at') and not prev.get('passed') and str((r.get('landed') or {}).get('at') or '') < str(prev['at'])
    # ...`rev`: this ask's own name, whichever second it was made in (state's `shown`)
    r['proposal'] = {'how': how, 'why': ' '.join(str(why or '').split())[:400], 'at': time.strftime('%Y-%m-%d %H:%M:%S'), 'rev': uuid.uuid4().hex[:12],
                     'raised': prev.get('raised') if stands and prev.get('raised') else time.time(),       # ...its place among its turn's steps (chatlog._land)
                     **({'first': prev.get('first') or prev['at']} if stands else {})}
    _save(store, tid, r)
    if how == 'pr' and (out := _draft_pr(store, tid, state(store, tid))): return out
    store.add_comment(tid, actor, 'agent', f"Proposes to land {s['branch']}" + (f": {named}" if how else '') + (f" - {r['proposal']['why']}" if r['proposal']['why'] else '') + '.')
    store.audit('task', tid, 'land_proposed', actor, detail={'how': how})
    try:                                          # ...and asked on a chat bound to the task (agentchannels.py): answered there by the owner alone
        from . import agentchannels
        agentchannels.landing_proposed(store, tid)
    except Exception as e: logger.debug(f'{task_ref(tid)}: the landing question was not put on its channel - {e}')
    # ...A SECOND ASK IS THE SAME ONE CARD, SAID SO (walk 36: two calls stood as ONE card carrying the second's why - the agent told him "both are
    # cards"): no card is added
    again = " That is this task's one landing card, already up - no second card was raised; it now carries this why." if stands else ''
    from . import cardrow, presswait
    from .cardqueue import LAND
    if presswait.raised(LAND): cardrow.raised(store, tid, presswait.land(store, tid))    # ...the call that raised it holds at it (agenttools.held), as at any card
    return {'ok': True, 'says': f"The owner sees the {named} card now - nothing lands until they press it." + again}


def _draft_pr(store, tid: int, s: dict) -> dict | None:
    """A pull request asked for by name on a repo he connected opens now, a draft, as the agent's own `gh pr create` there does (locked rule 9: a commit,
    a branch and a pull request are pressed for him; gate.deploy decides both roads). None where it is his press: another repo, a stranger's task, a
    branch whose push ships (`deploy`, `release`: read by the one rule that holds the agent's own `git push` of it, shellgate).
    Nothing lands: the merge is the step that ships, and stays his. GitHub's no is the call's answer, and no card is left whose press meets it again."""
    from . import gate, shellgate
    if not (s and s['ask'] and s['repo']) or gate.theirs(store, tid) or not gate.deploy(store, tid, {'action': 'open_pr', 'repo': s['repo']})[0]: return None
    if any(a.get('kind') != 'branch' for a in shellgate.acts(shlex.join(['git', 'push', '-u', 'origin', s['branch']]), s['cwd'], **shellgate.its(store, tid))): return None
    try: return _pr(store, tid, s, 'agent')
    except Refused as e:
        r = record(store, tid); r.pop('proposal', None); _save(store, tid, r)
        store.audit('task', tid, 'land_refused', 'agent', detail={'how': 'pr', 'why': str(e)[:300]})
        from .agenttools import refusal
        raise ValueError(refusal(str(e), 'do what that needs and ask again; where only he can (a token, its permissions), tell him in one line')) from e


# A GIT ACT PROPOSED ANY WAY IS THE CARD'S BUTTONS (the owner, 2026-11-09: "actions should be cards/buttons"): `land` or `open_pr` on a task
# whose own branch waits to land is the landing card's question. A PUSH IS ONE ROAD (the owner, 2026-12-01: "everything else should be one way
# always. show where it raised like everything else"): the agent's own `git push`, held for his press where the rulebook says, its card the
# exact command - asked as a card it is told so, wherever it asks
GIT_ACTS = frozenset({'push_direct', 'land', 'open_pr'})      # ...by the act's own name: an agent asks with propose kind git (agenttools.GIT_HOW)
PUSHED_BY_SHELL = "no card was raised: a push is your own `git push`, run in your shell"
def pushed_by_shell() -> ValueError:
    "...with its way on as the answer's own next step: a call refused with none was handed the same `propose` again (agenttools.failed)."
    from .agenttools import refusal
    return ValueError(refusal(PUSHED_BY_SHELL, "run it there - a push to the default branch, a force or a delete waits for his press with that exact "
                              "command on its card, and a branch of your own goes at once"))


def from_proposal(store, tid: int, p: dict) -> dict | None:
    "A proposed git act as the landing card's question (propose) - None when it is not one, or the task has no branch of its own to land."
    a = str((p or {}).get('action') or '').strip()
    if a not in GIT_ACTS: return None
    if a == 'push_direct': raise pushed_by_shell()       # ...walled too: its shell's `git` is the gate's, run as him (shellgate.git_run)
    s = state(store, tid)
    if not (s and s['own'] and (s['owed'] or s.get('passed'))): return None       # ...a passed question is raised again
    return propose(store, tid, 'pr' if a == 'open_pr' else '', str(p.get('why') or ''))       # ...the agent's own pick: `land` marks none


def asked(store, tid) -> bool:
    """Does a landing question of the agent's wait, as the record alone says it (no git - a rail build asks): it proposed one, nothing landed
    since, and the conversation has not moved past it (pass_over)."""
    r = record(store, tid); p = r.get('proposal') or {}
    return bool(p) and not p.get('passed') and str((r.get('landed') or {}).get('at') or '') < str(p.get('at') or '')


def pass_over(store, tid: int, before: float = None, said: dict = None, m: dict = None) -> bool:
    """The landing question the agent raised, passed as the chat moves on past it (proposals.set_aside_drafts: an input at `before` - one rule
    with every card's - his line `said`, or the message `m`, whose why it keeps: proposals.aside). True when one was."""
    from .proposals import aside
    from .conversation import ep
    r = record(store, tid); p = r.get('proposal') or {}
    # ...and when it moved on, for the question the checkout raises by itself (state): no turn raised it, so no proposal carries its mark
    if before and r.get('start') and before > float(r.get('moved') or 0): r['moved'] = before; _save(store, tid, r)
    if not p or p.get('passed') or str((r.get('landed') or {}).get('at') or '') >= str(p.get('at') or ''): return False
    if before is not None and ep(p.get('at')) >= before: return False
    r['proposal'] = {**p, 'passed': time.strftime('%Y-%m-%d %H:%M:%S'), 'why': aside(store, {'CreatedAt': p.get('at')}, before or time.time(), m, said)}
    _save(store, tid, r)
    return True


class Refused(RuntimeError): pass
class Moved(Refused): "The card he pressed is not the one that stands: his to look at, no work for its agent."


def _conflict(store, tid: int, s: dict, how: str, files: list) -> dict:
    """Aborted, so nothing landed half-done - and the conflict is the agent's next turn."""
    names = ', '.join(files[:30]) or 'files git did not name'
    text = (f"LANDING CONFLICT: {HOW[how]} of {s['branch']} onto {s['base']} stopped on conflicts in {names}. It was aborted - nothing "
            f"landed and the checkout is as it was. Resolve these conflicts on {s['branch']} (rebase it onto {s['base']}, or merge "
            f"{s['base']} into it), commit, then say done - the owner lands it again.")
    store.add_comment(tid, 'router', 'agent', f"{HOW[how]} stopped on conflicts in {names} - aborted, nothing landed; the agent has it now.")
    store.audit('task', tid, 'land_conflict', 'router', 'agent', {'how': how, 'files': files[:30]})
    _hand_back(store, tid, text)
    return {'ok': False, 'conflict': files, 'says': f"Conflicts in {names} - nothing landed. The agent is resolving them."}


def _hand_back(store, tid, text):
    """Taskuary's words to the task's agent by the one road (general.to_agent) - one started where the last left nothing to resume, and where none can, the task says so, once. Where a
    call of its agent is held at the card, they are that call's answer (agenttools.wait_for), never steered or prompted beside it."""
    from . import events, general, presswait
    if presswait.holding(at=(store, tid)): return events.note(store, int(tid), text)
    try: told = general.to_agent(store, tid, text, 'router', pressed=True, start=True)        # ...what came of his press to land it
    except Exception as e: told = logger.warning(f'{task_ref(tid)}: the landing was not handed back to the agent - {e}')
    if not told: store.add_comment_once(tid, 'taskuary', 'agent', 'No agent could be told what landed.')


def _ff(cwd, base, tip):
    "Move `base` to the commit `tip`: in the tree when `base` is checked out, else by its ref alone (compare-and-swap)."
    if head_branch(cwd) == base:
        rc, out, err = _run(cwd, 'merge', '--ff-only', tip)
        if rc: raise Refused(f'fast-forwarding {base} was refused: {(err or out)[:300]}')
        return
    rc, _, err = _run(cwd, 'update-ref', f'refs/heads/{base}', tip, sha(cwd, base))
    if rc: raise Refused(f'{base} moved while landing - nothing changed ({err[:200]})')


MOVED = 'the work changed after this card was drawn, so nothing landed - look at it as it stands now, then press again'
def land(store, tid: int, how: str, actor: str = 'owner', shown_: str = '') -> dict:
    """The owner's answer to the landing question, carried out. {'ok', 'says', ...}; a conflict is {'ok': False, 'conflict': [...]}.
    A REFUSED PRESS IS KEPT, AND ITS AGENT HAS IT (rules part 4, the stress round 2026-11-10): a push the remote turned down - someone pushed
    first: "pull and rebase, then push again" - was said only in the press's own answer. Nothing on the task after a reload, the agent that
    could rebase never told, and the next Push refused the same way. A line in the chat, and the refusal handed to the agent by the one road.
    `shown_`: the card he pressed (state's `shown`), as every surface that offers one holds it: another in its place runs nothing, and is his to look at."""
    how = str(how or '').strip().lower()
    try: return _land(store, tid, how, actor, shown_)
    except Moved: raise
    except Refused as e:
        store.audit('task', tid, 'land_refused', actor, detail={'how': how, 'why': str(e)[:300]})
        _hand_back(store, tid, f"The owner pressed {HOW.get(how, how)} on your work and it was refused: {e}. The question "
                               "stays on the task. Do what that needs from your side, then ask for it again (propose kind git) - or say in a line why you cannot.")
        raise


def _land(store, tid: int, how: str, actor: str, shown_: str = '') -> dict:
    "...by the one read of the work it checks his press against: the commit that read found is what lands, whatever its branch is given meanwhile."
    if how in ('push', 'deploy'): raise pushed_by_shell()
    if how not in HOW: raise ValueError(f"how is one of: {', '.join(HOW)}")
    s = state(store, tid)
    if s and s.get('passed'):
        # ...refused with the sentence its greyed card reads (proposals.passed_why, 2026-11-17), its question standing as a card would
        from .proposals import passed_why
        p = s.get('proposal') or {}
        raise ValueError(passed_why(store, {'AsideWhy': p.get('why')}))
    if not s or not s['ask']: raise ValueError((s or {}).get('line') or 'nothing to land on this task')
    if how not in {a['how'] for a in s['answers']}: raise ValueError(f"{HOW[how]} is not offered here - {s['line']}")
    if shown_ and s['shown'] != shown_: raise Moved(MOVED)
    cwd, base, br, tip = s['cwd'], s['base'], s['branch'], s['tip']
    head, said_ = head_branch(cwd), ''
    if how == 'rebase':
        if not is_ancestor(cwd, base, tip):
            if head != br: raise Refused(f'rebasing {br} needs it checked out in {cwd}, and the checkout is on {head or "a detached HEAD"} - nothing changed')
            if (d := dirty(cwd)): raise Refused(f"the checkout has uncommitted changes ({', '.join(d[:5])}) - commit or stash them first; nothing changed")
            if sha(cwd, br) != tip: raise Moved(MOVED)
            rc, out, err = _run(cwd, 'rebase', base, timeout=300)
            if rc:
                files = conflicted(cwd)
                _run(cwd, 'rebase', '--abort')
                if files: return _conflict(store, tid, s, how, files)
                raise Refused(f'the rebase was refused: {(err or out)[:300]} - nothing changed')
            tip = sha(cwd, br)
        _ff(cwd, base, tip)
        said_ = f'Rebased {br} onto {base} and fast-forwarded {base} to it ({sha(cwd, base)[:7]}).'
    elif how == 'merge':
        msg = f"Merge {br}"                     # ...a commit is pushed and read by others: no task handle in it
        if head == base:
            rc, out, err = _run(cwd, 'merge', '--no-ff', '--no-edit', '-m', msg, tip, timeout=300)
            if rc:
                files = conflicted(cwd)
                _run(cwd, 'merge', '--abort')
                if files: return _conflict(store, tid, s, how, files)
                raise Refused(f'the merge was refused: {(err or out)[:300]} - nothing changed')
        else:
            rc, out, err = _run(cwd, 'merge-tree', '--write-tree', '--name-only', base, tip, timeout=300)
            lines = out.splitlines()
            if rc == 1: return _conflict(store, tid, s, how, out.partition('\n\n')[0].splitlines()[1:31])    # the tree, the conflicted names, a blank line, git's messages
            if rc or not lines: raise Refused(f'the merge could not be worked out: {(err or out)[:300]} - nothing changed')
            old = sha(cwd, base)
            rc, new, err = _run(cwd, 'commit-tree', lines[0], '-p', old, '-p', tip, '-m', msg)
            if rc or not new: raise Refused(f'the merge commit could not be written: {err[:200]} - nothing changed')
            rc, _, err = _run(cwd, 'update-ref', f'refs/heads/{base}', new, old)
            if rc: raise Refused(f'{base} moved while landing - nothing changed ({err[:200]})')
        said_ = f'Merged {br} into {base} with a merge commit ({sha(cwd, base)[:7]}).'
    elif how == 'pr': return _pr(store, tid, s, actor)
    else:
        if sha(cwd, br) != tip: raise Moved(MOVED)
        if head == br:
            if (d := dirty(cwd)): raise Refused(f"the checkout is on {br} with uncommitted changes ({', '.join(d[:5])}) - nothing was discarded")
            rc, out, err = _run(cwd, 'checkout', base)
            if rc: raise Refused(f'could not leave {br}: {(err or out)[:200]} - nothing was discarded')
        rc, out, err = _run(cwd, 'update-ref', '-d', f'refs/heads/{br}', tip)          # ...only while it is still the work he looked at
        if rc: raise Refused(f'{br} could not be deleted: {(err or out)[:200]}')
        said_ = f"Discarded {br} - its {plural(s['ahead'], 'commit')} are gone from {base}'s checkout."
    return _landed(store, tid, how, said_, actor, sha(cwd, base))


# ── REVIEW BEFORE IT LANDS: a part turned down is taken back out (the owner, 2026-11-06: "i do like you can review the code diffs") ──
# Safe only where it touches nothing anyone else is using: the task's own branch checked out, no agent at work in the checkout (its own
# included - it would be editing the very file), nothing uncommitted in the files it reverts, and each part exactly as the owner saw it
# (its text matched against the diff now). Then `git apply -R` of those hunks alone, checked first, and ONE commit on the branch saying
# so - a revert the owner can read in the log, and undo with git like any commit. Anything else changes nothing and says why.
def _raw(cwd, *args) -> bytes:
    "git's stdout as BYTES: a patch is applied as git wrote it - a text read loses a CRLF file's \\r and a last line's trailing spaces."
    from . import spawn
    p = spawn.run([*spawn.git(cwd), *args], capture_output=True, timeout=60)
    if p.returncode: raise Refused(f"git {args[0]} failed: {(p.stderr or b'').decode('utf-8', 'replace')[:200]}")
    return p.stdout or b''


def hunks_of(diff: bytes) -> tuple:
    "(header, [hunk, ...]) of ONE file's diff, as bytes: the lines before the first @@, then each @@ and the lines under it."
    lines = diff.split(b'\n')
    if lines and lines[-1] == b'': lines.pop()
    at = [i for i, l in enumerate(lines) if l.startswith(b'@@')]
    if not at: return lines, []
    return lines[:at[0]], [lines[a:b] for a, b in zip(at, at[1:] + [len(lines)])]


_norm = lambda s: str(s).replace('\r\n', '\n').replace('\r', '').rstrip('\n')


def revert(store, tid: int, picks: list, actor: str = 'owner') -> dict:
    """Take the parts the owner turned down back out of the task's branch: picks [{path, index, text}] - the hunk's index in that file's diff
    since the task started, and its text as the viewer showed it. Nothing changes unless every part still reads as shown."""
    import tempfile
    from . import peers
    from .blackboard import norm
    s = state(store, tid)
    if not s: raise ValueError('no session of this task started in a git checkout - there is nothing to review')
    if s.get('landed'): raise Refused('it has already landed - nothing changed')
    if not picks: raise ValueError('no part was marked to revert')
    cwd, br = s['cwd'], s['branch']
    start = _fork(cwd, s['base'], br, record(store, tid).get('start'))           # the parts as the card's diff numbered them (state)
    if (head := head_branch(cwd)) != br: raise Refused(f'reverting a part needs {br} checked out in {cwd}; it is on {head or "a detached HEAD"} - nothing changed')
    if any(norm(t.cwd) == norm(cwd) for t in peers.working(at_rest=False)):
        raise Refused('an agent is working in this checkout - stop it or let it finish first; nothing changed')
    by = {}
    for p in picks: by.setdefault(str(p.get('path') or ''), []).append(p)
    if (d := [f for f in dirty(cwd) if f in by]): raise Refused(f"{', '.join(d[:5])} {'has' if len(d) == 1 else 'have'} uncommitted changes - nothing changed")
    patch = b''
    for path, ps in by.items():
        head_, hs = hunks_of(_raw(cwd, 'diff', start, br, '--', path))
        if not hs: raise Refused(f'{path} has no change to revert any more - nothing changed')
        for p in ps:
            i = int(p.get('index', -1))
            if not 0 <= i < len(hs) or _norm(b'\n'.join(hs[i]).decode('utf-8', 'replace')) != _norm(p.get('text') or ''):
                raise Refused(f'{path} changed since you looked at it - open the diff again; nothing changed')
        patch += b'\n'.join(head_ + [l for i in sorted({int(p['index']) for p in ps}) for l in hs[i]]) + b'\n'
    with tempfile.NamedTemporaryFile('wb', suffix='.patch', delete=False) as f: f.write(patch)
    try:
        rc, out, err = _run(cwd, 'apply', '-R', '--check', '--whitespace=nowarn', f.name)
        if rc: raise Refused(f'those parts no longer take back cleanly: {(err or out)[:200]} - nothing changed')
        rc, out, err = _run(cwd, 'apply', '-R', '--whitespace=nowarn', f.name)
        if rc: raise Refused(f'git refused the revert: {(err or out)[:200]} - nothing changed')
        n = len(picks)
        msg = f"Revert {plural(n, 'part')} turned down in review"
        rc, out, err = _run(cwd, 'commit', '-q', '-m', msg, '--', *by)
        if rc:
            _run(cwd, 'apply', '--whitespace=nowarn', f.name)          # put the tree back as it was: the revert is all or nothing
            raise Refused(f'the revert could not be committed: {(err or out)[:200]} - nothing changed')
    finally:
        try: os.unlink(f.name)
        except OSError: pass
    said_ = f"Reverted {plural(n, 'part')} of {', '.join(by)} on {br} ({sha(cwd, br)[:7]})."
    store.add_comment(tid, actor, 'human', said_)
    store.audit('task', tid, 'land_review_revert', actor, detail={'files': list(by)[:30], 'parts': n})
    return {'ok': True, 'says': said_, 'state': state(store, tid)}


def _landed(store, tid, how, said_, actor, at_sha='', **extra) -> dict:
    r, own = record(store, tid), actor == 'agent'          # ...opened with no press of his (_draft_pr): its card says so, and the call is answered here
    r['landed'] = {'how': how, 'at': time.strftime('%Y-%m-%d %H:%M:%S'), 'sha': at_sha, **({'unasked': True} if own else {}), **extra}
    # ...told before the record says it landed: that write lets the call held at the question go, and told after it the agent heard it twice
    if not own: _hand_back(store, tid, f"{said_} The owner pressed {HOW[how]} on your branch.")
    _save(store, tid, r)
    store.add_comment(tid, actor, 'agent' if own else 'human', said_)
    store.audit('task', tid, 'landed', actor, detail={'how': how, 'sha': at_sha[:12], **extra})
    # ...AND THE AGENT GOES ON: a branch landed or a pull request opened was the press its turn waited on (the owner, 2026-11-09: "when you hit
    # approve the agent continues and says what it did and what the next steps are")
    return {'ok': True, 'how': how, 'says': said_, **extra}


def _pr(store, tid, s, actor) -> dict:
    """Open a PR: the branch pushed and a draft pull request opened through the GitHub card. Reached by the owner's answer - their press is the
    push's press - and, on a repo he connected, by its agent's asking for one (_draft_pr)."""
    from . import ci
    cwd, base, br, repo = s['cwd'], s['base'], s['branch'], s['repo']
    if not repo: raise Refused(f'{NO_GITHUB} - push it and open the pull request by hand')
    # ...GITHUB'S NO IS THE LANDING'S NO (stress round, 2026-11-18): its own error passed land()'s handler - no line kept, the agent never told
    try: ci._conn(store, repo)
    except RuntimeError as e: raise Refused(f'{e} - nothing was pushed') from e
    t = store.get_task(tid) or {}
    plan = {'cwd': cwd, 'repo': repo, 'branch': br, 'base': base, 'sha': s['tip'], 'title': (t.get('Title') or 'work')[:120]}
    try: pr = ci.push_and_open(store, tid, plan, ci.pr_body(store, tid, repo), actor)      # ...the one road
    except RuntimeError as e: raise Refused(str(e)) from e
    return _landed(store, tid, 'pr', f"Pushed {br} and opened pull request #{pr['number']} into {base}: {pr.get('url')}", actor,
                   s['tip'], pr=pr['number'], url=pr.get('url'))
