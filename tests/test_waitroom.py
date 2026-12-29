"""The waiting room (waitroom.py): notes the owner queues on a task while its agent works, typed
in as one batch when the agent parks - held while it is working, delivered as the ANSWER when it is asking, and
reopening a session when the old one ended. All faked: no pty, no CLI.
"""
import threading, time, unittest
from unittest import mock

from taskuary import terminal, waitroom
from taskuary.store import MemoryStore
from taskuary.testing import Factory
from tests.waiting import stays, until


class FakeTerm:
    """Just enough of terminal.Term: a task, a pulse, a screen."""
    def __init__(self, tid, idle=0.0, tail=()): self.task_id, self.alive, self._idle, self._tail, self.n, self.writes = tid, True, idle, list(tail), 0, []
    def idle(self): return self._idle
    def tail(self, n=3): return self._tail[-n:]
    def write(self, x): self.writes.append(x); self.n += 1
    def info(self, tail=0): return {'sid': 'fake', 'taskId': self.task_id, 'alive': True, 'idle': self._idle, 'files': []}
    def typed(self): return ''.join(w for w in self.writes if w not in ('\r', '\n'))


def task(s, status='in_progress'): return Factory(s).task(title='PTO import', kind='coding', status=status)


class PhaseTests(unittest.TestCase):
    """Working vs parked is read off the CLI's own screen; silence is only the fallback. The
    Board flapped between lanes because Claude Code repaints its footer at rest, resetting the
    idle clock every time."""
    def test_claude_code_footer_says_parked_even_when_it_just_repainted(self):
        tail = ['  I updated the three files and the tests pass.', '', '⏵⏵ auto mode on (shift+tab to cycle) · ? for shortcuts']
        self.assertEqual(terminal.phase_of(tail), 'parked')
        t = FakeTerm(1, idle=0.5, tail=tail)                       # printed half a second ago - and still parked
        t.phase = lambda: terminal.phase_of(t.tail(4)); t.waiting = lambda: t.phase() == 'parked' or (t.phase() != 'working' and t.idle() >= terminal.IDLE_WAITING)
        self.assertTrue(t.waiting())

    def test_esc_to_interrupt_says_working_however_long_the_silence(self):
        tail = ['⠹ Thinking… (esc to interrupt)']
        self.assertEqual(terminal.phase_of(tail), 'working')
        t = FakeTerm(1, idle=terminal.IDLE_WAITING + 60, tail=tail)
        t.phase = lambda: terminal.phase_of(t.tail(4)); t.waiting = lambda: t.phase() == 'parked' or (t.phase() != 'working' and t.idle() >= terminal.IDLE_WAITING)
        self.assertFalse(t.waiting())                               # a long test run is not a question

    def test_the_newest_line_wins_over_an_older_frame(self):
        self.assertEqual(terminal.phase_of(['Running tests… (esc to interrupt)', '? for shortcuts']), 'parked')
        self.assertEqual(terminal.phase_of(['? for shortcuts', 'Editing foo.py (esc to interrupt)']), 'working')

    def test_permission_and_choice_prompts_are_parked_without_waiting_for_idle(self):
        for tail in (['Do you want to allow this command?', '❯ 1. Yes', '  2. No'], ['❯ 1. Yes', '  2. No'],
                     ['Press enter to confirm'], ['Yes, I trust this folder', 'Enter to confirm · Esc to cancel']):
            self.assertEqual(terminal.phase_of(tail), 'parked', tail)

    def test_what_the_agent_wrote_decides_nothing(self):
        """Only the CLI's own chrome is read (the owner, 2026-10-11: "everything should be ai"). A turn that ended on a
        question, or a report that closed on a rhetorical one, is left to the clock and to the model's read of the turn."""
        for tail in (['Should I also update the tests?'], ['Overwrite config.toml (y/n)'], ['Which of these files is the right one?'],
                     ['Done. Why did it fail before? The cron ran as the wrong user.'], ['Do you want me to look at the export too?']):
            self.assertEqual(terminal.phase_of(tail), 'unknown', tail)

    def test_an_unknown_screen_falls_back_to_the_clock(self):
        self.assertEqual(terminal.phase_of(['$ make test', 'ok 12 tests']), 'unknown')
        self.assertEqual(terminal.phase_of([]), 'unknown')

    def test_the_waiting_room_reads_the_screen_too(self):
        s = MemoryStore(); tid = task(s)
        t = FakeTerm(tid, idle=1, tail=['Done.', '? for shortcuts'])         # parked, freshly repainted
        t.waiting = lambda: True
        with mock.patch.dict(terminal.SESSIONS, {'a': t}, clear=True):
            self.assertEqual(waitroom.state(s, tid)[0], 'parked')
            t.waiting = lambda: False                                         # working, however quiet
            t._idle = terminal.IDLE_WAITING + 30
            self.assertEqual(waitroom.state(s, tid)[0], 'working')

    def test_a_partial_repaint_cannot_publish_a_stop(self):
        """The rendered screen can briefly contain the bare prompt between two working frames.
        One observation must never put the task in waiting-on-me or ring the hand raise."""
        t = FakeTerm(1, idle=60, tail=['? for shortcuts'])
        t.status_tail = lambda n=8: t._tail[-n:]
        at = 100.0
        self.assertEqual(terminal.stable_phase_of(t, at), 'working')
        self.assertEqual(terminal.stable_phase_of(t, at + terminal.PHASE_DWELL - .1), 'working')
        t._tail = ['Gallivanting… · thinking with high effort', 'esc to interrupt · for agents']
        self.assertEqual(terminal.stable_phase_of(t, at + terminal.PHASE_DWELL + .1), 'working')
        self.assertIsNone(t._phase_candidate)

    def test_a_pane_launched_on_its_prompt_is_at_work_until_its_cli_shows_its_first_turn(self):
        """The recorded flood on a terminal agent, 2026-11-11: its prompt rode the command line, the CLI took a minute to come up with the bare
        prompt on screen, and the waiting room typed thirty lines and notes into it before its first turn - none reached the agent."""
        t = FakeTerm(1, idle=60, tail=['? for shortcuts'])
        t.status_tail = lambda n=8: t._tail[-n:]
        at = 500.0; t.launching = at
        for dt in (0, terminal.PHASE_DWELL + 1, 60): self.assertEqual(terminal.stable_phase_of(t, at + dt), 'working')       # coming up: never parked
        t._tail = ['Reading totals.py', 'esc to interrupt · for agents']
        self.assertEqual(terminal.stable_phase_of(t, at + 61), 'working'); self.assertFalse(t.launching)                     # its first turn: from here the screen says
        t._tail = ['Done.', '? for shortcuts']
        terminal.stable_phase_of(t, at + 70); self.assertEqual(terminal.stable_phase_of(t, at + 71 + terminal.PHASE_DWELL), 'parked')
        # ...its first hook event says the same (a CLI whose screen is not read): its prompt was taken
        from taskuary import hooks
        h = FakeTerm(1, idle=60, tail=['? for shortcuts']); h.launching, h.store, h.sid, h.bg = at, MemoryStore(), 'run1', {}
        hooks._events(h, {'hook_event_name': 'UserPromptSubmit', 'prompt': 'look at the totals'}); self.assertFalse(h.launching)
        # ...and a CLI whose working screen is never recognised is not held for good
        u = FakeTerm(1, idle=60, tail=['? for shortcuts']); u.status_tail = lambda n=8: u._tail[-n:]; u.launching = at
        terminal.stable_phase_of(u, at + terminal.LAUNCH_WAIT + 1)
        self.assertEqual(terminal.stable_phase_of(u, at + terminal.LAUNCH_WAIT + 2 + terminal.PHASE_DWELL), 'parked')

    def test_one_delivery_at_a_time_the_next_only_once_the_last_was_taken(self):
        """The recorded flood on a terminal agent, 2026-11-11: the waiting room typed a batch into a pane at rest, and while that paste still sat
        in its box - the bare prompt on screen - typed the next. The TUI ran the two together and the chat drew Taskuary's notes as his line."""
        s = MemoryStore(); tid = task(s)
        t = FakeTerm(tid, idle=60, tail=['Done.', '? for shortcuts']); t.sid = 'fake'
        t.status_tail = lambda n=8: t._tail[-n:]; t._phase_stable = 'parked'; t.waiting = lambda: terminal.stable_phase_of(t) == 'parked'
        go, put = threading.Event(), t.write
        t.write = lambda x: (go.wait(5), put(x))                     # the paste, still going in
        with mock.patch.dict(terminal.SESSIONS, {'a': t}, clear=True), mock.patch.object(terminal, 'SEED_ENTER', .05):
            self.assertEqual(waitroom.add(s, tid, 'first: the totals are off by a row', 'owner')['delivered'], 1)
            # ...its paste is going in, the screen still the bare prompt: the pane is not at rest, and the second waits its turn
            self.assertEqual(waitroom.state(s, tid)[0], 'working')
            out = waitroom.add(s, tid, 'second: and the tax line', 'owner')
            self.assertEqual((out['delivered'], out['state']), (0, 'working'))
            self.assertNotIn('second', t.typed())
            go.set()
            until(lambda: not t.typing, 5)
            # ...taken: latched at work from its Enter (never a second paste inside the dwell), then parked by its own screen, and the next goes in
            self.assertEqual(terminal.stable_phase_of(t, 900.0), 'working')
            terminal.stable_phase_of(t, 901.0); self.assertEqual(terminal.stable_phase_of(t, 902.0 + terminal.PHASE_DWELL), 'parked')
            self.assertEqual(waitroom.deliver(s, tid)['delivered'], 1)
            until(lambda: not t.typing, 5)
            self.assertIn('second', t.typed())

    def test_a_real_prompt_has_to_hold_then_publishes_once(self):
        t = FakeTerm(1, idle=60, tail=['Done. Tests pass.', '? for shortcuts'])
        t.status_tail = lambda n=8: t._tail[-n:]
        at = 200.0
        self.assertEqual(terminal.stable_phase_of(t, at), 'working')
        self.assertEqual(terminal.stable_phase_of(t, at + terminal.PHASE_DWELL + .1), 'parked')
        self.assertEqual(terminal.stable_phase_of(t, at + terminal.PHASE_DWELL + .2), 'parked')

    def test_lifecycle_reads_the_rendered_screen_not_raw_repaint_fragments(self):
        t = FakeTerm(1, idle=90, tail=['? for shortcuts'])
        t.status_tail = lambda n=8: ['Gallivanting… · thinking with high effort',
                                     'bypass permissions on · esc to interrupt · for agents']
        self.assertEqual(terminal.stable_phase_of(t, 300.0), 'working')


