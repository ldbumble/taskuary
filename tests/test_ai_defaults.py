"""The AI defaults panel: one screen that says what will actually run, and writes each half
back to the screen that owns it.

The bug this exists for: Settings named a brain and never a model, so "which model triages my
mail" had a different answer on a different page for every kind of brain, and the Triage page
could not tell you any of them (the owner, 2026-09-10).
"""
import json, unittest
from unittest import mock

from fastapi.testclient import TestClient

from taskuary import aidefaults, server
from taskuary.store import MemoryStore

c = TestClient(server.app)


def _store():
    s = MemoryStore()
    s.upsert_agent('coding', 'coding', 'cli', json.dumps({'cmd': 'claude', 'args': ['-p']}))
    return s


def _cfg(key='claude', **gears):
    """The gears live on the BRAIN - the CLI connection - never on a profile (the owner, 2026-10-15)."""
    return {'cli_connections': {key: {'cmd': key, **gears}}}


@mock.patch('taskuary.agents.runs_here', lambda profile: True)       # the hints below are for a CLI that starts
class ResolveTests(unittest.TestCase):
    def test_a_cli_brain_reports_its_LIGHT_gear_not_its_coding_model(self):
        """The whole point of the two gears: triage must not quietly run the coding model."""
        s, cfg = _store(), _cfg(model='opus', light_model='haiku')
        s.set_setting('triage_ai', 'cli:claude', 'o')
        r = aidefaults.resolve(s, cfg, 'triage_ai')
        self.assertEqual((r['model'], r['cli']), ('haiku', 'claude'))
        self.assertIn('quick model', r['owner'])
        self.assertIn('haiku', r['choices'])

    def test_a_cli_brain_with_no_light_model_runs_the_small_one_and_says_so(self):
        """Blank meant the CODING model - triage on the expensive tier (the owner, 2026-09-24: "lower model for triage")."""
        s, cfg = _store(), _cfg(model='opus')
        s.set_setting('triage_ai', 'cli:claude', 'o')
        r = aidefaults.resolve(s, cfg, 'triage_ai')
        self.assertEqual(r['model'], '')
        self.assertEqual(r['default_hint'], 'the claude default'); self.assertEqual(r['note'], '')     # no model named for it (2026-12-02)

    def test_codex_effort_only_light_gear_round_trips(self):
        """codex on a ChatGPT plan has no smaller model - its cheap gear IS the effort."""
        s, cfg = _store(), _cfg('codex', light_model='effort:low')
        s.set_setting('triage_ai', 'cli:codex', 'o')
        r = aidefaults.resolve(s, cfg, 'triage_ai')
        self.assertEqual((r['model'], r['effort']), ('', 'low'))

    def test_auto_names_the_connector_it_currently_resolves_to(self):
        """'auto' told the owner nothing about which model reads their mail."""
        s = _store()
        row = s.get_connector_by_type('anthropic')
        s.save_connector({'ConnectorId': row['ConnectorId'], 'Secret': 'k', 'Active': 1,
                          'ConfigJson': json.dumps({'model': 'claude-sonnet-5'})}, 'o')
        r = aidefaults.resolve(s, {}, 'triage_ai')
        self.assertEqual(r['value'], '')                    # still auto
        # ...its model is this page's (the card's quick box, blank): blank runs the card's own model, said as the hint
        self.assertEqual((r['model'], r['default_hint'], r['owner']), ('', 'claude-sonnet-5', 'this page'))
        self.assertIn('Anthropic', r['note'])               # ...and it says which card that is

    def test_a_blank_connector_model_reports_the_provider_default(self):
        s = _store()
        row = s.get_connector_by_type('meta')
        s.save_connector({'ConnectorId': row['ConnectorId'], 'Secret': 'k', 'Active': 1, 'ConfigJson': '{}'}, 'o')
        s.set_setting('triage_ai', f"connector:{row['ConnectorId']}", 'o')
        r = aidefaults.resolve(s, {}, 'triage_ai')
        self.assertEqual(r['model'], '')
        self.assertIn('required - pick one it lists', r['note'])          # blank names no model: he picks one (the owner, 2026-12-02)
        # ...and the picker's choices are the provider's own list for this key (/api/ai/models), never a typed-in one (2026-10-25)
        self.assertEqual(r['choices'], [])

    def test_no_key_anywhere_is_reported_not_guessed(self):
        r = aidefaults.resolve(_store(), {}, 'triage_ai')
        self.assertFalse(r['ready']); self.assertIn('no AI connector', r['note'])

    def test_the_coding_slot_reads_the_MAIN_model(self):
        s, cfg = _store(), _cfg(model='opus', light_model='haiku')
        # the owner's own pick: the card shows what resolve_brain runs, which takes a chosen brain at its word (2026-11-09)
        s.set_setting('default_brain', 'claude', 'owner')
        r = aidefaults.resolve(s, cfg, 'default_brain')
        self.assertEqual(r['model'], 'opus')                # not haiku
        # where it is saved is a PLACE the page can open (words.json): "agents" opened the Profiles shelf, where no
        # connection is (the 2026-10-19 UI walk) - the claude connection is on Connections' AI CLI agents page
        self.assertEqual(r['owner_link'], 'ai_apps')
        from taskuary.words import PLACES
        self.assertTrue(PLACES['ai_apps']['href'])

    def test_state_offers_cli_tools_never_profiles(self):
        """A profile is instructions on whichever brain runs it, so the coding picker lists the TOOLS - one per connection."""
        from taskuary import agents
        s, cfg = _store(), {'cli_connections': {'claude': {'cmd': 'claude', 'model': 'opus'}, 'copilot': {'cmd': 'copilot'}}}
        s.upsert_agent('researcher', 'research', 'cli', json.dumps({'cmd': 'claude'}))
        with mock.patch.object(agents, 'connection_brains', agents.connection_brains.real), \
             mock.patch('taskuary.config.load', return_value=cfg):
            options = aidefaults.state(s, cfg)['agent_options']
        # ...valued as resolve_brain answers, named in plain words (the coding picker, 2026-11-09)
        self.assertEqual([o['value'] for o in options], ['cli:claude', 'cli:copilot'])
        self.assertEqual(options[0]['label'], 'Claude Code')
        self.assertFalse(any('researcher' in o['label'] for o in options))


