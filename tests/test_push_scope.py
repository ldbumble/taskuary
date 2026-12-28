from taskuary import gate, shellgate as sg
from tests.test_shell_gate import _git, walled_repo


def _kind(cwd, *refs, **more): return sg._push({'kind': 'ship', 'refs': list(refs), 'flags': [], 'to': '', 'command': 'git push', **more}, cwd)['kind']


def test_every_destination_a_push_names_is_read(walled_repo):
    s, tid, cwd, _, _ = walled_repo
    assert gate.judged(s, tid, 'git push origin main fix-export', cwd, shell='Bash')[3][0]['kind'] == 'ship'
    for refs in (['main', 'fix-export'], ['fix-export', 'main'], ['fix-export', 'fix-two:main'], ['refs/heads/*'], ['refs/heads/*:refs/heads/*'], ['tag', 'v1'], ['refs/tags/v1'], ['fix-export', 'HEAD:refs/tags/v1']):
        assert _kind(cwd, *refs) == 'ship', refs
    assert not gate.key({'kind': 'ship', 'refs': ['fix-export', 'main'], 'flags': [], 'to': ''}, cwd), 'no standing yes for a set'
    assert _kind(cwd, 'fix-export', command='git -c push.default=matching push origin fix-export') == 'ship'
    _git(cwd, 'branch', 'fix-two')              # ...a branch that is not there is judged unread, and asks
    for refs in (['fix-export'], ['fix-export', 'fix-two'], ['fix-export:fix-three'], ['refs/heads/fix-export']): assert _kind(cwd, *refs) == 'branch', refs


def test_an_unread_checkout_waits_but_for_a_branch_the_line_itself_creates(walled_repo, tmp_path):
    s, tid, cwd, _, _ = walled_repo
    a = {'kind': 'ship', 'refs': ['release-work'], 'to': '', 'moved': True, 'flags': []}
    bare = lambda a, cmd: sg._bare(a, cmd, cwd)
    assert bare(a, 'cd $D && git push origin release-work')['to'] == '?'
    line = 'git clone https://github.com/a/b b && cd b && git checkout -b {} && git push -u origin {}'
    assert not bare({**a, 'flags': ['-u']}, line.format('release-work', 'release-work')).get('here')
    assert bare({**a, 'refs': ['main']}, line.format('main', 'main'))['here'] and bare({**a, 'refs': ['x:main']}, line.format('x', 'x:main'))['here']
    assert bare({**a, 'flags': ['--force']}, line.format('release-work', 'release-work'))['here'] and bare({**a, 'refs': []}, line.format('x', ''))['here']


def test_a_branch_is_created_by_a_step_that_ran_never_by_words(tmp_path):
    def held(rest):
        line = 'git clone https://example.invalid/team/project project && cd project && ' + rest
        push, = [a for a in sg._outward(line) if a.get('refs') is not None]
        return bool(sg._bare(push, line, str(tmp_path)).get('here'))
    for l in ('git checkout -b fix-a && git commit -am z && git push -u origin fix-a', 'git switch --create fix-a && git push origin HEAD:fix-a', 'git checkout -b fix-a origin/main && git push origin fix-a',
              'git checkout -q -b "fix-a" && echo x > n && git add -A && git commit -m "add n; then (more) && done" && git push -q -u origin fix-a 2>&1 | tail -2'): assert not held(l), l
    for l in ('git push origin rel && git checkout -b rel', 'git commit -m "git checkout -b rel" && git push origin rel', 'echo "git checkout -b rel" && git push origin rel', '# git checkout -b rel\ngit push origin rel',
              'git checkout -b rel || git push origin rel', 'git checkout -b rel; git push origin rel', '(cd ../z && git checkout -b rel) && git push origin rel', 'false && git checkout -b rel; git push origin rel',
              '! git checkout -b rel && git push origin rel', 'git checkout -b rel && cd ../z && git push origin rel', 'git checkout -b rel && git push other rel', 'git checkout -b rel && git push origin other:rel',
              'git -C ../z checkout -b rel && git push origin rel', 'git checkout -b main && git push origin main', 'git checkout -b rel && git push origin main'): assert held(l), l


def test_new_branch_exception_only_covers_ordinary_publication(tmp_path):
    # Parse only. No shell command or network operation runs.
    line = 'git clone https://example.invalid/team/project project && cd project && git switch -c work && git commit -am "update totals" && '
    def classify(end):
        return [a['kind'] for a in sg.acts(line + end, str(tmp_path), gated=True, bare_git=True) if a.get('refs') is not None]
    assert classify('git push -u origin work') == []
    assert classify('git push origin :work') == ['destroy_repo']
    assert classify('git -C other push origin work') == ['ship']
    assert classify('git remote set-url origin https://example.invalid/team/other && git push origin work') == ['ship']
