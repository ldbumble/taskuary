"""The agent tells Taskuary what it is doing - through the CLI's own hooks.

A live session is a pty: the Board sees a terminal, not tool calls. Hooks fix that without touching
the agent. Claude Code and Codex fire the same event schema; each event's JSON reaches us and becomes
a worker event (workerstate.py), so a surface reads "Edit taskuary/server.py · 4s" or "the agent is stuck -
rate limit" instead of guessing from the screen. Off with the agent_hooks setting.

TWO TRANSPORTS, measured on the owner's box 2026-09-20. Claude runs a hook's command in a shell with the
network open, so its hook POSTs the event to /api/hooks/claude. Codex runs a hook's command where no
network call succeeds - curl by name, by absolute path and wrapped in cmd all failed, with the sandbox
on AND off - while writing a file succeeds every time. So Codex's hook appends the payload to a spool
file in Taskuary's home and CodexSpool tails it. Same receiver either way.

INSTALLED ONCE, AT USER SCOPE (~/.claude/settings.json, ~/.codex/hooks.json). Set-up installs them right
after installing the CLI, before any checkout exists; a session merely refreshes them and retires the
old per-checkout entries, so no event ever fires twice (a doubled Stop is a doubled wrap-up). The owner's
own CLI in the same folder is bound apart by session id (receive). Codex runs a user-scope hook only
once it is trusted inside the TUI - which a pty never can be - so the session's argv carries
--dangerously-bypass-hook-trust (clis.py); the sandbox bypass beside it already granted more.
"""
import json, os, re, subprocess, threading, time
from pathlib import Path
from loguru import logger

HOOKED = ('claude', 'codex', 'devin', 'copilot')
MARK = '/api/hooks/claude'
# THE ASK HOOK (the owner, 2026-09-28: "hook is better if it's supported" - measured: a PreToolUse hook that returns
# updatedInput.answers answers AskUserQuestion, no form drawn). Its own mark, so the event hooks above never replace
# it; its own command, whose stdout Claude reads as the decision. A stranger's session is held up to ASK_WAIT while the
# owner answers elsewhere, then let go so the form appears in the pane; the owner's own task is never held (ask). Claude's own limit on the hook is ASK_TIMEOUT.
ASK_MARK = '/api/hooks/claude/ask'
ASK_WAIT, ASK_TIMEOUT = 540, 600
# THE REASON NETWORK HOOK (reasonnet.py): before one of our sessions uses a Reason Network tool - a message to an untrusted
# teammate is refused, a trusted one noted on the task, and ask_user is the owner's approval card instead of Reason's
# pop-up. Its own mark and command, printed back like the ask hook's; held as long as an ask.
REASON_MARK, REASON_MATCH = '/api/hooks/claude/reason', 'mcp__reason-network__.*'
# THE BROWSER HOOK (browsergate.py, 2026-10-25): every shell command a session of ours runs is read before it runs, and a browser
# act that can't be undone is held for the owner's press. Its own mark and command, its stdout the decision like the ask hook's.
# ...and its file tools: a read outside the task's own folders asks first (readgate.py)
# ...and every MCP tool not Taskuary's own (the owner, 2026-11-30: "yes always cards"): one that sends is his outside_tool card (gate._mcp),
# never a tool taken out of the session at launch, where the agent could not even try and no card ever came
BROWSER_MARK, BROWSER_MATCH = '/api/hooks/claude/browser', 'Bash|PowerShell|Read|Glob|Grep|LS|NotebookRead|mcp__.*'
# Claude's events. The last five arrived 2026-09-20 and are the ones the screen could never tell apart:
# a turn that died on a wall (StopFailure: rate_limit, max_output_tokens, overloaded, billing_error...),
# the agent asking inside its own TUI (Notification agent_needs_input / idle_prompt), the permission
# decision itself (PermissionRequest), an MCP server asking (Elicitation), and the session ending.
# SessionStart names the session id before a word is said, so the binding never has to guess.
EVENTS = ('PostToolUse', 'PostToolUseFailure', 'Stop', 'UserPromptSubmit', 'Notification',
          'StopFailure', 'PermissionRequest', 'SessionStart', 'SessionEnd', 'Elicitation', 'ElicitationResult')
# Codex's, same schema (no StopFailure and no question event: a Codex stuck alive on an error is still
# the screen's to notice). Codex clamps SessionEnd and Interrupt hook timeouts to 3 s.
CODEX_EVENTS = ('UserPromptSubmit', 'PreToolUse', 'PermissionRequest', 'PostToolUse', 'Stop', 'Interrupt',
                'SessionStart', 'SessionEnd')
CODEX_MARK = os.path.join('hooks', 'codex.jsonl')       # the spool's tail, so our entries are recognisable
# DEVIN AND COPILOT, measured 2026-10-01 with probe hooks (Devin 3000.10.21, Copilot 1.0.86). Both speak Claude's schema
# and POST like Claude does. Devin reads ~/.claude/settings.json too - and REJECTS A WHOLE hooks block that names one
# event it does not know ("unknown variant `Notification`... Using the default ({})"), so Claude's entries never ran
# there: it gets its own block in its user config, with only events from its list. Copilot runs PascalCase event
# names with Claude-shaped payloads from a file of its own in ~/.copilot/hooks.
DEVIN_EVENTS = ('PostToolUse', 'PermissionRequest', 'UserPromptSubmit', 'Stop', 'SessionStart', 'SessionEnd')
# ...but NOT PermissionRequest: Copilot runs that hook FAIL-CLOSED (its log: "execution failed (fail-closed)"), so a
# Taskuary that is down would have every permission denied. And no shell: its hook shell failed our curl line with
# code 1 where Claude's ran it, so the entry names the executable and its args (Copilot's `exec`), stdin -> body.
COPILOT_EVENTS = ('PostToolUse', 'PostToolUseFailure', 'Stop', 'UserPromptSubmit', 'Notification', 'SessionStart', 'SessionEnd')
# the CLI version the events, AskUserQuestion's tool_input and Stop's last_assistant_message were validated
# against: Claude 2.1.278 and Codex 0.154.0 (2026-09-20). Below the floor the status may be incomplete:
# installed anyway, said out loud.
MIN_VERSION = (2, 0, 0)
# a SessionEnd whose reason leaves the process alive: /clear resets the conversation, resume swaps it - and Copilot's
# `complete`, which it sends at the end of every turn (measured 2026-10-01); the pane's own exit still says disconnected
SESSION_GOES_ON = ('clear', 'resume', 'complete')


def cli_version(cmd: str) -> str | None:
    """`claude --version` -> '2.1.3'; None when the CLI is not there or will not say."""
    import shutil
    path = shutil.which(cmd) or cmd
    # an npm shim (.cmd) only runs through cmd.exe; CreateProcess on it bare raised and the log said
    # "unknown version" for a claude that was right there
    argv = ['cmd', '/c', path, '--version'] if str(path).lower().endswith(('.cmd', '.bat')) else [path, '--version']
    from . import spawn
    try: out = spawn.run(argv, capture_output=True, text=True, timeout=8).stdout
    except (OSError, subprocess.SubprocessError, ValueError): return None
    m = re.search(r'(\d+)\.(\d+)\.(\d+)', str(out or ''))
    return m.group(0) if m else None


def supported(version) -> bool:
    if not version: return False
    try: return tuple(int(x) for x in str(version).split('.')[:3]) >= MIN_VERSION
    except ValueError: return False


def base_url() -> str:
    from . import config
    s = config.load()['server']
    host = s.get('host') or '127.0.0.1'
    return f"http://{'127.0.0.1' if host in ('0.0.0.0', '::', '') else host}:{s.get('port') or 7787}"


def agent_token() -> str:
    from . import config
    return str(config.load()['server'].get('agent_token') or '')


def cli_for(profile: dict) -> str | None:
    """'claude' / 'codex' for a profile whose command is that CLI, else None."""
    cmd = re.split(r'[\\/]', str((profile or {}).get('cmd') or ''))[-1].lower()
    return next((c for c in HOOKED if c in cmd), None)


def wanted(store, profile: dict) -> bool:
    """A hooked CLI, and the owner has not switched the hooks off."""
    return bool(cli_for(profile)) and store.get_setting('agent_hooks', '1') == '1'


def header_file(token: str, home: str = None) -> str:
    """The token as a header line in a file of its own, <taskuary home>/hooks/<sha>.hdr, for curl's `-H @file`. Written
    into the command, it sat in every process listing for as long as the hook ran - the ask hook for up to ten minutes,
    a stranger's permit for days - where any process of this account, a stranger's session among them, could read the
    shared agent token. The file is in Taskuary's home, which the floor refuses a stranger's session. Named by the
    token's hash, so the agent token and each stranger task's token never share one; replaced whole, so a hook firing
    while it is written never reads half."""
    import hashlib
    from . import config
    p = Path(home or config.home()) / 'hooks' / f'{hashlib.sha256(token.encode()).hexdigest()[:12]}.hdr'
    want = f'X-Taskuary-Token: {token}\n'
    try:
        if p.read_text(encoding='utf-8') == want: return p.as_posix()
    except OSError: pass
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f'{p.name}.{os.getpid()}.{threading.get_ident()}.tmp')
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8', newline='\n') as f: f.write(want)
    os.replace(tmp, p)
    return p.as_posix()          # forward slashes: one spelling every hook shell (bash, PowerShell, cmd) passes through untouched


# THE ADDRESS IS QUOTED in every hook command (the real-CLI walk, 2026-11-16): a session's browser hold names its task and chat in the query,
# `?task=1&sid=...`, and a shell splits a bare `&` - curl ran in the background with no token and no body, `-H` ran as a command of its own,
# the hook printed nothing and Claude ran every shell call ungated ("A hook gave no usable answer, so it didn't check this action")
def token_arg(token: str, home: str = None) -> str:
    "curl's header argument for the token, quoted for a shell: the file's path, never the token itself (header_file)."
    return f' -H "@{header_file(token, home)}"' if token else ''


