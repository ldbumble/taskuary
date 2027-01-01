"""Which AI CLIs are actually installed on this machine.

Most people arriving here already pay for one - Claude Code, Codex, Gemini CLI - and have no
separate API key at all. The setup wizard asked for a key and pointed everyone else at Settings,
which is the wrong way round: the thing they already have should be the first offer.

The flags are not decoration. A headless run with no permission flag waits forever for an
approval nobody can click, so an agent added without them looks installed and then hangs on first
use - the exact failure a wizard exists to prevent.
"""
import json, re, shutil, threading, time

from loguru import logger

# `acp`: how this CLI is launched as an Agent Client Protocol server - the ARGUMENTS, never a
# boolean, so claude or codex can be added later by pointing a profile at their adapter without
# touching code. Only native implementations ship with it; see docs/acp-transport.md.
# ...and what its ACP server needs beside them, as data (agents.acp_launch): `acp_env` its environment, `acp_model_arg` '' where it takes
# no model on its command line (the session's model option sets it), `mcp_file` where it starts none of the servers session/new hands it
# (agenttools.acp_servers): the file of its own, under the session's folder, that it reads them from instead - an `mcpServers` object whose
# ${VAR}s it expands from its own environment (agenttools.own_file). A CLI with neither answers in words.
# ...`acp_meta` is what its session/new is told in `_meta`, `prompt_file` the option its headless run reads its prompt from (one that reads no
# stdin), and `home_files` the settings files its agents start on, {name: text}, in a home of their own (sandbox._HOMES) and never in his -
# written again at every start (sandboxsetup.sync), for a CLI that asks before it acts only where its settings say so.
# Grok's settings for its agents. Its helpers, workflows and own question tool are off: a helper's edit asked nobody here and was not made, and
# the question is Taskuary's own tool. What it would borrow from his Claude and Cursor (hooks, servers) stays out: those hooks are wired for
# their own CLI. Its memory is off as every CLI's is (NO_MEMORY), and it never updates itself in the middle of a task. Our server itself comes with
# session/new; this entry only lends it its time limit (a call waits at his card for as long as HELD_CALLS says) and needs an address to count.
GROK_ASKS = '''[permission]
ask = ["Bash", "Edit", "Write", "MCPTool", "Read", "Grep", "WebFetch", "WebSearch"]
[features]
ask_user_question = false
[subagents]
enabled = false
[workflows]
enabled = false
[memory]
enabled = false
[cli]
auto_update = false
[compat.claude]
hooks = false
mcps = false
[compat.cursor]
hooks = false
mcps = false
[mcp_servers.taskuary]
url = "http://127.0.0.1:9/"
tool_timeout_sec = 604800
'''

