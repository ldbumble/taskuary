"""A Stop and save still writing up closes its session only once the result is saved, and the page offers Continue and Run another
agent from that Result: a press in the gap waits for the write-up instead of being refused "already has a live session"
(website/browser/agent-presses). Held on Events, never timed (the owner, 2026-12-11: "Test the code not the speed")."""
import threading, unittest
from unittest import mock

from taskuary import server, writeup


class AfterWriteupTests(unittest.TestCase):
    def test_a_start_waits_for_the_running_writeup(self):
        done, back, waited, real = threading.Event(), threading.Event(), threading.Event(), writeup.wait_for
        def wait_for(tid, timeout=600): waited.set(); return real(tid, timeout)
        with mock.patch.dict(writeup._JOBS, {7: done}), mock.patch.object(writeup, 'wait_for', wait_for):
            t = threading.Thread(target=lambda: (server._after_writeup(7, timeout=30), back.set()), daemon=True); t.start()
            self.assertTrue(waited.wait(10), 'it waited for the write-up')
            self.assertFalse(back.is_set(), 'and is still waiting: the write-up is not done')
            done.set()
            self.assertTrue(back.wait(10), 'and went on once the write-up was done')
            t.join(10)

    def test_no_writeup_no_wait_and_never_from_inside_one(self):
        never = lambda tid, timeout=None: self.fail(f'waited on a write-up of task {tid}')
        with mock.patch.object(writeup, 'wait_for', side_effect=never):
            server._after_writeup(8, timeout=5)
            held = threading.Event()
            with mock.patch.dict(writeup._JOBS, {9: held}), mock.patch.object(writeup, 'in_job', return_value=True):
                server._after_writeup(9, timeout=5)                 # ...the write-up itself starting something never waits on itself
        self.assertFalse(held.is_set())


if __name__ == '__main__':
    unittest.main()
