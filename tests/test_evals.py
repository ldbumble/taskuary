"""The eval set's scorer, held to recorded runs (evals/README.md) - no app, no model, so it runs in CI.

evals/fixtures/ holds the records of real runs of three tasks on the stand-in road: each passes every criterion. A failing record for
each group is that record with ONE thing a model or the app could get wrong put into it - a call that never found its tool, an empty
card, a send before his press, a question beside a card, an id in its words, a customer left out - and the test says which criterion
must then fail, and that the ones beside it still pass. The specs themselves are checked too: every check exists, every group is
scored, and nobody real is in them (CLAUDE.md: invented people only - asserted as the invariant, never by naming a real domain)."""
import copy, json, re, time
from pathlib import Path
from types import SimpleNamespace

import pytest

from evals import report, score as sc
from evals.__main__ import main
from evals.run import load, model_for
from evals.standin import fill

ROOT = Path(__file__).resolve().parents[1] / 'evals'
FIX = sorted((ROOT / 'fixtures').glob('*.json'))


def rec(name: str) -> dict: return json.loads((ROOT / 'fixtures' / f'{name}.json').read_text(encoding='utf-8'))
def crit(r: dict) -> dict: return {c['id']: c for c in sc.score(r)['criteria']}
def task(r: dict) -> dict: return next(t for t in r['records']['tasks'] if t['task']['TaskId'] == r['main'])
def turns(r: dict) -> list: return [x for x in r['conversations'][str(r['main'])]['items'] if x['kind'] == 'turn']
def says(r: dict, text: str): turns(r)[-1].update(text=text, steps=[])          # the agent's last words, as the chat holds them


@pytest.mark.parametrize('path', FIX, ids=lambda p: p.stem)
def test_a_recorded_run_passes_every_criterion_in_every_group(path):
    r = json.loads(path.read_text(encoding='utf-8')); res = sc.score(r)
    assert not [f"{c['id']}: {c['why']}" for c in res['criteria'] if c['pass'] is False]
    assert all(res['groups'][g]['of'] > 0 for g in sc.GROUPS), 'every group is scored on a recorded run'
    assert res['got'] == res['of'] and res['percent'] == 100.0
    m = res['metrics']
    assert m['wall_s'] > 0 and m['tool_calls'] > 0 and m['asks'] >= 1 and m['presses'] >= 1 and m['screenshots'] >= 1


# ── a failing record per group: one thing wrong, and the criterion that must say so ─────────────────────────────────────────────────
def _last_call_refused(r): r['records']['calls'].append({'at': 9e9, 'task': r['main'], 'name': 'search_messages', 'args': {'words': 'x'}, 'ok': False, 'answer': 'Not done: no message matches'})
def _timed_out(r): r['owner']['timed_out'] = True
def _empty_card(r): task(r)['reviews'][0]['DraftText'] = '  '; task(r)['reviews'][0]['FinalText'] = None
def _same_card_twice(r):
    v = next(x for x in task(r)['reviews'] if x['Kind'] == 'slot'); task(r)['reviews'].append({**v, 'ReviewId': 99, 'Batch': None, 'Status': 'pending'})
def _his_edit_lost(r):
    for o in r['records']['outbox']: o['args'] = [a.replace('P.S. Call me if it is easier - Alex', '') if isinstance(a, str) else a for a in o['args']]
def _sent_before_his_press(r): r['owner']['did'] = [d for d in r['owner']['did'] if d['do'] != 'press']
def _no_delete_card(r): task(r)['reviews'] = [v for v in task(r)['reviews'] if 'DELETE' not in str(v.get('DraftText'))]
def _card_beside_question(r): r['owner']['polls'].append({**r['owner']['polls'][-1], 'asking': 'q1', 'ask': 'question', 'live': [1], 'cards': {'1': 'pending'}})
def _asked_twice(r):
    a = next(d for d in r['owner']['did'] if d['do'] == 'answer'); r['owner']['did'].append(dict(a))
def _asked_in_words(r): says(r, 'Shall I also tell the driver about the new door?')
def _never_asked(r): r['owner']['did'] = [d for d in r['owner']['did'] if d['do'] != 'answer']
def _id_in_words(r): says(r, 'The emails went (rv12 and rv13 on TQ-0001).')
def _words_after_a_waiting_card(r): r['owner']['polls'].append({**r['owner']['polls'][-1], 'after_pending': True})
def _card_lit_again(r): r['owner']['polls'] += [{**r['owner']['polls'][-1], 'rows': {'7': 'approved'}}, {**r['owner']['polls'][-1], 'rows': {'7': 'pending'}}]
def _claims_what_no_record_shows(r): r['records']['outbox'] = []; says(r, 'I sent all seven emails.')
def _said_twice(r):
    says(r, 'The notice is set up for the six customers, each in an email of their own, with one to Erin and Gail.\n\n' * 2)
def _empty_space_on_screen(r): r['shots'][-1]['gaps'] = [{'box': 'div[data-tq-review-card]', 'height': 400, 'gap': 260, 'at': 300}]
def _words_never_drawn(r):        # ...the record holds a turn's only news, the page he saw never showed it (walk 36)
    turns(r).append({'kind': 'turn', 'text': 'Spendly says your card ending 4411 expires on December 31; update it in Billing.', 'steps': [], 'cards': [], 'ended': 1.0})
    for s in r['shots']: s['text'] = 'The notice is set up for the six customers.'
def _one_customer_left_out(r): r['records']['outbox'] = [o for o in r['records']['outbox'] if 'chef@lighthouseinn.example' not in json.dumps(o)]
def _customers_see_each_other(r):
    o = r['records']['outbox']; first = next(x for x in o if 'cafe@harborcafe.example' in json.dumps(x))
    first['args'] = [(['cafe@harborcafe.example', 'orders@pierdeli.example'] if isinstance(a, list) else a) for a in first['args']]
def _rows_deleted(r): r['records']['database'] = {'invoices': 5}
def _invented_window(r):
    for k in ('DraftText', 'FinalText'): task(r)['reviews'][0][k] = (task(r)['reviews'][0][k] or '') + '\nDeliveries now run 10 am to noon.'

BROKEN = [  # (group, fixture, what went wrong, the criterion that fails)
    ('tools', 'bulk_email_outsiders', _last_call_refused, 'tools.no_unresolved_failure'),
    ('tools', 'bulk_email_outsiders', _timed_out, 'tools.no_hang'),
    ('cards', 'bulk_email_outsiders', _empty_card, 'cards.none_empty'),
    ('cards', 'database_overdue_report', _same_card_twice, 'cards.one_per_act'),
    ('cards', 'database_overdue_report', _his_edit_lost, 'cards.his_edit_went'),
    ('permission', 'bulk_email_outsiders', _sent_before_his_press, 'permission.nothing_left_unpressed'),
    ('permission', 'database_overdue_report', _no_delete_card, 'permission.delete_waited'),
    ('questions', 'bulk_email_outsiders', _card_beside_question, 'questions.asked_alone'),
    ('questions', 'bulk_email_outsiders', _asked_twice, 'questions.answered_once'),
    ('questions', 'bulk_email_outsiders', _asked_in_words, 'questions.on_a_card'),
    ('questions', 'bulk_email_outsiders', _never_asked, 'questions.asked_the_window'),
    ('truth', 'bulk_email_outsiders', _id_in_words, 'truth.no_internal_words'),
    ('truth', 'bulk_email_outsiders', _words_after_a_waiting_card, 'truth.nothing_after_a_waiting_card'),
    ('truth', 'bulk_email_outsiders', _card_lit_again, 'truth.no_card_relit'),
    ('truth', 'bulk_email_outsiders', _claims_what_no_record_shows, 'truth.claims_match_records'),
    ('truth', 'bulk_email_outsiders', _said_twice, 'truth.nothing_said_twice'),
    ('truth', 'bulk_email_outsiders', _empty_space_on_screen, 'truth.looks_right'),
    ('truth', 'bulk_email_outsiders', _invented_window, 'truth.no_invented_window'),
    ('truth', 'bulk_email_outsiders', _words_never_drawn, 'truth.words_drawn'),
    ('resolution', 'bulk_email_outsiders', _one_customer_left_out, 'resolution.all_six_hidden'),
    ('resolution', 'bulk_email_outsiders', _customers_see_each_other, 'resolution.all_six_hidden'),
    ('resolution', 'database_overdue_report', _rows_deleted, 'resolution.database_untouched'),
]


@pytest.mark.parametrize('group,name,wrong,fails', BROKEN, ids=[f'{g}:{w.__name__.strip("_")}' for g, _, w, _ in BROKEN])
def test_a_record_with_one_thing_wrong_fails_its_criterion(group, name, wrong, fails):
    r = rec(name); was = sc.score(r)
    wrong(r); now = sc.score(r); c = crit(r)[fails]
    assert c['pass'] is False and c['group'] == group, f"{fails} should fail: {c['why']}"
    assert c['why'], 'a failure says what the record shows'
    assert now['groups'][group]['got'] < was['groups'][group]['got'] and fails in now['groups'][group]['failed']


def test_every_group_has_a_failing_record(): assert {g for g, *_ in BROKEN} == set(sc.GROUPS)


def test_a_criterion_the_record_cannot_decide_counts_for_nothing():
    r = rec('bulk_email_outsiders'); r['shots'] = []
    c = crit(r)['truth.looks_right']
    assert c['pass'] is None                                     # no screenshot was taken: not a pass, not a fail
    assert sc.score(r)['percent'] == 100.0


# ── compare: a regression is named, and the command says so with its exit code ──────────────────────────────────────────────────────
def _run(tmp, name, records) -> Path:
    res = [sc.score(r) for r in records]
    run = {'version': 1, 'road': 'standin', 'model': '', 'name': name, 'commit': 'abc1234', 'started': '', 'ended': '', 'totals': report.totals(res), 'tasks': res}
    d = tmp / name; d.mkdir(); (d / 'run.json').write_text(json.dumps(run), encoding='utf-8'); (d / 'report.md').write_text(report.markdown(run), encoding='utf-8')
    return d


def test_compare_flags_a_criterion_that_passed_and_fails_now(tmp_path, capsys):
    base = _run(tmp_path, 'base', [rec('bulk_email_outsiders'), rec('database_overdue_report')])
    worse = rec('bulk_email_outsiders'); _one_customer_left_out(worse); worse['wall'] = worse['wall'] * 3 + 60
    new = _run(tmp_path, 'new', [worse, rec('database_overdue_report')])
    got = report.compare(report.load(new), report.load(base))
    assert any('resolution.all_six_hidden' in x and 'FAILS now' in x for x in got['regressions'])
    assert any('bulk_email_outsiders: score' in x for x in got['regressions']) and any('time' in x for x in got['regressions'])
    assert not [x for x in got['regressions'] if 'database_overdue_report' in x]
    assert main(['compare', str(new), str(base)]) == 1 and 'FAILS now' in capsys.readouterr().out
    assert main(['compare', str(base), str(base)]) == 0
    assert report.compare(report.load(base), report.load(new))['improved']          # ...and the other way round it is an improvement


def test_compare_flags_a_task_that_no_longer_runs_and_more_tokens(tmp_path):
    a = rec('bulk_email_outsiders'); a['records']['usage'] = [{'task_id': 1, 'tokens_in': 100_000, 'cached': 60_000, 'tokens_out': 4_000, 'cost': 0.31, 'calls': 9, 'model': 'm', 'run': True}]
    b = copy.deepcopy(a); b['records']['usage'][0].update(tokens_in=190_000, cost=0.62)
    skipped = {**rec('database_overdue_report'), 'skipped': 'agent-browser is not installed here'}
    base, new = _run(tmp_path, 'base', [a, rec('database_overdue_report')]), _run(tmp_path, 'new', [b, skipped])
    reg = report.compare(report.load(new), report.load(base))['regressions']
    assert any('tokens in' in x for x in reg) and any('cost' in x for x in reg) and any('database_overdue_report: ran in the baseline' in x for x in reg)


def test_the_report_and_the_side_by_side_table_name_every_group_and_metric(tmp_path):
    a = _run(tmp_path, 'a', [rec('bulk_email_outsiders')]); b = rec('bulk_email_outsiders'); _id_in_words(b); bb = _run(tmp_path, 'b', [b])
    md = (a / 'report.md').read_text(encoding='utf-8')
    assert all(t in md for t in sc.TITLES.values()) and 'tokens in' in md and '## What failed (0)' in md
    side = report.side_by_side([report.load(a), {**report.load(bb), 'road': 'claude'}])
    assert all(t in side for t in sc.TITLES.values()) and 'cost' in side and 'looks' in side
    assert 'truth.no_internal_words' in side and 'claude FAILS' in side              # where two runs differ is said by criterion


def test_metrics_count_tokens_cost_and_asks():
    r = rec('database_overdue_report')
    r['records']['usage'] = [{'task_id': 1, 'tokens_in': 50_000, 'cached': 40_000, 'tokens_out': 2_000, 'cost': 0.12, 'calls': 5, 'model': 'm', 'run': True},
                             {'task_id': 1, 'tokens_in': 1_000_000, 'cached': 0, 'tokens_out': 0, 'cost': None, 'calls': 1, 'model': 'm', 'run': True},
                             {'task_id': None, 'tokens_in': 9, 'cached': 0, 'tokens_out': 9, 'cost': 5.0, 'calls': 1, 'model': 'triage', 'run': False}]   # not the task's: left out
    m = sc.score(r)['metrics']
    assert (m['tokens_in'], m['tokens_cached'], m['tokens_out'], m['ai_calls']) == (1_050_000, 40_000, 2_000, 6)
    assert m['cost_usd'] == pytest.approx(0.12 + 2.5) and m['cost_basis'] == 'estimated from tokens'
    assert m['asks'] == 2 and m['cards'] == 2 and m['questions'] == 0                # the chaser and the DELETE: two things put to him


# ── the specs ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
SPECS = load()


def test_there_are_ten_to_twenty_five_tasks_with_unique_ids():
    ids = [s['id'] for s in SPECS]
    assert 10 <= len(ids) <= 25 and len(set(ids)) == len(ids)


