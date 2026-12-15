"""A Knowledge base card's VECTOR STORE: where its passages' vectors live and are searched (the owner, 2026-12-13: "Add vector DB providers -
open source (install locally) and closed source, with the ability to run embeddings"). Design and the research behind it:
docs/design/kb-providers.md.

The card picks one (`store` in its config); the embedder is the one the settings name (kbembed.road: a server, or an AI card of his):

  builtin       the vectors kbembed already keeps in Taskuary's SQLite (kb_vec), scanned brute force - as before, nothing new runs
  lancedb       LanceDB, open source, EMBEDDED: one pip wheel Taskuary installs in the background (deps.fetch, the card's packages) and
                opens in this process - no server, no port, no firewall prompt, no administrator, on Windows, macOS and Linux alike
  qdrant        a Qdrant he runs (its one binary, or Docker) or Qdrant Cloud - the same REST surface; `api-key` for the cloud
  pinecone      a Pinecone index by its host, `Api-Key`; an index with integrated embedding (`store_embeds`) is sent TEXT and embeds it
  azure_search  an Azure AI Search service, `api-key`; Taskuary makes its index on first use
  elastic       Elasticsearch - Elastic Cloud or his own - `Authorization: ApiKey`; a dense_vector index Taskuary makes, kNN search
  weaviate      Weaviate - Weaviate Cloud or his own - `Authorization: Bearer`; a collection Taskuary makes (vectorizer none), nearVector

ONE ROAD. The SQLite index stays the record of every passage (the walk, the FTS5 keyword index, kb_vec's vectors from the embedder) and
the store is its MIRROR: `sync` sends what the store does not hold as it reads now and deletes what the index dropped, by a ledger
(store.kb_sync) - so a reindex sends only the changed, switching the store never calls the embedder again (the vectors are kept here),
and switching the embedder or the model is a new target, re-sent whole. `hybrid` is the one search: the keyword hits fused (reciprocal
rank, kbembed.fuse) with each card's store's nearest passages; a store that cannot be reached is searched in the vectors kept here
instead, and the caller is told so (`said`).

WHAT LEAVES, AND WHY NO CARD (locked rule 9): sending passages to the store HE picked on this card, and deleting there what his index
dropped, is this card's own job - Taskuary's own store, kept where he chose, exactly as a reindex writes the SQLite index; it runs on his
Reindex and his scheduled kb_reindex, never on an agent's call. Nothing else is written anywhere: no store he did not pick is called, and
an agent's search_knowledge is a read. The embedder is sent passages only where he picked it (kbembed.make), scrubbed (redact.scrub).
"""
import json, re, time, zlib
from loguru import logger
from . import kbembed

KINDS = {'builtin': 'Built in (this machine)', 'lancedb': 'LanceDB (this machine, installed for you)',
         'qdrant': 'Qdrant (your server or Qdrant Cloud)', 'pinecone': 'Pinecone', 'azure_search': 'Azure AI Search',
         'elastic': 'Elasticsearch (Elastic Cloud or your own)', 'weaviate': 'Weaviate (Weaviate Cloud or your own)'}
BATCH = 64                         # passages per upsert: under every provider's request limit with 3072-dim vectors
TIMEOUT = (10, 120)                # a sync runs in the background
AZURE_API = '2024-07-01'
DOWN_SECS = 120                    # a store that just failed a search is not asked again inside this: a triage's searches cost seconds once, not each
_DOWN = {}                         # target -> (until, what it said)
PINECONE_API = '2025-04'


def cfg_of(c: dict) -> dict:
    try: return json.loads((c or {}).get('ConfigJson') or '{}') or {}
    except ValueError: return {}

def kind(cfg: dict) -> str:
    k = str((cfg or {}).get('store') or 'builtin').strip().lower()
    return k if k in KINDS else 'builtin'

def packages(c: dict) -> tuple:
    "What the card's store needs installed in this Python (deps.CARDS): LanceDB's wheel, or nothing."
    return ('lancedb',) if kind(cfg_of(c)) == 'lancedb' else ()

