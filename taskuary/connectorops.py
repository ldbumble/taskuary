"""Local search index for connector tools. Route tools translate to existing executors, never send requests."""
from dataclasses import dataclass
from functools import lru_cache
import re
from urllib.parse import urlsplit, parse_qsl

from . import apireads, connectorcatalog


def words(value):
    value = re.sub(r'([a-z])([A-Z])', r'\1 \2', str(value))
    return [w.removesuffix('s') if len(w) > 4 and not w.endswith('ss') else w
            for w in re.findall('[a-z0-9]+', value.lower()) if len(w) > 1]


def variants(pattern):
    """Expand the finite alternatives in the read/write table, leaving identifier slots intact."""
    choice = re.search(r'\(([^()]+)\)(\?)?', pattern)
    if not choice:
        yield pattern
        return
    for part in choice[1].split('|') + ([''] if choice[2] else []):
        yield from variants(pattern[:choice.start()] + part + pattern[choice.end():])


@dataclass(frozen=True)
class Route:
    tool: str
    method: str
    path: str
    label: str
    sample: dict

    @property
    def write(self):
        return self.tool.endswith('_write')

    @property
    def variable(self):
        return '<' in self.path

    def schema(self):
        fields, required = {}, []
        if self.variable:
            fields['path'] = {'type': 'string', 'description': 'Replace each placeholder in ' + self.path}
            required.append('path')
        if self.method != 'GET':
            fields['body'] = {'type': 'object', 'description': 'JSON request body'}
            if self.method != 'DELETE': required.append('body')
        if not self.write or self.tool != 'gohighlevel_write':
            fields['params'] = {'type': 'object', 'description': 'Query parameters'}
        return {'type': 'object', 'properties': fields, 'required': required}

    def call(self, args):
        # Aliases fix the verb and route. The executor independently validates all paths, credentials and scopes.
        path = args.get('path', self.path)
        unknown = set(args) - self.schema()['properties'].keys() - {'connector_id', 'method', 'path'}
        if unknown: raise ValueError('Unexpected operation fields: ' + ', '.join(sorted(unknown)))
        for key in ('params', 'body'):
            if key in args and not isinstance(args[key], dict): raise ValueError(f'{key} must be a JSON object')
        if self.write and self.method != 'DELETE' and 'body' not in args:
            raise ValueError('Supply a JSON body for this operation')
        if self.variable:
            pattern = '[^/?#<>]+'.join(re.escape(p) for p in re.split('<[^>]+>', self.path))
            if not isinstance(path, str) or not re.fullmatch(pattern, path):
                raise ValueError('Supply a path matching ' + self.path)
        elif path != self.path:
            raise ValueError('This operation uses ' + self.path)
        if args.get('method', self.method) != self.method: raise ValueError('This operation uses ' + self.method)
        call = {k: v for k, v in args.items() if k in ('connector_id', 'params', 'body')}
        if self.method == 'POST' and not self.write: call.setdefault('body', {})
        if self.write: call['method'] = self.method
        return dict(call, type=self.tool, path=path)


def _paths(service, row):
    for verb, pattern in row.get('writes', ()):
        for path in variants(pattern): yield 'write', verb, path
    for pattern in row.get('post', ()):
        for path in variants(pattern): yield 'read', 'POST', path
    for path in (*row.get('get', ()), row.get('example'), row.get('probe')):
        if not path or row.get('post_only') or apireads._posts(row, path.split('?')[0]): continue
        yield 'read', 'GET', path
    for _, args in (connectorcatalog.by_type(service) or {}).get('operations', {}).get(service + '_read', ()):
        if 'body' not in args: yield 'read', 'GET', args['path']


