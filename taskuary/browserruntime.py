"""A browser of Taskuary's own, for the agents: agent-browser's official program and the Chrome it drives, fetched on first need into
the data folder. No Node, no npm, no terminal, no administrator - the way an app brings its runtime along (noderuntime.py is its twin).

An agent on an API card answered a task that needed a website with "the agent browser is not set up on this computer - set it up under
Connections" and, told yes, sent the owner to a tools card that prints `npm install -g agent-browser` (the owner, 2026-11-09: "it asks
for cli tool why?? we have an AI connected to run it"). The AI was never the problem: the browser is a program on this computer, and
nothing but a person at a terminal ever put it there. Now Taskuary does - the owner's own agent-browser on PATH is used before this one.

The program is one native file per platform: the GitHub release asset, byte for byte the file inside that platform's npm package. Both sources are tried - a company firewall often lets one through and not the other - and either is kept only when
its sha256 is the one pinned here. Chrome is agent-browser's own `install` (Chrome for Testing, into its own folder).
"""
import functools, hashlib, io, json, os, platform, subprocess, tarfile, threading, time
from pathlib import Path
from loguru import logger

VERSION = '0.45.1'                          # sha256 of each release asset (github.com/vercel-labs/agent-browser/releases/tag/v<VERSION>)
SHA256 = {'win32-x64.exe': 'a90d64f8b010b0fcba570b4835ccbf8e5b6ca3b0ac9bc325ecb03fa96b19fa29',
          'linux-x64': '02a8212b11c45807eea77cee4dd3cd394f5b7574106d3b7f9d289fc23b934603',
          'linux-arm64': 'dfb777dc8730ed24ddbb9f832265307d3027c302660a04bd6c83f60fc7dc78c3',
          'linux-musl-x64': '34c35e3092926ac095dc36a1772980463a1d10012d2a93699bc253869b013a55',
          'linux-musl-arm64': 'e3557e14509dcdb6cbdc18d8c740a1dd95470e185d54ee555aea28c2164d8c5d',
          'darwin-arm64': '2d066f18d715ef7e89eb5bd4026cd2a266e9532c9e1dcd07fe018bdf87183fc7',
          'darwin-x64': '8bedfd15ffc822f171ea835272d2afb0524489ecbf1204ea4d52d8c8dcf17e7b'}
GITHUB = 'https://github.com/vercel-labs/agent-browser/releases/download'
NPM = 'https://registry.npmjs.org/@agent-browser'
PACKAGE = {'win32-x64.exe': 'cli-win32-x64-msvc', 'linux-x64': 'cli-linux-x64-gnu', 'linux-arm64': 'cli-linux-arm64-gnu', 'linux-musl-x64': 'cli-linux-x64-musl',
           'linux-musl-arm64': 'cli-linux-arm64-musl', 'darwin-arm64': 'cli-darwin-arm64', 'darwin-x64': 'cli-darwin-x64'}      # one npm package a platform since 0.43
CHROME_WAIT = 900                           # Chrome is ~170 MB; a slow line still gets there
RETRY = 60                                  # a background try that failed is not made again within this: one a turn, not one a keystroke
BLOCKED = 'check the internet connection, a VPN, or a company firewall'


def home() -> Path:
    from . import config
    return config.home() / 'browser'


def asset(system: str = None, machine: str = None, libc: str = None) -> str:
    "This computer's build, e.g. 'win32-x64.exe'; '' where agent-browser ships none."
    s, m = (system or platform.system()).lower(), (machine or platform.machine()).lower()
    arch = 'arm64' if m in ('arm64', 'aarch64') else 'x64' if m in ('amd64', 'x86_64', 'x64') else ''
    if not arch: return ''
    if s == 'windows': return 'win32-x64.exe'            # no arm64 build: Windows on ARM runs the x64 one
    if s == 'darwin': return f'darwin-{arch}'
    if s != 'linux': return ''
    musl = (libc if libc is not None else platform.libc_ver()[0]) != 'glibc'
    return f"linux-{'musl-' if musl else ''}{arch}"


def _dir() -> Path: return home() / VERSION               # a pin bump is a new folder, so the old program is never mistaken for the new
def _exe() -> Path: return _dir() / ('agent-browser.exe' if os.name == 'nt' else 'agent-browser')
def find() -> str:
    "Our agent-browser, when it has been fetched; else ''."
    return str(_exe()) if _exe().is_file() else ''
