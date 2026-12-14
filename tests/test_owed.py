"""WHAT IS OWED (taskuary/owed.py, the owner's design of 2026-12-12): one ledger kept by plain code - a person's ask opens a row as triage reads it
arriving, his promise opens one as it is read once, a card's promise as it leaves; a message TO THAT PERSON answers an ask, the message that
delivers it keeps a promise, his Not owed puts either down. Each test is a shape measured on a real store, with invented people: two people on
one task, a promise and then silence, a deploy after "pending", a report that repeats, a restart in the middle."""
import json
from datetime import datetime, timedelta

from taskuary import asks, context, memory, owed, sentjudge
from taskuary.store import MemoryStore, SQLiteStore
from tests.sentjudge_fixture import brain

ME, ERIN, RAY = 'alex@northwind.example', 'erin@northwind.example', 'ray@northwind.example'
def _ago(**kw): return (datetime.now() - timedelta(**kw)).strftime('%Y-%m-%d %H:%M:%S')
def _day(days=0): return (datetime.now() + timedelta(days=days)).strftime('%Y-%m-%d')


def _store(s=None):
    s = s or MemoryStore()
    for k in ('calendar_enabled', 'coding_auto_enabled'): s.set_setting(k, '0', 't')
    s.set_setting('owner_email', ME, 't')
    return s


N = [0]
def _ask(s, tid, frm, name, body, hours, conv='rota', intent='task', cls='person', channel='email', **v):
    "A person's mail, with triage's reading of it as it arrived (store.add_route keeps the verdict) - its Message-ID <in{n}@northwind.example>."
    N[0] += 1
    mid = s.add_message({'TaskId': tid, 'ExternalId': f'in{N[0]}', 'ConversationId': conv, 'Channel': channel, 'Subject': 'Weekend rota',
                         'FromName': name, 'FromEmail': frm, 'SentAt': _ago(hours=hours), 'BodyText': body, 'Status': 'routed',
                         'MailMetaJson': json.dumps({'mid': f'<in{N[0]}@northwind.example>'})})
    s.add_route(mid, tid, 'attach', None, 'triage', [], 'triage', verdict={'intent': intent, 'why': 't', 'sender_class': cls, **v})
    return mid


def _mine(s, tid, to, body, hours, conv='rota', answers=None, **meta):
    "His own mail, read back from Sent - whom it went to is on it; `answers` the message its In-Reply-To names (by its stored id)."
    N[0] += 1
    if answers: meta['refs'] = [json.loads(s.get_message(answers)['MailMetaJson'])['mid']]
    return s.add_message({'TaskId': tid, 'ExternalId': f'out{N[0]}', 'ConversationId': conv, 'Channel': 'email', 'Subject': 'Re: Weekend rota',
                          'FromName': 'Alex Doyle', 'FromEmail': ME, 'RecipientsJson': json.dumps({'to': to}), 'SentAt': _ago(hours=hours),
                          'BodyText': body, 'Status': 'context', 'Direction': 'out', 'MailMetaJson': json.dumps(meta) if meta else None})


def _task(s, title='Weekend rota', **kw): return s.create_task({'Title': title, 'Kind': 'general', 'Status': 'open', **kw}, 't')


