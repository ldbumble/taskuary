"""Every road to a file an agent made, a page it showed or published, or a mail attachment: Open and Download both reach it.

The owner, 2026-10-28: "this did not work - both preview and download?". On a copy of their home every file the page offered
answered 200 - the roads broke around the routes: the desktop window cancelled every download (pywebview ships downloads off), a
terminal agent saved its workbooks to Downloads where no route reaches, a published page titled with an en dash was a 500 on Open
and Download (a hand-written Content-Disposition), and a file gone from disk took the window to a raw JSON 404 with no way back."""
import io, shutil, unittest, zipfile
from pathlib import Path
from unittest import mock
from urllib.parse import quote, unquote

from fastapi.testclient import TestClient
from tests.waiting import until

from taskuary import config, outputs, server, session_artifacts
from taskuary.store import MemoryStore, task_ref
from tests.waiting import until

NAMES = ('vendor pricing v9.xlsx', 'TQ-0012 % Collected all-in-one v9.xlsx', 'Q3 #2 rates.csv', 'Résumé – Gail Moreno.md',
         '報告 summary.pdf', 'plain.txt')


def _docx(path: Path):
    "A Word document as Word writes one - the parts the preview reads, nothing else."
    W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
    body = (f'<w:document xmlns:w="{W}"><w:body>'
            '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Vendor review</w:t></w:r></w:p>'
            '<w:p><w:r><w:t xml:space="preserve">Payworth is </w:t></w:r><w:r><w:t>cheaper.</w:t></w:r></w:p>'
            '<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Vendor</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>Cost</w:t></w:r></w:p></w:tc></w:tr>'
            '<w:tr><w:tc><w:p><w:r><w:t>Trainly</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>480</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
            '<w:p/></w:body></w:document>')
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('[Content_Types].xml', '<Types/>'); z.writestr('word/document.xml', body)


