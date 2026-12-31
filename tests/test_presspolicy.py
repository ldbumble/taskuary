"""The owner's rulebook (taskuary/presspolicy.py), pinned by his own examples (2026-11-30): what runs, what waits for his press, what no yes moves."""
import pytest
from taskuary import presspolicy as pp

# his words, act kind -> outcome: a row changes only with the line in TABLE it pins
KINDS = [
    ('read', pp.RUN), ('write_local', pp.RUN), ('branch', pp.RUN), ('commit', pp.RUN), ('delete_local_task', pp.RUN),
    ('network_listed', pp.RUN), ('own_store', pp.RUN), ('private_fill', pp.RUN),
    ('delete_outside', pp.PRESS), ('overwrite_outside', pp.PRESS), ('destroy_repo', pp.PRESS), ('destroy_data', pp.PRESS), ('ship', pp.PRESS),
    ('post', pp.PRESS), ('send_connector', pp.PRESS), ('outside_tool_send', pp.PRESS), ('spend', pp.PRESS),
    ('dangerous_system', pp.PRESS), ('remote_run', pp.PRESS), ('cli_safety_ask', pp.PRESS), ('unknown', pp.PRESS), ('outside_folders', pp.PRESS), ('outside_wall', pp.PRESS), ('outside_sandbox', pp.PRESS), ('pay', pp.PRESS),
    ('delete_unread', pp.NEVER), ('own_data', pp.NEVER), ('own_skills', pp.NEVER), ('other_work', pp.NEVER), ('secret', pp.NEVER), ('signature', pp.NEVER), ('other_profile', pp.NEVER),
    ('stranger_drives', pp.NEVER), ('agent_script', pp.NEVER),
]


@pytest.mark.parametrize('kind,want', KINDS)
def test_each_kind_has_the_owners_outcome(kind, want):
    assert pp.outcome(kind) == want
    assert pp.decide([pp.act(kind, 'x')])[0] == want


def test_every_kind_is_pinned():
    assert {k for k, _ in KINDS} == set(pp.TABLE), 'a kind added to the table needs its row here'


def test_a_press_says_why_and_a_wall_says_the_way_on():
    for k, r in pp.TABLE.items():
        if r.outcome != pp.RUN: assert r.why.strip(), k
        if r.outcome == pp.NEVER: assert r.way_on.strip(), f'{k}: a no with no way on is a dead end'


def test_the_strictest_act_of_a_call_decides():
    assert pp.decide([]) == (pp.RUN, [])
    assert pp.decide([pp.act('read', 'a'), pp.act('commit', 'b')])[0] == pp.RUN
    o, top = pp.decide([pp.act('read', 'a'), pp.act('ship', 'push to main'), pp.act('commit', 'c')])
    assert o == pp.PRESS and [a['what'] for a in top] == ['push to main']
    assert pp.decide([pp.act('ship', 'x'), pp.act('secret', 'read keys')])[0] == pp.NEVER
    assert pp.decide([{'kind': 'nobody-knows', 'what': 'x'}])[0] == pp.PRESS, 'a kind nobody named holds'


def test_a_cli_safety_ask_is_never_run():
    for k in pp.TABLE:
        assert pp.decide([pp.act(k, 'x'), pp.act('cli_safety_ask', 'its own ask')])[0] != pp.RUN, k


class _Store:
    def __init__(self, rows=()): self.rows = list(rows)
    def _rows(self, *a): return [{'Detail': __import__('json').dumps(r)} for r in self.rows]


def test_a_standing_answer_never_moves_a_wall_or_the_clis_own_ask(monkeypatch):
    from taskuary import shellgate
    monkeypatch.setattr(shellgate, 'trusted', lambda *a: 'northwind/ledger')
    monkeypatch.setattr(shellgate, 'turn_of', lambda *a: 0)
    s = _Store()
    assert pp.answer(s, 1, [pp.act('ship', 'push to main', key='k1')])[0] == 'trusted'
    assert pp.answer(s, 1, [pp.act('secret', 'read keys', key='k2')]) == ('', '')
    assert pp.answer(s, 1, [pp.act('cli_safety_ask', 'its own ask', key='k3')]) == ('', '')
    s = _Store([{'keys': ['k3'], 'answer': 'approved', 'turn': 0, 'sig': pp._seal(1, ['k3'], 'approved', 0)}])
    monkeypatch.setattr(shellgate, 'trusted', lambda *a: '')
    assert pp.answer(s, 1, [pp.act('cli_safety_ask', 'its own ask', key='k3')]) == ('', ''), 'his earlier yes does not answer the CLI for him'
    assert pp.answer(s, 1, [pp.act('delete_outside', 'delete x', key='k3')])[0] == 'approved'


