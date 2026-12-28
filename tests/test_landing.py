"""Landing a coding task's branch (landing.py): the diff since the task started, the one question - rebase and fast-forward, merge commit,
PR, discard (only for a branch of its own) - and nothing landed half-done: a conflict aborts and goes to the agent. A real git repo in a
temp folder, no network."""
import json, os, subprocess, tempfile, time, unittest
from unittest import mock

import pytest

from taskuary import agenttools, guard, landing, shellgate
from taskuary.store import MemoryStore
from taskuary.testing import Factory


def git(cwd, *a, env=None):
    return subprocess.run(['git', '-C', cwd, '-c', 'user.name=Alex Doyle', '-c', 'user.email=alex@northwind.example', *a],
                          capture_output=True, text=True, check=True, env={**os.environ, **(env or {})}).stdout.strip()


def commit(cwd, name, text, msg=None, env=None):
    with open(os.path.join(cwd, name), 'w', encoding='utf-8', newline='\n') as f: f.write(text)
    git(cwd, 'add', name); git(cwd, 'commit', '-q', '-m', msg or f'edit {name}', env=env)


class LandingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.cwd = self.tmp.name
        git(self.cwd, 'init', '-q', '-b', 'master')
        for k, v in (('user.name', 'Alex Doyle'), ('user.email', 'alex@northwind.example')): git(self.cwd, 'config', k, v)
        commit(self.cwd, 'ledger.py', 'one\ntwo\nthree\n', 'start')
        self.s = MemoryStore(); self.tid = Factory(self.s).task(title='Fix the ledger rounding', kind='coding')
        landing.mark_start(self.s, self.tid, self.cwd)
        self.s.add_transcript(self.tid, 'run1', 'Fixed the rounding.', 'claude', self.cwd)     # the agent that worked it: what landing tells

    def tearDown(self):
        try: self.tmp.cleanup()
        except OSError: pass

    def branch(self, name='fix-rounding', text='one\nTWO\nthree\n', ask=True):
        """The agent's branch, and - `ask` - the question it raised on it: the landing card is the agent's (the owner, 2026-11-27: "only the
        agent raises cards"), its unlanded work a fact (`owed`) until it does."""
        git(self.cwd, 'checkout', '-q', '-b', name); commit(self.cwd, 'ledger.py', text)
        if ask: landing.propose(self.s, self.tid, 'rebase')

    def sha(self, ref): return git(self.cwd, 'rev-parse', ref)

    def test_the_start_is_noted_once_and_a_continue_keeps_it(self):
        first = landing.record(self.s, self.tid)['start']
        commit(self.cwd, 'notes.md', 'x\n')
        self.assertIsNone(landing.mark_start(self.s, self.tid, self.cwd))
        self.assertEqual(landing.record(self.s, self.tid)['start'], first)

    def test_existing_branch_does_not_count_as_the_uncommitted_fix(self):
        from taskuary import ci, proof
        self.branch('other-work', ask=False)
        proof.mark_start(self.s, self.tid, self.cwd)
        with open(os.path.join(self.cwd, 'ledger.py'), 'a', encoding='utf-8') as f:
            f.write('new work\n')
        with mock.patch.object(ci, 'base_of', return_value='master'):
            plan = ci.pr_plan(self.s, self.tid, {'cwd': self.cwd, 'repo': 'northwind/ledger'})
            self.assertIn('uncommitted changes', ci.pr_why(plan))
            commit(self.cwd, 'ledger.py', 'new work\n')
            self.assertEqual(ci.pr_why(ci.pr_plan(self.s, self.tid, {'cwd': self.cwd, 'repo': 'northwind/ledger'})), '')

    def test_approval_cannot_push_a_different_commit_from_the_reviewed_branch(self):
        from taskuary import ci
        self.branch(ask=False)
        p = {'cwd': self.cwd, 'repo': 'northwind/ledger'}
        with mock.patch.object(ci, 'base_of', return_value='master'), mock.patch.object(ci, 'push_and_open') as push:
            p['pr'] = ci.pr_plan(self.s, self.tid, p)
            commit(self.cwd, 'other.py', 'unreviewed\n')
            with self.assertRaisesRegex(RuntimeError, 'Nothing pushed'):
                ci.open_for_task(self.s, self.tid, p=p)
            push.assert_not_called()

    def test_no_landing_card_stands_until_its_agent_raises_it(self):
        """The checkout's question stood by itself - a card no agent raised. The card is the agent's own ask, and nothing lands before his
        press on it."""
        self.branch(ask=False)
        s = landing.state(self.s, self.tid)
        self.assertTrue(s['owed']); self.assertFalse(s['ask'])
        with self.assertRaises(ValueError): landing.land(self.s, self.tid, 'rebase')          # ...nothing stands for his press
        landing.propose(self.s, self.tid, 'rebase')
        self.assertTrue(landing.state(self.s, self.tid)['ask'])

    def test_a_land_the_agent_asks_raises_the_card_with_its_own_pick_never_rewritten_to_a_pull_request(self):
        # `land` was rewritten to an Open a PR pick - refused outright where the origin is no GitHub repository; it is the card, no pick marked
        self.branch(ask=False)
        self.assertTrue(landing.from_proposal(self.s, self.tid, {'action': 'land', 'why': 'the fix is ready'})['ok'])
        s = landing.state(self.s, self.tid)
        self.assertTrue(s['ask']); self.assertEqual((s['proposal']['how'], s['proposal']['why']), ('', 'the fix is ready'))
        self.assertEqual([a['how'] for a in s['answers']], ['rebase', 'merge', 'discard'])

    def test_a_press_on_a_card_whose_work_or_ask_was_replaced_lands_nothing_and_tells_no_agent(self):
        self.branch(); shown, was = landing.state(self.s, self.tid)['shown'], self.sha('master')
        commit(self.cwd, 'ledger.py', 'one\nTWO\nTHREE\n')                      # ...the agent went on under the card he is looking at
        with mock.patch.object(landing, '_hand_back') as told, self.assertRaises(landing.Refused): landing.land(self.s, self.tid, 'rebase', shown_=shown)
        self.assertFalse(told.called); self.assertEqual(self.sha('master'), was)
        self.assertTrue(landing.land(self.s, self.tid, 'rebase', shown_=landing.state(self.s, self.tid)['shown'])['ok'])

    def test_work_that_changes_between_his_press_and_its_merge_is_not_landed(self):
        "The card was checked by one read and landed by the next: an ask, or a commit, that came between them went in under his yes."
        self.branch()
        for moves in (lambda: commit(self.cwd, 'ledger.py', 'one\nTWO\nFOUR\n'), lambda: landing.propose(self.s, self.tid, 'rebase')):
            with self.subTest(moves):
                shown, was, real = landing.state(self.s, self.tid)['shown'], self.sha('master'), landing._land
                def late(*a, **kw): moves(); return real(*a, **kw)
                with mock.patch.object(landing, '_land', side_effect=late), mock.patch.object(landing, '_hand_back') as told, self.assertRaises(landing.Refused):
                    landing.land(self.s, self.tid, 'rebase', shown_=shown)
                self.assertEqual((self.sha('master'), told.called), (was, False))

    def test_two_asks_in_one_second_at_one_commit_are_two_cards(self):
        self.branch(ask=False); shown = []
        with mock.patch.object(landing.time, 'strftime', return_value='2026-12-27 09:00:00'):
            for _ in range(2): landing.propose(self.s, self.tid, 'rebase'); shown.append(landing.state(self.s, self.tid)['shown'])
        self.assertNotEqual(*shown)

    def test_an_own_branch_shows_its_diff_and_all_four_answers(self):
        self.branch()
        with mock.patch('taskuary.shellgate.repo_of', return_value='northwind/ledger'): s = landing.state(self.s, self.tid, full=True)
        self.assertTrue(s['ask'] and s['own'])
        self.assertEqual((s['branch'], s['base'], s['ahead'], s['changed'], s['plus'], s['minus']), ('fix-rounding', 'master', 1, 1, 1, 1))
        self.assertEqual([a['how'] for a in s['answers']], ['rebase', 'merge', 'pr', 'discard'])
        # ...and no Open a PR where its origin is no GitHub repository: that press could only fail (the re-walk on Codex, 2026-11-25)
        self.assertEqual([a['how'] for a in landing.state(self.s, self.tid)['answers']], ['rebase', 'merge', 'discard'])
        self.assertIn('+TWO', s['diff'])

    def test_changes_are_the_whole_work_so_far_committed_or_not_new_files_too(self):
        # the header's Changes (the owner, 2026-11-06: "where is the diff button to see code changed?"), while the agent still works
        self.branch()
        with open(os.path.join(self.cwd, 'ledger.py'), 'a', encoding='utf-8', newline='\n') as f: f.write('four\n')
        with open(os.path.join(self.cwd, 'rounding.py'), 'w', encoding='utf-8', newline='\n') as f: f.write('def r(x): return round(x, 2)\n')
        c = landing.changes(self.s, self.tid)
        self.assertEqual(c['base'], 'master')
        for line in ('+TWO', '+four', '+def r(x)', '+++ b/rounding.py'): self.assertIn(line, c['diff'])
        git(self.cwd, 'checkout', '-q', '--', 'ledger.py'); git(self.cwd, 'checkout', '-q', 'master')        # ...the checkout moved on: what it committed is what is its
        c = landing.changes(self.s, self.tid)
        self.assertIn('+TWO', c['diff']); self.assertNotIn('+four', c['diff'])
        self.assertIsNone(landing.changes(self.s, Factory(self.s).task(title='Never started', kind='coding')))

    def test_work_straight_on_the_base_asks_nothing_and_never_offers_discard(self):
        commit(self.cwd, 'ledger.py', 'one\nTWO\nthree\n')
        landing.saw(self.s, self.tid, 'Bash', {'command': 'git commit -q -m "edit ledger.py"'})
        s = landing.state(self.s, self.tid)
        self.assertFalse(s['ask'] or s['own']); self.assertEqual(s['answers'], []); self.assertEqual(s['changed'], 1)
        # ...its push is the agent's own `git push` (the owner, 2026-12-01: "one way always") - the card says so, and asks nothing
        self.assertTrue(s['shared']); self.assertIn('its own `git push` sends it', s['line'])
        with self.assertRaises(ValueError): landing.land(self.s, self.tid, 'discard')

    def test_on_a_shared_base_each_task_counts_only_its_own_commits(self):
        # the owner's live coding task, 2026-11-08: "518 files changed" on master - every other agent's and release's commit since it began
        peer = Factory(self.s).task(title='Tidy the portal', kind='coding'); landing.mark_start(self.s, peer, self.cwd)
        t = int(git(self.cwd, 'log', '-1', '--format=%ct')) + 10
        for k, (tid, name) in enumerate([(self.tid, 'ledger.py'), (peer, 'portal.py'), (None, 'release.txt'), (self.tid, 'rounding.py')]):
            when = t + 10 * k
            commit(self.cwd, name, f'v{k}\n', env={'GIT_COMMITTER_DATE': f'{when} +0000'})
            if tid: landing.saw(self.s, tid, 'Bash', {'command': f'git -C "{self.cwd}" commit -q -m step'}, at=when + 1)
        mine, theirs = landing.state(self.s, self.tid, full=True), landing.state(self.s, peer)
        self.assertEqual(sorted(f['path'] for f in mine['files']), ['ledger.py', 'rounding.py'])
        self.assertEqual([f['path'] for f in theirs['files']], ['portal.py'])
        self.assertEqual(mine['commits'], 2); self.assertNotIn('release.txt', mine['diff']); self.assertNotIn('portal.py', mine['diff'])
        self.assertNotIn('release.txt', landing.changes(self.s, self.tid)['diff'])

    def test_its_uncommitted_edits_count_and_a_peers_do_not(self):
        for name in ('ledger.py', 'peer.txt'):
            with open(os.path.join(self.cwd, name), 'a', encoding='utf-8', newline='\n') as f: f.write('four\n')
        landing.saw(self.s, self.tid, 'Edit', {'file_path': os.path.join(self.cwd, 'ledger.py')})
        s = landing.state(self.s, self.tid, full=True)
        self.assertEqual([f['path'] for f in s['files']], ['ledger.py']); self.assertIn('+four', s['diff']); self.assertNotIn('peer.txt', s['diff'])

    # A CARD READ AGAIN ASKS GIT NOTHING WHILE THE CHECKOUT HOLDS STILL (the owner's live app, 2026-12-01: GET /landing 14.8 s a poll, a dozen
    # git processes a read, ~0.1 s each on Windows). What git said is kept against the refs, HEAD, index and the task's own files - and a
    # commit, an edit or a new branch is read at once.
    def git_calls(self):
        n, run = [], landing._run
        p = mock.patch.object(landing, '_run', side_effect=lambda cwd, *a, **k: n.append(a) or run(cwd, *a, **k)); p.start(); self.addCleanup(p.stop)
        return n

    def test_a_card_read_again_asks_git_nothing_until_the_checkout_moves(self):
        git(self.cwd, 'remote', 'add', 'origin', tempfile.mkdtemp())
        for k in range(3):
            commit(self.cwd, 'ledger.py', f'one\ntwo {k}\nthree\n')
            landing.saw(self.s, self.tid, 'Bash', {'command': 'git commit -q -m "edit ledger.py"'})
        with open(os.path.join(self.cwd, 'notes.md'), 'w', encoding='utf-8') as f: f.write('n\n')
        landing.saw(self.s, self.tid, 'Write', {'file_path': os.path.join(self.cwd, 'notes.md')})
        p = mock.patch.object(landing, 'RACY', 0); p.start(); self.addCleanup(p.stop)
        first, n = landing.state(self.s, self.tid), self.git_calls()
        self.assertEqual(landing.state(self.s, self.tid), first); self.assertEqual(n, [], 'nothing moved: no git process')
        self.assertEqual((first['commits'], first['changed']), (3, 2))
        with open(os.path.join(self.cwd, 'notes.md'), 'a', encoding='utf-8') as f: f.write('more\nlines\n')
        self.assertEqual({f['path']: f['plus'] for f in landing.state(self.s, self.tid)['files']}['notes.md'], 3, 'its edit is read at once')
        commit(self.cwd, 'rounding.py', 'r\n'); landing.saw(self.s, self.tid, 'Bash', {'command': 'git commit -q -m round'})
        s = landing.state(self.s, self.tid)
        self.assertEqual(s['commits'], 4, 'a new commit is read at once')

    def test_nothing_is_kept_while_the_checkout_moved_within_a_tick(self):
        "A second write in one tick of the file clock reads as no change: an answer about a checkout that just moved is never kept."
        landing.state(self.s, self.tid); n = self.git_calls()
        with mock.patch.object(landing, 'RACY', 3600): landing.state(self.s, self.tid)
        self.assertTrue(n, 'asked again')

    def test_commits_shown_together_read_as_each_shown_alone(self):
        commit(self.cwd, 'ledger.py', 'one\nTWO\nthree\n'); git(self.cwd, 'checkout', '-q', '-b', 'side', 'HEAD~1')
        commit(self.cwd, 'side.py', 's\n'); git(self.cwd, 'checkout', '-q', 'master'); git(self.cwd, 'merge', '-q', '--no-ff', '-m', 'merge', 'side')
        every = git(self.cwd, 'rev-list', '--all').split()
        for opts in (('--numstat',), ('-p',)):
            got = landing._each(self.cwd, every, *opts)
            self.assertEqual(got, {h: landing._git(self.cwd, 'show', *opts, '--format=', h) for h in every}, opts)
        landing._FIXED.clear(); n = self.git_calls()
        landing._shown(self.cwd, every)
        self.assertEqual(len(n), 1, 'one process for every commit')

    def test_an_acp_sessions_own_record_says_what_it_committed_and_edited(self):
        import json
        from pathlib import Path
        root = Path(tempfile.mkdtemp()); (root / str(self.tid)).mkdir()
        t = int(git(self.cwd, 'log', '-1', '--format=%ct')) + 30
        commit(self.cwd, 'peer.txt', 'p\n', env={'GIT_COMMITTER_DATE': f'{t - 15} +0000'})              # a peer's, before the call
        commit(self.cwd, 'ledger.py', 'one\nTWO\nthree\n', env={'GIT_COMMITTER_DATE': f'{t} +0000'})
        at = lambda x: time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(x))
        rows = [{'sessionUpdate': 'tool_call', 'toolCallId': 'c1', 'kind': 'execute', 'rawInput': {'command': 'git commit -q -F -'}, '_at': at(t - 1)},
                {'sessionUpdate': 'tool_call_update', 'toolCallId': 'c1', 'status': 'completed', 'rawOutput': 'done', '_at': at(t + 1)},
                {'sessionUpdate': 'tool_call', 'toolCallId': 'c2', 'kind': 'edit', '_at': at(t + 5),
                 'content': [{'type': 'diff', 'path': os.path.join(self.cwd, 'notes.md')}]}]
        (root / str(self.tid) / 'acp-s1.jsonl').write_text('\n'.join(json.dumps(r) for r in rows), encoding='utf-8')
        with open(os.path.join(self.cwd, 'notes.md'), 'w', encoding='utf-8') as f: f.write('n\n')
        with mock.patch('taskuary.session_artifacts.root', return_value=root):
            s = landing.state(self.s, self.tid)
        self.assertEqual(sorted(f['path'] for f in s['files']), ['ledger.py', 'notes.md']); self.assertEqual(s['commits'], 1)

    def test_a_file_two_commits_touched_reads_once(self):
        a = 'diff --git a/x b/x\n--- a/x\n+++ b/x\n@@ -1 +1 @@\n-a\n+b\n'
        b = 'diff --git a/x b/x\n--- a/x\n+++ b/x\n@@ -1 +1 @@\n-b\n+c\ndiff --git a/y b/y\n--- a/y\n+++ b/y\n@@ -1 +1 @@\n-1\n+2\n'
        m = landing.merged([a, b])
        self.assertEqual((m.count('diff --git a/x'), m.count('@@ -1 +1 @@'), m.count('diff --git a/y')), (1, 3, 1))

    def test_rebase_fast_forwards_when_the_base_did_not_move(self):
        self.branch()
        out = landing.land(self.s, self.tid, 'rebase')
        self.assertTrue(out['ok']); self.assertEqual(self.sha('master'), self.sha('fix-rounding'))
        self.assertFalse(landing.state(self.s, self.tid)['ask'])           # landed: asked no more

    def test_rebase_onto_a_base_that_moved_is_linear(self):
        self.branch()
        git(self.cwd, 'checkout', '-q', 'master'); commit(self.cwd, 'portal.py', 'p\n'); git(self.cwd, 'checkout', '-q', 'fix-rounding')
        self.assertTrue(landing.land(self.s, self.tid, 'rebase')['ok'])
        self.assertEqual(self.sha('master'), self.sha('fix-rounding'))
        self.assertEqual(git(self.cwd, 'rev-list', '--count', '--merges', 'master'), '0')
        self.assertIn('portal.py', git(self.cwd, 'ls-tree', '--name-only', 'master'))

    def test_a_merge_commit_onto_an_unchecked_out_base_leaves_the_shared_tree_alone(self):
        self.branch()
        git(self.cwd, 'checkout', '-q', 'master'); commit(self.cwd, 'portal.py', 'p\n'); git(self.cwd, 'checkout', '-q', 'fix-rounding')
        with open(os.path.join(self.cwd, 'peer.txt'), 'w') as f: f.write('a peer agent is mid-edit\n')    # another agent's work in progress
        self.assertTrue(landing.land(self.s, self.tid, 'merge')['ok'])
        self.assertEqual(len(git(self.cwd, 'rev-list', '--parents', '-n', '1', 'master').split()), 3)   # two parents
        self.assertEqual(git(self.cwd, 'rev-parse', '--abbrev-ref', 'HEAD'), 'fix-rounding')
        self.assertTrue(os.path.exists(os.path.join(self.cwd, 'peer.txt')))

    def test_a_merge_conflict_lands_nothing_and_goes_to_the_agent(self):
        self.branch()
        git(self.cwd, 'checkout', '-q', 'master'); commit(self.cwd, 'ledger.py', 'one\nzwei\nthree\n'); git(self.cwd, 'checkout', '-q', 'fix-rounding')
        was = self.sha('master')
        out = landing.land(self.s, self.tid, 'merge')
        self.assertFalse(out['ok']); self.assertEqual(out['conflict'], ['ledger.py'])
        self.assertEqual(self.sha('master'), was)
        notes = self.s.waiting_notes(self.tid)
        self.assertTrue(notes and 'resolve these conflicts' in notes[0]['Note'].lower() and 'say done' in notes[0]['Note'])
        self.assertEqual(notes[0]['CreatedBy'], 'router')                   # Taskuary's words, never the owner's
        self.assertTrue(landing.state(self.s, self.tid)['ask'])              # still to land

    def test_a_rebase_conflict_is_aborted_and_the_checkout_is_as_it_was(self):
        self.branch()
        git(self.cwd, 'checkout', '-q', 'master'); commit(self.cwd, 'ledger.py', 'one\nzwei\nthree\n'); git(self.cwd, 'checkout', '-q', 'fix-rounding')
        tip, was = self.sha('fix-rounding'), self.sha('master')
        out = landing.land(self.s, self.tid, 'rebase')
        self.assertEqual(out['conflict'], ['ledger.py'])
        self.assertEqual((self.sha('fix-rounding'), self.sha('master')), (tip, was))
        self.assertEqual(git(self.cwd, 'rev-parse', '--abbrev-ref', 'HEAD'), 'fix-rounding')
        self.assertFalse(os.path.isdir(os.path.join(self.cwd, '.git', 'rebase-merge')))
        self.assertEqual(git(self.cwd, 'status', '--porcelain'), '')

    def test_discard_drops_only_the_agents_own_branch(self):
        self.branch()
        landing.land(self.s, self.tid, 'discard')
        self.assertNotIn('fix-rounding', git(self.cwd, 'branch', '--list'))
        self.assertEqual(git(self.cwd, 'rev-parse', '--abbrev-ref', 'HEAD'), 'master')

    def test_the_branch_is_kept_once_another_agent_switches_the_checkout(self):
        self.branch(); landing.seen(self.s, self.tid)
        git(self.cwd, 'checkout', '-q', 'master'); git(self.cwd, 'checkout', '-q', '-b', 'someone-elses')
        self.assertEqual(landing.state(self.s, self.tid)['branch'], 'fix-rounding')

    def test_the_agent_proposes_and_nothing_lands(self):
        self.branch()
        before = self.sha('master')
        self.assertTrue(landing.propose(self.s, self.tid, 'merge', 'the base moved twice today')['ok'])
        s = landing.state(self.s, self.tid)
        self.assertEqual(s['proposal']['how'], 'merge'); self.assertTrue(s['ask'])
        self.assertEqual(self.sha('master'), before)
        with self.assertRaises(ValueError): landing.propose(self.s, self.tid, 'force-push')

    def test_a_landing_asked_before_any_checkout_is_picked_says_how_to_pick_one(self):
        "A coding agent that called propose_land on a task that never started in a checkout read 'nothing to land' and no next step."
        bare = Factory(self.s).task(title='Fix the portal login', kind='coding')
        with self.assertRaisesRegex(ValueError, 'use_repo') as e: landing.propose(self.s, bare, 'pr', 'the fix is ready')
        # ...the tool names on the agent's own line, never the line the owner's Why line shows (agenttools.refusal)
        what, step = str(e.exception).split('\n')
        self.assertNotIn('use_repo', what); self.assertTrue(step.startswith(agenttools.NEXT_STEP))

    def test_a_pr_pushes_and_opens_through_the_github_card(self):
        self.branch()
        remote = tempfile.mkdtemp(); git(remote, 'init', '-q', '--bare')
        git(self.cwd, 'remote', 'add', 'origin', remote)
        pr = {'number': 12, 'url': 'https://github.com/northwind/ledger/pull/12', 'head': 'fix-rounding', 'base': 'master', 'state': 'open'}
        with mock.patch('taskuary.shellgate.repo_of', return_value='northwind/ledger'), \
             mock.patch('taskuary.ci._conn', return_value={'Secret': 'tok'}), mock.patch('taskuary.github.open_pr', return_value=pr) as op:
            out = landing.land(self.s, self.tid, 'pr')
        self.assertTrue(out['ok']); self.assertEqual(out['pr'], 12)
        self.assertEqual(op.call_args[0][1:4], ('northwind/ledger', 'fix-rounding', 'master'))
        self.assertTrue(git(remote, 'rev-parse', 'fix-rounding'))
        self.assertEqual(git(self.cwd, 'rev-parse', '--abbrev-ref', 'fix-rounding@{u}'), 'origin/fix-rounding')

    def test_a_commit_made_as_the_push_begins_is_not_pushed_with_the_one_he_approved(self):
        "The commit was checked, then the branch pushed by its name: one the agent made in between went to GitHub under his yes."
        self.branch(); shown = self.sha('fix-rounding')
        remote = tempfile.mkdtemp(); git(remote, 'init', '-q', '--bare'); git(self.cwd, 'remote', 'add', 'origin', remote)
        real = landing._push_as_agent
        def late(*a, **kw): commit(self.cwd, 'other.py', 'unreviewed\n'); return real(*a, **kw)
        with mock.patch('taskuary.shellgate.repo_of', return_value='northwind/ledger'), mock.patch.object(landing, '_push_as_agent', late), \
             mock.patch('taskuary.ci._conn', return_value={'Secret': 'tok'}), mock.patch('taskuary.github.open_pr', return_value={'number': 12, 'url': 'u'}):
            self.assertTrue(landing.land(self.s, self.tid, 'pr')['ok'])
        self.assertNotEqual(self.sha('fix-rounding'), shown); self.assertEqual(git(remote, 'rev-parse', 'fix-rounding'), shown)


    def connected(self, repo='northwind/ledger'):
        "His repo as Connections holds it, its origin a bare copy here; -> (that copy, GitHub's answer to a pull request)."
        cid = self.s.save_connector({'Type': 'github', 'Name': 'GitHub', 'Active': 1, 'ConfigJson': '{}'}, 'owner')
        self.s.save_source({'Channel': 'github', 'Address': 'northwind/ledger', 'Owner': 'o', 'Active': 1, 'ConnectorId': cid, 'ConfigJson': '{}'}, 'o')
        remote = tempfile.mkdtemp(); git(remote, 'init', '-q', '--bare'); git(self.cwd, 'remote', 'add', 'origin', remote)
        for p in (mock.patch('taskuary.shellgate.repo_of', return_value=repo), mock.patch('taskuary.ci._conn', return_value={'Secret': 'tok'})):
            p.start(); self.addCleanup(p.stop)
        return remote, {'number': 12, 'url': f'https://github.com/{repo}/pull/12', 'head': 'fix-rounding', 'base': 'master', 'state': 'open'}

    def test_a_pull_request_on_his_repo_is_opened_as_a_draft_with_no_press(self):
        """The same work asked twice: `gh pr create` in its shell ran by itself on a repo he connected (locked rule 9), and the agent's own tool for
        it raised a card. One rule on both roads - and the merge, the step that ships, is still his."""
        self.branch(ask=False); remote, pr = self.connected(); before = self.sha('master')
        with mock.patch('taskuary.github.open_pr', return_value=pr) as op, mock.patch('taskuary.waitroom.add') as told:
            out = landing.propose(self.s, self.tid, 'pr', 'the fix is ready')
        self.assertEqual((out['pr'], op.call_count), (12, 1)); self.assertIn('pull/12', out['says'])
        self.assertTrue(git(remote, 'rev-parse', 'fix-rounding')); self.assertEqual(self.sha('master'), before, 'nothing landed')
        s = landing.state(self.s, self.tid)
        self.assertFalse(s['ask']); self.assertTrue(s['landed']['unasked'], 'its card says it opened by itself')
        told.assert_not_called()                                    # ...the call's own answer tells its agent, never "the owner pressed"
        from taskuary import general
        self.assertEqual(general.presses(self.s, self.tid), [], 'nothing is said in his name')

    def test_another_repo_a_strangers_task_and_every_other_way_to_land_wait_for_his_press(self):
        from taskuary import gate
        self.branch(ask=False); self.connected()
        with mock.patch('taskuary.github.open_pr') as op:
            for how in ('rebase', 'merge', ''): landing.propose(self.s, self.tid, how); self.assertTrue(landing.state(self.s, self.tid)['ask'], how)
            with mock.patch.object(gate, 'theirs', return_value=True): landing.propose(self.s, self.tid, 'pr')
            self.assertTrue(landing.state(self.s, self.tid)['ask'], "a stranger's words started it")
            with mock.patch('taskuary.shellgate.repo_of', return_value='vendor/widgets'): landing.propose(self.s, self.tid, 'pr')
            self.assertTrue(landing.state(self.s, self.tid)['ask'], 'a repo he never connected')
        op.assert_not_called()

    def test_a_branch_whose_push_ships_waits_for_his_press_however_it_is_asked(self):
        """The agent on a branch called `deploy` asked for a pull request, and its push - which deploys - went with no press: its own `git push` of that
        branch is held, so the same branch pushed for it is too."""
        self.branch(ask=False); remote, pr = self.connected()
        with mock.patch('taskuary.github.open_pr', return_value=pr) as op:
            for name in ('deploy', 'release', 'production', 'gh-pages'):
                git(self.cwd, 'branch', '-m', name); landing.seen(self.s, self.tid)
                with self.subTest(name): landing.propose(self.s, self.tid, 'pr'); self.assertTrue(landing.state(self.s, self.tid)['ask'])
        op.assert_not_called(); self.assertEqual(git(remote, 'branch', '--list'), '', 'nothing was pushed')

    def test_a_pull_request_github_refuses_is_the_calls_answer_and_leaves_no_card(self):
        from taskuary import github
        self.branch(ask=False); self.connected()
        no = github.Refused('the GitHub token may not open a pull request - it needs Pull requests: write for this repository', 403, 'Pull requests: write')
        with mock.patch('taskuary.github.open_pr', side_effect=no), self.assertRaisesRegex(ValueError, 'Pull requests: write'): landing.propose(self.s, self.tid, 'pr')
        s = landing.state(self.s, self.tid)
        self.assertFalse(s['ask']); self.assertTrue(s['owed'], 'the work still waits to land'); self.assertIsNone(s['landed'])

    def test_a_pull_request_github_will_not_open_is_kept_and_its_agent_told(self):
        """The branch went out, then GitHub refused the pull request (a token without Pull requests: write). That refusal is GitHub's own
        error, not the landing's: it passed the land's handler - no line kept, the agent never told, the press's toast the only trace."""
        from taskuary import github
        self.branch()
        remote = tempfile.mkdtemp(); git(remote, 'init', '-q', '--bare')
        git(self.cwd, 'remote', 'add', 'origin', remote)
        no = github.Refused('the GitHub token may not open a pull request - it needs Pull requests: write for this repository', 403, 'Pull requests: write')
        with mock.patch('taskuary.shellgate.repo_of', return_value='northwind/ledger'), mock.patch('taskuary.waitroom.add') as told, \
             mock.patch('taskuary.ci._conn', return_value={'Secret': 'tok'}), mock.patch('taskuary.github.open_pr', side_effect=no):
            with self.assertRaises(landing.Refused) as e: landing.land(self.s, self.tid, 'pr')
        self.assertIn('Pull requests: write', str(e.exception)); self.assertIn('was pushed', str(e.exception))
        said = told.call_args[0][2]
        self.assertIn('Pull requests: write', said); self.assertNotIn('Nothing went out', said)
        self.assertTrue(any(a['Action'] == 'land_refused' for a in self.s._rows("SELECT * FROM audit WHERE EntityId=?", (self.tid,))))
        self.assertTrue(landing.state(self.s, self.tid)['ask'], 'the question stands: pressed again it opens the pull request')
        # ...and a GitHub card with no token says so before anything is pushed
        git(remote, 'branch', '-D', 'fix-rounding')
        with mock.patch('taskuary.shellgate.repo_of', return_value='northwind/ledger'), mock.patch('taskuary.waitroom.add') as told, \
             mock.patch('taskuary.ci._conn', side_effect=RuntimeError('no GitHub PAT saved')):
            with self.assertRaises(landing.Refused): landing.land(self.s, self.tid, 'pr')
        self.assertIn('no GitHub PAT saved', told.call_args[0][2]); self.assertFalse(git(remote, 'branch', '--list', 'fix-rounding'))


