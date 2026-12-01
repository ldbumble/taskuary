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
    """Turning the card on fills each job's model from the gateway's own list (the owner, 2026-10-16: "pull the models available,
    then use lowest quickest for triage/assistant/advisor, and then ... sonnet default for agent work")."""
    MODELS = ['hipaa-ai', 'claude-opus-5-5', 'gemini-2.5-pro', 'claude-sonnet-5-5', 'gemini-3.8-flash']
    # what the gateway listed on 2026-11-15: Claude listed but over its quota, a new Gemini generation, a stranger's flash
    GATEWAY = ['gemini-3.8-flash', 'claude-sonnet-5-5', 'claude-opus-5-5', 'gemini-2.5-pro', 'gemini-4-hydrogen', 'deepseek-v4.1-flash', 'hipaa-ai']

    def test_the_fastest_model_for_triage_and_the_assistant_and_sonnet_for_the_agent(self):
        from taskuary import firstrun
        tiers = lambda ms: (lambda t: (t['light_model'] or t['model'], t['model']))(firstrun.tier_models(ms, 'hipaa-ai'))
        self.assertEqual(tiers(self.MODELS), ('gemini-3.8-flash', 'claude-sonnet-5-5'))
        self.assertEqual(tiers(['x-pro', 'x-flash']), ('x-flash', 'x-pro'))
        self.assertEqual(tiers([]), ('', ''))

    def test_gemini_4_neon_is_the_step_up_for_hard_jobs_and_hydrogen_stays_the_everyday_agent(self):
        """The owner, 2026-11-19: "add neon for hard jobs, keep hydrogen for quick and easy" - Neon, listed beside Hydrogen, fills the strong box
        that hard work steps up to; Hydrogen stays the agent and Flash the quick work."""
        from taskuary import firstrun
        s = MemoryStore(); cid = s.get_connector_by_type('hipaa_ai')['ConnectorId']
        s.save_connector({'ConnectorId': cid, 'Secret': 'hai-code-123', 'Active': 1, 'ConfigJson': json.dumps({'base_url': 'https://ai.northwind.example/v1'})}, 'owner')
        with mock.patch('taskuary.llm.list_models', return_value=self.GATEWAY + ['gemini-4-neon']),              mock.patch('taskuary.firstrun.answers', side_effect=lambda c, conf, m: 'claude' not in m):
            firstrun.fill_tiers(s, cid)
        conf = json.loads(s.get_connector(cid)['ConfigJson'])
        self.assertEqual((conf['model'], conf['light_model'], conf.get('strong_model')), ('gemini-4-hydrogen', 'gemini-3.8-flash', 'gemini-4-neon'))

    def test_where_claude_does_not_answer_the_agents_get_the_newest_generation_and_flash_keeps_the_quick_work(self):
        """The owner, 2026-11-15: where Claude does not answer, agents on a HIPAA AI card run the newest Gemini generation - not 2.5 Pro, "way
        overpriced for its intelligence" - and Gemini Flash stays for triage and the Assistant, never another vendor's flash. The gateway lists
        Claude whether or not its quota lets it answer (LiteLLM then answers with Gemini under Claude's name): each agent tier is asked once."""
        from taskuary import firstrun
        s = MemoryStore(); cid = s.get_connector_by_type('hipaa_ai')['ConnectorId']
        s.save_connector({'ConnectorId': cid, 'Secret': 'hai-code-123', 'Active': 1, 'ConfigJson': json.dumps({'base_url': 'https://ai.northwind.example/v1'})}, 'owner')
        asked = []
        def answers(c, conf, m): asked.append(m); return 'claude' not in m
        with mock.patch('taskuary.llm.list_models', return_value=self.GATEWAY), mock.patch('taskuary.firstrun.answers', side_effect=answers):
            firstrun.fill_tiers(s, cid); out = firstrun.models_by_job(s, {}, cid)      # as setup does: its boxes, then its jobs
        self.assertEqual(out, {'fast': 'gemini-3.8-flash', 'agent': 'gemini-4-hydrogen'})
        self.assertEqual(s.get_setting('assistant_model'), 'gemini-4-hydrogen'); self.assertEqual(s.get_setting('concierge_model'), 'gemini-3.8-flash')
        conf = json.loads(s.get_connector(cid)['ConfigJson'])
        self.assertEqual((conf['model'], conf['light_model'], conf.get('strong_model')), ('gemini-4-hydrogen', 'gemini-3.8-flash', None), 'no step "up" to 2.5 Pro')
        self.assertEqual(len(asked), len(set(asked)) * 2, 'each model asked once a pass, never again within it')
        # ...and a fallback the gateway made is not an answer: another model answered under the one asked for
        def post(url, headers=None, json=None, timeout=None):
            r = mock.Mock(status_code=200, headers={'x-litellm-attempted-fallbacks': '1'})
            r.json.return_value = {'model': 'gemini-2.5-pro', 'choices': [{'message': {'content': 'ok'}}]}; return r
        with mock.patch.object(firstrun, 'answers', ANSWERS), mock.patch('taskuary.llm.requests.post', side_effect=post):
            self.assertFalse(firstrun.answers(s.get_connector(cid, with_secret=True), {'base_url': 'https://ai.northwind.example/v1'}, 'claude-sonnet-5-5'))

    def test_an_install_from_before_moves_its_untouched_agent_model_once_and_never_the_owners(self):
        from taskuary import firstrun
        for box, writer, moved in (('', None, True), ('hipaa-ai', None, True), ('gemini-3.8-flash', None, False)):
            s = MemoryStore(); cid = s.get_connector_by_type('hipaa_ai')['ConnectorId']
            s.save_connector({'ConnectorId': cid, 'Secret': 'hai-code-123', 'Active': 1,
                              'ConfigJson': json.dumps({'base_url': 'https://ai.northwind.example/v1', 'model': box})}, 'owner')
            s.set_setting('assistant_ai', f'connector:{cid}', 'migration')
            with mock.patch('taskuary.llm.list_models', return_value=['hipaa-ai', 'gemini-2.5-pro', 'gemini-4-hydrogen', 'gemini-3.8-flash']):
                firstrun.move_agent_tier(s, {})
                self.assertEqual(json.loads(s.get_connector(cid)['ConfigJson'])['model'], 'gemini-4-hydrogen' if moved else box, box)
                s.merge_connector_config(cid, {'model': 'hipaa-ai'})
                self.assertEqual(firstrun.move_agent_tier(s, {}), [], 'once')
        # ...and the agents' own model: a quick one Taskuary saved moves, the one the owner picked by hand stays
        for writer, want in (('migration', 'gemini-4-hydrogen'), ('owner', 'gemini-3.8-flash')):
            s = MemoryStore(); cid = s.get_connector_by_type('hipaa_ai')['ConnectorId']
            s.save_connector({'ConnectorId': cid, 'Secret': 'hai-code-123', 'Active': 1,
                              'ConfigJson': json.dumps({'base_url': 'https://ai.northwind.example/v1', 'model': 'gemini-4-hydrogen'})}, 'owner')
            s.set_setting('assistant_ai', f'connector:{cid}', writer); s.set_setting('assistant_model', 'gemini-3.8-flash', writer)
            with mock.patch('taskuary.llm.list_models', return_value=['gemini-4-hydrogen', 'gemini-3.8-flash']): firstrun.move_agent_tier(s, {})
            self.assertEqual(s.get_setting('assistant_model'), want, writer)

    def test_the_2_5_pro_taskuary_chose_moves_to_the_new_generation_and_the_owners_own_2_5_pro_stays(self):
        """The rule before (b781bce82) set agents to Gemini 2.5 Pro and its move ran once on that rule. A new rule moves again: a tier Taskuary
        wrote - its fill, its move, the agents' model it saved - goes to the newest generation; a 2.5 Pro the owner typed in stays."""
        from taskuary import firstrun
        listed = ['hipaa-ai', 'gemini-2.5-pro', 'gemini-4-hydrogen', 'gemini-3.8-flash']
        for by_owner in (False, True):
            s = MemoryStore(); cid = s.get_connector_by_type('hipaa_ai')['ConnectorId']
            s.save_connector({'ConnectorId': cid, 'Secret': 'hai-code-123', 'Active': 1, 'ConfigJson': json.dumps({'base_url': 'https://ai.northwind.example/v1'})}, 'owner')
            # as the rule before left it: its fill, its once-done mark, the agents on 2.5 Pro
            fill = {'model': 'gemini-2.5-pro', 'strong_model': 'gemini-2.5-pro', 'light_model': 'gemini-3.8-flash'}
            s.merge_connector_config(cid, fill); s.audit('connector', cid, 'fill_tiers', 'system', detail=fill)
            s.set_setting('agent_tier_moved', '1', 'migration')
            s.set_setting('assistant_ai', f'connector:{cid}', 'migration'); s.set_setting('assistant_model', 'gemini-2.5-pro', 'owner' if by_owner else 'migration')
            if by_owner: s.audit('connector', cid, 'edit', 'owner', detail={'ConnectorId': cid, 'config_keys': ['model']})
            with mock.patch('taskuary.llm.list_models', return_value=listed): firstrun.move_agent_tier(s, {})
            conf = json.loads(s.get_connector(cid)['ConfigJson'])
            want = 'gemini-2.5-pro' if by_owner else 'gemini-4-hydrogen'
            self.assertEqual((conf['model'], s.get_setting('assistant_model'), conf['light_model']), (want, want, 'gemini-3.8-flash'), by_owner)
            self.assertIsNone(conf.get('strong_model'), "Taskuary's 2.5 Pro is no step up from Gemini 4")
            with mock.patch('taskuary.llm.list_models', return_value=listed + ['gemini-4-carbon']):
                self.assertEqual(firstrun.move_agent_tier(s, {}), [], 'once per rule')

    def test_turning_it_on_sets_each_job_and_only_blank_ones_when_asked(self):
        from taskuary import firstrun, aidefaults
        s = MemoryStore()
        cid = s.get_connector_by_type('hipaa_ai')['ConnectorId']
        s.save_connector({'ConnectorId': cid, 'Secret': 'hai-code-123', 'Active': 1,
                          'ConfigJson': json.dumps({'base_url': 'https://ai.northwind.example/v1'})}, 'owner')
        with mock.patch('taskuary.llm.list_models', return_value=self.MODELS), mock.patch('taskuary.config.load', return_value={}):
            out = firstrun.models_by_job(s, {}, cid)
        self.assertEqual(out, {'fast': 'gemini-3.8-flash', 'agent': 'claude-sonnet-5-5'})
        for slot in ('triage_ai', 'concierge_ai', 'assistant_ai'): self.assertEqual(s.get_setting(slot), f'connector:{cid}')
        self.assertEqual(s.get_setting('assistant_model'), 'claude-sonnet-5-5')
        self.assertEqual(s.get_setting('concierge_model'), 'gemini-3.8-flash')
        t = MemoryStore(); t.set_setting('triage_ai', 'cli:claude', 'owner')
        tid = t.get_connector_by_type('hipaa_ai')['ConnectorId']
        t.save_connector({'ConnectorId': tid, 'Secret': 'hai-code-123', 'Active': 1}, 'owner')
        with mock.patch('taskuary.llm.list_models', return_value=self.MODELS):
            firstrun.models_by_job(t, {}, tid, only_blank=True)
        self.assertEqual(t.get_setting('triage_ai'), 'cli:claude', "the owner's own pick stays")
        self.assertEqual(t.get_setting('assistant_ai'), f'connector:{tid}')

    def test_switching_it_on_from_connections_fills_only_the_unpointed_jobs(self):
        from fastapi.testclient import TestClient
        from taskuary import server
        s = MemoryStore(); s.set_setting('triage_ai', 'cli:claude', 'owner')
        cid = s.get_connector_by_type('hipaa_ai')['ConnectorId']
        with mock.patch.object(server, 'store', s), mock.patch('taskuary.llm.list_models', return_value=self.MODELS):
            r = TestClient(server.app).post('/api/connectors', json={'ConnectorId': cid, 'Secret': 'hai-code-123', 'Active': 1}).json()
        # ...and the save says what THIS card found, in its own words - never GitHub's sentence with nothing in it (the owner's screen,
        # 2026-11-11: "authenticated as undefined · undefined repos discovered · undefined sources added")
        self.assertEqual(r['discovery'], {'fast': 'gemini-3.8-flash', 'agent': 'claude-sonnet-5-5',
                                          'said': 'connected · its models: gemini-3.8-flash, claude-sonnet-5-5'})
        self.assertEqual((s.get_setting('triage_ai'), s.get_setting('assistant_ai')), ('cli:claude', f'connector:{cid}'))

    def test_switching_it_on_never_takes_a_job_a_brain_already_runs(self):
        """2026-11-09: switched on in Connections, the card took the general agent off the Claude Code the blank slot already ran on, and
        wrote it as the owner's pick - a general ask then started on a gateway nobody chose. A ready CLI, or another AI card on, keeps
        every blank job blank; with neither, the card fills them, saved for the owner, never as their choice."""
        from taskuary import firstrun
        for ready, other in ((['claude'], False), ([], True)):
            s = MemoryStore()
            if other: s.save_connector({'ConnectorId': s.get_connector_by_type('azure_openai')['ConnectorId'], 'Secret': 'az-key-123456', 'Active': 1}, 'owner')
            cid = s.get_connector_by_type('hipaa_ai')['ConnectorId']
            s.save_connector({'ConnectorId': cid, 'Secret': 'hai-code-123', 'Active': 1}, 'owner')
            with mock.patch('taskuary.llm.list_models', return_value=self.MODELS), mock.patch('taskuary.agents.ready_brains', return_value=ready):
                firstrun.models_by_job(s, {}, cid, only_blank=True)
            self.assertEqual([s.get_setting(k) or '' for k in ('triage_ai', 'concierge_ai', 'assistant_ai')], ['', '', ''], (ready, other))
        s = MemoryStore(); cid = s.get_connector_by_type('hipaa_ai')['ConnectorId']
        s.save_connector({'ConnectorId': cid, 'Secret': 'hai-code-123', 'Active': 1}, 'owner')
        with mock.patch('taskuary.llm.list_models', return_value=self.MODELS), mock.patch('taskuary.agents.ready_brains', return_value=[]):
            firstrun.models_by_job(s, {}, cid, only_blank=True)
        self.assertEqual((s.get_setting('assistant_ai'), s.setting_writer('assistant_ai')), (f'connector:{cid}', 'migration'))


