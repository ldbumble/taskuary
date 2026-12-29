"""EVERY OPERATION OF EVERY CONNECTION IS A TOOL OF ITS OWN (the owner, 2026-12-09: typed tools, "the way Treg/Monid serve thousands of API
tools"). One catch-all (`run_system`: {type, connector_id} and anything else) read through prose manuals had agents guess shapes from a
shell, be refused two or three times a turn and misread empty answers. Here ONE generator reads what each connector already says of itself:

- an executor of the registry (reports.REGISTRY) is one tool by its own name - `zoho_invoices`, `stripe_charges`, `quickbooks_bill` - its
  input schema from the fields its card's act declares or its own docstring shows (docsync.tool_fields), nothing written per connector;
- a card whose one executor runs ANY operation of its vendor's own model (MODELLED: AWS, botocore's service models on disk) is one tool per
  operation of that model - `aws_ce_get_cost_and_usage` - its schema the model's own input shape; thousands, so found by search, never listed.

A name is `connection_operation`, never `connection.operation`: a provider's function name takes letters, digits, `_` and `-` only, and a
dotted name is how a CLI spells a server's tool (agenttools.bare).

WHAT A CALL DOES IS THE ONE ROAD run_system ALREADY WAS (agenttools.aliased -> server.tool_run): a read runs and its data comes back, a
write is the card his press runs (locked rule 9; scopes decides which), a failure is the system's own words with the call made right."""
import importlib, json, re
from . import connectorops
from functools import lru_cache

MODELLED = {'aws': 'aws'}        # a tool type that runs any operation of its vendor's model -> the module that reads the model (operations, operation)
NAME_MAX = 64                    # the longest function name every provider takes
DOES_MAX = 300
_JSON = {'yes/no': {'type': 'boolean'}, 'list': {'type': 'array', 'items': {}}, 'object': {'type': 'object'}, 'text': {'type': 'string'}}
CONNECTOR = {'type': 'integer', 'description': 'which of his connections, where he has several of this kind'}
PRESS = 'A write: it is raised as his card and runs at his press.'


@lru_cache(maxsize=1)
def types() -> frozenset:
    "The registry's executors that are tools by their own name: every one but a private one and a name Taskuary's own tools already have."
    from . import agenttools as at
    from .reports import REGISTRY
    return frozenset(t for t in REGISTRY if not t.startswith('_') and t not in at.TOOLS and t not in at.ALIAS and t not in at.RENAMED and t not in at.BROWSER_WAS)


# ...EACH TYPE'S OPERATIONS READ ONLY ONCE A CARD OF IT IS ASKED OF (the adversary review, 2026-12-11: a start that read every modelled type's index
# read AWS's model for a task that never touches AWS): a search reads the types of its connected cards, a name the type it starts with
@lru_cache(maxsize=None)
def _modelled(t: str) -> dict:
    "{tool name: its operation's key in the model} of modelled type `t` - {} where its model cannot be read here (no boto3: its one tool stands alone)."
    try: ops = importlib.import_module(f'.{MODELLED[t]}', __package__).operations()
    except Exception: return {}
    return {n: k for k in ops if len(n := f'{t}_{k}') <= NAME_MAX}
def _op(name: str):
    "(type, module, operation key) of a modelled operation's tool - None for any other name."
    t = next((t for t in MODELLED if str(name).startswith(f'{t}_')), None)
    return (t, importlib.import_module(f'.{MODELLED[t]}', __package__), k) if t and (k := _modelled(t).get(name)) else None


def known(name) -> bool:
    return isinstance(name, str) and (name in types() or name in connectorops.routes() or _op(name) is not None)
def type_of(name: str) -> str:
    if route := connectorops.routes().get(name): return route.tool
    return op[0] if (op := _op(name)) else name


def writes(name: str) -> bool:
    "Is tool `name` one whose call waits for his press - by its executor's line (scopes.ACTIONS), a modelled operation by its model's own rule?"
    from . import scopes
    if route := connectorops.routes().get(name): return writes(route.tool)
    if (op := _op(name)): return not op[1].is_read(op[1].call(op[2], {}))
    return scopes.needs(name) != 'read' and name not in scopes.OWN_STORE


