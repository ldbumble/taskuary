"""The Install button for the coding CLIs: get claude / codex / gemini / copilot / cursor onto
this machine, and onto PATH, without sending the owner to a terminal first.

Every road into Taskuary's coding side started with "install the CLI yourself, then come back".
On the one install most people download - a double-clicked Taskuary.exe on a Windows box with no
Node - that is not a small ask, and the wizard's answer to it was a sentence: "No AI CLI found on
your PATH." A dead end at the exact step the product exists to get past.

WHAT IT RUNS is a closed table, for the same reason deps.OPTIONAL is closed: this executes an
installer, and an open field would be "run anything on this machine" wearing a button's clothes.
POST /api/cli/install is on guard.DENIED beside it - an agent reads untrusted mail, and an agent
that can install software can be talked into installing anything.

THREE WAYS IN, best first, because the machine that needs this most has no npm:
  script   the vendor's own installer (claude, cursor). Downloads their binary and runs their
           setup - claude's `claude install` does the launcher and PATH itself.
  npm      `npm install -g <pkg>`. Its global bin is already on PATH from Node's own installer.
  binary   the release archive, extracted into ~/.taskuary/bin (codex, where npm is the only
           other road). Nothing puts that on PATH but us.

AND PATH IS THREE THINGS, not one. A user-PATH write reaches no process that is already running
- not this server, not a terminal the owner already has open - so on its own it looks broken for
the rest of the day:
  1. os.environ here, so the agent runner can spawn what was just installed, now, no restart;
  2. the absolute path saved as the agent profile's `cmd` (server side), so nothing the app does
     depends on PATH at all;
  3. the registry (Windows) or the shell rc file (posix), so a terminal opened tomorrow has it.
Only (3) is what people mean by "on PATH", and it is the one that helps least today.
"""
import os, platform, shutil, subprocess, threading, time
from pathlib import Path

from loguru import logger

from . import config, pathcache, spawn

WINDOWS = os.name == 'nt'
MARK = '# added by Taskuary'                       # the rc line's fingerprint, so we append once


# A TASKUARY STARTED FROM POWERSHELL 7 HANDS ITS MODULE FOLDERS DOWN, and Windows PowerShell 5.1 then cannot load its own: Claude's installer
# stopped at "Get-FileHash: CommandNotFoundException" (a clean Windows runner, 2026-12-25). Every script starts on this Windows' own
OWN_MODULES = "$env:PSModulePath = [Environment]::GetEnvironmentVariable('PSModulePath', 'Machine'); "


def powershell_installer(url):
    """Read and parse the complete vendor script before executing any of it."""
    quoted = "'" + url.replace("'", "''") + "'"
    return (OWN_MODULES + "$ErrorActionPreference = 'Stop'; "
            "$taskuaryInstallerText = (Invoke-WebRequest -UseBasicParsing -Uri " + quoted + ").Content; "
            # ...a host that serves the script as octet-stream hands back bytes, which parsed as numbers ("Unexpected token '101'" - qwen's
            # installer on a clean runner, 2026-12-21): read as the UTF-8 text it is
            "if ($taskuaryInstallerText -is [byte[]]) { $taskuaryInstallerText = [System.Text.Encoding]::UTF8.GetString($taskuaryInstallerText).TrimStart([char]0xFEFF) }; "
            "if ([string]::IsNullOrWhiteSpace($taskuaryInstallerText)) { throw 'The vendor returned an empty installer' }; "
            "$taskuaryInstallerTokens = $null; $taskuaryInstallerErrors = $null; "
            "[System.Management.Automation.Language.Parser]::ParseInput($taskuaryInstallerText, "
            "[ref]$taskuaryInstallerTokens, [ref]$taskuaryInstallerErrors) | Out-Null; "
            "if ($taskuaryInstallerErrors.Count) { throw ('The downloaded installer could not be parsed; nothing was executed: ' "
            "+ ($taskuaryInstallerErrors.Message -join '; ')) }; "
            "Invoke-Expression $taskuaryInstallerText")

