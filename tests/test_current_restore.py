"""Opening Assistant restores, it does not start (PW-162 to PW-164).

Current used to be inferred on the page from the last card in the transcript, so a handled item came back
as live work after a reload. Now the server writes the item down as it is put on the table
(`concierge.set_current`), validates it against the pile when the conversation is read back
(`restore_current`), and clears it - choosing nothing in its place - when the item was settled, closed,
or is simply gone. Reading the state never adds a turn.
"""
import unittest
from datetime import datetime, timedelta
from unittest import mock

from fastapi.testclient import TestClient

from taskuary import concierge, funnel, general, server, terminal
from taskuary.store import MemoryStore


def ago(hours=0): return (datetime.now() - timedelta(hours=hours)).strftime('%Y-%m-%d %H:%M:%S')


def store():
    s = MemoryStore()
    for k in ('calendar_enabled', 'coding_auto_enabled', 'auto_draft_enabled'): s.set_setting(k, '0', 't')
    s.set_setting('team_domains', 'ours.com', 't')
    funnel.invalidate(); funnel.forget_states()
    return s


def asked(s, title='Fix the export', who='Craig', hours=2):
    t = s.create_task({'Title': title, 'Kind': 'coding', 'Status': 'open'}, 'o')
    m = s.add_message({'TaskId': t, 'ExternalId': f'x:{title}', 'ConversationId': f'c:{title}', 'Channel': 'email', 'Subject': title, 'FromName': who,
                       'FromEmail': f'{who.lower()}@vendor.com', 'SentAt': ago(hours), 'BodyText': 'Rows drop.', 'Status': 'routed'})
    return t, m


def client(s):
    patches = [mock.patch.object(server, 'store', s), mock.patch.dict(terminal.SESSIONS, {}, clear=True),
               mock.patch.object(terminal, 'live_sessions', return_value=[]), mock.patch.object(concierge, 'brain', return_value=None)]
    return patches, TestClient(server.app)


