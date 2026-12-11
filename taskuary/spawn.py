"""Child processes that do not open a console window.

Taskuary ships as a WINDOWED app - `taskuary.spec` builds Taskuary.exe with `console=False`, and
the desktop launcher is a pywebview window. On Windows a process with no console of its own gives
every child it starts a BRAND NEW one: a black window that pops up, flashes, and sometimes stays.
Nothing was wrong with the work being done; it was `git status`, a PowerShell report, a headless
agent run, each politely allocating a terminal nobody asked for. ("It keeps on opening terminal
windows which doesn't happen on this machine" - the owner, 2026-09-02, on a machine running the
exe. The machine where it never happened launches from a terminal, whose console the children
quietly inherit, which is exactly why this went unnoticed for so long.)

CREATE_NO_WINDOW says "run, but allocate no console". It is Windows-only and a no-op elsewhere.

What must NOT come through here: the interactive pty sessions. ConPTY (pywinpty) manages its own
hidden console and the flag has no business there - and the WhatsApp bridge, which already asks
for DETACHED_PROCESS, a stronger statement of the same intent. Those take `bare` / `guard`: all of
the below about the one-file exe, without the console flag.

NOTHING WE START MAY HOLD THE EXE'S UNPACK FOLDER. Taskuary.exe is a PyInstaller one-file build: it
unpacks into %TEMP%\\_MEIxxxx, and when it exits its bootloader deletes that folder - and when it
cannot, because a child still has something in it, it retries for fifteen seconds and then puts up
"Failed to remove temporary directory" in a dialog (owners met it after pressing Update, 2026-10-22).
A child holds the folder three ways, and `guard` + `clean_dll_dir` close all three:
  - its working directory is inside it (a cwd taken from a path under the package);
  - it LOADED A DLL from it: the bootloader points the process's DLL directory at the folder
    (SetDllDirectory), every child inherits that, and it is searched BEFORE System32 - so a
    long-lived child built on the MSVC runtime (a Rust daemon, say) maps the bundled VCRUNTIME140.dll
    and keeps it mapped. PyInstaller's own advice is to clear it for children;
  - it IS Taskuary.exe, started with our environment: PyInstaller >= 6.9 reads that as "a worker of
    my parent" and runs out of the parent's folder (the trap update.py's helper fell into, 2026-09-24).
And no child inherits our handles (close_fds): a child keeping one of our open files keeps it open.
"""
import functools, os, re, subprocess, sys, threading
from contextlib import contextmanager

# defined on Windows Python 3.7+; the literal keeps this importable (and testable) anywhere
CREATE_NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000)
WINDOWS = os.name == 'nt'


def meipass() -> str:
    """The one-file exe's unpack folder, or '' when this is not a frozen build."""
    m = getattr(sys, '_MEIPASS', None) if getattr(sys, 'frozen', False) else None
    return os.path.realpath(m) if m else ''


def onedir() -> bool:
    """The installed build (TaskuarySetup.exe, taskuary.spec's one-folder mode): its bundle is the _internal folder beside
    Taskuary.exe, never unpacked to %TEMP% - so there is no bootloader parent and no unpack folder to sweep."""
    m = meipass()
    return bool(m) and os.path.normcase(os.path.dirname(m)) == os.path.normcase(os.path.dirname(os.path.realpath(sys.executable)))


def inside(path, root) -> bool:
    if not (path and root): return False
    a,b = os.path.normcase(os.path.realpath(path)),os.path.normcase(os.path.realpath(root))
    try: return os.path.commonpath([a, b]) == b
    except ValueError: return False             # another drive


# ...GIT AS HIM IN A CHECKOUT THE WALLED AGENT MADE (his live task, 2026-12-07: the agent's fix branch was in a checkout it cloned - owned by
# the wall's user - so git, run as him, refused it as "dubious ownership"; Taskuary read no checkout there, took his own on main instead, and
# both presses failed "the checkout is on 'main'"). The agent reads and writes everything of his already (sandbox's first lines), so its
# checkout is no less his than his own: the folder Taskuary points git at is named safe, that one alone - its top, found on disk
def git_top(cwd) -> str:
    "The top folder of the git checkout `cwd` is in, as git writes paths - '' where none is."
    d = os.path.realpath(str(cwd or ''))
    while d and not os.path.exists(os.path.join(d, '.git')):
        if (up := os.path.dirname(d)) == d: return ''
        d = up
    return d.replace('\\', '/') if d else ''

def git(cwd) -> list:
    "The argv a git of Taskuary's in `cwd` starts with: that checkout's own top named safe (git_top), no hook, no fsmonitor - alone, only to read its config (own_config); any other git goes by git_run."
    t = git_top(cwd) if cwd else ''
    return ['git', *(['-c', f'safe.directory={t}'] if t else []), '-c', f'core.hooksPath={nohooks()}', '-c', 'core.fsmonitor=false', '-C', str(cwd or os.getcwd())]


