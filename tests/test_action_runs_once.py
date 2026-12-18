"""An approved action runs ONCE. A reply's send is claimed before it leaves (store.claim_review_delivery); an action - a post, a push, a
merge - ran first and was only marked answered after, so two presses of one Approve (a double click, the desk and the phone) both ran it."""
import threading
from unittest import mock
from taskuary import proposals, verdicts
from taskuary.store import MemoryStore
from tests.waiting import until

def test_two_presses_of_one_approve_run_the_action_once():
    s = MemoryStore()
    tid = s.create_task({'Title': 'Run the monthly export', 'Kind': 'general', 'Status': 'waiting'}, 'router')
    rv = proposals.queue(s, tid, {'action': 'settings', 'changes': [{'name': 'poll_minutes', 'value': '5'}], 'why': 'the export comes in fast'}, 'agent')
    rid, ran, outs = rv['reviewId'], [], []
    def slow(*a, **k):
        ran.append(1)
        assert until(lambda: outs, 5), 'the other press must be answered while the first action is running'
        return {'said': 'written'}
    # Keep execute's store.outside() so the second press can see the in-flight claim.
    with mock.patch.object(proposals, '_run', slow), mock.patch.object(proposals, 'settle'), mock.patch('taskuary.verdicts.told'):
        ts = [threading.Thread(target=lambda: outs.append(verdicts.decide(s, s.get_review(rid), 'approve'))) for _ in range(2)]
        for t in ts: t.start()
        for t in ts: t.join()
    assert len(ran) == 1
    assert sorted(o['ok'] for o in outs) == [False, True]
    assert s.get_review(rid)['Status'] == 'approved'


def test_a_settings_press_answers_with_the_setting_as_it_reads_back_never_what_was_meant():
    """One act, read back: the settings press said "poll_minutes = 5" whatever the store kept. Its answer is the setting read after the write."""
    s = MemoryStore()
    tid = s.create_task({'Title': 'Run the monthly export', 'Kind': 'general', 'Status': 'waiting'}, 'router')
    rv = proposals.queue(s, tid, {'action': 'settings', 'changes': [{'name': 'poll_minutes', 'value': '5'}], 'why': 'the export comes in fast'}, 'agent')
    kept = s.set_setting
    with mock.patch.object(s, 'set_setting', lambda name, value, actor=None: kept(name, '15', actor)):     # ...a store that kept something else
        out = proposals.execute(s, s.get_review(rv['reviewId']), 'owner')
    assert out['changed'] == ['poll_minutes = 15'], out
