"""THE READS THE AGENT VIEW POLLS answer "unchanged" in one small name (speed round, 2026-11-18). The conversation's `rev` was the one road;
the task's own read and the chat's state, each 5-9 KB and re-read every 3-5 s while an agent works, now take it through the same function
(server._revisioned): the page sends the name of what it holds and gets only that name back while it is still the answer. A working
session's idle clock moves on every read and is outside the name; a real change is a new name at once. Invented people only."""
import json, threading, unittest
from fastapi.testclient import TestClient
from taskuary import general, server

c = TestClient(server.app)
store = server.store


def made():
    tid = store.create_task({'Title': 'Vendor review for Erin', 'Kind': 'general', 'Status': 'open', 'Summary': 'Erin Blake asks for a review'}, 'owner')
    store.add_message({'TaskId': tid, 'ExternalId': f'fx-{tid}', 'Channel': 'email', 'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example',
                       'ToEmail': 'alex@northwind.example', 'Subject': 'Your review?', 'SentAt': '2026-11-10 08:00:00', 'BodyText': 'Hi Alex, a review?', 'Status': 'routed'})
    return tid


class PolledReadsAnswerUnchanged(unittest.TestCase):
    def test_the_task_and_the_chat_answer_only_their_name_while_nothing_changed(self):
        tid = made()
        for path in (f'/api/tasks/{tid}', f'/api/tasks/{tid}/assistant', f'/api/tasks/{tid}/conversation'):
            c.get(path)                       # ...the first read settles what a task derives once (its origin)
            full = c.get(path).json()
            self.assertTrue(full.get('rev'), path)
            again = c.get(path, params={'rev': full['rev']})
            self.assertEqual(again.json(), {'rev': full['rev'], 'same': True}, path)
            self.assertLess(len(again.content), 100, f'{path}: N polls with nothing changed move a name, not the answer')
            self.assertGreater(len(c.get(path).content), 400)

    def test_a_real_change_is_a_new_name_at_once(self):
        tid = made()
        for path in (f'/api/tasks/{tid}', f'/api/tasks/{tid}/assistant'):
            c.get(path); before = c.get(path).json()['rev']
            store.add_message({'TaskId': tid, 'ExternalId': f'fx-more-{before}', 'Channel': 'email', 'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example',
                               'ToEmail': 'alex@northwind.example', 'Subject': 'And one more thing', 'SentAt': '2026-11-10 09:00:00', 'BodyText': 'Also the sheet.', 'Status': 'routed'})
            after = c.get(path, params={'rev': before}).json()
            self.assertFalse(after.get('same'), path)
            self.assertNotEqual(after['rev'], before, path)

    def test_a_changed_chat_poll_sends_only_what_moved_and_the_list_held_with_it_is_the_list_read_whole(self):
        """The judge, round 3: every chat poll ran the catch-up and sent the whole list. A poll names the list it holds: a write from any road
        (a message, his line, a comment no poke announces) is a new name, and the answer is what moved from that list - applied as the page
        applies it (funnelPile.applySince), it is the list read whole."""
        from taskuary import chatlog, funnel_presentation as fp
        tid, path = made(), None
        path = f'/api/tasks/{tid}/conversation'
        held = c.get(path).json()
        def apply(base, d):
            if 'since' not in d: return d
            assert base['rev'] == d['since']
            out = {**{k: v for k, v in base.items() if k not in d['drop']}, **d['set'], 'rev': d['rev']}
            if 'items' in d:
                was, keys = {o['id']: o for o in base['items']}, [o['id'] for o in base['items']]
                if 'order' in d['items']: keys = [x for e in d['items']['order'] for x in (keys[e[0]:e[0] + e[1]] if isinstance(e, list) else [e])]
                out['items'] = [d['items']['rows'].get(k, was.get(k)) for k in keys]
            return out
        writes = [lambda: store.add_message({'TaskId': tid, 'ExternalId': f'fx-poll-{tid}', 'Channel': 'email', 'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example',
                                             'ToEmail': 'alex@northwind.example', 'Subject': 'And one more thing', 'SentAt': '2026-11-10 09:00:00', 'BodyText': 'Also the sheet.', 'Status': 'routed'}),
                  lambda: store.add_comment(tid, 'Alex Doyle', general.WAITING_TYPE, 'Send her the sheet too'),
                  lambda: chatlog.put(store, tid, 'note', 'n-poll', {'text': 'Taskuary checked the connection.'})]
        for w in writes:
            w()
            for _ in range(5):          # ...what the poll asked the worker to catch up is a write of its own: the next poll brings it
                chatlog.settled(10)
                said = c.get(path, params={'rev': held['rev']}).json()
                if said.get('same'): break
                self.assertIn('since', said, 'the list the page held was kept')
                whole = fp._SENT[store][('chat', tid)][said['rev']]
                self.assertLess(len(json.dumps(said, default=str)), len(json.dumps(whole, default=str)))
                held = apply(held, said)
                self.assertEqual(json.loads(json.dumps(held, default=str)), json.loads(json.dumps({**whole, 'rev': said['rev']}, default=str)))
            self.assertEqual(said, {'rev': held['rev'], 'same': True})

    def test_a_sessions_idle_clock_is_not_a_change(self):
        got = {'session': {'sid': 's1', 'idle': 3, 'tail': ['a'], 'busy': True}, 'x': 1}
        a = server._revisioned(got)['rev']
        b = server._revisioned({'session': {'sid': 's1', 'idle': 9, 'tail': ['b'], 'busy': True}, 'x': 1})['rev']
        self.assertEqual(a, b)
        self.assertNotEqual(a, server._revisioned({'session': {'sid': 's1', 'idle': 9, 'busy': False}, 'x': 1})['rev'])


