"""A CODING SESSION OVER ACP (step 2 of docs/acp-transport.md, the owner 2026-11-06: "see the ACP CLI in action").

A coding task on claude or codex runs as one ACP connection in the task's checkout instead
of the CLI's TUI in a pty: the adapter (clis.ADAPTERS) launched by the general road's own code (agents.acp_launch, agents._acp_open), with
the pane's argv carried over - Taskuary's MCP tools, the owner's send tools left out, the theme/hook settings - and the router's model
and effort set as session options. The seed the pane would have had typed in is the first session/prompt.

ONE REGISTRY ENTRY, THE PTY'S SHAPE. Everything that reads a coding session - the Board and the Wall (terminal.listing), peers and the
blackboard, the waiting room, landing, the hand raise, devphone's tell_agent, agent channels, the hooks - finds it in terminal.SESSIONS
with a Term's fields (sid, task_id, agent, cli, argv, cwd, alive, started, files(), info(), phase(), write(), close()...). What a pty
does with the screen, this does with typed updates:

  - every session/update goes to codingchat.record_update, so the coding chat draws it live (chatStream.stepsFromAcp);
  - a prompt is a session/prompt; one that comes while a turn runs goes INTO that turn where the adapter steers (acp.steer), else it is
    queued and sent as one at the turn's end (the general road's batching); Stop is session/cancel;
  - idle past the general agent's period it closes QUIETLY (idle_out) and the next input brings it back on its own conversation (wake);
  - a permission is gate's: Taskuary's rules first, what they hold the task's one action card (shellgate.check);
  - its "screen" (the Terminal toggle, a Wall cell) is the live output of its commands - Codex streams it, Claude's comes with the
    call's result - and the agent's own words between them; nothing to show is no toggle, never a blank terminal;
  - the files it touches (a call's locations, an edit's diff) are on its card and on the blackboard while it works.

An adapter that does not start runs nothing - no terminal takes its place, where no step would be asked for before it ran: the task says
why and the way on (_not_started). A turn that fails part-way is said, never retried."""
import os, re, threading, time, uuid
from .say import said as _said            # a failure written to the chat is said in his words (say.py)
from datetime import datetime
from loguru import logger

from . import acp as acp_mod, codingchat, general
from .road import Session

HOT_S = 30                        # a file touched this recently is "under its hands" (touching)
ECHO_SECS = 600                   # how long a steer's echo is waited for: it comes when the CLI takes the words in, after the tool at work
_SHELL = re.compile(r'^(bash|powershell|pwsh|shell|execute|terminal|local_shell|exec_command|cmd)$', re.I)


def wanted(store, profile: dict, mode: str, task_id) -> bool:
    """Does this coding session run over ACP: a task's session on a CLI whose adapter we ship (claude, codex) - for those it is the only road.
    A native-ACP CLI keeps its pty here until its coding road is checked; any other CLI has none."""
    from . import clis, origin
    if not str(task_id or '').isdigit(): return False
    try: theirs = origin.stranger(store, int(task_id))
    except Exception: return False                         # who wrote it unknown: not over ACP
    ad = clis.acp_adapter(str(profile.get('cmd') or ''))
    # ...A STRANGER'S TASK ONLY IN ITS CLI'S REVIEWER MODE, whatever mode a caller passed, and only through an adapter whose session carries
    # that reviewer (clis.ADAPTERS `reviewer`; its floor there: gate._floor). Its read-only launch ('look': a CLI with no reviewer) keeps the
    # pty, where the CLI's own sandbox is its floor
    if theirs or mode != 'full': return theirs and mode == 'auto' and bool(ad.get('reviewer'))
    return bool(ad)


def carried(args) -> list:
    "The pane's own flags, as the ACP session takes them over (agents.acp_launch): the model and effort are session options instead."
    out, it = [], iter(map(str, args or []))
    for a in it:
        if a in ('--model', '-m', '--effort'): next(it, None); continue
        out.append(a)
    return out


def _rel(p: str, cwd: str) -> str:
    from .witness import _rel as rel
    return rel(p, cwd)


# HIS FILES RIDE A CODING TURN AS FILES (the inputs round, 2026-12-11): a coding session's words are the pty's - its seed (terminal.seed) and
# the waiting room's batch (waitroom.batch) are one line where a newline is Enter, so the block naming his files (general.with_files) reached
# the prompt flattened into the words, and acp.blocks - which reads only the block - sent his picture, PDF or sheet as no block at all. The
# flattened block is Taskuary's own marker: each file it names that is on this computer is named again under the words, as the block
_FLAT = re.compile(r'ATTACHED (?:IMAGES|FILES) \(read these files\)[ \t]+([^\n]*)')
def flat_files(text: str) -> list:
    "The files a flattened ATTACHED block names - from each, the longest run of words that is a file here (a path may hold spaces)."
    from pathlib import Path
    def real(s):
        s = s.strip().strip('\u27e6\u27e7').rstrip('.,;:)')
        try: return s if s and Path(s).is_absolute() and Path(s).is_file() else None
        except (OSError, ValueError): return None
    out = []
    for m in _FLAT.finditer(str(text or '')):
        words, i = m.group(1).split(' '), 0
        while i < len(words) and (n := next((n for n in range(min(len(words) - i, 24), 0, -1) if real(' '.join(words[i:i + n]))), 0)):
            out.append(real(' '.join(words[i:i + n]))); i += n
    return list(dict.fromkeys(out))
def blocked(text: str) -> str:
    "The prompt with the files its flattened blocks name, as the block acp.blocks reads - where its own block does not name them already."
    named = set(general.prompt_files(text))
    return general.with_files(text, extra) if (extra := [f for f in flat_files(text) if f not in named]) else text


def _crlf(s: str) -> str: return re.sub(r'(?<!\r)\n', '\r\n', str(s or ''))


def _unfence(s: str) -> str:
    "Claude's adapter hands a command's output back as a fenced block: the terminal shows the output, not the markdown around it."
    m = re.fullmatch(r'\s*```[\w-]*\n(.*?)\n?```\s*', str(s or ''), re.S)
    return m.group(1) if m else str(s or '')


COMING = set()                # tasks whose coding session is still coming up: a start that waited on his setup keeps its queue row until then (blackboard.went)


