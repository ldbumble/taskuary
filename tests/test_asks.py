"""The assistant remembers what you asked, and says when it moves (spec 2026-10-05-assistant-remembers-asks-design.md).

An ask is a task marked with where you asked. Its state is its rail lane; a move into a lane that needs you, or its end,
is said once at that door - the phone only when you asked from it or the walk is handed there.
"""
from unittest import mock

import pytest

from taskuary import asks, concierge, outbound, remote_assistant, slots
from tests.test_close_slots import SENT, mail_task
from taskuary.store import MemoryStore


@pytest.fixture
def s():
    # the owner is talking in both phone chats these tests use: a line may reach them (remote_assistant.in_session) - the
    # tests at the foot hang up and see it held
    v = MemoryStore()
    for chat in ('c1@example.com', 'c2@example.com'): remote_assistant.owner_spoke(v, 'whatsapp', chat)
    yield v; v.close()


def made(s, text='Check the four tabs', **k):
    with mock.patch('taskuary.concierge._handoff_brief', side_effect=lambda st, tid, job: job), \
         mock.patch('taskuary.concierge._handoff_title', return_value=text):
        return concierge.setup_task(s, text, 'owner', kind='general', agent_job=True, **k)['taskId']


# ── the mark ─────────────────────────────────────────────────────────────────────────────
def test_a_chat_ask_on_the_desktop_is_marked_desktop(s):
    assert s.get_task(made(s))['AskedVia'] == 'desktop'


def test_an_ask_from_the_phone_is_marked_with_its_chat(s):
    remote_assistant._ASKING.chat = {'channel': 'whatsapp', 'chat': 'c1@example.com', 'connector_id': 3}
    try: tid = made(s)
    finally: remote_assistant._ASKING.chat = None
    assert s.get_task(tid)['AskedVia'] == 'whatsapp:c1@example.com' and asks.of(s.get_task(tid)) == 'whatsapp:c1@example.com'


def test_a_task_made_with_new_is_marked_desktop(s):
    from fastapi.testclient import TestClient
    from taskuary import server
    with mock.patch.object(server, 'store', s):
        tid = TestClient(server.app).post('/api/tasks', json={'Title': 'Pull the August numbers'}).json()['taskId']
    assert s.get_task(tid)['AskedVia'] == 'desktop'


def test_triage_work_is_not_an_ask_and_the_mark_survives_an_update(s):
    mail = s.create_task({'Title': 'From mail', 'Kind': 'task', 'Source': 'email'}, 'triage')
    assert asks.of(s.get_task(mail)) is None
    tid = made(s); s.update_task(tid, {'Priority': 'high'}, 'owner')
    assert s.get_task(tid)['AskedVia'] == 'desktop'


# ── where an ask stands: its rail lane, in the rail's words ──────────────────────────────
def rail(*items):
    return mock.patch('taskuary.asks._rail', return_value=list(items))


def test_the_state_is_the_rail_lane_and_its_sentence(s):
    tid = made(s)
    with rail({'tid': tid, 'lane': 'blocked', 'why': 'the agent asked you: which branch?'}):
        assert asks.state(s, tid) == ('blocked', 'the agent asked you: which branch?')


def test_an_approve_lane_with_emails_says_how_many(s):
    from taskuary import slots
    tid = made(s); slots.add(s, tid, [{'to': 'paula@northwind.example'}, {'to': 'ray@northwind.example'}], 'owner')
    slots.draft(s, tid, 'Tab 1 is fine.', to='paula@northwind.example')
    with rail({'tid': tid, 'lane': 'approve', 'why': '1 email drafted for you to send'}):
        lane, says = asks.state(s, tid)
    assert lane == 'approve' and '1 of 2 emails drafted' in says


def test_a_closed_ask_is_finished_with_the_agents_summary(s):
    tid = made(s); s.add_comment(tid, 'coding', 'agent', 'AGENT REPORT\nSummary: checked all four tabs, two hold items.')
    s.update_task(tid, {'Status': 'done'}, 'coding')
    with rail():
        lane, says = asks.state(s, tid)
    assert lane == 'finished' and 'two hold items' in says


def test_off_the_rail_and_open_is_quiet(s):
    tid = made(s)
    with rail(): assert asks.state(s, tid)[0] == 'quiet'


def test_an_agent_touched_it_or_not(s):
    tid = made(s); todo = s.create_task({'Title': 'Call the bank', 'AskedVia': 'desktop'}, 'owner')
    assert asks.agent_touched(s, tid) and not asks.agent_touched(s, todo)


