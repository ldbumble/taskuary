"""Real phone cursor and WhatsApp polls, with transport and model replaced."""
from unittest.mock import patch

import pytest

from taskuary import concierge, general, messengers, railwalk, remote_assistant as ra
from tests.conftest import start_home
from tests.test_remote_assistant import JID, armed_store


@pytest.fixture
def phone():
    store, c = armed_store(on='1', talking=False)
    for title in ('Book the room', 'Check catering'):
        store.create_task({'Title': title, 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
    tid = store.create_task({'Title': 'Check export', 'Kind': 'coding', 'Status': 'waiting'}, 'owner')
    mid = store.add_message({'TaskId': tid, 'ExternalId': 'x:export', 'ConversationId': 'c:export',
                             'Channel': 'email', 'Subject': 'Check export', 'FromName': 'Sam',
                             'FromEmail': 'sam@vendor.example', 'BodyText': 'Send the file?', 'Status': 'routed'})
    store.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'reply', 'DraftText': 'Attached.', 'Status': 'pending'})
    start_home(store)
    sent = []

    def receive(st, chat, body, **kw):
        sent.append((body, kw.get('poll') or []))

    def write(text, poll=False, images=None):
        sent.clear()
        ra.respond(store, 'whatsapp', JID, text, c['ConnectorId'], poll=poll, images=images)
        return sent[-1]

    with patch.object(messengers, 'wa_send', side_effect=receive), patch.object(concierge, 'brain', return_value=None):
        yield store, write


def test_menu_and_filtered_walk_leave_desktop_alone(phone):
    s, write = phone
    railwalk.start(s)
    desk = railwalk.on(s)
    with patch.object(concierge, 'say', side_effect=AssertionError('navigation called the model')):
        _, menu = write('/menu')
        assert 'Walk through everything · 3' in menu
        assert not any('Review approvals' in label for label in menu)  # held for trust
        assert 'Book the room' in write('Just what needs me · 3', True)[0]
        with railwalk.seated(f'whatsapp:{JID}'):
            assert railwalk.view(s) == 'mine'
        assert railwalk.view(s) == 'all'
        assert 'Book the room' in write('/start over')[0]
        assert 'Check catering' in write('/next')[0]
        assert 'Resume walkthrough' in write('/pause')[1]
        assert 'Check catering' in write('/resume')[0]
        assert 'Book the room' in write('/back')[0]
    assert railwalk.on(s) == desk
    assert len(railwalk.full_line(railwalk._rows(s))) == 3


def test_pause_expiry_and_resume(phone):
    s, write = phone
    ra.set_listens(s, 'whatsapp', 'during')
    assert not ra.enabled(s, 'whatsapp', JID)
    ra.start_handoff(s, 'whatsapp')
    write('/next')
    write('/pause')
    assert ra.walk_status(s)['paused']
    assert not ra.held_back(s, 'whatsapp', JID, 'promised reply')
    ra.hung_up(s, 'whatsapp', JID)
    assert ra.enabled(s, 'whatsapp', JID)
    assert ra.polls(s, ra.doorway(s, 'whatsapp'))
    assert ra.held_back(s, 'whatsapp', JID, 'unsolicited alert')
    assert 'Check catering' in write('/resume')[0]
    assert not ra.walk_status(s)['paused']
    ra.end_handoff(s)
    assert not ra.enabled(s, 'whatsapp', JID)
    assert not ra.handed_back(s, 'whatsapp', JID)


def test_off_revokes_active_walk_and_picks(phone):
    s, write = phone
    ra.start_handoff(s, 'whatsapp')
    write('/menu')
    ra.set_listens(s, 'whatsapp', 'off')
    assert not ra.enabled(s, 'whatsapp', JID)
    assert not ra.acts_for(s, 'whatsapp', JID)
    assert not ra.handoff(s)
    assert not ra.doorway(s, 'whatsapp')
    assert ra.held_back(s, 'whatsapp', JID, 'alert', urgent=True)


