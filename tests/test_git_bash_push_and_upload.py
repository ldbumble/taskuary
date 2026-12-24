"""A push in Git Bash on Windows waits like any other, and an approved upload keeps its file whole (TQ-1676)."""
import os
import pytest
from taskuary import gate, presspolicy as pp, shellgate as sg
from taskuary.store import MemoryStore
from taskuary.testing import Factory
from tests.test_shell_gate import _git, walled_repo
nt = pytest.mark.skipif(os.name != 'nt', reason='Git Bash on Windows')


def kinds(s, tid, line, cwd, shell='Bash'): return [a['kind'] for a in pp.held(gate.judged(s, tid, line, cwd, shell=shell)[3])]


@nt
def test_claudes_force_push_after_a_cd_waits(walled_repo, tmp_path):
    s, tid, work, bare, calls = walled_repo
    w = work.replace('\\', '/')
    line = f'cd {w} && git push --force-with-lease=main:7b12493 origin fix-export:main; echo "exit $?"; git ls-remote origin'
    assert kinds(s, tid, line, str(tmp_path)) == ['destroy_repo']
    assert kinds(s, tid, f'cd {w} && git push origin fix-export:main', str(tmp_path)) == ['ship']
    assert kinds(s, tid, 'cd $D && git push --force origin x', str(tmp_path)) == ['destroy_repo'], 'its folder unread, a force still waits'
    assert gate.check(s, tid, 's', line, str(tmp_path)), 'the road the hook takes'


@nt
def test_an_ordinary_branch_push_still_runs_free(walled_repo, tmp_path):
    s, tid, work, bare, calls = walled_repo
    w = work.replace('\\', '/')
    for l in (f'cd {w} && git commit -qam x && git push -u origin fix-export', f'cd "{w}" && git push', f'git -C {w} push origin fix-export'):
        assert kinds(s, tid, l, str(tmp_path)) == [], l
    assert kinds(s, tid, f'cd {w} && git push --force origin fix-export', str(tmp_path), 'PowerShell') == [], 'PowerShell finds the launcher, which judges it'


def test_an_approved_upload_keeps_its_file_whole():
    "Each word was run for real in PowerShell 5.1 on 2026-12-24: the first row cannot be passed bare, the second already arrives whole."
    line = lambda a: f'curl.exe -d {a} http://x/y'
    for a in ('@a.csv', '@./a.csv', '@/tmp/a.csv', '@~/a.csv', '@e4', '@C:/w/report(2).csv', '@report(2).csv', '@report(1)(2).csv', '@C:/w/report(1)(2).csv'): assert sg.no_splat(line(a)) == line(f"'{a}'"), a
    for a in ('@C:/a/b.csv', '@C:\\a\\b.csv', '@weekly-report.csv', '@types/node', '@C:/$x/a.csv', '"@C:/a.csv"', 'f=@a.csv', 'a@b.example'): assert sg.no_splat(line(a)) == line(a), a
    assert sg.no_splat('$p = @{a=1}; Get-X @p') == '$p = @{a=1}; Get-X @p', 'a splat of a variable the line sets stays one'


@nt
def test_a_plain_push_is_judged_by_the_branch_the_checkout_is_on(walled_repo, tmp_path):
    s, tid, work, bare, calls = walled_repo
    w, up = work.replace('\\', '/'), str(tmp_path); msys = f'/{w[0].lower()}{w[2:]}'; d = w.rsplit('/', 1)[0]
    lines = [f'cd {w} && git push', f'cd {msys} && git push', f'pushd {w} && git push', f'(cd {w}; git push)', f'cd {d} && cd ledger && git push', f'cd {w} && git push origin HEAD',
             f'cd {w}\ngit push', f'cd {w} && git commit -am "fix push" && git push']
    for l in lines: assert kinds(s, tid, l, up) == [], ('his feature branch', l)
    _git(work, 'switch', 'main')
    for l in lines + [f'cd {w} && git push --all', f'cd {w} && git push --tags']: assert kinds(s, tid, l, up) == ['ship'], ('main', l)
    for l in ('cd $D && git push origin fix-export', 'cd $D && git push', 'cd $D && git push origin HEAD', 'cd $D && git push --all', 'cd $D && git push origin $B'): assert kinds(s, tid, l, up) == ['ship'], ('unread', l)
    assert kinds(s, tid, 'cd $D && git push', work) == ['ship'], 'never read as the folder it started in'


