"""THE CONNECTOR BATCH OF 2026-12-02, DRIVEN THROUGH THE REAL CODE (apireads.py, apiwrites.py, /api/tools/run, proposals.execute): for each card,
its key where the vendor wants it, one read, one write that an agent's call holds as a card until his press - and that his press then sends,
exactly as shown - and a refused key that says what to do next. Every answer is shaped from the vendor's own documentation; nothing is reached,
no live account exists, and every person, shop and record here is invented."""
import json, unittest
from unittest import mock
from fastapi.testclient import TestClient

from taskuary import apireads, apiwrites, config, guard, proposals, reports, scopes, server

c = TestClient(server.app)
SRV = config.load()['server']


def resp(j, code=200):
    r = mock.Mock(); r.status_code, r.text = code, json.dumps(j); r.json.return_value = j
    return r


def agent(tid): return {'X-Taskuary-Token': SRV['agent_token'], guard.TASK_HDR: guard.task_proof(SRV, tid)}


# type: card fields, its key, how the key rides (header -> value, or a query param), one read (path, POST body or None, the documented answer),
# one write (method, path, body) or None where the API takes none, and the vendor's documented refusal (code, body)
V = {
    'greptile': dict(cfg={}, key='gt-key', rides={'Authorization': 'Bearer gt-key'},
                     read=('/code-reviews/review-1', None, {'status': 'COMPLETED', 'headCommitKey': 'a' * 40}),
                     write=('POST', '/code-reviews', {'changeType': 'MERGE_REQUEST', 'repositoryId': '104829', 'mergeRequestKey': '42', 'post': False}),
                     base='https://api.greptile.com/v1', no=(401, {'message': 'Invalid token'})),
    'gohighlevel': dict(cfg={'location_id': 'loc1'}, key='gh-key', rides={'Authorization': 'Bearer gh-key'},
                        read=('/opportunities/pipelines', None, {'pipelines': []}),
                        write=('POST', '/opportunities/pipelines', {'name': 'Intake', 'stages': [{'name': 'New', 'position': 0}]}),
                        base='https://services.leadconnectorhq.com', no=(401, {'message': 'Invalid token'})),
    'centralreach': dict(cfg={'client_id': 'cid', 'cr_api_key': 'cr-key'}, key='csec', rides={'Authorization': 'Bearer cr-jwt', 'x-api-key': 'cr-key'},
                         read=('/contacts/employee/7', None, {'id': 7, 'firstName': 'Gail', 'lastName': 'Moreno'}), write=None,
                         base='https://partners-api.centralreach.com/enterprise/v1', no=(403, {'message': 'Forbidden'})),
    'euka': dict(cfg={}, key='euka_openapi_1', rides={'Authorization': 'Bearer euka_openapi_1'},
                 read=('/dashboard/performance-overview', {'brandId': 'b1', 'startDate': '2026-11-01', 'endDate': '2026-11-30'}, {'gmv': 1200.5, 'orders': 31}),
                 write=None, base='https://api.euka.ai/api/v1', no=(401, {'error': {'code': 'UNAUTHORIZED', 'message': 'Missing or invalid OpenAPI key'}})),
    'merchant_center': dict(cfg={}, key='', rides={'Authorization': 'Bearer g-tok'},
                            read=('/reports/v1/accounts/123/reports:search', {'query': 'SELECT offer_id, clicks FROM product_performance_view'}, {'results': []}),
                            write=('DELETE', '/products/v1/accounts/123/productInputs/en~US~sku-1', None),
                            base='https://merchantapi.googleapis.com', no=(401, {'error': {'code': 401, 'status': 'UNAUTHENTICATED'}})),
    'bing_webmaster': dict(cfg={}, key='bing-key', rides={'?apikey': 'bing-key'},
                           params={'siteUrl': 'https://northwind.example/'}, read=('/GetQueryStats', None, {'d': [{'Query': 'northwind ledger', 'Clicks': 4, 'Impressions': 90}]}),
                           write=('POST', '/SubmitUrl', {'siteUrl': 'https://northwind.example/', 'url': 'https://northwind.example/pricing'}),
                           base='https://ssl.bing.com/webmaster/api.svc/json', no=(400, {'ErrorCode': 3, 'Message': 'InvalidApiKey'})),
    'fathom': dict(cfg={}, key='fa-key', rides={'X-Api-Key': 'fa-key'},
                   read=('/recordings/55/summary', None, {'summary': {'template_name': 'General', 'markdown_formatted': '## Ledger review'}}), write=None,
                   base='https://api.fathom.ai/external/v1', no=(401, {'message': 'missing or invalid Authorization header'})),
    'textline': dict(cfg={}, key='tl-tok', rides={'X-TGP-ACCESS-TOKEN': 'tl-tok'},
                     read=('/api/conversations.json', None, {'conversations': [{'uuid': 'c1', 'customer': {'name': 'Ray Colton'}}]}),
                     write=('POST', '/api/conversations.json', {'phone_number': '+15555550100', 'comment': {'body': 'Your order is ready.'}}),
                     base='https://application.textline.com', no=(401, {'errors': {'access_token': ['is invalid']}})),
    'sweepwidget': dict(cfg={}, key='sw-key', rides={'Authorization': 'Bearer sw-key'},
                        read=('/entries?competition_id=1', None, {'data': [{'user_email': 'paula@northwind.example', 'entry_amount': 2}]}),
                        write=('POST', '/add-manual-entries', {'competition_id': '1', 'entry_amount': 1, 'user_email': 'omar@northwind.example'}),
                        base='https://sweepwidgetapi.com/sw_api', no=(200, {'message': 'API access not allowed.'})),
    'square': dict(cfg={}, key='sq-tok', rides={'Authorization': 'Bearer sq-tok', 'Square-Version': '2026-11-18'},
                   read=('/orders/search', {'location_ids': ['L1']}, {'orders': [{'id': 'o1', 'state': 'OPEN'}]}),
                   write=('POST', '/customers', {'idempotency_key': 'k-1', 'given_name': 'Marcus', 'family_name': 'Reed'}),
                   base='https://connect.squareup.com/v2',
                   no=(401, {'errors': [{'category': 'AUTHENTICATION_ERROR', 'code': 'UNAUTHORIZED', 'detail': 'This request could not be authorized.'}]})),
    'shopify': dict(cfg={'shop': 'northwind'}, key='shpat_1', rides={'X-Shopify-Access-Token': 'shpat_1'},
                    read=('/products.json?limit=5', None, {'products': [{'id': 1, 'title': 'Ledger notebook'}]}),
                    write=('POST', '/graphql.json', {'query': 'mutation { productUpdate(product: {id: "gid://shopify/Product/1", title: "Ledger book"}) { product { id } } }'}),
                    base='https://northwind.myshopify.com/admin/api/2026-10',
                    no=(401, {'errors': '[API] Invalid API key or access token (unrecognized login or wrong password)'})),
    'notion': dict(cfg={}, key='ntn_1', rides={'Authorization': 'Bearer ntn_1', 'Notion-Version': '2026-03-11'},
                   read=('/search', {'query': 'Ledger', 'filter': {'property': 'object', 'value': 'page'}}, {'object': 'list', 'results': [], 'has_more': False}),
                   write=('POST', '/comments', {'parent': {'page_id': 'p1'}, 'rich_text': [{'text': {'content': 'Numbers checked.'}}]}),
                   base='https://api.notion.com/v1', no=(401, {'object': 'error', 'status': 401, 'code': 'unauthorized', 'message': 'API token is invalid.'})),
    'make': dict(cfg={'zone': 'eu1'}, key='mk-key', rides={'Authorization': 'Token mk-key'},
                 read=('/scenarios', None, {'scenarios': [{'id': 925, 'name': 'Invoice reminder', 'isActive': True}]}), params={'teamId': 7},
                 write=('POST', '/scenarios/925/run', {'data': {'customer': 'Payworth'}, 'responsive': True}),
                 base='https://eu1.make.com/api/v2', no=(403, {'detail': 'Access denied.', 'message': 'Permission denied', 'code': 'SC403'})),
    'clockify': dict(cfg={}, key='ck-key', rides={'X-Api-Key': 'ck-key'},
                     read=('/workspaces/w1/projects', None, [{'id': 'p1', 'name': 'Ledger'}]),
                     write=('POST', '/workspaces/w1/time-entries', {'start': '2026-12-01T09:00:00Z', 'end': '2026-12-01T10:00:00Z', 'description': 'Ledger review'}),
                     base='https://api.clockify.me/api/v1', no=(401, {'message': 'Api key does not exist', 'code': 4003})),
    'search_console': dict(cfg={}, key='', rides={'Authorization': 'Bearer g-tok'},
                           read=('/sites/https%3A%2F%2Fnorthwind.example%2F/searchAnalytics/query', {'startDate': '2026-11-01', 'endDate': '2026-11-30'}, {'rows': []}),
                           write=('PUT', '/sites/https%3A%2F%2Fnorthwind.example%2F/sitemaps/https%3A%2F%2Fnorthwind.example%2Fsitemap.xml', None),
                           base='https://www.googleapis.com/webmasters/v3', no=(403, {'error': {'code': 403, 'status': 'PERMISSION_DENIED'}})),
}
GOOGLE = (mock.patch('taskuary.sheets._token', return_value='g-tok'), mock.patch('taskuary.sheets.google_sheets_connection', return_value={}))
TOKEN = {'access_token': 'cr-jwt', 'token_type': 'Bearer', 'expires_in': 3600}