def test_a_payment_is_his_card_every_time_and_no_standing_yes_answers_it(monkeypatch):
    "The owner, 2026-12-11: a payment is a card he presses - never a trusted repo, his earlier yes to the same step, or a routine's Always approve."
    from taskuary import scopes, shellgate
    from taskuary.store import MemoryStore
    from taskuary.testing import Factory
    monkeypatch.setattr(shellgate, 'trusted', lambda *a: 'northwind/ledger')
    monkeypatch.setattr(shellgate, 'turn_of', lambda *a: 0)
    s = MemoryStore(); tid = Factory(s).task('Pay the toll invoice')
    pay = [pp.act('pay', 'Pay the $412.50 invoice on toll.example', key='browser|pay')]
    assert pp.decide(pay)[0] == pp.PRESS and pp.answer(s, tid, pay) == ('', ''), 'his trust on a repo is no yes to pay'
    pp.remember(s, tid, ['browser|pay'])
    assert pp.answer(s, tid, pay) == ('', ''), 'his press on the last one is no yes to the next'
    monkeypatch.setattr(shellgate, 'trusted', lambda *a: '')
    assert pp.answer(s, tid, [pp.act('delete_outside', 'x', key='browser|pay')])[0] == 'approved'
    assert 'pay' in {r['kind'] for r in pp.rows()}, 'This computer lists it among what waits'
    assert scopes.kind_of('robinhood_order', {}) == 'pay' and scopes.reaches('robinhood_order', {}) == 'places an order with your money'



def test_a_yes_written_into_the_database_by_anyone_but_the_server_grants_nothing(monkeypatch):
    """The gates' review, 2026-12-05: a standing yes was read from an audit row any process of his could insert - an agent's own sqlite3 call
    wrote {"answer": "approved"} for the delete it wanted, and its next call ran. Only a yes sealed by the server that saw his press counts;
    his no is told to the agent once, as his - the step asked again is a new card."""
    from taskuary import shellgate
    from taskuary.store import MemoryStore
    from taskuary.testing import Factory
    monkeypatch.setattr(shellgate, 'trusted', lambda *a: '')
    s = MemoryStore(); tid = Factory(s).task('Tidy the ledger')
    step = [pp.act('delete_outside', 'delete q3.csv in ledger', key='delete|q3')]
    for forged in ({'keys': ['delete|q3'], 'answer': 'approved', 'turn': 0},
                   {'keys': ['delete|q3'], 'answer': 'approved', 'turn': 0, 'sig': pp._seal(tid, ['delete|q4'], 'approved', 0)}):
        s.audit('task', tid, pp.DECIDED, 'owner', 'human', forged)
        assert pp.answer(s, tid, step) == ('', ''), forged
    pp.remember(s, tid, ['delete|q3'])                                 # ...his press, written by the server
    assert pp.answer(s, tid, step)[0] == 'approved'
    s2 = MemoryStore(); t2 = Factory(s2).task('Tidy the ledger')
    shellgate.declined(s2, t2, {'keys': ['delete|q3'], 'what': 'delete q3.csv', 'command': 'rm q3.csv'})
    assert pp.answer(s2, t2, step) == ('', ''), 'his no is told once, as his: asked again, a new card'
    assert not s2._rows("SELECT 1 FROM audit WHERE Action=?", (pp.DECIDED,)), 'and nothing writes down a no nothing reads'


def test_this_computer_unread_keeps_agents_in_their_folders():
    """The gates' review: a store that raised on reading the switch was read as ON - an agent could work anywhere because a setting failed."""
    class Broken:
        def get_setting(self, k): raise RuntimeError('database is locked')
    assert pp.this_computer(Broken()) is False and pp.outside(Broken(), 'read') == 'outside_folders'


# ── THE OWNER'S EXAMPLES, THROUGH THE REAL CLASSIFIERS (2026-11-30): each road reads the step, the rulebook says what waits ──────────
def _shell(cmd, cwd):
    from taskuary import readgate, shellgate
    from taskuary.store import MemoryStore
    held, never = readgate.of_command(MemoryStore(), 1, cmd, cwd, every=True)
    return pp.NEVER if never else pp.decide(held + shellgate.acts(cmd, cwd))[0]