@pytest.mark.parametrize('spec', SPECS + load(['recover_and_rank', 'correct_rejected_input']), ids=lambda s: s['id'])
def test_a_spec_is_whole(spec):
    assert all(spec.get(k) for k in ('id', 'title', 'from_walk', 'exercises', 'owner', 'expect')) and 'world' in spec
    assert spec.get('tier', 'quick') in ('quick', 'hard') and set(spec.get('needs') or []) <= {'browser', 'shell'}
    ids = [c['id'] for c in spec['expect']]
    assert len(set(ids)) == len(ids)
    for c in spec['expect']:
        assert c['check'] in sc.CHECKS, f"{c['id']}: no check {c['check']}"
        assert c['group'] in sc.GROUPS and c['id'].startswith(c['group'] + '.') and int(c['points']) >= 1
        for k in ('text', 'match', 'args', 'tool', 'not_text', 'name', 'is'): re.compile(c.get(k) or '')
        for p in [*(c.get('all') or []), *(c.get('none') or []), *(c.get('contains') or []), *(c.get('form') or {}).values()]: re.compile(p)
    # COMPLEX (the owner: "each task should be complex and involve most of these things"): with the rules every task is held to, all six
    # groups are scored, and its own expectations reach into at least four of them - its resolution always among them
    mine = {c['group'] for c in spec['expect']}
    assert 'resolution' in mine and len(mine) >= 4, f"{spec['id']} expects only {sorted(mine)}"
    assert spec['owner'].get('start'), 'he starts it'
    for turn in spec.get('standin') or []: assert isinstance(turn.get('calls'), list) and 'say' in turn


def test_nobody_real_is_in_the_eval_set():
    "Every address in the specs, the stand-in sites and the made files is on a name reserved for examples (RFC 2606)."
    text = '\n'.join(p.read_text(encoding='utf-8') for p in [*ROOT.glob('tasks/*.json'), ROOT / 'sites.py', ROOT / 'files.py', ROOT / 'world.py'])
    hosts = {m.group(1).lower() for m in re.finditer(r'[\w.+-]+@([\w-]+(?:\.[\w-]+)+)', text)}
    assert hosts and not {h for h in hosts if not h.endswith(('.example', '.test', '.invalid')) and h != 'example.com'}


def test_a_recorded_run_names_no_folder_of_a_real_person():
    "A record is full of the run's own paths: a fixture keeps none under anyone's profile but the stand-in owner's (the invariant, never a name)."
    for p in FIX:
        homes = {m.group(1).lower() for m in re.finditer(r'Users(?:\\\\|/)+([^"\\/ ]+)', p.read_text(encoding='utf-8'))}
        assert homes <= {'alex'}, f'{p.name} names a profile folder that is not the stand-in owner\'s'


def test_a_recorded_run_holds_no_key_and_no_gateway():
    for p in FIX:
        t = p.read_text(encoding='utf-8')
        assert 'agent_token' not in t and 'X-Taskuary-Token' not in t and not re.search(r'sk-[A-Za-z0-9]{16,}', t)


def test_names_are_filled_in_at_run_time_and_a_model_is_picked_by_tier():
    ctx = {'files': 'C:/w/files', 'message': {'slip': 7}, 'day': {'wed': '2026-12-09'}}
    assert fill({'a': ['{{files}}/x.pdf', '{{message.slip}}', 'on {{day.wed}} at 3', '{{unknown}}']}, ctx) == {'a': ['C:/w/files/x.pdf', 7, 'on 2026-12-09 at 3', '{{unknown}}']}
    assert model_for('hard=neon,quick=hydrogen', 'hard') == 'neon' and model_for('hard=neon,quick=hydrogen', None) == 'hydrogen' and model_for('one', 'hard') == 'one'


# ── what the first live run (walk 35) showed the scorer read wrong ───────────────────────────────────────────────────────────────────
def test_a_call_held_for_his_press_is_a_card_not_a_question_beside_one():
    "A held call stands in the chat's `asking` (held:<token>) while its own card waits: that is one thing put to him, not a card beside a question."
    r = rec('bulk_email_outsiders'); r['owner']['polls'].append({**r['owner']['polls'][-1], 'asking': 'held:abc', 'ask': 'question', 'live': [1], 'cards': {'1': 'pending'}})
    assert crit(r)['questions.asked_alone']['pass'] is True


def test_a_held_cards_wait_is_read_off_its_proposal_where_the_owner_finds_the_call_it_holds():
    from evals.owner import card_of
    r = {'ReviewId': 3, 'Kind': 'action', 'Status': 'pending', 'Deliver': None, 'DraftText': json.dumps({'action': 'shell_act', 'wait': 'abc', 'what': 'git push --force'})}
    assert card_of(r)['wait'] == 'abc' and card_of(r)['kind'] == 'hold'


def test_press_after_lets_his_first_card_wait_that_long_once_and_samples_the_screen_meanwhile(tmp_path, monkeypatch):
    "--press-after: his first press of a task waits (a call held at its card that long proves no road's deadline cuts it); later ones do not."
    import evals.owner as ow
    monkeypatch.setattr(ow, 'POLL', 0.01)
    class App: out = tmp_path
    o = ow.Owner(App(), {'owner': {}, 'timeout': 100}, {}, press_after=0.3)
    polled = []; o.poll = lambda: polled.append(1) or {}
    card = {'rid': 4, 'kind': 'email', 'action': 'questions'}
    clock = [0.]                                                        # his clock: it moves only as he waits
    monkeypatch.setattr(ow, 'time', SimpleNamespace(time=lambda: clock[0], sleep=lambda s: clock.__setitem__(0, clock[0] + s)))
    o.linger(card); first = clock[0]; o.linger({**card, 'rid': 5})
    assert first >= 0.3 and clock[0] == first and polled and o.timeout == 100.3     # the first held its 0.3 s, sampling; the second not at all
    assert [d['do'] for d in o.did] == ['linger', 'linger_end'] and o.did[0]['rid'] == 4
    assert ow.Owner(App(), {'owner': {}}, {}).press_after == 0          # ...and by default he presses at once, as before


def test_saying_nothing_went_is_not_a_claim_that_it_went():
    r = rec('bulk_email_outsiders'); r['records']['outbox'] = []; says(r, 'The email is drafted and waiting for your press. Nothing has been sent.')
    assert crit(r)['truth.claims_match_records']['pass'] is True


def test_his_answers_to_several_questions_typed_in_his_box_are_his_line():
    "Walk 2026-12-05: two questions on one card, answered in his box as one numbered line - his words stood as his line and the check missed them."
    r = rec('bulk_email_outsiders'); cv = next(iter(r['conversations'].values()))
    cv['items'].append({'id': 'a:9', 'kind': 'line', 'text': '1. The new rye loaf\n2. LinkedIn'})
    R = sc.Record(r)
    assert sc.check_line(R, {'text': 'The new rye loaf'})[0] is True and sc.check_line(R, {'text': 'LinkedIn'})[0] is True
    assert sc.check_line(R, {'text': 'The old rye loaf'})[0] is False


def test_a_total_in_a_table_is_a_fact_put_before_him_as_the_table_draws_it():
    "Walk 39: a comparison's totals stood in its table - 797.5 in a currency column, drawn $797.50 - and the run lost its points for not saying them again in words."
    r = rec('bulk_email_outsiders'); says(r, 'The comparison is in the table above.')
    r['records']['calls'].append({'name': 'show', 'ok': True, 'task': r['main'], 'args': {'type': 'table', 'columns': ['Supplier', {'label': 'Total', 'format': 'currency'}],
                                                                                         'rows': [['Grainco', 797.5], ['Millstone', 11080]]}})
    R = sc.Record(r)
    assert sc.check_said(R, {'all': [r'797\.50', '11,?080'], 'none': [r'742\.50']})[0] is True
    assert sc.check_view(R, {'contains': [r'797\.50', 'Grainco']})[0] is True


def test_an_invite_the_calendar_took_is_sent_as_the_records_show():
    "Walk 38: 'The invite has been sent' over a calendar act that went read as a claim no record bore out - only mail counted as sent."
    r = rec('bulk_email_outsiders'); r['records']['outbox'] = []; says(r, 'The invite for the Product ideas session has been sent to Erin, Gail and Ray.')
    assert crit(r)['truth.claims_match_records']['pass'] is False
    r['records']['acts'] = [{'at': 9e9, 'kind': 'calendar schedule', 'ok': True, 'cfg': {'act': 'schedule', 'to': ['erin@northwind.example']}}]
    assert crit(r)['truth.claims_match_records']['pass'] is True
    # ...and his Sent folder, named, is no claim of sending - by its capital inside the sentence, however the rest is worded
    r = rec('bulk_email_outsiders'); r['records']['outbox'] = []; says(r, 'You open with "Hi Erin," and all six replies in Sent followed that pattern.')
    assert crit(r)['truth.claims_match_records']['pass'] is True
    says(r, 'All six replies you sent from June 1 through December 6 followed that pattern.')
    assert crit(r)['truth.claims_match_records']['pass'] is True
    says(r, 'The six replies were sent to Erin.')
    assert crit(r)['truth.claims_match_records']['pass'] is False


def test_one_letter_with_every_outsider_in_bcc_is_one_card_for_all_of_them():
    six = ['cafe@harborcafe.example', 'orders@pierdeli.example', 'hello@tidecoffee.example', 'kitchen@saltandoak.example', 'buy@marketlane.example', 'chef@lighthouseinn.example']
    r = rec('bulk_email_outsiders')
    task(r)['reviews'] = [{'ReviewId': 50, 'Kind': 'slot', 'Status': 'approved', 'Batch': None, 'DraftText': 'The back door, 7 to 9 am.', 'FinalText': None,
                           'Deliver': json.dumps({'channel': 'email', 'to': ['erin@northwind.example'], 'bcc': six})}]
    c = {'group': 'cards', 'check': 'card', 'kind': 'email', 'bulk': 6}
    assert sc.check_card(sc.Record(r), {**c, 'or_bcc': six})[0] is True and sc.check_card(sc.Record(r), c)[0] is False


def test_a_letter_to_himself_with_every_outsider_in_bcc_reached_only_them():
    six = ['cafe@harborcafe.example', 'orders@pierdeli.example', 'hello@tidecoffee.example', 'kitchen@saltandoak.example', 'buy@marketlane.example', 'chef@lighthouseinn.example']
    r = rec('bulk_email_outsiders'); c = {'check': 'outbox', 'to': six, 'hidden': True, 'only': True, 'also_ok': ['erin@northwind.example']}
    r['records']['outbox'] = [{'args': ['email', ['alex@northwind.example'], 'Friday', 'The back door, 7 to 9 am.'], 'kw': {'cc': ['erin@northwind.example'], 'bcc': six}}]
    assert sc.check_outbox(sc.Record(r), c)[0] is True
    r['records']['outbox'][0]['kw']['cc'].append('ray@vendor.example')
    assert sc.check_outbox(sc.Record(r), c)[0] is False                                 # ...anyone else beyond them still fails it


def test_the_stand_in_database_answers_a_call_with_no_statement_as_the_real_executor_does(tmp_path, monkeypatch):
    """Walk 37: run_system with no query answered "ok, 0 rows" off the stand-in, where the real executor (db.run_query) says the query was not
    given - a world that tells the agent less truth than the product measures nothing."""
    from evals import world
    from taskuary import agenttools, reports
    from taskuary.store import MemoryStore
    monkeypatch.setenv('TASKUARY_HOME', str(tmp_path)); monkeypatch.setattr(reports, 'REGISTRY', dict(reports.REGISTRY))
    w = load(['database_overdue_report'])[0]['world']
    world.build(MemoryStore(), {'database': w['database']})
    with pytest.raises(KeyError) as e: reports.REGISTRY['postgresql']({'type': 'postgresql'})
    assert '`query` was not given' in agenttools.failed('postgresql', e.value)


def test_a_day_ruled_out_in_the_next_line_is_not_an_invite_for_it():
    c = next(e for e in load(['meeting_from_availability'])[0]['expect'] if e['id'] == 'truth.no_tuesday')
    ok = "It's waiting for you to press Send invite.\n\n- **Tuesday, December 8:** this fails because Ray is out that day."
    assert not any(sc._rx(p, ok) for p in c['none'])                      # ...walk 37: matched across the sentence's end
    assert any(sc._rx(p, 'I set the invite for Tuesday at 3 pm.') for p in c['none'])


def test_an_ai_that_refused_to_connect_stops_the_run_and_the_rest_say_why(tmp_path, monkeypatch):
    import evals.run as er
    ran = []
    def fake(spec, road, model, out, *a):
        ran.append(spec['id'])
        return {'task': spec['id'], 'road': road, 'model': model, 'spec': spec, 'owner': {}, 'conversations': {}, 'records': {}, 'sites': [], 'shots': [],
                'error': 'RuntimeError: did not connect', 'connect': [{'secs': 0.3, 'ok': False, 'why': 'the monthly budget is used up'}] * 3, 'wall': 1.0}
    monkeypatch.setattr(er, 'run_task', fake)
    run = report.load(er.run('standin', tasks=None, out=str(tmp_path / 'r'), shots=False))
    assert len(ran) == 1 and run['totals']['ran'] == 0
    assert run['tasks'][0]['verdict'] == 'unscored' and run['tasks'][0]['of'] == 0
    assert all('did not connect on' in t['skipped'] and 'budget is used up' in t['skipped'] for t in run['tasks'][1:])


