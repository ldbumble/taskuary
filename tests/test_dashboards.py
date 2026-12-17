"""Dashboards: a report you look at. The spec is checked before it is kept, a run is deterministic (no AI, ever), the rows
are kept for the page to slice, and its one row under Reports says it is fresh and opens the dashboard (dashboards.py)."""
import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from taskuary import compose, dashboards, funnel, reports
from taskuary.store import MemoryStore


def _day(n): return (datetime.now() - timedelta(days=n)).strftime('%Y-%m-%d')


SPEC = {'type': 'dashboard', 'title': 'Northwind desk', 'daily_at': '07:00',
        'sources': [{'key': 'tasks', 'label': 'Tasks', 'type': 'taskuary_data', 'dataset': 'tasks', 'date': 'arrived'}],
        'filters': {'range': 30, 'segment': 'kind'},
        'components': [{'kind': 'stat', 'title': 'Open tasks', 'source': 'tasks', 'agg': 'count', 'where': {'state': 'open'}},
                       {'kind': 'bar', 'title': 'Open by kind', 'source': 'tasks', 'x': 'kind', 'where': {'state': 'open'}},
                       {'kind': 'list', 'title': 'Open now', 'source': 'tasks', 'label': 'title', 'meta': 'kind'}]}


def _store():
    s = MemoryStore()
    for title, kind, status in (('Reconcile the GL export', 'general', 'open'), ('Census sync fails', 'coding', 'open'),
                                ('Resend the Q3 numbers', 'reply', 'done')):
        s.create_task({'Title': title, 'Kind': kind, 'Status': status}, 'owner')
    return s


def _save(s, spec=SPEC):
    sid = s.save_source({'Channel': 'report', 'Address': spec['title'], 'Active': 1, 'ConfigJson': json.dumps(spec)}, 't')
    return s.get_source(sid)


# ── the spec ──────────────────────────────────────────────────────────────────────────────────────────
def test_a_good_spec_validates():
    assert dashboards.validate(SPEC, MemoryStore()) == (True, '')


@pytest.mark.parametrize('change, says', [
    ({'title': ''}, 'no title'),
    ({'sources': []}, 'no source'),
    ({'components': []}, 'shows nothing'),
    ({'components': [{'kind': 'gauge', 'title': 'Gauge', 'source': 'tasks'}]}, 'not a preset'),
    ({'components': [{'kind': 'bar', 'title': 'B', 'source': 'nowhere', 'x': 'kind'}]}, 'not one of the sources'),
    ({'components': [{'kind': 'bar', 'title': 'B', 'source': 'tasks'}]}, 'needs x'),
    ({'components': [{'kind': 'stat', 'title': 'S', 'source': 'tasks', 'agg': 'sum'}]}, 'adds up'),
    ({'sources': [{'key': 'tasks', 'type': 'taskuary_data', 'dataset': 'tasks'}, {'key': 'tasks', 'type': 'taskuary_data', 'dataset': 'mail'}]}, 'own key'),
    ({'sources': [{'key': 'tasks', 'type': 'intacct'}]}, 'cannot run'),
])
def test_a_spec_that_cannot_draw_is_refused(change, says):
    ok, why = dashboards.validate({**SPEC, **change}, MemoryStore())
    assert not ok and says in why


def test_a_component_bound_to_a_column_its_source_never_returned_is_said():
    data = {'sources': {'tasks': {'label': 'Tasks', 'rows': [{'kind': 'general'}], 'columns': ['kind'], 'failed': False}}}
    spec = {**SPEC, 'components': [{'kind': 'bar', 'title': 'By team', 'source': 'tasks', 'x': 'team'}]}
    out = dashboards.problems(spec, data)
    assert any('By team' in p and 'team' in p for p in out)


# ── the data ─────────────────────────────────────────────────────────────────────────────────────────
def test_taskuary_data_is_rows_a_component_can_bind_to():
    s = _store()
    head, body = reports.REGISTRY['taskuary_data'](reports.resolve_cfg(s, {'type': 'taskuary_data', 'dataset': 'tasks'}))
    rows = dashboards.rows_of(body)
    assert head.startswith('3 ') and {r['state'] for r in rows} == {'open', 'closed'}
    assert {'task_id', 'ref', 'kind', 'arrived'} <= set(rows[0])


def test_an_unknown_dataset_says_which_there_are():
    with pytest.raises(ValueError, match='agent_runs'):
        reports.REGISTRY['taskuary_data']({'store': MemoryStore(), 'dataset': 'nope'})


def test_a_dashboard_keeps_every_row_not_the_report_body_cap(monkeypatch):
    """The 20K body is the AI pass's budget; a dashboard draws all of the rows."""
    rows = [{'n': i, 'pad': 'x' * 80} for i in range(600)]
    monkeypatch.setitem(reports.REGISTRY, '_many', lambda cfg: reports.rows_out(rows, reports.row_limit(cfg)[0]))
    s = MemoryStore()
    data = dashboards.collect(s, {'sources': [{'key': 'm', 'type': '_many'}]})
    assert len(data['sources']['m']['rows']) == 600
    assert len(reports.rows_out(rows, 600)[1]) <= reports.BODY_CHARS        # ...and a report's body is still capped


def test_one_failing_source_is_said_in_place():
    s = MemoryStore()
    data = dashboards.collect(s, {'sources': [{'key': 'a', 'type': 'taskuary_data', 'dataset': 'tasks'},
                                              {'key': 'b', 'type': 'taskuary_data', 'dataset': 'nope'}]})
    assert not data['sources']['a']['failed'] and data['sources']['b']['failed']
    assert 'nope' in data['sources']['b']['error']


def test_the_stat_reads_the_range_and_the_where():
    rows = [{'d': _day(1), 's': 'open', 'v': 2}, {'d': _day(3), 's': 'open', 'v': 4}, {'d': _day(40), 's': 'open', 'v': 9},
            {'d': _day(2), 's': 'done', 'v': 1}]
    got = dashboards.where(dashboards.in_range(rows, 'd', 30), {'s': 'open'})
    assert dashboards.aggregate(got) == 2 and dashboards.aggregate(got, 'sum', 'v') == 6 and dashboards.aggregate(got, 'avg', 'v') == 3
    assert dashboards.fmt(12900) == '12.9K' and dashboards.fmt(None) == '-'


