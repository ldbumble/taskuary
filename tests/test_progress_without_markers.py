"""The agent's progress box showed Taskuary's reply markers, and the answer twice: a CLI's final text streams in as a progress line
too, and the progress filter took out the ask marker only (2026-10-15). The reply is shown once, as the answer; what is left of a
progress line is the agent's own words, with no [[TASKUARY-...]] plumbing in it."""
import unittest

from taskuary import selfclose

SAID = 'Looked it up.\n[[TASKUARY-REPLY]]\n2 + 2 is 4.\n[[/TASKUARY-REPLY]]\n[[TASKUARY-ATTACH: C:/work/sum.csv]]\n'


class ForScreenTests(unittest.TestCase):
    def test_the_reply_blocks_tags_and_attach_lines_leave_the_progress_line_its_letter_stays(self):
        "The owner, 2026-12-10: never change the agent output - the letter is its words; only Taskuary's tags go."
        self.assertEqual(selfclose.for_screen(SAID), 'Looked it up.\n\n2 + 2 is 4.')
        self.assertEqual(selfclose.for_screen('[[TASKUARY-REPLY to="erin@northwind.example"]]\n2 + 2 is 4.\n[[/TASKUARY-REPLY]]'), '2 + 2 is 4.')


    def test_the_show_line_leaves_the_progress_line(self):
        """Left in, the trail's last paragraph never matched the filed answer and the whole answer showed twice (2026-11-02)."""
        said = 'I drew the picture.\nC:/work/outputs/TQ-0001/desk.svg\n[[TASKUARY-SHOW: C:/work/outputs/TQ-0001/desk.svg]]\n'
        self.assertEqual(selfclose.for_screen(said), 'I drew the picture.\nC:/work/outputs/TQ-0001/desk.svg')




if __name__ == '__main__': unittest.main()
