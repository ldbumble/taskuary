"""A CARD SETTLED BY NO PRESS ON IT ANSWERS THE CALL HELD AT IT (verdicts.settle - the press's own rule, for every road that decides a review
without his press: his close of the task, a fold into another, a routine's next run, a pull request merged upstream).

The shape: a hook's held step (`git push`) waited on its card's token; he closed the task, or folded it into another, and the review was
decided straight in the store - the token was never released, so the call sat at a decided card with its row still reading `waits`; and a
card whose call was gone (a restart) kept reading `gone` under a settled review. Through the real store, tools and roads; no browser, no
model. The people are invented."""
import json, threading, time
from unittest import mock

import pytest

from taskuary import agenttools, cardrow, ci, concierge, general, github, presswait, reshape, workflows
from taskuary.store import MemoryStore

REPLY = dict(Kind='draft', DraftText='Thursday at 2 pm works.', Deliver=json.dumps({'channel': 'email', 'to': ['erin@northwind.example'], 'subject': 'Site visit'}))
MERGE = dict(Kind='action', DraftText=json.dumps({'action': 'merge_pr', 'repo': 'northwind/ledger', 'number': 7}))


class World:
    "One task its agent works, and one call of that agent held at a card - the wake stood in at its one seam."
    def __init__(self):
        self.s, self.woke, self.out, self.rid, self.over = MemoryStore(), [], {}, 0, False
        self.tid = self.s.create_task({'Title': 'Site visit with Erin', 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 'owner')
        self._on = [mock.patch.object(general, 'to_agent', lambda *a, **k: self.woke.append(a) or 'woke')]
        for m in self._on: m.start()
    def _held(self, call):
        self.th = threading.Thread(target=call, daemon=True); self.th.start()
        end = time.time() + 5
        while time.time() < end and not (self.rid and presswait.holding(self.rid, (self.s, self.tid))): time.sleep(.02)
        assert presswait.holding(self.rid, (self.s, self.tid)), 'no call is held at the card'
    def tool(self, **card):
        "A tool of the agent raises a card and waits at it (agenttools.wait_for), reading the store."
        def call():
            presswait.RAISED.set(presswait.Raised())
            self.rid = self.s.add_review({'TaskId': self.tid, 'Status': 'pending', 'Origin': 'agent', 'Reason': 'the agent wrote this', **card})
            self.out['said'] = agenttools.wait_for(self.s, self.tid, [self.rid], gone=lambda: self.over)
        self._held(call)
    def hook(self, **_):
        "A CLI's own command, held by its hook on the card's token (presswait.wait)."
        tok = presswait.new()
        self.rid = self.s.add_review({'TaskId': self.tid, 'Status': 'pending', 'Origin': 'agent', 'Kind': 'action', 'Reason': 'the agent runs a command',
                                      'DraftText': json.dumps({'action': 'shell_act', 'command': 'git push', 'what': 'push the branch', 'wait': tok})})
        presswait.filed(tok, self.s, self.tid, self.rid)
        self._held(lambda: self.out.update(said=presswait.wait(tok, 20, gone=lambda: False)))
    def restarted(self, **card):
        "...and its session ended and the app started again under it: the card stands, no call waits at it."
        self.tool(**card); self.over = True; self.th.join(5); cardrow.reboot(self.s)
        assert cardrow.held(self.s, self.tid, self.rid) == cardrow.GONE
    def close(self):
        for m in self._on: m.stop()


def _closed(w): concierge.close_task(w.s, w.tid, 'owner')
def _folded(w): reshape.merge_tasks(w.s, w.tid, w.s.create_task({'Title': 'Site visit, filed twice', 'Kind': 'general', 'Status': 'in_progress'}, 'owner'), 'owner')
def _next_run(w): workflows.land(w.s, w.s.get_task(w.tid), 'schedule')
def _merged_upstream(w):
    with mock.patch.object(ci, '_conn', return_value={'Secret': 'stand-in'}), mock.patch.object(github, 'pr', return_value={'state': 'closed', 'merged': True}), \
         mock.patch.object(ci, '_save_pr'):
        ci.pr_ended(w.s, w.tid, {'repo': 'northwind/ledger', 'number': 7}, {'state': 'closed', 'merged': True})
ROADS = {f.__name__[1:]: f for f in (_closed, _folded, _next_run, _merged_upstream)}


@pytest.mark.parametrize('how', ['tool', 'hook', 'restarted'])
@pytest.mark.parametrize('road', ROADS)
def test_a_card_settled_by_no_press_answers_the_call_held_at_it_and_wakes_nobody(road, how):
    if road == 'merged_upstream' and how == 'hook': pytest.skip('a merge card is raised by a tool, never a hook')
    w = World()
    try:
        getattr(w, how)(**(MERGE if road == 'merged_upstream' else REPLY))
        ROADS[road](w)
        w.th.join(5)
        assert not w.th.is_alive(), 'the call still waits at a card that is decided'
        assert w.s.get_review(w.rid)['Status'] not in ('pending', 'held')
        assert not cardrow.waiting(w.s, w.tid), 'a decided card still reads as waiting on him'
        assert cardrow.held(w.s, w.tid, w.rid) == cardrow.ANSWERED, 'its row says a call waits, or is owed a wake, at a settled card'
        assert not presswait.holding(w.rid, (w.s, w.tid))
        if how == 'hook': assert w.out['said'][0] == presswait.DISMISSED and w.out['said'][1], w.out     # ...answered not done, with why
        if how == 'tool': assert w.out.get('said'), w.out
        assert w.woke == [], 'a card nobody pressed woke its agent'
    finally: w.close()
