"""A VENDOR'S REST API, READ WITH A KEY (apireads.py, the owner 2026-11-08): every row of apireads.json is a working card whose Test makes
its one cheap GET - each fed the answer its vendor's docs show - and nothing but a GET under its own base is ever sent. Nothing is reached."""
import json, re, unittest
from unittest import mock

from taskuary import apireads, channels, connectorcatalog, devtools, inboxes, reports, scopes
from taskuary.store import MemoryStore

# the probe's answer, shaped as each vendor documents it (not live captures)
DOC = {'vercel_api': {'projects': [{'id': 'prj_example', 'name': 'northwind'}]},
       'digitalocean': {'account': {'email': 'alex@northwind.example', 'status': 'active'}},
       'terraform_cloud': {'data': {'id': 'user-1', 'type': 'users', 'attributes': {'username': 'alex'}}},
       'better_stack': {'data': [{'id': '1', 'type': 'monitor', 'attributes': {'url': 'https://northwind.example'}}], 'pagination': {'next': None}},
       'circleci': {'id': 'u1', 'login': 'alex', 'name': 'Alex Doyle'},
       'buildkite': {'uuid': 't1', 'scopes': ['read_builds'], 'user': {'name': 'Alex Doyle', 'email': 'alex@northwind.example'}},
       'coda': {'name': 'Alex Doyle', 'loginId': 'alex@northwind.example', 'type': 'user'},
       'intrinio': {'id': 'com_1', 'ticker': 'AAPL', 'name': 'Apple Inc', 'cik': '0000320193'},
       'benzinga': [{'id': 1, 'title': 'A headline', 'created': 'Mon, 09 Nov 2026 10:00:00 -0400', 'stocks': [{'name': 'AAPL'}]}],
       'tradier': {'profile': {'id': 'id-1', 'name': 'Alex Doyle', 'account': {'account_number': 'VA000001'}}},
       'diffbot': {'name': 'Alex Doyle', 'plan': 'free', 'planCredits': 10000, 'status': 'active', 'usage': []},
       'jenkins': {'_class': 'hudson.model.Hudson', 'jobs': [{'name': 'ledger-build', 'color': 'blue'}]},
       'sonarqube': {'valid': True},
       'greptile': {'items': [{'id': '104829', 'name': 'northwind/ledger'}], 'nextCursor': None},
       'elastic': {'name': 'node-1', 'cluster_name': 'northwind', 'version': {'number': '9.1.0'}, 'tagline': 'You Know, for Search'},
       'splunk': {'links': {}, 'origin': 'https://splunk.example.com:8089/services/server/info', 'entry': [{'name': 'server-info'}], 'paging': {}},
       'dynatrace': {'totalCount': 1, 'pageSize': 1, 'types': [{'type': 'HOST', 'displayName': 'Host'}]},
       'kubernetes': {'major': '1', 'minor': '34', 'gitVersion': 'v1.34.0'},
       'mercury': {'accounts': [{'id': 'acc-1', 'name': 'Northwind Checking', 'availableBalance': 1200.5, 'kind': 'checking'}]},
       'lattice': {'id': 'u-1', 'name': 'Alex Doyle', 'email': 'alex@northwind.example', 'object': 'user'},
       'google_drive': {'user': {'displayName': 'Alex Doyle', 'emailAddress': 'alex@northwind.example'}},
       'onedrive': {'id': 'd1', 'driveType': 'business', 'owner': {'user': {'displayName': 'Alex Doyle'}}},
       'office365_files': {'value': [{'id': 'f1', 'name': 'Q3 plan.xlsx'}]},
       # the cards that sign in by OAuth (oauth.py) and the ones that bring work in (inboxes.py, tested there): their probe's answer
       'box': {'type': 'user', 'id': '11', 'name': 'Alex Doyle', 'login': 'alex@northwind.example'},
       'zoom': {'id': 'z1', 'email': 'alex@northwind.example', 'account_id': 'a1'},
       'zoom_chat': {'id': 'z1', 'email': 'alex@northwind.example', 'account_id': 'a1'},
       'webex': {'id': 'p1', 'orgId': 'o1', 'displayName': 'Alex Doyle'}, 'threads': {'id': 't1', 'username': 'alexdoyle'},
       'hubspot': {'results': [{'id': '77', 'email': 'alex@northwind.example'}]}, 'salesforce': {'user_id': '005000000000001AAA'},
       'freshbooks': {'response': {'id': 1, 'email': 'alex@northwind.example', 'first_name': 'Alex', 'business_memberships': [{'business': {'account_id': 'AbC1'}}]}},
       'docusign': {'folders': [{'folderId': 'f1', 'name': 'Inbox'}]}, 'basecamp_todos': {'id': 10, 'name': 'Alex Doyle'},
       'mailgun': {'items': [{'name': 'mg.northwind.example'}]}, 'sendgrid': {'scopes': ['mail.send']},
       'line': {'userId': 'U1', 'basicId': '@northwind', 'displayName': 'Northwind'}, 'substack': [],
       'gohighlevel': {'pipelines': [{'id': 'pipe-1', 'name': 'Sales', 'stages': [{'id': 'stage-1', 'name': 'New lead'}]}]},
       'pipedrive': {'success': True, 'data': {'id': 1, 'name': 'Alex Doyle', 'email': 'alex@northwind.example', 'company_name': 'Northwind'}},
       'copper': {'id': 1, 'name': 'Northwind'},
       'toggl': {'id': 1, 'email': 'alex@northwind.example', 'fullname': 'Alex Doyle', 'default_workspace_id': 7},
       'harvest': {'id': 1, 'first_name': 'Alex', 'last_name': 'Doyle', 'email': 'alex@northwind.example', 'is_active': True},
       'make': {'organizations': [{'id': 3, 'name': 'Northwind', 'zone': 'eu1.make.com', 'teams': [{'id': 7, 'name': 'Finance'}]}]},
       'clockify': {'id': 'u1', 'email': 'alex@northwind.example', 'name': 'Alex Doyle', 'activeWorkspace': 'w1'},
       'google_analytics': {'name': 'properties/1/metadata', 'dimensions': [{'apiName': 'date'}], 'metrics': [{'apiName': 'activeUsers'}]},
       'ahrefs': {'domain_rating': {'domain_rating': 42, 'license': 'https://ahrefs.com/legal/domain-rating-license'}},
       'search_console': {'siteEntry': [{'siteUrl': 'https://northwind.example/', 'permissionLevel': 'siteOwner'}]},
       'google_ads': {'resourceNames': ['customers/1234567890']},
       'meta_ads': {'data': [{'name': 'Northwind', 'account_status': 1, 'currency': 'USD', 'id': 'act_1'}], 'paging': {}},
       'segment': {'data': {'workspace': {'id': 'w1', 'slug': 'northwind', 'name': 'Northwind'}}},
       'looker': {'id': '1', 'display_name': 'Alex Doyle', 'email': 'alex@northwind.example'},
       'tableau': {'site': {'id': 'site-1', 'name': 'Northwind', 'contentUrl': 'northwind'}},
       'powerbi': {'@odata.context': 'https://api.powerbi.com/v1.0/myorg/$metadata#groups', 'value': [{'id': 'g1', 'name': 'Finance'}]},
       'metabase': {'id': 1, 'common_name': 'Alex Doyle', 'email': 'alex@northwind.example'},
       'databricks': {'id': '1', 'userName': 'alex@northwind.example', 'displayName': 'Alex Doyle'},
       'dbt_cloud': {'data': [{'id': 1, 'name': 'Northwind'}], 'status': {'code': 200, 'is_success': True}},
       'fivetran': {'code': 'Success', 'data': {'account_id': 'a1', 'account_name': 'Northwind', 'user_id': 'u1'}},
       'ebay': {'href': 'https://api.ebay.com/sell/fulfillment/v1/order?limit=1&offset=0', 'total': 1, 'orders': [{'orderId': '01-1', 'orderFulfillmentStatus': 'NOT_STARTED'}]},
       'etsy': {'application_id': 1234},
       'woocommerce': [{'id': 727, 'status': 'processing', 'total': '29.35'}],
       'bigcommerce': {'id': 'abc123', 'domain': 'northwind.example', 'name': 'Northwind Goods'},
       'paddle': {'data': [{'event_type_id': 1, 'name': 'transaction.completed'}], 'meta': {'request_id': 'r1'}},
       'chargebee': {'list': [{'subscription': {'id': 's1', 'status': 'active'}}], 'next_offset': None},
       'recurly': {'object': 'list', 'has_more': False, 'data': [{'id': 'site1', 'object': 'site', 'subdomain': 'northwind'}]},
       'zuora': {'products': [{'id': 'p1', 'name': 'Northwind Plan'}], 'success': True},
       'toast': {'guid': 'f1', 'general': {'name': 'Northwind Cafe', 'timeZone': 'America/New_York'}},
       'clover': {'elements': [{'id': 'o1', 'state': 'open', 'total': 1250}], 'href': 'https://api.clover.com/v3/merchants/f1/orders'},
       'instagram': {'username': 'northwind', 'media_count': 12, 'id': 'f1'},
       'facebook_pages': {'name': 'Northwind', 'followers_count': 120, 'id': 'f1'},
       'tiktok': {'data': {'user': {'open_id': 'o1', 'display_name': 'Northwind', 'follower_count': 10}}, 'error': {'code': 'ok', 'message': ''}},
       'x': {'data': {'id': '2244994945', 'name': 'Northwind', 'username': 'f1'}},
       'wordpress': {'id': 1, 'name': 'Alex Doyle', 'capabilities': {'moderate_comments': True}},
       'ghost': {'site': {'title': 'Northwind Notes', 'url': 'https://northwind.example/', 'version': '5.0'}},
       'mailchimp': {'health_status': "Everything's Chimpy!"},
       'kit': {'user': {'email': 'alex@northwind.example'}, 'account': {'name': 'Northwind', 'plan_type': 'creator'}},
       'vimeo': {'uri': '/users/1', 'name': 'Northwind', 'link': 'https://vimeo.com/northwind'},
       'gong': {'requestId': 'r1', 'records': {'totalRecords': 1}, 'users': [{'id': '1', 'emailAddress': 'alex@northwind.example'}]},
       'veeva': {'responseStatus': 'SUCCESS', 'users': [{'user': {'id': 1, 'user_name__v': 'api@northwind.example'}}]},
       # the connector batch of 2026-12-02, each its probe's answer as the vendor documents it
       'euka': {'keyId': 'k1', 'ownerManagerId': 'm1', 'name': 'Northwind reports', 'brandAccessMode': 'all', 'brandIds': []},
       'merchant_center': {'accounts': [{'name': 'accounts/123', 'accountId': '123', 'accountName': 'Northwind Goods', 'timeZone': {'id': 'America/New_York'}}]},
       'bing_webmaster': {'d': [{'__type': 'Site:#Microsoft.Bing.Webmaster.Api', 'IsVerified': True, 'Url': 'https://northwind.example/'}]},
       'fathom': {'items': [{'name': 'Northwind', 'created_at': '2026-11-02T10:00:00Z'}], 'limit': 10, 'next_cursor': None},
       'textline': {'organization': {'name': 'Northwind'}, 'groups': [{'uuid': 'g1', 'name': 'Support'}], 'users': [{'name': 'Erin Blake'}]},
       'sweepwidget': {'data': [{'competition_id': '1', 'title': 'Northwind spring giveaway', 'start_time': '2026-11-01 00:00:00'}]},
       'square': {'locations': [{'id': 'L1', 'name': 'Northwind Cafe', 'status': 'ACTIVE', 'currency': 'USD'}]},
       'shopify': {'shop': {'id': 1, 'name': 'Northwind Goods', 'myshopify_domain': 'northwind.myshopify.com'}},
       'notion': {'object': 'user', 'id': 'u1', 'name': 'Northwind reader', 'type': 'bot', 'bot': {'workspace_name': 'Northwind'}}}
