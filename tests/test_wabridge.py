"""The WhatsApp bridge, managed by Taskuary: install if needed, start detached, report the phase -
so neither a person nor an agent runs a server in the foreground and waits on it."""
import json, os, threading, unittest
from pathlib import Path
from unittest import mock
from fastapi.testclient import TestClient
from tests.waiting import stays, until
from taskuary import server, wabridge
from taskuary.store import MemoryStore

c_api = TestClient(server.app)


NODE = ('node.exe', '"C:\\Program Files\\nodejs\\node.exe" bridge.mjs')     # what Windows says a bridge is


class BridgeManagerTests(unittest.TestCase):
    def setUp(self):
        wabridge._STATE.update(phase='idle', detail='', pid=None, at=0.0)
        if wabridge._LOCK.locked(): wabridge._LOCK.release()
        self.addCleanup(setattr, wabridge, '_GRACE_OWED', False)     # start_configured owes it; never leak it into a later poll

    def test_a_bridge_started_by_hand_is_found_by_its_port_and_restarted(self):
        """The owner's bridge predated the code that reports the paired number; only a restart picks the
        new code up, and the manager never started that process - so it finds it by the port."""
        netstat = 'Active Connections\n\n  Proto  Local Address          Foreign Address        State           PID\n  TCP    0.0.0.0:135            0.0.0.0:0              LISTENING       1234\n  TCP    127.0.0.1:8977         0.0.0.0:0              LISTENING       4242\n'
        # port() and the launched-pids file are pinned: with os.name faked to 'nt', reading either builds a WindowsPath, which Linux and macOS refuse
        with mock.patch.object(wabridge.os, 'name', 'nt'), mock.patch.object(wabridge.subprocess, 'run', return_value=mock.Mock(stdout=netstat)) as run, \
             mock.patch.object(wabridge, '_proc', return_value=NODE), mock.patch.object(wabridge, 'port', return_value=8977), \
             mock.patch.object(wabridge, '_pids_file', side_effect=OSError('not on this machine')),              mock.patch.object(wabridge, '_status', return_value={'code': 'old'}):           # ...this home's: it answers its token
            self.assertEqual(wabridge.pid_on_port(8977), 4242)
            with mock.patch.object(wabridge, 'start', return_value={'phase': 'starting'}) as st, mock.patch.object(wabridge.time, 'sleep'):
                self.assertEqual(wabridge.restart()['phase'], 'starting')
            self.assertIn(['taskkill', '/PID', '4242', '/T', '/F'], [c.args[0] for c in run.call_args_list]); st.assert_called_once()

    def test_pair_again_unlinks_sets_the_old_pairing_aside_and_starts_unpaired(self):
        """Logged out, or a contact sync that keeps failing for a key the phone never sent: the card's Pair again (2026-10-23).
        The old auth folder is renamed, never deleted - it is the only copy of the old pairing."""
        import tempfile, pathlib
        with tempfile.TemporaryDirectory() as d:
            run = pathlib.Path(d); (run / 'wa-auth').mkdir(); (run / 'wa-auth' / 'creds.json').write_text('{}')
            with mock.patch.object(wabridge, 'run_dir', return_value=run), mock.patch.object(wabridge, 'stop') as stop, \
                 mock.patch.object(wabridge, 'start', return_value={'phase': 'starting'}) as start, mock.patch.object(wabridge.time, 'sleep'), \
                 mock.patch('requests.post') as post:
                self.assertEqual(wabridge.pair_again(filter_policy={'jids': []})['phase'], 'starting')
            self.assertTrue(post.call_args.args[0].endswith('/logout')); stop.assert_called_once()
            start.assert_called_once_with(wait=False, filter_policy={'jids': []})
            self.assertFalse((run / 'wa-auth').exists())
            aside = [p for p in run.iterdir() if p.name.startswith('wa-auth.replaced-')]
            self.assertEqual(len(aside), 1); self.assertTrue((aside[0] / 'creds.json').exists())
            self.assertTrue((run / '.carried-wa-auth').exists(), "the package folder's old pairing is not carried back")

    def test_removing_the_whatsapp_card_unpairs_and_holds_the_bridge(self):
        """TQ-1320: Remove wiped the row and the bridge kept running paired, so the card still said Paired - connected."""
        s = MemoryStore(); wa = s.get_connector_by_type('whatsapp')
        s.save_connector({'ConnectorId': wa['ConnectorId'], 'Active': 1}, 'owner')
        with mock.patch.object(server, 'store', s), mock.patch.object(wabridge, 'unpair', return_value='') as up:
            out = c_api.post(f"/api/connectors/{wa['ConnectorId']}/reset").json()
        up.assert_called_once_with(hold=True); self.assertEqual(out['bridge'], {'unpaired': True, 'why': ''})
        self.assertFalse(s.get_connector(wa['ConnectorId'])['Active'])
        tg = s.get_connector_by_type('telegram')
        with mock.patch.object(server, 'store', s), mock.patch.object(wabridge, 'unpair') as up:
            self.assertNotIn('bridge', c_api.post(f"/api/connectors/{tg['ConnectorId']}/reset").json()); up.assert_not_called()

    def test_a_bridge_run_elsewhere_is_left_alone_on_remove(self):
        with mock.patch.object(wabridge, 'unpair') as up:
            self.assertFalse(wabridge.forget({'ConfigJson': json.dumps({'bridge_url': 'http://10.0.0.5:8977'})})['unpaired'])
        up.assert_not_called()

    def test_a_held_bridge_says_so_in_its_state(self):
        with mock.patch.dict(wabridge._SUP, {'held': True}): self.assertTrue(wabridge.state()['held'])

    def test_pair_again_is_a_verb_on_the_whatsapp_card_only(self):
        s = MemoryStore(); wa = s.get_connector_by_type('whatsapp')
        with mock.patch.object(server, 'store', s), mock.patch.object(wabridge, 'pair_again', return_value={'phase': 'starting'}) as pa:
            self.assertEqual(c_api.post(f"/api/connectors/{wa['ConnectorId']}/wa/bridge/pair-again").json()['phase'], 'starting')
            pa.assert_called_once()
            self.assertEqual(c_api.post(f"/api/connectors/{s.get_connector_by_type('telegram')['ConnectorId']}/wa/bridge/pair-again").status_code, 404)

    def test_an_enabled_local_bridge_starts_with_the_app(self):
        s = MemoryStore()
        wa = s.get_connector_by_type('whatsapp')
        s.save_connector({'ConnectorId': wa['ConnectorId'], 'Active': 1}, 'owner')
        with mock.patch.object(wabridge, '_listening', return_value=False), \
             mock.patch.object(wabridge, 'start', return_value={'phase': 'starting'}) as start:
            out = wabridge.start_configured(s)
        self.assertTrue(out['started']); self.assertEqual(out['connectorId'], wa['ConnectorId'])
        start.assert_called_once_with(filter_policy={'allDirect': False, 'jids': []})

    def test_launch_filter_contains_only_active_sources_and_the_control_chat(self):
        s = MemoryStore(); wa = s.get_connector_by_type('whatsapp')
        s.save_source({'Channel': 'whatsapp', 'Address': '*', 'ConnectorId': wa['ConnectorId'], 'Active': 1}, 'o')
        s.save_source({'Channel': 'whatsapp', 'Address': 'picked@g.us', 'ConnectorId': wa['ConnectorId'], 'Active': 1}, 'o')
        s.save_source({'Channel': 'whatsapp', 'Address': 'off@g.us', 'ConnectorId': wa['ConnectorId'], 'Active': 0}, 'o')
        s.set_connector_config(wa['ConnectorId'], {'notify_chat': 'alerts@s.whatsapp.net',
                                                    'assistant_chat': 'me@s.whatsapp.net'})
        # ...and a chat bound to an agent: the poll's list had it and the launch's did not, so what waited for it at a restart was turned
        # away before the first poll (2026-12-01). One list now; a '*' row is inert in both.
        from taskuary import agentchannels
        with mock.patch.object(agentchannels, 'chats', return_value=['team@g.us']):
            self.assertEqual(wabridge.filter_policy(s, wa['ConnectorId']), {
                'allDirect': False, 'jids': ['alerts@s.whatsapp.net', 'me@s.whatsapp.net', 'picked@g.us', 'team@g.us']})

    def test_an_off_or_external_whatsapp_card_does_not_start_a_local_bridge(self):
        s = MemoryStore(); wa = s.get_connector_by_type('whatsapp')
        with mock.patch.object(wabridge, 'start') as start:
            self.assertFalse(wabridge.start_configured(s)['started'])
            s.save_connector({'ConnectorId': wa['ConnectorId'], 'Active': 1,
                              'ConfigJson': '{"bridge_url":"http://wa-box.local:8977"}'}, 'owner')
            out = wabridge.start_configured(s)
        self.assertFalse(out['started']); self.assertEqual(out['reason'], 'external bridge URL')
        start.assert_not_called()

    def test_startup_adopts_a_detached_bridge_that_is_already_running(self):
        s = MemoryStore(); wa = s.get_connector_by_type('whatsapp')
        s.save_connector({'ConnectorId': wa['ConnectorId'], 'Active': 1}, 'owner')
        with mock.patch.object(wabridge, '_listening', return_value=True), mock.patch.object(wabridge, 'stale', return_value=False), \
             mock.patch.object(wabridge, 'pid_on_port', return_value=4242), \
             mock.patch.object(wabridge, 'start') as start:
            out = wabridge.start_configured(s)
        self.assertTrue(out['started']); self.assertEqual((out['phase'], out['pid']), ('running', 4242))
        start.assert_not_called()

    def test_a_running_bridge_older_than_the_code_on_disk_is_replaced_not_adopted(self):
        """2026-09-25: the poll code shipped, the app restarted, and the bridge answering was still this morning's -
        detached, adopted, and running code that knew nothing of polls."""
        s = MemoryStore(); wa = s.get_connector_by_type('whatsapp')
        s.save_connector({'ConnectorId': wa['ConnectorId'], 'Active': 1}, 'owner')
        with mock.patch.object(wabridge, '_status', return_value={'connected': True, 'code': 'old'}), \
             mock.patch.object(wabridge, 'restart', return_value={'phase': 'starting'}) as restart:
            out = wabridge.start_configured(s)
        self.assertTrue(out['started']); restart.assert_called_once()
        with mock.patch.object(wabridge, '_status', return_value={'connected': True, 'code': wabridge.code()}):
            self.assertFalse(wabridge.stale())

    def test_the_status_check_carries_the_token_the_bridge_demands(self):
        """Without it /status is a 401, which read as "nothing is running" and launched a second bridge onto a busy port."""
        seen = {}
        def get(url, headers=None, timeout=None):
            seen.update(headers or {}); return mock.Mock(status_code=200, json=lambda: {'code': 'x'})
        with mock.patch('requests.get', side_effect=get):
            self.assertEqual(wabridge._status(), {'code': 'x'})
        self.assertEqual(seen.get('x-bridge-token'), wabridge.token())
        # ...and a 401 is ANOTHER home's bridge (2026-11-16): never this home's to adopt; start moves off its port (PortInUseTests)
        with mock.patch('requests.get', return_value=mock.Mock(status_code=401)):
            self.assertEqual(wabridge._status(), {}); self.assertFalse(wabridge._listening()); self.assertFalse(wabridge.stale())

    def test_no_node_is_a_failed_phase_the_owner_can_act_on(self):
        # wait=True runs the worker inline: a threaded worker outlived its mocks on a slow CI box and
        # kept the lock, so the next test's start() was a no-op and both went red
        with mock.patch.object(wabridge, 'node', return_value=''):
            self.assertEqual(wabridge.start(wait=True, fetch_node=False)['phase'], 'failed')
        self.assertIn('nodejs.org', wabridge.state()['detail'])

    def test_install_then_start_detached_and_a_dying_bridge_is_reported(self):
        class P:
            pid = 4242
            def poll(self): return None
        with mock.patch.object(wabridge, 'node', return_value='node'), mock.patch.object(wabridge, 'npm', return_value='npm'),              mock.patch.object(wabridge, 'stage', return_value=wabridge.run_dir()) as stg, \
             mock.patch.object(wabridge.subprocess, 'run', return_value=mock.Mock(returncode=0, stdout='', stderr='')) as run, \
             mock.patch.object(wabridge.subprocess, 'Popen', return_value=P()) as pop, mock.patch.object(wabridge.time, 'sleep'), \
             mock.patch('builtins.open', mock.mock_open()), mock.patch.object(wabridge, 'pid_on_port', return_value=0), \
             mock.patch.object(wabridge, '_listening', return_value=True):
            self.assertEqual(wabridge.start(force_install=True, wait=True,
                             filter_policy={'allDirect': False, 'jids': ['picked@g.us']})['phase'], 'running')
        self.assertEqual(run.call_args[0][0][1:], ['install', '--no-audit', '--no-fund'])              # npm install first
        self.assertEqual(pop.call_args[0][0], ['node', 'bridge.mjs']); self.assertEqual(wabridge.state()['pid'], 4242)
        self.assertEqual(pop.call_args.kwargs['cwd'], str(wabridge.run_dir())); stg.assert_called_once_with(carry=False)   # runs from the home
        self.assertEqual(json.loads(pop.call_args.kwargs['env']['WA_BRIDGE_FILTER']),
                         {'allDirect': False, 'jids': ['picked@g.us']})
        self.assertIn('8977', wabridge.state()['detail'])
        # exits at once -> failed, with the log tail
        wabridge._STATE.update(phase='idle')
        class Dead:
            pid = 1; returncode = 1
            def poll(self): return 1
        with mock.patch.object(wabridge, 'node', return_value='node'), mock.patch.object(wabridge.subprocess, 'Popen', return_value=Dead()), \
             mock.patch.object(wabridge, 'stage', return_value=wabridge.run_dir()), mock.patch.object(wabridge, 'pid_on_port', return_value=0), \
             mock.patch.object(wabridge.time, 'sleep'), mock.patch('builtins.open', mock.mock_open()), \
             mock.patch.object(wabridge.Path, 'exists', return_value=True), mock.patch.object(wabridge.Path, 'read_bytes', return_value=b'Error: npm ERR'):
            self.assertEqual(wabridge.start(wait=True)['phase'], 'failed')
        self.assertIn('npm ERR', wabridge.state()['detail'])
        # and the threaded road hands back the phase it is entering, without blocking
        with mock.patch.object(wabridge.threading, 'Thread') as th:
            wabridge._STATE.update(phase='idle')
            self.assertEqual(wabridge.start()['phase'], 'starting'); th.return_value.start.assert_called_once()
            wabridge._LOCK.release()                         # the mocked thread never ran work(), so the lock is ours to give back

    def test_the_bridge_runs_from_the_home_so_its_pairing_outlives_the_launch(self):
        """The one-file exe unpacks the package into a fresh temp folder every launch and deletes it on exit; the bridge
        ran there, with its pairing beside it, so every launch of the exe was unpaired (TQ-1157)."""
        import tempfile
        from pathlib import Path
        src = Path(tempfile.mkdtemp()); self.addCleanup(__import__('shutil').rmtree, src, True)
        (src / 'bridge.mjs').write_text('v1'); (src / 'policy.test.mjs').write_text('t'); (src / 'package.json').write_text('{}')
        (src / 'wa-auth').mkdir(); (src / 'wa-auth' / 'creds.json').write_text('paired')
        with mock.patch.object(wabridge, 'DIR', src):
            run = wabridge.stage()
            self.assertEqual(run, wabridge.run_dir()); self.assertNotEqual(run.parent, src.parent)
            self.assertEqual((run / 'bridge.mjs').read_text(), 'v1'); self.assertFalse((run / 'policy.test.mjs').exists())
            self.assertEqual((run / 'wa-auth' / 'creds.json').read_text(), 'paired', 'a pairing made in the package folder carries over')
            (run / 'wa-auth' / 'creds.json').write_text('paired-later')                  # the bridge kept saving keys in the home
            (src / 'bridge.mjs').write_text('v2'); (run / 'gone.mjs').write_text('old')   # an update; a file it no longer ships
            wabridge.stage()
            self.assertEqual((run / 'bridge.mjs').read_text(), 'v2'); self.assertFalse((run / 'gone.mjs').exists())
            self.assertEqual((run / 'wa-auth' / 'creds.json').read_text(), 'paired-later', 'a later launch never overwrites the live pairing')
            self.assertEqual(wabridge.log(), run / 'wa-bridge.log')
            # the bridge's fingerprint of its own folder matches what Taskuary computes off the shipped code
            import hashlib
            self.assertEqual(hashlib.sha1(b''.join(p.read_bytes() for p in sorted(run.glob('*.mjs')))).hexdigest()[:12], wabridge.code())

    def test_the_card_and_the_agent_have_a_verb_for_it(self):
        wa = next(x for x in server.store.list_connectors() if x['Type'] == 'whatsapp')
        with mock.patch.object(wabridge, 'start', return_value={'phase': 'installing', 'detail': 'npm install'}) as st:
            r = c_api.post(f"/api/connectors/{wa['ConnectorId']}/wa/bridge/start").json()
        self.assertEqual(r['phase'], 'installing'); st.assert_called_once_with(False, filter_policy=mock.ANY, fetch_node=True)
        slack = next(x for x in server.store.list_connectors() if x['Type'] == 'slack')
        self.assertEqual(c_api.post(f"/api/connectors/{slack['ConnectorId']}/wa/bridge/start").status_code, 404)
        from taskuary import messengers
        with mock.patch.object(messengers.requests, 'get', side_effect=messengers.requests.ConnectionError('refused')):
            r = c_api.get(f"/api/connectors/{wa['ConnectorId']}/wa/status").json()
        self.assertEqual(r['bridge'], False); self.assertIn('phase', r['manager'])                    # the manager's phase rides along
        self.assertIn(r['node'], (True, False))                                                        # step 1 of the pairing box: is Node here


