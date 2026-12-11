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

    def test_the_test_email_is_sorted_on_the_cards_own_model_and_no_model_is_picked_for_him(self):
        """The test email is sorted on the model that will sort the mail. Nothing reads a model's tier off its name (the owner, 2026-12-02):
        a gateway that lists several models leaves every box blank - the card's own model, the gateway's alias - until he picks one."""
        good = lambda b: said(json.dumps(VERDICT))
        with _Proxy(self.allow, good, models=('card-default', 'x-flash', 'x-sonnet')) as p: out = self.choose(p)
        self.assertTrue(out['ok'], out)
        self.assertNotIn(p.bodies[-1]['model'], ('x-flash', 'x-sonnet'))
        conf = json.loads(self.s.get_connector(self.cid)['ConfigJson'])
        self.assertEqual([conf.get(k) for k in ('model', 'light_model', 'strong_model')], [None, None, None])
        self.assertEqual(self.s.get_setting('triage_ai'), f'connector:{self.cid}')

    def test_connecting_asks_each_model_his_boxes_name_once_and_all_at_once(self):
        """Walk 35, D5: connecting the gateway took 1-8 minutes - each model was asked "ok?" one after the other, a slow one waited on four
        times. Each model the card names is asked once a connect, all at once."""
        import threading
        asked, live, peak, lock, both = [], [0], [0], threading.Lock(), threading.Barrier(2)
        def answer(b):
            if 'Reply with: ok' in json.dumps(b.get('messages')):
                with lock: asked.append(b['model']); live[0] += 1; peak[0] = max(peak[0], live[0])
                try: both.wait(5)                              # held until the other model is being asked too
                except threading.BrokenBarrierError: pass
                with lock: live[0] -= 1
                return said('ok')
            return said(json.dumps(VERDICT))
        with _Proxy(self.allow, answer, models=('card-default', 'x-core', 'x-deep')) as p:
            out = firstrun.choose_key(self.s, 'hipaa_ai', CODE, cid=self.cid, config={'base_url': p.url, 'model': 'x-core', 'light_model': 'x-deep'})
        self.assertTrue(out['ok'], out)
        self.assertEqual(sorted(asked), ['x-core', 'x-deep'], 'each model asked once a connect')
        self.assertEqual(peak[0], 2, 'asked at once')

    def test_a_slow_model_never_holds_the_connect(self):
        """Walk 36: the strong model took longer than its 180 s read timeout - the connect failed whole though the quick model answered in a
        second. The card works once one of its models answers; a slow one is given PROBE_WAIT and kept as slow."""
        import threading
        asked, hold, deep = [], threading.Event(), threading.Event()
        def answer(b):
            asked.append(b['model'])
            if b['model'] == 'x-deep': hold.wait(30); deep.set()          # a model that answers only once the connect is over
            return said('ok') if 'Reply with: ok' in json.dumps(b.get('messages')) else said(json.dumps(VERDICT))
        for boxes in ({'model': 'x-core', 'strong_model': 'x-deep'}, {'light_model': 'x-core', 'model': 'x-deep'}):
            firstrun._ANSWERED.clear(); asked.clear(); hold.clear(); deep.clear()
            self.s = MemoryStore(); self.cid = self.s.get_connector_by_type('hipaa_ai')['ConnectorId']
            with mock.patch.object(firstrun, 'PROBE_WAIT', 0.5, create=True), _Proxy(self.allow, answer, models=('x-core', 'x-deep')) as p:
                try:
                    out = firstrun.choose_key(self.s, 'hipaa_ai', CODE, cid=self.cid, config={'base_url': p.url, **boxes})
                    held = not deep.is_set()                                  # the connect answered with the slow model still out
                finally: hold.set()
            self.assertTrue(out['ok'], (boxes, out))
            self.assertTrue(held, f'{boxes}: the connect waited on a slow model')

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
    read = []
    monkeypatch.setattr(llm, '_read_spend', lambda *a: read.append(a) or llm._spend_cache.__setitem__(a[0], (llm.time.time(), 'Spent $60.00 of $80.00')))
    class S:
        def get_connector(self, cid, with_secret=False): return {'ConnectorId': cid, 'Type': 'hipaa_ai', 'ConfigJson': '{}', 'Secret': 'k', 'Active': 1}
    llm._spend_cache.pop(901, None); monkeypatch.setattr(threading.Thread, 'start', lambda self: read.append('a thread'))
    card = {'ConnectorId': 901, 'Type': 'hipaa_ai', 'Active': 1}
    assert llm.spend_line(S(), card) == '' and read == [], 'a read: nothing kept yet, and nothing asked'
    llm.refresh_spend(S(), 901)                                     # ...the kept lists' clock asks the gateway
    assert llm.spend_line(S(), card) == 'Spent $60.00 of $80.00' and len(read) == 1
    llm._spend_cache.pop(901, None)


