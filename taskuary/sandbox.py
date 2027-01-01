"""The wall every agent runs inside, built by the operating system (docs/plans/agent-sandbox.md).

The owner's answers (2026-12-05): an agent reads and writes everything of his it does today - the wall is around his SECRETS and
TASKUARY'S HOME, not his files. And (2026-12-06): "i want everyone on sandbox and remove the option to work without it" - no agent ever runs
unwalled. Where the wall cannot be built now (Windows before Set up, Linux before bubblewrap is there) the start waits, queued, its why in one line
with Set up (WallError); where none can be (a container that allows no user namespaces) an agent start is refused in one line (NoWall), and the
rest of the app runs on.

One list, one policy, three walls:
  - DENIED: Taskuary's home (config.home()) and every credential place on floor._CREDS, plus his keychain, browsers' profiles and mail
    (SECRET_PLACES) - read and write.
  - BACK: the parts of Taskuary's home an agent works in (AGENT_PARTS) - its task folders read+write, its tools and adapters read-only.
  - the agent home (~/.taskuary-agent): its own CLI config, sign-ins, temp - read+write, outside the home so the deny stays one rule.
macOS builds it as a Seatbelt profile (sandbox_mac), Linux of mounts with bubblewrap (sandbox_linux), Windows as a low-privilege user with
ACLs (sandbox_win).
"""
import functools, os, subprocess, sys, time
from pathlib import Path

class WallError(OSError):
    "The wall cannot be built now (not set up yet, or broken): the start waits, queued, with why in one line."
class NoWall(OSError):
    "No wall can be built on this system: an agent start is refused, said in one line."
NOT_YET = "the wall agents run in is not set up on this computer yet"
NO_WALL = "agents don't run here: the sandbox Taskuary runs every agent in can't be built in this container or on this system"

# his secrets outside floor._CREDS: what a walled agent never reads, written once here (home-relative; a missing one is skipped)
_CHROMIUM_PROFILES = ('google-chrome', 'google-chrome-beta', 'google-chrome-unstable', 'google-chrome-canary',
                      'google-chrome-for-testing', 'chromium')

SECRET_PLACES = {
    'darwin': ('Library/Keychains', 'Library/Cookies', 'Library/Mail', 'Library/Messages', 'Library/Safari',
               'Library/Application Support/Google/Chrome', 'Library/Application Support/Microsoft Edge',
               'Library/Application Support/Firefox', 'Library/Application Support/BraveSoftware', 'Library/Group Containers'),
    'win32': ('AppData/Local/Google/Chrome/User Data', 'AppData/Local/Microsoft/Edge/User Data', 'AppData/Roaming/Mozilla/Firefox',
              'AppData/Local/BraveSoftware', 'AppData/Local/Microsoft/Outlook', 'AppData/Roaming/Microsoft/Credentials',
              'AppData/Local/Microsoft/Credentials', 'AppData/Roaming/Microsoft/Protect'),
    'linux': ('.local/share/keyrings', '.local/share/kwalletd', '.password-store', '.gnupg', '.pki', '.Xauthority',
              *(f'.config/{name}' for name in _CHROMIUM_PROFILES), '.config/microsoft-edge',
              '.config/BraveSoftware', '.config/vivaldi', '.config/opera', '.mozilla', '.config/mozilla', '.librewolf', '.zen',
              'snap/chromium', 'snap/firefox', 'snap/brave', 'snap/thunderbird', '.var/app/com.google.Chrome', '.var/app/org.chromium.Chromium',
              '.var/app/com.microsoft.Edge', '.var/app/com.brave.Browser', '.var/app/org.mozilla.firefox', '.var/app/org.mozilla.Thunderbird',
              '.var/app/org.gnome.Evolution', '.var/app/org.gnome.Geary', '.thunderbird', '.local/share/evolution', '.config/evolution',
              '.cache/evolution', '.local/share/geary', '.config/geary', '.local/share/akonadi', '.local/share/kmail2', '.local/share/local-mail',
              '.docker/run', '.docker/desktop', 'Maildir', '/var/mail', '/var/spool/mail'),
}
# the parts of Taskuary's home a walled agent still reaches: (name, writable) - each one a thing its process opens at run time:
# scratch its task folders; harness a card's CODEX_HOME, where Codex keeps its sessions; connectors/node the adapters and the node they run on;
# agent-tools its --mcp-config; bin the `taskuary` command and the gate's launchers; context, prompts, sessions the context file, the
# system-prompt file and the --settings (hooks) file its argv names; hooks the token header files those hooks hand curl; attachments the
# files that came on its task and those he dropped in the box. Never config.toml, taskuary.db, launch/, browser-profiles/, the card keys
AGENT_PARTS = (('scratch', True), ('harness', True), ('connectors', False), ('agent-tools', False), ('node', False), ('bin', False),
               ('packages', False), ('skills', False), ('context', False), ('prompts', False), ('sessions', False), ('hooks', False),
               ('attachments', False))
