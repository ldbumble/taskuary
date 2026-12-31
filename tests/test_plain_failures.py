"""A failed connection Test says what went wrong and what to do next, in words - never a socket's errno or a server's bytes."""
import imaplib, json, socket, unittest
from unittest import mock
import requests
from taskuary import channels, imapmail
from taskuary.channels import plain_failure


def http_error(code):
    r = requests.Response(); r.status_code = code; r.url = 'https://api.vendor.example/me'
    return requests.HTTPError(f'{code} Client Error: for url: {r.url}', response=r)


class PlainFailureTests(unittest.TestCase):
    def test_common_failures_get_a_sentence(self):
        self.assertIn('key or password', plain_failure(http_error(401)))
        self.assertIn('would not let it in', plain_failure(http_error(403)))
        self.assertIn('key or password', plain_failure(RuntimeError('401 Client Error: Unauthorized for url: https://x.example')))
        self.assertIn('address could not be found', plain_failure(socket.gaierror(11001, 'getaddrinfo failed')))
        self.assertIn('did not answer in time', plain_failure(TimeoutError('timed out')))
        self.assertIn('did not answer in time', plain_failure(requests.ConnectTimeout('ConnectTimeout: read timed out')))
        self.assertIn('turned the connection away', plain_failure(ConnectionRefusedError(10061, 'No connection could be made because the target machine actively refused it')))

    def test_a_cards_trouble_has_its_kind_and_heading_beside_its_sentence(self):
        """The note at a card's top (2026-12-31) says what kind of trouble it is and offers the press that fixes it: read here, never from the words."""
        for e, kind in ((http_error(401), 'key'), (http_error(403), 'access'), (http_error(503), 'service'), (http_error(429), 'slow'),
                        (TimeoutError('timed out'), 'timeout'), (socket.gaierror(11001, 'getaddrinfo failed'), 'address'), (RuntimeError('no mailbox address set'), 'other')):
            got = channels.failure(e); self.assertEqual(got[0], kind, e); self.assertEqual(got[1], plain_failure(e)); self.assertIn(kind, channels.TROUBLE)
        self.assertIsNone(channels.card_trouble({'Type': 'slack', 'LastError': None}))
        t = channels.card_trouble({'Type': 'slack', 'LastError': 'HTTPSConnectionPool: Read timed out.'}, 'failing')
        self.assertEqual((t['kind'], t['title']), ('timeout', 'Timed out')); self.assertIn('did not answer in time', t['line'])
        self.assertEqual(channels.card_trouble({'Type': 'slack', 'LastError': '401 Client Error: Unauthorized'}, 'signed_out')['kind'], 'signin')
        self.assertEqual(channels.card_trouble({'Type': 'linkedin', 'LastError': None}, 'signed_out')['title'], 'Sign-in expired')
        self.assertNotIn('Save and Test', plain_failure(http_error(401)))       # the card has no Save

    def test_a_raw_web_failure_left_on_a_run_is_said_in_words(self):
        """A run's failure kept as requests words it (2026-11-09) - the host, port and seconds never reach the screen."""
        from taskuary import failures
        slow = failures.classify("HTTPSConnectionPool(host='ai.northwind.example', port=443): Read timed out. (read timeout=180)")['sentence']
        gone = failures.classify("HTTPSConnectionPool(host='ai.northwind.example', port=443): Max retries exceeded with url: /v1 "
                                 "(Caused by NewConnectionError('Failed to establish a new connection'))")['sentence']
        self.assertTrue(slow.startswith('The service did not answer in time'), slow)
        self.assertTrue(gone.startswith('The service could not be reached'), gone)
        for x in (slow, gone): self.assertNotRegex(x, r'ConnectionPool|northwind|443')

    def test_a_cli_failure_reaches_the_screen_without_its_colour_codes(self):
        """Walk 15 (AI-ERR): a dead Codex turn showed "\\x1b[2m2026-11-24T09:27:06Z\\x1b[0m \\x1b[31mERROR\\x1b[0m ..." on the task and the rail -
        its stderr's colour codes as text. The failure's sentence (failures.classify: the chat's failed turn and run_failed read it) keeps the
        words, never the codes."""
        from taskuary import failures, funnel
        raw = ('session/prompt: The Codex app-server exited with code 4294967295. The agent starts it again on the next request. '
               '\x1b[2m2026-11-24T09:27:06Z\x1b[0m \x1b[31mERROR\x1b[0m \x1b[2mcodex_app_server\x1b[0m: `[features].multi_agent` is deprecated.')
        for said in (failures.classify(raw)['sentence'], funnel.failure(raw)['sentence']):
            self.assertNotIn('\x1b', said); self.assertNotRegex(said, r'\[\d+m')
            self.assertIn('exited with code 4294967295', said); self.assertIn('ERROR codex_app_server', said)

    def test_a_mail_read_cut_off_part_way_is_said_in_words_with_the_way_on(self):
        """A mailbox poll whose connection dropped mid-read (an IMAP socket's EOF, Graph's RemoteDisconnected, a reset) reached the card and
        the bell as the socket's own words, or as the folder and a page of requests' repr - with nothing to say it is retried."""
        for raw in (imaplib.IMAP4.abort('socket error: EOF'), ConnectionResetError(104, 'Connection reset by peer'),
                    RuntimeError("inbox: ('Connection aborted.', RemoteDisconnected('Remote end closed connection without response'))"),
                    RuntimeError("inbox: HTTPSConnectionPool(host='graph.microsoft.com', port=443): Max retries exceeded with url: "
                                 "/v1.0/users/alex@northwind.example/mailFolders/inbox/messages (Caused by ProtocolError('Connection aborted.'))")):
            said = plain_failure(raw)
            self.assertIn('tried again on every poll', said, raw)
            self.assertNotRegex(said, r'socket|Remote|ConnectionPool|northwind|Errno')
        self.assertIn('could not be reached', plain_failure(RuntimeError("HTTPSConnectionPool(host='mail.northwind.example', port=443): "
                                                                         "Max retries exceeded with url: /x (Caused by SSLError('bad handshake'))")))

    def test_a_throttled_read_is_said_in_words_and_no_url_reaches_the_card(self):
        """Graph throttles a mailbox on a long catch-up: "inbox: 429 Client Error: Too Many Requests for url: https://graph.../users/<the
        mailbox>/..." reached the card and the bell whole. And any other status left as requests words it carried the same URL."""
        url = 'https://graph.microsoft.com/v1.0/users/alex@northwind.example/mailFolders/inbox/messages'
        said = plain_failure(RuntimeError(f'inbox: 429 Client Error: Too Many Requests for url: {url}'))
        self.assertIn('tried again on every poll', said); self.assertNotIn('northwind', said)
        said = plain_failure(RuntimeError(f'inbox: 400 Client Error: Bad Request for url: {url}'))
        self.assertIn('400', said); self.assertNotIn('northwind', said); self.assertNotIn('graph.microsoft.com', said)

    def test_a_missing_file_of_its_own_is_an_update_never_a_missing_coding_tool(self):
        # the owner, 2026-12-29: his Codex was installed, and an update under the running app read "The coding tool isn't installed"
        from pathlib import Path
        from taskuary import failures
        gone = str(Path(failures.__file__).parent / 'templates' / 'prompts' / 'task-note.md')
        for e in (FileNotFoundError(2, 'No such file or directory', gone), f"[Errno 2] No such file or directory: {gone!r}"):
            self.assertIn('updated while it was running', failures.classify(e)['sentence'])
        self.assertIn("isn't installed", failures.classify(FileNotFoundError(2, 'No such file or directory', 'codex'))['sentence'])

    def test_our_own_words_pass_through(self):
        self.assertEqual(plain_failure(RuntimeError('no mailbox address set')), 'no mailbox address set')
        from taskuary.msauth import LAPSED
        self.assertIn(LAPSED, plain_failure(RuntimeError(f'{LAPSED} - sign in again (401)')))

    def test_imap_password_refusal_names_the_app_password(self):
        c = {'Type': 'imap', 'Secret': 'pw', 'ConfigJson': json.dumps({'address': 'alex@northwind.example', 'imap_host': 'imap.northwind.example'})}
        M = mock.MagicMock(); M.login.side_effect = imaplib.IMAP4.error(b'[AUTHENTICATIONFAILED] Invalid credentials (Failure)')
        with mock.patch('imaplib.IMAP4_SSL', return_value=M), mock.patch.object(imapmail, 'verify_pin'):
            with self.assertRaises(RuntimeError) as e: imapmail._login(c)
        self.assertIn('app password', str(e.exception)); self.assertNotIn('AUTHENTICATIONFAILED', str(e.exception))

    def test_imap_trouble_that_is_not_the_password_keeps_its_own_words(self):
        # a dropped connection or "too many connections" is not the owner's password, and must not send them for an app password
        c = {'Type': 'imap', 'Secret': 'pw', 'ConfigJson': json.dumps({'address': 'alex@northwind.example', 'imap_host': 'imap.northwind.example'})}
        for err in (imaplib.IMAP4.abort('socket error: EOF'), imaplib.IMAP4.error(b'[UNAVAILABLE] Too many simultaneous connections')):
            M = mock.MagicMock(); M.login.side_effect = err
            with mock.patch('imaplib.IMAP4_SSL', return_value=M), mock.patch.object(imapmail, 'verify_pin'):
                with self.assertRaises(imaplib.IMAP4.error) as e: imapmail._login(c)
            self.assertNotIn('app password', str(e.exception))

    def test_the_test_button_reports_the_sentence_and_keeps_the_raw_error_on_the_row(self):
        from taskuary.store import MemoryStore
        s = MemoryStore(); cid = s.get_connector_by_type('teams')['ConnectorId']
        with mock.patch.object(channels, 'graph_creds', side_effect=socket.gaierror(11001, 'getaddrinfo failed')):
            out = channels.test_connector(s, cid)
        self.assertFalse(out['ok']); self.assertIn('address could not be found', out['detail'])
        self.assertIn('getaddrinfo', s.get_connector(cid)['LastError'])


