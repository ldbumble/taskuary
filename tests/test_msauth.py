"""Sign in with Microsoft (msauth.py + the /ms endpoints): a regular user connects Outlook
in the browser (or, as a fallback, a code) with their own account, through their company's own app registration - no secret."""
import base64, hashlib, html, json, unittest
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient
from taskuary import msauth, server, channels, store as store_mod

c = TestClient(server.app)


class R:
    def __init__(self, code, body): self.status_code, self._b = code, body; self.headers = {'content-type': 'application/json'}; self.text = json.dumps(body)
    def json(self): return self._b
    def raise_for_status(self):
        if self.status_code >= 400: raise RuntimeError(self.status_code)


CFG = {'client_id': 'app-1'}


class DeviceFlowTests(unittest.TestCase):
    def test_start_returns_what_the_user_needs_and_what_we_poll_with(self):
        with mock.patch('requests.post', return_value=R(200, {'device_code': 'D', 'user_code': 'ABCD-1234', 'verification_uri': 'https://microsoft.com/devicelogin',
                                                              'expires_in': 900, 'interval': 5, 'message': 'go'})) as p:
            d = msauth.device_start(CFG)
        self.assertEqual((d['user_code'], d['device_code'], d['interval']), ('ABCD-1234', 'D', 5))
        self.assertIn('/common/oauth2/v2.0/devicecode', p.call_args[0][0]); self.assertIn('Mail.Send', p.call_args[1]['data']['scope'])

    def test_no_app_id_is_said_plainly(self):
        with mock.patch.object(msauth, 'PUBLIC_CLIENT_ID', ''):
            with self.assertRaises(RuntimeError) as e: msauth.device_start({})
            self.assertIn("your own Microsoft app", str(e.exception)); self.assertIn('Outlook card', str(e.exception))
            self.assertIn('Outlook.com', str(e.exception)); self.assertNotIn('Directory (tenant) ID', str(e.exception))
            # a card signed in through an app Taskuary used to ship: its refresh says the same, before any call to Microsoft
            with mock.patch('requests.post') as p, self.assertRaises(RuntimeError) as e: msauth.refresh({'auth': 'user', '_kind': 'teams'}, 'RT')
            p.assert_not_called(); self.assertIn('Teams card needs your own', str(e.exception))

    def test_no_microsoft_app_ships_with_taskuary(self):
        """The owner, 2026-11-05: a company signs in through its own app, never one in somebody else's Azure."""
        import importlib, os
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop('TASKUARY_MS_CLIENT_ID', None)
            self.assertEqual(importlib.reload(msauth).PUBLIC_CLIENT_ID, '')
        importlib.reload(msauth)
        self.assertEqual(msauth.client_id({'client_id': ' app-9 '}), 'app-9')

    def test_the_ids_typed_on_the_card_are_checked_before_microsoft(self):
        ok = '1b2c3d4e-0000-0000-0000-000000000000'
        self.assertEqual(msauth.check_app(ok, ok), ''); self.assertEqual(msauth.check_app(ok, 'northwind.example'), '')
        self.assertIn('Application (client) ID', msauth.check_app('app-1', ok))
        self.assertIn('Directory (tenant) ID', msauth.check_app(ok, 'not a tenant!'))
        # an Outlook.com person's app is open to personal accounts: no tenant to type, blank is /common
        self.assertEqual(msauth.check_app(ok, ''), ''); self.assertEqual(msauth.check_app(ok, None), ''); self.assertEqual(msauth.check_app(ok, 'consumers'), '')

    def test_a_blank_tenant_is_common_and_an_app_for_personal_accounts_only_moves_to_consumers(self):
        """A regular Outlook.com person (the owner, 2026-11-09: "sign in with device in outlook does not work any more ... for regular
        users"): no account-type choice on the card - a blank tenant asks /common, and Microsoft's own answer for an app registered
        for personal accounts only (AADSTS9002331) moves the sign-in to /consumers."""
        self.assertEqual(msauth.tenant(CFG), 'common'); self.assertEqual(msauth.tenant({**CFG, 'tenant_id': ' '}), 'common')
        only = R(400, {'error': 'invalid_request', 'error_description': 'AADSTS9002331: Application is configured for use by Microsoft Account users only. Please use the /consumers endpoint to serve this request.'})
        ok = R(200, {'device_code': 'D', 'user_code': 'ABCD-1234', 'verification_uri': 'https://microsoft.com/devicelogin'})
        with mock.patch('requests.post', side_effect=[only, ok]) as p: d = msauth.device_start(CFG)
        self.assertEqual((d['user_code'], d['tenant']), ('ABCD-1234', 'consumers'))
        self.assertEqual([('/common/' in a[0][0], '/consumers/' in a[0][0]) for a in p.call_args_list], [(True, False), (False, True)])
        self.assertEqual(msauth.personal_door({**CFG, 'tenant_id': 'consumers'}, 'AADSTS9002331'), None, 'asked once, never a loop')
        # a tenant the card names is the company's choice: told, never moved
        g = '1b2c3d4e-0000-0000-0000-00000000000b'
        with mock.patch('requests.post', return_value=only) as p, self.assertRaises(RuntimeError) as e: msauth.device_start({**CFG, 'tenant_id': g})
        self.assertEqual(p.call_count, 1); self.assertIn('personal Microsoft accounts only', str(e.exception)); self.assertIn('blank', str(e.exception))

    def test_microsoft_errors_about_a_personal_accounts_app_say_what_to_fix(self):
        """The refusals an Outlook.com person meets on their own app, said as the fix in that app - never the bare AADSTS line."""
        f = msauth._friendly
        # public client flows off: the device code asks for a secret, or says the app is not 'mobile'
        for d in ('AADSTS7000218: The request body must contain the following parameter: client_assertion or client_secret.',
                  "AADSTS70002: The provided client is not supported for this feature. The client application must be marked as 'mobile.'"):
            self.assertIn('Allow public client flows to Yes', f(d), d)
        # a wrong id, or an app that does not take personal accounts at /consumers
        self.assertIn('Supported account types include personal Microsoft accounts', f("AADSTS700016: Application with identifier 'x' was not found in the directory 'Microsoft Accounts'."))
        # a personal account on a single-tenant app: register it again, open to personal accounts, tenant blank
        for d in ("AADSTS50020: User account 'erin@northwind.example' from identity provider 'live.com' does not exist in tenant 'Default Directory'",
                  'AADSTS50194: Application is not configured as a multi-tenant application.'):
            self.assertIn('Any Entra ID Tenant + Personal Microsoft accounts', f(d), d); self.assertIn('Outlook.com', f(d), d)
        self.assertIn('leave the Directory (tenant) ID blank', f("AADSTS50020: User account from identity provider 'live.com' does not exist in tenant"))
        for d in ('AADSTS9002332: Application is configured for use by Microsoft Entra users only. Please do not use the /consumers endpoint.',
                  'AADSTS70002: The client does not exist or is not enabled for consumers.'):
            self.assertIn('work or school accounts only', f(d), d)
        # ...and a refused device-code start says it too, not Microsoft's prose alone
        with mock.patch('requests.post', return_value=R(400, {'error': 'unauthorized_client', 'error_description': 'AADSTS7000218: The request body must contain client_secret'})):
            with self.assertRaises(RuntimeError) as e: msauth.device_start(CFG)
        self.assertIn('Allow public client flows', str(e.exception))

    def test_microsoft_errors_about_the_companys_app_say_what_to_fix(self):
        d = msauth._friendly("invalid_request: AADSTS50011: The redirect URI 'http://localhost:7787/api/ms/callback' specified in the request "
                             "does not match the redirect URIs configured for the application")
        self.assertIn('Mobile and desktop applications', d); self.assertIn('http://localhost/api/ms/callback', d); self.assertIn(':7787', d)
        self.assertIn('client) ID or the Directory (tenant) ID', msauth._friendly('AADSTS700016: Application with identifier was not found'))
        self.assertIn('Directory (tenant) ID', msauth._friendly('AADSTS50194: Application is not configured as a multi-tenant application'))
        self.assertIn('Allow public client flows', msauth._friendly('AADSTS7000218: The request body must contain client_assertion or client_secret'))

    def test_poll_is_pending_then_tokens_then_friendly_errors(self):
        with mock.patch('requests.post', return_value=R(400, {'error': 'authorization_pending'})):
            self.assertTrue(msauth.device_poll(CFG, 'D')['pending'])
        with mock.patch('requests.post', return_value=R(200, {'access_token': 'A', 'refresh_token': 'RT', 'expires_in': 3600})):
            self.assertEqual(msauth.device_poll(CFG, 'D')['refresh_token'], 'RT')
        with mock.patch('requests.post', return_value=R(400, {'error': 'expired_token'})):
            with self.assertRaises(RuntimeError) as e: msauth.device_poll(CFG, 'D')
        self.assertIn('expired', str(e.exception))
        with mock.patch('requests.post', return_value=R(400, {'error': 'invalid_grant', 'error_description': 'AADSTS65001: The user or administrator has not consented'})):
            with self.assertRaises(msauth.AdminConsent) as e: msauth.device_poll(CFG, 'D')   # its own kind: the server attaches the link
        self.assertIn('approval link', str(e.exception))

    def test_the_admin_link_is_a_consent_grant_on_our_app_id(self):
        u = msauth.admin_consent_url(CFG)
        self.assertTrue(u.startswith('https://login.microsoftonline.com/organizations/v2.0/adminconsent?'))
        q = parse_qs(urlsplit(u).query)
        self.assertEqual(q, {'client_id': ['app-1'], 'redirect_uri': ['http://localhost/api/ms/callback'],
                             'state': [msauth.ADMIN_STATE], 'scope': [msauth.SCOPES]})
        self.assertEqual(msauth.ADMIN_REDIRECT, 'http://localhost' + msauth.REDIRECT_PATH)
        self.assertIn('/contoso.example/v2.0/adminconsent?', msauth.admin_consent_url({**CFG, 'tenant_id': 'contoso.example'}))
        with mock.patch.object(msauth, 'PUBLIC_CLIENT_ID', ''), self.assertRaises(RuntimeError): msauth.admin_consent_url({})

    def test_access_token_is_cached_and_a_rotated_refresh_token_is_persisted(self):
        msauth._CACHE.clear(); saved = []
        msauth.on_rotate = lambda cid, rt: saved.append((cid, rt))
        try:
            with mock.patch('requests.post', return_value=R(200, {'access_token': 'A1', 'refresh_token': 'RT2', 'expires_in': 3600})) as p:
                self.assertEqual(msauth.access_token({**CFG, '_cid': 7}, 'RT1'), 'A1')
                self.assertEqual(msauth.access_token({**CFG, '_cid': 7}, 'RT1'), 'A1')     # cached: one HTTP call
            self.assertEqual(p.call_count, 1); self.assertEqual(saved, [(7, 'RT2')])
        finally: msauth.on_rotate = None; msauth._CACHE.clear()

    def test_meetings_ask_with_a_token_of_their_own_and_mail_and_chats_ask_exactly_as_before(self):
        """What a poll of an Outlook and a Teams card sends Microsoft is the same bytes with meetings off and on: the transcript scopes ride on
        one more request, so nobody already signed in has to consent again. A refusal of them is an admin's to lift, never a lapsed sign-in."""
        from taskuary import meetings
        s = store_mod.MemoryStore(); ids = {t: s.get_connector_by_type(t)['ConnectorId'] for t in ('outlook', 'teams')}
        base = {'auth': 'user', 'client_id': 'app-1', 'account': 'alex@northwind.example'}
        for t, i in ids.items(): s.save_connector({'ConnectorId': i, 'Secret': f'RT-{t}', 'Active': 1, 'ConfigJson': json.dumps({**base, 'granted_scope': msauth.scopes_for(t)})}, 't')
        def poll(refuse=False):
            msauth._CACHE.clear(); sent = []
            def post(url, **kw):
                sent.append((url, kw['data']))
                if refuse and 'Transcript' in kw['data']['scope']: return R(400, {'error': 'invalid_grant', 'error_description': 'AADSTS65001: The user or administrator has not consented'})
                return R(200, {'access_token': 'A', 'refresh_token': 'RT2', 'expires_in': 3600})
            with mock.patch('requests.post', side_effect=post), mock.patch.object(meetings, 'found_teams', None), \
                 mock.patch.dict(meetings.FOUND, teams=lambda st, card, a, b: [] if meetings.teams_token(st, card) else []):
                meetings._LOOKED.clear()
                for i in ids.values(): channels._poll_one(s, s.get_connector(i), False, 0, None)
            return sent
        ask = lambda t: {'client_id': 'app-1', 'refresh_token': f'RT-{t}', 'grant_type': 'refresh_token', 'scope': msauth.scopes_for(t)}
        url = 'https://login.microsoftonline.com/common/oauth2/v2.0/token'
        self.assertEqual(poll(), [(url, ask('outlook')), (url, ask('teams'))])                          # as it always was
        s.merge_connector_config(ids['teams'], {'meetings': True}); on = poll()
        self.assertEqual([x for x in on if 'Transcript' not in x[1]['scope']], [(url, ask('outlook')), (url, ask('teams'))])      # ...and is still, byte for byte
        self.assertEqual([x for x in on if 'Transcript' in x[1]['scope']], [(url, {**ask('teams'), 'scope': f'offline_access {meetings.SCOPES}'})])
        poll(refuse=True); err = s.get_connector(ids['teams'])['LastError']
        self.assertIn('approval link under What becomes work', err); self.assertFalse(msauth.lapsed(err))
        for sc in ('Transcript', 'OnlineMeetings'): self.assertNotIn(sc, msauth.SCOPES + msauth.TEAMS_SCOPES + msauth.TEAMS_CHAT + msauth.BASE_SCOPES)

    def test_two_polls_sharing_a_refresh_token_mint_once(self):
        """Outlook and Teams can borrow the same card. A parallel poll that minted twice
        would rotate the first token out from under the second."""
        import threading, time
        msauth._CACHE.clear()
        n = []
        def post(*a, **k):
            n.append(1); time.sleep(0.05)      # the sleep is the point: the mint takes long enough for the second poll to arrive in it
            return R(200, {'access_token': 'A1', 'refresh_token': 'RT1', 'expires_in': 3600})
        with mock.patch('requests.post', side_effect=post):
            got = [None, None]
            def one(i): got[i] = msauth.access_token(CFG, 'RT1')
            a = threading.Thread(target=one, args=(0,)); b = threading.Thread(target=one, args=(1,))
            a.start(); b.start(); a.join(); b.join()
        self.assertEqual(got, ['A1', 'A1'])
        self.assertEqual(len(n), 1)
        msauth._CACHE.clear()

    def test_graph_token_takes_the_signed_in_road(self):
        with mock.patch.object(msauth, 'access_token', return_value='DELEGATED') as a:
            self.assertEqual(channels.graph_token({'auth': 'user', 'client_id': 'x'}, 'RT'), 'DELEGATED')
        a.assert_called_once()


