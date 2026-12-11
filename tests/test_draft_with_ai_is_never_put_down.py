"""A draft the owner pressed for is never put down as "no reply" (2026-10-29: a vendor mailed the back office, the owner on Cc, asking
the owner to approve the final invoice. Draft with AI read "you are only copied - the question is the To line's", wrote NO REPLY, the
review was decided no_reply and the task closed under the press; every press came back to "No draft yet")."""
import json
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import server, learning
from taskuary.store import MemoryStore

ASK = 'Hi Billing, the campaign video is delivered. Alex, can you approve the final invoice so Billing can pay it?'


@pytest.fixture
def s():
    value = MemoryStore()
    value.set_setting('owner_email', 'alex@northwind.example', 'test')
    yield value
    value.close()


def copied_ask(s):
    tid = s.create_task({'Title': 'Approve the final video invoice', 'Kind': 'reply', 'Status': 'open', 'Source': 'email'}, 'router')
    mid = s.add_message({'TaskId': tid, 'ExternalId': f'graph:inv-{tid}', 'ConversationId': f'inv-thread-{tid}', 'Channel': 'email',
                         'SourceName': 'alex@northwind.example', 'Subject': 'Final invoice', 'FromName': 'Ray Colton',
                         'FromEmail': 'ray@vendor.example', 'BodyText': ASK, 'SentAt': '2026-10-29 09:00:00', 'Status': 'routed',
                         'RecipientsJson': json.dumps({'to': ['billing@northwind.example'], 'cc': ['alex@northwind.example']})})
    rid = s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft', 'Status': 'pending',
                        'Deliver': json.dumps({'kind': 'reply', 'mode': 'reply_all', 'to': ['ray@vendor.example'], 'cc': ['billing@northwind.example']})})
    return tid, rid


def test_readdressed_to_the_back_office_it_leaves_cc(s):
    tid, rid = copied_ask(s)
    with mock.patch.object(server, 'store', s):
        r = TestClient(server.app).put(f'/api/reviews/{rid}/envelope', json={'to': ['billing@northwind.example']})
    assert r.status_code == 200, r.text
    env = json.loads(s.get_review(rid)['Deliver'])
    assert env['to'] == ['billing@northwind.example'] and 'billing@northwind.example' not in env['cc']
