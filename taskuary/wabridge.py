"""The WhatsApp bridge, managed by Taskuary: install its dependency if needed, start it detached,
know whether it is up.

The bridge is a Node server beside the app. Asking a person - or a coding agent - to run
`npm install && node bridge.mjs` in a shell went wrong in every way a long-running command can:
an agent ran it in the foreground and sat on it for five minutes (a server never returns),
`npm install` of Baileys took minutes with nothing on screen, and a closed terminal killed the
bridge. So the card has a button and the API has a verb: start() installs when node_modules is
missing, spawns `node bridge.mjs` detached with its output in a log, and state() says which phase
it is in. The bridge outlives the request and the browser tab; only the machine rebooting stops it.
"""
import json, os, re, secrets, shutil, subprocess, sys, threading, time
from datetime import datetime, timedelta
from pathlib import Path
from loguru import logger
from . import spawn

DIR = Path(__file__).resolve().parent / 'whatsapp'     # the bridge's code as shipped - never where it runs (run_dir)
LOG = None                                              # None: wa-bridge.log in run_dir(); a test points it elsewhere
CARRIED = ('wa-auth', 'node_modules')                   # what a bridge that ran from DIR leaves behind worth keeping
_STATE = {'phase': 'idle', 'detail': '', 'pid': None, 'at': 0.0}   # idle | installing | starting | running | failed
_LOCK = threading.Lock()


def state() -> dict: return {**_STATE, 'held': _SUP['held']}   # held: stopped on purpose - the card does not start it by itself


# Baileys logs every protocol frame it handles and the bridge appends all of it to one file. Nothing
# rotated it: on the owner's machine it reached 205 MB (2026-09-15). logs.py has given the app's own
# log rotation for a long time; loguru never sees this one, because a Node subprocess writes it.
LOG_KEEP_DAYS, LOG_MAX_BYTES = 3, 25 * 1024 * 1024
LOG_RAN_KEY = 'wa_log_trimmed_at'


def _stamp(value):
    try: return datetime.strptime(str(value)[:19], '%Y-%m-%d %H:%M:%S')
    except (TypeError, ValueError): return None


def trim_log(store, now: datetime = None) -> dict | None:
    """Empty the bridge's log once it is big, or a few days old. Looked at once a day, like retention.

    TRUNCATED IN PLACE, never renamed or deleted: the running bridge holds this file open in append
    mode, and on Windows a held-open file cannot be moved. An append handle always writes at the end,
    so the bridge keeps logging across the truncation without noticing.
    """
    now, LOG = now or datetime.now(), log()
    if not LOG.exists(): return None
    last = str(store.get_setting(LOG_RAN_KEY) or '')
    if last[:10] == now.strftime('%Y-%m-%d'): return None          # already looked today
    size = LOG.stat().st_size
    since = _stamp(last)
    aged = bool(last) and (since is None or since <= now - timedelta(days=LOG_KEEP_DAYS))
    trimmed = size > LOG_MAX_BYTES or aged
    if trimmed:
        try:
            with open(LOG, 'r+b') as f: f.truncate(0)
            logger.info(f'whatsapp bridge log: emptied {size / 1e6:.1f} MB')
        except OSError as e:
            logger.debug(f'could not empty the bridge log: {e}')
            trimmed = False
    store.set_setting(LOG_RAN_KEY, now.strftime('%Y-%m-%d %H:%M:%S'), 'wabridge')
    return {'trimmed': trimmed, 'bytes': size}


def run_dir() -> Path:
    """Where the bridge runs: <home>/whatsapp. Never the package folder - the one-file exe unpacks the package
    into a fresh %TEMP%\\_MEIxxxx on every launch and deletes it on exit, and the bridge keeps its pairing
    (wa-auth), its media and its node_modules in the folder it runs in. So every launch of the exe began unpaired
    behind a minutes-long npm install, and a bridge that outlived the app had its keys deleted from under it - the
    chats the owner picked stopped arriving (TQ-1157)."""
    from . import config
    return config.home() / 'whatsapp'


def log() -> Path: return LOG or run_dir() / 'wa-bridge.log'


def _shipped(d: Path) -> dict:
    return {p.name: p for p in [*d.glob('*.mjs'), d / 'package.json'] if p.is_file() and not p.name.endswith('.test.mjs')}


def stage(carry: bool = True) -> Path:
    """Bring run_dir() up to the shipped code - only what changed; and a .mjs no longer shipped goes, or the bridge's
    own fingerprint (bridge.mjs CODE) would never match code() and every launch would restart it. A pairing and an
    install made in the package folder before the bridge moved are carried over once, so nobody pairs again for it."""
    run = run_dir(); run.mkdir(parents=True, exist_ok=True)
    src,have = _shipped(DIR),_shipped(run)
    for n,p in src.items():
        if n not in have or have[n].read_bytes() != p.read_bytes(): shutil.copyfile(p, run / n)
    for n in set(have) - set(src): have[n].unlink(missing_ok=True)
    # never from an exe: its package folder is a fresh extraction, and a pairing found there came from whoever built it
    # ...and ONCE: a home whose wa-auth the owner deleted to pair again ("logged out - delete ./wa-auth") must not get the
    # package folder's old pairing back on the next start. The mark is written once the home has its own copy, or nothing to copy.
    for n in CARRIED if carry and not getattr(sys, 'frozen', False) else ():
        mark = run / f'.carried-{n}'
        if mark.exists(): continue
        if (DIR / n).is_dir() and not (run / n).exists():
            try: shutil.copytree(DIR / n, run / n)
            except OSError as e:
                logger.warning(f'wa bridge: could not carry {n} over from {DIR}: {e}')
                shutil.rmtree(run / n, ignore_errors=True); continue
        mark.touch()
    return run


def _set(phase, detail='', pid=None):
    # a failed start said so only on the card: the app log - the one a bug report carries - had nothing (#278)
    if phase == 'failed': logger.warning(f'wa bridge could not start: {detail}')
    _STATE.update(phase=phase, detail=detail[:400], pid=pid, at=time.time())