class EndpointTests(unittest.TestCase):
    def _outlook(self): return next(x for x in server.store.list_connectors() if x['Type'] == 'outlook')

    def test_sign_in_connects_the_card_as_the_person_and_adds_their_mailbox(self):
        cid = self._outlook()['ConnectorId']
        with mock.patch.object(msauth, 'device_start', return_value={'device_code': 'D', 'user_code': 'ABCD-1234', 'verification_uri': 'https://microsoft.com/devicelogin', 'expires_in': 900, 'interval': 5, 'message': ''}):
            d = c.post(f'/api/connectors/{cid}/ms/signin', json={'code': True}).json()
        self.assertEqual(d['user_code'], 'ABCD-1234'); self.assertNotIn('device_code', d)     # the device code never leaves the server
        with mock.patch.object(msauth, 'device_poll', return_value={'pending': True}):
            self.assertEqual(c.post(f'/api/connectors/{cid}/ms/poll', json={'flow': d['flow']}).json()['status'], 'pending')
        with mock.patch.object(msauth, 'device_poll', return_value={'access_token': 'A', 'refresh_token': 'RT', 'expires_in': 3600}), \
             mock.patch.object(msauth, 'me', return_value={'account': 'teammate@northwind.example', 'name': 'Sam R'}):
            r = c.post(f'/api/connectors/{cid}/ms/poll', json={'flow': d['flow']}).json()
        self.assertEqual((r['status'], r['account']), ('ok', 'teammate@northwind.example'))
        card = server.store.get_connector(cid, with_secret=True)
        cfg = json.loads(card['ConfigJson'])
        self.assertEqual((cfg['auth'], cfg['account'], card['Secret'], card['Active']), ('user', 'teammate@northwind.example', 'RT', 1))
        self.assertTrue(any(s['Channel'] == 'email' and s['Address'] == 'teammate@northwind.example' for s in server.store.list_sources()))
        self.assertEqual(c.post(f'/api/connectors/{cid}/ms/poll', json={'flow': d['flow']}).status_code, 404)   # a finished flow is gone
        # and out again
        self.assertTrue(c.post(f'/api/connectors/{cid}/ms/signout').json()['ok'])
        card = server.store.get_connector(cid, with_secret=True)
        self.assertNotIn('auth', json.loads(card['ConfigJson'])); self.assertFalse(card['Secret']); self.assertEqual(card['Active'], 0)

    def test_a_declined_sign_in_is_reported_not_raised(self):
        cid = self._outlook()['ConnectorId']
        with mock.patch.object(msauth, 'device_start', return_value={'device_code': 'D', 'user_code': 'X', 'verification_uri': 'u', 'expires_in': 9, 'interval': 1, 'message': ''}):
            flow = c.post(f'/api/connectors/{cid}/ms/signin', json={'code': True}).json()['flow']
        with mock.patch.object(msauth, 'device_poll', side_effect=RuntimeError('you declined the sign-in')):
            r = c.post(f'/api/connectors/{cid}/ms/poll', json={'flow': flow}).json()
        self.assertEqual((r['status'], r['detail']), ('error', 'you declined the sign-in'))

    def test_need_admin_approval_hands_the_user_the_link_to_forward(self):
        cid = self._outlook()['ConnectorId']
        with mock.patch.object(msauth, 'device_start', return_value={'device_code': 'D', 'user_code': 'X', 'verification_uri': 'u', 'expires_in': 9, 'interval': 1, 'message': ''}):
            flow = c.post(f'/api/connectors/{cid}/ms/signin', json={'code': True}).json()['flow']
        server._MSFLOWS[flow]['scope'] = msauth.BASE_SCOPES        # nothing optional asked: the refusal stands (no base-only retry)
        with mock.patch.object(msauth, 'device_poll', side_effect=msauth.AdminConsent('needs an admin')), mock.patch.object(msauth, 'PUBLIC_CLIENT_ID', 'app-1'):
            r = c.post(f'/api/connectors/{cid}/ms/poll', json={'flow': flow}).json()
        self.assertEqual(r['status'], 'error'); self.assertIn('adminconsent?client_id=app-1', r['admin_consent_url'])
        with mock.patch.object(msauth, 'PUBLIC_CLIENT_ID', 'app-1'):                       # and on request, before anyone fails
            self.assertIn('/v2.0/adminconsent?', c.get(f'/api/connectors/{cid}/ms/adminlink').json()['url'])
            asks = lambda q: parse_qs(urlsplit(c.get(f'/api/connectors/{cid}/ms/adminlink{q}').json()['url']).query)['scope'][0]
            self.assertNotIn('Transcript', asks('')); self.assertEqual(asks('?meetings=1'), f'{asks("")} Calendars.Read OnlineMeetings.Read OnlineMeetingTranscript.Read.All')
        with mock.patch.object(msauth, 'PUBLIC_CLIENT_ID', ''):
            self.assertEqual(c.get(f'/api/connectors/{cid}/ms/adminlink').status_code, 409)   # no app id yet: said, not a 500

    def test_teams_does_not_ride_another_accounts_sign_in(self):
        from taskuary.store import MemoryStore
        s = MemoryStore()
        o = s.get_connector_by_type('outlook'); t = s.get_connector_by_type('teams')
        s.save_connector({'ConnectorId': o['ConnectorId'], 'ConfigJson': json.dumps({'auth': 'user', 'account': 'me@x.com'}), 'Secret': 'RT', 'Active': 1}, 't')
        out = channels.test_connector(s, t['ConnectorId'])
        # a Teams card naming no account is not read through whichever Outlook card is first: it signs in itself
        self.assertFalse(out['ok']); self.assertIn('Sign in with Microsoft on this Teams card', out['detail'])