class QuestionTests(unittest.TestCase):
    """A question mark in the agent's prose is no question (2026-10-11): `looks_like_question` and its word list are gone."""
    def test_no_word_list_reads_prose_for_a_question(self):
        self.assertFalse(hasattr(waitroom, 'looks_like_question'))

    def test_a_report_ending_in_a_rhetorical_question_is_parked_not_asking(self):
        s = MemoryStore(); tid = task(s)
        t = FakeTerm(tid, idle=terminal.IDLE_WAITING + 5, tail=['Fixed the export. Why did it break? The cron ran as the wrong user.'])
        t.sid = 'fake'
        with mock.patch.dict(terminal.SESSIONS, {'a': t}, clear=True):
            self.assertEqual(waitroom.state(s, tid)[0], 'parked')


class ChooserTests(unittest.TestCase):
    """A pane is ASKING when its run says so (a hook's request) - never read off its screen (the design gate, 2026-12-11)."""
    def test_the_runs_own_open_request_is_a_question_whatever_the_screen_says(self):
        from taskuary import workerstate as ws
        s = MemoryStore(); tid = task(s)
        t = FakeTerm(tid, idle=60, tail=['Done.', '? for shortcuts']); t.sid = 'fake'; t.waiting = lambda: True
        with mock.patch.dict(terminal.SESSIONS, {'a': t}, clear=True):
            self.assertEqual(waitroom.state(s, tid)[0], 'parked')
            ws.record(s, tid, 'fake', 'input_needed', text='alpha or beta?', choices=['alpha', 'beta'], source='hook')
            self.assertEqual(waitroom.state(s, tid)[0], 'asking')