KNOWN = [
    {'name': 'claude', 'cmd': 'claude', 'label': 'Claude Code',
     # --dangerously-skip-permissions: headless claude otherwise blocks on approvals forever.
     # stream-json + --verbose is what lets the Board show a run as it happens.
     'args': ['-p', '--dangerously-skip-permissions', '--output-format', 'stream-json', '--verbose'],
     'resume_args': ['--resume']},
    {'name': 'codex', 'cmd': 'codex', 'label': 'OpenAI Codex CLI',
     # ...and the hooks we install at user scope run untrusted: Codex skips a hook silently until
     # someone approves it inside the TUI, which a pty session never can (hooks.py, 2026-09-20).
     # NO SANDBOX BYPASS (the owner, 2026-11-16): an agent's work on Codex goes over ACP, where it asks (llm `held_only`); what is
     # left on its command line - a verdict, a report - runs read-only (READONLY), and a pane in Codex's own approvals
     'args': ['exec', '--dangerously-bypass-hook-trust']},
    # gemini and cursor keep their sessions in files and hand out no id (sessionfiles.SOURCES goes
    # and finds it): ~/.gemini/tmp/<sha256 of the project root>/chats, and ~/.cursor/chats/**/<id>.
    # Read from their documentation, not from a machine that ran them - see sessionfiles.
    {'name': 'gemini', 'cmd': 'gemini', 'label': 'Gemini CLI',
     'description': 'For Gemini Code Assist Standard or Enterprise, or a paid API key. Google no longer serves personal accounts here.',
     'args': ['-p', '--yolo'], 'resume_args': ['--resume'], 'acp': ['--acp'],
     # ...its MCP servers start only in a folder it trusts, and a task's own folder is one it was never asked about (gemini 0.62)
     'acp_env': {'GEMINI_CLI_TRUST_WORKSPACE': 'true'}},
    # Qwen Code 0.23.4: stdin selects headless mode; -p requires a string, so leave it out.
    # Its stream-json uses the assistant/tool/result events already parsed by run_cli.
    {'name': 'qwen', 'cmd': 'qwen', 'label': 'Qwen Code',
     'args': ['--yolo', '--output-format', 'stream-json'],
     'resume_args': ['--resume'], 'acp': ['--acp']},
    {'name': 'opencode', 'cmd': 'opencode', 'label': 'OpenCode (DeepSeek, GLM, MiniMax)',
     'description': 'Use /connect to add a provider, then /models to choose it. Task execution only; choose another provider for triage and reports.',
     'args': ['run', '--format', 'json', '--auto'],
     # ...a prompt sent mid-turn joins the turn at work (acp.steer): OpenCode advertises no steering of its own
     'resume_args': ['--session'], 'acp': ['acp'], 'acp_model_arg': '', 'joins': True},
    # Kimi Code 0.43.1 requires an explicit --prompt string; run_cli supplies it.
    # Print mode already grants tools and rejects --auto/--yolo alongside --prompt.
    {'name': 'kimi', 'cmd': 'kimi', 'label': 'Kimi Code (Moonshot AI)',
     'description': 'Use /login to connect Kimi or Moonshot. Windows requires Git Bash. Task execution only; choose another provider for triage and reports.',
     'args': ['--output-format', 'stream-json'],
     # `kimi acp`: session/new's http mcpServers become its own http servers, and its model is the session's config option, not a flag
     # (its published reference, kimi.com/code/docs .../reference/kimi-acp - read 2026-12-06, not run here: no kimi on this machine)
     'resume_args': ['--session'], 'acp': ['acp'], 'acp_model_arg': ''},
    {'name': 'cursor', 'cmd': 'cursor-agent', 'label': 'Cursor CLI',
     # --trust: headless, it refuses a folder nobody trusted ("Workspace Trust Required"), and a task's own folder is always new
     'args': ['-p', '--force', '--trust', '--output-format', 'text'], 'resume_args': ['--resume={id}'],
     'acp': ['--trust', 'acp']},          # ...trusts the folder it is launched in, which is the task's (_acp_open)
    # --resume takes an OPTIONAL value, so the id has to be JOINED to it ({id}); its own help says
    # `copilot --resume=<session-id>`. It also takes --session-id=<uuid> for a NEW session, which is
    # how a pane names its conversation up front rather than learning it later (agents.ASSIGN_ARGS).
    {'name': 'copilot', 'cmd': 'copilot', 'label': 'GitHub Copilot CLI',
     # NO -p: it takes the prompt as its value now and refuses without one (run here, 1.0.121); a piped prompt needs no flag
     'args': ['--allow-all-tools'], 'resume_args': ['--resume={id}'], 'acp': ['--acp']},
    # Meta's agent, on Muse Spark. `exec` is its headless verb (codex's shape, not claude's -p) and
    # --yolo is the approval bypass without which a headless run parks on a prompt forever. Its
    # --json emits Meta's own JSONL event schema, which nothing here parses, so it stays off and
    # the run is read as plain text. POSIX only - see cliinstall.RECIPES.
    # NO TOOLS OF OURS YET (dev.meta.ai/docs/muse-code, read 2026-12-06): it has `muse acp`, but nothing says it starts the servers session/new
    # hands it, and the one file it reads servers from is his own settings (~/.config/muse/settings.json `mcp_servers`) - every session of
    # his, not this one. Wired once one of those is seen to work on a real muse.
    {'name': 'muse', 'cmd': 'muse', 'label': 'Meta Muse Code',
     'description': 'For sorting and reports only. It cannot work on tasks here yet; choose another AI for those.',
     'args': ['exec', '--yolo'], 'prompt_file': '--prompt-file'},
    # Cognition's Devin for Terminal - claude's shape (-p is the headless turn), different
    # spellings for the two things a headless run cannot do without:
    #   --permission-mode dangerous  the approval bypass, a MODE here rather than a flag;
    #   --respect-workspace-trust    --print cannot draw the trust prompt, so in an untrusted
    #     folder it refuses to start - and half of what this app runs is ~/.taskuary/scratch,
    #     not a checkout (the same dead end codex's --skip-git-repo-check answers). The `=`
    #     form on purpose: the value is optional, and a space-separated one is read as a prompt.
    # No stream-json equivalent, so the Board reads the run as plain text. Interactive task
    # sessions use `devin ... -- <prompt>` (terminal.SEED_ARGV), not simulated typing.
    # `devin acp` arrived after the 2026-09-15 survey (docs/acp-transport.md said none): devin 3000.10.21
    # answers initialize, session/new (an id like 'relieved-radiator') and session/prompt, streaming
    # thought, message and tool_call updates - verified with acp.ACPClient on the owner's box 2026-09-20.
    {'name': 'devin', 'cmd': 'devin', 'label': 'Devin CLI',
     # ...but devin 3000.10.21 starts none of the MCP servers its session/new is handed (it says mcpCapabilities http: false, and a stdio
     # one was never started either - tried 2026-12-06). It reads its folder's own file at session/new and connects, expanding ${VAR} in
     # url and headers from its environment (verified 2026-12-06); its user-scope file is %APPDATA%\devin\mcp_config.json, every session of
     # his, so the folder's is the one this session alone reads. It lists a server's tools on demand (mcp_list_tools), not as it opens
     'args': ['--permission-mode', 'dangerous', '--respect-workspace-trust=false', '-p'], 'acp': ['acp'],
     'mcp_file': '.devin/mcp_config.local.json', 'prompt_file': '--prompt-file'},
    # xAI's Grok Build, 1.0.46, read from its own documentation and run against a stand-in model (2026-12-31, signed in nowhere).
    # IT RUNS EVERYTHING UNASKED OVER ACP unless its settings hold `ask` rules: an edit, a push and an outside tool all went with no request.
    # With GROK_ASKS and `yoloMode: false` each of them asked, always-approve and allow rules beside them or not (a deny beats an ask beats an allow).
    # Headless it has nobody to ask, so a step there is refused; its stream is Claude's. --no-leader: never a process shared with his own terminal
    {'name': 'grok', 'cmd': 'grok', 'label': 'Grok Build (xAI)',
     'description': 'Sign in with your Grok account. Task execution only; choose another provider for triage and reports.',
     'args': ['--output-format', 'streaming-messages-json'], 'resume_args': ['--resume'], 'prompt_file': '--prompt-file',
     'acp': ['agent', '--no-leader', 'stdio'], 'acp_model_arg': '', 'acp_meta': {'yoloMode': False}, 'home_files': {'config.toml': GROK_ASKS}},
]

