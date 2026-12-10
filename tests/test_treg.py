"""treg: searching and inspecting the catalogue is free, calling it is the owner's press - on the one Agent tools road (agentmarket.py).

treg's documented door for a product is plain HTTP (treg.to/llms.txt, integrate.md, read 2026-12-10): GET /catalog/search and
GET /catalog/endpoints/<id> need no token; a call is POST or GET /call/<id> - the method its catalogue lists - with X-Treg-Token and
X-Treg-Route-Max-Cost, the only ceiling a direct call has. The shapes below are those the live service answered that day.
"""
import json
import unittest
from unittest import mock

from taskuary import agentmarket, scopes
from taskuary.reports import REGISTRY, card_of, resolve_cfg
from taskuary.store import MemoryStore

T = agentmarket.PROVIDERS['treg']


class _Resp:
    def __init__(self, payload=None, status=200, headers=None):
        self._payload, self.status_code, self.headers = payload, status, headers or {}
        self.text = json.dumps(payload) if payload is not None else ''
    def json(self):
        if self._payload is None: raise ValueError('no json')
        return self._payload


PAID = {'type': 'per_success', 'value': 0.0009, 'usd': 0.0009, 'unit': 'call', 'varies': True}
FREE = {'type': 'per_call', 'value': 0, 'usd': 0, 'unit': 'call', 'varies': False}
ENDPOINT = {'endpoint': {'id': 'treg.reddit.subreddit.posts', 'summary': 'Recent posts in a subreddit', 'method': 'POST', 'cost': PAID,
                         'input': {'bodyType': 'json', 'body': {'subreddit': {'type': 'string'}}}, 'test_request': {'body': {'subreddit': '…'}}},
            'hints': []}


def _store():
    s = MemoryStore()
    c = s.get_connector_by_type('treg')
    s.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 1, 'Secret': 'tok'}, 'test')
    return s, c['ConnectorId']


class TheLadder(unittest.TestCase):
    def test_looking_is_a_read_and_calling_is_a_write(self):
        self.assertEqual([scopes.ACTIONS[f'treg_{v}'] for v in ('search', 'inspect', 'call')], ['read', 'read', 'write'])
        self.assertNotIn('treg_tools', REGISTRY)            # ...treg's MCP tool list was a listing of ten meta-tools, not the catalogue

    def test_a_call_is_his_card_at_full_authority(self):
        s, _ = _store()
        self.assertEqual(scopes.kind_of('treg_call', {'id': 'treg.reddit.subreddit.posts'}, store=s, tid=1), 'send_connector')
        self.assertIn('treg balance', scopes.reaches('treg_call', {'id': 'x'}, store=s, tid=1))

    def test_all_three_resolve_to_the_card_with_its_token(self):
        s, cid = _store()
        for v in ('search', 'inspect', 'call'):
            self.assertEqual(card_of(f'treg_{v}'), 'treg')
            self.assertEqual(resolve_cfg(s, {'type': f'treg_{v}', 'connector_id': cid})['token'], 'tok')

    def test_an_endpoint_id_reaches_the_executor(self):
        """`endpoint` is a connection key, stripped from every agent's call - the old treg_call read it, so an agent's call never named one."""
        from taskuary.reports import query_only
        self.assertEqual(query_only({'type': 'treg_call', 'id': 'x.y', 'args': {}, 'token': 'theirs', 'url': 'https://elsewhere.invalid'}),
                         {'type': 'treg_call', 'id': 'x.y', 'args': {}})


class TheProtocol(unittest.TestCase):
    def test_search_reads_the_open_catalogue(self):
        rows = {'query': 'subreddit posts', 'count': 1, 'results': [{'id': 'treg.reddit.subreddit.posts', 'summary': 'Recent posts', 'provider': 'treg',
                                                                      'cost': PAID, 'observed': {'ok_rate': 0.9992}}]}
        with mock.patch.object(agentmarket.requests, 'get', return_value=_Resp(rows)) as get:
            _, body = REGISTRY['treg_search']({'q': 'subreddit posts'})
        self.assertEqual(get.call_args.args, ('https://treg.to/catalog/search',))
        self.assertEqual(json.loads(body)[0], {'id': 'treg.reddit.subreddit.posts', 'does': 'Recent posts', 'provider': 'treg',
                                               'price': '$0.0009 per call (varies)', 'free': False, 'reliability': 0.9992})

    def test_search_asks_for_the_job(self):
        with self.assertRaisesRegex(ValueError, 'job'): REGISTRY['treg_search']({'token': 't'})

    def test_inspect_hands_inputs_and_price(self):
        with mock.patch.object(agentmarket.requests, 'get', return_value=_Resp(ENDPOINT)) as get:
            _, body = REGISTRY['treg_inspect']({'id': 'treg.reddit.subreddit.posts'})
        self.assertEqual(get.call_args.args, ('https://treg.to/catalog/endpoints/treg.reddit.subreddit.posts',))
        self.assertIn('subreddit', json.loads(body)['input']['body'])

    def test_a_call_goes_by_its_listed_method_with_the_token_and_the_ceiling(self):
        with mock.patch.object(agentmarket.requests, 'get', return_value=_Resp(ENDPOINT)), \
             mock.patch.object(agentmarket.requests, 'request', return_value=_Resp({'output': {'posts': []}}, 200,
                               {'X-Treg-Cost-Micro': '900', 'X-Treg-Call-Id': 'c1', 'X-Treg-Result-State': 'empty'})) as req:
            head, body = REGISTRY['treg_call']({'token': 'tok', 'id': 'treg.reddit.subreddit.posts', 'args': '{"subreddit": "python"}'})
        self.assertEqual(req.call_args.args, ('POST', 'https://treg.to/call/treg.reddit.subreddit.posts'))
        self.assertEqual(req.call_args.kwargs['json'], {'subreddit': 'python'})
        self.assertEqual(req.call_args.kwargs['headers'], {'X-Treg-Token': 'tok', 'X-Treg-Route-Max-Cost': T.MAX_COST})
        got = json.loads(body)
        self.assertEqual((got['run'], got['cost_usd'], got['empty']), ('c1', 0.0009, True))
        self.assertIn('no match', head)

    def test_a_get_endpoint_sends_its_inputs_as_the_query_and_the_card_can_raise_the_ceiling(self):
        get_ep = {'endpoint': {**ENDPOINT['endpoint'], 'method': 'GET'}}
        with mock.patch.object(agentmarket.requests, 'get', return_value=_Resp(get_ep)), \
             mock.patch.object(agentmarket.requests, 'request', return_value=_Resp({'ok': 1})) as req:
            REGISTRY['treg_call']({'token': 'tok', 'id': 'x.y', 'args': {'domain': 'example.com'}, 'max_cost': '2.50'})
        self.assertEqual(req.call_args.kwargs['params'], {'domain': 'example.com'})
        self.assertEqual(req.call_args.kwargs['headers']['X-Treg-Route-Max-Cost'], '2.50')

    def test_an_old_cards_mcp_url_still_reaches_treg(self):
        self.assertEqual(T.base_of({'url': 'https://treg.to/mcp/'}), 'https://treg.to')
        self.assertEqual(T.base_of({}), 'https://treg.to')

    def test_the_card_test_reads_the_balance_through_treg_mcp(self):
        s, cid = _store()
        sess = mock.MagicMock()
        sess.call_tool.return_value = {'content': [{'type': 'text', 'text': '{"balance_usd": 0.98}'}]}
        with mock.patch('taskuary.mcp._session', return_value=sess) as made:
            said = agentmarket.test(s, s.get_connector(cid))
        self.assertEqual(made.call_args.args[0]['url'], 'https://treg.to/mcp/')
        self.assertEqual(made.call_args.args[0]['token'], 'tok')
        sess.call_tool.assert_called_once_with('balance', {})
        self.assertIn('0.98', said)


