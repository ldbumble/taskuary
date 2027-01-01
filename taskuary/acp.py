"""Drive an agent over the Agent Client Protocol: JSON-RPC, newline-delimited, on its stdio.

One protocol instead of a dialect per CLI. `clis.py` is that dialect today - claude takes `-p`,
codex takes `exec`, devin spells its approval bypass as a mode - and the session half is worse:
gemini and cursor hand out no id at all, so `sessionfiles` hashes a project root and reads the
vendor's own temp directory to learn what conversation just happened. `session/new` returns it.

The shape is `mcp.py`'s - spawn, a pump thread reading NDJSON, requests matched by id - with one
real difference. MCP as we use it is one-way: we ask, the server answers, and every inbound
message is a reply. ACP is BIDIRECTIONAL. Mid-turn the agent sends requests to US, and an
unanswered one is not an error, it is a hang - the same deadlock `clis.py` documents for a
headless run with no approval flag, one layer up. So the pump dispatches three kinds:

    id + result/error   our reply          -> hand to the waiting caller
    method, no id       a notification     -> session/update, streamed into the run trace
    method + id         the agent asking   -> MUST be answered, here, immediately

Answering happens on the pump thread on purpose: the caller is blocked in `request()` waiting for
the turn to end, so anything that routed the answer back through it would deadlock on itself.

Scope: every headless CLI run of the general agent, on a CLI that speaks ACP natively or through an
adapter (claude, codex: clis.ADAPTERS), and a coding session on claude or codex (acpcoding.py - the pty
stays its fallback). See docs/acp-transport.md.
"""
import json, os, queue, subprocess, threading, time
from loguru import logger

from . import aiusage, spawn
from .acphelpers import Helpers, parent_of
from .clipool import MID_TURN, PartWay, ended_early

VERSION = 1
# what we tell the agent we can do. Omitted means UNSUPPORTED per the spec, and `fs` is omitted on
# purpose: declaring it would route the agent's file reads through Taskuary, which is a different
# project. Under `-p` today it uses its own hands, and this keeps that true. `subagents`: a helper it starts is a session we follow (acphelpers).
CLIENT_CAPS = {'fs': {'readTextFile': False, 'writeTextFile': False}, 'terminal': False, 'subagents': {}}
# ONCE, never always: an allow_always ("don't ask again for commands that start with git") would stop the next call reaching us
ALLOW_KINDS, REJECT_KINDS = ('allow_once', 'allow_always'), ('reject_once', 'reject_always')


# the session/update kinds that are the session's state - {kind: (where it is kept, the field that carries it)}
SESSION_STATE = {'available_commands_update': ('commands', 'availableCommands'), 'current_mode_update': ('mode', 'currentModeId'),
                 'usage_update': ('usage', None), 'config_option_update': ('options', 'configOptions')}      # ...None: the update is the state


def _system(text) -> dict:
    "session/new's and session/resume's `systemPrompt`, appended to the agent's own instructions - on stdin, so no length limit of a command line."
    return {'systemPrompt': {'mode': 'append', 'content': [{'type': 'text', 'text': str(text)}]}} if text else {}


class ACPAgentError(RuntimeError):
    """The agent answered with an error, or died holding a turn."""


class DiedMidTurn(ACPAgentError, PartWay):
    "The agent died holding a turn: said in the one sentence for it (clipool.MID_TURN), with the conversation it was on."


class CutShort(ACPAgentError, PartWay):
    """A turn its adapter cancelled itself at a no (codex-acp's only reject, `cancel`, where a call asks to leave its workspace) that it could not
    go on from - one it only asked for again - and no Stop of his: stopped part-way at that step, in the sentence for it
    (clipool.ended_early), never filed as an answer on its half sentence."""


class NoAnswer(ACPAgentError):
    "A request the agent had not answered in its time: what came of it is not known - never read as its no."


class ACPStartError(ACPAgentError):
    """The agent never got as far as a session: it did not start, or failed initialize. Nothing of the turn ran, so the
    caller may take another road (agents.run_cli falls back to the argv one)."""


def asked_update(params: dict) -> dict:
    """A session/request_permission as the update of its call it is (the spec: its toolCall IS a ToolCallUpdate for that call), marked as the
    ask - it fills only the gaps of a call the agent announced, and is never a row of its own (conversation.acp_steps). {} without a call."""
    tc = (params or {}).get('toolCall') or {}
    if not isinstance(tc, dict) or not tc.get('toolCallId'): return {}
    meta = {**(tc.get('_meta') or {}), 'taskuary': {'ask': True}}
    return {**{k: v for k, v in tc.items() if k != 'status'}, 'sessionUpdate': 'tool_call_update', '_meta': meta}


class Later:
    """A permission the owner answers on his card (presswait): run(gone) waits for his press - `gone()` true ends the wait, the session or
    its turn being over - and returns the outcome to send."""
    def __init__(self, run): self.run = run


