"""NOTHING OF THE AGENT'S IS DRAWN AFTER A CARD THAT WAITS (locked rules 3 and 10; walk 5, Codex: its closing words stood under the four-network
card while its tabs waited). On a road whose calls do not block, what it writes while a card waits is kept, and drawn in its order - under the
card - once the card is settled. Through the real routes (the locked chat's World), invented people."""
import json
from unittest import mock
import pytest
from tests.contract.test_cards_stay_contract import OWNER, World, c, drawn, rows
from taskuary import cardqueue, chatlog, general, taskstate, terminal as term

WORDS = 'Published the Mastodon post; the rest are on the card.'


@pytest.fixture
def w(tmp_path):
    world = World(tmp_path / 'taskuary.db')
    with mock.patch.dict(term.SESSIONS, {}, clear=True): yield world
    world.close()


def said(w) -> str:
    "The agent's words the chat draws: each turn's words as they streamed, and what its answer said beyond them (its `tail`)."
    cardqueue._SEEN.clear()
    got = c.get(f'/api/tasks/{w.tid}/conversation', headers=OWNER).json()['items']
    return '\n'.join(s.get('text') or '' for x in got if x['kind'] == 'turn' for s in [*(x.get('steps') or []), {'text': x.get('tail')}] if s.get('k', 'said') == 'said')


@pytest.mark.parametrize('queued', [False, True])
def test_words_written_while_a_card_waits_are_kept_and_drawn_under_it_once_it_is_settled(w, queued):
    w.read()
    chatlog.put(w.s, w.tid, 'turn', 't:9', {'started': 2e9}, state='working')
    chatlog.step(w.s, w.tid, 'run1', 'm-1', {'k': 'said', 'text': 'Setting the posts up.'})
    a = w.post(); w.read()                     # ...drawn waiting on his screen
    if queued:                          # ...his first card waits, the agent's next is kept behind it and drawn at the foot once it is settled
        b = w.one_call([{'network': n, 'text': f'The ledger portal is live ({n}).'} for n in ('linkedin', 'x')]); w.read(); w.press(a); w.read()
        a = b[0]
    pushed = []
    n = chatlog.step(w.s, w.tid, 'run1', 'm-2', {'k': 'said', 'text': WORDS})
    pushed.append(chatlog.pushed(w.s, w.tid, n))
    w.s.add_comment(w.tid, 'assistant', general.ASSISTANT_TYPE, WORDS); chatlog.update(w.s, w.tid, 't:9', state='done', text=WORDS)
    assert pushed == [{}], 'not pushed to the open chat under the card'
    assert WORDS not in said(w), 'kept while the card waits'
    assert WORDS not in said(w), 'a reload keeps it kept'
    st = taskstate.status_of(w.s, w.tid); assert st['on_you'] and not st['working'], f'one status reads waiting on you meanwhile: {st}'
    while w.waiting(): w.press(w.waiting()[0], 'reject')
    got = said(w)
    assert got.count(WORDS) >= 1, 'drawn once the card is settled'