def test_quiet_hours_cover_midnight_but_allow_requested_menu(phone):
    from datetime import datetime
    from taskuary import phone_walk
    s, write = phone
    s.set_setting('phone_quiet_hours', '19:00-08:00', 'owner')
    for hour, expected in [(18, False), (19, True), (0, True), (7, True), (8, False)]:
        assert phone_walk.quiet_hours(s, datetime(2026, 1, 1, hour)) is expected
    with patch.object(phone_walk, 'quiet_hours', return_value=True):
        assert 'Just what needs me · 3' in write('/menu')[1]
        assert ra.may_hear(s, 'whatsapp', [JID], 'report', urgent=True) == [JID]
        ra.hung_up(s, 'whatsapp', JID)
        s.set_setting(ra.URGENT_KEY, '1', 'owner')
        assert not ra.may_hear(s, 'whatsapp', [JID], 'report', urgent=True)
    s.set_setting('phone_quiet_hours', 'invalid', 'owner')
    assert not phone_walk.quiet_hours(s)


def test_send_failure_does_not_reopen_expired_session(phone):
    s, _ = phone
    ra.set_listens(s, 'whatsapp', 'during')
    ra.start_handoff(s, 'whatsapp')
    ra.hung_up(s, 'whatsapp', JID)
    with patch.object(ra, 'send', side_effect=RuntimeError('offline')), pytest.raises(RuntimeError):
        ra.start_handoff(s, 'whatsapp', mode='resume')
    assert ra.enabled(s, 'whatsapp', JID)
    assert ra.walk_status(s)['idle'] and not ra.walk_status(s)['paused']


def test_create_todo_waits_for_confirmation_and_never_dispatches(phone):
    from taskuary import server
    s, write = phone
    with patch.object(server, 'store', s), patch.object(general, 'start_session') as dispatch:
        write('/menu')
        write('Create a task', True)
        body, choices = write('Check the projector')
        assert 'Check the projector' in body and 'yes, go ahead' in choices
        write('no, leave it', True)
        assert 'Walk through everything · 3' in write('/menu')[1]
        write('Create a task', True)
        write('Call the caterer')
        write('yes, go ahead', True)
        dispatch.assert_not_called()
        assert 'Walk through everything · 4' in write('/menu')[1]
        row = next(r for r in railwalk._rows(s) if 'Call the caterer' in r['title'])
        assert s.get_task(row['tid'])['Source'] == 'assistant'
        assert 'Call the caterer' in str(s.task_checklist(row['tid']))


@pytest.mark.parametrize('word', ['Back', 'Resume', 'Pause', 'help', 'next'])
def test_task_title_is_literal(phone, word):
    _, write = phone
    write('/menu')
    write('Create a task', True)
    body, choices = write(word)
    assert word in body and 'yes, go ahead' in choices


@pytest.mark.parametrize('word', ['Pause', 'Back', 'Refresh', 'next', 'hi', 'menu'])
def test_plain_words_belong_to_the_agent_question(phone, word):
    s, write = phone
    with patch.object(concierge, 'restore_current', return_value={'kind': 'agent', 'key': 'task:1'}), \
         patch.object(concierge, 'say', return_value={'say': 'Answer received', 'item': None}) as say:
        write(word)
        assert say.call_args.args[1] == word
        assert not s.get_setting('phone_paused:whatsapp:' + JID)


def test_back_at_top_returns_menu(phone):
    _, write = phone
    assert 'Walk through everything · 3' in write('/back')[1]
    write('/start over')
    assert 'Resume walkthrough' in write('/back')[1]



def test_filtered_walk_survives_promised_update_and_card_press(phone):
    from taskuary import server, phone_walk
    from tests.test_phone_follows_up import from_the_chat, look
    s, write = phone
    write('/menu')
    write('Just what needs me · 3', True)
    seat = f'whatsapp:{JID}'
    with railwalk.seated(seat):
        original = railwalk.on(s)
    offers = ra.acts_for(s, 'whatsapp', JID)
    with patch.object(phone_walk, 'quiet_hours', return_value=True):
        assert from_the_chat(s, 3)
        n, surfaced, sent = look(s, [{'key': 'agent:3', 'tid': 3, 'lane': 'working'}], ended=3)
        assert n == 1 and sent.called and not surfaced.called
    with railwalk.seated(seat):
        assert railwalk.on(s) == original
        assert railwalk.view(s) == 'mine'
    assert offers == ra.acts_for(s, 'whatsapp', JID)
    with patch.object(server, 'store', s):
        write('Mark done', True)
        assert s.get_task(1)['Status'] == 'done'
        assert s.get_task(2)['Status'] == 'open'


