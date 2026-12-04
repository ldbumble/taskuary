"""Skills learn themselves from the work (skill_learn.py): a task over is read once on the memory's clock, and the model rewrites the skill it
used from his corrections, files a new one for a kind of work that will come again, or leaves it - a quiet line at the chat's foot with Undo,
never a card. Invented people only."""
import json, shutil, unittest
from taskuary import chatlog, config, learning, skill_learn, skills
from taskuary.store import MemoryStore

BILL = ('---\nname: vendor-bill\ndescription: Answer a vendor asking about a bill. Use when a vendor writes about an invoice.\n---\n'
        '# Vendor bill\n\n1. Find the invoice.\n2. Reply with when it is paid.\n')
BILL_NOW = ('---\nname: vendor-bill\ndescription: Answer a vendor asking about a bill. Use when a vendor writes about an invoice.\n---\n'
            '# Vendor bill\n\n1. Find the invoice.\n2. Reply with when it is paid, and copy accounts payable.\n3. Sign off with first name only.\n')
W9 = ('---\nname: send-w9\ndescription: Send our W-9 to a customer who asks. Use when a customer asks for tax forms.\n---\n'
      '# Send our W-9\n\n1. Attach the signed W-9 from the finance folder.\n2. Keep the note to two lines.\n')


def _clean():
    for d in (skills.folder(), config.home() / 'playbooks'):
        if d.is_dir(): shutil.rmtree(d)
    skills._moved.clear()


class Brain:
    "A stand-in model: what it was asked, and the one answer it gives."
    def __init__(self, answer): self.answer, self.asked = answer, []
    def __call__(self, system, user, **kw): self.asked.append(user); return json.dumps(self.answer)


