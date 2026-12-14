"""Synthetic long-thread replay across general agent providers."""
from contextlib import ExitStack, closing
import json

import pytest

from taskuary import agents, browserview, general, memory, origin, senders, terminal
from taskuary.store import MemoryStore


@pytest.mark.parametrize('reopen', [False, True], ids=['select-in-session', 'reopen-on-provider'])
def test_provider_round_trip_keeps_owner_scope_after_automated_updates(monkeypatch, reopen):
    cli, api = 'cli:fixture', 'connector:81'
    options = [{'pick': cli, 'type': 'cli', 'label': 'Fixture CLI', 'model': ''},
               {'pick': api, 'type': 'api', 'label': 'Fixture API', 'model': ''}]
    monkeypatch.setattr(general, 'provider_options', lambda store: options)
    monkeypatch.setattr(agents, 'ready_brains', lambda store: ['fixture'])
    monkeypatch.setattr(browserview, 'can_set_up', lambda: False)
    prompts = []

    def build(store, *, pick, resume, **kwargs):
        def brain(system, user, **kwargs):
            prompts.append((pick, resume, system, user))
            return 'Fixture answer.'
        brain.session_id = (resume or f'fixture-cli-{len(prompts)}') if pick == cli else ''
        return brain

    monkeypatch.setattr(general.llm_mod, 'build_llm', build)
    goal = 'Prepare a renewal summary for both workshops.'
    correction = 'Correction: use the June price sheet.'
    narrowed = 'Only summarize the pottery workshop. Leave the weaving workshop out.'
    fact = 'Pottery renewal estimates use the June price sheet.'
    evidence = 'The pottery renewal quote is 320 credits.'
    held = 'Include the weaving workshop in the summary.'

    with closing(MemoryStore()) as store:
        store.set_setting('ai_route_mode', 'fixed', 'owner')
        store.upsert_agent('fixture', 'general', 'cli', json.dumps({'cmd': 'fixture-cli', 'resume_args': ['--resume', '{id}']}))
        tid = store.create_task({'Title': goal, 'Kind': 'general', 'OriginBase': 'owner'}, 'owner')
        memory.remember(store, fact, 'pottery renewal')

        def mail(task_id, name, address, body):
            return store.add_message({'TaskId': task_id, 'ExternalId': f'fixture:{name}', 'ConversationId': 'fixture-thread',
                                      'Channel': 'email', 'Direction': 'in', 'Status': 'routed', 'FromName': name,
                                      'FromEmail': address, 'SourceName': 'alex@northwind.example', 'BodyText': body})

        mid = mail(tid, 'Erin Blake', 'erin@northwind.example', evidence)
        senders.vouch(store, store.list_messages(tid))
        other = store.create_task({'Title': 'Unverified workshop request', 'Kind': 'general'}, 'router')
        held_mid = mail(other, 'Fixture stranger', 'unknown@vendor.example', held)
        assert held_mid in origin.withheld(store, other)
        with ExitStack() as stack:
            def open_session(pick):
                return stack.enter_context(closing(general.GeneralSession(store, tid, pick=pick)))

            session = open_session(cli)
            assert session.send_prompt(goal) == 'Fixture answer.'
            assert session.send_prompt(correction) == 'Fixture answer.'
            assert session.send_prompt(narrowed) == 'Fixture answer.'
            # Seed unattended turns directly so the replay must recover intent from persisted rows.
            for i in range(55):
                store.add_comment(tid, general.BRIEF_ACTOR, general.USER_TYPE, f'Quote check {i}. ' + 'status detail ' * 40)
                store.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, f'Checked the quote {i}. ' + 'result detail ' * 40)
            for pick in (api, cli):
                if reopen:
                    session.close()
                    session = open_session(pick)
                assert session.send_prompt('Continue the renewal summary.', pick=pick, as_owner=False) == 'Fixture answer.'
        assert [row[:2] for row in prompts] == [(cli, None), (cli, 'fixture-cli-0'), (cli, 'fixture-cli-0'),
                                                 (api, None), (cli, None)]
        assert [row['Body'] for row in general.chat_rows(store, tid)
                if row['Actor'] == 'owner' and row['ActorType'] == general.USER_TYPE] == [goal, correction, narrowed]
        assert store.saved_session(tid)['NativeId'] == 'fixture-cli-4'
        for _, _, system, user in prompts[3:]:
            assert goal in user
            assert fact in system
            assert f'[m{mid}]' in user and terminal.fence(evidence) in user
            assert held not in system + user
            assert len(user) <= general.MAX_CONTEXT + 200
            assert user.count(narrowed) == 1


def test_codex_instructions_go_to_the_home_the_session_reads(tmp_path, monkeypatch):
    from taskuary import llm, sandbox
    owner, agent = tmp_path / 'owner', tmp_path / 'worker'
    monkeypatch.setenv('CODEX_HOME', str(owner))
    monkeypatch.setenv('TASKUARY_AGENT_HOME', str(agent))
    monkeypatch.setattr(sandbox, 'on', lambda: True)
    profile = {'cmd': 'codex'}
    args = llm.codex_layer(profile, ['exec'], 'Keep the original task and its corrections.')
    name = agents.codex_profile(args)
    actual = sandbox.walled_env(agents.child_env())['CODEX_HOME']
    from pathlib import Path
    assert (Path(actual) / f'{name}.config.toml').is_file()
    assert not owner.exists()
    assert agents.codex_instructions(profile, args) == 'Keep the original task and its corrections.'
