"""An AI per level (the owner, 2026-11-06: "not by default but you can adjust in settings"). In Auto, triage's quick/normal/hard picks
the TIER on the card's AI; the owner may also name the AI itself for a level - for the agents' work only (general, quick work, and
coding on a CLI). Blank is today's routing exactly. Set, it runs there when that AI can take the call, the card's AI behind it, and
otherwise stays on the card and says why. The data rule still wins, and coding never lands on an API card."""
import json
from datetime import datetime, timedelta
from unittest import mock

import pytest

from taskuary import agents, brainroute, config, general
from taskuary.store import MemoryStore

CFG = {'cli_connections': {'claude': {'cmd': 'claude', 'model': 'sonnet'}, 'codex': {'cmd': 'codex'}}}


def _card(s, typ, strong_model='', **conf):
    "An AI card; `strong_model` is the Hard row under AI routing on it - hard work's one place (the owner, 2026-12-02)."
    cid = s.get_connector_by_type(typ)['ConnectorId']
    s.save_connector({'ConnectorId': cid, 'Secret': 'sk-test-0123456789', 'Active': 1, 'ConfigJson': json.dumps(conf)}, 'owner')
    if strong_model: brainroute.save_by_level(s, {'hard': {'pick': f'connector:{cid}', 'model': strong_model}})
    return f'connector:{cid}'


@pytest.fixture
def s():
    s = MemoryStore()
    s.a = _card(s, 'anthropic', model='claude-sonnet-5', sensitive_ok='1')         # no Hard row: hard work is its own model thinking hard
    for k, v in (('triage_ai', s.a), ('assistant_ai', s.a), ('default_brain', 'claude')): s.set_setting(k, v, 'owner')
    with mock.patch.object(config, 'load', lambda: CFG), mock.patch.object(agents, 'runs_here', lambda prof: bool(prof)), \
         mock.patch.object(agents, 'connection_brains', agents.connection_brains.real): yield s


def _task(s, difficulty='hard', data_class=None):
    tid = s.create_task({'Title': 'Q3 numbers', 'Status': 'open'}, 'owner')
    s.judge_task(tid, {'difficulty': difficulty, **({'data_class': data_class} if data_class else {})}, 'owner')
    return tid


def _set(s, **lv): brainroute.save_by_level(s, {l: {'pick': p, 'model': m} for l, (p, m) in lv.items()})


def test_off_by_default_changes_nothing(s):
    assert MemoryStore().get_setting(brainroute.LEVEL_KEY) == '' and brainroute.by_level(s) == {}
    tid = _task(s)
    before = [brainroute.choose(s, j, task=tid) for j in ('general', 'quick_work', 'coding', 'draft')]
    _set(s, hard=('', ''))                                          # a blank level is the card's AI: nothing is stored
    assert s.get_setting(brainroute.LEVEL_KEY) == '' and [brainroute.choose(s, j, task=tid) for j in ('general', 'quick_work', 'coding', 'draft')] == before
    assert (before[0].pick, before[0].tier, before[0].level) == (s.a, 'strong', '')


def test_set_and_available_routes_there_with_the_card_behind_it(s):
    _set(s, hard=('cli:claude', ''))
    r = brainroute.choose(s, 'general', task=_task(s))
    assert (r.pick, r.tier, r.gear, r.level, r.chain) == ('cli:claude', 'strong', 'strong', 'hard', [])
    assert r.why == 'General work judged hard: hard work -> Claude Code, sonnet, high effort as set in AI routing (rule hard-work)'
    assert brainroute.choose(s, 'general', task=_task(s, 'standard')).pick == s.a        # normal work keeps the card
    assert brainroute.choose(s, 'draft', task=_task(s)).pick == s.a                       # drafting keeps its own card
    # ...its model when the owner gave one, and a session the level opened carries it back each turn and stays the level's
    _set(s, hard=('cli:claude', 'opus@max'))
    r = brainroute.choose(s, 'general', task=_task(s), want_pick='cli:claude', want_model='sonnet')
    assert (r.pick, r.model, r.level) == ('cli:claude', 'opus@max', 'hard') and 'Claude Code, opus, max effort as set in AI routing' in r.why
    assert brainroute.choose(s, 'general', task=_task(s), want_pick=s.a).pick == s.a      # an explicit pick still wins