# a vendor that swaps the card's credentials for a bearer first answers its sign-in like this (each vendor's documented shape)
TOKENS = {'ups': {'token_type': 'Bearer', 'access_token': 'ups-tok', 'expires_in': '14399', 'status': 'approved'},
          'fedex': {'access_token': 'fx-tok', 'token_type': 'bearer', 'expires_in': 3599, 'scope': 'CXS'},
          'usps': {'access_token': 'usps-tok', 'token_type': 'Bearer', 'expires_in': 28799},
          'looker': {'access_token': 'lk-tok', 'token_type': 'Bearer', 'expires_in': 3600},
          'zuora': {'access_token': 'zu-tok', 'token_type': 'bearer', 'expires_in': 3599, 'scope': 'entity.1 platform.write', 'jti': 'j1'},
          'toast': {'token': {'tokenType': 'Bearer', 'accessToken': 'toast-tok', 'expiresIn': 86400}, 'status': 'SUCCESS'},
          'veeva': {'responseStatus': 'SUCCESS', 'sessionId': 'veeva-sess', 'userId': 1, 'vaultId': 2},
          'tableau': {'credentials': {'token': 'tab-tok', 'site': {'id': 'site-1', 'contentUrl': 'f1'}, 'user': {'id': 'u1'}}},
          'centralreach': {'access_token': 'cr-jwt', 'token_type': 'Bearer', 'expires_in': 3600}}