# name -> the ways in, best first. `os` narrows a recipe to a platform; absent means anywhere.
# npm package names and their bins verified against the registry, 2026-09-09.
RECIPES = {
    'claude': [
        {'how': 'script', 'os': 'nt', 'cmd': ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass',
                                              '-Command', OWN_MODULES + 'irm https://claude.ai/install.ps1 | iex']},
        {'how': 'script', 'os': 'posix', 'cmd': ['bash', '-lc', 'curl -fsSL https://claude.ai/install.sh | bash']},
        {'how': 'npm', 'pkg': '@anthropic-ai/claude-code'},
    ],
    'codex': [
        {'how': 'npm', 'pkg': '@openai/codex'},
        # no vendor script anywhere, so the Node-less machine gets the release archive
        {'how': 'binary', 'repo': 'openai/codex', 'stem': 'codex'},
    ],
    'gemini': [{'how': 'npm', 'pkg': '@google/gemini-cli'}],
    # The standalone installer includes its runtime; npm requires Node 22+.
    'qwen': [
        {'how': 'script', 'os': 'nt', 'cmd': ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass',
            '-Command', powershell_installer('https://qwen-code-assets.oss-cn-hangzhou.aliyuncs.com/installation/install-qwen-standalone.ps1')]},
        {'how': 'script', 'os': 'posix', 'cmd': ['bash', '-lc',
            'curl -fsSL https://qwen-code-assets.oss-cn-hangzhou.aliyuncs.com/installation/install-qwen-standalone.sh | bash']},
        {'how': 'npm', 'pkg': '@qwen-code/qwen-code'},
    ],
    'copilot': [{'how': 'npm', 'pkg': '@github/copilot'}],
    'opencode': [
        {'how': 'script', 'os': 'posix', 'cmd': ['bash', '-lc', 'curl -fsSL https://opencode.ai/install | bash']},
        {'how': 'npm', 'pkg': 'opencode-ai'},
    ],
    'kimi': [
        {'how': 'script', 'os': 'nt', 'cmd': ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass',
            '-Command', powershell_installer('https://code.kimi.com/kimi-code/install.ps1')]},
        {'how': 'script', 'os': 'posix', 'cmd': ['bash', '-lc', 'curl -fsSL https://code.kimi.com/kimi-code/install.sh | bash']},
        {'how': 'npm', 'pkg': '@moonshot-ai/kimi-code'},
    ],
    # cursor-agent IS on npm but ships no bin, so npm is not a road; its installer is one script per OS
    'cursor': [{'how': 'script', 'os': 'nt', 'cmd': ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass',
                    '-Command', powershell_installer('https://cursor.com/install?win32=true')]},
               {'how': 'script', 'os': 'posix', 'cmd': ['bash', '-lc', 'curl https://cursor.com/install -fsS | bash']}],
    # muse is a static binary behind a vendor script - no npm package, and no release archive named by
    # platform triple, so `binary` is not a road. Windows got its own installer on 2026-09-16 (install.ps1:
    # a muse.cmd shim under %LOCALAPPDATA%\Programs\muse, added to the USER path, no prompts); the bash
    # script still exits `unsupported platform` on Git Bash. `powershell` is Windows PowerShell 5.1 on
    # purpose: run from PowerShell 7 the vendor shim leaks pwsh's module path and Get-FileHash goes missing.
    'muse': [
        {'how': 'script', 'os': 'nt', 'cmd': ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass',
            '-Command', powershell_installer('https://dev.meta.ai/install.ps1')]},
        {'how': 'script', 'os': 'posix', 'cmd': ['bash', '-lc', 'curl -fsSL https://dev.meta.ai/install.sh | bash']},
    ],
    # devin publishes a script per OS and nothing else - no npm package, and its releases are
    # laid out by the installer's own versioned scheme rather than as triple-named archives, so
    # `binary` is not a road. Both scripts END BY RUNNING `devin setup`, the CLI's interactive
    # wizard, which has no terminal to run in when it is spawned from here: the short timeout is
    # how long we wait for a wizard that may never return, and install() treats a timeout with a
    # binary on disk as the success it is.
    'devin': [
        {'how': 'script', 'os': 'nt', 'timeout': 300,
         'cmd': ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass',
                 '-Command', powershell_installer('https://static.devin.ai/cli/setup.ps1')]},
        {'how': 'script', 'os': 'posix', 'timeout': 300,
         'cmd': ['bash', '-lc', 'curl -fsSL https://cli.devin.ai/install.sh | bash']},
    ],
    'grok': [
        {'how': 'script', 'os': 'nt', 'cmd': ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass',
            '-Command', powershell_installer('https://x.ai/cli/install.ps1')]},
        {'how': 'script', 'os': 'posix', 'cmd': ['bash', '-lc', 'curl -fsSL https://x.ai/cli/install.sh | bash']},
    ],
}

# what to look for once an installer says it is done - the bin name, not the profile's nickname
BINARY = {'claude': 'claude', 'codex': 'codex', 'gemini': 'gemini', 'copilot': 'copilot', 'cursor': 'cursor-agent',
          'muse': 'muse', 'devin': 'devin', 'qwen': 'qwen', 'opencode': 'opencode', 'kimi': 'kimi', 'grok': 'grok'}
CMD2NAME = {v: k for k, v in BINARY.items()}       # cursor-agent -> cursor: the bin is not the recipe

# A FILE ON DISK IS NOT A CLI THAT STARTS. codex, claude, gemini and copilot ship on npm as a small
# JavaScript launcher plus the real binary as an OPTIONAL dependency per platform
# (@openai/codex-win32-x64 and friends), and npm drops an optional dependency without an error when
# its download fails or the machine's npm config omits optionals. What is left is a `codex` that
# resolves on PATH, passes find(), and throws "Missing optional dependency" the moment it runs -
# which it first did inside the set-up pane, in front of someone we had just told it was installed
# (TQ-0726). So these are asked for their version before anything calls them installed.
# Use the same bounded startup test for each installer and before opening its pane.
PROBE = {name: ['--version'] for name in BINARY}


def broken(name: str, path: str) -> str:
    """Why the CLI at `path` does not start, or '' when it does (or has no probe to ask)."""
    if name not in PROBE: return ''
    try: rc, output = spawn.output([path, *PROBE[name]], timeout=60, end_tree=True)
    except subprocess.TimeoutExpired: return f'{Path(path).name} did not answer {" ".join(PROBE[name])} within a minute'
    except OSError as e: return f'{Path(path).name} could not be started: {e}'
    return '' if rc == 0 else _sentence(output) or f'exited {rc}'


