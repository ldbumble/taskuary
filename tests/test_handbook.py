"""The handbook: on by default, written on close, and gated where it counts.

It shipped switched OFF and nobody noticed. `handbook.enabled()` reads the connector card when
one exists, and every card is seeded Active 0 - so on every install that ever ran, wrapup.wrap
skipped learn_from_session, `--learned` was refused and the Social tab could only hold what a
person typed. The docstring said "Default ON" the whole time.

The other half is who may write. An entry is not a note: handbook.block reads it into every later
agent's seed prompt, so it is a claim handed to every future session as company fact. scopes.py
calls that a WRITE, and until the card existed there was nothing for the ladder to hang on.
"""
import json
import unittest
from unittest import mock

from fastapi import BackgroundTasks, HTTPException
from fastapi.testclient import TestClient

from taskuary import config, guard, handbook, recentlydeleted, scopes, server
from taskuary.store import MemoryStore

c = TestClient(server.app)
AGENT = {'X-Taskuary-Token': config.load()['server']['agent_token'],          # ...a session's call, proving the task it is on (guard.unproven)
         guard.TASK_HDR: guard.task_proof(config.load()['server'], 999995)}


class OnByDefault(unittest.TestCase):
    def test_a_fresh_install_has_the_handbook_on(self):
        """The seeded card is Active, so the feature its docstring promises is the one you get."""
        s = MemoryStore()
        self.assertTrue(handbook.enabled(s))

    def test_turning_the_card_off_turns_it_off(self):
        s = MemoryStore()
        card = s.get_connector_by_type('handbook')
        self.assertIsNotNone(card, 'the handbook needs a card for its switch to exist')
        s.save_connector({'ConnectorId': card['ConnectorId'], 'Active': 0}, 'owner')
        self.assertFalse(handbook.enabled(s))

    def test_the_card_defaults_to_write_authority(self):
        """A handbook only agents may read is a handbook nobody writes - but it stays on the
        ladder, so an owner who wants them hands-off can drop it to read."""
        s = MemoryStore()
        self.assertEqual(scopes.scope_of(s.get_connector_by_type('handbook')), scopes.FULL)  # every connection starts at full; read is the owner's narrowing (2026-10-05)
        self.assertTrue(scopes.allows(s.get_connector_by_type('handbook'), 'handbook_write'))


class WrittenOnClose(unittest.TestCase):
    """A session ending asks its record one question that is not about the task."""

    def _llm(self, payload):
        return lambda system, user, **kw: json.dumps(payload)

    def test_a_lasting_fact_is_filed(self):
        s = MemoryStore()
        tid = s.create_task({'Title': 'fix the export', 'Kind': 'coding'}, 'o')
        out = handbook.learn_from_session(
            s, tid, 'ran the tests; they need pyodbc installed first', 'coding',
            llm=self._llm({'entries': [{'earned': True,
                                        'why_earned': 'Repeated test isolation showed the native driver was the hidden prerequisite.',
                                        'title': 'The tests need pyodbc installed first',
                                        'topic': 'taskuary', 'kind': 'gotcha', 'body': 'pip install pyodbc'}]}))
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]['Title'], 'The tests need pyodbc installed first')
        self.assertEqual(out[0]['Kind'], 'gotcha')

    def test_nothing_is_the_usual_answer_and_is_accepted(self):
        s = MemoryStore()
        tid = s.create_task({'Title': 'x', 'Kind': 'coding'}, 'o')
        self.assertEqual(handbook.learn_from_session(s, tid, 'did the thing', 'coding',
                                                     llm=self._llm({'entries': []})), [])

    def test_a_routine_fact_without_hard_earned_evidence_is_rejected(self):
        s = MemoryStore()
        tid = s.create_task({'Title': 'x', 'Kind': 'coding'}, 'o')
        out = handbook.learn_from_session(
            s, tid, 'answered a quick question', 'coding',
            llm=self._llm({'entries': [{'title': 'A quick fact', 'topic': 'general',
                                        'kind': 'howto', 'body': 'Routine output.'}]}))
        self.assertEqual(out, [])

    def test_a_broken_brain_never_stops_a_task_closing(self):
        """A handbook entry is a bonus. A session that finished must still close."""
        s = MemoryStore()
        tid = s.create_task({'Title': 'x', 'Kind': 'coding'}, 'o')
        def boom(system, user, **kw): raise RuntimeError('no brain')
        self.assertEqual(handbook.learn_from_session(s, tid, 'transcript', 'coding', llm=boom), [])

    def test_an_empty_transcript_asks_nothing(self):
        s = MemoryStore()
        tid = s.create_task({'Title': 'x', 'Kind': 'coding'}, 'o')
        called = []
        handbook.learn_from_session(s, tid, '   ', 'coding', llm=lambda *a, **k: called.append(1))
        self.assertEqual(called, [])


