"""NOTHING OWED IS LEFT UNSAID - LOCKED (the owner, 2026-12-06: "all flaws fix like this and then lock").

A mail that came in while the agent worked, after his last line, that nothing answered - no reply, no card raised on it or since - is told
to the agent once, in end_turn's answer, and the agent decides (the owner's written OK, 2026-12-08: "yes on the other locked contract test" -
whether a mail wants an answer is a model's to read, never code's): its end is kept, and a turn that ended its job met over it reads done.
A turn that ended with its job unmet never reads "agent done": the task's one state says it waits on him, with its fact.
Real tools and the real state, no browser, no model. The people and the company are invented.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
from taskuary import agenttools, general, taskstate, workerstate
from taskuary.store import MemoryStore

EARLY = '2026-12-06 09:00:00'


def _task():
    "His line 'tell Gail yes', Gail's mail, an agent at work - all before now - and the reply it raised, sent."
    s = MemoryStore()
    tid = s.create_task({'Title': 'Menu tasting', 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 't')
    m1 = s.add_message({'TaskId': tid, 'ExternalId': 'g-1', 'ConversationId': 'c-g', 'Channel': 'email', 'SourceName': 'alex@northwind.example',
                        'Subject': 'Menu tasting', 'FromName': 'Gail Moreno', 'FromEmail': 'gail@northwind.example', 'SentAt': EARLY,
                        'BodyText': 'Could we do Friday at 10?', 'Status': 'routed'})
    s.add_comment(tid, 'owner', general.USER_TYPE, 'tell Gail yes, Friday at 10 works')
    workerstate.record(s, tid, 'r1', 'working')
    rid = s.add_review({'TaskId': tid, 'MessageId': m1, 'Kind': 'draft_reply', 'Status': 'pending', 'Origin': 'agent', 'Reason': 'r', 'DraftText': 'Yes, Friday at 10.'})
    for t in ('comment', 'worker_event', 'review', 'message'): s._exec(f'UPDATE {t} SET CreatedAt=? WHERE TaskId=?', (EARLY, tid))
    return s, tid, m1, rid


def _she_writes_again(s, tid):
    return s.add_message({'TaskId': tid, 'ExternalId': 'g-2', 'ConversationId': 'c-g', 'Channel': 'email', 'SourceName': 'alex@northwind.example',
                          'Subject': 'Re: Menu tasting', 'FromName': 'Gail Moreno', 'FromEmail': 'gail@northwind.example', 'SentAt': '2026-12-06 09:05:00',
                          'BodyText': 'Sorry - could we move it to 11?', 'Status': 'routed'})


def test_a_mail_that_came_in_under_the_card_is_told_and_the_agent_decides():
    s, tid, m1, rid = _task()
    m2 = _she_writes_again(s, tid)
    s.decide_review(rid, 'approved', 'Yes, Friday at 10.', 'owner'); s.set_message_status(m1, 'sent')
    said = agenttools.call(s, tid, 'end_turn', {'did': 'Sent the reply.', 'nothing_left': True}, {}).removeprefix(agenttools.DONE)
    assert said.startswith('Kept') and said.count(f"Gail Moreno's mail m{m2}") == 1 and 'nothing went to it' in said
    # ...and its end, its job met, is the task's: nothing owed on him
    general.file_summary(s, tid, *reversed(general.read_summary(s, tid, general.with_marks(tid, 'Sent the reply to Gail.'))))
    assert taskstate.standing(s, tid)['waits_on'] != 'you'


def test_a_mail_answered_by_a_card_raised_after_it_is_not_owed():
    s, tid, m1, rid = _task()
    m2 = _she_writes_again(s, tid)
    s.decide_review(rid, 'approved', 'Yes, Friday at 10.', 'owner'); s.set_message_status(m1, 'sent')
    s.add_review({'TaskId': tid, 'MessageId': m2, 'Kind': 'draft_reply', 'Status': 'approved', 'Origin': 'agent', 'Reason': 'r', 'DraftText': '11 works too.'})
    assert agenttools.call(s, tid, 'end_turn', {'did': 'Answered both.', 'nothing_left': True}, {}).removeprefix(agenttools.DONE).startswith('Kept')


def test_a_turn_that_ends_its_job_unmet_never_reads_done():
    s, tid, m1, rid = _task()
    s.decide_review(rid, 'approved', 'Yes, Friday at 10.', 'owner'); s.set_message_status(m1, 'sent')
    agenttools.call(s, tid, 'end_turn', {'did': 'Wrote the post.', 'nothing_left': False, 'on_you': ['put the post up on the bakery page']}, {})
    general.file_summary(s, tid, *reversed(general.read_summary(s, tid, general.with_marks(tid, 'Here is the post.'))))      # ...filed as every road files a turn
    st = taskstate.standing(s, tid)
    assert st['waits_on'] == 'you' and st['what'] == ['put the post up on the bakery page']
    assert taskstate.TaskState(s, tid=tid).key != 'agentdone'
