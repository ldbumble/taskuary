"""A launch acknowledgement never advances a list of independent commands."""
import threading
import time
from unittest.mock import patch
from taskuary import agenttools, bulkcard, serve
from test_bulk_card import world


def commands(tmp_path):
    s, tid = world('coding')
    agenttools._many(s, tid, 'propose', {'kind': 'command', 'cwd': str(tmp_path),
                    'items': [{'text': 'Write-Output first'}, {'text': 'Write-Output second'}]}, {})
    key = s._one("SELECT Batch FROM review WHERE TaskId=?", (tid,))['Batch']
    return s, key


def test_wait_for_failure_before_starting_second(tmp_path):
    s, key = commands(tmp_path)
    started, finish, calls = threading.Event(), threading.Event(), []

    def run(*args, command, **kwargs):
        calls.append(command)
        if len(calls) > 1: return 0, 'ok', None
        started.set()
        return None, '', {'running': True, 'run': 'fake', 'log': 'fake.log'}

    def state(_):
        return {'running': not finish.is_set(), 'exit': 1, 'tail': 'file missing'}

    with patch.object(serve, 'run', run), patch.object(serve, 'state', state), patch.object(bulkcard, 'told') as told:
        bulkcard.run(s, key)
        assert started.wait(4)
        time.sleep(.4)
        try:
            assert len(calls) == 1
            assert bulkcard.state(s, key)['done'] == 0
        finally: finish.set()
        for _ in range(100):
            if told.called: break
            time.sleep(.05)
        told.assert_called_once()
        assert len(calls) == 2
        st = bulkcard.state(s, key)
        assert st['done'] == st['failed'] == 1
        assert 'file missing' in next(iter(st['rows'].values()))

def test_stop_is_scoped_to_the_attempt_and_skips_queue(tmp_path):
    s, key = commands(tmp_path)
    started, stopped = threading.Event(), threading.Event()
    def run(*args, **kwargs):
        started.set()
        return None, '', {'running': True, 'run': 'held', 'log': 'fake.log'}
    def state(_): return {'running': not stopped.is_set(), 'stopped': stopped.is_set()}
    with patch.object(serve, 'run', side_effect=run) as launch, patch.object(serve, 'state', state), \
         patch.object(serve, 'stop', side_effect=lambda _: stopped.set() or True), patch.object(bulkcard, 'told') as told:
        attempt = bulkcard.run(s, key)['id']
        assert started.wait(4)
        assert bulkcard.cancel(s, key, 'old')['state'] == 'running'
        bulkcard.cancel(s, key, attempt)
        assert stopped.wait(4)
        for _ in range(100):
            if told.called: break
            time.sleep(.05)
        assert launch.call_count == 1
        told.assert_called_once()
        assert bulkcard.rows(s, key)[1]['Went'].startswith('Not run')


def test_restart_uses_exact_saved_exit_once(tmp_path):
    from taskuary import verdicts, commandrun
    import json
    s, key = commands(tmp_path)
    row, _ = bulkcard.rows(s, key)
    rid = row['ReviewId']
    final = json.dumps({**json.loads(row['DraftText']), 'result': {'execution': 'running', 'run': 'test'}})
    s.decide_review(rid, 'approved', final, 'owner')
    s._exec("UPDATE review SET AttemptId='a' WHERE ReviewId=?", (rid,))
    meta = {'tid': row['TaskId'], 'review': rid, 'run': 'test', 'attempt': 'a'}
    # The process record can disappear after recovery observes its exit.
    states = iter([{'running': False, 'exit': 0}])
    def state(_): return next(states, {'running': False, 'gone': True})
    with patch.object(serve, '_meta', return_value=meta), patch.object(serve, 'state', state), \
         patch.object(serve, 'printed', return_value=('done', 0)), patch.object(serve, 'run') as launch:
        assert not verdicts.cut_acts(s)
        assert s.get_review(rid)['Went'] == 'ok'
        assert not verdicts.cut_acts(s)
        assert json.loads(s.get_review(rid)['FinalText'])['result']['exit'] == 0
        assert not commandrun.settle(s, rid, 'test', {'exit': 1})
        launch.assert_not_called()