# ...AND NOTHING OF THE CHECKOUT'S OWN RUNS IN IT (the parity security review, 2026-12-11): the agent writes the checkout Taskuary's git runs in
# as him - a hook, a filter, a merge or diff driver, an fsmonitor, any key of .git/config that names a program - and a status, a diff or a
# merge of his ran it. So no system config, a global one Taskuary writes (git_global), no hook, and every key the repo's own config sets past
# KEEPS (what a plain clone writes) set empty for that run: a filter or driver it names is then none, and a key not yet invented alike, unnamed.
# diff, log and show also take no external diff and no textconv, which an empty one would leave failing
KEEPS = re.compile(r'remote\..+\.(url|fetch|pushurl)|branch\..+\.(remote|merge)|user\..+|init\..+'
                   r'|core\.(repositoryformatversion|bare|filemode|logallrefupdates|ignorecase|autocrlf|symlinks|precomposeunicode)', re.I)
_INCLUDE = re.compile(r'include(if\..*)?\.path', re.I)     # ...a directive, not a value: what it includes is listed and judged itself
_NO_DRIVER = {'diff': ('--no-ext-diff', '--no-textconv'), 'log': ('--no-ext-diff', '--no-textconv'), 'show': ('--no-ext-diff', '--no-textconv')}


def nohooks() -> str:
    "An empty folder in Taskuary's home - the hooks every git of Taskuary's runs with (the agent cannot write there)."
    from . import config
    (d := config.home() / 'nohooks').mkdir(parents=True, exist_ok=True)
    return str(d)


def _his_name() -> tuple:
    "((key, value), ...) of user.name / user.email as his own global git config says them - plain values, nothing else of it."
    from pathlib import Path
    fs = [os.environ.get('GIT_CONFIG_GLOBAL') or '', str(Path.home() / '.gitconfig'), str(Path.home() / '.config' / 'git' / 'config')]
    return _name_at(tuple((f, os.stat(f).st_mtime_ns if f and os.path.isfile(f) else 0) for f in fs))

@functools.lru_cache(maxsize=4)
def _name_at(_stamp) -> tuple:
    from . import config
    try: r = run(['git', 'config', '--global', '-z', '--get-regexp', r'^user\.(name|email)$'], capture_output=True, text=True, timeout=10,
                 cwd=str(config.home()), stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError): return ()
    return tuple(tuple(kv.split('\n', 1)) for kv in (r.stdout or '').split('\0') if '\n' in kv)


def git_global(safe=()) -> str:
    "The global git config every git of Taskuary's runs with, written here: his name and email as plain values, and the folders `safe` names safe."
    import hashlib
    from . import config
    q = lambda s: '"' + str(s).replace('\\', '\\\\').replace('"', '\\"').replace('\n', ' ') + '"'
    text = ''.join(f'[user]\n\t{k[5:]} = {q(v)}\n' for k, v in _his_name()) + ''.join(f'[safe]\n\tdirectory = {q(str(s).replace(chr(92), "/"))}\n' for s in safe)
    (g := config.home() / 'git' / f'global-{hashlib.sha1(text.encode()).hexdigest()[:12]}.gitconfig').parent.mkdir(parents=True, exist_ok=True)
    if not g.exists(): g.write_text(text, encoding='utf-8')
    return str(g)


def git_env(env=None, safe=()) -> dict:
    "`env` (else ours, no GIT_* carried in) with no system git config and Taskuary's global one (git_global) - one already of Taskuary's is kept."
    from . import config
    e = dict(env) if env is not None else {k: v for k, v in os.environ.items() if not k.upper().startswith('GIT_')}
    if safe or not inside(e.get('GIT_CONFIG_GLOBAL') or '', str(config.home() / 'git')): e['GIT_CONFIG_GLOBAL'] = git_global(safe)
    return {**e, 'GIT_CONFIG_NOSYSTEM': '1'}


def own_config(cwd, env=None) -> list | None:
    "[(key, value)] git's config sets in the repo at `cwd` itself (its local and worktree scopes, their includes too) - [] where it is no repo, None where git could not say."
    if not os.path.isdir(str(cwd or '')): return []
    try: r = run([*git(cwd), 'config', '--list', '--show-scope', '-z'], capture_output=True, text=True, timeout=10, env=git_env(env), stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError): return None
    if r.returncode: return None
    z = (r.stdout or '').split('\0')                                       # -z: scope NUL key LF value NUL - a value's own newline forges no row
    return [tuple(kv.split('\n', 1)) if '\n' in kv else (kv, '') for sc, kv in zip(z[::2], z[1::2]) if sc in ('local', 'worktree')]


def git_run(cwd, *args, env=None, **kw):
    """THE ONE ROAD EVERY GIT OF TASKUARY'S RUNS BY, in `cwd`, as him (subprocess.run's answer): nothing of the checkout's own runs (above).
    A checkout whose own config could not be read is not run in at all (OSError)."""
    e = git_env(env)
    if (own := own_config(cwd, e)) is None: raise OSError(f"{cwd}'s own git config could not be read - no git of Taskuary's runs there")
    kv = [(k, '') for k, _ in own if not (KEEPS.fullmatch(k) or _INCLUDE.fullmatch(k))]
    n = int(e.get('GIT_CONFIG_COUNT') or 0) if str(e.get('GIT_CONFIG_COUNT') or '0').isdigit() else 0
    e.update({'GIT_CONFIG_COUNT': str(n + len(kv)), **{f'GIT_CONFIG_{w}_{n + i}': x for i, (k, v) in enumerate(kv) for w, x in (('KEY', k), ('VALUE', v))}})
    a = [*args[:1], *_NO_DRIVER.get(args[0] if args else '', ()), *args[1:]]
    return run([*git(cwd), *a], env=e, **kw)


