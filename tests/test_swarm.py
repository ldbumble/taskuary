"""Account checks are local. No real provider is contacted by these tests."""
import threading
from unittest.mock import Mock

import pytest

from taskuary import agents, swarm, spawn
from taskuary.store import MemoryStore


@pytest.mark.parametrize("pick", ["connector:hipaa", "connector:3", "cli:card-5", "", "cli:gemini"])
def test_other_accounts_never_launch_a_probe(monkeypatch, pick):
    monkeypatch.setattr(agents, "connection_brains", lambda store: [("gemini", {"cmd": "gemini"})])
    launch = Mock()
    monkeypatch.setattr(spawn, "agent", launch)
    with pytest.raises(ValueError): swarm.verified(None, pick, threading.Event())
    launch.assert_not_called()


@pytest.mark.parametrize("family", ["claude", "codex"])
def test_only_subscription_auth_is_eligible(monkeypatch, tmp_path, family):
    monkeypatch.setattr(agents, "connection_brains", lambda store: [(family, {"cmd": family})])
    monkeypatch.setattr(agents, "_resolve_cmd", lambda name: [name])
    monkeypatch.setattr(agents, "_ahead_cwd", lambda: tmp_path)
    env = {}
    monkeypatch.setattr(agents, "spawn_env", lambda conn: env)
    child = Mock(returncode=0)
    child.communicate.return_value = (b'{"loggedIn":true,"authMethod":"apiKey"}', b"Logged in using an API key")
    launch = Mock(return_value=child)
    monkeypatch.setattr(spawn, "agent", launch)
    args = (None, "cli:" + family, threading.Event())
    with pytest.raises(ValueError): swarm.verified(*args)
    child.communicate.return_value = (b'{"loggedIn":true,"authMethod":"claude.ai","apiProvider":"firstParty","subscriptionType":"max"}', b"Logged in using ChatGPT")
    assert swarm.verified(*args)[0] == family
    env["OPENAI_API_KEY" if family == "codex" else "ANTHROPIC_API_KEY"] = "fixture"
    with pytest.raises(ValueError): swarm.verified(*args)
    assert launch.call_count == 2


def test_an_adviser_failure_never_opens_a_replacement():
    calls = []
    def run(role, prompt):
        calls.append(role)
        if role == "tester": raise TimeoutError()
        return "a" * 5000
    notes = swarm.gather("brief", run)
    assert sorted(calls) == ["investigator", "tester"]
    assert len(notes["investigator"]) == 1800 and not notes["tester"]


def test_solo_is_the_default():
    store = MemoryStore()
    tid = store.create_task({"Title": "Ordinary task"}, "owner")
    assert not store.get_task(tid)["SwarmPick"] and not store.begin_swarm(tid)


def test_no_api_constructed_for_subscription_quota_error(monkeypatch):
    from taskuary import llm
    store = MemoryStore()
    store.upsert_agent('claude', 'coding', 'cli', '{"cmd":"claude"}')
    monkeypatch.setattr(store, 'list_connectors', lambda: [dict(ConnectorId=2, Type='openai', Active=1, HasSecret=1)])
    monkeypatch.setattr(store, 'get_connector', lambda *a, **kw: dict(ConnectorId=2, Type='openai', ConfigJson='{}', Secret='fixture'))
    api = Mock()
    monkeypatch.setattr(llm, 'make_llm', api)
    monkeypatch.setattr(llm, 'make_cli_llm', lambda *a, **k: Mock(side_effect=RuntimeError('usage limit reached')))
    monkeypatch.setattr(agents, 'availability_failure', lambda *a: True)
    for primary in ('cli:claude', 'cli:claude,connector:2'):
        with pytest.raises(RuntimeError, match='usage limit'):
            llm._build_llm(store, primary, backups=['connector:2'])('sys', 'private')
    api.assert_not_called()


def test_restored_api_does_not_take_over_a_running_subscription():
    from taskuary import general
    store = MemoryStore()
    tid = store.create_task({"Title": "Existing subscription task"}, "owner")
    store.save_session(tid, 'cli:codex', 'chosen', '', '', stood_for='connector:7')
    assert general.opening(store, tid) == ('cli:codex', 'chosen', 'saved')
