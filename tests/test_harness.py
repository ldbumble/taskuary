"""An API card's agent runs on the Codex CLI road, pointed at the card (harness.py): its own CODEX_HOME, the card as Codex's model
provider, the key in the environment and never on disk, and every road to OpenAI closed. The gears are the card's own models."""
import json
from pathlib import Path
try: import tomllib
except ImportError: import tomli as tomllib
from unittest import mock

import pytest
from tests.waiting import until

from taskuary import agents, cliinstall, config, harness, llm, relay
from taskuary.store import MemoryStore

KEY = 'sk-card-secret-0001'


def _card(s, **cfg):
    "His HIPAA AI card - and the Hard row under AI routing on it, `strong` (hard work's one place), unless blank."
    strong = cfg.pop('strong', 'neon')
    cfg = {'base_url': 'https://gateway.example/v1', 'model': 'hydrogen', 'light_model': 'flash', **cfg}
    cid = s.save_connector({'Type': 'hipaa_ai', 'Name': 'HIPAA AI', 'ConfigJson': json.dumps(cfg), 'Secret': KEY, 'Active': 1}, 't')
    if strong:
        from taskuary import brainroute
        brainroute.save_by_level(s, {'hard': {'pick': f'connector:{cid}', 'model': strong}})
    return cid


def _row(s, cid): return next(c for c in s.list_connectors() if c['ConnectorId'] == cid)


@pytest.fixture
def here(monkeypatch):
    "Codex and OpenCode both on this machine; no install is started."
    harness._TRIED.clear()
    monkeypatch.setattr(cliinstall, 'find', lambda n: {'codex': '/bin/codex', 'opencode': '/bin/opencode'}.get(n, ''))
    started = []
    monkeypatch.setattr(cliinstall, 'start', lambda n, **k: started.append(n))
    return started


def test_an_api_cards_agent_launches_codex_on_the_cards_provider_with_the_key_in_env_not_on_disk(here):
    s = MemoryStore(); cid = _card(s)
    assert harness.road(s, f'connector:{cid}') == f'cli:card-{cid}'
    prof = json.loads(agents.agent_row(s, f'card-{cid}')['Config'])
    assert agents.cli_of(prof) == 'codex' and prof['args'][0] == 'exec'
    home = prof['env']['CODEX_HOME']
    # WHAT IT SENDS LEAVES THROUGH TASKUARY'S RELAY (relay.py, the owner 2026-11-26): the CLI is pointed at this computer and handed the
    # relay's token for its card - the card's own address and key are nowhere in its config or its environment
    srv = config.load()['server']
    tok = relay.token(srv, cid)
    assert prof['env'][harness.KEY_ENV] == tok and agents.spawn_env(prof)[harness.KEY_ENV] == tok      # handed in at launch
    text = (harness.folder(cid) / 'codex' / 'config.toml').read_text(encoding='utf-8')
    assert home == str(harness.folder(cid) / 'codex') and tok not in text                                 # ...and never written
    assert not any(KEY in str(v) for v in prof['env'].values()) and KEY not in text and 'gateway.example' not in text
    c = tomllib.loads(text)
    p = c['model_providers'][c['model_provider']]
    assert (p['base_url'], p['env_key'], p['wire_api'], c['model']) == (relay.base(srv, cid), harness.KEY_ENV, 'responses', 'hydrogen')
    assert p['base_url'].startswith('http://127.0.0.1:') and p['base_url'].endswith(f'/relay/card-{cid}')
    # HIPAA: nothing reaches OpenAI - telemetry, the update check, feedback, hosted search, a ChatGPT login and its apps all off
    assert c['analytics']['enabled'] is False and c['feedback']['enabled'] is False and c['otel']['exporter'] == 'none'
    assert c['check_for_update_on_startup'] is False and c['web_search'] == 'disabled' and c['forced_login_method'] == 'api'
    assert not any(c['features'][k] for k in ('apps', 'plugins', 'remote_plugin', 'image_generation', 'in_app_updates'))
    assert harness.KEY_ENV in c['shell_environment_policy']['exclude']
    # ...AND IT LISTS WHAT find_tools NAMES (walk 29, C: a found `calendar` was "unsupported call") - the very keys his own Codex is started with
    assert c['features']['mcp_tool_list_changed'] is True and c['suppress_unstable_features_warning'] is True
    from taskuary import agenttools
    assert all(f'{k}=true' in agenttools.codex_args(5) for k in harness.TOOL_KEYS)
    # The HIPAA AI profile and a standalone Codex session both reach the same scheduling tool.
    for cli, args in [(agents.cli_of(prof), prof['args']), ('codex', ['exec'])]:
        assert f'mcp_servers.{agenttools.SERVER}.url="{agenttools.url(5)}"' in agenttools.session_args(s, cli, 5, args)
    proposal = next(t for t in agenttools.listing(tid=5) if t['name'] == 'propose')
    assert 'every_minutes' in proposal['inputSchema']['properties']


def test_a_cards_codex_keeps_codexs_own_instructions_sub_agents_and_goals_on_every_task_but_the_commentary_sentence(here, monkeypatch):
    """Codex as Codex (audit-in-the-way, deletion 8): a general task's Codex on a card ran on one line in place of Codex's ~26K base
    instructions, with its sub-agents and goals off. Only "start with a message in the `commentary` channel" goes - the card's model narrated
    "I'll look up the tools ..." above its cards (walk 35, D5/D9); the rest is Codex's own, on a general task as on a coding one."""
    line = "If the user's request requires calling tools, start with a message in the `commentary` channel. "
    base = f'You are Codex, an agent based on GPT-6. Use apply_patch. {line}Keep updates short.'
    tpl = {'slug': 'gpt-x', 'base_instructions': base, 'multi_agent_version': 'v2', 'model_messages': {'instructions_template': base}}
    monkeypatch.setattr(harness, 'bundled', lambda cmd: tpl)
    s = MemoryStore(); cid = _card(s)
    gen = s.create_task({'Title': 'Tell the customers', 'Kind': 'general', 'Status': 'open'}, 'owner')
    seen = {}
    def run(prof, prompt, trace, **k): seen['args'] = list(prof.get('args') or []); return 'ok', 'sid-1', None
    with mock.patch.object(agents, 'run_cli', run):
        llm.make_cli_llm(s, f'card-{cid}', task_id=gen, keep=f'general:{gen}', cli_tools=True, gear='main')('brief', 'go')
    assert not any('model_instructions_file' in str(a) for a in seen['args'])            # ...Codex's own base, not a line in its place
    home = harness.folder(cid) / 'codex'
    c = tomllib.loads((home / 'config.toml').read_text(encoding='utf-8'))
    assert not any(k in c['features'] for k in ('multi_agent', 'multi_agent_v2', 'goals'))   # ...its sub-agents and goals as Codex ships them
    for m in json.loads((home / 'models.json').read_text(encoding='utf-8'))['models']:
        assert m['multi_agent_version'] == 'v2'
        for said in (m['base_instructions'], m['model_messages']['instructions_template']):
            assert 'commentary' not in said and 'Use apply_patch.' in said and 'Keep updates short.' in said


def test_the_relays_address_is_loopback_wherever_the_server_listens_there_else_its_one_address():
    at = lambda h: relay.base({'host': h, 'port': 7799}, 3)
    for h in ('0.0.0.0', '::', '', None, 'localhost'): assert at(h) == 'http://127.0.0.1:7799/relay/card-3', h
    assert at('127.0.0.1') == 'http://127.0.0.1:7799/relay/card-3' and at('::1') == 'http://[::1]:7799/relay/card-3'
    assert at('192.0.2.10') == 'http://192.0.2.10:7799/relay/card-3'            # bound to one address and no loopback: that one (relay.here)
    assert relay.here('127.0.0.1', '192.0.2.10') and relay.here('192.0.2.10', '192.0.2.10') and relay.here('::1', '')
    assert not relay.here('192.0.2.11', '192.0.2.10') and not relay.here('192.0.2.11', '') and not relay.here('', '') and not relay.here('testclient', 'testclient')


def test_the_agent_turn_builds_the_codex_brain_and_triage_keeps_the_card(here):
    s = MemoryStore(); cid = _card(s)
    with mock.patch.object(llm, 'make_cli_llm', return_value=lambda *a, **k: 'ok') as cli, mock.patch.object(llm, 'make_llm') as api:
        llm._build_llm(s, f'connector:{cid}', keep='general:7', task_id=7, gear='main', cli_tools=True)
        assert cli.call_args.args[1] == f'card-{cid}' and not api.called
        llm._build_llm(s, f'connector:{cid}', gear='light')                               # triage: the card's own one-shot call
        assert api.called and cli.call_count == 1


def test_a_header_keyed_cards_harness_signs_in_to_the_relay_which_adds_the_cards_own_header(here):
    s = MemoryStore()
    cid = s.save_connector({'Type': 'azure_openai', 'Name': 'Azure', 'ConfigJson': json.dumps({'endpoint': 'https://northwind.example', 'deployment': 'm'}),
                            'Secret': KEY, 'Active': 1}, 't')
    agents.agent_row(s, f'card-{cid}')
    p = tomllib.loads((harness.folder(cid) / 'codex' / 'config.toml').read_text(encoding='utf-8'))['model_providers'][f'card{cid}']
    assert p['env_key'] == harness.KEY_ENV and 'env_http_headers' not in p and 'http_headers' not in p
    sent = {}
    class Answer: status_code, headers, iter_content, close = 200, {}, lambda self, chunk_size=None: iter([b'{}']), lambda self: None
    with mock.patch('requests.request', lambda method, url, **kw: sent.update(url=url, **kw) or Answer()):
        relay.send(s, cid, 'POST', 'responses', '', {'authorization': 'Bearer x', 'content-type': 'application/json'}, b'{}')
    assert sent['headers']['api-key'] == KEY and not any(k.lower() == 'authorization' for k in sent['headers'])
    assert sent['url'] == 'https://northwind.example/openai/v1/responses'