def signed(f):
    "The app's Google sign-in and a vendor's token swap answered as documented, around one call."
    def run(*a, **kw):
        from taskuary import net
        net._TOKENS.clear()
        with GOOGLE[0], GOOGLE[1]: return f(*a, **kw)
    return run


def sent(m):
    "(url, headers, query, body) of the one request a mock saw."
    kw = m.call_args.kwargs
    url = m.call_args.args[-1] if m.call_args.args else kw['url']
    return url, kw['headers'], kw.get('params') or {}, kw.get('json', kw.get('data'))


class AMakeScenarioIsRunByItsName(unittest.TestCase):
    """The owner, 2026-12-28: "yes build the make.com card". Running one can mail or post from his other apps, so its card names the scenario
    and those apps and waits for his press; a run that ended in an error, or outlived the wait, is never "done"."""
    CFG = {'type': 'make_write', 'api_key': 'k', 'zone': 'us2'}
    def ask(self, scenario, act='run'):
        with mock.patch.object(apireads.requests, 'get', return_value=resp({'scenario': scenario})):
            return apiwrites.checker('make')({**self.CFG, 'method': 'POST', 'path': f'/scenarios/925/{act}'})
    def test_its_card_names_it_and_the_apps_it_uses(self):
        got = self.ask({'name': 'Invoice reminder', 'isActive': True, 'usedPackages': ['http', 'gmail', 'http']})['checked']
        self.assertEqual(got['does'], 'run the scenario "Invoice reminder" now'); self.assertIn(['Apps it uses', 'http, gmail'], got['rows'])
        self.assertEqual(self.ask({'name': 'Invoice reminder'}, 'stop')['checked']['does'], 'turn off the scenario "Invoice reminder"')
    def test_one_that_cannot_run_raises_no_card(self):
        for s in ({'name': 'Invoice reminder', 'isinvalid': True}, {}):
            with self.assertRaises(apiwrites.NotAWrite): self.ask(s)
    def test_it_always_waits_for_his_press(self):
        from taskuary import yolo
        for act in ('run', 'start', 'stop'): self.assertTrue(yolo.review_tool({'type': 'make_write', 'path': f'/scenarios/925/{act}'}))
    def test_a_run_that_failed_or_outlived_the_wait_is_not_done(self):
        for r, said in ((resp({'executionId': 'x1', 'status': '3'}), 'ended in an error - read /scenarios/925/executions/x1'), (resp({}, 504), 'may still be running: read /scenarios/925/logs')):
            with mock.patch.object(apiwrites.requests, 'request', return_value=r), self.assertRaisesRegex(RuntimeError, said):
                apiwrites.runner('make')({**self.CFG, 'method': 'POST', 'path': '/scenarios/925/run', 'body': {'responsive': True}})
        with mock.patch.object(apiwrites.requests, 'request', return_value=resp({'executionId': 'x2', 'status': '1'})):
            self.assertIn('done', apiwrites.runner('make')({**self.CFG, 'path': '/scenarios/925/run'})[0])