def mine(p) -> bool:
    "Is this program path the one Taskuary fetched (and not the owner's own install)?"
    try: return Path(p).resolve().is_relative_to(home().resolve())
    except (OSError, ValueError): return False
def chrome() -> bool:
    "Is there a Chrome for it to drive: the owner's own (AGENT_BROWSER_EXECUTABLE_PATH), one agent-browser installed, or one we just did?"
    from . import browserview
    own = os.environ.get('AGENT_BROWSER_EXECUTABLE_PATH') or ''
    return bool(own and os.path.isfile(own)) or any((browserview.home() / 'browsers').glob('chrome-*')) or (_dir() / '.chrome').is_file()
# HIS OWN INSTALL IS USED UNTIL IT IS OLDER THAN THE ONE TASKUARY SHIPS (the owner, 2026-12-31: "whenever we do update we should include browser tools
# update"): an `npm install -g` from months ago stood in front of every newer pin for good. Read off npm's own package file beside the launcher, never by running it
def behind(own: str) -> bool:
    "Is the owner's own agent-browser at `own` older than the pinned one? False where its version cannot be read: it is left in use."
    p = Path(own or '')
    for pkg in (p.parent / 'node_modules' / 'agent-browser' / 'package.json', p.resolve().parents[1] / 'package.json' if own else p):
        try: d = json.loads(pkg.read_text(encoding='utf-8'))
        except (OSError, ValueError): continue
        if d.get('name') != 'agent-browser': continue
        try: return tuple(int(x) for x in str(d['version']).split('-')[0].split('.')) < tuple(int(x) for x in VERSION.split('.'))
        except (KeyError, ValueError): return False
    return False
# ...one program for as long as Taskuary runs: a command from another version than the browser it opened shuts that browser down
@functools.lru_cache(maxsize=None)
def instead(own: str) -> str:
    "Taskuary's own program where the owner's at `own` is older and ours is here, else ''. Not here yet: fetched behind this, for the next start."
    if not behind(own): return ''
    if not (mine_ := find()): threading.Thread(target=_newer, daemon=True, name='browser-newer').start()
    return mine_
def _newer():
    try: can() and fetch()
    except RuntimeError as e: logger.info(f'browser: the newer one was not fetched - {e}')
def whole() -> bool: return bool(find()) and chrome()
def can() -> bool:
    "Can Taskuary set the browser up itself here? A test never downloads one."
    from . import config
    return bool(asset()) and not config._under_test()


def on_path() -> None:
    """Our folder on this process's PATH (last, so the owner's own install wins; never the durable PATH): a CLI agent runs `agent-browser`
    by name in its own shell. Put there before the program exists, so a session started during the download finds it when it lands."""
    from . import cliinstall
    cliinstall.ensure_on_path(_dir(), persist=False)


def _pull(get, url: str, say, what: str) -> bytes:
    r = get(url); r.raise_for_status()
    total, buf, last = int(r.headers.get('content-length') or 0), io.BytesIO(), 0
    for chunk in r.iter_content(1 << 16):
        buf.write(chunk)
        mb = buf.tell() >> 20
        if mb >= last + 16: last = mb; say(f'Setting up the browser - downloading {what}, {mb} of {total >> 20} MB' if total else f'Setting up the browser - downloading {what}, {mb} MB')
    return buf.getvalue()


def _from_npm(blob: bytes, a: str) -> bytes:
    with tarfile.open(fileobj=io.BytesIO(blob), mode='r:gz') as t: return t.extractfile('package/bin/agent-browser' + ('.exe' if a.endswith('.exe') else '')).read()


