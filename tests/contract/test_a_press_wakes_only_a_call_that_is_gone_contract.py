"""A PRESS WAKES ITS AGENT ONLY WHERE THE CALL THAT WAITED AT ITS CARD IS GONE, AND THEN ONCE - LOCKED (the owner, 2026-12-09: "It says things
but doesn't do them. It says duplicate things." - asked whether Taskuary should judge or wake an unfinished turn: "we should never ever have
that ... that's bad design." - "yes remove all of it").

A write is a permission prompt: the call that raised the card waits at it, and his press is that call's answer - what came of it, went or
failed, or his no as his. Nobody is woken for it: the agent's own turn goes on. Only where that call is gone - the app started again, its
process ended, its turn over - does his press wake the agent, ONCE, with what came of it (verdicts.told). Nothing else about a press wakes:
not a step the agent named after it (`after_press` is kept on the card, and decides nothing), not a job Taskuary read as unmet, not a wake
owed until every card is settled. His Dismiss wakes nobody. A card no call of an agent raised - a reply triage opened, his own - never had
a call: nobody is woken.

Through the real tools and routes (/api/mcp, /api/reviews/N/decide); the far side of a press and the agent's own process are stood in at their
seams, so a wake is counted where a turn would start. No browser, no model. The people and the company are invented.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import contextlib, json, time
from unittest import mock

import pytest

from taskuary import card, events, general, linkedin, outbound, presswait, server, terminal as term
from tests.contract.test_agent_job_contract import OWNER, LinkedIn, World, c

WORDS = 'The Northwind ledger portal is live Monday.'


@pytest.fixture
def w(tmp_path):
    world = World(tmp_path / 'taskuary.db'); world.turns = []
    with mock.patch.dict(term.SESSIONS, {'run1': world.live}, clear=True): yield world
    world.close()


@contextlib.contextmanager
def turns(w):
    "Every turn Taskuary starts on the task while this holds - a live agent's next turn, a resting one's wake, a new start - counted in `w.turns`, none run."
    def woke(store, tid, actor='owner', said='', heard=None, **k): w.turns.append('woke'); heard and heard(); return True
    with mock.patch.object(general, '_next_turn', lambda store, tid, sess, said, *a, **k: w.turns.append('told')), \
         mock.patch.object(general, 'follow_up', woke), \
         mock.patch.object(server, '_start_new_task', lambda tid, *a, **k: w.turns.append('started') or {'started': True}):
        yield


def press(w, rid, verb='approve', n=0):
    "His press as his page sends it, LinkedIn stood in, every turn it starts counted."
    p = w.proposal(rid)
    body = {'verb': verb, **({'final_text': p.get('text'), 'shown': p} if verb == 'approve' else {})}
    with mock.patch.multiple(linkedin.requests, get=w.net.get, post=w.net.post, put=w.net.put), turns(w):
        out = c.post(f'/api/reviews/{rid}/decide', headers=OWNER, json=body).json()
        end = time.time() + 1.0
        while time.time() < end and len(w.turns) <= n: time.sleep(.02)
    return out


def raised(w, **more):
    "A post its agent raised by a call that is over by the time he presses: its card's id."
    before = w.newest()
    w.agent('propose', kind='post', network='linkedin', text=WORDS, **more)
    assert w.newest() > before, 'the call raised no card'
    return w.newest()


def gone(w):
    "The app starts again: no session, no call waiting anywhere."
    w.restart()
    return mock.patch.dict(term.SESSIONS, {}, clear=True)


# ── a call waits: the press is its answer ───────────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize('more', [{}, {'after_press': 'reply to Gail that it is posted'}], ids=['plain', 'a step named after the press'])
def test_a_press_on_a_card_its_call_waits_at_is_that_calls_answer_and_wakes_nobody(w, more):
    "The call's own answer carries what came of the press; no turn is started - with a step named after the press as without."
    call = w.held('propose', kind='post', network='linkedin', text=WORDS, **more)
    assert presswait.holding(call.rid) and w.net.calls == [], 'the call waits at its card and nothing has left'
    assert press(w, call.rid)['ok'] and w.net.posted == [WORDS]
    said, err = call.answer()
    assert not err and f'rv{call.rid}' in said, said
    assert w.turns == [], f'the press was the call\'s answer: {w.turns}'


def test_a_press_that_fails_on_a_card_its_call_waits_at_is_that_calls_answer_too(w):
    call = w.held('propose', kind='post', network='linkedin', text=WORDS)
    w.net = LinkedIn(fail=True)
    assert press(w, call.rid).get('act_failed')
    said, _err = call.answer()
    assert '500' in said and w.turns == [], (said, w.turns)


def test_his_no_on_a_card_its_call_waits_at_is_that_calls_answer_as_his(w):
    call = w.held('propose', kind='post', network='linkedin', text=WORDS)
    assert press(w, call.rid, 'reject')['ok'] and w.net.calls == []
    said, _err = call.answer()
    assert 'he ' in said and w.turns == [], (said, w.turns)


# ── the call is gone: one wake, with what came of it ────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize('more', [{}, {'after_press': 'reply to Gail that it is posted'}], ids=['plain', 'a step named after the press'])
def test_a_press_on_a_card_whose_call_is_gone_runs_what_was_shown_and_wakes_its_agent_once(w, more):
    "After a restart his press runs exactly the card, and its agent is started once on what came of it; pressed again, nothing more."
    rid = raised(w, **more)
    with gone(w):
        assert w.s.get_review(rid)['Status'] == 'pending' and not presswait.holding(rid)
        out = press(w, rid)
        assert out['ok'] and w.net.posted == [WORDS], out
        assert len(w.turns) == 1, w.turns
        told = w.told()
        assert f'rv{rid}' in told and 'ledger portal' in told, f'the wake says what came of the press: {told}'
        again = press(w, rid, n=1)
        assert not again['ok'] and len(w.net.posted) == 1 and len(w.turns) == 1, 'a second press does nothing and wakes nobody'


def test_a_press_on_a_card_whose_call_is_over_tells_the_live_agent_once(w):
    "Its turn ended over the card (no call waits) and its session still lives: the press is its next turn, once."
    rid = raised(w)
    assert press(w, rid)['ok'] and w.turns == ['told'], w.turns


def test_a_press_that_fails_on_a_card_whose_call_is_gone_wakes_once_and_the_card_keeps_the_failure(w):
    rid = raised(w)
    with gone(w):
        w.net = LinkedIn(fail=True)
        out = press(w, rid)
        assert not out['ok'] and out.get('act_failed') and out.get('told'), out
        assert len(w.turns) == 1, w.turns
        assert '500' in (w.s.get_review(rid)['ActError'] or '') and card.of_review(w.s, w.s.get_review(rid))['state'] == 'failed'
        assert f'rv{rid}' in w.told() and 'failed' in w.told()


def test_his_dismiss_wakes_nobody_and_is_told_as_his_at_the_next_turn(w):
    rid = raised(w)
    with gone(w):
        assert press(w, rid, 'reject')['ok'] and w.net.calls == []
        assert w.turns == [], 'his no wakes nobody'
        told = w.told()
        assert f'Card rv{rid}' in told and 'he turned it down' in told, told


def test_a_press_with_the_call_gone_starts_no_turn_while_another_card_of_the_task_waits(w):
    "Nothing of the agent's comes under a card that waits: what came of the press is its event, read by the turn the last press starts."
    first, second = raised(w), None
    w.agent('propose', kind='post', network='linkedin', text='A second post about the portal.'); second = w.newest()
    assert second > first
    with gone(w):
        waiting = [r['ReviewId'] for r in w.cards()]
        assert len(waiting) == 2, 'both stand, the second kept behind the first'
        assert press(w, first)['ok'] and w.turns == [], f'a turn was started under a card that waits: {w.turns}'
        assert press(w, second)['ok'] and len(w.turns) == 1, w.turns
        told = w.told()
        assert f'rv{first}' in told and f'rv{second}' in told, f'the one wake carries both: {told}'


# ── no call ever waited at it ───────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_a_card_no_agent_call_raised_wakes_nobody(w):
    "A letter no agent wrote - triage's, his own: its Send goes, and no agent is started or told to answer under it."
    rid = w.s.add_review({'TaskId': w.tid, 'Kind': 'slot', 'Status': 'pending', 'Origin': 'triage', 'DraftText': 'Hi Erin - live Monday. Alex',
                          'Deliver': json.dumps({'channel': 'email', 'to': ['erin@northwind.example'], 'subject': 'Portal'})})
    sent = []
    with mock.patch.object(outbound, 'send_out', lambda *a, **k: sent.append(k) or {'channel': 'email', 'to': ['erin@northwind.example'], 'cc': []}), \
         mock.patch.object(outbound, 'send_block', lambda *a, **k: ''), turns(w):
        out = c.post(f'/api/reviews/{rid}/decide', headers=OWNER, json={'verb': 'approve', 'final_text': 'Hi Erin - live Monday. Alex'}).json()
        time.sleep(.3)
    assert out['ok'] and len(sent) == 1, out
    assert w.turns == [], f'no call was ever there: {w.turns}'
    assert events.pending(w.s, w.tid), 'what went is on the task, for the next turn anyone starts'
