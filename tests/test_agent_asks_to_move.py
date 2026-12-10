"""Work in another repository is a question, not "nothing to do".

A coding agent was started in the wrong repository. It searched, found the job was not there, and closed the task
"Nothing to do. It's handled" - "not a <repo> problem, it has to be diagnosed in the repo that runs that job". The work was
real; only its place was wrong (the owner, 2026-10-27: "coding agent should be able to at least ask can I change repos").

Pinned here: an ending that says the work lives
elsewhere is read by the report's model as `elsewhere` - never done, never a reply - and leaves the task open, held on where
the code is, so the row's own Change where the code is moves it and starts the agent there.
"""
import json, unittest
from unittest import mock

from taskuary import funnel, selfclose, wrapup
from taskuary.store import MemoryStore

MOVE = {'determination': 'the nightly export job is not in this repository', 'actions': 'nothing changed',
        'summary': 'The export job lives in northwind/portal, not here.', 'outcome': 'elsewhere', 'elsewhere': 'northwind/portal'}


def coding_task(s, sender='erin@northwind.example', repo='northwind/ledger'):
    tid = s.create_task({'Title': 'Nightly export failed', 'Kind': 'coding', 'Status': 'in_progress', 'Tags': f'repo:{repo}'}, 't')
    mid = s.add_message({'TaskId': tid, 'ExternalId': 'x1', 'Channel': 'email', 'Subject': 'Nightly export failed',
                         'FromEmail': sender, 'FromName': 'Erin Blake', 'SentAt': '2026-10-27 08:00:00',
                         'BodyText': 'The nightly export failed again - can you look?', 'Status': 'routed', 'SenderClass': 'person'})
    return tid, mid


def tags(s, tid): return str(s.get_task(tid).get('Tags') or '')


class FinishAsksTests(unittest.TestCase):


    def test_the_owners_mark_done_still_closes(self):
        s = MemoryStore(); tid, _ = coding_task(s, sender='alerts@vendor.example')
        with mock.patch('taskuary.responder.draft_for_review', return_value='x'):
            wrapup.finish(s, tid, MOVE, None, 'owner', owner_done=True, no_reply=True)
        self.assertEqual(s.get_task(tid)['Status'], 'done')
        self.assertFalse(funnel.held_for_repo(s.get_task(tid)))

    def test_choosing_the_code_answers_it(self):
        s = MemoryStore(); tid, _ = coding_task(s)
        wrapup.finish(s, tid, MOVE, None, 'coding')
        s.tag_task(tid, funnel.HELD_REPO, False, 'owner')          # what set_task_repo and a session's start do
        self.assertFalse(funnel.held_for_repo(s.get_task(tid)))



class SelfCloseTests(unittest.TestCase):

    def test_a_real_done_says_finished_and_leaves_the_close_to_the_owner(self):
        s = MemoryStore(); tid, _ = coding_task(s)
        selfclose.forget(tid)
        def wrap(store, t, **kw):
            assert kw['close'] is False; return {'wrap': 'done', 'drafting': False}
        with mock.patch('taskuary.wrapup.wrap', side_effect=wrap):
            out = selfclose.declare(s, tid, 'fixed the export', 'coding')
        self.assertTrue(out['ended']); self.assertFalse(out['closed']); self.assertNotIn(s.get_task(tid)['Status'], ('done', 'dropped'))
        self.assertTrue(any(c['Body'].startswith(selfclose.DONE_SAID + 'fixed the export') for c in s.list_comments(tid)))
        selfclose.forget(tid)


class SeedTrimTests(unittest.TestCase):
    """A worst-case seed over SEED_CEILING, and the trim's ' RULES (' never matched the blank line paragraphs() puts there: the
    prompt lost its END instead of the ask."""
    def test_an_over_ceiling_seed_cuts_the_ask_and_keeps_its_end_and_the_true_size(self):
        from taskuary import terminal
        s = MemoryStore(); s.upsert_agent('coding', 'coding', 'cli', json.dumps({'cmd': 'claude'}))
        tid = s.create_task({'Title': 'long ask', 'Kind': 'coding'}, 'o')
        s.add_message({'TaskId': tid, 'Channel': 'email', 'ExternalId': 'b1', 'FromName': 'Erin', 'FromEmail': 'erin@northwind.example',
                       'Subject': 'Importer', 'SentAt': '2026-10-27 08:00:00', 'BodyText': 'z' * 200000})
        with mock.patch('taskuary.origin.of_task', new=lambda *a, **k: ('owner', 'test')), mock.patch.object(terminal, 'SEED_CEILING', 20000):
            seed = terminal.seed_text(s, tid)
        self.assertLessEqual(len(seed), 20000)
        self.assertNotIn('prompt truncated', seed)
        self.assertIn('of 200,000 characters', seed)
        self.assertIn(selfclose.ONE_SENTENCE, seed)                 # the end: its tools and its one sentence, whole


if __name__ == '__main__': unittest.main()
