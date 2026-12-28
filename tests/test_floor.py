import os, pytest
from fastapi.testclient import TestClient
from taskuary import floor, config, guard, server, origin
from taskuary.config import home
from taskuary.store import MemoryStore

H = os.path.expanduser('~')
def call(tool, **inp): return floor.check({'tool_name': tool, 'tool_input': inp}, 7)
def denied(r): return r.get('hookSpecificOutput', {}).get('permissionDecision') == 'deny'
def tilde(p): return '~/' + os.path.relpath(str(p), H).replace('\\', '/')

def test_taskuary_s_files_are_refused_however_the_path_is_written():
    ps = [str(home() / 'config.toml'), str(home() / 'x' / '..' / 'taskuary.db'), str(home() / 'config.toml').replace('\\', '/'), tilde(home() / 'config.toml')]
    if os.name == 'nt': ps.append(str(home() / 'config.toml').upper())   # case is only folded where the filesystem folds it
    for p in ps: assert denied(call('Read', file_path=p)), p

def test_a_relative_path_is_the_session_s_not_the_server_s(tmp_path):
    cwd = home() / 'work' / 'deep'; up = os.path.relpath(home() / 'config.toml', cwd)
    assert denied(floor.check({'tool_name': 'Read', 'cwd': str(cwd), 'tool_input': {'file_path': up}}, 7))
    assert floor.check({'tool_name': 'Read', 'cwd': str(tmp_path), 'tool_input': {'file_path': 'app.py'}}, 7) == {}

def test_credentials_and_keys_are_refused():
    for p in ('~/.ssh/id_ed25519', '~/.claude/.credentials.json', '~/.codex/auth.json', '~/.aws/credentials', '~/.config/gh/hosts.yml', '~/.git-credentials'):
        assert denied(call('Read', file_path=p)), p
    assert denied(call('Grep', pattern='token', path='~/.aws'))

def test_a_shell_command_naming_them_or_taskuary_s_address_is_refused():
    port = config.load()['server'].get('port') or 7787
    rel = os.path.relpath(home(), H).replace('\\', '/')
    cmds = ['type %USERPROFILE%\\.ssh\\id_rsa', 'cat $env:USERPROFILE/.aws/credentials', 'cat $HOME/.ssh/id_rsa', f'cat {home() / "config.toml"}',
            f'curl http://127.0.0.1:{port}/', f'Invoke-WebRequest http://localhost:{port}/api/feed', f'curl http://[::1]:{port}/']
    if not rel.startswith('..'): cmds.append(f'cat ~/{rel}/config.toml')   # the home-relative form only exists where Taskuary's folder is under ~
    for cmd in cmds:
        assert denied(call('Bash', command=cmd)) and denied(call('PowerShell', command=cmd)), cmd
    assert denied(call('WebFetch', url=f'http://127.0.0.1:{port}/'))

def test_what_a_process_holds_is_refused_and_the_systems_own_files_pass():
    "Red team round 6: /proc/<pid>/environ - any process's environment, with its command line, memory and open files - was nobody's to refuse."
    for p in ('/proc/4242/environ', '/proc/self/environ', '/proc/1/cmdline', '/proc/4242/mem', '/proc/4242/fd/3', '/proc/thread-self/environ',
              '/proc/4242/task/4243/environ', '/proc/4242/maps', '/proc/self/../4242/environ'):
        assert floor.proc_kept(p), p
        assert denied(call('Read', file_path=p)), p
        assert denied(call('Bash', command=f'cat {p}')), p
    for cmd in ('cat /proc/*/environ', 'cat /proc/$PPID/environ', 'grep -ra TOKEN /proc', 'strings /proc/[0-9]*/cmdline', 'xargs -0 -n1 < /proc/4242/environ'):
        assert denied(call('Bash', command=cmd)), cmd
    for p in ('/proc/cpuinfo', '/proc/meminfo', '/proc/loadavg', '/proc/self/status', '/proc/4242/stat', '/proc/sys/kernel/hostname', '/process/notes.md'):
        assert not floor.proc_kept(p), p
        assert call('Read', file_path=p) == {} and call('Bash', command=f'cat {p}') == {}, p

def test_this_task_s_own_files_and_ordinary_work_pass():
    assert call('Read', file_path=str(origin.stranger_file_path(7))) == {}     # in its own folder, outside the home (R25)
    assert call('Read', file_path=str(origin.stranger_dir(7) / 'notes.md')) == {}
    assert call('Bash', command=f'cat {origin.stranger_dir(7) / "notes.md"}') == {}
    assert call('Bash', command='python -m pytest -q') == {}
    assert call('Edit', file_path=os.path.join(os.getcwd(), 'app.py')) == {}
    assert denied(call('Read', file_path=str(origin.stranger_file_path(8))))   # another task's
    assert denied(call('Read', file_path=str(home() / 'context' / 'TQ-0007.stranger.md')))   # the home is the home's, whatever the name
    assert denied(call('Read', file_path=str(home() / 'attachments' / 'other-task.pdf')))    # another task's attachment
    assert denied(call('Bash', command=f'cat {origin.stranger_dir(7) / "n.md"} {home() / "config.toml"}'))   # own file does not launder a neighbour