def _on(v) -> bool: return str(v or '').strip().lower() in ('1', 'true', 'yes', 'on')
def _slug(s: str) -> str: return re.sub(r'[^a-z0-9]+', '-', str(s).lower()).strip('-')[:40] or 'x'


class Refused(RuntimeError): pass


def _http(method: str, url: str, who: str, hint: str = '', **kw):
    """One call to a store, its failure in words with the way on: a key turned away, an address that is not there, the answer it gave."""
    import requests
    try: r = requests.request(method, url, timeout=kw.pop('timeout', TIMEOUT), **kw)
    except requests.RequestException as e:
        raise Refused(f'{who} could not be reached ({type(e).__name__}) - check its address on the Knowledge base card')
    if r.status_code in (401, 403): raise Refused(f'{who} turned the key away ({r.status_code}) - check the key on the Knowledge base card')
    if r.status_code == 404 and hint: raise Refused(f'{who}: {hint} (404)')
    if r.status_code >= 300: raise Refused(f'{who} answered {r.status_code}: {" ".join(str(r.text or "").split())[:200]}')
    return r


# ── the stores: upsert, delete, query, test - each the provider's own documented REST call (or LanceDB's Python API) ─────────────────
class Store:
    name, embeds = '', False             # embeds: the store turns text into vectors itself (it is sent text, never a vector)
    def __init__(self, c: dict, cfg: dict, model: str = ''):
        self.cid, self.cfg, self.model = c['ConnectorId'], cfg, model
        self.key = str(cfg.get('store_key') or '').strip()
        self.url = str(cfg.get('store_url') or '').strip().rstrip('/')
    @property
    def where(self) -> str: return self.url
    def target(self) -> str:
        return f"{self.cid}|{kind(self.cfg)}|{self.where}|{self.model if not self.embeds else 'server-side'}"
    def rows(self, rows: list) -> list:
        return [{'id': r['ChunkId'], 'text': r['Text'] or '', 'name': r['Name'] or '', 'path': r['Path'] or '', 'source': r['Source'] or '',
                 'seq': r['Seq'] or 0, 'connector': self.cid, **({} if self.embeds else {'vector': list(kbembed.unpack(r['Vec']))})} for r in rows]


class Lance(Store):
    name = 'LanceDB'
    @property
    def where(self) -> str:
        from . import config
        return str(config.home() / 'vectors' / 'lancedb')
    def _db(self):
        from . import deps
        return deps.need('lancedb', 'Knowledge base').connect(self.where)
    def _table(self, db): return f'kb_{self.cid}_{zlib.crc32(self.model.encode()):08x}'
    def _open(self, db=None):
        db = db or self._db()
        try: return db.open_table(self._table(db))
        except (ValueError, FileNotFoundError, OSError): return None
    def upsert(self, rows):
        db = self._db()
        t = self._open(db)
        if t is None: db.create_table(self._table(db), data=rows); return
        t.merge_insert('id').when_matched_update_all().when_not_matched_insert_all().execute(rows)
    def delete(self, ids):
        if (t := self._open()) is not None: t.delete(f"id IN ({','.join(str(int(i)) for i in ids)})")
    def query(self, vec, text, k):
        if (t := self._open()) is None: return []
        return [(int(r['id']), 1.0 - float(r['_distance'])) for r in t.search(list(vec)).distance_type('cosine').limit(k).select(['id']).to_list()]
    def test(self) -> str:
        t = self._open()
        return f'LanceDB on this machine ({self.where}): ' + (f'{t.count_rows()} passages' if t is not None else 'empty until the next Reindex')


