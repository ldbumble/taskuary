"""THE REPLAY'S SINK (taskuary/sink.py): in a replay every act a press hands outward goes through one seam and is written down, never run - a
letter on any channel, any connector's write, a repository act. Nothing reaches the network; an act with no sink path refuses. Invented people
throughout (Alex Doyle, northwind.example)."""
import json, socket
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import config, general, proposals, server, sink
from taskuary.reports import REGISTRY
from taskuary.store import SQLiteStore
from test_realloop_presses import Net, _world

c = TestClient(server.app)
SRV = config.load()['server']


@pytest.fixture
def replay(tmp_path, monkeypatch):
    monkeypatch.setenv(sink.FLAG, '1'); monkeypatch.setenv(sink.DIR, str(tmp_path / 'sink'))
    yield tmp_path


def test_outside_a_replay_the_seam_runs_the_act(monkeypatch):
    monkeypatch.delenv(sink.FLAG, raising=False)
    assert sink.out('letter', {}, lambda: {'channel': 'email'}) == {'channel': 'email'}


def test_no_act_a_press_can_run_reaches_the_network_in_a_replay(replay):
    """Every act the press road knows, at the one seam it leaves through: Taskuary's own store runs; every connector, repository, site and
    letter is written down and never run; one the sink has no path for refuses. The network is never touched."""
    ran = []
    def run(): ran.append(1); socket.create_connection(('mail.northwind.example', 25))
    with Net() as net:
        for a in sorted(set(proposals.ACTIONS) | {'letter', 'close_pr'}):
            if a in sink.OWN: continue
            assert a in sink.SUNK, f'{a} is an act a press runs with no sink path decided'
            got = sink.out(a, {'action': a, 'text': 'The ledger portal is live.'}, run, {'ReviewId': 7, 'TaskId': 3})
            assert got.get('sink') or got.get('channel'), got
        for t in REGISTRY:                       # ...every connector's executor, as a run_tool card runs it
            sink.out('run_tool', {'action': 'run_tool', 'type': t}, run, {'ReviewId': 8, 'TaskId': 3})
        with pytest.raises(RuntimeError, match='no sink path'):
            sink.out('a_new_act', {}, run)
        sink.plan('fails')
        with pytest.raises(sink.Failed):
            sink.out('letter', {'envelope': {'to': ['erin@northwind.example']}}, run)
    assert not ran and not net.tried
    assert {r['act'] for r in sink.caught()} >= {'letter', 'run_tool', 'merge_pr', 'comment_issue'}


def test_a_held_step_a_live_call_waits_on_has_no_sink_path(replay):
    "His yes there would let the agent's own process run it, where no sink reaches: refused, nothing runs."
    from taskuary import presswait
    with mock.patch.object(presswait, 'live', lambda w: True), pytest.raises(RuntimeError, match='no sink path'):
        sink.out('shell_act', {'command': 'git push', 'wait': 'w1'}, lambda: pytest.fail('ran'))


def test_a_letters_press_goes_to_the_sink_not_the_mailbox(replay, tmp_path):
    "His Send, through the whole press road: the sink has the letter he approved, the mailbox is never opened."
    from taskuary import outbound
    s = SQLiteStore(str(tmp_path / 'one.db'))
    with mock.patch.object(server, 'store', s), Net() as net, mock.patch.object(outbound, 'send_block', return_value=''), \
         mock.patch.object(general, 'to_agent', lambda *a, **k: 'woke'):
        tid, (rid, _) = _world(s)
        got = c.post(f'/api/reviews/{rid}/decide', headers={'X-Taskuary-Token': SRV['token']}, json={'verb': 'approve', 'final_text': 'Hi Erin - live Monday. Alex'}).json()
    assert got['ok'], got
    assert [r['act'] for r in sink.caught()] == ['letter'] and 'live Monday' in json.dumps(sink.caught()[0]['what'])
    assert not net.tried