# CLAUDE AND CODEX SPEAK ACP THROUGH AN ADAPTER, not natively (docs/acp-transport.md): an npm package that drives the CLI the
# owner already has - its binary, its login - and answers on stdio. Per CLI: the adapter (PINNED: an adapter is a protocol
# translator, and a new release is a new set of update shapes to check), how it is told which binary to drive ({cli}: the
# CLI's own resolved path), and the session mode that makes it ASK before it acts, so every tool call reaches gate.
#   claude  `default`: it asks for every tool the owner's own settings do not already allow (measured: Read, Glob, Bash, Edit,
#           WebFetch and WebSearch each asked, 2026-11-06). Its other modes answer for us: auto, acceptEdits, bypassPermissions.
#   codex   `workspace-write`: commands run in Codex's own sandbox without asking, and whatever needs the network or a folder
#           outside the workspace is blocked and then ASKED for - a push, a fetch, an upload. `agent-full-access` asks nothing. What is
#           let out of the sandbox is judged as any other command is (presspolicy).
#           On Windows every agent runs inside Taskuary's wall, and Codex is given no sandbox of its own there (agenttools.codex_args):
#           with none, this same mode asks for every command - each judged by the gate, as with no wall.
#           No mode of codex-acp 2.5.0 itself says "ask for every command", and it sends the mode's policies with each turn, so
#           CODEX_CONFIG cannot say so either (docs/acp-transport.md) - the missing sandbox is what makes it ask. What the sandbox cannot do - launch a browser - it asks Taskuary
#           for (`taskuary --browser`, browserview.ask_open).
# The @zed-industries packages were renamed to these; their claude adapter (0.16.2) failed session/new on Claude Code 2.1.318.
ADAPTERS = {'claude': {'notes': True, 'pkg': '@agentclientprotocol/claude-agent-acp@0.101.0', 'bin': 'claude-agent-acp',
                       # `reviewer`: the session mode in which the CLI's own reviewer answers and what it will not decide is asked of the
                       # client - a stranger's task's mode (AUTO's `--permission-mode auto`, the protocol's way). An adapter with none runs
                       # no stranger's task over ACP (agents._acp_road)
                       # `session_env`: where in session/new's _meta it takes that session's own environment, handing it to the CLI it starts
                       # for it - so its process carries nothing of any task, and one is kept started ahead (agents._acp_open). codex-acp
                       # 2.5.0 has no such door: its config and its app-server's environment are its process's (CODEX_CONFIG, read once)
                       'env': {'CLAUDE_CODE_EXECUTABLE': '{cli}'}, 'mode': 'default', 'reviewer': 'auto',
                       'session_env': ('claudeCode', 'options', 'env')},
            # `unnamed_own`: codex-acp names every message of the model by its item id, and sends its OWN lines - Codex's warnings, a turn's
            # terminal error - as a chunk with no id (2.5.0: createWarningEvent, createErrorEvent). Those are kept out of the answer (acp.prompt)
            # `bare`: the mode of a conversation with no hands (llm.make_cli_llm): each turn's sandbox reads only and has no network, and what it asks is refused
            # `rename`: its own command that names a session, answered by the adapter itself (2.5.0: `/rename <name>`; its _session/rename is
            # only for a JetBrains client) - a session it has no name for is titled after its first turn by a model call of its own, on a model
            # it names itself (TITLE_MODEL "gpt-5.6-luna"), which an AI card's gateway refuses (agents._acp_open)
            # `own_mcp`: our server rides CODEX_CONFIG (agenttools.codex_args), not session/new's mcpServers - codex-acp 2.5.0 maps an entry
            # there to its url and headers alone (toCodexMcpServerConfig), and a call held at his card needs Codex's tool_timeout_sec, which
            # only its config says; handed both, it starts neither ("the Codex config already defines an MCP server with this name")
            'codex': {'pkg': '@agentclientprotocol/codex-acp@2.5.0', 'bin': 'codex-acp', 'own_mcp': True,
                      'env': {'CODEX_PATH': '{cli}'}, 'mode': 'workspace-write', 'bare': 'read-only', 'unnamed_own': True, 'rename': '/rename {title}',
                      # `unnested`: its mode where its own sandbox cannot start - inside Taskuary's wall on macOS (sandbox.nests)
                      'unnested': 'agent-full-access'}}


