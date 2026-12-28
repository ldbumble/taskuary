"""The owner's own promise, judged from sent mail, is a task on them with its date (spec 2026-10-12, build step 1).
The Advisor stops raising a promise that is already a row: one thing, one place."""
import json, unittest
from datetime import datetime, timedelta

from taskuary import assistant, memory, owed
from taskuary.store import MemoryStore
from tests.sentjudge_fixture import judged
from tests.legacy_promise import promise_task

ME, GAIL = 'alex@northwind.example', 'gail@northwind.example'
def _ago(days=0, hours=0): return (datetime.now() - timedelta(days=days, hours=hours)).strftime('%Y-%m-%d %H:%M:%S')
def _day(days=0): return (datetime.now() + timedelta(days=days)).strftime('%Y-%m-%d')


def _store():
    s = MemoryStore()
    for k in ('calendar_enabled', 'coding_auto_enabled'): s.set_setting(k, '0', 't')
    s.set_setting('owner_email', ME, 't')
    return s


N = [0]
def _theirs(s, body, days, conv):
    N[0] += 1
    return s.add_message({'ExternalId': f't{N[0]}', 'ConversationId': conv, 'Channel': 'email', 'SourceName': ME, 'Subject': 'Revised budget',
                          'FromName': 'Gail Moreno', 'FromEmail': GAIL, 'SentAt': _ago(days), 'BodyText': body, 'Status': 'filed'})


def _mine(s, body, days, conv):
    N[0] += 1
    return s.add_message({'ExternalId': f'm{N[0]}', 'ConversationId': conv, 'Channel': 'email', 'SourceName': ME, 'Subject': 'Re: Revised budget',
                          'FromName': 'Alex Doyle', 'FromEmail': ME, 'SentAt': _ago(days), 'BodyText': body, 'Status': 'context'})


class PromiseTaskTests(unittest.TestCase):
    def test_a_promise_is_owed_once_and_delivery_closes_it(self):
        # A PROMISE IS OWED, NOT A TASK (the owner, 2026-12-12): one row of the ledger, read once, closed by the mail that delivers it
        s = _store()
        _theirs(s, 'Can I have the revised budget?', 4, 'c1'); m1 = _mine(s, "I'll send the revised budget Friday", 3, 'c1')
        judged(s, {'revised budget Friday': {'promise': True, 'what': 'send the revised budget', 'due': _day(2)}})
        self.assertIsNone(s.promise_task(m1))
        self.assertEqual([(r['Who'], r['What'], r['Due']) for r in owed.rows(s)], [(GAIL, 'send the revised budget', _day(2))])
        judged(s, {'revised budget Friday': {'promise': True, 'what': 'send the revised budget', 'due': _day(2)}})
        self.assertEqual(len(owed.rows(s, open_=False)), 1)                       # once
        _mine(s, 'Here is the revised budget, attached.', 1, 'c1')
        judged(s, {'attached': {'delivers': [f'm{m1}']}})
        self.assertEqual(owed.rows(s), [])

    def test_delivery_never_closes_a_promise_task_under_live_work_or_a_waiting_draft(self):
        """Sent mail that delivers a promise closed its task by a plain status write: an agent the owner had put on it (queued, or
        running) kept working a closed task, and a reply drafted on it went where no page shows a pending review. An automatic close
        asks workerstate.live_work and what still waits on the owner first - the task stays open, said on it, for Mark done."""
        for shape in ('agent', 'draft'):
            s = _store()
            _theirs(s, 'Can I have the revised budget?', 4, f'c-{shape}'); m1 = _mine(s, "I'll send the revised budget Friday", 3, f'c-{shape}')
            judged(s, {'revised budget Friday': {'promise': True, 'what': 'send the revised budget', 'due': _day(2)}})
            tid = promise_task(s, m1, 'send the revised budget', _day(2))        # ...a promise task from before 2026-12-12
            if shape == 'agent': s.enqueue_dispatch(tid, None, 'claude', 'the owner sent it to an agent')
            else: s.add_review({'TaskId': tid, 'MessageId': m1, 'Kind': 'draft', 'Status': 'pending', 'Origin': 'agent', 'DraftText': 'Here it is, Gail.'})
            _mine(s, 'Here is the revised budget, attached.', 1, f'c-{shape}')
            judged(s, {'attached': {'delivers': [f'm{m1}']}})
            self.assertEqual(s.get_task(tid)['Status'], 'open', shape)
            self.assertTrue(any('delivered' in c['Body'] and 'open' in c['Body'] for c in s.list_comments(tid)), shape)

    def test_a_promise_with_no_date_has_no_due_and_a_second_pass_makes_no_second_task(self):
        s = _store()
        _theirs(s, 'Can you sort the refund?', 4, 'c2'); m1 = _mine(s, 'Leave it with me', 3, 'c2')
        judged(s, {'Leave it with me': {'promise': True, 'what': 'sort the refund', 'due': None}})
        promise_task(s, m1, 'sort the refund', None)
        tasks = [t for t in s.list_tasks() if str(t.get('SourceRef') or '').startswith('promise:')]
        self.assertEqual(len(tasks), 1); self.assertIsNone(tasks[0]['DueAt'])

    def test_the_advisor_does_not_raise_a_promise_that_is_already_a_task(self):
        s = _store()
        _theirs(s, 'Can I have the revised budget?', 4, 'c3'); m1 = _mine(s, "I'll send the revised budget Friday", 3, 'c3')
        s.put_sent_verdict(m1, 'c3', False, True, 'send the revised budget', _day(-1), 'test')    # judged, no task yet
        self.assertEqual([c['kind'] for c in assistant.followups(s, 24, want=('promise',))], ['promise'])
        promise_task(s, m1, 'send the revised budget', _day(-1))
        self.assertEqual(assistant.followups(s, 24, want=('promise',)), [])


