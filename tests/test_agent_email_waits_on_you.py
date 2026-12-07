"""AN EMAIL THE AGENT SET UP WAITS ON YOU (the product audit, 2026-11-08). A chat task whose agent drafted an email to Paula read "agent done"
in its header and went under Reports, while its session said it waited on you: every "is anything waiting" asked store.pending_review,
which leaves a task's emails (slots.py) out because they are never its reply. store.waiting_on_owner counts them, and the rail, the
task's state and its stage all read it. Invented people."""
import json

from taskuary import funnel, general, stages, taskstate
from taskuary.store import MemoryStore


def chat_with_email():
    s = MemoryStore()
    tid = s.create_task({'Title': 'Q4 budget review room', 'Kind': 'general', 'Status': 'in_progress'}, 'owner')
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'The email to Paula Vance is ready for your Send.')
    rid = s.add_review({'TaskId': tid, 'Kind': 'slot', 'Status': 'pending', 'DraftText': 'Hi Paula - 3pm.',
                        'Deliver': json.dumps({'channel': 'email', 'to': ['paula@northwind.example'], 'cc': []})})
    return s, tid, rid


def test_an_unsent_agent_email_is_what_waits_on_you_everywhere():
    s, tid, rid = chat_with_email()
    assert s.pending_review(tid) is None and s.waiting_on_owner(tid)['ReviewId'] == rid
    live = {'alive': True, 'waiting': True, 'state': 'parked'}
    assert taskstate.state(s, s.get_task(tid), session=live) == 'approve'
    assert taskstate.state(s, s.get_task(tid)) == 'approve', 'idled out or restarted: it reads as it did live'
    assert stages.state_of(s, s.get_task(tid)) == 'approve'
    assert not taskstate.chat_moved_on(s, tid)
    row = funnel.from_agents(s, live_state=[{'taskId': tid, 'agent': 'assistant', 'sid': 'g1', 'mode': 'assistant', 'waiting': True,
                                             'state': 'parked', 'line': 'the agent is ready for you', 'tail': []}])[0]
    assert row['kind'] == 'agent' and row.get('lane') != 'report'


def test_once_the_email_is_sent_the_chat_agent_is_done_for_now():
    s, tid, rid = chat_with_email()
    s._exec("UPDATE review SET Status='approved', DeliveryState='sent' WHERE ReviewId=?", (rid,))
    assert s.waiting_on_owner(tid) is None
    assert taskstate.state(s, s.get_task(tid), session={'alive': True, 'waiting': True, 'state': 'parked'}) == 'agentdone'
    # ...and its row stays under Tasks, where the open task was - it went to the Reports pile with the send (the agent walk, 2026-11-09)
    from taskuary import lanes
    row = funnel.from_agents(s, live_state=[{'taskId': tid, 'agent': 'assistant', 'sid': 'g1', 'mode': 'assistant', 'waiting': True,
                                             'state': 'parked', 'line': '', 'tail': []}])[0]
    assert (row['kind'], row.get('chat_done'), lanes.lane_section(row['lane'])) == ('wrapup', True, 'task')


def test_a_finished_run_with_a_post_waiting_is_that_press_not_agent_done():
    # the owner's render check, 2026-11-08: a LinkedIn post waiting for Post read "agent done" and "the agent finished - read what it found"
    from taskuary import workerstate as ws
    s = MemoryStore(); tid = s.create_task({'Title': 'LinkedIn post: expense tool rollout', 'Kind': 'general', 'Status': 'open'}, 'owner')
    ws.record(s, tid, 'g1', 'finished', text='The post is ready for your Post.', source='api')
    s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Reason': 'the agent proposes to post on LinkedIn',
                  'DraftText': json.dumps({'action': 'run_tool', 'type': 'linkedin_post', 'text': 'Northwind rolled out Spendly.'})})
    s.add_review({'TaskId': tid, 'Kind': 'draft_reply', 'Status': 'superseded', 'DraftText': 'old'})        # the newest row is not the waiting one
    assert taskstate.state(s, s.get_task(tid)) == 'approve'


def test_the_tasks_status_and_its_words_are_said_once_by_the_server():
    # the roads audit, 2026-11-19 (#9): the pill put a chat's words, a reply owed and a failed start over the state key in the page, while the
    # phone and the list said the key's own words - one function says the status and its words, and the page's detail carries it
    from fastapi.testclient import TestClient
    from unittest import mock
    from taskuary import lanes, server
    s, tid, rid = chat_with_email()
    s._exec("UPDATE review SET Status='approved', DeliveryState='sent' WHERE ReviewId=?", (rid,))
    with mock.patch.object(server, 'store', s):
        got = TestClient(server.app).get(f'/api/tasks/{tid}').json()
    assert got['state'] == taskstate.state(s, s.get_task(tid)) == 'agentdone'
    assert got['State'] == taskstate.status_of(s, tid) and (got['State']['key'], got['State']['word']) == ('chat_done', lanes.word('chat_done'))
    # ...a reply owed that nothing has written is said so, never "ready to send"
    r = MemoryStore(); t = r.create_task({'Title': 'Visitor parking', 'Kind': 'reply', 'Status': 'open'}, 'o')
    r.add_review({'TaskId': t, 'Kind': 'draft', 'Status': 'pending', 'DraftText': ''})
    assert taskstate.state(r, r.get_task(t)) == 'approve' and taskstate.status(r, r.get_task(t))['word'] == lanes.word('owed')
    # ...and a start that failed says it could not start, never "waiting to start"
    assert taskstate.status(r, r.get_task(t), key='queued', queued={'State': 'failed'})['key'] == 'start_failed'


def test_a_turn_that_only_listed_a_step_for_him_reads_the_same_on_the_rail_as_in_the_header():
    """The walk, 2026-11-21: a chat turn ended with a step for the owner in its summary's on_you; the header and the rail's row read it two
    ways. Its job unmet, it waits on him with that step (tests/contract/test_nothing_owed_left_unsaid_contract.py) - read the same on both,
    never "agent done". Invented people."""
    s = MemoryStore()
    tid = s.create_task({'Title': 'Lease summary', 'Kind': 'general', 'Status': 'in_progress'}, 'owner')
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'The lease lets either side break it after a year.')
    s.add_comment(tid, 'assistant', general.SUMMARY_TYPE, json.dumps({'did': 'Summarised the lease', 'on_you': ['Confirm which party holds the break'], 'nothing_left': False}))
    live = {'taskId': tid, 'agent': 'assistant', 'sid': 'g1', 'mode': 'assistant', 'waiting': True, 'state': 'parked', 'line': '', 'tail': []}
    assert taskstate.state(s, s.get_task(tid), session={**live, 'alive': True}) == 'blocked'
    row = funnel.from_agents(s, live_state=[live])[0]
    assert row['lane'] == 'blocked' and not row.get('chat_done'), row
