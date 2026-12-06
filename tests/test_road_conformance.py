"""EVERY AGENT ROAD, ONE LIFECYCLE (the owner, 2026-12-06: "how can we make sure tools work and no double things across all cli's and
api's/harness combos?"). One case per road - each CLI Taskuary knows, through the adapter it really runs on, and an AI card on each harness -
driven by ONE scripted stand-in model (tests/fake_road_cli.py) through the road's
REAL code: its launch (agents.acp_launch, agenttools.session_args / codex_args, claude_acp_options, codex_acp_config), its stream reading
(run_cli, ACPSteps), its session (general) and Taskuary's real tool server on a loopback port. The stand-in finds that server ONLY in what
the road handed it, lists its tools once as its session opens and never again (Codex's flaw 14 shape, f64fa23c0), and then:

  find_tools with `run`  ->  the found tool runs at once, as its own call, once
  propose                ->  exactly one card; the call holds until his press, and answers once with what came of it
  ask_owner              ->  exactly one question card, held until his answer
  end_turn               ->  the turn ends once - never made again from the trace (agenttools.made_late)
  a restart, then his next line  ->  the session resumed keeps all of it: nothing raised again, the found tool still callable

Every count is read off Taskuary's own records - the review rows, the to-do list, what was sent, the chat transcript - never off what
the stand-in says. A road that cannot be driven without its vendor's own binary is skipped with that reason; a road found handing its
agent fewer tools, or doing an act twice or never, is xfail(strict) with the finding, so its fix flips it. Invented people only."""
import json, os, sys, threading, time
from pathlib import Path
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import agents, agenttools, clis, config, general, sendfilter, server
from taskuary.store import MemoryStore
from tests.waiting import until

pytestmark = [pytest.mark.acp, pytest.mark.timeout(120)]
HERE = Path(__file__).parent
FAKE = [sys.executable, str(HERE / 'fake_road_cli.py')]
OWNER = {'X-Taskuary-Token': 'pytest-owner-token'}
ERIN = 'erin@northwind.example'

# ── the roads ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
# road -> how it is launched: the CLI (its KNOWN row), whether its run goes over ACP (and so through clis.ADAPTERS, or the CLI's own --acp)
ROADS = {'claude': {'cli': 'claude', 'acp': False},
         'claude-acp': {'cli': 'claude', 'acp': True},
         'codex-acp': {'cli': 'codex', 'acp': True},
         **{k['name']: {'cli': k['name'], 'acp': bool(k.get('acp'))} for k in clis.KNOWN if k['name'] not in ('claude', 'codex')},
         'card-codex': {'cli': 'codex', 'acp': True, 'card': True},
         'card-opencode': {'cli': 'opencode', 'acp': True, 'card': True}}
# (an AI card's own loop, apiagent, is not a road here: the owner, 2026-12-06, ruled it deleted - an API card always runs on a harness)

# ...the roads that hand their agent no tool server of Taskuary's: what each agent does is read off marker lines in its answer
# (general.marker_lines), so find_tools, propose, ask_owner and end_turn are never offered to it. Every ACP road is handed ours - in its
# session/new (agenttools.acp_servers), or the file of its own a CLI that starts none of those reads (agenttools.own_file); this is a CLI
# with no ACP to hand it on (muse)
UNWIRED = ("handed no Taskuary tool server: it has no ACP mode (clis.KNOWN `acp`) - its acts are marker lines in its answer "
           "(general.marker_lines)")
# ...and the road whose own binary the launch reads before anything runs: no stand-in can take its place without faking the launch away
VENDOR = {'card-codex': "harness.row builds an AI card's Codex from Codex's own binary - `codex debug models --bundled` for its model catalogue "
                        "and its version check (harness.MIN) - before the session starts; its session is codex-acp's (the codex-acp case), "
                        "its catalogue the 'card harness' road of test_agent_toolbox._roads"}


class Unwired(AssertionError):
    "The road's agent was handed none of Taskuary's tools - the finding UNWIRED, and only it: any other failure on such a road still fails."
def unwired(road) -> bool: return not agenttools.wired(ROADS[road]['cli'])