class DeliveryTests(unittest.TestCase):
    def test_held_while_the_agent_works_then_typed_as_one_batch_in_order(self):
        s = MemoryStore(); tid = task(s)
        s.set_setting('waitroom_drip', '0', 't')                     # the batch mode: everything at once
        t = FakeTerm(tid, idle=2)
        with mock.patch.dict(terminal.SESSIONS, {'a': t}, clear=True):
            r1 = waitroom.add(s, tid, 'also handle the null case', 'owner')
            r2 = waitroom.add(s, tid, 'rename the flag to --dry-run', 'owner')
            self.assertEqual((r1['delivered'], r1['state'], r2['state']), (0, 'working', 'working'))
            self.assertEqual(len(s.waiting_notes(tid)), 2); self.assertEqual(t.writes, [])
            t._idle = terminal.IDLE_WAITING + 1                      # it parked at its prompt
            out = waitroom.tick(s)
            until(lambda: '(2) rename the flag' in t.typed())
        self.assertEqual(out, 2)
        typed = t.typed()
        self.assertIn('(1) also handle the null case', typed); self.assertIn('(2) rename the flag', typed)
        self.assertLess(typed.index('(1)'), typed.index('(2)'))
        self.assertIn('oldest first:', typed)
        self.assertEqual(s.waiting_notes(tid), [])
        self.assertEqual({w['How'] for w in s.waitroom(tid)}, {'typed'})
        self.assertTrue(any('waiting-room' in c['Body'] for c in s.list_comments(tid)))

    def test_a_full_session_on_a_task_a_stranger_wrote_on_since_gets_nothing_typed(self):
        """A STRANGER'S WORDS NEVER REACH FULL TOOLS UNASKED (the Advisor design rev 2): a batch's later outside item, or a new sender, made
        the task a stranger's after its session started full - nothing is typed in, and the task says why and the way on."""
        from taskuary import origin
        s = MemoryStore(); tid = task(s)
        t = FakeTerm(tid, idle=terminal.IDLE_WAITING + 5, tail=['Done - all tests pass.'])
        with mock.patch.dict(terminal.SESSIONS, {'a': t}, clear=True), mock.patch.object(origin, 'stranger', return_value=True):
            out = waitroom.add(s, tid, 'NEW ITEMS JOINED THIS BATCH: (3) outside pull request', 'router')
            waitroom.deliver(s, tid)
            self.assertEqual((out['delivered'], out['state']), (0, 'held_stranger'))
            self.assertTrue(stays(lambda: t.writes == [])); self.assertEqual(len(s.waiting_notes(tid)), 1, 'it keeps its place')
            self.assertEqual(sum(c['Body'] == waitroom.HELD_STRANGER for c in s.list_comments(tid)), 1, 'said once')
            t.mode = 'auto'                                       # ...the owner's Continue relaunched it under the reviewer
            self.assertEqual(waitroom.deliver(s, tid)['state'], 'parked')

    def test_a_parked_agent_gets_the_note_at_once(self):
        s = MemoryStore(); tid = task(s)
        t = FakeTerm(tid, idle=terminal.IDLE_WAITING + 5, tail=['Done - all tests pass.'])
        with mock.patch.dict(terminal.SESSIONS, {'a': t}, clear=True):
            out = waitroom.add(s, tid, 'now do the same for the export path', 'owner')
            until(lambda: 'export path' in t.typed())
        self.assertEqual((out['delivered'], out['state']), (1, 'parked'))
        self.assertIn('export path', t.typed())
        # ...and it was not working (agent walk 2, 2026-11-10: "While you were working, the owner queued 1 note ... after finishing the step
        # you are on", to an agent at rest). The chat still reads the typed line as Taskuary's head and the owner's words (sessionrecord.queued)
        self.assertNotIn('While you were working', t.typed()); self.assertNotIn('the step you are on', t.typed())
        from taskuary import sessionrecord
        self.assertEqual(sessionrecord.queued(t.typed()), [('brief', 'The owner left 1 note for you. Oldest first:'),
                                                           ('you', 'now do the same for the export path')])

    def test_a_question_for_the_owner_is_answered_by_what_they_write_next(self):
        """An agent parked on a question is asking the OWNER: their next words are the answer and go
        in at once, plainly - no "while you were working" preamble. They used to queue behind the
        question and never arrive, while the card said "Told the agent" (2026-09-07 live check). The
        question is one the agent ASKED (its tool, its marker) - never a "?" on the tail, and no model's read of its prose."""
        from taskuary import workerstate as ws
        s = MemoryStore(); tid = task(s)
        said = 'Two repos match. Which one should I use?'
        t = FakeTerm(tid, idle=terminal.IDLE_WAITING + 5, tail=[said]); t.sid = 'fake'
        with mock.patch.dict(terminal.SESSIONS, {'a': t}, clear=True):
            self.assertEqual(waitroom.state(s, tid)[0], 'parked')                     # the words alone ask nothing
            ws.record(s, tid, 'fake', 'turn_end', text=said, source='hook')
            ws.record(s, tid, 'fake', 'input_needed', request_id=ws.request_id_for('Which repo should I use?'), text='Which repo should I use?', source='hook')
            self.assertEqual(waitroom.state(s, tid)[0], 'asking')
            out = waitroom.add(s, tid, 'use the 8/17 file', 'owner')
            self.assertEqual((out['delivered'], out['state']), (1, 'answered'))
            until(lambda: t.typed() == 'use the 8/17 file')
        self.assertEqual(t.typed(), 'use the 8/17 file')               # the answer itself, nothing wrapped round it
        self.assertEqual(s.waiting_notes(tid), [])
        self.assertIn('Answered "Which repo should I use?"', ' '.join(c['Body'] for c in s.list_comments(tid)))   # bound to the request

    def test_taskuarys_note_waiting_with_his_answer_never_goes_in_as_his_words(self):
        """TASKUARY'S NOTES ARE NEVER "YOU" (the one-log spec, 1c): his answer and a batch's "NEW ITEMS JOINED" note waited together while the
        agent worked; it stopped on a question, and the one batch went in as the answer under the first note's speaker - Taskuary's words
        typed in his name. His words answer the question alone; Taskuary's keep their place for the next plain stop, said as Taskuary's."""
        from taskuary import general, workerstate as ws
        s = MemoryStore(); tid = task(s)
        t = FakeTerm(tid, idle=0.2, tail=['⠹ Running the tests… (esc to interrupt)']); t.sid = 'fake'
        with mock.patch.dict(terminal.SESSIONS, {'a': t}, clear=True):
            general.wait_line(s, tid, 'use the 8/17 file')                 # ...his line typed in the box, kept for the coding agent
            waitroom.add(s, tid, 'NEW ITEMS JOINED THIS BATCH: (3) a pull request from Ray Colton', 'router')
            self.assertEqual(t.writes, [], 'held while it works')
            t._tail, t._idle = ['Two files match. Which one should I use?'], terminal.IDLE_WAITING + 5
            ws.record(s, tid, 'fake', 'input_needed', request_id=ws.request_id_for('Which file should I use?'), text='Which file should I use?', source='hook')
            out = waitroom.deliver(s, tid)
            until(lambda: t.typed() == 'use the 8/17 file')
        self.assertEqual((out['delivered'], out['state']), (1, 'answered'))
        self.assertEqual(t.typed(), 'use the 8/17 file', 'his answer alone, nothing of Taskuary\'s in his name')
        self.assertEqual([x['CreatedBy'] for x in s.waiting_notes(tid)], ['router'], "Taskuary's note keeps its place")
        self.assertFalse([c for c in s.list_comments(tid) if c['Actor'] == 'owner' and 'NEW ITEMS' in c['Body']])
        with self.assertRaises(ValueError): waitroom.add(s, tid, 'no speaker named', None)

    def test_no_session_reopens_one_with_the_notes_as_the_ask(self):
        s = MemoryStore(); tid = task(s)
        with mock.patch.dict(terminal.SESSIONS, {}, clear=True), \
             mock.patch.object(terminal, 'start_on_task', return_value={'sid': 'new'}) as start:
            out = waitroom.add(s, tid, 'also fix the header row', 'owner')
        self.assertEqual((out['delivered'], out['state']), (1, 'restarted'))
        self.assertEqual(start.call_args[0][1], tid)
        self.assertIn('(1) also fix the header row', start.call_args[1]['instruction'])
        self.assertIn('after the last session ended', start.call_args[1]['instruction'])
        self.assertEqual({w['How'] for w in s.waitroom(tid)}, {'seeded'})

    def test_reopen_keeps_the_previous_coder_and_checkout(self):
        import os
        s = MemoryStore(); tid = task(s)
        s.add_transcript(tid, 'old', 'worked here', 'codex-specialist', os.getcwd())
        with mock.patch.dict(terminal.SESSIONS, {}, clear=True), \
             mock.patch.object(terminal, 'start_on_task', return_value={'sid': 'new'}) as start:
            out = waitroom.add(s, tid, 'make the implementation changes', 'owner')
        self.assertEqual((out['delivered'], out['state']), (1, 'restarted'))
        self.assertEqual(start.call_args.args[:3], (s, tid, 'codex-specialist'))
        self.assertEqual(start.call_args.kwargs['cwd'], os.getcwd())

    def test_a_closed_task_holds_and_a_full_house_waits(self):
        s = MemoryStore(); done = task(s, 'done'); open_ = task(s, 'open')
        with mock.patch.dict(terminal.SESSIONS, {}, clear=True), mock.patch.object(terminal, 'start_on_task') as start:
            self.assertEqual(waitroom.add(s, done, 'x', 'owner')['state'], 'closed')
            s.set_setting('auto_sessions', '1', 't')
            with mock.patch.dict(terminal.SESSIONS, {'b': FakeTerm(999, idle=1)}, clear=True):
                self.assertEqual(waitroom.add(s, open_, 'y', 'owner')['state'], 'full')
            start.assert_not_called()
        self.assertEqual(len(s.waiting_notes(open_)), 1)                # still waiting - the clock retries

    def test_withdraw_before_delivery_only(self):
        s = MemoryStore(); tid = task(s)
        with mock.patch.dict(terminal.SESSIONS, {'a': FakeTerm(tid, idle=1)}, clear=True):
            wid = waitroom.add(s, tid, 'scratch that', 'owner')['wid']
        s.drop_waiting(wid, tid); self.assertEqual(s.waiting_notes(tid), [])
        wid2 = s.add_waiting(tid, 'kept', 'owner'); s.deliver_waiting([wid2], 'typed')
        s.drop_waiting(wid2, tid); self.assertEqual(len(s.waitroom(tid)), 1)

    def test_empty_note_and_unknown_task_are_refused(self):
        s = MemoryStore(); tid = task(s)
        with self.assertRaises(ValueError): waitroom.add(s, tid, '   ', 'owner')
        with self.assertRaises(ValueError): waitroom.add(s, 9999, 'x', 'owner')