def test_the_real_rail_reads_approve_for_drafted_emails(s):
    from taskuary import funnel, slots
    tid = made(s); slots.add(s, tid, [{'to': 'paula@northwind.example'}], 'owner')
    slots.draft(s, tid, 'Tab 1 is fine.', to='paula@northwind.example'); funnel.invalidate()
    with mock.patch('taskuary.terminal.live_sessions', return_value=[]):
        assert asks.state(s, tid)[0] == 'approve'


def test_the_watcher_reads_the_tasks_stored_state_and_never_builds_the_rail(s):
    """The owner's live app, 2026-12-09: the asks watcher built the whole rail on every write to an asked task and again on each sweep - ~15% of
    the app's work while an agent ran. A check reads the task's own state; the rail is never built for it."""
    from taskuary import funnel, processing_unread
    tid = made(s); slots.add(s, tid, [{'to': 'paula@northwind.example'}], 'owner')
    slots.draft(s, tid, 'Tab 1 is fine.', to='paula@northwind.example')
    with mock.patch.object(funnel, 'pile', side_effect=AssertionError('the rail was built')),          mock.patch.object(processing_unread, 'build', side_effect=AssertionError('the rail was built')),          mock.patch('taskuary.terminal.live_sessions', return_value=[]):
        lane, _ = asks.state(s, tid); asks.check(s, tid); asks.sweep(s)
    assert lane == 'approve'


# ── saying it moved: once, at its door ───────────────────────────────────────────────────
from taskuary import general


def dock_lines(s):
    dock = general.dock_task(s, 'owner')[0]['TaskId']
    return [c['Body'] for c in s.list_comments(dock) if 'TQ-' in str(c.get('Body') or '')]


def at(s, tid, lane, why='x'):
    return rail({'tid': tid, 'lane': lane, 'why': why})


def test_a_lane_move_is_told_once_and_never_piled_into_the_desktop_chat(s):
    # the rail and the task's card say it; the lines piled under the task being worked (the owner, 2026-10-06)
    tid = made(s)
    with at(s, tid, 'blocked', 'the agent asked you: which tab first?'):
        line = asks.check(s, tid); again = asks.check(s, tid)
    assert line and 'which tab first?' in line and again is None
    assert dock_lines(s) == [] and s.get_task(tid)['AskedTold'] == 'blocked'


def test_working_is_never_said_but_is_remembered(s):
    tid = made(s)
    with at(s, tid, 'working'): assert asks.check(s, tid) is None
    assert dock_lines(s) == [] and s.get_task(tid)['AskedTold'] == 'working'
    with at(s, tid, 'approve', '2 of 4 emails drafted, waiting on your yes'): assert asks.check(s, tid)


def test_finishing_is_said_with_the_summary(s):
    tid = made(s); s.add_comment(tid, 'coding', 'agent', 'AGENT REPORT\nSummary: all four tabs checked.')
    s.update_task(tid, {'Status': 'done'}, 'coding')
    with at(s, tid, 'working'): line = asks.check(s, tid)
    assert line and 'all four tabs checked' in line


def test_a_restart_does_not_repeat_what_was_told(s):
    tid = made(s)
    with at(s, tid, 'blocked'): asks.check(s, tid)
    asks._Q['pending'].clear()                                       # nothing in memory survives a restart...
    with at(s, tid, 'blocked'): assert asks.check(s, tid) is None    # ...and nothing needed to


def test_mail_born_work_and_a_to_do_never_speak(s):
    mail = s.create_task({'Title': 'From mail', 'Kind': 'task', 'Source': 'email'}, 'triage')
    todo = s.create_task({'Title': 'Call the bank', 'AskedVia': 'desktop'}, 'owner')
    with rail({'tid': mail, 'lane': 'blocked', 'why': 'x'}, {'tid': todo, 'lane': 'blocked', 'why': 'x'}):
        assert asks.check(s, mail) is None and asks.check(s, todo) is None


PHONE = {'channel': 'whatsapp', 'chat': 'c1@example.com', 'connector_id': 3}


def phone_ask(s):
    remote_assistant._ASKING.chat = PHONE
    try: return made(s)
    finally: remote_assistant._ASKING.chat = None


def test_a_phone_ask_answers_on_the_phone_when_the_chat_is_quiet(s):
    tid = phone_ask(s)
    with at(s, tid, 'approve', 'a draft waits'), mock.patch.object(remote_assistant, 'quiet', return_value=True), \
         mock.patch.object(remote_assistant, 'connector_for_chat', return_value={'ConnectorId': 3}), \
         mock.patch.object(remote_assistant, 'send') as send:
        assert asks.check(s, tid)
    assert send.call_args[0][1:3] == ('whatsapp', 'c1@example.com') and s.get_task(tid)['AskedTold'] == 'approve'


