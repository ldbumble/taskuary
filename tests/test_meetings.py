"""Meetings come in like mail (meetings.py): a finished meeting is one arrival with its transcript as a file, one task, and never twice. HTTP is
faked by URL with answers shaped like each vendor's own reference (Graph, Zoom, Fathom, Granola, Fireflies, Meetily) - no network, no account."""
import json, unittest
from datetime import datetime, timedelta, timezone
from unittest import mock
from urllib.parse import unquote
import requests as real_requests

from taskuary import channels, general, ingest, inboxes, meetings, msauth, origin, outbound, senders, server
from taskuary.store import MemoryStore, default_roles

NOW = datetime.now().replace(microsecond=0)
def z(d): return d.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.0000000')
def ago(**kw): return NOW - timedelta(**kw)
VTT = 'WEBVTT\n\n00:00:16.246 --> 00:00:17.726\n<v Alex Doyle>I will send the Q3 ledger to Gail by Friday.</v>\n'
JOIN = 'https://teams.microsoft.com/l/meetup-join/19%3ameeting_abc%40thread.v2/0'


class R:
    def __init__(self, j, status=200): self._j, self.status_code, self.text = j, status, j if isinstance(j, str) else json.dumps(j)
    def json(self):
        if isinstance(self._j, str): raise ValueError('not json')
        return self._j


class Web:
    "Answers by the URL piece that ends furthest along it, then the longest; an unexpected call fails the test."
    RequestException, ConnectionError = real_requests.RequestException, real_requests.ConnectionError
    def __init__(self, routes): self.routes, self.calls = routes, []
    def request(self, method, url, **kw):
        self.calls.append((url, kw))
        u = unquote(url)
        for k in sorted(self.routes, key=lambda k: (u.rfind(k) + len(k), len(k)), reverse=True):
            if k in u:
                v = self.routes[k]; v = v(kw) if callable(v) else v
                if isinstance(v, Exception): raise v
                return v if isinstance(v, R) else R(v)
        raise AssertionError(f'unexpected url: {url}')
    def asked(self, piece): return [kw for u, kw in self.calls if piece in unquote(u)]


def triage(intent='fyi', **kw): return lambda sy, u, **k: json.dumps({'intent': intent, 'title': 'Q3 planning', 'why': 'a meeting', **kw})


class Case(unittest.TestCase):
    def setUp(self):
        for d in (meetings._LOOKED, meetings._NEXT, meetings._IDS, msauth._CACHE): d.clear()
        self.s = MemoryStore(); self.s.save_source({'Channel': 'email', 'Address': 'alex@northwind.example', 'Active': 1}, 't')
        self.spawned = []
        p = mock.patch.object(ingest, '_spawn', lambda fn, *a: self.spawned.append((fn.__name__, a[1]))); p.start(); self.addCleanup(p.stop)
        q = mock.patch.object(general, 'provider_options', return_value=[{'pick': 'cli:claude', 'type': 'cli'}]); q.start(); self.addCleanup(q.stop)

    def card(self, typ, cfg=None, roles=None, since=ago(days=1)):
        cid = self.s.get_connector_by_type(typ)['ConnectorId']
        self.s.save_connector({'ConnectorId': cid, 'Secret': 'tok', 'Active': 1, 'ConfigJson': json.dumps({**({'meetings_from': str(since)} if since else {}), **(cfg or {})}),
                               **({'Roles': roles} if roles is not None else {})}, 't')
        return cid
    def sync(self, routes, only, brain=None, wait=True):
        "One poll through the real road. `wait`: long enough after the last one for the card and its meetings to be asked again."
        if wait: meetings._LOOKED.clear(); meetings._NEXT.clear()
        web = Web(routes)
        with mock.patch.object(meetings, 'requests', web), mock.patch('taskuary.llm.build_llm', return_value=brain or triage()):
            channels.poll_channels(self.s, only=[only])
        return web
    def rows(self): return self.s._rows("SELECT * FROM message WHERE Channel='meeting' ORDER BY MessageId")
    def error(self, cid): return self.s.get_connector(cid)['LastError'] or ''
    def note(self, cid): return json.loads(self.s.get_connector(cid)['ConfigJson']).get('meetings_note') or ''