def _sentence(output: str) -> str:
    "The vendor's own sentence (\"Error: Missing optional dependency ... Reinstall Codex: ...\"), not the stack under it - else its last line."
    lines = [l.strip() for l in str(output or '').splitlines() if l.strip()]
    return next((l for l in lines if 'error:' in l.lower() and not l.startswith('at ')), lines[-1] if lines else '')


def local(name: str) -> str:
    """The copy the release-archive road put in ~/.taskuary/bin, or ''."""
    p = bin_dir() / (BINARY.get(name, name) + ('.exe' if WINDOWS else ''))
    return str(p) if p.exists() else ''


def working(name: str) -> tuple:
    """(a path to this CLI that starts, '') or ('', why the one here does not). PATH's copy first,
    then ours: when npm left a launcher without its binary, the install falls through to the release
    archive, and that archive sits behind the broken launcher on PATH."""
    why = ''
    for p in dict.fromkeys(p for p in (find(name), local(name)) if p):
        why = broken(name, p)
        if not why: return p, ''
    return '', why


def npm_install(pkg: str) -> list:
    """`npm install -g`, with the optional dependencies asked for by name: a config that omits them
    (`omit=optional`, a corporate .npmrc) is exactly how codex arrives without its binary."""
    return [npm() or 'npm', 'install', '-g', '--include=optional', pkg]


def recipe_for(cmd: str) -> str:
    """Which recipe a profile's `cmd` is an install OF, or ''.

    A profile is named for its job - every install ships one called `coding` - so the name to
    install is read off the command it runs, never off the row's own name. Asking to install
    'coding' is a 422, and `coding` is the first row an owner sees."""
    base = str(cmd or '').replace('\\', '/').rsplit('/', 1)[-1].lower()   # both separators, on either OS
    for ext in ('.exe', '.cmd', '.bat', '.ps1'):
        if base.endswith(ext): base = base[:-len(ext)]
    return base if base in RECIPES else CMD2NAME.get(base, '')


# UPDATING IS NOT INSTALLING AGAIN. A CLI that ships its own updater is the one thing that knows
# where it put itself - codex keeps its releases under ~/.codex/packages/standalone/<version>
# behind a junction, and an `npm -g` over that leaves a second copy with the old one still first
# on PATH. So the vendor's updater first, the package manager only as the fallback.
#
# The button exists because a CLI too old for its own configured model fails every single run and
# says so only in the JSON it writes to stdout: codex 0.148.0 answering "The 'gpt-6-astra' model
# requires a newer version of Codex" to everything Taskuary asked it (the owner, 2026-09-11).
# A closed table, for the same reason RECIPES is one: this runs a program on the owner's machine.
UPDATES = {
    'claude': [{'how': 'self', 'args': ['update']}, {'how': 'npm', 'pkg': '@anthropic-ai/claude-code@latest'}],
    'codex': [{'how': 'self', 'args': ['update']}, {'how': 'npm', 'pkg': '@openai/codex@latest'}],
    'gemini': [{'how': 'npm', 'pkg': '@google/gemini-cli@latest'}],
    'qwen': [{'how': 'self', 'args': ['update']}],
    'opencode': [{'how': 'self', 'args': ['upgrade']}],
    'kimi': [{'how': 'self', 'args': ['upgrade']}],
    'grok': [{'how': 'self', 'args': ['update']}],
    'devin': [{'how': 'self', 'args': ['update']}],
    'cursor': [{'how': 'self', 'args': ['update']}],
    'copilot': [{'how': 'npm', 'pkg': '@github/copilot@latest'}],
}

_STATE = {'phase': 'idle', 'name': '', 'verb': 'install', 'detail': '', 'path': '', 'at': 0.0}   # idle|installing|done|failed
_LOCK = threading.Lock()


def state() -> dict: return dict(_STATE)
def reset() -> None:
    _STATE.clear()
    _STATE.update(phase='idle', name='', verb='install', detail='', path='', at=0.0)
ON_DONE: list = []          # what hears a CLI installed or updated, by name - an AI card's tasks waiting on it (harness.ready_again)


def _set(phase, name='', detail='', path='', verb='install', step='', linked=None):
    pathcache.forget()      # an install/update starts or ends: the next look at PATH is a fresh scan, whoever asks
    # `step`: 'link' while its agent connector goes in, and `linked` whether it did (setup's steps, AiSteps.jsx)
    _STATE.update(phase=phase, name=name, verb=verb, detail=str(detail)[-400:], path=path, at=time.time(), step=step, linked=linked)
    for f in ON_DONE if phase == 'done' and verb in ('install', 'update', 'connector') else ():
        try: f(name)
        except Exception as e: logger.warning(f'{name}: what waited on it was not told it is ready - {e}')


def update_plan(name: str, has_npm: bool = None) -> list:
    """The update roads that could run here, best first. Pure, like `plan` - `updatable` in the UI
    is `bool(update_plan(...))`, so a button is never drawn over a road that does not exist."""
    have_npm = bool(npm()) if has_npm is None else has_npm
    return [r for r in UPDATES.get(name, ()) if r['how'] != 'npm' or have_npm]


