"""A POST AND THEN NOTHING IS NEVER ACCEPTABLE (the owner, 2026-11-29: "before i edited the post and posted linkedin i saw three tabs, then i hit
post and the other tabs were gone and no new post came below. That should never happen" - and "we should never have a post and then nothing").
One invariant over every card that has siblings - a set under tabs, separate calls one after another, a list card - and every press outcome:
after the press every sibling that waits is still in the page's read with its tab, still drawn (the set's one card, or the next card in view),
and the task reads as waiting on him while any does. And a set is ONE action card for waking (the owner's written OK, 2026-11-29: "it should
not wake agent when you hit post on one card ... you do not move on until all 3 are either posted or errored or dismissed"): no press on one
tab done on the card wakes its agent; once every tab is settled it is woken once, where one failed or a step of its own follows - and one that cannot
finish on the card (failed, handed for the site) moves on at once (MOVES_ON).

Through the real tools and routes (the contract world: a stand-in LinkedIn, X and Reddit never connected). Invented people only."""
import json

import pytest
from unittest import mock

from contract.test_cards_stay_contract import OWNER, World, c, drawn
from taskuary import cardqueue, linkedin, terminal as term

NETS = ('linkedin', 'x', 'reddit')
MINE = 'My own words on the ledger portal.'


@pytest.fixture
def w(tmp_path):
    world = World(tmp_path / 'taskuary.db')
    with mock.patch.dict(term.SESSIONS, {}, clear=True): yield world
    world.close()


def a_set(w): return w.one_call([{'network': n, 'text': f'The ledger portal is live ({n}).'} for n in NETS])


def press(w, rid, verb='approve', text=None):
    "His press as his page sends it, `text` his own words typed into the card first (kept as he typed: /held)."
    p = json.loads(w.s.get_review(rid)['DraftText'])
    if text: assert c.post(f'/api/reviews/{rid}/held', headers=OWNER, json={'edit': {'text': text}}).json()['ok']
    body = {'verb': verb, **({'final_text': text or p.get('text'), 'shown': p} if verb == 'approve' else {})}
    with mock.patch.multiple(linkedin.requests, get=w.net.get, post=w.net.post, put=w.net.put), w.wakes():
        return c.post(f'/api/reviews/{rid}/decide', headers=OWNER, json=body).json()


def browser(w, rid, text=None):
    "Post via the browser on a tab whose network is not connected - handed to its agent, and the browser's own Post done."
    p = json.loads(w.s.get_review(rid)['DraftText'])
    with w.wakes(): out = c.post(f'/api/reviews/{rid}/via-browser', headers=OWNER, json={'final_text': text or p['text']}).json()
    assert out['ok'], out
    cardqueue.done(w.s, w.tid, 'posted at https://social.example/alex/posts/1')
    return out


def restart(w):
    "A restart between his edit and his press: nothing in memory carries over."
    from taskuary import browsergate, general, selfclose
    cardqueue._SEEN.clear(); general._WOKEN.clear(); selfclose._MARKS.clear(); browsergate.HANDS.clear()


def fail(w): w.net.fail = True


# what he does to the first tab he presses (LinkedIn, connected - X, Reddit by the browser), and what that tab is after it
SHAPES = {
    'post': (lambda w, ids: press(w, ids[0]), 'approved'),
    'edit, then post': (lambda w, ids: press(w, ids[0], text=MINE), 'approved'),
    'edit, restart, post': (lambda w, ids: (c.post(f'/api/reviews/{ids[0]}/held', headers=OWNER, json={'edit': {'text': MINE}}), restart(w), press(w, ids[0], text=MINE)), 'approved'),
    'a post that fails': (lambda w, ids: (fail(w), press(w, ids[0], text=MINE)), 'failed'),
    'dismiss': (lambda w, ids: press(w, ids[0], 'reject'), 'rejected'),
    'edit X, post via the browser': (lambda w, ids: browser(w, ids[1], MINE), 'approved'),
}


