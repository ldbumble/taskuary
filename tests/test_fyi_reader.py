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


def test_an_email_quoted_under_it_and_here_as_its_own_is_listed_once(inbox):
    """The owner, 2026-12-31: the same two mails stood under "Earlier in this email" and again under "Also in this conversation"."""
    add = lambda n, who, body, **k: server.store.add_message({'ExternalId': f'graph:once{n}', 'Channel': 'email', 'SourceName': 'alex@northwind.example', 'ConversationId': 'once', 'Subject': 'Daily cash',
                                                              'FromEmail': who, 'SentAt': f'2026-12-31 0{n}:00', 'Status': 'filed', 'BodyText': body, **k})
    ask = 'Hi, one of the team sent this to me. Is it something we should consider?'
    mine = 'Erin, the daily sheet is already filtered. Could they show me the step they mean?'
    q = lambda who, day, words: f'\n\nFrom: {who} <{who.split()[0].lower()}@northwind.example>\nSent: Thursday, December 31, 2026 {day}\nSubject: Daily cash\n\n{words}'
    first, sent = add(1, 'erin@northwind.example', ask), add(2, 'alex@northwind.example', mine + q('Erin Blake', '1:00 AM', ask), Direction='out')
    last = add(3, 'erin@northwind.example', 'Adding Gail to advise.' + q('Alex Doyle', '2:00 AM', mine) + q('Erin Blake', '1:00 AM', ask)
               + q('Ray Colton', '12:10 AM', 'Every morning I sort these rows by hand.'))
    doc = server.get_message(last, fyi=True)
    assert [(r['MessageId'], r['Preview']) for r in doc['Thread']] == [(sent, mine), (first, ask)]
    assert [x['from'] for x in doc['Chain']] == ['Ray Colton'], 'the one nobody holds as its own mail stays'
    assert len(server.get_message(last)['Chain']) == 3, 'the whole email still carries all it quotes'