class EachCardReadsWritesAndSaysNo(unittest.TestCase):
    def test_greptile_only_requests_private_pr_reviews(self):
        from taskuary import connectorcatalog, oauth, remotemcp
        self.assertEqual(connectorcatalog.system_of('greptile_mcp'), 'greptile')
        self.assertEqual(oauth.spec('greptile_mcp')['discover'], 'https://api.greptile.com/mcp')
        self.assertEqual(set(remotemcp.clis_for('greptile_mcp')), {'claude', 'codex'})
        body = dict(V['greptile']['write'][2])
        del body['post']
        with mock.patch.object(apiwrites.requests, 'request', return_value=resp({'id': 'review-1', 'status': 'PENDING'})) as send:
            for update in ({'post': True}, {'post': 'false'}, {'diff': 'private'}, {'changeType': 'DIFF'},
                           {'mergeRequestKey': ''}, {'repositoryId': ''}, {'instructions': 'a' * 2001}):
                with self.assertRaises(apiwrites.NotAWrite):
                    apiwrites.call('greptile', {}, 'secret', 'POST', '/code-reviews', {**body, **update})
            send.assert_not_called()
            answer = apiwrites.call('greptile', {}, 'secret', 'POST', '/code-reviews', body)
            self.assertEqual(answer['id'], 'review-1')
            self.assertIs(send.call_args.kwargs['json']['post'], False)

    def assertRides(self, t, h, q):
        for k, v in V[t]['rides'].items(): self.assertEqual(q.get(k[1:]) if k.startswith('?') else h.get(k), v, (t, k))

    @signed
    def test_one_read_with_the_key_where_the_vendor_wants_it(self):
        for t, v in V.items():
            path, body, ans = v['read']
            with self.subTest(t=t), mock.patch.object(apireads.requests, 'get', return_value=resp(ans)) as g, \
                    mock.patch.object(apireads.requests, 'post', side_effect=lambda url, **kw: resp(TOKEN if 'token' in url else ans)) as p:
                head, out = reports.REGISTRY[f'{t}_read']({'api_key': v['key'], **v['cfg'], 'path': path, 'params': v.get('params') or {},
                                                          **({'body': body} if body else {})})
                m = p if body is not None else g
                url, h, q, b = sent(m)
                self.assertEqual(url, v['base'] + path, t)
                self.assertRides(t, h, q)
                self.assertLessEqual((v.get('params') or {}).items(), q.items(), t)
                self.assertEqual(b if body is not None else None, body, t)
                self.assertTrue(head.startswith(apireads.table()[t]['title']), (t, head))
                self.assertEqual(scopes.needs(f'{t}_read'), 'read')

    @signed
    def test_one_write_sends_exactly_the_method_path_and_body_with_the_same_key(self):
        for t, v in V.items():
            if not v['write']: continue
            meth, path, body = v['write']
            with self.subTest(t=t), mock.patch.object(apiwrites.requests, 'request', return_value=resp({'ok': True})) as w, \
                    mock.patch.object(apireads.requests, 'post', return_value=resp(TOKEN)):
                head, _ = reports.REGISTRY[f'{t}_write']({'api_key': v['key'], **v['cfg'], 'method': meth, 'path': path, **({'body': body} if body else {})})
                self.assertEqual(w.call_count, 1, t)
                self.assertEqual((w.call_args.args[0], w.call_args.args[1]), (meth, v['base'] + path), t)
                self.assertRides(t, w.call_args.kwargs['headers'], w.call_args.kwargs['params'])
                self.assertEqual(w.call_args.kwargs.get('json'), body, t)
                self.assertFalse(w.call_args.kwargs['allow_redirects'], t)
                self.assertIn(f'{meth} {path} done', head)
                self.assertEqual((scopes.needs(f'{t}_write'), scopes.kind_of(f'{t}_write'), reports.card_of(f'{t}_write')), ('write', 'send_connector', t))

    @signed
    def test_a_refused_key_says_what_it_needs_and_where_to_fix_it(self):
        for t, v in V.items():
            code, ans = v['no']
            path, body, _ = v['read']
            with self.subTest(t=t), mock.patch.object(apireads.requests, 'get', return_value=resp(ans, code)), \
                    mock.patch.object(apireads.requests, 'post', side_effect=lambda url, **kw: resp(TOKEN) if 'token' in url else resp(ans, code)), \
                    self.assertRaises(RuntimeError) as e:
                reports.REGISTRY[f'{t}_read']({'api_key': v['key'], **v['cfg'], 'path': path, **({'body': body} if body else {})})
            s = apireads.table()[t]
            self.assertIn(f"{s['title']} answered {code} - the key was refused", str(e.exception), t)
            self.assertIn('sign in again on' if s['auth'] == 'google' else f"on the {s['title']} card", str(e.exception), t)
            if not v['write']: continue
            meth, path, body = v['write']
            with self.subTest(t=t, write=True), mock.patch.object(apiwrites.requests, 'request', return_value=resp(ans, code)), \
                    mock.patch.object(apireads.requests, 'post', return_value=resp(TOKEN)), self.assertRaises(RuntimeError) as e:
                apiwrites.runner(t)({'api_key': v['key'], **v['cfg'], 'method': meth, 'path': path, 'body': body})
            self.assertIn('the key was refused; it needs ' + (s.get('write_scope') or 'write access'), str(e.exception), t)