# ── two people on one task ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_an_answer_to_the_first_asker_leaves_the_second_owed():
    s = _store(); tid = _task(s)
    _ask(s, tid, ERIN, 'Erin Blake', 'Can you approve the weekend rota?', 30)
    _ask(s, tid, RAY, 'Ray Colton', 'And can you put me on Sunday?', 26)
    _mine(s, tid, [ERIN], 'Approved.', 20)                                   # ...to Erin alone
    assert [(r['Who'], bool(r['ClosedAt'])) for r in owed.rows(s, open_=False)] == [(ERIN, True), (RAY, False)]
    ctx = memory.of_task(s, tid)
    assert memory.OWED_HEAD in ctx and 'Owed on this task: Ray Colton, asked' in ctx and 'Erin Blake' not in ctx.split(memory.OWED_HEAD)[1]
    assert [r['who'] for r in owed.opening(s)] == ['Ray Colton']
    _ask(s, tid, 'gail@northwind.example', 'Gail Moreno', 'Can you sign the rota by Friday?', 24, due=_day(2))
    assert f"Gail Moreno, asked" in memory.of_task(s, tid) and f"due {datetime.now() + timedelta(days=2):%a %d %b}, not answered" in memory.of_task(s, tid)
    _mine(s, tid, ['gail@northwind.example'], 'Signed.', 23)
    _mine(s, tid, [ERIN], 'Sorry, one more thing.', 10)                       # ...another mail to Erin answers Ray nothing
    assert len(owed.rows(s, tid)) == 1
    s.add_message({'TaskId': tid, 'ExternalId': 'cc', 'ConversationId': 'rota', 'Channel': 'email', 'FromEmail': ME, 'SentAt': _ago(hours=4),
                   'RecipientsJson': json.dumps({'to': [ERIN], 'cc': [RAY]}), 'BodyText': 'Both of you are on.', 'Status': 'context'})
    assert owed.rows(s, tid) == [] and owed.opening(s) == []                  # ...a Cc reaches him: answered


def test_a_machine_a_list_an_fyi_and_his_own_mail_open_nothing():
    s = _store(); tid = _task(s)
    _ask(s, tid, 'noreply@vendor.example', 'Payworth', 'Action required: confirm the payroll run', 5, cls='automated')
    _ask(s, tid, 'news@vendor.example', 'Trainly', 'Can you take our survey?', 5, cls='bulk')
    _ask(s, tid, ERIN, 'Erin Blake', 'FYI the rota is posted', 5, intent='fyi')
    _ask(s, tid, RAY, 'Ray Colton', 'Let me know if you can make it', 5, intent='reply_only', asks_owner=False)
    mid = _mine(s, tid, [ERIN], 'Can you send the rota?', 4)
    s.add_route(mid, tid, 'attach', None, 'own', [], 'triage', verdict={'intent': 'task', 'sender_class': 'person'})
    assert owed.rows(s, open_=False) == []


def test_his_mark_done_resolves_the_tasks_asks_as_his_no_and_keeps_its_promises():
    """Was: closing a task closed none of its rows. The owner's ruling (2026-12-13): his Mark done or close resolves the task's asks - his no,
    never counted as an answer that went - while a promise he made there is still owed until something delivers it. An agent's own close is
    not his: what it leaves waiting stays owed."""
    s = _store(); tid, mine = _task(s), _task(s, 'Rota for Ray')
    _ask(s, tid, ERIN, 'Erin Blake', 'Can you approve the weekend rota?', 30)
    gail = 'gail@northwind.example'
    s.put_sent_verdict(_mine(s, tid, [gail], "I'll send you the final rota tomorrow.", 29), 'rota', False, True, 'send the final rota', _day(1), 'test')
    _ask(s, mine, RAY, 'Ray Colton', 'Can you put me on Sunday?', 30, conv='ray')
    s.update_task(mine, {'Status': 'done'}, 'assistant')                       # ...the agent's own close: Ray still waits
    s.update_task(tid, {'Status': 'done'}, 'owner')
    assert [(r['OpenedBy'], r['Who']) for r in owed.rows(s)] == [('ask', RAY), ('promise', gail)]
    ask = next(r for r in owed.rows(s, open_=False) if r['Who'] == ERIN and r['OpenedBy'] == 'ask')
    assert ask['ClosedBy'] == 'owner' and owed.scores(s)['closed_loop'][0] == 0      # ...his no, not a reply that went
    s.update_task(tid, {'Status': 'open'}, 'owner')                            # ...and opening it again brings no resolved ask back
    assert [r['Who'] for r in owed.rows(s, kind=('ask',))] == [RAY]