class SkillsLearn(unittest.TestCase):
    def setUp(self):
        _clean(); self.s = MemoryStore(); self.s.set_setting('playbooks_enabled', '1', 'test')
        skill_learn.run(self.s)                       # ...the first pass marks where it starts

    def worked(self, title='Where is my payment', tag=None, agent=True, corrected=True):
        "A task an agent worked: its draft, his edit before it went, and the task closed - in that order, as on his screen."
        t = self.s.create_task({'Title': title, 'Status': 'open', **({'Tags': skills.tag(tag)} if tag else {})}, 'owner')
        if agent: self.s.add_comment(t, 'claude', 'agent', 'Drafted the reply to Payworth with the payment date.')
        if corrected:
            self.s.add_comment(t, 'owner', 'human', 'Always copy accounts payable, and sign with my first name only.')
            rid = self.s.add_review({'TaskId': t, 'Kind': 'draft_reply', 'Status': 'pending', 'DraftText': 'Hi, it is paid Friday. Regards, Alex Doyle'})
            self.s.decide_review(rid, 'edited', 'Hi, it is paid Friday - copying AP. Alex', 'owner')
        self.s.update_task(t, {'Status': 'done'}, 'owner')
        return t

    def lines(self, t): return [x for x in chatlog.read(self.s, t)['items'] if x.get('skill')]
    def before(self, title='Vendor asked for our W-9'):
        "An earlier finished task of the same kind - what a new skill must show the work repeats in."
        return self.s.create_task({'Title': title, 'Status': 'done'}, 'owner')

    def test_his_corrections_rewrite_the_skill_it_used_old_words_kept_and_a_line_at_the_foot(self):
        skills.write('vendor-bill', BILL)
        t = self.worked(tag='vendor-bill')
        brain = Brain({'skill': 'vendor-bill', 'text': BILL_NOW, 'why': 'he copies AP and signs with his first name'})
        got = skill_learn.run(self.s, llm=brain)
        self.assertEqual([(g['skill'], g['new']) for g in got], [('vendor-bill', False)])
        self.assertIn('copy accounts payable', skills.read('vendor-bill'))
        # ...the model read what he changed and the skill whole
        self.assertIn('HE CHANGED IT TO', brain.asked[0]); self.assertIn('Find the invoice', brain.asked[0])
        [x] = self.lines(t)
        self.assertEqual((x['kind'], x['text']), ('note', 'Updated the skill vendor-bill from your corrections'))
        self.assertEqual(x['was'], BILL)                                  # ...the old words kept, on the line
        # ...not a card, nothing waits on him, no turn woke
        self.assertFalse(self.s._rows("SELECT 1 FROM review WHERE Kind='action'"))
        items = chatlog.read(self.s, t)['items']
        self.assertFalse([i for i in items if i['kind'] == 'turn' or i.get('status') == 'pending'])
        self.assertEqual(items[-1]['skill'], 'vendor-bill')               # ...at the foot
        # ...and read once: the next pass asks nothing
        self.assertEqual(skill_learn.run(self.s, llm=brain), []); self.assertEqual(len(brain.asked), 1)

    def test_a_new_repeatable_job_is_saved_as_a_new_skill(self):
        e = self.before(); t = self.worked(title='Customer wants our W-9')
        brain = Brain({'skill': 'send-w9', 'text': W9, 'why': 'asked monthly', 'like': [e]})
        got = skill_learn.run(self.s, llm=brain)
        self.assertIn(f'#{e} Vendor asked for our W-9', brain.asked[0])           # ...his earlier finished tasks, as facts
        self.assertEqual([(g['skill'], g['new']) for g in got], [('send-w9', True)])
        self.assertIn('signed W-9', skills.read('send-w9'))
        [x] = self.lines(t)
        self.assertEqual(x['text'], 'Saved a new skill send-w9'); self.assertIsNone(x['was'])

    def test_a_new_skill_never_lands_on_one_he_has_switched_off_or_another_profiles(self):
        skills.write('send-w9', W9); skills.set_on('send-w9', False)
        e = self.before(); self.worked(title='Customer wants our W-9')
        [g] = skill_learn.run(self.s, llm=Brain({'skill': 'send-w9', 'text': W9.replace('two lines', 'three lines'), 'like': [e]}))
        self.assertEqual((g['skill'], g['new']), ('send-w9-2', True))
        self.assertIn('two lines', skills.read('send-w9'))

    def test_one_chat_is_never_a_new_skill(self):
        # ...the owner, 2026-12-04: "not every chat has to be turned into a skill. Only ones that are there multiple times" - a new skill
        # naming no earlier task of its kind, or one that is not his finished task, writes nothing
        t = self.worked(title='Review a vendor export script')
        open_one = self.s.create_task({'Title': 'Another export script', 'Status': 'open'}, 'owner')
        for like in ([], [open_one], [t], [99999]):
            self.assertEqual(skill_learn.run(self.s, llm=Brain({'skill': 'review-export', 'text': W9, 'like': like})), [])
            self.s.set_setting(skill_learn.AFTER, '0', 'test')
        self.assertEqual(skills.list_all(), []); self.assertEqual(self.lines(t), [])

    def test_nothing_to_learn_asks_no_model(self):
        self.worked(agent=False, corrected=False)                 # ...no agent work on it: the stored facts say there is nothing
        brain = Brain({})
        self.assertEqual(skill_learn.run(self.s, llm=brain), []); self.assertEqual(brain.asked, [])

    def test_the_model_saying_nothing_writes_nothing(self):
        t = self.worked(tag=None)
        self.assertEqual(skill_learn.run(self.s, llm=Brain({})), [])
        self.assertEqual(skills.list_all(), []); self.assertEqual(self.lines(t), [])

    def test_a_task_opened_again_is_not_read_until_it_closes(self):
        t = self.worked()
        self.s.update_task(t, {'Status': 'open'}, 'owner')
        brain = Brain({'skill': 'send-w9', 'text': W9})
        self.assertEqual(skill_learn.run(self.s, llm=brain), []); self.assertEqual(brain.asked, [])

    def test_undo_puts_the_old_words_back(self):
        skills.write('vendor-bill', BILL)
        t = self.worked(tag='vendor-bill')
        [g] = skill_learn.run(self.s, llm=Brain({'skill': 'vendor-bill', 'text': BILL_NOW}))
        self.assertEqual(skill_learn.undo(self.s, t, g['key']), {'ok': True})
        self.assertEqual(skills.read('vendor-bill'), BILL)
        [x] = self.lines(t)
        self.assertTrue(x['undone']); self.assertEqual(x['text'], 'Put back the skill vendor-bill as it was')
        self.assertEqual(skill_learn.undo(self.s, t, g['key']), {'ok': True, 'already': True})      # ...a second press does nothing
        self.assertEqual(skills.read('vendor-bill'), BILL)

    def test_undo_removes_a_new_skill(self):
        t = self.worked(title='Customer wants our W-9')
        [g] = skill_learn.run(self.s, llm=Brain({'skill': 'send-w9', 'text': W9, 'like': [self.before()]}))
        self.assertTrue(skill_learn.undo(self.s, t, g['key'])['ok'])
        self.assertIsNone(skills.read('send-w9'))
        self.assertIn('send-w9', [d['slug'] for d in skills.recently_deleted()])    # ...recoverable, like any delete

    def test_undo_never_throws_away_his_own_edit_made_since(self):
        skills.write('vendor-bill', BILL)
        t = self.worked(tag='vendor-bill')
        [g] = skill_learn.run(self.s, llm=Brain({'skill': 'vendor-bill', 'text': BILL_NOW}))
        mine = BILL_NOW.replace('first name only', 'first name, always')
        skills.write('vendor-bill', mine)
        r = skill_learn.undo(self.s, t, g['key'])
        self.assertFalse(r['ok']); self.assertIn('changed since', r['why'])
        self.assertIn('first name, always', skills.read('vendor-bill'))

    def test_it_runs_on_the_memorys_clock(self):
        e = self.before(); self.worked(title='Customer wants our W-9')
        brain = Brain({'skill': 'send-w9', 'text': W9, 'like': [e]})
        from unittest import mock
        with mock.patch('taskuary.llm.build_llm', return_value=brain), mock.patch.object(learning, 'reflect', return_value=False):
            learning.reflect_if_due(self.s)
        self.assertIsNotNone(skills.read('send-w9'))


if __name__ == '__main__':
    unittest.main()
