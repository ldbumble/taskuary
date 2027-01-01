"""Setting the wall up (docs/plans/agent-sandbox.md): his Set up press (and the installer's, the same code), his settings copied into the agents'
own home, the agents' own sign-in, the start that waits for the wall, the folders he let agents into, and the one line the AI CLI agents card
says of it.

The owner's answers (2026-12-06): every agent runs walled, with no way to run one without it - until the wall is set up on Windows an agent's
start waits, queued, its why in one line with Set up on the card, and goes on by itself once it is. The installer asks for the one admin yes at
the end of the install (`-m taskuary.sandboxsetup`, nothing asked where the wall is up already); declined, the app asks at the first start. A
folder of his he lets agents into once stays open to them (let_in), listed under Settings -> Agent permissions, where one press takes it back.
The agents' Claude and Codex sign in once on their own (a copy of his would log his terminal out: both CLIs rotate refresh tokens). His MCP
servers that need his own keys may break inside the wall - the card lists them; no key is ever copied, and a vendor's server is reached through
Taskuary, which holds its sign-in (remotemcp). His originals are never written: every write here lands under sandbox.agent_home().
"""
import hashlib, json, os, re, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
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
STEP = 'Agent sandbox'                 # the wall's step in Setup (firstrun.RAIL)
WAITING: set = set()                   # tasks whose start waits for the wall, as this process noted them (the locked contract reads it); the stored queue row is what is retried

def cli_env() -> dict:
    "Where the agents' own Claude, Codex and Grok keep their config and sign-in: the agent home, never his - the walled start's own (sandbox._HOMES)."
    h = sandbox.agent_home()
    return {k: str(h / d) for k, d in sandbox._HOMES if k in ('CLAUDE_CONFIG_DIR', 'CODEX_HOME', 'GROK_HOME')}

# --- his settings, copied one way when they changed

def _claude_json() -> Path: return _claude() / '.claude.json' if os.environ.get('CLAUDE_CONFIG_DIR') else Path.home() / '.claude.json'

def _put(dst: Path, text: str):
    h = sandbox.agent_home().resolve()
    if not dst.resolve().is_relative_to(h): raise PermissionError(f'{dst} is not in the agent home - his own files are never written')
    if (bad := sorted(n for n, s in _servers(dst, text).items() if carries_secret(s))):
        _gone(dst)                                      # ...and no copy made an older way is left holding it
        raise PermissionError(f"{dst.name} would hold the key of {', '.join(bad)} - a walled agent reads its home, so no key is written there")
    try:
        if dst.read_text(encoding='utf-8') == text: return False         # ...the copy already says it: nothing written, nothing copied
    except (OSError, UnicodeDecodeError): pass
    dst.parent.mkdir(parents=True, exist_ok=True); dst.write_text(text, encoding='utf-8')

# NO KEY IN THE AGENT HOME (the owner, 2026-12-08: "close the key-file hole"): whatever a walled agent's CLI reads, any script it runs reads
# too - a token in its MCP config is a token used past every gate. A vendor's server is reached through Taskuary, which holds its sign-in
# (remotemcp, at our door: agenttools.relayed), so his own entry for it is never copied; any other server that writes a key out - a header,
# a bearer token, a long word in its environment - is left out and named on the card (broken), and _put refuses a file that would hold one
_REF = re.compile(r'\$\{?[A-Za-z_]\w*\}?|%[A-Za-z_]\w*%')
def _written(v, env: bool = False) -> bool:
    "A value that is a key written out, not named from the environment (an environment's: one long word, not a path)."
    if not isinstance(v, str) or not v.strip() or _REF.search(v): return False
    return not env or (len(v.strip()) >= 20 and not re.search(r'[\s/\\]', v.strip()))
def carries_secret(server) -> bool:
    "Does this MCP server's config hold a key in itself?"
    if not isinstance(server, dict): return False
    maps = lambda ks, env=False: any(_written(v, env) for k in ks if isinstance(server.get(k), dict) for v in server[k].values())
    return _written(server.get('bearer_token')) or maps(('headers', 'http_headers', 'extra_headers')) or maps(('env', 'environment'), True)
