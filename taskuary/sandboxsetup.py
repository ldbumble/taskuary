"""Setting the wall up (docs/plans/agent-sandbox.md): his Set up press, his settings copied into the agents' own home, the agents' own sign-in,
the start a wall that cannot be built holds, and the one line the AI CLI agents card says of it.

The owner's answers (2026-12-05): before Set up agents run as today and the card says plainly they are not walled in; once set up, a wall that
cannot be built holds the start - queued, its why in one line in the task, Retry on the card. The agents' Claude and Codex sign in once on
their own (a copy of his would log his terminal out: both CLIs rotate refresh tokens). His MCP servers that need his own keys may break inside
the wall - the card lists them. His originals are never written: every write here lands under sandbox.agent_home().
"""
import hashlib, json, os, re, sys
from pathlib import Path
from loguru import logger
from . import sandbox
from .climodels import claude_home as _claude, codex_home as _codex, tomllib

def win_install() -> tuple:
    """The Windows install sandbox_win runs elevated: the user, its password, its ACLs (the one admin prompt). Built at the press, as HIM: its
    password sealed for his account first, and his places named, since the elevated process may be another admin's. Frozen, Taskuary.exe
    runs it as an interpreter would (desktop.as_module)."""
    from . import sandbox_win
    return ('-m', 'taskuary.sandbox_win', *sandbox_win.prepare())
WAITING: set = set()                   # tasks whose start a wall that could not be built holds (general.queue_retry): tried again at the press

def cli_env() -> dict:
    "Where the agents' own Claude and Codex keep their config and sign-in: the agent home, never his - the walled start's own (sandbox._HOMES)."
    h = sandbox.agent_home()
    return {k: str(h / d) for k, d in sandbox._HOMES if k in ('CLAUDE_CONFIG_DIR', 'CODEX_HOME')}

# --- his settings, copied one way when they changed

def _claude_json() -> Path: return _claude() / '.claude.json' if os.environ.get('CLAUDE_CONFIG_DIR') else Path.home() / '.claude.json'

def _put(dst: Path, text: str):
    h = sandbox.agent_home().resolve()
    if not dst.resolve().is_relative_to(h): raise PermissionError(f'{dst} is not in the agent home - his own files are never written')
    dst.parent.mkdir(parents=True, exist_ok=True); dst.write_text(text, encoding='utf-8')

def _gone(dst: Path):
    import shutil
    if dst.is_dir(): shutil.rmtree(dst, ignore_errors=True)
    elif dst.exists(): dst.unlink()

def _file(src: Path, dst: Path):
    if src.is_file(): _put(dst, src.read_text(encoding='utf-8', errors='replace'))
    else: _gone(dst)

def _tree(src: Path, dst: Path):
    import shutil
    _gone(dst)
    if src.is_dir():
        if not dst.resolve().is_relative_to(sandbox.agent_home().resolve()): raise PermissionError(f'{dst} is not in the agent home')
        shutil.copytree(src, dst, ignore_dangling_symlinks=True)

def _settings(src: Path, dst: Path):
    "Claude's settings.json - on macOS with Claude's own sandbox off: Seatbelt does not nest, and ours is the wall."
    if not src.is_file(): return _gone(dst)
    text = src.read_text(encoding='utf-8', errors='replace')
    if sys.platform == 'darwin':
        try: d = json.loads(text)
        except ValueError: d = None
        if isinstance(d, dict) and isinstance(d.get('sandbox'), dict) and d['sandbox'].get('enabled'):
            d['sandbox']['enabled'] = False; text = json.dumps(d, indent=2)
    _put(dst, text)

def _mcp(src: Path, dst: Path):
    "His user-scope mcpServers into the agents' .claude.json, beside what their own Claude keeps there (its sign-in's account, onboarding)."
    try: d = json.loads(dst.read_text(encoding='utf-8')) if dst.is_file() else {}
    except ValueError: d = {}
    try: his = json.loads(src.read_text(encoding='utf-8')).get('mcpServers') or {} if src.is_file() else {}
    except ValueError: return                                       # ...a file of his caught half-written: the next start copies it
    _put(dst, json.dumps({**(d if isinstance(d, dict) else {}), 'mcpServers': his}, indent=2))