# ── a promise, then silence ───────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_promise_then_silence_comes_back_on_its_own_task_and_stands_on_the_opening_page():
    s = _store(); tid = _task(s, 'Rota for Erin')
    _ask(s, tid, ERIN, 'Erin Blake', 'Can you send the rota?', 50)
    mid = _mine(s, tid, [ERIN], "I'll send it tomorrow.", 48)
    s.put_sent_verdict(mid, 'rota', False, True, 'send the rota', _day(1), 'test')        # ...the one reading of his words
    t = s.get_task(tid)
    assert [t2['TaskId'] for t2 in s.list_tasks()] == [tid] and str(t['CheckBackAt'])[:10] == _day(1)   # never a task of its own
    assert 'Promised Erin Blake to send the rota on' in memory.of_task(s, tid)
    assert [r['kind'] for r in owed.opening(s)] == []                         # ...answered, and not due yet: nothing on the page
    s._exec('UPDATE owed SET Due=?', (_day(-1),))                               # ...a day of silence later
    row = owed.opening(s)[0]
    assert (row['kind'], row['late'], row['key']) == ('promised', True, f'task:{tid}')
    assert owed.scores(s)['dropped'] == 1                                      # nothing running on it, no card waiting: dropped
    s.put_sent_verdict(mid, 'rota', False, True, 'send the rota', _day(1), 'test', delivered_by=mid + 1)
    assert owed.opening(s) == [] and 'Promised' not in memory.of_task(s, tid)


# ── a deploy after "pending" ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_pending_said_to_the_reporter_is_owed_until_a_letter_says_it_went_live():
    s = _store(); tid = _task(s, 'Export button fails')
    bug = _ask(s, tid, ERIN, 'Erin Blake', 'The export button fails with an error.', 30, conv='bug', intent='reply_only')
    # ...a real card answering her report: its send answers the ask of the mail it answers (owed.sent_to), never every ask of hers
    rv = {'TaskId': tid, 'MessageId': bug, 'ReviewId': s.add_review({'TaskId': tid, 'MessageId': bug, 'DraftText': 'Found it.', 'Status': 'sent'})}
    said = {'pending deployment': {'promise': True, 'what': 'confirm once the fix is live', 'due': None}}
    asks.watch_reply(s, rv, "Found it - the fix is pending deployment, I'll confirm once it's live.", llm=brain(said), bg=False)
    owed.sent_to(s, [ERIN], _ago(hours=1), f"rv{rv['ReviewId']}")                              # ...its receipt reached her: her ask is answered
    rows = owed.rows(s, open_=False)
    assert [(r['OpenedBy'], bool(r['ClosedAt'])) for r in rows] == [('ask', True), ('card', False)]
    assert 'Promised Erin Blake to confirm once the fix is live' in memory.of_task(s, tid)  # ...what the agent reads when the deploy lands
    card = next(r for r in rows if r['OpenedBy'] == 'card')
    live = {"It's live": lambda item: {'delivers': [f"o{card['OwedId']}"]} if f"[o{card['OwedId']}]" in item else {}}
    asks.watch_reply(s, {**rv, 'ReviewId': 88}, "It's live now - the export works again.", llm=brain(live), bg=False)
    assert owed.rows(s, tid) == [] and owed.get(s, card['OwedId'])['ClosedBy'] == 'rv88'
    assert 'Owed on this task' not in memory.of_task(s, tid)


def test_the_card_read_again_from_sent_is_one_promise():
    s = _store(); tid = _task(s, 'Export button fails')
    bug = _ask(s, tid, ERIN, 'Erin Blake', 'The export button fails.', 30, conv='bug')
    asks.watch_reply(s, {'TaskId': tid, 'MessageId': bug, 'ReviewId': 7}, 'Pending deployment - I will confirm.',
                     llm=brain({'Pending': {'promise': True, 'what': 'confirm the deploy'}}), bg=False)
    copy = _mine(s, tid, [ERIN], 'Pending deployment - I will confirm.', 0, conv='bug', review=7)    # ...the card's own send (channels.record_sent)
    s.put_sent_verdict(copy, 'bug', False, True, 'confirm the deploy', None, 'test')
    assert [(r['OpenedBy'], r['Mid']) for r in owed.rows(s, kind=('promise', 'card'))] == [('card', copy)]
    s.deliver_promise(copy, copy + 1)                                          # ...so the mail the reading says delivers it closes it
    assert owed.rows(s, kind=('promise', 'card')) == []




