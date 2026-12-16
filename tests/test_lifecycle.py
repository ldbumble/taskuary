"""The whole loop, one scenario, no model: a mail arrives and is triaged -> it is in the pipe -> the chat
opens with the day -> the owner starts and the item comes out onto the table -> the owner hands it to the
coding agent in words -> the coding agent works (in hand, at the top), stops to ask (front, card), finishes (the watcher
says so, offers the report) -> its reply waits for the yes -> approving sends it, and only that -> Mark done
closes the task -> the pipe is empty and says so. Every state is asserted where the owner would see it: the pile, the chat, the
task. If any link breaks, this is the test that says which."""
import unittest
from datetime import datetime, timedelta
from unittest import mock

from fastapi.testclient import TestClient

from taskuary import buttons, concierge, funnel, general, railwalk, server, terminal, verdicts
from taskuary.store import MemoryStore
from taskuary.testing import mailbox


def ago(hours=0, minutes=0): return (datetime.now() - timedelta(hours=hours, minutes=minutes)).strftime('%Y-%m-%d %H:%M:%S')


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.s = mailbox(MemoryStore())
        self.s.upsert_agent('coding', 'coding', 'cli', '{}')     # config.toml seeds one at boot
        for k in ('calendar_enabled', 'coding_auto_enabled', 'auto_draft_enabled'): self.s.set_setting(k, '0', 't')
        funnel.invalidate(); funnel.forget_states()
        self.no_model = mock.patch.object(concierge, 'brain', return_value=None); self.no_model.start(); self.addCleanup(self.no_model.stop)

    def chat(self):
        return [(h['role'], h['text'][:70], (h['card'] or {}).get('kind')) for h in concierge.history(self.s, general.dock_task(self.s)[0]['TaskId'])]

    def test_from_mail_to_closed_task(self):
        s = self.s
        # 1. a person asks; triage made it a coding task with nobody on it
        t = s.create_task({'Title': 'T&E portal', 'Kind': 'coding', 'Status': 'open'}, 'router')
        m = s.add_message({'TaskId': t, 'ExternalId': 'x:te', 'ConversationId': 'te', 'Channel': 'email', 'Subject': 'RE: T&E Portal', 'FromName': 'Craig',
                           'FromEmail': 'craig@northwind.example', 'SentAt': ago(1), 'BodyText': 'I still see Bulk approve - can you turn it off?', 'Status': 'routed'})
        s.add_route(m, t, 'create', .9, 'a concrete ask', [], 'router')
        with mock.patch('taskuary.terminal.live_sessions', return_value=[]):
            p = funnel.pile(s, force=True)
        self.assertEqual([(i['kind'], i['lane'], i['coding']) for i in p['items']], [('todo', 'yours', True)])
        # 2. the chat opens with the day, nothing on the table yet
        opened = concierge.open_day(s)
        self.assertTrue(opened['opened']); self.assertEqual(opened['card']['n'], 1)
        # 3. the owner starts; the item comes onto the table - its card carries it, the line only names it (2026-10-21)
        with mock.patch('taskuary.terminal.live_sessions', return_value=[]):
            out = concierge.surface(s, only='mail')
        self.assertIn(f'msg:{m}', out['item']['aliases'])
        self.assertEqual(out['say'], f"Next up: {out['item']['ref']}.")
        # 4. the owner decides in words: the model names the hand-off, it comes back as a PROPOSAL with every
        #    word of the ask, and only the click on its button starts the agent (PW-123/124)
        #    ...on the phone's road: on the desk the same words light the row's Send to agent (test_assistant_router)
        with mock.patch('taskuary.terminal.live_sessions', return_value=[]), concierge.delivering(concierge.PHONE):
            said = concierge.say(s, 'send it to the coding agent and find out why the old fix did not stick', key=f'msg:{m}',
                                 llm=lambda *a, **k: 'On it.\nCALL: {"kind": "coding_agent", "params": {"text": "find out why the old fix did not stick"}}')
        self.assertIsNone(said['decision']); prop = said['proposal']
        self.assertEqual((prop['kind'], prop['target'], prop['params']['kind']), ('task.create_from_message', m, 'coding'))
        self.assertIn('old fix did not stick', prop['params']['instructions'])
        with mock.patch.object(server, 'store', s), mock.patch('taskuary.terminal.live_sessions', return_value=[]), \
             mock.patch.object(server, 'dispatch_message', return_value={'taskId': t, 'ref': f'TQ-{t:04d}', 'dispatch': 'started', 'started': True}) as dispatch:
            ran = TestClient(server.app).post(f"/api/operations/{prop['id']}/execute", json={'version': prop['version']}).json()
        self.assertEqual(ran['status'], 'done'); self.assertEqual(dispatch.call_count, 1)
        # ...the introduction is the model's when there is one (PW-153); this walk has none, so the facts spoke
        self.assertFalse(concierge.INTRO_AI)     # the introduction is the facts, instant (2026-09-07)
        self.assertIn(buttons.label('coding_agent'), said['say'])                              # the proposal names the press (no "until you say yes", 2026-11-02)
        self.assertIn(f"Done - {buttons.label('coding_agent')}", ran['receipt'])                       # ...and the receipt what did
        self.assertNotIn('Done - ', self.chat()[-1][1])                  # ...which is no line in the chat (the owner, 2026-10-22)
        # 5. the coding agent works: the item is a task under Tasks like any other, under the agent's key, and the walk takes it
        # in its place (the owner, 2026-10-21); the watcher says so.
        # The watcher only believes a state that HOLDS (funnel.DWELL, so a moment of quiet is not "it
        # stopped") - this walk changes state on purpose, line by line, so it opts out of the wait.
        dwell = mock.patch.object(funnel, 'DWELL', 0); dwell.start(); self.addCleanup(dwell.stop)
        working = [{'taskId': t, 'agent': 'coding', 'label': 'coding', 'started': ago(0), 'idle': 2, 'waiting': False, 'tail': ['reading…']}]
        s.update_task(t, {'Status': 'in_progress'}, 'router')
        with mock.patch('taskuary.terminal.live_sessions', return_value=working):
            funnel.announce(s)                                                   # first look remembers
            p = funnel.pile(s, force=True)
            self.assertIn(f'agent:{t}', railwalk.top(s)['aliases'])
        self.assertEqual([(f'agent:{t}' in i['aliases'], i['lane']) for i in p['items']], [(True, 'working')])
        # 6. it stops to ask: front of the pipe, a line in the chat with the card
        parked = [dict(working[0], idle=120, waiting=True, state='asking', tail=['Remove Bulk Deny as well? (y/n)'])]
        with mock.patch('taskuary.terminal.live_sessions', return_value=parked):
            ev = funnel.pile(s, force=True)['events']
            self.assertEqual([e['kind'] for e in ev], ['asking'])
            self.assertEqual(railwalk.top(s)['kind'], 'agent')
            out = railwalk.start(s)                                              # Walk: from the top (the walk has one owner, 2026-10-30)
        self.assertEqual(out['item']['kind'], 'agent'); self.assertEqual(out['say'], f"Next up: {out['item']['ref']}.")
        self.assertIn('Remove Bulk Deny as well?', str(out['item']))          # the question is on its card, not restated beside it
        # 7. it finishes with a report and drafts the reply; the watcher offers the report, the pipe holds the draft
        s.add_comment(t, 'coding', 'agent', 'AGENT REPORT' + chr(10) + 'Summary: removed Bulk Approve and Deny; deployed.')
        r = s.add_review({'TaskId': t, 'MessageId': m, 'Kind': 'reply', 'DraftText': 'Done - both are off now.', 'Status': 'pending'})
        s.update_task(t, {'Status': 'waiting'}, 'coding')
        with mock.patch('taskuary.terminal.live_sessions', return_value=[]):
            p = funnel.pile(s, force=True)
        self.assertEqual([(i['kind'], i['lane']) for i in p['items']], [('review', 'approve')])
        self.assertIn('removed Bulk Approve and Deny', p['items'][0]['summary'])
        with mock.patch('taskuary.terminal.live_sessions', return_value=[]):
            out = railwalk.start(s)
        self.assertEqual(out['item']['rid'], r); self.assertEqual(out['say'], f"Next up: {out['item']['ref']}.")
        self.assertIn('removed Bulk Approve and Deny', str(out['item']))
        self.assertNotIn(buttons.label('approve'), [c['label'] for c in out['chips']])   # the rail never approves: the card in the task is the one press
        # 8. approving SENDS - and only sends (the owner, 2026-10-18: "sending and closing are two steps"); Mark done closes the
        #    task, and the pipe empties and says so
        sent = {'channel': 'email', 'to': ['craig@northwind.example'], 'cc': []}
        with mock.patch('taskuary.outbound.reply_to_message', return_value=sent), mock.patch('taskuary.terminal.live_sessions', return_value=[]):
            done = verdicts.decide(s, s.get_review(r), 'approve', 'Done - both are off now.', None, 'owner')
        self.assertTrue(done['ok']); self.assertNotIn(s.get_task(t)['Status'], ('done', 'dropped'))
        with mock.patch('taskuary.terminal.live_sessions', return_value=[]):
            self.assertTrue(concierge.close_task(s, t, 'owner'))
        self.assertEqual(s.get_task(t)['Status'], 'done')
        with mock.patch('taskuary.terminal.live_sessions', return_value=[]):
            p = funnel.pile(s, force=True)
            self.assertEqual([e['kind'] for e in p['events']], ['done'])        # the watcher saw it close - and says nothing (PW-165)
            self.assertEqual([a for a in p['alerts'] if a.get('notice')], [])    # a finished task waits on nobody: the strip is clear
            self.assertEqual(p['items'], [])
            out = concierge.surface(s)
        self.assertIsNone(out['item']); self.assertEqual(out['say'], concierge.ALL_DONE)
        # 9. the whole conversation reads as the day it was
        roles = self.chat()
        # ...the watcher wrote no card of its own, and a walk's move keeps no line of the row it brought up (railwalk._present, 2026-12-14)
        self.assertEqual([c for _, _, c in roles if c], ['brief', 'proposal'])
        self.assertEqual([r for r, _, _ in roles].count('user'), 1)

    def test_first_agent_started_after_a_quiet_watch_is_announced_and_carries_its_session(self):
        """Opening Assistant with no sessions is still its first look; a later start is news."""
        s = self.s
        t = s.create_task({'Title': 'July financials', 'Kind': 'coding', 'Status': 'open'}, 'router')
        m = s.add_message({'TaskId': t, 'ExternalId': 'x:financials', 'ConversationId': 'financials',
                           'Channel': 'email', 'Subject': 'RE: July financials', 'FromName': 'Paula',
                           'SentAt': ago(minutes=30), 'BodyText': 'Please adjust these.', 'Status': 'routed'})
        s.add_route(m, t, 'create', .9, 'a concrete ask', [], 'router')
        with mock.patch.object(funnel, 'DWELL', 0), mock.patch('taskuary.terminal.live_sessions', return_value=[]):
            self.assertEqual(funnel.pile(s, force=True)['events'], [])       # Assistant is already watching
        live = [{'taskId': t, 'agent': 'coding', 'label': 'coding', 'sid': 'live123', 'mode': 'terminal',
                 'started': ago(), 'idle': 1, 'waiting': False, 'tail': ['working on it']}]
        s.update_task(t, {'Status': 'in_progress'}, 'owner')
        with mock.patch.object(funnel, 'DWELL', 0), mock.patch('taskuary.terminal.live_sessions', return_value=live):
            p = funnel.pile(s, force=True)
        self.assertEqual([e['kind'] for e in p['events']], ['working'])
        item = next(i for i in p['items'] if i.get('tid') == t)
        self.assertIn(f'agent:{t}', item['aliases'])
        self.assertEqual((item['lane'], item['agent'], item['sid']), ('working', 'Agent', 'live123'))

    def test_the_page_walks_the_same_loop(self):
        s = self.s
        t = s.create_task({'Title': 'Invoice question', 'Kind': 'coding', 'Status': 'waiting'}, 'router')
        m = s.add_message({'TaskId': t, 'ExternalId': 'x:inv', 'ConversationId': 'inv', 'Channel': 'email', 'Subject': 'Invoice 4471', 'FromName': 'Sam',
                           'FromEmail': 'sam@vendor.com', 'SentAt': ago(2), 'BodyText': 'Can you resend invoice 4471?', 'Status': 'routed'})
        r = s.add_review({'TaskId': t, 'MessageId': m, 'Kind': 'reply', 'DraftText': 'Resent - see attached.', 'Status': 'pending'})
        with mock.patch.object(server, 'store', s), mock.patch.dict(terminal.SESSIONS, {}, clear=True), \
             mock.patch('taskuary.outbound.reply_to_message', return_value={'channel': 'email', 'to': ['sam@vendor.com'], 'cc': []}):
            c = TestClient(server.app)
            self.assertTrue(c.post('/api/concierge/open').json()['opened'])
            nxt = c.post('/api/concierge/next', json={'only': 'mail'}).json()
            self.assertEqual(nxt['item']['rid'], r)
            pile = c.get('/api/funnel/pile?force=1').json()
            self.assertEqual((pile['items'][0]['key'], pile['walk']['on']), (nxt['item']['key'], nxt['item']['key']))   # on the table, still in the pipe
            # the words are read by the model and light the draft's own Send; the press sends (the owner, 2026-10-19)
            with mock.patch.object(concierge, 'brain', return_value=lambda *a, **k: 'Sending it.\nCALL: {"kind": "approve", "params": {}}'):
                said = c.post('/api/concierge/say', json={'text': 'looks good, send it', 'key': f'review:{r}'}).json()
            self.assertIsNone(said['decision']); self.assertNotIn('proposal', said)
            self.assertEqual((said['light']['verb'], said['light']['label']), ('approve', buttons.label('approve')))
            self.assertEqual(s.get_review(r)['Status'], 'pending')                                            # nothing sent on the words
            prop = c.post('/api/operations', json={'kind': 'review.approve', 'target': r, 'params': {}}).json()   # the press
            ran = c.post(f"/api/operations/{prop['id']}/execute", json={'version': prop['version']}).json()
            self.assertEqual(ran['status'], 'done')
            self.assertEqual(c.get(f'/api/tasks/{t}').json()['task']['Status'], 'waiting')                 # sent, and still open
            self.assertEqual([x['verb'] for x in ran['chips']], ['close', 'next'])                          # ...its receipt: Mark done, Next
            done = c.post('/api/operations', json={'kind': 'task.complete', 'target': t, 'params': {}}).json()
            self.assertEqual(c.post(f"/api/operations/{done['id']}/execute", json={'version': done['version']}).json()['status'], 'done')
            self.assertEqual(c.get(f'/api/tasks/{t}').json()['task']['Status'], 'done')
            self.assertEqual(c.get('/api/funnel/pile?force=1').json()['items'], [])
            self.assertEqual(c.post('/api/concierge/next', json={}).json()['say'], concierge.ALL_DONE)


if __name__ == '__main__':
    unittest.main()