ENDS_TURN = ('cancel', 'abort')     # the optionIds of a reject that aborts its turn (codex-acp), picked only where no other reject is offered
SAID = '_said'                      # an answer's own words (gate._no), kept by the client for its turn - never sent: ACP has no field for them


def ends(out: dict) -> bool:
    "Does answer `out` end its turn at the adapter - a reject in ENDS_TURN (codex-acp's `cancel`), or no option at all."
    return (out or {}).get('outcome') != 'selected' or str((out or {}).get('optionId')) in ENDS_TURN
def carrying(out: dict, words: str) -> dict: return {**out, SAID: str(words)}


def pick(options: list, allow: bool) -> dict:
    "The outcome for a permission request: the first option of the wanted kind, in ALLOW_KINDS/REJECT_KINDS order."
    kinds = ALLOW_KINDS if allow else REJECT_KINDS
    # ...A NO THAT LETS THE TURN GO ON BEFORE ONE THAT CANCELS IT (codex-acp: "No, continue without running it" beside "No, and tell Codex what
    # to do differently", both reject_once - the second aborts the turn: Codex's own `abort` beside its `denied`). Where a cancel is the only
    # reject (codex-acp's file change, a command asked outside its sandbox), the no rides on it (SAID) and its turn goes on from those words (prompt)
    o = next((o for k in kinds for last in (False, True) for o in options or [] if o.get('kind') == k and (str(o.get('optionId')) in ENDS_TURN) == last), None)
    return {'outcome': 'selected', 'optionId': o['optionId']} if o else {'outcome': 'cancelled'}


def _why(err) -> str:
    """An error reply in words: its message, and the reason its `data` carries. An adapter's SDK answers any throw as a bare "Internal error",
    the throw's own words in data.details (a settings file the wall would not let it open: "EPERM: operation not permitted, open ...") -
    without them the owner read "Internal error" and nothing he could act on."""
    if not isinstance(err, dict): return str(err)
    msg, d = str(err.get('message') or err), err.get('data')
    why = str((d.get('details') or d.get('message') or '') if isinstance(d, dict) else d or '').strip()
    return f'{msg} - {why}' if why and why not in msg else msg


# A CALL IN THE ONE VOCABULARY EVERY READER HERE KNOWS (gate.tool_of, readgate, the chat's steps), put so as it comes in, whatever its CLI calls its
# tools: Grok names its own in `_meta` (`list_dir`, kind "other", its folder in `target_directory` - a listing no gate would have read as one),
# reaches a server's tool as {tool_name: "<server>__<tool>", tool_input}, and its shell on Windows is PowerShell.
_SHELL = 'PowerShell' if os.name == 'nt' else 'Bash'
_TOOLS = {'read_file': 'Read', 'list_dir': 'LS', 'grep': 'Grep', 'search_replace': 'Edit', 'write': 'Write', 'web_fetch': 'WebFetch', 'web_search': 'WebSearch',
          'run_terminal_command': _SHELL, 'monitor': _SHELL}
_ARGS = {'target_file': 'file_path', 'source_file': 'file_path', 'target_directory': 'path'}
def plain_call(c: dict) -> dict:
    "An ACP tool call or its update with its name and input as the rest of Taskuary reads them - any other update as it came."
    raw, meta = c.get('rawInput'), c.get('_meta')
    own = meta.get('x.ai/tool') if isinstance(meta, dict) else None
    if isinstance(own, dict) and not c.get('name') and (n := _TOOLS.get(str(own.get('name')))): c = {**c, 'name': n}
    if not isinstance(raw, dict): return c
    server, _, tool = str(raw.get('tool_name') or '').partition('__')
    if tool and 'tool_input' in raw: return {**c, 'rawInput': {'server': server, 'tool': tool, 'arguments': raw['tool_input']}}
    return {**c, 'rawInput': {_ARGS.get(k, k) if _ARGS.get(k) not in raw else k: v for k, v in raw.items()}} if _ARGS.keys() & raw.keys() else c