class PortInUseTests(unittest.TestCase):
    """#269: Start and Restart said yes and the bridge stayed down, its log ending in EADDRINUSE on 8977. A copy that died a
    moment after the fixed 2.5s look was recorded as running; Restart then killed only that dead pid, and the old bridge on the
    port outlived every press. Now the port's holder is looked at by its command line - ours is ended, a stranger is named."""
    def setUp(self):
        wabridge._STATE.update(phase='idle', detail='', pid=None, at=0.0)
        if wabridge._LOCK.locked(): wabridge._LOCK.release()
        wabridge._SUP.update(down=0.0, up=0.0, tries=0, next=0.0, held=False, gave_up='')
        self.killed, self.port = [], [4242]          # the port's holder, as netstat would say, until it is killed
        (wabridge.run_dir() / 'node_modules' / '@whiskeysockets').mkdir(parents=True, exist_ok=True)   # installed: no npm here
        import tempfile, pathlib
        d = pathlib.Path(tempfile.mkdtemp()); self.addCleanup(__import__('shutil').rmtree, d, True)
        self.saved, self.lock = d / 'wa-bridge.port', wabridge.run_dir() / 'wa-auth.lock'
        self.addCleanup(self.lock.unlink, missing_ok=True)
        env = mock.patch.dict(os.environ); env.start(); self.addCleanup(env.stop); os.environ.pop('WA_BRIDGE_PORT', None)
        for x in (mock.patch.object(wabridge, '_port_file', return_value=self.saved), mock.patch.object(wabridge, '_free_port', return_value=8978)):
            x.start(); self.addCleanup(x.stop)
        def kill(pid):
            self.killed.append(pid)
            if pid in self.port: self.port.remove(pid)
        for x in (mock.patch.object(wabridge, '_kill', side_effect=kill), mock.patch.object(wabridge, 'pid_on_port', side_effect=lambda p=None: (self.port or [0])[0]),
                  mock.patch.object(wabridge.time, 'sleep'), mock.patch.object(wabridge, 'node', return_value='node'),
                  mock.patch.object(wabridge, 'stage', return_value=wabridge.run_dir()), mock.patch('builtins.open', mock.mock_open())):
            x.start(); self.addCleanup(x.stop)

    def popen(self, polls, code=98):
        """A launched bridge that answers poll() with each of `polls` in turn (None: still running), exiting with `code`."""
        it = iter(polls)
        class P:
            pid, returncode = 5150, code
            def poll(self): return next(it, code)
        return mock.patch.object(wabridge.subprocess, 'Popen', return_value=P())

    def test_restart_ends_the_old_bridge_on_the_port_not_only_the_dead_pid_it_recorded(self):
        wabridge._STATE.update(phase='running', pid=1111)                    # the copy that died late, called running
        who = {1111: ('', ''), 4242: NODE}
        # ...the old bridge on the port is one this home launched (its record, _launched): a `node bridge.mjs` alone is any home's (two homes)
        pids = self.saved.parent / 'wa-bridge.pids'; pids.write_text('4242')
        with mock.patch.object(wabridge, '_proc', side_effect=lambda pid: who[pid]), self.popen([None] * 5) as pop, \
             mock.patch.object(wabridge, '_pids_file', return_value=pids), \
             mock.patch.object(wabridge, '_listening', side_effect=[False, True, True]), mock.patch.object(wabridge, '_status', return_value=None):
            self.assertEqual(wabridge.restart(wait=True)['phase'], 'running')
        self.assertEqual(self.killed, [4242]); pop.assert_called_once(); self.assertEqual(wabridge.state()['pid'], 5150)

    def test_a_stranger_on_the_port_is_left_alone_and_the_bridge_moves_to_a_free_port(self):
        """The owner's ruling (2026-10-26): not stuck - moved, said quietly on the card, and remembered."""
        from taskuary import messengers
        with mock.patch.object(wabridge, '_proc', return_value=('svchost.exe', 'C:\\Windows\\system32\\svchost.exe -k netsvcs')), \
             self.popen([None] * 5) as pop, mock.patch.object(wabridge, '_listening', return_value=True):
            wabridge.stop()
            out = wabridge.restart(wait=True)
        self.assertEqual(self.killed, []); self.assertEqual(out['phase'], 'running')
        self.assertTrue(out['detail'].startswith('port 8977 was taken by svchost.exe (pid 4242); the bridge runs on 8978 - listening on'))
        self.assertEqual(pop.call_args.kwargs['env']['WA_BRIDGE_PORT'], '8978')
        self.assertEqual(self.saved.read_text(), '8978'); self.assertEqual(wabridge.port(), 8978)       # every later start, and the poll
        self.assertEqual(messengers.wa_url(), 'http://127.0.0.1:8978')
        self.assertEqual(messengers.wa_url('http://127.0.0.1:8977'), 'http://127.0.0.1:8978', 'a card saved with the old default follows it')
        self.assertEqual(messengers.wa_url('http://wa-box.example:8977'), 'http://wa-box.example:8977')
        self.assertTrue(wabridge.managed({'ConfigJson': '{"bridge_url": "http://localhost:8977"}'}))

    def test_a_port_the_owner_pinned_is_not_moved_and_no_free_port_says_so(self):
        os.environ['WA_BRIDGE_PORT'] = '8977'
        with mock.patch.object(wabridge, '_proc', return_value=('svchost.exe', 'svchost.exe -k netsvcs')), self.popen([None]) as pop:
            out = wabridge.start(wait=True)
        pop.assert_not_called(); self.assertEqual(out['phase'], 'failed'); self.assertFalse(self.saved.exists())
        self.assertIn('port 8977 is in use by svchost.exe (pid 4242), which is not a WhatsApp bridge', out['detail'])
        self.assertIn('change WA_BRIDGE_PORT', out['detail'])
        del os.environ['WA_BRIDGE_PORT']
        with mock.patch.object(wabridge, '_proc', return_value=None), mock.patch.object(wabridge, '_free_port', return_value=0), self.popen([None]):
            self.assertIn('could not identify - and no free port', wabridge.start(wait=True)['detail'])
        self.assertEqual(self.killed, [])

    def test_a_pairing_held_by_a_bridge_of_ours_is_taken_back_and_by_one_nobody_can_name_is_left_alone(self):
        """Moved off a port held by something unnamed, the new copy may meet the old bridge's pairing (bridge.mjs exits 75 on
        wa-auth.lock). Provably ours: ended, and the start goes on. Unprovable: two bridges never share a pairing - it says so."""
        self.port.clear(); self.lock.write_text('6060')
        who = {6060: NODE}
        def proc(pid): return who.get(pid, ('', ''))
        def kill(pid): self.killed.append(pid); who.pop(pid, None)
        with mock.patch.object(wabridge, '_proc', side_effect=proc), mock.patch.object(wabridge, '_kill', side_effect=kill), \
             mock.patch.object(wabridge.subprocess, 'Popen', side_effect=[mock.Mock(pid=5150, returncode=75, poll=mock.Mock(return_value=75)),
                 mock.Mock(pid=5151, returncode=None, poll=mock.Mock(return_value=None))]) as pop,              mock.patch.object(wabridge, '_listening', side_effect=[False, True, True]):
            out = wabridge.start(wait=True)
        self.assertEqual(self.killed, [6060]); self.assertEqual(pop.call_count, 2); self.assertEqual(out['phase'], 'running')
        self.lock.write_text('6061')
        with mock.patch.object(wabridge, '_proc', return_value=None), self.popen([75] * 9, code=75) as pop, \
             mock.patch.object(wabridge, '_listening', return_value=False):
            out = wabridge.start(wait=True)
        self.assertEqual(pop.call_count, 1); self.assertEqual(out['phase'], 'failed'); self.assertEqual(self.killed, [6060])
        self.assertIn('pairing is in use by pid 6061, which Taskuary could not identify', out['detail'])
        self.lock.write_text('6062')                                        # a pid some other program has now: a stale claim
        with mock.patch.object(wabridge, '_proc', return_value=('chrome.exe', 'chrome.exe --type=renderer')):
            self.assertEqual(wabridge._unlock(wabridge.run_dir()), '')
        self.assertFalse(self.lock.exists())

    def test_a_bridge_in_another_folder_on_the_same_pairing_is_ended_when_it_is_provably_ours(self):
        """2026-11-10: a pairing copied to another folder is the same login, and its bridge read beside the new one. bridge.mjs claims
        the pairing user-wide and names the holder in wa-auth.held-by; ours is ended, one that cannot be named is refused."""
        import tempfile
        claims = Path(tempfile.mkdtemp()); self.addCleanup(__import__('shutil').rmtree, claims, True)
        held_by, claim = wabridge.run_dir() / 'wa-auth.held-by', claims / '0123456789abcdef.lock'
        self.addCleanup(held_by.unlink, missing_ok=True)
        claim.write_text('7070'); held_by.write_text(json.dumps({'pid': 7070, 'lock': str(claim)}))
        who = {7070: ('node.exe', '"C:\\Program Files\\nodejs\\node.exe" bridge.mjs')}
        with mock.patch.object(wabridge, '_proc', side_effect=lambda pid: who.get(pid, ('', ''))), \
             mock.patch.object(wabridge, '_kill', side_effect=lambda pid: (self.killed.append(pid), who.pop(pid, None))):
            self.assertEqual(wabridge._unlock(wabridge.run_dir()), '')
        self.assertEqual(self.killed, [7070]); self.assertFalse(held_by.exists())
        held_by.write_text(json.dumps({'pid': 7071, 'lock': str(claim)}))
        with mock.patch.object(wabridge, '_proc', return_value=None):
            self.assertIn('pairing is in use by pid 7071', wabridge._unlock(wabridge.run_dir()))
        self.assertEqual(self.killed, [7070], 'a process nobody can name is never ended')
        held_by.write_text(json.dumps({'pid': 7072, 'lock': str(claim)}))
        with mock.patch.object(wabridge, '_proc', return_value=('', '')):                  # gone: its claim is stale and cleared
            self.assertEqual(wabridge._unlock(wabridge.run_dir()), '')
        self.assertFalse(claim.exists())

    def test_a_bridge_that_dies_on_a_held_port_after_a_slow_start_is_failed_not_running(self):
        self.port.clear()
        def lost_race(*a, **k):                                                # somebody took the port while Baileys loaded
            self.port.append(777); return P
        P = mock.Mock(pid=5150, returncode=98, poll=mock.Mock(side_effect=[None, None, None, 98, 98, 98]))
        with mock.patch.object(wabridge.subprocess, 'Popen', side_effect=lost_race), mock.patch.object(wabridge, '_listening', return_value=False), \
             mock.patch.object(wabridge, '_proc', return_value=('java.exe', 'java -jar server.jar')):
            out = wabridge.start(wait=True)
        self.assertEqual(out['phase'], 'failed'); self.assertIsNone(out['pid'])
        self.assertIn('port 8977 is in use by java.exe (pid 777)', out['detail'])

    def test_start_adopts_a_current_bridge_and_replaces_an_old_one(self):
        with mock.patch.object(wabridge, '_proc', return_value=NODE), mock.patch.object(wabridge, '_status', return_value={'code': wabridge.code()}), \
             self.popen([None]) as pop:
            out = wabridge.start(wait=True)
        self.assertEqual((out['phase'], out['pid']), ('running', 4242)); pop.assert_not_called(); self.assertEqual(self.killed, [])
        with mock.patch.object(wabridge, '_proc', return_value=NODE), mock.patch.object(wabridge, '_status', return_value={'code': 'old'}), \
             self.popen([None] * 5) as pop, mock.patch.object(wabridge, '_listening', return_value=True):
            self.assertEqual(wabridge.start(wait=True)['pid'], 5150)
        self.assertEqual(self.killed, [4242]); pop.assert_called_once()

    def test_two_homes_each_keep_their_own_bridge_and_neither_ends_the_other_s(self):
        """2026-11-16: a second Taskuary home on the same machine found the owner's bridge on 8977 answering 401 to its token, read it as its
        own stale bridge and restarted it - the owner's WhatsApp was down until his app brought it back. Another home's bridge is never
        stopped, restarted or adopted: this home's moves to a port of its own, kept in this home, and its Restart ends only its own."""
        pids = self.saved.parent / 'wa-bridge.pids'
        with mock.patch.object(wabridge, '_proc', return_value=NODE), mock.patch.object(wabridge, '_status', return_value={}),              mock.patch.object(wabridge, '_pids_file', return_value=pids), mock.patch.object(wabridge, 'restart') as again,              mock.patch.object(wabridge, 'start', return_value={'phase': 'starting'}) as fresh:
            wabridge.start_configured(self.store_with_whatsapp())
        again.assert_not_called(); fresh.assert_called_once()                # its own start, never a restart of what answers 401
        with mock.patch.object(wabridge, '_proc', return_value=NODE), mock.patch.object(wabridge, '_status', return_value={}),              mock.patch.object(wabridge, '_pids_file', return_value=pids), self.popen([None] * 5) as pop,              mock.patch.object(wabridge, '_listening', side_effect=[False, True, True]):
            wabridge.start(wait=True)
        self.assertEqual(self.killed, [], "the other home's bridge is never ended"); pop.assert_called_once()
        self.assertEqual(pop.call_args.kwargs['env']['WA_BRIDGE_PORT'], '8978'); self.assertEqual(self.saved.read_text(), '8978')
        self.assertEqual(wabridge.state()['pid'], 5150); self.assertEqual(pids.read_text(), '5150')
        self.port[:] = [5150, 4242]                       # ...now on its own port; Restart ends the bridge it launched, and only that one
        with mock.patch.object(wabridge, '_proc', return_value=NODE), mock.patch.object(wabridge, '_status', return_value={}),              mock.patch.object(wabridge, '_pids_file', return_value=pids), mock.patch.object(wabridge, 'start', return_value={'phase': 'starting'}):
            wabridge.restart()
        self.assertEqual(self.killed, [5150])
        self.killed.clear(); self.port[:] = [4242]; wabridge._STATE.update(pid=None)
        with mock.patch.object(wabridge, '_proc', return_value=NODE), mock.patch.object(wabridge, '_status', return_value={}),              mock.patch.object(wabridge, '_pids_file', return_value=pids):
            wabridge.stop()
        self.assertEqual(self.killed, [], "a stop in this home never reaches the other home's bridge")

    def store_with_whatsapp(self):
        s = MemoryStore(); wa = s.get_connector_by_type('whatsapp')
        s.save_connector({'ConnectorId': wa['ConnectorId'], 'Active': 1}, 'owner')
        return s

    def test_the_bell_says_why_the_last_start_failed(self):
        s = MemoryStore(); wa = s.get_connector_by_type('whatsapp')
        s.save_connector({'ConnectorId': wa['ConnectorId'], 'Active': 1}, 'owner')
        wabridge._STATE.update(phase='failed', detail='port 8977 is in use by java.exe (pid 777)')
        said = wabridge.supervise(s, s.get_connector(wa['ConnectorId']), 'the WhatsApp bridge is not running', now=1000.0)
        self.assertEqual(said, 'the WhatsApp bridge is not running (port 8977 is in use by java.exe (pid 777))')

    def test_a_bridge_still_being_started_is_not_said_to_be_down(self):
        wa = self.store_with_whatsapp().get_connector_by_type('whatsapp')
        for busy, warned in ((True, 0), (False, 1)):
            wabridge._SUP.update(down=0, up=0, tries=0, next=0, held=False, gave_up=''); wabridge._STATE.update(phase='installing', detail=wabridge.UPDATE_SAY)
            with mock.patch.object(wabridge, '_LOCK', mock.Mock(locked=lambda: busy)), mock.patch.object(wabridge, 'logger') as log:
                wabridge.supervise(None, wa, 'the WhatsApp bridge is not running', now=1000.0)
            self.assertEqual(log.warning.call_count, warned)
            if busy: self.assertIn(wabridge.UPDATE_SAY, log.info.call_args[0][0])

    def test_who_a_process_is_on_windows_and_posix(self):
        ps = mock.Mock(returncode=0, stdout='node.exe\r\n"C:\\nodejs\\node.exe" bridge.mjs\r\n')
        with mock.patch.object(wabridge.os, 'name', 'nt'), mock.patch.object(wabridge.spawn, 'run', return_value=ps):
            self.assertEqual(wabridge._proc(4242), ('node.exe', '"C:\\nodejs\\node.exe" bridge.mjs'))
        with mock.patch.object(wabridge.os, 'name', 'nt'), mock.patch.object(wabridge.spawn, 'run', return_value=mock.Mock(returncode=0, stdout='')):
            self.assertEqual(wabridge._proc(4242), ('', ''))                  # gone
        with mock.patch.object(wabridge.os, 'name', 'posix'), mock.patch.object(wabridge.subprocess, 'run',
                return_value=mock.Mock(stdout='/usr/local/bin/node bridge.mjs\n')):
            self.assertTrue(wabridge._ours(wabridge._proc(4242)))
        self.assertFalse(wabridge._ours(('nginx', 'nginx -g daemon off;'))); self.assertFalse(wabridge._ours(None))

    def test_the_poll_looks_where_the_bridge_listens(self):
        from taskuary import messengers
        self.saved.write_text('8990')
        self.assertEqual(messengers.wa_url(), 'http://127.0.0.1:8990')
        with mock.patch.dict(os.environ, {'WA_BRIDGE_PORT': '9123'}): self.assertEqual(messengers.wa_url(), 'http://127.0.0.1:9123')


