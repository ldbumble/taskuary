"""An agent's SEVERAL questions, answered together (the owner, 2026-09-28: "does coding agent propose 3 questions ...
render correctly to assistant where you can answer and that will be sent back to coding agent correctly? never
tested that but i don't believe it would work").

It did not: the card showed only the newest question. Claude's AskUserQuestion is now his one questions card
(test_owner_asks_in_terminal). These pin: one group per ask in words, a regular agent's several markers, and the
install of the hook.
"""
import json, os, tempfile, unittest
from types import SimpleNamespace
from unittest import mock

from taskuary import guard, hooks, selfclose, terminal as term, workerstate as ws
from taskuary.store import MemoryStore
from taskuary.testing import Factory

CWD = r'C:\code\repo'
QS = {'questions': [{'question': 'Which branch?', 'options': [{'label': 'main'}, {'label': 'release'}]},
                    {'question': 'Which color?', 'options': [{'label': 'red'}, {'label': 'blue'}]},
                    {'question': 'Which size?', 'options': [{'label': 'small'}, {'label': 'large'}]}]}


def pane(tid, store, ext_id='sess-1', argv=('claude',), mode='auto'):
    # a stranger's session: the owner's own task is never held, its question is asked in the terminal (hooks.ask)
    return SimpleNamespace(sid='run1', mode=mode, alive=True, task_id=tid, cwd=CWD, agent='coding', label='coding', argv=list(argv), last=1.0,
                           ext_id=ext_id, resumed_from='', store=store, witness=SimpleNamespace(note=lambda n: None), written=[],
                           write=None)


class Base(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore(); self.tid = Factory(self.s).task(title='Fix the export', kind='coding')
        self._sessions = dict(term.SESSIONS); term.SESSIONS.clear()
        self.t = pane(self.tid, self.s); self.t.write = self.t.written.append
        term.SESSIONS['run1'] = self.t

    def tearDown(self):
        term.SESSIONS.clear(); term.SESSIONS.update(self._sessions)

class ChatAnswerTests(Base):
    def test_one_line_answers_the_numbered_questions(self):
        qs = [{'request_id': 'a'}, {'request_id': 'b'}, {'request_id': 'c'}]
        self.assertEqual(ws.split_answers('1 main, 2 raise the cap; 3: no backfill', qs), {'a': 'main', 'b': 'raise the cap', 'c': 'no backfill'})
        self.assertEqual(ws.split_answers('stream it', qs), {'a': 'stream it', 'b': 'stream it', 'c': 'stream it'})

class RegularAgentTests(unittest.TestCase):

    def test_a_general_agent_hears_its_answers_as_one_message(self):
        s = MemoryStore(); tid = Factory(s).task(title='Research vendors')
        sent = []
        sess = SimpleNamespace(sid='api1', alive=True, task_id=tid, send_prompt=lambda text: sent.append(text))
        saved = dict(term.SESSIONS); term.SESSIONS.clear(); term.SESSIONS['api1'] = sess
        try:
            for i, q in enumerate(['Which vendor?', 'Which quarter?'], 1):
                ws.record(s, tid, 'api1', 'input_needed', request_id=ws.question_id('0123456789', i), text=q, source='api')
            out = ws.answer_group(s, tid, {ws.question_id('0123456789', 1): 'Payworth', ws.question_id('0123456789', 2): 'Q3'})
        finally:
            term.SESSIONS.clear(); term.SESSIONS.update(saved)
        self.assertTrue(out['delivered'])
        self.assertEqual(sent, ['1. Which vendor? - Payworth\n2. Which quarter? - Q3'])


class CodexTests(Base):
    """A Codex with none of Taskuary's tools (a stranger's, read-only) has no question tool and its hooks cannot wait on us: it is told the
    marker, its Stop hook turns the marker lines into one group, and its answers go back as ONE turn through codex queue."""
    def setUp(self):
        super().setUp()
        self.t.argv, self.t.cli, self.t.mode = ['codex'], 'codex', 'look'


    def test_its_answers_go_back_as_one_turn_through_its_queue(self):
        for i, q in enumerate(['Which branch?', 'Backfill September?'], 1):
            ws.record(self.s, self.tid, 'run1', 'input_needed', request_id=ws.question_id('abcdef0123', i), text=q, choices=['a', 'b'], source='hook')
        with mock.patch.object(term, 'queue_codex', return_value=True) as queued:
            out = ws.answer_group(self.s, self.tid, {ws.question_id('abcdef0123', 1): 'main', ws.question_id('abcdef0123', 2): 'Yes'})
        self.assertTrue(out['delivered'])
        self.assertEqual(queued.call_args[0][1], '1. Which branch? - main\n2. Backfill September? - Yes')



class PhoneTests(unittest.TestCase):
    ITEM = {'kind': 'agent', 'lane': 'blocked', 'asking': True, 'tid': 3, 'ref': 'TQ-0003', 'title': 'Fix the export', 'who': 'coding',
            'agent': 'coding', 'choices': ['main', 'release'],
            'questions': [{'request_id': 'q:1', 'text': 'Which branch?', 'choices': ['main', 'release']},
                          {'request_id': 'q:2', 'text': 'Which color?', 'choices': ['red', 'blue']}]}

    def test_every_question_is_numbered_and_answered_in_one_line(self):
        from taskuary import remote_assistant as ra
        text = ra.turn_text({'say': 'coding asked you two things.', 'item': self.ITEM,
                             'chips': [{'verb': 'answer_agent', 'label': 'Answer it'}, {'verb': 'next', 'label': 'Next'}]})
        self.assertIn('**1. Which branch?** (main / release)', text)
        self.assertIn('**2. Which color?** (red / blue)', text)
        # a poll holds ONE question's answers, and "Answer it" carries no words - neither is offered for several
        self.assertEqual(ra.agent_answers(self.ITEM), [])
        self.assertNotIn('Answer it', text)
        self.assertNotIn('**coding** asked', text, "an agent card's `who` is the agent, never the asker")


class InstallAndGuardTests(unittest.TestCase):
    def test_the_ask_hook_is_installed_for_askuserquestion_only_and_waits(self):
        with tempfile.TemporaryDirectory() as home:
            hooks.install_user('claude', base='http://127.0.0.1:7787', token='t', home=home)
            hooks.install_user('claude', base='http://127.0.0.1:7787', token='t', home=home)     # twice: still one entry
            with open(os.path.join(home, '.claude', 'settings.json'), encoding='utf-8') as f: cfg = json.load(f)['hooks']
            pre = [g for g in cfg['PreToolUse'] if any(hooks.ASK_MARK in h['command'] for h in g['hooks'])]
            self.assertEqual(len(pre), 1)
            self.assertEqual(pre[0]['matcher'], 'AskUserQuestion')
            self.assertGreater(pre[0]['hooks'][0]['timeout'], hooks.PRESS_WAIT, 'it waits as long as his press on its card may take')
            self.assertNotIn('-o ', pre[0]['hooks'][0]['command'], 'its answer is printed - Claude reads it as the decision')

    def test_an_agent_cannot_answer_its_own_question(self):
        for path in ('/api/tasks/7/worker/answer', '/api/tasks/7/worker/answers'):
            self.assertTrue(guard.denied('POST', path), path)
        self.assertEqual(guard.denied('POST', '/api/hooks/claude/ask'), '')


if __name__ == '__main__':
    unittest.main()