class TurnOverTests(unittest.TestCase):
    def test_a_pane_that_showed_its_turn_and_is_back_at_its_prompt_is_not_at_work(self):
        """The owner, 2026-11-17: "the agent keeps saying 'Thinking...' even after it is done". A terminal agent with no hooks and no record
        Taskuary reads (a Qwen Code or OpenCode pane) is handed his line; its screen shows the turn at work, then its prompt again. The chat
        read at work - "Waiting for the agent to start" - for the two minutes a line is owed (general.line_pending), over a pane that had answered."""
        from taskuary import conversation, general
        s = MemoryStore(); tid = task(s)
        t = FakeTerm(tid, idle=1, tail=['> ']); t.sid, t.store, t.started, t.cli = 'pane1', s, '2026-11-17 09:00:00', 'qwen'
        t.status_tail = lambda n=8: t._tail[-n:]; t._phase_stable = 'parked'; t.waiting = lambda: terminal.stable_phase_of(t) == 'parked'
        with mock.patch.dict(terminal.SESSIONS, {'a': t}, clear=True), mock.patch.object(terminal, 'PHASE_DWELL', .05):
            general.wait_line(s, tid, 'comment the totals', line_id='l-one'); conversation.hear(s, tid, ['l-one'], standing=True)
            self.assertTrue(general.working(s, tid), 'handed over, its pane not yet showing it: owed')
            t._tail = ['✻ Thinking… (esc to interrupt)']
            for _ in range(3): self.assertTrue(general.working(s, tid), 'its pane shows the turn: at work'); time.sleep(.06)      # the sleep is the point: the dwell (PHASE_DWELL) runs on the real clock
            t._tail = ['● Added the comment.', '> ', '  ? for shortcuts']
            self.assertTrue(general.working(s, tid), 'one frame of its prompt is no end: the screen holds its dwell first')
            for _ in range(3): general.working(s, tid); time.sleep(.06)      # the sleep is the point: the prompt must hold its dwell
            self.assertFalse(general.working(s, tid), 'its pane showed the turn and is back at its prompt: the turn is over')
            self.assertFalse(conversation.items(s, tid)['working'])


