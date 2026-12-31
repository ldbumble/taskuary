"""Keep the test process inside disposable data, user-config, and I/O boundaries.

This module is imported before test collection, which matters because ``server.py`` loads its
config and opens SQLite at import time.  The guards below are deliberately test-side: production
code does not gain a pytest switch and a unit test can still replace a guarded boundary with its
own fake.  Real local services are reachable only after a test registers its ephemeral port.
"""
import hashlib, os, platform, shlex, shutil, socket, subprocess, sys, tempfile, threading, time, uuid
from contextlib import asynccontextmanager
from contextlib import ExitStack
from pathlib import Path
from unittest import mock
from urllib.parse import urlsplit

# ONE COPY OF THIS MODULE: pytest loads it as `conftest`, and `from tests.conftest import ...` ran it again under another name - a second
# suite root, the environment's homes and TMP pointed at it, and every later test's guard and token read against the first (CI, 2026-12-17)
if __name__ != 'conftest': raise ImportError("import the suite's helpers as `from conftest import ...`, never as tests.conftest")

# The console ``pytest`` entrypoint does not prepend cwd like ``python -m pytest``.
# An editable install may point at the owner's other checkout: always test THIS
# worktree, and fail rather than mix already-imported application modules.
_CHECKOUT_ROOT = Path(__file__).resolve().parents[1]
_loaded_package = sys.modules.get('taskuary')
if _loaded_package is not None:
    if Path(getattr(_loaded_package, '__file__', '')).resolve().parent != _CHECKOUT_ROOT / 'taskuary':
        raise RuntimeError('Taskuary was imported from another checkout before test isolation')
sys.path.insert(0, str(_CHECKOUT_ROOT))

# P0-ISOLATION: always allocate the suite's homes ourselves.  An arbitrary inherited
# TASKUARY_TEST_HOME is not evidence that a path is disposable; accepting one here reopened the
# same class of door that the original TASKUARY_HOME guard closed.  HOME/USERPROFILE matter too:
# terminal.pretrust writes ~/.claude.json and provider SDKs use per-user config outside Taskuary.
# The suite's root is spawn's own temp folder: removed at exit, and the roots of earlier runs that are gone - killed, or held by a file
# at their exit - swept on a thread (spawn.own_temp). Only spawn is imported this early: it reads nothing of a home.
from taskuary import spawn as _spawn, turnend
# ...and the Windows wall's module, whose Walled subclasses subprocess.Popen as it is imported: imported first inside a test (sandbox.stamp
# on a connector started ahead), it subclassed the suite's guard - a function - and every start ahead died "function() argument 'code'". On
# every system: the wall's tests run on all of them, its Windows calls stood in
from taskuary import sandbox_win as _sandbox_win  # noqa: F401
# ...never under the shared /tmp: the gates read /tmp as nobody's files (readgate._open, shellgate._target), and a suite home under it made
# the owner's ~/Documents read as the agent's scratch on Linux. An owner's home is never there; /var/tmp keeps the suite's like his. And
# never inside the TMPDIR an xdist controller hands its workers: a worker's root nested in it made Chrome's socket path too long to start
_TEST_ROOT = Path(_spawn.own_temp('taskuary_pytest_', '/var/tmp' if os.name != 'nt' and os.access('/var/tmp', os.W_OK) else None)).resolve()
_TASKUARY_HOME = _TEST_ROOT / 'taskuary'
_USER_HOME = _TEST_ROOT / 'user'
_TEMP_HOME = _TEST_ROOT / 'tmp'
for _path in (_TASKUARY_HOME, _USER_HOME, _TEMP_HOME):
    _path.mkdir(parents=True, exist_ok=True)
os.environ.update({
    'TASKUARY_HOME': str(_TASKUARY_HOME),
    'TASKUARY_TEST_HOME': str(_TASKUARY_HOME),
    'HOME': str(_USER_HOME),
    'USERPROFILE': str(_USER_HOME),
    'XDG_CONFIG_HOME': str(_USER_HOME / '.config'),
    'XDG_DATA_HOME': str(_USER_HOME / '.local' / 'share'),
    'APPDATA': str(_USER_HOME / 'AppData' / 'Roaming'),
    'LOCALAPPDATA': str(_USER_HOME / 'AppData' / 'Local'),
    'CODEX_HOME': str(_USER_HOME / '.codex'),
    'QWEN_HOME': str(_USER_HOME / '.qwen'),
    'KIMI_CODE_HOME': str(_USER_HOME / '.kimi-code'),
    'CLAUDE_CONFIG_DIR': str(_USER_HOME / '.claude'),
    'AGENT_BROWSER_HOME': str(_USER_HOME / '.agent-browser'),
    'TASKUARY_HOST': '127.0.0.1', 'TASKUARY_PORT': '0',
    'TASKUARY_TOKEN': 'pytest-owner-token',
    'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_SYSTEM': os.devnull,
    'GIT_CONFIG_NOSYSTEM': '1', 'GIT_TERMINAL_PROMPT': '0',
    'TMP': str(_TEMP_HOME), 'TEMP': str(_TEMP_HOME), 'TMPDIR': str(_TEMP_HOME),
})
tempfile.tempdir = str(_TEMP_HOME)
# ...a SAFETY NET only: a card call held for a press no test makes lets go after this, never hangs the run (presswait.hold). A test that
# raises a card from a session at work presses it from another thread, as he would; one that leans on this limit is wrong
from taskuary import presswait as _presswait
_presswait.HOLD_MAX = 30.0
os.environ.pop('TASKUARY_ALLOW_TEST_HOME', None)
os.environ.pop('TASKUARY_DEMO', None)
os.environ.pop('TASKUARY_API', None)

# Cache the read-only platform probe before the subprocess guard is installed.  On Windows,
# ``platform`` otherwise invokes ``ver`` lazily while numpy/botocore are imported by tests.
platform.uname()

# ...and this server answers to the name the test client calls it by. starlette's TestClient sends
# `Host: testserver` (hardcoded for websockets), and token_gate now refuses a Host it does not
# recognise - that is the DNS-rebinding rule, and declaring the name is exactly how a self-hoster
# satisfies it too. Written into the test home's own config, so nothing in taskuary/ knows pytest exists.
_cfg = _TASKUARY_HOME / 'config.toml'
if not _cfg.exists():
    _cfg.parent.mkdir(parents=True, exist_ok=True)
    _cfg.write_text('[server]\nallowed_hosts = "testserver"\n', encoding='utf-8')


import pytest


_ALLOWED_PORTS = set()
_SAFETY_EVENTS = []
_LIFESPAN_DONE = []


def _port_of(url) -> tuple[str, int | None]:
    raw = getattr(url, 'full_url', url)
    try:
        parsed = urlsplit(str(raw))
        return (parsed.hostname or '').lower(), parsed.port or (443 if parsed.scheme == 'https' else 80)
    except (TypeError, ValueError):
        return '', None


def _local_allowed(url) -> bool:
    host, port = _port_of(url)
    return host in {'127.0.0.1', 'localhost', '::1'} and port in _ALLOWED_PORTS


def _blocked(kind, target):
    _SAFETY_EVENTS.append((kind, str(target)))
    raise AssertionError(f'P0-ISOLATION blocked unmocked {kind}: {target}')


@pytest.fixture(scope='session', autouse=True)
def _the_chat_log_worker_is_a_real_thread():
    """Started before any test: many tests run threads in line, and the one that first needed this worker ran its endless loop inside itself -
    a hang that came and went with the order files ran in (2026-12-28)."""
    import threading
    from taskuary import chatlog
    if not (chatlog._SOON_T[0] and chatlog._SOON_T[0].is_alive()):
        chatlog._SOON_T[0] = threading.Thread(target=chatlog._soon_loop, daemon=True, name='chatlog-cards'); chatlog._SOON_T[0].start()


@pytest.fixture(autouse=True)
def _answered_calls_end_with_their_test():
    "Taskuary's answers by call id (chatlog.answer) are the test's: a stand-in's `c1` answered in one read as answered in the next."
    yield
    import sys as _sys
    if (cl := _sys.modules.get('taskuary.chatlog')) is not None: cl._ANSWERS.clear()


@pytest.fixture(autouse=True)
def _kept_runs_end_with_their_test():
    """A command a test's press kept running (serve.py) ends with that test, its watcher with it: never told into the next test's store."""
    yield
    import sys as _sys
    if (serve := _sys.modules.get('taskuary.serve')) is not None: serve.reset()


@pytest.fixture(autouse=True, scope='module')
def _the_home_config_ends_with_its_file(request):
    """The test home's config.toml is the whole run's: a file that saved into it (aidefaults.apply -> config.save) left its CLI connection
    there for every later file (CI, 2026-12-09: `[cli_connections.claude]` with no ACP command, written by test_ai_defaults, became the
    claude-acp road's launch in test_road_conformance, and its stand-in waited on stdin for good - "the agent never started")."""
    had = _cfg.read_bytes() if _cfg.exists() else None
    yield
    now = _cfg.read_bytes() if _cfg.exists() else None
    if now != had:
        print(f'LEAK: {request.node.nodeid} left the test home config.toml changed - put back')
        if had is None: _cfg.unlink(missing_ok=True)
        else: _cfg.write_bytes(had)