_TABLE = re.compile(r'^\s*\[\s*([^\]]+?)\s*\]\s*(#.*)?$')
_ELEVATED = re.compile(r'''^\s*sandbox\s*=\s*["']elevated["']''')
_STORE = re.compile(r'^\s*cli_auth_credentials_store\s*=')
def codex_config(text: str) -> str:
    """His config.toml as the agents' Codex reads it: without `[windows] sandbox = "elevated"` (that setup is his account's, not the agents'),
    and its sign-in kept as a file in its own home (cli_auth_credentials_store), which the walled agent can read where a keychain is walled off."""
    out, table = [], None
    for l in text.splitlines():
        if (m := _TABLE.match(l)): table = m[1].strip().strip('"\'')
        elif table == 'windows' and _ELEVATED.match(l): continue
        elif table is None and _STORE.match(l): continue
        out.append(l)
    return '\n'.join(['cli_auth_credentials_store = "file"', *out]) + '\n'

def _codex_config(src: Path, dst: Path): _put(dst, codex_config(src.read_text(encoding='utf-8', errors='replace') if src.is_file() else ''))

def _parts() -> list:
    "(his source, its copy, how) - each copied alone, when it changed."
    c, x, h = _claude(), _codex(), sandbox.agent_home()
    return [(c / 'settings.json', h / 'claude' / 'settings.json', _settings), (c / 'CLAUDE.md', h / 'claude' / 'CLAUDE.md', _file),
            *((c / n, h / 'claude' / n, _tree) for n in ('skills', 'agents', 'commands')),
            (_claude_json(), h / 'claude' / '.claude.json', _mcp),
            (x / 'config.toml', h / 'codex' / 'config.toml', _codex_config), (x / 'AGENTS.md', h / 'codex' / 'AGENTS.md', _file),
            (x / 'skills', h / 'codex' / 'skills', _tree)]

def _stamp(p: Path) -> str:
    "What changes when the source does: its sizes and times (a folder's every file) - stat only, no reads."
    def one(f):
        try: s = f.stat(); return f'{s.st_mtime_ns}:{s.st_size}'
        except OSError: return '-'
    if not p.is_dir(): return one(p)
    rows = sorted(f'{os.path.relpath(os.path.join(r, n), p)}={one(Path(r) / n)}' for r, _, fs in os.walk(p) for n in fs)
    return hashlib.sha1('\n'.join(rows).encode()).hexdigest()

def sync() -> list:
    "His settings copied into the agent home where they changed since the last copy (called at each walled start) -> the copies made."
    h = sandbox.agent_home(); seen_f = h / '.synced.json'
    try: seen = json.loads(seen_f.read_text(encoding='utf-8'))
    except (OSError, ValueError): seen = {}
    done = []
    for src, dst, how in _parts():
        k, st = str(dst), f'{sys.platform}|{_stamp(src)}'
        if seen.get(k) == st and (dst.exists() or not src.exists()): continue
        try: how(src, dst); seen[k] = st; done.append(dst.name)
        except OSError as e: logger.warning(f'the agents did not get a fresh copy of {src.name} - {e}')
    if done: _put(seen_f, json.dumps(seen))
    return done

# --- his MCP servers that need what the wall keeps from them

_VAR = re.compile(r'\$\{?([A-Za-z_]\w*)|%([A-Za-z_]\w*)%')
def _his_places() -> re.Pattern:
    "The walled places, as a server's config could name them: absolute, or from his home (~, $HOME, %USERPROFILE%)."
    home, names = Path.home(), []
    for p in sandbox.denied():
        p = Path(p); names.append(re.escape(p.as_posix().lower()))
        if p.is_relative_to(home): names.append(r'(?:~|\$\{?home\}?|%userprofile%)/' + re.escape(p.relative_to(home).as_posix().lower()))
    return re.compile(r'(?:' + '|'.join(names) + r')(?![\w.-])')

def needs_his(server) -> bool:
    "Does this MCP server's config reach for his secrets' places or his own environment's keys (which the walled agent does not get)?"
    from .terminal import strict_ok
    if isinstance(server, dict) and server.get('env_vars'): return True          # Codex passes these through from his environment
    text = json.dumps(server).replace('\\\\', '/').lower()
    return bool(_his_places().search(text)) or any(not strict_ok(a or b) for a, b in _VAR.findall(json.dumps(server)))

