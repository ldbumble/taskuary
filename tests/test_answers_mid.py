"""A draft remembers which mail it answers (delivery target), apart from the newest mail it saw (freshness)."""
from taskuary.store import MemoryStore


def test_a_review_keeps_its_target_and_why_apart_from_its_freshness():
    s = MemoryStore()
    tid = s.create_task({'Title': 'Repair the export', 'Kind': 'reply', 'Status': 'open', 'Source': 'email'}, 'router')
    rid = s.add_review({'TaskId': tid, 'MessageId': 10, 'Kind': 'draft_reply', 'Status': 'pending', 'DraftText': 'Done.'})
    s.update_review_message(rid, 12); s.set_review_answers(rid, 11); s.set_review_why(rid, 'Erin asked for the export. ' + 'x' * 600)
    r = s.get_review(rid)
    assert (r['MessageId'], r['AnswersMid']) == (12, 11) and r['DraftWhy'].startswith('Erin asked') and len(r['DraftWhy']) <= 400
    s.cx.execute("UPDATE review SET DeliveryState='sent' WHERE ReviewId=?", (rid,))
    s.set_review_answers(rid, 10); s.set_review_why(rid, 'later')
    r = s.get_review(rid)
    assert r['AnswersMid'] == 11 and r['DraftWhy'].startswith('Erin asked')
    s.set_review_answers(s.add_review({'TaskId': tid, 'MessageId': 1, 'Kind': 'draft_reply', 'Status': 'pending'}), None)


import json
from taskuary import wrapup, floor


def thread(asks=(), aside=()):
    s = MemoryStore(); tid = s.create_task({'Title': 'Repair the export', 'Kind': 'reply', 'Status': 'open', 'Source': 'email'}, 'router')
    rows = [('ray@northwind.example', 'Ray Colton', 'Can you repair the export?', {'to': ['alex@northwind.example'], 'cc': ['gail@northwind.example']}),
            ('gail@northwind.example', 'Gail Moreno', 'Thanks!', {'to': ['alex@northwind.example', 'ray@northwind.example']}),
            ('ray@northwind.example', 'Ray Colton', 'thanks', {'to': ['alex@northwind.example'], 'cc': ['gail@northwind.example']})]
    ids = [s.add_message({'TaskId': tid, 'ExternalId': f'e{i}', 'ConversationId': 'conv-1', 'Channel': 'email', 'SourceName': 'alex@northwind.example',
                          'Subject': 'Export', 'FromName': n, 'FromEmail': a, 'SentAt': f'2026-11-04 09:0{i}:00', 'BodyText': b, 'Status': 'routed',
                          'RecipientsJson': json.dumps(r)}) for i, (a, n, b, r) in enumerate(rows)]
    th = {'asks': [{'mid': ids[i], 'about': 'the export'} for i in asks], 'aside': [{'mid': ids[i], 'why': 'thanks'} for i in aside]}
    s.cx.execute('UPDATE task SET ThreadJson=? WHERE TaskId=?', (json.dumps(th), tid))
    return s, tid, ids


def test_the_reply_answers_the_mail_that_holds_the_ask():
    s, tid, ids = thread(asks=[0], aside=[1, 2])
    out = wrapup.agent_reply(s, tid, 'Hi Ray - the export is repaired and re-run.', 'coding')
    r = s.get_review(out['review_id']); env = s.review_envelope(out['review_id'])
    assert (r['MessageId'], r['AnswersMid']) == (ids[2], ids[0])
    assert 'ray@northwind.example' in json.dumps(env['to']) and 'gail@northwind.example' in json.dumps(env['cc'])


def test_a_thread_of_only_thanks_answers_the_newest_as_today():
    s, tid, ids = thread(aside=[1, 2])
    out = wrapup.agent_reply(s, tid, 'Hi Ray - you are welcome.', 'coding')
    r = s.get_review(out['review_id'])
    assert (r['MessageId'], r['AnswersMid']) == (ids[2], None) and 'ray@northwind.example' in json.dumps(s.review_envelope(out['review_id']))