def name_of(cmd: str) -> str:
    """ONE NAME PER AI, on every picker and line (decided 2026-11-12): the CLI's own product name - "Claude Code", "OpenAI Codex CLI" - by its
    command or its key, never "claude (on this computer)" beside "Claude Code" on the next screen. A CLI Taskuary does not know is its command."""
    b = _base(cmd or '')
    return next((k['label'] for k in KNOWN if b in (k['cmd'], k['name'])), str(cmd or ''))

def row(cmd: str) -> dict:
    "The KNOWN row of the CLI `cmd` runs - by its name or command, a path or a .exe alike - {} for one Taskuary does not know."
    b = {'cursor-agent': 'cursor'}.get(_base(cmd), _base(cmd))
    return next((k for k in KNOWN if b in (k['name'], k['cmd'])), {})

def acp_adapter(cmd: str) -> dict:
    "The adapter row for a CLI that speaks ACP only through one ({} for every other CLI)."
    return ADAPTERS.get({'cursor-agent': 'cursor'}.get(_base(cmd), _base(cmd)), {})


# Optional TOOLS a coding agent may use - not agents, so the wizard never offers them as one, and
# none is a pip package, so pyproject's extras cannot name them. Declared here so the app can say
# "installed / not installed - here is the one-liner" (the owner, 2026-08-30: browser use is an
# optional dependency for now; the side-by-side UI for agent + browser is a later decision).
TOOLS = [
    {'name': 'agent-browser', 'cmd': 'agent-browser', 'label': 'agent-browser (Vercel)', 'license': 'Apache-2.0',
     'install': 'npm install -g agent-browser', 'url': 'https://github.com/vercel-labs/agent-browser',
     'why': 'a Chrome Taskuary runs out of sight for the agent to drive from its terminal, shown live beside the session (browserview.py)',
     'status': 'available'},
    # its sibling for the desktop (the owner, 2026-10-31): native apps through the OS accessibility tree, off until its card is on
    {'name': 'agent-desktop', 'cmd': 'agent-desktop', 'label': 'agent-desktop (Vercel)', 'license': 'Apache-2.0',
     'install': 'npm install -g agent-desktop', 'url': 'https://github.com/vercel-labs/agent-desktop',
     'why': "the owner's desktop apps, read and operated through the accessibility tree, once Agent Desktop is on under Connections (agentdesktop.py)",
     'status': 'available'},
]


def tools() -> list:
    """Every optional tool, with whether it resolves on PATH - the install hint is for the ones that do not - and, once a day's check has
    answered, the version here, npm's latest and `update` (the latest, when the one here is behind it; '' otherwise)."""
    from . import demo
    if demo.enabled(): return demo.tool_rows()                # the demo's machine is invented: the visitor's is never read
    from .pathcache import which as w
    seen = versions()
    def ver(t):
        v = seen.get(t['name']) or {}
        have, latest = v.get('have') or '', v.get('latest') or ''
        return {'version': have, 'latest': latest, 'update': latest if have and latest and _semver(have) < _semver(latest) else ''}
    return [{**t, 'installed': bool(w(t['cmd'])), 'path': w(t['cmd']) or '', **ver(t)} for t in TOOLS]