def test_a_busy_phone_chat_is_retried_not_lost(s):
    tid = phone_ask(s)
    with at(s, tid, 'approve'), mock.patch.object(remote_assistant, 'quiet', return_value=False), \
         mock.patch.object(remote_assistant, 'connector_for_chat', return_value={'ConnectorId': 3}), \
         mock.patch.object(remote_assistant, 'send') as send:
        assert asks.check(s, tid) is None
    assert not send.called and not s.get_task(tid)['AskedTold']


def test_a_desktop_ask_goes_to_the_phone_while_the_walk_is_handed_there(s):
    tid = made(s)
    with at(s, tid, 'blocked'), mock.patch.object(remote_assistant, 'handoff', return_value=dict(PHONE, at='now')), \
         mock.patch.object(remote_assistant, 'connector_for_chat', return_value={'ConnectorId': 3}), \
         mock.patch.object(remote_assistant, 'quiet', return_value=True), mock.patch.object(remote_assistant, 'send') as send:
        asks.check(s, tid)
    assert send.called and dock_lines(s) and all('TQ-' in l for l in dock_lines(s))


def test_notice_is_nothing_until_the_watcher_runs_and_then_dedupes(s):
    tid = made(s)
    asks._Q['on'] = False; asks._Q['pending'].clear(); asks.notice(s, tid)
    assert not asks._Q['pending']
    asks._Q['on'] = True
    try:
        for _ in range(50): asks.notice(s, tid)
        with mock.patch.object(asks, 'check') as check: asks.drain()
        assert check.call_count == 1
    finally: asks._Q['on'] = False; asks._Q['pending'].clear()


def test_a_task_write_queues_the_task_and_the_checks_own_writes_do_not_loop(s):
    tid = made(s)
    asks._Q['on'] = True
    try:
        s.update_task(tid, {'Priority': 'high'}, 'owner')
        assert tid in asks._Q['pending']
        with at(s, tid, 'blocked'): asks.drain()
        assert tid not in asks._Q['pending']                  # saying it (the dock comment, the told mark) queued nothing
    finally: asks._Q['on'] = False; asks._Q['pending'].clear()


def test_a_phone_ask_whose_connection_is_gone_falls_back_to_the_desktop(s):
    tid = phone_ask(s)
    with at(s, tid, 'approve'), mock.patch.object(remote_assistant, 'send') as send:
        assert asks.check(s, tid)
    assert not send.called and dock_lines(s) == []          # the desktop has the rail and the card - no line piled under them


def test_the_sweep_checks_only_open_asks(s):
    tid, mail = made(s), s.create_task({'Title': 'From mail', 'Source': 'email'}, 'triage')
    with mock.patch.object(asks, 'check') as check: asks.sweep(s)
    assert [c[0][1] for c in check.call_args_list] == [tid]


# ── the assistant knows your asks ────────────────────────────────────────────────────────
def test_the_block_lists_open_asks_with_ref_door_and_state(s):
    a = made(s, 'Check the four tabs'); b = phone_ask(s)
    out = asks.block(s, [{'tid': a, 'lane': 'working', 'why': 'the agent is on it'}, {'tid': b, 'lane': 'approve', 'why': 'a draft waits'}])
    lines = out.splitlines()
    assert lines[0] == 'YOUR OPEN ASKS' and 'TQ-0002' in lines[1] and 'WhatsApp' in lines[1] and 'a draft waits' in lines[1]
    assert 'TQ-0001' in lines[2] and 'the agent is on it' in lines[2]


def test_the_block_is_capped_and_short(s):
    tids = [made(s, f'Ask number {n} about the quarterly numbers for the region') for n in range(20)]
    out = asks.block(s, [{'tid': t, 'lane': 'working', 'why': 'the agent is on it'} for t in tids])
    assert len(out.splitlines()) == 1 + asks.BLOCK_CAP and len(out) < 900


def test_a_finished_ask_leaves_the_block_once_it_is_off_the_rail(s):
    tid = made(s); s.update_task(tid, {'Status': 'done'}, 'coding')
    assert 'TQ-0001' in asks.block(s, [{'tid': tid, 'lane': 'saved', 'why': 'finished'}])
    assert asks.block(s, []) == ''


def test_no_asks_no_block(s):
    assert asks.block(s, []) == ''


def test_the_look_up_lists_older_and_finished_asks(s):
    from taskuary import lookups
    a = made(s, 'Check the four tabs'); b = made(s, 'Research vendor pricing'); s.update_task(a, {'Status': 'done'}, 'coding')
    with rail():
        both, open_ = lookups.read(s, 'asks.list', {'status': 'all'}), lookups.read(s, 'asks.list', {})
    assert 'Check the four tabs' in both and 'Research vendor pricing' in both
    assert 'Check the four tabs' not in open_