class ACPCoding(Session):
    """One coding session on one ACP connection, registered in terminal.SESSIONS in a Term's shape (see the module's docstring)."""
    acp = True
    transport = 'acp'
    quick = False
    jobs, own, his_stop = (), False, False      # ...as a session stands before its first turn: nothing left running, no turn of its own, no Stop

    def __init__(self, store, profile: dict, argv: list, args: list, cwd: str, label: str, task_id: int, agent: str, cli: str, model: str = None,
                 resume: str = '', rows: int = 32, cols: int = 110, mode: str = 'full', sid: str = None):
        from . import blackboard as bb, proof, witness
        # `sid`: an idled-out session's own, brought back as the same run (wake) - its chat, its questions and its record stay one
        COMING.add(task_id)
        self.sid, self.store, self.profile, self.model, self.mode = sid or uuid.uuid4().hex[:12], store, dict(profile), model, mode
        self.args = [str(a) for a in args]
        # ...its folder by its LONG name, as the agent names every file it touches: a temp checkout named by its 8.3 short name left each path
        # absolute on the card and the blackboard (the live check, 2026-11-06)
        self.root = os.path.realpath(cwd) if cwd and os.path.isdir(cwd) else cwd
        self.argv, self.cwd, self.opened_in, self.label, self.task_id, self.agent, self.cli = list(argv), cwd, cwd, label, task_id, agent, cli
        self.rows, self.cols = rows, cols
        self.started, self.started_ts = datetime.now().isoformat(sep=' ', timespec='seconds'), time.time()
        self._stream(); self.writes, self.ended, self.last, self.wrote_at, self.calm_until = 0, None, time.time(), 0., 0
        self.seeded, self.accepted, self.seeding, self.draft, self.keyed_at, self.keep_transcript = '', None, True, '', 0., True
        self.geom_owner, self.failover, self.signed_out, self.relogin = None, None, False, False
        self.witness, self.ext_id, self.resumed_from = witness.Witness(), '', resume or ''
        self.dirty0, self._files = bb.dirty(cwd), ([], 0.)
        try: proof.mark_start(store, task_id, cwd)
        except Exception as e: logger.debug(f'acp coding {self.sid}: no proof start - {e}')
        self.alive, self.busy, self.client, self.stop_reason, self.in_turn = True, True, None, None, False   # busy from the start: opening is working
        self.turn_at = time.time()                                # when the turn at work began: its clock (codingchat.live_of `turnStarted`)
        self._q, self._qlock, self._wake, self._steer_lock = [], threading.Lock(), threading.Event(), threading.Lock()
        self._echoes = {}                                         # steered words -> when sent: the adapter's echo of them is not a line of its own
        self._drawn = set()                                       # ids of steered items already drawn: a steer that falls back to the next turn is not drawn twice
        self.touched, self.calls, self.history, self.has_output, self._live_at = {}, {}, [], False, 0.
        self.held, self.steps, self.gate, self.walled, self.turns = {}, None, None, None, 0
        self.stop_next = False                   # stop the turn as it goes
        self.told, self.his_stop = [], False
        self.jobs, self.own = [], False          # what its last Stop said it left running (hooks._events); the turn at work is one Claude began itself (woke)
        self.taking = set()                      # the waiting notes it was handed and no turn of it has taken yet (waitroom._deliver): still waiting, never handed twice
        self._turning = threading.Lock()         # held through a turn, its end filed under it: an adapter that died is read as gone only after (_watch)
        self.joined = []                         # what was steered into the turn at work: its own once it has ended, waiting again where it died (_gone)
        self.frozen = None                                               # the memory lines this session has been told (general.freeze), from its first turn on

    # ── the terminal a Wall cell and the Terminal toggle show ──────────────────────────────────────────────────────────────
    def _out(self, s: str, output: bool = False):
        if not s: return
        self.writes += 1; self.wrote_at = self.last = time.time()
        if output: self.has_output = True
        super()._out(s)

    def keyed(self, _s: str): return None                      # the box is the chat's: no half-typed line lives in a screen here

    def write(self, data):
        "Keys from a Terminal pane: a line typed there and Enter is the next prompt, as the chat's box sends it."
        line = getattr(self, '_line', '')
        for ch in str(data or ''):
            if ch in '\r\n':
                if line.strip(): self._out('\r\n'); self._typed(line.strip())
                line = ''
            elif ch in '\x08\x7f':
                if line: line = line[:-1]; self._out('\b \b')
            elif ch == '\x03': self.cancel(); line = ''
            elif ch >= ' ': line += ch; self._out(ch)
        self._line = line

    def _typed(self, line: str):
        """...BY THE CHAT BOX'S OWN ROAD, the waiting room (the owner, 2026-11-08: "i asked another question and the text was never sent into the
        prompt"): a line typed here mid-turn went straight to the session's queue in memory - on no screen, in no record, gone with a restart.
        Kept on the task, it is drawn as the owner's on every screen until a turn takes it. A session on no task has no room: its prompt."""
        if not (self.store and self.task_id): return self.prompt(line)
        # ...the one road every line the owner types takes (general.take_line, 2026-11-10)
        threading.Thread(target=lambda: general.to_agent(self.store, self.task_id, line, frm='owner', wait=False), daemon=True).start()

    # ── what the rest of Taskuary reads off a session ──────────────────────────────────────────────────────────────────────
    def waiting(self) -> bool: return self.alive and not self.busy
    def turn_mark(self): return self.turns if self.alive and self.in_turn else None     # the prompt at work: its count (general.turn_of)
    def status_tail(self, n=8) -> list: return []              # no chooser can be drawn: a question comes as a typed request
    def screen_lines(self, n: int = 32) -> list:
        "What a read-only snapshot shows (terminal.screen): the agent's last words, then what it is doing."
        lines = [l for kind, text in self.history[-12:] for l in str(text).splitlines() if kind != 'you' and l.strip()]
        return lines[-n:]
    def files(self) -> list:
        """What THIS session changed: dirty at the last look (look_files: git, as a pty's) and every file a call of its edited - by the call's
        own word, so a peer sees it the moment it lands. A read: the Board polls it."""
        return sorted(set(map(str, self._files[0])) | {_rel(p, self.root) for p, v in self.touched.items() if v.get('edit')})[:20]

    def touching(self) -> list:
        "The files under its hands NOW - 'path:line' where the call named one - from its calls' locations, newest first."
        now = time.time()
        rows = sorted(((p, v) for p, v in self.touched.items() if now - v['at'] < HOT_S), key=lambda x: -x[1]['at'])
        return [_rel(p, self.root) + (f":{v['l']}" if v.get('l') else '') for p, v in rows][:8]

    def info(self, tail=0, details=True):
        from . import terminal as term
        word = term.worker_fields(self.store, self)
        base = {'sid': self.sid, 'label': self.label, 'cwd': self.cwd, 'taskId': self.task_id, 'agent': self.agent, 'cli': self.cli,
                'mode': self.mode, 'transport': 'acp', 'alive': self.alive, 'busy': self.busy, 'started': self.started, 'idle': self.idle(),
                'phase': self.phase(), 'waiting': word['waiting'], 'request': word['request'], 'state': word.get('state'),
                'line': word.get('line'), 'questions': word.get('questions') or [], 'accepted': self.accepted,
                'promptPending': False, 'cmd': ' '.join(map(str, self.argv)), **({'tail': self.tail(tail)} if tail else {})}
        if not details: return base
        from . import browserview as bv
        files = self.files()
        return {**base, 'files': files, 'touching': self.touching(), 'browser': bv.state(self.sid),
                'work': self.witness.snapshot(files, self.root, (self.tail(1) or [''])[-1])}

    def transcript_text(self, chars: int = 12000) -> str:
        "What the session said, as readable text (terminal.harvest reads a pty's screen; this has the turns themselves)."
        who = {'you': 'You', 'brief': 'Taskuary', 'said': 'Agent', 'step': '-'}
        return '\n'.join(f'{who.get(k, k)}: {t}' if k != 'step' else f'  {t}' for k, t in self.history)[-chars:]

    # ── the connection ─────────────────────────────────────────────────────────────────────────────────────────────────────
    def start(self, seed: str = '', brief: bool = True):
        "Open the connection on its own thread - a start pays the adapter's few seconds there, not in the request that asked for it."
        if seed: self.prompt(seed, brief=brief)
        threading.Thread(target=self._run, daemon=True, name=f'acp-coding-{self.task_id}').start()

    def _launch(self) -> tuple:
        from . import agents, browserview as bv, terminal as term
        # ...a stranger's session (its mode) as its pane was launched: a trimmed environment, a token bound to its task (Term, session_env)
        theirs = self.mode != 'full'
        prof = {**self.profile, 'args': self.args, 'model': self.model or self.profile.get('model'), **({'strict_env': True} if theirs else {})}
        launch = agents.acp_launch(prof)
        env = agents._over(agents.spawn_env(prof, {**term.session_env(self.agent or self.label, self.task_id, self.cwd, sid=self.sid, stranger=theirs), **bv.env(self.sid)}),
                           launch['env'])
        return prof, launch, env, agents.acp_base(prof, launch)

    def _say(self, kind, name, detail=None):
        "acp_open's progress lines: on the task, where the owner reads what happened to the start."
        if kind == 'progress' and isinstance(detail, str) and detail: self.history.append(('step', detail)); self._out(f'\x1b[2m{_crlf(detail)}\x1b[0m\r\n')

    def _run(self):
        from . import agents
        name = str(self.profile.get('cmd') or self.cli)
        try:
            prof, launch, env, base = self._launch()
            self._out(f"\x1b[1;36m{self.cli} over ACP\x1b[0m \x1b[2m{launch['adapter'] or launch['cmd'][0]} - {self.cwd}\x1b[0m\r\n")
            self.client = agents._acp_open(name, launch, agents._long(self.cwd), env, self.resumed_from or None, None, self._say, fresh_if_gone=True, base=base)
            if isinstance(getattr(self.client, 'fresh_from', None), str): self._carry_over()
            if launch['gears']: agents._acp_gears(self.client, prof, name, self._say)
            agents.in_mode(self.client, launch, name)
        except Exception as e:
            return self._not_started(e)
        from . import blackboard, terminal as term
        term.bind_ext(self, self.client.session_id)
        COMING.discard(self.task_id)
        if self.store and self.task_id and general.waits_on(self.store.get_dispatch(self.task_id)) is not None: blackboard.went(self.store, self.task_id)      # ...up: a start that waited on it is no longer owed
        self.client.on_update, self.client.permit = self._update, self._permit
        threading.Thread(target=self._watch, daemon=True).start()
        while self.alive:
            self._wake.wait(1.0); self._wake.clear()
            # ...drawn BEFORE it leaves the queue: between the two the owner's line was in neither, and a read then named it nowhere (2026-11-10)
            # ...in ONE hold of the queue: a line carried onto the prompt between the two (carries) went with the copy the turn never took - his
            # line never sent, never his in the chat, and the chat "working" over nothing for the rest of the run (the audit, 2026-11-10)
            with self._qlock:
                if (items := list(self._q)): self._show(items); self._drawn.update(map(id, items))
                self._q = []
            if items:
                with self._turning: self._turn(items)
            elif self.own: self.his_stop and self.own_end()         # ...no prompt of ours to answer his Stop: it is over here
            elif self.busy and self.client and not self._take_waiting(): self._idle(turn=False)      # reopened with nothing to say: back at its prompt

    def _afresh(self, text: str) -> str:
        """A FRESH CONVERSATION IN PLACE OF ONE ITS CLI NO LONGER HAS, mid-run: the same session (its sid), a new adapter on a new conversation, the
        chat told in one plain line (agents.said_afresh). -> what the fresh one is told: the task's seed, then this turn's words."""
        from . import agents, terminal as term
        name = str(self.profile.get('cmd') or self.cli)
        prof, launch, env, base = self._launch()
        old, self.client = self.client, agents._acp_open(name, launch, agents._long(self.cwd), env, None, None, self._say, base=base)
        try: old.close()
        except Exception as e: logger.debug(f'acp coding {self.sid}: the gone conversation did not close - {e}')
        if launch['gears']: agents._acp_gears(self.client, prof, name, self._say)
        agents.in_mode(self.client, launch, name)
        term.bind_ext(self, self.client.session_id)
        self.client.on_update, self.client.permit = self._update, self._permit
        threading.Thread(target=self._watch, daemon=True).start()
        self.resumed_from = ''
        self._gated()                                   # ...the turn goes on there, judged and steered on the client it now has
        agents.said_afresh(self.store, self.task_id)
        return term.afresh_seed(self.store, self.task_id, self.cwd, self.cli, then=text)

    def _carry_over(self):
        """ITS OLD CONVERSATION WAS GONE (agents.Gone): the fresh one is told the task and where the work stopped (terminal.afresh_seed), ahead of
        what was waiting for it - and the chat says it in one plain line (agents.said_afresh), never the CLI's error."""
        from . import agents, terminal as term
        with self._qlock: self._q.insert(0, (term.afresh_seed(self.store, self.task_id, self.cwd, self.cli), True, [], None))
        self.resumed_from = ''
        agents.said_afresh(self.store, self.task_id, getattr(self.client, 'fresh_line', agents.GONE_LINE))

    def _take_waiting(self) -> bool:
        """REOPENED FOR THE OWNER'S LINE, IT GOES STRAIGHT ON TO IT (the owner, 2026-11-10: "the agnt thing should show right away working"): an
        idled-out session woken by a line he typed opened with nothing queued, dropped to "at rest" - its working line gone under his words -
        and took the line only when the waiting room next looked. The waiting notes are handed over now, by the waiting room's own road,
        and the session stays at work from the wake to the answer."""
        from . import waitroom
        if not (self.store and self.task_id and (self.store.waiting_notes(self.task_id) or waitroom._lines(self.store, self.task_id))): return False
        self.busy = False                                   # the waiting room hands notes to a session at rest - for this one call
        try: got = waitroom.deliver(self.store, self.task_id).get('delivered')
        except Exception as e: got = 0; logger.debug(f'acp coding {self.sid}: the waiting notes were not handed over on wake - {e}')
        self.busy = bool(got) or self.busy
        return bool(got)

    def _not_started(self, e):
        """The adapter did not get as far as a session: nothing ran, and nothing runs in a terminal instead - there each step is only
        reported after it ran, never asked for first. The task says why and the way on; his next line starts it again."""
        from . import chatlog
        # ...held until its why is on it (Windows CI, 2026-12-28): with the session gone and the retry still being queued, his turn read ended and empty
        with chatlog.ending(self.store, self.task_id): self._say_not_started(e)
        self._emit(None)

    def _say_not_started(self, e):
        from . import agents, terminal as term
        self.alive, self.ended, self.busy = False, time.time(), False
        if self.client: self.client.close()
        term.SESSIONS.pop(self.sid, None)
        logger.warning(f'acp: {self.cli} coding session did not start ({e})')
        # ...BY THE ONE ROAD A FAILED TRY TAKES (general.say_failure): its turn ended, failed, the why and the way on its line in the chat - a bare
        # comment never reached the transcript, and his line stood under "waiting to start" with nothing said (the owner's live app, 2026-12-07)
        # ...and SAID AS WHAT IT IS, with the way on: an adapter that cannot start a session for a CLI signed out answers "Internal error" - the
        # CLI's own status is asked, and a sign-in missing (the agents' own, inside the wall) is said with the press that fixes it
        from . import clisetup
        try: out = clisetup.signed_in(self.cli) is False
        except Exception: out = False
        no = e if general.waits_for_setup(e) else agents.engine_failed(self.cli, 'not signed in', self.cli) if out else agents.start_failed(self.cli, _said(e))
        why = general.waits_for_setup(no)
        # ...AND THE START ITS LINE PROMISES IS KEPT (the loop audit, 2026-12-27: "this task starts once it answers", and no row held it): queued on
        # what it waits on, as a start refused before its session is (terminal.start_on_task), with the notes it was carrying put back
        queued = ''
        if not (getattr(self, 'closing', False) or (self.store.get_task(self.task_id) or {}).get('Status') in (None, 'done', 'dropped')):
            from . import waitroom
            waitroom.back(self.store, self.task_id, self.started)
            queued = general.queue_retry(self.store, self.task_id, no, why, agent=self.agent)
        COMING.discard(self.task_id)
        # ...said once - a later try of the queue's own is its row's count - and under every line of his that began one
        if queued or not general.waits_on(self.store.get_dispatch(self.task_id)) or any(k == 'you' for k, _ in self.history): general.say_failure(self.store, self.task_id, [], why)
        general.answered(self.task_id, every=True)          # ...the start is through only now: it ends the turn's row, and before its why it ended one with nothing in it
        term.release_task(self.store, self.task_id, 'terminal')

    def _watch(self):
        "The adapter ended by itself (it crashed, the CLI quit): the session ends as a pty's does when its process exits."
        c = self.client
        try: c.p.wait()
        except Exception: pass
        with self._turning: pass                         # ...a turn it died holding files its own end first (_turn)
        if self.alive and not getattr(self, 'closing', False) and self.client is c: self._gone()      # ...one it left for a fresh one (_afresh) ends nothing

    # ── turns ──────────────────────────────────────────────────────────────────────────────────────────────────────────────
    def prompt(self, text: str, brief: bool = False, shown: list = None, done=None) -> bool:
        """The next prompt. While a turn runs it goes INTO that turn where the adapter steers (steerable); else it waits, and everything
        that waited goes in as ONE prompt when the turn ends (the general road's batching). `brief`: Taskuary's words (the seed, a relay),
        drawn as its brief; `shown`: the owner's own lines it carries, drawn as theirs. `done(got)` hears the agent took it: 'injected' into the turn
        at work, else True, as the turn that carries it begins - and nothing where neither came."""
        text = str(text or '').strip()
        if not text or not self.alive: return False
        item = (text, brief, list(shown or []), done)
        if self.steerable(): threading.Thread(target=self._steer, args=(item,), daemon=True).start(); return True
        # ...at work from here: the turn that takes it begins a beat later, and read "at rest" in between the waiting room handed it over twice
        # ...its clock is its turn's row's, from his press (general.turn_started, turnend.began)
        with self._qlock:
            self._q.append(item); self.busy = True
        self._wake.set()
        return True

    def carries(self, shown: list):
        """The owner's own lines the opening prompt carries (waitroom.reopen_coding) - its seed's batch holds them in its words. Drawn as his NOW,
        as a chat draws the line it starts on: they stood "waiting" through the adapter's start (the audit, 2026-11-10). Taken as his with the
        seed's turn - or now, once that is gone: sent again as a prompt of their own, they were a second turn the agent answered twice."""
        with self._qlock:
            self._mine(shown)
            if self._q: t, b, s, d = self._q[-1]; self._q[-1] = (t, b, list(s) + [{**x, 'drawn': True} if isinstance(x, dict) else {'text': x, 'drawn': True} for x in shown], d); return
        if (lines := self._his(('', True, list(shown), None))):
            general.answered(self.task_id, len(lines))

    def _his(self, *items, **how) -> set:
        """The owner's kept lines these prompts carry, taken as his lines of the conversation (general.take_kept) - the ids taken. `how`: a
        turn begins with them (conversation.hear) - one hand-over, written once."""
        lines = {s['line'] for _t, _b, shown, _d in items for s in shown if isinstance(s, dict) and s.get('line')}
        if (lines or how) and self.store and self.task_id: general.take_kept(self.store, self.task_id, lines, **how)
        return lines

    def hears_mid_turn(self) -> bool:
        "Does its adapter take words mid-turn at all (acp.can_steer) - where it does not, his waiting line says so (conversation.LATER)."
        return bool(self.client and self.client.can_steer())

    def steerable(self) -> bool:
        "Does a prompt now go into the running turn: a turn on, and an adapter that said at initialize it takes words mid-turn (acp.can_steer)."
        from . import presswait            # ...and never under a call held at a card, as a chat's (general.can_steer)
        return bool(self.alive and self.in_turn and self.client and self.client.can_steer()) and not presswait.holding(at=(self.store, self.task_id))

    def _steer(self, item):
        """MID-TURN, INTO THE TURN (the owner, 2026-11-06): the words join the turn at work - drawn in the chat as a turn's are - instead of
        waiting for it to end. A turn that ended meanwhile, or an adapter that could not take them, queues them for the next, as before."""
        with self._steer_lock:
            # ...marked BEFORE the request: claude-agent-acp 0.101.0 can echo a steer back as a user_message_chunk - when the CLI absorbs it
            # mid-turn under a uuid of its own, the adapter takes it for words typed in another client - and the echo can beat the reply.
            # Drawn beside our own line, the owner's one "merge and deploy" read "merge and deploymerge and deploy" (2026-11-09).
            words = blocked(item[0])                        # ...its words as they go, his files' block under them (blocked)
            self._echoes.update(dict.fromkeys({item[0], words}, time.time()))
            # ...and DRAWN before it too: drawn on the reply, the line raced the adapter's answer and turn end on the reader thread - the
            # owner's words landed under the agent's reply to them, and a turn read as over had no line at all (CI, 2026-11-10). Words the
            # turn could not take still go to the next one, drawn once: here.
            self._show([item]); self._drawn.add(id(item))
            try: got = self.client.steer(words) if self.steerable() else ''
            except Exception as e: got = ''; logger.debug(f'acp coding {self.sid}: the steer was not taken - {e}')
            if got != 'injected': self._echoes.pop(item[0], None); self._echoes.pop(words, None)
            if got == 'injected':
                self._drawn.discard(id(item)); self.witness.note({'k': 'turn'}); self.joined.append(item[0])
                return item[3] and item[3](got)
            with self._qlock: self._q.append(item)
            self._wake.set()

    def _show(self, items: list):
        "Each prompt as the chat, the transcript and the Terminal draw it: the owner's own lines as theirs, Taskuary's words as its brief."
        for t, brief, shown, _d in [i for i in items if id(i) not in self._drawn]:
            self._mine([s for s in shown if not (isinstance(s, dict) and s.get('drawn'))])
            # ...WHO WROTE IT IS SAID HERE, where it is sent (the owner, 2026-11-11: only words he typed are his): Taskuary's brief, or a prompt
            # that went in as typed - his only where it is one of his kept words (codingchat.owned), else Taskuary's too. Never left unmarked:
            # read as the adapter's own, a relayed message ran on as the agent's words and two turns drew as one
            self._record({'sessionUpdate': 'user_message_chunk', 'content': {'type': 'text', 'text': t},
                          '_meta': {'taskuary': 'brief' if brief or shown else 'prompt'}})
            self.history.append(('brief' if brief or shown else 'you', t))
            self._out(f"\r\n\x1b[1;34m{'taskuary' if brief or shown else 'you'}>\x1b[0m {_crlf(t if len(t) < 400 else t[:400] + ' …')}\r\n")

    def _mine(self, shown: list):
        "The owner's own lines, drawn as his - marked so, with the row each was kept as (general.take_line): only what he typed is his (codingchat.owned)."
        for s in shown:
            w, line = (s['text'], s.get('line')) if isinstance(s, dict) else (s, None)
            self._record({'sessionUpdate': 'user_message_chunk', 'content': {'type': 'text', 'text': w},
                          '_meta': {'taskuary': 'owner', **({'line': line} if line else {})}}); self.history.append(('you', w))

    def say(self, text: str, done=None):
        "terminal.type_into / tell for this session: a prompt, never keystrokes. `done(True)` once it is sent."
        return self.prompt(text, done=done)

    def _record(self, u: dict):
        codingchat.record_update(self.task_id, self.sid, u)
        from . import chatlog                    # ...and the turn's steps in the chat's log, as they come (one shape for every road)
        chatlog.feed(self.store, self.task_id, self.sid, 'acp', u)

    def _gated(self):
        "Its turn's gate on the client it has, as every ACP road's is built (agents.turn_gate) - a no steered in is drawn by its card, never by its echo."
        from . import agents
        self.gate, self.walled = agents.turn_gate(self.client, {'store': self.store, 'task_id': self.task_id, 'cli': self.cli, 'cwd': self.cwd, 'sid': self.sid},
                                                  self._trace, self.held, self.told, saying=lambda w: self._echoes.update({w.strip(): time.time()}))

    def _turn(self, items: list):
        from . import agents
        text = '\n\n'.join(t for t, *_ in items)
        self._show(items); self._drawn.difference_update(map(id, items))
        # ...ITS MARK IS SET ONCE, HERE (the 0.3.11.50 release run: "working Ns" restarting as the CLI's own prompt hook set it again): the turn's
        # clock is its row's (turnend.began), from his press
        self.busy, self.seeding, self.accepted, self.stop_reason, self.turn_at, self.own = True, False, True, None, time.time(), False
        self.seeded = self.seeded or text
        self.witness.note({'k': 'turn'})
        text, lines = self._begins(items, text)
        self._event('UserPromptSubmit', prompt=text)
        if (took := len(lines)): general.answered(self.task_id, took)
        self.steps = agents.ACPSteps(self._trace, self.cli)
        # ...A NO OF OURS AS THE RUN'S IS (agents.tell_rest): its next turn is told it
        self.told, self.his_stop = [], False
        self._gated()
        for *_x, d in items:
            if d:
                try: d(True)
                except Exception as e: logger.debug(f'acp coding: a done callback raised - {e}')
        stop, said, ok, quota, failed = None, '', False, '', ''
        self.in_turn = True
        since, t0 = datetime.now().strftime('%Y-%m-%d %H:%M:%S'), time.monotonic()
        stop_now, self.stop_next = self.stop_next, False
        self.his_stop = stop_now
        try:
            upto, self.told_upto = getattr(self, 'told_upto', None), None
            def sent():
                if upto is not None and self.store and self.task_id:
                    from . import events
                    events.commit(self.store, self.task_id, upto)
                if stop_now: self.client.cancel()
            try: stop, said = self.client.prompt(text, sent=sent)
            except acp_mod.ACPAgentError as e:
                # ...ITS OLD CONVERSATION GONE AT THE PROMPT, NOT AT THE OPEN (the owner's live app, 2026-12-14: codex-acp reopened the saved session,
                # then answered his line "thread not found" - the turn read "stopped in the middle of its turn"): a fresh one, told the task and
                # this turn's words, takes the turn - once - as a resume refused at the open does (agents._acp_open fresh_if_gone)
                if not agents.gone(str(e)) or getattr(self, 'closing', False): raise
                fresh = self._afresh(text)                       # ...first: the prompt goes to the fresh conversation, never the gone one
                stop, said = self.client.prompt(fresh, sent=sent)
            ok = True
        except Exception as e:                                       # ...whatever it was - a fresh start the wall held (_afresh): the session's thread goes on, and it is said
            # A TURN ITS OWN CLOSE ENDED IS STOPPED, NEVER FAILED (the owner, 2026-11-11: "also says error like agent stopped mid turn????"):
            # Mark done, Send and close or a stop closes the session under the turn and its process is killed - said as a death, the chat
            # read "stopped in the middle of its turn ... type to carry on" on a task he had just closed (a chat's: general.send_prompt)
            if getattr(self, 'closing', False): logger.info(f'acp coding {self.sid}: its turn ended with its close')
            else:
                logger.warning(f'acp coding {self.sid}: the turn failed - {e}')
                # ...a sentence that already says how to carry on is said as it is (acp's mid-turn death)
                f = agents.prompt_failure(self.cli, e, sid=self.client.session_id, card=self.profile.get('card'))     # what it is, read as every road reads it
                if isinstance(f, acp_mod.DiedMidTurn): e, f = f, None
                quota = str(f) if isinstance(f, agents.RateLimited) else ''
                if quota:
                    self.busy = False
                    general.answered(self.task_id, every=True)
                why = str(f) if f else f'{str(e)[:400]}.' if general.CARRY_ON in str(e) else f'The turn failed: {str(e)[:300]} - {general.CARRY_ON}.'
                failed = why
                self._say('progress', 'acp', why)
                # ...IN THE CHAT, where it happened (rules part 4): said only on its Terminal, the chat - drawn from the kept updates - showed the
                # turn's first words and stopped. Taskuary's own update, marked as its brief is (chatStream.stepsFromAcp draws it as the turn's error)
                self._record({'sessionUpdate': 'error', 'content': {'type': 'text', 'text': why}, '_meta': {'taskuary': 'error'}})
        finally:
            self.in_turn = False
            agents.tell_rest(self.store, self.task_id, self.told, self.client)
            try: self.steps.flush(stop if ok else 'error')
            except Exception as e: logger.debug(f'acp coding: steps not flushed - {e}')
        self.stop_reason, self.turns = stop, self.turns + 1
        # A TURN'S END IS FILED WHATEVER BECAME OF ITS ADAPTER (turnend): read as gone first, a turn its adapter died holding ended with nothing filed,
        # and a routine's run waited on it for good. One the owner STOPPED is recorded so, as a chat's stopped turn is - never as its answer (the
        # audit, 2026-11-10) - and one that failed is filed as failed, whatever failed it (the loop review, 2026-12-27)
        from . import turnend
        here, cut = bool(self.store and self.task_id), bool(failed) or stop == 'cancelled' and self.his_stop
        if cut and here: turnend.cut(self.store, self.task_id, self.sid, 'acp', failed or said, failed=bool(failed))
        if quota: self.client.close()
        if ok or self.client.alive(): self.joined = []         # ...in its conversation: a living one still has them
        if ok or self.client.last_turn: self._used(since, int((time.monotonic() - t0) * 1000))
        if not self.client.alive():
            if ok and here and not cut and not getattr(self, 'closing', False): turnend.file(self.store, self.task_id, self.sid, 'acp', said)
            return self._gone()
        # ...its end filed as every road's (turnend.file), by the Stop it says as a hook would (_event)
        self._idle(said, turn=not cut)

    def woke(self):
        """A TURN CLAUDE BEGAN ITSELF, a job it left running having reported (background.is_wake): no prompt of ours is out, so nothing said it was
        at work, his Stop reached nothing, and no end was ever filed (the loop audit, 2026-12-27). At work from here, under the gate its
        last turn had, until its own Stop hook, a failure or his Stop ends it (own_end) - or a prompt of ours takes it over (_turn)."""
        if self.in_turn or not (self.alive and self.client): return
        self.own, self.busy, self.in_turn, self.his_stop, self.turn_at = True, True, True, False, time.time()
        from . import turnend
        turnend.start(self.store, self.task_id)            # ...its row in the chat, which every surface reads

    def own_end(self, said: str = '', failed: str = ''):
        "The turn Claude began itself is over: filed as every road's is (turnend.file) - stopped or failed where it was cut."
        from . import agents, turnend
        with self._qlock:
            if not self.own: return
            self.own = self.in_turn = False
        self.turns += 1
        agents.tell_rest(self.store, self.task_id, self.told, self.client)
        try: self.steps.flush('error' if failed else 'end_turn')
        except Exception as e: logger.debug(f'acp coding: steps not flushed - {e}')
        turnend.unstart(self.store, self.task_id)          # ...one that said nothing leaves no row on its way
        if cut := bool(failed or self.his_stop): turnend.cut(self.store, self.task_id, self.sid, 'acp', failed or said, failed=bool(failed))
        self._idle(said, turn=not cut)

    def _begins(self, items: list, text: str) -> tuple:
        """A TURN BEGINS AS A CHAT'S DOES (general.send_prompt): the owner's lines it takes are his in the record (take_kept - the waiting room
        took them only after the turn had begun), and the turn is told
        the events since its cursor (events.take) - what the owner pressed, a send that failed, the cards set aside. It was told only the passed
        cards, and the facts read his new line as answered (the audit, 2026-11-10). -> (the prompt, the lines it took)."""
        lines = self._his(*items, turn=True, sid=getattr(self, 'sid', ''))        # the turn begins: what it is told below is heard here, with his lines
        if self.store and self.task_id:
            try:
                # ...THE EVENTS SINCE ITS CURSOR, as a chat's agent is told them (events.take) - his lines, and the mail the waiting room
                # passes in, are this prompt's own words
                from . import events
                lb, upto = events.take(self.store, self.task_id, skip=events.IN_BRIEF)
                if lb: text = f'{lb}\n\n{text}'
                # ...ITS CURSOR MOVES AS THE PROMPT GOES (the Codex review, 2026-12-13): moved here, a prompt that never went lost what it
                # carried for good (_turn: the prompt's own `sent`)
                self.told_upto = upto
            except Exception as e: logger.debug(f'task {self.task_id}: the turn was not told its facts - {e}')
            # ...AND WHAT THE OWNER'S MEMORY LEARNED SINCE THIS SESSION BEGAN, as a chat's kept conversation is told (general.freeze - the one
            # road): its opening brief read the memory once, and a fact told mid-conversation never reached it (the memory round, 2026-11-14)
            try:
                from . import origin
                kept, outsider = self.frozen is not None, origin.stranger(self.store, self.task_id)      # never on a stranger's task (general.prompt_parts)
                news = general.freeze(self, '', [] if outsider else [general.learned_block(self.store, self.task_id), general.unlearned(self.store, self.frozen)], kept, by_line=True)[1]
                if kept and news: text = f'{news}\n\n{text}'
            except Exception as e: logger.debug(f'task {self.task_id}: the turn was not told what the memory learned - {e}')
            text = general.on_goal(self.store, self.task_id, text)      # ...headed with the task's goal, once, as every road's turn is
        return blocked(text), lines

    def _used(self, since: str, ms: int):
        "What the turn used - the adapter's count, else the CLI's own log - added onto this session's route row (aiusage.coding_turn)."
        from . import aiusage
        if not (self.store and self.task_id): return
        try: use = aiusage.acp_turn(self.cli, self.client.last_turn, self.client.session_id, since)
        except Exception as e: logger.debug(f'acp coding {self.sid}: what the turn used was not read - {e}'); return
        aiusage.coding_turn(self.store, self.task_id, self.sid, self.cli, self.started, ms, use)

    def _idle(self, said: str = '', turn: bool = True):
        "A turn ended: the agent waits on the owner, the Board hears it, and what waited in the waiting room goes in now."
        self.busy, self.seeding, self.last = False, False, time.time()
        from . import chatlog                       # ...its last words, held back a beat as they streamed (CHUNK_S), go into the log at its end
        chatlog.flush(self.store, self.task_id)
        general.answered(self.task_id, 0)          # the turn is over: "at work" stays only for a line still kept for the next one
        if self.store and self.task_id: chatlog.advance_soon(self.store, self.task_id, whole=chatlog.REST)       # ...and its row says so (chatlog.rest)
        if said: self.witness.note({'k': 'done', 'text': said})
        # ...THE PROMPT'S RETURN IS THE TURN'S END, filed by every road's one filer (turnend.file) - never a Stop hook said in its name
        if turn and self.store and self.task_id:
            from . import turnend
            try: turnend.file(self.store, self.task_id, self.sid, 'acp', said)
            except Exception as e: logger.warning(f'acp coding {self.sid}: the turn end was not filed - {e}')
            # ...and what it left running is said over that end, as a pane's Stop says it: recorded before it, the task read finished over a job at work
            from . import background, workerstate as ws
            if jobs := background.live(self.jobs): ws.record(self.store, self.task_id, self.sid, 'background', text=background.summary(jobs), choices=jobs, source='hook')
        from . import handraise, waitroom, live
        try: live.emit('task-changed', task_id=self.task_id)
        except Exception: pass
        handraise.moved(self.task_id)
        waitroom.later(self.store, 0.3)

    def _event(self, ev: str, **p):
        """The turn's start as the worker record a hook would write (hooks._events): Codex's hooks do not run over ACP, and Claude's
        may not reach this session - one that did this turn (its notes are the witness's) has said it already."""
        from . import hooks
        if self.cli == 'claude' and self.witness.source == 'hook': return
        try: hooks._events(self, {'hook_event_name': ev, **p})
        except Exception as e: logger.debug(f'acp coding {self.sid}: worker event {ev} not written - {e}')

    def cancel(self) -> bool:
        """Stop: session/cancel - the turn ends, the conversation stays, and what is typed next carries on. Pressed while its adapter comes up
        (Remind me, the audit 2026-11-10: the chat read "working" for a minute) it stops the turn it was opened for, the moment that is sent."""
        if not (self.alive and self.busy): return False
        self.his_stop = True
        if self.client and self.in_turn:
            self.client.cancel()
            if self.own: self._wake.set()                   # ...its end is _run's to file: no prompt returns for it
        else: self.stop_next = True
        return True

    # ── updates, steps, permissions ────────────────────────────────────────────────────────────────────────────────────────
    def _echo(self, u: dict) -> bool:
        "Is this update the adapter echoing words we steered in (and drew ourselves, _show)? Each echo is dropped once, within ECHO_SECS."
        if u.get('sessionUpdate') != 'user_message_chunk' or not self._echoes: return False
        now = time.time(); self._echoes = {k: v for k, v in self._echoes.items() if now - v < ECHO_SECS}
        if self._echoes.pop(w := str((u.get('content') or {}).get('text') or '').strip(), None) is None: return False
        return True

    def _update(self, u: dict):
        if self._echo(u): return
        self._record(u)
        kind = u.get('sessionUpdate')
        if kind in ('tool_call', 'tool_call_update'):
            iid = str(u.get('toolCallId') or '')
            c = self.calls.setdefault(iid, {'streamed': False, 'shown': False})
            edit = u.get('kind') == 'edit' or any(isinstance(b, dict) and b.get('type') == 'diff' for b in u.get('content') or [])
            if u.get('kind'): c['kind'] = u['kind']
            for l in u.get('locations') or []:
                if isinstance(l, dict) and l.get('path'):
                    v = self.touched.setdefault(str(l['path']), {})
                    v.update(at=time.time(), **({'l': l['line']} if l.get('line') else {}), **({'edit': True} if edit or c.get('kind') == 'edit' else {}))
            for b in u.get('content') or []:
                if isinstance(b, dict) and b.get('type') == 'diff' and b.get('path'):
                    self.touched.setdefault(str(b['path']), {}).update(at=time.time(), edit=True)
                    self.witness.note({'k': 'file', 'path': str(b['path']), **self._src()}); self._files = ([], 0.)
            if (d := ((u.get('_meta') or {}).get('terminal_output_delta') or {}).get('data')):
                if not c['shown']: self._show_cmd(c, (u.get('rawInput') or {}).get('command') or u.get('title') or '')
                c['streamed'] = True; self._out(_crlf(d), output=True)
        elif kind == 'plan':
            items = [{'text': str((e or {}).get('content') or ''), 'status': str((e or {}).get('status') or 'pending')} for e in u.get('entries') or []]
            self.witness.note({'k': 'todos', 'items': items, **self._src()})
        try: self.steps and self.steps(u)
        except Exception as e: logger.debug(f'acp coding: a step was not read - {e}')
        if self.walled: self.walled(u)
        if time.time() - self._live_at >= 0.2:
            self._live_at = time.time()
            try:
                from . import live as live_bus
                live_bus.emit('run-tail', task_id=self.task_id)
            except Exception: pass

    def _src(self) -> dict: return {} if self.witness.source == 'hook' else {'source': 'acp'}

    def _show_cmd(self, c: dict, cmd):
        if isinstance(cmd, list): cmd = ' '.join(map(str, cmd))
        if cmd and not c['shown']: c['shown'] = True; self._out(f'\r\n\x1b[1;33m$\x1b[0m {_crlf(cmd)}\r\n', output=True)

    def _trace(self, kind, name, detail=None):
        "ACPSteps' ended steps: the witness (the Board card), the history (the transcript) and the terminal a Wall cell shows."
        d = detail if isinstance(detail, dict) else {}
        if kind == 'tool_call':
            args = d.get('args') or {}
            cmd = args.get('command') or args.get('cmd') or ''
            target = cmd or args.get('file_path') or args.get('path') or args.get('pattern') or args.get('query') or args.get('url') or ''
            self.witness.note({'k': 'tool', 'name': str(name), 'target': str(target if not isinstance(target, list) else ' '.join(map(str, target))), **self._src()})
            self.history.append(('step', f"{name} {str(target)[:200]}".strip()))
            c = self.calls.setdefault(str(d.get('tool_call_id') or ''), {'streamed': False, 'shown': False})
            if cmd and (_SHELL.match(str(name)) or c.get('kind') == 'execute'): self._show_cmd(c, cmd)
        elif kind == 'tool_result':
            c = self.calls.get(str(name)) or {}
            if c.get('shown') and not c.get('streamed') and (out := _unfence(d.get('result') or '').strip()):
                self._out(_crlf(out[-20000:]) + '\r\n', output=True)
        elif kind == 'progress' and name == 'text' and isinstance(detail, str) and detail.strip():
            self.history.append(('said', detail.strip())); self.witness.note({'k': 'say', 'text': detail.strip(), **self._src()})
            self._out(f'\r\n{_crlf(detail.strip())}\r\n')
        elif kind == 'permission': self.history.append(('step', f"{d.get('answer')}: {name} {d.get('why') or ''}".strip()))

    def _permit(self, params: dict):
        "The ask onto its call: the trace's copy fills its gaps, the chat's record has it as the call's update (acp.asked_update); the gate answers."
        try:
            self.steps.asked(params.get('toolCall'))
            if (u := acp_mod.asked_update(params)): self._record(u)
        except Exception as e: logger.debug(f'acp coding: an asked step was not read - {e}')
        return self.gate(params)

    # ── ending ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
    def keep(self):
        "File the transcript on the task, as a pty does on exit and on close - the conversation itself is already kept (record_update)."
        if not (self.store and self.task_id and self.keep_transcript) or getattr(self, '_kept', False): return
        try: self.store.add_transcript(self.task_id, self.sid, self.transcript_text(), self.agent, self.cwd, self.ext_id, brain=self.cli); self._kept = True
        except Exception as e: logger.warning(f'could not file the transcript for {self.sid}: {e}')

    def close(self):
        self.closing = True
        self.keep()
        self.alive, self.ended, self.busy = False, time.time(), False
        self._wake.set()
        if self.client: self.client.close()
        self._emit(None)
        if self.store and self.task_id:
            from . import terminal as term
            term._ended(self.store, self.task_id)

    def _gone(self):
        "Its process ended by itself: filed, and the task released as a pty's exit releases it (Term._pump's ending)."
        if not self.alive: return
        if self.own:                                        # ...a turn Claude began itself has no prompt of ours to file its end
            from .clipool import MID_TURN
            self.own_end(failed='' if self.his_stop else MID_TURN)
        general.answered(self.task_id, every=True)          # ...no turn will take the lines it was opened for: never "working" over nothing
        self.alive, self.ended, self.busy = False, time.time(), False
        self._wake.set()
        self.keep(); self._emit(None)
        from . import blackboard, browserview as bv, handraise, terminal as term, waitroom
        if self.store and self.task_id: term._ended(self.store, self.task_id)
        bv.close(self.sid, self.task_id)
        if self.store and self.task_id:
            if not getattr(self, 'on_purpose', False):
                term.release_task(self.store, self.task_id)
                for x in self.joined: self.store.add_waiting(self.task_id, x, 'router')
            blackboard.drain_later(self.store); waitroom.later(self.store)
        handraise.moved(self.task_id)

    # ── quiet when idle ────────────────────────────────────────────────────────────────────────────────────────────────────
    def idle_why(self, now: float = None) -> str:
        "'' when this session may idle out now (idle_out), else why it stays - general.GeneralSession.idle_why's rules, for a coding session."
        if not self.alive: return 'ended'
        if self.busy or self.in_turn or self.seeding or self._q or not self.client: return 'a turn is on'
        from . import presswait            # ...and never under a call of it held at his card (general.GeneralSession.idle_why)
        if presswait.holding(at=(self.store, self.task_id)): return 'a call of it waits for his press'
        if ((now or time.time()) - self.last) < general.idle_for(): return 'not idle long enough'
        if not self.ext_id: return 'it has no conversation to resume'
        from . import background, workerstate as ws
        if background.live(self.jobs): return 'a job it left running has not ended'          # ...its process is the job's too: closed, both went and nobody was told
        if self.store.waiting_notes(self.task_id): return 'notes wait for it'
        if self.held: return 'a question is held for the owner'
        if ws.asking_of(self.store, self): return 'it asked the owner something'
        return ''

    def idle_out(self, now: float = None) -> bool:
        """Close QUIETLY after the general agent's idle period with nothing going on (general.idle_out, the owner 2026-11-05: "instead of keeping
        it open forever it should just shut down keeping the chat same ui ... restart in backend"). Not a close: no line in the chat, no
        report, the task's state untouched. The adapter stops, its conversation stays the agent's own, and the next input brings it back
        as this same run on session/resume (wake)."""
        if self.idle_why(now): return False
        self.on_purpose = self.closing = True
        self.alive, self.ended, self.busy = False, time.time(), False
        self._wake.set()
        self.keep()
        IDLED[self.task_id] = self
        if self.client: self.client.close()
        self._left()
        logger.info(f'task {self.task_id}: its agent was idle for {int(general.idle_for())}s and closed quietly - the next input starts it again')
        return True


