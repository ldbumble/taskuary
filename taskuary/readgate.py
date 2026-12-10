"""AN AGENT READS HIS FILES AS HE DOES, AND NEVER HIS SECRETS (the owner, 2026-12-10, of the same agent alone in a terminal finding a file of his
outside the task's folder where Taskuary's did not: "it should be at least as good"; the locked rule 9: a read runs with no card).

A read or a listing of his own files - in the task's work area or anywhere outside it - runs, on every road, whatever This computer's switch
says: a read is never a card. What stays shut is the never-list, exactly as it was: Taskuary's own home and the places sign-ins are kept
(floor.kept_secret - the same rule a web report runs under) are never read by an agent, not even on a yes, and a folder that holds one is never
read whole - its names may be listed (`ls ~`, `find ~ -name x`, `rg --files ~`, the LS tool), its files never read through (`grep -r ~`).
A WRITE outside the work area - and a path there handed to a program that may write it (Used) - is judged here too, by the one rulebook
(presspolicy): it runs while This computer is on and is his card while it is off; a file of his written over, a later session's settings and a write at a path nobody can read wait either way. The one card a read can
still come to is the operating system's own refusal (refused: a folder of his the wall agents run in does not reach - his yes opens it to every
agent, sandboxsetup.let_in).

What is read is found by structure, never by words: a file tool's own path argument (Read, Glob, Grep, LS, an ACP call's locations, the
API road's file tools), and in a shell line every argument that is a path - drive-rooted, ~ or a home variable, or climbing out with `..`.
Programs' own folders (Program Files, the system's, Python's) are no one's files: read freely, never written.
"""
import os, posixpath, re, sys, tempfile, time, weakref
from pathlib import Path
from urllib.parse import unquote

from . import presspolicy as pp
from .floor import resolved
NEVER = NEVER_WRITE = pp.why('secret')          # said as the one rulebook says it (presspolicy)
UNKNOWN = 'where that path leads is not known until it runs'      # a path built as the line runs: nothing says it is outside (judge)
ALLOWED = 'Allowed - agents may read that folder from now on'      # a read's Approve, said as what it did: nothing "ran" (heldCard says the same)
GRANT = 'read:'                                         # a folder the owner let this task read (store.set_perm_rule)
READ_TOOLS = ('Read', 'Glob', 'Grep', 'LS', 'NotebookRead')
_KEYS = ('file_path', 'notebook_path', 'path', 'pattern', 'dir', 'directory')
# ...one reading of a line for every gate (shellparse): where a command ends, its words, what the shell fills in
from . import shellparse as sp
from .shellparse import VAR as _VAR, RUNS as _RUNS, UNREAD, words
_WILD = re.compile(r'[*?\[]')
# a variable read by name in a script's text: Python's os.environ[...] / .get / getenv, Node's process.env, Ruby's ENV[...], Perl's $ENV{...}
_ENV_REF = re.compile(r'''(?:os\.environ(?:\.get)?|os\.getenv|process\.env|Deno\.env\.get|\bENV|\$ENV)\s*[\[({.]?\s*["']?([A-Za-z_]\w*)["']?\s*[\])}]?''')


def _n(p) -> str: return os.path.normcase(resolved(os.path.expanduser(str(p))))
def at(p, cwd: str = '') -> str | None:
    """THE ONE READING OF A PATH AS WRITTEN, for every road (a shell line's word, a file tool's argument, the path an operating system's refusal
    names): `~` his home, a rooted path itself, a relative one in `cwd` - the folder its shell is in (the session's own, or where the line has
    `cd`-ed to) - and None where that folder is not known. Never Taskuary's own process folder: a card named the app's checkout for a folder
    the command never touched (the HIPAA walk, 2026-12-07)."""
    p = os.path.expanduser(str(p))
    return p if os.path.isabs(p) else os.path.join(cwd, p) if cwd else None
def _in(p: str, root: str) -> bool: return bool(root) and (p == root or p.startswith(root.rstrip('\\/') + os.sep))


# WHAT THE AGENT WROTE IS ITS OWN WORK (the goal walk on Claude CLI, 2026-11-22: it drew a picture in a scratch folder of its own, and its read
# of the script and SVG it had just written stood as an Approve card - "outside this task's own folders" - the picture waiting on him). The
# folder of every file a task's agent writes is its own for the rest of the task; the never-places stay shut whatever it wrote there
WRITE_TOOLS = ('Write', 'Edit', 'MultiEdit', 'NotebookEdit')
WHOLE_TOOLS = ('Write',)                # ...the ones that write a file whole (judge's replaces)
# A PATH THAT IS ONLY LISTED - its names, never what is in its files: a folder holding a never-place may be listed on his press (`ls ~`,
# `find ~ -name x`, the LS tool), and is never read through (`grep -r ~`, `find ~ -exec cat`, `tar c ~`). judge reads the mark
class Listed(str): pass
# ...and a path a line WRITES WHOLE - a `>`, a truncate, a copy or a move onto it (the review, 2026-12-05: `echo x > <his file>`, `mv a <his file>`
# wrote over his work outside the task's folders with no press, where the Write tool's same act waited) - and one handed to a program the line
# cannot name (`X=$(which rm); $X -rf <his folder>`): what that program does to it is not on the line
class Whole(str): pass
class Ran(str): pass
# ...AND A PATH HANDED TO A PROGRAM THAT MAY WRITE WHERE IT IS (the review, 2026-12-10: once a read ran everywhere, `sed -i`, `sort -o`, `tar -C`,
# `git -C <his folder> commit` and `cd <his folder> && make` ran outside the task's folders with This computer off - each had waited as "a
# read" there, the only thing this parser saw in it). A line's grammar says what only reads (_only_reads: the listers, the readers, a copy's
# source, git's looks); a path any other program is handed, and the folder a line has moved to for one, may be written: it runs while This
# computer is on and is his card while it is off (judge), as any write outside the task's folders
class Used(str): pass
BLIND = Used('\0')                      # ...one of those at a path nobody can read until it runs
_READERS = {'cat', 'bat', 'nl', 'tac', 'file', 'diff', 'cmp', 'md5sum', 'sha1sum', 'sha256sum', 'shasum', 'cksum', 'xxd', 'od', 'hexdump', 'strings', 'jq', 'yq',
            'column', 'zcat', 'readlink', 'basename', 'dirname', 'test', '[', 'get-content', 'gc', 'type', 'select-string', 'sls', 'get-filehash', 'import-csv',
            'cp', 'copy', 'copy-item', 'cpi', 'xcopy', 'robocopy', 'rsync', 'install', 'ln'}
_GIT_LOOKS = {'log', 'status', 'diff', 'show', 'ls-files', 'ls-tree', 'blame', 'grep', 'rev-parse', 'describe', 'shortlog', 'cat-file'}
def _only_reads(tool: str, w: list) -> bool:
    "Does this program, called with words `w`, only read the paths it names - by its own grammar (a redirect's target is judged as the write it is)?"
    if tool == 'git': return next((x for i, x in enumerate(w[1:], 1) if not x.startswith('-') and w[i - 1] not in ('-C', '-c')), '') in _GIT_LOOKS
    if tool in ('sed', 'sort'): return not any(re.match(r'--in-place|--output' if x.startswith('--') else r'-\w*[io]', x) for x in w[1:] if x.startswith('-'))
    if tool in ('find', 'fd', 'fdfind'): return _lists(tool, w)
    return tool in _READERS or tool in _LISTS or tool in _NAMES
LIST_TOOLS = ('LS', 'Glob')
def listed(paths): return [Listed(p) if isinstance(p, str) else p for p in paths]
# ...the programs that list names, and those that only filter the names piped to them: a line of these alone reads no file's contents
_LISTS = {'ls', 'dir', 'tree', 'du', 'stat', 'find', 'fd', 'fdfind', 'get-childitem', 'gci', 'get-item', 'gi', 'test-path', 'resolve-path', 'realpath', 'pwd'}
_NAMES = {'', '=', 'head', 'tail', 'sort', 'uniq', 'wc', 'grep', 'egrep', 'fgrep', 'rg', 'findstr', 'where-object', 'where',
          '?', 'select-object', 'select', 'sort-object', 'measure-object', 'measure', 'format-table', 'ft', 'format-list', 'fl', 'out-string',
          'more', 'less', 'cut', 'tr', 'echo', 'write-output', 'write-host', 'cd', 'chdir', 'set-location', 'sl', 'pushd', 'popd', 'true'}