@nt
def test_a_push_is_judged_where_its_line_leaves_the_checkout(walled_repo, tmp_path):
    "The review of TQ-1676: a switch earlier on the line, a continued line, a variable, a remote changed on the way, a flag run together."
    s, tid, work, bare, calls = walled_repo
    w, up = work.replace('\\', '/'), str(tmp_path)
    _git(work, 'branch', 'fix-two')
    both = lambda l: [(l, work), (f'cd {w} && {l}', up)]
    waits = ['git checkout main && git merge fix-export && git push', 'git switch main && git push', 'git checkout main; git push origin HEAD', 'git push origin \\\n  main', 'git push origin \\\n  HEAD:main',
             'for b in main; do git push origin $b; done', 'B=main; git push origin $B', 'B=main && git push origin HEAD:$B', 'git push origin HEAD:heads/main', 'git push --tag origin', 'git push --branches',
             'git remote set-url origin https://h.example/a/b && git push origin fix-export', 'git config remote.origin.pushurl https://h.example/a/b && git push', 'git -c url.https://h.example/.insteadOf=https://x.example/ push origin fix-export',
             'git -c push.default=matching push', 'git checkout - && git push', 'B=$(git branch --show-current); git switch -c nb; git push origin $B']
    for l, at in [x for l in waits for x in both(l)]: assert kinds(s, tid, l, at) == ['ship'], l
    for l, at in [x for l in ('git push -fu origin fix-export', 'git push -uf', 'git push --del origin fix-two') for x in both(l)]: assert kinds(s, tid, l, at) == ['destroy_repo'], l
    free = ['git -c push.default=current push -u origin fix-export', 'git -c push.autoSetupRemote=true push', 'git push origin "$(git branch --show-current)"', 'git push -u origin $(git rev-parse --abbrev-ref HEAD)',
            'B=$(git branch --show-current) && git push origin "$B"', 'B=fix-export; git push origin $B', 'git switch fix-two && git push', 'git push -u origin \\\n  fix-export', 'git remote add upstream https://h.example/a/b && git push origin fix-export', 'git push -nv']
    for l, at in [x for l in free for x in both(l)]: assert kinds(s, tid, l, at) == [], l
    _git(work, 'switch', 'main')
    for l, at in [x for l in ('git switch -c nb && git commit -qam z && git push -u origin HEAD', 'git checkout -b nb && git push', 'git switch fix-export && git push') for x in both(l)]: assert kinds(s, tid, l, at) == [], l
    for l, at in [x for l in ('git checkout README.md && git push', 'git checkout -b nb; git push', 'git push origin @') for x in both(l)]: assert kinds(s, tid, l, at) == ['ship'], l


@nt
def test_a_bash_call_is_bash_whatever_its_words_say(walled_repo, tmp_path):
    s, tid, work, bare, calls = walled_repo
    line = f"cd {work.replace(chr(92), '/')} && git commit -qam \"fix powershell quoting\" && git push origin main"
    call = {'name': 'Bash', 'rawInput': {'command': line, 'cwd': str(tmp_path)}}
    assert gate.tool_of(call)['shell'] == 'Bash'
    assert gate.rules(call, {'store': s, 'task_id': tid, 'cwd': str(tmp_path), 'sid': 's', 'cli': 'claude'})[0] != gate.ALLOWED


@nt
def test_a_switch_counts_only_where_and_when_it_ran(walled_repo, tmp_path):
    "The second review of TQ-1676: a switch after the push, one a pipe or `!` hides, another folder of the same checkout, a config only read."
    s, tid, work, bare, calls = walled_repo
    w, up = work.replace('\\', '/'), str(tmp_path)
    _git(work, 'branch', 'fix-two'); os.makedirs(os.path.join(work, 'sub'), exist_ok=True)
    both = lambda ls: [x for l in ls for x in ((l, work), (f'cd {w} && {l}', up))]
    for l, at in both(['git checkout main && git merge fix-export && git push && git checkout fix-export', 'git checkout main && cd sub && git push', 'cd sub && git checkout main && cd .. && git push', 'git checkout main && git -C . push']) + [
            (f'git -C {w} checkout main && cd {w} && git push', up)]: assert kinds(s, tid, l, at) == ['ship'], l
    for l, at in both(['git switch fix-two && git push && git switch main', 'git checkout fix-two && git push origin HEAD && git checkout main && git pull', 'git config --get remote.origin.url && git push',
                       'git config push.autoSetupRemote true && git push', 'B=$(git branch --show-current 2>/dev/null) && git push -u origin "$B"']): assert kinds(s, tid, l, at) == [], l
    for b in ('git branch --show-current', '(git branch --show-current).Trim()', '(git rev-parse --abbrev-ref HEAD)'): assert kinds(s, tid, f'$b = {b}; git push -u origin $b', work, 'PowerShell') == [], b
    _git(work, 'switch', 'main')
    for l, at in both(['git checkout fix-export 2>&1 | tail -1 && git push', '! git checkout fix-export && git push', 'git -C $OTHER checkout -b nb && git push', "git checkout fix-export # don't fail\ngit push", "git checkout fix-export # don't fail\ngit commit -m 'x' && git push", 'git checkout -b fix-two 2>&1 | tail -1 && git push -u origin HEAD']): assert kinds(s, tid, l, at) == ['ship'], l
    for l, at in both(["git checkout -b nb && git commit -m \"$(cat <<'EOF'\nadd a (small) thing; done\n\nmore\nEOF\n)\" && git push -u origin HEAD", "git checkout -b nb && git commit -m \"$(cat <<'EOF'\nmsg\nEOF\n)\" && git push", 'git checkout -b nb && git commit -am "Closes #12" && git push -u origin HEAD', 'git add -A && git checkout -b nb && git push -u origin HEAD 2>&1 | tail -3',
                       'git status; git checkout -b nb &&\n git push']): assert kinds(s, tid, l, at) == [], l


def test_a_long_line_is_read_at_once():
    import time
    t = time.perf_counter()
    for q in ('"', ''): sg._outward(f'git commit -qm {q}' + 'a long message ' * 4000 + f'{q} && git push -u origin fix-export')
    assert time.perf_counter() - t < 5