# ── a run ────────────────────────────────────────────────────────────────────────────────────────────
def test_a_run_asks_no_ai_keeps_the_rows_and_files_one_row_that_opens_the_dashboard():
    s = _store(); src = _save(s)
    def no_ai(*a, **k): raise AssertionError('a dashboard run never asks a model')
    out = reports.run_one(s, src, no_ai, 'manual')
    assert not out['failed'] and 'Open tasks 2' in out['subject']
    kept = dashboards.last(s, src['SourceId'])
    assert len(kept['sources']['tasks']['rows']) == 3
    funnel._SOURCES['at'] = 0
    items = funnel.pile(s, force=True)['items']
    item = next(i for i in items if i.get('source_id') == src['SourceId'])
    msg = s.get_message(out['message_id'])
    assert msg['Channel'] == 'report' and msg['ConversationId'] == f"report:{src['SourceId']}"
    assert item['kind'] == 'report' and item['dashboard'] is True
    assert item['why'] == 'a dashboard you set up refreshed', 'its row says what it is - it read "a report you set up landed"'
    assert not any(i.get('dashboard') for i in items if i is not item)


def test_next_walks_past_a_dashboard_as_it_walks_past_a_report_and_the_next_refresh_brings_it_back():
    """The owner, 2026-10-23: "it shows up on report rail and when you hit next it goes away like report"."""
    from taskuary import concierge
    s = _store(); src = _save(s)
    report = _save(s, {'type': '_none', 'title': 'Plain report'})
    mid = reports.run_one(s, src, None, 'manual')['message_id']
    rmid = s.add_message({'Channel': 'report', 'SourceName': 'Plain report', 'Subject': 'Plain report - 2 rows', 'FromName': 'Plain report',
                          'ConversationId': f"report:{report['SourceId']}", 'SentAt': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                          'BodyText': 'x', 'Status': 'feed'})
    funnel._SOURCES['at'] = 0
    keys = lambda: {a for i in funnel.pile(s, force=True)['items'] for a in i['aliases']}     # the names a row answers to
    assert {f'report:{mid}', f'report:{rmid}'} <= keys()
    from taskuary import railwalk
    railwalk.open(s, f'report:{mid}'); railwalk.next(s, f'report:{mid}')      # Next reads a report and a dashboard alike (rule 4)
    railwalk.open(s, f'report:{rmid}'); railwalk.next(s, f'report:{rmid}')
    after = keys()
    assert f'report:{mid}' not in after and f'report:{rmid}' not in after
    again = reports.run_one(s, s.get_source(src['SourceId']), None, 'manual')['message_id']
    assert f'report:{again}' in keys() and f'report:{mid}' not in keys()


def test_a_second_run_retires_the_first_row():
    s = _store(); src = _save(s)
    first = reports.run_one(s, src, None, 'manual')['message_id']
    reports.run_one(s, src, None, 'manual')
    st = s._one('SELECT Status FROM funnel_state WHERE Key=?', (f'report:{first}',))
    assert st and st['Status'] == 'done'


def test_a_run_whose_every_source_failed_is_the_bells_and_keeps_the_last_rows():
    s = _store(); src = _save(s)
    reports.run_one(s, src, None, 'manual')
    broken = {**SPEC, 'sources': [{'key': 'tasks', 'type': 'taskuary_data', 'dataset': 'gone'}]}
    s.save_source({'SourceId': src['SourceId'], 'ConfigJson': json.dumps(broken)}, 't')
    out = reports.run_one(s, s.get_source(src['SourceId']), None, 'manual')
    assert out['failed'] and out['message_id'] is None
    assert len(dashboards.last(s, src['SourceId'])['sources']['tasks']['rows']) == 3


def test_a_dashboard_is_listed_and_restored_as_a_dashboard():
    from taskuary import recentlydeleted
    s = _store(); src = _save(s)
    assert recentlydeleted.source_kind(src) == 'dashboard'


# ── set up with AI ──────────────────────────────────────────────────────────────────────────────────────
def _model(*answers):
    it = iter(answers)
    def fn(system, user, max_tokens=None):
        fn.seen.append(json.loads(user)); return next(it)
    fn.seen = []
    return fn


def test_the_composer_writes_a_spec_from_the_presets_only():
    s = MemoryStore()
    llm = _model(json.dumps({'config': {**SPEC, 'ai_prompt': 'summarise it', 'deliver': {'to': 'x@example.com'}}, 'explain': 'ok', 'confidence': 'high'}))
    out = compose.compose_dashboard(s, 'my open work by kind', llm)
    assert out['config']['type'] == 'dashboard' and 'ai_prompt' not in out['config'] and 'deliver' not in out['config']
    assert 'taskuary_data' in {c['type'] for c in llm.seen[0]['catalog']}
    assert 'dashboard' not in {c['type'] for c in llm.seen[0]['catalog']}


def test_the_composer_hands_back_a_spec_that_cannot_draw_with_the_reason():
    llm = _model(json.dumps({'config': {**SPEC, 'components': [{'kind': 'donut', 'source': 'tasks'}]}}))
    out = compose.compose_dashboard(MemoryStore(), 'a donut', llm)
    assert 'not a preset' in out['error'] and out['config']


def test_a_report_composer_never_offers_a_dashboard_as_a_source():
    assert 'dashboard' not in {c['type'] for c in compose.catalog(MemoryStore())}


def test_no_ai_says_so_with_its_fix():
    out = compose.compose_dashboard(MemoryStore(), 'anything', None)
    assert out['fix']['label']


def test_a_count_of_what_is_true_now_is_not_cut_by_the_range():
    old = (datetime.now() - timedelta(days=40)).strftime('%Y-%m-%d')
    data = {'sources': {'t': {'rows': [{'arrived': old, 'state': 'open'}, {'arrived': _day(1), 'state': 'open'}]}}}
    spec = {'filters': {'range': 7}, 'sources': [{'key': 't', 'date': 'arrived'}],
            'components': [{'kind': 'stat', 'title': 'Arrived', 'source': 't'}, {'kind': 'stat', 'title': 'Open', 'source': 't', 'range': False}]}
    assert dashboards.headline(spec, data) == [('Arrived', '1'), ('Open', '2')]


def test_the_card_under_the_line_keeps_the_dashboard_mark_and_no_other_card_grows_one():
    from taskuary import concierge
    assert concierge.card_for({'kind': 'report', 'dashboard': True})['dashboard'] is True
    assert 'dashboard' not in concierge.card_for({'kind': 'report'})