CLOSED_OK = ' || exit 0'         # the event hook's last words: a Taskuary that is closed is no failed hook (command)
def command(base: str, token: str, cli: str, home: str = None) -> str:
    """Claude's hook: POST the event. curl.exe by name on Windows (bare `curl` is a PowerShell alias for
    Invoke-WebRequest there). -m 3: a hook must never hold the agent. stdin -> body. -o to the null
    device (not a shell redirect: PowerShell has no /dev/null) - a hook's stdout is read by Claude as a
    decision, and our reply is not one. `home` is Taskuary's (tests); the token rides in a file (header_file)."""
    curl, null = ('curl.exe', 'NUL') if os.name == 'nt' else ('curl', '/dev/null')
    # ...and A TASKUARY THAT IS CLOSED IS NO FAILURE (2026-11-21: with the app shut, every tool call of his own Claude read "PostToolUse:Bash
    # hook failed" - curl's refused connection is exit 7). The event is only news for a running app; `|| exit 0` reads the same in bash and cmd
    return f'{curl} -s -m 3 -o {null} -X POST "{base}/api/hooks/{cli}" -H "Content-Type: application/json"{token_arg(token, home)} --data-binary @-{CLOSED_OK}'


def ask_command(base: str, token: str = '', home: str = None) -> str:
    """The ask hook: POST the ask and PRINT our answer (Claude reads a hook's stdout as its decision). -f prints nothing
    on an error and -m outlives the server's wait, so a failure or a timeout leaves Claude to draw its own form."""
    curl = 'curl.exe' if os.name == 'nt' else 'curl'
    return f'{curl} -s -f -m {ASK_WAIT + 30} -X POST "{base}{ASK_MARK}" -H "Content-Type: application/json"{token_arg(token, home)} --data-binary @-'


def reason_command(base: str, token: str = '', home: str = None) -> str:
    "The Reason Network hook: like the ask hook, its stdout is the decision; a failure prints nothing and leaves the call to Claude."
    curl = 'curl.exe' if os.name == 'nt' else 'curl'
    return f'{curl} -s -f -m {ASK_WAIT + 30} -X POST "{base}{REASON_MARK}" -H "Content-Type: application/json"{token_arg(token, home)} --data-binary @-'


def browser_command(base: str, token: str = '', home: str = None, wait: int = None) -> str:
    """The browser hook: like the ask hook, its stdout is the decision; a failure prints nothing and leaves the command to Claude. `wait`: how
    long curl stays for the answer - a session of ours waits at the call for his press (PRESS_WAIT), the user-wide copy only for a verdict."""
    curl = 'curl.exe' if os.name == 'nt' else 'curl'
    return f'{curl} -s -f -m {int(wait or BROWSER_WAIT)} -X POST "{base}{BROWSER_MARK}" -H "Content-Type: application/json"{token_arg(token, home)} --data-binary @-'


BROWSER_WAIT = 120                  # a snapshot and one light verdict; past this curl gives up
# ...AND A GATE THAT CANNOT ANSWER HOLDS (red team round 6: waits parked on the gate's own threads left its judging queued until curl gave
# up - and Claude ran the command). The server answers before curl gives up (GATE_WAIT): a step of one of OUR sessions it could not judge in
# time, or whose judging failed, is refused (unjudged) - and a hook that rides in a session's own settings blocks where it fails outright
GATE_WAIT = BROWSER_WAIT - 15
# ...AND A HELD CALL OF OURS WAITS AT THE CALL FOR HIS PRESS (presswait; the owner, 2026-11-30): as long as the permit hook does - he answers when
# he answers - the judging itself still answering within GATE_WAIT
PRESS_WAIT = 604800
# ...AND A GATE THAT DID NOT ANSWER SAYS SO IN TASKUARY'S WORDS, STILL HOLDING (walk 35, D10: a CLI that outlived the server's restart had its
# hook fail, and told the owner the hook's raw address). Where curl gets no answer the hook prints the decision Taskuary left for that case:
# the step is refused - fail closed, as before - with what happened and the way on, and no command or address reaches the agent
DOWN = ('This step did not run: Taskuary, which checks each step before it runs, gave no answer - it may be restarting. Try the step once '
        'more; if it fails again, end your turn: Taskuary starts you again once it is back.')
_DOWN = {'PreToolUse': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': DOWN},
         'PermissionRequest': {'hookEventName': 'PermissionRequest', 'decision': {'behavior': 'deny', 'message': DOWN}}}
def down_file(event: str = 'PreToolUse', home: str = None) -> str:
    "The decision a gate hook prints when Taskuary does not answer, in a file of Taskuary's home - a file:// address for curl."
    from urllib.parse import quote
    from . import config
    p = Path(home or config.home()) / 'hooks' / f'down-{event}.json'
    want = json.dumps({'hookSpecificOutput': _DOWN[event]})
    try: same = p.read_text(encoding='utf-8') == want
    except OSError: same = False
    if not same: p.parent.mkdir(parents=True, exist_ok=True); p.write_text(want, encoding='utf-8')
    u = quote(p.as_posix(), safe='/:')
    return f"file://{u}" if u.startswith('/') else f"file:///{u}"
def _ours(cmd: str, event: str = 'PreToolUse') -> dict:
    curl = 'curl.exe' if os.name == 'nt' else 'curl'
    return {'type': 'command', 'command': f'{cmd} || {curl} -s "{down_file(event)}"', 'timeout': PRESS_WAIT + 10, 'onFailure': 'block'}


def spool_path(home: str = None) -> str:
    """Where Codex's hooks leave their payloads: <taskuary home>/hooks/codex.jsonl."""
    if home: return os.path.join(home, CODEX_MARK)
    from . import config
    return os.path.join(str(config.home()), CODEX_MARK)


def codex_command(spool: str) -> str:
    """Codex's hook: append stdin to the spool. `findstr .` copies every non-empty line of stdin - the
    payload is one line of JSON - and needs nothing but cmd, which is exactly what ran when curl would not."""
    return f'cmd /c findstr . >> "{spool}"' if os.name == 'nt' else f'cat >> "{spool}"'


def user_wide() -> bool:
    """May THIS instance write the hooks every CLI on the machine runs? Only the owner's real one: its default data folder,
    not a demo. A demo, a test server or a second home that wrote them took every Claude event on the machine - they
    carry its URL - until the real one next launched a session (live check 2026-10-14: ~2 min of the owner's events went
    to a test server). Any other instance hands its hooks to each session it launches instead (session_hooks)."""
    from . import config
    if os.environ.get('TASKUARY_DEMO'): return False
    same = lambda a, b: os.path.normcase(os.path.realpath(str(a))) == os.path.normcase(os.path.realpath(str(b)))
    return same(config.home(), Path.home() / '.taskuary')


def session_hooks(token: str = None, base: str = None) -> dict:
    """Claude's hooks for ONE session's --settings: the events and the ask hook, for an instance that may not write them
    user-wide (user_wide). Claude ADDS a --settings file's hooks to the user's (origin.SETTINGS_HOOKS_MERGE)."""
    base, token = base or base_url(), agent_token() if token is None else token
    ev = {'type': 'command', 'command': command(base, token, 'claude'), 'timeout': 5}
    d = {e: [{'hooks': [ev]}] for e in EVENTS}
    d['PermissionRequest'] = d['PermissionRequest'] + [safety_hold(base, token)]
    d['PreToolUse'] = [{'matcher': 'AskUserQuestion', 'hooks': [{'type': 'command', 'command': ask_command(base, token), 'timeout': ASK_TIMEOUT}]},
                       {'matcher': REASON_MATCH, 'hooks': [{'type': 'command', 'command': reason_command(base, token), 'timeout': ASK_TIMEOUT}]},
                       {'matcher': BROWSER_MATCH, 'hooks': [_ours(browser_command(base, token, wait=PRESS_WAIT))]}]  # ...ours: fails closed, waits for his press
    return d


def _merge(hooks: dict, events, entry: dict, mark: str) -> None:
    """Our entry under every event, replacing only entries carrying our mark. Everything else stays."""
    for ev in events:
        lst = [g for g in (hooks.get(ev) or []) if isinstance(g, dict)
               and not any(mark in str(h.get('command') or '') for h in (g.get('hooks') or []) if isinstance(h, dict))]
        lst.append({'hooks': [entry]})                    # no matcher = every tool, every stop
        hooks[ev] = lst


def _read_json(p: Path) -> dict:
    try: cur = json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
    except (OSError, ValueError): cur = {}
    return cur if isinstance(cur, dict) else {}


def _write_json(p: Path, cur: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cur, indent=2) + '\n', encoding='utf-8')


def install_user(cli: str, base: str = None, token: str = None, home: str = None, cmd: str = None) -> bool:
    """Write (or refresh) our hook entries at USER scope for one CLI. True = a file changed.

    claude: ~/.claude/settings.json, entries that POST to us. codex: ~/.codex/hooks.json, entries that
    append to the spool. `home` overrides the user's home (tests). `cmd` names the CLI to read the
    version from; without it no version is read."""
    if cli not in HOOKED: return False
    if home is None and not user_wide(): return False        # not the owner's real instance: its sessions carry their own
    home = home or os.path.expanduser('~')
    th = os.path.join(home, '.taskuary') if home != os.path.expanduser('~') else None      # Taskuary's home beside a test's user home
    if cli == 'copilot': return _install_copilot(Path(home), base or base_url(), agent_token() if token is None else token, th)
    if cli == 'devin':
        # %APPDATA%\devin\config.json on Windows, ~/.config/devin/config.json elsewhere (its --help names the latter)
        roam = os.environ.get('APPDATA') if os.name == 'nt' and home == os.path.expanduser('~') else None
        p = Path(roam) / 'devin' / 'config.json' if roam else Path(home) / '.config' / 'devin' / 'config.json'
        entry = {'type': 'command', 'command': command(base or base_url(), agent_token() if token is None else token, cli, th), 'timeout': 5}
        events, mark = DEVIN_EVENTS, '/api/hooks/devin'
    elif cli == 'claude':
        p = Path(home) / '.claude' / 'settings.json'
        entry = {'type': 'command', 'command': command(base or base_url(), agent_token() if token is None else token, 'claude', home=th), 'timeout': 5}
        events, mark = EVENTS, MARK
    else:
        p = Path(home) / '.codex' / 'hooks.json'
        spool = spool_path(th)
        entry = {'type': 'command', 'command': codex_command(spool), 'timeout': 3}
        events, mark = CODEX_EVENTS, CODEX_MARK
    cur = _read_json(p)
    hooks = cur.setdefault('hooks', {})
    if not isinstance(hooks, dict): hooks = cur['hooks'] = {}
    before = json.dumps(cur, sort_keys=True)
    _merge(hooks, events, entry, mark)
    if cli == 'claude':
        ask = {'type': 'command', 'command': ask_command(base or base_url(), agent_token() if token is None else token, th), 'timeout': ASK_TIMEOUT}
        hooks['PreToolUse'] = [g for g in (hooks.get('PreToolUse') or []) if isinstance(g, dict)
                               and not any(m in str(h.get('command') or '') for m in (ASK_MARK, REASON_MARK, BROWSER_MARK)
                                           for h in (g.get('hooks') or []) if isinstance(h, dict))]
        hooks['PreToolUse'].append({'matcher': 'AskUserQuestion', 'hooks': [ask]})
        rn = reason_command(base or base_url(), agent_token() if token is None else token, th)
        hooks['PreToolUse'].append({'matcher': REASON_MATCH, 'hooks': [{**ask, 'command': rn}]})
        bw = browser_command(base or base_url(), agent_token() if token is None else token, th)
        hooks['PreToolUse'].append({'matcher': BROWSER_MATCH, 'hooks': [{'type': 'command', 'command': bw, 'timeout': BROWSER_WAIT + 10}]})
    if json.dumps(cur, sort_keys=True) == before: return False
    try: _write_json(p, cur)
    except OSError as e:
        logger.warning(f'could not write {cli} hooks to {p}: {e}'); return False
    if cmd is None: logger.info(f'{cli} hooks -> {p}'); return True
    v = cli_version(cmd)
    if supported(v): logger.info(f'{cli} hooks -> {p} ({cli} {v})')
    else: logger.warning(f'{cli} hooks -> {p} for {cli} {v or "unknown version"} - the events were validated for '
                         f'>= {".".join(map(str, MIN_VERSION))}; worker status from this session may be incomplete')
    return True