def test_a_new_general_session_opens_on_the_level_s_ai(s):
    _set(s, quick=('cli:codex', ''))
    tid = _task(s, 'quick')
    assert brainroute.level_pick(s, 'general', tid)[:2] == ('cli:codex', '') and general.GeneralSession(s, tid).pick == 'cli:codex'
    assert general.GeneralSession(s, _task(s, 'standard')).pick == s.a
    assert brainroute.choose(s, 'quick_work', task=tid).pick == 'cli:codex'


def test_unavailable_level_subscription_never_falls_to_api(s):
    _set(s, hard=('cli:gemini', ''))
    r = brainroute.choose(s, 'general', task=_task(s))
    assert r.pick == 'cli:gemini' and not r.chain
    _set(s, hard=('cli:codex', ''))
    s.set_setting('cli_tests', json.dumps({'codex': False}), 'owner')
    assert brainroute.choose(s, 'general', task=_task(s)).pick == 'cli:codex'
    s.set_setting('cli_tests', '', 'owner')
    brainroute.cool(s, 'cli:codex', datetime.now() + timedelta(hours=1))
    r = brainroute.choose(s, 'general', task=_task(s))
    assert r.pick == 'cli:codex' and 'OpenAI Codex CLI is limited until' in r.why


def test_a_level_on_a_card_that_is_off_runs_on_the_next_ready_ai_on_its_own_model_and_comes_back(s):
    """The owner, 2026-11-24: "I shut off access to HIPAA on my machine and the agent levels did not work, of course. It should switch back to
    whatever else is connected." Every level, the general card, triage and the Assistant on one card; another card connected, named nowhere."""
    h = _card(s, 'openai', model='gemini-x')
    for k in ('triage_ai', 'assistant_ai', 'concierge_ai'): s.set_setting(k, h, 'owner')
    _set(s, **{l: (h, 'gemini-x') for l in ('quick', 'normal', 'hard')})
    tid = _task(s, 'standard')
    assert brainroute.choose(s, 'general', task=tid)[2:4] == (h, 'gemini-x') and general.GeneralSession(s, tid).pick == h
    s.save_connector({'ConnectorId': int(h[10:]), 'Active': 0}, 'owner')                   # he switches the card off
    for job in ('general', 'quick_work', 'triage', 'assistant', 'advisor'):
        r = brainroute.choose(s, job, task=tid)
        assert r.pick != h and r.off == h and 'gemini-x' not in r.model, (job, r)     # ...never the other AI's model id
        assert r.why.endswith(f'; running on {brainroute._said(s, r.pick)} - OpenAI API is off'), r.why
    sess = general.GeneralSession(s, tid)
    assert sess.pick == brainroute.choose(s, 'general', task=tid).pick and sess.model != 'gemini-x'
    # ...and the levels page and the task's AI pill say it in plain words
    line = f"Running on {brainroute._said(s, sess.pick)} - OpenAI API is off"
    assert {r['why'] for r in brainroute.now(s)} == {line} and brainroute.stands_in(s, tid) == line
    s.save_connector({'ConnectorId': int(h[10:]), 'Active': 1}, 'owner')                   # on again: the work goes back to it
    r = brainroute.choose(s, 'general', task=tid)
    assert (r.pick, r.model, r.off, r.level) == (h, 'gemini-x', '', 'normal') and general.GeneralSession(s, _task(s, 'standard')).pick == h
    assert brainroute.stands_in(s, tid) == ''


def test_nothing_says_running_on_no_ai(s):
    """The owner, 2026-11-25: the task's AI pill read "Running on no AI - OpenAI API is off" - a thing at work that nothing was, and no way on."""
    from types import SimpleNamespace
    from unittest import mock
    h = _card(s, 'openai', model='gemini-x'); tid = _task(s, 'standard')
    s.save_connector({'ConnectorId': int(h[10:]), 'Active': 0}, 'owner')
    with mock.patch.object(general, 'session_for', return_value=SimpleNamespace(pick='', stood_for=h)), mock.patch.object(brainroute, 'mode', return_value='auto'):
        assert brainroute.stands_in(s, tid) == ''