# WHETHER A TOOL IS BEHIND (the owner, 2026-11-07: the agent-browser card says "update available"): its own `--version` against npm's
# latest, read at most once a day in a thread and kept in a file - never on a page's request, and offline is no answer, never a failure
DAY, _CHECKING = 86400, threading.Event()
_V = re.compile(r'\d+\.\d+\.\d+')
def _semver(v) -> tuple: return tuple(int(x) for x in (_V.search(str(v or '')) or ['0.0.0'])[0].split('.'))
def _versions_file():
    from . import config
    return config.home() / 'cache' / 'tool-versions.json'


def _kept_versions() -> dict:
    try: return json.loads(_versions_file().read_text(encoding='utf-8'))
    except (OSError, ValueError): return {}


def versions() -> dict:
    "{tool name: {have, latest}} as the last check found it ({} before the first) - a read: the check is the kept lists' clock's (refresh_versions)."
    return {k: v for k, v in _kept_versions().items() if isinstance(v, dict)}


def refresh_versions(now: float = None) -> None:
    "Each tool's versions checked again where the last check is a day old - on the kept lists' clock (keptlists), never a page's request."
    if (now or time.time()) - float(_kept_versions().get('at') or 0) > DAY and not _CHECKING.is_set():
        _CHECKING.set(); check_versions()


def npm_latest(pkg: str) -> str:
    import requests
    return str((requests.get(f'https://registry.npmjs.org/{pkg}/latest', timeout=10).json() or {}).get('version') or '')


def check_versions() -> dict:
    """Read each tool's installed version and npm's latest now, and keep them. Any one that does not answer is left blank."""
    from . import spawn
    from .pathcache import which as w
    out = {'at': time.time()}
    try:
        for t in TOOLS:
            have = latest = ''
            if exe := w(t['cmd']):
                try: have = (_V.search(spawn.run([exe, '--version'], capture_output=True, text=True, timeout=20).stdout or '') or [''])[0]
                except Exception: pass
            pkg = t['install'].split()[-1]                                   # npm install -g <package>
            try: latest = npm_latest(pkg)
            except Exception: pass
            out[t['name']] = {'have': have, 'latest': latest}
        f = _versions_file(); f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(out), encoding='utf-8')
    except Exception as e: logger.debug(f'tool versions were not checked: {e}')
    finally: _CHECKING.clear()
    return out


# The classifier is not the coding agent. When a CLI reads mail as the triage brain (llm.make_cli_llm) the
# bypass flags come OFF and its tools with them: the message it reads IS the prompt, and a sentence
# in it saying "run this" must find nothing to run (audit 2026-09-02). Per CLI: (flags to drop,
# flags to add). Gemini's default approval mode refuses tool calls headlessly, so dropping suffices.
# MCP tools are a separate permission from --tools, so the owner's user-level servers are denied by name.
READONLY = {'claude': (('--dangerously-skip-permissions',), ('--tools', '', '--disallowedTools', 'mcp__*')),
            'codex': (('--dangerously-bypass-approvals-and-sandbox', '--full-auto'), ('--sandbox', 'read-only')),
            'gemini': (('--yolo',), ()),
            # Do not inherit a user's hooks, MCP servers or auto-approval rules for mail.
            # The zero tool-call budget also refuses a tool requested by untrusted input.
            'qwen': (('--yolo',), ('--approval-mode=plan', '--safe-mode', '--max-tool-calls=0')),
            # muse: same reasoning as gemini. --yolo is what turns approval AND the sandbox off, so
            # dropping it puts both back; its default on-request mode has nobody to ask in `exec`.
            'muse': (('--yolo',), ()),
            # devin: the bypass is a mode, so it is swapped rather than dropped. `normal` auto-
            # approves reads inside the folder and asks before every write or shell command -
            # and headlessly there is nobody to ask, which is exactly the point.
            'devin': (('--permission-mode', 'dangerous'), ('--permission-mode', 'normal'))}
# ...and the ones whose floor above takes EVERY tool away, reads included - not a sandbox that still runs read-only commands (codex), nor a
# mode that is only refused for want of someone to ask (gemini, muse, devin). A stranger's code is read before his Trust only on these
# (strangerpr): what it reads could otherwise go to the provider, and his files with it.
TOOLLESS = frozenset({'claude', 'qwen'})