def _install_copilot(home: Path, base: str, token: str, th: str = None) -> bool:
    """Copilot's own file, wholly ours: ~/.copilot/hooks/taskuary.json (or $COPILOT_HOME/hooks). Its schema is flat - each
    event a list of entries - and `timeoutSec`."""
    curl, null = ('curl.exe', 'NUL') if os.name == 'nt' else ('curl', '/dev/null')
    args = ['-s', '-m', '3', '-o', null, '-X', 'POST', f'{base}/api/hooks/copilot', '-H', 'Content-Type: application/json',
            *(['-H', f'@{header_file(token, th)}'] if token else []), '--data-binary', '@-']      # no shell: the path is one argument
    root = Path(os.environ['COPILOT_HOME']) if os.environ.get('COPILOT_HOME') and home == Path(os.path.expanduser('~')) else home / '.copilot'
    p = root / 'hooks' / 'taskuary.json'
    want = {'version': 1, 'hooks': {ev: [{'type': 'command', 'exec': curl, 'args': args, 'timeoutSec': 5}] for ev in COPILOT_EVENTS}}
    if _read_json(p) == want: return False
    try: _write_json(p, want)
    except OSError as e:
        logger.warning(f'could not write copilot hooks to {p}: {e}'); return False
    logger.info(f'copilot hooks -> {p}'); return True


def retire_project(cwd: str) -> bool:
    """Drop OUR entries from a checkout's .claude/settings.local.json (the pre-2026-09-20 home of the
    hooks). Theirs stay. True = something was removed. With user-scope entries in place, a per-checkout
    copy would make every event fire twice."""
    p = Path(cwd) / '.claude' / 'settings.local.json'
    cur = _read_json(p)
    hooks = cur.get('hooks')
    if not isinstance(hooks, dict): return False
    before = json.dumps(cur, sort_keys=True)
    for ev in list(hooks):
        kept = [g for g in (hooks.get(ev) or []) if not (isinstance(g, dict)
                and any(MARK in str(h.get('command') or '') for h in (g.get('hooks') or []) if isinstance(h, dict)))]
        if kept: hooks[ev] = kept
        else: hooks.pop(ev)
    if not hooks: cur.pop('hooks')
    if json.dumps(cur, sort_keys=True) == before: return False
    try: _write_json(p, cur); return True
    except OSError as e:
        logger.debug(f'could not retire hooks in {p}: {e}'); return False


def install(cwd: str, base: str = None, token: str = '', cmd: str = None) -> bool:
    """The per-checkout install (cwd/.claude/settings.local.json). Kept for the road that has not moved
    to user scope; a session now calls install_user + retire_project instead."""
    base = base or base_url()
    p = Path(cwd) / '.claude' / 'settings.local.json'
    cur = _read_json(p)
    hooks = cur.setdefault('hooks', {})
    if not isinstance(hooks, dict): hooks = cur['hooks'] = {}
    before = json.dumps(cur, sort_keys=True)
    _merge(hooks, EVENTS, {'type': 'command', 'command': command(base, token, 'claude'), 'timeout': 5}, MARK)
    if json.dumps(cur, sort_keys=True) == before: return False
    try: _write_json(p, cur)
    except OSError as e:
        logger.warning(f'could not write claude hooks to {p}: {e}'); return False
    if cmd is None: logger.info(f'claude hooks -> {p}'); return True
    v = cli_version(cmd)
    if supported(v): logger.info(f'claude hooks -> {p} (claude {v})')
    else: logger.warning(f'claude hooks -> {p} for claude {v or "unknown version"} - the events were validated for '
                         f'>= {".".join(map(str, MIN_VERSION))}; worker status from this session may be incomplete')
    return True


def _describe(tool: str, inp) -> str:
    from .gate import call_words              # ...the one naming of a call: a draft by what it is, never its body or raw arguments
    return call_words(tool, inp)


def _group(p: dict) -> str:
    """The id every hook of one AskUserQuestion shares: its questions themselves. Not the tool call's id - not every
    hook carries it (a PostToolUse without it named the same question differently, and an answered one stayed open);
    the same keying one question always had (request_id_for)."""
    from . import workerstate as ws
    return ws.group_key('|'.join(t for t, _ in _questions(p)))


def _questions(p: dict) -> list:
    """AskUserQuestion's questions as (text, choices) pairs, read off its tool_input."""
    out = []
    for q in (p.get('tool_input') or {}).get('questions') or []:
        text = str(q.get('question') or '').strip()
        if not text: continue
        labels = [str(o.get('label') or '') if isinstance(o, dict) else str(o) for o in (q.get('options') or [])]
        out.append((text, [l for l in labels if l.strip()]))
    return out


def asked_in_code(t, p: dict = None) -> bool:
    """Are this session's permission asks answered by Taskuary's gate in code (gate.answerer), never by a hook or the owner at a prompt: a coding
    session over ACP, or ANY run whose CLI session a live ACP connection of ours holds - a general chat, a routine, a one-shot (walk 35, 2026-11-30:
    a general chat over ACP carried the safety hook in its settings, so every call of Taskuary's own tools, already allowed by the ACP permit,
    was also his card and paused the turn). Decided by how the session runs now, never by what kind of agent it is."""
    from . import acp, terminal as term
    return term.is_acp(t) or acp.answers(str((p or {}).get('session_id') or ''))