# ...the threads a session is opened on (ingest._spawn, server's new_task and Continue, general's line, follow-up, delivery and setup starts,
# blackboard's queued and owed starts), by the names they are started under
STARTS = ('spawn-', 'new-task-', 'continue-', 'line-', 'follow-up-', 'deliver-', 'told-', 'setup-start-', 'queued-start-', 'owed-')


@pytest.fixture(autouse=True)
def _sessions_and_browser_watchers_end_with_their_test():
    """A session a test put in terminal.SESSIONS, and a browser's window follower or clock it started (browserview.start, ended by close()),
    end with that test (CI, 2026-12-09): a dead session of task 1 left behind answered for the next test's task 1 (batch, tracker endings),
    and a follower left polling Chrome made a later read route look like it reached the network."""
    import sys as _sys
    term = _sys.modules.get('taskuary.terminal')
    had, threads = set(term.SESSIONS) if term else set(), set(threading.enumerate())
    yield
    # ...and a start the test set going on its own thread (ingest._spawn) is let finish first, or it files its session into the next test -
    # every road that opens a session on a thread of its own (CI, Windows, 2026-12-11: a session of an earlier test's task 1 was filed after
    # its teardown and stood in every later test's registry, a live session for test_no_ai_no_start's task 1)
    end = time.monotonic() + 5
    # ...and what one of them starts in turn: a sign-in's end (_continue) wakes its agent on a thread of its own (the full run, 2026-12-28)
    on = lambda: [t for t in threading.enumerate() if t not in threads and (t.name.startswith(STARTS) or '(_continue)' in t.name)]
    while (left := on()) and time.monotonic() < end: left[0].join(max(0, end - time.monotonic()))
    if (term := _sys.modules.get('taskuary.terminal')) is not None:
        for k in set(term.SESSIONS) - had: term.SESSIONS.pop(k, None)
    if (bv := _sys.modules.get('taskuary.browserview')) is not None:
        for d in (bv._WINDOWS, bv._CLOCKS):
            for sid in list(d):
                if (stop := d.pop(sid, None)) is not None: stop.set()


@pytest.fixture
def allow_test_port():
    """Register a harness-owned loopback port for real HTTP in one test."""
    made = []
    def allow(port):
        port = int(port)
        _ALLOWED_PORTS.add(port); made.append(port)
        return port
    yield allow
    for port in made: _ALLOWED_PORTS.discard(port)


@pytest.fixture
def isolated_process_env(tmp_path):
    """Build a distinct environment for a browser/CLI fixture subprocess before it imports."""
    made = 0
    ports = []
    def build(*, port=None):
        nonlocal made
        made += 1
        home = tmp_path / f'process-{made}-{uuid.uuid4().hex}'
        user = home / 'user'
        user.mkdir(parents=True)
        env = os.environ.copy()
        env.update({'TASKUARY_HOME': str(home / 'taskuary'), 'TASKUARY_TEST_HOME': str(home / 'taskuary'),
                    'HOME': str(user), 'USERPROFILE': str(user),
                    'XDG_CONFIG_HOME': str(user / '.config'), 'XDG_DATA_HOME': str(user / '.local' / 'share'),
                    'APPDATA': str(user / 'AppData' / 'Roaming'), 'LOCALAPPDATA': str(user / 'AppData' / 'Local'),
                    'CODEX_HOME': str(user / '.codex'), 'CLAUDE_CONFIG_DIR': str(user / '.claude'),
                    'AGENT_BROWSER_HOME': str(user / '.agent-browser')})
        env.pop('TASKUARY_ALLOW_TEST_HOME', None)
        if port is not None:
            _ALLOWED_PORTS.add(int(port))
            ports.append(int(port))
            env['TASKUARY_API'] = f'http://127.0.0.1:{int(port)}'
        return env
    yield build
    for port in ports: _ALLOWED_PORTS.discard(port)


@pytest.fixture(scope='session')
def test_safety_events():
    return _SAFETY_EVENTS


@pytest.fixture(autouse=True)
def no_log_sink_outlives_its_test():
    """A test that runs the app's start (cli.main -> logs.setup) adds a sink on ITS captured stderr, and a file sink with a writer thread:
    left, every later line went to a closed stream ("I/O operation on closed file" in the Windows and macOS shards). Taken off with its test."""
    from loguru import logger
    was = set(logger._core.handlers)
    yield
    for i in set(logger._core.handlers) - was:
        try: logger.remove(i)
        except ValueError: pass


@pytest.fixture(autouse=True)
def no_background_lifespan_overlap():
    """A desktop test must finish server cleanup before the next test uses real boundaries."""
    from taskuary import server
    assert server._open_drain_workers(server.store), \
        'P0-ISOLATION: a prior triage drain still owns the test store'
    yield
    assert server._close_drain_workers(timeout=15), \
        'P0-ISOLATION: a triage drain worker survived its test store'
    pending = [done for done in list(_LIFESPAN_DONE) if not done.is_set()]
    for done in pending:
        assert done.wait(15), 'P0-ISOLATION: a test server lifespan survived its test'


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_teardown(item):
    """Every short-lived thread that reads the store behind a request is waited for here, before any fixture of the test tears down: a
    test that closes its store while such a thread still reads it crashes the interpreter (SQLite under a closing connection segfaulted the
    Ubuntu jobs on 2026-09-17), and one that outlives its test reads the NEXT test's store. A hookwrapper runs ahead of the finalizers, which
    an autouse fixture cannot (it is set up first, so it is torn down last).
    The assistant's calendar prefetch (assistant._refresh_agenda) outlived its test the same way and took the Windows 3.12 job down with an
    access violation in the test after it (the run for d37aaa37)."""
    _join_store_readers()
    # ...and the chat's writer (chatlog's worker files a card's or a turn's row a beat after it is told): a row of this test still landing
    # moved the next test's feed tag or showed in its chat (test_api's 304, test_answered_yourself, CI 2026-12-03). Waited for, not dropped
    cl = sys.modules.get('taskuary.chatlog')
    if cl is not None: cl.settled(10)
    yield
    # ...and again once the fixtures are down: a finalizer (a TestClient's exit, a refresh) can start one more, and
    # left running it reads the next test's store - or this one's, closed under it.
    _join_store_readers()


def _join_store_readers(budget=10):
    """Join the threads that read the store behind a request. One listed but not yet started cannot be joined (Windows
    3.12, the 0.3.9.48 run) - it is about to run, so it is waited for, not let be. A second pass catches one a joined
    thread started; an empty pass costs one enumerate."""
    end = time.monotonic() + budget
    for _ in range(3):
        ts = [t for t in threading.enumerate() if t is not threading.current_thread()
              and t.name in ('taskuary-agenda', 'refresh-after', 'taskuary-new-walk', 'account-signature', 'resume-asking')
              # ...and a card pressed for him (yolo.soon): one of an earlier file's went on in the frozen start's test (CI, Windows, 2026-12-25)
              or t is not threading.current_thread() and t.name.startswith('yolo-')]
        if not ts: return
        for t in ts:
            while time.monotonic() < end:
                try: t.join(max(0.0, end - time.monotonic())); break
                except RuntimeError: time.sleep(0.005)     # the sleep is the point: a thread listed before it started cannot be joined yet - one beat, then the join waits


# The owner token is minted on first run now (guard.ensure_tokens), so every request the suite makes
# has to carry it, exactly as the browser's does. Defaulting it HERE, once, means the 73 TestClients
# in these files go THROUGH the new gate instead of around it; a test about the gate itself passes
# its own headers, which win.
def _client_defaults():
    from starlette.testclient import TestClient
    init = TestClient.__init__
    def patched(self, app, *a, **kw):
        from taskuary import server            # the RUNNING app's token, not config.load()'s: a test that
        tok = server.cfg['server'].get('token') or ''   # mocks config.home() would be handed a fresh stranger
        kw['headers'] = {'X-Taskuary-Token': tok, **(kw.get('headers') or {})}
        return init(self, app, *a, **kw)
    TestClient.__init__ = patched
_client_defaults()


