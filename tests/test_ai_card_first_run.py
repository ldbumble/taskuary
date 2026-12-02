"""An OpenAI-compatible AI card connected in first-run setup (2026-11-03): its Test passed, then the mail came back "wrong format",
and setup's last page said "One thing left: your AI" over a card that was connected. The card is a generic OpenAI-compatible endpoint here,
at a .example address on this computer; the people are invented."""
import json, unittest
import pytest
from unittest import mock

from taskuary import brainroute, capabilities, firstrun, llm
from taskuary.store import MemoryStore

VERDICT = {'intent': 'task', 'why': 'asks for approval', 'title': 'Approve the Q3 invoice', 'summary': 'Erin asks Alex to approve it.',
           'checklist': ['Approve the invoice'], 'kind': 'task'}
CODE = 'code-1234567890abcdef'


class _Proxy:
    """An OpenAI-compatible proxy on this computer: /v1/models lists `models`, and each chat call is answered by `answer(body)` ->
    (status, json). Every body it was sent is kept."""
    def __init__(self, allow, answer, models=('card-default',)):
        import http.server, threading
        me, self.bodies = self, []
        class H(http.server.BaseHTTPRequestHandler):
            def _send(self, code, body):
                self.send_response(code); self.send_header('Content-Type', 'application/json'); self.end_headers()
                self.wfile.write(json.dumps(body).encode())
            def do_GET(self): self._send(200, {'data': [{'id': m} for m in models]})
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)) or b'{}')
                me.bodies.append(body); self._send(*answer(body))
            def log_message(self, *a): pass
        self.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
        self.url = f'http://127.0.0.1:{allow(self.srv.server_address[1])}'
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
    def __enter__(self): return self
    def __exit__(self, *a): self.srv.shutdown(); self.srv.server_close()


def said(content): return 200, {'choices': [{'message': {'role': 'assistant', 'content': content}, 'finish_reason': 'stop'}]}


