"""A Knowledge base card's vector store and embedder (kbstores.py, kbembed.road). LanceDB runs for real where it installs; the hosted
stores (Qdrant, Pinecone, Azure AI Search) are stubbed at the transport - requests.request - by small fakes that keep what they are sent
and answer the providers' documented calls, so an upsert then a query goes through the same code a live service would."""
import json, os, re, time, unittest
from pathlib import Path
from unittest import mock
from urllib.parse import urlparse
import pytest
from taskuary import agenttools, deps, kbembed, kbstores, knowledge as kb
from taskuary.store import MemoryStore
from test_knowledge_semantic import FakeEmbedder


class R:
    def __init__(self, status=200, body=None, text=None):
        self.status_code, self._b = status, body
        self.text = text if text is not None else json.dumps(body or {})
    def json(self): return self._b


class Hosted:
    """One fake vector service: whatever store it plays, it keeps {id: (vector, payload)} and answers cosine top-k."""
    def __init__(self, refuse=False): self.points, self.dim, self.calls, self.refuse = {}, None, [], refuse
    def near(self, vec, k):
        import math
        n = lambda v: math.sqrt(sum(x * x for x in v)) or 1
        sc = sorted(((sum(a * b for a, b in zip(vec, v)) / n(vec) / n(v), i) for i, (v, _) in self.points.items() if v), reverse=True)
        return [(i, s) for s, i in sc[:k]]

    def __call__(self, method, url, **kw):
        self.calls.append((method, url))
        if self.refuse: return R(401, {'error': 'unauthorized'})
        p, body = urlparse(url), kw.get('json')
        path = p.path
        # Qdrant
        if re.fullmatch(r'/collections/[^/]+', path):
            if method == 'PUT': self.dim = body['vectors']['size']; return R(200, {'result': True})
            return R(200, {'result': {'points_count': len(self.points), 'config': {'params': {'vectors': {'size': self.dim}}}}}) if self.dim else R(404, {})
        if path.endswith('/points') and method == 'PUT':
            for pt in body['points']: self.points[int(pt['id'])] = (pt['vector'], pt['payload'])
            return R(200, {'result': {'status': 'completed'}})
        if path.endswith('/points/delete'):
            for i in body['points']: self.points.pop(int(i), None)
            return R(200, {'result': {}})
        if path.endswith('/points/query'):
            return R(200, {'result': {'points': [{'id': i, 'score': s} for i, s in self.near(body['query'], body['limit'])]}})
        if path == '/': return R(200, {'version': {'number': '9.1.0'} if 'elastic' in p.hostname else '1.16.0'})
        # Pinecone
        if path == '/vectors/upsert':
            for v in body['vectors']: self.points[int(v['id'])] = (v['values'], v['metadata'])
            return R(200, {'upsertedCount': len(body['vectors'])})
        if path == '/vectors/delete':
            for i in body['ids']: self.points.pop(int(i), None)
            return R(200, {})
        if path == '/query': return R(200, {'matches': [{'id': str(i), 'score': s} for i, s in self.near(body['vector'], body['topK'])]})
        if path == '/describe_index_stats': return R(200, {'dimension': 4, 'namespaces': {}})
        if path.endswith('/upsert') and '/records/' in path:
            for line in kw['data'].decode().splitlines():
                o = json.loads(line); self.points[int(o['_id'])] = (None, o)
            return R(201, {})
        if path.endswith('/search') and '/records/' in path:
            q = body['query']['inputs']['text'].lower()
            hits = [{'_id': str(i), '_score': 0.9} for i, (_, o) in self.points.items() if any(w in o['text'].lower() for w in q.split())]
            return R(200, {'result': {'hits': hits}})
        # Azure AI Search
        if re.fullmatch(r'/indexes/[^/]+', path):
            if method == 'PUT': self.dim = [f for f in body['fields'] if f['name'] == 'vector'][0]['dimensions']; return R(201, body)
            return R(200, {}) if self.dim else R(404, {})
        if path.endswith('/docs/index'):
            for d in body['value']:
                if d['@search.action'] == 'delete': self.points.pop(int(d['id']), None)
                else: self.points[int(d['id'])] = (d['vector'], d)
            return R(200, {'value': [{'key': d['id'], 'status': True} for d in body['value']]})
        if path.endswith('/docs/$count'): return R(200, text=str(len(self.points)))
        if path.endswith('/docs/search'):
            vq = body['vectorQueries'][0]
            return R(200, {'value': [{'id': str(i), '@search.score': 1 / (1 + (1 - s))} for i, s in self.near(vq['vector'], vq['k'])]})
        # Elasticsearch
        if path == '/_bulk':
            items, lines = [], [json.loads(l) for l in kw['data'].decode().splitlines()]
            while lines:
                act = lines.pop(0)
                if 'index' in act: self.points[int(act['index']['_id'])] = ((d := lines.pop(0))['vector'], d); items.append({'index': {'status': 201}})
                else: items.append({'delete': {'status': 200 if self.points.pop(int(act['delete']['_id']), None) else 404}})
            return R(200, {'errors': False, 'items': items})
        if path.endswith('/_mapping'): return R(200, {}) if self.dim else R(404, {})
        if path.endswith('/_count'): return R(200, {'count': len(self.points)})
        if path.endswith('/_search'):
            q = body['knn']
            return R(200, {'hits': {'hits': [{'_id': str(i), '_score': (1 + s) / 2} for i, s in self.near(q['query_vector'], q['k'])]}})
        if re.fullmatch(r'/taskuary-kb-[^/]+', path) and method == 'PUT':
            self.dim = body['mappings']['properties']['vector']['dims']; return R(200, {'acknowledged': True})
        # Weaviate
        if path.startswith('/v1/schema/'): return R(200, {}) if self.dim else R(404, {})
        if path == '/v1/schema': self.dim = True; return R(200, body)
        if path == '/v1/batch/objects':
            for o in body['objects']: self.points[int(o['properties']['chunk'])] = (o['vector'], {**o['properties'], 'uuid': o['id']})
            return R(200, [{'id': o['id'], 'result': {}} for o in body['objects']])
        if path.startswith('/v1/objects/') and method == 'DELETE':
            gone = [i for i, (_, o) in self.points.items() if o.get('uuid') == path.rsplit('/', 1)[-1]]
            for i in gone: self.points.pop(i)
            return R(204, {}) if gone else R(404, {})
        if path == '/v1/graphql':
            vec, k = json.loads(re.search(r'vector: (\[[^\]]*\])', body['query']).group(1)), int(re.search(r'limit: (\d+)', body['query']).group(1))
            cls = re.search(r'Get \{ (\w+)\(', body['query']).group(1)
            return R(200, {'data': {'Get': {cls: [{'chunk': i, '_additional': {'distance': 1 - s}} for i, s in self.near(vec, k)]}}})
        if path == '/v1/meta': return R(200, {'version': '1.30.0'})
        return R(404, {'error': f'no route {method} {path}'})