def test_the_sensitive_rule_still_wins(s):
    brainroute.save_rules(s, [{**r, 'on': True} if r['id'] == 'sensitive' else r for r in brainroute.rules(s)])
    _set(s, hard=('cli:claude', ''))
    r = brainroute.choose(s, 'general', task=_task(s, data_class='sensitive'))
    assert r.pick == s.a and 'but it is not marked to read sensitive data, so its card' in r.why
    assert brainroute.choose(s, 'general', task=_task(s)).pick == 'cli:claude'           # ordinary data goes where it was set


def test_a_coding_job_never_goes_to_an_api_brain(s):
    _set(s, hard=(s.a, ''))
    r = brainroute.choose(s, 'coding', task=_task(s))
    assert r.pick.startswith('cli:') and 'but it has no shell, and this work needs a CLI' in r.why
    _set(s, hard=('cli:codex', 'gpt-5.5@high'))
    r = brainroute.choose(s, 'coding', task=_task(s))
    assert (r.pick, r.model, r.level, r.chain) == ('cli:codex', 'gpt-5.5@high', 'hard', [])
    with mock.patch.object(brainroute, 'log'): assert brainroute.for_session(s, s.get_task(_task(s))) == ('codex', 'gpt-5.5@high')


def test_fixed_mode_ignores_it(s):
    _set(s, hard=('cli:claude', '')); s.set_setting('ai_route_mode', 'fixed', 'owner')
    assert brainroute.choose(s, 'general', task=_task(s)).pick == s.a


def test_the_panel_saves_it_and_its_lines_say_it(s):
    p = brainroute.set_panel(s, by_level_={'hard': {'pick': 'cli:claude', 'model': ''}})
    assert p['by_level'] == {'hard': {'pick': 'cli:claude', 'model': ''}} and {'cli:claude', 'cli:codex', s.a} <= {b['pick'] for b in p['brains']}
    line = next(l for l in p['levels'] if l['pick'] == s.a)
    # the card also triages, so its own hard model stays said, and the agents' hard work names the AI set for it
    assert line['hard'] == 'claude-sonnet-5, high effort; agents: Claude Code, sonnet, high effort' and line['normal'] == 'claude-sonnet-5'
    with pytest.raises(ValueError): brainroute.save_by_level(s, {'tricky': {'pick': 'cli:claude'}})
    with pytest.raises(ValueError): brainroute.save_by_level(s, {'hard': {'pick': 'claude'}})
    assert brainroute.set_panel(s, by_level_={})['by_level'] == {} and s.get_setting(brainroute.LEVEL_KEY) == ''


def test_settings_says_what_each_level_runs_on_right_now_and_why_in_the_router_s_own_words(s):
    """The owner, 2026-11-11: "it should show light goes to this model etc etc. never change from what's in settings" - each
    row is the router's own answer for work of that level this minute, with its reason where it is not the card's AI."""
    rows = lambda: {r['level']: r for r in brainroute.panel(s)['now']}
    assert {l: (r['pick'], r['model'], r['why']) for l, r in rows().items()} == \
        {'quick': (s.a, 'claude-sonnet-5, low effort', ''), 'normal': (s.a, 'claude-sonnet-5', ''), 'hard': (s.a, 'claude-sonnet-5, high effort', '')}
    _set(s, hard=('cli:codex', 'gpt-5.5@high'))                               # an AI set for the level: said, with the router's reason
    hard = rows()['hard']
    assert (hard['pick'], hard['brain'], hard['model']) == ('cli:codex', 'OpenAI Codex CLI', 'gpt-5.5, high effort')
    # ...THE PLAIN PART ONLY (decided 2026-11-12): the row names the level, the AI and the model - its reason never repeats them in the
    # router's log sentence, and never names a rule by its id
    assert hard['why'] == 'as set in AI routing' and not rows()['normal']['why']
    assert '->' in brainroute.choose(s, 'general', task=_task(s)).why, "a task's own AI line keeps the router's sentence"
    brainroute.cool(s, 'cli:codex', datetime.now() + timedelta(hours=1))        # ...resting on its limit: back on the card, until when
    hard = rows()['hard']
    assert hard['pick'] == 'cli:codex'
    assert '(rule' not in hard['why'] and '->' not in hard['why']
    s.set_setting('ai_route_mode', 'fixed', 'owner')                            # Fixed: every level is the card, and nothing to explain
    assert {(r['pick'], r['model'], r['why']) for r in rows().values()} == {(s.a, 'claude-sonnet-5', '')}