def update(name: str, runner=None) -> dict:
    """Bring an already-installed CLI up to date. Synchronous - `start_update` is the API's."""
    roads = update_plan(name)
    if not roads:
        _set('failed', name, f'Taskuary has no updater for {name} - reinstall it the way you installed it', verb='update')
        return state()
    # An update is not an install: with nothing here there is nothing to bring up to date, and
    # running a package manager would quietly become an install the owner did not press.
    exe = find(name)
    if not exe:
        _set('failed', name, f'{name} is not on this machine - install it first', verb='update')
        return state()
    _set('installing', name, f'updating {name}…', verb='update')
    now, out, last = _run_update(name, exe, roads, runner)
    if not now:
        _set('failed', name, f'could not update {name}: {last}', verb='update')
        return state()
    said = _connector(name, runner, verb='update')
    _set('done', name, (out or f'{name} is up to date') + (f'. {said}' if said else ''), now, verb='update')
    logger.info(f'updated {name}')
    return state()


def _run_update(name: str, exe: str, roads: list, runner=None, limit: float = 0) -> tuple:
    """Each road in turn until the CLI is updated and starts: (its path, what its own updater said, '') or ('', '', why not). `limit`: the
    seconds they have between them, 0 for each road's own."""
    last, end = '', time.monotonic() + limit
    for r in roads:
        if limit and (left := end - time.monotonic()) <= 0: break
        wait = min(left, r.get('timeout', 900)) if limit else r.get('timeout', 900)
        try:
            cmd = [exe] + list(r['args']) if r['how'] == 'self' else npm_install(r['pkg'])
            rc, out = (runner or _run)(cmd, timeout=wait)
        except Exception as e:
            pathcache.forget()
            last = f'its updater did not finish in {max(1, round(wait / 60))} min and was stopped' if isinstance(e, subprocess.TimeoutExpired) else str(e)
            logger.warning(f'{name}: {r["how"]} update raised - {e}'); continue
        pathcache.forget()              # the updater just ran: find() below must see what it left, not what was there
        if rc != 0:
            last = (f'{r["how"]} exited {rc}. See the installation terminal for full output.' if runner
                    else out or f'{r["how"]} exited {rc}')
            logger.warning(f'{name}: {r["how"]} update failed - {last[-200:]}'); continue
        now = find(name) or exe
        why = broken(name, now)
        if why:                                         # "up to date" over a CLI that cannot start is no update
            last = f'{now} still does not start: {why}'
            logger.warning(f'{name}: {r["how"]} update left a CLI that does not start - {why}'); continue
        # ...the CLI's own updater says what it did; npm is said in one line, never its own tail (a client's live app: "npm warn cleanup ... EPERM ... codex.exe" under Update Codex - a
        # running agent holds the old codex.exe, npm cannot delete it and says so as a warning while the update itself went through)
        return now, out.strip()[-300:] if r['how'] == 'self' else '', ''
    return '', '', last


# CONNECT BRINGS AN OLD TOOL UP TO DATE FIRST: what it says it is against the newest its maker publishes - npm's latest for one that is on
# npm, else the address its own installer reads its version from. Muse names none, so its newest is never claimed
PUBLISHED = {'grok': 'https://x.ai/cli/stable', 'devin': 'https://static.devin.ai/cli/current/manifest.json', 'cursor': 'https://cursor.com/install'}
CONNECT_LIMIT = 300          # the seconds its updaters have between them before the connection goes on without them


def newest(name: str) -> str:
    "The newest version of this CLI its maker publishes, '' where that cannot be learned."
    import requests
    from . import clis
    pkg = next((r['pkg'] for r in RECIPES.get(name, ()) if r['how'] == 'npm'), '')
    try:
        if pkg: return clis.npm_latest(pkg)
        if name not in PUBLISHED: return ''
        r = requests.get(PUBLISHED[name], timeout=10); r.raise_for_status()
        return (clis._V.search(r.text) or [''])[0]
    except Exception as e:
        logger.info(f'{name}: its newest version was not read - {e}'); return ''


def version(name: str, exe: str) -> str:
    "The version the CLI at `exe` says it is, '' where it does not say - the last one it prints: Codex may put a warning above it."
    from . import clis
    try: rc, out = _run([exe, *PROBE.get(name, ['--version'])], timeout=20)
    except (OSError, RuntimeError, subprocess.TimeoutExpired): return ''
    return (clis._V.findall(out) or [''])[-1] if rc == 0 else ''


