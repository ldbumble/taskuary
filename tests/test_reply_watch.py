"""Confirmed sends hand follow-up to the existing agent. Explicit reply watches keep their own lifetime."""
import json
from datetime import datetime, timedelta
from unittest import mock

import pytest

from taskuary import asks, general, outbound, remote_assistant, verdicts
from taskuary.store import MemoryStore
from taskuary import checkback, events


@pytest.fixture
def s():
    v = MemoryStore(); yield v; v.close()


def ago(days=0, hours=0): return (datetime.now() - timedelta(days=days, hours=hours)).strftime('%Y-%m-%d %H:%M:%S')


def mail(s, tid, body, who='Blake, Erin', email='erin@vendor.example', status='routed', n=1, at=None, task=True):
    return s.add_message({'TaskId': tid if task else None, 'ExternalId': f'rw-{tid}-{n}', 'ConversationId': f'rw-thread-{tid}',
                          'Channel': 'email', 'SourceName': 'alex@northwind.example', 'Subject': 'Invoice dates',
                          'FromName': who, 'FromEmail': email, 'BodyText': body, 'SentAt': at or ago(hours=10 - n),
                          'Status': status, 'Direction': 'in'})


def asked(s, draft='Which day suits you for the walkthrough?'):
    tid = s.create_task({'Title': 'Book the invoice walkthrough', 'Kind': 'reply', 'Status': 'open', 'Source': 'email'}, 'triage')
    mid = mail(s, tid, 'Can we book a walkthrough of the new invoices?')
    rid = s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft_reply', 'Status': 'pending', 'DraftText': draft,
                        'Deliver': json.dumps({'kind': 'reply', 'to': ['erin@vendor.example'], 'cc': [], 'mode': 'reply_to'})})
    return tid, rid


def sending(): return (mock.patch('taskuary.outbound.reply_to_message', return_value={'channel': 'email', 'to': ['erin@vendor.example'], 'cc': []}),
                       mock.patch.object(outbound, 'send_block', return_value=''), mock.patch('taskuary.learning.learn_from'))


def send(s, rid):
    a, b, c = sending()
    with a, b, c, mock.patch('taskuary.sentjudge.judge_text') as judge:
        out = verdicts.decide(s, s.get_review(rid), 'approve')
        judge.assert_not_called()
        return out


def watched(s):
    tid, rid = asked(s)
    send(s, rid)
    asks._start_watch(s, tid, s.get_message(s.get_review(rid)['MessageId']))
    return tid, rid


def dock_lines(s):
    return [c['Body'] for c in s.list_comments(general.dock_task(s, 'owner')[0]['TaskId'])]


def rail(): return mock.patch('taskuary.asks._rail', return_value=[])


def test_confirmed_send_gives_the_agent_the_final_words_and_no_automatic_watch(s):
    tid, rid = asked(s)
    assert send(s, rid)['ok']
    t = s.get_task(tid)
    assert not t['AskedWatch'] and not t['CheckBackAt']
    receipt = events.stands(s, [rid])
    assert 'Which day suits you' in receipt and 'check_back' not in receipt      # what went, never what to do about it (a fault left unfixed for a follow-up mail)
    checkback.set_check(s, tid, 'in 2 days', 'Verify Erin answered the invite')
    assert s.get_task(tid)['CheckBackWhat'] == 'Verify Erin answered the invite'


def test_agent_receives_edited_words_for_its_decision(s):
    tid, rid = asked(s)
    a, b, c = sending()
    with a, b, c, mock.patch('taskuary.sentjudge.judge_text') as judge:
        out = verdicts.decide(s, s.get_review(rid), 'edit', final_text='Please confirm by Friday.')
    assert out['ok']
    judge.assert_not_called()
    receipt = events.stands(s, [rid])
    assert 'Please confirm by Friday.' in receipt and 'Which day suits you' not in receipt
    assert 'check_back' not in receipt


def teams_draft(s):
    tid = s.create_task(dict(Title='Get the report', Kind='general', Status='open', OriginBase='owner'), 'owner')
    mid = s.add_message(dict(TaskId=tid, Channel='teams', ExternalId='tm1', ConversationId='teams:c1',
                             SentAt=ago(), FromName='Erin', BodyText='When?', Status='routed'))
    rid = s.add_review(dict(TaskId=tid, MessageId=mid, Kind='draft', Status='pending',
                            DraftText='Send the report Thursday.'))
    s.update_review_draft(rid, 'Send the report Thursday.', None, by='agent:1')
    return tid, rid