def card(s, store, folder, **cfg):
    cid = s.get_connector_by_type('knowledge')['ConnectorId']
    s.save_connector({'ConnectorId': cid, 'Active': 1, 'ConfigJson': json.dumps({'folders': str(folder), 'store': store, **cfg})}, 't')
    return s.get_connector(cid)


def docs():
    d = Path(os.environ['TASKUARY_HOME']) / f'kbst-{time.time_ns()}'; d.mkdir(parents=True)
    (d / 'leave.md').write_text('Leave of absence is granted for up to twelve weeks.', encoding='utf-8')
    (d / 'parking.md').write_text('Parking permits come from the front desk.', encoding='utf-8')
    return d


def embedding(s, model='fake-1'):
    s.set_setting('kb_semantic', '1', 't'); s.set_setting('kb_embed_model', model, 't')
    return FakeEmbedder(model)


HOSTED = {'qdrant': {'store_url': 'https://qd.vector.test', 'store_key': 'k'},
          'pinecone': {'store_url': 'kb-123.svc.pinecone.test', 'store_key': 'k'},
          'azure_search': {'store_url': 'https://kb.search.test', 'store_key': 'k'},
          'elastic': {'store_url': 'https://kb.elastic.test', 'store_key': 'k'},
          'weaviate': {'store_url': 'https://kb.weaviate.test', 'store_key': 'k'}}


