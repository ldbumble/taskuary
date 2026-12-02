"""A model is chosen only when the owner picked it (the owner's live install, 2026-11-06). Every general turn logged "Tier fixed, Rule 'you
chose it'" in Auto on quick and standard tasks alike: the session carried its CLI's DEFAULT model to the router as an explicit one, and any
model there skips the tier rules. The default is nobody's choice - a session saved before the fix carries it too - so it pins nothing."""
import json
from unittest import mock

import pytest

from taskuary import agents, brainroute, config, general, llm
from taskuary.store import MemoryStore

CFG = {'cli_connections': {'claude': {'cmd': 'claude', 'model': 'claude-opus-5-5'}}}


@pytest.fixture
def s():
    s = MemoryStore()
    for k, v in (('assistant_ai', 'cli:claude'), ('triage_ai', 'cli:claude'), ('default_brain', 'claude')): s.set_setting(k, v, 'owner')
    cfg = {**config.load(), **CFG}
    with mock.patch.object(config, 'load', lambda: cfg), mock.patch.object(agents, 'runs_here', lambda prof: bool(prof)), \
         mock.patch.object(agents, 'connection_brains', agents.connection_brains.real): yield s


def _task(s, difficulty):
    tid = s.create_task({'Title': 'Find the venue address', 'Status': 'open'}, 'owner')
    s.judge_task(tid, {'difficulty': difficulty}, 'owner')
    return tid


def _turn(s, ses):
    "One turn of the session up to its brain: the route the router chose for it, logged as the live install logs it."
    seen = []
    def built(store, pick, model, *a, **kw):
        seen.append((pick, model, a[7]))
        return lambda *a_, **k_: 'The venue is on Harbour Street.'
    with mock.patch.object(llm, '_build_llm', built): ses.send_prompt('Where is it?')
    return s.brain_routes(ses.task_id, limit=1)[0], seen[0]


def test_a_default_model_session_routes_by_tier(s):
    ses = general.GeneralSession(s, _task(s, 'quick'))
    assert (ses.pick, ses.model, ses.chosen) == ('cli:claude', 'claude-opus-5-5', '')     # the picker's "default · claude-opus-5-5"
    row, (pick, model, gear) = _turn(s, ses)
    assert (row['Tier'], row['Rule']) == ('light', 'quick-work') and gear == 'light'
    # ...ON ITS OWN MODEL THINKING LITTLE (the speed round, 2026-11-20; no quick model is named for it: the owner, 2026-12-02)
    assert model == 'claude-opus-5-5@low' and row['Model'] == 'claude-opus-5-5@low'
    assert row['Why'] == 'General work judged quick -> light on Claude Code, claude-opus-5-5, low effort (rule quick-work)'
    row, _ = _turn(s, general.GeneralSession(s, _task(s, 'standard')))
    assert (row['Tier'], row['Rule']) == ('standard', 'work')


def test_an_explicit_per_task_pick_still_wins(s):
    ses = general.GeneralSession(s, _task(s, 'quick'), model='claude-sonnet-5-5')
    assert ses.chosen == 'claude-sonnet-5-5'
    row, (pick, model, gear) = _turn(s, ses)
    assert (row['Tier'], row['Rule'], model) == ('fixed', 'you chose it', 'claude-sonnet-5-5')
    # ...and kept for the task: the next session on it opens on the same pick, still the owner's
    assert general.GeneralSession(s, ses.task_id).chosen == 'claude-sonnet-5-5'


def test_a_stored_default_from_an_old_session_does_not_pin(s):
    tid = _task(s, 'quick')
    s.save_session(tid, 'cli:claude', 'claude-opus-5-5', '', '')                 # what every session saved before the fix carries
    ses = general.GeneralSession(s, tid)
    assert ses.model == 'claude-opus-5-5' and ses.chosen == ''
    row, _ = _turn(s, ses)
    assert (row['Tier'], row['Rule']) == ('light', 'quick-work')


def test_the_router_itself_takes_no_default_as_a_choice(s):
    "Any caller that carries the brain's own model back (a picker sending its default) still routes by tier - only for the agents' work."
    r = brainroute.choose(s, 'general', task=_task(s, 'quick'), want_pick='cli:claude', want_model='claude-opus-5-5')
    assert (r.tier, r.rule) == ('light', 'quick-work')
    r = brainroute.choose(s, 'general', task=_task(s, 'quick'), want_pick='cli:claude', want_model='claude-sonnet-5-5')
    assert (r.tier, r.rule, r.model) == ('fixed', 'you chose it', 'claude-sonnet-5-5')


def test_the_owner_s_own_quick_model_is_kept_as_he_set_it(s):
    "A quick model the owner named on the CLI's card is his choice: the router adds no effort to it."
    cfg = {**config.load(), 'cli_connections': {'claude': {'cmd': 'claude', 'model': 'claude-opus-5-5', 'light_model': 'sonnet'}}}
    with mock.patch.object(config, 'load', lambda: cfg):
        r = brainroute.choose(s, 'general', task=_task(s, 'quick'))
        assert (r.tier, r.model) == ('light', '')
        assert brainroute.choose(s, 'triage').model == ''                     # ...and triage never takes the agents' low effort


def test_the_router_s_level_posted_back_is_no_pick_and_keeps_one_conversation(s):
    """A live task's picker showed the model its last turn ran on - the router's level - and every line posted it back: taken as his, it was
    pinned as "you chose it", and each turn the level moved began a fresh conversation with no history. The level is the router's, turn by
    turn, on one conversation; his own model is still his."""
    tid, said = _task(s, 'quick'), []
    def built(store, pick, model, *a, **kw):
        said.append((model, a[2]))                                            # the model this turn runs on, and the conversation it resumes
        b = lambda *a_, **k_: 'The venue is on Harbour Street.'
        b.session_id = a[2] or 'conv-1'
        return b
    def line(ses, **kw):
        with mock.patch.object(llm, '_build_llm', built), mock.patch('taskuary.continuity.can_resume', lambda *a: True): ses.send_prompt('Where is it?', **kw)
        return s.brain_routes(tid, limit=1)[0]
    ses = general.GeneralSession(s, tid)
    assert line(ses)['Rule'] == 'quick-work' and ses.cli_sid == 'conv-1'
    echo = ses.info()['model']
    assert echo == 'claude-opus-5-5@low'                                     # what the picker shows, and posts back
    row = line(ses, pick='cli:claude', model=echo)
    assert (row['Rule'], ses.chosen, ses.cli_sid, said[-1][1]) == ('quick-work', '', 'conv-1', 'conv-1')
    s.judge_task(tid, {'difficulty': 'standard'}, 'owner')                    # ...the level moves: the same conversation goes on
    row = line(ses, pick='cli:claude', model=ses.info()['model'])
    assert (row['Rule'], said[-1], ses.cli_sid) == ('work', (None, 'conv-1'), 'conv-1')
    # ...after a restart: the echo opens no pick, nor does a level pinned by the old road and saved as the conversation's model
    assert general.GeneralSession(s, tid, pick='cli:claude', model=echo).chosen == ''
    s.save_session(tid, 'cli:claude', echo, 'conv-1', '')
    assert general.GeneralSession(s, tid).chosen == ''
    # ...and his own model is his: a pick, kept, routed as he chose it
    row = line(ses, pick='cli:claude', model='claude-sonnet-5-5')
    assert (row['Rule'], ses.chosen, said[-1][0]) == ('you chose it', 'claude-sonnet-5-5', 'claude-sonnet-5-5')
    assert general.GeneralSession(s, tid).chosen == 'claude-sonnet-5-5'