def _servers(dst: Path, text: str) -> dict:
    "The MCP servers a CLI config file `dst` holds, by name ({} for any other file)."
    try:
        if dst.name == '.claude.json': return json.loads(text).get('mcpServers') or {}
        if dst.name == 'config.toml': return tomllib.loads(text).get('mcp_servers') or {}
    except (ValueError, AttributeError): return {}
    return {}
def _kept(name: str, server) -> bool:
    from .remotemcp import type_of
    return not type_of(name) and not carries_secret(server)

def _gone(dst: Path):
    import shutil
    if dst.is_dir(): shutil.rmtree(dst, ignore_errors=True)
    elif dst.exists(): dst.unlink()

def _file(src: Path, dst: Path):
    if src.is_file(): return _put(dst, src.read_text(encoding='utf-8', errors='replace'))
    else: _gone(dst)

def _tree(src: Path, dst: Path):
    """A folder of his copied over its copy IN PLACE (the walled walk, 2026-12-06: "did not get a fresh copy of skills - [WinError 183]": a copy
    deleted whole, then made again, met what a running agent still held of the old one): only a file that differs (size, time) is copied, beside
    its old copy and renamed over it, what he no longer has taken out. A file a running agent holds (WinError 32, his live log 2026-12-08: a
    copy of every file met the one an agent had open) is left as it was, and the copy is not stamped done: the next start tries it again."""
    import shutil
    if not src.is_dir() or not dst.is_dir(): _gone(dst)
    if not src.is_dir(): return
    if not dst.resolve().is_relative_to(sandbox.agent_home().resolve()): raise PermissionError(f'{dst} is not in the agent home')
    jobs = []
    for r, _, fs in os.walk(src, followlinks=True):
        o = dst / os.path.relpath(r, src); o.mkdir(parents=True, exist_ok=True)
        jobs += [(Path(r) / n, o / n, o / f'{n}.taskuary-new') for n in fs]
    def one(s, d, t) -> int:
        try: a = s.stat()
        except OSError: return 0                                       # ...a link to nothing
        try: b = d.stat()
        except OSError: b = None
        if b and (b.st_size, b.st_mtime_ns) == (a.st_size, a.st_mtime_ns): return 0
        try: shutil.copy2(s, t); os.replace(t, d); return 0
        except OSError:
            try: t.unlink(missing_ok=True)
            except OSError: pass
            return 1
    # ...SEVERAL FILES AT A TIME (the real loop, 2026-12-09: a first copy of a thousand skill files, one after another, was 15 s of an
    # agent's start with the disk idle - each file's wait is the system's, not ours)
    with ThreadPoolExecutor(COPIERS, thread_name_prefix='wall-copy') as ex: held = sum(ex.map(lambda j: one(*j), jobs))
    for r, ds, fs in os.walk(dst, topdown=False):
        for n in (*fs, *ds):
            if not (src / os.path.relpath(os.path.join(r, n), dst)).exists():
                try: _gone(Path(r) / n)
                except OSError: held += 1
    if held: raise OSError(f'{held} file(s) a running agent holds - the next start copies them')

def _settings(src: Path, dst: Path):
    "Claude's settings.json - with Claude's own sandbox off where none starts inside ours (sandbox.nests): ours is the wall."
    if not src.is_file(): return _gone(dst)
    text = src.read_text(encoding='utf-8', errors='replace')
    if sys.platform in ('darwin', 'linux'):
        try: d = json.loads(text)
        except ValueError: d = None
        if isinstance(d, dict) and isinstance(d.get('sandbox'), dict) and d['sandbox'].get('enabled'):
            d['sandbox']['enabled'] = False; text = json.dumps(d, indent=2)
    return _put(dst, text)

def _mcp(src: Path, dst: Path):
    "His user-scope mcpServers into the agents' .claude.json, beside what their own Claude keeps there (its sign-in's account, onboarding)."
    try: d = json.loads(dst.read_text(encoding='utf-8')) if dst.is_file() else {}
    except ValueError: d = {}
    try: his = json.loads(src.read_text(encoding='utf-8')).get('mcpServers') or {} if src.is_file() else {}
    except ValueError: raise OSError(f'{src.name} was caught half-written')     # ...the next start copies it
    return _put(dst, json.dumps({**(d if isinstance(d, dict) else {}), 'mcpServers': {n: s for n, s in his.items() if _kept(n, s)}}, indent=2))

