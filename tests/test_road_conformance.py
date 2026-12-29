"""EVERY AGENT ROAD, ONE LIFECYCLE (the owner, 2026-12-06: "how can we make sure tools work and no double things across all cli's and
api's/harness combos?"). One case per road - each CLI Taskuary knows, through the adapter it really runs on, and an AI card on each harness -
driven by ONE scripted stand-in model (tests/fake_road_cli.py) through the road's
REAL code: its launch (agents.acp_launch, agenttools.session_args / codex_args, claude_acp_options, codex_acp_config), its stream reading
(run_cli, ACPSteps), its session (general) and Taskuary's real tool server on a loopback port. The stand-in finds that server ONLY in what
the road handed it, lists its tools once as its session opens and never again (Codex's flaw 14 shape, f64fa23c0), and then:

  find_tools with `run`  ->  the found tool runs at once, as its own call, once
  propose                ->  exactly one card; the call holds until his press, and answers once with what came of it
  ask_owner              ->  exactly one question card; the call holds as every card's does - nothing after it runs or is drawn until his
                             answer, which is that call's answer: the same turn carries on, in the same session
  its last words         ->  the turn ends when its model stops: its words are its answer, drawn once, and no turn follows it
  a restart, then his next line  ->  the session resumed keeps all of it: nothing raised again, the found tool still callable

Every count is read off Taskuary's own records - the review rows, the to-do list, what was sent, the chat transcript - never off what
the stand-in says. A road that cannot be driven without its vendor's own binary is skipped with that reason; a road found handing its
agent fewer tools, or doing an act twice or never, is xfail(strict) with the finding, so its fix flips it. Invented people only."""
import json, os, sys, tempfile, threading, time
from pathlib import Path
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import agents, agenttools, clis, config, general, sendfilter, server, turnend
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

# ...the roads that hand their agent no tool server of Taskuary's: each agent answers in words, so find_tools, propose and ask_owner are never offered to it. Every ACP road is handed ours - in its
# session/new (agenttools.acp_servers), or the file of its own a CLI that starts none of those reads (agenttools.own_file); this is a CLI
# with no ACP to hand it on (muse)
UNWIRED = ("handed no Taskuary tool server: it has no ACP mode (clis.KNOWN `acp`) - it answers in words")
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
BEFORE, AFTER = 'One thing only you can tell me.', 'Book the room for the renewal call'
TURNS = [[{'call': 'find_tools', 'args': {'query': 'todos', 'run': {'add': [TODO]}}},           # ...a tool its session never listed, run at once
          {'call': 'propose', 'args': {'kind': 'email', 'to': ERIN, 'subject': 'Renewal call', 'text': LETTER}},
          {'say': BEFORE},
          {'call': 'ask_owner', 'args': {'questions': [{'question': ASKED, 'choices': ['Thursday', 'Friday']}]}},
          {'call': 'todos', 'args': {'add': [AFTER]}},          # ...the live shape (2026-12-18): the model goes on after its question - a call, its closing words
          {'say': FIRST}],
         [{'call': 'todos', 'args': {'add': [AGENDA]}},                                              # ...the found tool, by its own name, resumed
          {'say': SECOND}]]
# ...a CLI whose own wire the stand-in does not speak (opencode's JSON events, kimi's stream-json, muse's plain text) and that has no ACP:
# no session of it can be driven - and it is handed no tools to drive (UNWIRED), so there is nothing of Taskuary's on it to drive yet
OWN_WIRE = {r for r, v in ROADS.items() if not v['acp'] and v['cli'] != 'claude'}


# ── THE TURN'S ROW HAS ONE WRITER (consolidation step 2) ──────────────────────────────────────────────────────────────────────────────
STATES = ('starting', 'working', 'done', 'stopped', 'failed')
def watch_turns(s) -> list:
    """Every write of a turn row's State on store `s`, as sqlite itself sees it (a trigger on the table): -> the list the rogue ones land in -
    one no verb of turnend made (its frame is not on the stack), or one that wrote a state no turn has."""
    from taskuary import turnend
    rogue, mine = [], Path(turnend.__file__).name
    def seen(key, was, now):
        f, files = sys._getframe(1), []
        while f: files.append(Path(f.f_code.co_filename)); f = f.f_back
        if now not in STATES: rogue.append((key, was, now, 'no state of a turn'))
        elif mine not in [x.name for x in files] and files[0].parent.name == 'taskuary': rogue.append((key, was, now, f'written by {files[0].name}'))
        return 0
    with s.lock:
        s.cx.create_function('turn_written', 3, seen)
        s.cx.executescript("""CREATE TEMP TRIGGER turn_began AFTER INSERT ON main.chatlog WHEN NEW.Kind='turn' BEGIN SELECT turn_written(NEW.Key, NULL, NEW.State); END;
            CREATE TEMP TRIGGER turn_moved AFTER UPDATE OF State ON main.chatlog WHEN NEW.Kind='turn' AND OLD.State IS NOT NEW.State
            BEGIN SELECT turn_written(NEW.Key, OLD.State, NEW.State); END;""")
    return rogue


def _begun(s, tid, general, conversation, chatlog):
    general.wait_line(s, tid, 'Ask Erin to move the renewal call', line_id='l-1'); conversation.hear(s, tid, ['l-1'], turn=True)
def _answered(s, tid, general, conversation, chatlog):
    _begun(s, tid, general, conversation, chatlog); chatlog.at_work(s, tid, 'sid1')
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Erin is asked.')
def _went_on_under_his_line(s, tid, general, conversation, chatlog):
    _begun(s, tid, general, conversation, chatlog); chatlog.step(s, tid, 'sid1', 'a', {'k': 'said', 'text': 'Looking.'})
    general.wait_line(s, tid, 'And copy Gail', line_id='l-2'); conversation.hear(s, tid, ['l-2'])
    chatlog.step(s, tid, 'sid1', 'b', {'k': 'said', 'text': 'Copied Gail.'})
def _stopped(s, tid, general, conversation, chatlog):
    _begun(s, tid, general, conversation, chatlog); chatlog.pressed(s, tid, s.audit('task', tid, 'stopped_turn', 'owner'), 'stopped_turn')
def _failed(s, tid, general, conversation, chatlog):
    _begun(s, tid, general, conversation, chatlog); chatlog.failed(s, tid)