def stands(w, ids, settled):
    "THE INVARIANT: every tab still in the read with its name, the one card still drawn and waiting, the ones not pressed still his to press."
    cardqueue._SEEN.clear()
    d = c.get(f'/api/tasks/{w.tid}', headers=OWNER).json()
    tabs = {r['ReviewId']: r.get('Tab') for r in d['reviews']}
    assert [tabs.get(i) for i in ids] == ['LinkedIn', 'X', 'Reddit'], f'a tab went from the page: {tabs}'
    got = w.read()                                   # ...World.read: nothing drawn before is gone, nothing under a card that waits
    assert drawn(got) == [('card', ids[0], 'pending')], f'the set is not drawn as the one card that waits: {drawn(got)}'
    [line] = got['queue']['sets'].values()
    assert [t['rid'] for t in line] == ids and [t['done'] for t in line] == [i in settled for i in ids], line
    waits = [i for i in ids if i not in settled]
    assert all(w.s.get_review(i)['Status'] == 'pending' for i in waits), 'a tab he never pressed is no longer his to press'
    assert not cardqueue.row_over(w.s, w.tid) and set(waits) <= {r['ReviewId'] for r in w.s.waiting_reviews()}, 'the task does not read as waiting on him'


# ...WHAT CANNOT FINISH ON ITS CARD MOVES ON (the owner, 2026-12-02: "if it can't be solved on card it should move on always. General rule always
# wins"): a press that failed, or one handed to the agent for the site, wakes it at once, and the tabs left come back as a new card after
MOVES_ON = ('a post that fails', 'edit X, post via the browser')


def moved_on(w, ids, first):
    "The tabs left are not lost: moved off the card, then raised again as ONE new card at the foot once the agent's work is over."
    rest = [i for i in ids if i != first]
    assert all(cardqueue.moved(w.s.get_review(i)) for i in rest) and len(w.woken) == 1, w.woken
    w.says('Done what I could.')
    new = w.waiting(); got = w.read()
    assert len(new) == 2 and drawn(got)[-1] == ('card', new[0], 'pending'), drawn(got)
    names = dict(zip(ids, ('LinkedIn', 'X', 'Reddit')))
    assert [t['name'] for ts in got['queue']['sets'].values() for t in ts if t['rid'] in new] == [names[i] for i in rest]


@pytest.mark.no_send  # pins the hand-off road: a composer with no send
@pytest.mark.parametrize('shape', list(SHAPES))
def test_every_sibling_still_stands_and_waits_after_a_press_on_one_tab(w, shape):
    ids = a_set(w); w.says('Three posts are set up below.')
    stands(w, ids, set())
    do, became = SHAPES[shape]
    do(w, ids)
    first = ids[1] if 'X' in shape else ids[0]
    from taskuary.card import drawn as _card
    assert _card(w.s.get_review(first))['status'] == became
    if shape in MOVES_ON: return moved_on(w, ids, first)
    stands(w, ids, {first})
    # ...on the browser road too: a card with tabs is one action card, heard once its last tab settles (locked rule 3; walk 36, F4)
    assert w.woken == [], f'a press on one tab of three woke its agent: {w.woken}'
    if shape.startswith('edit') and 'X' not in shape: assert w.net.posted == [MINE], 'his edit is what went'


@pytest.mark.parametrize('shape', ['a post that fails', 'post'])
def test_the_set_wakes_its_agent_once_when_its_last_tab_settles_and_only_where_one_failed(w, shape):
    ids = a_set(w); w.says('Three posts are set up below.')
    press(w, ids[1], 'reject'); press(w, ids[2], 'reject')
    assert w.woken == [], 'nothing wakes while a tab still waits'
    SHAPES[shape][0](w, ids)
    assert len(w.woken) == (1 if 'fails' in shape else 0), w.woken
    cardqueue._SEEN.clear()
    assert cardqueue.row_over(w.s, w.tid) and [r[:2] for r in drawn(w.read())] == [('card', ids[0])]


