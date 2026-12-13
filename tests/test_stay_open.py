"""A session you opened to work IN is marked yours (stay:open), and the sweep leaves it be (sweep.kept_open).

No agent closes any task (`taskuary --done` is gone, 2026-12-12): the mark only says the owner opened it to sit in.
"""
import unittest

from taskuary import selfclose
from taskuary.store import MemoryStore


def _task(s, tags=None):
    return s.create_task({'Title': 'work on the export', 'Kind': 'coding',
                          'Status': 'in_progress', 'Tags': tags}, 'owner')


class WhichSessionsMayEndThemselves(unittest.TestCase):
    def test_a_task_you_opened_to_work_in_is_marked(self):
        s = MemoryStore()
        self.assertTrue(selfclose.stays_open(s, _task(s, selfclose.STAY_TAG)))

    def test_a_routed_task_is_not(self):
        s = MemoryStore()
        self.assertFalse(selfclose.stays_open(s, _task(s)))

    def test_the_tag_survives_company_on_the_line(self):
        """Tags arrive comma-joined from newTask.planTask, alongside repo: and needs:browser."""
        s = MemoryStore()
        self.assertTrue(selfclose.stays_open(s, _task(s, f'repo:taskuary,{selfclose.STAY_TAG},needs:browser')))

    def test_a_tag_that_merely_contains_it_does_not_count(self):
        s = MemoryStore()
        self.assertFalse(selfclose.stays_open(s, _task(s, 'stay:open-ish')))

    def test_no_task_at_all_is_not_an_error(self):
        self.assertFalse(selfclose.stays_open(MemoryStore(), 99999))


if __name__ == '__main__':
    unittest.main()
