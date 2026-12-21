"""Setting a coding CLI up: its own first run, in a pane Taskuary hosts.

The Install button removed the first dead end and landed on the next one. A CLI installed sixty
seconds ago has never been run - no theme, no trusted folder, no account - so the wizard's
Add & test failed, and `agents.signed_out_msg` told the owner to "open a terminal", about an app
that has had a real interactive pty all along.

WHAT OPENS IS THE CLI, PLAIN. Every one of these ships an onboarding that asks for what it needs -
recommended settings, then the sign-in - and it asks better than we could ask on its behalf. An
earlier draft of this drove one slice of that from outside, typing `/login` into the box off a
per-CLI table of login recipes. Letting the CLI run itself deleted the table: `codex login` and a
typed `/login` were two shapes of the same thing, and the thing is "just start it".

So the only per-CLI knowledge left is WHICH NAMES may be started, and that stays closed for the
reason cliinstall.RECIPES is closed: this runs a program on the owner's machine.

A set-up IS a setup task, for the reasons aisetup already argues: the owner types secrets into it,
so nothing is filed on the task; Done is a plain close (wrapup.wrap routes Kind='setup' to
aisetup.finish); and it belongs on the Board, because an agent working is an agent working
wherever it started.

THE ONE DIVERGENCE from aisetup: it needs a configured agent profile, and the CLI this exists for
has none - the profile is what Add & test writes, one step later. So the binary comes from
cliinstall.find (which looks past this process's stale PATH), and the pane is a Term built here
rather than terminal.open_session. open_session resolves profiles, guesses checkouts, installs
hooks, tells the peer blackboard - and PRE-TRUSTS the folder, which exists to stop a headless
agent parking on the trust dialog. Here the owner is sitting in front of it, and that dialog is
part of the setup they came to do. agent=None keeps the pane off the blackboard and off the roster.
"""
import os, re, threading, time, webbrowser
from . import aisetup, cliinstall

KIND = aisetup.KIND                   # a set-up is a setup task, and Done already knows it
finish = aisetup.finish               # ...so its ending is aisetup's, unchanged
open_task = aisetup.open_task         # ...and so is reusing the task a dead pane left (TQ-0726)

# The CLIs whose first run Taskuary will open. Closed, and keyed by RECIPE name (cursor, not
# cursor-agent) so this, cliinstall.RECIPES and clis.detect's `install` field all agree. A CLI
# that only takes an API key out of a config file has no first run to open, and does not belong
# on this tab at all - a key is the connectors' door, not this one (aider, removed 2026-09-11).
# muse belongs here for the usual reason: its first run opens a browser sign-in against a Meta
# developer account and mints the CLI's own key, and that is exactly the conversation this pane
# exists to let the owner have. argv() still refuses it when the binary is absent, which on
# Windows it always will be.
# devin belongs here twice over: its installer already tried to run `devin setup` and could not
# (no terminal), and its sign-in is a browser round trip that falls back to pasting a token back
# into the CLI - a conversation that needs the pane, not a spawn nobody can see.
SETUP = frozenset({'claude', 'codex', 'gemini', 'qwen', 'opencode', 'kimi', 'copilot', 'cursor', 'muse', 'devin'})


# ...except the sign-in itself, where the CLI has a command for exactly that: plain Codex led with its own "Update available"
# menu and the sign-in came somewhere after it (the owner, 2026-10-15). Gemini has none, so it opens plain.
LOGIN = {'codex': ['login'], 'claude': ['auth', 'login']}


def tag(name: str) -> str: return f'cli:{name}'


def command(name: str, login: bool = False) -> list: return argv(name) + (LOGIN.get(name, []) if login else [])


# ...and whether it IS signed in, asked of the CLI itself: its status command's exit code. A check that failed for any reason
# said "needs you to sign in", so a sign-in that had just said "Successfully logged in" was sent straight back to sign in
# again (the owner, 2026-10-15). Never read off an error's words.
STATUS = {'codex': ['login', 'status'], 'claude': ['auth', 'status']}


def signed_in(name: str):
    """True or False by the CLI's own answer; None when it has no status command or it would not run. Once the wall is set up, the agents'
    own sign-in is the one asked (agent_env)."""
    if name not in STATUS: return None
    from . import spawn
    try: return spawn.run(argv(name) + STATUS[name], capture_output=True, timeout=30, **({'env': {**os.environ, **e}} if (e := agent_env()) else {})).returncode == 0
    except Exception: return None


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


def live_for(store, name: str):
    """The open set-up for this CLI, if there is one - a second press reattaches rather than
    starting a second one beside it."""
    from . import terminal as term
    for t in list(term.SESSIONS.values()):
        if t.alive and getattr(t, 'setup', '') == name: return {**t.info(), 'taskId': None}
    return None


def start(store, name: str, actor: str = 'owner', label: str = '', login: bool = False) -> dict:
    """Open the CLI on a setup task and get out of the way. It asks for what it needs; the owner
    answers it in the pane, where they can see what they are typing and to whom."""
    from . import terminal as term
    live = live_for(store, name)
    if live: return {**live, 'existing': True}
    cmd, what = command(name, login), label or name
    # ...HIS SIGN-IN WAITS FOR THE WALL GOING ON HIS FOLDERS, never refused by it (a fresh install, 2026-12-21: Sign in to Claude answered "the
    # wall is still going on your folders (0 of 24 done)" - a press that did nothing); the page says how far it is meanwhile (card: building)
    from . import sandbox, spawn
    while sandbox.building() and not spawn.closing(): time.sleep(0.5)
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
_AUTH = re.compile(r'oauth|authori[sz]e|log-?in|sign-?in|device|/auth\b|consent', re.I)    # the link's own path: a sign-in, not a docs page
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
                    and not nxt.startswith('https://'):
                j += 1; u += nxt
            # ...still arriving: its row not ended yet, or a wrapped one whose last row is full with nothing printed after it
            more = rows[j + 1:]
            if more and not (j > i and len(rows[j].rstrip()) >= w and not any(r.strip() for r in more)): out.append(u.rstrip('.,;)\'"'))
    return out


class Signin:
    """One set-up pane's sign-in: its link (opened in HIS browser once, the moment it is whole), a code it shows him, whether it waits on a
    code from him, and the code he gave (typed into its prompt with Enter)."""

    def __init__(self, t, title=''): self.t, self.title, self.url, self.opened, self.sent, self.due, self.busy = t, title, '', set(), '', 0., False

    def saw(self, _data):
        "A tap on the pane's output: read once a burst is over, so a link that arrives in two pieces is read whole."
        self.due = time.time() + 0.4
        if not self.busy: self.busy = True; threading.Thread(target=self._wait, daemon=True).start()

    def _wait(self):
        while (d := self.due - time.time()) > 0: time.sleep(d)
        self.busy = False; self.read()

    def read(self) -> str:
        url = next((u for u in reversed(links(self.t.tail_chars(30000))) if _AUTH.search(u.split('://', 1)[1])), '')
        if url and url not in self.opened:
            self.opened.add(url); self.url = url
            threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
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
