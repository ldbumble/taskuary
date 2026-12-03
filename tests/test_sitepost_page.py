"""THE POST ROAD, RUN AGAINST REAL PAGES (the code judge, 2026-12-02: every test of the post road answered sitepost's scripts by hand, so a
composer with no <form> fell through unseen; a send was matched by its label, a title by /title|subject/, and "posted" was the body holding the
words' first 80 characters). Invented networks' composers, drawn in a headless Chrome, and his pressed card put up on each by the real road
(sitepost.run): the page is read by its structure alone. Skipped where no Chrome is installed."""
import json, os, shutil, threading, subprocess, tempfile, time, urllib.parse, urllib.request
from types import SimpleNamespace
from unittest import mock
import pytest

from taskuary import browserview, sitepost

import sys
# ...a real Chrome on the macOS CI runner hangs a whole shard (faulthandler at 120 s, the shard's other tests never run); Windows and Linux drive it
pytestmark = [pytest.mark.site_post, pytest.mark.skipif(sys.platform == 'darwin' and bool(os.environ.get('CI')), reason='headless Chrome hangs on the macOS runner')]
BAR = """<button type="button" aria-label="Add photo"><input type="file" style="display:none">+</button>
<button type="button" aria-haspopup="menu">Emoji</button>"""
FEED = """<section id="feed"><article><p>The ledger export now rounds totals to cents.</p><a href="https://social.example/p/1"><time>May 2</time></a></article></section>"""
# ...a composer with no form, whose Share the words turn on; its post appears in the feed as an article with its own dated link
FORMLESS = """<!doctype html><body><main><div class="composer"><div id="box" contenteditable="true" role="textbox" aria-multiline="true"
style="width:420px;height:120px;border:1px solid"></div><div class="bar">""" + BAR + """<button type="button">Draft</button>
<button id="send" type="button" disabled>Share</button></div></div>""" + FEED + """</main>
<script>const box = document.getElementById('box'), send = document.getElementById('send');
box.addEventListener('input', () => { send.disabled = !box.innerText.trim(); });
send.addEventListener('click', () => { const a = document.createElement('article'); a.innerHTML = '<p></p><a href="https://social.example/p/2"><time>now</time></a>';
  a.firstChild.innerText = box.innerText; document.getElementById('feed').prepend(a); box.innerText = ''; send.disabled = true; });</script></body>"""
# ...one whose Post is always lit: nothing the words turned on names it as the send
ALWAYS = FORMLESS.replace('<button id="send" type="button" disabled>Share</button>', '<button id="send" type="button">Post</button>')
# ...a form: a title before the words (a tag box after them), its one submit; the post shown on its own page, under the address it had
FORM = """<!doctype html><body><form onsubmit="event.preventDefault(); document.body.innerHTML = '<article><h1></h1><p></p></article>';
document.querySelector('h1').innerText = this.elements.t.value; document.querySelector('p').innerText = this.elements.text.value;">
<input id="t" name="t" style="width:300px"><textarea name="text" style="width:420px;height:120px"></textarea><input name="tags" style="width:200px">
<input type="file" name="media"><button type="button">Photo</button><button type="submit">Post</button></form></body>"""
# ...and one whose Post leads to a sign-in page: the words left the composer, and no post is to be seen
LOGIN = FORMLESS.replace("document.getElementById('feed').prepend(a); box.innerText = ''; send.disabled = true;",
                         "document.body.innerHTML = '<form><input name=user style=width:200px><input type=password name=pw style=width:200px><button>Sign in</button></form>';")