@pytest.fixture(scope='session', autouse=True)
def isolated_runtime_boundaries():
    """Deny real integration side effects unless a test supplies a fake or registered port."""
    import httpx, imaplib, requests, smtplib, urllib.request
    from taskuary import asks, blackboard, browserview, general, hooks, keptlists, reasonnet, server, spawn, terminal, waitroom, wabridge

    # Auto-dispatch ships on.  In a suite, both coding and general execution stop at the process
    # boundaries below; switching this off also prevents routine ingest tests from trying at all.
    server.store.set_setting('coding_auto_enabled', '0', 'test')

    real_request = requests.sessions.Session.request
    real_async_request = httpx.AsyncClient.request
    real_urlopen = urllib.request.urlopen
    real_term_init = terminal.Term.__init__
    real_start_session = general.start_session
    real_drain_later = blackboard.drain_later
    real_hook_install = hooks.install
    real_browser_listening = browserview._listening
    real_socket = socket.socket
    real_popen = subprocess.Popen
    real_run = subprocess.run
    real_lifespan = server.app.router.lifespan_context

    def guarded_request(self, method, url, *args, **kwargs):
        if _local_allowed(url): return real_request(self, method, url, *args, **kwargs)
        return _blocked('HTTP request', url)

    async def guarded_async_request(self, method, url, *args, **kwargs):
        if _local_allowed(url): return await real_async_request(self, method, url, *args, **kwargs)
        return _blocked('async HTTP request', url)

    def guarded_urlopen(url, *args, **kwargs):
        if _local_allowed(url): return real_urlopen(url, *args, **kwargs)
        return _blocked('URL open', getattr(url, 'full_url', url))

    def guarded_term_init(self, argv, *args, **kwargs):
        command = str((argv or [''])[0])
        if not (reviewed_python(argv) or stand_in_codex(argv, os.environ.get('CODEX_HOME'), args[0] if args else kwargs.get('cwd'))):
            return _blocked('PTY worker', command)
        return real_term_init(self, argv, *args, **kwargs)

    def guarded_start_session(store, tid, connector_id=None, model=None, actor='owner', pick=None):
        # the router's UNATTENDED assistant start (ingest._start_general, PW-069) is a process boundary
        # like a PTY: a test that wants it supplies a fake general.start_session. An owner-opened
        # session is ordinary test fixture and passes through.
        if actor == 'router': return _blocked('unattended assistant session', f'task {tid}')
        return real_start_session(store, tid, connector_id, model, actor, pick)

    def guarded_drain_later(store, delay=2.0):
        # A failed-start retry is a real background Timer and can otherwise fire against a later
        # fixture (or after pytest restores every other safety boundary). Tests of the timer
        # contract explicitly replace Timer; preserve those controlled calls and stop all others.
        if isinstance(blackboard.threading.Timer, mock.Mock):
            return real_drain_later(store, delay)
        _SAFETY_EVENTS.append(('dispatch retry timer', str(delay)))
        return None

    def guarded_hooks(cwd, *args, **kwargs):
        path = Path(cwd).resolve()
        try: path.relative_to(_TEST_ROOT)
        except ValueError:
            _SAFETY_EVENTS.append(('checkout hook write', str(path)))
            return False
        return real_hook_install(cwd, *args, **kwargs)

    # The user-scope installer writes ~/.claude/settings.json and ~/.codex/hooks.json - the owner's
    # own files. A test reaches them only through an explicit `home` under the test root.
    real_hook_install_user = getattr(hooks, 'install_user', None)

    def guarded_hooks_user(cli, *args, home=None, **kwargs):
        try: Path(home or '').resolve().relative_to(_TEST_ROOT)
        except ValueError:
            _SAFETY_EVENTS.append(('user hook write', f'{cli} home={home}'))
            return False
        return real_hook_install_user(cli, *args, home=home, **kwargs)

    def guarded_browser_listening(port, *args, **kwargs):
        """Treat unregistered browser ports as closed without probing a live owner service."""
        if int(port) not in _ALLOWED_PORTS:
            _SAFETY_EVENTS.append(('browser port probe', str(port)))
            return False
        return real_browser_listening(port, *args, **kwargs)

    class GuardedSocket(real_socket):
        """Register sockets this suite binds and refuse every other outbound connection."""
        def bind(self, address):
            result = super().bind(address)
            try:
                host, _requested = address[:2]
                bound_host, bound_port = self.getsockname()[:2]
                if str(host).lower() in ('127.0.0.1', 'localhost', '::1'):
                    _ALLOWED_PORTS.add(int(bound_port))
                    self._taskuary_test_bound_port = int(bound_port)
            except (TypeError, ValueError, OSError):
                pass
            return result

        def close(self):
            port = getattr(self, '_taskuary_test_bound_port', None)
            try: return super().close()
            finally:
                if port is not None: _ALLOWED_PORTS.discard(port)

        def connect(self, address):
            try: host, port = address[:2]
            except (TypeError, ValueError): return _blocked('socket connection', address)
            if str(host).lower() in ('127.0.0.1', 'localhost', '::1') and int(port) in _ALLOWED_PORTS:
                return super().connect(address)
            return _blocked('socket connection', address)

        def connect_ex(self, address):
            try: host, port = address[:2]
            except (TypeError, ValueError): return _blocked('socket connection', address)
            if str(host).lower() in ('127.0.0.1', 'localhost', '::1') and int(port) in _ALLOWED_PORTS:
                return super().connect_ex(address)
            return _blocked('socket connection', address)

    def reviewed_python(argv) -> bool:
        command = argv if isinstance(argv, (list, tuple)) else [argv]
        first = str(command[0] if command else '')
        try:
            if Path(first).resolve() != Path(sys.executable).resolve(): return False
        except OSError:
            return False
        args = [str(x) for x in command[1:]]
        # ...and a script a TEST wrote, run the one way reports.run_python_script runs one: isolated (-I), a single file, and that
        # file inside this run's own temp root - never a path on the machine (tests/test_script_step.py)
        if args[:1] == ['-I'] and len(args) == 2:
            try: Path(args[1]).resolve().relative_to(_TEST_ROOT); return True
            except (ValueError, OSError): return False
        if args[:1] == ['-c']:
            script = args[1] if len(args) > 1 else ''
            # Exact hashes of the synthetic stdin/PTY programs reviewed at checkpoint 2689679,
            # plus this Phase 0 smoke child.  A general ``python -c`` allowance is equivalent to
            # allowing arbitrary filesystem/network code and would make the worker guard fiction.
            allowed = {
                '372e14b70726ee20d3c35632ce4d20dd7de61f4acd8d7c8d60b7cd48e16fcf2a',
                'd9654ab028598c611dfb7f28692ca2aab94ad74522fd6fb220fb4c41ced56546',
                '0ea7d05f79a04d1b5567ed97b41aa681d97e19672717d56eb6f164992529677a',
                '4566b71160625e3f1df4a23fbb56147d8383127d9ca1904a0cab0ff4b076b8a3',
                'dab9c500adeb071e350431a9fbe44ff835263526a0138d2619b1d1f429a20ec1',
                '68dee9b69f752d374dac47936e99ce9c49d015456eed69645fb02ccefc051da9',
                'c320a2d135b24cd16078748fda3766c4f7cfea989cf972b7b8445691c1c3147d',
                '1d49bd863c94851f635e7c883ee83616632e2e25b027f88bd49ed0b287b69998',
                '16b1b0846cf835e4223510add076f34da0dfae9ef63f1bb6a433ce066ef33810',
                '2e19ecdd6381aa3b76d4f9ba687f84337a6709fd0020dfe484c9db9639d56611',
                'b0b14989db94e37ddeb8e5e2fd65c3d5170201e51bb7d348ae524568706ddb96',
                '8730ce9e504bf70f9fd343b40b17d61eb53c54b9e4e0a07a7b071dc85243d4e4',
                '170bd186aeff081511987dc9a6d61928a9248cc696ed3acd1f2bdbbe81392606',
            }
            trailing = args[2:]
            return (hashlib.sha256(script.encode()).hexdigest() in allowed
                    and all(x in {'exec', '--json', '--skip-git-repo-check'} for x in trailing))
        allowed_files = {Path(__file__).resolve().parent / name
                         for name in ('fake_mcp_server.py', 'fake_tui.py', 'fake_acp_server.py', 'fake_spawn_parent.py')}
        # ...and the fake stream-json CLI takes the flags a real one is launched with (tests/test_clipool.py)
        if args and Path(args[0]).resolve() == Path(__file__).resolve().parent / 'fake_stream_cli.py': return True
        # ...and the replay of a recorded backend stream, by fixture name only (tests/test_agent_steps_backends.py)
        if args and Path(args[0]).resolve() == Path(__file__).resolve().parent / 'fake_recorded_cli.py': return True
        # ...and so does the timed stand-in for claude the Assistant walk-through runs on (tests/assistant_walk.py)
        if args and Path(args[0]).resolve() == Path(__file__).resolve().parent / 'fake_claude.py': return True
        # ...and the one stand-in every agent road's wire is driven with, its own server read off what the road handed it (tests/test_road_conformance.py)
        if args and Path(args[0]).resolve() == Path(__file__).resolve().parent / 'fake_road_cli.py': return True
        # ...and the stand-in for the owner's own reason-network CLI, never the real internet-facing one (tests/test_reason_network.py)
        if args and Path(args[0]).resolve() == Path(__file__).resolve().parent / 'fake_reason_network.py': return True
        # ...and the stand-in for an AI CLI's sign-in, a link and a code over a pty (tests/test_cli_setup.py SigninFlowTests)
        if args and Path(args[0]).resolve() == Path(__file__).resolve().parent / 'fake_login_cli.py': return True
        return len(args) == 1 and Path(args[0]).resolve() in allowed_files

    def git_allowed(argv, kwargs) -> bool:
        command = [str(x) for x in (argv if isinstance(argv, (list, tuple)) else [argv])]
        if Path(command[0]).name.lower() not in ('git', 'git.exe'): return False
        # ...git's own grammar: `-c key=value` sets config (spawn.git names the checkout safe), `-C <folder>` is where it runs
        at = next((command[i + 1] for i in range(1, len(command) - 1) if command[i] == '-C'), None)
        command = [command[0], *(x for i, x in enumerate(command[1:], 1) if not (x == '-c' or i > 1 and command[i - 1] == '-c'))]
        lower = [x.lower() for x in command[1:]]
        read_verbs = {'status', 'diff', 'rev-parse', 'rev-list', 'log', 'show', 'ls-files',
                      'merge-base', 'symbolic-ref', 'for-each-ref'}
        verb = next((x for x in lower if not x.startswith('-') and not Path(x).exists()), '')
        if verb in read_verbs: return True
        if verb == 'clone':
            i = lower.index('clone') + 1
            paths = [Path(x).resolve() for x in command[i + 1:] if not x.startswith('-')]
            if len(paths) < 2: return False
            try:
                for path in paths: path.relative_to(_TEST_ROOT)
            except ValueError: return False
            return True
        cwd = Path(kwargs.get('cwd') or os.getcwd()).resolve()
        if at is not None:
            try: cwd = Path(at).resolve()
            except OSError: return False
        try: cwd.relative_to(_TEST_ROOT)
        except ValueError: return False
        if verb in {'push', 'fetch', 'pull'}:
            # A URL/scp-like command-line remote bypasses an otherwise local checkout config.
            operands = [x for x in command[1:] if not x.startswith('-')]
            if any('://' in x or ('@' in x and ':' in x) for x in operands): return False
            cfg = cwd / '.git' / 'config'
            try: text = cfg.read_text(encoding='utf-8', errors='replace').lower()
            except OSError: return False
            if '://' in text or 'git@' in text: return False
            normalized = text.replace('\\', '/')
            while '//' in normalized: normalized = normalized.replace('//', '/')
            if _TEST_ROOT.as_posix().lower() not in normalized:
                return False
        return True

    def shell_git(argv):
        "A held step's replay (shellgate.run_): `bash -c 'git ...'` - or Windows' `powershell -Command` after its UTF-8 preamble - with nothing but one git line."
        from taskuary.shellgate import PS_UTF8
        command = [str(x) for x in (argv if isinstance(argv, (list, tuple)) else [argv])]
        ps = Path(command[0]).name.lower() in ('powershell.exe', 'pwsh.exe') and command[1:4] == ['-NoProfile', '-NonInteractive', '-Command'] and len(command) == 5
        if ps: command = ['bash', '-c', command[4][len(PS_UTF8):] if command[4].startswith(PS_UTF8) else '$']
        if len(command) != 3 or Path(command[0]).name.lower() not in ('bash', 'bash.exe') or command[1] != '-c': return None
        if any(c in command[2] for c in ';&|`$<>()\n'): return None
        try: inner = shlex.split(command[2])
        except ValueError: return None
        return inner if inner[:1] == ['git'] else None

    def spawn_own(argv) -> bool:
        "spawn's own POSIX helpers: the watchdog that ends tied children when we die, a process's start time (spawn._stamp), the tree under one (spawn.end)."
        from taskuary import spawn
        command = [str(x) for x in (argv if isinstance(argv, (list, tuple)) else [argv])]
        ps = command[:4] == ['ps', '-o', 'pid=,stat=,lstart=', '-p'] and len(command) == 5 and all(x.isdigit() for x in command[4].split(','))
        # ...and who holds a connection where there is no /proc (spawn.holders on macOS): refused here, no server a press started was ever verified
        lsof = Path(command[0]).name == 'lsof' and len(command) == 6 and command[1:3] + command[4:] == ['-nP', '-a', '-sTCP:ESTABLISHED', '-Fpn'] and command[3].startswith('-iTCP:')
        return command == ['/bin/sh', '-c', spawn.WATCH_SH] or ps or lsof or command == ['ps', '-A', '-o', 'pid=,ppid=']   # ...and spawn.end's tree read

    def ffmpeg_own(argv) -> bool:
        "The ffmpeg imageio-ffmpeg ships (linkedin.as_mp4: a post's video made the MP4 its network takes), on files of this run's own temp root only."
        command = [str(x) for x in (argv if isinstance(argv, (list, tuple)) else [argv])]
        try: import imageio_ffmpeg; own = Path(imageio_ffmpeg.__file__).resolve().parent
        except ImportError: return False
        if not command or not Path(command[0]).resolve().is_relative_to(own): return False
        files = [Path(x) for x in command[1:] if Path(x).is_absolute()]
        return command[1:] == ['-version'] or (bool(files) and all(f.resolve().is_relative_to(_TEST_ROOT) for f in files))

    def codex_own(argv, kwargs) -> bool:
        """`codex exec` on a home of this run's own temp root whose provider - its own, or OpenAI's pointed here - is a stand-in on this machine
        (test_harness: Codex waits at a held call) - never the owner's home, never OpenAI."""
        command = [str(x) for x in (argv if isinstance(argv, (list, tuple)) else [argv])]
        home, cwd = (kwargs.get('env') or {}).get('CODEX_HOME'), kwargs.get('cwd')
        return len(command) > 1 and command[1] == 'exec' and stand_in_codex(command, home, cwd)

    def stand_in_codex(command, home, cwd) -> bool:
        "Codex on a home and folder of this run's own temp root, its provider a stand-in on this machine - its pane too (test_terminal)."
        if not (command and Path(str(command[0])).stem.lower() == 'codex' and home and cwd): return False
        if not (Path(home).resolve().is_relative_to(_TEST_ROOT) and Path(cwd).resolve().is_relative_to(_TEST_ROOT)): return False
        try: cfg = (Path(home) / 'config.toml').read_text(encoding='utf-8')
        except OSError: return False
        return ('base_url = "http://127.0.0.1:' in cfg and 'requires_openai_auth = false' in cfg
                or cfg.startswith('model = ') and 'openai_base_url = "http://127.0.0.1:' in cfg and 'forced_login_method = "api"' in cfg
                and 'model_provider' not in cfg)

    def wrapped(argv, kwargs) -> bool:
        "The wrapper a pressed command runs under (serve.WRAP): its log and exit file in this run's temp root, the command one allowed here."
        command = [str(x) for x in (argv if isinstance(argv, (list, tuple)) else [argv])]
        try:
            if len(command) < 7 or Path(command[0]).resolve() != Path(sys.executable).resolve(): return False
        except OSError: return False
        if command[1:4] != ['-I', '-c', __import__('taskuary.serve').serve.WRAP]: return False
        try: [Path(x).resolve().relative_to(_TEST_ROOT) for x in command[4:6]]
        except (ValueError, OSError): return False
        return allowed_process(command[6:], kwargs)

    def launcher_own(argv) -> bool:
        "PowerShell typing `git`, a launcher the test wrote in this run's temp root, with nothing but quoted arguments (gate.exe_of)."
        c = [str(x) for x in argv] if isinstance(argv, (list, tuple)) else []
        import re
        m = re.fullmatch(r"\$env:PATH = '([^';]+);([^';]+);' \+ \$env:PATH; git((?: '[^']*')*)", c[3]) if len(c) == 4 and c[:3] == ['powershell', '-NoProfile', '-Command'] else None
        return bool(m) and all(Path(p).resolve().is_relative_to(_TEST_ROOT) and (Path(p) / 'git.exe').is_file() for p in m.groups()[:2])

    def allowed_process(argv, kwargs) -> bool:
        return (launcher_own(argv) or wrapped(argv, kwargs) or reviewed_python(argv) or git_allowed(argv, kwargs) or bool((g := shell_git(argv)) and git_allowed(g, kwargs))
                or spawn_own(argv) or ffmpeg_own(argv) or codex_own(argv, kwargs))

    def guarded_popen(argv, *args, **kwargs):
        if allowed_process(argv, kwargs): return real_popen(argv, *args, **kwargs)
        return _blocked('subprocess', argv)

    def guarded_run(argv, *args, **kwargs):
        if allowed_process(argv, kwargs): return real_run(argv, *args, **kwargs)
        return _blocked('subprocess', argv)

    def stopped(name):
        def no_op(*_args, **_kwargs):
            _SAFETY_EVENTS.append(('lifespan boundary', name))
            return False
        return no_op

    @asynccontextmanager
    async def safe_lifespan(app):
        # Preserve the production lifespan itself, including cleanup, but replace only the seven
        # background integration starters while entering it.  Their direct unit tests still call
        # the real functions outside this narrow context.
        #
        # EVERY forever-loop the lifespan starts belongs here. doorway_forever was added without one
        # (2026-09-15) and, unlike the others, ticks once a SECOND against the module-global store -
        # so it read a store a later test had already closed and segfaulted the whole run partway
        # through, on CI, intermittently, with no failing assertion to point at.
        import threading
        done = threading.Event()
        _LIFESPAN_DONE.append(done)
        context = real_lifespan(app)
        try:
            # Patch only __aenter__: all six calls happen before the production lifespan yields.
            # Restore the real functions before the server begins handling test requests so an
            # unjoined desktop thread cannot temporarily change a later direct contract test.
            with mock.patch.object(wabridge, 'start_configured', stopped('WhatsApp bridge')), \
                 mock.patch.object(server, 'catch_up_on_startup', stopped('startup catch-up')), \
                 mock.patch.object(server, 'poll_forever', stopped('poll scheduler')), \
                 mock.patch.object(server, 'reports_forever', stopped('report scheduler')), \
                 mock.patch.object(server, 'quick_forever', stopped('chat poll scheduler')), \
                 mock.patch.object(server, 'doorway_forever', stopped('assistant doorway')), \
                 mock.patch.object(server, '_warm_reads', stopped("the page's first reads made ahead")),                  mock.patch.object(server, 'slim_records', stopped('agent records slimmed')),                  mock.patch.object(server, 'prime_adapters', stopped("the agents' adapters primed")), \
                 mock.patch.object(server, 'share_start', stopped('share port')), \
                 mock.patch.object(keptlists, 'start', stopped('kept lists clock')), \
                 mock.patch.object(server.skills, 'seed', stopped('starter skills filed')), \
                 mock.patch.object(server, 'resume_asking', stopped('asking agents resumed')),                  mock.patch.object(server, 'close_orphan_browsers', stopped('orphan browsers closed')), \
                 mock.patch.object(blackboard, 'schedule_due', stopped('dispatch retry scheduler')), \
                 mock.patch.object(waitroom, 'watch', stopped('waitroom watcher')), \
                 mock.patch.object(asks, 'watch', stopped('asks watcher')), \
                 mock.patch.object(reasonnet, 'watch', stopped('Reason Network watcher')):
                entered = await context.__aenter__()
            try:
                yield entered
            except BaseException as error:
                suppress = await context.__aexit__(type(error), error, error.__traceback__)
                if not suppress: raise
            else:
                await context.__aexit__(None, None, None)
        finally:
            done.set()

    with ExitStack() as patches:
        patches.enter_context(mock.patch.object(requests.sessions.Session, 'request', guarded_request))
        patches.enter_context(mock.patch.object(httpx.AsyncClient, 'request', guarded_async_request))
        patches.enter_context(mock.patch.object(urllib.request, 'urlopen', guarded_urlopen))
        patches.enter_context(mock.patch.object(socket, 'socket', GuardedSocket))
        patches.enter_context(mock.patch.object(subprocess, 'Popen', guarded_popen))
        patches.enter_context(mock.patch.object(subprocess, 'run', guarded_run))
        patches.enter_context(mock.patch.object(imaplib, 'IMAP4_SSL', side_effect=lambda *a, **k: _blocked('IMAP connection', a[0] if a else '')))
        patches.enter_context(mock.patch.object(smtplib, 'SMTP', side_effect=lambda *a, **k: _blocked('SMTP connection', a[0] if a else '')))
        patches.enter_context(mock.patch.object(smtplib, 'SMTP_SSL', side_effect=lambda *a, **k: _blocked('SMTP connection', a[0] if a else '')))
        patches.enter_context(mock.patch.object(spawn, 'popen', guarded_popen))
        patches.enter_context(mock.patch.object(terminal.Term, '__init__', guarded_term_init))
        patches.enter_context(mock.patch.object(general, 'start_session', guarded_start_session))
        patches.enter_context(mock.patch.object(blackboard, 'drain_later', guarded_drain_later))
        patches.enter_context(mock.patch.object(hooks, 'install', guarded_hooks))
        if real_hook_install_user: patches.enter_context(mock.patch.object(hooks, 'install_user', guarded_hooks_user))
        patches.enter_context(mock.patch.object(browserview, '_listening', guarded_browser_listening))
        patches.enter_context(mock.patch.object(server.app.router, 'lifespan_context', safe_lifespan))
        yield

    # By this point every test server and PTY should have shut down.  Clean only the exact suite
    # directory allocated above; Windows can retain a short-lived SQLite/ConPTY handle, so cleanup
    # is best effort and never widens to a parent supplied by the environment.
    _spawn.drop_temp(_TEST_ROOT)


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    # Under pytest-xdist each worker imports this module and allocates its OWN _TEST_ROOT, while the controller hands it a basetemp
    # under the controller's root: every tmp_path then sat outside the root the guards above allow, and git init / python -I on it
    # were refused. A worker's tmp_path lives under its own root - the guards keep their strictness, the harness keeps to them.
    if os.environ.get('PYTEST_XDIST_WORKER'):
        config.option.basetemp = str(_TEST_ROOT / 'pytest')
    config.addinivalue_line('markers', 'wall: the test starts its agent by the real wall (agents_start_unwalled)')
    config.addinivalue_line('markers', 'acp: the test drives the ACP road itself, so it keeps clis.ADAPTERS (no_real_acp_adapters)')
    config.addinivalue_line('markers', 'cards_go: the test is of a card pressed for him by default (cards_wait_for_a_press)')
    config.addinivalue_line('markers', 'mail_auth: the test reads the mail verdicts it stored as they are (mail_arrives_verified)')
    config.addinivalue_line('markers', 'real_chrome: the test drives browserview.real_chrome itself, its spawn stood in for (no_real_chrome)')
    config.addinivalue_line('markers', 'site_post: the test stands the composer page in itself (composer_page)')
    config.addinivalue_line('markers', 'no_browser: a post pressed for the browser takes the road of a computer with no browser (composer_page)')
    config.addinivalue_line('markers', 'no_send: the composer a post pressed for the browser opens has no control that sends it (composer_page)')
    config.addinivalue_line('markers', f'timeout(seconds): raise the hard limit (default {TIMEOUT}s) - past it the test is named, every thread dumped, the run ended')