# ── a report that repeats ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_same_report_failing_again_names_the_earlier_ones_and_their_hub_note():
    s = _store(); ids = []
    for run in (4511, 4512, 4513):
        t = _task(s, f'Nightly import failed - run {run}')
        s.add_message({'TaskId': t, 'ExternalId': f'r{run}', 'ConversationId': f'r{run}', 'Channel': 'email', 'FromName': 'Ledger reports',
                       'FromEmail': 'reports@vendor.example', 'Subject': f'Nightly import failed - run {run}', 'SentAt': _ago(hours=run - 4500), 'BodyText': 'x'})
        ids.append(t)
    s.lore_put({'Topic': 'imports', 'Title': 'The nightly import fails when the SFTP key rotates', 'Body': 'Re-pin the key.', 'TaskId': ids[0]}, 'agent')
    line = context.alike_work(s, ids[2])
    assert line.startswith('2 like this in 30 days') and f'TQ-{ids[1]:04d}' in line and 'the SFTP key rotates' in line
    assert '## Work like this before' in context.build(s, ids[2], general=True)
    assert context.alike_work(s, ids[0]).startswith('2 like this')            # ...the shape, not the order
    other = _task(s, 'Lunch')
    s.add_message({'TaskId': other, 'ExternalId': 'l', 'ConversationId': 'l', 'Channel': 'email', 'FromEmail': ERIN, 'Subject': 'Lunch?', 'SentAt': _ago(hours=1)})
    assert context.alike_work(s, other) == ''
    assert owed.scores(s)['repeats'][0] == 2


# ── a restart in the middle ───────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_restart_keeps_what_is_owed_and_its_check_back(tmp_path):
    db = str(tmp_path / 'taskuary.db')
    s = _store(SQLiteStore(db)); tid = _task(s, 'Rota for Erin')
    _ask(s, tid, ERIN, 'Erin Blake', 'Can you send the rota?', 50)
    mid = _mine(s, tid, [RAY], 'Ray - can you check the rota first?', 48)
    s.put_sent_verdict(mid, 'rota', False, True, 'send Ray the checked rota', _day(1), 'test')
    s.close()
    s = SQLiteStore(db)                                                          # ...the app opened again
    assert sorted((r['OpenedBy'], r['Who']) for r in owed.rows(s)) == [('ask', ERIN), ('promise', RAY)]
    assert str(s.get_task(tid)['CheckBackAt'])[:10] == _day(1)
    _mine(s, tid, [ERIN], 'Here it is.', 1)
    assert [r['Who'] for r in owed.rows(s)] == [RAY]
    s.close()


# ── his control, and the one read-in ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_not_owed_is_one_press_on_the_opening_page():
    from fastapi.testclient import TestClient
    from taskuary import server
    s = _store(server.store); tid = _task(s)
    _ask(s, tid, 'omar@northwind.example', 'Omar Keller', 'Can you join the call?', 20, conv='call')
    c = TestClient(server.app)
    row = next(r for r in c.get('/api/owed').json()['rows'] if r['who'] == 'Omar Keller')
    assert c.post(f"/api/owed/{row['id']}/not-owed").json()['closed'] is True
    assert all(r['who'] != 'Omar Keller' for r in c.get('/api/owed').json()['rows'])
    assert c.post('/api/owed/999999/not-owed').status_code == 404


def test_nothing_of_the_past_is_read_in():
    """Was: the open asks of thirty days and LEARNED.md's promise lines were read into the ledger once. The owner's ruling (2026-12-13): no
    read-in of history - what is owed starts from what arrives, so an old line or an old mail opens nothing."""
    s = _store(); tid = _task(s)
    s.cx.execute("INSERT INTO learned_line (Key, Reader, Text, Status, UpdatedAt) VALUES ('p1', 'promises', 'Promised gail@northwind.example the Q3 deck', 'in_use', ?)", (_ago(days=25),))
    _ask(s, tid, ERIN, 'Erin Blake', 'Can you approve the rota?', 30)
    s._exec('DELETE FROM owed')                                                  # ...as a home from before the ledger has it
    assert owed.migrate(s) == 0 and owed.rows(s) == []