def _left_by_a_gone_process(s, tid, general, conversation, chatlog):
    _begun(s, tid, general, conversation, chatlog); chatlog.step(s, tid, 'sid1', 'a', {'k': 'said', 'text': 'Looking.'}); chatlog.rest(s, tid)
def _wrote_with_no_start(s, tid, general, conversation, chatlog):
    chatlog.step(s, tid, 'sid1', 'a', {'k': 'said', 'text': 'Looking.'}); s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Done.')
def _queued_at_his_press(s, tid, general, conversation, chatlog):
    turnend.start(s, tid); conversation.hear(s, tid, turn=True); chatlog.at_work(s, tid, 'sid1')
def _cut_by_its_road(s, tid, general, conversation, chatlog):
    from taskuary import turnend
    _begun(s, tid, general, conversation, chatlog); chatlog.at_work(s, tid, 'sid1'); turnend.cut(s, tid, 'sid1', 'acp', 'stopped')
WAYS = {f.__name__[1:]: (f, last) for f, last in ((_begun, 'starting'), (_answered, 'done'), (_went_on_under_his_line, 'working'), (_stopped, 'stopped'),
        (_failed, 'failed'), (_left_by_a_gone_process, 'done'), (_wrote_with_no_start, 'done'), (_queued_at_his_press, 'working'), (_cut_by_its_road, 'working'))}


@pytest.mark.parametrize('way', WAYS)
def test_every_way_a_turns_state_moves_is_turnends_write(way):
    "Whatever begins, moves or ends a turn - a hand-over, his line under it, his stop, a failure, an answer, a process gone - turnend wrote its State."
    from taskuary import chatlog, conversation
    s = MemoryStore(); tid = s.create_task({'Title': 'Move the renewal call', 'Kind': 'general', 'Status': 'in_progress'}, 'owner')
    rogue = watch_turns(s)
    f, last = WAYS[way]
    f(s, tid, general, conversation, chatlog)
    turns = s._rows("SELECT Key, State, Body FROM chatlog WHERE TaskId=? AND Kind='turn' ORDER BY Id", (tid,))
    assert turns and turns[-1]['State'] == last, [(t['Key'], t['State']) for t in turns]
    assert not rogue, f"a turn's State written outside turnend: {rogue}"
    assert sum(t['State'] in ('starting', 'working') for t in turns) <= 1, f'two turns at work: {[(t["Key"], t["State"]) for t in turns]}'


# ── A START IN FLIGHT IS ITS TURN'S ROW (consolidation step 4) ──────────────────────────────────────────────────────────────────
# However a start goes, what says "starting" is the row: every reader (the rail's status, the chat, the mutex a second start asks) agrees with
# it, a start that did not happen ends its row, and a restart - the process's memory gone - leaves a row that reads over, nothing started.
def _rows(s, tid) -> list: return [r['State'] for r in s._rows("SELECT State FROM chatlog WHERE TaskId=? AND Kind='turn' AND Parent IS NULL ORDER BY Id", (tid,))]
def _in_flight(s, tid) -> bool:
    "Is a start in flight, as every reader says it - each checked against the row."
    from taskuary import taskstate, turnend
    row, said = 'starting' in _rows(s, tid), turnend.starting(s, tid)
    assert said == row, f'the readers say {"a" if said else "no"} start is in flight; the rows read {_rows(s, tid)}'
    assert general.starting(s, tid) == general.at_work(s, tid) == taskstate.at_work(s, tid) == row, 'one fact, one answer'
    return row
def _gated(mp, mod, name):
    "`mod.name` stood in by a call that waits to be let go: the start stays in flight until then. -> (it was reached, let it go)."
    at, go = threading.Event(), threading.Event()
    mp.setattr(mod, name, lambda *a, **k: (at.set(), go.wait(20), None)[2])
    return at, go
def _his_line_at_rest(s, tid, mp):
    at, go = _gated(mp, general, '_start_behind')
    general.take_line(s, tid, 'Ask Erin to move the renewal call', wait=False)
    assert at.wait(5) and _in_flight(s, tid) and _rows(s, tid) == ['starting'], _rows(s, tid)
    go.set(); general.answered(tid, every=True, store=s)                 # ...its start, let go with nothing begun: over
    return 'done'
def _his_press_queued_it(s, tid, mp):
    "Trust on a held task, a mail handed over: the start is set going behind the press (ingest._spawn) - in flight before its thread has run."
    from taskuary import ingest
    at, go = threading.Event(), threading.Event()
    mp.setattr(ingest, 'has_room', lambda *a, **k: True); mp.setattr(ingest, 'first_ask', lambda *a, **k: 'Move the renewal call')
    mp.setattr(general, 'start_session', lambda *a, **k: (at.set(), go.wait(20), mock.Mock())[2])        # ...its CLI coming up, until let go
    ingest._spawn(ingest._auto_general, s, tid)
    assert _in_flight(s, tid) and at.wait(5) and _rows(s, tid) == ['starting'], _rows(s, tid)
    go.set(); assert until(lambda: 'starting' not in _rows(s, tid), 5)
    return 'done'
def _a_check_back(s, tid, mp):
    from taskuary import checkback
    seen = []
    mp.setattr(general, 'session_for', lambda t: None)
    mp.setattr(general, 'start_session', lambda *a, **k: mock.Mock(send_prompt=lambda *a, **k: seen.append((_in_flight(s, tid), _rows(s, tid)))))
    checkback.fire(s, tid, 'ask Erin again')
    assert seen == [(True, ['starting'])], seen
    return 'done'
def _the_house_is_full(s, tid, mp):
    from taskuary import ingest, turnend
    mp.setattr(ingest, 'has_room', lambda *a, **k: False)
    turnend.start(s, tid); assert _in_flight(s, tid)                    # ...as its spawn marks it (ingest._spawn)
    ingest._auto_general(s, tid)
    assert s.get_dispatch(tid), 'queued for room: the drain starts it'
    return 'done'
def _refused(s, tid, mp):
    def no(*a, **k): raise RuntimeError('No AI is connected')
    mp.setattr(general, 'say_line', no)
    with pytest.raises(RuntimeError): general.take_line(s, tid, 'Ask Erin to move the renewal call')
    return 'done'
