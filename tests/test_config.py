"""Config writer tests - the UI persists agents/settings, so save() must round-trip
exactly through stdlib tomllib.
"""
import os, socket, unittest, contextlib, io
from unittest import mock
try: import tomllib
except ImportError: import tomli as tomllib
from taskuary import config, cli


class TomlTests(unittest.TestCase):
    def test_round_trip(self):
        cfg = {'server': {'host': '127.0.0.1', 'port': 7787},
               'agents': {'coding': {'cmd': 'claude', 'args': ['-p', '--output-format', 'json'],
                                    'resume_args': ['--resume'], 'timeout': 1500,
                                    'cwd_map': {'you/your-repo': 'C:/src/your-repo'}}},
               'github': {'token': 'ghp_x"quote', 'default_repo': 'a/b'}}
        self.assertEqual(tomllib.loads(config.dumps_toml(cfg)), cfg)

    def test_scalar_types(self):
        cfg = {'x': {'i': 3, 'f': 1.5, 'b': True, 's': 'line\nbreak \\ slash'}}
        self.assertEqual(tomllib.loads(config.dumps_toml(cfg)), cfg)

    def test_save_then_load(self):
        cfg = config.load()
        cfg['agents']['t2'] = {'cmd': 'echo', 'args': ['hi'], 'timeout': 5}
        config.save(cfg)
        again = config.load()
        self.assertEqual(again['agents']['t2'], {'cmd': 'echo', 'args': ['hi'], 'timeout': 5})

    def test_a_load_while_it_is_written_reads_the_same_tokens(self):
        # a write in place truncated the file first: a load() in that moment read no tokens and minted new ones, so a request checked
        # against them refused the token every page and agent held (CI: the floor door's 401)
        from pathlib import Path
        before, seen, real = config.load()['server']['agent_token'], [], Path.write_text
        def torn(p, text, **k):
            if p.name == 'config.toml' and not seen: real(p, '', **k); seen.append(config.load()['server']['agent_token'])
            return real(p, text, **k)
        with mock.patch.object(Path, 'write_text', torn): config.save(config.load())
        self.assertEqual(seen or [before], [before]); self.assertEqual(config.load()['server']['agent_token'], before)

    def test_a_file_another_writer_emptied_for_a_moment_keeps_its_agent_token(self):
        # an editor, or a restore written in place, truncates config.toml before it writes: a load() in that moment minted a new agent
        # token and saved it over the one the running server and every session held (CI, Windows: the doors' 401 to their own token)
        path = config.home() / 'config.toml'
        before, whole = config.load()['server']['agent_token'], path.read_text(encoding='utf-8')
        try:
            path.write_text('', encoding='utf-8')
            self.assertEqual(config.load()['server']['agent_token'], before)
        finally: path.write_text(whole, encoding='utf-8')
        self.assertEqual(config.load()['server']['agent_token'], before)
        self.assertIn(before, path.read_text(encoding='utf-8'))

    def test_a_config_that_has_not_changed_is_not_opened_again(self):
        # every poll of an open task read config.toml again, many times a request: under load that read was 15-60% of the request
        import time
        from pathlib import Path
        path, real, opened = config.home() / 'config.toml', Path.read_text, []
        before, whole = config.load()['server']['agent_token'], path.read_text(encoding='utf-8')
        def counted(p, *a, **k):
            if p.name == 'config.toml': opened.append(p)
            return real(p, *a, **k)
        try:
            old = time.time() - 60; os.utime(path, (old, old))      # ...a file nobody wrote lately, as on any poll
            with mock.patch.object(Path, 'read_text', counted):
                config.load(); opened.clear()
                for _ in range(20): self.assertEqual(config.load()['server']['agent_token'], before)
                self.assertEqual(opened, [])
                # ...and a write by anyone - another process, an editor - is still seen by the very next read
                path.write_text(whole +'\n[agents.fresh]\ncmd = "echo"\n', encoding='utf-8')
                self.assertEqual(config.load()['agents']['fresh'], {'cmd': 'echo'})
                os.utime(path, (old + 1, old + 1))                  # ...settled again, with other words: its stamp says so
                self.assertEqual(config.load()['agents']['fresh'], {'cmd': 'echo'})
        finally: path.write_text(whole, encoding='utf-8')
        self.assertNotIn('fresh', config.load().get('agents', {}))

    def test_env_overrides_server_bind(self):
        # Docker sets these so the process listens on 0.0.0.0 without rewriting config.toml
        with mock.patch.dict(os.environ, {'TASKUARY_HOST': '0.0.0.0', 'TASKUARY_PORT': '9000',
                                          'TASKUARY_TOKEN': 'abc'}):
            cfg = config.load()
        self.assertEqual((cfg['server']['host'], cfg['server']['port'], cfg['server']['token']),
                         ('0.0.0.0', 9000, 'abc'))

    def test_invalid_env_port_is_ignored(self):
        for value in ('abc', '0', '70000'):
            with self.subTest(value=value), mock.patch.dict(os.environ, {'TASKUARY_PORT': value}, clear=True):
                self.assertEqual(config._env_server(), {})

    def test_cli_rejects_port_outside_socket_range(self):
        with mock.patch('sys.argv', ['taskuary', '--port', '70000']):
            with self.assertRaises(SystemExit) as stopped:
                cli.main()
        self.assertEqual(stopped.exception.code, 2)

    def test_env_overrides_do_not_persist_on_agent_save(self):
        """Runtime overlays must not round-trip through save() — that's how Docker was
        writing host = 0.0.0.0 and token = None onto the volume. And the owner token is
        in memory alone (config._owner_token): one an older build stored is taken off."""
        path = config.home() / 'config.toml'
        previous = path.read_text(encoding='utf-8') if path.exists() else None
        stored = {'host': '127.0.0.1', 'port': 7787}
        path.write_text('[server]\nhost = "127.0.0.1"\nport = 7787\ntoken = "stored-secret"\n',
                        encoding='utf-8')
        try:
            env_empty = {'TASKUARY_HOST': '0.0.0.0', 'TASKUARY_PORT': '9000', 'TASKUARY_TOKEN': ''}
            with mock.patch.dict(os.environ, env_empty), mock.patch.dict(config._LIVE, clear=True):
                runtime = config.load()
                live = runtime['server']['token']
                self.assertEqual((runtime['server']['host'], runtime['server']['port']), ('0.0.0.0', 9000))
                self.assertTrue(live); self.assertNotEqual(live, 'stored-secret')       # empty env does not disable it
                runtime.setdefault('agents', {})['overlay'] = {'cmd': 'echo', 'timeout': 5}
                config.save(runtime)
                # the running object keeps the overlay after save
                self.assertEqual(runtime['server']['host'], '0.0.0.0')
                self.assertEqual(runtime['server']['token'], live)
            raw = path.read_text(encoding='utf-8')
            # the agent token is minted on load and BELONGS on disk (guard.ensure_tokens): it has
            # to survive a restart, or every launch hands the live sessions a token the next one
            # does not recognise. Everything else must still match what was stored.
            got = tomllib.loads(raw)['server']
            self.assertTrue(got.pop('agent_token', None))
            self.assertEqual(got, stored)
            self.assertNotIn(live, raw)
            self.assertNotIn('0.0.0.0', raw)
            self.assertNotIn('None', raw)
            self.assertEqual(tomllib.loads(raw)['agents']['overlay']['cmd'], 'echo')

            with mock.patch.dict(os.environ, {'TASKUARY_HOST': '0.0.0.0', 'TASKUARY_TOKEN': 'from-env'}):
                runtime = config.load()
                self.assertEqual(runtime['server']['token'], 'from-env')
                runtime.setdefault('agents', {})['overlay2'] = {'cmd': 'true'}
                config.save(runtime)
                self.assertEqual(runtime['server']['token'], 'from-env')  # still the overlay
            disk = tomllib.loads(path.read_text(encoding='utf-8'))
            self.assertTrue(disk['server'].pop('agent_token', None))     # minted on load, belongs on disk
            self.assertEqual(disk['server'], stored)
            self.assertEqual(disk['agents']['overlay2']['cmd'], 'true')
        finally:
            if previous is None: path.unlink(missing_ok=True)
            else: path.write_text(previous, encoding='utf-8')

    def test_dumps_toml_omits_none(self):
        dumped = config.dumps_toml({'server': {'host': '127.0.0.1', 'token': None}})
        self.assertNotIn('None', dumped)
        self.assertEqual(tomllib.loads(dumped)['server'], {'host': '127.0.0.1'})

    def test_public_url_rewrites_wildcard_bind(self):
        self.assertEqual(cli.public_url('0.0.0.0', 7787), 'http://127.0.0.1:7787')
        self.assertEqual(cli.public_url('::', 7787), 'http://127.0.0.1:7787')
        self.assertEqual(cli.public_url('127.0.0.1', 7787), 'http://127.0.0.1:7787')
        self.assertEqual(cli.public_url('10.0.0.5', 9000), 'http://10.0.0.5:9000')
        self.assertEqual(cli.public_url('::1', 7787), 'http://[::1]:7787')
        try:
            with socket.socket(socket.AF_INET6) as s:
                s.bind(('::1', 0))
                port = s.getsockname()[1]
                self.assertFalse(cli._busy('::1', port))
                s.listen(1)
                self.assertTrue(cli._busy('::1', port))
        except OSError:
            pass

    def test_cli_reports_corrupt_config_without_a_traceback(self):
        """One typo in a hand-edited config.toml must name the file and say how to move on - never
        a raw traceback. tests/conftest.py already points TASKUARY_HOME at a disposable home, so
        this writes there and puts the file back afterwards."""
        path = config.home() / 'config.toml'
        previous = path.read_text(encoding='utf-8') if path.exists() else None
        path.write_text('[server]\nhost = "127.0.0.1\n', encoding='utf-8')  # unclosed quote
        try:
            err = io.StringIO()
            with mock.patch('sys.argv', ['taskuary']), contextlib.redirect_stderr(err):
                with self.assertRaises(SystemExit) as stopped:
                    cli.main()
            self.assertEqual(stopped.exception.code, 1)
            message = err.getvalue()
            self.assertIn(str(path), message)      # names the file the owner can fix
            self.assertIn('line 2', message)       # the parser's own line/column survives
            self.assertIn('config.toml', message)  # ...and a way to start fresh
            self.assertNotIn('Traceback', message)  # not a raw traceback
        finally:
            if previous is None: path.unlink(missing_ok=True)
            else: path.write_text(previous, encoding='utf-8')


if __name__ == '__main__':
    unittest.main()
