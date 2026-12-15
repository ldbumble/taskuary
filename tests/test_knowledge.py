"""The knowledge base: documents indexed into the store behind FTS5, searched by reports, agents
and the reply drafter. Office files are built in-test (they are zips of XML); SharePoint is a
mocked Graph; nothing here needs a library beyond the store."""
import io, json, os, shutil, sys, time, unittest, zipfile
from pathlib import Path
from unittest import mock
from fastapi.testclient import TestClient
from taskuary import context, knowledge as kb, reports, server
from taskuary.store import MemoryStore

c = TestClient(server.app)


def _zip(parts: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        for n, s in parts.items(): z.writestr(n, s)
    return buf.getvalue()

def docx(*paras):
    body = ''.join(f'<w:p><w:r><w:t>{p}</w:t></w:r></w:p>' for p in paras)
    return _zip({'word/document.xml': f'<?xml version="1.0"?><w:document><w:body>{body}</w:body></w:document>'})

def pptx(*slides):
    parts = {f'ppt/slides/slide{i + 1}.xml': f'<p:sld><p:txBody><a:p><a:r><a:t>{s}</a:t></a:r></a:p></p:txBody></p:sld>' for i, s in enumerate(slides)}
    return _zip(parts)

def _card(s, cfg: dict):
    cid = s.get_connector_by_type('knowledge')['ConnectorId']
    s.save_connector({'ConnectorId': cid, 'Active': 1, 'ConfigJson': json.dumps(cfg)}, 't')
    return cid


class ExtractTests(unittest.TestCase):
    def test_office_files_are_zips_of_xml_and_need_no_library(self):
        self.assertEqual(kb.extract('a.docx', docx('Refund policy', 'Residents are refunded within 30 days.')),
                         'Refund policy\nResidents are refunded within 30 days.')
        self.assertEqual(kb.extract('deck.pptx', pptx('Slide one', 'Slide two')), 'Slide one\n\nSlide two')
        # xlsx without openpyxl: the shared strings are every text cell, still searchable
        with mock.patch.dict(sys.modules, {'openpyxl': None}):
            data = _zip({'xl/sharedStrings.xml': '<sst><si><t>Unit</t></si><si><t>Rent</t></si></sst>'})
            self.assertEqual(kb.extract('book.xlsx', data), 'Unit\nRent')

    def test_html_text_and_unsupported_kinds(self):
        self.assertEqual(kb.extract('p.html', b'<html><style>x{}</style><body><h1>Title</h1><p>Body &amp; more</p><script>1</script></body></html>'),
                         'Title\nBody & more')
        self.assertEqual(kb.extract('n.md', 'hello\x00 world\n\n\n\nagain'.encode()), 'hello world\n\nagain')
        with self.assertRaises(kb.Unsupported): kb.extract('movie.mp4', b'')
        with mock.patch.dict(sys.modules, {'pypdf': None}), self.assertRaises(kb.Unsupported) as cm: kb.extract('f.pdf', b'%PDF')
        self.assertIn('pip install pypdf', str(cm.exception))

    def test_chunks_are_passages_with_overlap(self):
        text = '\n\n'.join(f'Paragraph {i}. ' + 'word ' * 60 for i in range(12))
        parts = kb.chunk(text, size=600, overlap=100)
        self.assertGreater(len(parts), 3)
        self.assertTrue(all(len(p) <= 700 for p in parts))
        self.assertTrue(all(w in ' '.join(parts) for w in ('Paragraph 0', 'Paragraph 11')))
        self.assertIn(parts[0][-40:].split()[-1], parts[1])              # the tail of one is in the next
        self.assertEqual(kb.chunk('   '), [])


class StoreTests(unittest.TestCase):
    def test_put_search_prune_and_count(self):
        s = MemoryStore()
        self.assertTrue(s.kb_fts)
        d1 = s.kb_put({'ConnectorId': 1, 'Source': 'folder:/docs', 'Path': 'refunds.md', 'Name': 'refunds.md', 'Modified': 'm', 'Size': 3, 'Chars': 30},
                      ['Resident refunds are approved by the business office within thirty days.', 'Unrelated passage about parking.'])
        s.kb_put({'ConnectorId': 1, 'Source': 'folder:/docs', 'Path': 'parking.md', 'Name': 'parking.md', 'Modified': 'm', 'Size': 3, 'Chars': 30},
                 ['Parking permits are issued at the front desk.'])
        self.assertEqual(s.kb_count(), {'docs': 2, 'chunks': 3})
        hits = kb.search(s, 'how are resident refunds approved?')
        self.assertEqual([h['name'] for h in hits], ['refunds.md'])                  # one hit per document, the best passage
        # the whole passage, not FTS5's 48-token cut: "anything over …" lost what the limit was for (2026-10-06)
        self.assertIn('approved by the business office within thirty days.', hits[0]['snippet']); self.assertEqual(hits[0]['seq'], 0)
        # replacing a document replaces its passages; pruning drops what a walk no longer sees
        s.kb_put({'ConnectorId': 1, 'Source': 'folder:/docs', 'Path': 'refunds.md', 'Name': 'refunds.md', 'Modified': 'm2', 'Size': 4, 'Chars': 9}, ['new text'])
        self.assertEqual(s.kb_count(1), {'docs': 2, 'chunks': 2})
        self.assertEqual(kb.search(s, 'resident refunds'), [])
        self.assertEqual(s.kb_prune(1, 'folder:/docs', {'refunds.md'}), 1)
        self.assertEqual([d['Path'] for d in s.kb_docs()], ['refunds.md'])
        self.assertEqual(kb.search(s, ''), []); self.assertEqual(kb.search(s, 'the and of'), [])   # nothing distinctive: no query

    def test_search_survives_a_sqlite_without_fts5(self):
        s = MemoryStore(); s.kb_fts = False
        s.kb_put({'ConnectorId': 1, 'Source': 'x', 'Path': 'a.txt', 'Name': 'a.txt', 'Modified': 'm', 'Size': 1, 'Chars': 1}, ['The invoice cadence is monthly.'])
        self.assertEqual([h['name'] for h in kb.search(s, 'invoice cadence')], ['a.txt'])

    def test_query_quotes_words_so_text_is_never_fts_syntax(self):
        q = kb._query('refund policy (NEAR "quotes") AND or NOT the')
        self.assertEqual(q, '"refund" OR "policy" OR "near" OR "quotes"')


class ReindexTests(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore()
        self.tmp = Path(os.environ['TASKUARY_HOME']) / f'kb-{time.time_ns()}'; (self.tmp / 'sub').mkdir(parents=True)
        (self.tmp / 'policy.docx').write_bytes(docx('Refund policy', 'Residents are refunded within thirty days of move-out.'))
        (self.tmp / 'sub' / 'notes.md').write_text('Parking permits come from the front desk.', encoding='utf-8')
        (self.tmp / 'ignore.mp4').write_bytes(b'\x00' * 10)
        (self.tmp / 'empty.txt').write_text('', encoding='utf-8')
        self.cid = _card(self.s, {'folders': str(self.tmp)})

    def test_a_folder_is_indexed_once_and_only_changes_are_reread(self):
        r = kb.reindex(self.s, self.cid)
        self.assertEqual((r['indexed'], r['skipped'], r['removed'], r['docs'], r['sources']), (2, 1, 0, 2, 1))   # the empty file is skipped
        self.assertEqual(r['errors'], [])
        self.assertEqual(sorted(d['Path'] for d in self.s.kb_docs(self.cid)), ['policy.docx', 'sub/notes.md'])
        r2 = kb.reindex(self.s, self.cid)
        self.assertEqual((r2['indexed'], r2['unchanged']), (0, 2))
        (self.tmp / 'sub' / 'notes.md').unlink()
        (self.tmp / 'new.txt').write_text('Move-out inspections happen on the last day.', encoding='utf-8')
        r3 = kb.reindex(self.s, self.cid)
        self.assertEqual((r3['indexed'], r3['unchanged'], r3['removed'], r3['docs']), (1, 1, 1, 2))
        last = json.loads(self.s.get_settings()[f'kb_last:{self.cid}'])
        self.assertEqual(last['docs'], 2); self.assertIn('at', last)
        self.assertIn('folder:', kb.test(self.s, self.s.get_connector(self.cid)))
        self.assertIn('2 documents', kb.test(self.s, self.s.get_connector(self.cid)))

    def test_the_report_and_tool_types_run_off_the_store(self):
        kb.reindex(self.s, self.cid)
        cfg = reports.resolve_cfg(self.s, {'type': 'kb_search', 'query': 'when are residents refunded?'})
        head, body = reports.REGISTRY['kb_search'](cfg)
        self.assertIn('1 passage for', head)
        row = json.loads(body.splitlines()[0])
        self.assertEqual(row['name'], 'policy.docx'); self.assertIn('refund', row['passage'].lower())
        head, _ = reports.REGISTRY['kb_search'](reports.resolve_cfg(self.s, {'type': 'kb_search', 'query': 'zebra giraffe'}))
        self.assertIn('nothing matched in 2 indexed documents', head)
        head, body = reports.REGISTRY['kb_reindex'](reports.resolve_cfg(self.s, {'type': 'kb_reindex'}))
        self.assertIn('0 indexed, 2 unchanged', head); self.assertEqual(json.loads(body)['docs'], 2)
        with self.assertRaises(RuntimeError): reports.REGISTRY['kb_search'](reports.resolve_cfg(self.s, {'type': 'kb_search'}))
        self.assertEqual(reports.card_of('kb_search'), 'knowledge')

    def test_the_block_feeds_prompts_only_when_something_is_indexed(self):
        self.assertEqual(kb.block(self.s, 'refunds'), '')
        kb.reindex(self.s, self.cid)
        b = kb.block(self.s, 'A resident asks when the refund arrives after move-out')
        self.assertIn('policy.docx', b)
        self.assertEqual(kb.block(self.s, 'zebra'), '')
        # the agent's context file carries it for a thread that touches the documents
        tid = self.s.create_task({'Title': 'refund after move-out', 'Kind': 'coding'}, 'o')
        mid = self.s.add_message({'TaskId': tid, 'Channel': 'email', 'Subject': 'resident refund', 'BodyText': 'When is the refund paid after move-out?',
                                  'FromEmail': 'a@b.test', 'FromName': 'A', 'SentAt': '2026-08-30 10:00', 'Status': 'new'})
        self.s.update_task(tid, {'TrustedThrough': mid}, 'owner')      # a sender he trusts: a stranger's words reach no agent (origin.withheld)
        self.assertIn('policy.docx', context.build(self.s, tid))


class SharePointWalkTests(unittest.TestCase):
    def test_a_library_folder_is_walked_recursively_and_paged(self):
        s = MemoryStore()
        cid = _card(s, {'sharepoint_paths': 'Shared Documents/Policies', 'site': 'contoso.sharepoint.com/sites/Ops'})
        pages = {
            "root:/Shared Documents/Policies:/children?$top=200": {'value': [
                {'id': 'f1', 'name': 'Refunds.docx', 'file': {}, 'size': 10, 'lastModifiedDateTime': '2026-08-01T10:00:00Z'},
                {'id': 'd1', 'name': 'Old', 'folder': {}}], '@odata.nextLink': 'https://graph.microsoft.com/v1.0/NEXT'},
            'NEXT': {'value': [{'id': 'f2', 'name': 'skip.mp4', 'file': {}, 'size': 5}]},
            "root:/Shared Documents/Policies/Old:/children?$top=200": {'value': [
                {'id': 'f3', 'name': 'Archive.md', 'file': {}, 'size': 7, 'lastModifiedDateTime': '2025-01-01T00:00:00Z'}]},
        }
        content = {'f1': docx('Refunds within thirty days.'), 'f3': b'Archived parking rules.'}
        class R:
            def __init__(self, code, j=None, content=b''): self.status_code, self._j, self.content, self.text = code, j, content, ''
            def json(self): return self._j
        def get(url, headers=None, **kw):
            self.assertEqual(headers['Authorization'], 'Bearer TOK')
            if '/items/' in url: return R(200, content=content[url.split('/items/')[1].split('/')[0]])
            key = url.split('/drive/', 1)[1] if '/drive/' in url else url.rsplit('/', 1)[1]
            return R(200, pages[key])
        with mock.patch('taskuary.sharepoint.sharepoint_connection', return_value={'client_id': 'x', 'client_secret': 'y'}), \
             mock.patch('taskuary.sharepoint._token', return_value='TOK'), \
             mock.patch('taskuary.sharepoint.site_id', return_value='SITE'), \
             mock.patch('requests.get', side_effect=get):
            r = kb.reindex(s, cid)
        self.assertEqual((r['indexed'], r['docs'], r['errors']), (2, 2, []))
        self.assertEqual(sorted(d['Path'] for d in s.kb_docs(cid)), ['Old/Archive.md', 'Refunds.docx'])
        self.assertEqual(s.kb_docs(cid)[1]['Modified'], '2026-08-01 10:00:00')
        self.assertEqual([h['path'] for h in kb.search(s, 'thirty days refunds')], ['Refunds.docx'])

    def test_a_source_that_fails_is_reported_not_fatal(self):
        s = MemoryStore()
        cid = _card(s, {'folders': str(Path(os.environ['TASKUARY_HOME']) / 'does-not-exist')})
        r = kb.reindex(s, cid)
        self.assertEqual(r['indexed'], 0); self.assertIn('folder does not exist', r['errors'][0])
        with self.assertRaises(RuntimeError): kb.test(s, {**s.get_connector(cid), 'ConfigJson': '{}'})


class ApiTests(unittest.TestCase):
    def test_reindex_search_and_the_agent_tool(self):
        s = server.store
        tmp = Path(os.environ['TASKUARY_HOME']) / f'kbapi-{time.time_ns()}'; tmp.mkdir()
        (tmp / 'handbook.txt').write_text('Visiting hours end at nine in the evening.', encoding='utf-8')
        cid = _card(s, {'folders': str(tmp)})
        j = c.post('/api/knowledge/reindex', json={'connector_id': cid}).json()
        self.assertTrue(j['ok']); self.assertEqual(j['indexed'], 1)
        hits = c.get('/api/knowledge/search', params={'q': 'when do visiting hours end', 'connector_id': cid}).json()['data']
        self.assertEqual([h['name'] for h in hits], ['handbook.txt'])
        r = c.post('/api/tools/run', json={'type': 'kb_search', 'query': 'visiting hours'})
        self.assertEqual(r.status_code, 200, r.text); self.assertIn('handbook.txt', r.json()['output'])
        self.assertEqual(c.post('/api/connectors/{}/test'.format(cid)).json()['ok'], True)
        # the card is on the catalog with report+tool roles, and the doc block tells agents the type exists
        card = next(x for x in c.get('/api/connectors').json()['data'] if x['Type'] == 'knowledge')
        self.assertEqual((card['Name'], card['Roles']), ('Knowledge base', 'report,tool'))
        from taskuary import docsync
        self.assertIn('kb_search', docsync._kinds(card))     # the SOUL.md tool line names the type while the card is on (tool_cards)


class _R:
    "One answer of a mocked vendor: JSON, bytes, or a 302 to a download address."
    def __init__(self, j=None, content=b'', code=200, to=''):
        self.status_code, self._j, self.content, self.text, self.headers = (302 if to else code), j, content, json.dumps(j) if j is not None else '', {'Location': to}
    def json(self):
        if self._j is None: raise ValueError('not json')
        return self._j


class ConnectedSourceTests(unittest.TestCase):
    """THE OWNER, 2026-12-13: "a card so i can build knowledge base". One index, many sources: each folder, space or page of a document
    connection he already has is walked through THAT connection's own read (apireads.call - its key, its base, its reads only), indexed
    beside the local folders, and found by the one search with its source named."""
    def setUp(self):
        self.s = MemoryStore()
        self.sent = []          # every request that left, as (method, url, auth header)

    def _conn(self, t, **cfg):
        cid = self.s.save_connector({'Type': t, 'Name': t, 'Active': 1, 'Secret': cfg.pop('secret', ''), 'ConfigJson': json.dumps(cfg)}, 't')
        return cid

    def _index(self, t, path, routes, **cfg):
        cid = _card(self.s, {'connected': f'{t}:{path}'})
        own = self._conn(t, **cfg)
        def go(method):
            def call(url, headers=None, params=None, json=None, **kw):
                self.sent.append((method, url, (headers or {}).get('Authorization')))
                for match, answer in routes:
                    if match(method, url, params or {}, json): return answer
                raise AssertionError(f'unexpected {method} {url} {params} {json}')
            return call
        with mock.patch.object(kb, 'connection', lambda store, tt: {'ConnectorId': own, 'Type': tt}), \
             mock.patch('taskuary.apireads._token', return_value='TOK'), \
             mock.patch('requests.get', side_effect=go('GET')), mock.patch('requests.post', side_effect=go('POST')), \
             mock.patch('requests.put', side_effect=AssertionError('nothing is written outside')), \
             mock.patch('requests.patch', side_effect=AssertionError('nothing is written outside')), \
             mock.patch('requests.delete', side_effect=AssertionError('nothing is written outside')):
            r = kb.reindex(self.s, cid)
        self.assertEqual(r['errors'], [])
        return cid, r

    def _found(self, cid, words, source):
        hits = kb.search(self.s, words)
        self.assertTrue(hits, words); self.assertEqual(hits[0]['source'], source)
        return sorted(d['Path'] for d in self.s.kb_docs(cid))

    def test_google_drive_a_folder_by_its_name_its_docs_exported_its_files_fetched(self):
        G = 'https://www.googleapis.com/drive/v3'
        q = lambda p: p.get('q', '')
        routes = [
            (lambda m, u, p, b: u == f'{G}/files' and "name='Policies'" in q(p), _R({'files': [{'id': 'P'}]})),
            (lambda m, u, p, b: u == f'{G}/files' and q(p).startswith("'P' in parents"), _R({'files': [
                {'id': 'G1', 'name': 'Refunds', 'mimeType': 'application/vnd.google-apps.document', 'modifiedTime': '2026-12-01T09:00:00Z'},
                {'id': 'D1', 'name': 'scan.docx', 'mimeType': 'application/octet-stream', 'size': '40', 'modifiedTime': '2026-11-01T09:00:00Z'},
                {'id': 'O', 'name': 'Old', 'mimeType': 'application/vnd.google-apps.folder'},
                {'id': 'V1', 'name': 'clip.mp4', 'mimeType': 'video/mp4', 'size': '9'}], 'nextPageToken': 'n2'})),
            (lambda m, u, p, b: u == f'{G}/files' and q(p).startswith("'O' in parents"), _R({'files': [
                {'id': 'M1', 'name': 'parking.md', 'mimeType': 'text/markdown', 'size': '30', 'modifiedTime': '2025-01-01T00:00:00Z'}]})),
            (lambda m, u, p, b: u == f'{G}/files/G1/export' and p == {'mimeType': 'text/plain'}, _R(content=b'Refunds are paid within thirty days.')),
            (lambda m, u, p, b: u == f'{G}/files/D1' and p == {'alt': 'media'}, _R(content=docx('Scanned visitor policy.'))),
            (lambda m, u, p, b: u == f'{G}/files/M1' and p == {'alt': 'media'}, _R(content=b'Parking is behind the east wing.')),
        ]
        # ...the second page of the folder: its token rides, and it ends there
        routes.insert(1, (lambda m, u, p, b: p.get('pageToken') == 'n2', _R({'files': []})))
        cid, r = self._index('google_drive', 'Policies', routes)
        self.assertEqual(r['indexed'], 3)
        self.assertEqual(self._found(cid, 'refunds thirty days', 'google_drive:Policies'), ['Old/parking.md', 'Refunds.txt', 'scan.docx'])
        self.assertTrue(all(a == 'Bearer TOK' for _, _, a in self.sent), 'every read on the connection\'s own sign-in')

    def test_onedrive_paged_recursive_and_a_download_fetched_with_no_key_on_it(self):
        B = 'https://graph.microsoft.com/v1.0'
        routes = [
            (lambda m, u, p, b: u == f'{B}/me/drive/root:/Policies:/children?$top=200', _R({'value': [
                {'id': 'f1', 'name': 'Leave.docx', 'file': {}, 'size': 10, 'lastModifiedDateTime': '2026-10-01T10:00:00Z'},
                {'id': 'd1', 'name': 'HR', 'folder': {}}], '@odata.nextLink': f'{B}/me/drive/NEXT?$skiptoken=x'})),
            (lambda m, u, p, b: u == f'{B}/me/drive/NEXT?$skiptoken=x', _R({'value': [{'id': 'f2', 'name': 'Holidays.md', 'file': {}, 'size': 5}]})),
            (lambda m, u, p, b: u == f'{B}/me/drive/root:/Policies/HR:/children?$top=200', _R({'value': [
                {'id': 'f3', 'name': 'Onboarding.txt', 'file': {}, 'size': 7}]})),
            (lambda m, u, p, b: u.endswith('/items/f1/content'), _R(to='https://dl.files.example/f1')),
            (lambda m, u, p, b: u == 'https://dl.files.example/f1', _R(content=docx('Annual leave is twenty five days.'))),
            (lambda m, u, p, b: u.endswith('/items/f2/content'), _R(content=b'The office closes on public holidays.')),
            (lambda m, u, p, b: u.endswith('/items/f3/content'), _R(content=b'Onboarding starts with a laptop from Omar Keller.')),
        ]
        cid, _ = self._index('onedrive', 'Policies', routes)
        self.assertEqual(self._found(cid, 'annual leave days', 'onedrive:Policies'), ['HR/Onboarding.txt', 'Holidays.md', 'Leave.docx'])
        self.assertEqual([a for _, u, a in self.sent if u.startswith('https://dl.')], [None], 'the key never follows a download address')

    def test_box_a_folder_by_its_name_and_its_files(self):
        B = 'https://api.box.com/2.0'
        routes = [
            (lambda m, u, p, b: u == f'{B}/folders/0/items', _R({'entries': [{'id': '9', 'type': 'folder', 'name': 'Contracts'}], 'total_count': 1})),
            (lambda m, u, p, b: u == f'{B}/folders/9/items', _R({'entries': [
                {'id': '11', 'type': 'file', 'name': 'MSA.md', 'size': 30, 'modified_at': '2026-09-09T09:09:09-07:00'}], 'total_count': 1})),
            (lambda m, u, p, b: u == f'{B}/files/11/content', _R(to='https://dl.boxcloud.example/11')),
            (lambda m, u, p, b: u == 'https://dl.boxcloud.example/11', _R(content=b'The master services agreement renews every March.')),
        ]
        cid, _ = self._index('box', 'Contracts', routes)
        self.assertEqual(self._found(cid, 'agreement renews', 'box:Contracts'), ['MSA.md'])
        self.assertEqual(self.s.kb_docs(cid)[0]['Modified'], '2026-09-09 09:09:09')

    def test_notion_a_page_and_the_pages_under_it(self):
        N = 'https://api.notion.com/v1'
        rt = lambda t: [{'plain_text': t}]
        routes = [
            (lambda m, u, p, b: m == 'POST' and u == f'{N}/search' and b['query'] == 'Team wiki', _R({'results': [
                {'id': 'pg0', 'properties': {'title': {'type': 'title', 'title': rt('Team wiki archive')}}},
                {'id': 'pg1', 'properties': {'title': {'type': 'title', 'title': rt('Team wiki')}}, 'last_edited_time': '2026-12-01T10:00:00.000Z'}]})),
            (lambda m, u, p, b: u == f'{N}/blocks/pg1/children', _R({'results': [
                {'type': 'paragraph', 'paragraph': {'rich_text': rt('Expenses over the limit need sign-off from Erin Blake.')}},
                {'type': 'child_page', 'id': 'pg2', 'child_page': {'title': 'Travel'}, 'last_edited_time': '2026-11-11T11:00:00.000Z'}]})),
            (lambda m, u, p, b: u == f'{N}/blocks/pg2/children', _R({'results': [{'type': 'bulleted_list_item',
                                                                               'bulleted_list_item': {'rich_text': rt('Book trains two weeks ahead.')}}]})),
        ]
        cid, _ = self._index('notion', 'Team wiki', routes, secret='secret_test')
        self.assertEqual(self._found(cid, 'book trains ahead', 'notion:Team wiki'), ['Team wiki.md', 'Team wiki/Travel.md'])
        self.assertTrue(all(a == 'Bearer secret_test' for _, _, a in self.sent))
        self.assertEqual({m for m, *_ in self.sent}, {'GET', 'POST'}); self.assertTrue(all(u.endswith('/search') for m, u, _ in self.sent if m == 'POST'))

    def test_obsidian_a_folder_of_the_vault_never_its_own_settings(self):
        v = Path(os.environ['TASKUARY_HOME']) / f'vault-{time.time_ns()}'
        (v / 'Projects').mkdir(parents=True); (v / '.obsidian').mkdir(); (v / 'Daily').mkdir()
        (v / 'Projects' / 'Ledger.md').write_text('The ledger migration finishes before the audit.', encoding='utf-8')
        (v / '.obsidian' / 'notes.md').write_text('ledger settings', encoding='utf-8')
        (v / 'Daily' / 'today.md').write_text('ledger standup', encoding='utf-8')
        cid, r = self._index('obsidian', 'Projects', [], vault=str(v))
        self.assertEqual(self._found(cid, 'ledger migration audit', 'obsidian:Projects'), ['Ledger.md'])
        self.assertEqual(self.sent, [], 'a vault is read where it lies')


class AddedTests(unittest.TestCase):
    """BUILD MEANS HE CAN ADD TO IT (the owner, 2026-12-13): a note or a file put in on the card or by an agent's kb_add lands in the knowledge
    base's own folder and is indexed at once - Taskuary's own store, so it runs with no card; a path out of it or a kind it cannot read is
    refused and nothing is kept."""
    def setUp(self):
        self.s = MemoryStore(); self.cid = _card(self.s, {})
        shutil.rmtree(kb.added_dir(self.cid), True)              # ...every MemoryStore's card is the same number under one test home

    def test_a_note_and_a_file_land_in_the_index_and_the_same_path_replaces(self):
        import base64
        head, body = reports.REGISTRY['kb_add'](reports.resolve_cfg(self.s, {'type': 'kb_add', 'path': 'Policies/visitors.md',
                                                                               'text': 'Visitors sign in at the front desk until eight.'}))
        self.assertIn('Policies/visitors.md is in the knowledge base', head)
        self.assertTrue((kb.added_dir(self.cid) / 'Policies' / 'visitors.md').is_file())
        self.assertEqual(kb.search(self.s, 'visitors front desk')[0]['source'], 'added:')
        r = kb.add(self.s, 'deck.pptx', pptx('Quarterly goals: open two new sites.'))
        self.assertEqual((r['docs'], r['source']), (2, 'added:'))
        kb.add(self.s, 'Policies/visitors.md', b'Visitors sign in at the side door.')
        self.assertEqual(len(self.s.kb_docs(self.cid)), 2); self.assertIn('side door', kb.search(self.s, 'visitors sign')[0]['snippet'])
        self.assertIn('2 documents', kb.test(self.s, self.s.get_connector(self.cid)))
        reports.REGISTRY['kb_add'](reports.resolve_cfg(self.s, {'type': 'kb_add', 'path': 'b64.txt', 'data': base64.b64encode(b'Base sixty four note.').decode()}))
        self.assertTrue(kb.search(self.s, 'sixty four'))

    def test_a_path_out_of_it_or_a_kind_it_cannot_read_is_refused_and_nothing_kept(self):
        for path in ('../escape.md', '/etc/x.md', 'C:/x.md', 'movie.mp4', ''):
            with self.assertRaises(ValueError, msg=path): kb.add(self.s, path, b'x')
        with self.assertRaises(ValueError) as cm: kb.add(self.s, 'blank.md', b'   ')
        self.assertIn('was not added', str(cm.exception))
        self.assertFalse((kb.added_dir(self.cid) / 'blank.md').exists()); self.assertEqual(self.s.kb_docs(self.cid), [])
        with self.assertRaises(RuntimeError): reports.REGISTRY['kb_add'](reports.resolve_cfg(self.s, {'type': 'kb_add', 'path': 'x.md'}))

    def test_nothing_outside_is_written_without_a_card_and_its_own_store_needs_none(self):
        from taskuary import scopes, systemtools
        self.assertEqual(scopes.kind_of('kb_add'), 'own_store'); self.assertFalse(systemtools.writes('kb_add'))
        self.assertTrue({'path', 'text', 'data'} <= set(systemtools.spec('kb_add')[1]['properties']), 'an agent finds it with every field it takes')
        self.assertEqual(scopes.kind_of('kb_reindex'), 'own_store')
        # ...every connection's walk is its READ executor's road: a write executor of the same connection is a card
        self.assertTrue(all(scopes.needs(f'{t}_read') == 'read' for t in kb.DOCS))
        self.assertTrue(systemtools.writes('notion_write') and systemtools.writes('onedrive_save') and systemtools.writes('sharepoint_save'))

    def test_the_card_adds_a_file_on_its_own_route(self):
        import base64
        s = server.store
        cid = s.get_connector_by_type('knowledge')['ConnectorId']
        j = c.post('/api/knowledge/add', json={'connector_id': cid, 'path': 'route-note.md', 'text': 'Fire drills happen on the first Monday.'}).json()
        self.assertTrue(j['ok'], j); self.assertIn('route-note.md', j['said'])
        self.assertEqual(c.post('/api/knowledge/add', json={'connector_id': cid, 'path': 'x.exe', 'data': base64.b64encode(b'MZ').decode()}).json()['ok'], False)
        self.assertTrue(any(h['name'] == 'route-note.md' for h in c.get('/api/knowledge/search', params={'q': 'fire drills monday'}).json()['data']))


class NotConnectedTests(unittest.TestCase):
    """A source whose connection is not connected is read by nothing: reindex says so with its Connect, keeps the other sources, the card
    draws Connect beside it, and the agent's search answers what it did not cover and the way on."""
    def test_a_source_not_connected_is_said_with_its_connect(self):
        s = MemoryStore()
        tmp = Path(os.environ['TASKUARY_HOME']) / f'kbnc-{time.time_ns()}'; tmp.mkdir()
        (tmp / 'rota.md').write_text('The on-call rota changes on Fridays.', encoding='utf-8')
        cid = _card(s, {'folders': str(tmp), 'connected': 'notion:Team wiki, dropbox:Stuff'})
        shutil.rmtree(kb.added_dir(cid), True)
        r = kb.reindex(s, cid)
        self.assertEqual(r['indexed'], 1); self.assertEqual(r['connect'], ['#connector=notion'])
        self.assertIn('Notion is not connected', r['errors'][0])
        rows = {x['label']: x for x in kb.status(s, s.get_connector(cid))['sources']}
        self.assertEqual(set(rows), {f'folder:{tmp}', 'notion:Team wiki', 'added:'}, 'a connection Taskuary cannot read is no source')
        self.assertEqual((rows['notion:Team wiki']['connected'], rows['notion:Team wiki']['fix']), (False, '#connector=notion'))
        self.assertEqual(rows[f'folder:{tmp}']['docs'], 1)
        offered = {o['type']: o for o in kb.offered(s)}
        self.assertEqual(set(offered), set(kb.DOCS)); self.assertFalse(offered['notion']['connected']); self.assertEqual(offered['box']['fix'], '#connector=box')


class SearchToolTests(unittest.TestCase):
    """search_knowledge is the one door to everything known: the indexed sources, what was added, and the Company Hub's entries - each hit
    naming its source, in the one answer shape."""
    def test_the_agent_tool_answers_across_sources_and_names_what_it_did_not_cover(self):
        from taskuary import handbook
        from tests.test_agent_toolbox import tool, world
        st, tid, _ = world()
        tmp = Path(os.environ['TASKUARY_HOME']) / f'kbtool-{time.time_ns()}'; tmp.mkdir()
        (tmp / 'invoices.md').write_text('Vendor invoices are approved by Paula Vance within five days.', encoding='utf-8')
        cid = _card(st, {'folders': str(tmp), 'connected': 'box:Contracts'})
        self.addCleanup(shutil.rmtree, kb.added_dir(cid), True)    # ...or the next store's card 1 indexes this test's added note
        kb.reindex(st, cid)
        kb.add(st, 'notes/invoices.md', b'Invoices over the limit go to Marcus Reed.')
        handbook.post(st, 'Vendor invoices post on the first Wednesday', 'The close runs then.', topic='finance', author='owner')
        with mock.patch.object(server, 'store', st):
            text, err = tool(tid, 'search_knowledge', query='vendor invoices')
        self.assertFalse(err, text)
        self.assertIn('"source": "folder:', text); self.assertIn(tmp.name, text)     # the path itself rides JSON-escaped on Windows
        for said in ('added:', 'hub:finance', 'Paula Vance', 'Marcus Reed', 'first Wednesday'): self.assertIn(said, text)
        self.assertIn('box:Contracts', text); self.assertIn('#connector=box', text)        # ...not searched, said with its Connect
        with mock.patch.object(server, 'store', st):
            text, err = tool(tid, 'search_knowledge', query='zebra giraffe')
        self.assertIn('Nothing in the knowledge base matches', text); self.assertIn('#connector=box', text)


if __name__ == '__main__': unittest.main()


class PassageTests(unittest.TestCase):
    def test_a_long_passage_is_cut_to_the_sentences_around_the_match_never_inside_one(self):
        rule = 'Expense reports are due within 30 days; anything over $2,500 needs the CFO approval (Gail Moreno).'
        text = 'Hotels are capped at $220 a night. ' * 30 + rule + ' Meals are $65 a day. ' * 30
        out = kb.passage(text, '… anything over [2,500] needs …')
        self.assertIn(rule, out)
        self.assertLessEqual(len(out), kb.HIT_CHARS * 2 + 400)
        self.assertTrue(out.startswith('… ') and out.endswith(' …'))
        self.assertEqual(kb.passage('Short. Whole.', ''), 'Short. Whole.')
