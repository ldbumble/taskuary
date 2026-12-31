"""Interactive terminals: a real pty around a process, its bytes fanned out to sockets.
Spawns python itself (no CLI agent required), so it runs the same on every OS in CI.
"""
import json, os, sys, tempfile, threading, time, unittest
import pytest
from pathlib import Path
from unittest import mock
from fastapi.testclient import TestClient
from taskuary import server, terminal, wrapup
from tests.waiting import until, stays
# these pin the OWNER's seed; a sender nobody has vouched for is a stranger's, which rides in a file (tests/test_origin_seed.py)
_owner = mock.patch('taskuary.origin.of_task', new=lambda *a, **k: ('owner', 'test'))


c = TestClient(server.app)
ECHO = [sys.executable, '-c', "print('hello-from-pty')"]


# ConPTY holds the pipe open for ~8s after the child exits, so "the CLI has finished" is not a
# fast condition on Windows - 8s was right on the line and made every wait here a coin flip.
def _wait(fn, secs=20): return until(fn, secs)


# the sleep is the point: a child that stays alive, silent, for as long as its test looks at it
def _idle(secs): return [sys.executable, '-c', f'import time; time.sleep({secs})']


def _ready(ws):
    "The pane's answer to a resize: the socket has read every frame sent before it."
    return any(ws.receive_json()['type'] == 'ready' for _ in range(20))


class _Clock:
    "terminal's own clock, moved by the test: `with mock.patch.object(terminal, 'time', clock)`, then `clock.now += secs`."
    def __init__(self): self.now = time.time()
    def time(self): return self.now
    def __getattr__(self, name): return getattr(time, name)


# The throwaway profiles these tests write are all kind `coding`, and the coding profile is found by its KIND, first by name
# (agents.coding_role) - so a leftover `Atlas` became the profile every repo picker and later test read. Gone when done.
THROWAWAY = ('Atlas', 'shimseed', 'argvseed', 'atomicseed', 'codex-continuation', 'old-agent', 'backup-agent', 'faketui', 'finder')
def _drop_throwaways():
    for n in THROWAWAY: server.store.delete_agent(n)
def tearDownModule(): _drop_throwaways()


class SeedArgvTests(unittest.TestCase):
    def test_a_named_worker_owns_the_task_it_opens(self):
        server.store.upsert_agent('Atlas', 'coding', 'cli', json.dumps({'cmd': 'claude', 'cwd': os.getcwd()}))
        tid = server.store.create_task({'Title': 'named worker task', 'Kind': 'coding'}, 'owner')
        with mock.patch.object(terminal, 'Term') as T, \
             mock.patch('taskuary.agents._resolve_cmd', return_value=['claude']):
            T.return_value = mock.Mock(sid='atlas1', cwd=os.getcwd())
            try:
                terminal.open_session(server.store, 'Atlas', tid)
                self.assertEqual(server.store.get_task(tid)['Assignee'], 'agent:Atlas')
            finally:
                terminal.SESSIONS.pop('atlas1', None)

    def test_prompt_rides_the_command_line_when_the_cli_takes_one(self):
        """Known CLIs start WITH the ask, without a booting TUI eating simulated input."""
        self.assertEqual(terminal.seed_argv({'cmd': 'C:/x/claude.CMD'}, 'do it'), ['do it'])
        self.assertEqual(terminal.seed_argv({'cmd': 'codex'}, 'do it'), ['do it'])
        self.assertEqual(terminal.seed_argv({'cmd': 'gemini'}, 'do it'), ['-i', 'do it'])
        self.assertEqual(terminal.seed_argv({'cmd': 'copilot'}, 'do it'), ['--interactive', 'do it'])
        self.assertEqual(terminal.seed_argv({'cmd': 'C:/x/devin.exe'}, 'do it'), ['--', 'do it'])
        self.assertIsNone(terminal.seed_argv({'cmd': 'mystery-tui'}, 'do it'))

    def test_a_cmd_shim_never_gets_the_seed_on_its_command_line(self):
        """cmd.exe parses & | and stray quotes as its OWN syntax: through an npm .CMD shim the
        seed's `subject "T&E System"` was cut AT THE AMPERSAND and half a prompt arrived as if
        whole. Shims take the verified typed road; only direct executables embed."""
        server.store.upsert_agent('shimseed', 'coding', 'cli', json.dumps({'cmd': 'claude', 'cwd': os.getcwd()}))
        seed = 'TASK TQ-0001 - subject "T&E System": fix & report'
        with mock.patch.object(terminal, 'Term') as T, \
             mock.patch('taskuary.agents._resolve_cmd',
                        return_value=['cmd', '/c', r'C:\npm\claude.CMD']):
            T.return_value = mock.Mock(sid='sh1', cwd=os.getcwd(), info=lambda: {})
            try:
                terminal.open_session(server.store, 'shimseed', seed_fn=lambda cwd: seed)
                self.assertNotIn(seed, T.call_args.args[0])              # never through cmd.exe
                T.return_value.seed.assert_called_once_with(seed)        # typed instead, whole
            finally:
                terminal.SESSIONS.pop('sh1', None)

    def test_open_session_embeds_the_seed_or_falls_back_to_typing(self):
        for cmd, embedded in (('claude', True), ('copilot', True), ('devin', True),
                              ('mystery-tui', False)):
            server.store.upsert_agent('argvseed', 'coding', 'cli', json.dumps({'cmd': cmd, 'cwd': os.getcwd()}))
            with mock.patch.object(terminal, 'Term') as T, \
                 mock.patch('taskuary.agents._resolve_cmd', return_value=[cmd]):
                T.return_value = mock.Mock(sid='e1', cwd=os.getcwd(), info=lambda: {})
                try:
                    terminal.open_session(server.store, 'argvseed', seed_fn=lambda cwd: 'TASK TQ-0001 - go')
                    if embedded:
                        self.assertEqual(T.call_args.args[0][-1], 'TASK TQ-0001 - go')   # starts WITH it
                        T.return_value.seed.assert_not_called()
                        self.assertEqual(T.return_value.seeded, 'TASK TQ-0001 - go')     # harvest drops the echo
                    else:
                        self.assertNotIn('TASK TQ-0001 - go', T.call_args.args[0])
                        T.return_value.seed.assert_called_once_with('TASK TQ-0001 - go')
                finally:
                    terminal.SESSIONS.pop('e1', None)

    def test_devin_and_copilot_launch_with_the_prompt_in_their_own_interactive_form(self):
        cases = {
            'devin': ['devin', '--permission-mode', 'dangerous',
                      '--respect-workspace-trust=false', '--', 'TASK TQ-0001 - go'],
            'copilot': ['copilot', '--allow-all-tools', '--interactive', 'TASK TQ-0001 - go'],
        }
        for cmd, expected in cases.items():
            server.store.upsert_agent('atomicseed', 'coding', 'cli',
                                      json.dumps({'cmd': cmd, 'cwd': os.getcwd()}))
            with mock.patch.object(terminal, 'Term') as T, \
                 mock.patch('taskuary.agents._resolve_cmd', return_value=[cmd]):
                T.return_value = mock.Mock(sid='atomic1', cwd=os.getcwd(), info=lambda: {})
                try:
                    terminal.open_session(server.store, 'atomicseed',
                                          seed_fn=lambda cwd: 'TASK TQ-0001 - go')
                    launched = T.call_args.args[0]
                    # Copilot can also be given Taskuary's new-session id. That flag is
                    # orthogonal to prompt delivery and intentionally precedes --interactive.
                    if cmd == 'copilot':
                        launched = [a for a in launched if not a.startswith('--session-id=')]
                    self.assertEqual(launched, expected)
                    T.return_value.seed.assert_not_called()
                    self.assertTrue(T.return_value.accepted)
                finally:
                    terminal.SESSIONS.pop('atomic1', None)

    def test_devin_reports_an_accepted_prompt_while_its_first_turn_is_still_hidden(self):
        class Fake:
            argv, alive, accepted = ['devin.exe'], True, True
            seeded = 'TASK TQ-0572 - Test. REPO: ledger. ASK: Say hi for test.'
            raw = 'Devin CLI\nSWE-1.6 Slow\nAsk Devin to build features'
            def scrollback(self): return self.raw
        t = Fake()
        self.assertTrue(terminal.prompt_pending(t))
        # Devin truncates long argv prompts in its UI; seeing their beginning is enough to know
        # the first model turn arrived, and the observation remains latched after it scrolls away.
        t.raw += '\nTASK TQ-0572 - Test. REPO: ledger. ASK: Say hi for test. [prompt truncated here: 840 chars]'
        self.assertFalse(terminal.prompt_pending(t))
        t.raw = 'later screen with no original prompt'
        self.assertFalse(terminal.prompt_pending(t))

    def test_a_pane_being_seeded_is_working_whatever_its_screen_says(self):
        """The seed goes in over several seconds - a toe, its echo, the payload in chunks, Enter - with
        the CLI's prompt box on screen the whole time. That is longer than PHASE_DWELL, so the phase
        read parked, the pile said "the agent stopped on TQ-0631 and is waiting on you", and the watcher took
        it back as "working" a moment later: both lines in one WhatsApp by-the-way (2026-09-18)."""
        class Fake:
            argv, alive, accepted, seeding, seeded = ['claude.cmd'], True, None, True, ''
            def scrollback(self): return '? for shortcuts'
        t = Fake()
        self.assertTrue(terminal.prompt_pending(t))
        self.assertEqual(terminal.stable_phase_of(t), 'working')
        t.seeding, t.accepted = False, True                  # submitted: the screen decides again
        self.assertFalse(terminal.prompt_pending(t))
        t.seeding, t.accepted = False, None                  # gave up (a trust dialog is up): the owner IS needed
        self.assertFalse(terminal.prompt_pending(t))


class InteractiveArgsTests(unittest.TestCase):
    def test_codex_full_auto_translates_to_interactive_auto(self):
        """--full-auto belongs to `codex exec`; the live TUI gets the same INTENT spelled its
        way - workspace-write sandbox, never ask (failures return to the model). NOT on-failure:
        current codex builds dropped that value and died on boot with 'invalid value'."""
        self.assertEqual(terminal.interactive_args(['exec', '--full-auto', '--json']),
                         ['--sandbox', 'workspace-write', '--ask-for-approval', 'never', '--json'])
        # claude keeps its own auto flag; only the pipe flags are stripped
        self.assertEqual(terminal.interactive_args(['-p', '--output-format', 'stream-json',
                                                    '--dangerously-skip-permissions']),
                         ['--dangerously-skip-permissions'])


class SeedEchoTests(unittest.TestCase):
    def test_chips_wraps_and_tails_all_count_as_echo(self):
        """Claude Code folds burst-typed text into '[Pasted text #N]' chips (the words never
        render), the input box wraps mid-phrase, and a long seed scrolls so only its tail stays
        visible - every one of those is a landed prompt, and an empty screen is not."""
        class T:
            cols, rows, seeded = 110, 32, 'TASK TQ-0001 - fix the import. WHAT TO DO: work it.'
            _sees = terminal.Term._sees
            def scrollback(self): return '> [Pasted text #1][Pasted text #2]'
        self.assertTrue(terminal.Term._echoed(T()))
        class Wrapped(T):                                        # a chip broken by the input box's own wrap
            def scrollback(self): return '> [Pasted te' + chr(10) + 'xt #1]'
        self.assertTrue(terminal.Term._echoed(Wrapped()))
        class Empty(T):
            def scrollback(self): return '> '
        self.assertFalse(terminal.Term._echoed(Empty()))         # nothing echoed: still a dialog risk
        self.assertFalse(Empty()._sees('TASK TQ-0001 - fix t')) # the toe check says not-listening too
        class TailOnly(T):                                       # a long seed scrolls the box: only its
            seeded = ('TASK TQ-0002 - a long ask that scrolls the input box entirely out of view. '
                      'WHAT TO DO: work it from this message alone.')
            def scrollback(self):                                # ...tail stays visible - that is enough
                return '> box entirely out of view. WHAT TO DO: work it from this message alone.'
        self.assertTrue(terminal.Term._echoed(TailOnly()))

    def test_seed_types_a_toe_then_the_payload_and_submits(self):
        """The whole seed() loop against a scripted chip-drawing TUI: a 20-char toe proves the
        box is listening, the payload follows, Enter submits - and what lands is ONE complete
        copy of the prompt, never a beheaded or doubled one (the Image-#2 and #4 regressions)."""
        SEED = 'TASK TQ-0001 - fix the import. WHAT TO DO: work it from this message alone.'
        class FakeTerm:
            alive, n, cols, rows, sid, seeded = True, 1, 110, 32, 'probe', ''
            _sees, _echoed = terminal.Term._sees, terminal.Term._echoed
            def __init__(self): self.landed, self.keys, self.screen = '', [], '> '
            def settle(self, budget=None): return True
            def scrollback(self): return self.screen
            def write(self, s):
                if s in ('\r', '\n'):
                    self.keys.append(s)
                    if self.landed: self.screen += ' * Working on it'; self.n += 5   # Enter submits
                    return
                self.landed += s
                self.screen += '[Pasted text #1]'                # chips, never the words
        f = FakeTerm()
        terminal.Term.seed(f, SEED)
        self.assertTrue(_wait(lambda: f.keys), f.landed)
        self.assertEqual(f.landed, SEED)                         # complete, single copy
        self.assertIn('Working on it', f.screen)                 # ...and it actually started

    def test_seed_survives_a_boot_dialog_eating_the_toe(self):
        """A TUI still booting eats the earliest bytes. Only the 20-char toe is ever exposed to
        that: it is retyped once the screen moves, and the payload still lands exactly once and
        whole - the old one-shot write submitted whatever half survived the eating."""
        SEED = 'TASK TQ-0002 - restart the importer. WHAT TO DO: work it from this message alone.'
        class Hungry:
            alive, cols, rows, sid, seeded = True, 110, 32, 'probe2', ''
            _sees, _echoed = terminal.Term._sees, terminal.Term._echoed
            def __init__(self): self.landed, self.keys, self.screen, self.ate = '', [], '> ', False; self._n = 1
            @property
            def n(self):
                if self.ate: self._n += 1     # after the eat every look shows movement: the dialog repainting
                return self._n
            def settle(self, budget=None): return True
            def scrollback(self): return self.screen
            def write(self, s):
                if s in ('\r', '\n'): self.keys.append(s); return
                if not self.ate: self.ate = True; return         # the boot dialog swallows the first bytes
                self.landed += s
                self.screen += s
        h = Hungry()
        terminal.Term.seed(h, SEED)
        self.assertTrue(_wait(lambda: h.keys), h.landed)
        self.assertEqual(h.landed, SEED)                         # eaten toe retyped; payload whole, once


