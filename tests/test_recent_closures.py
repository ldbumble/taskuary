"""What was already answered reaches the judge that decides whether to answer it again.

A scheduled check reported the same two Spendly export failures every run. Yesterday's agent found the
cause (two facilities divested, SPENDLY closed their accounts, nothing to fix) and the task closed. The
next run opened a fresh coding task and started a fresh agent - which read that determination in its
own context file and reported that the previous day had already handled it (TQ-0668 -> TQ-0672,
2026-09-22). The block existed; only the coding agent was ever shown it. Now the judge is shown it first.
"""
import json, unittest
from unittest import mock
from datetime import datetime, timedelta

from taskuary import context, ingest
from taskuary.store import MemoryStore


def ago(days, hours=0):
    return (datetime.now() - timedelta(days=days, hours=hours)).strftime('%Y-%m-%d %H:%M:%S')


DETERMINATION = ('AGENT REPORT\nDetermination: The export failures are SPENDLY-side business closures for divested '
                 'facilities Fairview (66) and Lakeside (67), not token expiry. No code fix was needed.')


def _closed_task(s, title, when, conv=None, sender=None, status='done', report=DETERMINATION):
    tid = s.create_task({'Title': title, 'Summary': 'the ask', 'Kind': 'coding'}, 'router')
    if conv or sender:
        s.add_message({'ExternalId': f'x{tid}', 'Channel': 'report', 'ConversationId': conv,
                       'FromEmail': sender, 'Subject': title, 'SentAt': when, 'TaskId': tid, 'BodyText': 'b'})
    if report: s.add_comment(tid, 'coding', 'agent', report)
    s.update_task(tid, {'Status': status}, 'owner')
    with s.lock:          # ...as every direct write takes it: the store's own threads write on this connection too (CI, macOS, 2026-12-11)
        s.cx.execute('UPDATE task SET ClosedAt=? WHERE TaskId=?', (when, tid)); s.cx.commit()
    return tid


