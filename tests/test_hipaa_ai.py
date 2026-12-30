"""HIPAA AI: the AI an organisation runs for its people (Vertex behind its own gateway), switched on with an access code -
the person's own gateway key, so usage is metered and billed per person and one code is revoked without touching anyone
else's (the owner, 2026-10-16: "it will be card called hipaa ai - access code"). The code is the only secret; the app ships
no key."""
import json, unittest
import pytest
from pathlib import Path
from unittest import mock

from taskuary import brainroute, llm
from taskuary.store import MemoryStore


@pytest.fixture(autouse=True)
def _every_model_answers():
    "A gateway here answers for every model it lists, unless a test says otherwise (firstrun.answers asks each agent tier once)."
    with mock.patch('taskuary.firstrun.answers', return_value=True): yield


from taskuary import firstrun as _fr
ANSWERS = _fr.answers               # the real one, for the test that drives it


class HipaaAiTests(unittest.TestCase):
    def test_it_is_an_ai_card_in_the_catalogue_and_on_every_install(self):
        self.assertIn('hipaa_ai', llm.AI_TYPES)
        cards = json.loads((Path(llm.__file__).parent / 'connectorcatalog.json').read_text(encoding='utf-8'))['cards']
        card = next(c for c in cards if c['type'] == 'hipaa_ai')
        self.assertEqual((card['title'], card['group']), ('HIPAA AI - access code', 'AI — agents & models'))
        self.assertTrue(MemoryStore().get_connector_by_type('hipaa_ai'))

    def test_the_access_code_is_the_bearer_key_to_the_gateway_and_the_model_is_its_alias(self):
        seen = {}
        def post(url, headers=None, json=None, timeout=None):
            seen.update(url=url, auth=headers.get('Authorization'), model=json.get('model'))
            r = mock.Mock(); r.status_code = 200; r.json.return_value = {'choices': [{'message': {'content': 'ok'}}]}
            return r
        fn = llm.make_llm('hipaa_ai', {'base_url': 'https://ai.northwind.example/v1/'}, 'hai-code-123')
        with mock.patch('taskuary.llm.requests.post', side_effect=post): self.assertEqual(fn('s', 'u'), 'ok')
        self.assertEqual(seen, {'url': 'https://ai.northwind.example/v1/chat/completions', 'auth': 'Bearer hai-code-123', 'model': 'hipaa-ai'})

    def test_with_no_gateway_address_it_says_whom_to_ask(self):
        with mock.patch.dict(llm.OPENAI_COMPATIBLE, {'hipaa_ai': ('', 'hipaa-ai')}), self.assertRaises(RuntimeError) as e:
            llm.make_llm('hipaa_ai', {}, 'hai-code-123')
        self.assertIn('gateway address', str(e.exception))