# QUIET WHEN IDLE (general.IDLED's twin): a coding session over ACP nobody has spoken to for the general agent's idle period closes without a
# word (ACPCoding.idle_out) and the next input brings it back (wake). Kept apart from general.IDLED: what comes in for it is a coding turn.
IDLED: dict = {}             # task id -> the ACPCoding that idled out: its sid, its conversation id, its history
_WAKE = threading.Lock()     # one wake at a time (wake)


def idled(tid, store=None) -> bool:
    "Did this task's coding session idle out, with nothing since? A closed task's is over, not idled (with `store`)."
    from . import terminal as term
    if tid not in IDLED or any(getattr(x, 'alive', False) and x.task_id == tid for x in list(term.SESSIONS.values())): return False
    return store is None or (store.get_task(tid) or {}).get('Status') not in ('done', 'dropped')


def wake(store, tid):
    """The idled-out session back as the same run (its sid) on its own conversation (session/resume), opened with nothing typed - the input
    that woke it is its next prompt - or the session already live on the task. None when it did not idle out, or when the task is a stranger's since: that opens on the stranger's
    floor the ordinary way (a fresh start), never on this session's full one.
    ONE WAKE AT A TIME: the waiting room's clock and the input itself both look, and the second found no session yet and no idled one -
    and started a fresh agent beside it. It waits here, and is handed the session the first one woke."""
    from . import origin, terminal as term
    with _WAKE:
        if (live := next((x for x in list(term.SESSIONS.values()) if getattr(x, 'alive', False) and x.task_id == tid), None)):
            return live
        if not idled(tid, store): return None
        old = IDLED.pop(tid)
        try:
            if origin.stranger(store, tid): return None
        except Exception: return None
        t = term.open_session(store, old.agent, tid, None, old.opened_in, old.rows, old.cols, 'router', old.model, resume=old.ext_id, sid=old.sid)
        if term.is_acp(t): t.history = list(old.history) + t.history
        return t