def test_every_turn_carries_the_block(s):
    seen = []
    with mock.patch.object(asks, 'block', return_value='YOUR OPEN ASKS\n- TQ-0009 Check the tabs - a draft waits'):
        concierge.say(s, "where's the tab check?", llm=lambda sys, user, **k: seen.append(user) or 'Waiting on your yes.')
    assert seen and 'YOUR OPEN ASKS' in seen[0]


# ── the Advisor never repeats what a task just said ──────────────────────────────────────
import json
from datetime import datetime, timedelta


def hours_ago(h): return (datetime.now() - timedelta(hours=h)).isoformat(' ', 'seconds')


def cand(tid=None, mid=None, conv='conv-1', kind='followup'):
    return {'key': f'{kind}:{conv}', 'kind': kind, 'facts': 'x', 'text': 'follow up?', 'action': {'type': kind, 'mid': mid, 'tid': tid}}


def test_a_candidate_on_a_task_told_an_hour_ago_is_dropped_and_25h_later_comes_back(s):
    tid = made(s); s.update_task(tid, {'Status': 'done'}, 'coding')       # closed: only the window holds it back now
    s._exec('UPDATE task SET AskedTold=?, AskedToldAt=?, ClosedAt=? WHERE TaskId=?', ('finished', hours_ago(1), hours_ago(30), tid))
    assert asks.not_just_said(s, [cand(tid=tid)], 24) == []
    s._exec('UPDATE task SET AskedToldAt=? WHERE TaskId=?', (hours_ago(25), tid))
    assert len(asks.not_just_said(s, [cand(tid=tid)], 24)) == 1


def test_a_candidate_whose_person_just_got_an_email_from_a_task_is_dropped(s):
    tid = made(s)
    mid = s.add_message({'ExternalId': 'in-p', 'ConversationId': 'conv-p', 'Channel': 'email', 'SourceName': 'alex@northwind.example',
                         'FromName': 'Paula Vance', 'FromEmail': 'paula@northwind.example', 'Subject': 'Tabs', 'BodyText': 'Any news?',
                         'SentAt': hours_ago(30), 'Status': 'routed'})
    rid = s.add_review({'TaskId': tid, 'Kind': 'slot', 'Status': 'approved', 'DraftText': 'Tab 1 is fine.',
                        'Deliver': json.dumps({'channel': 'email', 'to': ['paula@northwind.example'], 'subject': 'Tab 1'})})
    s._exec("UPDATE review SET DeliveryState='sent', DecidedAt=? WHERE ReviewId=?", (hours_ago(1), rid))
    assert asks.not_just_said(s, [cand(mid=mid, conv='conv-p')], 24) == []


def test_an_untouched_candidate_comes_through(s):
    assert len(asks.not_just_said(s, [cand(conv='conv-z')], 24)) == 1


def test_the_advisor_drops_them_before_the_model_sees_them(s):
    from taskuary import assistant
    tid = made(s)
    with mock.patch.object(assistant, '_asks_and_promises', return_value=[cand(tid=tid), cand(conv='conv-z')]):
        out = assistant.candidates(s, {'producers': (), 'cold_d': 3, 'followup_h': 24})
    assert [c['key'] for c in out] == ['followup:conv-z']


def test_already_said_carries_what_tasks_told_the_owner(s):
    from taskuary import assistantblocks
    tid = made(s, 'Check the four tabs'); s._exec('UPDATE task SET AskedTold=?, AskedToldAt=? WHERE TaskId=?', ('approve', hours_ago(2), tid))
    text, _ = assistantblocks._already_said(s, {})
    assert 'Check the four tabs' in text and 'TQ-0001' in text


# ── final review: the turn stays cheap, the block stays honest ───────────────────────────
def test_a_turn_with_no_asks_never_builds_the_rail(s):
    with mock.patch.object(asks, '_rail', side_effect=AssertionError('built the rail')), \
         mock.patch('taskuary.funnel.pile', side_effect=AssertionError('built the pile')):
        assert asks.block(s, []) == ''


def test_the_block_reads_the_rail_it_is_given_and_never_rebuilds(s):
    tid = made(s)
    with mock.patch('taskuary.funnel.pile', side_effect=AssertionError('rebuilt')), \
         mock.patch('taskuary.funnel.full_items', return_value=None):
        out = asks.block(s, [{'tid': tid, 'lane': 'working', 'why': 'the agent is on it'}])
    assert 'the agent is on it' in out


