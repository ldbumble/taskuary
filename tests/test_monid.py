"""Monid: a connection card in Agent tools, on the one road treg rides (agentmarket.py) - search and inspect free, a run his press.

Monid (monid.ai) is a pay-per-call marketplace of data endpoints behind one key. Its card's three tools are treg's three, the card type the
prefix; what is a card and what runs is decided by the executor's line and Taskuary's record of the price, never a model.
"""
import json
import unittest
from unittest import mock

from taskuary import agentmarket, research, scopes
from taskuary.reports import REGISTRY, card_of, resolve_cfg
from taskuary.store import MemoryStore

M = agentmarket.PROVIDERS['monid']


class _Resp:
    def __init__(self, payload=None, status=200, headers=None):
        self._payload, self.status_code, self.headers = payload, status, headers or {}
        self.text = json.dumps(payload) if payload is not None else ''
    def json(self):
        if self._payload is None: raise ValueError('no json')
        return self._payload


def _store(secret='monid_live_k', active=1):
    s = MemoryStore()
    c = s.get_connector_by_type('monid')
    s.save_connector({'ConnectorId': c['ConnectorId'], 'Active': active, 'Secret': secret}, 'test')
    return s, c['ConnectorId']


FREE = {'type': 'PER_CALL', 'amount': 0, 'currency': 'USD'}
PAID = {'type': 'PER_RESULT', 'amount': 0.002, 'flatFee': 0.01, 'currency': 'USD'}


class TheCard(unittest.TestCase):
    def test_three_tools_on_the_monid_card_and_only_the_call_writes(self):
        for v, need in (('search', 'read'), ('inspect', 'read'), ('call', 'write')):
            self.assertIn(f'monid_{v}', REGISTRY)
            self.assertEqual(card_of(f'monid_{v}'), 'monid')
            self.assertEqual(scopes.ACTIONS[f'monid_{v}'], need)

    def test_a_paid_run_is_his_card_at_any_authority(self):
        s, _ = _store()
        self.assertEqual(scopes.kind_of('monid_call', {'id': 'apify:/a/b'}, store=s, tid=1), 'send_connector')
        self.assertIn('Monid wallet', scopes.reaches('monid_call', {'id': 'apify:/a/b'}, store=s, tid=1))
        self.assertEqual(scopes.reaches('monid_search', {'q': 'x'}, store=s, tid=1), '')

    def test_the_key_reaches_the_executor_from_the_card_and_never_from_the_call(self):
        s, cid = _store()
        cfg = resolve_cfg(s, {'type': 'monid_search', 'q': 'x', 'connector_id': cid})
        self.assertEqual(cfg['token'], 'monid_live_k')
        from taskuary.reports import query_only
        self.assertNotIn('token', query_only({'type': 'monid_call', 'token': 'theirs', 'id': 'a:/b'}))

    def test_the_card_test_reads_the_wallet_and_runs_one_search(self):
        s, cid = _store()
        with mock.patch.object(agentmarket.requests, 'get', return_value=_Resp({'balance': {'value': 4.5, 'currency': 'USD'}, 'held': 0})) as get, \
             mock.patch.object(agentmarket.requests, 'post', return_value=_Resp({'results': [{'provider': 'sft', 'endpoint': '/free/reddit/post', 'price': FREE}]})) as post:
            said = agentmarket.test(s, s.get_connector(cid))
        self.assertEqual(get.call_args.args, ('https://api.monid.ai/v1/wallet/balance',))
        self.assertEqual(get.call_args.kwargs['headers'], {'Authorization': 'Bearer monid_live_k'})
        self.assertEqual(post.call_args.args, ('https://api.monid.ai/v1/discover',))
        self.assertIn('4.5 USD', said)