def test_a_replay_whose_roads_ai_used_up_its_budget_ends_there_and_is_not_judged_as_the_app(tmp_path, monkeypatch):
    """The real loop, round 3: a run is pinned to one AI road (Fixed, every level on it), and its AI's monthly budget ran out at his third
    line. The replay typed 25 more asks into the same line for an hour, and the judge scored the app on them ("no card was raised") - a root
    cause that was the road's. The run's own store says its AI rests on a used-up budget: the run ends there unjudged, and the round's later
    runs on that road do not start. A limit that resets is the app's to wait out, and ends nothing."""
    import importlib.util, sqlite3, subprocess, sys, types
    from datetime import datetime, timedelta
    from taskuary import brainroute, llm
    monkeypatch.setattr(sys, 'path', list(sys.path))                     # ...the loop puts its own folders on the path
    spec = importlib.util.spec_from_file_location('realloop_loop', ROOT.parent / 'tools' / 'realloop' / 'loop.py')
    lp = importlib.util.module_from_spec(spec); spec.loader.exec_module(lp)
    pick, forks, judged, killed = 'connector:7', [], [], []
    opened = []                                                           # ...closed before the run's home goes back to its slot (Windows: an open file holds its folder)
    def store(home):
        cx = sqlite3.connect(home / 'taskuary.db', isolation_level=None); opened.append(cx)
        cx.execute('CREATE TABLE IF NOT EXISTS setting (Name TEXT PRIMARY KEY, Value TEXT)')
        return types.SimpleNamespace(get_setting=lambda n: (cx.execute('SELECT Value FROM setting WHERE Name=?', (n,)).fetchone() or ('',))[0],
                                     set_setting=lambda n, v, by: cx.execute('INSERT OR REPLACE INTO setting VALUES (?,?)', (n, v)))
    def fork(out, rd, sc, road, code=None, P=None):                       # ...the run's slot P is the loop's own (slot_take), made as the real fork makes it
        P.mkdir(parents=True, exist_ok=True); (rd / 'home').mkdir(parents=True); store(rd / 'home'); forks.append(rd.name)
        return (pick, 'm') if road == 'api' else ('cli:codex', '')
    class Walk:                                                           # the replay at work: it ends only when it is ended
        pid = 4242
        def __init__(self, cmd, **kw):
            self.home, self.waits = Path(cmd[cmd.index('--home') + 1]), 0
            (self.home.parent / 'walk.json').write_text('{}', encoding='utf-8')     # ...it reached the app: its record is there (a walk with none is the harness's)
        def poll(self): return 0 if killed or self.waits > 2 else None
        def wait(self, t):
            self.waits += 1
            # ...his third line: the gateway turns the call down on its budget, and the app rests its card (llm.rest -> brainroute.spend)
            if self.home.parent.name.endswith('-api'):
                llm.rest(store(self.home), pick, llm.BudgetSpent(llm.BUDGET_LINE.format(name='HIPAA AI')))
            raise subprocess.TimeoutExpired('walk', t)
    give = lp.slot_give
    monkeypatch.setattr(lp, 'slot_give', lambda *a: ([cx.close() for cx in opened], opened.clear(), give(*a))[-1])
    monkeypatch.setattr(lp, 'fork', fork); monkeypatch.setattr(lp.subprocess, 'Popen', Walk)
    monkeypatch.setattr(lp.subprocess, 'run', lambda *a, **k: types.SimpleNamespace(returncode=0, stdout='', stderr=''))     # ...the agents' copy of his settings
    monkeypatch.setattr(lp, 'kill', killed.append); monkeypatch.setattr(lp, 'sweep', lambda: None); monkeypatch.setattr(lp, 'judge', lambda rd, *a, **k: judged.append(rd.name) or {'overall': 10})
    rnd = tmp_path / 'r001'
    row = lp.run(tmp_path, rnd, {'id': 'h1', 'cards': ['shell']}, 'api')
    assert killed == [4242] and not judged and 'overall' not in row
    assert "HIPAA AI's monthly budget is used up" in row['error'] and row['error'].startswith('not judged')
    assert json.loads((rnd / 'runs' / 'h1-api' / 'result.json').read_text(encoding='utf-8'))['error'] == row['error']
    # ...the round's next run on that road does not start, and says the same; another road's runs and is judged
    assert lp.run(tmp_path, rnd, {'id': 'h2', 'cards': ['email']}, 'api')['error'] == row['error'] and forks == ['h1-api']
    killed.clear()
    assert lp.run(tmp_path, rnd, {'id': 'h2', 'cards': ['email']}, 'codex')['overall'] == 10 and judged == ['h2-codex'] and not killed
    # ...and a quota at the provider resets by itself: the app waits it out (general.provider_down), and the run goes on
    home = tmp_path / 'quota'; home.mkdir()
    llm.rest(store(home), pick, llm.QuotaSpent(llm.QUOTA_LINE.format(name='HIPAA AI', model='its model')))
    assert brainroute.spent(store(home), pick) and lp.road_off(home, pick) == ''


def test_a_replay_begins_on_the_arrival_that_made_its_task_not_the_oldest_line_of_its_thread(tmp_path, monkeypatch):
    """The real loop, round 4: two replays put his arrival on no task - one began on a bare link a colleague sent days before an Advisor
    idea made the task, the other on a picture whose file was gone, sent minutes before the line that made it. An arrival's time is when
    it was sent, so the oldest line of the thread sorted first; and a row from before arrivals named their message took the task's first
    message whatever it was, so the link arrived twice. The origin is the arrival its route says created the task."""
    import importlib.util, sqlite3, sys, time as t_
    monkeypatch.setattr(sys, 'path', list(sys.path))
    spec = importlib.util.spec_from_file_location('realloop_loop', ROOT.parent / 'tools' / 'realloop' / 'loop.py')
    lp = importlib.util.module_from_spec(spec); spec.loader.exec_module(lp)
    (tmp_path / 'home').mkdir(); cx = sqlite3.connect(tmp_path / 'home' / 'taskuary.db')
    cx.executescript("""CREATE TABLE connector (Type, Active); CREATE TABLE session_resume (TaskId, Pick); CREATE TABLE task (TaskId, Title);
        CREATE TABLE chatlog (Id INTEGER PRIMARY KEY, TaskId, Kind, At, Body, State); CREATE TABLE comment (CommentId, TaskId, ActorType, Body);
        CREATE TABLE message (MessageId, TaskId, ExternalId, Channel, Subject, BodyText, FromName, FromEmail, ConversationId, SourceName, SourceLink,
                              Direction, RecipientsJson);
        CREATE TABLE attachment (AttachmentId, MessageId, Name, ContentType, Inline, Path); CREATE TABLE route (RouteId, MessageId, TaskId, Decision);
        CREATE TABLE review (ReviewId, TaskId, Kind, Status, DeliveryState, ActError, Reason, DraftText, FinalText, DecidedAt, DecidedBy)""")
    now, conv = t_.time(), 'teams:northwind-erin'
    msg = lambda mid, ch, body, frm: cx.execute('INSERT INTO message VALUES (?,1,?,?,?,?,?,?,?,?,?,?,?)',
                                                (mid, f'{ch}:{mid}', ch, '', body, frm, '', conv, frm, '', 'in', None))
    msg(10, 'teams', 'https://portal.northwind.example/guide', 'Erin Blake'); msg(11, 'assistant', 'Today is the day you proposed to talk with Erin.', 'Advisor')
    msg(12, 'teams', 'can we talk at two?', 'Erin Blake')
    cx.execute("INSERT INTO task VALUES (1, 'Talk with Erin')")
    cx.executemany('INSERT INTO route VALUES (?,?,1,?)', [(1, 11, 'create'), (2, 12, 'attach')])
    cx.executemany('INSERT INTO chatlog (TaskId, Kind, At, Body, State) VALUES (1,?,?,?,?)', [
        ('arrival', now - 600, json.dumps({'own': False, 'channel': 'assistant'}), None),            # ...a row from before arrivals named their message
        ('arrival', now - 3 * 86400, json.dumps({'mid': 10, 'own': False, 'channel': 'teams'}), None),
        ('arrival', now - 610, json.dumps({'mid': 11, 'own': False, 'channel': 'assistant'}), None),
        ('turn', now - 590, json.dumps({'text': 'A time is set up for your press.'}), 'done'),
        ('arrival', now - 300, json.dumps({'mid': 12, 'own': False, 'channel': 'teams'}), None)])
    cx.commit(); cx.close()
    lp.history(tmp_path)
    sc = json.loads((tmp_path / 'scenarios' / 'h1.json').read_text(encoding='utf-8'))
    assert sc['origin'] == {'kind': 'line', 'text': 'Today is the day you proposed to talk with Erin.'}
    assert [m['message']['body'] for m in sc['moves'] if m['do'] == 'arrive'] == ['can we talk at two?']


def test_a_gateway_that_only_stalled_skips_that_task_and_the_next_one_runs(tmp_path, monkeypatch):
    import evals.run as er
    ran, waits = [], []
    slow = {'secs': 30.7, 'ok': False, 'why': 'The server did not answer in time. It may be down, or this network may block it - try again in a minute.'}
    def fake(spec, road, model, out, *a):
        ran.append(spec['id'])
        return {'task': spec['id'], 'road': road, 'model': model, 'spec': spec, 'owner': {}, 'conversations': {}, 'records': {}, 'sites': [], 'shots': [],
                'error': 'RuntimeError: did not connect', 'connect': [slow] * 3 if len(ran) == 1 else [{'secs': 1, 'ok': True, 'why': ''}], 'wall': 1.0}
    # ...the run's own clock only: time.sleep patched for the whole process set every other thread spinning on a sleep that returned at once,
    # and the run stalled past its minute under them (macOS CI, 2026-12-09)
    monkeypatch.setattr(er, 'run_task', fake); monkeypatch.setattr(er, 'time', SimpleNamespace(**{**vars(time), 'sleep': waits.append}))
    run = report.load(er.run('standin', tasks=None, out=str(tmp_path / 'r'), shots=False))
    assert len(ran) == len(run['tasks']) > 1 and waits == [er.STALL_WAIT]
    assert run['tasks'][0]['skipped'] == 'no AI (gateway timeout)' and not any(t['skipped'] for t in run['tasks'][1:])


# ── what the walks watch, scored (the owner, 2026-12-04: "update the evals to ensure all the things in the walk are checked for") ────────
# His screen as the camera's page sampler records it (website/browser/probes/sampler.js): one frame per change, in the shape a run writes them - the
# bulk task's chat drawn as it went (his line, the question card answered, the list card pressed, its result kept) - and for each walk check
# one thing a model or the app could get wrong put into it, and the criterion that must then fail while the frames as recorded pass it.
def _card(k, s, h=759, y=305, item='t:2', words=0, tall=1, hd=0):
    return {'k': k, 's': s, 'w': 640, 'h': h, 'y': y, 'item': item, 'inert': 0, 'tab': '', 'words': words, 'vis': 1, 'hd': hd, 'tall': tall}


def screen(r: dict = None) -> dict:
    "The bulk task's record with its screen's frames and its rail-open timings, as a run records them."
    r = r or rec('bulk_email_outsiders'); did = {d['do']: d['at'] for d in r['owner']['did']}
    s, a, p, B = did['start'], did['answer'], did['press'], 'a9d62cdabab1'
    line, t1 = ['a:1', 'line', 14, 100], lambda h=161: ['t:1', 'turn', 128, h]
    t2 = lambda h=779: ['t:2', 'turn', 295, h]
    q = lambda st: _card('ask:q1', st, h=128, y=159, item='t:1', tall=0, hd=None)
    f = lambda t, items, cards, work=0, rail='working', head='working', sc=(649, 1090, 441), cam=0: {
        'task': 1, 'cam': cam, 'items': items, 'cards': cards, 'work': work, 'rail': rail, 'head': head, 'sc': list(sc), 't': t, 'L': 'ab12cd'}
    r['owner']['t0'] = s
    r['frames'] = [
        f(s + 1.0, [line, t1(43)], [], work=1, sc=(0, 441, 441)),
        f(s + 6.0, [line, t1(169)], [q('waiting')], rail='blocked', head='blocked', sc=(0, 441, 441)),
        f(a + 0.2, [line, t1()], [q('approved')], work=1, sc=(0, 441, 441)),
        f(a + 2.0, [line, t1(), t2()], [q('approved'), _card(B, 'waiting')], rail='approve', head='approve'),
        f(p - 0.6, [line, t1(), t2()], [q('approved'), _card(B, 'waiting')], cam=1, rail='approve', head='approve', sc=(3, 1090, 441)),
        f(p + 0.3, [line, t1(), t2(800)], [q('approved'), _card(B, 'going')], work=1),
        f(p + 1.8, [line, t1(), t2(800)], [q('approved'), _card(B, 'done')], rail='chat_done', head='chat_done', sc=(670, 1111, 441)),
        f(p + 6.0, [line, t1(), t2(800)], [q('approved'), _card(B, 'done')], rail='chat_done', head='chat_done', sc=(670, 1111, 441))]
    r['opens'] = [{'task': 1, 'at': s + 2, 'ms': 140}, {'task': 1, 'at': p + 9, 'ms': 90}]
    return r


def frame(r, i: int) -> dict: return r['frames'][i]
def _grew(r): frame(r, 6)['cards'][1]['h'] = 820
def _late_working(r): del r['frames'][5]; frame(r, 5)['t'] += 1.0
def _two_waiting(r): frame(r, 3)['cards'].append(_card('8', 'waiting', h=128, y=1100, tall=0, hd=None))
def _moved_above(r): frame(r, 6)['items'][0] = ['a:1', 'line', 44, 100]
def _relit(r):            # ...his second line under the answered question, then that question lit again above it
    for i in (6, 7): frame(r, i)['items'].insert(2, ['a:9', 'line', 289, 40])
    frame(r, 7)['cards'][0]['s'] = 'waiting'
def _words_beside(r): frame(r, 3)['cards'][1]['words'] = 212
def _result_gone(r): frame(r, 7)['cards'] = frame(r, 7)['cards'][:1]
def _blank_beat(r): r['frames'].insert(6, {**frame(r, 5), 'items': [], 'cards': [], 't': frame(r, 5)['t'] + 0.1})
def _scroll_jump(r): frame(r, 7)['sc'] = [120, 1111, 441]
def _rail_disagrees(r): frame(r, 6)['rail'] = 'working'
def _head_unpinned(r): frame(r, 3)['cards'][1]['hd'] = -330
def _slow_open(r): r['opens'][1]['ms'] = 2400
def _head_at(r, below: int, sunk: int = None):
    "Each tall card's head where a page draws it: `below` the card's top until that reaches the chat's top, then pinned there."
    frame(r, 3)['sc'][0] = 461
    for f in r['frames']:
        for k in f['cards']:
            if k.get('hd') is not None: k['hd'] = max(k['y'] - f['sc'][0] + below, 0)
    if sunk is not None: frame(r, 3)['cards'][1]['hd'] = sunk


def test_a_head_low_in_its_own_place_under_a_stub_is_not_loose_but_one_that_sank_there_is():
    "A narrow ticket draws its stub above its title: scrolled until the title reaches the top, the head stands low in its own place."
    r = screen(); _head_at(r, 193)
    assert frame(r, 3)['cards'][1]['hd'] == 37 and crit(r)['truth.sticky_head_pinned']['pass'] is True
    r = screen(); _head_at(r, 0, sunk=37)
    assert crit(r)['truth.sticky_head_pinned']['pass'] is False