def _failed_as_it_started(s, tid, mp):
    def no(*a, **k): raise RuntimeError('the CLI did not come up')
    mp.setattr(general, 'provider_options', lambda store: [{'pick': 'connector:1'}]); mp.setattr(general, 'start_session', no)
    s.enqueue_dispatch(tid, None, 'assistant', 'claude is not signed in', turn=general.SETUP_TURN)
    assert general.retry_turn(s, tid) and until(lambda: 'starting' not in _rows(s, tid), 5), _rows(s, tid)
    return 'failed'            # ...its own row fails where it stands, its line on it (blackboard.record_failure) - never closed empty and dropped'
def _stopped_while_starting(s, tid, mp):
    from taskuary import turnend
    at, go = _gated(mp, general, '_start_behind')
    general.take_line(s, tid, 'Ask Erin to move the renewal call', wait=False)
    assert at.wait(5) and _in_flight(s, tid)
    assert turnend.stop(s, tid), 'his Stop is heard while it starts'
    assert turnend.stopped_start(s, tid), 'and the turn that begins reads it off the row'
    go.set()
    return 'stopped'
def _a_restart_as_the_app_comes_up(s, tid, mp):
    from taskuary import turnend
    turnend.start(s, tid); assert _in_flight(s, tid)
    turnend._BEHIND.clear()                                              # ...the process is gone, and all it held in memory with it
    assert turnend.unowned(s) == 1
    return 'done'
def _a_restart_read_at_its_first_open(s, tid, mp):
    from taskuary import chatlog, turnend
    general.wait_line(s, tid, 'Ask Erin to move the renewal call', line_id='l-1')
    turnend.start(s, tid); assert _in_flight(s, tid)
    turnend._BEHIND.clear()
    chatlog.rest(s, tid)
    return 'done'
STARTS = {f.__name__[1:]: f for f in (_his_line_at_rest, _his_press_queued_it, _a_check_back, _the_house_is_full, _refused, _failed_as_it_started,
                                      _stopped_while_starting, _a_restart_as_the_app_comes_up, _a_restart_read_at_its_first_open)}


@pytest.mark.parametrize('way', STARTS)
def test_however_a_start_goes_its_row_says_so_and_nothing_else_is_needed(way, monkeypatch):
    "His line, a press that queues it, a check-back, a full house, a refusal, a failure, his Stop, a restart: the row reads the truth at each step."
    from taskuary import chatlog, taskstate, terminal, turnend
    monkeypatch.setattr(terminal, 'SESSIONS', {})
    s = MemoryStore(); tid = s.create_task({'Title': 'Move the renewal call', 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 'owner')
    rogue = watch_turns(s)
    assert not _in_flight(s, tid)
    last = STARTS[way](s, tid, monkeypatch)
    assert until(lambda: not turnend.starting(s, tid), 5) and not _in_flight(s, tid), f'the start is through, and its row reads {_rows(s, tid)}'
    assert _rows(s, tid)[-1:] == [last], f'how it went is on its row: {_rows(s, tid)}'
    assert not taskstate.working(s, tid), 'nothing is at work, and nothing was started by itself'
    assert [x for x in chatlog.read(s, tid, 'everything')['items'] if x['kind'] == 'turn' and x.get('state') in chatlog.LIVE] == [], 'no turn is drawn at work'
    assert not rogue, f"a turn's State written outside turnend: {rogue}"


def test_a_line_accepted_behind_a_turn_at_work_is_the_start_under_it_as_that_turn_ends():
    "His next line while a turn works: at work without a beat between the two turns - the start waits behind that turn, then is the row under it."
    from taskuary import chatlog, conversation, turnend
    s = MemoryStore(); tid = s.create_task({'Title': 'Move the renewal call', 'Kind': 'general', 'Status': 'in_progress'}, 'owner')
    rogue = watch_turns(s)
    _begun(s, tid, general, conversation, chatlog); chatlog.at_work(s, tid, 'sid1')
    turnend.start(s, tid, behind=True)
    assert _rows(s, tid) == ['working'] and turnend.starting(s, tid), 'nothing begins over a turn at work'
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Erin is asked.')
    assert _rows(s, tid) == ['done', 'starting'] and turnend.starting(s, tid), _rows(s, tid)
    conversation.hear(s, tid, turn=True)
    assert _rows(s, tid) == ['done', 'starting'], f'the turn that begins takes that row over: {_rows(s, tid)}'
    turnend.unstart(s, tid)
    assert _rows(s, tid) == ['done', 'done'] and not turnend.starting(s, tid) and not rogue, (_rows(s, tid), rogue)


def test_a_turns_row_keeps_the_road_it_ran_on():
    "The wire is on the turn's row when its end is filed or cut - once, never written over by a later end on another wire."
    from taskuary import chatlog, conversation, turnend
    s = MemoryStore(); tid = s.create_task({'Title': 'Move the renewal call', 'Kind': 'general', 'Status': 'in_progress'}, 'owner')
    _begun(s, tid, general, conversation, chatlog); chatlog.at_work(s, tid, 'sid1')
    road = lambda: json.loads(s._rows("SELECT Body FROM chatlog WHERE TaskId=? AND Kind='turn' ORDER BY Id DESC LIMIT 1", (tid,))[0]['Body']).get('road')
    assert road() is None
    turnend.cut(s, tid, 'sid1', 'acp', 'stopped'); assert road() == 'acp'
    turnend.cut(s, tid, 'sid1', 'hook', 'stopped'); assert road() == 'acp'
    turnend.cut(s, tid, 'another', 'live', 'stopped'); assert road() == 'acp'


# ── A TURN HELD AT HIS CARD: ITS CARD'S ROW SAYS SO, ITS OWN STAYS AT WORK ───────────────────────────────────────────────────────────────────────
def _turn(s, tid) -> tuple:
    "(State of the newest turn row of the task, the review of the card a call of this process waits at - its card's row, cardrow.waiting)."
    from taskuary import cardrow, chatlog
    r = s._rows("SELECT State FROM chatlog WHERE TaskId=? AND Kind='turn' ORDER BY Id DESC LIMIT 1", (tid,))
    c = cardrow.waiting(s, tid) if chatlog.call_waits(s, tid) else None
    return (r[0]['State'] if r else None, c and json.loads(c['Body']).get('review'))
def _by_a_tool(s, tid, rid, gone):
    "A tool's call held at the card it raised (agenttools.wait_for -> presswait.hold); -> how his press lets it go."
    from taskuary import presswait
    done = threading.Event()
    th = threading.Thread(target=lambda: presswait.hold([rid], done.is_set, gone=gone, at=(s, tid)), daemon=True); th.start()
    return th, lambda: (done.set(), presswait.moved(s, tid))     # ...a press says its task changed (store._poke), which is what lets the call go
def _by_its_token(s, tid, rid, gone):
    "A CLI's own call held through its card's token (the hook, the ACP gate, the API loop: presswait.wait)."
    from taskuary import presswait
    tok = json.loads(s.get_review(rid)['DraftText'])['wait']
    presswait.new(tok); presswait.filed(tok, s, tid, rid)
    th = threading.Thread(target=lambda: presswait.wait(tok, gone=gone), daemon=True); th.start()
    return th, lambda: presswait.release(tok, presswait.APPROVED)
HOLDS = {'a tool': _by_a_tool, 'its token': _by_its_token}
@pytest.mark.parametrize('ends', ['his press', 'its turn is over', 'no turn was open'])
@pytest.mark.parametrize('by', HOLDS)
def test_a_turn_held_at_his_card_reads_held_on_its_cards_row_until_the_call_is_let_go(by, ends, monkeypatch):
    "Whatever road holds the call and however the hold ends: its card's row reads waits while it does (cardrow), the turn's own row at work, written by turnend alone."
    from taskuary import chatlog, conversation, presswait, turnend
    monkeypatch.setattr(presswait, 'SETTLE_EVERY', 0.02)
    s = MemoryStore(); tid = s.create_task({'Title': 'Move the renewal call', 'Kind': 'general', 'Status': 'in_progress'}, 'owner')
    rogue = watch_turns(s)
    if ends != 'no turn was open': _begun(s, tid, general, conversation, chatlog); chatlog.at_work(s, tid, 'sid1')
    rid = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps({'action': 'shell_act', 'sid': 'sid1', 'command': 'git push',
                                                                                                         'wait': f'tok-{by}-{ends}'.replace(' ', '-')})})
    over = threading.Event()
    th, press = HOLDS[by](s, tid, rid, over.is_set)
    assert until(lambda: _turn(s, tid) == ('working', rid), 5), f'held {by}, its rows read {_turn(s, tid)}'
    assert presswait.holding(rid, (s, tid))
    assert [x['state'] for x in chatlog.read(s, tid, 'everything')['items'] if x['kind'] == 'turn'][-1] == 'working', "to the chat's readers it is one turn, still open"
    if ends == 'its turn is over':
        s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Stopped here.'); over.set(); th.join(10)
        assert _turn(s, tid) == ('done', None), f'a turn that ended while held stays ended: {_turn(s, tid)}'
    else:
        press(); th.join(10)
        assert _turn(s, tid) == ('working', None), f'his press answered the call: the same row is at work again, not {_turn(s, tid)}'
    assert not th.is_alive() and not presswait.holding(at=(s, tid))
    assert not rogue, f"a turn's State written outside turnend: {rogue}"