SHELL = [
    # his own work: branches, worktrees, commits, a feature branch pushed - "create a new branch i don't care about"
    ('git checkout -b feature/totals', pp.RUN), ('git worktree add ../wt -b fix/rounding', pp.RUN), ('git commit -am "Round the totals"', pp.RUN),
    ('git push origin feature/totals', pp.RUN), ('git push -u origin HEAD:fix/rounding', pp.RUN), ('git branch -d merged-work', pp.RUN),
    ('git clean -n', pp.RUN), ('git status', pp.RUN), ('rm -rf ./build', pp.RUN), ('cat ~/notes.txt', pp.RUN), ('curl -s https://docs.northwind.example/a', pp.RUN),
    ('sqlite3 ledger.db "SELECT count(*) FROM rows"', pp.RUN),
    # "only real dangerous things need approval" (the owner, 2026-12-01): a build, an install, a fetch, a script, a database change he asked for
    ('npm run build', pp.RUN), ('npm.cmd run build', pp.RUN), ('pip install requests', pp.RUN), ('python sync.py', pp.RUN),
    ('curl -X POST https://api.vendor.example/rows -d a=1', pp.RUN), ('sqlcmd -S db9.northwind.example -i sql/grant_reports.sql', pp.RUN),
    ('sqlcmd -S db9.northwind.example -Q "UPDATE rows SET paid=1 WHERE id=4"', pp.RUN), ('psql -c "DELETE FROM invoices WHERE id=9"', pp.RUN),
    ('psql -c "INSERT INTO rows VALUES (1)"', pp.RUN), ('sqlcmd -Q "CREATE TABLE t (a int)"', pp.RUN),
    # ships (#2) and speaks (#3)
    ('git push origin main', pp.PRESS), ('git push origin master', pp.PRESS), ('git push', pp.PRESS), ('gh pr merge 12 --squash', pp.PRESS),
    ('gh release create v1.2.0', pp.PRESS), ('npm publish', pp.PRESS), ('gh pr create --fill', pp.PRESS), ('gh pr comment 3 --body "Done"', pp.PRESS),
    ('gh issue create --title "Totals"', pp.PRESS),
    # ...a branch goes free only to its own origin (his live task, 2026-12-06: a branch pushed by URL to another person's fork ran unpressed)
    ('git -c core.hooksPath=NUL push https://github.com/someone-else/ledger.git HEAD:refs/heads/fix', pp.PRESS),
    ('git push git@github.com:someone-else/ledger.git fix', pp.PRESS), ('git push upstream fix', pp.PRESS), ('git push ../other fix', pp.PRESS),
    ('git -c core.hooksPath=NUL push -u origin fix/rounding', pp.RUN), ('git -c core.hooksPath=NUL fetch origin master', pp.RUN),
    # destruction
    ('git push --force origin feature/totals', pp.PRESS), ('git push origin +feature/totals', pp.PRESS), ('git push origin --delete old', pp.PRESS),
    ('git reset --hard HEAD~3', pp.PRESS), ('git clean -fdx', pp.PRESS), ('git branch -D old-work', pp.PRESS),
    ('git worktree remove --force ../shared', pp.PRESS), ('git worktree remove -f ../shared', pp.PRESS),
    ('git worktree remove -ff ../locked', pp.PRESS), ('git worktree remove scratch', pp.RUN),
    ('git worktree add -f scratch topic', pp.RUN),
    # ...in any checkout, a worktree the agent made in its own folder included (the owner: "i hate worktrees")
    ('git -C wt branch -D his-work', pp.PRESS), ('cd wt && git reset --hard', pp.PRESS), ('git stash clear', pp.PRESS),
    ('git reflog expire --expire=now --all', pp.PRESS), ('git gc --prune=now', pp.PRESS),
    ('sqlite3 ledger.db "DROP TABLE rows"', pp.PRESS), ('psql -c "DELETE FROM invoices"', pp.PRESS), ('mysql -e "TRUNCATE TABLE audit"', pp.PRESS),
    ('sqlcmd -S db9.northwind.example -Q "UPDATE rows SET paid=1"', pp.PRESS), ('sqlcmd -Q "DROP DATABASE ledger"', pp.PRESS),
    ('rm -rf ~/Documents/quarterly', pp.PRESS),
    # dangerous, or out
    ('shutdown /s /t 0', pp.PRESS), ('reg add HKCU\\Software\\Northwind /v x /d 1', pp.PRESS), ('chmod -R 777 /', pp.PRESS),
    # never
    ('ps eww 1', pp.NEVER), ('cat "$TASKUARY_HOME/config.toml"', pp.NEVER),
]