def _events(t, p: dict) -> None:
    """The hook as a worker event (workerstate.py). A prompt submitted is Working; a question is Input
    needed with its text; a permission is Approval needed with the action; a turn that died on a wall
    is Stalled with the error; Stop is the response ending - never a finish (PW-226) - and it clears a
    stall, because the run spoke again. Nothing here is inferred from the screen."""
    from . import workerstate as ws
    st = getattr(t, 'store', None)
    if not st or not getattr(t, 'task_id', None): return
    ev, tid, sid = str(p.get('hook_event_name') or ''), t.task_id, t.sid
    t.launching = 0                         # its CLI is up and speaking: from here its own events and screen say whether it works (terminal.stable_phase_of)
    from . import background
    if not isinstance(getattr(t, 'bg', None), dict): t.bg = {}
    background.track(t.bg, p)
    def close(kinds, why):
        for r in ws.open_requests(ws.events(st, tid, sid)):
            if r['Kind'] in kinds and (r.get('Source') or 'api') != 'screen':
                ws.record(st, tid, sid, 'answered', request_id=r['RequestId'], text=why, source='hook')
    try:
        if ev == 'UserPromptSubmit':
            # the turn at work began now: its clock in the chat (codingchat.live_of `turnStarted`) - an ACP session's own turn set it already, once
            if not getattr(t, 'acp', False): t.turn_at = time.time()
            # ...including a turn Claude took because a background job reported. That one is marked: it is the agent
            # working again, not the owner speaking, so it must not overtake a question still open (open_requests)
            from .background import is_wake
            ws.record(st, tid, sid, 'working', text=ws.WAKE if is_wake(p.get('prompt')) else '', source='hook')
            from . import browserview
            browserview.tidy_soon(st, tid, sid)          # ...and the tabs its last turn left are put away as this one begins
            # ...AND ONLY HIS OWN WORDS MOVE THE CONVERSATION ON (recorded on the real CLI, 2026-11-15): every prompt did - a note another agent
            # left, a brief Taskuary typed - so his waiting reply greyed a second after a peer's note arrived and its agent was told "THE OWNER
            # MOVED ON". Whose a prompt is, by the record's one rule (sessionrecord.mark_briefs). Over ACP his line is heard as the turn
            # begins (acpcoding._begins, the conversation's own hand-over): nothing is set aside here a second time
            from . import sessionrecord
            his = not is_wake(p.get('prompt')) and any(x.get('k') == 'you' for x in sessionrecord.mark_briefs(tid, [{'k': 'you', 'text': str(p.get('prompt') or '')}]))
            if his and not getattr(t, 'acp', False):
                try:
                    from . import proposals
                    # ...said to it as Taskuary's next line: the prompt that passed them is already in (general.to_agent, the one road)
                    # ...and every card he wrote past, set aside as his line goes in (proposals.set_aside_drafts - the terminal's line is heard here)
                    # ...each card's new state is its event (events.card): the waiting room hands them over as its next line
                    now_ = time.time()
                    if proposals.set_aside_drafts(st, tid, now_):
                        from . import general
                        general.to_agent(st, tid, '')
                except Exception as e: logger.debug(f'task {tid}: a held step stayed pending - {e}')
            if not is_wake(p.get('prompt')):                # ...and the owner's words are their next move after a stop (outcomes.py)
                try:
                    from . import outcomes
                    outcomes.moved_on(st, tid, p.get('prompt'))
                except Exception as e: logger.debug(f'task {tid}: the prompt was not ledgered - {e}')
        # a tool that FAILED had its permission decided too - the run went on either way - and a request left open
        # read "waiting for your approval" over an agent that kept working until its next prompt
        elif ev == 'PostToolUseFailure': close(('approval_needed',), 'decided in the pane')
        elif ev == 'PostToolUse':
            # PostToolUse fires once the tool has COMPLETED - and AskUserQuestion completes when the owner
            # has answered it in the pane. Recorded as an open request, the question said "the agent asked you
            # something" from the moment it was answered until the next prompt, while the pane plainly
            # worked on (TQ-0631, 2026-09-18: input_needed at 14:23:55, turn_end at 14:29:52, no answer
            # between). It goes on the record as what it is: asked, and answered.
            if str(p.get('tool_name') or '') == 'AskUserQuestion':
                resp = p.get('tool_response') if isinstance(p.get('tool_response'), dict) else {}
                answers = resp.get('answers') if isinstance(resp.get('answers'), dict) else {}
                g = _group(p)
                for i, (text, choices) in enumerate(_questions(p), 1):
                    rid = ws.question_id(g, i)
                    ws.record(st, tid, sid, 'input_needed', request_id=rid, text=text, choices=choices, source='hook')
                    if rid not in {e['RequestId'] for e in ws.events(st, tid, sid) if e['Kind'] == 'answered'}:
                        ws.record(st, tid, sid, 'answered', request_id=rid, text=str(answers.get(text) or 'answered in the pane'), source='hook')
            # ...and a tool that RAN had its permission. The notification's request had nothing to close it
            # once the owner clicked yes in the pane - no hook fires for that - so the card said "stopped and
            # is waiting on you" over an agent mid-search, until its next prompt.
            close(('approval_needed',), 'granted in the pane')
        elif ev == 'PermissionRequest':
            if str(p.get('tool_name') or '') == 'AskUserQuestion':
                # a QUESTION, not a permission: Claude asks leave to run the tool that asks (measured 2026-09-20),
                # so every surface read "the agent needs your approval: AskUserQuestion {json}" over a chooser of
                # two plain options, and the chat had nothing to pick from. Recorded as what it is, with its
                # choices, under the id PostToolUse closes it by once the owner has picked.
                g = _group(p)
                for i, (text, choices) in enumerate(_questions(p), 1):
                    ws.record(st, tid, sid, 'input_needed', request_id=ws.question_id(g, i), text=text, choices=choices, source='hook')
            elif getattr(t, 'mode', 'full') == 'auto': pass     # a stranger's session: the permit door (permit) owns this card
            # OVER ACP NOTHING WAITS ON THE OWNER HERE (the owner, 2026-11-11: "Stop making popups for approvals"): the adapter asks for
            # every tool and Taskuary's own gate answers in code at once (gate.answerer) - what it holds is the one card with its
            # buttons. Claude fires this hook for each of those asks all the same, so a five-minute test run stood in the chat as "the
            # agent needs your approval" over a tool at work, with nothing to press. Only a terminal's own prompt is a stop
            elif asked_in_code(t, p): pass
            else:
                # the decision point itself, with the tool and what it wants to do - not a sentence about it
                text = _describe(str(p.get('tool_name') or 'a tool'), p.get('tool_input'))
                ws.record(st, tid, sid, 'approval_needed', request_id=ws.request_id_for(text), text=text, source='hook')
        elif ev == 'Notification':
            kind, msg = str(p.get('notification_type') or '').lower(), str(p.get('message') or '').strip()
            if asked_in_code(t, p): pass
            elif kind == 'permission_prompt' or (not kind and 'permission' in msg.lower()):
                # the generic sentence that FOLLOWS PermissionRequest's specific one, six seconds later: the
                # same stop recorded twice, and the newest won the card - "Claude needs your permission" over
                # "Edit taskuary/server.py" (measured 2026-09-20). It stands alone only when nothing else does.
                if not ws.open_requests(ws.events(st, tid, sid)):
                    text = msg or 'Claude needs your permission'
                    ws.record(st, tid, sid, 'approval_needed', request_id=ws.request_id_for(text), text=text, source='hook')
            elif kind in ('agent_needs_input', 'idle_prompt'):
                # the agent asking INSIDE its TUI - a chooser, a prompt - which no tool hook ever reports. Not the idle
                # notice a minute after a turn that left a shell running, though: Claude wakes itself when that job
                # reports, so it is waiting on its own work, not on you - and it flipped a working agent to "on you"
                # every turn (TQ-1059, 2026-10-13). A real ask (agent_needs_input) still counts.
                evs = ws.events(st, tid, sid)
                # ...nor the idle notice over an ask that already stands (the recorded coding walk, 2026-11-12: a minute after the agent asked to
                # be signed in, "Claude is waiting for your input" took the sign-in's place - no page shown, nothing to press), as the
                # permission notice already gives way to the request it follows
                # ...nor the idle notice a minute after a turn that ENDED (the same walk: every coding turn's answer was followed by "Agent asked
                # you: Claude is waiting for your input"): the turn's end already says the next move is his, in its own words
                if kind == 'idle_prompt' and (ws.open_requests(evs) or (evs and evs[-1]['Kind'] == 'turn_end')): pass
                elif not (kind == 'idle_prompt' and evs and ws.background_jobs(evs[-1])):
                    text = msg or 'Claude is waiting for your input'
                    ws.record(st, tid, sid, 'input_needed', request_id=ws.request_id_for(text), text=text, source='hook')
            elif kind == 'quota_auto_resume_fired': close(('stalled',), 'resumed after the limit lifted')
        elif ev == 'StopFailure':
            # THE WALL. A rate limit, a token ceiling, an overloaded API: the turn ends, the CLI sits at its
            # prompt, and on the screen that is indistinguishable from a question. Not terminal - Claude
            # can auto-resume and the owner can retry - so it is a request that stands until the run speaks.
            kind = str(p.get('error_type') or '').replace('_', ' ')
            message = str(p.get('error_message') or '').strip()
            text = ': '.join(x for x in (kind if kind.lower() != 'unknown' else '', message) if x)
            if not text: return
            ws.record(st, tid, sid, 'stalled', request_id=ws.request_id_for(text), text=text, source='hook')
        elif ev == 'Elicitation':
            text = f"{p.get('server_name') or 'an MCP server'} asks: {str(p.get('prompt') or '').strip()}"
            ws.record(st, tid, sid, 'input_needed', request_id=ws.request_id_for(text), text=text, source='hook')
        elif ev == 'ElicitationResult':
            text = f"{p.get('server_name') or 'an MCP server'} asks: {str(p.get('prompt') or '').strip()}"
            ws.record(st, tid, sid, 'answered', request_id=ws.request_id_for(text), text=str(p.get('response') or 'answered'), source='hook')
        elif ev == 'Stop':
            close(('stalled',), 'the run spoke again')
            # a CLI with no question tool (codex) asks with the marker: every line of it is a question, one group
            from . import selfclose
            said, signing = selfclose.signin_marker(str(p.get('last_assistant_message') or ''))
            said, turn = selfclose.turn_marker(said)
            said, asks = selfclose.ask_markers(said)
            ws.record(st, tid, sid, 'turn_end', text=said[:4000], source='hook', asks=bool(asks))
            # ...AND THE START IN FLIGHT IS OVER, as an ACP turn's end says (acpcoding._idle): a coding task's first turn in its terminal began
            # before its session existed, nothing took the mark off, and the chat read "working 15m" over his sign-in (the recorded walk, 2026-11-12)
            try:
                from . import general
                general.answered(tid, 0)
            except Exception as e: logger.debug(f'task {tid}: the start in flight was not let go of - {e}')
            if signing is not None or turn is not None:     # a marker a session still writes: the one road hand_over takes
                from . import browserview
                try: browserview.hand_over(st, tid, turn or '', signing or '', sid, sign_in=signing is not None, ended=True)
                except Exception as e: logger.warning(f'task {tid}: the step the agent handed over was not raised - {e}')
            try:                                        # the ledger: what the owner does next after a stop (outcomes.py); never breaks a hook
                from . import ci, outcomes
                agent = getattr(t, 'agent', '') or 'agent'
                outcomes.stopped(st, tid, f'agent:{agent}', facts={'pr': bool(ci.pr_of(st, tid)), 'agent': agent})
            except Exception as e: logger.debug(f'task {tid}: the stop was not ledgered - {e}')
            # ...with the choices it offered, a button each as on every road (general._file; walk 13): its answer still goes as words
            g = ws.group_key('|'.join(q for q, _ in asks)) if len(asks) > 1 else None
            for i, (q, c) in enumerate(asks, 1):
                ws.record(st, tid, sid, 'input_needed', request_id=ws.question_id(g, i) if g else ws.request_id_for(q),
                          text=q, choices=c, source='hook')
            # ...and a turn that asked only in its PROSE asked nothing here (the owner, 2026-11-10: "why would we ask anything in the
            # assistant rail? remove that no need for that ever"). A light model used to read every last message and write its own
            # wording of a question onto the row - over a card already standing in the task with the same ask. What the agent means
            # the owner to answer it asks with its question tool or its marker; a turn without one is parked, and its words are in the chat
            # the response ended, the WORK did not: a shell, a monitor or a subagent it left running and will be woken by
            # (background.py) - Claude's own list, else the jobs its hooks started (Copilot), else Claude's transcript.
            # Devin is not here on purpose: it does not wake for a background shell, so one left running is the owner's
            jobs = background.from_hook(p)
            if jobs is None: jobs = background.live(list(t.bg.values())) or (background.pending(p.get('transcript_path')) if 'claude' in _cli(t) else [])
            if jobs: ws.record(st, tid, sid, 'background', text=background.summary(jobs), choices=jobs, source='hook')
            # its subagents are light load on the one width (ingest.agent_load, the owner 2026-10-30): kept until the next Stop says
            # again, and fewer than before may let a queued agent start
            was, t.subagents = len(getattr(t, 'subagents', None) or ()), background.agents(jobs)
            if len(t.subagents) < was:
                from . import blackboard as bb
                bb.drain_later(st)
        elif ev == 'Interrupt': ws.record(st, tid, sid, 'turn_end', text='interrupted', source='hook')
        elif ev == 'SessionEnd':
            # the run's own ending, before the pty's EOF gets there - unless the process lives on, or it was signed out: the pane
            # opens it again for the sign-in (terminal.signed_out), so its worker never reads as gone
            if str(p.get('reason') or '') == 'logout': t.signed_out = True
            elif str(p.get('reason') or 'other') not in SESSION_GOES_ON:
                ws.record(st, tid, sid, 'disconnected', text=f"session ended ({p.get('reason') or 'other'})", source='hook')
    except Exception as e: logger.debug(f'worker event from hook skipped: {e}')