class ModelsByJobTests(unittest.TestCase):
    """Turning the card on points the jobs at it; each job's model is his, picked under Settings > Which AI does what from what the gateway
    lists (the owner, 2026-12-02: "why would you hard code some random words pro/flash. dumb. Just ask user to set it"). Blank is the card's
    own model - the gateway's own alias, which the gateway maps."""
    LISTED = ['qm-swift-3', 'qm-core-4', 'qm-deep-4', 'hipaa-ai']        # names that say nothing: the gateway's list, as it lists it

    def _card(self, conf=None):
        s = MemoryStore(); cid = s.get_connector_by_type('hipaa_ai')['ConnectorId']
        s.save_connector({'ConnectorId': cid, 'Secret': 'hai-code-123', 'Active': 1,
                          'ConfigJson': json.dumps({'base_url': 'https://ai.northwind.example/v1', **(conf or {})})}, 'owner')
        return s, cid

    def _conf(self, s, cid): return json.loads(s.get_connector(cid)['ConfigJson'] or '{}')

    def test_hipaa_enables_local_suggestions_but_respects_explicit_off(self):
        from taskuary import firstrun, suggest
        s, cid = self._card()
        firstrun.models_by_job(s, {}, cid)
        self.assertEqual(s.get_setting(suggest.BY), suggest.LOCAL)
        s.set_setting(suggest.BY, suggest.OFF, 'owner')
        firstrun.models_by_job(s, {}, cid)
        self.assertEqual(s.get_setting(suggest.BY), suggest.OFF)

    def test_nothing_picks_a_model_off_its_name(self):
        from taskuary import firstrun
        s, cid = self._card()
        listed = ['gemini-3.8-flash', 'gemini-4-hydrogen', 'gemini-4-neon', 'claude-opus-5-5', 'hipaa-ai']
        with mock.patch('taskuary.llm.list_models', return_value=listed): out = firstrun.models_by_job(s, {}, cid)
        self.assertEqual(out, {'fast': '', 'agent': ''}, "the card's own model for every job")
        conf = self._conf(s, cid)
        self.assertEqual([conf.get(k) for k in ('model', 'light_model', 'strong_model')], [None, None, None])
        for slot in ('triage_ai', 'concierge_ai', 'assistant_ai'): self.assertEqual(s.get_setting(slot), f'connector:{cid}')
        self.assertEqual([s.get_setting(k) or '' for k in ('assistant_model', 'concierge_model')], ['', ''])

    def test_setup_says_the_models_his_card_names(self):
        from taskuary import firstrun
        s, cid = self._card({'model': 'qm-core-4', 'light_model': 'qm-swift-3'})
        self.assertEqual(firstrun.models_by_job(s, {}, cid), {'fast': 'qm-swift-3', 'agent': 'qm-core-4'})
        t = MemoryStore(); t.set_setting('triage_ai', 'cli:claude', 'owner')
        tid = t.get_connector_by_type('hipaa_ai')['ConnectorId']
        t.save_connector({'ConnectorId': tid, 'Secret': 'hai-code-123', 'Active': 1}, 'owner')
        firstrun.models_by_job(t, {}, tid, only_blank=True)
        self.assertEqual(t.get_setting('triage_ai'), 'cli:claude', "the owner's own pick stays")
        self.assertEqual(t.get_setting('assistant_ai'), f'connector:{tid}')

    def test_switching_it_on_from_connections_fills_only_the_unpointed_jobs_and_no_model(self):
        from fastapi.testclient import TestClient
        from taskuary import server
        s = MemoryStore(); s.set_setting('triage_ai', 'cli:claude', 'owner')
        cid = s.get_connector_by_type('hipaa_ai')['ConnectorId']
        with mock.patch.object(server, 'store', s), mock.patch('taskuary.llm.list_models', return_value=self.LISTED):
            r = TestClient(server.app).post('/api/connectors', json={'ConnectorId': cid, 'Secret': 'hai-code-123', 'Active': 1}).json()
        # ...and the save says what THIS card found, in its own words - never GitHub's sentence with nothing in it (2026-11-11)
        self.assertEqual(r['discovery'], {'fast': '', 'agent': '', 'said': "connected · its gateway's own model - pick others under Settings"})
        self.assertEqual((s.get_setting('triage_ai'), s.get_setting('assistant_ai')), ('cli:claude', f'connector:{cid}'))
        self.assertNotIn('light_model', self._conf(s, cid))

    def test_switched_off_and_on_it_asks_its_gateway_nothing(self):
        """Walk 21: the card switched off and on held its save 97 s while its list was read and each model asked again."""
        from fastapi.testclient import TestClient
        from taskuary import server
        s, cid = self._card({'model': 'qm-core-4', 'light_model': 'qm-swift-3'})
        for slot in ('triage_ai', 'concierge_ai', 'assistant_ai'): s.set_setting(slot, f'connector:{cid}', 'owner')
        s.save_connector({'ConnectorId': cid, 'Active': 0}, 'owner')
        with mock.patch.object(server, 'store', s), mock.patch('taskuary.llm.list_models', side_effect=AssertionError('asked the gateway')), \
             mock.patch('taskuary.firstrun.answers', side_effect=AssertionError('asked a model')):
            r = TestClient(server.app).post('/api/connectors', json={'ConnectorId': cid, 'Active': 1}).json()
        self.assertEqual(r['discovery']['said'], 'connected · its models: qm-swift-3, qm-core-4')

    def test_switching_it_on_never_takes_a_job_a_brain_already_runs(self):
        """2026-11-09: switched on in Connections, the card took the general agent off the Claude Code the blank slot already ran on, and
        wrote it as the owner's pick. A ready CLI, or another AI card on, keeps every blank job blank; with neither, the card fills them,
        saved for the owner, never as their choice."""
        from taskuary import firstrun
        for ready, other in ((['claude'], False), ([], True)):
            s = MemoryStore()
            if other: s.save_connector({'ConnectorId': s.get_connector_by_type('azure_openai')['ConnectorId'], 'Secret': 'az-key-123456', 'Active': 1}, 'owner')
            cid = s.get_connector_by_type('hipaa_ai')['ConnectorId']
            s.save_connector({'ConnectorId': cid, 'Secret': 'hai-code-123', 'Active': 1}, 'owner')
            with mock.patch('taskuary.agents.ready_brains', return_value=ready): firstrun.models_by_job(s, {}, cid, only_blank=True)
            self.assertEqual([s.get_setting(k) or '' for k in ('triage_ai', 'concierge_ai', 'assistant_ai')], ['', '', ''], (ready, other))
        s = MemoryStore(); cid = s.get_connector_by_type('hipaa_ai')['ConnectorId']
        s.save_connector({'ConnectorId': cid, 'Secret': 'hai-code-123', 'Active': 1}, 'owner')
        with mock.patch('taskuary.agents.ready_brains', return_value=[]): firstrun.models_by_job(s, {}, cid, only_blank=True)
        self.assertEqual((s.get_setting('assistant_ai'), s.setting_writer('assistant_ai')), (f'connector:{cid}', 'migration'))

    def test_a_fallback_the_gateway_made_is_no_answer(self):
        "Another model answered under the one asked for (LiteLLM's fallback): that model does not answer itself."
        from taskuary import firstrun
        s, cid = self._card()
        def post(url, headers=None, json=None, timeout=None):
            r = mock.Mock(status_code=200, headers={'x-litellm-attempted-fallbacks': '1'})
            r.json.return_value = {'model': 'qm-core-4', 'choices': [{'message': {'content': 'ok'}}]}; return r
        with mock.patch.object(firstrun, 'answers', ANSWERS), mock.patch('taskuary.llm.requests.post', side_effect=post):
            self.assertFalse(firstrun.answers(s.get_connector(cid, with_secret=True), {'base_url': 'https://ai.northwind.example/v1'}, 'qm-deep-4'))