class Reopened:
    """A reopened Codex conversation as the owner's live task met it (2026-12-08): it redraws its whole history - his same words among it,
    typed once before - and a notice it shows as it opens takes the first keys typed at it, then goes. `eats`: its box never shows the line
    past its first words (a pane that will not take it). Taskuary's typing goes in by write(); ^U clears the box; Enter sends what the box holds."""
    alive, cols, rows, sid, seeded, unseen, cwd = True, 110, 32, 'reopened', '', '', '.'
    _sees, _echoed = terminal.Term._sees, terminal.Term._echoed
    def __init__(self, line, eats=False, store=None, task_id=None, resumed='', agent=None, notice=True):
        self.line, self.eats, self.typed, self.keys, self._n, self.taps, self.accepted = line, eats, '', [], 1, [], None
        self.store, self.task_id, self.resumed_from, self.agent, self.cli, self.closed, self.notice, self.sent = store, task_id, resumed, agent, 'codex', False, notice, []
        self.gone_at = 0
        self.history = ''.join(f'› {line if i == 450 else f"an earlier ask, number {i}"}\r\n  answer {i:04d}: the quick brown fox jumps over the lazy dog\r\n'
                               for i in range(900))
    @property
    def n(self):
        if self.gone_at and not self.typed: self._n += 1        # ...repainting as the notice goes, until something is typed in the box
        return self._n
    def settle(self, budget=None): return True
    def tap(self, fn): self.taps.append(fn)
    def close(self): self.closed, self.alive = True, False
    def scrollback(self):
        box = 'What is new in this version - press any key' if self.notice else '› ' + (self.typed[:24] if self.eats else self.typed)
        return f'{self.history}\x1b[?1049h\x1b[H\x1b[2J{box}'
    def write(self, s):
        if self.notice: self.notice, self.gone_at = False, time.time(); return          # ...the notice takes the keys, and goes
        if s in ('\r', '\n'):
            self.keys.append(s)
            if self.typed and not self.eats: self.sent.append(self.typed); self._n += 5; self.typed = ''
            return
        if s == '\x15': self.typed = ''; return
        self.typed += s
        for f in self.taps: f(s if not (self.eats and len(self.typed) > 24) else '')


class ReopenedSeedTests(unittest.TestCase):
    LINE = 'can you check whether new accounts are still being created there now?'

    def test_his_line_typed_into_a_reopened_conversation_that_redraws_its_history_is_taken(self):
        """Read in the box as the screen stands: his same words in 90 KB of redrawn history never read as typed, so the keys a notice took are
        typed again once it goes - and what Enter sends is his whole line, once."""
        r = Reopened(self.LINE)
        terminal.Term.seed(r, self.LINE)
        self.assertTrue(_wait(lambda: r.accepted is not None, 60), r.typed)
        self.assertTrue(r.accepted, 'his line never read as landed, and was given up on')
        self.assertEqual(r.sent, [self.LINE], 'what went in was not his whole line')

    def test_a_reopened_conversation_that_never_takes_his_line_is_opened_fresh_with_it(self):
        "After one retype it is not left at work: what we typed is cleared, and a fresh conversation carries the task on, told his line."
        from taskuary.store import MemoryStore
        s = MemoryStore(); tid = s.create_task({'Title': 'Accounts check', 'Kind': 'coding', 'Status': 'in_progress'}, 'o')
        r, fresh = Reopened(self.LINE, eats=True, store=s, task_id=tid, resumed='conv-1', agent='coding', notice=False), mock.Mock(sid='fresh1')
        r.told = self.LINE
        with mock.patch.object(terminal, 'open_session', return_value=fresh) as opened:
            terminal.Term.seed(r, self.LINE)
            self.assertTrue(_wait(lambda: opened.call_args, 60), r.typed)       # ...`called` reads true a beat before its arguments are there
        self.assertTrue(r.closed); self.assertEqual(r.typed, '', 'what we typed was left in its box')
        self.assertIn(self.LINE, opened.call_args.kwargs['seed_fn']('.'), 'the fresh conversation was not told his line')
        self.assertIn(terminal.AFRESH_LINE.format(cli='Codex'), [c['Body'] for c in s.list_comments(tid, internal=True)])

    def test_a_line_no_pane_takes_ends_its_turn_in_one_line_with_try_again_and_nothing_stays_starting(self):
        "No reopened conversation to start afresh: the turn his line began is over, said in one line, and nothing reads at work."
        from taskuary import conversation, general
        from taskuary.store import MemoryStore
        s = MemoryStore(); tid = s.create_task({'Title': 'Accounts check', 'Kind': 'coding', 'Status': 'in_progress'}, 'o')
        with mock.patch('taskuary.waitroom.deliver', return_value={'delivered': 1, 'state': 'restarted', 'left': 0}):    # ...handed to the pane
            general.take_line(s, tid, self.LINE, line_id='l-typed')
        self.addCleanup(general.answered, tid, every=True)
        self.assertIn('starting', [x.get('state') for x in conversation.items(s, tid)['items'] if x['kind'] == 'turn'])
        r = Reopened(self.LINE, eats=True, store=s, task_id=tid, notice=False)
        terminal.Term.seed(r, self.LINE)
        why = terminal.UNSEEDED['incomplete'].format(cli='Codex')
        self.assertTrue(_wait(lambda: any(why in str(c['Body']) for c in s.list_comments(tid, internal=True)), 60), r.typed)
        self.assertEqual(r.typed, ''); self.assertFalse(general.working(s, tid))
        turns = [x for x in conversation.items(s, tid)['items'] if x['kind'] == 'turn']
        self.assertFalse([x for x in turns if x.get('state') in ('starting', 'working')], turns)
        self.assertEqual((turns[-1]['state'], why in str(turns[-1].get('fail') or '')), ('failed', True), turns[-1])

    def test_a_line_the_pane_keeps_for_its_next_stop_waits_by_the_box_with_no_turn_under_it(self):
        "His second line on the live task: a pane that read at rest kept it - drawn heard, a turn 'starting' under it that nothing ran, for good."
        from taskuary import conversation, general
        from taskuary.store import MemoryStore
        s = MemoryStore(); tid = s.create_task({'Title': 'Accounts check', 'Kind': 'coding', 'Status': 'in_progress'}, 'o')
        with mock.patch('taskuary.waitroom.deliver', return_value={'delivered': 0, 'state': 'owner_typing', 'left': 1}):
            general.take_line(s, tid, self.LINE, line_id='l-kept')
        got = conversation.items(s, tid)
        self.assertFalse([x for x in got['items'] if x['kind'] == 'turn' and x.get('state') in ('starting', 'working')], got['items'])
        self.assertFalse(got['working']); self.assertEqual([w['line'] for w in general.waiting_lines(s, tid)], ['l-kept'], 'his line is no longer kept for the agent')
        general.answered(tid, every=True)