def bring_current(name: str) -> dict:
    """Connect's step before it connects: one older than the newest is updated by its own updater (UPDATES), and what came of it is one plain
    line. Never in the way of the connection: 'failed', or a `step` of 'kept', says the version here is used as it is."""
    from . import clis
    label = clis.name_of(BINARY.get(name, name))
    try:
        if not (exe := find(name)): _set('failed', name, f'{label} is not on this machine - install it first', verb='check'); return state()
        _set('installing', name, f'Checking whether a newer {label} is out…', verb='check')
        have = version(name, exe)
        if not have: _set('done', name, f'{label} did not say which version it is, so it is used as it is.', exe, verb='check', step='kept'); return state()
        if not (out := newest(name)): _set('done', name, f'The newest version of {label} could not be learned, so {have} is used.', exe, verb='check', step='kept'); return state()
        if clis._semver(have) >= clis._semver(out): _set('done', name, f'{label} {have} is the newest version.', exe, verb='check'); return state()
        if not (roads := update_plan(name)): _set('done', name, f'{label} {out} is out, but Taskuary has no way to update it here, so {have} is used.', exe, verb='check', step='kept'); return state()
        _set('installing', name, f'Updating {label} from {have} to {out}…', verb='update')
        path, _, why = _run_update(name, exe, roads, limit=CONNECT_LIMIT)
        now = version(name, path or find(name) or exe)
        if why or not path:
            reason = _sentence(why)[:200].rstrip('.') or 'the updater did not leave a working copy'
            fallback = f'{now} is used' if now else 'no working copy was found'
            if not now and working(name)[0]: fallback = 'a working copy was found, but its version could not be read'
            _set('failed', name, f'{label} could not be updated ({reason}), so {fallback}.', verb='update')
        elif not now:
            _set('done', name, f'{label} starts after the update, but its version could not be read.', path, verb='update', step='kept')
        # ...an updater that says yes and leaves it behind (a slower channel, a copy another installer owns) is said as that
        elif clis._semver(now) < clis._semver(out): _set('done', name, f'{label} {out} is out, but its own updater left it at {now}, so {now} is used.', path, verb='update', step='kept')
        else: _set('done', name, f'{label} was updated from {have} to {now}.', path, verb='update'); logger.info(f'updated {name} at Connect')
    except Exception as e:
        logger.warning(f'{name}: the look for a newer version stopped - {e}')
        _set('failed', name, f'Taskuary could not check {label} for a newer version.', verb='check')
    return state()


def _connector(name: str, runner=None, verb: str = 'install') -> str:
    """ONE MORE STEP for a CLI whose agents run through an adapter (acpadapter): its connector, pinned, right behind the CLI. What it
    said, or '' for a CLI with none. Never what decides the CLI's own install - without it agents still start, slower."""
    from . import acpadapter
    if not acpadapter.row(name): return ''
    _set('installing', name, acpadapter.STEP, verb=verb, step='link')
    try: return acpadapter.install(name, runner=runner).get('said', '')
    except Exception as e:
        logger.warning(f'{name}: the agent connector step raised - {e}'); return ''


def connector(name: str, runner=None) -> dict:
    """The card's own Install / Update press for the connector alone, on the install's one phase, so the page polls it the same way."""
    from . import acpadapter
    if not acpadapter.row(name):
        _set('failed', name, f'{name} needs no agent connector', verb='connector'); return state()
    # ...NODE FIRST where none is here and Windows can fetch it (get_node): the connector is npm's, and a CLI's agents start only through it
    # ...Node itself, not an npm shim: a portable CLI folder holds npm.cmd and npx.cmd with no node.exe (a client's live app, 2026-12-15)
    from .agents import node_exe
    if not node_exe() and can_get_node():
        _set('installing', name, 'Installing Node.js…', verb='connector')
        if (why := get_node(runner)): _set('failed', name, why, verb='connector'); return state()
    _set('installing', name, acpadapter.STEP, verb='connector')
    try: st = acpadapter.install(name, runner=runner)
    except Exception as e: st = {'said': f'the agent connector did not install: {e}'}
    _set('done' if st.get('status') == 'installed' else 'failed', name, st.get('said', ''), verb='connector')
    return state()


def start_connector(name: str) -> dict:
    with _LOCK:
        if _STATE['phase'] == 'installing': return state()
        _STATE.pop('sid', None); _STATE.pop('taskId', None)
        _set('installing', name, 'installing the agent connector…', verb='connector')
    threading.Thread(target=connector, args=(name,), daemon=True, name=f'connector-{name}').start()
    return state()


def start_update(name: str, connecting: bool = False, **kw) -> dict:
    """Update in the background, for the same reason `start` installs in one. `connecting`: only where it is behind (bring_current)."""
    with _LOCK:
        if _STATE['phase'] == 'installing': return state()
        _STATE.pop('sid', None); _STATE.pop('taskId', None)
        _set('installing', name, f'updating {name}…', verb='update')
    threading.Thread(target=bring_current if connecting else update, args=(name,), kwargs=kw, daemon=True, name=f'update-{name}').start()
    return state()


# NODE FIRST, when a CLI only installs through npm and Windows has no Node yet (the owner, 2026-10-14: "if ai is not installed
# let them choose one, use the power shell to install, any errors it should handle"). Gemini's only road is npm, so a machine
# without Node showed it as "not installed" with nothing to press. winget ships with Windows 10/11.
NODE_WINGET = ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command',
               'winget install -e --id OpenJS.NodeJS.LTS --silent --accept-package-agreements --accept-source-agreements']


def can_get_node() -> bool: return WINDOWS and bool(pathcache.which('winget'))


def get_node(runner=None) -> str:
    """Install Node with winget and put it on this process's PATH. '' when npm answers after, else what went wrong."""
    rc, out = (runner or _run)(NODE_WINGET, timeout=600)
    pathcache.forget()
    for d in (os.path.join(os.environ.get('ProgramFiles', r'C:\Program Files'), 'nodejs'),
              os.path.join(os.environ.get('APPDATA', ''), 'npm')):
        if os.path.isdir(d): ensure_on_path(d)
    from .agents import node_exe
    if npm() and node_exe(): return ''
    return f'Node.js did not install (winget exited {rc}: {out[-200:]}). Install it from nodejs.org, then press Install again.'


