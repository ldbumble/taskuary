import json
import re
from unittest.mock import Mock

import pytest

from taskuary import agenttools, channels, chatread, workstreams
from taskuary.store import MemoryStore


def world(kind='teams', **cfg):
    s = MemoryStore()
    tid = s.create_task({'Title': 'Check terms', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
    cid = s.save_connector({'Type': kind, 'Name': 'Work chats', 'Active': 1, 'Secret': 'stand-in', 'Roles': 'tool',
                            'ConfigJson': json.dumps(cfg)}, 'owner')
    s.save_source({'Channel': kind, 'Address': 'alex@example.org' if kind == 'teams' else 'C123',
                   'ConnectorId': cid, 'Active': 1}, 'owner')
    return s, tid, cid


def test_teams_card_discovery_and_automatic_live_history(monkeypatch):
    s, tid, cid = world(auth='user', assistant_chat='private')
    before = s.list_sources()
    assert 'read_chat_history' in agenttools.call(s, tid, 'list_systems', {}, {})
    assert 'read_chat_history' in {t['name'] for t in agenttools.listing(store=s, tid=tid)}
    assert 'read_chat_history' not in agenttools.STRANGER_TOOLS
    monkeypatch.setattr(channels, 'graph_token', lambda *a: 'signed-in')
    chats = {'value': [{'id': 'private'}, {'id': 'work', 'topic': 'Renewal'}]}
    messages = {'value': [{'id': '42', 'createdDateTime': '2024-03-14T15:00:00Z', 'from': {'user': {'displayName': 'Ana'}},
                           'body': {'contentType': 'html', 'content': '<b>Agreed to 4%</b>'}}]}
    api = Mock(side_effect=[chats, messages])
    monkeypatch.setattr(chatread, '_graph', api)
    result = agenttools.call(s, tid, 'search_messages', {'query': 'agreed', 'sender': 'Ana', 'until': '2024-03-14'}, {})
    assert 'Agreed to 4%' in result and 'Renewal' in result and f'teams #{cid}' in result
    assert [a.args[1] for a in api.call_args_list] == [channels.GRAPH + '/me/chats', channels.GRAPH + '/chats/work/messages']
    assert 'createdDateTime lt' in api.call_args.args[2]['$filter']
    assert before == s.list_sources() and not s.message_exists('teams:work:42')


def test_page_is_task_bound_and_permissions_are_rechecked(monkeypatch):
    s, tid, cid = world('slack')
    msg = lambda n: {'ts': str(1700000000 + n), 'user': 'Wen', 'text': f'price {n}'}
    api = Mock(return_value={'messages': [msg(2), msg(1)]})
    monkeypatch.setattr(channels, '_slack', api)
    one = agenttools.call(s, tid, chatread.TOOL, {'connector_id': cid, 'query': 'price', 'limit': 1}, {})
    assert 'price 2' in one and 'price 1' not in one
    page = re.search(r'page=([\w-]+)', one)[1]
    assert 'price 1' in agenttools.call(s, tid, chatread.TOOL, {'page': page}, {})
    other = s.create_task({'Title': 'Other', 'Kind': 'general', 'OriginBase': 'owner'}, 'owner')
    with pytest.raises(ValueError): chatread.read(s, other, page=page)
    monkeypatch.setattr(workstreams, 'wall', lambda *_: lambda account, *a: account != cid)
    assert 'price' not in chatread.read(s, tid, page=page)
    assert api.call_count == 2


def test_no_live_call_for_restricted_sessions_and_cards(monkeypatch):
    s, tid, cid = world('slack')
    api = Mock()
    monkeypatch.setattr(channels, '_slack', api)
    stranger = s.create_task({'Title': 'Incoming', 'OriginBase': 'stranger'}, 'triage')
    with pytest.raises(ValueError): chatread.read(s, stranger)
    s.save_connector({'ConnectorId': cid, 'Roles': 'feed'}, 'owner')
    assert not chatread.read(s, tid)
    api.assert_not_called()
    s, tid, cid = world(account_type='personal')
    assert not chatread.sources(s, tid)


def test_slack_empty_page_and_provider_failure(monkeypatch):
    s, tid, cid = world('slack')
    api = Mock(side_effect=[{'messages': [], 'response_metadata': {'next_cursor': 'secret-cursor'}},
                            RuntimeError('secret-credential')])
    monkeypatch.setattr(channels, '_slack', api)
    result = chatread.read(s, tid, query='cost')
    assert 'could not read' in result and 'secret' not in result
    assert api.call_args.kwargs['cursor'] == 'secret-cursor'


def test_live_chat_respects_an_existing_trust_hold(monkeypatch):
    from taskuary import origin
    s, tid, _ = world('slack')
    mid = s.add_message({'TaskId': tid, 'Channel': 'slack', 'ExternalId': 'slack:C123:1700000000',
                         'SourceName': 'C123', 'BodyText': 'held message', 'SentAt': '2023-11-14 18:00:00'})
    monkeypatch.setattr(origin, 'withheld', lambda *_: {mid})
    monkeypatch.setattr(channels, '_slack', Mock(return_value={'messages': [
        {'ts': '1700000000', 'text': 'held message'}, {'ts': '1699999999', 'text': 'visible message'}]}))
    result = chatread.read(s, tid)
    assert 'visible message' in result and 'held message' not in result


def test_assistant_advisor_and_shell_use_the_same_reader(monkeypatch):
    from taskuary import concierge, lookout, server, toolcatalog
    from time import time
    s, tid, cid = world('slack')
    api = Mock(return_value={'messages': [{'ts': str(time()), 'user': 'Mei', 'text': 'terms accepted'}]})
    monkeypatch.setattr(channels, '_slack', api)
    assert not toolcatalog.valid('chat.history', {'query': 'terms'})
    assert 'terms accepted' in concierge.read_op(s, 'chat.history', {'query': 'terms'})
    seen = {}
    assert 'terms accepted' in lookout.read(s, {'tool': 'chat_history', 'q': 'terms'}, seen, {})
    assert 'terms accepted' in seen['chat_history']
    monkeypatch.setattr(server, 'store', s)
    check = Mock()
    monkeypatch.setattr(server, '_owner_history', check)
    assert 'terms accepted' in server.agent_messages(None, tid, words='terms', live_chat=str(cid))['says']
    check.assert_called_once_with(None, tid)
    assert api.call_count == 3


def test_profile_on_the_source_and_bound_chats(monkeypatch):
    from taskuary import agentchannels
    s, tid, cid = world('slack')
    api = Mock()
    monkeypatch.setattr(channels, '_slack', api)
    workstreams.save(s, [{'slug': 'home', 'name': 'Home'}, {'slug': 'work', 'name': 'Work'}])
    sid = next(x['SourceId'] for x in s.list_sources() if x.get('ConnectorId') == cid)
    workstreams.tag_account(s, 'work', source_id=sid)
    assert not chatread.sources(s, tid)
    workstreams.tag_account(s, '', source_id=sid)
    assert chatread.sources(s, tid)
    monkeypatch.setattr(agentchannels, 'bound', lambda *_: True)
    assert not chatread.read(s, tid, connector_id=cid)
    api.assert_not_called()


@pytest.mark.parametrize('kind', ['google_chat', 'matrix', 'mattermost', 'rocketchat', 'discord'])
def test_watched_room_reads(kind, monkeypatch):
    from taskuary import chatservers, devtools
    s, tid, cid = world(kind)
    ts = '2025-06-16T15:00:00Z'
    method, response = {
        'google_chat': ('_gc', {'messages': [{'name': 'a', 'createTime': ts, 'text': 'hello'}]}),
        'matrix': ('_mx', {'chunk': [{'type': 'm.room.message', 'event_id': 'a', 'origin_server_ts': 1750086000000,
                                      'content': {'body': 'hello'}}]}),
        'mattermost': ('_mm', {'order': ['a'], 'posts': {'a': {'id': 'a', 'create_at': 1750086000000, 'message': 'hello'}}}),
        'rocketchat': ('_rc', {'messages': [{'_id': 'a', 'ts': ts, 'msg': 'hello'}]}),
        'discord': ('_discord', [{'id': 'a', 'timestamp': ts, 'author': {}, 'content': 'hello'}])
    }[kind]
    api = Mock(return_value=response)
    monkeypatch.setattr(devtools if kind == 'discord' else chatservers, method, api)
    assert 'hello' in chatread.read(s, tid, query='hello', connector_id=cid)
    assert 'get' in api.call_args.args


def test_teams_historical_transcripts_are_selected_scoped_and_paged(monkeypatch):
    from datetime import datetime
    from taskuary import meetings
    s, tid, cid = world(auth='user', meetings=True)
    before = s.list_sources()
    found = Mock(return_value=[meetings.meeting('event', 'Review', datetime(2024, 3, 14, 10), base='/me')])
    words = Mock(return_value={'files': [('t.vtt', 'a' * 10000 + 'last line')]})
    monkeypatch.setattr(meetings, 'found_teams', found)
    monkeypatch.setattr(meetings, 'words_teams', words)
    args = dict(since='2024-03-14', until='2024-03-14', connector_id=cid)
    def read(key, offset=0):
        return agenttools.call(s, tid, 'read_chat_history', dict(args, transcript=key, offset=offset), {})
    listing = read('list')
    assert 'Review' in listing and found.call_args.kwargs['source_ids'] == {row['SourceId'] for row in before if row.get('ConnectorId') == cid}
    key = re.search(r'transcript=([0-9a-f]+)', listing)[1]
    words.assert_not_called()
    assert 'offset=10000' in read(key) and 'last line' in read(key, 10000)
    assert 'No matching' in read('unknown')
    assert s.list_sources() == before
    monkeypatch.setattr(workstreams, 'wall', lambda *_: lambda *_: False)
    assert 'Finished meetings' in read(key)
    assert words.call_count == 2


def test_transcript_reads_respect_finished_meetings_and_bound_dates(monkeypatch):
    from taskuary import meetings
    s, tid, cid = world(auth='user')
    found = Mock()
    monkeypatch.setattr(meetings, 'found_teams', found)
    assert 'Finished meetings' in chatread.transcripts(s, tid, 'list')
    assert '31 days' in chatread.transcripts(s, tid, 'list', since='2020-01-01', until='2021-01-01')
    found.assert_not_called()
