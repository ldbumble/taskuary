"""Two cards of one type, side by side: each its own credentials, each polled, each answering for its own mail.

The owner, 2026-10-20: "does every connector allow multiple of the same connector? Like Outlook - I only see a way to
connect one". The store and the pollers already kept instances apart; these pin the roads that still reached for the
first card of a type - setup's Connect, a second Microsoft sign-in, the history reader, attachments, and GitHub.
Nothing here reaches a real provider: Graph, Microsoft's sign-in and GitHub are fakes."""
import json, unittest
from unittest import mock

from fastapi.testclient import TestClient

from taskuary import channels, firstrun, histgen, msauth, outbound, server
from taskuary.store import DEFAULT_ROLES, SQLiteStore

A, B = 'alex@northwind.example', 'alex@contoso.example'


def outlook(store, name, account, rt):
    cid = store.save_connector({'Type': 'outlook', 'Name': name, 'Active': 1, 'Secret': rt, 'Roles': DEFAULT_ROLES['outlook'],
                                'ConfigJson': json.dumps({'auth': 'user', 'account': account})}, 'test')
    store.save_source({'Channel': 'email', 'Address': account, 'ConnectorId': cid, 'Active': 1}, 'test')
    return cid


def two_outlooks():
    store = SQLiteStore(':memory:')
    first = store.get_connector_by_type('outlook')['ConnectorId']
    store.save_connector({'ConnectorId': first, 'Active': 1, 'Secret': 'rt-northwind',
                          'ConfigJson': json.dumps({'auth': 'user', 'account': A})}, 'test')
    store.save_source({'Channel': 'email', 'Address': A, 'ConnectorId': first, 'Active': 1}, 'test')
    return store, first, outlook(store, 'Contoso mailbox', B, 'rt-contoso')


# a Graph token that says whose sign-in minted it: the refresh token is the card's own secret
fake_token = lambda cfg, secret=None, scope='': f'tok:{secret}'


class R:
    def __init__(self, code=202, body=None): self.status_code, self._b, self.text = code, body or {}, json.dumps(body or {})
    def json(self): return self._b


class TwoOutlookCards(unittest.TestCase):
    def test_each_card_is_polled_with_its_own_sign_in(self):
        store, first, second = two_outlooks()
        jobs = {c['ConnectorId'] for c, _ in channels._poll_jobs(store)}
        self.assertTrue({first, second} <= jobs, 'both Outlook cards are polled')
        read = []
        with mock.patch.object(channels, 'graph_token', side_effect=fake_token), \
             mock.patch.object(channels, '_mail_folder', side_effect=lambda tok, s, folder, *a, **k: read.append((tok, s['Address'])) or 0):
            for cid in (first, second): channels._poll_one(store, store.get_connector(cid), True, 0, None)
        self.assertEqual({(t, a) for t, a in read}, {('tok:rt-northwind', A), ('tok:rt-contoso', B)})

    def test_a_reply_leaves_through_the_card_its_mail_came_in_on(self):
        store, _first, _second = two_outlooks()
        sent = []
        with mock.patch.object(channels, 'graph_token', side_effect=fake_token), \
             mock.patch.object(outbound.requests, 'post', side_effect=lambda url, headers, **k: sent.append((url, headers['Authorization'])) or R()):
            outbound.reply_to_message(store, {'Channel': 'email', 'ExternalId': 'graph:M2', 'SourceName': B,
                                              'FromEmail': 'erin@vendor.example', 'Subject': 'Invoice'}, 'Thanks - paid today.')
        self.assertEqual(sent, [(f'{outbound.GRAPH}/users/{B}/messages/M2/reply', 'Bearer tok:rt-contoso')])

    def test_a_new_mail_with_no_mailbox_named_leaves_from_an_outlook_mailbox(self):
        store = SQLiteStore(':memory:')
        # an IMAP card's mailbox listed FIRST: Graph cannot send as it, so it is not the default sender
        imap = store.get_connector_by_type('imap')['ConnectorId']
        store.save_connector({'ConnectorId': imap, 'Active': 1, 'ConfigJson': json.dumps({'address': 'ops@vendor.example'})}, 'test')
        store.save_source({'Channel': 'email', 'Address': 'ops@vendor.example', 'ConnectorId': imap, 'Active': 1}, 'test')
        outlook(store, 'Contoso mailbox', B, 'rt-contoso')
        self.assertEqual([s['Address'] for s in store.list_sources() if s['Channel'] == 'email'][0], 'ops@vendor.example')
        self.assertEqual(outbound._mailbox(store), B)

    def test_history_reads_every_outlook_card_with_its_own_token(self):
        store, _first, _second = two_outlooks()
        seen = []
        with mock.patch.object(channels, 'graph_token', side_effect=fake_token), \
             mock.patch.object(histgen, '_page', side_effect=lambda tok, url, params, cap: seen.append((tok, url.split('/users/')[1].split('/')[0])) or []), \
             mock.patch.object(histgen, '_status'):
            _sent, _inbox, n = histgen._graph_mail(store, 30)
        self.assertEqual(n, 2)
        self.assertEqual(set(seen), {('tok:rt-northwind', A), ('tok:rt-contoso', B)})


