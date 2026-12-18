"""FYI reads stay in the message's mailbox and never change the triaged copy."""
from unittest.mock import Mock

import pytest
from fastapi import HTTPException

from taskuary import chains, outbound, server
from taskuary.store import MemoryStore


@pytest.fixture
def inbox(monkeypatch):
    store = MemoryStore()
    monkeypatch.setattr(server, 'store', store)
    monkeypatch.setattr(server, '_owner_only', lambda *_: None)
    return store


def add(store, num, **fields):
    return store.add_message(dict({'Channel': 'email', 'SourceName': 'box@example.com',
                                   'ExternalId': f'graph:id{num}', 'ConversationId': 'abc',
                                   'Subject': 'Daily report', 'BodyText': 'x' * 255,
                                   'SentAt': f'2026-12-01 10:0{num}:00'}, **fields))


def test_fyi_thread_is_scoped_and_keeps_sent_mail(inbox):
    mid = add(inbox, 1)
    sent = add(inbox, 2, Direction='out', Status='context')
    add(inbox, 3, SourceName='other@example.com')
    add(inbox, 4, ConversationId='unrelated')
    add(inbox, 5, Channel='teams')
    doc = server.get_message(mid, fyi=True)
    assert doc['MayHaveMore']
    assert [m['MessageId'] for m in doc['Thread']] == [sent]
    assert 'BodyText' not in doc['Thread'][0]
    assert 'Thread' not in server.get_message(mid)
    new = add(inbox, 6, ConversationId=None, BodyText='short', MailMetaJson='{"preview_only":true}')
    assert server.get_message(new, fyi=True)['Thread'] == []
    assert server.get_message(new)['MayHaveMore']


def test_full_body_uses_original_mailbox_without_changing_preview(inbox, monkeypatch):
    mid = add(inbox, 1)
    monkeypatch.setattr(outbound, '_source_connector_id', lambda store, ch, addr: 7 if addr == 'box@example.com' else None)
    token = Mock(return_value='test-token')
    monkeypatch.setattr(outbound, '_graph_token', token)
    body = 'A' * 21000 + ' last line'
    message = {'id': 'id1', 'conversationId': 'abc', 'body': {'contentType': 'text', 'content': body}}
    fetch = Mock(return_value=[message])
    monkeypatch.setattr(chains, 'fetch_graph', fetch)
    doc = server.full_email(mid, None)
    token.assert_called_once_with(inbox, connector_id=7)
    fetch.assert_called_once_with('test-token', 'box@example.com', ['id1'])
    assert doc['BodyText'] == body and not doc['MayHaveMore']
    assert inbox.get_message(mid)['BodyText'] == 'x' * 255
    message['id'] = 'other'
    with pytest.raises(HTTPException) as exc: server.full_email(mid, None)
    assert exc.value.status_code == 502


def test_no_fallback_to_another_account(inbox, monkeypatch):
    mid = add(inbox, 1)
    token = Mock()
    monkeypatch.setattr(outbound, '_graph_token', token)
    with pytest.raises(HTTPException) as exc: server.full_email(mid, None)
    assert exc.value.status_code == 422
    token.assert_not_called()