def cwd_for(cwd=None):
    """The folder a child starts in: as asked, unless that is inside the unpack folder - then the Taskuary home."""
    m = meipass()
    if not m or not inside(cwd or os.getcwd(), m): return cwd
    from . import config
    return str(config.home())


def env_for(env=None):
    """The child's environment with nothing tying it to our unpack folder: PyInstaller's markers gone,
    PYINSTALLER_RESET_ENVIRONMENT set (a Taskuary.exe started from here unpacks for itself), and no PATH
    entry inside the folder. On an ordinary install it comes back as given - None still means inherit."""
    m = meipass()
    if not m: return env
    e = {k: v for k, v in (os.environ if env is None else env).items() if not k.upper().startswith(('_PYI_', '_MEIPASS'))}
    e['PYINSTALLER_RESET_ENVIRONMENT'] = '1'
    for k in [k for k in e if k.upper() == 'PATH']: e[k] = os.pathsep.join(p for p in e[k].split(os.pathsep) if not inside(p, m))
    return e


def guard(**kw) -> dict:
    """What any child of the frozen exe starts with: a cwd and environment clear of the unpack folder, and none
    of our handles. On an ordinary install the arguments come back untouched."""
    if not meipass(): return kw
    return {**kw, 'cwd': cwd_for(kw.get('cwd')), 'env': env_for(kw.get('env')), 'close_fds': True}


_DLL = {'n': 0, 'added': None}
_DLL_LOCK = threading.Lock()
def _kernel32():
    import ctypes
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.SetDllDirectoryW.argtypes = [ctypes.c_wchar_p]
    return k


@contextmanager
def clean_dll_dir():
    """Start children on the default DLL search path, not the unpack folder (the module's note). Counted, so
    overlapping spawns on several threads clear it once and put it back once. While it is cleared this process
    still finds its own DLLs: the folder is also an AddDllDirectory entry, which Python's extension and ctypes
    loads search - and which, unlike SetDllDirectory, no child inherits."""
    m = meipass()
    if not (m and WINDOWS): yield; return
    k = _kernel32()
    with _DLL_LOCK:
        if _DLL['added'] is None:
            try: _DLL['added'] = os.add_dll_directory(m)
            except (OSError, AttributeError): _DLL['added'] = False
        _DLL['n'] += 1
        if _DLL['n'] == 1: k.SetDllDirectoryW(None)
    try: yield
    finally:
        with _DLL_LOCK:
            _DLL['n'] -= 1
            if not _DLL['n']: k.SetDllDirectoryW(m)


def flags(**kw) -> dict:
    """The caller's keyword arguments, plus the flag that keeps the console shut on Windows.
    An explicit creationflags is kept and OR-ed, never replaced."""
    if not WINDOWS: return kw
    return {**kw, 'creationflags': kw.get('creationflags', 0) | CREATE_NO_WINDOW}


# A PROGRAM BEING REPLACED UNDER US (walk 2, 2026-11-19): the claude CLI updated itself while two tasks started - for eight seconds its exe was
# a half-written file, Windows answered "[WinError 216] This version of %1 is not compatible...", and both starts failed for good. The image
# Windows cannot load (193, 216) or cannot open while it is being written (32) is tried again for a few seconds before it counts as a failure
SWAPPING, SWAP_WAIT = (32, 193, 216), 12.0
def _started(f, *args, **kw):
    import time
    end = time.monotonic() + SWAP_WAIT
    while True:
        try:
            with clean_dll_dir(): return f(*args, **kw)
        except OSError as e:
            if getattr(e, 'winerror', None) not in SWAPPING or time.monotonic() > end: raise
            time.sleep(1)


# AGENTS END WITH THE APP (the load test, 2026-11-24): an orderly Quit closes every session (terminal.shutdown_sessions), but a server that died any
# other way - a crash, Task Manager, a kill - left the agent CLIs and agent Chromes it started running on, and with a real AI they would spend
# tokens nobody sees. So every child started here is TIED to this process, and the tie is the operating system's, not a handler of ours:
#   - Windows: each child goes into one job object with KILL_ON_JOB_CLOSE whose only handle this process holds. However the process ends, the
#     kernel closes that handle and ends the job - the child and all it starts after (descendants inherit the job). BREAKAWAY_OK lets a child
#     that asks to (CREATE_BREAKAWAY_FROM_JOB) leave on purpose. The child is put in the job just after it starts: what it starts in its first
#     instant would be outside, and the next start's close_left is there for that.
#   - macOS and Linux: a child starts in a process group of its own, and one watchdog (`sh`, its own session) reads the groups from a pipe only
#     this process writes. At end of file - which the kernel delivers when this process ends, SIGKILL included - it ends every group listed.
#     Not PR_SET_PDEATHSIG: on Linux it fires when the starting THREAD ends, and children are started from request threads that end at once.
#     What it cannot reach: a descendant that started a session of its own (a daemon), or one left in a group whose leader was already reaped -
#     those this home's next start closes (close_left; browserview.close_orphans for the browsers).
# A child that must outlive us says so - `outlive=True`: the owner's own browser, the update helper, the relaunched app, the WhatsApp bridge.
_TIE_LOCK = threading.RLock()
_JOB = {'h': None, 'w': None}