class AiCardFirstRunTests(unittest.TestCase):
    @pytest.fixture(autouse=True)
    def _loopback(self, allow_test_port): self.allow = allow_test_port

    def setUp(self):
        llm._FORMAT_FROM.clear(); firstrun._ANSWERED.clear()
        self.s = MemoryStore(); self.cid = self.s.get_connector_by_type('hipaa_ai')['ConnectorId']
        self.p = [mock.patch('taskuary.config.load', return_value={}), mock.patch('taskuary.llm.sleep')]
        for p in self.p: p.start()

    def tearDown(self):
        for p in reversed(self.p): p.stop()

    def choose(self, proxy): return firstrun.choose_key(self.s, 'hipaa_ai', CODE, cid=self.cid, config={'base_url': proxy.url})
    def card_model(self): return json.loads(self.s.get_connector(self.cid).get('ConfigJson') or '{}').get('model')

    def test_a_proxy_that_refuses_the_schema_and_answers_in_parts_passes_the_test_email(self):
        fenced = f'```json\n{json.dumps(VERDICT)}\n```'
        def answer(b):
            if (b.get('response_format') or {}).get('type') == 'json_schema':
                return 500, {'error': {'message': 'upstream error: response_format json_schema is not supported for this model'}}
            return said([{'type': 'text', 'text': fenced}])
        with _Proxy(self.allow, answer) as p: out = self.choose(p)
        self.assertTrue(out['ok'], out)
        st = firstrun.state(self.s)
        self.assertEqual((st['step'], st['brain']['ready'], st['brain']['pick']), ('email', True, f'connector:{self.cid}'))
        self.assertTrue(next(r for r in st['rail'] if r['key'] == 'ai')['done'])

    def test_a_test_email_that_still_fails_says_what_came_back(self):
        with _Proxy(self.allow, lambda b: said('Sure! Happy to help Alex with that invoice.')) as p: out = self.choose(p)
        self.assertFalse(out['ok'])
        self.assertIn('plain words instead of the JSON', out['detail'])
        self.assertIn('Happy to help Alex', out['detail'])

    def test_the_test_email_is_sorted_on_the_model_triage_will_run(self):
        """Switching triage to the gateway's quickest model came AFTER the test email, so the mail was sorted on a model nobody
        had tried. Tried first now - and one that cannot sort it leaves the card's own model doing the job."""
        good = lambda b: said(json.dumps(VERDICT))
        with _Proxy(self.allow, good, models=('card-default', 'x-flash', 'x-sonnet')) as p: out = self.choose(p)
        self.assertTrue(out['ok'], out)
        self.assertEqual(p.bodies[-1]['model'], 'x-flash')
        # the quick model is the card's light tier now (firstrun.fill_tiers); its model box keeps the normal one
        conf = json.loads(self.s.get_connector(self.cid)['ConfigJson'])
        self.assertEqual((conf['light_model'], self.card_model()), ('x-flash', 'x-sonnet'))
        llm._FORMAT_FROM.clear(); self.s = MemoryStore(); self.cid = self.s.get_connector_by_type('hipaa_ai')['ConnectorId']
        flaky = lambda b: said('I cannot help with that.') if b.get('model') == 'x-flash' else good(b)
        with _Proxy(self.allow, flaky, models=('card-default', 'x-flash', 'x-sonnet')) as p: out = self.choose(p)
        self.assertTrue(out['ok'], out)
        self.assertIn('x-flash', [b.get('model') for b in p.bodies])
        self.assertNotEqual(self.card_model(), 'x-flash')
        self.assertNotIn('light_model', json.loads(self.s.get_connector(self.cid)['ConfigJson']))
        self.assertEqual(self.s.get_setting('triage_ai'), f'connector:{self.cid}')

    def test_connecting_asks_each_tier_model_once_and_both_at_once(self):
        """Walk 35, D5: connecting the gateway took 1-8 minutes - the tiers (fill_tiers) and the jobs (models_by_job) each asked the model and
        strong tiers "ok?", one after the other, so a slow strong model was waited on four times. Each is asked once a connect, both at once."""
        import threading, time
        asked, live, peak, lock = [], [0], [0], threading.Lock()
        def answer(b):
            if 'Reply with: ok' in json.dumps(b.get('messages')):
                with lock: asked.append(b['model']); live[0] += 1; peak[0] = max(peak[0], live[0])
                time.sleep(0.8)
                with lock: live[0] -= 1
                return said('ok')
            return said(json.dumps(VERDICT))
        t0 = time.monotonic()
        with _Proxy(self.allow, answer, models=('card-default', 'x-hydrogen', 'x-neon')) as p: out = self.choose(p)
        took = time.monotonic() - t0
        self.assertTrue(out['ok'], out)
        self.assertEqual(sorted(asked), ['x-hydrogen', 'x-neon'], 'each tier model asked once a connect')
        self.assertEqual(peak[0], 2, 'the model and strong tiers asked at once')
        self.assertLess(took, 2.4, f'one round of probes, not four in a row: {took:.1f}s')

    def test_a_slow_strong_model_never_holds_the_connect_and_a_saved_tier_is_not_asked_again(self):
        """Walk 36: the strong model took longer than its 180 s read timeout - the connect failed whole though the quick model answered in a
        second, and a card whose strong box was already saved still waited it out (220 s) to fill its quick one. The card works once one of
        its models answers; a slow one is given PROBE_WAIT and kept as slow; a box already saved is not asked again."""
        import time
        asked = []
        def answer(b):
            asked.append(b['model'])
            if b['model'] == 'x-neon': time.sleep(3)
            return said('ok') if 'Reply with: ok' in json.dumps(b.get('messages')) else said(json.dumps(VERDICT))
        for boxes in ({'model': 'x-neon', 'strong_model': 'x-neon'}, {'model': 'x-hydrogen', 'strong_model': 'x-hydrogen'}):
            firstrun._ANSWERED.clear(); asked.clear(); self.s = MemoryStore(); self.cid = self.s.get_connector_by_type('hipaa_ai')['ConnectorId']
            with mock.patch.object(firstrun, 'PROBE_WAIT', 1, create=True), _Proxy(self.allow, answer, models=('x-hydrogen', 'x-neon')) as p:
                t0 = time.monotonic(); out = firstrun.choose_key(self.s, 'hipaa_ai', CODE, cid=self.cid, config={'base_url': p.url, **boxes})
                took = time.monotonic() - t0
            self.assertTrue(out['ok'], (boxes, out))
            self.assertLess(took, 2.5, f'{boxes}: the connect waited on a slow model: {took:.1f}s')
            if boxes['model'] == 'x-hydrogen': self.assertNotIn('x-neon', asked, 'a strong box already saved is not asked to fill the quick one')

    def test_with_only_the_card_every_job_that_needs_an_ai_has_one_and_coding_has_none(self):
        with _Proxy(self.allow, lambda b: said(json.dumps(VERDICT))) as p: self.assertTrue(self.choose(p)['ok'])
        self.assertTrue(capabilities.has_ai(self.s))
        for job in ('triage', 'draft', 'advisor', 'summary', 'assistant', 'general'):
            self.assertEqual(brainroute.choose(self.s, job).pick, f'connector:{self.cid}', job)
        self.assertEqual(brainroute.choose(self.s, 'coding').pick, '')          # a coding agent still needs a CLI

    def test_the_finish_page_says_what_came_back_when_the_mail_still_cannot_be_read(self):
        """Setup's last page read "One thing left: your AI ... its answers came back in a form Taskuary can't read" and nothing more."""
        from taskuary import ingest
        with _Proxy(self.allow, lambda b: said(json.dumps(VERDICT))) as p: self.assertTrue(self.choose(p)['ok'])
        msg = {'external_id': 'm1', 'channel': 'email', 'from_email': 'erin.blake@northwind.example', 'subject': 'Q3 invoice',
               'body': 'Hi Alex, can you approve the Payworth invoice by Friday?'}
        ingest.ingest_message(self.s, msg, llm=lambda *a, **k: 'Happy to help - this looks like a task for Alex.')
        said_now = firstrun._ai_error(self.s)
        self.assertIn("can't read", said_now)
        self.assertIn('plain words instead of the JSON', said_now)
        self.assertIn('Happy to help', said_now)