class RecentClosureTests(unittest.TestCase):
    def test_a_closure_on_this_thread_arrives_with_what_it_found(self):
        s = MemoryStore()
        tid = _closed_task(s, 'Spendly exports failing for two facilities', ago(0, 8), conv='report:4')
        [hit] = context.recent_closures(s, {'conversation_id': 'report:4', 'subject': 'Process Error Check - 2 rows'})
        self.assertEqual(hit['ref'], f'TQ-{tid:04d}')
        self.assertEqual((hit['why'], hit['how']), ('the same thread', 'done'))
        self.assertIn('divested', hit['ended'])
        self.assertNotIn('AGENT REPORT', hit['ended'], 'the label is not the finding')

    def test_a_closed_task_is_shown_by_what_it_was_about_last_not_by_its_first_message(self):
        "Opened by 'any update?', a day's thread had become the vendor's outage ticket: a chat line naming the vendor was not tied to it."
        s = MemoryStore(); tid = _closed_task(s, 'Erin follows up on the outage', ago(1), sender='erin@northwind.example', report='')
        s._exec('UPDATE task SET ThreadJson=? WHERE TaskId=?', (json.dumps({'asking': 'Payworth is working on the outage Erin reported.'}), tid))
        [hit] = context.recent_closures(s, {'from_email': 'erin@northwind.example', 'subject': 'x', 'body': 'Is Payworth taking care of this?'})
        self.assertEqual(hit['ended'], 'Payworth is working on the outage Erin reported.')

    def test_the_same_failure_again_is_weighed_against_who_closed_it_what_was_found_and_the_look_still_set(self):
        "The owner, 2026-12-30: ten tasks of one job failing every run - each he closed, the next run opened another."
        from taskuary import chatlog, checkback, concierge
        s = MemoryStore(); tid = _closed_task(s, 'Ledger export sign-in failed', ago(0, 2), conv='report:4', report=''); s.update_task(tid, {'Status': 'open'}, 'owner')
        with mock.patch.object(chatlog, '_newest_turn', return_value={'Body': '{"text": "Payworth refuses our sign-in. It waits for their case 41."}'}):
            checkback.set_check(s, tid, datetime.now() + timedelta(hours=5), 'Whether Payworth answered case 41')
            concierge.close_task(s, tid, 'owner', note='Waiting on Payworth.')
            [hit] = context.recent_closures(s, {'conversation_id': 'report:4', 'subject': 'x'})
        self.assertEqual(hit['closed_by'], 'the owner'); self.assertIn('Whether Payworth answered', hit['looks_again']); self.assertIn('waits for their case 41', hit['ended'])
        other = _closed_task(s, 'Rota sheet', ago(0, 1), conv='report:9'); [hit] = context.recent_closures(s, {'conversation_id': 'report:9', 'subject': 'x'})
        self.assertFalse({'closed_by', 'looks_again'} & set(hit), 'nothing is said where nothing is known')

    def test_the_window_closes(self):
        """Three days (context.RECENT_DAYS): a check that repeats does it in hours, and last week's
        closure is history - which the agent's own file already carries in full (past_work)."""
        s = MemoryStore()
        _closed_task(s, 'Spendly exports failing for two facilities', ago(4), conv='report:4')
        self.assertEqual(context.recent_closures(s, {'conversation_id': 'report:4', 'subject': 'x'}), [])

    def test_an_open_task_is_not_a_closure(self):
        s = MemoryStore()
        tid = s.create_task({'Title': 'Spendly exports failing', 'Kind': 'coding'}, 'router')
        s.add_message({'ExternalId': 'o1', 'Channel': 'report', 'ConversationId': 'report:4', 'TaskId': tid,
                       'Subject': 'Spendly exports failing', 'SentAt': ago(0, 2), 'BodyText': 'b'})
        self.assertEqual(context.recent_closures(s, {'conversation_id': 'report:4', 'subject': 'x'}), [])

    def test_a_dropped_task_counts_and_says_it_was_dropped(self):
        """"We looked and it was nothing" is evidence too - and it is not the same as "done"."""
        s = MemoryStore()
        _closed_task(s, 'Spendly exports failing', ago(1), conv='report:4', status='dropped', report='')
        [hit] = context.recent_closures(s, {'conversation_id': 'report:4', 'subject': 'x'})
        self.assertEqual(hit['how'], 'dropped')
        self.assertIn('the ask', hit['ended'], 'with no agent report, the ask it was closed on')

    def test_the_thread_outranks_the_subject_and_the_sender_and_the_list_is_capped(self):
        s = MemoryStore()
        for i in range(3): _closed_task(s, f'Spendly export failures {i}', ago(1), sender='ops@x.com')
        _closed_task(s, 'Spendly exports failing for two facilities', ago(1, 2))
        want = _closed_task(s, 'Nothing alike at all', ago(2), conv='report:4')
        hits = context.recent_closures(s, {'conversation_id': 'report:4', 'subject': 'Spendly export failures 1',
                                           'from_email': 'ops@x.com'})
        self.assertEqual(len(hits), context.RECENT)
        self.assertEqual(hits[0]['ref'], f'TQ-{want:04d}')
        self.assertEqual(hits[0]['why'], 'the same thread')

    def test_one_shared_word_is_not_a_match(self):
        s = MemoryStore()
        _closed_task(s, 'Invoice approval for the Springfield lease', ago(1))
        self.assertEqual(context.recent_closures(s, {'subject': 'Springfield plumbing quote'}), [])

    def test_a_reports_own_earlier_task_outranks_another_sources_task_that_shares_its_words(self):
        """The run said "Pay ... timed out", its tasks said "Payworth timeout"; three mails sharing "export" and
        "check" with the run took every seat, and a recurring timeout opened a task on every run (2026-10-09)."""
        s = MemoryStore()
        for i, t in enumerate(('Approve the export check batch', 'Export check for the bills portal', 'Phishing check export due')):
            _closed_task(s, t, ago(0, 2 + i), sender=f'p{i}@northwind.example')
        want = _closed_task(s, 'Recurring Payworth timeout failures', ago(1), conv='report:4')
        run = {'channel': 'report', 'conversation_id': 'report:4', 'subject': 'Process Error Check - Errors',
               'body': 'Pay Employee Changes Export failed: timed out. Export check run 12.'}
        hits = context.recent_closures(s, run)
        self.assertEqual((hits[0]['ref'], hits[0]['why']), (f'TQ-{want:04d}', 'the same report'))


class JudgeSeesItTests(unittest.TestCase):
    def test_the_arrival_carries_the_closure_and_the_field_is_explained(self):
        s = MemoryStore()
        _closed_task(s, 'Spendly exports failing for two facilities', ago(0, 8), conv='report:4')
        seen = {}
        def llm(sys_, usr_, **k):
            seen['sys'], seen['usr'] = sys_, json.loads(usr_)
            return '{"intent": "fyi", "why": "TQ-0001 already answered this", "title": "t", "summary": "s"}'
        s.save_doc('triage', 'Judge it. Answer intent and why.', 'owner')      # a document that names no signals
        ingest.ingest_message(s, {'external_id': 'r1', 'channel': 'report', 'source_name': 'Process Error Check',
                                  'conversation_id': 'report:4', 'subject': 'Process Error Check - 2 rows',
                                  'sent_at': ago(0), 'body': 'Spendly User Export failed: 67 and 66 - 403 Business is not open'},
                              llm=llm)
        closed = seen['usr'].get('recently_closed')
        self.assertTrue(closed, 'the judge was handed what was already answered')
        self.assertIn('divested', closed[0]['ended'])
        self.assertIn('recently_closed is work on this thread', seen['sys'],
                      'a document that never names the field still gets it explained (triage.FIELDS)')

if __name__ == '__main__':
    unittest.main()