# ── what a road hands its CLI: the server its launch names, read off the launch itself ───────────────────────────────────────────────
def handed(store, road, tid) -> str:
    """The URL of Taskuary's tool server in what `road`'s launch hands its CLI - its argv (agenttools.session_args), its ACP session's
    mcpServers (agents._acp_open: agenttools.acp_servers) or the adapter's own config (codex-acp's CODEX_CONFIG) - '' where none is."""
    from taskuary import guard
    r = ROADS[road]
    args = list(clis.preset_args(r['cli']) or [])
    args = agenttools.insert(['', *args], agenttools.session_args(store, r['cli'], tid, args))[1:]
    seen = json.dumps(args) + ''.join(Path(args[i + 1]).read_text(encoding='utf-8') for i, a in enumerate(args[:-1]) if a == '--mcp-config')
    if r['acp']:
        # ...an AI card's harness as harness.row starts it: the CLI and its preset alone, its ACP arguments its KNOWN row's
        prof = {'cmd': r['cli'], 'args': args, 'card': 1} if r.get('card') else {'cmd': r['cli'], 'args': args, 'acp_cmd': FAKE + ['--acp']}
        with mock.patch.object(agents, '_resolve_cmd', lambda name: [FAKE[0]]):
            assert agents._acp_road({**prof, 'acp_ok': True}), f'{road} does not run over ACP'
            launch = agents.acp_launch(prof)
        mcp = ((((launch['meta'] or {}).get('claudeCode') or {}).get('options') or {}).get('extraArgs') or {}).get('mcp-config')
        env = {'TASKUARY_TASK': str(tid), guard.AGENT_ENV: 'pytest-agent-token'}
        seen = json.dumps(launch['env']) + (Path(mcp).read_text(encoding='utf-8') if mcp else '') + (json.dumps(agenttools.acp_servers(env)) if launch['mcp'] else '')
        if (undo := agenttools.own_file(launch.get('cli') or '', config.home())):      # ...its own file, as the CLI expands it
            try: seen += (config.home() / clis.row(r['cli'])['mcp_file']).read_text(encoding='utf-8').replace('${TASKUARY_TASK}', str(tid))
            finally: undo()
    url = agenttools.url(tid)
    return url if url in seen or url.replace('"', '\\"') in seen else ''