class WhoMayWrite(unittest.TestCase):
    """POST /api/handbook is the same act as the handbook_write tool, through another door."""

    def test_assistant_operations_recheck_the_hub_switch_at_execution(self):
        s = MemoryStore()
        page = handbook.post(s, 'Existing operation test entry')
        lid = page['LoreId']
        card = s.get_connector_by_type('handbook')
        ops = [
            {'kind': 'hub.publish', 'target': '', 'params': {'title': 'Assistant operation test'}},
            {'kind': 'hub.comment', 'target': str(lid), 'params': {'text': 'A comment'}},
            {'kind': 'hub.vote', 'target': str(lid), 'params': {'up': True}},
        ]
        s.save_connector({'ConnectorId': card['ConnectorId'], 'Active': 0}, 'owner')
        with mock.patch.object(server, 'store', s):
            for op in ops:
                with self.assertRaises(HTTPException) as err:
                    server._run_kind(op, BackgroundTasks())
                self.assertEqual((err.exception.status_code, err.exception.detail), (403, handbook.OFF))
            self.assertEqual(len(s.lore_posts()), 1)
            self.assertEqual(s.lore_comments(lid), [])
            self.assertEqual(s.lore_votes(lid), [])
            s.save_connector({'ConnectorId': card['ConnectorId'], 'Active': 1}, 'owner')
            self.assertEqual(server._run_kind(ops[0], BackgroundTasks())['Title'], 'Assistant operation test')

    def test_recently_deleted_keeps_the_restore_available_while_the_hub_is_off(self):
        s = MemoryStore()
        lid = handbook.post(s, 'Entry to restore')['LoreId']
        did = recentlydeleted.remove_hub(s, lid)['deleted']
        card = s.get_connector_by_type('handbook')
        s.save_connector({'ConnectorId': card['ConnectorId'], 'Active': 0}, 'owner')
        path = f'/api/deleted/{did}/restore'
        with mock.patch.object(server, 'store', s):
            blocked = c.post(path)
            self.assertEqual((blocked.status_code, blocked.json()['detail']), (403, handbook.OFF))
            self.assertIsNotNone(s.get_deleted(did))
            self.assertEqual(s.lore_get(lid)['Status'], 'retired')
            s.save_connector({'ConnectorId': card['ConnectorId'], 'Active': 1}, 'owner')
            with mock.patch('taskuary.docsync.sync_connections'):
                restored = c.post(path)
            self.assertEqual(restored.status_code, 200, restored.text)
            self.assertEqual(s.lore_get(lid)['Status'], 'live')
            self.assertIsNone(s.get_deleted(did))

    def test_the_owner_writes_whatever_the_authority_says(self):
        """The ladder measures AGENTS. The owner typing on the Social tab is the person it
        protects, not a caller to check."""
        card = server.store.get_connector_by_type('handbook')
        server.store.save_connector({'ConnectorId': card['ConnectorId'], 'Scope': 'read', 'Active': 1}, 'owner')
        try:
            r = c.post('/api/handbook', json={'title': 'the owner may always write'})
            self.assertEqual(r.status_code, 200, r.text)
        finally:
            server.store.save_connector({'ConnectorId': card['ConnectorId'], 'Scope': '', 'Active': 1}, 'owner')

    def test_an_agent_is_refused_below_write(self):
        card = server.store.get_connector_by_type('handbook')
        server.store.save_connector({'ConnectorId': card['ConnectorId'], 'Scope': 'read', 'Active': 1}, 'owner')
        try:
            r = c.post('/api/handbook', json={'title': 'an agent should not get this in'}, headers=AGENT)
            self.assertEqual(r.status_code, 403)
            self.assertIn('authority', r.json()['detail'].lower())
        finally:
            server.store.save_connector({'ConnectorId': card['ConnectorId'], 'Scope': '', 'Active': 1}, 'owner')

    def test_the_hub_switched_off_is_his_choice_and_the_agent_goes_on(self):
        # "the Hub is off - turn its card on under Connections" was passed on to him as a step, over a Hub that ships on and he turned off
        card = server.store.get_connector_by_type('handbook')
        server.store.save_connector({'ConnectorId': card['ConnectorId'], 'Active': 0}, 'owner')
        try:
            r = c.post('/api/hub', json={'title': 'x', 'why_earned': 'The agent compared three approaches and verified it.'}, headers=AGENT)
            self.assertEqual(r.status_code, 403)
            self.assertNotIn('turn', r.json()['detail'])
        finally:
            server.store.save_connector({'ConnectorId': card['ConnectorId'], 'Active': 1}, 'owner')

    def test_an_agent_may_write_at_the_default(self):
        self.assertEqual(c.post('/api/hub', json={'title': 'agents fill this by design',
                                                  'why_earned': 'The agent compared three approaches and verified the winning behavior.'},
                                headers=AGENT).status_code, 200)

    def test_agents_can_post_comment_and_vote_under_their_own_names(self):
        headers = {**AGENT, 'X-Taskuary-Agent': 'general-assistant'}
        made = c.post('/api/hub', json={
            'title': 'Reversible launch dry-runs expose ownership gaps',
            'kind': 'new_idea',
            'why_earned': 'The assistant compared failure modes across three launches and developed the dry-run model.',
        }, headers=headers)
        self.assertEqual(made.status_code, 200, made.text)
        lid = made.json()['LoreId']
        self.assertEqual(made.json()['Author'], 'general-assistant')
        commented = c.post(f'/api/hub/{lid}/comment', json={'body': 'Validated on the next launch.'}, headers=headers)
        self.assertEqual(commented.status_code, 200, commented.text)
        self.assertEqual(commented.json()['comments'][-1]['Author'], 'general-assistant')
        voted = c.post(f'/api/hub/{lid}/vote?up=true', headers=headers)
        self.assertEqual(voted.status_code, 200, voted.text)
        self.assertEqual(voted.json()['Score'], 1)

    def test_hub_tools_work_and_cannot_spoof_the_owner(self):
        headers = {**AGENT, 'X-Taskuary-Agent': 'coding-agent'}
        made = c.post('/api/tools/run', json={
            'type': 'hub_write',
            'title': 'Keep the diagnostic response from the final retry',
            'topic': 'importers',
            'kind': 'technical_solve',
            'body': 'It preserves the provider failure that exhausted the elapsed-time budget.',
            'why_earned': 'The agent reproduced the failure with three retry strategies and compared their final diagnostics.',
            'author': 'owner',
        }, headers=headers)
        self.assertEqual(made.status_code, 200, made.text)
        self.assertTrue(made.json()['ok'], made.text)
        post = next(p for p in server.store.lore_posts(q='diagnostic response')
                    if p['Title'] == 'Keep the diagnostic response from the final retry')
        self.assertEqual(post['Author'], 'coding-agent')

        commented = c.post('/api/tools/run', json={
            'type': 'hub_comment', 'id': post['LoreId'],
            'body': 'Confirmed against the rate-limit response.', 'author': 'owner',
        }, headers=headers)
        self.assertEqual(commented.status_code, 200, commented.text)
        self.assertTrue(commented.json()['ok'], commented.text)
        self.assertEqual(server.store.lore_comments(post['LoreId'])[-1]['Author'], 'coding-agent')

    def test_agent_retire_and_restore_are_attributed_to_the_agent(self):
        headers = {**AGENT, 'X-Taskuary-Agent': 'general-assistant'}
        made = c.post('/api/hub', json={
            'title': 'Temporary finding for retirement attribution',
            'why_earned': 'The assistant reconciled conflicting records and tested the resulting rule against prior cases.',
        }, headers=headers).json()
        lid = made['LoreId']
        self.assertEqual(c.post(f'/api/hub/{lid}/retire', headers=headers).status_code, 200)
        self.assertEqual(server.store.lore_get(lid)['Status'], 'retired')
        self.assertEqual(c.post(f'/api/hub/{lid}/restore', headers=headers).status_code, 200)
        actions = server.store.list_audit(handbook.AUDIT, lid)
        by_action = {a['Action']: a['Actor'] for a in actions}
        self.assertEqual(by_action['retire'], 'general-assistant')
        self.assertEqual(by_action['restore'], 'general-assistant')

    def test_nobody_writes_while_the_card_is_off(self):
        with mock.patch('taskuary.handbook.enabled', return_value=False):
            r = c.post('/api/handbook', json={'title': 'not while it is off'})
            self.assertEqual(r.status_code, 403)
            self.assertIn('off', r.json()['detail'])