def test_separate_cards_each_stand_in_view_after_each_outcome(w):
    """Separate calls: one after another (the owner, 2026-12-02: "never 2 cards waiting"), and each outcome - failed or dismissed - settles its
    own and brings the next, the rest still waiting."""
    a, b, d = (w.post(text=f'Post {i}.') for i in (1, 2, 3)); w.says('Three posts.')
    fail(w); press(w, a)
    cardqueue._SEEN.clear()
    assert [r[:2] for r in drawn(w.read())] == [('card', a), ('card', b)] and not cardqueue.row_over(w.s, w.tid)
    w.net.fail = False; press(w, b, 'reject')
    assert [r[2] == 'pending' for r in drawn(w.read())][1:] == [False, True] and not cardqueue.row_over(w.s, w.tid)


def test_a_list_card_stays_with_every_row_and_its_run_is_heard_once(w):
    "One act to many: a run that failed stays the one card with every row, and wakes its agent once for the run, never a row each."
    ids = w.one_call([{'text': f'Ledger portal tip {i}.'} for i in (1, 2, 3)], network='linkedin'); w.says('Three tips.')
    fail(w); st = w.run(w.s.get_review(ids[0])['Batch'])
    assert st['failed'] == 3 and len(w.woken) == 1, (st, w.woken)
    cardqueue._SEEN.clear()
    assert [r[:2] for r in drawn(w.read())] == [('card', ids[0])]
    assert {r['ReviewId'] for r in c.get(f'/api/tasks/{w.tid}', headers=OWNER).json()['reviews']} >= set(ids)


def test_a_tab_taskuary_posts_on_its_card_keeps_the_others_waiting_and_wakes_nobody(w):
    """Walk 3, F1 (2026-12-03): his Post via the browser on one tab of a set - one Taskuary puts up on the card (sitepost), its sign-in on the card
    too - took the tabs he never pressed off the card ("Not posted") and woke the agent. That press finishes on the card: the others wait there."""
    from taskuary import sitepost
    ids = a_set(w); w.says('Three posts are set up below.')
    p = json.loads(w.s.get_review(ids[1])['DraftText'])
    with mock.patch.object(sitepost, 'start', return_value=True), w.wakes():
        out = c.post(f'/api/reviews/{ids[1]}/via-browser', headers=OWNER, json={'final_text': p['text']}).json()
    assert out.get('posting'), out
    assert [w.s.get_review(i)['Status'] for i in (ids[0], ids[2])] == ['pending', 'pending'], 'a tab he never pressed left its card'
    assert not any(cardqueue.moved(w.s.get_review(i)) for i in ids) and w.woken == [], w.woken


def test_his_no_on_the_tabs_left_wakes_nobody_where_the_failed_tab_was_already_its_held_calls_answer(w):
    """Walk 3, F3 (2026-12-03): a four-tab post card; LinkedIn's press failed and was the answer of the call held at the card; his Dismiss of the
    last tab then woke the agent as if the failure were untold, and it wrote two closing lines. His no never wakes it (locked rule 3)."""
    from taskuary import events, presswait
    ids = w.one_call([{'network': n, 'text': f'The ledger portal is live ({n}).'} for n in ('linkedin', 'x', 'bluesky', 'reddit')])
    w.says('Four posts are set up below.')
    fail(w)
    with mock.patch.object(presswait, 'holding', lambda rid: rid == ids[0]): press(w, ids[0])
    events.commit(w.s, w.tid, events.top(w.s, w.tid))                  # ...what came of it went back as the held call's answer
    for i in ids[1:]: press(w, i, 'reject')
    assert w.woken == [], f'his no woke the agent: {w.woken}'