class TerminalTests(unittest.TestCase):
    def test_shutdown_closes_every_session_without_starting_general_closeout_work(self):
        coding = mock.Mock(mode='terminal')
        assistant = mock.Mock(mode='assistant')
        with mock.patch.dict(terminal.SESSIONS, {'code': coding, 'chat': assistant}, clear=True):
            self.assertEqual(terminal.shutdown_sessions(), 2)
            self.assertEqual(terminal.SESSIONS, {})
        coding.close.assert_called_once_with()
        assistant.close.assert_called_once_with(learn=False)

    def test_shutdown_synchronously_releases_the_tasks_its_sessions_owned(self):
        tid = server.store.create_task({'Title': 'survives app close', 'Kind': 'coding',
                                        'Status': 'in_progress'}, 'owner')
        session = mock.Mock(mode='terminal', store=server.store, task_id=tid)
        with mock.patch.dict(terminal.SESSIONS, {'code': session}, clear=True):
            terminal.shutdown_sessions()
        self.assertEqual(server.store.get_task(tid)['Status'], 'open')
        session.close.assert_called_once_with()

    def test_restart_repairs_in_progress_tasks_and_running_rows_without_a_process(self):
        # recover_after_restart repairs EVERY orphan on the store it is handed, and this one is the
        # shared application store - so whatever the rest of the suite left in_progress is released
        # too, and counting them is correct behaviour, not a leak. Asserting a flat 1 made this test
        # a bet on file ordering: it passed alone and failed in the full run. Count the orphans that
        # are already there and assert OUR task is the one more (release_task only declines a task
        # that is not in_progress, so every row this finds does release).
        already = len(server.store.list_tasks(status='in_progress'))
        tid = server.store.create_task({'Title': 'left behind by old process', 'Kind': 'coding',
                                        'Status': 'in_progress'}, 'owner')
        rid = server.store.start_run(tid, 'coding', 'prompt', 'owner')
        self.assertEqual(terminal.recover_after_restart(server.store), already + 1)
        self.assertEqual(server.store.get_task(tid)['Status'], 'open')
        self.assertEqual(server.store.get_run(rid)['Status'], 'stopped')

    def test_pty_streams_into_scrollback_and_dies(self):
        t = terminal.Term(ECHO, os.getcwd(), 'test')
        terminal.SESSIONS[t.sid] = t
        try:
            self.assertTrue(_wait(lambda: 'hello-from-pty' in t.scrollback()), t.scrollback()[:200])
            self.assertTrue(_wait(lambda: not t.alive))
            self.assertIn(t.sid, [x['sid'] for x in terminal.listing()])   # kept until nobody is watching
        finally:
            terminal.close(t.sid)
        self.assertNotIn(t.sid, [x['sid'] for x in terminal.listing()])

    def test_repaint_after_resize_does_not_reset_idle(self):
        """The reattach wiggle forces a full repaint - output that says NOTHING about the agent.
        Counting it reset idle(), so a session parked at its prompt flipped back to 'Agent
        working' on every tab switch and the board flapped between lanes."""
        t = terminal.Term(_idle(6), os.getcwd(), 'test')
        terminal.SESSIONS[t.sid] = t
        try:
            # ...the console's own first paint arrives on the reader thread a beat after the spawn - a slow runner read it AFTER the line
            # below and counted it as the agent's (CI, 2026-12-01: 0.0 not greater than 90); wait until the pane is quiet first
            end, seen = time.time() + 5, None
            while time.time() < end and seen != t.last: seen = t.last; time.sleep(0.5)   # the sleep is the point: quiet is a stamp that did not move across it
            t.last = time.time() - 100                    # long parked at its prompt
            t.resize(32, 109)                             # the reattach wiggle
            t._saw_output()                               # ...and the repaint it triggers
            self.assertGreater(t.idle(), 90)              # still parked: waiting on you
            t.calm_until = 0
            t._saw_output()                               # real output later
            self.assertLess(t.idle(), 5)                  # genuinely active again
        finally:
            terminal.close(t.sid)

    def test_same_size_reattach_hydrates_without_repainting_the_tui(self):
        """The rendered replay already restores a same-size xterm. Resizing the CHILD anyway
        made Codex redraw its whole conversation on every task switch, visibly from the top."""
        t = terminal.Term(_idle(8), os.getcwd(), 'test')
        terminal.SESSIONS[t.sid] = t
        try:
            with mock.patch.object(t, 'resize') as resize:
                with c.websocket_connect(f'/api/terminals/{t.sid}/ws') as ws:
                    ws.send_json({'type': 'resize', 'rows': t.rows, 'cols': t.cols})
                    frames = []
                    for _ in range(10):
                        frames.append(ws.receive_json())
                        if frames[-1]['type'] == 'ready': break
                    self.assertIn('ready', [f['type'] for f in frames])
                    ws.send_json({'type': 'resize', 'rows': t.rows, 'cols': t.cols})
                    self.assertTrue(_ready(ws))                  # ...answered: the second resize was processed
            resize.assert_not_called()
        finally:
            terminal.close(t.sid)

    def test_fast_keystrokes_are_coalesced_while_conpty_is_busy(self):
        """A synchronous pywinpty write can stall while Codex repaints. The socket must keep
        receiving so the rest of a quickly typed sentence crosses in one later PTY write, rather
        than paying that stall once per character."""
        t = terminal.Term(_idle(8), os.getcwd(), 'test')
        terminal.SESSIONS[t.sid] = t
        calls, first_started, release = [], threading.Event(), threading.Event()
        def slow_write(data):
            calls.append(data)
            if len(calls) == 1:
                first_started.set(); release.wait(2)
        try:
            with mock.patch.object(t, 'write', side_effect=slow_write):
                with c.websocket_connect(f'/api/terminals/{t.sid}/ws') as ws:
                    ws.send_json({'type': 'in', 'data': 'a'})
                    self.assertTrue(first_started.wait(1))
                    for ch in 'bcdef': ws.send_json({'type': 'in', 'data': ch})
                    ws.send_json({'type': 'resize', 'rows': t.rows, 'cols': t.cols})
                    self.assertTrue(_ready(ws))            # the socket drained while the first PTY call waits
                    release.set()
                    self.assertTrue(_wait(lambda: ''.join(calls) == 'abcdef'))
            self.assertEqual(calls, ['a', 'bcdef'])
        finally:
            release.set(); terminal.close(t.sid)

    def test_ready_follows_the_resize_repaint_on_the_wire(self):
        """resize() only requests a Codex redraw. The curtain barrier belongs after the PTY
        output caused by that request, or the owner sees the redraw flash line by line."""
        t = terminal.Term(_idle(8), os.getcwd(), 'test')
        terminal.SESSIONS[t.sid] = t
        sizes = []
        try:
            def repaint(rows, cols):
                sizes.append((rows, cols))
                # the redraw answers THE resize the client sent - found by its size, not by its
                # position in the list: whether the handshake resizes first depends on the pty
                # backend, and on the Windows runner it did not, so "the second call" never came
                if (rows, cols) == (30, 100) and sizes.count((30, 100)) == 1:
                    t._append('\x1b[Hlive codex screen')
                    t._emit('\x1b[Hlive codex screen')
            with mock.patch.object(t, 'resize', side_effect=repaint):
                with c.websocket_connect(f'/api/terminals/{t.sid}/ws') as ws:
                    ws.send_json({'type': 'resize', 'rows': 30, 'cols': 100})
                    frames = []
                    for _ in range(20):
                        frames.append(ws.receive_json())
                        if frames[-1]['type'] == 'ready': break
            kinds = [m['type'] for m in frames]
            self.assertIn('ready', kinds)
            live_at = next(i for i, m in enumerate(frames) if 'live codex screen' in m.get('data', ''))
            self.assertLess(live_at, kinds.index('ready'))
        finally:
            terminal.close(t.sid)

    def test_a_reopened_pane_puts_the_cursor_back_on_the_input_line(self):
        """Switching back to a session left the cursor under the "bypass permissions" footer - the seed's last line -
        until the owner typed and the CLI repainted (2026-09-25). The seed ends with the moves back to where the
        CLI's own cursor is: up from the last line, then to its column."""
        from types import SimpleNamespace
        screen = 'the answer\r\n> dont understand\r\nbypass permissions on\x1b[2;18H'     # the CLI parks on its input line
        t = SimpleNamespace(scrollback=lambda: screen, cols=80, rows=6)
        seed = terminal.replay_text(t)
        self.assertTrue(seed.endswith('bypass permissions on\x1b[1A\x1b[18G'), repr(seed[-40:]))
        self.assertEqual(terminal.cursor_back(2, 2, 0), '\x1b[1G')                     # already on the last line
        self.assertEqual(terminal.cursor_back(2, 4, 3), '\r\n\r\n\x1b[4G')             # a blank row below the seed
        self.assertEqual(terminal.cursor_back(2, None, None), '')                        # unknown: leave it

    def test_replay_never_asks_the_terminal_questions(self):
        """The scrollback replay carried the TUI's own terminal queries (ESC[c, ESC[6n...), and
        xterm answered each one AGAIN on every reattach - '[?1;2c' typed into codex's input box.
        The replay is scrubbed; content and colors survive; the live stream is untouched."""
        raw = ('boot \x1b[32mgreen\x1b[0m text \x1b[c mid \x1b[6n more \x1b[>c '
               '\x1b]11;?\x07 tail \x1b[?2004$p end')
        scrubbed = terminal.scrub_queries(raw)
        for q in ('\x1b[c', '\x1b[6n', '\x1b[>c', '\x1b]11;?\x07', '\x1b[?2004$p'):
            self.assertNotIn(q, scrubbed)
        self.assertIn('\x1b[32mgreen\x1b[0m', scrubbed)          # ordinary paint survives
        self.assertIn('boot', scrubbed); self.assertIn('end', scrubbed)
        t = terminal.Term(_idle(4), os.getcwd(), 'test')
        terminal.SESSIONS[t.sid] = t
        try:
            t._append('hello \x1b[6n world')
            with c.websocket_connect(f'/api/terminals/{t.sid}/ws') as ws:
                # the first OUTPUT frame: `geom` (which pane drives the PTY size) precedes it
                first = next(m for m in (ws.receive_json() for _ in range(8)) if m['type'] == 'out')
            self.assertEqual(first['type'], 'out')
            self.assertNotIn('\x1b[6n', first['data'])           # the replay asks nothing
            self.assertIn('hello', first['data'])
        finally:
            terminal.close(t.sid)

    def test_a_session_opens_at_the_size_the_owners_pane_last_showed(self):
        """A pty grown after it has output is the whole corruption (the pane and ConPTY then
        disagree about where the cursor is), so the cure is to not grow it: a session opens at
        the geometry the owner's pane actually renders at."""
        server.store.set_setting('pane_geometry', '', 'test')
        terminal.remember_geometry(server.store, 60, 191)
        self.assertEqual(terminal.opening_geometry(server.store), (60, 191))

    def test_a_small_wall_cell_never_shrinks_what_the_next_session_opens_at(self):
        """A 3x Wall cell is a quarter of a screen. Opening the next session that small would
        make the task page grow it - the very thing this avoids - and shrinking is safe anyway."""
        server.store.set_setting('pane_geometry', '', 'test')
        terminal.remember_geometry(server.store, 60, 191)
        terminal.remember_geometry(server.store, 26, 80)
        self.assertEqual(terminal.opening_geometry(server.store), (60, 191))

    def test_a_session_opens_big_enough_for_every_pane_that_will_show_it(self):
        """The Wall's 2x2 cell is TALLER than the task page and half as wide. Remembering
        whichever came last would leave the other one growing the pty - so each dimension
        keeps the biggest pane seen, and every pane that follows only ever shrinks it."""
        server.store.set_setting('pane_geometry', '', 'test')
        terminal.remember_geometry(server.store, 60, 191)      # the task page
        terminal.remember_geometry(server.store, 68, 125)      # a Wall cell, two across
        self.assertEqual(terminal.opening_geometry(server.store), (68, 191))

    def test_geom_frame_says_which_pty_backend_draws(self):
        """ConPTY keeps a grown viewport top-anchored (cursor on its old row, blank rows below);
        xterm's default pulls scrollback in and moves the cursor down. The pane needs to know
        which one it is watching before it fits, or the CLI's next cursor move lands mid-pane."""
        t = terminal.Term(_idle(4), os.getcwd(), 'test')
        terminal.SESSIONS[t.sid] = t
        try:
            with c.websocket_connect(f'/api/terminals/{t.sid}/ws') as ws:
                geom = next(m for m in (ws.receive_json() for _ in range(8)) if m['type'] == 'geom')
            self.assertEqual(geom['conpty'], os.name == 'nt')
            # ConPTY reflows on a width change only from build 21376; xterm mirrors that from the build
            self.assertEqual(geom['build'], sys.getwindowsversion().build if os.name == 'nt' else None)
        finally:
            terminal.close(t.sid)

    def test_exit_during_attach_cannot_overtake_the_final_output(self):
        t = object.__new__(terminal.Term)
        t._stream()
        t.rows, t.cols, t.argv, t.ended = 32, 110, ECHO, None
        t.quiet_for = lambda *_: None
        def finishing():
            # The pty thread has scheduled both callbacks, but the socket loop
            # cannot run them until the handler yields.
            t._emit('last line')
            t.ended = time.time()
            t._emit(None)
            return ''
        t.scrollback = finishing
        with mock.patch.object(terminal, 'get', return_value=t):
            with c.websocket_connect('/api/terminals/attach-race/ws') as ws:
                self.assertEqual(ws.receive_json()['type'], 'geom')
                self.assertEqual(ws.receive_json().get('data'), 'last line')
                self.assertEqual(ws.receive_json()['type'], 'exit')

    def test_websocket_carries_output_and_exit(self):
        t = terminal.Term(ECHO, os.getcwd(), 'test')
        terminal.SESSIONS[t.sid] = t
        try:
            with c.websocket_connect(f'/api/terminals/{t.sid}/ws') as ws:
                got, exited = '', False
                for _ in range(40):
                    m = ws.receive_json()
                    if m['type'] == 'out': got += m['data']
                    if m['type'] == 'exit': exited = True; break
                    if 'hello-from-pty' in got and exited: break
                self.assertIn('hello-from-pty', got)
        finally:
            terminal.close(t.sid)

    def test_a_pane_that_opens_on_a_session_already_ended_hears_its_end(self):
        """macOS, release 0.4.3.2: the shard hung 35 minutes in the test above. Starting a child had grown slower (spawn.listed), the CLI
        printed and exited before the socket subscribed, and the exit marker went to no one - the pane waited for an end already past."""
        t = terminal.Term(ECHO, os.getcwd(), 'test')
        terminal.SESSIONS[t.sid] = t
        try:
            self.assertTrue(until(lambda: t.ended, 15), 'the child never ended')
            got = []
            with c.websocket_connect(f'/api/terminals/{t.sid}/ws') as ws:
                def read():
                    while not got or got[-1]['type'] != 'exit': got.append(ws.receive_json())
                th = threading.Thread(target=read, daemon=True); th.start(); th.join(10)
                self.assertEqual(got[-1:] and got[-1]['type'], 'exit', 'a pane opened on an ended session never heard its end')
                self.assertIn('hello-from-pty', ''.join(m.get('data', '') for m in got if m['type'] == 'out'))
        finally:
            terminal.close(t.sid)

    def test_api_validates_before_spawning_anything(self):
        # ...nothing spawned is nothing ADDED: the table is process-wide, and a parked session an earlier test's thread registered stood
        # in it on CI (Windows and macOS, 2026-12-04) - it was there before these refusals, and is no session they started
        had = {x['sid'] for x in c.get('/api/terminals').json()['data']}
        self.assertEqual(c.post('/api/terminals', json={'agent': 'ghost-cli'}).status_code, 422)
        self.assertEqual(c.post('/api/terminals', json={'cwd': os.path.join(os.getcwd(), 'no-such-dir')}).status_code, 422)
        self.assertEqual(c.delete('/api/terminals/nope').status_code, 404)
        self.assertEqual([x for x in c.get('/api/terminals').json()['data'] if x['sid'] not in had], [])

    def test_screen_preview_renders_without_resizing_or_typing(self):
        """The Timeline may watch the real screen, but it must not alter the PTY that owns it."""
        fake = mock.Mock(sid='preview1', alive=True, rows=40, cols=120)
        fake.scrollback.return_value = 'raw terminal bytes'
        with mock.patch.object(terminal, 'get', return_value=fake), \
             mock.patch.object(terminal, 'render', return_value='old\nline one\nline two\nline three'):
            r = c.get('/api/terminals/preview1/screen?lines=2')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['lines'], ['line two', 'line three'])
        fake.resize.assert_not_called()
        fake.write.assert_not_called()

    def test_starting_a_session_reopens_a_done_task(self):
        tid = c.post('/api/tasks', json={'Title': 'finished but needs another pass', 'Kind': 'coding'}).json()['taskId']
        server.store.update_task(tid, {'Status': 'done'}, 'test')
        class Fake:
            cwd, sid, label = os.getcwd(), 'reopened-session', 'coding'
            def info(self): return {'sid': self.sid, 'cwd': self.cwd, 'alive': True}
        # Exercise the exact door used by TasksView's Start session button, not dispatch's
        # start_on_task wrapper; both must promote a closed task independently.
        with mock.patch.object(server.hub_term, 'open_session', return_value=Fake()):
            self.assertEqual(c.post('/api/terminals', json={'agent': 'coding', 'task_id': tid}).status_code, 200)
        self.assertEqual(server.store.get_task(tid)['Status'], 'in_progress')

    def test_continue_reopens_the_same_coding_checkout_with_the_saved_result(self):
        tid = c.post('/api/tasks', json={'Title': 'investigate then implement', 'Kind': 'coding'}).json()['taskId']
        server.store.upsert_agent('codex-continuation', 'coding', 'cli', '{"cmd": "codex"}')
        server.store.add_transcript(tid, 'old-session', 'the old terminal', 'codex-continuation', os.getcwd())
        server.store.add_comment(tid, 'codex-continuation', 'agent',
                                 'AGENT REPORT\nSummary: found the missing mapper\nActions: documented the approach')
        server.store.update_task(tid, {'Status': 'waiting'}, 'test')
        opened = {'sid': 'continued-session', 'alive': True, 'agent': 'codex-continuation'}
        with mock.patch.object(terminal, 'start_on_task', return_value=opened) as start:
            out = server.continue_task(tid, server.CodeBody(instruction='implement the mapper and tests'))   # continue-work's fresh road
        self.assertEqual((out['agent'], out['fromSession'], out['session']['sid']),
                         ('codex-continuation', 'old-session', 'continued-session'))
        self.assertEqual(start.call_args.args[:5],
                         (server.store, tid, 'codex-continuation', None, 'implement the mapper and tests'))
        self.assertEqual(start.call_args.kwargs['cwd'], os.getcwd())
        seed = terminal.seed_text(server.store, tid, 'implement the mapper and tests')
        self.assertIn('PREVIOUS SESSION RESULT', seed)
        self.assertIn('found the missing mapper', seed)
        self.assertIn('implement the mapper and tests', seed)

    def test_continue_can_switch_to_an_explicitly_selected_harness(self):
        tid = c.post('/api/tasks', json={'Title': 'try another brain', 'Kind': 'coding'}).json()['taskId']
        server.store.upsert_agent('old-agent', 'coding', 'cli', '{"cmd": "old"}')
        server.store.upsert_agent('backup-agent', 'coding', 'cli', '{"cmd": "backup"}')
        server.store.add_transcript(tid, 'old-session', 'rate limited', 'old-agent', os.getcwd())
        opened = {'sid': 'backup-session', 'alive': True, 'agent': 'backup-agent'}
        with mock.patch.object(terminal, 'start_on_task', return_value=opened) as start:
            out = server.continue_task(tid, server.CodeBody(agent='backup-agent', instruction='pick up from the failed run'))
        self.assertEqual(out['agent'], 'backup-agent')
        self.assertEqual(start.call_args.args[2], 'backup-agent')

    def test_start_session_seeds_the_new_prompt(self):
        tid = c.post('/api/tasks', json={'Title': 'repair imports', 'Kind': 'coding'}).json()['taskId']
        captured = {}
        class Fake:
            cwd, sid, label = os.getcwd(), 'prompted-session', 'coding'
            def info(self): return {'sid': self.sid, 'cwd': self.cwd, 'alive': True}
        def opened(*args, **kwargs):
            captured['seed'] = kwargs['seed_fn'](os.getcwd())
            return Fake()
        with mock.patch.object(server.hub_term, 'open_session', side_effect=opened):
            r = c.post('/api/terminals', json={'agent': 'coding', 'task_id': tid, 'seed': True,
                                                'instruction': 'Only repair the CSV retry path.'})
        self.assertEqual(r.status_code, 200)
        self.assertIn('Only repair the CSV retry path.', captured['seed'])

    def test_stop_agent_leaves_task_status_unchanged(self):
        tid = c.post('/api/tasks', json={'Title': 'keep this task', 'Kind': 'coding'}).json()['taskId']
        server.store.update_task(tid, {'Status': 'waiting'}, 'test')
        live = mock.Mock(sid='only-the-session', alive=True, label='Codex', agent='coding')
        with mock.patch.object(server.hub_term, 'session_for', return_value=live), \
             mock.patch.object(server.hub_term, 'close', return_value=True) as close:
            out = c.post(f'/api/tasks/{tid}/agent/stop').json()
        self.assertEqual(out, {'stopped': True, 'taskStatus': 'waiting'})
        self.assertEqual(server.store.get_task(tid)['Status'], 'waiting')
        close.assert_called_once_with('only-the-session')

    def test_the_x_on_a_pty_turn_stops_it_with_the_cli_s_own_key_and_keeps_the_session(self):
        """The x on the running turn is the one stop (the owner, 2026-11-10: "we should have x button for agent to stop in middle of the
        work"); over a pty it answered stopped=False and did nothing. Esc stops the CLI's turn; the session stays for the next line."""
        tid = c.post('/api/tasks', json={'Title': 'stop mid-turn', 'Kind': 'coding'}).json()['taskId']
        live = mock.Mock(sid='pty-session', alive=True)
        with mock.patch.object(server.hub_term, 'session_for', return_value=live), mock.patch.object(server.hub_term, 'is_acp', return_value=False), \
             mock.patch.object(server.hub_term, 'close') as close:
            out = c.post(f'/api/tasks/{tid}/agent/cancel').json()
        self.assertEqual(out, {'stopped': True})
        live.write.assert_called_once_with('\x1b'); close.assert_not_called()

    def test_continue_does_not_silently_replace_a_removed_profile(self):
        tid = c.post('/api/tasks', json={'Title': 'continue it', 'Kind': 'coding'}).json()['taskId']
        server.store.add_transcript(tid, 'gone-session', 'work', 'removed-agent', os.getcwd())
        with self.assertRaises(server.HTTPException) as r: server.continue_task(tid, server.CodeBody(instruction='make the changes'))
        self.assertEqual(r.exception.status_code, 422)
        self.assertIn('removed-agent', r.exception.detail)

    def test_an_image_pasted_into_a_task_terminal_is_saved_for_its_prompt(self):
        tid = c.post('/api/tasks', json={'Title': 'inspect this screenshot', 'Kind': 'coding'}).json()['taskId']
        t = terminal.Term(_idle(5), os.getcwd(), 'test', tid)
        terminal.SESSIONS[t.sid] = t
        try:
            with tempfile.TemporaryDirectory() as tmp, mock.patch.object(server.config, 'home', return_value=Path(tmp)):
                r = c.post(f'/api/terminals/{t.sid}/image', content=b'not-a-real-png-but-the-browser-sent-it',
                           headers={'Content-Type': 'image/png'})
                self.assertEqual(r.status_code, 200)
                p = Path(r.json()['path'])
                self.assertTrue(p.is_file())
                self.assertEqual(p.read_bytes(), b'not-a-real-png-but-the-browser-sent-it')
                self.assertEqual(c.post(f'/api/terminals/{t.sid}/image', content=b'x',
                                        headers={'Content-Type': 'text/plain'}).status_code, 415)
        finally:
            terminal.close(t.sid)

    def test_an_image_pasted_for_a_coding_task_is_one_its_agent_may_read(self):
        """A screenshot pasted into a pty task's terminal, or into the Tell-the-agent box, reaches the agent as a path it Reads.
        Saved under Taskuary's own attachments/, that Read was refused as Taskuary's data (readgate NEVER) and the agent never
        saw the picture: the path handed back is a file in the task's own folder, as a line's attached file is (outputs.take_in)."""
        from taskuary import readgate
        tid = c.post('/api/tasks', json={'Title': 'look at the broken header', 'Kind': 'coding'}).json()['taskId']
        t = terminal.Term(_idle(5), os.getcwd(), 'test', tid)
        terminal.SESSIONS[t.sid] = t
        try:
            for url in (f'/api/terminals/{t.sid}/image', f'/api/tasks/{tid}/waitroom/image'):
                r = c.post(url, content=b'\x89PNG-header-shot', headers={'Content-Type': 'image/png'})
                self.assertEqual(r.status_code, 200)
                p = r.json()['path']
                self.assertEqual(Path(p).read_bytes(), b'\x89PNG-header-shot')
                self.assertEqual(readgate.judge(server.store, tid, readgate.tool_paths({'file_path': p}, cwd=os.getcwd()), os.getcwd()), ([], ''), url)
        finally:
            terminal.close(t.sid)

    def test_a_file_attached_to_a_coding_start_is_the_tasks_own(self):
        """Start (or Restart) on a coding task with a screenshot names it in the instruction: left under Taskuary's attachments/, the
        session's Read of it was refused as Taskuary's own data. Every road that starts a coding session starts here, so here the file
        becomes the task's (outputs.take_in_text, as a New task's summary does)."""
        from taskuary import config, general, outputs
        from taskuary.store import MemoryStore
        s = MemoryStore()
        tid = s.create_task({'Title': 'Fix the header', 'Kind': 'coding', 'Status': 'open'}, 'owner')
        shot = config.home() / 'attachments' / 'prompt' / '202611' / '20261118-091500-0a1b2c-header.png'
        shot.parent.mkdir(parents=True, exist_ok=True); shot.write_bytes(b'\x89PNG-header')
        got = {}
        with mock.patch.object(terminal, 'for_task', return_value=None), mock.patch('taskuary.agents.developer_mode', return_value=True), \
             mock.patch.object(general, 'on_card', return_value={'brain': 'x'}), \
             mock.patch.object(terminal, '_on_card', side_effect=lambda st, t, card, model, instruction, actor: got.setdefault('i', instruction)):
            terminal.start_on_task(s, tid, 'coding', instruction=f'the header is broken\n\nATTACHED IMAGES (read these files)\n{shot}', actor='owner')
        mine = outputs.folder(tid) / 'header.png'
        self.assertIn(str(mine), got['i']); self.assertNotIn(str(shot), got['i']); self.assertEqual(mine.read_bytes(), b'\x89PNG-header')

    def test_wrapping_up_reads_the_screen_then_closes_everything(self):
        """"Done - wrap it up" asks the agent NOTHING. It takes the transcript that is already on
        screen, ends the session, files the agent's own last words as the report - no model retells them - and leaves the reply
        owed for the agent. Nothing typed at the agent, nothing left running."""
        tid = c.post('/api/tasks', json={'Title': 'lookJobCode 325', 'Kind': 'coding'}).json()['taskId']
        server.store.add_message({'TaskId': tid, 'ExternalId': 'graph:CCC', 'Channel': 'email',
                                  'SourceName': 'me@corp.com', 'FromEmail': 'john@corp.com',
                                  'BodyText': 'all CNA should be restricted', 'Status': 'routed'})
        t = terminal.Term(ECHO, os.getcwd(), 'test')
        t.task_id, t.agent = tid, 'coding'
        terminal.SESSIONS[t.sid] = t
        self.assertTrue(_wait(lambda: 'hello-from-pty' in t.scrollback()))     # something on screen to harvest
        self.assertTrue(_wait(lambda: not t.alive))     # the CLI exited by itself - wrap-up must still work
        typed = []
        t.write = typed.append
        from taskuary import workerstate as ws
        ws.record(server.store, tid, t.sid, 'finished', text='325 was Y/Y: flipped it to N/N, no mailbox now.', source='cli')
        try:
            # the handbook is OFF for this one. It is on by default now and asks the transcript
            # its own question during wrap (wrapup.wrap -> handbook.learn_from_session), which
            # would eat one of the two brains below and leave the reply undrafted. What wrap does
            # with the handbook is tests/test_handbook.py's subject, not this test's.
            with mock.patch('taskuary.handbook.enabled', return_value=False), \
                 mock.patch('taskuary.llm.build_llm', side_effect=AssertionError('no model writes the report')):
                out = c.post(f'/api/terminals/{t.sid}/wrap', json={'task_id': tid}).json()
            self.assertEqual(out['wrap'], 'done')
            self.assertEqual(typed, [])                                        # the agent was never asked
            self.assertNotIn(t.sid, [x['sid'] for x in terminal.listing()])     # session gone
            pend = [r for r in server.store.list_reviews('pending') if r['TaskId'] == tid]
            # the sender is still owed the answer - the agent's to write and its card to raise, never a second voice's (2026-11-10) nor an
            # empty card of Taskuary's own (2026-11-27)
            self.assertEqual(pend, [])
            self.assertEqual(server.store.get_task(tid)['Status'], 'waiting')  # the reply owed is what it waits on
            self.assertNotIn('stay:open', server.store.get_task(tid).get('Tags') or '')   # ...because the owner's mark came off (2026-09-07)
            self.assertIn('flipped it to N/N', out['report'])
            self.assertTrue(any('flipped it to N/N' in cm['Body'] for cm in server.store.list_comments(tid)))
        finally:
            terminal.close(t.sid)

    def test_pausing_keeps_what_it_found_and_hands_it_to_the_next_session(self):
        """Killing a session threw away everything it had worked out. Pausing writes the handover
        note first, leaves the task OPEN (no report, no reply draft), and the next session on that
        task gets the note typed into it so it carries on instead of starting over."""
        tid = c.post('/api/tasks', json={'Title': 'importer is down', 'Kind': 'coding'}).json()['taskId']
        t = terminal.Term(ECHO, os.getcwd(), 'test')
        t.task_id, t.agent = tid, 'coding'
        terminal.SESSIONS[t.sid] = t
        self.assertTrue(_wait(lambda: 'hello-from-pty' in t.scrollback()))
        self.assertTrue(_wait(lambda: not t.alive))     # same for pausing an exited session
        from taskuary import workerstate as ws
        ws.record(server.store, tid, t.sid, 'finished', text='A malformed date kills the batch - next, patch the date parse.', source='cli')
        try:
            with mock.patch('taskuary.llm.build_llm', side_effect=AssertionError('no model writes the note')):
                out = c.post(f'/api/terminals/{t.sid}/pause', json={'task_id': tid}).json()
            self.assertEqual(out['pause'], 'done')
            self.assertIn('malformed date', out['note'])
            self.assertNotIn(t.sid, [x['sid'] for x in terminal.listing()])      # session ended
            self.assertEqual(server.store.get_task(tid)['Status'], 'open')       # paused is not finished
            self.assertEqual([r for r in server.store.list_reviews('pending') if r['TaskId'] == tid], [])
            self.assertTrue(any('HANDOVER NOTE' in cm['Body'] for cm in server.store.list_comments(tid)))
            # ...and the note rides into the next session
            seed = terminal.seed_text(server.store, tid)
            self.assertIn('malformed date', seed)
            self.assertIn('HANDOVER: an earlier session on this task was paused and left this', seed)
        finally:
            terminal.close(t.sid)

    @_owner
    def test_the_prompt_carries_everything_so_the_agent_never_calls_back(self):
        """An agent that goes back to Taskuary for the message spends a minute of tool calls
        re-fetching what it was handed. The prompt carries the mail and the repo, and names where its tools are."""
        tid = c.post('/api/tasks', json={'Title': 'payroll import month is wrong', 'Kind': 'coding'}).json()['taskId']
        server.store.add_message({'TaskId': tid, 'ExternalId': 'graph:PAY1', 'Channel': 'email',
                                  'FromName': 'Dana Reyes', 'FromEmail': 'dreyes@northwind.example',
                                  'Subject': 'Payroll File Imports', 'SentAt': '2026-08-19 15:03',
                                  'BodyText': 'files with adjustments import in the wrong month'})
        seed = terminal.seed_text(server.store, tid, 'use the payroll date', 'northwind/Census', 'C:/src/Census')
        for s in ['Payroll import month is wrong', 'Dana Reyes', 'wrong month', 'use the payroll date',
                  'REPO: northwind/Census', terminal.TOOLS_HELP]:
            self.assertIn(s, seed)
        self.assertNotIn('\\n', seed)                                   # one line - a newline submits

    def test_no_repo_is_guessed_from_the_task_words(self):
        """The task's words are never scored against the SOUL.md map (2026-10-11, "everything should be ai"), and triage names no
        repository either (2026-11-06): with nothing structural on the task, the coding agent picks one (repochoice)."""
        prof = {'cwd_map': {'northwind/Census': 'C:/src/Census', 'northwind/Reports': 'C:/src/Reports'}}
        server.store.save_doc('soul', '## Repository map\n'
                              '- **northwind/Census**: employee portal - PTO, payroll imports, timesheets\n'
                              '- **northwind/Reports**: nightly financial reporting pipeline\n', 'test')
        pto = c.post('/api/tasks', json={'Title': 'PTO import maps the wrong month',
                                         'Summary': 'the payroll timesheet import is off'}).json()['taskId']
        self.assertEqual(terminal.guess_repo(server.store, pto, prof), (None, 'no repository yet - the coding agent picks one'))
        named = c.post('/api/tasks', json={'Title': 'Reports is failing at 2am'}).json()['taskId']
        self.assertIsNone(terminal.guess_repo(server.store, named, prof)[0])
        verdict = c.post('/api/tasks', json={'Title': 'PTO import', 'Tags': 'triage-repo:northwind/Census'}).json()['taskId']
        self.assertIsNone(terminal.guess_repo(server.store, verdict, prof)[0])                        # an old triage pick routes nothing
        tagged = c.post('/api/tasks', json={'Title': 'anything', 'Tags': 'repo:northwind/Reports'}).json()['taskId']
        self.assertEqual(terminal.guess_repo(server.store, tagged, prof), ('northwind/Reports', 'tagged on the task'))
        # nothing to match against, or nothing that matches: the task's own folder, not a wrong repo
        self.assertEqual(terminal.guess_repo(server.store, pto, {}), (None, 'no repository yet - the coding agent picks one'))
        blank = c.post('/api/tasks', json={'Title': 'zzz qqq'}).json()['taskId']
        self.assertIsNone(terminal.guess_repo(server.store, blank, prof)[0])

    @_owner
    def test_start_session_seeds_the_same_full_prompt_as_dispatch(self):
        """"Start session" in the Tasks header used to build its OWN thin prompt - title plus
        summary, no message, no rules - which is precisely why an agent started that way went
        back to the API for the mail. One prompt builder, both doors."""
        server.store.upsert_agent('coding', 'coding', 'cli', '{"cmd": "claude"}')
        tid = c.post('/api/tasks', json={'Title': 'payroll month', 'Kind': 'coding'}).json()['taskId']
        server.store.add_message({'TaskId': tid, 'ExternalId': 'graph:PAY2', 'Channel': 'email',
                                  'FromEmail': 'dreyes@northwind.example', 'Subject': 'Payroll File Imports',
                                  'SentAt': '2026-08-19 15:03', 'BodyText': 'imports in the wrong month'})

        class Fake:
            sid, cwd, label, agent, task_id = 'fake-sid', os.getcwd(), 'coding', 'coding', tid
            seeded = None
            def info(self): return {'sid': self.sid, 'cwd': self.cwd, 'alive': True}
        def fake_open(*a, seed_fn=None, **k):
            Fake.seeded = seed_fn(os.getcwd()) if seed_fn else None    # the prompt now travels as seed_fn
            return Fake()
        from taskuary import selfclose
        with mock.patch.object(terminal, 'open_session', side_effect=fake_open):
            self.assertEqual(c.post('/api/terminals', json={'agent': 'coding', 'task_id': tid, 'seed': True}).status_code, 200)
        for s in ('imports in the wrong month', 'dreyes@northwind.example', selfclose.ONE_SENTENCE): self.assertIn(s, Fake.seeded)
        self.assertNotIn(terminal.TOOLS_HELP, Fake.seeded)          # ...a CLI handed its tools is not told of a command beside them

    def test_the_prompt_is_sent_not_just_typed(self):
        """Killer detail: a long paste and a carriage return in the same breath read as ONE edit
        to a TUI, so the prompt sat there typed but never submitted. Enter goes in on its own."""
        t = terminal.Term(_idle(3), os.getcwd(), 'test')
        terminal.SESSIONS[t.sid] = t
        wrote = []
        # a pty ECHOES what is typed - the seed verifies that before any Enter goes in, so the
        # fake write feeds the buffer the way a real echo would
        def fake_write(x): wrote.append(x); t._append(x)
        try:
            with mock.patch.object(t, 'write', side_effect=fake_write):
                with mock.patch.object(terminal, 'SEED_QUIET', 0), mock.patch.object(terminal, 'SEED_ENTER', .05):
                    t.n = 1                                  # the TUI has printed: it is 'ready'
                    t.seed('do the thing and then do the other thing')
                    self.assertTrue(_wait(lambda: '\r' in wrote))
            self.assertEqual(wrote[0], 'do the thing and the')    # the 20-char toe goes first, alone
            self.assertEqual(''.join(wrote[:wrote.index(chr(13))]),
                             'do the thing and then do the other thing')   # whole prompt, exactly once
            self.assertEqual(wrote[wrote.index(chr(13))], '\r')   # then Enter, on its own
        finally:
            terminal.close(t.sid)

    def test_the_toe_never_ends_on_a_space(self):
        """2026-11-09: "FROM THE OWNER: try now" put "FROM THE OWNER: try " in alone, and its space never reached the CLI: "trynow"."""
        t = terminal.Term(_idle(3), os.getcwd(), 'test')
        terminal.SESSIONS[t.sid] = t
        wrote = []
        def fake_write(x): wrote.append(x); t._append(x)
        try:
            with mock.patch.object(t, 'write', side_effect=fake_write):
                with mock.patch.object(terminal, 'SEED_QUIET', 0), mock.patch.object(terminal, 'SEED_ENTER', .05):
                    t.n = 1
                    t.seed('FROM THE OWNER: try now, please')
                    self.assertTrue(_wait(lambda: '\r' in wrote))
            self.assertEqual(wrote[0], 'FROM THE OWNER: try n')
            self.assertEqual(''.join(wrote[:wrote.index(chr(13))]), 'FROM THE OWNER: try now, please')
        finally:
            terminal.close(t.sid)

    def test_an_unechoed_prompt_is_never_submitted_blind(self):
        """codex boots into "do you trust this directory?" - a dialog that eats typed text and
        treats Enter as its ANSWER. If the text never echoes, no Enter may be pressed: trusting
        a directory is the owner's security decision, not the seeder's."""
        t = terminal.Term(_idle(3), os.getcwd(), 'test')
        terminal.SESSIONS[t.sid] = t
        wrote = []
        try:
            with mock.patch.object(t, 'write', side_effect=wrote.append):   # NO echo: a dialog ate it
                with mock.patch.object(terminal, 'SEED_QUIET', 0), mock.patch.object(terminal, 'SEED_ENTER', .05), \
                     mock.patch.object(terminal, 'SEED_BUDGET', 1.5):
                    t.n = 1
                    t.seed('do the thing and then do the other thing')
                    self.assertTrue(until(lambda: wrote), 'the prompt was typed')
                    stays(lambda: '\r' not in wrote and '\n' not in wrote, 2.5)   # past its budget: no Enter follows what never echoed
            self.assertNotIn('\r', wrote)                     # nothing answered the dialog for them
            self.assertNotIn('\n', wrote)
        finally:
            terminal.close(t.sid)

    def test_the_wrap_up_reads_the_WHOLE_session_not_the_last_48k_of_escape_codes(self):
        """TQ-0013: 27 minutes of real work, and the report said "the content is heavily
        corrupted". The tail was taken off the RAW stream - and in a busy TUI the last 48k chars
        are spinner frames and cursor moves, not words. Render first, then take the tail."""
        work = ('Root-caused and fixed (Census master b4275ce9). ACH rows in bankFeed carry nothing in '
                'Cust. Ref, so the doc-number rules can never fire for an EFT and only amount+date is '
                'left. CFG settled Shady Grove over two deposits, which is why they show uncleared.\r\n')
        spam = ''.join(f'\r\x1b[2K\x1b[36m✻\x1b[0m Levitating… ({i}s · esc to interrupt · {i * 431} tokens)'
                       for i in range(1, 1200))          # what a TUI paints while it thinks
        t = terminal.Term(ECHO, os.getcwd(), 'test')
        terminal.SESSIONS[t.sid] = t
        try:
            t.buf.clear(); t.n = 0
            t._append(work); t._append(spam)
            self.assertGreater(len(t.scrollback()), 48000)        # the old window would see spam only
            self.assertLess(len(t.scrollback()), terminal.SCROLLBACK)
            got = terminal.harvest(t)
            self.assertIn('Root-caused and fixed', got)
            self.assertIn('Shady Grove', got)
            self.assertNotIn('Levitating', got)                   # and the chrome still goes
            self.assertGreater(terminal.letters(got), 160)
            # a session that printed nothing but chrome hands back the rendered text, not silence:
            # noise an AI can discount, emptiness it cannot
            t.buf.clear(); t.n = 0; t._append(spam)
            self.assertTrue(terminal.harvest(t).strip())
        finally:
            terminal.close(t.sid)

    def test_end_to_end_a_real_tui_gets_the_prompt_submitted_and_the_report_is_real(self):
        """The whole lifecycle against a REAL pty running a TUI that only works on a full line:
        seed it, and the work only happens if Enter actually went in. Then the wrap-up has to
        write the report from what the TUI said - not from its spinner."""
        fake = str(Path(__file__).parent / 'fake_tui.py')
        server.store.upsert_agent('faketui', 'coding', 'cli', json.dumps({'cmd': sys.executable, 'args': [fake]}))
        # fake_tui reads stdin in CANONICAL mode: macOS caps a line at 1024 bytes and drops the
        # overflow at the tty layer. Real TUIs are raw-mode (no cap) - so trim what only bloats
        # this test's prompt, and assert it fits, or the failure mode is invisible.
        saved = {n: server.store.get_doc(n) for n in ('agent', 'coding', 'soul', 'learned')}   # AGENT.md rides in the seed too (PW-182)
        for n in saved: server.store.save_doc(n, '', 'test')
        # ...and the wall, the owner's standing notes, the semantic layer, and the CONTEXT FILE
        # line below. Every one of them is real prompt content that grows with whatever other
        # tests left in the shared store, and this test measures the SEED - so it owns every
        # input to it.
        server.store._exec('DELETE FROM boardnote')
        server.store._exec('DELETE FROM lore')          # ...and the hub: another test's entry rides into the seed
        server.store._exec('DELETE FROM metric')
        self.addCleanup(lambda: [server.store.save_doc(n, v or '', 'test') for n, v in saved.items()])
        # the sender is a colleague on the owner's domain: an unvouched one is a stranger's, whose seed is longer and points at a file
        was = server.store.get_setting('owner_email'); server.store.set_setting('owner_email', 'alex@northwind.example', 'test')
        self.addCleanup(lambda: server.store.set_setting('owner_email', was or '', 'test'))
        tid = c.post('/api/tasks', json={'Title': 'payroll adjustments post to the wrong month',
                                         'Kind': 'coding'}).json()['taskId']
        server.store.add_message({'TaskId': tid, 'ExternalId': 'graph:E2E', 'Channel': 'email',
                                  'FromName': 'Dana Reyes', 'FromEmail': 'dreyes@northwind.example',
                                  'Subject': 'Payroll File Imports', 'SentAt': '2026-08-19 15:03',
                                  'BodyText': 'files with adjustments import in the wrong month'})
        # the context file is the last variable input, and the one that bit: it is written only
        # when there IS a sender history or a past task to write about, so this measured 921
        # characters alone and 1111 in a full run, where forty other tests have filled the store
        # and its temp-dir path joins the prompt. Its LENGTH is a property of the machine's temp
        # directory, not of the prompt, so it is not what this budget is about.
        # the browser line rides only on a machine with agent-browser installed, so it is the machine's, not the prompt's, too
        # ...and the fence and tick lines every seed carries (the owner, 2026-11-23: no rule blocks, so they ride on their own): the same
        # words on every seed, and this test is about a whole line reaching the TUI, not about them - nor about AGENTS.md, the owner's own
        # file read at every turn (selfclose.guidance), whose length is his
        # ...nor about his SKILLS by name (skills.brief): his own library - on CI another test's starter skills rode in (1,245, 2026-11-29)
        with mock.patch('taskuary.context.write', return_value=None), mock.patch('taskuary.browserview.hint', return_value=''), \
                mock.patch.object(terminal, 'FENCE_LINE', ''), mock.patch.object(terminal, 'TICK_LINE', ''), \
                mock.patch('taskuary.selfclose.guidance', return_value=''), mock.patch('taskuary.skills.brief', return_value=''):
            seed = terminal.seed_text(server.store, tid)
        # Back to 1000. Switching the handbook on briefly pushed this to 1100 by adding a line
        # about how to write an entry - and a longer seed takes longer to type into a real TUI,
        # which is what turned this end-to-end test red on CI while passing locally. The rule
        # moved to CODING.md instead of the ceiling moving: "belongs in a document" was already
        # the right answer, written in this comment, one line above where it was ignored.
        self.assertLess(len(seed), 1000, seed)
        ses = c.post('/api/terminals', json={'agent': 'faketui', 'task_id': tid, 'seed': True,
                                             'cwd': os.getcwd()}).json()
        t = terminal.get(ses['sid'])
        try:
            # the TUI echoes the ask only when a whole line arrives, so this passing IS the proof
            # that the prompt was submitted and not just typed into the box
            # A loaded macOS runner can spend most of the first 40 seconds proving the canonical
            # PTY accepted the prompt (the failure transcript had already reached "Working…" at
            # the cutoff). The seed path deliberately owns a longer retry window, so this test
            # must allow the work line to arrive instead of racing that recovery machinery.
            self.assertTrue(_wait(lambda: 'run_pto_intacct.py' in terminal.plain(t.scrollback()), 75),
                            terminal.plain(t.scrollback())[-400:])
            self.assertIn('Payroll File Imports', terminal.plain(t.scrollback()))   # the mail rode in
            got = terminal.harvest(t)
            self.assertIn('wrong month', got)
            self.assertIn('run_pto_intacct.py', got)
            self.assertNotIn('Levitating', got)                       # spinner frames stay out
            self.assertNotIn('esc to interrupt', got)
            # the report is the agent's own last words, never a model's retelling of the screen
            with mock.patch('taskuary.llm.build_llm', side_effect=AssertionError('no model writes the report')):
                out = c.post(f'/api/terminals/{t.sid}/wrap', json={'task_id': tid, 'close': True}).json()
            for noise in ('Levitating', 'esc to interrupt', 'taskuary --help'): self.assertNotIn(noise, out['report'])
        finally:
            terminal.close(ses['sid'])


    @_owner
    def test_the_seed_carries_the_message_not_the_contact_block(self):
        """The trailing phone/address lines are a shape and stay out of the prompt; a sign-off is not where the
        sender's words end - a P.S. comes after it - so nothing is cut on its words (2026-10-11)."""
        tid = c.post('/api/tasks', json={'Title': 'reimbursement error', 'Kind': 'coding'}).json()['taskId']
        server.store.add_message({'TaskId': tid, 'ExternalId': 'graph:SIG1', 'Channel': 'email',
                                  'FromName': 'Dana Reyes', 'Subject': 'Reimbursement App',
                                  'BodyText': chr(10).join([
                                      'I am seeing ????? at the end of each transaction.', '',
                                      'Thank you,', '', 'P.S. it started after the October import.', '',
                                      'Phone: 555-0100', 'dana@vendor.example'])})
        seed = terminal.seed_text(server.store, tid)
        self.assertIn('????? at the end of each transaction', seed)
        self.assertIn('started after the October import', seed)
        self.assertNotIn('Phone: 555-0100', seed); self.assertNotIn('dana@vendor.example', seed)

    def test_agents_open_issues_only_when_the_setting_says_so(self):
        """Off (the default): the SOUL.md tool blurb scopes writes to the ask and the seed says nothing of a tracker. On: the seed says
        GitHub is the team's tracker - a fact, not an order (2026-11-23) - and the blurb grants the licence. A push is the gates' to hold."""
        from taskuary import docsync
        TRACKER = "GitHub is this team's issue tracker."
        tid = c.post('/api/tasks', json={'Title': 'issue policy probe', 'Kind': 'coding'}).json()['taskId']
        server.store.set_setting('agent_issues_enabled', '0', 'test')
        self.assertNotIn(TRACKER, terminal.seed_text(server.store, tid))
        off = docsync.role_text(server.store, 'tool')
        server.store.set_setting('agent_issues_enabled', '1', 'test')
        try:
            seed = terminal.seed_text(server.store, tid)
            self.assertIn(TRACKER, seed)
            self.assertNotEqual(docsync.role_text(server.store, 'tool'), off, 'the blurb says which it is')
            # ...and the GitHub CONNECTOR's own config outranks the legacy setting: the decision
            # about GitHub lives on the GitHub card
            server.store.set_connector_config(server.store.get_connector_by_type('github')['ConnectorId'],
                                              {'use_as_tracker': False, 'agents_push': True})
            self.assertNotIn(TRACKER, terminal.seed_text(server.store, tid))
            server.store.set_connector_config(server.store.get_connector_by_type('github')['ConnectorId'], {})
        finally:
            server.store.set_setting('agent_issues_enabled', '0', 'test')

    def test_agent_argv_drops_the_headless_flags(self):
        # -p / --output-format stream-json make the CLI a one-shot pipe; a TUI needs neither
        with mock.patch('taskuary.agents._resolve_cmd', return_value=['claude']):
            self.assertEqual(terminal.agent_argv({'cmd': 'claude', 'args': ['-p', '--output-format', 'stream-json']}), ['claude'])
            self.assertEqual(terminal.agent_argv({'cmd': 'codex', 'interactive_args': ['tui']}), ['claude', 'tui'])

    def test_codex_uses_the_low_repaint_tui_inside_the_browser_terminal(self):
        with mock.patch('taskuary.agents._resolve_cmd', return_value=['C:/npm/codex.exe']):
            argv = terminal.agent_argv({'cmd': 'codex', 'args': ['exec']})
        self.assertIn('--no-alt-screen', argv)
        self.assertIn('tui.animations=false', argv)

    def test_codex_profile_can_explicitly_override_the_tui_defaults(self):
        configured = ['--no-alt-screen', '--config', 'tui.animations=true']
        with mock.patch('taskuary.agents._resolve_cmd', return_value=['C:/npm/codex.exe']):
            argv = terminal.agent_argv({'cmd': 'codex', 'interactive_args': configured})
        self.assertEqual(argv.count('--no-alt-screen'), 1)
        self.assertIn('tui.animations=true', argv)
        self.assertNotIn('tui.animations=false', argv)