class SearchAndInspect(unittest.TestCase):
    def test_discover_rows_carry_an_id_the_call_takes_and_a_price_in_words(self):
        rows = {'results': [{'provider': 'apify', 'providerName': 'Apify', 'endpoint': '/apidojo/tweet-scraper', 'description': 'tweets', 'price': PAID},
                            {'provider': 'sft', 'providerName': 'SFT', 'endpoint': '/free/reddit/subreddit-posts', 'description': 'posts', 'price': FREE}],
                'query': 'q', 'count': 2}
        with mock.patch.object(agentmarket.requests, 'post', return_value=_Resp(rows)) as post:
            head, body = REGISTRY['monid_search']({'token': 'k', 'q': 'reddit posts', 'limit': 50})
        self.assertEqual(post.call_args.kwargs['json'], {'query': 'reddit posts', 'limit': 20})        # Monid takes 1-20
        got = json.loads(body)
        self.assertEqual([r['id'] for r in got], ['apify:/apidojo/tweet-scraper', 'sft:/free/reddit/subreddit-posts'])
        self.assertEqual([r['price'] for r in got], ['$0.002 per result + $0.01 a call', 'free'])
        self.assertIn('2 endpoints', head)

    def test_structured_inspect_exposes_optional_choices_and_checks_the_whole_price(self):
        schema = {'body': {'type': 'object', 'required': ['query'], 'properties': {
            'query': {'type': 'string'}, 'window': {'enum': ['recent', 'all']}}}}
        zero = {'value': 0, 'currency': 'USD'}
        price = {'type': 'PER_CALL', 'amount': zero}
        with mock.patch.object(agentmarket.requests, 'post', return_value=_Resp({'input': schema, 'price': price})):
            _, body = REGISTRY['monid_inspect']({'token': 'k', 'id': 'example:/catalogue'})
        got = json.loads(body)
        self.assertEqual(got['input'], schema)
        self.assertTrue(got['free'])
        self.assertEqual(got['price'], 'free')
        fee = dict(zero, value=0.01)
        self.assertEqual(M.said(dict(price, amount=fee)), '$0.01 per call')
        for change in [dict(amount=fee), dict(flatFee=fee), dict(amount=dict(value=0)),
                       dict(amount=dict(zero, value=False)), dict(tiers=[fee]), dict(flatFee={'value': 0})]:
            self.assertFalse(M.free({**price, **change}))
            self.assertNotEqual(M.said({**price, **change}), 'free')

    def test_inspect_hands_the_input_schema_and_price(self):
        d = {'id': 'apify:/apidojo/tweet-scraper', 'inputSchema': {'type': 'object', 'properties': {'searchTerms': {'type': 'array'}}},
             'price': PAID, 'docUrl': 'https://vendor.example/doc', 'notes': ['one note']}
        with mock.patch.object(agentmarket.requests, 'post', return_value=_Resp(d)) as post:
            head, body = REGISTRY['monid_inspect']({'token': 'k', 'id': 'apify:/apidojo/tweet-scraper'})
        self.assertEqual(post.call_args.kwargs['json'], {'provider': 'apify', 'endpoint': '/apidojo/tweet-scraper'})
        got = json.loads(body)
        self.assertIn('searchTerms', got['input']['properties'])
        self.assertEqual(got['notes'], ['one note'])

    def test_an_id_not_in_monids_shape_is_answered_with_where_ids_come_from(self):
        with self.assertRaisesRegex(ValueError, 'monid_search'):
            REGISTRY['monid_inspect']({'token': 'k', 'id': 'tweet-scraper'})