class BridgePortTests(unittest.TestCase):
    def setUp(self): wabridge._BAD_PORTS_SEEN.clear()

    def test_the_port_comes_from_the_environment(self):
        with mock.patch.dict(os.environ, {'WA_BRIDGE_PORT': '9123'}): self.assertEqual(wabridge.port(), 9123)
        with mock.patch.dict(os.environ, {'WA_BRIDGE_PORT': ''}): self.assertEqual(wabridge.port(), 8977)
        with mock.patch.dict(os.environ, clear=False):
            os.environ.pop('WA_BRIDGE_PORT', None); self.assertEqual(wabridge.port(), 8977)

    def test_a_bad_port_falls_back_and_is_warned_about_once(self):
        for bad in ('abc', '99999', '0', '-1'):
            with self.subTest(port=bad), mock.patch.dict(os.environ, {'WA_BRIDGE_PORT': bad}), \
                    mock.patch.object(wabridge.logger, 'warning') as warn:
                self.assertEqual(wabridge.port(), 8977); self.assertEqual(wabridge.port(), 8977)
                warn.assert_called_once(); self.assertIn(repr(bad), warn.call_args.args[0])

    def test_the_status_check_survives_a_bad_port(self):
        import requests
        with mock.patch.dict(os.environ, {'WA_BRIDGE_PORT': 'abc'}), mock.patch.object(wabridge, 'token', return_value='t'), \
                mock.patch('requests.get', side_effect=requests.ConnectionError('refused')) as get:
            self.assertIsNone(wabridge._status())
        self.assertEqual(get.call_args.args[0], 'http://127.0.0.1:8977/status')


