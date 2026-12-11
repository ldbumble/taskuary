"""A reply draft never ends up empty without saying so, and a rewrite that brought nothing back is never reported as done.
The shape: a chat reply whose writer put its WHY line first came back as nothing - the WHY took the reply under it - and the empty
text replaced the good draft; the Assistant then said "Rewritten" over a blank box."""
from unittest import mock
import pytest
from taskuary import server
from taskuary.store import MemoryStore

nl = chr(10)


def _chat():
    s = MemoryStore(); tid = s.create_task({'Title': 'Friday plan', 'Kind': 'general', 'Status': 'open', 'Source': 'whatsapp'}, 'router')
    mid = s.add_message({'TaskId': tid, 'ExternalId': 'w1', 'ConversationId': 'whatsapp:team@g.us', 'Channel': 'whatsapp', 'SourceName': 'The Team',
                         'FromName': 'Gail Moreno', 'FromEmail': 'whatsapp:100', 'SentAt': '2026-11-04 09:00:00', 'BodyText': 'Can we meet Friday?',
                         'Status': 'routed'})
    rid = s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft_reply', 'Status': 'pending', 'Reason': "assistant's own reply from the session - approve to send"})
    s.update_review_draft(rid, 'Friday at ten works.', None, by='agent:assistant')
    return s, tid, mid, rid


def test_an_empty_draft_never_replaces_good_text():
    s, tid, mid, rid = _chat()
    for empty in ('', '   ', nl + nl, None):
        assert s.update_review_draft(rid, empty, None) is False
        r = s.get_review(rid)
        assert r['DraftText'] == 'Friday at ten works.' and r['DraftBy'] == 'agent:assistant' and 'empty' in r['DraftError']
    # ...a review with no text yet says so too, and the next real draft clears the line
    r2 = s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft_reply', 'Status': 'pending'})
    s.update_review_draft(r2, ' ', None)
    assert not s.get_review(r2)['DraftText'] and 'empty' in s.get_review(r2)['DraftError']
    assert s.update_review_draft(r2, 'Friday.', None) is not False and s.get_review(r2)['DraftError'] is None


def _redraft(s, mid, wrote):
    with mock.patch.object(server, 'store', s), mock.patch.object(server, '_refresh_chat_context', lambda **k: None):
        return server.open_reply(mid, server.OpenReplyBody(redraft=True, instruction='say Friday at ten'))


