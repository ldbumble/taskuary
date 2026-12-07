"""A TURN THAT ENDS OVER WHAT IT OWES IS WOKEN ONCE WITH IT - LOCKED (the owner, 2026-12-07: "this is for one thing, but all flaws fix like
this and then lock"; locked rule 3: what wakes the agent is its job, never the card - an unmet job wakes it once).

Walk 2, 2026-12-07: his line "why did you say Friday?" set the reply card aside. The agent answered him, its end_turn failed with the fact
that the reply was never answered and the way on, and it stopped: the reply never went and nothing moved. Now a turn's end (turnend.file, the
one road every CLI and the API loop share) with nothing waiting on him and something owed wakes its agent once, the facts as what came. The
same facts owed again at the next end wake nobody: the task reads waiting on him, with the fact. Real code, no browser, no model. Invented people.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import time
from unittest import mock

from taskuary import events, general, proposals, taskstate, turnend, workerstate
from taskuary.store import MemoryStore


def test_a_turn_ended_over_a_reply_set_aside_wakes_its_agent_once_then_waits_on_him():
    s = MemoryStore()
    tid = s.create_task({'Title': 'Menu tasting', 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 't')
    s.add_message({'TaskId': tid, 'ExternalId': 'g-1', 'ConversationId': 'c-g', 'Channel': 'email', 'SourceName': 'alex@northwind.example', 'Subject': 'Menu tasting',
                   'FromName': 'Gail Moreno', 'FromEmail': 'gail@northwind.example', 'SentAt': '2026-12-06 09:00:00', 'BodyText': 'Friday at 10?', 'Status': 'routed'})
    workerstate.record(s, tid, 'api-1', 'working')                                           # ...its agent at work on it
    rid = s.add_review({'TaskId': tid, 'Kind': 'draft_reply', 'Status': 'pending', 'Origin': 'agent', 'Reason': 'r', 'DraftText': 'Yes, Friday at 10 works.'})
    s.add_comment(tid, 'owner', general.USER_TYPE, 'why did you say Friday?')
    assert rid in proposals.set_aside_drafts(s, tid, before=time.time() + 1), 'his line set the reply aside'
    woken = []
    with mock.patch.object(general, 'to_agent', lambda st, t, said='', actor='owner', heard=None, **k: woken.append(events.render(events.pending(st, t), fresh=True)) or 'woke'):
        first = turnend.file(s, tid, 'api-1', 'api', 'Friday was her own suggestion. The approval card closed when you wrote back, and no reply was sent.', answer=True)
        assert len(woken) == 1 and f'rv{rid}' in woken[0] and 'never answered' in woken[0], woken
        assert first['end'] == 'working', 'woken, its turn goes on'
        again = turnend.file(s, tid, 'api-1', 'api', 'The reply was set aside when you wrote back.', answer=True)
    assert len(woken) == 1, 'the same facts owed again wake nobody'
    assert again['end'] == 'done'
    st = taskstate.standing(s, tid)
    assert st['waits_on'] == 'you' and any('never answered' in w for w in st['what']), st