class ShimResolutionTests(unittest.TestCase):
    """An npm .CMD shim is four lines of batch around one real program. Reaching THROUGH it
    instead of running it under cmd /c is what decides whether the first prompt can be passed
    as an argument at all - and a prompt passed as argv arrives whole or not at all, where a
    typed one arrives in 160-char bites that a busy TUI input loop drops."""
    B = chr(92)

    def _shim(self, tail):
        import tempfile
        d = tempfile.mkdtemp()
        binp = os.path.join(d, 'node_modules', 'pkg', 'bin')
        os.makedirs(binp)
        for f in ('tool.exe', 'cli.js'):
            open(os.path.join(binp, f), 'w').write('x')
        cmd = os.path.join(d, 'tool.cmd')
        open(cmd, 'w').write('@ECHO off' + chr(10) + 'SET dp0=%~dp0' + chr(10) + tail + chr(10))
        return cmd, os.path.join(binp, 'tool.exe'), os.path.join(binp, 'cli.js')

    def _q(self, name):
        return '"%dp0%' + self.B + 'node_modules' + self.B + 'pkg' + self.B + 'bin' + self.B + name + '"'

    def test_a_shim_wrapping_an_exe_resolves_to_the_exe(self):
        from taskuary.agents import _shim_target
        cmd, exe, _ = self._shim(self._q('tool.exe') + '   %*')
        self.assertEqual(_shim_target(cmd), [exe])

    def test_a_shim_wrapping_node_plus_a_script_resolves_to_both(self):
        from taskuary.agents import _shim_target
        cmd, exe, js = self._shim(self._q('tool.exe') + ' ' + self._q('cli.js') + ' %*')
        self.assertEqual(_shim_target(cmd), [exe, js])

    def test_a_shim_it_cannot_read_falls_back_rather_than_failing(self):
        """cmd /c still works - it just costs the argv prompt. Guessing wrong must not stop a
        session from starting at all."""
        from taskuary.agents import _shim_target
        cmd, _, _ = self._shim('something::unparseable %*')
        self.assertEqual(_shim_target(cmd), [])

    def test_resolving_past_the_shim_is_what_lets_the_prompt_ride_argv(self):
        """open_session strips the argv prompt the moment cmd.exe is in the command - which on
        Windows was ALWAYS, so every prompt was typed, in bites, unverified."""
        blocked = lambda argv: any(str(a).lower().endswith(('.cmd', '.bat')) or
                                   os.path.basename(str(a)).lower() in ('cmd', 'cmd.exe') for a in argv)
        self.assertTrue(blocked(['cmd', '/c', 'C:' + self.B + 'npm' + self.B + 'claude.CMD']))
        self.assertFalse(blocked(['C:' + self.B + 'npm' + self.B + 'bin' + self.B + 'claude.exe']))
        self.assertEqual(terminal.seed_argv({'cmd': 'claude'}, 'the ask'), ['the ask'])