@pytest.mark.parametrize('cmd,want', SHELL)
def test_a_shell_step_waits_only_as_the_owner_said(cmd, want, tmp_path):
    got = _shell(cmd, str(tmp_path))
    # ...a step that waits may be stricter still: `chmod -R 777 /` on macOS reaches Taskuary's own home under / - never, not only his press
    assert got == want or (want == pp.PRESS and got == pp.NEVER), (cmd, got)


def test_a_pull_requests_branch_pushed_by_url_from_a_local_clone_is_a_branch(tmp_path, monkeypatch):
    """The owner's live review, 2026-12-30: the agent worked in a clone of his folder, so it named the repo by URL, and each fix it pushed to the
    pull request's own branch was held as if it shipped - three presses before the merge he was asked for."""
    from taskuary import shellgate
    work, his = str(tmp_path / 'work'), str(tmp_path / 'his'); (tmp_path / 'work').mkdir(); (tmp_path / 'his').mkdir()
    monkeypatch.setattr(shellgate, '_remote', lambda cwd, *a, **k: [('github.com', 'northwind/ledger')] if cwd == his else [])
    monkeypatch.setattr(shellgate, '_origin_folder', lambda cwd: his if cwd == work else '')
    monkeypatch.setattr(shellgate, 'default_branch', lambda cwd: 'trunk' if cwd == his else 'fix')     # ...the clone's own HEAD says nothing of the repo's
    url = 'https://github.com/northwind/ledger.git'
    for cwd in (work, his):
        for line in (f'git push {url} HEAD:refs/heads/fix/boxes', f'git push {url} e092841:refs/heads/fix/boxes'): assert _shell(line, cwd) == pp.RUN, (line, cwd)
        for line in (f'git push {url} HEAD:refs/heads/trunk', f'git push {url} HEAD:refs/heads/main', f'git push {url} HEAD:refs/tags/v1', f'git push --force {url} HEAD:refs/heads/fix/boxes',
                     f'git push {url} :refs/heads/fix/boxes', 'git push https://github.com/someone-else/ledger.git HEAD:refs/heads/fix/boxes',
                     'git push https://gitlab.com/northwind/ledger.git HEAD:refs/heads/fix/boxes'): assert _shell(line, cwd) == pp.PRESS, (line, cwd)


def test_a_file_written_outside_runs_and_one_of_his_written_over_waits(tmp_path, monkeypatch):
    import tempfile
    from taskuary import readgate
    from taskuary.store import MemoryStore
    his = tmp_path.parent / f'{tmp_path.name}-his'; his.mkdir(); (his / 'plan.md').write_text('x')
    monkeypatch.setattr(tempfile, 'gettempdir', lambda: str(tmp_path / 'tmp'))      # ...the test's folders stand in for his, outside temp
    s, work = MemoryStore(), str(tmp_path)
    outcome = lambda p, whole: pp.decide(readgate.judge(s, 1, [str(p)], work, write=True, replaces=whole, every=True)[0])[0]
    assert outcome(his / 'new.md', True) == pp.RUN and outcome(his / 'plan.md', False) == pp.RUN
    assert outcome(his / 'plan.md', True) == pp.PRESS


def test_the_browser_judge_only_classifies_and_paying_is_his_press():
    from taskuary import browsergate as bg
    v = lambda kind: {'big': True, 'kind': kind, 'sure': True, 'irreversible': True}
    assert [pp.outcome(bg.kind_of(v(k))) for k in ('money', 'private', 'speaks', 'deletes')] == [pp.PRESS, pp.RUN, pp.PRESS, pp.PRESS]
    assert pp.outcome(bg.kind_of({'big': False, 'sure': True, 'irreversible': False})) == pp.RUN
    assert pp.outcome(bg.kind_of({})) == pp.PRESS, 'no verdict holds'


# WHAT A SCRIPT DOES IS READ FROM ITS FILE (the owner, 2026-12-01: a grant script's card - "these 2 should never happen"): a script he asked
# for runs; one whose statements destroy data waits, whichever flag names it
@pytest.mark.timeout(60)
def test_a_database_script_waits_only_where_it_destroys_data(tmp_path):
    (tmp_path / 'sql').mkdir()
    (tmp_path / 'sql' / 'grant.sql').write_text('GRANT SELECT ON rows TO reports;\nGO\nUPDATE rows SET paid=1 WHERE id=4\n')
    (tmp_path / 'sql' / 'wipe.sql').write_text('USE ledger\nGO\nDELETE FROM rows\nGO\n')
    assert _shell('sqlcmd -S db9.northwind.example -i sql/grant.sql', str(tmp_path)) == pp.RUN
    assert _shell('sqlcmd -S db9.northwind.example -i sql/grant.sql,sql/wipe.sql', str(tmp_path)) == pp.PRESS
    assert _shell('psql -f sql/wipe.sql', str(tmp_path)) == pp.PRESS


