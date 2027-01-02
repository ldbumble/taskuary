"""A CODING SESSION OVER ACP (acpcoding.py, step 2 of docs/acp-transport.md): a task's claude opens as one ACP connection in its checkout,
every update drawn in the coding chat, its edit a diff row, its permission the owner's buttons, its box a prompt (batched while a turn
runs), Stop a cancel, a resume the agent's own - and in the registry every reader of a coding session already knows. An adapter that will
not start is today's terminal. The agent is tests/fake_acp_server.py; nothing real is installed, and the people are invented."""
import json, subprocess, sys, threading, time
from pathlib import Path
from unittest import mock

import pytest

from taskuary import acpcoding, agents, blackboard, chatlog, codingchat, devphone, general, peers, session_artifacts, shellgate, terminal, turnend, waitroom
from taskuary.store import MemoryStore
from taskuary import cardqueue, llm, origin, taskstate
from tests.waiting import until as wait_until

pytestmark = pytest.mark.acp
FAKE = [sys.executable, str(Path(__file__).parent / 'fake_acp_server.py')]


def until(cond, secs=20): return wait_until(cond, secs)          # ...this file's budget: an adapter process starts behind most of its waits


@pytest.fixture
def world(tmp_path, monkeypatch):
    "A checkout with one file, a coding profile on claude whose adapter is the fake, and a task on it."
    (tmp_path / 'artifacts').mkdir()
    monkeypatch.setattr(session_artifacts, 'root', lambda: tmp_path / 'artifacts')
    repo = tmp_path / 'ledger'; repo.mkdir()
    (repo / 'totals.py').write_text('def total(a, tax):\n    return a + tax\n', encoding='utf-8')
    git = lambda *a: subprocess.run(['git', '-C', str(repo), *a], check=True, capture_output=True)
    git('init', '-q'); git('config', 'user.name', 'Alex Doyle'); git('config', 'user.email', 'alex@northwind.example')
    git('add', '.'); git('commit', '-qm', 'start')
    s = MemoryStore()
    s.set_setting(agents.DEV_MODE, '1', 'owner')
    s.upsert_agent('coding', 'coding', 'cli', json.dumps({'cmd': 'claude', 'acp_cmd': FAKE, 'cwd': str(repo)}))
    tid = s.create_task({'Title': 'Comment the ledger totals', 'Kind': 'coding', 'Status': 'in_progress'}, 'owner')
    monkeypatch.setattr(agents, '_resolve_cmd', lambda name: [FAKE[0]])
    monkeypatch.setattr(terminal, 'pretrust', lambda *a, **k: False)
    with mock.patch.dict(terminal.SESSIONS, {}, clear=True):
        yield s, tid, repo
        for t in list(terminal.SESSIONS.values()):
            try: t.close()
            except Exception: pass


def open_(s, tid, repo, seed='add a one-line comment to the top of totals.py', **kw):
    return terminal.open_session(s, 'coding', tid, None, str(repo), 32, 110, 'owner', seed_fn=(lambda here: seed) if seed else None, **kw)


def later(line): return f"heard: First asked: Comment the ledger totals\n\n{line}"      # a later turn: the goal, and his line - no instruction of Taskuary's between them
def idle(t, turns=1): return until(lambda: not t.busy and t.turns >= turns)


def test_a_turn_his_line_began_runs_from_his_press_and_its_clock_never_moves(world, monkeypatch):
    """The 0.3.11.50 release run (macOS): a coding turn's start read 097.551, then 097.771 - the turn's own start, then the CLI's prompt
    hook's time - after a press at 097.522: on screen "working Ns" restarting. It is his press, set once as the turn begins."""
    s, tid, repo = world
    monkeypatch.setenv('FAKE_ACP_THINK', '0.6')
    t = open_(s, tid, repo, seed=''); assert until(lambda: t.client and not t.busy)
    seen, done = [], threading.Event()
    def watch():
        while not done.is_set():
            if general.at_work(s, tid) and (v := general.turn_started(s, tid)): seen.append(v)
            time.sleep(0.005)                # the sleep is the point: the watcher's sampling pace
    w = threading.Thread(target=watch, daemon=True); w.start()
    pressed = time.time(); general.take_line(s, tid, 'Comment the totals function.', line_id='l-one')
    assert idle(t, 1); done.set(); w.join(2)
    assert seen and len(set(seen)) == 1 and abs(seen[0] - pressed) < 1.0, (sorted(set(seen))[:4], pressed)      # one value, from the press
    # ...and nothing after sets it again: the CLI's own prompt hook (hooks._events) moved it on a slow runner, where the press had gone
    was = t.turn_at; time.sleep(0.05)       # the sleep is the point: a later clock, so a hook that set the turn's start again would move it
    from taskuary import hooks; hooks._events(t, {'hook_event_name': 'UserPromptSubmit', 'prompt': 'x'})
    assert t.turn_at == was


def test_a_coding_task_on_claude_runs_over_acp_and_its_turn_is_the_chat(world, monkeypatch):
    s, tid, repo = world
    monkeypatch.setenv('FAKE_ACP_CODE', str(repo / 'totals.py'))
    t = open_(s, tid, repo, model='sonnet@low')
    assert isinstance(t, acpcoding.ACPCoding) and terminal.SESSIONS[t.sid] is t
    assert idle(t)
    assert (repo / 'totals.py').read_text(encoding='utf-8').startswith('# keeps the ledger totals')
    said = [x for k, x in t.history if k == 'said'][-1]
    assert 'model=sonnet effort=low' in said and 'mode=default' in said           # the router's gears, the mode that makes it ask
    ups = codingchat.acp_updates(tid, t.sid)
    first = ups[0]
    assert first['sessionUpdate'] == 'user_message_chunk' and first['_meta'] == {'taskuary': 'brief'} and 'one-line comment' in first['content']['text']
    assert all(u.get('_at') for u in ups)                                            # stamped: the chat places each turn under its mail
    assert any(b.get('type') == 'diff' for u in ups if u['sessionUpdate'] == 'tool_call_update' for b in u.get('content') or [])
    live = chatlog.serve(s, tid)['live']
    assert codingchat.sessions(s, tid)[-1]['source'] == 'acp' and live['transport'] == 'acp' and live['terminal']
    assert t.ext_id == 'sess_fake_1' and s.resumable_session(tid)['ExtId'] == 'sess_fake_1'
    # its Terminal: the command and its streamed output, never a blank pane
    assert '$' in t.scrollback() and 'git status --short' in t.scrollback() and 'M totals.py' in t.scrollback()


def test_what_each_turn_used_is_on_the_task_s_ai_use(world, monkeypatch):
    "The adapter's count of each turn, added onto the session's route row - a session over ACP files no CLI log on exit, as a pane does."
    s, tid, repo = world
    monkeypatch.setenv('FAKE_ACP_CODE', str(repo / 'totals.py')); monkeypatch.setenv('FAKE_ACP_USAGE', '1')
    t = open_(s, tid, repo)
    assert idle(t)
    row = s.brain_route_of_session(t.sid)
    assert (row['Job'], row['TaskId'], row['Ran'], row['TokensIn'], row['Cached'], row['TokensOut'], row['Calls']) ==            ('coding', tid, 'claude-opus-5-5', 3412, 3000, 250, 1)


def test_its_registry_entry_is_what_the_board_peers_and_the_phone_read(world, monkeypatch):
    s, tid, repo = world
    monkeypatch.setenv('FAKE_ACP_CODE', str(repo / 'totals.py'))
    t = open_(s, tid, repo); assert idle(t)
    row = next(r for r in terminal.listing() if r['sid'] == t.sid)
    assert row['taskId'] == tid and row['cli'] == 'claude' and row['transport'] == 'acp' and row['phase'] == 'parked' and row['alive']
    assert 'totals.py' in row['files'] and row['work']['files'] and row['work']['todos']        # the Board card: its files and its list
    assert terminal.for_task(tid)['sid'] == t.sid and terminal.session_for(tid) is t
    assert waitroom.state(s, tid)[0] == 'parked'
    other = s.create_task({'Title': 'Rename the tax flag', 'Kind': 'coding', 'Status': 'in_progress'}, 'owner')
    p = blackboard.peers(s, str(repo), exclude_tid=other)
    assert p and p[0]['tid'] == tid and 'totals.py' in p[0]['files']
    assert t in peers._cli_sessions()
    assert devphone.rows(s)[0]['tid'] == tid and devphone.rows(s)[0]['state'] == 'idle at its prompt'
    assert 'Agent: Added the comment.' in terminal.transcript_for(s, tid)[0]
    # ...and while it touches a file, file:line is what a peer reads about it
    t.touched[str(repo / 'totals.py')]['at'] = time.time()
    assert t.touching() == ['totals.py:1']


def test_the_box_while_it_works_waits_and_goes_in_as_one_prompt_and_stop_cancels(world, monkeypatch):
    s, tid, repo = world
    monkeypatch.setenv('FAKE_ACP_HANG', '1')
    t = open_(s, tid, repo, seed='look at the totals')
    assert until(lambda: t.client and t.busy and any(u.get('sessionUpdate') == 'agent_message_chunk' for u in codingchat.acp_updates(tid, t.sid)))
    terminal.type_into(t, 'also the tax line')                  # the chat's box, the waiting room, a relay: a prompt, never keys
    t.prompt('and keep it short')
    assert waitroom.state(s, tid)[0] == 'working'
    assert t.cancel() and until(lambda: t.stop_reason == 'cancelled' or sum(k == 'said' for k, _ in t.history) >= 1)
    assert idle(t, 2)
    said = [x for k, x in t.history if k == 'said'][-1]
    assert ' '.join(later('also the tax line and keep it short').split()) in ' '.join(said.split()) and 'turn=2' in said


def test_a_line_typed_while_it_works_is_kept_shown_and_taken_by_the_next_turn(world, monkeypatch):
    """The owner, 2026-11-08: "i asked another question and the text was never sent into the prompt". A line typed mid-turn - in the chat's box
    or the session's Terminal - is the waiting room's: on the task, drawn as theirs on every screen (the chat's `pending`), and the next turn's.
    And the chat's clock counts from this turn's start, never the session's or the owner's line days back (codingchat.live_of `turnStarted`)."""
    s, tid, repo = world
    monkeypatch.setenv('FAKE_ACP_HANG', '1')
    t = open_(s, tid, repo, seed='look at the totals')
    assert until(lambda: t.in_turn) and not t.steerable()
    t.started, t.turn_at = '2026-11-06 14:43:44', time.time() - 5                           # a session opened two days ago, its turn 5 s old
    live = codingchat.live_of(t)
    assert live['working'] and abs(live['turnStarted'] - (time.time() - 5)) < 2
    t.write('was this code completed?\r')                                                   # ...typed in its Terminal
    waiting = lambda: [p['text'] for p in chatlog.serve(s, tid)['pending'] if p['kind'] == 'line']
    assert until(lambda: waiting() == ['was this code completed?'])
    assert [w['text'] for w in general.waiting_lines(s, tid)] == ['was this code completed?']        # kept as the owner's (general.take_line)
    assert t.cancel() and idle(t, 2)
    assert until(lambda: 'was this code completed?' in ' '.join([x for k, x in t.history if k == 'said'][-1].split()))
    assert waiting() == []
    ups = [u for u in codingchat.acp_updates(tid, t.sid) if u['sessionUpdate'] == 'user_message_chunk']
    assert any(u['content']['text'] == 'was this code completed?' and u['_meta']['taskuary'] == 'owner' for u in ups)      # drawn as theirs



def test_taskuarys_note_waits_for_the_turn_s_end_where_the_adapter_cannot_steer(world, monkeypatch):
    "Taskuary's own note (a press told back) waits for the turn's end where the adapter takes no words mid-turn - and cancels nothing."
    s, tid, repo = world
    monkeypatch.setenv('FAKE_ACP_HANG', '1')
    t = open_(s, tid, repo, seed='look at the totals')
    assert until(lambda: t.in_turn) and not t.steerable()
    assert waitroom.add(s, tid, 'The owner approved the merge.', 'router')['state'] == 'working'
    time.sleep(0.5)       # the sleep is the point: a beat in which a cancel would have ended the turn
    assert t.in_turn and t.turns == 0