class Qdrant(Store):
    name = 'Qdrant'
    def __init__(self, *a):
        super().__init__(*a)
        self.url = self.url or 'http://127.0.0.1:6333'
        self.coll = str(self.cfg.get('store_index') or '').strip() or f'taskuary-kb-{self.cid}-{_slug(self.model)}'
        self.hdr = {'api-key': self.key} if self.key else {}
    @property
    def where(self) -> str: return f'{self.url}/collections/{self.coll}'
    def _call(self, method, path, hint='', **kw):
        return _http(method, f'{self.url}{path}', f'Qdrant at {self.url}', hint, headers=self.hdr, **kw).json()
    def _ensure(self, dim: int):
        try: got = self._call('GET', f'/collections/{self.coll}', 'no such collection')
        except Refused as e:
            if '(404)' not in str(e): raise
            self._call('PUT', f'/collections/{self.coll}', json={'vectors': {'size': dim, 'distance': 'Cosine'}}); return
        size = (((got.get('result') or {}).get('config') or {}).get('params') or {}).get('vectors', {})
        size = size.get('size') if isinstance(size, dict) else None
        if size and size != dim:
            raise Refused(f'Qdrant collection {self.coll} holds {size}-dimension vectors and the embedder gives {dim} - name another '
                          'collection on the Knowledge base card, or pick the model it was made with')
    def upsert(self, rows):
        self._ensure(len(rows[0]['vector']))
        self._call('PUT', f'/collections/{self.coll}/points?wait=true', json={'points': [
            {'id': r['id'], 'vector': r['vector'], 'payload': {k: v for k, v in r.items() if k not in ('id', 'vector')}} for r in rows]})
    def delete(self, ids):
        try: self._call('POST', f'/collections/{self.coll}/points/delete?wait=true', 'no such collection', json={'points': list(ids)})
        except Refused as e:
            if '(404)' not in str(e): raise                       # ...a collection that is not there holds none of them
    def query(self, vec, text, k):
        got = self._call('POST', f'/collections/{self.coll}/points/query', 'no such collection - press Reindex on the Knowledge base card',
                         json={'query': list(vec), 'limit': k, 'filter': {'must': [{'key': 'connector', 'match': {'value': self.cid}}]}},
                         timeout=kbembed.QUERY_TIMEOUT)
        return [(int(p['id']), float(p['score'])) for p in (got.get('result') or {}).get('points', [])]
    def test(self) -> str:
        v = self._call('GET', '/').get('version', '')
        try: n = (self._call('GET', f'/collections/{self.coll}', 'no such collection').get('result') or {}).get('points_count')
        except Refused: n = None
        return f'Qdrant {v} at {self.url}: collection {self.coll} ' + (f'holds {n} passages' if n is not None else 'is made on the next Reindex')


class Pinecone(Store):
    name = 'Pinecone'
    def __init__(self, *a):
        super().__init__(*a)
        if self.url and not self.url.startswith('http'): self.url = f'https://{self.url}'
        self.ns = str(self.cfg.get('store_index') or '').strip() or f'taskuary-kb-{self.cid}'
        self.embeds = _on(self.cfg.get('store_embeds'))
        self.field = str(self.cfg.get('store_field') or 'text').strip()
        self.hdr = {'Api-Key': self.key, 'X-Pinecone-API-Version': PINECONE_API}
    @property
    def where(self) -> str: return f'{self.url}#{self.ns}'
    def _call(self, path, hint='', **kw):
        if not self.url: raise Refused("Pinecone needs its index's host (from the index's page in the Pinecone console) on the Knowledge base card")
        return _http('POST', f'{self.url}{path}', 'Pinecone', hint, headers={**self.hdr, **kw.pop('headers', {})}, **kw)
    def upsert(self, rows):
        meta = lambda r: {k: r[k] for k in ('name', 'path', 'source', 'seq', 'connector')}
        if self.embeds:
            body = '\n'.join(json.dumps({'_id': str(r['id']), self.field: r['text'], **meta(r)}) for r in rows)
            self._call(f'/records/namespaces/{self.ns}/upsert', data=body.encode(), headers={'Content-Type': 'application/x-ndjson'})
        else: self._call('/vectors/upsert', json={'namespace': self.ns, 'vectors': [{'id': str(r['id']), 'values': r['vector'], 'metadata': meta(r)} for r in rows]})
    def delete(self, ids):
        try: self._call('/vectors/delete', 'no such namespace', json={'namespace': self.ns, 'ids': [str(i) for i in ids]})
        except Refused as e:
            if '(404)' not in str(e): raise
    def query(self, vec, text, k):
        if self.embeds:
            got = self._call(f'/records/namespaces/{self.ns}/search', json={'query': {'inputs': {'text': text[:kbembed.QUERY_CHARS]}, 'top_k': k}},
                             timeout=kbembed.QUERY_TIMEOUT).json()
            return [(int(h['_id']), float(h.get('_score') or 0)) for h in (got.get('result') or {}).get('hits', [])]
        got = self._call('/query', json={'namespace': self.ns, 'vector': list(vec), 'topK': k}, timeout=kbembed.QUERY_TIMEOUT).json()
        return [(int(m['id']), float(m.get('score') or 0)) for m in got.get('matches', [])]
    def test(self) -> str:
        st = self._call('/describe_index_stats', json={}).json()
        n = ((st.get('namespaces') or {}).get(self.ns) or {}).get('vectorCount', 0)
        return (f"Pinecone index at {self.url}: {st.get('dimension')} dimensions, namespace {self.ns} holds {n} passages"
                + (' - it embeds the text itself' if self.embeds else ''))
    def dimension(self):
        return None if self.embeds else self._call('/describe_index_stats', json={}).json().get('dimension')


