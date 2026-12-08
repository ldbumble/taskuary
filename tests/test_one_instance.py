"""One live Taskuary per data folder (instance.py), and only the owner's real one writes the hooks every CLI runs (hooks.user_wide)."""
import json, os, tempfile, pytest
from fastapi.testclient import TestClient
from taskuary import config, guard, hooks, instance, origin, server
from taskuary.store import MemoryStore


class Elsewhere:
    "This process's lock on `home`, re-labelled as another process's: still held, but no longer in our own table."
    def __init__(self, home, url='http://127.0.0.1:7999'): self.home, self.url = home, url
    def __enter__(self):
        assert instance.claim(self.url, home=self.home)
        self.f = instance._HELD.pop(instance._key(self.home)); return self
    def __exit__(self, *a): self.f.close()


def test_a_second_claim_on_a_held_folder_is_refused_and_names_the_holder():
    with tempfile.TemporaryDirectory() as d:
        with Elsewhere(d):
            assert not instance.claim('http://127.0.0.1:8001', home=d)
            assert instance.holder(d) == {'pid': os.getpid(), 'url': 'http://127.0.0.1:7999'}
        assert instance.holder(d) == {}                                # the holder gone - however it went - the folder is free
        assert instance.claim('http://127.0.0.1:8001', home=d) and instance.claim(home=d)     # ...and ours, again and again
        assert instance.holder(d) == {}                                # we are not "another" Taskuary
        instance.release(d)

def test_the_server_will_not_start_on_a_folder_another_taskuary_holds():
    with Elsewhere(config.home()):
        with pytest.raises(RuntimeError, match='already running'):
            with TestClient(server.app): pass
    with TestClient(server.app): assert instance._key(config.home()) in instance._HELD
    assert instance._key(config.home()) not in instance._HELD           # let go on shutdown

def test_a_test_or_demo_home_is_not_the_real_instance(monkeypatch):
    assert not hooks.user_wide()
    monkeypatch.setattr(config, 'home', lambda: config.Path.home() / '.taskuary')     # only asked, never opened
    assert hooks.user_wide()
    monkeypatch.setenv('TASKUARY_DEMO', '1'); assert not hooks.user_wide()

def test_a_strangers_session_on_another_instance_reports_its_events_with_its_own_token():
    s, t = MemoryStore(), 7
    d = json.load(open(origin.session_settings(s, t), encoding='utf-8'))['hooks']
    srv = config.load()['server']
    for e in hooks.EVENTS:
        cmd = d[e][-1]['hooks'][0]['command']
        assert hooks.MARK in cmd and hooks.header_file(guard.stranger_token(srv, t)) in cmd and srv['agent_token'] not in cmd
    assert '/api/hooks/claude/floor' in d['PreToolUse'][0]['hooks'][0]['command']           # the floor still first


def test_a_run_that_ends_says_why_and_the_next_start_says_how_a_hard_end_went(tmp_path):
    """His live log, 2026-12-08: twice the app was gone with no line at all. A run that took its folder and then crashed natively or was
    killed leaves its marker, with faulthandler's stacks for a crash; the next start says which, in the log. An orderly stop says its reason."""
    import subprocess, sys
    from pathlib import Path
    from loguru import logger
    from taskuary import logs
    root, f, home = Path(__file__).resolve().parents[1], tmp_path / 'run.py', tmp_path / 'home'
    home.mkdir()
    def run(end):           # ...a run of its own, as reports.run_python_script runs a script: isolated, one file in the test's temp root
        f.write_text(f"import sys; sys.path.insert(0, r'{root}')\nfrom taskuary import instance, logs; assert instance.claim('', home=r'{home}')\n{end}\n")
        subprocess.run([sys.executable, '-I', str(f)], capture_output=True, timeout=120)
    said = []; sink = logger.add(lambda m: said.append(str(m)), level='INFO', format='{message}')
    try:
        def next_start():
            said.clear(); assert instance.claim(home=home); instance.release(home); return '\n'.join(said)
        run('import faulthandler; faulthandler._sigsegv()')
        out = next_start(); assert 'ended without an orderly stop - a native crash, its stacks' in out and 'run.py", line 3' in out, out
        run('import os; os._exit(9)')
        assert 'killed, its window closed, or a crash that left no stack' in next_start()
        run(f"logs.ending('Quit was pressed'); instance.release(r'{home}')")
        out = next_start(); assert 'ended without' not in out and not (home / logs.RUN).exists()
        logs.ending('Quit was pressed'); assert 'Taskuary stops - Quit was pressed' in next_start()
        # ...and what Python only printed to his terminal before it went - "Exception ignored in tp_clear of memoryview" - is in the log too
        import types
        logs._hooks(); said.clear()
        sys.unraisablehook(types.SimpleNamespace(exc_type=BufferError, exc_value=BufferError('memoryview has 1 exported buffer'), exc_traceback=None,
                                                 err_msg='Exception ignored in tp_clear of', object=memoryview))
        assert 'Python ignored BufferError: memoryview has 1 exported buffer' in '\n'.join(said)
    finally: logger.remove(sink)