class RestoreTests(unittest.TestCase):
    def setUp(self):
        self.s = store()
        self.patches, self.c = client(self.s)
        for p in self.patches: p.start(); self.addCleanup(p.stop)

    def test_a_first_visit_restores_nothing_and_starts_nothing(self):
        asked(self.s)
        st = self.c.get('/api/concierge').json()
        self.assertEqual((st['messages'], st['current']), ([], None))
        self.assertEqual(self.c.get('/api/concierge').json()['messages'], [])                          # reading twice adds nothing
        self.assertEqual(funnel.build(self.s, keep_surfaced=True)['items'][0].get('surfaced'), None)    # nothing was put on the table

    def test_a_reload_restores_the_item_on_the_table_without_a_new_turn(self):
        t, m = asked(self.s)
        nxt = self.c.post('/api/concierge/next', json={}).json()
        key = nxt['item']['key']; self.assertIn(f'msg:{m}', nxt['item']['aliases'])
        before = self.c.get('/api/concierge').json()
        self.assertEqual((before['current']['key'], before['current']['kind'], len(before['messages'])), (key, 'todo', 1))
        again = self.c.get('/api/concierge').json()                                                     # a tab switch, a reload, a reconnect
        self.assertEqual((again['current']['key'], len(again['messages'])), (key, 1))
        self.assertEqual(concierge.current_key(self.s, general.dock_task(self.s)[0]['TaskId']), key)

    def test_a_row_closed_under_the_table_stays_on_it_drawn_as_it_is_now(self):
        """PW-162 cleared Current when its row was settled or closed, and the table emptied under the owner. The row on screen now
        stays on screen as it is now; Next and Back measure from its place (spec 2.1, the closed-Current ruling; 3.5 closes elsewhere)."""
        dock = general.dock_task(self.s)[0]['TaskId']
        t, m = asked(self.s)
        key = self.c.post('/api/concierge/next', json={}).json()['item']['key']
        self.c.post('/api/funnel/settle', json={'key': f'msg:{m}', 'verb': 'done'})
        st = self.c.get('/api/concierge').json()
        self.assertEqual(st['messages'][0]['card']['key'], key)                                         # the card is still in the transcript
        self.assertEqual(concierge.current_key(self.s, dock), key)                                      # ...and still on the table
        t3, m3 = asked(self.s, 'PTO import', 'Erin', 0)
        third = self.c.post('/api/concierge/next', json={'key': f'msg:{m3}'}).json()['item']
        self.assertIn(f'msg:{m3}', third['aliases'])
        self.s.update_task(t3, {'Status': 'done'}, 'owner'); funnel.invalidate()
        st = self.c.get('/api/concierge').json()
        self.assertEqual((st['current']['key'], st['current'].get('closed')), (third['key'], True))    # drawn closed, nothing chosen instead
        self.assertEqual(len([x for x in st['messages'] if x['card']]), 2)                              # no turn was added by the read

    def test_a_named_item_and_the_fyi_handful_are_written_down_too(self):
        t, m = asked(self.s)
        other_t, other_m = asked(self.s, 'Refund for Mrs Garnett', 'Nina', 1)
        self.c.post('/api/concierge/next', json={})
        pulled = self.c.post('/api/concierge/next', json={'key': f'msg:{other_m}'}).json()['item']       # the owner pulled another in
        self.assertIn(f'msg:{other_m}', pulled['aliases'])
        self.assertEqual(self.c.get('/api/concierge').json()['current']['key'], pulled['key'])
        s2 = store(); patches, c2 = client(s2)
        for p in patches: p.start(); self.addCleanup(p.stop)
        for n in range(2):
            mm = s2.add_message({'ExternalId': f'f{n}', 'ConversationId': f'f{n}', 'Channel': 'email', 'Subject': f'FYI {n}', 'FromName': 'Erin',
                                 'FromEmail': 'erin@ours.com', 'SentAt': ago(n), 'BodyText': 'fyi', 'Status': 'filed'})
            s2.add_route(mm, None, 'file', None, 'triage: fyi', [], 'triage')
        batch = c2.post('/api/concierge/next', json={}).json()['item']
        self.assertEqual(batch['kind'], 'fyis')
        cur = c2.get('/api/concierge').json()['current']
        self.assertEqual((cur['key'], cur['kind'], len(cur['items'])), (batch['key'], 'fyis', 2))

    def test_a_task_that_closes_under_an_own_work_row_stays_on_the_table_closed(self):
        """The mail case above already worked: _feed_skip drops a closed row from the pile, so
        validation finds nothing and clears the key. Own work reaches the pile through the processing
        inventory instead, which keeps a closed task as a READ fyi row - still there, so Current went
        on holding a task that had been done for twenty minutes, and the assistant kept offering to
        hand it to an agent (the owner, TQ-0420, 2026-09-07)."""
        from taskuary import ownwork
        dock = general.dock_task(self.s)[0]['TaskId']
        t = self.s.create_task({'Title': 'Research Instinct', 'Kind': 'general', 'Status': 'open'}, 'owner')
        ownwork.ensure(self.s, t, ago(0), 'the assistant started here', 'owner')
        settle = lambda: (self.s.reconcile_processing_membership(fixed_now=ago(0)), funnel.invalidate())
        settle(); self.s.activate_processing_reads(fixed_now=ago(0), live_state=[]); settle()
        key = next(i['key'] for i in funnel.build(self.s, keep_surfaced=True)['items'] if i.get('tid') == t)
        concierge.set_current(self.s, dock, key)
        self.assertEqual(concierge.restore_current(self.s, dock)['key'], key)   # open: it is on the table
        self.s.update_task(t, {'Status': 'done'}, 'owner'); settle()
        self.assertTrue(concierge.restore_current(self.s, dock)['closed'])     # closed elsewhere: it stays on the table, drawn closed
        self.assertEqual(concierge.current_key(self.s, dock), key)

    def test_a_task_already_closed_when_it_was_pulled_stays_on_the_table(self):
        """The case above is a task that closed WHILE it was on the table. A task looked up from search after it closed
        is what the owner asked to see: the read-back cleared it at once, and it left the rail while its card was still
        open (the owner, 2026-10-15)."""
        from taskuary import ownwork
        dock = general.dock_task(self.s)[0]['TaskId']
        t = self.s.create_task({'Title': 'Review the docs cleanup', 'Kind': 'coding', 'Status': 'open'}, 'owner')
        ownwork.ensure(self.s, t, ago(1), 'the assistant started here', 'owner')
        settle = lambda: (self.s.reconcile_processing_membership(fixed_now=ago(0)), funnel.invalidate())
        settle(); self.s.activate_processing_reads(fixed_now=ago(0), live_state=[]); settle()
        key = next(i['key'] for i in funnel.build(self.s, keep_surfaced=True)['items'] if i.get('tid') == t)
        self.s.update_task(t, {'Status': 'done'}, 'owner'); settle()
        self.assertEqual(concierge.surface(self.s, key)['item']['key'], key)      # pulled from search, closed already
        self.assertEqual((concierge.restore_current(self.s, dock) or {}).get('key'), key)
        self.assertEqual(self.c.get('/api/concierge').json()['current']['key'], key)
        self.assertEqual(concierge.current_key(self.s, dock), key)

    def test_being_shown_in_the_chat_does_not_take_it_off_the_table(self):
        """The guard is "over", never "read": an item the assistant puts in the chat IS read, and
        clearing Current on that would empty the table the moment it was set."""
        t, m = asked(self.s)
        shown = self.c.post('/api/concierge/next', json={}).json()['item']
        dock = general.dock_task(self.s)[0]['TaskId']
        self.assertIn(f'msg:{m}', shown['aliases'])
        self.assertEqual(self.c.get('/api/concierge').json()['current']['key'], shown['key'])
        self.assertEqual(concierge.current_key(self.s, dock), shown['key'])

    def test_a_new_chat_has_nothing_on_the_table(self):
        t, m = asked(self.s)
        self.c.post('/api/concierge/next', json={})
        self.c.post('/api/assistant/dock/new')
        st = self.c.get('/api/concierge').json()
        self.assertEqual((st['messages'], st['current']), ([], None))

    def test_a_relaunch_keeps_the_row_on_his_screen_while_its_first_rail_is_built(self):
        # ...locked rule 7 (eval round 2, both engines): a restart between a card and his press opened the new chat, which put the table
        # down - and while the first rail was still built the row's own key was read as nothing - so his open task closed under the card
        t, m = asked(self.s)
        key = self.c.post('/api/concierge/next', json={}).json()['item']['key']
        self.assertTrue(key.startswith('processing:'), key)
        server._new_walk()                                                                               # the relaunch's new chat
        with mock.patch.object(type(self.s), 'rail_cold_building', return_value=True):                   # ...its first rail not built yet
            cold = self.c.get('/api/concierge').json()
        warm = self.c.get('/api/concierge').json()
        self.assertEqual((cold['messages'], cold['current']['key'], cold['current']['tid']), ([], key, t))   # a new chat, the same row up
        self.assertEqual(warm['current']['key'], key)
        self.c.post('/api/assistant/dock/new')                                                           # ...his New chat still puts it down
        self.assertIsNone(self.c.get('/api/concierge').json()['current'])


if __name__ == '__main__':
    unittest.main()