def test_a_turn_that_fails_says_so_in_the_chat_and_typing_carries_on(world, monkeypatch):
    """A FAILURE IS KEPT WHERE IT HAPPENED (rules part 4): a turn the adapter ended with an error - an overloaded model - was said only on the
    session's Terminal; the chat, drawn from the kept updates, showed "Looking." and stopped, with nothing to say the turn had failed."""
    s, tid, repo = world
    monkeypatch.setenv('FAKE_ACP_FAIL', 'turn')
    t = open_(s, tid, repo, seed='look at the totals'); assert idle(t)
    [e] = [u for u in codingchat.acp_updates(tid, t.sid) if u['sessionUpdate'] == 'error']
    assert '529 Overloaded' in e['content']['text'] and general.CARRY_ON in e['content']['text'] and e['_meta'] == {'taskuary': 'error'}
    # ...and the header and the rail say it stopped, its session still up: it read "agent finished" over the failed turn (2026-12-27)
    from taskuary import taskstate, workerstate
    assert taskstate.task_state(s, tid=tid).key == 'stopped' and workerstate.ended(s, tid) != 'turn_end'
    t.prompt('try again'); assert idle(t, 2)
    assert later('try again') in [x for k, x in t.history if k == 'said'][-1]


def test_quota_failure_leaves_one_notice_and_no_stale_request(world, monkeypatch):
    from taskuary import conversation, workerstate
    s, tid, repo = world
    monkeypatch.setenv('FAKE_ACP_FAIL', 'quota')
    t = open_(s, tid, repo, seed='look at the totals')
    assert until(lambda: not t.alive and s.last_transcript(tid))
    notice = "You've hit your 5-hour limit · resets 12:10pm (America/New_York)"
    workerstate.record(s, tid, t.sid, 'stalled', request_id='old-hook', text='unknown', source='hook')
    got = conversation.items(s, tid)
    assert not got['working'] and got['asking'] is None
    [turn] = [x for x in got['items'] if x['kind'] == 'turn' and x['state'] == 'failed']
    assert turn['quota'] and turn['fail'] == notice and turn['steps'] == []
    assert agents.availability_failure(notice)
    # ...and no copy of its screen is filed as a note for the next start to read back (design gate, item 8): its session resumes with its
    # own history, and the turn's updates are on the task already
    from taskuary.wrapup import PAUSE_MARKER
    assert not any(str(c.get('Body') or '').startswith(PAUSE_MARKER) for c in s.list_comments(tid))


def test_an_agent_that_dies_mid_turn_is_said_as_a_chat_cli_that_did(world, monkeypatch, tmp_path):
    """ONE SENTENCE FOR ONE FACT (the side-by-side walk, 2026-11-11): a coding agent that died holding a turn read "The turn failed: the agent stopped
    during session/prompt: - type to carry on."; a general chat's CLI that died the same way says clipool.MID_TURN."""
    from taskuary.clipool import MID_TURN
    s, tid, repo = world
    (script := tmp_path / 'script.json').write_text(json.dumps([{'when': 'break now', 'exit': 3}]))
    monkeypatch.setenv('FAKE_ACP_SCRIPT', str(script))
    t = open_(s, tid, repo, seed='break now')
    assert until(lambda: any(u['sessionUpdate'] == 'error' for u in codingchat.acp_updates(tid, t.sid)))
    [e] = [u for u in codingchat.acp_updates(tid, t.sid) if u['sessionUpdate'] == 'error']
    # ...and nothing of the process after it: "(the agent exited)" is the log's (the overnight walk, 2026-11-11)
    assert e['content']['text'] == f'{MID_TURN}.', e['content']['text']


# THE SAME DEATH ONE LAYER DOWN (walk 16): a Codex adapter outlives its app-server and answers the prompt with an error carrying the server's
# stderr - and the first line of it, a deprecation warning the run had gone on past, stood on his screen as the cause
DEAD_SERVER = ('The Codex app-server exited with code 4294967295. The agent starts it again on the next request. 2026-11-24T10:37:48Z ERROR '
               'codex_app_server: `[features].multi_agent` is deprecated. It still controls the V1 fallback.')


def test_an_adapter_that_answers_its_turn_with_its_servers_death_is_said_as_the_death(world, monkeypatch, tmp_path):
    from taskuary.clipool import MID_TURN
    s, tid, repo = world
    (script := tmp_path / 'script.json').write_text(json.dumps([{'when': 'break now', 'error': DEAD_SERVER}]))
    monkeypatch.setenv('FAKE_ACP_SCRIPT', str(script))
    t = open_(s, tid, repo, seed='break now')
    assert until(lambda: any(u['sessionUpdate'] == 'error' for u in codingchat.acp_updates(tid, t.sid)))
    [e] = [u for u in codingchat.acp_updates(tid, t.sid) if u['sessionUpdate'] == 'error']
    assert e['content']['text'] == f'{MID_TURN}.', e['content']['text']


def test_a_turn_error_reads_as_the_death_only_where_it_names_no_provider_status():
    from taskuary import acp, agents
    from taskuary.clipool import MID_TURN
    def err(msg, method='session/prompt'): e = acp.ACPAgentError(f'{method}: {msg}'); e.method = method; return e
    assert str(agents.prompt_failure('codex', err(DEAD_SERVER), sid='s1')) == MID_TURN
    assert agents.prompt_failure('claude', err('Internal error: API Error: 529 Overloaded')) is None, "a provider's status is the provider's"
    assert agents.prompt_failure('codex', err(DEAD_SERVER, 'session/new')) is None, 'no turn was on'


def test_a_line_typed_after_the_agent_died_reopens_its_conversation_without_saying_he_pressed_resume(world, monkeypatch, tmp_path):
    """TELL THE TRUTH (rules part 3; the coding hammer, 2026-11-18): a coding agent died mid-turn and the owner typed "carry on please" - the
    line reopened its own conversation (waitroom.reopen_coding) and the agent was told "The owner chose Resume for this task ... restate that
    one question and wait". Nobody pressed Resume: his typed line is the turn, as a chat's carried-on turn says in words of its own."""
    from taskuary import continuity
    s, tid, repo = world
    (script := tmp_path / 'script.json').write_text(json.dumps([{'when': 'break now', 'exit': 3}]))
    monkeypatch.setenv('FAKE_ACP_SCRIPT', str(script))
    t = open_(s, tid, repo, seed='break now')
    assert until(lambda: not t.alive)
    general.take_line(s, tid, 'carry on please')
    again = lambda: next((x for x in list(terminal.SESSIONS.values()) if x is not t and x.task_id == tid and x.alive), None)
    assert until(lambda: again() is not None and again().turns >= 1 and not again().busy)
    assert again().resumed_from == 'sess_fake_1', 'its own conversation reopened'
    heard = [x for k, x in again().history if k == 'said'][-1]
    assert 'carry on please' in heard, heard
    assert continuity.RESUME_PROMPT.split('.')[0] not in heard, heard


def test_a_turn_its_own_close_ended_is_stopped_never_said_as_a_failure(world, monkeypatch):
    """THE OWNER'S LIVE APP (2026-11-11: "also says error like agent stopped mid turn????"): Mark done or Send and close while the coding agent
    works closes its session under the turn - its process is killed, the turn's request comes back empty, and the chat read "the agent
    stopped in the middle of its turn - nothing was sent again ... type to carry on" on a task he had just closed. And the process IS gone:
    where the tree-kill could not run, the adapter went on working and filed its answer on the closed task."""
    s, tid, repo = world
    monkeypatch.setenv('FAKE_ACP_HANG', '1')
    t = open_(s, tid, repo, seed='look at the totals')
    assert until(lambda: t.in_turn)
    with mock.patch('taskuary.spawn.run', side_effect=OSError('no taskkill here')): terminal.close(t.sid)
    assert until(lambda: t.client.p.poll() is not None), 'its process outlived the close'
    assert until(lambda: not t.in_turn)
    assert not [u for u in codingchat.acp_updates(tid, t.sid) if u['sessionUpdate'] == 'error'], 'a turn Taskuary stopped is not a failed one'


def test_a_note_from_the_waiting_room_is_drawn_as_the_owners_words(world):
    s, tid, repo = world
    t = open_(s, tid, repo, seed='look at the totals'); assert idle(t)
    out = waitroom.add(s, tid, 'use the rounding helper', 'owner')
    assert out['delivered'] == 1 and idle(t, 2)
    ups = [u for u in codingchat.acp_updates(tid, t.sid) if u['sessionUpdate'] == 'user_message_chunk']
    assert ups[-2]['content']['text'] == 'use the rounding helper' and ups[-2]['_meta']['taskuary'] == 'owner'       # theirs
    assert ups[-1]['_meta'] == {'taskuary': 'brief'} and 'left 1 note' in ups[-1]['content']['text']   # Taskuary's framing, its brief


def test_a_resume_is_the_agents_own_conversation(world, monkeypatch):
    s, tid, repo = world
    monkeypatch.setenv('FAKE_ACP_RESUME', '1')
    t = open_(s, tid, repo, seed='carry on', resume='sess_fake_1')
    assert idle(t)
    assert 'resumed=sess_fake_1' in [x for k, x in t.history if k == 'said'][-1] and t.ext_id == 'sess_fake_1'
    # ...and a quiet one opens with nothing typed: back at its prompt
    t.close(); terminal.SESSIONS.clear()
    q = terminal.open_session(s, 'coding', tid, None, str(repo), 32, 110, 'owner', resume='sess_fake_1')
    assert until(lambda: q.client and not q.busy) and not [u for u in codingchat.acp_updates(tid, q.sid) if u['sessionUpdate'] == 'user_message_chunk']


def test_words_typed_while_it_works_go_into_the_turn_where_the_adapter_steers(world, monkeypatch):
    """MID-TURN STEERING (both coding adapters advertise _meta.steering at initialize): the box's words join the running turn through
    _session/steering - drawn as the owner's, no second turn - rather than waiting for its end. Without the advertisement they wait (above)."""
    s, tid, repo = world
    monkeypatch.setenv('FAKE_ACP_HANG', '1'); monkeypatch.setenv('FAKE_ACP_STEER', '1')
    t = open_(s, tid, repo, seed='look at the totals')
    assert until(lambda: t.in_turn) and t.steerable()
    out = waitroom.add(s, tid, 'also the tax line', 'owner')
    assert (out['delivered'], out['state']) == (1, 'steered')
    assert idle(t) and until(lambda: s.waiting_notes(tid) == [])                    # ...handed over as the turn took it
    said = [x for k, x in t.history if k == 'said'][-1]
    assert 'steered:' in said and 'also the tax line' in said and 'turn=1' in said and t.turns == 1
    ups = [u for u in codingchat.acp_updates(tid, t.sid) if u['sessionUpdate'] == 'user_message_chunk']
    assert any(u['content']['text'] == 'also the tax line' and (u.get('_meta') or {}).get('taskuary') == 'owner' for u in ups)              # theirs, in the chat
    assert any('while the agent worked' in c['Body'] for c in s.list_comments(tid))
    # ...and at rest nothing steers: the next words are a turn of their own
    assert not t.steerable()
    t.prompt('and keep it short'); assert idle(t, 2)
    assert later('and keep it short') in [x for k, x in t.history if k == 'said'][-1]