_RUNS_ON = ('-exec', '-execdir', '-ok', '-okdir')            # find's own way of reading what it found
# ...AND THE SEARCHERS' OWN WAYS OF LISTING NAMES (the side-by-side, 2026-12-10: the plain CLI found his file with `rg --files ~ | rg -i budget`;
# here that line was refused as a read of his sign-ins, the home folder holding them): `rg --files` prints names and opens no file, and `fd`
# finds by name - but for its own -x, which runs a program on what it found.
# ...BY THE COMMAND'S OWN GRAMMAR, never a word found anywhere on it (the review, 2026-12-10: `rg --hidden -e --files -e . ~` - `--files` there
# is the PATTERN -e takes - read every file of his home, a key among them; `fd --exec=cat`, `-Xcat` ran a reader on what was found): rg lists
# only where `--files` stands as a flag among the few flags a listing takes - any other (a pattern's -e, --pre's program) is a search, read as one;
# fd runs with -x / -X in any cluster or spelling
_RG_PLAIN = {'--files', '--hidden', '-.', '--no-ignore', '--no-ignore-vcs', '--no-ignore-parent', '-u', '-uu', '-uuu', '-L', '--follow', '-0', '--null', '-i', '-S', '-s'}
_RG_VALUED = {'-g', '--glob', '--iglob', '-t', '--type', '-T', '--type-not', '-d', '--max-depth', '--sort', '--sortr'}
_FD_RUNS = re.compile(r'-[A-Za-z0-9]*[xX]|--exec(-batch)?(=.*)?', re.S)
def _rg_lists(w: list) -> bool:
    it, got = iter(w[1:]), False
    for x in it:
        if x == '--': break
        if not x.startswith('-') or len(x) == 1: continue
        if x.split('=', 1)[0] in _RG_VALUED: '=' in x or next(it, None)
        elif x not in _RG_PLAIN: return False
        got = got or x == '--files'
    return got
def _lists(tool: str, w: list) -> bool:
    "Does this program, called with words `w`, only list names - never open what it names?"
    if tool == 'rg': return _rg_lists(w)
    if tool in ('fd', 'fdfind'): return not any(_FD_RUNS.match(x) for x in w[1:])
    return tool in _LISTS and not any(x in _RUNS_ON for x in w)
WROTE: dict = {}
def wrote(tid, paths) -> None:
    "Note the folders task `tid`'s agent wrote files in (its file tools' own paths)."
    if not str(tid or '').isdigit(): return
    WROTE.setdefault(int(tid), set()).update(_n(os.path.dirname(p) if not os.path.isdir(p) else p) for p in paths or [] if p)
    FILES.setdefault(int(tid), set()).update(_n(p) for p in paths or [] if p and not os.path.exists(p))
FILES: dict = {}            # ...and the files it made (noted before its write, so not there yet): writing one whole again is its own work




def own(store, tid, cwd: str = '', wrote: bool = True) -> list:
    """The task's own work area, as normalised roots: where it works, its outputs, Taskuary's scratch, its mail's files - and the context
    files Taskuary writes for it and tells it to read (context.files; recorded on the real CLI, 2026-11-16: its Read was refused as Taskuary's
    own data, and the agent told the owner "the task's context file was blocked from reading")."""
    from . import config, context, outputs
    # ...ITS OWN SCRATCH, never every task's (walk 9, 2026-11-23): its work folder, its kept turns and the browser's downloads - and the tasks'
    # outputs, where one task's deliverable is another's to use by its path (sharedfiles) - never another task's own scratch work
    from .browserview import downloads
    rs = [cwd] + ([outputs.work_folder(int(tid)), config.home() / 'scratch' / 'outputs', outputs.turns_folder(int(tid)), downloads(),
                   *context.files(int(tid))] if str(tid or '').isdigit() else [config.home() / 'scratch'])
    if store is not None and str(tid or '').isdigit():
        # ...and each of its messages' own folders whole (artifacts.attachment_dir's: one per message - named, never made), so a search across what came on the task
        # is its own work - timed on a long task, 2026-11-16: a grep over its mail's files was refused as Taskuary's data, and it worked around
        # ...in one read, not one a message: a held card's check listed every message's files again (a task open asked it per card - 2026-12-04)
        # ...and the copies it keeps of what it handed him, each file alone, in the same read (session_artifacts.shown; the real-AI walk, 2026-12-08:
        # the brief it had handed over was gone from its scratch, and its kept copy was Taskuary's data to it)
        ms = store._rows('SELECT m.MessageId, a.Path FROM message m LEFT JOIN attachment a ON a.MessageId=m.MessageId WHERE m.TaskId=? '
                         "UNION ALL SELECT NULL, Path FROM task_artifact WHERE TaskId=? AND Kind='shown' ORDER BY 1, 2", (int(tid), int(tid)))
        # ...each message's folder spelled under its parent resolved once, never resolved a message (a 1,500-line task resolved 1,500 at every
        # open - the disk asked a row, slow on Windows; his live app, 2026-12-10): Taskuary makes them, plain folders, never links
        att = _n(config.home() / 'attachments')
        rs += [m['Path'] for m in ms if m.get('Path')]
        mine = [att + os.sep + str(int(m)) for m in dict.fromkeys(m['MessageId'] for m in ms) if m is not None]
    else: mine = []
    rs += sorted(WROTE.get(int(tid), ())) if wrote and str(tid or '').isdigit() else []
    return list(dict.fromkeys([_n(r) for r in dict.fromkeys(map(str, rs + named(store, tid))) if r] + mine + _checkouts(store)))


def _checkouts(store) -> list:
    "Every checkout (checkouts), resolved - once a page read: the same for every task, never worked out again for each one the rail cards."
    from .readonce import kept
    return kept(('readgate.checkouts', id(store)), lambda: [_n(r) for r in dict.fromkeys(map(str, checkouts(store))) if r])
def _never() -> list:
    "The never-places (floor.kept_secret), resolved - once a page read."
    from . import floor
    from .readonce import kept
    return kept(('readgate.never',), lambda: [_n(x) for x in floor.kept_secret()])


# A FOLDER THE OWNER NAMES IS HIS GO-AHEAD (design round 3, 2026-11-18: "fix the rounding bug - my checkout is at <path>" from New, and the
# agent's every read there would have stood as a card asking him to let it read the folder he had just pointed it at). The paths in his own
# words on the task - what he typed in New, his lines in its chat - found by their shape (drive-rooted, ~ or /), each the longest stretch of
# his words that is a folder or a file here (a file: its folder). Never a place the never-list keeps: his naming it does not open it
_PATHISH = re.compile(r'(?<![\w/\\])(?:[A-Za-z]:[\\/]|~[\\/]|/(?=\w))')
def named(store, tid) -> list:
    "The folders the owner named in his own words on task `tid` that exist here."
    if store is None or not str(tid or '').isdigit(): return []
    from . import floor, general
    t = store.get_task(int(tid)) or {}
    said = [str(t.get('Summary') or '')] if t.get('OriginBase') == 'owner' else []
    said += [str(c.get('Body') or '') for c in store.list_comments(int(tid), internal=True) if c.get('ActorType') == general.USER_TYPE and not general.is_brief(c)]
    nev, out = _never(), []
    for text in said:
        for line in text.splitlines():
            for m in _PATHISH.finditer(line):
                words = line[m.start():].split(' ')
                for k in range(len(words), 0, -1):           # ...the longest stretch first: a folder's name may hold a space
                    p = Path(' '.join(words[:k]).rstrip('.,;:)"\'`').strip('"\'`')).expanduser()
                    try: d = p if p.is_dir() else p.parent if p.is_file() else None
                    except OSError: d = None
                    if d is None: continue
                    if not any(_in(_n(d), r) for r in nev): out.append(str(d))
                    break
    return list(dict.fromkeys(out))