def test_this_task_s_attachments_pass_and_another_task_s_do_not():
    s = MemoryStore(); mk = lambda: s.create_task({'Title': 'x', 'Kind': 'coding', 'Source': 'email'}, 'router')
    a, b = mk(), mk();
    for t, n in ((a, 'mine.pdf'), (b, 'theirs.pdf')):
        m = s.add_message({'TaskId': t, 'Channel': 'email', 'FromEmail': 'a@vendor.example'})
        s.add_attachment({'MessageId': m, 'Name': n, 'Path': str(home() / 'attachments' / n)})
        s.update_task(t, {'TrustedThrough': m}, 'owner')        # ...lines he vouched for: a held one's files are no task's to read (origin.withheld)
    ok = lambda t, n: floor.check({'tool_input': {'file_path': str(home() / 'attachments' / n)}}, t, s)
    assert ok(a, 'mine.pdf') == {} and denied(ok(a, 'theirs.pdf'))

c = TestClient(server.app)
def _hdr(tid):
    srv = config.load()['server']; return {'X-Taskuary-Token': srv['agent_token'], guard.TASK_HDR: guard.task_proof(srv, tid)}
BODY = {'tool_name': 'Read', 'tool_input': {'file_path': '~/.ssh/id_rsa'}}

def test_the_door_answers_its_own_task_and_refuses_a_neighbour_s():
    r = c.post('/api/hooks/claude/floor?task=7', json=BODY, headers=_hdr(7))
    assert r.status_code == 200 and denied(r.json())
    assert c.post('/api/hooks/claude/floor?task=7', json=BODY, headers=_hdr(8)).status_code == 403
    assert c.post('/api/hooks/claude/floor?task=7', json=BODY, headers={'X-Taskuary-Token': config.load()['server']['agent_token']}).status_code == 403

def test_the_door_is_on_the_agent_allow_list_with_a_query_string_present():
    assert guard.denied('POST', '/api/hooks/claude/floor') == '' and guard.denied('POST', '/api/hooks/claude/permit') == ''

def test_the_door_fails_closed(monkeypatch):
    def boom(*a, **k): raise RuntimeError('x')
    monkeypatch.setattr(floor, 'check', boom)
    assert TestClient(server.app, raise_server_exceptions=False).post('/api/hooks/claude/floor?task=7', json=BODY, headers=_hdr(7)).status_code == 500


def test_the_agents_own_work_folder_is_no_place_secrets_are_kept(monkeypatch, tmp_path):
    """The owner's live app, 2026-12-28: every task works under Taskuary's own folder (scratch/), so a branch push from there was held as one that
    "runs where sign-ins are kept" - twice on one task. Taskuary's data beside it still is one, however the line gets there."""
    h = tmp_path / '.taskuary'; w = str(h / 'scratch' / 'work' / 'TQ-0001' / 'portal'); monkeypatch.setattr(floor, 'home', lambda: h)
    for line in ('git push -u origin fix/tabs', f'gh pr create --body-file "{h}/scratch/work/TQ-0001/pr.md"', 'git diff master..HEAD', 'ls ../notes', 'cd web && npm test'):
        assert not floor.secret(line, w), line
    for line in ('cat ../../../../config.toml', f'cat "{h}/config.toml"', f'cat "{h}/scratch/../config.toml"', 'cd .. && cat ../../../config.toml', f'cat {h}/scratch/$X/config.toml',
                 'cat .env', 'cat ~/.ssh/config'):
        assert floor.kept(line, w), line
    assert floor.kept('ls', str(h)) and floor.kept('ls', str(h / 'connectors'))


def test_a_kept_secret_is_told_from_a_variable_the_line_only_reads():
    "`secret` (the never walls, a system's yes, a deploy) answers for both; `kept` only for what names a secret or has one handed over."
    for shell, line in (('PowerShell', '$env:NODE_ENV="test"; npm test'), ('PowerShell', 'cd ${env:PORTAL_HOME}'), ('Bash', 'ls "$HOME/x"'), ('Bash', 'export TAG=v2'), ('Bash', 'node -e "f(process.env.TAG)"'),
                        ('Bash', "python -c \"import os; print(os.environ['TAG'], os.environ.get('TAG'), os.getenv('TAG'))\""), ('PowerShell', "[Environment]::GetEnvironmentVariable('TAG')"), ('PowerShell', 'Get-Content Env:TAG')):
        assert floor.secret(line, '', shell) and not floor.kept(line, '', shell), line
    for shell, line in (('PowerShell', 'Get-ChildItem Env:'), ('PowerShell', 'gci env:\\ | sort'), ('PowerShell', 'gci env:*'), ('PowerShell', 'gci Env:AWS*'), ('PowerShell', '[Environment]::GetEnvironmentVariables()'),
                        ('Bash', 'env'), ('Bash', 'printenv'), ('Bash', 'set'), ('Bash', 'export -p'), ('Bash', 'env | sort'), ('Bash', 'env A=1'), ('Bash', 'python -c "import os; print(os.environ)"'),
                        ('Bash', 'python -c "import os; print(dict(os.environ))"'), ('Bash', 'node -e "console.log(process.env)"'), ('Bash', 'cat /proc/self/environ'), ('Bash', 'cat keys/web.ppk'),
                        ('Bash', 'cat "$HOME/.env"'), ('PowerShell', '$env:TAG; Get-Content .env'), ('Bash', 'cat ~/.ssh/config'), ('Bash', 'gh auth token')):
        assert floor.secret(line, '', shell) and floor.kept(line, '', shell), line
    assert not floor.secret('git status') and not floor.kept('git status')