class TheTasksReadAsksEachSettingOnce(unittest.TestCase):
    """task_detail is the page's hot read (every 3 s while an agent works). Its readers each asked the same settings again - the owner's
    addresses, the AI pick, trusted organisations: ~40 of its ~180 queries. Counted, never timed."""
    def queries(self, tid):
        asked = []
        rows = store._rows                      # ...every read ends here (_one is a _rows)
        def _rows(q, p=()): asked.append((threading.current_thread().name, q, tuple(p))); return rows(q, p)
        store._rows = _rows
        try: c.get(f'/api/tasks/{tid}')
        finally: store._rows = rows
        return [(q, p) for who, q, p in asked if who.startswith('AnyIO')]       # ...the request's own thread, not the background ones

    def test_no_setting_is_read_twice_in_one_read(self):
        tid = made(); c.get(f'/api/tasks/{tid}')
        names = [p[0] for q, p in self.queries(tid) if q.startswith('SELECT Value FROM setting WHERE Name=?')]
        self.assertEqual(sorted(n for n in set(names) if names.count(n) > 1), [], 'a setting asked again within one read')

    def test_the_count_does_not_grow_with_the_store(self):
        from taskuary import chatlog
        tid = made(); chatlog.settled(10); c.get(f'/api/tasks/{tid}')       # ...what its mail's own pass writes is that write's, not the read's
        few = len(self.queries(tid))
        for k in range(40): made()
        chatlog.settled(10)
        # ...as warm as the first: making forty tasks takes long enough on a slow runner that a cache of a second had gone cold, and the read
        # asked once more for that, not for the store's size (Windows CI, 2026-11-18: 123 against 122)
        c.get(f'/api/tasks/{tid}')
        self.assertLessEqual(len(self.queries(tid)), few + 2, 'the read of one task asks the same questions whatever else the store holds')

    def test_a_document_is_read_once_and_a_write_inside_the_hold_is_read_fresh(self):
        tid = made(); c.get(f'/api/tasks/{tid}')
        docs = [p for q, p in self.queries(tid) if q.startswith('SELECT Content FROM doc')]
        self.assertEqual([d for d in set(docs) if docs.count(d) > 1], [], 'a document asked again within one read')
        with store.held_settings():
            store.get_doc('soul'); store.save_doc('soul', 'Alex Doyle, Northwind.', 'owner')
            self.assertEqual(store.get_doc('soul'), 'Alex Doyle, Northwind.')

    def test_every_writer_of_a_held_setting_or_document_is_read_fresh_inside_the_hold(self):
        """A WRITE INSIDE THE HOLD WAS READ STALE (robustness review, 2026-11-18): save_doc('learned') reads the old text to diff it line by
        line, after it had dropped its held copy - so it held the OLD text again, and the hold served it after the write. Writers that go
        straight to the table (a setting deleted by name, the task number's mark) dropped nothing at all. Each is read back as written."""
        with store.held_settings():
            store.save_doc('learned', '- Erin Blake prefers a short summary.', 'owner')
            self.assertEqual(store.get_doc('learned'), '- Erin Blake prefers a short summary.')
            store.save_doc('learned', '- Erin Blake prefers a short summary.\n- Gail Moreno signs off on vendors.', 'owner')
            self.assertEqual(store.get_doc('learned'), '- Erin Blake prefers a short summary.\n- Gail Moreno signs off on vendors.')
            store.delete_doc('learned')
            self.assertIsNone(store.get_doc('learned'))
            store.set_setting('owner_name', 'Alex Doyle', 'owner')
            self.assertEqual(store.get_setting('owner_name'), 'Alex Doyle')
            store._exec('UPDATE OR IGNORE setting SET Value=? WHERE Name=?', ('Alex Doyle (Northwind)', 'owner_name'))
            self.assertEqual(store.get_setting('owner_name'), 'Alex Doyle (Northwind)')
            store._exec('DELETE FROM setting WHERE Name=?', ('owner_name',))         # ...as a module that clears its own keys does
            self.assertIsNone(store.get_setting('owner_name'))
            mark = store.get_setting('task_id_mark')
            store.create_task({'Title': 'Vendor sheet for Paula', 'Kind': 'general', 'Status': 'open'}, 'owner')
            self.assertNotEqual(store.get_setting('task_id_mark'), mark, 'the task number mark written under the hold')