class GuessedModelsTests(unittest.TestCase):
    """An install from before (2026-12-02): the update before this one read each card's quick and strong model off their names and saved
    them - the gateway's older quick model sorted his mail beside the agent's. What it guessed is cleared once, so that work runs on the card's
    own model; what he saved stays."""
    def _card(self, fill, typed=None):
        s = MemoryStore(); cid = s.get_connector_by_type('hipaa_ai')['ConnectorId']
        s.save_connector({'ConnectorId': cid, 'Secret': 'hai-code-123', 'Active': 1, 'ConfigJson': json.dumps({'base_url': 'https://ai.northwind.example/v1'})}, 'owner')
        s.merge_connector_config(cid, fill); s.audit('connector', cid, 'fill_tiers', 'system', detail=fill)
        if typed:
            s.merge_connector_config(cid, typed); s.audit('connector', cid, 'edit', 'owner', detail={'ConnectorId': cid, 'config_keys': list(typed)})
        return s, cid

    def test_a_guessed_quick_and_strong_model_are_cleared_once_and_the_agents_model_stays(self):
        from taskuary import firstrun
        s, cid = self._card({'model': 'qm-core-4', 'light_model': 'qm-swift-3', 'strong_model': 'qm-deep-4'})
        self.assertEqual(firstrun.forget_guessed(s), [(cid, 'light_model', 'qm-swift-3'), (cid, 'strong_model', 'qm-deep-4')])
        conf = json.loads(s.get_connector(cid)['ConfigJson'])
        self.assertEqual((conf.get('model'), conf.get('light_model'), conf.get('strong_model')), ('qm-core-4', None, None))
        s.merge_connector_config(cid, {'light_model': 'qm-swift-3'})
        self.assertEqual(firstrun.forget_guessed(s), [], 'once')
        self.assertEqual(json.loads(s.get_connector(cid)['ConfigJson'])['light_model'], 'qm-swift-3', 'one he picks after it stays')

    def test_one_he_typed_stays_whatever_its_generation(self):
        from taskuary import firstrun
        for typed in ('qm-swift-3', 'qm-swift-4', 'qm-swift-5'):
            s, cid = self._card({'model': 'qm-core-4', 'light_model': 'qm-swift-3'}, {'light_model': typed})
            self.assertEqual(firstrun.forget_guessed(s), [], typed)
            self.assertEqual(json.loads(s.get_connector(cid)['ConfigJson'])['light_model'], typed)

    def test_the_jobs_model_a_migration_saved_for_the_card_is_cleared_and_his_own_stays(self):
        from taskuary import aidefaults, firstrun
        for writer, want in (('migration', ''), ('owner', 'qm-swift-3')):
            s, cid = self._card({'model': 'qm-core-4'})
            aidefaults.keep_model(s, 'concierge_model', 'qm-swift-3', writer, f'connector:{cid}')
            firstrun.forget_guessed(s)
            self.assertEqual(s.get_setting('concierge_model') or '', want, writer)


class OneRoadTests(unittest.TestCase):
    """Settings > Which AI does what is the one place a job's model is picked (the owner, 2026-12-02: "we have another place in settings for
    this. make sure they don't clash"): the card holds the connection, and no job silently takes another's model."""
    def _card(self, conf):
        s = MemoryStore(); cid = s.get_connector_by_type('hipaa_ai')['ConnectorId']
        s.save_connector({'ConnectorId': cid, 'Secret': 'hai-code-123', 'Active': 1,
                          'ConfigJson': json.dumps({'base_url': 'https://ai.northwind.example/v1', **conf})}, 'owner')
        for k in ('triage_ai', 'concierge_ai', 'assistant_ai'): s.set_setting(k, f'connector:{cid}', 'owner')
        return s, cid

    def test_sorting_mails_model_on_settings_is_the_cards_quick_box_and_leaves_the_agents_model_alone(self):
        from taskuary import aidefaults
        s, cid = self._card({'model': 'qm-core-4'})
        out = aidefaults.apply(s, {}, 'triage_ai', f'connector:{cid}', 'qm-swift-3')
        conf = json.loads(s.get_connector(cid)['ConfigJson'])
        self.assertEqual((conf['model'], conf['light_model']), ('qm-core-4', 'qm-swift-3'))
        self.assertEqual((out['model'], out['default_hint'], out['owner']), ('qm-swift-3', 'qm-core-4', 'this page'))
        aidefaults.apply(s, {}, 'triage_ai', None, '')
        self.assertNotIn('light_model', json.loads(s.get_connector(cid)['ConfigJson']), 'blank is the card model')
        self.assertEqual(aidefaults.resolve(s, {}, 'triage_ai')['default_hint'], 'qm-core-4')
        s2, c2 = self._card({})
        self.assertEqual(aidefaults.resolve(s2, {}, 'triage_ai')['default_hint'], 'HIPAA AI quick', "blank on a bare card is its quick default, in words")

    def test_the_assistant_never_rides_sorting_mails_quick_model(self):
        from taskuary import brainroute
        s, cid = self._card({'model': 'qm-core-4', 'light_model': 'qm-swift-3'})
        self.assertEqual(brainroute.choose(s, 'assistant').gear, 'main')
        self.assertEqual(brainroute.choose(s, 'assistant', want_pick=f'connector:{cid}', gear='light').gear, 'main')
        self.assertEqual(brainroute.choose(s, 'triage').gear, 'light')

    def test_a_quick_model_the_gateway_no_longer_lists_runs_on_the_cards_own_never_a_failed_call(self):
        s, cid = self._card({'model': 'qm-core-4', 'light_model': 'qm-gone-2'})
        seen = []
        def make(t, conf, key): seen.append(conf.get('model')); return lambda *a, **k: 'ok'
        for listed, want in ((['qm-core-4', 'qm-swift-3'], 'qm-core-4@low'), (['qm-core-4', 'qm-gone-2'], 'qm-gone-2@low'), ([], 'qm-gone-2@low')):
            llm._models_cache.clear(); seen.clear()
            with mock.patch('taskuary.llm.list_models', return_value=listed), mock.patch('taskuary.llm.make_llm', side_effect=make):
                llm.refresh_models(s, cid)             # ...the kept lists' clock read the gateway's list
                llm._build_llm(s, f'connector:{cid}', None, None, None, None, False, None, False, None, 'light', None, None, backups=[])
            self.assertEqual(seen, [want], listed)

    def test_settings_runs_line_says_the_model_sorting_mail_runs_on(self):
        "The Runs line said the agents' quick level (the card's model, low effort) while every mail was sorted on the quick box."
        from taskuary import brainroute
        s, cid = self._card({'model': 'qm-core-4', 'light_model': 'qm-swift-3'})
        for listed, want in ((['qm-core-4', 'qm-swift-3'], 'qm-swift-3'), (['qm-core-4'], 'qm-core-4')):
            llm._models_cache.clear()
            with mock.patch('taskuary.llm.list_models', return_value=listed):
                llm.refresh_models(s, cid)
                self.assertEqual(brainroute.runs(s, 'triage', {})['model'], want, listed)