class SecondMicrosoftSignIn(unittest.TestCase):
    """The live server's endpoints, on the suite's scratch database (conftest)."""
    c = TestClient(server.app)

    def _card(self, name):
        return self.c.post('/api/connectors', json={'Type': 'outlook', 'Name': name}).json()['connectorId']

    def _sign_in(self, cid, account, rt):
        start = {'device_code': 'D', 'user_code': 'ABCD-1234', 'verification_uri': 'https://microsoft.com/devicelogin', 'expires_in': 900, 'interval': 5}
        with mock.patch.object(msauth, 'device_start', return_value=start):
            flow = self.c.post(f'/api/connectors/{cid}/ms/signin', json={'code': True}).json()['flow']
        with mock.patch.object(msauth, 'device_poll', return_value={'access_token': 'A', 'refresh_token': rt, 'expires_in': 3600}), \
             mock.patch.object(msauth, 'me', return_value={'account': account, 'name': 'Alex Doyle'}), \
             mock.patch.object(server, '_poll_reports'):
            return self.c.post(f'/api/connectors/{cid}/ms/poll', json={'flow': flow}).json()

    def test_a_second_account_signs_in_on_its_own_card(self):
        one, two = self._card('Northwind mail (multi)'), self._card('Contoso mail (multi)')
        self.assertEqual(self._sign_in(one, 'multi-one@northwind.example', 'rt-1')['status'], 'ok')
        self.assertEqual(self._sign_in(two, 'multi-two@contoso.example', 'rt-2')['status'], 'ok')
        st = server.store
        self.assertEqual((st.get_connector(one, with_secret=True)['Secret'], st.get_connector(two, with_secret=True)['Secret']), ('rt-1', 'rt-2'))
        owner = {s['Address']: s['ConnectorId'] for s in st.list_sources() if s['Channel'] == 'email'}
        self.assertEqual((owner['multi-one@northwind.example'], owner['multi-two@contoso.example']), (one, two))

    def test_the_same_account_twice_is_refused_on_the_second_card(self):
        one, two = self._card('Same account A'), self._card('Same account B')
        self.assertEqual(self._sign_in(one, 'same@northwind.example', 'rt-a')['status'], 'ok')
        r = self._sign_in(two, 'same@northwind.example', 'rt-b')
        self.assertEqual(r['status'], 'error'); self.assertIn('Same account A', r['detail'])
        self.assertFalse(server.store.get_connector(two, with_secret=True).get('Secret'), 'the second card keeps no token')

    def test_attachments_are_fetched_through_the_card_that_owns_the_mailbox(self):
        one, two = self._card('Attach A'), self._card('Attach B')
        self._sign_in(one, 'attach-one@northwind.example', 'rt-att-1'); self._sign_in(two, 'attach-two@contoso.example', 'rt-att-2')
        from taskuary.ingest import ingest_message
        mid = ingest_message(server.store, file_only=True, msg={'external_id': 'graph:ATT2', 'channel': 'email', 'subject': 'Files',
                             'body': 'see attached', 'from_email': 'erin@vendor.example', 'source_name': 'attach-two@contoso.example'})['message_id']
        with mock.patch.object(channels, 'graph_token', side_effect=fake_token), \
             mock.patch.object(channels, 'fetch_mail_attachments', return_value=0) as fetch:
            self.assertEqual(self.c.post(f'/api/messages/{mid}/attachments/fetch').status_code, 200)
        self.assertEqual(fetch.call_args.args[2], 'tok:rt-att-2')