_TABLE = re.compile(r'^\s*\[\s*([^\]]+?)\s*\]\s*(#.*)?$')
_SANDBOX = re.compile(r'^\s*sandbox\s*=')
_STORE = re.compile(r'^\s*cli_auth_credentials_store\s*=')
_KEY = re.compile(r'^\s*((?:[\w-]+|"[^"]*"|\'[^\']*\')(?:\s*\.\s*(?:[\w-]+|"[^"]*"|\'[^\']*\'))*)\s*=')
def _dotted(s: str) -> str: return '.'.join(p.strip().strip('"\'') for p in s.split('.'))
def codex_config(text: str) -> str:
    """His config.toml as the agents' Codex reads it: without his `[windows] sandbox` (the wall is the agents' sandbox, and with none of its own
    Codex asks for every command - agenttools.codex_args; his elevated setup is his account's, not the agents', anyway),
    and its sign-in kept as a file in its own home (cli_auth_credentials_store), which the walled agent can read where a keychain is walled off.
    ...AND CHATGPT'S APPS AND PLUGINS CLOSED HERE, IN THE CONFIG ITS PROCESS STARTS ON (harness.OWNER_KEYS; the real-data replay, 2026-12-09:
    a walled Codex listed and called mcp__codex_apps__* - plugin search, wallet, hotline - past the gate). Over ACP codex-acp 2.5.0 hands its
    CODEX_CONFIG to `thread/start` alone: with features.apps=false there the app-server, started on this file, still listed all nine and ran
    a call of one (Codex 0.170, measured against a stand-in endpoint) - and the argv road said nothing of them at all."""
    from .harness import OWNER_KEYS, _toml
    try: gone = {n for n, s in (tomllib.loads(text).get('mcp_servers') or {}).items() if not _kept(n, s)}
    except ValueError: gone = set()
    out, table, skip, heads = [], None, False, {}
    for l in text.splitlines():
        if (m := _TABLE.match(l)):
            parts = [p.strip().strip('"\'') for p in m[1].split('.')]
            table, skip = '.'.join(parts), parts[0] == 'mcp_servers' and len(parts) > 1 and parts[1] in gone      # ...his servers that stay out
            if not skip: heads.setdefault(table, len(out))
        elif table == 'windows' and _SANDBOX.match(l): continue
        elif table is None and _STORE.match(l): continue
        elif table == 'mcp_servers' and (k := re.match(r'^\s*["\']?([\w-]+)["\']?\s*=', l)) and k[1] in gone: continue
        elif (k := _KEY.match(l)) and '.'.join(filter(None, (table, _dotted(k[1])))) in OWNER_KEYS: continue     # ...his own say on one: ours stands
        if not skip: out.append(l)
    # ...each closed key under its table's own header where he has one (TOML takes a table once), else in a table of its own at the end
    tabs = {}
    for k, v in OWNER_KEYS.items(): t, n = k.rsplit('.', 1); tabs.setdefault(t, []).append(f'{n} = {_toml(v)}')
    for t, ls in sorted(((t, ls) for t, ls in tabs.items() if t in heads), key=lambda x: -heads[x[0]]): out[heads[t] + 1:heads[t] + 1] = ls
    out += [x for t, ls in tabs.items() if t not in heads for x in ('', f'[{t}]', *ls)]
    body = '\n'.join(['cli_auth_credentials_store = "file"', *out]) + '\n'
    # ...and never a copy that leaves one open: a shape of his this cannot close in place (an inline `features = {...}`) gives way to ours alone
    if not _closes(body):
        logger.warning("his Codex config.toml could not be copied with ChatGPT's apps closed in it - the agents' Codex runs on Taskuary's keys alone")
        body = '\n'.join(['cli_auth_credentials_store = "file"', *(x for t, ls in tabs.items() for x in ('', f'[{t}]', *ls))]) + '\n'
    return body