class _Gateway:
    """A gateway on this computer that answers /v1/models and /v1/chat/completions - or turns every code away (`status`)."""
    def __init__(self, allow, status=200, served=('hipaa-ai',)):
        import http.server, threading
        me = self
        class H(http.server.BaseHTTPRequestHandler):
            def _send(self, body):
                code = me.status if self.path.startswith('/v1/') else 404
                self.send_response(code); self.send_header('Content-Type', 'application/json'); self.end_headers()
                self.wfile.write(json.dumps(body if code == 200 else {'error': 'no'}).encode())
            def do_GET(self): self._send({'data': [{'id': m} for m in served]})
            def do_POST(self):
                asked = json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)) or b'{}').get('model')
                if asked not in served:      # ...as the gateway answers a model the code's plan has not got
                    self.send_response(403); self.send_header('Content-Type', 'application/json'); self.end_headers()
                    return self.wfile.write(json.dumps({'error': {'message': f"The requested model '{asked}' is not available for this API key"}}).encode())
                self._send({'choices': [{'message': {'content': 'ok'}}]})
            def log_message(self, *a): pass
        self.status, self.srv = status, http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
        self.url = f'http://127.0.0.1:{allow(self.srv.server_address[1])}'
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
    def __enter__(self): return self
    def __exit__(self, *a): self.srv.shutdown(); self.srv.server_close()


def _closed_port():
    import socket
    s = socket.socket(); s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]; s.close()
    return port