class LaunchGraceIsSpentByThePollTests(unittest.TestCase):
    """uvicorn accepts no connection until the FastAPI lifespan yields, and wait_listening(8)
    sat inside it: both launches on 2026-09-09 spent the full 8s there, so the desktop window
    was up saying "can't connect" for 18 seconds. wait_listening only delays its caller, so the
    grace cannot simply move to a thread - it is spent by the WhatsApp poll, which is who the
    grace was always for. And only when this launch started a bridge (P11): owed always, the
    catch-up waited 8 s ahead of all mail on every launch with WhatsApp off, the default."""

    def setUp(self):
        wabridge._GRACE_OWED = False
        self.addCleanup(setattr, wabridge, "_GRACE_OWED", False)
        wabridge._STATE.update(phase='idle', detail='', pid=None, at=0.0)

    def _on(self):
        s = MemoryStore(); wa = s.get_connector_by_type('whatsapp')
        s.save_connector({'ConnectorId': wa['ConnectorId'], 'Active': 1}, 'owner')
        s.save_source({'Channel': 'whatsapp', 'Address': '155@s.whatsapp.net', 'ConnectorId': wa['ConnectorId'], 'Active': 1}, 'o')
        return s

    def test_the_launch_grace_is_spent_once_and_never_again(self):
        waits = []
        def fake_wait(secs): waits.append(secs); return False
        wabridge._GRACE_OWED = True
        with mock.patch.object(wabridge, "wait_listening", fake_wait):
            wabridge.ready(3); wabridge.ready(3); wabridge.ready(3)
        self.assertEqual(waits, [3], f"the bridge grace was waited {len(waits)} times")

    def test_whatsapp_off_owes_no_grace_and_the_catch_up_reads_mail_at_once(self):
        s = MemoryStore()
        self.assertEqual(wabridge.start_configured(s)['reason'], 'WhatsApp is off')
        order = []
        s.set_setting('startup_sync_days', '1', 't')
        with mock.patch.object(wabridge, "wait_listening", lambda secs: order.append("wait") or False), \
             mock.patch.object(server, "store", s), mock.patch.object(server, "_heal_ended"), \
             mock.patch.object(server, "_poll_reports", lambda *a, **k: order.append("poll")), \
             mock.patch.object(server, "report_pass"), mock.patch("taskuary.learning.reflect_if_due"):
            t = server.catch_up_on_startup(); t.join(10)
        self.assertFalse(t.is_alive())
        self.assertEqual(order, ["poll"], "nothing was started, so nothing is waited for")     # the mail read, no grace waited before it

    def test_a_started_bridge_is_given_its_grace_once_by_the_whatsapp_poll(self):
        from taskuary import messengers
        s = self._on()
        with mock.patch.object(wabridge, '_listening', return_value=False), mock.patch.object(wabridge, 'start', return_value={'phase': 'starting'}):
            self.assertTrue(wabridge.start_configured(s)['started'])
        calls, waits = [], []
        def wa(c_, path, body=None): calls.append(path); return {'seq': 0, 'messages': []}
        def wait(secs): calls.append('grace'); waits.append(secs); return True
        c = s.get_connector_by_type('whatsapp', with_secret=True)
        with mock.patch.object(messengers, '_wa', wa), mock.patch.object(wabridge, 'wait_listening', wait):
            messengers.poll_whatsapp(s, c, s.list_sources(), llm=None)
            messengers.poll_whatsapp(s, c, s.list_sources(), llm=None)
        self.assertEqual(waits, [8], 'the grace is spent once, by the first poll')
        self.assertEqual(calls[0], 'grace', f'the bridge was asked before its grace: {calls}')

    def test_a_second_poller_waits_out_the_first_ones_grace(self):
        """The old flag was spent BEFORE the wait: the chat clock found it spent while the catch-up was still waiting,
        polled a bridge still coming up, and filed the false "bridge not running" the grace was for."""
        wabridge._GRACE_OWED = True
        release, inside, seen = threading.Event(), threading.Event(), []
        def slow_wait(secs): inside.set(); release.wait(5); return True
        with mock.patch.object(wabridge, 'wait_listening', slow_wait):
            first = threading.Thread(target=wabridge.ready); first.start()
            assert inside.wait(5)                     # the first poller is IN its grace (a slow runner took longer than a sleep)
            second = threading.Thread(target=lambda: seen.append(wabridge.ready())); second.start()
            self.assertTrue(stays(lambda: seen == [], .2), 'the second poller went ahead while the bridge was still starting')
            release.set(); first.join(5); second.join(5)
        self.assertEqual(seen, [True])