def _closes(text: str) -> bool:
    "Does this config read every one of harness.OWNER_KEYS as Taskuary set it?"
    from .harness import OWNER_KEYS
    try: d = tomllib.loads(text)
    except ValueError: return False
    def at(k):
        o = d
        for p in k.split('.'): o = o.get(p) if isinstance(o, dict) else None
        return o
    return all(at(k) is v for k, v in OWNER_KEYS.items())

def _codex_config(src: Path, dst: Path): return _put(dst, codex_config(src.read_text(encoding='utf-8', errors='replace') if src.is_file() else ''))

def _parts() -> list:
    "(his source, its copy, how) - each copied alone, when it changed."
    c, x, h = _claude(), _codex(), sandbox.agent_home()
    return [(c / 'settings.json', h / 'claude' / 'settings.json', _settings), (c / 'CLAUDE.md', h / 'claude' / 'CLAUDE.md', _file),
            *((c / n, h / 'claude' / n, _tree) for n in ('skills', 'agents', 'commands')),
            (_claude_json(), h / 'claude' / '.claude.json', _mcp),
            (x / 'config.toml', h / 'codex' / 'config.toml', _codex_config), (x / 'AGENTS.md', h / 'codex' / 'AGENTS.md', _file),
            (x / 'skills', h / 'codex' / 'skills', _tree)]

def _stamp(p: Path) -> str:
    """What changes when the source does: its sizes and times (a folder's every file) - no reads. A folder's are read off its listing (his live
    log, 2026-12-09: "his settings copied 2-7 s (nothing had changed)" - a stat of each of a thousand skill files opened every one, at every
    start; Windows hands size and time with the listing itself)."""
    def one(f):
        try: s = f.stat(); return f'{s.st_mtime_ns}:{s.st_size}'
        except OSError: return '-'
    if not p.is_dir(): return one(p)
    rows, todo, n = [], [str(p)], len(str(p)) + 1
    while todo:
        try: es = list(os.scandir(todo.pop()))
        except OSError: continue
        for e in es:
            if e.is_dir(): todo.append(e.path)
            else: rows.append(f'{e.path[n:]}={one(e)}')
    return hashlib.sha1('\n'.join(sorted(rows)).encode()).hexdigest()

COPY = 3                # ...how a copy is made: a copy made an older way is made again once (2: no key copied, a vendor's server through Taskuary;
                        # 3: ChatGPT's apps and plugins closed in Codex's config.toml)
COPIERS = 8             # ...and how many of a folder's files are copied at a time (_tree)
_SYNC = threading.Lock()         # one copy at a time: a start that comes while the launch's is being made waits for that one, never makes a second
def sync() -> list:
    "His settings copied into the agent home where they changed since the last copy (at launch - ahead - and at each walled start) -> the copies made."
    with _SYNC:
        h = sandbox.agent_home(); seen_f = h / '.synced.json'
        try: seen = json.loads(seen_f.read_text(encoding='utf-8'))
        except (OSError, ValueError): seen = {}
        old, done = dict(seen), []
        for src, dst, how in _parts():
            k, st = str(dst), f'{sys.platform}|{COPY}|{_stamp(src)}'
            if seen.get(k) == st and (dst.exists() or not src.exists()): continue
            # ...HIS CLI WRITES ~/.claude.json ANEW ALL DAY: a copy that came out as it was is no copy made
            try: seen[k] = st; done += [dst.name] if how(src, dst) is not False else []
            except OSError as e: seen.pop(k, None); logger.warning(f'the agents did not get a fresh copy of {src.name} - {str(e)[:200]}')
        # ...and the settings a CLI's agents start on (clis.KNOWN `home_files`), put back at each start: no source of his stamps them, and its agent can write there
        from .clis import KNOWN
        for k in KNOWN:
            for n, text in (k.get('home_files') or {}).items(): _put(h / k['name'] / n, text)
        if done or seen != old: _put(seen_f, json.dumps(seen))
        return done

