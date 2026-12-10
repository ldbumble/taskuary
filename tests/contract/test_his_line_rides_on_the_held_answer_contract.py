"""HIS LINE THAT SET A CARD ASIDE IS IN THE ANSWER OF THE CALL HELD AT IT - LOCKED (the owner, 2026-12-07: "this is one of the deadends that can
never ever happen?? agent saying one thing and not doing it").

The live shape: a sign-in step handed to him on a page; he wrote past it - he only wanted a list put in a new table. His line set the card aside
(rule 4), and the call held at the card was answered that it greyed - his words rode only on an event that had not come yet. The agent never
heard what he asked, said again that it waited on his sign-in, and ended with nothing on his screen. The line that set a card aside is a fact
of that answer's `not_done`, read from the transcript - never left to timing - said once, in the one shape every answer has (the owner's
ruling, 2026-12-09): no field of its own, nothing about his screen beside it.
Real code, no browser, no model. The people are invented.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import json
import time

from taskuary import agenttools, chatlog, general, proposals
from taskuary.store import MemoryStore

HIS = 'just want the list of employees in a new table in our user db'


def _handed_then_written_past():
    s = MemoryStore()
    tid = s.create_task({'Title': 'Payroll roster', 'Kind': 'coding', 'Status': 'in_progress', 'OriginBase': 'owner'}, 'owner')
    rid = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Origin': 'agent', 'Reason': 'r',
                        'DraftText': json.dumps({'action': 'page_step', 'step': 'Sign in to the vendor portal'})})
    s.add_comment(tid, 'owner', general.USER_TYPE, HIS)
    proposals.set_aside_drafts(s, tid, before=time.time() + 1)
    chatlog.logged(s, tid)
    return s, rid


def test_the_held_call_hears_his_line_though_no_event_of_it_came():
    s, rid = _handed_then_written_past()
    got = json.loads(agenttools.came(s, [rid], f'[10:02] Card rv{rid}: greyed - the chat moved past it; nothing went.'))
    assert set(got) == {'not_done', 'next', 'review'} and HIS in got['not_done'], got


def test_his_line_is_said_once():
    s, rid = _handed_then_written_past()
    got = json.loads(agenttools.came(s, [rid], f'[10:02] The owner wrote in this chat:\n{HIS}'))
    assert got['not_done'].count(HIS) == 1 and set(got) == {'not_done', 'next', 'review'}, got