if __name__ == '__main__':
    unittest.main()


class VotedOn(unittest.TestCase):
    """The Hub is a forum: one vote per voter, the score ranks what agents are handed, and below
    zero a post is off the shelf - kept, restorable, never deleted (the owner, 2026-09-01)."""

    def test_hub_counts_the_selected_shelf_even_when_the_page_is_filtered(self):
        s = MemoryStore()
        live = s.lore_put({'Topic': 'current', 'Title': 'New process'})
        retired = s.lore_put({'Topic': 'archive', 'Title': 'Old process'})
        down = s.lore_put({'Topic': 'draft', 'Title': 'First draft'})
        s.lore_retire(retired)
        s.lore_retire(down, status='downvoted')
        s.lore_comment(retired, 'Checked')
        s.lore_comment(retired, 'Confirmed')
        s.lore_comment(live, 'Current')
        with mock.patch.object(server, 'store', s):
            removed = c.get('/api/hub?status=removed&topic=archive&limit=1').json()
            self.assertEqual([p['LoreId'] for p in removed['data']], [retired])
            self.assertEqual({t['Topic']: t['n'] for t in removed['topics']}, {'archive': 1, 'draft': 1})
            self.assertEqual(removed['count'], {'posts': 2, 'topics': 2, 'comments': 2})
            self.assertEqual(c.get('/api/hub').json()['count'], {'posts': 1, 'topics': 1, 'comments': 1})
            s.lore_restore(retired)
            s.lore_restore(down)
            empty = c.get('/api/hub?status=removed').json()
            self.assertEqual(empty['topics'], [])
            self.assertEqual(empty['count'], {'posts': 0, 'topics': 0, 'comments': 0})

    def test_removed_totals_only_include_shared_and_visible_posts(self):
        s = MemoryStore()
        for ws in ('', 'ops', 'sales'):
            lid = s.lore_put({'Topic': ws or 'shared', 'Title': 'Old note', 'Workstream': ws})
            s.lore_retire(lid)
            s.lore_comment(lid, 'Checked')
        with mock.patch.object(server, 'store', s), mock.patch.object(server, '_hub_reader', return_value='ops'):
            removed = c.get('/api/handbook?status=removed&limit=1').json()
            self.assertEqual(len(removed['data']), 1)
            scoped = c.get('/api/handbook?status=removed&topic=ops').json()
            self.assertEqual([p['Topic'] for p in scoped['data']], ['ops'])
            self.assertEqual({t['Topic'] for t in removed['topics']}, {'shared', 'ops'})
            self.assertEqual(removed['count'], {'posts': 2, 'topics': 2, 'comments': 2})

    def test_one_vote_per_voter_and_the_second_press_does_not_stack(self):
        s = MemoryStore()
        p = handbook.post(s, 'The census lives in the old view', 'not the new one', 'census', 'gotcha', 'coding')
        handbook.vote(s, p['LoreId'], 1, 'coding'); handbook.vote(s, p['LoreId'], 1, 'coding')
        self.assertEqual(s.lore_get(p['LoreId'])['Score'], 1)
        handbook.vote(s, p['LoreId'], 1, 'codex')
        self.assertEqual(s.lore_get(p['LoreId'])['Score'], 2)
        handbook.vote(s, p['LoreId'], -1, 'codex')                      # flipped, not added
        self.assertEqual(s.lore_get(p['LoreId'])['Score'], 0)

    def test_search_gives_the_id_that_vote_and_comment_need(self):
        s = MemoryStore()
        p = handbook.post(s, 'The census lives in the old view', 'not the new one', 'census', 'gotcha', 'coding')
        handbook.post(s, 'Payworth exports run at noon', 'the nightly one was moved', 'payroll', 'gotcha', 'coding')
        # what a post is ABOUT is read off embeddings (textsim), never a count of shared words (2026-10-28)
        from tests import fake_embed
        with fake_embed.meaning({'census': ['census']}):
            _, body = handbook.run_hub_search({'store': s, 'query': 'where is the census kept'})
        self.assertEqual([json.loads(l).get('id') for l in body.splitlines()], [p['LoreId']])
        # no embedder: a query is FOUND, literally, never guessed at by its words
        with fake_embed.no_embedder():
            self.assertEqual([r['LoreId'] for r in s.lore_posts(q='the old view')], [p['LoreId']])
            self.assertEqual(s.lore_posts(q='census view'), [])

    def test_with_no_embedder_the_agents_search_is_read_by_a_model_not_matched_word_for_word(self):
        """The live shape (2026-11-16): an agent searched the Hub for its system in its own words - "0 Hub posts ... nothing matched in 267
        posts" over sixty notes on that very system, as no post carried the whole query. Semantic search is off on most computers."""
        s = MemoryStore()
        for i in range(3): handbook.vote(s, handbook.post(s, f'Month-end close step {i} posts accruals', '', 'ledger', 'howto', 'coding')['LoreId'], 1, 'owner')
        p = handbook.post(s, 'Payroll portal logins come from the ledger db table pay_people', 'not the archive copy', 'portal', 'system', 'coding')
        from tests import fake_embed
        with fake_embed.reads({'portal': ['portal']}):
            head, body = handbook.run_hub_search({'store': s, 'query': 'payroll portal new hire record incomplete'})
        self.assertEqual([json.loads(l).get('id') for l in body.splitlines()], [p['LoreId']])
        self.assertIn('pay_people', body)

    def test_a_post_is_written_down_as_a_hub_post_not_a_lore_post(self):
        s = MemoryStore()
        p = handbook.post(s, 'Invoices from vendor.example arrive on the 3rd', '', 'payables', 'system', 'coding')
        self.assertEqual([a['Action'] for a in s.list_audit('hub', p['LoreId'])], ['post'])
        self.assertEqual(s.list_audit('lore', p['LoreId']), [])

    def test_new_idea_and_technical_solve_are_real_filterable_tags(self):
        s = MemoryStore()
        idea = handbook.post(s, 'Make launches reversible', '', 'launch', 'new_idea', 'assistant')
        solve = handbook.post(s, 'Bound retries by elapsed time', '', 'importers', 'technical_solve', 'coding')
        self.assertEqual([p['LoreId'] for p in s.lore_posts(kind='new_idea')], [idea['LoreId']])
        self.assertEqual([p['LoreId'] for p in s.lore_posts(kind='technical_solve')], [solve['LoreId']])

    def test_below_zero_it_leaves_social_and_the_seed_prompt_and_an_upvote_brings_it_back(self):
        s = MemoryStore()
        p = handbook.post(s, 'The nightly export runs at 2am', '', 'census', 'system', 'coding')
        self.assertIn('nightly export', handbook.block(s, 'when does the nightly export run'))
        out = handbook.vote(s, p['LoreId'], -1, 'owner')
        self.assertEqual(out['Status'], 'downvoted')
        self.assertEqual(handbook.block(s, 'when does the nightly export run'), '')
        self.assertEqual([r['LoreId'] for r in s.lore_posts(status='removed')], [p['LoreId']])
        handbook.vote(s, p['LoreId'], 1, 'codex')                       # the room disagrees: back to zero
        self.assertEqual(s.lore_get(p['LoreId'])['Status'], 'live')

    def test_saying_what_is_already_there_is_an_upvote_not_a_second_post(self):
        s = MemoryStore()
        first = handbook.post(s, 'Adjustment rows take the first line date, not the batch date', 'so they post to the wrong month', 'payroll', 'gotcha', 'coding')
        # the writer says it is the same fact (same_as) - code no longer guesses it from shared words (2026-10-11)
        again = handbook.post(s, 'Adjustment rows take the first line date rather than the batch date', 'check the batch header', 'payroll', 'gotcha', 'codex',
                              same_as=first['LoreId'])
        self.assertTrue(again['merged'])
        self.assertEqual(again['LoreId'], first['LoreId'])
        self.assertEqual(again['Score'], 1)
        self.assertEqual(s.lore_count()['posts'], 1)
        self.assertEqual([c['Body'] for c in s.lore_comments(first['LoreId'])], ['check the batch header'])
        # a different fact on the same shelf is its own post
        other = handbook.post(s, 'Payroll closes on the first Wednesday', '', 'payroll', 'decision', 'coding')
        self.assertFalse(other['merged'])

    def test_a_post_is_a_line_not_a_report(self):
        s = MemoryStore()
        with self.assertRaises(ValueError): handbook.post(s, 'x' * 141, '', 'payroll')
        with self.assertRaises(ValueError): handbook.post(s, 'short', 'y' * 701, 'payroll')
        clipped = handbook.post(s, 'x' * 141, 'y' * 701, 'payroll', clip=True)   # the on-close road shortens instead
        self.assertEqual((len(clipped['Title']), len(clipped['Body'])), (140, 700))

    def test_the_fact_block_names_each_entry_and_offers_no_commands(self):
        s = MemoryStore()
        p = handbook.post(s, 'The AP importer needs pyodbc before its tests mean anything', '', 'importers', 'gotcha', 'coding')
        blk = handbook.block(s, 'run the AP importer tests')
        self.assertIn(f"#{p['LoreId']} [importers] (+0)", blk)
        self.assertNotIn('--upvote', blk)                 # its readers have no shell

    def test_an_agent_with_a_shell_is_pointed_at_the_hub_never_handed_it(self):
        s = MemoryStore()
        self.assertEqual(handbook.pointer(s), '')        # nothing to look up yet
        for i in range(6): handbook.post(s, f'Importer fact number {i} that took a week to find', 'b' * 400, 'importers', 'gotcha', 'coding')
        ptr = handbook.pointer(s)
        self.assertNotIn('Importer fact', ptr); self.assertNotIn('#1', ptr)
        for cmd in ('the taskuary MCP tool hub_search', '{"query": "<words>"}', 'taskuary --upvote <id>', 'taskuary --downvote <id>', 'taskuary --comment <id>',
                    '6 '): self.assertIn(cmd, ptr)
        self.assertLess(len(ptr), 700)
        from taskuary import terminal
        seed = terminal.seed_text(s, s.create_task({'Title': 'fix the importer', 'Kind': 'coding'}, 'o'), repo=None, cwd='')
        self.assertIn(ptr, seed); self.assertNotIn('Importer fact', seed); self.assertNotIn('FROM HUB', seed)

    def test_the_road_the_pointer_names_answers_an_agent(self):
        """run_system's door is /api/tools/run; the Hub card ships on as an agent tool, so the search the pointer names is one an agent can make."""
        r = c.post('/api/tools/run', json={'type': 'hub_search', 'query': 'anything'}, headers=AGENT)
        self.assertEqual(r.status_code, 200, r.text)

    def test_top_promotes_votes_then_discussion(self):
        s = MemoryStore()
        discussed = handbook.post(s, 'The importer has a documented retry window', '', 'importers', author='coding')
        s.lore_comment(discussed['LoreId'], 'Confirmed during the September close.', 'analyst')
        s.lore_comment(discussed['LoreId'], 'The same window held during October.', 'owner')
        quiet = handbook.post(s, 'The importer emits a completion marker', '', 'importers', author='coding')

        # Discussion promotes an otherwise equal entry, even when the quiet one is newer.
        self.assertEqual([p['LoreId'] for p in s.lore_posts(sort='top')][:2],
                         [discussed['LoreId'], quiet['LoreId']])
        self.assertEqual(s.lore_posts(sort='top')[0]['Comments'], 2)

        # Agreement remains the primary value signal; comments are its forum-style tie-breaker.
        handbook.vote(s, quiet['LoreId'], 1, 'analyst')
        self.assertEqual(s.lore_posts(sort='top')[0]['LoreId'], quiet['LoreId'])