# ── TRIAGE SETS THE LEVEL (the owner, 2026-12-03: "we setup settings to map triage task level to ai ... but it does nothing???"). A level
# only triage gave read as unjudged, so every arrival ran on his normal AI whatever AI routing said. Triage's level picks the AI again;
# his own correction stands over it and no later triage writes over it.
def _arrived(s, level):
    "A task as an arrival lands it: triage's verdict, through the store's one door for it (add_route)."
    tid = s.create_task({'Title': 'Partner day', 'Status': 'open'}, 'triage')
    s.add_route(None, tid, 'create', None, 'w', [], 'triage', verdict={'intent': 'task', 'difficulty': level})
    return tid


def test_triage_s_quick_runs_on_his_quick_ai_and_its_hard_on_his_hard_ai(s):
    _set(s, quick=('cli:codex', ''), hard=('cli:claude', 'opus@max'))
    q, h, n = (brainroute.choose(s, 'general', task=_arrived(s, l)) for l in ('quick', 'hard', 'standard'))
    assert (q.pick, q.level, q.rule) == ('cli:codex', 'quick', 'quick-work')
    assert (h.pick, h.model, h.level, h.rule) == ('cli:claude', 'opus@max', 'hard', 'hard-work')
    assert (n.pick, n.level) == (s.a, '')                                               # standard: his normal AI (the card, none set)
    assert brainroute.level_pick(s, 'general', _arrived(s, 'quick'))[:2] == ('cli:codex', '')   # a new session opens there


def test_his_correction_beats_triage_s_and_a_later_triage_never_overwrites_it(s):
    _set(s, quick=('cli:codex', ''), hard=('cli:claude', ''))
    tid = _arrived(s, 'quick')
    s.judge_task(tid, {'difficulty': 'hard'}, 'owner')
    assert brainroute.choose(s, 'general', task=tid).pick == 'cli:claude'
    s.add_route(None, tid, 'attach', None, 'w', [], 'triage', verdict={'intent': 'task', 'difficulty': 'quick'})   # the sender writes again
    assert (brainroute.judged(s, tid)['difficulty'], brainroute.judged(s, tid)['by']) == ('hard', 'owner')
    assert brainroute.choose(s, 'general', task=tid).pick == 'cli:claude'
    # ...and triage's own word moves with its next reading where he never said
    other = _arrived(s, 'quick')
    s.add_route(None, other, 'attach', None, 'w', [], 'triage', verdict={'intent': 'task', 'difficulty': 'hard'})
    assert brainroute.choose(s, 'general', task=other).pick == 'cli:claude'


def test_a_task_he_starts_himself_with_no_level_starts_on_the_standard_ai(s):
    """The owner, 2026-12-04: no triage call before the start; a task nothing judged opens on the STANDARD AI (he picked standard over hard once
    ask_stronger was named) and its agent sets the level. With no AI set per level it is today's standard, the card's."""
    tid = s.create_task({'Title': 'Plan the offsite', 'Status': 'open'}, 'owner')
    r = brainroute.choose(s, 'general', task=tid)
    assert (r.pick, r.level, brainroute.judged(s, tid)['difficulty']) == (s.a, '', '')
    _set(s, quick=('cli:codex', ''), hard=('cli:claude', 'opus@max'))
    r = brainroute.choose(s, 'general', task=tid)
    assert r.pick != 'cli:claude' and r.level != 'hard' and brainroute.judged(s, tid)['difficulty'] == ''
    assert brainroute.choose(s, 'summary', task=tid).level == ''                    # ...an agent's work only: a one-message job is not stepped up


def test_a_level_triage_gave_survives_a_restart(tmp_path):
    """The migration that cleared every level but his on each open is gone: triage's level is the task's level."""
    from taskuary.store import SQLiteStore
    db = str(tmp_path / 'tq.db'); d = SQLiteStore(db)
    tid = d.create_task({'Title': 'Lookup', 'Status': 'open'}, 'triage')
    d.add_route(None, tid, 'create', None, 'w', [], 'triage', verdict={'intent': 'task', 'difficulty': 'quick', 'data_class': 'sensitive'})
    d.cx.commit()
    j = SQLiteStore(db).task_judged(tid)
    assert (j.get('Difficulty'), j.get('DataClass'), j.get('By')) == ('quick', 'sensitive', 'triage')


