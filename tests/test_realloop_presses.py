"""THE REPLAY PRESSES EVERY CARD (the owner, 2026-12-09: "Why doesn't the walk through tests press all the buttons. It should do that as part of
the tests of course"): tools/realloop/presses.py presses each card an agent raised with every answer locked rules 2-4 name, through the routes
his page uses, and nothing it presses leaves the machine - the app's replay sink (taskuary/sink.py) takes every act at the one seam a press's
act leaves through. Invented people throughout (Alex Doyle, northwind.example)."""
import json, socket, sys
from pathlib import Path
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import config, general, guard, server
from taskuary.store import SQLiteStore

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools' / 'realloop'))
import presses  # noqa: E402

c = TestClient(server.app)
SRV = config.load()['server']


class Net:
    "The network, stood in: any connection past this computer FAILS THE TEST, and is kept."
    def __init__(self): self.tried = []
    def __enter__(self):
        real = socket.socket.connect
        def connect(s, addr):
            if isinstance(addr, tuple) and not str(addr[0]).startswith('127.') and addr[0] not in ('::1', 'localhost'):
                self.tried.append(addr); raise AssertionError(f'a replay reached the network: {addr}')
            return real(s, addr)
        self._p = [mock.patch.object(socket.socket, 'connect', connect),
                   mock.patch.object(socket, 'create_connection', lambda addr, *a, **k: (self.tried.append(addr), (_ for _ in ()).throw(AssertionError(f'a replay reached the network: {addr}')))[1])]
        for p in self._p: p.start()
        return self
    def __exit__(self, *a):
        for p in self._p: p.stop()


