"""A VIEW THE AGENT SHOWS IN ITS CHAT (agenttools `show`): a small JSON tree - {title?, root, elements: {id: {type, props, children?}}} -
drawn as real UI (website/src/ViewSpec.jsx) where a table, a chart or a checklist says more than words. After Vercel's json-render, built
small here because its packages need React 19. The catalog (viewspec.json) is the only list of types and props; the page reads the same file.

`check` is the server's word on a spec: a type, prop or size outside the catalog is a ValueError the model reads and fixes, and the spec that
passes comes back normalised. A button only names a row button (buttons.json) to light, or an app page to open - nothing here sends."""
import json, re
from pathlib import Path

from . import buttons, visuals

CAT = json.loads(Path(__file__).with_name('viewspec.json').read_text(encoding='utf-8'))
CAPS, EVERY = CAT['caps'], CAT['every']
TYPES = {t: {**spec, **EVERY} for t, spec in CAT['types'].items()}     # every type also takes a title and a description
MARK = 'TASKUARY-VIEW '                  # the tool's answer carries the spec after this, so the chat draws it from the trace (chatStream.viewOf)
ROW_VERBS = sorted(v for v, b in buttons.VERBS.items() if b.get('row'))      # lit where it stands on the task page: a verb with no row has no button
ROW_OF = {r: v for v in ROW_VERBS for r in buttons.VERBS[v]['row'] if r not in ROW_VERBS}    # its row id (done) names it too
LINK, ID = re.compile(r'#[\w=&%.:/-]+'), re.compile(r'[\w-]{1,64}')


def _text(v, n, at):
    if isinstance(v, bool) or not isinstance(v, (str, int, float)): raise ValueError(f'{at} must be text')
    s = str(v).strip()
    if len(s) > n: raise ValueError(f'{at} is {len(s)} characters - keep it to {n}')
    return s


def _list(v, at, n=None):
    n = n or CAPS['items']
    if not isinstance(v, list) or not v: raise ValueError(f'{at} must be a non-empty list')
    if len(v) > n: raise ValueError(f'{at} has {len(v)} entries - show at most {n}; a longer one belongs in a file')
    return v


def _cell(v, at, names=None, n=None):
    if v is None or isinstance(v, (bool, int, float)): return v
    if isinstance(v, dict): return _expr(v, at, names)
    return _text(v, n or CAPS['short'], at)


# ── A VALUE WORKED OUT ON THE PAGE (the owner, 2026-11-24: a "seats" slider recomputes a cost tile live, after json-render's data binding):
# {"$state": "/seats"} reads a value of the view's `state`, {"$expr": "seats * price"} works one out - numbers, 'words', true/false, the
# state's names (and in a table's cell its row's columns, lower case with _ for a space), + - * / %, comparisons, && || !, c ? a : b, and
# min max round abs floor ceil. count(test) and sum(value) read the view's own rows, a table's columns by name, as a filter leaves them. Parsed here only to say what is wrong; the page evaluates the same grammar (viewSpec.js evalExpr), never eval
FNS, AGG = ('min', 'max', 'round', 'abs', 'floor', 'ceil'), ('count', 'sum')
_TOK = re.compile(r"\s*(?:(\d+(?:\.\d+)?|\.\d+)|('[^']*'|\"[^\"]*\")|([A-Za-z_]\w*)|(==|!=|<=|>=|&&|\|\||[-+*/%<>!?:(),]))")
def names_in(src: str, over: list = None) -> set:
    "The names an expression reads, or a ValueError saying where it stops making sense. Those a count() or sum() reads row by row go to `over`, a set each."
    toks, i, s = [], 0, str(src)
    while i < len(s.rstrip()):
        m = _TOK.match(s, i)
        if not m or m.end() == i: raise ValueError(f'cannot read {s[i:].strip()[:20]!r}')
        toks.append(next(g for g in m.groups() if g is not None) if any(m.groups()) else ''); i = m.end()
    toks, used, at = [t for t in toks if t], set(), [0]
    peek = lambda: toks[at[0]] if at[0] < len(toks) else ''
    def eat(t=None):
        x = peek()
        if t and x != t: raise ValueError(f"expected {t!r} {'at the end' if not x else f'before {x!r}'}")
        if not x: raise ValueError('it ends too soon')
        at[0] += 1; return x
    def atom():
        x = eat()
        if x == '(': tern(); eat(')'); return
        if x in ('-', '!'): return atom()
        if x[0].isdigit() or x[0] == '.' or x[0] in '\'"' or x in ('true', 'false'): return
        if not (x[0].isalpha() or x[0] == '_'): raise ValueError(f'{x!r} cannot start a value')
        if peek() == '(':
            if x in AGG:
                mine = set(used); used.clear(); eat('(')
                if peek() != ')': tern()
                eat(')')
                if over is not None: over.append(set(used))
                used.clear(); used.update(mine); return
            if x not in FNS: raise ValueError(f'{x}() is not one of {", ".join(FNS + AGG)}')
            eat('(')
            if peek() != ')':
                tern()
                while peek() == ',': eat(','); tern()
            eat(')'); return
        used.add(x)
    def binary():
        atom()
        while peek() in ('+', '-', '*', '/', '%', '==', '!=', '<', '<=', '>', '>=', '&&', '||'): eat(); atom()
    def tern():
        binary()
        if peek() == '?': eat('?'); tern(); eat(':'); tern()
    if not toks: raise ValueError('it is empty')
    tern()
    if peek(): raise ValueError(f'{peek()!r} was not expected')
    return used


def _expr(v, at, names=None):
    "{$expr} or {$state} -> {'$expr': src}, its names among `names` (the state's, and a row's columns) - else a ValueError the model fixes."
    if set(v) == {'$state'} and isinstance(v['$state'], str): v = {'$expr': v['$state'].strip().lstrip('/')}
    if set(v) != {'$expr'} or not isinstance(v['$expr'], str): raise ValueError(f'{at} must be a value, or {{"$expr": "..."}} / {{"$state": "/name"}}')
    src = _text(v['$expr'], CAPS['short'], at)
    try: used = names_in(src)
    except ValueError as e: raise ValueError(f'{at}: {src!r} - {e}') from None
    if names is not None and (bad := sorted(used - set(names))): raise ValueError(f'{at}: {src!r} reads {", ".join(bad)}, which the view has no value for - its state has {", ".join(sorted(names)) or "nothing"}')
    return {'$expr': src}
def _exprs(o) -> list:
    "Every expression in a checked element's values (a plot's spec has a language of its own)."
    if isinstance(o, list): return [s for x in o for s in _exprs(x)]
    if not isinstance(o, dict): return []
    return [o['$expr']] if '$expr' in o else [s for k, x in o.items() if k != 'spec' for s in _exprs(x)]
def col_name(label) -> str: return re.sub(r'\W+', '_', str(label).strip().lower()).strip('_')
TMPL = re.compile(r'\{([^{}]+)\}')
def _tmpl(v, at, names):
    "Words with {expr} in them (an answer: \"Order {seats} seats\"): each worked out when he presses."
    s = _text(v, CAPS['short'], at)
    for m in TMPL.finditer(s): _expr({'$expr': m.group(1)}, at, names)
    return s


def _num(v, at):
    if isinstance(v, bool) or not isinstance(v, (int, float)): raise ValueError(f'{at} must be a number')
    return v


# ── THE NAMES A MODEL NATURALLY GIVES (the owner's live app, 2026-11-29: a meeting brief refused at its first call): a section's `heading`,
# a paragraph's `content`, a fact's {label, value} in a list, a tile's `key` - each read as the catalog's own field where the type has no
# field of that name, so the view he asked for is drawn on the first call
HEADS, BODIES = ('title', 'label', 'name', 'heading', 'header'), ('text', 'description', 'detail', 'value', 'content', 'body')
ALIAS = {'heading': 'title', 'header': 'title', 'name': 'title', 'label': 'title', 'subtitle': 'description', 'content': 'text',
         'body': 'text', 'markdown': 'text', 'value': 'text', 'bullets': 'items', 'entries': 'items', 'facts': 'items', 'links': 'rows'}