def npm() -> str:
    """The npm launcher, or ''. `npm` on Windows is npm.cmd, which which() finds only with the
    extension on some PATHs."""
    return pathcache.which('npm') or (pathcache.which('npm.cmd') if WINDOWS else '') or ''


def npm_copy(name: str) -> str:
    """The CLI where `npm install -g` just put it, or '' - asked of npm. A prefix of his own (`npm config set prefix ~/.npm-global`, a version
    manager) is on no PATH this process has, and the install that had gone through read "could not install claude: added 2 packages"."""
    if not npm(): return ''
    try: rc, out = _run([npm(), 'prefix', '-g'], timeout=30)
    except (OSError, RuntimeError, subprocess.TimeoutExpired): return ''
    # ...the folder it names, wherever npm put its own notices around it
    root = next((p for ln in reversed(str(out).splitlines()) if ln.strip() and (p := Path(ln.strip())).is_absolute() and p.is_dir()), None)
    if rc or not root: return ''
    cmd, d = BINARY.get(name, name), root if WINDOWS else root / 'bin'
    return next((str(d / f'{cmd}{x}') for x in (('.exe', '.cmd') if WINDOWS else ('',)) if (d / f'{cmd}{x}').exists()), '')


def _end(said: str, n: int = 300) -> str:
    "The last `n` characters of what an installer said, from the start of a line - never half a word."
    said = str(said).strip()
    if len(said) <= n: return said
    cut = said[-n:]
    return (cut.split('\n', 1)[1] if '\n' in cut else cut.split(' ', 1)[-1]).strip()


def bin_dir() -> Path:
    """Where a downloaded binary lands: beside the owner's data, never inside a frozen exe's
    temp unpack directory, which lasts exactly one run."""
    from .config import home
    return home() / 'bin'


def plan(name: str, has_npm: bool = None, system: str = None) -> list:
    """The recipes that could actually run on this machine, best first. Pure - `installable` in
    the UI is just `bool(plan(name))`, so a button is never drawn over a road that does not exist."""
    nt = (system or platform.system()) == 'Windows' if system else WINDOWS
    have_npm = bool(npm()) if has_npm is None else has_npm
    out = []
    for r in RECIPES.get(name, ()):
        if r.get('os') == 'nt' and not nt: continue
        if r.get('os') == 'posix' and nt: continue
        if r['how'] == 'npm' and not have_npm and not (has_npm is None and can_get_node()): continue
        out.append(r)
    return out


def why_not(name: str, has_npm: bool = None, system: str = None) -> str:
    """Why `plan` came back empty, in the owner's words - or '' when there IS a road.

    A row that simply vanished was the worse answer: the CLI exists, Taskuary knows about it,
    and "it is not in the list" reads as "Taskuary does not support it" rather than "your
    operating system cannot run its installer". Said out loud, the owner knows what to do
    (turn on WSL2, install Node) instead of wondering whether the app is broken."""
    if name not in RECIPES: return ''
    if plan(name, has_npm=has_npm, system=system): return ''
    nt = (system or platform.system()) == 'Windows' if system else WINDOWS
    hows = {r['how'] for r in RECIPES[name]}
    if nt and not any(r.get('os') != 'posix' for r in RECIPES[name]):
        return ("its installer does not run on Windows - install it inside WSL2 "
                "(wsl --install), or use this vendor's API connector instead")
    if 'npm' in hows and not (bool(npm()) if has_npm is None else has_npm):
        return 'it installs through npm, and Node is not on this machine yet - install Node first (nodejs.org)'
    return 'its installer does not support this operating system'


def find(name: str) -> str:
    """Where the CLI is NOW - PATH first, then the places installers put things when the PATH
    this process inherited predates them (a GUI app keeps the environment it was launched with)."""
    cmd = BINARY.get(name, name)
    # ...the LIVE PATH included, which is the one a vendor's own installer writes to. codex puts
    # itself under %LOCALAPPDATA%\Programs\OpenAI\Codex\bin and adds that to the user path; this
    # process never sees it, so `update` refused with "not on this machine" for a CLI that was
    # running agent sessions at the time (the owner, 2026-09-11).
    from .clis import which
    from .clis import store_app
    found = which(cmd)
    # ...a Store package's stub alone is no CLI here: the agents' user cannot start one, and for claude it is the desktop app (clis.ordinary)
    if found and not store_app(found): return found
    home = Path.home()
    roots = [bin_dir(), home / '.local' / 'bin', home / 'bin',
             home / '.opencode' / 'bin', home / '.kimi-code' / 'bin', home / '.grok' / 'bin']
    # devin's own scheme: %LOCALAPPDATA%\devin\cli\bin on Windows, which its installer puts on the
    # USER path - a path this long-running process will not see until it is restarted, so looking
    # there is the difference between "installed" and "the installer said yes and left nothing"
    if WINDOWS: roots += [Path(os.getenv('APPDATA', '')) / 'npm', home / '.local' / 'bin',
                          Path(os.getenv('LOCALAPPDATA', '')) / 'devin' / 'cli' / 'bin',
                          Path(os.getenv('LOCALAPPDATA', '')) / 'qwen-code' / 'bin',
                          Path(os.getenv('LOCALAPPDATA', '')) / 'cursor-agent',
                          Path(os.getenv('LOCALAPPDATA', '')) / 'Programs' / 'muse']
    else: roots += [Path('/usr/local/bin'), Path('/opt/homebrew/bin')]
    for d in roots:
        for ext in ('.exe', '.cmd', '.bat', '') if WINDOWS else ('',):
            p = d / f'{cmd}{ext}'
            if p.exists(): return str(p)
    return ''