class TwoMailboxesInSetup(unittest.TestCase):
    def test_connect_on_the_second_gmail_card_leaves_the_first_alone(self):
        store = SQLiteStore(':memory:')
        first = store.get_connector_by_type('gmail')['ConnectorId']
        store.save_connector({'ConnectorId': first, 'Active': 1, 'Secret': 'pw-one', 'ConfigJson': json.dumps({'address': A})}, 'test')
        second = store.save_connector({'Type': 'gmail', 'Name': 'Second Gmail'}, 'test')
        with mock.patch('taskuary.channels.test_connector', return_value={'ok': True}), mock.patch('taskuary.imapmail.mail_counts', return_value={'inbox': 1, 'sent': 1}), mock.patch('taskuary.imapmail.sends', return_value=''):
            out = firstrun.connect_mail(store, 'gmail', B, 'pw two', cid=second)
        self.assertTrue(out['ok'], out)
        one, two = store.get_connector(first, with_secret=True), store.get_connector(second, with_secret=True)
        self.assertEqual((json.loads(one['ConfigJson'])['address'], one['Secret']), (A, 'pw-one'))
        self.assertEqual((json.loads(two['ConfigJson'])['address'], two['Secret'], two['Active']), (B, 'pwtwo', 1))

    def test_a_card_of_another_type_is_not_written_through(self):
        store = SQLiteStore(':memory:')
        ol = store.get_connector_by_type('outlook')['ConnectorId']
        out = firstrun.connect_mail(store, 'imap', B, 'pw', cid=ol)
        self.assertFalse(out['ok'])
        self.assertFalse(store.get_connector(ol, with_secret=True).get('Secret'))


class TwoGithubAccounts(unittest.TestCase):
    def setUp(self):
        self.store = s = SQLiteStore(':memory:')
        self.one = s.get_connector_by_type('github')['ConnectorId']
        s.save_connector({'ConnectorId': self.one, 'Active': 1, 'Secret': 'pat-one', 'ConfigJson': json.dumps({'reply_comments': False})}, 'test')
        self.two = s.save_connector({'Type': 'github', 'Name': 'Org GitHub', 'Active': 1, 'Secret': 'pat-two',
                                     'ConfigJson': json.dumps({'reply_comments': True})}, 'test')
        s.save_source({'Channel': 'github', 'Address': 'northwind/ledger', 'ConnectorId': self.one, 'Active': 1}, 'test')
        s.save_source({'Channel': 'github', 'Address': 'northwind/portal', 'ConnectorId': self.two, 'Active': 1}, 'test')

    def test_each_repo_resolves_to_the_card_that_reaches_it(self):
        s = self.store
        self.assertEqual(s.github_for('northwind/portal', with_secret=True)['Secret'], 'pat-two')
        self.assertEqual(s.github_for('Northwind/Ledger', with_secret=True)['Secret'], 'pat-one')
        self.assertEqual(s.github_for('org/app')['ConnectorId'], self.one, 'an unknown repo falls back to the default card')

    def test_a_comment_goes_out_with_the_token_and_switch_of_the_repos_card(self):
        msg = {'Channel': 'github', 'ConversationId': 'gh:northwind/portal#7', 'ExternalId': 'gh:northwind/portal#7'}
        with mock.patch('taskuary.github.comment_issue', return_value='https://github.example/c/1') as post:
            outbound.reply_to_message(self.store, msg, 'Fixed in the next release.')
        self.assertEqual(post.call_args.args[:3], ('pat-two', 'northwind/portal', 7))
        with mock.patch('taskuary.github.comment_issue', return_value='https://github.example/c/2') as post:
            outbound.reply_to_message(self.store, {**msg, 'ConversationId': 'gh:northwind/ledger#3', 'ExternalId': 'gh:northwind/ledger#3'}, 'x')
        self.assertEqual(post.call_args.args[:3], ('pat-one', 'northwind/ledger', 3))

    def test_ci_reads_a_pr_with_the_token_of_the_repos_card(self):
        from taskuary import ci
        self.assertEqual(ci._conn(self.store, 'northwind/portal')['Secret'], 'pat-two')
        self.assertEqual(ci._conn(self.store)['Secret'], 'pat-one')

    def test_a_close_out_on_the_second_accounts_repo_reads_acts_and_comments_with_its_token(self):
        """The close-out card (and so its merge, which reads the same), close without merging, Update branch / Re-run, a linked issue's
        comment and the close-out's reply all reached GitHub with the DEFAULT card's token - which cannot see the second account's repository: a 404 drawn as "GitHub could not
        be read", a merge that could never happen."""
        from taskuary import ghcloseout, github
        used = []
        pr = {'number': 4, 'sha': 'abc', 'state': 'open', 'merged': False, 'mergeable_state': 'clean', 'draft': False, 'base': 'main',
              'head': 'fix', 'url': 'https://github.example/northwind/portal/pull/4', 'node_id': 'n'}
        spy = lambda name, ret: (lambda tok, *a, **k: used.append((name, tok)) or ret)
        with mock.patch.object(github, 'pr', spy('pr', pr)), mock.patch.object(github, 'grants', spy('grants', {})), \
             mock.patch.object(github, 'repo_info', spy('repo_info', {'methods': ['squash'], 'permissions': {'admin': True}})), \
             mock.patch.object(github, 'checks', spy('checks', {'failed': []})):
            ghcloseout.assess(self.store, 'northwind/portal', 4)
            self.assertEqual([r['repo'] for r in ghcloseout.check(self.store)], ['northwind/ledger', 'northwind/portal'])
        by_repo = {}
        for name, tok in used: by_repo.setdefault(tok, []).append(name)
        self.assertNotIn('pr', by_repo.get('pat-one', []), 'the pull request on the second account was read with the first token')
        self.assertIn('pr', by_repo.get('pat-two', []))
        self.assertEqual(by_repo.get('pat-one', []).count('repo_info'), 1, "check: each repository read with its own card's token")
        self.assertEqual(by_repo.get('pat-two', []).count('repo_info'), 2)
        # ...and an outside pull request's review, merge and cloud fix (batch, cloudfix) the same
        from taskuary import batch
        self.assertEqual(batch._token(self.store, batch.pull('https://github.com/northwind/portal/pull/4')), 'pat-two')
        self.assertEqual(batch._token(self.store, 'northwind/ledger'), 'pat-one')