def fetch(say=lambda s: None, get=None) -> str:
    """Download and check our agent-browser; its path. Raises RuntimeError with what went wrong, in words.
    `say` hears the progress; `get` stands in for requests.get in a test."""
    if (have := find()): return have
    a = asset()
    if not a: raise RuntimeError(f'agent-browser has no build for this computer ({platform.system()} {platform.machine()})')
    from . import config
    if get is None and config._under_test(): raise RuntimeError('a test does not download the browser')
    import requests
    get = get or (lambda url: requests.get(url, stream=True, timeout=(10, 60)))
    roads = [('npm', f'{NPM}/{PACKAGE[a]}/-/{PACKAGE[a]}-{VERSION}.tgz', lambda b: _from_npm(b, a))]
    roads.insert(0, ('GitHub', f'{GITHUB}/v{VERSION}/agent-browser-{a}', lambda b: b))
    # ...in the turn, where the program's own name is machinery (the overnight walk, 2026-11-11: "downloading agent-browser" in the chat)
    say('Setting up the browser - downloading its driver (one time)')
    said = []
    for name, url, pick in roads:
        try: blob = pick(_pull(get, url, say, 'its driver'))
        except (requests.RequestException, OSError, tarfile.TarError, KeyError, AttributeError) as e:
            said.append(f'{name}: {str(e)[:120]}'); continue
        if hashlib.sha256(blob).hexdigest() != SHA256[a]:
            said.append(f'{name}: the download did not match its published checksum, so it was thrown away'); continue
        try:
            _dir().mkdir(parents=True, exist_ok=True)
            tmp = _dir() / f'.fetch-{os.getpid()}'
            tmp.write_bytes(blob); tmp.chmod(0o755); os.replace(tmp, _exe())
        except OSError as e: raise RuntimeError(f'could not save agent-browser into {_dir()} ({e})')
        on_path()
        logger.info(f'browser: agent-browser {VERSION} set up at {_exe()} (from {name})')
        return str(_exe())
    raise RuntimeError(f"agent-browser could not be downloaded ({'; '.join(said)}) - {BLOCKED}")


def install_chrome(exe: str, say=lambda s: None, run=None) -> None:
    "The Chrome agent-browser drives, by its own `install`. Raises RuntimeError in words. `run` stands in for the subprocess in a test."
    if chrome(): return
    from . import config, spawn
    if run is None and config._under_test(): raise RuntimeError('a test does not download Chrome')
    run = run or (lambda cmd: spawn.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=CHROME_WAIT,
                                        stdin=subprocess.DEVNULL))
    say('Setting up the browser - downloading Chrome (one time, about 170 MB)')
    try: r = run([exe, 'install'])
    except subprocess.TimeoutExpired: raise RuntimeError(f'Chrome was still downloading after {CHROME_WAIT // 60} minutes and was stopped - {BLOCKED}')
    except OSError as e: raise RuntimeError(f'agent-browser could not be run to download Chrome ({e})')
    if r.returncode != 0:
        tail = ' '.join(((r.stderr or '') + ' ' + (r.stdout or '')).split())[-200:]
        raise RuntimeError(f"Chrome could not be downloaded ({tail or f'agent-browser install exited {r.returncode}'}) - {BLOCKED}")
    try: (_dir() / '.chrome').write_text(VERSION, encoding='utf-8')          # it said yes: believed, wherever a later version keeps its Chrome
    except OSError: pass


# ONE SET-UP AT A TIME, HEARD BY EVERYONE WAITING ON IT: a turn that needs the browser now joins the download a turn before it started
_LOCK, _HEAR, _STATE = threading.Lock(), [], {'line': '', 'failed': '', 'at': 0.0}


def _tell(s: str) -> None:
    _STATE['line'] = s
    for f in list(_HEAR):
        try: f(s)
        except Exception as e: logger.debug(f'browser: a listener did not take "{s}" - {e}')


def ensure(say=None, get=None, run=None) -> str:
    "The program's path once it AND its Chrome are here, fetching what is missing. Raises RuntimeError with the reason, in words."
    if say: _HEAR.append(say)
    try:
        if say and _LOCK.locked() and _STATE['line']: say(_STATE['line'])        # joined half way: where it is now
        with _LOCK:
            try:
                exe = fetch(_tell, get)
                install_chrome(exe, _tell, run)
            except RuntimeError as e: _STATE.update(failed=str(e), line=''); raise
            if _STATE['line']: _tell('The browser is set up')
            _STATE.update(failed='', line='')
            return exe
    finally:
        if say and say in _HEAR: _HEAR.remove(say)


def start() -> bool:
    "Set the browser up in the background - nothing if it is here, under way, or failed a moment ago. True when a try was started."
    if whole() or _LOCK.locked() or time.time() - _STATE['at'] < RETRY: return False
    _STATE['at'] = time.time()
    def go():
        try: ensure()
        except RuntimeError as e: logger.warning(f'browser: not set up - {e}')
    threading.Thread(target=go, daemon=True, name='browser-setup').start()
    return True