class CardTiersTests(unittest.TestCase):
    """Set up or tested, an AI card's EMPTY model boxes are filled from what it lists (the owner, 2026-11-09) - never one they filled."""
    MODELS = ['gemini-3.8-flash', 'claude-sonnet-5-5', 'claude-opus-5-5', 'gemini-2.5-pro', 'hipaa-ai']
    OWNERS = {'model': 'claude-sonnet-5-5', 'light_model': 'gemini-3.8-flash', 'strong_model': 'claude-opus-5-5'}

    def _card(self, conf=None, typ='hipaa_ai'):
        s = MemoryStore(); cid = s.get_connector_by_type(typ)['ConnectorId']
        s.save_connector({'ConnectorId': cid, 'Secret': 'hai-code-123', 'Active': 1, 'ConfigJson': json.dumps(conf or {})}, 'owner')
        return s, cid

    def _conf(self, s, cid): return json.loads(s.get_connector(cid)['ConfigJson'])

    def test_the_ranking_reads_the_family_words(self):
        from taskuary import firstrun
        self.assertEqual(firstrun.tier_models(self.MODELS, 'hipaa-ai'), self.OWNERS)
        self.assertEqual(firstrun.tier_models(['gpt-5', 'gpt-5-mini', 'gpt-4.1']), {'model': 'gpt-5', 'light_model': 'gpt-5-mini', 'strong_model': ''})
        self.assertEqual(firstrun.tier_models(['only-one']), {'model': 'only-one', 'light_model': '', 'strong_model': ''})
        self.assertEqual(firstrun.tier_models([]), {'model': '', 'light_model': '', 'strong_model': ''})

    def test_the_newest_generation_leads_over_an_old_pro_and_a_quick_model_never_leads_a_full_one(self):
        """The owner, 2026-11-15: the generation in the id ranks, not the word "pro" - Gemini 4 over Gemini 2.5 Pro. At one generation the plain
        model is the agent (Hydrogen, his price/speed pick) and the one named stronger (Carbon) the strong tier; the quick tier is the agent's
        family's flash, never another vendor's because its number is higher; a flash is the agent only over its own family's older ones."""
        from taskuary import firstrun
        t = lambda ms: firstrun.tier_models(ms, 'hipaa-ai')
        listed = ['gemini-3.8-flash', 'gemini-2.5-pro', 'gemini-4-hydrogen', 'deepseek-v4.1-flash', 'hipaa-ai']
        self.assertEqual(t(listed), {'model': 'gemini-4-hydrogen', 'light_model': 'gemini-3.8-flash', 'strong_model': ''})
        self.assertEqual(t(listed + ['gemini-4-carbon', 'gemini-4-argon']), {'model': 'gemini-4-hydrogen', 'light_model': 'gemini-3.8-flash', 'strong_model': 'gemini-4-carbon'})
        self.assertEqual(t(listed + ['claude-sonnet-5-5', 'claude-opus-5-5']), {'model': 'claude-sonnet-5-5', 'light_model': 'gemini-3.8-flash', 'strong_model': 'claude-opus-5-5'})
        self.assertEqual(t(['gemini-1.5-pro', 'gemini-3.8-flash']), {'model': 'gemini-3.8-flash', 'light_model': '', 'strong_model': ''})
        self.assertEqual(t(['gemini-3.8-pro', 'gemini-3.8-flash'])['model'], 'gemini-3.8-pro')

    def test_the_gateway_card_gets_exactly_the_owners_three(self):
        from taskuary import firstrun
        s, cid = self._card({'base_url': 'https://ai.northwind.example/v1'})
        with mock.patch('taskuary.llm.list_models', return_value=self.MODELS): firstrun.fill_tiers(s, cid)
        self.assertEqual({k: self._conf(s, cid).get(k) for k in self.OWNERS}, self.OWNERS)

    def test_a_box_the_owner_filled_is_kept(self):
        from taskuary import firstrun
        s, cid = self._card({'strong_model': 'gemini-2.5-pro'})
        with mock.patch('taskuary.llm.list_models', return_value=self.MODELS): firstrun.fill_tiers(s, cid)
        c = self._conf(s, cid)
        self.assertEqual((c['strong_model'], c['model'], c['light_model']), ('gemini-2.5-pro', 'claude-sonnet-5-5', 'gemini-3.8-flash'))

    def test_one_model_is_the_model_and_no_strong_tier(self):
        from taskuary import firstrun
        s, cid = self._card()
        with mock.patch('taskuary.llm.list_models', return_value=['claude-sonnet-5-5', 'hipaa-ai']): firstrun.fill_tiers(s, cid)
        c = self._conf(s, cid)
        self.assertEqual((c.get('model'), c.get('strong_model'), c.get('light_model')), ('claude-sonnet-5-5', None, None))

    def test_azure_fills_its_tiers_beside_the_deployment_it_names(self):
        from taskuary import firstrun
        s, cid = self._card({'endpoint': 'https://az.example', 'deployment': 'mine'}, 'azure_openai')
        with mock.patch('taskuary.llm.list_models', return_value=['gpt-4.1', 'gpt-5', 'gpt-5-mini']): firstrun.fill_tiers(s, cid)
        c = self._conf(s, cid)
        self.assertEqual((c['deployment'], c.get('strong_model'), c['light_model'], c.get('model')), ('mine', None, 'gpt-5-mini', None))

    def test_the_cards_test_and_save_fill_it(self):
        from fastapi.testclient import TestClient
        from taskuary import server
        s = MemoryStore(); cid = s.get_connector_by_type('hipaa_ai')['ConnectorId']
        with mock.patch.object(server, 'store', s), mock.patch('taskuary.llm.list_models', return_value=self.MODELS),              mock.patch('taskuary.agents.ready_brains', return_value=['claude']):
            TestClient(server.app).post('/api/connectors', json={'ConnectorId': cid, 'Secret': 'hai-code-123', 'Active': 1})
        self.assertEqual({k: self._conf(s, cid).get(k) for k in self.OWNERS}, self.OWNERS)

    def test_switched_off_and_on_a_card_with_nothing_to_fill_asks_its_gateway_nothing(self):
        """Walk 21: the card switched off and on held its save 97 s while its list was read and each model asked again - with every box already
        filled and every job already pointed - and the top bar, which reads setup again on the save's answer, said "Setup: pick your AI" while the
        AI answered. A switch-on with nothing to fill answers at once, saying the card's own models."""
        from fastapi.testclient import TestClient
        from taskuary import server
        s, cid = self._card(self.OWNERS)
        for slot in ('triage_ai', 'concierge_ai', 'assistant_ai'): s.set_setting(slot, f'connector:{cid}', 'owner')
        s.save_connector({'ConnectorId': cid, 'Active': 0}, 'owner')
        with mock.patch.object(server, 'store', s), mock.patch('taskuary.llm.list_models', side_effect=AssertionError('asked the gateway')), \
             mock.patch('taskuary.firstrun.answers', side_effect=AssertionError('asked a model')):
            r = TestClient(server.app).post('/api/connectors', json={'ConnectorId': cid, 'Active': 1}).json()
        self.assertEqual(r['discovery']['said'], 'connected · its models: gemini-3.8-flash, claude-sonnet-5-5')
        self.assertEqual(self._conf(s, cid), {**self._conf(s, cid), **self.OWNERS})