class ReplaySeedTests(unittest.TestCase):
    """What a reopened pane is seeded with. The raw scrollback of a full-screen TUI is a stream of
    ABSOLUTE cursor moves; replayed into a fresh xterm that has none of that history it smears into
    debris, and the live repaint then lands on top of the debris instead of replacing it - the
    screenshot the owner sent on 2026-09-02, and the scrolling that came with it."""

    ESC = chr(27)

    class Fake:
        cols, rows = 80, 12
        def __init__(self, raw): self.raw = raw
        def scrollback(self): return self.raw

    def _seed(self, raw, **kw):
        return terminal.replay_text(self.Fake(raw), **kw)

    def test_the_seed_is_what_the_terminal_would_show_not_the_bytes(self):
        E = self.ESC
        paint = E + '[2J' + E + '[3;5Hhello there' + E + '[1;1Hcodex is working' + E + '[6n'
        # on the ALTERNATE screen the paint is drawn there, over an empty main screen the pane can go back to (2026-10-21)
        alt = self._seed(E + '[?1049h' + paint)
        self.assertEqual(alt, terminal.REPLAY_RESET + E + '[1G' + E + '[?1049h' + E + '[H' + E + '[2J' + 'codex is working' + terminal.CRLF * 2
                         + '    hello there' + terminal.CRLF * 9 + E + '[1;17H')
        out = self._seed(paint)
        self.assertTrue(out.startswith(terminal.REPLAY_RESET))
        body = out[len(terminal.REPLAY_RESET):]
        # the one move it ends with is the cursor going back to where the CLI left it, relative (2026-09-25)
        import re
        body, n = re.subn(r'\x1b\[\d+A\x1b\[\d+G$', '', body)
        self.assertEqual(n, 1)
        self.assertNotIn(E, body)                       # nothing left for xterm to mis-position
        self.assertIn('codex is working', body)
        self.assertIn('hello there', body)              # the absolute move was OBEYED, not deleted
        self.assertIn(terminal.CRLF, body)              # xterm needs CR before LF

    def test_a_cursor_query_cannot_survive_it(self):
        """A replayed query makes xterm answer it AGAIN and the answer lands in the CLI as typed
        junk. A render cannot emit one, which retires that whole class of bug."""
        self.assertNotIn('[6n', self._seed(self.ESC + '[6nhello'))

    def test_an_empty_session_seeds_nothing(self):
        self.assertEqual(self._seed('   ' + chr(10) + '  '), '')
        self.assertEqual(self._seed(''), '')

    def test_the_seed_carries_no_blank_rows_after_the_last_line(self):
        """render() is the pty's whole grid (12 rows here). Seeded as-is into a pane shorter than
        the pty, the blank rows under the text became scrollback: a Wall cell grew a scrollbar
        that dragged nothing and parked the cursor at its very bottom (2026-09-18)."""
        body = self._seed('one' + terminal.CRLF + 'two')[len(terminal.REPLAY_RESET):]   # a bare LF would not return the carriage
        # ...and it ends with the cursor where the CLI left it - after 'two', column 4 (2026-09-25)
        self.assertEqual(body.split(terminal.CRLF), ['one', 'two' + self.ESC + '[4G'])

    def _pane_vs_truth(self, before, after):
        """Rows a pane seeded from `before` then fed the CLI's next paint shows, beside the rows of a terminal that saw it all."""
        import pyte
        def show(*parts):
            sc = pyte.HistoryScreen(self.Fake.cols, self.Fake.rows, history=500, ratio=1.0); st = pyte.Stream(sc)
            for p in parts: st.feed(p)
            return [r.rstrip() for r in sc.display]
        return show(self._seed(before), after), show(before, after)

    def test_the_next_keystroke_lands_on_the_input_line(self):
        """Claude Code paints a keystroke from the top of the screen - ESC[H, then down N rows - so the seed's screen rows
        must sit on the pane's rows one for one. Trimming the blank rows under the footer slid the seed down by two, and
        what the owner typed after clicking away and back landed on the line below the input box (2026-09-30)."""
        E, n = self.ESC, self.Fake.rows
        history = terminal.CRLF.join('earlier line %d' % i for i in range(30)) + terminal.CRLF
        screen = 'the agent answered' + terminal.CRLF * 7 + '> ' + terminal.CRLF + 'bypass permissions on' + terminal.CRLF * 2
        before = history + screen + E + '[%d;3H' % (n - 3)          # parked on the input line, two blank rows below the footer
        after = E + '[H' + chr(13) + E + '[2C' + E + '[%dBx' % (n - 4)
        pane, truth = self._pane_vs_truth(before, after)
        self.assertEqual(truth[n - 4], '> x')
        self.assertEqual(pane, truth)

    def test_a_blank_top_row_is_kept(self):
        """Claude Code and Codex both leave the screen's first row blank. The seed dropped it, every row moved up one, and
        the next keystroke - painted from the top, ESC[H then down - landed a row below the input box (2026-09-30)."""
        E, C = self.ESC, terminal.CRLF
        before = C + 'the agent answered' + C * 4 + '> ' + C + 'bypass permissions on' + E + '[6;3H'
        pane, truth = self._pane_vs_truth(before, E + '[H' + chr(13) + E + '[2C' + E + '[5Bx')
        self.assertEqual(truth[5], '> x')
        self.assertEqual(pane, truth)

    def test_a_screen_with_nothing_above_it_stays_top_anchored(self):
        E = self.ESC
        pane, truth = self._pane_vs_truth('welcome' + terminal.CRLF + '> ' + E + '[2;3H', E + '[H' + E + '[1B' + chr(13) + E + '[2Cx')
        self.assertEqual(truth[1], '> x')
        self.assertEqual(pane, truth)

    def test_the_seed_is_capped_to_the_tail(self):
        raw = chr(10).join('line %d' % n for n in range(1200))
        out = self._seed(raw, lines=50)
        self.assertEqual(out.count(terminal.CRLF), 49)
        self.assertIn('line 1199', out)
        self.assertNotIn('line 900', out)


