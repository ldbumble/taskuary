"""A CLOSED TASK THAT NEW MAIL REOPENS ARRIVES NOW (an owner screenshot, 2026-10-28). A task made two months before came back on a
chat this morning and sat on the table, and the rail's age column read "68d": its arrival was still the task's creation. The rail
orders and ages rows by arrival (2026-10-23) - a reopened task's arrival is the line that brought it back. An old task nothing
reopened keeps its age, and a reply on an open one is +N, never a move."""
import unittest
from unittest import mock
from taskuary import funnel, ingest, processing_unread, timewords
from test_funnel import ago, ahead, mail, store


def rail(s):
    s.reconcile_processing_membership(fixed_now=ago(0)); funnel.invalidate()
    with mock.patch('taskuary.terminal.live_sessions', return_value=[]):
        return processing_unread.build(s, live_state=[], include_read=True)['items']


def old_task(s, title, days, who='Erin Blake', email='erin@vendor.example'):
    tid = s.create_task({'Title': title, 'Kind': 'task', 'Status': 'open'}, 'owner')
    s.cx.execute('UPDATE task SET CreatedAt=? WHERE TaskId=?', (ago(days=days), tid)); s.cx.commit()
    mail(s, title, who=who, email=email, hours=days * 24, tid=tid, conv=f'chat:{tid}', channel='teams')
    return tid


class ReopenedArrivesNow(unittest.TestCase):
    def setUp(self):
        self.s = s = store()
        self.quiet = old_task(s, 'Send the vendor the Q3 export', 3, who='Gail Moreno', email='gail@vendor.example')
        self.back = old_task(s, 'Will the connector work with the ledger?', 68)
        s.update_task(self.back, {'Status': 'done'}, 'owner')
        m = mail(s, 'Will the connector work with the ledger?', body='One more: will it connect with the portal too?', hours=0.1,
                 tid=self.back, conv=f'chat:{self.back}', channel='teams')
        ingest._reopen(s, self.back, {'from_name': 'Erin Blake', 'subject': 'Will it connect with the portal too?'}, 'router',
                       {'intent': 'reply_only'})
        self.sent = s.get_message(m)['SentAt'] if hasattr(s, 'get_message') else ago(0.1)
        self.rows = {i['tid']: i for i in rail(s) if i.get('tid') in (self.quiet, self.back)}

    def test_the_reopened_task_arrives_with_the_line_that_reopened_it(self):
        at = self.rows[self.back]['arrived_at']
        self.assertEqual(str(at)[:16], str(self.sent)[:16])
        self.assertLess(timewords.mins(at), 30)          # the age column's "< 30m" (timeWords.band), not "68d"

    def test_an_old_task_nothing_reopened_keeps_its_age(self):
        self.assertGreater(timewords.mins(self.rows[self.quiet]['arrived_at']), 3 * 24 * 60 - 5)

    def test_the_rail_and_the_walk_order_follow_the_new_arrival(self):
        rows = sorted(self.rows.values(), key=funnel.order_key)       # one key for the rail, desktop Next and phone Next
        self.assertEqual([r['tid'] for r in rows], [self.quiet, self.back])

    def test_a_reply_after_the_reopen_does_not_move_it(self):
        before = self.rows[self.back]['arrived_at']
        m = mail(self.s, 'Will the connector work with the ledger?', body='Also the census?', hours=0.01, tid=self.back,
                 conv=f'chat:{self.back}', channel='teams')
        self.s._exec('UPDATE message SET CreatedAt=? WHERE MessageId=?', (ahead(1), m))   # a later poll - under the store's lock, as every write: the chat log's worker shares the connection
        self.assertEqual(next(i for i in rail(self.s) if i.get('tid') == self.back)['arrived_at'], before)

    def test_funnel_stamps_the_same_arrival_for_a_row_without_one(self):
        for tid in (self.back, self.quiet):
            self.assertEqual(processing_unread.arrival(self.s, self.s.get_task(tid), self.s.list_messages(tid)), self.rows[tid]['arrived_at'])

    def test_the_tasks_list_says_the_rails_arrival(self):
        """ONE ARRIVAL (the code judge, round 3: three of them - the list's, the rail's and the page's): the Tasks list aged a reopened task from
        the reopen itself where the rail aged it from the line that reopened it."""
        from taskuary import server
        with mock.patch.object(server, 'store', self.s), mock.patch('taskuary.terminal.live_sessions', return_value=[]):
            got = {t['TaskId']: t['ArrivedAt'] for t in server.tasks()['data']}
        for tid in (self.back, self.quiet): self.assertEqual(str(got[tid]), str(self.rows[tid]['arrived_at']), tid)