def test_gateway_agent_request_is_forwarded_once_and_the_stream_is_owned_by_the_caller(here):
    s = MemoryStore(); hip = s.save_connector({'Type': 'hipaa_ai', 'Name': 'HIPAA AI', 'ConfigJson': json.dumps({'base_url': 'https://ai.northwind.example/v1', 'model': 'hipaa-ai'}),
                                               'Secret': KEY, 'Active': 1}, 't')
    class Answer:
        status_code, headers = 200, {}
        def iter_content(self, chunk_size=None): return iter([b'answer'])
        close = mock.Mock()
    with mock.patch('requests.request', return_value=Answer()) as post:
        st, _, it, close = relay.send(s, hip, 'POST', 'responses', '', {'user-agent': 'old'}, b'{"model": "hipaa-ai"}')
        assert (st, b''.join(it)) == (200, b'answer')
        assert post.call_count == 1 and post.call_args.kwargs['stream']
        headers = post.call_args.kwargs['headers']
        assert headers['User-Agent'] == 'Taskuary/1 (agent; primary)' and 'user-agent' not in headers
        Answer.close.assert_not_called()
        close()
        Answer.close.assert_called_once()
        relay.send(s, hip, 'GET', 'models', '', {}, b'')
        assert 'User-Agent' not in post.call_args.kwargs['headers']


def test_gears_quick_is_the_cards_model_thinking_less_hard_is_its_strong_model_never_flash(here):
    s = MemoryStore(); cid = _card(s)
    prof = json.loads(agents.agent_row(s, f'card-{cid}')['Config'])
    assert (prof['light_model'], prof['model'], prof['strong_model']) == ('hydrogen@low', 'hydrogen', 'neon')
    assert harness.spell(s, f'cli:card-{cid}', 'flash') == ''                   # the router's light model is not agent work's
    assert harness.spell(s, f'cli:card-{cid}', 'hydrogen@low') == 'hydrogen@low'
    # ...a card with no strong model works hard on its one model at high effort; Codex takes it as model_reasoning_effort
    assert harness.gears('hydrogen') == ('hydrogen@low', 'hydrogen', 'hydrogen@high')
    assert agents._model_args({'model': 'hydrogen@low'}, 'codex') == ['--model', 'hydrogen', '-c', 'model_reasoning_effort=low']


def test_opencode_is_the_second_launcher_on_the_same_road(here):
    s = MemoryStore(); cid = _card(s, harness='opencode')
    prof = json.loads(agents.agent_row(s, f'card-{cid}')['Config'])
    assert agents.cli_of(prof) == 'opencode' and prof['model'] == 'card/hydrogen' and prof['light_model'] == 'card/hydrogen-low'
    f = json.loads((harness.folder(cid) / 'opencode.json').read_text(encoding='utf-8'))
    assert KEY not in json.dumps(f) and f['provider']['card']['options']['apiKey'] == '{env:TASKUARY_CARD_KEY}'
    assert f['provider']['card']['options']['baseURL'] == relay.base(config.load()['server'], cid)          # the relay, as Codex is (relay.py)
    assert prof['env'][harness.KEY_ENV] == relay.token(config.load()['server'], cid)
    assert f['share'] == 'disabled' and f['autoupdate'] is False and f['provider']['card']['models']['hydrogen-low']['id'] == 'hydrogen'
    assert prof['env']['OPENCODE_DISABLE_AUTOUPDATE'] == '1' and prof['env']['OPENCODE_CONFIG'].endswith('opencode.json')


def test_opencode_installs_nothing_as_it_starts_and_a_call_whose_connection_broke_is_let_go_in_minutes(here):
    """Its plugin package, fetched into the card's fresh folder on its one thread, kept a card's first task silent for 80 s; its MCP limit was the days a
    press may take, and a held call whose connection broke was waited for as long. It beats while it is held (server.HELD_BEAT)."""
    from taskuary import server
    s = MemoryStore(); cid = _card(s, harness='opencode'); harness.row(s, f'cli:card-{cid}')
    assert 'offline=true' in (harness.folder(cid) / 'config' / 'opencode' / '.npmrc').read_text(encoding='utf-8')
    ms = json.loads((harness.folder(cid) / 'opencode.json').read_text(encoding='utf-8'))['experimental']['mcp_timeout']
    assert 3 * server.HELD_BEAT * 1000 <= ms <= 600_000


def test_the_model_he_picked_is_one_the_cards_harness_offers_so_the_run_takes_it(here, monkeypatch):
    """Walk 20: on the gateway card the chooser read "HIPAA AI · claude-sonnet-5-5", "you chose it" - and every run took the card's model:
    Codex's session offers only the models of its catalogue, which held the card's two, so the pick was not one it could switch to."""
    monkeypatch.setattr(harness, 'bundled', lambda cmd: {'slug': 'gpt-x'})
    s = MemoryStore(); cid = _card(s)
    seen = []
    real = agents.agent_row
    with mock.patch.object(agents, 'agent_row', side_effect=lambda st, n, m=None: seen.append(m) or real(st, n, m)):
        llm.make_cli_llm(s, f'card-{cid}', 'claude-sonnet-5-5', cli_tools=True, task_id=7)
    assert seen == ['claude-sonnet-5-5'], 'the run hands its pick to the row the harness is started from'
    ms = json.loads((harness.folder(cid) / 'codex' / 'models.json').read_text(encoding='utf-8'))['models']
    assert [m['slug'] for m in ms] == ['hydrogen', 'neon', 'claude-sonnet-5-5']
    oc = _card(s, harness='opencode')
    prof = json.loads(agents.agent_row(s, f'card-{oc}', 'claude-sonnet-5-5@high')['Config'])
    f = json.loads((harness.folder(oc) / 'opencode.json').read_text(encoding='utf-8'))
    assert 'claude-sonnet-5-5-high' in f['provider']['card']['models'] and prof['model'] == 'card/hydrogen'


def test_install_no_api_card_installs_nothing_and_an_opencode_card_installs_only_opencode(monkeypatch):
    harness._TRIED.clear()
    started = []
    monkeypatch.setattr(cliinstall, 'find', lambda n: '')
    monkeypatch.setattr(cliinstall, 'plan', lambda n, **k: [{'how': 'npm'}])
    monkeypatch.setattr(cliinstall, 'start', lambda n, **k: started.append(n))
    s = MemoryStore()
    assert harness.road(s, 'cli:claude') == 'cli:claude' and harness.road(s, '') == '' and started == []
    cid = _card(s, harness='opencode')
    for c in s.list_connectors(): harness.line(s, c)
    assert harness.road(s, f'connector:{cid}') == f'cli:card-{cid}' and not harness.ready(s, f'connector:{cid}')    # ...its road, waiting for it
    assert started == ['opencode']


def test_a_card_switched_off_starts_no_install(monkeypatch):
    harness._TRIED.clear()
    started = []
    monkeypatch.setattr(cliinstall, 'find', lambda n: '')
    monkeypatch.setattr(cliinstall, 'plan', lambda n, **k: [{'how': 'npm'}])
    monkeypatch.setattr(cliinstall, 'start', lambda n, **k: started.append(n))
    s = MemoryStore(); cid = _card(s); s.save_connector({'ConnectorId': cid, 'Active': 0}, 't')
    line = harness.line(s, _row(s, cid))
    assert started == [] and 'once this card is on' in line['line']


def test_a_card_whose_harness_is_not_here_never_runs_its_agent_on_the_gateway_its_task_waits_for_the_cards_install(monkeypatch):
    """The owner, 2026-12-01: "it can't talk to gateway directly. That would break the whole thing" - a card whose Codex is missing ran its
    agent on Taskuary's own loop straight at the gateway ("Taskuary's own, simpler agent works instead"). Now its start waits, in the card's
    own line with its press, and the card offers that press."""
    harness._TRIED.clear()
    monkeypatch.setattr(cliinstall, 'find', lambda n: '')
    monkeypatch.setattr(cliinstall, 'plan', lambda n, **k: [{'how': 'npm'}])
    monkeypatch.setattr(cliinstall, 'start', lambda n, **k: None)
    s = MemoryStore(); cid = _card(s)
    assert harness.road(s, f'connector:{cid}') == f'cli:card-{cid}'
    with mock.patch.object(llm, 'make_cli_llm') as cli, mock.patch.object(llm, 'make_llm') as api, pytest.raises(harness.NotReady) as e:
        llm._build_llm(s, f'connector:{cid}', keep='general:7', task_id=7, gear='main', cli_tools=True)
    assert not api.called and not cli.called
    assert str(e.value) == "HIPAA AI's Codex isn't on this computer yet. Open HIPAA AI on Connections and press Install Codex - this task starts once it is ready."
    assert e.value.fix == {'label': 'Open HIPAA AI', 'href': f'#connector={cid}'}
    h = harness.line(s, _row(s, cid))
    assert (h['install'], h['installed'], h['installable'], h['updatable']) == ('codex', False, True, False)
    assert 'wait' in h['line'] and 'simpler agent' not in h['line'] and "Taskuary's own" not in h['line']
    # ...installing, it says so; installed, the card offers its Update and the task's start goes ahead
    monkeypatch.setattr(cliinstall, 'state', lambda: {'phase': 'installing', 'name': 'codex'})
    assert str(harness.not_ready(s, cid, harness.why_not(s, cid))) == "HIPAA AI's Codex is installing - this task starts once it is ready."
    monkeypatch.setattr(cliinstall, 'state', lambda: {'phase': 'done', 'name': 'codex'})
    monkeypatch.setattr(cliinstall, 'find', lambda n: '/bin/codex'); monkeypatch.setattr(cliinstall, 'update_plan', lambda n, **k: [{'how': 'self'}])
    harness.ensure(s, f'connector:{cid}')
    assert harness.line(s, _row(s, cid))['updatable'] is True