class TheFifthSlotTests(unittest.TestCase):
    """Where runs go. The other four workers all have to be able to WRITE; this one answers four
    yes/nos about text somebody else produced, so a decision model belongs here and nowhere else."""

    def _with_jev(self):
        s = _store()
        cid = s.get_connector_by_type('typesafe')['ConnectorId']
        s.save_connector({'ConnectorId': cid, 'Secret': 'sk-x', 'Active': 1}, 't')
        return s, cid

    def test_the_fifth_slot_is_where_runs_go_and_it_defaults_to_today(self):
        st = aidefaults.state(_store(), {})
        self.assertIn('judge_ai', [x['key'] for x in st['slots']])
        judge = next(x for x in st['slots'] if x['key'] == 'judge_ai')
        self.assertEqual(judge['value'], '')                    # blank = the report's own brain
        self.assertIn('own brain', judge['note'] + judge['desc'])
        self.assertTrue(judge['ready'])                         # nothing to set up: it already works

    def test_it_carries_no_model_field(self):
        """The other four pair a brain with a model because the model changes how well the thing
        writes. This one answers four booleans; the model belongs with the summariser."""
        self.assertNotIn('model_setting', aidefaults.SLOT['judge_ai'])
        self.assertEqual(aidefaults.resolve(_store(), {}, 'judge_ai')['model'], '')

    def test_the_decision_model_is_offered_HERE_and_only_here(self):
        s, cid = self._with_jev()
        st = aidefaults.state(s, {})
        self.assertTrue([o for o in st['judge_options'] if str(cid) in str(o.get('value'))],
                        'the decision model cannot be chosen as the judge')
        self.assertEqual(st['judge_options'][0]['value'], '')    # the report's own brain leads

    def test_a_card_with_no_key_is_offered_but_not_ready(self):
        """Same rule as every other picker: you can see it, and it tells you what is missing."""
        s = _store()
        cid = s.get_connector_by_type('typesafe')['ConnectorId']
        s.save_connector({'ConnectorId': cid, 'Active': 1}, 't')
        got = next(o for o in aidefaults.state(s, {})['judge_options'] if str(cid) in str(o['value']))
        self.assertFalse(got['ready'])

    def test_choosing_it_says_what_will_run_and_says_when_it_cannot(self):
        s, cid = self._with_jev()
        aidefaults.apply(s, {}, 'judge_ai', f'connector:{cid}')
        r = aidefaults.resolve(s, {}, 'judge_ai')
        self.assertTrue(r['ready'])
        self.assertIn('Jev', r['display'])
        s.save_connector({'ConnectorId': cid, 'Secret': '', 'Active': 1}, 't')
        self.assertFalse(aidefaults.resolve(s, {}, 'judge_ai')['ready'])

    def test_an_ordinary_brain_is_still_a_legal_judge(self):
        """Two settings, because only one of the two jobs needs a model that can write - not
        because the judge stopped being allowed to be an ordinary brain."""
        s = _store()
        s.set_setting('judge_ai', 'cli:claude', 'o')
        self.assertEqual(aidefaults.resolve(s, _cfg(), 'judge_ai')['kind'], 'brain')
        self.assertEqual(aidefaults.resolve(s, _cfg(), 'judge_ai')['value'], 'cli:claude')