def test_answers_names_the_mail_the_owner_means():
    s, tid, ids = thread(asks=[0], aside=[1, 2])
    out = wrapup.agent_reply(s, tid, 'Hi Gail - noted.', 'coding', answers=ids[1])
    assert s.get_review(out['review_id'])['AnswersMid'] == ids[1] and 'gail@northwind.example' in json.dumps(s.review_envelope(out['review_id'])['to'])
    bad = wrapup.agent_reply(s, tid, 'Hi - noted again.', 'coding', answers=999)
    assert bad['ok'] is False and bad['why'].startswith('there is no message m999 - nothing was saved')


def test_a_line_another_task_holds_is_refused_with_where_it_is_and_what_works():
    """The replay, 2026-12-09: on his own ask the agent read Paula's chat line - held by a finished task - and wrote its reply to it. The answer
    was "not a mail on this task - use a number from THE MAIL ON THIS TASK in your brief, or leave --answers out": a shell's flag and a
    brief's heading, no word of where the line is or what does work. It emailed her and put the app's limit on the card as its note."""
    s, tid, ids = thread(asks=[0])
    other = s.create_task({'Title': 'Print costs', 'Kind': 'reply', 'Status': 'done', 'Source': 'teams'}, 'router')
    paula = s.add_message({'TaskId': other, 'ExternalId': 'p1', 'ConversationId': 'chat-7', 'Channel': 'teams', 'SourceName': 'teams', 'FromName': 'Paula Vance',
                           'FromEmail': 'paula@northwind.example', 'SentAt': '2026-11-04 09:20:00', 'BodyText': 'Is the daily export live?', 'Status': 'routed'})
    out = wrapup.agent_reply(s, tid, 'Hi Paula - yes, it went live Monday.', 'agent', answers=paula)
    assert out['ok'] is False and s.get_message(paula)['TaskId'] == other and not s.pending_review(tid), 'her line stays where it is, and no card stands'
    # ...a closed task too (the second walk, 2026-12-10): work handed to it brings its agent back, so the refusal never offers the way round
    assert f'm{paula} is on TQ-{other:04d}' in out['why'] and 'add_to_task' in out['fix'] and 'kind email' not in out['why'] + out['fix'], out
    assert '--answers' not in out['why'] and 'brief' not in out['why']
    # ...and while that task is live the letter is its card, by whatever kind (wrapup.theirs): the way on is its agent, never an email round it
    s.update_task(other, {'Status': 'in_progress'}, 'owner')
    out = wrapup.agent_reply(s, tid, 'Hi Paula - yes, it went live Monday.', 'agent', answers=paula)
    assert out['ok'] is False and 'add_to_task' in out['fix'] and 'kind email' not in out['why'] + out['fix'], out
    mine = s.add_message({'TaskId': tid, 'ExternalId': 'o1', 'ConversationId': 'conv-1', 'Channel': 'email', 'SourceName': 'alex@northwind.example', 'Direction': 'out',
                          'Subject': 'Export', 'FromName': 'Alex Doyle', 'FromEmail': 'alex@northwind.example', 'SentAt': '2026-11-04 09:30:00', 'BodyText': 'On it.',
                          'Status': 'context'})
    assert "the owner's own line" in wrapup.agent_reply(s, tid, 'Hi - noted.', 'agent', answers=mine)['why']


def test_a_mail_no_task_holds_joins_the_task_at_the_reply_door_by_every_road():
    "The tool joined it before the door (agenttools._review); the shell's `--reply --answers` and a session's marker reached the door and were refused."
    s, tid, ids = thread(asks=[0])
    erin = s.add_message({'ExternalId': 'u1', 'ConversationId': 'conv-3', 'Channel': 'email', 'SourceName': 'alex@northwind.example', 'Subject': 'Totals',
                          'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example', 'SentAt': '2026-11-04 09:40:00', 'BodyText': 'Can you send the new totals?',
                          'Status': 'routed', 'RecipientsJson': json.dumps({'to': ['alex@northwind.example']})})
    out = wrapup.agent_reply(s, tid, 'Hi Erin - the new totals are below.', 'agent', answers=erin)
    assert out.get('ok') and s.get_message(erin)['TaskId'] == tid and s.get_review(out['review_id'])['AnswersMid'] == erin, out
    assert 'erin@northwind.example' in json.dumps(s.review_envelope(out['review_id'])['to'])


