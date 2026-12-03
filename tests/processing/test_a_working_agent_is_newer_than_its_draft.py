"""The latest action is the status: an agent still working is newer than the reply it drafted.

A coding agent wrote its reply a minute into the session (wrapup.agent_reply takes the held draft back out as
pending) and then worked on for forty more - edits, a build. The rail said "reply ready" the whole
time, offering to send words the work was still moving under (the owner, 2026-09-24: "it says reply
ready but agent is still working? ... meaning the latest action is the status").

A draft outranked a live session only because a WORKING agent had no card of its own: a parked or
asking agent (funnel.from_agents) already wins. Now working wins too, and the reply is back the
moment the agent parks or its session ends.
"""
from datetime import datetime
from unittest import mock

import pytest

from taskuary import funnel
from taskuary.store import SQLiteStore

STAMP = datetime.now().replace(microsecond=0).isoformat(sep=' ')


def drafted(store):
    tid = store.create_task({'Title': 'Budget tab missing', 'Kind': 'coding', 'Status': 'in_progress',
                             'Assignee': 'agent:coding'}, 'triage')
    mid = store.add_message({'TaskId': tid, 'ExternalId': 'x:budget', 'ConversationId': 'c:budget',
                             'Channel': 'email', 'Subject': 'Budget tab missing', 'FromName': 'Erin Blake',
                             'FromEmail': 'erin@northwind.example', 'SentAt': STAMP,
                             'BodyText': 'I still cannot see the budget tab.', 'Status': 'routed'})
    store.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft_reply', 'Status': 'pending',
                      'DraftText': 'Your access is fixed.', 'Reason': 'coding wrote this reply in its session - approve to send'})
    store.reconcile_processing_membership(fixed_now=STAMP)
    store.activate_processing_reads(fixed_now=STAMP, live_state=[])
    return tid


def session(tid, *, waiting):
    return [{'taskId': tid, 'sid': 's-budget', 'agent': 'coding', 'label': 'coding', 'alive': True,
             'started': STAMP, 'waiting': waiting, 'idle': 0, 'tail': ['npm run build']}]


def lane(store, tid, live):
    funnel.invalidate(); funnel.forget_states()
    with mock.patch('taskuary.terminal.live_sessions', return_value=live):
        items = funnel.build(store, live_state=live, keep_surfaced=True)['items']
    return next(i['lane'] for i in items if i.get('tid') == tid)


@pytest.fixture
def store(tmp_path):
    s = SQLiteStore(str(tmp_path / 'draft.db'))
    s.set_setting('funnel_hours', '72', 'fixture')
    yield s
    s.close()


def test_a_draft_waiting_for_his_press_is_the_status_while_the_agent_works_on(store):
    # ...REVISED by the owner's task 1536 (2026-12-02: "agent working" over a card that waited for his press, steps running beside it): a card
    # waiting on him outranks the agent's other steps (taskstate.working - nothing is working while a card waits on him; test_one_status)
    tid = drafted(store)
    assert lane(store, tid, session(tid, waiting=False)) == 'approve'


def test_the_reply_is_ready_again_once_the_session_ends(store):
    tid = drafted(store)
    assert lane(store, tid, []) == 'approve'


def test_a_parked_agent_still_speaks_for_the_task(store):
    # unchanged: an agent waiting at its prompt already outranked the draft
    tid = drafted(store)
    assert lane(store, tid, session(tid, waiting=True)) == 'blocked'


def test_the_agent_card_still_knows_a_reply_waits_behind_it(store):
    # closing from the agent's card dismisses that reply, so the card must carry it to say
    # "Close without sending" (the owner, 2026-09-24)
    tid = drafted(store)
    for live in (session(tid, waiting=False), session(tid, waiting=True)):
        funnel.invalidate(); funnel.forget_states()
        with mock.patch('taskuary.terminal.live_sessions', return_value=live):
            items = funnel.build(store, live_state=live, keep_surfaced=True)['items']
        # ...the task's row: the reply itself where it leads (his press is the move), else the agent's card carrying it
        row = next(i for i in items if i.get('tid') == tid)
        assert row['kind'] == 'review' and row['lane'] == 'approve' or row['kind'] == 'agent' and row.get('reply_pending'), row
