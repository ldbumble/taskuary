"""A general agent's turn on a fake Claude, for the tests that need one whole (a researcher's task, its CLI's connection, one turn run to
its end). The turn ends when its model stops and its last words are its answer - nothing reads how it ended. People invented."""
from unittest import mock

from taskuary import config, general, terminal, workerstate as ws


def a_claude(test):
    from taskuary import agents
    real, conns = config.load, {'claude': {'cmd': 'claude', 'args': ['-p', '--dangerously-skip-permissions']}}
    for p in (mock.patch.object(config, 'load', side_effect=lambda: {**real(), 'cli_connections': conns}),
              mock.patch.object(agents, 'connection_brains', getattr(agents.connection_brains, 'real', agents.connection_brains))):
        p.start(); test.addCleanup(p.stop)


def researcher(s):
    s.upsert_agent('researcher', 'research', 'cli', '{}')
    return s.create_task({'Title': 'Brief me before the renewal meeting', 'Kind': 'general', 'Status': 'open',
                          'Assignee': 'agent:researcher', 'OriginBase': 'owner'}, 'owner')


def turn(s, tid, reply, mid=None, **how):
    """One turn of a general agent on a fake Claude. `reply` may be a list: one answer per turn the CLI runs, the last one repeated. `mid`:
    what happens while its first turn works; `how`: how that turn is begun (send_prompt's). -> {prompt, prompts, env, session, ended}."""
    seen, replies = {'prompts': []}, list(reply) if isinstance(reply, list) else [reply]
    def run_cli(profile, prompt, trace, resume=None, **kwargs):
        args = list(profile.get('args') or [])
        flag = next((f for f in ('--append-system-prompt-file', '--system-prompt-file') if f in args), None)
        seen.update(prompt=(open(args[args.index(flag) + 1], encoding='utf-8').read() if flag else '') + '\n\n' + prompt,
                    env={**(profile.get('env') or {}), **(kwargs.get('extra_env') or {})})
        seen['prompts'].append(prompt)
        if mid and len(seen['prompts']) == 1: mid(seen['session'])
        return (replies.pop(0) if len(replies) > 1 else replies[0]), None, None
    with mock.patch.dict(terminal.SESSIONS, {}, clear=True), mock.patch('taskuary.agents.run_cli', side_effect=run_cli):
        sess = seen['session'] = general.start_session(s, tid, pick='cli:claude')
        sess.send_prompt("Read Gail Moreno's mail about the renewal and brief me", pick='cli:claude', **how)
        seen['ended'] = ws.ended(s, tid)
    return seen