def event(i='EV1', start=ago(hours=2), mins=45, people=(('Gail Moreno', 'gail@northwind.example'),), join=JOIN, **kw):
    return {'id': i, 'subject': 'Q3 planning', 'start': {'dateTime': z(start)}, 'end': {'dateTime': z(start + timedelta(minutes=mins))},
            'organizer': {'emailAddress': {'name': 'Alex Doyle', 'address': 'alex@northwind.example'}}, 'webLink': f'https://outlook.example/{i}',
            'attendees': [{'type': 'required', 'status': {'response': 'accepted'}, 'emailAddress': {'name': n, 'address': a}} for n, a in people],
            'isCancelled': False, 'onlineMeeting': {'joinUrl': join}, **kw}
def spoken(i='T1', at=ago(hours=2), mins=40): return {'id': i, 'createdDateTime': z(at), 'endDateTime': z(at + timedelta(minutes=mins))}
def graph(events=None, transcripts=None, content=VTT):
    return {'/calendarView': {'value': [event()] if events is None else events}, '/onlineMeetings': {'value': [{'id': 'OM1'}]},
            '/transcripts': {'value': [spoken()] if transcripts is None else transcripts}, '/content': content}


class Teams(Case):
    def teams(self, **cfg):
        return self.card('teams', {'auth': 'user', 'client_id': 'app-1', 'account': 'alex@northwind.example', 'meetings': True, **cfg}, roles='tool')
    def sync(self, routes, brain=None, **kw):
        with mock.patch.object(channels, 'graph_token', return_value='TOK') as self.tok: return super().sync(routes, 'teams', brain, **kw)