def _missing(monkeypatch):
    harness._TRIED.clear(); harness._FAULT.clear()
    monkeypatch.setattr(cliinstall, 'find', lambda n: '')
    monkeypatch.setattr(cliinstall, 'plan', lambda n, **k: [{'how': 'npm'}])
    monkeypatch.setattr(cliinstall, 'start', lambda n, **k: None)
    monkeypatch.setattr(cliinstall, 'state', lambda: {})


def _assistant_on(monkeypatch, cid):
    from taskuary import concierge
    monkeypatch.setattr(concierge, 'pick', lambda store: f'connector:{cid}'); monkeypatch.setattr(concierge, 'model_of', lambda store: '')
    return concierge


def test_the_assistants_chat_on_a_card_speaks_through_the_cards_codex_never_its_gateway(here, monkeypatch):
    """The owner, 2026-12-01: "it can't talk to gateway directly" - the Assistant's own chat on HIPAA AI ran on the card's endpoint, while
    every task's agent on it ran on its Codex. It is the card's Codex now, as a CLI Assistant is - its own conversation kept (keep)."""
    s = MemoryStore(); cid = _card(s); concierge = _assistant_on(monkeypatch, cid)
    assert concierge.is_cli(s) and concierge.waits(s) is None
    with mock.patch.object(llm, 'make_cli_llm', return_value=lambda *a, **k: 'ok') as cli, mock.patch.object(llm, 'make_llm') as api:
        assert concierge.brain(s, keep='concierge:3')
    assert cli.call_args.args[1] == f'card-{cid}' and cli.call_args.kwargs['keep'] == 'concierge:3' and not api.called
    # ...and the dock's own session (the chat on a phone) the same, by build_llm's agent road
    with mock.patch.object(llm, 'make_cli_llm', return_value=lambda *a, **k: 'ok') as cli, mock.patch.object(llm, 'make_llm') as api:
        llm._build_llm(s, f'connector:{cid}', keep='dock:3', task_id=3, gear='light')
    assert cli.call_args.args[1] == f'card-{cid}' and not api.called


def test_the_assistants_chat_on_a_card_whose_codex_is_missing_says_the_cards_line_and_its_press(monkeypatch):
    "Its harness missing, the chat never falls back to the card's endpoint, nor says \"connect an AI\" over a card that is connected."
    _missing(monkeypatch)
    from taskuary import funnel, terminal
    s = MemoryStore(); cid = _card(s); concierge = _assistant_on(monkeypatch, cid)
    for k in ('calendar_enabled', 'coding_auto_enabled', 'auto_draft_enabled'): s.set_setting(k, '0', 't')
    funnel.invalidate(); funnel.forget_states()
    line = "HIPAA AI's Codex isn't on this computer yet. Open HIPAA AI on Connections and press Install Codex - ask me again once it is ready."
    with mock.patch.object(llm, 'make_cli_llm') as cli, mock.patch.object(llm, 'make_llm') as api, \
         mock.patch.object(terminal, 'live_sessions', return_value=[]), mock.patch('taskuary.server.store', s):
        assert concierge.brain(s) is None and str(concierge.waits(s)) == line
        out = concierge.say(s, 'what is on my plate?')
    assert not cli.called and not api.called
    assert out['say'] == line and out['chips'][0] == {'verb': 'go', 'label': 'Open HIPAA AI', 'href': f'#connector={cid}'} and not out.get('no_brain')


def test_a_card_as_a_tasks_backup_ai_runs_on_its_codex_and_one_whose_codex_is_missing_is_no_backup(here, monkeypatch):
    """A general task's backup AI (the fallback chain) on an AI card was called on the card's endpoint directly, without tools - the one road
    its own agent may not take. As a backup it is the card's harness, fresh (no conversation of the first AI's); with no Codex here, none -
    and no card of the chain, an Anthropic key's either, is ever asked at its endpoint."""
    s = MemoryStore(); cid = _card(s)
    first = s.save_connector({'Type': 'anthropic', 'Name': 'Claude', 'ConfigJson': json.dumps({'model': 'm'}), 'Secret': 'k', 'Active': 1}, 't')
    go = lambda: llm._build_llm(s, f'connector:{first}', keep='general:7', task_id=7, gear='main', cli_tools=True, backups=[f'connector:{cid}'])
    with mock.patch.object(llm, 'make_cli_llm', return_value=lambda *a, **k: 'ok') as cli, mock.patch.object(llm, 'make_llm', return_value=lambda *a, **k: 'ok') as api:
        go()
    assert not api.called and [c.args[1] for c in cli.call_args_list] == [f'card-{first}', f'card-{cid}']
    assert cli.call_args.kwargs['keep'] is None and cli.call_args.kwargs['cli_tools'] is True
    monkeypatch.setattr(cliinstall, 'find', lambda n: {'opencode': '/bin/opencode'}.get(n, ''))
    with mock.patch.object(llm, 'make_cli_llm', return_value=lambda *a, **k: 'ok') as cli, mock.patch.object(llm, 'make_llm') as api:
        go()
    assert not api.called and [c.args[1] for c in cli.call_args_list] == [f'card-{first}']


def test_a_cards_codex_that_cannot_read_the_settings_taskuary_wrote_waits_for_its_update(here, monkeypatch):
    """Measured 2026-12-01 on Codex 0.170-0.172: a config.toml it cannot read is dropped whole ("Invalid configuration; using defaults."), it
    runs on OpenAI's own provider, and codex-acp answers session/new "Authentication required" before a call is made - every task failed in 3 s.
    Its own `features list` reads that config first; refused, the card's start waits for its Update and says what it said."""
    from types import SimpleNamespace
    from taskuary import spawn
    harness._READ.clear(); harness._UNREAD.clear()
    said = "Error loading configuration: config.toml:55:11: unknown variant `mxc`, expected one of `elevated`, `unelevated`"
    monkeypatch.setattr(harness.os.path, 'getmtime', lambda p: 1.0)
    monkeypatch.setattr(spawn, 'run', lambda cmd, **k: SimpleNamespace(returncode=1 if cmd[1:] == ['features', 'list'] else 0, stdout='', stderr=said))
    s = MemoryStore(); cid = _card(s)
    with pytest.raises(harness.NotReady) as e: harness.ensure(s, f'connector:{cid}')
    assert str(e.value).startswith("HIPAA AI's Codex could not start (it could not read its settings: Error loading configuration")
    assert 'press Update Codex' in str(e.value) and agents.agent_row(s, f'card-{cid}') is None
    assert harness.line(s, _row(s, cid))['fault'] is True
    monkeypatch.setattr(spawn, 'run', lambda cmd, **k: SimpleNamespace(returncode=0, stdout='', stderr=''))
    monkeypatch.setattr(harness.os.path, 'getmtime', lambda p: 2.0)            # ...his Update: a new binary, asked again
    harness.ensure(s, f'connector:{cid}')
    assert json.loads(agents.agent_row(s, f'card-{cid}')['Config'])['card'] == cid


def test_a_codex_too_old_for_the_cards_settings_is_never_started_on_them_it_updates_and_the_task_waits(here, monkeypatch):
    """The lead, 2026-12-01: a user's Codex 0.142.3 answered every task on the card "Authentication required" - the settings are built for
    0.170. Below that floor the card's Codex is not started; its update begins by itself, the card and the task say so, and a start failure
    read on that road is said as the old Codex, never as a sign-in."""
    from taskuary import hooks
    harness._VERSION.clear(); harness._UPDATING.clear(); harness._FAULT.clear()
    monkeypatch.setattr(hooks, 'cli_version', lambda cmd: '0.99.1')
    monkeypatch.setattr(cliinstall, 'update_plan', lambda n, **k: [{'how': 'self'}])
    updating = []
    monkeypatch.setattr(cliinstall, 'start_update', lambda n, **k: updating.append(n))
    s = MemoryStore(); cid = _card(s)
    with mock.patch.object(llm, 'make_cli_llm') as cli, mock.patch.object(llm, 'make_llm') as api, pytest.raises(harness.NotReady) as e:
        llm._build_llm(s, f'connector:{cid}', keep='general:7', task_id=7, gear='main', cli_tools=True)
    assert not cli.called and not api.called and agents.agent_row(s, f'card-{cid}') is None and updating == ['codex']
    assert str(e.value) == ("Codex 0.99.1 is too old for HIPAA AI - needs 0.170.0 or newer. Open HIPAA AI on Connections and press Update Codex"
                            " - this task starts once it is ready.")
    h = harness.line(s, _row(s, cid))
    assert h['line'].startswith('Codex 0.99.1 is too old for HIPAA AI - needs 0.170.0 or newer') and h['fault'] and h['updatable']
    assert updating == ['codex'], 'its update is started once, not on every look'
    with agents.run_context(s, 7):
        f = agents.failure_of('/bin/codex', 'session/new: Authentication required', '/npm/codex-acp.cmd', card=cid)
    assert isinstance(f, harness.NotReady) and 'too old' in str(f) and 'sign' not in str(f)
    # ...updated, a new binary: asked again, and the card starts
    monkeypatch.setattr(hooks, 'cli_version', lambda cmd: '0.170.0'); harness._VERSION.clear(); harness._FAULT.clear()
    harness.ensure(s, f'connector:{cid}')