def test_a_card_logged_before_the_turn_its_held_call_opens_stands_in_that_turn():
    """CI's flake on 'no turn was open': the chat's worker logged the card before the hold opened the turn its call is held in, the turn's
    row landed under the waiting card, and nothing under a waiting card is drawn - the turn was gone from the chat. Forced here in that order:
    the card is that turn's, drawn in it, whichever was written first."""
    from taskuary import chatlog, turnend
    s = MemoryStore(); tid = s.create_task({'Title': 'Move the renewal call', 'Kind': 'general', 'Status': 'in_progress'}, 'owner')
    rid = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps({'action': 'shell_act', 'sid': 'sid1', 'command': 'git push', 'wait': 'tok-first'})})
    chatlog.advance(s, tid)
    assert s._rows("SELECT 1 FROM chatlog WHERE TaskId=? AND Key=?", (tid, f'r:{rid}')), 'the card is logged before the hold begins'
    assert _turn(s, tid)[1] == rid, 'the raise wrote which call waits at it, with the card'
    turns = [x for x in chatlog.read(s, tid, 'everything')['items'] if x['kind'] == 'turn']
    assert turns and turns[-1]['state'] == 'working', 'the turn holding at the card is drawn'
    assert [c.get('review') for c in turns[-1].get('cards') or []] == [rid], 'and the card stands in it'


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
        self.s = s = MemoryStore(); self.rogue = watch_turns(s)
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
        self._serve(mp)

    def _serve(self, mp):
        from taskuary import learning, outbound, terminal
        s = self.s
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
        general.IDLED.pop(self.tid, None); acpcoding.IDLED.pop(self.tid, None); general.answered(self.tid, every=True, store=self.s)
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
    assert _turn(w.s, w.tid) == ('working', letter['ReviewId']), f"{w.road}: held at its card, its rows read {_turn(w.s, w.tid)}"
    w.press(letter['ReviewId'])
    assert until(lambda: w.calls('propose'), 20), f'{w.road}: the held propose never answered after his press'
    [went] = w.calls('propose')
    assert not went['error'] and json.loads(went['answer']).get('review') == letter['ReviewId'] and 'Sent the email' in json.loads(went['answer']).get('done', ''), f'{w.road}: its answer is not what came of his press: {went}'
    # ...ask_owner: exactly one question card, and its call waits at it as every card's does (the owner, 2026-12-18: questions hold like a
    # card - his live app: the agent asked, went on, and its closing words stood under the waiting question): what it said before is drawn,
    # and nothing it would do after runs or is drawn until he answers
    assert until(lambda: len(w.cards()) == 2 and w.cards()[1]['Status'] == 'pending', 20), f'{w.road}: no question card: {w.cards()}'
    asked = w.cards()[1]
    assert until(lambda: w.said(BEFORE) == 1, 10), f'{w.road}: its words before the question were not drawn'
    time.sleep(1)       # the sleep is the point: a call that does not hold answers within it, and the model goes on
    assert not w.calls('ask_owner') and not w.calls('todos'), f'{w.road}: the question did not hold its call: {w.events("call")}'
    assert _turn(w.s, w.tid) == ('working', asked['ReviewId']), f"{w.road}: held at its question, its rows read {_turn(w.s, w.tid)}"
    assert w.said(FIRST) == 0 and AFTER not in w.todos(), f'{w.road}: it went on under its question: {w.todos()}'
    last = [x for x in w.page()['items'] if x.get('kind') == 'turn'][-1]
    assert [c.get('review') for c in last.get('cards') or []][-1:] == [asked['ReviewId']] and (last['cards'][-1].get('after') in (None, (last.get('steps') or [{}])[-1].get('id'))), \
        f"{w.road}: the question is not the last thing drawn: {json.dumps(last, default=str)[:1500]}"
    # ...his answer is that call's answer, in his words; the same turn carries on in the same session - no turn of its own
    w.press(asked['ReviewId'], shown=json.loads(asked['DraftText']), fields={'answers': ['Thursday']})
    assert until(lambda: w.calls('ask_owner'), 20) and 'Thursday' in w.calls('ask_owner')[0]['answer'] and not w.calls('ask_owner')[0]['error'], w.calls('ask_owner')
    assert until(lambda: _rows(w.s, w.tid)[-1:] == ['done'] and not w.page()['working'], 30), f'{w.road}: the turn never ended: {_rows(w.s, w.tid)} {w.events()}'
    assert len(w.events('turn')) == 1 and len(w.events('listed')) == 1, f"{w.road}: his answer began a turn or a session of its own: {w.events('turn')}"
    assert until(lambda: w.said(FIRST) == 1, 10) and w.todos().count(AFTER) == 1, f'{w.road}: it did not carry on after his answer: {w.todos()}'
    # ── A RESTART, THEN HIS NEXT LINE: TURN 2, ON THE CONVERSATION RESUMED ──
    w.restart()
    w.line('Also put the agenda on my list')
    assert until(lambda: len(w.events('turn')) == 2 and len(w.calls('todos')) == 2 and w.said(SECOND) and not w.page()['working'], 40), \
        f'{w.road}: the resumed turn never ended: {w.events()}'
    assert until(lambda: w.said(SECOND), 10), f'{w.road}: its resumed words were never drawn'
    # ...resumed, never a fresh session: and its opening lists the tool found before, at once
    again = w.events('listed')[-1]
    assert again['resumed'], f'{w.road}: his next line opened a fresh session, not the one it was working in'
    assert set(again['names']) == core | {'todos'}, f"{w.road}: resumed it was handed {sorted(again['names'])}"
    assert not w.calls('todos')[1]['error'] and AGENDA in w.calls('todos')[1]['answer'], w.calls('todos')
    # ── EACH THING ONCE, BY TASKUARY'S OWN RECORDS ──
    assert [c['name'] for c in w.events('call')] == ['find_tools', 'propose', 'ask_owner', 'todos', 'todos'], w.events('call')
    assert [(r['ReviewId'], r['Status']) for r in w.cards()] == [(letter['ReviewId'], 'approved'), (asked['ReviewId'], 'approved')], \
        f'{w.road}: cards raised or settled other than once each: {[(r["ReviewId"], r["Kind"], r["Status"]) for r in w.cards()]}'
    assert len(w.sent) == 1 and w.sent[0]['body'].startswith(LETTER), f'{w.road}: sent {len(w.sent)} times: {w.sent}'
    assert (w.todos().count(TODO), w.todos().count(AFTER), w.todos().count(AGENDA)) == (1, 1, 1), f'{w.road}: to-dos {w.todos()}'
    # ...the transcript: two turns, each call drawn once as the tool it ran (find_tools' run as todos), each card once, each answer once
    assert len(w.log_rows('turn')) == 2, [(r['Key'], r['State'], r['Body'][:400]) for r in w.log_rows('turn')]
    assert {t: len(w.steps(t)) for t in ('find_tools', 'todos', 'propose', 'ask_owner')} == \
        {'find_tools': 0, 'todos': 3, 'propose': 1, 'ask_owner': 1}, f'{w.road}: steps {[json.loads(r["Body"]).get("name") for r in w.log_rows("step")]}'
    assert sorted(r['Key'] for r in w.log_rows('card')) == sorted(f"r:{r['ReviewId']}" for r in w.cards()), w.log_rows('card')
    assert (w.said(BEFORE), w.said(FIRST), w.said(SECOND)) == (1, 1, 1), f'{w.road}: its words drawn {(w.said(BEFORE), w.said(FIRST), w.said(SECOND))} times'
    # ...and each turn's row is the turn's record: its State written by turnend alone, the wire it ran on kept on it
    assert not w.rogue, f"{w.road}: a turn's State written outside turnend: {w.rogue}"
    wire = 'acp' if ROADS[w.road]['acp'] else 'live'
    assert [json.loads(r['Body']).get('road') for r in w.log_rows('turn')] == [wire] * 2, f"{w.road}: {[r['Body'][:300] for r in w.log_rows('turn')]}"
    # ...and nothing of a turn outlives it: the thread that stands by for his Stop ends with its turn (agents.run_acp - one stayed per turn)
    assert until(lambda: not [t for t in threading.enumerate() if t.name == 'acp-stop-backstop'], 5), f'{w.road}: a turn that ended left its stop standing by'
    # ...and Taskuary started no turn of its own: two turns, his two lines
    assert len(w.events('turn')) == 2, f"{w.road}: a turn nobody asked for: {w.events('turn')}"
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