def test_a_reply_to_everyone_on_the_thread_answers_the_newest_of_them_and_copies_the_rest():
    # walk 28, A1: Erin asked when everyone can meet, Gail and Ray answered on the thread; the agent's reply "Thanks, Ray ..." with `to`
    # [Erin, Gail, Ray] went To Erin alone, answering her first mail - the list was read as one line, and its first address won
    from unittest import mock
    from taskuary import agenttools
    s = MemoryStore(); tid = s.create_task({'Title': 'Product ideas session', 'Kind': 'reply', 'Status': 'open', 'Source': 'email'}, 'router')
    people = [('erin@northwind.example', 'Erin Blake', 'When can everyone meet next week?'), ('gail@northwind.example', 'Gail Moreno', 'Tue 11-12 or Wed 3-5.'),
              ('ray@northwind.example', 'Ray Colton', 'Tuesday is out for me. Wednesday 3 to 4:30 works.')]
    ids = [s.add_message({'TaskId': tid, 'ExternalId': f'm{i}', 'ConversationId': 'conv-meet', 'Channel': 'email', 'SourceName': 'alex@northwind.example',
                          'Subject': 'Product ideas session', 'FromName': n, 'FromEmail': a, 'SentAt': f'2026-11-29 04:4{5 + i}:00', 'BodyText': b, 'Status': 'routed',
                          'RecipientsJson': json.dumps({'to': ['alex@northwind.example'], 'cc': [x for x, *_ in people if x != a]})})
           for i, (a, n, b) in enumerate(people)]
    s.cx.execute('UPDATE task SET ThreadJson=? WHERE TaskId=?', (json.dumps({'asks': [{'mid': ids[0], 'about': 'a time'}]}), tid))
    doors = {'reply': lambda t, text, to='', files=(), **who: wrapup.agent_reply(s, t, text, files=files, to=to, **{k: who[k] for k in ('answers', 'only', 'cc') if k in who})}
    with mock.patch('taskuary.wrapup.reads_replies', return_value=True):
        out = json.loads(agenttools.call(s, tid, 'propose', {'kind': 'reply', 'to': [x for x, *_ in people],
                                                             'text': 'Thanks, Ray. Wednesday 3:00-4:00 PM works for all of us.'}, doors))
    r, env = s.get_review(out['review']), s.review_envelope(out['review'])
    assert (r['AnswersMid'] or r['MessageId']) == ids[2], 'it answers Ray, whose mail is the newest'
    assert 'ray@northwind.example' in json.dumps(env['to']) and {'erin@northwind.example', 'gail@northwind.example'} <= set(env['to'] + env['cc'])


def test_the_cli_and_floor_know_answers():
    assert floor._taskuary_cmd(['taskuary', '--reply', 'hi', '--answers', '11']) == []
    from taskuary import server
    assert server.AgentReplyBody(task_id=1, answers=11).answers == 11 and server.AgentReplyBody(task_id=1).answers is None


def test_a_second_save_pointed_at_another_persons_mail_is_their_own_card_and_the_first_keeps_its_person():
    s, tid, ids = thread(asks=[0], aside=[1, 2])
    rid = wrapup.agent_reply(s, tid, 'Hi Ray - repaired.', 'coding')['review_id']
    assert 'gail@northwind.example' in json.dumps(s.review_envelope(rid)['cc'])
    other = wrapup.agent_reply(s, tid, 'Hi Gail - noted.', 'coding', answers=ids[1])['review_id']
    assert other != rid and s.get_review(other)['AnswersMid'] == ids[1] and 'gail@northwind.example' in json.dumps(s.review_envelope(other)['to'])
    assert s.get_review(rid)['Status'] == 'pending' and 'ray@northwind.example' in json.dumps(s.review_envelope(rid)['to'])