# ── the built-in dashboard: Taskuary at a glance (what the End of day checkup is to reports) ─────────────────────────
def _glance_store():
    """A small world with every shape the template reads: mail that became a task, one whose task closed, an fyi, one still
    waiting for an AI; two replies answered; three agent sessions - finished, failed, still going. Invented people only."""
    from taskuary.testing import Factory
    s = MemoryStore(); f = Factory(s)
    at = lambda h: (datetime.now() - timedelta(hours=h)).strftime('%Y-%m-%d %H:%M:%S')
    t1 = f.task(title='Reconcile the GL export', status='open', kind='general')
    t2 = f.task(title='Resend the Q3 numbers', status='done', kind='reply')
    s._exec('UPDATE task SET ClosedAt=? WHERE TaskId=?', (at(2), t2))
    m1 = f.message(task_id=t1, subject='GL export is short', from_name='Erin Blake', sent_at=at(30))
    m2 = f.message(task_id=t2, channel='teams', subject='Q3 numbers?', from_name='Gail Moreno', sent_at=at(20))
    m3 = f.message(status='filed', subject='Portal maintenance Sunday', from_name='Paula Vance', sent_at=at(10))
    m4 = f.message(status='error', subject='Can you look at this', from_name='Erin Blake', sent_at=at(5))
    f.route(m1, t1); f.route(m2, t2); f.route(m3, None, 'file', 'a notice, nothing asked'); f.route(m4, None, 'file', 'awaiting AI triage')
    for mid, tid, decided in ((m1, t1, 28), (m2, t2, 16)):     # answered 2h and 4h after the ask: the median is 3
        rid = f.review(tid, mid, status='approved', draft='Done.', final='Done.')
        s._exec('UPDATE review SET DecidedAt=? WHERE ReviewId=?', (at(decided), rid))
    for sid, tid, kinds in (('s1', t1, (('working', 9), ('finished', 8.5))), ('s2', t2, (('working', 7), ('failed', 6))), ('s3', t1, (('working', 1),))):
        for kind, h in kinds:
            eid = s.add_worker_event({'TaskId': tid, 'Sid': sid, 'Kind': kind, 'Source': 'test', 'EventId': f'{sid}-{kind}'})
            s._exec('UPDATE worker_event SET CreatedAt=? WHERE Id=?', (at(h), eid))
    return s


def test_the_template_is_offered_and_every_install_has_it_like_the_end_of_day_checkup():
    from taskuary.store import SEEDED_REPORTS
    assert [t['key'] for t in dashboards.templates()] == ['glance'] and dashboards.template('nope') is None
    assert ('glance_dashboard_seeded', 'Taskuary at a glance', 'dashboard') in SEEDED_REPORTS
    rows = [r for r in MemoryStore().list_sources(active_only=False) if r['Address'] == 'Taskuary at a glance']
    cfg = json.loads(rows[0]['ConfigJson'])          # ...as written, plus what every report row is given (its routing)
    assert len(rows) == 1 and rows[0]['Owner'] == 'template' and {k: cfg[k] for k in dashboards.GLANCE} == dashboards.GLANCE
    t = dashboards.template('glance'); t['config']['title'] = 'changed'
    assert dashboards.GLANCE['title'] == 'Taskuary at a glance'          # a copy: using it never edits the shared spec


def test_the_template_validates_reads_only_taskuary_data_and_fits_one_screen():
    spec = dashboards.GLANCE
    assert dashboards.validate(spec, MemoryStore()) == (True, '')
    assert {x['type'] for x in spec['sources']} == {'taskuary_data'}
    assert len(spec['components']) <= dashboards.MAX_COMPONENTS
    # ONE STORY (the owner, 2026-11-25): the week's numbers first, then every day in one chart, the flow beside what waits, then the cost
    assert [c['kind'] for c in spec['components']] == ['kpis', 'trend', 'list', 'timeline', 'heatmap', 'bar', 'compare', 'pie', 'kpis']
    assert len({c['title'] for c in spec['components']}) == 9 and not any(c.get('title') == 'Who writes most' for c in spec['components'])


def test_the_template_runs_deterministically_over_the_apps_own_rows():
    s = _glance_store()
    one, two = dashboards.collect(s, dashboards.GLANCE), dashboards.collect(s, dashboards.GLANCE)
    assert one['sources'] == two['sources'] and not dashboards.problems(dashboards.GLANCE, one)
    src = one['sources']
    stages = [r['stage'] for r in src['flow']['rows']]
    assert [stages.count(x) for x in dashboards.STAGES] == [4, 3, 2, 1]      # came in, triaged (not the one waiting on an AI), on a task, closed
    runs = {r['run_id']: r for r in src['agents']['rows']}
    assert {k: r['outcome'] for k, r in runs.items()} == {'s1': 'finished', 's2': 'failed', 's3': 'working'}
    assert runs['s1']['minutes'] == 30 and runs['s3']['minutes'] is None
    tiles = dict(dashboards.headline(dashboards.GLANCE, one))
    assert tiles == {'Came in': '4', 'Became work': '2', 'Waiting on you': '1', 'Your reply': '3 h', 'Agent session': '45 min',
                     'AI spend': '-', 'Cost per task': '-', 'Done': '1'}      # no AI ran in this store


def test_waiting_on_you_is_the_rails_fact_never_every_open_task():
    """Walk 20: "Waiting on you 10" counted tasks that waited on Erin, on a vendor and on an agent at work. The tile and the list read whose move
    it is from taskstate.standing - the one fact the rail and the header say."""
    from unittest import mock
    from taskuary import taskstate
    from taskuary.testing import Factory
    s = MemoryStore(); f = Factory(s)
    mine, erins, working = f.task('Approve the Trainly quote'), f.task('Spendly numbers from Erin'), f.task('Draft the budget memo')
    said = {mine: 'you', erins: 'them', working: 'agent'}
    with mock.patch.object(taskstate, 'standing', lambda st, tid, key=None: {'waits_on': said.get(tid)}):
        data = dashboards.collect(s, dashboards.GLANCE)
        tiles = dict(dashboards.headline(dashboards.GLANCE, data))
    assert tiles['Waiting on you'] == '1', tiles
    rows = dashboards.tile_rows(dashboards.GLANCE, data, next(c for c in dashboards.GLANCE['components'] if c['kind'] == 'list'), 7)
    assert [r['title'] for r in rows] == ['Approve the Trainly quote'], rows


