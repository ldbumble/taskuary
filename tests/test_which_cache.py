"""Where a CLI is, asked once - and still the answer shutil.which would give now (perf report 2.7, 2026-10-19).

Every setup, first-run, agents and CLI request scanned PATH for every AI CLI: ~13,300 stats a request, a second or more
behind a bare spinner. The owner's rule for the fix: "not how it works, just working faster". So each test here pins
an answer to the uncached one: a CLI that appears, one that goes away, a PATH that changes, a mock that stands in."""
import os, shutil, tempfile, unittest
from pathlib import Path
from unittest import mock

from taskuary import cliinstall, clis, pathcache

EXE = 'nwtool.exe' if os.name == 'nt' else 'nwtool'


class WhichCacheTests(unittest.TestCase):
    def setUp(self):
        self.a, self.b = tempfile.mkdtemp(), tempfile.mkdtemp()
        env = mock.patch.dict(os.environ, {'PATH': os.pathsep.join([self.a, self.b])}); env.start(); self.addCleanup(env.stop)
        ttl = mock.patch.object(pathcache, 'SIG_TTL', 0); ttl.start(); self.addCleanup(ttl.stop)   # every look re-reads the mtimes
        self.n, real = [0], shutil.which
        def counting(*a, **k): self.n[0] += 1; return real(*a, **k)
        p = mock.patch.object(pathcache, '_scan', counting); p.start(); self.addCleanup(p.stop)
        pathcache.forget()

    def put(self, d, name=EXE):
        f = Path(d) / name; f.write_text('#!/bin/sh\ntrue\n'); f.chmod(0o755); return f

    def test_a_second_look_does_not_scan_again(self):
        self.put(self.b)
        first = pathcache.which('nwtool')
        self.assertEqual(Path(first).resolve(), (Path(self.b) / EXE).resolve())
        for _ in range(5): self.assertEqual(pathcache.which('nwtool'), first)
        self.assertEqual(self.n[0], 1)

    def test_a_cli_installed_after_the_first_look_is_found(self):
        self.assertIsNone(pathcache.which('nwtool'))
        self.put(self.b)
        self.assertEqual(Path(pathcache.which('nwtool')).resolve(), (Path(self.b) / EXE).resolve())

    def test_a_copy_earlier_on_path_wins_as_it_would_uncached(self):
        self.put(self.b); pathcache.which('nwtool')
        self.put(self.a)
        self.assertEqual(Path(pathcache.which('nwtool')).resolve(), (Path(self.a) / EXE).resolve())

    def test_a_removed_cli_is_gone(self):
        f = self.put(self.b); self.assertTrue(pathcache.which('nwtool'))
        f.unlink()
        self.assertIsNone(pathcache.which('nwtool'))

    def test_a_changed_path_is_its_own_question(self):
        self.put(self.b); self.assertTrue(pathcache.which('nwtool'))
        with mock.patch.dict(os.environ, {'PATH': self.a}): self.assertIsNone(pathcache.which('nwtool'))
        self.assertIsNone(pathcache.which('nwtool', path=self.a))
        self.assertTrue(pathcache.which('nwtool', path=self.b))

    def test_forget_scans_again(self):
        pathcache.which('nwtool'); pathcache.forget(); pathcache.which('nwtool')
        self.assertEqual(self.n[0], 2)

    def test_a_mock_of_which_is_asked_never_the_cache(self):
        self.put(self.b); self.assertTrue(pathcache.which('nwtool'))
        with mock.patch.object(shutil, 'which', return_value=None): self.assertIsNone(pathcache.which('nwtool'))
        with mock.patch.object(shutil, 'which', side_effect=lambda c, path=None: '/x/' + c): self.assertEqual(pathcache.which('nwtool'), '/x/nwtool')
        answers = iter(['/x/one', None])     # a stateful double is asked every time, as it was before the cache
        with mock.patch.object(shutil, 'which', side_effect=lambda c, **k: next(answers)):
            self.assertEqual(pathcache.which('nwtool'), '/x/one'); self.assertIsNone(pathcache.which('nwtool'))
        self.assertEqual(self.n[0], 1, 'the doubles were asked, never the real scan')

    def test_an_aged_answer_is_given_at_once_and_looked_again_behind_it(self):
        # the live shape: every answer aged out together and each request rescanned behind the lock - 5-18 s a page load
        import time
        f = self.put(self.b); first = pathcache.which('nwtool')
        with mock.patch.object(pathcache, 'MAX_AGE', 0):
            slow = lambda *a, **k: (time.sleep(0.5), self.n.__setitem__(0, self.n[0] + 1))[1] or shutil.which(*a, **k)
            with mock.patch.object(pathcache, '_scan', slow):
                t = time.monotonic(); self.assertEqual(pathcache.which('nwtool'), first); self.assertLess(time.monotonic() - t, 0.3)
                for _ in range(100):
                    if self.n[0] == 2: break
                    time.sleep(0.05)
        self.assertEqual(self.n[0], 2, 'looked again once, behind the answer')
        f.unlink(); self.assertIsNone(pathcache.which('nwtool'), 'a folder that changed is scanned before it answers')

    def test_a_mode_or_explicit_path_is_its_own_question(self):
        self.put(self.b); pathcache.which('nwtool'); pathcache.which('nwtool', path=self.b); pathcache.which('nwtool', mode=os.F_OK)
        self.assertEqual(self.n[0], 3)
        self.assertEqual(pathcache.which('nwtool', mode=os.F_OK), shutil.which('nwtool', mode=os.F_OK))

    def test_a_directory_in_the_name_is_never_remembered(self):
        f = self.put(self.b); self.assertEqual(pathcache.which(str(f)), shutil.which(str(f))); pathcache.which(str(f))
        self.assertEqual(self.n[0], 2)

    def test_detection_says_what_uncached_detection_says(self):
        self.put(self.b, 'claude.cmd' if os.name == 'nt' else 'claude')
        with mock.patch.object(cliinstall, 'npm', return_value=''): want = clis.detect(None)
        with mock.patch.object(cliinstall, 'npm', return_value=''):
            self.assertEqual(clis.detect(None), want)
            n = self.n[0]; self.assertEqual(clis.detect(None), want)
        self.assertEqual(self.n[0], n, 'a third detect over an unchanged PATH scans nothing')

    def test_an_install_phase_change_forgets(self):
        pathcache.which('nwtool'); cliinstall._set('installing', 'claude'); pathcache.which('nwtool')
        self.assertEqual(self.n[0], 2)
        cliinstall.reset()

    def test_a_dir_put_on_path_is_searched(self):
        c = tempfile.mkdtemp(); self.put(c); self.assertIsNone(pathcache.which('nwtool'))
        with mock.patch.object(cliinstall, 'persist_windows'), mock.patch.object(cliinstall, 'persist_posix'): cliinstall.ensure_on_path(c)
        self.assertEqual(Path(pathcache.which('nwtool')).resolve(), (Path(c) / EXE).resolve())