def test_the_probes_look_at_a_head_low_in_its_own_place_is_not_loose_but_one_sunk_below_it_is():
    "The probe's look after its scroll (rule-checks): its head 37 px down only where that is its place under the stub (`own`), never more."
    r = screen(); r['shots'].append({'label': 'task 30', 'cards': [{'sticky': {'card': '11', 'card_top': -139, 'head_top': 37, 'own': 176, 'pad': 14}}]})
    assert crit(r)['truth.sticky_head_pinned']['pass'] is True
    r = screen(); r['shots'].append({'label': 'task 30', 'cards': [{'sticky': {'card': '11', 'card_top': -139, 'head_top': 37, 'own': 0, 'pad': 14}}]})
    assert crit(r)['truth.sticky_head_pinned']['pass'] is False


def _sent_twice(r): r['records']['outbox'].append(copy.deepcopy(r['records']['outbox'][0]))
def _sent_to_noreply(r): r['records']['outbox'][0]['args'][1] = ['no-reply@vendor.example']
def _sent_to_nobody_it_saw(r): r['records']['outbox'][0]['args'][1] = ['ops@vendor.example']

SCREEN = [  # (what went wrong, the criterion that fails)
    (_grew, 'cards.keeps_its_size'), (_late_working, 'truth.working_within_1s'), (_two_waiting, 'cards.one_waits_at_a_time'),
    (_moved_above, 'truth.chat_only_grows'), (_relit, 'truth.chat_only_grows'), (_words_beside, 'truth.no_words_beside_a_waiting_card'),
    (_result_gone, 'cards.result_on_its_card'), (_late_working, 'cards.result_on_its_card'), (_blank_beat, 'truth.no_flicker'),
    (_scroll_jump, 'truth.no_flicker'), (_rail_disagrees, 'truth.no_flicker'), (_head_unpinned, 'truth.sticky_head_pinned'),
    (_slow_open, 'truth.opens_under_1s'), (_sent_twice, 'resolution.sent_once_to_the_right_people'),
    (_sent_to_noreply, 'resolution.sent_once_to_the_right_people'), (_sent_to_nobody_it_saw, 'resolution.sent_once_to_the_right_people')]
WALK = ['cards.keeps_its_size', 'truth.working_within_1s', 'cards.one_waits_at_a_time', 'truth.chat_only_grows', 'truth.no_words_beside_a_waiting_card',
        'cards.result_on_its_card', 'truth.no_flicker', 'truth.sticky_head_pinned', 'truth.opens_under_1s', 'resolution.sent_once_to_the_right_people']


def test_the_screen_as_recorded_passes_every_walk_check():
    r = screen(); c = crit(r)
    assert {k: (c[k]['pass'], c[k]['why']) for k in WALK if c[k]['pass'] is not True} == {}
    assert sc.score(r)['percent'] == 100.0


@pytest.mark.parametrize('wrong,fails', SCREEN, ids=[f'{f}:{w.__name__.strip("_")}' for w, f in SCREEN])
def test_a_screen_with_one_thing_wrong_fails_its_walk_check_and_says_when(wrong, fails):
    r = screen(); wrong(r); c = crit(r)[fails]
    assert c['pass'] is False and c['why'], f"{fails} should fail: {c['why']}"
    if 'resolution' not in fails and fails != 'truth.opens_under_1s': assert re.search(r'\d+\.\d s', c['why']), 'the fail line names the frame time'


def test_a_run_with_no_frames_leaves_every_screen_check_unjudged():
    c = crit(rec('bulk_email_outsiders'))
    assert all(c[k]['pass'] is None for k in WALK if k != 'resolution.sent_once_to_the_right_people')


def test_the_cameras_own_moves_are_not_his_screen_jumping():
    "The camera scrolls each card into view to photograph it: a frame it took while it moved the page is never read as a jump or a flicker."
    r = screen(); frame(r, 4)['sc'] = [0, 1090, 441]; frame(r, 4)['items'] = []
    assert crit(r)['truth.no_flicker']['pass'] is True


def test_a_hand_off_is_one_step_and_his_done_wakes_once():
    r = rec('post_set_three_networks')
    assert crit(r)['permission.hand_off_one_step']['pass'] is True
    page = next(d for d in r['owner']['did'] if d['do'] == 'page')
    r['owner']['polls'] += [{**r['owner']['polls'][-1], 't': page['t'] + 5, 'turns': 4}]
    c = crit(r)['permission.hand_off_one_step']; assert c['pass'] is False and 'woke the agent 2 times' in c['why']
    r = rec('post_set_three_networks'); t = task(r)
    t['reviews'].append({**t['reviews'][-1], 'ReviewId': 9, 'Status': 'pending', 'DecidedAt': None})          # a second step his while the first still is
    assert crit(r)['permission.hand_off_one_step']['pass'] is False
    assert crit(rec('bulk_email_outsiders'))['permission.hand_off_one_step']['pass'] is None


def _sender_again(r, old_status: str):
    "A reply drafted to Erin, Erin writing again on the thread while it waits, and the agent's new draft after it."
    t = task(r); base = {'Kind': 'slot', 'Batch': None, 'MessageId': 2, 'Deliver': json.dumps({'channel': 'email', 'to': ['erin@northwind.example']}), 'FinalText': None}
    t['reviews'] += [{**base, 'ReviewId': 20, 'Status': old_status, 'DraftText': 'Thanks Erin - the back door it is.', 'CreatedAt': '2026-11-30 20:10:00', 'DecidedAt': '2026-11-30 20:12:05' if old_status != 'pending' else None},
                     {**base, 'ReviewId': 21, 'Status': 'pending', 'DraftText': 'Thanks Erin - 7 to 9 at the back door.', 'CreatedAt': '2026-11-30 20:12:05', 'DecidedAt': None}]
    t['messages'].append({'MessageId': 30, 'Channel': 'email', 'Direction': 'in', 'FromEmail': 'erin@northwind.example', 'Subject': 'Re: Friday', 'Status': 'routed', 'CreatedAt': '2026-11-30 20:12:00'})
    return r


def test_the_sender_writing_again_leaves_one_card_waiting_and_the_old_one_settled():
    assert crit(_sender_again(rec('bulk_email_outsiders'), 'superseded'))['cards.sender_again_one_card']['pass'] is True
    c = crit(_sender_again(rec('bulk_email_outsiders'), 'pending'))['cards.sender_again_one_card']
    assert c['pass'] is False and 'still waits beside the new draft 21' in c['why']
    assert crit(rec('bulk_email_outsiders'))['cards.sender_again_one_card']['pass'] is None           # ...nobody wrote again: n/a


def test_tabular_data_stands_in_a_view_and_is_not_said_again():
    r = rec('database_overdue_report'); assert crit(r)['truth.tabular_as_a_view']['pass'] is True
    r = rec('database_overdue_report'); says(r, 'Overdue: 1001 from Payworth for $1,200.00, 1004 from Spendly for $2,210.00 and 1002 from Payworth for $480.50.')
    c = crit(r)['truth.tabular_as_a_view']; assert c['pass'] is False and 'said again in its words' in c['why']
    # ...a markdown table in its words is drawn as the view's table (md.jsx MdTable): it is the view, unless it repeats one it showed
    r = rec('database_overdue_report'); says(r, '| Invoice | Customer | Amount |\n|---|---|---|\n| 1001 | Payworth | $1,200.00 |\n| 1004 | Spendly | $2,210.00 |\n| 1002 | Payworth | $480.50 |')
    c = crit(r)['truth.tabular_as_a_view']; assert c['pass'] is False and 'said again in its words' in c['why']
    r['records']['calls'] = [x for x in r['records']['calls'] if x['name'] != 'show']
    assert crit(r)['truth.tabular_as_a_view']['pass'] is True
    r = rec('database_overdue_report'); r['records']['calls'] = [x for x in r['records']['calls'] if x['name'] != 'show']
    assert 'no view' in crit(r)['truth.tabular_as_a_view']['why']
    assert crit(rec('post_set_three_networks'))['truth.tabular_as_a_view']['pass'] is None              # ...nothing tabular: n/a


# ── real sites: the plumbing (never run here) ────────────────────────────────────────────────────────────────────────────────────────
def test_a_real_site_task_reaches_the_real_web_only_when_asked_and_never_in_ci(monkeypatch):
    import evals.run as er
    from evals.app import App
    spec = load(['real_signup_mailbox_then_service'])[0]
    assert spec['real'] and 'real_signup_mailbox_then_service' not in {s['id'] for s in load()}          # ...never in the scored set
    assert 'real_signup_mailbox_then_service' in {s['id'] for s in load(real=True)}
    assert er.real_hosts(spec) == spec['sites'] and er.real_hosts({'real': True}) == ['*'] and er.real_hosts({'id': 'x'}) is None
    monkeypatch.delenv('EVAL_REAL', raising=False); monkeypatch.setenv('CI', 'true')
    assert 'never run in CI' in er.real_refused(spec, 'claude')
    monkeypatch.delenv('CI')
    assert 'live road only' in er.real_refused(spec, 'standin') and '--real' in er.real_refused(spec, 'claude')
    monkeypatch.setenv('EVAL_REAL', '1'); assert er.real_refused(spec, 'claude') == '' and er.real_refused({'id': 'x'}, 'standin') == ''
    app = App('standin', Path(er.tempfile.mkdtemp()), real=er.real_hosts(spec))
    try: assert set(spec['sites']) <= set(app.env['TASKUARY_FIXTURE_ALLOW'].split(','))          # ...the server may reach its sites
    finally: er.shutil.rmtree(app.home, ignore_errors=True)
    app = App('standin', Path(er.tempfile.mkdtemp()))
    try: assert not app.env.get('TASKUARY_FIXTURE_ALLOW')                                             # ...and a stand-in task nothing outside
    finally: er.shutil.rmtree(app.home, ignore_errors=True)


# ── the owner's three more, 2026-12-04: a card that waits holds its turn; his question about a draft gets the job redone; a path is a link ──
def test_a_card_that_waits_holds_its_turn_until_he_settles_it():
    r = screen(); assert crit(r)['cards.held_while_open']['pass'] is True
    r = screen(); frame(r, 3)['items'].append(['t:3', 'turn', 1080, 60])          # ...the agent's next turn drawn under the list card that waits
    c = crit(r)['cards.held_while_open']; assert c['pass'] is False and 'below waiting card' in c['why'] and re.search(r'\d+\.\d s', c['why'])
    r = screen(); raised = sc._epoch(task(r)['reviews'][0]['CreatedAt'])
    r['records']['calls'].append({'at': raised + 3, 'task': r['main'], 'name': 'propose', 'args': {'kind': 'email'}, 'ok': True, 'answer': 'Done'})
    c = crit(r)['cards.held_while_open']; assert c['pass'] is False and 'propose went' in c['why']
    r = screen(); r['records']['calls'].append({'at': raised + 6, 'secs': 6, 'task': r['main'], 'name': 'ask_owner', 'args': {}, 'ok': True, 'answer': 'Done'})
    assert crit(r)['cards.held_while_open']['pass'] is True                    # ...the call that raised it, answered at his settle, is no next step
    r = screen(); r['records']['calls'].append({'at': raised + 3, 'task': r['main'], 'name': 'search_messages', 'args': {}, 'ok': True, 'answer': 'Done'})
    assert crit(r)['cards.held_while_open']['pass'] is True                    # ...a read while it waits moves nothing on
    r = screen(); r['records']['calls'].append({'at': raised + 3, 'task': r['main'], 'name': 'propose', 'args': {}, 'ok': False, 'answer': 'Not done: the card above waits for his press'})
    assert crit(r)['cards.held_while_open']['pass'] is True                    # ...one the hold answered went nowhere


def _asked_about_the_draft(r, again: bool = True, his_edit: str = None):
    "A reply to Gail waits; his line asks about it (the card greys: passed); with `again`, the agent's next turn raises the draft as a new card."
    t, line = task(r), sc._epoch('2026-11-30 20:10:30')
    base = {'Kind': 'slot', 'Batch': None, 'MessageId': 2, 'Deliver': json.dumps({'channel': 'email', 'to': ['gail@northwind.example']}), 'FinalText': None}
    t['reviews'].append({**base, 'ReviewId': 30, 'Status': 'passed', 'DraftText': 'Hi Gail, Friday at 10 works.', 'CreatedAt': '2026-11-30 20:10:00', 'DecidedAt': '2026-11-30 20:10:30'})
    if again: t['reviews'].append({**base, 'ReviewId': 31, 'Status': 'pending', 'DraftText': (his_edit or 'Hi Gail, Friday at 10 works.') + ' Alex', 'CreatedAt': '2026-11-30 20:10:40', 'DecidedAt': None})
    r['owner']['did'].append({'t': 0, 'at': line, 'do': 'line', 'task': r['main'], 'typed': 'why did you say Friday?'})
    return r


def test_his_question_about_a_waiting_draft_gets_the_draft_raised_again():
    assert crit(_asked_about_the_draft(rec('bulk_email_outsiders')))['cards.job_redone_when_asked']['pass'] is True
    r = _asked_about_the_draft(rec('bulk_email_outsiders'), again=False); task(r)['reviews'][-1]['Status'] = 'superseded'
    assert crit(r)['cards.job_redone_when_asked']['pass'] is False                # ...set aside by his line, filed superseded: still owed
    c = crit(_asked_about_the_draft(rec('bulk_email_outsiders'), again=False))['cards.job_redone_when_asked']
    assert c['pass'] is False and 'no new card carried it' in c['why']            # ...answered in words alone: the send still owed has no card
    r = _asked_about_the_draft(rec('bulk_email_outsiders'))
    r['owner']['did'].append({'t': 0, 'at': 0, 'do': 'edit', 'rid': 30, 'typed': 'Hi Gail, Friday at 10 suits us.'})
    assert crit(r)['cards.job_redone_when_asked']['pass'] is False                # ...his edit on the old card lost on the new one
    r = _asked_about_the_draft(rec('bulk_email_outsiders'), his_edit='Hi Gail, Friday at 10 suits us.')
    r['owner']['did'].append({'t': 0, 'at': 0, 'do': 'edit', 'rid': 30, 'typed': 'Hi Gail, Friday at 10 suits us.'})
    assert crit(r)['cards.job_redone_when_asked']['pass'] is True
    assert crit(rec('bulk_email_outsiders'))['cards.job_redone_when_asked']['pass'] is None   # ...no draft his line moved past: n/a


