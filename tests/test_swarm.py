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


def test_auto_includes_all_ten_skills_but_does_not_publish_or_interview():
    roles = swarm.perspectives()
    assert len(roles) == len(set(swarm.ROLES)) == 10
    brief = swarm.skill()
    assert all(r['body'] in brief and r['description'] and r['front'] for r in roles)
    assert 'add_skill' not in brief and 'ask_owner' not in brief
    with pytest.raises(ValueError): swarm.skill(roles=['unknown'])


def test_followup_keeps_the_swarm_skill_and_does_not_restart(monkeypatch):
    from taskuary import origin
    store = MemoryStore()
    brief = swarm.skill('Make minutes visible', True, ['ui-designer'])
    tid = store.create_task({"Title": "Timer"}, "owner", swarm={'pick': 'cli:codex', 'skill': brief})
    session = Mock(store=store, task_id=tid, swarm='cli:codex', pick='cli:codex')
    monkeypatch.setattr(origin, 'stranger', lambda *a: False)
    monkeypatch.setattr(swarm, 'verified', lambda *a: ('codex', [], {}))
    first = swarm.prepare(session, threading.Event())
    assert 'Continue from' not in swarm.prepare(session, threading.Event())      # ...until its agent did something (general: began)
    store.begin_swarm(tid)
    again = swarm.prepare(session, threading.Event())
    assert brief in first and brief in again and 'Codex native' in first
    assert 'Continue from' in again and 'Continue from' not in first


def test_repeat_swarm_claim_preserves_display_cache_generation():
    store = MemoryStore()
    tid = store.create_task({"Title": "Example"}, "owner", swarm="cli:codex")
    before = store._writes
    assert store.begin_swarm(tid)
    assert store._writes == before + 1
    assert not store.begin_swarm(tid)
    assert not store.begin_swarm(tid)
    assert store._writes == before + 1
    assert store.get_task(tid)["SwarmStarted"] == 1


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


def test_looks_at_one_sign_in_share_a_process_and_hold_no_request_thread(monkeypatch):
    """GET /api/swarm-available, 2.0 s an ask (2026-12-31): each started a CLI and held one of the threads the page reads by until it answered."""
    import asyncio
    from taskuary import server
    asked, on, go = [], [], threading.Event()
    def verified(store, pick, cancel): asked.append(pick); on.append(threading.current_thread().name); assert go.wait(30); return 'claude', [], {}
    monkeypatch.setattr(swarm, 'verified', verified)
    async def asks():
        two = [asyncio.ensure_future(server.swarm_available('cli:claude')) for _ in range(2)]
        while not asked: await asyncio.sleep(.01)
        go.set(); return await asyncio.gather(*two)
    got = asyncio.run(asks())
    assert [g['available'] for g in got] == [True, True] and got[0]['perspectives']
    assert asked == ['cli:claude'] and on[0].startswith('swarm-look')
    monkeypatch.setattr(swarm, 'verified', Mock(side_effect=ValueError('signed out')))
    assert asyncio.run(server.swarm_available('cli:claude')) == {'available': False}, 'the look before is never the answer to the next ask'