KEYS = {'ghost': '6489a1b2:0a1b2c3d4e5f'}         # a key with a shape of its own; every other card's key is key-1


def resp(j, code=200):
    r = mock.Mock(); r.status_code, r.text = code, json.dumps(j); r.json.return_value = j
    return r


def card(s, t, key='key-1', **cfg):
    c = s.get_connector_by_type(t)
    s.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 1, 'ConfigJson': json.dumps(cfg), **({'Secret': key} if key else {})}, 't')
    return c['ConnectorId']


class EveryRowIsAWorkingCard(unittest.TestCase):
    def test_the_table_and_the_catalogue_agree(self):
        from tests.test_apireads_signed import DOC as SIGNED       # the rows whose key is swapped, signed or rides in a body
        self.assertEqual(set(DOC) | set(SIGNED), {t for t, r in apireads.table().items() if r['probe']})
        for t, r in apireads.table().items():
            c = connectorcatalog.by_type(t)
            self.assertTrue(c and c['planned'] is False, t)
            self.assertTrue(r['docs'].startswith('https://') and (r['probe'] or r['example']).startswith('/'), t)
            self.assertTrue(r['probe'] or r.get('token'), t)                 # no cheap read: its Test is the sign-in
            self.assertTrue(r.get('base', 'https://').startswith('https://'), t)
            self.assertEqual((reports.card_of(f'{t}_read'), scopes.needs(f'{t}_read')), (t, 'read'), t)
            self.assertEqual(set(TOKENS) & {t}, {t} if r.get('token') else set(), t)

    def test_each_cards_test_makes_its_probe_with_the_key_where_the_vendor_wants_it(self):
        from taskuary import net
        s = MemoryStore()
        from taskuary import inboxes
        from tests.test_apireads_signed import DOC as SIGNED
        for t, r in apireads.table().items():
            if t in inboxes.TYPES or t in SIGNED or t in devtools.TESTS: continue  # a card that brings work in tests through its source; a signed one in test_apireads_signed
            cfg = {'host': 'https://ci.northwind.example', 'user': 'alex', **{n: 'f1' for _, n in r.get('fields') or []}}
            cid, key = card(s, t, KEYS.get(t, 'key-1'), **cfg), KEYS.get(t, 'key-1')
            net._TOKENS.clear()
            with mock.patch.object(apireads.requests, 'get', return_value=resp(DOC.get(t))) as g, \
                    mock.patch.object(apireads.requests, 'post', return_value=resp(TOKENS.get(t))) as p, \
                    mock.patch('taskuary.oauth.access', return_value='oa-tok'), \
                    mock.patch('taskuary.sheets._token', return_value='g-tok'), mock.patch('taskuary.sheets.google_sheets_connection', return_value={}), \
                    mock.patch('taskuary.outbound._graph_token', return_value='ms-tok'):
                out = channels.test_connector(s, cid)
            self.assertTrue(out['ok'], (t, out))
            if t in inboxes.TYPES: continue                                  # a source too: its Test is the source's (test_read_sources)
            if r.get('token'):
                self.assertEqual(p.call_count, 1, t); self.assertFalse(p.call_args.kwargs['allow_redirects'], t)
                if r['token']['url'].startswith('https://'): self.assertEqual(p.call_args.args[0], r['token']['url'], t)
            else: self.assertFalse(p.called, t)
            if not r['probe']: self.assertFalse(g.called, t); continue
            tok = apireads._dig(TOKENS[t], r['token'].get('take') or 'access_token') if r.get('token') else key
            vars_ = {k: apireads._dig(TOKENS[t], v) for k, v in (r.get('token') or {}).get('vars', {}).items()}
            url, kw = g.call_args.args[0], g.call_args.kwargs
            probe = r.get('connect_probe') or r['probe']
            self.assertEqual(url, apireads.base_of(t, cfg, key) + probe.format(**{**(r.get('defaults') or {}), **cfg, **vars_}), t)
            self.assertFalse(kw['allow_redirects'])
            h, q = kw['headers'], kw['params']
            want = {'query': lambda: q[r['param']] == tok, 'basic': lambda: h['Authorization'].startswith('Basic '),
                    'google': lambda: h['Authorization'] == 'Bearer g-tok', 'graph': lambda: h['Authorization'] == 'Bearer ms-tok',
                    'powerbi': lambda: h['Authorization'] == 'Bearer ms-tok', 'oauth': lambda: h['Authorization'] == 'Bearer oa-tok', 'ghost': lambda: h['Authorization'].startswith('Ghost ')}.get(r['auth'])
            self.assertTrue(want() if want else h[r.get('header') or 'Authorization'] == (r.get('format') or 'Bearer {key}').format(key=tok), (t, h, q))

    def test_the_documented_shapes_the_owner_relies_on(self):
        with mock.patch.object(apireads.requests, 'get', return_value=resp(DOC['circleci'])) as g:
            apireads.runner('circleci')({'api_key': 'cc'})
        self.assertEqual(g.call_args.kwargs['headers']['Circle-Token'], 'cc')
        with mock.patch.object(apireads.requests, 'get', return_value=resp(DOC['elastic'])) as g:
            apireads.runner('elastic')({'api_key': 'ZW5j', 'host': 'es.northwind.example:9243'})
        self.assertEqual((g.call_args.args[0], g.call_args.kwargs['headers']['Authorization']), ('https://es.northwind.example:9243/', 'ApiKey ZW5j'))
        with mock.patch.object(apireads.requests, 'get', return_value=resp([{'title': 'x'}])):
            self.assertEqual(apireads.runner('benzinga')({'api_key': 'b', 'path': '/news?tickers=AAPL'})[0], 'Benzinga: 1 items')
        # Substack has no API: its public feed, read as posts rather than markup
        rss = mock.Mock(status_code=200, text='<?xml version="1.0"?><rss><channel><title>Notes</title><item><title><![CDATA[On ledgers]]></title>'
                                              '<link>https://northwind.substack.com/p/on-ledgers</link><pubDate>Mon, 02 Nov 2026 10:00:00 GMT</pubDate></item></channel></rss>')
        rss.json.side_effect = ValueError
        with mock.patch.object(apireads.requests, 'get', return_value=rss) as g:
            head, body = apireads.runner('substack')({'host': 'northwind.substack.com'})
        self.assertEqual((g.call_args.args[0], head), ('https://northwind.substack.com/feed', 'Substack: 1 items'))
        self.assertEqual(json.loads(body.splitlines()[0])['link'], 'https://northwind.substack.com/p/on-ledgers')


