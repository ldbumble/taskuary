"""CLI setup for first run, the Agents page and the walkthrough.

Run the vendor's login command where available, otherwise its interactive onboarding.
The terminal accepts the owner's input directly and has no saved transcript. Only known
recipes may start. A completion message, process exit or native status can trigger a
check. A CLI must answer the test prompt before setup reports a working connection.
"""
import json, os, re, threading, time, webbrowser
from pathlib import Path
from . import aisetup, cliinstall, redact
from loguru import logger

KIND = aisetup.KIND                   # a set-up is a setup task, and Done already knows it
finish = aisetup.finish               # ...so its ending is aisetup's, unchanged
open_task = aisetup.open_task         # ...and so is reusing the task a dead pane left (TQ-0726)

# The CLIs whose first run Taskuary will open. Closed, and keyed by RECIPE name (cursor, not
# cursor-agent) so this, cliinstall.RECIPES and clis.detect's `install` field all agree. A CLI
# that only takes an API key out of a config file has no first run to open, and does not belong
# on this tab at all - a key is the connectors' door, not this one (aider, removed 2026-09-11).
# muse belongs here for the usual reason: its first run opens a browser sign-in against a Meta
# developer account and mints the CLI's own key, and that is exactly the conversation this pane
# exists to let the owner have. argv() still refuses it when the binary is absent, including when this machine has no supported installer.
# devin belongs here twice over: its installer already tried to run `devin setup` and could not
# (no terminal), and its sign-in is a browser round trip that falls back to pasting a token back
# into the CLI - a conversation that needs the pane, not a spawn nobody can see.
SETUP = frozenset({'claude', 'codex', 'gemini', 'qwen', 'opencode', 'kimi', 'copilot', 'cursor', 'muse', 'devin', 'grok'})


# ...except the sign-in itself, where the CLI has a command for exactly that: plain Codex led with its own "Update available"
# menu and the sign-in came somewhere after it (the owner, 2026-10-15). Gemini has none, so it opens plain.
LOGIN = {'codex': ['login'], 'claude': ['auth', 'login'], 'copilot': ['login', '--device-code'],
         'devin': ['auth', 'login'], 'opencode': ['auth', 'login'], 'kimi': ['login'], 'cursor': ['login'], 'muse': ['login'],
         # ...a link and a code to confirm there: its other way waits on a browser it opens itself, which the wall keeps off his screen
         'grok': ['login', '--device-auth']}


def tag(name: str) -> str: return f'cli:{name}'


def command(name: str, login: bool = False) -> list: return argv(name) + (LOGIN.get(name, []) if login else [])


# ...and whether it IS signed in, asked of the CLI itself: its status command's exit code. A check that failed for any reason
# said "needs you to sign in", so a sign-in that had just said "Successfully logged in" was sent straight back to sign in
# again (the owner, 2026-10-15). Never read off an error's words.
STATUS = {'codex': ['login', 'status'], 'claude': ['auth', 'status']}


def answers(profile):
    """A process can exit successfully after printing only instructions to sign in."""
    from . import agents
    ask = 'Reply with exactly: ok'
    result, _, _ = agents.run_cli(profile, ask, lambda *a: None)
    # ...the word, wherever it stands: an AI that says "OK!" or puts a usage line under it has answered, and is not sent to sign in again
    ok = bool(re.search(r'\bok\b', str(result or '').replace(ask, ''), re.I))        # ...never the question echoed back
    if not ok: logger.info(f"the test of {profile.get('cmd')} was answered: {redact.scrub(str(result or 'nothing at all'))[:600]}")
    return ok


def signed_in(name: str):
    """True or False by the CLI's own answer; None when it has no status command or it would not run. Once the wall is set up, the agents'
    own sign-in is the one asked (agent_env)."""
    if name not in STATUS: return None
    from . import spawn
    try: return spawn.run(argv(name) + STATUS[name], capture_output=True, timeout=30, **({'env': {**os.environ, **e}} if (e := agent_env()) else {})).returncode == 0
    except Exception: return None


