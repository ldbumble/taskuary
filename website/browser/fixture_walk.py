"""THE FOLD WALK'S WORLD (fold-walk.mjs; never set in CI): the stand-in CLIs as the owner's `claude` on the road named - `cli` the headless
argv road (fake_claude.py), `acp` the ACP road (fake_acp_server.py) - each turn answered by the walk through the director folder
(fake_director.py), and the headers the task's own agent posts its tool calls and hooks with, so the walk's agent calls the real doors."""
import json, os, sys
from pathlib import Path

TESTS = Path(__file__).resolve().parents[2] / 'tests'
FAKE_CLAUDE, FAKE_ACP = str(TESTS / 'fake_claude.py'), [sys.executable, str(TESTS / 'fake_acp_server.py')]


def install(app, store):
    from fastapi import Body
    from taskuary import agents, clis, config, general, guard
    sys.path.insert(0, str(TESTS))
    real = agents._resolve_cmd
    agents._resolve_cmd = lambda name: [sys.executable, FAKE_CLAUDE] if os.path.basename(str(name)).lower().split('.')[0] == 'claude' else real(name)
    general.idle_for = lambda: 3600          # ...a walk's agent stays up between its scenes, as a busy owner's does

    @app.post('/api/fixture/walk/road')
    def walk_road(body: dict = Body(...)):
        "The owner's claude connection on `road`: cli (no adapter: the argv road) or acp (the stand-in adapter)."
        road, cfg = body.get('road') or 'cli', config.load()
        conn = dict((cfg.get('cli_connections') or {}).get('claude') or {'cmd': 'claude'})
        conn.pop('acp_cmd', None)
        if road == 'acp': conn['acp_cmd'] = FAKE_ACP
        else: clis.ADAPTERS.pop('claude', None)
        cfg.setdefault('cli_connections', {})['claude'] = conn; config.save(cfg)
        store.set_setting('assistant_ai', 'cli:claude', 'owner')
        return {'road': road, 'conn': conn}

    @app.post('/api/fixture/walk/task')
    def walk_task(body: dict = Body(...)):
        "An empty task of his, its agent not yet started: his first line, typed on the page, starts it. -> its id and its agent's headers."
        tid = store.create_task({'Title': body.get('title') or 'Walk', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
        return {'taskId': tid, **walk_headers({'taskId': tid})}

    @app.post('/api/fixture/walk/headers')
    def walk_headers(body: dict = Body(...)):
        srv, tid = config.load()['server'], int(body['taskId'])
        return {'headers': {'X-Taskuary-Token': srv['agent_token'], guard.TASK_HDR: guard.task_proof(srv, tid)}}

    @app.post('/api/fixture/walk/state')
    def walk_state(body: dict = Body(...)):
        "The task's live session as its CLI's hook names it (sid, cwd) and the headers it posts with."
        tid = int(body['taskId']); s = general.session_for(tid)
        return {'sid': getattr(s, 'sid', '') or '', 'cwd': str(getattr(s, 'cwd', '') or ''), **walk_headers({'taskId': tid})}

    @app.post('/api/fixture/walk/sent')
    def walk_sent(body: dict = Body(None)):
        "How many sends reached the fixture's outbox (fixture_server /api/fixture/outbox)."
        box = Path(os.environ['TASKUARY_HOME']) / 'outbox.jsonl'
        return {'n': len(box.read_text(encoding='utf-8').splitlines()) if box.is_file() else 0}

    @app.post('/api/fixture/walk/networks')
    def walk_networks(body: dict = Body(...)):
        "Networks' cards connected, each post landing on a stand-in that answers where it went; `refuses` a post type whose press fails."
        from taskuary import reports
        for net in body.get('connect') or []:
            c = store.get_connector_by_type(net)
            store.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 1, 'Secret': 'fixture-token', 'Roles': 'tool'}, 'owner')
            reports.REGISTRY[f'{net}_post'] = lambda cfg: {'rows': [{'url': 'https://social.example/alex/posts/1'}], 'columns': ['url']}
        if (t := body.get('refuses')):
            def refused(_cfg): raise RuntimeError('The network refused the post: the token has expired - sign in again on its card.')
            reports.REGISTRY[t] = refused
        return {'ok': True}