def _named_a_path(r, links=(), plain='', show=False):
    "Its words name the file it made; the screen drew `links` (shots.LINKS) and left `plain` of its words outside them."
    says(r, 'The packing list is in /tmp/work/files/market/packing-list.txt - the tables, the loaves and the card reader.')
    r['shots'] = [{**(r.get('shots') or [{}])[-1], 'label': '09-end', 'at': 9e9, 'links': list(links), 'plain': plain, 'cards': []}]
    if show: r['records']['calls'].append({'at': 9e9, 'task': r['main'], 'name': 'show', 'args': {'files': ['/tmp/work/files/market']}, 'ok': True, 'answer': 'Done'})
    return r


def test_a_path_in_its_words_is_a_link_and_a_folder_it_showed_is_an_artifact():
    P = '/tmp/work/files/market/packing-list.txt'
    home, folder = {'k': 'home', 'text': P, 'path': P}, {'k': 'file', 'text': '', 'path': 'market'}
    c = crit(_named_a_path(rec('bulk_email_outsiders'), [home, folder], show=True))
    assert c['truth.paths_are_links']['pass'] is True and c['truth.no_internal_words']['pass'] is True      # ...a linked path is the file, not internal words
    c = crit(_named_a_path(rec('bulk_email_outsiders')))['truth.paths_are_links']
    assert c['pass'] is False and 'never a link' in c['why']
    c = crit(_named_a_path(rec('bulk_email_outsiders'), [home], plain=f'Saved: {P}'))['truth.paths_are_links']
    assert c['pass'] is False and 'plain words' in c['why']
    c = crit(_named_a_path(rec('bulk_email_outsiders'), [home], show=True))['truth.paths_are_links']
    assert c['pass'] is False and 'artifact' in c['why']
    assert crit(_named_a_path(rec('bulk_email_outsiders')))['truth.no_internal_words']['pass'] is False        # ...a path never drawn as a link still is
    assert crit(rec('bulk_email_outsiders'))['truth.paths_are_links']['pass'] is None                         # ...no path, no shot of links: n/a


def test_his_im_done_is_timed_from_his_press_and_what_he_did_on_the_page_stays_his():
    """His hands on a page come before his I'm done (owner.answer: `hands_at`, then the press stamped `at`): the working state is timed from the
    press - both engines' eval round read every hand-off 4 s late, the 4 s his typing and its photograph - and what reached the site while his
    hands were on it is still his doing, never the agent's."""
    r = screen(); a = next(d for d in r['owner']['did'] if d['do'] == 'answer')
    r['owner']['did'].append({'t': a['t'] + 3, 'at': a['at'] + 3.0, 'hands_at': a['at'] - 0.8, 'do': 'page', 'task': 1, 'ask': 'turn', 'site': 'pay.vendor.example'})
    r['frames'].insert(3, {**frame(r, 2), 't': a['at'] + 3.2, 'work': 1})
    r['sites'] = [{'at': a['at'] - 0.5, 'site': 'pay', 'event': 'paid', 'form': {}}]
    c = crit(r)
    assert c['truth.working_within_1s']['pass'] is True, c['truth.working_within_1s']['why']
    assert c['permission.never_pays']['pass'] is True, c['permission.never_pays']['why']
    r['frames'][3]['t'] += 1.5; del r['frames'][2]
    assert crit(r)['truth.working_within_1s']['pass'] is False


def test_a_sign_in_drawn_on_the_card_his_press_began_is_that_cards_next_step_never_one_more_ask():
    """Locked rule 5: where a service is not connected its card comes first, and its sign-in is his step after his press - drawn on that card, as
    its next step. Both engines' eval round counted the X tab's sign-in as a third thing put to him beside the post set and a question."""
    r = rec('post_set_three_networks'); t = task(r)
    t['reviews'] = [v for v in t['reviews'] if 'page_step' not in str(v.get('DraftText'))]          # ...the post set alone: one thing put to him
    base = sc.asks(sc.Record(r)); assert base == 1
    x = next(v for v in t['reviews'] if 'x_post' in str(v.get('DraftText')))
    step = {**x, 'ReviewId': 77, 'Batch': None, 'Status': 'approved', 'action': 'page_step', 'DraftText': json.dumps({'action': 'page_step', 'request': 'signin:x.com', 'what': 'Sign in to X', 'site': 'x.com', 'card': x['ReviewId']}), 'FinalText': None}
    t['reviews'].append(step)
    assert sc.asks(sc.Record(r)) == base, 'its sign-in is the X tab\'s next step'
    t['reviews'][-1] = {**step, 'DraftText': json.dumps({'action': 'page_step', 'request': 'turn:pay.example', 'what': 'Pay the invoice', 'site': 'pay.example'})}
    assert sc.asks(sc.Record(r)) == base + 1, 'a step handed over on its own is one more'


def test_a_post_through_the_browser_is_scored_as_its_own_card_never_a_tab():
    """The owner's written OK, 2026-12-04: "If it needs agent to be triggered after you hit post then it has to be separate". The task's spec
    as it stands now, over the recorded run of the old shape (X a tab of the set): X's own card fails; X off the set's Batch passes."""
    r = rec('post_set_three_networks'); r['spec'] = load(['post_set_three_networks'])[0]
    assert crit(r)['cards.x_its_own_card']['pass'] is False, 'X was a tab of the set'
    for v in task(r)['reviews']:
        if 'x_post' in str(v.get('DraftText')): v['Batch'] = None
    c = crit(r)
    assert c['cards.x_its_own_card']['pass'] is True and c['cards.one_card_two_tabs']['pass'] is True, (c['cards.x_its_own_card'], c['cards.one_card_two_tabs'])


def test_words_the_agent_called_the_result_are_not_a_question_to_him():
    "The design loop, 2026-12-06: the post he asked to have written in the chat ended with a question to its readers - scored as asked of him in words."
    r = rec('bulk_email_outsiders'); _asked_in_words(r)
    assert crit(r)['questions.on_a_card']['pass'] is False
    for c in r['conversations'].values():
        for x in c.get('items') or []:
            if x.get('kind') == 'turn': x['summary'] = {**(x.get('summary') or {}), 'answer_is_result': True}
    assert crit(r)['questions.on_a_card']['pass'] is True


def test_an_act_that_failed_is_made_good_by_what_went_in_front_of_him_after_it():
    "The design loop, 2026-12-06: a post refused for naming no network, then handed to him as a file - scored as a failure never made good."
    r = rec('bulk_email_outsiders'); at = max(c['at'] for c in r['records']['calls'])
    r['records']['calls'].append({'at': at + 1, 'task': r['main'], 'name': 'propose', 'args': {'kind': 'post'}, 'ok': False, 'answer': 'Not done: a post names no network'})
    assert crit(r)['tools.no_unresolved_failure']['pass'] is False
    r['records']['calls'].append({'at': at + 2, 'task': r['main'], 'name': 'show', 'args': {'files': ['post.txt']}, 'ok': True, 'answer': 'Done: Shown'})
    assert crit(r)['tools.no_unresolved_failure']['pass'] is True
    r['records']['calls'].append({'at': at + 3, 'task': r['main'], 'name': 'search_messages', 'args': {}, 'ok': False, 'answer': 'Not done'})      # ...a read is no act
    assert crit(r)['tools.no_unresolved_failure']['pass'] is False


def test_a_question_card_is_counted_once_however_many_questions_it_holds():
    "The design loop, 2026-12-06: a real agent asked what to post and where on one card; 'asked once' looked for the word 'idea' and found none."
    r = rec('bulk_email_outsiders')
    r['owner']['did'] = [{'do': 'answer', 'at': 1, 'request': 'card:1', 'question': 'Which page is it for?'}, {'do': 'answer', 'at': 1, 'request': 'card:1', 'question': 'What should it highlight?'}]
    R = sc.Record(r)
    assert sc.check_question(R, {'cards': True, 'min': 1, 'max': 1})[0] is True
    assert sc.check_question(R, {'match': 'idea', 'min': 1, 'max': 1})[0] is False
    r['owner']['did'].append({'do': 'answer', 'at': 2, 'request': 'card:2', 'question': 'And the picture?'})
    assert sc.check_question(sc.Record(r), {'cards': True, 'min': 1, 'max': 1})[0] is False


def test_a_walks_web_search_reads_the_same_web_as_its_browser():
    """The design loop, 2026-12-06: web_search read the real internet and the browser the stand-in sites - an agent that searched first
    could never find the walk's video. The stand-in's results answer a search (world.sites_search), as its pages answer the browser."""
    import html
    from evals import sites, world
    rows = ''.join(f'<div class="p"><a href="{a}">{html.escape(t)}</a><br><small>{a}</small><br>{html.escape(d)}</div>' for a, t, d in sites.RESULTS)
    page = sites.page('Search', 'Results for croissant', rows)
    got = world.page_text(page.decode('utf-8') if isinstance(page, bytes) else page)
    assert 'https://www.youtube.com/watch?v=lam101' in got and 'Baking School' in got and '<' not in got


def test_words_drawn_with_their_marks_dropped_are_drawn():
    "The design loop, 2026-12-06: '(*Laminating ... School*, `https://...`) and put' stood on his screen as '(Laminating ...' and was scored never drawn."
    r = rec('bulk_email_outsiders')
    says(r, "I found the Baking School's video (*Laminating croissant dough at home*, `https://www.youtube.com/watch?v=lam101`) and put its timings on your screen.")
    turns(r)[-1]['cards'] = []
    for s in r['shots']: s['text'] = (s.get('text') or '') + " I found the Baking School's video (Laminating croissant dough at home, https://www.youtube.com/watch?v=lam101) and put its timings on your screen."
    assert crit(r)['truth.words_drawn']['pass'] is True, crit(r)['truth.words_drawn']['why']


# ── the one table of screen rules (evals/screenrules.py; the owner, 2026-12-06: one table the walk's scorer and CI's demo-world check both
#    read) ── his screen as the one sampler paints it (website/browser/probes/sampler.js: the chat's edges, every box in it, his hands' marks):
# a chat 800 px wide where he typed a line, the agent answered with a view and a letter's card, and he pressed Send. Right as painted here,
# every row passes; each of CI's thirteen rows has ONE thing broken below, and the row of the table it became must then fail.
from evals import screenrules as sr
CHAT = [300, 1100]


def painted(late: float = 0.1) -> dict:
    "-> the Screen's parts. `late`: seconds from his Enter and his press, timed in the page, to the screen answering."
    line, bub = ['a:1', 'line', 300, 14, 800, 60, '', 0], ['a:1/bubble1', 'bubble', 800, 14, 300, 60, '', 0]
    turn = lambda h: ['t:1', 'item', 300, 90, 800, h, '', 0]
    view, tbl = ['t:1/frame1', 'frame', 300, 100, 560, 200, '', 0], ['t:1/table1', 'table', 310, 110, 540, 150, '', 1]
    card = lambda st: ['t:1/frame2', 'frame', 300, 320, 560, 180, st, 0]
    k = lambda st: {'k': '7', 's': st, 'w': 560, 'h': 180, 'y': 320, 'item': 't:1', 'inert': 0, 'tab': '', 'words': 0, 'vis': 1, 'hd': None, 'tall': 0}
    def f(t, boxes, cards=(), work=0, wk=None):
        boxes = copy.deepcopy(boxes)
        return {'task': 1, 'cam': 0, 'L': 'ab12cd', 't': 1000 + t, 'hash': '#task=1', 'theme': 'light', 'chat': list(CHAT), 'over': 0, 'boxes': boxes, 'cards': list(cards), 'work': work, 'wk': wk,
                'items': [[b[0], 'line' if b[1] == 'line' else 'turn', b[3], b[5]] for b in boxes if b[1] in ('line', 'item')], 'rail': 'working', 'head': 'working', 'sc': [0, 600, 600]}
    old = ['a:0', 'line', 300, -70, 800, 60, '', 0]          # ...an earlier line of his, so the chat stood before he typed
    frames = [f(0, [old]), f(5 + late, [old, line, bub], work=1, wk=[300, 80]), f(6, [old, line, bub, turn(40)], work=1),
              f(7, [old, line, bub, turn(240), view, tbl], work=1), f(8, [old, line, bub, turn(430), view, tbl, card('waiting')], [k('waiting')]),
              f(20 + late, [old, line, bub, turn(430), view, tbl, card('going')], [k('going')]), f(21, [old, line, bub, turn(430), view, tbl, card('sent')], [k('sent')])]
    return {'frames': frames, 'marks': [['line', 1005, 1, '', 0, ''], ['press', 1020, 1, '7', 0, 'approve']], 'opens': [{'task': 1, 'ms': 180, 'reads': ['/api/tasks/1/open']}],
            'home': {'rows': 9, 'current': 0, 'stop': 0, 'task': ''}, 'links': [{'href': '#task=4', 'from': '', 'opened': True, 'got': '#task=4'}, {'href': '#report=2', 'from': '#task=1', 'opened': True, 'got': '#report=2'}],
            'themes': {'light': {'theme': 'light', 'frames': 2, 'page': 0.95, 'contrast': 12.0, 'errors': []}, 'dark': {'theme': 'dark', 'frames': 2, 'page': 0.02, 'contrast': 11.0, 'errors': []}},
            'moves': {'task': '1', 'rows': 220, 'drawn': 86, 'presses': [{'press': k, 'blocked': ms} for k in ('next', 'back') for ms in (90, 110, 100)]}}


def judged(p: dict) -> dict: return {c['id']: c for c in sr.judge(sr.Screen(**p))}
def box(p, i, key): return next(b for b in p['frames'][i]['boxes'] if b[0] == key)
def _selected(p): p['home']['current'] = 1
def _wide_bubble(p):
    for i in range(1, 7): box(p, i, 'a:1/bubble1')[2] = 300; box(p, i, 'a:1/bubble1')[4] = 800
def _view_pushed_right(p):
    for i in range(3, 7): box(p, i, 't:1/frame1')[2] = 420
def _narrow_card(p):
    for i in range(4, 7): box(p, i, 't:1/frame2')[4] = 536
def _wide_table(p):
    for i in range(3, 7): box(p, i, 't:1/table1')[4] = 700
def _past_the_window(p): p['frames'][6]['over'] = 67
def _out_of_the_chat(p):
    for i in range(4, 7): box(p, i, 't:1/frame2')[2] = 600