def can_write(name: str) -> bool:
    "Can a call of tool `name` wait for his press - its executor a write (writes), or one whose own call says which (scopes.BY_CALL, a SQL statement)?"
    from . import databases, scopes
    return writes(name) or type_of(name) in scopes.BY_CALL or type_of(name) in databases.SQL


def _does(text: str) -> str:
    "What an executor's docstring says it does, to the end of the sentence that fits."
    s = ' '.join(str(text or '').split())
    if len(s) <= DOES_MAX: return s
    cut = s[:DOES_MAX]
    return cut[:i + 1] if (i := cut.rfind('. ')) > 60 else cut.rstrip() + '...'
def _prop(k: str, kind: str, sample) -> dict:
    from .docsync import _COUNTS
    p = dict(_JSON.get(kind) or {'type': 'integer' if k in _COUNTS or (isinstance(sample, int) and not isinstance(sample, bool)) else 'number'})
    return {**p, 'description': f'e.g. {json.dumps(sample, ensure_ascii=False)}'} if sample not in (None, '', {}, []) else p
# A WRITE TO MANY IS ONE CALL, AS propose'S IS (his live app, 2026-12-09: "For approval to delete something it asks 20 times" - each
# operation took one target, so twenty deletes were twenty calls, each its own card holding its agent): every tool that writes takes `items`,
# propose's own (agenttools.ITEMS), and one call with them is the one list card, one press (locked rule 8)
# ...and a write whose card has words takes them several ways, as every such card does (agenttools.VERSIONS): his pick is what goes
def _many(name: str) -> tuple:
    from .agenttools import ITEMS, VERSIONS
    from .connectorcatalog import action_for, text_key
    return (('items', ITEMS), *((('versions', VERSIONS),) if text_key(action_for(name)) else ())) if can_write(name) else ()
@lru_cache(maxsize=None)
def spec(name: str) -> tuple:
    "(what tool `name` does, its input schema) - generated: a modelled operation's from its model, an executor's from its own fields."
    from .connectorcatalog import by_type
    from .docsync import tool_fields
    from .reports import card_of
    if route := connectorops.routes().get(name):
        schema = route.schema()
        schema['properties']['connector_id'] = CONNECTOR
        if route.write:
            schema['properties'].update(_many(name))
            schema.pop('required', None)  # Required fields may be supplied on each item instead.
        title = (by_type(card_of(route.tool)) or {}).get('title') or route.tool
        tip = route.label or ('Write' if route.write else 'Read')
        return f'{title}: {tip}. {route.method} {route.path} via {route.tool}.' + (f' {PRESS}' if route.write else ''), schema
    if (op := _op(name)):
        does, schema = op[1].operation(op[2])
        own = {k: v for k, v in (('region', {'type': 'string'}), ('connector_id', CONNECTOR), *_many(name)) if k not in schema['properties']}
        title = (by_type(card_of(op[0])) or {}).get('title') or op[0]
        return f"{title} {op[2].replace('_', ' ')}: {_does(does)}" + (f' {PRESS}' if writes(name) else ''), {**schema, 'properties': {**schema['properties'], **own}}
    from .connectorcatalog import action_for, carries
    does, fields = tool_fields(name)
    title = (by_type(card_of(name)) or {}).get('title') or str(card_of(name) or name)
    said = _does(does) or name.replace('_', ' ')
    return (f'{title}: {said}' + (f' {c}' if (c := carries(action_for(name))) else '') + (f' {PRESS}' if writes(name) and PRESS not in said else ''),
            {'type': 'object', 'properties': {**{k: _prop(k, kind, s) for k, kind, s in fields}, 'connector_id': CONNECTOR, **dict(_many(name))}, 'required': []})


