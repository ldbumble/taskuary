"""A coding agent belongs on a coding task, and nothing else.

The reported failure: a Teams message about someone's job scope ("I own the deployment
system, production/uptime, and support") became work with a CLI session opened on a
repository. Two separate faults let that happen - the keyword that called prose a bug, and
the dispatch gate that asked "is this a reply?" instead of "is this code?". Both are here.
And the way out was worse than the way in: with no task on the message, the only exit
offered wrote a durable verdict against the sender.
"""
import unittest
from unittest import mock

from taskuary.ingest import ingest_message
from taskuary.routing import draft_task_fields
from taskuary.store import MemoryStore
from unittest import mock
from taskuary import learning
from tests.memlines import teaching

# verbatim shape of the message that started this
JOB_SCOPE = ("Not really velocity. I think the bigger change is what the job has absorbed. I own AR "
             "end to end now, plus the pieces underneath the whole app: security and access control, "
             "the deployment system, production/uptime, and support. None of those were specifically "
             "assigned to me. I have a whole document outlining the scope and responsibilities.")


class KindTests(unittest.TestCase):
    """The keyword scan's "I cannot tell" answer is `general` (the owner, 2026-09-05, PW-067): a
    general agent can read and think about anything, and no coding session starts on a keyword
    guess. It used to be `task`, and before that a keyword hit for "deploy" or a traceback opened
    a coding session on its own - the classifier's explicit `coding` is what does that now."""
    def test_prose_that_merely_mentions_deployment_is_not_coding(self):
        self.assertEqual(draft_task_fields({'subject': 'Teams chat with Priya', 'body': JOB_SCOPE})['kind'], 'task')

    def test_one_soft_word_is_somebody_talking_about_their_week(self):
        for body in ("We had an error in judgement on the vendor call.",
                     "The deploy team is hiring two people this quarter.",
                     "My endpoint of the process is the monthly close."):
            self.assertEqual(draft_task_fields({'subject': 'chat', 'body': body})['kind'], 'task', body)

    def test_code_words_alone_no_longer_buy_a_coding_session(self):
        for body in ('The nightly export is broken and the deploy failed.',
                     'Traceback (most recent call last):\n  File "app/run.py", line 3',
                     'see https://github.com/o/r/pull/18 when you can',
                     'please look at services/export.py'):
            self.assertEqual(draft_task_fields({'subject': 'x', 'body': body})['kind'], 'task', body)

    def test_the_classifiers_explicit_kind_is_kept(self):
        self.assertEqual(draft_task_fields({'subject': 'x', 'body': 'x'}, kind='coding')['kind'], 'coding')
        self.assertEqual(draft_task_fields({'subject': 'x', 'body': 'x'}, kind='task')['kind'], 'task')
        self.assertEqual(draft_task_fields({'subject': 'x', 'body': 'x'}, kind='robot')['kind'], 'task')

    def test_a_question_mark_never_decides_the_kind(self):
        # triage's reply_only is the only road to a reply (the owner, 2026-09-25: "? never decides anything")
        self.assertEqual(draft_task_fields({'subject': 'T&E', 'body': 'Can you send me the numbers?'})['kind'], 'task')

    def test_real_work_with_no_code_in_it_is_general_not_coding(self):
        """Chasing a vendor is work with no repository: the assistant can help think it through; no agent is dispatched."""
        f = draft_task_fields({'subject': 'March invoice', 'body': 'The vendor never sent it. Someone needs to chase them.'})
        self.assertEqual(f['kind'], 'task')


