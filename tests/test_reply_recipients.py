"""The agent decides who a reply goes to (the owner, 2026-11-06: "the agent decides who needs to know what you are responding. if it's
sensitive only to that person and it tells the user that. it can also respond not to the last email on the thread if it thinks that's
next steps"). Its draft carries the envelope it chose - the sender alone, or who else is copied - and the mail it replies to, an earlier one
included; the card says why, and the prompt tells it to say so in its next steps. Invented people throughout.
"""
import json
from taskuary import general, selfclose, server, wrapup, agenttools
from taskuary.store import MemoryStore

RAY, GAIL, ERIN, PAULA = 'ray@northwind.example', 'gail@northwind.example', 'erin@northwind.example', 'paula@vendor.example'


def thread():
    "Ray asks about his own pay with Gail and Erin copied; Gail answers something else; Erin says thanks - three mails, one conversation."
    s = MemoryStore(); tid = s.create_task({'Title': 'Ray asks about his pay correction', 'Kind': 'reply', 'Status': 'open', 'Source': 'email'}, 'router')
    rows = [(RAY, 'Ray Colton', 'My last check was short - can you look at my pay?', {'to': ['alex@northwind.example'], 'cc': [GAIL, ERIN]}),
            (GAIL, 'Gail Moreno', 'Also, is the team lunch still Friday?', {'to': ['alex@northwind.example', RAY], 'cc': [ERIN]}),
            (ERIN, 'Erin Blake', 'Thanks all!', {'to': ['alex@northwind.example'], 'cc': [RAY, GAIL]})]
    ids = [s.add_message({'TaskId': tid, 'ExternalId': f'e{i}', 'ConversationId': 'conv-1', 'Channel': 'email', 'SourceName': 'alex@northwind.example',
                          'Subject': 'Pay', 'FromName': n, 'FromEmail': a, 'SentAt': f'2026-11-06 09:0{i}:00', 'BodyText': b, 'Status': 'routed',
                          'RecipientsJson': json.dumps(r)}) for i, (a, n, b, r) in enumerate(rows)]
    return s, tid, ids


def test_group_reply_requires_a_choice_before_creating_or_changing_a_card():
    s, tid, ids = thread()
    assert server.AgentReplyBody(task_id=tid).only is None
    for args in ({}, {'answers': ids[0], 'cc': [PAULA]}):
        out = wrapup.agent_reply(s, tid, 'Thanks.', 'assistant', **args)
        assert not out['ok'] and 'only=true' in out['why'] and 'only=false' in out['why']
    assert not s._rows('SELECT 1 FROM review WHERE TaskId=?', (tid,))
    rid = wrapup.agent_reply(s, tid, 'Private.', 'assistant', only=True)['review_id']
    assert not wrapup.agent_reply(s, tid, 'Revised.', 'assistant')['ok']
    assert s.review_envelope(rid)['cc'] == [] and s.get_review(rid)['DraftText'] == 'Private.'
    changed = wrapup.agent_reply(s, tid, 'Shared.', 'assistant', only=False)
    assert set(changed['recipients']['cc']) == {RAY, GAIL}


def test_agent_explicitly_selects_reply_all():
    s, tid, ids = thread()
    out = wrapup.agent_reply(s, tid, 'Thanks Erin.', 'assistant', only=False)
    env = s.review_envelope(out['review_id'])
    assert env['mode'] == 'reply_all' and env['to'][0] == ERIN and set(env['to'] + env['cc']) >= {RAY, GAIL}
    assert out['recipients'] == {'to': env['to'], 'cc': env['cc']}


def test_audience_options_reach_new_and_continuing_turns_before_drafting():
    from taskuary import events, outbound
    s, tid, ids = thread()
    s._exec('UPDATE task SET TrustedThrough=? WHERE TaskId=?', (ids[-1], tid))
    msg = s.get_message(ids[-1])
    hint = outbound.reply_audience(s, msg)
    assert 'only=true' in hint and 'only=false' in hint and 'Default' not in hint
    assert 'Reply all' in hint and all(a in hint for a in (RAY, GAIL, ERIN))
    assert 'alex@northwind.example' not in hint
    assert hint in general.prompt_parts(s, tid)[2]
    events.arrived(s, ids[-1], tid)
    assert hint in events.take(s, tid)[0]
    assert 'Reply all' in agenttools.TOOLS['propose'][2]['properties']['only']['description']


def test_reply_audience_never_includes_blind_copies_or_previous_outgoing_mail():
    from taskuary import outbound
    s, tid, ids = thread()
    msg = dict(s.get_message(ids[-1]), RecipientsJson=json.dumps({'to': [RAY], 'cc': [GAIL], 'bcc': [PAULA]}))
    hint = outbound.reply_audience(s, msg)
    assert PAULA not in hint and RAY in hint and GAIL in hint
    assert not outbound.reply_audience(s, dict(msg, Direction='out'))
    assert not outbound.reply_audience(s, dict(msg, Channel='whatsapp'))


def test_historical_copies_are_local_to_each_message_and_do_not_change_the_draft():
    from taskuary import events
    s, tid, ids = thread()
    s._exec('UPDATE task SET TrustedThrough=? WHERE TaskId=?', (ids[-1], tid))
    for mid, cc in zip(ids, ([PAULA], [], [PAULA])):
        s._exec('UPDATE message SET RecipientsJson=? WHERE MessageId=?',
                (json.dumps({'to': ['alex@northwind.example'], 'cc': cc, 'bcc': ['hidden@example.org']}), mid))
    system, _, source = general.prompt_parts(s, tid)
    assert 'Ask people on this draft directly' not in system      # ...the facts are on each message; nothing tells the agent how (CLAUDE.md)
    assert 'hidden@example.org' not in source
    lines = [line for line in source.splitlines() if line.startswith('On this email')]
    assert [PAULA in line for line in lines] == [True, False, True]
    events.arrived(s, ids[-1], tid)
    event = events.take(s, tid)[0]
    assert lines[-1] in event and 'hidden@example.org' not in event
    out = wrapup.agent_reply(s, tid, 'Friday works.', 'assistant', answers=ids[1])
    assert out['recipients'] == {'to': [GAIL], 'cc': []}


