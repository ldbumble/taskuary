"""A TURN'S END SAYS WHAT HE SEES, FROM THE TRANSCRIPT - LOCKED (the owner, 2026-12-07: "this is for one thing, but all flaws fix like this and
then lock").

Walk 2, 2026-12-07: the agent ended "It's in my message above" with answer_is_result true, over nothing above - and was answered "Kept.".
end_turn's answer now says what this turn put on his screen since his line, read from the transcript rows (agenttools.on_screen): its words by
their first line, a view, files, a card - or nothing. A result claimed with nothing drawn is no result: the call fails with that fact and the
way on. And what is owed is read once (agenttools.owed): the same reading says what is left open and decides whether the end is refused.
Real code, no browser, no model. The people are invented.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import time

import pytest

from taskuary import agenttools, chatlog, general, proposals
from taskuary.store import MemoryStore


def _task():
    s = MemoryStore()
    tid = s.create_task({'Title': 'Menu tasting', 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 'owner')
    s.add_comment(tid, 'owner', general.USER_TYPE, 'why did you say Friday?')
    chatlog.logged(s, tid)
    return s, tid


def test_a_result_claimed_over_nothing_drawn_is_refused_with_that_fact():
    s, tid = _task()
    with pytest.raises(ValueError) as e:
        agenttools.call(s, tid, 'end_turn', {'did': 'Answered him.', 'nothing_left': True, 'answer_is_result': True}, {})
    said = str(e.value)
    assert 'Nothing of this turn is on his screen' in said and agenttools.NEXT_STEP in said, said


def test_its_words_drawn_are_named_by_their_first_line():
    s, tid = _task()
    chatlog.step(s, tid, 'run1', 'm-1', {'k': 'said', 'text': 'Friday was her own suggestion.\nShe asked for 10.'})
    said = agenttools.call(s, tid, 'end_turn', {'did': 'Answered him.', 'nothing_left': True, 'answer_is_result': True}, {})
    assert said.removeprefix(agenttools.DONE).startswith('Kept') and '"Friday was her own suggestion."' in said, said


def test_what_is_owed_is_read_once_for_what_it_says_and_whether_it_ends():
    s, tid = _task()
    s.add_message({'TaskId': tid, 'ExternalId': 'g-1', 'ConversationId': 'c-g', 'Channel': 'email', 'SourceName': 'alex@northwind.example', 'Subject': 'Menu tasting',
                   'FromName': 'Gail Moreno', 'FromEmail': 'gail@northwind.example', 'SentAt': '2026-12-06 09:00:00', 'BodyText': 'Friday at 10?', 'Status': 'routed'})
    rid = s.add_review({'TaskId': tid, 'Kind': 'draft_reply', 'Status': 'pending', 'Origin': 'agent', 'Reason': 'r', 'DraftText': 'Yes, Friday at 10 works.'})
    proposals.set_aside_drafts(s, tid, before=time.time() + 1)
    chatlog.step(s, tid, 'run1', 'm-1', {'k': 'said', 'text': 'Friday was her own suggestion.'})
    owes = agenttools.owed(s, tid, met=False)
    with pytest.raises(ValueError) as e:
        agenttools.call(s, tid, 'end_turn', {'did': 'Told him why.', 'nothing_left': False}, {})
    said = str(e.value)
    assert owes and all(said.count(o['fact']) == 1 for o in owes), said