class HostedStoreTests(unittest.TestCase):
    def setUp(self): self.s, self.dir = MemoryStore(), docs()

    def test_upsert_then_query_returns_the_passage_on_every_hosted_store(self):
        for store, cfg in HOSTED.items():
            with self.subTest(store=store):
                s, emb, fake = MemoryStore(), None, Hosted()
                d = docs()                                                    # ...its own folder: one store's edits never another's start
                emb = embedding(s); c = card(s, store, d, **cfg)
                with mock.patch.object(kbembed, 'make', return_value=emb), mock.patch('requests.request', side_effect=fake), \
                        mock.patch.object(kbembed, 'semantic_hits', side_effect=AssertionError('the store answers, not the local scan')):
                    head, body = kb.run_kb_reindex({'store': s, 'connector_id': c['ConnectorId']})       # the kb_reindex report's road
                    r = json.loads(body)
                    self.assertEqual((r['indexed'], r['sent'], r['errors']), (2, 2, [])); self.assertIn('2 sent to its vector store', head)
                    self.assertEqual(len(fake.points), 2)
                    hits = kb.search(s, 'time off')                       # no shared word: found by meaning, in the store he picked
                    self.assertEqual([(h['name'], h['source']) for h in hits], [('leave.md', f'folder:{d}')])
                    self.assertIn('twelve weeks', hits[0]['snippet'])
                    self.assertEqual(kb.reindex(s, c['ConnectorId'])['sent'], 0)            # nothing changed: nothing sent again
                    lines = kbstores.test(s, c)                                   # the card's Test: the embedder, then what the store holds
                    self.assertEqual(len(lines), 2); self.assertIn('fake-1', lines[0]); self.assertIn(urlparse(cfg['store_url'] if '//' in cfg['store_url'] else '//' + cfg['store_url']).hostname, lines[1])
                    (d / 'parking.md').write_text('Parking permits are renewed yearly.', encoding='utf-8')
                    r = kb.reindex(s, c['ConnectorId'])
                    # the changed file only - its old passage deleted there, or written over where SQLite gave the new passage its old id
                    self.assertEqual(r['sent'], 1); self.assertLessEqual(r['deleted'], 1); self.assertEqual(len(fake.points), 2)

    def test_switching_the_embedder_re_embeds_and_resends(self):
        fake = Hosted(); emb = embedding(self.s); c = card(self.s, 'qdrant', self.dir, **HOSTED['qdrant'])
        with mock.patch.object(kbembed, 'make', return_value=emb), mock.patch('requests.request', side_effect=fake):
            kb.reindex(self.s, c['ConnectorId'])
        emb2 = embedding(self.s, 'fake-2')
        with mock.patch.object(kbembed, 'make', return_value=emb2), mock.patch('requests.request', side_effect=fake):
            r = kb.reindex(self.s, c['ConnectorId'])
        self.assertEqual((r['embedded'], r['sent']), (2, 2))                     # every passage embedded by the new model, and sent
        self.assertEqual(emb2.calls, 1)
        self.assertTrue(any('taskuary-kb-%d-fake-2' % c['ConnectorId'] in u for _, u in fake.calls))   # ...into the new model's own collection
        self.assertEqual(self.s.kb_sync_count(kbstores.of(self.s, c).target()), 2)

    def test_a_key_turned_away_is_said_with_the_way_on_and_search_still_answers(self):
        self.addCleanup(kbstores._DOWN.clear)
        emb = embedding(self.s); c = card(self.s, 'pinecone', self.dir, **HOSTED['pinecone'])
        with mock.patch.object(kbembed, 'make', return_value=emb), mock.patch('requests.request', side_effect=Hosted(refuse=True)):
            r = kb.reindex(self.s, c['ConnectorId'])
            self.assertEqual(r['indexed'], 2)                                    # the index itself is whole
            self.assertIn('Pinecone: Pinecone turned the key away (401) - check the key on the Knowledge base card', r['errors'])
            said = []
            hits = kb.search(self.s, 'time off', said=said)
            self.assertEqual([h['name'] for h in hits], ['leave.md'])          # ...from the vectors kept on this machine
            self.assertIn('turned the key away (401)', said[0]); self.assertIn('vectors kept on this machine', said[0])
            out = agenttools._call(self.s, 0, 'search_knowledge', {'query': 'time off'}, {})
        self.assertIn('leave.md', out); self.assertRegex(out, r'(?i)not done.*turned the key away'); self.assertRegex(out, r'(?i)next.*Knowledge base card')
        # ...and a store that just failed is not asked again for a while: one refusal costs one call, not one per search
        fake = Hosted(refuse=True)
        with mock.patch.object(kbembed, 'make', return_value=emb), mock.patch('requests.request', side_effect=fake):
            for _ in range(3):
                said = []; self.assertEqual([h['name'] for h in kb.search(self.s, 'time off', said=said)], ['leave.md'])
        self.assertEqual(fake.calls, []); self.assertIn('turned the key away (401)', said[0])     # ...still said, every time
        with mock.patch.object(kbembed, 'make', return_value=emb), mock.patch('requests.request', side_effect=(fixed := Hosted())):
            self.assertEqual(kb.reindex(self.s, c['ConnectorId'])['errors'], [])    # the key fixed: the next reindex sends...
            said = []; kb.search(self.s, 'time off', said=said)
        self.assertEqual(said, []); self.assertTrue(any(u.endswith('/query') for _, u in fixed.calls))   # ...and search asks it again at once
        with self.assertRaises(RuntimeError) as cm, mock.patch.object(kbembed, 'make', return_value=emb), \
                mock.patch('requests.request', side_effect=Hosted(refuse=True)):
            kb.test(self.s, c)
        self.assertIn('check the key', str(cm.exception))

    def test_a_store_that_embeds_server_side_is_sent_text_and_no_embedder_runs(self):
        fake = Hosted(); c = card(self.s, 'pinecone', self.dir, **HOSTED['pinecone'], store_embeds='1')
        with mock.patch.object(kbembed, 'make', side_effect=AssertionError('no embedder is built')), mock.patch('requests.request', side_effect=fake), \
                mock.patch('requests.post', side_effect=AssertionError('nothing is posted to an embedder')):
            r = kb.reindex(self.s, c['ConnectorId'])
            self.assertEqual((r['sent'], r['errors']), (2, []))
            self.assertEqual({o['text'] for _, o in fake.points.values()}, {'Leave of absence is granted for up to twelve weeks.',
                                                                            'Parking permits come from the front desk.'})
            self.assertEqual([h['name'] for h in kb.search(self.s, 'permits')], ['parking.md'])

    def test_nothing_leaves_for_a_provider_he_did_not_pick(self):
        hosts = []
        def seen(method, url, **kw): hosts.append(urlparse(url).hostname); return Hosted()(method, url, **kw)
        def posted(url, **kw):
            hosts.append(urlparse(url).hostname)
            return R(200, {'data': [{'index': i, 'embedding': [1.0, 0.0, 0.0, float(i)]} for i, _ in enumerate(kw['json']['input'])]})
        # built in, no embedder: nothing at all goes anywhere
        c = card(self.s, 'builtin', self.dir)
        with mock.patch('requests.request', side_effect=seen), mock.patch('requests.post', side_effect=posted):
            kb.reindex(self.s, c['ConnectorId']); kb.search(self.s, 'parking permits'); kb.test(self.s, c)
        self.assertEqual(hosts, [])
        # Pinecone and the embedder on this machine: those two, and nothing else
        self.s.set_setting('kb_semantic', '1', 't'); self.s.set_setting('kb_embed_url', 'http://127.0.0.1:11434', 't')
        c = card(self.s, 'pinecone', self.dir, **HOSTED['pinecone'])
        with mock.patch('requests.request', side_effect=seen), mock.patch('requests.post', side_effect=posted):
            kb.reindex(self.s, c['ConnectorId']); kb.search(self.s, 'parking permits')
        self.assertEqual(set(hosts), {'127.0.0.1', 'kb-123.svc.pinecone.test'})