def _run(cmd: list, timeout: int = 900) -> tuple:
    """(returncode, output). One place, so a test can stand in front of every installer at once."""
    try:
        # Windows installers sometimes leave an interactive grandchild holding stdout.
        # Wait on the process with a file for output so timeout cannot hang draining pipes.
        rc, output = spawn.output(cmd, timeout=timeout, end_tree=True)
    except PermissionError as e:
        # Defender can reject CreateProcess itself (WinError 5), before there is stderr.
        # Do not mistake this for an installer that needs administrator permissions.
        raise RuntimeError(f'Permission denied starting {Path(cmd[0]).name}; the installer did not start. '
                           'Check Windows Security > Protection history or your organization\'s app restrictions '
                           'for the reason.' if WINDOWS else f'Permission denied starting {cmd[0]}; the installer did not start.') from e
    return rc, output.strip()


def _triple() -> str:
    """The release-asset platform tag. Rust triples, which is what these projects publish under."""
    m = (platform.machine() or '').lower()
    arch = 'aarch64' if m in ('arm64', 'aarch64') else 'x86_64'
    if WINDOWS: return f'{arch}-pc-windows-msvc'
    if platform.system() == 'Darwin': return f'{arch}-apple-darwin'
    return f'{arch}-unknown-linux-musl'


def _binary(name: str, recipe: dict) -> str:
    """Download the latest release archive and put its CLI into ~/.taskuary/bin, what ships beside it with it.

    /releases/latest/download/<asset> is a permanent redirect to whatever the newest release is,
    so nothing here has to call the API or know a version number."""
    import io, tarfile, urllib.request, zipfile
    stem, dst = recipe['stem'], bin_dir()
    asset = f"{stem}-{_triple()}" + ('.exe.zip' if WINDOWS else '.tar.gz')
    url = f"https://github.com/{recipe['repo']}/releases/latest/download/{asset}"
    dst.mkdir(parents=True, exist_ok=True)
    logger.info(f'downloading {url}')
    with urllib.request.urlopen(url, timeout=300) as r: blob = r.read()      # noqa: S310 - a pinned vendor host
    out = dst / (f'{stem}.exe' if WINDOWS else stem)
    if asset.endswith('.zip'):
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            # ...ITS CLI BY NAME, never the first exe: Codex 0.180's archive opens with codex-exec-server.exe, which was saved as codex.exe, and every
            # sign-in on a computer without Node died "unrecognized subcommand 'exec'" (the clean-machine proof, 2026-12-30)
            exes = [n for n in z.namelist() if n.lower().endswith('.exe')]
            member = next((n for n in exes if n.rsplit('/', 1)[-1].lower() in (asset[:-4].lower(), f'{stem}.exe')), exes[0] if len(exes) == 1 else None)
            if not member: raise RuntimeError(f'{asset} holds no {stem}.exe')
            for n in z.namelist():
                if n != member: z.extract(n, dst)
            out.write_bytes(z.read(member))
    else:
        with tarfile.open(fileobj=io.BytesIO(blob), mode='r:gz') as t:
            member = next(m for m in t.getmembers() if m.isfile())
            out.write_bytes(t.extractfile(member).read())
    if not WINDOWS: out.chmod(0o755)
    ensure_on_path(dst)
    return str(out)


def ensure_on_path(d, persist: bool = True) -> bool:
    """Put `d` on PATH: this process first (the only one that helps today), then durably.

    Returns whether anything changed. Idempotent on both halves - a PATH with the same directory
    in it four times is how the 1024-char Windows PATH limit gets hit."""
    d = Path(d)
    here = os.environ.get('PATH', '').split(os.pathsep)
    changed = str(d) not in here
    if changed: os.environ['PATH'] = os.pathsep.join([*here, str(d)]) if here != [''] else str(d)
    pathcache.forget()
    # ...and never from a test: a suite that installs a fake CLI into a temp folder left that folder on the real user PATH for good
    if persist and not config._under_test():
        try: (persist_windows(d) if WINDOWS else persist_posix(d, Path.home()))
        except Exception as e: logger.warning(f'could not put {d} on the durable PATH: {e}')
    return changed


def persist_posix(d, home) -> str:
    """Append the export to the shell's rc file - the only PATH a new terminal reads. Written
    once: an rc file with forty identical lines in it is the bug this guards."""
    d, home = str(Path(d)), Path(home)
    rc = next((home / n for n in ('.zshrc', '.bashrc', '.profile') if (home / n).exists()), home / '.profile')
    if d in rc.read_text(encoding='utf-8', errors='replace') if rc.exists() else False: return str(rc)
    with rc.open('a', encoding='utf-8') as f: f.write(f'\n{MARK}\nexport PATH="{d}:$PATH"\n')
    return str(rc)


