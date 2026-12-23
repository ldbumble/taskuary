"""A SYSTEM HE APPROVED FOR A TASK IS READ THERE WITHOUT ASKING (the owner, 2026-12-18): one press on a system grants reading there for the
rest of that task; every write, change, delete, send, install and deploy is still its own card; a secret always is; and a call under the
grant still waits behind a card of its task (locked rule 3). Through the real readers of a line - nothing here stands in for them - and the
real store and press route; only the run itself (serve.run) is stood in. The people and computers are invented."""
import json
import os
import sys
import time
from unittest.mock import patch
import pytest
from taskuary import gate, server, shellgate, systemaccess as access, serve, presspolicy
from test_bulk_card import world

SHELL = 'PowerShell' if os.name == 'nt' else 'Bash'
FAR = 'ssh build.northwind.example '


def approve(s, tid, folder, cmd, reusable=True):
    rid = shellgate.command_for(s, tid, cmd, str(folder))['review']
    shown = json.loads(s.get_review(rid)['DraftText'])
    assert shown.get('system_offer'), shown
    body = server.DecideBody(verb='approve', shown=shown, approve_system=reusable)
    result = server.press_review(s, rid, body)
    assert result['ok'], result
    return rid, shown, body


@pytest.fixture
def ordinary():
    with patch.object(serve, 'run', return_value=(0, 'ok', None)) as runner:
        yield runner


def asked(s, tid, folder, cmd):
    "The card command `cmd` is held as - never run, and never one a system's yes rides on."
    got = shellgate.command_for(s, tid, cmd, str(folder))
    assert got.get('review') and 'done' not in got, (cmd, got)
    assert s.get_review(got['review'])['Status'] == 'pending' and not json.loads(s.get_review(got['review'])['DraftText']).get('system_offer'), cmd
    return got['review']


READS = ['git status', 'git log --oneline -5', 'git diff HEAD~1', 'Get-ChildItem', 'hostname', 'dir',
         'Get-Process | Sort-Object CPU | Select-Object -First 5', 'sqlcmd -S db.northwind.example -Q "SELECT name FROM sys.tables"']
WRITES = ['git commit -m wip', 'git checkout main', 'Set-Content notes.txt hello', 'echo hello > notes.txt', 'npm install left-pad',
          'python -m pip install requests', 'Restart-Service spooler', 'New-Item draft.txt',
          'sqlcmd -S db.northwind.example -Q "UPDATE ledger SET paid=1 WHERE id=7"']
SECRETS = ['Get-Content id_rsa', 'Get-Content .env', 'Get-ChildItem Env:', 'Get-Clipboard', 'printenv', 'cat deploy/server.pem',
           'Select-String -Path C:/Users/alex/.aws/credentials -Pattern key', 'gh auth token']
SCRIPTS = ['python report.py --month 11', 'node sync.js', './deploy.sh', 'powershell -File nightly.ps1', 'bash tools/check.sh', 'npm run build',
           'python -c "import shutil; shutil.rmtree(\'out\')"', 'sudo python3 report.py', FAR + './deploy.sh', FAR + 'python3 report.py']


def test_one_press_on_a_system_and_every_read_there_runs_with_no_card(tmp_path, ordinary):
    s, tid = world('coding')
    approve(s, tid, tmp_path, 'Get-Date')
    for n, cmd in enumerate(READS, 2):
        got = shellgate.command_for(s, tid, cmd, str(tmp_path))
        assert got.get('done') == '1 of 1 done', (cmd, got)
        assert ordinary.call_count == n and not s._rows("SELECT 1 FROM review WHERE Status='pending'"), cmd


def test_a_write_a_change_or_an_install_there_is_still_its_own_card_every_time(tmp_path, ordinary):
    s, tid = world('coding')
    approve(s, tid, tmp_path, 'Get-Date')
    for cmd in WRITES:
        asked(s, tid, tmp_path, cmd)
        assert shellgate.command_for(s, tid, cmd, str(tmp_path)).get('review'), f'{cmd}: asked again the second time'
    assert ordinary.call_count == 1