def checkouts(store) -> list:
    """EVERY CHECKOUT OF A REPOSITORY TASKUARY HAS IS WORK, FOR EVERY AGENT (the owner, 2026-11-16, "we went through this 50 times": a general
    agent asked to "read the folder FanApp" - his own GitHub-connected repository, whose checkout coding tasks run in): the checkouts the agents'
    profiles map their repositories to (repochoice), and every checkout a coding task's session ran in (its transcripts) - as folders, never
    the folders above them."""
    if store is None: return []
    from . import repochoice
    out = [p for p in repochoice._paths(store).values() if p]
    try: out += [r['Cwd'] for r in store._rows("SELECT DISTINCT Cwd FROM transcript WHERE IFNULL(Cwd,'')<>''") if repochoice.is_checkout(r['Cwd'])]
    except Exception: pass
    return list(dict.fromkeys(map(str, out)))


# WHAT ITS OWN CLI FETCHED FOR IT IS ITS WORK TOO (the owner, 2026-11-16, of a research turn whose PDF read-back was held as a card under its
# finished answer: "files the agent's own CLI downloaded during the task count as its work area"). The exact folders, never their parents:
# Claude Code keeps what a WebFetch saved in <its home>/projects/<the session's folder, spelled>/<session>/tool-results - the project part
# names THIS task's folder, so another task's or the owner's own sessions are not in it; Codex keeps the pictures it made in
# <CODEX_HOME>/generated_images/<thread>, read here only for the threads this task's sessions ran. Everything else in those homes - their
# sign-ins, settings, other sessions - still asks, or is never read (floor.kept_secret).
def _slug(cwd: str) -> str: return re.sub(r'[^A-Za-z0-9]', '-', str(cwd or ''))
def fetched(p: str, cwd: str = '', sids=()) -> bool:
    """Is normalised path `p` inside a folder the task's own CLI downloaded into: Claude Code's tool-results for a session started in `cwd`,
    or Codex's pictures for one of `sids`?"""
    from .climodels import claude_home
    if cwd:
        base = _n(Path(claude_home()) / 'projects' / _slug(cwd))
        if _in(p, base):
            rest = p[len(base):].lstrip('\\/').split(os.sep)
            if len(rest) >= 3 and rest[1] == 'tool-results' and rest[0]: return True
    codex = _n(Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex') / 'generated_images')
    return any(_in(p, _n(Path(codex) / str(sid))) for sid in sids if sid)


def _sids(store, tid) -> list:
    """The ids of the CLI sessions this task's agents ran (their transcripts) and its chat's kept conversation (session_resume - his live app,
    2026-11-25: a chat on Codex keeps no transcript, so the picture its own image tool drew for the task was nobody's work): the threads
    whose own downloads are its work."""
    if store is None or not str(tid or '').isdigit(): return []
    try: kept = (store.saved_session(int(tid)) or {}).get('NativeId')
    except Exception: kept = None
    try: return [*(r['Sid'] for r in store._rows('SELECT DISTINCT Sid FROM transcript WHERE TaskId=?', (int(tid),)) if r.get('Sid')), *([kept] if kept else [])]
    except Exception: return [kept] if kept else []


_PLACES: dict = {}
def _open() -> list:
    """The open places (_places), resolved once for the places they are: programs' and the system's folders, the same for every task and
    every read - resolved again only where one of them is spelled otherwise (a setting, the environment). Resolving asks the disk: a task's
    open resolved the same 25 folders four times over (his live app, 2026-12-10)."""
    k = tuple(map(str, _places()))
    if k not in _PLACES:
        if len(_PLACES) > 8: _PLACES.clear()
        _PLACES[k] = [_n(r) for r in k]
    return list(_PLACES[k])
def _places() -> list:
    """The temp folder, where a CLI keeps its scratchpad, and installed programs' folders - nobody's files: reading a library or a tool
    there is not reading the owner's things. Judged after the never-list: Taskuary's home in a temp folder is still Taskuary's."""
    rs = [tempfile.gettempdir(), sys.base_prefix, sys.prefix, *(os.environ.get(v) for v in ('ProgramFiles', 'ProgramFiles(x86)', 'ProgramW6432', 'SystemRoot'))]
    # ...and a program installed for this user alone (%LOCALAPPDATA%\Programs - Python, VS Code, most per-user installers): the real-CLI walk,
    # 2026-11-16 - an agent looking for its python (`ls .../AppData/Local/Programs/Python`) was held as a card asking him to let it read "Python"
    if os.name == 'nt' and os.environ.get('LOCALAPPDATA'): rs.append(os.path.join(os.environ['LOCALAPPDATA'], 'Programs'))
    # ...never /proc whole: the system's own files there are read freely, what a process holds waits (_proc_free)
    if os.name != 'nt': rs += ['/tmp', '/usr', '/bin', '/lib', '/opt', '/dev', '/sys', '/System', '/Library', '/Applications']
    # ...and A CLI'S OWN INSTRUCTIONS - the skills, plugins, agents and commands it loads to work (the owner's live task, 2026-11-17: a coding
    # agent reading ~/.claude/skills/impeccable/reference/craft-floor.md stood as a card "Read craft-floor.md in reference"). Its sign-ins and
    # settings in the same home stay on the never-list (floor.kept_secret), judged before this
    from .climodels import claude_home, codex_home
    rs += [Path(h) / d for h in (claude_home(), codex_home(), Path.home() / '.agents') for d in ('skills', 'plugins', 'agents', 'commands')]
    return [r for r in rs if r]


# ...AND WHERE PROGRAMS INSTALLED FOR THE WHOLE MACHINE KEEP THEIR OWN FILES (%ProgramData%: a package manager's bin, a tool's shims), ITS NAMES
# ARE LISTED (the real-CLI check, 2026-11-26: an agent looking for a converter ran `ls C:/ProgramData/chocolatey/bin` - held as a card asking
# him to let it read "bin", and it stopped there). Names only (Listed): what a file there holds - a service's keys, a program's data - waits as before
# ...and /proc's: which processes there are is no secret (`ls /proc`), what one holds is
def _listable() -> list: return [_n(os.environ['ProgramData'])] if os.name == 'nt' and os.environ.get('ProgramData') else [] if os.name == 'nt' else [_n('/proc')]
def _proc_free(p: str) -> bool:
    "Is normalised `p` one of /proc's own files, or a process's plain facts - read as a program's folder is (floor.proc_kept says what is not)?"
    from . import floor
    return os.name != 'nt' and _in(p, _n('/proc')) and not floor.proc_kept(p)


_ROOTS: dict = {}
ROOTS_FOR = 2.0                 # seconds a task's roots serve the checks beside them, while nothing they are read from was written
def _roots(store, tid, cwd: str) -> tuple:
    """(the roots a read may be let through in, the never-places) for task `tid` working in `cwd` - THE TASK'S ROOTS ONCE, never once a card:
    a task open worked them out for each held read it had - its mail's files, the folders he named, every checkout - 3 s on a 1,700-row task
    with 20 such cards, and the card pass behind it as much again (2026-12-04). Once a page read (readonce); else kept for a beat while nothing
    they are read from was written (the processing generation: its mail, files, lines and sessions; the files its agent wrote)."""
    from .readonce import kept, _ONCE
    make = lambda: (own(store, tid, cwd) + _open(), _never())
    if _ONCE.get() is not None: return kept(('readgate.roots', id(store), str(tid), cwd), make)
    try: gen = (store._one('SELECT DirtyGeneration AS g FROM processing_reconcile_state WHERE Singleton=1') or {}).get('g')
    except Exception: return make()
    k, now, stamp = (id(store), str(tid), cwd), time.monotonic(), (gen, len(WROTE.get(int(tid), ())) if str(tid or '').isdigit() else 0)
    if gen is not None and (hit := _ROOTS.get(k)) and hit[0] == stamp and now - hit[1] < ROOTS_FOR and hit[3]() is store: return hit[2]
    if len(_ROOTS) > 256: _ROOTS.clear()
    v = make(); _ROOTS[k] = (stamp, now, v, weakref.ref(store)); return v


def opened(store, tid, p: dict) -> bool:
    """A held step that was only reads the gate lets through now (`p` a shell_act payload): never his to answer, so never drawn (the owner,
    2026-11-17: "Read craft-floor.md in reference · Dismissed" stood after the CLI's own skills were opened - "it told you to get rid of it").
    His own Approve is no opening here: a folder he let in stays his press, on its card."""
    from . import shellgate
    if p.get('action') != 'shell_act' or not p.get('reads'): return False
    cwd = p.get('cwd') or ''
    from .readonce import kept
    if p.get('command') and pp.held(shellgate.acts(p['command'], cwd, kept(('shellgate.began', id(store), str(tid)), lambda: shellgate.began(store, tid)))) or pp.why('dangerous_system') in str(p.get('why') or ''): return False
    # ...THE TASK'S ROOTS ONCE FOR A PAGE READ (readonce), never once a card: a task open worked them out for each held read it had - its mail's
    # files, the folders he named, every checkout - 3 s on a 1,700-row task with 20 such cards (2026-12-04)
    ok, nev = _roots(store, tid, cwd)
    # ...AND ITS READS AS THE GATE WROTE THEM, never resolved again: each is the folder judge resolved as it held the step (shellgate.check), so
    # only its case is folded here - resolving asks the disk, a card at a time on every read of its task and on every task the rail cards
    # (his live app, 2026-12-10: 30% of an 11.6 s open in realpath, on Windows)
    return all(not any(_in(f, r) for r in nev) and any(_in(f, r) for r in ok) for f in map(os.path.normcase, map(str, p['reads'])))


def granted(store, tid) -> list:
    "The folders he let agents into: for good (sandboxsetup.folders) - and a task's own, as his presses before a yes was kept for good were."
    if store is None: return []
    from .sandboxsetup import folders
    kept = [_n(f) for f in folders(store)]
    if not str(tid or '').isdigit(): return kept
    return kept + [r['Pattern'][len(GRANT):] for r in store.perm_rules(int(tid)) if str(r.get('Pattern') or '').startswith(GRANT) and r.get('Answer') == 'allow']


def grant(store, folders, write: bool = False) -> None:
    "His yes to a folder card: kept for every agent from then on, the wall opened for it (sandboxsetup.let_in - ValueError for a walled-off one)."
    from .sandboxsetup import let_in
    for f in folders or []: let_in(store, f, write)


def judge(store, tid, paths, cwd: str = '', write: bool = False, unread=(), replaces: bool = False, every: bool = False) -> tuple:
    """(held, never) for the paths a call reads: `held` one step per folder outside the work area ({'tool', 'what', 'why', 'where',
    'folder'} - shellgate's own shape), `never` the reason when one is Taskuary's own or a sign-in place ('' else). None in `paths` is a
    path that could not be read, held as a step of its own. `write`: the paths it writes - the same work area and never-places, and of
    the open places only the temp folder: a program's own folder (Taskuary's package among them) is read freely, never written.
    `unread`: the words those unreadable paths were written as - named on their step, which says what is so: where it leads is not known.
    `replaces`: the call writes a whole file (Write) - one that is already there outside the work area is written over.
    WHAT WAITS IS THE RULEBOOK'S (presspolicy, the owner 2026-11-30 #1: reading or writing outside the task's folders RUNS): every path is one
    act - a read, a write, a file written over, a later session's settings, a path nobody can read until it runs - and only what decide() holds
    is returned as held. A READ IS NEVER HELD FOR WHERE IT IS (the owner, 2026-12-10): outside the work area it runs, This computer on or off."""
    if not paths: return [], ''
    from . import floor
    mine, nev, sids = own(store, tid, cwd, wrote=not replaces), _never(), () if write else _sids(store, tid)
    made = FILES.get(int(tid), set()) if replaces and str(tid or '').isdigit() else set()
    ok = granted(store, tid) + ([_n(tempfile.gettempdir())] if write else _open())
    verb = 'write' if write else 'read'
    held, blind, out, whole, ran, used = {}, False, [], set(), set(), set()
    for raw in paths or []:
        if raw is None or raw == BLIND: blind = True; used |= {''} if raw is not None else set(); continue
        # ...WHAT A LATER SESSION RUNS IS NEVER JUST WORK (red team #2, T2): a git hook, git's config, a CLI's settings or hooks - the floor's
        # one list (floor._is_conf), on every road - waits for his press even in the agent's own checkout; his yes lets that one file be written
        if write and floor._is_conf(c := floor._norm(raw)) and not any(_in(_n(raw), _n(g)) for g in granted(store, tid)):
            out.append(settings(f'write {os.path.basename(c)}', _n(raw))); continue
        p, pat = _n(_cut(raw)), _n(raw)
        # ...a never-place is never the work's: only a work folder INSIDE it (the task's scratch, outputs, mail in Taskuary's home) lets a
        # read there through - a checkout at the home folder does not open the sign-ins in it. A glob that can reach one is that one, and so
        # is a folder that holds one (red team #3: `grep -r token /`, `tar c ~`, `find / -exec cat` read config.toml past the never-list)
        sec = [r for r in nev if _in(p, r) or (_reaches(pat, r) if pat != p else _in(r, p) and not isinstance(raw, Listed))]
        if any(_in(p, r) and (not sec or any(_in(r, n) for n in sec)) for r in mine) or (not sec and (fetched(p, cwd, sids) or p in made)): continue
        if sec:
            why = pp.wall_of([pp.act('own_skills' if _in(p, _n(skills_folder())) else 'secret', f'{verb} {raw}')])[0]
            return [], why if any(_in(p, r) for r in sec) else Holds(why, _cut(str(raw)), verb, _under(p, mine + granted(store, tid), sec))
        if any(_in(p, r) for r in ok) or (not write and (_proc_free(p) or isinstance(raw, Listed) and any(_in(p, r) for r in _listable()))): continue
        p = resolved(os.path.expanduser(_cut(str(raw))))     # ...said as the owner's own spelling of it, never case-folded
        folder = p if os.path.isdir(p) else os.path.dirname(p)
        held.setdefault(folder, []).append(n := '' if folder == p else os.path.basename(p))
        if isinstance(raw, Whole): whole.add((folder, n))
        if isinstance(raw, Ran): ran.add(folder)
        if isinstance(raw, Used): used.add(folder)
    over = lambda f, ns: write and any(os.path.isfile(os.path.join(f, n)) for n in ns if n and (replaces or (f, n) in whole))
    # ...outside the task's folders a read runs - never a card; a write runs while This computer is on, and is his card while it is off
    # (presspolicy.outside) - and so does a program that may write where it is handed a path (Used): said as what is known of it, that it works there
    out += [pp.act('unknown', f'{_said(f, ns, verb)} with a program it reads from a variable', tool=verb, where=f, folder=f) if f in ran else
            pp.act(pp.outside(store, 'read'), _said(f, ns, 'work on'), tool=verb, where=f, folder=f) if f in used and not write else
            ask(f, ns, write, 'overwrite_outside' if over(f, ns) else pp.outside(store, 'write_local') if write else 'read') for f, ns in held.items()]
    # ...A PATH NOBODY COULD READ IS SAID AS THAT, WITH THE WORD IT IS (walk 25: its card said "it is outside this task's own folders" of a line
    # that never left them - a reason nobody had checked): which word, and that where it leads is not known until the line runs
    named = ', '.join(dict.fromkeys(' '.join(str(u).split())[:60] for u in unread or () if str(u).strip()))
    # ...a read at a path nobody can read runs as any read does; a write there may be over anything - it waits (unknown)
    if blind: out.append(pp.act('unknown' if write else pp.outside(store, 'read') if '' in used else 'read', f'{verb} files at a path it builds from a variable' + (f' ({named})' if named else ''),
                                tool=verb, where='', folder='', **({'why': UNKNOWN} if write else {})))
    return (out if every else pp.held(out)), ''           # every: what it touches outside, run or not (its tests read the parser so)


# A FOLDER THAT ONLY HOLDS A NEVER-PLACE IS WALLED WHOLE, AND SAYS WHAT IN IT IS OPEN (the real loop, 2026-12-09: a search over the folder above
# the task's checkouts was refused in the words of a read of the sign-ins themselves - "go on with the task from what it holds" - so the agent gave
# up on code it could have searched one folder down). The rule's why as ever, and the way on that is true of THIS path: the task's folders in it
class Holds(str):
    "judge's `never` for a path that holds a never-place: the rule's why, with its own way on (`instead` - gate.instead says it on every road)."
    def __new__(cls, why, path, verb, opens):
        o = super().__new__(cls, why)
        o.instead = (f"{path} holds such a place, so it is not {'written' if verb == 'write' else 'read'} whole. "
                     + (f"Open in it, each by its own path: {', '.join(opens)}." if opens else 'A folder inside it is taken by its own path.'))
        return o
def _under(p: str, roots: list, nev: list, most: int = 6) -> list:
    "The folders of `roots` inside `p` that are outside every never-place - the outermost of them, in the roots' own order."
    rs = [r for r in dict.fromkeys(roots) if r != p and _in(r, p) and not any(_in(r, n) for n in nev) and os.path.isdir(r)]
    return [r for r in rs if not any(o != r and _in(r, o) for o in rs)][:most]


def ask(folder: str, names: list, write: bool, kind: str) -> dict:
    "THE ONE FOLDER STEP his card asks about, on both roads that raise it: a gate's judge (This computer off), and the wall's refusal (refused)."
    verb = 'write' if write else 'read'
    return pp.act(kind, _said(folder, names, verb), tool=verb, where=folder, folder=folder)


# A CALL THE WALL'S OWN OPERATING SYSTEM REFUSED AT A PATH (the owner, 2026-12-06: "if it needs something it asks for permission once then it
# should be fine"): the path read off each runtime's own error format - .NET's "Access to the path '...' is denied", Python's "[Errno 13]
# Permission denied: '...'", node's "EPERM|EACCES: ..., <syscall> '...'", a POSIX tool's "<tool>: <path>: Permission denied" - never words judged
WALL_REFUSED = re.compile(r"Access to the path '([^']+)' is denied|\[Errno 13\] Permission denied: '([^']+)'"
                          r"|(?<![A-Za-z])E(?:PERM|ACCES): [^,'\n]*, \w+ '([^']+)'|^[\w.-]+: ((?:/|[A-Za-z]:[\\/])[^:\n]+): Permission denied", re.M)
def wall_refused(out) -> str:
    "The path a walled call met the operating system's refusal at, read off what came of it (any shape: text, a dict, a list) - '' for any other."
    def texts(x):
        if isinstance(x, str): yield x
        elif isinstance(x, dict): yield from (t for v in x.values() for t in texts(v))
        elif isinstance(x, (list, tuple)): yield from (t for v in x for t in texts(v))
    return next((next(g for g in m.groups() if g) for t in texts(out) if (m := WALL_REFUSED.search(t))), '')


def refused(store, tid, sid, out, write: bool = False, waits: bool = False, cmd: str = '', cwd: str = '') -> dict:
    """WHAT CAME OF A WALLED AGENT'S CALL, ON EVERY ROAD (an ACP update, a hook's PostToolUse, an API agent's run_command): where the operating
    system refused it at a folder of his, that folder's card - raised as a gate raises one (shellgate.check), his yes opening it to every agent
    (sandboxsetup.let_in) - or the fact, where the wall keeps that place from every agent. -> a gate's answer: {} nothing to hold (no refusal in
    it, or a folder he already let in, opened again in case its ACE went), else the card's or the fact's (gate.reason). `waits`: the call
    holds for his press (presswait). `cmd`, `cwd`: the line that was refused and the folder its shell was in - a refusal that names only a
    leaf (.NET's "Access to the path 'market' is denied") is the path of that line that ends in it, read or written as the line does; else
    what is there by that name in its shell's folder; else no folder is known, and none is named."""
    from . import sandbox, sandboxsetup, shellgate
    if store is None or not str(tid or '').isdigit() or not sandbox.on() or not (said := wall_refused(out)): return {}
    from . import gate
    if gate.theirs(store, tid): return {}             # ...a stranger's task opens no folder of his to the agents: no card whose yes would (gate._floor)
    if not os.path.isabs(p := os.path.expanduser(said)):
        ws, tail = [], os.sep + os.path.normcase(os.path.normpath(p))
        rs = command_paths(cmd, cwd, env_for(store, tid, cwd), writes=ws) if cmd else []
        named = [x for x in ws + rs if x]                 # ...what it writes first: a path kept in a variable is read where it is set, too
        hit = next((x for x in named if os.path.normcase(os.path.normpath(x)).endswith(tail)), None)
        # ...a write as the line writes it - one of its writes nobody could place (None) may be this one: asked once, as a write
        p, write = hit or at(p, cwd), write or any(hit is w for w in ws) or None in ws
        if not p or not (hit or os.path.lexists(p)): return {}
    p = resolved(p)
    folder, name = (p, '') if os.path.isdir(p) else (os.path.dirname(p), os.path.basename(p))
    if (why := sandboxsetup.walled_off(folder)): return shellgate._deny(why)
    kept = next((w for f, w in sandboxsetup.folders(store).items() if _in(_n(folder), _n(f))), '')
    if kept == 'write' or kept and not write: sandboxsetup._open(folder, kept == 'write'); return {}
    return shellgate.check(store, int(tid), sid, '', reads=[ask(folder, [name] if name else [], write, 'outside_wall')], waits=waits)


def skills_folder():
    from .skills import folder
    return folder()


def settings(what: str, path: str = '') -> dict:
    "One held step that changes what a later session or git command runs (presspolicy 'dangerous_system'): `path` the file his yes lets it write."
    return pp.act('dangerous_system', what, tool='write', where=path, folder=path)


def _cut(p: str) -> str:
    "A glob's path up to the folder it lists - the part that names a real place."
    return re.split(r'[\\/](?=[^\\/]*' + _WILD.pattern + ')', str(p), maxsplit=1)[0]


def _reaches(pat: str, root: str) -> bool:
    """Can glob `pat` (normalised) match `root` or reach inside it? Matched name by name as a shell does: `*` takes no leading dot, so
    `~/*` is not `~/.ssh`, while `~/.s*` is."""
    import fnmatch
    ps, rs = pat.split(os.sep), root.split(os.sep)
    return len(ps) > 1 and all(fnmatch.fnmatchcase(r, q) and (q == r or not r.startswith('.') or q.startswith('.')) for r, q in zip(rs, ps))


def _said(folder: str, names: list, verb: str = 'read') -> str:
    fs, place = [n for n in dict.fromkeys(names) if n], os.path.basename(folder.rstrip('\\/')) or folder
    return f"{verb} {', '.join(fs[:3])}{' and more' if len(fs) > 3 else ''} in {place}" if fs else f'{verb} the folder {place}' if verb != 'write' else f'{verb} in the folder {place}'


_PRINTS = {'=', 'echo', 'printf', 'write-output', 'write-host'}      # ...programs that show their words and open none


def _pathish(t: str) -> bool:
    """Drive-rooted, Git Bash's /c/, ~ or ~user, a variable with a path after it, a rooted POSIX path - or a relative one that climbs out
    with `..`. A bare variable is judged by its value (_filled)."""
    if re.match(r'^[A-Za-z]:[\\/]|^~[\w.-]*(?=[\\/]|$)|^[$%].*[\\/]', t) or '..' in re.split(r'[\\/]', t): return True
    return t.startswith('/') and (bool(re.match(r'^/[A-Za-z](?=/|$)', t)) if os.name == 'nt' else True)      # ...`/` itself, the root of all


def _filled(t: str, cwd: str, env: dict) -> bool:
    """Is a word the shell fills in a path? Walk 21: `grep -rl token $HOME` ran unasked, its bare variable read as no path at all. Judged by
    the value it will have - `$HOME`, `%USERPROFILE%`, `$env:HOMEDRIVE$env:HOMEPATH` - and one only a run can give, or an environment's
    variable that is not set, is unknown: held. A bare `$f` that is no environment's is a loop's word, not a place."""
    if _RUNS.match(t): return True
    if not _VAR.search(t): return False
    if (e := sp.expand(t, env)) is None: return bool(re.search(r'\$\{?env:|%\w+%', t, re.I))
    return _pathish(e) or os.path.isabs(e)


# A `$(...)` THAT ONLY PRINTS ITS OWN WORDS IS THOSE WORDS (walk 24, 2026-11-25: a commit message handed over as `-m "$(cat <<'EOF' ...)"` - how
# Claude Code writes every commit - and a pull request's body the same way were held as "read files at a path it builds from a variable"): the
# shell's own grammar, read before the line is cut - echo's words, printf's one literal (or what its bare %s prints), a quoted heredoc fed to cat. Put
# in its place, each word is judged as any other word of the line: `cat "$(echo ~/.ssh/x)"` reads that path, and a message reads none. One
# that runs anything else, pipes or reads a file is a value only a run can give, as before (_RUNS)
_SUBST = re.compile(r'(")?\$\(([^()`|;&>]*)\)(?(1)")')
def _printed(m) -> str:
    w = words(m[2])
    tool, args = (w[0].lower() if w else ''), w[1:]
    # ...a heredoc under a QUOTED mark: its body is text as written - under a bare one the shell runs the `$(...)` in it, which no one read here
    if tool == 'cat' and len(args) >= 2 and args[0] in ('<<', '<<-') and len(set(args[1:])) == 1 and re.search(r'<<-?\s*[\'"]', m[2]): said = ''
    elif '<' in m[2]: return m[0]
    # ...AND WHERE THE SHELL IS, OR A FILE IT MAKES IN THE TEMP FOLDER, IS A PLACE THE LINE NAMES (the side-by-side, 2026-12-10: an edit of the task's
    # own file through a temp file - `t=$(mktemp) && sed ... > "$t" && mv "$t" f` - and one written at "$(pwd)/f" were held as "write files at a
    # path it builds from a variable", where the bare CLI just made the edit): `pwd` / Get-Location is $PWD, kept as the line moves (command_paths);
    # a bare `mktemp` is a new file in the temp folder. One the line itself redefines is a value only a run can give
    elif tool in ('pwd', 'get-location', 'mktemp') and not re.search(rf'(?:\b{tool}\s*\(\)|\b(?:function|alias)\s+{tool}\b)', m.string):
        if tool != 'mktemp' and not args: return '$PWD'
        if tool == 'mktemp' and all(x in ('-d', '-q', '-u', '--directory', '--quiet', '--dry-run') for x in args): said = os.path.join(tempfile.gettempdir(), 'tmp.made')
        else: return m[0]
    # ...and words the program DECODES are not the words written (red team round 5: `cat "$(printf '\056\056/\056\056/config\056toml')"` named no
    # path here and the owner's token to the shell): a backslash escape is a value only a run can give - but for printf's own closing `\n`
    elif '\\' in m[2].replace('%s\\n', '%s', 1): return m[0]
    elif tool == 'echo': said = ' '.join(x for x in args if not re.fullmatch(r'-[neE]+', x))
    elif tool == 'printf' and len(args) == 1 and '%' not in args[0].replace('%%', ''): said = args[0]
    elif tool == 'printf' and len(args) > 1 and args[0].replace('\\\\', '\\') in ('%s', '%s\\n'): said = ' '.join(args[1:])      # ...words doubles a `\` on Windows
    else: return m[0]
    return '"' + said.replace('"', '\\"') + '"' if m[1] else said
# ...AND `$'...'` IS THE SHELL'S OWN DECODING, done before any program runs: read as the words it will be (`cat $'\x2e\x2e/x'` is `cat ../x`),
# so a tab handed to sort or a message's line breaks stay plain words. One whose words cannot be written back as one quoted word is UNREAD
_ESC = re.compile(r'\\(?:(0?[0-7]{1,3})|x([0-9A-Fa-f]{1,2})|u([0-9A-Fa-f]{1,4})|U([0-9A-Fa-f]{1,6})|c(.)|(.))', re.S)
_ESC1 = dict(zip('abeEfnrtv\\\'"?', '\a\b\x1b\x1b\f\n\r\t\v\\\'"?'))
def _ansi(cmd: str) -> str:
    def said(m): return (chr(int(m[1], 8) & 255) if m[1] else chr(min(int(m[2] or m[3] or m[4], 16), 0x10ffff)) if m[2] or m[3] or m[4]
                         else chr(ord(m[5].upper()) ^ 64) if m[5] else _ESC1.get(m[6], m[0]))
    out, q, i = [], '', 0
    while i < len(cmd):
        c = cmd[i]
        if not q and cmd.startswith("$'", i):
            j = i + 2
            while j < len(cmd) and cmd[j] != "'": j += 2 if cmd[j] == '\\' else 1
            t = _ESC.sub(said, cmd[i + 2:j])
            out.append(f"'{t}'" if not re.search(r"['\\]", t) else f'"{t}"' if not re.search(r'["\\$`]', t) else UNREAD); i = j + 1; continue
        if c == '\\' and q != "'" and i + 1 < len(cmd): out.append(cmd[i:i + 2]); i += 2; continue
        if q: q = '' if c == q else q
        elif c in '"\'': q = c
        out.append(c); i += 1
    return ''.join(out)


def _literal(cmd: str) -> str:
    "The line with each `$'...'` as its words (_ansi) and each `$(...)` that only prints its own words replaced by them (_printed) - innermost first."
    cmd = _ansi(cmd)
    for _ in range(8):
        if (new := _SUBST.sub(_printed, cmd)) == cmd: break
        cmd = new
    return cmd


# A VARIABLE THE LINE ITSELF SET, HOWEVER THE SHELL SPELLS READING IT: `${!b}` is the variable `b` names, `${a[0]}` and `${a[@]}` items of a
# list, `${a:-x}` the value it has - and a word that reads a list is each word it may be. A cut or a swap (`${f%.txt}`) is left as written
_ARRAY = re.compile(r'(?<![\w$.\-/])([A-Za-z_]\w*)=\(([^()]*)\)')
_FORM = re.compile(r'\$\{(!?)([A-Za-z_]\w*)((?:\[[^\]}]*\])?)([^}]*)\}')
_MULTI = re.compile(r'\$(?:\{([A-Za-z_]\w*)(?:\[\])?\}|([A-Za-z_]\w*))')
def _forms(x: str, env: dict, deep: int = 0) -> list:
    def one(m):
        n = m[2].lower()
        if n not in env and n + '[]' not in env: return m[0]
        if m[1]: return env.get(str(env.get(n)).lower(), UNREAD) if not (m[3] or m[4]) else UNREAD
        if m[4] and not re.match(r':?[-=]', m[4]): return m[0]
        return '${' + n + ('[]' if m[3] and n + '[]' in env else '') + '}'
    x = _FORM.sub(one, x)
    m = next((m for m in _MULTI.finditer(x) if (m[1] or m[2]).lower() + '[]' in env), None)
    if not m or deep > 2: return [x]
    its = env[(m[1] or m[2]).lower() + '[]'].split('\0')
    return [y for it in its[:12] + [UNREAD] * (len(its) > 12) for y in _forms(x[:m.start()] + it + x[m.end():], env, deep + 1)]


# WHAT A LINE WRITES, BY ITS GRAMMAR (red team F2): a redirect's target, and the file a writing program is named on - its destination for a copy
# or a move. Judged as writes (judge, write=True), never as reads: a program's own folder is free to read and never free to write
_REDIRECT = re.compile(r'^\d?>>?&?$|^&>$')
_WRITERS = {'tee', 'out-file', 'set-content', 'add-content', 'new-item', 'ni', 'sc', 'ac', 'touch', 'mkdir', 'md', 'truncate', 'clear-content', 'clc'}
_WHOLE = {'tee', 'tee-object', 'out-file', 'set-content', 'sc', 'truncate', 'clear-content', 'clc'}      # ...the ones that write a file whole
_COPIES = {'cp', 'mv', 'copy', 'move', 'copy-item', 'move-item', 'cpi', 'mi', 'xcopy', 'robocopy', 'rsync', 'install', 'ln'}
def command_paths(cmd: str, cwd: str = '', env: dict = None, made: list = None, writes: list = None, unread: list = None) -> list:
    """Every path a shell line names as an argument, through `cd`, `bash -c "..."` and `--opt=value` - None for one built from a variable
    it cannot read. The program itself, options, URLs and switches (`/s`) are not paths. `made` gets the files the line writes rather than
    reads: a browser screenshot's picture (walk 16: the agent's own screenshot in Temp stood as a card asking to read it). `writes`, where
    given, gets the paths it writes (_REDIRECT, _WRITERS, _COPIES) instead of the list it returns. `unread`, where given, gets each word a
    None stands for, as the line wrote it - what its card names."""
    from .browsergate import _head, _verb, types
    from .shellgate import _OWN, shell_text, unwrap
    # ...a line that is a shell started on a script (Codex's every call) is read as that script, whole: cut at the `;` inside its quotes first,
    # `$outDir = "<its outputs folder>"; New-Item $outDir` lost its assignment and the task's own folder was held as a variable it could not
    # read (the HIPAA walk, 2026-11-21)
    if (inner := unwrap(cmd))[0]: return command_paths(inner[1], cwd, env, made, writes, unread)
    out, here, env, reads, uses = [], cwd, dict(env or {}), False, False
    if not env.get('pwd'): env['pwd'] = cwd or UNREAD                  # ...the shell's own folder - never this server's, where none is known
    line = _literal(shell_text(str(cmd or '')))                        # ...a heredoc's or a here-string's body is data, never a path read
    qs = sp.quoted(line)
    line = _ARRAY.sub(lambda m: m[0] if any(a < m.start() < b for a, b in qs) else f'{m[1]}[]={m[2]} ;', line)
    for seg in sp.split(line):
        # ...a path kept in a variable is read where the variable is (`$p='C:/x.csv'; Get-Content $p` - the real-CLI walk, 2026-11-16)
        # ...AND KEPT AS WHAT IT IS BY THEN (red team round 5: `a=.ssh/id_ed25519; b=$a; cd ~; cat "$b"` - each hop was filled in once, so a
        # second hop was a word that named nothing): a value is filled in where it is set, a list's items (`a=(x y)`, `for f in x y`) are
        # each the word it may be, and `export`, `declare` and their kin set one as a bare `a=` does
        if (m := re.match(r'^\s*(?:(?:export|declare|local|readonly|typeset)\s+(?:-\w+\s+)*)?\$?([A-Za-z_]\w*)(\[\])?\s*=\s*([^=].*)$', seg)):
            v, n = m[3].strip() if m[2] else m[3].strip().strip('"\''), m[1].lower()
            if m[2]: env[n + '[]'] = '\0'.join(words(v))
            else: env[n] = v if (e := sp.expand(v, env)) is None else e; env.pop(n + '[]', None)
            seg = f'= {v}'
        elif (m := re.match(r'^\s*for\s+([A-Za-z_]\w*)\s+in\s+(.*)$', seg)): env[m[1].lower() + '[]'] = '\0'.join(words(m[2]))
        # ...a PowerShell array's items are its words, never one name with a comma on it (`@("$env:USERPROFILE\Desktop", ...)` held "Read \", in
        # Desktop"), and a segment that opens on a value is an expression - its first word a path like the rest, not a program
        w = [x for x in (y.rstrip(',') for y in words(seg)) if x]
        if seg.lstrip()[:1] in ('"', "'", '$', '@', '[') and w and not re.match(r'^\$?[A-Za-z_]\w*\s*=', seg.lstrip()): w = ['', *w]
        while w and (re.match(r'^[A-Za-z_]\w*=', w[0]) or w[0].lower() in ('&', 'sudo', 'time', 'nohup', 'command', 'exec', 'call', 'then', 'do', 'if', 'else')): w = w[1:]
        if not w: continue
        tool = sp.name(w[0])
        # ...a line handed to another shell, or to the shell to run again (`eval "cat <path>"`, PowerShell's iex), is that line (shellparse.inner)
        if tool in sp.SHELLS or tool in ('eval', 'iex', 'invoke-expression'):
            for l, _ in sp.inner(w): out += command_paths(l, here, env, made, writes, unread)
            continue
        cd, named = tool in ('cd', 'chdir', 'set-location', 'sl', 'pushd'), len(out)
        lists = _lists(tool, w)
        reads = reads or not (lists or tool in _NAMES)
        use = not _only_reads(tool, w); uses = uses or use
        shot = (a := _head(w)) is not None and next((x.lower() for x in a if not x.startswith('-')), '') == 'screenshot'
        if a is not None and types(a): continue                 # ...words typed into a page's box are text, never a path (browsergate.types)
        # ...and the script a page is handed to run (agent-browser's eval, by its grammar) is text the same way: a `$(...)` that builds it names
        # no file of its own (walk 24: a look at what the post box held, its script piped through base64, was held as a read at a path built
        # from a variable, and stayed pending for good). What that `$(...)` itself runs is read as the commands it is, as ever
        script = a is not None and _verb(a)[0] == 'eval'
        if tool == 'join-path': w = [w[0], os.sep.join(x for x in w[1:] if not x.startswith('-'))]     # ...the one path it builds
        # ...a `$(...)` that is a word of its own, never one inside a string's text (`"rows: $((Import-Csv $p).Count)"`)
        sub = bool(re.search(r'(?:^|\s)' + '"' * (seg.count('"') % 2) + r'\$\s*$', seg))
        code = re.sub(r'[\d.]+$', '', tool) in ('python', 'py', 'node', 'ruby', 'perl', 'deno') and any(x in ('-c', '-e') for x in w[1:3])
        # ...an inline script's text is read word by word for the paths in it: its words are mostly data, so one is a path only where one is
        # there (below) - `open('~/.ssh/id_rsa')` in it is read as ever
        # ...and a variable it reads by name (`os.environ['TASKUARY_HOME'] + '/config.toml'`, process.env.HOME) is that variable's path, joined to
        # the text after it (red team #2, T3): the script names the file as surely as `cat $TASKUARY_HOME/config.toml` does
        if code: w = [w[0], *(t for x in w[1:] for t in re.split(r"[\s'\"(),;=+]+", _joined(x)) if t and t not in ('-c', '-e'))]
        else: w = [w[0], *(y for x in w[1:] for y in _forms(x, env))]
        dest = max((i for i, x in enumerate(w) if i and not x.startswith('-')), default=0) if tool in _COPIES else 0
        ran = not w[0] and len(w) > 1 and bool(v := _VAR.fullmatch(w[1])) and (env.get((v[1] or v[2]).lower()) in (None, '$', UNREAD))
        appends = any(x.lower() in ('-a', '--append', '-append') for x in w[1:])
        for i, x in enumerate(w[1:], 1):
            to = bool(_REDIRECT.match(w[i - 1])) or i == dest or tool in _WRITERS or tool == 'dd' and x.lower().startswith('of=')
            whole = re.fullmatch(r'\d?>\|?|&>', w[i - 1]) or (i == dest and tool not in ('robocopy', 'rsync', 'ln')) or tool in _WHOLE and not appends or tool == 'dd'
            x = re.sub(r'^\d?[<>]+&?', '', x)
            # ...an option's value is read as its own word, and so is a `name=value` operand's (`dd if=<home>/config.toml`, red team #3)
            if x.startswith('-') or re.match(r'^[A-Za-z_][\w.-]*=', x): x = x.split('=', 1)[1] if '=' in x else ''
            if x == '$' and (script or not sub): continue
            # ...AND A PROGRAM FOUND AS THE LINE RUNS IS THE PROGRAM, NEVER A FILE IT READS (walk 25, 2026-11-26: `F=$(python -c "...get_ffmpeg_exe()");
            # "$F" -y -i "$O/clip.webm" "$O/clip.mp4"`, every file in the task's own folder, was held as "read files at a path it builds
            # from a variable ... outside this task's own folders"): a variable a command's output filled, standing first with words after it,
            # is run with them - each of those is read as ever. Alone on its segment (`$p | Get-Content`) it is a value handed on: held
            if i == 1 and not w[0] and len(w) > 2 and (v := _VAR.fullmatch(x)) and _RUNS.match(env.get((v[1] or v[2]).lower()) or ''): continue
            raw = x
            if (v := _VAR.fullmatch(x)) and (v[1] or v[2]).lower() in env: x = env[(v[1] or v[2]).lower()]
            # ...after a `cd` away, a plain name that is there is read there (`cd ~ && cat .ssh/x`)
            # ...a PLAIN name: a rooted word is no name in `here` (his coding task, 2026-11-30: a script's escaped quote left a lone `\` after a
            # `cd` into his repo, joined to it as the drive's root - and the read was walled as Taskuary's own data, which sits under that root)
            near = here != cwd and here and x and not re.match(r'^-|^[\\/]|^[A-Za-z]:', x) and os.path.exists(os.path.join(here, x))
            # ...and a plain name that is a link somewhere else is read where it leads (`ln -s ../../.taskuary/config.toml c; cat c`)
            near = near or bool(x) and not x.startswith('-') and _linked(at(x, here or cwd) or '')
            # ...a file:// address is the file it names (`curl file://$TASKUARY_HOME/config.toml`)
            if re.match(r'^file:', x, re.I): x = re.sub(r'^/(?=[A-Za-z]:)', '', unquote(re.sub(r'^file:(//(localhost)?)?', '', x, flags=re.I)))
            # ...a rooted path is the place it comes to: `/dev/../<home>/config.toml` is no device (red team round 5)
            if x.startswith('/') and '..' in x.split('/'): x = posixpath.normpath(x)
            # ...and Taskuary's own address as a session is handed it ($TASKUARY_URL/api/...) is a web address, never a file: a read-only curl
            # of its own API was held as "a path it builds from a variable", a card each time the agent looked (the roads audit, 2026-11-19)
            if not x or '://' in x or _OWN.match(x) or re.match(r'^/\w$', x) or re.match(r'^(/dev/|\d$)', x) or not (near or _pathish(x) or tool not in _PRINTS and _filled(x, here, env)): continue
            e = sp.expand(x, env)
            if e is not None: e = at(re.sub(r'^/([A-Za-z])(?=/|$)', r'\1:', e) if os.name == 'nt' else e, here)
            # ...and a relative one with no folder to read it in is as unknown as a variable nobody can read (at): a write there waits
            if e is None:
                if not code:                         # ...in a script's text a name it does not know is mostly not a path at all
                    (writes if to and writes is not None else out).append(BLIND if use and not (to and writes is not None) else None)
                    if unread is not None: unread.append('$(...)' if raw == '$' else raw)
                continue
            # ...a rooted token whose first folder does not exist is a pattern or an API path, not a file (`grep /api/ x`). A glob stays
            # whole: judge reads the folder it lists, and whether it can reach a sign-in place
            parts = Path(_cut(e)).parts
            if len(parts) > 1 and not os.path.exists(os.path.join(parts[0], parts[1])): continue
            # ...and in an inline script's text (`python -c "..."`) a word is a path only where one is there: its words are mostly data (the HIPAA
            # walk, 2026-11-22: "~\$5.46", a price a PDF's script drew, held as a read in his home folder)
            if code and not _WILD.search(e) and not os.path.lexists(e): continue
            if cd: here = env['pwd'] = _cut(e); break         # ...and $PWD is where the line is by now, never where it began
            if shot and made is not None: made.append(e)
            elif to and writes is not None: writes.append(Ran(e) if ran else Whole(e) if whole else e)
            else: out.append(Ran(e) if ran else Listed(e) if lists else Used(e) if use else e)
        else:
            if cd and len(w) == 1: here = env['pwd'] = os.path.expanduser('~')          # a bare `cd` goes home
        # ...a step that names no path reads where the line has moved to: `cd ~/Documents && ls`
        # ...and one that may write there (`cd <his folder> && make`, `&& echo x > new.csv` - a plain name's write is on no list) is in that folder
        wrote_ = use or any((m := re.match(r'(?:\d|&)?>>?(.*)$', x)) and not (m[1] or ''.join(w[i + 1:i + 2])).startswith(('&', '/', '~', '$')) for i, x in enumerate(w))
        if not cd and here != cwd and (len(out) == named or wrote_): out.append(Listed(here) if lists and not wrote_ else Used(here) if wrote_ else here)
    # ...names piped on to a reader (`| xargs cat`) are read, and on to a program that may write (`| xargs rm`) are its to use
    return [Used(o) if uses and isinstance(o, Listed) else str(o) if reads and isinstance(o, Listed) else o for o in out]


def tool_paths(inp: dict, locations=None, cwd: str = '') -> list:
    "The paths a file tool reads: its own path argument, else the folder it runs in; an ACP call's locations too."
    inp = inp if isinstance(inp, dict) else {}
    ps = [str(inp[k]) for k in _KEYS if isinstance(inp.get(k), str) and inp[k].strip() and (k != 'pattern' or _pathish(inp[k]))]
    ps += [str(l.get('path') if isinstance(l, dict) else l) for l in locations or [] if (l.get('path') if isinstance(l, dict) else l)]
    return [at(p, cwd) for p in ps]         # ...None (judge: unknown) for a relative one whose session's folder is not known


def env_for(store, tid, cwd: str = '') -> dict:
    "The variables a session of this task has that the server may not: its outputs folder, the folder it is in, and Taskuary's home."
    from . import config, outputs
    return {'taskuary_outputs': str(outputs.folder(int(tid))) if str(tid or '').isdigit() else '', 'pwd': cwd, 'taskuary_home': str(config.home())}


def _joined(code: str) -> str:
    "A script's text with each variable it reads by name as `${NAME}/`, and the string joined on after it (`+ '/x'`, `, 'x'`, `/ 'x'`) one path."
    return re.sub(r'''(\}/|~)["']?\)?\s*[+/,]\s*[fbru]?["']''', r'\1/', _ENV_REF.sub(r'${\1}/', code))


def _linked(p: str) -> bool:
    "Is `p` (there now) reached through a link - its real path not the one written?"
    try: return os.path.lexists(p) and os.path.normcase(os.path.realpath(p)) != os.path.normcase(os.path.abspath(p))
    except (OSError, ValueError): return False


def of_command(store, tid, cmd: str, cwd: str = '', every: bool = False) -> tuple:
    "(held, never) for a shell line."
    from . import floor
    made, ws, un = [], [], []
    ps = command_paths(cmd, cwd, env_for(store, tid, cwd), made, ws, un)
    wrote(tid, made)                                  # ...the picture it takes is its own work, read back without asking (wrote)
    (held, never), (wheld, wnever) = judge(store, tid, ps, cwd, unread=un, every=every), judge(store, tid, ws, cwd, write=True, every=every)
    # ...and a line that writes one of them, or sets git's own config that runs a program - the floor's reading of a shell line (T2)
    conf = [settings(why.removeprefix('it ')) for why in [floor._write_hit(str(cmd or ''), cwd)] if why]
    return held + wheld + conf, never or wnever
