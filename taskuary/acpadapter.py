"""THE AGENT CONNECTOR: claude and codex speak ACP only through an npm adapter (clis.ADAPTERS), installed beside the CLI, never bundled.

"will the adapters get installed when you set up claude code cli tool in the card section. we need to do that. it does not have to be
built in no?" (the owner, 2026-11-06). Without it every agent start ran `npx -y <pkg>` - about 2.3 s more a start, and a download the
first time - and with no Node at all the argv road answered. So the CLI's own install takes one more step, `npm install -g` of the PINNED
package; a card whose CLI is already here says whether the connector is, in one quiet line with its own press; and a global copy of any
other version is never what runs (`runs_pinned`): a stale one left by an older release would speak a protocol this one no longer does.

WHAT IS INSTALLED is npm's own answer (`npm ls -g --depth=0 --json`), kept: a second-long spawn is no part of drawing a page. A read
never waits for it - the card says `checking` while it is read behind (the replay on his data, 2026-12-09: Connections waited 4-20 s on a
first `npm ls -g` inside its request) - a stale answer is served while a fresh one is read, and an install through here asks it again.
"""
import json, os, threading, time
from pathlib import Path

from loguru import logger

from . import clis, pathcache, spawn

TTL = 600
STEP = 'Installing the agent connector…'
_LS = {'at': 0.0, 'pkgs': None, 'reading': None}       # reading: the Event of the read under way, one at a time
CHECKING = object()               # npm is here, its answer not read yet: a read never waits for it
_LOCK = threading.Lock()
_BUSY = set()                     # the CLIs whose connector is installing right now, on whichever road


def row(name: str) -> dict: return clis.ADAPTERS.get(name) or {}
def split(pkg: str) -> tuple: return tuple(pkg.rsplit('@', 1))          # '@scope/x@1.2.3' -> ('@scope/x', '1.2.3')
def forget() -> None: _LS.update(at=0.0, pkgs=None)


def _ver(v: str) -> tuple:
    try: return tuple(int(x) for x in str(v).split('-')[0].split('.'))
    except ValueError: return ()