def test_a_script_is_its_own_card_every_time_for_its_writes_are_not_on_its_line(tmp_path, ordinary):
    "One approval does not cover everything: what a script, a language's own code or a runner's task writes cannot be read from the line."
    s, tid = world('coding')
    approve(s, tid, tmp_path, 'Get-Date'); approve(s, tid, tmp_path, FAR + 'uptime')
    for cmd in SCRIPTS:
        assert not access.prepare(s, tid, cmd, str(tmp_path)), f'{cmd}: rode on the system\'s yes'
        asked(s, tid, tmp_path, cmd)
    for cmd in ('cat report.py', 'git log -- tools/check.sh', 'Get-Content nightly.ps1'):       # ...reading a script is a read
        assert shellgate.command_for(s, tid, cmd, str(tmp_path)).get('done') == '1 of 1 done', cmd
    assert ordinary.call_count == 5


def test_a_secret_is_always_a_card(tmp_path, ordinary):
    s, tid = world('coding')
    approve(s, tid, tmp_path, 'Get-Date')
    for cmd in SECRETS: asked(s, tid, tmp_path, cmd)
    keys = os.path.join(os.path.expanduser('~'), '.ssh'); os.makedirs(keys, exist_ok=True)
    assert not access.prepare(s, tid, 'Get-ChildItem', keys), 'a listing run where his keys are kept rode on the grant'
    assert ordinary.call_count == 1


def test_another_computer_is_its_own_system_read_by_its_tools_grammar(tmp_path, ordinary):
    s, tid = world('coding')
    assert access.target(FAR + 'uptime')[:2] == ('ssh', 'build.northwind.example')
    assert access.target('ssh -p 2222 erin@build.northwind.example uptime') == ('ssh', 'build.northwind.example:2222', 'erin')
    assert access.target('Invoke-Command -ComputerName REPORTS-01 { Get-Date }')[:2] == ('invoke-command', 'reports-01')
    for line in ['ssh -o ProxyCommand=nc build.northwind.example uptime', 'Invoke-Command -ComputerName REPORTS-01 -Credential $c { Get-Date }',
                 'Invoke-Command -ComputerName REPORTS-01,REPORTS-02 { Get-Date }', FAR + 'uptime; ssh ledger.northwind.example uptime']:
        assert not access.target(line), line
    _, shown, _ = approve(s, tid, tmp_path, FAR + 'uptime')
    assert shown['system_offer']['system'] == 'build.northwind.example'
    for cmd in ('df -h', 'cat /var/log/app.log', 'systemctl status app'):
        assert shellgate.command_for(s, tid, FAR + cmd, str(tmp_path)).get('done') == '1 of 1 done', cmd
    for cmd in ('rm /var/log/app.log', 'cat .env', 'git pull', 'printenv', 'systemctl status app > /tmp/out'): asked(s, tid, tmp_path, FAR + cmd)
    assert not access.prepare(s, tid, 'ssh ledger.northwind.example uptime', str(tmp_path)), 'another computer rode on this one\'s yes'
    assert not access.prepare(s, tid, 'Get-Date', str(tmp_path)), 'this computer rode on another one\'s yes'
    assert ordinary.call_count == 4


def test_a_granted_call_still_waits_behind_a_card_of_its_task(tmp_path, ordinary):
    "Locked rule 3: a call that arrives while a card of its task waits - a read, a command - waits at its own call; no command runs."
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'contract'))
    from test_a_second_call_waits_at_its_own_call_contract import World, Call
    with World() as w:
        approve(w.s, w.tid, tmp_path, 'Get-Date')
        waiting = w.standing()
        call = Call(w, lambda: w.tool('propose', kind='command', text='Get-Location', cwd=str(tmp_path)))
        assert call.stays(1.5) and ordinary.call_count == 1, 'a command ran while a card of its task waited'
        assert w.s.get_review(waiting)['Status'] == 'pending'
        w.press(waiting)
        end = time.time() + 20
        while call.t.is_alive() and time.time() < end: time.sleep(.05)
        assert ordinary.call_count == 2 and '1 of 1 done' in str(call.out), call.out