class AzureSearch(Store):
    name = 'Azure AI Search'
    def __init__(self, *a):
        super().__init__(*a)
        if self.url and not self.url.startswith('http'): self.url = f'https://{self.url}.search.windows.net'
        self.index = str(self.cfg.get('store_index') or '').strip() or f'taskuary-kb-{self.cid}-{_slug(self.model)}'
    @property
    def where(self) -> str: return f'{self.url}/indexes/{self.index}'
    def _call(self, method, path, hint='', **kw):
        if not self.url: raise Refused('Azure AI Search needs its endpoint (https://<service>.search.windows.net) on the Knowledge base card')
        sep = '&' if '?' in path else '?'
        return _http(method, f'{self.url}{path}{sep}api-version={AZURE_API}', 'Azure AI Search', hint, headers={'api-key': self.key}, **kw)
    def _ensure(self, dim: int):
        try: self._call('GET', f'/indexes/{self.index}', 'no such index'); return
        except Refused as e:
            if '(404)' not in str(e): raise
        f = lambda n, t='Edm.String', **o: {'name': n, 'type': t, **o}
        self._call('PUT', f'/indexes/{self.index}', json={'name': self.index, 'fields': [
            f('id', key=True, filterable=True), f('content', searchable=True), f('name', searchable=True), f('path'), f('source', filterable=True),
            f('seq', 'Edm.Int32'), f('connector', 'Edm.Int32', filterable=True),
            f('vector', 'Collection(Edm.Single)', searchable=True, retrievable=False, dimensions=dim, vectorSearchProfile='taskuary')],
            'vectorSearch': {'algorithms': [{'name': 'hnsw', 'kind': 'hnsw', 'hnswParameters': {'metric': 'cosine'}}],
                             'profiles': [{'name': 'taskuary', 'algorithm': 'hnsw'}]}})
    def _docs(self, docs):
        got = self._call('POST', f'/indexes/{self.index}/docs/index', json={'value': docs}).json()
        bad = [v for v in got.get('value', []) if not v.get('status')]
        if bad: raise Refused(f"Azure AI Search did not take {len(bad)} of {len(docs)}: {bad[0].get('errorMessage') or bad[0].get('statusCode')}")
    def upsert(self, rows):
        self._ensure(len(rows[0]['vector']))
        self._docs([{'@search.action': 'mergeOrUpload', 'id': str(r['id']), 'content': r['text'], 'vector': r['vector'],
                     **{k: r[k] for k in ('name', 'path', 'source', 'seq', 'connector')}} for r in rows])
    def delete(self, ids):
        try: self._docs([{'@search.action': 'delete', 'id': str(i)} for i in ids])
        except Refused as e:
            if '(404)' not in str(e): raise
    def query(self, vec, text, k):
        got = self._call('POST', f'/indexes/{self.index}/docs/search', 'no such index - press Reindex on the Knowledge base card', json={
            'vectorQueries': [{'kind': 'vector', 'vector': list(vec), 'fields': 'vector', 'k': k}], 'top': k, 'select': 'id',
            'filter': f'connector eq {int(self.cid)}'}, timeout=kbembed.QUERY_TIMEOUT).json()
        # ...its score for a cosine field is 1/(1 + cosine distance): said back as the similarity the floor reads
        return [(int(v['id']), 2.0 - 1.0 / float(v['@search.score'])) for v in got.get('value', []) if v.get('@search.score')]
    def test(self) -> str:
        try: n = self._call('GET', f'/indexes/{self.index}/docs/$count', 'no such index').text.strip().lstrip('﻿')
        except Refused as e:
            if '(404)' not in str(e): raise
            self._call('GET', '/indexes', json=None); n = None
        return f'Azure AI Search at {self.url}: index {self.index} ' + (f'holds {n} passages' if n is not None else 'is made on the next Reindex')