class ACPClient:
    """One connection to one agent process: one session, one task's. A kept conversation holds it between turns (clipool)."""
    joins, _turn = False, False          # a prompt sent mid-turn joins that turn (clis `joins`, steer); a turn is at work (prompt)
    cancels, ended, owed, refused = 0, 0, (), ''   # ...read by prompt() before any request (a client built bare has them too); the step its last no refused
    helpers = None                       # the helpers its session started (acphelpers.Helpers)
    carry = ()                           # the words of a no whose answer ended the turn (SAID): what its turn goes on with

    thinks = False      # its thoughts are its reasoning, as ACP says - never words to him (agents: every tool but the one whose adapter says `notes`)
    def __init__(self, cmd, args=None, cwd=None, env=None, timeout=1200, on_update=None, permit=None, task=None):
        self.timeout, self.on_update, self.session_id, self.permit = timeout, on_update, None, permit
        # ...a reply goes to ITS caller by id: a steer (steer) waits beside the turn's own session/prompt, and one shared queue handed
        # each caller the other's reply to drop
        self._id, self._waiters, self._idlock, self._alive = 0, {}, threading.Lock(), True
        self._caps, self._meta, self._write_lock, self.options, self.last_turn = {}, {}, threading.Lock(), [], {}
        self._joined = []                # prompts that joined the turn at work (steer), answered with it
        self.unnamed_own = False         # a chunk with no message id is the adapter's own line, not the model's (clis.ADAPTERS `unnamed_own`)
        self.state = {}                  # the session's own state as it says it: commands, mode, usage (SESSION_STATE)
        self.cancels = 0                 # turns cancelled - a permission waiting for his press ends with its turn (Later)
        self.after = []                  # what its session put in place that its end takes away (agenttools.own_file)
        try:
            # ...always inside the wall (spawn.agent); `task` the one it works, None for a connector started ahead of any
            self.p = spawn.agent([cmd] + list(args or []), task=task, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='replace',
                                 cwd=cwd, env=env, shell=False)
        except PermissionError: raise
        except OSError as e: raise ACPStartError(f'{cmd} did not start: {e}') from e
        self._err = []
        threading.Thread(target=self._pump, daemon=True).start()
        self._err_reader = threading.Thread(target=lambda: self._err.append(self.p.stderr.read()), daemon=True); self._err_reader.start()

    # ── wire ────────────────────────────────────────────────────────────────────────────────
    def _send(self, msg):
        with self._write_lock:
            self.p.stdin.write(json.dumps(msg) + '\n'); self.p.stdin.flush()

    def _pump(self):
        try:
            for line in self.p.stdout:
                line = line.strip()
                if not line: continue
                try: m = json.loads(line)
                except ValueError:
                    logger.debug(f'acp: not JSON, ignored: {line[:200]}'); continue
                method, mid = m.get('method'), m.get('id')
                if method is None:                                      # a reply to us - to whoever is still waiting on it
                    if (q := self._waiters.get(m.get('id'))): q.put(m)
                elif mid is None: self._notified(m)                     # a notification
                else: self._asked(m)                                    # a request TO us
        except Exception as e:
            logger.debug(f'acp: pump ended - {e}')
        finally:
            self._alive = False
            for q in list(self._waiters.values()): q.put(None)      # wake anyone waiting rather than let them hang

    def _notified(self, m):
        if m.get('method') != 'session/update': return
        p = m.get('params') or {}
        self.helpers = self.helpers or Helpers()
        for u in self.helpers.read(p.get('sessionId'), plain_call(p.get('update') or {})): self._news(u)

    def _news(self, u: dict):
        # ...WHAT THE SESSION IS, NOT WHAT IT SAID (the owner, 2026-11-23: adopt the open-source model - Zed, agent-shell): its commands, its mode,
        # its usage and its options are its state, kept here as they change - never a line of the chat (chatlog.feed draws no row of them)
        if (kind := u.get('sessionUpdate')) in SESSION_STATE:
            key, val = SESSION_STATE[kind]; got = u.get(val) if val else {k: v for k, v in u.items() if k != 'sessionUpdate'}
            if got is not None: self.state[key] = got
            if kind == 'config_option_update' and isinstance(got, list): self.options = got
            # ...ITS MODE IS ONE FACT (the real claude-agent-acp, 2026-12-09: switched to a model with no reviewer it fell from auto to
            # acceptEdits and said so only here - the option every reader asks still read auto): the option says what the session says
            if kind == 'current_mode_update' and got:
                for o in self.options:
                    if 'mode' in (o.get('id'), o.get('category')): o['currentValue'] = got
            # ...AND A SESSION THAT MUST RUN IN ONE MODE ENDS WHERE IT LEAVES IT (agents.in_mode `must`: a stranger's, in its reviewer's): its
            # turn is over there, part-way, and nothing more of it runs - never on in a mode nobody chose for it
            if (must := getattr(self, 'must_mode', '')) and self.option('mode').get('currentValue') not in ('', None, must):
                logger.warning(f"acp: the session left its '{must}' mode for '{self.option('mode').get('currentValue')}' - ended")
                threading.Thread(target=self.close, daemon=True, name='acp-left-its-mode').start()
        if not self.on_update: return
        try: self.on_update(u)
        except Exception as e: logger.debug(f'acp: update handler raised - {e}')

    def _asked(self, m):
        """Answer the agent's own request. Silence here is a hang, so every branch replies. A permission the owner answers on his card (Later)
        is answered off this thread once he has pressed - the reader goes on reading meanwhile."""
        method, mid = m.get('method'), m.get('id')
        if method == 'session/request_permission':
            params = m.get('params') or {}
            if isinstance(params.get('toolCall'), dict): m = {**m, 'params': {**params, 'toolCall': plain_call(params['toolCall'])}}
            out = self._permit(m.get('params') or {})
            if isinstance(out, Later):
                n0 = self.cancels, self.ended
                def answer():
                    try: got = out.run(lambda: not self.alive() or (self.cancels, self.ended) != n0)
                    except Exception as e:
                        logger.warning(f'acp: the wait for his press raised, so the call is refused - {e}'); got = pick((m.get('params') or {}).get('options'), False)
                    if self.alive():
                        try: self._send({'jsonrpc': '2.0', 'id': mid, 'result': {'outcome': self._noted(m, got)}})
                        except Exception as e: logger.debug(f'acp: the answer after his press was not sent - {e}')
                threading.Thread(target=answer, daemon=True, name='acp-press').start()
            else: self._send({'jsonrpc': '2.0', 'id': mid, 'result': {'outcome': self._noted(m, out)}})
        else:
            # fs/* and anything else we never advertised. Refusing explicitly beats a hang, and
            # names the capability in the log rather than leaving a silent stall to diagnose.
            logger.debug(f'acp: refused {method} - not a capability we advertise')
            self._send({'jsonrpc': '2.0', 'id': mid,
                        'error': {'code': -32601, 'message': f'{method} is not supported by this client'}})

    def _noted(self, m, out: dict) -> dict:
        "`out`, the answer to permission request `m` - a no kept as the step it refused (`refused`: what a turn its adapter cancelled stopped at)."
        params, words = m.get('params') or {}, out.pop(SAID, '')
        if words: self.carry = [*self.carry, words]
        kind = next((str(o.get('kind')) for o in params.get('options') or [] if o.get('optionId') == out.get('optionId')), '')
        if out.get('outcome') != 'selected' or kind.startswith('reject'): self.refused = str((params.get('toolCall') or {}).get('title') or '').strip()[:200] or 'a step'
        return out

    def _permit(self, params):
        """The answer to one permission request, decided by `permit` (gate.answerer: Taskuary's own rules). No rule set, or one that raises,
        refuses - neither is a yes."""
        if not self.permit:
            logger.warning('acp: a permission asked with no rule set is refused'); return pick(params.get('options'), False)
        try: return self.permit(params)
        except Exception as e:
            logger.warning(f'acp: the permission rule raised, so the call is refused - {e}')
            return pick(params.get('options'), False)

    def _last_words(self) -> str:
        """Why the adapter went, for the log: its exit code and the tail of what it wrote to stderr - read to its end first. The reader thread
        finishes only at the stream's end, so a death noticed at once logged just "the agent exited" (the walk, 2026-11-22: a Codex adapter
        died 0.3 s after a command was allowed, and nothing said why)."""
        r = getattr(self, '_err_reader', None)
        if r is not None: r.join(1.0)
        code = self.p.poll() if getattr(self, 'p', None) is not None else None
        tail = ''.join(self._err).strip()[-600:]
        return ' - '.join(x for x in (f'exit code {code}' if code is not None else '', tail) if x)

    def request(self, method, params=None, timeout=None, sent=None):
        """The agent's answer to `method`. EVERY WAY IT CAN FAIL IS AN ACPAgentError, IN WORDS: a pipe that would not take it is an agent that is gone,
        and no answer in time is said so - a bare OSError or queue.Empty passed every reader of a failed turn, and its chat read "working" for good."""
        with self._idlock: self._id += 1; mine = self._id; q = self._waiters[mine] = queue.Queue()
        wait = timeout or self.timeout
        try:
            on = self._alive
            if on:
                try: self._send({'jsonrpc': '2.0', 'id': mine, 'method': method, **({'params': params} if params else {})})
                except (OSError, ValueError) as e: logger.warning(f'acp: {method} could not be written to the agent - {e}'); self.close(); on = False
            if on and sent: sent()                        # ...once it is on its way: a cancel then is this request's (prompt)
            try: m = q.get(timeout=wait) if on else None
            except queue.Empty: raise NoAnswer(f'no answer to {method} in {wait:g}s{self._said()}') from None
            if m is None:
                err = self._last_words()
                # ...a turn it died holding is said as a chat CLI's that died mid-turn (clipool.MID_TURN): one sentence for one fact, whatever the agent
                # ...and nothing of the process after it, which the chat drew as "(the agent exited)" - that detail is the log's
                if method == 'session/prompt': logger.warning(f"acp: died mid-turn - {err or 'the agent exited'}"); raise DiedMidTurn(MID_TURN, self.session_id)
                raise ACPAgentError(f'the agent stopped during {method}' + (f': {err[-300:]}' if err else ''))
            if 'error' in m:
                e = ACPAgentError(f"{method}: {_why(m['error'])}"); e.method = method; raise e   # ...read by agents.prompt_failure
            return m.get('result')
        finally: self._waiters.pop(mine, None)            # a reply to a request we gave up on is dropped by the pump

    # ── protocol ────────────────────────────────────────────────────────────────────────────
    def connect(self) -> dict:
        "initialize. Any failure here is a start failure (ACPStartError): no session exists yet, so nothing has run."
        try:
            r = self.request('initialize', {'protocolVersion': VERSION, 'clientCapabilities': CLIENT_CAPS,
                                            'clientInfo': {'name': 'taskuary', 'version': '1'}}, timeout=90) or {}
        except ACPStartError: raise
        except ACPAgentError as e: raise ACPStartError(str(e)) from e
        self._caps, self._meta = r.get('agentCapabilities') or {}, r.get('_meta') or {}
        return self._caps

    def _said(self) -> str: return f': {"".join(self._err)[:300]}' if self._err else ''
    def can(self, capability) -> bool: return bool(self._caps.get(capability))
    def can_resume(self) -> bool: return 'resume' in (self._caps.get('sessionCapabilities') or {})
    def can_steer(self) -> bool: return self.joins or bool(((self._meta or {}).get('steering') or {}).get('supported'))

    # MID-TURN INPUT (the steering extension both coding adapters advertise at initialize as _meta.steering.supported - claude-agent-acp
    # 0.101.0 and codex-acp 2.5.0, read from their code 2026-11-06): `_session/steering` puts words INTO the running turn instead of
    # queueing a session/prompt behind it. With idleBehavior promptRequired an idle session takes nothing and says so - the words stay ours
    # to send as the next session/prompt, never a turn the adapter starts on its own that nobody is waiting on.
    # ...AND AN AGENT WHOSE PROMPT JOINS THE TURN AT WORK (`joins`, clis: OpenCode 1.19.6, read from its binary 2026-12-09 - no steering advertised,
    # but its session/prompt mid-run adds the message to the running loop, which reads the session's messages at each step, and answers it when
    # that loop ends) is steered by that prompt: sent beside the turn's own, its answer waited for by the turn (prompt), never a turn of its own
    STEER = '_session/steering'
    def steer(self, text, timeout: float = 60) -> str:
        "'injected' when the words joined the running turn; else what the adapter said ('promptRequired': no turn runs; 'failed'), or ''."
        from .redact import scrub
        self.verify_model()
        if self.joins and not ((self._meta or {}).get('steering') or {}).get('supported'):
            with self._idlock:
                if not self._turn or not self._alive: return 'promptRequired'
                self._id += 1; mine = self._id; self._waiters[mine] = q = queue.Queue(); self._joined.append((mine, q))
            self._send({'jsonrpc': '2.0', 'id': mine, 'method': 'session/prompt', 'params': {'sessionId': self.session_id, 'prompt': blocks(scrub(text), self._caps)}})
            return 'injected'
        r = self.request(self.STEER, {'sessionId': self.session_id, 'prompt': [{'type': 'text', 'text': scrub(text)}],
                                      '_meta': {'steering': {'idleBehavior': 'promptRequired'}}}, timeout=timeout) or {}
        return str(r.get('outcome') or '')

    def _opened(self, r, session_id=None) -> str:
        r = r or {}
        self.helpers = None              # ...those of an earlier session, or told again as it was replayed, are none of this one's
        self.session_id, self.options = r.get('sessionId') or session_id, r.get('configOptions') or self.options
        return self.session_id

    def new_session(self, cwd, mcp=None, meta=None, dirs=None, system=None) -> str:
        """`dirs`: folders the session works in beside `cwd` (the spec's additionalDirectories - codex-acp's writable roots of its sandbox).
        `system`: instructions the adapter appends to its agent's own (codex-acp 2.5.0: `systemPrompt`, its thread's developer instructions)."""
        r = self.request('session/new', {'cwd': str(cwd or os.getcwd()), 'mcpServers': list(mcp or []), **_system(system),
                                         **({'additionalDirectories': list(dirs)} if dirs else {}), **({'_meta': meta} if meta else {})}, timeout=120)
        return self._opened(r)

    def load_session(self, session_id, cwd, mcp=None, meta=None, dirs=None, system=None) -> str:
        """Continue the agent's OWN conversation. session/resume where it is offered: the same conversation, nothing replayed.
        Else session/load, which replays the whole thread as session/update first - muted here, or every step of every earlier
        turn would be traced again as this turn's work."""
        p = {'sessionId': session_id, 'cwd': str(cwd or os.getcwd()), 'mcpServers': list(mcp or []), **_system(system),
             **({'additionalDirectories': list(dirs)} if dirs else {}), **({'_meta': meta} if meta else {})}
        if self.can_resume(): return self._opened(self.request('session/resume', p, timeout=120), session_id)
        outer, self.on_update = self.on_update, None
        try: return self._opened(self.request('session/load', p), session_id)
        finally: self.on_update = outer

    def rename(self, command: str, title: str) -> bool:
        """The session named `title` by the adapter's own command (`command`, '{title}' in it), which it answers itself - no model is asked,
        and nothing of it joins the conversation. Its updates are muted, as a replay's are. False where it was not taken."""
        outer, self.on_update = self.on_update, None
        try: self.request('session/prompt', {'sessionId': self.session_id, 'prompt': [{'type': 'text', 'text': command.format(title=title)}]}, timeout=30); return True
        except ACPAgentError as e: logger.info(f'acp: the session was not named - {e}'); return False
        finally: self.on_update = outer

    def option(self, want) -> dict:
        "A session config option by its id or its category ('model', 'thought_level', 'mode'); {} when the agent offers none."
        return next((o for o in self.options if want in (o.get('id'), o.get('category'))), {})

    def values(self, want) -> list:
        "The values option `want` offers - a select's options, flat or in the protocol's groups ({group, options})."
        return [x.get('value') for g in self.option(want).get('options') or [] if isinstance(g, dict)
                for x in (g.get('options') if isinstance(g.get('options'), list) else [g]) if isinstance(x, dict) and x.get('value')]

    def set_option(self, want, value) -> bool:
        """session/set_config_option. False, and nothing sent, when the agent has no such option or not that value - a model
        it does not list is said, never sent to fail the session. Both adapters list their models and efforts here."""
        o = self.option(want)
        # ...a model id the agent does not list as such is still asked: an adapter resolves it to the row that runs it (claude-agent-acp),
        # and its no is a False here
        model = want == 'model'
        if not o or value in (None, '') or (o.get('options') and not model and value not in self.values(want)): return False
        if o.get('currentValue') == value: return True
        try: r = self.request('session/set_config_option', {'sessionId': self.session_id, 'configId': o['id'], 'value': value}, timeout=60)
        except ACPAgentError as e:
            if model and getattr(self, '_alive', True) and not isinstance(e, NoAnswer): return False
            raise
        self.options = (r or {}).get('configOptions') or self.options
        return True

    def verify_model(self):
        want = getattr(self, 'required_model', '')
        if not want: return
        active = self.option('model').get('currentValue')
        if active != want:
            raise ACPAgentError(f"Requested {want}, but the adapter reports {active or 'no active model'}. Prompt withheld.")

    def prompt(self, text, sent=None) -> tuple:
        """(stopReason, what the agent answered). Text is collected from the same agent_message_chunk updates that stream to the
        trace - one pass, two consumers.

        THE ANSWER IS WHAT IT SAID LAST, after its last tool call - what claude's `result` and codex's last agent_message are on the
        argv road. Its words before are steps in the trace (agents.ACPSteps); joined into the answer they read "I'll list the
        files... There are 3 files" as one reply. All of it when it said nothing after its last call."""
        said, cut, of, own, tail, note, called, steps = [], [0], [None], [], [], [], [False], {}     # note: what it wrote as a thought since its last call; tail: the adapter's own lines since the model's last word or call
        self.last_turn, self.refused, self.carry, n0 = {}, '', [], self.cancels
        outer = self.on_update
        t0, first = time.time(), [None]          # ...the wait before the model's first word, in the log (a slow start read, never guessed)
        def collect(u):
            kind = u.get('sessionUpdate')
            if first[0] is None: first[0] = time.time(); logger.info(f'acp: first update {first[0] - t0:.1f}s after the prompt ({kind})')
            # ...A HELPER'S WORDS AND CALLS ARE ITS OWN, never the answer's and never a break in it: at work beside the lead, what it said was
            # filed in the middle of the lead's reply
            if parent_of(u): return outer and outer(u)
            # ...THE ADAPTER'S OWN LINE IS NEVER THE AGENT'S WORDS (clis.ADAPTERS `unnamed_own`): Codex's "Warning: Model metadata ... not found"
            # stood above every answer, and a turn's provider error stood as its answer, raw JSON and all (the gateway walk, 2026-11-20). It
            # goes to the log; a turn that said nothing else failed, in those words (say.turn_failed reads them for him)
            # ...AND SO DID ONE IT ENDED (walk 12, 2026-11-23): the gateway's budget 422 came after "I'll check the workspace..." and a call,
            # was dropped for the words before it, and the task read "agent done". A line the model went on past (a warning) is not the end
            if kind == 'agent_message_chunk' and self.unnamed_own and not u.get('messageId'):
                own.append(_text_of(u.get('content'))); tail.append(own[-1]); logger.info(f'acp: the adapter said: {own[-1].strip()[:400]}'); return
            if kind in ('agent_message_chunk', 'tool_call', 'plan'): tail.clear()
            if kind in ('tool_call', 'plan'): called[0] = True
            if kind in ('tool_call', 'tool_call_update'): steps.setdefault(u.get('toolCallId'), {}).update({k: u[k] for k in ('title', 'rawInput') if u.get(k)})
            # ...REASONING IS NOT WORDS (the owner, 2027-01-01, of Grok's "The user is asking how...": "why is this line there?"): it moves the working line, no row
            if kind == 'agent_thought_chunk' and self.thinks: u = {**u, '_meta': {**(u.get('_meta') or {}), 'reasoning': True}}
            elif kind == 'agent_thought_chunk': note.append(_text_of(u.get('content')))
            elif kind in ('tool_call', 'plan'): note.clear()
            # a message resumed after a tool call is a new paragraph: copilot and devin both stream
            # "Hello!" / tool_call / "What would you like..." and the result read "Hello!What would you"
            if kind == 'agent_message_chunk':
                # ...but A PIECE OF THE SAME MESSAGE GOES ON WITH IT (walk 2, 2026-11-21, Codex): a shell call left running posted an update
                # mid-message, the answer was cut there, and only its tail - '_left": false}' - was filed, question and summary lost
                if said and said[-1] is None and u.get('messageId') and u.get('messageId') == of[0]: said.pop()
                elif said and said[-1] is None: said[-1] = chr(10); cut[0] = len(said)
                # ...and so is a new message said straight after another (the adapter names each chunk's message): they ran together
                elif said and u.get('messageId') != of[0]: said.append(chr(10) * 2)
                of[0] = u.get('messageId')
                said.append(_text_of(u.get('content')))
            elif kind in ('tool_call', 'tool_call_update', 'plan') and said and said[-1] is not None: said.append(None)
            if outer: outer(u)
        self.on_update = collect
        def turn(content, sent=None) -> dict:
            self._turn = True
            self.verify_model()
            r = self.request('session/prompt', {'sessionId': self.session_id, 'prompt': content}, sent=sent) or {}
            self.last_turn = aiusage.acp_response(self.last_turn, r)
            while self.joins:               # ...the words that joined it (steer) are this turn's: answered when it ends, read to their end
                with self._idlock:
                    if not self._joined: self._turn = False; break
                    mine, q = self._joined.pop(0)
                try: q.get(timeout=self.timeout)
                except queue.Empty: pass
                finally: self._waiters.pop(mine, None)
            return r
        try:
            r, known = turn(blocks(text, getattr(self, '_caps', None)), sent), set()
            # A REFUSED STEP IS THE STEP'S ANSWER, NEVER THE TURN'S END (the owner, 2026-12-14: "why do i keep on getting this?? not acceptable.." -
            # an unattended routine's turn ended at "a step that was not run" on a hard rule of Taskuary's, its words never heard): where the only
            # reject its adapter offered cancelled the turn (codex-acp's `cancel`), the same session goes on, once per refusal, from what that
            # refusal said - the gate's own words, as the step's answer the adapter had no field for. His Stop still ends it (no carry)
            # ...FOR AS LONG AS ITS AGENT GOES ON: told a no, one that only asks for that same step again - no step it had not already made, no no it
            # had not already heard - is at its end there, part-way, said so (CutShort). A fact of what it did, never how many it was refused
            while r.get('stopReason') == 'cancelled' and self.cancels == n0 and self.carry and self._alive:
                now = {*self.carry, *(json.dumps(x, sort_keys=True, default=str) for x in steps.values())}
                if now <= known: break
                known |= now; words, self.carry = '\n\n'.join(self.carry), []; steps.clear()
                logger.info(f'acp: the turn its adapter cancelled at a no of ours goes on with that no - {words[:200]}')
                r = turn(blocks(words, getattr(self, '_caps', None)))
        finally:
            self._turn, self.on_update, self.ended = False, outer, self.ended + 1
        if own and r.get('stopReason') != 'cancelled' and (tail or not ''.join(x for x in said if x).strip()): raise ACPAgentError(''.join(tail or own).strip())
        # ...CANCELLED BY NOBODY HERE (no cancel() this turn: never his Stop) is its adapter's own end at our no - stopped part-way at that step
        if r.get('stopReason') == 'cancelled' and self.cancels == n0:
            raise CutShort(ended_early('cancelled', self.refused), self.session_id)
        # ...AND ONE THAT ENDED EARLY - it declined, or met a limit - is no answer, on any road (the loop audit, 2026-12-27: a coding turn cut at its
        # token limit read "agent finished" over half a sentence): the harness's own word, or the provider's where the harness said a plain end
        # (relay.cut - OpenCode answers end_turn at finish_reason length). One that ended with nothing said and nothing called is none either
        stop = r.get('stopReason')
        if self.cancels == n0 and stop != 'cancelled':
            from . import clipool, relay
            if stop == 'end_turn' and relay.cut(self.session_id, t0): stop = 'max_tokens'
            if stop == 'refusal' or stop in clipool.LIMITS or stop and not called[0] and not ''.join(x for x in (*said, *note) if x).strip():
                logger.info(f'acp: the turn ended early: {stop}')
                raise CutShort(ended_early(stop), self.session_id)
        last = ''.join(x for x in said[cut[0]:] if x).strip()
        # ...a turn that ended on a note is answered by it (conversation.spoken), never by the words from before its last call
        from .conversation import heading
        if note and not heading(n := ''.join(note)) and (not said or said[-1] is None): last = n.strip()
        return r.get('stopReason'), last or ''.join(x for x in said if x).strip()

    def cancel(self):
        self.cancels += 1                # ...a call that waited for his press is over with the turn (Later)
        if not (self._alive and self.session_id): return
        try: self._send({'jsonrpc': '2.0', 'method': 'session/cancel', 'params': {'sessionId': self.session_id}})
        except Exception as e: logger.debug(f'acp: could not cancel - {e}')

    def alive(self) -> bool: return self._alive and self.p.poll() is None

    def close(self):
        self._alive = False
        while self.after:
            try: self.after.pop()()
            except Exception as e: logger.warning(f'acp: what its session put in place was not taken away - {e}')
        try:
            if self.p.poll() is not None: return
            # an adapter is node under npx under cmd.exe, and the CLI's commands run under it: all of it ends (spawn.end) - and the process we
            # hold all the same: left running, the agent went on working a task its owner had closed and filed its answer there
            spawn.end(self.p)
            if self.p.poll() is None: self.p.kill()
        except Exception: pass