def _alias(t, d: dict) -> dict:
    "`d`'s fields with each one type `t` lacks named as the field it stands for, where `t` has that one and it is not given already."
    out, spec = {}, TYPES[t]
    for k, v in d.items():
        to = ALIAS.get(k)
        out[to if k not in spec and to in spec and to not in d and to not in out else k] = v
    return out
def _renamed(o, to, froms):
    "An entry's `to` field from the first of `froms` it carries, where it has no `to`."
    if not isinstance(o, dict) or o.get(to) not in (None, ''): return o
    k = next((k for k in froms if o.get(k) not in (None, '')), None)
    return {**{x: v for x, v in o.items() if x != k}, to: o[k]} if k else o
def _words(x, at, head_only=False):
    "A list's entry: words, or {title, text} / {label, value} read as one line ('When: Mon 11:00') - an option, its name alone."
    if not isinstance(x, dict): return _text(x, CAPS['short'], at)
    if (bad := set(x) - {*HEADS, *BODIES}):
        raise ValueError(f'{at} has {", ".join(sorted(bad))} - an entry here is words, or {{title, text}}'
                         + ('; a list of {text, done} is a checklist' if 'done' in bad else ''))
    h, b = (next((str(x[k]).strip() for k in ks if x.get(k) not in (None, '')), '') for ks in (HEADS, BODIES))
    if not (h or b): raise ValueError(f'{at} is empty - give it words')
    return _text((h or b) if head_only else f'{h}: {b}' if h and b else h or b, CAPS['short'], at)


def _obj(v, at, need, may=()):
    if isinstance(v, str) and need == ('text',): return {'text': v}
    if not isinstance(v, dict): raise ValueError(f'{at} must be an object with {", ".join(need)}')
    if (bad := set(v) - set(need) - set(may)): raise ValueError(f'{at} has {", ".join(sorted(bad))} - it takes {", ".join((*need, *may))}')
    if (miss := [k for k in need if v.get(k) in (None, '')]): raise ValueError(f'{at} needs {", ".join(miss)}')
    return v


def _rows(v, at, cols, names=()):
    out, row = [], [*names, *map(col_name, cols)]        # ...a cell's expression reads the state and its own row's columns
    for i, r in enumerate(_list(v, at)):
        if isinstance(r, dict):
            if (bad := set(r) - set(cols)): raise ValueError(f'{at}[{i}] has {", ".join(sorted(bad))}, which are not among the columns')
            r = [r.get(c) for c in cols]
        if not isinstance(r, list) or len(r) > len(cols): raise ValueError(f'{at}[{i}] must be a list of at most {len(cols)} cells (one per column)')
        # ...a cell's words wrap in their column (viewSpec.css), so a sentence in one is drawn whole, as a paragraph's is: the view's size is the limit
        out.append([_cell(c, f'{at}[{i}][{j}]', row, CAPS['long']) for j, c in enumerate(r)] + [None] * (len(cols) - len(r)))
    return out


# ── THE ONE ROW SHAPE (the owner, 2026-11-24: "showing is one step"): a list of flat records, [{column: value}] - what a report's run, a
# database read and past_figures answer with, and what a table's `rows` and a chart's `rows` take as they are
def records(text) -> list | None:
    "A tool's answer as records - JSON lines of flat objects (reports.rows_out), or a JSON list of them - else None."
    s = str(text or '').strip()
    try: rs = json.loads(s) if s.startswith('[') else [json.loads(l) for l in s.splitlines() if l.strip()]
    except ValueError: return None
    ok = rs and all(isinstance(r, dict) and r and all(not isinstance(x, (dict, list)) for x in r.values()) for r in rs)
    return rs if ok else None
def columns_of(rs) -> list: return list(dict.fromkeys(k for r in rs for k in r))[:CAPS['columns']]


def _points(rows, x, y, at):
    "A chart's rows as its points: `y` the number column (else the first that is a number in every row), `x` its label (else the first that is not)."
    rs = _list(rows, f'{at}.rows')
    if not all(isinstance(r, dict) for r in rs): raise ValueError(f'{at}.rows must be records - [{{column: value}}]')
    cols, num = columns_of(rs), lambda c: all(isinstance(r.get(c), (int, float)) and not isinstance(r.get(c), bool) for r in rs)
    y = y or next((c for c in cols if num(c)), None)
    if y not in cols or not num(y): raise ValueError(f'{at}.y must name a column that is a number in every row - one of {", ".join(c for c in cols if num(c)) or "none"}')
    x = x or next((c for c in cols if c != y and not num(c)), None)
    if x is not None and x not in cols: raise ValueError(f'{at}.x must name one of the columns: {", ".join(cols)}')
    return [{'label': _text(r.get(x) if x else f'#{i + 1}', CAPS['short'], f'{at}.rows[{i}].{x}'), 'value': r[y]} for i, r in enumerate(rs)]


def _tile(o, at, names=None):
    o = _obj(_renamed(o, 'label', ('key', 'name', 'title')), at, ('label', 'value'), ('note', 'trend', 'format'))
    out = {'label': _text(o['label'], CAPS['short'], f'{at}.label'), 'value': _cell(o['value'], f'{at}.value', names)}
    if o.get('note'): out['note'] = _text(o['note'], CAPS['short'], f'{at}.note')
    if o.get('format') is not None: out['format'] = _prop(FORMAT, o['format'], f'{at}.format', {})
    if o.get('trend') is not None:      # its direction colours it; the words say by how much and against what ("+$340 vs Collect")
        t = _obj(o['trend'], f'{at}.trend', ('dir',), ('text',))
        out['trend'] = {'dir': _prop(DIR, t['dir'], f'{at}.trend.dir', {}), **({'text': _text(t['text'], CAPS['short'], f'{at}.trend.text')} if t.get('text') else {})}
    return out


# a table's column is its name, or {label, format} when its numbers are money, plain counts or percents - and {key, label} names the record field
# it reads (walk 28, B4: the natural {key, label} was refused "has key", and the agent wrote a markdown table instead)
FORMAT, DIR = CAT['types']['chart']['format'], 'up|down|neutral'
def _col(c, at):
    if not isinstance(c, dict): return _text(c, CAPS['short'], at)
    o = _obj(c, at, (), ('label', 'key', 'format'))
    if not (name := o.get('label') or o.get('key')): raise ValueError(f'{at} needs label (or key)')
    return {'label': _text(name, CAPS['short'], f'{at}.label'), **({'format': _prop(FORMAT, o['format'], f'{at}.format', {})} if o.get('format') else {})}
def labels(cols): return [(c.get('label') or c.get('key')) if isinstance(c, dict) else c for c in cols or []]
def _keyed(cols, rows):
    "Record rows read by the columns' `key`s, as rows keyed by their labels - every other row and field as it came."
    ks = {c['key']: c.get('label') or c['key'] for c in cols if isinstance(c, dict) and isinstance(c.get('key'), str)}
    if not ks or not isinstance(rows, list): return rows
    return [{ks.get(k, k): v for k, v in r.items()} if isinstance(r, dict) else r for r in rows]