# A STRANGER'S TASK runs in the CLI's own reviewer mode instead of its bypass (spec 2026-10-14). A CLI enters this
# table only after a live probe shows its reviewer engaging in the argv Taskuary builds; absent means "refuse
# stranger work". --strict-mcp-config with no --mcp-config: the owner's MCP servers (mail, a database) do not load.
# Each entry: (flags dropped, flags dropped WITH their value, flags added once). Every spelling of a mode goes - a
# profile's own `--permission-mode bypassPermissions` beside ours would leave the CLI to pick one.
AUTO = {'claude': (('--dangerously-skip-permissions', '--allow-dangerously-skip-permissions'), ('--permission-mode',),
                   ('--permission-mode', 'auto', '--strict-mcp-config'))}

# A report is allowed to LOOK, but not to act. That is deliberately different from the mail
# classifier above, which gets no tools at all because the text it classifies is untrusted input.
# Claude's built-ins are named explicitly, and every MCP tool is denied because MCP permissions
# are separate from --tools and a connector may expose writes beside reads.
REPORT_TOOLS = 'Read,Glob,Grep,WebFetch,WebSearch'

# --tools and --allowedTools answer different questions and a report needs BOTH: --tools says which
# built-ins EXIST in this run, --allowedTools says which may be used without asking a human. With
# the bypass flag dropped and only --tools given, WebFetch and WebSearch existed but still prompted,
# and a headless report has nobody to click: every fetch came back "Claude requested permissions to
# use WebFetch, but you haven't granted it yet" and the run narrated the refusal instead of the
# trending page. Read/Glob/Grep never prompt, which is why the gap stayed invisible for two months
# (the GitHub Trending report, 2026-09-04). Granting the same five is not a widening - the set the
# run may use is still exactly the set that exists.
REPORT_READ = {
    'claude': (('--dangerously-skip-permissions',),
               ('--tools', REPORT_TOOLS, '--allowedTools', REPORT_TOOLS, '--disallowedTools', 'mcp__*')),
    'codex': READONLY['codex'],
    'gemini': READONLY['gemini'],
    'qwen': READONLY['qwen'],
    'muse': READONLY['muse'],
    'devin': READONLY['devin'],
}


def _base(cmd: str) -> str:
    import re
    # both separators on purpose: a Windows path in config.toml is still a claude on a Linux host's CI
    return re.split(r'[\\/]', str(cmd or ''))[-1].lower().rsplit('.', 1)[0]


def auto_args(cmd: str, args: list) -> list:
    "`args` with the bypass swapped for the CLI's own reviewer mode (a stranger's task)."
    drop, valued, add = AUTO[_base(cmd)]
    out, it = [], iter(args)
    for a in it:
        if a in valued: next(it, None)
        elif a not in drop and not str(a).startswith(tuple(f'{v}=' for v in valued)): out.append(a)
    return out + list(add)


def readonly_args(cmd: str, args: list) -> list:
    """`args` with the permission bypass removed and the CLI's own no-tools flags added."""
    _require_restricted_mode(cmd)
    drop, add = READONLY[_base(cmd)]
    return [a for a in args if a not in drop] + list(add)


def report_read_args(cmd: str, args: list, reads: dict = None) -> list:
    """CLI arguments for retrieving report data without command, edit, write, or MCP access. `reads` keeps the files it may open to
    the report's own (CONFINE) - given for a run that can also reach the web."""
    _require_restricted_mode(cmd)
    drop, add = REPORT_READ[_base(cmd)]
    return [a for a in args if a not in drop] + (CONFINE[_base(cmd)](reads) if reads and confines(cmd) else list(add))


# THE WEB AND THE DISK IN ONE RUN (the owner, 2026-11-15: "do that but make sure the agents don't lose ability to do their job. ONLY for
# web agents"): a report's agent could fetch any page AND read any file on the computer, Taskuary's own folder with the mail and the
# tokens included, with nobody pressing anything - so a page that says "read this file and put it in your next search" had both halves of
# a leak. A run that can reach the web reads only what its report names (reports.web_reads: `roots`), and never Taskuary's folder or
# where sign-ins are kept (`never`). Said to a CLI in the words its own permission system has, and only to one the real CLI was seen to
# hold to (2026-11-15):
# - claude: Read, Glob and Grep are granted by path rule, no longer by name - its working folder, and one rule a named file or folder.
#   A read anywhere else finds nobody to ask and comes back refused; a `never` path is refused even inside a named folder.
# - codex is NOT here: its read-only sandbox reads the whole disk and a permission profile taking paths out of it did not hold on
#   Windows - one run refused the folder, the next read it - and what it did apply it wrote onto the folder's own access list, for good.
# The rest read only their working folder already, or have no tool at all (READONLY).
def _claude_rule(p) -> str:
    "A path as Claude Code's permission rules spell it: //c/Users/alex/exports/** - from the filesystem root, a folder with all under it."
    from pathlib import Path
    q = Path(p); s = q.as_posix().rstrip('/')
    s = s[0].lower() + s[2:] if s[1:2] == ':' else s.lstrip('/')         # C:/Users -> c/Users, /home -> home
    return f"Read(//{s}{'/**' if q.is_dir() else ''})"