# DID A HEADLESS TURN END SHORT? A general agent's CLI is not woken by work it left in the background, so a turn ending "I have
# the mail side - I'm waiting for the app walkthrough to finish, then I'll write the brief" was filed as its answer, and the task
# read "researcher answered · agent waiting on you" over a brief that would never come (the owner, 2026-10-21). What the turn's own
# record says comes first (background.left: work it started still running, or all of it back) - "no model call where stored facts
# already answer" (2026-11-10); only where it cannot tell does a light model read it - never a phrase list. It used to file such a turn as the run FAILING and end the session; the owner, 2026-11-05: "failure
# means nothing to the user". Now it only says what the turn still waits on, to `then(why)` - the general agent wakes itself once to do it
# (general.GeneralSession.wake). Nothing is recorded: the session stays open and the turn's answer stands.
# ...asked as WHO MOVES NEXT (the recorded walk, 2026-11-11: "the reply went out; next I need her answers before I can research" was read
# as unfinished, and the agent was woken to say "I can't finish this in this turn" under its own answer; the light model read a wait on a
# third person as unfinished 4 times of 4 with the rule as an exception at the end, 0 of 5 with the question put this way)
ENDED_SYSTEM = ('You read the last message an agent wrote before its turn ended. Nothing will wake the agent again until a person writes '
                'to it - its owner, or someone answering on the task. Decide one thing: WHO MOVES NEXT? `unfinished` is true only where '
                'the next move is the agent\'s own and it stopped anyway: it says it is still waiting on work it started itself - something '
                'in the background, a sub-agent, a job still running - or promises to come back later with a result that nobody else has '
                'to supply. It is false wherever a PERSON moves next - the owner, the sender, a colleague, anyone it wrote to or drafted '
                'a reply for has to answer, decide, send or press first - even when it says what it will do once they have: that turn '
                'delivered its step, and their answer starts the next one. An answer that delivers the work, a question to the owner, or '
                'a plain statement that something cannot be done is false too. Reply with JSON only: '
                '{"unfinished": true or false, "why": "what it is still '
                'waiting on, in a few plain words; empty when unfinished is false", "asks_secret": true when the message asks the owner to '
                'give it a password, a sign-in code or other credentials, or to say where they are kept - else false}')
ENDED_WANT = {'type': 'object', 'properties': {'unfinished': {'type': 'boolean'}, 'why': {'type': 'string'}, 'asks_secret': {'type': 'boolean'}},
              'required': ['unfinished']}
SECRET = '(asks for a sign-in)'      # the judge's word for an answer that asked the owner for a password: its agent is told how a sign-in is done
_ENDED, _ENDED_MAX = {}, 256          # (sid, sha of the words) -> what it still waits on or '' - a Stop the spool replays costs nothing
BACKGROUND = True          # the suite turns the read off its own thread (tests/conftest.py); `wait` still reads


def waits_on(why: str) -> str:
    "What the turn still waits on, as the wake says it back (general.WAKE) - the model's why may begin \"waiting for ...\" itself."
    return re.sub(r'^\s*(still\s+)?waiting\s+(on|for)\s+', '', str(why or ''), flags=re.I) or 'work of its own'
def ended_short(why: str) -> str: return f"it ended its turn still waiting on {waits_on(why)}"