def _prop(kind, v, at, props, names=()):
    if '|' in kind:
        ws = kind.split('|')
        if all(w.isdigit() for w in ws):        # a count, as a grid's columns: a number, or its digits
            if isinstance(v, bool) or str(v) not in ws: raise ValueError(f'{at} must be one of {kind.replace("|", ", ")}')
            return int(v)
        if v not in ws: raise ValueError(f'{at} must be one of {kind.replace("|", ", ")}')
        return v
    if kind == 'str': return _text(v, CAPS['short'], at)
    if kind == 'md': return _text(v, CAPS['long'], at)
    # ...a table's columns and a row of tiles are as wide as a screen holds, never a list's length
    wide = CAPS['columns'] if at.endswith('.columns') or kind == 'tiles' else None
    if kind == 'strs': return [_words(x, f'{at}[{i}]', at.endswith('.options')) for i, x in enumerate(_list(v, at, wide))]
    if kind == 'cols': return [_col(x, f'{at}[{i}]') for i, x in enumerate(_list(v, at, CAPS['columns']))]
    if kind == 'rows': return _rows(v, at, labels(props.get('columns')), names)
    if kind == 'records': return v          # ...a chart's: made its points in _element
    if kind == 'num': return _num(v, at)
    if kind == 'bind':      # a control's value: the state name it moves - "seats", "/seats" or json-render's {"$bindState": "/seats"}
        n = v.get('$bindState') if isinstance(v, dict) and set(v) == {'$bindState'} else v
        if not isinstance(n, str) or not re.fullmatch(r'[A-Za-z_]\w{0,31}', n := n.strip().lstrip('/')): raise ValueError(f'{at} must name a value of the state: "seats" or {{"$bindState": "/seats"}}')
        return n
    if kind == 'tiles': return [_tile(x, f'{at}[{i}]', names) for i, x in enumerate(_list(v, at, wide))]
    if kind == 'checks':
        os = [_obj(_renamed(x, 'text', ('label', 'title', 'name')), f'{at}[{i}]', ('text',), ('done',)) for i, x in enumerate(_list(v, at))]
        return [{'text': _text(o['text'], CAPS['long'], f'{at}[{i}].text'), 'done': o.get('done') is True} for i, o in enumerate(os)]
    if kind == 'points':
        os = [_obj(x, f'{at}[{i}]', ('label', 'value'), ('highlight', 'of')) for i, x in enumerate(_list(v, at))]
        val = lambda x, a: _expr(x, a, names) if isinstance(x, dict) else _num(x, a)
        return [{'label': _text(o['label'], CAPS['short'], f'{at}[{i}].label'), 'value': val(o['value'], f'{at}[{i}].value'),
                 **({'highlight': True} if o.get('highlight') is True else {}),
                 **({'of': {str(c): _cell(x, f'{at}[{i}].of') for c, x in o['of'].items()}} if isinstance(o.get('of'), dict) else {})} for i, o in enumerate(os)]
    if kind == 'avail': return _avail(v, at)
    if kind == 'vl': return _vl(v, at)
    if kind == 'links': return _links(v, at)
    if kind == 'verb':
        v = ROW_OF.get(v, v) if isinstance(v, str) else v
        if v not in ROW_VERBS: raise ValueError(f'{at}: {v!r} is no button on the task page - one of {", ".join(ROW_VERBS)}')
        return v
    if kind == 'link':
        if not isinstance(v, str) or not LINK.fullmatch(v) or v == '#setup': raise ValueError(f'{at} must be an app page link like #settings or #report=new')
        return v
    raise ValueError(f'{at}: the catalog names an unknown kind {kind!r}')       # viewspec.json itself is wrong


# ── WHO CAN MAKE WHICH TIMES (the owner, 2026-11-26: a thread finding a meeting time): the agent gives only who and their ranges - {name,
# ranges: [{day, from, to}]}, a day an ISO date or a short label, times HH:MM on a 24-hour clock; no `ranges` is no reply yet, an empty list
# none of the times. How many fit each slot and the best one are the page's arithmetic (availability.js `overlap`), never the model's
_TIME, DAY_N = re.compile(r'([01]?\d|2[0-3]):([0-5]\d)'), 20
def _mins(v, at):
    if not isinstance(v, str) or not (m := _TIME.fullmatch(v.strip())): raise ValueError(f'{at} must be a time on a 24-hour clock, like 09:30 or 14:00')
    return int(m[1]) * 60 + int(m[2])
def _avail(v, at):
    out, days = [], set()
    for i, o in enumerate(_list(v, at, CAPS['people'])):
        o = _obj(o, f'{at}[{i}]', ('name',), ('ranges',)); p = {'name': _text(o['name'], CAPS['short'], f'{at}[{i}].name')}
        if p['name'] in [x['name'] for x in out]: raise ValueError(f'{at}[{i}].name {p["name"]!r} is listed twice - one entry a person, all their ranges in it')
        if (rs := o.get('ranges')) is not None:
            if not isinstance(rs, list): raise ValueError(f'{at}[{i}].ranges must be a list of {{day, from, to}} - leave it out for someone who has not replied')
            if len(rs) > CAPS['ranges']: raise ValueError(f'{at}[{i}].ranges has {len(rs)} entries - at most {CAPS["ranges"]}')
            p['ranges'] = []
            for j, r in enumerate(rs):
                a = f'{at}[{i}].ranges[{j}]'; r = _obj(r, a, ('day', 'from', 'to'))
                if _mins(r['from'], f'{a}.from') >= _mins(r['to'], f'{a}.to'): raise ValueError(f'{a}.from must be before its to')
                p['ranges'].append({'day': _text(r['day'], DAY_N, f'{a}.day'), 'from': r['from'].strip(), 'to': r['to'].strip()}); days.add(p['ranges'][-1]['day'])
        out.append(p)
    if len(days) > CAPS['days']: raise ValueError(f'{at} spans {len(days)} days - at most {CAPS["days"]}')
    return out


# ── ANY PICTURE OF NUMBERS (the owner, 2026-12-04: "all sorts of JSON visuals", not one type per picture): a `plot` is a Vega-Lite spec - one
# grammar for layered and combined marks, several axes, time, colour by field, tooltips and facets - drawn on the page (PlotView.jsx, loaded
# only when a view holds one). Checked here as far as is safe: its size, its depth, its data inline (nothing it draws fetches anything), no
# link a mark opens, its marks, channels and field types the grammar's own - each refusal the fix. Its expressions are Vega's own language,
# run by Vega's interpreter on the page (never eval); its `usermeta` and `$schema` are dropped
PLOT = CAT['plot']
DATA_KEYS, BODY = ('values', 'name', 'format', 'sequence'), ('mark', 'layer', 'hconcat', 'vconcat', 'concat', 'facet', 'repeat', 'spec')
VL_EXAMPLE = {'data': {'values': [{'month': '2026-01', 'paid': 1200, 'balance': 300}]}, 'layer': [
    {'mark': 'bar', 'encoding': {'x': {'field': 'month', 'type': 'temporal'}, 'y': {'field': 'paid', 'type': 'quantitative'}}},
    {'mark': {'type': 'line', 'interpolate': 'step-after'}, 'encoding': {'x': {'field': 'month', 'type': 'temporal'}, 'y': {'field': 'balance', 'type': 'quantitative'}}}],
    'resolve': {'scale': {'y': 'independent'}}}