def teams(store, name, account, rt, cid=None):
    """A Teams card signed in as its own Microsoft account (MsSignIn), its chats under that UPN."""
    row = {'Active': 1, 'Secret': rt, 'Roles': DEFAULT_ROLES['teams'], 'ConfigJson': json.dumps({'auth': 'user', 'account': account})}
    cid = store.save_connector({**row, 'ConnectorId': cid} if cid else {**row, 'Type': 'teams', 'Name': name}, 'test')
    store.save_source({'Channel': 'teams', 'Address': account, 'ConnectorId': cid, 'Active': 1}, 'test')
    return cid


def two_teams():
    store = SQLiteStore(':memory:')
    first = teams(store, None, A, 'rt-teams-northwind', cid=store.get_connector_by_type('teams')['ConnectorId'])
    return store, first, teams(store, 'Contoso Teams', B, 'rt-teams-contoso')


class TwoTeamsCards(unittest.TestCase):
    """Two Teams connections, each signed in like Outlook: each its own token, its own chats, its own replies. Graph is a fake."""
    def test_each_card_is_polled_with_its_own_sign_in_on_the_person_road(self):
        store, first, second = two_teams()
        self.assertTrue({first, second} <= {c['ConnectorId'] for c, _ in channels._poll_jobs(store)}, 'both Teams cards are polled')
        read = []
        def feed(tok, since_iso, cap=200, state=None):
            read.append(tok)
            return [{'id': f'm-{tok}', 'chatId': f'19:{tok}', 'messageType': 'message', 'createdDateTime': '2026-10-20T10:00:00Z',
                     'from': {'user': {'id': 'u-erin', 'displayName': 'Erin Blake'}}, 'body': {'content': '<p>can you send the deck?</p>'}}]
        with mock.patch.object(channels, 'graph_token', side_effect=fake_token), \
             mock.patch.object(channels, '_teams_user_delta', side_effect=feed), \
             mock.patch.object(channels, '_teams_delta', side_effect=AssertionError('the app-only feed is not this road')), \
             mock.patch.object(channels, '_chat_meta', return_value=('', 'oneOnOne')), \
             mock.patch.object(channels, '_graph_user', return_value=('Erin Blake', 'erin@vendor.example')), \
             mock.patch.object(channels, 'hosted_images', return_value=[]), \
             mock.patch.object(channels.requests, 'get', return_value=R(200, {'id': 'u-me'})):
            for cid in (first, second): channels._poll_one(store, store.get_connector(cid), True, 0, None)
        self.assertEqual(sorted(read), ['tok:rt-teams-contoso', 'tok:rt-teams-northwind'])
        rows = {m['ConversationId']: m['SourceName'] for m in store.feed() if m['Channel'] == 'teams'}
        self.assertEqual(rows, {'teams:19:tok:rt-teams-northwind': A, 'teams:19:tok:rt-teams-contoso': B})

    def test_a_chat_line_keeps_the_address_behind_its_words(self):
        # "the form is here" in a chat is a link behind a word, as in a mail - and only the mail roads kept its address
        store, first, _second = two_teams()
        line = {'id': 'm-form', 'chatId': '19:forms', 'messageType': 'message', 'createdDateTime': '2026-10-20T10:00:00Z',
                'from': {'user': {'id': 'u-erin', 'displayName': 'Erin Blake'}},
                'body': {'content': '<p>the form is <a href="https://forms.vendor.example/f/9">here</a>, can you sign it today?</p>'}}
        with mock.patch.object(channels, 'graph_token', side_effect=fake_token), \
             mock.patch.object(channels, '_teams_user_delta', return_value=[line]), \
             mock.patch.object(channels, '_chat_meta', return_value=('', 'oneOnOne')), \
             mock.patch.object(channels, '_graph_user', return_value=('Erin Blake', 'erin@vendor.example')), \
             mock.patch.object(channels, 'hosted_images', return_value=[]), \
             mock.patch.object(channels.requests, 'get', return_value=R(200, {'id': 'u-me'})):
            channels._poll_one(store, store.get_connector(first), True, 0, None)
        row = store.get_message(next(m for m in store.feed() if m['Channel'] == 'teams')['MessageId'])
        self.assertIn('the form is here', ' '.join(row['BodyText'].split()))
        self.assertEqual(json.loads(row['MailMetaJson']).get('links'), [['here', 'https://forms.vendor.example/f/9']])

    def test_a_reply_leaves_through_the_card_that_owns_the_chat(self):
        store, _first, _second = two_teams()
        self.assertTrue(outbound.can_reply(store, 'teams'), 'a person signed in may answer in their chats')
        sent = []
        with mock.patch.object(channels, 'graph_token', side_effect=fake_token), \
             mock.patch.object(outbound.requests, 'post', side_effect=lambda url, headers, **k: sent.append((url, headers['Authorization'])) or R(201)):
            outbound.reply_to_message(store, {'Channel': 'teams', 'ConversationId': 'teams:19:abc@thread.v2', 'SourceName': B}, 'Sending it now.')
        self.assertEqual(sent, [(f'{outbound.GRAPH}/chats/19:abc@thread.v2/messages', 'Bearer tok:rt-teams-contoso')])

    def test_an_app_only_card_still_cannot_post(self):
        store = SQLiteStore(':memory:')
        tm = store.get_connector_by_type('teams')['ConnectorId']
        store.save_connector({'ConnectorId': tm, 'Active': 1, 'Secret': 'app-secret',
                              'ConfigJson': json.dumps({'tenant_id': 't', 'client_id': 'c'})}, 'test')
        self.assertFalse(outbound.can_reply(store, 'teams'))
        self.assertIn('answer it in Teams', outbound.send_block(store, 'teams'))

    def test_no_sign_in_of_its_own_reads_through_the_same_accounts_outlook_card_never_the_first(self):
        store = SQLiteStore(':memory:')
        o_first = store.get_connector_by_type('outlook')['ConnectorId']
        store.save_connector({'ConnectorId': o_first, 'Active': 1, 'Secret': 'rt-ol-northwind',
                              'ConfigJson': json.dumps({'auth': 'user', 'account': A})}, 'test')
        o_two = outlook(store, 'Contoso mailbox', B, 'rt-ol-contoso')
        tm = store.get_connector_by_type('teams')['ConnectorId']
        store.save_connector({'ConnectorId': tm, 'Active': 1}, 'test')
        # naming no account, it borrows nothing: two Microsoft accounts, and the first is not a guess worth making
        self.assertFalse(channels.graph_creds(store, store.get_connector(tm, with_secret=True))[2])
        store.save_source({'Channel': 'teams', 'Address': B, 'ConnectorId': tm, 'Active': 1}, 'test')
        cfg, sec, borrowed = channels.graph_creds(store, store.get_connector(tm, with_secret=True))
        self.assertEqual((sec, borrowed, cfg['_cid']), ('rt-ol-contoso', True, o_two))
        self.assertEqual(cfg['_scope'], msauth.TEAMS_CHAT, 'the same sign-in, asked for chats')
        # ...and a tenant app on another domain is not borrowed either
        store2 = SQLiteStore(':memory:')
        o = store2.get_connector_by_type('outlook')['ConnectorId']
        store2.save_connector({'ConnectorId': o, 'Active': 1, 'Secret': 's', 'ConfigJson': json.dumps({'tenant_id': 't', 'client_id': 'c'})}, 'test')
        store2.save_source({'Channel': 'email', 'Address': A, 'ConnectorId': o, 'Active': 1}, 'test')
        outlook(store2, 'Contoso mailbox', B, 'rt-ol-contoso')
        t2 = store2.get_connector_by_type('teams')['ConnectorId']
        store2.save_source({'Channel': 'teams', 'Address': 'paula@fabrikam.example', 'ConnectorId': t2, 'Active': 1}, 'test')
        self.assertFalse(channels.graph_creds(store2, store2.get_connector(t2, with_secret=True))[2])

    def test_one_sign_in_mints_a_mail_token_and_a_chat_token_apart(self):
        msauth._CACHE.clear()
        asked = []
        def post(url, data, timeout): asked.append(data['scope']); return R(200, {'access_token': f"A:{data['scope'][:30]}", 'expires_in': 3600})
        try:
            with mock.patch('requests.post', side_effect=post):
                mail = msauth.access_token({'auth': 'user', 'client_id': 'app-1', 'granted_scope': msauth.SCOPES}, 'RT')
                chat = msauth.access_token({'auth': 'user', 'client_id': 'app-1', '_scope': msauth.TEAMS_SCOPES}, 'RT')
            self.assertNotEqual(mail, chat); self.assertEqual(asked[1], msauth.TEAMS_SCOPES)
        finally: msauth._CACHE.clear()