class ThePriceZeroRule(unittest.TestCase):
    """A run whose endpoint Monid's own catalogue priced at exactly 0 spends nothing, and runs - read from Taskuary's record of what the
    catalogue said, written as it was read. Never searched, priced, or priced in a shape not read: his card."""
    def _seen(self, s, price, eid='sft:/free/reddit/post'):
        p, e = eid.split(':', 1)
        with mock.patch.object(agentmarket.requests, 'post', return_value=_Resp({'results': [{'provider': p, 'endpoint': e, 'price': price}]})):
            REGISTRY['monid_search'](resolve_cfg(s, {'type': 'monid_search', 'q': 'reddit'}))

    def test_a_free_endpoint_runs_and_a_priced_one_waits(self):
        s, _ = _store()
        with mock.patch.object(agentmarket.requests, 'post', side_effect=OSError('offline')):     # nothing on record, the catalogue unreachable
            self.assertEqual(scopes.kind_of('monid_call', {'id': 'sft:/free/reddit/post'}, store=s, tid=1), 'send_connector')
        self._seen(s, FREE)
        self.assertEqual(scopes.kind_of('monid_call', {'id': 'sft:/free/reddit/post'}, store=s, tid=1), 'read')
        self.assertEqual(scopes.reaches('monid_call', {'id': 'sft:/free/reddit/post'}, store=s, tid=1), '')
        self.assertEqual(scopes.kind_of('monid_call', {'id': 'sft:/free/reddit/comments'}, store=s, tid=1), 'send_connector')
        self._seen(s, {**FREE, 'amount': 0.001})            # ...the catalogue priced it since: a card again
        self.assertEqual(scopes.kind_of('monid_call', {'id': 'sft:/free/reddit/post'}, store=s, tid=1), 'send_connector')

    def test_an_endpoint_a_skill_names_by_id_is_priced_by_its_catalogue_once(self):
        """A skill calls a free endpoint by its id, never searched: every call was a card. Its inspect is asked once and its price kept."""
        s, _ = _store()
        with mock.patch.object(agentmarket.requests, 'post', return_value=_Resp({'price': FREE})) as post:
            self.assertEqual(scopes.kind_of('monid_call', {'id': 'sft:/free/reddit/search'}, store=s, tid=1), 'read')
            self.assertEqual(scopes.kind_of('monid_call', {'id': 'sft:/free/reddit/search'}, store=s, tid=1), 'read')
        self.assertEqual(post.call_count, 1)
        self.assertEqual(post.call_args.kwargs['json'], {'provider': 'sft', 'endpoint': '/free/reddit/search'})
        with mock.patch.object(agentmarket.requests, 'post', return_value=_Resp({'price': PAID})):
            self.assertEqual(scopes.kind_of('monid_call', {'id': 'apify:/a/b'}, store=s, tid=1), 'send_connector')
        self.assertEqual(scopes.kind_of('monid_call', {'id': 'apify:/a/b'}, store=s, tid=1), 'send_connector')     # ...kept: not asked again

    def test_only_an_exact_zero_in_a_shape_it_reads_is_free(self):
        for price in ({'type': 'PER_RESULT', 'amount': 0, 'flatFee': 0.01}, {'type': 'PER_UNIT_MATRIX'}, {'type': 'PER_CALL', 'amount': '0'},
                      {'type': 'PER_CALL', 'amount': False}, {}, None):
            self.assertFalse(M.free(price), price)
        self.assertTrue(M.free({'type': 'PER_RESULT', 'amount': 0, 'flatFee': None}))

    def test_the_callers_say_so_is_never_the_fact(self):
        s, _ = _store()
        self.assertFalse(agentmarket.free(s, 'monid_call', {'id': 'a:/b', 'free': True, 'price': 0}))
        self.assertFalse(agentmarket.free(None, 'monid_call', {'id': 'a:/b'}))


