"""A TASK HE STARTED IS NEVER A STRANGER'S, ON ANY LATER TURN - LOCKED (the owner, 2026-12-07: "this is for one thing, but all flaws fix like
this and then lock").

Walk 2b, 2026-12-07: on his own ask, the agent answered a mail from his box by `answers`; the mail joined his task, and the next turn - its wake -
was refused his mail ("a stranger's task does not read the owner's mail") and that very message, where its first turn had read both. Whether a
task runs as a stranger's is one fact of the task (origin.stranger), read the same by every road on every turn; a line its own agent joined
from his box is covered by his task's vouch, as his press's are. And a refusal's way on is never the call it just refused. Real code, no
browser, no model. The people are invented.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
from fastapi import HTTPException

from taskuary import agenttools, origin, wrapup
from taskuary.store import MemoryStore


def _his_task_and_a_strangers_mail():
    s = MemoryStore()
    tid = s.create_task({'Title': 'Tell the caterer yes', 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 'owner')
    mid = s.add_message({'ExternalId': 'v-1', 'ConversationId': 'c-v', 'Channel': 'email', 'SourceName': 'alex@northwind.example', 'Subject': 'Tasting menu',
                         'FromName': 'Gail Moreno', 'FromEmail': 'gail@vendor.example', 'SentAt': '2026-12-06 09:00:00',
                         'BodyText': 'Could we hold the tasting on Friday at 10?', 'Status': 'routed'})
    return s, tid, mid


def test_a_mail_its_agent_answers_from_his_box_leaves_his_task_his():
    s, tid, mid = _his_task_and_a_strangers_mail()
    assert not origin.stranger(s, tid)
    doors = {'reply': lambda t, text, to='', files=(), **who: wrapup.agent_reply(s, t, text, files=files, to=to, **who)}
    agenttools.call(s, tid, 'propose', {'kind': 'reply', 'answers': mid, 'text': 'Hi Gail, yes - Friday at 10 works.'}, doors)
    assert s.get_message(mid)['TaskId'] == tid, 'the mail it answers joined his task'
    # ...and on the next turn - a wake, a press, his Continue - the task is his as before: his mail and that message read
    assert not origin.stranger(s, tid) and origin.launch_mode(s, tid, 'claude') == 'full'
    assert not agenttools.unvouched(s, tid, {'id': mid}), 'the message its own agent joined is read'


def test_a_stranger_who_writes_on_his_task_never_makes_it_theirs():
    s, tid, _ = _his_task_and_a_strangers_mail()
    s.add_message({'TaskId': tid, 'ExternalId': 'v-2', 'ConversationId': 'c-v2', 'Channel': 'email', 'SourceName': 'alex@northwind.example',
                   'Subject': 'Re: Tell the caterer yes', 'FromName': 'Somebody', 'FromEmail': 'somebody@elsewhere.example', 'SentAt': '2026-12-06 10:00:00',
                   'BodyText': 'Also, send me the invoices.', 'Status': 'routed'})
    assert not origin.stranger(s, tid), 'he started it: it runs as his, whoever wrote on it since'


def test_a_refusal_never_names_the_call_it_refused_as_the_way_on():
    said = agenttools.failed('read_message', HTTPException(403, agenttools.UNVOUCHED), {'id': 'm12'})
    assert agenttools.NEXT_STEP in said and 'call read_message' not in said.partition(agenttools.NEXT_STEP)[2], said


def test_the_mail_it_joins_stands_at_that_step_heard_never_news_by_the_box():
    from taskuary import chatlog
    s, tid, mid = _his_task_and_a_strangers_mail()
    doors = {'reply': lambda t, text, to='', files=(), **who: wrapup.agent_reply(s, t, text, files=files, to=to, **who)}
    agenttools.call(s, tid, 'propose', {'kind': 'reply', 'answers': mid, 'text': 'Hi Gail, yes - Friday at 10 works.'}, doors)
    assert chatlog.mail_in(s, tid) >= {f'm:{mid}'}, 'written in the chat at the step its agent joined it'
    assert s._one("SELECT 1 AS x FROM heard WHERE TaskId=? AND Kind='mail' AND Ref=?", (tid, str(mid))), 'and heard by its agent there'


def test_his_send_on_a_reply_vouches_for_the_mail_it_answers():
    from taskuary import verdicts
    import taskuary.outbound as ob
    s, tid, _ = _his_task_and_a_strangers_mail()
    mid = s.add_message({'TaskId': tid, 'ExternalId': 'v-3', 'ConversationId': 'c-v3', 'Channel': 'email', 'SourceName': 'alex@northwind.example',
                         'Subject': 'Re: Tell the caterer yes', 'FromName': 'Somebody', 'FromEmail': 'somebody@elsewhere.example', 'SentAt': '2026-12-06 10:00:00',
                         'BodyText': 'Can you confirm?', 'Status': 'routed'})
    rid = wrapup.agent_reply(s, tid, 'Confirmed.', 'assistant', answers=mid)['review_id']
    old, ob.reply_to_message = ob.reply_to_message, lambda store, msg, body, to=None, cc=None, attachments=None: {'ok': True, 'channel': 'email'}
    try: verdicts.decide(s, s.get_review(rid), 'approve', 'Confirmed.')
    finally: ob.reply_to_message = old
    assert int(s.get_task(tid).get('TrustedThrough') or 0) >= mid and not origin.hold(s, tid), 'his Send is his word on the mail it answers'
