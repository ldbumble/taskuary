"""Socket Mode fixtures. Only the transport is new, the walk belongs to remote_assistant."""
import json
import threading
from unittest.mock import patch, Mock

import pytest

from taskuary import assistant_bots as bots, guard, remote_assistant as ra
from taskuary.store import MemoryStore


def guid(n):
    return f'00000000-0000-0000-0000-{n:012d}'


@pytest.fixture(params=bots.KINDS)
def bot(request):
    store = MemoryStore()
    kind = request.param
    cid = store.get_connector_by_type(kind)['ConnectorId']
    if kind == 'slack_bot':
        cfg = dict(workspace_id='T1', owner_id='U1', app_token='xapp-secret')
        event = dict(type='events_api', envelope_id='env', payload=dict(team_id='T1', event_id='ev1',
                     event=dict(type='message', user='U1', channel='D1', channel_type='im', text='/menu')))
    else:
        cfg = dict(tenant_id=guid(1), client_id=guid(2), owner_id=guid(3))
        event = dict(protocolVersion=1, type='activity', envelopeId='env', botKey=guid(2), payload={
            'channelId': 'msteams', 'type': 'message', 'id': 'e1', 'text': '/menu',
            'conversation': {'conversationType': 'personal', 'id': 'a:dm'}, 'from': {'aadObjectId': guid(3)},
            'channelData': {'tenant': {'id': guid(1)}}, 'serviceUrl': 'https://smba.trafficmanager.net/amer/'})
    store.save_connector(dict(ConnectorId=cid, Active=1, Secret='xoxb-secret', ConfigJson=json.dumps(cfg)), 'owner')
    return store, store.get_connector(cid, with_secret=True), event


def test_private_inbound_only(bot):
    s, c, event = bot
    p = event['payload']
    if c['Type'] == 'slack_bot':
        bad = [(p, 'team_id', 'T2')] + [(p['event'], k, v) for k, v in
               [('user', 'U2'), ('channel_type', 'mpim'), ('channel', 'C1'), ('subtype', 'message_changed'), ('bot_id', 'B')]]
        assert 'xapp-secret' not in guard.masked_config(c)['ConfigJson']
    else:
        bad = [(p['from'], 'aadObjectId', guid(4)), (p['channelData']['tenant'], 'id', guid(5)),
               (event, 'botKey', guid(6)), (p['conversation'], 'conversationType', 'groupChat'),
               (p, 'serviceUrl', 'https://smba.trafficmanager.net.example.org/'), (p, 'channelId', 'other')]
    with patch.object(ra, 'intercept') as heard:
        for obj, key, value in bad:
            with patch.dict(obj, {key: value}): bots._dispatch(s, c, event)
        heard.assert_not_called()
        assert not bots.route(s, bots.identity(c))
        assert not ra.doorways(s)


def test_real_shared_walk_and_single_use_buttons(bot):
    s, c, event = bot
    kind, cid, chat = c['Type'], c['ConnectorId'], bots.identity(c)
    with patch.object(ra, 'intercept', return_value=True):
        assert bots.receive(s, c, event)
    assert ra.doorways(s)[0]['channel'] == kind
    assert ra.doorway(s, kind)['ConnectorId'] == cid
    with patch.object(bots, '_request', return_value={'ok': True}) as post, patch.object(bots, '_teams_token', return_value='bearer'):
        ra.respond(s, kind, chat, '/menu', cid)
        assert post.called
        msg = post.call_args.kwargs['json']
        if kind == 'slack_bot':
            assert msg['channel'] == 'D1'
            button = msg['blocks'][-1]['elements'][0]
            click = dict(type='interactive', payload=dict(type='block_actions', team={'id': 'T1'}, user={'id': 'U1'},
                         channel={'id': 'D1'}, actions=[dict(button, action_ts='2')]))
        else:
            assert post.call_args.args[0] == 'https://smba.trafficmanager.net/amer/v3/conversations/a%3Adm/activities'
            button = msg['attachments'][0]['content']['body'][-1]['actions'][0]
            click = dict(event, payload=dict(event['payload'], id='e2', text='', value=button['data']))
    with patch.object(ra, 'intercept', return_value=True) as heard:
        assert bots.receive(s, c, click)
        assert heard.call_args.kwargs['poll']
        assert ra.resolve_index(s, kind, chat, heard.call_args.args[3], poll=True)[1]
        assert not bots.receive(s, c, click)
        heard.assert_called_once()
    ra.set_listens(s, kind, 'off')
    assert not bots.receive(s, c, event)
    with pytest.raises(RuntimeError): bots.sender(kind)(s, chat, 'test')
    assert not ra.doorways(s)


def test_pairing_cannot_follow_changed_account_or_override_listening(bot):
    s, c, event = bot
    kind, cid = c['Type'], c['ConnectorId']
    ra.set_listens(s, kind, 'during')
    with patch.object(ra, 'intercept') as heard, patch.object(ra, 'hello_chat', return_value=True) as hello:
        assert bots.receive(s, c, event)            # ...his first DM pairs and is told how a walk gets here, not met with silence
        heard.assert_not_called()
        hello.assert_called_once_with(s, kind, bots.identity(c))
        assert not bots.receive(s, c, event)        # ...only once
        hello.assert_called_once()
        chat = ra.chat_of(ra.doorway(s, kind))
        assert chat
        s.merge_connector_config(cid, {'owner_id': 'U2' if kind == 'slack_bot' else guid(4)})
        assert not bots.receive(s, c, event)
        assert not ra.doorways(s)
        with pytest.raises(RuntimeError): bots.sender(kind)(s, chat, 'private', cid)