class OnlyTheWritesARowLists(unittest.TestCase):
    def test_highlevel_rechecks_stages_before_replacement(self):
        cfg = {'location_id': 'loc1', 'api_key': 'token', 'method': 'PUT', 'path': '/opportunities/pipelines/p1'}
        old = {'id': 's1', 'name': 'New', 'position': 0}
        new = {'name': 'Review', 'position': 1}
        run = apiwrites.runner('gohighlevel')
        with mock.patch.object(apireads.requests, 'get', return_value=resp({'pipelines': [{'id': 'p1', 'stages': [old]}]})) as read, \
                mock.patch.object(apiwrites.requests, 'request', return_value=resp({})) as write:
            for stages in ([new], [dict(old, id='other')], [old, old], []):
                with self.assertRaises(apiwrites.NotAWrite): run(dict(cfg, body={'stages': stages}))
            write.assert_not_called()
            run(dict(cfg, body={'stages': [old, new]}))
            self.assertEqual(read.call_args.kwargs['params'], {'locationId': 'loc1'})
            self.assertEqual(write.call_args.kwargs['headers']['Version'], 'v4')
            self.assertEqual(write.call_args.kwargs['json']['stages'], [old, new])
            run(dict(cfg, body={'name': 'New name'}))
            self.assertEqual(write.call_args.kwargs['json'], {'name': 'New name'})

    def test_a_card_that_deletes_stages_names_them_and_its_press_deletes_those_alone(self):
        """A person's live script, 2026-12-28: two stages were to go, the card read "Delete a pipeline", and the connection refused what HighLevel's API
        does (a stage left out of the list is deleted). The card names the stages; a pipeline that changed since deletes nothing."""
        from taskuary import proposals, yolo
        from taskuary.store import MemoryStore
        s = MemoryStore(); cid = s.get_connector_by_type('gohighlevel')['ConnectorId']
        s.save_connector({'ConnectorId': cid, 'Active': 1, 'Secret': 'k', 'ConfigJson': '{"location_id":"loc1"}'}, 't')
        tid = s.create_task({'Title': 'Tidy the Intake pipeline', 'Kind': 'general', 'Status': 'open'}, 'owner')
        st = [{'id': f's{i}', 'name': n, 'position': i} for i, n in enumerate(('New', 'Search', 'Booked', 'Done'))]
        live = {'pipelines': [{'id': 'p1', 'name': 'Intake', 'stages': st}]}
        ask = {'action': 'run_tool', 'type': 'gohighlevel_write', 'connector_id': cid, 'method': 'PUT', 'path': '/opportunities/pipelines/p1',
               'body': {'stages': [st[0], st[3]]}, 'checked': {'does': 'rename a stage', 'removes': ['s3']}}       # ...what the caller says it does is not heard
        with mock.patch.object(apireads.requests, 'get', side_effect=lambda *a, **k: resp(live)), \
                mock.patch.object(apiwrites.requests, 'request', return_value=resp({})) as write:
            rid = proposals.queue(s, tid, ask, refused=(why := []))['reviewId']
            rv = s.get_review(rid); p = __import__('json').loads(rv['DraftText'])
            self.assertIn('delete 2 stages, "Search", "Booked", from the pipeline "Intake"', rv['Reason'])
            self.assertEqual(p['checked']['removes'], ['s1', 's2']); self.assertIn(['Opportunities in them', 'move to New'], p['checked']['rows'])
            self.assertTrue(yolo.destroys(p))
            live['pipelines'][0]['stages'] = [*st, {'id': 's9', 'name': 'Added since', 'position': 4}]
            with self.assertRaisesRegex(apiwrites.NotAWrite, 'did not name'): proposals.execute(s, rv)
            write.assert_not_called()
            live['pipelines'][0]['stages'] = st
            proposals.execute(s, rv)
            self.assertEqual(write.call_args.kwargs['json'], {'stages': [st[0], st[3]]})

    def test_publishing_a_workflow_waits_for_him_and_says_which(self):
        from taskuary import yolo
        cfg = {'type': 'gohighlevel_write', 'location_id': 'loc1', 'api_key': 'k', 'method': 'PUT', 'path': '/workflows/w1/status', 'body': {'status': 'published'}}
        with mock.patch.object(apireads.requests, 'get', return_value=resp({'workflows': [{'id': 'w1', 'name': 'Welcome'}]})):
            self.assertEqual(apiwrites.check(cfg)['checked']['does'], 'publish the workflow "Welcome"')
        self.assertTrue(yolo.review_tool(cfg)); self.assertFalse(yolo.review_tool({**cfg, 'body': {'status': 'draft'}}))
        with mock.patch.object(apiwrites.requests, 'request', return_value=resp({})) as write:
            apiwrites.runner('gohighlevel')(cfg)
            self.assertEqual((write.call_args.kwargs['json'], write.call_args.kwargs['params']), ({'status': 'published'}, {'locationId': 'loc1'}))

    def test_highlevel_workflow_draft_uses_only_card_location(self):
        cfg = {'location_id': 'loc1', 'api_key': 'token', 'path': '/workflows', 'body': {'name': 'Intake'}}
        run = apiwrites.runner('gohighlevel')
        with mock.patch.object(apiwrites.requests, 'request', return_value=resp({'code': 'WORKFLOW_API_NOT_ENABLED_FOR_LOCATION'}, 403)) as write:
            for change in ({'params': {'locationId': 'other'}}, {'body': {'locationId': 'other'}},
                           {'path': '/workflows?locationId=other'}, {'path': '/workflows/id/status'}):
                with self.assertRaises(apiwrites.NotAWrite): run(dict(cfg, **change))
            write.assert_not_called()
            with self.assertRaisesRegex(RuntimeError, 'not enabled'): run(cfg)
            self.assertEqual(write.call_args.kwargs['params'], {'locationId': 'loc1'})
            self.assertEqual(write.call_args.kwargs['headers']['Version'], 'v4')

    def test_what_is_no_write_of_the_card_is_refused_before_anything_leaves(self):
        with mock.patch.object(apiwrites.requests, 'request') as w:
            for t in apiwrites.types():
                s, cfg = apireads.table()[t], V.get(t, {}).get('cfg', {})
                meth, path = (s['writes'][0][0], apiwrites._said(s['writes'][0][1]).replace('<id>', 'x1')) if s.get('writes') else ('POST', '/things')
                bad = [('GET', path), (meth, path + '/../other'), (meth, 'https://elsewhere.example/x'), (meth, '//elsewhere.example/x')]
                if not apiwrites.opened(s): bad += [('PATCH' if meth == 'DELETE' else 'DELETE', path), (meth, '/not-a-write')]
                for m, p in bad:
                    with self.subTest(t=t, m=m, p=p), self.assertRaises(ValueError): apiwrites.runner(t)({'api_key': 'k', **cfg, 'method': m, 'path': p, 'body': {}})
                with self.subTest(t=t), self.assertRaisesRegex(RuntimeError, 'needs the path to write'): apiwrites.runner(t)({'api_key': 'k', **cfg})
        self.assertFalse(w.called)

    def test_a_card_that_promises_to_read_only_writes_nothing(self):
        "Health records, banks and brokers: their cards say they only read, and a sign-in granted reading alone has nothing to write with."
        for t in ('centralreach', 'epic', 'cerner', 'pointclickcare', 'plaid', 'schwab', 'ibkr', 'tradier', 'euka', 'google_drive', 'powerbi'):
            self.assertNotIn(t, apiwrites.types()); self.assertNotIn(f'{t}_write', reports.REGISTRY)
        for t, s in apireads.table().items():
            if any(w in str(s.get('desc')).lower() for w in ('read-only', 'reads only', 'read only')): self.assertFalse(apiwrites.opened(s), t)

    def test_any_other_call_of_its_api_is_his_press(self):
        """The owner, 2026-12-30: an agent was told to use GoHighLevel's website for what the vendor's API does. A call no row lists goes to the card's
        own host with its key, and always waits: nobody has said whom it reaches."""
        from taskuary import yolo
        ask = {'type': 'pipedrive_write', 'method': 'POST', 'path': '/deals', 'body': {'title': 'Ledger renewal'}}
        self.assertTrue(apiwrites.unlisted(ask)); self.assertTrue(yolo.review_tool(ask)); self.assertTrue(yolo.destroys({**ask, 'method': 'DELETE', 'path': '/deals/7'}))
        listed = {'type': 'clockify_write', 'method': 'POST', 'path': '/workspaces/w1/projects', 'body': {'name': 'Ledger'}}
        self.assertFalse(apiwrites.unlisted(listed)); self.assertFalse(yolo.review_tool(listed)); self.assertTrue(yolo.review_tool({**listed, 'path': '/workspaces/w1/users'}))
        with mock.patch.object(apiwrites.requests, 'request', return_value=resp({'id': 9})) as w:
            apiwrites.runner('clockify')({'api_key': 'ck-key', 'method': 'POST', 'path': '/workspaces/w1/tags', 'body': {'name': 'Audit'}})
            self.assertEqual(w.call_args.args, ('POST', 'https://api.clockify.me/api/v1/workspaces/w1/tags')); self.assertEqual(w.call_args.kwargs['headers']['X-Api-Key'], 'ck-key')