class SupervisorTests(unittest.TestCase):
    """2026-10-22: a WhatsApp connection drop killed the bridge process and nothing brought it back - the poll said
    "not running" into the log every three seconds. A bridge that has died is started again on a backoff."""
    def setUp(self):
        wabridge._STATE.update(phase='idle', detail='', pid=None, at=0.0)
        if wabridge._LOCK.locked(): wabridge._LOCK.release()
        wabridge._SUP.update(down=0.0, up=0.0, tries=0, next=0.0, held=False, gave_up='')
        self.s = MemoryStore(); self.wa = self.s.get_connector_by_type('whatsapp')
        self.s.save_connector({'ConnectorId': self.wa['ConnectorId'], 'Active': 1}, 'owner')
        self.c = self.s.get_connector(self.wa['ConnectorId'])
        self.err = 'the WhatsApp bridge is not running at http://127.0.0.1:8977 - Restart bridge starts it'

    def walk(self, secs, step=3, at=1000.0):
        """Poll every `step` seconds for `secs` with nothing answering; the start times, relative to `at`."""
        starts = []
        with mock.patch.object(wabridge, 'start', side_effect=lambda **k: starts.append(t)) as st:
            for t in range(0, secs, step): wabridge.supervise(self.s, self.c, self.err, now=at + t)
        for c in st.call_args_list: self.assertTrue(c.kwargs['auto'])
        return starts

    def test_a_dead_bridge_is_started_again_at_5s_30s_2min_then_every_5min(self):
        starts = self.walk(1200)
        self.assertEqual(starts[:3], [6, 36, 156])              # polls land every 3s: 5s, then 30s, then 2 min after each
        self.assertEqual([b - a for a, b in zip(starts[2:], starts[3:])], [300, 300, 300])

    def test_down_is_logged_once_and_each_start_once_not_every_poll(self):
        with mock.patch.object(wabridge.logger, 'warning') as warn, mock.patch.object(wabridge.logger, 'info') as info:
            starts = self.walk(60)
            self.assertEqual(warn.call_count, 1); self.assertIn('starting it again in 5s', warn.call_args.args[0])
            self.assertEqual(info.call_count, len(starts))
            wabridge.came_back(now=1100.0)
            self.assertIn('back after', info.call_args.args[0])
            wabridge.came_back(now=1103.0)
            self.assertEqual(info.call_count, len(starts) + 1, 'back is said once')

    def test_it_gives_up_after_n_failed_starts_in_a_row_and_says_so(self):
        wabridge._STATE.update(phase='failed', detail='node is not installed')
        with mock.patch.object(wabridge.logger, 'error') as error:
            self.assertEqual(len(self.walk(3600)), wabridge.GIVE_UP)
            self.assertEqual(error.call_count, 1)
        said = wabridge.supervise(self.s, self.c, self.err, now=9000.0)
        self.assertIn(f'after {wabridge.GIVE_UP} starts in a row', said)
        self.assertIn('node is not installed', said); self.assertIn('Restart bridge', said)
        with mock.patch.object(wabridge, 'node', return_value=''): wabridge.start(wait=True, fetch_node=False)     # the owner's Restart bridge
        self.assertEqual((wabridge._SUP['tries'], wabridge._SUP['gave_up']), (0, ''), 'a start somebody asked for is a fresh count')

    def test_a_bridge_that_came_back_and_died_at_once_keeps_its_count(self):
        self.assertEqual(self.walk(10), [6])
        wabridge.came_back(now=1020.0)
        with mock.patch.object(wabridge, 'start') as st:
            wabridge.supervise(self.s, self.c, self.err, now=1030.0)
            wabridge.supervise(self.s, self.c, self.err, now=1040.0)
            st.assert_not_called()                              # its next start waits 30s, not 5s
            wabridge.supervise(self.s, self.c, self.err, now=1061.0)
            st.assert_called_once()

    def test_stopped_on_purpose_or_an_external_bridge_is_not_started(self):
        with mock.patch.object(wabridge, 'pid_on_port', return_value=0): wabridge.stop(hold=True)
        self.assertEqual(self.walk(60), [])
        wabridge._SUP.update(held=False, down=0.0)
        self.s.save_connector({'ConnectorId': self.wa['ConnectorId'], 'ConfigJson': '{"bridge_url":"http://wa-box.example:8977"}'}, 'owner')
        self.c = self.s.get_connector(self.wa['ConnectorId'])
        self.assertEqual(self.walk(60), [])

    def test_the_poll_hands_a_down_bridge_to_the_supervisor_instead_of_logging_it(self):
        from taskuary import channels, messengers
        full = self.s.get_connector(self.wa['ConnectorId'], with_secret=True)
        with mock.patch.object(messengers, 'poll_whatsapp', side_effect=messengers.BridgeDown(self.err)), \
             mock.patch.object(wabridge, 'supervise', return_value=self.err) as sup, \
             mock.patch.object(channels.logger, 'warning') as warn:
            for _ in range(5): channels._poll_one(self.s, full, False, 0, None)
        self.assertEqual(sup.call_count, 5); warn.assert_not_called()
        self.assertEqual(self.s.get_connector(self.wa['ConnectorId'])['LastError'], self.err)
        with mock.patch.object(messengers, 'poll_whatsapp', return_value=0), mock.patch.object(wabridge, 'came_back') as back:
            channels._poll_one(self.s, full, False, 0, None)
        back.assert_called_once()