# EVERY TEST HAS A HARD LIMIT (the owner, 2026-12-01: "i hate the hung tests"): a hung test held its shard to the job's 35 minutes and
# named nothing. Past the limit - its setup and teardown included, where a hang often sits - the test is named, every thread's stack is
# dumped, and the run ends in seconds. The slowest test in CI takes ~50s on Windows; a file that needs longer marks itself timeout(s).
TIMEOUT = 60


@pytest.hookimpl(hookwrapper=True, trylast=True)
def pytest_runtest_protocol(item, nextitem):
    import faulthandler
    m = item.get_closest_marker('timeout'); s = float(m.args[0]) if m else TIMEOUT
    # ...and its backstop below Python: a thread holding the GIL while it waits on SQLite's mutex, and one inside SQLite waiting for the GIL,
    # stop every Python thread - the Timer below too (CI, 2026-12-02: a trust test hung so, its job cancelled at 35 min). The C watchdog still
    # runs: at the faulthandler time (120 s in CI) or 30 s past the limit, every thread is dumped and the run ended. Innermost (trylast), it
    # takes the one watchdog slot over from pytest's own faulthandler for this test, at the same time, now ending the run
    try: ini = float(item.config.getini('faulthandler_timeout') or 0)
    except (ValueError, TypeError): ini = 0.0
    try:                                                  # ...the stderr pytest's own faulthandler writes to: fd 2 itself is its capture
        from _pytest.faulthandler import fault_handler_stderr_fd_key
        out = item.config.stash.get(fault_handler_stderr_fd_key, None)
    except ImportError: out = None
    faulthandler.dump_traceback_later(max(ini, s + 30), exit=True, file=out if out is not None else sys.__stderr__)
    def hung():
        capman = item.config.pluginmanager.getplugin('capturemanager')
        if capman: capman.suspend_global_capture(in_=True)   # ...else what it says goes to a capture os._exit never prints
        sys.stderr.write(f'\n\nTIMEOUT: {item.nodeid} ran past {s:.0f}s - every thread follows\n'); sys.stderr.flush()
        faulthandler.dump_traceback(all_threads=True); os._exit(3)
    t = threading.Timer(s, hung); t.daemon = True; t.start()
    try: yield
    finally: t.cancel(); faulthandler.cancel_dump_traceback_later()