class GatewayAddressTests(unittest.TestCase):
    """The card asks for the gateway address, since this build ships none: with only the code it could never connect, and said
    "That key didn't work ... copy all of it again" about an address nobody had been asked for (the owner, 2026-10-20)."""
    CODE = 'hai-code-1234567890'

    @pytest.fixture(autouse=True)
    def _loopback(self, allow_test_port): self.allow = allow_test_port

    def setUp(self):
        self.s = MemoryStore(); self.cid = self.s.get_connector_by_type('hipaa_ai')['ConnectorId']

    def choose(self, address):
        from taskuary import firstrun
        return firstrun.choose_key(self.s, 'hipaa_ai', self.CODE, cid=self.cid, config={'base_url': address})

    def saved(self): return json.loads(self.s.get_connector(self.cid).get('ConfigJson') or '{}').get('base_url')

    def test_the_build_ships_no_address(self):
        self.assertEqual(llm.HIPAA_AI_URL, '')

    def test_a_still_running_test_email_is_flagged_for_the_eval_runner(self):
        from taskuary import firstrun
        with mock.patch('taskuary.channels.test_connector', return_value={'ok': True}), \
             mock.patch.object(firstrun, 'models_by_job'), mock.patch.object(firstrun, 'PROVE_SECONDS', 0), \
             mock.patch.object(firstrun.threading, 'Thread') as thread:
            thread.return_value.is_alive.return_value = True
            out = self.choose('https://ai.northwind.example')
        assert not out['ok'] and out['proof_pending']

    def test_an_address_is_taken_as_pasted_and_saved_ending_v1(self):
        for raw in ('https://ai.northwind.example', 'https://ai.northwind.example/', 'https://ai.northwind.example/v1/',
                    'ai.northwind.example', ' https://ai.northwind.example/v1/models '):
            self.assertEqual(llm.gateway_url(raw), 'https://ai.northwind.example/v1', raw)
        self.assertEqual(llm.gateway_url('https://ai.northwind.example/llm'), 'https://ai.northwind.example/llm/v1')
        self.assertEqual(llm.gateway_url('http://localhost:4000'), 'http://localhost:4000/v1')
        self.assertEqual(llm.gateway_url(''), '')

    def test_plain_http_is_refused_anywhere_but_this_computer(self):
        for raw in ('http://ai.northwind.example', 'ftp://ai.northwind.example'):
            with self.assertRaises(ValueError) as e: llm.gateway_url(raw)
            self.assertEqual(str(e.exception), llm.GATEWAY_NOT_HTTPS)
        self.assertEqual(self.choose('http://ai.northwind.example')['why'], llm.GATEWAY_NOT_HTTPS)

    def test_no_address_says_add_it_not_that_the_key_failed(self):
        out = self.choose('')
        self.assertEqual((out['ok'], out['why']), (False, llm.GATEWAY_MISSING))
        self.assertNotIn("key didn't work", out['why'])
        self.assertEqual(llm.gateway_problem({}, self.CODE), llm.GATEWAY_MISSING)

    def test_an_address_that_does_not_answer_says_so(self):
        out = self.choose(f'http://127.0.0.1:{self.allow(_closed_port())}')
        self.assertEqual((out['ok'], out['why']), (False, llm.GATEWAY_SILENT))
        self.assertTrue(self.saved().endswith('/v1'), 'the address stays on the card for the next try')

    def test_a_failing_test_on_the_connections_card_names_no_button_it_lacks(self):
        # the card's Test said "...then press Connect." - a button only Setup's AI step has; the card under Connections has Test
        self.s.save_connector({'ConnectorId': self.cid, 'Secret': self.CODE,
                               'ConfigJson': json.dumps({'base_url': f'http://127.0.0.1:{self.allow(_closed_port())}'})}, 'owner')
        with self.assertRaises(RuntimeError) as e: llm.test_ai(self.s, self.cid)
        self.assertIn("Couldn't reach", str(e.exception))
        for line in (llm.GATEWAY_MISSING, llm.GATEWAY_SILENT, llm.GATEWAY_CODE, str(e.exception)):
            self.assertNotIn('press Connect', line)

    def test_a_page_that_is_no_gateway_is_the_wrong_address(self):
        with _Gateway(self.allow) as g: self.assertEqual(llm.gateway_problem({'base_url': f'{g.url}/elsewhere'}, self.CODE), llm.GATEWAY_NOT_GATEWAY)

    def test_only_a_gateway_that_turned_the_code_away_blames_the_code(self):
        for status in (401, 403):
            with _Gateway(self.allow, status) as g: out = self.choose(g.url)
            self.assertEqual((out['ok'], out['why']), (False, llm.GATEWAY_CODE))
            self.assertNotRegex(out['why'], r'\d{3}')
        with _Gateway(self.allow, 500) as g: self.assertEqual(llm.gateway_problem({'base_url': g.url}, self.CODE), llm.GATEWAY_FAULT)

    def test_a_code_without_the_quick_alias_connects_on_a_model_its_gateway_serves_it(self):
        "A client's code had no `hipaa-ai` on its plan: setup was refused with 403. Every blank pick now runs a model the code may use."
        from taskuary import brainroute
        from taskuary import firstrun
        with _Gateway(self.allow, served=('org-one', 'org-two')) as g, mock.patch.object(firstrun, '_prove', return_value=''):
            out = self.choose(g.url)
            self.assertTrue(out['ok'], out.get('why'))
            cfg = json.loads(self.s.get_connector(self.cid)['ConfigJson'])
            self.assertEqual(llm.served(cfg), ['org-one', 'org-two'])
            self.assertEqual(llm.named(cfg, 'hipaa_ai'), 'org-one')
            self.assertEqual(brainroute._default(self.s, f'connector:{self.cid}', 'hard'), 'org-one')
        self.assertEqual(llm.level_default('hipaa_ai', 'hard', ['hipaa-ai', 'hipaa-ai-hard']), 'hipaa-ai-hard')   # ...a code with the aliases keeps them
        self.assertEqual(llm.level_default('hipaa_ai', 'hard'), 'hipaa-ai-hard')

    def test_a_code_the_gateway_lets_use_no_model_or_not_the_one_asked_says_so_and_who_can_change_it(self):
        from taskuary import firstrun
        "The client's code on a team with no models: setup said only `error 403`. Now it says the code works and what to change on the gateway."
        with _Gateway(self.allow, served=()) as g: self.assertEqual(llm.gateway_problem({'base_url': g.url}, self.CODE), llm.GATEWAY_NO_MODELS)
        real = lambda c, conf, m: firstrun.asked(c, conf, m)[0]      # ...the gateway's own answer, not this file's stand-in
        with _Gateway(self.allow, served=('org-quick',)) as g, mock.patch.object(firstrun, 'answers', side_effect=real):
            self.s.save_connector({'ConnectorId': self.cid, 'Secret': self.CODE, 'ConfigJson': json.dumps({'base_url': g.url, 'model': 'org-deep'})}, 'owner')
            with self.assertRaises(RuntimeError) as e: llm.test_ai(self.s, self.cid)
        self.assertEqual(str(e.exception), llm.GATEWAY_MODEL_REFUSED.format(model='org-deep'))

    def test_the_saved_address_is_what_test_and_the_model_list_use(self):
        with _Gateway(self.allow) as g:
            self.s.save_connector({'ConnectorId': self.cid, 'Secret': self.CODE, 'ConfigJson': json.dumps({'base_url': g.url})}, 'owner')
            self.assertEqual(llm.test_ai(self.s, self.cid), 'The AI answered - it is ready to use.')
            self.assertEqual(llm.list_models('hipaa_ai', {'base_url': g.url}, self.CODE), ['hipaa-ai'])

    def test_the_connections_card_saves_it_normalised_and_says_when_it_is_built_in(self):
        from fastapi.testclient import TestClient
        from taskuary import server
        with mock.patch.object(server, 'store', self.s):
            c = TestClient(server.app)
            r = c.post('/api/connectors', json={'ConnectorId': self.cid, 'ConfigJson': json.dumps({'base_url': 'ai.northwind.example/'})})
            self.assertEqual(r.status_code, 200)
            self.assertEqual(self.saved(), 'https://ai.northwind.example/v1')
            r = c.post('/api/connectors', json={'ConnectorId': self.cid, 'ConfigJson': json.dumps({'base_url': 'http://ai.northwind.example'})})
            self.assertEqual((r.status_code, r.json()['detail']), (422, llm.GATEWAY_NOT_HTTPS))
            row = next(x for x in c.get('/api/connectors').json()['data'] if x['Type'] == 'hipaa_ai')
            self.assertIs(row['GatewayBuiltIn'], False)

    def test_the_server_says_which_cards_are_an_ai_so_agent_permissions_leaves_them_out(self):
        """Seen on an install that runs on this gateway (2026-11-15): Settings > Agent permissions listed it as "HIPAA AI - off for agents -
        Let agents use it", which reads as if agents may not use the AI. An AI card is what agents think with, never a system they act in
        (the brain is picked whatever its Roles say): the server marks it, from the one list (llm.AI_TYPES), and the page leaves it out."""
        from fastapi.testclient import TestClient
        from taskuary import server
        with mock.patch.object(server, 'store', self.s):
            rows = {x['Type']: x for x in TestClient(server.app).get('/api/connectors').json()['data']}
        self.assertIs(rows['hipaa_ai']['IsAI'], True); self.assertIs(rows['anthropic']['IsAI'], True); self.assertIs(rows['github']['IsAI'], False)