class HomeStagingTests(unittest.TestCase):
    """The crash fix must reach the folder the owner is paired in: every start - theirs or the supervisor's - stages the
    shipped bridge into <home>/whatsapp and runs it there, and the pairing living there is never touched."""
    def setUp(self):
        import tempfile, shutil
        from pathlib import Path
        root = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, root, True)
        self.home, self.pkg = root / 'home' / 'whatsapp', root / 'pkg'
        self.pkg.mkdir(parents=True)
        for p in wabridge.DIR.glob('*.mjs'): (self.pkg / p.name).write_bytes(p.read_bytes())     # the shipped code, fixed bridge and all
        (self.pkg / 'package.json').write_bytes((wabridge.DIR / 'package.json').read_bytes())
        for x in (mock.patch.object(wabridge, 'DIR', self.pkg), mock.patch.object(wabridge, 'run_dir', return_value=self.home)):
            x.start(); self.addCleanup(x.stop)
        wabridge._STATE.update(phase='idle', detail='', pid=None, at=0.0)
        if wabridge._LOCK.locked(): wabridge._LOCK.release()
        wabridge._SUP.update(down=0.0, up=0.0, tries=0, next=0.0, held=False, gave_up='')

    def launch(self, go):
        """Run `go` with node, npm and the process faked; the Popen calls."""
        class P:
            pid = 4242
            def poll(self): return None
        (self.home / 'node_modules' / '@whiskeysockets').mkdir(parents=True, exist_ok=True)
        with mock.patch.object(wabridge, 'node', return_value='node'), mock.patch.object(wabridge.subprocess, 'Popen', return_value=P()) as pop, \
             mock.patch.object(wabridge.time, 'sleep'), mock.patch.object(wabridge, 'token', return_value='t'), \
             mock.patch.object(wabridge, 'pid_on_port', return_value=0), mock.patch.object(wabridge, '_listening', return_value=True), \
             mock.patch.object(wabridge.threading, 'Thread', side_effect=lambda target, daemon: mock.Mock(start=target)):
            go()
        return pop.call_args_list

    def test_a_start_stages_the_fixed_bridge_into_the_home_and_keeps_its_pairing(self):
        self.home.mkdir(parents=True); (self.home / 'wa-auth').mkdir()
        (self.home / 'wa-auth' / 'creds.json').write_text('paired here')
        (self.home / 'bridge.mjs').write_text('// the copy from before the fix')
        (self.pkg / 'wa-auth').mkdir(); (self.pkg / 'wa-auth' / 'creds.json').write_text('an older pairing')
        calls = self.launch(lambda: wabridge.start(wait=True))
        self.assertEqual(calls[0].kwargs['cwd'], str(self.home))
        for n in ('bridge.mjs', 'poll.mjs', 'roster.mjs', 'policy.mjs', 'package.json'):
            self.assertEqual((self.home / n).read_bytes(), (self.pkg / n).read_bytes(), n)
        self.assertIn(b'unhandledRejection', (self.home / 'bridge.mjs').read_bytes())
        self.assertFalse(list(self.home.glob('*.test.mjs')))
        self.assertEqual((self.home / 'wa-auth' / 'creds.json').read_text(), 'paired here')

    def test_a_pairing_made_in_the_package_folder_is_carried_over_once(self):
        (self.pkg / 'wa-auth').mkdir(); (self.pkg / 'wa-auth' / 'creds.json').write_text('paired before the move')
        wabridge.stage()
        self.assertEqual((self.home / 'wa-auth' / 'creds.json').read_text(), 'paired before the move', 'nobody scans again')
        import shutil; shutil.rmtree(self.home / 'wa-auth')     # logged out: the owner deletes it to pair afresh
        wabridge.stage()
        self.assertFalse((self.home / 'wa-auth').exists(), 'the old pairing is not brought back')

    def installed(self, version):
        p = self.home / 'node_modules' / '@whiskeysockets' / 'baileys'; p.mkdir(parents=True, exist_ok=True)
        (p / 'package.json').write_text(json.dumps({'name': '@whiskeysockets/baileys', 'version': version}))

    def npm(self, ok=True):
        """npm install, faked: in the folder it is run in, the pinned Baileys appears - or it fails and nothing does."""
        calls = []
        def run(cmd, cwd=None, **k):
            calls.append(cwd)
            if not ok: return mock.Mock(returncode=1, stdout='', stderr='npm error network request failed')
            p = Path(cwd) / 'node_modules' / '@whiskeysockets' / 'baileys'; p.mkdir(parents=True)
            (p / 'package.json').write_text(json.dumps({'version': json.loads((Path(cwd) / 'package.json').read_text())['dependencies']['@whiskeysockets/baileys']}))
            return mock.Mock(returncode=0, stdout='', stderr='')
        return calls, mock.patch.object(wabridge.spawn, 'run', side_effect=run)

    def test_installed_modules_older_than_the_pin_are_reinstalled_once_and_the_pairing_is_kept(self):
        """2026-11-10: node_modules was installed when missing and never again - a bridge kept whatever "^6.7.0" meant that day."""
        pin = json.loads((self.pkg / 'package.json').read_text())['dependencies']['@whiskeysockets/baileys']
        self.assertRegex(pin, r'^\d+\.\d+\.\d+$', 'an exact version, so every install is the same Baileys')
        self.home.mkdir(parents=True); (self.home / 'wa-auth').mkdir(); (self.home / 'wa-auth' / 'creds.json').write_text('paired here')
        self.installed('6.17.16')
        wabridge.stage(); self.assertIn('6.17.16, not ' + pin, wabridge.drift(self.home))
        calls, run = self.npm()
        with run, mock.patch.object(wabridge, 'npm', return_value='npm'):
            pops = self.launch(lambda: wabridge.start(wait=True))
            self.assertEqual(calls, [str(self.home / '.update')], 'installed beside the running modules, not over them')
            self.assertEqual(json.loads((self.home / 'node_modules' / '@whiskeysockets' / 'baileys' / 'package.json').read_text())['version'], pin)
            self.assertEqual((self.home / 'wa-auth' / 'creds.json').read_text(), 'paired here')
            self.assertFalse((self.home / '.update').exists() or (self.home / 'node_modules.old').exists())
            self.assertEqual(len(pops), 1); self.assertEqual(wabridge.state()['phase'], 'running')
            self.launch(lambda: wabridge.start(wait=True))
        self.assertEqual(len(calls), 1, 'matching modules are not installed again')

    def test_an_override_pinned_by_version_is_a_pin_too(self):
        """2026-12-02: Baileys 7.0 takes libsignal from npm, pinned in overrides by its version, not a commit - a home holding another
        libsignal under the right Baileys is not the pinned bridge."""
        pins = wabridge._pins()
        self.assertRegex(pins.get('libsignal', ''), r'^\d+\.\d+\.\d+$', 'libsignal is pinned by an exact version')
        self.home.mkdir(parents=True); self.installed(pins['@whiskeysockets/baileys'])
        p = self.home / 'node_modules' / 'libsignal'; p.mkdir(parents=True)
        (p / 'package.json').write_text(json.dumps({'name': 'libsignal', 'version': '2.0.1'}))
        wabridge.stage(); self.assertEqual(wabridge.drift(self.home), f"libsignal 2.0.1, not {pins['libsignal']}")
        (p / 'package.json').write_text(json.dumps({'name': 'libsignal', 'version': pins['libsignal']}))
        self.assertEqual(wabridge.drift(self.home), '')

    def test_an_update_that_fails_leaves_the_old_modules_running_and_says_so_once(self):
        self.home.mkdir(parents=True); self.installed('6.7.10')
        calls, run = self.npm(ok=False)
        with run, mock.patch.object(wabridge, 'npm', return_value='npm'):
            pops = self.launch(lambda: wabridge.start(wait=True))
            st = wabridge.state()
            self.assertEqual((st['phase'], len(pops)), ('running', 1), 'the bridge runs on what it had')
            self.assertTrue(st['detail'].startswith("could not update WhatsApp's connector"), st['detail'])
            self.assertEqual(json.loads((self.home / 'node_modules' / '@whiskeysockets' / 'baileys' / 'package.json').read_text())['version'], '6.7.10')
            self.launch(lambda: wabridge.start(wait=True))
        self.assertEqual(len(calls), 1, 'not tried on every start')
        self.assertFalse(wabridge.state()['detail'].startswith('could not update'), 'said once')

    def test_the_supervisor_starts_a_dead_bridge_from_the_home(self):
        s = MemoryStore(); wa = s.get_connector_by_type('whatsapp')
        s.save_connector({'ConnectorId': wa['ConnectorId'], 'Active': 1}, 'owner')
        c, err = s.get_connector(wa['ConnectorId']), 'the WhatsApp bridge is not running - Restart bridge starts it'
        calls = self.launch(lambda: [wabridge.supervise(s, c, err, now=1000.0 + t) for t in (0, 3, 6)])
        self.assertEqual(len(calls), 1); self.assertEqual(calls[0].kwargs['cwd'], str(self.home))
        self.assertEqual((self.home / 'bridge.mjs').read_bytes(), (self.pkg / 'bridge.mjs').read_bytes())


