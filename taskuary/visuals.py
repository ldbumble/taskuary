"""Small chart recipes for show. Compile to the same checked view that a handwritten spec uses."""
from datetime import date
import math

RECIPES = {
    'auto': 'choose from the rows, keep ambiguous records in a table',
    'compare': 'rank categories by value',
    'trend': 'change over time; optional series for multiple lines',
    'share': 'parts of one total (positive values)',
    'scatter': 'relationship between numeric x and y',
    'histogram': 'frequency of a numeric y',
    'boxplot': 'spread of y by category x',
    'heatmap': 'intensity of y by x and series',
    'grouped': 'compare series side by side within x',
    'stacked': 'contribution of each series to totals by x',
    'timeline': 'date ranges by x, y=start and series=end',
    'range': 'numeric intervals by x, y=low and series=high',
}


def example(kind):
    if kind == 'timeline':
        return dict(type=kind, x='Phase', y='Start', series='End',
                    rows=[dict(Phase='Design', Start='2026-04-01', End='2026-04-07'),
                          dict(Phase='Build', Start='2026-04-05', End='2026-04-20')])
    if kind == 'range':
        return dict(type=kind, x='Phase', y='Low', series='High',
                    rows=[dict(Phase='Design', Low=5, High=9), dict(Phase='Build', Low=12, High=16)])
    if kind in ('grouped', 'stacked', 'heatmap'):
        return dict(type=kind, x='Day', y='Cases', series='Shift',
                    rows=[dict(Day=d, Shift=s, Cases=n) for d, a, b in [('Mon', 4, 8), ('Tue', 7, 5)]
                          for s, n in [('Early', a), ('Late', b)]])
    if kind == 'scatter':
        return dict(type=kind, x='Hours', y='Cases', rows=[dict(Hours=i, Cases=n) for i, n in enumerate([3, 7, 5, 9], 1)])
    if kind in ('histogram', 'boxplot'):
        return dict(type=kind, y='Hours', rows=[dict(Team=t, Hours=n) for t, ns in [('A', [2, 5, 9]), ('B', [4, 7, 8])] for n in ns])
    if kind == 'trend':
        return dict(type=kind, rows=[{'Date': '2026-04-01', 'Cases': 24}, {'Date': '2026-04-02', 'Cases': 18}])
    return dict(type=kind, rows=[dict(Plan='Basic', Cost=12), dict(Plan='Plus', Cost=24)])


def _number(v):
    return type(v) in (int, float) and abs(v) < 1e308 and math.isfinite(v)


def _date(v):
    if not isinstance(v, str) or len(v) != 10: return False
    try: return date.fromisoformat(v).isoformat() == v
    except ValueError: return False


def _field(name, kind='nominal', **options):
    # Vega treats dots and brackets as paths. The rows here are flat.
    key = ''.join(('\\' if c in '.[]\\' else '') + c for c in name)
    return {'field': key, 'type': kind, 'title': name, **options}


def _plot(kind, rows, x, y, series):
    def values(k): return [r[k] for r in rows]
    def distinct(k): return len(set(values(k)))
    def numeric(k): return all(map(_number, values(k)))
    def dates(k): return all(map(_date, values(k)))
    def unique(*keys):
        if len({tuple(r[k] for k in keys) for r in rows}) != len(rows):
            raise ValueError(f'{kind} needs one row per {", ".join(keys)}. Group the figures first or use a table.')
    q = 'quantitative'
    metric = _field(y, q)
    label = _field(x, sort=None, axis=dict(labelLimit=105, labelAngle=0, labelOverlap=True)) if x else None
    enc = dict(tooltip=[_field(c, q if numeric(c) else 'nominal') for c in dict.fromkeys(k for k in (x, y, series) if k)])
    mark, height = dict(type='bar', cornerRadiusEnd=4), 190
    if kind in ('range', 'timeline'):
        unique(x)
        when = kind == 'timeline'
        valid = dates if when else numeric
        if not valid(y) or not valid(series) or any(r[y] > r[series] for r in rows):
            raise ValueError(f'{kind} needs ordered start and end columns of ' + ('YYYY-MM-DD dates' if when else 'numbers'))
        axis = dict(tickCount=4)
        if when: axis['format'] = '%b %d'
        enc.update(y=label, x=_field(y, 'temporal' if when else q, axis=axis, title=None,
                                     scale=dict(type='utc') if when else dict(zero=False)), x2=dict(field=_field(series)['field']))
        mark = dict(type='bar', cornerRadius=5, height=13)
        height = min(300, max(90, len(rows)*34))
    elif kind == 'compare':
        unique(x)
        enc.update(y={**label, 'sort': '-x', 'title': None}, x={**metric, 'axis': dict(tickCount=4)})
        enc['opacity'] = dict(condition=dict(test={'field': metric['field'], 'equal': max(values(y))}, value=1), value=.63)
        height = min(300, max(110, len(rows)*35))
    elif kind == 'trend':
        if series: unique(x, series)
        else: unique(x)
        axis = dict(tickCount=4, labelOverlap=True)
        time = dates(x)
        if time:
            days = (date.fromisoformat(max(values(x))) - date.fromisoformat(min(values(x)))).days
            axis['format'] = '%b %d' if days < 90 else '%b' if days < 365 else '%b %y'
        elif not numeric(x): axis['labelAngle'] = 0
        enc.update(x=_field(x, 'temporal' if time else q if numeric(x) else 'ordinal', axis=axis, title=None if time else x,
                            **({'scale': dict(type='utc')} if time else {'scale': dict(zero=False)} if numeric(x) else {'sort': None})),
                   y=metric)
        mark = dict(type='line', strokeWidth=2.6, point=len(rows) <= 32)
        if series: enc['color'] = _field(series)
    elif kind == 'share':
        unique(x)
        if any(v <= 0 for v in values(y)): raise ValueError('Shares must be positive. Compare signed amounts with compare.')
        if len(rows) > 6: return _plot('compare', rows, x, y, None)
        mark = dict(type='arc', innerRadius=42, padAngle=.025, cornerRadius=4)
        enc.update(theta=metric, color=_field(x, legend=dict(title=None, columns=2, labelLimit=100)))
    elif kind == 'scatter':
        if not numeric(x): raise ValueError('scatter needs two numeric columns x and y')
        mark = dict(type='circle', opacity=.75, size=95)
        enc.update(x=_field(x, q, scale=dict(zero=False), axis=dict(tickCount=4)), y={**metric, 'scale': dict(zero=False)})
        if series: enc['color'] = _field(series)
    elif kind == 'histogram':
        enc = dict(x={**metric, 'bin': dict(maxbins=10)}, y=dict(aggregate='count', type=q, title='Count', axis=dict(tickMinStep=1)))
        mark['tooltip'] = True
    elif kind == 'boxplot':
        mark = dict(type='boxplot', extent=1.5, size=18)
        enc = dict(x=label, y={**metric, 'scale': dict(zero=False)})
    else:
        unique(x, series)
        if kind == 'heatmap':
            mark = dict(type='rect', cornerRadius=3)
            enc.update(x=label, y=_field(series, sort=None), color={**metric, 'scale': dict(scheme='tealblues')})
            height = min(300, max(100, distinct(series)*34))
        else:
            enc.update(x=label, y=metric, color=_field(series))
            if kind == 'grouped': enc['xOffset'] = _field(series)
            else: mark = dict(type='bar')
    spec = dict(data=dict(values=rows), height=height, mark=mark, encoding=enc)
    if enc.get('color', {}).get('type') == 'nominal':
        # A legend click isolates a series without filtering any rows or recomputing stacked totals.
        spec['params'] = [dict(name='focusSeries', select=dict(type='point', encodings=['color']), bind='legend')]
        enc['opacity'] = dict(condition=dict(param='focusSeries', value=1), value=.18)
        enc['color'].setdefault('legend', dict(title=None, labelLimit=95))
    return dict(type='plot', spec=spec)