# ── ONE ORDER FOR EVERYTHING SERVED OF A TASK (design gap 2, 2026-12-10): the page kept ten copies of one task and picked by when each was asked ──
def test_every_answer_of_a_tasks_chat_is_ordered_and_every_card_row_says_what_draws_it_and_whether_it_waits(tmp_path):
    from unittest import mock
    from taskuary import cardqueue, terminal as term
    from tests.contract.test_cards_stay_contract import OWNER, World, c as cc
    w = World(tmp_path / 'taskuary.db')
    try:
        with mock.patch.dict(term.SESSIONS, {}, clear=True):
            read = lambda: (cardqueue._SEEN.clear(), cc.get(f'/api/tasks/{w.tid}/conversation', headers=OWNER).json())[1]
            cards = lambda got: [k for x in got['items'] for k in ([x] if x['kind'] == 'card' else x.get('cards') or [])]
            w.types('Post that the ledger portal is live, then tell Erin.', 'l-1')
            a = read(); rid = w.post(); b = read()
            assert a['n'] < b['n'] and b['n'][0] > a['n'][0], f"a later answer is a higher n, and a write a higher Rev in it: {a['n']} {b['n']}"
            assert read()['n'] > b['n'], 'two answers of one name are still ordered: the later read is the higher'
            # ...every row that waits says so, and names the one component that draws it: nothing waits that the page cannot draw a button for
            waiting = [k for k in cards(b) if k['waits']]
            assert [k['review'] for k in waiting] == [rid] and all(k.get('component') for k in cards(b)), cards(b)
            assert waiting[0]['component'] == 'act' and waiting[0]['view']['waits'], waiting[0]
            # ...AND HIS PRESS ANSWERS WITH ITS CARD'S ROW, later in that order than every read before it: the page settles the row, and asks nothing
            row = w.press(rid)['row']
            assert row['review'] == rid and row['task'] == w.tid and row['waits'] is False and row['status'] != 'pending' and row['view']['mark'], row
            assert row['n'][1] > b['n'][1], f"the press's row is counted after the read before it: {row['n']} {b['n']}"
            after = read()
            assert after['n'][1] > row['n'][1] and after['n'] > b['n'] and not [k for k in cards(after) if k['waits']], 'and the read after it is newer still, nothing waiting'
    finally: w.close()