def node() -> str:
    """The node binary, or ''. which() first; then the usual Windows homes, because a Taskuary
    started from a shortcut can have a PATH older than the Node install."""
    found = shutil.which('node')
    if found: return found
    for c in (Path(os.getenv('ProgramFiles', r'C:\Program Files')) / 'nodejs' / 'node.exe',
              Path(os.getenv('LOCALAPPDATA', '')) / 'Programs' / 'nodejs' / 'node.exe',
              Path(os.getenv('APPDATA', '')) / 'nvm' / 'current' / 'node.exe', Path('/usr/local/bin/node'), Path('/opt/homebrew/bin/node')):
        if str(c) not in ('node.exe', 'nodejs') and c.exists(): return str(c)
    from . import noderuntime
    return noderuntime.find()                  # the portable one Taskuary set up itself (noderuntime.fetch), when there is no other


def npm() -> str:
    """The npm beside the node found, else PATH's. A node found in its install folder when PATH is older than the install (node())
    left npm unfound, and the bare 'npm' run in its place failed as "[WinError 2] The system cannot find the file specified"."""
    n = node()
    if n and Path(n).is_absolute():
        for x in ('npm.cmd', 'npm'):
            if (Path(n).parent / x).is_file(): return str(Path(n).parent / x)
    return shutil.which('npm') or shutil.which('npm.cmd') or ''


def no_node() -> str:
    "What the card says when this computer has no Node and nothing was asked to set it up (an automatic restart)."
    return ('Node.js is not on this computer yet, and the WhatsApp bridge runs on it - press Start bridge and Taskuary sets it up '
            '(a one-time download from nodejs.org, no administrator needed)')


def _get_node() -> str:
    "Set up Taskuary's own portable Node (noderuntime) with the card showing the download; '' when node answers after, else why not."
    from . import noderuntime
    _set('installing', 'Setting up WhatsApp - downloading Node.js')
    try: noderuntime.fetch(say=lambda s: _set('installing', s))
    except Exception as e: return f'Node.js could not be set up: {e}'
    return '' if node() else f'Node.js was set up in {noderuntime.home()} but does not start - press Start bridge again'


def npm_why(out: str, run: Path = None) -> str:
    """npm's failure, in words that say what to do. Its last lines were shown as they were - on a client that was "An unknown git
    error occurred" and the path of a debug log (#278): Baileys fetches libsignal from GitHub through git, which an ordinary
    computer does not have (package.json now fetches that one as a plain download)."""
    t = str(out or '')
    if re.search(r'spawn git|unknown git error', t, re.I):
        return ('npm needed Git to fetch part of the bridge, and this computer has no Git. Update Taskuary (the bridge no longer needs it), '
                'or install Git from git-scm.com, then press Start bridge again')
    if re.search(r'ENOTFOUND|EAI_AGAIN|ETIMEDOUT|ECONNRESET|ECONNREFUSED|ENETUNREACH|CERT_|SELF_SIGNED|UNABLE_TO_GET_ISSUER|\b407\b', t):
        return ("could not download the bridge's dependency from registry.npmjs.org - check the internet connection, a VPN, or a company "
                'proxy or firewall that blocks npm, then press Start bridge again')
    if re.search(r'\b(EPERM|EACCES|EBUSY)\b', t):
        return (f'Windows refused npm a file in {run or run_dir()} (often antivirus, or a file held open) - close what holds it, '
                'then press Start bridge again')
    said = [m.group(1).strip() for l in t.splitlines() if (m := re.match(r'\s*npm (?:ERR!|error)(.*)', l)) and m.group(1).strip()
            and 'complete log' not in l]
    return 'npm install failed: ' + (' / '.join(said[-3:]) or t.strip()[-300:])


def _status() -> dict | None:
    """The running bridge's /status, or None when nothing answers. WITH the token: the bridge refuses /status
    without it, and a 401 read as "nothing running" launched a second copy that died on EADDRINUSE while the old
    one kept serving (2026-09-25 - the owner's poll never came, because the bridge answering was this morning's)."""
    import requests
    try: r = requests.get(f'http://127.0.0.1:{port()}/status', headers={'x-bridge-token': token()}, timeout=.75)
    except requests.RequestException: return None
    if r.status_code == 401: return {}                    # something answers on the port, just not to us
    try: return r.json() if r.status_code < 300 else None
    except ValueError: return {}


def _listening() -> bool:
    """Is Taskuary's managed local bridge already answering - THIS home's, by its token? The bridge is detached, so a
    Taskuary restart commonly finds the old process still healthy and must adopt it rather than
    launch a second copy that dies with EADDRINUSE. Another home's bridge on the port answers 401: not ours to adopt (start moves)."""
    return bool(_status())


def code() -> str:
    """The fingerprint of the bridge code on disk - the same bytes, the same order, the same hash the bridge reports
    as `code` in /status (bridge.mjs CODE)."""
    import hashlib
    files = sorted(p for p in DIR.glob('*.mjs') if not p.name.endswith('.test.mjs'))
    return hashlib.sha1(b''.join(p.read_bytes() for p in files)).hexdigest()[:12]


def stale() -> bool:
    """The bridge answering runs older code than is on disk (an update landed while it kept running)."""
    st = _status()
    return bool(st) and st.get('code') != code()          # ...ours, by its token: another home's bridge is never "stale" to this one


def wait_listening(secs: float) -> bool:
    """Give a just-launched bridge a moment to answer before anyone polls it."""
    end = time.time() + secs
    while time.time() < end:
        if _listening(): return True
        time.sleep(0.5)
    return False


_GRACE_OWED = False             # start_configured sets it: only a bridge THIS launch started or adopted is owed a grace
_GRACE_LOCK = threading.Lock()


def ready(secs: float = 8) -> bool:
    """Spend the launch grace for a just-started bridge - once per process, and never on the
    startup path.

    This wait used to sit in the FastAPI lifespan, which uvicorn will not accept a single
    connection until it yields: both launches on 2026-09-09 burned the full 8 seconds there, so
    the window was up in front of the owner saying "can't connect" for 18s. wait_listening has no
    side effect - it only delays whoever calls it - so the grace cannot move to a thread and
    still mean anything. It belongs to the WhatsApp poll (messengers.poll_whatsapp calls it), which
    is who it was always for: the first poll must not file a false "bridge not running".

    Owed only when start_configured launched or adopted a bridge. It used to be owed always, and the
    catch-up spent it ahead of ALL mail: with WhatsApp off - the default - every launch read nothing
    for 8 seconds, waiting on a bridge nobody had started. And a second poller is held behind the
    first one's wait: the old flag was set before the wait, so the chat clock sailed past while the
    catch-up waited and polled the bridge still coming up - the very false error the grace was for.
    """
    global _GRACE_OWED
    with _GRACE_LOCK:
        if not _GRACE_OWED: return True
        _GRACE_OWED = False      # a LAUNCH grace, spent whether or not it answered in time
        return wait_listening(secs)