WALLED_ENV = 'TASKUARY_WALLED'       # set in a walled agent's environment: its `taskuary` command then reads nothing of the home (config._read)

def inside() -> bool: return os.environ.get(WALLED_ENV) == '1'

def platform() -> str:
    "'mac', 'win', 'linux' or '' - where a wall can be built at all."
    return 'mac' if sys.platform == 'darwin' else 'win' if os.name == 'nt' else 'linux' if sys.platform == 'linux' and not _shut_in() else ''

@functools.lru_cache
def _shut_in() -> bool:
    "Is this a Linux container that lets no wall be built in it? Nothing pressed in it changes that, so there is no step to wait on (looked at once)."
    from . import sandbox_linux as m
    return m.container() and bool(m.why_not())

def _wall():
    "The module that builds this system's wall."
    p = platform()
    if p == 'mac': from . import sandbox_mac as m
    elif p == 'linux': from . import sandbox_linux as m
    else: from . import sandbox_win as m
    return m

def agent_home() -> Path:
    "The walled agents' own home: CLAUDE_CONFIG_DIR, CODEX_HOME, AGENT_BROWSER_HOME and temp live here (TASKUARY_AGENT_HOME in tests)."
    return Path(os.environ.get('TASKUARY_AGENT_HOME') or Path.home() / '.taskuary-agent')

def on() -> bool:
    "Do agents here run walled? Wherever a wall exists - always: there is no switch, and no start without it (popen)."
    return bool(platform())

def nests() -> bool:
    """Can a CLI's own sandbox run inside the wall? Not on macOS: Seatbelt refuses a second profile under one that denies anything
    (phase 0: sandbox_apply "Operation not permitted" for every Codex command) - there ours is the wall, and the CLI's own goes off
    (the owner, 2026-12-05: Codex on a Mac stays inside our wall). Nor on Linux: the wall is closed to a namespace inside it (sandbox_linux._base),
    so Codex's own bwrap stops at "Creating new namespace failed"."""
    return not (on() and platform() in ('mac', 'linux'))

def _linux_private_locations(places):
    """The protected paths under an alternate configuration or application data directory."""
    for name, prefix in (('XDG_CONFIG_HOME', '.config/'), ('XDG_DATA_HOME', '.local/share/')):
        root = os.environ.get(name, '')
        if os.path.isabs(root):
            yield from (os.path.join(root, path.removeprefix(prefix)) for path in places if path.startswith(prefix))
    config_root = os.environ.get('CHROME_CONFIG_HOME', '')
    if os.path.isabs(config_root):
        yield from (os.path.join(config_root, name) for name in _CHROMIUM_PROFILES)
    profile_root = os.environ.get('CHROME_USER_DATA_DIR', '')
    if os.path.isabs(profile_root):
        yield profile_root


def denied() -> list:
    "Every place a walled agent may not read or write, as absolute paths (existing or not - a place made later is walled too)."
    from . import config
    from .floor import _CREDS
    h = Path.home()
    places = (*_CREDS, *SECRET_PLACES.get(sys.platform, ()))
    default = (str(h / path) for path in places)
    extra = _linux_private_locations(places) if sys.platform == 'linux' else ()
    return list(dict.fromkeys((str(config.home()), *default, *extra)))

def back() -> list:
    "[(path, writable)] inside the denied places that a walled agent still reaches - and the runtimes its CLIs run on (runtimes)."
    from . import config
    return [(str(config.home() / n), w) for n, w in AGENT_PARTS] + [(d, False) for d in runtimes()]

def runtimes() -> list:
    """The folders of his profile that Node and his AI CLIs run from, read+execute for the agents (a client's live app on 0.5.0.18: Node and
    Codex in a per-user install folder the agents' user could not open - "'"node"' is not recognized" on every start, where the same Node ran
    for him). Outside his profile they are Windows' own to share; a denied place is never one of them. TASKUARY'S OWN TOO (his fresh install,
    2026-12-21: Sign in opens a live pane through Taskuary.exe as the agents' user, and Taskuary installs under his profile - "starting as the
    agents' user: Access is denied" until his profile's grant, behind, reached it): the interpreter that runs us, and every AI CLI it installs."""
    from . import agents, cliinstall
    h, no = Path.home(), denied()
    # ...each CLI where Sign in finds it (cliinstall.find: PATH, past a Store alias of its name, then where its installer puts it)
    found = [agents.node_exe(), sys.executable, getattr(sys, '_base_executable', '')] + [cliinstall.find(n) for n in cliinstall.BINARY]
    dirs = {os.path.dirname(os.path.realpath(f)) for f in found if f}
    return sorted(d for d in dirs if _under(d, h) and not any(_under(d, x) for x in no))