def test_a_components_own_range_and_the_median_are_checked():
    bad = {**SPEC, 'components': [{'kind': 'progress', 'title': 'P', 'source': 'tasks', 'target': 5, 'range': 12}]}
    assert 'own "range"' in dashboards.validate(bad, MemoryStore())[1]
    assert dashboards.aggregate([{'v': 1}, {'v': 9}, {'v': 3}], 'median', 'v') == 3
    assert dashboards.aggregate([{'v': 1}, {'v': 4}], 'median', 'v') == 2.5


def test_the_template_endpoint_hands_it_drawn_over_this_installs_rows():
    from unittest import mock
    from fastapi.testclient import TestClient
    from taskuary import server
    s = _glance_store()
    with mock.patch.object(server, 'store', s):
        c = TestClient(server.app)
        assert [t['key'] for t in c.get('/api/dashboards/templates').json()['templates']] == ['glance']
        got = c.get('/api/dashboards/templates/glance').json()
        assert c.get('/api/dashboards/templates/nope').status_code == 404
    assert got['config'] == dashboards.GLANCE and len(got['data']['sources']['mail']['rows']) == 4 and got['problems'] == []


def test_the_built_in_one_is_an_ordinary_dashboard_edited_and_kept_like_any_other():
    """The owner, 2026-10-24: configurable, in the Dashboards section like reports. The seeded row is a dashboard row like any other:
    its components and their targets change through the same save and the same check, and nothing puts the shipped spec back."""
    from unittest import mock
    from fastapi.testclient import TestClient
    from taskuary import server
    s = MemoryStore()
    row = next(r for r in s.list_sources(active_only=False) if r['Address'] == dashboards.GLANCE['title'])
    cfg = json.loads(row['ConfigJson'])
    goal = next(c for c in cfg['components'] if c['kind'] == 'list'); goal['limit'] = 3
    cfg['components'] = [c for c in cfg['components'] if c['title'] != 'AI spend by who']
    post = lambda c, spec: c.post('/api/sources', json={'SourceId': row['SourceId'], 'Channel': 'report', 'Address': spec['title'],
                                                        'ConfigJson': json.dumps(spec), 'Active': True})
    with mock.patch.object(server, 'store', s):
        c = TestClient(server.app)
        assert post(c, cfg).status_code == 200
        assert post(c, {**cfg, 'components': [{**goal, 'source': 'gone'}]}).status_code == 422     # ...the check any dashboard's save runs
        got = c.get(f"/api/dashboards/{row['SourceId']}").json()['config']
    assert next(x for x in got['components'] if x['kind'] == 'list')['limit'] == 3
    assert 'AI spend by who' not in [x['title'] for x in got['components']]
    s._heal_seeded_report_owner()                                       # the heal that runs on start leaves an edited one alone
    assert json.loads(s.get_source(row['SourceId'])['ConfigJson'])['components'] == got['components']


def test_an_s3_source_on_a_dashboard_reads_its_object_path_and_keeps_its_own_name():
    """A dashboard source's `key` is its name (what a component reads); an S3 executor reads `key` as the object path. On a dashboard
    the path is `object_key`, handed over as the executor's `key`; a dashboard saved with the path in `key` itself still reads it."""
    from unittest import mock
    seen, real = [], reports.executor_for
    def s3(cfg): seen.append(dict(cfg)); return 'ok', '{"day": "%s", "file": "a.csv"}\n{"day": "%s", "file": "b.csv"}' % (_day(0), _day(1))
    spec = {'type': 'dashboard', 'title': 'Exports',
            'sources': [{'key': 's1', 'label': 'Exports', 'type': 's3_object', 'bucket': 'northwind-exports', 'object_key': 'reports/latest.jsonl', 'date': 'day'},
                        {'key': 'reports/old.jsonl', 'label': 'Old', 'type': 's3_object', 'bucket': 'northwind-exports'},      # saved before object_key
                        {'key': 'listing', 'label': 'Listing', 'type': 's3_object', 'bucket': 'northwind-exports', 'prefix': 'reports/'}],
            'components': [{'kind': 'stat', 'title': 'Files', 'source': 's1', 'agg': 'count'}]}
    with mock.patch.object(reports, 'executor_for', lambda t: s3 if t == 's3_object' else real(t)), \
         mock.patch.object(reports, 'gate', lambda store, sub: None), mock.patch.object(reports, 'resolve_cfg', lambda store, cfg: cfg):
        data = dashboards.collect(MemoryStore(), spec)
    assert [c.get('key') for c in seen] == ['reports/latest.jsonl', 'reports/old.jsonl', None]      # the listing reads no object
    assert all('object_key' not in c for c in seen) and seen[2]['prefix'] == 'reports/'
    assert list(data['sources']) == ['s1', 'reports/old.jsonl', 'listing'] and len(data['sources']['s1']['rows']) == 2
    assert dict(dashboards.headline(spec, data)) == {'Files': '2'} and not dashboards.problems(spec, data)
    # ...any other type only loses its name (no other executor reads a `key`), and a report never passes through run_cfg at all
    assert dashboards.run_cfg({'type': 'rest', 'key': 'tasks', 'url': 'https://api.example.com'}) == {'type': 'rest', 'url': 'https://api.example.com'}


def test_the_editors_dataset_picker_lists_every_dataset_the_server_serves():
    words = json.loads(Path(dashboards.__file__).with_name('words.json').read_text(encoding='utf-8'))
    assert set(words['dashboard']['datasets']) == set(dashboards.DATASETS)


def test_a_run_over_sources_with_no_rows_yet_puts_nothing_on_the_rail():
    # a fresh install: Taskuary's own tables are empty, so the built-in dashboard has nothing to show - the empty rail's "connect an AI"
    # stays where it is, and the page still opens over the empty rows
    s = MemoryStore(); src = _save(s)
    out = reports.run_one(s, src, None, 'schedule')
    assert out['message_id'] is None and not out['failed'] and 'nothing to show yet' in out['subject']
    funnel._SOURCES['at'] = 0
    assert not any(i.get('source_id') == src['SourceId'] for i in funnel.pile(s, force=True)['items'])