if __name__ == '__main__':
    unittest.main()


class DurableWrapTests(unittest.TestCase):
    """Wrapping up must not depend on a pty still being around. A CLI that exits on its own is
    reaped after ten minutes, and with it went the only handle the Done/Pause buttons had - so a
    task whose agent had finished could never be closed out at all."""

    def _task(self, title='reaped session task'):
        return c.post('/api/tasks', json={'Title': title, 'Kind': 'coding'}).json()['taskId']

    def test_a_cli_that_exits_releases_its_in_progress_task(self):
        tid = self._task('agent exited without wrapping')
        server.store.update_task(tid, {'Status': 'in_progress'}, 'router')
        t = terminal.Term(ECHO, os.getcwd(), 'coding', tid, 'coding', store=server.store)
        terminal.SESSIONS[t.sid] = t
        try:
            self.assertTrue(_wait(lambda: not t.alive))
            self.assertTrue(_wait(lambda: server.store.get_task(tid)['Status'] == 'open'))
            # the status flips before the handoff comment is written, so wait for both
            self.assertTrue(_wait(lambda: any('task is open again' in (row.get('Body') or '')
                                              for row in server.store.list_comments(tid))))
        finally:
            terminal.SESSIONS.pop(t.sid, None)

    def test_the_transcript_outlives_the_pty_and_the_task_can_still_be_wrapped(self):
        tid = self._task()
        t = terminal.Term(ECHO, os.getcwd(), 'coding', tid, 'coding', store=server.store)
        terminal.SESSIONS[t.sid] = t
        self.assertTrue(_wait(lambda: not t.alive))                     # it exited by itself
        self.assertTrue(_wait(lambda: server.store.last_transcript(tid) is not None))
        self.assertIn('hello-from-pty', server.store.last_transcript(tid)['Text'])
        # now the session is gone entirely, as the reaper would leave it
        terminal.SESSIONS.pop(t.sid, None)
        self.assertIsNone(terminal.session_for(tid))
        text, agent, sid = terminal.transcript_for(server.store, tid)
        self.assertIn('hello-from-pty', text)
        self.assertEqual((agent, sid), ('coding', t.sid))
        # ...and the buttons still have somewhere to point
        self.assertTrue(c.get(f'/api/tasks/{tid}').json()['transcript'])
        out = c.post(f'/api/tasks/{tid}/wrap', json={'close': True})     # no last words: says so - the screen is never the report (TQ-1112 shape)
        self.assertEqual(out.status_code, 200)
        self.assertIn(wrapup.NOTHING_SAID, out.json()['report'])
        self.assertIn('hello-from-pty', server.store.last_transcript(tid)['Text'], 'the transcript itself is kept')

    def test_pause_works_off_a_dead_session_too(self):
        tid = self._task('paused after exit')
        t = terminal.Term(ECHO, os.getcwd(), 'coding', tid, 'coding', store=server.store)
        terminal.SESSIONS[t.sid] = t
        self.assertTrue(_wait(lambda: server.store.last_transcript(tid) is not None))
        terminal.SESSIONS.pop(t.sid, None)
        with mock.patch('taskuary.llm.build_llm', return_value=None):
            out = c.post(f'/api/tasks/{tid}/pause', json={})
        self.assertEqual(out.status_code, 200)
        self.assertIn('hello-from-pty', out.json()['note'])
        # pausing is not finishing: the task stays open and nothing is drafted
        self.assertEqual(c.get(f'/api/tasks/{tid}').json()['task']['Status'], 'open')

    def test_a_task_that_never_had_a_session_says_so_instead_of_500ing(self):
        tid = self._task('no session ever')
        self.assertIsNone(c.get(f'/api/tasks/{tid}').json()['transcript'])
        self.assertEqual(c.post(f'/api/tasks/{tid}/wrap', json={'close': True}).status_code, 422)
        self.assertEqual(c.post('/api/tasks/999999/wrap', json={'close': True}).status_code, 422)

    def test_a_reply_drafted_from_the_mail_is_held_while_the_agent_works_and_comes_back_stale(self):
        """Triage answers a question from the mail alone. Send that same task to a coding agent and
        the draft was still sitting in Review looking ready to send - promising a fix nobody had
        looked at yet. It waits, then comes back as the reply owed - the agent's to write (2026-11-10), its old words marked stale."""
        tid = self._task('held reply task')
        mid = server.store.add_message({'TaskId': tid, 'ExternalId': 'graph:HELD1', 'Channel': 'email',
                                        'FromEmail': 'asker@corp.com', 'SourceName': 'me@corp.com',
                                        'BodyText': 'is the import fixed?', 'Status': 'routed'})
        rid = server.store.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft', 'Status': 'pending',
                                       'DraftText': 'We will look into it.', 'Reason': 'needs a reply'})
        pending = lambda: [r['ReviewId'] for r in c.get('/api/reviews', params={'status': 'pending'}).json()['data']]
        self.assertIn(rid, pending())
        t = terminal.Term(ECHO, os.getcwd(), 'coding', tid, 'coding', store=server.store)
        terminal.SESSIONS[t.sid] = t
        server.store.hold_reviews(tid, 'held while an agent works the task')   # what a look-first outbox task does (outbox.compose)
        self.assertNotIn(rid, pending())                                        # out of the queue
        held = [r['ReviewId'] for r in c.get('/api/reviews', params={'status': 'held'}).json()['data']]
        self.assertIn(rid, held)                                                # but visible, not vanished
        self.assertTrue(_wait(lambda: server.store.last_transcript(tid) is not None))
        terminal.SESSIONS.pop(t.sid, None)
        with mock.patch('taskuary.llm.build_llm', return_value=None):
            out = c.post(f'/api/tasks/{tid}/wrap', json={'close': True}).json()
        self.assertTrue(out['drafting'])
        self.assertIn(rid, pending())                        # the SAME review back in the queue, not a second one
        self.assertIn("the agent's to write", server.store.get_review(rid)['Reason'])
        self.assertEqual(server.store.get_review(rid)['Stale'], 1)       # ...its words from before the work never go as the answer

    def test_a_coding_start_leaves_every_waiting_reply_where_it_stands_as_a_chat_start_does(self):
        """One road for both chats (2026-11-11): a coding start held the arrival draft, so the owner's card left his coding chat for the
        turn's first second. And a reply an EARLIER session drafted waits on too (the owner, 2026-11-11: "reply cards should survive
        untouched") - held at the new session's start, the card he was about to send had no Send."""
        server.store.upsert_agent('Atlas', 'coding', 'cli', json.dumps({'cmd': 'claude', 'cwd': os.getcwd()}))
        tid = self._task('arrival draft stays')
        mid = server.store.add_message({'TaskId': tid, 'ExternalId': 'graph:STAY1', 'Channel': 'email', 'FromEmail': 'erin@northwind.example',
                                        'BodyText': 'is the import fixed?', 'Status': 'routed'})
        arrival = server.store.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft_reply', 'Status': 'pending', 'DraftText': 'Looking now.'})
        earlier = server.store.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft_reply', 'Status': 'pending', 'DraftText': 'Fixed.'})
        server.store._exec('UPDATE review SET DraftBy=? WHERE ReviewId=?', (wrapup.AGENT_DRAFT + 'assistant', earlier)); server.store.set_review_sid(earlier, 's-earlier')
        with mock.patch.object(terminal, 'Term') as T, mock.patch('taskuary.agents._resolve_cmd', return_value=['claude']), mock.patch('taskuary.origin.launch_mode', return_value='full'):
            T.return_value = mock.Mock(sid='stay1', cwd=os.getcwd())
            try: terminal.open_session(server.store, 'Atlas', tid)
            finally: terminal.SESSIONS.pop('stay1', None)
        self.assertEqual((server.store.get_review(arrival)['Status'], server.store.get_review(earlier)['Status']), ('pending', 'pending'))

    def test_a_held_reply_can_be_released_without_waiting(self):
        tid = self._task('released reply task')
        mid = server.store.add_message({'TaskId': tid, 'Channel': 'email', 'ExternalId': 'graph:HELD2',
                                        'FromEmail': 'asker@corp.com', 'BodyText': 'any news?', 'Status': 'routed'})
        rid = server.store.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft', 'Status': 'pending',
                                       'DraftText': 'Looking now.', 'Reason': 'needs a reply'})
        server.store.hold_reviews(tid)
        self.assertEqual(c.post(f'/api/reviews/{rid}/release').status_code, 200)
        self.assertEqual(server.store.get_review(rid)['Status'], 'pending')
        self.assertEqual(c.post(f'/api/reviews/{rid}/release').status_code, 422)   # not held any more


