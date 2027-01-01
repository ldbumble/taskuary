"""A Remove acts at once, and is taken back (recentlydeleted.py; the owner, 2026-10-21: no "are you sure").

Remove report, Remove workflow, a routing rule's bin, Remove profile, Remove connection, a mailbox's bin and Sign out each asked
first and could not be undone. Each now runs on the press, keeps what it took, and Undo / Restore puts it back as it was. Reports,
workflows, rules and profiles stay under Recently deleted for 30 days; a connection's sign-in only for the Undo line's minutes."""
import json, time, unittest
from unittest import mock
from fastapi.testclient import TestClient
from taskuary import config, recentlydeleted as rd, server, vault
from taskuary.store import MemoryStore

DAY = 86400


class RecentlyDeletedTests(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore()
        self.cfg = {**server.cfg, 'agents': {}, 'cli_connections': {}}
        for p in (mock.patch.object(server, 'store', self.s), mock.patch.object(server, 'cfg', self.cfg),
                  mock.patch.object(config, 'save', lambda cfg: None)):
            p.start(); self.addCleanup(p.stop)
        self.c = TestClient(server.app)

    def report(self, title='AP ageing', **cfg):
        return self.s.save_source({'Channel': 'report', 'Address': title, 'Active': 1,
                                   'ConfigJson': json.dumps({'type': 'sql', 'title': title, 'daily_at': '07:00', **cfg})}, 'test')

    def test_a_report_is_removed_at_once_and_restored_exactly_under_its_old_id(self):
        sid = self.report()
        before = self.s.get_source(sid)
        out = self.c.delete(f'/api/sources/{sid}').json()
        self.assertEqual((out['ok'], out['title'], out['kind']), (True, 'AP ageing', 'report'))
        self.assertIsNone(self.s.get_source(sid))                                      # gone from every reader at once
        listed = self.c.get('/api/deleted').json()['data']
        self.assertEqual([(d['id'], d['kind'], d['title'], d['days_left']) for d in listed], [(out['deleted'], 'report', 'AP ageing', 29)])
        self.assertEqual(self.c.post(f"/api/deleted/{out['deleted']}/restore").status_code, 200)
        self.assertEqual(self.s.get_source(sid), before)                               # its id, its config, its switch
        self.assertEqual(self.c.get('/api/deleted').json()['data'], [])
        self.assertEqual(self.c.post(f"/api/deleted/{out['deleted']}/restore").status_code, 404)   # restored once is restored

    def test_the_list_names_a_report_and_a_workflow_apart_and_a_mailbox_is_an_undo_line_alone(self):
        wf = self.s.save_source({'Channel': 'report', 'Address': 'Vendor setup', 'Active': 1,
                                 'ConfigJson': json.dumps({'type': 'agent', 'access': 'write', 'title': 'Vendor setup'})}, 'test')
        box = self.s.save_source({'Channel': 'email', 'Address': 'alex@northwind.example', 'Active': 1}, 'test')
        self.assertEqual(self.c.delete(f'/api/sources/{wf}').json()['kind'], 'workflow')
        undo = self.c.delete(f'/api/sources/{box}').json()
        self.assertEqual([d['kind'] for d in self.c.get('/api/deleted').json()['data']], ['workflow'])
        self.assertEqual([d['kind'] for d in self.c.get('/api/deleted', params={'kinds': 'workflow,source'}).json()['data']], ['source', 'workflow'])
        self.c.post(f"/api/deleted/{undo['deleted']}/restore")
        self.assertEqual(self.s.get_source(box)['Address'], 'alex@northwind.example')

    def test_restore_takes_a_new_id_when_its_old_one_was_given_to_another(self):
        sid = self.report()
        did = self.c.delete(f'/api/sources/{sid}').json()['deleted']
        other = self.report('Cash position')                                           # sqlite hands the freed id back out
        self.c.post(f'/api/deleted/{did}/restore')
        titles = sorted(json.loads(r['ConfigJson'])['title'] for r in self.s.list_sources(active_only=False))
        self.assertEqual([t for t in titles if t in ('AP ageing', 'Cash position')], ['AP ageing', 'Cash position'])
        self.assertEqual(json.loads(self.s.get_source(other)['ConfigJson'])['title'], 'Cash position')

    def test_thirty_days_on_it_goes_for_good(self):
        sid = self.report()
        did = self.c.delete(f'/api/sources/{sid}').json()['deleted']
        self.assertEqual(rd.purge(self.s, time.time() + 29 * DAY), [])
        self.assertEqual(rd.purge(self.s, time.time() + 31 * DAY), [did])
        self.assertEqual(self.c.post(f'/api/deleted/{did}/restore').status_code, 404)

    def test_a_rule_is_removed_and_restored(self):
        pid = self.s.save_policy({'Name': 'Mute the newsletter', 'Kind': 'sender', 'Pattern': 'news@vendor.example', 'Action': 'ignore',
                                  'Active': 1}, 'test')
        out = self.c.delete(f'/api/policies/{pid}').json()
        self.assertEqual((out['kind'], out['title']), ('rule', 'Mute the newsletter'))
        self.assertEqual(self.s.list_policies(active_only=False), [])
        self.c.post(f"/api/deleted/{out['deleted']}/restore")
        self.assertEqual([(p['PolicyId'], p['Name']) for p in self.s.list_policies()], [(pid, 'Mute the newsletter')])

    def _mail_card(self):
        cid = self.s.save_connector({'Type': 'imap', 'Name': 'Northwind mail', 'ConfigJson': json.dumps({'host': 'mail.northwind.example'}),
                                     'Secret': 'app-password', 'Active': 1}, 'test')
        box = self.s.save_source({'Channel': 'email', 'Address': 'alex@northwind.example', 'ConnectorId': cid, 'Active': 1}, 'test')
        return cid, box

    def test_remove_connection_wipes_at_once_and_undo_puts_its_sign_in_and_mailboxes_back(self):
        cid, box = self._mail_card()
        sealed = self.s._one('SELECT Secret FROM connector WHERE ConnectorId=?', (cid,))['Secret']
        with mock.patch.object(vault, 'forget') as forget:
            out = self.c.post(f'/api/connectors/{cid}/reset').json()
            # a card added beside the catalogue's own is taken off the list whole (the owner, 2026-11-05: "it should go away")
            self.assertTrue(out['gone'])
            self.assertEqual((self.s.get_connector(cid), self.s.get_source(box)['Active']), (None, 0))
            self.assertEqual(self.c.get('/api/deleted').json()['data'], [])          # an Undo line's, never Recently deleted's
            self.c.post(f"/api/deleted/{out['deleted']}/restore")
            forget.assert_not_called()
        self.assertEqual(self.s._one('SELECT Secret FROM connector WHERE ConnectorId=?', (cid,))['Secret'], sealed)
        self.assertEqual((self.s.get_connector(cid)['Active'], self.s.get_source(box)['Active']), (1, 1))
        self.assertEqual(json.loads(self.s.get_connector(cid)['ConfigJson'])['host'], 'mail.northwind.example')

    def test_a_card_added_after_a_remove_never_takes_the_removed_cards_place(self):
        # the connections hammer (2026-11-18): a second mail card removed, another added within the Undo line's minutes - the new one was
        # given the removed card's id, and Undo then wrote the old card's password and settings over the new card, its mailbox with it
        cid, box = self._mail_card()
        out = self.c.post(f'/api/connectors/{cid}/reset').json()
        self.assertTrue(out['gone'])
        new = self.c.post('/api/connectors', json={'Type': 'imap', 'Name': 'Erin mail', 'Secret': 'erins-password',
                                                   'ConfigJson': json.dumps({'host': 'mail.vendor.example'})}).json()['connectorId']
        self.assertNotEqual(new, cid)
        self.assertEqual(self.c.post(f"/api/deleted/{out['deleted']}/restore").status_code, 200)
        self.assertEqual(self.s.get_connector(new, with_secret=True)['Secret'], 'erins-password')
        self.assertEqual(json.loads(self.s.get_connector(new)['ConfigJson'])['host'], 'mail.vendor.example')
        self.assertEqual((self.s.get_connector(cid)['Name'], self.s.get_connector(cid, with_secret=True)['Secret']), ('Northwind mail', 'app-password'))
        self.assertEqual(self.s.get_source(box)['ConnectorId'], cid)

    def test_a_removed_connections_sign_in_is_forgotten_once_its_undo_has_passed(self):
        cid, _ = self._mail_card()
        sealed = self.s._one('SELECT Secret FROM connector WHERE ConnectorId=?', (cid,))['Secret']
        self.c.post(f'/api/connectors/{cid}/reset')
        with mock.patch.object(vault, 'forget') as forget:
            rd.purge(self.s, time.time() + rd.UNDO_SECONDS - 5); forget.assert_not_called()
            rd.purge(self.s, time.time() + rd.UNDO_SECONDS + 5); forget.assert_called_once_with(sealed)

    def test_chatgpt_sign_out_is_at_once_and_the_session_is_ended_at_openai_only_after_undo_passed(self):
        cid = self.s.save_connector({'Type': 'chatgpt', 'Name': 'ChatGPT', 'Active': 1, 'Secret': 'refresh-1',
                                     'ConfigJson': json.dumps({'host_id': 'h1', 'account': 'alex@northwind.example', 'client_id': 'app'})}, 'test')
        from taskuary import chatgptauth
        with mock.patch.object(chatgptauth, 'revoke') as revoke:
            out = self.c.post(f'/api/connectors/{cid}/chatgpt/signout').json()
            self.assertEqual((out['kind'], self.s.get_connector(cid)['HasSecret'], self.s.get_connector(cid)['Active']), ('signout', 0, 0))
            self.assertEqual(json.loads(self.s.get_connector(cid)['ConfigJson']), {'host_id': 'h1'})
            revoke.assert_not_called()                                                 # a revoked session could never be undone
            self.c.post(f"/api/deleted/{out['deleted']}/restore")
            self.assertEqual(json.loads(self.s.get_connector(cid)['ConfigJson'])['account'], 'alex@northwind.example')
            self.assertEqual(self.s.get_connector(cid, with_secret=True)['Secret'], 'refresh-1')
            out = self.c.post(f'/api/connectors/{cid}/chatgpt/signout').json()
            rd.purge(self.s, time.time() + rd.UNDO_SECONDS + 5)
            revoke.assert_called_once()
            self.assertEqual(revoke.call_args[0], ({'host_id': 'h1', 'account': 'alex@northwind.example', 'client_id': 'app'}, 'refresh-1'))

    def test_microsoft_sign_out_is_undone_with_its_account(self):
        cid = self.s.save_connector({'Type': 'outlook', 'Name': 'Outlook mail', 'Active': 1, 'Secret': 'rt-1',
                                     'ConfigJson': json.dumps({'auth': 'user', 'account': 'alex@northwind.example', 'tenant_id': 't'})}, 'test')
        out = self.c.post(f'/api/connectors/{cid}/ms/signout').json()
        self.assertEqual(json.loads(self.s.get_connector(cid)['ConfigJson']), {'tenant_id': 't'})
        self.c.post(f"/api/deleted/{out['deleted']}/restore")
        self.assertEqual(json.loads(self.s.get_connector(cid)['ConfigJson'])['account'], 'alex@northwind.example')
        self.assertEqual((self.s.get_connector(cid)['Active'], self.s.get_connector(cid)['HasSecret']), (1, 1))

    def test_a_cli_disconnected_comes_back_with_the_profiles_that_ran_on_it(self):
        self.cfg['cli_connections']['claude'] = {'cmd': 'claude', 'args': ['-p']}
        self.cfg['agents']['coding'] = {'kind': 'coding', 'provider': 'cli:claude', 'cmd': 'claude'}
        from taskuary import cli_connections, pathcache
        with mock.patch.object(cli_connections, 'sync'), mock.patch.object(pathcache, 'forget'):
            out = self.c.delete('/api/cli/connections/claude', params={'detach': 1}).json()
            self.assertNotIn('claude', self.cfg['cli_connections']); self.assertNotIn('provider', self.cfg['agents']['coding'])
            self.c.post(f"/api/deleted/{out['deleted']}/restore")
        self.assertEqual(self.cfg['cli_connections']['claude'], {'cmd': 'claude', 'args': ['-p']})
        self.assertEqual(self.cfg['agents']['coding']['provider'], 'cli:claude')

    def test_a_cli_connected_again_is_signed_out_first_and_asked_for_its_account(self):
        """The owner, 2027-01-01: "i sgined into the wrong account. i hit disconnect and then connect it just puts back the same thing"."""
        from taskuary import cli_connections, clisetup, pathcache
        ran, conn = [], {'cmd': 'grok', 'args': []}
        class Done:
            def wait(self, t=None): return 0
        with mock.patch.object(cli_connections, 'sync'), mock.patch.object(pathcache, 'forget'), mock.patch.object(clisetup, 'own_sign_in', lambda n: True), \
                mock.patch.object(clisetup, 'argv', lambda n: [n]), mock.patch.object(clisetup, 'agent_env', dict), mock.patch.object(clisetup, 'signed_in', lambda n: None), \
                mock.patch('taskuary.spawn.agent', lambda a, **k: ran.append(a) or Done()):
            self.cfg['cli_connections']['grok'] = dict(conn)
            out = self.c.delete('/api/cli/connections/grok', params={'detach': 1}).json()
            self.assertEqual(ran, [], 'Undo can still bring it back whole')
            self.assertTrue(self.c.put('/api/cli/connections/grok', json=conn).json()['signin'], 'the page opens the sign-in')
            self.assertEqual(ran, [['grok', 'logout']])
            self.assertEqual(self.c.post(f"/api/deleted/{out['deleted']}/restore").status_code, 404, 'its Undo is over')
            self.assertFalse(self.c.put('/api/cli/connections/grok', json=conn).json()['signin'], 'an edit of a connected one asks nothing')
            # ...and left disconnected, it is signed out once its Undo has passed
            self.c.delete('/api/cli/connections/grok', params={'detach': 1})
            rd.purge(self.s, now=time.time() + 99999)
            self.assertEqual(ran, [['grok', 'logout']] * 2)

    def _shared(self, name):
        "A CLI whose sign-in the agents share with his terminal, connected: (what ran as him, what ran as the agents' user, its command)."
        from taskuary import cli_connections, clis, clisetup, pathcache, spawn
        him, agents, cmd = [], [], clis.row(name)['cmd']
        class Done:
            def wait(self, t=None): return 0
        for p in (mock.patch.object(cli_connections, 'sync'), mock.patch.object(pathcache, 'forget'), mock.patch.object(clisetup, 'own_sign_in', lambda n: False),
                  mock.patch.object(clisetup, 'argv', lambda n: [n]), mock.patch.object(clisetup, 'agent_env', dict), mock.patch.object(clisetup, 'account', lambda n: ''),
                  mock.patch.object(clisetup, 'signed_in', lambda n: None), mock.patch.object(spawn, 'output', lambda a, t, **k: him.append(a) or (0, '')),
                  mock.patch.object(spawn, 'agent', lambda a, **k: agents.append(a) or Done())): p.start(); self.addCleanup(p.stop)
        self.cfg['cli_connections'][name] = {'cmd': cmd, 'args': []}
        return him, agents, {'cmd': cmd, 'args': []}

    def test_a_cli_that_shares_his_terminals_sign_in_is_signed_out_there_once_its_undo_has_passed(self):
        for name, words in (('cursor', ['logout']), ('devin', ['auth', 'logout']), ('muse', ['logout'])):
            him, agents, conn = self._shared(name)
            row = next(r for r in self.c.get('/api/cli/connections').json()['data'] if r['name'] == name)
            self.assertEqual(row['signs_out'], 'terminal', 'its card says so before the press')
            out = self.c.delete(f'/api/cli/connections/{name}', params={'detach': 1}).json()
            self.assertEqual(him, [], 'Undo can still bring it back whole')
            self.c.post(f"/api/deleted/{out['deleted']}/restore"); rd.purge(self.s, now=time.time() + 99999)
            self.assertEqual(him, [], 'taken back, it stays signed in')
            self.c.delete(f'/api/cli/connections/{name}', params={'detach': 1}); rd.purge(self.s, now=time.time() + 99999)
            self.assertEqual((him, agents), ([[name, *words]], []))

    def test_opencode_is_signed_out_of_each_provider_it_holds(self):
        import os, tempfile
        from pathlib import Path
        him, _, _ = self._shared('opencode')
        d = tempfile.mkdtemp(); (Path(d) / 'opencode').mkdir(); (Path(d) / 'opencode' / 'auth.json').write_text('{"deepseek": {}, "zhipuai": {}}')
        with mock.patch.dict(os.environ, {'XDG_DATA_HOME': d}):
            self.c.delete('/api/cli/connections/opencode', params={'detach': 1}); rd.purge(self.s, now=time.time() + 99999)
        self.assertEqual(him, [['opencode', 'auth', 'logout', 'deepseek'], ['opencode', 'auth', 'logout', 'zhipuai']])

    def test_connect_after_disconnect_asks_for_the_account_however_long_after_and_an_undo_does_not(self):
        for name in ('cursor', 'gemini'):                    # ...one with a sign-out of its own, and one with none
            _, _, conn = self._shared(name)
            self.c.delete(f'/api/cli/connections/{name}', params={'detach': 1}); rd.purge(self.s, now=time.time() + 99999)
            put = lambda: self.c.put(f'/api/cli/connections/{name}', json=conn).json()['signin']
            self.assertTrue(put()); self.assertFalse(put(), 'an edit of a connected one asks nothing')
            out = self.c.delete(f'/api/cli/connections/{name}', params={'detach': 1}).json()
            self.c.post(f"/api/deleted/{out['deleted']}/restore")
            self.assertEqual(json.loads(self.s.get_setting(rd.LEFT)), [])

    def test_one_connected_again_by_another_road_keeps_its_sign_in(self):
        from taskuary import config
        him, _, conn = self._shared('cursor')
        self.c.delete('/api/cli/connections/cursor', params={'detach': 1})
        with mock.patch.object(config, 'load', lambda *a, **k: {'cli_connections': {'cursor': conn}}): rd.purge(self.s, now=time.time() + 99999)
        self.assertEqual(him, [])

    def test_a_hub_post_removed_is_under_recently_deleted_too_and_either_shelf_brings_it_back(self):
        """The owner, 2026-11-02: removing a Hub post puts it on the Recently deleted shelf. The Hub's own removed shelf keeps working,
        and the two never disagree: put back from either, it is off both."""
        from taskuary import handbook
        lid = handbook.post(self.s, 'Finance closes on the first Wednesday', 'The bank feed has settled by then.', 'payroll', 'decision', 'owner')['LoreId']
        out = self.c.post(f'/api/hub/{lid}/retire').json()
        self.assertEqual((out['retired'], out['kind'], out['title']), (True, 'hub post', 'Finance closes on the first Wednesday'))
        self.assertEqual(self.s.lore_get(lid)['Status'], 'retired')                         # ...on the Hub's own removed shelf, as ever
        self.assertEqual([(d['kind'], d['title']) for d in self.c.get('/api/deleted').json()['data']],
                         [('hub post', 'Finance closes on the first Wednesday')])
        self.assertEqual(self.c.post(f"/api/deleted/{out['deleted']}/restore").status_code, 200)
        self.assertEqual(self.s.lore_get(lid)['Status'], 'live')
        again = self.c.post(f'/api/hub/{lid}/retire').json()                                # ...and from the Hub's own shelf:
        self.c.post(f'/api/hub/{lid}/restore')
        self.assertEqual((self.s.lore_get(lid)['Status'], self.c.get('/api/deleted').json()['data']), ('live', []))
        self.assertEqual(self.c.post(f"/api/deleted/{again['deleted']}/restore").status_code, 404)


if __name__ == '__main__':
    unittest.main()
