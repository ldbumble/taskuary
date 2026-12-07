"""NO DEAD ENDS - LOCKED (the owner, 2026-12-06: "all flaws fix like this and then lock"; "by morning i need this assistant a great assistant
that tries to help users and never deadends").

A dead end is something owed with nothing running, nothing said and no button lit. One shape of it, pinned through the real end_turn tool:
his line moves the chat past a card he never answered, the agent answers him and says its job is not met - the turn may not end "Kept." with
nothing in front of him; the call fails with what is owed and the way on. A job the agent says is met, or a card that stands, ends as ever.
No browser, no model. The people and the company are invented.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import pytest

from taskuary import agenttools, proposals
from taskuary.store import MemoryStore


def _task():
    s = MemoryStore()
    tid = s.create_task({'Title': 'Menu tasting', 'Kind': 'general', 'Status': 'in_progress'}, 't')
    mid = s.add_message({'TaskId': tid, 'ExternalId': 'g-1', 'ConversationId': 'AAQk-g', 'Channel': 'email', 'SourceName': 'alex@northwind.example',
                         'Subject': 'Menu tasting', 'FromName': 'Gail Moreno', 'FromEmail': 'gail@northwind.example',
                         'SentAt': '2026-12-06 09:00:00', 'BodyText': 'Could we do Friday at 10?', 'Status': 'routed'})
    return s, tid, mid


def _reply(s, tid, mid, text):
    return s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft', 'Status': 'pending', 'Origin': 'agent', 'Reason': 'needs a reply', 'DraftText': text})


def test_a_turn_never_ends_quietly_with_its_job_unmet_and_its_card_never_answered():
    s, tid, mid = _task()
    s.decide_review(_reply(s, tid, mid, 'Yes, Friday at 10 works.'), 'superseded', None, 'taskuary', note=proposals.SET_ASIDE)
    with pytest.raises(ValueError, match='never answered[^$]*Next: propose'):
        agenttools.call(s, tid, 'end_turn', {'did': 'Told him why Friday.', 'nothing_left': False}, {})


def test_a_job_met_or_a_card_that_stands_ends_as_ever():
    s, tid, mid = _task()
    s.decide_review(_reply(s, tid, mid, 'Yes, Friday at 10 works.'), 'superseded', None, 'taskuary', note=proposals.SET_ASIDE)
    assert agenttools.call(s, tid, 'end_turn', {'did': 'He chose not to reply.', 'nothing_left': True}, {}).removeprefix(agenttools.DONE).startswith('Kept')
    _reply(s, tid, mid, 'Yes, Friday at 10.')
    assert 'never answered' not in agenttools.call(s, tid, 'end_turn', {'did': 'Raised the reply again.', 'nothing_left': False}, {})