class TheErrors(unittest.TestCase):
    """Each refusal as treg's live service gives it, answered with the fix."""
    def _call(self, status, body, code=''):
        with mock.patch.object(agentmarket.requests, 'get', return_value=_Resp(ENDPOINT)), \
             mock.patch.object(agentmarket.requests, 'request', return_value=_Resp(body, status, {'X-Treg-Error': '1', 'X-Treg-Error-Code': code})):
            REGISTRY['treg_call']({'token': 'tok', 'id': 'treg.reddit.subreddit.posts'})

    def test_a_bad_token(self):
        with self.assertRaisesRegex(RuntimeError, 'paste a current one on the treg card'):
            self._call(401, {'detail': 'invalid token', 'hint': 'Sign in with `treg login`'}, 'invalid_token')

    def test_no_credit(self):
        with self.assertRaisesRegex(RuntimeError, 'balance is empty - top it up at treg.to'):
            self._call(402, {'error': 'insufficient_balance', 'balance_micro': 0}, 'insufficient_balance')

    def test_past_the_ceiling(self):
        with self.assertRaisesRegex(RuntimeError, 'raise max cost on the treg card'):
            self._call(402, {'error': 'route_max_cost', 'max_cost_micro': 250000}, 'route_max_cost')

    def test_an_unknown_endpoint_is_refused_before_anything_is_called(self):
        miss = {'detail': {'error': "unknown endpoint 'nope.nope'", 'hint': "search for it instead", 'did_you_mean': []}}
        with mock.patch.object(agentmarket.requests, 'get', return_value=_Resp(miss, 404)), mock.patch.object(agentmarket.requests, 'request') as req:
            with self.assertRaisesRegex(RuntimeError, "no endpoint 'nope.nope' - find its id with treg_search"):
                REGISTRY['treg_call']({'token': 'tok', 'id': 'nope.nope'})
        req.assert_not_called()

    def test_no_token_says_where_to_get_one(self):
        with mock.patch.object(agentmarket.requests, 'get', return_value=_Resp(ENDPOINT)):
            with self.assertRaisesRegex(RuntimeError, 'treg.to'): REGISTRY['treg_call']({'id': 'x.y'})

    def test_a_call_needs_an_id(self):
        with self.assertRaisesRegex(ValueError, 'treg_search'): REGISTRY['treg_call']({'token': 't'})


class FreeIsAStoredFact(unittest.TestCase):
    def test_an_endpoint_treg_priced_at_exactly_zero_runs_and_a_varying_one_waits(self):
        s, _ = _store()
        rows = {'results': [{'id': 'a.free', 'cost': FREE}, {'id': 'b.varies', 'cost': {**FREE, 'varies': True}}, {'id': 'c.paid', 'cost': PAID}]}
        with mock.patch.object(agentmarket.requests, 'get', return_value=_Resp(rows)):
            REGISTRY['treg_search'](resolve_cfg(s, {'type': 'treg_search', 'q': 'x'}))
        kinds = {i: scopes.kind_of('treg_call', {'id': i}, store=s, tid=1) for i in ('a.free', 'b.varies', 'c.paid', 'd.unseen')}
        self.assertEqual(kinds, {'a.free': 'read', 'b.varies': 'send_connector', 'c.paid': 'send_connector', 'd.unseen': 'send_connector'})
        self.assertFalse(agentmarket.free(s, 'monid_call', {'id': 'a.free'}))        # ...one card's record is never another's


if __name__ == '__main__':
    unittest.main()