@pytest.mark.parametrize('road', ['steering', 'joins'])
def test_his_line_typed_mid_turn_reaches_the_agent_at_its_next_step_and_cancels_nothing(world, monkeypatch, road):
    """The owner, 2026-12-09: "How does any chat work with taking in pending input, it picks it up when it has a minute no?" - his line typed while
    the agent works waits, and is read at its next step, between two tool calls: never a cancel, never held to the turn's end. A turn of three
    calls, his line after the first: it is in what the agent holds before the second, the first's work stands, it goes in once and is drawn
    once. On each ACP road: one that steers (claude-agent-acp, codex-acp) and one whose prompt joins the turn at work (OpenCode: clis `joins`) -
    the second held his line in the waiting room until the whole turn ended."""
    from taskuary import clis
    s, tid, repo = world
    monkeypatch.setenv('FAKE_ACP_STEPS', '3')
    if road == 'steering': monkeypatch.setenv('FAKE_ACP_STEER', '1')
    else: monkeypatch.setenv('FAKE_ACP_JOIN', '1'); monkeypatch.setitem(clis.ADAPTERS, 'claude', {**clis.ADAPTERS['claude'], 'joins': clis.row('opencode').get('joins')})
    t = open_(s, tid, repo, seed='total the March ledger')
    calls = lambda: {u['toolCallId']: u for u in codingchat.acp_updates(tid, t.sid) if u['sessionUpdate'] == 'tool_call'}
    done = lambda i: any(u['sessionUpdate'] == 'tool_call_update' and u.get('toolCallId') == f'step_{i}' and u.get('status') == 'completed'
                         for u in codingchat.acp_updates(tid, t.sid))
    assert until(lambda: done(1)) and t.in_turn
    general.take_line(s, tid, 'leave the refunds out', line_id='l-mid')
    assert until(lambda: 'step_2' in calls()) and idle(t)
    assert 'leave the refunds out' in calls()['step_2']['rawInput']['heard'][-1], calls()['step_2']
    assert 'step_3' in calls() and all(done(i) for i in (1, 2, 3)), 'every call ran to its end: nothing cancelled'
    said = [x for k, x in t.history if k == 'said'][-1]
    assert '[cancelled]' not in said and said.count('leave the refunds out') == 1 and t.turns == 1, said
    mine = [u for u in codingchat.acp_updates(tid, t.sid) if u['sessionUpdate'] == 'user_message_chunk' and (u.get('_meta') or {}).get('taskuary') == 'owner']
    assert [u['content']['text'] for u in mine].count('leave the refunds out') == 1
    assert general.waiting_lines(s, tid) == [] and s.waiting_notes(tid) == []


def test_taskuarys_note_steered_into_a_running_turn_opens_no_turn_of_its_own(world, monkeypatch):
    """His live task, 2026-12-02: his own reply came in while the agent worked, Taskuary's note of it was steered into the running turn - and
    its hand-over was written as a turn beginning: the running turn was set done and a new one stood "starting" that nothing ran. What a steer
    hands over goes into the turn at work; it begins none."""
    s, tid, repo = world
    monkeypatch.setenv('FAKE_ACP_HANG', '1'); monkeypatch.setenv('FAKE_ACP_STEER', '1')
    t = open_(s, tid, repo, seed='look at the totals')
    assert until(lambda: t.in_turn) and t.steerable()
    fresh = lambda: [r['Key'] for r in s._rows("SELECT Key FROM chatlog WHERE TaskId=? AND Kind='turn' AND Parent IS NULL", (tid,)) if '+' not in r['Key']]
    was = fresh()
    out = waitroom.add(s, tid, 'The owner answered Erin himself: "the totals are fine as they are".', 'router')
    assert out['state'] == 'steered', out
    assert fresh() == was, 'no turn of its own'
    assert idle(t)


def test_a_steer_the_adapter_echoes_back_is_one_line_not_two(world, monkeypatch):
    """The owner typed one line mid-turn and the chat drew it twice in one bubble: claude-agent-acp echoed the steer back as a
    user_message_chunk, beside the line Taskuary draws itself - and the chat joins a run of the owner's chunks into one."""
    s, tid, repo = world
    for k in ('FAKE_ACP_HANG', 'FAKE_ACP_STEER', 'FAKE_ACP_STEER_ECHO'): monkeypatch.setenv(k, '1')
    t = open_(s, tid, repo, seed='look at the totals')
    assert until(lambda: t.in_turn) and t.steerable()
    assert waitroom.add(s, tid, 'merge and deploy', 'owner')['state'] == 'steered'
    assert idle(t)
    ups = [u['content']['text'] for u in codingchat.acp_updates(tid, t.sid) if u['sessionUpdate'] == 'user_message_chunk' and (u.get('_meta') or {}).get('taskuary') == 'owner']
    assert ups.count('merge and deploy') == 1 and not t._echoes


def test_a_steered_line_is_drawn_above_the_answer_even_when_the_turn_ends_first(world, monkeypatch):
    """The adapter answers the steer, replies and ends the turn in one breath: drawn only once the steer's own reply woke its thread, the
    owner's line landed under the agent's answer to it - and a turn read as over had no line at all (CI on Windows, 2026-11-10)."""
    from taskuary import acp
    s, tid, repo = world
    for k in ('FAKE_ACP_HANG', 'FAKE_ACP_STEER', 'FAKE_ACP_STEER_ECHO'): monkeypatch.setenv(k, '1')
    real = acp.ACPClient.steer
    def slow(self, text, **kw): got = real(self, text, **kw); time.sleep(0.5); return got        # the sleep is the point: the turn ends before the steer returns
    monkeypatch.setattr(acp.ACPClient, 'steer', slow)
    t = open_(s, tid, repo, seed='look at the totals')
    assert until(lambda: t.in_turn) and t.steerable()
    assert waitroom.add(s, tid, 'merge and deploy', 'owner')['state'] == 'steered'
    assert idle(t)
    ups = codingchat.acp_updates(tid, t.sid)
    mine = [i for i, u in enumerate(ups) if u['sessionUpdate'] == 'user_message_chunk' and (u.get('_meta') or {}).get('taskuary') == 'owner' and u['content']['text'] == 'merge and deploy']
    answer = [i for i, u in enumerate(ups) if u['sessionUpdate'] == 'agent_message_chunk' and u['content']['text'].startswith('steered:')]
    assert len(mine) == 1 and answer and mine[0] < answer[0], ups
    until(lambda: not t._drawn)                                                                    # the slowed steer returns: nothing left marked


@pytest.mark.parametrize('steer', [True, False], ids=['steered', 'queued'])
def test_a_note_two_deliveries_race_for_is_handed_over_once(world, monkeypatch, steer):
    """The owner typed one line while the agent worked and the chat drew it twice: their POST's deliver steered it in, and before that
    deliver marked it handed over (a slow store, 4 s on the live app) the turn ended and the clock's deliver (waitroom.later) read it as
    still waiting and handed it over again - one note, two prompts. Steered into the turn, or queued for a session at rest: once."""
    s, tid, repo = world
    for k in ('FAKE_ACP_HANG', 'FAKE_ACP_STEER') if steer else (): monkeypatch.setenv(k, '1')
    t = open_(s, tid, repo, seed='look at the totals')
    assert until(lambda: t.in_turn) if steer else idle(t)
    real, first, passed = s.deliver_waiting, threading.Event(), threading.Event()
    def slow(wids, how):
        if not first.is_set(): first.set(); passed.wait(1.5)        # ...held until the clock's look has passed it (a slow store)
        real(wids, how)
    monkeypatch.setattr(s, 'deliver_waiting', slow)
    th = threading.Thread(target=lambda: waitroom.add(s, tid, 'are both fixes pushed?', 'owner')); th.start()
    assert first.wait(10)
    waitroom.deliver(s, tid); passed.set()                                 # the clock's look, while the POST's is still marking
    th.join(10)
    assert until(lambda: not t.busy, 10)
    ups = [u['content']['text'] for u in codingchat.acp_updates(tid, t.sid) if u['sessionUpdate'] == 'user_message_chunk' and (u.get('_meta') or {}).get('taskuary') == 'owner']
    assert ups.count('are both fixes pushed?') == 1, ups


def test_a_coding_session_idle_past_its_period_closes_quietly_and_the_next_input_brings_it_back(world, monkeypatch):
    """QUIET WHEN IDLE, as the general agent (general.idle_out, its period clipool.IDLE_SECONDS): nothing said in the chat, the chat the
    same, and the next input reopens the same run (its sid) on the agent's own conversation - session/resume."""
    from taskuary import clipool
    s, tid, repo = world
    monkeypatch.setenv('FAKE_ACP_RESUME', '1')
    later = waitroom.later; monkeypatch.setattr(waitroom, 'later', lambda *a, **k: None)  # a turn's end ticks the clock; its sweep raced ours on slow CI
    t = open_(s, tid, repo, seed='look at the totals'); assert idle(t)
    assert general.idle_sweep() == [] and t.alive                                                    # not idle long enough
    # ...the note first, then the short period: added after it, a sweep on slow CI closed the session in the gap (2026-11-08)
    s.add_waiting(tid, 'a held note', 'owner')
    monkeypatch.setattr(clipool, 'IDLE_SECONDS', 0.1)
    assert until(lambda: t.idle_why() == 'notes wait for it', 5) and general.idle_sweep() == []
    s.deliver_waiting([w['WId'] for w in s.waiting_notes(tid)], 'typed')
    # ...NOR UNDER A CALL OF IT HELD AT HIS CARD (agenttools.held, the owner 2026-12-01): his press may come days later, and is that call's answer
    from taskuary import presswait
    rid, done = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': '{}'}), threading.Event()
    th = threading.Thread(target=lambda: presswait.hold([rid], done.is_set, at=(s, tid)), daemon=True); th.start()
    assert until(lambda: presswait.holding(rid), 5)
    try: assert t.idle_why() == 'a call of it waits for his press' and general.idle_sweep() == [] and t.alive
    finally: done.set(); presswait.moved(); th.join(5); s.decide_review(rid, 'rejected', None, 'owner')
    said_before, sid = [c['Body'] for c in s.list_comments(tid)], t.sid
    assert general.idle_sweep() == [tid]
    assert not t.alive and t.sid not in terminal.SESSIONS and acpcoding.idled(tid, s)
    assert [c['Body'] for c in s.list_comments(tid)] == said_before                                     # not a word on the task
    d = chatlog.serve(s, tid)
    assert not d['working'] and not (d['live'] or {}).get('working') and d['ran']                         # the same chat, at rest
    # ...and its finished work still reads finished (the loop audit, 2026-12-27: half an hour on, "agent finished" turned into "waiting to start")
    s.update_task(tid, {'Assignee': 'agent:coding'}, 't')
    assert taskstate.state(s, s.get_task(tid)) == 'agentdone'
    assert any(x['sid'] == sid and x['source'] == 'acp' for x in codingchat.sessions(s, tid))
    monkeypatch.setattr(clipool, 'IDLE_SECONDS', 30 * 60); monkeypatch.setattr(waitroom, 'later', later)
    waitroom.add(s, tid, 'now round the tax', 'owner')
    q = terminal.session_for(tid)
    assert q is not t and q.sid == sid and isinstance(q, acpcoding.ACPCoding) and not acpcoding.idled(tid, s)
    assert idle(q)
    said = [x for k, x in q.history if k == 'said'][-1]
    assert 'now round the tax' in said and 'resumed=sess_fake_1' in said
    assert any(k == 'brief' and 'look at the totals' in x for k, x in q.history)                         # its history carried on
    assert not any('Reopened' in c['Body'] for c in s.list_comments(tid)) and len(terminal.SESSIONS) == 1   # one wake, never a fresh start beside it


def test_the_plan_it_writes_is_in_the_coding_chat(world, monkeypatch):
    "The agent's plan (an ACP `plan` update) is kept beside the task as it arrives and handed to the chat, every entry and its status."
    s, tid, repo = world
    monkeypatch.setenv('FAKE_ACP_CODE', str(repo / 'totals.py'))
    t = open_(s, tid, repo); assert idle(t)
    ups = codingchat.sessions(s, tid)[-1]['updates']
    plans = [u for u in ups if u['sessionUpdate'] == 'plan']
    assert len(plans) == 2
    assert [(e['content'], e['status']) for e in plans[-1]['entries']] == [('Read the file', 'completed'), ('Add the comment', 'completed')]
    assert [(e['content'], e['status']) for e in plans[0]['entries']][-1] == ('Add the comment', 'in_progress')
    assert t.witness.snapshot([], str(repo), '')['todos']