class BrowserSignInTests(unittest.TestCase):
    """THE DEFAULT SIGN-IN is the browser one - authorization code + PKCE, back to this server on localhost. Conditional Access in
    an enterprise tenant blocks the device-code flow (an IT department, 2026-10-27), so the code is the fallback the owner picks."""
    LOCAL = TestClient(server.app, client=('127.0.0.1', 50000))

    def setUp(self):
        server._MSFLOWS.clear(); msauth._CACHE.clear()
        BrowserSignInTests.n = getattr(BrowserSignInTests, 'n', 0) + 1
        self.n, self.who = BrowserSignInTests.n, f'erin+{BrowserSignInTests.n}@northwind.example'

    def _card(self, kind='outlook'):
        return server.store.save_connector({'Type': kind, 'Name': f'{kind} browser {self.n}', 'Active': 0}, 'test')

    def _start(self, cid, **body):
        with mock.patch.object(msauth, 'PUBLIC_CLIENT_ID', 'app-1'): d = c.post(f'/api/connectors/{cid}/ms/signin', json=body).json()
        self.assertEqual(d['mode'], 'browser'); self.assertNotIn('user_code', d)
        return d, parse_qs(urlsplit(d['url']).query)

    def _back(self, q, code='C', client=None, **extra):
        return (client or self.LOCAL).get('/api/ms/callback', params={'code': code, 'state': q['state'][0], **extra})

    def test_acropora_is_explicit_and_only_saved_after_success(self):
        for kind, tenant, scope in [('outlook', 'common', 'Mail.Send'), ('teams', 'organizations', 'ChatMessage.Send')]:
            cid = self._card(kind)
            previous = {'tenant_id': 'old.example', 'client_id': '12345678-1234-1234-1234-123456789abc'}
            server.store.merge_connector_config(cid, previous)
            d, q = self._start(cid, acropora=True)
            self.assertEqual(q['client_id'], [msauth.ACROPORA_CLIENT_ID])
            self.assertIn(f'/{tenant}/oauth2/', d['url'])
            self.assertIn(scope, q['scope'][0].split())
            link = c.get(f'/api/connectors/{cid}/ms/adminlink?acropora=true').json()['url']
            self.assertEqual(parse_qs(urlsplit(link).query)['client_id'], q['client_id'])
            self.assertEqual(json.loads(server.store.get_connector(cid)['ConfigJson']), previous)
            with mock.patch.object(msauth, 'code_redeem', return_value={'access_token': 'A', 'refresh_token': 'RT'}), \
                 mock.patch.object(msauth, 'me', return_value={'account': self.who, 'name': 'Erin'}), \
                 mock.patch.object(server, '_poll_reports'):
                self.assertIn('Signed in', self._back(q).text)
            saved = json.loads(server.store.get_connector(cid)['ConfigJson'])
            self.assertEqual((saved['client_id'], saved['tenant_id']), (msauth.ACROPORA_CLIENT_ID, tenant))

    def test_the_companys_own_app_typed_on_the_card_is_what_signs_in_and_stays_on_the_card(self):
        cid, app, tid = self._card(), '1b2c3d4e-0000-0000-0000-00000000000a', '1b2c3d4e-0000-0000-0000-00000000000b'
        with mock.patch.object(msauth, 'PUBLIC_CLIENT_ID', ''):
            r = c.post(f'/api/connectors/{cid}/ms/signin', json={})
            self.assertEqual(r.status_code, 409); self.assertIn('Application (client) ID', r.json()['detail'])   # setup, said plainly
            r = c.post(f'/api/connectors/{cid}/ms/signin', json={'client_id': 'not-a-guid', 'tenant_id': tid})
            self.assertEqual(r.status_code, 409); self.assertNotIn('client_id', json.loads(server.store.get_connector(cid)['ConfigJson'] or '{}'))
            d = c.post(f'/api/connectors/{cid}/ms/signin', json={'client_id': app, 'tenant_id': tid}).json()
            u = urlsplit(d['url'])
            self.assertEqual((parse_qs(u.query)['client_id'][0], u.path), (app, f'/{tid}/oauth2/v2.0/authorize'))
            self.assertEqual({k: json.loads(server.store.get_connector(cid)['ConfigJson'])[k] for k in ('client_id', 'tenant_id')},
                             {'client_id': app, 'tenant_id': tid})
            with mock.patch('taskuary.msauth.requests.post', return_value=R(200, {'device_code': 'D', 'user_code': 'ABCD-1234', 'verification_uri': 'u'})) as p:
                self.assertEqual(c.post(f'/api/connectors/{cid}/ms/signin', json={'code': True}).json()['user_code'], 'ABCD-1234')
            self.assertEqual((p.call_args[1]['data']['client_id'], f'/{tid}/oauth2/v2.0/devicecode' in p.call_args[0][0]), (app, True))   # the code road: the same app
            row = next(x for x in c.get('/api/connectors').json()['data'] if x['ConnectorId'] == cid)
            self.assertEqual(row['MsApp'], 'card'); self.assertTrue(row['MsRedirect'].endswith('/api/ms/callback'))
            bare = self._card(); row = next(x for x in c.get('/api/connectors').json()['data'] if x['ConnectorId'] == bare)
            self.assertEqual(row['MsApp'], '')

    def test_an_outlook_com_app_needs_only_its_client_id_and_finds_its_own_door(self):
        """A personal-accounts app on the card with no tenant: the sign-in starts through /common; Microsoft's AADSTS9002331 sends
        this same tab on through /consumers, and the card keeps consumers - on both roads."""
        cid, app = self._card(), '1b2c3d4e-0000-0000-0000-00000000000c'
        self.addCleanup(server.store.set_connector_config, cid, {})      # a card holding an app lends it to every bare Teams card after
        with mock.patch.object(msauth, 'PUBLIC_CLIENT_ID', ''):
            d = c.post(f'/api/connectors/{cid}/ms/signin', json={'client_id': app}).json()
            self.assertTrue(d['url'].startswith('https://login.microsoftonline.com/common/oauth2/v2.0/authorize?'), 'no tenant typed: 409 no more')
            q = parse_qs(urlsplit(d['url']).query)
            r = self.LOCAL.get('/api/ms/callback', params={'state': q['state'][0], 'error': 'invalid_request', 'error_description':
                               'AADSTS9002331: Application is configured for use by Microsoft Account users only. Please use the /consumers endpoint.'}, follow_redirects=False)
            self.assertEqual(r.status_code, 302); self.assertTrue(r.headers['location'].startswith('https://login.microsoftonline.com/consumers/oauth2/v2.0/authorize?'))
            q2 = parse_qs(urlsplit(r.headers['location']).query)
            self.assertNotEqual(q2['state'], q['state']); self.assertEqual(q2['client_id'][0], app)
            self.assertEqual(json.loads(server.store.get_connector(cid)['ConfigJson'])['tenant_id'], 'consumers')
            tok = R(200, {'access_token': 'A', 'refresh_token': 'RT-p', 'expires_in': 3600, 'scope': q2['scope'][0]})
            with mock.patch('taskuary.msauth.requests.post', return_value=tok) as p, mock.patch.object(msauth, 'me', return_value={'account': self.who, 'name': 'Erin Blake'}), \
                 mock.patch.object(server, '_poll_reports'):
                self.assertIn('Signed in', self._back(q2).text)
            self.assertIn('/consumers/oauth2/v2.0/token', p.call_args[0][0], 'the code is redeemed where it was issued')
            cfg = json.loads(server.store.get_connector(cid)['ConfigJson'])
            self.assertEqual((cfg['auth'], cfg['tenant_id']), ('user', 'consumers'), 'signed in, and its refreshes ask /consumers too')
            # the device code on a fresh card: the same inference, kept on the card
            cid2 = self._card()
            self.addCleanup(server.store.set_connector_config, cid2, {})
            only = R(400, {'error': 'invalid_request', 'error_description': 'AADSTS9002331: Please use the /consumers endpoint.'})
            with mock.patch('taskuary.msauth.requests.post', side_effect=[only, R(200, {'device_code': 'D', 'user_code': 'WXYZ-1', 'verification_uri': 'u'})]):
                d2 = c.post(f'/api/connectors/{cid2}/ms/signin', json={'client_id': app, 'code': True}).json()
            self.assertEqual(d2['user_code'], 'WXYZ-1'); self.assertNotIn('tenant', d2)
            self.assertEqual(json.loads(server.store.get_connector(cid2)['ConfigJson'])['tenant_id'], 'consumers')
            with mock.patch('taskuary.msauth.requests.post', return_value=R(400, {'error': 'authorization_pending'})) as p:
                self.assertEqual(c.post(f'/api/connectors/{cid2}/ms/poll', json={'flow': d2['flow']}).json()['status'], 'pending')
            self.assertIn('/consumers/oauth2/v2.0/token', p.call_args[0][0])

    def test_the_authorize_url_asks_with_pkce_s256_the_cards_scopes_and_a_loopback_return(self):
        d, q = self._start(self._card())
        self.assertTrue(d['url'].startswith('https://login.microsoftonline.com/common/oauth2/v2.0/authorize?'))
        f = server._MSFLOWS[d['flow']]
        self.assertEqual((q['client_id'][0], q['response_type'][0], q['code_challenge_method'][0], q['prompt'][0]), ('app-1', 'code', 'S256', 'select_account'))
        self.assertEqual(q['code_challenge'][0], base64.urlsafe_b64encode(hashlib.sha256(f['verifier'].encode()).digest()).rstrip(b'=').decode())
        self.assertEqual(q['scope'][0], msauth.SCOPES)
        self.assertEqual(q['redirect_uri'][0], f"http://localhost:{server.cfg['server'].get('port') or 7787}/api/ms/callback")
        self.assertNotIn(f['verifier'], d['url']); self.assertNotIn('verifier', d)         # the verifier never leaves the server
        _, q = self._start(self._card('teams'))
        self.assertEqual(q['scope'][0], msauth.TEAMS_SCOPES, 'a Teams card asks for chats, not mail')
        _, q = self._start(self._card(), files=True)
        self.assertIn('Files.ReadWrite', q['scope'][0].split())

    def test_the_callback_redeems_the_code_with_the_verifier_and_connects_the_card_like_a_device_code(self):
        cid = self._card(); d, q = self._start(cid)
        self.assertEqual(c.post(f'/api/connectors/{cid}/ms/poll', json={'flow': d['flow']}).json()['status'], 'pending')
        verifier = server._MSFLOWS[d['flow']]['verifier']
        tok = R(200, {'access_token': 'AT-secret', 'refresh_token': 'RT-secret', 'expires_in': 3600, 'scope': msauth.SCOPES})
        with mock.patch('taskuary.msauth.requests.post', return_value=tok) as p, mock.patch.object(msauth, 'PUBLIC_CLIENT_ID', 'app-1'), \
             mock.patch.object(msauth, 'me', return_value={'account': self.who, 'name': 'Erin Blake'}), mock.patch.object(server, '_poll_reports'):
            r = self._back(q, code='THE-CODE')
        self.assertIn('/common/oauth2/v2.0/token', p.call_args[0][0])
        sent = p.call_args[1]['data']
        self.assertEqual((sent['grant_type'], sent['code'], sent['code_verifier'], sent['client_id']), ('authorization_code', 'THE-CODE', verifier, 'app-1'))
        self.assertEqual(sent['redirect_uri'], q['redirect_uri'][0]); self.assertNotIn('client_secret', sent)
        self.assertEqual(r.status_code, 200); self.assertIn('Signed in - you can close this tab', r.text)
        self.assertNotIn('AT-secret', r.text); self.assertNotIn('RT-secret', r.text); self.assertNotIn('THE-CODE', r.text)
        self.assertIn('no-store', r.headers['cache-control']); self.assertIn("default-src 'none'", r.headers['content-security-policy'])
        out = c.post(f'/api/connectors/{cid}/ms/poll', json={'flow': d['flow']}).json()
        self.assertEqual((out['status'], out['account']), ('ok', self.who))
        card = server.store.get_connector(cid, with_secret=True); cfg = json.loads(card['ConfigJson'])
        self.assertEqual((cfg['auth'], cfg['account'], cfg['granted_scope'], card['Secret'], card['Active']), ('user', self.who, msauth.SCOPES, 'RT-secret', 1))
        self.assertTrue(any(s['Channel'] == 'email' and s['Address'] == self.who for s in server.store.list_sources()))
        self.assertEqual(c.post(f'/api/connectors/{cid}/ms/poll', json={'flow': d['flow']}).status_code, 404)   # reported once, then gone
        # ...and the refresh is the one every sign-in had: the stored refresh token, the granted scopes, no secret
        with mock.patch('taskuary.msauth.requests.post', return_value=R(200, {'access_token': 'A2', 'refresh_token': 'RT2', 'expires_in': 3600})) as p, \
             mock.patch.object(msauth, 'PUBLIC_CLIENT_ID', 'app-1'), mock.patch.object(msauth, 'on_rotate'):
            self.assertEqual(msauth.access_token({**cfg, '_cid': cid}, card['Secret']), 'A2')
        sent = p.call_args[1]['data']
        self.assertEqual((sent['grant_type'], sent['refresh_token'], sent['scope']), ('refresh_token', 'RT-secret', msauth.refresh_scope(cfg)))

    def test_a_state_answers_once(self):
        cid = self._card(); d, q = self._start(cid)
        tok = R(200, {'access_token': 'A', 'refresh_token': 'RT', 'expires_in': 3600})
        with mock.patch('taskuary.msauth.requests.post', return_value=tok) as p, mock.patch.object(msauth, 'PUBLIC_CLIENT_ID', 'app-1'), \
             mock.patch.object(msauth, 'me', return_value={'account': self.who, 'name': 'Erin Blake'}), mock.patch.object(server, '_poll_reports'):
            self.assertIn('Signed in', self._back(q).text)
            again = self._back(q, code='C2')
        # ...counted as REDEMPTIONS of a code: the sign-in that went through starts a sync on its own thread, and that sync refreshing the
        # new card's token is a post too - on a slow machine it landed inside this block and read as a second redemption
        redeemed = [k for k in p.call_args_list if (k[1].get('data') or {}).get('grant_type') == 'authorization_code']
        self.assertIn('already used', again.text); self.assertEqual(len(redeemed), 1, 'a reused state redeems nothing')

    def test_a_wrong_or_missing_state_is_refused_and_the_real_round_still_waits(self):
        cid = self._card(); d, q = self._start(cid)
        with mock.patch('taskuary.msauth.requests.post') as p:
            for params in ({'code': 'C', 'state': 'not-the-state'}, {'code': 'C'}, {'code': 'C', 'state': ''}):
                r = self.LOCAL.get('/api/ms/callback', params=params)
                self.assertEqual(r.status_code, 200); self.assertIn('Not changed', r.text)
        p.assert_not_called()
        self.assertEqual(c.post(f'/api/connectors/{cid}/ms/poll', json={'flow': d['flow']}).json()['status'], 'pending')

    def test_only_this_machine_finishes_a_sign_in(self):
        cid = self._card(); d, q = self._start(cid)
        with mock.patch('taskuary.msauth.requests.post') as p:
            r = self._back(q, client=TestClient(server.app, client=('192.0.2.7', 50000)))
        self.assertIn('only finishes on the computer Taskuary runs on', r.text); p.assert_not_called()
        self.assertFalse(server._MSFLOWS[d['flow']].get('claimed'), "a refused stranger does not burn the owner's round")

    def test_an_old_round_is_over(self):
        cid = self._card(); d, q = self._start(cid)
        server._MSFLOWS[d['flow']]['at'] -= server.MS_TTL + 1
        with mock.patch('taskuary.msauth.requests.post') as p: self.assertIn('too old', self._back(q).text)
        p.assert_not_called()
        self.assertEqual(c.post(f'/api/connectors/{cid}/ms/poll', json={'flow': d['flow']}).json()['status'], 'error')

    def test_declined_and_need_admin_come_back_to_the_card(self):
        cid = self._card(); d, q = self._start(cid)
        self.LOCAL.get('/api/ms/callback', params={'state': q['state'][0], 'error': 'access_denied', 'error_description': 'The user has cancelled.'})
        self.assertEqual(c.post(f'/api/connectors/{cid}/ms/poll', json={'flow': d['flow']}).json()['detail'], 'you declined the sign-in')
        d, q = self._start(cid)
        with mock.patch.object(msauth, 'PUBLIC_CLIENT_ID', 'app-1'):
            for _ in range(2):           # the people scopes refused -> base only; refused again -> the admin link
                r = self.LOCAL.get('/api/ms/callback', params={'state': q['state'][0], 'error': 'consent_required',
                                                             'error_description': 'AADSTS90094: Admin consent is required.'}, follow_redirects=False)
                if r.status_code == 302: q = parse_qs(urlsplit(r.headers['location']).query)
            out = c.post(f'/api/connectors/{cid}/ms/poll', json={'flow': d['flow']}).json()
        self.assertIn('admin', r.text); self.assertIn('adminconsent?client_id=app-1', out['admin_consent_url'])
        self.assertEqual(server.store.get_connector(cid)['Active'], 0, 'a failed sign-in changes nothing on the card')

    # A CORPORATE TENANT'S REFUSAL that does come back (the owner, 2026-11-02): never Entra's raw prose on the card, but the one plain line -
    # the IT admin approves Taskuary once - with the admin link; a company policy is not retried with fewer scopes
    def test_tenant_refusals_come_back_as_the_admin_line_with_the_link(self):
        for err, desc, retried in (('invalid_request', 'AADSTS900971: No reply address provided.', True),
                                   ('consent_required', 'AADSTS65001: The user or administrator has not consented.', True),
                                   ('access_denied', 'AADSTS50105: The signed in user is not assigned to a role for the application.', False),
                                   ('access_denied', 'AADSTS53003: Access has been blocked by Conditional Access policies.', False)):
            cid = self._card(); d, q = self._start(cid)
            with mock.patch.object(msauth, 'PUBLIC_CLIENT_ID', 'app-1'), mock.patch('taskuary.msauth.requests.post') as p:
                r = self._refuse(q, err, desc)
                self.assertEqual(r.status_code == 302, retried, desc)
                if retried: r = self._refuse(parse_qs(urlsplit(r.headers['location']).query), err, desc)
                out = c.post(f'/api/connectors/{cid}/ms/poll', json={'flow': d['flow']}).json()
            p.assert_not_called()
            self.assertEqual(out['status'], 'error'); self.assertIn('adminconsent?client_id=app-1', out['admin_consent_url'])
            self.assertIn('your IT admin approves Taskuary once with the approval link below', out['detail'])
            self.assertNotIn('AADSTS', out['detail'], 'the plain line, not the raw error')
            self.assertIn("approval link on Taskuary's Outlook or Teams card", html.unescape(r.text), 'the tab points at the card, which has the link')

    def test_a_plain_refusal_carries_no_admin_link(self):
        cid = self._card(); d, q = self._start(cid)
        self._refuse(q, 'invalid_request', 'AADSTS50126: Error validating credentials.')
        out = c.post(f'/api/connectors/{cid}/ms/poll', json={'flow': d['flow']}).json()
        self.assertEqual(out['status'], 'error'); self.assertNotIn('admin_consent_url', out)

    def test_device_code_policy_refusal_also_carries_the_link(self):
        with mock.patch('requests.post', return_value=R(400, {'error': 'invalid_grant', 'error_description': 'AADSTS53003: blocked by Conditional Access'})):
            with self.assertRaises(msauth.CompanyPolicy) as e: msauth.device_poll(CFG, 'D')
        self.assertIn('approval link', str(e.exception))
        self.assertIsInstance(msauth.callback_error('access_denied', 'AADSTS900971: No reply address provided.'), msauth.AdminConsent)

    # A TENANT THAT APPROVED THE BASE SCOPES ONLY (user consent off, device code blocked) refuses a sign-in asking for People.Read /
    # Contacts.Read: the round signs in again for the base scopes, in the same tab, and the card stops asking for the people ones.
    def test_an_admins_approval_comes_back_to_a_plain_page_not_a_broken_sign_in(self):
        flows = dict(server._MSFLOWS)
        for client in (self.LOCAL, c):       # from any browser: it carries no secret and signs nobody in
            r = client.get('/api/ms/callback', params={'admin_consent': 'True', 'tenant': 'tenant-1', 'state': msauth.ADMIN_STATE})
            t = html.unescape(r.text)
            self.assertEqual(r.status_code, 200); self.assertIn('Approved', t)
            self.assertIn('Everyone in your organisation can now sign in to Taskuary. You can close this tab.', t)
            for w in ('sign-in was not started', 'go back to Taskuary', 'Not changed'): self.assertNotIn(w, t)
        r = self.LOCAL.get('/api/ms/callback', params={'admin_consent': 'True'})          # no state at all reads the same
        self.assertIn('Approved', r.text)
        self.assertEqual(server._MSFLOWS, flows, 'no sign-in round touched')

    def test_an_admins_approval_by_the_authorize_link_comes_back_with_a_code_that_is_never_a_sign_in(self):
        cid = self._card(); flows = dict(server._MSFLOWS); before = server.store.get_connector(cid, with_secret=True)
        with mock.patch.object(msauth, 'code_redeem', side_effect=AssertionError('an approval is never redeemed')):
            for client in (self.LOCAL, c):
                r = client.get('/api/ms/callback', params={'code': 'CODE-1', 'state': msauth.ADMIN_STATE, 'session_state': 's'})
                t = html.unescape(r.text)
                self.assertEqual(r.status_code, 200); self.assertIn('Approved', t)
                self.assertIn('Everyone in your organisation can now sign in to Taskuary. You can close this tab.', t)
                for w in ('Signed in', 'sign-in was not started', 'only finishes on the computer'): self.assertNotIn(w, t)
        self.assertEqual(server._MSFLOWS, flows, 'no sign-in round touched')
        self.assertEqual(server.store.get_connector(cid, with_secret=True), before, 'the card is not signed in as the admin')

    def test_an_admins_refusal_says_what_happened_in_plain_words(self):
        for err, desc, says in (('access_denied', 'AADSTS65004: User declined to consent to access the app.', 'cancelled, so nothing changed'),
                                ('access_denied', 'AADSTS90008: The user or administrator has not consented.', 'takes a Microsoft 365 admin'),
                                ('invalid_request', 'AADSTS900971: No reply address provided.', 'Web redirect URI'),
                                ('server_error', 'AADSTS12345: Something odd.', 'did not record the approval: AADSTS12345')):
            r = c.get('/api/ms/callback', params={'error': err, 'error_description': desc, 'state': msauth.ADMIN_STATE})
            t = html.unescape(r.text)
            self.assertIn('Not approved', t); self.assertIn(says, t); self.assertNotIn('sign-in was not started', t)

    def test_a_sign_ins_own_error_is_still_the_sign_ins(self):
        cid = self._card(); d, q = self._start(cid)
        self.LOCAL.get('/api/ms/callback', params={'state': q['state'][0], 'error': 'access_denied', 'error_description': 'The user has cancelled.'})
        self.assertEqual(c.post(f'/api/connectors/{cid}/ms/poll', json={'flow': d['flow']}).json()['detail'], 'you declined the sign-in')

    def _refuse(self, q, error='consent_required', desc='AADSTS65001: The user or administrator has not consented to use the application.'):
        with mock.patch.object(msauth, 'PUBLIC_CLIENT_ID', 'app-1'):
            return self.LOCAL.get('/api/ms/callback', params={'state': q['state'][0], 'error': error, 'error_description': desc}, follow_redirects=False)

    def _consent_fallback(self, kind, full, base):
        cid = self._card(kind); d, q = self._start(cid)
        self.assertEqual(q['scope'][0], full)
        r = self._refuse(q)
        self.assertEqual(r.status_code, 302)
        q2 = parse_qs(urlsplit(r.headers['location']).query)
        self.assertTrue(r.headers['location'].startswith('https://login.microsoftonline.com/common/oauth2/v2.0/authorize?'))
        self.assertEqual(q2['scope'][0], base); self.assertNotEqual(q2['state'], q['state'])
        self.assertNotEqual(q2['code_challenge'], q['code_challenge'], 'a new PKCE pair')
        self.assertEqual(c.post(f'/api/connectors/{cid}/ms/poll', json={'flow': d['flow']}).json()['status'], 'pending')
        self.assertIn('already used', self._back(q).text, 'the refused state answers nothing more')
        tok = R(200, {'access_token': 'A', 'refresh_token': 'RT-base', 'expires_in': 3600, 'scope': base})
        with mock.patch('taskuary.msauth.requests.post', return_value=tok) as p, mock.patch.object(msauth, 'PUBLIC_CLIENT_ID', 'app-1'), \
             mock.patch.object(msauth, 'me', return_value={'account': self.who, 'name': 'Erin Blake'}), mock.patch.object(server, '_poll_reports'):
            self.assertIn('Signed in', self._back(q2).text)
        self.assertEqual(p.call_args[1]['data']['scope'], base)
        self.assertEqual(c.post(f'/api/connectors/{cid}/ms/poll', json={'flow': d['flow']}).json()['status'], 'ok')
        card = server.store.get_connector(cid, with_secret=True); cfg = json.loads(card['ConfigJson'])
        self.assertEqual((card['Secret'], cfg['granted_scope'], cfg['people_refused']), ('RT-base', base, True))
        _, q3 = self._start(cid)
        self.assertEqual(q3['scope'][0], base, 'remembered: the next sign-in asks for the base scopes only')

    def test_refused_people_scopes_sign_in_again_with_the_base_ones(self):
        self._consent_fallback('outlook', msauth.SCOPES, msauth.BASE_SCOPES)
        self.assertEqual(msauth.BASE_SCOPES, 'offline_access User.Read Mail.ReadWrite Mail.Send Calendars.ReadWrite', 'what admins consented to')

    def test_teams_refused_people_read_signs_in_again_with_its_chat_scopes(self):
        self._consent_fallback('teams', msauth.TEAMS_SCOPES, msauth.TEAMS_CHAT)

    def test_a_refusal_of_the_token_exchange_falls_back_too(self):
        cid = self._card(); d, q = self._start(cid)
        with mock.patch('taskuary.msauth.requests.post', return_value=R(400, {'error': 'invalid_grant', 'error_description': 'AADSTS65001: not consented'})), \
             mock.patch.object(msauth, 'PUBLIC_CLIENT_ID', 'app-1'):
            r = self.LOCAL.get('/api/ms/callback', params={'code': 'C', 'state': q['state'][0]}, follow_redirects=False)
        self.assertEqual(r.status_code, 302); self.assertEqual(parse_qs(urlsplit(r.headers['location']).query)['scope'][0], msauth.BASE_SCOPES)

    def test_the_user_declining_is_not_retried(self):
        cid = self._card(); d, q = self._start(cid)
        r = self._refuse(q, 'access_denied', 'AADSTS65004: User declined to consent to access the app.')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(c.post(f'/api/connectors/{cid}/ms/poll', json={'flow': d['flow']}).json()['detail'], 'you declined the sign-in')
        self.assertFalse(json.loads(server.store.get_connector(cid).get('ConfigJson') or '{}').get('people_refused'))

    def test_the_device_code_falls_back_to_the_base_scopes_too(self):
        cid = self._card('teams')
        dev = lambda code: {'device_code': code, 'user_code': f'U-{code}', 'verification_uri': 'https://microsoft.com/devicelogin', 'expires_in': 900, 'interval': 5, 'message': ''}
        with mock.patch.object(msauth, 'device_start', return_value=dev('D1')) as ds:
            flow = c.post(f'/api/connectors/{cid}/ms/signin', json={'code': True}).json()['flow']
        self.assertEqual(ds.call_args[0][1], msauth.TEAMS_SCOPES)
        with mock.patch.object(msauth, 'device_poll', side_effect=msauth.AdminConsent('needs an admin')), \
             mock.patch.object(msauth, 'device_start', return_value=dev('D2')) as ds:
            r = c.post(f'/api/connectors/{cid}/ms/poll', json={'flow': flow}).json()
        self.assertEqual(ds.call_args[0][1], msauth.TEAMS_CHAT)
        self.assertEqual((r['status'], r['restart']['user_code'], r['restart']['mode']), ('pending', 'U-D2', 'code')); self.assertNotIn('device_code', r['restart'])
        tok = {'access_token': 'A', 'refresh_token': 'RT', 'expires_in': 3600, 'scope': msauth.TEAMS_CHAT}
        with mock.patch.object(msauth, 'device_poll', return_value=tok) as dp, mock.patch.object(msauth, 'me', return_value={'account': self.who, 'name': 'Erin Blake'}), \
             mock.patch.object(server, '_poll_reports'):
            self.assertEqual(c.post(f'/api/connectors/{cid}/ms/poll', json={'flow': flow}).json()['status'], 'ok')
        self.assertEqual(dp.call_args[0][1], 'D2')
        self.assertTrue(json.loads(server.store.get_connector(cid)['ConfigJson'])['people_refused'])

    def test_the_code_is_still_there_when_the_owner_asks_for_it(self):
        cid = self._card()
        with mock.patch.object(msauth, 'device_start', return_value={'device_code': 'D', 'user_code': 'ABCD-1234', 'verification_uri': 'https://microsoft.com/devicelogin',
                                                                     'expires_in': 900, 'interval': 5, 'message': ''}) as ds, \
             mock.patch.object(msauth, 'browser_start', return_value={'url': 'u', 'state': 's', 'verifier': 'v'}) as bs:
            d = c.post(f'/api/connectors/{cid}/ms/signin', json={'code': True}).json()
            c.post(f'/api/connectors/{cid}/ms/signin')
        self.assertEqual((d['mode'], d['user_code']), ('code', 'ABCD-1234')); self.assertNotIn('device_code', d)
        ds.assert_called_once(); bs.assert_called_once()       # ...and only then: no body is the browser