def test_a_second_persons_chat_never_rebinds_the_first_persons_email_card():
    """The HIPAA walk, 2026-11-21: Gail's board-pack email had its card; Paula's chat came onto the same task, and the agent saved the
    letter to Gail again (`answers` = her mail). `answers` was checked and set aside: the newest message - Paula's chat - became the card's
    channel with Gail's address on it, its files "can't be sent on chat", and Gail's email card was greyed. Each card keeps its person."""
    s, tid, ids = thread(asks=[0])
    gail = s.add_message({'TaskId': tid, 'ExternalId': 'g1', 'ConversationId': 'conv-2', 'Channel': 'email', 'SourceName': 'alex@northwind.example',
                          'Subject': 'Q3 board pack', 'FromName': 'Gail Moreno', 'FromEmail': 'gail@northwind.example', 'SentAt': '2026-11-04 09:10:00',
                          'BodyText': 'Can you put the Q3 board pack together?', 'Status': 'routed', 'RecipientsJson': json.dumps({'to': ['alex@northwind.example']})})
    rid = wrapup.agent_reply(s, tid, 'Hi Gail - the board pack is attached.', 'agent', answers=gail)['review_id']
    s.add_message({'TaskId': tid, 'ExternalId': 'p1', 'ConversationId': 'chat-7', 'Channel': 'teams', 'SourceName': 'teams', 'FromName': 'Paula Vance',
                   'FromEmail': 'paula@northwind.example', 'SentAt': '2026-11-04 09:20:00', 'BodyText': 'What would printing 12 copies cost?', 'Status': 'routed'})
    again = wrapup.agent_reply(s, tid, 'Hi Gail - the board pack is attached, with the print costs.', 'agent', answers=gail)['review_id']
    r = s.get_review(again)
    assert s.get_message(r['MessageId'])['Channel'] == 'email' and r['AnswersMid'] == gail
    assert 'gail@northwind.example' in json.dumps(s.review_envelope(again)['to'])
    assert again == rid or s.get_review(rid)['Status'] != 'pending', 'one card to Gail, never two'


def test_a_plain_re_save_keeps_the_answers_mid_already_pinned():
    s, tid, ids = thread(aside=[1, 2])
    rid = wrapup.agent_reply(s, tid, 'Hi Ray - first.', 'coding')['review_id']
    s.set_review_answers(rid, ids[0])
    wrapup.agent_reply(s, tid, 'Hi Ray - second.', 'coding')
    assert s.get_review(rid)['AnswersMid'] == ids[0]


def drafted(s, tid, ids, said, channel=None):
    from taskuary import responder
    if channel: s.cx.execute('UPDATE message SET Channel=?', (channel,))
    rid = s.add_review({'TaskId': tid, 'MessageId': ids[2], 'Kind': 'draft_reply', 'Status': 'pending'})
    responder.draft_for_review(s, tid, rid, llm=lambda *a, **k: said)
    return rid


def test_why_is_taken_off_and_kept():
    s, tid, ids = thread(asks=[0], aside=[1, 2])
    r = s.get_review(drafted(s, tid, ids, 'Friday works.' + chr(10) + 'WHY: He asked for a pay date; the run is Friday.' + chr(10) + 'FILES PROMISED: unnamed'))
    assert r['DraftText'].startswith('Friday works.') and 'WHY:' not in r['DraftText'] and r['DraftWhy'].startswith('He asked') and r['FilesPromised'] == '{"named": []}'


