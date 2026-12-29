"""A FAILED AGENT IS SAID AS A FAILURE (owner-approved, 2026-10-21, the UI/UX audit's R2).

A general agent whose turn failed - no AI to run on, or a run that broke - stayed open, alive and not busy, which every surface
reads as "waiting on you": the card's chip, the rail row, the Board's column. Its step said "Not started yet", the only lit move
was "New task to fix this", and the reason reached the screen as "connect a CLI agent or an AI provider before starting general
work". Now the session ends on a failed turn, its conversation kept, so the run's own last word (failed) is what every surface
reads: the step says "Failed - <why>", Try again picks it back up, and with no AI connected the fix is Connect an AI."""
import unittest
from unittest import mock

from taskuary import funnel, general, taskstate, terminal, workerstate as ws, rulebook
from taskuary.store import MemoryStore
from taskuary.testing import Factory
from tests.waiting import stays, until


def now() -> str:
    "The queue's clock (dispatchq.NextAt): a start due by it is run by the next drain."
    from datetime import datetime
    return datetime.now().isoformat(sep=' ', timespec='seconds')


class FailedAgent(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore(); self.fx = Factory(self.s)
        self.tid = self.fx.task(title='Compare three payroll vendors on price', kind='general', status='in_progress')
        self.addCleanup(lambda: [terminal.SESSIONS.pop(k, None) for k in [k for k, v in terminal.SESSIONS.items() if v.task_id == self.tid]])

    def fail(self, brain=None):
        pick = ('api:test', 'Test', 'm') if brain else ('', '', '')
        with mock.patch.object(general, '_selected', return_value=pick):
            sess = general.GeneralSession(self.s, self.tid)
        terminal.SESSIONS[sess.sid] = sess
        with mock.patch.object(general.llm_mod, 'build_llm', return_value=brain), self.assertRaises(RuntimeError):
            sess.send_prompt('compare them')
        until(lambda: not sess.alive, 2)                     # the session ends off the failing thread
        return sess

    def test_no_ai_ends_the_session_and_reads_failed_everywhere(self):
        sess = self.fail()
        self.assertFalse(sess.alive, 'a failed turn leaves no live session to read as waiting on you')
        self.assertEqual(ws.ended(self.s, self.tid), 'failed')
        self.assertEqual(taskstate.state(self.s, self.s.get_task(self.tid)), 'stopped', 'never the Board\'s "agent waiting on you"')
        story = funnel.agent_story(self.s, self.tid)
        self.assertEqual(story['kind'], 'failed')
        self.assertTrue(story['line'].startswith('Failed - No AI is connected'), story['line'])
        self.assertNotRegex(story['line'], r'CLI agent|AI provider')
        self.assertEqual(story['fix']['label'], 'Connect an AI')
        self.assertEqual(rulebook.agent_failed(self.s, {'tid': self.tid})['fix']['label'], 'Connect an AI')

    def test_with_no_ai_the_owners_words_are_kept_and_nothing_says_it_started(self):
        sess = self.fail()
        self.assertIn('compare them', [c['Body'] for c in self.s.list_comments(self.tid) if c.get('ActorType') == general.USER_TYPE])
        self.assertNotIn('working', [e['Kind'] for e in self.s.worker_events(self.tid)], 'no run worked: there was no AI to run on')
        self.assertFalse([t for t in sess.trace if t.get('type') == 'start'], 'no "Started the selected agent" step')

    def test_no_report_is_filed_for_a_failed_turn(self):
        self.fail()
        self.assertFalse(any(str(c.get('Body') or '').startswith('AGENT REPORT') for c in self.s.list_comments(self.tid)))

    def test_an_ai_that_never_answered_is_said_in_words_and_in_the_chat(self):
        """2026-11-09: a gateway that took the call and never answered reached the rail as "Failed - HTTPSConnectionPool(host=...): Read
        timed out. (read timeout=180)", and the chat under the owner's ask was empty. Design round 4 (H3): an AI that never answered is one
        queued state - its one plain line says when it is tried again (general.queue_retry), on the rail and in the chat alike."""
        import requests
        def brain(system, user, **kw): raise requests.ReadTimeout("HTTPSConnectionPool(host='ai.northwind.example', port=443): Read timed out.")
        with mock.patch.object(general, '_selected', return_value=('connector:9', 'Gateway (API)', 'm')):
            sess = general.GeneralSession(self.s, self.tid)
        terminal.SESSIONS[sess.sid] = sess
        with mock.patch.object(general.llm_mod, 'build_llm', return_value=brain), self.assertRaises(requests.ReadTimeout): sess.send_prompt('sum it up')
        until(lambda: not sess.alive, 2)
        line = funnel.agent_story(self.s, self.tid)['line']
        self.assertIn("The AI didn't answer", line); self.assertNotRegex(line, r'ConnectionPool|northwind|443|\(API\)|trying again')
        last = general.with_failure(self.s, self.tid, general.shown_history(self.s, self.tid))[-1]
        self.assertEqual((last['role'], last.get('failed')), ('assistant', True))
        self.assertTrue(last['content'][0]['text'].startswith("⚠ The AI didn't answer"), last)
        # ...and TASKUARY STARTS NO TURN BY ITSELF (locked rule 3): nothing is queued to try again - the failed line stands, Try again his
        from taskuary import taskstate
        self.assertIsNone(self.s.get_dispatch(self.tid)); self.assertFalse(taskstate.retrying(self.s, self.tid))

    def test_a_run_that_broke_is_tried_again_not_made_a_new_task(self):
        def brain(system, user, **kw): raise RuntimeError('the test database was not reachable')
        self.fail(brain)
        story = funnel.agent_story(self.s, self.tid)
        self.assertEqual((story['kind'], story['line']), ('failed', 'Failed - The test database was not reachable.'))
        self.assertIsNone(story['fix'])
        lead = rulebook.offered(self.s, {'tid': self.tid, 'kind': 'task', 'key': f'task:{self.tid}'})[0]
        self.assertEqual((lead['verb'], lead['label']), ('continue', 'Try again'))

    def test_a_stopped_turn_is_not_a_failure(self):
        with mock.patch.object(general, '_selected', return_value=('api:test', 'Test', 'm')):
            sess = general.GeneralSession(self.s, self.tid)
        terminal.SESSIONS[sess.sid] = sess
        import threading
        stop = threading.Event(); stop.set()
        def brain(system, user, **kw): raise RuntimeError('cancelled')
        with mock.patch.object(general.llm_mod, 'build_llm', return_value=brain), self.assertRaises(RuntimeError):
            sess.send_prompt('compare them', cancel=stop)
        self.assertTrue(stays(lambda: sess.alive, 0.3), 'the owner pressed stop - the conversation stays open')


if __name__ == '__main__': unittest.main()


def test_an_agents_failed_run_is_what_failed_and_offers_the_task_to_fix_it():
    s = MemoryStore(); t = s.create_task({'Title': 'Fix the export', 'Status': 'in_progress', 'Kind': 'coding'}, 'owner')
    ws.record(s, t, 'r1', 'working'); ws.record(s, t, 'r1', 'failed', text='the test database was not reachable')
    item = {'key': f'agent:{t}', 'kind': 'agent', 'lane': 'stopped', 'tid': t, 'title': 'Fix the export'}
    f = rulebook.failure(s, item)
    assert f['what'] == "the agent's run failed" and 'not reachable' in f['why']
    assert 'new_task' in [v['verb'] for v in rulebook.offered(s, item)]
    ws.record(s, t, 'r2', 'working'); ws.record(s, t, 'r2', 'finished', text='done')
    assert rulebook.failure(s, item) is None, 'a run that finished since is no failure'


def test_a_spent_monthly_budget_is_said_as_itself_and_not_tried_again_by_the_clock():
    """The HIPAA walk, 2026-11-22: the card's monthly budget ran out and the task read "The AI is over its limit - trying again at 9:34 PM" under
    a rail that said the budget is used up - a try each hour that could not answer, said as if it would. A budget is his to raise."""
    from taskuary import agents, general, llm
    spent = llm.BudgetSpent(llm.BUDGET_LINE.format(name='HIPAA AI'))
    assert general.provider_down(spent) == ''
    assert general.provider_down(agents.RateLimited('slow down')) == general.DOWN[0]      # ...a limit that resets is still waited out


class ACardTurnIsSaidFromItsOwnCalls(unittest.TestCase):
    """Walk 27, road C: an AI card's agent runs on Codex through the relay, and Codex ends a turn in its own words - any 500 as "We're currently
    experiencing high demand", which the chat showed as the reason. The turn is said from what its card's calls came back as (relay.failure):
    a gateway that is down is tried again on the one road, a budget used up or a refused request is said once and not tried again."""
    HIGH = 'We’re currently experiencing high demand, which may cause temporary errors.'

    def turn(self, status, body, neighbour=False):
        import json
        from taskuary import acp, harness, relay
        s = MemoryStore(); tid = Factory(s).task(title='Compare three payroll vendors on price', kind='general', status='in_progress')
        cid = s.save_connector({'Type': 'hipaa_ai', 'Name': 'HIPAA AI', 'Secret': 'sk-card-0001', 'Active': 1,
                                'ConfigJson': json.dumps({'base_url': 'https://gateway.example/v1', 'model': 'hydrogen'})}, 't')
        class Said:
            status_code, headers, content = status, {}, body
            def close(self): pass
            def iter_content(self, chunk_size=None): return iter([body])
        relay.runs('conv-compare', tid)
        def codex(system, user, **kw):
            "Codex on the card: its call goes through the relay, and the turn ends in Codex's own words for whatever came back."
            class Fine(Said): status_code, content = 200, b'data: ok\n\n'
            with mock.patch('requests.request', lambda *a, **k: (Fine if b'conv-other' in (k.get('data') or b'') else Said)()):
                relay.send(s, cid, 'POST', 'responses', '', {'content-type': 'application/json'}, b'{"model": "hydrogen", "input": "compare", "prompt_cache_key": "conv-compare"}')
                if neighbour: relay.send(s, cid, 'POST', 'responses', '', {'content-type': 'application/json'}, b'{"model": "hydrogen", "input": "x", "prompt_cache_key": "conv-other"}')
            raise acp.ACPAgentError(self.HIGH)
        with mock.patch.object(general, '_selected', return_value=(f'connector:{cid}', 'HIPAA AI (API)', 'hydrogen')):
            sess = general.GeneralSession(s, tid)
        terminal.SESSIONS[sess.sid] = sess
        self.addCleanup(lambda: terminal.SESSIONS.pop(sess.sid, None))
        # ...its agent on the card's harness CLI (harness.road: `cli:card-<id>`), the CLI itself the brain below
        from taskuary import cliinstall
        with mock.patch.object(cliinstall, 'find', lambda n: '/bin/codex'), \
             mock.patch.object(general.llm_mod, 'build_llm', return_value=codex), self.assertRaises(acp.ACPAgentError):
            self.assertEqual(sess.road(), f'cli:card-{cid}')
            sess.send_prompt('compare them')
        until(lambda: not sess.alive, 2)
        return s, tid, funnel.agent_story(s, tid)['line']

    def test_a_gateway_that_is_down_is_said_plainly_and_never_as_high_demand(self):
        s, tid, line = self.turn(503, b'{"error": {"message": "upstream unavailable"}}')
        self.assertIn("The AI didn't answer", line); self.assertNotIn('demand', line)
        self.assertFalse(taskstate.retrying(s, tid))

    def test_another_tasks_call_on_the_card_is_never_this_ones_reason(self):
        # ...a neighbour's good call after this turn's failed one hid the reason, and its refusal was said as this turn's
        s, tid, line = self.turn(503, b'{"error": {"message": "upstream unavailable"}}', neighbour=True)
        self.assertIn("The AI didn't answer", line); self.assertNotIn('demand', line)

    def test_a_used_up_budget_is_said_as_that_and_not_tried_again(self):
        s, tid, line = self.turn(422, b'{"error": {"message": "Budget has been exceeded! Current cost: 60.0, Max budget: 60.0", "type": "budget_exceeded"}}')
        self.assertIn("HIPAA AI's monthly budget is used up", line); self.assertNotIn('demand', line)
        self.assertFalse(taskstate.retrying(s, tid))
        # ...AND ITS FAILED LINE'S WAY ON IS ANOTHER AI, never a Try again that can only fail again (the owner, 2026-12-09): the AI picker at the
        # task's head, where another is ready - and with none ready, no press that cannot work
        from taskuary import brainroute, chatlog
        card = brainroute.ran_pick(s, tid)[0]
        for others, switch in (([{'pick': 'cli:codex'}], True), ([], False)):
            with mock.patch.object(general, 'brain_options', side_effect=lambda st: [{'pick': card}, *others]):
                t = [x for x in chatlog.serve(s, tid)['items'] if x['kind'] == 'turn'][-1]
            self.assertEqual((t['state'], t.get('switch')), ('failed', switch)); self.assertIn('HIPAA AI', t.get('off') or '')

    def test_a_cards_codex_that_will_not_start_names_the_card_and_its_update_and_the_task_waits_for_it(self):
        """The owner's user, 2026-12-01: after an update every task on HIPAA AI failed in 3 s with "...codex.EXE isn't signed in on this machine
        (Authentication required). Press Set it up on Connections -> AI CLI agents" - false for a card, whose sign-in is its key, and the wrong
        place. Its Codex answered session/new before any call reached the relay: the card is named, with its Update, and the task waits."""
        import json
        from taskuary import agents, cliinstall, harness
        s = MemoryStore(); tid = Factory(s).task(title='Compare three payroll vendors on price', kind='general', status='in_progress')
        cid = s.save_connector({'Type': 'hipaa_ai', 'Name': 'HIPAA AI', 'Secret': 'sk-card-0001', 'Active': 1,
                                'ConfigJson': json.dumps({'base_url': 'https://gateway.example/v1', 'model': 'hydrogen'})}, 't')
        def codex(system, user, **kw):
            with agents.run_context(s, tid):         # ...what _acp_open raises for codex-acp's own answer to session/new
                raise agents.failure_of('/bin/codex', 'session/new: Authentication required', '/npm/codex-acp.cmd', card=cid)
        with mock.patch.object(general, '_selected', return_value=(f'connector:{cid}', 'HIPAA AI (API)', 'hydrogen')):
            sess = general.GeneralSession(s, tid)
        terminal.SESSIONS[sess.sid] = sess
        self.addCleanup(lambda: terminal.SESSIONS.pop(sess.sid, None)); self.addCleanup(harness._FAULT.clear)
        with mock.patch.object(cliinstall, 'find', lambda n: '/bin/codex'), \
             mock.patch.object(general.llm_mod, 'build_llm', return_value=codex), self.assertRaises(harness.NotReady):
            sess.send_prompt('compare them')
        until(lambda: not sess.alive, 2)
        line = funnel.agent_story(s, tid)['line']
        self.assertIn("HIPAA AI's Codex could not start (Authentication required). Open HIPAA AI on Connections and press Update Codex", line)
        self.assertNotIn('signed in', line); self.assertNotIn('AI CLI agents', line)
        self.assertIn('trying again at', line)        # ...a stored queued start: tried on the clock too (general.queue_retry), and said so
        self.assertTrue(taskstate.retrying(s, tid)); self.assertEqual(general.waits_on(s.get_dispatch(tid)), cid)    # ...stored: a restart keeps it
        # ...it never lets go by the clock (rule 4), and his press on the card makes it due at once (harness.ready_again -> general.setup_ready)
        for _ in range(len(general.RETRY_WAITS) + 2): general.queue_retry(s, tid, harness.not_ready(s, cid, 'Authentication required'), 'x')
        self.assertTrue(taskstate.retrying(s, tid))
        with mock.patch.object(cliinstall, 'find', lambda n: '/bin/codex'), \
             mock.patch('taskuary.blackboard.drain_later') as drain:
            self.assertTrue(harness.why_not(s, cid))                  # ...the start waits on the fault while the same Codex is there
            harness.ready_again(s, 'codex')
            self.assertEqual(harness.why_not(s, cid), ''); self.assertLessEqual(s.get_dispatch(tid)['NextAt'], now()); self.assertTrue(drain.called)

    def test_a_cli_signed_out_at_start_keeps_the_task_waiting_with_its_sign_in_and_starts_it_once_signed_in(self):
        """The burst walk, 2026-12-10: a task's agent failed at start - "Failed to authenticate: OAuth session expired and could not be
        refreshed" - and the task read "agent stopped": no draft, nothing to press, nothing waiting. A CLI of his signed out is an engine that
        cannot start, as a card's is (harness.NotReady): one line says why with its Sign it in, the task waits, and it starts once signed in."""
        from taskuary import agents, failures, harness
        s = MemoryStore(); tid = Factory(s).task(title='Answer Erin about the portal', kind='general', status='in_progress')
        said = 'Failed to authenticate: OAuth session expired and could not be refreshed'
        def claude(system, user, **kw):
            with agents.run_context(s, tid): raise agents.failure_of('claude', said, 'claude')
        with mock.patch.object(general, '_selected', return_value=('cli:claude', 'Claude', '')):
            sess = general.GeneralSession(s, tid)
        terminal.SESSIONS[sess.sid] = sess
        self.addCleanup(lambda: terminal.SESSIONS.pop(sess.sid, None))
        with mock.patch.object(general.llm_mod, 'build_llm', return_value=claude), self.assertRaises(harness.NotReady) as got:
            sess.send_prompt('answer her')
        until(lambda: not sess.alive, 2)
        self.assertEqual(failures.classify(got.exception)['fix']['label'], 'Sign it in')
        line = funnel.agent_story(s, tid)['line']
        self.assertIn("isn't signed in on this machine", line); self.assertIn('trying again at', line)
        self.assertTrue(taskstate.retrying(s, tid)); self.assertEqual(general.waits_on(s.get_dispatch(tid)), 'claude')
        for _ in range(len(general.RETRY_WAITS) + 2): general.queue_retry(s, tid, got.exception, 'x')
        self.assertTrue(taskstate.retrying(s, tid), 'it never lets go by the clock')
        with mock.patch('taskuary.blackboard.drain_later') as drain:
            agents.record_cli_test(s, 'claude', True)                # ...signed in again (agents.recheck, his Test): it starts now
        self.assertLessEqual(s.get_dispatch(tid)['NextAt'], now()); self.assertTrue(drain.called)    # ...due now, on the queue's own drain

    def test_a_refused_request_is_said_in_the_gateways_words_and_not_tried_again(self):
        s, tid, line = self.turn(400, b'{"error": {"message": "/responses: Invalid model name passed in model=gpt-x", "type": "invalid_request_error"}}')
        self.assertIn('HIPAA AI refused the request - it said: /responses: Invalid model name passed in model=gpt-x', line)
        self.assertNotIn('demand', line); self.assertFalse(taskstate.retrying(s, tid))


def test_queued_worker_launch_failure_releases_the_slot_and_drains_the_next_task():
    from taskuary import blackboard
    s = MemoryStore()
    tids = [Factory(s).task(title=title, kind='general', status='open') for title in ('Book a room', 'Plan lunch')]
    for tid in tids:
        s.enqueue_dispatch(tid, None, 'assistant', 'waiting for room')
    with mock.patch.object(blackboard, '_STARTING', set()), mock.patch.object(blackboard.threading, 'Thread') as worker:
        worker.return_value.start.side_effect = RuntimeError('cannot launch worker')
        blackboard.drain(s)
        blackboard.drain(s)
        assert worker.return_value.start.call_count == 2
        assert blackboard.starting_count() == 0
        for tid in tids:
            row = s.get_dispatch(tid)
            assert row['State'] == 'failed'
            assert blackboard.dispatch_wait(s, row) != 'starting'


def test_what_waited_on_an_ai_card_is_due_as_the_card_is_turned_on():
    from fastapi.testclient import TestClient
    from taskuary import harness, server
    s = MemoryStore(); tid = Factory(s).task(title='Book a room', kind='general', status='in_progress')
    cid = s.save_connector({'Type': 'openai', 'Name': 'Work AI', 'Secret': 'sk-1', 'Active': 0, 'ConfigJson': '{"model": "gpt-5"}'}, 't')
    general.queue_retry(s, tid, harness.NotReady('Its card is off', cid), 'Its card is off', turn=general.SETUP_TURN)
    s._exec('UPDATE dispatchq SET NextAt=? WHERE TaskId=?', (general.NO_CLOCK, tid))
    with mock.patch.object(server, 'store', s), mock.patch('taskuary.blackboard.drain_later') as drain, mock.patch.object(server.keptlists, 'soon'):
        c = TestClient(server.app, client=('127.0.0.1', 5), base_url='http://127.0.0.1', headers={'Origin': 'http://127.0.0.1'})
        assert c.post('/api/connectors', json={'ConnectorId': cid, 'Type': 'openai', 'Name': 'Work AI', 'Active': 1}).status_code == 200
    assert s.get_dispatch(tid)['NextAt'] != general.NO_CLOCK and drain.called


def test_a_used_up_subscription_is_said_in_two_sentences():
    "The loop review, 2026-12-29: \"The AI is over its limit No provider was switched.\""
    from taskuary import agents, brainroute, llm
    s = MemoryStore(); tid = Factory(s).task(title='Book a room', kind='general', status='in_progress')
    def out(*a, **k): raise agents.RateLimited('slow down')
    with mock.patch.object(general, '_selected', return_value=('cli:claude', 'Claude Code', '')), mock.patch.object(llm, 'build_llm', return_value=out), \
         mock.patch.object(brainroute, 'subscription', return_value=True), mock.patch.object(brainroute, 'backups', return_value=[]):
        try: general.GeneralSession(s, tid).send_prompt('Book it.')
        except Exception: pass
    said = [c['Body'] for c in s.list_comments(tid) if 'No provider' in c['Body']]
    assert said and 'over its limit. No provider was switched.' in said[0], [c['Body'] for c in s.list_comments(tid)]


def test_setup_worker_that_cannot_launch_leaves_one_failed_turn():
    from taskuary import chatlog, harness
    s = MemoryStore()
    tid = Factory(s).task(title='Book a room', kind='general', status='in_progress')
    with mock.patch('taskuary.blackboard.drain_later'):
        general.queue_retry(s, tid, harness.NotReady('Card unavailable', 7), 'Card unavailable', turn=general.SETUP_TURN)
        assert general.waits_fix(s.get_dispatch(tid))['href'] == '#connector=7'
        general.setup_ready(s, lambda on: on == 7)
    with mock.patch.object(general.threading, 'Thread') as worker:
        worker.return_value.start.side_effect = RuntimeError('cannot launch worker')
        assert not general.retry_turn(s, tid)
        assert not general.at_work(s, tid)
        assert s.get_dispatch(tid)['State'] == 'failed'
        assert not general.retry_turn(s, tid)
        worker.return_value.start.assert_called_once()
    [row] = [x for x in chatlog.serve(s, tid)['items'] if x['kind'] == 'turn']
    assert row['state'] == 'failed' and 'cannot launch worker' in row['fail']
    assert s.dispatch_retry(tid)
    assert general.waits_fix(s.get_dispatch(tid)) is None


def test_a_queued_start_that_fails_fails_its_own_row_where_it_stands():
    """The queued-start road (retry_turn -> record_failure -> unstart): its row read `starting`, the failure came as a separate line, then the
    row was closed empty and dropped - a bubble that came and went. It fails in place now, its line on it, as the chat road's failed try does;
    and a start that failed before any row of its own stood draws none."""
    from taskuary import blackboard, chatlog, turnend
    s = MemoryStore(); tid = Factory(s).task(title='Book the room for Friday', kind='general', status='in_progress')
    served = lambda: [(x['kind'], x.get('state'), x.get('fail') or '') for x in chatlog.serve(s, tid)['items'] if x['kind'] == 'turn']
    seen, unstart = [], turnend.unstart
    def watched(store, t, **kw): seen.append(served()); return unstart(store, t, **kw)
    def no(*a, **k): raise RuntimeError('the session would not open')
    s.enqueue_dispatch(tid, None, 'assistant', 'claude is not signed in', turn=general.SETUP_TURN)
    with mock.patch.object(general, 'start_session', no), mock.patch.object(turnend, 'unstart', watched), mock.patch.object(general.threading, 'Thread') as th:
        assert general.retry_turn(s, tid)
        th.call_args.kwargs['target']()
    [(kind, state, fail)] = served()
    assert (kind, state) == ('turn', 'failed') and "Couldn't start: the session would not open" in fail, served()
    assert seen == [served()], 'the row read failed before its start was through - it never went'
    assert len([c for c in s.list_comments(tid, internal=True) if "Couldn't start" in c['Body']]) == 1, 'said once'
    assert (s.get_dispatch(tid) or {}).get('State') == 'failed', 'Start lit'
    # ...before any row of its own: no turn appears, and it is said once by the queue's line
    t2 = Factory(s).task(title='Send the deck', kind='general', status='in_progress')
    blackboard.record_failure(s, t2, RuntimeError('no CLI login'), 'assistant')
    assert not [x for x in chatlog.serve(s, t2)['items'] if x['kind'] == 'turn']
    assert [c['Body'] for c in s.list_comments(t2, internal=True)] == [blackboard.failed_line(RuntimeError('no CLI login'))]


def test_a_start_waiting_on_setup_is_said_once_and_its_clock_stops_after_the_last_wait():
    """A setup wait said "trying again at ..." once per try, and tried every ten minutes for good. Said once; after the last of RETRY_WAITS the
    clock stops, the row kept (never dropped), and what it waits on coming up still runs it at once (setup_ready)."""
    from taskuary import blackboard, harness
    s = MemoryStore(); tid = Factory(s).task(title='Answer Erin about the portal', kind='general', status='in_progress')
    e = harness.NotReady('The card is not ready', 7)
    with mock.patch('taskuary.blackboard.drain_later'):
        from taskuary import server
        said = []
        for attempt in range(len(general.RETRY_WAITS) + 2):
            said.append(general.queue_retry(s, tid, e, 'The card is not ready', turn=general.SETUP_TURN))
            row = s.get_dispatch(tid)
            view = server._queued_info(row)
            assert view['nextAt'] == (row['NextAt'] if attempt < len(general.RETRY_WAITS) else None)
            assert view['waitingForSetup'] == (attempt >= len(general.RETRY_WAITS))
            assert view['fix']['href'] == '#connector=7'
        assert said[0].startswith('The card is not ready - trying again at') and said[1:] == [''] * (len(said) - 1), said
        q = s.get_dispatch(tid)
        assert q['State'] == 'retrying' and not blackboard._due(q, now()), 'no try on the clock after its last wait'
        assert blackboard.schedule_due(s) is None, 'and nothing armed for it'
        general.setup_ready(s, lambda on: on == 7)
        resumed = server._queued_info(s.get_dispatch(tid))
        assert not resumed['waitingForSetup'] and resumed['nextAt'] == s.get_dispatch(tid)['NextAt']
    assert blackboard._due(s.get_dispatch(tid), now()), 'what it waits on came up: due at once'


def test_a_queued_start_his_line_already_took_starts_no_second_turn():
    """The walk, 2026-12-16: a chat's start queued on his setup (queue_retry) was started by the queue from its own copy after his later line had
    begun the turn - the agent did the whole job again and raised a fourth card for an act he had pressed three times. His line retires the
    queued start; the queue re-reads its row before it starts, and a row not due (a replacement backing off) is not started early."""
    from taskuary import blackboard
    s = MemoryStore(); tid = Factory(s).task(title='Lock the three budgets', kind='general', status='in_progress')
    queue = lambda: s.enqueue_dispatch(tid, None, 'assistant', 'claude is not signed in', turn=general.SETUP_TURN)
    # ...his line takes the turn: the queued start is gone
    queue()
    with mock.patch.object(general, '_start_behind'), mock.patch.object(general, '_start_line'), mock.patch.object(general.threading, 'Thread'):
        general.take_line(s, tid, 'Lock them now please', wait=False)
    assert s.get_dispatch(tid) is None, 'his line left the queued start behind it'
    # ...the row let go while the queue checked for room: nothing starts from its stale copy
    from taskuary import turnend
    turnend.unstart(s, tid); queue()
    def room(st): st.clear_dispatch(tid); return True
    with mock.patch('taskuary.ingest.has_room', room), mock.patch.object(general.threading, 'Thread') as th:
        blackboard.drain(s)
    assert not th.called, 'the queue started a turn his line had already taken'
    # ...a replacement still backing off is not started early
    queue(); s._exec("UPDATE dispatchq SET NextAt='2999-01-01 00:00:00' WHERE TaskId=?", (tid,))
    with mock.patch.object(general.threading, 'Thread') as th:
        assert general.retry_turn(s, tid) is False and not th.called and s.get_dispatch(tid)
