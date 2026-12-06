"""What a chat SHOWS the owner: a chart, a picture, a table or a small page - only when the agent judges it makes the answer
easier to understand (the owner, 2026-10-09: "only if the agent thinks it's a good way to understand things - random scratch
stuff not"). The agent names the file on a [[TASKUARY-SHOW: path]] line; the turn copies it onto the task and the chat draws it
under that answer. These pin the marker, what may be shown, where it lands, and that nothing shown runs as Taskuary.
"""
import json, unittest
from pathlib import Path

from taskuary import agenttools, config, general, outputs, selfclose, session_artifacts as sa
from taskuary.store import MemoryStore
from taskuary.testing import Factory

PNG = b'\x89PNG\r\n\x1a\n' + b'\0' * 32


class ShowMarkerTests(unittest.TestCase):
    def test_the_line_comes_out_of_the_answer_and_names_the_file(self):
        text, named = selfclose.show_markers('Spend rose 8%.\n[[TASKUARY-SHOW: C:/x/scratch/spend.png]]\nSee the chart.')
        self.assertEqual(named, ['C:/x/scratch/spend.png'])
        self.assertNotIn('TASKUARY', text)
        self.assertIn('Spend rose 8%.', text)


class ShowFilesTests(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore(); self.tid = Factory(self.s).task(title='August vendor spend')
        self.scratch = outputs.work_folder(self.tid)              # the task's own folder, never the shared scratch

    def shown(self):
        return [a for a in self.s.list_task_artifacts(self.tid) if a.get('Kind') == 'shown']

    def test_a_file_from_the_working_folder_is_copied_onto_the_task(self):
        f = self.scratch / 'spend.png'; f.write_bytes(PNG)
        general._show_files(self.s, self.tid, [str(f)])
        [row] = self.shown()
        self.assertEqual((row['Name'], row['ContentType']), ('spend.png', 'image/png'))
        self.assertTrue(sa.confined(row['Path']))           # its own copy, kept after the scratch folder is cleared
        f.unlink()
        self.assertEqual(Path(row['Path']).read_bytes(), PNG)

    def test_a_file_outside_the_working_folder_is_refused_and_the_task_says_so(self):
        outside = config.home() / 'secrets.png'; outside.write_bytes(PNG)
        general._show_files(self.s, self.tid, [str(outside)])
        self.assertEqual(self.shown(), [])
        self.assertTrue(any('secrets.png was not shown' in (c.get('Body') or '') for c in self.s.list_comments(self.tid)))

    def test_only_pictures_pages_and_tables_can_be_shown(self):
        f = self.scratch / 'tool.exe'; f.write_bytes(b'MZ' + bytes([0x90, 0, 3, 0, 0, 0, 0xff, 0xff]))
        general._show_files(self.s, self.tid, [str(f)])
        self.assertEqual(self.shown(), [])
        self.assertTrue(any('cannot be shown' in (c.get('Body') or '') for c in self.s.list_comments(self.tid)))

    def test_a_folder_is_one_artifact_listing_its_files_each_opened_where_it_is(self):
        # (an agent saved two scripts in a folder and could only say so in words): `files` takes the folder, and he gets its files as one
        # artifact - each opened on his computer by the chat's path door, nothing copied
        d = self.scratch / 'night-scripts'; (d / 'logs').mkdir(parents=True)
        (d / 'backup.ps1').write_text('Get-Date'); (d / 'check.ps1').write_text('Test-Path C:\\x')
        said = agenttools.show_files(self.s, self.tid, [{'path': str(d), 'title': 'Both scripts'}])
        rows = json.loads(said.split(agenttools.FILES_MARK, 1)[1])
        [row] = rows
        self.assertEqual((row['kind'], row['name'], row['title'], row['path']), ('folder', 'night-scripts', 'Both scripts', str(d.resolve())))
        self.assertEqual(row['url'], f'/api/tasks/{self.tid}/local-path')
        self.assertEqual([(f['name'], f['folder']) for f in row['files']], [('logs', True), ('backup.ps1', False), ('check.ps1', False)])
        self.assertEqual(self.shown(), [])                                   # listed where it is, never copied
        self.assertIn('- backup.ps1', said)                                  # ...and its files are read back like any file shown

    def test_a_folder_that_is_no_folder_of_his_is_not_shown(self):
        with self.assertRaises(ValueError) as e: agenttools.show_files(self.s, self.tid, ['/etc'])
        self.assertIn('etc', str(e.exception))

    def test_the_tool_says_it_takes_a_folder(self):
        self.assertIn('folder', agenttools.TOOLS['show'][1])


class ShownInTheChatTests(unittest.TestCase):
    def setUp(self):
        from taskuary import server
        self.server, self.s = server, MemoryStore()
        self.tid = Factory(self.s).task(title='August vendor spend', kind='general')
        self.scratch = scratch = outputs.work_folder(self.tid)
        (scratch / 'spend.png').write_bytes(PNG)
        (scratch / 'spend.html').write_text('<script>alert(1)</script>', encoding='utf-8')
        self.old, server.store = server.store, self.s

    def tearDown(self): self.server.store = self.old

    def get(self, url):
        from fastapi.testclient import TestClient
        return TestClient(self.server.app).get(url)

    def test_what_a_turn_showed_is_one_row_of_the_chat_where_it_showed_it(self):
        # ...placed by its turn at the turn's foot, a page stood under a card raised after it (the owner's live app, 2026-12-02)
        from taskuary import chatlog
        chatlog.put(self.s, self.tid, 'turn', 't:s1:0', {'started': 1.0, 'sid': 's1'}, state='working')
        general._show_files(self.s, self.tid, [str(self.scratch / 'spend.png')])
        [t] = [x for x in chatlog.serve(self.s, self.tid)['items'] if x['kind'] == 'turn']
        [st] = t['steps']
        self.assertEqual((st['name'], json.loads(st['output'].partition(agenttools.FILES_MARK)[2])[0]['name']), ('show', 'spend.png'))

    def test_a_picture_is_served_as_itself_and_a_page_only_as_text(self):
        general._show_files(self.s, self.tid, [str(self.scratch / n) for n in ('spend.png', 'spend.html')])
        rows = {a['Name']: a for a in self.s.list_task_artifacts(self.tid)}
        pic = self.get(f"/api/task-artifacts/{rows['spend.png']['ArtifactId']}")
        self.assertEqual((pic.status_code, pic.headers['content-type'], pic.content), (200, 'image/png', PNG))
        page = self.get(f"/api/task-artifacts/{rows['spend.html']['ArtifactId']}")
        self.assertTrue(page.headers['content-type'].startswith('text/plain'))      # the sandboxed frame draws it, never this origin
        self.assertEqual(page.headers['x-content-type-options'], 'nosniff')

    def test_a_pdf_is_served_for_the_viewer_and_downloads_as_itself(self):
        pdf = b'%PDF-1.4\n%%EOF'; (self.scratch / 'terms.pdf').write_bytes(pdf)
        general._show_files(self.s, self.tid, [str(self.scratch / 'terms.pdf')])
        [row] = [a for a in self.s.list_task_artifacts(self.tid) if a['Name'] == 'terms.pdf']
        got, dl = (self.get(f"/api/task-artifacts/{row['ArtifactId']}{q}") for q in ('', '?download=true'))
        self.assertEqual((got.headers['content-type'], got.content), ('application/pdf', pdf))
        self.assertTrue(got.headers['content-disposition'].startswith('inline'))
        self.assertEqual((dl.content, dl.headers['content-disposition'][:10]), (pdf, 'attachment'))


if __name__ == '__main__':
    unittest.main()
