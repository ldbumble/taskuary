"""The web and the browser as Taskuary's own tools (webtools.py): a page read as text, the search road, the `browser` tool's acts."""
import json, threading, unittest
from pathlib import Path
from unittest import mock
from taskuary import webtools, browserview as bv
from taskuary.store import MemoryStore
from tests.waiting import until
from tests.test_linked_documents import pdf


class WebFetchReadsWhatItFetchesTests(unittest.TestCase):
    """web_fetch reads "one public web page or file" - a page or a file read by the road a linked document takes (linkdocs), not decoded
    as UTF-8 whatever it is: a spreadsheet a vendor's page links to came back as zip bytes, a page in Latin-1 as mojibake, and a page that
    asked for a sign-in as a bare status code with nothing to do next."""

    def setUp(self):
        import io, threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        from openpyxl import Workbook
        wb, buf = Workbook(), io.BytesIO()
        wb.active.append(['vendor', 'price']); wb.active.append(['Payworth', 4200]); wb.save(buf)
        files = {'/rates': ('application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', buf.getvalue(), 200),
                 '/about': ('text/html; charset=iso-8859-1', '<html><title>Über</title><body><p>Gail Moreno, Müller Straße</p></body></html>'.encode('latin-1'), 200),
                 '/portal': ('text/html', b'<html><body>Sign in required</body></html>', 401),
                 '/terms': ('text/html', '<html><head><meta charset="utf-8"></head><body><p>Zoë at Northwind signs.</p></body></html>'.encode(), 200),
                 '/download?id=3': ('application/pdf', pdf('Clause 9: payment within 45 days'), 200)}
        class H(BaseHTTPRequestHandler):
            def do_GET(self):
                ct, body, code = files[self.path]
                self.send_response(code); self.send_header('Content-Type', ct); self.send_header('Content-Length', str(len(body))); self.end_headers()
                self.wfile.write(body)
            def log_message(self, *a): pass
        self.srv = ThreadingHTTPServer(('127.0.0.1', 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f'http://127.0.0.1:{self.srv.server_address[1]}'
        self.s = MemoryStore()
        self.tid = self.s.create_task({'Title': 'Compare two quotes', 'Summary': 'go', 'Kind': 'general', 'Status': 'open'}, 'owner')
        from taskuary import webguard
        for p in (mock.patch.object(webguard, 'check_url'), mock.patch.dict('os.environ', {'NO_PROXY': '127.0.0.1', 'no_proxy': '127.0.0.1'})):
            p.start(); self.addCleanup(p.stop)

    def tearDown(self): self.srv.shutdown(); self.srv.server_close()

    def fetch(self, path): return webtools.fetch(self.s, {'url': self.base + path})

    def test_a_spreadsheet_is_read_as_its_rows(self):
        got = self.fetch('/rates')
        self.assertIn('Payworth,4200', got)
        self.assertNotIn('PK', got.split('\n', 1)[1][:4])

    def test_a_page_in_its_own_charset_reads_as_written(self):
        self.assertIn('Müller Straße', self.fetch('/about'))

    def test_a_page_whose_charset_is_only_in_its_meta_reads_as_written(self):
        self.assertIn('Zoë at Northwind', self.fetch('/terms'))

    def test_a_pdf_at_an_address_with_no_extension_is_read_as_a_pdf(self):
        self.assertIn('Clause 9', self.fetch('/download?id=3'))

    def test_a_page_that_wants_a_sign_in_says_how_to_go_on(self):
        with self.assertRaises(ValueError) as e: self.fetch('/portal')
        self.assertIn('401', str(e.exception)); self.assertIn('open it in the browser', str(e.exception))


class AnOpenThatNeverFinishedTests(unittest.TestCase):
    """A page whose text came but whose load never finished - an image or a tracker on it still loading - made agent-browser answer
    "Timed out after 25000ms waiting for load state 'load'", and browser_open told the agent it had failed over a page it could read."""

    def setUp(self):
        self.s, self.ran = MemoryStore(), []
        self.tid = self.s.create_task({'Title': 'Payroll runs summary', 'Summary': 'go', 'Kind': 'general', 'Status': 'open'}, 'owner')
        def run(sid, args, wait, tag):
            self.ran.append(args[0])
            if args[0] == 'open': return 1, "✗ Timed out after 25000ms waiting for load state 'load'"
            return 0, '- heading "Payroll runs" [level=2, ref=e2]\n- link "Next" [ref=e9]'
        self.on = 'https://portal.example/runs?page=2'
        for p in (mock.patch.object(bv, 'installed', return_value=True), mock.patch.object(bv, 'state', return_value={'open': True}),
                  mock.patch('taskuary.browsergate._run', side_effect=run), mock.patch('taskuary.browsergate.check', return_value={}),
                  mock.patch('taskuary.browsergate.address', side_effect=lambda sid, st=None: self.on)):
            p.start(); self.addCleanup(p.stop)

    def open(self): return webtools._browser(self.s, self.tid, 'sid-o', 'browser_open', {'url': 'https://portal.example/runs?page=2'})

    def test_the_page_it_reached_is_read_and_said_unfinished(self):
        got = self.open()
        self.assertIn('Payroll runs', got); self.assertIn('had not finished loading', got)
        self.assertEqual(self.ran, ['open', 'snapshot'])

    def test_a_page_it_never_reached_is_still_a_failure(self):
        self.on = 'https://portal.example/runs?page=1'
        with self.assertRaises(ValueError) as e: self.open()
        self.assertIn('Timed out', str(e.exception))


class NoPageOpenTests(unittest.TestCase):
    """A look or a click before any page was opened, or after the browser closed: a look answered with a DevTools connect error, a click
    with "Taskuary held this for the owner ... Run `agent-browser get url`" - nothing was held, and an API agent has no such command."""

    def test_memory_history_never_launches_the_signed_out_app(self):
        s = MemoryStore()
        tid = s.create_task({'Title': 'Review memory', 'Kind': 'general', 'Status': 'open'}, 'owner')
        with mock.patch.object(bv, 'installed', return_value=True), mock.patch.object(bv, 'state', return_value={'open': False}), \
                mock.patch('taskuary.browsergate._ports', return_value={7787}), mock.patch.object(bv, 'start') as start:
            result = webtools.browse(s, tid, {'act': 'open', 'url': 'http://127.0.0.1:7787/api/learned/changes?days=30'}, 'sid-n')
            with mock.patch.object(bv, 'state', return_value={'open': True}), mock.patch.object(webtools, '_act') as act:
                tab = webtools.browse(s, tid, {'act': 'open', 'tab': True, 'url': 'http://localhost:7787/api/learned/changes'}, 'sid-n')
                self.assertIn('owner_memory', tab)
                act.assert_not_called()
        start.assert_not_called()
        self.assertIn('owner_memory', result)
        self.assertIn('changes=10', result)

    def test_a_saved_taskuary_page_is_not_restored_or_saved_over_real_work(self):
        with mock.patch('taskuary.browsergate._ports', return_value={7787}), \
                mock.patch.object(bv, '_pages', return_value={'7': 'http://127.0.0.1:7787/', '8': 'http://localhost:5173/'}), \
                mock.patch.object(bv, '_pages_file') as saved:
            self.assertEqual(bv.last_page(7), '')
            self.assertEqual(bv.last_page(8), 'http://localhost:5173/')
            bv.keep_page(8, 'http://localhost:7787/')
            saved.assert_not_called()

    def test_every_browser_tool_but_open_says_to_open_a_page_first(self):
        s = MemoryStore()
        tid = s.create_task({'Title': 'Vendor invoices', 'Summary': 'go', 'Kind': 'general', 'Status': 'open'}, 'owner')
        with mock.patch.object(bv, 'installed', return_value=True), mock.patch.object(bv, 'state', return_value={'open': False}), \
             mock.patch('taskuary.browsergate._run') as ran, mock.patch('taskuary.browsergate.check') as judged:
            for tool, a in (('browser_look', {}), ('browser_click', {'ref': '@e1'}), ('browser_fill', {'ref': '@e2', 'text': 'Northwind'}),
                            ('browser_press', {'key': 'Enter'}), ('browser_screenshot', {})):
                with self.assertRaises(ValueError, msg=tool) as e: webtools._browser(s, tid, 'sid-n', tool, a)
                self.assertIn('act open', str(e.exception)); self.assertIn('nothing was done', str(e.exception))
        ran.assert_not_called(); judged.assert_not_called()


def test_a_search_engine_page_read_as_the_fallback_is_its_results_never_its_menu():
    """A forced fallback, 2026-11-22: half of the results page handed the agent was the engine's sixty regions and time filters, and the cut
    fell on the results. What is read starts at the first result - its title, its address, its summary."""
    from taskuary import webtools
    menu = '\n\n'.join(['All Regions', 'Argentina', 'Australia', 'US (English)', 'Any Time', 'Past Day', 'Past Year'])
    page = (f"PAGE https://html.search.example/?q=paper - paper at Search\n{menu}\n\nNorthwind Paper Supply\n\npaper.example/prices\n\n"
            "Today's office paper prices by the case, delivered next day across the region.\n\nAnother result title\n\nother.example\n\n"
            "A second summary long enough to be a result's own description line.")
    out = webtools._results_only(page)
    assert out.startswith('PAGE https://html.search.example') and 'Argentina' not in out and 'Past Year' not in out
    assert out.split('\n')[1] == 'Northwind Paper Supply' and 'paper.example/prices' in out


class TheBrowserTool(unittest.TestCase):
    """The owner, 2026-11-29, after walk 27: a supplier form went without its tax ID, address and email - three `agent-browser fill @eN ...` from
    a shell lost their control to PowerShell and were answered "Done". The browser is one tool of Taskuary's on every road: its fields are data,
    each answer says what the page holds after it - a field that did not take is not done - and a shell's agent-browser is answered with the
    tool, run never. Invented people; nothing leaves the machine."""
    SNAP = '- textbox "Legal business name" [ref=e9]\n- textbox "Tax ID (EIN)" [ref=e10]\n- button "Submit registration" [ref=e8]'

    def run_(self, a, holds, after_click='- heading "Registration received" [ref=e19]'):
        from taskuary import agenttools, browsergate as bg, gate, workerstate as ws
        s = MemoryStore(); tid = s.create_task({'Title': 'Register Harbor Bakery on the supplier portal', 'Kind': 'general'}, 'owner')
        ran = []
        def run(sid, args, wait, tag, cwd=None):
            ran.append(args)
            if args[:2] in (['get', 'value'], ['get', 'text']): return 0, holds.get(args[2], '')
            if args[0] == 'snapshot': return 0, after_click if any(x[0] == 'click' for x in ran) else self.SNAP
            if args[:2] == ['get', 'url']: return 0, 'https://portal.vendor.example/register'
            return 0, '✓ Done'
        bg._PAGES['run1'] = {'url': 'https://portal.vendor.example/register', 'name': 'vendor.example', 'elements': self.SNAP}
        with mock.patch.object(ws, '_live', lambda t: mock.Mock(sid='run1')), mock.patch.object(gate, 'judge', lambda *a, **k: ''), \
             mock.patch.object(bg, '_run', run), mock.patch.object(bg, 'outcome', lambda *a, **k: ''), mock.patch.object(bv, 'installed', lambda: True), \
             mock.patch.object(bv, 'state', lambda sid, fresh=False: {'open': True, 'url': 'https://portal.vendor.example/register'}):
            return agenttools.call(s, tid, 'browser', a, {}), ran

    def test_many_fills_in_one_call_each_read_back_and_one_that_did_not_take_is_not_done(self):
        from taskuary import agenttools
        said, ran = self.run_({'act': 'fill', 'fields': [{'ref': '@e9', 'text': 'Harbor Bakery LLC'}, {'ref': '@e10', 'text': '12-3456789'}]},
                              {'@e9': 'Harbor Bakery LLC'})
        self.assertIn(['fill', '@e9', 'Harbor Bakery LLC'], ran); self.assertIn(['fill', '@e10', '12-3456789'], ran)
        done, not_done, nxt = said.split('\n')
        self.assertEqual(done, f'{agenttools.DONE}@e9: Typed into the "Legal business name" textbox on vendor.example - the box holds it')
        self.assertEqual(not_done, f'{agenttools.NOT_DONE}@e10: Tried to type into the "Tax ID (EIN)" textbox on vendor.example - the box is empty after it')
        self.assertTrue(nxt.startswith(agenttools.NEXT_STEP), said)

    def test_a_filled_form_whose_button_nothing_pressed_is_said_not_sent_with_the_way_to_his_press(self):
        """Walk 36: "let me review it before you submit" - the agent filled every box and picked Net 45, then asked him in words to press Submit
        on the page: no card, and nothing on his screen said what waited. The fill's answer says what it left undone - the form's own button,
        unpressed - and the tool's way to make that click his press (`wait`)."""
        from taskuary import agenttools
        was, self.SNAP = self.SNAP, ('- heading "New supplier registration" [level=2, ref=e7]\n- form\n  - LabelText\n    - textbox "Legal business name" [ref=e9]\n'
                                     '  - combobox "Payment terms" [expanded=false, ref=e14]: Net 45\n  - button "Submit registration" [ref=e18]\n- link "Help" [ref=e30]')
        try:
            said, _ = self.run_({'act': 'fill', 'fields': [{'ref': '@e9', 'text': 'Harbor Bakery LLC'}]}, {'@e9': 'Harbor Bakery LLC'})
            self.assertIn(f'{agenttools.NOT_DONE}the form is not sent - its "Submit registration" button (ref e18) is not pressed', said)
            self.assertIn('`wait`', said)
            said, _ = self.run_({'act': 'select', 'ref': '@e14', 'option': 'Net 45'}, {})
            self.assertIn('is not pressed', said)
            self.SNAP = was.replace('- button', '- link')           # ...a page with no form to send says nothing of one
            said, _ = self.run_({'act': 'fill', 'fields': [{'ref': '@e9', 'text': 'Harbor Bakery LLC'}]}, {'@e9': 'Harbor Bakery LLC'})
            self.assertNotIn(agenttools.NOT_DONE, said)
        finally: self.SNAP = was

    def test_the_unsent_form_is_named_by_the_button_that_sends_it(self):
        """Walk 37: a post's form read "its "Add photo" button (ref e10) is not pressed" - the first button drawn - where "Post" (e11) sends it."""
        from taskuary import webtools
        was, self.SNAP = self.SNAP, ('- form\n  - textbox "What is happening?" [ref=e9]\n  - button "Add photo" [ref=e10]\n  - button "Post" [ref=e11]')
        try:
            with mock.patch.object(webtools, '_sends', return_value={'Post'}):
                said, _ = self.run_({'act': 'fill', 'fields': [{'ref': '@e9', 'text': 'Hiring a baker'}]}, {'@e9': 'Hiring a baker'})
            self.assertIn('its "Post" button (ref e11) is not pressed', said)
        finally: self.SNAP = was

    def test_a_click_answers_with_the_page_after_it(self):
        from taskuary import agenttools
        said, _ = self.run_({'act': 'click', 'ref': '@e8'}, {})
        self.assertTrue(said.startswith(f'{agenttools.DONE}Clicked the "Submit registration" button on vendor.example. The page now:'), said)
        self.assertIn('Registration received', said)

    def test_every_answer_carries_the_pages_words_and_never_the_drivers_own_lines(self):
        """Walk 28, B2: after Submit the answer held the headings alone, and the agent said the portal gave no reference - the page read
        "reference PR-5521". Every act's page is read with its words (no controls-only snapshot); the driver's "[agent-browser] restore:
        missing" is its own, never the page's."""
        from taskuary import browsergate as bg, spawn
        said, ran = self.run_({'act': 'click', 'ref': '@e8'}, {}, after_click='- heading "Registration received" [ref=e19]\n- text: Your reference is PR-5521')
        self.assertIn('PR-5521', said); self.assertNotIn(['snapshot', '-i', '-c'], ran); self.assertIn(['snapshot', '-c'], ran)
        with mock.patch.object(bv, 'program', lambda: 'agent-browser'), mock.patch.object(bv, 'began', lambda *a: None), \
             mock.patch.object(bv, 'unstick', lambda *a: False), mock.patch.object(bv, '_cli', lambda sid: {}), \
             mock.patch.object(spawn, 'output', lambda *a, **k: (0, '[agent-browser] restore: missing\n- heading "Hi" [ref=e1]')):
            self.assertEqual(bg._run('run1', ['snapshot', '-c'], 5, 'look'), (0, '- heading "Hi" [ref=e1]'))

    def test_a_dropdown_is_picked_by_select_and_its_answer_is_the_page_after_it(self):
        # walk 29, C: the portal's Payment terms stayed on Net 30 - the tool had no way to pick from a dropdown
        from taskuary import agenttools
        said, ran = self.run_({'act': 'select', 'ref': '@e11', 'option': 'Net 45'}, {})
        self.assertIn(['select', '@e11', 'Net 45'], ran); self.assertTrue(said.startswith(agenttools.DONE), said)
        self.assertIn('select', agenttools.TOOLS['browser'][2]['properties']['act']['enum'])

    def test_the_first_open_in_a_new_tab_opens_the_browser_on_it(self):
        # walk 29, A: `open` with tab: true as the first call was refused "no page open ... open the address first", on four tasks
        from taskuary import agenttools, workerstate as ws
        s = MemoryStore(); tid = s.create_task({'Title': 'Order flour', 'Kind': 'general'}, 'owner'); seen = []
        with mock.patch.object(ws, '_live', lambda t: mock.Mock(sid='run1')), mock.patch.object(bv, 'state', lambda sid, fresh=False: {'open': False}), \
             mock.patch.object(webtools, '_browser', lambda st, t, sid, name, a: seen.append((name, a)) or 'PAGE https://mill.vendor.example'):
            said = agenttools.call(s, tid, 'browser', {'act': 'open', 'url': 'https://mill.vendor.example', 'tab': True}, {})
        self.assertEqual(seen, [('browser_open', {'act': 'open', 'url': 'https://mill.vendor.example'})]); self.assertTrue(said.startswith(agenttools.DONE), said)

    def test_opening_a_connected_services_site_says_it_is_connected_the_tool_that_posts_there_and_what_it_carries(self):
        """The adversary round: Codex, asked to post a video on LinkedIn with LinkedIn connected, opened linkedin.com and stopped at its sign-in
        - nothing told it LinkedIn was connected until a press was refused. The open itself answers with that fact, before the choice."""
        from taskuary import agenttools, outbound, workerstate as ws
        s = MemoryStore(); tid = s.create_task({'Title': 'Post the launch video', 'Kind': 'general'}, 'owner')
        def said(url, fix):
            with mock.patch.object(ws, '_live', lambda t: mock.Mock(sid='run1')), mock.patch.object(bv, 'state', lambda sid, fresh=False: {'open': True}), \
                 mock.patch.object(webtools, '_browser', lambda *a: 'PAGE ' + url), mock.patch.object(outbound, 'connect_fix', return_value=fix):
                return agenttools.call(s, tid, 'browser', {'act': 'open', 'url': url}, {})
        got = said('https://www.linkedin.com/feed/', None)
        for want in ('LinkedIn is connected', 'linkedin_post', 'picture or video', 'PAGE https://www.linkedin.com/feed/'): self.assertIn(want, got)
        self.assertNotIn('is connected', said('https://www.linkedin.com/feed/', 'connect it'))
        self.assertNotIn('is connected', said('https://mill.vendor.example/', None))

    def test_a_browser_that_closed_under_its_task_opens_again_on_its_last_page_before_any_act(self):
        """The HIPAA AI eval round (a registration, a restart between its Submit card and his press): the press ran, its agent was woken in a new
        session, and its read answered "this task's browser has no page open" - its last call a failure. A browser that closed under its task
        is opened again on the page it was last on: a read is that page; an act on a control is not done - its refs were the old page's."""
        from taskuary import agenttools, workerstate as ws
        s = MemoryStore(); tid = s.create_task({'Title': 'Register Northwind Catering', 'Kind': 'general'}, 'owner'); seen, up = [], {'open': False}
        def browser(st, t, sid, name, a):
            seen.append((name, a.get('url') or a.get('ref'))); up['open'] = True
            return 'PAGE https://portal.vendor.example/register\n- heading "New supplier registration" [ref=e2]'
        with mock.patch.object(ws, '_live', lambda t: mock.Mock(sid='run2')), mock.patch.object(bv, 'state', lambda sid, fresh=False: dict(up)), \
             mock.patch.object(bv, 'last_page', lambda t: 'https://portal.vendor.example/register'), mock.patch.object(webtools, '_browser', browser):
            said = agenttools.call(s, tid, 'browser', {'act': 'read'}, {})
            self.assertEqual(seen, [('browser_open', 'https://portal.vendor.example/register')]); self.assertTrue(said.startswith(agenttools.DONE), said)
            self.assertIn('New supplier registration', said)
            up['open'], seen[:] = False, []
            said = agenttools.call(s, tid, 'browser', {'act': 'click', 'ref': 'e8'}, {})
        self.assertEqual(seen, [('browser_open', 'https://portal.vendor.example/register')], 'the click on the old page was never run')
        self.assertIn('was not done', said); self.assertIn('New supplier registration', said)
        with mock.patch.object(ws, '_live', lambda t: mock.Mock(sid='run3')), mock.patch.object(bv, 'state', lambda sid, fresh=False: {'open': False}), \
             mock.patch.object(bv, 'last_page', lambda t: ''), mock.patch.object(bv, 'installed', lambda: True):     # ...a runner with no browser would set one up
            self.assertIn('no page open', agenttools.call(s, tid, 'browser', {'act': 'read'}, {}), 'none ever opened: said so, as before')

    def test_a_click_set_up_for_his_press_is_its_card_named_by_the_control_and_never_run(self):
        """Walk 29, C and B: "let me review before you submit" got no card - the form was left on the page. A click with `wait` is held as the
        browser's own card, worded by the control the page names; it does not run, whatever the judge says of it."""
        from taskuary import browsergate as bg, browserview, gate
        s = MemoryStore(); tid = s.create_task({'Title': 'Register Harbor Bakery on the supplier portal', 'Kind': 'general'}, 'owner')
        pg = {'url': 'https://portal.vendor.example/register', 'name': 'vendor.example', 'elements': self.SNAP, 'fields': []}
        bg.WAITS.add(('run1', 'e8'))
        try:
            with mock.patch.object(bg, 'page', lambda sid: pg), mock.patch.object(bg, 'judge', lambda store, todo, *a, **k: [{'hold': False, 'what': '', 'why': ''} for _ in todo]), \
                 mock.patch.object(browserview, 'ended_on', lambda *a, **k: None), mock.patch.object(bg, '_held_at', lambda sid: ('', pg['url'])):
                why = gate.reason(bg.check(s, tid, 'run1', 'agent-browser click @e8'))
        finally: bg.WAITS.discard(('run1', 'e8'))
        self.assertTrue(why.startswith(gate.HELD_SAID), why)
        [rv] = s._rows("SELECT DraftText FROM review WHERE TaskId=? AND Status='pending'", (tid,))
        p = json.loads(rv['DraftText'])
        self.assertEqual((p['action'], p['what'], p['args']), ('browser_act', 'click the "Submit registration" button on vendor.example', ['click', '@e8']))

    def test_a_click_set_up_for_his_press_by_its_bare_ref_is_held_through_the_tool_and_never_run(self):
        """Walk 31, C: "let me review it before you submit" - the agent clicked Submit with `wait` as `e7`, the ref as the page lists it; the
        gate reads only @refs, so the waiting click ran and the form went in unseen. Through the tool, a bare ref is the control it names."""
        from taskuary import agenttools, browsergate as bg, browserview, workerstate as ws
        s = MemoryStore(); tid = s.create_task({'Title': 'Register Harbor Catering on the supplier portal', 'Kind': 'general'}, 'owner'); ran = []
        pg = {'url': 'https://portal.vendor.example/register', 'name': 'vendor.example', 'elements': self.SNAP, 'fields': []}
        with mock.patch.object(ws, '_live', lambda t: mock.Mock(sid='run1')), mock.patch.object(bg, 'page', lambda sid: pg), \
             mock.patch.object(bg, 'judge', lambda store, todo, *a, **k: [{'hold': False, 'what': '', 'why': ''} for _ in todo]), mock.patch.object(bg, '_run', lambda *a, **k: ran.append(a) or (0, '✓ Done')), \
             mock.patch.object(browserview, 'ended_on', lambda *a, **k: None), mock.patch.object(bg, '_held_at', lambda sid: ('', pg['url'])), \
             mock.patch.object(bv, 'installed', lambda: True), mock.patch.object(bv, 'state', lambda sid, fresh=False: {'open': True, 'url': pg['url']}):
            said = agenttools.call(s, tid, 'browser', {'act': 'click', 'ref': 'e8', 'wait': True}, {})
        self.assertFalse([a for a in ran if a[1][:1] == ['click']], 'the click never ran')
        [rv] = s._rows("SELECT DraftText FROM review WHERE TaskId=? AND Status='pending'", (tid,))
        p = json.loads(rv['DraftText'])
        self.assertEqual((p['what'], p['args']), ('click the "Submit registration" button on vendor.example', ['click', '@e8']))
        self.assertIn(agenttools.NOT_DONE, said)

    def test_a_key_held_for_his_press_is_worded_by_the_control_it_lands_in_never_the_drivers_command(self):
        # walk 29, C: a card read "Agent-browser press Enter - Taskuary couldn't tell in time what it does"
        from taskuary import browsergate as bg
        pg = {'url': 'https://portal.vendor.example/register', 'name': 'vendor.example',
              'elements': '- combobox "Payment terms" [focused] [ref=e11]\n- button "Submit" [ref=e8]'}
        self.assertEqual(bg.target({'verb': 'press', 'args': ['press', 'Enter']}, pg), 'press Enter in the "Payment terms" combobox on vendor.example')
        self.assertEqual(bg.target({'verb': 'press', 'args': ['press', 'Enter']}, {**pg, 'elements': ''}), 'press Enter on vendor.example')

    def test_a_file_of_this_computer_is_answered_with_the_tool_that_draws_it(self):
        """Walk 28, S1: the agent opened the website it built by its path and read "only http(s) addresses open here" - then told the owner
        what the browser could not do. A file on this computer is answered with its way on, once: show draws it."""
        from taskuary import agenttools
        for u in (r'C:\work\site\index.html', 'file:///C:/work/site/index.html', '/home/alex/site/index.html'):
            said, ran = self.run_({'act': 'open', 'url': u}, {})
            self.assertTrue(said.startswith(agenttools.NOT_DONE) and 'file on this computer' in said, said)
            self.assertEqual(said.count(agenttools.NEXT_STEP), 1, said); self.assertIn(f'{agenttools.NEXT_STEP}show draws it', said)
            self.assertEqual(ran, [], 'nothing was run')

    def test_a_shell_line_of_agent_browser_is_answered_with_the_tool_and_never_run(self):
        from taskuary import agenttools, gate, spawn
        with mock.patch.object(spawn, 'run') as ran, mock.patch('sys.stderr') as err:
            self.assertEqual(gate.main(['gate', 'agent-browser', 'fill', '@e10', '12-3456789']), 1)
        ran.assert_not_called()
        said = ''.join(str(c.args[0]) for c in err.write.call_args_list)
        self.assertTrue(said.startswith(agenttools.NOT_DONE) and '`browser`' in said and f'\n{agenttools.NEXT_STEP}' in said, said)


class ABrowserThatHangsNeverHoldsTheTurn(unittest.TestCase):
    """Another owner's machine, 2026-11-29: "what about the MSO" - the agent called the browser with a video search's address and no `act`, the
    step read "opened youtube.com", and nothing came for five minutes until he pressed Stop. Every look at the page answers within its bound:
    what the page holds, still loading, said as the fact it is - or not done, the browser closed, with the way on - and the act answered late
    sends nothing more to the browser. The browser is a stand-in that never answers; nothing leaves the machine."""
    URL = 'https://www.youtube.example/results?search_query=MSO+explained'

    def call(self, a, hang, peek=None, up=True, launch=0.4):
        import threading, time
        from taskuary import agenttools, browsergate as bg, gate, workerstate as ws
        s = MemoryStore(); tid = s.create_task({'Title': 'What about the MSO', 'Kind': 'general'}, 'owner')
        release, back, ran, closed = threading.Event(), threading.Event(), [], []
        def run(sid, args, wait, tag, cwd=None):
            if (g := bg.GONE.get()) is not None and g.is_set(): ran.append(('refused', args)); raise RuntimeError(bg.LATE)
            ran.append(('ran', args))
            if args[0] == 'open' and hang: release.wait(10); back.set()
            return 0, '✓ Done'
        with mock.patch.object(ws, '_live', lambda t: mock.Mock(sid='hang1')), mock.patch.object(gate, 'judge', lambda *a, **k: ''), \
             mock.patch.object(gate, 'check', lambda *a, **k: ''), mock.patch.object(bg, '_run', run), mock.patch.object(bg, 'after', lambda *a, **k: ''), \
             mock.patch.object(bg, 'address', lambda sid, st=None: 'about:blank'), mock.patch.object(bv, 'installed', lambda: True), \
             mock.patch.object(bv, 'state', lambda sid, fresh=False: {'open': up, 'url': 'about:blank'}), mock.patch.object(bv, 'start', lambda sid, u: True), \
             mock.patch.object(bv, 'unstick', lambda sid, **k: True), mock.patch.object(bv, 'page_now', lambda sid: peek or {}), \
             mock.patch.object(bv, 'close', lambda sid, tid=None: closed.append(sid)), mock.patch.object(webtools, 'PAGE_WAIT', 0.6), \
             mock.patch.object(webtools, 'LAUNCH', launch):
            said = agenttools.call(s, tid, 'browser', a, {}); hung = not back.is_set()      # ...answered while its open still hung, or after
            release.set(); time.sleep(0.3)              # the sleep is the point: a bounded look - the late act gets its chance to reach the browser, and must not
        return said, hung, ran, closed

    def test_an_open_onto_a_browser_that_never_answers_is_not_done_within_its_bound_and_the_browser_is_closed(self):
        from taskuary import agenttools
        said, hung, ran, closed = self.call({'act': 'open', 'url': self.URL}, hang=True)
        self.assertTrue(hung, 'answered within its bound while the open still hung, never after it')
        self.assertTrue(said.startswith(f'{agenttools.NOT_DONE}the browser did not answer for 1 s'), said)
        self.assertIn(f'\n{agenttools.NEXT_STEP}open the address again', said)
        self.assertEqual(closed, ['hang1'])
        # ...and the act answered late sends the browser nothing more: its next driver call is refused, never run among the agent's next ones
        self.assertEqual([r for r in ran if r[0] == 'ran'], [('ran', ['open', self.URL])], ran)

    def test_a_page_still_loading_answers_with_what_has_arrived_said_as_still_loading(self):
        from taskuary import agenttools
        said, hung, _, closed = self.call({'act': 'open', 'url': self.URL}, hang=True,
                                          peek={'url': self.URL, 'text': 'MSO explained\nBefore you continue\nAccept all\nReject all'})
        self.assertTrue(hung, 'answered within its bound while the open still hung, never after it')
        self.assertTrue(said.startswith(f'{agenttools.DONE}Opened it, but the page was still loading after 1 s'), said)
        self.assertIn(f'PAGE {self.URL}\nMSO explained\nBefore you continue', said)
        self.assertEqual(closed, [])

    def test_a_cold_open_gets_the_launch_on_top_of_its_bound(self):
        said, hung, _, _ = self.call({'act': 'open', 'url': self.URL}, hang=True, up=False, launch=1.0)
        self.assertTrue(hung); self.assertIn('did not answer for 2 s', said)        # 0.6 + 1.0: the launch on top of the bound
        said, _, _, _ = self.call({'act': 'open', 'url': self.URL}, hang=True, launch=1.0)
        self.assertIn('did not answer for 1 s', said)                              # ...a browser that is up: the bound alone

    def test_the_live_call_with_an_address_and_no_act_is_an_open_and_says_so(self):
        "The exact call: `mcp__taskuary__browser {\"url\": ...}` - prefixed, no act. An address alone is an open, said in its answer."
        from taskuary import agenttools
        said, _, ran, _ = self.call({'url': self.URL}, hang=False)
        self.assertIn(('ran', ['open', self.URL]), ran)
        self.assertTrue(said.startswith(agenttools.DONE), said)
        self.assertIn('no `act` was given - a `url` alone is act open', said)


class WorkdirTests(unittest.TestCase):
    def test_a_general_task_works_in_its_own_folder_and_a_coding_task_in_its_checkout(self):
        from taskuary import general, outputs
        import tempfile
        repo = Path(tempfile.gettempdir()) / 'ledger'
        s = MemoryStore()
        tid = s.create_task({'Title': 'Compare two quotes', 'Summary': 'go', 'Kind': 'general', 'Status': 'open'}, 'owner')
        self.assertEqual(Path(general.workdir(s, tid)), outputs.work_folder(tid))
        tid = s.create_task({'Title': 'Fix the build', 'Summary': 'go', 'Kind': 'coding', 'Status': 'open'}, 'owner')
        with mock.patch('taskuary.agentchannels.cwd_of', return_value=str(repo)): self.assertEqual(Path(general.workdir(s, tid)), repo)


if __name__ == '__main__': unittest.main()


def test_a_hipaa_profiles_search_goes_through_its_gateway_or_nowhere():
    """A HIPAA profile's web_search fell through to a connected public search card, then a search engine's results page: the query - a
    patient's words - left for a hosted service. There only the task's HIPAA AI card searches; without its search, one line, nothing sent."""
    from taskuary import harness
    s = MemoryStore()
    tid = s.create_task({'Title': 'Wound care follow-up', 'Summary': 'go', 'Kind': 'general', 'Status': 'open'}, 'owner')
    gw = s.save_connector({'Type': 'hipaa_ai', 'Name': 'HIPAA AI', 'Active': 1, 'ConfigJson': '{}'}, 't')
    s.save_connector({'Type': 'tavily', 'Name': 'Tavily', 'Active': 1, 'ConfigJson': '{}', 'Secret': 'k'}, 't')
    on_gw = mock.patch.object(harness, '_task_card', return_value={'ConnectorId': gw, 'Type': 'hipaa_ai'})
    q = 'pressure ulcer stage 3 dressing for Gail Moreno'
    for brain, card in ((mock.Mock(spec=[]), on_gw), (mock.Mock(**{'search.side_effect': RuntimeError('400')}), on_gw),
                        (mock.Mock(**{'search.return_value': 'public answer'}), mock.patch.object(harness, '_task_card', return_value=None))):
        system, fetch = mock.Mock(return_value='card results'), mock.Mock(return_value='PAGE results')
        with card: out = webtools.search(s, tid, q, brain, system, fetch)
        system.assert_not_called(); fetch.assert_not_called()
        assert out.startswith('Not searched: this is a HIPAA profile') and '\n' not in out and 'web_fetch' in out, out
        assert not getattr(brain, 'search', mock.Mock()).called or card is on_gw      # ...another card's own search is a hosted service too
    system, fetch = mock.Mock(), mock.Mock()
    with on_gw: out = webtools.search(s, tid, q, mock.Mock(**{'search.return_value': 'Stage 3: moist dressing'}), system, fetch)
    assert out == 'Stage 3: moist dressing'; system.assert_not_called(); fetch.assert_not_called()