def test_telegram_can_resume_after_idle_until_handed_back():
    chat = '4242'
    s, _ = armed_store('telegram', chat, on='0', talking=False)
    ra.set_listens(s, 'telegram', 'during')
    with patch.object(messengers, 'tg_send'), patch.object(concierge, 'brain', return_value=None):
        ra.start_handoff(s, 'telegram')
        ra.hung_up(s, 'telegram', chat)
        assert ra.enabled(s, 'telegram', chat)
        assert ra.walk_status(s)['idle']
        ra.end_handoff(s)
        assert not ra.enabled(s, 'telegram', chat)
        ra.set_listens(s, 'telegram', 'off')
        assert not ra.polls(s, s.get_connector_by_type('telegram'))


def test_legacy_chat_only_when_selection_absent():
    assert ra.configured_chat({'notify_chat': JID}, 'whatsapp') == JID
    assert ra.configured_chat({'notify_chat': JID, 'assistant_chat': ''}, 'whatsapp') == ''


def test_test_message_preserves_current_choices_and_checks_destination(phone):
    from taskuary import server
    s, write = phone
    write('/menu')
    before = ra.acts_for(s, 'whatsapp', JID)
    with patch.object(server, 'store', s):
        with pytest.raises(server.HTTPException):
            server.test_assistant_doorway(server.DoorwayBody(channel='whatsapp', chat='different'))
        assert server.test_assistant_doorway(server.DoorwayBody(channel='whatsapp', chat=JID))['sent']
    assert before and before == ra.acts_for(s, 'whatsapp', JID)


def test_filtered_rows_are_consistent_outside_a_turn(phone):
    from taskuary import phone_walk
    s, _ = phone
    rows = [{'lane': 'stopped', 'kind': 'todo', 'key': 'x'}, {'lane': 'approve', 'kind': 'review', 'key': 'y'}]
    assert phone_walk.filtered(s, rows, 'agents') == rows[:1]
    pending = {'kind': 'agent', 'lane': 'blocked', 'request_kind': 'approval_needed'}
    undrafted = {'kind': 'review', 'lane': 'approve', 'draft': False}
    assert phone_walk.filtered(s, rows + [pending, undrafted], 'approval') == [rows[1], pending]
    with railwalk.seated(f'whatsapp:{JID}'):
        railwalk.start(s, view='agents')
    with railwalk.seated(f'whatsapp:{JID}'):
        assert railwalk.line(rows, s) == rows[:1]
    assert len(railwalk.line(rows, s)) == 2


def test_empty_approval_view_never_claims_the_whole_queue_is_empty(phone):
    s, write = phone
    with railwalk.seated(f'whatsapp:{JID}'):
        railwalk.start(s, view='approval')
        railwalk.open(s, railwalk._rows(s)[0]['key'])
    body, choices = write('/next')
    assert "Nothing's waiting" not in body
    assert '3 still listed' in body
    assert 'Menu' in choices


@pytest.mark.parametrize('word', ['menu', 'back', 'pause', 'resume', 'refresh', 'more', 'start over', 'next'])
def test_bare_replies_reach_assistant_even_with_task_open(phone, word):
    _, write = phone
    write('/start over')
    with patch.object(concierge, 'say', return_value={'say': 'Understood', 'item': None}) as say:
        write(word)
        assert say.call_args.args[1] == word


def test_telegram_bot_suffix_and_more_without_a_card(phone):
    _, write = phone
    with patch.object(concierge, 'say', side_effect=AssertionError('unexpected model call')):
        for cmd in ('/menu@TaskuaryBot', '/more', '/next'):
            assert 'Create a task' in write(cmd)[1]


def test_picture_keeps_title_prompt_open(phone):
    _, write = phone
    write('/menu')
    write('Create a task', True)
    body, _ = write('Caption', images=['fixture.png'])
    assert 'picture was not added' in body
    assert 'yes, go ahead' in write('Back')[1]


def test_plain_reply_during_confirmation_stays_conversational(phone):
    _, write = phone
    write('/menu')
    write('Create a task', True)
    write('Call Lee')
    with patch.object(concierge, 'say', return_value={'say': 'Understood', 'item': None}) as say:
        write('back')
        assert say.call_args.args[1] == 'back'