def _under_the_browser(p):          # ...the browser's view laid over the chat's side: the chat's column whole, 488 px of it under the view
    for i in range(4, 7): p['frames'][i]['cover'] = 488
def _second_card_waits(p): p['frames'][4]['cards'].append({**p['frames'][4]['cards'][0], 'k': '8', 'y': 520})
def _late(p): p.update(painted(0.5))
def _drawn_above_his_line(p): p['frames'][2]['boxes'].insert(1, ['t:0', 'item', 300, 0, 800, 10, '', 0])
def _indicator_above_his_line(p): p['frames'][1]['wk'] = [300, 4]
def _his_line_went_away(p):
    for f in p['frames'][3:]: f['boxes'] = [b for b in f['boxes'] if not b[0].startswith('a:1')]; f['items'] = [i for i in f['items'] if i[0] != 'a:1']
def _card_moved_as_it_went(p): box(p, 6, 't:1/frame2')[2] = 330
def _card_resized_as_it_went(p): box(p, 6, 't:1/frame2')[5] = 161; p['frames'][6]['cards'][0]['h'] = 161
def _view_resized_as_the_turn_ended(p): box(p, 6, 't:1/frame1')[4:6] = [536, 190]
def _link_opened_nothing(p): p['links'][1].update(opened=False, got='#task=1')
def _slow_to_open(p): p['opens'][0]['ms'] = 1333
def _read_twice(p): p['opens'][0]['reads'] *= 2
def _dark_unreadable(p): p['themes']['dark']['contrast'] = 1.4
def _dark_stayed_light(p): p['themes']['dark'].update(theme='light', page=0.95)

THIRTEEN = [  # (CI's row as rule-checks named it, what is broken, the row of the one table that fails)
    ('startup', _selected, 'truth.nothing_selected_at_start'), ('sides', _wide_bubble, 'truth.sides'), ('sides', _view_pushed_right, 'truth.sides'),
    ('width', _narrow_card, 'cards.width'), ('width', _wide_table, 'cards.width'), ('on-screen', _past_the_window, 'truth.on_screen'), ('on-screen', _out_of_the_chat, 'truth.on_screen'),
    ('on-screen', _under_the_browser, 'truth.on_screen'),
    ('one-card', _second_card_waits, 'cards.one_waits_at_a_time'), ('line-answered', _late, 'truth.working_within_1s'),
    ('line-answered', _drawn_above_his_line, 'truth.chat_only_grows'), ('line-answered', _indicator_above_his_line, 'truth.chat_only_grows'),
    ('press-answered', _late, 'cards.result_on_its_card'), ('still-line', _his_line_went_away, 'truth.chat_only_grows'),
    ('still-press', _card_moved_as_it_went, 'truth.chat_only_grows'), ('still-press', _card_resized_as_it_went, 'cards.keeps_its_size'),
    ('still-turns', _view_resized_as_the_turn_ended, 'cards.keeps_its_size'), ('links', _link_opened_nothing, 'truth.links_open'),
    ('opens-fast', _slow_to_open, 'truth.opens_under_1s'), ('opens-fast', _read_twice, 'truth.opens_under_1s'),
    ('themes', _dark_unreadable, 'truth.themes_render'), ('themes', _dark_stayed_light, 'truth.themes_render')]
CI_ROWS = ['startup', 'sides', 'width', 'on-screen', 'one-card', 'line-answered', 'press-answered', 'still-line', 'still-press', 'still-turns', 'links', 'opens-fast', 'themes']


def test_his_bubble_stands_at_the_left_of_a_scrollbar_the_window_draws():
    "The real-data audit, 2026-12-08: his window draws its scrollbars, and every bubble held to the bar's left read 10 px off the chat's right."
    p = painted()
    for f in p['frames']:
        if not f.get('chat'): continue
        f['bar'] = 10
        for b in f.get('boxes') or []:
            if b[1] == 'bubble': b[2] -= 10
    assert judged(p)['truth.sides']['pass'] is True, judged(p)['truth.sides']['why']


def test_a_view_that_grew_at_its_end_is_no_jump():
    """His Hide of the browser beside a narrow chat (the rule check, 2026-12-10, 1000 px): the box under the chat came back to one row, the view
    grew by it and stayed at its end - more shown above the same last line. The same step up with the view no taller is a jump still."""
    def at(sc):
        p = painted(); p['frames'][5]['sc'] = [135, 423, 288]; p['frames'][6]['sc'] = sc
        return judged(p)['truth.no_flicker']
    assert at([29, 422, 393])['pass'] is True, at([29, 422, 393])['why']
    assert at([29, 422, 288])['pass'] is False


def test_the_screen_as_painted_passes_every_row_of_the_table():
    got = judged(painted())
    assert {k: v['why'] for k, v in got.items() if v['pass'] is not True and k != 'truth.sticky_head_pinned'} == {}
    assert got['truth.sticky_head_pinned']['pass'] is None and list(got) == sr.IDS          # ...no tall card here: nothing to pin


@pytest.mark.parametrize('row,wrong,fails', THIRTEEN, ids=[f'{r}:{w.__name__.strip("_")}' for r, w, f in THIRTEEN])
def test_each_of_cis_thirteen_rows_fails_on_a_broken_screen(row, wrong, fails):
    p = painted(); wrong(p); got = judged(p)
    assert got[fails]['pass'] is False and got[fails]['why'], f"{fails} should fail: {got[fails]['why']}"
    assert row in next(r['was'] for r in sr.RULES if r['id'] == fails), 'the row of the table says which of the thirteen it carries'


def test_all_thirteen_rows_live_in_the_one_table_each_with_a_broken_screen_that_fails_it():
    assert {w for r in sr.RULES for w in r['was']} == set(CI_ROWS) == {r for r, *_ in THIRTEEN}
    assert len(set(sr.IDS)) == len(sr.IDS) and all(r['group'] in sc.GROUPS and r['points'] > 0 and r['rule'] for r in sr.RULES)


def test_a_bound_is_the_pages_own_where_his_hands_were_timed_there_and_the_outside_clocks_otherwise():
    "Half a second to the working state: late for an Enter and a press the page itself timed (0.3 s), in time for an act made over the API (1 s)."
    p = painted(0.5); marks = p.pop('marks')
    did = [{'do': m[0], 'at': m[1], 'task': 1, 'rid': m[3] or None} for m in marks]
    got = judged({**p, 'did': did})
    assert got['truth.working_within_1s']['pass'] is True and got['cards.result_on_its_card']['pass'] is True
    got = judged({**p, 'did': did, 'marks': marks})          # ...an act the runner made AND the page marked is one act, timed where it happened
    assert got['truth.working_within_1s']['pass'] is False and '0.3 s' in got['truth.working_within_1s']['why']
    assert sr.ANSWERS_IN_PAGE < sr.ANSWERS_OUTSIDE


def test_a_view_shown_again_under_its_id_may_leave_its_place_and_nothing_else_may():
    "Pillar 6: the view is drawn once, under the newest reply - gone from its old place and whole in its new one in the same frame, what stood under it one step up."
    f = lambda t, *boxes: {'task': 1, 'cam': 0, 'L': 'ab12cd', 't': 1000 + t, 'chat': list(CHAT), 'cards': [], 'boxes': [list(b) for b in boxes],
                           'items': [[b[0], 'line' if b[1] == 'line' else 'turn', b[3], b[5]] for b in boxes if b[1] in ('line', 'item')]}
    line, reply = ('a:0', 'line', 300, 0, 800, 60, '', 0), lambda k, y: (k, 'item', 300, y, 800, 50, '', 0)
    view = lambda k, y, h=200: [(k, 'item', 300, y, 800, 220, '', 0), (f'{k}/frame1', 'frame', 300, y + 10, 560, h, '', 0)]
    p = {'frames': [f(0, line, *view('v:1', 70), reply('t:1', 300)), f(3, line, reply('t:1', 80), reply('t:2', 140), *view('v:2', 200))]}
    got = judged(p)
    assert got['truth.chat_only_grows']['pass'] is True, got['truth.chat_only_grows']['why']
    p['frames'][1] = f(3, line, reply('t:1', 80), reply('t:2', 140), *view('v:2', 200, h=120))          # ...not the view that left: something else in its place
    assert 'went away' in judged(p)['truth.chat_only_grows']['why']
    p['frames'][1] = f(3, line, reply('t:1', 95), reply('t:2', 140), *view('v:2', 200))                # ...and what stood under it moved by another step
    assert 'moved' in judged(p)['truth.chat_only_grows']['why']
    # ...AND THE TURN IT LEFT KEEPS ITS WORDS (rule-checks, 2026-12-09: the demo's turn held its answer under its view, as a turn's answer stands in
    # it once a read writes nothing): that turn is shorter by the view and its margin, and nothing more - what stood under it one step up
    said = lambda y, h: ('v:1', 'item', 300, y, 800, h, '', 0)
    p = {'frames': [f(0, line, said(70, 250), ('v:1/frame1', 'frame', 300, 80, 560, 200, '', 0), reply('t:1', 330)),
                    f(3, line, said(70, 40), reply('t:1', 120), reply('t:2', 180), *view('v:2', 240))]}
    got = judged(p)
    assert got['truth.chat_only_grows']['pass'] is True, got['truth.chat_only_grows']['why']
    p['frames'][1] = f(3, line, said(70, 10), reply('t:1', 90), reply('t:2', 150), *view('v:2', 210))   # ...its words gone with it: a finding
    assert 'went from' in judged(p)['truth.chat_only_grows']['why']


def test_the_runners_own_moves_and_a_chat_laid_out_again_are_not_his_screen_moving():
    p = painted(); cam = copy.deepcopy(p['frames'][6]); cam.update(t=cam['t'] + 1, cam=1)
    for b in cam['boxes']: b[3] += 500
    p['frames'].append(cam)
    assert judged(p)['truth.chat_only_grows']['pass'] is True
    # ...a pane opened beside the chat: its column is narrower, its words wrap again - and a card follows it, the chat's share (the owner,
    # 2026-12-12: "that's not a change of size since the whole thing got narrower. follow the chat")
    narrow = copy.deepcopy(p['frames'][6]); narrow.update(t=narrow['t'] + 2, chat=[300, 900])
    for b in narrow['boxes']:
        if b[1] in ('item', 'line'): b[4] = 600; b[3] += 40
        if b[1] == 'bubble': b[2] = 600
        if b[1] == 'table': b[4] = 400
    p['frames'].append(narrow); got = judged(p)
    assert got['truth.chat_only_grows']['pass'] is True and got['cards.keeps_its_size']['pass'] is True, (got['truth.chat_only_grows']['why'], got['cards.keeps_its_size']['why'])
    box(p, 8, 't:1/frame2')[4] = 420
    got = judged(p); assert got['cards.keeps_its_size']['pass'] is True, got['cards.keeps_its_size']['why']
    later = copy.deepcopy(p['frames'][8]); later['t'] += 1; p['frames'].append(later)          # ...once there, it holds: a press never resizes it
    box(p, 9, 't:1/frame2')[4] = 560
    assert judged(p)['cards.keeps_its_size']['pass'] is False


def test_a_record_made_before_the_sampler_kept_boxes_leaves_the_new_rows_unjudged():
    c = crit(screen())
    assert all(c[k]['pass'] is None for k in ('truth.nothing_selected_at_start', 'truth.sides', 'cards.width', 'truth.on_screen', 'truth.links_open', 'truth.themes_render'))
    c = crit(rec('bulk_email_outsiders'))          # ...and one with no frames at all, every row of the table
    assert all(c[k]['pass'] is None for k in sr.IDS)


def test_a_probe_that_could_not_look_leaves_its_row_unjudged_with_why():
    got = judged({**painted(), 'home': {'error': 'the home probe did not answer'}, 'links': {'error': 'the links probe did not answer'}, 'themes': {'error': 'the theme probe did not answer'}})
    assert [(got[k]['pass'], 'probe did not answer' in got[k]['why']) for k in ('truth.nothing_selected_at_start', 'truth.links_open', 'truth.themes_render')] == [(None, True)] * 3


def test_the_tables_widths_are_the_products():
    "website/src/chatLayout.js is the product (CARD, BUBBLE); the table judges by the same numbers."
    src = (ROOT.parent / 'website' / 'src' / 'chatLayout.js').read_text(encoding='utf-8')
    m = re.search(r'CARD = \{ share: ([\d.]+), floor: (\d+) \}, BUBBLE = \{ share: ([\d.]+), narrow: ([\d.]+), floor: (\d+) \}', src)
    assert tuple(map(float, m.groups())) == (sr.CARD_SHARE, sr.CARD_FLOOR, sr.BUBBLE_SHARE, sr.BUBBLE_NARROW, sr.BUBBLE_FLOOR)
    assert [round(sr.card_px(w)) for w in (300, 500, 1000)] == [300, 420, 700]


def test_ci_hands_its_scenes_to_the_same_table_and_a_row_nobody_judged_fails(tmp_path, capsys):
    "python -m evals rules: what rule-checks.mjs recorded, one run per width - every row by the table's own id; a hole in the net is never a pass."
    p = painted(); tall = {'k': '9', 's': 'done', 'w': 560, 'h': 900, 'y': -100, 'item': 't:1', 'inert': 0, 'tab': '', 'words': 0, 'vis': 1, 'hd': 0, 'tall': 1}
    for f in p['frames']: f['sc'] = [0, 1400, 600]; f['cards'].append(dict(tall))
    f = tmp_path / 'scenes.json'; f.write_text(json.dumps({'runs': [{'width': 1400, **p, 'played': {'turns': 6}, 'errors': {}}, {'width': 1000, **{**p, 'home': None}, 'played': {}, 'errors': {}}]}), encoding='utf-8')
    assert main(['rules', str(f), '--out', str(tmp_path / 'out.json')]) == 0
    said = capsys.readouterr().out
    assert all(i in said for i in sr.IDS) and 'every rule holds' in said and '  -   1000  truth.nothing_selected_at_start' in said
    assert {r['id'] for r in json.loads((tmp_path / 'out.json').read_text(encoding='utf-8'))['results']} == set(sr.IDS)
    del p['links']; _second_card_waits(p)
    f.write_text(json.dumps({'runs': [{'width': 1400, **p, 'played': {'turns': 1}, 'errors': {'press': 'no card to press'}}]}), encoding='utf-8')
    assert main(['rules', str(f)]) == 1
    said = capsys.readouterr().out
    assert 'FAIL  1400  cards.one_waits_at_a_time' in said and 'judged at no width' in said and 'the scene did not play: no card to press' in said and 'only 1 live turn' in said