class PromiseContextTests(unittest.TestCase):
    """The review (2026-10-12): a promise task opened with a title and nothing else - no recipient, no thread."""
    def test_a_promise_task_names_who_and_carries_its_thread(self):
        s = _store()
        _theirs(s, 'Can I have the revised budget?', 4, 'c4'); m1 = _mine(s, "I'll send the revised budget Friday", 3, 'c4')
        t = s.get_task(promise_task(s, m1, 'send the revised budget', _day(2)))
        self.assertIn('Gail', t['Summary']); self.assertIn('Revised budget', t['Summary'])
        self.assertEqual(t['Source'], 'email')

    def test_a_promise_made_in_a_chat_says_no_empty_subject(self):
        """The owner, 2026-10-14: "what is this text that looks weird??" - a WhatsApp promise read `re "" you would`."""
        s = _store()
        msg = lambda ext, who, mail, body, days, st: s.add_message({'ExternalId': ext, 'ConversationId': 'wa1', 'Channel': 'whatsapp', 'SourceName': ME,
                                                                  'Subject': '', 'FromName': who, 'FromEmail': mail, 'SentAt': _ago(days),
                                                                  'BodyText': body, 'Status': st})
        msg('w0', 'Gail Moreno', GAIL, 'Can you run the tests?', 4, 'filed'); m1 = msg('w1', 'Alex Doyle', ME, "I'll run the tests", 3, 'context')
        s.put_sent_verdict(m1, 'wa1', False, True, 'run the tests', None, 'test')
        raised = assistant.followups(s, 24, want=('promise',))
        self.assertEqual(len(raised), 1); self.assertNotIn('""', raised[0]['text'] + raised[0]['facts'])
        t = s.get_task(promise_task(s, m1, 'run the tests', None))
        self.assertEqual(t['Summary'], f"You told Gail Moreno on {_ago(3)[:10]} you would run the tests.")
        self.assertEqual(s.get_message(m1)['TaskId'], t['TaskId'])