class OnlyHisPickTests(unittest.TestCase):
    def test_no_agent_can_move_the_store_or_the_embedder(self):
        """Sending to the store is the card's own job only because HE picked it: an agent's session can neither change a card's config nor
        the settings that name the embedder, nor install a package - only search and reindex what he set up."""
        from taskuary import guard
        for method, path in (('POST', '/api/connectors'), ('PATCH', '/api/settings'), ('POST', '/api/deps/install')):
            self.assertTrue(guard.denied(method, path), path)
        self.assertEqual(guard.denied('GET', '/api/knowledge/vectors'), '')


class EmbedderRoadTests(unittest.TestCase):
    def _ai(self, s, t, cfg=None, secret='sk-test'):
        return s.save_connector({'Type': t, 'Name': t, 'ConfigJson': json.dumps(cfg or {}), 'Secret': secret, 'Active': 1}, 't')

    def test_an_ai_card_embeds_on_its_own_address_and_key(self):
        s = MemoryStore()
        self.assertEqual(kbembed.road(s)[0], 'http://127.0.0.1:11434/v1/embeddings')         # the server setting, as before
        for t, cfg, url, hdr in (('openai', {}, 'https://api.openai.com/v1/embeddings', {'Authorization': 'Bearer sk-test'}),
                                 ('azure_openai', {'endpoint': 'https://nw.openai.azure.test/'}, 'https://nw.openai.azure.test/openai/v1/embeddings', {'api-key': 'sk-test'}),
                                 ('hipaa_ai', {'base_url': 'https://gateway.northwind.example/v1'}, 'https://gateway.northwind.example/v1/embeddings', {'Authorization': 'Bearer sk-test'}),
                                 ('ollama', {}, 'http://127.0.0.1:11434/v1/embeddings', {'Authorization': 'Bearer sk-test'})):
            with self.subTest(t=t):
                cid = self._ai(s, t, cfg); s.set_setting('kb_embed_card', str(cid), 't')
                self.assertEqual(kbembed.road(s)[:2], (url, hdr))
        s.set_setting('kb_semantic', '1', 't'); s.set_setting('kb_embed_model', 'text-embedding-3-small', 't')
        s.set_setting('kb_embed_card', str(self._ai(s, 'openai')), 't')
        with mock.patch('requests.post', return_value=R(200, {'data': [{'index': 0, 'embedding': [0.6, 0.8]}]})) as post:
            kbembed.make(s)(['a passage'])
        self.assertEqual((post.call_args.args[0], post.call_args.kwargs['headers']), ('https://api.openai.com/v1/embeddings', {'Authorization': 'Bearer sk-test'}))
        self.assertEqual(post.call_args.kwargs['json']['model'], 'text-embedding-3-small')
        with mock.patch('requests.post', return_value=R(401, text='bad key')), self.assertRaises(RuntimeError) as cm: kbembed.make(s)(['x'])
        self.assertIn('turned the key away (401) - check the key on that card', str(cm.exception))

    def test_the_bedrock_card_embeds_with_titan_on_invoke_model(self):
        """Bedrock's OpenAI surface has no /embeddings; its API key is a bearer on InvokeModel, one passage a call."""
        s = MemoryStore()
        s.set_setting('kb_semantic', '1', 't'); s.set_setting('kb_embed_model', 'amazon.titan-embed-text-v2:0', 't')
        s.set_setting('kb_embed_card', str(self._ai(s, 'bedrock', {'base_url': 'https://bedrock-runtime.eu-west-1.amazonaws.com/openai/v1'})), 't')
        with mock.patch('requests.post', side_effect=[R(200, {'embedding': [1.0, 0.0]}), R(200, {'embedding': [0.0, 1.0]})]) as post:
            vs = kbembed.make(s)(['one', 'two'])
        self.assertEqual(post.call_args_list[0].args[0], 'https://bedrock-runtime.eu-west-1.amazonaws.com/model/amazon.titan-embed-text-v2%3A0/invoke')
        self.assertEqual(post.call_args_list[1].kwargs['json'], {'inputText': 'two'})
        self.assertEqual(post.call_args.kwargs['headers'], {'Authorization': 'Bearer sk-test'})
        self.assertEqual([list(kbembed.unpack(v)) for v in vs], [[1.0, 0.0], [0.0, 1.0]])

    def test_a_card_with_no_embeddings_or_no_key_says_the_way_on(self):
        s = MemoryStore()
        s.set_setting('kb_embed_card', str(self._ai(s, 'anthropic')), 't')
        with self.assertRaises(RuntimeError) as cm: kbembed.road(s)
        self.assertIn('has no embeddings endpoint - pick another embedder on the Knowledge base card', str(cm.exception))
        s.set_setting('kb_embed_card', str(self._ai(s, 'openai', secret='')), 't')
        with self.assertRaises(RuntimeError) as cm: kbembed.road(s)
        self.assertIn('no key saved', str(cm.exception))
        s.set_setting('kb_embed_card', '99999', 't')
        with self.assertRaises(RuntimeError) as cm: kbembed.road(s)
        self.assertIn('is gone', str(cm.exception))
        names = [c['name'] for c in kbstores.choices(s)['cards']]
        self.assertNotIn('openai', names)                                       # ...no key, not offered
        self._ai(s, 'openai'); names = [c['type'] for c in kbstores.choices(s)['cards']]
        self.assertIn('openai', names); self.assertNotIn('anthropic', names)


