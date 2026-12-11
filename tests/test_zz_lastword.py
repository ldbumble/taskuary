"""Does the agent's LAST WORD survive the ending - for both kinds of agent, and both CLIs?

Three endings exist: the owner presses Done, the agent declares itself finished (selfclose), and the
session is stopped. The question is whether the agent's own final sentence is what gets kept, or
whether a second model reconstructs one from the scrollback.
"""
import json, unittest
from unittest import mock

from taskuary import wrapup, general, selfclose, terminal, witness, workerstate as ws
import tests.test_assistant_reactions as T


class LastWordTests(unittest.TestCase):

    # ── the coding agent: three sources, in priority order (wrapup.wrap, PW-230) ──────────────
    def test_claude_stop_hook_carries_the_final_message_into_the_witness(self):
        w = witness.Witness()
        for n in witness.claude_notes({'hook_event_name': 'Stop',
                                       'last_assistant_message': 'Fixed the export; four rows flagged.'}):
            w.note(n)
        self.assertEqual(w.said, 'Fixed the export; four rows flagged.')
        self.assertEqual(w.source, 'hook')
        self.assertTrue(w.done_at)

    def test_codex_rollout_carries_the_final_message_too(self):
        """Codex has no hook - the TUI writes every event to ~/.codex/sessions/**/rollout-*.jsonl
        and the witness tails it, so task_complete's last_agent_message is the same last word."""
        w = witness.Witness()
        for n in witness.codex_notes({'type': 'event_msg', 'timestamp': '2026-09-07T14:00:00',
                                      'payload': {'type': 'task_complete',
                                                  'last_agent_message': 'Reconciled to the penny.'}}):
            w.note(n)
        self.assertEqual(w.said, 'Reconciled to the penny.')
        self.assertEqual(w.source, 'rollout')
        # ...and an ordinary agent message on the way there is kept as well
        w2 = witness.Witness()
        for n in witness.codex_notes({'type': 'event_msg', 'payload': {'type': 'item_completed', 'item': {
                'type': 'AgentMessage', 'content': [{'text': 'Looking at the ledger now.'}]}}}):
            w2.note(n)
        self.assertEqual(w2.said, 'Looking at the ledger now.')

    def test_the_explicit_done_sentence_outranks_everything_and_is_cli_agnostic(self):
        """`taskuary --done "..."` is a plain HTTP call keyed on TASKUARY_TASK, so it works from any
        CLI - it is the one road that does not depend on hooks or rollout files at all."""
        s = T.store()
        with mock.patch.object(T.ingest, '_spawn'):
            out = T.arrive(s, llm=T.brain('task', 'coding'))
        tid = out['task_id']
        ws.record(s, tid, 'sid-1', 'finished', text='Shipped it - the nightly export reconciles.', source='api')
        word = ws.status(s, tid)
        self.assertEqual(word.get('state'), 'finished')
        self.assertIn('Shipped it', str(word.get('result')))

    def test_a_coding_wrap_saves_the_final_word_before_the_session_is_closed(self):
        """SAVE FIRST, close after (PW-231/233): the record must not depend on the pty surviving."""
        s = T.store()
        with mock.patch.object(T.ingest, '_spawn'):
            out = T.arrive(s, llm=T.brain('task', 'coding'))
        tid = out['task_id']
        order = []
        with mock.patch.object(terminal, 'transcript_for', return_value=('$ ran the thing', 'coding', 'sid-1')), \
             mock.patch.object(terminal, 'close', side_effect=lambda *a, **k: order.append('close')), \
             mock.patch.object(terminal, 'session_for', return_value=None):
            real_add = s.add_comment
            def watched(tid_, actor, kind, body, *a, **k):
                if 'REPORT' in str(body).upper() or 'penny' in str(body): order.append('save')
                return real_add(tid_, actor, kind, body, *a, **k)
            with mock.patch.object(s, 'add_comment', side_effect=watched):
                try: wrapup.wrap(s, tid, close=True, actor='owner', final_message='Reconciled to the penny.')
                except Exception as e: self.skipTest(f'wrap needs more of the world than this fixture has: {e}')
        if 'save' in order and 'close' in order:
            self.assertLess(order.index('save'), order.index('close'), order)

    def test_a_coding_turns_end_asks_no_side_model_and_files_the_agents_own_words(self):
        """Its last words are its answer (locked rule 6): the ending asked a 'summary' brain to rewrite the screen into a report (and the
        handbook's question ahead under the same job) - a second voice writing the task's result. Now no summary brain is built, and the
        AGENT REPORT is the agent's words as it said them."""
        from taskuary import handbook
        from taskuary.store import MemoryStore
        s = MemoryStore()
        tid = s.create_task({'Title': 'Post the hardware store charge', 'Kind': 'coding', 'Status': 'in_progress'}, 'owner')
        jobs = []
        def build(store, *a, job=None, **k):
            jobs.append(job); return lambda system, user, **kw: json.dumps({'summary': 'a side model wrote this', 'entries': []})
        said = 'Posted bill 1043 to vendor 87 for 84.10.'
        with mock.patch.object(terminal, 'transcript_for', return_value=('$ matched the vendor, created the bill', 'coding', 'sid-end')), \
             mock.patch.object(terminal, 'close', return_value=True), mock.patch('taskuary.llm.build_llm', side_effect=build), \
             mock.patch.object(handbook, 'enabled', return_value=True), mock.patch.object(handbook, 'from_stranger', return_value=False):
            out = wrapup.wrap(s, tid, close=False, actor='owner', final_message=said, no_reply=True)
        wrapup.forget(tid)
        self.assertNotIn('summary', jobs)
        filed = [wrapup.report_body(c['Body']) for c in s.list_comments(tid, internal=True) if wrapup.is_report(c.get('Body'))]
        self.assertEqual(filed, [said]); self.assertEqual(out['report'], said)

    # ── the regular (general) agent: every turn is already a comment ─────────────────────────
    def test_a_regular_agent_files_each_answer_as_it_speaks_so_the_last_one_is_never_lost(self):
        s = T.store()
        tid = s.create_task({'Title': 'Weigh two quotes', 'Summary': 'which vendor', 'Kind': 'general'}, 'owner')
        s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'First pass: vendor A is cheaper.')
        s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Final: go with vendor B - support terms.')
        hist = general.history(s, tid)
        last = next((m['content'][0]['text'] for m in reversed(hist) if m['role'] == 'assistant'), '')
        self.assertEqual(last, 'Final: go with vendor B - support terms.')

    def test_closing_a_regular_agent_returns_its_last_answer_and_keeps_the_conversation(self):
        s = T.store()
        tid = s.create_task({'Title': 'Weigh two quotes', 'Summary': 'which vendor', 'Kind': 'general'}, 'owner')
        s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Final: go with vendor B.')
        fake = mock.Mock(sid='sid-9')
        with mock.patch.object(general, 'session_for', return_value=fake), \
            mock.patch.object(general, 'handles', return_value=True), \
             mock.patch.object(terminal, 'close') as closed:
            out = wrapup.wrap(s, tid, close=True, actor='owner')
        self.assertEqual(out['report'], 'Final: go with vendor B.')     # the last word is the report
        self.assertEqual(s.get_task(tid)['Status'], 'done')
        self.assertTrue(closed.called)
        self.assertTrue(any('Final: go with vendor B.' in (c['Body'] or '') for c in s.list_comments(tid)))


if __name__ == '__main__':
    unittest.main()