@lru_cache(maxsize=1)
def routes():
    """One discoverable name per declared endpoint. Only public, static catalog data is cached."""
    result = {}
    for service, row in apireads.table().items():
        examples = (connectorcatalog.by_type(service) or {}).get('operations', {})
        for mode, method, pattern in _paths(service, row):
            tool = service + '_' + mode
            path = pattern.replace(r'\.', '.')
            query = {}
            if method == 'GET':
                path, _, suffix = path.partition('?')
                query = {k: v for k, v in parse_qsl(suffix) if '{' not in v}
            for slot in ('[^/]+', '[0-9]+', r'[\w-]+', '[a-z0-9-]+'):
                path = path.replace(slot, '<id>')
            bare = path.split('?')[0]
            label, sample = '', {}
            for text, args in examples.get(tool, ()):
                if args.get('method', 'POST' if 'body' in args else 'GET') != method: continue
                if re.sub('<[^>]+>', '<id>', args['path'].split('?')[0]) != bare: continue
                label, sample = text, args
                break
            if query: sample = {**sample, 'params': {**query, **sample.get('params', {})}}
            slug = re.sub('[^a-z0-9]+', '_', re.sub(r'([a-z])([A-Z])', r'\1_\2', bare).lower()).strip('_')
            prefix = f'{service}_{method.lower()}_'
            name = prefix + (slug[-(64 - len(prefix)):].lstrip('_') or 'root')
            # A query on a probe may only limit its result. Prefer a declared example for the same path.
            if name in result:
                previous = result[name]
                if (previous.tool, previous.method, previous.path) != (tool, method, path):
                    raise ValueError(f'Duplicate connector tool name {name} for {previous.path} and {path}')
                if not sample: continue
            result[name] = Route(tool, method, path, label, sample)
    return result


@lru_cache(maxsize=None)
def by_tool(tool):
    return tuple((n, r) for n, r in routes().items() if r.tool == tool)


def terms(kind, tool):
    """Additional search words for all registry tools, including cards without explicit REST routes."""
    spec = connectorcatalog.by_type(kind) or {}
    row = apireads.table().get(kind) or {}
    labels = [label for label, _ in spec.get('operations', {}).get(tool, ())]
    return ' '.join([spec.get('title') or kind, *spec.get('aliases', ()), *spec.get('capabilities', ()),
                     *labels, (row.get('desc') or spec.get('desc') or '') if tool.endswith('_read') else '',
                     (row.get('write_says') or '') if tool.endswith('_write') else ''])


def vendor(kind):
    """The words a service goes by: its type, title and aliases."""
    spec = connectorcatalog.by_type(kind) or {}
    return ' '.join([kind, spec.get('title') or '', *spec.get('aliases', ())])


def said(cards):
    """{operation: what it is searched by} - its path, label, act and service - of the routes of `cards`, the ones this task may use."""
    act = {'GET': 'list get read find', 'PUT': 'update edit', 'PATCH': 'update edit'}
    return {name: ' '.join([r.path.split('?')[0], r.label, act.get(r.method) or ('create add' if r.write else 'search find list'), vendor(card['Type'])])
            for card, kinds in cards for tool in kinds for name, r in by_tool(tool)}


def by_site(kind) -> str:
    """The way on where connection `kind` cannot do a step, said by every refusal of one: its website, open to the agent (browsergate.login_route)
    - '' for a system with none (a database). An agent told only what the connection lacks told the owner the vendor could not do it."""
    # ...ITS API FIRST (the owner, 2026-12-30: a 404 on one path sent the agent to the website for what the vendor's API does)
    docs = f"api_docs (system {kind}) shows every call its API has; " if kind in apireads.table() else ''
    return f'{docs}{"what the API lacks, " if docs else ""}its website can do{"" if docs else " what this connection cannot"}: the browser tool, with browser_reason' if docs or hosts(kind) else ''


def hosts(kind):
    """Known hosts for a connector, including the API and MCP endpoints. Never derive a host from a credential."""
    spec = connectorcatalog.by_type(kind) or {}
    found = set(spec.get('hosts', ())) | set((spec.get('reads') or {}).get('hosts', ()))
    for url in ((apireads.table().get(kind) or {}).get('base'), (spec.get('mcp') or {}).get('url')):
        if url and (host := urlsplit(url).hostname) and '{' not in host: found.add(host)
    return found