def test_a_promise_put_down_on_the_advisors_line_is_down_on_the_opening_page():
    from taskuary import assistant
    s = _store(); tid = _task(s, 'Rota for Erin')
    _ask(s, tid, ERIN, 'Erin Blake', 'Can you send the rota?', 50)
    mid = _mine(s, tid, [ERIN], "I'll send it today.", 48)
    s.put_sent_verdict(mid, 'rota', False, True, 'send the rota', _day(), 'test')
    iid = s.cx.execute("INSERT INTO idea (Key, Kind, Text, Status) VALUES ('promise:rota', 'promise', 'You told Erin you would send the rota', 'open')").lastrowid
    assert [r['kind'] for r in owed.opening(s)] == ['promised']
    assistant.act(s, iid, 'done')
    assert owed.opening(s) == [] and 'Promised' not in memory.of_task(s, tid)


# ── identity, never a match (design rule 1): an ask closes on evidence tied to THAT request ─────────────────────────────────────────────
def test_a_reply_on_one_task_leaves_the_same_senders_ask_on_another_open():
    "Erin asks on two tasks; his reply on the first answers it alone - the person is not the request."
    s = _store(); a, b = _task(s, 'Weekend rota'), _task(s, 'Budget sign-off')
    _ask(s, a, ERIN, 'Erin Blake', 'Can you approve the weekend rota?', 30, conv='rota')
    _ask(s, b, ERIN, 'Erin Blake', 'Can you sign off the budget?', 29, conv='budget')
    _mine(s, a, [ERIN], 'Approved.', 20, conv='rota')
    assert owed.rows(s, a) == [] and [r['What'] for r in owed.rows(s, b)] == ['Weekend rota']
    owed.sent_to(s, [ERIN], _ago(hours=10), 'rv404')                           # ...a send naming no request it answers closes nothing
    assert len(owed.rows(s, b)) == 1


def test_two_asks_in_one_thread_close_one_by_one_by_what_each_reply_answers():
    s = _store(); tid = _task(s)
    first = _ask(s, tid, ERIN, 'Erin Blake', 'Can you approve the weekend rota?', 30)
    second = _ask(s, tid, ERIN, 'Erin Blake', 'And can you book the van?', 29)
    _mine(s, tid, [ERIN], 'Thanks!', 25)                                       # ...names neither: ambiguous, both stay open
    assert [r['Mid'] for r in owed.rows(s, tid)] == [first, second]
    _mine(s, tid, [ERIN], 'Van booked.', 20, answers=second)                   # ...its In-Reply-To names the second
    assert [r['Mid'] for r in owed.rows(s, tid)] == [first]
    _mine(s, tid, [ERIN], 'Rota approved too.', 10)                            # ...now the one open ask of hers on the thread
    assert owed.rows(s, tid) == []


def test_a_delayed_sent_copy_closes_only_the_ask_it_answers():
    "His reply is stored before the ask it answers is read in (reverse arrival order): it answers that ask, and no other of the same sender."
    s = _store(); a, b = _task(s, 'Weekend rota'), _task(s, 'Budget sign-off')
    _mine(s, a, [ERIN], 'Here is the rota.', 5, conv='rota')                   # ...a reply on another thread, stored first
    _ask(s, b, ERIN, 'Erin Blake', 'Can you sign off the budget?', 20, conv='budget')
    assert [r['What'] for r in owed.rows(s, b)] == ['Weekend rota']
    late = _ask(s, a, ERIN, 'Erin Blake', 'Can you send the rota?', 30, conv='rota')
    assert owed.rows(s, a) == [] and owed.get(s, owed.rows(s, a, open_=False)[0]['OwedId'])['Mid'] == late
    s.add_message({'TaskId': b, 'ExternalId': 'late-copy', 'ConversationId': 'budget-fwd', 'Channel': 'email', 'FromEmail': ME, 'Status': 'context',
                   'RecipientsJson': json.dumps({'to': [ERIN]}), 'SentAt': _ago(hours=1), 'BodyText': 'Signed.',
                   'MailMetaJson': json.dumps({'refs': [json.loads(s.get_message(owed.rows(s, b)[0]['Mid'])['MailMetaJson'])['mid']]})})
    assert owed.rows(s, b) == []                                               # ...a copy whose In-Reply-To names it, on any thread