def policy() -> dict:
    "The one policy both walls are built from."
    return {'deny': denied(), 'back': back(), 'home': str(agent_home())}

BUILD = {'left': 0, 'of': 0, 'at': '', 'behind': 0, 'behind_of': 0}           # the wall going on his places in the background (sandbox_win.build): how many left, of how many

def building() -> str:
    "'' unless the wall is still going on his folders - then that fact in one line (a start waits for it, the card says it)."
    return f"the wall is still going on your folders ({BUILD['of'] - BUILD['left']} of {BUILD['of']} done)" if BUILD['left'] else ''

def settled(most: float = None) -> bool:
    "Wait while the wall is still going on his folders - at most `most` seconds, where given -> is it done?"
    from . import spawn
    end = None if most is None else time.monotonic() + most
    while building() and not spawn.closing():
        if end is not None and time.monotonic() > end: return False
        time.sleep(0.5)
    return True

def opening() -> str:
    """'' unless his folders are still being opened to the agents behind the wall (sandbox_win.build's `behind`: his profile's grant, mends of an
    older shape) - then that, with how far it is, in one line. Nothing waits on it (the owner, 2026-12-21: "tell the user we will keep working
    in the background")."""
    if BUILD['left'] or not BUILD.get('behind'): return ''
    import ntpath                    # a Windows path, split as one wherever this runs
    done, of, at = BUILD['behind_of'] - BUILD['behind'], BUILD['behind_of'], ntpath.basename(str(BUILD.get('at') or '').rstrip('\\/'))
    return f"opening your folders to the agents in the background ({done} of {of}{': ' + at if at else ''}) - you can carry on"

SEEN = {}       # the wall's last look: it starts a process (sandbox_mac, sandbox_linux) or signs a user in (sandbox_win), so a page reads it kept

def on_disk(p) -> Path:
    "The file a path an agent names is, for every door of Taskuary's that opens it: on Linux an agent's /tmp is a folder of its own (sandbox_linux)."
    if sys.platform != 'linux': return Path(p)
    from . import sandbox_linux; return sandbox_linux.on_disk(p)

def why_not(fresh=False):
    """'' where the wall can be built here now, else why not in one line (the card and the held start say it). `fresh` looks again - a
    start, his Set up, the kept lists' clock (keptlists); else the last look, None before the first."""
    p = platform()
    if not p: return NO_WALL
    if not fresh: return SEEN.get('why')
    SEEN['why'] = w = _wall().why_not(); return w

def _under(p, root) -> bool:
    try: return Path(p).resolve().is_relative_to(Path(root).resolve())
    except (OSError, ValueError): return False

# ...Gemini's too: his own ~/.gemini is a denied place, so on a new Mac it never started and read as "needs you to sign in" for good (clean machines, 2026-12-30)
_HOMES = (('CLAUDE_CONFIG_DIR', 'claude'), ('CODEX_HOME', 'codex'), ('GEMINI_CLI_HOME', 'gemini'), ('GROK_HOME', 'grok'), ('AGENT_BROWSER_HOME', 'agent-browser'), ('GH_CONFIG_DIR', 'gh'),   # ...gh's own, empty: the gate's gh runs with his card's (shellgate.host_run)
          *((('COPILOT_HOME', 'copilot'),) if sys.platform == 'linux' else ()))      # ...its own holds a denied place, so nothing new is made in it there (sandbox_linux)
def own_home(cli: str) -> bool:
    "Do the agents run this CLI in a home of their own, its sign-in there apart from his terminal's?"
    return on() and any(d == cli for _, d in _HOMES)

def walled_env(env=None) -> dict:
    """A walled agent's environment: what Taskuary put there for it (its session's variables, a card's key, the CLI's switches) and, of his
    own, only terminal.STRICT_ENV's names - a GITHUB_TOKEN he has set would otherwise ride along. TASKUARY_TOKEN only where it is one
    bound to its task (launchkey.SESSION_TOKEN), never the owner's or the app's. Its CLI's config, the agent browser's home and temp in the agent home - a CLAUDE_CONFIG_DIR or
    CODEX_HOME the caller set inside back() kept (an AI card's Codex home is harness/card-N)."""
    from . import guard, launchkey
    from .terminal import strict_ok
    env, h = dict(os.environ if env is None else env), agent_home()
    out = {k: v for k, v in env.items() if strict_ok(k) or os.environ.get(k) != v or k.upper().startswith('TASKUARY_') and 'SECRET' not in k.upper()}
    tok = out.get(guard.AGENT_ENV)
    if tok and not launchkey.SESSION_TOKEN.fullmatch(tok):
        out.pop(guard.AGENT_ENV)
    for k, d in _HOMES:
        if not (out.get(k) and any(_under(out[k], p) for p, _ in back())): out[k] = str(h / d)
    # ...GIT IN HIS FOLDERS (the walled push test, 2026-12-06: "detected dubious ownership" - his repo is his, the agent another user): the wall
    # decides what it reaches, so git's own owner check is let go, added to any it was handed
    n = int(out.get('GIT_CONFIG_COUNT') or 0)
    git = {'GIT_CONFIG_COUNT': str(n + 1), f'GIT_CONFIG_KEY_{n}': 'safe.directory', f'GIT_CONFIG_VALUE_{n}': '*'}
    return {**out, **git, **dict.fromkeys(('TMP', 'TEMP', 'TMPDIR'), str(h / 'tmp')), WALLED_ENV: '1'}

