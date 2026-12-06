"The task's outputs folder opens on this computer at the owner's press - the folder the server knows, never a path the page sends."
import os
from fastapi.testclient import TestClient
from taskuary import outputs, server


def test_owner_opens_the_tasks_own_folder(monkeypatch, tmp_path):
    tid = server.store.create_task({'Title': 'Pull the Payworth export'}, 'owner')
    monkeypatch.setattr(outputs, 'folder', lambda t: tmp_path / f'TQ-{t:04d}')
    opened = []
    monkeypatch.setattr('webbrowser.open', lambda u: opened.append(u))
    monkeypatch.setattr(server.threading, 'Thread', lambda target, args, daemon: type('T', (), {'start': lambda self: target(*args)})())
    c = TestClient(server.app)
    assert c.post(f'/api/task-outputs/{tid}/open').status_code == 404          # no files yet: nothing opens
    (tmp_path / f'TQ-{tid:04d}').mkdir()
    r = c.post(f'/api/task-outputs/{tid}/open')
    assert r.status_code == 200 and opened == [(tmp_path / f'TQ-{tid:04d}').resolve().as_uri()]


# A PATH AN AGENT NAMED IN THE CHAT IS THE THING ITSELF (an agent wrote "Saved and verified both scripts in Downloads\x" as plain text, and the
# owner wanted to click it): the chat asks which of the paths it read are on this computer, under his home or a folder the task worked in, and
# his click shows one in Explorer, Finder or the file manager with the file selected
from taskuary import localpaths


def _home(monkeypatch, tmp_path):
    home = tmp_path / 'home'
    (home / 'Downloads' / 'night-scripts').mkdir(parents=True)
    (home / 'Downloads' / 'night-scripts' / 'backup.ps1').write_text('Get-Date')
    monkeypatch.setattr(localpaths, 'home', lambda: home)
    return home


def test_a_path_resolves_in_each_form_it_is_written(monkeypatch, tmp_path):
    home = _home(monkeypatch, tmp_path)
    allowed = [home.resolve()]
    want = (home / 'Downloads' / 'night-scripts').resolve()
    for raw in ('Downloads\\night-scripts', 'Downloads/night-scripts.', '`Downloads\\night-scripts`', '"~/Downloads/night-scripts"',
                str(want), f'{want}/', 'file://' + str(want)):
        assert localpaths.resolve(raw, allowed) == want, raw
    assert localpaths.resolve('Downloads\\night-scripts\\backup.ps1,', allowed) == want / 'backup.ps1'
    # ...a drive letter names nothing on a computer without drives; a share is another machine's
    assert localpaths.resolve('C:\\Users\\alex\\Downloads', allowed, windows=False) is None
    assert localpaths.resolve('\\\\fileserver\\share\\x.txt', allowed) is None


def test_a_path_that_is_not_there_or_not_his_is_nothing(monkeypatch, tmp_path):
    home = _home(monkeypatch, tmp_path)
    allowed = [home.resolve()]
    assert localpaths.resolve('Downloads\\no-such-folder', allowed) is None
    assert localpaths.resolve('/etc/passwd', allowed) is None                   # there, but no folder of his
    assert localpaths.resolve('Downloads/../../../etc', allowed) is None        # walked out of his home
    assert localpaths.resolve('~/../', allowed) is None


def test_the_open_command_selects_the_file_on_each_system(tmp_path):
    f = tmp_path / 'backup.ps1'; f.write_text('x')
    assert localpaths.open_argv(f, 'Windows') == ['explorer', f'/select,{f}']
    assert localpaths.open_argv(tmp_path, 'Windows') == ['explorer', str(tmp_path)]
    assert localpaths.open_argv(f, 'Darwin') == ['open', '-R', str(f)]
    assert localpaths.open_argv(tmp_path, 'Darwin') == ['open', str(tmp_path)]
    assert localpaths.open_argv(f, 'Linux') == ['xdg-open', str(tmp_path)]


def test_the_chat_asks_which_paths_are_there_and_his_click_opens_one(monkeypatch, tmp_path):
    home = _home(monkeypatch, tmp_path)
    tid = server.store.create_task({'Title': 'Night scripts for the file server'}, 'owner')
    c = TestClient(server.app)
    r = c.post(f'/api/tasks/{tid}/local-path', json={'paths': ['Downloads\\night-scripts', 'Downloads\\gone', '/etc/hosts']})
    assert r.status_code == 200
    assert r.json()['found'] == {'Downloads\\night-scripts': {'path': str((home / 'Downloads' / 'night-scripts').resolve()),
                                                              'name': 'night-scripts', 'folder': True}}
    ran = []
    from taskuary import spawn
    monkeypatch.setattr(spawn, 'popen', lambda argv, **kw: ran.append(argv))
    monkeypatch.setattr(localpaths.platform, 'system', lambda: 'Windows')
    got = c.post(f'/api/tasks/{tid}/local-path', json={'open': 'Downloads\\night-scripts\\backup.ps1'})
    f = (home / 'Downloads' / 'night-scripts' / 'backup.ps1').resolve()
    assert got.status_code == 200 and got.json()['opened'] and ran == [['explorer', f'/select,{f}']]
    assert c.post(f'/api/tasks/{tid}/local-path', json={'open': '/etc/hosts'}).status_code == 404 and len(ran) == 1


def test_only_the_owner_asks_what_is_on_his_computer():
    from taskuary import guard
    assert guard.classify('POST', '/api/tasks/7/local-path')[0] == 'owner'


def test_a_root_named_by_its_short_windows_name_still_holds_its_files(tmp_path):
    "Windows hands the temp folder out by its 8.3 name (a ~1 at the end of a folder name): a file in it is under it, so his path is a link."
    import ctypes, pytest
    if os.name != 'nt': pytest.skip('8.3 names are Windows')
    long = tmp_path / 'a folder with a long name'; long.mkdir(); (long / 'list.txt').write_text('x')
    buf = ctypes.create_unicode_buffer(1024); ctypes.windll.kernel32.GetShortPathNameW(str(long), buf, 1024)
    if not buf.value or buf.value == str(long): pytest.skip('8.3 names are off on this disk')
    assert localpaths.resolve(str(long / 'list.txt'), [buf.value]) == (long / 'list.txt').resolve()
