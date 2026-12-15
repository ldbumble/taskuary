"""Where a CLI is, asked once and kept - a request never looks at the disk to learn it (perf report 2.7, 2026-10-19; the owner,
2026-12-08: "why the heck is it asking about tools every single second? why can't it do that in background once in a while?").

Every setup, first-run, agents and CLI request scanned PATH for every AI CLI: ~13,300 stats a request. Then kept answers re-listed
~80 PATH folders every second on the request instead. Now an answer is scanned once; what Taskuary changes (an install, Connect, Test)
forgets them all, and an aged one is scanned again behind the look - so each test pins what a look sees and when."""
import os, shutil, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock

from taskuary import cliinstall, clis, pathcache

EXE = 'nwtool.exe' if os.name == 'nt' else 'nwtool'


class WhichCacheTests(unittest.TestCase):
    def setUp(self):
        self.a, self.b = tempfile.mkdtemp(), tempfile.mkdtemp()
        env = mock.patch.dict(os.environ, {'PATH': os.pathsep.join([self.a, self.b])}); env.start(); self.addCleanup(env.stop)
        self.n, real = [0], shutil.which
        def counting(*a, **k): self.n[0] += 1; return real(*a, **k)
        p = mock.patch.object(pathcache, '_scan', counting); p.start(); self.addCleanup(p.stop)
        pathcache.forget()

    def aged(self):
        "Every kept answer's check is due, as it is CHECK after the last one."
        for k, h in list(pathcache._hits.items()): pathcache._hits[k] = (h[0], h[1], h[2] - pathcache.CHECK)

    def put(self, d, name=EXE):
        f = Path(d) / name; f.write_text('#!/bin/sh\ntrue\n'); f.chmod(0o755); return f

    def test_a_second_look_does_not_scan_again(self):
        self.put(self.b)
        first = pathcache.which('nwtool')
        self.assertEqual(Path(first).resolve(), (Path(self.b) / EXE).resolve())
        for _ in range(5): self.assertEqual(pathcache.which('nwtool'), first)
        self.assertEqual(self.n[0], 1)

    def test_a_kept_answer_reads_no_folder_however_long_after(self):
        """His live log, 2026-12-08: a task's open and the rail sat in re-listing every PATH folder, once a second, on the request."""
        self.put(self.b); first = pathcache.which('nwtool')
        def disk(*a, **k): raise AssertionError('a look read a folder')
        st = os.stat
        def stat(p, *a, **k):     # the found file itself may be stat'ed; no folder is
            if os.path.normcase(os.fspath(p)) != os.path.normcase(first): raise AssertionError(f'a look read {p}')
            return st(p, *a, **k)
        with mock.patch.object(pathcache, 'CHECK', 0), mock.patch('os.listdir', disk), mock.patch('os.scandir', disk), mock.patch('os.stat', stat):
            time.sleep(0.01)
            for _ in range(3): self.assertEqual(pathcache.which('nwtool'), first)

    def test_a_cli_installed_after_the_first_look_is_found_once_taskuary_forgets(self):
        self.assertIsNone(pathcache.which('nwtool'))
        self.put(self.b); pathcache.forget()
        self.assertEqual(Path(pathcache.which('nwtool')).resolve(), (Path(self.b) / EXE).resolve())

    def test_a_copy_earlier_on_path_wins_as_it_would_uncached(self):
        self.put(self.b); pathcache.which('nwtool')
        self.put(self.a); pathcache.forget()
        self.assertEqual(Path(pathcache.which('nwtool')).resolve(), (Path(self.a) / EXE).resolve())

    def test_a_removed_cli_is_gone(self):
        f = self.put(self.b); self.assertTrue(pathcache.which('nwtool'))
        f.unlink(); self.aged()
        self.assertIsNone(pathcache.which('nwtool'))

    def test_one_page_loads_looks_check_the_found_file_once_not_once_each(self):
        """The real-data replay, 2026-12-09: an agents read asked where the same six CLIs are 83 times and stat'ed the found file three
        times for each - every stat a turn given away to the app's other threads, 40% of a 7.8 s read."""
        self.put(self.b); first = pathcache.which('nwtool')
        n, ok = [0], pathcache._ok
        with mock.patch.object(pathcache, '_ok', lambda *a: (n.__setitem__(0, n[0] + 1), ok(*a))[1]):
            for _ in range(80): self.assertEqual(pathcache.which('nwtool'), first)
            self.assertEqual(n[0], 0, 'a look this close to the last read the disk')
            self.aged()
            for _ in range(80): self.assertEqual(pathcache.which('nwtool'), first)
        self.assertEqual(n[0], 1, 'the found file is looked at once when its check is due, for every look after it')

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
        f = self.put(self.b); first = pathcache.which('nwtool')
        gate = threading.Event(); self.addCleanup(gate.set)
        with mock.patch.object(pathcache, 'MAX_AGE', 0):
            slow = lambda *a, **k: (gate.wait(10), self.n.__setitem__(0, self.n[0] + 1))[1] or shutil.which(*a, **k)    # ...a look that ends once let
            with mock.patch.object(pathcache, '_scan', slow):
                self.assertEqual(pathcache.which('nwtool'), first); self.assertEqual(self.n[0], 1, 'answered before its look again ended')
                gate.set()
                for _ in range(100):
                    if self.n[0] == 2: break
                    time.sleep(0.05)
        self.assertEqual(self.n[0], 2, 'looked again once, behind the answer')
        f.unlink(); self.aged(); self.assertIsNone(pathcache.which('nwtool'), 'a found file gone is scanned before it answers')

    def test_whether_a_profile_starts_here_is_read_from_memory_not_the_disk_again(self):
        """The real-data replay, 2026-12-09: the agents read took 3-8 s and a task's open and the rail sat behind the same looks - every
        read stat'ed each connected CLI and read its .cmd shim again, per profile, per request."""
        from taskuary import agents
        f = self.put(self.b, 'nwtool.cmd' if os.name == 'nt' else 'nwtool')
        self.assertTrue(agents.runs_here({'cmd': 'nwtool'})); self.assertFalse(agents.runs_here({'cmd': 'nwmissing'}))
        def disk(*a, **k): raise AssertionError(f'a read looked at the disk: {a[:1]}')
        with mock.patch('os.stat', disk), mock.patch('os.access', disk), mock.patch('builtins.open', disk), mock.patch.object(agents, '_fresh_path', disk):
            for _ in range(3): self.assertTrue(agents.runs_here({'cmd': 'nwtool'})); self.assertFalse(agents.runs_here({'cmd': 'nwmissing'}))
        self.assertEqual(agents._resolve_cmd('nwtool')[-1].lower(), str(f).lower(), 'what starts it still asks the disk')
        f.unlink(); pathcache.forget()
        self.assertFalse(agents.runs_here({'cmd': 'nwtool'}), 'forgotten with the which answers')

    def test_a_kept_read_aged_is_given_at_once_and_made_again_behind_it(self):
        n, gate, made = [0], threading.Event(), threading.Event(); self.addCleanup(gate.set)
        def slow(x):                                    # ...made again only once let
            n[0] += 1; k = n[0]
            if k > 1: gate.wait(10); made.set()
            return [x, k]
        self.assertEqual(pathcache.kept(slow, 'a'), ['a', 1]); self.assertEqual(pathcache.kept(slow, 'a'), ['a', 1])
        with mock.patch.object(pathcache, 'MAX_AGE', 0):
            self.assertEqual(pathcache.kept(slow, 'a'), ['a', 1]); self.assertFalse(made.is_set(), 'answered before it was made again')
        gate.set()
        for _ in range(100):
            if pathcache.kept(slow, 'a') == ['a', 2]: break
            time.sleep(0.05)
        self.assertEqual((pathcache.kept(slow, 'a'), n[0]), (['a', 2], 2), 'made again once, behind the answer')
        with mock.patch.object(shutil, 'which', return_value=None): self.assertEqual(pathcache.kept(slow, 'a'), ['a', 3], 'a double is never answered from memory')

    def test_answers_aged_together_are_made_again_by_one_thread_not_one_each(self):
        """The real-data replay, 2026-12-09: every kept answer ages at once, and the task read that found them aged started a thread for each -
        58% of a 7.6 s read of the task, while its agent worked, sat in starting them one after another."""
        made, started, real = [], [], pathcache.threading.Thread
        gate = threading.Event(); gate.set(); self.addCleanup(gate.set)
        def make(x): gate.wait(10); made.append(x); return x     # ...a scan that ends once let
        for i in range(12): pathcache.kept(make, i)
        made.clear(); gate.clear()
        class Counted(real):
            def start(self): started.append(self.name); return super().start()
        with mock.patch.object(pathcache, 'MAX_AGE', 0), mock.patch.object(pathcache.threading, 'Thread', Counted):
            for i in range(12): self.assertEqual(pathcache.kept(make, i), i)
            self.assertEqual(made, [], 'each answered before any was made again')
            gate.set()
            for _ in range(100):
                if len(set(made)) >= 12: break
                time.sleep(0.05)
        self.assertEqual(sorted(set(made)), list(range(12)), 'every aged answer was made again behind the looks')
        self.assertLessEqual(len(started), 2, f'{len(started)} threads started for 12 aged answers')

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