def home_ready() -> list:
    "The agent home as a walled start needs it: its folders there, his settings, skills and MCP servers in it where they changed -> the copies made."
    for d in (*(d for _, d in _HOMES), 'tmp'): (agent_home() / d).mkdir(parents=True, exist_ok=True)
    from . import sandboxsetup
    return sandboxsetup.sync()

def stands() -> None:
    """What a start asks of the wall before its process runs (popen), asked again before a process started ahead is handed its task
    (agents._acp_spare) - it was walled as it started, and its task starts now: the wall can be built now (NoWall, WallError - while it is
    still going on his folders too), his settings in the agent home are today's, and on Windows a place made since is walled."""
    if not platform(): raise NoWall(NO_WALL)
    if (why := why_not(fresh=True)): raise WallError(why)
    home_ready()
    if platform() == 'win': from . import sandbox_win; sandbox_win.stands(policy())

def stamp(cwd='') -> str:
    """Whose wall a process started now runs behind: one started ahead behind another's is never handed out - a Set up since made the agents' user
    again, or, on Linux, what it was shown as it started is not what a start in `cwd` is shown now (a folder he made since is not in its view)."""
    if platform() == 'linux': from . import sandbox_linux as m; return m.seen(policy(), cwd)
    if platform() != 'win': return platform()
    from . import sandbox_win as m
    return m.sid_str(s) if (s := m.sid()) else ''

SLOW = 1.0      # a walled start that took this long before its process ran says where the time went (the log's slow lines)

def must():
    """NoWall where no wall exists, WallError where it cannot be built now - asked before anything is made ready for a walled start: an ACP
    start fetched its adapter for a minute and only then found the wall not set up (a walk, 2026-12-13), the owner told why a minute late"""
    if not platform(): raise NoWall(NO_WALL)
    if (why := why_not(fresh=True)): raise WallError(why)

def _below(p):
    "macOS and Linux: agent process `p`, just started, below the app with its group - alone where its group is ours (a Mac's), and what it starts inherits it. Never by a preexec_fn, which can deadlock a threaded app."
    try:
        g = os.getpgid(p.pid)
        os.setpriority(*((os.PRIO_PGRP, g) if g != os.getpgrp() else (os.PRIO_PROCESS, p.pid)), 10)
    except (OSError, AttributeError, TypeError): pass           # ...over already

def popen(argv, task=None, **kw):
    "Start `argv` inside the wall (kw as spawn.popen takes). WallError where it cannot be built now, NoWall where none exists."
    t0 = time.monotonic(); must()
    kw['env'] = walled_env(kw.get('env'))
    t1 = time.monotonic(); copied = home_ready(); t2 = time.monotonic()
    # BELOW HIS CLICKS (2027-01-01: a page build an agent started took 17% of the processor at the app's own priority while Next took 6.2 s): what an
    # agent runs takes what the computer has spare, and all it starts inherits it
    if os.name == 'nt': kw['creationflags'] = kw.get('creationflags', 0) | subprocess.BELOW_NORMAL_PRIORITY_CLASS
    p = (m := _wall()).popen(argv, policy(), task=task, **kw)
    if os.name != 'nt': _below(p)
    # ...WHERE A SLOW START'S TIME WENT, SAID (the real loop, 2026-12-09: a first start sat 20 s to two minutes here on every AI's road, and
    # the log's slow lines named no cause): the wall looked at, his settings copied, the wall mended and the process started as the agents' user
    if (took := time.monotonic() - t0) >= SLOW:
        from loguru import logger
        logger.info(f"wall: an agent's process took {took:.1f}s to start - slow: the wall looked at {t1 - t0:.1f}s, his settings copied {t2 - t1:.1f}s "
                    f"({', '.join(copied) or 'nothing had changed'}), the wall mended and the process started {time.monotonic() - t2:.1f}s"
                    + (f" (the wall's check {last['mend_ms']} ms, {len(last.get('mended') or ())} place(s) mended; the start as the agents' user "
                       f"{last.get('ms', '?')} ms)" if 'mend_ms' in (last := getattr(m, 'LAST', {})) else ''))
    return p
