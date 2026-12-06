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