class OnlyReads(unittest.TestCase):
    def test_the_path_cannot_leave_the_base(self):
        for bad in ('https://evil.example/x', '//evil.example', 'v2/droplets', '/../x', '/x@evil.example', '/a\\b'):
            with self.subTest(bad=bad), self.assertRaises(ValueError): apireads._path(bad)

    def test_no_verb_but_get_and_a_listed_post_exists_and_a_missing_key_or_address_says_so(self):
        src = open(apireads.__file__, encoding='utf-8').read()
        self.assertNotRegex(src, r'requests\.(put|patch|delete|request)\(')          # a POST only to a row's `post` paths: test_apireads_signed
        with self.assertRaisesRegex(RuntimeError, 'no Tradier key'): apireads.runner('tradier')({})
        with self.assertRaisesRegex(RuntimeError, 'Jenkins needs its address'): apireads.runner('jenkins')({'api_key': 'k'})
        self.assertEqual(apireads.base_of('sonarqube', {}), 'https://sonarcloud.io')
        with mock.patch.object(apireads.requests, 'get', return_value=resp({'message': 'Unauthorized'}, 401)), \
                self.assertRaisesRegex(RuntimeError, 'DigitalOcean answered 401 - the key was refused'):
            apireads.runner('digitalocean')({'api_key': 'bad'})