class RepoRoutingTests(unittest.TestCase):
    """A wrong checkout means an agent editing the wrong tree in good faith. The real failure:
    SOUL.md knew about the reimbursement repo, the agent had a path for only ONE repo, and
    "the only repo this agent has a path for" won without the ask ever being read."""

    SOUL = ('## Repository map\n'
            '- **northwind/Census**: Python enterprise integration services, payroll imports, timesheets\n'
            '- **northwind/portal**: a travel and expense reimbursement platform with AI receipt validation\n')

    def setUp(self):
        _drop_throwaways()
        server.store.save_doc('soul', self.SOUL, 'test')
        server.store.upsert_agent('coding', 'coding', 'cli',
                                  json.dumps({'cmd': 'claude', 'cwd': os.getcwd(),
                                              'cwd_map': {'northwind/Census': os.getcwd()}}))

    def _task(self, title, summary=''):
        return c.post('/api/tasks', json={'Title': title, 'Summary': summary, 'Kind': 'coding'}).json()['taskId']

    def test_the_only_configured_repo_is_not_taken_while_the_map_knows_others(self):
        """No guess from the words (2026-10-11) and none from triage (2026-11-06): the one checkout with a path is not quietly
        taken - that is how the reimbursement task opened in the wrong tree. The session opens in the task's folder; the agent picks."""
        prof = json.loads(server.store.get_agent('coding')['Config'])
        tid = self._task('Reimbursement app', 'approving reimbursements shows an error on each transaction')
        self.assertEqual(terminal.guess_repo(server.store, tid, prof), (None, 'no repository yet - the coding agent picks one'))
        from taskuary import repochoice
        with mock.patch.object(terminal, 'Term') as worker, mock.patch.object(terminal, 'agent_argv', return_value=['claude']), \
             mock.patch.object(terminal, 'pretrust'), mock.patch('taskuary.hooks.install_user'):
            worker.return_value = mock.Mock(sid='onlyrepo', cwd='x')
            try: terminal.open_session(server.store, 'coding', tid, None)
            finally: terminal.SESSIONS.pop('onlyrepo', None)
        self.assertTrue(repochoice.is_scratch(tid, worker.call_args[0][1]))
        # the picker still lists every repo, with whether it can be opened - ordering it is not choosing
        ranked = terminal.rank_repos(server.store, tid, prof)
        self.assertEqual({r for r, _s, _h in ranked}, {'northwind/portal', 'northwind/Census'})
        # ...ordered by what each repo IS alike in meaning to the ask (embeddings), never by shared words (2026-10-28)
        from tests import fake_embed
        with fake_embed.meaning({'expenses': ['reimbursement']}):
            self.assertEqual(terminal.rank_repos(server.store, tid, prof)[0][0], 'northwind/portal')

    def test_a_repo_with_no_path_refuses_instead_of_opening_the_wrong_folder(self):
        # find_checkout scans the REAL disk now, so the refusal only fires on a genuine miss -
        # pin that with a search that must come up empty. CI has no claude, so resolution is
        # mocked too: this test is about the repo guard, not the binary.
        with mock.patch.object(terminal, 'find_checkout', return_value=None),              mock.patch('taskuary.agents._resolve_cmd', return_value=[sys.executable]),              self.assertRaises(ValueError) as e:
            terminal.open_session(server.store, 'coding', self._task('x'), 'northwind/portal')
        self.assertIn('no local path for northwind/portal', str(e.exception))
        self.assertIn('search of your code folders', str(e.exception))
        self.assertIn('Pick the repository', str(e.exception))    # the fix is ON the task now
        self.assertIn('wrong tree', str(e.exception))

    def test_a_named_repo_without_any_path_mapping_never_uses_the_default_folder(self):
        server.store.upsert_agent('coding', 'coding', 'cli',
                                  json.dumps({'cmd': 'claude', 'cwd': os.getcwd(), 'cwd_map': {}}))
        with mock.patch.object(terminal, 'find_checkout', return_value=None), \
             mock.patch.object(terminal, 'Term') as worker, \
             self.assertRaisesRegex(ValueError, 'no local path for northwind/portal'):
            terminal.open_session(server.store, 'coding', self._task('Prepare portal fix'), 'northwind/portal')
        worker.assert_not_called()

    def test_the_api_lists_every_repo_with_whether_it_can_be_opened(self):
        tid = self._task('Reimbursement app', 'approving reimbursements errors out')
        out = c.get(f'/api/tasks/{tid}/repos').json()
        self.assertIsNone(out['picked'])                                     # no verdict, no guess: the owner picks
        by = {r['repo']: r for r in out['data']}
        self.assertFalse(by['northwind/portal']['has_path'])
        self.assertTrue(by['northwind/Census']['has_path'])
        self.assertIn('reimbursement', by['northwind/portal']['what'])

    def test_the_new_card_lists_repos_before_any_task_exists(self):
        # the New card picks the checkout BEFORE the task is made: the same rows as the task-bound list, no task needed
        out = c.get('/api/repos').json()['data']
        by = {r['repo']: r for r in out}
        self.assertFalse(by['northwind/portal']['has_path'])
        self.assertTrue(by['northwind/Census']['has_path'])
        self.assertEqual([r['repo'] for r in out], sorted(by, key=str.lower))
        # ...and a task made with that pick carries the tag the session reads, so the checkout is the one chosen
        tid = c.post('/api/tasks', json={'Title': 'x', 'Kind': 'coding', 'Tags': 'repo:northwind/portal,stay:open'}).json()['taskId']
        prof = json.loads(server.store.get_agent('coding')['Config'])
        self.assertEqual(terminal.guess_repo(server.store, tid, prof), ('northwind/portal', 'tagged on the task'))

    def test_pinning_a_repo_overrides_the_guess_and_takes_the_path_with_it(self):
        tid = self._task('Reimbursement app', 'approving reimbursements errors out')
        here = os.getcwd()
        r = c.put(f'/api/tasks/{tid}/repo', json={'repo': 'northwind/portal', 'path': here, 'agent': 'coding'})
        self.assertEqual(r.status_code, 200)
        prof = json.loads(server.store.get_agent('coding')['Config'])
        self.assertEqual(prof['cwd_map']['northwind/portal'], here)          # the path stuck
        self.assertEqual(terminal.guess_repo(server.store, tid, prof), ('northwind/portal', 'tagged on the task'))
        self.assertIn('repo:northwind/portal', server.store.get_task(tid)['Tags'])
        # ...and the prompt now says so, which is the whole point
        self.assertIn('REPO: northwind/portal', terminal.seed_text(server.store, tid, None, 'northwind/portal', here))
        # a bad path is refused rather than silently stored
        self.assertEqual(c.put(f'/api/tasks/{tid}/repo',
                               json={'repo': 'northwind/portal', 'path': os.path.join(here, 'nope')}).status_code, 422)
        # unpinning hands the choice back to the guess
        c.put(f'/api/tasks/{tid}/repo', json={'repo': None})
        self.assertNotIn('repo:', str(server.store.get_task(tid)['Tags'] or ''))


class FindCheckoutTests(unittest.TestCase):
    """"Why can't it find the local repo? It's there?" - it is, in a folder that is not named
    after the repo, which is why matching on the GIT REMOTE is the whole point."""

    def _tree(self):
        import tempfile
        root = Path(tempfile.mkdtemp())
        # the checkout, under a name that does not match the repo
        co = root / 'work' / 'oddname'
        (co / '.git').mkdir(parents=True)
        (co / '.git' / 'config').write_text('[remote "origin"]\n\turl = https://github.com/acme/widget.git\n')
        # a decoy with the right folder name but the wrong remote
        decoy = root / 'work' / 'widget'
        (decoy / '.git').mkdir(parents=True)
        (decoy / '.git' / 'config').write_text('[remote "origin"]\n\turl = https://github.com/other/widget-fork.git\n')
        (root / 'work' / 'node_modules' / 'widget').mkdir(parents=True)   # never descended into
        return root, co

    def test_finds_by_remote_not_by_folder_name(self):
        root, co = self._tree()
        hint = {'cwd': str(root / 'work' / 'somewhere-known')}
        (root / 'work' / 'somewhere-known').mkdir()
        found = terminal.find_checkout('acme/widget', hint)
        self.assertEqual(found, str(co))                       # oddname, because its REMOTE matches
        self.assertIsNone(terminal.find_checkout('acme/nothere', hint, seconds=1.0))

    def test_an_unreadable_git_config_does_not_crash_the_search(self):
        """A folder we cannot read used to 500 the repo picker: Path.is_file() on
        .git/config raises PermissionError, and that used to escape the walk."""
        import tempfile
        root = Path(tempfile.mkdtemp())
        known = root / 'work' / 'known'
        known.mkdir(parents=True)
        locked = root / 'work' / 'secret'
        (locked / '.git').mkdir(parents=True)
        (locked / '.git' / 'config').write_text(
            '[remote "origin"]\n\turl = https://github.com/acme/locked.git\n')
        locked.chmod(0)
        try:
            found = terminal.find_checkout(
                'acme/widget', {'cwd_map': {'acme/other': str(known)}}, budget=200, seconds=2)
            self.assertIsNone(found)
        finally:
            locked.chmod(0o755)

    def test_the_filesystem_root_is_not_a_search_root(self):
        """A checkout at /workspace used to walk from /. Pin that we never iterdir '/'."""
        walked = []
        real = Path.iterdir
        def spy(self):
            walked.append(str(self))
            return real(self)
        with mock.patch.object(Path, 'iterdir', spy):
            terminal.find_checkout('acme/nowhere', {'cwd': '/workspace'}, budget=80, seconds=1)
        self.assertNotIn('/', walked)
        self.assertNotIn('/etc', walked)

    def test_open_session_adopts_the_found_path_and_remembers_it(self):
        root, co = self._tree()
        server.store.upsert_agent('finder', 'coding', 'cli',
                                  json.dumps({'cmd': 'claude', 'cwd': str(root / 'work'),
                                              'cwd_map': {'acme/other': str(root / 'work')}}))
        try:
            with mock.patch.object(terminal, 'Term') as T,              mock.patch('taskuary.agents._resolve_cmd', return_value=[sys.executable]):
                T.return_value = mock.Mock(sid='x', cwd=str(co), info=lambda: {})
                terminal.open_session(server.store, 'finder', None, 'acme/widget')
                self.assertEqual(T.call_args.args[1], str(co))      # the session opens IN the checkout
            prof = json.loads(server.store.get_agent('finder')['Config'])
            self.assertEqual(prof['cwd_map']['acme/widget'], str(co))   # ...and it is remembered
        finally:
            terminal.SESSIONS.pop('x', None)     # the mock must not haunt later live_sessions() calls


class SeedCompletenessTests(unittest.TestCase):
    """What actually reaches the agent. Three separate ways the ask used to arrive short, and
    the worst of them was silent: the prompt says "work it from THIS message alone" while
    handing over a quarter of it."""

    def _task(self, body, title='long ask'):
        from taskuary.store import MemoryStore
        s = MemoryStore()
        s.upsert_agent('coding', 'coding', 'cli', json.dumps({'cmd': 'claude'}))     # the profile a coding task runs under, by its kind
        tid = s.create_task({'Title': title, 'Kind': 'coding'}, 'o')
        s.add_message({'TaskId': tid, 'Channel': 'email', 'ExternalId': 'b1', 'FromName': 'Dana',
                       'FromEmail': 'd@x.example', 'Subject': 'Importer',
                       'SentAt': '2026-08-24 16:00:00', 'BodyText': body})
        return s, tid

    @_owner
    def test_the_seed_carries_his_agents_md_as_he_wrote_it(self):
        """AGENTS.md is every agent's instructions (the owner, 2026-11-23): a coding session's seed reads his edit, and the fence rides beside it."""
        s, tid = self._task('Please fix the export.')
        s.save_doc('agents', 'Work in small steps.\n\nShow a table when it helps.', 'owner')
        seed = terminal.seed_text(s, tid)
        self.assertIn('Work in small steps. Show a table when it helps.', seed); self.assertIn(terminal.FENCE_LINE, seed)
        from taskuary import selfclose
        self.assertNotIn(selfclose.ONE_SENTENCE, seed)

    @_owner
    def test_a_long_message_is_not_quietly_quartered(self):
        body = 'x' * 11000
        s, tid = self._task(body)
        seed = terminal.seed_text(s, tid)
        self.assertIn('x' * 10900, seed)              # 3000 used to be the whole allowance

    @_owner
    def test_when_it_does_cut_it_says_how_much_and_where_the_whole_is(self):
        """The fact, not a how-to: it said "Ask the owner for the rest before assuming anything" - the rest is in a file it can read."""
        import re
        from pathlib import Path
        s, tid = self._task('y' * 39990 + 'THE-END')
        seed = terminal.seed_text(s, tid)
        self.assertIn('cut at', seed); self.assertIn('of 39,997 characters', seed)
        self.assertNotIn('Ask the owner', seed); self.assertNotIn('before assuming', seed)
        whole = re.search(r'whole text in (\S+?)\]', seed).group(1)
        self.assertTrue(Path(whole).read_text(encoding='utf-8-sig').endswith('THE-END'))
        self.assertEqual(len(Path(whole).read_text(encoding='utf-8-sig')), 39997)

    @_owner
    def test_an_address_in_the_material_reaches_the_seed_as_it_came(self):
        """A handover note quoting a correspondent read "[email removed]": the FROM line and the context file had the address, the note not."""
        from taskuary.wrapup import PAUSE_MARKER
        s, tid = self._task('please reply to them')
        s.add_comment(tid, 'agent', 'agent', f'{PAUSE_MARKER} wrote to gail@vendor.example, waiting on her answer')
        seed = terminal.seed_text(s, tid)
        self.assertIn('gail@vendor.example', seed); self.assertNotIn('[email removed]', seed)

    @_owner
    def test_the_whole_prompt_stays_inside_a_command_line(self):
        """It travels as one argv element now; Windows refuses past 32767 without a word."""
        s, tid = self._task('z' * 200000)
        self.assertLessEqual(len(terminal.seed_text(s, tid)), terminal.SEED_CEILING + 500)

    @_owner
    def test_the_rules_survive_the_trim_and_the_ask_is_what_gives(self):
        """An agent that loses "work only in this repository" is more dangerous than one that
        loses the tail of a paragraph."""
        s, tid = self._task('z' * 200000)
        seed = terminal.seed_text(s, tid)
        from taskuary import selfclose
        for must in (terminal.TOOLS_HELP, selfclose.ONE_SENTENCE, terminal.FENCE_LINE):
            self.assertIn(must, seed, must)

    @_owner
    def test_the_seed_names_where_its_tools_are_and_the_command_lists_them(self):
        """Context, tools and one sentence (the owner, 2026-11-23): the seed gives no orders about --reply - it names
        `taskuary --help`, and that help is where each tool says how it is used."""
        import contextlib, io, sys
        from taskuary import cli, selfclose
        s, tid = self._task('Please fix the export.')
        seed = terminal.seed_text(s, tid)
        self.assertIn(terminal.TOOLS_HELP, seed); self.assertIn(selfclose.ONE_SENTENCE, seed)
        for gone in ('WHAT TO DO', 'WHEN FINISHED', 'REPLY:', 'Do NOT push'): self.assertNotIn(gone, seed, gone)
        out = io.StringIO()
        with mock.patch.object(sys, 'argv', ['taskuary', '--help']), contextlib.redirect_stdout(out), self.assertRaises(SystemExit): cli.main()
        for flag in ('--reply', '--waiting-on', '--tick', '--attach'): self.assertIn(flag, out.getvalue(), flag)
        for gone in ('--done', '--no-reply'): self.assertNotIn(gone, out.getvalue() + seed, gone)      # ...no agent ends its task (2026-12-12)

    @_owner
    def test_the_trim_cuts_only_the_message_never_the_rules_or_the_closing_instructions(self):
        """R4: `tail` used to run from FROM to the end of the WHOLE prompt, so a long ask trimmed
        the rules and the closing lines instead of itself - a seed could end mid-word with the rest of
        that sentence gone. The cut must land in the message, and everything after it must survive whole."""
        s, tid = self._task('z' * 200000)
        seed = terminal.seed_text(s, tid)
        self.assertIn('cut at', seed)                                  # it did trim something
        # the closing instructions and the rules survive WHOLE, not clipped mid-sentence
        from taskuary import selfclose
        self.assertIn(terminal.TOOLS_HELP + ' ' + selfclose.ONE_SENTENCE, seed)
        # the cut is IN the message, strictly ahead of the rules it must never reach
        self.assertLess(seed.index('cut at'), seed.index(terminal.FENCE_LINE))

    @_owner
    def test_the_NEWEST_message_is_the_ask(self):
        """Ordering decided this, and a stale stamp format used to put a three-day-old line
        last - so that was the one handed over. See StampTests in test_core."""
        s, tid = self._task('the older one')                    # stored 2026-08-24 16:00 local
        # the NEXT day in UTC, so it is later once converted in every timezone CI might run in
        # - and in the raw Graph shape, two-digit fraction and all, which is the exact string
        # that used to defeat normalization and sort this message to the top instead
        s.add_message({'TaskId': tid, 'Channel': 'teams', 'ExternalId': 'b2', 'FromName': 'Rich',
                       'SentAt': '2026-08-25T21:30:11.94Z', 'BodyText': 'the actual ask'})
        rows = s.list_messages(tid)
        self.assertEqual(rows[-1]['BodyText'], 'the actual ask')   # ordering, not luck
        self.assertIn('the actual ask', terminal.seed_text(s, tid))

    @_owner
    def test_a_short_message_is_passed_through_untouched(self):
        s, tid = self._task('the importer fails on Tuesdays')
        seed = terminal.seed_text(s, tid)
        self.assertIn('the importer fails on Tuesdays', seed)
        self.assertNotIn('cut at', seed)
        from taskuary import selfclose
        self.assertIn(selfclose.ONE_SENTENCE, seed)

    def test_the_ask_is_what_gives_when_the_whole_seed_is_over(self):
        """The existing priority, asserted rather than assumed: raising DOC_CHARS must not change
        WHICH component yields when the command line is full."""
        self.assertGreater(terminal.ASK_CHARS, terminal.DOC_CHARS)
        self.assertLess(terminal.DOC_CHARS, terminal.SEED_CEILING)