@pytest.fixture(autouse=True)
def no_stop_left_over():
    """turnend.STOPPED_AT keeps a turn's stop by task number (a stop is heard once a turn, 2026-11-22): each test's tasks number from 1 again,
    so one test's stop read as the next one's already heard."""
    from taskuary import turnend
    turnend.STOPPED_AT.clear(); yield


@pytest.fixture(autouse=True)
def not_closing():
    """Quit and an update's exit make the app final - nothing new starts (spawn.CLOSING): one test's quit is never the next test's app.
    ...nor one test's app closing (terminal.CLOSING, set by shutdown_sessions and cleared only by the next start): left set, a two-agent
    task's exchange stopped after its first answer, two tests later in the same Windows part (nightly, 2026-12-19 to 2026-12-23)."""
    from taskuary import spawn, terminal
    spawn.CLOSING.clear(); terminal.CLOSING.clear(); yield; spawn.CLOSING.clear(); terminal.CLOSING.clear()


@pytest.fixture(autouse=True)
def no_verdict_left_over():
    "The browser gate keeps a verdict per page and control for a while (browsergate.SEEN): one test's page is the next one's too."
    from taskuary import browsergate
    browsergate.SEEN.clear(); yield


@pytest.fixture(autouse=True)
def no_found_tools_left_over():
    "What find_tools named is listed by task number from then on (agenttools.FOUND): one test's task 1 is the next one's too."
    from taskuary import agenttools
    agenttools.FOUND.clear(); yield