def _read(exe: str) -> dict:
    try:
        r = spawn.run([exe, 'ls', '-g', '--depth=0', '--json'], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
        deps = json.loads(r.stdout or '{}').get('dependencies') or {}       # npm ls exits 1 over any extraneous package, and still answers
        return {k: str(v.get('version') or '') for k, v in deps.items() if isinstance(v, dict)}
    except Exception as e:
        logger.warning(f'npm ls -g did not answer: {e}'); return {}


def _fill(exe: str, ev: threading.Event):
    try: _LS.update(pkgs=_read(exe), at=time.time())
    finally: _LS['reading'] = None; ev.set()


def installed(refresh: bool = False, wait: bool = True) -> dict | None:
    """{package: version} npm has installed globally, or None when this machine has no npm. Kept: past TTL the old answer is served while
    a thread reads the new one. Nothing known yet: `wait` reads it (or waits out the read under way), else CHECKING at once while a thread
    reads it; `refresh` (an install) reads it now. One read at a time."""
    from .cliinstall import npm
    exe = npm()
    if not exe: return None
    if refresh:
        _LS.update(pkgs=_read(exe), at=time.time()); return _LS['pkgs']
    with _LOCK:
        have, ev = _LS['pkgs'], _LS['reading']
        if have is not None and time.time() - _LS['at'] <= TTL: return have
        new = ev is None
        if new: ev = _LS['reading'] = threading.Event()
    here = new and have is None and wait                 # ...nothing known and the caller waits: read on its own thread
    if here: _fill(exe, ev)
    elif new: threading.Thread(target=lambda: _fill(exe, ev), daemon=True, name='npm-ls').start()
    if have is not None: return have
    if not wait: return CHECKING
    ev.wait(70)
    return _LS['pkgs'] if _LS['pkgs'] is not None else {}


def state(name: str, refresh: bool = False, busy: bool = True, wait: bool = False) -> dict:
    """The card's line: {pkg, want, have, status} - installed | update (an older one is here) | other (some other version) | missing |
    no_npm | installing | checking (npm's answer is being read: a read never waits for it, unless `wait`). {} for a CLI that needs none."""
    ad = row(name)
    if not ad: return {}
    pkg, want = split(ad['pkg'])
    out = {'pkg': pkg, 'want': want, 'have': ''}
    if busy and name in _BUSY: return {**out, 'status': 'installing'}
    if kept(ad): return {**out, 'have': want, 'status': 'installed'}       # ...Taskuary's own copy runs: no npx, whatever npm holds
    got = installed(refresh, wait=wait)
    if got is None: return {**out, 'status': 'no_npm'}
    if got is CHECKING: return {**out, 'status': 'checking'}
    have = got.get(pkg, '')
    st = 'installed' if have == want else 'missing' if not have else 'update' if _ver(have) < _ver(want) else 'other'
    return {**out, 'have': have, 'status': st}


def _beside(exe: str, pkg: str):
    """The version of the package this launcher runs, off its own package.json: npm's Windows shim sits beside node_modules, a posix
    link resolves into the package itself. None when neither is found."""
    p = Path(exe)
    dirs = [p.parent / 'node_modules' / pkg, p.parent.parent / 'lib' / 'node_modules' / pkg]
    try: dirs += list(Path(os.path.realpath(exe)).parents)[:6]
    except OSError: pass
    for d in dirs:
        try: j = json.loads((d / 'package.json').read_text(encoding='utf-8'))
        except (OSError, ValueError): continue
        if j.get('name') == pkg: return str(j.get('version') or '')
    return None


def runs_pinned(ad: dict, exe: str) -> bool:
    "Whether the adapter launcher at `exe` is the pinned version - read beside it, npm's own list when that cannot be found."
    pkg, want = split(ad['pkg'])
    v = _beside(exe, pkg)
    return (v if v is not None else (installed() or {}).get(pkg, '')) == want


def install(name: str, runner=None) -> dict:
    """`npm install -g` the pinned connector: one step of the CLI's install, or the card's own press. {..state, said}. It never fails
    the CLI's own install - an npm that failed still starts agents through npx; with no npm they wait on Node (agents.adapter_missing)."""
    from . import cliinstall
    ad = row(name)
    if not ad: return {}
    pkg, want = split(ad['pkg'])
    def say(t):
        if hasattr(runner, 'message'):
            try: runner.message(t)
            except RuntimeError: pass
        return t
    st = state(name, refresh=True, busy=False)
    if st['status'] == 'installed': return {**st, 'said': say(f'The agent connector ({pkg} {want}) is already installed.')}
    if st['status'] == 'no_npm':
        return {**st, 'said': say("npm is not on this machine, so the agent connector was not installed - and this CLI's agents start only "
                                  'through it. Install Node.js (nodejs.org), then press Install connector on its card.')}
    say(STEP)
    _BUSY.add(name)
    try: rc, _out = (runner or cliinstall._run)(cliinstall.npm_install(ad['pkg']), timeout=600)
    except Exception as e: rc = str(e)
    finally: _BUSY.discard(name); forget(); pathcache.forget()
    st = state(name, refresh=True, busy=False)
    if st['status'] == 'installed': return {**st, 'said': say(f'Agent connector {want} installed - agents start faster now.')}
    logger.warning(f'{name}: the agent connector did not install ({rc})')
    return {**st, 'said': say(f'The agent connector did not install (npm: {rc if isinstance(rc, str) else f"exited {rc}"}). '
                              'Agents still work without it, a little slower to start.')}


def start(name: str) -> bool:
    """Install it in the background, for the Set it up press: the CLI's own setup has the pane, and the card's line says this one."""
    if name in _BUSY or state(name, wait=True).get('status') not in ('missing', 'update', 'other'): return False
    _BUSY.add(name)
    def work():
        try: install(name)
        except Exception as e: logger.warning(f'{name}: the agent connector did not install - {e}')
        finally: _BUSY.discard(name)
    threading.Thread(target=work, daemon=True, name=f'connector-{name}').start()
    return True


# TASKUARY'S OWN COPY (the speed round, 2026-11-20: a quick reply's agent spent 4-9 s of its start in `npx -y` resolving the adapter,
# against ~1 s from an installed one - on every task, as nobody had pressed the card's line). Where the owner's npm has no pinned global,
# the pinned adapter is fetched once, behind the first agent's start, into Taskuary's own folder - as its browser is (browserruntime) -
# and every start after runs it directly. The owner's global npm is never touched, and the card's own install still works as before.
def _kept_dir(ad: dict) -> Path:
    from . import config
    pkg, want = split(ad['pkg'])
    return config.home() / 'connectors' / f"{pkg.lstrip('@').replace('/', '-')}-{want}"


def kept(ad: dict) -> str:
    "The launcher of Taskuary's own pinned copy of this adapter - '' until one is there, whole, at the pinned version."
    pkg, want = split(ad['pkg'])
    d = _kept_dir(ad) / 'node_modules'
    exe = d / '.bin' / (ad['bin'] + ('.cmd' if os.name == 'nt' else ''))
    try: ok = exe.is_file() and json.loads((d / pkg / 'package.json').read_text(encoding='utf-8')).get('version') == want
    except (OSError, ValueError): ok = False
    return str(exe) if ok else ''


_TRIED, _FETCHING = set(), {}            # _FETCHING: package -> the Event set once its fetch is over, landed or not
WAIT = 120                               # ...how long a start waits on a fetch on its way before it goes through npx after all


def fetching(ad: dict) -> bool: return ad.get('pkg') in _FETCHING         # ...Taskuary's own copy of this adapter is on its way now


def kept_soon(ad: dict, wait: float = None) -> str:
    """The kept copy's launcher, waiting on a fetch that is on its way - '' with none going, or one that failed or outran `wait`.
    ONE DOWNLOAD, NEVER TWO (the real loop, 2026-12-09: a first Claude start ran npx beside the fetch of the same package - each slowed the
    other, the start's connect 50-60 s and the fetch three to four minutes, where the fetch alone landed in under one)."""
    if (ev := _FETCHING.get(ad.get('pkg'))) is not None: ev.wait(WAIT if wait is None else wait)
    return kept(ad)


def keep_soon(ad: dict, runner=None) -> bool:
    """Fetch the pinned adapter into Taskuary's own folder in the background - once a run of the app, never twice at a time. True when it
    started. With no npm, or a fetch that failed, agents go on starting through npx as before; the log says why once."""
    from .cliinstall import npm
    pkg = ad['pkg']
    if pkg in _TRIED or kept(ad) or not (exe := npm()): return False
    _TRIED.add(pkg); _FETCHING[pkg] = ev = threading.Event()
    d = _kept_dir(ad)
    def work():
        try:
            d.mkdir(parents=True, exist_ok=True)
            rc, said = (runner or _fetch)([exe, 'install', '--prefix', str(d), '--include=optional', '--prefer-offline', '--no-audit', '--no-fund', pkg])
            if kept(ad): logger.info(f'agent connector {pkg} kept at {d} - agents start without npx from now on')
            else: logger.warning(f'agent connector {pkg} was not fetched (npm exited {rc}): {str(said)[-300:]} - agents start through npx')
        except Exception as e: logger.warning(f'agent connector {pkg} was not fetched - {e}; agents start through npx')
        finally: _FETCHING.pop(pkg, None); ev.set()
    threading.Thread(target=work, daemon=True, name=f'connector-keep-{split(pkg)[0]}').start()
    return True


def _fetch(cmd: list) -> tuple:
    from . import cliinstall
    return cliinstall._run(cmd, timeout=600)
