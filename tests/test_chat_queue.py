"""A question asked while the assistant is answering must be answered, not thrown away.

THREE things can be speaking into one chat session: the chat itself, the xterm composer over
the same conversation, and the waiting room delivering queued notes on its own thread. Whoever
got there first held a lock, and the newcomer was refused - "the assistant is already working" -
which, before a failed run said anything at all, reached the owner as pure silence. Two messages
answered, the third one gone (the wall, 2026-08-31).

A person who asks a second question mid-sentence expects to be answered next. So it queues.
"""
import json
import threading
import time
import unittest
from unittest import mock

from taskuary import general
from taskuary.store import MemoryStore
from tests.waiting import until


def _session(s, tid, reply='ok', delay=0.0):
    """A session whose brain takes `delay` seconds to answer; `sess.thinking` is set once it has been asked."""
    sess = general.GeneralSession(s, tid)
    sess.pick, sess.provider, sess.model = 'cli:claude', 'coding', ''
    sess.thinking = threading.Event()
    def brain(system, user, **kw):
        sess.thinking.set()
        time.sleep(delay)                              # the sleep is the point: a brain slow enough that a line arrives mid-answer
        return reply
    return sess, mock.patch.object(general.llm_mod, 'build_llm', return_value=brain)


class TakingTurnsTests(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore()
        self.tid = self.s.create_task({'Title': 'chat', 'Kind': 'general'}, 'o')

    def test_a_question_asked_mid_answer_is_answered_next(self):
        sess, patched = _session(self.s, self.tid, 'answered', delay=0.6)
        got = []
        with patched:
            first = threading.Thread(target=lambda: got.append(sess.send_prompt('one')))
            first.start()
            self.assertTrue(sess.thinking.wait(10))        # ...while it is still thinking
            got.append(sess.send_prompt('two'))
            first.join(10)
        self.assertEqual(got, ['answered', 'answered'])          # both, not one and a shrug
        said = [c['Body'] for c in general.chat_rows(self.s, self.tid)]
        self.assertEqual(said.count('one') + said.count('two'), 2)

    def test_lines_typed_while_it_works_are_one_turn(self):
        """The owner, 2026-11-05: several lines typed during a turn are read together - the model decides if a later one clarifies."""
        sess, patched = _session(self.s, self.tid, 'answered', delay=0.8)
        got, prompts = [], []
        with patched, mock.patch.object(general.llm_mod, 'build_llm', return_value=lambda system, user, **kw: (prompts.append(f'{system} {user}'), time.sleep(0.8), 'answered')[-1]):   # the sleep is the point: a slow brain
            first = threading.Thread(target=lambda: got.append(sess.send_prompt('one')))
            first.start()
            # ...each line once the state it is about holds, never after a fixed sleep (a slow CI runner sent "two" before "one" was at work)
            until(lambda: bool(prompts))
            more = []
            for n, w in enumerate(('two', 'actually three'), 1):
                more.append(t := threading.Thread(target=lambda w=w: got.append(sess.send_prompt(w)))); t.start()
                until(lambda n=n: len(general.waiting_lines(self.s, self.tid)) >= n)
            for t in [first, *more]: t.join(15)
        self.assertEqual(sorted(got), ['', 'answered', 'answered'], 'two turns: the first, and one for both lines behind it')
        users = [c['Body'] for c in general.chat_rows(self.s, self.tid) if c['ActorType'] == general.USER_TYPE]
        self.assertEqual(users, ['one', 'two', 'actually three'])
        self.assertTrue(any('two' in p and 'actually three' in p for p in prompts[1:]), 'both lines in the one turn behind it')

    def test_news_a_turn_has_overtaken_is_not_a_turn_of_its_own(self):
        """Recorded on the real CLI (the browser audit, 2026-11-15): he typed a line while the saved sign-in was going in; his line's turn
        worked the signed-in page, and Taskuary's "Signed in to <site> - continue." queued behind it made the agent answer a second time
        ("You were already signed in ... I finished last time"). News of a moment a turn has ended after is said by that turn: once."""
        sess, patched = _session(self.s, self.tid, 'answered', delay=0.6)
        calls, got = [], []
        with mock.patch.object(general.llm_mod, 'build_llm', return_value=lambda system, user, **kw: (calls.append(user), time.sleep(0.6), 'answered')[-1]):   # the sleep is the point: a slow brain
            his = threading.Thread(target=lambda: got.append(sess.send_prompt('list the invoices')))
            his.start(); self.assertTrue(until(lambda: calls))
            got.append(sess.send_prompt('Signed in to portal.example - continue.', as_owner=False, since=time.time()))   # the sign-in went in mid-turn
            his.join(10)
            self.assertEqual(sorted(got), ['', 'answered'], 'his turn answers; the news behind it is no turn of its own')
            self.assertEqual(len(calls), 1)
            # ...and news with no turn ended after it is said, as before
            self.assertEqual(sess.send_prompt('Signed in to portal.example - continue.', as_owner=False, since=time.time()), 'answered')
            self.assertEqual(len(calls), 2)

    def test_the_third_one_lands_too(self):
        """The exact report: two answered, the third silent."""
        sess, patched = _session(self.s, self.tid, 'answered', delay=0.3)
        with patched:
            for text in ('hi', 'you still there', 'the thing we were discussing'):
                self.assertEqual(sess.send_prompt(text), 'answered')
        users = [c['Body'] for c in general.chat_rows(self.s, self.tid) if c['ActorType'] == general.USER_TYPE]
        self.assertEqual(users, ['hi', 'you still there', 'the thing we were discussing'])

    def test_a_browser_that_gives_up_stops_waiting(self):
        """Cancelled while queued: it returns, it does not sit on the thread for four minutes."""
        sess, _ = _session(self.s, self.tid)
        cancel, answer, answered = threading.Event(), threading.Event(), []
        def brain(system, user, **kw): sess.thinking.set(); answer.wait(10); answered.append(user); return 'answered'   # a turn held until the test lets it end
        try:
            with mock.patch.object(general.llm_mod, 'build_llm', return_value=brain):
                threading.Thread(target=lambda: sess.send_prompt('one'), daemon=True).start()
                self.assertTrue(sess.thinking.wait(10))
                cancel.set()
                with self.assertRaises(RuntimeError):
                    sess.send_prompt('two', cancel=cancel)
                self.assertEqual(answered, [], 'it gave up while the turn ahead still ran - never waited it out')
        finally: answer.set()

    def test_a_long_answer_never_fails_the_one_behind_it(self):
        """The owner, 2026-11-05: talking to the agent while it works. A message waited 240 s behind a long turn and then failed "something
        is stuck"; it waits the turn out now, however long - here past the old limit, made small."""
        self.assertIsNone(general.WAIT_TURN)
        sess, patched = _session(self.s, self.tid, 'answered', delay=1.0)
        with patched:
            threading.Thread(target=lambda: sess.send_prompt('one'), daemon=True).start()
            self.assertTrue(sess.thinking.wait(10))
            self.assertEqual(sess.send_prompt('two'), 'answered')
        self.assertIn('two', [c['Body'] for c in general.chat_rows(self.s, self.tid)])

    def test_a_session_that_ends_under_a_waiting_message_says_so(self):
        "...and it does not wait forever on a session that is gone: the 'has ended' road starts a fresh one (server.assistant_stream)."
        sess, patched = _session(self.s, self.tid, 'answered', delay=1.0)
        with patched:
            threading.Thread(target=lambda: sess.send_prompt('one'), daemon=True).start()
            self.assertTrue(sess.thinking.wait(10))
            threading.Timer(0.3, lambda: setattr(sess, 'alive', False)).start()
            with self.assertRaises(RuntimeError) as e: sess.send_prompt('two')
        self.assertIn('has ended', str(e.exception))

    def test_the_lock_is_given_back_when_the_brain_fails(self):
        """A failed answer must not wedge the conversation shut."""
        sess = general.GeneralSession(self.s, self.tid)
        sess.pick, sess.provider = 'cli:claude', 'coding'
        with mock.patch.object(general.llm_mod, 'build_llm', return_value=mock.Mock(side_effect=RuntimeError('boom'))):
            with self.assertRaises(RuntimeError): sess.send_prompt('one')
        self.assertTrue(sess._lock.acquire(blocking=False)); sess._lock.release()       # the floor is free...
        # ...and the session that failed is closing (_end_soon): the next line goes to a fresh one, as every door sends it (say_line)
        with self.assertRaises(general.Ended): sess.send_prompt('two')
        sess = general.GeneralSession(self.s, self.tid); sess.pick, sess.provider = 'cli:claude', 'coding'
        with mock.patch.object(general.llm_mod, 'build_llm', return_value=lambda *a, **k: 'fine'):
            self.assertEqual(sess.send_prompt('two'), 'fine')


class WalkingAwayIsNotStoppingTests(unittest.TestCase):
    """Closing the stream used to kill the run. Leaving the Board tab, pressing refresh, or any
    remount of the pane therefore ended an answer that was seconds from done - and because the
    reply is only filed when the run finishes, it was lost. The chat looked as though it had
    ignored the question (the owner's log, 2026-08-31: a stream at 16:55:32, the pane remounting
    at 16:55:40, no reply ever)."""
    def setUp(self):
        self.s = MemoryStore()
        self.tid = self.s.create_task({'Title': 'chat', 'Kind': 'general'}, 'o')

    def test_a_run_nobody_is_watching_still_files_its_answer(self):
        sess, patched = _session(self.s, self.tid, 'the answer', delay=0.4)
        with patched:
            done = threading.Event()
            threading.Thread(target=lambda: (sess.send_prompt('ask'), done.set()), daemon=True).start()
            done.wait(10)
        said = [c['Body'] for c in general.chat_rows(self.s, self.tid) if c['ActorType'] == general.ASSISTANT_TYPE]
        self.assertEqual(said, ['the answer'])

    def test_stop_is_the_only_thing_that_stops_it(self):
        sess, patched = _session(self.s, self.tid, 'answered', delay=1.0)
        self.assertFalse(sess.stop())                    # nothing running: nothing to stop
        with patched:
            threading.Thread(target=lambda: sess.send_prompt('ask'), daemon=True).start()
            self.assertTrue(sess.thinking.wait(10))
            self.assertTrue(sess.stop())                 # ...and mid-answer it stops that answer
            self.assertTrue(sess._cancel is None or sess._cancel.is_set())

    def test_the_stop_switch_is_put_away_afterwards(self):
        sess, patched = _session(self.s, self.tid, 'answered')
        with patched: sess.send_prompt('ask')
        self.assertIsNone(sess._cancel)
        self.assertFalse(sess.stop())

    def test_the_endpoint_says_when_there_was_nothing_to_stop(self):
        from fastapi.testclient import TestClient
        from taskuary import server
        c = TestClient(server.app)
        tid = c.post('/api/tasks', json={'Title': 'chat', 'Kind': 'general'}).json()['taskId']
        self.assertEqual(c.post(f'/api/tasks/{tid}/assistant/cancel').json(), {'stopped': False})


class OneConversationNotTwentyTests(unittest.TestCase):
    """Every turn used to be a brand-new `claude -p` with the whole transcript typed into it
    again: slower, dearer, and silently forgetful once the conversation outgrew MAX_CONTEXT.
    run_cli has always taken a `resume`, and nothing ever passed one."""
    def setUp(self):
        self.s = MemoryStore()
        self.tid = self.s.create_task({'Title': 'chat', 'Kind': 'general'}, 'o')
        self.sess = general.GeneralSession(self.s, self.tid)
        self.sess.pick, self.sess.provider = 'cli:claude', 'coding'
        self.s.upsert_agent('claude', 'general', 'cli', json.dumps({'cmd': 'claude'}))     # the CLI the pick names - none, and nothing resumes

    def _brain(self, sid='sess-1', fail_on_resume=False):
        seen = []
        def brain(system, user, **kw):
            seen.append({'system': system, 'user': user, 'resume': brain.session_id})
            if fail_on_resume and brain.session_id: raise RuntimeError('no conversation found to resume')
            brain.session_id = sid
            return 'answered'
        brain.session_id = None
        return brain, seen

    def _run(self, texts, brain):
        made = []
        def build(store, pick=None, model=None, trace=None, cancel=None, resume=None, **kwargs):
            brain.session_id = resume
            made.append(resume)
            return brain
        with mock.patch.object(general.llm_mod, 'build_llm', side_effect=build):
            for t in texts: self.sess.send_prompt(t)
        return made

    def test_the_second_turn_resumes_the_first(self):
        brain, seen = self._brain()
        made = self._run(['one', 'two', 'three'], brain)
        self.assertEqual(made, [None, 'sess-1', 'sess-1'])          # started once, continued twice

    def test_a_resumed_turn_says_only_the_new_turn(self):
        brain, seen = self._brain()
        self._run(['tell me about the wall', 'and what about the chat'], brain)
        self.assertIn('CONVERSATION', seen[0]['user'])               # the first says everything
        self.assertNotIn('CONVERSATION', seen[1]['user'])            # the second only the new turn
        self.assertIn('and what about the chat', seen[1]['user'])
        self.assertNotIn('tell me about the wall', seen[1]['user'], 'what the conversation has is not told again')

    def test_a_memory_line_changed_mid_conversation_leads_its_next_turn_whichever_session_picks_it_up(self):
        """The real CLI, 2026-11-14: an agent drafted "laptop faults go to Marcus"; the owner then told the Assistant Marcus had moved and
        they go to Omar; asked only to shorten the reply, the agent wrote Marcus again. Its conversation was picked up by another session
        object (the quick agent's, by the full agent - as after any restart), which knew nothing of what it had been told: the system was
        written afresh, the changed line swapped in silently among fifteen. Now the conversation keeps the system it began with, and its
        next turn opens on the new line and on the one taken back."""
        from taskuary import memory
        self.s.update_task(self.tid, {'Title': 'Laptop fault for Paula', 'Summary': 'Paula asks who fixes laptop faults'}, 'o')
        memory.remember(self.s, 'Laptop and badge faults go to Marcus Reed', 'laptop and badge faults')
        memory.remember(self.s, 'You batch expense approvals on Monday mornings')
        brain, seen = self._brain()
        self._run(['draft the reply'], brain)
        self.assertIn('faults go to Marcus Reed', seen[0]['system'])
        memory.remember(self.s, 'Marcus Reed moved to security: laptop and badge faults go to Omar Keller now', 'laptop and badge faults')
        self.sess = general.GeneralSession(self.s, self.tid)                 # ...another object picks the conversation up
        self.sess.pick, self.sess.provider, self.sess.cli_sid = 'cli:claude', 'coding', 'sess-1'
        self.sess._remember_session(); self.assertIsNone(self.sess.frozen)
        self._run(['make it half as long', 'and warmer'], brain)
        self.assertEqual([x['resume'] for x in seen], [None, 'sess-1', 'sess-1'])
        self.assertEqual(seen[1]['system'], seen[0]['system'], 'the instructions it began with, byte for byte')
        said = seen[1]['user']
        self.assertTrue(said.startswith(general.UPDATED), said[:200])
        self.assertIn('faults go to Omar Keller now', said)
        self.assertIn(general.UNLEARNED + '\n- Laptop and badge faults go to Marcus Reed', said, 'and the line taken back, named as taken back')
        self.assertNotIn('expense approvals', said, 'only what changed: the lines it knows are not said again')
        self.assertEqual(seen[2]['system'], seen[0]['system']); self.assertNotIn(general.UPDATED, seen[2]['user'], 'said once')
        # ...a conversation begun before any record was kept (an upgrade) is told all that holds now, once - never a silent swap
        self.s.save_frozen(self.tid, None)
        self.sess = general.GeneralSession(self.s, self.tid)
        self.sess.pick, self.sess.provider, self.sess.cli_sid = 'cli:claude', 'coding', 'sess-1'
        self.sess._remember_session()
        self._run(['and shorter', 'thanks'], brain)
        self.assertTrue(seen[3]['user'].startswith(general.UPDATED)); self.assertIn('faults go to Omar Keller now', seen[3]['user'])
        self.assertNotIn(general.UPDATED, seen[4]['user']); self.assertEqual(seen[3]['system'], seen[4]['system'])
        del seen[3:]
        # ...and a line the owner Forgets is taken back the same way, with nothing new beside it
        memory.mark(self.s, 'You batch expense approvals on Monday mornings', 'forget')
        self._run(['thanks'], brain)
        self.assertIn('- You batch expense approvals on Monday mornings', seen[3]['user'].split(general.UNLEARNED)[1])
        self.assertNotIn('Marcus', seen[3]['user'], 'the one it was already told is taken back is not said again')
        # The same words can become true again, and be withdrawn again, in the kept conversation.
        fact = 'You batch expense approvals on Monday mornings'
        memory.remember(self.s, fact)
        self._run(['continue', 'thanks'], brain)
        self.assertIn('- ' + fact, seen[4]['user'])
        self.assertNotIn(general.UNLEARNED, seen[4]['user'])
        self.assertNotIn(fact, seen[5]['user'])
        memory.mark(self.s, fact, 'forget')
        self._run(['continue'], brain)
        self.assertIn(general.UNLEARNED + '\n- ' + fact, seen[6]['user'])

    def test_restored_memory_waits_until_selected_again(self):
        from taskuary import memory
        fact = 'Route copper invoices to Alex'
        brain, seen = self._brain()
        def select(title):
            self.s.update_task(self.tid, {'Title': title, 'Summary': ''}, 'o')
        with mock.patch('taskuary.textsim.rank', return_value=None):
            select('Copper invoices')
            row = memory.remember(self.s, fact, about='alex@example.test')
            self._run(['draft'], brain)
            self.assertIn(fact, seen[0]['system'])
            memory.mark(self.s, row['key'], 'forget')
            self._run(['continue'], brain)
            self.assertIn(general.UNLEARNED + '\n- ' + fact, seen[1]['user'])
            select('Office supplies')
            memory.remember(self.s, fact, about='alex@example.test')
            self._run(['continue'], brain)
            self.assertNotIn(fact, seen[2]['user'])
            select('Copper invoices')
            self._run(['continue', 'thanks'], brain)
            self.assertIn(fact, seen[3]['user'])
            self.assertNotIn(general.UNLEARNED, seen[3]['user'])
            self.assertNotIn(fact, seen[4]['user'])

    def test_a_line_the_selection_left_out_is_never_told_as_taken_back(self):
        """The walk, 2026-12-16: every kept conversation was told the people on its task and his signature were "no longer true" - lines that
        were never memory rows, or that this turn's selection merely left out. Only a stored take-back is told, and never one said again since."""
        from taskuary import memory
        s = MemoryStore()
        block = general.LEARNED_HEAD + ':\n- address gail@vendor.example (mailed)\n- Best, Alex'
        self.assertEqual(general.unlearned(s, ('h', 's', {block})), '', 'lines nobody took back were told as no longer true')
        a = memory.remember(s, 'Payworth invoices go to Erin Blake', subject='payworth invoices')
        told = {general.LEARNED_HEAD + ':\n' + memory.said_line(memory.rows(s)[-1], True)}
        memory.mark(s, a['key'], 'forget')
        self.assertIn('Erin Blake', general.unlearned(s, ('h', 's', told)), 'his Forget was not told')
        memory.remember(s, 'Payworth invoices go to Erin Blake', subject='payworth invoices')        # ...said again: live once more
        self.assertNotIn('Erin Blake', general.unlearned(s, ('h', 's', told)))

    def test_a_cli_that_cannot_resume_starts_over_rather_than_failing(self):
        """Its history was cleared, or the id aged out: say the whole thing again, once."""
        brain, seen = self._brain(fail_on_resume=True)
        made = self._run(['one'], brain)
        self.sess.cli_sid = 'gone'
        with mock.patch.object(general.llm_mod, 'build_llm',
                               side_effect=lambda store, **kw: (setattr(brain, 'session_id', kw.get('resume')), brain)[1]):
            self.assertEqual(self.sess.send_prompt('two'), 'answered')
        self.assertIn('CONVERSATION', seen[-1]['user'])              # the full transcript, again
        self.assertEqual(self.sess.cli_sid, 'sess-1')                # ...and a new conversation to continue


class AFinishedSessionTests(unittest.TestCase):
    def test_an_ended_session_stops_occupying_its_task(self):
        s = MemoryStore()
        tid = s.create_task({'Title': 'chat', 'Kind': 'general'}, 'o')
        with mock.patch.object(general, 'provider_options', return_value=[{'pick': 'cli:claude', 'label': 'coding', 'model': ''}]):
            first = general.start_session(s, tid)
            first.close()
            second = general.start_session(s, tid)
        self.assertIsNot(first, second)                    # a new one, not "already has a session"
        self.assertTrue(second.alive)

    def test_dropping_finished_sessions_leaves_the_live_one_alone(self):
        from taskuary import terminal
        s = MemoryStore()
        tid = s.create_task({'Title': 'chat', 'Kind': 'general'}, 'o')
        with mock.patch.object(general, 'provider_options', return_value=[{'pick': 'cli:claude', 'label': 'coding', 'model': ''}]):
            live = general.start_session(s, tid)
        self.assertEqual(general.drop_session(tid), 0)
        self.assertIn(live.sid, terminal.SESSIONS)
        live.close()
        self.assertEqual(general.drop_session(tid), 1)
        self.assertNotIn(live.sid, terminal.SESSIONS)


if __name__ == '__main__':
    unittest.main()


def test_a_moved_clock_is_said_as_the_time_never_as_a_change_to_its_instructions():
    """The agent audit, 2026-11-22: every turn of a kept conversation opened with "these replace what your instructions said" only because the
    time had moved. The clock is the turn's fact: said plainly when it moved, never under the update header, never when it did not."""
    class S: frozen = None
    s = S()
    general.freeze(s, 'HEAD', ['A rule', 'TODAY: Sunday, 1:00 AM'], kept=False)
    _, said = general.freeze(s, 'HEAD', ['A rule', 'TODAY: Sunday, 1:30 AM'], kept=True)
    assert said == 'TODAY: Sunday, 1:30 AM' and general.UPDATED not in said
    assert general.freeze(s, 'HEAD', ['A rule', 'TODAY: Sunday, 1:30 AM'], kept=True)[1] == ''
    _, said = general.freeze(s, 'HEAD', ['A new rule', 'TODAY: Sunday, 1:31 AM'], kept=True)
    assert said.startswith(general.UPDATED) and said.endswith('TODAY: Sunday, 1:31 AM')