def test_a_task_he_starts_opens_on_the_standard_ai_with_no_model_call_before_it(s):
    from taskuary import llm
    _set(s, quick=('cli:codex', ''), hard=('cli:claude', 'opus@max'))
    tid = s.create_task({'Title': 'Reconcile Q3 payroll across both entities', 'Status': 'open'}, 'owner')
    mine = s.create_task({'Title': 'Rename a label', 'Status': 'open', 'Kind': 'coding'}, 'owner')
    with mock.patch.object(llm, 'build_llm', lambda store, **kw: pytest.fail('no model call before the agent opens')), \
         mock.patch('taskuary.terminal.resume_task', lambda *a, **k: None):
        sess = general.start_session(s, tid)
    try: assert sess.pick != 'cli:claude' and brainroute.judged(s, tid)['difficulty'] == ''
    finally: general.drop_session(tid)
    assert brainroute.for_session(s, mine) != ('claude', 'opus@max')            # ...and a coding start, the same one road
    s.judge_task(mine, {'difficulty': 'hard'}, 'agent')
    assert brainroute.for_session(s, mine) == ('claude', 'opus@max')            # ...until its agent sets it hard


def test_the_agent_sets_its_level_and_the_next_turn_runs_on_that_level_s_ai_his_own_wins(s):
    from taskuary import agenttools
    _set(s, quick=('cli:codex', ''), hard=('cli:claude', 'opus@max'))
    tid = s.create_task({'Title': 'What time is the offsite', 'Status': 'open'}, 'owner')
    said = agenttools.call(s, tid, 'set_level', {'level': 'quick'}, {})
    assert said.startswith(agenttools.DONE) and 'quick' in said
    assert (brainroute.judged(s, tid)['difficulty'], brainroute.choose(s, 'general', task=tid).pick) == ('quick', 'cli:codex')
    with pytest.raises(ValueError): agenttools.call(s, tid, 'set_level', {'level': 'huge'}, {})
    # ...his own setting of the level is kept: the agent's call says so, and moves nothing
    s.judge_task(tid, {'difficulty': 'hard'}, 'owner')
    said = agenttools.call(s, tid, 'set_level', {'level': 'quick'}, {})
    assert said.startswith(agenttools.NOT_DONE) and 'hard' in said and agenttools.NEXT_STEP in said
    assert (brainroute.judged(s, tid)['by'], brainroute.choose(s, 'general', task=tid).pick) == ('owner', 'cli:claude')


def test_a_session_set_hard_moves_to_the_quick_ai_at_its_next_turn_and_his_own_pick_stays(s):
    from taskuary import agenttools
    _set(s, quick=('cli:codex', ''), hard=('cli:claude', ''))
    tid = s.create_task({'Title': 'What time is the offsite', 'Status': 'open'}, 'owner')
    agenttools.call(s, tid, 'set_level', {'level': 'hard'}, {})
    sess = general.GeneralSession(s, tid)
    assert sess.pick == 'cli:claude'
    sess._steer(); assert sess.pick == 'cli:claude'                              # ...nothing moved: it stays
    agenttools.call(s, tid, 'set_level', {'level': 'quick'}, {})
    sess._steer()
    assert sess.pick == 'cli:codex' and s.saved_session(tid)['Pick'] == 'cli:codex'
    assert 'quick work now' in s.list_comments(tid)[-1]['Body']
    # ...an AI no level names is his own pick: it stays whatever the level
    mine = general.GeneralSession(s, tid, pick=s.a)
    s.judge_task(tid, {'difficulty': 'hard'}, 'owner')
    mine._steer(); assert mine.pick == s.a


def test_the_ai_and_model_he_picks_in_the_box_are_what_runs_whatever_its_level(s):
    """The owner, 2027-01-01: "make sure the pick actually works". An AI some level names was moved off at the next turn, and a model that is also
    its AI's own default read as nobody's choice, so a quick task ran the quick model under a picker that named the one he chose."""
    _set(s, quick=('cli:codex', ''), hard=('cli:claude', 'opus@max'))
    tid = s.create_task({'Title': 'What time is the offsite', 'Status': 'open'}, 'owner'); s.judge_task(tid, {'difficulty': 'quick'}, 'agent')
    own = next(o['model'] for o in general.provider_options(s) if o['pick'] == 'cli:claude') or 'opus'
    s.keep_picked(tid, 'cli:claude', own); sess = general.GeneralSession(s, tid, pick='cli:claude', model=own)
    sess._steer(); assert sess.pick == 'cli:claude'
    for level in ('quick', 'hard'):
        s.judge_task(tid, {'difficulty': level}, 'agent')
        r = brainroute.choose(s, 'general', task=tid, want_pick=sess.pick, want_model=sess.chosen or None); assert (r.pick, r.model) == ('cli:claude', own), level
    assert general.GeneralSession(s, tid).chosen == own            # ...and the session opened after it: the next line, a restart