def test_a_cards_codex_never_asks_for_openais_sign_in():
    "requires_openai_auth is a provider of one's own's default - said in its config, so no Codex reads the card's provider as OpenAI's."
    c = tomllib.loads(harness.codex_config(1, 'AI', 'https://gateway.example/v1', 'hydrogen'))
    assert c['model_providers'][c['model_provider']]['requires_openai_auth'] is False and c['forced_login_method'] == 'api'


def test_every_switch_the_gateway_proof_needed_is_pinned():
    "Without these Codex reached OpenAI's telemetry host and GitHub; with them the gateway was the only host in 32 runs (2026-11-20)."
    c = tomllib.loads(harness.codex_config(1, 'AI', 'https://gateway.example/v1', 'hydrogen'))
    p = c['model_providers'][c['model_provider']]
    assert (p['env_key'], p['wire_api'], harness.KEY_ENV) == ('TASKUARY_CARD_KEY', 'responses', 'TASKUARY_CARD_KEY')
    assert c['model_context_window'] == 1_000_000 and c['check_for_update_on_startup'] is False and c['web_search'] == 'disabled'
    assert c['analytics'] == {'enabled': False} and c['feedback'] == {'enabled': False}
    assert all(c['otel'][k] == 'none' for k in ('exporter', 'trace_exporter', 'metrics_exporter'))
    assert all(c['features'][k] is False for k in ('apps', 'plugins', 'remote_plugin'))
    assert c['skills']['bundled']['enabled'] is False          # ...and Codex's own bundled skills never ride a task (the review, 2026-11-23)


@pytest.mark.acp
def test_every_ai_card_runs_on_a_harness_that_speaks_its_api_and_the_cards_setting_switches_it(here):
    """The owner, 2026-12-09: "all api cards should choose opencode (it uses acp) or codex ... add setting for that." An Anthropic key and the
    ChatGPT sign-in ran on Taskuary's own tool loop. Every kind of AI card resolves to a harness CLI, started over ACP; its card offers the
    ones that speak its API, and a pick of one that cannot is not taken."""
    s = MemoryStore()
    for t in llm.AI_TYPES:
        cid = s.save_connector({'Type': t, 'Name': t, 'ConfigJson': json.dumps({'model': 'm', 'base_url': 'https://ai.example/v1', 'project': 'p',
                                                                               'endpoint': 'https://ai.example', 'deployment': 'm'}), 'Secret': KEY, 'Active': 1}, 't')
        can = harness.speaks(t)
        assert can == (('codex',) if t == 'chatgpt' else ('codex', 'opencode') if t in ('hipaa_ai', 'openai', 'azure_openai') else ('opencode',)), t
        assert harness.road(s, f'connector:{cid}') == f'cli:card-{cid}', t
        assert [c['value'] for c in harness.line(s, _row(s, cid))['choices']] == list(can), t
        for pick in harness.HARNESSES:
            c = _row(s, cid); s.save_connector({**c, 'ConfigJson': json.dumps({**json.loads(c['ConfigJson']), 'harness': pick})}, 't')
            want = pick if pick in can else can[0]
            assert harness.line(s, _row(s, cid))['harness'] == want, (t, pick)
            with mock.patch.object(harness, 'bundled', lambda cmd: {'slug': 'gpt-x'}), mock.patch.object(harness, '_unreadable', lambda *a: ''):
                prof = json.loads(agents.agent_row(s, f'card-{cid}')['Config'])
            assert agents.cli_of(prof) == want and agents._acp_road({**prof, 'acp_ok': True}), (t, pick)   # ...over ACP, as every agent's CLI
    f = harness.opencode_config('AI', 'http://127.0.0.1:7787/relay/card-1', 'm', '', t='anthropic')
    assert f['provider']['card']['npm'] == '@ai-sdk/anthropic' and f['provider']['card']['models']['m-low']['options'] == {'effort': 'low'}


def test_an_anthropic_key_and_the_chatgpt_sign_in_leave_through_the_relay_in_their_own_api(here):
    "The card's harness holds the relay's token alone: an Anthropic client sends it as x-api-key, and the relay adds the card's own key or sign-in."
    s = MemoryStore(); srv = config.load()['server']
    a = s.save_connector({'Type': 'anthropic', 'Name': 'Claude', 'ConfigJson': json.dumps({'model': 'm'}), 'Secret': KEY, 'Active': 1}, 't')
    g = s.save_connector({'Type': 'chatgpt', 'Name': 'ChatGPT', 'ConfigJson': '{}', 'Secret': 'refresh-1', 'Active': 1}, 't')
    assert relay.signed(srv, a, {'x-api-key': relay.token(srv, a)}) and not relay.signed(srv, a, {'x-api-key': relay.token(srv, g)})
    sent = []
    class Answer: status_code, headers, iter_content, close = 200, {}, lambda self, chunk_size=None: iter([b'{}']), lambda self: None
    from taskuary import chatgptauth
    with mock.patch('requests.request', lambda method, url, **kw: sent.append((url, kw['headers'])) or Answer()), \
         mock.patch.object(chatgptauth, 'access_token', lambda cfg, refresh: f'access-of-{refresh}'):
        relay.send(s, a, 'POST', 'messages', '', {'x-api-key': relay.token(srv, a), 'anthropic-version': '2023-06-01'}, b'{}')
        relay.send(s, g, 'POST', 'responses', '', {'authorization': f'Bearer {relay.token(srv, g)}'}, b'{}')
    assert sent[0] == ('https://api.anthropic.com/v1/messages', {'anthropic-version': '2023-06-01', 'Accept-Encoding': 'identity', 'x-api-key': KEY})
    assert sent[1] == (f'{chatgptauth.API}/responses', {'Accept-Encoding': 'identity', 'Authorization': 'Bearer access-of-refresh-1'})


@pytest.mark.acp
@pytest.mark.parametrize('kind', ['anthropic', 'chatgpt', 'hipaa_ai', 'ollama'])
def test_a_cards_turn_runs_over_acp_on_its_harness_and_never_on_a_loop_of_taskuarys_own(kind, card_agent, tmp_path, monkeypatch):
    """The owner, 2026-12-09: every AI card's agent is OpenCode or Codex over ACP - "no exceptions". The task's own turn (GeneralSession),
    the real road down to the ACP session, against the stand-in agent: its answer is the turn's, and Taskuary's old tool loop is never asked."""
    from taskuary import clipool, general
    rules = tmp_path / 'r.json'; rules.write_text(json.dumps([{'when': 'rye loaf', 'anywhere': True, 'first': 'The rye loaf is priced.'}]))
    monkeypatch.setenv('FAKE_ACP_SCRIPT', str(rules))
    s = MemoryStore()
    cid = s.save_connector({'Type': kind, 'Name': 'His AI', 'ConfigJson': json.dumps({'model': 'm', 'base_url': 'https://ai.example/v1'}), 'Secret': KEY, 'Active': 1}, 't')
    tid = s.create_task({'Title': 'Price the rye loaf', 'Kind': 'general', 'Status': 'in_progress', 'Assignee': 'agent:assistant'}, 'router')
    ran = []
    real = agents.run_cli
    def run_cli(prof, *a, **k): ran.append((prof.get('card'), prof.get('harness'), agents._acp_road(prof))); return real(prof, *a, **k)
    with mock.patch.object(general, '_selected', return_value=(f'connector:{cid}', 'His AI', 'm')):
        ses = general.GeneralSession(s, tid)
    try:
        with mock.patch.object(agents, 'run_cli', run_cli), mock.patch.object(ses, '_end_soon'), \
             mock.patch.object(llm, 'make_llm', side_effect=AssertionError("the card's endpoint was asked directly")):
            assert ses.road() == f'cli:card-{cid}'
            said = ses.send_prompt('Price the rye loaf.', brief=True)
    finally: clipool.close(ses.keep())
    assert 'The rye loaf is priced.' in str(said), said
    assert ran and set(ran) == {(cid, harness.speaks(kind)[0], True)}, ran


def test_a_chat_completions_only_card_defaults_to_opencode_and_its_websearch_is_off(here):
    assert harness.harness_of({}, 'hipaa_ai') == 'codex' and harness.harness_of({}, 'vertex_ai') == 'opencode'
    assert harness.harness_of({'harness': 'codex'}, 'groq') == 'opencode'                    # ...Codex cannot speak chat completions: not taken
    assert harness.harness_of({'harness': 'opencode'}, 'hipaa_ai') == 'opencode'             # ...his pick stands where it speaks the card's API
    f = harness.opencode_config('AI', 'https://x.example/v1', 'm', '')
    assert f['tools']['websearch'] is False and f['provider']['card']['models']['m']['tool_call'] is True


