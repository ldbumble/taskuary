import unittest
from unittest import mock
from loguru import logger
from taskuary import logs


class TestLogs(unittest.TestCase):
    def tearDown(self): logger.remove()

    def test_a_data_folder_the_log_cannot_open_never_stops_the_app(self):
        """A Windows computer's data folder existed, yet the log's makedirs refused it and the app died before its window."""
        real, paths = logger.add, []
        def add(sink, **kw):
            if not hasattr(sink, 'write'):
                paths.append(str(sink))
                if len(paths) == 1: raise FileExistsError(183, 'Cannot create a file when that file already exists')
            return real(sink, **kw)
        with mock.patch.object(logger, 'add', side_effect=add): logs.setup()
        self.assertEqual(len(paths), 2)
        self.assertNotEqual(paths[0], paths[1], 'the log moved to the temp folder')
        # ...and everything that names the log names THAT file (2026-11-17: sent to the data folder's, two months stale)
        self.assertEqual(logs.where(), paths[1])
        from fastapi.testclient import TestClient
        from taskuary import server
        self.assertEqual(TestClient(server.app).get('/api/version').json()['log'], paths[1])


    def test_an_app_that_froze_says_where_on_its_next_start(self):
        """2026-12-30: "something is a uncaugt error that is not logged" - every thread stood still, so no line was ever written."""
        import ctypes, pathlib, sys, tempfile, time
        home, win = tempfile.mkdtemp(), sys.platform == 'win32'
        # ...a freeze: Python held by one call that does not give it back
        held = ctypes.PyDLL('kernel32').Sleep if win else ctypes.PyDLL(None).sleep
        with mock.patch.object(logs, 'BEAT', .2), mock.patch.object(logs, 'FROZEN', 1):
            logs.arm(home); time.sleep(.3); held(2500 if win else 3)
        p = pathlib.Path(logs._RUN[1]); left = p.read_text(encoding='utf-8'); logs.disarm(home); p.write_text(left, encoding='utf-8')
        seen = []; logger.add(lambda m: seen.append(str(m)), level='WARNING')
        logs.arm(home); logs.disarm(home)
        self.assertIn('it froze, every thread where it stood', ''.join(seen)); self.assertIn('test_logs.py', ''.join(seen))


if __name__ == '__main__': unittest.main()