def test_socket_frames_ack_and_dispatch_once(bot):
    s, c, event = bot
    slack = c['Type'] == 'slack_bot'
    from websockets.sync.server import serve
    stop = threading.Event()
    if slack:
        packets = [json.dumps({'type': 'hello'}), json.dumps(event), json.dumps(event)]
        ack = {'envelope_id': 'env'}
    else:
        packets = ['{}\x1e{"type":1,"target":"SocketReady"}\x1e',
                   (json.dumps(dict(type=1, target='Activity', invocationId='1', arguments=[event])) + '\x1e') * 2]
        ack = {'type': 3, 'invocationId': '1', 'result': {'protocolVersion': 1, 'envelopeId': 'env', 'status': 200}}
    worker = Mock(stop=stop)
    processed = threading.Event()
    replies = []

    def provider(ws):
        if not slack:
            assert json.loads(ws.recv(timeout=3).rstrip('\x1e')) == {'protocol': 'json', 'version': 1}
        for packet in packets: ws.send(packet)
        for _ in range(2): replies.append(json.loads(ws.recv(timeout=5).rstrip('\x1e')))
        stop.set()
        ws.send('{"type":6}\x1e' if not slack else '{"type":"hello"}')

    with serve(provider, '127.0.0.1', 0) as server:
        url = f'ws://127.0.0.1:{server.socket.getsockname()[1]}'
        threading.Thread(target=server.serve_forever, daemon=True).start()
        with patch.object(bots, '_session', return_value=(url, {})), \
                patch.object(ra, '_locked_respond', side_effect=lambda *args: processed.set()) as heard:
            bots._listen(s, c, 'amer', worker)
            assert processed.wait(2)
            heard.assert_called_once()
            assert worker.state == 'Connected'
            assert replies == [ack, ack]


def test_socket_credentials_and_destination(bot):
    s, c, event = bot
    with patch.object(bots, '_request') as post:
        if c['Type'] == 'slack_bot':
            post.side_effect = [{'ok': True, 'team_id': 'T1', 'user_id': 'UBOT'},
                                {'ok': True, 'url': 'wss://wss-primary.slack.com/link/'}]
            assert bots._session(c, 'slack') == ('wss://wss-primary.slack.com/link/', {})
            assert post.call_args_list[0].args == ('https://slack.com/api/auth.test', 'xoxb-secret')
            assert post.call_args_list[1].args == ('https://slack.com/api/apps.connections.open', 'xapp-secret')
            post.side_effect = [{'ok': True, 'team_id': 'T2'}]
            with pytest.raises(ValueError): bots.test_connection(c)
        else:
            with patch.dict(bots._tokens, {}, clear=True):
                post.side_effect = [{'access_token': 'bot-token'},
                                    {'protocolVersion': 1, 'url': 'https://x.service.signalr.net/client/?hub=bothub',
                                     'accessToken': 'socket-token'}]
                url, headers = bots._session(c, 'emea')
                assert post.call_args_list[0].kwargs['data']['scope'] == 'https://api.botframework.com/.default'
                assert post.call_args.args == ('https://emea.botapi.skype.com/v3/websockets/connect', 'bot-token')
                assert url == 'wss://x.service.signalr.net/client/?hub=bothub'
                assert headers == {'Authorization': 'Bearer socket-token'}


def test_reconcile_starts_only_active_listener_and_stops_on_disable(bot):
    s, c, _ = bot
    with patch.object(bots, '_Listener') as listener:
        listener.side_effect = lambda store, card, geo: Mock(card=card, state='Connecting')
        bots.reconcile(s, s.list_connectors())
        bots.reconcile(s, s.list_connectors())
        assert listener.call_count == (3 if c['Type'] == 'teams_bot' else 1)
        assert bots.status(s, c)['socket'] == 'Connecting'
        ra.set_listens(s, c['Type'], 'off')
        bots.reconcile(s, s.list_connectors())
        assert not any(k[0] == id(s) for k in bots._workers)


def test_a_file_is_answered_and_a_recreated_apps_new_dm_is_his_route(bot):
    s, c, event = bot
    kind, chat = c['Type'], bots.identity(c)
    with patch.object(ra, 'intercept', return_value=True): assert bots.receive(s, c, event)
    p = event['payload']
    if kind == 'slack_bot':
        file = dict(event, payload=dict(p, event_id='ev2', event=dict(p['event'], subtype='file_share', text='')))
        moved = dict(event, payload=dict(p, event_id='ev3', event=dict(p['event'], channel='D9')))
    else:
        file = dict(event, payload=dict(p, id='e2', text='', attachments=[{'contentType': 'image/png'}]))
        moved = dict(event, payload=dict(p, id='e3', conversation=dict(p['conversation'], id='a:dm2')))
    with patch.object(bots, 'sender') as send, patch.object(ra, 'intercept') as heard:
        assert bots.receive(s, c, file)
        send.return_value.assert_called_once_with(s, chat, bots.TEXT_ONLY, c['ConnectorId'])
        heard.assert_not_called()
    with patch.object(ra, 'intercept', return_value=True) as heard:
        assert bots.receive(s, c, moved)
        heard.assert_called_once()
    assert bots.route(s, chat)['id'] == ('D9' if kind == 'slack_bot' else 'a:dm2')