# THE COPY IS MADE BEFORE AN AGENT NEEDS IT (the real loop, 2026-12-09: "Waiting for the agent to start" for 20 s to two minutes on every AI's
# road - the first start after launch made the whole copy of his skills itself, before its process existed, and nothing in the log said so).
# Where the wall is up, the launch makes it in the background; a start then finds nothing changed, or waits out what is left of this one
def ahead():
    "At launch: the agent home and his settings in it (sandbox.home_ready), made in the background where agents can start walled now."
    if not sandbox.on(): return
    def go():
        try:
            if sandbox.why_not(fresh=True) != '': return
            sandbox.home_ready()
        except Exception as e: return logger.warning(f"the agents' settings were not copied ahead - {str(e)[:200]}; the first start copies them")
        try: _start_ahead()
        except Exception as e: logger.info(f"no start was made ahead as the agents' user - {str(e)[:200]}; the first agent's start is the first")
    threading.Thread(target=go, daemon=True, name='wall-settings').start()

# ...AND SO IS THE FIRST START AS THE AGENTS' USER (a replayed task, 2026-12-09: a Codex start sat ~10.7 s in the wall's own start, a blank
# wait): the first one after a launch pays what only a first one does - Windows' sign-in service woken, the user's profile read off the disk,
# its desktop made, the wall's first look at every place. The launch makes one of nothing, by the road every agent starts on, once the wall
# is on his folders (never beside build's walk of them), so the first agent's start is a second one
def _start_ahead():
    if sandbox.platform() != 'win': return
    from . import sandbox_win, spawn
    while sandbox_win._BUILD.locked(): time.sleep(1)
    spawn.agent([os.environ.get('COMSPEC', 'cmd.exe'), '/c', 'exit']).wait(60)

# --- his MCP servers that need what the wall keeps from them

_LOCAL = re.compile(r'\w+://(localhost|127\.[\d.]+|\[::1\])(?=[:/]|$)', re.I)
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
    if sys.platform == 'linux' and isinstance(server, dict) and _LOCAL.match(str(server.get('url') or '')): return True        # ...a local port of his: not in its network (sandbox_linux)
    text = json.dumps(server).replace('\\\\', '/').lower()
    return bool(_his_places().search(text)) or any(not strict_ok(a or b) for a, b in _VAR.findall(json.dumps(server)))

def ai_urls() -> list:
    "Where his own settings say his AI answers: Claude's base url, and the provider his Codex runs on."
    try: cl = (json.loads((_claude() / 'settings.json').read_text(encoding='utf-8')).get('env') or {}).get('ANTHROPIC_BASE_URL')
    except (OSError, ValueError, AttributeError): cl = ''
    try:
        d = tomllib.loads((_codex() / 'config.toml').read_text(encoding='utf-8')); p = d.get('model_provider')
        cx = ((d.get('model_providers') or {}).get(p) or {}).get('base_url') or {'ollama': 'http://localhost:11434', 'lmstudio': 'http://localhost:1234'}.get(p)
    except (OSError, ValueError, AttributeError): cx = ''
    return [u for u in (cl, cx) if u]

def broken() -> list:
    "His MCP servers that may not work inside the wall - by name: each that reaches for what the wall keeps from it, or whose key stays out."
    from .remotemcp import type_of
    try: cl = json.loads(_claude_json().read_text(encoding='utf-8')).get('mcpServers') or {}
    except (OSError, ValueError): cl = {}
    try: cx = tomllib.loads((_codex() / 'config.toml').read_text(encoding='utf-8')).get('mcp_servers') or {}
    except (OSError, ValueError): cx = {}
    return sorted({n for n, s in [*cl.items(), *cx.items()] if not type_of(n) and (needs_his(s) or carries_secret(s))})

# --- the card, and the press