def test_teams_copy_resumes_once_with_edit_without_sending(s):
    from taskuary import card, server
    tid, rid = teams_draft(s)
    text = 'Please send the report Friday.'
    body = server.DecideBody(verb='copy', final_text=text)
    with mock.patch.object(general, 'to_agent', return_value='started') as wake, mock.patch.object(outbound, 'reply_to_message') as send:
        result = server.press_review(s, rid, body)
        assert result['ok'] and result['status'] == 'copied' and not result['sent'], result
        assert not server.press_review(s, rid, body)['ok']
        wake.assert_called_once()
        send.assert_not_called()
    row = s.get_review(rid)
    assert not card.sent(row) and not card.view(s, row)['waits']
    assert card.view(s, row)['mark'] == 'copied' and row['FinalText'] == text
    assert s.get_task(tid)['Status'] == 'open'
    receipt = events.stands(s, [rid])
    assert text in receipt and 'check_back' not in receipt and 'Delivery unconfirmed' in receipt, receipt
    assert 'went' not in receipt and 'turned it down' not in receipt


@pytest.mark.parametrize('status', sorted({*verdicts.VERB2STATUS.values()} - {'closed_unsent'}))
def test_a_reply_he_pressed_stays_in_the_chat_whatever_he_pressed(s, status):
    "His live app, 2026-12-28: he pressed Copy on a Teams reply and the card was gone from the chat - its state was in no list of the ones drawn."
    from taskuary import chatlog
    tid, rid = teams_draft(s)
    # ...as his page had it: the row carries no words of its own (chatlog._drawn reads its state alone)
    def drawn():
        with mock.patch.object(chatlog, '_drawn', side_effect=lambda r, real=chatlog._drawn: real({**r, 'View': None, 'Body': bare(r['Body'])})):
            return [c for i in chatlog.read(s, tid)['items'] for c in [i, *(i.get('cards') or [])] if c.get('review') == rid]
    bare = lambda b: json.dumps({k: v for k, v in json.loads(b or '{}').items() if k != 'was'})
    assert drawn(), 'it waits in the chat'
    s.decide_review(rid, status, 'Please send the report Friday.', 'owner', was=('pending',))
    assert s.get_review(rid)['Status'] == status and drawn(), f'{status}: the card left the chat'


def test_teams_copy_answers_a_waiting_call_without_a_second_wake(s):
    from taskuary import agenttools, presswait
    tid, rid = teams_draft(s)
    def press(rids, settled, **kwargs):
        assert not settled()
        with mock.patch.object(presswait, 'holding', return_value=True):
            assert verdicts.decide(s, s.get_review(rid), 'copy', 'Report on Friday?')['ok']
        return settled()
    with mock.patch.object(presswait, 'hold', side_effect=press), mock.patch.object(general, 'to_agent') as wake:
        answer = agenttools.wait_for(s, tid, [rid])
        wake.assert_not_called()
    assert answer.count('Report on Friday?') == 1 and 'check_back' not in answer


def test_copy_cannot_settle_other_channels_sendable_or_unconfirmed_cards(s):
    _, email = asked(s)
    _, rid = teams_draft(s)
    def copy(i, text='Test'):
        assert not verdicts.decide(s, s.get_review(i), 'copy', text)['ok']
        assert s.get_review(i)['Status'] == 'pending'
    copy(email)
    copy(rid, ' ')
    with mock.patch('taskuary.capabilities.can_send_draft', return_value=True):
        copy(rid)
    s._exec("UPDATE review SET DeliveryState='unknown' WHERE ReviewId=?", (rid,))
    copy(rid)


def test_unsent_copy_or_unconfirmed_delivery_does_not_prompt_a_check(s):
    tid, rid = asked(s)
    for status in ('not_required', 'unknown', 'failed', 'sending'):
        s._exec('UPDATE review SET DeliveryState=? WHERE ReviewId=?', (status, rid))
        assert 'check_back' not in (events.stands(s, [rid]) or '')


def test_a_reply_that_asks_nothing_starts_no_watch(s):
    tid, rid = asked(s, draft='Thanks, all done on our side.')
    out = send(s, rid)
    assert out['ok'] and 'watching' not in out and not s.get_task(tid)['AskedWatch']


def test_their_answer_is_said_once_and_ends_the_watch_even_when_it_was_filed_on_no_task(s):
    tid, rid = watched(s)
    with rail(): assert asks.check(s, tid) is None                              # what was there before is not news
    mail(s, tid, 'Thursday at 2 works.', status='filed', n=5, at=ago(), task=False)   # triage filed it: a round trip
    with rail(): line = asks.check(s, tid)
    assert line and 'Erin Blake answered: Thursday at 2 works.' in line
    assert not s.get_task(tid)['AskedWatch'] and line not in dock_lines(s)   # the Advisor says it
    with rail(): assert asks.check(s, tid) is None


def test_an_auto_reply_is_not_an_answer(s):
    tid, rid = watched(s)
    mail(s, tid, 'I am out of the office until Monday.', status='autoreply', n=5, at=ago(), task=False)
    with rail(): assert asks.check(s, tid) is None
    assert s.get_task(tid)['AskedWatch'] == 'reply'