def _world(s, met=True):
    "One task its agent worked: an email card and a post card raised by separate calls, its turn ended saying whether its job is met (`met`)."
    tid = s.create_task({'Title': 'Tell Erin the portal is live', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
    s.add_message({'TaskId': tid, 'ExternalId': 'own-1', 'Channel': 'own', 'Subject': 'Portal', 'FromName': 'You', 'BodyText': 'Tell Erin and post it.', 'Status': 'routed'})
    s.save_connector({'Type': 'imap', 'Name': 'Northwind mail', 'Active': 1, 'ConfigJson': json.dumps({'address': 'alex@northwind.example'})}, 'owner')
    li = s.get_connector_by_type('linkedin')
    s.save_connector({'ConnectorId': li['ConnectorId'], 'Active': 1, 'Secret': 'stand-in', 'ConfigJson': json.dumps({'member_name': 'Alex Doyle', 'author': 'urn:li:person:ALEX1'})}, 'owner')
    hdr = {'X-Taskuary-Token': SRV['agent_token'], guard.TASK_HDR: guard.task_proof(SRV, tid)}
    def agent(name, **args):
        r = c.post(f'/api/mcp?task={tid}', headers=hdr, json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': name, 'arguments': args}}).json()['result']
        assert not r['isError'], r
        return json.loads(r['content'][0]['text'])
    a = agent('propose', kind='email', to=['erin@northwind.example'], subject='Portal', text='Hi Erin - the portal is live Monday. Alex')
    b = agent('propose', kind='post', network='linkedin', text='The ledger portal is live.')
    s.add_comment(tid, 'assistant', general.SUMMARY_TYPE, json.dumps({'did': 'Set up for your press.', 'on_you': [], 'nothing_left': met}))
    return tid, [a.get('review_id') or a.get('review'), b.get('review_id') or b.get('review')]




def test_a_replay_presses_each_card_with_each_answer_and_the_chat_is_read_once_per_press(tmp_path):
    db = tmp_path / 'moment.db'
    s = SQLiteStore(str(db))
    with mock.patch.object(server, 'store', s): tid, ids = _world(s)
    with Net() as net:
        got = presses.Round(db, tmp_path / 'work').run()
    pressed = [(p['card'], p['answer']) for p in got['presses'] if not p.get('skipped')]
    assert pressed == [(r, a) for r in ids for a in presses.ANSWERS], got['presses']
    assert [p['reads'] for p in got['presses']] == [1] * len(pressed), [(p['card'], p['answer'], p['reads']) for p in got['presses']]
    assert not net.tried and not got['network_tried']
    assert not got['findings'], json.dumps(got['findings'], indent=1)


def test_a_job_left_unmet_is_woken_once_by_the_press_that_settles_its_last_card_and_never_by_his_no(tmp_path):
    "Locked rule 3, as the round reads it: no wake while another card of the task waits; the last card's yes wakes once; his no never."
    db = tmp_path / 'moment.db'
    s = SQLiteStore(str(db))
    with mock.patch.object(server, 'store', s): tid, (a, b) = _world(s, met=False)
    got = presses.Round(db, tmp_path / 'work', ('approve', 'dismiss', 'fails')).run()
    woke = {(p['card'], p['answer']): len(p['woken']) for p in got['presses']}
    assert woke == {(a, 'approve'): 0, (a, 'dismiss'): 0, (a, 'fails'): 0, (b, 'approve'): 1, (b, 'dismiss'): 0, (b, 'fails'): 1}, woke
    assert not got['findings'], json.dumps(got['findings'], indent=1)


def test_the_round_says_what_a_bad_press_did():
    "A settled card still lit, two wakes for one press, three reads, a second press that went again, an edit that did not go: each a finding."
    rec = {'answer': 'twice', 'card': 5, 'act': 'run_tool', 'view': {'state': 'done', 'mark': 'approved', 'words': 'Approved.', 'error': '', 'waits': True, 'lit': True,
           'presses': ['approve']}, 'drawn': {'status': 'approved'}, 'reads': 3, 'woken': [{'said': ''}, {'said': ''}], 'expect_wakes': 0, 'told': '',
           'sink': [{'review': 5, 'outcome': 'went', 'what': {}}], 'second': {'ok': True, 'sink': 1, 'woken': 0}, 'answered': {}}
    roots = {f['root'] for f in presses.judge(rec, {'NextStep': ''})}
    assert roots == {'press-settled', 'press-wake', 'press-reads', 'press-twice'}, roots
    edit = {**rec, 'answer': 'edit', 'view': {**rec['view'], 'waits': False, 'lit': False}, 'reads': 1, 'woken': [], 'second': None,
            'sink': [{'review': 5, 'outcome': 'went', 'what': {'text': 'The ledger portal is live.'}}]}
    assert {f['root'] for f in presses.judge(edit, {})} == {'press-edit'}
    assert {f['root'] for f in presses.judge({**edit, 'answer': 'approve', 'drawn': None}, {})} == {'press-vanished'}


def test_the_chat_is_read_as_the_page_reads_it():
    "One burst of this tab's own writes is one read; another's write is read at once; a write on another task is not this chat's."
    own = lambda at: (at, 'task-changed', {'task_id': 1, 'by': presses.TAB})
    assert presses.page_reads([own(0), own(0.01), own(0.5)], 1) == 1
    assert presses.page_reads([own(0), (0.3, 'task-changed', {'task_id': 1})], 1) == 1, "another's write reads the burst with it"
    assert presses.page_reads([own(0), (3.0, 'task-changed', {'task_id': 1})], 1) == 2
    assert presses.page_reads([own(0), (0.3, 'task-changed', {'task_id': 2})], 1) == 1
    assert presses.page_reads([], 1) == 0


def test_the_round_refuses_every_socket_past_this_computer():
    with presses.wall() as w:
        for at in (('mail.northwind.example', 25), ('192.0.2.1', 25)):
            with pytest.raises(OSError, match='reaches nothing past this computer'): socket.create_connection(at, timeout=1)
    assert len(w.tried) == 2 and socket.getaddrinfo.__module__ == 'socket'