def test_the_drafter_answers_the_ask_to_everyone_on_it():
    s, tid, ids = thread(asks=[0], aside=[1, 2])
    rid = drafted(s, tid, ids, 'Hi Ray - done.'); r, env = s.get_review(rid), s.review_envelope(rid)
    assert (r['AnswersMid'], r['MessageId']) == (ids[0], ids[2]) and 'ray@northwind.example' in json.dumps(env['to']) and 'gail@northwind.example' in json.dumps(env['cc'])


def test_a_chat_has_no_reply_all():
    s, tid, ids = thread(asks=[0], aside=[1, 2])
    rid = drafted(s, tid, ids, 'Hi Ray - done.', channel='teams')
    assert s.review_envelope(rid) == {} and s.get_review(rid)['AnswersMid'] == ids[0]


def test_no_reading_no_change():
    s, tid, ids = thread()
    rid = drafted(s, tid, ids, 'Hi Ray - done.'); r = s.get_review(rid)
    assert r['AnswersMid'] is None and not r['DraftWhy'] and r['MessageId'] == ids[2]


def test_no_reading_outbound_last_keeps_the_prompt_from_the_last_message():
    from taskuary import responder
    s, tid, ids = thread()
    s.add_message({'TaskId': tid, 'ExternalId': 'e9', 'ConversationId': 'conv-1', 'Channel': 'email', 'SourceName': 'alex@northwind.example', 'Direction': 'out',
                   'Subject': 'Export', 'FromName': 'Alex Doyle', 'FromEmail': 'alex@northwind.example', 'SentAt': '2026-11-04 09:30:00', 'BodyText': 'On it.',
                   'Status': 'routed', 'RecipientsJson': json.dumps({'to': ['ray@northwind.example']})})
    seen = []
    responder.draft_reply(s, tid, llm=lambda sys, user, **k: seen.append(user) or 'Done.')
    assert 'From: Alex Doyle <alex@northwind.example>' in seen[0]


def test_a_wrapped_why_is_all_taken_off():
    from taskuary import responder
    nl = chr(10)
    assert responder._answer(lambda *a, **k: 'Hi.' + nl + nl + 'WHY: he asked' + nl + 'for a date.', 's', 'u', 10) == ('Hi.', None, 'he asked for a date.')
    assert responder._answer(lambda *a, **k: 'Hi.' + nl + 'FILES PROMISED: a.pdf' + nl + nl + 'WHY: one' + nl + 'two', 's', 'u', 10) == ('Hi.', ['a.pdf'], 'one two')
    assert responder._answer(lambda *a, **k: 'Hi.' + nl + nl + 'WHY: one' + nl + 'two' + nl + 'FILES PROMISED: a.pdf', 's', 'u', 10) == ('Hi.', ['a.pdf'], 'one two')
    assert responder._answer(lambda *a, **k: 'NO REPLY' + nl + nl + 'WHY: nothing owed' + nl + 'to them.', 's', 'u', 10) == ('NO REPLY', None, 'nothing owed to them.')


def test_a_why_heading_inside_the_body_is_not_a_why():
    from taskuary import responder
    nl = chr(10); body = nl.join(['Hi Ray.', 'Why: the run moved.', 'It is Friday now and the file goes Thursday.', 'Thanks, Alex'])
    assert responder._answer(lambda *a, **k: body, 's', 'u', 10) == (body, None, None)
    assert responder._answer(lambda *a, **k: body + nl + 'WHY: he asked.', 's', 'u', 10) == (body, None, 'he asked.')


# SEND GOES TO THE ASK; AN ASIDE MOVES NOTHING (2026-11-04): a "thanks" on the thread is not news the draft is behind, and Send answers the
# mail that asked (AnswersMid), not the newest line it saw (MessageId, the freshness marker). Invented people; the provider is a stub.
from unittest import mock
from taskuary import verdicts, ingest
SENT = {'channel': 'email', 'to': ['ray@northwind.example'], 'cc': []}
ASIDE = {'intent': 'fyi', 'why': 'thanks', 'thread': {'asks': [], 'aside': [{'mid': 0, 'why': 'a thanks'}]}}