class Pane:
    "A pty stand-in: a terminal, without starting a real one."
    def __init__(self, argv, cwd, label, task_id=None, agent=None, rows=32, cols=110, store=None, cli='', mode='full'):
        self.sid, self.argv, self.cwd, self.task_id, self.agent, self.cli, self.alive, self.started = 'pty-1', argv, cwd, task_id, agent, cli, True, ''
        self.seeded, self.accepted, self.ext_id = '', None, ''
    def seed(self, text): self.seeded = text
    def info(self, *a, **k): return {'sid': self.sid}


def test_an_adapter_that_will_not_start_runs_nothing_and_the_task_says_why(world, monkeypatch):
    "No terminal takes its place - there no step is asked for before it runs: the task says why and the way on, and is nobody's work."
    from taskuary import clisetup
    s, tid, repo = world
    monkeypatch.setenv('FAKE_ACP_FAIL', 'init')
    monkeypatch.setattr(clisetup, 'signed_in', lambda name: None)      # ...the CLI's own sign-in unknown: whatever this machine has installed
    monkeypatch.setattr(terminal, 'Term', mock.Mock(side_effect=AssertionError('no terminal may open')))
    t = open_(s, tid, repo)
    assert isinstance(t, acpcoding.ACPCoding)
    assert until(lambda: t.sid not in terminal.SESSIONS and not t.alive and any("couldn't start" in (c.get('Body') or '') for c in s.list_comments(tid)))
    assert not [x for x in terminal.SESSIONS.values() if x.task_id == tid]
    said = [c.get('Body') or '' for c in s.list_comments(tid)]
    assert any("couldn't start" in b and 'nothing ran' in b and 'Reinstall it' in b for b in said) and not any('terminal' in b for b in said)


@pytest.mark.parametrize('stop', ['max_tokens', 'refusal'])
def test_a_coding_turn_its_agent_ended_early_is_stopped_part_way_never_finished(world, monkeypatch, stop):
    "The loop audit, 2026-12-27: a turn cut at its token limit, or declined, read \"agent finished\" over half a sentence, as an ordinary end does."
    from taskuary import clipool, taskstate
    s, tid, repo = world
    monkeypatch.setenv('FAKE_ACP_STOP', stop)
    t = open_(s, tid, repo); assert idle(t)
    assert until(lambda: (r := s._rows("SELECT State FROM chatlog WHERE TaskId=? AND Kind='turn' AND Parent IS NULL ORDER BY Id DESC LIMIT 1", (tid,))) and r[0]['State'] == 'failed')
    assert clipool.ended_early(stop) in json.dumps(chatlog.serve(s, tid)) and taskstate.status_of(s, tid)['word'] not in ('agent finished', 'agent replied')


def test_a_start_that_failed_keeps_what_woke_it_and_runs_once_its_ai_answers(world, monkeypatch):
    """The loop audit, 2026-12-27: checks came in on a coding task at rest, its adapter died as it came up, and the words were marked handed over -
    no session, no note, no row, under a line that promised the start once it answers. The start is a stored row carrying them."""
    from taskuary import clisetup, harness
    s, tid, repo = world
    monkeypatch.setattr(clisetup, 'signed_in', lambda name: True)
    monkeypatch.setattr(blackboard, 'drain_later', lambda *a, **k: None)
    s.add_transcript(tid, 'old', 'it worked here', 'coding', str(repo), None, 'claude')
    monkeypatch.setenv('FAKE_ACP_FAIL', 'init')
    assert general.event_in(s, tid, 'CI: the importer check failed') == 'told'
    assert until(lambda: general.waits_on(s.get_dispatch(tid)) == 'claude' and not [x for x in terminal.SESSIONS.values() if x.task_id == tid])
    assert [n['Note'] for n in s.waiting_notes(tid)] and 'importer check failed' in s.waiting_notes(tid)[0]['Note']
    lines = lambda: [c for c in s.list_comments(tid) if general.FAILED_MARK in (c.get('Body') or '')]
    assert until(lambda: len(lines()) == 1)          # the row is stored first, its line a moment after
    assert waitroom.deliver(s, tid)['state'] == 'queued', 'the waiting room never starts it again on its own clock'
    s._exec("UPDATE dispatchq SET NextAt='2026-01-01 00:00:00'"); blackboard.drain(s)               # ...a try of the queue's that fails too
    assert until(lambda: s.get_dispatch(tid)['Attempts'] == 2 and not [x for x in terminal.SESSIONS.values() if x.task_id == tid])
    assert len(lines()) == 1 and s.waiting_notes(tid)
    monkeypatch.delenv('FAKE_ACP_FAIL')
    harness.ready_again(s, 'claude'); blackboard.drain(s)
    assert until(lambda: any('importer check failed' in t for x in terminal.SESSIONS.values() if x.task_id == tid for _k, t in x.history))
    assert until(lambda: not s.get_dispatch(tid) and not s.waiting_notes(tid))


@pytest.mark.parametrize('how', ['no adapter', 'a stranger'])
def test_a_cli_without_an_adapter_and_a_strangers_task_keep_the_terminal(world, monkeypatch, how):
    s, tid, repo = world
    monkeypatch.setattr(terminal, 'Term', Pane)
    if how == 'no adapter': s.upsert_agent('coding', 'coding', 'cli', json.dumps({'cmd': 'gemini', 'cwd': str(repo)}))
    if how == 'a stranger': monkeypatch.setattr('taskuary.origin.launch_mode', lambda *a, **k: 'auto')
    assert isinstance(open_(s, tid, repo), Pane)


def test_an_old_homes_saved_switch_off_is_not_read(world):
    s, tid, repo = world
    s.set_setting('acp_cli', '0', 'owner')
    assert isinstance(open_(s, tid, repo), acpcoding.ACPCoding)


# ── a stranger's task: over ACP in its CLI's reviewer mode alone (its floor there: tests/test_stranger_acp_floor.py) ────────────────────────────────────────────────────────────────────────
def stranger(s):
    t = s.create_task({'Title': 'Fix the import warning', 'Kind': 'coding', 'Source': 'email'}, 'router')
    # ...a stranger with NO SENDER TO TRUST - Taskuary's own words from what it read: an untrusted sender's task starts no agent at all (origin.hold)
    s.add_message({'TaskId': t, 'Channel': 'assistant', 'FromEmail': 'someone@vendor.example', 'Status': 'routed'})
    assert origin.of_task(s, t)[0] == 'stranger'
    return t


@pytest.fixture
def floor(world, monkeypatch, tmp_path):
    "A stranger's task beside the owner's, the adapters present, and a claude new enough to run one."
    s, tid, repo = world
    monkeypatch.setattr(origin, '_claude_version', lambda cmd='claude': (2, 1, 299))
    (tmp_path / 'temp').mkdir(); monkeypatch.setattr('tempfile.gettempdir', lambda: str(tmp_path / 'temp'))
    monkeypatch.setattr(terminal, 'Term', Pane)
    return s, stranger(s), repo


class Pane2(Pane):
    "The pty stand-in, keeping how it was started."
    def __init__(self, argv, cwd, label, task_id=None, agent=None, rows=32, cols=110, store=None, cli='', mode='full'):
        super().__init__(argv, cwd, label, task_id, agent, rows, cols, store, cli, mode); self.mode = mode


@pytest.mark.parametrize('resume', ['', 'sess_fake_1'])
def test_a_strangers_coding_session_on_claude_runs_over_acp_in_its_reviewers_mode(floor, monkeypatch, resume):
    """A stranger's task on claude runs 'auto' (origin.launch_mode) over ACP, new or resumed: the session in the adapter's reviewer mode,
    and the launch its pty had - --strict-mcp-config, its session settings file with the floor's hooks, its own folder - handed to the adapter."""
    s, t, repo = floor
    monkeypatch.setattr(terminal, 'Term', Pane2)
    p = terminal.open_session(s, 'coding', t, None, str(repo), 32, 110, 'owner', seed_fn=lambda here: 'look', resume=resume or None)
    assert isinstance(p, acpcoding.ACPCoding) and p.mode == 'auto'
    assert until(lambda: p.client and p.client.option('mode').get('currentValue') == 'auto')
    a = [str(x) for x in p.argv]
    assert a[a.index('--permission-mode') + 1] == 'auto' and '--strict-mcp-config' in a and '--dangerously-skip-permissions' not in a
    assert a[a.index('--settings') + 1] == origin.session_settings(s, t)
    assert a[a.index('--mcp-config') + 1].endswith(f'TQ-{t}.stranger.mcp.json')   # ...its command line's; over ACP that server is session/new's


def test_a_strangers_coding_session_on_a_cli_with_no_reviewer_reads_only_and_never_over_acp(floor):
    "codex has no reviewer (clis.AUTO): a stranger's task runs in its read-only sandbox (clis.READONLY) on the pty's floor - never ACP."
    s, t, repo = floor
    s.upsert_agent('coding', 'coding', 'cli', json.dumps({'cmd': 'codex', 'acp_cmd': FAKE, 'cwd': str(repo)}))
    with mock.patch.object(terminal, 'Term') as T:
        terminal.open_session(s, 'coding', t, None, str(repo), 32, 110, 'owner', seed_fn=lambda here: 'look')
    argv = [str(x) for x in T.call_args.args[0]]
    assert T.call_args.kwargs['mode'] == 'look' and argv[argv.index('--sandbox') + 1] == 'read-only' and '--dangerously-bypass-approvals-and-sandbox' not in argv


def _general(s, t, **kw):
    brain = llm.make_cli_llm(s, 'coding', task_id=t, **kw)
    with mock.patch.object(agents, 'run_cli', return_value=('ok', 'sid', '')) as run: brain('', 'hi')
    return run.call_args.args[0]


@pytest.mark.parametrize('how', [dict(cli_tools=True), dict(research=True), dict()])
def test_the_general_road_takes_a_strangers_task_with_hands_in_its_reviewers_mode_and_no_other(floor, how):
    """A general agent's run on a stranger's task with hands ('auto': the reviewer, its settings, a trimmed env, its own folder) goes over
    ACP in the adapter's reviewer mode; a look (no tools) and the classifier (every tool off) stay on argv."""
    s, t, repo = floor
    p = _general(s, t, **how)
    hands = how == dict(cli_tools=True)
    assert bool(p.get('acp_ok')) == hands and agents._acp_road(p) == hands
    if how: assert p.get('strict_env') is True
    if hands: l = agents.acp_launch(p); assert l['mode'] == 'auto' and l['must']
    mine = _general(s, s.create_task({'Title': 'mine', 'Kind': 'coding', 'Source': 'manual', 'OriginBase': 'owner'}, 'owner'), cli_tools=True)
    assert mine.get('acp_ok') is True and agents._acp_road(mine)          # the owner's own run with hands is the one that goes


def test_a_user_role_update_the_adapter_sent_itself_is_the_agents_not_the_owners(world):
    """ONLY WHAT THE OWNER TYPED IS HIS (codingchat.owned, 2026-11-10): an adapter sends user-role messages of its own - a slash command's
    output - and the chat drew them in his bubble. Every line he types is recorded (general.take_line), so one that is not his is the agent's;
    an old record of his, written before lines were marked, is still his."""
    s, tid, repo = world
    t = open_(s, tid, repo, seed='look at the totals'); assert idle(t)
    s.add_comment(tid, 'owner', general.USER_TYPE, 'is the tax line right?')          # a line he typed, kept as his
    codingchat.record_update(tid, t.sid, {'sessionUpdate': 'user_message_chunk', 'content': {'type': 'text', 'text': 'is the tax line right?'}})
    codingchat.record_update(tid, t.sid, {'sessionUpdate': 'user_message_chunk', 'content': {'type': 'text', 'text': 'Compacted the conversation.'}})
    ups = [u for ss in codingchat.owned(s, tid, codingchat.sessions(s, tid)) for u in ss.get('updates') or [] if u['sessionUpdate'] == 'user_message_chunk']
    who = {u['content']['text']: u['_meta']['taskuary'] for u in ups}
    assert who['is the tax line right?'] == 'owner' and who['Compacted the conversation.'] == 'agent'




