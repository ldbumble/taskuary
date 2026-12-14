"""THE WALK AND THE RAIL ARE ONE ORDER (an owner screenshot, 2026-10-20). A task whose coding agent was working stood on the table and
was drawn at the bottom of its section, below rows a day younger. Since 2026-10-21 there is no Agents working section: every open
task is under Tasks, an agent at work on it or not (a spinning ring on its icon says which), and the walk takes them all in the
rail's order - oldest first. Next from the row on the table brings the row directly below it, whatever its agent is doing
(railwalk, the walk has one owner, 2026-10-30)."""
import os, tempfile, time, unittest
from unittest import mock

from taskuary import funnel, lanes
from taskuary.store import SQLiteStore

from railwalk_rows import RowWalk


class WalkOrderIsRailOrder(unittest.TestCase):
    def setUp(self):
        self.s = SQLiteStore(os.path.join(tempfile.mkdtemp(), 'walk.db'))
        # the rail's order is the server's (funnel._order): bands, then oldest first inside one
        self.items = funnel._order([
            dict(key='task:1', tid=1, lane='working', order_band=2, since='2026-10-19 08:00:00'),   # its agent working
            dict(key='task:3', tid=3, lane='yours', order_band=2, since='2026-10-20 09:00:00'),
            dict(key='task:2', tid=2, lane='yours', order_band=2, since='2026-10-19 20:00:00'),
        ])
        self.w = RowWalk(self.s, self.items); self.addCleanup(self.w.close)

    def test_the_rail_draws_every_task_oldest_first_whatever_its_agent_is_doing(self):
        self.assertEqual([i['key'] for i in self.items], ['task:1', 'task:2', 'task:3'])
        self.assertEqual({lanes.level_of(i) for i in self.items}, {'task'})

    def test_the_walk_starts_on_the_first_row_even_with_its_agent_working(self):
        self.assertEqual(self.w.start(), 'task:1')

    def test_a_task_its_agent_is_working_stays_in_tasks_when_the_agent_asks_or_stops(self):
        for lane in ('working', 'blocked', 'stopped', 'saved', 'queued'):
            self.assertEqual(lanes.level_of({'lane': lane, 'tid': 1}), 'task', lane)

    def test_next_moves_on_and_the_task_stays_in_tasks(self):
        self.w.start()
        self.assertEqual(self.w.next(), 'task:2')
        self.assertEqual(self.w.read, [], 'Next on a task writes nothing: it stays in its place under Tasks (rule 4)')
        self.assertEqual(lanes.level_of(self.items[0]), 'task')
        self.assertEqual(self.w.start(), 'task:1', 'a new walk starts at the top, the task Next walked past included')
        self.items[1] = self.items[1] | {'deferred': True}           # Remind me puts task:2 in For later - the rail built again, a new row
        self.assertEqual(lanes.level_of(self.items[1]), 'later')
        self.assertEqual(self.w.next('task:1'), 'task:3', 'For later is off the walk\'s line')


def test_next_walks_the_rail_built_since_the_line_it_held_a_row_landed_above_the_batch_is_never_passed():
    """"fyi skipped first one??" (the owner's live app, 2026-12-11). Tasks had one row; under FYI a chat line from a person, 17 h old, then
    six mails. Next from the task opened the six mails as one batch - the chat line above them was passed over. The walk answered off the
    line its last move held (railwalk._known), five minutes old, from before triage had finished the chat line: it was still settling
    then, off the walk's line. The page had drawn the rail built since, the chat line at its arrival place. Whatever wrote since emptied
    the pile's cache, and the held line won over the newer build. The walk goes down the rail as it was last built: the newer of the two."""
    from datetime import datetime, timedelta
    from taskuary import railwalk
    s = SQLiteStore(os.path.join(tempfile.mkdtemp(), 'walk.db'))
    s.set_setting('fyi_batch', '6', 'owner')
    now = datetime(2026, 12, 11, 9, 0, 0)
    at = lambda h: (now - timedelta(hours=h)).strftime('%Y-%m-%d %H:%M:%S')
    task = dict(key='task:1', tid=1, lane='yours', order_band=2, arrived_at=at(30))
    chat = dict(key='msg:10', mid=10, lane='fyi', kind='fyi', order_band=4, channel='whatsapp', who='Erin Blake', arrived_at=at(17))
    mails = [dict(key=f'msg:{20 + n}', mid=20 + n, lane='fyi', kind='fyi', order_band=4, channel='email', who='Ledger CI',
                  title=f'[northwind/ledger] Run failed: nightly {n}', arrived_at=at(16 - n)) for n in range(6)]
    later = [dict(key=f'msg:{40 + n}', mid=40 + n, lane='fyi', kind='fyi', order_band=4, channel='email', who='Gail Moreno',
                  arrived_at=at(5 - n)) for n in range(3)]
    triaging = dict(chat, lane='triaging', settling=True)                    # ...as the move before held it: triage still deciding
    built = funnel._order([task, chat, *mails, *later])                       # ...and the rail built since, the page's own read
    w = RowWalk(s, built)
    try:
        with mock.patch.dict(railwalk._HAND, clear=True), mock.patch.dict(funnel._KNOWN), mock.patch.dict(funnel._CACHE):
            railwalk.open(s, 'task:1')
            railwalk._hold(s, funnel._order([task, triaging, *mails, *later]))
            funnel._KNOWN.update(store=s, pile={'items': built}, began=time.perf_counter())
            funnel.invalidate(written=True, store=s)                           # an agent at work wrote: the pile's cache let go
            walked, frm = [], 'task:1'
            while True:
                out = railwalk.next(s, frm, rows=railwalk._known(s))           # the page's Next (server.walk_next)
                if not (out.get('item') or {}).get('key'): break
                frm = out['item']['key']; walked += railwalk.members_of(frm)
        fyi = [r['key'] for r in built if r['key'] != 'task:1']
        assert walked[0] == 'msg:10', f'Next from the task passed over the chat line above the batch: {walked}'
        assert walked == fyi, 'every row walked once, in the order the rail draws it'
    finally: w.close()


if __name__ == '__main__': unittest.main()