if __name__ == '__main__':
    unittest.main()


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
    monkeypatch.setattr(pathcache, 'MAX_AGE', 600)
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


def test_the_start_reads_npms_list_so_the_connections_page_never_waits_on_it(monkeypatch):
    """The real-data walk, 2026-12-08: Connections drew, and its AI CLIs came 19 s later - the CLI card's connector line asked npm for its
    global list (`npm ls -g`, 14 s) inside the page's request, the first look of the run. The start makes that read with the page's other first
    reads: the page's own then waits on no npm."""
    from taskuary import acpadapter, cliinstall, server
    from taskuary.store import MemoryStore
    monkeypatch.setattr(server, 'store', MemoryStore())
    monkeypatch.setattr(server, '_pile_payload', lambda *a, **k: None)
    monkeypatch.setattr(cliinstall, 'npm', lambda: 'npm')
    n = [0]
    monkeypatch.setattr(acpadapter, '_read', lambda exe: (n.__setitem__(0, n[0] + 1), {'@zed-industries/claude-code-acp': '1.0.0'})[1])
    acpadapter.forget()
    server._warm_reads()
    assert n[0] == 1, 'the start did not read npm'
    acpadapter.state('claude')
    assert n[0] == 1, 'the page waited on npm after the start had read it'
    acpadapter.forget()