@pytest.fixture
def page(allow_test_port):
    exe = browserview.installed_chrome() or shutil.which('chrome') or shutil.which('google-chrome') or shutil.which('chromium')
    if not exe: pytest.skip('no Chrome on this computer')
    from taskuary import signin
    prof = tempfile.mkdtemp(prefix='tq-composer-')
    for k in ('APPDATA', 'LOCALAPPDATA'): os.makedirs(os.environ[k], exist_ok=True)      # ...Chrome reads a home without them as its default one
    # ...--no-proxy-server: a page on this computer, never a system proxy looked up first (macOS CI timed out navigating to it)
    p = subprocess.Popen([exe, '--headless=new', '--remote-debugging-port=0', f'--user-data-dir={prof}', '--no-first-run', '--no-default-browser-check',
                          '--no-proxy-server', 'about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    try:
        said = []                                                                        # ...its own word of where it listens
        threading.Thread(target=lambda: said.extend(l for l in p.stderr), daemon=True).start()
        end = time.time() + 20
        while not (line := next((l for l in said if 'DevTools listening on ' in l), '')) and time.time() < end: time.sleep(.1)
        assert line, f'Chrome did not start: {said[-3:]}'
        port, path = (u := urllib.parse.urlsplit(line.split('DevTools listening on ', 1)[1].strip())).port, u.path; allow_test_port(port)
        tabs = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{port}/json/list', timeout=5).read())
        c = signin.Cdp(f'ws://127.0.0.1:{port}{path}', next(t['id'] for t in tabs if t.get('type') == 'page'), exact=True)
        def load(html):
            c.call('Page.navigate', {'url': 'data:text/html,' + urllib.parse.quote(html)})
            end = time.time() + 10
            while time.time() < end and c.js("document.readyState + (document.body ? 'b' : '')") != 'completeb': time.sleep(.05)
            return c
        yield load
        c.close()
    finally:
        p.kill(); p.wait(10); shutil.rmtree(prof, ignore_errors=True)


def put_up(c, post: dict):
    "His press on `post`, put up by the real road (sitepost.run) on the page `c` is on. -> (its card's view, what its agent was told)."
    from types import SimpleNamespace
    from taskuary import card, general
    from taskuary.store import MemoryStore
    s = MemoryStore(); tid = s.create_task({'Title': 'Post the ledger change', 'Kind': 'general', 'Status': 'open'}, 'owner')
    rid = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps(post)})
    s.decide_review(rid, 'approved', json.dumps({**post, 'result': {'browser': True, 'posting': 'https://social.example/compose', 'sid': 'run1'}}), 'owner')
    told, kept = [], SimpleNamespace(**{k: getattr(c, k) for k in ('js', 'call', 'enter', 'fields')}, close=lambda: None)
    with mock.patch.object(sitepost, 'opened', lambda sid, page: kept), mock.patch.object(sitepost, 'WENT_WAIT', 3), \
         mock.patch.object(general, 'to_agent', lambda st, t, said, *a, **k: told.append(said) or 'told'), mock.patch.object(browserview, 'done_with', lambda *a: True):
        sitepost.run(s, rid)
    return card.view(s, s.get_review(rid)), told


X = lambda words: {'action': 'run_tool', 'type': 'x_post', 'network': 'X', 'text': words}


def test_a_composer_with_no_form_is_sent_by_the_control_its_words_turned_on_and_posted_where_a_new_post_carries_them(page):
    """No <form>, as X's has none: its send is the one control the words turned on - never Draft, the photo button or a menu, never by its
    label. The same words already in the feed are no proof: only a post that was not there before is, and its own dated link is its link."""
    v, told = put_up(page(FORMLESS), X('The ledger export now rounds totals to cents.'))
    assert (v['state'], v['post'], v['url'], told) == ('done', 'posted', 'https://social.example/p/2', []), (v, told)


def test_a_composer_whose_post_is_always_lit_names_no_send_and_moves_on_to_the_agent(page):
    c = page(ALWAYS)
    v, told = put_up(c, X('Northwind closes the month in four days.'))
    assert (v['state'], v['post']) == ('handed', 'handing') and len(told) == 1 and 'no one control that sends' in told[0], (v, told)
    assert 'Northwind closes' in c.js("document.getElementById('box').innerText"), 'written, never sent'


def test_a_form_composer_takes_its_title_by_structure_and_its_one_submit(page):
    """The title is the one single-line box of the composer before its words - never a box named "title": the tag box after the words is not it."""
    post = {'action': 'run_tool', 'type': 'reddit_post', 'subreddit': 'strollers', 'title': 'Strollers, then and now', 'text': 'A short history.\nWith pictures.'}
    c = page(FORM)
    v, told = put_up(c, post)
    assert (v['state'], v['post'], v['url'], told) == ('done', 'posted', '', []), (v, told)          # ...shown on its own page: no link of its own
    assert c.js("document.querySelector('h1').innerText") == 'Strollers, then and now'


def test_a_post_whose_page_turns_into_a_sign_in_is_sent_and_not_seen_and_its_agent_checks_it(page):
    v, told = put_up(page(LOGIN), X('Gail Moreno joins the finance team on Monday.'))
    assert (v['state'], v['post']) == ('handed', 'unconfirmed') and len(told) == 1 and 'does not show the post' in told[0], (v, told)


# ...a composer whose Post leads to the post's own page (a route change, as X's does): the post there carries no link of its own
ROUTED = FORMLESS.replace("document.getElementById('feed').prepend(a); box.innerText = ''; send.disabled = true;",
                          "history.pushState({}, '', '/@alex/2'); document.body.innerHTML = '<article><p></p></article>'; "
                          "document.querySelector('p').innerText = box.innerText;")


