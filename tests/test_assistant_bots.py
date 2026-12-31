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
        cfg = dict(workspace_id='T1', app_token='xapp-secret')
        event = dict(type='events_api', envelope_id='env', payload=dict(team_id='T1', event_id='ev1',
                     event=dict(type='message', user='U1', channel='D1', channel_type='im', text='/menu')))
    else:
        cfg = dict(tenant_id=guid(1), client_id=guid(2))
        event = dict(protocolVersion=1, type='activity', envelopeId='env', botKey=guid(2), payload={
            'channelId': 'msteams', 'type': 'message', 'id': 'e1', 'text': '/menu',
            'conversation': {'conversationType': 'personal', 'id': 'a:dm'}, 'from': {'aadObjectId': guid(3), 'name': 'Alex Doyle'},
            'channelData': {'tenant': {'id': guid(1)}}, 'serviceUrl': 'https://smba.trafficmanager.net/amer/'})
    store.save_connector(dict(ConnectorId=cid, Active=1, Secret='xoxb-secret', ConfigJson=json.dumps(cfg)), 'owner')
    return store, store.get_connector(cid, with_secret=True), event


ME = {'slack_bot': 'U1', 'teams_bot': guid(3)}       # ...who the fixture's message is from: Alex Doyle
def other(event, kind, who):
    "The fixture's message, from another person of the same workspace or tenant, in their own private chat with the bot."
    p = event['payload']
    if kind == 'slack_bot': return dict(event, payload=dict(p, event_id='ev-' + who, event=dict(p['event'], user=who, channel='D' + who)))
    return dict(event, payload=dict(p, id='e-' + who, **{'from': {'aadObjectId': who, 'name': 'Ray Colton'}}, conversation=dict(p['conversation'], id='a:' + who)))


def pressed(bot):
    "His message to the bot, then his press on it under Phone & chats (Use this chat) -> (store, the card as it is now, the message)."
    s, c, event = bot
    with patch.object(bots, '_post'): assert bots.receive(s, c, event)
    ra.use_chat(s, c['Type'], ME[c['Type']])
    return s, s.get_connector(c['ConnectorId'], with_secret=True), event


def test_a_first_message_pairs_nothing_until_his_press(bot):
    """A: the Telegram road. The card asks for no user ID; a private message to the bot is only offered under Phone & chats, and his press on it
    pairs that person's chat - a colleague's message is offered beside his, and is never heard, before the press or after."""
    s, c, event = bot
    kind, cid, mate = c['Type'], c['ConnectorId'], 'U2' if c['Type'] == 'slack_bot' else guid(4)
    row = lambda: next(r for r in ra.doorway_state(s) if r['channel'] == kind)
    assert row()['options'] == [] and not row()['chat']
    with patch.object(ra, 'intercept') as heard, patch.object(bots, '_post') as post:
        assert bots.receive(s, c, event) and bots.receive(s, c, other(event, kind, mate))
        assert bots.receive(s, c, event)
        heard.assert_not_called()                                   # ...nothing either of them wrote is read
        assert [k.args[2] for k in post.call_args_list] == [ra.choose_here()] * 2          # ...each told once where a chat is chosen
    assert not ra.doorways(s) and not ra.chat_of(s.get_connector(cid, with_secret=True))
    assert [o['to'] for o in row()['options']] == [ME[kind], mate] and all(o['mine'] for o in row()['options'])
    with pytest.raises(ValueError): ra.use_chat(s, kind, 'U9' if kind == 'slack_bot' else guid(9))        # ...a chat that never wrote is no pick
    chat = ra.use_chat(s, kind, ME[kind])['chat']
    live = s.get_connector(cid, with_secret=True)
    assert chat == ra.chat_of(live) == bots.identity(live) and ra.doorway(s, kind)['ConnectorId'] == cid
    assert bots.route(s, chat)['id'] == ('D1' if kind == 'slack_bot' else 'a:dm') and row()['options'] == []
    with patch.object(ra, 'intercept', return_value=True) as heard, patch.object(bots, '_post') as post:
        assert not bots.receive(s, c, other(event, kind, mate))     # ...his colleague, after the press: not heard, not kept, not answered
        heard.assert_not_called(); post.assert_not_called()
        assert bots.receive(s, c, event)
        heard.assert_called_once()
    assert row()['options'] == []
    ra.use_chat(s, kind, '')                                        # ...his disconnect: nobody's chat again
    with patch.object(ra, 'intercept') as heard, patch.object(bots, '_post'):
        assert bots.receive(s, c, event)
        heard.assert_not_called()
    assert not ra.doorways(s) and [o['to'] for o in row()['options']] == [ME[kind]]


def test_a_tap_or_a_command_pairs_nothing(bot):
    s, c, event = bot
    if c['Type'] == 'slack_bot':
        tries = [dict(type='slash_commands', payload=dict(command='/taskuary', team_id='T1', user_id='U1', channel_id='D1', trigger_id='t1', text='menu')),
                 dict(type='interactive', payload=dict(type='block_actions', team={'id': 'T1'}, user={'id': 'U1'}, channel={'id': 'D1'},
                      actions=[dict(action_id='taskuary_pick', value='x', action_ts='2')]))]
    else: tries = [dict(event, payload=dict(event['payload'], id='e2', text='', value={'taskuary_pick': 'x'}))]
    with patch.object(ra, 'intercept') as heard, patch.object(bots, '_post') as post:
        for e in tries: assert not bots.receive(s, c, e)
        heard.assert_not_called(); post.assert_not_called()
    assert not bots.seen(s, c)


