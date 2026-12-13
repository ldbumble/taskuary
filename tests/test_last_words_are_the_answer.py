"""NO AGENT ENDS ITS TASK: ITS LAST WORDS ARE ITS ANSWER (the owner, 2026-12-12: "agents don't close tasks anymore ... not have that at all
and agent should give summary what it did for sure"). `taskuary --done` is gone. A chat agent's turn ends when it stops: what it said last
is drawn whole as its words, its session stays open for his next line (Continue resumes it), nothing reads it stopped or saved, and the
task's state is read from facts - done, with nothing waiting on him.
"""
import json, unittest

from taskuary import taskstate, terminal
from taskuary.store import MemoryStore
from tests.general_turns import a_claude, researcher, turn


class ItsLastWordsAreItsAnswerTests(unittest.TestCase):
    def test_a_chat_agents_turn_ends_on_its_summary_and_its_task_reads_done(self):
        s = MemoryStore(); a_claude(self); tid = researcher(s)
        summary = 'Gail Moreno renews on the 30th at the same price; the import offer is the only lever, and the brief is filed on the task.'
        seen = turn(s, tid, summary)
        steps = [json.loads(r['Body']) for r in s._rows("SELECT Body FROM chatlog WHERE TaskId=? AND Kind='step' ORDER BY Id", (tid,))]
        self.assertEqual([b['text'] for b in steps if b.get('k') == 'said'], [summary], 'its summary is its words, whole, once')
        self.assertTrue(seen['session'].alive, 'its session stays for his next line')
        self.assertEqual(taskstate.last_word(s, tid, seen['session'].sid), 'turn_end')
        self.assertNotIn(terminal.SAVED, str(s.get_task(tid).get('Tags') or ''))
        self.assertNotIn(s.get_task(tid)['Status'], ('done', 'dropped'), 'closing it is his Mark done')
        self.assertEqual(taskstate.task_state(s, tid=tid).key, 'agentdone')


if __name__ == '__main__': unittest.main()