def held_for(store, tid: int, sid: str) -> bool:
    "A step of this session waiting on the task for the owner's Approve or Dismiss."
    from . import agentdesktop, workerstate as ws
    # ...and a desktop press the owner was told is ready in the app (agentdesktop.ready)
    if any(str(r.get('RequestId') or '').startswith(agentdesktop.READY) for r in ws.open_requests(ws.events(store, tid, sid))): return True
    for r in store._rows("SELECT DraftText FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,)):
        try: d = json.loads(r.get('DraftText') or '{}')
        except ValueError: continue
        if isinstance(d, dict) and d.get('sid') == sid: return True
    return False


# ...and never on a turn its own summary says is finished (the owner, 2026-11-09: a complete answer "ready for your Mark done" went back to
# "Working on this..." by itself). Only the turn's own nothing_left is taken as read: whether what is left is just the owner's press is the
# judge's call (ENDED_SYSTEM says so), never a word list
def finished(summ) -> bool: return isinstance(summ, dict) and summ.get('nothing_left') is True
def left_for_send(summ) -> bool: return isinstance(summ, dict) and bool(summ.get('drafted'))
def on_him(summ) -> bool: return isinstance(summ, dict) and any(str(x or '').strip() for x in summ.get('on_you') or [])
def waits_on_him(store, tid: int) -> bool:
    """A CARD OF ANY KIND WAITS FOR HIS PRESS OR ANSWER on the task (card.waiting - a letter, an act, a post, the landing question, the agent's
    question, a step on a page): he moves next, a stored fact. Walk 22, 2026-11-25 (Codex): only a letter counted, so a turn that raised a post
    card and stopped was read as short and woken - it "checked whether Taskuary kept the draft" and wrote a second answer under its own card."""
    from . import card
    return any(c['state'] == 'pending' for c in card.waiting(store, int(tid)))
def checks_back(store, tid: int) -> bool:
    """THE TASK'S AGENT IS ON THE CLOCK: a check-back stands on the task (checkback.of_task), whichever turn set it. Taskuary wakes its agent
    when that comes due - so "I'll check back in two days" is no turn that ended short. Recorded on the real CLI, 2026-11-13: two emails went,
    the agent set its check-back, and was woken ten seconds later to report that nobody had answered yet. And walk 14, 2026-11-24: a turn that
    leaned on the check-back set two turns earlier ("I'll check Friday 9 a.m.") was read as short - only a check-back of THIS turn counted -
    and woken with "Nothing wakes you once a turn ends" under "Checks back Fri 9 AM"; it kept its turn open and polled the mail for 16 minutes."""
    from . import checkback
    return bool(checkback.of_task(store.get_task(int(tid))))


def judge_ended(store, tid: int, sid: str, said: str, brain=None, wait: bool = False, then=None, summ=None, jobs=None):
    """Read a headless turn's last message for work it left unfinished; hand `then` what it still waits on, when it did - never a failure.
    `summ`: the turn's own summary - one that says it is finished (nothing_left) is never read. `jobs`: what the turn's record says of the
    work it put aside (background.left) - still running wakes it, [] (all back) does not, and only None leaves it to the model."""
    import hashlib
    from . import background
    if finished(summ): return
    # ...NOR ONE THAT LEFT A LETTER FOR THE OWNER'S SEND, by its own record (the summary's `drafted`): a person moves next - the rule the
    # judge is asked to apply, answered here by a stored fact, with no model call. The owner's live task, 2026-11-13: a turn rewrote the
    # reply and said one thing on it was still his; the model read that as asking him for a sign-in, the answer was taken back and its
    # agent woken with "you asked for a password" - and came back with a second letter to the same person under the first. Work the turn
    # itself put aside and that still runs (`jobs`) wakes it as before
    # ...NOR ONE WHOSE TASK HAS A CHECK-BACK STANDING (checks_back): its return is on the clock, a stored fact, and no wake before it is due
    # ...NOR WHILE A CARD STILL WAITS ON HIM, whichever turn left it and whatever its kind (waits_on_him): recorded on the real CLI, 2026-11-13 -
    # he sent the first of two emails, the agent said the second "hasn't been sent yet", the model read that as unfinished and it was woken
    # to answer "Only you can send the email. Nothing else is needed from me"
    # ...NOR ONE WHOSE SUMMARY LEFT A STEP ON HIM (its on_you): he moves next, by the turn's own record - on the Codex road each such read was a
    # whole `codex` session of its own, started beside the turn (the walk, 2026-11-21)
    if jobs is None and (left_for_send(summ) or on_him(summ) or checks_back(store, tid) or waits_on_him(store, tid)): return
    key = (str(sid), hashlib.sha1(said.encode('utf-8', 'replace')).hexdigest())
    def go():
        from . import workerstate as ws
        if jobs is not None: why = background.summary(jobs)
        elif key in _ENDED: why = _ENDED[key]
        else:
            try:
                from .llm import build_llm, ask_json
                b = brain or build_llm(store, job='judge')
                if not b: return
                v = ask_json(b, ENDED_SYSTEM, f"THE AGENT'S LAST MESSAGE:\n{said[-4000:]}", want=ENDED_WANT, need=('unfinished',)).data or {}
            except Exception as e: logger.debug(f'turn-end judge skipped for {sid}: {e}'); return
            if not isinstance(v, dict) or not isinstance(v.get('unfinished'), bool): return
            why = SECRET if v.get('asks_secret') is True else (' '.join(str(v.get('why') or '').split())[:300] or 'work of its own') if v['unfinished'] else ''
            if len(_ENDED) >= _ENDED_MAX: _ENDED.pop(next(iter(_ENDED)))
            _ENDED[key] = why
        logger.debug(f'turn-end judge for task {tid}: {why or "finished"}')
        if not why: return
        # ...and a turn that ended on a step held for the owner's Approve (shellgate, browsergate) is waiting on them, not short: it read
        # "Failed - it ended its turn still waiting on the owner to press Approve" with Try again over the held delete (2026-11-03)
        if held_for(store, tid, sid): return
        # ...only while that turn is still the newest word: the owner may have written since
        evs = [e for e in ws.events(store, tid, sid) if e['Kind'] not in ws.NOTES]
        if not evs or evs[-1]['Kind'] != 'turn_end' or evs[-1].get('Text') != said[:4000]: return
        if then:
            try:
                if why == SECRET:
                    from . import browserview
                    then('', browserview.ASKED_SECRET, said)
                else: then(waits_on(why))
            except Exception as e: logger.debug(f'task {tid}: the agent was not woken after its short turn - {e}')
    if wait: return go()
    if BACKGROUND: threading.Thread(target=go, daemon=True, name=f'turn-end-judge-{sid}').start()


def _cli(t) -> str:
    return os.path.basename(str((getattr(t, 'argv', None) or [''])[0])).lower()


def _same_dir(a: str, b: str) -> bool:
    """Codex reports the cwd it was given, which on Windows may be the 8.3 short spelling of ours."""
    norm = lambda x: os.path.normcase(os.path.normpath(os.path.realpath(str(x or ''))))
    try: return norm(a) == norm(b)
    except OSError: return os.path.normcase(os.path.normpath(str(a or ''))) == os.path.normcase(os.path.normpath(str(b or '')))


def _here(t, cwd: str) -> bool:
    "The folder a hook names is the pane's: where its process started, or the checkout it moved to with use_repo (repochoice)."
    return _same_dir(t.cwd, cwd) or _same_dir(getattr(t, 'opened_in', '') or t.cwd, cwd)


def receive(payload: dict, cli: str) -> dict:
    """A hook fired: find the session it belongs to (same checkout, same CLI, most recently active unless
    already bound to this CLI session id) and hand its observations to the witness."""
    from . import terminal as term, witness
    cwd, sid = str(payload.get('cwd') or ''), str(payload.get('session_id') or '')
    # `t.argv` first: the assistant's conversation is registered as a session too and it is not a
    # process - no argv, no checkout - so reading argv[0] to judge it raised IndexError and took the
    # whole hook with it, costing the coding agent beside it its said-and-did (2026-09-07).
    mine = [t for t in list(term.SESSIONS.values()) if t.alive and t.task_id and getattr(t, 'argv', None)
            and cli in os.path.basename(str(t.argv[0])).lower() and _here(t, cwd)]
    if not mine: return {'bound': False}
    # the pane's own id, or the one it was resumed from (Codex forks a resumed thread: terminal.open_session)
    t = next((x for x in mine if sid and sid in (getattr(x, 'ext_id', ''), getattr(x, 'resumed_from', ''))), None)
    if not t:
        # an unbound hook may claim a session only while that session is itself unbound. The hooks are
        # user-wide, so the owner's own CLI in the same folder used to be painted onto the agent's card -
        # and its Stop judged against the agent's task (audit 2026-09-02)
        free = [x for x in mine if not getattr(x, 'ext_id', '')]
        # ...and only by a session STARTING. Any event used to claim it, so another CLI already running in the folder -
        # the owner's own, or this checkout's other agents - took the pane with its next prompt or Stop and spoke for
        # the task from then on (2026-09-28: the owner's questions drawn as the agent asking). A pane's own CLI opens
        # with SessionStart; one already running never sends it. Claude panes are named at launch (terminal.
        # open_session); this is Codex's road until its rollout names the thread (witness).
        if str(payload.get('hook_event_name') or '') != 'SessionStart': return {'bound': False}
        if not free: return {'bound': False}
        t = max(free, key=lambda x: x.last); term.bind_ext(t, sid)
    if cli == 'claude':
        for n in witness.claude_notes(payload): t.witness.note(n)
        # a page the agent published is its output: keep the link (and a copy) on the task (claude_artifacts)
        if payload.get('hook_event_name') == 'PostToolUse' and payload.get('tool_name') == 'Artifact':
            from . import claude_artifacts
            res = payload.get('tool_response')
            claude_artifacts.capture(getattr(t, 'store', None), t.task_id, res if isinstance(res, dict) else None,
                                     res if isinstance(res, str) else '', by=getattr(t, 'agent', '') or 'agent')
        # ...and so is a Claude Doc it wrote with the Claude Docs connector - a different tool, a different answer (2026-10-06)
        elif payload.get('hook_event_name') == 'PostToolUse':
            from . import claude_artifacts
            if claude_artifacts.is_doc_create(payload.get('tool_name'), payload.get('tool_input')):
                claude_artifacts.capture_doc(getattr(t, 'store', None), t.task_id, payload['tool_input'], payload.get('tool_response'),
                                             by=getattr(t, 'agent', '') or 'agent')
    _events(t, payload)
    # ...and a commit or an edit it made is the task's own work, the only work its landing card counts (landing.saw)
    if payload.get('hook_event_name') == 'PostToolUse':
        try:
            from . import landing
            landing.saw(getattr(t, 'store', None), t.task_id, str(payload.get('tool_name') or ''), payload.get('tool_input'))
        except Exception as e: logger.debug(f'task {t.task_id}: a tool call was not noted for its landing - {e}')
    # ...and whatever Reason Network showed this agent goes on its task (reasonnet.on_hook): never a reason to fail the hook
    try:
        from . import reasonnet
        reasonnet.on_hook(getattr(t, 'store', None), t.task_id, payload)
    except Exception as e: logger.debug(f'reason network note skipped: {e}')
    # Stop is an observation like the rest: the agent finished a RESPONSE, not the task. Nothing closes
    # on it - only `taskuary --done` (selfclose.declare) or the owner ends a task (2026-09-24). The answer
    # used to carry a `closing` flag for a judge that no longer exists; nothing read it.
    return {'bound': True, 'sid': t.sid}


def _pane(payload: dict, cli: str):
    """The live pane this hook's session is BOUND to - never a free one: an ask is held only for a pane of ours."""
    from . import terminal as term
    cwd, sid = str(payload.get('cwd') or ''), str(payload.get('session_id') or '')
    return next((t for t in list(term.SESSIONS.values()) if t.alive and t.task_id and getattr(t, 'argv', None)
                 and cli in os.path.basename(str(t.argv[0])).lower() and _here(t, cwd)
                 and sid and sid in (getattr(t, 'ext_id', ''), getattr(t, 'resumed_from', ''))), None)


def _general(payload: dict, sid: str = '', task: str = ''):
    """A general agent's headless chat (general.GeneralSession) - no argv, no cwd, no pane, so _pane never finds it, and its
    browser acts went straight through while its brief said they were held (the owner's computer-use walk, 2026-10-25). Bound by
    the session id its own --settings hook names (browser_settings), else by its CLI's conversation id once a turn gave it one."""
    from . import terminal as term
    from .general import GeneralSession
    csid = str(payload.get('session_id') or '')
    t = term.SESSIONS.get(str(sid)) if sid else None
    if not isinstance(t, GeneralSession):
        t = next((s for s in list(term.SESSIONS.values()) if isinstance(s, GeneralSession) and csid and s.cli_sid == csid), None)
    # ...else by the task its own settings name (general_settings): one live chat per task, before its first turn gave it a conversation id
    if t is None and str(task or '').isdigit():
        t = next((s for s in list(term.SESSIONS.values()) if isinstance(s, GeneralSession) and s.alive and s.task_id == int(task)), None)
    return t if t is not None and t.alive and t.task_id else None


def browser_settings(sid: str) -> str:
    """Claude's --settings for ONE general chat with a browser: the browser hook, naming this session (`?sid=`), whatever user_wide()
    says. The user-wide hook can't tell a headless chat from the owner's own Claude, and on a second home there is none at all - so
    the hold rides with the session (2026-10-25). Claude ADDS these to the user's hooks; the strictest answer wins."""
    return _session_file(f'browser-{sid}', {'hooks': {'PreToolUse': [_browser_hold(sid)]}})


# ...AND EVERY PANE OF OURS CARRIES THE GATE IN ITS OWN SETTINGS, FAILING CLOSED (red team round 7: on his real install a coding pane had only
# the user-wide hook, which must stay non-blocking for his own Claude outside Taskuary - so `pkill -STOP` on the server timed it out and the
# next push ran unjudged). The pane's copy names itself (OWN_GATE), and the user-wide copy of the same call is answered by it (own_gate)
OWN_GATE, GATED_FILE = 'own=1', 'claude-gated-'
def gate_hold() -> dict:
    cmd = browser_command(base_url(), agent_token(), wait=PRESS_WAIT).replace(BROWSER_MARK, f'{BROWSER_MARK}?{OWN_GATE}', 1)
    return {'matcher': BROWSER_MATCH, 'hooks': [_ours(cmd)]}


# THE CLI'S OWN ASK IS HIS CARD (the owner, 2026-11-30: its safety asks - Claude's even under --dangerously-skip-permissions - are always brought
# to his card, never answered by Taskuary, never left hanging in a headless run): Claude's PermissionRequest on a session of ours files it as
# one card, kind cli_safety_ask, and the call waits for his press (presswait). Over ACP the same ask comes as request_permission (gate.answerer)
# and this hook steps aside (asked_in_code): one road per ask
SAFETY_MARK = '/api/hooks/claude/safety'
def safety_hold(base: str = None, token: str = None) -> dict:
    cmd = browser_command(base or base_url(), agent_token() if token is None else token, wait=PRESS_WAIT).replace(BROWSER_MARK, SAFETY_MARK, 1)
    return {'matcher': '*', 'hooks': [_ours(cmd, 'PermissionRequest')]}


def safety(payload: dict, sid: str = '', task: str = '') -> dict:
    """Claude's own permission ask on a session of ours, put to him as his card and waited on at the call: his Approve allows it, his Dismiss
    denies it as his no. {} where it is not ours, or runs over ACP (its ask comes to gate.answerer) - Claude's own flow, as ever."""
    from . import gate, presspolicy as pp, presswait, readgate, shellgate
    if str(payload.get('tool_name') or '') == 'AskUserQuestion': return {}          # ...a question, answered as one (ask)
    t = _pane(payload, 'claude') or _general(payload, sid, task)
    st = getattr(t, 'store', None) if t else None
    if not t or not st or asked_in_code(t, payload) or getattr(t, 'mode', 'full') == 'auto': return {}     # ...a stranger's: the permit door (permit)
    tool, inp = str(payload.get('tool_name') or 'a tool'), payload.get('tool_input') if isinstance(payload.get('tool_input'), dict) else {}
    dec = lambda ok, why='': {'hookSpecificOutput': {'hookEventName': 'PermissionRequest', 'decision': {'behavior': 'allow'} if ok else
                                                     {'behavior': 'deny', 'message': why or gate.reason(out) or gate.HELD_SAID}}}
    # ...TASKUARY'S OWN TOOLS NEVER WAIT FOR HIM (the owner, 2026-11-30: only destruction, paying or danger): own_store runs, as the ACP road's
    # gate reads them - a step of theirs that writes is its own card, raised by the tool itself
    if gate.own_tool(gate.tool_of({'name': tool})['server']): return dec(True)
    cmd, cwd = str(inp.get('command') or '') if tool in ('Bash', 'PowerShell') else '', str(payload.get('cwd') or getattr(t, 'cwd', '') or '')
    ps = readgate.tool_paths(inp, cwd=cwd) if not cmd else []
    ask = pp.act('cli_safety_ask', f'{_describe(tool, inp)}'[:300], tool=tool, folder=str(ps[0]) if ps and ps[0] else '', where='')
    out = shellgate.check(st, t.task_id, t.sid, cmd, tool if cmd else 'Bash', cwd, about=str(inp.get('description') or ''), reads=[ask], waits=True)
    if not out.get('wait'): return dec(False)
    got, said = presswait.wait(out['wait'], PRESS_WAIT - 30, gone=lambda: getattr(t, 'alive', True) is False)
    return dec(True) if got == presswait.APPROVED else dec(False, said if got == presswait.DISMISSED else '')


def own_gate(payload: dict) -> bool:
    "Is this call a pane's of ours whose own settings carry the gate (gate_hold) - so the user-wide hook's copy of it is already judged?"
    t = _pane(payload, 'claude')
    return bool(t) and any(GATED_FILE in str(a) for a in getattr(t, 'argv', None) or ())


def carries_gate(argv) -> bool:
    "Does this Claude launch's own --settings (Claude keeps the last) carry the gate, failing closed - so every outside tool reaches it?"
    fs = [str(n) for a, n in zip(argv, [*argv[1:], '']) if a == '--settings'] + [str(a)[11:] for a in argv if str(a).startswith('--settings=')]
    try: d = json.loads(Path(fs[-1]).read_text(encoding='utf-8')) if fs else {}
    except (OSError, ValueError): return False
    return any(isinstance(g, dict) and g.get('matcher') == BROWSER_MATCH and any(h.get('onFailure') == 'block' for h in g.get('hooks') or [])
               for g in ((d.get('hooks') or {}).get('PreToolUse') or []) if isinstance(d, dict))


def _browser_hold(sid: str) -> dict:
    from urllib.parse import quote
    cmd = browser_command(base_url(), agent_token(), wait=PRESS_WAIT).replace(BROWSER_MARK, f'{BROWSER_MARK}?sid={quote(str(sid))}', 1)
    return {'matcher': BROWSER_MATCH, 'hooks': [_ours(cmd)]}


def _session_file(name: str, d: dict) -> str:
    from . import config
    p = config.home() / 'sessions'; p.mkdir(parents=True, exist_ok=True)
    f, want = p / f'{name}.json', json.dumps(d, indent=1)
    try:
        if not f.exists() or f.read_text(encoding='utf-8') != want: f.write_text(want, encoding='utf-8')
    except OSError as e: logger.warning(f'session settings {name} not written: {e}'); return ''
    return str(f)


def not_his() -> dict:
    "The settings that keep the owner's own CLAUDE.md, and all under his ~/.claude, out of a run - which no --setting-sources does."
    return {'claudeMdExcludes': [f'{Path.home().as_posix()}/.claude/CLAUDE.md', f'{Path.home().as_posix()}/.claude/**']}


def not_his_file(base: str = '') -> str:
    """One --settings file for a run that reads none of the owner's own setup: `base` (a settings file the run already carries - Claude keeps
    only the last one it is given) with not_his merged in. '' when it cannot be written."""
    import hashlib
    try: d = json.loads(Path(base).read_text(encoding='utf-8')) if base else {}
    except (OSError, ValueError): d = {}
    d = {**(d if isinstance(d, dict) else {}), **not_his()}
    return _session_file(f"headless-{hashlib.sha1(json.dumps(d, sort_keys=True).encode()).hexdigest()[:12]}", d)


def general_settings(task_id, sid: str = '') -> str:
    """Claude's ONE --settings for a general task's session, which reads none of the owner's own Claude setup (the owner, 2026-11-09:
    a WhatsApp task's agent read their coding-style guide, their plugins' skills, and searched mail through their claude.ai connector).
    --setting-sources leaves out their user settings - and with them the user-wide hooks this app reports through - so Taskuary's
    own hooks ride here, with the browser hold naming its chat; their own CLAUDE.md, which no setting source reaches, is excluded.
    Claude keeps only the last --settings it is given, so this is the whole file."""
    d = {'hooks': session_hooks(), **not_his()}
    # ...THE SHELL HOLD NAMES ITS TASK (the real-CLI walks, 2026-11-12): a chat's session is found by its CLI's conversation id, which its
    # first turn has not given it yet - so a delete held in that turn passed the hook unread, was held at the ACP permission instead, and
    # the agent heard only "User refused permission": never the hold's own words, and it told the owner the step "waits for your approval"
    # ...and its browser hold on that SAME hook (sid): a second hook to the same door ran the whole shell gate twice on every shell call
    from urllib.parse import quote
    q = f'?task={int(task_id)}' + (f'&sid={quote(str(sid))}' if sid else '')
    for h in d['hooks']['PreToolUse']:
        if h.get('matcher') == BROWSER_MATCH: h['hooks'] = [{**x, 'command': x['command'].replace(BROWSER_MARK, f'{BROWSER_MARK}{q}', 1)} for x in h['hooks']]
    for h in d['hooks']['PermissionRequest']:          # ...and the CLI's own ask names its chat the same way (safety)
        h['hooks'] = [{**x, 'command': x['command'].replace(SAFETY_MARK, f'{SAFETY_MARK}{q}', 1)} for x in h['hooks']]
    return _session_file(f'general-{task_id}' + (f'-{sid}' if sid else ''), d)


def ask(payload: dict, wait: float = None) -> dict:
    """AskUserQuestion, before it draws its form: record the questions as one group. The owner's own task: {} at once -
    Claude draws its form and the owner answers it in the terminal. A stranger's session: HOLD while the owner answers in
    the Assistant or on the phone; answered, return the answers as the tool's input and no form is drawn. Not our
    pane, released, or out of time: {} - Claude draws its form and the terminal answers as it always did."""
    from . import workerstate as ws
    if str(payload.get('tool_name') or '') != 'AskUserQuestion': return {}
    t = _pane(payload, 'claude')            # AskUserQuestion is Claude's own tool, asked through Claude's hook
    st = getattr(t, 'store', None) if t else None
    if not t or not st: return {}
    qs, g = _questions(payload), _group(payload)
    if not qs: return {}
    rids = [ws.question_id(g, i) for i in range(1, len(qs) + 1)]
    # the questions first, then the hold: a card read between the two must never show "held" with nothing to answer
    for rid, (text, choices) in zip(rids, qs):
        ws.record(st, t.task_id, t.sid, 'input_needed', request_id=rid, text=text, choices=choices, source='hook')
    # THE OWNER'S OWN TASK IS ASKED IN ITS OWN TERMINAL (the owner, 2026-10-21: "no need to add a layer on the terminal. Just
    # show the emoji terminal stopped and that will tell the user to answer the question"). Held, the pane sat on "running
    # PreToolUse hook" looking stuck. Now Claude draws its form at once; the open request just recorded is what puts the
    # task in the waiting-on-you lane (👋 "asked you: ...") on the rail, the Board and the agent's work line, and PostToolUse
    # closes it once picked. Only a stranger's session (mode 'auto') is still held for the owner to answer outside it.
    if getattr(t, 'mode', 'full') != 'auto': return {}
    # ...and held ONLY when the page shows them. Claude sits on "running PreToolUse hook" for as long as this holds, with
    # nothing in the pane, so a hold nobody can see is the agent hung for nine minutes: a question asked again word for
    # word after it was answered (its id is the words, and that id is answered), or a card refused as another run's.
    # Not shown, not held - Claude draws its form in the pane at once.
    shown = {e['RequestId'] for e in ws.open_requests(ws.events(st, t.task_id, t.sid))}
    if not set(rids) <= shown:
        logger.info(f'task {t.task_id}: a question the page would not show was not held - the pane asks it')
        return {}
    ws.hold(t.task_id, t.sid, g, rids)
    got = ws.wait_held(g, ASK_WAIT if wait is None else wait)
    if not got: return {}
    inp = dict(payload.get('tool_input') or {})
    inp['answers'] = {text: got[rid] for rid, (text, _c) in zip(rids, qs)}
    return {'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'allow',
                                   'permissionDecisionReason': 'answered by the owner in Taskuary', 'updatedInput': inp}}