def test_no_bot_row_until_it_is_connected_and_only_teams_beside_hipaa_ai():
    "E and D: an unused bot is no row under Phone & chats; where HIPAA AI is his engine Slack's is not offered, listed or run, and Teams' is."
    s = MemoryStore()
    assert not [r for r in ra.doorway_state(s) if r['channel'] in bots.KINDS]
    assert ra.walk_options(s)[ra.WALK_KEY]['Options'] == ['both', 'whatsapp', 'telegram']
    cid = s.get_connector_by_type('slack_bot')['ConnectorId']
    s.save_connector(dict(ConnectorId=cid, Active=1, Secret='xoxb-secret', ConfigJson=json.dumps(dict(workspace_id='T1', app_token='xapp-secret'))), 'owner')
    assert [r['channel'] for r in ra.doorway_state(s) if r['channel'] in bots.KINDS] == ['slack_bot']
    assert ra.walk_options(s)[ra.WALK_KEY]['Options'] == ['both', 'whatsapp', 'telegram', 'slack_bot']
    assert {c['Type'] for c in bots.cards(s, s.list_connectors())} >= set(bots.KINDS)
    s.save_connector(dict(ConnectorId=s.get_connector_by_type('hipaa_ai')['ConnectorId'], Active=1, Secret='code'), 'owner')
    assert not [r for r in ra.doorway_state(s) if r['channel'] in bots.KINDS]
    assert {c['Type'] for c in bots.cards(s, s.list_connectors())} & set(bots.KINDS) == {'teams_bot'}
    with patch.object(bots, '_Listener') as listener:
        bots.reconcile(s, s.list_connectors())
        listener.assert_not_called()
    s.save_connector(dict(ConnectorId=s.get_connector_by_type('teams_bot')['ConnectorId'], Active=1, Secret='value',
                          ConfigJson=json.dumps(dict(tenant_id=guid(1), client_id=guid(2)))), 'owner')
    assert [r['channel'] for r in ra.doorway_state(s) if r['channel'] in bots.KINDS] == ['teams_bot']
    with patch.object(bots, '_Listener') as listener, patch.object(bots, '_workers', {}):
        bots.reconcile(s, s.list_connectors())
        assert {x.args[1]['Type'] for x in listener.call_args_list} == {'teams_bot'}


def test_private_inbound_only(bot):
    s, c, event = pressed(bot)
    p = event['payload']
    if c['Type'] == 'slack_bot':
        bad = [(p, 'team_id', 'T2')] + [(p['event'], k, v) for k, v in
               [('user', 'U2'), ('channel_type', 'mpim'), ('channel', 'C1'), ('subtype', 'message_changed'), ('bot_id', 'B')]]
        assert 'xapp-secret' not in guard.masked_config(c)['ConfigJson']
    else:
        bad = [(p['from'], 'aadObjectId', guid(4)), (p['channelData']['tenant'], 'id', guid(5)),
               (event, 'botKey', guid(6)), (p['conversation'], 'conversationType', 'groupChat'),
               (p, 'serviceUrl', 'https://smba.trafficmanager.net.example.org/'), (p, 'channelId', 'other')]
    with patch.object(ra, 'intercept') as heard, patch.object(bots, '_post') as post:
        for obj, key, value in bad:
            with patch.dict(obj, {key: value}): bots._dispatch(s, c, event)
        heard.assert_not_called(); post.assert_not_called()
    ra.use_chat(s, c['Type'], '')
    with patch.object(ra, 'intercept') as heard, patch.object(bots, '_post'):           # ...and with none paired, none of them is so much as offered
        for obj, key, value in bad[1 if c['Type'] == 'teams_bot' else 2:] + bad[:1 if c['Type'] == 'slack_bot' else 0]:
            with patch.dict(obj, {key: value}): bots._dispatch(s, c, event)
        heard.assert_not_called()
    assert not bots.seen(s, c) and not ra.doorways(s)


def test_real_shared_walk_and_single_use_buttons(bot):
    s, c, event = pressed(bot)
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
    s, c, event = pressed(bot)
    with patch.object(ra, 'intercept') as heard, patch.object(bots, '_post'):
        assert not bots.receive(s, c, event)        # ...paired, it still listens only during a walk
        chat = ra.chat_of(ra.doorway(s, kind))
        assert chat
        s.merge_connector_config(cid, {'owner_id': 'U2' if kind == 'slack_bot' else guid(4)})
        assert bots.receive(s, c, event)            # ...the pairing does not follow the change: his message is only offered again
        heard.assert_not_called()
        assert not ra.doorways(s)
        with pytest.raises(RuntimeError): bots.sender(kind)(s, chat, 'private', cid)


def test_socket_frames_ack_and_dispatch_once(bot):
    s, c, event = pressed(bot)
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
    s, c, event = pressed(bot)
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
    # ...words with a file: the words are taken, and the file said as not - never dropped in silence
    both = dict(file, payload=dict(file['payload'], **({'event_id': 'ev4', 'event': dict(file['payload']['event'], text='the total is off', files=[{'id': 'F1'}])} if kind == 'slack_bot' else {'id': 'e4', 'text': 'the total is off'})))
    with patch.object(bots, 'sender') as send, patch.object(ra, 'intercept', return_value=True) as heard:
        assert bots.receive(s, c, both)
        send.return_value.assert_called_once_with(s, chat, bots.TEXT_ONLY, c['ConnectorId']); heard.assert_called_once()
    with patch.object(ra, 'intercept', return_value=True) as heard:
        assert bots.receive(s, c, moved)
        heard.assert_called_once()
    assert bots.route(s, chat)['id'] == ('D9' if kind == 'slack_bot' else 'a:dm2')