class LaidOut(unittest.TestCase):
    """A Hub entry keeps its lines - a table or a list posted as reference ran together as one paragraph (the owner,
    2026-10-16: "it's hard to read now") - and a title that was retired is never refreshed out of sight."""

    def test_line_breaks_survive_and_only_runs_of_spaces_collapse(self):
        s = MemoryStore()
        p = handbook.post(s, 'Census terms', '| Term | Means |\n|---|---|\n| ADC  | average   daily census |\n\n\n\nnote', 'census', 'system', 'owner')
        self.assertEqual(s.lore_get(p['LoreId'])['Body'], '| Term | Means |\n|---|---|\n| ADC | average daily census |\n\nnote')

    def test_the_owner_posting_a_retired_title_again_brings_it_back_with_the_new_words(self):
        s = MemoryStore()
        p = handbook.post(s, 'Census terms', 'old words', 'census', 'system', 'owner')
        s.lore_retire(p['LoreId'], 'owner')
        again = handbook.post(s, 'Census terms', 'new words', 'census', 'system', 'owner')
        row = s.lore_get(again['LoreId'])
        self.assertEqual((row['Status'], row['Body']), ('live', 'new words'))

    def test_an_agent_cannot_bring_back_what_was_retired_by_posting_it_again(self):
        s = MemoryStore()
        p = handbook.post(s, 'The export runs at 2am', 'it does', 'census', 'system', 'coding')
        s.lore_retire(p['LoreId'], 'owner')
        with self.assertRaises(ValueError) as e: handbook.post(s, 'The export runs at 2am', 'it still does', 'census', 'system', 'coding')
        self.assertIn('retired', str(e.exception))
        self.assertEqual((s.lore_get(p['LoreId'])['Status'], s.lore_get(p['LoreId'])['Body']), ('retired', 'it does'))


