from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import subprocess
import threading
import pytest

from taskuary import card, gate, ledger, presswait, shellgate, spawn, verdicts
from taskuary.store import MemoryStore


@pytest.fixture
def held(monkeypatch, tmp_path):
    with closing(MemoryStore()) as s:
        tid = s.create_task(dict(Title='Fix ledger', Status='open', Kind='general'), 'owner')
        monkeypatch.setattr(shellgate, 'as_him', lambda *a, **kw: (None, ''))
        out = shellgate.check(s, tid, 'run1', 'git push origin main', 'Bash', str(tmp_path), waits=True)
        row = s._one("SELECT * FROM review WHERE TaskId=? AND Status='pending'", (tid,))
        yield s, tid, row, out
        presswait.drop(out.get('wait'))


def test_release_wins_while_session_exits():
    token = presswait.new()
    def gone():
        assert presswait.release(token, presswait.APPROVED)
        return True
    assert presswait.wait(token, 2, gone=gone) == (presswait.APPROVED, '')
    assert not presswait.live(token)


def test_historical_release_is_not_proof_of_success():
    old = {'action': 'shell_act', 'wait': 'old', 'command': 'git push origin main',
           'result': {'performed': 'Push', 'said': ''}}
    r = {'Kind': 'action', 'Status': 'approved', 'FinalText': json.dumps(old)}
    assert card.result_state(r) == 'unconfirmed'
    assert card.shown({'row': r})['execution'] == 'unknown'
    old['result'] = {'said': 'exit 0'}
    assert card.result_state(dict(r, FinalText=json.dumps(old))) == 'done'


@pytest.mark.parametrize('exit_code', [0, 1, 124])
def test_waiting_git_gets_one_durable_result(held, monkeypatch, exit_code):
    s, tid, row, out = held
    rid = row['ReviewId']
    started, finish = threading.Event(), threading.Event()
    monkeypatch.setattr(gate, 'check', lambda *a, **kw: out)
    monkeypatch.setattr(shellgate, 'his_git', lambda *a: ({}, ''))
    monkeypatch.setattr(shellgate, '_approved_github', lambda *a: None)
    monkeypatch.setattr(shellgate, 'sign_in', lambda *a: {})
    def run(args, **kw):
        started.set()
        assert finish.wait(5)
        if exit_code == 124: raise subprocess.TimeoutExpired(args, 600)
        return subprocess.CompletedProcess(args, exit_code, b'', b'! [rejected] main -> main (non-fast-forward)' if exit_code else b'')
    monkeypatch.setattr(spawn, 'run', run)
    with ThreadPoolExecutor() as pool:
        job = pool.submit(shellgate.git_run, s, tid, 'run1', ['git','push','https://github.com/org/app.git','main'])
        try:
            result = verdicts.decide(s, row, 'approve')
            assert result['ok'], result
            assert started.wait(3)
            running = s.get_review(rid)
            assert card.execution(running) == 'running'
            assert card.final(s, [running], on=True) is None
            assert not ledger.went(s, rid)
        finally: finish.set()
        assert job.result(timeout=5)['rc'] == exit_code
    final = s.get_review(rid)
    assert not s.review_execution(running, {'exit': 0})
    assert card.result_state(final) == {0:'done', 1:'failed', 124:'unconfirmed'}[exit_code]
    assert len(ledger.rows(s, task=tid, act='went')) == int(exit_code == 0)
    if exit_code == 1:
        assert 'non-fast-forward' in final['ActError']
        assert 'Nothing of' not in card.view(s, final)['words']


@pytest.mark.parametrize('released', [True, False])
def test_restart_keeps_an_uncertain_press_out_of_the_retry_queue(held, released):
    s, tid, row, out = held
    rid = row['ReviewId']
    if released:
        assert verdicts.decide(s, row, 'approve')['ok']
        assert card.execution(s.get_review(rid)) == 'released'
        assert not ledger.went(s, rid)
    else:
        s.audit('review', rid, verdicts.ACT_STARTED, 'owner', 'human', {})
    assert verdicts.cut_acts(s) == [rid]
    assert not verdicts.cut_acts(s)
    r = s.get_review(rid)
    assert card.uncertain(r) and not card.press_failed(r)
    assert not card.view(s, r)['presses']
    assert not verdicts.decide(s, r, 'approve')['ok']
    assert not ledger.went(s, rid)
