""""I'll keep an eye out" that keeps it (2026-10-06): a sent reply that asks something watches for the answer, though
the send closed the task. Their answer ends it; the watch counts its own 30 days. The silence is the Advisor's to raise
(assistant.followups), never kept off it by the watch (2026-11-24)."""
import json
from datetime import datetime, timedelta
from unittest import mock

import pytest

from taskuary import asks, general, outbound, remote_assistant, verdicts
from taskuary.store import MemoryStore
from tests.sentjudge_fixture import brain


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


# whether a sent reply ASKED something is the model's reading (sentjudge.judge_text), never a word list (2026-10-11)
SAID = {'Which day suits you': {'asks_them': True}, 'Thanks, all done': {'asks_them': False}}


def sending(): return (mock.patch('taskuary.outbound.reply_to_message', return_value={'channel': 'email', 'to': ['erin@vendor.example'], 'cc': []}),
                       mock.patch.object(outbound, 'send_block', return_value=''), mock.patch('taskuary.learning.learn_from'))


def send(s, rid, said=SAID):
    """Approve and send - the watch is judged off the button's thread; here that thread runs inline, on a stub model."""
    a, b, c = sending()
    with a, b, c, mock.patch.object(asks, '_background', side_effect=lambda f: f()), mock.patch('taskuary.llm.build_llm', return_value=brain(said)):
        return verdicts.decide(s, s.get_review(rid), 'approve')


def dock_lines(s):
    return [c['Body'] for c in s.list_comments(general.dock_task(s, 'owner')[0]['TaskId'])]


def rail(): return mock.patch('taskuary.asks._rail', return_value=[])


def test_a_reply_that_asks_starts_the_watch_and_leaves_the_task_open(s):
    tid, rid = asked(s)
    out = send(s, rid)
    t = s.get_task(tid)
    assert out['ok'] and t['Status'] != 'done' and 'watching' not in out       # the button never waited on the model
    assert t['AskedWatch'] == 'reply' and t['AskedWatchAt'] and t['AskedVia'] == 'desktop'
    assert s.list_comments(tid)[-1]['Body'] == "Sent. I'll watch for Erin's answer."


def test_an_imperative_ask_starts_the_watch_when_the_model_reads_it_as_one(s):
    tid, rid = asked(s, draft='Send me the signed form before the audit.')      # no question mark, no "can you"
    send(s, rid, {'signed form': {'asks_them': True}})
    assert s.get_task(tid)['AskedWatch'] == 'reply'


def test_the_watch_is_judged_off_the_buttons_thread(s):
    tid, rid = asked(s)
    a, b, c = sending()
    with a, b, c, mock.patch.object(asks, '_background') as bg, mock.patch('taskuary.sentjudge.judge_text') as judge:
        out = verdicts.decide(s, s.get_review(rid), 'approve')
    assert out['ok'] and bg.called and not judge.called and not s.get_task(tid)['AskedWatch']


def test_no_model_starts_no_watch_and_guesses_nothing(s):
    tid, rid = asked(s)
    a, b, c = sending()
    with a, b, c, mock.patch.object(asks, '_background', side_effect=lambda f: f()), mock.patch('taskuary.llm.build_llm', return_value=None):
        assert verdicts.decide(s, s.get_review(rid), 'approve')['ok']
    assert not s.get_task(tid)['AskedWatch']


def test_a_reply_that_asks_nothing_starts_no_watch(s):
    tid, rid = asked(s, draft='Thanks, all done on our side.')
    out = send(s, rid)
    assert out['ok'] and 'watching' not in out and not s.get_task(tid)['AskedWatch']


def test_their_answer_is_said_once_and_ends_the_watch_even_when_it_was_filed_on_no_task(s):
    tid, rid = asked(s); send(s, rid)
    with rail(): assert asks.check(s, tid) is None                              # what was there before is not news
    mail(s, tid, 'Thursday at 2 works.', status='filed', n=5, at=ago(), task=False)   # triage filed it: a round trip
    with rail(): line = asks.check(s, tid)
    assert line and 'Erin Blake answered: Thursday at 2 works.' in line
    assert not s.get_task(tid)['AskedWatch'] and line not in dock_lines(s)   # the Advisor says it
    with rail(): assert asks.check(s, tid) is None


def test_an_auto_reply_is_not_an_answer(s):
    tid, rid = asked(s); send(s, rid)
    mail(s, tid, 'I am out of the office until Monday.', status='autoreply', n=5, at=ago(), task=False)
    with rail(): assert asks.check(s, tid) is None
    assert s.get_task(tid)['AskedWatch'] == 'reply'


def test_the_sweep_reaches_a_watch_on_a_closed_task(s):
    from taskuary import concierge
    tid, rid = asked(s); send(s, rid); concierge.close_task(s, tid, 'owner')    # sent, then Mark done (two steps, 2026-10-18)
    with rail(): asks.check(s, tid)                                             # its close is told (quietly) - still watched
    assert s.get_task(tid)['AskedTold'] == 'finished'
    with mock.patch.object(asks, 'check') as check: asks.sweep(s)
    assert [c[0][1] for c in check.call_args_list] == [tid]