def filter_policy(store, connector_id: int) -> dict:
    """The same allow-list used by Python ingestion, ready before Baileys receives offline messages.
    Without this launch-time copy, a restarted bridge could acknowledge its pending queue before
    the first poll had time to call /filter and lose messages from chats the owner did authorize.
    ONE POLICY, the launch's and the poll's (2026-12-01): they were two lists, and this one lacked the chats bound to an agent, so what
    waited for those at a restart was turned away before the poll re-stated the list. A '*' row is inert in both (messengers.WA_ALL)."""
    c = store.get_connector(int(connector_id)) or {}
    try: cfg = json.loads(c.get('ConfigJson') or '{}')
    except ValueError: cfg = {}
    from . import agentchannels
    exact = {str(s['Address']).strip() for s in store.list_sources() if s.get('Channel') == 'whatsapp'
             and int(s.get('ConnectorId') or connector_id) == int(connector_id) and s.get('Address')}
    exact |= {str(cfg.get(k) or '').strip() for k in ('notify_chat', 'assistant_chat')} | set(agentchannels.chats(store, 'whatsapp'))
    return {'allDirect': False, 'jids': sorted(exact - {'', '*'})}


def managed(c: dict) -> bool:
    """Is this WhatsApp card's bridge the one Taskuary runs on this machine? A non-default bridge URL is owner-managed:
    nothing here starts it, and no button offers to."""
    try: cfg = json.loads((c or {}).get('ConfigJson') or '{}')
    except ValueError: cfg = {}
    return _local(cfg.get('bridge_url'))


def _local(raw) -> bool:
    "The managed bridge's address - on its port now, or on 8977 where it was before Taskuary moved it off a taken port."
    return str(raw or '').strip().rstrip('/') in {'', *(f'http://{h}:{p}' for h in ('127.0.0.1', 'localhost') for p in {8977, port()})}


def bridge_url(raw='') -> str:
    "Where the poll finds the bridge: a card's own URL when it names another bridge; the managed one's current port otherwise."
    return f'http://127.0.0.1:{port()}' if _local(raw) else str(raw).strip().rstrip('/')


def start_configured(store) -> dict:
    """Start the managed bridge on app startup when WhatsApp is enabled.

    Every install has a seeded, inactive WhatsApp card, so existence alone is not configuration:
    Active is the owner's explicit on/off switch. A non-default bridge URL is owner-managed and
    must not cause this machine to launch another local bridge.
    """
    c = next((x for x in store.connectors_by_type('whatsapp') if x.get('Active')), None)
    if not c: return {'started': False, 'reason': 'WhatsApp is off'}
    if not managed(c):
        return {'started': False, 'reason': 'external bridge URL', 'connectorId': c['ConnectorId']}
    if _listening() and stale():
        # an update landed while the detached bridge kept running: adopt it and the new code never runs
        logger.info('wa bridge startup: the running bridge is older than the code on disk - restarting it')
        out = restart(filter_policy=filter_policy(store, c['ConnectorId']))
    elif _listening():
        _set('running', f'already listening on http://127.0.0.1:{port()}', pid_on_port())
        out = state()
    else:
        out = start(filter_policy=filter_policy(store, c['ConnectorId']))
    global _GRACE_OWED
    _GRACE_OWED = True           # this launch's bridge: the first poll gives it a moment (ready)
    logger.info(f'wa bridge startup: connector {c["ConnectorId"]}, {out.get("phase")}')
    return {**out, 'started': True, 'connectorId': c['ConnectorId']}


# THE INSTALLED BAILEYS IS THE PINNED ONE (2026-11-10). node_modules was installed once - when it was missing - and never again, so a
# bridge kept whatever "^6.7.0" meant on the day it was set up: an old 6.7.x, or 6.17.16, a stray release npm now marks as open to
# message spoofing. package.json pins exact versions (Baileys and libsignal by number); a home whose modules differ is
# reinstalled beside the running bridge, which keeps going until the new modules are complete. The pairing (wa-auth) is never touched.
UPDATE_SAY = "updating WhatsApp's connector…"
UPDATE_RETRY = 24 * 3600            # an update that failed is tried again a day later, not on every start


def _pins() -> dict:
    "The exact versions the shipped package.json names: {package: version}, an override by its exact version or, git-pinned, by its commit."
    try: pkg = json.loads((DIR / 'package.json').read_text(encoding='utf-8'))
    except (OSError, ValueError): return {}
    def exact(v): return str(v) if re.fullmatch(r'\d+\.\d+\.\d+', str(v)) else ''
    out = {k: v for k, v in (pkg.get('dependencies') or {}).items() if exact(v)}
    for k, v in (pkg.get('overrides') or {}).items():
        if not isinstance(v, str): continue
        if exact(v): out[k] = v
        elif m := re.search(r'\b[0-9a-f]{40}\b', v): out[k] = m.group(0)
    return out


def drift(run: Path) -> str:
    """What the installed modules hold that the pins do not - '@whiskeysockets/baileys 6.17.16, not 7.0.0' - or '' when they match.
    A version that cannot be read is not drift: npm's own install is the judge of a broken folder."""
    nm, said = run / 'node_modules', []
    try: lock = json.loads((nm / '.package-lock.json').read_text(encoding='utf-8')).get('packages') or {}
    except (OSError, ValueError, AttributeError): lock = {}
    for name, want in _pins().items():
        if len(want) == 40:                  # by commit: npm's record of where it fetched it from
            have = str((lock.get(f'node_modules/{name}') or {}).get('resolved') or '')
            if have and want not in have: said.append(f'{name} from another commit, not {want[:12]}')
            continue
        try: have = json.loads((nm / name / 'package.json').read_text(encoding='utf-8')).get('version')
        except (OSError, ValueError, AttributeError): continue
        if have and have != want: said.append(f'{name} {have}, not {want}')
    return '; '.join(said)


def _update_failed(run: Path) -> bool:
    "An update to these very pins failed within UPDATE_RETRY: the installed modules run, and nothing is said again."
    try: said = json.loads((run / '.update-failed').read_text(encoding='utf-8'))
    except (OSError, ValueError): return False
    return said.get('pins') == _pins() and time.time() - float(said.get('at') or 0) < UPDATE_RETRY