# ── WHERE THE AGENT STOPS AND TASKUARY TAKES OVER ─────────────────────────────────────────────────────────────────────────────────────
# Whatever happens to the agent - its call lost by its client, its process dead, a turn at work - what he does and what comes in reaches it, once:
# never dropped, never told twice, nothing sent twice. The roads: a CLI on its own command line, and one behind an ACP adapter
WAKES = ['claude', 'codex-acp']
PROPOSE = {'call': 'propose', 'args': {'kind': 'email', 'to': ERIN, 'subject': 'Renewal call', 'text': LETTER}}
ASK = {'call': 'ask_owner', 'args': {'questions': [{'question': ASKED, 'choices': ['Thursday', 'Friday']}]}}
NEXT = [[{'say': f'Turn {i}.'}] for i in range(2, 6)]


@pytest.fixture
def world(tmp_path, monkeypatch):
    "world(road, turns) -> a World on that script, its calls held for as long as his press takes, as they are for him."
    from taskuary import presswait
    monkeypatch.setattr(presswait, 'HOLD_MAX', None)
    made = []
    def make(road, turns):
        w = World(road, tmp_path, monkeypatch); made.append(w)
        (tmp_path / 'script.json').write_text(json.dumps(turns), encoding='utf-8'); return w
    yield make
    for w in made: w.close()


