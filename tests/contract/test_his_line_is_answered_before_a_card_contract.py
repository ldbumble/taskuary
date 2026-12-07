"""HIS LINE THAT SET A CARD ASIDE IS ANSWERED IN WORDS, THEN THE CARD COMES - LOCKED (the owner, 2026-12-07, to "where does the answer go when a
card must follow - a note on the card, words then the card, or the answer only?": "b. i told you this 45 times already").

The walks, 2026-12-06/07: he asked "why did you say Friday?" under the waiting reply to Gail. His line set the card aside; HIPAA AI raised the
reply again with no answer, Codex raised a question card instead of answering. Every card holds the turn (rule 3), so a card raised before the
answer leaves his question unanswered on his screen. Which of his lines asks and which only changes the card is the agent's to read (his locked
11-30 rule: what still applies is a new card) - so the code says the FACT: the call held at the card his line set aside is answered that his
line has no answer of the agent's on his screen (agenttools.unanswered_aside, from the transcript), with the way on - his line answered in
words, then what still applies as a new card. Once the agent's words stand there, nothing more is said.
Real code, no browser, no model. The people are invented.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import json
import time

import pytest

from taskuary import agenttools, chatlog, general, proposals
from taskuary.store import MemoryStore


def _asked_under_the_card():
    s = MemoryStore()
    tid = s.create_task({'Title': 'Menu tasting', 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 'owner')
    s.add_review({'TaskId': tid, 'Kind': 'draft_reply', 'Status': 'pending', 'Origin': 'agent', 'Reason': 'r', 'DraftText': 'Yes, Friday at 10 works.'})
    s.add_comment(tid, 'owner', general.USER_TYPE, 'why did you say Friday?')
    proposals.set_aside_drafts(s, tid, before=time.time() + 1)
    chatlog.logged(s, tid)
    return s, tid


def test_the_call_held_at_the_card_he_set_aside_is_told_his_line_waits_for_words():
    s, tid = _asked_under_the_card()
    [r] = s._rows('SELECT * FROM review WHERE TaskId=?', (tid,))
    got = json.loads(agenttools.came(s, [r['ReviewId']], 'He wrote: why did you say Friday?'))
    assert got['ok'] is False and got['next'] == 'answer his line in your words, then raise what still applies as a new card', got
    chatlog.step(s, tid, 'run1', 'm-1', {'k': 'said', 'text': 'Friday was her own suggestion.'})
    assert 'next' not in json.loads(agenttools.came(s, [r['ReviewId']], 'He wrote: why did you say Friday?'))


def test_once_his_line_is_answered_in_words_the_card_may_follow():
    s, tid = _asked_under_the_card()
    assert agenttools.unanswered_aside(s, tid)
    chatlog.step(s, tid, 'run1', 'm-1', {'k': 'said', 'text': 'Friday was her own suggestion - Thursday is out for her.'})
    assert agenttools.unanswered_aside(s, tid) is None


def test_with_no_card_set_aside_a_card_needs_no_words_first():
    s = MemoryStore()
    tid = s.create_task({'Title': 'Menu tasting', 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 'owner')
    s.add_comment(tid, 'owner', general.USER_TYPE, 'tell Gail yes, Friday at 10')
    chatlog.logged(s, tid)
    assert agenttools.unanswered_aside(s, tid) is None
