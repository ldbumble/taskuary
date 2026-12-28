"""WHAT CAME OF HIS PRESS REACHES ITS AGENT ONCE, WHENEVER ITS SESSION ENDS (the loop review, 2026-12-27): while the act runs, in the middle of a bulk
run, behind a card that ended on GitHub, or as the app restarts over the last row. Through the real tools and routes, on the locked wake test's world."""
import contextlib, time
from unittest import mock

import pytest

from taskuary import bulkcard, cardrow, ci, events, general, linkedin, terminal as term, verdicts
from tests.contract.test_agent_job_contract import LinkedIn
from tests.contract.test_a_press_wakes_only_a_call_that_is_gone_contract import WORDS, gone, press, raised, turns, w  # noqa: F401


class Dies(LinkedIn):
    "Its agent's session ends while post `n` is going out."
    def __init__(self, w, n=1): super().__init__(); self.w, self.n = w, n
    def post(self, url, **k):
        out = super().post(url, **k)
        if len(self.posted) == self.n and self.w.live.alive: self.w.live.alive = False; term.SESSIONS.clear(); time.sleep(1.5)
        return out


@contextlib.contextmanager
def net(w):
    with mock.patch.multiple(linkedin.requests, get=w.net.get, post=w.net.post, put=w.net.put), turns(w): yield


def many(n): return [dict(kind='post', network='linkedin', text=f'{WORDS} {i}') for i in range(n)]


def test_a_session_that_ends_while_his_press_runs_is_woken_once_with_what_came_of_it(w):
    call = w.held('propose', kind='post', network='linkedin', text=WORDS)
    w.net = Dies(w); out = press(w, call.rid); call.th.join(8); time.sleep(.5)
    assert out['ok'] and len(w.net.posted) == 1 and len(w.turns) == 1, w.turns


def test_a_session_that_ends_mid_bulk_run_hears_the_whole_run_once_at_its_end(w):
    call = w.held('propose', items=many(3)); key = w.s.get_review(call.rid)['Batch']; w.net, seen = Dies(w, 2), []
    real = general.to_agent
    def to_agent(store, tid, said, *a, **k): seen.append((bulkcard.state(store, key)['state'], said)); return real(store, tid, said, *a, **k)
    with net(w), mock.patch.object(general, 'to_agent', to_agent):
        st = bulkcard.run(w.s, key, (), wait=True); call.th.join(8); time.sleep(.5)
    assert st['done'] == 3 and len(w.turns) == 1, w.turns
    assert [s for s, _ in seen if s == 'running'] == [] and any('3 done' in said for _, said in seen), seen


def test_a_card_that_ends_on_github_lets_the_press_it_held_back_be_told(w):
    a = raised(w); w.agent('propose', kind='post', network='linkedin', text='A second post'); b = w.newest()
    with gone(w):
        assert press(w, a)['ok'] and w.turns == [], 'the other card still waits: nothing starts under it'
        at = {'kind': 'pr', 'repo': 'northwind/ledger', 'number': 7}
        from taskuary import github, proposals
        with turns(w), mock.patch.object(proposals, '_action', lambda r: 'merge_pr' if r['ReviewId'] == b else 'linkedin_post'), \
             mock.patch.object(ci, '_conn', lambda *a: {'Secret': 'x'}), mock.patch.object(github, 'pr', lambda *a: {'state': 'closed', 'merged': True}):
            ci.pr_ended(w.s, w.tid, at, {'state': 'closed', 'merged': True}); time.sleep(.3)
        assert len(w.turns) == 1, w.turns


def test_a_card_that_ends_on_github_with_no_press_owed_wakes_nobody(w):
    b = raised(w)
    with gone(w), turns(w):
        rv = w.s.get_review(b); verdicts.told(w.s, rv, 'github', verdicts.upstream(w.s, rv, 'github', 'merged on GitHub'))
    assert w.turns == []


def test_a_restart_over_the_last_row_of_a_run_keeps_it_for_its_agents_next_start(w):
    w.agent('propose', items=many(2)); key = w.s.get_review(w.newest())['Batch']; first = bulkcard.rows(w.s, key)[0]['ReviewId']
    with net(w), mock.patch.object(bulkcard, 'told', lambda *a, **k: ''): bulkcard.run(w.s, key, (), wait=True)
    cardrow.run_set(w.s, w.tid, first, cardrow.RUNNING)        # ...the app went down between its last row and its end
    cardrow.reboot(w.s)
    with gone(w): bulkcard.cut(w.s)
    [note] = [r['Note'] for r in w.s._rows('SELECT Note FROM waitroom WHERE TaskId=? AND DeliveredAt IS NULL', (w.tid,))]
    assert 'restarted' in note and not events.pending(w.s, w.tid)
