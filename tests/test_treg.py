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


LOOKS = {'kind': 'data', 'provider': 'dataforseo', 'provider_display': 'DataForSEO', 'platform_eligible': True}      # ...as treg files a lookup it holds the key of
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
        rows = {'results': [{**LOOKS, 'id': 'a.free', 'cost': FREE}, {**LOOKS, 'id': 'b.varies', 'cost': {**FREE, 'varies': True}}, {**LOOKS, 'id': 'c.paid', 'cost': PAID},
                            {**LOOKS, 'id': 'e.sends', 'kind': 'action', 'cost': FREE}]}
        with mock.patch.object(agentmarket.requests, 'get', return_value=_Resp(rows)):
            REGISTRY['treg_search'](resolve_cfg(s, {'type': 'treg_search', 'q': 'x'}))
        kinds = {i: scopes.kind_of('treg_call', {'id': i}, store=s, tid=1) for i in ('a.free', 'b.varies', 'c.paid', 'd.unseen', 'e.sends')}
        self.assertEqual(kinds, {'a.free': 'read', 'b.varies': 'send_connector', 'c.paid': 'send_connector', 'd.unseen': 'send_connector',
                                 'e.sends': 'send_connector'})      # ...a message sent for nothing is still a message sent
        self.assertFalse(agentmarket.free(s, 'monid_call', {'id': 'a.free'}))        # ...one card's record is never another's



VOLUME = {**LOOKS, 'id': 'seo.volume', 'summary': 'Search volume for up to 1000 keywords', 'method': 'POST', 'cost': {'type': 'per_call', 'value': 0.09, 'usd': 0.09, 'unit': 'call'},
          'input': {'bodyType': 'json', 'body': {'keywords': {'type': 'array'}, 'language_code': {'type': 'string'}}}, 'test_request': {'body': [{'keywords': ['coffee']}]}}
KEYED = {**VOLUME, 'id': 'semrush.volume', 'method': 'GET', 'provider': 'semrush', 'provider_display': 'Semrush', 'platform_eligible': False, 'cost': {'value': 10, 'usd': None},
         'input': {'queryParams': {'phrase': {'type': 'string'}}}, 'test_request': None}


class WhatWasSentIsWhatItTakes(unittest.TestCase):
    """A keyword lookup made as the catalogue prints it was refused by the provider: the `body` label went with it (the owner, 2026-12-28)."""
    def sent(self, ep, args):
        with mock.patch.object(agentmarket.requests, 'get', return_value=_Resp({'endpoint': ep})), \
             mock.patch.object(agentmarket.requests, 'request', return_value=_Resp({'ok': 1})) as req:
            REGISTRY['treg_call']({'token': 'tok', 'id': ep['id'], 'args': args})
        return {k: v for k, v in req.call_args.kwargs.items() if k in ('json', 'params')}

    def test_every_way_an_agent_writes_it_reaches_the_provider_the_same(self):
        one = {'keywords': ['triage'], 'language_code': 'en'}
        for args in ({'body': [one]}, {'body': one}, one, [one], json.dumps({'body': [one]})): self.assertEqual(self.sent(VOLUME, args), {'json': [one]}, args)
        for args in ({'queryParams': {'phrase': 'seo'}}, {'query': {'phrase': 'seo'}}, {'phrase': 'seo'}): self.assertEqual(self.sent(KEYED, args), {'params': {'phrase': 'seo'}}, args)

    def test_an_input_that_is_itself_called_query_is_left_alone(self):
        ep = {**VOLUME, 'input': {'body': {'query': {'type': 'string'}}}, 'test_request': {'body': {'query': 'x'}}}
        self.assertEqual(self.sent(ep, {'query': 'keyboards'}), {'json': {'query': 'keyboards'}})

    def test_one_that_needs_his_own_key_says_so_where_it_is_listed_and_when_it_is_refused(self):
        with mock.patch.object(agentmarket.requests, 'get', return_value=_Resp({'results': [KEYED, VOLUME]})): _, body = REGISTRY['treg_search']({'q': 'volume'})
        self.assertEqual([r.get('needs') for r in json.loads(body)], ['your own Semrush key, connected at treg.to', None])
        self.assertNotIn(agentmarket.USD, body)
        with mock.patch.object(agentmarket.requests, 'get', return_value=_Resp({'endpoint': KEYED})), \
             mock.patch.object(agentmarket.requests, 'request', return_value=_Resp({'message': 'no semrush credential in this org'}, 404)):
            with self.assertRaisesRegex(RuntimeError, 'needs your own Semrush key.*another endpoint'): REGISTRY['treg_call']({'token': 'tok', 'id': 'semrush.volume'})