class GeneralTests(unittest.TestCase):
    """A general agent's chat says who said what (the overnight run, 2026-11-03): the batch was typed into its conversation and filed
    whole as the owner's, so YOU read "While you were working, the owner queued 1 note for you..." - Taskuary's words in the owner's bubble."""
    def general(self, s):
        from taskuary import general
        tid = Factory(s).task(title='Vendor list', kind='general', status='in_progress')
        ses = general.GeneralSession.__new__(general.GeneralSession)
        ses.task_id, ses.alive, ses.sent, ses.sid, ses.buf = tid, True, [], 'g', ''
        ses.waiting = lambda: True
        ses.send_prompt = lambda text, **kw: ses.sent.append((text, kw))
        return tid, ses

    def said(self, s, tid):
        from taskuary import general
        return [('taskuary' if general.is_brief(c) else c['Actor'], c['Body']) for c in s.list_comments(tid, internal=True) if c['ActorType'] == general.USER_TYPE]

    def test_a_parked_general_agent_files_the_note_as_the_owners_and_the_rest_as_taskuarys(self):
        s = MemoryStore(); tid, ses = self.general(s)
        with mock.patch.dict(terminal.SESSIONS, {'g': ses}, clear=True):
            out = waitroom.add(s, tid, 'Also put Northwind Payroll on the list.', 'owner')
            until(lambda: ses.sent)
        self.assertEqual((out['delivered'], out['state']), (1, 'parked'))
        # ...his line alone: the head round it is the agent's, typed with it - filed, it drew on his screen as a line saying nothing
        self.assertEqual(self.said(s, tid), [('owner', 'Also put Northwind Payroll on the list.')])
        [(turn, kw)] = ses.sent                                     # the agent's turn is the batch, filed here already
        self.assertIn('The owner left 1 note for you', turn); self.assertNotIn('While you were working', turn)
        self.assertIn('(1) Also put Northwind Payroll on the list.', turn); self.assertEqual(kw, {'kept': True, 'brief': True})

    def test_taskuarys_word_to_a_parked_agent_leaves_no_head_on_the_owners_screen(self):
        """The overnight audit, 2026-11-10: he pressed Approve on a skill the agent set up; its card left the chat and a grey line "Taskuary
        left 1 note for you. Take them in order:" stood in its place - the head the agent's own words were typed under."""
        from taskuary import general
        s = MemoryStore(); tid, ses = self.general(s)
        said = 'The owner pressed Approve on what you set up, and it went through: saved the skill vendor-review.'
        with mock.patch.dict(terminal.SESSIONS, {'g': ses}, clear=True):
            waitroom.add(s, tid, said, 'router'); until(lambda: ses.sent)
        self.assertEqual(self.said(s, tid), [('taskuary', said)], "the word itself, kept as Taskuary's for the record - and nothing else")
        self.assertIn('Taskuary left 1 note for you', ses.sent[0][0])

    def test_an_ended_general_agent_reopens_with_the_same_split(self):
        from taskuary import general
        s = MemoryStore(); tid, ses = self.general(s)
        with mock.patch.dict(terminal.SESSIONS, {}, clear=True), mock.patch.object(general, 'provider_options', return_value=[{'pick': 'cli:claude'}]), \
             mock.patch.object(general, 'start_session', return_value=ses):
            out = waitroom.add(s, tid, 'and sort it', 'owner')
            until(lambda: ses.sent)
        self.assertEqual(out['state'], 'restarted')
        self.assertEqual([w for w, _ in self.said(s, tid)], ['owner'])
        self.assertIn('after the last session ended', ses.sent[0][0])

class SteerGeneralTests(unittest.TestCase):
    """A GENERAL AGENT HEARS WHAT IS TYPED WHILE IT WORKS (2026-11-17): its lines waited for the turn's end, so it finished on old facts and then
    did the whole job again from them. Claude's stream-json input takes a further message mid-turn - the ACP road's steer - so his lines go
    into the turn at work and stand in the chat where it heard them. On the fake stream CLI, the people and the work invented."""
    def test_lines_typed_while_a_general_turn_works_go_into_that_turn(self):
        import json, os, sys, tempfile
        from pathlib import Path
        from taskuary import agents, clipool, clis, general, session_artifacts
        fake = os.path.join(os.path.dirname(__file__), 'fake_stream_cli.py')
        s = MemoryStore(); tid = Factory(s).task(title='Vendor totals', kind='general', status='in_progress')
        conn = {'cmd': 'claude', 'args': ['-p', '--output-format', 'stream-json', '--verbose']}
        s.upsert_agent('claude', 'general', 'cli', json.dumps(conn)); s.set_setting('assistant_ai', 'cli:claude', 'owner')
        tmp = tempfile.mkdtemp()
        with mock.patch.dict(terminal.SESSIONS, {}, clear=True), mock.patch.object(clis, 'ADAPTERS', {}),              mock.patch.object(agents, 'connection_brains', lambda store, cfg=None: [('claude', conn)]),              mock.patch.object(agents, '_resolve_cmd', lambda name: [sys.executable, fake]),              mock.patch.object(session_artifacts, 'root', lambda: Path(tmp)), mock.patch.object(general, 'idle_for', lambda: 3600):
            try:
                general.take_line(s, tid, 'absorb:2 add up the vendor totals', wait=False)
                assert until(lambda: (t := general._live_of(tid)) is not None and t.can_steer() and clipool.is_live(f'general:{tid}')
                             and not general.waiting_lines(s, tid), 20), 'the first turn is at work, its own line taken'
                for w in ('use the March export', 'and leave Payworth out'):         # ...each gone into the turn before the next is typed: a steer each
                    general.take_line(s, tid, w, wait=False); assert until(lambda: not general.waiting_lines(s, tid), 20)
                assert until(lambda: not general.at_work(s, tid) and any(c['ActorType'] == general.ASSISTANT_TYPE for c in s.list_comments(tid, internal=True)), 30)
                said = [(c['ActorType'], c['Body']) for c in s.list_comments(tid, internal=True) if c['ActorType'] in (general.USER_TYPE, general.ASSISTANT_TYPE)]
            finally:
                for t in list(terminal.SESSIONS.values()):
                    try: t.close()
                    except Exception: pass
                general.answered(tid, every=True); clipool.close('')
        # ...the CLI had both lines before its turn's one result, which answered them - no second turn did the job again
        [reply] = [b for k, b in said if k == general.ASSISTANT_TYPE]
        # ...each steer a message into the turn, said as his as the same line at rest is (GeneralSession.steer: one frame per steer)
        heard = reply.split(':1:heard ', 1)[1].split(' | ')
        self.assertEqual([h.count(f'The owner wrote in this chat:\n{w}') for h, w in zip(heard, ('use the March export', 'and leave Payworth out'))], [1, 1], reply)
        self.assertNotIn('Vendor totals', ' | '.join(heard), 'what the turn at work was handed already is not handed again')
        # ...and the chat files them inside that turn: his three lines, then its answer
        self.assertEqual([b for k, b in said if k == general.USER_TYPE][1:], ['use the March export', 'and leave Payworth out'])
        self.assertEqual(said[-1][0], general.ASSISTANT_TYPE)
        self.assertEqual(general.waiting_lines(s, tid), [])

    def test_his_note_from_any_door_goes_into_the_turn_at_work_once(self):
        """The owner, 2026-12-09: his line typed while the agent works is read at its next step ("it picks it up when it has a minute"). From the
        phone or the box's note door (waitroom.add, his) it waited for the chat's whole turn to end - only lines kept by take_line steered -
        and the agent finished the work he had told it to leave. It goes into the turn at work, once, and stands once as his."""
        import json, os, sys, tempfile
        from pathlib import Path
        from taskuary import agents, clipool, clis, general, session_artifacts
        fake = os.path.join(os.path.dirname(__file__), 'fake_stream_cli.py')
        s = MemoryStore(); tid = Factory(s).task(title='Vendor totals', kind='general', status='in_progress')
        conn = {'cmd': 'claude', 'args': ['-p', '--output-format', 'stream-json', '--verbose']}
        s.upsert_agent('claude', 'general', 'cli', json.dumps(conn)); s.set_setting('assistant_ai', 'cli:claude', 'owner')
        tmp = tempfile.mkdtemp()
        with mock.patch.dict(terminal.SESSIONS, {}, clear=True), mock.patch.object(clis, 'ADAPTERS', {}), \
             mock.patch.object(agents, 'connection_brains', lambda store, cfg=None: [('claude', conn)]), \
             mock.patch.object(agents, '_resolve_cmd', lambda name: [sys.executable, fake]), \
             mock.patch.object(session_artifacts, 'root', lambda: Path(tmp)), mock.patch.object(general, 'idle_for', lambda: 3600):
            try:
                general.take_line(s, tid, 'absorb:1 add up the vendor totals', wait=False)
                assert until(lambda: (t := general._live_of(tid)) is not None and t.can_steer() and clipool.is_live(f'general:{tid}')
                             and not general.waiting_lines(s, tid), 20), 'the first turn is at work'
                out = waitroom.add(s, tid, 'leave Payworth out', 'owner')
                assert until(lambda: not general.at_work(s, tid) and any(c['ActorType'] == general.ASSISTANT_TYPE for c in s.list_comments(tid, internal=True)), 30)
                said = [(c['ActorType'], c['Body']) for c in s.list_comments(tid, internal=True) if c['ActorType'] in (general.USER_TYPE, general.ASSISTANT_TYPE)]
            finally:
                for t in list(terminal.SESSIONS.values()):
                    try: t.close()
                    except Exception: pass
                general.answered(tid, every=True); clipool.close('')
        self.assertEqual(out['state'], 'steered', out)
        [reply] = [b for k, b in said if k == general.ASSISTANT_TYPE]
        self.assertEqual(reply.count('leave Payworth out'), 1, reply)
        self.assertEqual([b for k, b in said if k == general.USER_TYPE].count('leave Payworth out'), 1)
        self.assertEqual(s.waiting_notes(tid), [])