class Elastic(Store):
    name = 'Elasticsearch'
    def __init__(self, *a):
        super().__init__(*a)
        self.url = self.url or 'http://127.0.0.1:9200'
        self.index = (str(self.cfg.get('store_index') or '').strip() or f'taskuary-kb-{self.cid}-{_slug(self.model)}').lower()
        self.hdr = {'Authorization': f'ApiKey {self.key}'} if self.key else {}
    @property
    def where(self) -> str: return f'{self.url}/{self.index}'
    def _call(self, method, path, hint='', **kw):
        return _http(method, f'{self.url}{path}', f'Elasticsearch at {self.url}', hint, headers={**self.hdr, **kw.pop('headers', {})}, **kw)
    def _ensure(self, dim: int):
        try: self._call('GET', f'/{self.index}/_mapping', 'no such index'); return
        except Refused as e:
            if '(404)' not in str(e): raise
        kw = lambda t: {'type': t}
        self._call('PUT', f'/{self.index}', json={'mappings': {'properties': {
            'vector': {'type': 'dense_vector', 'dims': dim, 'index': True, 'similarity': 'cosine'}, 'content': kw('text'), 'name': kw('text'),
            'path': kw('keyword'), 'source': kw('keyword'), 'seq': kw('integer'), 'connector': kw('integer')}}})
    def _bulk(self, lines: list):
        body = ''.join(json.dumps(x) + '\n' for x in lines).encode()
        got = self._call('POST', '/_bulk?refresh=wait_for', data=body, headers={'Content-Type': 'application/x-ndjson'}).json()
        bad = [i for it in got.get('items', []) for i in it.values() if i.get('error') and i.get('status') != 404]
        if bad: raise Refused(f"Elasticsearch did not take {len(bad)}: {(bad[0]['error'] or {}).get('reason', bad[0]['error'])}")
    def upsert(self, rows):
        self._ensure(len(rows[0]['vector']))
        self._bulk([x for r in rows for x in ({'index': {'_index': self.index, '_id': str(r['id'])}},
                                               {'content': r['text'], **{k: r[k] for k in ('vector', 'name', 'path', 'source', 'seq', 'connector')}})])
    def delete(self, ids): self._bulk([{'delete': {'_index': self.index, '_id': str(i)}} for i in ids])
    def query(self, vec, text, k):
        got = self._call('POST', f'/{self.index}/_search', 'no such index - press Reindex on the Knowledge base card', json={
            'knn': {'field': 'vector', 'query_vector': list(vec), 'k': k, 'num_candidates': max(50, k * 4),
                    'filter': {'term': {'connector': self.cid}}}, 'size': k, '_source': False}, timeout=kbembed.QUERY_TIMEOUT).json()
        # ...its score for a cosine field is (1 + cosine) / 2: said back as the similarity the floor reads
        return [(int(h['_id']), 2.0 * float(h['_score']) - 1.0) for h in (got.get('hits') or {}).get('hits', [])]
    def test(self) -> str:
        v = ((self._call('GET', '/').json().get('version')) or {}).get('number', '')
        try: n = self._call('GET', f'/{self.index}/_count', 'no such index').json().get('count')
        except Refused: n = None
        return f'Elasticsearch {v} at {self.url}: index {self.index} ' + (f'holds {n} passages' if n is not None else 'is made on the next Reindex')