class WhatTheJudgeIsAskedTests(unittest.TestCase):
    """A rule you cannot read is a rule you cannot trust, and this slot IS four questions (the owner,
    2026-09-17: "show the wording for jev ... what are the decision choices it's going for")."""

    def test_the_card_says_what_it_actually_decides(self):
        from taskuary import reports
        r = aidefaults.resolve(_store(), {}, 'judge_ai')
        self.assertEqual([d['line'] for d in r['decides']], list(reports.LINES))
        self.assertIn(reports.LINE_SAYS['alert'], next(d['says'] for d in r['decides'] if d['line'] == 'alert'))
        self.assertEqual(r['evidence'], reports.EVIDENCE_RULE)

    def test_a_decision_model_says_it_is_one_so_the_report_card_can_show_typed_questions(self):
        s = _store()
        cid = s.get_connector_by_type('typesafe')['ConnectorId']
        s.save_connector({'ConnectorId': cid, 'Secret': 'sk-x', 'Active': 1}, 't')
        self.assertEqual(aidefaults.resolve(s, {}, 'judge_ai')['kind'], 'brain')
        aidefaults.apply(s, {}, 'judge_ai', f'connector:{cid}')
        self.assertEqual(aidefaults.resolve(s, {}, 'judge_ai')['kind'], 'decision')