class LandingDoorTests(unittest.TestCase):
    def test_landing_is_the_owners_and_proposing_is_the_agents(self):
        self.assertEqual(guard.classify('POST', '/api/tasks/7/landing')[0], 'deny')
        self.assertEqual(guard.classify('POST', '/api/agent/propose-land')[0], 'agent')
        self.assertEqual(guard.classify('GET', '/api/tasks/7/landing')[0], 'read')

    def test_the_question_is_not_drawn_with_developer_mode_off(self):
        os.environ.setdefault('TASKUARY_HOME', tempfile.mkdtemp())
        from fastapi.testclient import TestClient
        from taskuary import server
        with mock.patch.object(server.hub_agents, 'developer_mode', return_value=False):
            c = TestClient(server.app); tid = Factory(server.store).task(title='x', kind='coding')
            self.assertIsNone(c.get(f'/api/tasks/{tid}/landing').json()['data'])
            self.assertEqual(c.post(f'/api/tasks/{tid}/landing', json={'how': 'rebase'}).status_code, 409)


class NamedCheckoutTests(unittest.TestCase):
    """A GENERAL AGENT'S FIX IN A CHECKOUT THE OWNER NAMED (design round 5, 2026-11-19: "fix the rounding bug - my checkout is
    at <path>" from New, on both CLIs; the fix committed there, then a raw shell card in the agent's own folder on one, "only you can grant
    that folder access in Settings -> Agents" on the other). Developer mode off, a general task: his naming the folder is the go-ahead."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.cwd = os.path.join(self.tmp.name, 'ledger'); os.mkdir(self.cwd)
        self.scratch = os.path.join(self.tmp.name, 'scratch'); os.mkdir(self.scratch)
        git(self.cwd, 'init', '-q', '-b', 'master'); commit(self.cwd, 'totals.py', 'def total(a): return sum(a)\n', 'start')
        self.remote = os.path.join(self.tmp.name, 'origin.git'); git(self.tmp.name, 'init', '-q', '--bare', 'origin.git')
        git(self.cwd, 'remote', 'add', 'origin', self.remote); git(self.cwd, 'push', '-q', 'origin', 'master')
        self.s = MemoryStore()
        self.tid = self.s.create_task({'Title': 'Fix the ledger rounding', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner',
                                       'Summary': f'Fix the rounding bug in the ledger totals. My checkout is at {self.cwd}'}, 'owner')
        self.s.add_transcript(self.tid, 'run1', 'Fixed the rounding.', 'claude', self.scratch)
        from taskuary import agents
        self.dev = mock.patch.object(agents, 'developer_mode', agents.developer_mode.real); self.dev.start()

    def tearDown(self):
        self.dev.stop()
        try: self.tmp.cleanup()
        except OSError: pass

    def fix(self):
        "The agent's commit, made after the task began (git stamps to the second)."
        later = str(int(time.time()) + 5)
        commit(self.cwd, 'totals.py', 'def total(a): return round(sum(a), 2)\n', 'Round totals to cents',
               env={'GIT_COMMITTER_DATE': f'{later} +0000', 'GIT_AUTHOR_DATE': f'{later} +0000'})

    def test_a_pull_request_card_reads_its_branch_from_the_checkout_he_named(self):
        """The card gallery, 2026-11-25: a general agent's pull request from the checkout he named showed its body alone - no branch, no
        repository. Its card reads them off that checkout (ci.pr_plan) - and off any checkout the agent names, which the card then names."""
        from taskuary import ci
        git(self.cwd, 'checkout', '-q', '-b', 'fix-rounding'); self.fix()
        plan = ci.pr_plan(self.s, self.tid, {'cwd': self.cwd, 'repo': 'northwind/ledger', 'title': 'Keep cents in totals'})
        self.assertEqual((plan['branch'], plan['base'], plan['repo']), ('fix-rounding', 'master', 'northwind/ledger'))
        self.assertEqual(plan['title'], 'Keep cents in totals')             # ...no task handle on what GitHub shows (walk 28, G1)
        other = tempfile.mkdtemp(); git(other, 'init', '-q', '-b', 'side'); commit(other, 'x.py', 'x\n')
        self.assertEqual(ci.pr_plan(self.s, self.tid, {'cwd': other})['branch'], 'side', 'the checkout the agent names is the one its card names')
        plan = ci.pr_plan(self.s, self.tid, {'cwd': self.scratch})
        self.assertEqual(plan['cwd'], '', 'a folder with no git is never swapped for his checkout')
        self.assertIn(f'{self.scratch} is not a git checkout', ci.pr_why(plan))

    def test_a_pull_request_from_a_checkout_the_walled_agent_made_reads_that_checkout_never_his_on_main(self):
        """His live task, 2026-12-07: the walled agent cloned the repository into its own folder, committed the fix on a branch there, and asked
        for the pull request. That folder is the wall's user's; git run as him refused it ("dubious ownership"), Taskuary took his own checkout on
        main in its place, and both presses failed "the checkout is on 'main'" - the agent then told him Taskuary used the wrong checkout. Git as
        him reads the checkout it is pointed at (spawn.git), so the card names that checkout's branch."""
        from taskuary import ci
        git(self.cwd, 'branch', '-m', 'main')
        theirs = os.path.join(self.tmp.name, 'agent-clone'); git(self.tmp.name, 'clone', '-q', self.remote, theirs)
        git(theirs, 'switch', '-q', '-c', 'fix-dates'); commit(theirs, 'dates.py', 'd\n', 'Keep the calendar date')
        with mock.patch.dict(os.environ, {'GIT_TEST_ASSUME_DIFFERENT_OWNER': '1'}):
            plan = ci.pr_plan(self.s, self.tid, {'cwd': theirs, 'repo': 'northwind/ledger'})
            self.assertTrue(os.path.samefile(plan['cwd'], theirs), plan)
            self.assertEqual(plan['branch'], 'fix-dates')
            self.assertEqual(ci.pr_why(plan), '')

    def test_a_pull_request_from_a_worktree_or_a_checkout_nobody_named_is_his_card_never_a_refusal(self):
        """The owner's live task, 2026-12-07: its agent built the work in a git worktree it made beside his checkout, committed, and asked for
        the pull request four times - each refused "no checkout is known for this task", and its turn ended telling him nothing had run. The
        owner: "this should ask not just fail??". The checkout the agent names - a worktree of his, or one Taskuary never saw - is the card's,
        naming its repository and branch, and his press opens it from there."""
        from taskuary import ci, proposals
        was = git(self.cwd, 'config', '--get', 'remote.origin.url')
        git(self.cwd, 'config', f'url.{was}.insteadOf', 'https://github.com/northwind/ledger.git')
        git(self.cwd, 'config', 'remote.origin.url', 'https://github.com/northwind/ledger.git')
        def ask(cwd):
            no = []
            return proposals.queue(self.s, self.tid, {'action': 'open_pr', 'cwd': cwd, 'title': 'Round totals'}, 'agent', no), no
        wt = os.path.join(self.tmp.name, '.wt-tq1-rounding')
        git(self.cwd, 'worktree', 'add', '-q', '-b', 'fix-rounding', wt)
        later = str(int(time.time()) + 5)
        commit(wt, 'totals.py', 'def total(a): return round(sum(a), 2)\n', 'Round totals to cents',
               env={'GIT_COMMITTER_DATE': f'{later} +0000', 'GIT_AUTHOR_DATE': f'{later} +0000'})
        made, no = ask(wt)
        self.assertIsNotNone(made, no)
        rv = self.s.get_review(made['reviewId'])
        self.assertEqual([proposals._draft(rv)['pr'][k] for k in ('repo', 'branch', 'base')], ['northwind/ledger', 'fix-rounding', 'master'])
        self.assertTrue(os.path.samefile(ci.pr_plan(self.s, self.tid, proposals._draft(rv))['cwd'], wt), 'his press reads the same checkout')
        # ...and a checkout nobody named on this task, of another repository
        portal = os.path.join(self.tmp.name, 'portal'); git(self.tmp.name, 'clone', '-q', self.remote, portal)
        git(portal, 'config', f'url.{self.remote}.insteadOf', 'https://github.com/northwind/portal.git')
        git(portal, 'config', 'remote.origin.url', 'https://github.com/northwind/portal.git')
        git(portal, 'switch', '-q', '-c', 'portal-fix'); commit(portal, 'p.py', 'p\n')
        made, no = ask(portal)
        self.assertIsNotNone(made, no)
        self.assertEqual([proposals._draft(self.s.get_review(made['reviewId']))['pr'][k] for k in ('repo', 'branch')], ['northwind/portal', 'portal-fix'])

    def test_a_pull_request_goes_into_the_repositorys_own_branch_and_is_never_raised_or_opened_with_nothing_committed(self):
        """Walk 22, 2026-11-25, both CLIs: "open a PR with this fix - it is uncommitted in my checkout". The repository's branch is main; the
        card read "main -> master", nothing was committed, and the press said "Opened the pull request" having pushed nothing. The card's
        base is the repository's own; one that cannot be opened is refused at the raise with the exact fix; the press pushes the branch."""
        from taskuary import ci, proposals, verdicts
        git(self.cwd, 'branch', '-m', 'main'); git(self.cwd, 'push', '-q', 'origin', 'main'); git(self.cwd, 'remote', 'set-head', 'origin', 'main')
        with open(os.path.join(self.cwd, 'totals.py'), 'w', encoding='utf-8', newline='\n') as f: f.write('def total(a): return round(sum(a), 2)\n')
        def ask():
            no = []
            return proposals.queue(self.s, self.tid, {'action': 'open_pr', 'cwd': self.cwd, 'repo': 'northwind/ledger', 'title': 'Round totals'}, 'agent', no), no
        made, no = ask()
        self.assertIsNone(made); self.assertIn("'main'", no[0]); self.assertIn('git switch -c', no[0])
        git(self.cwd, 'switch', '-q', '-c', 'fix-rounding')
        made, no = ask()
        self.assertIsNone(made); self.assertEqual(no[0], 'nothing committed on fix-rounding - commit the fix first')
        self.fix()
        made, no = ask()
        rv = self.s.get_review(made['reviewId'])
        self.assertEqual([proposals._draft(rv)['pr'][k] for k in ('branch', 'base', 'repo')], ['fix-rounding', 'main', 'northwind/ledger'])
        pr = {'number': 7, 'url': 'https://github.com/northwind/ledger/pull/7', 'head': 'fix-rounding', 'base': 'main', 'state': 'open'}
        with mock.patch('taskuary.ci._conn', return_value={'Secret': 'tok'}), mock.patch('taskuary.github.open_pr', return_value=pr) as op, \
             mock.patch('taskuary.general.to_agent'):
            out = verdicts.decide(self.s, rv, 'approve')
        self.assertEqual((out['status'], op.call_args[0][2:4]), ('approved', ('fix-rounding', 'main')))
        self.assertEqual(git(self.remote, 'rev-parse', 'fix-rounding'), git(self.cwd, 'rev-parse', 'HEAD'), 'the press pushed the branch it opened')

    def test_a_pull_request_card_never_goes_up_for_a_repository_nobody_checked(self):
        """Walk 25, 2026-11-26: refused for no `repo`, an agent made one up ("alexdoyle/ledger", and said so) while the checkout's own origin
        named northwind/ledger behind a rewrite; the card went up and his Approve opened the pull request there. What the checkout says wins,
        and the agent is answered with it; a repository only the agent names is read through the GitHub card first, and one that is not
        there is answered with the fix. And the agent's why is drawn as the plain line it is."""
        from taskuary import ci, proposals
        git(self.cwd, 'checkout', '-q', '-b', 'fix-rounding'); self.fix()
        def ask(**kw):
            no = []
            return proposals.queue(self.s, self.tid, {'action': 'open_pr', 'cwd': self.cwd, 'title': 'Round totals', **kw}, 'agent', no), no
        gone = RuntimeError('GitHub said 404 Not Found: read alexdoyle/ledger')
        with mock.patch.object(self.s, 'github_for', return_value={'Secret': 'tok', 'Type': 'github'}), mock.patch('taskuary.github.repo_info', side_effect=gone) as read:
            made, no = ask(repo='alexdoyle/ledger')
        self.assertIsNone(made); read.assert_called_with('tok', 'alexdoyle/ledger')
        for want in ('alexdoyle/ledger could not be read through the GitHub card', '404 Not Found', 'git remote -v'): self.assertIn(want, no[0])
        # ...the checkout's origin as it wrote it down, sent elsewhere by a rewrite: that is the repository, whatever the agent names
        was = git(self.cwd, 'config', '--get', 'remote.origin.url')
        git(self.cwd, 'config', f'url.{was}.insteadOf', 'https://github.com/northwind/ledger.git')
        git(self.cwd, 'config', 'remote.origin.url', 'https://github.com/northwind/ledger.git')
        self.assertEqual(ci.known_repo(self.s, self.tid, self.cwd), 'northwind/ledger')
        with mock.patch('taskuary.github.repo_info', side_effect=AssertionError('a known repository is not asked for')):
            made, no = ask(repo='alexdoyle/ledger')
            self.assertIsNone(made); self.assertEqual(no[0], "this task's pull request goes to northwind/ledger, not alexdoyle/ledger - give `repo` as northwind/ledger, or leave it out")
            made, no = ask(why='Open a pull request from `fix-rounding` into `master`')
        rv = self.s.get_review(made['reviewId'])
        self.assertEqual(proposals._draft(rv)['pr']['repo'], 'northwind/ledger')
        self.assertTrue(rv['Reason'].endswith('Open a pull request from fix-rounding into master'), rv['Reason'])

    def agent(self, **a):
        "One propose call of the task's agent over /api/mcp: (its answer, was it an error)."
        from fastapi.testclient import TestClient
        from taskuary import config, guard, server
        srv = config.load()['server']
        hdr = {'X-Taskuary-Token': srv['agent_token'], guard.TASK_HDR: guard.task_proof(srv, self.tid)}
        with mock.patch.object(server, 'store', self.s):
            r = TestClient(server.app).post(f'/api/mcp?task={self.tid}', headers=hdr, json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
                                                                                          'params': {'name': 'propose', 'arguments': a}}).json()['result']
        return r['content'][0]['text'], r['isError']

    @pytest.mark.timeout(120)
    def test_a_push_is_one_road_the_agents_own_git_push_held_with_its_command(self):
        """The owner, 2026-12-01: "everything else should be one way always. show where it raised like everything else" - a push asked as a card
        (propose kind git, how push; a mark's push_direct) raises none and is told to run its own `git push`; that push to the default branch
        is held for his press on one card that shows the exact command."""
        self.fix()
        said, err = self.agent(kind='git', how='push', why='the rounding fix')
        self.assertTrue(err, said); self.assertIn('your own `git push`', said)
        with self.assertRaisesRegex(ValueError, 'your own `git push`'): landing.from_proposal(self.s, self.tid, {'action': 'push_direct', 'why': 'x'})
        self.assertFalse(landing.record(self.s, self.tid).get('proposal'), 'no landing card was raised')
        with mock.patch.object(shellgate, 'trusted', return_value=''):
            out = shellgate.check(self.s, self.tid, 'run1', 'git push origin master', cwd=self.cwd)
        self.assertEqual(out['hookSpecificOutput']['permissionDecision'], 'deny')
        [rv] = self.s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (self.tid,))
        p = json.loads(rv['DraftText'])
        self.assertEqual((p['action'], p['command']), ('shell_act', 'git push origin master'))

    def test_a_pull_request_is_kind_git_its_checkout_and_repository_found_for_it(self):
        """The HIPAA road took four calls for one PR: refused for no `cwd`, then for no `repo` - which the schema never named. Both default:
        the checkout he named, and the repository its origin pushes to."""
        from taskuary import proposals
        was = git(self.cwd, 'config', '--get', 'remote.origin.url')
        git(self.cwd, 'config', f'url.{was}.insteadOf', 'https://github.com/northwind/ledger.git')
        git(self.cwd, 'config', 'remote.origin.url', 'https://github.com/northwind/ledger.git')
        git(self.cwd, 'checkout', '-q', '-b', 'fix-rounding'); self.fix()
        said, err = self.agent(kind='git', how='pr', title='Keep cents in totals')
        self.assertFalse(err, said)
        [rv] = self.s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (self.tid,))
        p = proposals._draft(rv)
        self.assertEqual((p['action'], p['pr']['repo'], p['pr']['branch']), ('open_pr', 'northwind/ledger', 'fix-rounding'))

    def test_use_repo_takes_his_named_checkout_without_a_settings_visit(self):
        from taskuary import repochoice
        self.s.set_setting(repochoice.FOLDERS_KEY, self.scratch, 'owner')
        self.assertTrue(repochoice.allowed(self.s, self.cwd, self.tid)); self.assertFalse(repochoice.allowed(self.s, self.cwd))