def line(s, tid, i, who, body, aside=False, conv='conv-9'):
    a, n = who
    mid = s.add_message({'TaskId': tid, 'ExternalId': f'x{i}', 'ConversationId': conv, 'Channel': 'email', 'SourceName': 'alex@northwind.example',
                         'Subject': 'Export', 'FromName': n, 'FromEmail': a, 'SentAt': f'2026-11-04 10:{i:02d}:00', 'BodyText': body, 'Status': 'routed',
                         'RecipientsJson': json.dumps({'to': ['alex@northwind.example'], 'cc': ['gail@northwind.example']})})
    s.add_route(mid, tid, 'attach', 1.0, 'triage', [], 'triage', verdict=ASIDE if aside else {'intent': 'reply_only', 'why': 'asks'})
    return mid


RAY, GAIL, ERIN = ('ray@northwind.example', 'Ray Colton'), ('gail@northwind.example', 'Gail Moreno'), ('erin@northwind.example', 'Erin Blake')


def asked():
    s = MemoryStore(); tid = s.create_task({'Title': 'Repair the export', 'Kind': 'task', 'Status': 'open', 'Source': 'email'}, 'router')
    ask = line(s, tid, 11, RAY, 'Can you repair the export?')
    rid = s.add_review({'TaskId': tid, 'MessageId': ask, 'Kind': 'draft', 'Status': 'pending', 'DraftText': 'Hi Ray - repaired.'})
    return s, tid, ask, rid


def test_a_thanks_does_not_mark_the_draft_stale():
    s, tid, ask, rid = asked(); line(s, tid, 12, GAIL, 'Thanks!', aside=True)
    assert verdicts.context_moved(s, s.get_review(rid)) == (False, None)


def test_a_real_reply_still_moves_it():
    s, tid, ask, rid = asked(); line(s, tid, 12, GAIL, 'Thanks!', aside=True); real = line(s, tid, 14, RAY, 'Also the September one?')
    moved, latest = verdicts.context_moved(s, s.get_review(rid))
    assert moved and latest['MessageId'] == real


def test_send_goes_to_the_ask():
    s, tid, ask, rid = asked(); last = line(s, tid, 13, GAIL, 'Thanks!', aside=True)
    s.update_review_message(rid, last); s.set_review_answers(rid, ask)
    seen = []
    out = verdicts._deliver_review(s, s.get_review(rid), 'Hi Ray - repaired.', 'approve', 'owner', send_fn=lambda snap: seen.append(snap) or SENT)
    assert out['ok'] and seen[0]['message']['MessageId'] == ask and 'ray@northwind.example' in json.dumps(seen[0]['envelope'])
    assert s.get_message(ask)['Status'] == s.get_message(last)['Status'] == 'sent'


def test_a_review_with_no_answers_mid_sends_to_its_message_as_before():
    s, tid, ask, rid = asked(); seen = []
    verdicts._deliver_review(s, s.get_review(rid), 'Hi Ray - repaired.', 'approve', 'owner', send_fn=lambda snap: seen.append(snap) or SENT)
    assert seen[0]['message']['MessageId'] == ask and s.get_message(ask)['Status'] == 'sent'


def test_two_drafts_answer_their_own_mails():
    s, tid, ask, a = asked(); erin = line(s, tid, 15, ERIN, 'And can you send me the new totals?')
    b = s.add_review({'TaskId': tid, 'MessageId': erin, 'Kind': 'draft', 'Status': 'pending', 'DraftText': 'Hi Erin - attached.'})
    for r in (a, b): s.update_review_message(r, erin)
    s.set_review_answers(a, ask); s.set_review_answers(b, erin)
    line(s, tid, 16, GAIL, 'Thanks both!', aside=True)
    seen = []
    with mock.patch('taskuary.outbound.reply_to_message', lambda st, msg, body, to=None, cc=None, attachments=None: seen.append((msg['MessageId'], to)) or SENT):
        for r in (a, b): verdicts.decide(s, s.get_review(r), 'approve', s.get_review(r)['DraftText'])
    assert [m for m, _ in seen] == [ask, erin] and 'ray@northwind.example' in json.dumps(seen[0][1]) and 'erin@northwind.example' in json.dumps(seen[1][1])
    assert 'erin@northwind.example' not in json.dumps(seen[0][1])
    assert [s.get_review(r)['Stale'] for r in (a, b)] == [0, 0]