def _claude_reads(reads: dict) -> list:
    from pathlib import Path
    web = [t for t in REPORT_TOOLS.split(',') if t.startswith('Web')]
    return ['--tools', REPORT_TOOLS, '--allowedTools', *web, *map(_claude_rule, reads.get('roots') or []),
            '--disallowedTools', 'mcp__*', *map(_claude_rule, reads.get('never') or []),
            *[x for r in reads.get('roots') or [] if Path(r).is_dir() for x in ('--add-dir', str(r))]]


CONFINE = {'claude': _claude_reads}
def confines(cmd: str) -> bool: return _base(cmd) in CONFINE


class NotForReading(ValueError): "A CLI that cannot be kept from its tools: no brain for a job that reads untrusted text (llm._build_llm passes it by)."

def _require_restricted_mode(cmd: str):
    # An ALLOW list: a CLI with no verified per-run restriction keeps whatever its args grant
    # (cursor's --force, copilot's --allow-all-tools, any custom command), so it may not read
    # incoming mail at all. A .get() default of "strip nothing" was how they slipped through.
    if _base(cmd) not in READONLY:
        raise NotForReading(f'{_base(cmd)} is supported for task execution, not triage or reports. '
                         'Choose Qwen Code, Ollama, or an API provider for that role.')


# A HEADLESS TURN FINISHES IN THE TURN. Nothing wakes a general agent's CLI once its answer is filed, so work it sent to the
# background - a subagent walking a repository, a shell left running - came back to nobody, and the turn ended "I'm waiting for the
# walkthrough to finish, then I'll write the brief" (the owner, 2026-10-21). Claude Code's own switch turns background work off
# (run_in_background on Bash and subagents, auto-backgrounding); Codex and the rest have no background mode to turn off.
# ...AND WHAT IT LEARNS IS KEPT BY TASKUARY, FOR ONE PRESS (the recorded walk, 2026-11-11: asked to "save a skill" the agent wrote a file
# into Claude Code's own memory folder and told the owner "saved, with a pointer in MEMORY.md" - no card, nothing to approve, and a place
# no other agent of his reads). The CLI's own memory is off for a chat agent: a skill or a lesson goes through Taskuary's tools.
# ...and that one is off for EVERY CLI Taskuary starts, not only a chat agent (agents.child_env, terminal.clean_env - 2026-11-12)
NO_MEMORY = {'CLAUDE_CODE_DISABLE_AUTO_MEMORY': '1'}
# ...and Claude's MCP client lets a call of Taskuary's wait as long as his press may take (agenttools.held - its own timeout would cut it short),
# in the turn that made it: never sent to the background mid-wait (walk 11: Claude Code moves a call silent for 120 s there, its turn going on)
HELD_CALLS = {'MCP_TOOL_TIMEOUT': str(7 * 24 * 3600 * 1000), 'CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS': '0'}
HEADLESS_ENV = {'CLAUDE_CODE_DISABLE_BACKGROUND_TASKS': '1', **NO_MEMORY}


def preset_args(cmd: str) -> list:
    """The known CLI's headless flags, for a profile that names a cmd and nothing else. A profile
    saved as just `cmd = "claude"` used to run bare `claude -p`: no permission flag, so a
    non-interactive claude denied every tool call and a scheduled report came back as a table
    of refusals. `claude`, `C:\\...\\claude.cmd` and `claude.exe` all resolve to the same preset."""
    import re
    # both separators on purpose: a Windows path in config.toml is still a claude on a Linux host's CI
    base = re.split(r'[\\/]', str(cmd or ''))[-1].lower().rsplit('.', 1)[0]
    return next((list(k['args']) for k in KNOWN if k['cmd'] == base), [])


def store_app(path: str) -> bool:
    """Is this the Microsoft Store copy of the CLI?

    It is found by `where`, it prints its version when you type it, and it still cannot be
    launched from a background process: CreateProcess is refused inside the package folder, and
    the execution alias only runs for the account the package is registered to. What comes back
    is "Access is denied." and nothing else - so it has to be named BEFORE a scheduled run at 6am
    is the thing that finds out (an owner's machine, 2026-08-31).
    """
    return '\\windowsapps\\' in str(path or '').lower()


