"""Synthetic provider acceptance followed by a lost acknowledgment."""
from contextlib import closing
import json
from unittest.mock import Mock

import pytest
from requests.exceptions import ReadTimeout

from taskuary import card, events, outbound, verdicts
from taskuary.store import MemoryStore


@pytest.mark.parametrize('timeout_detail', [
    'Timed out waiting for acknowledgment',
    'Timed out waiting for acknowledgment: response stream not connected',
])
def test_accepted_reply_with_lost_ack_is_only_reconciled_after_restart(monkeypatch, timeout_detail):
    recipient = 'erin@northwind.example'
    body = 'The export is ready for review.'
    accepted = []
    receipt_visible = False
    receipt = {'channel': 'email', 'id': 'fixture-sent', 'to': [recipient], 'cc': []}

    def submit(store, message, text, *, to, **kwargs):
        accepted.append((message['MessageId'], text, to))
        if len(accepted) == 1:
            raise ReadTimeout(timeout_detail)
        return receipt

    def lookup(store, message, text, *, to, since, **kwargs):
        assert since
        if receipt_visible and (message['MessageId'], text, to) in accepted:
            return {'state': 'sent', 'sent': receipt}
        return {'state': 'unknown'}

    monkeypatch.setattr(outbound, 'reply_to_message', submit)
    monkeypatch.setattr(outbound, 'reconcile_sent', lookup)
    monkeypatch.setattr(outbound, 'send_block', lambda *_: '')
    monkeypatch.setattr(verdicts, 'told', Mock())

    with closing(MemoryStore()) as restarted:
        with closing(MemoryStore()) as first:
            tid = first.create_task({'Title': 'Prepare the export', 'Kind': 'general', 'Status': 'open'}, 'router')
            mid = first.add_message({
                'TaskId': tid, 'ExternalId': 'graph:fixture-request', 'ConversationId': 'fixture-thread',
                'Channel': 'email', 'Direction': 'in', 'Status': 'routed', 'FromEmail': recipient,
                'SourceName': 'alex@northwind.example', 'BodyText': 'Please prepare the export.',
            })
            rid = first.add_review({
                'TaskId': tid, 'MessageId': mid, 'Kind': 'draft_reply', 'Status': 'pending',
                'DraftText': 'Draft text.', 'Deliver': json.dumps({'kind': 'reply', 'to': [recipient], 'cc': []}),
            })
            initial = verdicts.decide(first, first.get_review(rid), 'approve', body)
            assert accepted == [(mid, body, [recipient])]
            # Carry only the committed SQLite state into a fresh store.
            first.cx.backup(restarted.cx)

        restarted.recover_review_deliveries()
        row = restarted.get_review(rid)
        visible = card.view(restarted, row)
        retry = verdicts.decide(restarted, row, 'approve', 'Different retry text.')
        assert accepted == [(mid, body, [recipient])]
        assert initial['delivery'] == retry['delivery'] == 'unknown'
        assert not initial['ok'] and not retry['ok']
        assert visible['doubt'] and visible['send'] == 'unknown'
        row = restarted.get_review(rid)
        assert row['Status'] == 'pending'
        assert json.loads(row['DeliveryEnvelope'])['body'] == body
        assert restarted.sent_reply(message_id=mid) is None
        assert 'Sent the reply' not in events.stands(restarted, [rid])
        assert restarted.get_task(tid)['Status'] == 'open'

        receipt_visible = True
        confirmed = verdicts.decide(restarted, row, 'approve', 'Different retry text.')
        assert confirmed['ok'] and confirmed['delivery'] == 'reconciled'
        assert events.stands(restarted, [rid]).count('Sent the reply') == 1
        assert restarted.sent_reply(message_id=mid)['FinalText'] == body
        assert verdicts.decide(restarted, restarted.get_review(rid), 'approve')['already']
        assert accepted == [(mid, body, [recipient])]