def test_a_run_whose_every_number_is_nothing_puts_nothing_on_the_rail():
    # a fresh install's first sync: only the AI-use source had rows (the first-run checks, no tokens counted), so the glance landed
    # "Came in 0 · New tasks 0 · Open now 0" - and stood on the rail beside the tasks the owner opened next, until the next morning's run
    s = MemoryStore()
    spec = {**SPEC, 'sources': SPEC['sources'] + [{'key': 'ai', 'label': 'AI used', 'type': 'taskuary_data', 'dataset': 'ai_usage', 'date': 'day'}],
            'components': SPEC['components'] + [{'kind': 'stat', 'title': 'AI tokens', 'source': 'ai', 'agg': 'sum', 'y': 'tokens'}]}
    src = _save(s, spec)
    data = {'sources': {'tasks': {'label': 'Tasks', 'rows': [], 'failed': False},
                        'ai': {'label': 'AI used', 'rows': [{'day': _day(0), 'tokens': None, 'calls': 1}], 'failed': False}}}
    from unittest import mock
    with mock.patch.object(dashboards, 'collect', lambda store, cfg: data):
        out = dashboards.file_run(s, src, spec)
    assert out['message_id'] is None and not out['failed'] and 'nothing to show yet' in out['subject']
    # ...and a run that has a number to say lands as before
    s.create_task({'Title': 'Reconcile the GL export', 'Kind': 'general', 'Status': 'open'}, 'owner')
    assert dashboards.file_run(s, src, spec)['subject'].endswith('Open tasks 1 · AI tokens -')


def test_the_tasks_dataset_leaves_out_the_assistants_own_chat_records():
    # the owner, 2026-10-26: the built-in dashboard listed "Taskuary guide" - the Assistant's chat record - and it opened an empty task
    s = MemoryStore()
    real = s.create_task({'Title': 'Reconcile the August GL export', 'Kind': 'general', 'Status': 'open'}, 'router')
    s.create_task({'Title': 'Taskuary guide', 'Kind': 'general', 'Status': 'open', 'Source': 'assistant', 'SourceRef': 'assistant:dock'}, 'owner')
    s.create_task({'Title': 'Assistant chat', 'Kind': 'general', 'Status': 'open', 'Source': 'assistant', 'SourceRef': 'assistant:concierge'}, 'owner')
    assert [r['task_id'] for r in dashboards.DATASETS['tasks'][0](s, 90)] == [real]


# ── the built-in dashboard reaches every install ONCE: a fresh home, an older one on its first start since - never twice, never back ──
def _glances(db):
    from taskuary.store import SQLiteStore
    s = SQLiteStore(str(db))
    try: return [r for r in s.list_sources(active_only=False) if r['Address'] == dashboards.GLANCE['title']]
    finally: s.close()


def _older_install(db, made_by_hand=False):
    """A home from before the built-in dashboard shipped: no sentinel, and no row - or one its owner made from New dashboard's template."""
    import sqlite3
    cx = sqlite3.connect(str(db))
    cx.execute("DELETE FROM setting WHERE Name='glance_dashboard_seeded'")
    if made_by_hand: cx.execute("UPDATE source SET Owner='owner' WHERE Address=?", (dashboards.GLANCE['title'],))
    else: cx.execute('DELETE FROM source WHERE Address=?', (dashboards.GLANCE['title'],))
    cx.commit(); cx.close()


def test_a_fresh_home_has_the_built_in_dashboard_once_and_a_restart_adds_no_second(tmp_path):
    db = tmp_path / 'taskuary.db'
    one, two = _glances(db), _glances(db)
    assert len(one) == 1 and [r['SourceId'] for r in two] == [one[0]['SourceId']]
    assert one[0]['Active'] == 1 and json.loads(one[0]['ConfigJson'])['type'] == 'dashboard'


def test_an_older_install_gets_it_on_its_next_start_and_only_once(tmp_path):
    db = tmp_path / 'taskuary.db'
    _glances(db); _older_install(db)
    got, again = _glances(db), _glances(db)
    assert len(got) == 1 and got[0]['Owner'] == 'template' and [r['SourceId'] for r in again] == [got[0]['SourceId']]


def test_an_install_that_already_made_it_from_the_template_keeps_its_own_and_gets_no_twin(tmp_path):
    db = tmp_path / 'taskuary.db'
    _glances(db); _older_install(db, made_by_hand=True)
    got = _glances(db)
    assert len(got) == 1 and got[0]['Owner'] == 'owner'


def test_paused_it_stays_paused_and_deleted_it_stays_deleted(tmp_path):
    from taskuary.store import SQLiteStore
    db = tmp_path / 'taskuary.db'
    (row,) = _glances(db)
    s = SQLiteStore(str(db)); s.save_source({'SourceId': row['SourceId'], 'Active': 0}, 'owner'); s.close()
    assert [r['Active'] for r in _glances(db)] == [0]                    # a restart never switches it back on
    s = SQLiteStore(str(db)); s.delete_source(row['SourceId']); s.close()
    assert _glances(db) == [] and _glances(db) == []                     # ...and deleted, it does not come back


# ── a tile is one sentence (the owner, 2026-11-06: "maybe we should just use text to say what it shows") ─────────────────────
TILE = {'kind': 'stat', 'title': 'Open tasks', 'source': 'tasks', 'agg': 'count', 'where': {'state': 'open'}, 'range': False, 'good': 'down'}


def test_a_good_sentence_comes_back_as_one_checked_tile_carrying_its_words():
    llm = _model(json.dumps({'component': {**TILE, 'colour': 'red'}}))
    out = compose.compose_tile(_store(), SPEC, ' How many tasks are open right now, lower is better ', llm)
    assert out == {'component': {**TILE, 'said': 'How many tasks are open right now, lower is better'}}, 'a key no preset reads is dropped'
    (ask,) = llm.seen
    src = ask['sources'][0]
    assert ask['sentence'].startswith('How many') and src['key'] == 'tasks' and 'state' in src['columns'] and src['holds']
    assert 'current' not in ask


def test_an_invalid_answer_is_asked_again_once_with_the_reason_and_the_fix_is_kept():
    llm = _model(json.dumps({'component': {**TILE, 'where': {'colour': 'open'}}}), json.dumps({'component': TILE}))
    out = compose.compose_tile(MemoryStore(), SPEC, 'open tasks', llm, current=SPEC['components'][0])
    assert out['component']['where'] == {'state': 'open'} and out['component']['said'] == 'open tasks'
    first, again = llm.seen
    assert first['current']['title'] == 'Open tasks' and 'colour' in again['it_was_refused_because'] and again['your_last_answer']


def test_an_answer_refused_twice_is_said_in_plain_words_and_nothing_more_is_asked():
    llm = _model(json.dumps({'component': {'kind': 'donut', 'source': 'tasks'}}), 'not json at all', 'never asked')
    out = compose.compose_tile(MemoryStore(), SPEC, 'a donut of tasks', llm)
    assert out['error'].startswith('That could not be drawn:') and 'component' not in out and len(llm.seen) == 2