def test_an_aside_mail_is_not_redrafted():
    s, tid, ask, rid = asked()
    judged = lambda system, user, **k: json.dumps({'intent': 'reply_only', 'why': 'a thanks', 'title': 'Repair the export', 'summary': 'Gail says thanks.',
                                                   'thread': {'asks': [], 'aside': [{'mid': 0, 'why': 'a thanks'}]}})
    with mock.patch.object(ingest, '_spawn') as spawned:
        out = ingest.ingest_message(s, {'external_id': 'x17', 'channel': 'email', 'from_email': GAIL[0], 'from_name': GAIL[1], 'conversation_id': 'conv-9',
                                        'subject': 'RE: Export', 'body': 'Thanks!', 'sent_at': '2026-11-04 10:17:00'}, llm=judged)
    r = s.get_review(rid)
    assert out.get('task_id') == tid and (r['MessageId'], r['Stale']) == (ask, 0) and not spawned.called


def test_a_reply_with_a_merge_close_out_goes_to_the_ask():
    s, tid, ask, rid = asked()
    pr = s.add_message({'TaskId': tid, 'ExternalId': 'gh-7', 'Channel': 'github', 'SourceName': 'northwind/ledger', 'Subject': 'Fix the export',
                        'FromName': 'Ray Colton', 'FromEmail': RAY[0], 'SentAt': '2026-11-04 10:20:00', 'BodyText': 'Can you merge this?', 'Status': 'routed'})
    last = line(s, tid, 21, GAIL, 'Thanks!', aside=True)
    s.update_review_message(rid, last); s.set_review_answers(rid, pr)
    co = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'approved', 'DraftText': json.dumps({'action': 'merge_pr', 'repo': 'northwind/ledger', 'number': 7})})
    assert verdicts._carried(s, s.get_review(co), s.get_review(rid))
    from taskuary import github
    with mock.patch('taskuary.ci._conn', lambda st, repo=None: {'Secret': 'x'}), mock.patch.object(github, 'comment_issue', return_value='u') as say:
        out = verdicts._post_with_closeout(s, s.get_review(co), s.get_review(rid), '', 'owner')
    assert out['ok'] and say.called and s.get_message(pr)['Status'] == 'sent'


def chat_asked(revision=False):
    from taskuary import operations
    s = MemoryStore(); tid = s.create_task({'Title': 'Repair the export', 'Kind': 'task', 'Status': 'open', 'Source': 'whatsapp'}, 'router')
    add = lambda i, who, body, aside=False: (lambda mid: s.add_route(mid, tid, 'attach', 1.0, 'triage', [], 'triage',
                                                                      verdict=ASIDE if aside else {'intent': 'reply_only', 'why': 'asks'}) and mid)(
        s.add_message({'TaskId': tid, 'ExternalId': f'w{i}', 'Channel': 'whatsapp', 'SourceName': 'alex', 'FromName': who[1], 'FromEmail': who[0],
                       'SentAt': f'2026-11-04 11:{i:02d}:00', 'BodyText': body, 'Status': 'routed'}))
    ask = add(1, RAY, 'Can you repair the export?')
    rid = s.add_review({'TaskId': tid, 'MessageId': ask, 'Kind': 'draft', 'Status': 'pending', 'DraftText': 'Done.',
                        **({'ContextRevision': operations.message_revision(s, tid)} if revision else {})})
    return s, tid, ask, rid, add