def started(s, tid, days):
    s._exec('UPDATE task SET AskedWatchAt=? WHERE TaskId=?', (ago(days=days), tid))


def test_thirty_days_count_from_the_watch_not_the_task(s):
    tid, rid = asked(s); send(s, rid)
    s._exec('UPDATE task SET CreatedAt=? WHERE TaskId=?', (ago(days=60), tid)); started(s, tid, 5)
    with mock.patch.object(asks, 'check') as check: asks.sweep(s)
    assert [c[0][1] for c in check.call_args_list] == [tid] and s.get_task(tid)['AskedWatch'] == 'reply'


def test_at_thirty_days_the_watch_ends_and_says_so(s):
    tid, rid = asked(s); send(s, rid); started(s, tid, 31)
    with rail(): asks.sweep(s)
    assert not s.get_task(tid)['AskedWatch']
    assert not any("I've stopped watching" in l for l in dock_lines(s))
    asks.watch_task(s, tid, 'reply')                                           # keep going: a fresh 30 days
    assert s.get_task(tid)['AskedWatch'] == 'reply' and s.get_task(tid)['AskedWatchAt'] > ago(days=1)


def test_an_old_watch_with_no_start_of_its_own_ends_quietly(s):
    tid, rid = asked(s); send(s, rid)
    s._exec('UPDATE task SET AskedWatchAt=NULL, CreatedAt=? WHERE TaskId=?', (ago(days=40), tid))
    before = len(dock_lines(s))
    asks.sweep(s)
    assert not s.get_task(tid)['AskedWatch'] and len(dock_lines(s)) == before


def test_a_reply_watch_never_keeps_the_advisors_chase_off_a_closed_task(s):
    """The live miss (2026-11-24): a watched reply on a closed task "covered" its thread for the Advisor, whose nudge then said nothing
    anywhere - a vendor's silence sat a week. The watch waits for the answer; the chase is the Advisor's candidate, and reaches its model."""
    from taskuary import assistant, concierge, sentjudge
    from taskuary.store import task_ref
    tid, rid = asked(s); send(s, rid); concierge.close_task(s, tid, 'owner')
    s._exec('UPDATE task SET ClosedAt=?, AskedToldAt=? WHERE TaskId=?', (ago(days=7), ago(days=7), tid))
    s._exec('UPDATE message SET SentAt=? WHERE TaskId=?', (ago(days=7), tid))       # a week since the send, nothing back
    s._exec("UPDATE message SET SentAt=? WHERE TaskId=? AND Direction='in'", (ago(days=8), tid))
    sentjudge.judge(s, brain(SAID))                                                   # the sent words, read as an ask
    out = assistant.candidates(s, {'producers': ('followup',), 'cold_d': 3, 'followup_h': 24})
    [c] = [c for c in out if c['key'] == f'followup:rw-thread-{tid}']
    assert s.get_task(tid)['AskedWatch'] == 'reply' and c['action']['tid'] == tid and f'On {task_ref(tid)}, done.' in c['facts']


def test_a_whatsapp_reply_that_asks_waits_on_them_by_name(s):
    """Walk 20: a WhatsApp reply asking Gail to confirm set no wait - the task read "agent done" and nothing named her. A reply that asks waits
    for the answer on every channel it leaves by, and the wait names the person, never the chat's id."""
    from taskuary import waiton
    tid = s.create_task({'Title': 'Confirm the rota with Gail', 'Kind': 'general', 'Status': 'open', 'Source': 'whatsapp'}, 'triage')
    mid = s.add_message({'TaskId': tid, 'ExternalId': 'wa-1', 'ConversationId': 'whatsapp:15550100142@s.whatsapp.net', 'Channel': 'whatsapp',
                         'FromName': 'Gail Moreno', 'FromEmail': '15550100142@s.whatsapp.net', 'BodyText': 'Can you cover Friday?',
                         'SentAt': ago(hours=1), 'Status': 'routed', 'Direction': 'in'})
    rid = s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft_reply', 'Status': 'pending', 'DraftText': 'Which day suits you for the swap?'})
    with mock.patch('taskuary.outbound.reply_to_message', return_value={'channel': 'whatsapp', 'to': ['15550100142@s.whatsapp.net'], 'cc': []}), \
         mock.patch.object(outbound, 'send_block', return_value=''), mock.patch('taskuary.learning.learn_from'), \
         mock.patch.object(asks, '_background', side_effect=lambda f: f()), mock.patch('taskuary.llm.build_llm', return_value=brain(SAID)):
        assert verdicts.decide(s, s.get_review(rid), 'approve')['ok']
    [w] = waiton.on_them(s, s.get_task(tid))
    assert w['who'] == 'Gail Moreno' and waiton.word('them', w['who']) == "waiting for Gail's input", w
