"""One shared worker status model, fed by explicit events, consumed by every surface (PW-222, PW-226, PW-227, PW-137, PW-139, PW-141).

A session's status was read off its screen: a bare prompt meant "stopped and waiting on you", a
quiet terminal meant a question, and every consumer disagreed with the next. Now a worker's state
is derived from explicit, persisted events - Working, Input needed (with the unanswered question),
Approval needed (with the specific pending action), Finished (an explicit result), Failed,
Disconnected, Stopped - keyed by task, run and request id, deduplicated, with stale events from an
old run rejected. A response ending is not a finish: without an explicit result or question the
state is unknown, never a guessed hand raise. An answer is bound to the exact outstanding request
and run: delivered once, refused when resolved or when the run changed, and recorded with its
delivery outcome - queued, delivered or failed - in the task's discussion, never "told the agent"
from HTTP success alone.
"""
import json, threading, unittest
from types import SimpleNamespace
from unittest import mock
from fastapi.testclient import TestClient

from taskuary import hooks, server, terminal as term, workerstate as ws
from taskuary.store import MemoryStore
from taskuary.testing import Factory


def live(tid, sid='run1', cwd=r'C:\code\repo', agent='coding', argv=('claude',)):
    typed = []
    s = SimpleNamespace(sid=sid, alive=True, task_id=tid, cwd=cwd, agent=agent, label=agent, argv=list(argv), last=1.0, ext_id='',
                        started='2026-09-06 09:00:00', typed=typed, files=lambda: [], tail=lambda n=3: [], idle=lambda: 0.0,
                        witness=SimpleNamespace(note=lambda n: None), store=None)
    return s




def typing(sink):
    "terminal.type_into, typed and entered at once: what was typed goes to `sink(session, text)`."
    def into(t, text, done=None, **_):
        sink(t, text)
        if done: done(True)
    return into

def answer(store, tid, rid, text, actor='owner', **kw):
    "His answer to request `rid` as a screen gives it: by the name of that one asking."
    q = next((e for e in reversed(store.worker_events(tid)) if e['RequestId'] == rid and e['Kind'] in ws.REQUESTS), None)
    return ws.answer(store, tid, rid, text, actor, **{'target': q and ws.ask_id(q), **kw})