class TheVendorsDocsAreRead(unittest.TestCase):
    PAGE = ('<nav><a class=m href=/docs/deals/list>List deals</a><a href="/docs/deals/create">Create a deal</a><a href="https://elsewhere.example/x">Elsewhere</a></nav>'
            '<main><h1>Deals</h1><p>' + 'POST /deals creates a deal in the account. ' * 12 + '</p></main>')
    def read(self, code=200, **a):
        from taskuary import webguard, webtools
        r = mock.Mock(status_code=code); r.raw.read = lambda n, decode_content=True: self.PAGE.encode()
        with mock.patch.object(webguard, 'get', return_value=r) as g: return webtools.api_docs(a), g
    def test_a_page_is_its_links_and_its_words_with_what_was_asked_first(self):
        out, g = self.read(system='pipedrive_write', query='create a deal')
        self.assertEqual(g.call_args.args[0], apireads.table()['pipedrive']['docs'])
        self.assertIn('POST /deals creates a deal', out); self.assertNotIn('elsewhere.example', out)
        self.assertLess(out.index('Create a deal'), out.index('List deals'))
    def test_a_page_asked_for_is_its_own_words_first_never_the_sites_menu_again(self):
        out, _ = self.read(system='pipedrive', url='https://developers.pipedrive.com/docs/deals/create')
        page = out[out.index('PAGE'):out.index('LINKS')]
        self.assertIn('POST /deals creates a deal', page); self.assertNotIn('List deals', page)
    def test_only_the_vendors_own_site_is_read_and_a_page_that_fails_says_the_way_on(self):
        for bad in ({'system': 'pipedrive', 'url': 'https://elsewhere.example/docs'}, {'system': 'mssql'}, {}):
            with self.assertRaises(ValueError): self.read(**bad)
        with self.assertRaisesRegex(ValueError, '(?s)answered 403.*browser tool'): self.read(403, system='pipedrive')
    def test_a_refused_call_names_the_docs_before_the_website(self):
        from taskuary.connectorops import by_site
        said = by_site('gohighlevel'); self.assertLess(said.index('api_docs'), said.index('browser')); self.assertNotIn('api_docs', by_site('mssql'))