# ...and the command that ends it (the owner, 2027-01-01: "i hit disconnect and then connect it just puts back the same thing")
LOGOUT = {'claude': ['auth', 'logout'], 'codex': ['logout'], 'grok': ['logout'], 'cursor': ['logout'], 'devin': ['auth', 'logout'], 'muse': ['logout'],
          'opencode': ['auth', 'logout']}


def signs_out(name: str) -> str:
    "Whose sign-in Disconnect ends: 'agents' - one of their own - 'terminal' - the one they share with his - or '' where the CLI has no sign-out command."
    return '' if name not in LOGOUT else 'agents' if own_sign_in(name) else 'terminal'


def _logouts(name: str) -> list:
    "Its sign-out as it is run: once, but for OpenCode, which asks which provider unless it is named - so each one its file holds."
    if name != 'opencode': return [LOGOUT[name]]
    f = Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local' / 'share') / 'opencode' / 'auth.json'
    try: return [[*LOGOUT[name], p] for p in json.loads(f.read_text(encoding='utf-8'))]
    except FileNotFoundError: return []


def _out_as_him(cmd: list) -> bool:
    from . import spawn
    return spawn.output(cmd, 30, end_tree=True)[0] == 0


def _out_as_agents(cmd: list) -> bool:
    import subprocess
    from . import spawn
    p = spawn.agent(cmd, env={**os.environ, **agent_env()}, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try: return p.wait(30) == 0
    except Exception:
        if p.poll() is None: p.kill()
        raise


def sign_out(name: str) -> bool:
    """End this CLI's sign-in by its own command. The agents' own is ended as the user who signed in: its file is that user's, and refused to his.
    One shared with his terminal is ended as him, his card having said so (signs_out) - as the agents' user where he is refused, since one made
    on its card is theirs."""
    if name not in LOGOUT: return False
    def ran(way, cmd):
        try: return way(cmd)
        except Exception as e: logger.warning(f'{name}: its sign-out did not run - {e}'); return False
    ways = (_out_as_agents,) if own_sign_in(name) else (_out_as_him, _out_as_agents)
    try: ok = all([any(ran(w, [*argv(name), *words]) for w in ways) for words in _logouts(name)])
    except Exception as e: ok = False; logger.warning(f'{name}: its sign-out did not start - {e}')
    if not ok: logger.warning(f'{name} was disconnected, and its own sign-out did not finish')
    return ok


# WHICH ACCOUNT A CARD IS ON (the owner, 2027-01-01: "If i click on connected card how do i see any info about it. waht account it's connect to"): asked of the
# tool, or read from its own sign-in file - the address alone is kept, never a token
SAYS = {'claude': ['auth', 'status'], 'devin': ['auth', 'status'], 'cursor': ['about', '--format', 'json']}
SIGNED = {'codex': ('CODEX_HOME', '.codex'), 'grok': ('GROK_HOME', '.grok')}
ACCOUNTS, _MAIL = 'cli_accounts', re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')


def _mail(text: str) -> str:
    "The address a sign-in file names: written out, or inside the signed token that carries it."
    import base64
    said = [str(text or '')]
    for p in re.findall(r'eyJ[\w-]+\.([\w-]+)\.', said[0]):
        try: said.append(base64.urlsafe_b64decode(p + '=' * (-len(p) % 4)).decode('utf-8', 'replace'))
        except ValueError: pass
    return next((m.group(0) for s in said if (m := _MAIL.search(s))), '')


def account(name: str) -> str:
    """The address the agents' sign-in of this CLI is on, '' where it does not say."""
    import subprocess
    from . import spawn
    env = {**os.environ, **agent_env()}
    if name in SAYS: return _mail(spawn.run(argv(name) + SAYS[name], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=30, env=env).stdout)
    if not (at := SIGNED.get(name)): return ''
    f = Path(env.get(at[0]) or Path.home() / at[1]) / 'auth.json'
    try: return _mail(f.read_text(encoding='utf-8'))
    except FileNotFoundError: return ''
    except PermissionError: pass                         # ...Grok shuts its file to everyone but the user who signed in: the agents', so it is read as them
    p = spawn.agent(['cmd', '/c', 'type', str(f)] if os.name == 'nt' else ['cat', str(f)], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    out, _ = p.communicate(timeout=30)
    return _mail(out.decode('utf-8', 'replace') if isinstance(out, bytes) else out)


def accounts(store) -> dict:
    try: return dict(json.loads(store.get_setting(ACCOUNTS) or '{}'))
    except (TypeError, ValueError): return {}


def keep_account(store, name: str) -> str:
    "Read again and kept: after a sign-in or a Test, and on the kept lists' clock - never on a page's request."
    try: got = account(name)
    except Exception as e: logger.info(f'{name}: its account was not read - {e}'); return ''
    if got != accounts(store).get(name, ''): store.set_setting(ACCOUNTS, json.dumps({**accounts(store), name: got}), 'system')
    return got


def refresh_accounts(store) -> None:
    from . import cli_connections, config
    for c in (config.load().get('cli_connections') or {}).values():
        if (k := cli_connections.cli_key(c.get('cmd'))) in {*SAYS, *SIGNED}: keep_account(store, k)


def own_sign_in(name: str) -> bool:
    "Do the agents keep a sign-in of their own for this CLI, apart from his terminal's (agent_env)?"
    from . import sandbox
    return sandbox.own_home(name)


def refused(name: str) -> bool:
    """Whether the last sign-in ended with output after the code prompt and no success line."""
    from . import terminal as term
    t = next((t for t in reversed(list(term.SESSIONS.values())) if getattr(t, 'setup', '') == name), None)
    if not t or t.signin.ready or t.signin.alive(): return False
    # The process can exit before the Windows terminal reader delivers its last line.
    # Wait only for a submitted code, and only until the reader drains or the budget expires.
    until = time.monotonic() + 0.75
    while getattr(t.signin, 'sent', '') and getattr(t, 'alive', False) and time.monotonic() < until:
        time.sleep(0.025)
    if t.signin.ready: return False
    rows = [r.strip() for r in term.plain(t.tail_chars(30000)).splitlines() if r.strip()]
    asked = max((i for i, r in enumerate(rows) if _ASK.search(r)), default=-1)
    after_prompt = rows[asked + 1:]
    return asked >= 0 and bool(after_prompt) and not any(_COMPLETE.match(r) for r in after_prompt)


def agent_env() -> dict:
    """WHERE THERE IS A WALL, THE SET-UP AND SIGN-IN HERE ARE THE AGENTS' OWN (docs/plans/agent-sandbox.md; the owner, 2026-12-05: one extra
    sign-in is OK): Claude and Codex run with their config in the agent home, so the sign-in lands there as files the walled agent reads - never a
    copy of his, since both CLIs rotate refresh tokens and two copies refreshing would sign his terminal out. {} where no wall is (no agent runs there)."""
    from . import sandbox, sandboxsetup
    if not sandbox.on(): return {}
    sandboxsetup.sync()                  # ...its settings there first: Codex's sign-in store is named in its config.toml
    return sandboxsetup.cli_env()


def argv(name: str) -> list:
    """What to start, or ValueError. Just the CLI: it runs its own onboarding, and anything we
    added on top would be us guessing at a conversation it is about to have properly.

    The binary is FOUND, never assumed - this server keeps the PATH it was launched with, and the
    install may be a minute old. And found is not enough: an npm install missing its platform
    binary opens as a stack trace in the pane (TQ-0726), so a copy that does not start is refused
    here, with the vendor's reason and the button that repairs it."""
    if name not in SETUP: raise ValueError(f'{name} is not one of the CLIs Taskuary can set up ({", ".join(sorted(SETUP))})')
    if not cliinstall.find(name) and not cliinstall.local(name): raise ValueError(f'{name} is not on this machine yet - install it first')
    found, why = cliinstall.working(name)
    if not found: raise ValueError(f'{name} is on this machine but does not start ({why}) - press Update on its row to reinstall it')
    return [found]


_starts = {name: threading.Lock() for name in SETUP}


def live_for(store, name: str):
    """The open set-up for this CLI, if there is one - a second press reattaches rather than
    starting a second one beside it."""
    from . import terminal as term
    for t in list(term.SESSIONS.values()):
        if t.alive and getattr(t, 'setup', '') == name and t.signin.alive():
            if t.signin.verified:
                term.close(t.sid, behind=True)
                continue
            t.signin.watch()
            return {**t.info(), 'taskId': None}
    return None


def start(store, name: str, actor: str = 'owner', label: str = '', login: bool = False) -> dict:
    """Serialize presses for one CLI so concurrent setup pages share its login process."""
    with _starts.get(name, threading.Lock()):
        return _start(store, name, actor, label, login)


def _start(store, name, actor, label, login):
    from . import terminal as term
    live = live_for(store, name)
    if live: return {**live, 'existing': True}
    cmd, what = command(name, login), label or name
    # ...HIS SIGN-IN WAITS FOR THE WALL GOING ON HIS FOLDERS, never refused by it (a fresh install, 2026-12-21: Sign in to Claude answered "the
    # wall is still going on your folders (0 of 24 done)" - a press that did nothing); the page says how far it is meanwhile (card: building)
    from . import sandbox
    sandbox.settled()
    # ...A PANE ON ITS CARD, NO TASK (the owner, 2026-12-07: "this is useless task anyway - remove this that setup becomes task"): the set-up
    # stood in his Tasks as "Set up Claude Code", on him, after it was done
    # no checkout: the pane sits in Taskuary's own folder (inside the wall, which shuts that off, the agents' home), and agent=None keeps
    # it off the peer blackboard and out of the worker roster - it is not doing anyone's work
    from .agents import _ahead_cwd
    # WIDE, so the sign-in link it prints is one line however long (Signin reads the raw stream anyway); a pane he opens resizes it
    t = term.Term(cmd, _ahead_cwd(), name, None, None, 32, WIDE, store, env=agent_env())
    t.setup = name
    t.keep_transcript = False                         # the owner types an account and a token into this one
    t.signin = Signin(t, what); t.tap(t.signin.saw)
    term.SESSIONS[t.sid] = t
    # Term starts reading in its constructor. A fast CLI can already be waiting for the browser.
    if getattr(t, 'writes', 0): t.signin.saw(None)
    t.signin.watch()
    store.audit('terminal', 0, 'cli_setup', actor, detail={'name': name, 'sid': t.sid})
    # ...and its agent connector beside it, while the owner answers the CLI's own questions: the card's line says it is installing
    # (acpadapter.start - nothing, with no npm or one already here)
    from . import acpadapter
    try: con = acpadapter.start(name)
    except Exception: con = False
    return {**t.info(), 'taskId': None, 'existing': False, 'connector': 'installing' if con else ''}


# THE SIGN-IN, READ OFF WHAT THE CLI PRINTS AND DONE FOR HIM (the owner, 2026-12-06: "It should open it and if it needs code then the UI
# should show that"). Walled, the CLI's own browser opened on the agents' hidden desktop, so nothing appeared; the page scraped the link off
# a 15-column screen and offered half of it; and "Paste code here if prompted >" sat in a hidden terminal. Every CLI's login has one shape -
# a link, then maybe a code he brings back from the page, or a code it shows him to type there - so one reader serves them all.
WIDE = 400
_OSC8 = re.compile(r'\x1b\]8;[^;\x07\x1b]*;([^\x07\x1b]+)(?:\x07|\x1b\\)')
_URL = re.compile(r'https://[^\s"\'<>\x1b]+')
_TOKEN = re.compile(r'[^\s"\'<>]+')
_SPINNER = re.compile(r'(?:waiting|loading|connecting|authenticating)(?:[.]{2,}|\u2026)|[\u2800-\u28ff]+', re.I)
_AUTH = re.compile(r'oauth|authori[sz]e|log-?in|sign-?in|device|/auth\b|consent', re.I)    # the link's own path: a sign-in, not a docs page
# A completion line only wakes up the connection test. It can never establish success.
_COMPLETE = re.compile(r'^(?:[\u2713\u2714\u221a\u25cf*+ -]*)(?:(?:successfully )?(?:logged|signed) in|(?:authentication|authorization|login|sign[- ]in) (?:was )?(?:successful|complete|succeeded)|successfully authenticated)\b', re.I)
_ASK = re.compile(r'\b(paste|enter|type)\b.*\b(code|token)\b', re.I)
_DEVICE = re.compile(r'\b[A-Z0-9]{4,}-[A-Z0-9]{4,}\b')


def links(raw: str) -> list:
    """Every whole https link in the raw output, in order: a hyperlink's own target, then the text's, one the CLI broke over rows joined
    again. A link still being printed (the text's last word) is not one yet."""
    from .terminal import plain
    out, text = _OSC8.findall(raw or ''), plain(raw)
    rows = text.split('\n')
    for i, row in enumerate(rows):
        for m in _URL.finditer(row):
            u, j, w = m.group(0), i, len(row.rstrip())
            # ...a row the link fills to its end goes on in the next, while each row is as full: a wrap, not two lines
            while m.end() == w >= 10 and j + 1 < len(rows) and len(rows[j].rstrip()) >= w and _TOKEN.fullmatch(nxt := rows[j + 1].strip()) \
                    and not nxt.startswith('https://') and not _SPINNER.fullmatch(nxt):
                j += 1; u += nxt
            # ...still arriving: its row not ended yet, or a wrapped one whose last row is full with nothing printed after it
            more = rows[j + 1:]
            if more and not (j > i and len(rows[j].rstrip()) >= w and not any(r.strip() for r in more)): out.append(u.rstrip('.,;)\'"'))
    return out


class Signin:
    """One set-up pane's sign-in: its link (opened in HIS browser once, the moment it is whole), a code it shows him, whether it waits on a
    code from him, and the code he gave (typed into its prompt with Enter)."""

    def __init__(self, t, title=''):
        self.t, self.title, self.url, self.opened, self.sent = t, title, '', set(), ''
        self.due, self.busy, self.lock = 0., False, threading.Lock()
        self.watching = self.ready = self.open_failed = self.probing = False
        self.had = None                       # was it signed in before this sign-in? Then its status says nothing of this one (_probe)
        self.check_lock = threading.Lock()
        self.verified = False

    def watch(self):
        # The browser can cover or suspend the webview. Return the desktop window independently
        # of the terminal socket, including when login failed and the owner needs the retry button.
        with self.lock:
            if self.watching: return
            self.watching = True
        threading.Thread(target=self._watch, daemon=True).start()

    def _current(self):
        from . import terminal
        return terminal.SESSIONS.get(self.t.sid) is self.t and not getattr(self.t, 'on_purpose', False)

    def verify(self):
        with self.check_lock:
            if not self.verified: self.verified = self._verify()
            return self.verified

    def _verify(self):
        """One functional test, never polling a model. Use the installed recipe, never shell text or a saved custom command."""
        import tempfile
        from . import agents, clis
        name = self.t.setup
        if name not in SETUP: return False
        row = next(k for k in clis.KNOWN if k['name'] == name)
        args = [a for a in row['args'] if a not in ('--allow-all-tools', '--force', '--auto',
                                                     '--dangerously-bypass-hook-trust', '--respect-workspace-trust=false')]
        if name in clis.READONLY: args = clis.readonly_args(row['cmd'], args)
        with tempfile.TemporaryDirectory(dir=agents._ahead_cwd(), ignore_cleanup_errors=True) as folder:
            profile = dict(cmd=self.t.argv[0], args=args, timeout=60, cwd=folder, user_settings=False)
            return answers(profile)

    def _probe(self):
        """ONE SIGNED IN ALREADY - Change account, a sign-out that failed - read as this sign-in done ten seconds in, and the old account stayed:
        its status counts only once it has been seen signed out."""
        try:
            got = signed_in(self.t.setup)
            if self.had is None or got is False: self.had = got is True
            elif got is True and not self.had and self._current(): self.ready = True
        finally:
            self.probing = False

    def _watch(self):
        from . import workerstate, spawn
        start = time.monotonic()
        probe = start                         # the first look is what it was before (_probe)
        try:
            while self._current() and not spawn.closing():
                if not self.alive() or self.ready: break
                now = time.monotonic()
                if now - start > 900: return
                # A Windows relay can outlive the login process. Use the CLI's own status,
                # never a success phrase from terminal output. Only the normal setup test selects an AI.
                # Some login methods finish without printing a URL that the relay can capture.
                if now >= probe and not self.probing and self.t.setup in STATUS:
                    self.probing = True
                    probe = now + (10 if self.had is None else 20)
                    threading.Thread(target=self._probe, daemon=True).start()
                time.sleep(0.4)
            show = workerstate.SHOW[0]
            if show and self._current() and not spawn.closing(): show()
        finally:
            with self.lock: self.watching = False

    def progress(self):
        return dict(alive=self.alive(), ready=self.ready, link=bool(self.url), failed=self.open_failed)

    def reopen(self):
        if not self.url or not self.alive(): raise ValueError('Start a new sign-in to get a fresh link.')
        self._launch(self.url)

    def _launch(self, url):
        def run():
            try: ok = webbrowser.open(url)
            except Exception: ok = False
            if url == self.url: self.open_failed = not ok
        threading.Thread(target=run, daemon=True).start()

    def saw(self, _data):
        "A tap on the pane's output: read once a burst is over, so a link that arrives in two pieces is read whole."
        with self.lock:
            self.due = time.monotonic() + 0.4
            if self.busy: return
            self.busy = True
        threading.Thread(target=self._wait, daemon=True).start()

    def _wait(self):
        # A CLI can animate its waiting prompt indefinitely. Check for completed links
        # even during continuous output. Don't hold the tap lock while reading the PTY.
        deadline = time.monotonic() + 1.5
        while True:
            with self.lock:
                observed = self.due
                delay = min(observed, deadline) - time.monotonic()
            if delay > 0:
                time.sleep(delay)
                continue
            try:
                if self._current() and self.alive(): self.read()
            except RuntimeError:
                pass  # the terminal buffer changed during the snapshot
            with self.lock:
                if self.due == observed:
                    self.busy = False
                    return
            deadline = time.monotonic() + 1.5

    def read(self) -> str:
        from .terminal import plain
        raw = self.t.tail_chars(30000)
        if any(_COMPLETE.match(line.strip()) for line in plain(raw).splitlines()[-12:]):
            self.ready = True
            return self.url
        url = next((u for u in reversed(links(raw)) if u.startswith('https://') and _AUTH.search(u.split('://', 1)[1])), '')
        if url and url not in self.opened:
            self.opened.add(url); self.url = url
            self._launch(url)
        return self.url

    def state(self) -> dict:
        from .terminal import plain, render_visible
        raw, url = self.t.tail_chars(30000), self.url             # read by the tap, once a burst is over - never half of one
        said = [re.sub(r'\S+://\S+', ' ', ln) for ln in plain(raw).splitlines()]      # ...a code is never a link's own characters
        code = next((m.group(0) for i in reversed(range(len(said))) if re.search(r'\bcode\b', said[i], re.I)
                     for m in [_DEVICE.search(' '.join(said[i:i + 3]))] if m), '')
        rows = [r.strip() for r in render_visible(raw, self.t.cols, self.t.rows).splitlines() if r.strip()]
        ask = next((r for r in rows[-4:] if _ASK.search(r)), '')
        typed = bool(ask and self.sent and self.sent[:12] in ask)          # his code is in its box: it is on it, not asking again
        return {'sid': self.t.sid, 'title': self.title, 'alive': self.alive(), 'url': url, 'opened': url in self.opened, 'code': code,
                'asks': bool(ask and not code and not typed), 'sent': bool(self.sent), 'last': rows[-1] if rows else ''}

    def alive(self) -> bool:
        "Its process, asked: the pane's reader hears a Windows pty close seconds after the CLI has exited signed in."
        try: return bool(self.t.alive and self.t.pty.alive())
        except Exception: return bool(self.t.alive)

    def give(self, code: str):
        "His code from the page, typed into the CLI's prompt and sent."
        code = ' '.join(str(code or '').split())
        if not code: raise ValueError('no code to send')
        if not self.alive(): raise ValueError('the sign-in has ended - start it again')
        self.sent = code
        self.t.write(code); time.sleep(0.15); self.t.write('\r')       # apart: a TUI takes a pasted Enter as part of the text