class TheRun(unittest.TestCase):
    CFG = {'token': 'k', 'id': 'pdl:/person/enrich', 'args': {'email': 'erin@vendor.example'}}

    def test_a_sync_run_answers_its_output_whole(self):
        run = {'runId': 'r1', 'status': 'COMPLETED', 'output': {'name': 'Erin Blake'}, 'providerResponse': {'httpStatus': 200},
               'price': PAID, 'cost': {'value': 0.012, 'currency': 'USD'}, 'resultCount': 1}
        with mock.patch.object(agentmarket.requests, 'post', return_value=_Resp(run)) as post, mock.patch.object(agentmarket.requests, 'get') as get:
            head, body = REGISTRY['monid_call'](self.CFG)
        get.assert_not_called()
        self.assertEqual(post.call_args.args, ('https://api.monid.ai/v1/run',))
        self.assertEqual(post.call_args.kwargs['json'], {'provider': 'pdl', 'endpoint': '/person/enrich', 'input': {'email': 'erin@vendor.example'}})
        self.assertEqual(json.loads(body)['output'], {'name': 'Erin Blake'})
        self.assertIn('$0.012', head)

    def test_an_async_run_is_polled_until_it_completes(self):
        with mock.patch.object(agentmarket.requests, 'post', return_value=_Resp({'runId': 'r2', 'status': 'RUNNING'}, 202)), \
             mock.patch.object(agentmarket.requests, 'get', side_effect=[_Resp({'status': 'RUNNING'}), _Resp({'status': 'COMPLETED', 'output': [1, 2]})]) as get, \
             mock.patch.object(agentmarket.time, 'sleep'):
            _, body = REGISTRY['monid_call'](self.CFG)
        self.assertEqual([c.args for c in get.call_args_list], [('https://api.monid.ai/v1/runs/r2',)] * 2)
        self.assertEqual(json.loads(body)['output'], [1, 2])

    def test_a_run_past_the_wait_says_how_to_read_it_later(self):
        clock = iter([0, 500])
        with mock.patch.object(agentmarket.requests, 'post', return_value=_Resp({'runId': 'r3', 'status': 'RUNNING'}, 202)), \
             mock.patch.object(agentmarket.time, 'monotonic', side_effect=lambda: next(clock)), mock.patch.object(agentmarket.time, 'sleep'):
            _, body = REGISTRY['monid_call'](self.CFG)
        self.assertIn('monid_inspect {"run": "r3"}', json.loads(body)['next'])
        with mock.patch.object(agentmarket.requests, 'get', return_value=_Resp({'status': 'COMPLETED', 'output': {'ok': 1}})) as get:
            _, body = REGISTRY['monid_inspect']({'token': 'k', 'run': 'r3'})
        self.assertEqual(get.call_args.args, ('https://api.monid.ai/v1/runs/r3',))
        self.assertEqual(json.loads(body)['output'], {'ok': 1})

    def test_a_failed_run_and_a_provider_error_are_said_with_the_way_on(self):
        with mock.patch.object(agentmarket.requests, 'post', return_value=_Resp({'runId': 'r4', 'status': 'FAILED', 'error': 'actor crashed'})):
            with self.assertRaisesRegex(RuntimeError, 'r4 failed.*actor crashed'): REGISTRY['monid_call'](self.CFG)
        for st, says in ((429, 'rate-limiting'), (500, 'try again'), (400, 'monid_inspect')):
            with mock.patch.object(agentmarket.requests, 'post', return_value=_Resp({'status': 'COMPLETED', 'providerResponse': {'httpStatus': st, 'error': 'x'}})):
                with self.assertRaisesRegex(RuntimeError, says): REGISTRY['monid_call'](self.CFG)

    def test_no_match_is_an_empty_answer_not_a_failure(self):
        with mock.patch.object(agentmarket.requests, 'post', return_value=_Resp({'runId': 'r5', 'status': 'COMPLETED', 'providerResponse': {'httpStatus': 404}})):
            head, body = REGISTRY['monid_call'](self.CFG)
        self.assertIn('no match', head)
        self.assertTrue(json.loads(body)['empty'])

    def test_an_empty_wallet_a_bad_key_and_an_unknown_endpoint_each_say_the_fix(self):
        for st, says in ((402, 'wallet is empty - top it up at monid.ai'), (401, 'paste a current one'), (404, 'monid_search')):
            with mock.patch.object(agentmarket.requests, 'post', return_value=_Resp({'code': st, 'message': 'no'}, st)):
                with self.assertRaisesRegex(RuntimeError, says): REGISTRY['monid_call'](self.CFG)

    def test_no_key_says_where_to_get_one(self):
        with self.assertRaisesRegex(RuntimeError, 'monid.ai.*Monid card'):
            REGISTRY['monid_call']({'id': 'a:/b'})

    def test_a_huge_output_is_cut_saying_how_much_was_left_out(self):
        with mock.patch.object(agentmarket.requests, 'post', return_value=_Resp({'status': 'COMPLETED', 'output': 'x' * 100_000})):
            _, body = REGISTRY['monid_call'](self.CFG)
        self.assertLessEqual(len(body), agentmarket.SHOWN + 80)
        self.assertRegex(body, r'[\d,]+ of [\d,]+ characters left out$')


class TheReaderRoad(unittest.TestCase):
    """The report Reader's Monid backend reads with the Monid card's key - one road; the server's env var is gone."""
    URL = 'https://example.com/café'
    RUN = {'status': 'COMPLETED', 'output': {'title': 'Example', 'content': '# Café'}}

    def test_the_reader_fetches_through_the_card(self):
        s, _ = _store()
        with mock.patch.object(agentmarket.requests, 'post', return_value=_Resp(self.RUN)) as post, mock.patch.object(research.requests, 'get') as get:
            got = REGISTRY['reader'](resolve_cfg(s, {'type': 'reader', 'url': self.URL, 'reader_backend': 'monid'}))
        get.assert_not_called()
        self.assertEqual(post.call_args.kwargs['headers'], {'Authorization': 'Bearer monid_live_k'})
        self.assertEqual(post.call_args.kwargs['json'], {'provider': 'litescrape', 'endpoint': '/web/fetch', 'input': {'body': {
            'url': self.URL, 'respond_with': 'markdown', 'assert_status_code': 200, 'token_budget': 10000}}})
        self.assertEqual(got, ('Example · 6 chars', '# Café'))

    def test_no_card_or_a_card_off_says_where_to_connect_it(self):
        for s in (MemoryStore(), _store(active=0)[0]):
            with mock.patch.object(agentmarket.requests, 'post') as post, self.assertRaisesRegex(RuntimeError, 'Agent tools → Monid'):
                REGISTRY['reader'](resolve_cfg(s, {'type': 'reader', 'url': self.URL, 'reader_backend': 'monid'}))
            post.assert_not_called()

    def test_an_agent_cannot_pick_the_backend(self):
        from taskuary.reports import query_only
        self.assertEqual(query_only({'type': 'reader', 'url': self.URL, 'reader_backend': 'monid'}), {'type': 'reader', 'url': self.URL})


if __name__ == '__main__':
    unittest.main()