@pytest.fixture(scope='session', autouse=True)
def unwalled_world():
    """Every agent start is walled (spawn.agent -> sandbox.popen), never without it - and the test world has no wall: a CI runner has no agents'
    user, Linux no wall at all. Its stand-in agents start as spawn did before the wall, and never open a real ACL (sandbox.on off). For the
    whole session, so a module's own fixture that walks a CLI before its first test (assistant_walk, road conformance) starts unwalled too.
    -> the real (on, agent), for the wall's own tests."""
    from taskuary import sandbox, spawn
    mp, real = pytest.MonkeyPatch(), (sandbox.on, spawn.agent, spawn.agent_ready)
    mp.setattr(sandbox, 'on', lambda: False)
    mp.setattr(spawn, 'agent', lambda argv, task=None, bare=False, **kw: (spawn.bare if bare else spawn.popen)(argv, **kw))
    mp.setattr(spawn, 'agent_ready', lambda: None)
    yield real
    mp.undo()


@pytest.fixture(autouse=True)
def agents_start_unwalled(request, monkeypatch, unwalled_world):
    "The wall's own tests - test_sandbox*, and marker `wall` - take the real road."
    if request.module.__name__.rsplit('.', 1)[-1].startswith('test_sandbox') or request.node.get_closest_marker('wall'):
        from taskuary import sandbox, spawn
        monkeypatch.setattr(sandbox, 'on', unwalled_world[0]); monkeypatch.setattr(spawn, 'agent', unwalled_world[1])
        monkeypatch.setattr(spawn, 'agent_ready', unwalled_world[2])


@pytest.fixture(autouse=True)
def cards_wait_for_a_press(request, monkeypatch):
    """Every task's cards are pressed for him by default (yolo.on; the owner, 2026-12-28), and most of the suite - tests/contract with it - is about a
    card that waits: how it is drawn, pressed, edited, set aside. So a test's card waits unless its task is a routine's run or has his old switch on;
    the tests OF the default (marker `cards_go`) take the real one."""
    if request.node.get_closest_marker('cards_go'): return
    from taskuary import yolo
    real = yolo.on
    monkeypatch.setattr(yolo, 'on', lambda s, tid: ((t := s.get_task(tid) or {}).get('Source') == 'workflow' or bool(t.get('Yolo'))) and real(s, tid))


@pytest.fixture(autouse=True)
def no_adapter_priming(monkeypatch):
    "A server a test starts never launches the real ACP adapters to warm them (agents.prime_adapters)."
    from taskuary import agents
    monkeypatch.setattr(agents, 'prime_adapters', lambda *a, **k: [])


@pytest.fixture(autouse=True)
def mail_arrives_verified(request, monkeypatch):
    """A From on his own domain is his only on the receiving server's proof (senders._known, the red team's F3, 2026-11-24) - and his own
    mailbox's server stamps it on every colleague's mail (Exchange's own word, a DMARC pass). The test world's mail arrives so: a mail a test
    writes with no verdict reads as verified. The tests OF that proof (marker `mail_auth`, and the modules below) read what is stored."""
    if request.node.get_closest_marker('mail_auth') or request.module.__name__.rsplit('.', 1)[-1] in MAIL_AUTH_MODULES: return
    from taskuary import senders
    real = senders.auth
    monkeypatch.setattr(senders, 'auth', lambda m: 'pass' if (v := real(m)) == 'none' else v)
MAIL_AUTH_MODULES = ('test_mailauth', 'test_origin_launch', 'test_origin_content')


@pytest.fixture(autouse=True)
def no_real_acp_adapters(request, monkeypatch):
    """The ACP road (agents._acp_road) launches claude and codex through npm adapters (clis.ADAPTERS): a test driving a fake `claude`
    would fetch and start the real adapter instead - minutes on CI, and the argv road's own behaviour never tested. Only the ACP
    road's own tests see the adapters - and no test fetches Taskuary's own copy of one (acpadapter.keep_soon: a real npm install)."""
    from taskuary import acpadapter
    monkeypatch.setattr(acpadapter, 'keep_soon', lambda *a, **k: False)
    if request.module.__name__.rsplit('.', 1)[-1] in ('test_acp_road',) or request.node.get_closest_marker('acp'): return
    from taskuary import clis
    monkeypatch.setattr(clis, 'ADAPTERS', {})


_REAL_AGENTS = {}            # agents' functions as first seen by this fixture, before any test replaced them


@pytest.fixture(autouse=True)
def no_connection_brains(request):
    """A test's brains are the agent rows IT wrote. agents.connection_brains reads config.toml, and the
    test home's carries the `claude` connection cli_connections.migrate split off the default coding agent
    profile - so a bare MemoryStore "with no CLI" suddenly had one. A test about connection brains
    patches config.load and puts the real function back: `agents.connection_brains.real`."""
    from taskuary import agents
    # ...EACH TEST FROM THE REAL ONES (CI, 2026-11-18): one left replaced by an earlier test - a mock never stopped - became the next
    # fixture's `.real`, so every later test in that CI shard that asked for the real brains got an empty list ("No AI is connected").
    # The first-seen functions are put back before each test, and the test that left one behind is named on stdout
    names = ('connection_brains', 'default_pick', 'coding_ready', 'developer_mode')
    if not _REAL_AGENTS: _REAL_AGENTS.update({k: getattr(agents, k) for k in names})
    for k in names:
        if getattr(agents, k) is not _REAL_AGENTS[k]:
            print(f"LEAK: agents.{k} was left replaced before {request.node.nodeid} - put back")
            setattr(agents, k, _REAL_AGENTS[k])
    real = agents.connection_brains
    stub = lambda store: []
    stub.real = real
    # ...and the same for the DEFAULT brain. Since a blank brain setting means `default_brain` (2026-09-24), the test
    # home's migrated `claude` made every background triage drain a CLI run - one that outlived its test on CI and
    # tripped the next test's P0-ISOLATION guard. A test that is about the default brain sets default_brain itself.
    # A test about it patches `agents.default_pick.real` back in.
    no_pick = lambda store: ''
    no_pick.real = agents.default_pick
    # ...while CODING STAYS POSSIBLE: with no connection brains, agents.coding_ready would turn every coding verdict in the suite
    # into general work (2026-10-16). A test about coding_ready patches it, or calls `agents.coding_ready.real`.
    can_code = lambda store: True
    can_code.real = agents.coding_ready
    # ...and THE SUITE RUNS IN DEVELOPER MODE (2026-11-02), as every test before the switch did: a fresh store seeds it off. A test of
    # the switch patches it back, or calls `agents.developer_mode.real`.
    dev = lambda store: True
    dev.real = agents.developer_mode
    with mock.patch.object(agents, 'connection_brains', stub), mock.patch.object(agents, 'default_pick', no_pick),          mock.patch.object(agents, 'coding_ready', can_code), \
         mock.patch.object(agents, 'developer_mode', dev): yield


@pytest.fixture(autouse=True)
def no_goal_reads_in_the_background():
    """A goal's read runs on a daemon thread (goals.BACKGROUND): a close in one test spawned a pile build whose agenda thread outlived the
    test and tripped the teardown join above. A test that wants one asks for it inline; nobody gets one by accident."""
    from taskuary import goals
    goals.BACKGROUND = False; yield; goals.BACKGROUND = True


@pytest.fixture(autouse=True)
def no_waiting_room_clock_left_behind(monkeypatch):
    """A session's end looks at the waiting room a beat later, on a Timer (waitroom.later). Left running it fired in the NEXT test with the
    old store: it found no session for that store's task 1 yet and opened one of its own - registered first, it took the next test's line,
    and that test's own session never heard it (test_acp_coding on Windows CI, 2026-11-13..15). Each test's clock stops with the test."""
    from taskuary import waitroom
    real, timers = waitroom.later, []
    def later(store, delay=3.0): tm = real(store, delay); timers.append(tm); return tm
    monkeypatch.setattr(waitroom, 'later', later)
    yield
    for tm in timers: tm.cancel()
    for tm in timers: tm.join(10)                # ...one already looking finishes before the next test begins


@pytest.fixture(autouse=True)
def no_sessions_left_behind():
    """A test that puts a stand-in session in terminal.SESSIONS and never takes it out handed it to every test after it: on CI's order a
    Mock left there broke the agent-load count (blackboard.subagent_count) of a test three files on. Each test gets the table it found."""
    from taskuary import terminal
    was = dict(terminal.SESSIONS); yield
    terminal.SESSIONS.clear(); terminal.SESSIONS.update(was)