class _Site:
    """Anything at an address that answers every GET the same way: status, content type, body and any extra headers."""
    def __init__(self, allow, status, ctype, body, headers=()):
        import http.server, threading
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(status); self.send_header('Content-Type', ctype)
                for k, v in headers: self.send_header(k, v)
                self.end_headers(); self.wfile.write(body.encode())
            def log_message(self, *a): pass
        self.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
        self.url = f'http://127.0.0.1:{allow(self.srv.server_address[1])}'
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
    def __enter__(self): return self
    def __exit__(self, *a): self.srv.shutdown(); self.srv.server_close()


class WrongAddressTests(unittest.TestCase):
    """An admin site pasted as the gateway address answered with its own page or a sign-in redirect, and the card said the access
    code didn't work - the code was fine, the address was not. Only the gateway itself, in its own JSON, can turn a code away."""
    CODE = 'hai-code-1234567890'
    HTML = '<!doctype html><html><body>Sign in</body></html>'

    @pytest.fixture(autouse=True)
    def _loopback(self, allow_test_port): self.allow = allow_test_port

    def problem(self, *site):
        with _Site(self.allow, *site) as s: return llm.gateway_problem({'base_url': s.url}, self.CODE)

    def test_a_web_page_is_the_wrong_address(self):
        self.assertEqual(self.problem(200, 'text/html', self.HTML), llm.GATEWAY_NOT_GATEWAY)

    def test_a_sign_in_redirect_is_the_wrong_address(self):
        self.assertEqual(self.problem(302, 'text/html', '', [('Location', 'https://admin.example/login?next=/v1/models')]), llm.GATEWAY_NOT_GATEWAY)

    def test_a_sign_in_wall_that_is_not_the_gateway_does_not_blame_the_code(self):
        for status in (401, 403): self.assertEqual(self.problem(status, 'text/html', self.HTML), llm.GATEWAY_NOT_GATEWAY)

    def test_the_gateways_own_error_is_said_as_it_is_never_as_a_web_page(self):
        """Walk 36: the key's budget was spent and the gateway answered 422 budget_exceeded in its own JSON; a new owner was told "That address
        answered with a web page". Its error is read from its status and its type: the budget is said as the budget, any other as itself."""
        spent = json.dumps({'error': {'type': 'budget_exceeded', 'message': 'Budget has been exceeded! Team=t-1 Current cost: 80.01', 'code': '400'}})
        self.assertEqual(self.problem(422, 'application/json', spent), llm.BUDGET_LINE.format(name='HIPAA AI') + '.')
        self.assertEqual(self.problem(400, 'application/json', spent), llm.BUDGET_LINE.format(name='HIPAA AI') + '.')
        other = self.problem(400, 'application/json', json.dumps({'error': {'type': 'invalid_request_error', 'message': 'model list is off for this key'}}))
        self.assertNotEqual(other, llm.GATEWAY_NOT_GATEWAY); self.assertIn('model list is off for this key', other); self.assertIn('400', other)
        self.assertIn('try again in a minute', self.problem(429, 'application/json', json.dumps({'error': {'type': 'rate_limit', 'message': 'slow down'}})))

    def test_json_that_is_not_a_model_list_is_the_wrong_address(self):
        self.assertEqual(self.problem(200, 'application/json', '{"ok": true}'), llm.GATEWAY_NOT_GATEWAY)
        self.assertEqual(self.problem(404, 'application/json', '{"detail": "Not Found"}'), llm.GATEWAY_NOT_GATEWAY)

    def test_the_gateway_turning_the_code_away_blames_the_code(self):
        for status in (401, 403):
            self.assertEqual(self.problem(status, 'application/json', '{"error": {"message": "Authentication Error"}}'), llm.GATEWAY_CODE)

    def test_a_model_list_is_a_working_gateway(self):
        self.assertEqual(self.problem(200, 'application/json', '{"data": [{"id": "hipaa-ai"}]}'), '')

    def test_nothing_listening_says_it_could_not_reach_the_address(self):
        self.assertEqual(llm.gateway_problem({'base_url': f'http://127.0.0.1:{self.allow(_closed_port())}'}, self.CODE), llm.GATEWAY_SILENT)


    def test_the_card_says_it_through_connect(self):
        from taskuary import firstrun
        s = MemoryStore(); cid = s.get_connector_by_type('hipaa_ai')['ConnectorId']
        with _Site(self.allow, 302, 'text/html', '', [('Location', 'https://admin.example/login')]) as site:
            out = firstrun.choose_key(s, 'hipaa_ai', self.CODE, cid=cid, config={'base_url': site.url})
        self.assertEqual((out['ok'], out['why']), (False, llm.GATEWAY_NOT_GATEWAY))


