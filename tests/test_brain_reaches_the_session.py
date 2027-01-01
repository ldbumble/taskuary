"""Which brain you PICKED is which brain runs, on every road that starts a session.

`agent` is the role and `brain` is the CLI that runs it - two questions the API has taken as two
arguments since the brain layer landed. The doors in between were still built with one: the task
page sent `brain: devin` to dispatch.prepare, the operation handler rebuilt the body without it,
and the dispatch door called start_session without it either, so the work started on whatever
default_brain names - claude (the owner, 2026-09-22: "chose devin from start coding agent screen
but it started claude code").

And a start that cannot happen is not a start: /api/tasks/{id}/dispatch answers `needs_repo` with
`started: false` when no checkout can be told, which the New sheet announced as "a live session".
"""
import json, unittest
from unittest import mock

from fastapi.testclient import TestClient

from taskuary import server, terminal as hub_term


class BrainReachesTheSessionTests(unittest.TestCase):
    def setUp(self):
        self.c, self.s = TestClient(server.app), server.store
        self.tid = self.s.create_task({'Title': 'fix the importer', 'Kind': 'coding', 'Status': 'open',
                                       'Tags': 'agent-repo:org/app'}, 'router')

    def _started(self):
        """Start a session for real up to the point a CLI would be launched, and report the call."""
        seen = {}
        def fake(store_, tid, agent=None, model=None, instruction=None, actor=None, brain=None, **kw):
            seen.update(tid=tid, agent=agent, model=model, brain=brain)
            return {'sid': 'x', 'agent': agent, 'cli': brain or 'claude', 'alive': True, 'existing': False}
        return seen, mock.patch.object(hub_term, 'start_on_task', side_effect=fake)

    def test_the_dispatch_door_carries_the_brain_it_was_given(self):
        seen, patched = self._started()
        with patched:
            r = self.c.post(f'/api/tasks/{self.tid}/dispatch', json={'kind': 'coding', 'agent': 'coding', 'brain': 'devin'})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(seen.get('brain'), 'devin', 'the picked brain reached the session')

    def test_the_operation_the_task_page_runs_carries_it_too(self):
        """The task page's Start goes through operations (dispatch.prepare), which rebuilds the body."""
        seen, patched = self._started()
        with patched:
            op = self.c.post('/api/operations', json={'kind': 'dispatch.prepare', 'target': self.tid,
                                                      'params': {'kind': 'coding', 'agent': 'coding', 'brain': 'devin'}}).json()
            r = self.c.post(f"/api/operations/{op['id']}/execute", json={'version': op['version']})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(seen.get('brain'), 'devin')

    def test_the_one_pick_every_box_sends_reaches_a_coding_start_by_every_door(self):
        """The owner, 2027-01-01: "make sure the pick actually works". A box sends {pick, model}; a coding start read only `brain`, so a CLI sent
        as its pick was dropped and the default ran under a box that named another."""
        mid = self.s.add_message({'ExternalId': 'q9', 'Channel': 'email', 'Subject': 'the importer drops rows', 'FromEmail': 'erin@northwind.example',
                                  'SentAt': '2026-09-22 09:00:00', 'BodyText': 'it drops the last row', 'Status': 'routed'})
        ai = {'kind': 'coding', 'pick': 'cli:devin', 'model': 'swift'}
        def press(kind, target, **p):
            op = self.c.post('/api/operations', json={'kind': kind, 'target': target, 'params': {**ai, **p}}).json()
            return self.c.post(f"/api/operations/{op['id']}/execute", json={'version': op['version']})
        for door in (lambda: self.c.post(f'/api/tasks/{self.tid}/dispatch', json=ai), lambda: press('dispatch.prepare', self.tid),
                     lambda: press('task.create_from_message', mid, instructions='Find why')):
            seen, patched = self._started()
            with patched, mock.patch('taskuary.agents.developer_mode', return_value=True): r = door()
            self.assertEqual(r.status_code, 200, r.text); self.assertEqual((seen.get('brain'), seen.get('model')), ('devin', 'swift'))

    def test_an_item_pressed_again_while_its_agent_works_hands_it_to_the_ai_he_picked_then_his_words(self):
        from fastapi import HTTPException
        from taskuary import general
        did = []
        def start(body): raise HTTPException(409, 'its agent is at work')
        with mock.patch.object(server, '_take_ai', side_effect=lambda *a: did.append(a) or (None, True)), \
             mock.patch.object(general, 'to_agent', side_effect=lambda store, tid, text, *a, **k: did.append(text)):
            server._start_on_item(start, {'instructions': 'Total it', 'pick': 'cli:codex', 'model': 'gpt-6.2'}, lambda: self.tid)
        self.assertEqual(did, [(self.tid, 'cli:codex', 'gpt-6.2'), 'Total it'])

    def test_a_start_answers_with_its_chat_as_it_now_stands(self):
        """A walk, 2026-12-05: Send to agent drew its working dots, then the lines the start wrote landed above them and pushed them down.
        The start's answer carries the task's one open read (task_open), so the page opens the chat on it - every line in its place."""
        seen, patched = self._started()
        with patched:
            op = self.c.post('/api/operations', json={'kind': 'dispatch.prepare', 'target': self.tid, 'params': {'kind': 'coding', 'agent': 'coding'}}).json()
            out = self.c.post(f"/api/operations/{op['id']}/execute", json={'version': op['version']}).json()
        self.assertTrue(out['outcome']['started'], out)
        self.assertEqual(out['open']['task']['task']['TaskId'], self.tid)
        self.assertIsInstance(out['open']['conversation']['items'], list)
        self.assertIn('rev', out['open']['conversation'])
        self.assertNotIn('open', json.loads(self.s.get_operation(op['id'])['OutcomeJson']), 'the read rides the answer, never the stored outcome')

    def test_send_to_agent_answers_with_what_opens_its_chat_and_its_turn_starting_under_it(self):
        """...on a general task the opener and the turn starting are written before the start answers, as Trust's start is (chatlog.starting):
        written by the turn behind the answer, they landed above the turn the page had drawn and pushed it down (a walk, 2026-12-05)."""
        from taskuary import general
        tid = self.s.create_task({'Title': 'Ray: schema sign-off', 'Summary': 'Get the schema signed off', 'Kind': 'general', 'Status': 'open'}, 'owner')
        session = mock.Mock(provider='Claude Code', model='opus'); session.info.return_value = {'sid': 'a1', 'mode': 'assistant'}
        with mock.patch.object(general, 'start_session', return_value=session):
            op = self.c.post('/api/operations', json={'kind': 'dispatch.prepare', 'target': tid, 'params': {'kind': 'general'}}).json()
            out = self.c.post(f"/api/operations/{op['id']}/execute", json={'version': op['version']}).json()
        items = [x for x in out['open']['conversation']['items'] if x['kind'] in ('line', 'arrival', 'turn')]
        self.assertTrue(items and items[-1]['kind'] == 'turn' and items[-1]['state'] in ('starting', 'working'), items)
        session.send_prompt.assert_called_once()

    def test_a_message_promoted_to_coding_carries_it(self):
        mid = self.s.add_message({'ExternalId': 'q1', 'Channel': 'email', 'Subject': 'the importer drops rows',
                                  'FromEmail': 'dana@vendor.example', 'SentAt': '2026-09-22 09:00:00',
                                  'BodyText': 'it drops the last row', 'Status': 'routed'})
        seen, patched = self._started()
        with patched:
            r = self.c.post(f'/api/messages/{mid}/dispatch', json={'kind': 'coding', 'agent': 'coding', 'brain': 'devin'})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(seen.get('brain'), 'devin')