class OneReopen(unittest.TestCase):
    """ONE REOPEN (general.reopen): a line owed him on a closed task, his own typing, a batch item someone wrote on - each brings it back the
    same way. Triage's own reopen read only done, so a task he let go stayed closed, and kept a Remind me date that held it under For later."""
    def test_every_door_brings_a_closed_task_back_the_same_way(self):
        from taskuary import general, remind
        s = store()
        for st in ('done', 'dropped'):
            a, b = (s.create_task({'Title': 'Budget', 'Kind': 'task', 'Status': 'open', 'RemindAt': ahead(3 * 24 * 60)}, 'owner') for _ in range(2))
            for t in (a, b): s.update_task(t, {'Status': st}, 'owner')
            ingest._reopen(s, a, {'from_name': 'Erin Blake', 'subject': 'One more question'}, 'router', {'intent': 'reply_only'})
            general.reopen(s, b, 'owner')
            seen = [(s.get_task(t)['Status'], remind.waiting(s.get_task(t))) for t in (a, b)]
            self.assertEqual(seen, [('open', False)] * 2, st)


if __name__ == '__main__': unittest.main()


def test_a_task_he_let_go_comes_back_when_its_sender_writes_again_and_a_folded_one_does_not():
    """LET IT GO IS STILL HIS TASK (the owner, 2026-10-25: nothing important stays closed). A task put down with Let it go is dropped, and
    a dropped task was read as "folded away": the sender's next mail on that thread opened a new task beside it, or nothing. Only a task
    FOLDED into another (a batch combined, a duplicate folded) stays put - its work lives on where it went."""
    from taskuary import concierge
    s = store()
    let = s.create_task({'Title': 'Chase the Payworth refund', 'Kind': 'task', 'Status': 'open'}, 'owner')
    mail(s, 'Payworth refund', who='Ray Colton', email='ray@vendor.example', hours=30, tid=let, conv='email:refund')
    concierge.close_task(s, let, 'owner', save=False, status='dropped', note='Let it go - nobody is chasing this further.')
    folded, into = (s.create_task({'Title': t, 'Kind': 'task', 'Status': 'open'}, 'owner') for t in ('Trainly seats', 'Trainly seats, all'))
    mail(s, 'Trainly seats', who='Gail Moreno', email='gail@vendor.example', hours=30, tid=folded, conv='email:seats')
    concierge.close_task(s, folded, 'router', save=False, status='dropped')
    s.audit('task', folded, ingest.FOLDED, 'router', detail={'into': into})
    r = ingest.identity_route(s, {'conversation_id': 'email:refund', 'channel': 'email'})
    assert r['decision'] == 'attach' and r['task_id'] == let and r.get('reopen'), r
    assert ingest.joinable(s, let) == let and ingest.joinable(s, let, shut=False) is None
    assert ingest._reopen(s, let, {'from_name': 'Ray Colton', 'subject': 'Refund still missing'}, 'router', {'intent': 'reply_only'})
    assert s.get_task(let)['Status'] == 'open'
    assert ingest.identity_route(s, {'conversation_id': 'email:seats', 'channel': 'email'})['decision'] == 'create'
    assert ingest.joinable(s, folded) is None