def test_visible_recipients_keep_outgoing_history_separate_from_reply_targets():
    from taskuary import outbound
    msg = {'Channel': 'email', 'Direction': 'out', 'Status': 'history',
           'RecipientsJson': json.dumps({'to': [RAY], 'cc': [GAIL], 'bcc': [PAULA]})}
    line = outbound.visible_recipients(msg)
    assert RAY in line and GAIL in line and PAULA not in line
    assert not outbound.reply_audience(None, msg)
    for bad in ('null', '[]', '{', '{"to": "bad"}'):
        assert not outbound.visible_recipients(dict(msg, RecipientsJson=bad))


def test_something_sensitive_goes_to_that_one_person_only_and_answers_their_earlier_mail():
    s, tid, ids = thread()
    out = wrapup.agent_reply(s, tid, 'Hi Ray - I found the short check and payroll is correcting it this week.', 'assistant',
                             answers=ids[0], only=True, why='his own pay - not for the people copied')
    assert out['ok'], out
    rv, env = s.get_review(out['review_id']), s.review_envelope(out['review_id'])
    assert (env['mode'], env['to'], env['cc']) == ('reply_to', [RAY], [])          # Ray alone, nobody copied
    assert rv['AnswersMid'] == ids[0] == rv['MessageId']                            # the mail it answers is its message: its person, channel, thread
    # ...and its note to him is the card's own drawn note (F3, 2026-12-06: a `why_to` no card drew)
    assert 'only to the sender' in rv['Reason'] and rv['DraftWhy'] == 'his own pay - not for the people copied'
    assert out['answers'] == ids[0] and out['recipients'] == {'to': [RAY], 'cc': []}


def test_it_picks_who_else_is_copied_and_says_who_was_not_on_the_thread():
    s, tid, ids = thread()
    out = wrapup.agent_reply(s, tid, 'Hi Gail - yes, Friday at noon.', 'assistant', answers=ids[1], only=False, cc=[f'Erin Blake <{ERIN}>', PAULA],
                             why='the caterer needs the time too')
    env, rv = s.review_envelope(out['review_id']), s.get_review(out['review_id'])
    assert env['to'][0] == GAIL and env['cc'] == [ERIN, PAULA]
    assert out['new_on_thread'] == [PAULA] and f'copies {PAULA}, not on this thread before' in rv['Reason']


# A REPLY'S `cc` ADDS TO THE THREAD'S (the card-tool design, 2026-11-27, the owner's OK): "reply, and copy Paula" dropped everyone already
# copied without a word. Who the thread copied stays on it; `only` is the one way to narrow, and with `cc` it is the sender and those alone
def test_a_cc_adds_to_the_threads_own_copies_and_the_card_names_them_all():
    s, tid, ids = thread()
    out = wrapup.agent_reply(s, tid, 'Hi Ray - payroll has it, and Paula will confirm.', 'assistant', answers=ids[0], only=False, cc=[PAULA])
    env = s.review_envelope(out['review_id'])
    assert env['to'][0] == RAY and set(env['cc']) == {GAIL, ERIN, PAULA}, env
    assert out['recipients'] == {'to': env['to'], 'cc': env['cc']}


def test_only_with_a_cc_is_the_sender_and_those_it_names_alone():
    s, tid, ids = thread()
    out = wrapup.agent_reply(s, tid, 'Hi Ray - Paula in payroll is on it.', 'assistant', answers=ids[0], only=True, cc=[PAULA])
    assert out['ok'], out
    env = s.review_envelope(out['review_id'])
    assert (env['to'], env['cc']) == ([RAY], [PAULA]), env


def test_contradictions_and_non_addresses_save_nothing():
    s, tid, ids = thread()
    bad = wrapup.agent_reply(s, tid, 'Hi Ray.', 'assistant', cc='finance team')
    assert bad == {'ok': False, 'why': 'finance team is not an email address - nothing was saved'}
    assert not s._rows("SELECT 1 FROM review WHERE TaskId=?", (tid,))


def test_the_send_goes_to_the_chosen_people_threaded_on_the_mail_it_answers():
    from taskuary import verdicts
    s, tid, ids = thread()
    rid = wrapup.agent_reply(s, tid, 'Hi Ray - payroll is correcting it.', 'assistant', answers=ids[0], only=True)['review_id']
    sent = {}
    def fake(store, msg, body, to=None, cc=None, attachments=None):
        sent.update(mid=msg['MessageId'], to=to, cc=cc); return {'ok': True}
    import taskuary.outbound as ob
    old, ob.reply_to_message = ob.reply_to_message, fake
    try: verdicts.decide(s, s.get_review(rid), 'approve', 'Hi Ray - payroll is correcting it.')
    finally: ob.reply_to_message = old
    assert sent == {'mid': ids[0], 'to': [RAY], 'cc': []}


def test_every_road_carries_the_choice_tool_endpoint_and_cli():
    b = server.AgentReplyBody(task_id=1, only=True, cc=[RAY], why='w', answers=3)
    assert (b.only, b.cc, b.why, b.answers) == (True, [RAY], 'w', 3) and server.AgentReplyBody(task_id=1).cc is None
    props = agenttools.TOOLS['propose'][2]['properties']
    assert {'answers', 'only', 'cc', 'why'} <= set(props) and 'why_to' not in props