class Weaviate(Store):
    name = 'Weaviate'
    def __init__(self, *a):
        super().__init__(*a)
        self.url = self.url or 'http://127.0.0.1:8080'
        if not self.url.startswith('http'): self.url = f'https://{self.url}'
        own = re.sub(r'[^A-Za-z0-9]', '', str(self.cfg.get('store_index') or ''))
        self.cls = (own[:1].upper() + own[1:]) if own else f'TaskuaryKb{self.cid}X{zlib.crc32(self.model.encode()):08x}'
        self.hdr = {'Authorization': f'Bearer {self.key}'} if self.key else {}
    @property
    def where(self) -> str: return f'{self.url}/{self.cls}'
    def _call(self, method, path, hint='', **kw):
        return _http(method, f'{self.url}{path}', f'Weaviate at {self.url}', hint, headers=self.hdr, **kw)
    def _uuid(self, i) -> str:
        import uuid
        return str(uuid.uuid5(uuid.NAMESPACE_URL, f'taskuary-kb/{self.cid}/{int(i)}'))
    def _ensure(self):
        try: self._call('GET', f'/v1/schema/{self.cls}', 'no such collection'); return
        except Refused as e:
            if '(404)' not in str(e): raise
        p = lambda n, t: {'name': n, 'dataType': [t]}
        self._call('POST', '/v1/schema', json={'class': self.cls, 'vectorizer': 'none', 'vectorIndexConfig': {'distance': 'cosine'}, 'properties': [
            p('content', 'text'), p('name', 'text'), p('path', 'text'), p('source', 'text'), p('seq', 'int'), p('connector', 'int'), p('chunk', 'int')]})
    def upsert(self, rows):
        self._ensure()
        got = self._call('POST', '/v1/batch/objects', json={'objects': [
            {'class': self.cls, 'id': self._uuid(r['id']), 'vector': r['vector'],
             'properties': {'content': r['text'], 'chunk': r['id'], **{k: r[k] for k in ('name', 'path', 'source', 'seq', 'connector')}}} for r in rows]}).json()
        bad = [o for o in (got if isinstance(got, list) else []) if ((o.get('result') or {}).get('errors'))]
        if bad: raise Refused(f"Weaviate did not take {len(bad)}: {bad[0]['result']['errors']}")
    def delete(self, ids):
        for i in ids:
            try: self._call('DELETE', f'/v1/objects/{self.cls}/{self._uuid(i)}', 'not there')
            except Refused as e:
                if '(404)' not in str(e): raise
    def query(self, vec, text, k):
        q = (f'{{ Get {{ {self.cls}(nearVector: {{vector: {json.dumps([float(x) for x in vec])}}}, limit: {int(k)}, '
             f'where: {{path: ["connector"], operator: Equal, valueInt: {int(self.cid)}}}) {{ chunk _additional {{ distance }} }} }} }}')
        got = self._call('POST', '/v1/graphql', json={'query': q}, timeout=kbembed.QUERY_TIMEOUT).json()
        if got.get('errors'): raise Refused(f"Weaviate: {got['errors'][0].get('message', got['errors'][0])}")
        return [(int(o['chunk']), 1.0 - float(o['_additional']['distance'])) for o in ((got.get('data') or {}).get('Get') or {}).get(self.cls) or []]
    def test(self) -> str:
        v = self._call('GET', '/v1/meta').json().get('version', '')
        try: self._call('GET', f'/v1/schema/{self.cls}', 'no such collection'); made = True
        except Refused: made = False
        return f'Weaviate {v} at {self.url}: collection {self.cls} ' + ('is there' if made else 'is made on the next Reindex')


ROADS = {'lancedb': Lance, 'qdrant': Qdrant, 'pinecone': Pinecone, 'azure_search': AzureSearch, 'elastic': Elastic, 'weaviate': Weaviate}


def of(store, c: dict, model: str = None):
    "The card's store, or None for the built-in one. `model`: the embedder's (read from the settings when not given)."
    cfg = cfg_of(c)
    road = ROADS.get(kind(cfg))
    if not road: return None
    if model is None: model = (store.get_setting('kb_embed_model') or kbembed.DEFAULT_MODEL).strip() if kbembed.enabled(store) else ''
    return road(c, cfg, model)


