"""`taskuary --help` is the only manual for the command, so every option in it must say what it does."""
import argparse, pytest
from taskuary import cli


def _parser(monkeypatch):
    "the parser `main` builds, caught at the moment it would parse"
    class Built(Exception): pass
    def grab(self, *a, **k): raise Built(self)
    monkeypatch.setattr(argparse.ArgumentParser, 'parse_args', grab)
    with pytest.raises(Built) as e: cli.main()
    return e.value.args[0]


def test_every_option_has_a_description(monkeypatch):
    bare = [a.option_strings[0] for a in _parser(monkeypatch)._actions if a.option_strings and not a.help]
    assert not bare, f'options with no help text: {bare}'


def test_memory_changes_use_the_existing_task_scoped_request(monkeypatch):
    calls = []
    monkeypatch.setenv('TASKUARY_TASK', '42')
    monkeypatch.setattr(cli, 'session', lambda: (True, None))
    monkeypatch.setattr(cli, '_get', lambda *args: calls.append(args))
    monkeypatch.setattr('sys.argv', ['taskuary', '--memory', '--changes', '10'])
    cli.main()
    assert calls == [('/api/agent/memory', {'task_id': 42, 'about': '', 'changes': 10}, True)]