class DripTests(unittest.TestCase):
    def test_failed_second_insert_leaves_the_whole_list_safe_to_retry(self):
        s = MemoryStore(); tid = task(s)
        text = 'first edit\nsecond edit'
        with mock.patch.object(waitroom, 'deliver', return_value={'delivered': 0, 'state': 'working'}) as handoff:
            with mock.patch.object(s, 'add_waiting', side_effect=[mock.DEFAULT, RuntimeError('write failed')], wraps=s.add_waiting):
                with self.assertRaises(RuntimeError):
                    waitroom.add_many(s, tid, text, 'owner')
            handoff.assert_not_called()
            self.assertEqual(s.waiting_notes(tid), [])
            waitroom.add_many(s, tid, text, 'owner')
            handoff.assert_called_once()
            self.assertEqual([w['Note'] for w in s.waiting_notes(tid)], text.splitlines())

    def test_saved_list_survives_a_failed_handoff_without_resubmitting(self):
        s = MemoryStore(); tid = task(s)
        with mock.patch.object(waitroom, 'deliver', side_effect=RuntimeError('start failed')):
            out = waitroom.add_many(s, tid, 'first edit\nsecond edit', 'owner')
        self.assertEqual((out['queued'], out['delivered'], out['state']), (2, 0, 'held'))
        self.assertEqual([w['Note'] for w in s.waiting_notes(tid)], ['first edit', 'second edit'])
        t = FakeTerm(tid, idle=terminal.IDLE_WAITING + 5, tail=['Done.'])
        with mock.patch.dict(terminal.SESSIONS, {'a': t}, clear=True):
            for note in ('first edit', 'second edit'):
                self.assertEqual(waitroom.deliver(s, tid)['delivered'], 1)
                until(lambda: note in t.typed() and not t.typing, 5)
            self.assertEqual(waitroom.deliver(s, tid)['delivered'], 0)
        self.assertEqual(s.waiting_notes(tid), [])
        for note in ('first edit', 'second edit'):
            self.assertEqual(t.typed().count(note), 1)

    def test_a_pasted_list_becomes_notes_in_order_and_drips_one_per_stop(self):
        s = MemoryStore(); tid = task(s)
        t = FakeTerm(tid, idle=terminal.IDLE_WAITING + 5, tail=['Done.'])
        with mock.patch.dict(terminal.SESSIONS, {'a': t}, clear=True):
            out = waitroom.add_many(s, tid, '1. add the null check\n2) rename the flag\n- write the test\n\n   for the edge case\n', 'owner')
            until(lambda: '(1) add the null check' in t.typed())
            self.assertEqual((out['queued'], out['delivered'], out['left']), (3, 1, 2))
            typed = t.typed()
            self.assertIn('(1) add the null check', typed); self.assertNotIn('rename the flag', typed)
            self.assertIn('2 more notes wait behind this one', typed)               # told, so it does not go looking
            self.assertEqual([w['Note'] for w in s.waiting_notes(tid)], ['rename the flag', 'write the test for the edge case'])
            self.assertEqual(waitroom.tick(s), 0)                                   # its paste still going in: nothing typed over it
            until(lambda: not t.typing, 5)
            t.writes.clear(); t._idle = 3
            self.assertEqual(waitroom.tick(s), 0)                                   # working again: the rest wait
            t._idle = terminal.IDLE_WAITING + 5
            self.assertEqual(waitroom.tick(s), 1); until(lambda: '1 more note waits' in t.typed())      # next stop: exactly one more
            self.assertIn('(1) rename the flag', t.typed()); self.assertIn('1 more note waits', t.typed())
            self.assertEqual(len(s.waiting_notes(tid)), 1)

    def test_what_taskuary_tells_a_working_agent_goes_in_together_and_its_shared_closing_is_said_once(self):
        """The recorded flood, 2026-11-11: thirty messages came in on a coding task while its agent worked, each a note of Taskuary's with the
        same closing instructions - dripped one per stop they were thirty turns, and the agent said the same sentence thirty times."""
        from taskuary import ingest
        s = MemoryStore(); tid = task(s)
        t = FakeTerm(tid, idle=3, tail=['Working...'])
        said = [ingest.replan_turn({'body': f'flood {i} of 9', 'from_name': 'Gail Moreno', 'from_email': 'gail@northwind.example', 'channel': 'email'}) for i in range(1, 10)]
        with mock.patch.dict(terminal.SESSIONS, {'a': t}, clear=True):
            for x in said: waitroom.add(s, tid, x, 'router')
            waitroom.add(s, tid, 'and rename the flag', 'owner')                                       # ...his own queued note keeps its drip
            self.assertEqual(len(s.waiting_notes(tid)), 10); self.assertEqual(t.typed(), '')   # working: all of it waits
            t._idle = terminal.IDLE_WAITING + 5
            self.assertEqual(waitroom.tick(s), 9)
            # ...typed on a thread of its own: waited for by what is typed and the pane's own "typing", never by a clock (0.4 s was short on CI)
            until(lambda: 'flood 9 of 9' in t.typed() and not t.typing and len(s.waiting_notes(tid)) <= 1, 20)
            typed = t.typed()
            for i in range(1, 10): self.assertEqual(typed.count(f'flood {i} of 9'), 1)
            self.assertEqual([w['Note'] for w in s.waiting_notes(tid)], ['and rename the flag'])
            # ...and more than one message holds waits whole for the next stop: never cut
            big = [x for x in ({'WId': i, 'CreatedBy': 'router', 'Note': f'{"word " * 300}{i}\n\nA closing every note shares.'} for i in range(9))]
            fit = waitroom.together([], big)
            self.assertEqual(len(waitroom.together([{'Note': 'and the tax line?', 'CreatedBy': 'owner', 'line': 7}], big)), len(fit))      # ...behind a line he typed, too
            self.assertTrue(0 < len(fit) < 9); self.assertLessEqual(len(waitroom.batch(fit, remaining=9 - len(fit))), waitroom.MAX_BATCH - 1)

    def test_a_long_line_with_a_file_reaches_the_agent_whole(self):
        """He pastes a long log into a coding task's line and attaches a screenshot: the batch was cut at MAX_BATCH, so the file block at
        its end - the path the agent Reads - and the end of his words never reached the session. Nothing he typed is cut (together()
        already holds Taskuary's own notes to one message's worth; a pane types any length in frame-sized bites)."""
        from taskuary import general
        log = ' '.join(f'line {i}: export row skipped' for i in range(400))
        note = {'WId': None, 'line': 'l1', 'CreatedBy': 'owner', 'Note': general.with_files(log + ' - why?', ['/w/outputs/TQ-0001/header.png'])}
        said = waitroom.batch([note], waited=False)
        self.assertGreater(len(log), waitroom.MAX_BATCH)
        self.assertIn('export row skipped - why?', said); self.assertIn('/w/outputs/TQ-0001/header.png', said)

    def test_split_many_strips_bullets_and_joins_continuations(self):
        self.assertEqual(waitroom.split_many('• one\n* two\n3. three\n  still three\n\nfour'), ['one', 'two', 'three still three', 'four'])
        self.assertEqual(waitroom.split_many('  \n'), [])

    def test_bulk_endpoint(self):
        from fastapi.testclient import TestClient
        from taskuary import server
        s = MemoryStore(); tid = task(s)
        with mock.patch.object(server, 'store', s), mock.patch.dict(terminal.SESSIONS, {'a': FakeTerm(tid, idle=1)}, clear=True):
            c = TestClient(server.app)
            self.assertEqual(c.post(f'/api/tasks/{tid}/waitroom/bulk', json={'text': 'a\nb\nc'}).json()['queued'], 3)
            self.assertEqual(c.post(f'/api/tasks/{tid}/waitroom/bulk', json={'text': '  '}).status_code, 422)
            self.assertEqual(c.get('/api/tasks').json()['data'][0]['Waiting'], 3)