def test_a_sentence_no_source_holds_is_answered_with_the_models_own_words():
    out = compose.compose_tile(MemoryStore(), SPEC, 'revenue by region', _model(json.dumps({'cannot': 'None of the sources has revenue.'})))
    assert out == {'error': 'None of the sources has revenue.'}
    assert compose.compose_tile(MemoryStore(), SPEC, 'anything', None)['fix']['label']                 # no AI: says so, with its fix
    assert 'Say what' in compose.compose_tile(MemoryStore(), SPEC, '  ', _model())['error']


def test_the_tile_check_binds_only_to_columns_a_source_has():
    seen = dashboards.seen_columns(SPEC)                          # no rows yet: what the tasks dataset returns
    assert dashboards.check_tile(SPEC, TILE, seen) == (TILE, '')
    c, why = dashboards.check_tile(SPEC, {**TILE, 'kind': 'bar', 'x': 'region'}, seen)
    assert c is None and 'no column region' in why and 'state' in why
    assert dashboards.check_tile(SPEC, {**TILE, 'w': 7}, seen)[0] is None and dashboards.check_tile(SPEC, 'a tile', seen)[0] is None
    rows = dashboards.seen_columns(SPEC, {'sources': {'tasks': {'rows': [{'state': 'open', 'kind': 'reply'}, {'state': 'closed', 'kind': 'reply'}]}}})
    assert rows['tasks'] == {'columns': ['state', 'kind'], 'values': {'state': ['open', 'closed'], 'kind': ['reply']}}


def test_the_endpoint_turns_a_sentence_into_a_tile_against_the_sources_it_was_sent(monkeypatch):
    from unittest import mock
    from fastapi.testclient import TestClient
    from taskuary import server, llm as llm_mod
    llm = _model(json.dumps({'component': TILE}))
    monkeypatch.setattr(llm_mod, 'build_llm', lambda store, job=None, **kw: llm if job == 'report' else None)
    with mock.patch.object(server, 'store', _store()):
        got = TestClient(server.app).post('/api/dashboards/tile', json={'config': SPEC, 'said': 'open tasks now'}).json()
    assert got == {'component': {**TILE, 'said': 'open tasks now'}}
    assert set(llm.seen[0]['sources'][0]['values']['state']) == {'open', 'closed'}, 'the sources were read: the model sees their values'


def test_the_composer_mends_a_tile_it_got_wrong_through_the_same_sentence_road():
    bad = {'kind': 'bar', 'title': 'By region', 'said': 'Tasks by region', 'source': 'tasks', 'x': 'region'}
    llm = _model(json.dumps({'config': {**SPEC, 'components': [SPEC['components'][0], bad]}}),
                 json.dumps({'component': {'kind': 'bar', 'title': 'By kind', 'source': 'tasks', 'x': 'kind'}}))
    out = compose.compose_dashboard(MemoryStore(), 'my open work', llm)
    assert [c['title'] for c in out['config']['components']] == ['Open tasks', 'By kind']
    assert out['config']['components'][1]['said'] == 'Tasks by region' and llm.seen[1]['sentence'] == 'Tasks by region'
    assert all(c['said'] for c in out['config']['components']), 'a tile the model wrote no sentence for is described'


def test_the_describer_says_a_tile_plainly_from_its_config_alone():
    d = lambda c: dashboards.describe(c, SPEC)
    assert d(TILE) == 'The count of tasks where state is open right now, lower is better'
    assert d({'kind': 'stacked', 'source': 'tasks', 'x': 'arrived', 'series': 'kind', 'agg': 'sum', 'y': 'hours'}) == \
        'The total hours of tasks per arrived, split by kind, stacked'
    assert d({'kind': 'progress', 'source': 'tasks', 'range': 7, 'target': 15}) == 'The count of tasks in the last 7 days, toward a target of 15'
    assert d({'kind': 'list', 'source': 'tasks', 'label': 'title', 'meta': 'waiting', 'sort': '-arrived', 'limit': 6}) == \
        'A list of tasks, each reading its title with its waiting under it, sorted by arrived, highest first, at most 6'
    assert d({'kind': 'bar', 'source': 'gone', 'x': 'kind', 'limit': 8}) == 'The count of gone per kind, top 8'
    assert dashboards.describe({'kind': 'stat', 'source': 'ai', 'agg': 'median', 'y': 'tokens'}, dashboards.GLANCE) == 'The median tokens of AI used'


def test_every_saved_tile_has_a_sentence_and_the_built_in_ones_keep_their_hand_written_words():
    assert all(c['said'] for c in dashboards.GLANCE['components'])
    old = {**dashboards.GLANCE, 'components': [{k: v for k, v in c.items() if k != 'said'} | ({'source': 'ai_used'} if c.get('source') == 'ai' else {})
                                              for c in dashboards.GLANCE['components']] + [{'kind': 'stat', 'title': 'Mine', 'source': 'mail'}]}
    got = dashboards.with_said(old)['components']
    assert [c['said'] for c in got[:-1]] == [c['said'] for c in dashboards.GLANCE['components']]
    assert got[-1]['said'] == 'The count of what came in'
    assert dashboards.with_said(dashboards.GLANCE) is dashboards.GLANCE and dashboards.with_said({'type': 'report'}) == {'type': 'report'}