class ApplyTests(unittest.TestCase):
    def test_setting_a_cli_brains_model_writes_the_light_model_and_leaves_coding_alone(self):
        s, cfg = _store(), {**_cfg(model='opus'), 'agents': {'coding': {'kind': 'coding'}}}
        s.set_setting('default_brain', 'claude', 'owner'); s.set_setting('triage_ai', 'cli:claude', 'o')      # his pick: the one resolver (agents.brain_for) takes it at its word
        out = aidefaults.apply(s, cfg, 'triage_ai', model='haiku')
        self.assertEqual(out['model'], 'haiku')
        # the GEARS live on the brain, not on the profile - a profile has nothing to do with which model runs it
        # (the owner, 2026-09-16). Coding is still left alone, on the brain.
        self.assertEqual(cfg['cli_connections']['claude']['light_model'], 'haiku')
        self.assertEqual(cfg['cli_connections']['claude']['model'], 'opus')      # untouched
        self.assertNotIn('light_model', cfg['agents']['coding'])
        self.assertEqual(json.loads(s.get_agent('coding')['Config'])['light_model'], 'haiku')  # and mirrored to the row it runs

    def test_effort_without_a_model_is_written_as_codex_spells_it(self):
        s, cfg = _store(), _cfg('codex')
        s.set_setting('triage_ai', 'cli:codex', 'o')
        aidefaults.apply(s, cfg, 'triage_ai', model='', effort='low')
        self.assertEqual(cfg['cli_connections']['codex']['light_model'], 'effort:low')

    def test_sorting_mails_model_on_a_connector_brain_is_the_cards_quick_box_and_never_its_own_model(self):
        "The one place it is set (the owner, 2026-12-02): the card's own model stays the agents' and its other jobs'."
        s = _store()
        row = s.get_connector_by_type('anthropic')
        s.save_connector({'ConnectorId': row['ConnectorId'], 'Secret': 'k', 'Active': 1, 'ConfigJson': json.dumps({'model': 'm-main'})}, 'o')
        s.set_setting('triage_ai', f"connector:{row['ConnectorId']}", 'o')
        aidefaults.apply(s, {}, 'triage_ai', model='m-quick')
        conf = json.loads(s.get_connector(row['ConnectorId'])['ConfigJson'])
        self.assertEqual((conf['model'], conf['light_model']), ('m-main', 'm-quick'))

    def test_clearing_a_model_removes_it_rather_than_saving_an_empty_string(self):
        """'' means back to the provider default, and a saved '' is not that."""
        s, cfg = _store(), _cfg(light_model='haiku')
        s.set_setting('triage_ai', 'cli:claude', 'o')
        aidefaults.apply(s, cfg, 'triage_ai', model='')
        self.assertNotIn('light_model', cfg.get('cli_connections', {}).get('claude', {}))

    def test_the_brain_and_the_model_can_be_set_in_one_call(self):
        s, cfg = _store(), _cfg()
        aidefaults.apply(s, cfg, 'triage_ai', value='cli:claude', model='haiku')
        self.assertEqual(s.get_settings()['triage_ai'], 'cli:claude')
        self.assertEqual(cfg['cli_connections']['claude']['light_model'], 'haiku')

    def test_an_unknown_slot_is_refused(self):
        with self.assertRaises(ValueError): aidefaults.apply(_store(), {}, 'not_a_slot', model='x')


class ApiTests(unittest.TestCase):
    def test_the_endpoint_returns_every_slot_with_its_owner(self):
        j = c.get('/api/ai/defaults').json()
        # one worker, one row: the general agent joined on 2026-09-16, because the page that exists
        # to say what will run was silent about the brain half the board's tasks use, and the judge
        # on 2026-09-17, because where a finished run goes is a fifth thing an AI decides. NO DRAFTING CARD (the owner, 2026-11-11:
        # "drafting which the agent does now no more drafting ai ... where is general agent??"): the task's agent writes every
        # reply, so the General agent's card stands second, beside the Coding agent's, and nothing reads a drafting AI
        self.assertEqual([s['key'] for s in j['slots']], ['triage_ai', 'assistant_ai', 'default_brain', 'concierge_ai', 'judge_ai'])
        self.assertEqual([s['label'] for s in j['slots']][:4], ['Sorting new mail', 'Task agents', 'Coding agent', 'Taskuary'])
        from taskuary import agents, aidefaults
        self.assertFalse({'draft_ai', 'draft_model'} & ({*aidefaults.SLOT, *aidefaults.MODEL_OF, *agents.HEALED, *agents.BRAIN_SETTINGS}))
        # ...and each card's RUNS line is the router's own answer for its job (brainroute.runs), with where the choice came from
        for s in j['slots'][:4]: self.assertTrue({'runs', 'chosen', 'set_by'} <= set(s), s['key'])
        for s in j['slots']:
            self.assertTrue(s['label'] and s['desc'] and s['why'])     # every row explains itself
            for k in ('model', 'effort', 'choices', 'efforts', 'owner', 'note'): self.assertIn(k, s)

    def test_a_bad_slot_is_a_422_not_a_500(self):
        self.assertEqual(c.post('/api/ai/defaults', json={'slot': 'nope', 'model': 'x'}).status_code, 422)


