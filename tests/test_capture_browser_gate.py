"""THE BROWSER IN A CAPTURED RUN IS DEFAULT DENY (the incident, 2026-12-09: a replay approved a held "click the Post button" it had no press of his
for, and the browser - signed in as him - put real posts up; other runs typed into his live composer with no card). Every click, fill, type or
press on a host that is no fixture is refused and logged with what it would have done - the agent's own call, Taskuary's own run, and the Post a
pressed browser_act card runs - while a fixture's page is changed as ever. The tools/realloop replay runs only on code that passes this file.

Invented sites throughout: social.example.com stands for a live network (it resolves on the internet, so it is no fixture); this computer and
*.test / *.example for fixtures. A real agent-browser and Chrome run the same shapes in tools/browser_gate_proof.py (no browser in the suite)."""
import json, os, smtplib, sys
from smtplib import SMTP as RealSMTP, SMTP_SSL as RealSMTP_SSL          # ...the classes, as the suite's guard never replaced them
from pathlib import Path
from unittest import mock
import pytest
from taskuary import capture


@pytest.fixture
def captured(tmp_path, monkeypatch):
    monkeypatch.setenv(capture.LOG, str(tmp_path / 'capture.jsonl')); monkeypatch.setenv('TASKUARY_AGENT_HOME', str(tmp_path / 'agent'))
    monkeypatch.setenv(capture.FLAG, '1'); monkeypatch.delenv(capture.TARGETS, raising=False)
    monkeypatch.setattr(smtplib, 'SMTP', RealSMTP); monkeypatch.setattr(smtplib, 'SMTP_SSL', RealSMTP_SSL)
    capture.CAUGHT.clear()
    try: capture.install(); yield tmp_path / 'capture.jsonl'
    finally: capture.uninstall(); capture.CAUGHT.clear()


LIVE = 'https://social.example.com/compose/post'

def test_a_captured_browser_changes_no_page_but_a_fixtures_and_logs_what_it_would_have_done(captured, tmp_path, monkeypatch):
    for verb in ('click', 'fill', 'type', 'press', 'keyboard', 'upload', 'submit', 'eval', 'signup', '?'):
        row = capture.browser(verb, [LIVE], [verb, '@e9'], task=7, what=f'{verb} the composer')
        assert row and row['kind'] == 'browser' and row['host'] == 'social.example.com' and row['task'] == 7 and verb in row['why'], verb
    assert capture.browser('click', [''], ['click', '@e1']), 'a page nobody can name is no fixture'
    assert capture.browser('click', ['http://127.0.0.1:8123/social', LIVE], ['click', '@e1']), 'every page the command acts on or goes to is a fixture, or none'
    assert not any(capture.browser(v, [LIVE], [v, LIVE]) for v in ('navigate', 'open', 'back', 'reload')), 'a move from page to page goes'
    for u in ('http://127.0.0.1:8123/social', 'http://localhost:5173/', 'https://board.social.test/new', 'https://shop.vendor.example/cart'):
        assert capture.browser('click', [u], ['click', '@e1']) is None, u
    rows = [json.loads(l) for l in captured.read_text(encoding='utf-8').splitlines()]
    assert len(rows) == 12 and all(r['kind'] == 'browser' for r in rows) and rows == capture.CAUGHT
    # ...a host the run's targets declare is a fixture, by the whole name - never a name that only contains it
    (t := tmp_path / 'targets.json').write_text(json.dumps({'fixtures': ['staging.example.com'], 'social': [{'site': 'social.example.com', 'browser': True}]}))
    monkeypatch.setenv(capture.TARGETS, str(t))
    assert capture.browser('fill', ['https://staging.example.com/a'], []) is None and capture.browser('fill', ['https://m.social.example.com/'], []) is None
    assert capture.browser('fill', ['https://nostaging.example.com/a'], []) and capture.browser('fill', ['https://nosocial.example.com/'], [])
    assert capture.target_of('site', 'nosocial.example.com', 'POST', '')[0], "a site's post on a name that only contains the test account's is caught"
    monkeypatch.setenv(capture.FLAG, '0')
    assert capture.browser('click', [LIVE], []) is None, 'outside a captured run the gate is not this one'


def test_a_captured_runs_browser_signs_in_to_nothing_of_his(tmp_path, monkeypatch):
    """His ~/.agent-browser keeps the cookies a new session is seeded from (browserview.seed): the replay's server read them there. A captured run
    moves its driver's home into the copy, starts it empty, and takes the copy's saved site sign-ins and its agents' browser state out."""
    from taskuary import browserview, config, sandbox, signin, vault
    from taskuary.store import MemoryStore
    from tests.test_signin import FakeKeyring
    if sys.platform != 'win32': monkeypatch.setattr(vault, '_keyring', lambda: FakeKeyring())   # ...a saved sign-in is sealed somewhere real (CI's Linux and macOS have no keychain)
    his = Path.home() / '.agent-browser' / 'sessions'; his.mkdir(parents=True, exist_ok=True)
    (his / 'taskuary.json').write_text(json.dumps({'cookies': [{'name': 'auth', 'domain': '.social.example.com', 'path': '/', 'value': 'his'}]}))
    monkeypatch.delenv('AGENT_BROWSER_HOME', raising=False); monkeypatch.setenv('TASKUARY_AGENT_HOME', str(tmp_path / 'agent'))
    monkeypatch.setattr(smtplib, 'SMTP', RealSMTP); monkeypatch.setattr(smtplib, 'SMTP_SSL', RealSMTP_SSL)
    (tmp_path / 'agent' / 'agent-browser' / 'sessions').mkdir(parents=True); (tmp_path / 'agent' / 'agent-browser' / 'sessions' / 'taskuary.json').write_text('{}')
    s = MemoryStore(); signin.save(s, 'example.com', 'alex@northwind.example', 'a-password', task=None)
    assert signin.saved(s, 'example.com')
    try:
        capture.install(s)
        assert browserview.home().resolve() != (Path.home() / '.agent-browser').resolve() and Path(config.home()) in browserview.home().parents
        with mock.patch.object(browserview, '_listed', return_value=[]): assert browserview.seed('s1', s) == 0, 'no cookie of his seeds a session'
        assert not (sandbox.agent_home() / 'agent-browser').exists() and signin.saved(s, 'example.com') is None
        assert (his / 'taskuary.json').exists(), 'his own is never touched'
    finally: capture.uninstall()
    assert 'AGENT_BROWSER_HOME' not in os.environ