def test_a_run_says_every_panel_so_send_to_agent_hands_over_the_whole_dashboard():
    # Send to agent on a dashboard handed the agent its run's BodyText, and that held the stat tiles only - the agent said the dashboard
    # "shows only totals" while the page drew a goal, a ranking and a list. The run says every panel, as the preview reads it (2026-11-17)
    s = MemoryStore()
    spec = {'type': 'dashboard', 'title': 'Northwind desk', 'filters': {'range': 7},
            'sources': [{'key': 'mail', 'label': 'What came in', 'type': 'taskuary_data', 'dataset': 'mail', 'date': 'day'},
                        {'key': 'tasks', 'label': 'Tasks', 'type': 'taskuary_data', 'dataset': 'tasks', 'date': 'arrived'}],
            'components': [{'kind': 'stat', 'title': 'Came in', 'source': 'mail', 'agg': 'count'},
                           {'kind': 'progress', 'title': 'Closed this week', 'source': 'tasks', 'where': {'state': 'closed'}, 'range': 7, 'target': 15},
                           {'kind': 'bar', 'title': 'Who writes most', 'source': 'mail', 'x': 'sender', 'limit': 8},
                           {'kind': 'list', 'title': 'Waiting longest on you', 'source': 'tasks', 'label': 'title', 'meta': 'waiting',
                            'where': {'state': 'open'}, 'range': False}]}
    data = {'sources': {'mail': {'label': 'What came in', 'head': '3 rows', 'failed': False,
                                 'rows': [{'day': _day(0), 'sender': 'Erin Blake'}, {'day': _day(1), 'sender': 'Erin Blake'},
                                          {'day': _day(2), 'sender': 'Gail Moreno'}]},
                        'tasks': {'label': 'Tasks', 'head': '1 rows', 'failed': False,
                                  'rows': [{'arrived': _day(3), 'state': 'open', 'title': 'Reconcile the GL export', 'waiting': '3 days'}]}}}
    from unittest import mock
    with mock.patch.object(dashboards, 'collect', lambda store, cfg: data):
        out = dashboards.file_run(s, _save(s, spec), spec)
    body = s.get_message(out['message_id'])['BodyText']
    assert out['subject'] == 'Northwind desk — Came in 3'                       # the headline stays the subject
    assert 'last 7 days' in body and 'Came in: 3' in body and 'Closed this week: 0 of 15' in body
    assert 'Who writes most' in body and 'Erin Blake: 2' in body and 'Gail Moreno: 1' in body
    assert 'Waiting longest on you' in body and 'Reconcile the GL export' in body and '3 days' in body
    # ...and the preview a report reads a dashboard by says it in the same words
    with mock.patch.object(dashboards, 'collect', lambda store, cfg: data):
        assert reports._dashboard_preview({**spec, 'store': s}) == (out['subject'].split(' — ', 1)[1], body)


# ── stress round: a spec saved by hand, a run that fails, a number that is not one ──────────────────────
def _post(c, sid, spec):
    return c.post('/api/sources', json={**({'SourceId': sid} if sid else {}), 'Channel': 'report', 'Address': spec['title'],
                                        'ConfigJson': json.dumps(spec), 'Active': True})


def test_a_source_saved_without_a_key_is_read_under_the_name_its_tiles_bind_to():
    """validate names a keyless source s1 and lets a tile read "s1"; the run kept its rows under no name at all, so every tile read
    nothing - and the page looked the source up by a key the spec never carried. The saved spec carries the name the check gave it."""
    from unittest import mock
    from fastapi.testclient import TestClient
    from taskuary import server
    s = _store()
    spec = {**SPEC, 'sources': [{k: v for k, v in SPEC['sources'][0].items() if k != 'key'}],
            'components': [{**c, 'source': 's1'} for c in SPEC['components']]}
    with mock.patch.object(server, 'store', s):
        sid = _post(TestClient(server.app), None, spec).json()['sourceId']
    kept = json.loads(s.get_source(sid)['ConfigJson'])
    assert kept['sources'][0]['key'] == 's1'
    old = s.save_source({'Channel': 'report', 'Address': 'Kept before', 'Active': 1, 'ConfigJson': json.dumps(spec)}, 't')
    with mock.patch.object(server, 'store', s):              # ...one kept before reaches the page under the names its run reads
        assert TestClient(server.app).get(f'/api/dashboards/{old}').json()['config']['sources'][0]['key'] == 's1'
    data = dashboards.collect(s, spec)                       # ...and a spec that still has none reads under the same name
    assert list(data['sources']) == ['s1']
    assert dict((c['title'], v) for c, v in dashboards.numbers(spec, data)) == {'Open tasks': 2}


@pytest.mark.parametrize('change, says', [
    ({'filters': {'range': 'a month'}}, 'date range'),
    ({'filters': 'last month'}, 'filters'),
    ({'components': [{'kind': 'list', 'title': 'Open now', 'source': 'tasks', 'label': 'title', 'limit': 'many'}]}, '"limit" is a number'),
    ({'components': [{'kind': 'progress', 'title': 'Goal', 'source': 'tasks', 'target': 'ten'}]}, '"target" is a number'),
])
def test_a_number_that_is_not_one_is_refused_at_save_not_crashed_on_at_run(change, says):
    """The tile check refused a "limit" that was not a number, but a spec saved whole only met validate, which let it through - and
    the run crashed on int('many'); a date range in words crashed the save itself with a 500."""
    from unittest import mock
    from fastapi.testclient import TestClient
    from taskuary import server
    ok, why = dashboards.validate({**SPEC, **change}, MemoryStore())
    assert not ok and says in why
    with mock.patch.object(server, 'store', _store()):
        r = _post(TestClient(server.app), None, {**SPEC, **change})
    assert r.status_code == 422 and says in r.json()['detail']


def test_a_run_whose_every_source_failed_is_said_on_the_dashboard_it_left_as_it_was():
    """Run now on a dashboard whose one source broke: no new rows were kept, so the page drew the last run's numbers under the last
    run's time, and the press said nothing at all. The failed run is said on the page, with its reason, until a run reads again."""
    from unittest import mock
    from fastapi.testclient import TestClient
    from taskuary import server
    s = _store(); src = _save(s)
    reports.run_one(s, src, None, 'manual')
    broken = {**SPEC, 'sources': [{'key': 'tasks', 'label': 'Tasks', 'type': 'taskuary_data', 'dataset': 'gone'}]}
    s.save_source({'SourceId': src['SourceId'], 'ConfigJson': json.dumps(broken)}, 't')
    reports.run_one(s, s.get_source(src['SourceId']), None, 'manual')
    with mock.patch.object(server, 'store', s):
        c = TestClient(server.app)
        probs = c.get(f"/api/dashboards/{src['SourceId']}").json()['problems']
        assert any(p.startswith('The last run') and 'failed' in p and 'gone' in p for p in probs), probs
        s.save_source({'SourceId': src['SourceId'], 'ConfigJson': json.dumps(SPEC)}, 't')
        reports.run_one(s, s.get_source(src['SourceId']), None, 'manual')
        assert c.get(f"/api/dashboards/{src['SourceId']}").json()['problems'] == []