def broken() -> list:
    "His MCP servers, as copied, that may not work inside the wall - by name."
    h = sandbox.agent_home()
    try: cl = json.loads((h / 'claude' / '.claude.json').read_text(encoding='utf-8')).get('mcpServers') or {}
    except (OSError, ValueError): cl = {}
    try: cx = tomllib.loads((h / 'codex' / 'config.toml').read_text(encoding='utf-8')).get('mcp_servers') or {}
    except (OSError, ValueError): cx = {}
    return sorted({n for n, s in [*cl.items(), *cx.items()] if needs_his(s)})

# --- the card, and the press

def card() -> dict:
    "The AI CLI agents card's one line about the wall, and its press ('Set up', 'Retry' or none). Reads only."
    if not sandbox.platform(): return {'walled': False, 'line': sandbox.why_not(), 'press': ''}
    if not sandbox.set_up(): return {'walled': False, 'line': 'agents are not walled in', 'press': 'Set up'}
    if (why := sandbox.why_not()): return {'walled': False, 'line': why, 'press': 'Retry'}
    b = broken()
    return {'walled': True, 'press': '', 'broken': b,
            'line': 'agents are walled in' + (f" - these MCP servers of yours may not work inside it: {', '.join(b)}" if b else '')}

def _elevate(args) -> str:
    "Taskuary itself, run with `args` elevated through the one admin prompt, waited for -> '' when it went, else why not."
    import ctypes
    from ctypes import wintypes as w
    class SEI(ctypes.Structure):
        _fields_ = [('cbSize', w.DWORD), ('fMask', w.ULONG), ('hwnd', w.HWND), ('lpVerb', w.LPCWSTR), ('lpFile', w.LPCWSTR),
                    ('lpParameters', w.LPCWSTR), ('lpDirectory', w.LPCWSTR), ('nShow', ctypes.c_int), ('hInstApp', w.HINSTANCE),
                    ('lpIDList', ctypes.c_void_p), ('lpClass', w.LPCWSTR), ('hkeyClass', w.HKEY), ('dwHotKey', w.DWORD),
                    ('hIcon', w.HANDLE), ('hProcess', w.HANDLE)]
    from subprocess import list2cmdline
    e = SEI(cbSize=ctypes.sizeof(SEI), fMask=0x40, lpVerb='runas', lpFile=sys.executable, lpParameters=list2cmdline(args), nShow=0)
    if not ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(e)):
        return 'the admin prompt was declined' if ctypes.GetLastError() == 1223 else f'the setup could not start ({ctypes.FormatError()})'
    k, rc = ctypes.windll.kernel32, w.DWORD()
    k.WaitForSingleObject(e.hProcess, 0xFFFFFFFF); k.GetExitCodeProcess(e.hProcess, ctypes.byref(rc)); k.CloseHandle(e.hProcess)
    return '' if rc.value == 0 else f'the setup stopped with code {rc.value}'

def set_up(store=None, cfg: dict = None) -> dict:
    """His Set up (or Retry) press: the agent home and his settings in it, on Windows the install behind the one admin prompt - then
    [sandbox] set_up written only where the wall can now be built. `cfg`: the server's live config, so its next save keeps it. -> card()"""
    from . import config
    p = sandbox.platform()
    if not p: return card()
    sandbox.agent_home().mkdir(parents=True, exist_ok=True); sync()
    if p == 'win' and (why := _elevate(win_install())): return {**card(), 'error': why}
    if (why := sandbox.why_not()): return {**card(), 'error': why}
    c = cfg if cfg is not None else config.load()
    c.setdefault('sandbox', {})['set_up'] = True; config.save(c)
    if store is not None: ready_again(store)
    return card()

# --- the start a wall holds

def held(e) -> str:
    "The one line for a start the wall held (sandbox.WallError behind `e`) - '' for any other failure."
    from .general import _chain
    from .words import noun
    w = next((str(x).rstrip('.') for x in _chain(e) if isinstance(x, sandbox.WallError)), None)
    return f"{w[:1].upper()}{w[1:]} - the agent waits for its wall: Retry on {noun('cli_agents')} starts it" if w else ''

def ready_again(store):
    "The wall can be built now: every start it held is tried at once (the start queue's own row, general.queue_retry)."
    if not WAITING: return
    from datetime import datetime
    from . import blackboard, general
    for tid in list(WAITING):
        WAITING.discard(tid)
        if (store.get_dispatch(tid) or {}).get('Turn') == general.RETRY_TURN:
            store._exec("UPDATE dispatchq SET NextAt=? WHERE TaskId=?", (datetime.now().isoformat(sep=' ', timespec='seconds'), tid))
    blackboard.drain_later(store, 0.5)