class DynamoDBReads(unittest.TestCase):
    def test_lists_scans_and_gets_and_its_test_lists_tables(self):
        from taskuary import aws
        db = mock.Mock()
        db.list_tables.return_value = {'TableNames': ['orders', 'vendors']}
        db.scan.return_value = {'Items': [{'id': {'S': 'o-1'}}], 'Count': 1, 'ScannedCount': 1}
        db.get_item.return_value = {'Item': {'id': {'S': 'o-1'}, 'total': {'N': '42'}}}
        with mock.patch.object(aws, 'client', return_value=db):
            self.assertIn('2', aws.run_dynamodb({})[0])
            self.assertIn('o-1', aws.run_dynamodb({'table': 'orders'})[1])
            self.assertIn('1 item', aws.run_dynamodb({'table': 'orders', 'key': {'id': {'S': 'o-1'}}})[0])
            s = MemoryStore(); out = channels.test_connector(s, card(s, 'dynamodb', 'sk', access_key_id='AKIA', region='us-east-1'))
        self.assertTrue(out['ok'], out)
        self.assertFalse({'put_item', 'update_item', 'delete_item'} & {c[0] for c in db.method_calls})
        self.assertEqual((reports.card_of('dynamodb'), scopes.needs('dynamodb')), ('dynamodb', 'read'))