class DispatchGateTests(unittest.TestCase):
    """The gate used to be "not a reply", so EVERY other kind - including the ones the task
    pickers never even offered - opened a coding session. Now only the classifier's explicit
    `coding` does (PW-067/PW-068): a verdict that names no kind is general, and with no brain to
    read it nothing is made, so no session is bought on a keyword guess."""
    def _ingest(self, subject, body, llm=None):
        s = MemoryStore()
        s.set_setting('coding_auto_enabled', '1', 'o')
        s.remember_trust('teams', 'a@b.c', 'you vouched for them')        # a trusted sender: this is about the kind, not the gate
        from taskuary import general
        with mock.patch('taskuary.ingest._spawn') as spawn, mock.patch.object(general, 'provider_options', return_value=[{'pick': 'cli:claude'}]):
            out = ingest_message(s, {'external_id': 'x1', 'channel': 'teams', 'subject': subject,
                                     'body': body, 'from_name': 'Someone', 'from_email': 'a@b.c'}, llm=llm)
        started = [c for c in spawn.call_args_list if getattr(c[0][0], '__name__', '') == '_auto_code']
        return s, out, started

    def test_a_task_with_no_code_in_it_is_general_and_buys_no_session(self):
        s, out, started = self._ingest('Teams chat with Priya', JOB_SCOPE, llm=lambda *a, **k: '{"intent": "task", "why": "a job"}')
        self.assertEqual(started, [])                                    # no session bought
        self.assertEqual(s.get_task(out['task_id'])['Kind'], 'general')  # ...the general agent's, by the one arrival rule (2026-11-19)

    def test_code_words_without_a_classifier_no_longer_reach_the_coder(self):
        s, out, started = self._ingest('export down', 'The export is broken and the deploy failed.')
        self.assertEqual(started, [])
        self.assertIsNone(out['task_id'])                                # ...it waits for a brain to read it

    def test_the_classifiers_explicit_coding_still_reaches_the_coder(self):
        s, out, started = self._ingest('export down', 'The export is broken and the deploy failed.',
                                       llm=lambda *a, **k: '{"intent": "task", "kind": "coding", "why": "a broken job"}')
        self.assertEqual(len(started), 1)
        self.assertEqual(s.get_task(out['task_id'])['Kind'], 'coding')

    def test_the_route_line_says_which_way_it_went(self):
        s, _out, _ = self._ingest('Teams chat with Priya', JOB_SCOPE, llm=lambda *a, **k: '{"intent": "task", "why": "a job"}')
        self.assertIn('work for the agent', s._rows('SELECT * FROM route ORDER BY RouteId DESC')[0]['Reason'])   # unnamed kind: the general agent's (2026-11-19)
        s2, _out2, _ = self._ingest('export down', 'The export is broken and the deploy failed.',
                                    llm=lambda *a, **k: '{"intent": "task", "kind": "coding", "why": "a broken job"}')
        self.assertTrue(s2._rows('SELECT * FROM route ORDER BY RouteId DESC')[0]['Reason'].startswith('triage: work for the coding agent'))