@pytest.fixture(autouse=True, scope='module')
def no_task_files_left_behind():
    """A task's files live under the home by its number (outputs.folder: scratch/outputs/TQ-n), and every module's store numbers from 1:
    the parity suite's invoices in TQ-0001's folder became "📎 Send the 3 files" on another module's finished task, four red phone tests a
    shard later (CI, 2026-11-15). Each module starts with no task's files. Per module, not per test: a module may build its files once."""
    import shutil
    from taskuary import config
    shutil.rmtree(config.home() / 'scratch' / 'outputs', ignore_errors=True); yield


@pytest.fixture(autouse=True, scope='module')
def no_calendar_left_behind():
    """faults.world holds its calendar fresh for good (assistant._AGENDA, a meeting twenty minutes out): a module that built it and never
    put it back handed that meeting to every module after it - on CI's order the walk led with it and the rail carried it, two red
    tests a shard later (2026-11-10). Per module, not per test: a module-scoped world may share its calendar across its own tests."""
    from taskuary import assistant
    was = dict(assistant._AGENDA); yield
    assistant._AGENDA.clear(); assistant._AGENDA.update(was)


@pytest.fixture(autouse=True, scope='module')
def no_store_left_behind():
    """The app's store a module found is the one the next module finds. A module that put its own in server.store and never put the
    first back cut every later module off from the mail it had saved - one that keeps the store it was imported with
    (`S = server.store`) saved a message the routes then could not find: nine 404s a shard later, in whichever part of CI the two
    happened to share (2026-11-10). Per module: a module may keep one store of its own across its tests."""
    srv = sys.modules.get('taskuary.server'); was = getattr(srv, 'store', None); yield
    if was is not None: srv.store = was


@pytest.fixture(autouse=True, scope='session')
def agents_can_start():
    """A bare store connects no brain, so every agent button would be greyed (rulebook._agent_ready) - agents are not what
    most tests are about. A test of that check turns it on (`rulebook.AGENT_CHECK = True`)."""
    from taskuary import rulebook
    rulebook.AGENT_CHECK = False; yield; rulebook.AGENT_CHECK = True


@pytest.fixture(autouse=True, scope='session')
def no_lookout_on_the_advisors_clock():
    """The Advisor's clock (assistant.clock) calls the daily looking-out-for-you pass (lookout.tick) - two more model calls a scripted brain
    counting its calls would see. tests/test_lookout.py calls the pass itself."""
    from taskuary import lookout
    lookout.CLOCK = False; yield; lookout.CLOCK = True


@pytest.fixture(autouse=True)
def no_opening_carryover():
    """A start in flight is stood behind by its process (turnend.start): a reply writer's NEEDS hands the task on holding it until the start
    lets go (ingest.first_agent `opening`) - and with `_spawn` patched the start never runs, so a store the next test reads again read as live."""
    turnend._BEHIND.clear(); yield; turnend._BEHIND.clear()      # ...each test starts with no task opening (a stand-in of the test before may still be)


@pytest.fixture(autouse=True)
def no_card_harness_install(monkeypatch):
    """An AI card's agent runs on its harness CLI (harness.py) in a test as it does for him - never on a loop of Taskuary's own. Only the
    install a missing harness would start is left out here: a test's card whose harness is not on this machine waits for it, and one that
    runs a card's turn brings the stand-in (card_agent).
    ...AND NO HARNESS IS ON THIS MACHINE BUT ONE A TEST PUTS THERE (under the suite's own root, or by cliinstall.find or card_agent): a Codex
    installed beside the suite was found, and its row asked it to read its settings (`codex features list`) - refused by P0-ISOLATION on
    that machine alone, never on CI's."""
    from taskuary import cliinstall, harness
    find = cliinstall.find
    def ours(name):
        p = find(name)
        return p if not p or name not in harness.HARNESSES or Path(p).resolve().is_relative_to(_TEST_ROOT) else ''
    monkeypatch.setattr(cliinstall, 'find', ours)
    harness._ROWS.clear(); harness._TRIED.update(harness.HARNESSES); yield; harness._ROWS.clear()     # ...and no test's card row is the next's


@pytest.fixture
def card_agent(monkeypatch):
    """EVERY AI CARD'S HARNESS IS THE STAND-IN ACP AGENT (tests/fake_acp_server.py): a card's turn takes the real road - harness.road, its
    row, ACP - against it, the harness the card chose named on its row. Scripted as the stand-in's own tests script it (FAKE_ACP_*)."""
    import json
    from taskuary import agents, harness
    fake = Path(__file__).parent / 'fake_acp_server.py'
    def row(store, name, chosen=''):
        if (cid := harness.card_id(name)) is None: return None
        t, cfg, _ = harness._cfg(store, cid)
        prof = {'cmd': sys.executable, 'args': [], 'acp': [str(fake)], 'acp_ok': True, 'cwd': str(fake.parent), 'card': cid, 'harness': harness.harness_of(cfg, t)}
        return {'Name': name, 'Kind': 'general', 'Runner': 'cli', 'Config': json.dumps(prof)} if t else None
    monkeypatch.setattr(harness, 'row', row)
    monkeypatch.setattr(harness, 'where', lambda name, install=True: sys.executable)
    monkeypatch.setattr(harness, 'version', lambda cmd: '')
    monkeypatch.setattr(agents, '_resolve_cmd', lambda *a, **k: [sys.executable])


@pytest.fixture(autouse=True)
def no_path_lookup_carryover():
    """pathcache remembers where a CLI was found while the PATH directories read the same - and a test that writes a fake
    CLI into one, or patches os.access or os.path.exists under the real which(), must not inherit the test before it (perf 2.7)."""
    from taskuary import pathcache
    pathcache.forget(); yield; pathcache.forget()


@pytest.fixture(autouse=True)
def no_wa_filter_carryover():
    """messengers._WA_FILTERED remembers the /filter a bridge was last sent, per bridge url - and every test's
    fake bridge has the same url, so one test's sent filter would skip the next test's (P13)."""
    from taskuary import messengers
    messengers._WA_FILTERED.clear(); yield; messengers._WA_FILTERED.clear()


@pytest.fixture(autouse=True)
def no_calendar_carryover():
    """calendar._TODAY is a process-wide cache. A test that filled it with a 09:00 meeting today made every later
    "Nothing's waiting." read "...Your next meeting is Standup at 9:00 AM." - but only when the suite ran before 9."""
    from taskuary import calendar as cal
    cal._TODAY.update(at=0.0, day='', data=None); cal._REPLY.update(at=0.0, data=None); cal._AROUND.update(at=0.0, data=None)
    yield
    cal._TODAY.update(at=0.0, day='', data=None); cal._REPLY.update(at=0.0, data=None); cal._AROUND.update(at=0.0, data=None)


@pytest.fixture(autouse=True)
def no_token_carryover():
    """net's app-only token cache and the Teams mailbox -> object id cache are process-wide: a token one test
    minted would answer the next test's graph_token without its patched POST ever being called."""
    from taskuary import channels, net
    net.clear(); channels._TEAMS_ME.clear(); channels._ORG.clear()
    yield
    net.clear(); channels._TEAMS_ME.clear(); channels._ORG.clear()


@pytest.fixture(autouse=True)
def no_ended_session_carryover():
    """terminal.SESSIONS is process-wide and keeps a session after it ends (terminal.session_for reads one for wrapping up): a test
    that closed its task's conversation left it there, and the next file's task of the same id read as having a session (2026-11-03)."""
    from taskuary import terminal
    had = set(terminal.SESSIONS); yield
    for k, t in list(terminal.SESSIONS.items()):
        if k not in had and not getattr(t, 'alive', True): terminal.SESSIONS.pop(k, None)


@pytest.fixture(autouse=True)
def no_browser_page_carryover():
    """browserview keeps the page each task's browser was last on in the home, by task id: a test whose task 1 was on a page left
    every later file's task 1 opening its fresh browser there instead of about:blank (test_general's setup walkthrough)."""
    from taskuary import browserview
    yield
    try: browserview._pages_file().unlink(missing_ok=True)
    except OSError: pass


@pytest.fixture(autouse=True)
def no_kept_presses_carryover():
    """welcome.pressed keeps a press in memory on the store while a sync holds its lock (store._presses), written at the next touch: the
    app's store outlives a test, so presses one test kept were flushed - and counted - in a later one (CI, Windows, 2026-12-04)."""
    srv = sys.modules.get('taskuary.server')
    st = getattr(srv, 'store', None)
    if st is not None: st.__dict__.pop('_presses', None)
    yield
    st = getattr(srv, 'store', None)
    if st is not None: st.__dict__.pop('_presses', None)


@pytest.fixture(autouse=True)
def no_stop_carryover():
    """workerstate.STOP is process-wide and set by a server told to exit (desktop.Server): a test that started and stopped
    a real one left every later held wait letting go at once, as if Taskuary were closing."""
    from taskuary import workerstate
    workerstate.STOP.clear(); yield; workerstate.STOP.clear()