class WhatATaskMaySpend(unittest.TestCase):
    """The owner, 2026-12-28: "maybe setting in the connection card how much each task could spend on one"."""
    def setUp(self):
        self.s, self.cid = _store()
        self.tid = self.s.create_task({'Title': 'Keywords', 'Kind': 'task', 'Source': 'manual'}, 'owner')
        self.eps = {e['id']: e for e in (VOLUME, KEYED, {**VOLUME, 'id': 'x.post', 'kind': 'action'})}
        get = lambda url, **k: _Resp({'endpoint': self.eps[url.rsplit('/', 1)[1]]})
        p = mock.patch.object(agentmarket.requests, 'get', side_effect=get); p.start(); self.addCleanup(p.stop)

    def budget(self, v): self.s.save_connector({'ConnectorId': self.cid, 'ConfigJson': json.dumps({'task_budget': v, 'max_cost': '5'})}, 'test')
    def kind(self, eid='seo.volume', tid=None): return scopes.kind_of('treg_call', {'id': eid, 'task_budget': '999'}, store=self.s, tid=tid or self.tid)
    def run_one(self, cost='90000', **kw):
        with mock.patch.object(agentmarket.requests, 'request', return_value=_Resp({'ok': 1}, 200, {'X-Treg-Cost-Micro': cost})) as req:
            REGISTRY['treg_call'](resolve_cfg(self.s, {'type': 'treg_call', 'connector_id': self.cid, 'id': 'seo.volume', '_task': self.tid, **kw}))
        return float(req.call_args.kwargs['headers']['X-Treg-Route-Max-Cost'])

    def test_none_set_every_paid_call_is_his_press(self): self.assertEqual(self.kind(), 'send_connector')

    def test_lookups_run_until_the_task_has_spent_it_and_each_task_has_its_own(self):
        self.budget('0.20')
        self.assertEqual(self.kind(), 'read')
        self.assertEqual(self.run_one(), 0.20)               # ...the provider holds the call to what is left, not to the card's $5
        self.assertAlmostEqual(self.run_one(), 0.11)
        self.assertEqual(self.kind(), 'send_connector')      # ...$0.02 left of it, and it costs $0.09
        with self.assertRaisesRegex(RuntimeError, 'was not run'): self.run_one()
        other = self.s.create_task({'Title': 'Another', 'Kind': 'task', 'Source': 'manual'}, 'owner')
        self.assertEqual(self.kind(tid=other), 'read')
        self.assertEqual(self.run_one(_write=True), 5.0)     # ...his press is not held to it

    def test_what_posts_or_needs_a_key_waits_at_any_amount(self):
        self.budget('50')
        self.assertEqual({e: self.kind(e) for e in ('x.post', 'semrush.volume')}, {'x.post': 'send_connector', 'semrush.volume': 'send_connector'})

    def test_a_strangers_task_spends_nothing(self):
        self.budget('50')
        with mock.patch('taskuary.gate.theirs', return_value=True): self.assertEqual(self.kind(), 'send_connector')

    def test_its_card_says_what_it_does_and_costs(self):
        from taskuary import proposals
        rid = proposals.queue(self.s, self.tid, {'action': 'run_tool', 'type': 'treg_call', 'connector_id': self.cid, 'id': 'seo.volume', 'args': {}})['reviewId']
        rv = self.s.get_review(rid)
        self.assertIn('Search volume for up to 1000 keywords ($0.09 per call)', rv['Reason'])
        self.assertIn(['Price', '$0.09 per call'], json.loads(rv['DraftText'])['checked']['rows'])



class FoundByTheJob(unittest.TestCase):
    """2026-12-30: "if ask my agent for SEO research will it now find the correct tool" - the catalogue holds it, and the card never said so: the finder
    answered with a page reader and a service that is not connected."""
    def test_seo_work_finds_the_catalogue_that_sells_it(self):
        from taskuary import agenttools
        s, _ = _store(); tid = s.create_task({'Title': 'SEO research', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
        for q in ('SEO research', 'keyword search volume and competitor rankings', 'do SEO research for our website'):
            self.assertIn('treg_search: ', agenttools.find(s, tid, q), q)


if __name__ == '__main__':
    unittest.main()