def test_opencode_asks_taskuary_before_each_step_and_is_told_its_models_own_size(here):
    """It ran every command unasked (its default), asked every model for 32,000 tokens and never compacted a chat."""
    s = MemoryStore(); cid = s.save_connector({'Type': 'hipaa_ai', 'Name': 'His AI', 'ConfigJson': json.dumps({'model': 'm', 'harness': 'opencode', 'base_url': 'https://gateway.example/v1'}), 'Secret': KEY, 'Active': 1}, 't')
    rows = [{'model_name': 'm', 'model_info': {'max_input_tokens': 128000, 'max_output_tokens': 16384}}]
    from taskuary import llm
    llm._price_cache.pop(cid, None)
    with mock.patch.object(llm, '_model_rows', return_value=rows): row = harness.row(s, f'card-{cid}')
    f = json.loads(Path(json.loads(row['Config'])['env']['OPENCODE_CONFIG']).read_text(encoding='utf-8'))
    assert {f['permission'][k] for k in ('bash', 'edit', 'webfetch', 'external_directory')} == {'ask'}
    assert all(f['agent'][a]['permission']['bash'] == 'deny' for a in ('general', 'explore')), "a helper's ask is never passed on: it would hang"
    assert f['experimental']['continue_loop_on_deny'] is True, "a no is the step's answer, never the turn's end"
    ms = f['provider']['card']['models']
    assert ms['m']['limit'] == ms['m-high']['limit'] == {'context': 128000, 'output': 16384}
    assert 'limit' not in harness.opencode_config('AI', 'https://x.example/v1', 'm', '')['provider']['card']['models']['m'], 'a size nobody stated is not made up'


def _told(row, h):
    "The size a card's harness was told for its model `m`: OpenCode's limit, Codex's window."
    env = json.loads(row['Config'])['env']
    if h == 'opencode': return json.loads(Path(env['OPENCODE_CONFIG']).read_text(encoding='utf-8'))['provider']['card']['models']['m'].get('limit')
    return tomllib.loads((Path(env['CODEX_HOME']) / 'config.toml').read_text(encoding='utf-8'))['model_context_window']


@pytest.mark.parametrize('kind, said', [
    ('hipaa_ai', {'max_input_tokens': 200000, 'max_output_tokens': 64000}),
    ('anthropic', {'type': 'model', 'max_input_tokens': 200000, 'max_tokens': 64000}),
    ('openrouter', {'context_length': 262144, 'top_provider': {'context_length': 200000, 'max_completion_tokens': 64000}}),
    ('groq', {'context_window': 200000, 'max_completion_tokens': 64000})])
def test_a_model_runs_at_the_size_its_providers_own_list_states(here, kind, said):
    """Only a gateway's /model/info was read: a card on a provider whose plain model list states each size ran as if none did - OpenCode compacting
    nothing, Codex told a million tokens for any model."""
    def get(url, **k):
        r = mock.Mock(ok='/model/info' not in url, status_code=404 if '/model/info' in url else 200, text='')
        r.json.return_value = {'data': [{'id': 'm', **said}, {'id': 'plain'}]} if r.ok else {}
        return r
    for h in harness.speaks(kind):
        s = MemoryStore(); conf = {'model': 'm', 'harness': h, 'base_url': 'https://gateway.example/v1'}
        cid = s.save_connector({'Type': kind, 'Name': 'His AI', 'ConfigJson': json.dumps(conf), 'Secret': 'k', 'Active': 1}, 'owner')
        llm._price_cache.pop(cid, None); llm._models_cache.pop(cid, None)
        with mock.patch('requests.get', get):
            before = _told(harness.row(s, f'card-{cid}'), h)
            llm.refresh_models(s, cid)
            got = _told(harness.row(s, f'card-{cid}'), h)            # ...read since: its settings are written again
        assert got == ({'context': 200000, 'output': 64000} if h == 'opencode' else 200000) and before != got, (kind, h, before, got)
        assert 'sizes' not in llm.connector_models(s, cid)


def test_the_card_agents_web_search_is_its_models_own_through_the_tool_server(here):
    from taskuary import agenttools
    s = MemoryStore(); cid = _card(s)
    tid = s.create_task({'Title': 'look something up'}, 't')
    s.save_session(tid, f'connector:{cid}', 'hydrogen', '', 'k')
    asked = []
    brain = type('B', (), {'search': lambda self, q: asked.append(q) or 'Answer, with sources.'})()
    with mock.patch.object(harness, 'searcher', return_value=brain):
        out = agenttools.call(s, tid, 'web_search', {'query': 'capital of Peru'}, {})
    assert 'Answer, with sources.' in out and asked == ['capital of Peru']
    assert harness.on_card(s, tid) and not harness.on_card(s, tid + 999)


def test_a_card_session_is_served_tool_schemas_its_model_takes():
    "Gemini behind the gateway refused the whole turn: propose's parameters were a top-level anyOf, not an OBJECT (the gateway walk, 2026-11-20)."
    from taskuary import agenttools, systemtools, webtools
    agenttools.FOUND['1'] = {*agenttools.TOOLS, *systemtools.types()}      # ...every tool, his systems' generated ones too, as find_tools would list it
    fit = {t['name']: t['inputSchema'] for t in agenttools.listing(tid=1)}
    # ...but the old catch-all, which no session is listed
    assert set(fit) == {*agenttools.TOOLS, *systemtools.types()} - {'run_system'} and webtools.portable(agenttools.TOOLS['propose'][2]) == fit['propose']
    assert all(s['type'] == 'object' and 'anyOf' not in s for s in fit.values())


def test_a_card_session_is_listed_the_core_and_calls_what_find_tools_names_by_its_own_name():
    """The review, 2026-11-23: an AI card's Codex was sent all ~40 Taskuary schemas (~14k) on every call - no tool search through a gateway -
    so it was listed a core and ran the rest through a `use_tool` wrapper. The owner, 2026-11-29 (Pillar 3): every road gets the same core,
    and what find_tools names is listed from then on - Codex lists the server's tools again on its list_changed - and called by its name."""
    import json
    from taskuary import agents, agenttools
    card = agenttools.listing(agenttools.CODING_TOOLS, tid=5)
    assert {t['name'] for t in card} == set(agenttools.CORE)
    ran, told = [], []
    call = lambda name, a: agenttools.rpc({'id': 7, 'method': 'tools/call', 'params': {'name': name, 'arguments': a}},
                                          lambda n, x: agenttools.find(None, 5, x['query']) if n == 'find_tools' else ran.append((n, x)) or 'set', (), 5, told)
    assert call('find_tools', {'query': 'remind'})['result']['isError'] is False and told
    assert 'remind' in {t['name'] for t in agenttools.listing(agenttools.CODING_TOOLS, tid=5)}
    assert call('remind', {'when': 'tomorrow 9am'})['result']['isError'] is False and ran == [('remind', {'when': 'tomorrow 9am'})]
    no = call('use_tool', {'name': 'remind', 'arguments': '{"when": "tomorrow 9am"}'})['result']        # ...no wrapper, said with the way on
    assert no['isError'] and 'find_tools' in no['content'][0]['text'] and ran == [('remind', {'when': 'tomorrow 9am'})]
    # ...and a saved session's old wrapper step still reads as the tool it ran
    c = {'raw': {'server': 'taskuary', 'tool': 'use_tool', 'arguments': {'name': 'propose', 'arguments': {'action': 'pay', 'why': 'due'}}}}
    assert agents.ACPSteps._call(c) == ('mcp__taskuary__propose', {'action': 'pay', 'why': 'due'})
    # ...and every Codex is started listening for it (agenttools.codex_args - the card's harness and his own CLI alike)
    assert 'features.mcp_tool_list_changed=true' in agenttools.codex_args(5)


def test_a_cards_codex_is_handed_a_prefixed_tool_name_as_taskuary_lists_it_and_its_own_refusal_is_taskuarys(here):
    """Walk 28, A1: the card's model called `mcp__taskuary__calendar`, Codex answered its own bare "unsupported call", and the agent told the
    owner his calendar was not connected. The model's answer reaches Codex with the name as Taskuary lists it - even split across chunks -
    and a refusal Codex wrote goes back to the model as Taskuary's own: not done, and find_tools next."""
    import json
    from taskuary import agenttools
    sse = b'data: {"type":"response.output_item.done","item":{"type":"function_call","name":"mcp__taskuary__cal'
    rest = b'endar","arguments":"{\\"name\\":\\"mcp__taskuary__x\\"}"}}\n\ndata: {"name": "mcp__other__thing"}\n'
    got = b''.join(relay.named(iter([sse, rest])))
    assert b'"name":"calendar"' in got and b'mcp__other__thing' in got and b'\\"name\\":\\"mcp__taskuary__x\\"' in got, got
    body = json.dumps({'model': 'm', 'input': [{'type': 'function_call', 'call_id': 'c1', 'name': 'calendar', 'arguments': '{}'},
                                               {'type': 'function_call_output', 'call_id': 'c1', 'output': 'unsupported call: mcp__taskuary__calendar'}]})
    out, n, model = relay.masked(body.encode(), {})
    said = json.loads(out)['input'][1]['output']
    assert n and model == 'm' and said.startswith(agenttools.NOT_DONE) and 'unsupported' not in said
    # ...one of Taskuary's own is said as there, the call its own client did not pass on - never "no tool named calendar" (walk 29: "calendar tools are not connected")
    assert 'no tool named' not in said and "is Taskuary's tool" in said and 'listed' not in said and f'{agenttools.NEXT_STEP}find_tools {{"query": "calendar", "run": {{its arguments}}}} runs it now' in said, said
    body = body.replace('mcp__taskuary__calendar', 'not_a_tool')
    said = json.loads(relay.masked(body.encode(), {})[0])['input'][1]['output']
    assert 'no tool named' in said and f'{agenttools.NEXT_STEP}find_tools' in said, said
    assert relay.masked(b'{"input": [{"type": "message", "content": "hi"}]}', {})[1] == 0         # ...anything else goes as its own bytes