@pytest.fixture(autouse=True)
def an_ai_is_connected(request, monkeypatch):
    """The suite's agent starts mock the session, not a connected AI - server._brainless (no AI, no start) would refuse every one.
    A module that tests the refusal itself sets REAL_BRAIN_GATE = True. On the test's own monkeypatch, so it is undone in order with
    the test's: a test that set every taskuary callable to what it was then (test_browser_change_fixture) left this stand-in for good."""
    srv = sys.modules.get('taskuary.server')
    if getattr(request.module, 'REAL_BRAIN_GATE', False) or srv is None: return
    monkeypatch.setattr(srv, '_brainless', lambda coding: '')


def start_home(store):
    """What app start does to a home before anything reads its rail (server lifespan -> processing_startup.initialize, less its
    backup file) - and membership then kept current as the background worker keeps it (processing_all.MembershipWorker), here
    inline: a read that follows a write waits for the worker, so it sees the write."""
    from taskuary.store import SQLiteStore
    if not isinstance(store, SQLiteStore): return False
    if not store.processing_reads_active():
        # a harness world that starts its own home once it is whole: a reader of its own (the Advisor's thread) may look while it
        # is still being written, and a home started under the writer refuses the writer's next put-down
        if getattr(store, 'starts_itself', False): return False
        from types import SimpleNamespace
        from taskuary import funnel
        for left in range(9, -1, -1):       # app start admits no writer between the two; a test's own thread (a draft, a notice) may be one
            store.reconcile_processing_membership()
            # the rail's own clock, which a test may have set (tests/fake_clock.py): a home starts at the hour its mail was stamped in
            try: store.activate_processing_reads(fixed_now=funnel.datetime.now().isoformat(), live_state=[]); break
            except ValueError:
                if not left: raise
        if getattr(store, 'membership_worker', None) is None: store.membership_worker = SimpleNamespace(kick=store.reconcile_processing_membership)
    return True


_UNSTARTED = [False]      # the module now running is about a home before it starts


@pytest.fixture(autouse=True, scope='session')
def every_rail_is_a_started_home():
    """The rail has one builder and it reads a STARTED home - the app starts every home before its first read. A test's bare
    store is started the same way the first time its rail is read (funnel.build, funnel.pile), as a seeded demo home is, and
    the worker has caught up with what was written since - before the read, as it has for a page that asks a moment after a
    write, so the read is not itself a write. For the whole run, not a test at a time: a world built once for a class or a
    module (setUpClass, a module's fixture) reads its rail before any test's own fixture is up."""
    from taskuary import funnel, processing_all
    def started(read):
        def on_a_started_home(store, *a, **k):
            if not _UNSTARTED[0] and start_home(store): processing_all.wait_settled(store)
            return read(store, *a, **k)
        return on_a_started_home
    patch = pytest.MonkeyPatch()
    for name in ('build', 'pile'): patch.setattr(funnel, name, started(getattr(funnel, name)))
    yield
    patch.undo()


@pytest.fixture(autouse=True, scope='module')
def a_module_about_the_home_before_it_starts(request):
    """Such a module sets UNSTARTED_HOME = True, and its rails are read as they are."""
    _UNSTARTED[0] = bool(getattr(request.module, 'UNSTARTED_HOME', False)); yield; _UNSTARTED[0] = False


@pytest.fixture
def fx():
    """A MemoryStore wrapped in the picture factory. Named pictures (pending_draft,
    running, filed_fyi, ...) are the regression fixtures for Timeline/Board chips."""
    from taskuary.testing import Factory
    return Factory()


@pytest.fixture(autouse=True)
def the_basic_flow(request):
    """EVERY LIST A TEST BUILDS KEEPS THE BASIC FLOW (the owner, 2026-11-12: "nothing ever goes backwards" - the shape of dots over his line came
    back after weeks because each placement fix changed the list's rules and nothing checked the flow as a whole): each conversation.items a
    test reads is held to conversation.flow_breaks, against the one it read before of the same task. A break fails the test that made it."""
    import weakref
    from taskuary import conversation
    real, prev, bad = conversation.items, weakref.WeakKeyDictionary(), []
    def items(store, tid, *a, **k):
        key = int(tid)
        upto = (store._one('SELECT MAX(CommentId) AS c FROM comment WHERE TaskId=?', (key,)) or {}).get('c') or 0     # ...what this read can hold
        got = real(store, tid, *a, **k)
        prev.setdefault(store, {})
        bad.extend(f'task {tid}: {b}' for b in conversation.flow_breaks(got, prev[store].get(key)) if f'task {tid}: {b}' not in bad)
        # ...AND NOTHING THE STORE MADE IS MISSING FROM IT (chatlog.missing: the permanent compare, naming the road that made it)
        from taskuary import chatlog
        bad.extend(f'task {tid}: {b}' for b in chatlog.missing(store, key, got, upto) if f'task {tid}: {b}' not in bad)
        if os.environ.get('FLOW_DUMP'): print('LIST', tid, [(x['id'], x.get('state', ''), [(c['id'], c['status']) for c in x.get('cards') or []]) for x in got['items']], got.get('working'))
        prev[store][key] = got
        return got
    conversation.items = items
    yield
    conversation.items = real
    # ...FLOW_REPORT=<file>: every break of a run written down, none failing - the survey of what the rule finds
    if bad and (rep := os.environ.get('FLOW_REPORT')):
        with open(rep, 'a', encoding='utf-8') as f: f.write(''.join(f'{request.node.nodeid}\t{b}\n' for b in bad))
        return
    # ...and what it found and is not fixed yet, by test and class, each with its reason (FLOW_OPEN): any other break fails the test
    left = [b for b in bad if not any(request.node.nodeid.split('::')[-1].startswith(t) and c in b for t, c in FLOW_OPEN)]
    if left: pytest.fail('the basic flow broke:\n' + '\n'.join(left[:20]), pytrace=False)


# WHAT THE BASIC FLOW FOUND AND IS NOT FIXED YET (2026-11-12): (test name prefix, the break's words) - each an open finding, named in the report
FLOW_OPEN = [
    # ...a press on another thread raises the next card between the read and the compare that follows it: the compare reads the store a beat
    # after the chat, so a card raised in that beat reads as missing. The test is about two threads both finishing; the flow is checked at rest
    ('test_a_card_press_and_a_chat_read_on_two_threads', 'is drawn nowhere'),
]


@pytest.fixture(autouse=True)
def no_real_chrome(request, monkeypatch):
    """A session's Chrome is started by Taskuary itself (browserview.real_chrome) - a test never starts one: it reads as already up, and
    whatever stands in for agent-browser answers as before. The tests of the launch itself mark `real_chrome` and stand in for the spawn."""
    if request.node.get_closest_marker('real_chrome'): return
    from taskuary import browserview
    monkeypatch.setattr(browserview, 'real_chrome', lambda sid: 0)
    monkeypatch.setattr(browserview, 'chrome_up', lambda sid: True)


@pytest.fixture(autouse=True)
def composer_page(request, monkeypatch):
    """A post pressed for the browser is put up on its card by Taskuary (sitepost) - in a test, on an invented composer page (testing.Composer)
    answering its scripts as a page would, so every test runs the real road a computer with a browser takes (the code judge, 2026-12-02), in
    line: its words go in, its one Post sends them and the post appears. `no_send`: a page with no control that sends
    them, so what is left moves on to the agent at once (locked rule 2). `no_browser`: a computer with none. `site_post`: the test stands its page in."""
    from types import SimpleNamespace
    from taskuary import sitepost, testing
    monkeypatch.setattr(sitepost, 'SEND_WAIT', 0); monkeypatch.setattr(sitepost, 'WENT_WAIT', 0)
    if request.node.get_closest_marker('site_post'): return
    if request.node.get_closest_marker('no_browser'): monkeypatch.setattr(sitepost, 'can', lambda: False); return
    monkeypatch.setattr(sitepost, 'can', lambda: True)
    # ...tests/contract pins the road his press took before a post went up on its card - the agent's own Post under his press - and is locked:
    # it keeps a composer with no send until the owner's OK moves it (tests/contract/LOCK)
    held = request.node.get_closest_marker('no_send') or 'contract' in Path(str(request.node.fspath)).parts
    monkeypatch.setattr(sitepost, 'opened', lambda sid, page: testing.Composer(at=page, sends=0 if held else 1))
    inline = lambda target, args=(), **k: SimpleNamespace(start=lambda: target(*args))
    monkeypatch.setattr(sitepost, 'threading', SimpleNamespace(Thread=inline))


@pytest.fixture(autouse=True)
def no_spare_left_running():
    "What is started ahead (clipool: a one-shot's next spare, an ACP connector kept ready) is a real process: none outlives the test that started it."
    yield
    from taskuary import clipool
    clipool.drop_spares()


@pytest.fixture(autouse=True)
def _a_mailbox_with_mail(monkeypatch):
    "A Microsoft sign-in asks how much mail its account holds: a full one here, never Microsoft's own answer."
    monkeypatch.setattr('taskuary.msauth.mail_counts', lambda token: {'inbox': 812, 'sent': 96})
