"""THE COMPOSER SCRIPTS, RUN AGAINST A REAL PAGE (the code judge, 2026-12-02: every test of the post road answered sitepost's scripts by hand, so a
composer with no <form> - as X's has none - fell through unseen). An invented network's two composers, drawn in a headless Chrome: one with no
form whose Share the words turn on, beside a photo button, a menu and an always-on Draft; one a form with a title. The real scripts read them by
their structure alone. Skipped where no Chrome is installed."""
import json, os, shutil, threading, subprocess, tempfile, time, urllib.parse, urllib.request
import pytest

from taskuary import browserview, signin, sitepost

FORMLESS = """<!doctype html><body><main>
<div class="composer"><div id="box" contenteditable="true" role="textbox" aria-multiline="true" style="width:420px;height:120px;border:1px solid"></div>
<div class="bar"><button type="button" aria-label="Add photo"><input type="file" style="display:none">+</button>
<button type="button" aria-haspopup="menu">Emoji</button><button type="button">Draft</button><button id="send" type="button" disabled>Share</button></div></div>
<section id="feed"></section></main>
<script>const box = document.getElementById('box'), send = document.getElementById('send');
box.addEventListener('input', () => { send.disabled = !box.innerText.trim(); });
send.addEventListener('click', () => { const a = document.createElement('article'); a.innerText = box.innerText; document.getElementById('feed').appendChild(a);
  box.innerText = ''; send.disabled = true; });</script></body>"""
FORM = """<!doctype html><body><form action="#" onsubmit="return false"><label for="t">Title</label><input id="t" name="title" style="width:300px">
<textarea name="text" style="width:420px;height:120px"></textarea><input type="file" name="media">
<button type="button">Photo</button><button type="submit">Post</button></form></body>"""


@pytest.fixture
def page(allow_test_port):
    exe = browserview.installed_chrome() or shutil.which('chrome') or shutil.which('google-chrome') or shutil.which('chromium')
    if not exe: pytest.skip('no Chrome on this computer')
    prof = tempfile.mkdtemp(prefix='tq-composer-')
    for k in ('APPDATA', 'LOCALAPPDATA'): os.makedirs(os.environ[k], exist_ok=True)      # ...Chrome reads a home without them as its default one
    p = subprocess.Popen([exe, '--headless=new', '--remote-debugging-port=0', f'--user-data-dir={prof}', '--no-first-run', '--no-default-browser-check',
                          'about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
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


def test_a_composer_with_no_form_is_read_and_sent_by_its_structure(page):
    c = page(FORMLESS)
    assert c.js(f'({sitepost.PICK})(false)') == {'words': True, 'title': False}
    before = c.js(sitepost.SENDS)
    assert before['form'] is False and len(before['list']) == 2, before          # ...Share and Draft: the photo button and the menu are no send
    assert sitepost.pick(before, c.js(sitepost.SENDS)) == [], 'nothing typed: nothing turned on'
    assert sitepost._type(c, 'words', 'The ledger export now rounds totals to cents.')
    [send] = sitepost.pick(before, c.js(sitepost.SENDS))
    at = c.js(f'({sitepost.AT})({json.dumps(send["i"])})')
    sitepost._click(c, at['x'], at['y'])
    end = time.time() + 5
    while time.time() < end and (s := sitepost.shown(c, 'The ledger export now rounds totals to cents.')).get('held'): time.sleep(.05)
    assert s['held'] is False and s['shown'] is True, s
    # ...and for the agent's own clicks a page that names no send has none (browsergate.sends_form): its Share is never "every covered click"
    sitepost._type(c, 'words', 'Again.'); assert c.js(signin.FORM)['sends'] == []


def test_a_form_composer_names_its_title_its_file_box_and_its_one_submit(page):
    c = page(FORM)
    assert c.js(f'({sitepost.PICK})(true)') == {'words': True, 'title': True}
    assert sitepost._type(c, 'title', 'Strollers, then and now') and sitepost._type(c, 'words', 'A short history.')
    got = c.js(sitepost.SENDS)
    assert got['form'] is True and len(sitepost.pick({}, got)) == 1, got
    assert c.js(signin.FORM)['sends'] == ['Post']
    assert (c.call('Runtime.evaluate', {'expression': sitepost.FILE_BOX, 'returnByValue': False}).get('result') or {}).get('objectId')