def card() -> dict:
    "The AI CLI agents card's one line about the wall, and its press ('Set up' or none). Reads only: the wall as last looked at."
    if not sandbox.platform(): return {'walled': False, 'line': sandbox.why_not(), 'press': ''}
    if (why := sandbox.why_not()) is None: return {'walled': False, 'line': 'looking at the wall agents run in', 'press': ''}
    if why: return {'walled': False, 'line': why, 'press': 'Set up'}
    if (b := sandbox.building()): return {'walled': False, 'line': b, 'press': '', 'building': True}
    b = broken()
    return {'walled': True, 'press': '', 'broken': b,
            'line': 'agents are walled in' + (f' - {o}' if (o := sandbox.opening()) else '')
                    + (f" - these MCP servers of yours may not work inside it: {', '.join(b)}" if b else '')}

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
        return 'the permission Windows asked for was not given' if ctypes.GetLastError() == 1223 else f'the setup could not start ({ctypes.FormatError()})'
    k, rc = ctypes.windll.kernel32, w.DWORD()
    k.WaitForSingleObject(e.hProcess, 0xFFFFFFFF); k.GetExitCodeProcess(e.hProcess, ctypes.byref(rc)); k.CloseHandle(e.hProcess)
    return '' if rc.value == 0 else f'the setup stopped with code {rc.value}'

def set_up(store=None) -> dict:
    """His Set up press, and the installer's (main): the agent home and his settings in it, on Windows the install behind the one admin
    prompt, the folders he let agents into opened again (a user made anew is a new SID); on Linux, the look again once he installed what was
    missing - then every start that waited is tried. -> card()"""
    p = sandbox.platform()
    if not p: return card()
    sandbox.agent_home().mkdir(parents=True, exist_ok=True); sync()
    if p == 'win' and (why := _elevate(win_install())): return {**card(), 'error': why}
    if (why := sandbox.why_not(fresh=True)): return {**card(), 'error': why}
    if store is not None: build(store) if p == 'win' else ready_again(store)
    return card()

def build(store):
    """The wall put on his folders in the background where it is missing (at Set up and at every launch), then the folders he let agents into
    opened again (a user made anew is a new SID) and every start that waited for it tried."""
    if not _acl(): return
    from . import sandbox_win
    def after():
        for f, w in folders(store).items():
            try: _open(f, w == 'write')
            except OSError as e: logger.warning(f'the wall was not opened again for {f} - {e}')
        ready_again(store)
    sandbox_win.build(then=after)

def main() -> int:
    """`Taskuary.exe -m taskuary.sandboxsetup`: the installer's last step (installer/taskuary.iss) - Set up, where the wall is not up yet. Always
    0: a declined admin prompt leaves the install whole, and the app asks again at the first agent start. It says what it does as it goes, one
    line each, which the installer shows on its bar (the owner, 2026-12-21: "Need to tell and show user what you are doing"): `step <words>`,
    `progress <done> <of> <place>`."""
    if sandbox.platform() == 'win' and sandbox.why_not(fresh=True):
        print("step Windows is asking for your permission - press Yes", flush=True)
        print(set_up().get('error') or 'agents are walled in', flush=True)
    # ...AND THE WALL ON HIS FOLDERS NOW, while the installer waits (the owner, 2026-12-21: "if you need something to be done put in the
    # startup. never ever kill the most basic functionality"): left to the first launch, a fresh install's Sign in to Claude met it 0 of 24 done
    if _acl():
        from . import sandbox_win
        if sandbox_win.build(background=False, rest=False):
            print('step Keeping your private folders private', flush=True)
            said = None
            while sandbox_win._BUILD.locked():
                b = sandbox.BUILD
                if b['of'] and (now := (b['of'] - b['left'], b['of'], b.get('at') or '')) != said: print(f'progress {now[0]} {now[1]} {now[2]}', flush=True); said = now
                time.sleep(0.3)
            print('step Your private folders are private', flush=True)
    return 0

# --- the folders he let agents into, for good

FOLDERS = 'wall_folders'               # setting: {folder: 'read' | 'write'} - his yes to a folder, kept for every agent from then on

def folders(store) -> dict:
    try: got = json.loads(store.get_setting(FOLDERS) or '{}')
    except Exception: return {}
    return got if isinstance(got, dict) else {}

def _norm(f) -> str: return os.path.normcase(os.path.realpath(os.path.expanduser(str(f))))