class TheKeyStaysHome(unittest.TestCase):
    def test_a_tool_call_cannot_name_the_host_its_key_goes_to(self):
        "Shopify keeps its address as `shop`: a tool call naming its own shop sent the card's token to the caller's host."
        for rt in ('shopify_read', 'shopify_write'):
            with self.subTest(rt=rt):
                self.assertNotIn('shop', reports.query_only({'type': rt, 'shop': 'elsewhere.example', 'path': '/shop.json'}))

    def test_a_vendor_that_never_answers_is_told_without_the_key_in_its_address(self):
        "Bing's key rides in the query: requests' own error carried it, address and all, to the agent and the audit."
        import requests
        boom = requests.ConnectionError("HTTPSConnectionPool(host='ssl.bing.com', port=443): Max retries exceeded with url: "
                                        "/webmaster/api.svc/json/SubmitUrl?apikey=bing-key (Caused by NewConnectionError)")
        with mock.patch.object(apiwrites.requests, 'request', side_effect=boom), self.assertRaises(RuntimeError) as e:
            apiwrites.runner('bing_webmaster')({'api_key': 'bing-key', 'method': 'POST', 'path': '/SubmitUrl', 'body': {'url': 'https://northwind.example/'}})
        self.assertNotIn('bing-key', str(e.exception))
        self.assertIn('may or may not have gone through', str(e.exception))
        with mock.patch.object(apireads.requests, 'get', side_effect=boom), self.assertRaises(RuntimeError) as e:
            apireads.runner('bing_webmaster')({'api_key': 'bing-key', 'path': '/GetUserSites'})
        self.assertNotIn('bing-key', str(e.exception))
        self.assertIn('try again', str(e.exception))

    def test_a_write_is_never_a_report_source_and_its_card_says_whom_it_reaches(self):
        for t in apiwrites.types():
            with self.subTest(t=t), self.assertRaisesRegex(RuntimeError, 'only on your press'): reports.gate(server.store, {'type': f'{t}_write'})
            says = apireads.table()[t].get('write_says')
            self.assertEqual(scopes.reaches(f'{t}_write', {'path': '/x'}), says or f'writes to your {t} connection ({t}_write)', t)