class Conversation:
    """A connected session kept between turns - clipool's entry for the ACP road, in the shape its claude processes have (one turn at a
    time, an idle clock, the session id), so New chat, the idle reaper and shutdown close it like any other."""
    def __init__(self, client: ACPClient, sig: tuple):
        self.client, self.sig, self.lock, self.turns, self.used = client, sig, threading.Lock(), 0, time.time()
    @property
    def sid(self): return self.client.session_id
    def alive(self) -> bool: return self.client.alive()
    def close(self): self.client.close()


# HIS FILES REACH EVERY BRAIN AS FILES (the walk, 2026-11-21: Codex answered "I can't read the whiteboard photo - please attach it" with the
# path in its prompt and no call made; Claude had read it with its own Read). The words keep their ATTACHED block - the path is what the
# agent acts on - and each file it names also rides as a content block, as far as the agent's promptCapabilities (initialize) allow: a
# picture as an image, any other file as its text read here (attachtext) in an embedded resource, else a resource_link, which every ACP
# agent takes. One road for Claude, Codex and a card's model on the Codex harness
IMAGE_TYPES = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.gif': 'image/gif', '.webp': 'image/webp'}
IMAGE_MAX = 5 * 1024 * 1024              # the largest picture a model's API takes inline
FILE_CHARS = 20_000                      # what one embedded file carries of its text (attachtext.KEEP_CHARS)


