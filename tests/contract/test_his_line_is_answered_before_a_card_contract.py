"""A CALL HELD AT A CARD HIS LINE SET ASIDE IS ANSWERED NOT DONE, WITH HIS LINE AS THE FACT - AND NOTHING ELSE - LOCKED (the owner's ruling,
2026-12-09: "It says duplicate things"; tool answers are one shape - what was done, what was not and why, the way on - with no coaching).

The walks, 2026-12-06/07: he asked "why did you say Friday?" under the waiting reply to Gail. His line set the card aside. The call that waited
at that card is answered in the one shape: not done - the card was never answered, set aside by his line, his words quoted - and the way on.
Which of his lines asks and which only changes the card is the agent's to read; the answer tells it no order to work in, recaps no screen and
promises no wake.
Real code, no browser, no model. The people are invented.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import json
import time

from taskuary import agenttools, chatlog, general, proposals
from taskuary.store import MemoryStore

HIS = 'why did you say Friday?'


def _asked_under_the_card():
    s = MemoryStore()
    tid = s.create_task({'Title': 'Menu tasting', 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 'owner')
    rid = s.add_review({'TaskId': tid, 'Kind': 'draft_reply', 'Status': 'pending', 'Origin': 'agent', 'Reason': 'r', 'DraftText': 'Yes, Friday at 10 works.'})
    s.add_comment(tid, 'owner', general.USER_TYPE, HIS)
    proposals.set_aside_drafts(s, tid, before=time.time() + 1)
    chatlog.logged(s, tid)
    return s, tid, rid


def test_the_call_held_at_the_card_he_set_aside_is_not_done_with_his_line_as_the_fact():
    s, tid, rid = _asked_under_the_card()
    got = json.loads(agenttools.came(s, [rid], f'[10:02] The owner wrote in this chat:\n{HIS}'))
    assert set(got) == {'not_done', 'next', 'review'} and got['review'] == rid, got
    assert f'rv{rid} was never answered' in got['not_done'] and f'set aside by his line: "{HIS}"' in got['not_done'], got
    assert got['not_done'].count(HIS) == 1, 'his line is said once'


def test_the_answer_is_the_same_whatever_the_agent_has_said_since():
    "No reading of the transcript decides what the call is told: the fact is the card's, and his line's."
    s, tid, rid = _asked_under_the_card()
    before = agenttools.came(s, [rid], '')
    chatlog.step(s, tid, 'run1', 'm-1', {'k': 'said', 'text': 'Friday was her own suggestion.'})
    assert agenttools.came(s, [rid], '') == before
