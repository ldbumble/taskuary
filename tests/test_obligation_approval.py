"""A press must settle only the request shown, even when the reply changes channel."""
from unittest.mock import patch

from taskuary import verdicts, wrapup
from taskuary.store import MemoryStore


def fixture():
    s = MemoryStore()
    s.set_setting('owner_email', 'alex@northwind.example', 'test')
    tid = s.create_task(dict(Title='Quote the pilot', Kind='general', Status='open', Source='email'), 'router')
    mail = s.add_message(dict(TaskId=tid, ExternalId='mail1', ConversationId='thread', Channel='email',
                              FromEmail='erin@northwind.example', FromName='Erin Blake', SentAt='2026-10-01 10:00:00',
                              Subject='Pilot', BodyText='Please send the quote.', Status='routed'))
    chat = s.add_message(dict(TaskId=tid, ExternalId='chat1', ConversationId='room', Channel='teams',
                              FromName='Erin Blake', SentAt='2026-10-01 10:30:00',
                              BodyText='Also confirm the deadline.', Status='routed'))
    rid = s.add_review(dict(TaskId=tid, MessageId=chat, Kind='draft_reply', Status='pending', DraftText='Friday.'))
    return s, rid, mail, chat


@patch('taskuary.outbound.send_block', return_value=None)
def test_answer_target_changed_after_press_before_delivery_claim(_block):
    s, rid, mail, chat = fixture()
    shown = s.get_review(rid)
    s.set_review_answers(rid, mail)  # same freshness pin, different obligation
    with patch('taskuary.verdicts._send_snapshot', return_value=None) as send:
        result = verdicts._deliver_review(s, shown, shown['DraftText'], 'approve', 'owner')
    assert not result['ok']
    send.assert_not_called()
    now = s.get_review(rid)
    assert now['MessageId'] == chat and now['AnswersMid'] == mail and not now['DeliveryState']


@patch('taskuary.outbound.send_block', return_value=None)
def test_reply_by_email_cannot_reassign_a_chat_with_unknown_delivery(_block):
    s, rid, mail, chat = fixture()
    rv = s.get_review(rid)
    sent = []
    def interrupted(snapshot):
        sent.append(snapshot['message']['MessageId'])  # chat accepts it but no receipt reaches the app
    attempt = verdicts._deliver_review(s, rv, rv['DraftText'], 'approve', 'owner', send_fn=interrupted)
    assert attempt['delivery'] == 'unknown' and sent == [chat]
    before = s.get_review(rid)
    result = wrapup.by_email(s, rid)
    assert not result['ok'] and result['why']
    assert s.get_review(rid) == before
    assert s.get_message(mail)['Status'] == 'routed'


@patch('taskuary.outbound.send_block', return_value=None)
def test_send_anyway_after_context_change_cannot_invent_a_negative_receipt(_block):
    s, rid, mail, chat = fixture()
    rv = s.get_review(rid)
    sent = []
    def send():
        return verdicts._deliver_review(s, s.get_review(rid), rv['DraftText'], 'approve', 'owner',
                                        send_fn=lambda snap: sent.append(snap['message']['MessageId']), anyway=True)
    assert send()['delivery'] == 'unknown'
    s.add_message(dict(TaskId=rv['TaskId'], ExternalId='chat2', ConversationId='room', Channel='teams',
                       FromName='Erin Blake', SentAt='2026-10-01 10:45:00',
                       BodyText='Please hold the quote.', Status='routed'))
    assert verdicts.context_moved(s, s.get_review(rid))[0]
    with patch.object(verdicts, '_reconcile_snapshot', return_value={'state': 'unknown'}):
        retry = send()
    assert sent == [chat]
    assert retry['delivery'] == s.get_review(rid)['DeliveryState'] == 'unknown'
    assert retry['stale']