def test_a_finished_ask_leaves_the_block_once_seen_even_if_the_full_build_keeps_it(s):
    tid = made(s); s.update_task(tid, {'Status': 'done'}, 'coding')
    with mock.patch('taskuary.funnel.full_items', return_value=[{'tid': tid, 'lane': 'saved', 'why': 'finished'}]):
        assert asks.block(s, []) == ''                                   # read: off the unread rail
        assert 'TQ-0001' in asks.block(s, [{'tid': tid, 'lane': 'saved', 'why': 'finished'}])


def test_a_failing_block_never_breaks_the_turn(s):
    seen = []
    with mock.patch.object(asks, 'block', side_effect=RuntimeError('boom')):
        concierge.say(s, 'anything new?', llm=lambda sys, user, **k: seen.append(user) or 'Nothing new.')
    assert seen and 'YOUR OPEN ASKS' not in seen[0]


def test_the_block_stays_under_600_characters(s):
    tids = [made(s, f'Ask number {n} about the quarterly numbers for the northern region and the budget') for n in range(20)]
    out = asks.block(s, [{'tid': t, 'lane': 'working', 'why': 'the agent is on it'} for t in tids])
    assert len(out) < 600


def test_a_saved_session_is_said(s):
    tid = made(s)
    with at(s, tid, 'saved', 'finished, kept open for you'): assert asks.check(s, tid)


def test_the_owners_own_close_is_not_said_back(s):
    tid = made(s); s.update_task(tid, {'Status': 'done'}, 'owner')
    with rail(): assert asks.check(s, tid) is None
    assert s.get_task(tid)['AskedTold'] == 'finished'


def test_a_phone_ask_whose_connection_is_gone_goes_to_the_handed_walk(s):
    tid = phone_ask(s)
    other = {'channel': 'whatsapp', 'chat': 'c2@example.com', 'connector_id': 4, 'at': 'now'}
    with at(s, tid, 'approve'), mock.patch.object(remote_assistant, 'handoff', return_value=other), \
         mock.patch.object(remote_assistant, 'connector_for_chat', side_effect=lambda st, ch, chat, *a: {'ConnectorId': 4} if chat == 'c2@example.com' else None), \
         mock.patch.object(remote_assistant, 'quiet', return_value=True), mock.patch.object(remote_assistant, 'send') as send:
        asks.check(s, tid)
    assert send.call_args[0][2] == 'c2@example.com'


def test_the_desktop_chat_hears_nothing_in_the_background(s):
    # a reply, a due day, a nudge: the rail, the task's note and the Advisor say it - a line here landed above the morning card
    tid = made(s)
    assert asks._say(s, s.get_task(tid), 'TQ-0001 is back on your rail.', via='desktop') and dock_lines(s) == []


def test_the_advisor_skips_threads_tied_to_an_open_ask(s):
    tid = made(s)
    mid = s.add_message({'TaskId': tid, 'ExternalId': 'in-o', 'ConversationId': 'conv-o', 'Channel': 'email', 'SourceName': 'alex@northwind.example',
                         'FromName': 'Ray Colton', 'FromEmail': 'ray@northwind.example', 'Subject': 'Tabs', 'BodyText': 'x',
                         'SentAt': hours_ago(72), 'Status': 'routed'})
    assert asks.not_just_said(s, [cand(mid=mid, conv='conv-o')], 24) == []


def test_told_lines_carry_the_agents_summary(s):
    tid = made(s, 'Check the four tabs'); s.add_comment(tid, 'coding', 'agent', 'AGENT REPORT\nSummary: two tabs hold items.')
    s.update_task(tid, {'Status': 'done'}, 'coding')
    s._exec('UPDATE task SET AskedTold=?, AskedToldAt=? WHERE TaskId=?', ('finished', hours_ago(2), tid))
    assert 'two tabs hold items' in asks.told_lines(s)


# ── starting an agent on an existing task makes it your ask (2026-10-05) ─────────────────
def api_on(s):
    from fastapi.testclient import TestClient
    from taskuary import server
    return TestClient(server.app), mock.patch.object(server, 'store', s)


def mail_born(s): return s.create_task({'Title': 'Fix the August export', 'Kind': 'coding', 'Source': 'email'}, 'triage')


def test_starting_an_agent_from_the_desktop_marks_the_task(s):
    tid = mail_born(s); c, p = api_on(s)
    with p, mock.patch('taskuary.server._dispatch_task_to_its_agent', return_value={'ok': True}):
        c.post(f'/api/tasks/{tid}/dispatch', json={'kind': 'coding'})
    assert s.get_task(tid)['AskedVia'] == 'desktop'