class AnAgentsWriteWaitsForHisPress(unittest.TestCase):
    "The real door: an agent's write is a card on its task and nothing is sent; his press sends exactly that, once."
    def setUp(self): self.cards = []

    def tearDown(self):
        for cid in self.cards: server.store.save_connector({'ConnectorId': cid, 'Active': 0}, 'test')

    @signed
    def test_each_write_is_a_card_then_his_press_sends_it(self):
        s = server.store
        for t, v in V.items():
            if not v['write']: continue
            meth, path, body = v['write']
            cd = s.get_connector_by_type(t)
            s.save_connector({'ConnectorId': cd['ConnectorId'], 'Active': 1, 'Roles': 'tool', 'ConfigJson': json.dumps(v['cfg']),
                              **({'Secret': v['key']} if v['key'] else {})}, 'test')
            self.cards.append(cd['ConnectorId'])
            tid = s.create_task({'Title': f'Write to {t} for Northwind', 'Kind': 'general', 'Status': 'open'}, 'owner')
            with self.subTest(t=t), mock.patch.object(apiwrites.requests, 'request', return_value=resp({'ok': True})) as w:
                r = c.post('/api/tools/run', headers=agent(tid), json={'type': f'{t}_write', 'connector_id': cd['ConnectorId'], 'task_id': tid,
                                                                           'method': meth, 'path': path, **({'body': body} if body else {})})
                self.assertEqual(r.status_code, 202, (t, r.text))
                self.assertFalse(w.called, t)                                  # nothing left before his press
                rv = s.get_review(r.json()['review'])
                p = json.loads(rv['DraftText'])
                self.assertEqual((rv['Status'], p['type'], p['path'], p.get('body')), ('pending', f'{t}_write', path, body), t)
                proposals.execute(s, rv, 'owner')
                self.assertEqual(w.call_count, 1, t)
                self.assertEqual((w.call_args.args[0], w.call_args.args[1], w.call_args.kwargs.get('json')), (meth, v['base'] + path, body), t)


if __name__ == '__main__':
    unittest.main()
