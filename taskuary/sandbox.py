"""The wall every agent runs inside, built by the operating system (docs/plans/agent-sandbox.md).

The owner's answers (2026-12-05): an agent reads and writes everything of his it does today - the wall is around his SECRETS and
TASKUARY'S HOME, not his files. Before he presses Set up, agents run exactly as today and the CLI card says they are not walled in;
once set up, a wall that cannot be built holds the start (WallError) - never a silent run without it.

One list, one policy, two walls:
  - DENIED: Taskuary's home (config.home()) and every credential place on floor._CREDS, plus his keychain, browsers' profiles and mail
    (SECRET_PLACES) - read and write.
  - BACK: the parts of Taskuary's home an agent works in (AGENT_PARTS) - its task folders read+write, its tools and adapters read-only.
  - the agent home (~/.taskuary-agent): its own CLI config, sign-ins, temp - read+write, outside the home so the deny stays one rule.
macOS builds it as a Seatbelt profile (sandbox_mac), Windows as a low-privilege user with ACLs (sandbox_win). Linux: as today, said on the card.
"""
import os, sys
from pathlib import Path

class WallError(OSError):
    "Set up, but the wall cannot be built now: the start is held, with why in one line."

# his secrets outside floor._CREDS: what a walled agent never reads, written once here (home-relative; a missing one is skipped)
SECRET_PLACES = {
    'darwin': ('Library/Keychains', 'Library/Cookies', 'Library/Mail', 'Library/Messages', 'Library/Safari',
               'Library/Application Support/Google/Chrome', 'Library/Application Support/Microsoft Edge',
               'Library/Application Support/Firefox', 'Library/Application Support/BraveSoftware', 'Library/Group Containers'),
    'win32': ('AppData/Local/Google/Chrome/User Data', 'AppData/Local/Microsoft/Edge/User Data', 'AppData/Roaming/Mozilla/Firefox',
              'AppData/Local/BraveSoftware', 'AppData/Local/Microsoft/Outlook', 'AppData/Roaming/Microsoft/Credentials',
              'AppData/Local/Microsoft/Credentials', 'AppData/Roaming/Microsoft/Protect'),
}
# the parts of Taskuary's home a walled agent still reaches: (name, writable)
AGENT_PARTS = (('scratch', True), ('connectors', False), ('agent-tools', False), ('harness', False), ('node', False), ('bin', False),
               ('packages', False), ('skills', False))

def platform() -> str:
    "'mac', 'win' or '' - where a wall can be built at all."
    return 'mac' if sys.platform == 'darwin' else 'win' if os.name == 'nt' else ''

def agent_home() -> Path:
    "The walled agents' own home: CLAUDE_CONFIG_DIR, CODEX_HOME, AGENT_BROWSER_HOME and temp live here (TASKUARY_AGENT_HOME in tests)."
    return Path(os.environ.get('TASKUARY_AGENT_HOME') or Path.home() / '.taskuary-agent')

def set_up() -> bool:
    "Has he pressed Set up? Until then every agent runs as today."
    from . import config
    try: return bool((config.load().get('sandbox') or {}).get('set_up'))
    except Exception: return False

def on() -> bool: return bool(platform()) and set_up()

def denied() -> list:
    "Every place a walled agent may not read or write, as absolute paths (existing or not - a place made later is walled too)."
    from . import config
    from .floor import _CREDS
    h = Path.home()
    return list(dict.fromkeys([str(config.home()), *(str(h / c) for c in _CREDS), *(str(h / c) for c in SECRET_PLACES.get(sys.platform, ()))]))

def back() -> list:
    "[(path, writable)] inside the denied places that a walled agent still reaches."
    from . import config
    return [(str(config.home() / n), w) for n, w in AGENT_PARTS]

def policy() -> dict:
    "The one policy both walls are built from."
    return {'deny': denied(), 'back': back(), 'home': str(agent_home())}

def why_not() -> str:
    "'' where the wall can be built here now, else why not in one line (the card and the held start say it)."
    p = platform()
    if not p: return 'agents are not walled in on this system'
    if p == 'mac': from . import sandbox_mac as m
    else: from . import sandbox_win as m
    return m.why_not()

def popen(argv, task=None, **kw):
    "Start `argv` inside the wall (kw as spawn.popen takes). WallError where it cannot be built."
    if (why := why_not()): raise WallError(why)
    agent_home().mkdir(parents=True, exist_ok=True)
    if platform() == 'mac':
        from . import sandbox_mac
        return sandbox_mac.popen(argv, policy(), task=task, **kw)
    from . import sandbox_win
    return sandbox_win.popen(argv, policy(), task=task, **kw)