class HarmlessExitTests(unittest.TestCase):
    """The timeline's "Not a task" is the SAME verdict as the task list's, so it teaches the same
    thing (owner, 2026-08-30). What made the old exit dangerous is still barred: it never mutes a
    sender - that is "Skip this sender" - and it writes nothing at all when a channel gives it no
    address and no topic to key a note to, which is where a verdict against everyone came from."""
    def test_filing_never_mutes_the_sender(self):
        from fastapi.testclient import TestClient
        from taskuary import server
        s = server.store
        c = TestClient(server.app)
        mid = s.add_message({'Channel': 'email', 'Subject': 'Quarterly newsletter roundup', 'FromEmail': 'news@vendor.com',
                             'BodyText': JOB_SCOPE, 'ExternalId': 'file-me', 'Status': 'filed'})
        before = len(c.get('/api/policies').json()['data'])
        with teaching('Vendor newsletter roundups are never work for you'):
            r = c.post(f'/api/messages/{mid}/file')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(c.get('/api/policies').json()['data']), before)     # no ignore rule
        self.assertEqual(r.json()['learned'], f'msg{mid}')
        # ...the lesson kept, one press one episode (the owner, 2026-11-24): not yet a line in use
        from taskuary import memory
        self.assertIn('Vendor newsletter roundups are never work for you', [l['text'] for l in memory.lessons(s)])
        self.assertNotIn('Vendor newsletter roundups are never work for you', s.get_doc('learned'))
        self.assertEqual(s.get_message(mid)['Status'], 'ignored')
        self.assertFalse(r.json()['taskDeleted'])

    def test_a_message_with_nothing_to_key_on_teaches_nothing(self):
        """A Teams chat carries no address, and "Teams chat" is not a topic. A note keyed to
        neither is a verdict against everyone, so none is written - the thread is still ruled."""
        from fastapi.testclient import TestClient
        from taskuary import server
        s = server.store
        before = s.get_doc('learned')
        mid = s.add_message({'Channel': 'teams', 'Subject': 'chat', 'FromName': 'Priya',
                             'BodyText': JOB_SCOPE, 'ExternalId': 'file-me-teams', 'Status': 'filed'})
        with teaching('never written'):
            r = TestClient(server.app).post(f'/api/messages/{mid}/file')
        self.assertIsNone(r.json()['learned'])
        self.assertEqual(s.get_doc('learned'), before)

    def test_one_off_dismissal_explicitly_teaches_nothing(self):
        """The Timeline's lighter exit must stay different from its neighboring Memory verdict."""
        from fastapi.testclient import TestClient
        from taskuary import server
        s = server.store
        before = s.get_doc('learned')
        mid = s.add_message({'Channel': 'email', 'Subject': 'A real topic that could be learned',
                             'FromEmail': 'updates@vendor.com', 'BodyText': 'one-off note',
                             'ExternalId': 'dismiss-once', 'Status': 'filed'})
        with teaching('never written'):
            r = TestClient(server.app).post(f'/api/messages/{mid}/file', json={'learn': False})
        self.assertEqual(r.status_code, 200)
        self.assertIsNone(r.json()['learned'])
        self.assertEqual(s.get_doc('learned'), before)
        self.assertEqual(s.get_message(mid)['Status'], 'ignored')

    def test_filing_also_removes_a_task_the_message_had(self):
        from fastapi.testclient import TestClient
        from taskuary import server
        s = server.store
        tid = s.create_task({'Title': 'chat', 'Kind': 'general'}, 'o')
        mid = s.add_message({'Channel': 'teams', 'Subject': 'chat', 'TaskId': tid,
                             'BodyText': 'yes', 'ExternalId': 'file-me-2'})
        r = TestClient(server.app).post(f'/api/messages/{mid}/file')
        self.assertTrue(r.json()['taskDeleted'])
        self.assertIsNone(s.get_task(tid))

    def test_both_doors_teach_the_same_verdict(self):
        """The task list's button and the timeline's must not drift apart again."""
        from fastapi.testclient import TestClient
        from taskuary import server
        s = server.store
        c = TestClient(server.app)
        asked = []
        for i, door in enumerate(('task', 'message')):
            tid = s.create_task({'Title': 'Vendor renewal reminder', 'Kind': 'general'}, 'o')
            mid = s.add_message({'TaskId': tid, 'Channel': 'email', 'Subject': 'Vendor renewal reminder',
                                 'FromEmail': 'billing@vendor.com', 'BodyText': 'your plan renews',
                                 'ExternalId': f'both-doors-{i}', 'Status': 'routed'})
            with mock.patch.object(learning, 'teach') as taught:
                r = c.post(f'/api/tasks/{tid}/not-a-task' if door == 'task' else f'/api/messages/{mid}/file').json()
            self.assertEqual(r['learned']['source'] if door == 'task' else r['learned'], f'msg{mid}')
            a = taught.call_args
            asked.append((a.args[1], a.args[4:6], a.args[3].replace(f'msg{mid}', '')))
        self.assertEqual(asked[0], asked[1])            # the same verdict, the same scope, the same item read

    def test_filing_an_unknown_message_is_a_404_not_a_500(self):
        from fastapi.testclient import TestClient
        from taskuary import server
        self.assertEqual(TestClient(server.app).post('/api/messages/999999/file').status_code, 404)


if __name__ == '__main__':
    unittest.main()