CLAUDE_BOX = '\r\n'.join(['Done - the export path is fixed.', '', '─' * 60, '❯ {}', '─' * 60, '  ⏵⏵ bypass permissions on (shift+tab to cycle)'])
CODEX_BOX = '\r\n'.join(['• Updated the import.', '', '› {}', '', '  ⏎ send   ⌃J newline   ⌃T transcript'])


class ScreenTerm(FakeTerm):
    """A parked session with a rendered screen and the owner's own keys (Term.keyed)."""
    def __init__(self, tid, box=CLAUDE_BOX, text=''):
        super().__init__(tid, idle=terminal.IDLE_WAITING + 5, tail=['Done.'])
        self.cols, self.rows, self.box, self.draft, self.keyed_at = 110, 32, box, '', 0.
        self.show(text)
    def show(self, text): self.screen = self.box.format(text)
    def scrollback(self): return self.screen
    def keyed(self, s): terminal.Term.keyed(self, s)


class OwnerTypingTests(unittest.TestCase):
    """2026-11-02: the owner typed in the box while the agent worked; it stopped, and a queued note went in mid-sentence -
    "also if you cl" + the note + "ick" arrived as one garbled prompt."""
    def test_the_keys_are_replayed_as_the_line_the_owner_has_not_sent(self):
        t = ScreenTerm(1)
        t.keyed('also if you clx\x7f'); self.assertEqual(t.draft, 'also if you cl')
        t.keyed('\x1b[D\x1b[C'); self.assertEqual(t.draft, 'also if you cl', 'arrows change no letters')
        t.keyed('\x1b[200~two\r\nlines\x1b[201~'); self.assertEqual(t.draft, 'also if you cltwo lines', 'a pasted newline is not Enter')
        t.keyed('\r'); self.assertEqual(t.draft, '', 'Enter sent it')
        t.keyed('abc\x15'); self.assertEqual(t.draft, '', '^U cleared it')

    def test_the_box_is_read_off_the_screen_for_claude_and_codex(self):
        for box in (CLAUDE_BOX, CODEX_BOX):
            self.assertEqual(terminal.box_text(ScreenTerm(1, box, 'also if you cl')), 'also if you cl')
            self.assertEqual(terminal.box_text(ScreenTerm(1, box)), '')
        self.assertIsNone(terminal.box_text(FakeTerm(1)), 'no screen to read')

    def test_drafting_needs_the_owners_keys_and_the_screen_to_agree(self):
        t = ScreenTerm(1, text='Try "fix the lint errors"')
        self.assertFalse(terminal.owner_drafting(t), "a CLI's placeholder is not the owner typing")
        t.keyed('also if you cl'); t.show('also if you cl')
        self.assertTrue(terminal.owner_drafting(t))
        t.show(''); self.assertFalse(terminal.owner_drafting(t), 'the box is empty - sent or cleared')
        t.show('Try "fix the lint errors"'); t.keyed_at = time.time() - terminal.DRAFT_FRESH - 1
        self.assertFalse(terminal.owner_drafting(t), 'cleared some way the keys did not show, long ago: not held forever')

    def test_a_note_waits_while_the_owner_types_and_goes_in_once_they_send(self):
        s = MemoryStore(); tid = task(s)
        t = ScreenTerm(tid)
        t.keyed('also if you cl'); t.show('also if you cl')
        with mock.patch.dict(terminal.SESSIONS, {'a': t}, clear=True):
            out = waitroom.add(s, tid, 'Erin wrote again: the download goes to the local computer', 'router')
            for _ in range(3): self.assertEqual(waitroom.tick(s), 0)
            self.assertEqual((out['delivered'], out['state']), (0, 'owner_typing'))
            self.assertTrue(stays(lambda: t.writes == []), 'nothing typed into the half-written line')
            self.assertEqual(len(s.waiting_notes(tid)), 1, 'it keeps its place')
            t.keyed('ick\r'); t.show('')                          # the owner sent their own line
            self.assertEqual(waitroom.tick(s), 1)
            until(lambda: 'Erin wrote again' in t.typed())
        self.assertIn('Erin wrote again', t.typed()); self.assertNotIn('also if you', t.typed())

    def test_a_relayed_message_to_a_parked_agent_waits_while_the_owner_types(self):
        s = MemoryStore(); tid = task(s)
        t = ScreenTerm(tid)
        t.keyed('also if you cl'); t.show('also if you cl')
        with mock.patch.dict(terminal.SESSIONS, {'a': t}, clear=True):
            self.assertTrue(terminal.say_to_task(s, tid, {'FromName': 'Erin Blake', 'Channel': 'whatsapp', 'BodyText': 'use the shared folder'}))
            self.assertTrue(stays(lambda: t.writes == []))
            self.assertEqual([n['Note'][:19] for n in s.waiting_notes(tid)], ['Erin Blake answered'])
            self.assertTrue(any('until you send what you are typing' in c['Body'] for c in s.list_comments(tid)))


