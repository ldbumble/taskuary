"""ONE CHAT, ONE READER, APPEND ONLY (the owner, 2026-12-09: "we made this one chat, append only, how can it not be? Do this and lock this
forever please" - his written OK to lock it, the same day).

The task's chat was drawn from two reads that each redrew: its transcript (/api/tasks/<id>/conversation) and the agent's state beside it
(/api/tasks/<id>/assistant), each with its own poll and its own listener - one press woke both, ~10 reads in 5 s, headers drawn then gone.
Pinned here through the real routes: the chat is ONE answer of ONE route - the transcript's rows and everything the chat stands on (the agent's
state, its pick, the card it holds, its session) - under ONE name (`rev`); read twice with nothing new it is the same name, and a poll naming it
gets that name alone; a press appends rows and never removes or reorders one drawn before it. No browser, no model; invented people (Alex
Doyle, Erin Blake, northwind.example)."""
from unittest import mock

import pytest

from taskuary import cardqueue, general, terminal as term
from tests.contract.test_cards_stay_contract import OWNER, World, c

# ...what the chat stands on beside its rows: who works it and on what, what it asks him, what waits on the page, its files, its session
STANDS_ON = ('providers', 'defaultPick', 'asking', 'browserActs', 'needsOwner', 'outputs', 'session', 'waiting')


def read(w, rev: str = '', working: bool = False) -> dict:
    "The chat as the page reads it: one GET of the one route."
    cardqueue._SEEN.clear()
    with mock.patch.object(general, 'working', return_value=working):
        return c.get(f'/api/tasks/{w.tid}/conversation', headers=OWNER, params={'rev': rev} if rev else {}).json()


def ids(got) -> list:
    "Every row drawn, top to bottom: each item, each card in its turn, each step of a turn."
    return [i for x in got['items'] for i in [x['id'], *(f"r:{k['review']}" for k in x.get('cards') or []), *(s['id'] for s in x.get('steps') or [])]]


@pytest.fixture
def w(tmp_path):
    world = World(tmp_path / 'taskuary.db')
    with mock.patch.dict(term.SESSIONS, {}, clear=True): yield world
    world.close()


def test_the_rows_and_what_the_chat_stands_on_are_one_answer_of_one_route(w):
    w.types('Post that the ledger portal is live, then tell Erin.', 'l-1')
    got = read(w, working=True)
    assert got['items'], f'the transcript is in the answer: {got}'
    chat = got.get('chat')
    assert isinstance(chat, dict) and not [k for k in STANDS_ON if k not in chat], \
        f'what the chat stands on rides in the same answer - missing {[k for k in STANDS_ON if k not in (chat or {})]}'
    assert got['rev'] and chat.get('rev'), 'one name for the answer'


def test_two_reads_with_nothing_new_are_one_name_and_a_poll_naming_it_gets_the_name_alone(w):
    w.types('Post that the ledger portal is live, then tell Erin.', 'l-1')
    a, b = read(w, working=True), read(w, working=True)
    assert a['rev'] == b['rev'], 'nothing new: the same name'
    assert read(w, a['rev'], working=True) == {'rev': a['rev'], 'same': True}, 'a poll naming what it holds is answered with the name alone'
    # ...and the name is the whole answer's: what the chat stands on moving - a card raised, waiting on his press - is a new name at once
    rid = w.post()
    moved = read(w, a['rev'], working=True)
    assert not moved.get('same') and moved['rev'] != a['rev'], 'a card raised is a new name'
    whole = read(w, working=True)
    assert any(k['ReviewId'] == rid for k in whole['chat']['cards']), 'the card it holds is in the one answer'


def test_a_press_appends_rows_and_never_removes_or_reorders_one_drawn_before(w):
    w.types('Post that the ledger portal is live, then tell Erin.', 'l-1')
    rid = w.post()
    before = read(w, working=True)
    assert f'r:{rid}' in ids(before), 'the card is drawn'
    assert w.press(rid).get('ok') is not False
    w.says('Posted, and Erin is next.')
    after = read(w)
    was, now = ids(before), ids(after)
    assert [i for i in now if i in was] == was, f'a row drawn before the press was removed or moved:\nbefore {was}\nafter  {now}'
    assert len(now) > len(was), f'the press and what came of it were appended: {now}'
    assert after['rev'] != before['rev'] and after['chat'] != before['chat'], 'the press moved what the chat stands on, in the same answer'