def test_run_once_of_an_exact_line_still_runs_again_on_that_task(tmp_path, ordinary):
    "His yes to an exact line at the CLI's own shell call is remembered for the task, as before the grant: the same line is not asked twice."
    s, tid = world('coding')
    assert gate.check(s, tid, 'sess', FAR + 'uptime', str(tmp_path), 'Bash')
    rid = s._rows("SELECT ReviewId FROM review WHERE Status='pending'")[0]['ReviewId']
    shown = json.loads(s.get_review(rid)['DraftText'])
    assert server.press_review(s, rid, server.DecideBody(verb='approve', shown=shown))['ok']
    assert not access.active(s, tid, shown.get('system_offer')), 'Run once issued a grant'
    assert not gate.check(s, tid, 'sess', FAR + 'uptime', str(tmp_path), 'Bash'), 'the same exact approved line asked again'
    assert gate.check(s, tid, 'sess', FAR + 'df -h', str(tmp_path), 'Bash'), 'another line rode on a yes to one line'


def test_the_cli_road_hears_what_came_of_it_whole(tmp_path, ordinary):
    "The CLI's own shell call under a grant is answered as a pressed call is - done, with all it printed - never a cut dump of a record."
    s, tid = world('coding')
    approve(s, tid, tmp_path, FAR + 'uptime')
    ordinary.return_value = (0, 'line of the log\n' * 400, None)
    tc = {'name': SHELL, 'toolCallId': 'call-7', 'rawInput': {'command': FAR + 'cat /var/log/app.log'}}
    answer, words = gate.rules(tc, {'task_id': tid, 'store': s, 'cwd': str(tmp_path), 'sid': 'session'})
    assert answer == gate.REFUSED and gate.press_state(words) == 'completed'
    assert words.count('line of the log') == 400 and "{'" not in words, words[:300]


def test_grant_once_revoke_lifetime(tmp_path, ordinary):
    s, tid = world('coding')
    cmd = 'Write-Output sample'
    approve(s, tid, tmp_path, cmd, False)
    assert not presspolicy._yes(s, tid)
    rid, shown, body = approve(s, tid, tmp_path, cmd)
    grant = access.active(s, tid, shown['system_offer'])
    assert grant and not presspolicy._yes(s, tid)
    before = ordinary.call_count
    got = shellgate.command_for(s, tid, 'Get-Date', str(tmp_path))
    assert got['done'] == '1 of 1 done'
    assert ordinary.call_count == before + 1
    assert not s._rows("SELECT * FROM review WHERE Status='pending'")
    assert access.end(s, tid, grant['id'])
    assert not access.active(s, tid, shown['system_offer'])
    server.press_review(s, rid, body)
    assert not access.active(s, tid, shown['system_offer'])
    _, other, _ = approve(s, tid, tmp_path, cmd)
    assert not access.end(s, tid, grant['id'])
    assert access.active(s, tid, other['system_offer'])
    s.update_task(tid, {'Status': 'done'}, 'owner')
    s.update_task(tid, {'Status': 'open'}, 'owner')
    assert not access.active(s, tid, other['system_offer'])


def test_automatic_batch_and_redelivery(tmp_path, ordinary):
    s, tid = world('coding')
    approve(s, tid, tmp_path, 'Get-Date')
    args = dict(kind='command', cwd=str(tmp_path), items=[{'text': 'Get-Date'}, {'text': 'Get-Location'}])
    result = access.automatic(s, tid, args, 'call')
    assert result['done'] == '2 of 2 done'
    assert access.automatic(s, tid, args, 'call') == result
    assert ordinary.call_count == 3
    args['items'][1]['text'] = 'Get-Date'
    with pytest.raises(ValueError): access.automatic(s, tid, args, 'call')
    assert len(access.history(s, tid)['runs']) == 2