class FileRoutesTests(unittest.TestCase):
    def setUp(self):
        self.store = MemoryStore()
        self.tid = self.store.create_task({'Title': 'Compare training vendors', 'Kind': 'general'}, 'owner')
        self.dir = outputs.folder(self.tid); self.dir.mkdir(parents=True, exist_ok=True)
        self.addCleanup(shutil.rmtree, config.home() / 'scratch' / 'outputs', True)
        for i, n in enumerate(NAMES): (self.dir / n).write_bytes(f'file {i} {n}'.encode('utf-8'))
        _docx(self.dir / 'review.docx')
        (config.home() / 'config.toml').touch()
        p = mock.patch.object(server, 'store', self.store); p.start(); self.addCleanup(p.stop)
        self.client = TestClient(server.app)

    def rows(self): return {r['name']: r for r in self.client.get(f'/api/task-outputs/{self.tid}').json()['data']}

    # -- the outputs folder ------------------------------------------------------------------------------------------------------
    def test_every_name_the_listing_gives_opens_and_downloads_as_itself(self):
        rows = self.rows()
        self.assertEqual(set(rows), {*NAMES, 'review.docx'})
        for n in NAMES:
            url = rows[n]['url']
            self.assertNotIn(' ', url); self.assertNotIn('#', url)          # '%', '#' and the rest travel encoded
            self.assertEqual(unquote(url.rsplit('/', 1)[1]), n)
            got = self.client.get(url, params={'download': 'true'})
            self.assertEqual(got.status_code, 200, n)
            self.assertEqual(got.content, (self.dir / n).read_bytes(), n)
            cd = got.headers['content-disposition']
            self.assertTrue(cd.startswith('attachment;'), cd)
            self.assertIn(quote(n) if quote(n) != n else f'"{n}"', cd)        # the file's own name, RFC 5987 where it is not plain
            self.assertEqual(self.client.head(url).status_code, 200, n)       # what the page asks before it saves

    def test_a_file_is_read_by_the_page_s_cookie_and_never_by_a_token_in_its_address(self):
        """The red team, 2026-11-24 (T8c): Download put the owner token in the file's address (?download=true&token=...), where history,
        a referer and a log kept it. A browser's <img src> or link carries no header, so the page is handed a same-site, script-proof cookie
        by its first call, and the file is read by that alone."""
        url, tok = self.rows()['plain.txt']['url'], server.cfg['server'].get('token') or ''
        bare = TestClient(server.app, headers={'X-Taskuary-Token': ''})
        self.assertEqual(bare.get(url, params={'download': 'true', 'token': tok}).status_code, 401)
        page = TestClient(server.app)                                          # ...the page's own call, with its header, hands it the cookie
        got = page.get('/api/tasks')
        cookie = got.headers.get('set-cookie') or ''
        self.assertIn(f'{server.FILE_COOKIE}=', cookie); self.assertIn('HttpOnly', cookie); self.assertIn('SameSite=strict', cookie)
        # ...a value keyed by the owner token that opens file reads alone - never the token itself (red team #3), which a cookie jar would hold
        self.assertNotIn(tok, cookie)
        bare.cookies.set(server.FILE_COOKIE, tok)
        self.assertEqual(bare.get(url, params={'download': 'true'}).status_code, 401)
        bare.cookies.set(server.FILE_COOKIE, got.cookies[server.FILE_COOKIE])
        self.assertEqual(bare.get(url, params={'download': 'true'}).status_code, 200)
        self.assertEqual(TestClient(server.app, headers={'X-Taskuary-Token': got.cookies[server.FILE_COOKIE]}).get('/api/tasks').status_code, 401)
        self.assertEqual(TestClient(server.app, headers={'X-Taskuary-Token': ''}).get(url).status_code, 401)   # ...and nothing else opens it

    def test_open_is_inline_for_what_the_page_draws_and_attachment_for_the_rest(self):
        rows = self.rows()
        def get(n, **q): return self.client.get(rows[n]['url'], params=q)
        self.assertTrue(get('報告 summary.pdf').headers['content-disposition'].startswith('inline'))
        self.assertEqual(get('報告 summary.pdf').headers['content-type'], 'application/pdf')
        self.assertTrue(get('Q3 #2 rates.csv').headers['content-disposition'].startswith('inline'))
        self.assertTrue(get('Q3 #2 rates.csv').headers['content-type'].startswith('text/plain'))
        self.assertTrue(get('vendor pricing v9.xlsx').headers['content-disposition'].startswith('attachment'))

    def test_a_file_that_is_gone_says_so_with_its_folder(self):
        url = self.rows()['TQ-0012 % Collected all-in-one v9.xlsx']['url']
        (self.dir / 'TQ-0012 % Collected all-in-one v9.xlsx').unlink()
        got = self.client.get(url, params={'download': 'true'})
        self.assertEqual(got.status_code, 404)
        why = got.json()['detail']
        self.assertIn('TQ-0012 % Collected all-in-one v9.xlsx was moved or deleted', why)
        self.assertIn(str(self.dir), why)                                     # where to look: its folder
        self.assertEqual(self.client.head(url).status_code, 404)

    def test_a_word_document_previews_as_its_words(self):
        row = self.rows()['review.docx']
        self.assertEqual(row['preview'], 'document')
        got = self.client.get(row['url'], params={'preview': 'true'}).json()
        self.assertEqual(got['blocks'], [{'text': 'Vendor review', 'heading': True}, {'text': 'Payworth is cheaper.'},
                                         {'rows': [['Vendor', 'Cost'], ['Trainly', '480']]}])
        self.assertFalse(got['more'])
        (self.dir / 'broken.docx').write_bytes(b'not a zip')
        self.assertEqual(self.client.get(f'/api/task-outputs/{self.tid}/broken.docx', params={'preview': 'true'}).status_code, 422)

    def test_a_deck_previews_as_its_slides_in_the_decks_own_order(self):
        """The card gallery, 2026-11-25: a .pptx an agent handed over stood as a bare name with nothing under it. A deck previews on the road a
        document does - each slide its title as a heading, then its lines and its table - in the order the presentation lists them."""
        A, P, R = 'http://schemas.openxmlformats.org/drawingml/2006/main', 'http://schemas.openxmlformats.org/presentationml/2006/main', 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
        para = lambda t: f'<a:p><a:r><a:t>{t}</a:t></a:r></a:p>'
        shape = lambda t, ph='': f'<p:sp><p:nvSpPr><p:nvPr>{ph}</p:nvPr></p:nvSpPr><p:txBody>{para(t)}</p:txBody></p:sp>'
        slide = lambda *parts: f'<p:sld xmlns:p="{P}" xmlns:a="{A}"><p:cSld><p:spTree>{"".join(parts)}</p:spTree></p:cSld></p:sld>'
        table = '<p:graphicFrame><a:tbl><a:tr><a:tc><a:txBody>' + para('Vendor') + '</a:txBody></a:tc><a:tc><a:txBody>' + para('Cost') + '</a:txBody></a:tc></a:tr></a:tbl></p:graphicFrame>'
        with zipfile.ZipFile(self.dir / 'launch.pptx', 'w') as z:
            # ...the file numbered 1 is shown second: he moved it, and the presentation's own list says so
            z.writestr('ppt/slides/slide1.xml', slide(shape('Why now', '<p:ph type="title"/>'), shape('Invoices in one place'), table))
            z.writestr('ppt/slides/slide2.xml', slide(shape('Ledger portal launch', '<p:ph type="ctrTitle"/>'), shape('Northwind')))
            z.writestr('ppt/slides/slide3.xml', slide(shape('No title on this one')))
            z.writestr('ppt/presentation.xml', f'<p:presentation xmlns:p="{P}" xmlns:r="{R}"><p:sldIdLst><p:sldId id="256" r:id="rId2"/><p:sldId id="257" r:id="rId1"/>'
                                               '<p:sldId id="258" r:id="rId3"/></p:sldIdLst></p:presentation>')
            z.writestr('ppt/_rels/presentation.xml.rels', '<Relationships>' + ''.join(f'<Relationship Id="rId{i}" Target="slides/slide{i}.xml"/>' for i in (1, 2, 3)) + '</Relationships>')
        row = self.rows()['launch.pptx']
        self.assertEqual(row['preview'], 'document')
        got = self.client.get(row['url'], params={'preview': 'true'}).json()
        self.assertEqual(got['blocks'], [{'text': '1. Ledger portal launch', 'heading': True}, {'text': 'Northwind'},
                                         {'text': '2. Why now', 'heading': True}, {'text': 'Invoices in one place'}, {'rows': [['Vendor', 'Cost']]},
                                         {'text': 'Slide 3', 'heading': True}, {'text': 'No title on this one'}])

    def test_a_long_document_previews_its_start(self):
        W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
        paras = ''.join(f'<w:p><w:r><w:t>line {i}</w:t></w:r></w:p>' for i in range(outputs.DOC_BLOCKS + 20))
        with zipfile.ZipFile(self.dir / 'long.docx', 'w') as z: z.writestr('word/document.xml', f'<w:document xmlns:w="{W}"><w:body>{paras}</w:body></w:document>')
        got = outputs.document(self.dir / 'long.docx')
        self.assertEqual(len(got['blocks']), outputs.DOC_BLOCKS)
        self.assertTrue(got['more'])

    # -- saved as another kind (the Download menu, ExportMenu.jsx) ----------------------------------------------------------------
    def test_a_file_saves_as_the_kinds_its_menu_offers_and_says_why_not_the_rest(self):
        (self.dir / 'notes.md').write_text('# Vendor review\n\n**Payworth** is [cheaper](https://vendor.example).\n\n| Vendor | Cost |\n|---|---|\n| Trainly | 480 |\n', encoding='utf-8')
        (self.dir / 'rates.csv').write_text('Vendor,Cost\n"Spendly, Inc",1200\nTrainly,480\n', encoding='utf-8')
        get = lambda n, to: self.client.get(f'/api/task-outputs/{self.tid}/{quote(n)}', params={'download': 'true', 'to': to})
        doc = get('notes.md', 'docx')
        self.assertEqual(doc.status_code, 200)
        self.assertIn('filename="notes.docx"', doc.headers['content-disposition'])
        with zipfile.ZipFile(io.BytesIO(doc.content)) as z: xml = z.read('word/document.xml').decode()
        self.assertIn('Payworth is cheaper (https://vendor.example).', xml)              # its words, not its markdown
        self.assertIn('<w:tbl>', xml)
        pdf = get('notes.md', 'pdf')
        self.assertTrue(pdf.content.startswith(b'%PDF-') and pdf.headers['content-type'] == 'application/pdf')
        md = get('review.docx', 'md')
        self.assertIn('filename="review.md"', md.headers['content-disposition'])
        self.assertIn('Payworth is cheaper.', md.text); self.assertIn('Trainly | 480', md.text)
        xl = get('rates.csv', 'xlsx')
        with zipfile.ZipFile(io.BytesIO(xl.content)) as z: sheet = z.read('xl/worksheets/sheet1.xml').decode()
        self.assertIn('Spendly, Inc', sheet); self.assertIn('<v>1200</v>', sheet)          # a quoted comma stays in its cell, a number a number
        self.assertEqual(self.client.head(f'/api/task-outputs/{self.tid}/rates.csv', params={'to': 'xlsx'}).status_code, 200)
        for n, to in (('rates.csv', 'pdf'), ('notes.md', 'xlsx'), ('vendor pricing v9.xlsx', 'csv'), ('notes.md', 'exe')):
            got = get(n, to)
            self.assertEqual(got.status_code, 422, (n, to)); self.assertIn('cannot be saved as', got.json()['detail'])

    def test_a_sessions_written_result_saves_as_word_without_its_transcript(self):
        aid, _ = self._artifact('Result', 'result', 'text/markdown', '# Done\n\nAll three sent.\n\n## Full session transcript\nraw pty', '')
        got = self.client.get(f'/api/task-artifacts/{aid}', params={'download': 'true', 'to': 'docx'})
        self.assertIn('filename="Result.docx"', got.headers['content-disposition'])
        with zipfile.ZipFile(io.BytesIO(got.content)) as z: xml = z.read('word/document.xml').decode()
        self.assertIn('All three sent.', xml); self.assertNotIn('raw pty', xml)

    # -- pages shown and published -----------------------------------------------------------------------------------------------
    def _artifact(self, name, kind, ctype, body, suffix):
        d = session_artifacts.root() / str(self.tid); d.mkdir(parents=True, exist_ok=True)
        p = d / f'{kind}-{len(list(d.iterdir()))}{suffix}'; p.write_text(body, encoding='utf-8')
        self.addCleanup(shutil.rmtree, d, True)
        return self.store.add_task_artifact({'TaskId': self.tid, 'Name': name, 'ContentType': ctype, 'Size': p.stat().st_size,
                                             'Path': str(p), 'Kind': kind, 'CreatedBy': 'agent'}), p

    def test_a_page_titled_with_an_en_dash_opens_and_downloads(self):
        aid, p = self._artifact('Taken care of – the vendor review', 'claude_artifact', 'text/html', '<h1>Review</h1><script>x()</script>', '.html')
        opened = self.client.get(f'/api/task-artifacts/{aid}')
        self.assertEqual(opened.status_code, 200)                             # was UnicodeEncodeError: a 500
        self.assertTrue(opened.headers['content-type'].startswith('text/plain'))   # never run as Taskuary
        saved = self.client.get(f'/api/task-artifacts/{aid}', params={'download': 'true'})
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.content, p.read_bytes())
        cd = saved.headers['content-disposition']
        self.assertTrue(cd.startswith('attachment;'))
        self.assertIn(quote('Taken care of – the vendor review.html'), cd)     # its own extension: it opens in a browser
        self.assertEqual(saved.headers['x-content-type-options'], 'nosniff')
        self.assertEqual(self.client.head(f'/api/task-artifacts/{aid}').status_code, 200)

    def test_a_name_with_a_quote_keeps_the_header_whole(self):
        aid, _ = self._artifact('The "final" plan.md', 'shown', 'text/markdown', '# Plan', '.md')
        cd = self.client.get(f'/api/task-artifacts/{aid}', params={'download': 'true'}).headers['content-disposition']
        self.assertIn(quote('The "final" plan.md'), cd)

    def test_a_page_gone_from_disk_says_so(self):
        aid, p = self._artifact('plan.md', 'shown', 'text/markdown', '# Plan', '.md')
        p.unlink()
        got = self.client.get(f'/api/task-artifacts/{aid}', params={'download': 'true'})
        self.assertEqual(got.status_code, 404)
        self.assertIn('plan.md was moved or deleted', got.json()['detail'])

    # -- mail attachments --------------------------------------------------------------------------------------------------------
    def test_an_attachment_gone_from_disk_is_told_apart_from_one_never_saved(self):
        d = config.home() / 'attachments' / '77'; d.mkdir(parents=True, exist_ok=True); self.addCleanup(shutil.rmtree, d, True)
        p = d / 'rates – 2026.xlsx'; p.write_bytes(b'xlsx')
        kept = self.store.add_attachment({'MessageId': 77, 'Name': p.name, 'ContentType': outputs.content_type(p.name), 'Size': 4, 'Inline': 0, 'Path': str(p)})
        never = self.store.add_attachment({'MessageId': 77, 'Name': 'cloud link.pdf', 'ContentType': 'application/pdf', 'Size': 0, 'Inline': 0, 'Path': ''})
        got = self.client.get(f'/api/attachments/{kept}', params={'download': 'true'})
        self.assertEqual((got.status_code, got.content), (200, b'xlsx'))
        self.assertIn(quote(p.name), got.headers['content-disposition'])
        self.assertEqual(self.client.head(f'/api/attachments/{kept}').status_code, 200)
        p.unlink()
        self.assertIn('was moved or deleted', self.client.get(f'/api/attachments/{kept}').json()['detail'])
        self.assertIn('never saved', self.client.get(f'/api/attachments/{never}').json()['detail'])

    def test_a_stored_type_never_reaches_a_header_as_written(self):
        """Red team F4: a mail's ContentType "image/png, text/html" was served inline verbatim - a browser read it as a page on this origin,
        where the owner token is - and a CR/LF in one broke the response. A file goes out as the type its name says, or one well-formed
        type, sandboxed when opened as a page, never sniffed."""
        d = config.home() / 'attachments' / '79'; d.mkdir(parents=True, exist_ok=True); self.addCleanup(shutil.rmtree, d, True)
        page = b'<script>fetch("/api/connectors")</script>'
        for n in ('photo.png', 'photo'): (d / n).write_bytes(page)
        for n, ct in (('photo.png', 'image/png, text/html'), ('photo', 'image/png, text/html'), ('photo', 'text/html\r\nSet-Cookie: x=1'),
                      ('photo.png', 'image/png\r\nX-Evil: 1')):
            aid = self.store.add_attachment({'MessageId': 79, 'Name': n, 'ContentType': ct, 'Size': len(page), 'Inline': 0, 'Path': str(d / n)})
            got = self.client.get(f'/api/attachments/{aid}')
            self.assertEqual(got.status_code, 200, (n, ct))
            t = got.headers['content-type']
            self.assertNotIn('html', t, (n, ct)); self.assertNotIn(',', t); self.assertNotIn('x-evil', got.headers); self.assertNotIn('set-cookie', got.headers)
            self.assertEqual((got.headers['x-content-type-options'], got.headers['content-security-policy']), ('nosniff', 'sandbox'))

    def test_a_mail_attachment_previews_on_the_road_an_agents_file_does(self):
        "The owner, 2026-11-16: a Word, Excel, CSV or text attachment only downloaded, while the same file an agent made opened in place."
        from openpyxl import Workbook
        d = config.home() / 'attachments' / '78'; d.mkdir(parents=True, exist_ok=True); self.addCleanup(shutil.rmtree, d, True)
        _docx(d / 'review.docx'); shutil.copy(d / 'review.docx', self.dir / 'review copy.docx')
        wb = Workbook(); wb.active.append(['Vendor', 'Cost']); wb.active.append(['Trainly', 480]); wb.save(d / 'rates.xlsx')
        (d / 'rates.csv').write_text('Vendor,Cost\nPayworth,300\n'); (d / 'notes.txt').write_text('call Erin back')
        # a mail's own type is often a shrug: the name says what it is
        ct = {'review.docx': 'application/octet-stream', 'rates.xlsx': outputs.content_type('rates.xlsx'), 'rates.csv': '', 'notes.txt': 'text/plain'}
        for n, c in ct.items(): self.store.add_attachment({'MessageId': 78, 'Name': n, 'ContentType': c, 'Size': 9, 'Inline': 0, 'Path': str(d / n)})
        self.store.get_message = lambda mid: {'MessageId': mid, 'Channel': 'email'}
        rows = {r['name']: r for r in self.client.get('/api/messages/78/attachments').json()['data']}
        self.assertEqual({n: r['preview'] for n, r in rows.items()}, {'review.docx': 'document', 'rates.xlsx': 'sheet', 'rates.csv': 'table', 'notes.txt': 'text'})
        self.assertEqual(rows['rates.csv']['content_type'], 'text/csv')
        self.assertEqual(rows['review.docx']['content_type'], outputs.content_type('review.docx'))
        # the same words as the agent's copy of the same document, from the same reader
        doc = self.client.get(rows['review.docx']['url'], params={'preview': 'true'}).json()
        self.assertEqual(doc, self.client.get(self.rows()['review copy.docx']['url'], params={'preview': 'true'}).json())
        self.assertEqual(self.client.get(rows['rates.xlsx']['url'], params={'preview': 'true'}).json()['rows'], [['Vendor', 'Cost'], ['Trainly', '480']])
        txt = self.client.get(rows['notes.txt']['url'])
        self.assertEqual((txt.text, txt.headers['content-type'].split(';')[0]), ('call Erin back', 'text/plain'))
        self.assertTrue(self.client.get(rows['rates.csv']['url']).headers['content-disposition'].startswith('inline'))
        # read once per content: a second look is the cache's, whoever asks
        with mock.patch.object(outputs, 'document', side_effect=AssertionError('read again')):
            self.assertEqual(self.client.get(rows['review.docx']['url'], params={'preview': 'true'}).json(), doc)

    # -- the roads around the routes ---------------------------------------------------------------------------------------------

    def test_a_terminal_agent_is_told_where_its_files_go(self):
        "By its environment - never the seed, which a real TUI types under a budget (test_terminal)."
        from taskuary import terminal
        env = terminal.session_env('coding', self.tid)
        self.assertEqual(env[outputs.ENV], str(outputs.folder(self.tid)))
        self.assertTrue(outputs.folder(self.tid).is_dir())
        self.assertNotIn(outputs.ENV, terminal.session_env('coding', None))          # a bare shell has no task folder
        self.assertNotIn(outputs.ENV, terminal.session_env('coding', self.tid, stranger=True))

    def test_the_desktop_window_saves_downloads(self):
        from taskuary import desktop
        fake = type('webview', (), {'settings': {'ALLOW_DOWNLOADS': False}})
        self.assertTrue(desktop.allow_downloads(fake))
        self.assertTrue(fake.settings['ALLOW_DOWNLOADS'])
        self.assertFalse(desktop.allow_downloads(type('old', (), {})))       # an old pywebview has no switch, and downloads already

    def test_a_desktop_download_lands_in_downloads_under_a_free_name(self):
        "Download in the window saves into the Downloads folder and says the name; a second copy is ' (1)', a name never picks the folder."
        import http.server, json as _json, tempfile, threading
        from taskuary import desktop
        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_GET(self):
                if self.path.startswith('/api/task-outputs/7/chart.png'):
                    self.send_response(200); self.send_header('Content-Disposition', 'attachment; filename="../chart.png"'); self.end_headers()
                    self.wfile.write(b'png-bytes')
                else:
                    body = _json.dumps({'detail': 'That file is not in this task any more.'}).encode()
                    self.send_response(404); self.send_header('Content-Type', 'application/json'); self.end_headers(); self.wfile.write(body)
        srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        base = f'http://127.0.0.1:{srv.server_address[1]}'
        own = mock.patch.dict(desktop.SERVING, {'url': base}); own.start(); self.addCleanup(own.stop)      # ...it plays this window's own server
        with tempfile.TemporaryDirectory() as d:
            dl = Path(d) / 'Downloads'
            got = desktop.save_download(f'{base}/api/task-outputs/7/chart.png?download=true', folder=dl)
            self.assertEqual((got['name'], got['folder']), ('chart.png', str(dl)))      # the whole folder: "Downloads" alone said not which
            self.assertEqual((dl / 'chart.png').read_bytes(), b'png-bytes')
            self.assertEqual(desktop.save_download(f'{base}/api/task-outputs/7/chart.png', folder=dl)['name'], 'chart (1).png')
            self.assertEqual(sorted(p.name for p in Path(d).rglob('*') if p.is_file()), ['chart (1).png', 'chart.png'])
            self.assertEqual(desktop.save_download(f'{base}/api/task-outputs/7/gone.png', folder=dl), {'error': 'That file is not in this task any more.'})
            self.assertIn('error', desktop.save_download('https://files.example/chart.png', folder=dl))      # only this machine's server
            self.assertIn('error', desktop.save_download('file:///etc/passwd', folder=dl))
            # a file something took back the moment it was written (antivirus, a sync client) is not "saved" (TQ-1292)
            import builtins, contextlib
            @contextlib.contextmanager
            def taken_back(p, *a, **k):
                with builtins.open(p, *a, **k) as fh: yield fh
                Path(p).unlink()
            with mock.patch.object(desktop, 'open', taken_back, create=True):
                self.assertIn('did not stay', desktop.save_download(f'{base}/api/task-outputs/7/chart.png', folder=dl).get('error', ''))
        self.assertEqual(desktop.safe_name('..\\..\\x:y.txt'), 'x_y.txt')
        self.assertEqual((desktop.safe_name('..'), desktop.safe_name('')), ('download', 'download'))

    def test_a_file_on_a_card_downloads_as_any_other_does(self):
        """The owner, 2026-12-28: Download on a draft's zip did nothing. The page's HEAD was answered 405, a link carries only the page's cookie, which
        this address did not take, and the window refused it as no file of Taskuary's. The cookie reads that file and changes nothing."""
        from taskuary import verdicts
        from taskuary import guard
        rid = server.store.add_review({'TaskId': self.tid, 'Kind': 'draft_reply', 'DraftText': 'Please review.', 'Status': 'pending'})
        verdicts.attach(server.store, rid, 'Review pack.zip', b'PK-payload', 'owner')
        url, q, c = f'/api/reviews/{rid}/attachment', {'name': 'Review pack.zip'}, TestClient(server.app, headers={'X-Taskuary-Token': ''})
        self.assertEqual(c.get(url, params=q).status_code, 401)
        c.cookies.set(server.FILE_COOKIE, TestClient(server.app).get('/api/tasks').cookies[server.FILE_COOKIE])
        self.assertEqual(c.head(url, params=q).status_code, 200)
        self.assertEqual(c.get(url, params={**q, 'download': 'true'}).content, b'PK-payload')
        self.assertEqual(c.delete(url, params=q).status_code, 401)
        self.assertTrue(guard.is_file(url)); self.assertFalse(guard.is_file(f'{url}/../decide')); self.assertFalse(guard.is_file(f'/api/reviews/{rid}/decide'))

    def test_the_window_saves_only_its_own_servers_files_under_a_name_that_shows_what_it_is(self):
        """Red team #3: save_download carries the owner's header, and the page hands it any address a link names - an agent's link to
        /api/settings?download=true saved his settings into Downloads, another loopback port got his token, and `invoice\u202efdp.html` and
        `run.url` landed under names that drew as a PDF or reach out when the folder is opened."""
        import http.server, tempfile, threading
        from taskuary import desktop
        seen = []
        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_GET(self):
                seen.append((self.path, self.headers.get('X-Taskuary-Token')))
                name = {'bidi': 'invoice\u202efdp.html', 'run': 'run.url', 'doc': 'Q3 report.docx'}.get(self.path.rsplit('/', 1)[-1].split('?')[0], 'x.txt')
                self.send_response(200); self.send_header('Content-Disposition', f"attachment; filename*=UTF-8''{__import__('urllib.parse').parse.quote(name)}")
                self.end_headers(); self.wfile.write(b'bytes')
        srv, other = (http.server.ThreadingHTTPServer(('127.0.0.1', 0), H) for _ in range(2))
        for x in (srv, other): threading.Thread(target=x.serve_forever, daemon=True).start(); self.addCleanup(x.shutdown)
        base = f'http://127.0.0.1:{srv.server_address[1]}'
        own = mock.patch.dict(desktop.SERVING, {'url': base}); own.start(); self.addCleanup(own.stop)
        with tempfile.TemporaryDirectory() as d:
            dl = Path(d) / 'Downloads'
            for url in (f'{base}/api/settings?download=true', f'{base}/api/tasks', f'{base}/api/task-outputs/../settings',
                        f'{base}/api/task-outputs/%2e%2e/%2e%2e/settings', f'http://127.0.0.1:{other.server_address[1]}/api/task-outputs/7/doc',
                        'http://169.254.169.254/api/task-outputs/7/doc'):
                self.assertEqual(desktop.save_download(url, folder=dl), {'error': 'Only a file from Taskuary itself can be saved here.'}, url)
            self.assertEqual(seen, [])                                                   # ...none of them was even asked, the header never sent
            names = [desktop.save_download(f'{base}/api/task-outputs/7/{k}', folder=dl).get('name') for k in ('bidi', 'run', 'doc')]
            self.assertEqual(names, ['invoicefdp.html', 'run.url.txt', 'Q3 report.docx'])
            self.assertEqual(sorted(p.name for p in dl.iterdir()), sorted(names))

    # -- the desktop road against the REAL server: what the window's Download leaves on disk ---------------------------------------
    def _serve(self):
        "The app itself on a loopback port, as the desktop window reaches it - not a stand-in that answers what a test expects."
        import threading, uvicorn
        srv = uvicorn.Server(uvicorn.Config(server.app, host='127.0.0.1', port=0, log_level='warning', lifespan='off'))
        threading.Thread(target=srv.run, daemon=True).start()
        until(lambda: srv.started, 10)
        self.addCleanup(setattr, srv, 'should_exit', True)
        from taskuary import desktop
        base = f'http://127.0.0.1:{srv.servers[0].sockets[0].getsockname()[1]}'
        own = mock.patch.dict(desktop.SERVING, {'url': base}); own.start(); self.addCleanup(own.stop)
        return base, server.cfg['server'].get('token') or ''

    def test_the_desktop_download_saves_each_real_file_whole_from_the_real_server(self):
        """A PDF, a workbook, a 12 MB ZIP and a published page an agent made: the window's Download (desktop.save_download, the page's
        own address for each) leaves the file itself on disk - every byte, its own name and extension - and says the whole folder.
        The earlier test asked a stand-in server, and the stress run pressed Download in a plain browser: neither saved a byte here."""
        import os, tempfile, zipfile
        from openpyxl import Workbook
        from taskuary import claude_artifacts, desktop
        (self.dir / 'Collections – Q3.pdf').write_bytes(b'%PDF-1.4\n' + os.urandom(60000) + b'\n%%EOF')
        wb = Workbook(); wb.active.append(['Payer', 'Paid']); wb.active.append(['Payworth', 1100]); wb.save(self.dir / 'Collections by payer.xlsx')
        with zipfile.ZipFile(self.dir / 'Quarter pack.zip', 'w', zipfile.ZIP_STORED) as z: z.writestr('scans.bin', os.urandom(12 << 20))
        page = self.dir.parent / 'budget.html'; page.write_text('<h1>Budget coverage</h1>', encoding='utf-8'); self.addCleanup(page.unlink, True)
        art = claude_artifacts.keep(self.store, self.tid, {'url': 'https://claude.ai/artifact/abcdef1234', 'artifact_id': 'abcdef1234',
                                                          'title': 'Budget coverage', 'path': str(page)})
        base, tok = self._serve()
        rows = self.rows()
        with tempfile.TemporaryDirectory() as d:
            dl = Path(d) / 'Downloads'
            for n in ('Collections – Q3.pdf', 'Collections by payer.xlsx', 'Quarter pack.zip'):
                got = desktop.save_download(f"{base}{rows[n]['url']}?download=true", folder=dl)         # ...the window's own header carries the token
                self.assertEqual((got.get('name'), got.get('folder')), (n, str(dl)), got)
                self.assertEqual((dl / n).read_bytes(), (self.dir / n).read_bytes(), n)
            got = desktop.save_download(f"{base}/api/task-artifacts/{art['ArtifactId']}?download=true", folder=dl)
            self.assertEqual(got.get('name'), 'Budget coverage.html', got)
            self.assertEqual((dl / 'Budget coverage.html').read_bytes(), page.read_bytes())
            # the bridge the window calls it through (pywebview's js_bridge_call): what the page is handed back is the same line
            try: from webview.util import js_bridge_call
            except ImportError: return
            said = []
            win = type('Window', (), {'_functions': {'save_download': desktop.save_download}, '_js_api': None, 'evaluate_js': lambda s, js: said.append(js)})()
            with mock.patch.object(desktop, 'downloads_dir', lambda: dl):      # the page passes the address alone: Downloads is the window's
                js_bridge_call(win, 'save_download', [f"{base}{rows['Quarter pack.zip']['url']}?download=true"], 'p1')
                until(lambda: said, 20)
            raw = said[0].split("{value: '", 1)[1].rsplit("'}", 1)[0].replace("\\'", "'").replace('\\\\', '\\')
            back = __import__('json').loads(raw)
            self.assertEqual((back['name'], back['folder']), ('Quarter pack (1).zip', str(dl)))
            self.assertEqual(Path(back['path']).read_bytes(), (self.dir / 'Quarter pack.zip').read_bytes())

    def test_a_file_rewritten_while_it_is_saved_is_not_called_saved(self):
        """The owner, 2026-11-03: "download button not working when generating artifacts". An agent writes its one final file again in
        place; pressed meanwhile, the server had declared the old size and streamed what was there as it read - cut short (http.client
        reads that as a clean end) or half of each version - and the window said "Saved" over a file that was neither."""
        import http.server, tempfile, threading
        from taskuary import desktop
        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def head(self, tag):
                self.send_response(200); self.send_header('Content-Length', '9'); self.send_header('ETag', tag)
                self.send_header('Content-Disposition', 'attachment; filename="report.pdf"'); self.end_headers()
            def do_HEAD(self): self.head('"v2"')                 # by the time it was all read, the file was a new version
            def do_GET(self):
                if 'short' in self.path:                          # declared 4000 bytes, the file shrank under it: 9 arrive
                    self.send_response(200); self.send_header('Content-Length', '4000')
                    self.send_header('Content-Disposition', 'attachment; filename="report.pdf"'); self.end_headers()
                    self.wfile.write(b'%PDF-half'); self.close_connection = True
                else: self.head('"v1"'); self.wfile.write(b'%PDF-v1v2')
        srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        base = f'http://127.0.0.1:{srv.server_address[1]}'
        own = mock.patch.dict(desktop.SERVING, {'url': base}); own.start(); self.addCleanup(own.stop)      # ...it plays this window's own server
        with tempfile.TemporaryDirectory() as d:
            dl = Path(d) / 'Downloads'
            for how in ('short', 'moved'):
                got = desktop.save_download(f'{base}/api/task-outputs/7/report.pdf?{how}=1', folder=dl)
                self.assertNotIn('name', got, how)
                self.assertIn('report.pdf changed while it was being saved', got['error'], how)
                self.assertEqual(list(dl.iterdir()), [], how)                        # nothing half-written left behind


if __name__ == '__main__':
    unittest.main()