class _Gateway:
    """A gateway on this computer that answers /v1/models and /v1/chat/completions - or turns every code away (`status`)."""
    def __init__(self, allow, status=200):
        import http.server, threading
        me = self
        class H(http.server.BaseHTTPRequestHandler):
            def _send(self, body):
                code = me.status if self.path.startswith('/v1/') else 404
                self.send_response(code); self.send_header('Content-Type', 'application/json'); self.end_headers()
                self.wfile.write(json.dumps(body if code == 200 else {'error': 'no'}).encode())
            def do_GET(self): self._send({'data': [{'id': 'hipaa-ai'}]})
            def do_POST(self):
                self.rfile.read(int(self.headers.get('Content-Length') or 0)); self._send({'choices': [{'message': {'content': 'ok'}}]})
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
        ui = (Path(__file__).resolve().parents[1] / 'website' / 'src' / 'AgentPermissions.jsx').read_text(encoding='utf8')
        self.assertRegex(ui, r'filter\(\(c\) => c\.Active && !c\.IsAI\)')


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
        self.assertIn("Couldn't reach", llm.GATEWAY_SILENT)

    def test_the_wrong_address_message_names_the_address_not_the_code(self):
        self.assertIn('web page', llm.GATEWAY_NOT_GATEWAY); self.assertIn('admin site', llm.GATEWAY_NOT_GATEWAY)
        self.assertNotIn("code didn't work", llm.GATEWAY_NOT_GATEWAY)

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
    assert brainroute.lift(s, f'connector:{cid}', 'strong', cfg={}) == 'hipaa-ai@high'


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


def test_a_turned_down_key_is_said_in_plain_words_never_the_raw_http_answer():
    "Walk 5, 2026-11-22: a connection's Test printed \"openrouter error 401 at https://... {\\\"error\\\": ...}\" - its status went unread."
    from types import SimpleNamespace
    from taskuary import llm, say
    e = llm.refused('openrouter', SimpleNamespace(status_code=401, text='{"error":{"message":"User not found."}}', headers={}),
                    'https://openrouter.example/api/v1/chat/completions', 'm')
    said = say.plain_failure(e)
    assert said.startswith('The service turned the key or password down') and 'http' not in said and '{' not in said