class LinkCheckTests(unittest.TestCase):
    """TQ-1283: the bridge answered every poll while WhatsApp itself was down - a switched-on group took in nothing for nine days."""
    C = {'ConnectorId': 7, 'ConfigJson': '{}'}
    def setUp(self): wabridge._LINK.update(at=0.0, down=0.0, idle=0.0, restarted=0.0, err=None)
    def check(self, st, now):
        with mock.patch.object(wabridge, 'filter_policy', return_value={}): return wabridge.check_link(None, self.C, read=lambda: st, now=now)

    def test_connected_is_quiet(self):
        self.assertIsNone(self.check({'connected': True}, 1000))

    def test_a_bridge_that_is_trying_is_left_to_try(self):
        """The owner's log, 2026-12-01: "stopped reconnecting - restarting it" every 13 minutes all afternoon. A bridge with a reconnect
        due is never restarted from here - a restart ended it with what it had read and not handed over."""
        with mock.patch.object(wabridge, 'restart') as rs, mock.patch.object(wabridge, 'managed', return_value=True):
            for i in range(20):
                self.check({'connected': False, 'reconnect': {'at': 1, 'reason': 'Connection Failure (405)'}}, 1000 + i * wabridge.LINK_EVERY)
            self.assertTrue(stays(lambda: rs.call_count == 0, 0.05), rs.call_count)

    def test_a_bridge_not_trying_is_restarted_once_per_grace(self):
        """...but one with no reconnect due on two reads a minute apart (an older bridge that paused, a wedged socket) has nothing else
        to bring it back."""
        with mock.patch.object(wabridge, 'restart') as rs, mock.patch.object(wabridge, 'managed', return_value=True):
            st = {'connected': False, 'reconnect': {'paused': True, 'at': 0}}
            self.assertIsNone(self.check(st, 1000))
            self.assertTrue(stays(lambda: rs.call_count == 0, 0.05), 'one read is not yet "not trying"')
            self.check(st, 1000 + wabridge.LINK_EVERY)
            until(lambda: rs.called, 2)
            self.assertEqual(rs.call_count, 1)
            for i in range(2, 6): self.check(st, 1000 + i * wabridge.LINK_EVERY)       # inside the grace: not again
            self.assertTrue(stays(lambda: rs.call_count == 1, 0.05), rs.call_count)

    def test_logged_out_says_pair_again_at_once(self):
        self.assertIn('Pair again', self.check({'connected': False, 'loggedOut': True, 'reconnect': {'paused': True}}, 1000))

    def test_down_past_the_grace_says_so_and_clears_when_back(self):
        st = {'connected': False, 'reconnect': {'paused': False, 'at': 1, 'reason': 'Connection Failure (405)'}}
        self.assertIsNone(self.check(st, 1000))
        err = self.check(st, 1000 + wabridge.LINK_GRACE)
        self.assertIn('nothing is coming in', err); self.assertIn('Connection Failure (405)', err, 'what WhatsApp said is said')
        self.assertIsNone(self.check({'connected': True}, 1000 + wabridge.LINK_GRACE + wabridge.LINK_EVERY))

    def test_linked_but_reading_nothing_says_pair_again_and_a_readable_message_clears_it(self):
        """2026-11-10: "Connected" on the card, nothing came in, and the bridge's log was all "failed to decrypt message"."""
        from taskuary import messengers
        since = 1000.0
        st = lambda n, at=since: {'connected': True, 'unreadable': {'count': n, 'since': at, 'lastAt': at}}
        self.assertIsNone(self.check(st(messengers.UNREADABLE_MIN), since + 60), 'a burst is not yet a broken link')
        self.assertIsNone(self.check(st(messengers.UNREADABLE_MIN - 1), since + messengers.UNREADABLE_FOR + 120), 'a few failures are not one')
        err = self.check(st(messengers.UNREADABLE_MIN), since + messengers.UNREADABLE_FOR + 240)
        self.assertIn('cannot be read', err); self.assertIn('Pair again', err)
        self.assertIsNone(self.check(st(0, 0), since + messengers.UNREADABLE_FOR + 360), 'a message read since: the link is fine')

    def test_read_once_a_minute(self):
        n = []
        wabridge.check_link(None, self.C, read=lambda: n.append(1) or {'connected': True}, now=1000)
        wabridge.check_link(None, self.C, read=lambda: n.append(1) or {'connected': True}, now=1030)
        self.assertEqual(len(n), 1)


def test_a_bridge_that_cannot_resolve_whatsapp_says_it_is_the_network_not_a_restart():
    """A user's bridge, 2026-11-05: "WebSocket Error (getaddrinfo ENOTFOUND web.whatsapp.com)". Restart bridge fixes nothing there."""
    from taskuary import wabridge
    wabridge._LINK.update(at=0.0, down=0.0, restarted=0.0, err=None)
    st = {'connected': False, 'reconnect': {'at': 1, 'reason': 'WebSocket Error (getaddrinfo ENOTFOUND web.whatsapp.com)'}}
    assert wabridge.check_link(None, {'ConnectorId': 1}, read=lambda: st, now=1000.0) is None, 'inside the grace: nothing yet'
    err = wabridge.check_link(None, {'ConnectorId': 1}, read=lambda: st, now=1000.0 + wabridge.LINK_GRACE + wabridge.LINK_EVERY)
    assert 'cannot reach WhatsApp' in err and 'company network' in err and 'Restart bridge' not in err
    wabridge._LINK.update(at=0.0, down=0.0, restarted=0.0, err=None)