# ── keeping it in step ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def sync(store, c: dict, res: dict) -> None:
    """Mirror card `c`'s passages into its store: delete there what the index dropped, send what it does not hold as it reads now. What
    went and what did not are counted into `res` (`sent`, `deleted`, `errors`) - a reindex's answer and the card's last run."""
    s = of(store, c)
    if s is None: return
    if not s.embeds and not s.model:
        res['errors'].append(f'{s.name}: no embedder is picked, so nothing was sent to it - pick one on the Knowledge base card'); return
    t0, target = time.time(), s.target()
    store.kb_sync_forget(c['ConnectorId'], target)
    sent = deleted = 0
    try:
        gone = store.kb_sync_gone(c['ConnectorId'], target)
        for i in range(0, len(gone), BATCH):
            s.delete(gone[i:i + BATCH]); store.kb_sync_mark(target, dropped=gone[i:i + BATCH]); deleted += len(gone[i:i + BATCH])
        last = None
        while (rows := store.kb_sync_owed(c['ConnectorId'], target, '' if s.embeds else s.model, BATCH)):
            if [r['ChunkId'] for r in rows] == last: raise RuntimeError('the same passages came back owed after they were sent')
            last = [r['ChunkId'] for r in rows]
            s.upsert(s.rows(rows)); store.kb_sync_mark(target, sent=[(r['ChunkId'], r['Hash']) for r in rows]); sent += len(rows)
        _DOWN.pop(target, None)                     # ...it answered: a search asks it again at once, not after a failure's pause
    except Exception as e:
        from . import deps
        e = deps.missing(e, 'Knowledge base') or e
        res['errors'].append(f'{s.name}: {e}'); logger.warning(f'knowledge: {s.name} sync of card {c["ConnectorId"]} stopped - {e}')
    res['sent'] = res.get('sent', 0) + sent; res['deleted'] = res.get('deleted', 0) + deleted
    owed = 0 if s.embeds else len(store.kb_sync_owed(c['ConnectorId'], target, '', 1))
    if owed and not any(s.name in e for e in res['errors']):
        res['errors'].append(f'{s.name}: some passages have no vector from {s.model} yet - the next Reindex sends them once the embedder answers')
    logger.info(f'knowledge: {s.name} for card {c["ConnectorId"]}: {sent} sent, {deleted} deleted in {int((time.time() - t0) * 1000)}ms')


# ── the one search ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _one_per_doc(store, near: list, limit: int) -> list:
    hits, seen = [], set()
    for h in store.kb_chunk_hits([c for c, _ in near]):
        if h['doc_id'] not in seen: seen.add(h['doc_id']); hits.append(h)
        if len(hits) >= limit: break
    return hits