def _vl(v, at):
    "A plot's spec as it will be drawn, or a ValueError saying what to change."
    if not isinstance(v, dict) or not any(k in v for k in BODY):
        raise ValueError(f'{at} must be a Vega-Lite spec - {{data: {{values: [...]}}, mark, encoding}}, or layer / hconcat / vconcat / facet / repeat')
    if (n := len(json.dumps(v, ensure_ascii=False))) > CAPS['plot']: raise ValueError(f'{at} is {n:,} characters - keep it to {CAPS["plot"]:,}: fewer rows (aggregate them), or the whole of it in a file')
    rows, has = [0], [False]
    def data(o, a):
        if not isinstance(o, dict): raise ValueError(f'{a} must be {{values: [...]}}')
        if 'url' in o: raise ValueError(f'{a}.url: a plot fetches nothing - put the rows in {a}.values')
        if (bad := set(o) - set(DATA_KEYS)): raise ValueError(f'{a} has {", ".join(sorted(bad))} - data is values (inline rows), name, format or sequence')
        if 'values' in o: rows[0] += vals(o['values'], f'{a}.values')
        has[0] = True; return o
    def vals(x, a):
        if isinstance(x, str): return x.count('\n')          # ...rows written as csv text, parsed by data.format
        if not isinstance(x, list): raise ValueError(f'{a} must be a list of rows')
        return len(x)
    def mark(m, a):
        t = m.get('type') if isinstance(m, dict) else m
        if t not in PLOT['marks']: raise ValueError(f'{a}: {t!r} is not a mark - one of {", ".join(PLOT["marks"])}')
    def enc(e, a):
        if not isinstance(e, dict): raise ValueError(f'{a} must be an object of channel -> {{field, type}}')
        for ch, d in e.items():
            if ch not in PLOT['channels'] and ch not in PLOT['refused']: raise ValueError(f'{a}.{ch} is not a channel - one of {", ".join(PLOT["channels"])}')
            for i, x in enumerate(d if isinstance(d, list) else [d]):
                if isinstance(x, dict) and x.get('type') is not None and x['type'] not in PLOT['types']:
                    raise ValueError(f'{a}.{ch}{f"[{i}]" if isinstance(d, list) else ""}.type must be one of {", ".join(PLOT["types"])}')
    def walk(o, a, depth):
        if depth > CAPS['depth']: raise ValueError(f'{a} is nested more than {CAPS["depth"]} deep')
        if isinstance(o, list): return [walk(x, f'{a}[{i}]', depth + 1) for i, x in enumerate(o)]
        if isinstance(o, str) and len(o) > CAPS['long']: raise ValueError(f'{a} is {len(o)} characters - keep it to {CAPS["long"]}')
        if not isinstance(o, dict): return o
        out = {}
        for k, x in o.items():
            if k in PLOT['stripped']: continue
            if k in PLOT['refused']: raise ValueError(f'{a}.{k}: a plot loads nothing and opens no link - leave {k} out' + (' and put the rows in data.values' if k == 'url' else ''))
            if k == 'data' and x is not None: out[k] = data(x, f'{a}.data'); continue
            if k == 'datasets':
                if not isinstance(x, dict): raise ValueError(f'{a}.datasets must be name -> rows')
                for n_, r in x.items(): rows[0] += vals(r, f'{a}.datasets.{n_}')
                has[0] = True; out[k] = x; continue
            if k == 'mark': mark(x, f'{a}.mark')
            if k == 'encoding': enc(x, f'{a}.encoding')
            out[k] = walk(x, f'{a}.{k}', depth + 1)
        return out
    out = walk(v, at, 0)
    if (dead := _dead_params(out)): raise ValueError(f'{at}.params: nothing in the plot reads {", ".join(dead)}, so its control changes nothing - '
                                                     f'filter by it (transform: [{{"filter": "{dead[0]} == \'All\' || datum.column == {dead[0]}"}}]) or leave it out')
    if not has[0]: raise ValueError(f'{at} has no data - its rows go inline: data: {{values: [{{...}}, ...]}}')
    if rows[0] > CAPS['values']: raise ValueError(f'{at} has {rows[0]:,} rows - at most {CAPS["values"]:,}: aggregate them (by week or month), or the whole of it in a file')
    return out


def _dead_params(spec) -> list:
    "The plot's own controls (a param with a `bind` of inputs) nothing in it reads - a name read is {param: name} or a word of an expression."
    words, ps = [], []
    def walk(o):
        if isinstance(o, str): words.append(o)
        elif isinstance(o, list): [walk(x) for x in o]
        elif isinstance(o, dict):
            if isinstance(o.get('bind'), dict) and o.get('name'): ps.append(str(o['name']))
            for k, x in o.items():
                if not k.startswith('data') and (isinstance(x, dict) or k not in ('field', 'as', 'groupby', 'title', 'name', 'type')): walk(x)
    walk(spec)
    return [p for p in ps if not any(re.search(rf"""(?<![\w.'"$]){re.escape(p)}(?!\w)""", w) for w in words)]


# ── WHERE IT WENT (a Sankey, which Vega-Lite has none of): its rows are links {source, target, value}, drawn by FlowView.jsx. Its nodes are the links'
# ends, in the order they first come; a flow never loops back to where it came from
def _links(v, at):
    out = []
    for i, o in enumerate(_list(v, at, CAPS['links'])):
        a = f'{at}[{i}]'
        o = _obj(_renamed(_renamed(o, 'source', ('from',)), 'target', ('to',)), a, ('source', 'target', 'value'))
        s, t = (_text(o[k], CAPS['short'], f'{a}.{k}') for k in ('source', 'target'))
        if s == t: raise ValueError(f'{a} goes from {s!r} to itself - a link joins two nodes')
        if _num(o['value'], f'{a}.value') <= 0: raise ValueError(f'{a}.value must be above 0 - leave out a link that carries nothing')
        out.append({'source': s, 'target': t, 'value': o['value']})
    nxt = {}
    for l in out: nxt.setdefault(l['source'], set()).add(l['target'])
    seen, path = set(), []
    def loop(n):
        if n in path: raise ValueError(f'{at} loops back: {" -> ".join(path[path.index(n):] + [n])} - a flow runs one way')
        if n in seen: return
        seen.add(n); path.append(n)
        for m in sorted(nxt.get(n, ())): loop(m)
        path.pop()
    for n in list(nxt): loop(n)
    return out
def nodes_of(links) -> list: return list(dict.fromkeys(n for l in links for n in (l['source'], l['target'])))


CONTROLS = ('slider', 'toggle', 'select', 'date')        # ...each moves one value of the view's state, on the page alone
def _on(v, at, names):
    """A button's `on.press`, after json-render's actions: answer {text} - his pick, to the agent once as his press (words with {expr} in
    them are worked out when he presses) - or setState {statePath, value} on the page. Nothing else: no action sends or pays."""
    p = _obj(_obj(v, at, ('press',))['press'], f'{at}.press', ('action',), ('params',))
    a, ps = p['action'], p.get('params') or {}
    if not isinstance(ps, dict): raise ValueError(f'{at}.press.params must be an object')
    if a == 'answer': return {'press': {'action': a, 'params': {'text': _tmpl(_obj(ps, f'{at}.press.params', ('text',))['text'], f'{at}.press.params.text', names)}}}
    if a == 'setState':
        ps = _obj(ps, f'{at}.press.params', ('statePath', 'value'))
        if (n := _prop('bind', ps['statePath'], f'{at}.press.params.statePath', {})) not in names: raise ValueError(f'{at}.press.params.statePath: the state has no {n!r}')
        return {'press': {'action': a, 'params': {'statePath': n, 'value': _cell(ps['value'], f'{at}.press.params.value', names)}}}
    raise ValueError(f'{at}.press.action must be answer (his pick, to you) or setState (a value on the page) - not {a!r}')


# ── AN ELEMENT WITH NO TYPE, OR ONE NOT IN THE CATALOG, IS WHAT ITS CONTENTS DRAW (the owner's live app, 2026-11-29: the card model's meeting
# brief sent its warning as {text, tone} with no type, was refused with a chart to copy, and drew four tiles in place of the brief): the
# first type, in the catalog's order, that takes every field it carries and passes. A control or a button is never read into: what it
# moves or does is said by its type. A word the model put as the type that one of its fields takes (a `bar` chart, a `warning` note) is that field
GUESS = [t for t in TYPES if t not in (*CONTROLS, 'button', 'availability')]
def fits(e) -> list:
    "The types an element's contents could be, in the catalog's order."
    p = (e.get('props') if isinstance(e.get('props'), dict) else {}) if isinstance(e, dict) else {}
    if not p: return []
    return [t for t in GUESS if (t != 'grid' or e.get('children')) and set(_alias(t, p)) <= set(TYPES[t])]
def _guess(eid, e, names):
    t, p, first = e.get('type'), e.get('props') or {}, None
    for c in fits(e) + [c for c in GUESS if isinstance(t, str) and c not in fits(e) and any(t in k.rstrip('!').split('|') for k in TYPES[c].values())]:
        q = _alias(c, p)
        if isinstance(t, str) and (k := next((k for k, kind in TYPES[c].items() if t in kind.rstrip('!').split('|') and k not in q), None)): q = {**q, k: t}
        if not set(q) <= set(TYPES[c]): continue
        try: return _element(eid, {**e, 'type': c, 'props': q}, names)
        except ValueError as x: first = first or (c, x)
    return first