def test_a_thanks_with_no_thread_to_measure_by_moves_nothing():
    for rev in (False, True):
        s, tid, ask, rid, add = chat_asked(rev); add(2, GAIL, 'Thanks!', aside=True)
        assert verdicts._own_lines(s, s.get_review(rid)) is None
        assert verdicts.context_moved(s, s.get_review(rid))[0] is False, rev
        real = add(3, RAY, 'And September?')
        moved, latest = verdicts.context_moved(s, s.get_review(rid))
        assert moved and latest['MessageId'] == real, rev
    # ...and a draft pinned to the thanks it last saw (MessageId) while answering the ask is not moved by the older ask
    s, tid, ask, rid, add = chat_asked(); thanks = add(2, GAIL, 'Thanks!', aside=True)
    s.update_review_message(rid, thanks); s.set_review_answers(rid, ask)
    assert verdicts.context_moved(s, s.get_review(rid))[0] is False
    assert verdicts.context_moved(s, s.get_review(rid) | {'MessageId': ask})[0] is False
    real = add(3, RAY, 'And September?')
    assert verdicts.context_moved(s, s.get_review(rid)) == (True, s.get_message(real))


def test_an_aside_mail_opens_no_new_draft():
    s = MemoryStore(); tid = s.create_task({'Title': 'Repair the export', 'Kind': 'task', 'Status': 'open', 'Source': 'email'}, 'router')
    line(s, tid, 11, RAY, 'Can you repair the export?')
    judged = lambda system, user, **k: json.dumps({'intent': 'reply_only', 'why': 'a thanks', 'title': 'Repair the export', 'summary': 'Gail says thanks.',
                                                   'thread': {'asks': [], 'aside': [{'mid': 0, 'why': 'a thanks'}]}})
    with mock.patch.object(ingest, '_spawn') as spawned:
        out = ingest.ingest_message(s, {'external_id': 'x18', 'channel': 'email', 'from_email': GAIL[0], 'from_name': GAIL[1], 'conversation_id': 'conv-9',
                                        'subject': 'RE: Export', 'body': 'Thanks!', 'sent_at': '2026-11-04 10:18:00'}, llm=judged)
    assert out.get('task_id') == tid and s.pending_review(tid) is None and not spawned.called


def test_a_reply_card_names_whom_it_answers_after_someone_else_writes_on_the_thread():
    """The card audit C2 (the owner, 2026-11-22: "yes"): a reply drafted to Erin, then Gail wrote in the same chat - the card, its rail row and
    the agent's "sent to" named Gail, while the send answered Erin."""
    from taskuary import continuity, funnel
    s = MemoryStore(); tid = s.create_task({'Title': 'Export numbers', 'Kind': 'reply', 'Status': 'open', 'Source': 'teams'}, 'router')
    m = lambda i, a, n, b: s.add_message({'TaskId': tid, 'ExternalId': f't{i}', 'ConversationId': 'room-1', 'Channel': 'teams', 'SourceName': 'alex@northwind.example',
                                          'Subject': 'Export', 'FromName': n, 'FromEmail': a, 'SentAt': f'2026-11-22 09:0{i}:00', 'BodyText': b, 'Status': 'routed'})
    erin = m(1, 'erin@northwind.example', 'Erin Blake', 'Can you send the export numbers?')
    rid = s.add_review({'TaskId': tid, 'MessageId': erin, 'Kind': 'draft_reply', 'Status': 'pending', 'DraftText': 'Here they are, Erin.'})
    gail = m(2, 'gail@northwind.example', 'Gail Moreno', 'Morning all!')
    s.set_review_answers(rid, erin); s.update_review_message(rid, gail)
    assert next(r for r in s.list_reviews('pending') if r['ReviewId'] == rid)['FromName'] == 'Erin Blake'
    assert continuity.sent_to(s, s.get_review(rid)) == 'Erin Blake'
    row = next((x for x in funnel.build(s)['items'] if x.get('rid') == rid), None) if hasattr(funnel, 'build') else None
    assert row is None or row.get('who') != 'Gail Moreno', row