def test_a_web_source_that_answers_hundreds_of_items_draws_every_one(monkeypatch):
    """A REST answer was pretty-printed and cut at the report's 20K cap even on a dashboard: 500 invoices were no JSON once cut, and no
    line of an indented list is a whole item - so the source said "500 items" and every tile on it counted nothing."""
    from taskuary import webguard

    class Answer:
        def raise_for_status(self): pass
        def json(self): return [{'id': i, 'vendor': 'Payworth', 'amount': i * 1.5, 'status': 'open'} for i in range(500)]
    monkeypatch.setattr(webguard, 'get', lambda *a, **k: Answer())
    spec = {'type': 'dashboard', 'title': 'Bills', 'sources': [{'key': 'bills', 'type': 'rest', 'url': 'https://api.vendor.example/bills'}],
            'components': [{'kind': 'stat', 'title': 'Open bills', 'source': 'bills', 'where': {'status': 'open'}}]}
    data = dashboards.collect(MemoryStore(), spec)
    assert data['sources']['bills']['head'] == '500 items' and len(data['sources']['bills']['rows']) == 500
    assert dashboards.headline(spec, data) == [('Open bills', '500')]
    head, body = reports.run_rest({'url': 'https://api.vendor.example/bills'})        # ...and a report still reads it whole-headed, in its cap
    assert head == '500 items' and len(body) <= reports.BODY_CHARS and json.loads(body.splitlines()[0])['id'] == 0


def test_a_run_without_one_of_its_sources_reaches_the_bell_as_a_reports_does():
    """A report that ran without a source names it in its headline (`Bills: FAILED`) and the bell says "<report> ran without Bills".
    A dashboard's headline was its tiles alone, so one that lost a source drew on - and nothing anywhere but its own page said so."""
    from taskuary import problems
    s = _store()
    spec = {**SPEC, 'sources': SPEC['sources'] + [{'key': 'bills', 'label': 'Bills', 'type': 'taskuary_data', 'dataset': 'gone'}]}
    src = _save(s, spec)
    out = reports.run_one(s, src, None, 'manual')
    assert out['message_id'] and not out['failed'] and out['subject'].endswith('Bills: FAILED')
    rang = [p for p in problems.collect(s) if p['key'] == f"report:{src['SourceId']}"]
    assert rang and rang[0]['title'] == 'Northwind desk ran without Bills' and 'gone' in rang[0]['detail']


def test_a_run_with_nothing_to_show_still_says_the_source_it_went_without_and_the_column_that_went():
    """A run with no number puts nothing on the rail - but it dropped the note with it: a dashboard whose second source broke while
    the first was empty said "Every source was read" in its history and nothing in the bell, and one whose table lost the column
    every tile counted said "none has a number yet"."""
    from taskuary import problems
    s = MemoryStore()
    spec = {**SPEC, 'sources': [{'key': 'replies', 'label': 'Replies', 'type': 'taskuary_data', 'dataset': 'replies'},
                                {'key': 'bills', 'label': 'Bills', 'type': 'taskuary_data', 'dataset': 'gone'}],
            'components': [{'kind': 'stat', 'title': 'Replies sent', 'source': 'replies'}]}
    src = _save(s, spec)
    out = reports.run_one(s, src, None, 'manual')
    assert out['message_id'] is None and not out['failed'] and 'gone' in out['note']
    assert any(p['title'] == 'Northwind desk ran without Bills' for p in problems.collect(s))
    s2 = _store()
    shape = {**SPEC, 'components': [{'kind': 'stat', 'title': 'Open hours', 'source': 'tasks', 'agg': 'sum', 'y': 'hours_open'}]}
    out = reports.run_one(s2, _save(s2, shape), None, 'manual')
    assert out['message_id'] is None and 'no column hours_open' in out['summary']


def test_a_run_whose_numbers_fell_to_nothing_retires_the_row_that_still_said_them():
    """Nothing to show is not news, so no row is put on the rail - but the one before it stayed: "Open tasks 2" stood there the morning
    after both tasks were closed, a number no run said any more. The run retires it, as a run that drew would have."""
    s = _store(); src = _save(s)
    first = reports.run_one(s, src, None, 'manual')['message_id']
    for t in s.list_tasks(): s.update_task(t['TaskId'], {'Status': 'done'}, 'owner')
    spec = {**SPEC, 'components': [SPEC['components'][0]]}
    s.save_source({'SourceId': src['SourceId'], 'ConfigJson': json.dumps(spec)}, 't')
    out = reports.run_one(s, s.get_source(src['SourceId']), None, 'manual')
    assert out['message_id'] is None and 'nothing to show yet' in out['subject']
    st = s._one('SELECT Status FROM funnel_state WHERE Key=?', (f'report:{first}',))
    assert st and st['Status'] == 'done'


@pytest.mark.parametrize('kind,field,column', [('heatmap', 'x', 'kind'), ('compare', 'x', 'kind'), ('timeline', 'label', 'title')])
def test_dated_presets_bind_only_to_known_columns(kind, field, column):
    tile = {'kind': kind, 'source': 'tasks', field: column}
    seen = {'tasks': {'columns': ['kind', 'title', 'arrived']}}
    assert dashboards.check_tile(SPEC, tile, seen) == (tile, '')
    assert not dashboards.check_tile(SPEC, {**tile, field: 'missing'}, seen)[0]
    assert not dashboards.check_tile(SPEC, {**tile, 'range': False}, seen)[0]
    assert not dashboards.check_tile({**SPEC, 'sources': [{'key': 'tasks'}]}, tile)[0]
    assert kind in compose.DASHBOARD_COMPONENTS


def test_glance_upgrades_the_exact_previous_layout_only():
    old = [c.copy() for c in dashboards.GLANCE['components'] if c['kind'] not in ('compare', 'timeline', 'heatmap')]
    old[0]['title'] = 'This week'
    old[2], old[3] = old[3], old[2]
    s = MemoryStore()
    row = next(r for r in s.list_sources(active_only=False) if r['Address'] == dashboards.GLANCE['title'])
    def save(components):
        cfg = {**dashboards.GLANCE, 'components': components, 'daily_at': '09:25'}
        s.save_source({'SourceId': row['SourceId'], 'ConfigJson': json.dumps(cfg)}, 'owner')
    save([{**old[0], 'said': 'My own overview'}, *old[1:]])
    assert dashboards.migrate_glance(s) == 0
    save(old)
    assert dashboards.migrate_glance(s) == 1
    assert dashboards.migrate_glance(s) == 0
    updated = next(r for r in s.list_sources(active_only=False) if r['SourceId'] == row['SourceId'])
    assert json.loads(updated['ConfigJson'])['daily_at'] == '09:25'