def test_protected_effects_cannot_use_system():
    for effect in ('destroy_data', 'post', 'pay', 'cli_safety_ask', 'outside_wall', 'delete_local_task'):
        assert not presspolicy.system_eligible([{'kind': 'remote_run'}, {'kind': effect}])

def test_no_reuse_for_account_task_or_changed_identity(tmp_path, ordinary, monkeypatch):
    s, tid = world('coding')
    rid, shown, _ = approve(s, tid, tmp_path, 'Get-Date')
    other = s.create_task({'Title': 'Other work', 'OriginBase': 'owner', 'Status': 'open'}, 'owner')
    assert not access.prepare(s, other, 'Get-Location', str(tmp_path))
    monkeypatch.setattr(access, 'target', lambda *_: ('local', 'EXAMPLE', 'another'))
    assert not access.prepare(s, tid, 'Get-Date', str(tmp_path))
    monkeypatch.setattr(access, 'target', lambda *_: ('local', 'SECOND', 'tester'))
    assert not access.prepare(s, tid, 'Get-Date', str(tmp_path))
    assert ordinary.call_count == 1


def test_copied_issue_cannot_resurrect_ended_decision(tmp_path, ordinary):
    s, tid = world('coding')
    _, shown, _ = approve(s, tid, tmp_path, 'Get-Date')
    issue = s._one("SELECT Detail FROM audit WHERE Action='system_access'")['Detail']
    offer = shown['system_offer']
    assert access.end(s, tid, access.active(s, tid, offer)['id'])
    s.audit('task', tid, access.ACTION, 'owner', 'human', json.loads(issue))
    assert not access.active(s, tid, offer)


def test_issue_failure_runs_only_once(tmp_path, ordinary):
    s, tid = world('coding')
    with patch.object(access, '_write', side_effect=OSError):
        rid, shown, _ = approve(s, tid, tmp_path, 'Get-Date')
    assert not access.active(s, tid, shown['system_offer'])
    assert s.get_review(rid)['AccessError']
    assert ordinary.call_count == 1


def test_end_pins_waiting_work_to_original_grant(tmp_path, ordinary):
    s, tid = world('coding')
    rid, shown, _ = approve(s, tid, tmp_path, 'Get-Date')
    offer = shown['system_offer']
    first = access.active(s, tid, offer)
    def end(*args, **kwargs):
        access.end(s, tid, first['id'])
        access.issue(s, tid, rid, offer)
        return 1, 'failed', None
    ordinary.side_effect = end
    result = access.automatic(s, tid, dict(kind='command', cwd=str(tmp_path),
                               items=[{'text': 'Get-Date'}, {'text': 'Get-Location'}]))
    assert [r['execution'] for r in result['results']] == ['failed', 'skipped']
    assert ordinary.call_count == 2


def test_bulk_exclusion_and_revoke_before_second_start(tmp_path, ordinary):
    from taskuary import agenttools, bulkcard
    s, tid = world('coding')
    agenttools._many(s, tid, 'propose', dict(kind='command', cwd=str(tmp_path),
                      items=[{'text': 'Get-Date'}, {'text': 'Get-Location'}, {'text': 'Write-Output third'}]), {})
    rows = s._rows('SELECT * FROM review ORDER BY ReviewId')
    drawn = {str(r['ReviewId']): {'card': json.loads(r['DraftText'])} for r in rows}
    def revoke(*args, **kwargs):
        grant, = access.history(s, tid)['grants']
        access.end(s, tid, grant['id'])
        return 0, 'ok', None
    ordinary.side_effect = revoke
    with patch.object(bulkcard, 'told'):
        st = bulkcard.run(s, rows[0]['Batch'], skip=[rows[0]['ReviewId']], wait=True, drawn=drawn, approve_system=True)
    assert ordinary.call_count == 1
    assert st['left'] == st['done'] == st['failed'] == 1
    assert not access.history(s, tid)['grants']