def _update(run: Path) -> str:
    """Install the pinned modules into run/.update, then swap them in - ending the bridge that runs on the old ones only once the
    new ones are complete. '' when done; else why, with the old modules in place and still running."""
    new, old = run / '.update', run / 'node_modules.old'
    def failed(why):
        shutil.rmtree(new, ignore_errors=True)
        try: (run / '.update-failed').write_text(json.dumps({'pins': _pins(), 'at': time.time(), 'why': why[:300]}), encoding='utf-8')
        except OSError: pass
        return why
    if not (npm_ := npm()): return failed('npm is missing beside Node')
    shutil.rmtree(new, ignore_errors=True); new.mkdir(parents=True)
    shutil.copyfile(run / 'package.json', new / 'package.json')
    env = {**os.environ, 'PATH': os.pathsep.join([str(Path(node()).parent), os.environ.get('PATH', '')])}
    try: r = spawn.run([npm_, 'install', '--no-audit', '--no-fund'], cwd=str(new), capture_output=True, text=True, timeout=900, shell=False,
                       env=env, encoding='utf-8', errors='replace')
    except Exception as e: return failed(str(e))
    if r.returncode != 0 or not (new / 'node_modules' / '@whiskeysockets').exists():
        return failed(npm_why((r.stderr or '') + (r.stdout or ''), new) if r.returncode else 'npm installed nothing')
    if (held := pid_on_port()) and _mine(held, _proc(held)):    # the bridge holding the old modules open: ended at the last moment
        _kill(held); _freed({held})
    shutil.rmtree(old, ignore_errors=True)
    try:
        (run / 'node_modules').rename(old)
        try: (new / 'node_modules').rename(run / 'node_modules')
        except OSError: old.rename(run / 'node_modules'); raise
    except OSError as e: return failed(f'could not swap the modules in: {e}')
    shutil.rmtree(old, ignore_errors=True); shutil.rmtree(new, ignore_errors=True)
    (run / '.update-failed').unlink(missing_ok=True)
    logger.info('wa bridge: its modules are the pinned versions now')
    return ''