def test_a_draft_a_failed_send_and_taskuarys_own_lines_close_nothing():
    s = _store(); tid = _task(s)
    _ask(s, tid, ERIN, 'Erin Blake', 'Can you approve the weekend rota?', 30)
    for ch in ('assistant', 'report', 'own'):                                    # ...a line only inside Taskuary, on the ask's own thread
        s.add_message({'TaskId': tid, 'ExternalId': f'in-{ch}', 'ConversationId': 'rota', 'Channel': ch, 'FromEmail': ME, 'Status': 'context',
                       'SentAt': _ago(hours=2), 'BodyText': 'Drafted an approval for you.'})
    s.add_review({'TaskId': tid, 'MessageId': owed.rows(s)[0]['Mid'], 'DraftText': 'Approved.', 'Status': 'pending'})
    assert len(owed.rows(s, tid)) == 1                                           # ...a draft waiting for his press is no answer
    _ask(s, tid, 'gail@northwind.example', 'Gail Moreno', 'Can you add me?', 5, channel='report', conv='r')
    assert [r['Who'] for r in owed.rows(s)] == [ERIN]                           # ...and Taskuary's own voices open nothing


def test_a_cards_send_answers_the_message_it_answers():
    s = _store(); tid = _task(s)
    first = _ask(s, tid, ERIN, 'Erin Blake', 'Can you approve the weekend rota?', 30)
    second = _ask(s, tid, ERIN, 'Erin Blake', 'And can you book the van?', 29)
    rv = s.add_review({'TaskId': tid, 'MessageId': second, 'DraftText': 'Van booked.', 'Status': 'sent'})
    owed.sent_to(s, [ERIN], _ago(hours=1), f'rv{rv}')
    assert [r['Mid'] for r in owed.rows(s, tid)] == [first] and owed.get(s, owed.rows(s, open_=False)[1]['OwedId'])['ClosedBy'] == f'rv{rv}'


def test_two_different_promises_to_one_person_on_one_day_are_two():
    "A card's promise and another letter of his the same day: the copy of the card's send is the card's (its review), any other is its own."
    s = _store(); tid = _task(s, 'Export button fails')
    bug = _ask(s, tid, ERIN, 'Erin Blake', 'The export button fails.', 30, conv='bug')
    asks.watch_reply(s, {'TaskId': tid, 'MessageId': bug, 'ReviewId': 7}, 'Pending deployment - I will confirm.',
                     llm=brain({'Pending': {'promise': True, 'what': 'confirm the deploy'}}), bg=False)
    other = _mine(s, tid, [ERIN], "I'll also send you the invoice copy.", 0, conv='bug')
    s.put_sent_verdict(other, 'bug', False, True, 'send the invoice copy', None, 'test')
    assert sorted((r['OpenedBy'], r['What']) for r in owed.rows(s, kind=('promise', 'card'))) == [('card', 'confirm the deploy'), ('promise', 'send the invoice copy')]


def test_addressless_answer_uses_the_shared_chat_registry(monkeypatch):
    from taskuary import routing
    s = _store()
    tid = _task(s)
    _ask(s, tid, ERIN, 'Erin', 'Confirm the seat count', 24, channel='teams')
    m = dict(Channel='fixture_chat', TaskId=tid, ConversationId='rota', SentAt=_ago(hours=1))
    assert not owed._answers(s, m)
    monkeypatch.setattr(routing, 'CHAT_CHANNELS', routing.CHAT_CHANNELS | {'fixture_chat'})
    assert len(owed._answers(s, m)) == 1
    assert not owed._answers(s, dict(m, Channel='email'))


# ── a promise due the same day ────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_promise_due_today_made_after_the_mornings_check_still_gets_its_check_back():
    """Fable's review, 2026-12-14: an agent promised Ray it would book the room "today"; made after 07:00, its day read as gone, the check-back
    was refused, the refusal swallowed - the task came to rest with a promise and nothing next. It is checked later that day."""
    s = _store(); tid = _task(s, 'Room for Thursday')
    oid = owed.promised(s, 'promise', RAY, 'Ray Colton', 'book the room', 'card:1', tid=tid, due=_day(0))
    at = str(s.get_task(tid)['CheckBackAt'] or '')
    assert oid and at > _ago(minutes=0) and at[:10] in (_day(0), _day(1)), at       # ...later today (past 11pm, within the hour)