class PromiseStaysOnItsTaskTests(unittest.TestCase):
    """The owner, 2026-11-10: a promise in their own reply "stays on the task it was sent from" - a check-back there, no second task.
    The reply to an open ask had become a second row on the rail, owing the same thing as the ask it answered."""
    def on(self, s, conv, **task):
        tid = s.create_task({'Title': 'Revised budget for Gail', 'Kind': 'general', 'Status': 'open', 'Assignee': 'owner', **task}, 't')
        ask, m1 = _theirs(s, 'Can I have the revised budget?', 4, conv), _mine(s, "I'll send the revised budget Friday", 3, conv)
        s._exec('UPDATE message SET TaskId=? WHERE MessageId IN (?,?)', (tid, ask, m1))
        return tid, m1

    def judge(self, s): judged(s, {'revised budget Friday': {'promise': True, 'what': 'send the revised budget', 'due': _day(2)}})

    def test_a_reply_sent_from_an_open_task_keeps_its_promise_there(self):
        s = _store(); tid, m1 = self.on(s, 'c7'); self.judge(s)
        self.assertIsNone(s.promise_task(m1)); self.assertEqual([t['TaskId'] for t in s.list_tasks()], [tid])
        t = s.get_task(tid)
        self.assertEqual((t['DueAt'], t['CheckBackAt'][:10]), (_day(2), _day(2)))
        self.assertIn('the promise to Gail Moreno to send the revised budget', t['CheckBackWhat'])
        self.assertEqual(assistant.followups(s, 24, want=('promise',)), [])       # one thing, one place: it is that task's row
        # ...and sending it leaves the agent nothing to look for that morning
        _mine(s, 'Here is the revised budget, attached.', 1, 'c7')
        judged(s, {'attached': {'delivers': [f'm{m1}']}})
        self.assertFalse(s.get_task(tid).get('CheckBackAt'))

    def test_a_promise_kept_on_a_task_that_then_closed_is_raised_with_that_task_and_its_status(self):
        """A promise kept on the open task it was answered from; the task did the work and was closed, and no mail of his said so. The
        Advisor was told "nothing you have sent since delivers it" and nothing of the task - so it raised finished work as still owed."""
        from taskuary.store import task_ref
        s = _store(); tid, m1 = self.on(s, 'c7b'); self.judge(s)
        self.assertEqual(assistant.followups(s, 24, want=('promise',)), [])
        s.update_task(tid, {'Status': 'done'}, 't')
        facts = [c['facts'] for c in assistant.followups(s, 24, want=('promise',))]
        self.assertEqual(len(facts), 1)
        self.assertIn('nothing you have sent since delivers it', facts[0]); self.assertIn(f'On {task_ref(tid)}, done.', facts[0])

    def test_the_agents_own_check_back_is_left_alone(self):
        from taskuary import checkback
        s = _store(); tid, m1 = self.on(s, 'c8')
        checkback.set_check(s, tid, _day(1), 'Gail Moreno confirmed the budget meeting', 'agent')
        self.judge(s)
        self.assertIsNone(s.promise_task(m1))
        self.assertEqual(s.get_task(tid)['CheckBackWhat'], 'Gail Moreno confirmed the budget meeting')
        self.assertIn('Promised Gail Moreno to send the revised budget', memory.of_task(s, tid))      # ...owed there, read by its agent

    def test_a_coding_task_gets_the_day_and_its_check_back_and_the_promise_is_owed_there(self):
        s = _store(); tid, m1 = self.on(s, 'c9', Kind='coding'); self.judge(s)
        t = s.get_task(tid)
        self.assertEqual((s.promise_task(m1), t['DueAt'], t.get('CheckBackAt') or ''), (None, _day(2), f'{_day(2)} 07:00:00'))      # ...and it comes back by itself that morning, as on a chat task
        self.assertEqual([r['Task'] for r in owed.rows(s)], [tid])
        from taskuary import chatlog
        chatlog.catch_up(s, tid)
        self.assertNotIn('will check back', json.dumps(chatlog.serve(s, tid)['items']))     # ...a row, not a line in the chat

    def test_a_reply_on_a_closed_task_keeps_its_promise_there(self):
        # the owner, 2026-12-12: "Instead of a promise being a new task, it should open the task the promise was on" - its day is a check-back
        # on the closed task, which comes back for it that morning (checkback.due reopens a done task)
        s = _store(); tid, m1 = self.on(s, 'c10', Status='done'); self.judge(s)
        self.assertIsNone(s.promise_task(m1)); self.assertEqual([t['TaskId'] for t in s.list_tasks()], [tid])
        self.assertEqual(str(s.get_task(tid).get('CheckBackAt') or '')[:10], _day(2))
        self.assertEqual([r['Task'] for r in owed.rows(s)], [tid])