def _element(eid, e, names=()):
    at = f'elements.{eid}'
    if not isinstance(e, dict): raise ValueError(f'{at} must be an object {{type, props, children?}}')
    if (t := e.get('type')) not in TYPES:
        if isinstance(g := _guess(eid, e, names), dict): return g
        said = f'{at} has no type' if t in (None, '') else f'{at}.type {t!r} is not one of {", ".join(TYPES)}'
        if g: raise ValueError(f'{said} - read as a {g[0]}, {g[1]}')
        raise ValueError(f'{said} - give it one of {", ".join(TYPES)}' if t in (None, '') else said)
    if (bad := set(e) - {'type', 'props', 'children', 'on'}): raise ValueError(f'{at} has {", ".join(sorted(bad))} - an element is type, props, children, on')
    props, spec = e.get('props') or {}, TYPES[t]
    if not isinstance(props, dict): raise ValueError(f'{at}.props must be an object')
    props = _alias(t, props)
    if t == 'table' and isinstance(props.get('rows'), list):
        # Some harnesses wrap individual rows as JSON strings. Only unpack complete records or arrays.
        def unpack(row):
            if isinstance(row, str) and row.lstrip().startswith(('[', '{')):
                try: return json.loads(row)
                except ValueError: pass
            return row
        props = {**props, 'rows': [unpack(r) for r in props['rows']]}
    if (bad := set(props) - set(spec)): raise ValueError(f'{at}.props has {", ".join(sorted(bad))} - a {t} takes {", ".join(spec)}')
    if t == 'select' and props.get('column') and not props.get('label'): props = {**props, 'label': props['column']}
    if (miss := [k for k, kind in spec.items() if kind.endswith('!') and props.get(k) in (None, '', [])]): raise ValueError(f'{at}.props needs {", ".join(miss)}')
    # ...records stand as they come: a table's columns are their keys, a chart's points their label and number columns
    if t == 'table' and isinstance(props.get('columns'), list): props = {**props, 'rows': _keyed(props['columns'], props.get('rows'))}
    if t == 'table' and not props.get('columns'):
        if not isinstance(props['rows'], list) or not all(isinstance(r, dict) for r in props['rows']): raise ValueError(f'{at}.props needs columns, or rows as records [{{column: value}}]')
        props = {**props, 'columns': columns_of(props['rows'])}
    if t == 'chart':
        if (props.get('points') is None) == (props.get('rows') is None): raise ValueError(f'{at}.props needs points, or rows (records) with y (and x)')
        if props.get('rows') is not None:
            x, y = (_text(props[k], CAPS['short'], f'{at}.props.{k}') if props.get(k) else None for k in ('x', 'y'))
            props = {**{k: v for k, v in props.items() if k not in ('rows', 'x', 'y')}, 'points': _points(props['rows'], x, y, f'{at}.props')}
    out = {}
    for k, kind in spec.items():          # in the catalog's order, so a table's rows are read against its columns
        if props.get(k) is not None: out[k] = _prop(kind.rstrip('!'), props[k], f'{at}.props.{k}', out, names)
    on = _on(e['on'], f'{at}.on', names) if e.get('on') is not None else None
    if on and t != 'button': raise ValueError(f'{at}.on: only a button takes an action - a choice answers by itself')
    if t == 'button' and sum(x is not None for x in (out.get('verb'), out.get('open'), on)) != 1:
        raise ValueError(f'{at} needs one of props.verb (a button to light), props.open (a page link) or on.press (answer / setState)')
    if t == 'select' and not out.get('column') and not (out.get('value') and out.get('options')):
        raise ValueError(f'{at}.props needs column (the rows it filters by), or value and options (a value of the state it moves)')
    if t == 'slider' and not out['min'] < out['max']: raise ValueError(f'{at}.props.min must be under max')
    if t == 'flow':
        if len(nodes_of(out['rows'])) > CAPS['items']: raise ValueError(f'{at} has more than {CAPS["items"]} nodes - group the small ones')
    if t == 'availability' and not 15 <= out.get('minutes', 30) <= 480: raise ValueError(f'{at}.props.minutes (how long the meeting is) must be 15 to 480')
    kids = e.get('children') or []
    if not isinstance(kids, list) or not all(isinstance(k, str) for k in kids): raise ValueError(f'{at}.children must be a list of element ids')
    if len(kids) > CAPS['children']: raise ValueError(f'{at} has {len(kids)} children - at most {CAPS["children"]}')
    return {'type': t, 'props': out, **({'on': on} if on else {}), **({'children': kids} if kids else {})}


def _state(spec, els) -> dict:
    "The view's values: its `state` as given, and each bound name it lacks at its control's start - a slider's min, off, the first option."
    st = spec.get('state') or {}
    if not isinstance(st, dict): raise ValueError('state must be an object of name -> its first value')
    if len(st) > CAPS['state']: raise ValueError(f'state has {len(st)} values - at most {CAPS["state"]}')
    out = {}
    for k, v in st.items():
        if not re.fullmatch(r'[A-Za-z_]\w{0,31}', str(k)) or k in FNS or k in ('true', 'false'): raise ValueError(f'state.{k}: a name is a word (letters, digits, _)')
        if isinstance(v, (dict, list)): raise ValueError(f'state.{k} must be a number, words, true or false')
        out[k] = _cell(v, f'state.{k}')
    for e in els.values():
        p = e.get('props') if isinstance(e, dict) else None
        if not isinstance(p, dict) or e.get('type') not in CONTROLS or p.get('value') is None: continue
        try: n = _prop('bind', p['value'], '', {})
        except ValueError: continue          # ...said by its own element
        if n not in out: out[n] = {'slider': p.get('min', 0), 'toggle': False, 'select': ALL if p.get('column') else (p.get('options') or [''])[0], 'date': ''}[e['type']]
    return out


# ── A FILTER IS A SELECT THAT NAMES A COLUMN (the live app, 2026-12-22: a select over a table, its options typed out and spelled unlike the
# cells, moved a value no table can read - it was drawn, and picking did nothing). Its options are the column's own values and it moves every set of
# rows with that column, on the page (viewSpec.filtered); a control nothing in the view reads is refused with the way to say what it moves
ALL = 'All'
def _colkey(c) -> str: return col_name(c) or str(c).strip()
def _sets(e) -> list:
    "The sets of rows an element draws, each {column: its values} - a chart's only as records gave them."
    p, by = e['props'], lambda rs: {c: [r.get(c) for r in rs] for c in dict.fromkeys(c for r in rs for c in r)}
    if e['type'] == 'table': return [{c: vs for i, c in enumerate(labels(p['columns'])) if (vs := [r[i] for r in p['rows'] if not isinstance(r[i], dict)])}]
    if e['type'] == 'chart': return [by([x.get('of', {}) for x in p['points']])]
    if e['type'] == 'flow': return [by(p['rows'])]
    out = []
    def walk(o):
        if isinstance(o, list): [walk(x) for x in o]
        elif isinstance(o, dict):
            for k, x in o.items():
                for rs in ([x.get('values')] if k == 'data' and isinstance(x, dict) else x.values() if k == 'datasets' else ()):
                    if isinstance(rs, list): out.append(by([r for r in rs if isinstance(r, dict)]))
                if k not in ('data', 'datasets'): walk(x)
    if e['type'] == 'plot': walk(p['spec'])
    return out