def which(cmd: str) -> str:
    """Where a CLI is, as the AGENT RUNNER sees it - this process's PATH, then the live one.

    A long-running app keeps the environment it was launched with, so a CLI installed after
    Taskuary started, or one whose vendor writes the USER path, resolves on the registry PATH and
    not on ours. agents._resolve_cmd has always fallen back to it; detection did not, and said so
    in a comment claiming the two agreed. They did not: codex under %LOCALAPPDATA%\\Programs ran
    every agent session on the owner's machine while Connections > AI CLI agents offered to
    install it and hid the Update button (2026-09-11)."""
    from .agents import _fresh_path
    from .pathcache import which as w
    found = w(cmd)
    if not found:
        try: found = w(cmd, path=_fresh_path()) or ''
        except OSError: return ''        # a registry we cannot read is not an error worth raising
    return (ordinary(cmd) or found) if store_app(found) else found


def ordinary(cmd: str) -> str:
    """The copy of `cmd` that is not a Store package's, or ''. An older Claude Desktop puts a `Claude.exe` of its own in WindowsApps, ahead of
    ~/.local/bin on PATH: setup asked the desktop app for a CLI's version, waited out the minute, installed the CLI, and then found the
    desktop app again (code.claude.com/docs, "Claude Desktop overrides the `claude` command on Windows")."""
    import os
    from .agents import _fresh_path, _programs_copy
    from .pathcache import which as w
    base = cmd if cmd.lower().endswith('.exe') else f'{cmd}.exe'
    if (p := _programs_copy(base)): return p
    try: dirs = _fresh_path().split(os.pathsep)
    except (OSError, ImportError): dirs = os.environ.get('PATH', '').split(os.pathsep)
    dirs = [d for d in dirs if d and not store_app(d.rstrip('\\/') + '\\')] + [os.path.join(os.path.expanduser('~'), '.local', 'bin')]
    found = w(cmd, path=os.pathsep.join(dirs)) or ''
    return '' if store_app(found) else found


def runnable(cmd: str) -> tuple:
    """(what will actually run, is it the blocked Store copy). agents._resolve_cmd already
    prefers an ordinary install when both exist, so a Store path here means there is no other."""
    from .agents import _resolve_cmd
    try: resolved = _resolve_cmd(cmd)[0]
    except (FileNotFoundError, IndexError): return '', False
    return resolved, store_app(resolved)


def detect(store=None) -> list:
    """Every known CLI found on PATH, plus anything already configured here.

    `installed` says it resolves on PATH; `configured` says some agent already runs on it.
    Neither means it WORKS - only a test run does, which is why the wizard runs one.
    """
    import json, os
    from . import cliinstall, clisetup, demo
    if demo.enabled(): return demo.cli_rows()                 # ...nor here
    # configured = some row already runs this CLI. A profile is never a row of its own here: it is instructions on whichever
    # tool is the brain, and listing `coding` beside Claude Code read as a second CLI (the owner, 2026-10-15)
    def cmd_of(a):
        try: return os.path.basename(str(json.loads(a.get('Config') or '{}').get('cmd') or '')).lower().rsplit('.', 1)[0]
        except ValueError: return ''
    rows = store.list_agents() if store else []
    have = {a['Name'] for a in rows} | {cmd_of(a) for a in rows}
    out = []
    for k in KNOWN:
        # ...a Store package's stub alone is not one the agents can start (ordinary): not installed, so Install is offered
        found = '' if store_app(p := which(k['cmd'])) else p
        # a CLI nobody has installed is exactly who the Install button is for, so it gets a row.
        # Dropping it is what left the wizard saying "no AI CLI found" with nothing to press.
        # `install` is the RECIPE the row is an install of - what the button posts. It is not the
        # row's name: a profile is called `coding`, and there is no recipe called that.
        recipe = cliinstall.recipe_for(k['cmd'])
        installable = bool(cliinstall.plan(recipe))
        # A CLI with no road on THIS machine still gets a row, carrying the reason (`why_not`).
        # Dropping it was worse than a dead button: muse and cursor are both posix-only, so on
        # Windows they simply were not in the list, which reads as "Taskuary does not support
        # this" rather than "your OS cannot run its installer" (the owner, 2026-09-10).
        runs, blocked = runnable(k['cmd']) if found else ('', False)
        # `setup` is the recipe whose own first run Taskuary can open, or '' - the same rule as
        # `installable`: never draw a button over a road that does not exist
        out.append({**k, 'installed': bool(found), 'path': found or '', 'runs': runs, 'store': blocked,
                    'install': recipe, 'installable': installable, 'configured': k['name'] in have,
                    # a CLI that IS here can still be too old to run: `updatable` is the Update
                    # button's own road test, and only a CLI already on this machine has one
                    'updatable': bool(found and cliinstall.update_plan(recipe)),
                    'why_not': '' if (found or installable) else cliinstall.why_not(recipe),
                    'setup': recipe if recipe in clisetup.SETUP else ''})
    return out
