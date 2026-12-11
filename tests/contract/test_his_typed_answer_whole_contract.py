"""HIS TYPED ANSWER REACHES THE AGENT WHOLE - LOCKED (the owner, 2026-12-06: "all flaws fix like this and then lock"; locked rules 4 and 11).

His line typed under a questions card is his answer, and the agent is told his line as he wrote it - never cut at a comma by the split that
marks each question's row on the card. The HIPAA walk, 2026-12-06: "1. No need to post it - just write it here, I will put it up myself"
reached the agent as "No need to post it - just write it here". The owner, 2026-12-11: a question ends the turn like the plain CLI; his
answer starts the next one in his words - his line itself, never wrapped in the card's bookkeeping. Real tools, no browser, no model.
Invented people.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
from unittest import mock

from taskuary import agenttools, events, general, presswait, proposals
from taskuary.store import MemoryStore
from tests.waiting import until

LINE = '1. No need to post it - just write it here, I will put it up myself 2. Plain, no emoji'


def test_his_line_under_a_question_reaches_the_agents_next_turn_whole_and_alone():
    s = MemoryStore()
    tid = s.create_task({'Title': "Today's post for the bakery", 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 't')
    said = agenttools.call(s, tid, 'ask_owner', {'questions': [{'question': 'Post it to the page, or write it here?', 'choices': ['Post it', 'Write it here']},
                                                               {'question': 'Which tone?', 'choices': ['Plain', 'Playful']}]}, {})
    [r] = proposals.asks_waiting(s, tid)
    assert 'his next message' in said and not presswait.holding(r['ReviewId']), 'the question ended the call: nothing waits at it'
    events.commit(s, tid, events.take(s, tid)[1])                     # ...the turn that asked heard its own raise
    with mock.patch.object(general, '_start_behind', lambda *a, **k: general.take_kept(s, tid)):
        general.take_line(s, tid, LINE, wait=False)
    told = until(lambda: events.take(s, tid)[0], 3)                    # ...what the next turn is told
    assert LINE in told and 'Card rv' not in told and 'answered' not in told.casefold(), told
    assert s.get_review(r['ReviewId'])['Status'] == 'approved', 'the card is marked answered by his line'