def test_a_streamed_answer_with_no_cost_said_is_priced_from_its_own_usage_and_one_nothing_prices_is_said_so(monkeypatch):
    """Walk 29, C: the card read "Spent $0.05" over 73 streamed calls - a stream carries no x-litellm-response-cost, so none was kept. Each is
    priced from the token counts its own last event states and its model's price as the gateway publishes it (/model/info, read once); a call
    nothing prices is kept as one, and the line never reads a part as the whole."""
    s = MemoryStore(); cid = _card(s)
    monkeypatch.setattr(relay.threading, 'Thread', lambda target, args, daemon: type('T', (), {'start': lambda self: target(*args)})())
    reads = []
    rows = [{'model_name': 'hydrogen', 'model_info': {'input_cost_per_token': 2e-06, 'cache_read_input_token_cost': 5e-07, 'output_cost_per_token': 1e-05}}]
    monkeypatch.setattr(llm, '_model_rows', lambda t, cfg, key: reads.append(t) or rows)
    llm._price_cache.pop(cid, None)
    done = {'type': 'response.completed', 'response': {'usage': {'input_tokens': 10_000, 'input_tokens_details': {'cached_tokens': 8_000}, 'output_tokens': 500}}}
    sse = [b'data: {"type":"response.output_text.delta","delta":"hi"}\n\n', b'data: ' + json.dumps(done).encode()[:40], json.dumps(done).encode()[40:] + b'\n\n']
    for _ in range(2): assert b''.join(relay.metered(s, cid, 'hydrogen', iter(sse))) == b''.join(sse)      # ...every byte goes as it came
    assert reads == ['hipaa_ai'], 'the price list is read once'
    assert llm.counted(s, cid).startswith('Spent $0.03 here since ')         # 2 x (2000*2e-6 + 8000*5e-7 + 500*1e-5) = 2 x 0.013
    # ...a model the gateway gives no price for is a call said as unpriced, beside what was
    list(relay.metered(s, cid, 'neon', iter(sse)))
    assert llm.counted(s, cid).startswith('Spent over $0.03 here since ') and llm.counted(s, cid).endswith('1 call came with no price')


def test_the_harness_shell_tool_says_which_shell_runs_its_commands():
    # walk 28, C: the card's agent ran `ls -la`, PowerShell refused it on three tasks - Codex's exec_command named no shell
    from unittest import mock
    from taskuary import relay
    body = json.dumps({'model': 'm', 'tools': [{'type': 'function', 'name': 'exec_command', 'description': 'Runs a command in a PTY.'},
                                               {'type': 'function', 'name': 'search_messages', 'description': 'Search mail.'}]}).encode()
    with mock.patch('sys.platform', 'win32'):
        out = json.loads(relay.masked(body, {})[0])
        again = json.loads(relay.masked(json.dumps(out).encode(), {})[0])
    ds = {t['name']: t['description'] for t in out['tools']}
    assert ds['exec_command'] == 'Runs a command in a PTY. Commands run in Windows PowerShell on Windows.' and ds['search_messages'] == 'Search mail.'
    assert again['tools'][0]['description'] == ds['exec_command'], 'said once, the same bytes every turn'


def test_every_act_that_raises_a_card_is_offered_on_every_road(monkeypatch):
    """Walk 10, 2026-11-23: on an AI card's harness propose and hand_over were deferred by a second table while another said they ride every
    turn - asked to post, the agent saw no tool that posts and said "I cannot publish directly". One table, CORE, on every road. The owner,
    2026-11-29 (progressive disclosure): the view and the cards whole, the hand-off and the browser one line each of find_tools'."""
    from taskuary import agenttools
    acts, lines = {'propose', 'ask_owner', 'show'}, {'hand_over', 'browser'}     # ...and the view AGENTS.md names
    assert acts <= set(agenttools.CORE)
    road = {t['name']: t['inputSchema'] for t in agenttools.listing()}
    assert acts <= set(road) and all(n in road['find_tools']['properties']['query']['description'].split("Taskuary's other tools: ")[1].split(', ') for n in lines)
    monkeypatch.setattr(agenttools, 'browsing', lambda store, tid: True)                    # ...and whole where the task has the browser
    assert acts | lines <= {t['name'] for t in agenttools.listing()}


def test_the_cards_models_are_in_codexs_own_catalogue_so_no_metadata_warning_fires(here, monkeypatch):
    "Codex runs a model it has no catalogue entry for on fallback metadata, and says so above every answer (the gateway walk, 2026-11-20)."
    tpl = {'slug': 'gpt-x', 'base_instructions': 'You are Codex, an agent based on GPT-6. Use apply_patch.', 'tool_mode': 'code_mode_only',
           'supports_search_tool': True, 'multi_agent_version': 'v2',
           'model_messages': {'instructions_template': 'You are Codex, an agent based on GPT-6. Hi.'},
           'service_tiers': [{'id': 'priority'}], 'available_access_programs': {'cyber': ['standard']}, 'context_window': 1}
    monkeypatch.setattr(harness, 'bundled', lambda cmd: tpl)
    s = MemoryStore(); cid = _card(s)
    prof = json.loads(agents.agent_row(s, f'card-{cid}')['Config'])
    home = harness.folder(cid) / 'codex'
    c = tomllib.loads((home / 'config.toml').read_text(encoding='utf-8'))
    assert c['model_catalog_json'] == str(home / 'models.json').replace(chr(92), '/')
    ms = json.loads((home / 'models.json').read_text(encoding='utf-8'))['models']
    assert [m['slug'] for m in ms] == ['hydrogen', 'neon']
    # ...each told the model it is, Codex's how-to kept (the HIPAA walk, 2026-11-23)
    assert [m['base_instructions'] for m in ms] == ['You are hydrogen, an agent running in Codex. Use apply_patch.',
                                                    'You are neon, an agent running in Codex. Use apply_patch.']
    assert ms[0]['model_messages']['instructions_template'] == 'You are hydrogen, an agent running in Codex. Hi.'
    assert all(m['tool_mode'] == 'direct' and m['supports_search_tool'] is False and m['service_tiers'] == [] and m['context_window'] == 1_000_000 for m in ms)
    assert prof['env']['CODEX_HOME'] == str(home)


def test_the_chip_names_the_card_as_he_knows_it_and_keeps_its_harness_apart(here):
    # the owner, 2026-11-24: "HIPAA AI · Codex · gemini-4-hy... - which one?" - the chip is the card and its model; the harness is kept apart
    from taskuary import general
    s = MemoryStore(); cid = _card(s)
    row = next(o for o in general.provider_options(s) if o['pick'] == f'connector:{cid}')
    assert (row['label'], row['model'], row['runs_on']) == ('HIPAA AI', 'hydrogen', 'Codex')


def test_the_card_names_its_harness_once(monkeypatch):
    "The design walk, 2026-11-20: 'Its agent runs on' was the picker's label, the box named the harness, and the line under it said both again."
    harness._TRIED.clear()
    monkeypatch.setattr(cliinstall, 'find', lambda n: '')
    monkeypatch.setattr(cliinstall, 'plan', lambda n, **k: [])
    s = MemoryStore(); cid = _card(s)
    for active in (1, 0):
        s.save_connector({'ConnectorId': cid, 'Active': active}, 't')
        said = harness.line(s, _row(s, cid))['line']
        assert 'runs on' not in said and not any(v in said for v in harness.LABEL.values()), said


def test_a_card_whose_harness_runs_here_takes_a_coding_level_and_says_so(here, monkeypatch):
    """The owner, 2026-11-23: the level picker read "HIPAA AI · Codex - not for coding" for a card whose agent runs on Codex. A card with a
    harness here does coding work on it - the level's coding run goes to that harness CLI; one with none says it has no shell."""
    from taskuary import brainroute
    s = MemoryStore(); cid = _card(s); p = f'connector:{cid}'
    assert next(b for b in brainroute.brains(s) if b['pick'] == p)['coding'] is True
    hands = lambda x: str(x or '').startswith('cli:')
    brainroute.save_by_level(s, {'hard': {'pick': p, 'model': 'neon'}})
    assert brainroute._level(s, 'coding', 'strong', None, None, hands, None) == ((f'cli:card-{cid}', 'neon'), '')
    assert brainroute._said(s, f'cli:card-{cid}') == 'HIPAA AI'
    monkeypatch.setattr(cliinstall, 'find', lambda n: '')          # no harness is on this computer: the card has no shell for coding
    assert next(b for b in brainroute.brains(s) if b['pick'] == p)['coding'] is False
    assert 'has no shell' in brainroute._level(s, 'coding', 'strong', None, None, hands, None)[1]


# THE RELAY KEEPS WHAT EACH CALL CAME BACK AS (walk 27): Codex says any 500 as "We're currently experiencing high demand", and the relay let an
# exception of its own out as a bare 500 - so a call it never sent read as a busy gateway, and a used-up budget as an error
class _Said:
    "The card's endpoint answering one status with its own body."
    def __init__(self, status, body=b''):
        self.status_code, self.content, self.headers, self.closed = status, body, {'Content-Type': 'application/json'}, False
    def iter_content(self, chunk_size=None): return iter([self.content])
    def close(self): self.closed = True


def _call(s, cid, answer, model='hydrogen'):
    "(status, the bytes handed back) of one harness call through the relay, its endpoint answering `answer` - a _Said, or what it raises."
    def endpoint(*a, **kw):
        if isinstance(answer, BaseException): raise answer
        return answer
    with mock.patch('requests.request', endpoint):
        st, _, it, close = relay.send(s, cid, 'POST', 'responses', '', {'authorization': 'Bearer x', 'content-type': 'application/json'},
                                      json.dumps({'model': model, 'input': 'Book the visit.'}).encode())
    try: return st, b''.join(it)
    finally: close()