class CompanyAndPeopleBesideTheSystems(unittest.TestCase):
    """TQ-1353: the Hub's entries are the systems; the company and its people are SHOWN from where they are written - JOB.md and the
    memory's "Your people" - never filed as a second copy agents would have to keep in step."""
    def test_about_reads_job_and_the_people_lines_without_their_tags(self):
        
        s = MemoryStore()
        s.save_doc('job', '## The job\n\n- **My role:** Director of IT at Northwind, running payroll and finance systems.\n', 'owner')
        from taskuary import memory
        memory.remember(s, 'Erin Blake owns the month-end close', 'erin', 'erin@northwind.example')
        memory.remember(s, 'Gail Moreno is the payroll lead', 'gail', 'gail@northwind.example')
        memory.remember(s, 'Accuracy over speed', 'accuracy')
        a = handbook.about(s)
        self.assertIn('Northwind', a['company'])
        self.assertEqual(a['people'], ['Erin Blake owns the month-end close', 'Gail Moreno is the payroll lead'])

    def test_an_untouched_install_says_nothing_rather_than_the_template(self):
        a = handbook.about(MemoryStore())
        self.assertEqual(a['people'], [])
        self.assertNotIn('Write it here', a['company'])

    def test_the_route_is_not_read_as_an_entry_id(self):
        r = c.get('/api/hub/about')
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(set(r.json()), {'company', 'people'})

    def test_every_hub_write_door_refuses_when_off_and_read_scope_blocks_agents(self):
        card = server.store.get_connector_by_type('handbook')
        made = c.post('/api/hub', json={'title': 'Gate check entry', 'body': 'Original note.', 'topic': 'ops',
                                        'why_earned': 'Reproduced missing gate checks across each Hub write path.'})
        self.assertEqual(made.status_code, 200, made.text)
        lid = made.json()['LoreId']
        doors = [
            ('POST', '/api/hub', {'title': 'Blocked', 'why_earned': 'Attempted while the Hub is switched off.'}),
            ('POST', f'/api/hub/{lid}/comment', {'body': 'Blocked comment'}),
            ('POST', f'/api/hub/{lid}/vote?up=true', {}),
            ('POST', f'/api/hub/{lid}/retire', {}),
            ('POST', f'/api/hub/{lid}/restore', {}),
            ('POST', f'/api/hub/{lid}/verify', {'evidence': 'Checked against live record during test run.'}),
        ]
        try:
            server.store.save_connector({'ConnectorId': card['ConnectorId'], 'Active': 0, 'Scope': ''}, 'owner')
            for method, path, payload in doors:
                r = c.request(method, path, json=payload, headers=AGENT)
                self.assertEqual(r.status_code, 403, f'{method} {path}: {r.text}')
                if not path.endswith('/verify'):
                    self.assertEqual(r.json()['detail'], handbook.OFF)
                r_owner = c.request(method, path, json=payload)
                self.assertEqual(r_owner.status_code, 403, f'owner {method} {path}: {r_owner.text}')
                self.assertEqual(r_owner.json()['detail'], handbook.OFF)
            for fn, cfg in (
                (handbook.run_hub_write, {'store': server.store, 'title': 'Off', 'why_earned': 'Attempted while Hub is off.'}),
                (handbook.run_hub_vote, {'store': server.store, 'id': lid, 'up': True}),
                (handbook.run_hub_comment, {'store': server.store, 'id': lid, 'body': 'Off comment'}),
                (handbook.run_hub_verify, {'store': server.store, 'id': lid, 'evidence': 'Checked while Hub is off.'}),
            ):
                with self.assertRaises(ValueError) as err: fn(cfg)
                self.assertIn(str(err.exception), (handbook.OFF, 'Hub unavailable'))

            # Read-only scope on an active Hub blocks every agent write door.
            server.store.save_connector({'ConnectorId': card['ConnectorId'], 'Active': 1, 'Scope': 'read'}, 'owner')
            for method, path, payload in doors:
                r = c.request(method, path, json=payload, headers=AGENT)
                self.assertEqual(r.status_code, 403, f'read-scope {method} {path}: {r.text}')
            r_missing = c.post(f'/api/hub/999999/comment', json={'body': 'Probe'}, headers=AGENT)
            self.assertEqual(r_missing.status_code, 403)
        finally:
            server.store.save_connector({'ConnectorId': card['ConnectorId'], 'Active': 1, 'Scope': ''}, 'owner')