def test_a_connect_pressed_again_asks_the_model_again_rather_than_handing_back_its_kept_timeout(monkeypatch):
    "Walk 38: a retry within a minute answered 'did not answer in time' in half a second without asking the gateway."
    from taskuary import firstrun
    firstrun._ANSWERED.clear(); calls = []
    monkeypatch.setattr(firstrun, '_ask', lambda c, conf, m: calls.append(m) or (None, TimeoutError('slow')))
    from taskuary import llm
    monkeypatch.setattr(llm, 'list_models', lambda *a, **k: [])
    c, conf = {'Type': 'hipaa_ai', 'Secret': 'k'}, {'model': 'm1'}
    for _ in range(2):
        try: firstrun.first_answer(c, conf)
        except Exception: pass
    assert calls == ['m1', 'm1']


def test_a_gateway_that_answers_with_another_model_connects_a_card_with_no_model_named(monkeypatch):
    "A HIPAA AI code whose gateway's own model is not on the organisation's plan: the gateway answers with another model, and the card connects."
    import contextlib
    @contextlib.contextmanager
    def fell():
        yield {'fell': True, 'asked': 'hipaa-ai', 'answered': 'gemini-4-hydrogen'}
    monkeypatch.setattr(llm, 'hearing', fell)
    monkeypatch.setattr(llm, 'make_llm', lambda *a, **k: (lambda *a, **k: 'ok'))
    c = {'Type': 'hipaa_ai', 'Secret': 'code-for-northwind-0001', 'ConnectorId': 1}
    assert firstrun._ask(c, {'base_url': 'https://gateway.example'}, '') == (True, None)
    # ...a model HE named that another answers for is still said as a fallback
    ok, err = firstrun._ask(c, {'base_url': 'https://gateway.example'}, 'claude-sonnet-5-5')
    assert ok is False and 'fell back' in str(err)


def _hipaa(s) -> int:
    cid = s.get_connector_by_type('hipaa_ai')['ConnectorId']
    s.save_connector({'ConnectorId': cid, 'Secret': CODE, 'Active': 1, 'ConfigJson': json.dumps({'base_url': 'https://ai.northwind.example/v1'})}, 'owner')
    return cid


def test_upgrade_takes_the_rankings_claude_off_a_hipaa_card_once_and_keeps_his_own():
    "HIPAA AI has defaults, not Claude (the owner, 2026-12-02): what the 0.4.6.38 ranking set goes back to blank once; what he set stays."
    s = MemoryStore(); cid = _hipaa(s); p = f'connector:{cid}'
    s.merge_connector_config(cid, {'model': 'claude-sonnet-5-5', 'light_model': 'claude-haiku-5'})
    s.audit('connector', cid, 'fill_tiers', 'system', detail={'model': 'claude-sonnet-5-5', 'light_model': 'claude-haiku-5'})
    s.set_setting('assistant_model', 'claude-opus-5-5', 'owner'); s.set_setting('assistant_model_for', p, 'owner')
    brainroute.save_by_level(s, {'hard': {'pick': p, 'model': 'claude-opus-5-5'}}, 'migration')
    out = firstrun.hipaa_off_claude(s)
    conf = json.loads(s.get_connector(cid)['ConfigJson'])
    assert not conf.get('model') and not conf.get('light_model'), conf
    assert not s.get_setting('assistant_model') and brainroute.by_level(s)['hard'] == {'pick': p, 'model': ''}
    assert brainroute.strong_of(s, p) == llm.HIPAA_AI_LEVELS['hard'] and len(out) == 4, out
    assert llm.named(conf, 'hipaa_ai') == llm.HIPAA_AI_LEVELS['normal']
    s.merge_connector_config(cid, {'model': 'claude-sonnet-5-5'})
    assert firstrun.hipaa_off_claude(s) == [], 'once'
    # ...one he saved on the card himself, or a Hard row he set, stays
    t = MemoryStore(); tid = _hipaa(t); tp = f'connector:{tid}'
    t.merge_connector_config(tid, {'model': 'claude-sonnet-5-5'}); t.audit('connector', tid, 'save', 'owner', detail={'config_keys': ['model']})
    brainroute.save_by_level(t, {'hard': {'pick': tp, 'model': 'claude-opus-5-5'}}, 'owner')
    assert firstrun.hipaa_off_claude(t) == []
    assert json.loads(t.get_connector(tid)['ConfigJson'])['model'] == 'claude-sonnet-5-5'
    assert brainroute.by_level(t)['hard']['model'] == 'claude-opus-5-5'