def recipe(kind, rows, x=None, y=None, series=None):
    if not isinstance(rows, list) or not rows or not all(isinstance(r, dict) and r for r in rows):
        raise ValueError(f'{kind} needs rows of records like [{{"Plan":"Basic","Cost":12}}]')
    cols = list(dict.fromkeys(k for r in rows for k in r))
    if any(not isinstance(k, str) or not k.strip() or len(k) > 200 for k in cols):
        raise ValueError('Use short, non-empty column names.')
    table = dict(type='table', rows=rows)
    if any(c is not None and c not in cols for c in (x, y, series)):
        raise ValueError('Pick x, y and series from ' + ', '.join(cols))
    if any(not isinstance(v, str) and not _number(v) for r in rows for v in r.values()) or any(len(r) != len(cols) for r in rows):
        if kind == 'auto': return table
        raise ValueError('Use complete records with text or finite numbers. Use a table to keep missing values.')
    nums = [c for c in cols if all(_number(r[c]) for r in rows)]
    if kind == 'auto':
        if set(cols) == {'source', 'target', 'value'} and all(_number(r['value']) and r['value'] > 0 for r in rows):
            return dict(type='flow', rows=rows)
        if len(rows) == 1 and len(nums) == len(cols) <= 4:
            return dict(type='stats', items=[dict(label=c, value=rows[0][c]) for c in cols])
        if len(rows) < 2 or len(cols) != 2 or len(nums) != 1 or series: return table
        y = y or nums[0]
        x = x or next(c for c in cols if c != y)
        if y not in nums or x == y or len({r[x] for r in rows}) != len(rows): return table
        if all(_date(r[x]) for r in rows): kind = 'trend'
        elif x.lower() in ('day', 'month', 'week', 'quarter', 'year', 'date', 'time'):
            # A named period needs its given order. Never sort it by the measurement.
            kind = 'trend'
        elif len(rows) <= 10 and all(isinstance(r[x], str) for r in rows): kind = 'compare'
        else: return table
    if kind in ('grouped', 'stacked', 'heatmap', 'timeline', 'range') and not series:
        raise ValueError(f'{kind} needs series, the third column. ' + RECIPES[kind])
    if kind in ('timeline', 'range', 'scatter') and not (x and y):
        raise ValueError(f'Name x and y for {kind}. ' + RECIPES[kind])
    candidates = [c for c in nums if c not in (x, series)]
    if not y and len(candidates) == 1: y = candidates[0]
    if not y or (kind != 'timeline' and y not in nums):
        raise ValueError(f'Name the measure y for {kind}. Numeric columns: ' + ', '.join(nums))
    labels = [c for c in cols if c not in (y, series)]
    if not x and len(labels) == 1 and kind != 'histogram': x = labels[0]
    if not x and kind != 'histogram': raise ValueError(f'Name the x column for {kind}. ' + RECIPES[kind])
    if series and kind in ('compare', 'share', 'histogram', 'boxplot'):
        raise ValueError(f'{kind} does not split series. Use grouped, stacked or trend.')
    keys = [c for c in (x, y, series) if c]
    if len(keys) != len(set(keys)): raise ValueError('Use different columns for x, y and series.')
    return _plot(kind, rows, x, y, series)