def test_the_start_opens_the_task_next_brings_so_the_pages_read_ahead_finds_it_made(monkeypatch):
    """A replay of real tasks, 2026-12-09: the page reads ahead the task Next will bring as it draws the rail, and that first open loaded the
    code, the senders' names and the banner count inside its request - 2.6-4.9 s, then 0.2-0.4 s for the same read. The start makes that open
    with the page's other first reads, the one read the page's makes (task_open), and a batch of FYIs by its first row as the page marks it."""
    from taskuary import acpadapter, firstrun, server, setup as setup_mod
    from taskuary.store import MemoryStore
    monkeypatch.setattr(server, 'store', MemoryStore())
    monkeypatch.setattr(server, '_walk_settled', lambda *a, **k: True)
    for m, f in ((setup_mod, 'page'), (firstrun, 'state'), (server, 'agents'), (acpadapter, 'installed')): monkeypatch.setattr(m, f, lambda *a, **k: None)
    # ...and the tasks under it, in the rail's order (server.WARM_OPENS, 2026-12-14): the page reads those ahead next, and he presses onto them
    for below, want in (('task:7', [7, 3, 4]), ('fyis:fyi:3,fyi:4', [3, 4]), (None, [])):
        pile = {'items': [{'key': 'task:7', 'tid': 7}, {'key': 'fyi:3', 'tid': 3}, {'key': 'fyi:4', 'tid': 4}], 'walk': {'below': below}}
        monkeypatch.setattr(server, '_pile_payload', lambda *a, **k: pile)
        opened = []
        monkeypatch.setattr(server, '_open_read', lambda tid: opened.append(tid) or {})
        server._warm_reads()
        assert opened == want, f'{below}: opened {opened}'
    monkeypatch.setattr(server, 'assistant_seen', lambda tid: None)
    assert server.task_open(7) == {}, "the page's open is not the read the start made"