@pytest.mark.parametrize('reusable', [False, True])
def test_changed_second_step_refuses_the_whole_card(tmp_path, ordinary, reusable):
    s, tid = world('coding')
    ids = [shellgate.command_for(s, tid, 'Write-Output ' + word, str(tmp_path))['review']
           for word in ('first', 'second')]
    shown = {str(i): json.loads(s.get_review(i)['DraftText']) for i in ids}
    assert all(p.get('system_offer') for p in shown.values())
    shown[str(ids[1])]['command'] = 'Write-Output older'
    body = server.DecideBody(verb='approve', steps=ids, shown=shown[str(ids[0])],
                             shown_steps=shown, approve_system=reusable)
    for _ in range(2):
        with pytest.raises(server.HTTPException) as refused:
            server.press_review(s, ids[0], body)
        assert refused.value.status_code == 409
        assert [s.get_review(i)['Status'] for i in ids] == ['pending', 'pending']
        ordinary.assert_not_called()


def test_changed_long_command_and_reopen_before_press(tmp_path, ordinary):
    s, tid = world('coding')
    text = 'Write-Output ' + 'a' * 500
    rid = shellgate.command_for(s, tid, text, str(tmp_path))['review']
    shown = json.loads(s.get_review(rid)['DraftText'])
    assert shown['system_offer']
    changed = dict(shown, command=text + 'x')
    assert server.press_review(s, rid, server.DecideBody(verb='approve', shown=changed, approve_system=True))['changed']
    s.update_task(tid, {'Status': 'done'}, 'owner')
    s.update_task(tid, {'Status': 'open'}, 'owner')
    server.press_review(s, rid, server.DecideBody(verb='approve', shown=shown, approve_system=True))
    ordinary.assert_not_called()


def test_remote_dispatch_does_not_also_release_the_hook(tmp_path, ordinary, monkeypatch):
    from taskuary import gate
    s, tid = world('coding')
    line = 'Invoke-Command -ComputerName REPORTS-01 { Get-Date }'
    approve(s, tid, tmp_path, line)
    tc = {'name': SHELL, 'toolCallId': 'sample-call', 'rawInput': {'command': line.replace('Date', 'Location')}}
    ctx = {'task_id': tid, 'store': s, 'cwd': str(tmp_path), 'sid': 'session'}
    for _ in range(2):
        answer, words = gate.rules(tc, ctx)
        assert answer != gate.ALLOWED and gate.press_state(words) == 'completed'
    assert ordinary.call_count == 2

def test_restart_preserves_grant_and_a_restored_copy_does_not(tmp_path, ordinary):
    from taskuary.store import SQLiteStore
    import sqlite3
    database = tmp_path / 'task.db'
    copy = tmp_path / 'restored.db'
    s = SQLiteStore(str(database))
    tid = s.create_task({'Title': 'Example', 'OriginBase': 'owner', 'Status': 'open'}, 'owner')
    _, shown, _ = approve(s, tid, tmp_path, 'Get-Date')
    s.close()
    s = SQLiteStore(str(database))
    try:
        assert access.active(s, tid, shown['system_offer'])
        conn = sqlite3.connect(copy)
        try: s.cx.backup(conn)
        finally: conn.close()
    finally: s.close()
    restored = SQLiteStore(str(copy))
    try: assert not access.active(restored, tid, shown['system_offer'])
    finally: restored.close()

def test_original_call_cannot_run_twice_under_its_new_grant(tmp_path, ordinary):
    s, tid = world('coding')
    token = access.CALL.set('original')
    try:
        approve(s, tid, tmp_path, 'Get-Date')
        assert shellgate.command_for(s, tid, 'Get-Date', str(tmp_path))['redelivered']
        assert ordinary.call_count == 1
    finally: access.CALL.reset(token)
