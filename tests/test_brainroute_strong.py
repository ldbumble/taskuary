"""The strong gear: hard work's model, set by the owner on the Hard row under AI routing, blank by default - and blank means no
strong model. Nothing is guessed from a model's name (setup never assumes an AI)."""
import json
from unittest import mock

from taskuary import agents, aidefaults, brainroute, cli_connections, config, llm
from taskuary.store import MemoryStore


def _cli_store(**gears):
    s = MemoryStore()
    s.upsert_agent('claude', 'coding', 'cli', json.dumps({'cmd': 'claude', **gears}))
    return s


def _ran(s, gear, model=None):
    with mock.patch.object(config, 'load', return_value={}): brain = llm.make_cli_llm(s, 'claude', model, gear=gear)
    # the config is pinned: a CLI connection another test left in the loaded config outranked this store's gears in a shared run
    with mock.patch.object(agents, 'run_cli', return_value=('ok', 'sid', '')) as run, mock.patch.object(config, 'load', return_value={}): brain('sys', 'user')
    return run.call_args.args[0].get('model')


def test_the_strong_gear_runs_the_strong_model():
    s = _cli_store(model='sonnet', light_model='haiku', strong_model='opus@high')
    assert (_ran(s, 'light'), _ran(s, 'main'), _ran(s, 'strong')) == ('haiku', 'sonnet', 'opus@high')
    assert _ran(s, 'strong', model='sonnet') == 'sonnet'                 # an explicit per-job model still outranks a gear


def test_a_blank_strong_gear_is_no_strong_tier_and_never_the_light_one():
    s = _cli_store(model='sonnet', light_model='haiku')
    assert _ran(s, 'strong') == 'sonnet'
    # ...and nothing is read off a name: with no Hard row, a CLI has no strong model of its own
    assert brainroute.strong_of(s, 'cli:claude', {'cli_connections': {'claude': {'cmd': 'claude', 'model': 'sonnet'}}}) == ''


def test_hard_work_s_model_is_the_hard_row_on_that_ai_and_no_other():
    "One place for hard work's model (the owner, 2026-12-02): the Hard row under AI routing - another AI has no strong model by it."
    s = MemoryStore()
    cid = s.get_connector_by_type('anthropic')['ConnectorId']
    s.save_connector({'ConnectorId': cid, 'Secret': 'sk-test-0123456789', 'Active': 1, 'ConfigJson': json.dumps({'model': 'x-core'})}, 'owner')
    brainroute.save_by_level(s, {'hard': {'pick': f'connector:{cid}', 'model': 'x-deep'}})
    assert brainroute.strong_of(s, f'connector:{cid}') == 'x-deep' and brainroute.strong_of(s, 'cli:claude') == ''


def test_no_job_has_a_strong_model_box_of_its_own():
    s = _cli_store(); s.set_setting('triage_ai', 'cli:claude', 'owner')
    cfg = {'cli_connections': {'claude': {'cmd': 'claude'}}}
    with mock.patch('taskuary.agents.runs_here', lambda profile: True):
        assert 'strong_model' not in aidefaults.resolve(s, cfg, 'triage_ai')
    import inspect
    assert 'strong' not in inspect.signature(aidefaults.apply).parameters


def test_a_strong_model_he_saved_on_a_brain_moves_to_the_hard_row_once():
    "Existing installs: his saved strong model is the Hard row now - the agents' own brain's first - and is taken off every brain, logged."
    from taskuary import firstrun
    s = MemoryStore()
    a, b = (s.get_connector_by_type(t)['ConnectorId'] for t in ('openai', 'anthropic'))
    for cid, m in ((a, 'x-deep'), (b, 'y-deep')):
        s.save_connector({'ConnectorId': cid, 'Secret': 'sk-test-0123456789', 'Active': 1,
                          'ConfigJson': json.dumps({'model': 'x-core', 'strong_model': m})}, 'owner')
    cfg = {'cli_connections': {'claude': {'cmd': 'claude', 'strong_model': 'z-deep'}}}
    with mock.patch('taskuary.agents.resolve_brain', return_value=f'connector:{b}'), \
         mock.patch.object(config, 'save'), mock.patch.object(cli_connections, 'sync'):
        assert firstrun.strong_to_hard(s, cfg) == {'pick': f'connector:{b}', 'model': 'y-deep'}
    assert brainroute.by_level(s)['hard'] == {'pick': f'connector:{b}', 'model': 'y-deep'}
    assert not any(json.loads(s.get_connector(c)['ConfigJson']).get('strong_model') for c in (a, b))
    assert 'strong_model' not in cfg['cli_connections']['claude']
    assert len([r for r in s.list_audit('setting', 0, 50) if r['Action'] == 'strong_to_hard']) == 3
    assert firstrun.strong_to_hard(s, cfg) == {}, 'once: nothing is left to move'