if __name__ == '__main__': unittest.main()


@mock.patch('taskuary.agents.runs_here', lambda profile: True)       # the hints below are for a CLI that starts
class AssistantModelTests(unittest.TestCase):
    def test_the_assistant_card_names_the_model_it_really_runs_on(self):
        """It said "the coding model, the expensive gear" while every turn ran on haiku (2026-09-24)."""
        s = _store(); s.set_setting('concierge_ai', 'cli:claude', 'owner')
        r = aidefaults.resolve(s, _cfg(), 'concierge_ai')
        self.assertEqual(r['default_hint'], 'the claude default'); self.assertEqual(r['note'], '')
        s.set_setting('concierge_model', 'sonnet', 'owner')
        self.assertEqual(aidefaults.resolve(s, _cfg(), 'concierge_ai')['model'], 'sonnet')


class DefaultBrainTests(unittest.TestCase):
    def test_a_blank_brain_means_the_default_brain_never_the_first_connector(self):
        """"First connected should not matter" (the owner, 2026-09-24): blank = default_brain, the CLI tool itself."""
        from taskuary import agents
        real = agents.default_pick.real
        s = _store()
        with mock.patch.object(agents, 'connection_brains', agents.connection_brains.real), \
             mock.patch('taskuary.config.load', return_value=_cfg()):
            with mock.patch.object(agents, 'runs_here', return_value=False):
                self.assertEqual(real(s), '')                               # nothing set, nothing runs: no brain yet
            with mock.patch.object(agents, 'runs_here', return_value=True):
                self.assertEqual(real(s), 'cli:claude')                     # nothing set: the connected CLI, when it runs
                s.set_setting('default_brain', 'claude', 'o')
                self.assertEqual(real(s), 'cli:claude')                     # the tool, never the profile on it
                s.set_setting('default_brain', 'gemini', 'o')
                self.assertEqual(real(s), '')                               # a brain nothing here connects names nobody


class AliasTests(unittest.TestCase):
    """`sonnet` is not an id in the CLI's catalogue, so an alias pick used to show no effort picker and no version."""
    cat = {'models': [{'id': i, 'efforts': ['low', 'high']} for i in ('claude-sonnet-5', 'claude-sonnet-5-5', 'claude-opus-5-5')]}

    def test_alias_lands_on_the_newest_of_its_family(self):
        self.assertEqual(aidefaults._resolved(self.cat, 'sonnet'), 'claude-sonnet-5-5')
        self.assertEqual(aidefaults._efforts(self.cat, 'sonnet'), ['low', 'high'])

    def test_an_exact_id_resolves_to_nothing_extra(self):
        self.assertEqual(aidefaults._resolved(self.cat, 'claude-sonnet-5'), '')
        self.assertEqual(aidefaults._efforts(self.cat, 'claude-sonnet-5'), ['low', 'high'])

    def test_unknown_or_blank_has_no_efforts(self):
        self.assertEqual((aidefaults._efforts(self.cat, ''), aidefaults._efforts(self.cat, 'nope')), ([], []))