@pytest.mark.parametrize('road', ROADS)
def test_every_cli_road_hands_its_agent_taskuarys_tool_server(road, tmp_path, monkeypatch, request):
    "The server Taskuary's tools are on reaches the agent through its road's own launch - a road with none can offer it none of them."
    if unwired(road): request.applymarker(pytest.mark.xfail(strict=True, reason=f'{road}: {UNWIRED}'))
    monkeypatch.setattr(config, 'home', lambda: tmp_path)
    monkeypatch.setattr(sendfilter, 'claude_denied', lambda store: [])         # ...the owner's own claude.ai connectors are not this test's
    s = MemoryStore(); tid = s.create_task({'Title': 'Brief Alex before the renewal call', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
    assert handed(s, road, tid) == agenttools.url(tid), f'{road} is handed no Taskuary tool server'


# ── the lifecycle, on every road ───────────────────────────────────────────────────────────────────────────────────────────────────
TODO, AGENDA = 'Confirm the renewal date with Erin', 'Send Erin the agenda'
LETTER = 'Hi Erin - could we move the renewal call to Thursday? Alex'
ASKED = 'Which day suits you for the renewal call?'
FIRST, SECOND = 'Erin is asked to move the renewal call to Thursday.', 'The agenda is on your to-dos.'
TURNS = [[{'call': 'find_tools', 'args': {'query': 'todos', 'run': {'add': [TODO]}}},           # ...a tool its session never listed, run at once
          {'call': 'propose', 'args': {'kind': 'email', 'to': ERIN, 'subject': 'Renewal call', 'text': LETTER}},
          {'call': 'ask_owner', 'args': {'questions': [{'question': ASKED, 'choices': ['Thursday', 'Friday']}]}},
          {'call': 'end_turn', 'args': {'did': 'Asked Erin to move the renewal call to Thursday.', 'nothing_left': True}},
          {'say': FIRST}],
         [{'call': 'todos', 'args': {'add': [AGENDA]}},                                              # ...the found tool, by its own name, resumed
          {'call': 'end_turn', 'args': {'did': 'Put the agenda on your to-dos.', 'nothing_left': True}},
          {'say': SECOND}]]
# ...a CLI whose own wire the stand-in does not speak (opencode's JSON events, kimi's stream-json, muse's plain text) and that has no ACP:
# no session of it can be driven - and it is handed no tools to drive (UNWIRED), so there is nothing of Taskuary's on it to drive yet
OWN_WIRE = {r for r, v in ROADS.items() if not v['acp'] and v['cli'] != 'claude'}


class World:
    "One owner, one task, one road: Taskuary's real server on a loopback port, the road's agent row, every send kept."
    def __init__(self, road, tmp, mp):
        from taskuary import learning, outbound, terminal
        self.road, self.sent = road, []
        self.log = tmp / 'road.log'; (tmp / 'script.json').write_text(json.dumps(TURNS), encoding='utf-8')
        mp.setenv('FAKE_ROAD_LOG', str(self.log)); mp.setenv('FAKE_ROAD_SCRIPT', str(tmp / 'script.json'))
        import uvicorn
        self.srv = uvicorn.Server(uvicorn.Config(server.app, host='127.0.0.1', port=0, log_level='warning', lifespan='off'))
        threading.Thread(target=self.srv.run, daemon=True).start()
        assert until(lambda: self.srv.started, 15), 'the server never started'
        port = self.srv.servers[0].sockets[0].getsockname()[1]
        real = config.load                                                # ...every road names the server on this port (agenttools.url)
        mp.setattr(config, 'load', lambda: (lambda c: {**c, 'server': {**c['server'], 'port': port}})(real()))
        mp.setattr(agenttools, 'FOUND', {}); mp.setattr(agenttools, '_LOADED', [True])       # ...what was found on task 1 is this world's alone
        mp.setattr(agenttools, '_found_file', lambda: tmp / 'found.json')
        mp.setattr(sendfilter, 'claude_denied', lambda store: [])
        self.s = s = MemoryStore()
        s.set_setting('owner_email', 'alex@northwind.example', 't'); s.set_setting('owner_name', 'Alex Doyle', 't')
        mp.setattr(general, 'idle_for', lambda: 3600)
        mp.setattr(general, 'browser_offered', lambda *a, **k: True)       # ...one fact for every road: this task has the browser
        # ...his line's start is under test here: the suite stands a guard in front of it (conftest), the real one is put back
        real_start = next(c.cell_contents for c in general.start_session.__closure__ or () if getattr(c.cell_contents, '__name__', '') == 'start_session') \
            if general.start_session.__closure__ else general.start_session
        mp.setattr(general, 'start_session', real_start)
        r = ROADS[road]
        conn = {'cmd': r['cli'], 'args': list(clis.preset_args(r['cli']) or [])}
        if r['acp'] and clis.acp_adapter(r['cli']): conn['acp_cmd'] = FAKE + ['--acp']      # ...the adapter's place: claude-agent-acp, codex-acp
        elif r['acp']: conn['acp'] = ['--acp']                                              # ...a native ACP CLI: its own binary, its ACP flag
        else: mp.setattr(clis, 'ADAPTERS', {})                                              # ...its own command line, as a claude with no adapter runs
        mp.setenv('FAKE_ROAD_OWN', clis.row(r['cli']).get('mcp_file') or '')                # ...the file of its own its CLI reads, if any
        s.upsert_agent(r['cli'], 'general', 'cli', json.dumps(conn))
        mp.setattr(agents, 'connection_brains', lambda store, cfg=None: [(r['cli'], conn)])
        mp.setattr(agents, '_resolve_cmd', lambda name: list(FAKE))
        s.set_setting('assistant_ai', f"cli:{r['cli']}", 'owner')
        def out(*a, **k):
            self.sent.append({'to': k.get('to') or (a[2] if len(a) > 2 else ''), 'body': next((x for x in a if isinstance(x, str) and len(x) > 20), '')})
            return {'channel': 'email', 'to': [ERIN], 'cc': []}
        mp.setattr(outbound, 'send_out', out); mp.setattr(outbound, 'reply_to_message', out)
        mp.setattr(outbound, 'send_block', lambda *a, **k: ''); mp.setattr(outbound, 'review_connect', lambda *a, **k: None)
        mp.setattr(learning, 'learn_from', lambda *a, **k: None)
        mp.setattr(server, '_refresh_chat_context', lambda *a, **k: {})
        self.on = [mock.patch.dict(terminal.SESSIONS, {}, clear=True), mock.patch.object(server, 'store', s)]
        for m in self.on: m.start()
        self.c = TestClient(server.app)
        self.tid = s.create_task({'Title': 'Move the renewal call', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')

    def close(self):
        import shutil
        from taskuary import acpcoding, clipool, outputs, terminal
        for t in list(terminal.SESSIONS.values()):
            try: t.close()
            except Exception: pass
        general.IDLED.pop(self.tid, None); acpcoding.IDLED.pop(self.tid, None); general.answered(self.tid, every=True); general.OPENING.discard(self.tid)
        clipool.close('')
        shutil.rmtree(outputs.folder(self.tid), ignore_errors=True)       # ...its files: the next world's task is task 1 too
        for m in reversed(self.on): m.stop()
        self.srv.should_exit = True

    # ── what happened: the stand-in's own log for what it was handed and told, Taskuary's records for what was done ──
    def events(self, ev=None) -> list:
        try: rows = [json.loads(l) for l in self.log.read_text(encoding='utf-8').splitlines() if l.strip()]
        except OSError: return []
        return [e for e in rows if ev is None or e['ev'] == ev]
    def calls(self, name) -> list: return [e for e in self.events('call') if e['name'] == name]
    def cards(self, status=None) -> list:
        return [r for r in self.s._rows('SELECT * FROM review WHERE TaskId=? ORDER BY ReviewId', (self.tid,)) if status is None or r['Status'] == status]
    def todos(self) -> list: return [i.get('text') for i in self.s.task_checklist(self.tid)]
    def log_rows(self, kind) -> list: return self.s._rows('SELECT * FROM chatlog WHERE TaskId=? AND Kind=? ORDER BY Id', (self.tid, kind))
    def steps(self, tool) -> list: return [r for r in self.log_rows('step') if json.loads(r['Body']).get('name') == f'mcp__taskuary__{tool}']
    def page(self) -> dict: return self.c.get(f'/api/tasks/{self.tid}/conversation').json()
    def said(self, words) -> int:
        "How many times the chat, as the page reads it, draws `words` as the agent's: each said step of each turn (its text where it has none)."
        def n(t): return sum(words in str(x.get('text') or '') for x in t.get('steps') or [] if x.get('k') == 'said') or int(words in str(t.get('text') or ''))
        return sum(n(t) for t in self.page()['items'] if t.get('kind') == 'turn')

    def line(self, text):
        "His line in the task's box - the one road every line takes (general.take_line, through the page's own post)."
        threading.Thread(target=lambda: self.c.post(f'/api/tasks/{self.tid}/assistant/messages', json={'text': text}), daemon=True).start()

    def press(self, rid, **body):
        r = self.c.post(f'/api/reviews/{rid}/decide', headers=OWNER, json={'verb': 'approve', **body}); assert r.status_code < 300, r.text[:300]
        return r.json()

    def restart(self):
        "A new process: the live session dropped, nothing kept but the store - his next line resumes the conversation."
        from taskuary import acpcoding, clipool, terminal
        for t in [t for t in list(terminal.SESSIONS.values()) if getattr(t, 'task_id', None) == self.tid]:
            try: t.close()
            except Exception: pass
            terminal.SESSIONS.pop(t.sid, None)
        general.IDLED.clear(); acpcoding.IDLED.clear(); general.answered(self.tid, every=True); clipool.close('')


@pytest.mark.parametrize('road', [r for r in ROADS if r not in VENDOR])
def test_every_road_runs_each_tool_once_holds_at_its_cards_and_keeps_it_all_when_resumed(road, tmp_path, monkeypatch, request):
    if road in OWN_WIRE: pytest.xfail(f'{road}: {UNWIRED} - and its own wire (no ACP) has no stand-in here')
    if unwired(road): request.applymarker(pytest.mark.xfail(strict=True, raises=Unwired, reason=f'{road}: {UNWIRED}'))
    w = World(road, tmp_path, monkeypatch)
    try: lifecycle(w)
    finally: w.close()


@pytest.mark.parametrize('road', VENDOR)
def test_a_road_its_vendors_binary_must_launch(road):
    pytest.skip(f'{road}: {VENDOR[road]}')


def lifecycle(w: World):
    core = set(agenttools.CORE) | set(agenttools.BROWSING)            # ...a general task with the browser: the same set on every road
    w.line('Ask Erin to move the renewal call to Thursday')
    # ── TURN 1 ──
    # ...its session lists its tools once as it opens: the general task's core, whole - one set, the same on every road
    assert until(lambda: w.events('listed'), 30), f'{w.road}: the agent never started'
    assert until(lambda: w.calls('find_tools') or w.events('no_server'), 20), f'{w.road}: find_tools never answered: {w.events()}'
    [listed] = w.events('listed')
    if not listed['names']: raise Unwired(f"{w.road} was handed no tools of Taskuary's - every call it would make has nowhere to go")
    assert set(listed['names']) == core and 'todos' not in listed['names'], f"{w.road} was handed {sorted(listed['names'])}, not the core {sorted(core)}"
    # ...find_tools with `run` (flaw 14: its session never lists todos): the found tool ran as its own call, at once, once
    [found] = w.calls('find_tools')
    assert not found['error'] and TODO in found['answer'], f'{w.road}: find_tools(run=...) did not run todos: {found}'
    assert w.todos().count(TODO) == 1, w.todos()
    # ...propose: exactly one card, and its call waits at it - no answer before his press
    assert until(lambda: w.cards('pending'), 20), f'{w.road}: no card was raised: {w.events()}'
    time.sleep(1)       # the sleep is the point: a call that does not hold answers within it
    [letter] = w.cards()
    assert not w.calls('propose'), f'{w.road}: propose answered before his press: {w.calls("propose")}'
    w.press(letter['ReviewId'])
    assert until(lambda: w.calls('propose'), 20), f'{w.road}: the held propose never answered after his press'
    [went] = w.calls('propose')
    assert not went['error'] and f"rv{letter['ReviewId']} approved" in went['answer'], f'{w.road}: its answer is not what came of his press: {went}'
    # ...ask_owner: exactly one question card, held until his answer, which is the call's answer
    assert until(lambda: len(w.cards()) == 2 and w.cards()[1]['Status'] == 'pending', 20), f'{w.road}: no question card: {w.cards()}'
    time.sleep(1)       # the sleep is the point: a call that does not hold answers within it
    asked = w.cards()[1]
    assert not w.calls('ask_owner'), f'{w.road}: ask_owner answered before his answer'
    w.press(asked['ReviewId'], shown=json.loads(asked['DraftText']), fields={'answers': ['Thursday']})
    assert until(lambda: w.calls('ask_owner'), 20), f'{w.road}: the held ask_owner never answered after his answer'
    assert 'Thursday' in w.calls('ask_owner')[0]['answer'], w.calls('ask_owner')
    # ...end_turn: the turn ends, once
    assert until(lambda: w.calls('end_turn') and not w.page()['working'], 30), f'{w.road}: the turn never ended: {w.events()}'
    assert until(lambda: w.said(FIRST), 10), f'{w.road}: its words were never drawn: {json.dumps(w.page()["items"], default=str)[:2000]}'
    # ── A RESTART, THEN HIS NEXT LINE: TURN 2, ON THE CONVERSATION RESUMED ──
    w.restart()
    w.line('Also put the agenda on my list')
    assert until(lambda: len(w.events('turn')) == 2 and len(w.calls('end_turn')) == 2 and not w.page()['working'], 40), \
        f'{w.road}: the resumed turn never ended: {w.events()}'
    assert until(lambda: w.said(SECOND), 10), f'{w.road}: its resumed words were never drawn'
    # ...resumed, never a fresh session: and its opening lists the tool found before, at once
    _, again = w.events('listed')
    assert again['resumed'], f'{w.road}: his next line opened a fresh session, not the one it was working in'
    assert set(again['names']) == core | {'todos'}, f"{w.road}: resumed it was handed {sorted(again['names'])}"
    assert not w.calls('todos')[0]['error'] and AGENDA in w.calls('todos')[0]['answer'], w.calls('todos')
    # ── EACH THING ONCE, BY TASKUARY'S OWN RECORDS ──
    assert [c['name'] for c in w.events('call')] == ['find_tools', 'propose', 'ask_owner', 'end_turn', 'todos', 'end_turn'], w.events('call')
    assert [(r['ReviewId'], r['Status']) for r in w.cards()] == [(letter['ReviewId'], 'approved'), (asked['ReviewId'], 'approved')], \
        f'{w.road}: cards raised or settled other than once each: {[(r["ReviewId"], r["Kind"], r["Status"]) for r in w.cards()]}'
    assert len(w.sent) == 1 and w.sent[0]['body'].startswith(LETTER), f'{w.road}: sent {len(w.sent)} times: {w.sent}'
    assert (w.todos().count(TODO), w.todos().count(AGENDA)) == (1, 1), f'{w.road}: to-dos {w.todos()}'
    # ...the transcript: two turns, each call drawn once as the tool it ran (find_tools' run as todos), each card once, each answer once
    assert len(w.log_rows('turn')) == 2, [r['Body'][:200] for r in w.log_rows('turn')]
    assert {t: len(w.steps(t)) for t in ('find_tools', 'todos', 'propose', 'ask_owner', 'end_turn')} == \
        {'find_tools': 0, 'todos': 2, 'propose': 1, 'ask_owner': 1, 'end_turn': 2}, f'{w.road}: steps {[json.loads(r["Body"]).get("name") for r in w.log_rows("step")]}'
    assert sorted(r['Key'] for r in w.log_rows('card')) == sorted(f"r:{r['ReviewId']}" for r in w.cards()), w.log_rows('card')
    assert (w.said(FIRST), w.said(SECOND)) == (1, 1), f'{w.road}: its words drawn {(w.said(FIRST), w.said(SECOND))} times'
    # ...and no call Taskuary had already answered was made again off the turn's trace (agenttools.made_late)
    made = w.s._rows("SELECT Body FROM comment WHERE TaskId=? AND Body LIKE ?", (w.tid, "Taskuary made the agent's call%"))
    assert not made, f'{w.road}: a call it had made was made again late: {made}'
    # ...and what its session put in place for it is gone with it: the CLI's own file is as it was found (agenttools.own_file)
    w.restart()
    if (own := clis.row(ROADS[w.road]['cli']).get('mcp_file')):
        [cwd] = {e['cwd'] for e in w.events('listed')}
        assert until(lambda: not (Path(cwd) / own).exists(), 10), f'{w.road}: {own} outlived its session'


def test_a_cli_s_own_file_carries_no_secret_and_is_left_as_it_was_found(tmp_path, monkeypatch):
    "Two sessions in one folder: one entry of ours, every value a ${VAR}, his own servers kept - and his file back byte for byte after the last."
    monkeypatch.setattr(clis, 'KNOWN', [{'name': 'devin', 'cmd': 'devin', 'acp': ['acp'], 'mcp_file': '.devin/mcp_config.local.json'}])
    f = tmp_path / '.devin' / 'mcp_config.local.json'; f.parent.mkdir()
    his = b'{"mcpServers": {"wiki": {"url": "https://wiki.example/mcp"}}}'; f.write_bytes(his)
    one, two = agenttools.own_file('devin', tmp_path), agenttools.own_file('devin', tmp_path)
    cfg = json.loads(f.read_text(encoding='utf-8'))['mcpServers']
    assert set(cfg) == {'wiki', 'taskuary'} and cfg['taskuary']['url'].endswith('?task=${TASKUARY_TASK}')
    assert all(v.startswith('${') for v in cfg['taskuary']['headers'].values()), cfg
    one(); assert 'taskuary' in f.read_text(encoding='utf-8')       # ...the other session is still on it
    two(); assert f.read_bytes() == his
    f.unlink(); f.parent.rmdir()
    agenttools.own_file('devin', tmp_path)()
    assert not f.parent.exists()                                     # ...and a folder made for it goes with it
    assert agenttools.own_file('gemini', tmp_path) is None           # ...a CLI that reads no file of its own is handed ours in session/new