def _bound(out, els, state):
    "Each control of the checked elements bound to what it moves, or a ValueError saying what it could move."
    ctl = {i: e['props'] for i, e in out.items() if e['type'] in CONTROLS}
    picks = {_colkey(p.get('column') or p['value']) for i, p in ctl.items() if out[i]['type'] == 'select'}
    for i, e in out.items():          # ...a chart's points keep, of the record each came from, the columns a filter picks by
        if e['type'] != 'chart': continue
        for x, r in zip(e['props']['points'], (els[i].get('props') or {}).get('rows') or []):
            if (of := {k: v for k, v in r.items() if _colkey(k) in picks}): x['of'] = of
    sets = [s for e in out.values() for s in _sets(e)]
    counted = [{_colkey(c) for c in s} for e in out.values() if e['type'] != 'chart' for s in _sets(e)]
    cols, full, read = {}, set(), set()
    for s in sets:
        for c, vs in s.items():
            cols.setdefault(_colkey(c), c)
            if any(str(v if v is not None else '').strip() for v in vs): full.add(_colkey(c))
    keyed = {c['key']: c.get('label') or c['key'] for e in els.values() if isinstance(e, dict) for c in (e.get('props') or {}).get('columns') or [] if isinstance(c, dict) and c.get('key')}
    have = f'the view\'s rows have {", ".join(cols.values())}' if cols else 'the view has no rows'
    for i, e in out.items():
        press = (e.get('on') or {}).get('press') or {}
        for src in _exprs([e['props'], press]) + TMPL.findall(str((press.get('params') or {}).get('text') or '')):
            read |= names_in(src, over := [])
            for ns in over:
                if not any(ns <= s | state for s in counted): raise ValueError(f'elements.{i}: {src!r} reads rows by {", ".join(sorted(ns)) or "count()"} - {have}')
                read |= ns - set(cols)
    for i, p in ctl.items():
        c, t = p.get('column'), out[i]['type']
        if not c and p['value'] in read: continue
        k = _colkey(keyed.get(c, c) or p['value'])
        if t == 'select' and k in full: out[i]['props'] = {**{n: v for n, v in p.items() if n != 'options'}, 'column': cols[k]}; continue
        if c: raise ValueError(f'elements.{i}.props.column: no rows to filter by {c!r} - {have}')
        raise ValueError(f'elements.{i}: nothing in the view reads {p["value"]!r}, so moving it changes nothing - '
                         + (f'give it `column`, the column it filters rows by ({have}), or ' if t == 'select' else '') + f'read it in a value: {{"$expr": "{p["value"]}"}}'
                         + ('; for his pick to come back to you, type choice' if t == 'select' else ''))


# THE TOOL'S SCHEMA IS THE CATALOG (the HIPAA walk, 2026-11-21: five calls to draw one chart - root missing, `bar` as a type, `data` for props,
# `x`/`y` for points - each refusal naming one rule): the element shape, the type names and every prop by name, from viewspec.json, so a
# model fills it right the first time. One flat element (no anyOf: some providers refuse it); `check` still says what a type takes
_KIND = {'vl': {'type': 'object'}, 'str': {'type': 'string'}, 'md': {'type': 'string'}, 'verb': {'type': 'string'}, 'link': {'type': 'string'}, 'num': {'type': 'number'},
         'bind': {'type': 'string'}, 'strs': {'type': 'array', 'items': {'type': 'string'}}}
def _kind(k):
    k = k.rstrip('!')
    if '|' in k: ws = k.split('|'); return {'type': 'integer', 'enum': [int(w) for w in ws]} if all(w.isdigit() for w in ws) else {'type': 'string', 'enum': ws}
    return _KIND.get(k, {'type': 'array', 'items': {}})          # ...every other kind is a list, its items' shape said in words (_SAID)
# ...AND EVERY CONTENT IS DECLARED WHERE A MODEL FILLS IT (walk 29, C: Gemini sent a table's props as null, DeepSeek `elements: {}` fifteen
# times): a map of id -> element is `additionalProperties`, which the schema every provider takes leaves out (webtools.portable) - so no model
# was ever shown an element. The elements are a LIST, each its own id, type and contents side by side; `props` and the id map still read
# ...AND EVERY LIST'S ENTRIES ARE DECLARED (the owner's live app, 2026-11-29: a list's entries were `{}`, and Gemini's brief came apart at
# its first call): one entry shape where one serves - a list's, a checklist's and a tile row's are one {text, label, value, done}, a
# chart's points {label, value}, an element {type, id}; a table's columns are names or {label, format}, so theirs stay open
_O = lambda **ps: {'type': 'object', 'properties': {k: {'type': v} if isinstance(v, str) else v for k, v in ps.items()}}
_ITEMS = {'items': _O(text='string', label='string', value={}, done='boolean'), 'rows': {'type': 'object'}, 'points': _O(label='string', value='number'),
          'people': {'type': 'object'}}
_SAID = {'items': 'stats: label, value; checklist: text, done', 'rows': '{column: value}; flow: source, target, value', 'people': '{name, ranges?: [{day, from, to}]}',
         'spec': 'Vega-Lite, data inline'}
# ...the contents each element is drawn from, declared one by one; the settings beside them (a format, a tone, a slider's min) are named by
# type in the type's own description, which keeps the core's listing in its cap
CONTENTS = ('text', 'label', 'columns', 'rows', 'items', 'points', 'options', 'people', 'spec')
# ...AT THE CALL'S OWN TOP LEVEL (walk 30, C: DeepSeek's 29 calls came through as `elements: [{"type": "table"}]` - every row three levels down
# lost on its way - and the rest stuffed into `title`): a view of one element is the call itself, {type, title, columns, rows}; several ride
# `elements`, each of the same shape
def element_fields() -> dict:
    "One element's type and contents, as the show tool's own fields."
    props = {}
    for spec in TYPES.values():
        for p, k in spec.items(): props[p] = _kind(k) if p not in props or props[p] == _kind(k) else {'type': 'array', 'items': {}}
    # ...each type's settings beside its contents (a chart's kind, a note's tone): its contents are the fields declared below
    by = {}
    for t, spec in CAT['types'].items(): by.setdefault(', '.join(p for p in spec if p not in CONTENTS), []).append(t)
    takes = '; '.join(f"{', '.join(ts)}: {ps}" for ps, ts in by.items() if ps)
    # ...A VIEW'S OWN TYPE IS ONE THAT DRAWS (the design loop, 2026-12-06: `text` stood among them, a view of only words is refused (shown), and
    # Codex called show {type: text} on three tasks of five - a failed step on his screen each time): words go beside an element, in `elements`
    return {'type': {'type': 'string', 'enum': [t for t in TYPES if t not in WORDS] + list(visuals.RECIPES), 'description': f'{takes}. Examples: find_tools `show`'},
            **{k: {'type': 'string', 'description': hint} for k, hint in
               [('x', 'category or time column'), ('y', 'measure column'), ('series', 'group or interval end column')]},
            **{p: {**props[p], **({'items': _ITEMS[p]} if p in _ITEMS else {}), **({'description': _SAID[p]} if p in _SAID else {})} for p in CONTENTS}}
def elements_schema() -> dict:
    "The show tool's `elements`: several elements, each shaped as the call's own."
    return {'type': 'array', 'items': {**_O(type='string', id='string'), 'required': ['type']},
            'description': 'several, each {type, ...as above}; a grid: children ids'}
def _visual(spec):
    """Resolve shortcuts before the normal shape, size, expression and link checks."""
    kind = spec.get('type')
    if not isinstance(kind, str): return spec
    if kind not in visuals.RECIPES: return spec
    props = spec.get('props') or {}
    if not isinstance(props, dict): raise ValueError('props must be an object')
    args = {**spec, **props}
    chart = visuals.recipe(kind, args.get('rows'), args.get('x'), args.get('y'), args.get('series'))
    return {**{k: v for k, v in args.items() if k not in ('rows', 'x', 'y', 'series', 'props')}, **chart}


def _one(spec):
    "A view of one element given at the call's own top level, as the view of that one - ahead of any `elements` listed beside it."
    # ...and a brief's `sections` are its elements, each what its contents draw (a heading and its words, a heading and its points)
    if isinstance(spec, dict) and spec.get('elements') is None and isinstance(spec.get('sections'), list):
        spec = {**{k: v for k, v in spec.items() if k != 'sections'}, 'elements': spec['sections']}
    if not isinstance(spec, dict) or spec.get('type') not in TYPES: return spec
    t, more = spec['type'], spec.get('elements')
    if more is not None and not isinstance(more, list): return spec
    el = {k: v for k, v in _alias(t, spec).items() if k == 'type' or k in TYPES[t] and k not in ('title', 'id')}     # ...a flow's `links` its rows
    # ...AND CONTENTS ITS TYPE DOES NOT DRAW ARE AN ELEMENT OF THEIR OWN, UNDER IT (the design loop, 2026-12-06: Codex showed {type: checklist,
    # items, text: where the figures came from}; the words were dropped, the answer said "a checklist of 5 items", and it showed them again as
    # a view of only words - refused, a failed step on his screen, on three walks of three): read by what they hold, where that draws
    # ...but never what the element itself already says (a list shown with its one item again as `text` drew the post twice, and the agent
    # called show again to put that right - refused)
    says = ' '.join(json.dumps(el, ensure_ascii=False).split())
    rest = {k: v for k, v in spec.items() if k in CONTENTS and k not in el and v not in (None, '', [])
            and not (isinstance(v, str) and ' '.join(json.dumps(v, ensure_ascii=False)[1:-1].split()) in says)}
    beside = [rest] if rest and isinstance(_guess('_', {'props': rest}, ()), dict) else []
    return {**{k: v for k, v in spec.items() if k not in el and k not in rest and k != 'elements'}, 'elements': [el, *beside, *(more or [])]}