def test_a_post_whose_send_leads_to_its_own_page_has_that_page_as_its_link(page, allow_test_port):
    """Walk 5: X's Post led to /@alex/2 and the card read "Posted" with no link. The page the send went to, carrying the new post, is its link."""
    import http.server
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.send_header('Content-Type', 'text/html'); self.end_headers(); self.wfile.write(ROUTED.encode())
        def log_message(self, *a): pass
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); port = allow_test_port(srv.server_address[1])
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        c = page('<p>blank</p>'); c.call('Page.navigate', {'url': f'http://127.0.0.1:{port}/compose'}, timeout=30)
        end = time.time() + 10
        while time.time() < end and not c.js("!!document.getElementById('box')"): time.sleep(.05)
        v, told = put_up(c, X('The ledger export now rounds totals to cents.'))
        assert (v['state'], v['post'], v['url'], told) == ('done', 'posted', f'http://127.0.0.1:{port}/@alex/2', []), (v, told)
    finally: srv.shutdown()


def test_a_tab_put_up_on_its_card_wakes_nobody_while_another_tab_of_its_card_waits(page):
    """Walk 5: X's tab of four went up on the card and its agent was woken - its job unmet - while Bluesky, LinkedIn and Reddit still waited:
    it wrote under the card. A set is one action card: its one wake comes once every tab is settled."""
    from taskuary import card, cardqueue, general
    from taskuary.store import MemoryStore
    s = MemoryStore(); tid = s.create_task({'Title': 'Post the ledger change', 'Kind': 'general', 'Status': 'open'}, 'owner')
    s.add_comment(tid, 'assistant', general.SUMMARY_TYPE, json.dumps({'did': 'The posts are set up.', 'on_you': [], 'nothing_left': False}))
    x, li = X('The ledger export now rounds totals to cents.'), {'action': 'run_tool', 'type': 'linkedin_post', 'text': 'The ledger export now rounds totals to cents.'}
    rid, other = [s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Batch': 'b1', 'DraftText': json.dumps(p)}) for p in (x, li)]
    s.decide_review(rid, 'approved', json.dumps({**x, 'result': {'browser': True, 'posting': 'https://social.example/compose', 'sid': 'run1'}}), 'owner')
    told, c = [], page(FORMLESS)
    kept = SimpleNamespace(**{k: getattr(c, k) for k in ('js', 'call', 'enter', 'fields')}, close=lambda: None)
    with mock.patch.object(sitepost, 'opened', lambda sid, pg: kept), mock.patch.object(sitepost, 'WENT_WAIT', 3), \
         mock.patch.object(general, 'to_agent', lambda st, t, said='', *a, **k: told.append(said) or 'told'), mock.patch.object(browserview, 'done_with', lambda *a: True):
        sitepost.run(s, rid)
    assert card.view(s, s.get_review(rid))['post'] == 'posted' and s.get_review(other)['Status'] == 'pending'
    assert told == [], f'a tab put up on its card woke the agent while another tab waited: {told}'


def test_the_agents_own_held_post_click_that_sent_its_composer_reads_as_the_post_it_was(page):
    """Walk 5: the agent's own Post click, held by the browser gate and approved, read "Ran on the page" - no link, no picture. Where the
    composer's words left it and a new post carries them, its card is that post: Posted on the site, with its picture, its link. A click that
    sent nothing (Draft: the words still in the box) stays a click."""
    from taskuary import browsergate, card, signin
    from taskuary.store import MemoryStore
    c, words = page(FORMLESS), 'The ledger export now rounds totals to cents.'
    c.js(f"(() => {{ const b = document.getElementById('box'); b.innerText = {json.dumps(words)}; b.dispatchEvent(new Event('input')); }})()")
    act = {'action': 'browser_act', 'name': 'Hearth', 'site': 'social.example', 'what': 'click the "Share" button', 'fields': [{'t': 'file', 'v': 'C:/files/ledger.png'}]}
    with mock.patch.object(signin, 'looking', lambda sid, f, default=None: f(c)):
        assert browsergate.composed('run1') == words
        c.js("document.querySelector('.bar button:nth-of-type(3)').click()")                     # ...Draft: nothing sent
        assert browsergate.own_post('run1', words, act) == {}
        c.js("document.getElementById('send').click()")
        got = browsergate.own_post('run1', words, act)
    assert got == {'browser': True, 'done': 'posted', 'url': 'https://social.example/p/2', 'picture': True, 'image': 'ledger.png'}, got
    s = MemoryStore(); tid = s.create_task({'Title': 'Post the ledger change', 'Kind': 'general', 'Status': 'open'}, 'owner')
    rid = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps(act)})
    s.decide_review(rid, 'approved', json.dumps({**act, 'result': {'performed': act['what'], **got}}), 'owner')
    v = card.view(s, s.get_review(rid))
    assert (v['post'], v['url'], v['words']) == ('posted', 'https://social.example/p/2', 'Posted on Hearth with its picture - https://social.example/p/2.'), v