def test_starting_an_agent_from_the_phone_marks_it_with_that_chat(s):
    from taskuary import server
    tid = mail_born(s)
    remote_assistant._ASKING.chat = PHONE
    try:
        with mock.patch.object(server, 'store', s), mock.patch('taskuary.server._dispatch_task_to_its_agent', return_value={'ok': True}):
            server.dispatch_task(tid, server.DispatchBody(kind='coding'), mock.Mock())
    finally: remote_assistant._ASKING.chat = None
    assert s.get_task(tid)['AskedVia'] == 'whatsapp:c1@example.com'


def test_continuing_a_session_marks_it_too(s):
    tid = mail_born(s); c, p = api_on(s)
    with p, mock.patch('taskuary.asks.mark', wraps=asks.mark) as mark:
        try: c.post(f'/api/tasks/{tid}/continue-work', json={})
        except Exception: pass
    assert mark.called and s.get_task(tid)['AskedVia'] == 'desktop'


def test_a_task_already_asked_keeps_its_door(s):
    tid = phone_ask(s); c, p = api_on(s)
    with p, mock.patch('taskuary.server._dispatch_task_to_its_agent', return_value={'ok': True}):
        c.post(f'/api/tasks/{tid}/dispatch', json={'kind': 'coding'})
    assert s.get_task(tid)['AskedVia'] == 'whatsapp:c1@example.com'


# ── 1a: watching a task nobody is working on ─────────────────────────────────────────────
def inbound(s, tid, who='Paula Vance', email='paula@northwind.example', body='Tab 3 is sorted now.', n=1):
    return s.add_message({'TaskId': tid, 'ExternalId': f'w-{tid}-{n}', 'ConversationId': f'wc-{tid}', 'Channel': 'email',
                          'SourceName': 'alex@northwind.example', 'FromName': who, 'FromEmail': email, 'Subject': 'Tabs',
                          'BodyText': body, 'SentAt': f'2026-10-05 1{n}:00:00', 'Status': 'routed', 'Direction': 'in'})


def test_tell_me_when_someone_replies_on_a_mail_task(s):
    tid = mail_born(s); inbound(s, tid, body='Can you check tab 3?', n=1)
    remote_assistant._ASKING.chat = PHONE
    try: asks.watch_task(s, tid, 'reply')
    finally: remote_assistant._ASKING.chat = None
    with rail(): assert asks.check(s, tid) is None                     # what was there before the watch is not news
    inbound(s, tid, n=2)
    with rail(), mock.patch.object(remote_assistant, 'connector_for_chat', return_value={'ConnectorId': 3}), \
         mock.patch.object(remote_assistant, 'quiet', return_value=True), mock.patch.object(remote_assistant, 'send') as send:
        line = asks.check(s, tid)
    assert line and 'Paula Vance' in line and 'Tab 3 is sorted now.' in line and send.call_args[0][2] == 'c1@example.com'
    with rail(): assert asks.check(s, tid) is None                     # said once


def test_tell_me_when_it_is_done_speaks_without_an_agent(s):
    tid = mail_born(s); asks.watch_task(s, tid, 'done')
    s.update_task(tid, {'Status': 'done'}, 'Gail Moreno')
    with rail(): line = asks.check(s, tid)
    assert line and 'done' in line


def test_a_done_watch_ignores_replies_and_off_stops_it(s):
    tid = mail_born(s); asks.watch_task(s, tid, 'done'); inbound(s, tid, n=2)
    with rail(): assert asks.check(s, tid) is None
    asks.watch_task(s, tid, 'off'); s.update_task(tid, {'Status': 'done'}, 'Gail Moreno')
    with rail(): assert asks.check(s, tid) is None


def test_the_assistant_can_set_a_watch(s):
    tid = mail_born(s); c, p = api_on(s)
    with p:
        pr = c.post('/api/operations', json={'kind': 'task.watch', 'target': tid, 'params': {'what': 'reply'}}).json()
        r = c.post(f"/api/operations/{pr['id']}/execute", json={'version': pr['version']}).json()
    assert r['status'] != 'error' and s.get_task(tid)['AskedWatch'] == 'reply' and s.get_task(tid)['AskedVia'] == 'desktop'


# ── 1b: a reminder reaches you ───────────────────────────────────────────────────────────
# relative, so the day set is always ahead of the clock
AT = datetime.combine(datetime.now().date()+timedelta(days=3), datetime.min.time()).replace(hour=8)
DAY = AT.strftime('%Y-%m-%d')


def test_a_reminder_set_on_the_phone_is_said_on_the_phone_when_due(s):
    from taskuary import remind
    tid = mail_born(s)
    remote_assistant._ASKING.chat = PHONE
    try: remind.set_reminder(s, tid, DAY, 'owner')
    finally: remote_assistant._ASKING.chat = None
    with mock.patch.object(remote_assistant, 'connector_for_chat', return_value={'ConnectorId': 3}), \
         mock.patch.object(remote_assistant, 'quiet', return_value=True), mock.patch.object(remote_assistant, 'send') as send:
        remind.due(s, AT)
    assert send.called and 'Reminder' in send.call_args[0][3] and 'TQ-0001' in send.call_args[0][3]