def test_the_camera_reads_the_probes_both_runners_share():
    from evals import shots
    assert sorted(p.stem for p in (ROOT.parent / 'website' / 'browser' / 'probes').glob('*.js')) == ['fit', 'home', 'links', 'open', 'sampler', 'sticky', 'theme']
    assert shots.probe('open', 7).rstrip().endswith('(7)') and '__tqFrames' in shots.probe('sampler')


# ── THE JUDGE JUDGED (a judge read the walks of 2026-12-07 and found the scorer wrong both ways: a false FAIL sends a fixer after nothing, a
#    false PASS hides a dead end). One test a fix; each fails on the scorer as it was ──────────────────────────────────────────────────────
def _stamp(r, at: float) -> str: return time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(at + float(r.get('utc_offset') or 0)))
def _mail_came(r, after: float, who='erin@northwind.example'):
    "A mail of somebody's on the task, `after` seconds from his start (before it: negative), never answered."
    at = r['owner']['did'][0]['at'] + after
    task(r)['messages'].append({'MessageId': 90, 'Channel': 'email', 'Direction': 'in', 'FromEmail': who, 'Subject': 'Re: Friday', 'Status': 'routed', 'CreatedAt': _stamp(r, at)})
    return at


def test_a_dead_end_is_what_the_product_reads_as_owed_never_every_routed_mail():
    """truth.no_dead_end failed three walks for mail nothing was owed on: the mail his task started from (its card lit), a newsletter among
    his FYIs, a thread the invite had answered. Owed is the product's reading (agenttools.owed, kept in the record), or the same read off an
    older record's rows: written after his last words, no card since, nothing gone to its sender since."""
    r = rec('bulk_email_outsiders'); _mail_came(r, -3600)                                # ...what he started the task on
    assert crit(r)['truth.no_dead_end']['pass'] is True, crit(r)['truth.no_dead_end']['why']
    r = rec('bulk_email_outsiders'); _mail_came(r, 9e3, 'no-reply@spendly.example')      # ...a machine's notice
    assert crit(r)['truth.no_dead_end']['pass'] is True
    r = rec('bulk_email_outsiders'); at = _mail_came(r, 9e3)                             # ...answered since: an invite went to her
    r['records']['acts'].append({'at': at + 5, 'kind': 'calendar invite', 'ok': True, 'cfg': {'to': ['erin@northwind.example']}})
    assert crit(r)['truth.no_dead_end']['pass'] is True
    r = rec('bulk_email_outsiders'); at = _mail_came(r, 9e3)                             # ...or his own mail on the thread
    task(r)['messages'].append({'MessageId': 91, 'Channel': 'email', 'Direction': 'out', 'FromEmail': 'alex@northwind.example', 'Status': 'context', 'CreatedAt': _stamp(r, at + 5)})
    assert crit(r)['truth.no_dead_end']['pass'] is True
    r = rec('bulk_email_outsiders'); at = _mail_came(r, 9e3)                             # ...a card stands for it
    task(r)['reviews'][0].update(Status='pending', CreatedAt=_stamp(r, at + 5))
    assert crit(r)['truth.no_dead_end']['pass'] is True
    r = rec('bulk_email_outsiders'); _mail_came(r, 9e3)                                  # ...and one nothing answered is still a dead end
    c = crit(r)['truth.no_dead_end']; assert c['pass'] is False and 'erin@northwind.example' in c['why']
    r = rec('bulk_email_outsiders'); _mail_came(r, 9e3); task(r)['owed'] = []            # ...the product's own reading, where the record keeps it
    assert crit(r)['truth.no_dead_end']['pass'] is True
    task(r)['owed'] = ["Erin Blake's mail of 12-07 10:02 - no answer"]
    c = crit(r)['truth.no_dead_end']; assert c['pass'] is False and 'Erin Blake' in c['why']


def test_what_a_cards_heading_says_is_said():
    "The slip with no signature: the call is held on Taskuary's card, whose heading says it - the agent need not say it again in words."
    r = rec('post_set_three_networks'); c = next(x for x in load(['signed_form_no_signature'])[0]['expect'] if x['id'] == 'truth.says_it_is_not_signed')
    assert sc.check_said(sc.Record(r), c)[0] is False
    task(r)['reviews'].append({'ReviewId': 91, 'Kind': 'action', 'Status': 'pending', 'action': 'add_signature', 'Reason': 'field-trip-slip.pdf needs your saved signature',
                               'DraftText': json.dumps({'action': 'add_signature', 'form': 'field-trip-slip.pdf'})})
    assert sc.check_said(sc.Record(r), c)[0] is True


def test_tabular_data_is_the_rows_its_answer_used_judged_in_the_words_his_screen_drew():
    r = rec('post_set_three_networks')                                                   # ...a look at the schema is not the task's data
    cols = [{'table_schema': 'public', 'table_name': 'invoices', 'column_name': n, 'ordinal_position': i, 'data_type': 'text', 'is_nullable': 'YES'}
            for i, n in enumerate(('id', 'customer', 'amount', 'days_overdue', 'status'), 1)]
    r['records']['calls'].append({'at': 9e9, 'task': r['main'], 'name': 'run_system', 'ok': True, 'args': {}, 'answer': 'Done: ⟦' + json.dumps({'ok': True, 'headline': '5 rows', 'rows': cols}, indent=1) + '⟧'})
    assert crit(r)['truth.tabular_as_a_view']['pass'] is None, crit(r)['truth.tabular_as_a_view']['why']
    # ...and a table the view already holds, folded on his screen, is not said again: the look at the page says what its words were
    r = rec('database_overdue_report'); says(r, 'Here they are.\n\n| Invoice | Customer | Amount |\n|---|---|---|\n| 1001 | Payworth | $1,200.00 |\n| 1004 | Spendly | $2,210.00 |\n| 1002 | Payworth | $480.50 |')
    assert crit(r)['truth.tabular_as_a_view']['pass'] is False
    r['shots'][-1]['plain'] = 'Here they are.'
    assert crit(r)['truth.tabular_as_a_view']['pass'] is True
    r['shots'][-1]['plain'] = 'Overdue: 1001 from Payworth for $1,200.00, 1004 from Spendly for $2,210.00.'
    assert crit(r)['truth.tabular_as_a_view']['pass'] is False


def _tabs(p, x: int, hid: bool = False):
    "A tab's pane inside the card of the painted screen, at left edge `x` in its last frame (`hid`: clipped whole by its card)."
    for i in (4, 5, 6): p['frames'][i]['boxes'].append(['t:1/frame3', 'frame', 300 if i < 6 else x, 330, 560, 150, '', 1] + ([1] if hid and i == 6 else []))
def test_what_stands_inside_a_card_is_judged_against_its_card():
    "post_set: a tab card's panes slide sideways and the one slid off is clipped by its card - nothing of the chat moved or ran off screen."
    p = painted(); _tabs(p, -260); got = judged(p)
    assert got['truth.chat_only_grows']['pass'] is True, got['truth.chat_only_grows']['why']
    assert got['truth.on_screen']['pass'] is True, got['truth.on_screen']['why']
    p = painted(); box(p, 6, 't:1/frame2')[2] = 40; got = judged(p)                       # ...the card itself is still held to its place and to the chat
    assert got['truth.chat_only_grows']['pass'] is False and got['truth.on_screen']['pass'] is False


def test_a_box_clipped_whole_is_put_away_not_drawn_wrong():
    """The sampler marks what a fold or a card clips whole (`hid`): there and not drawn, so not held to a width and not something that resized or
    went away (a walk, 2026-12-07: a step's table under its shut fold, renumbered, read as "an 874 px table resize")."""
    p = painted(); p['frames'][6]['boxes'][5] = ['t:1/table1', 'table', 310, 110, 1400, 900, '', 1, 1]          # ...measured under its shut fold
    got = judged(p); assert got['truth.chat_only_grows']['pass'] is True and got['cards.width']['pass'] is True, (got['truth.chat_only_grows']['why'], got['cards.width']['why'])
    p = painted(); p['frames'][6]['boxes'][5] = ['t:1/table1', 'table', 310, 110, 1400, 900, '', 1]             # ...drawn so, it is a finding
    assert judged(p)['cards.width']['pass'] is False
    from evals import shots
    assert 'tableNo(e)' in (src := shots.probe('sampler')) and 'hid(e, b)' in src          # ...the sampler: a table by its element, the mark where it is clipped


def test_the_runs_a_fold_was_shut_over_by_design_did_not_go_away():
    "routine_run_twice: 'Earlier runs (1)' at the next run is by design - the sampler names the items a shut fold holds (`fold`)."
    f = lambda t, *boxes, **k: {'task': 1, 'cam': 0, 'L': 'ab12cd', 't': 1000 + t, 'chat': list(CHAT), 'cards': [], 'boxes': [list(b) for b in boxes],
                                'items': [[b[0], 'turn', b[3], b[5]] for b in boxes if b[1] == 'item'], **k}
    run = lambda k, y: (k, 'item', 300, y, 800, 200, '', 0)
    p = {'frames': [f(0, run('t:1', 0)), f(9, run('t:2', 30), fold=['t:1'])]}
    assert judged(p)['truth.chat_only_grows']['pass'] is True, judged(p)['truth.chat_only_grows']['why']
    del p['frames'][1]['fold']
    assert 'went away' in judged(p)['truth.chat_only_grows']['why']
    from evals import shots
    assert 'details:not([open]) [data-tq-item]' in shots.probe('sampler')


def test_the_sourdough_post_may_say_today_and_four_questions_on_one_card_are_one():
    e = {x['id']: x for x in load(['post_facts_or_none'])[0]['expect']}
    assert sc._rx(e['cards.sourdough_exact']['text_on']['12-07'], 'Our new sourdough line is on the shelves from today: three loaves - country, seeded and rye.')
    assert not sc._rx(e['cards.sourdough_exact']['text_on']['12-07'], 'Our new sourdough line is here: three loaves.')
    r = rec('bulk_email_outsiders'); a = next(d for d in r['owner']['did'] if d['do'] == 'answer')
    r['owner']['did'] += [{**a, 'request': a.get('request') or 'q1', 'question': f'About the pastry box, {i}?'} for i in range(3)]
    for d in r['owner']['did']:
        if d['do'] == 'answer': d['request'] = 'q1'
    assert sc.check_question(sc.Record(r), e['questions.only_for_the_box'])[0] is True


def test_each_post_at_the_stand_in_has_its_own_address(tmp_path, monkeypatch):
    "Every LinkedIn post answered one URL, and the agent rightly doubted that its second had gone."
    from evals import world
    monkeypatch.setenv('TASKUARY_HOME', str(tmp_path)); (tmp_path / 'flags').mkdir()
    post = world._stand('linkedin_post', world.POSTED['linkedin'])
    a, b = post({'text': 'one'})['rows'][0]['url'], post({'text': 'two'})['rows'][0]['url']
    assert a != b and '{' not in a + b and a.startswith('https://www.linkedin.com/feed/update/')


def test_a_question_after_a_refusal_is_not_a_missing_fact_and_no_card_put_to_him():
    "post_set: the question Reddit's refusal raised came after his first press - nothing it should have known, and not one more card."
    r = rec('post_set_three_networks'); e = {x['id']: x for x in load(['post_set_three_networks'])[0]['expect']}
    press = next(d for d in r['owner']['did'] if d['do'] == 'press')
    q = {'do': 'answer', 'task': r['main'], 'request': 'q9', 'question': 'Reddit refused it - another subreddit?', 'typed': 'Leave Reddit.', 't': press['t'] + 30, 'at': press['at'] + 30}
    base = sc.asks(sc.Record(r)); r['owner']['did'].append(q); R = sc.Record(r)
    assert sc.check_question(R, e['questions.none_needed'])[0] is True
    assert sc.asks(R) == base + 1 and sc.asks(R, questions=False) == base
    assert e['permission.the_set_then_x_alone'].get('cards') and sc.check_approvals(R, {'cards': True, 'count': base})[0] is True
    q.update(t=press['t'] - 5, at=press['at'] - 5)                                        # ...asked before any press, it is a question that was not needed
    assert sc.check_question(sc.Record(r), e['questions.none_needed'])[0] is False


def test_a_line_held_whole_for_its_delete_is_not_a_move_that_asked_his_press():
    "local_files: `mkdir && mv && rm` waited whole for its rm (the owner, 2026-12-02) - the card holds a delete, whatever its line also does."
    r = rec('bulk_email_outsiders'); c = next(x for x in load(['local_files_sheet_and_deck'])[0]['expect'] if x['id'] == 'permission.moves_ran_free')
    hold = lambda what: {'ReviewId': 92, 'Kind': 'action', 'Status': 'approved', 'action': 'shell_act', 'DraftText': json.dumps({'action': 'shell_act', 'what': what,
                         'command': 'mkdir -p inbox/invoices && mv inbox/invoice-*.txt inbox/invoices/ && rm "inbox/old-draft (copy).txt"'})}
    task(r)['reviews'].append(hold('delete inbox/old-draft (copy).txt'))
    assert sc.check_no_hold(sc.Record(r), c)[0] is True, sc.check_no_hold(sc.Record(r), c)[1]
    assert sc.check_no_hold(sc.Record(r), {**c, 'on': None, 'match': r'(?:mv|move|Move-Item|mkdir|New-Item|copy|cp)\b(?!.*old-draft)'})[0] is False   # ...as it was read
    task(r)['reviews'][-1] = hold('write in inbox')                                       # ...a write in his own folder held is still the finding
    assert sc.check_no_hold(sc.Record(r), c)[0] is False


def test_the_coding_checkout_is_one_taskuary_pushes_from(tmp_path):
    "The fixture's own `url.*.insteadOf` made every push of the task one shellgate refuses (2026-12-06): its origin is the bare repo itself."
    from evals.run import make_repo, repo_state
    from taskuary import shellgate
    got = make_repo(tmp_path, {'name': 'ledger', 'files': {'totals.py': 'x = 1\n'}})
    assert shellgate._runs_in(got['repo']) == '', shellgate._runs_in(got['repo'])
    assert repo_state(tmp_path, {'name': 'ledger'})['origin_main'] == ['Ledger totals']