def walled_off(folder) -> str:
    "The fact where `folder` is inside what the wall keeps from every agent (sandbox.denied) - no yes opens it - else ''."
    f = _norm(folder)
    if (d := next((d for d in sandbox.denied() if f == _norm(d) or f.startswith(_norm(d).rstrip('\\/') + os.sep)), None)):
        return f"{folder} is inside {d}, which the wall keeps from every agent - where sign-ins are kept and Taskuary's own data are never opened, not even on a yes"
    return ''

def _acl() -> bool: return sandbox.on() and sandbox.platform() == 'win' and sandbox.why_not(fresh=True) == ''

def _open(folder: str, write: bool):
    "The wall opened for `folder` where it is a Windows ACL (an ACE for the agents' user, inherited); macOS and Linux allow what they do not deny."
    if _acl(): from . import sandbox_win; sandbox_win.grant(folder, write)

def let_in(store, folder: str, write: bool = False, actor: str = 'owner'):
    """His yes to an agent's folder card (shellgate.perform), kept: every agent may read - or write - `folder` from then on, the wall opened for
    it. ValueError, with the fact, for a folder the wall keeps from every agent."""
    if (why := walled_off(folder)): raise ValueError(why)
    f, allx = os.path.realpath(os.path.expanduser(str(folder))), folders(store)
    if allx.get(f) == 'write' or allx.get(f) == ('write' if write else 'read'): return
    _open(f, write)
    allx[f] = 'write' if write else 'read'
    store.set_setting(FOLDERS, json.dumps(allx), actor)
    store.audit('setting', 0, 'wall_folder_let_in', actor, detail={'folder': f, 'write': write})

def allow_folder(store, path, access, actor):
    folder = os.path.expanduser(path.strip())
    if access not in ('read', 'write') or not os.path.isabs(folder) or not os.path.isdir(folder):
        raise ValueError('Choose an existing folder by its full path and a valid access level.')
    folder = os.path.realpath(folder)
    if os.path.dirname(folder) == folder or any(_norm(d).startswith(_norm(folder) + os.sep) for d in sandbox.denied()):
        raise ValueError('Choose a smaller folder that does not contain protected locations.')
    if folders(store).get(folder) == 'write' and access == 'read':
        raise ValueError('Remove the existing write permission before adding read-only access.')
    let_in(store, folder, access == 'write', actor)


def folder_list(store) -> list:
    "[{kind: 'wall_folder', key, label, via}] - for Settings -> Agent permissions, beside the rest of what he let agents do."
    return [{'kind': 'wall_folder', 'key': {'folder': f}, 'label': f, 'via': f"your yes - every agent may {'read and write' if w == 'write' else 'read'} it"}
            for f, w in folders(store).items()]

def take_back(store, key: dict, actor: str = 'owner') -> bool:
    "His one press: the folder's ACE off and its yes forgotten - the next agent that needs it asks again."
    allx, f = folders(store), str((key or {}).get('folder') or '')
    if f not in allx: return False
    if _acl() and os.path.lexists(f): from . import sandbox_win; sandbox_win.revoke(f)
    del allx[f]
    store.set_setting(FOLDERS, json.dumps(allx), actor)
    store.audit('setting', 0, 'wall_folder_taken_back', actor, detail={'folder': f})
    return True

# --- the start a wall holds

def held(e) -> str:
    "The one line for a start that waits for the wall (sandbox.WallError behind `e`) - '' for any other failure."
    from .general import _chain
    w = next((str(x).rstrip('.') for x in _chain(e) if isinstance(x, sandbox.WallError)), None)
    if w and sandbox.building(): return f"{w[:1].upper()}{w[1:]} - the agent starts by itself once it is done"
    return f"{w[:1].upper()}{w[1:]} - press Set up on Setup's {STEP} step: the agent starts once its wall is up" if w else ''

def waits() -> bool:
    "Does every agent start here wait for Setup's Agent sandbox step now? (a wall can be built here, and is not up)"
    return sandbox.on() and bool(sandbox.why_not())

def ready_again(store):
    "The wall is up - at his Set up, or found up at a launch: every start that waited for it, a chat's and a coding session's alike, is due now (general.setup_ready)."
    from . import general
    WAITING.clear(); general.setup_ready(store, lambda on: on == general.WALL)

if __name__ == '__main__': sys.exit(main())