@pytest.mark.timeout(60)
def test_the_rows_this_computer_shows_are_the_rulebooks():
    rows = {r['kind']: r for r in pp.rows()}
    assert set(rows) == {k for k, r in pp.TABLE.items() if r.outcome != pp.RUN} - {'cli_safety_ask'} and 'pay' in rows
    assert all(r['why'] == pp.why(k) and r['outcome'] == pp.outcome(k) for k, r in rows.items())


# THIS COMPUTER (the owner, 2026-12-01: "card for local machine where you can turn off ... but on by default"): on, a read or a write outside the
# task's folders runs; off, it is his card. Secrets are never either way, and a file of his written over waits either way
def test_this_computer_on_by_default_lets_agents_read_anywhere_and_off_keeps_them_in_their_folders(tmp_path):
    from taskuary import readgate
    from taskuary.store import MemoryStore
    s = MemoryStore()
    tid = s.create_task({'Title': 'Read the budget', 'Kind': 'general', 'Status': 'open'}, 'owner')
    work = tmp_path / 'work'; work.mkdir()
    f = 'C:/Users/alex/Documents/q3-budget.csv'                     # ...his own folder, outside the temp folder every run may read
    assert pp.this_computer(s) and readgate.judge(s, tid, [f], str(work)) == ([], ''), 'on by default: a read anywhere runs'
    assert readgate.judge(s, tid, [f], str(work), write=True) == ([], ''), 'and a new file written there'
    s.set_setting(pp.THIS_COMPUTER, '0', 'owner')
    held, never = readgate.judge(s, tid, [f], str(work))
    assert not never and [a['kind'] for a in held] == ['outside_folders'] and held[0]['folder'], held
    assert [a['kind'] for a in readgate.judge(s, tid, [f], str(work), write=True)[0]] == ['outside_folders']
    s.set_setting(pp.THIS_COMPUTER, '1', 'owner')
    assert readgate.judge(s, tid, [f], str(work)) == ([], '')


def test_one_call_is_decided_once(tmp_path):
    "A held ACP call met the rulebook four times and the standing answers twice (gate.tool_call, gate.check, shellgate.check): once each now."
    from unittest import mock
    from taskuary import gate
    from taskuary.store import MemoryStore
    s = MemoryStore(); t = s.create_task({'Title': 'Tidy the branch', 'Kind': 'coding'}, 'owner')
    n, d, a = {'decide': 0, 'answer': 0}, pp.decide, pp.answer
    def counted(k, f): return lambda *x, **kw: n.update({k: n[k] + 1}) or f(*x, **kw)
    with mock.patch.object(pp, 'decide', counted('decide', d)), mock.patch.object(pp, 'answer', counted('answer', a)):
        got = gate.tool_call({'toolCallId': 'c1', 'kind': 'execute', 'title': 'x', 'rawInput': {'command': 'git reset --hard HEAD~3'}},
                             {'store': s, 'task_id': t, 'cwd': str(tmp_path), 'sid': 's1'})
    assert got[0] == gate.HELD and n == {'decide': 1, 'answer': 1}, n


def test_a_command_run_on_another_computer_waits_for_his_press(tmp_path):
    """F15 (the owner's yes, 2026-12-16): an agent's shell ran remote PowerShell at a production server with no card - only the wall's account
    stopped it. A command run on another computer waits for his press, whatever it does there; the same tools run on this one."""
    for cmd in ('Invoke-Command -ComputerName web01.northwind.example -ScriptBlock { Get-Service }', 'icm -cn web01 { hostname }',
                'Enter-PSSession web01', 'winrs -r:web01 ipconfig', 'psexec \\\\web01 cmd /c dir', 'ssh deploy@web01.northwind.example "systemctl status app"',
                'schtasks /query /s web01', 'wmic /node:web01 process list'):
        assert _shell(cmd, str(tmp_path)) == pp.PRESS, cmd
    for cmd in ('Invoke-Command -ScriptBlock { Get-Date }', 'schtasks /query', 'ssh-keygen -l -f key.pub', 'Get-Service'):
        assert _shell(cmd, str(tmp_path)) == pp.RUN, cmd