def _new_job():
    "Windows: a new job that ends all in it when its last handle closes - this process holds the only one (0 where Windows refused one)."
    import ctypes, ctypes.wintypes as W
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    class BASIC(ctypes.Structure):
        _fields_ = [('pt', ctypes.c_int64), ('jt', ctypes.c_int64), ('flags', W.DWORD), ('minws', ctypes.c_size_t), ('maxws', ctypes.c_size_t),
                    ('n', W.DWORD), ('aff', ctypes.c_size_t), ('prio', W.DWORD), ('sched', W.DWORD)]
    class EXT(ctypes.Structure):
        _fields_ = [('basic', BASIC), ('io', ctypes.c_uint64 * 6)] + [(n, ctypes.c_size_t) for n in ('pm', 'jm', 'ppm', 'pjm')]
    k.CreateJobObjectW.restype = W.HANDLE
    h, info = k.CreateJobObjectW(None, None), EXT()
    info.basic.flags = 0x2000 | 0x800           # KILL_ON_JOB_CLOSE | BREAKAWAY_OK
    return h if h and k.SetInformationJobObject(W.HANDLE(h), 9, ctypes.byref(info), ctypes.sizeof(info)) else 0

def _job():
    "Windows: the job every tied child is put in, made once (0 where Windows refused one: children then run untied, as before)."
    if _JOB['h'] is None: _JOB['h'] = _new_job()
    return _JOB['h']

# A WALLED AGENT HAS A JOB OF ITS OWN (sandbox_win): it runs as the agent user, so this account cannot open its processes by pid - and
# the secondary logon service may already have put it in a job of its own, where only an empty job can still take it. Its job, kept
# here by pid, is how ours() knows it and its descendants and how end() stops them all
_OWN = {}
def job_pids(job) -> list:
    "Windows: the pids in `job` now, read from the job itself (no process opened)."
    import ctypes, struct
    k, buf = ctypes.WinDLL('kernel32', use_last_error=True), ctypes.create_string_buffer(8 + 8 * 4096)
    if not (job and k.QueryInformationJobObject(ctypes.c_void_p(job), 3, buf, len(buf), None)): return []
    n = struct.unpack_from('<I', buf, 4)[0]
    return list(struct.unpack_from(f'<{n}{"Q" if ctypes.sizeof(ctypes.c_size_t) == 8 else "I"}', buf, 8))

WATCH_SH = ('l=" "; while read op t; do case $op in a) l="$l$t ";; d) l=$(printf %s "$l" | sed "s/ $t / /");; esac; done; '
            'for t in $l; do kill -s TERM -- "$t" 2>/dev/null; done; sleep 2; for t in $l; do kill -s KILL -- "$t" 2>/dev/null; done')