class TeamsSignsInOnItsOwnCard(unittest.TestCase):
    """On the suite's shared scratch server: every card made here is signed out again, so no later test meets a Teams
    card that answers chats or a poller that reaches for Microsoft."""
    c = TestClient(server.app)

    def setUp(self): self.made = []
    def tearDown(self):
        for cid in self.made:
            self.c.post(f'/api/connectors/{cid}/ms/signout')
            for s in server.store.list_sources(active_only=False):
                if s.get('ConnectorId') == cid: server.store.save_source({**s, 'Active': 0}, 'test')

    def _card(self, name, kind='teams'):
        cid = self.c.post('/api/connectors', json={'Type': kind, 'Name': name}).json()['connectorId']
        self.made.append(cid); return cid

    def _sign_in(self, cid, account, rt):
        start = {'device_code': 'D', 'user_code': 'ABCD-1234', 'verification_uri': 'https://microsoft.com/devicelogin', 'expires_in': 900, 'interval': 5}
        with mock.patch.object(msauth, 'device_start', return_value=start) as ds:
            flow = self.c.post(f'/api/connectors/{cid}/ms/signin', json={'code': True}).json()['flow']
        self.assertEqual(ds.call_args.args[1], msauth.TEAMS_SCOPES, 'a Teams card asks for chats, not mail')
        with mock.patch.object(msauth, 'device_poll', return_value={'access_token': 'A', 'refresh_token': rt, 'expires_in': 3600}), \
             mock.patch.object(msauth, 'me', return_value={'account': account, 'name': 'Alex Doyle'}), \
             mock.patch.object(server, '_poll_reports'):
            return self.c.post(f'/api/connectors/{cid}/ms/poll', json={'flow': flow}).json()

    def test_two_tenants_two_cards_each_its_own_chats(self):
        one, two = self._card('Northwind Teams (multi)'), self._card('Contoso Teams (multi)')
        self.assertEqual(self._sign_in(one, 'teams-one@northwind.example', 'rt-t1')['status'], 'ok')
        self.assertEqual(self._sign_in(two, 'teams-two@contoso.example', 'rt-t2')['status'], 'ok')
        st = server.store
        owner = {s['Address']: s['ConnectorId'] for s in st.list_sources() if s['Channel'] == 'teams'}
        self.assertEqual((owner['teams-one@northwind.example'], owner['teams-two@contoso.example']), (one, two))
        self.assertEqual(json.loads(st.get_connector(two)['ConfigJson'])['auth'], 'user')

    def test_the_same_account_on_two_teams_cards_is_refused(self):
        one, two = self._card('Same Teams A'), self._card('Same Teams B')
        self.assertEqual(self._sign_in(one, 'same-teams@northwind.example', 'rt-ta')['status'], 'ok')
        r = self._sign_in(two, 'same-teams@northwind.example', 'rt-tb')
        self.assertEqual(r['status'], 'error'); self.assertIn('Same Teams A', r['detail'])
        self.assertFalse(server.store.get_connector(two, with_secret=True).get('Secret'))

    def test_the_same_account_as_an_outlook_card_is_not_refused(self):
        ol = self._card('Mail beside Teams', 'outlook')
        server.store.save_connector({'ConnectorId': ol, 'Active': 1, 'Secret': 'rt-o',
                                     'ConfigJson': json.dumps({'auth': 'user', 'account': 'both@northwind.example'})}, 'test')
        self.assertEqual(self._sign_in(self._card('Teams beside mail'), 'both@northwind.example', 'rt-tt')['status'], 'ok')