class ImapMessagesTests(unittest.TestCase):
    def test_a_microsoft_mailbox_is_sent_to_the_outlook_card(self):
        from taskuary import imapmail
        c_ = {'Type': 'imap', 'Secret': 'pw', 'ConfigJson': json.dumps({'address': 'someone@outlook.com', 'imap_host': 'outlook.office365.com'})}
        with self.assertRaises(RuntimeError) as e: imapmail._login(c_)
        self.assertIn('Sign in with Microsoft', str(e.exception))

    def test_a_blocked_socket_is_explained(self):
        from taskuary import imapmail
        c_ = {'Type': 'imap', 'Secret': 'pw', 'ConfigJson': json.dumps({'address': 'me@partnerfirm.com', 'imap_host': 'imap.partnerfirm.com'})}
        err = OSError(10013, 'An attempt was made to access a socket in a way forbidden by its access permissions'); err.winerror = 10013
        with mock.patch('imaplib.IMAP4_SSL', side_effect=err):
            with self.assertRaises(RuntimeError) as e: imapmail._login(c_)
        self.assertIn('firewall', str(e.exception)); self.assertIn('imap.partnerfirm.com:993', str(e.exception))


if __name__ == '__main__': unittest.main()


from taskuary.msauth import mail_counts as real_counts          # ...the suite answers for Microsoft everywhere else (conftest)
def test_a_mailbox_microsoft_refuses_or_leaves_empty_says_so():
    from types import SimpleNamespace as R
    full = lambda url, **k: R(ok=True, status_code=200, json=lambda: {'totalItemCount': 5 if 'inbox' in url else 0})
    no = R(ok=False, status_code=403, json=lambda: {'error': {'code': 'ErrorAccessDenied', 'message': 'Access is denied. Check credentials and try again.'}})
    with mock.patch('taskuary.msauth.requests.get', side_effect=full): assert real_counts('t') == {'inbox': 5, 'sent': 0}
    with mock.patch('taskuary.msauth.requests.get', return_value=no): assert real_counts('t') == {'error': 'Access is denied. Check credentials and try again.'}