# ...`kill -s SIG --`, the one spelling every sh takes: dash (Debian's and Ubuntu's /bin/sh) refuses `kill -TERM -- -<group>` as "Illegal number",
# so on Linux an app killed outright left every agent it started running
def _watch(line: str):
    "POSIX: hand the watchdog one line (`a <target>` to end at our death, `d <target>` to forget), starting it on first use."
    with _TIE_LOCK:
        try:
            if _JOB['w'] is None:
                r, w = os.pipe()
                subprocess.Popen(['/bin/sh', '-c', WATCH_SH], stdin=r, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                os.close(r); _JOB['w'] = os.fdopen(w, 'w', buffering=1)
            _JOB['w'].write(line + '\n')
        except (OSError, ValueError): pass

def tie(pid: int = 0, handle=None) -> bool:
    "Tie process `pid` (or the process `handle`) to this one: it ends when we do, however we end (the note above). True when tied."
    if WINDOWS:
        import ctypes, ctypes.wintypes as W
        k = ctypes.WinDLL('kernel32', use_last_error=True)
        k.OpenProcess.restype = W.HANDLE
        with _TIE_LOCK: job = _job()
        if not job: return False
        handle = int(getattr(handle, 'value', handle) or 0)
        h = handle or k.OpenProcess(0x0101, False, int(pid))       # PROCESS_SET_QUOTA | PROCESS_TERMINATE
        try: return bool(h and k.AssignProcessToJobObject(W.HANDLE(job), W.HANDLE(h)))
        finally:
            if h and not handle: k.CloseHandle(W.HANDLE(h))
    try: _watch(f'a -{pid}' if os.getpgid(pid) == pid else f'a {pid}')
    except OSError: return False
    return True


def _tied(p):
    """Child `p` tied (tie) and listed (listed) - and on POSIX forgotten by the watchdog once reaped, before its pid can be reused. Only a real
    Popen: a test's stand-in carries no process to tie."""
    if not any(c.__module__ == 'subprocess' and c.__name__ == 'Popen' for c in type(p).__mro__): return p
    tie(p.pid, int(p._handle) if WINDOWS else None); listed(p.pid)
    if not WINDOWS:
        done = p._handle_exitstatus
        def reaped(sts, *a, **kw):
            done(sts, *a, **kw)
            if not os.WIFSTOPPED(sts): _watch(f'd -{p.pid}'); _watch(f'd {p.pid}')
        p._handle_exitstatus = reaped
    return p


def _popen(kw: dict):
    """How a long-lived child starts: tied unless `outlive`, and on POSIX in a group of its own unless the caller chose. The Popen is looked up
    at the call, so a test's stand-in for it still stands in."""
    if kw.pop('outlive', False): return lambda *a, **k: subprocess.Popen(*a, **k), kw
    if not WINDOWS and not {'start_new_session', 'process_group', 'preexec_fn'} & set(kw): kw['start_new_session'] = True
    return (lambda *a, **k: _tied(subprocess.Popen(*a, **k))), kw


# ...AND WHAT A RUN THAT DIED LEFT, ITS NEXT START CLOSES: the long-lived children (popen, bare, a terminal's CLI) are listed in the home with
# when they started and who started them. close_left ends those whose starter is gone and that are still the same process - a pid handed to
# something else since does not match its start time and is left alone.
def _win_stamp(pid: int) -> str:
    import ctypes, ctypes.wintypes as W
    k = ctypes.WinDLL('kernel32', use_last_error=True); k.OpenProcess.restype = W.HANDLE
    h = k.OpenProcess(0x1000, False, int(pid))
    if not h: return ''
    try:
        rc, t = W.DWORD(), [W.FILETIME() for _ in range(4)]
        if not (k.GetExitCodeProcess(W.HANDLE(h), ctypes.byref(rc)) and rc.value == 259): return ''
        if not k.GetProcessTimes(W.HANDLE(h), *(ctypes.byref(x) for x in t)): return ''
        return str(t[0].dwHighDateTime << 32 | t[0].dwLowDateTime)
    finally: k.CloseHandle(W.HANDLE(h))

def _proc_stamp(pid: int) -> str:
    with open(f'/proc/{int(pid)}/stat') as f: st = f.read().rsplit(')', 1)[1].split()
    return '' if st[0] in 'ZX' else st[19]

def _stamps(pids) -> dict:
    """When each of `pids` started, as the OS says it - '' for one that does not run. A zombie (ended, its parent not yet told) does not run:
    it holds its pid and its start time but nothing else, and a SIGKILLed child of a live parent stays one until that parent waits.
    macOS has no /proc: ONE `ps` reads them all - a ps per pid made every start of a child cost a ps per child already listed."""
    pids = sorted({int(p) for p in pids if int(p) > 0})
    out = dict.fromkeys(pids, '')
    if not pids: return out
    try:
        if WINDOWS or os.path.isdir('/proc'):
            for p in pids:
                try: out[p] = _win_stamp(p) if WINDOWS else _proc_stamp(p)
                except (OSError, ValueError, IndexError): pass
            return out
        r = subprocess.run(['ps', '-o', 'pid=,stat=,lstart=', '-p', ','.join(map(str, pids))], capture_output=True, text=True, timeout=5)
        for ln in r.stdout.splitlines():
            pid, st, made = (ln.split(None, 2) + ['', ''])[:3]
            if pid.isdigit() and int(pid) in out and st[:1] not in 'ZX': out[int(pid)] = made.strip()
    except (OSError, ValueError, subprocess.SubprocessError): pass
    return out

def _stamp(pid: int) -> str:
    "When process `pid` started, as the OS says it - '' when no such process runs (_stamps)."
    try: return _stamps([pid]).get(int(pid), '')
    except (TypeError, ValueError): return ''

_ME = []
def _list_file():
    from . import config
    return config.home() / 'children.json'

def _read_list() -> dict:
    import json
    try: d = json.loads(_list_file().read_text(encoding='utf-8'))
    except (OSError, ValueError): return {}
    return d if isinstance(d, dict) else {}

def _write_list(d: dict):
    import json
    try: _list_file().write_text(json.dumps(d), encoding='utf-8')
    except OSError: pass

def listed(pid: int):
    "List child `pid` in the home for the next start, should this process die without closing it; entries that ended since are dropped."
    with _TIE_LOCK:
        d = {k: v for k, v in _read_list().items() if k.isdigit() and isinstance(v, list) and v}
        now = _stamps([*map(int, d), pid, *([] if _ME else [os.getpid()])])
        if not _ME: _ME.extend([os.getpid(), now.get(os.getpid(), '')])
        d = {k: v for k, v in d.items() if now.get(int(k), '') == v[0]}
        d[str(int(pid))] = [now.get(int(pid), ''), *_ME]
        _LED[int(pid)] = now.get(int(pid), '')
        _write_list(d)

def adopt(pid: int) -> bool:
    "A child started outside popen (a ConPTY session): tied and listed like one started here."
    ok = tie(pid); listed(pid); return ok

# WHOSE PROCESS IS ASKING (red team round 5): a door only the owner's own other process may knock on - Taskuary started again, `taskuary --link` -
# was open to anything running as him, an agent's command among them, and a process this server started is never that. Told by what the
# OS itself keeps, never by what the caller says: the parents it has now; on Windows the job every tied child and all it starts are in; on
# macOS and Linux the session a tied child leads, which its descendants keep when their parent is gone; and on Linux the marks of a session
# in the environment it was started with. What this cannot tell: a process that left all of these on purpose (a job it broke away from and
# whose parent then ended, a scheduled task) - it runs as the owner's account does, and so does everything else on this machine.
_LED = {}                        # pid -> when it started, of each child tied here (listed): the sessions and jobs that are ours
def ours(pid: int, marks: tuple = ()) -> bool:
    "Is process `pid` this process, one it started, or one under one of those? `marks`: environment names that say so where they can be read."
    try: pid = int(pid)
    except (TypeError, ValueError): return False
    up, chain = _parents(), []
    while pid > 0 and pid not in chain and len(chain) < 64: chain.append(pid); pid = up.get(pid, 0)
    if not chain: return False
    if WINDOWS:
        # ...in a job of ours: read from the job, so a walled agent's process this account cannot open is known too
        if any(chain[0] in job_pids(j) for j in (_JOB['h'], *_OWN.values()) if j): return True
        # ...a parent is older than its child: an older "child" only carries the pid of a parent long gone
        made = {p: int(v or 0) for p, v in _stamps(chain).items()}
        for i, p in enumerate(chain[1:], 1):
            if not 0 < made.get(p, 0) <= made.get(chain[i - 1], 0): chain = chain[:i]; break
        return os.getpid() in chain
    if os.getpid() in chain: return True
    for p in chain:
        try: sid = os.getsid(p)
        except OSError: sid = 0
        # ...the session of a child tied here, while that child runs or after it ended - never a later process that only reuses its pid
        if sid in _LED and _stamp(sid) in ('', _LED[sid]): return True
        try: env = open(f'/proc/{p}/environ', 'rb').read().split(b'\0')
        except OSError: env = []
        if any(e.split(b'=', 1)[0].decode('utf-8', 'replace') in marks and e.split(b'=', 1)[1:] not in ([], [b'']) for e in env): return True
    return False


def holders(port: int, to: int):
    """The pids holding the local end `port` of a TCP connection to local port `to` - who is on the other end of a request this machine made
    to itself. None when that cannot be told (no such connection here: a caller on another machine; a table that cannot be read); [] when
    the connection is here and its process hides itself."""
    try: port, to = int(port), int(to)
    except (TypeError, ValueError): return None
    try:
        if WINDOWS:
            import ctypes, struct
            ip, out = ctypes.WinDLL('iphlpapi'), None
            # AF_INET, AF_INET6: a row's size, and where its two ports and its pid stand (MIB_TCPROW_OWNER_PID, MIB_TCP6ROW_OWNER_PID)
            for fam, size, lp, rp, at in ((2, 24, 8, 16, 20), (23, 56, 20, 44, 52)):
                n = ctypes.c_ulong(0)
                ip.GetExtendedTcpTable(None, ctypes.byref(n), False, fam, 4, 0)
                buf = ctypes.create_string_buffer(n.value + 8192); n = ctypes.c_ulong(len(buf))
                if ip.GetExtendedTcpTable(buf, ctypes.byref(n), False, fam, 4, 0): continue
                for i in range(struct.unpack_from('<I', buf, 0)[0]):
                    o = 4 + i * size
                    if struct.unpack_from('>H', buf, o + lp)[0] == port and struct.unpack_from('>H', buf, o + rp)[0] == to:
                        out = (out or []) + [struct.unpack_from('<I', buf, o + at)[0]]
            return out
        if os.path.isdir('/proc/net'):
            nodes = set()
            for f in ('/proc/net/tcp', '/proc/net/tcp6'):
                try: rows = open(f).read().splitlines()[1:]
                except OSError: continue
                nodes |= {c[9] for c in map(str.split, rows) if len(c) > 9 and int(c[1].rsplit(':', 1)[1], 16) == port and int(c[2].rsplit(':', 1)[1], 16) == to}
            if not nodes: return None
            out = []
            for d in os.listdir('/proc'):
                if not d.isdigit() or int(d) == os.getpid(): continue
                try: fds = os.listdir(f'/proc/{d}/fd')
                except OSError: continue
                for fd in fds:
                    try: link = os.readlink(f'/proc/{d}/fd/{fd}')
                    except OSError: continue
                    if link.startswith('socket:[') and link[8:-1] in nodes: out.append(int(d)); break
            return out
        lsof = next((c for c in ('/usr/sbin/lsof', '/usr/bin/lsof') if os.path.isfile(c)), 'lsof')
        r = subprocess.run([lsof, '-nP', '-a', f'-iTCP:{port}', '-sTCP:ESTABLISHED', '-Fpn'], capture_output=True, text=True, timeout=5)
        out, pid = [], 0
        for ln in r.stdout.splitlines():
            if ln[:1] == 'p' and ln[1:].isdigit(): pid = int(ln[1:])
            elif ln[:1] == 'n' and pid != os.getpid() and f':{port}->' in ln and ln.endswith(f':{to}'): out.append(pid)
        return out or None
    except Exception: return None


def close_left() -> int:
    """At start: end the children a run of this home that is gone left running - its agents and what they run. One whose starter still runs
    (another process of this home) is kept. Returns how many were ended."""
    keep, gone = {}, []
    with _TIE_LOCK:
        rows = []
        for k, v in _read_list().items():
            try: pid, (made, by, by_made) = int(k), v; rows.append((k, v, pid, made, int(by), by_made))
            except (TypeError, ValueError): continue
        now = _stamps([p for r in rows for p in (r[2], r[4])])
        for k, v, pid, made, by, by_made in rows:
            if not made or now.get(pid, '') != made: continue
            if by == os.getpid() or now.get(by, '') == by_made: keep[k] = v
            else: gone.append(pid)
        _write_list(keep)
    for pid in gone: end(pid)
    return len(gone)

def end(p):
    """End a child and every process it started - Stop, a closed session, a command past its time: ending the CLI alone left the command under
    it running (walk 21: a `grep` of the home folder ran on after Stop). `p` a Popen, a pty, or a pid; POSIX ends the group it leads."""
    import signal
    try:
        pid = int(getattr(p, 'pid', p) or 0)
        if not pid: return
        if WINDOWS and (j := _OWN.pop(pid, None)):                    # a walled agent: its whole job, which this account can end
            import ctypes; k = ctypes.WinDLL('kernel32'); k.TerminateJobObject(ctypes.c_void_p(j), 1); k.CloseHandle(ctypes.c_void_p(j)); return
        if WINDOWS: return _end_tree(pid)
        kids = _posix_kids(pid)                          # ...read before the parent goes: its children are re-parented once it does
        for q in (pid, *kids):
            for f in (os.killpg, os.kill):               # the group a child leads, and the child itself where it left that group
                try: f(q, signal.SIGKILL)
                except OSError: pass
    except (ValueError, TypeError): pass

def _parents() -> dict:
    "{pid: its parent's pid} of every process running now, as the OS lists them ({} when it cannot be asked)."
    if not WINDOWS:
        try: rows = [r.split() for r in subprocess.run(['ps', '-A', '-o', 'pid=,ppid='], capture_output=True, text=True, timeout=5).stdout.splitlines()]
        except (OSError, subprocess.SubprocessError): return {}
        return {int(r[0]): int(r[1]) for r in rows if len(r) == 2 and r[0].isdigit() and r[1].isdigit()}
    import ctypes, ctypes.wintypes as W
    class PE(ctypes.Structure):
        _fields_ = [('size', W.DWORD), ('use', W.DWORD), ('pid', W.DWORD), ('heap', ctypes.c_size_t), ('mod', W.DWORD), ('n', W.DWORD),
                    ('ppid', W.DWORD), ('prio', ctypes.c_long), ('flags', W.DWORD), ('exe', ctypes.c_wchar * 260)]
    k = ctypes.WinDLL('kernel32', use_last_error=True); k.CreateToolhelp32Snapshot.restype = W.HANDLE
    snap, e, up = k.CreateToolhelp32Snapshot(2, 0), PE(), {}
    e.size = ctypes.sizeof(PE)
    ok = k.Process32FirstW(W.HANDLE(snap), ctypes.byref(e))
    while ok: up[int(e.pid)] = int(e.ppid); ok = k.Process32NextW(W.HANDLE(snap), ctypes.byref(e))
    k.CloseHandle(W.HANDLE(snap))
    return up

def _posix_kids(pid: int) -> list:
    "Every process under `pid` as `ps` lists them, deepest last - a child that left its parent's group (macOS CI) is still under it."
    under, out = {}, []
    for c, p in _parents().items(): under.setdefault(p, []).append(c)
    todo = list(under.get(pid, []))
    while todo: q = todo.pop(0); out.append(q); todo += under.get(q, [])
    return out

def _end_tree(pid: int):
    "Windows: end process `pid` and every process it started that still runs (a child is younger than its parent: an older one only reuses a pid)."
    import ctypes, ctypes.wintypes as W
    k = ctypes.WinDLL('kernel32', use_last_error=True); k.OpenProcess.restype = W.HANDLE
    kids = {}
    for c, p in _parents().items(): kids.setdefault(p, []).append(c)
    age = lambda p: int(_stamp(p) or 0)
    tree, todo = [], [int(pid)]
    while todo:
        p = todo.pop(); tree.append(p)
        todo += [c for c in kids.get(p, []) if c not in tree and age(c) >= age(p) > 0]
    for p in tree:
        if (h := k.OpenProcess(0x0001, False, p)): k.TerminateProcess(W.HANDLE(h), 1); k.CloseHandle(W.HANDLE(h))


# A TEMP FOLDER IS REMOVED BY WHOEVER MADE IT, AND BY THE NEXT ONE WHEN IT CANNOT (2026-11-24: eleven thousand test homes in %TEMP% since early
# November). A process removes its own at exit - but SQLite or ConPTY can still hold a file then, and a killed run never gets there. So each
# folder names its maker (pid and start time), and the next folder made with that prefix removes every one whose maker is gone.
MARK = '.taskuary-maker'

def rmtree(d, tries: int = 5) -> bool:
    "Remove folder `d` as far as it goes: a file Windows still holds a moment is tried again, a read-only one made writable. True when gone."
    import shutil, stat, time
    def again(f, p, _):
        try: os.chmod(p, stat.S_IWRITE); f(p)
        except OSError: pass
    for i in range(tries):
        shutil.rmtree(d, **({'onexc': again} if sys.version_info >= (3, 12) else {'onerror': again}))
        if not os.path.exists(d): return True
        if i < tries - 1: time.sleep(.2 * (i + 1))
    return False

def _mark(d):
    try:
        with open(os.path.join(d, MARK), 'w', encoding='utf-8') as f: f.write(f'{os.getpid()} {_stamp(os.getpid())}')
    except OSError: pass

def drop_temp(d):
    "At exit: our folder goes - and what a held file kept of it is marked ours again, for the next run to take."
    if not rmtree(d) and os.path.isdir(d): _mark(d)

def sweep_temp(prefix: str, root: str, unmarked_age: float = 86400) -> int:
    """Remove the folders in `root` named `prefix`... whose maker no longer runs. One with no mark (an older build's) goes once it is a day old.
    Returns how many went."""
    import time
    try: ds = [e for e in os.scandir(root) if e.name.startswith(prefix) and e.is_dir(follow_symlinks=False)]
    except OSError: return 0
    n = 0
    for e in ds:
        try:
            with open(os.path.join(e.path, MARK), encoding='utf-8') as f: pid, made = f.read().split(' ', 1)
            if _stamp(int(pid)) == made: continue                       # its maker still runs
        except (OSError, ValueError):
            try:
                if time.time() - e.stat().st_mtime < unmarked_age: continue
            except OSError: continue
        n += rmtree(e.path, tries=1)
    return n

def own_temp(prefix: str, root: str = None) -> str:
    "A new temp folder of this process: marked as ours, removed at our exit, and the leftovers of its prefix swept on a thread (sweep_temp)."
    import atexit, tempfile
    d = tempfile.mkdtemp(prefix=prefix, dir=root)
    _mark(d); atexit.register(drop_temp, d)
    threading.Thread(target=sweep_temp, args=(prefix, os.path.dirname(d)), daemon=True, name='temp-sweep').start()
    return d


# run(): a child waited for, bounded by its own timeout - not tied: subprocess.run builds its Popen inside, out of reach (a crash mid-run leaves
# that one command to finish)
def run(*args, **kw): return _started(subprocess.run, *args, **flags(**guard(**kw)))
# QUIT IS FINAL (an update broke two installs, 2026-12-04): after Quit - or an Update's own exit - the app went on for ~20 s and reopened an
# agent's CLI meanwhile, and the installer then met files under the install folder still held. Once CLOSING is set, no new long-lived child
# starts by this road: the app is only stopping what it has. Set by Quit and by update.exit_soon; a new server (desktop.Server) clears it.
CLOSING = threading.Event()
def closing() -> bool: return CLOSING.is_set()


def popen(*args, **kw):
    if CLOSING.is_set(): raise OSError('Taskuary is closing - nothing new starts now')
    return _popen_any(*args, **kw)
def agent(argv, task=None, **kw):
    """An agent's process (an ACP adapter, a CLI, a kept conversation, an API agent's command): always inside the OS wall (sandbox.py,
    docs/plans/agent-sandbox.md), never without it - sandbox.WallError where it cannot be built now (it waits, queued), sandbox.NoWall where
    none exists. `bare` (the POSIX pane, a caller that sets its own flags): the wall picks its road by start_new_session (sandbox_mac.popen)."""
    from . import sandbox
    kw.pop('bare', False)
    if CLOSING.is_set(): raise OSError('Taskuary is closing - nothing new starts now')
    return sandbox.popen(argv, task=task, **kw)
def _popen_any(*args, **kw):
    f, kw = _popen(kw)
    return _started(f, *args, **flags(**guard(**kw)))
def output(argv, timeout: float, **kw) -> tuple:
    """(exit code, what it wrote) of a command whose output goes to a FILE, never a pipe: a helper it leaves running (agent-browser's
    daemon, agent-desktop's command host) inherits the handle, and a pipe would never end. The file has no name - it goes with its last
    handle, so a log per session no longer piles up in %TEMP%. Past `timeout` the command is ended and subprocess.TimeoutExpired raised."""
    import tempfile
    with tempfile.TemporaryFile() as f:
        # ...a short command, bounded by `timeout`: a close at shutdown still runs once the app is closing (CLOSING)
        p = (_popen_any if CLOSING.is_set() else popen)(argv, stdout=f, stderr=f, stdin=subprocess.DEVNULL, **kw)
        try: rc = p.wait(timeout=timeout)
        except subprocess.TimeoutExpired: p.kill(); raise
        f.seek(0); return rc, f.read().decode('utf-8', 'replace')
def bare(*args, **kw):
    """A child that sets its own creation flags (the WhatsApp bridge, the update helper, a browser): guarded, no console flag."""
    f, kw = _popen(kw)
    with clean_dll_dir(): return f(*args, **guard(**kw))