# Phase detection is the hottest read in the app: /api/tasks, /api/runs/live and /api/funnel
# each ask every live session whether it is working or parked, and BoardView polls one of them
# every 3 seconds. Deriving that one word by re-emulating a 200k-char scrollback through pyte
# measured 77% of all server CPU on 2026-09-08 (py-spy, one working claude pane), which is what
# made a first Board/Tasks load take seconds. These pin the two properties that fix it.
class PhaseRenderTests(unittest.TestCase):
    def _dead(self):
        """A finished session: its pump has stopped, so scrollback is ours to control."""
        t = terminal.Term(ECHO, os.getcwd(), 'test')
        terminal.SESSIONS[t.sid] = t
        self.addCleanup(terminal.close, t.sid)
        self.assertTrue(_wait(lambda: not t.alive))
        t.buf.clear(); t.n = 0
        return t

    def _paint(self, t, footer):
        """A footer where a TUI actually draws one - the BOTTOM of the screen, which is the only
        part status_tail reads."""
        t._append('\r\n' * (t.rows + 8) + footer + '\r\n')

    def _spy(self):
        seen, real = [], terminal.render_visible
        def spy(raw, cols=110, rows=32): seen.append(raw); return real(raw, cols, rows)
        return seen, mock.patch.object(terminal, 'render_visible', spy)

    def test_the_phase_render_keeps_no_history_and_reads_the_same_bottom(self):
        """status_tail reads a plain Screen - a HistoryScreen's 6,000 lines cost ~2.5x to feed and the readers want 8
        lines off the bottom (2026-09-28: the 5th agent's Start froze the page). Same bottom lines either way."""
        raw = 'filler\r\n' * 200 + '\x1b[2J\x1b[H' + ''.join(f'\x1b[{r};1Hrow {r}' for r in range(1, 31)) + '\x1b[32;1H? for shortcuts'
        tail = lambda text, n=8: [l for l in text.splitlines() if l.strip()][-n:]
        self.assertEqual(tail(terminal.render_visible(raw, 110, 32)), tail(terminal.render(raw, 110, 32)))
        self.assertEqual(len(terminal.render_visible(raw, 110, 32).splitlines()), 32)

    def test_a_session_with_no_new_output_is_not_rendered_twice(self):
        """A parked agent's screen cannot have changed, so reading its phase again must cost
        nothing. The old cache expired on a 0.5s clock while a single request still took ~2s, so
        every poll re-rendered the whole scrollback to arrive at the same answer."""
        t = self._dead()
        seen, patched = self._spy()
        with patched, mock.patch.object(terminal, 'time', clock := _Clock()):
            self._paint(t, '? for shortcuts')
            for _ in range(4):
                t.status_tail(8)
                clock.now += .6         # past the old 0.5s window: the SCREEN is what is unchanged
        self.assertEqual(len(seen), 1, f'rendered {len(seen)} times for one unchanged screen')

    def test_new_output_is_picked_up_once_the_screen_settles(self):
        """The counter must not freeze the answer: real output reaches the next reader as soon as the screen stops
        moving - a question drawn, a prompt waiting - which is when an answer on it matters."""
        t = self._dead()
        with mock.patch.object(terminal, 'time', clock := _Clock()):
            self._paint(t, '? for shortcuts')
            self.assertEqual(terminal.phase_of(t.status_tail(8)), 'parked')
            self._paint(t, 'Levitating... (12s - esc to interrupt)')
            clock.now += terminal.PHASE_QUIET + .05
            self.assertEqual(terminal.phase_of(t.status_tail(8)), 'working')

    def test_a_screen_still_being_written_is_rendered_at_most_once_a_second(self):
        """A working agent's spinner writes several times a second, and "only when something new was printed"
        re-rendered on every read: status_tail was 40% of all server time with one agent running, and Start agent
        then Next waited 15 s (the owner, 2026-09-28). While output streams it is read once a second."""
        t = self._dead()
        seen, patched = self._spy()
        with patched, mock.patch.object(terminal, 'time', clock := _Clock()):
            t0 = clock.now
            while clock.now - t0 < terminal.PHASE_EVERY * .8:
                self._paint(t, 'Levitating... (12s - esc to interrupt)'); t.status_tail(8); clock.now += .02
            self.assertEqual(len(seen), 1, f'rendered {len(seen)} times inside one second of streaming output')
            clock.now += terminal.PHASE_EVERY * .3
            self._paint(t, 'Levitating... (13s - esc to interrupt)'); t.status_tail(8)
        self.assertEqual(len(seen), 2, 'a second later the newest screen is read')

    def test_the_tail_is_read_without_joining_the_whole_scrollback(self):
        t = self._dead()
        for i in range(50): t._append(f'chunk {i:02d} ' * 20)
        self.assertEqual(t.tail_chars(500), t.scrollback()[-500:])
        self.assertEqual(t.tail_chars(10 ** 9), t.scrollback())

    def test_phase_reads_a_bounded_tail_not_the_whole_scrollback(self):
        """pyte costs 3.0s for a full 200k scrollback and 0.13s for its last few KB, and the
        answer lives in the last 8 lines either way. The bottom of the screen is all this reads,
        so feeding it the whole history is work thrown away."""
        t = self._dead()
        t._append('filler line - the quick brown fox jumps over the lazy dog\r\n' * 3000)
        self._paint(t, '? for shortcuts')
        seen, patched = self._spy()
        with patched: t.status_tail(8)
        self.assertLess(len(seen[0]), len(t.scrollback()) // 2,
                        f'fed {len(seen[0])} chars of a {len(t.scrollback())}-char scrollback')

    def test_a_working_footer_is_still_found_under_a_long_scrollback(self):
        """The guard on bounding the tail: a TUI repaints its footer constantly, so the last few
        KB always carry a whole screen - but if that ever stopped being true, a working agent
        would read as parked and the waiting room would type into a busy pane."""
        t = self._dead()
        t._append('line of prior output - the quick brown fox jumps over the lazy dog\r\n' * 4000)
        self._paint(t, '\x1b[2m? for shortcuts\x1b[0m - esc to interrupt')
        self.assertEqual(terminal.phase_of(t.status_tail(8)), 'working')

    def test_a_chooser_is_parked_however_it_offers_to_cancel(self):
        """TQ-0621, the owner 2026-09-17: a coding agent stood on Claude's four-option question for half an
        hour saying it "is working". The footer under the options is
        "Enter to select - Tab/Arrow keys to navigate - Esc to cancel", and `esc to cancel` was read
        as a turn in flight - on the same line as the keys that pick an answer."""
        t = self._dead()
        for line in ('  1. Fillable for the one that is ready (Recommended)', '  2. Upload-only for now',
                     '  3. Hand-author all 6 forms now', '  4. Type something.'):
            t._append(line + '\r\n')
        self._paint(t, 'Enter to select · Tab/Arrow keys to navigate · Esc to cancel')
        self.assertEqual(terminal.phase_of(t.status_tail(8)), 'parked')
        # ...and the two readings that must not move: a running tool may offer its own cancel, and
        # Claude's one footer carrying both halves is still a working turn.
        self.assertEqual(terminal.phase_of(['⠹ Running tool (esc to cancel, 12s)']), 'working')
        self.assertEqual(terminal.phase_of(['bypass permissions on (shift+tab to cycle) · esc to interrupt']), 'working')

    def test_a_chooser_the_next_frame_replaced_is_not_a_question(self):
        """Newest line first, as everywhere else: an answered chooser is history the moment the
        spinner is drawn over it."""
        t = self._dead()
        self._paint(t, 'Enter to select · Tab/Arrow keys to navigate · Esc to cancel')
        self._paint(t, 'Levitating… (3s · esc to interrupt)')
        self.assertEqual(terminal.phase_of(t.status_tail(8)), 'working')


class WithBrainTests(unittest.TestCase):
    """A brain picked at the dialog must not inherit another CLI's model from the role's saved profile."""
    def test_codex_pick_drops_the_claude_model(self):
        prof = {'purpose': 'code', 'cmd': 'claude', 'model': 'claude-opus-5-5', 'light_model': 'claude-sonnet-5-5', 'cwd_map': {'org/app': '/x'}}
        out = terminal.with_brain(prof, {'cmd': 'codex', 'args': ['exec'], 'timeout': 1500})
        self.assertEqual((out['cmd'], out.get('model'), out.get('light_model')), ('codex', None, None))
        self.assertEqual((out['purpose'], out['cwd_map']), ('code', {'org/app': '/x'}))

    def test_a_connection_with_its_own_model_wins_and_no_brain_changes_nothing(self):
        prof = {'cmd': 'claude', 'model': 'a'}
        self.assertEqual(terminal.with_brain(prof, {'cmd': 'codex', 'model': 'gpt-5.4'})['model'], 'gpt-5.4')
        self.assertEqual(terminal.with_brain(prof, {}), prof)


# ── A reopened Codex takes his line on its own command line ──────────────────────────────────────────────────────────────────────────────
# The owner's live task, 2026-12-08: his line typed into a reopened Codex conversation with a long history. The real Codex, while it says
# "Resuming session…", takes keys a few a second ("› F", then "› FROM THE OWNER: The owne" seconds later) - the line never stood whole in its
# box, was retyped once and given up on. `codex resume <id> <prompt>` is Codex's own way in: nothing typed, nothing read off the screen.

def test_a_reopened_codex_is_handed_its_line_after_the_id_never_typed(tmp_path):
    server.store.upsert_agent('codex-continuation', 'coding', 'cli', json.dumps({'cmd': 'codex', 'cwd': str(tmp_path)}))
    line = 'FROM THE OWNER: first line\n\nsecond paragraph'
    with mock.patch.object(terminal, 'Term') as T, mock.patch('taskuary.agents._resolve_cmd', return_value=['codex']):
        T.return_value = mock.Mock(sid='cxresume', cwd=str(tmp_path), seeding=False)
        try: terminal.open_session(server.store, 'codex-continuation', None, None, str(tmp_path), resume='0a1b-thread', seed_fn=lambda here: line)
        finally: terminal.SESSIONS.pop('cxresume', None)
    argv, t = T.call_args[0][0], T.return_value
    assert argv[argv.index('resume'):][:2] == ['resume', '0a1b-thread'] and argv[-1] == line, argv
    assert not t.seed.called and t.accepted is True, 'the CLI submits it itself - not one key is typed into its box'


@pytest.mark.timeout(200)
@pytest.mark.skipif(not __import__('shutil').which('codex'), reason='the real Codex CLI is not on this machine')
def test_the_real_codex_reopened_on_a_long_conversation_answers_his_line(tmp_path, monkeypatch):
    """The real Codex binary through Taskuary's own pane, on a stand-in model endpoint (no account, no cost): a first turn whose long answer
    makes its resume slow to load, the pane ended, the conversation reopened with a long line of several paragraphs - Codex must hand the
    model that line whole, and answer it in the pane."""
    import re, shutil
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    got, long_answer = [], '\n'.join(f'{i} oak' for i in range(1, 600))
    def sse(text):
        item = {'type': 'message', 'role': 'assistant', 'id': 'm', 'content': [{'type': 'output_text', 'text': text}]}
        ev = [{'type': 'response.created', 'response': {'id': 'r'}}, {'type': 'response.output_item.done', 'item': item},
              {'type': 'response.completed', 'response': {'id': 'r', 'usage': {'input_tokens': 1, 'output_tokens': 1, 'total_tokens': 2}}}]
        return ''.join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in ev).encode()
    def said(body): return [c.get('text', '') for x in body.get('input', []) if isinstance(x, dict) and x.get('role') == 'user'
                            for c in x.get('content', []) if isinstance(c, dict)]
    class Model(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_GET(self): self.send_response(404); self.end_headers()
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers.get('content-length') or 0))); got.append(body)
            out = sse('HIS-LINE-ANSWERED' if any('Reply in one word.' in x for x in said(body)) else long_answer)
            self.send_response(200); self.send_header('content-type', 'text/event-stream'); self.send_header('content-length', str(len(out)))
            self.end_headers(); self.wfile.write(out)
    srv = ThreadingHTTPServer(('127.0.0.1', 0), Model); threading.Thread(target=srv.serve_forever, daemon=True).start()
    home, work = tmp_path / '.codex', tmp_path / 'work'
    home.mkdir(); work.mkdir()
    (home / 'config.toml').write_text(f'model = "gpt-stand"\nmodel_provider = "stand"\ncheck_for_update_on_startup = false\n[model_providers.stand]\n'
                                      f'name = "stand"\nbase_url = "http://127.0.0.1:{srv.server_port}/v1"\nwire_api = "responses"\n'
                                      'requires_openai_auth = false\n', encoding='utf-8')
    monkeypatch.setenv('CODEX_HOME', str(home))
    server.store.upsert_agent('codex-continuation', 'coding', 'cli', json.dumps({'cmd': 'codex', 'cwd': str(work)}))
    def screen(t): return terminal.render_visible(t.scrollback(), t.cols, t.rows)
    t = terminal.open_session(server.store, 'codex-continuation', None, None, str(work), 32, 110, seed_fn=lambda here: 'Count to 600.')
    try: assert until(lambda: '599 oak' in screen(t), 90), screen(t)
    finally: terminal.close(t.sid)
    ext = re.search(r'([0-9a-f]{8}-[0-9a-f-]{27})\.jsonl$', str(next((home / 'sessions').rglob('*.jsonl')))).group(1)
    until(lambda: not t.alive, 20)
    line = 'FROM THE OWNER: a long note.\n\n' + ' '.join(f'context{i}' for i in range(200)) + '\n\n- item one\n- item two\n\nReply in one word.'
    t = terminal.open_session(server.store, 'codex-continuation', None, None, str(work), 32, 110, resume=ext, seed_fn=lambda here: line)
    try:
        assert until(lambda: 'HIS-LINE-ANSWERED' in screen(t), 90), screen(t)
        asked = next(b for b in got if 'Reply in one word.' in ' '.join(said(b)))
        assert terminal.paragraphs(line) in said(asked) and len(line) > 1024, 'the model was handed his line whole, paragraphs and all'
        assert any('Count to 600.' in x for x in said(asked)), 'in the conversation it reopened'
    finally: terminal.close(t.sid); srv.shutdown(); server.store.delete_agent('codex-continuation')


def test_a_session_of_another_stores_task_never_answers_for_this_stores_task_of_the_same_id():
    """CI, 2026-12-09: task ids are a store's own, and one process held a session of another store's task 1 - its scrollback was read as
    this store's task 1's work, so "wrap it up" offered to write up a session the task never had. A task's session is its own store's."""
    from types import SimpleNamespace
    from taskuary.store import MemoryStore
    mine, theirs = MemoryStore(), MemoryStore()
    other = SimpleNamespace(sid='other-store-1', task_id=1, alive=True, started='2026-12-09 09:00:00', store=theirs, agent='coding')
    with mock.patch.dict(terminal.SESSIONS, {other.sid: other}, clear=True), mock.patch.object(terminal, 'harvest', return_value='their work'):
        assert terminal.session_for(1, mine) is None and terminal.session_for(1, theirs) is other
        assert terminal.transcript_for(mine, 1)[0] == '' and terminal.transcript_for(theirs, 1)[0] == 'their work'
