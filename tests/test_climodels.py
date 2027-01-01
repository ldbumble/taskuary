"""Model picks come from the CLI's own files: codex's models_cache.json and config.toml."""
import json, os, tempfile, unittest
from pathlib import Path
from unittest import mock
from taskuary import climodels, clis, llm
from taskuary.store import MemoryStore

CACHE = {'models': [
    {'slug': 'gpt-5.6-sol', 'display_name': 'GPT-5.6-Sol', 'description': 'Latest frontier agentic coding model.', 'priority': 1, 'visibility': 'list',
     'default_reasoning_level': 'low', 'supported_reasoning_levels': [{'effort': 'low'}, {'effort': 'medium'}, {'effort': 'high'}, {'effort': 'xhigh'}]},
    {'slug': 'gpt-reserve', 'display_name': 'GPT-Reserve', 'priority': 2, 'visibility': 'hide', 'supported_reasoning_levels': [{'effort': 'high'}]},
    {'slug': 'gpt-5.4-mini', 'display_name': 'GPT-5.4-Mini', 'priority': 5, 'visibility': 'list', 'default_reasoning_level': 'medium',
     'supported_reasoning_levels': [{'effort': 'low'}, {'effort': 'medium'}]}]}


class CatalogTests(unittest.TestCase):
    def test_codex_models_are_read_off_its_cache_visible_ones_by_priority(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, 'models_cache.json').write_text(json.dumps(CACHE), encoding='utf-8')
            Path(d, 'config.toml').write_text('model = "gpt-5.6-sol"\nmodel_reasoning_effort = "high"\n', encoding='utf-8')
            with mock.patch.dict('os.environ', {'CODEX_HOME': d}):
                cat = climodels.catalog('codex')
        self.assertEqual([m['id'] for m in cat['models']], ['gpt-5.6-sol', 'gpt-5.4-mini'])           # hidden ones stay hidden
        self.assertEqual(cat['models'][0]['efforts'], ['low', 'medium', 'high', 'xhigh']); self.assertEqual(cat['models'][0]['default_effort'], 'low')
        self.assertEqual(cat['current'], {'model': 'gpt-5.6-sol', 'effort': 'high'}); self.assertIn('models_cache', cat['source'])
        self.assertEqual(cat['choices'], ['gpt-5.6-sol', 'gpt-5.4-mini'])

    def test_no_cache_falls_back_to_the_stable_aliases(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict('os.environ', {'CODEX_HOME': d, 'CLAUDE_CONFIG_DIR': d}):
            cat = climodels.catalog('codex')
            claude = climodels.catalog('claude')
        self.assertEqual(cat['source'], 'built-in'); self.assertTrue(cat['models'])
        # a machine where claude has never run still offers something that works: the aliases
        self.assertEqual(claude['choices'], ['opus', 'sonnet', 'haiku']); self.assertEqual(claude['source'], 'built-in')
        self.assertEqual(climodels.split_pick('gpt-5.4-mini@low'), ('gpt-5.4-mini', 'low')); self.assertEqual(climodels.split_pick('opus'), ('opus', ''))

    def test_claude_models_are_read_off_its_own_catalog_newest_fetch_wins(self):
        old = {'fetchedAt': 100, 'catalog': {'config': {'models': [{'id': 'claude-was-current', 'name': 'Was Current'}]}}}
        new = {'fetchedAt': 200, 'catalog': {'config': {'models': [
            {'id': 'claude-opus-5', 'name': 'Opus 5', 'description': 'For complex tasks',
             'thinking': {'effort_options': [{'id': 'low'}, {'id': 'max'}]}},
            {'id': 'claude-sonnet-5', 'name': 'Sonnet 5'}]}}}
        with tempfile.TemporaryDirectory() as d:
            cache = Path(d, 'cache', 'model-catalog'); cache.mkdir(parents=True)
            # sorted() puts the stale file last: the newest fetchedAt has to win on its own merit
            Path(cache, 'zzz-old-cc.json').write_text(json.dumps(old), encoding='utf-8')
            Path(cache, 'aaa-new-cc.json').write_text(json.dumps(new), encoding='utf-8')
            Path(d, '.claude.json').write_text(json.dumps(
                {'additionalModelOptionsCache': [{'value': 'claude-opus-5[1m]', 'label': 'Opus', 'description': '1M context'}]}), encoding='utf-8')
            with mock.patch.dict('os.environ', {'CLAUDE_CONFIG_DIR': d}):
                cat = climodels.catalog('claude')
        # the account's granted extras ride along with the catalog, and the friendly name is the label
        self.assertEqual(cat['choices'], ['claude-opus-5', 'claude-sonnet-5', 'claude-opus-5[1m]'])
        self.assertEqual(cat['models'][0]['label'], 'Opus 5'); self.assertEqual(cat['source'], 'claude model catalog')
        # claude's own levels, as its catalog lists them - Claude Code takes `--effort <level>` (effort_args)
        self.assertEqual(cat['models'][0]['efforts'], ['low', 'max']); self.assertEqual(cat['models'][1]['efforts'], [])

    def test_an_unreadable_claude_catalog_does_not_take_the_picker_down(self):
        with tempfile.TemporaryDirectory() as d:
            cache = Path(d, 'cache', 'model-catalog'); cache.mkdir(parents=True)
            Path(cache, 'broken-cc.json').write_bytes(b'{not json at all')
            with mock.patch.dict('os.environ', {'CLAUDE_CONFIG_DIR': d}):
                self.assertEqual(climodels.catalog('claude')['choices'], ['opus', 'sonnet', 'haiku'])

    def _parses(self): return mock.patch.object(climodels.json, 'loads', wraps=json.loads)

    def _touch(self, p, data):
        # a rewrite inside one clock tick can keep its mtime, so step it the way a later write would
        st = p.stat(); p.write_text(json.dumps(data), encoding='utf-8'); os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns + 10**9))

    def test_codex_catalog_is_parsed_once_until_its_file_changes(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict('os.environ', {'CODEX_HOME': d}):
            p = Path(d, 'models_cache.json'); p.write_text(json.dumps(CACHE), encoding='utf-8')
            with self._parses() as loads:
                a, b = climodels.catalog('codex'), climodels.catalog('codex')
            self.assertEqual(loads.call_count, 1); self.assertEqual(a, b)
            a['models'].clear()                                        # what a caller does to its copy reaches no one else
            self.assertEqual(climodels.catalog('codex')['choices'], ['gpt-5.6-sol', 'gpt-5.4-mini'])
            self._touch(p, {'models': [{'slug': 'gpt-6', 'priority': 1}]})
            with self._parses() as loads: self.assertEqual(climodels.catalog('codex')['choices'], ['gpt-6'])
            self.assertEqual(loads.call_count, 1)

    def test_claude_catalog_is_parsed_once_per_file_and_sees_a_new_file(self):
        cat = lambda when, *ids: {'fetchedAt': when, 'catalog': {'config': {'models': [{'id': i} for i in ids]}}}
        with tempfile.TemporaryDirectory() as d, mock.patch.dict('os.environ', {'CLAUDE_CONFIG_DIR': d}):
            cache = Path(d, 'cache', 'model-catalog'); cache.mkdir(parents=True)
            Path(d, '.claude.json').write_text('{}', encoding='utf-8')
            p = Path(cache, 'a-cc.json'); p.write_text(json.dumps(cat(100, 'claude-opus-5')), encoding='utf-8')
            with self._parses() as loads:
                self.assertEqual(climodels.catalog('claude')['choices'], ['claude-opus-5'])
                self.assertEqual(climodels.catalog('claude')['choices'], ['claude-opus-5'])
            self.assertEqual(loads.call_count, 2)                      # the catalog and .claude.json, once each
            Path(cache, 'b-cc.json').write_text(json.dumps(cat(200, 'claude-sonnet-5')), encoding='utf-8')
            with self._parses() as loads: self.assertEqual(climodels.catalog('claude')['choices'], ['claude-sonnet-5'])
            self.assertEqual(loads.call_count, 1)                      # only the new file
            self._touch(p, cat(300, 'claude-fable-1'))
            with self._parses() as loads: self.assertEqual(climodels.catalog('claude')['choices'], ['claude-fable-1'])
            self.assertEqual(loads.call_count, 1)

    def test_one_page_read_looks_at_a_clis_files_once_however_many_ask(self):
        # the shape: one agents read asks each CLI's catalog per profile, per connection and per choice - every ask listed the files again
        from taskuary import readonce
        cat = {'fetchedAt': 100, 'catalog': {'config': {'models': [{'id': 'claude-opus-5'}]}}}
        with tempfile.TemporaryDirectory() as d, mock.patch.dict('os.environ', {'CLAUDE_CONFIG_DIR': d, 'CODEX_HOME': d}):
            cache = Path(d, 'cache', 'model-catalog'); cache.mkdir(parents=True)
            Path(cache, 'a-cc.json').write_text(json.dumps(cat), encoding='utf-8')
            Path(d, 'models_cache.json').write_text(json.dumps(CACHE), encoding='utf-8')
            with mock.patch.object(climodels, 'claude_models', wraps=climodels.claude_models) as claude,                  mock.patch.object(climodels, 'codex_models', wraps=climodels.codex_models) as codex, readonce.once():
                got = [climodels.catalog(c) for c in ('claude', 'codex', 'claude', 'claude', 'codex')]
                got[0]['models'].clear(); got[0]['choices'].clear()        # what a caller does to its copy reaches no one else
                self.assertEqual(climodels.catalog('claude')['choices'], ['claude-opus-5'])
                self.assertEqual(climodels.catalog('codex')['choices'], ['gpt-5.6-sol', 'gpt-5.4-mini'])
            self.assertEqual((claude.call_count, codex.call_count), (1, 1))
            # ...and the next page read looks again: a model change shows without a restart
            Path(cache, 'b-cc.json').write_text(json.dumps({**cat, 'fetchedAt': 200, 'catalog': {'config': {'models': [{'id': 'claude-sonnet-5'}]}}}), encoding='utf-8')
            with readonce.once(): self.assertEqual(climodels.catalog('claude')['choices'], ['claude-sonnet-5'])

    def test_the_agents_read_is_one_page_read(self):
        from taskuary import server
        asked = []
        with mock.patch.object(server, 'store', MemoryStore()),              mock.patch.object(server, 'cfg', {**server.cfg, 'cli_connections': {'claude': {'cmd': 'claude'}, 'codex': {'cmd': 'codex'}, 'claude-b': {'cmd': 'claude'}}}),              mock.patch.object(climodels, '_catalog', side_effect=lambda cli: (asked.append(cli), {'models': [], 'current': {}, 'source': 'built-in', 'choices': []})[1]):
            got = server.agents()
        self.assertEqual(set(got['brain_models']), {'claude', 'codex', 'claude-b'})
        self.assertGreaterEqual(asked.count('claude'), 1)
        self.assertEqual(len(asked), len(set(asked)), f'one agents read made a catalog more than once: {asked}')

    def test_copilot_models_come_from_the_installed_sdks_visible_choices(self):
        declaration = ('export declare const HELP_VISIBLE_MODELS: '
                       '("gpt-5.4" | "claude-sonnet-4.6" | "gpt-5.4")[];')
        got = climodels.parse_copilot_models(declaration)
        self.assertEqual([m['id'] for m in got], ['auto', 'gpt-5.4', 'claude-sonnet-4.6'])

    def test_devin_catalog_uses_model_families_not_hundreds_of_reasoning_variants(self):
        listing = """Available models (2 families)

Claude Opus 5 (claude-opus-5)
  aliases: opus
  claude-opus-5-low     Claude Opus 5 Low
GPT-5.6 Sol (gpt-5.6-sol)
  gpt-5-6-sol-medium    GPT-5.6 Sol Medium
"""
        got = climodels.parse_devin_models(listing)
        self.assertEqual([(m['id'], m['label']) for m in got],
                         [('claude-opus-5', 'Claude Opus 5'), ('gpt-5.6-sol', 'GPT-5.6 Sol')])

    def test_grok_offers_what_its_own_account_lists_a_beta_included(self):
        """The owner, 2027-01-01: "i only seer grok 4.6 in the drop down" - the account had 4.7. Read from what Grok keeps of it, with its own efforts."""
        import tempfile
        from taskuary import sandbox
        level = lambda *v: [{'id': x, 'value': x} for x in v]
        kept = {'models': {'grok-5-beta': {'info': {'name': 'Grok 5 Beta', 'hidden': False, 'reasoning_effort': 'high', 'reasoning_efforts': level('high', 'low')}},
                           'grok-inner': {'info': {'name': 'Inner', 'hidden': True}}, 'grok-4.5': {'info': {'name': 'Grok 4.5'}}}}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(sandbox, 'own_home', lambda c: True), mock.patch.object(sandbox, 'agent_home', lambda: Path(d)):
            self.assertEqual(climodels.catalog('grok')['choices'], ['grok-4.6', 'grok-4.5'], 'the built-in list until it has signed in')
            (Path(d) / 'grok').mkdir(); (Path(d) / 'grok' / 'models_cache.json').write_text(json.dumps(kept), encoding='utf-8')
            got = climodels.catalog('grok')['models']
        self.assertEqual([(m['id'], m['label'], m['efforts']) for m in got], [('grok-5-beta', 'Grok 5 Beta', ['low', 'high']), ('grok-4.5', 'Grok 4.5', [])])

    def test_copilot_and_devin_are_real_model_catalogues_not_empty_placeholders(self):
        with mock.patch.object(climodels, 'copilot_models', return_value=climodels._items(['auto', 'gpt-5.4'])), \
             mock.patch.object(climodels, 'devin_models', return_value=climodels.parse_devin_models('SWE-2 (swe-2)')):
            self.assertEqual(climodels.catalog('copilot')['choices'], ['auto', 'gpt-5.4'])
            self.assertEqual(climodels.catalog('devin')['choices'], ['swe-2'])

    def test_every_shipped_cli_has_a_provider_specific_model_picker(self):
        with mock.patch.object(climodels, 'devin_models', return_value=climodels._items(['adaptive'])), \
             mock.patch.object(climodels, 'copilot_models', return_value=climodels._items(['auto'])):
            missing = [row['name'] for row in clis.KNOWN if not climodels.catalog(row['name'])['choices']]
        self.assertEqual(missing, [])

    def test_chinese_cli_fallbacks_use_their_own_identifier_formats(self):
        with mock.patch.object(climodels, '_configured_models', return_value=([], {}, '')):
            self.assertEqual(climodels.catalog('qwen')['choices'], ['coder-model'])
            self.assertIn('kimi-code/kimi-for-coding', climodels.catalog('kimi')['choices'])
        self.assertIn('deepseek/deepseek-v4-pro', climodels.catalog('opencode')['choices'])
        self.assertIn('minimax/MiniMax-M3', climodels.catalog('opencode')['choices'])
        for name in ('qwen', 'kimi', 'opencode'):
            for model in climodels.STATIC[name]:
                self.assertTrue(model['id'])
                self.assertEqual(model['efforts'], [])  # do not send Codex's -c to another CLI

    def test_qwen_picker_reads_the_active_protocols_configured_ids(self):
        data = {'security': {'auth': {'selectedType': 'openai'}},
                'model': {'name': 'local-coder'}, 'modelProviders': {
                    'openai': [{'id': 'local-coder', 'name': 'Local coder', 'apiKey': 'private-key'}],
                    'anthropic': [{'id': 'different-provider-model'}]}}
        with tempfile.TemporaryDirectory() as d, mock.patch.dict('os.environ', {'QWEN_HOME': d}):
            Path(d, 'settings.json').write_text(json.dumps(data), encoding='utf-8')
            cat = climodels.catalog('qwen')
        self.assertEqual(cat['choices'], ['local-coder'])
        self.assertEqual(cat['current'], {'model': 'local-coder'})
        self.assertEqual(cat['models'][0]['label'], 'Local coder')
        self.assertNotIn('private-key', json.dumps(cat))

    def test_qwen_oauth_does_not_offer_ids_from_an_old_api_configuration(self):
        data = {'security': {'auth': {'selectedType': 'qwen-oauth'}}, 'model': {'name': 'old-api-model'}}
        with tempfile.TemporaryDirectory() as d, mock.patch.dict('os.environ', {'QWEN_HOME': d}):
            Path(d, 'settings.json').write_text(json.dumps(data), encoding='utf-8')
            self.assertEqual(climodels.catalog('qwen')['choices'], ['coder-model'])

    def test_kimi_picker_uses_aliases_and_updates_after_login_without_restart(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict('os.environ', {'KIMI_CODE_HOME': d}):
            self.assertIn('kimi-code/k3', climodels.catalog('kimi')['choices'])
            Path(d, 'config.toml').write_text(
                'default_model = "my-coder"\n[models.my-coder]\nprovider = "local"\n'
                'model = "raw-api-id"\ndisplay_name = "My coder"\n'
                '[providers.local]\napi_key = "private-key"\n', encoding='utf-8')
            cat = climodels.catalog('kimi')
        self.assertEqual(cat['choices'], ['my-coder'])
        self.assertEqual(cat['current'], {'model': 'my-coder'})
        self.assertNotIn('raw-api-id', json.dumps(cat))
        self.assertNotIn('private-key', json.dumps(cat))

    def test_unreadable_or_malformed_cli_config_keeps_documented_fallbacks(self):
        for name, env, filename in [('qwen', 'QWEN_HOME', 'settings.json'), ('kimi', 'KIMI_CODE_HOME', 'config.toml')]:
            with tempfile.TemporaryDirectory() as d, mock.patch.dict('os.environ', {env: d}):
                Path(d, filename).write_text('invalid{', encoding='utf-8')
                cat = climodels.catalog(name)
                self.assertEqual(cat['models'], climodels.STATIC[name])

    def test_a_model_at_effort_pick_becomes_model_plus_reasoning_flag(self):
        s = MemoryStore()
        s.upsert_agent('codex', 'coding', 'cli', json.dumps({'cmd': 'codex', 'args': ['exec'], 'light_model': 'gpt-5.4-mini@low'}))
        seen = {}
        with mock.patch('taskuary.agents.run_cli', side_effect=lambda prof, p, t, **kw: (seen.update(prof), ('{}', None, None))[1]):
            llm.make_cli_llm(s, 'codex')('sys', 'user')
        self.assertEqual(seen['model'], 'gpt-5.4-mini@low')      # run_cli spells the effort in this CLI's own flag
        # and the main model pick on a run does the same
        from taskuary.agents import run_cli
        with mock.patch('taskuary.agents._resolve_cmd', return_value=['X']), \
             mock.patch('taskuary.spawn.popen', side_effect=RuntimeError('stop')) as pop:
            with self.assertRaises(RuntimeError): run_cli({'cmd': 'codex', 'args': ['exec'], 'model': 'gpt-5.6-sol@xhigh'}, 'hi', lambda *a: None)
        argv = pop.call_args[0][0]
        self.assertEqual(argv[argv.index('--model') + 1], 'gpt-5.6-sol'); self.assertIn('model_reasoning_effort=xhigh', argv)


class EffortFlagTests(unittest.TestCase):
    """2026-09-25: "change assistant to effort level of low so it goes faster" - every Assistant turn ran on sonnet's
    default HIGH, because claude got no effort at all and codex's flag was the only one ever written."""

    def _argv(self, prof):
        from taskuary.agents import run_cli
        with mock.patch('taskuary.agents._resolve_cmd', return_value=['X']),              mock.patch('taskuary.spawn.popen', side_effect=RuntimeError('stop')) as pop:
            with self.assertRaises(RuntimeError): run_cli(prof, 'hi', lambda *a: None)
        return pop.call_args[0][0]

    def test_each_cli_gets_its_own_spelling(self):
        self.assertEqual(climodels.effort_args('claude', 'low'), ['--effort', 'low'])
        self.assertEqual(climodels.effort_args('codex', 'low'), ['-c', 'model_reasoning_effort=low'])
        self.assertEqual(climodels.effort_args('gemini', 'low'), [])
        argv = self._argv({'cmd': 'claude', 'args': ['-p'], 'model': 'claude-sonnet-5@low'})
        self.assertEqual(argv[argv.index('--model') + 1], 'claude-sonnet-5'); self.assertEqual(argv[argv.index('--effort') + 1], 'low')
        self.assertNotIn('model_reasoning_effort=low', argv)

    def test_the_assistant_runs_low_unless_its_pick_names_an_effort(self):
        from taskuary import concierge
        s = MemoryStore()
        s.upsert_agent('coding', 'coding', 'cli', json.dumps({'cmd': 'claude', 'args': ['-p']}))
        s.set_setting('concierge_ai', 'cli:claude', 'owner')     # his own pick (agents.picked) - one saved FOR him that is not ready here is set aside
        seen = []
        with mock.patch('taskuary.llm.make_cli_llm', side_effect=lambda st, name, model, **kw: seen.append(model)):
            s.set_setting('concierge_model', 'claude-sonnet-5', 't'); concierge.brain(s, fast=True)
            s.set_setting('concierge_model', 'claude-sonnet-5@high', 't'); concierge.brain(s, fast=True)
        self.assertEqual(seen, ['claude-sonnet-5@low', 'claude-sonnet-5@high'])


# ── THREE GEARS BY TRIAGE'S CLASS (the owner, 2026-11-20: quick = small model thinking little, normal = the middle one, hard = the largest
# thinking hard) ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_no_cli_has_a_model_named_for_a_level():
    "The owner, 2026-12-02: \"never name models\" - a level's model is his pick under AI routing; a CLI's quick and hard work is its own model."
    from taskuary import brainroute, llm
    assert not hasattr(climodels, 'GEARS') and not hasattr(brainroute, 'gear_of')
    assert all(str(v).startswith('effort:') for d in (llm.LIGHT_DEFAULT, llm.ASSISTANT_DEFAULT) for v in d.values())




def test_a_saved_model_is_its_familys_newest_and_no_other_familys(monkeypatch):
    "His card kept Opus 5.5, the newest the day it was saved, and a team ran on it with 5.6 out (2027-01-01)."
    from taskuary import cli_connections, climodels
    monkeypatch.setattr(climodels, 'catalog', lambda cli: {'models': [{'id': i} for i in ('claude-opus-5-6', 'claude-fable-6-0', 'claude-opus-5-5', 'claude-haiku-5-5')]})
    new = lambda m: climodels.newest('claude', m)
    assert [new(m) for m in ('claude-opus-5-5', 'claude-opus-5-5@high', 'claude-haiku-4-5-20251001', 'claude-opus-6-0', 'opus', '', 'claude-sonnet-5-5')] == \
        ['claude-opus-5-6', 'claude-opus-5-6@high', 'claude-haiku-5-5', 'claude-opus-6-0', 'opus', '', 'claude-sonnet-5-5']
    assert cli_connections.with_defaults({'cmd': 'claude', 'model': 'claude-opus-5-5'})['model'] == 'claude-opus-5-6'