def _down(e):
    from taskuary import general
    return general.provider_down(e)


def test_the_relay_keeps_each_calls_status_its_model_and_the_endpoints_own_reason(here):
    import time
    from taskuary import failures
    s = MemoryStore(); cid = _card(s); t0 = time.time()
    assert _call(s, cid, _Said(200, b'data: ok\n\n')) == (200, b'data: ok\n\n') and relay.failure(cid, t0) is None
    said = json.dumps({'error': {'message': '/responses: Invalid model name passed in model=gpt-x. Call `/v1/models` to view available models',
                                 'type': 'invalid_request_error', 'code': '400'}}).encode()
    assert _call(s, cid, _Said(400, said), model='gpt-x') == (400, said), 'the refusal goes back to the CLI as the very bytes it came as'
    last = relay.heard(cid)[-1]
    assert (last.model, last.status, last.path) == ('gpt-x', 400, 'responses')
    assert failures.refused(relay.failure(cid, t0)).startswith('HIPAA AI refused the request - it said: /responses: Invalid model name passed in model=gpt-x')
    assert _down(relay.failure(cid, t0)) == '', 'a refused request is said once, never tried again by itself'


@pytest.mark.parametrize('chunks, kind, words', [
    ([b'data: {"type":"response.created","response":{"error":null}}\n\n', None], llm.NoAnswer, 'the connection broke part-way'),
    ([b'data: {"type":"response.failed","response":{"error":{"code":"server_error","message":"upstream down"}}}\n\n'], llm.ProviderDown, 'upstream down'),
    ([b'event: error\ndata: {"type":"error","error":{"type":"rate_limit_error","message":"slow down"}}\n\n'], llm.QuotaSpent, ''),
    ([b'data: {"error":{"message":"this model takes no pictures","code":400}}\n\n'], RuntimeError, 'this model takes no pictures')])
def test_an_answer_that_broke_or_named_an_error_in_its_stream_is_a_call_that_failed(here, chunks, kind, words):
    """The loop review, 2026-12-29: a 200 whose stream then died, or carried the provider's error, was kept as a call that answered - so the turn it
    ended had no reason to give but the harness's own words. The next call that answers is again the last word."""
    import time, requests
    def body():
        for c in chunks:
            if c is None: raise requests.exceptions.ChunkedEncodingError('Response ended prematurely')
            yield c
    s = MemoryStore(); cid = _card(s); t0 = time.time(); r = _Said(200, b''); r.iter_content = lambda **k: body()
    try: _call(s, cid, r)
    except requests.RequestException: assert None in chunks
    e = relay.failure(cid, t0); assert type(e) is kind and words in str(e), repr(e)
    if kind is not llm.QuotaSpent: _call(s, cid, _Said(200, b'data: ok\n\n')); assert relay.failure(cid, t0) is None      # ...a quota rests the card, as its 429 does


def test_a_key_the_gateway_tells_no_total_shows_what_its_calls_were_said_to_cost(here, monkeypatch):
    """Walk 28: the gateway answers /key/info 403 to a virtual key, so the card showed no spend and a cap could still surprise him. The card
    then reads what each call's own answer said it cost (x-litellm-response-cost) - the relay's harness calls and the one-shot ones, as
    Taskuary kept them. No call is made for it."""
    import time
    from taskuary import llm
    s = MemoryStore(); cid = _card(s)
    paid = _Said(200, b'data: ok\n\n'); paid.headers = {**paid.headers, 'x-litellm-response-cost': '0.125'}
    for _ in range(2): _call(s, cid, paid)
    _call(s, cid, _Said(200, b'data: ok\n\n'))                     # ...a call that said no cost and no usage is one with no price (walk 29)
    until(lambda: json.loads(s.get_setting(llm.SPENT.format(cid)) or '{}').get('unpriced'), 2)    # ...priced behind the answer's end, on a thread of its own (relay.metered)
    s._exec("INSERT INTO brainroute (At, Job, Pick, Cost) VALUES (?, 'triage', ?, 0.01)", (time.strftime('%Y-%m-%d %H:%M:%S'), f'connector:{cid}'))
    refused = type('R', (), {'status_code': 403, 'text': '{"error": {"message": "Virtual key is not allowed to call this route"}}',
                             'json': lambda self: {'error': {}}})()
    monkeypatch.setattr(llm.requests, 'get', lambda *a, **k: refused)
    llm._read_spend(cid, 'hipaa_ai', {'base_url': 'https://gateway.example/v1'}, KEY, s)
    assert llm._spend_cache[cid][1] == f"Spent over $0.26 here since {time.strftime('%Y-%m-%d')} - 1 call came with no price", llm._spend_cache[cid]


def test_a_used_up_budget_is_said_as_that_the_card_rests_on_it_and_its_next_call_is_not_sent(here):
    import time
    from taskuary import brainroute
    s = MemoryStore(); cid = _card(s); t0 = time.time()
    spent = json.dumps({'error': {'message': 'Budget has been exceeded! Key=Northwind (sk-...0001) Current cost: 60.0, Max budget: 60.0',
                                  'type': 'budget_exceeded', 'param': None, 'code': '400'}}).encode()
    assert _call(s, cid, _Said(422, spent))[0] == 422
    e = relay.failure(cid, t0)
    assert isinstance(e, llm.BudgetSpent) and str(e) == llm.BUDGET_LINE.format(name='HIPAA AI')
    assert _down(e) == '', 'his to raise: never "high demand", never a try each hour'
    assert brainroute.spent(s, f'connector:{cid}') == str(e), 'the card reads spent, as a one-shot call leaves it (llm._Cooling)'
    st, back = _call(s, cid, AssertionError('a spent card is not asked'))
    assert st == 422 and llm.BUDGET_LINE.format(name='HIPAA AI') in back.decode()


def test_a_gateway_down_is_tried_again_and_the_relays_own_failure_is_never_a_bare_500(here):
    import time, requests
    from taskuary import general
    s = MemoryStore(); cid = _card(s); t0 = time.time()
    assert _call(s, cid, _Said(503, b'{"error": {"message": "upstream unavailable"}}'))[0] == 503
    assert isinstance(relay.failure(cid, t0), llm.ProviderDown) and _down(relay.failure(cid, t0)) == general.DOWN[2]
    # ...the walk's own shape: the socket under the call raised what no request library names - said in words, never let out as a 500
    st, back = _call(s, cid, RuntimeError("blocked outbound socket connection to ('2001:db8::1', 443, 0, 0)"))
    assert st == 502 and 'Taskuary could not send the call on' in json.loads(back)['error']['message']
    assert isinstance(relay.failure(cid, t0), llm.ProviderDown) and _down(relay.failure(cid, t0)) == general.DOWN[2]
    assert _call(s, cid, requests.ConnectionError('no route'))[0] == 502 and _down(relay.failure(cid, t0)) == general.DOWN[3]


# ── Codex waits at a card: our tools are called directly, never from a code cell that yields (locked rule 3) ─────────────────────────
# The owner's live app, 2026-12-02: his Codex asked from a code cell that answered "Script running" a second later, and its model wrote on and
# ended its turn under the waiting question. OpenAI's catalogue gives every model tool_mode "code_mode_only"; the catalogue Taskuary hands his
# Codex (harness.direct_catalog, on `codex exec` and over ACP alike - codex_args) makes each model call our tools directly.
CODE_CELL = {'slug': 'gpt-stand', 'display_name': 'gpt-stand', 'description': 'A stand-in model.', 'default_reasoning_level': 'low',
             'supported_reasoning_levels': [{'effort': 'low', 'description': 'low'}], 'shell_type': 'unified_exec', 'visibility': 'list',
             'supported_in_api': True, 'priority': 1, 'additional_speed_tiers': [], 'service_tiers': [], 'available_access_programs': {'cyber': []},
             'availability_nux': None, 'upgrade': None, 'model_messages': {'instructions_template': 'You are a stand-in model.'},
             'include_skills_usage_instructions': False, 'include_plugin_usage_instructions': False, 'include_apps_usage_instructions': False,
             'default_reasoning_summary': 'none', 'support_verbosity': False, 'default_verbosity': 'low', 'apply_patch_tool_type': 'freeform',
             'web_search_tool_type': 'text', 'truncation_policy': {'mode': 'tokens', 'limit': 10000}, 'supports_image_detail_original': False,
             'context_window': 100000, 'max_context_window': 100000, 'effective_context_window_percent': 95, 'experimental_supported_tools': [],
             'input_modalities': ['text'], 'supports_experimental_context': False, 'use_responses_lite': True,
             'supports_reasoning_effort_updates': False, 'node_repl_auto_review_required': False, 'node_repl_disabled': True,
             'multi_agent_version': None, 'tool_mode': 'code_mode_only', 'supports_search_tool': True}       # ...as OpenAI's catalogue gives each model


def _catalog_args() -> list:
    from taskuary import agenttools
    a, keys = agenttools.codex_args(5), ('model_catalog_json=',)
    return [x for i, x in enumerate(a) if str(x).startswith(keys) or i + 1 < len(a) and str(a[i + 1]).startswith(keys)]