def test_a_reminder_set_on_the_desktop_is_no_chat_line(s):
    from taskuary import remind
    tid = mail_born(s); remind.set_reminder(s, tid, DAY, 'owner')
    remind.due(s, AT)
    assert not any('Reminder' in l for l in dock_lines(s)) and not s.get_task(tid)['RemindOwed']


def test_a_reminder_for_a_busy_phone_chat_is_kept_for_the_next_look(s):
    from taskuary import remind
    tid = mail_born(s)
    remote_assistant._ASKING.chat = PHONE
    try: remind.set_reminder(s, tid, DAY, 'owner')
    finally: remote_assistant._ASKING.chat = None
    with mock.patch.object(remote_assistant, 'connector_for_chat', return_value={'ConnectorId': 3}), \
         mock.patch.object(remote_assistant, 'quiet', return_value=False), mock.patch.object(remote_assistant, 'send') as send:
        remind.due(s, AT)
    assert not send.called and s.get_task(tid)['RemindOwed']
    with mock.patch.object(remote_assistant, 'connector_for_chat', return_value={'ConnectorId': 3}), \
         mock.patch.object(remote_assistant, 'quiet', return_value=True), mock.patch.object(remote_assistant, 'send') as send:
        asks.sweep(s)
    assert send.called and not s.get_task(tid)['RemindOwed']


def test_a_reminder_that_cannot_be_said_never_breaks_the_sync(s):
    from taskuary import remind
    tid = mail_born(s); remind.set_reminder(s, tid, DAY, 'owner')
    with mock.patch.object(asks, 'remind_due', side_effect=RuntimeError('no door')):
        assert remind.due(s, AT) == 1
    assert not s.get_task(tid)['RemindAt']


def test_an_ask_closed_reopened_and_closed_again_is_said_again(s):
    tid = made(s)
    s.update_task(tid, {'Status': 'done'}, 'coding')
    with rail(): assert asks.check(s, tid)
    s.update_task(tid, {'Status': 'open'}, 'owner'); s.update_task(tid, {'Status': 'done'}, 'coding')
    s._exec("UPDATE task SET ClosedAt=? WHERE TaskId=?", ('2099-01-01 00:00:00', tid))   # closed after it was told
    with rail(): assert asks.check(s, tid)


# ── the phone shows what it asks a yes for, and the yes is a pick (2026-10-05) ───────────
LONG = 'Look at the GitHub issues in northwind/portal for the four tabs we have been working on and draft emails'


def three_emails(s):
    tid = made(s, LONG)
    slots.add(s, tid, [{'to': 'Ray Colton <ray@northwind.example>', 'about': 'Screening'},
                       {'to': 'paula@northwind.example', 'about': 'Center Documents'}, {'to': 'Omar Keller', 'about': 'AP Invoices'}], 'owner')
    a = slots.draft(s, tid, 'Hi Ray - Screening is waiting on the vendor file.', to='ray@northwind.example', subject='Screening')['review_id']
    b = slots.draft(s, tid, 'Hi Paula - Center Documents are all in.', to='paula@northwind.example', subject='Center Documents')['review_id']
    c = slots.draft(s, tid, 'Hi Omar - AP Invoices are blocked on two approvals.', to='Omar Keller', subject='AP Invoices')['review_id']
    return tid, a, b, c


# EVERY LETTER THAT WAITS, IN FULL (the owner, 2026-12-01: "dont' hide things from the user"): the phone offers what the desk draws - each
# letter that waits, with a Send where it has an address, and one Send for all that are ready
def test_the_phone_line_shows_every_email_that_waits_in_full(s):
    tid, a, b, c = three_emails(s)
    text, rows = asks.phone_text(s, s.get_task(tid), 'approve', '3 of 3 emails drafted, waiting on your yes')
    assert all(w in text for w in ('Screening is waiting on the vendor file.', 'Center Documents are all in.', 'blocked on two approvals.'))
    labels = [r[0] for r in rows]
    assert 'Send to Ray Colton' in labels and "Drop the one to Omar Keller" in labels and 'Send both ready ones' in labels, labels
    assert all(f'{n} · ' in text for n in range(1, len(rows) + 1))


def test_a_long_title_is_cut_in_the_line(s):
    tid, *_ = three_emails(s)
    text, _ = asks.phone_text(s, s.get_task(tid), 'approve', 'x')
    assert LONG not in text and LONG[:40] in text


