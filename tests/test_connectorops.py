import json
import re
from unittest.mock import patch

import pytest

from taskuary import agenttools, apireads, apiwrites, browsergate, connectorops, mcp, systemtools
from taskuary.store import MemoryStore
from taskuary.testing import Factory


def connected(*kinds):
    store = MemoryStore()
    task = Factory(store).task('Prepare for the meeting')
    for kind in kinds:
        cid = store.get_connector_by_type(kind)['ConnectorId']
        store.save_connector({'ConnectorId': cid, 'Active': 1, 'Roles': 'tool', 'Secret': 'secret-fixture'}, 'owner')
    return store, task


def test_every_route_has_an_executor_a_portable_schema_and_the_same_authority():
    routes = connectorops.routes()
    assert set(apireads.table()) == {r.tool.rsplit('_', 1)[0] for r in routes.values()}
    assert not routes.keys() & (systemtools.types() | agenttools.TOOLS.keys() | agenttools.ALIAS.keys())
    for name, route in routes.items():
        assert re.fullmatch('[a-zA-Z0-9_-]{1,64}', name)
        assert systemtools.known(name) and systemtools.type_of(name) == route.tool
        assert route.tool in systemtools.types()
        assert systemtools.writes(name) == systemtools.writes(route.tool) == route.write
        schema = systemtools.entry(name)['inputSchema']
        assert 'connector_id' in schema['properties']
        args = {'connector_id': 123}
        if route.variable: args['path'] = re.sub('<[^>]+>', '123', route.path)
        if 'body' in route.schema()['required']: args['body'] = {'example': 'data'}
        call = systemtools.taken(name, args)
        assert call['type'] == route.tool and call['connector_id'] == 123
        assert systemtools.back(name, call) == args
        row = apireads.table()[route.tool.rsplit('_', 1)[0]]
        if route.write: assert apiwrites.allowed(row, call['method'], call['path']), name
        elif route.method == 'POST': assert apireads._posts(row, call['path']), name
    for kind, row in apireads.table().items():
        for method, pattern in row.get('writes', ()):
            assert any(r.method == method and re.fullmatch(pattern, r.path.replace('<id>', '123'))
                       for _, r in connectorops.by_tool(kind + '_write'))


@pytest.mark.parametrize('query,operation', [
    ('list deals', 'pipedrive_get_deals'), ('search customers', 'square_post_customers_search'),
    ('create Square invoice', 'square_post_invoices'), ('update Notion page', 'notion_patch_pages_id'),
    ('account balance', 'plaid_post_accounts_balance_get'), ('pipedrive_get_activities', 'pipedrive_get_activities'),
])
def test_search_without_vendor_and_invoke_even_without_relisting(query, operation):
    store, tid = connected('pipedrive', 'notion', 'square', 'plaid', 'gohighlevel')
    result = agenttools.find(store, tid, query)
    assert operation + ':' in result and 'secret-fixture' not in result
    assert operation in {t['name'] for t in agenttools.listing((), tid, store)}
    route = connectorops.routes()[operation]
    args = {'path': route.path.replace('<id>', 'abc')} if route.variable else {}
    if route.method != 'GET': args['body'] = {'name': 'Example'}
    actual, call = agenttools.aliased('find_tools', {'query': operation, 'run': args})
    assert actual == 'run_system' and call['type'] == route.tool
    assert call['path'] == route.path.replace('<id>', 'abc')


def test_routes_cannot_be_redirected_and_reads_cannot_become_writes():
    for args in ({'method': 'DELETE'}, {'path': '/locations'}, {'type': 'square_write'}, {'body': {'write': True}}):
        with pytest.raises(ValueError): systemtools.taken('square_get_payments', args)
    with pytest.raises(ValueError): systemtools.taken('notion_patch_pages_id', {'path': '/blocks/abc/children'})
    assert 'body' in systemtools.spec('square_read')[1]['properties']


def test_bulk_alias_checks_each_path_and_keeps_each_body():
    name = 'notion_patch_pages_id'
    items = [{'path': '/pages/a', 'body': {'archived': True}}, {'path': '/pages/b', 'body': {'archived': False}}]
    assert 'items' in systemtools.entry(name)['inputSchema']['properties']
    assert systemtools.taken(name, {'connector_id': 7, 'items': items}) == {
        'type': 'notion_write', 'method': 'PATCH', 'connector_id': 7, 'items': items}
    with pytest.raises(ValueError): systemtools.taken(name, {'items': [*items, {'path': '/blocks/b'}]})
    assert connectorops.routes()['usps_get_tracking_v3_tracking_tracking_number'].sample['params'] == {'expand': 'DETAIL'}


@pytest.mark.parametrize('path', ['/auth/login', '/users/sign_in', '/accounts/log-in'])
def test_a_connected_login_page_names_its_tools_until_the_call_says_what_they_cannot_do(path):
    store, tid = connected('gohighlevel')
    url = 'https://accounts.gohighlevel.com' + path
    assert 'gohighlevel_read' in browsergate.login_route(store, tid, url) and not browsergate.login_route(store, tid, url, 'export')
    for command in ('open', 'tab new'):
        denied = browsergate.check(store, tid, 'test', f'agent-browser {command} {url}')
        assert 'gohighlevel_read' in denied['hookSpecificOutput']['permissionDecisionReason']


def test_login_guard_and_search_use_only_this_tasks_connections():
    store, tid = connected('pipedrive')
    url = 'https://app.pipedrive.com/auth/login'
    assert 'pipedrive_read' in browsergate.login_route(store, tid, url)
    assert not browsergate.login_route(store, tid, url, 'Only available as a UI export')
    assert not browsergate.login_route(store, tid, 'https://pipedrive.com.example.org/login')
    assert 'pipedrive_get_deals:' in agenttools.find(store, tid, 'list deals')
    with patch('taskuary.workstreams.may_use', return_value=False):
        assert not browsergate.login_route(store, tid, url)
        assert 'pipedrive_get_deals:' not in agenttools.find(store, tid, 'list deals')
        assert 'pipedrive_get_deals' not in {t['name'] for t in agenttools.listing((), tid, store)}


def test_remote_inventory_includes_input_schema_without_calling_any_action():
    schema = {'type': 'object', 'required': ['invoice_id']}
    with patch.object(mcp, 'list_tools', return_value=[dict(name='lookup', description='Look up', read_only=True, schema=schema)]):
        _, body = mcp.run_report({})
    assert 'lookup tool_args: ' + json.dumps(schema) in body