if __name__ == '__main__': unittest.main()


class StopAndCancelTests(unittest.TestCase):
    def test_cancel_takes_the_chatgpt_listener_down_now(self):
        from taskuary import chatgptauth
        srv = mock.MagicMock(); chatgptauth._FLOWS['f1'] = {'srv': srv, 'at': 0}
        chatgptauth.cancel('f1')
        self.assertNotIn('f1', chatgptauth._FLOWS); srv.shutdown.assert_called_once()
        chatgptauth.cancel('gone')                    # a flow already over is no error


class NumberSettingTests(unittest.TestCase):
    def test_a_number_setting_takes_zero_or_more_or_blank_for_its_default(self):
        """-5 days of Timeline said Saved and emptied the Timeline (the 2026-10-07 click-through)."""
        from fastapi.testclient import TestClient
        from taskuary import server
        from taskuary.store import MemoryStore
        s = MemoryStore()
        with mock.patch.object(server, 'store', s):
            c = TestClient(server.app)
            for bad in ('-5', 'often', 'nan', 'inf'):
                r = c.patch('/api/settings', json={'name': 'feed_days', 'value': bad})
                self.assertEqual(r.status_code, 422, bad); self.assertIn('Work rail lookback', r.json()['detail'])
            self.assertEqual(s.get_settings()['feed_days'], '14')
            for good in ('21', '0', ''):
                self.assertEqual(c.patch('/api/settings', json={'name': 'feed_days', 'value': good}).status_code, 200, good)
            self.assertEqual(c.patch('/api/settings', json={'name': 'ui_note', 'value': '-5'}).status_code, 200, 'not a number knob')

    def test_a_setting_changed_on_the_page_is_in_the_audit_log(self):
        from fastapi.testclient import TestClient
        from taskuary import server
        from taskuary.store import MemoryStore
        s = MemoryStore()
        with mock.patch.object(server, 'store', s):
            self.assertEqual(TestClient(server.app).patch('/api/settings', json={'name': 'feed_days', 'value': '21'}).status_code, 200)
        rows = s.list_audit('setting', 0)
        self.assertEqual(len(rows), 1)
        self.assertEqual(json.loads(rows[0]['Detail']), {'key': 'feed_days', 'from': '14', 'to': '21'})