def told(w, words) -> int:
    "How many times `words` reached the agent as news: in a call's answer it read, or in a turn's prompt - past the line of his that each prompt's goal is headed with."
    news = lambda p: '\n'.join(x for x in str(p or '').splitlines() if not x.startswith('His latest line: '))
    return sum(words in str(e.get('answer') or '') for e in w.events('call')) + sum(words in news(e.get('prompt')) for e in w.events('turn'))
def told_once(w, words, secs=25):
    until(lambda: told(w, words), secs); until(lambda: not w.page()['working'], 15); time.sleep(1)
    assert told(w, words) == 1, f'{words!r} reached the agent {told(w, words)} times: {[(e["ev"], str(e.get("answer") or e.get("prompt"))[-160:]) for e in w.events() if e["ev"] in ("call", "turn")]}'
def mail(w, text, n=[0]):
    from taskuary import ingest
    n[0] += 1
    m = {'TaskId': w.tid, 'Channel': 'email', 'FromName': 'Erin Blake', 'FromEmail': ERIN, 'Subject': 'Renewal call', 'BodyText': text, 'OwnText': text, 'Status': 'routed',
         'ExternalId': f'x{n[0]}', 'ConversationId': 'conv-1', 'SentAt': time.strftime('%Y-%m-%d %H:%M:%S')}
    ingest.thread_moved(w.s, w.tid, {'from_name': 'Erin Blake', 'from_email': ERIN, 'body': text, 'channel': 'email', 'subject': 'Renewal call'}, w.s.add_message(m), None, 'triage', vouched=True)


@pytest.mark.parametrize('road', WAKES)
@pytest.mark.parametrize('what', ['approve', 'answer', 'line', 'mail'])
def test_what_he_does_at_a_card_whose_call_was_lost_reaches_the_agent(world, road, what):
    """The agent's client loses the held call - its connection breaks, its own limit - and the turn goes on. His press was taken for that call's
    answer and nobody was woken: the letter went, and the agent never heard of it."""
    w = world(road, [[{**(ASK if what == 'answer' else PROPOSE), 'drop': 1}, {'wait': 4}, {'say': 'It is on a card.'}], *NEXT])
    w.line('Ask Erin to move the renewal call'); assert until(lambda: w.events('call') and w.cards('pending'), 25)
    r = w.cards()[0]
    if what == 'approve': w.press(r['ReviewId'])
    elif what == 'answer': w.press(r['ReviewId'], shown=json.loads(r['DraftText']), fields={'answers': ['Thursday']})
    elif what == 'line': w.line('Make it Friday instead')
    else: mail(w, 'The room is 4B now. Erin')
    told_once(w, {'approve': 'Sent the email', 'answer': 'Thursday', 'line': 'Make it Friday instead', 'mail': 'The room is 4B now'}[what])
    assert len(w.sent) == (what == 'approve')


@pytest.mark.parametrize('road', WAKES)
def test_a_lost_call_made_again_waits_at_the_card_it_raised(world, road):
    w = world(road, [[{**PROPOSE, 'drop': 1}, PROPOSE, {'say': 'Erin is asked.'}], *NEXT])
    w.line('Ask Erin to move the renewal call'); assert until(lambda: len(w.events('asked')) > 1 and w.cards('pending'), 25)
    time.sleep(1); w.press(w.cards()[0]['ReviewId'])
    told_once(w, 'Sent the email')
    assert len(w.cards()) == 1 and len(w.sent) == 1, 'one letter, one card'


def test_a_letter_he_asks_for_after_his_no_to_a_lost_call_is_a_new_card(world):
    "The same call again was answered with his old no: he had asked for it since, and no card came up."
    w = world('codex-acp', [[{**PROPOSE, 'drop': 1}, {'wait': 5}, {'say': 'Waiting.'}], [PROPOSE, {'say': 'On its card.'}], *NEXT])
    w.line('Ask Erin to move the renewal call'); assert until(lambda: w.cards('pending'), 25); time.sleep(2)
    w.press(w.cards()[0]['ReviewId'], verb='reject'); until(lambda: not w.page()['working'], 15)
    w.line('Send it after all'); assert until(lambda: w.cards('pending'), 25), [e.get('answer') for e in w.events('call')]


def test_a_lost_call_of_several_made_again_hears_the_one_he_sent_meanwhile(world):
    "Made again it waited at the one still open alone, and its answer left out the letter that had gone."
    two = {'call': 'propose', 'args': {'kind': 'email', 'items': [{'to': ERIN, 'subject': 'Renewal call', 'text': LETTER},
                                                                  {'to': 'gail@northwind.example', 'subject': 'Room', 'text': 'Hi Gail - could you book the room? Alex'}]}}
    w = world('codex-acp', [[{**two, 'drop': 1}, {'wait': 4}, two, {'say': 'Both asked.'}], *NEXT])
    w.line('Ask them both'); assert until(lambda: len(w.cards('pending')) == 2, 25); time.sleep(1.5)
    w.press(w.cards()[0]['ReviewId']); assert until(lambda: len(w.sent) == 1, 10)
    assert until(lambda: len(w.events('asked')) == 2, 15); time.sleep(1.5); w.press(w.cards('pending')[0]['ReviewId'])
    heard = lambda: [e for e in w.events('call') if not e['error']]
    assert until(heard, 25); got = json.loads(heard()[-1]['answer'])
    assert len(w.cards()) == len(w.sent) == 2 and [bool(r.get('done')) for r in got['results']] == [True, True], got


@pytest.mark.parametrize('road', WAKES)
@pytest.mark.parametrize('what', ['line', 'mail', 'check'])
def test_what_came_in_under_a_turn_that_died_is_heard_by_the_next(world, road, what):
    "Handed to a turn at work, or queued behind it, it died with that turn: the agent's process ended, and nobody said it again."
    from taskuary import checkback
    w = world(road, [[{'wait': 3}, {'exit': 1}], *NEXT])
    w.line('Ask Erin to move the renewal call'); assert until(lambda: w.events('turn'), 25); time.sleep(1)
    if what == 'line': w.line('And copy Gail on it')
    elif what == 'mail': mail(w, 'The room is 4B now. Erin')
    else: checkback.fire(w.s, w.tid, 'the refund cleared')
    words = {'line': 'And copy Gail on it', 'mail': 'The room is 4B now', 'check': 'the refund cleared'}[what]
    until(lambda: any(words in str(e['prompt']) for e in w.events('turn')[1:]), 25); time.sleep(1)
    assert sum(words in str(e['prompt']) for e in w.events('turn')[1:]) == 1, [e['prompt'][-160:] for e in w.events('turn')]