def file_block(path, caps: dict) -> dict:
    "One file the prompt names, as the content block the agent can take."
    import base64, mimetypes
    from pathlib import Path
    p = Path(str(path)); pc = (caps or {}).get('promptCapabilities') or {}
    uri, mime = p.resolve().as_uri() if p.is_absolute() else f'file:///{p.as_posix()}', mimetypes.guess_type(p.name)[0] or 'application/octet-stream'
    try: size = p.stat().st_size
    except OSError: size = None
    if pc.get('image') and p.suffix.lower() in IMAGE_TYPES and size is not None and size <= IMAGE_MAX:
        return {'type': 'image', 'mimeType': IMAGE_TYPES[p.suffix.lower()], 'data': base64.b64encode(p.read_bytes()).decode('ascii'), 'uri': uri}
    if pc.get('embeddedContext') and size is not None and p.suffix.lower() not in IMAGE_TYPES:
        from . import attachtext
        e = (attachtext.of_paths([p]) or [{}])[0]
        if e.get('text'):
            return {'type': 'resource', 'resource': {'uri': uri, 'mimeType': 'text/plain', 'text': '\n'.join(attachtext.lines([e], FILE_CHARS, FILE_CHARS))}}
    return {'type': 'resource_link', 'uri': uri, 'name': p.name, 'mimeType': mime, **({'size': size} if size is not None else {})}


def blocks(text, caps: dict = None) -> list:
    "A prompt as ACP content: its words, then each file its own ATTACHED block names (general.prompt_files) as a block the agent takes."
    from pathlib import Path
    from .general import prompt_files
    from .redact import scrub
    out = [{'type': 'text', 'text': scrub(text)}]          # ...the prompt's words as they leave for the agent's provider (redact.py)
    # ...only a line that IS a file on this computer (the Codex walk, 2026-11-21: a seed whose next lines ran on under the block with no blank
    # line between sent "STATUS: in_progress" and each checklist line as links to files)
    for f in dict.fromkeys(x for x in prompt_files(text) if Path(x).is_absolute() and Path(x).is_file()):
        try: out.append(file_block(f, caps or {}))
        except Exception as e: logger.debug(f'acp: {f} rides as its path only - {e}')
    return out


def _text_of(content) -> str:
    if isinstance(content, dict): return str(content.get('text') or '')
    if isinstance(content, list): return ''.join(_text_of(c) for c in content)
    return str(content or '')