class LocalStoreTests(unittest.TestCase):
    def test_lancedb_is_installed_by_the_card_in_the_background(self):
        s, d = MemoryStore(), docs()
        c = card(s, 'lancedb', d)
        self.assertEqual(kbstores.packages(c), ('lancedb',)); self.assertEqual(kbstores.packages(card(s, 'builtin', d)), ())
        c = card(s, 'lancedb', d)
        with mock.patch.object(deps, 'fetch') as fetch, mock.patch('taskuary.readonce.connectors', return_value=[c]):
            deps.ensure(s)
        self.assertIn(mock.call('lancedb'), fetch.call_args_list)
        self.assertEqual(kbstores.status(s, c)['install']['state'] in ('ready', 'missing', 'installing', 'failed'), True)

    def test_lancedb_upsert_then_query_returns_the_passage_for_real(self):
        pytest.importorskip('lancedb')
        s, d = MemoryStore(), docs()
        emb = embedding(s); c = card(s, 'lancedb', d)
        with mock.patch.object(kbembed, 'make', return_value=emb), \
                mock.patch.object(kbembed, 'semantic_hits', side_effect=AssertionError('LanceDB answers, not the local scan')):
            r = kb.reindex(s, c['ConnectorId'])
            self.assertEqual((r['sent'], r['errors']), (2, []))
            hits = kb.search(s, 'time off')
            self.assertEqual([h['name'] for h in hits], ['leave.md'])
            st = kbstores.of(s, c)
            self.assertEqual(st._open().count_rows(), 2)
            (d / 'parking.md').unlink()
            r = kb.reindex(s, c['ConnectorId'])
            self.assertEqual((r['removed'], r['deleted']), (1, 1)); self.assertEqual(st._open().count_rows(), 1)
            self.assertIn('LanceDB on this machine', ' '.join(kbstores.test(s, c)))


if __name__ == '__main__': unittest.main()
