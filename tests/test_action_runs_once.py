"""An approved action runs ONCE. A reply's send is claimed before it leaves (store.claim_review_delivery); an action - a post, a push, a
merge - ran first and was only marked answered after, so two presses of one Approve (a double click, the desk and the phone) both ran it."""
import threading, time
from unittest import mock
from taskuary import proposals, verdicts
from taskuary.store import MemoryStore

def test_two_presses_of_one_approve_run_the_action_once():
    s = MemoryStore()
    tid = s.create_task({'Title': 'Run the monthly export', 'Kind': 'general', 'Status': 'waiting'}, 'router')
    rv = proposals.queue(s, tid, {'action': 'settings', 'changes': [{'name': 'poll_minutes', 'value': '5'}], 'why': 'the export comes in fast'}, 'agent')
    rid, ran, outs = rv['reviewId'], [], []
    def slow(*a, **k): ran.append(1); time.sleep(.3); return {'said': 'written'}      # sleep is the point: a slow act, still running at the second press
    with mock.patch.object(proposals, 'execute', slow), mock.patch.object(proposals, 'settle'), mock.patch('taskuary.general.approved'):
        ts = [threading.Thread(target=lambda: outs.append(verdicts.decide(s, s.get_review(rid), 'approve'))) for _ in range(2)]
        for t in ts: t.start()
        for t in ts: t.join()
    assert len(ran) == 1
    assert sorted(o['ok'] for o in outs) == [False, True]
    assert s.get_review(rid)['Status'] == 'approved'