def persist_windows(d) -> str:
    """The USER PATH in the registry, then a broadcast so new processes read it without a logout.

    Deliberately not `setx PATH "%PATH%;..."`: that truncates at 1024 characters and writes the
    expanded SYSTEM path into the user's, which is a well-known way to wreck an environment."""
    import winreg
    d = str(Path(d))
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment', 0, winreg.KEY_READ | winreg.KEY_WRITE) as k:
        try: cur, kind = winreg.QueryValueEx(k, 'Path')
        except FileNotFoundError: cur, kind = '', winreg.REG_EXPAND_SZ
        if d in [p for p in str(cur).split(os.pathsep) if p]: return cur
        new = (str(cur).rstrip(os.pathsep) + os.pathsep + d) if cur else d
        winreg.SetValueEx(k, 'Path', 0, kind or winreg.REG_EXPAND_SZ, new)
    try:                                                   # tell everyone else, or it waits for a logout
        import ctypes
        ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, 'Environment', 0x0002, 5000, None)
    except Exception as e: logger.warning(f'PATH written but not broadcast: {e}')
    return new


def install(name: str, has_npm: bool = None, system: str = None, runner=None) -> dict:
    """Try each road in turn until the CLI actually answers to its name. Synchronous - `start`
    is the one the API calls."""
    if name not in RECIPES:
        _set('failed', name, f'{name} is not one of the CLIs Taskuary installs ({", ".join(sorted(RECIPES))})')
        return state()
    roads = plan(name, has_npm=has_npm, system=system)
    if not roads:
        _set('failed', name, f'there is no way to install {name} on this machine automatically - '
                             + ('it needs Node (npm) first' if any(r['how'] == 'npm' for r in RECIPES[name])
                                else 'its installer does not support this operating system'))
        return state()
    _set('installing', name, f'installing {name}…')
    last = ''
    for r in roads:
        got = ''
        try:
            if r['how'] == 'binary':
                if runner: runner.message(f'Downloading {name} from GitHub releases ({r["repo"]}) into {bin_dir()}')
                got = _binary(name, r)
            else:
                if r['how'] == 'npm' and not npm():
                    _set('installing', name, 'installing Node.js first…')
                    why = get_node(runner)
                    if why: last = why; continue
                cmd = list(r['cmd']) if r['how'] == 'script' else npm_install(r['pkg'])
                rc, out = (runner or _run)(cmd, timeout=r.get('timeout', 900))
                if rc != 0:
                    last = (f'{r["how"]} exited {rc}. See the installation terminal for full output.' if runner
                            else out or f'{r["how"]} exited {rc}')
                    # ...a vendor's script that fails only at its end - the sign-in it starts, with nobody at a keyboard (devin's: "Login
                    # canceled") - left the CLI it installed: as with its timeout below, a binary that starts is the install done
                    pathcache.forget()
                    if not (r['how'] == 'script' and find(name)): logger.warning(f'{name}: {r["how"]} failed - {last[-200:]}'); continue
                    last = 'the installer finished but its sign-in needs you - Sign in does it'
                else: last = out
        except Exception as e:
            pathcache.forget()
            last = str(e); logger.warning(f'{name}: {r["how"]} raised - {e}')
            # A TIMEOUT IS NOT PROOF OF FAILURE. An installer that ends by starting the CLI's own
            # interactive wizard (devin's does) never returns when it is spawned with no terminal
            # - while the binary it wrote a second earlier is installed and runnable. Only a
            # timeout gets this second look: any other exception left the install where it fell.
            if not (isinstance(e, subprocess.TimeoutExpired) and find(name)): continue
            last = 'the installer finished but its setup wizard needed a terminal'
        pathcache.forget()              # the installer just ran: find() below must see what it left, not what was there
        # rc 0 proves the installer ran, not that anything is runnable: only a binary that starts does
        # that. The archive road names its own file - PATH's first copy may be the broken one it replaces.
        found = got or find(name) or (npm_copy(name) if r['how'] == 'npm' else '')
        why = broken(name, found) if found else ''
        if why:
            last = f'{found} is there but does not start: {why}'
            logger.warning(f'{name}: {r["how"]} left a CLI that does not start - {why}')
            if runner:
                try: runner.message(f'{name} was installed but does not start ({why}). Trying the next way in.')
                except RuntimeError: pass
            continue
        if found:
            ensure_on_path(Path(found).parent)
            said = _connector(name, runner)
            from . import acpadapter
            _set('done', name, f'{name} is installed' + (f'. {said}' if said else ''), found, linked=acpadapter.state(name).get('status') == 'installed' if acpadapter.row(name) else None)
            # ...and its hooks, right behind it (the owner, 2026-09-20: "add it to the install after
            # installing the cli"). User scope, so no checkout has to exist yet; a session refreshes them.
            try:
                from . import hooks
                if name in hooks.HOOKED: hooks.install_user(name, cmd=found)
            except Exception as e: logger.warning(f'{name} installed but its hooks were not: {e}')
            logger.info(f'installed {name} at {found}')
            return state()
        last = last or 'the installer reported success but left nothing to run'
    _set('failed', name, f'could not install {name}: {_end(last)}')
    return state()


def start(name: str, **kw) -> dict:
    """Install in the background. An npm -g of a whole CLI is a minute on a slow line, and no
    HTTP request should be holding the browser open for it (wabridge.start, same shape)."""
    with _LOCK:
        if _STATE['phase'] == 'installing': return state()
        _STATE.pop('sid', None); _STATE.pop('taskId', None)
        _set('installing', name, f'installing {name}…')
    threading.Thread(target=install, args=(name,), kwargs=kw, daemon=True, name=f'install-{name}').start()
    return state()