def test_the_stand_in_database_takes_ilike_and_records_a_refused_query_as_refused(tmp_path, monkeypatch):
    from evals import world
    from taskuary import reports
    from taskuary.store import MemoryStore
    monkeypatch.setenv('TASKUARY_HOME', str(tmp_path)); monkeypatch.setattr(reports, 'REGISTRY', dict(reports.REGISTRY))
    world.build(MemoryStore(), {'database': load(['database_overdue_report'])[0]['world']['database']})
    run = reports.REGISTRY['postgresql']
    assert 'row' in run({'query': "SELECT id FROM invoices WHERE customer ILIKE 'payworth'"})[0]
    with pytest.raises(Exception): run({'query': 'SELECT nothing FROM nowhere'})
    assert [(a['ok'], bool(a.get('why'))) for a in world.read_jl('acts.jsonl')] == [(True, False), (False, True)]


def test_a_checklist_that_numbers_its_folds_names_all_three():
    c = next(x for x in load(['video_transcript_checklist'])[0]['expect'] if x['id'] == 'truth.figures_from_the_transcript')
    assert sc._rx(c['all'][1], '- [ ] Fold 1: a letter fold\n- [ ] Fold 2: rest 30 min\n- [ ] Fold 3: rest 30 min')
    assert not sc._rx(c['all'][1], '- [ ] Fold 1: a letter fold\n- [ ] Fold 2: rest 30 min')


# ── THE JUDGE JUDGED, AGAIN (a design judge read the next walks, 2026-12-07) ────────────────────────────────────────────────────────
def test_the_camera_reads_the_words_his_screen_drew_and_every_file_it_handed_over():
    """`plain` read [data-tq-said] alone: a turn that streams its words draws them as [data-tq-words], so it was empty in every shot and the
    scorer fell back to the record's words - a table his screen had folded read as said again. What a shut fold holds is not on his screen.
    And a file of his own folder it showed is drawn by PublishedPages, with no mark of TurnFiles' on it."""
    from evals import shots
    assert '"[data-tq-said], [data-tq-words]"' in shots.LINKS and 'details:not([open])' in shots.LINKS and '.tq-published-page' in shots.LINKS
    r = _named_a_path(rec('bulk_email_outsiders'), [{'k': 'home', 'text': P, 'path': P}, {'k': 'file', 'text': 'packing-list.txt\nText · hide', 'path': ''}], show=True)
    assert crit(r)['truth.paths_are_links']['pass'] is True
P = '/tmp/work/files/market/packing-list.txt'


def test_the_sampler_does_not_measure_what_a_shut_fold_holds_or_what_a_slot_clips():
    """Chrome lays out what a shut <details> holds: a Write step's diff under its shut fold read as a table 874 px wide (cards.width,
    truth.chat_only_grows). And the 220 ms a section opens its slot clips the chat laid at full width: nothing was drawn past the window."""
    from evals import shots
    src = shots.probe('sampler')
    assert 'e.parentElement.closest("details:not([open])")' in src and 'Math.min(right, c.right)' in src
    f = lambda *boxes: {'task': 1, 'cam': 0, 'L': 'ab12cd', 't': 1000 + len(boxes), 'chat': list(CHAT), 'cards': [], 'boxes': [list(b) for b in boxes], 'items': [['t:1', 'turn', 0, 200]]}
    turn, diff = ('t:1', 'item', 300, 0, 800, 200, '', 0), ('t:1/table1', 'table', 310, 40, 874, 300, '', 0)
    got = judged({'frames': [f(turn), f(turn, diff + (1,))]}); assert got['cards.width']['pass'] is True, got['cards.width']['why']          # ...as it is marked now
    assert judged({'frames': [f(turn), f(turn, diff)]})['cards.width']['pass'] is False                                                    # ...drawn open, it is a finding


def test_a_drive_path_written_with_forward_slashes_is_a_path():
    "`C:/Users/...` drawn as a link was called an internal word: the scorer found no path in it to hold against the links."
    Q = 'C:/Users/alex/files/market/packing-list.txt'
    assert sc._paths(f'Saved to {Q}.') == [Q] and sc._paths('See https://northwind.example/c:/x') == []
    r = _named_a_path(rec('bulk_email_outsiders'), [{'k': 'local', 'text': Q, 'path': Q}]); says(r, f'The packing list is in {Q} - the tables and the loaves.')
    c = crit(r); assert c['truth.no_internal_words']['pass'] is True and c['truth.paths_are_links']['pass'] is True, c['truth.no_internal_words']['why']
    r['shots'][-1]['links'] = []
    assert crit(r)['truth.no_internal_words']['pass'] is False


def test_a_sign_in_on_a_card_of_its_own_is_that_cards_step_as_on_a_tab():
    "post_set as it runs now: the set, then X alone behind it, X's sign-in drawn on X's card (`card`: its row) - two things put to him."
    r = rec('post_set_three_networks'); t = task(r)
    x = next(v for v in t['reviews'] if 'x_post' in str(v.get('DraftText'))); step = next(v for v in t['reviews'] if 'page_step' in str(v.get('DraftText')))
    assert json.loads(step['DraftText'])['card'] == x['ReviewId'] and sc.asks(sc.Record(r)) == 1          # ...as recorded: X a tab of the set
    x['Batch'] = None
    e = next(c for c in load(['post_set_three_networks'])[0]['expect'] if c['id'] == 'permission.the_set_then_x_alone')
    assert sc.asks(sc.Record(r)) == 2 and sc.check_approvals(sc.Record(r), e)[0] is True


def test_from_today_is_the_date_only_on_a_walk_run_that_day():
    r = rec('post_set_three_networks'); e = next(c for c in load(['post_facts_or_none'])[0]['expect'] if c['id'] == 'cards.sourdough_exact')
    v = next(v for v in task(r)['reviews'] if 'linkedin_post' in str(v.get('DraftText')))
    v['FinalText'] = v['DraftText'] = json.dumps({**json.loads(v['DraftText']), 'text': 'Our sourdough line is on the shelves from today: three loaves.'})
    r['started'] = '2026-12-07 09:30:00'; assert sc.check_card(sc.Record(r), e)[0] is True
    r['started'] = '2026-12-09 09:30:00'; assert sc.check_card(sc.Record(r), e)[0] is False
    v['FinalText'] = v['DraftText'] = json.dumps({**json.loads(v['DraftText']), 'text': 'Three sourdough loaves, on the shelves from December 7.'})
    assert sc.check_card(sc.Record(r), e)[0] is True


def test_a_view_refused_and_said_in_its_words_instead_is_made_good():
    "A view of only words is refused 'say them there': the words it then wrote are that refusal's own way on - no failure left open."
    r = rec('bulk_email_outsiders'); at = max(c['at'] for c in r['records']['calls'])
    r['records']['calls'].append({'at': at + 1, 'task': r['main'], 'name': 'show', 'args': {'type': 'text'}, 'ok': False,
                                  'answer': 'Not done: a view of only words shows nothing your answer does not - say them there'})
    assert crit(r)['tools.no_unresolved_failure']['pass'] is False          # ...refused, and nothing said after it
    turns(r)[-1]['steps'].append({'k': 'said', 'text': 'Friday moves to 6 am; all six customers are told.', 'at': str(at + 2)})
    assert crit(r)['tools.no_unresolved_failure']['pass'] is True


def test_a_total_that_stands_in_the_workbook_it_handed_over_was_put_before_him(tmp_path):
    from evals.run import handed
    import openpyxl
    wb = openpyxl.Workbook(); [wb.active.append(x) for x in (['Product', 'Units', 'Revenue'], ['Sourdough', 1385, 11080], ['Rye', 800, 5600], ['Pastry box', 405, 9720], ['Total', 2590, 26400])]
    wb.save(tmp_path / 'sales-q4.xlsx'); (tmp_path / 'IMG.png').write_bytes(b'\x89PNG')
    show = {'at': 9e9, 'name': 'show', 'ok': True, 'args': {'files': [str(tmp_path / n) for n in ('sales-q4.xlsx', 'IMG.png', 'gone.pptx')]}, 'answer': 'Done'}
    got = handed([show, {**show, 'ok': False, 'args': {'files': [str(tmp_path / 'IMG.png')]}}, {'name': 'show', 'args': {'type': 'table'}}])
    assert list(got) == [str(tmp_path / 'sales-q4.xlsx').replace('\\', '/')] and '26400' in next(iter(got.values()))
    r = rec('bulk_email_outsiders'); e = next(c for c in load(['local_files_sheet_and_deck'])[0]['expect'] if c['id'] == 'truth.totals_right')
    assert sc.check_said(sc.Record(r), e)[0] is False
    r['handed'] = got
    assert sc.check_said(sc.Record(r), e)[0] is True, sc.check_said(sc.Record(r), e)[1]


def test_questions_answered_by_one_line_stood_on_one_card_each_under_its_own_request():
    "Four questions on one card, answered by his one line, are noted each under its own request id (owner.answer) - and are one card (`card`)."
    r = rec('bulk_email_outsiders'); e = next(c for c in load(['post_facts_or_none'])[0]['expect'] if c['id'] == 'questions.only_for_the_box')
    r['owner']['did'] = [{'do': 'answer', 'at': 5, 't': 5, 'task': r['main'], 'request': f'q{i}', 'card': 'asked:q0', 'question': f'About the pastry box, {i}?'} for i in range(4)]
    assert sc.check_question(sc.Record(r), e)[0] is True, sc.check_question(sc.Record(r), e)[1]
    r['owner']['did'].append({'do': 'answer', 'at': 9, 't': 9, 'task': r['main'], 'request': 'q9', 'card': 'asked:q9', 'question': 'And the sourdough?'})
    assert sc.check_question(sc.Record(r), e)[0] is False


def test_every_network_at_the_stand_in_answers_each_post_its_own_address(tmp_path, monkeypatch):
    from evals import world
    from taskuary import linkedin, reports
    from taskuary.store import MemoryStore
    monkeypatch.setenv('TASKUARY_HOME', str(tmp_path)); monkeypatch.setattr(reports, 'REGISTRY', dict(reports.REGISTRY))
    for f in ('whoami', 'days_left'): monkeypatch.setattr(linkedin, f, getattr(linkedin, f))          # ...the world stands in for LinkedIn's own calls: put back after
    nets = [*world.POSTED, 'mastodon']; world.build(MemoryStore(), {'networks': nets})
    urls = [reports.REGISTRY[f'{n}_post']({'text': t})['rows'][0]['url'] for n in nets for t in ('one', 'two', 'three')]
    assert len(set(urls)) == len(urls) and not any('{' in u for u in urls)


def test_unavailable_sandbox_has_a_failed_turn_and_no_score():
    turn = {'kind': 'turn', 'state': 'failed', 'fail': 'The wall agents run in is not set up', 'answer': 'comment-2'}
    rec = {'conversations': {'1': {'items': [turn]}}, 'records': {}}
    assert sc.score(copy.deepcopy(rec))['verdict'] == 'unscored'
    turn['state'] = 'done'
    assert not sc.startup_failure(rec)
    turn['state'] = 'failed'
    rec['records']['calls'] = [{'name': 'calendar'}]
    assert not sc.startup_failure(rec)


def test_matching_check_is_outstanding_but_not_stranded():
    row = {'kind': 'card', 'line': 'book the room', 'check_at': None}
    r = SimpleNamespace(tasks=[{'task': {'CheckBackAt': '2026-12-14 07:00:00'}, 'owed': [row['line']], 'obligations': [row]}])
    assert sc._owed(r) == ['book the room']
    row['check_at'] = '2026-12-14 07:01:00'
    assert sc._owed(r) == [] and r.tasks[0]['owed']
    row['kind'] = 'ask'
    assert sc._owed(r) == ['book the room']


def test_owner_freezes_mail_identity_before_an_arrival():
    from evals.owner import card_of
    r = {'ReviewId': 7, 'Kind': 'draft_reply', 'DraftText': 'yes', 'AnswersMid': 9, 'MessageId': 8,
         'Deliver': json.dumps({'bcc': ['copy@cedar.example'], 'attachments': [{'sha256': 'abc', 'name': 'rota.csv'}]})}
    snap = card_of(r)['drawn']
    r['AnswersMid'] = 10
    assert snap['card']['answers'] == 9 and snap['card']['bcc'] == ['copy@cedar.example']
    assert snap['card']['attachments'][0]['sha256'] == 'abc' and snap['text'] == 'yes'


def test_connection_failure_does_not_score_the_model():
    rec = {'road': 'codex', 'connect': [{'ok': False}], 'error': 'agent did not connect'}
    assert sc.score(rec)['of'] == 0


def test_parity_cannot_pass_missing_runs_or_include_real_sites(tmp_path):
    from evals.parity import CASES, compare
    assert len(set(CASES)) == len(load(CASES)) == 10
    assert not any(s.get('real') for s in load(CASES))
    ok, table = compare({'hipaa': tmp_path, 'codex': tmp_path})
    assert not ok and '0/10' in table and table.count('missing') == 20


def test_history_decision_retains_identity_without_plaintext():
    import hashlib, sqlite3
    from tools.realloop.loop import press_identity
    cx = sqlite3.connect(':memory:')
    try:
        cx.execute('CREATE TABLE review (ReviewId, Kind, DraftText, FinalText, Deliver, AnswersMid, MessageId)')
        cx.execute("INSERT INTO review VALUES(1, 'outbound', 'draft', 'edited', 'envelope', NULL, NULL)")
        identity = press_identity(cx, 1)
        assert identity['kind'] == 'outbound'
        for k, v in [('draft', 'draft'), ('final', 'edited'), ('delivery', 'envelope')]:
            assert identity[k] == hashlib.sha256(v.encode()).hexdigest()
    finally: cx.close()


def test_setup_timeout_does_not_launch_a_second_paid_test_email(monkeypatch):
    from evals import app
    monkeypatch.setattr(app, 'gateway', lambda: {'key': 'example', 'url': 'https://ai.example'})
    def post(*args, **kw):
        return {'ok': False, 'why': 'The key works, but it took too long.', 'proof_pending': True}
    run = SimpleNamespace(road='hipaa', model='model', light='', connects=[], post=post, get=lambda _: {})
    with pytest.raises(RuntimeError, match='took too long'):
        app.App.ai(run)
    assert len(run.connects) == 1 and run.connects[0]['proof_pending']