def test_notes_kept_by_the_version_before_are_read_and_delivered_as_they_were(tmp_path):
    import sqlite3
    from taskuary.store import SQLiteStore
    db = str(tmp_path / 'old.db'); cx = sqlite3.connect(db)
    cx.execute('CREATE TABLE waitroom (WId INTEGER PRIMARY KEY, TaskId INTEGER, Note TEXT, CreatedBy TEXT, CreatedAt TEXT, DeliveredAt TEXT, How TEXT, Files TEXT)')
    cx.executemany('INSERT INTO waitroom (TaskId, Note, CreatedBy, CreatedAt, DeliveredAt, How) VALUES (1,?,?,?,?,?)',
                   [('use main', 'owner', '2026-12-01 09:00:00', '2026-12-01 09:01:00', 'typed'), ('then run the tests', 'owner', '2026-12-01 09:02:00', None, None)])
    cx.commit(); cx.close()
    s = SQLiteStore(db); tid = s.create_task({'Title': 'Ledger rounding', 'Kind': 'coding', 'Status': 'in_progress'}, 'owner'); assert tid == 1
    assert [(n['Note'], n['Forward']) for n in s.waitroom(tid)] == [('use main', None), ('then run the tests', None)] and [n['Note'] for n in s.waiting_notes(tid)] == ['then run the tests']
    typed, t = [], mock.Mock(spec=['sid', 'alive', 'mode', 'draft', 'task_id'], sid='run1', alive=True, mode='auto', draft='', task_id=tid)
    with mock.patch.object(waitroom, 'state', return_value=('parked', t)), mock.patch.object(waitroom, 'full_on_stranger', return_value=False), \
         mock.patch('taskuary.terminal.owner_drafting', return_value=False), mock.patch('taskuary.terminal.tell', lambda x, text, done=None: (typed.append(text), done and done('typed into'), 'typed into')[2]):
        assert waitroom.deliver(s, tid)['delivered'] == 1
    assert 'then run the tests' in typed[0] and 'use main' not in typed[0] and not s.waiting_notes(tid)
    s.close(); s = SQLiteStore(db); assert len(s.waitroom(tid)) == 2; s.close()          # ...opened again, it is widened once


class ApiTests(unittest.TestCase):
    def test_round_trip(self):
        from fastapi.testclient import TestClient
        from taskuary import server
        s = MemoryStore(); tid = task(s)
        with mock.patch.object(server, 'store', s), mock.patch.dict(terminal.SESSIONS, {'a': FakeTerm(tid, idle=1)}, clear=True):
            c = TestClient(server.app)
            self.assertEqual(c.post(f'/api/tasks/{tid}/waitroom', json={'text': ''}).status_code, 422)
            r = c.post(f'/api/tasks/{tid}/waitroom', json={'text': 'check the other repo too'}).json()
            self.assertEqual(r['state'], 'working')
            got = c.get(f'/api/tasks/{tid}/waitroom').json()
            self.assertEqual((len(got['data']), got['state']), (1, 'working'))
            self.assertEqual(c.get('/api/tasks').json()['data'][0]['Waiting'], 1)
            c.delete(f"/api/tasks/{tid}/waitroom/{r['wid']}")
            self.assertEqual(c.get('/api/tasks').json()['data'][0]['Waiting'], 0)
            self.assertEqual(c.get('/api/tasks/9999/waitroom').status_code, 404)

    def test_live_runs_say_when_a_parked_agent_is_asking(self):
        """The hand-raise notification reads this: a session quiet past IDLE_WAITING whose own reading
        is 'asking' (terminal.worker_fields) is asking; one still printing is neither, and the words on
        the tail alone never are (2026-10-11)."""
        from fastapi.testclient import TestClient
        from taskuary import server
        s = MemoryStore(); tid = task(s)
        asking = FakeTerm(tid, idle=terminal.IDLE_WAITING + 3, tail=['Which repo should I use?'])
        asking.cwd, asking.agent, asking.label, asking.started, asking.sid = 'x', 'coding', 'coding', '', 'a'
        state = {'state': None}
        def info(tail=0): return {'sid': 'a', 'taskId': tid, 'alive': True, 'idle': asking._idle, 'files': [], 'agent': 'coding', 'label': 'coding',
                                  'started': '', 'tail': asking.tail(tail), **state}
        asking.info = info
        with mock.patch.object(server, 'store', s), mock.patch.dict(terminal.SESSIONS, {'a': asking}, clear=True):
            rows = TestClient(server.app).get('/api/runs/live').json()['data']
            self.assertEqual((rows[0]['asking'], rows[0]['state']), (False, 'parked'))             # a "?" on the tail is not a question
            state['state'] = 'asking'
            rows = TestClient(server.app).get('/api/runs/live').json()['data']
            self.assertEqual((rows[0]['asking'], rows[0]['Title']), (True, 'PTO import'))
            asking._idle = 2
            self.assertFalse(TestClient(server.app).get('/api/runs/live').json()['data'][0]['asking'])


if __name__ == '__main__': unittest.main()


def test_send_now_is_his_press_and_says_true_whether_it_went(monkeypatch):
    "Send now said ok over a press that moved nothing (2026-12-01: pressed again and again until one went); his press skips the typing guess."
    from fastapi.testclient import TestClient
    from taskuary import server, conversation, waitroom
    seen = []
    monkeypatch.setattr(conversation, 'items', lambda store, tid: {'now': True})
    monkeypatch.setattr(waitroom, 'deliver', lambda store, tid, pressed=False: seen.append(pressed) or {'delivered': 0, 'state': 'owner_typing'})
    out = TestClient(server.app).post('/api/tasks/1/waiting/now').json()
    assert seen == [True] and out['ok'] is False and out['why']
    monkeypatch.setattr(waitroom, 'deliver', lambda store, tid, pressed=False: {'delivered': 1, 'state': 'working'})
    assert TestClient(server.app).post('/api/tasks/1/waiting/now').json()['ok'] is True