def taken(name: str, args: dict) -> dict:
    """Tool `name`'s call `args` as its executor takes it (server.tool_run): its type, and a modelled operation's own fields under its model's call -
    a write's `items` each what its own call holds beyond the one they share."""
    a = dict(args or {})
    if route := connectorops.routes().get(name):
        if a.get('help'): return {'type': route.tool, 'help': True}
        if route.write and 'items' in a:
            items = a.pop('items')
            if not isinstance(items, list) or not items or not all(isinstance(x, dict) for x in items):
                raise ValueError('Supply one or more JSON objects in items')
            calls = [route.call({**a, **x}) for x in items]
            base = {k: v for k, v in calls[0].items() if k in ('type', 'method', 'path', 'connector_id')
                    and all(x.get(k) == v for x in calls)}
            return {**base, 'items': [{k: v for k, v in x.items() if k not in base} for x in calls]}
        return route.call(a)
    if _many(name) and isinstance(its := a.pop('items', None), list):
        each = [taken(name, {**a, **it}) for it in its if isinstance(it, dict)]
        base = {k: v for k, v in taken(name, a).items() if all(x.get(k) == v for x in each)}
        return {**base, 'items': [{k: v for k, v in x.items() if k not in base} for x in each]}
    if not (op := _op(name)): return {**a, 'type': name}
    mine = {k: a.pop(k) for k in ('connector_id', 'region') if k in a and k not in op[1].operation(op[2])[1]['properties']}
    return {**op[1].call(op[2], a), **mine, 'type': op[0]}
def back(name: str, a: dict) -> dict:
    "An executor's call `a` as tool `name` takes it - `taken` undone, for the call a refusal shows."
    a = dict(a or {})
    if route := connectorops.routes().get(name):
        return {k: v for k, v in a.items() if k in spec(name)[1]['properties']}
    if not (op := _op(name)): return {k: v for k, v in a.items() if k != 'type'}
    return {**(a.get('params') if isinstance(a.get('params'), dict) else {}), **{k: a[k] for k in ('connector_id', 'region') if a.get(k)}}


def names(cards) -> list:
    "The tools of `cards` ([(card, its tool types)], docsync.tool_cards), in their order - each connected executor, once."
    return list(dict.fromkeys(k for _, kinds in cards for k in kinds if k in types()))
def on(name: str, cards) -> str:
    "Which of `cards` tool `name` runs on, each as every listing names it (docsync.card_head) - '' for none."
    from .docsync import card_head
    t = type_of(name)
    return '; '.join(card_head(c) for c, kinds in cards if t in kinds)
def entry(name: str, cards=()) -> dict:
    "Tool `name` as tools/list carries it: what it does, on which of his connections, its schema, and whether it only reads."
    from .agenttools import ANNOTATIONS
    from .webtools import portable
    d, s = spec(name)
    # ...several of its kind: which one is a field the call needs, so its choices stand on the field (14 calls refused in a week for leaving it out)
    from .docsync import choices
    mine = list({c['ConnectorId']: c for c, kinds in cards if type_of(name) in kinds}.values())
    if len(mine) > 1 and 'connector_id' in s['properties']:
        s = {**s, 'properties': {**s['properties'], 'connector_id': {**CONNECTOR, 'description': f'which connection: {choices(mine)}. A read with none tries each; a write needs it'}}}
    return {'name': name, 'description': d + (f' On {w}.' if (w := on(name, cards)) else ''), 'inputSchema': portable(s),
            'annotations': ANNOTATIONS['propose' if writes(name) else 'reach'], '_meta': {'anthropic/alwaysLoad': True}}


def search(q: str, cards, most: int = 40) -> list:
    """The modelled operations `q` asks for on `cards` - by name whole, else by its words in an operation's name (every word, then most of
    them, the shortest name first: a write stands where its words put it, never behind the reads) - at most `most`. [] where no card of
    `cards` is a modelled one."""
    have = {t for _, kinds in cards for t in kinds if t in MODELLED}
    if not have or not (ws := [w for w in re.findall(r'[a-z0-9]+', str(q or '').lower()) if len(w) > 2 and w not in have]): return []
    if any((n := str(q or '').strip().lower()) in _modelled(t) for t in have): return [n]
    score = lambda n: sum(w in n for w in ws)
    hits = sorted((n for t in have for n in _modelled(t) if 2 * score(n) > len(ws)), key=lambda n: (-score(n), len(n)))
    return hits[:most]