class Base(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore(); self.fx = Factory(self.s)
        self._sessions = dict(term.SESSIONS); term.SESSIONS.clear()
        self.tid = self.fx.task(title='Fix the cron', kind='coding')
    def tearDown(self): term.SESSIONS.clear(); term.SESSIONS.update(self._sessions)


class EventModelTests(Base):
    def test_events_persist_and_the_state_is_derived_from_them(self):
        term.SESSIONS['run1'] = live(self.tid)
        ws.record(self.s, self.tid, 'run1', 'working', source='hook', event_id='e1')
        self.assertEqual(ws.status(self.s, self.tid)['state'], 'working')
        ws.record(self.s, self.tid, 'run1', 'input_needed', request_id='q1', text='Which environment: staging or prod?', choices=['staging', 'prod'], event_id='e2')
        st = ws.status(self.s, self.tid)
        self.assertEqual(st['state'], 'input_needed'); self.assertEqual(st['requests'][0]['request_id'], 'q1')
        self.assertEqual(st['requests'][0]['choices'], ['staging', 'prod']); self.assertIn('staging or prod', st['requests'][0]['text'])
        ws.record(self.s, self.tid, 'run1', 'approval_needed', request_id='p1', text='Run `alembic upgrade head`?', event_id='e3')
        st = ws.status(self.s, self.tid)
        self.assertEqual(st['state'], 'approval_needed')                          # an approval outranks a question: it blocks harder
        self.assertEqual([r['request_id'] for r in st['requests']], ['q1', 'p1'])

    def test_a_response_ending_is_not_a_finish(self):
        term.SESSIONS['run1'] = live(self.tid)
        ws.record(self.s, self.tid, 'run1', 'working', event_id='e1')
        ws.record(self.s, self.tid, 'run1', 'turn_end', text='I looked at the cron config.', event_id='e2')
        st = ws.status(self.s, self.tid)
        self.assertEqual(st['state'], 'unknown'); self.assertNotIn('finished', st['state'])
        self.assertEqual(st['result'], None)
        ws.record(self.s, self.tid, 'run1', 'finished', text='Fixed: the cron ran under the wrong user.', event_id='e3')
        st = ws.status(self.s, self.tid)
        self.assertEqual(st['state'], 'finished'); self.assertIn('wrong user', st['result'])
        self.assertEqual(self.s.get_task(self.tid)['Status'], 'open')             # Finished closes nothing by itself (PW-222)

    def test_failures_disconnections_and_owner_stops_are_never_completion(self):
        for kind in ('failed', 'disconnected', 'stopped'):
            tid = self.fx.task(title=kind, kind='coding'); term.SESSIONS[f's-{kind}'] = live(tid, sid=f's-{kind}')
            ws.record(self.s, tid, f's-{kind}', 'working', event_id=f'{kind}-1')
            ws.record(self.s, tid, f's-{kind}', kind, text='boom', event_id=f'{kind}-2')
            st = ws.status(self.s, tid)
            self.assertEqual(st['state'], kind); self.assertIsNone(st['result'])

    def test_a_dead_session_with_no_finish_is_disconnected_not_finished_and_an_idle_one_raises_no_hand(self):
        term.SESSIONS['run1'] = live(self.tid)
        ws.record(self.s, self.tid, 'run1', 'working', event_id='e1')
        term.SESSIONS['run1'].alive = False
        self.assertEqual(ws.status(self.s, self.tid)['state'], 'disconnected')
        tid2 = self.fx.task(title='idle', kind='coding'); term.SESSIONS['run2'] = live(tid2, sid='run2')
        term.SESSIONS['run2'].tail = lambda n=3: ['> ']                                 # a bare prompt on screen
        st = ws.status(self.s, tid2)
        self.assertEqual(st['state'], 'unknown'); self.assertEqual(st['requests'], [])  # no event, no guessed question

    def test_duplicates_and_stale_events_are_rejected(self):
        term.SESSIONS['run2'] = live(self.tid, sid='run2')
        self.assertTrue(ws.record(self.s, self.tid, 'run2', 'input_needed', request_id='q1', text='A or B?', event_id='dup'))
        self.assertFalse(ws.record(self.s, self.tid, 'run2', 'input_needed', request_id='q1', text='A or B?', event_id='dup'))   # replayed
        self.assertFalse(ws.record(self.s, self.tid, 'run1', 'input_needed', request_id='old', text='from the run before', event_id='old1'))  # an old run
        st = ws.status(self.s, self.tid)
        self.assertEqual([r['request_id'] for r in st['requests']], ['q1'])
        self.assertEqual(len(ws.events(self.s, self.tid)), 1)


class AnswerBindingTests(Base):
    def test_an_answer_is_bound_to_the_request_and_run_delivered_once_and_recorded_with_its_outcome(self):
        sess = live(self.tid); term.SESSIONS['run1'] = sess
        ws.record(self.s, self.tid, 'run1', 'input_needed', request_id='q1', text='Which environment?', event_id='e1')
        ws.record(self.s, self.tid, 'run1', 'approval_needed', request_id='p1', text='Run the migration?', event_id='e2')
        with mock.patch.object(term, 'type_into', side_effect=typing(lambda t, text: sess.typed.append(text))) as typed:
            out = answer(self.s, self.tid, 'q1', 'staging', actor='owner')
        self.assertEqual((out['delivered'], out['state']), (True, 'delivered')); self.assertIn('staging', sess.typed[0])
        st = ws.status(self.s, self.tid)
        self.assertEqual([r['request_id'] for r in st['requests']], ['p1'])            # only the answered request closed
        self.assertEqual(st['state'], 'approval_needed')
        again = answer(self.s, self.tid, 'q1', 'staging', actor='owner')
        self.assertEqual((again['delivered'], again['state']), (False, 'resolved'))    # a second click delivers nothing
        bodies = [c['Body'] for c in self.s.list_comments(self.tid)]
        self.assertTrue(any('Which environment?' in b and 'staging' in b and 'delivered' in b for b in bodies))

    def test_a_question_asked_again_takes_an_answer_again_and_two_answers_at_once_deliver_one(self):
        sess = live(self.tid); term.SESSIONS['run1'] = sess; got = []
        ask = lambda n: ws.record(self.s, self.tid, 'run1', 'input_needed', request_id='q1', text='Which environment?', event_id=f'a{n}')
        ask(1); first = ws.status(self.s, self.tid)['requests'][0]['target']
        def slow(t, text):                      # ...the task page's answer, still being typed as MetaChat's comes in
            sess.typed.append(text); th = threading.Thread(target=lambda: got.append(answer(self.s, self.tid, 'q1', 'production'))); th.start(); th.join(10)
        with mock.patch.object(term, 'type_into', side_effect=typing(slow)): self.assertTrue(answer(self.s, self.tid, 'q1', 'staging')['delivered'])
        self.assertEqual(([g['state'] for g in got], sess.typed), (['resolved'], ['staging']))
        ask(2)                                  # ...the next day's run asks the same words: their id is the same
        with mock.patch.object(term, 'type_into', side_effect=typing(lambda t, text: sess.typed.append(text))):
            self.assertFalse(answer(self.s, self.tid, 'q1', 'staging', target=first)['delivered'])
            self.assertTrue(answer(self.s, self.tid, 'q1', 'production', target=ws.status(self.s, self.tid)['requests'][0]['target'])['delivered'])
        self.assertEqual(sess.typed, ['staging', 'production'])

    def test_a_changed_or_dead_run_refuses_delivery_instead_of_forwarding_to_a_replacement(self):
        sess = live(self.tid); term.SESSIONS['run1'] = sess
        ws.record(self.s, self.tid, 'run1', 'input_needed', request_id='q1', text='Which environment?', event_id='e1')
        term.SESSIONS.clear(); term.SESSIONS['run2'] = live(self.tid, sid='run2')      # a new worker on the same task
        with mock.patch.object(term, 'type_into') as typed:
            out = answer(self.s, self.tid, 'q1', 'staging', actor='owner')
        typed.assert_not_called(); self.assertEqual((out['delivered'], out['state']), (False, 'stale'))
        term.SESSIONS.clear()
        ws.record(self.s, self.tid, 'run2', 'approval_needed', request_id='q2', text='Run the migration?', event_id='e2')
        out2 = answer(self.s, self.tid, 'q2', 'yes', actor='owner')
        self.assertEqual((out2['delivered'], out2['state']), (False, 'disconnected'))
        self.assertEqual(ws.status(self.s, self.tid)['requests'][0]['request_id'], 'q2')  # the question stays open for the workspace fallback

    def test_a_delivery_that_fails_is_a_failure_not_told_the_agent(self):
        sess = live(self.tid); term.SESSIONS['run1'] = sess
        ws.record(self.s, self.tid, 'run1', 'input_needed', request_id='q1', text='Which environment?', event_id='e1')
        with mock.patch.object(term, 'type_into', side_effect=RuntimeError('pty closed')):
            out = answer(self.s, self.tid, 'q1', 'staging', actor='owner')
        self.assertEqual((out['delivered'], out['state']), (False, 'failed'))
        self.assertEqual(ws.status(self.s, self.tid)['requests'][0]['request_id'], 'q1')  # still outstanding
        self.assertTrue(any('could not be delivered' in c['Body'] for c in self.s.list_comments(self.tid)))


class CodexQueueTests(Base):
    """A codex question asked in words is answered with `codex queue` (the owner, 2026-09-25) - a new turn on its
    own thread, not keystrokes into its TUI. A chooser, an approval or a codex that refuses stays a keystroke."""
    def codex(self):
        sess = live(self.tid, argv=('codex',)); sess.cli, sess.ext_id = 'codex', '01a0d8dd-16d7-7490-a649-e1712f9f1829'
        term.SESSIONS['run1'] = sess; return sess

    def test_a_question_in_words_goes_through_the_queue_on_its_own_thread(self):
        self.codex()
        ws.record(self.s, self.tid, 'run1', 'input_needed', request_id='q1', text='Which environment?', event_id='e1')
        ran = SimpleNamespace(returncode=0, stdout='Queued message x for thread y.', stderr='')
        with mock.patch('taskuary.spawn.run', return_value=ran) as run, mock.patch.object(term, 'type_into') as typed, \
             mock.patch('taskuary.agents._resolve_cmd', return_value=['codex']):
            out = answer(self.s, self.tid, 'q1', 'staging, not prod', actor='owner')
        self.assertEqual((out['delivered'], out['state']), (True, 'delivered')); typed.assert_not_called()
        self.assertEqual(run.call_args[0][0], ['codex', 'queue', '--thread', '01a0d8dd-16d7-7490-a649-e1712f9f1829', '--message', 'staging, not prod'])
        self.assertEqual(ws.status(self.s, self.tid)['requests'], [])

    def test_a_chooser_an_approval_and_a_refusal_are_still_typed(self):
        sess = self.codex()
        ws.record(self.s, self.tid, 'run1', 'input_needed', request_id='q1', text='Which one?', choices=['staging', 'prod'], event_id='e1')
        ws.record(self.s, self.tid, 'run1', 'approval_needed', request_id='p1', text='Run the migration?', event_id='e2')
        ws.record(self.s, self.tid, 'run1', 'input_needed', request_id='q2', text='Anything else?', event_id='e3')
        refused = SimpleNamespace(returncode=1, stdout='', stderr='no such thread')
        with mock.patch('taskuary.spawn.run', return_value=refused) as run, \
             mock.patch.object(term, 'type_into', side_effect=typing(lambda t, text: sess.typed.append(text))), \
             mock.patch('taskuary.agents._resolve_cmd', return_value=['codex']):
            for rid, text in (('q1', 'prod'), ('p1', 'yes'), ('q2', 'no')): self.assertTrue(answer(self.s, self.tid, rid, text)['delivered'])
        self.assertEqual(sess.typed, ['prod', 'yes', 'no'])                  # every one reached the pane

    def test_a_mailed_answer_is_queued_for_codex_and_the_note_says_so(self):
        self.codex()
        ran = SimpleNamespace(returncode=0, stdout='Queued.', stderr='')
        with mock.patch('taskuary.spawn.run', return_value=ran) as run, mock.patch.object(term, 'type_into') as typed, \
             mock.patch('taskuary.agents._resolve_cmd', return_value=['codex']):
            self.assertTrue(term.say_to_task(self.s, self.tid, {'FromName': 'Erin Blake', 'BodyText': 'Use staging.', 'Channel': 'email'}))
        typed.assert_not_called(); self.assertIn('Erin Blake answered (by email): Use staging.', run.call_args[0][0])
        self.assertTrue(any('queued for the live session' in c['Body'] for c in self.s.list_comments(self.tid)))
        self.assertEqual(run.call_count, 1)                                   # only the question in words tried the queue - and fell back


class ProducersTests(Base):
    def test_claude_code_hooks_become_events_without_guessing(self):
        sess = live(self.tid); sess.store = self.s; term.SESSIONS['run1'] = sess
        base = {'cwd': r'C:\code\repo', 'session_id': 'cc-1'}
        hooks.receive({**base, 'hook_event_name': 'SessionStart', 'source': 'startup'}, cli='claude')       # what names the pane
        hooks.receive({**base, 'hook_event_name': 'UserPromptSubmit', 'prompt': 'fix the cron'}, cli='claude')
        self.assertEqual(ws.status(self.s, self.tid)['state'], 'working')
        hooks.receive({**base, 'hook_event_name': 'Notification', 'notification_type': 'permission_prompt', 'message': 'Claude needs your permission to use Bash'}, cli='claude')
        st = ws.status(self.s, self.tid)
        self.assertEqual(st['state'], 'approval_needed'); self.assertIn('Bash', st['requests'][-1]['text'])
        # ...and a tool that ran had its permission: the owner's yes in the pane fires no hook, so the run is the answer
        hooks.receive({**base, 'hook_event_name': 'PostToolUse', 'tool_name': 'Bash', 'tool_input': {'command': 'ls'}, 'tool_response': {'stdout': ''}}, cli='claude')
        st = ws.status(self.s, self.tid)
        self.assertEqual((st['state'], st['requests']), ('working', []))
        self.assertEqual(ws.events(self.s, self.tid, 'run1')[-1]['Text'], 'granted in the pane')
        # ...but only the permission the HOOK raised. A chooser the screen reader turned into a request is
        # still on screen whatever tool ran; nothing in the pane answered it.
        ws.record(self.s, self.tid, 'run1', 'approval_needed', request_id='scr1', text='Allow rm -rf build?', source='screen')
        hooks.receive({**base, 'hook_event_name': 'PostToolUse', 'tool_name': 'Read', 'tool_input': {'file_path': 'x'}, 'tool_response': {}}, cli='claude')
        self.assertEqual([r['request_id'] for r in ws.status(self.s, self.tid)['requests']], ['scr1'])
        with mock.patch('taskuary.wrapup.wrap') as w:
            hooks.receive({**base, 'hook_event_name': 'Stop', 'last_assistant_message': 'I have looked into it.'}, cli='claude')
        self.assertNotEqual(ws.status(self.s, self.tid)['state'], 'finished')          # Stop = the response ended, not the task
        w.assert_not_called()                                                           # ...and nothing closes on it


class ApiTests(Base):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(server, 'store', self.s); p.start(); self.addCleanup(p.stop)
        self.c = TestClient(server.app)

    def test_the_status_and_the_answer_share_one_endpoint_pair(self):
        sess = live(self.tid); term.SESSIONS['run1'] = sess
        ws.record(self.s, self.tid, 'run1', 'input_needed', request_id='q1', text='Which environment?', event_id='e1')
        st = self.c.get(f'/api/tasks/{self.tid}/worker').json()
        self.assertEqual(st['state'], 'input_needed'); self.assertEqual(st['requests'][0]['request_id'], 'q1')
        with mock.patch.object(term, 'type_into', side_effect=typing(lambda t, text: sess.typed.append(text))):
            r = self.c.post(path := f'/api/tasks/{self.tid}/assistant/messages', json=(body := {'text': 'staging', 'target': st['requests'][0]['target']}))
        self.assertEqual((r.status_code, r.json()['kept'], sess.typed), (200, False, ['staging']))
        r2 = self.c.post(path, json=body)
        self.assertEqual(r2.status_code, 409)


if __name__ == '__main__':
    unittest.main()