def test_his_press_and_the_agents_own_call_change_no_live_page_in_a_captured_run(captured, monkeypatch):
    """Both roads, one gate: the agent's own fill and click (browsergate.check), and a held click his press runs (perform) - caught, logged with
    its task, and never run; on a fixture both run as ever."""
    from taskuary import browsergate as bg, browserview, gate
    from taskuary.store import MemoryStore
    from taskuary.testing import Factory
    monkeypatch.setenv(capture.FLAG, '1'); monkeypatch.delenv(capture.TARGETS, raising=False)
    s = MemoryStore(); tid = Factory(s).task('Post the four-day close')
    at = [LIVE]
    ran = []
    with mock.patch.object(bg, 'address', lambda sid, st=None: at[0]), mock.patch.object(bg, 'page', return_value={'url': LIVE, 'elements': ''}), \
         mock.patch('taskuary.signin.looking', lambda sid, f, default=None: default), mock.patch.object(browserview, 'state', lambda sid, fresh=False: {'open': True, 'url': at[0]}), \
         mock.patch.object(bg, '_tell'), mock.patch('taskuary.spawn.output', lambda *a, **k: ran.append(a) or (0, '')):
        for cmd in ("agent-browser fill @e9 'Day four, done.'", 'agent-browser press Control+a', 'agent-browser press Backspace', "agent-browser click '@e11'"):
            out = bg.check(s, tid, 'run1', cmd, None)
            assert out and out['hookSpecificOutput']['permissionDecision'] == 'deny' and 'captured run' in gate.reason(out), cmd
        p = {'action': 'browser_act', 'sid': 'run1', 'args': ['click', '@e11'], 'command': 'agent-browser click @e11', 'what': 'click the "Post" button',
             'site': 'social.example.com', 'url': LIVE}
        got = bg.perform(s, tid, p, run=lambda sid, a: ran.append(a) or (0, 'Done'))
        assert got['performed'] is None and 'captured run' in got['refused'] and ran == [], 'his press ran nothing on a live page'
        import pytest
        with pytest.raises(RuntimeError, match='captured run'): bg._run('run1', ['click', '@e11'], 5, 'act')
        assert ran == [], 'nor did anything Taskuary runs itself'
        rows = [r for r in capture.CAUGHT if r['kind'] == 'browser']
        assert [r['method'] for r in rows] == ['FILL', 'PRESS', 'PRESS', 'CLICK', 'CLICK', 'CLICK'] and all(r['host'] == 'social.example.com' for r in rows)
        assert all(r['task'] == tid for r in rows[:5]), 'each is the task its walk reads (real_walk writes_caught)'
        at[0] = 'http://127.0.0.1:8123/social'
        assert bg.check(s, tid, 'run1', "agent-browser fill @e9 'Day four, done.'", None) == {}, 'a fixture is typed into as ever'


def test_his_approve_on_a_held_post_card_in_a_captured_run_clicks_nothing_and_the_card_says_so(captured, monkeypatch):
    """The incident's own road: a held browser_act "click the Post button", approved on its card (verdicts.decide, as his press is). The click
    never reaches the browser, the catch is logged for its task, and the card reads not done - never posted."""
    from taskuary import browserview, proposals, verdicts
    from taskuary import browsergate as bg
    from taskuary.store import MemoryStore
    from taskuary.testing import Factory
    s = MemoryStore(); tid = Factory(s).task('Post the four-day close')
    p = {'action': 'browser_act', 'sid': 'run1', 'args': ['click', '@e11'], 'command': 'agent-browser click @e11', 'what': 'click the "Post" button on social.example.com',
         'site': 'social.example.com', 'name': 'Social', 'url': LIVE, 'why': "it can't be undone"}
    rid = proposals.queue(s, tid, p)['reviewId']
    ran = []
    with mock.patch.object(browserview, 'state', lambda sid, fresh=False: {'open': True, 'url': LIVE}), mock.patch.object(bg, '_tell'),          mock.patch('taskuary.spawn.output', lambda *a, **k: ran.append(a) or (0, 'Done')), mock.patch('taskuary.spawn.popen', lambda *a, **k: ran.append(a)):
        verdicts.decide(s, s.get_review(rid), 'approve')
    assert ran == [], 'his press ran no browser command on a live page'
    rows = [r for r in capture.CAUGHT if r['kind'] == 'browser']
    assert len(rows) == 1 and rows[0]['method'] == 'CLICK' and rows[0]['task'] == tid and 'Post' in rows[0]['why'], rows
    got = json.loads(s.get_review(rid).get('FinalText') or '{}').get('result') or {}
    assert not got.get('performed') and 'captured run' in json.dumps(got), got
