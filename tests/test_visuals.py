import json

import pytest

from taskuary import agenttools, viewspec, visuals


def examples():
    plans = [{'Plan': k, 'Cost': v} for k, v in zip(['Basic', 'Plus', 'Team', 'Enterprise'], [24, 60, 105, 162])]
    months = [{'Month': f'2026-{i:02}-01', 'Tickets': v} for i, v in enumerate([13, 25, 19, 31, 36, 48], 1)]
    days = [{'Stage': k, 'Start': f'2026-04-{a:02}', 'End': f'2026-04-{b:02}'} for k, a, b in
            [('Research', 1, 8), ('Design', 5, 14), ('Build', 12, 24), ('Review', 23, 30)]]
    costs = [{'Team': t, 'Low': n, 'High': n+15} for t, n in zip(['Design', 'Sales', 'Support'], [12, 26, 17])]
    grid = [{'Day': d, 'Shift': s, 'Cases': n} for d, ns in zip(['Mon', 'Tue', 'Wed', 'Thu', 'Fri'],
            [[20, 8, 16], [15, 17, 11], [22, 30, 27], [23, 15, 7], [12, 20, 6]])
            for s, n in zip(['Morning', 'Midday', 'Evening'], ns)]
    points = [{'Hours': i, 'Cases': 2*i + i%3*4} for i in range(1, 20)]
    return [
        dict(type='auto', title='Tickets rose through June', rows=months),
        dict(type='compare', title='Monthly cost by plan', rows=plans),
        dict(type='share', title='Share of spending', rows=plans),
        dict(type='timeline', title='April launch schedule', rows=days, x='Stage', y='Start', series='End'),
        dict(type='range', title='Estimated hours by team', rows=costs, x='Team', y='Low', series='High'),
        dict(type='scatter', title='Hours and completed cases', rows=points, x='Hours', y='Cases'),
        dict(type='histogram', title='Case volume distribution', rows=points, y='Cases'),
        dict(type='boxplot', title='Spread by shift', rows=grid, x='Shift', y='Cases'),
        *[dict(type=k, title='Cases by shift', rows=grid, x='Day', y='Cases', series='Shift')
          for k in ['heatmap', 'grouped', 'stacked', 'trend']],
        dict(type='auto', title='Where cases went', rows=[dict(source='Inbox', target='Resolved', value=24),
             dict(source='Inbox', target='Review', value=9), dict(source='Review', target='Resolved', value=5)]),
    ]


@pytest.mark.parametrize('example', examples(), ids=lambda v: v['type'])
def test_shortcuts_become_checked_views(example):
    result = json.loads(viewspec.shown(example).partition(viewspec.MARK)[2])
    root = result['elements'][result['root']]
    assert root['type'] in ('plot', 'flow')
    if root['type'] == 'plot': assert root['props']['spec']['data']['values'] == example['rows']
    assert viewspec.check(result) == result


def test_auto_is_conservative_and_repairs_wrapped_records():
    def draw(rows, kind='auto'):
        view = viewspec.check(dict(type=kind, rows=rows))
        return view['elements'][view['root']]
    assert draw([{'Open': 1, 'Done': 5}])['type'] == 'stats'
    for rows in [[{'Month': 'Jan', 'Revenue': 12, 'Cost': 7}], [{'a': 'A', 'b': 1}, {'a': 'A', 'b': 2}],
                 [{'a': 'A', 'b': 1}, {'a': 'B', 'b': None}]]:
        assert draw(rows)['type'] == 'table'
    assert draw(['{"Code":"001","Amount":25}'], 'table')['props']['rows'] == [['001', 25]]
    assert set(visuals.RECIPES) <= set(agenttools.TOOLS['show'][2]['properties']['type']['enum'])


def test_nested_shortcut_and_tool_call():
    from taskuary.store import MemoryStore
    store = MemoryStore()
    tid = store.create_task({'Title': 'Northwind', 'Kind': 'general', 'Status': 'open'}, 'owner')
    assert 'Shown' in agenttools.call(store, tid, 'show', examples()[3], {})
    view = viewspec.check({'elements': [examples()[0], examples()[1]]})
    assert sum(e['type'] == 'plot' for e in view['elements'].values()) == 2


def test_invalid_or_misleading_inputs_are_refused():
    for args in [dict(type='share', rows=[{'Plan': 'A', 'Cost': -2}]),
                 dict(type='timeline', rows=[{'Date': 'Feb'}]),
                 dict(type='compare', rows=[dict(x='A', y=1), dict(x='A', y=2)]),
                 dict(type='trend', rows=[dict(x='A', y=float('inf'))])]:
        with pytest.raises(ValueError): viewspec.shown(args)


def test_each_shortcut_has_a_working_retry_and_rows_alone_pick_a_visual():
    for kind in visuals.RECIPES:
        example = viewspec.example_for({'type': kind}, 'missing rows')
        assert example['type'] == kind
        assert viewspec.MARK in viewspec.shown(example)
    v = viewspec.check({'rows': [{'Month': 'May', 'Cases': 8}, {'Month': 'June', 'Cases': 12}]})
    assert v['elements'][v['root']]['props']['spec']['mark']['type'] == 'line'


def test_chart_guide_has_a_runnable_example_for_every_recipe():
    from taskuary import guides
    examples = [json.loads(line) for line in guides.read('charts').splitlines() if line.startswith('{')]
    assert {e['type'] for e in examples} == set(visuals.RECIPES)
    for e in examples: assert viewspec.MARK in viewspec.shown(e)