@pytest.mark.parametrize('road', WAKES)
def test_a_line_under_a_card_of_several_is_heard(world, road):
    "One call with `items`: its answer was the items' record alone, and what he typed in place of a press was in none of it."
    w = world(road, [[{'call': 'propose', 'args': {'kind': 'email', 'items': [{'to': ERIN, 'subject': 'Renewal call', 'text': LETTER},
                                                                              {'to': 'gail@northwind.example', 'subject': 'Room', 'text': 'Hi Gail - could you book the room? Alex'}]}},
                      {'say': 'Changed.'}], *NEXT])
    w.line('Ask them both'); assert until(lambda: len(w.cards('pending')) == 2, 25); time.sleep(.5)
    w.line('Make it Friday instead'); told_once(w, 'Make it Friday instead')
    assert not w.sent


def test_nothing_is_put_into_a_turn_held_at_a_card(world, monkeypatch):
    "claude's adapter breaks the call at work off to take words in mid-turn: a note of Taskuary's under a card waits for the turn's end."
    from taskuary import waitroom
    w = world('codex-acp', [[PROPOSE, {'say': 'Erin is asked.'}], *NEXT])
    w.line('Ask Erin to move the renewal call'); assert until(lambda: w.cards('pending'), 25); time.sleep(.5)
    ses, steered = general.session_for(w.tid), []
    monkeypatch.setattr('taskuary.clipool.steerable', lambda key: True); monkeypatch.setattr(type(ses), 'steer', lambda self, *a, **k: steered.append(a) or True)
    monkeypatch.setattr(waitroom, '_by', lambda x: 'owner')
    w.s.add_waiting(w.tid, 'The checks went red', 'router'); waitroom.deliver(w.s, w.tid)
    assert not steered and w.cards('pending')


# WHO MARKS A LINE HEARD AGAINST WHO TELLS IT: each order that lost or doubled one (random runs, 2026-12-29), forced
@pytest.mark.parametrize('road', [*WAKES, 'claude-acp'])
@pytest.mark.parametrize('when', ['as the card goes up', 'before its call waits'])
def test_a_line_typed_as_its_card_comes_up_is_told_once(world, monkeypatch, road, when):
    """His line looked for a held call before the card was up and was written after: the call's answer named the line drawn last, older than the card, as
    what set it aside, and the next turn told the one that did. Written before the call began to wait, it was in the answer and told again by the next turn."""
    from taskuary import checkback
    w, mine, late = world(road, [[{'wait': 1.5}, PROPOSE, {'say': 'Changed.'}], *NEXT]), threading.local(), 'Make it Friday instead'
    if when == 'as the card goes up':
        take, write = general.take_line, w.s.one_write
        def line(store, tid, text, *a, **k): mine.late = text == late; return take(store, tid, text, *a, **k)
        def one_write(*a, **k):
            if getattr(mine, 'late', False): mine.late = False; assert until(lambda: w.cards('pending'), 25)
            return write(*a, **k)
        monkeypatch.setattr(general, 'take_line', line); monkeypatch.setattr(w.s, 'one_write', one_write)
        w.line('Ask Erin to move the renewal call'); assert until(lambda: w.events('turn'), 25); w.line(late)
    else:
        held, typed = agenttools.held, []
        def first(*a, **k):
            if not typed: typed.append(w.c.post(f'/api/tasks/{w.tid}/assistant/messages', json={'text': late}))
            return held(*a, **k)
        monkeypatch.setattr(agenttools, 'held', first); w.line('Ask Erin to move the renewal call')
    told_once(w, late); checkback.fire(w.s, w.tid, 'the refund cleared'); told_once(w, 'the refund cleared'); told_once(w, late)
    assert w.calls('propose') and 'Ask Erin to move' not in w.calls('propose')[0]['answer'], 'a line older than the card set nothing aside'


@pytest.mark.parametrize('road', [*WAKES, 'claude-acp'])
def test_a_turn_that_begins_before_an_answer_is_marked_told_says_none_of_it(world, monkeypatch, road):
    from taskuary import checkback
    w, real, began = world(road, [[PROPOSE, {'say': 'Noted.'}], *NEXT]), agenttools.delivered, []
    def late(store, tid, given, *a, **k):
        if any(ids for ids, _ in given or ()):
            checkback.fire(w.s, w.tid, 'the refund cleared'); began.append(until(lambda: len(w.events('turn')) > 1, 15))
        return real(store, tid, given, *a, **k)
    monkeypatch.setattr(agenttools, 'delivered', late)
    w.line('Ask Erin to move the renewal call'); assert until(lambda: w.cards('pending'), 25); time.sleep(.5)
    mail(w, 'The room is 4B now. Erin'); assert until(lambda: began, 30) and began[0], 'the next turn began first'
    told_once(w, 'The room is 4B now'); told_once(w, 'the refund cleared')


@pytest.mark.parametrize('road', [*WAKES, 'claude-acp'])
@pytest.mark.parametrize('what', ['approve', 'line', 'mail'])
def test_an_answer_the_transport_took_and_the_agent_never_read_is_told(world, road, what):
    "Its client gave the call up in the instant the answer was written: the closing socket took it, and it was marked told to nobody."
    w = world(road, [[{**PROPOSE, 'unread': True}, {'wait': 1}, {'say': 'No answer came.'}], *NEXT])
    w.line('Ask Erin to move the renewal call'); assert until(lambda: w.cards('pending'), 25); time.sleep(.5)
    if what == 'approve': w.press(w.cards()[0]['ReviewId'])
    elif what == 'line': w.line('Make it Friday instead')
    else: mail(w, 'The room is 4B now. Erin')
    told_once(w, {'approve': 'Sent the email', 'line': 'Make it Friday instead', 'mail': 'The room is 4B now'}[what])
    assert len(w.sent) == (what == 'approve')


