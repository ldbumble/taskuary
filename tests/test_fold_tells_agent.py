"""Folding a task into another hands what came over to the survivor's agent as ONE new turn (the owner, 2026-11-09).

The shape: two tasks for one job, each worked by an agent. The owner folds A into B. A's mail moved and its ask was appended, but B's
agent was never told - it kept answering as if A did not exist. Now B's agent gets one turn naming the folded task, with A's mail and A's
agent result (its summary, its draft) as plain text - never A's transcript - and A's draft is dropped, so no Send stands on a dropped task.
"""
import json, os, tempfile, unittest
from unittest import mock

os.environ.setdefault('TASKUARY_HOME', tempfile.mkdtemp())
from taskuary import general, ingest, reshape, turnend
from taskuary.store import MemoryStore, task_ref


def worked(s, title, said, answer=None):
    "A general task its assistant worked and stopped: the owner's line and its answer."
    tid = s.create_task({'Title': title, 'Kind': 'general', 'Summary': title}, 'owner')
    s.add_comment(tid, 'owner', general.USER_TYPE, said)
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, answer or f'TRANSCRIPT-OF-{title}: I opened the export and walked through it step by step.')
    return tid


class FoldTellsAgentTests(unittest.TestCase):
    def setUp(self):
        self.s = s = MemoryStore()
        s.set_setting('owner_email', 'alex@northwind.example', 't')
        self.b = worked(s, 'Payworth export for Erin', 'Find why the Payworth export is short.')
        self.a = worked(s, 'Payworth export, again', 'Look at the export Erin sent.',
                        'Found the export drops rows with a blank cost center. Say whether to backfill.')
        self.mid = s.add_message({'TaskId': self.a, 'Channel': 'email', 'Subject': 'export short', 'FromName': 'Erin Blake',
                                  'FromEmail': 'erin@northwind.example', 'BodyText': 'The March export is missing 14 rows.', 'SentAt': '2026-11-08 09:00'})
        self.rid = s.add_review({'TaskId': self.a, 'Kind': 'draft', 'Status': 'pending', 'DraftText': 'Hi Erin - the blank cost centers drop out.'})

    def folded(self, room=True):
        "The fold, its survivor's agent woken by the one road (general.to_agent): (merge's answer, each turn the agent was handed: (words, keywords))."
        from tests.waiting import until
        from types import SimpleNamespace
        turns = []; ses = SimpleNamespace(send_prompt=lambda text, **k: turns.append((text, k)))
        with mock.patch.object(general, 'start_session', return_value=ses), mock.patch.object(ingest, 'has_room', return_value=room), \
             mock.patch.object(general, 'provider_options', return_value=[{'pick': 'cli:claude', 'type': 'cli'}]):
            out = reshape.merge_tasks(self.s, self.a, self.b)
            if room: self.assertTrue(until(lambda: turns and not turnend.starting(self.s, self.b), 5))
        return out, turns, ses

    def test_a_stopped_agent_gets_one_turn_with_the_fold(self):
        out, turns, _ = self.folded()
        self.assertTrue(out['agent_told'])
        self.assertEqual(len(turns), 1)                                                                 # one turn for the whole fold
        turn, kw = turns[0]
        self.assertTrue(kw.get('brief') and kw.get('as_owner') is False, "Taskuary's brief, drawn in the chat - never his words")
        self.assertTrue(turn.startswith(f'{general.FOLD_HEAD}{task_ref(self.a)}: Payworth export, again'))
        self.assertIn('The March export is missing 14 rows.', turn)                                    # the moved mail, in its sender's words
        self.assertIn(f'From {task_ref(self.a)} (folded in): its agent last said - Found the export drops rows', turn)
        self.assertIn('Now waiting for your input', turn)          # ...where it stood, as every surface says it (taskstate.standing)
        self.assertIn('Hi Erin - the blank cost centers drop out.', turn)                              # its draft, as text
        self.assertNotIn('TRANSCRIPT-OF-Payworth export, again', turn)                                                     # never A's transcript
        self.assertNotIn('TRANSCRIPT-OF-Payworth export, again', ' '.join(c['Body'] for c in self.s.list_comments(self.b, internal=True)))
        self.assertEqual(self.s.get_message(self.mid)['TaskId'], self.b)
        self.assertEqual(self.s.get_review(self.rid)['Status'], 'superseded')                          # no Send left on a dropped task

    def test_the_chat_draws_the_fold_as_an_input_with_the_mail_it_brought(self):
        self.s._exec("UPDATE comment SET CreatedAt='2026-11-08 08:00:00' WHERE TaskId=?", (self.b,))  # B's last turn, before the fold
        _out, turns, _ = self.folded()
        self.s.add_comment(self.b, general.BRIEF_ACTOR, general.USER_TYPE, turns[0][0])               # the turn, as send_prompt files a brief
        fold = [m for m in general.shown_history(self.s, self.b) if m.get('fold')]
        self.assertEqual(len(fold), 1)
        self.assertEqual(fold[0]['fold'], f'Folded in {task_ref(self.a)}: Payworth export, again')
        self.assertEqual([x['who'] for x in fold[0]['mail']], ['Erin Blake'])

    def test_a_full_house_queues_the_fold_turn_and_a_free_slot_runs_it(self):
        # ...it waits its turn and runs when a slot frees (the owner, 2026-11-10: "job of agent is to be helpful and do as much as possible")
        from taskuary import blackboard
        from tests.waiting import until
        out, turns, ses = self.folded(room=False)
        q = self.s.get_dispatch(self.b)
        self.assertEqual((out['agent_told'], turns, q['Turn']), (True, [], general.TURN_OWED))
        self.assertTrue(q['Brief'].startswith(f'{general.FOLD_HEAD}{task_ref(self.a)}'))
        with mock.patch.object(general, 'start_session', return_value=ses):
            blackboard.drain(self.s)
            self.assertTrue(until(lambda: turns and not turnend.starting(self.s, self.b), 5))
        self.assertTrue(turns[0][0].startswith(general.FOLD_HEAD) and turns[0][1].get('brief')); self.assertIsNone(self.s.get_dispatch(self.b))

    def test_a_held_draft_is_dropped_too(self):
        self.s._exec("UPDATE review SET Status='held' WHERE ReviewId=?", (self.rid,))
        self.folded()
        self.assertEqual(self.s.get_review(self.rid)['Status'], 'superseded')


    def test_no_agent_conversation_starts_nothing(self):
        c = self.s.create_task({'Title': 'fresh', 'Kind': 'general'}, 'owner')
        with mock.patch('taskuary.ingest._spawn') as spawn: out = reshape.merge_tasks(self.s, self.a, c)
        self.assertFalse(out['agent_told']); spawn.assert_not_called()


if __name__ == '__main__': unittest.main()