class ANonStartIsNotAStartTests(unittest.TestCase):
    def test_a_task_with_no_checkout_answers_needs_repo_and_says_nothing_started(self):
        c, s = TestClient(server.app), server.store
        tid = s.create_task({'Title': 'no repo anywhere', 'Kind': 'coding', 'Status': 'open'}, 'router')
        with mock.patch.object(hub_term, 'start_on_task',
                               side_effect=hub_term.NeedsRepo('no local path for org/app, and a search of your code folders found no checkout with that git remote')):
            out = c.post(f'/api/tasks/{tid}/dispatch', json={'kind': 'coding', 'agent': 'coding'}).json()
        self.assertEqual(out['dispatch'], 'needs_repo')
        self.assertFalse(out['started'], 'a caller that reads `started` is told the truth')

    def test_send_to_agent_with_no_ai_says_why_and_lights_connect_an_ai(self):
        # the door refused it (_no_brain) with a bare 422 and its sentence alone - the page had nothing to press; the same refusal any
        # failed start answers carries its fix (failures.classify): Connect an AI beside the one line
        from taskuary import agents, general, words
        c, s = TestClient(server.app), server.store
        tid = s.create_task({'Title': 'Put the Q3 deck together', 'Kind': 'general', 'Status': 'open'}, 'owner')
        # ...the door's own refusal (server._brainless - the suite stands it down, conftest), as it answers a home with no AI
        no_ai = lambda coding: f"{agents.NO_AI} to run this agent - connect one under {words.name('ai')}, then start it again"
        with mock.patch.object(server, '_brainless', no_ai):
            r = c.post(f'/api/tasks/{tid}/dispatch', json={'kind': 'general'})
        self.assertEqual(r.status_code, 422)
        self.assertTrue(r.json()['detail'].startswith('No AI is connected'), r.text)
        self.assertEqual(r.json()['fix']['label'], 'Connect an AI')
        self.assertIsNone(general.session_for(tid), 'no session opened over nothing')
        self.assertEqual(s.operations_for(tid)[-1]['Status'], 'error')      # ...and kept on the task, where the Advisor reads it

    def test_the_task_keeps_saying_it_was_not_started_until_a_repo_is_picked(self):
        """The answer was one line on a sheet that closed at once, and the task said "nobody on it" (the owner, 2026-10-12:
        "if i don't fill it out it should warn me at least?")."""
        from taskuary import funnel
        c, s = TestClient(server.app), server.store
        tid = s.create_task({'Title': 'go through the budget inputs', 'Kind': 'coding', 'Status': 'open'}, 'owner')
        with mock.patch.object(hub_term, 'start_on_task',
                               side_effect=hub_term.NeedsRepo('no local path for org/app, and a search of your code folders found no checkout with that git remote')):
            c.post(f'/api/tasks/{tid}/dispatch', json={'kind': 'coding', 'agent': 'coding'})
            c.post(f'/api/tasks/{tid}/dispatch', json={'kind': 'coding', 'agent': 'coding'})
        self.assertTrue(funnel.held_for_repo(s.get_task(tid)))
        self.assertEqual(sum('needs a repository' in str(x.get('Body')) for x in s.list_comments(tid)), 1, 'said once, not per press')
        self.assertIn('needs to know where the code is', funnel.not_started_why(s, tid))
        self.assertEqual(funnel.agent_story(s, tid)['kind'], 'held', 'the agent step wears "waiting on you"')
        c.put(f'/api/tasks/{tid}/repo', json={'repo': 'org/app'})
        self.assertFalse(funnel.held_for_repo(s.get_task(tid)), 'the pick answers the question')


if __name__ == '__main__':
    unittest.main()