def test_the_same_call_after_an_answer_it_never_read_gets_that_answer_and_no_second_card(world):
    w = world('codex-acp', [[{**PROPOSE, 'unread': True}, PROPOSE, {'say': 'Erin is asked.'}], *NEXT])
    w.line('Ask Erin to move the renewal call'); assert until(lambda: w.cards('pending'), 25); time.sleep(.5)
    w.press(w.cards()[0]['ReviewId']); assert until(lambda: len(w.calls('propose')) == 2, 25), w.events('call')
    assert 'Sent the email' in w.calls('propose')[1]['answer'] and len(w.cards()) == len(w.sent) == 1, w.calls('propose')


# ...AND IN ANY ORDER: his lines, mails, checks, and Taskuary's own words at random moments around turns that begin, end and lose their calls. The seed
# is the run: HANDOFF_SEED and HANDOFF_N play another, or a longer one
@pytest.mark.parametrize('road', ['claude-acp', 'codex-acp'])
def test_whatever_comes_in_at_any_moment_is_heard_once(world, road):
    import random
    from taskuary import checkback
    seed, n = int(os.environ.get('HANDOFF_SEED') or 7), int(os.environ.get('HANDOFF_N') or 14)
    rnd = random.Random(seed)
    lose = lambda i: {'call': 'propose', 'args': {**PROPOSE['args'], 'subject': f'Renewal {i}'}, 'drop': .3}
    w = world(road, [[*([lose(i)] if rnd.random() < .3 else []), {'wait': rnd.choice([.1, .3, .8])}, {'say': f'Turn {i}.'}] for i in range(300)])
    w.line('Ask Erin to move the renewal call'); assert until(lambda: w.events('turn') and not w.page()['working'], 25)
    ways = {'mail': lambda t: mail(w, f'Please note {t}'), 'check': lambda t: checkback.fire(w.s, w.tid, t),
            'line': lambda t: w.c.post(f'/api/tasks/{w.tid}/assistant/messages', json={'text': f'Do {t}'}), 'said': lambda t: general.to_agent(w.s, w.tid, f'It is done: {t}', pressed=True, start=True)}
    def press():
        for r in w.cards('pending')[:1]: w.c.post(f"/api/reviews/{r['ReviewId']}/decide", headers=OWNER, json={'verb': 'approve'})
    put = []
    for i in range(n):
        for j in range(rnd.choice([1, 1, 2])):
            k = rnd.choice(sorted(ways)); put.append(f'K{i:02}{j}{k}'); threading.Thread(target=ways[k], args=(put[-1],), daemon=True).start()
        time.sleep(rnd.uniform(0, .8))
        if rnd.random() < .4: press()
    end = time.time() + 40                          # ...what waits under a card goes with that card's press: pressed until none stands
    while time.time() < end and not (all(told(w, t) for t in put) and not w.page()['working']): press(); time.sleep(.3)
    lost, twice = [t for t in put if not told(w, t)], [t for t in put if told(w, t) > 1]
    assert not lost and not twice, f'seed {seed}: of {len(put)}, lost {lost}, told twice {twice}'
    assert len(w.sent) == len([r for r in w.cards() if r['Status'] in ('approved', 'edited')]), 'every letter he approved went, once'


# ...AND THE CLI'S OWN CALLS, held at Taskuary's hook as its tools are held at the server
def hooked(w, cmd):
    "The CLI's PreToolUse hook on its own shell command, as its curl asks: -> (its connection, the answer it is given)."
    import http.client
    c, box = http.client.HTTPConnection('127.0.0.1', w.srv.servers[0].sockets[0].getsockname()[1], timeout=60), {}
    c.request('POST', f'/api/hooks/claude/browser?task={w.tid}&own=1', json.dumps({'hook_event_name': 'PreToolUse', 'session_id': 'x', 'tool_name': 'Bash', 'tool_use_id': cmd,
              'cwd': tempfile.gettempdir(), 'tool_input': {'command': cmd}}), {'Content-Type': 'application/json', **OWNER})
    def read():
        try: box.update(answered=True, **json.loads(c.getresponse().read().decode()))
        except Exception as e: box['gone'] = repr(e)
    threading.Thread(target=read, daemon=True).start()
    return c, box
def refused(box): return (box.get('hookSpecificOutput') or {}).get('permissionDecision') == 'deny'
FORCED = 'git push --force origin main'


def test_a_command_of_its_own_whose_hook_hung_up_is_run_by_his_press_and_told(world, monkeypatch):
    "The hook's caller went (Esc, the CLI's own limit): his press let go a call nobody made any more - nothing ran, and the card said it had."
    import socket
    from taskuary import shellgate
    ran = []
    monkeypatch.setattr(shellgate, 'launch_owner', lambda tid, p, env: (ran.append(p['command']), (0, 'forced update', None))[1])
    w = world('claude', [[{'wait': 6}, {'say': 'It is on a card.'}], *NEXT])
    w.line('Push it'); assert until(lambda: w.events('turn'), 25)
    c, _ = hooked(w, FORCED); assert until(lambda: w.cards('pending'), 20); time.sleep(.5)
    c.sock.shutdown(socket.SHUT_RDWR); time.sleep(.2); w.press(w.cards()[0]['ReviewId'])
    assert until(lambda: ran == [FORCED], 10) and until(lambda: any('forced update' in str(e['prompt']) for e in w.events('turn')[1:]), 25), (ran, w.events('turn')[1:])


def test_a_command_of_its_own_he_approved_is_over_on_its_card_and_what_waited_beside_it_runs(world):
    "The CLI runs it and holds its result: the card said it waited for that result for good, and a call made beside it was refused as unconfirmed."
    from taskuary import card
    w = world('claude', [[{'wait': 8}, {'say': 'Pushed.'}], *NEXT])
    w.line('Push it'); assert until(lambda: w.events('turn'), 25)
    _, one = hooked(w, FORCED); assert until(lambda: w.cards('pending'), 20); time.sleep(.4)
    _, two = hooked(w, 'git status'); time.sleep(.6)
    rid = w.cards()[0]['ReviewId']; w.press(rid)
    assert until(lambda: one and two, 12) and not refused(one) and not refused(two), (one, two)
    assert not card.execution(w.s.get_review(rid)), card.view(w.s, w.s.get_review(rid))['words']