if __name__ == '__main__':
    unittest.main()


def test_an_ai_card_says_what_its_access_code_has_spent_and_the_list_never_waits_for_it(monkeypatch):
    """The owner, 2026-11-29: "yes show spend on the card" - a walk's code ran into its cap with nothing on the card saying it was near. The
    card's line is what the gateway's /key/info says of its own key; the card list reads it kept, and a stale one is read again behind it."""
    import threading
    from taskuary import llm
    assert llm.spend_said({'spend': 62.04, 'max_budget': 80, 'budget_reset_at': '2026-12-29T00:00:00'}) == 'Spent $62.04 of $80.00 - resets 2026-12-29'
    assert llm.spend_said({'spend': 25.9503}) == 'Spent $25.95' and llm.spend_said({}) == ''
    started = []
    monkeypatch.setattr(threading, 'Thread', lambda target, args, daemon: type('T', (), {'start': lambda s: started.append(args)})())
    class S:
        def get_connector(self, cid, with_secret=False): return {'ConnectorId': cid, 'Type': 'hipaa_ai', 'ConfigJson': '{}', 'Secret': 'k'}
    llm._spend_cache.pop(901, None)
    card = {'ConnectorId': 901, 'Type': 'hipaa_ai', 'Active': 1}
    assert llm.spend_line(S(), card) == '' and len(started) == 1, 'first look: nothing kept yet, one read started behind it'
    assert llm.spend_line(S(), card) == '' and len(started) == 1, 'a read in flight is not started again'
    llm._spend_cache[901] = (llm.time.time(), 'Spent $60.00 of $80.00')
    assert llm.spend_line(S(), card) == 'Spent $60.00 of $80.00' and len(started) == 1


def test_a_connect_pressed_again_asks_the_model_again_rather_than_handing_back_its_kept_timeout(monkeypatch):
    "Walk 38: a retry within a minute answered 'did not answer in time' in half a second without asking the gateway."
    from taskuary import firstrun
    firstrun._ANSWERED.clear(); calls = []
    monkeypatch.setattr(firstrun, '_ask', lambda c, conf, m: calls.append(m) or (None, TimeoutError('slow')))
    monkeypatch.setattr(firstrun, 'tier_models', lambda *a, **k: {})
    from taskuary import llm
    monkeypatch.setattr(llm, 'list_models', lambda *a, **k: [])
    c, conf = {'Type': 'hipaa_ai', 'Secret': 'k'}, {'model': 'm1'}
    for _ in range(2):
        try: firstrun.first_answer(c, conf)
        except Exception: pass
    assert calls == ['m1', 'm1']