class TheNewerShapes(unittest.TestCase):
    "Fields on the card in the URL and headers, a POST only where the vendor reads that way, and a sign-in minted once."
    def setUp(self):
        from taskuary import net
        net._TOKENS.clear()

    def test_workflow_listing_preserves_location_and_only_retries_missing_routes(self):
        cfg = {'location_id': 'loc1'}
        with mock.patch.object(apireads.requests, 'get', side_effect=[resp({}, 404), resp({'workflows': []})]) as get:
            self.assertEqual(apireads.get('gohighlevel', cfg, 'k', '/workflows'), {'workflows': []})
            self.assertEqual([c.kwargs['headers']['Version'] for c in get.call_args_list], ['2021-07-28', 'v4'])
            for c in get.call_args_list: self.assertEqual(c.kwargs['params'], {'locationId': 'loc1'})
        for code in (401, 403, 429):
            with mock.patch.object(apireads.requests, 'get', return_value=resp({}, code)) as get:
                with self.assertRaises(RuntimeError): apireads.get('gohighlevel', cfg, 'k', '/workflows')
                get.assert_called_once()
        with mock.patch.object(apireads.requests, 'get', return_value=resp({}, 404)) as get:
            with self.assertRaisesRegex(RuntimeError, 'workflows.readonly'):
                apireads.get('gohighlevel', cfg, 'k', '/workflows')
            self.assertEqual(get.call_count, 2)

    def test_gohighlevel_uses_the_cards_subaccount_for_pipeline_and_search_reads(self):
        run = apireads.runner('gohighlevel')
        cfg = {'api_key': 'key-1', 'location_id': 'loc1'}
        with mock.patch.object(apireads.requests, 'get', return_value=resp(DOC['gohighlevel'])) as get:
            self.assertEqual(run(cfg)[0], 'GoHighLevel: 1 items')
            self.assertEqual(get.call_args.args[0], 'https://services.leadconnectorhq.com/opportunities/pipelines?locationId=loc1')
            headers = get.call_args.kwargs['headers']
            self.assertEqual((headers['Authorization'], headers['Version']), ('Bearer key-1', 'v3'))
            self.assertNotIn('locationId', get.call_args.kwargs['params'])
            run({**cfg, 'path': '/workflows'})
            self.assertEqual(get.call_args.kwargs['params'], {'locationId': 'loc1'})
            run({**cfg, 'path': '/opportunities/search?status=open'})
            self.assertEqual(get.call_args.kwargs['params'], {'locationId': 'loc1'})
        with mock.patch.object(apireads.requests, 'post', return_value=resp({'contacts': []})) as post:
            run({**cfg, 'path': '/contacts/search', 'body': {'query': 'Alex'}})
            self.assertEqual(post.call_args.kwargs['json'], {'query': 'Alex', 'locationId': 'loc1', 'pageLimit': 20, 'page': 1})
            run({**cfg, 'path': '/contacts/search', 'body': {'searchAfter': [123, 'abc'], 'pageLimit': 10}})
            self.assertNotIn('page', post.call_args.kwargs['json'])
            self.assertEqual(post.call_args.kwargs['json']['pageLimit'], 10)

    def test_gohighlevel_report_uses_the_selected_cards_location_and_token_together(self):
        store = MemoryStore()
        cid = card(store, 'gohighlevel', location_id='loc1')
        cfg = reports.resolve_cfg(store, {'type': 'gohighlevel_read', 'connector_id': cid,
                                          'location_id': 'other', 'api_key': 'other', 'path': '/opportunities/search'})
        self.assertEqual((cfg['location_id'], cfg['api_key'], cfg['path']), ('loc1', 'key-1', '/opportunities/search'))
        write = reports.resolve_cfg(store, {'type': 'gohighlevel_write', 'connector_id': cid, 'location_id': 'other', 'api_key': 'other'})
        self.assertEqual((write['location_id'], write['api_key']), ('loc1', 'key-1'))

    def test_gohighlevel_rejects_writes_and_wrong_locations_before_sending(self):
        run = apireads.runner('gohighlevel')
        with mock.patch.object(apireads.requests, 'get') as get, mock.patch.object(apireads.requests, 'post') as post:
            with self.assertRaisesRegex(RuntimeError, 'location id'): run({'api_key': 'key-1'})
            for request in ({'path': '/contacts/', 'body': {'name': 'Alex'}},
                            {'path': '/contacts/search', 'body': {'locationId': 'other'}},
                            {'path': '/opportunities/search?locationId=other'},
                            {'path': '/opportunities/pipelines', 'params': {'locationId': 'other'}}):
                with self.subTest(request=request), self.assertRaises(apireads.NotARead):
                    run({'api_key': 'key-1', 'location_id': 'loc1', **request})
            get.assert_not_called()
            post.assert_not_called()

    def test_copper_reads_by_search_at_its_allowlisted_paths_only(self):
        cfg = {'api_key': 'cp', 'user': 'alex@northwind.example', 'path': '/opportunities/search', 'body': {'page_size': 5}}
        with mock.patch.object(apireads.requests, 'post', return_value=resp([{'id': 1, 'name': 'Renewal'}])) as p:
            self.assertEqual(apireads.runner('copper')(cfg)[0], 'Copper: 1 items')
        h = p.call_args.kwargs['headers']
        self.assertEqual((p.call_args.args[0], p.call_args.kwargs['json']), ('https://api.copper.com/developer_api/v1/opportunities/search', {'page_size': 5}))
        self.assertEqual((h['X-PW-AccessToken'], h['X-PW-UserEmail'], h['X-PW-Application']), ('cp', 'alex@northwind.example', 'developer_api'))
        for bad in ('/people/1', '/opportunities/search/../x', '/webhooks'):
            with self.subTest(bad=bad), self.assertRaises(ValueError): apireads.runner('copper')({**cfg, 'path': bad})
        with self.assertRaisesRegex(ValueError, 'read by GET only'): apireads.runner('pipedrive')({'api_key': 'k', 'path': '/deals', 'body': {}})
        with self.assertRaisesRegex(RuntimeError, 'Copper needs its user'): apireads.runner('copper')({'api_key': 'cp'})

    def test_a_sign_in_is_minted_once_and_rides_as_the_bearer(self):
        cfg = {'api_key': 'sec', 'client_id': 'cid', 'path': '/api/track/v1/details/1Z999AA10123456784'}
        track = {'trackResponse': {'shipment': [{'package': [{'trackingNumber': '1Z999AA10123456784', 'currentStatus': {'description': 'Delivered'}}]}]}}
        with mock.patch.object(apireads.requests, 'post', return_value=resp(TOKENS['ups'])) as p,                 mock.patch.object(apireads.requests, 'get', return_value=resp(track)) as g:
            apireads.runner('ups')(cfg); apireads.runner('ups')(cfg)
        self.assertEqual(p.call_count, 1)
        self.assertEqual((p.call_args.kwargs['auth'], p.call_args.kwargs['data']), (('cid', 'sec'), {'grant_type': 'client_credentials'}))
        self.assertEqual(g.call_args.kwargs['headers']['Authorization'], 'Bearer ups-tok')
        self.assertEqual(g.call_args.kwargs['headers']['transactionSrc'], 'taskuary')
        with mock.patch.object(apireads.requests, 'post', return_value=resp({'errors': [{'code': 'NOT.AUTHORIZED.ERROR'}]}, 401)),                 self.assertRaisesRegex(RuntimeError, 'FedEx refused the sign-in'):
            apireads.runner('fedex')({'api_key': 'bad', 'client_id': 'c', 'path': '/track/v1/trackingnumbers', 'body': {}})
        with self.assertRaisesRegex(RuntimeError, 'USPS needs a path'): apireads.runner('usps')({'api_key': 's', 'client_id': 'c'})

    def test_a_card_field_inside_a_url_is_a_name_never_a_path(self):
        for bad in ('../evil', 'a/b', 'evil.example/x?'):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, 'plain name'):
                apireads._names('/a/{shop}', apireads.Fields('pipedrive', {'shop': bad}))
        self.assertEqual(apireads._names('/a/{shop}', apireads.Fields('pipedrive', {'shop': 'abc-1'})), '/a/abc-1')

    def test_tableau_signs_in_with_a_personal_token_and_fills_its_site_id(self):
        cfg = {'api_key': 'pat-secret', 'pat_name': 'taskuary', 'host': 'tableau.northwind.example', 'path': '/sites/{site_id}/workbooks'}
        with mock.patch.object(apireads.requests, 'post', return_value=resp(TOKENS['tableau'])) as p,                 mock.patch.object(apireads.requests, 'get', return_value=resp({'workbooks': {'workbook': []}})) as g:
            apireads.runner('tableau')(cfg)
        self.assertEqual(p.call_args.args[0], 'https://tableau.northwind.example/api/3.22/auth/signin')
        self.assertEqual(p.call_args.kwargs['json'], {'credentials': {'personalAccessTokenName': 'taskuary', 'personalAccessTokenSecret': 'pat-secret',
                                                                      'site': {'contentUrl': ''}}})
        self.assertEqual((g.call_args.args[0], g.call_args.kwargs['headers']['X-Tableau-Auth']),
                         ('https://tableau.northwind.example/api/3.22/sites/site-1/workbooks', 'tab-tok'))

    def test_the_app_sign_ins_carry_google_ads_developer_token_and_power_bi_scope(self):
        s = MemoryStore()
        with mock.patch('taskuary.sheets._token', return_value='g-tok'), mock.patch('taskuary.sheets.google_sheets_connection', return_value={}),                 mock.patch.object(apireads.requests, 'post', return_value=resp({'results': []})) as p:
            apireads.runner('google_ads')({'api_key': 'dev-tok', 'store': s, 'path': '/customers/1234567890/googleAds:search',
                                           'body': {'query': 'SELECT campaign.name, metrics.clicks FROM campaign'}})
        self.assertEqual((p.call_args.args[0], p.call_args.kwargs['headers']['developer-token'], p.call_args.kwargs['headers']['Authorization']),
                         ('https://googleads.googleapis.com/v22/customers/1234567890/googleAds:search', 'dev-tok', 'Bearer g-tok'))
        with mock.patch('taskuary.outbound._graph_token', return_value='pbi-tok') as t,                 mock.patch.object(apireads.requests, 'get', return_value=resp(DOC['powerbi'])):
            apireads.runner('powerbi')({'store': s})
        self.assertEqual(t.call_args.kwargs['scope'], 'https://analysis.windows.net/powerbi/api/.default')
        with mock.patch('taskuary.outbound._graph_token', side_effect=RuntimeError('the Microsoft sign-in has lapsed - AADSTS65001')),                 self.assertRaisesRegex(RuntimeError, 'Power BI Service permissions'):
            apireads.runner('powerbi')({'store': s})
        with mock.patch.object(apireads.requests, 'get', return_value=resp({'error': {'code': 403}}, 403)),                 mock.patch('taskuary.sheets._token', return_value='g-tok'), mock.patch('taskuary.sheets.google_sheets_connection', return_value={}),                 self.assertRaisesRegex(RuntimeError, 'webmasters.readonly'):
            apireads.runner('search_console')({'store': s})

    def test_a_borrowed_sign_in_is_the_mailbox_s_of_the_card_s_own_profile(self):
        """Two Outlook cards, one a profile: OneDrive, Microsoft 365 files, Power BI and the Google reads all read with the FIRST one's sign-in, so
        his other profile's card listed the wrong person's files."""
        from taskuary import workstreams
        s = MemoryStore(); workstreams.save(s, [{'slug': 'home', 'name': 'Home'}, {'slug': 'work', 'name': 'Work'}])
        card = lambda typ, prof: [cid := s.save_connector({'Type': typ, 'Name': f'{typ} {prof}', 'Active': 1, 'Roles': 'tool', 'ConfigJson': '{}'}, 't'),
                                  workstreams.tag_account(s, prof, connector_id=cid)][0]
        mail, sheet = ({p: card(typ, p) for p in ('home', 'work')} for typ in ('outlook', 'google_sheets'))
        for prof in ('home', 'work'):
            for typ in ('onedrive', 'powerbi'):
                with mock.patch('taskuary.outbound._graph_token', return_value='tok') as g: apireads._token(s, typ, {'connector_id': card(typ, prof)}, '')
                self.assertEqual(g.call_args.args, (s, 'outlook', mail[prof]), (typ, prof))
            with mock.patch('taskuary.sheets._token', return_value='tok'), mock.patch('taskuary.sheets.google_sheets_connection', return_value={}) as g:
                apireads._token(s, 'google_drive', {'connector_id': card('google_drive', prof)}, '')
            self.assertEqual(g.call_args.args, (s, sheet[prof]), prof)
        with mock.patch('taskuary.outbound._graph_token', return_value='tok') as g: apireads._token(s, 'onedrive', {}, '')
        self.assertEqual(g.call_args.args, (s, 'outlook', None), 'no card named: the default, as before')

    def test_ghost_signs_each_read_with_a_five_minute_admin_jwt(self):
        import base64, hashlib, hmac
        with mock.patch.object(apireads.requests, 'get', return_value=resp(DOC['ghost'])) as g:
            apireads.runner('ghost')({'api_key': '6489a1b2:0a1b2c3d4e5f', 'host': 'northwind.ghost.io'})
        self.assertEqual(g.call_args.args[0], 'https://northwind.ghost.io/ghost/api/admin/site/')
        head, body, sig = g.call_args.kwargs['headers']['Authorization'].removeprefix('Ghost ').split('.')
        dec = lambda x: json.loads(base64.urlsafe_b64decode(x + '=' * (-len(x) % 4)))
        self.assertEqual((dec(head)['kid'], dec(body)['aud'], dec(body)['exp'] - dec(body)['iat']), ('6489a1b2', '/admin/', 300))
        want = base64.urlsafe_b64encode(hmac.new(bytes.fromhex('0a1b2c3d4e5f'), f'{head}.{body}'.encode(), hashlib.sha256).digest()).rstrip(b'=').decode()
        self.assertEqual(sig, want)
        with self.assertRaisesRegex(RuntimeError, 'id>:<secret'): apireads.runner('ghost')({'api_key': 'nocolon', 'host': 'n.ghost.io'})

    def test_mailchimp_reads_its_data_centre_off_the_key_and_veeva_its_session(self):
        with mock.patch.object(apireads.requests, 'get', return_value=resp(DOC['mailchimp'])) as g:
            apireads.runner('mailchimp')({'api_key': 'abc123-us6'})
        self.assertEqual(g.call_args.args[0], 'https://us6.api.mailchimp.com/3.0/ping')
        with mock.patch.object(apireads.requests, 'post', return_value=resp(TOKENS['veeva'])) as p,                 mock.patch.object(apireads.requests, 'get', return_value=resp(DOC['veeva'])) as g:
            apireads.runner('veeva')({'api_key': 'pw', 'user': 'api@northwind.example', 'host': 'northwind.veevavault.com'})
        self.assertEqual((p.call_args.args[0], p.call_args.kwargs['data']), ('https://northwind.veevavault.com/api/v24.1/auth', {'username': 'api@northwind.example', 'password': 'pw'}))
        self.assertEqual(g.call_args.kwargs['headers']['Authorization'], 'veeva-sess')
        from taskuary import net
        net._TOKENS.clear()
        with mock.patch.object(apireads.requests, 'post', return_value=resp({'responseStatus': 'FAILURE', 'errors': [{'type': 'USERNAME_OR_PASSWORD_INCORRECT'}]})),                 self.assertRaisesRegex(RuntimeError, 'no token'):
            apireads.runner('veeva')({'api_key': 'bad', 'user': 'u', 'host': 'northwind.veevavault.com'})


if __name__ == '__main__':
    unittest.main()