def test_the_hard_row_he_set_wins_over_a_saved_strong_model():
    from taskuary import firstrun
    s = MemoryStore(); cid = s.get_connector_by_type('openai')['ConnectorId']
    s.save_connector({'ConnectorId': cid, 'Secret': 'sk-test-0123456789', 'Active': 1, 'ConfigJson': json.dumps({'strong_model': 'x-deep'})}, 'owner')
    brainroute.save_by_level(s, {'hard': {'pick': 'cli:claude', 'model': 'q-deep'}})
    assert firstrun.strong_to_hard(s, {}) == {} and brainroute.by_level(s)['hard']['model'] == 'q-deep'
    assert not json.loads(s.get_connector(cid)['ConfigJson']).get('strong_model')


def test_the_provider_list_is_kept_read_on_the_clock_and_fails_soft():
    s = MemoryStore()
    cid = s.get_connector_by_type('openai')['ConnectorId']
    s.save_connector({'ConnectorId': cid, 'Secret': 'sk-test-0123456789', 'Active': 1}, 'owner')
    llm._models_cache.pop(cid, None)
    with mock.patch.object(llm, 'list_models', return_value=['m-small', 'm-large']) as listed:
        assert llm.connector_models(s, cid)['models'] == [] and listed.call_count == 0, 'a read asks the provider nothing'
        llm.refresh_models(s, cid)                     # ...the kept lists' clock does
        assert llm.connector_models(s, cid) == {'models': ['m-small', 'm-large']}
        assert llm.connector_models(s, cid) == {'models': ['m-small', 'm-large']} and listed.call_count == 1
    llm._models_cache.pop(cid, None)
    with mock.patch.object(llm, 'list_models', side_effect=RuntimeError('openai answered 401')):
        llm.refresh_models(s, cid)
        assert llm.connector_models(s, cid)['models'] == [] and '401' in llm.connector_models(s, cid)['error']
    assert llm.connector_models(s, s.get_connector_by_type('github')['ConnectorId'] if s.get_connector_by_type('github') else 99999) is None


def test_an_api_card_s_light_gear_thinks_little():
    # a gateway's Flash, thinking as it would, took up to 169 s to sort one mail (the owner, 2026-11-20: "it can't be 169 seconds")
    s = MemoryStore()
    cid = s.get_connector_by_type('anthropic')['ConnectorId']
    s.save_connector({'ConnectorId': cid, 'Secret': 'sk-test-0123456789', 'Active': 1,
                      'ConfigJson': json.dumps({'model': 'claude-sonnet-5', 'light_model': 'claude-haiku-5'})}, 'owner')
    s.set_setting('ai_route_mode', 'fixed', 'owner')
    seen = []
    with mock.patch.object(llm, 'make_llm', lambda t, conf, key: seen.append(conf['model']) or (lambda *a, **k: 'ok')):
        llm.build_llm(s, pick=f'connector:{cid}', gear='light', job='triage')
    assert seen == ['claude-haiku-5@low']


def test_migration_never_selects_an_unrelated_connector_or_overwrites_owner_defaults():
    from taskuary import firstrun
    for owner in (True, False):
        s = MemoryStore()
        cid = s.get_connector_by_type('openai')['ConnectorId']
        s.save_connector({'ConnectorId': cid, 'Secret': 'test', 'Active': 1,
                          'ConfigJson': json.dumps({'strong_model': 'unrelated'})}, 'owner')
        if owner:
            brainroute.save_by_level(s, {'hard': {'backups': ['cli:claude']}})
        pick = f'connector:{cid}' if owner else 'cli:codex'
        with mock.patch('taskuary.agents.resolve_brain', return_value=pick):
            assert firstrun.strong_to_hard(s, {}) == {}
        assert brainroute.by_level(s) == {}
        if owner: assert brainroute._levels(s)['hard']['backups'] == ['cli:claude']