if __name__ == '__main__':
    unittest.main()


class AnotherDatabaseOfAConnectedKind(unittest.TestCase):
    """The owner, 2026-12-14, after an agent hit a wall: "probably new card i assume. Why does the agent not ask me to add it no?" One SQL Server
    card pointed at a local server; a task needed a lookup in a database on an Azure SQL server no card points at. The agent was told only "SQL
    Server (mssql, connector_id N)", read SQL as connected, and wrote its own script. Now it sees where the card points; a call naming the other
    place runs on no other card's connection - it is his Connect card for another card there, filled in, no secret; his green Test on that new
    card is the press, and the call hears what came of it, connector_id and all. Invented world, the real routes; no SQL Server is reached."""

    def setUp(self):
        from taskuary import agenttools, reports
        self.s, self.agenttools = server.store, agenttools
        self.tid = self.s.create_task({'Title': 'Look up the Q3 ledger totals', 'Kind': 'general', 'Status': 'open'}, 'owner')
        self.local = self.s.connectors_by_type('mssql')[0]['ConnectorId']
        self.s.save_connector({'ConnectorId': self.local, 'Active': 1, 'Roles': 'tool,report',
                               'ConfigJson': json.dumps({'server': 'NW-SQL01', 'database': 'UserDb', 'auth': 'windows'})}, 'test')
        self.s.touch_connector(self.local)                                           # ...tested green: connected
        self.ran = []
        self.reg = mock.patch.dict(reports.REGISTRY, {'mssql': lambda cfg: self.ran.append(cfg) or ('1 row', '[{"Total": 42}]')})
        self.reg.start()
        self.added = []

    def tearDown(self):
        self.reg.stop()
        for cid in self.added: self.s.save_connector({'ConnectorId': cid, 'Active': 0, 'Name': f'removed {cid}', 'ConfigJson': '{}'}, 'test')
        self.s.save_connector({'ConnectorId': self.local, 'Active': 0, 'ConfigJson': '{}'}, 'test')

    def agent(self):
        from taskuary import config, guard
        srv = config.load()['server']
        return {'X-Taskuary-Token': srv['agent_token'], guard.TASK_HDR: guard.task_proof(srv, self.tid)}

    def call(self, **kw):
        return TestClient(server.app).post('/api/tools/run', headers=self.agent(), json={'type': 'mssql', 'task_id': self.tid, **kw})

    def test_the_agent_sees_where_each_card_points(self):
        said = self.agenttools.connected_now(self.s, self.tid)
        self.assertIn(f'connector_id {self.local}; server NW-SQL01, database UserDb, auth windows)', said)
        self.assertIn('one of these at another place too (run_system naming that place raises its card)', said)

    def test_a_call_naming_its_own_cards_place_runs_there(self):
        r = self.call(server='nw-sql01', database='userdb', query='SELECT COUNT(*) FROM Users')
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual([x.get('connector_id') for x in self.ran], [self.local])

    def test_another_place_is_his_connect_card_and_his_green_test_runs_it_on_the_new_card(self):
        from urllib.parse import unquote
        from taskuary import mssql, verdicts
        az = {'server': 'nw-sql-prod.database.windows.net', 'database': 'Ledger'}
        r = self.call(**az, auth='entra', password='from-the-project-env', query='SELECT SUM(Amount) AS Total FROM Q3')
        self.assertEqual(r.status_code, 202, r.text)
        self.assertEqual(self.ran, [], 'it ran on the card of another server')
        rv = self.s.get_review(r.json()['review'])
        p = json.loads(rv['DraftText'])
        self.assertEqual(p['connect'], {**az, 'auth': 'entra'})                           # ...where, and how it signs in - never the password
        self.assertNotIn('password', json.dumps(p)); self.assertNotIn('connector_id', p)
        self.assertIn('nw-sql-prod.database.windows.net', rv['Reason'] or rv['DraftText'])
        fix = outbound.review_connect(self.s, rv)
        self.assertEqual(fix['label'], 'Connect Microsoft SQL Server')
        self.assertIn('No Microsoft SQL Server card of yours points at server nw-sql-prod.database.windows.net, database Ledger', fix['says'])
        href, _, add = fix['href'].partition('&add=')
        self.assertEqual((href, json.loads(unquote(add))), ('#connector=mssql', {**az, 'auth': 'entra'}))
        # ...the same call again names his first card by number: refused with the way, never run there
        wrong = self.call(**az, connector_id=self.local, query='SELECT 1')
        self.assertEqual(wrong.status_code, 422); self.assertIn('does not point at', wrong.text); self.assertEqual(self.ran, [])
        # ...his Connect: a new card of that kind, Add another, filled in from the link; his password, his Test
        c = TestClient(server.app)
        made = c.post('/api/connectors', json={'Type': 'mssql', 'Name': 'Ledger (Azure SQL)', 'ConfigJson': json.dumps({**az, 'auth': 'sql', 'username': 'reader'})})
        self.assertEqual(made.status_code, 200, made.text)
        new = made.json()['connectorId']; self.added.append(new)
        c.post('/api/connectors', json={'ConnectorId': new, 'Secret': 'typed-on-the-card', 'Active': True})
        settled = []
        real = verdicts.decide
        with mock.patch.object(mssql, 'test', return_value={'ok': True, 'version': 'Microsoft SQL Azure (RTM) 12.0', 'database': 'Ledger'}), \
             mock.patch.object(verdicts, 'decide', side_effect=lambda *a, **k: settled.append(real(*a, **k)) or settled[-1]):
            t = c.post(f'/api/connectors/{new}/test')
            self.assertTrue(t.json()["ok"], t.text)
            from tests.waiting import until
            until(lambda: settled, 10)
        self.assertEqual([x.get('connector_id') for x in self.ran], [new])               # ...on the new card, and only there
        done = self.s.get_review(rv['ReviewId'])
        self.assertEqual(done['Status'], 'approved')
        self.assertIn(f'connector_id {new}', done['FinalText'])
        self.assertIsNone(outbound.review_connect(self.s, done))
        # ...and a second Test finds nothing waiting: the card ran once
        with mock.patch.object(mssql, 'test', return_value={'ok': True, 'version': 'v', 'database': 'Ledger'}):
            self.assertEqual(server._connected_for(self.s.get_connector(new)), [])

    def test_run_system_raises_the_same_card_on_its_one_road(self):
        """The agent's own tool, not the REST door: a run_system naming the other place is the card propose raises (kind system), carrying
        where it reads and no password - one road, the same card."""
        r = TestClient(server.app).post(f'/api/mcp?task={self.tid}', headers=self.agent(), json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {
            'name': 'run_system', 'arguments': {'type': 'mssql', 'server': 'nw-sql-prod.database.windows.net', 'database': 'Ledger', 'auth': 'sql',
                                                'username': 'reader', 'password': 'from-the-project-env', 'query': 'SELECT 1'}}})
        said = r.json()['result']['content'][0]['text']
        self.assertEqual(self.ran, [], said)
        [rv] = self.s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action'", (self.tid,))
        p = json.loads(rv['DraftText'])
        self.assertEqual(p['connect'], {'server': 'nw-sql-prod.database.windows.net', 'database': 'Ledger', 'auth': 'sql', 'username': 'reader'})
        self.assertNotIn('from-the-project-env', rv['DraftText'] + said)
        self.assertIn('waits for his press', said)

    def test_a_field_no_card_of_its_kind_keeps_is_no_other_place(self):
        """Only what his cards of that kind name of their own place makes another place: a field none of them keeps (a port, a region) is
        stripped as ever and the call runs on his card - never a Connect card for a place nobody saves."""
        r = self.call(port=1433, query='SELECT 1')
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual([x.get('connector_id') for x in self.ran], [self.local])

    def test_a_write_raised_for_another_place_waits_for_his_own_press_after_the_green_test(self):
        """Locked rule 9: his Test is the press of a READ that waited for that card; a statement that writes stays on its card, its Connect
        now its Approve, and runs only at his press of it."""
        from taskuary import mssql, proposals
        az = {'server': 'nw-sql-prod.database.windows.net', 'database': 'Ledger'}
        r = self.call(**az, query="UPDATE Q3 SET Amount = 0 WHERE Id = 7")
        self.assertEqual(r.status_code, 202, r.text)
        rid = r.json()['review']
        new = self.s.save_connector({'Type': 'mssql', 'Name': 'Ledger write test', 'Active': 1, 'Roles': 'tool,report', 'ConfigJson': json.dumps({**az, 'auth': 'sql'})}, 'test')
        self.added.append(new)
        with mock.patch.object(mssql, 'test', return_value={'ok': True, 'version': 'v', 'database': 'Ledger'}):
            self.assertEqual(server._connected_for(self.s.get_connector(new)), [])
        self.assertEqual((self.s.get_review(rid)['Status'], self.ran), ('pending', []))
        self.assertEqual([x['ReviewId'] for x in outbound.waits_on(self.s, self.s.get_connector(new))], [rid])