class CardErrorWordsTests(unittest.TestCase):
    """The 2026-10-19 UI walk: the GitHub card printed "401 Client Error: Unauthorized for url: https://api.github.com/user" under
    Save, and the Slack card "invalid_auth" - the raw LastError, and the save's own discovery error, drawn as they came."""
    def test_an_api_that_says_no_in_its_own_word_is_a_refused_key(self):
        for raw in ('slack auth.test: invalid_auth', 'slack conversations.history: token_revoked', 'not_authed', 'Bad credentials'):
            self.assertIn('key or password', plain_failure(RuntimeError(raw)), raw)
        self.assertEqual(channels.plain_error_text(None), ''); self.assertEqual(channels.plain_error_text('no mailbox address set'), 'no mailbox address set')

    def test_the_card_list_carries_the_plain_words_and_keeps_the_raw_error(self):
        from fastapi.testclient import TestClient
        from taskuary import server
        from taskuary.store import MemoryStore
        s = MemoryStore(); cid = s.get_connector_by_type('slack')['ConnectorId']
        s.touch_connector(cid, 'slack auth.test: invalid_auth')
        with mock.patch.object(server, 'store', s):
            row = next(c for c in TestClient(server.app).get('/api/connectors').json()['data'] if c['ConnectorId'] == cid)
        self.assertEqual(row['LastError'], 'slack auth.test: invalid_auth', 'kept raw: problems.lapsed reads it')
        self.assertIn('key or password', row['LastErrorPlain']); self.assertNotIn('invalid_auth', row['LastErrorPlain'])

    def test_a_github_token_refused_on_save_says_so_in_words(self):
        from fastapi.testclient import TestClient
        from taskuary import server
        from taskuary.store import MemoryStore
        s = MemoryStore(); cid = s.get_connector_by_type('github')['ConnectorId']
        with mock.patch.object(server, 'store', s), mock.patch.object(channels, 'github_discover',
                side_effect=RuntimeError('401 Client Error: Unauthorized for url: https://api.vendor.example/user')), \
                mock.patch('taskuary.docsync.sync_connections'):
            d = TestClient(server.app).post('/api/connectors', json={'ConnectorId': cid, 'ConfigJson': '{}', 'Secret': 'not-a-token'}).json()
        self.assertIn('key or password', d['discovery']['error']); self.assertNotIn('Client Error', d['discovery']['error'])