def reason(payload: dict, wait: float = None) -> dict:
    """Before one of OUR sessions uses a Reason Network tool (reasonnet.pre_tool). Not our pane, or the card off: {} - the call
    is Claude's and Reason's as it always was."""
    from . import reasonnet
    tool = str(payload.get('tool_name') or '')
    if not tool.startswith(reasonnet.TOOL): return {}
    t = _pane(payload, 'claude')            # Reason's hook is only installed for Claude (reasonnet: Claude takes its MCP, no hooks)
    st = getattr(t, 'store', None) if t else None
    if not t or not st: return {}
    return reasonnet.pre_tool(st, t.task_id, run_sid(payload, t.task_id), tool[len(reasonnet.TOOL):], payload.get('tool_input') or {}, wait)


def browser(payload: dict, sid: str = '', task: str = '', own: bool = False) -> dict:
    """Before one of OUR sessions runs a shell command, a file tool or an outside MCP tool: the one check point (gate.check, gate._mcp) - a
    step that leaves the machine, deletes outside its folder, reads outside the task's folders or sends through an outside tool is held for
    the owner. Not our pane, not one of those tools: {} at once - the call is Claude's. (A press in the browser or on the desktop is held
    where it runs, gate.main.) `own`: the hook rode in our session's own settings (sid, task, gate_hold)."""
    from . import presswait
    tok = presswait.RAISED.set(raised := [])
    try: out = _browser(payload, sid, task, own)
    finally: presswait.RAISED.reset(tok)
    # ...A CALL THAT RAISED HIS CARD WAITS AT IT (the owner, 2026-12-01: "for action cards or approval cards it can hold up writing until that's
    # clear then move on"): a click the browser's gate held, an outside tool that sends - his press does it, once, and what came of it is this
    # call's answer (pressed); a shell line's own wait carries its token instead
    if raised and out and not out.get('wait') and (t := _gated(payload, sid, task)) is not None: out = {**out, 'hold': raised[-1], 'task': int(t.task_id)}
    return out
def _browser(payload: dict, sid: str = '', task: str = '', own: bool = False) -> dict:
    from . import gate, readgate, shellgate
    tool, inp = str(payload.get('tool_name') or ''), payload.get('tool_input') or {}
    cmd = str(inp.get('command') or '') if tool in ('Bash', 'PowerShell') else ''
    m = _outside(tool)
    t = _gated(payload, sid, task)
    st, cwd = getattr(t, 'store', None) if t else None, str(payload.get('cwd') or getattr(t, 'cwd', '') or '')
    # ...an outside tool from a session whose own settings carry the gate, which cannot be told: it waits (fail closed), never runs unjudged
    if m and (not t or not st): return gate.deny(gate.unjudged('its session was not found')) if (sid or task or own) else {}
    if not t or not st: return {}
    if m:
        how, why = gate._mcp(st, 'claude', *m, t.task_id, inp if isinstance(inp, dict) else {})
        return {} if how == gate.ALLOWED else gate.deny(why)
    w = tool in readgate.WRITE_TOOLS
    paths = readgate.tool_paths(inp, cwd=cwd) if w or tool in readgate.READ_TOOLS else None
    if paths and tool in readgate.LIST_TOOLS: paths = readgate.listed(paths)
    # ...A WRITE PASSES THE SAME GATE AS A READ (red team F2): a Write to Taskuary's config, its package or a startup folder ran unasked
    out = gate.check(st, t.task_id, t.sid, cmd, cwd, tool, about=str(inp.get('description') or ''), paths=paths, write=w,
                     replaces=tool in readgate.WHOLE_TOOLS, waits=True)
    if w and not out: readgate.wrote(t.task_id, paths)      # ...what it wrote is its own work: reading it back is never asked (readgate.wrote)
    return out