class SharedSignatureTests(unittest.TestCase):
    def test_a_burst_reads_the_directories_once(self):
        d = tempfile.mkdtemp(); pathcache.forget()
        with mock.patch.dict(os.environ, {'PATH': d}), mock.patch.object(pathcache, '_mtime', wraps=pathcache._mtime) as m:
            for c in ('nwa', 'nwb', 'nwc', 'nwa', 'nwb'): pathcache.which(c)
        self.assertEqual(m.call_count, 2 if os.name == 'nt' else 1)      # the dir (and on Windows the cwd), once


if __name__ == '__main__':
    unittest.main()


def test_a_folder_on_many_paths_is_read_once_a_second_for_all_of_them():
    """The owner's restart, 2026-11-16: the CLIs are looked up on a dozen PATHs (each connection's, npm's, the session's), and each read all
    of its folders again every second - ~10 s of the page's first minute. A folder's signature now serves every PATH that holds it."""
    a, b, c = tempfile.mkdtemp(), tempfile.mkdtemp(), tempfile.mkdtemp()
    read, real = [], pathcache._mtime
    pathcache.forget()
    with mock.patch.object(pathcache, '_mtime', side_effect=lambda d: (read.append(d), real(d))[1]), mock.patch.object(pathcache, 'SIG_TTL', 60):
        for path in (os.pathsep.join([a, b]), os.pathsep.join([b, c]), os.pathsep.join([a, c]), os.pathsep.join([c, b, a])):
            pathcache.which('nwtool', path=path)
    assert sorted(x for x in read if x in (a, b, c)) == sorted([a, b, c]), read
    pathcache.forget()


def test_the_start_makes_the_pages_first_reads_so_the_page_finds_them_made(monkeypatch):
    """The owner's restart, 2026-11-16: the setup, first-run and agents reads each looked for every AI CLI on every PATH folder inside the
    page's first requests, 2-6 s each beside the start's own work. The start makes those reads first (server._warm_reads): the page's own
    then scans nothing."""
    from taskuary import server, setup as setup_mod
    from taskuary.store import MemoryStore
    monkeypatch.setattr(server, 'store', MemoryStore())
    pathcache.forget()
    n, real = [0], pathcache._scan
    monkeypatch.setattr(pathcache, '_scan', lambda *a, **k: (n.__setitem__(0, n[0] + 1), real(*a, **k))[1])
    monkeypatch.setattr(pathcache, 'SIG_TTL', 60); monkeypatch.setattr(pathcache, 'MAX_AGE', 600)
    server._warm_reads()
    assert n[0] > 0, 'the start looked'
    n[0] = 0
    setup_mod.page(server.store); server.first_run_state(); server.agents()
    assert n[0] == 0, f'the page scanned PATH {n[0]} times after the start had'
    pathcache.forget()


def test_the_rail_is_made_ahead_beside_the_other_first_reads_not_behind_them(monkeypatch):
    """The owner's restart, 2026-12-08: the rail was made last, behind the agents read (3.4 s), so the page asked for it first and its first
    read took 7 s. It is made on its own thread from the start: here it is made while the agents read is still going."""
    import threading
    from taskuary import server
    from taskuary.store import MemoryStore
    monkeypatch.setattr(server, 'store', MemoryStore())
    rail_made, seen = threading.Event(), []
    monkeypatch.setattr(server, 'agents', lambda: seen.append(rail_made.wait(5)))
    monkeypatch.setattr(server, '_walk_settled', lambda *a, **k: True)
    monkeypatch.setattr(server, '_pile_payload', lambda *a, **k: rail_made.set())
    server._warm_reads()
    assert seen == [True], 'the rail waited behind the agents read'