# the effort setting, as the OpenAI and Azure cards take it (2026-11-06)
def _posted(body, status=200):
    r = mock.Mock(); r.status_code, r.text = status, json.dumps(body); r.json.return_value = body; return r


def test_hipaa_ai_takes_effort_and_drops_it_quietly_when_its_gateway_refuses():
    sent = []
    def post(url, headers=None, json=None, timeout=None):
        sent.append(dict(json))
        if 'reasoning_effort' in json: return _posted({'error': {'message': 'reasoning_effort is not supported for this model'}}, 422)
        return _posted({'choices': [{'message': {'content': 'ok'}}]})
    llm._NO_EFFORT.clear()
    fn = llm.make_llm('hipaa_ai', {'base_url': 'https://ai.northwind.example/v1', 'model': 'hipaa-ai@high'}, 'hai-code-123')
    with mock.patch('taskuary.llm.requests.post', side_effect=post): assert fn('s', 'u') == 'ok'
    assert sent[0]['reasoning_effort'] == 'high' and 'reasoning_effort' not in sent[1] and sent[0]['model'] == 'hipaa-ai'
    s = MemoryStore(); cid = s.get_connector_by_type('hipaa_ai')['ConnectorId']
    s.save_connector({'ConnectorId': cid, 'Secret': 'hai-code-123', 'Active': 1, 'ConfigJson': json.dumps({'model': 'hipaa-ai'})}, 'owner')
    assert brainroute.lift(s, f'connector:{cid}', 'light', cfg={}) == 'hipaa-ai@low' and brainroute.strong_of(s, f'connector:{cid}') == 'hipaa-ai-hard'


def _jpeg(channels: int, adobe: bool) -> bytes:
    "A JPEG's header as a decoder walks it: Adobe's APP14 when asked, a frame of `channels`, a scan."
    seg = lambda m, body: bytes([0xFF, m]) + (len(body) + 2).to_bytes(2, 'big') + body
    sof = seg(0xC0, b'\x08\x00\x10\x00\x10' + bytes([channels]) + b''.join(bytes([i + 1, 0x11, 0]) for i in range(channels)))
    return b'\xff\xd8' + (seg(0xEE, b'Adobe\x00\x64\x00\x00\x00\x00\x00') if adobe else b'') + sof + seg(0xDA, b'\x01\x01\x00\x00\x3f\x00') + b'\x12\x34\xff\xd9'


def test_a_grayscale_jpeg_goes_without_the_adobe_marker_google_refuses():
    """2026-11-09: a signature logo - a one-channel JPEG saved from Photoshop - on every mail of a thread made Vertex answer "The provided
    file is malformed or corrupted and could not be decoded" (400), so a HIPAA AI agent could never start on it. APP14 means nothing on one
    channel and is dropped; a colour JPEG, which needs it, and any other picture go as they came."""
    import base64
    b64 = lambda b: base64.b64encode(b).decode()
    got = base64.b64decode(llm.vision_safe('image/jpeg', b64(_jpeg(1, True))))
    assert got == _jpeg(1, False) and b'Adobe' not in got
    for ct, b in (('image/jpeg', _jpeg(3, True)), ('image/jpeg', _jpeg(1, False)), ('image/png', _jpeg(1, True)), ('image/jpeg', b'not a jpeg')):
        assert llm.vision_safe(ct, b64(b)) == b64(b)
    assert llm.vision_safe('image/jpeg', '%%%') == '%%%'


def _refusing_pictures(sent):
    "A gateway that cannot decode any picture it is sent - and answers the same question without one."
    def post(url, headers=None, json=None, timeout=None):
        sent.append(json); r = mock.Mock()
        if any(isinstance(m['content'], list) for m in json['messages']):
            r.status_code, r.text = 400, ('{"error":{"message":"litellm.BadRequestError: Vertex_aiException - The provided file is malformed '
                                          'or corrupted and could not be decoded."}}')
        else: r.status_code, r.text = 200, ''; r.json.return_value = {'choices': [{'message': {'content': 'done'}}]}
        return r
    return post


def test_a_picture_the_model_cannot_open_costs_the_picture_never_the_turn():
    "Any picture the gateway still cannot decode is asked about again without it, saying so - the agent's turn goes on."
    sent, fn = [], llm.make_llm('hipaa_ai', {'base_url': 'https://gateway.example/v1'}, 'hai-code-123')
    with mock.patch('taskuary.llm.requests.post', side_effect=_refusing_pictures(sent)):
        assert fn('s', 'what is in it?', images=[('image/jpeg', 'AAAA')]) == 'done'
    assert sent[-1]['messages'][-1]['content'].startswith('what is in it?\n\n(1 attached image(s) could not be opened')