def test_his_codex_is_handed_a_catalogue_where_every_model_calls_our_tools_directly(tmp_path, monkeypatch):
    from taskuary import agenttools
    from taskuary.climodels import codex_home
    monkeypatch.setenv('CODEX_HOME', str(tmp_path / '.codex'))     # ...its own: a catalogue left in the shared home is every later test's Codex
    codex_home().mkdir(parents=True, exist_ok=True)
    (codex_home() / 'models_cache.json').write_text(json.dumps({'models': [CODE_CELL, {**CODE_CELL, 'slug': 'gpt-other'}]}), encoding='utf-8')
    args = dict(x.split('=', 1) for x in _catalog_args()[1::2])
    assert set(args) == {'model_catalog_json'}, args
    f = json.loads(args['model_catalog_json'])
    ms = json.loads(open(f, encoding='utf-8').read())['models']
    assert [m['slug'] for m in ms] == ['gpt-stand', 'gpt-other'], 'his own models, every one'
    assert all(m['tool_mode'] == 'direct' and m['supports_search_tool'] is False and m['use_responses_lite'] is False for m in ms), ms
    assert all(m['priority'] == 1 for m in ms), 'the rest of each entry as his Codex keeps it'
    assert agents.codex_acp_config(agenttools.codex_args(5))['model_catalog_json'] == f, 'over ACP the same catalogue (CODEX_CONFIG)'


_SLOW_MCP = '''import sys, json, time
def send(o): sys.stdout.write(json.dumps(o) + "\\n"); sys.stdout.flush()
for line in sys.stdin:
    m = json.loads(line); i, meth = m.get("id"), m.get("method")
    if meth == "initialize": send({"jsonrpc": "2.0", "id": i, "result": {"protocolVersion": m["params"].get("protocolVersion", "2025-06-18"),
                                   "capabilities": {"tools": {}}, "serverInfo": {"name": "taskuary", "version": "1"}}})
    elif meth == "tools/list": send({"jsonrpc": "2.0", "id": i, "result": {"tools": [{"name": "ask_owner", "description": "a card",
                                     "inputSchema": {"type": "object", "properties": {}}}]}})
    elif meth == "tools/call":
        time.sleep(5)        # the sleep is the point: his press comes 5s later, past the code cell's 1s yield
        send({"jsonrpc": "2.0", "id": i, "result": {"content": [{"type": "text", "text": "He answered: Thursday at ten."}]}})
    elif i is not None: send({"jsonrpc": "2.0", "id": i, "result": {}})
'''


@pytest.mark.skipif(not __import__('shutil').which('codex'), reason='the real Codex CLI is not on this machine')
def test_the_real_codex_waits_at_a_call_held_at_his_card_and_is_handed_his_answer(tmp_path):
    """On the real Codex binary, on OpenAI's own provider pointed at a stand-in endpoint that refuses what OpenAI's API refuses (a function
    `web.run`, walk 7), and a stand-in Taskuary whose ask_owner answers 5s later (his press). The model calls it the way its catalogue lets it:
    from a code cell that yields after 1s, or directly. It must be handed his answer - never "Script running", never a refused turn."""
    import os, re, shutil, subprocess, sys, threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from taskuary.climodels import codex_home
    got = []
    def sse(item):
        ev = [{'type': 'response.created', 'response': {'id': 'r'}}, {'type': 'response.output_item.done', 'item': item},
              {'type': 'response.completed', 'response': {'id': 'r', 'usage': {'input_tokens': 1, 'output_tokens': 1, 'total_tokens': 2}}}]
        return ''.join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in ev).encode()
    class Model(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_GET(self): self.send_response(404); self.end_headers()
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers.get('content-length') or 0))); got.append(body)
            if re.search(r'"type": "namespace", "name": "web", [^]]*"name": "run"', json.dumps(body)):        # ...as OpenAI's API answers it
                out = json.dumps({'error': {'type': 'invalid_request_error', 'param': 'tools', 'message': "Invalid Value: 'tools'. Function "
                                            "'web.run' is reserved for use by this model and must match the configured schema."}}).encode()
                self.send_response(400); self.send_header('content-type', 'application/json'); self.send_header('content-length', str(len(out)))
                self.end_headers(); self.wfile.write(out); return
            if len(got) > 1: item = {'type': 'message', 'role': 'assistant', 'id': 'm2', 'content': [{'type': 'output_text', 'text': 'Done.'}]}
            elif '"mcp__taskuary"' in json.dumps(body):          # ...ours listed as functions: called directly
                item = {'type': 'function_call', 'id': 'f1', 'call_id': 'c1', 'namespace': 'mcp__taskuary', 'name': 'ask_owner', 'arguments': '{}'}
            else: item = {'type': 'custom_tool_call', 'id': 't1', 'call_id': 'c1', 'name': 'exec',
                          'input': '// @exec: {"yield_time_ms": 1000}\ntext(await tools.mcp__taskuary__ask_owner({}))\n'}
            out = sse(item)
            self.send_response(200); self.send_header('content-type', 'text/event-stream'); self.send_header('content-length', str(len(out)))
            self.end_headers(); self.wfile.write(out)
    srv = ThreadingHTTPServer(('127.0.0.1', 0), Model); threading.Thread(target=srv.serve_forever, daemon=True).start()
    home = codex_home(); home.mkdir(parents=True, exist_ok=True)
    (home / 'models_cache.json').write_text(json.dumps({'models': [CODE_CELL]}), encoding='utf-8')       # ...OpenAI's, as his Codex keeps it
    (tmp_path / 'mcp.py').write_text(_SLOW_MCP, encoding='utf-8')
    fwd = lambda p: str(p).replace(chr(92), '/')
    (home / 'config.toml').write_text(f'''model = "gpt-stand"
openai_base_url = "http://127.0.0.1:{srv.server_port}/v1"
forced_login_method = "api"
model_catalog_json = "{fwd(home / 'models_cache.json')}"
check_for_update_on_startup = false
[mcp_servers.taskuary]
command = "{fwd(sys.executable)}"
args = ["-I", "{fwd(tmp_path / 'mcp.py')}"]
tool_timeout_sec = 604800
default_tools_approval_mode = "approve"
''', encoding='utf-8')
    try:
        r = subprocess.run([shutil.which('codex'), 'exec', '--skip-git-repo-check', *_catalog_args(), 'hi'], capture_output=True, timeout=120,
                       env={**os.environ, 'CODEX_HOME': str(home), 'OPENAI_API_KEY': 'x'}, stdin=subprocess.DEVNULL, cwd=tmp_path)
    finally: srv.shutdown()
    handed =[json.dumps(x.get('output')) for b in got[1:] for x in b.get('input', []) if isinstance(x, dict) and str(x.get('type', '')).endswith('_output')]
    assert handed and 'Script running' not in ' '.join(handed), f'the model was handed a yielding cell, not his answer: {handed} {r.stderr[-600:]!r}'
    assert any('Thursday at ten' in h for h in handed), handed


def test_the_clocks_look_reads_the_cards_once_a_pass_whatever_their_number(here, monkeypatch):
    # every 5 s each card's own check read every card again: a third of a quiet copy's server time (2026-12-09)
    s = MemoryStore()
    for n in range(5): _card(s, strong='' if n else 'neon')
    monkeypatch.setattr(harness, 'look_soon', lambda *a: None)
    reads, real = [], s.list_connectors
    monkeypatch.setattr(s, 'list_connectors', lambda *a, **k: reads.append(1) or real(*a, **k))
    harness.look_all_soon(s)
    assert len(reads) == 1, f'{len(reads)} reads of the cards for one look'



def test_a_long_chat_is_compacted_at_a_fixed_size_on_every_codex_card():
    "Told a 1M window (a card with none set), Codex compacted only near 900k tokens: every step of a long task re-sent the whole chat."
    for w in (0, None, 400_000):
        c = tomllib.loads(harness.codex_config(1, 'AI', 'https://gateway.example/v1', 'hydrogen', w))
        assert c['model_auto_compact_token_limit'] == harness.COMPACT_AT == 200_000


def test_each_call_is_kept_by_its_gateways_own_id_with_the_task_whose_conversation_made_it(here):
    """The owner, 2026-12-24: "add the call id in the report problem so i can match that up to our gateway". A harness serves many tasks on one card and
    names its conversation on each request; the id the gateway answers with (x-litellm-call-id) is kept with that conversation's task, a refused call's too."""
    from taskuary import gate
    s = MemoryStore(); cid = _card(s); a, b = (s.create_task({'Title': t, 'Kind': 'general', 'Status': 'open'}, 'owner') for t in ('Read the ledger', 'Pay the invoice'))
    gate.answerer({'store': s, 'task_id': a, 'sid': 'conv-a'}); gate.answerer({'store': s, 'task_id': b, 'sid': 'conv-b'})
    def ask(i, status=200, headers=None, body=b'{"model": "neon"}'):
        r = _Said(status, b'data: ok\n\n' if status < 400 else b'{"error": {"message": "no"}}'); r.headers = {**r.headers, 'x-litellm-call-id': i}
        with mock.patch('requests.request', return_value=r):
            _, _, it, close = relay.send(s, cid, 'POST', 'responses', '', {'content-type': 'application/json', **(headers or {})}, body); list(it); close()
    ask('id-1', headers={'session_id': 'conv-a'}); ask('id-2', 500, body=b'{"model": "neon", "prompt_cache_key": "conv-b"}'); ask('id-3', headers={'session_id': 'someone'})
    got = lambda t: [(r['CallId'], r['Status'], r['Model'], r['Pick']) for r in s.gateway_calls(t)]
    assert got(a) == [('id-1', 200, 'neon', f'connector:{cid}')] and got(b) == [('id-2', 500, 'neon', f'connector:{cid}')]
    assert [(r['CallId'], r['TaskId']) for r in s.gateway_calls()] == [('id-1', a), ('id-2', b), ('id-3', None)], "one naming no conversation we run is nobody's, never guessed"