def test_a_memory_line_learned_mid_conversation_leads_the_coding_sessions_next_turn_once(world, monkeypatch):
    """The memory round, 2026-11-14: a fact the owner told while a CODING session ran never reached it - a chat's kept conversation is told
    what changed at the head of its next turn (general.freeze), a coding session only what its opening brief had read. The same road: the
    lines new since the session began lead its next turn once, and one taken back is named as taken back."""
    from taskuary import acp, memory
    s, tid, repo = world
    told, real = [], acp.ACPClient.prompt
    monkeypatch.setattr(acp.ACPClient, 'prompt', lambda self, text, sent=None: (told.append(text), real(self, text, sent=sent))[1])
    memory.remember(s, 'Ledger questions go to Gail Moreno', 'who takes ledger questions')
    t = open_(s, tid, repo, seed='look at the totals'); assert idle(t)
    t.prompt('and the tax line?'); assert idle(t, 2)
    assert not any(general.UPDATED in x for x in told), 'nothing changed: nothing is said'
    memory.remember(s, 'Gail Moreno moved to payroll: ledger questions go to Ray Colton now', 'who takes ledger questions')
    t.prompt('who should review this?'); assert idle(t, 3)
    assert general.UPDATED in told[2] and 'ledger questions go to Ray Colton now' in told[2], told[2]
    assert general.UNLEARNED + chr(10) + '- Ledger questions go to Gail Moreno' in told[2]
    t.prompt('thanks'); assert idle(t, 4)
    assert general.UPDATED not in told[3], 'said once'
    # ...and never on a stranger's task: what the owner knows is not theirs to read back (general.prompt_parts keeps the same distance)
    # ...its turn's own read of the task's mode (acpcoding._begins), the session's other roads left as they are
    mode = origin.stranger
    monkeypatch.setattr(origin, 'stranger', lambda *a, **k: sys._getframe(1).f_code.co_name == '_begins' or mode(*a, **k))
    memory.remember(s, 'The ledger freezes on the third working day')
    t.prompt('one more'); assert idle(t, 5)
    assert general.UPDATED not in told[4] and 'third working day' not in told[4]


def test_the_taskuary_command_is_in_reach_of_every_session_however_the_app_was_started(tmp_path, monkeypatch):
    """The recorded walk, 2026-11-11: a coding agent told the owner "the taskuary command is not installed in this shell, so I could not read
    the board" - its rules send it to `taskuary --board`, and the app had been started by its interpreter with no such script on PATH."""
    import shutil
    from taskuary import config, gate
    monkeypatch.setattr(config, 'home', lambda: tmp_path); monkeypatch.setattr(terminal, '_OWN', {}); monkeypatch.setattr(gate, '_DIR', {})
    monkeypatch.setattr(shutil, 'which', lambda name, path=None, **k: None)
    path = terminal.session_env('coding', 7, str(tmp_path), sid='s1')['PATH'].split(terminal.os.pathsep)
    # ...behind the browser's and the desktop's hold, which is first on every session's PATH (gate)
    assert path[:2] == [str(tmp_path / 'bin' / 'gate'), str(tmp_path / 'bin')] and sys.executable in (tmp_path / 'bin' / 'taskuary.cmd').read_text(encoding='utf-8')
    assert '-m taskuary.cli "$@"' in (tmp_path / 'bin' / 'taskuary').read_text(encoding='utf-8')
    # ...and where PATH finds it already, a session's PATH is the app's own behind the hold
    monkeypatch.setattr(terminal, '_OWN', {}); monkeypatch.setattr(shutil, 'which', lambda name, path=None, **k: 'taskuary')
    assert str(tmp_path / 'bin') not in terminal.session_env('coding', 7, str(tmp_path), sid='s1')['PATH'].split(terminal.os.pathsep)


def test_a_peers_note_never_begins_a_turn_on_an_agent_he_stopped_and_rides_the_turn_his_next_line_begins(world, monkeypatch):
    """The recorded stop, 2026-11-11: he stopped the agent, and half a minute on a note from another task's agent began a turn under "You
    stopped the agent" that only said again what stood above it. His stop holds until he speaks; the note goes in with his words."""
    s, tid, repo = world
    monkeypatch.setenv('FAKE_ACP_HANG', '1')
    t = open_(s, tid, repo, seed='look at the totals'); assert until(lambda: t.in_turn)
    assert turnend.stop(s, tid) and idle(t)
    other = s.create_task({'Title': 'Add a subtotal', 'Kind': 'coding', 'Status': 'in_progress'}, 'owner')
    s.add_peer_note(other, tid, 'task', '', 'totals.py is free again')
    assert peers.deliver(s, tid) == {'delivered': 0, 'state': 'stopped'} and peers.tick(s) == 0 and t.turns == 1 and not t.busy
    general.take_line(s, tid, 'Carry on.', line_id='l-on')
    assert idle(t, 2) and not s.peer_notes(tid)
    told = next(x for k, x in reversed(t.history) if k == 'brief')
    assert 'totals.py is free again' in told and 'Carry on.' in told, told


def test_a_turn_he_stops_before_its_first_step_leaves_nothing_at_work_under_his_stop(world, monkeypatch, tmp_path):
    """The owner, 2026-11-17: "the agent keeps saying 'Thinking...' even after it is done". Recorded on a coding agent over ACP: he typed a
    line and pressed Stop before the agent had streamed a word. The turn was no item yet - his line was the last thing in the chat - so the
    stop was not read as ending it, and for the beat its session took to let go a NEW turn stood under "You stopped the agent", "working 3s
    - Waiting for the agent to start", then vanished. Every read from the press on: nothing at work under the stop."""
    from taskuary import conversation
    s, tid, repo = world
    rules = tmp_path / 'rules.json'; rules.write_text(json.dumps([{'when': 'take your time', 'wait': 60, 'first': 'Done.'}]), encoding='utf-8')
    monkeypatch.setenv('FAKE_ACP_SCRIPT', str(rules))
    t = open_(s, tid, repo, seed=''); assert until(lambda: t.client and not t.busy)
    general.take_line(s, tid, 'Take your time on the totals.', line_id='l-one'); assert until(lambda: t.in_turn)
    real = t.client.cancel                    # ...its adapter lets go a beat after the press, as a real one does
    monkeypatch.setattr(t.client, 'cancel', lambda *a, **k: threading.Timer(.6, real, a, k).start())
    done, bad = threading.Event(), []
    def read():
        while not done.is_set():
            got = conversation.items(s, tid); xs = got['items']; at = next((i for i, x in enumerate(xs) if x['kind'] == 'press'), None)
            if at is not None and (got['working'] or [x for x in xs[at:] if x.get('state') in ('working', 'starting')]): bad.append([(x['kind'], x.get('state')) for x in xs])
            time.sleep(.02)                  # the sleep is the point: the reader's sampling pace
    r = threading.Thread(target=read, daemon=True); r.start()
    assert turnend.stop(s, tid) and idle(t)
    time.sleep(.3); done.set(); r.join(2)    # the sleep is the point: a bounded look - the reader keeps reading a beat past the stop
    assert not bad, bad[:3]


@pytest.mark.parametrize('hold', ['1', 'said'], ids=['never answered', 'answered before the stop'])
def test_a_line_typed_into_a_turn_he_then_stops_starts_nothing_and_his_next_line_starts_the_next_turn(world, monkeypatch, tmp_path, hold):
    """Lines typed into a coding turn join it (steered); he presses Stop. Locked rule 3 (2026-12-09): Taskuary never starts a turn by itself -
    his stop stands, whether or not the agent had spoken to the lines, and nothing is prompted under it. The lines stand once, where he typed
    them, above his stop, in the agent's own conversation; his next line is the real event that starts the next turn."""
    from taskuary import conversation
    s, tid, repo = world
    rules = tmp_path / 'rules.json'; rules.write_text(json.dumps([{'when': 'Thanks', 'first': 'Both answered.'}]), encoding='utf-8')
    for k, v in {'FAKE_ACP_HANG': '1', 'FAKE_ACP_STEER': '1', 'FAKE_ACP_STEER_ECHO': '1', 'FAKE_ACP_STEER_HOLD': hold, 'FAKE_ACP_SCRIPT': str(rules)}.items(): monkeypatch.setenv(k, v)
    t = open_(s, tid, repo, seed=''); assert until(lambda: t.client and not t.busy)
    general.take_line(s, tid, 'Comment the totals function.', line_id='l-one'); assert until(lambda: t.in_turn and t.steerable())
    general.take_line(s, tid, 'And mention rounding.', line_id='l-two')
    mine = lambda: [u['content']['text'] for u in codingchat.acp_updates(tid, t.sid) if (u.get('_meta') or {}).get('taskuary') == 'owner']
    assert until(lambda: mine() == ['Comment the totals function.', 'And mention rounding.'] and not t._echoes), (mine(), t._echoes)
    if hold == 'said': assert until(lambda: any(u['content']['text'] == 'On it. ' for u in codingchat.acp_updates(tid, t.sid) if u['sessionUpdate'] == 'agent_message_chunk'))
    assert turnend.stop(s, tid) and idle(t)
    time.sleep(.5)                           # the sleep is the point: a bounded look for a turn started under his stop
    got = conversation.items(s, tid)
    assert t.turns == 1 and not t.busy and not got['working'] and [x['kind'] for x in got['items']][-1] == 'press', got['items']
    assert [x['id'] for x in got['items'] if x['kind'] == 'line'] == ['l-one', 'l-two']             # drawn once, where it stood: above his stop
    general.take_line(s, tid, 'Thanks.', line_id='l-three')
    assert until(lambda: any(u['content']['text'] == 'Both answered.' for u in codingchat.acp_updates(tid, t.sid) if u['sessionUpdate'] == 'agent_message_chunk'))
    assert idle(t, 2) and t.turns == 2


def test_a_coding_chat_reads_in_the_same_order_once_its_session_has_closed(world, monkeypatch):
    """Recorded on the real CLI, 2026-11-12 (Send and close on a coding task, then the task opened again): his two lines stood first, then
    the reply card by itself, then both turns - every step of the closed session stamped at the moment its transcript was filed, which is
    its END. A session's record reads at its steps' own times, live or closed."""
    from taskuary import conversation
    s, tid, repo = world
    t = open_(s, tid, repo, seed=''); assert until(lambda: t.client and not t.busy)
    general.take_line(s, tid, 'Comment the totals function.', line_id='l-one'); assert idle(t, 1)
    general.take_line(s, tid, 'And mention rounding.', line_id='l-two'); assert idle(t, 2)
    shape = lambda: [(x['kind'], x.get('id', '')) for x in conversation.items(s, tid)['items']]
    was = shape(); assert [k for k, _ in was] == ['line', 'turn', 'line', 'turn'], was
    end = max(x['ended'] for x in conversation.items(s, tid)['items'] if x['kind'] == 'turn')
    assert until(lambda: time.time() >= end + 1.1)                                         # (a stamp is a whole second: it closes in a later one)
    t.close(); assert until(lambda: not codingchat._live(tid) and s._rows('SELECT 1 FROM transcript WHERE TaskId=?', (tid,)))
    # ...in the same order, and nothing under it: a session that ended is over, never "left without finishing" (the owner, 2026-12-09)
    got = shape(); assert got == was, got