def hybrid(store, text: str, keyword: list, limit: int, connector_id=None, said: list = None) -> list:
    """Keyword hits merged with each card's nearest passages by reciprocal rank fusion, per document. A document both found keeps the
    keyword passage (its snippet shows the match); one only meaning found shows its nearest passage. An embedder that cannot be reached,
    or a store that cannot be searched, leaves what still answers - the vectors kept here, the keyword hits - and says why in `said`:
    meaning adds recall, it is never a way for search to fail."""
    said = [] if said is None else said
    if not (text or '').strip(): return keyword
    from . import knowledge
    cards = knowledge.cards(store, connector_id)
    stores = {c['ConnectorId']: of(store, c) for c in cards}
    if not kbembed.enabled(store) and not any(s and s.embeds for s in stores.values()): return keyword
    emb = qv = None
    if kbembed.enabled(store):
        try:
            emb = kbembed.make(store, kbembed.QUERY_TIMEOUT)             # inline: seconds, not a reindex's minutes
            qv = kbembed.unpack(emb([text[:kbembed.QUERY_CHARS]])[0])
        except Exception as e:
            logger.warning(f'knowledge: semantic search unavailable, keyword results only - {e}')
            said.append(f'the embedder could not be reached ({e}) - these are keyword matches only'); emb = qv = None
    lists, floor = [], kbembed.floor(store)
    if all(s is None for s in stores.values()):                     # ...every card built in: one scan, as it always was
        cards, lists = [], [kbembed.semantic_hits(store, emb, text, limit, connector_id, qv)] if qv is not None else []
    for c in cards:
        s, cid = stores[c['ConnectorId']], c['ConnectorId']
        local = lambda: kbembed.semantic_hits(store, emb, text, limit, cid, qv) if qv is not None else []
        if s is None: lists.append(local()); continue
        if qv is None and not s.embeds: continue
        try:
            if (down := _DOWN.get(s.target())) and down[0] > time.time(): raise Refused(down[1])
            lists.append(_one_per_doc(store, [n for n in s.query(qv, text, limit * 4) if n[1] >= floor], limit))
            _DOWN.pop(s.target(), None)
        except Exception as e:
            if not (down and down[0] > time.time()):
                _DOWN[s.target()] = (time.time() + DOWN_SECS, str(e)); logger.warning(f'knowledge: {s.name} search failed - {e}')
            said.append(f'{s.name} could not be searched ({e})' + (' - these come from the vectors kept on this machine and keyword matches'
                                                                    if qv is not None else ' - these are keyword matches only'))
            lists.append(local())
    near = [h for lst in lists for h in lst]
    if not near: return keyword
    by_doc = {h['doc_id']: h for h in near}
    by_doc.update({h['doc_id']: h for h in keyword})
    fused = kbembed.fuse([h['doc_id'] for h in keyword], *[[h['doc_id'] for h in lst] for lst in lists])
    return [{**by_doc[d], 'score': round(sc, 4)} for d, sc in fused[:limit]]


# ── what the card shows ────────────────────────────────────────────────────────────────────────────────────────────────────────
def status(store, c: dict) -> dict:
    "The card's store and embedder, in words, from the settings and the ledger - a read: nothing is called."
    cfg, emb = cfg_of(c), None
    k, s = kind(cfg), of(store, c)
    if kbembed.enabled(store):
        try: emb = kbembed.road(store)[2]
        except RuntimeError as e: emb = str(e)
    out = {'store': k, 'name': KINDS[k], 'embedder': emb, 'model': (store.get_setting('kb_embed_model') or '') if emb else '',
           'embeds': bool(s and s.embeds)}
    if s is not None:
        try: out.update(where=s.where, held=store.kb_sync_count(s.target()))
        except Exception as e: out.update(where='', held=0, why=str(e))
    if k == 'lancedb':
        from . import deps
        out['install'] = deps.state('lancedb')
    return out


def choices(store) -> dict:
    "What the card offers: the stores, and his AI cards that have an embeddings surface and a key (Ollama needs none)."
    from . import llm
    cards = [{'id': c['ConnectorId'], 'name': c.get('Name') or c['Type'], 'type': c['Type']} for c in store.list_connectors()
             if c['Type'] in llm.AI_TYPES and c['Type'] not in kbembed.NO_EMBEDDINGS and (c.get('HasSecret') or c['Type'] == 'ollama')]
    return {'stores': KINDS, 'cards': cards}


def test(store, c: dict) -> list:
    """The card's Test lines for its embedder and its store: each one called once, read-only (the embedder is asked for one word's
    vector, the store for what it holds). Raises what a line could not get past - a missing LanceDB as deps.Missing, so the card offers
    its Install."""
    out, s = [], of(store, c)
    dim = None
    if kbembed.enabled(store):
        emb = kbembed.make(store, kbembed.QUERY_TIMEOUT)
        dim = len(kbembed.unpack(emb(['test'])[0]))
        out.append(f'embedder: {kbembed.road(store)[2]}, {emb.model}, {dim} dimensions')
    if s is None: return out
    if not s.embeds and dim is None: raise RuntimeError(f'{s.name} needs an embedder - pick one on the Knowledge base card')
    out.append(s.test())
    if isinstance(s, Pinecone) and dim and (have := s.dimension()) and have != dim:
        raise RuntimeError(f'the Pinecone index takes {have}-dimension vectors and the embedder gives {dim} - make an index of {dim}, or pick a model of {have}')
    return out