class CodingPickerTests(unittest.TestCase):
    """THE CODING PICKER CHOOSES THE CORRECT ONE (the owner, 2026-11-09: "fix the picker please"): Settings' coding card lists every
    connected CLI AND every active AI card, shows what resolve_brain will actually run, and saves what the server reads."""

    def setUp(self):
        from taskuary import agents
        self.agents, self.s = agents, MemoryStore()
        self.cfg = {'cli_connections': {'claude': {'cmd': 'claude', 'model': 'opus'}}}
        self.cid = self.s._exec("INSERT INTO connector (Type,Name,ConfigJson,Secret,Active) VALUES "
                                "('hipaa_ai','HIPAA AI','{\"model\": \"claude-sonnet-5-5\"}','k',1)")
        self.p = [mock.patch.object(agents, 'connection_brains', agents.connection_brains.real),
                  mock.patch('taskuary.config.load', return_value=self.cfg), mock.patch('taskuary.agents.runs_here', lambda c: True)]
        for x in self.p: x.start()

    def tearDown(self):
        for x in self.p: x.stop()

    def test_options_for_coding_include_active_cards(self):
        opts = aidefaults.state(self.s, self.cfg)['agent_options']
        self.assertEqual([o['value'] for o in opts], ['cli:claude', f'connector:{self.cid}'])
        self.assertEqual(opts[1]['label'], 'HIPAA AI · claude-sonnet-5-5')
        # an inactive card is not a choice
        self.s.save_connector({'ConnectorId': self.cid, 'Active': 0}, 't')
        self.assertEqual([o['value'] for o in aidefaults.state(self.s, self.cfg)['agent_options']], ['cli:claude'])

    def test_the_shown_default_is_what_resolve_brain_runs(self):
        for setting in ('', 'claude', f'connector:{self.cid}'):
            self.s.set_setting('default_brain', setting, 'owner')
            r = aidefaults.resolve(self.s, self.cfg, 'default_brain')
            self.assertEqual(r['value'], self.agents.resolve_brain(self.s, 'coding'), setting)
        self.assertEqual(r['value'], f'connector:{self.cid}')
        self.assertEqual(r['model'], 'claude-sonnet-5-5')
        # ...and the picker on a task shows the same answer (/api/agents)
        with mock.patch.object(server, 'store', self.s):
            got = c.get('/api/agents').json()
        self.assertEqual(got['coding_pick'], f'connector:{self.cid}')
        self.assertIn(f'connector:{self.cid}', [o['value'] for o in got['coding_options']])

    def test_saving_a_card_routes_a_coding_task_to_it_even_with_a_cli(self):
        from taskuary import general
        aidefaults.apply(self.s, self.cfg, 'default_brain', value=f'connector:{self.cid}')
        self.assertEqual(self.agents.resolve_brain(self.s, 'coding'), f'connector:{self.cid}')
        tid = self.s.create_task({'Title': 'fix add()', 'Summary': 'x', 'Kind': 'coding', 'Status': 'open'}, 'owner')
        try: self.assertEqual(general.on_card(self.s, self.s.get_task(tid)), f'connector:{self.cid}')
        finally: general.ON_CARD.discard(tid)
        # a card chosen for coding is no CLI key: what reads default_brain as a command still gets the CLI
        self.assertEqual(self.agents.default_brain(self.s), 'claude')
        # ...and a CLI saved from the picker's `cli:` value is stored by its bare key, as every CLI reader expects
        aidefaults.apply(self.s, self.cfg, 'default_brain', value='cli:claude')
        self.assertEqual(self.s.get_setting('default_brain'), 'claude')
        self.assertEqual(self.agents.resolve_brain(self.s, 'coding'), 'cli:claude')


def test_settings_name_the_advisor_on_the_card_whose_ai_runs_it():
    """Walk 18 (L4c): Settings said sorting "also runs the Advisor" after its look moved to the normal model (brainroute.NORMAL) - general work's
    AI, the Task agents card. The card that names it is the one the route takes."""
    from taskuary import brainroute
    assert 'advisor' in brainroute.NORMAL and 'advisor' not in brainroute.ONE_SHOT
    assert 'Advisor' not in aidefaults.SLOT['triage_ai']['desc']
    assert 'Advisor' in aidefaults.SLOT['assistant_ai']['desc']
