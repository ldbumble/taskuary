"""A send the channel refused before anything went is NOT SENT, never "delivery unknown" (the owner, 2026-11-08: a WhatsApp reply read
"Delivery has not been confirmed - Check delivery" when the bridge had answered 503 {"error":"not connected to WhatsApp"})."""
import json
from unittest import mock

import requests
from taskuary import card, outbound, verdicts
from taskuary.store import MemoryStore
from taskuary.testing import Factory


def test_a_503_or_not_connected_was_refused_before_anything_went():
    for e in (RuntimeError('bridge /send failed (503): {"error":"not connected to WhatsApp"}'),
              RuntimeError('signal-cli: account not linked'), requests.exceptions.ConnectionError('Connection refused')):
        assert outbound.refused_before_send(e) and not outbound.delivery_uncertain(e), e

def test_a_real_maybe_stays_unknown():
    for e in (requests.exceptions.Timeout('read timed out'), RuntimeError('graph send failed (502): bad gateway'),
              outbound.UncertainDelivery('1 message part(s) were sent before a later part failed: not connected')):
        assert outbound.delivery_uncertain(e), e


def test_a_chat_reply_the_channel_turned_down_says_the_channel_did_and_its_fix_is_that_channels():
    """The real-AI walk, 2026-12-08: a WhatsApp reply's Send was turned down by the bridge (401) and the card read "The AI provider refused
    the request", with Sign in again opening the mailboxes - no AI was asked and no mail was sent. A send's failure is the service's."""
    s = MemoryStore(); tid = Factory(s).task('Tell Gail it waits for Monday')
    mid = s.add_message({'TaskId': tid, 'ExternalId': 'wa:1', 'ConversationId': 'whatsapp:15550001@s.whatsapp.net', 'Channel': 'whatsapp',
                         'FromName': 'Gail Moreno', 'FromEmail': 'whatsapp:15550001', 'BodyText': 'Can you look at it?', 'SentAt': '2026-12-08 09:00:00',
                         'Status': 'routed'})
    rid = s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft_reply', 'Status': 'pending', 'DraftText': "I'll look at it Monday."})
    with mock.patch('taskuary.outbound.reply_to_message', side_effect=RuntimeError('bridge /send failed (401): {"error":"unauthorized"}')), \
         mock.patch.object(outbound, 'send_block', return_value=''), mock.patch.object(verdicts, 'context_moved', return_value=(False, None)), \
         mock.patch('taskuary.waitroom.deliver', return_value={}):
        out = verdicts.decide(s, s.get_review(rid), 'approve')
    assert out.get('delivery') == 'failed', out
    said = card._error(s.get_review(rid), told=False)
    assert said and 'AI' not in said, said
    assert "Not sent - Not sent" not in card.view(s, s.get_review(rid), off=())["words"]
    fix = out.get('send_fix') or {}
    assert 'whatsapp' in str(fix.get('href')) and 'mail' not in str(fix.get('href')), fix
    assert json.loads(s.get_review(rid).get('DeliveryEnvelope') or '{}').get('fix', fix) == fix
