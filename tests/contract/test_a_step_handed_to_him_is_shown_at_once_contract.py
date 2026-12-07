"""A STEP HANDED TO HIM ON A PAGE IS ON HIS SCREEN AT ONCE, HOWEVER BUSY THE AGENT'S BROWSER - LOCKED (the owner, 2026-12-07: "this is the most
important bug" - "saying it's open but it's not").

The live shape: a Codex agent opened a sign-in page and handed the step to him; its call held at the card. His screen read the task to learn
the page was his to show, and that read asked the agent's busy Chrome for its tabs again and again, 3 s a time: 47 s before it answered, and he
saw the card and no page. A read for his screen never waits on the agent's Chrome - it says what was last seen; a press asks it live.
Real code (the server's own read, the real coding session), no browser, no model. The people are invented.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import tempfile
import threading
import time
from unittest import mock

from fastapi.testclient import TestClient

from taskuary import acpcoding, agenttools, browserview, pagestep, server, terminal
from taskuary.store import MemoryStore
from taskuary.testing import Factory

PAGE = '{"url": "https://portal.vendor.example/signin", "targetId": "T1"}'


def test_the_page_his_step_is_on_is_said_to_his_screen_at_once_while_the_agents_chrome_is_slow():
    s = MemoryStore(); tid = Factory(s).task('Payroll roster'); s.update_task(tid, {'Kind': 'coding', 'Status': 'in_progress'}, 'owner')
    run = acpcoding.ACPCoding(s, {}, ['codex'], [], tempfile.mkdtemp(), 'Codex', tid, 'codex', 'codex', sid='run1')
    asked = []
    def slow_chrome(sid, path):
        asked.append(path); time.sleep(3)
        return [{'type': 'page', 'id': 'T1', 'url': 'https://portal.vendor.example/signin'}]
    with mock.patch.dict(terminal.SESSIONS, {'run1': run}, clear=True), mock.patch.object(server, 'store', s), \
         mock.patch.object(browserview, '_read', lambda name, what: '9222' if what == 'stream' else PAGE), \
         mock.patch.object(browserview, '_listening', lambda *a, **k: True), mock.patch.object(browserview, 'listens', lambda *a, **k: True), \
         mock.patch.object(browserview, '_devtools', slow_chrome):
        browserview.your_turn(s, tid, 'run1', 'Sign in to the vendor portal', watch=None); pagestep.sync(s, tid)
        rids = [r['ReviewId'] for r in s._rows("SELECT ReviewId FROM review WHERE TaskId=?", (tid,))]
        over = threading.Event()
        threading.Thread(target=agenttools.wait_for, args=(s, tid, rids, over.is_set), daemon=True).start()      # ...the agent held at the card
        try:
            c = TestClient(server.app, base_url='http://127.0.0.1', headers={'X-Taskuary-Token': server.cfg['server'].get('token') or ''})
            asked.clear(); t0 = time.perf_counter()
            got = c.get(f'/api/tasks/{tid}/conversation').json()
            took = time.perf_counter() - t0
        finally: over.set()
    assert got['needsOwner'] is True, 'his screen is told the page is his'
    assert asked == [] and took < 2, f'his screen waited {took:.1f}s on the agent\'s Chrome ({len(asked)} asks)'