# ---- the backups, set per level (the owner, 2026-12-04: the two Backup AI rows moved beside each level's AI) ---------------------------

def test_each_level_falls_to_its_own_backups(s):
    "Work of a level walks the backups set on that level's row, in his order - a quick job, normal work and hard work alike, in either mode."
    o = _card(s, 'openai', model='gpt-4o')
    brainroute.save_by_level(s, {'quick': {'backups': ['cli:codex']}, 'normal': {'backups': [o, 'cli:codex']}, 'hard': {'backups': ['cli:claude']}})
    assert brainroute.choose(s, 'summary').chain == ['cli:codex']                              # a one-message job: quick work
    assert brainroute.choose(s, 'general', task=_task(s, 'standard')).chain == [o, 'cli:codex']
    assert brainroute.choose(s, 'general', task=_task(s, 'hard')).chain == ['cli:claude']
    s.set_setting('ai_route_mode', 'fixed', 'owner')
    assert brainroute.choose(s, 'general', task=_task(s, 'hard')).chain == [o, 'cli:codex'], 'Fixed: the card at its own gear, the normal row'
    # ...a coding session takes the CLIs among them; with none named a subscription's work goes to nothing else (brainroute.handed)
    assert brainroute.session_chain(s, 'claude', 'normal') == ['claude', 'codex']
    brainroute.save_by_level(s, {'normal': {'backups': [o]}})
    assert brainroute.session_chain(s, 'claude', 'normal') == ['claude']
    brainroute.save_by_level(s, {'normal': {'backups': ['cli:claude']}})
    assert brainroute.session_chain(s, 'codex', 'normal') == ['codex', 'claude']


def test_the_panel_reads_and_saves_the_backups_on_each_row(s):
    "A level may hold backups with its AI left on Default; his order is kept, a repeat once; a pick that is no AI is refused."
    got = brainroute.set_panel(s, by_level_={'quick': {'pick': '', 'backups': ['cli:codex', 'cli:claude', 'cli:codex']}, 'hard': {'pick': 'cli:claude'}})
    assert got['by_level'] == {'hard': {'pick': 'cli:claude', 'model': ''}} and got['backups'] == {'quick': ['cli:codex', 'cli:claude']}
    with pytest.raises(ValueError): brainroute.save_by_level(s, {'quick': {'backups': ['codex']}})
    assert brainroute.backups(s) == ['cli:codex', 'cli:claude']


@pytest.mark.parametrize('every, coding, want', [
    ('connector:7, cli:codex', '*', ['connector:7', 'cli:codex']),     # ...'*' was no list: every other CLI, which a coding pane still falls to
    ('connector:7', 'gemini,codex', ['connector:7', 'cli:gemini', 'cli:codex']),
    ('', 'codex', ['cli:codex']),
    ('', '*', [])])
def test_the_two_old_lists_become_every_levels_backups_once(tmp_path, every, coding, want):
    from taskuary.store import SQLiteStore
    db = str(tmp_path / 'tq.db')
    v = SQLiteStore(db)
    brainroute.save_by_level(v, {'hard': {'pick': 'cli:claude', 'model': 'opus'}})
    v.set_setting('triage_backup_ai', every, 'owner'); v.set_setting('backup_brains', coding, 'owner'); v.close()
    v = SQLiteStore(db)
    assert [brainroute.backups(v, l) for l in ('quick', 'normal', 'hard')] == [want] * 3
    assert brainroute.by_level(v) == {'hard': {'pick': 'cli:claude', 'model': 'opus'}}, 'the AI he set for a level stays'
    assert not v._rows("SELECT Name FROM setting WHERE Name IN ('triage_backup_ai','backup_brains')")
    v.close()