def start(force_install: bool = False, wait: bool = False, filter_policy: dict = None, auto: bool = False, fetch_node: bool = True) -> dict:
    """Kick off install (if needed) + start on a worker thread and return at once; state() tells
    the rest. A second call while one runs is a no-op that reports the current phase. `wait` runs
    the work inline (tests, scripts) instead of on the thread. `auto`: the supervisor's own start, which
    keeps its count of starts in a row; any other start is somebody asking, and begins the count again.
    `fetch_node`: a computer without Node gets Taskuary's own portable one first (noderuntime) - not on the supervisor's
    automatic restarts, which would fetch it again after every failure."""
    if spawn.closing(): return {**state(), 'note': 'Taskuary is closing - the bridge starts with its next launch'}
    if not _LOCK.acquire(blocking=False): return {**state(), 'note': 'already in progress'}
    if not auto:
        with _SUP_LOCK: _SUP.update(tries=0, gave_up='', held=False)
    def work():
        try:
            if not node() and fetch_node and not auto and (why := _get_node()): _set('failed', why); return
            if not node(): _set('failed', no_node()); return
            if not DIR.exists():
                _set('failed', f'the bridge folder is missing ({DIR})'); return
            run,lg = stage(carry=not force_install),log()
            upd = ''
            if not force_install and (run / 'node_modules' / '@whiskeysockets').exists() and (d := drift(run)) and not _update_failed(run):
                _set('installing', UPDATE_SAY); logger.info(f'wa bridge: updating its modules to the pinned versions ({d})')
                if (why := _update(run)):
                    upd = f"could not update WhatsApp's connector ({why[:200]}) - the installed one keeps running; "
                    logger.warning(f'wa bridge: {upd[:-2]}')
            if force_install or not (run / 'node_modules' / '@whiskeysockets').exists():
                _set('installing', 'npm install - the bridge\'s dependency (Baileys) is a few minutes on a slow line')
                if not (npm_ := npm()):
                    _set('failed', f'npm is missing beside Node ({node()}) - the bridge installs its one dependency with it. Reinstall the '
                                   'Node.js LTS from nodejs.org (it brings npm), then press Start bridge again'); return
                # node's folder first on PATH: npm's install scripts call `node`, and a node found off PATH (node()) is not on it
                env = {**os.environ, 'PATH': os.pathsep.join([str(Path(node()).parent), os.environ.get('PATH', '')])}
                r = spawn.run([npm_, 'install', '--no-audit', '--no-fund'], cwd=str(run), capture_output=True, text=True, timeout=900, shell=False,
                              env=env, encoding='utf-8', errors='replace')
                if r.returncode != 0:
                    said = (r.stderr or '') + (r.stdout or '')
                    logger.warning(f'wa bridge: npm install exited {r.returncode}: {said[-600:]}')
                    _set('failed', npm_why(said, run)); return
            # WHO HOLDS THE PORT, before a launch (#269): a second copy only dies on EADDRINUSE - and it went on dying, Restart after
            # Restart, while an old bridge nobody recorded kept the port. Ours is replaced; a stranger is left alone and the bridge moves.
            held,note = pid_on_port(),upd
            # ...and ANOTHER HOME'S BRIDGE is not ours either (2026-11-16: a second Taskuary on the machine restarted the owner's): it keeps
            # its port, and this home's bridge moves to one of its own, saved in this home
            if held and not _mine(held, info := _proc(held)):
                # MOVED, NOT STUCK (owner, 2026-10-26): a program that is not provably a bridge of ours keeps its port, and the
                # bridge runs on a free one, saved so the poll and every later start look there. If that program is an old bridge
                # whose command line this machine would not show, the pairing lock (bridge.mjs wa-auth.lock) keeps the two apart.
                new = 0 if os.getenv('WA_BRIDGE_PORT') else _free_port(port())      # a port the owner pinned is theirs to change
                if not new: _set('failed', _in_use(held, info)); return
                note = f'port {port()} was taken by {_who(held, info)}; the bridge runs on {new} - '
                logger.info(f'wa bridge: {note[:-3]}'); _port_file().write_text(str(new), encoding='utf-8')
                held = 0
            if held:
                st = _status()
                if st and st.get('code') == code():
                    _set('running', note + f'already listening on http://127.0.0.1:{port()}', pid=held); return
                if st == {}: _set('failed', _in_use(held, info, token=False)); return
                logger.info(f'wa bridge: an old bridge (pid {held}) holds port {port()} without answering as this code - ending it first')
                _kill(held)
                if not _freed({held}): _set('failed', f'port {port()} is still held by an old WhatsApp bridge (pid {held}) that would not stop'); return
            kw = {'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP | getattr(subprocess, 'DETACHED_PROCESS', 0)} if os.name == 'nt' else {'start_new_session': True}
            env = {**os.environ, 'WA_BRIDGE_TOKEN': token(), 'WA_BRIDGE_PORT': str(port())}   # the bridge listens where we look
            if filter_policy is not None: env['WA_BRIDGE_FILTER'] = json.dumps(filter_policy, separators=(',', ':'))
            for again in (False, True):
                _set('starting', 'node bridge.mjs')
                out = open(lg, 'ab')
                # bare: detached, outlives us by design - so it must hold nothing of the exe's unpack folder (spawn's note)
                p = spawn.bare([node(), 'bridge.mjs'], cwd=str(run), stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                     env=env, outlive=True, **kw)
                _launched(p.pid)
                # until it answers or dies, not a fixed 2.5s: loading Baileys outlasts that on a cold Windows start, so a copy that died
                # on EADDRINUSE a moment later was already called running - the card's Start said yes and the bridge stayed down (#269)
                end = time.monotonic() + LAUNCH_SECS
                while p.poll() is None and not _listening() and time.monotonic() < end: time.sleep(.5)
                if p.poll() != 75: break
                # the pairing is claimed (bridge.mjs exits 75): once more if its claimant was provably ours and is ended, or is gone
                why = _unlock(run)
                if why: _set('failed', why); return
                if again: _set('failed', 'the WhatsApp pairing is still claimed by another bridge - Restart bridge'); return
            if p.poll() is not None:
                tail = lg.read_bytes()[-400:].decode('utf-8', 'replace') if lg.exists() else ''
                if p.returncode == 98:          # bridge.mjs on a held port - not the log, which keeps every earlier run's lines
                    held = pid_on_port(); _set('failed', _in_use(held, _proc(held) if held else None)); return
                _set('failed', f'the bridge exited at once (code {p.returncode}): {tail}'); return
            _set('running', note + (f'listening on http://127.0.0.1:{port()} - log: {lg}' if _listening()
                 else f'started (pid {p.pid}) but not answering on http://127.0.0.1:{port()} yet - log: {lg}'), pid=p.pid)
        except Exception as e:
            logger.warning(f'wa bridge start failed: {e}')
            _set('failed', str(e))
        finally:
            _LOCK.release()
    if wait: work(); return state()
    threading.Thread(target=work, daemon=True).start()
    return {**state(), 'phase': _STATE['phase'] if _STATE['phase'] != 'idle' else 'starting'}


_BAD_PORTS_SEEN: set = set()


def _port_file() -> Path:
    from . import config
    return config.home() / 'wa-bridge.port'


def _free_port(taken: int) -> int:
    "A port nobody listens on, near the taken one so it is recognisable in a log; any free one past those."
    import socket
    for p in [*range(taken + 1, taken + 21), 0]:
        with socket.socket() as s:
            try: s.bind(('127.0.0.1', p)); return s.getsockname()[1]
            except OSError: continue
    return 0


def port() -> int:
    """WA_BRIDGE_PORT, else the port Taskuary moved the bridge to (wa-bridge.port, when another program held its own), else
    8977. The status poll calls this every few seconds, so a bad value is warned about once, not on every call."""
    raw = os.getenv('WA_BRIDGE_PORT')
    if not raw:
        try: raw = _port_file().read_text(encoding='utf-8').strip()
        except OSError: return 8977
        if not raw: return 8977
    from . import config
    try: return config.port_number(raw)
    except ValueError as e:
        if raw not in _BAD_PORTS_SEEN:
            _BAD_PORTS_SEEN.add(raw); logger.warning(f'ignoring WA_BRIDGE_PORT={raw!r}: {e}')
        return 8977


def token() -> str:
    """The shared secret between Taskuary and its bridge: minted once into the home, handed to the
    bridge in its environment and sent in a header on every request (bridge.mjs refuses without
    it). Before this, any local process - or any web page, via a cross-site POST to 127.0.0.1 -
    could send WhatsApp as the owner (audit 2026-09-02)."""
    from . import config
    p = config.home() / 'wa-bridge.token'
    if not p.exists():
        p.write_text(secrets.token_urlsafe(24), encoding='utf-8')
        if os.name != 'nt':
            try: p.chmod(0o600)
            except OSError: pass
    elif os.name != 'nt':
        try: p.chmod(0o600)
        except OSError: pass
    return p.read_text(encoding='utf-8').strip()


def pid_on_port(p: int = None) -> int:
    """Who is listening on the bridge port - a bridge the owner started by hand, or one from before
    a restart of Taskuary, is not in _STATE but is still the process to stop."""
    p = p or port()
    try:
        if os.name == 'nt':
            out = spawn.run(['netstat', '-ano', '-p', 'tcp'], capture_output=True, text=True, timeout=10).stdout
            for l in out.splitlines():
                cols = l.split()
                if len(cols) >= 5 and cols[0] == 'TCP' and cols[1].endswith(f':{p}') and cols[3] == 'LISTENING': return int(cols[4])
        else:
            out = subprocess.run(['lsof', '-ti', f'tcp:{p}', '-sTCP:LISTEN'], capture_output=True, text=True, timeout=10).stdout
            return int(out.split()[0]) if out.split() else 0
    except Exception as e: logger.debug(f'pid_on_port: {e}')
    return 0


LAUNCH_SECS = 30                     # how long a launched bridge has to answer, or die, before start() says which


def _proc(pid: int):
    """(name, command line) of a process; ('', '') when it is gone; None when this machine will not say. What tells our bridge
    from a stranger on its port - only a `node ... bridge.mjs` is ever ended here (#269)."""
    try:
        if os.name == 'nt':
            ps = f"$p = Get-CimInstance Win32_Process -Filter 'ProcessId={int(pid)}'; if ($p) {{ $p.Name; $p.CommandLine }}"
            r = spawn.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', ps], capture_output=True, text=True, timeout=20)
            if r.returncode: return None
            ls = [l.strip() for l in r.stdout.splitlines() if l.strip()]
            return (ls[0], ' '.join(ls[1:])) if ls else ('', '')
        cmd = spawn.run(['ps', '-p', str(int(pid)), '-o', 'args='], capture_output=True, text=True, timeout=10).stdout.strip()
        return (cmd.split()[0].rsplit('/', 1)[-1], cmd) if cmd else ('', '')
    except Exception as e:
        logger.debug(f'wa bridge: who is pid {pid}: {e}'); return None


def _ours(info) -> bool: return bool(info) and 'bridge.mjs' in info[1] and 'node' in (info[0] + info[1]).lower()


# A BRIDGE IS THIS HOME'S ONLY BY WHAT THIS HOME KNOWS OF IT (2026-11-16: a second Taskuary on the same machine found the owner's bridge on the
# port, read it as its own stale one and restarted it): a pid this home launched, or the bridge on the port answering this home's token.
# A `node bridge.mjs` alone is any home's - it is never stopped, replaced or adopted on that alone.
LAUNCHED_KEPT = 20
def _pids_file() -> Path:
    from . import config
    return config.home() / 'wa-bridge.pids'

def _launched(pid: int):
    "Remember a bridge this home started, so a later start or stop knows it as its own (_mine) even when it no longer answers."
    try:
        f = _pids_file(); had = [l for l in (f.read_text(encoding='utf-8').split() if f.exists() else []) if l.isdigit()]
        f.write_text('\n'.join([*had, str(int(pid))][-LAUNCHED_KEPT:]), encoding='utf-8')
    except OSError as e: logger.debug(f'wa bridge: pid {pid} not remembered - {e}')

def _mine(pid: int, info) -> bool:
    """Is the bridge at `pid` this home's: a node bridge.mjs this home launched, or the one on the port answering this home's token."""
    if not (pid and _ours(info)): return False
    try: started = {int(l) for l in _pids_file().read_text(encoding='utf-8').split() if l.isdigit()}
    except OSError: started = set()
    return pid in started or pid == _STATE.get('pid') or (pid == pid_on_port() and bool(_status()))


def _who(pid: int, info) -> str: return f'{info[0]} (pid {pid})' if info and info[0] else f'pid {pid}'


def _unlock(run: Path) -> str:
    """The bridge refused a pairing another bridge claims (wa-auth.lock). '' when the next launch may have it - the claimant was
    provably ours and is ended, or is gone, or the pid is now some other program; otherwise the card's line.
    A bridge in ANOTHER folder on the same pairing (2026-11-10) is named in wa-auth.held-by, with the user-wide claim it holds."""
    held_by, lock = run / 'wa-auth.held-by', run / 'wa-auth.lock'
    try:
        if held_by.exists():
            said = json.loads(held_by.read_text(encoding='utf-8')); held_by.unlink(missing_ok=True)
            pid, named = int(said.get('pid') or 0), Path(str(said.get('lock') or lock))
            if named.suffix == '.lock': lock = named           # only ever a claim file is cleared, whatever the file says
        else: pid = int(lock.read_text(encoding='utf-8').strip().split('@')[0] or 0)     # "<pid>@<boot second>" (bridge.mjs claim)
    except (OSError, ValueError, AttributeError): return ''
    info = _proc(pid) if pid else ('', '')
    if _ours(info):
        logger.info(f'wa bridge: an old bridge (pid {pid}) holds the pairing - ending it'); _kill(pid)
        for _ in range(40):
            if _proc(pid) == ('', ''): break
            time.sleep(.25)
        return ''
    if info is None:
        return (f'the WhatsApp pairing is in use by pid {pid}, which Taskuary could not identify - it will not connect a second bridge '
                'with the same pairing. End that process, then Restart bridge')
    lock.unlink(missing_ok=True)                 # gone, or the pid now belongs to some other program: the claim is stale
    return ''


def _in_use(pid: int, info, token: bool = True) -> str:
    "The card's line for a held port - who holds it, and what the owner can do."
    p = port()
    if not pid: return f'port {p} was in use when the bridge started and is free now - Start bridge again'
    if _ours(info):
        return (f'port {p} is in use by another WhatsApp bridge (pid {pid})' + ('' if token else " that does not know this Taskuary's token - "
                'another Taskuary home runs it') + ' - Restart bridge replaces it')
    return (f'port {p} is in use by {_who(pid, info)}, ' + ('which is not a WhatsApp bridge' if info else 'which Taskuary could not identify')
            + (' - Taskuary leaves it alone. Close it, or change WA_BRIDGE_PORT and restart Taskuary' if os.getenv('WA_BRIDGE_PORT')
               else ' - and no free port was found to move the bridge to'))


def _kill(pid: int):
    try:
        if os.name == 'nt': spawn.run(['taskkill', '/PID', str(pid), '/T', '/F'], capture_output=True)
        else: os.kill(pid, 15)
    except Exception as e: logger.warning(f'wa bridge stop: {e}')


def _freed(pids: set, tries: int = 40) -> bool:
    """Wait until none of `pids` holds the port: taskkill returns before Windows lets the socket go, and a start inside that gap
    died on EADDRINUSE (restart used to sleep a flat second and hope)."""
    for _ in range(tries):
        if pid_on_port() not in pids: return True
        time.sleep(.25)
    return False


def stop(hold: bool = False) -> dict:
    """`hold`: the owner pressed Stop - the supervisor leaves the bridge down until somebody starts it.

    BOTH the bridge we recorded and whoever holds the port (#269). The record alone was the trap: a copy that died on EADDRINUSE
    after start() had called it running left its dead pid behind, every Restart killed that pid and nothing else, and the old
    bridge on the port outlived them all. The port's holder is ended only when it is a bridge - never a stranger's process."""
    if hold:
        with _SUP_LOCK: _SUP['held'] = True
    mine,held,gone = _STATE.get('pid'), pid_on_port(), set()
    for pid in dict.fromkeys(x for x in (mine, held) if x):
        info = _proc(pid)
        # our own child when this machine will not say who it is; never a pid that is gone or that someone else now has
        if _mine(pid, info) or (pid == mine and info is None): _kill(pid); gone.add(pid)
        elif pid == held: logger.warning(f'wa bridge stop: {_in_use(pid, info)}')
    if held in gone and not _freed(gone): logger.warning(f'wa bridge stop: pid {held} still holds port {port()}')
    _set('idle', 'stopped')
    return state()


def stop_if_unpacked() -> bool:
    """On the way out: stop the bridge only if it runs from inside the one-file exe's unpack folder, which it would hold
    open. One running from the home (run_dir) keeps going across a quit or an Update, and the next start adopts it."""
    if not spawn.inside(run_dir(), spawn.meipass()): return False
    stop(); return True


def restart(wait: bool = False, filter_policy: dict = None, fetch_node: bool = True) -> dict:
    """Stop whatever holds the port and start the bridge from the code on disk - the way a bridge
    picks up a newer bridge.mjs (an old one kept answering /status without the paired number)."""
    stop()                                     # ...which waits for the port to be let go
    return start(wait=wait, filter_policy=filter_policy, fetch_node=fetch_node)


def down_line(c: dict) -> str:
    """One plain line for whatever asked the bridge while it is down (the card's chat list, the Assistant): a raw
    "409: the WhatsApp bridge is not running at http://127.0.0.1:8977" read as a bug, and was filed as one (#278)."""
    if not managed(c): return "WhatsApp isn't running - its bridge does not answer where this card points; start it where it runs"
    if _STATE['phase'] in ('installing', 'starting'): return 'WhatsApp is starting - its chats show here once the bridge is up'
    why = _STATE['detail'] if _STATE['phase'] == 'failed' else ''
    return "WhatsApp isn't running - press Start bridge on the WhatsApp card" + (f'. The last start failed: {why}' if why else '')


def unpair(hold: bool = False) -> str:
    """Unlink this device on the phone, stop the bridge and set its auth folder aside (renamed, never deleted - it is the one copy
    of the old pairing). '' when done, else why the folder could not be moved. `hold`: the supervisor leaves the bridge down."""
    import requests
    try: requests.post(f'http://127.0.0.1:{port()}/logout', headers={'x-bridge-token': token()}, json={}, timeout=8)
    except requests.RequestException as e: logger.info(f'wa bridge: could not unlink on the phone first ({e}) - setting the pairing aside anyway')
    stop(hold=hold); time.sleep(1.0)
    run = run_dir(); auth = run / 'wa-auth'
    if auth.exists():
        aside = run / f"wa-auth.replaced-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
        try: auth.rename(aside)
        except OSError as e: return f'could not set the old pairing aside ({e})'
        logger.info(f'wa bridge: old pairing set aside as {aside.name}')
    (run / '.carried-wa-auth').touch()         # the package folder's old pairing must not come back on the next start (stage)
    return ''


def pair_again(wait: bool = False, filter_policy: dict = None) -> dict:
    """PAIR AGAIN, the card's button for "Logged out" and for a contact sync that keeps failing (2026-10-23): the address book is
    encrypted with app-state keys only the phone hands out, and a linked device that missed one cannot ask for it in Baileys 6.7 -
    "failed to find key ... to decode mutation" every ten minutes until it pairs afresh. The bridge unlinks itself (unpair); the
    bridge then starts unpaired and the card shows the QR."""
    if why := unpair(): _set('failed', f'{why} - Restart bridge, then Pair again'); return state()
    return start(wait=wait, filter_policy=filter_policy)


# REMOVE CONNECTION TAKES THE PAIRING WITH IT (TQ-1320): Remove wiped the card's row, and the bridge went on running, paired, so the
# card's pairing box still said "Paired - connected" and the phone still listed the device. Removing it unlinks the device, sets the
# auth folder aside and leaves the bridge stopped; setting it up again starts from the QR. Undo puts the card's settings back, not
# the pairing - WhatsApp has already forgotten the device by then, so it is scanned again.
def forget(c: dict) -> dict:
    "The bridge side of removing a WhatsApp card. Nothing for a bridge the owner runs elsewhere (a non-default bridge_url)."
    if not managed(c): return {'unpaired': False, 'why': 'external bridge'}
    why = unpair(hold=True)
    return {'unpaired': not why, 'why': why}


# ── A BRIDGE THAT DIED IS STARTED AGAIN (2026-10-22) ──────────────────────────────────────────────────────────
# A WhatsApp connection drop killed the bridge process (bridge.mjs, an unhandled 1006), and nothing brought it back: the
# poll said "the WhatsApp bridge is not running" into the log every three seconds until the owner noticed. The poll is
# who finds it down, so the poll drives this - no thread of its own. One line when it goes down, one per start, one when
# it is back; and after GIVE_UP starts in a row that did not stay up (no node, a broken install), it stops and says so.
BACKOFF = (5, 30, 120, 300)          # seconds before each start in a row; the last repeats
GIVE_UP = 6
FLAPPING = 300                       # back for less than this and down again: the starts so far still count
_SUP = {'down': 0.0, 'up': 0.0, 'tries': 0, 'next': 0.0, 'held': False, 'gave_up': ''}
_SUP_LOCK = threading.Lock()


def _why(err: str) -> str:
    "The poll's error, with why the last start failed (a held port, no node) - the bell says what to do, not only that it is down."
    d = _STATE['detail'] if _STATE['phase'] == 'failed' else ''
    return f'{err} ({d})' if d and d not in err else err


def supervise(store, c: dict, err: str, now: float = None) -> str:
    """The poll found no bridge answering. Log it once, start a managed bridge again on the backoff, and return the
    error the card should carry - the same words while it retries (a changed error is news again on the bell), the
    give-up line once it stops."""
    now = time.time() if now is None else now
    ours = managed(c)
    with _SUP_LOCK:
        S = _SUP
        if not S['down']:
            S['down'] = now
            if not (S['up'] and now - S['up'] < FLAPPING): S['tries'] = 0
            S['next'] = now + BACKOFF[min(S['tries'], len(BACKOFF) - 1)]
            auto = ours and not S['held'] and not S['gave_up']
            # ...a start still at work is no bridge down (the owner, 2026-12-29: read as broken while it updated its own modules)
            if ours and _LOCK.locked(): logger.info(f'whatsapp bridge is not up yet: {_STATE["detail"] or "starting"}')
            else: logger.warning(f'whatsapp bridge is down: {err}' + (f' - starting it again in {S["next"] - now:.0f}s' if auto else ''))
        if not ours or S['held']: return err
        if S['gave_up']: return S['gave_up']
        if _LOCK.locked() or now < S['next']: return _why(err)
        if S['tries'] >= GIVE_UP:
            why = _STATE['detail'] if _STATE['phase'] == 'failed' else ''
            S['gave_up'] = (f'the WhatsApp bridge would not stay up after {GIVE_UP} starts in a row' + (f' ({why})' if why else '')
                            + ' - Taskuary stopped starting it; Restart bridge tries again')
            logger.error(S['gave_up'])
            if _STATE['phase'] != 'failed': _set('failed', S['gave_up'])
            return S['gave_up']
        S['tries'] += 1
        S['next'] = now + BACKOFF[min(S['tries'], len(BACKOFF) - 1)]
        n = S['tries']
    logger.info(f'whatsapp bridge: starting it again (start {n} of {GIVE_UP})')
    start(filter_policy=filter_policy(store, c['ConnectorId']), auto=True)
    return err


def came_back(now: float = None):
    """A poll reached the bridge. Said once, the first time after it was down."""
    now = time.time() if now is None else now
    with _SUP_LOCK:
        down = _SUP['down']
        _SUP.update(down=0.0, up=now if down or not _SUP['up'] else _SUP['up'], gave_up='')
    if down: logger.info(f'whatsapp bridge is back after {now - down:.0f}s')


# ── ANSWERING IS NOT CONNECTED (TQ-1283, 2026-11-03: a switched-on group, nothing in since 10-25, and the card looked fine) ──────────
# supervise() above acts only when the bridge does not answer. A bridge whose WhatsApp link was down - or the phone logged it out -
# answered every poll with an empty list, so nothing was ever wrong as far as Taskuary could tell. After a poll that reached it, its
# /status is read (once a minute): logged out, or down past LINK_GRACE, the card carries the words and the bell rings.
# A BRIDGE THAT IS TRYING IS LEFT TO TRY (2026-12-01): one whose reconnects paused was restarted every ten minutes - "stopped
# reconnecting - restarting it" every 13 minutes all afternoon - and each restart ended a bridge with whatever it had read and not yet
# handed over. The bridge never pauses now (policy.mjs nextReconnect) and keeps what it read (bridge.mjs wa-inbox.json); only one with
# no reconnect due on two reads in a row is restarted.
LINK_EVERY, LINK_GRACE = 60, 15 * 60
_LINK = {'at': 0.0, 'down': 0.0, 'idle': 0.0, 'restarted': 0.0, 'err': None}


def check_link(store, c: dict, read=None, now: float = None):
    """The poll reached the bridge. Is WhatsApp itself connected? None when it is (or not yet known); else the error the card carries."""
    now = time.time() if now is None else now
    if now - _LINK['at'] < LINK_EVERY: return _LINK['err']
    _LINK['at'] = now
    if read is None:
        from .messengers import _wa
        read = lambda: _wa(c, '/status')
    try: st = read() or {}
    except Exception as e: logger.debug(f'whatsapp link check: {e}'); return _LINK['err']
    if st.get('connected'):
        if _LINK['down']:
            logger.info(f"whatsapp link is back after {now - _LINK['down']:.0f}s")
            # ...and what the chat was owed while it was down goes now, not on the next question (walk 6, H4: an answer failed at 503 and
            # was never sent again when the link came back)
            from . import remote_assistant
            if store is not None: threading.Thread(target=remote_assistant.flush_owed, args=(store,), name='taskuary-whatsapp-owed', daemon=True).start()
        # ...and connected is not reading: a link whose every message fails to decrypt brings nothing in, open socket or not
        from .messengers import wa_unreadable, UNREADABLE_SAY
        if wa_unreadable(st, now):
            if not _LINK['err']: logger.warning(f"whatsapp: {(st.get('unreadable') or {}).get('count')} messages could not be decrypted and none could")
            _LINK.update(down=0.0, err=UNREADABLE_SAY); return UNREADABLE_SAY
        _LINK.update(down=0.0, idle=0.0, err=None); return None
    # A DROP THE BRIDGE RECOVERS FROM IS NOT A WARNING (the owner, 2026-11-06: "Stream Errored (ack)" in the console, back 60 s later):
    # WhatsApp's servers end the stream now and then and the bridge reconnects by itself. Said quietly here; the card and the bell speak
    # only when it stays down (LINK_GRACE below), is logged out, or stops reconnecting
    rc = st.get('reconnect') or {}
    if not _LINK['down']: _LINK['down'] = now; logger.info(f"whatsapp link dropped ({rc.get('reason') or 'no reason given'}) - the bridge reconnects by itself")
    idle = 0.0 if rc.get('at') else _LINK['idle']            # since when no reconnect has been due
    _LINK['idle'] = 0.0 if rc.get('at') else idle or now
    if (st.get('qr') or st.get('pairingCode')) and not st.get('loggedOut'):
        _LINK['err'] = 'WhatsApp is not paired on this computer - nothing comes in until you pair it on the WhatsApp card'
    elif st.get('loggedOut'):
        _LINK['err'] = 'WhatsApp logged this computer out - nothing comes in until you press Pair again on the WhatsApp card'
    # ...but a bridge NOT TRYING - no reconnect due, on two reads a minute apart (an older bridge that paused, a socket wedged without a
    # close) - is restarted, once a grace at most: nothing else would bring it back
    elif idle and now - idle >= LINK_EVERY and managed(c) and now - _LINK['restarted'] >= LINK_GRACE:
        _LINK.update(restarted=now, idle=0.0)
        logger.warning(f"whatsapp bridge is not reconnecting ({rc.get('reason') or 'no reason given'}) - restarting it")
        threading.Thread(target=restart, kwargs={'filter_policy': filter_policy(store, c['ConnectorId'])}, daemon=True).start()
    elif now - _LINK['down'] >= LINK_GRACE:
        since = datetime.fromtimestamp(_LINK['down']).strftime('%b %d %H:%M')
        # THE COMPUTER CANNOT REACH WHATSAPP (a user's bridge, 2026-11-05: "getaddrinfo ENOTFOUND web.whatsapp.com"): no restart fixes
        # a name that does not resolve - the network does (offline, a VPN, a company filter that blocks WhatsApp Web). Node's own
        # error codes, not words: the bridge keeps retrying and comes back by itself once the address resolves again.
        why = str((st.get('reconnect') or {}).get('reason') or '')
        _LINK['err'] = (f"WhatsApp has not been connected since {since} - this computer cannot reach WhatsApp's servers ({why[:80]}). "
                        "Check the internet connection, a VPN, or a company network that blocks WhatsApp Web; it reconnects by itself once it can"
                        if re.search(r'ENOTFOUND|EAI_AGAIN|ENETUNREACH|ECONNREFUSED|ETIMEDOUT|ECONNRESET', why) else
                        f"WhatsApp has not been connected since {since} - nothing is coming in" + (f' (WhatsApp said: {why[:80]})' if why else '')
                        + '; Restart bridge on the WhatsApp card')
    return _LINK['err']
