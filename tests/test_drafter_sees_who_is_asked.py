"""The reply writer is told who a copied mail is put to, by name, and how triage read it - and judges (2026-10-24). With the
owner only on Cc, a question one colleague put to another came back as the owner's draft asking that same question back. No gate
holds such a draft (the owner: "it should not be a hard coded rule, just normally it's not you unless it mentions you"), so
these pin the EVIDENCE and the wording the writer gets, never what a model writes."""
import json

import pytest

from taskuary.store import MemoryStore

ME, ERIN, GAIL = 'alex@northwind.example', 'erin@northwind.example', 'gail@northwind.example'


@pytest.fixture
def s():
    value = MemoryStore()
    value.set_setting('owner_email', ME, 'test')
    yield value
    value.close()


def thread(s, body, to=(ERIN,), cc=(ME,), verdict=None):
    tid = s.create_task({'Title': 'Badge list', 'Kind': 'reply', 'Status': 'open', 'Source': 'email'}, 'router')
    s.add_message({'TaskId': tid, 'ExternalId': f'graph:erin-{tid}', 'ConversationId': f'badges-{tid}', 'Channel': 'email',
                   'SourceName': ME, 'Subject': 'Badge list', 'FromEmail': ERIN, 'FromName': 'Erin Blake', 'BodyText': 'Sent the list.',
                   'SentAt': '2026-10-01 08:00:00', 'Status': 'routed', 'Direction': 'in'})
    mid = s.add_message({'TaskId': tid, 'ExternalId': f'graph:gail-{tid}', 'ConversationId': f'badges-{tid}', 'Channel': 'email',
                         'SourceName': ME, 'Subject': 'RE: Badge list', 'FromEmail': GAIL, 'FromName': 'Gail Moreno', 'BodyText': body,
                         'SentAt': '2026-10-01 09:00:00', 'Status': 'routed', 'Direction': 'in',
                         'RecipientsJson': json.dumps({'to': list(to), 'cc': list(cc)})})
    if verdict: s.add_route(mid, tid, 'attach', 1.0, f"triage: {verdict['why']}", [], 'triage', verdict=verdict)
    return tid


def test_a_stored_list_of_addresses_as_one_string_is_named_per_address_never_per_letter():
    """A message whose To was kept as "a@x, b@y" read as "to someone at a, someone at l, someone at e ..." on Came from (2026-11-25)."""
    from taskuary.store import MemoryStore
    from taskuary import ingest
    got = ingest.names_on_thread(MemoryStore(), {'conversation_id': 'c1', 'subject': 's'}, 'gail@northwind.example, ray@vendor.example')
    assert got == ['someone at northwind.example', 'someone at vendor.example']