def test_a_held_step_he_asks_the_coding_agent_about_greys_in_place_and_is_held_anew_when_run_again(world, monkeypatch):
    """The owner's live coding task, 2026-11-11 ("the question has 2 approve buttons?"): his question set the held step aside and the agent
    raised it again beside the greyed one. It stays lit IN ITS TURN (2026-11-12: nothing moves), his line stands with the turn at work under
    it, and the same step run again by that session is the card that waits (tests/test_conversation_list.py has the chat's)."""
    from taskuary import conversation, proposals, shellgate
    s, tid, repo = world
    monkeypatch.setenv('FAKE_ACP_THINK', '0.6'); monkeypatch.setattr(shellgate, 'trusted', lambda *a, **k: '')
    t = open_(s, tid, repo, seed=''); assert until(lambda: t.client and not t.busy)
    general.take_line(s, tid, 'Fix the tax rows.', line_id='l-one')
    # ...a failure says what the session was doing (red twice on Windows runners, never here): its state, its record, what it was handed
    assert idle(t, 1), json.dumps({'busy': t.busy, 'turns': t.turns, 'in_turn': t.in_turn, 'q': len(t._q), 'stop': t.stop_reason, 'history': t.history[-8:],
                                   'updates': codingchat.acp_updates(tid, t.sid)[-8:]}, default=str)[:6000]
    hold = lambda: shellgate.check(s, tid, t.sid, 'git push origin main', 'Bash', str(repo))
    hold(); [rv] = s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action'", (tid,))
    assert [c['review'] for x in conversation.items(s, tid)['items'] for c in x.get('cards') or []] == [rv['ReviewId']]   # ...he asks about the step he sees
    general.take_line(s, tid, 'What does that step change?', line_id='l-two', wait=False)
    got = conversation.items(s, tid)
    assert [(x['kind'], x.get('state', '') in ('starting', 'working')) for x in got['items']][-2:] == [('line', False), ('turn', True)] and not got['pending'], got['items']
    assert idle(t, 2)
    # ...his line set the step aside, greyed where it stood (2026-11-12, one rule for every card); run again, it is held anew - the live one
    rows = [(r['ReviewId'], r['Status']) for r in s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' ORDER BY ReviewId", (tid,))]
    assert rows == [(rv['ReviewId'], 'superseded')] and proposals.passed(s.get_review(rv['ReviewId'])), rows
    turns = [x for x in conversation.items(s, tid)['items'] if x['kind'] == 'turn']
    assert [c['status'] for c in turns[0]['cards']] == ['passed'], turns


def _restart(s, tid, t):
    "Taskuary goes away under a session and comes back: nothing of the session's own endings runs, and start-up repairs what it left."
    # ...as the app's own close does (terminal.CLOSING): a turn its close cuts keeps its record on disk, whichever ends first - the turn's
    # own ending or the close; without it a slow runner's turn ended first and took its record with it, and nothing said it was cut
    terminal.CLOSING.set()
    try:
        t.alive, t.closing = False, True; t.client.close(); terminal.SESSIONS.clear(); general.answered(tid, every=True)
        # ...the chat log's worker gets to the task before start-up files the cut turn, as it did on macOS and Windows CI: the cut said twice
        # ...and hands nothing on: a process that is gone gives no waiting line to an agent, and here its thread lived to (macOS CI, twice)
        with mock.patch.object(waitroom, 'deliver', return_value={'delivered': 0}):
            until(lambda: not t.in_turn and not any(x.name == f'acp-coding-{tid}' and x.is_alive() for x in threading.enumerate()))
        chatlog.settled()
    finally: terminal.CLOSING.clear()
    terminal.recover_after_restart(s); general.keep_cut_turns(s)


def test_a_coding_turn_a_restart_cut_says_so_under_his_line_and_the_line_that_waited_goes_in_by_itself(world, monkeypatch):
    """The recorded restart, 2026-11-11 (a coding task over ACP): his lines stood in the chat as heard with nothing under them - no turn, no
    word that it was cut, nothing at work. As a chat's: the cut turn stays where it was cut and says so, the line that waited by the box
    stays there, and the session comes back for it without him typing again."""
    from taskuary import conversation, taskstate, turnend
    s, tid, repo = world
    monkeypatch.setenv('FAKE_ACP_HANG', '1')
    t = open_(s, tid, repo, seed=''); assert until(lambda: t.client and not t.busy)
    general.take_line(s, tid, 'Comment the totals function.', line_id='l-one')
    assert until(lambda: t.in_turn and any(u.get('sessionUpdate') == 'agent_message_chunk' for u in codingchat.acp_updates(tid, t.sid)))
    general.take_line(s, tid, 'And mention rounding.', line_id='l-two')                     # ...mid-turn, to an adapter that does not steer: by the box
    # ...and there before the restart: a hand-over still under way goes with the process, which here lives on and put its turn under the cut (macOS CI, 2026-12-31)
    assert until(lambda: not turnend.handing(s, tid))
    _restart(s, tid, t)
    got = conversation.items(s, tid); shape = [(x['kind'], x.get('id', '')[:5], x.get('text') or '') for x in got['items']]
    assert [k for k, *_ in shape] == ['line', 'turn', 'note'] and shape[2][2] == general.CUT_ON.strip('_'), shape
    assert not got['working'] and [x['id'] for x in got['pending']] == ['l-two'] and taskstate.state(s, s.get_task(tid)) != 'working'
    # ...the waiting room's next look brings the session back for the line that waited: heard under the cut, a turn at work under it
    cut_at = conversation.ep(next(x['at'] for x in got['items'] if x['kind'] == 'note'))
    assert until(lambda: time.time() >= cut_at + 1)                                         # (a stamp is a whole second, and no restart is inside one)
    waitroom.tick(s)
    assert until(lambda: (g := conversation.items(s, tid))['working'] and not g['pending'] and [x['kind'] for x in g['items']][-2:] == ['line', 'turn']), conversation.items(s, tid)
    assert [x['id'] for x in conversation.items(s, tid)['items'] if x['kind'] == 'line'] == ['l-one', 'l-two']
    # ...and with nothing waiting, the cut says how he carries on - once (a restart with no turn under way says nothing)
    # ...cut once its turn is on record as at work, not in the instant before it is written (it read as a run that left, 1 run in 2)
    # ...and on the run's own record, which start-up reads (terminal._turn_cut): the screen says it first, and a busy machine restarted between the two
    t2 = terminal.session_for(tid)
    assert until(lambda: t2.in_turn and conversation.items(s, tid)['working'] and (s.last_worker_event(tid) or {}).get('Kind') == 'working')
    _restart(s, tid, t2); _restart(s, tid, t2)
    notes = [x['text'] for x in conversation.items(s, tid)['items'] if x['kind'] == 'note']
    assert notes == [general.CUT_ON.strip('_'), general.CUT.strip('_')] and general.CARRY_ON in notes[-1], notes


def test_a_restart_while_a_start_still_reads_its_repository_says_the_turn_was_cut(world, monkeypatch):
    """Marked in progress only after the git read, a task whose agent was already at work was left open by a restart in between: nothing said its turn was cut, or how he
    carries on (macOS CI, 2027-01-01)."""
    from taskuary import conversation, landing
    s, tid, repo = world; go = threading.Event(); read = []; s.update_task(tid, {'Status': 'open'}, 'owner')
    monkeypatch.setenv('FAKE_ACP_HANG', '1')
    def slow(*a, **k): read.append(s.get_task(tid)['Status']); go.wait(20)
    monkeypatch.setattr(landing, 'mark_start', slow)
    why = []
    def start():
        try: terminal.start_on_task(s, tid, 'coding', None, 'Comment the totals function.', cwd=str(repo))
        except BaseException as e: why.append(repr(e))
    w = threading.Thread(target=start, daemon=True); w.start()
    try:
        assert until(lambda: read or why) and read == ['in_progress'], why
        t = terminal.session_for(tid); assert until(lambda: t.in_turn and (s.last_worker_event(tid) or {}).get('Kind') == 'working')
        _restart(s, tid, t); assert [x['text'] for x in conversation.items(s, tid)['items'] if x['kind'] == 'note'] == [general.CUT.strip('_')]
    finally: go.set(); w.join(20)


def test_a_conversation_the_cli_no_longer_has_starts_afresh_with_the_task_never_its_error(world, monkeypatch):
    """The owner's coding task, 2026-11-16: after a restart cut a turn short, his next line drew only "No conversation found with session ID:
    ..." - the CLI's own resume error - and the turn never ran. A conversation the agent no longer has opens fresh, told the task and where it
    stopped, his line answered in it, and the chat says it in one plain line."""
    from taskuary import agents
    s, tid, repo = world
    monkeypatch.setenv('FAKE_ACP_RESUME', '1'); monkeypatch.setenv('FAKE_ACP_GONE', '1')
    t = open_(s, tid, repo, seed='carry on with the totals', resume='sess_gone_1')
    assert idle(t) and t.alive, 'the turn ran on its ACP session, no terminal fallback'
    said = [x for k, x in t.history if k == 'said'][-1]
    assert 'heard:' in said and 'carry on with the totals' in said and 'resumed=' not in said
    notes = [c['Body'] for c in s.list_comments(tid)]
    assert agents.GONE_LINE in notes and not any('No conversation found' in n or 'did not start over ACP' in n for n in notes)


def test_a_conversation_gone_at_the_prompt_not_the_open_starts_afresh_and_takes_his_line(world, monkeypatch):
    """The owner's live app, 2026-12-14 (Codex): the saved session reopened, then his line was answered "thread not found" - the turn read "the
    agent stopped in the middle of its turn ... Try again". The conversation is gone either way: a fresh one, told the task, takes his line."""
    from taskuary import agents
    s, tid, repo = world
    monkeypatch.setenv('FAKE_ACP_RESUME', '1'); monkeypatch.setenv('FAKE_ACP_GONE', 'prompt')
    t = open_(s, tid, repo, seed='research the login letter', resume='sess_gone_2')
    assert idle(t) and t.alive, 'the session ended with the conversation it lost'
    said = [x for k, x in t.history if k == 'said'][-1]
    assert 'heard:' in said and 'research the login letter' in said and 'resumed=' not in said, said
    notes = [c['Body'] for c in s.list_comments(tid)]
    assert agents.GONE_LINE in notes and not any('thread not found' in n or 'stopped in the middle' in n for n in notes), notes


def test_a_coding_sessions_ai_calls_are_its_tasks_by_the_conversation_its_cli_names(world, monkeypatch):
    """Gateway health, 2026-12-25: a card's CLI names ITS conversation on each request; the coding road registered Taskuary's own session id
    instead, so no coding call was ever matched to its task. A fresh conversation in the gone one's place is matched too."""
    from taskuary import relay
    s, tid, repo = world
    monkeypatch.setattr(relay, '_TASKS', {})
    t = open_(s, tid, repo); assert idle(t)
    first = t.client.session_id
    assert first != t.sid and relay.task_of({'session-id': first}, b'') == tid
    relay._TASKS.clear()
    t._afresh('go on')
    assert relay.task_of({}, json.dumps({'prompt_cache_key': t.client.session_id}).encode()) == tid


def test_a_session_that_cannot_start_ends_his_turn_in_the_chat_saying_why_and_what_to_press(world, monkeypatch):
    """The owner's live app, 2026-12-07: his line started a turn on Claude, whose adapter answered "session/new: Internal error" - the agents' own
    Claude had no sign-in inside the wall. The failure was a comment the chat never draws: his line stood under "waiting to start", nothing said.
    It ends his turn, failed, by the one road (general.say_failure) - and a CLI signed out is said so, with the press that signs it in."""
    from taskuary import clisetup
    s, tid, repo = world
    monkeypatch.setenv('FAKE_ACP_FAIL', 'init')
    monkeypatch.setattr(clisetup, 'signed_in', lambda name: False)
    turnend.start(s, tid)                                    # ...his line's turn, standing as it did on his screen
    open_(s, tid, repo, seed='what is the bug here?')
    def ended():
        rows = list(s._rows("SELECT State, Body FROM chatlog WHERE TaskId=? AND Kind='turn' AND Parent IS NULL ORDER BY Id DESC LIMIT 1", (tid,)))
        return rows and rows[0]['State'] not in chatlog.LIVE and rows[0]
    assert until(ended), 'his turn never ended - it still reads as waiting to start'
    said = json.dumps(chatlog.serve(s, tid))
    assert "isn't signed in" in said and 'Set it up' in said, said[-600:]


def test_a_start_that_failed_is_never_an_empty_ended_turn_before_it_says_why(world, monkeypatch):
    """Windows CI, 2026-12-28: its session was let go, and until the retry was queued his turn read ended with nothing under it."""
    from taskuary import clisetup, general
    s, tid, repo = world
    monkeypatch.setenv('FAKE_ACP_FAIL', 'init')
    monkeypatch.setattr(clisetup, 'signed_in', lambda name: False)
    seen, queue = [], general.queue_retry
    def slow(*a, **kw):
        time.sleep(1.5); chatlog.rest(s, tid)
        seen.extend(r['State'] for r in s._rows("SELECT State FROM chatlog WHERE TaskId=? AND Kind='turn' AND Parent IS NULL", (tid,)))
        return queue(*a, **kw)
    monkeypatch.setattr(general, 'queue_retry', slow)
    turnend.start(s, tid)
    open_(s, tid, repo, seed='what is the bug here?')
    assert until(lambda: "isn't signed in" in json.dumps(chatlog.serve(s, tid))), 'why it did not start was never said'
    assert seen and all(x in chatlog.LIVE for x in seen), f'it read {seen} before it said why'


def test_a_session_new_its_adapter_refused_says_the_reason_the_adapter_gave(world, monkeypatch):
    """The owner's live app, 2026-12-07: every Claude coding start ended "session/new: Internal error" - claude-agent-acp's SDK answers any throw
    so, the throw's own words in data.details (its read of a --settings file the wall denied: EPERM). His chat line carries that reason."""
    from taskuary import clisetup
    s, tid, repo = world
    monkeypatch.setenv('FAKE_ACP_FAIL', 'new')
    monkeypatch.setattr(clisetup, 'signed_in', lambda name: True)
    turnend.start(s, tid)
    open_(s, tid, repo, seed='what is the bug here?')
    def ended():
        rows = list(s._rows("SELECT State FROM chatlog WHERE TaskId=? AND Kind='turn' AND Parent IS NULL ORDER BY Id DESC LIMIT 1", (tid,)))
        return rows and rows[0]['State'] not in chatlog.LIVE
    assert until(ended), 'his turn never ended'
    said = json.dumps(chatlog.serve(s, tid))
    assert 'EPERM: operation not permitted' in said, said[-600:]


def test_taskuarys_own_no_that_its_adapter_answers_by_cancelling_is_heard_and_the_turn_goes_on(world, monkeypatch):
    """His live task, 2026-12-07: a coding session's agent asked to read where sign-ins are kept; Taskuary refused it, the adapter's only reject
    aborted the turn, and the agent told him "I stopped when you interrupted" - he never had. Then the owner, 2026-12-14 ("not acceptable.."):
    the turn read "ended at a step that was not run ... type to carry on", the refusal's way on never heard. A no of Taskuary's own is that
    step's answer: the same session goes on from the gate's words, the chat shows the step failed with its reason, and the turn ends as its
    agent ends it - never his stop, never the red line, and nothing left as an event for a later turn."""
    from taskuary import chatlog, clipool, events, general, workerstate as ws
    s, tid, repo = world
    cmd = 'git config --show-origin --get-all credential.helper'
    monkeypatch.setenv('FAKE_ACP_ASK', cmd)
    monkeypatch.setenv('FAKE_ACP_ABORT', '1')
    from taskuary import gate
    real = gate.tool_call
    monkeypatch.setattr(gate, 'tool_call', lambda tc, c: (gate.REFUSED, gate.wall('where sign-ins and keys are kept is never read by an agent',
                                                                                    'Go on with the task from what it holds.'))
                        if 'credential' in str(tc.get('title')) else real(tc, c))
    t = open_(s, tid, repo, seed='check how the push signs in')
    assert idle(t, 1)
    said = [x for k, x in t.history if k == 'said'][-1]
    assert f'heard: `{cmd}` was not run' in said and "not the owner's" in said and 'Go on with the task from what it holds.' in said, said
    kinds = lambda: [e['Kind'] for e in ws.events(s, tid, t.sid)]
    assert until(lambda: 'turn_end' in kinds()), kinds()                 # ...filed a beat after the session is free (acpcoding._idle): read at once, a slow machine had only 'working'
    assert 'stopped' not in kinds(), kinds()
    assert not events.take(s, tid)[0], 'heard in its turn - never again at the next'
    assert not s._rows("SELECT * FROM waitroom WHERE TaskId=?", (tid,)), 'no line typed into the session after the turn'
    chat = json.dumps(chatlog.serve(s, tid))
    assert json.dumps(clipool.ended_early('cancelled', cmd))[1:-1] not in chat and general.CARRY_ON not in chat, chat[-800:]
    # ...the refused step stands failed, its reason the gate's own
    def steps(x):
        if isinstance(x, dict): yield from ([x] if x.get('k') == 'tool' else []); yield from (y for v in x.values() for y in steps(v))
        elif isinstance(x, list): yield from (y for v in x for y in steps(v))
    [step] = [x for x in steps(chatlog.serve(s, tid)) if x.get('call') == 'call_1']
    assert step['status'] == 'failed' and 'where sign-ins and keys are kept is never read by an agent' in step['output'], step


WOKE = '<task-notification>\n<task-id>b1</task-id>\n<status>completed</status>\n</task-notification>'
JOB = {'id': 'b1', 'type': 'shell', 'status': 'running', 'description': 'reconcile August'}
@pytest.fixture
def left_running(world, monkeypatch):
    """A Claude coding turn that ended with a command still running, in Claude's own order: its Stop hook names the job, then the prompt returns.
    -> (store, task, session, hook)."""
    from taskuary import hooks
    s, tid, repo = world; s.update_task(tid, {'Assignee': 'agent:coding'}, 't')
    monkeypatch.setenv('FAKE_ACP_THINK', '0.8')
    t = open_(s, tid, repo, seed=''); assert until(lambda: t.client and not t.busy)
    hook = lambda ev, **p: hooks._events(t, {'hook_event_name': ev, **p})
    t.prompt('reconcile August, in the background'); assert until(lambda: t.in_turn)
    hook('Stop', last_assistant_message='It runs in the background.', background_tasks=[JOB]); assert idle(t)
    return s, tid, t, hook


def test_a_command_a_coding_turn_left_running_reads_at_work_and_keeps_its_session_open(left_running, monkeypatch):
    """The loop audit, 2026-12-27: the turn's end was filed over the job its Stop had just named - "agent finished" over a command still running -
    and half an hour on the quiet close ended the process, the job with it, and told nobody."""
    from taskuary import clipool, workerstate as ws
    s, tid, t, hook = left_running
    assert until(lambda: ws.events(s, tid, t.sid)[-1]['Kind'] == 'background')
    assert taskstate.state(s, s.get_task(tid)) == 'working' and not t.busy, 'his next line still goes straight in'
    monkeypatch.setattr(clipool, 'IDLE_SECONDS', 0)
    assert until(lambda: t.idle_why() == 'a job it left running has not ended', 5) and general.idle_sweep() == [] and t.alive
    hook('UserPromptSubmit', prompt=WOKE); hook('Stop', last_assistant_message='August is reconciled.', background_tasks=[])
    assert taskstate.state(s, s.get_task(tid)) == 'agentdone' and until(lambda: t.idle_why() == '', 5)


@pytest.mark.parametrize('how', ['ends', 'stopped', 'fails', 'his line'])
def test_the_turn_claude_takes_when_its_job_reports_is_a_turn(left_running, how):
    """...and Claude's own turn, which no prompt of ours began, was no turn to Taskuary: not at work, his Stop reached nothing, and once over the task
    read "working" for good, its answer still the turn before's."""
    from taskuary import agenttools, workerstate as ws
    s, tid, t, hook = left_running; was = t.turns
    assert until(lambda: not general.working(s, tid)) and agenttools.turn(s, tid) is None
    hook('UserPromptSubmit', prompt=WOKE)
    assert general.working(s, tid) and t.busy and agenttools.turn(s, tid) is not None and t.gate
    time.sleep(1.3); assert t.busy, 'its own loop, with nothing of ours to send, leaves it at work'       # the sleep is the point: that loop looks once a second
    if how == 'his line': t.prompt('and September'); assert idle(t, was + 1) and not t.own
    elif how == 'stopped': assert turnend.stop(s, tid)
    elif how == 'fails': hook('StopFailure', error_type='rate_limit', error_message='back at 5')
    t._update({'sessionUpdate': 'agent_message_chunk', 'messageId': 'own', 'content': {'type': 'text', 'text': 'August is reconciled.'}}) if how == 'ends' else None
    if how == 'ends': hook('Stop', last_assistant_message='August is reconciled.', background_tasks=[])
    assert until(lambda: not t.busy and not t.in_turn) and until(lambda: not general.working(s, tid))
    last = [e for e in ws.events(s, tid, t.sid) if e['Kind'] != 'background'][-1]
    assert last['Kind'] == {'ends': 'turn_end', 'stopped': 'stopped', 'fails': 'failed', 'his line': 'turn_end'}[how], last
    if how == 'ends': assert last['Text'] == 'August is reconciled.' and taskstate.state(s, s.get_task(tid)) == 'agentdone'


def test_a_turns_end_is_its_prompts_return_filed_once_never_a_stop_hook_said_in_its_name(world, monkeypatch):
    """One road for a turn's end over ACP (locked rule 3): the prompt call returning is the end, filed by turnend.file as the 'acp' road's -
    never a synthetic Stop handed to the hooks' worker record, as though a CLI hook had fired."""
    from taskuary import hooks, workerstate as ws
    s, tid, repo = world
    said, real = [], hooks._events
    monkeypatch.setattr(hooks, '_events', lambda t, p: (said.append(p.get('hook_event_name')), real(t, p))[1])
    t = open_(s, tid, repo); assert idle(t)
    assert 'Stop' not in said, said
    ends = [e for e in ws.events(s, tid, t.sid) if e['Kind'] == 'turn_end']
    assert len(ends) == 1 and ends[0].get('Source') == 'acp', ends


def test_its_first_turn_says_the_goal_once(world):
    "Its seed is headed with the task's goal (terminal.seed_text) and is its first turn: the goal stood over it a second time (review 3)."
    s, tid, repo = world
    t = open_(s, tid, repo, seed=terminal.seed_text(s, tid, 'add a one-line comment to the top of totals.py')); assert idle(t)
    said = next(x for k, x in t.history if k == 'said' and 'heard:' in x)
    assert said.count('Comment the ledger totals') == 1 and 'heard: TASK TQ-' in said, said[:300]


SUMMARY = ('Run 12 had a transient connection drop; runs 13 and 14 succeeded and the database confirmed 16 rows landed for Alex Doyle. '
           'No backfill needed. The export job retries on its own, and nothing else is owed on this task.')


@pytest.mark.parametrize('cli', ['codex', 'claude'])
def test_an_agents_last_words_are_its_summary_and_its_turn_ends_itself(world, monkeypatch, tmp_path, cli):
    """NO `--done` (the owner, 2026-12-12: "agents don't close tasks anymore ... not have that at all and agent should give summary what it
    did"): a Codex or Claude agent over ACP looks into an export failure - a shell call - and ends its turn on its summary. The summary is its
    words, whole, once, in its record and its transcript; the call's row stays a step; the turn ends when its agent stops, the session open for
    his next line; the task reads agent done from facts, and stays open for his Mark done."""
    from taskuary import taskstate
    s, tid, repo = world
    s.upsert_agent('coding', 'coding', 'cli', json.dumps({'cmd': cli, 'acp_cmd': FAKE, 'cwd': str(repo)}))
    look = {'toolCallId': 'look_1', 'title': 'exec_command', 'kind': 'execute'}       # ...its call, then its words, each named as codex-acp names them
    (script := tmp_path / 'look.json').write_text(json.dumps([{'when': 'export', 'silent': True, 'updates': [
        {'sessionUpdate': 'tool_call', **look, 'status': 'in_progress', 'rawInput': {'command': 'tail -n 40 export.log'}},
        {'sessionUpdate': 'tool_call_update', 'toolCallId': 'look_1', 'status': 'completed', 'content': [{'type': 'content', 'content': {'type': 'text', 'text': 'ok'}}]},
        {'sessionUpdate': 'agent_message_chunk', 'messageId': 'm_1', 'content': {'type': 'text', 'text': SUMMARY}}]}]), encoding='utf-8')
    monkeypatch.setenv('FAKE_ACP_SCRIPT', str(script))
    t = open_(s, tid, repo, seed='why did the nightly export fail?')
    said = lambda: [u['content']['text'] for u in codingchat.acp_updates(tid, t.sid) if u['sessionUpdate'] == 'agent_message_chunk']
    assert until(said) and idle(t) and t.alive and t.client.p.poll() is None
    assert said() == [SUMMARY], said()                                                # its words, whole, once
    assert ('said', SUMMARY) in t.history and SUMMARY in t.transcript_text()
    chatlog.flush(s, tid)
    steps = lambda: [json.loads(r['Body']) for r in s._rows("SELECT Body FROM chatlog WHERE TaskId=? AND Kind='step' ORDER BY Id", (tid,))]
    drawn = lambda: [b['text'] for b in steps() if b.get('k') == 'said'] == [SUMMARY] and any(b.get('k') == 'tool' for b in steps())
    assert until(drawn), steps()                                                  # ...the chat's rest is written by its one worker (chatlog.rest)
    assert taskstate.last_word(s, tid, t.sid) == 'turn_end'                       # ended by its agent, never stopped
    assert terminal.SAVED not in str(s.get_task(tid).get('Tags') or '') and s.get_task(tid)['Status'] not in ('done', 'dropped')
    assert taskstate.task_state(s, tid=tid).key == 'agentdone'


def test_what_a_turn_was_handed_stays_owed_when_its_prompt_never_went(world, monkeypatch):
    """The Codex review, 2026-12-13: the coding road moved the task's cursor while it built the prompt, before the prompt was on its way - a
    prompt that never went (the adapter's pipe closed, the app went down) lost what it carried: never heard, never handed again. The cursor
    moves as the prompt goes; one that never went leaves it owed to the next turn."""
    from taskuary import acp, events
    s, tid, repo = world
    nid = events.add(s, tid, 'note', text='Gail wrote again about the totals.')
    real = acp.ACPClient.request
    def refuse(self, method, params=None, timeout=None, sent=None):
        if method == 'session/prompt': raise acp.ACPAgentError('the pipe closed before the prompt went')
        return real(self, method, params, timeout, sent)
    monkeypatch.setattr(acp.ACPClient, 'request', refuse)
    t = open_(s, tid, repo, seed='comment the totals')
    until(lambda: not t.busy, 20)
    assert nid in [e['id'] for e in events.pending(s, tid)], 'what the turn was handed is still owed: its prompt never went'


@pytest.mark.parametrize('ok, words', [(False, '`git push origin main` was not run - he said no: wrong branch'), (False, 'It ran by his press: pushed abc123')])
def test_what_came_of_a_held_step_reaches_a_coding_turn_at_work(world, monkeypatch, ok, words):
    """The loop review, 2026-12-28: a chat's turn is steered with what a no said (agents.turn_gate), and the coding road's own copy of that gate had no
    steer: an ACP answer has no words, so a push his press DID read as declined and the agent went on working from that until its next turn."""
    from taskuary import acp, events, gate
    s, tid, repo = world
    monkeypatch.setenv('FAKE_ACP_STEER', '1'); monkeypatch.setenv('FAKE_ACP_STEER_HOLD', '1'); monkeypatch.setenv('FAKE_ACP_STEER_ECHO', '1')
    monkeypatch.setenv('FAKE_ACP_ASK', 'git push origin main'); monkeypatch.setenv('FAKE_ACP_AFTER', '1.5')
    steers, real = [], acp.ACPClient.steer
    # ...its steer goes from a thread of its own, so on a slow machine it reaches the adapter after the permission's answer, while the turn
    # still works on, as a Windows CI run did. The sleep is the point: that order, every time
    monkeypatch.setattr(acp.ACPClient, 'steer', lambda self, x, *a, **k: (steers.append(x), __import__('time').sleep(0.3), real(self, x, *a, **k))[2])
    monkeypatch.setattr(gate, 'waited', lambda tc, ctx, **k: (ok, words))
    monkeypatch.setattr(gate, 'tool_call', lambda tc, c: (c.__setitem__('wait', 'tok1'), (gate.HELD, 'held for his press'))[1])
    t = open_(s, tid, repo, seed='push it'); assert idle(t)
    assert len(steers) == 1 and words in steers[0], steers
    assert not [e for e in events.pending(s, tid) if words in str(e.get('text'))], 'heard in its turn - never again at the next'
    assert not [u for u in codingchat.acp_updates(tid, t.sid) if u['sessionUpdate'] == 'user_message_chunk' and words in u['content']['text']], 'its echo is no line of the chat'


def test_a_coding_command_its_sandbox_refused_is_said_so_into_the_turn(world, monkeypatch):
    "...and what the sandbox's own refusal means, which the coding road never said at all: once a turn, by the same builder (agents.turn_gate)."
    from taskuary import sandbox
    s, tid, repo = world
    monkeypatch.setenv('FAKE_ACP_HANG', '1'); monkeypatch.setenv('FAKE_ACP_STEER', '1'); monkeypatch.setenv('FAKE_ACP_STEER_HOLD', '1')
    t = open_(s, tid, repo, seed='start the server'); assert until(lambda: t.in_turn)
    got = []; monkeypatch.setattr(t.client, 'steer', lambda w, *a: got.append(w) or 'injected'); monkeypatch.setattr(sandbox, 'on', lambda: True)
    for i in range(2): t._update({'sessionUpdate': 'tool_call_update', 'toolCallId': f'c{i}', 'status': 'failed', 'rawOutput': 'Error: listen EACCES: permission denied 0.0.0.0:3000'})
    assert until(lambda: got) and len(got) == 1 and 'listen EACCES' in got[0]


@pytest.mark.parametrize('who', ['owner', 'router'])
def test_what_came_in_as_its_adapter_died_goes_to_the_next_session(world, monkeypatch, who):
    """The loop review, 2026-12-28: a note steered into a turn was marked handed over as it was sent; the adapter died under the steer, and it was in no
    turn and no longer waiting - lost, with nothing said. It is handed over only as its agent takes it."""
    from taskuary import acp
    s, tid, repo = world
    monkeypatch.setenv('FAKE_ACP_STEER', '1'); monkeypatch.setenv('FAKE_ACP_HANG', '1')
    t = open_(s, tid, repo, seed='go'); assert until(lambda: t.in_turn)
    heard = []; monkeypatch.setattr(waitroom, 'reopen_coding', lambda st, i, notes, said, **k: heard.append(said) or 'seeded')
    def steer(self, x, *a, **k): self.p.kill(); time.sleep(.4); raise acp.ACPAgentError('gone')
    monkeypatch.setattr(acp.ACPClient, 'steer', steer)
    if who == 'owner': general.take_line(s, tid, 'use the other column', line_id='l1')
    else: general.to_agent(s, tid, 'the importer check failed', 'router')
    assert until(lambda: not t.alive)
    s.update_task(tid, {'Status': 'in_progress'}, 'owner')
    assert until(lambda: heard or waitroom.deliver(s, tid).get('delivered'))
    assert sum(('use the other column' if who == 'owner' else 'the importer check failed') in x for x in heard) == 1, heard


def test_a_prompt_its_pipe_would_not_take_ends_the_turn_and_says_so(world, monkeypatch):
    "The loop review, 2026-12-28: the write failed with an OSError, the session's thread died on it, and the task read \"working\" - Stop did nothing, his next line waited for good."
    from taskuary import acp
    s, tid, repo = world
    t = open_(s, tid, repo, seed=''); assert until(lambda: t.client and not t.busy)
    real = acp.ACPClient._send
    monkeypatch.setattr(acp.ACPClient, '_send', lambda self, m: (_ for _ in ()).throw(BrokenPipeError('closed')) if m.get('method') == 'session/prompt' else real(self, m))
    t.prompt('fix the tax rows')
    assert until(lambda: not t.alive and not t.busy)
    assert until(lambda: general.CARRY_ON in json.dumps(chatlog.serve(s, tid), default=str)) and not general.working(s, tid)


def test_an_error_no_road_foresaw_ends_the_turn_and_his_next_line_runs(world, monkeypatch):
    "...and so is any other: a fresh start its wall held raised past the turn, and the session's one thread was gone under a chat that read \"working\"."
    from taskuary import acp
    s, tid, repo = world
    t = open_(s, tid, repo, seed=''); assert until(lambda: t.client and not t.busy)
    real, n = acp.ACPClient.prompt, []
    monkeypatch.setattr(acp.ACPClient, 'prompt', lambda self, *a, **k: real(self, *a, **k) if n else n.append(1) or (_ for _ in ()).throw(RuntimeError('the wall is still going on')))
    t.prompt('fix the tax rows'); assert idle(t, 1) and t.alive
    assert until(lambda: 'the wall is still going on' in json.dumps(chatlog.serve(s, tid), default=str))
    t.prompt('try again'); assert idle(t, 2) and 'try again' in [x for k, x in t.history if k == 'said'][-1]


@pytest.mark.parametrize('how', ['error', 'exit'])
def test_a_turn_that_failed_is_filed_whether_or_not_its_adapter_lived(world, monkeypatch, tmp_path, how):
    "The loop review, 2026-12-28: an adapter that died mid-turn was read as gone before its turn's end was filed, so a routine's run waited on it for good."
    s, tid, repo = world; ends = []
    monkeypatch.setattr(turnend, '_routine', lambda st, i, said, failed=None: ends.append(failed))
    (sc := tmp_path / 'sc.json').write_text(json.dumps([{'when': 'break now', **({'exit': 3} if how == 'exit' else {'error': 'Internal error: API Error: 529 Overloaded'})}]))
    monkeypatch.setenv('FAKE_ACP_SCRIPT', str(sc))
    t = open_(s, tid, repo, seed='break now')
    assert until(lambda: ends) and until(lambda: not t.busy) and ends == [True] and t.alive == (how == 'error')


@pytest.mark.parametrize('times', [1, 99])
def test_a_conversation_that_would_not_open_just_now_is_opened_again_before_it_is_given_up(world, monkeypatch, times):
    """The loop review, 2026-12-28: any error of a resume - a busy file - threw the conversation away and told him it was gone. It is opened once more; one
    that still will not open lets his task go on afresh, and says that, never "gone"."""
    from taskuary import acp
    s, tid, repo = world; real, n = acp.ACPClient.request, []
    monkeypatch.setenv('FAKE_ACP_RESUME', '1')
    def request(self, m, *a, **k):
        if m == 'session/resume' and not n.append(1) and len(n) <= times: raise acp.ACPAgentError('session/resume: Internal error - EBUSY: resource busy or locked')
        return real(self, m, *a, **k)
    monkeypatch.setattr(acp.ACPClient, 'request', request)
    t = open_(s, tid, repo, seed='carry on with the totals', resume='sess_old'); assert idle(t) and t.alive
    said, notes = [x for k, x in t.history if k == 'said'][-1], [c['Body'] for c in s.list_comments(tid)]
    assert 'carry on with the totals' in said and len(n) == 2 and agents.GONE_LINE not in notes
    assert (t.ext_id == 'sess_old', agents.SHUT_LINE in notes) == ((True, False) if times == 1 else (False, True)), (t.ext_id, notes)