def test_a_send_pick_sends_that_email_and_only_it(s):
    tid, a, b, c = three_emails(s)
    _, rows = asks.phone_text(s, s.get_task(tid), 'approve', 'x')
    act = dict(rows)['Send to Ray Colton']
    with mock.patch('taskuary.outbound.send_out', return_value=SENT) as sent, mock.patch.object(outbound, 'send_block', return_value=''), \
         mock.patch('taskuary.learning.learn_from'):
        said = remote_assistant.run_act(s, act, None)
    assert sent.call_count == 1 and sent.call_args[0][2] == ['ray@northwind.example'] and 'Sent' in said
    assert s.get_review(a)['Status'] == 'approved' and s.get_review(b)['Status'] == 'pending'


def test_an_email_changed_after_it_was_shown_is_not_sent(s):
    tid, a, b, c = three_emails(s)
    _, rows = asks.phone_text(s, s.get_task(tid), 'approve', 'x')
    slots.draft(s, tid, 'Hi Ray - rewritten after you looked.', to='ray@northwind.example', slot=slots.of_review(s.get_review(a)), replaces=True)
    with mock.patch('taskuary.outbound.send_out', return_value=SENT) as sent:
        said = remote_assistant.run_act(s, dict(rows)['Send to Ray Colton'], None)
    assert not sent.called and 'changed' in said


def test_a_drop_pick_drops_that_email(s):
    tid = made(s, LONG)
    slots.add(s, tid, [{'to': 'Omar Keller', 'about': 'AP Invoices'}, {'to': 'Ray Colton <ray@northwind.example>', 'about': 'Screening'}], 'owner')
    c = slots.draft(s, tid, 'Hi Omar - AP Invoices are blocked on two approvals.', to='Omar Keller', subject='AP Invoices')['review_id']
    a = slots.draft(s, tid, 'Hi Ray - Screening is waiting on the vendor file.', to='ray@northwind.example', subject='Screening')['review_id']
    text, rows = asks.phone_text(s, s.get_task(tid), 'approve', 'x')
    assert 'no address yet' in text and 'Send to Omar Keller' not in dict(rows)
    remote_assistant.run_act(s, dict(rows)['Drop the one to Omar Keller'], None)
    assert s.get_review(c)['Status'] == 'rejected' and s.get_review(a)['Status'] == 'pending'


def test_a_drafted_reply_is_shown_with_send(s):
    from taskuary import origin, senders
    tid, mid, reply = mail_task(s); s.update_task(tid, {'AskedVia': 'desktop'}, 'owner')
    senders.vouch(s, s.list_messages(tid))          # ...a stranger's task offers no Send until Trust (origin.hold)
    text, rows = asks.phone_text(s, s.get_task(tid), 'approve', 'a reply is drafted for you to send')
    assert 'The export has been repaired and tested.' in text and 'Send the reply' in dict(rows)


def test_the_phone_gets_the_full_text_and_its_picks(s):
    tid, a, b, c = three_emails(s)
    s.update_task(tid, {'AskedVia': 'whatsapp:c1@example.com'}, 'owner')
    with at(s, tid, 'approve', '3 of 3'), mock.patch.object(remote_assistant, 'connector_for_chat', return_value={'ConnectorId': 3}), \
         mock.patch.object(remote_assistant, 'quiet', return_value=True), mock.patch.object(remote_assistant, '_offer') as offer, \
         mock.patch.object(remote_assistant, 'send') as send:
        asks.check(s, tid)
    assert 'Screening is waiting on the vendor file.' in send.call_args[0][3] and offer.called


# A PICK FROM THE PHONE OF ONE ITS AGENT TOOK BACK (the stress round, 2026-11-18): "the one to paula@... was already closed_unsent" - the
# store's own word on his phone. The press that lost to an answer says it in words, one sentence for every road that refuses it
def test_a_phone_send_of_an_email_its_agent_took_back_says_so_in_words():
    from taskuary import asks, slots, verdicts
    from taskuary.store import MemoryStore
    s = MemoryStore(); tid = s.create_task({'Title': 'Q4 room', 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 'owner')
    rid = slots.draft(s, tid, 'Hi Paula', to='paula@northwind.example', subject='Q4')['review_id']
    assert verdicts.withdraw(s, tid, 'Paula is away', 'claude', which=str(rid))['ok']
    said = asks.send_picked(s, [[rid, None]])
    assert 'closed_unsent' not in said and 'already taken back unsent' in said
    out = verdicts.decide(s, s.get_review(rid), 'approve')
    assert out['already'] and out['send_error'] == 'this one was already taken back unsent by claude'