def _listed(els) -> dict:
    "`elements` as the id map the checks read: a list's items by their own id (else their place), each one's contents as its props."
    # ...an id map is read as it always was, also as the list of one a call's arguments make of it (agenttools.fit)
    if isinstance(els, list) and len(els) == 1 and isinstance(els[0], dict) and 'type' not in els[0] and els[0] and all(isinstance(e, dict) for e in els[0].values()):
        els = els[0]
    if isinstance(els, list):
        out = {}
        for i, e in enumerate(els):
            if not isinstance(e, dict): raise ValueError(f'elements[{i}] must be an object {{type, ...its contents}}')
            k = str(e.get('id') or f'{e.get("type") or "e"}{i + 1}')
            if k in out: raise ValueError(f'elements[{i}].id {k!r} is used twice - each element has its own')
            out[k] = {x: v for x, v in e.items() if x != 'id'}
        els = out
    if not isinstance(els, dict): return els
    def one(e):
        if not isinstance(e, dict): return e
        e = _visual(e)
        p, t = e.get('props') if isinstance(e.get('props'), dict) else {}, e.get('type')
        # ...a type not in the catalog, or none, keeps every field as its contents - what they draw is read from them (_guess)
        if t in TYPES: e = _alias(t, e)
        side = {k: v for k, v in e.items() if (k in TYPES[t] if t in TYPES else k not in ('id', 'props')) and k not in ('type', 'children', 'on')}
        return {**{k: v for k, v in e.items() if k not in side and k != 'props'}, 'props': {**side, **p}}
    return {k: one(e) for k, e in els.items()}
# ...and one small view that passes, said with every refusal: the example is the rule a model copies - in the tool's own shape, which lists
# no `root` (walk 27: an example carrying one the schema no longer has was copied into `elements`, refused twice, the table never drawn)
EXAMPLE = {'type': 'chart', 'title': 'Tickets by quarter', 'points': [{'label': 'Q1', 'value': 412}, {'label': 'Q2', 'value': 380}]}
# ...OF THE KIND THAT WAS REFUSED (walk 28, B4: a table refused was answered with a chart to copy, and the agent gave up on the view)
EXAMPLES = {'chart': EXAMPLE,
            'table': {'type': 'table', 'title': 'Quotes', 'columns': ['Vendor', {'label': 'Price', 'format': 'currency'}],
                      'rows': [{'Vendor': 'Trainly', 'Price': 1200}, {'Vendor': 'Spendly', 'Price': 950}]},
            'stats': {'type': 'stats', 'items': [{'label': 'Total', 'value': 22195, 'format': 'currency'}]},
            'list': {'type': 'list', 'title': 'Next', 'items': ['Call Trainly', 'Book the room']},
            'checklist': {'type': 'checklist', 'items': [{'text': 'Quotes in', 'done': True}, {'text': 'Pick one'}]},
            'plot': {'type': 'plot', 'title': 'Paid and balance', 'spec': VL_EXAMPLE},
            'flow': {'type': 'flow', 'title': 'Where it went',
                     'rows': [{'source': 'Payworth', 'target': 'Paid', 'value': 900}, {'source': 'Payworth', 'target': 'Owed', 'value': 300}]},
            'choice': {'type': 'choice', 'label': 'Which vendor?', 'options': ['Trainly', 'Spendly']},
            # ...words drawn beside what they are about (a view of only words is said in the answer)
            'note': {'type': 'note', 'text': 'Raise the October errors first.', 'elements': [{'type': 'list', 'title': 'Bring', 'items': ['2027 headcount']}]},
            'text': {'type': 'text', 'title': 'Background', 'text': 'Renewal is due in January.',
                     'elements': [{'type': 'list', 'title': 'Ask', 'items': ['Is the discount in the price?']}]}}
def example_for(spec, why: str) -> dict:
    "The passing view to show with a refusal: of the refused element's type where one is named and there is one of it, else a chart."
    if isinstance(spec, dict) and isinstance(t := spec.get('type'), str) and t in visuals.RECIPES:
        return visuals.example(t)
    try: els = _listed(_one(spec).get('elements') if isinstance(spec, dict) else None)
    except ValueError: els = None
    els = els if isinstance(els, dict) else {}
    m = re.search(r'elements\.([^.\s]+)', str(why))
    e = els.get(m[1]) if m and isinstance(els.get(m[1]), dict) else {}
    t = e.get('type') if e.get('type') in TYPES else next((x for x in fits(e) if x in EXAMPLES), None)     # ...one with no type: what it reads as
    t = t if t in EXAMPLES else next((e.get('type') for e in els.values() if isinstance(e, dict) and e.get('type') in EXAMPLES), 'chart')
    return EXAMPLES[t]


def check(spec) -> dict:
    "The spec normalised, or a ValueError saying what to fix. Only what the root reaches is kept."
    if not isinstance(spec, dict): raise ValueError('the view must be an object {type, title?, ...its contents}')
    if spec.get('rows') and not spec.get('type') and not spec.get('elements'):
        spec = {**spec, 'type': 'table' if spec.get('columns') else 'auto'}
    spec = _one(_visual(spec))
    els, root = _listed(spec.get('elements')), spec.get('root')
    if not isinstance(els, dict) or not els: raise ValueError('nothing to draw - give `type` and its contents, or `elements`, each {type, ...its contents}')
    if len(els) > CAPS['elements']: raise ValueError(f'{len(els)} elements - at most {CAPS["elements"]}')
    # ...A VIEW WITH NO ROOT STANDS ON ITS ONE TOP (walk 2, 2026-11-21: Claude left `root` out and was refused twice for one chart): the one
    # element no other names as a child is the root - several tops, or none, still ask for it
    if root in (None, '') and (tops := [k for k in els if not any(k in (e or {}).get('children', []) for e in els.values() if isinstance(e, dict))]):
        # ...and SEVERAL TOPS stand in one column, in the order given (round 3, 2026-11-22: a title and a chart, siblings with no root, were
        # refused again) - the view the model meant, never a second try for it
        if len(tops) == 1: root = tops[0]
        else: root = next(f'_col{n}' for n in range(len(els) + 1) if f'_col{n}' not in els); els = {**els, root: {'type': 'grid', 'props': {'cols': '1'}, 'children': tops}}
    if root not in els: raise ValueError(f'root {root!r} is not one of the elements')
    out, path, state = {}, [], _state(spec, els)
    def walk(eid):
        if eid in path: raise ValueError(f'elements.{eid} contains itself - children must form a tree')
        if eid not in els: raise ValueError(f'elements.{path[-1]}.children names {eid!r}, which is not an element')
        if eid in out: return
        out[eid] = _element(eid, els[eid], tuple(state)); path.append(eid)
        for k in out[eid].get('children', []): walk(k)
        path.pop()
    walk(root); _bound(out, els, set(state))
    view = {**({'title': _text(spec['title'], CAPS['short'], 'title')} if spec.get('title') else {}), 'root': root, 'elements': out, **({'state': state} if state else {})}
    # ...A VIEW NAMED IS ONE VIEW, KEPT UP TO DATE (the owner, 2026-11-26: the renderer draws a view again from new input and keeps no old
    # one above): any view shown again under the same `id` is drawn once, where it was just shown; its earlier copy is gone (chatStream.viewHomes)
    if spec.get('id') not in (None, ''):
        if not isinstance(spec['id'], str) or not ID.fullmatch(spec['id']): raise ValueError('id must be a short name of letters, digits, - or _ - it names the view, and showing it again updates it')
        view['id'] = spec['id']
    # ...a plot's spec and a flow's links are held to caps of their own (_vl, _links); the rest of the view to the view's
    bare = {**view, 'elements': {k: {**e, 'props': {p: x for p, x in e['props'].items() if not (p == 'spec' or e['type'] == 'flow' and p == 'rows')}} for k, e in out.items()}}
    if (n := len(json.dumps(bare, ensure_ascii=False))) > CAPS['chars']: raise ValueError(f'the view is {n:,} characters - keep it to {CAPS["chars"]:,}: fewer rows, shorter text, or the whole of it in a file')
    return view