def test_his_done_on_a_page_waits_for_the_card_that_waits_and_wakes_the_agent_once_it_is_settled(w):
    """Walk 3, F2 (2026-12-03): with a four-tab card raised again waiting, his I'm done on a page woke the agent - "Thinking..." drawn under the
    card. A wake starts only once every card of the task that waits is settled (locked rule 3): then once, with what he did on the page."""
    from taskuary import browsergate
    ids = w.one_call([{'network': n, 'text': f'The ledger portal is live ({n}).'} for n in ('linkedin', 'x', 'bluesky', 'reddit')])
    w.says('Four posts are set up below.')
    with w.wakes(): browsergate._tell(w.s, w.tid, 'The owner pressed I\'m done on the page.', wake=True)
    assert w.woken == [], f'woken under a card that waits: {w.woken}'
    for i in ids: press(w, i, 'reject')
    assert len(w.woken) == 1 and "I'm done" in w.told(), (w.woken, w.told())


def test_a_tabs_try_again_refused_before_it_ran_is_handed_on_and_its_card_no_longer_waits(w):
    """Walk 42: one tab of a set failed, he pressed Try again, and the second try was refused before it ran (its connection signed out) - the
    tab stood 'pending' again, so the page folded away every word the agent said after it. A tab that cannot finish on its card moves on to
    its agent (locked rule 3): it is settled as failed, and nothing waits on the card."""
    ids = w.one_call([{'network': n, 'text': f'The ledger portal is live ({n}).'} for n in ('x', 'reddit', 'linkedin')])
    w.says('Three posts are set up below.')
    fail(w); press(w, ids[2])
    from taskuary import proposals
    from taskuary.card import drawn as _card
    assert proposals.retryable(w.s, w.s.get_review(ids[2])), 'Try again is lit on the failed tab'
    with mock.patch.object(proposals, 'validate', return_value=(False, 'LinkedIn is signed out')): press(w, ids[2])
    assert _card(w.s.get_review(ids[2]))['status'] == 'failed', 'his Try again left the tab waiting for a press'
    w.says('LinkedIn did not take it - connect it and I will post it.')
    got = w.read()                                   # ...World.read: nothing of the agent's under a card that waits
    assert not [r for r in drawn(got) if r[1] == ids[2] and r[2] == 'pending'], drawn(got)


def test_try_again_on_a_failed_tab_the_chat_moved_past_is_a_new_card_at_the_foot_never_the_old_one_relit(w):
    """The recorded walk of 0.4.6.43 (every road): a tabbed post card - X dismissed, Reddit dismissed, LinkedIn failed; the agent was woken and
    wrote words below. His Try again on the failed LinkedIn tab lit that tab again ABOVE the agent's later words - the chat went backwards
    (locked rule 10: a card the chat moved past is never relit; what still applies comes as a new card at the foot). His Try again there is a
    new card at the chat's foot with his words, its press going on there; the old card keeps that tab's mark."""
    from taskuary.card import drawn as _card
    ids = w.one_call([{'network': n, 'text': f'The ledger portal is live ({n}).'} for n in ('x', 'reddit', 'linkedin')])
    w.says('Three posts are set up below.')
    press(w, ids[0], 'reject'); press(w, ids[1], 'reject')
    fail(w); press(w, ids[2], text=MINE)
    assert len(w.woken) == 1, w.woken
    w.says('LinkedIn did not take it - Try again when it is back.')
    before = drawn(w.read())
    w.net.fail = False
    with mock.patch.multiple(linkedin.requests, get=w.net.get, post=w.net.post, put=w.net.put), w.wakes():      # ...his Try again, as the card shows his words
        out = c.post(f'/api/reviews/{ids[2]}/decide', headers=OWNER, json={'verb': 'approve', 'final_text': MINE}).json()
    got = w.read()                                   # ...World.read: nothing drawn before is gone, nothing under a card that waits
    assert drawn(got)[:len(before)] == before, f'the chat went backwards: {before} -> {drawn(got)}'
    assert _card(w.s.get_review(ids[2]))['status'] == 'failed', 'the old card keeps that tab\'s mark'
    [new] = [r for r in drawn(got)[len(before):] if r[0] == 'card']
    assert new[1] != ids[2] and w.s.get_review(new[1])['Status'] in ('approved', 'edited'), (new, out)
    assert w.net.posted[-1] == MINE, 'his words are what went, from the new card'