def test_the_sweep_reaches_a_watch_on_a_closed_task(s):
    from taskuary import concierge
    tid, rid = watched(s); concierge.close_task(s, tid, 'owner')    # sent, then Mark done (two steps, 2026-10-18)
    with rail(): asks.check(s, tid)                                             # its close is told (quietly) - still watched
    assert s.get_task(tid)['AskedTold'] == 'finished'
    with mock.patch.object(asks, 'check') as check: asks.sweep(s)
    assert [c[0][1] for c in check.call_args_list] == [tid]


def started(s, tid, days):
    s._exec('UPDATE task SET AskedWatchAt=? WHERE TaskId=?', (ago(days=days), tid))


def test_thirty_days_count_from_the_watch_not_the_task(s):
    tid, rid = watched(s)
    s._exec('UPDATE task SET CreatedAt=? WHERE TaskId=?', (ago(days=60), tid)); started(s, tid, 5)
    with mock.patch.object(asks, 'check') as check: asks.sweep(s)
    assert [c[0][1] for c in check.call_args_list] == [tid] and s.get_task(tid)['AskedWatch'] == 'reply'


def test_at_thirty_days_the_watch_ends_and_says_so(s):
    tid, rid = watched(s); started(s, tid, 31)
    with rail(): asks.sweep(s)
    assert not s.get_task(tid)['AskedWatch']
    assert not any("I've stopped watching" in l for l in dock_lines(s))
    asks.watch_task(s, tid, 'reply')                                           # keep going: a fresh 30 days
    assert s.get_task(tid)['AskedWatch'] == 'reply' and s.get_task(tid)['AskedWatchAt'] > ago(days=1)


def test_an_old_watch_with_no_start_of_its_own_ends_quietly(s):
    tid, rid = watched(s)
    s._exec('UPDATE task SET AskedWatchAt=NULL, CreatedAt=? WHERE TaskId=?', (ago(days=40), tid))
    before = len(dock_lines(s))
    asks.sweep(s)
    assert not s.get_task(tid)['AskedWatch'] and len(dock_lines(s)) == before


def test_a_reply_watch_never_keeps_the_advisors_chase_off_a_closed_task(s):
    """The live miss (2026-11-24): a watched reply on a closed task "covered" its thread for the Advisor, whose nudge then said nothing
    anywhere - a vendor's silence sat a week. The watch waits for the answer; the chase is the Advisor's candidate, and reaches its model."""
    from taskuary import assistant, concierge, sentjudge
    from taskuary.store import task_ref
    tid, rid = watched(s); concierge.close_task(s, tid, 'owner')
    s._exec('UPDATE task SET ClosedAt=?, AskedToldAt=? WHERE TaskId=?', (ago(days=7), ago(days=7), tid))
    s._exec('UPDATE message SET SentAt=? WHERE TaskId=?', (ago(days=7), tid))       # a week since the send, nothing back
    s._exec("UPDATE message SET SentAt=? WHERE TaskId=? AND Direction='in'", (ago(days=8), tid))
    from tests.sentjudge_fixture import brain
    sentjudge.judge(s, brain({"Which day suits you": {"asks_them": True}}))                                                   # the sent words, read as an ask
    out = assistant.candidates(s, {'producers': ('followup',), 'cold_d': 3, 'followup_h': 24})
    [c] = [c for c in out if c['key'] == f'followup:rw-thread-{tid}']
    assert s.get_task(tid)['AskedWatch'] == 'reply' and c['action']['tid'] == tid and f'On {task_ref(tid)}, done.' in c['facts']


def test_a_whatsapp_reply_can_still_be_watched_explicitly(s):
    from taskuary import waiton
    tid = s.create_task({'Title': 'Confirm the rota with Gail', 'Kind': 'general', 'Status': 'open', 'Source': 'whatsapp'}, 'triage')
    mid = s.add_message({'TaskId': tid, 'ExternalId': 'wa-1', 'ConversationId': 'whatsapp:15550100142@s.whatsapp.net', 'Channel': 'whatsapp',
                         'FromName': 'Gail Moreno', 'FromEmail': '15550100142@s.whatsapp.net', 'BodyText': 'Can you cover Friday?',
                         'SentAt': ago(hours=1), 'Status': 'routed', 'Direction': 'in'})
    rid = s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft_reply', 'Status': 'pending', 'DraftText': 'Which day suits you for the swap?'})
    with mock.patch('taskuary.outbound.reply_to_message', return_value={'channel': 'whatsapp', 'to': ['15550100142@s.whatsapp.net'], 'cc': []}), \
         mock.patch.object(outbound, 'send_block', return_value=''), mock.patch('taskuary.learning.learn_from'), \
         mock.patch('taskuary.sentjudge.judge_text') as judge:
        assert verdicts.decide(s, s.get_review(rid), 'approve')['ok']
        judge.assert_not_called()
    assert 'check_back' not in events.stands(s, [rid])
    asks._start_watch(s, tid, s.get_message(mid))
    [w] = waiton.on_them(s, s.get_task(tid))
    assert w['who'] == 'Gail Moreno' and waiton.word('them', w['who']) == "waiting for Gail's input", w