def test_a_refused_turn_is_said_in_words_with_no_address_and_no_json():
    """The agent's line was "hipaa_ai error 400 at https://<gateway>/v1/chat/completions: {"error":{"message":"litellm.BadRequestError: ..."
    (2026-11-09). It names the AI and its reason; the address and the JSON stay in the log."""
    from taskuary import failures, general
    e = RuntimeError('hipaa_ai error 400 at https://gateway.example/v1/chat/completions: {"error":{"message":"litellm.BadRequestError: '
                     'Vertex_aiException BadRequestError - {\\n  \\"error\\": {\\n    \\"code\\": 400,\\n    \\"message\\": \\"The provided file is '
                     'malformed or corrupted and could not be decoded.\\",\\n')
    assert general.refused_line(e, 'HIPAA AI (API)') == ('HIPAA AI refused the request - it said: The provided file is malformed or corrupted '
                                                         'and could not be decoded. Type to try again, or pick another AI in Settings.')
    said = failures.classify(e)['sentence']
    assert said.startswith('HIPAA AI refused the request') and 'gateway.example' not in said and '{' not in said
    assert general.refused_line(RuntimeError('openai error 400 at https://api.example.com/v1/chat/completions: nope')) == \
        'openai refused the request. Type to try again, or pick another AI in Settings.'
    assert general.refused_line(RuntimeError('something else broke')) == ''


def test_a_blank_job_never_falls_to_hipaa_ai_only_a_job_set_to_it_runs_there():
    # the owner, 2026-11-09: "it should not be used unless set in settings" - no CLI ready and nothing picked is no brain, not the gateway
    from taskuary import agents
    s = MemoryStore(); cid = s.get_connector_by_type('hipaa_ai')['ConnectorId']
    s.save_connector({'ConnectorId': cid, 'Secret': 'hai-code-123', 'Active': 1,
                      'ConfigJson': json.dumps({'base_url': 'https://ai.northwind.example/v1'})}, 'owner')
    assert agents.ready_connector(s) is None and llm.brain_status(s, '')['ready'] is False
    s.set_setting('assistant_ai', f'connector:{cid}', 'owner')
    assert llm.brain_status(s, f'connector:{cid}')['ready'] is True


def test_a_session_saved_on_hipaa_ai_follows_the_setting_once_it_is_put_back():
    # the owner, 2026-11-09: tasks started while HIPAA AI was wrongly the general agent's brain stayed on it after the reset
    from taskuary import general
    s = MemoryStore(); cid = s.get_connector_by_type('hipaa_ai')['ConnectorId']; pick = f'connector:{cid}'
    s.save_connector({'ConnectorId': cid, 'Secret': 'hai-code-123', 'Active': 1}, 'owner')
    tid = s.create_task({'Title': 'Ask the bank for an allowlist', 'Kind': 'general', 'Status': 'open'}, 'owner')
    s.save_session(tid, pick, '', 'n1', 'k1')
    s.set_setting('assistant_ai', pick, 'owner')
    assert general._unset_gateway(s, pick) is False                 # set: a saved session on it is kept
    s.set_setting('assistant_ai', '', 'owner')
    assert general._unset_gateway(s, pick) is True and general.default_pick(s, s.get_task(tid)) != pick


def test_hipaa_ai_set_for_a_level_in_ai_routing_keeps_the_conversation_saved_on_it():
    """THE REAL-DATA WALK (2026-12-08): HIPAA AI was his AI for hard work in AI routing, and named in no job setting - so it read as set by
    nobody, and a task's conversation saved on it opened on another CLI at its next turn. A level's AI or backup names it as surely as a job does."""
    from taskuary import brainroute, general
    s = MemoryStore(); cid = s.get_connector_by_type('hipaa_ai')['ConnectorId']; pick = f'connector:{cid}'
    s.save_connector({'ConnectorId': cid, 'Secret': 'hai-code-123', 'Active': 1}, 'owner')
    tid = s.create_task({'Title': 'Confirm the firewall rules with Ray', 'Kind': 'general', 'Status': 'open'}, 'owner')
    s.save_session(tid, pick, 'gemini-4-neon', 'n1', 'k1')
    s.set_setting(brainroute.LEVEL_KEY, json.dumps({'hard': {'pick': pick, 'model': 'gemini-4-neon'}}), 'owner')
    assert general._unset_gateway(s, pick) is False and general.opening(s, s.get_task(tid))[0] == pick, 'his hard-work AI: resumed'
    s.set_setting(brainroute.LEVEL_KEY, json.dumps({'normal': {'pick': '', 'model': '', 'backups': [pick]}}), 'owner')
    assert general._unset_gateway(s, pick) is False, 'a backup names it too'
    s.set_setting(brainroute.LEVEL_KEY, '{}', 'owner')
    assert general._unset_gateway(s, pick) is True, 'named nowhere: set aside, as before'


def test_a_turned_down_key_is_said_in_plain_words_never_the_raw_http_answer():
    "Walk 5, 2026-11-22: a connection's Test printed \"openrouter error 401 at https://... {\\\"error\\\": ...}\" - its status went unread."
    from types import SimpleNamespace
    from taskuary import llm, say
    e = llm.refused('openrouter', SimpleNamespace(status_code=401, text='{"error":{"message":"User not found."}}', headers={}),
                    'https://openrouter.example/api/v1/chat/completions', 'm')
    said = say.plain_failure(e)
    assert said.startswith('The service turned the key or password down') and 'http' not in said and '{' not in said