# A VIEW OF ONLY WORDS SHOWS NOTHING (his live app, 2026-11-25: "really dumb visual that provides nothing" - a card titled for a picture
# held only the picture's alt text, beside the picture itself): words in a box are the answer's words, and they are not drawn as a view
WORDS = ('text', 'note', 'grid')
def shown(spec) -> str:
    "The tool's answer: a line for the model, and the checked spec on one line after MARK for the chat. A refusal carries one that passes."
    try: view = check(spec)
    except ValueError as e: raise ValueError(f"{e}. A view that passes: {json.dumps(example_for(spec, e), separators=(',', ':'))}") from e
    if all(e['type'] in WORDS for e in view['elements'].values()): raise ValueError('a view of only words shows nothing your answer does not - say them there')
    # ...a view he can answer is one of its own: its id names it to the answer road, so the same choice shown twice is two questions
    if asks(view): view['id'] = __import__('uuid').uuid4().hex[:12]
    # ...AND THE SPEC IS THE ANSWER'S LAST THING: every reader takes it from the mark to the end (viewSpec.specIn, session_artifacts.view). The
    # line on his pick stood after it, so a view he could answer - a choice, a button - read as no view and was never drawn (the card gallery)
    # ...AND SAYS WHAT IS ON HIS SCREEN NOW (walk 30: comparisons restated their table and their recommendation in prose under the view - the
    # answer said only "Shown"): each part by its kind, its name and its size, a note's own words - the fact, never a rule
    return (f"Shown in the owner's chat - on his screen now: {contents(view)}.{' His pick comes to you as his press.' if asks(view) else ''} "
            f"{MARK}{json.dumps(view, ensure_ascii=False, separators=(',', ':'))}")
def contents(view) -> str:
    "What a checked view draws, in one line: 'a table \"Plans\" of 3 rows (Plan, Per month); a note: \"Go with Basic\"'."
    def one(e):
        t, p = e['type'], e.get('props') or {}
        name = str(p.get('title') or p.get('label') or '').strip()
        k = next((k for k in ('rows', 'points', 'items', 'options', 'people') if isinstance(p.get(k), list)), None)
        n, noun = (len(p[k]), 'link' if t == 'flow' else {'rows': 'row', 'points': 'point', 'items': 'item', 'options': 'option', 'people': 'person'}[k]) if k else (0, '')
        cols = ', '.join(str(c.get('label') if isinstance(c, dict) else c) for c in p.get('columns') or []) or ', '.join(marks_in(p.get('spec')))
        words = ' '.join(str(p.get('text') or '').split())
        kind = f"{p['kind']} chart" if t == 'chart' and p.get('kind') else t
        return (f"{'an' if kind[0] in 'aeiou' else 'a'} {kind}" + (f' "{name}"' if name else '') + (f" of {n} {'people' if noun == 'person' and n != 1 else noun + 's' * (n != 1)}" if n else '')
                + (f' ({cols})' if cols else '') + (f': "{words[:160]}{"…" if len(words) > 160 else ""}"' if words else ''))
    return '; '.join(one(e) for e in view['elements'].values() if e['type'] != 'grid') + ''.join(f'. {_moves(view, e["props"])}' for e in view['elements'].values() if e['props'].get('column'))
def _moves(view, p) -> str:
    "What a filter moves, and what beside it holds figures of its own: '\"Vendor\" filters the table \"Invoices\"; fixed whatever is picked: the stats'."
    k, on, off, els = _colkey(p['column']), [], [], [e for e in view['elements'].values() if e['type'] in ('table', 'stats', 'chart', 'plot', 'flow')]
    keys = lambda e: [{_colkey(c) for c in s} for s in _sets(e)]
    rows = [s for e in els if e['type'] != 'chart' for s in keys(e) if k in s]
    # ...a figure follows where it is counted or summed over rows that have the column, or reads the filter's own value
    def follows(v):
        read, over = set(), []
        for x in _exprs(v): read |= names_in(x, over)
        return p.get('value') in read or any(ns <= s for ns in over for s in rows)
    for e in els:
        name = f'the {e["type"]}' + (f' "{t}"' if (t := e['props'].get('title')) else '')
        got = [k in s for s in keys(e)] if e['type'] not in ('stats', 'chart') else [k in map(_colkey, x.get('of', {})) or follows(x['value']) for x in e['props'].get('items') or e['props']['points']]
        if any(got): on.append(name)
        if not all(got): off.append(f'some of {name}' if any(got) else name)
    return f'"{p["label"]}" filters {", ".join(on)}' + (f'; fixed whatever is picked: {", ".join(off)}' if off else '')
def marks_in(spec) -> list:
    "The marks a plot's spec draws, each once, in the order they come."
    out = []
    def walk(o):
        if isinstance(o, list): [walk(x) for x in o]
        elif isinstance(o, dict):
            if 'mark' in o: out.append(o['mark'].get('type') if isinstance(o['mark'], dict) else o['mark'])
            [walk(x) for k, x in o.items() if k not in ('data', 'datasets', 'mark')]
    walk(spec)
    return list(dict.fromkeys(m for m in out if isinstance(m, str)))
def asks(view) -> bool: return any(e['type'] == 'choice' or (e.get('on') or {}).get('press', {}).get('action') == 'answer' for e in view['elements'].values())


# ── HIS ANSWER ON A VIEW (a choice's option, a button's answer): one press of his, on the road a press takes - an audit row of the task, a
# press event its agent hears (events), the agent woken on it (general.to_agent). Once a control:
# a second press says what he picked first. It sends and pays nothing; the agent does what the pick asks, with a card where that needs one
ANSWER, _ONCE = 'view_answer', __import__('threading').Lock()
def answers(store, tid: int) -> dict:
    "{view id: {element id: his pick}} on task `tid`."
    out = {}
    for r in store._rows("SELECT Detail FROM audit WHERE EntityType='task' AND EntityId=? AND Action=? ORDER BY Id", (int(tid), ANSWER)):
        try: d = json.loads(r['Detail'] or '{}')
        except ValueError: continue
        out.setdefault(str(d.get('view')), {}).setdefault(str(d.get('el')), d.get('pick'))
    return out


def answer(store, tid: int, view: str, el: str, pick: str, asked: str = '', actor: str = 'owner') -> dict:
    "-> {ok, pick, told} - or {ok: False, pick: the first one} where this control was answered already."
    view, el, pick = _text(view, 64, 'view'), _text(el, 64, 'el'), _text(pick, CAPS['short'], 'pick')
    if not (view and el and pick): raise ValueError('an answer names its view, its control and his pick')
    asked = str(asked or '').strip()[:CAPS['short']]
    with _ONCE:                 # ...two presses at once are still one answer
        if (had := answers(store, tid).get(view, {}).get(el)) is not None: return {'ok': False, 'pick': had}
        store.audit('task', int(tid), ANSWER, actor, detail={'view': view, 'el': el, 'pick': pick, 'asked': asked})
    # ...heard as his press; drawn on the view he pressed, never as a chat line besides (it is not in general.PRESSES)
    from . import cardqueue, events, general
    events.add(store, int(tid), 'press', what=f'picked "{pick}"' + (f' for "{asked}"' if asked else '') + ' on your view', view=view)
    # ...and no turn starts under a card that waits (locked rule 3): kept, and the press that clears the card hands it on (events.came_under)
    if not cardqueue.row_over(store, int(tid)): return {'ok': True, 'pick': pick, 'told': 'kept'}
    return {'ok': True, 'pick': pick, 'told': general.to_agent(store, int(tid), '', actor, frm='taskuary', pressed=True, start=True) or ''}