def pressed(payload: dict, token: str, held: dict, sid: str = '', task: str = '') -> dict:
    """A call of ours held for his press, waiting at the call (presswait) on the permits' threads: his Approve lets it run - the CLI runs it and
    its turn goes on - his Dismiss is its answer, as his no. No press before the hook gives up, or the session gone: the held line, and the card
    stays for his press to run the step later."""
    from . import gate, presswait, readgate
    t = _gated(payload, sid, task)
    bare = {k: v for k, v in held.items() if k not in ('wait', 'hold', 'task')}
    if held.get('hold'):
        # ...HIS PRESS DID IT (his click, his outside call): what came of it is this call's answer - the CLI never runs it a second time
        from .agenttools import wait_for
        said = wait_for(t.store, t.task_id, [held['hold']], gone=lambda: getattr(t, 'alive', True) is False) if t is not None and getattr(t, 'store', None) else None
        if not said: return bare
        came = f"Not run by you - it was the owner's card, and Taskuary did it at his press. What came of it:\n{said}"     # ...his press's result, not a no
        return gate.deny(came)
    got, said = presswait.wait(token, PRESS_WAIT - 30, gone=lambda: t is not None and getattr(t, 'alive', True) is False)
    if got == presswait.APPROVED:
        if str(payload.get('tool_name') or '') in readgate.WRITE_TOOLS:        # ...what it was let write is its own work (readgate.wrote)
            readgate.wrote(getattr(t, 'task_id', None), readgate.tool_paths(payload.get('tool_input') or {}, cwd=str(payload.get('cwd') or '')))
        return {'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'allow', 'permissionDecisionReason': 'the owner approved it on his card'}}
    return gate.deny(said) if got == presswait.DISMISSED and said else bare


def _outside(tool: str):
    "(server, tool) of an MCP tool that is not Taskuary's own (nor Reason Network's, which has its own hook) - else None."
    from . import agenttools, reasonnet
    m = re.match(r'^mcp__(.+?)__(.+)$', tool or '')
    return m.groups() if m and m[1] != agenttools.SERVER and not tool.startswith(reasonnet.TOOL) else None


def _gated(payload: dict, sid: str = '', task: str = ''):
    "The session of OURS whose shell, file or outside tool this hook speaks for - None for any other call: the owner's own Claude, another tool."
    from . import readgate
    name = str(payload.get('tool_name') or '')
    if name not in readgate.WRITE_TOOLS + readgate.READ_TOOLS + ('Bash', 'PowerShell') and not _outside(name): return None
    return _pane(payload, 'claude') or _general(payload, sid, task)


def unjudged(payload: dict, sid: str = '', task: str = '', why: str = '') -> dict:
    """The gate's answer where it has none (GATE_WAIT): a step of one of our sessions is refused and said so - it never runs unjudged; any
    other call is Claude's as ever. A session that cannot be looked up either is taken for ours."""
    from . import gate
    try: ours = _gated(payload, sid, task) is not None
    except Exception: ours = True
    return gate.deny(gate.unjudged(why)) if ours else {}


def run_sid(payload: dict, tid: int) -> str:
    """The run a stranger session's hook speaks for, as workerstate keys it: Taskuary's OWN session id, never Claude's
    conversation id. Recorded under Claude's, the permit's card was discarded as another run's and the agent held for
    days with nothing to answer (task 10 live check). The pane bound to this payload, else the task's live session,
    else - a headless run, no session of ours - the CLI's id, which workerstate keeps while no live run owns the task."""
    from . import workerstate as ws
    t = _pane(payload, 'claude')            # the permit hook is Claude's (origin.session_settings)
    if t and t.task_id == tid: return str(t.sid)
    live = ws._live(tid)
    return str(live.sid) if live else str(payload.get('session_id') or '')


def permit(payload: dict, tid: int, wait: float = None, store=None) -> dict:
    """A stranger's session whose reviewer will not decide: the request is the owner's, and the agent HOLDS until they
    answer Allow or Deny - no timeout here, the hook's own 7 days is the outer edge. Released (the session ended) is a
    refusal, and so is any answer but Allow. Allow is this ONE call; it grants nothing further."""
    from . import workerstate as ws, redact
    sid, inp = run_sid(payload, tid), payload.get('tool_input')
    inp = inp if isinstance(inp, dict) else {}
    from .sessionrecord import DRAFT_SHOWN, drafting
    # a draft by what it is, never its body (sessionrecord.hide_draft)
    what = redact.secrets(str(inp.get('command') or inp.get('url') or inp.get('file_path') or inp))[:600]
    if drafting(payload.get('tool_name'), inp): what = DRAFT_SHOWN
    g = ws.group_key(f'permit:{tid}:{sid}:{time.time_ns()}')        # a new group per call, so one Allow can never cover the next
    rid = ws.question_id(g, 1)
    # the hold BEFORE the card: an answer that lands between the two would find nothing to release and the wait would never end
    ws.hold(tid, sid, g, [rid])
    try: shown = ws.record(store, tid, sid, 'approval_needed', request_id=rid, text=f"The agent wants to use {payload.get('tool_name') or 'a tool'}: {what}",
                           choices=['Allow', 'Deny'], source='hook')
    except Exception:
        with ws._HELD_LOCK: ws.HELD.pop(g, None)          # a failed card must not leak a hold nobody can release
        raise
    if not shown:
        # a card refused (another run owns the task) is a hold nobody can see or answer: the agent waited out the hook's
        # seven days on "running hook" with nothing on the page. Refused now, and the agent is told why.
        with ws._HELD_LOCK: ws.HELD.pop(g, None)
        return {'hookSpecificOutput': {'hookEventName': 'PermissionRequest', 'decision': {
            'behavior': 'deny', 'message': "Taskuary could not put this request in front of the owner (another run holds the task), so it is refused"}}}
    got = ws.wait_held(g, wait)
    # released: the card must not stay open, and a late answer must not be typed into whatever pane has the task now
    if got is None: ws.record(store, tid, sid, 'answered', request_id=rid, text='the session ended before you answered', source='hook')
    ok = bool(got) and str(got.get(rid) or '').strip().lower() == 'allow'
    dec = {'behavior': 'allow'} if ok else {'behavior': 'deny', 'message': 'the owner did not allow it' if got else
           'Taskuary closed before the owner answered' if ws.STOP.is_set() else 'the session ended before the owner answered'}
    return {'hookSpecificOutput': {'hookEventName': 'PermissionRequest', 'decision': dec}}


# ── Codex's spool: the hook appends, we tail ─────────────────────────────────────────────────────
BOM16 = b'\xff\xfe'

def decode_spool(raw: bytes) -> list:
    """The payload lines in a spool, however cmd encoded them. Under Codex, cmd's redirect wrote UTF-16
    with a byte-order mark (measured 2026-09-20); a plain shell writes UTF-8. Segments are split on the
    mark and each decoded in its own encoding, then split into lines."""
    # ...but the mark is written ONCE, at the file's start, and the tailer reads from where it left off - so every chunk after
    # the first arrived WITHOUT it, was decoded as UTF-8 with the NULs stripped, and a payload carrying one curly quote, dash
    # or bullet broke as JSON and was dropped. Codex's Stop was one: TQ-0887 sat at "agent working" over a pane that had
    # finished and asked (the owner, 2026-09-30). A segment is UTF-16 when its bytes SAY so - NULs in every other place.
    def utf16(seg: bytes) -> bytes | None:
        if len(seg) < 4: return None
        for s in (seg, seg[1:]):                      # a chunk can start one byte off the character grid
            odd = s[1::2]
            if odd and odd.count(0) > len(odd) * 0.3 and s[0::2].count(0) < len(odd) * 0.1: return s
        return None
    out = []
    for i, seg in enumerate(raw.split(BOM16)):
        if not seg: continue
        wide = seg if i > 0 else utf16(seg)
        text = wide[:len(wide) // 2 * 2].decode('utf-16-le', 'replace') if wide is not None else seg.decode('utf-8', 'replace')
        out += [l.strip() for l in text.replace('\x00', '').splitlines() if l.strip()]
    return out


class CodexSpool(threading.Thread):
    """Tail the spool and hand every payload to receive(cli='codex'). One per process."""
    def __init__(self, path: str, every: float = 0.5):
        super().__init__(daemon=True, name='codex-hooks')
        self.path, self.every, self.pos, self.stop = path, every, 0, threading.Event()

    def feed(self, raw: bytes) -> int:
        n = 0
        for line in decode_spool(raw):
            try: p = json.loads(line)
            except ValueError: continue
            if not isinstance(p, dict): continue
            try: receive(p, cli='codex'); n += 1
            except Exception as e: logger.debug(f'codex hook ignored: {e}')
        return n

    def run(self):
        while not self.stop.wait(self.every):
            try:
                if not os.path.exists(self.path): continue
                size = os.path.getsize(self.path)
                if size < self.pos: self.pos = 0                      # truncated: start over
                if size == self.pos: continue
                with open(self.path, 'rb') as f:
                    f.seek(self.pos); raw = f.read()
                # a payload mid-write ends without a newline; leave it for the next pass
                cut = max(raw.rfind(b'\n'), raw.rfind(b'\n\x00'))
                if cut < 0: continue
                self.feed(raw[:cut + 2 if raw[cut:cut + 2] == b'\n\x00' else cut + 1]); self.pos += cut + (2 if raw[cut:cut + 2] == b'\n\x00' else 1)
            except Exception as e: logger.debug(f'codex spool: {e}')


_SPOOL = None

def start_codex_spool(path: str = None) -> CodexSpool:
    """Start tailing (once). The spool is ours: it is emptied on start so yesterday's events are not replayed."""
    global _SPOOL
    if _SPOOL and _SPOOL.is_alive(): return _SPOOL
    path = path or spool_path()
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True); open(path, 'wb').close()
    except OSError as e: logger.debug(f'codex spool not reset: {e}')
    _SPOOL = CodexSpool(path); _SPOOL.start()
    return _SPOOL


