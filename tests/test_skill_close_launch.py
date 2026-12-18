from unittest.mock import patch
from taskuary import concierge, skill_learn
from taskuary.store import MemoryStore


def test_done_survives_skill_worker_launch_failure():
    store = MemoryStore()
    tid = store.create_task({'Title': 'Example', 'Status': 'open'}, 'owner')
    skill_learn.record(store, tid, {'open': 'example.org/start'})
    with patch.object(skill_learn, 'threading') as threads, patch.object(concierge, '_stop_behind'):
        threads.Thread.return_value.start.side_effect = RuntimeError('synthetic launch failure')
        try:
            assert concierge.close_task(store, tid)
        finally:
            assert store.get_task(tid)['Status'] == 'done'
            assert store._one('SELECT CloseId FROM skill_work WHERE Claimed=0')['CloseId']
            assert not concierge.close_task(store, tid)
            assert threads.Thread.return_value.start.call_count == 1
        threads.Thread.side_effect = lambda target, **kw: type('Inline', (), {'start': staticmethod(target)})()
        with patch.object(skill_learn, 'learn') as learn:
            skill_learn.resume(store)
            skill_learn.resume(store)
            learn.assert_called_once()