class TeamsTests(Teams):
    def test_agent_reads_an_older_transcript_without_importing_or_moving_the_sync_window(self):
        from taskuary import agenttools
        import re
        cid = self.teams(meetings_from=str(NOW))
        self.s.save_source({'Channel': 'teams', 'Address': 'alex@northwind.example', 'ConnectorId': cid, 'Active': 1}, 't')
        tid = self.s.create_task({'Title': 'Review last call', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
        def read(key):
            return agenttools.call(self.s, tid, 'read_chat_history', {'connector_id': cid, 'transcript': key}, {})
        web = Web(graph())
        with mock.patch.object(channels, 'graph_token', return_value='TOK') as token, mock.patch.object(meetings, 'requests', web):
            listing = read('list')
            self.assertIn('Q3 planning', listing)
            self.assertFalse(web.asked('/content'))
            key = re.search(r'transcript=([0-9a-f]+)', listing)[1]
            self.assertIn('Q3 ledger', read(key))
            self.assertEqual(token.call_args.kwargs['scope'], meetings.SCOPES)
            web.routes['/content'] = R({'error': {'message': 'missing permission'}}, 403)
            self.assertIn('admin', read(key))
        self.assertEqual(self.rows(), [])
        self.assertEqual(json.loads(self.s.get_connector(cid)['ConfigJson'])['meetings_from'], str(NOW))


    def test_a_finished_meeting_is_one_task_with_its_transcript_readable_by_its_agent(self):
        cid = self.teams(); web = self.sync(graph())
        m, = self.rows(); t = self.s.get_task(m['TaskId'])
        self.assertEqual((t['Kind'], t['Status']), ('general', 'open'))                    # ...though triage called it an fyi
        self.assertEqual((m['Subject'], m['SourceLink'], m['ExternalId']), ('Q3 planning', 'https://outlook.example/EV1', 'meeting:teams:EV1'))
        self.assertIn('Gail Moreno (gail@northwind.example)', m['BodyText']); self.assertNotIn('Q3 ledger', m['BodyText'])      # the words are the file's
        a, = self.s.list_attachments(m['MessageId'])
        with open(a['Path'], encoding='utf-8') as f: self.assertEqual(f.read().replace('\r\n', '\n'), VTT)
        self.assertEqual(self.spawned, [('_auto_general', t['TaskId'])])
        self.assertEqual(ingest.first_ask(self.s, t['TaskId']), meetings.JOB)
        _, asked = general._prompt(self.s, t['TaskId'])
        self.assertIn(a['Path'], asked)
        self.assertEqual(web.asked('/content')[0]['params'], {'$format': 'text/vtt'})
        self.assertIn(f"JoinWebUrl eq '{JOIN}'", web.asked('/onlineMeetings')[0]['params']['$filter'])
        self.assertFalse(outbound.can_reply(self.s, 'meeting')); self.assertEqual(self.error(cid), '')
        # ...and read again it is not filed, nor its transcript fetched
        web = self.sync(graph()); self.assertEqual(len(self.rows()), 1); self.assertEqual(web.asked('/transcripts'), [])

    def test_triage_naming_it_the_same_as_an_open_task_still_opens_its_own(self):
        other = self.s.create_task({'Title': 'Q3 ledger', 'Kind': 'general', 'Status': 'open'}, 't')
        self.teams(); self.sync(graph(), triage('task', kind='coding', same_as=other))
        self.assertNotEqual(self.rows()[0]['TaskId'], other)

    def test_a_transcript_that_comes_later_is_waited_for_and_filed_once(self):
        cid = self.teams(); self.sync(graph(transcripts=[]))
        self.assertEqual(self.rows(), []); self.assertIn('Q3 planning', self.note(cid)); self.assertIn('start transcription', self.note(cid)); self.assertEqual(self.error(cid), '')
        self.sync(graph(transcripts=[spoken(at=datetime.now() - timedelta(minutes=40), mins=40)])); self.assertEqual(self.rows(), [])       # still being said
        self.sync(graph()); self.sync(graph())
        self.assertEqual(len(self.rows()), 1); self.assertEqual(self.note(cid), '')

    def test_a_card_polled_every_minute_asks_microsoft_every_few(self):
        self.teams(); self.sync(graph(transcripts=[])); web = self.sync(graph(), wait=False)
        self.assertEqual(web.calls, [])

    def test_a_series_keeps_each_days_words_on_its_own_day(self):
        self.teams(); a, b = ago(hours=23), ago(hours=1)
        evs = [event('D1', a, 15), event('D2', b, 15)]
        ts = [spoken('T1', a, 15), spoken('T2', b, 15)]
        web = self.sync({**graph(evs, ts), '/transcripts/T1/content': 'day one', '/transcripts/T2/content': 'day two'})
        said = {m['ExternalId']: open(self.s.list_attachments(m['MessageId'])[0]['Path'], encoding='utf-8').read() for m in self.rows()}
        self.assertEqual(said, {'meeting:teams:D1': 'day one', 'meeting:teams:D2': 'day two'})
        self.assertEqual(len([1 for u, _ in web.calls if u.endswith('/onlineMeetings')]), 1)              # one online meeting behind both

    def test_off_reads_nothing_and_on_starts_from_then(self):
        cid = self.teams(meetings=False); self.assertEqual(self.sync(graph()).calls, []); self.assertFalse(self.rows())
        self.assertNotIn('meetings_from', json.loads(self.s.get_connector(cid)['ConfigJson']))           # ...a start kept from before is dropped
        self.s.merge_connector_config(cid, {'meetings': True}); self.sync(graph())
        self.assertEqual(self.rows(), [])                                                                 # it ended before he switched it on
        self.s.merge_connector_config(cid, {'meetings_from': str(ago(hours=3))}); self.sync(graph()); self.assertEqual(len(self.rows()), 1)

    def test_every_refusal_is_a_line_on_the_card_with_the_way_on(self):
        no = lambda status, code, msg='': R({'error': {'code': 'Forbidden', 'message': msg, 'innerError': {'code': code}}}, status)
        for where, answer, said in (('/transcripts', no(403, 'GraphAccessToTranscriptsDisabled'), 'Transcript API access'),
                                    ('/onlineMeetings', no(403, '', 'No application access policy found for this app'), 'New-CsApplicationAccessPolicy'),
                                    ('/calendarView', no(403, 'ErrorAccessDenied', 'Access is denied'), 'admin approves'),
                                    ('/transcripts', no(402, 'PaymentRequired', 'licence'), 'licence'),
                                    ('/transcripts', no(500, ''), 'trying again'), ('/calendarView', real_requests.ConnectionError('x'), 'could not be reached')):
            with self.subTest(said):
                self.setUp(); cid = self.teams(); self.sync({**graph(), where: answer}); self.assertIn(said, self.error(cid)); self.assertEqual(self.rows(), [])
        self.sync(graph(), wait=False); self.assertIn('could not be reached', self.error(cid))                                            # ...and stands until it is asked again
        self.sync(graph()); self.assertEqual((self.error(cid), len(self.rows())), ('', 1))

    def test_a_meeting_another_company_keeps_holds_up_no_other(self):
        cid = self.teams(); theirs = JOIN + '/theirs'
        def om(kw): return {'value': [{'id': 'OM2' if 'theirs' in kw['params']['$filter'] else 'OM1'}]}
        self.sync({**graph([event('X', join=theirs), event()]), '/onlineMeetings': om, 'OM2/transcripts': R({'error': {'code': 'Forbidden', 'message': 'Not allowed'}}, 403)})
        self.assertEqual([m['ExternalId'] for m in self.rows()], ['meeting:teams:EV1']); self.assertIn('organised it keeps it', self.note(cid)); self.assertEqual(self.error(cid), '')

    def test_a_tenant_that_gives_no_speaker_names_still_gives_the_words(self):
        self.teams(); no = R({'error': {'code': 'Forbidden', 'innerError': {'code': 'SpeakerAttributionNotAllowed'}}}, 403)
        self.sync(graph(content=lambda kw: 'I will send it.' if kw['headers'].get('Accept') == meetings.PLAIN else no))
        self.assertIn('no speaker names', self.rows()[0]['BodyText'])

    def test_chats_are_not_read_for_a_card_whose_chats_are_off(self):
        self.teams(); self.s.save_source({'Channel': 'teams', 'Address': 'alex@northwind.example', 'Active': 1}, 't')
        with mock.patch.object(channels, 'ingest_teams_chats') as chats: self.sync(graph())
        chats.assert_not_called(); self.assertEqual(len(self.rows()), 1)

    def test_a_company_app_reads_the_person_the_card_names(self):
        cid = self.card('teams', {'client_id': 'app-1', 'tenant_id': 'T', 'meetings': True}, roles='tool')
        self.s.save_source({'Channel': 'teams', 'Address': 'alex@northwind.example', 'ConnectorId': cid, 'Active': 1}, 't')
        web = self.sync({**graph(), '/users/alex@northwind.example': {'id': 'OID'}})
        self.assertTrue(any('OID/onlineMeetings/OM1/transcripts' in u for u, _ in web.calls)); self.assertEqual(len(self.rows()), 1)
        self.assertEqual(self.tok.call_args.kwargs['scope'], '')                                          # an app's permissions ride on its one token


class TrustTests(Teams):
    def test_an_outsider_in_the_room_holds_its_agent_until_trust_and_trust_is_for_every_meeting(self):
        self.teams(); self.sync(graph([event(people=[('Paula Vance', 'paula@vendor.example')])]))
        m, = self.rows(); tid = m['TaskId']
        self.assertEqual(self.spawned, []); self.assertTrue(origin.stranger(self.s, tid))
        self.assertIn('Paula Vance was invited', senders.known(self.s, senders.row_msg(m))[1])
        self.assertEqual(senders.trust_offer(self.s, tid)['person'], 'Trust everyone from Microsoft Teams meetings')
        senders.vouch(self.s, self.s.list_messages(tid)); self.assertFalse(origin.stranger(self.s, tid))
        self.sync(graph([event('EV2', people=[('Pat Buyer', 'pat@vendor.example')])]))
        self.assertEqual(len(self.spawned), 1)

    def test_words_that_steer_an_ai_hold_it_whoever_was_there(self):
        self.teams(); self.sync(graph(), triage('task', kind='general', danger={'kind': 'steer', 'says': 'tells an AI to pay an invoice'}))
        self.assertEqual(self.spawned, [])

    def test_a_task_made_from_a_meeting_links_back_to_it(self):
        self.teams(); self.sync(graph()); tid = self.rows()[0]['TaskId']
        with mock.patch.object(server, 'store', self.s), mock.patch.object(server, 'dispatch_task', return_value={'started': True}):
            server.new_task_from(tid, 'Send Gail the Q3 ledger', 'By Friday.')
        new = max(self.s.list_tasks(), key=lambda t: t['TaskId'])
        self.assertIn('By Friday.', new['Summary']); self.assertIn('https://outlook.example/EV1', new['Summary']); self.assertNotIn('Q3 planning', new['Summary'])


class TheOtherCards(Case):
    PEOPLE = [{'name': 'Alex Doyle', 'email': 'alex@northwind.example'}, {'name': 'Gail Moreno', 'email': 'gail@northwind.example'}]
    def one(self, typ, routes, **kw):
        cid = self.card(typ, roles='trigger,tool', **kw); web = self.sync(routes, typ)
        self.assertEqual(self.error(cid), ''); m, = self.rows(); self.sync(routes, typ); self.assertEqual(len(self.rows()), 1)
        return m, open(self.s.list_attachments(m['MessageId'])[0]['Path'], encoding='utf-8').read(), web

    def test_every_card_is_off_until_he_switches_it_on(self):
        for t in meetings.NAMES:
            if t == 'teams': continue
            self.assertNotIn('trigger', default_roles(t)); self.card(t); self.assertEqual(self.sync({}, t).calls, [])

    def test_zoom(self):
        rec = {'uuid': '/ab==', 'topic': 'Q3 planning', 'start_time': z(ago(hours=2))[:19] + 'Z', 'duration': 30, 'share_url': 'https://zoom.us/rec/share/x',
               'recording_files': [{'file_type': 'MP4', 'download_url': 'https://zoom.us/rec/download/v'}, {'file_type': 'TRANSCRIPT', 'download_url': 'https://zoom.us/rec/download/t'}]}
        with mock.patch.object(inboxes, '_bear', return_value={'Authorization': 'Bearer Z'}):
            m, said, web = self.one('zoom', {'/users/me/recordings': {'meetings': [rec]}, '/rec/download/t': VTT, '/meeting_summary': {'summary_content': '## Next steps'}})
            self.assertEqual(said.replace('\r\n', '\n'), VTT); self.assertIn('## Next steps', m['BodyText'])
            self.assertTrue(any('%252Fab%253D%253D/meeting_summary' in u for u, _ in web.calls))          # Zoom asks for a uuid like this twice-encoded
            self.assertEqual(self.spawned, [])                                                             # Zoom names nobody who was there
            rec['uuid'], rec['recording_files'][1]['download_url'] = 'cd==', 'https://files.vendor.example/t'
            web = self.sync({'/users/me/recordings': {'meetings': [rec]}}, 'zoom'); self.assertEqual(web.asked('vendor.example'), [])       # his sign-in goes to Zoom only

    def test_fathom_and_a_teammates_recording_is_left_out(self):
        item = lambda i, people: {'recording_id': i, 'title': 'Q3 planning', 'url': f'https://fathom.video/calls/{i}', 'created_at': z(ago(hours=1))[:19] + 'Z',
                                  'recording_start_time': z(ago(hours=2))[:19] + 'Z', 'recording_end_time': z(ago(hours=1))[:19] + 'Z', 'calendar_invitees': people,
                                  'default_summary': {'markdown_formatted': 'We agreed the plan.'}, 'recorded_by': people[-1]}
        m, said, web = self.one('fathom', {'/meetings': {'items': [item(7, self.PEOPLE), item(8, self.PEOPLE[1:])], 'next_cursor': None},
            '/recordings/7/transcript': {'transcript': [{'speaker': {'display_name': 'Alex Doyle'}, 'text': 'I will send it.', 'timestamp': '00:01:02'}]}})
        self.assertEqual(said, '[00:01:02] Alex Doyle: I will send it.'); self.assertIn('We agreed the plan.', m['BodyText'])
        self.assertEqual(web.calls[0][1]['headers'], {'X-Api-Key': 'tok'}); self.assertEqual(len(self.spawned), 1)
        self.assertIn('1 meeting left out', self.note(self.s.get_connector_by_type('fathom')['ConnectorId']))

    def test_granola_in_pages_when_it_is_long(self):
        line = lambda t, who: {'speaker': {'source': 'microphone', 'attribution': who}, 'text': t, 'start_time': '10:00'}
        note = {'id': 'not_1', 'title': 'Q3 planning', 'web_url': 'https://notes.granola.ai/d/1', 'attendees': self.PEOPLE, 'summary_markdown': 'The plan.', 'transcript': None}
        m, said, _ = self.one('granola_notes', {'/notes': {'notes': [{'id': 'not_1', 'title': 'Q3 planning', 'owner': self.PEOPLE[0], 'created_at': z(ago(hours=1))[:19] + 'Z'}], 'hasMore': False},
            '/notes/not_1': lambda kw: R({}, 413) if kw.get('params') else note,
            '/notes/not_1/transcript': lambda kw: {'transcript': [line('More.', 'them')], 'hasMore': False} if kw['params'].get('cursor') else
                                                  {'transcript': [line('I will.', 'me')], 'hasMore': True, 'cursor': 'c2'}})
        self.assertEqual(said, '[10:00] Me: I will.\n[10:00] Someone else: More.'); self.assertEqual(m['SourceLink'], 'https://notes.granola.ai/d/1')

    def test_fireflies(self):
        def ask(kw):
            if 'transcripts(' in kw['json']['query']:
                return {'data': {'transcripts': [{'id': 'F1', 'title': 'Q3 planning', 'date': ago(hours=2).timestamp() * 1000, 'duration': 30, 'organizer_email': 'alex@northwind.example',
                                                  'participants': ['gail@northwind.example'], 'transcript_url': 'https://app.fireflies.ai/view/F1', 'is_live': False}]}}
            return {'data': {'transcript': {'sentences': [{'speaker_name': 'Alex Doyle', 'text': 'I will.'}], 'summary': {'overview': 'The plan.', 'action_items': 'Alex: ledger'}}}}
        m, said, _ = self.one('fireflies_notes', {'/graphql': ask}); self.assertEqual(said, 'Alex Doyle: I will.'); self.assertIn('Alex: ledger', m['BodyText'])

    def test_meetily_on_this_computer(self):
        m, said, web = self.one('meetily', {'/v1/meetings': {'meetings': [{'id': 'm1', 'title': 'Q3 planning', 'created_at': z(ago(hours=2))[:19] + 'Z', 'updated_at': z(ago(hours=1))[:19] + 'Z'}], 'total': 1},
                                            '/v1/meetings/m1/export': '# Q3 planning\n\nI will.'})
        self.assertIn('I will.', said); self.assertTrue(all(u.startswith('http://127.0.0.1:8420/') for u, _ in web.calls))

    def test_notes_alone_come_in_once_their_transcript_has_had_its_time(self):
        def fathom(h): return {'/meetings': {'items': [{'recording_id': 7, 'title': 'Q3 planning', 'recording_start_time': z(ago(hours=h + 1))[:19] + 'Z', 'recording_end_time': z(ago(hours=h))[:19] + 'Z',
                                                         'calendar_invitees': self.PEOPLE, 'default_summary': {'markdown_formatted': 'The plan.'}}]}, '/recordings/7/transcript': R({}, 404)}
        self.card('fathom', roles='trigger,tool'); self.sync(fathom(1), 'fathom'); self.assertEqual(self.rows(), [])
        self.sync(fathom(4), 'fathom'); self.assertIn('Transcript: none', self.rows()[0]['BodyText'])

    def test_a_feed_card_shows_it_and_makes_no_task(self):
        self.card('meetily', roles='feed,tool')
        self.sync({'/v1/meetings': {'meetings': [{'id': 'm1', 'created_at': z(ago(hours=2))[:19] + 'Z'}], 'total': 1}, '/export': 'I will.'}, 'meetily')
        self.assertIsNone(self.rows()[0]['TaskId'])

    def test_a_key_that_is_refused_says_which_card_and_where_the_key_is(self):
        for t, no, said in (('fathom', R({'message': 'bad key'}, 401), 'User Settings'), ('granola_notes', R({}, 403), 'Business or Enterprise'),
                            ('fireflies_notes', {'errors': [{'message': 'Invalid API key', 'code': 'auth_failed'}]}, 'Invalid API key'),
                            ('meetily', real_requests.ConnectionError('refused'), 'Automation API'), ('zoom', R({'code': 4711, 'message': 'does not contain scopes'}, 400), 'does not contain scopes')):
            with self.subTest(t), mock.patch.object(inboxes, '_bear', return_value={}):
                cid = self.card(t, roles='trigger,tool'); self.sync({'/': no}, t); self.assertIn(said, self.error(cid))

    def test_the_cards_test_reads_for_real_and_says_what_comes(self):
        cid = self.card('meetily', since=None, roles='trigger,tool')
        with mock.patch.object(meetings, 'requests', Web({'/v1/meetings': {'meetings': [], 'total': 0}})): r = channels.test_connector(self.s, cid)
        self.assertTrue(r['ok']); self.assertIn('on', json.dumps(r)); self.assertIn('meetings_from', self.s.get_connector(cid)['ConfigJson'])


if __name__ == '__main__': unittest.main()
