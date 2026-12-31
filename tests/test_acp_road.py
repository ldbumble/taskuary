"""EVERY CLI RUN OF THE GENERAL AGENT OVER ACP, argv as the fallback (the owner, 2026-11-06): claude and codex through their adapters,
Taskuary's own rules answering each permission, the run's model and effort as session options, a kept conversation holding its
connection between turns, and a switch to turn it off. The agent here is tests/fake_acp_server.py; no vendor CLI is installed."""
import json, os, sys, threading, time
from types import SimpleNamespace
from pathlib import Path
from unittest import mock

import pytest

from taskuary import acp, gate, agents, clipool, clis, general, shellgate
from taskuary.store import MemoryStore
from taskuary.testing import ran_by, turn_told
from tests.waiting import until

FAKE = [sys.executable, str(Path(__file__).parent / 'fake_acp_server.py')]
HERE = str(Path(__file__).parent)


def profile(**kw): return {'cmd': FAKE[0], 'args': [], 'acp': FAKE[1:], 'acp_ok': True, 'cwd': HERE, **kw}


def run(prof, prompt='go', env=None, store=None, task_id=None):
    ev = []
    trace = lambda kind, name, detail=None: ev.append((kind, name, detail))
    with mock.patch.object(agents, '_resolve_cmd', return_value=[FAKE[0]]), agents.run_context(store, task_id):
        out = agents.run_cli(prof, prompt, trace, extra_env=env)
    return out, ev


class pressing:
    """His press on the task's held card, from his screen, while the call waits at the call (presswait): `verb` 'approve' or 'reject'."""
    def __init__(self, s, tid, verb): self.s, self.tid, self.verb, self.pressed, self.cards = s, tid, verb, [], []
    def __enter__(self):
        def go():
            rows = until(lambda: self.s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (self.tid,)), 30)
            if rows:
                from taskuary import verdicts
                self.cards.extend(rows)              # ...the cards as they stood under the waiting call, read before his press
                self.pressed.append(verdicts.decide(self.s, rows[0], self.verb))
        self.t = threading.Thread(target=go, daemon=True); self.t.start(); return self
    def __exit__(self, *a): self.t.join(5)


# ── the permission answer is Taskuary's ────────────────────────────────────────────────────────────────────────────────────
def test_a_plain_call_is_allowed_once_never_always():
    """allow_always would stop the next such call reaching us at all - Codex's offers 'don't ask again for commands that start with git'."""
    out, ev = run(profile())
    assert out[0].startswith('granted')                    # the answer is what it said after its last call; "Looking." is a step
    assert any(k == 'progress' and d == 'Looking.' for k, _n, d in ev)
    perm = [d for k, _n, d in ev if k == 'permission']
    assert perm and perm[0]['answer'] == gate.ALLOWED


def test_a_push_is_held_for_the_owner_and_the_step_reads_held_not_failed():
    s = MemoryStore()
    tid = s.create_task({'Title': 'Fix the budget total', 'Kind': 'general', 'Status': 'open'}, 'owner')
    with mock.patch.object(shellgate, 'trusted', return_value=''), pressing(s, tid, 'reject'):
        out, ev = run(profile(), env={'FAKE_ACP_ASK': 'git push origin main'}, store=s, task_id=tid)
    assert 'denied' in out[0]
    perm = next(d for k, _n, d in ev if k == 'permission')
    assert perm['answer'] == gate.HELD and 'push' in perm['why']
    assert [d['answer'] for k, _n, d in ev if k == 'permission'][-1] == 'dismissed', 'the call waited for his press, and had his no'
    res = next(d for k, _n, d in ev if k == 'tool_result')
    assert res['is_error'] and 'did not approve it' in res['result']          # ...said as his own no
    assert any(json.loads(r.get('DraftText') or '{}').get('command') == 'git push origin main'
               for r in s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action'", (tid,)))     # the owner's card


def test_his_approve_lets_the_waiting_call_itself_run_and_its_turn_go_on():
    """The owner, 2026-11-30: a held step PAUSES AT THE CALL like Claude CLI's permission prompt - the card at once, the call waiting, his Approve
    runs that call and the turn continues with its result. Taskuary runs nothing itself."""
    s = MemoryStore()
    tid = s.create_task({'Title': 'Ship the budget fix', 'Kind': 'general', 'Status': 'open'}, 'owner')
    with mock.patch.object(shellgate, 'trusted', return_value=''), mock.patch.object(shellgate.subprocess, 'run', side_effect=AssertionError('ran by Taskuary')), \
         pressing(s, tid, 'approve') as p:
        out, ev = run(profile(), env={'FAKE_ACP_ASK': 'git push origin main'}, store=s, task_id=tid)
    assert p.pressed and p.pressed[0]['ok'], p.pressed
    assert out[0].startswith('granted'), out
    assert [d['answer'] for k, _n, d in ev if k == 'permission'] == [gate.HELD, 'approved']
    [rv] = s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action'", (tid,))
    assert rv['Status'] == 'approved'


def test_a_no_that_ends_the_agents_turn_stops_it_part_way_never_as_his_stop_and_its_next_turn_is_told_why():
    """The HIPAA walk, 2026-11-21: codex-acp's only reject is Codex's "cancel", so a hold aborts Codex's turn. Locked rule 3 (2026-12-09): the
    agent's own loop runs its turn and Taskuary never prompts again in its place. A fresh review, 2026-12-11: the cancelled turn was let
    through as an answer - filed done on its half sentence, nothing lit, its reason only an event for a turn that may never come. It is
    stopped part-way at the step that was not run, with the way on (acp.CutShort) - never his stop (no Cancelled); what the no said is an
    event its next turn is told."""
    from taskuary import events
    s = MemoryStore()
    tid = s.create_task({'Title': 'Fix the budget total', 'Kind': 'general', 'Status': 'open'}, 'owner')
    with mock.patch.object(shellgate, 'trusted', return_value=''), pressing(s, tid, 'reject'), pytest.raises(clipool.PartWay) as e:
        run(profile(), env={'FAKE_ACP_ASK': 'git push origin main', 'FAKE_ACP_ABORT': '1'}, store=s, task_id=tid)
    assert not isinstance(e.value, clipool.Cancelled) and e.value.session_id == 'sess_fake_1'
    assert str(e.value) == clipool.ended_early('cancelled', 'git push origin main') and str(e.value).endswith('type to carry on'), str(e.value)
    told = events.take(s, tid)[0]
    assert 'git push origin main' in told and 'did not approve it' in told, told
    assert any(json.loads(r.get('DraftText') or '{}').get('command') == 'git push origin main'
               for r in s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action'", (tid,)))     # ...and its card, answered


def test_a_hard_refusal_its_adapter_could_only_answer_by_cancelling_is_heard_and_the_turn_goes_on():
    """The owner, 2026-12-14: "why do i keep on getting this?? not acceptable.." - an unattended routine's agent (codex-acp) asked to run a
    command that reads where sign-ins are kept; the gate refused it on its hard rule, the only reject codex-acp offered there - Codex's
    `cancel` - aborted the turn, and the routine ended on "the turn ended at a step that was not run ... type to carry on", the refusal's own
    way on never heard. A refused step is the step's answer: the same session goes on from the gate's own words, and the turn ends as its
    agent ends it - nothing new said to it, nothing filed as his, and the refusal no event for a later turn."""
    from taskuary import config, events
    config.home().mkdir(parents=True, exist_ok=True); (secret := config.home() / 'config.toml').touch()
    cmd = f'cat "{secret}"'
    s = MemoryStore()
    tid = s.create_task({'Title': 'Weekly review', 'Kind': 'general', 'Status': 'open'}, 'owner')
    out, ev = run(profile(), prompt='run the weekly review', env={'FAKE_ACP_ASK': cmd, 'FAKE_ACP_ABORT': '1'}, store=s, task_id=tid)
    perm = next(d for k, _n, d in ev if k == 'permission')
    assert perm['answer'] == gate.REFUSED and perm['why'].startswith(gate.NOT_RUN_SAID), perm
    said = out[0]
    assert said.startswith('Looking. heard: ') and 'turn=2' in said, said                 # ...the same process's next prompt: its session, not a new one
    assert perm['why'] in said and "Taskuary's own answer, not the owner's" in said, said   # ...the gate's own sentence, with its way on, and no other
    assert out[1] == 'sess_fake_1'
    assert not events.take(s, tid)[0], 'heard in the turn - never again as an event for a later one'
    assert not s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action'", (tid,)), 'a wall raises no card'


def test_a_turn_refused_five_different_steps_still_goes_on_to_its_agents_own_end():
    """The loop review, 2026-12-28: a count stood where a fact belongs - the fourth step refused ended the turn, whatever its agent was doing. A refused
    step is that step's answer: for as long as its agent does something it had not done, the turn is its agent's to end."""
    from taskuary import config, events
    config.home().mkdir(parents=True, exist_ok=True); (secret := config.home() / 'config.toml').touch()
    s = MemoryStore()
    tid = s.create_task({'Title': 'Weekly review', 'Kind': 'general', 'Status': 'open'}, 'owner')
    out, ev = run(profile(), env={'FAKE_ACP_ASK': f'head -{{n}} "{secret}"', 'FAKE_ACP_ABORT': '5'}, store=s, task_id=tid)
    assert [d['answer'] for k, _n, d in ev if k == 'permission'] == [gate.REFUSED] * 5 and 'turn=6' in out[0], out[0]
    assert not events.take(s, tid)[0]


def test_an_agent_that_only_asks_for_the_same_refused_step_again_stops_part_way_said_so():
    """What ends the carry-on is a fact, never a count: told no, an agent that asks for that same step again and does nothing else is stopped
    part-way at it, said so (acp.CutShort) - never a loop - and the last no it was not told is its next turn's event."""
    from taskuary import config, events
    config.home().mkdir(parents=True, exist_ok=True); (secret := config.home() / 'config.toml').touch()
    cmd = f'cat "{secret}"'
    s = MemoryStore()
    tid = s.create_task({'Title': 'Weekly review', 'Kind': 'general', 'Status': 'open'}, 'owner')
    with pytest.raises(acp.CutShort) as e:
        run(profile(), env={'FAKE_ACP_ASK': cmd, 'FAKE_ACP_ABORT': 'every'}, store=s, task_id=tid)
    assert str(e.value) == clipool.ended_early('cancelled', cmd), str(e.value)
    told = events.take(s, tid)[0]
    assert cmd in told and "not the owner's" in told, told


def test_a_turn_cancelled_by_his_stop_is_his_stop_never_cut_short():
    "His own Stop (the client's cancel) ending a turn is Cancelled, as ever - only a cancel nobody here sent is the adapter's end at a no."
    stop, got = threading.Event(), {}
    def turn():
        try: got['out'] = agents.run_cli(profile(), 'go', lambda *a: None, extra_env={'FAKE_ACP_HANG': '1'}, cancel=stop)
        except Exception as e: got['out'] = e
    with mock.patch.object(agents, '_resolve_cmd', return_value=[FAKE[0]]):
        t = threading.Thread(target=turn, daemon=True); t.start(); time.sleep(1.5); stop.set(); t.join(30)
    assert isinstance(got.get('out'), clipool.Cancelled) and not isinstance(got['out'], acp.CutShort), got


def test_a_general_runs_own_updates_are_its_chat_rows_and_its_trace_draws_none_again():
    """ONE ACP RECORD ON BOTH ROADS (the owner, 2026-11-23: adopt the open-source model): a task chat's run over ACP hands the agent's own
    updates in as they come (a trace that takes them - general's `visible.acp`) and the chat's rows are those: its call by the agent's own id,
    announced with no input and drawn at once, completed in place. The trace's echo of the same call (agents.ACPSteps) writes no second row."""
    from taskuary import chatlog, conversation
    s = MemoryStore()
    tid = s.create_task({'Title': 'Read the ledger for Erin', 'Kind': 'general', 'Status': 'open'}, 'owner')
    conversation.hear(s, tid, turn=True)
    trace = lambda kind, name, detail=None: chatlog.feed(s, tid, 'sid1', 'trace', {'type': kind, 'name': name, 'detail': detail})
    trace.acp = lambda u: chatlog.feed(s, tid, 'sid1', 'acp', u)
    with mock.patch.object(agents, '_resolve_cmd', return_value=[FAKE[0]]), agents.run_context(s, tid):
        out = agents.run_cli(profile(), 'go', trace)
    assert out[0].startswith('granted')
    rows = [(r['Key'], json.loads(r['Body'])) for r in s._rows("SELECT Key, Body FROM chatlog WHERE TaskId=? AND Kind='step' ORDER BY Id", (tid,))]
    tools = [(k, b.get('title'), b.get('status')) for k, b in rows if b.get('k') == 'tool']
    assert tools == [('s:sid1:call_1', 'read the ledger', 'completed')], rows
    assert [b['text'].strip() for _k, b in rows if b.get('k') == 'said'][0] == 'Looking.'


@pytest.mark.parametrize('kind', ['general', 'coding'])
def test_a_held_step_is_the_tasks_one_action_card_at_once_on_every_agent_kind(kind):
    """The owner, 2026-11-27: "ANY approval is ONE ACTION CARD". A coding agent's held push was a second kind of box - Allow once / Allow
    always / Reject, and "No answer by HH:MM refuses it" - while a chat agent's was the action card. With Developer mode on, a coding task's
    held step is the same card at once: it stands until he presses it, and nothing times out into a no he never saw."""
    s = MemoryStore()
    tid = s.create_task({'Title': 'Tidy the exports folder', 'Kind': kind, 'Status': 'open'}, 'owner')
    # ...what stood while the call waited is read by his press itself: a second watcher polling beside it raced the press (a slow runner saw
    # the card only after his reject)
    with mock.patch.object(shellgate, 'trusted', return_value=''), mock.patch.object(agents, 'developer_mode', return_value=True), pressing(s, tid, 'reject') as p:
        out, ev = run(profile(), env={'FAKE_ACP_ASK': 'git push origin main'}, store=s, task_id=tid)
    assert next(d for k, _n, d in ev if k == 'permission')['answer'] == gate.HELD
    [rv] = p.cards
    assert len(s._rows("SELECT 1 FROM review WHERE TaskId=? AND Kind='action'", (tid,))) == 1 and json.loads(rv['DraftText'])['action'] == 'shell_act' and 'git push origin main' in rv['DraftText']
    assert not hasattr(gate, 'owner_asks') and not hasattr(gate, 'put_to_owner')


def test_claudes_own_ask_over_acp_is_answered_by_its_acp_permit_alone_never_a_second_card():
    """Walk 35 (2026-11-30): a general chat over ACP carried Claude's PermissionRequest hook in its settings (hooks.general_settings), and Claude
    fired it beside the adapter's request_permission for the same call (claude-agent-acp: whichever answers first) - a second road to his card,
    kept quiet only by a step-aside. Every Claude run with hands is ACP now, so the permit is the one road: the settings a chat or a coding
    session carries hold no PermissionRequest hook of ours that answers - only the event that it asked."""
    from taskuary import hooks, terminal as term
    s = MemoryStore()
    for f in (hooks.general_settings(7, 'run1'), term.claude_theme_args(s, own='')[-1]):
        asks = (json.loads(Path(f).read_text(encoding='utf-8'))['hooks'].get('PermissionRequest') or [])
        assert all(h['command'].endswith(hooks.CLOSED_OK) and '/api/hooks/claude"' in h['command'] for g in asks for h in g['hooks']), asks


def test_a_held_shell_line_his_line_sets_aside_is_answered_no_once_and_its_turn_ends():
    """His live task, 2026-12-02: a Codex shell line held for his press waited at the call (presswait.wait), he typed a new line instead, and
    the card was set aside - but only his Approve or Dismiss let a waiting call go, so the turn sat blocked for good under "agent working" with
    nothing running. The call waits on its card as it stands: set aside, it is answered no once, with why, and the turn goes on to its end."""
    import time
    from taskuary import general, presswait, proposals
    s = MemoryStore()
    tid = s.create_task({'Title': 'Ship the ledger fix', 'Kind': 'general', 'Status': 'open'}, 'owner')
    def his_line():
        until(lambda: presswait.holding(at=(s, tid)), 20)                # ...the card filed and its call waiting at it
        s.add_comment(tid, 'owner', general.USER_TYPE, 'leave main alone for now')
        moved.extend(proposals.set_aside_drafts(s, tid, before=time.time() + 1))
    moved = []; th = threading.Thread(target=his_line, daemon=True); th.start()
    with mock.patch.object(shellgate, 'trusted', return_value=''):
        out, ev = run(profile(), env={'FAKE_ACP_ASK': 'git push origin main'}, store=s, task_id=tid)
    th.join(5)
    assert moved, 'his line set the card aside'
    assert [d['answer'] for k, _n, d in ev if k == 'permission'] == [gate.HELD, presswait.DISMISSED], ev   # its set-aside answered it, never a hold run out (None)
    res = [d for k, _n, d in ev if k == 'tool_result']
    assert len(res) == 1 and res[0]['is_error'] and 'was not run' in res[0]['result'], res
    assert out[0] and not presswait.holding(at=(s, tid)), 'the turn ended, nothing held'


@pytest.mark.parametrize('waits', ['behind his card', 'behind his card, dismissed', 'at its own card'])
def test_a_step_let_go_as_the_chat_moved_on_never_ends_a_turn_whose_only_reject_cancels(waits):
    """The owner's live task, 2026-12-24: an invite waited for his press with two commands behind it, he wrote a question instead, and each command
    was answered with codex-acp's only reject, its `cancel` - "the turn ended at a step that was not run ... type to carry on", his question
    unanswered until he pressed Try again, and the agent told he had dismissed the invite. The turn goes on, from what happened and his words."""
    import time
    from taskuary import events, general, presswait, proposals, verdicts
    s, line = MemoryStore(), 'Is the ledger report ready to send? And did the March totals go into it, with the two late invoices counted as well?'
    tid = s.create_task({'Title': 'Set up the ledger review', 'Kind': 'general', 'Status': 'open'}, 'owner')
    front = '' if waits == 'at its own card' else s.add_review({'TaskId': tid, 'Status': 'pending', 'Origin': 'agent', 'Kind': 'slot', 'DraftText': 'Ledger review on Monday.',
                                                                'Deliver': json.dumps({'channel': 'email', 'to': ['erin@northwind.example'], 'subject': 'Ledger review'})})
    real, asked = gate.answerer, threading.Event()
    def answerer(*a, **k):
        f = real(*a, **k)
        def ask(p):
            out = f(p); asked.set(); return out
        return ask
    def his():
        asked.wait(30); time.sleep(.5)
        if not front: until(lambda: presswait.holding(at=(s, tid)), 20)
        if 'dismissed' in waits: verdicts.decide(s, s.get_review(front), 'reject'); return
        cid = s.add_comment(tid, 'owner', general.USER_TYPE, line); proposals.set_aside_drafts(s, tid, before=time.time() + 1)
        time.sleep(.2); events.said(s, tid, [{'id': cid, 'text': line}])
    th = threading.Thread(target=his, daemon=True); th.start()
    with mock.patch.object(shellgate, 'trusted', return_value=''), mock.patch.object(gate, 'answerer', answerer):
        out, _ = run(profile(), env={'FAKE_ACP_ASK': 'git push origin main', 'FAKE_ACP_ABORT': '1'}, store=s, task_id=tid)
    th.join(5); said = out[0]
    assert 'turn=2' in said and 'was not run' in said, said
    if 'dismissed' in waits: assert 'was dismissed by him' in said and line not in said, said; return
    assert said.count(line) == 1 and 'dismissed' not in said, said
    assert line not in events.take(s, tid)[0], 'heard - never again as an event for a later turn'


def test_his_dismiss_is_the_held_calls_own_answer_never_a_cancel_and_its_words_reach_the_running_turn_once():
    """The design review, 2026-12-01 (S3): HIPAA AI's Dismiss aborted Codex's turn and a second prompt told it why. codex-acp offers "No,
    continue without running it" (decline) beside its cancel: his no is that reject. Its words are the call's own (its step) and reach the
    running turn once - steered, at its next step (the owner, 2026-12-11: "yes steer it mid-turn when it has a moment") - never kept as well."""
    import time
    from taskuary import presswait
    opts = [{'optionId': 'approved', 'kind': 'allow_once'}, {'optionId': 'cancel', 'kind': 'reject_once'}, {'optionId': 'decline', 'kind': 'reject_once'}]
    tok, told, held, steered = presswait.new(), [], {}, []
    presswait.release(tok, presswait.DISMISSED, 'The owner did not approve it.')
    out = gate._pressed(tok, lambda: False, {'options': opts, 'toolCall': {}}, 'c1', {'command': 'git push origin main', 'kind': 'execute', 'name': ''},
                        held, told, {'steer': lambda w: steered.append(w) or 'injected'}, None)
    time.sleep(0.6)
    assert out == {'outcome': 'selected', 'optionId': 'decline'}, out
    assert steered == [held['c1']] and 'did not approve it' in held['c1'] and told == [], (steered, held, told)


def test_the_step_says_whose_no_it_was():
    opts = [{'optionId': 'y', 'kind': 'allow_once'}, {'optionId': 'n', 'kind': 'reject_once'}]
    for said, reads in (('it writes off this machine', 'Taskuary refused it: it writes off this machine'),):
        held = {}
        with mock.patch.object(gate, 'tool_call', return_value=(gate.REFUSED, said)):
            gate.answerer({}, held=held)({'toolCall': {'toolCallId': 'c1', 'kind': 'execute'}, 'options': opts})
        assert held == {'c1': reads}


def test_a_step_taskuary_refuses_is_told_to_the_agent_with_the_way_on():
    """Recorded on the real CLI, 2026-11-15: a push from the task's own checkout was refused with "call propose_land" - in the log and the
    page's trace only. The adapter told the agent "User refused permission to run tool", and it told the owner "Once you approve, I'll
    push" with nothing on screen to approve."""
    from taskuary import browsergate, landing
    s = MemoryStore()
    tid = s.create_task({'Title': 'Fix the budget total', 'Kind': 'coding', 'Status': 'open'}, 'owner')
    told, way = [], "Taskuary's own devtools refusal"
    call = {'toolCall': {'toolCallId': 'c', 'kind': 'execute', 'rawInput': {'command': 'git push origin master'}},
            'options': [{'optionId': 'y', 'kind': 'allow_once'}, {'optionId': 'n', 'kind': 'reject_once'}]}
    with mock.patch.object(shellgate, 'trusted', return_value=''), mock.patch.object(browsergate, 'devtools', return_value=way), \
         mock.patch.object(browsergate, '_tell', lambda store, t, text, **k: told.append((t, text))):
        assert gate.answerer({'store': s, 'task_id': tid, 'cwd': HERE})(call) == {'outcome': 'selected', 'optionId': 'n'}
    assert len(told) == 1 and told[0][0] == tid and way in told[0][1] and 'git push origin master' in told[0][1] and "Taskuary's own answer, not the owner's" in told[0][1]


def test_a_check_of_taskuarys_that_breaks_is_a_no_that_says_so_with_the_way_on():
    """The owner, 2026-12-09: "It says it can't do something but it can". A permission rule that raised, or a wait for his press that raised,
    was refused bare (acp._permit, acp._asked): the adapter said "User refused permission", and the agent told him he had said no. Still a
    no - an error is no yes - but logged, and heard as Taskuary's own: its check failed, why, nothing ran, the way on."""
    s = MemoryStore(); tid = s.create_task({'Title': 'Fix the budget total', 'Kind': 'coding', 'Status': 'open'}, 'owner')
    call = {'toolCall': {'toolCallId': 'c', 'kind': 'execute', 'rawInput': {'command': 'git push origin master'}},
            'options': [{'optionId': 'y', 'kind': 'allow_once'}, {'optionId': 'n', 'kind': 'reject_once'}]}
    def waits(tc, c): c['wait'] = 'a-token'; return gate.HELD, 'held for his press'
    for rule, wait, cause in ((mock.Mock(side_effect=RuntimeError('the rules file\n could not be read')), None, 'the rules file could not be read'),
                              (waits, mock.Mock(side_effect=OSError('the store was locked')), 'the store was locked')):
        told, held, warned = [], {}, []
        with mock.patch.object(gate, 'tool_call', rule), mock.patch.object(gate, '_pressed', wait or gate._pressed), \
             mock.patch.object(gate.logger, 'warning', lambda m, *a, **k: warned.append(str(m))):
            out = gate.answerer({'store': s, 'task_id': tid, 'cwd': HERE, 'sid': 'run1'}, held=held, told=told)(call)
            if wait: assert isinstance(out, acp.Later), 'held: it waits at its call'; out = out.run(lambda: False)
        assert out == {'outcome': 'selected', 'optionId': 'n'}, 'failing closed'
        [said] = [x['words'] for x in told if x['tell']]
        assert said == held['c'] and said.startswith("`git push origin master` was not run - Taskuary's own answer, not the owner's: its check failed "
                                                     f"({cause}); nothing ran; ") and said.endswith('try it again or raise it as a card with propose'), said
        assert any(cause.split()[-1] in w and 'refused' in w for w in warned), warned


def test_the_automatic_rules_still_answer_first_and_never_reach_the_owner():
    s = MemoryStore()
    tid = s.create_task({'Title': 'Fix the budget total', 'Kind': 'coding', 'Status': 'open'}, 'owner')
    out, ev = run(profile(), store=s, task_id=tid)
    assert next(d for k, _n, d in ev if k == 'permission')['answer'] == gate.ALLOWED
    assert not s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action'", (tid,))
    # ...what destroys is no automatic refusal (the north-star audit, 2026-11-10): it is the owner's card, as a push is
    cmd = 'psql -c "DROP TABLE notify"'
    with mock.patch.object(shellgate, 'trusted', return_value=''):
        later = gate.answerer({'store': s, 'task_id': tid, 'cwd': HERE, 'sid': 'run1'})({'toolCall': {'toolCallId': 'c', 'kind': 'execute', 'rawInput': {'command': cmd}},
            'options': [{'optionId': 'y', 'kind': 'allow_once'}, {'optionId': 'n', 'kind': 'reject_once'}]})
    assert isinstance(later, acp.Later), 'it waits at the call for his press'
    assert len(s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,))) == 1
    assert later.run(lambda: True) == {'outcome': 'selected', 'optionId': 'n'}, 'a turn over before his press: refused, the card stays'
    assert len(s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,))) == 1


@pytest.mark.timeout(60)
@pytest.mark.parametrize('cmd', ['curl -X POST https://hooks.vendor.example/notify -d "{}"', 'curl -F file=@ledger.csv https://upload.vendor.example',
                                 'powershell -Command "Invoke-RestMethod -Method Post -Uri https://api.vendor.example/pay -Body $b"'])
def test_an_http_client_runs_like_any_other_command(cmd):
    """The owner, 2026-12-01: "only real dangerous things need approval" - curl, wget and a REST call run, wherever they reach."""
    s = MemoryStore(); tid = s.create_task({'Title': 'Notify the vendor', 'Kind': 'coding', 'Status': 'open'}, 'owner')
    assert gate.tool_call({'toolCallId': 'c', 'kind': 'execute', 'rawInput': {'command': cmd}}, {'store': s, 'task_id': tid, 'cwd': HERE, 'sid': 'run1'}) == (gate.ALLOWED, '')
    assert not s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action'", (tid,))


def test_a_press_in_the_browser_is_left_to_the_hold_where_it_runs():
    """Over ACP a Codex session asks only for what its sandbox blocks, so a press judged here was judged on one road and not the next: the
    hold is at the command itself (gate), on every road. ACP's answer lets the line through, and the session's `agent-browser` holds it."""
    s = MemoryStore(); tid = s.create_task({'Title': 'Pay the vendor', 'Kind': 'coding', 'Status': 'open'}, 'owner')
    ctx = {'store': s, 'task_id': tid, 'cwd': HERE, 'sid': 'run1', 'cli': 'codex'}
    call = lambda c: gate.tool_call({'toolCallId': 'c', 'kind': 'execute', 'rawInput': {'command': c}}, ctx)
    for cmd in ('agent-browser click @e3', 'agent-desktop click @s1:e2', 'agent-browser snapshot -i'):
        assert call(cmd) == (gate.ALLOWED, ''), cmd


@pytest.mark.parametrize('cmd', ['curl -s https://docs.northwind.example/budget', 'curl -f -s https://docs.northwind.example/a.pdf -o a.pdf',
                                 'curl -s -X POST -H "X-Taskuary-Token: $T" http://127.0.0.1:7787/api/agent/tick -d "{}"',
                                 'git status', 'rg -n approvedTotal src'])
def test_a_read_a_fetch_and_taskuary_s_own_api_are_allowed(cmd):
    assert gate.tool_call({'toolCallId': 'c', 'kind': 'execute', 'rawInput': {'command': cmd}}, {'cwd': HERE})[0] == gate.ALLOWED


def test_taskuary_s_own_tools_are_allowed_and_an_outside_send_tool_is_not():
    s = MemoryStore()
    own = {'toolCallId': 'c', '_meta': {'claudeCode': {'toolName': 'mcp__taskuary__propose_reply'}}, 'rawInput': {'text': 'hi'}}
    assert gate.tool_call(own, {'store': s, 'cli': 'claude'})[0] == gate.ALLOWED
    verdicts = [{'server': 'mail', 'blocked': False, 'error': '', 'tools': [{'name': 'send_email', 'blocked': True}, {'name': 'search', 'blocked': False}]}]
    with mock.patch('taskuary.sendfilter.verdicts', return_value=verdicts):
        send = {'toolCallId': 'c', '_meta': {'claudeCode': {'toolName': 'mcp__mail__send_email'}}}
        look = {'toolCallId': 'c', 'title': 'mcp.mail.search', 'rawInput': {'server': 'mail', 'tool': 'search', 'arguments': {}}}   # codex's spelling
        unknown = {'toolCallId': 'c', '_meta': {'claudeCode': {'toolName': 'mcp__chat__post_message'}}}
        assert gate.tool_call(send, {'store': s, 'cli': 'claude'})[0] == gate.REFUSED
        assert gate.tool_call(look, {'store': s, 'cli': 'codex'})[0] == gate.ALLOWED
        assert gate.tool_call(unknown, {'store': s, 'cli': 'claude'})[0] == gate.REFUSED          # fail closed, as the send filter is


def test_a_rule_that_raises_refuses():
    c = acp.ACPClient(FAKE[0], FAKE[1:], timeout=30, permit=lambda p: 1 / 0)
    try:
        c.connect(); c.new_session(HERE)
        _stop, said = c.prompt('go')
    finally: c.close()
    assert 'denied' in said


# ── a run with hands is ACP or nothing, and there is no switch ───────────────────────────────────────────────────────────────
def test_an_agent_that_dies_at_initialize_runs_nothing_and_never_reaches_the_command_line():
    """A run with hands whose agent did not start over ACP used to run the same turn on `claude -p` / `codex exec`, outside ACP's permission
    request. It is tried once more, then said: nothing ran."""
    real_popen = agents.spawn.popen
    def popen(cmd, **kw):
        if '-p' in cmd: raise AssertionError('the command line must never be reached')
        return real_popen(cmd, **kw)
    with mock.patch.object(agents.spawn, 'popen', side_effect=popen):
        with pytest.raises(RuntimeError, match='nothing ran'): run(profile(args=['-p']), env={'FAKE_ACP_FAIL': 'init'}, store=MemoryStore())



@pytest.fixture
def has_node(monkeypatch):
    "A machine with Node.js: the connector, every copy of it, runs on it (agents.node_exe)."
    monkeypatch.setattr(agents, 'node_exe', lambda near='': '/opt/bin/node')

class no_node:
    """A machine with no Node (the browser harness's bare PATH): no npx, no adapter installed, no copy of Taskuary's - and the owner's claude
    there (tests/fake_claude.py), which the command line must never reach."""
    def __enter__(self):
        fake = [sys.executable, str(Path(__file__).parent / 'fake_claude.py')]
        def resolve(c):
            if c == 'npx': raise FileNotFoundError("'npx' not found on PATH - is the CLI installed?")
            return list(fake)
        self.ps = [mock.patch.object(agents, '_resolve_cmd', side_effect=resolve), mock.patch.object(agents.pathcache, 'which', return_value=None),
                   mock.patch.object(agents.acpadapter, 'kept', return_value=''),
                   mock.patch.object(agents.spawn, 'agent', side_effect=AssertionError('the command line must never be reached'))]
        for p in self.ps: p.start()
        return self
    def __exit__(self, *a):
        for p in self.ps: p.stop()


def test_claude_with_no_way_to_launch_its_adapter_waits_on_its_connector_and_warms_nothing_on_the_command_line(tmp_path):
    """No npx on PATH and no adapter installed: the ACP road - a run with hands' only one - cannot start. The general agent's kept conversation
    is not warmed on the argv road, and its turn is an engine that cannot start yet (harness.NotReady, waiting on claude by name) with the
    connector's Install as its press - never "'npx' not found on PATH", never a bare "couldn't start", and nothing tried again in vain."""
    from taskuary import harness
    key = 'general:test-acp-no-npx'
    prof = {'cmd': 'claude', 'args': clis.preset_args('claude'), 'acp_ok': True, 'keep_alive': key, 'cwd': str(tmp_path)}
    s = MemoryStore()
    try:
        with no_node(), agents.run_context(s, None), mock.patch.object(agents, 'run_acp', wraps=agents.run_acp) as tried:
            assert agents._acp_road(prof)
            assert agents.warm_cli(prof, store=s) is False and not clipool.is_live(key)
            with pytest.raises(harness.NotReady) as e:
                agents.run_cli(prof, 'The owner says: compare them on price.', lambda *a, **k: None, store=s)
            assert tried.call_count == 1, 'a connector that is not here is not tried again'
        assert e.value.cid == 'claude' and e.value.fix['label'] == 'Install the connector' and 'Node.js' in str(e.value)
        assert "couldn't start" not in str(e.value) and 'npx' not in str(e.value)
    finally: clipool.close(key)


def test_a_task_whose_agent_has_no_connector_queues_its_start_with_the_install_lit_and_starts_once_it_is_installed(tmp_path):
    """No Node here: the general task's turn and the coding task's start each wait in the start queue (general.queue_retry) on that CLI - the
    row says why in one line and lights the connector's Install (general.waits_fix) - never a failure line; the connector installed (its card's
    press, cliinstall.ON_DONE) makes both due at once. Invented people throughout."""
    from datetime import datetime
    from taskuary import cliinstall, funnel, general, harness, server, taskstate, terminal
    from taskuary.testing import Factory
    s = MemoryStore(); fx = Factory(s)
    tid = fx.task(title='Compare the quotes Gail Moreno sent', kind='general', status='in_progress')
    def claude(system, user, **kw):
        with agents.run_context(s, tid):
            return agents.run_cli({'cmd': 'claude', 'args': clis.preset_args('claude'), 'acp_ok': True, 'cwd': str(tmp_path)}, user, lambda *a, **k: None, store=s)
    with mock.patch.object(general, '_selected', return_value=('cli:claude', 'Claude', '')):
        sess = general.GeneralSession(s, tid)
    terminal.SESSIONS[sess.sid] = sess
    try:
        with no_node(), mock.patch.object(general.llm_mod, 'build_llm', return_value=claude), mock.patch('taskuary.blackboard.drain_later'), \
             pytest.raises(harness.NotReady):
            sess.send_prompt('compare them on price')
        until(lambda: not sess.alive, 2)
    finally: terminal.SESSIONS.pop(sess.sid, None)
    q = s.get_dispatch(tid)
    assert q and q['State'] == 'retrying' and general.waits_on(q) == 'claude' and taskstate.retrying(s, tid), 'its start waits in the queue'
    line = funnel.agent_story(s, tid)['line']
    assert 'Node.js' in line and 'trying again at' in line and "couldn't start" not in line.lower(), line
    with no_node(): fix = server._queued_info(q)['fix']
    assert fix['label'] == 'Install the connector' and fix['href'] == '#cli-agents', 'the row lights the Install'

    # ...a coding task's start, on its only road, waits the same way (terminal.open_session -> start_on_task)
    cid = fx.task(title='Fix the export Erin Blake reported', kind='coding', status='in_progress')
    s.upsert_agent('coding', 'coding', 'cli', json.dumps({'cmd': 'claude'}))
    with no_node(), mock.patch('taskuary.blackboard.drain_later'), mock.patch('taskuary.acpcoding.wanted', return_value=True), \
         pytest.raises(RuntimeError) as e:
        terminal.start_on_task(s, cid, 'coding', None, 'fix the export', 'owner', str(tmp_path))
    assert isinstance(next(x for x in general._chain(e.value) if isinstance(x, harness.NotReady)), agents.AdapterMissing)
    q = s.get_dispatch(cid)
    assert q and q['State'] == 'retrying' and general.waits_on(q) == 'claude', 'the coding start is queued, not failed'
    with no_node(): assert server._queued_info(q)['fix']['label'] == 'Install the connector'
    assert server._not_started(e.value).status_code == 202, 'the door answers queued, never refused'

    # ...his press on the card installs the connector: what waited on claude is due now
    with mock.patch('taskuary.blackboard.drain_later'), mock.patch.object(cliinstall, 'ON_DONE', [lambda n: harness.ready_again(s, n)]):
        cliinstall._set('done', 'claude', 'Agent connector installed', verb='connector')
    cliinstall.reset()
    stamp = datetime.now().isoformat(sep=' ', timespec='seconds')
    assert s.get_dispatch(tid)['NextAt'] <= stamp and s.get_dispatch(cid)['NextAt'] <= stamp


def test_there_is_no_switch_and_an_old_homes_saved_off_is_not_read():
    "An agent's steps are asked for before they run, always: a home that saved the old switch off still takes the ACP road."
    from taskuary import settings_schema
    from taskuary.store import DEFAULT_SETTINGS
    assert 'acp_cli' not in DEFAULT_SETTINGS and 'acp_cli' not in settings_schema.knobs()
    s = MemoryStore(); s.set_setting('acp_cli', '0', 'owner')
    with mock.patch.object(agents, 'run_acp', return_value=('ok', 'sid', None)) as acp, \
         mock.patch.object(agents.spawn, 'popen', side_effect=AssertionError('the command line must never be reached')):
        run(profile(args=['-p']), store=s)
    assert acp.called


# ── gears, resume, a kept connection ──────────────────────────────────────────────────────────────────────────────────────
def test_the_run_s_model_and_effort_are_set_as_session_options_and_a_missing_one_is_said():
    """The adapters list their models and efforts as config options (claude: opus, sonnet...; codex: gpt-6.1-sol...) - set there, not
    as a --model flag the adapter has no use for. One the agent has nothing near is said in plain words, never sent to fail the session."""
    for pick, said, note in (('sonnet@low', 'model=sonnet effort=low', None),
                             ('gpt-9@low', None, 'Cannot select gpt-9')):
        ev, c = [], acp.ACPClient(FAKE[0], FAKE[1:], timeout=30)
        try:
            c.connect(); c.new_session(HERE)
            if note:
                with pytest.raises(acp.ACPAgentError, match=note):
                    agents._acp_gears(c, {'model': pick}, 'claude', lambda *args: ev.append(args))
                assert note in ev[0][2]
                continue
            agents._acp_gears(c, {'model': pick}, 'claude', lambda k, n, d=None: ev.append((k, n, d)))
            _stop, out = c.prompt('go')
        finally: c.close()
        assert said in out
        assert not ev


def test_resume_takes_session_resume_where_offered_and_a_replay_is_never_traced_as_this_turn():
    for env in ({'FAKE_ACP_RESUME': '1'}, {}):
        ev = []
        with mock.patch.object(agents, '_resolve_cmd', return_value=[FAKE[0]]):
            out = agents.run_cli(profile(), 'carry on', lambda k, n, d=None: ev.append((k, n, d)), resume='sess_fake_1', extra_env=env)
        assert out[1] == 'sess_fake_1'
        assert not any('old.txt' in json.dumps(d, default=str) or 'replayed' in str(d) for _k, _n, d in ev), env


def test_a_kept_conversation_holds_its_connection_between_turns():
    key = 'general:test-acp-keep'
    try:
        out1, _ = run(profile(keep_alive=key))
        with mock.patch.object(agents, '_resolve_cmd', return_value=[FAKE[0]]):
            out2 = agents.run_cli(profile(keep_alive=key), 'and again', lambda *a: None, resume=out1[1])
        assert 'turn=1' in out1[0] and 'turn=2' in out2[0]                     # the same process answered both
        assert clipool.is_live(key)
        assert clipool.close(key) == 1 and not clipool.is_live(key)            # New chat closes it like a claude process
    finally: clipool.close(key)


def test_what_a_kept_agent_asks_after_its_turn_is_judged_by_the_same_gate_and_drawn():
    """Codex goes on with a goal after its prompt was answered: with the turn's gate and reader taken off, its push was allowed unasked."""
    s, key = MemoryStore(), 'general:test-acp-late'
    tid = s.create_task({'Title': 'Ship the budget fix', 'Kind': 'general', 'Status': 'open'}, 'owner')
    try:
        _, ev = run(profile(keep_alive=key), store=s, task_id=tid)
        c = clipool._POOL[key].client
        ask = lambda cmd: c._permit({'toolCall': {'toolCallId': 'late', 'kind': 'execute', 'title': cmd, 'rawInput': {'command': cmd}},
                                     'options': [{'optionId': 'no', 'kind': 'reject_once'}, {'optionId': 'yes', 'kind': 'allow_once'}]})
        with mock.patch.object(shellgate, 'trusted', return_value=''):
            assert isinstance(ask('git push origin main'), acp.Later), 'held for his press'
        c._notified({'method': 'session/update', 'params': {'update': {'sessionUpdate': 'tool_call', 'toolCallId': 'l2', 'title': 'read on', 'kind': 'read', 'status': 'completed'}}})
        assert any(k == 'tool_call' and (d or {}).get('tool_call_id') == 'l2' for k, _n, d in ev)
    finally: clipool.close(key)


def test_a_permission_with_no_rule_set_is_refused():
    c = acp.ACPClient(FAKE[0], FAKE[1:], timeout=30)
    try: c.connect(); c.new_session(HERE); _stop, said = c.prompt('go')
    finally: c.close()
    assert 'denied' in said


def test_a_cli_that_takes_no_model_on_its_command_line_is_given_it_as_its_sessions_option():
    "OpenCode and Kimi: his pick and the Hard-work model were on the record while the agent ran its default."
    from taskuary import clis
    with mock.patch.object(clis, 'row', return_value={'acp_model_arg': ''}): out, _ = run(profile(model='sonnet'))
    assert 'model=sonnet' in out[0]


def test_a_stop_ends_its_own_turn_and_never_the_one_that_begins_after_it(monkeypatch):
    """The recorded stop, 2026-11-11: he stopped a turn with two lines waiting. Their turn began at once on the same kept conversation, and the
    stop's backstop closed it two seconds after the press - "died mid-turn", nothing drawn, his lines unanswered. Read by states, never the
    clock: the backstop's grace is long enough for the slowest runner, and the backstop itself is seen to have let go."""
    import threading
    monkeypatch.setattr(agents, 'STOP_GRACE', 60)
    key, said, heard, real = 'general:test-acp-stop', {}, threading.Event(), agents.ACPSteps.__call__
    def steps(self, u): real(self, u); heard.set()                             # the turn's first update: its prompt is at the agent
    monkeypatch.setattr(agents.ACPSteps, '__call__', steps)
    trace = lambda *a: None
    def turn(n, stop, resume=None):
        with mock.patch.object(agents, '_resolve_cmd', return_value=[FAKE[0]]):
            try: said[n] = agents.run_cli(profile(keep_alive=key), f'turn {n}', trace, extra_env={'FAKE_ACP_HANG': '1'}, cancel=stop, resume=resume)
            except Exception as e: said[n] = e
    others = {t for t in threading.enumerate() if t.name == 'acp-stop-backstop'}       # ...an earlier test's, still waiting on a stop never pressed
    backstops = lambda: [t for t in threading.enumerate() if t.name == 'acp-stop-backstop' and t not in others]
    try:
        s1, s2 = threading.Event(), threading.Event()
        a = threading.Thread(target=turn, args=(1, s1)); a.start()
        assert heard.wait(60), 'the first turn began'
        s1.set(); a.join(60)                                                   # his stop: the turn honours it and ends
        assert isinstance(said[1], clipool.Cancelled) and said[1].session_id, said     # ...as every road says a stop, its conversation named
        for t in backstops(): t.join(10)
        assert not backstops(), 'the stopped turn is over: its backstop let go at once'
        b = threading.Thread(target=turn, args=(2, s2, said[1].session_id), daemon=True); b.start(); b.join(60)
        c = threading.Thread(target=turn, args=(3, s2, said[1].session_id), daemon=True); c.start(); c.join(60)
        assert 'turn=2' in str(said[2]) and 'turn=3' in str(said[3]), (said.get(2), said.get(3))    # ...both on that one conversation
        assert clipool.is_live(key)
    finally: s1.set(); s2.set(); clipool.close(key)



def test_a_failed_turns_late_close_never_kills_the_next_session_of_its_task():
    """CI, 2026-12-11 (macOS, codex, Continue): a failed turn ends its session a tenth of a second on (general._end_soon). In that tenth the
    task's next session came up on the same kept key - his Continue - and the late close closed the KEY, killing the new conversation 30 ms into
    its turn ("died mid-turn - exit code -9"), his words never reaching the agent. A session closes its own conversation, never its successor's;
    with no successor its conversation still goes. Read by states, not the clock: the late close is called by hand."""
    from taskuary import general, terminal
    s = MemoryStore(); tid = s.create_task({'Title': 'Check the vendor totals for Erin Blake', 'Kind': 'general', 'Status': 'open'}, 'owner')
    key, closed = f'general:{tid}', []
    conv = SimpleNamespace(alive=lambda: True, close=lambda: closed.append(1), sid='sess_next')
    with mock.patch.object(general, '_selected', return_value=('cli:codex', 'Codex', '')):
        old, nxt = general.GeneralSession(s, tid), general.GeneralSession(s, tid)
    with mock.patch.dict(terminal.SESSIONS, {nxt.sid: nxt}), mock.patch.dict(clipool._POOL, {key: conv}):
        old.close(learn=False, report=False)                                   # ...the late close, its successor already up on the key
        assert clipool.is_live(key) and not closed, "the next session's conversation was killed by the one before it"
        nxt.close(learn=False, report=False)                                   # ...and with none after it, a session's close takes its own
        assert not clipool.is_live(key) and closed == [1]


# ── how claude and codex launch ───────────────────────────────────────────────────────────────────────────────────────────
def test_claude_and_codex_launch_through_their_pinned_adapter_driving_the_owner_s_own_binary(has_node):
    for name, pkg in (('claude', 'claude-agent-acp@'), ('codex', 'codex-acp@')):
        with mock.patch.object(agents, '_resolve_cmd', side_effect=lambda c: ['npx'] if c == 'npx' else [f'/opt/bin/{c}']), \
             mock.patch.object(agents.pathcache, 'which', return_value=None):
            l = agents.acp_launch({'cmd': name, 'args': clis.preset_args(name)})
        assert l['cmd'][:2] == ['npx', '-y'] and pkg in l['cmd'][2] and l['cmd'][2].split('@')[-1][0].isdigit()   # pinned
        assert f'/opt/bin/{name}' in l['env'].values() and l['mode'] == clis.ADAPTERS[name]['mode']
    with mock.patch.object(agents.pathcache, 'which', return_value='/usr/local/bin/claude-agent-acp'), \
         mock.patch.object(agents, '_resolve_cmd', return_value=['/opt/bin/claude']), \
         mock.patch.object(agents.acpadapter, 'runs_pinned', return_value=True):
        assert agents.acp_launch({'cmd': 'claude', 'args': []})['cmd'] == ['/usr/local/bin/claude-agent-acp']          # installed: no npx


def test_claude_s_argv_reaches_the_adapter_as_sdk_options(tmp_path):
    sysp = tmp_path / 'system.md'; sysp.write_text('You are Alex Doyle\'s agent.', encoding='utf-8')
    args = clis.preset_args('claude') + ['--mcp-config', '/h/agent-tools/TQ-7.mcp.json', '--disallowedTools', 'mcp__mail__send_email,mcp__chat',
                                         '--append-system-prompt-file', str(sysp), '--settings', '/h/hold.json', '--add-dir', '/h/out']
    o = agents.claude_acp_options(args)
    assert o['disallowedTools'] == ['mcp__mail__send_email', 'mcp__chat']
    assert o['systemPrompt'] == {'type': 'preset', 'preset': 'claude_code', 'append': "You are Alex Doyle's agent."}
    assert o['extraArgs'] == {'mcp-config': '/h/agent-tools/TQ-7.mcp.json'} and o['settings'] == '/h/hold.json'
    assert o['additionalDirectories'] == ['/h/out']
    assert not any(k in json.dumps(o) for k in ('dangerously', 'stream-json', '"-p"'))      # the protocol's own, never passed on
    # ...and WHAT STANDS AFTER A FLAG WITH NO VALUE STILL REACHES IT (found on the real CLI, 2026-11-12): a chat agent's argv ends
    # `--setting-sources project,local --strict-mcp-config --settings <its file>` (llm.make_cli_llm), and everything after the bare flag was
    # dropped - its session ran with no hook of Taskuary's (a held step reached the model only as "User refused permission") and read the
    # owner's own CLAUDE.md, which that file excludes
    o = agents.claude_acp_options(['-p', '--setting-sources', 'project,local', '--strict-mcp-config', '--settings', '/h/general-7.json', '--add-dir', '/h/out'])
    assert o == {'settingSources': ['project', 'local'], 'extraArgs': {'strict-mcp-config': None}, 'settings': '/h/general-7.json', 'additionalDirectories': ['/h/out'],
                 'promptSuggestions': False}
    # ...and NO PREDICTED NEXT PROMPT: the adapter's default is one more model call after every turn, for gray text nothing here draws
    assert agents.claude_acp_options([])['promptSuggestions'] is False


def test_codex_s_config_flags_become_its_session_config():
    args = clis.preset_args('codex') + ['-c', 'mcp_servers.taskuary.url="http://127.0.0.1:7787/api/mcp?task=7"',
                                        '-c', 'mcp_servers.taskuary.env_http_headers={"X-Taskuary-Token"="TASKUARY_TOKEN"}',
                                        '-c', 'mcp_servers.mail.disabled_tools=["send_email"]', '--sandbox', 'read-only']
    cfg = agents.codex_acp_config(args)
    assert cfg == {'mcp_servers.taskuary.url': 'http://127.0.0.1:7787/api/mcp?task=7',
                   'mcp_servers.taskuary.env_http_headers': {'X-Taskuary-Token': 'TASKUARY_TOKEN'},
                   'mcp_servers.mail.disabled_tools': ['send_email']}


def test_codex_waits_for_taskuarys_tools_before_its_first_question():
    """Codex 0.170 leaves out of its model's first request a tool server that has not answered yet: an agent started in a busy minute said it had
    no browser and no way to post. Ours is required, on a task's session, over ACP and a stranger's alike; a vendor's own server beside it is not."""
    from taskuary import agenttools
    cfg = agents.codex_acp_config(agenttools.codex_args(7, ['notion_mcp']))
    assert cfg['mcp_servers.taskuary.required'] is True and cfg['mcp_servers.taskuary.startup_timeout_sec'] == 60, cfg
    assert not any(k.endswith('.required') for k in cfg if '.taskuary.' not in k), 'one vendor server down never stops a start'
    assert 'mcp_servers.taskuary.required=true' in agenttools.card_argv('codex', 7, [])


def test_taskuarys_own_tools_never_raise_codexs_approval_prompt():
    """A Codex chat, 2026-12-02: its session logged 'Allow the taskuary MCP server to run tool "end_turn"?' before the call - Codex's own MCP
    approval, put through the ACP permission road for a tool of ours that only ends the turn. Taskuary's own server is trusted at launch (the
    key and its values as Codex 0.170 parses them: auto | prompt | writes | approve); a write of ours is still only ever its card."""
    from taskuary import agenttools
    cfg = agents.codex_acp_config(agenttools.codex_args(7))
    assert cfg[f'mcp_servers.{agenttools.SERVER}.default_tools_approval_mode'] == 'approve', cfg


# ── a CLI whose reads no command line can keep works only on the held road (the owner, 2026-11-16) ────────────────────────────
# Codex quick work - a look with no hands, on `codex exec` - listed the owner's Documents folder and nobody was asked: even its read-only
# sandbox reads the whole disk, and its only way to act alone was --dangerously-bypass-approvals-and-sandbox
@pytest.mark.parametrize('how', [dict(research=True), dict(cli_tools=True)])
def test_codex_quick_and_full_work_on_a_task_go_held_and_claude_s_look_keeps_its_confined_road(how):
    from taskuary import llm
    s = MemoryStore()
    tid = s.create_task({'Title': 'List my Documents folder', 'Kind': 'general', 'Source': 'manual', 'OriginBase': 'owner'}, 'owner')
    seen = {}
    for name in ('codex', 'claude'):
        s.upsert_agent(name, 'general', 'cli', json.dumps({'cmd': name}))
        brain = llm.make_cli_llm(s, name, task_id=tid, keep=f'general:{tid}', **how)
        with mock.patch.object(agents, 'run_cli', side_effect=lambda prof, *a, **k: (seen.update({prof['cmd']: prof}), ('ok', 'sid', None))[1]):
            brain('sys', 'list my Documents folder')
    assert agents._acp_road(seen['codex'])
    assert '--dangerously-bypass-approvals-and-sandbox' not in clis.preset_args('codex')
    assert agents._acp_road(seen['claude']) == ('cli_tools' in how)               # its look is kept by its own read-only flags


# ── a conversation the CLI no longer has (agents.Gone): the turn is said again to a fresh one, never the CLI's error ─────────────────────────
GONE_ENV = {'FAKE_ACP_RESUME': '1', 'FAKE_ACP_GONE': '1'}

def test_a_resume_the_agent_refuses_is_gone_and_the_fresh_conversation_it_opened_takes_the_whole_turn():
    """The owner's chat after a restart, 2026-11-16: its saved conversation was gone from the CLI. The resume used to fail over to the command
    line, which resumed the same dead id and printed "No conversation found with session ID" into the steps. Now the ACP road says Gone, and
    the turn said again (with no id) runs on the fresh conversation that was opened for it - one start, no fallback, no CLI error anywhere."""
    key, ev = 'general:test-acp-gone', []
    trace = lambda k, n, d=None: ev.append((k, n, d))
    try:
        with mock.patch.object(agents, '_resolve_cmd', return_value=[FAKE[0]]):
            with pytest.raises(agents.Gone): agents.run_cli(profile(keep_alive=key), 'and the totals?', trace, resume='sess_gone_1', extra_env=GONE_ENV)
            conv = clipool._POOL[key]
            said, sid, _ = agents.run_cli(profile(keep_alive=key), 'the whole conversation, then: and the totals?', trace, extra_env=GONE_ENV)
        assert clipool._POOL[key] is conv and sid == conv.sid                 # the conversation opened for it, not a second start
        assert 'heard: the whole conversation' in said and 'turn=1' in said and 'resumed=' not in said
        assert not any(agents.gone(str(d)) or 'did not start' in str(d) for _k, _n, d in ev), ev
    finally: clipool.close(key)


def test_a_conversation_gone_at_the_prompt_is_gone_on_the_chat_road_too_never_stopped_mid_turn():
    """The owner's live app, 2026-12-15 (Codex, a chat task): the saved thread reopened, then his line was answered "thread not found". The coding
    road said it Gone; the chat road read it without its id - "the agent stopped in the middle of its turn", and nothing ran. Every road: Gone."""
    key = 'general:test-acp-gone-prompt'
    try:
        with mock.patch.object(agents, '_resolve_cmd', return_value=[FAKE[0]]), pytest.raises(agents.Gone) as got:
            agents.run_cli(profile(keep_alive=key), 'run it once and schedule it', lambda *a: None, resume='sess_gone_3',
                           extra_env={'FAKE_ACP_RESUME': '1', 'FAKE_ACP_GONE': 'prompt'})
        assert not general._unfinished(got.value), 'a gone conversation is not a turn cut part-way: its turn goes to a fresh one'
    finally: clipool.close(key)


def test_a_gone_resume_on_a_one_shot_acp_run_is_gone_too_never_the_command_line():
    ev = []
    with mock.patch.object(agents, '_resolve_cmd', return_value=[FAKE[0]]), pytest.raises(agents.Gone):
        agents.run_cli(profile(), 'carry on', lambda k, n, d=None: ev.append((k, n, d)), resume='sess_gone_2', extra_env=GONE_ENV)
    assert not any('did not start' in str(d) for _k, _n, d in ev)


@pytest.mark.parametrize('keep', ['', 'general:test-argv-gone'])
def test_the_command_line_says_gone_for_claude_s_own_no_conversation_found(monkeypatch, keep):
    """The same refusal on the argv road, as claude 2.1.326 gives it - with -p on its own (a one-shot) and on a kept stream-json process: the
    line on stderr, a result of error_during_execution with the line in `errors`. Gone, never "claude exit 1: ..." or "error_during_execution"."""
    monkeypatch.setattr(clis, 'ADAPTERS', {}); monkeypatch.setenv('FAKE_CLAUDE_GONE', '1'); monkeypatch.setenv('FAKE_CLAUDE_SPAWN', '0')
    fake = [sys.executable, str(Path(HERE) / 'fake_claude.py')]
    args = ['-p', '--output-format', 'stream-json', '--verbose'] + (['--input-format', 'stream-json'] if keep else [])
    try:
        with mock.patch.object(agents, '_resolve_cmd', return_value=fake), pytest.raises(agents.Gone):
            agents.run_cli({'cmd': 'claude', 'args': args, 'cwd': HERE, **({'keep_alive': keep} if keep else {})}, 'carry on', lambda *a: None,
                           resume='3f1c2b9a-0000-4000-8000-00000000000a')
    finally: clipool.close(keep) if keep else None


def test_a_stop_pressed_before_the_turn_took_its_conversation_still_stops_it(monkeypatch):
    """The stop's backstop looked for the turn's lock, and a stop that landed before the turn took it found none and let go: the turn was
    prompted anyway and ran on, unstopped, until its time ran out. And a stop already pressed when the turn takes its conversation never sends
    the prompt at all: sent, then cancelled, a quick agent did the work he had stopped."""
    stop, got, asked, real = threading.Event(), {}, [], acp.ACPClient.prompt
    monkeypatch.setattr(acp.ACPClient, 'prompt', lambda self, text, sent=None: (asked.append(text), real(self, text, sent=sent))[1])
    stop.set()                                                                   # pressed while the turn was still being started
    def turn():
        try: got['out'] = agents.run_cli(profile(), 'go', lambda *a: None, extra_env={'FAKE_ACP_HANG': '1'}, cancel=stop)
        except Exception as e: got['out'] = e
    with mock.patch.object(agents, '_resolve_cmd', return_value=[FAKE[0]]):
        t = threading.Thread(target=turn, daemon=True); t.start(); t.join(30)
    assert isinstance(got.get('out'), clipool.Cancelled) and got['out'].session_id, got or 'the turn ran on, unstopped'
    assert asked == [], 'the stopped turn was never sent to the agent'


# ── ONE CONTRACT ACROSS ROADS: a stopped turn, an early end, a death (the parity matrix, workstream 6) ─────────────────────────────
@pytest.mark.parametrize('stop', ['refusal', 'max_tokens', 'max_turn_requests', 'other'])
def test_a_turn_that_ends_early_with_nothing_said_fails_as_the_kept_road_reads_its_error_result(stop, tmp_path):
    """An adapter that stopped for a refusal or a limit before saying a word came back as a finished turn with an empty reply. The kept claude
    road raises its CLI's error result; ACP goes the same way (agents.raise_failure)."""
    rules = tmp_path / 'r.json'; rules.write_text(json.dumps([{'when': '.', 'silent': True}]))
    with pytest.raises(clipool.PartWay) as e:
        run(profile(), 'go', env={'FAKE_ACP_SCRIPT': str(rules), 'FAKE_ACP_STOP': stop})
    # ...said once, plainly, with the way on: no agent's name, no stop code (those are the log's) - and an unknown reason claims no limit
    kind = {'refusal': 'refusal', 'max_tokens': 'limit', 'max_turn_requests': 'limit'}.get(stop, 'other')
    assert str(e.value) == clipool.ENDED_EARLY[kind] and stop not in str(e.value) and 'claude' not in str(e.value).lower()
    assert e.value.session_id, 'its conversation goes with it'


@pytest.mark.parametrize('stop', ['max_tokens', 'refusal'])
def test_a_turn_that_says_words_then_hits_a_limit_or_a_refusal_ended_part_way_its_words_kept(stop, tmp_path):
    """An adapter that said half an answer and then stopped at max_tokens came back as the turn's answer, filed done ("agent done"), where the
    kept claude road files the same shape - words, then its error_max_turns - as a turn that ended part-way, its words kept. One way on both."""
    rules = tmp_path / 'r.json'; rules.write_text(json.dumps([{'when': '.', 'first': 'Half of it.'}]))
    ev = []
    with pytest.raises(clipool.PartWay) as e, mock.patch.object(agents, '_resolve_cmd', return_value=[FAKE[0]]):
        agents.run_cli(profile(), 'go', lambda k, n, d=None: ev.append((k, n, d)), extra_env={'FAKE_ACP_SCRIPT': str(rules), 'FAKE_ACP_STOP': stop})
    assert str(e.value) == clipool.ended_early(stop) and e.value.session_id
    assert any(k == 'progress' and 'Half of it.' in str(d) for k, n, d in ev), 'its words stay in its steps'

    # ...and a turn that ended for any other reason after words is still its answer
    out, ev = run(profile(), 'go', env={'FAKE_ACP_SCRIPT': str(rules), 'FAKE_ACP_STOP': 'budget_gone'})
    assert out[0] == 'Half of it.'


def test_an_answer_its_provider_cut_at_a_length_limit_is_no_answer_though_the_harness_says_a_plain_end(tmp_path):
    """The loop audit, 2026-12-27: OpenCode ends its turn `end_turn` at the model's finish_reason `length`, so half a sentence was filed as the
    answer. The provider's own word is on the relay's record of the turn's last call - a title's, or another conversation's, is not its end."""
    from taskuary import relay
    c = acp.ACPClient(FAKE[0], FAKE[1:], timeout=30, permit=lambda p: acp.pick(p.get('options'), True))
    s = mock.Mock(); s.get_setting.return_value = ''
    def call(sid, body, turn=True):
        got = relay._heard(s, 1, 'POST', 'chat/completions', 'neon', 200, sid=sid, turn=turn)
        list(relay.metered(s, 1, 'neon', iter([body]), got, price=False))
    cut, whole = b'data: {"choices":[{"finish_reason":"length"}]}\n\n', b'data: {"choices":[{"finish_reason":"stop"}]}\n\n'
    try:
        c.connect(); c.new_session(str(tmp_path)); sid = c.session_id
        def turn(*calls): return c.prompt('do the thing', sent=lambda: [call(*x) for x in calls])
        assert turn((sid, cut), (sid, whole))[0] == 'end_turn', 'cut once and gone on from: the last call is the end'
        assert turn((sid, whole), (sid, cut, False), ('another', cut))[0] == 'end_turn'
        with pytest.raises(acp.CutShort) as e: turn((sid, whole), (sid, cut))
        assert str(e.value) == clipool.ended_early('max_tokens')
    finally: c.close()


def test_a_turn_with_nothing_said_and_nothing_called_is_no_finished_turn(tmp_path):
    rules = tmp_path / 'r.json'; rules.write_text(json.dumps([{'when': '.', 'silent': True}]))
    with pytest.raises(clipool.PartWay): run(profile(), 'go', env={'FAKE_ACP_SCRIPT': str(rules)})


def test_an_adapter_that_answers_its_turn_with_its_servers_death_died_mid_turn(tmp_path):
    """Walk 16: a Codex adapter outlived its app-server and answered the prompt with an error carrying that server's stderr; the rail said its
    first line - a deprecation warning - as the cause. The same death as the adapter's own: MID_TURN, its conversation kept for the try."""
    msg = ('The Codex app-server exited with code 4294967295. The agent starts it again on the next request. 2026-11-24T10:37:48Z ERROR '
           'codex_app_server: `[features].multi_agent` is deprecated.')
    rules = tmp_path / 'r.json'; rules.write_text(json.dumps([{'when': '.', 'error': msg}]))
    with pytest.raises(clipool.PartWay) as e:
        run(profile(), 'go', env={'FAKE_ACP_SCRIPT': str(rules)})
    assert str(e.value) == clipool.MID_TURN and e.value.session_id


# ── ONE FAILURE ROAD: a usage limit reads the same whatever the AI and the road (the design round, 2026-11-18) ──────────────────────
def test_a_usage_limit_over_acp_is_the_limit_every_road_raises():
    """Over ACP the adapter says its limit in words, and the chat's road raised them raw - never RateLimited, so the router went on handing
    the spent AI the next call. Read by agents.failure_of, as the one-shot and kept roads read theirs."""
    with pytest.raises(agents.RateLimited) as e:
        run(profile(), 'go', env={'FAKE_ACP_FAIL': 'quota'})
    assert str(e.value) == "You've hit your 5-hour limit · resets 12:10pm (America/New_York)"
    # ...and it keeps the conversation it was on (the HIPAA walk, 2026-11-21): a 429's try again opened a fresh Codex thread and did the work twice
    from taskuary import general
    assert general._unfinished(e.value).session_id == 'sess_fake_1'


@pytest.mark.parametrize('said', ["You've hit your usage limit. Upgrade to Pro or try again at 3:05 PM.", 'Not logged in · Please run /login'])
def test_every_road_reads_a_failure_by_one_function(said):
    "A limit and a sign-out, said in words by any CLI, are the same exception on the one-shot road, the kept road and ACP."
    f = agents.failure_of('codex', said, 'codex')
    assert isinstance(f, agents.RateLimited) if 'limit' in said else 'sign' in str(f).lower() or 'log' in str(f).lower()
    with pytest.raises(type(f)): agents.raise_failure('codex', said, 'codex')


# ── A CONNECTOR KEPT READY (the speed round, 2026-11-20; his log, 2026-12-09: a start's spawn 30-430 s inside the wall, the computer busy) ──
SESSION_ENV = ('claudeCode', 'options', 'env')
def _pooled(tmp_path, monkeypatch, **launch):
    "A launch whose adapter takes a session's environment with the session, its starts counted by the thread that made them -> (launch, base, log, starts, open)."
    from taskuary import sandbox, spawn
    log, starts, real = tmp_path / 'acp.jsonl', [], spawn.agent
    monkeypatch.setenv('FAKE_ACP_LOG', str(log))
    monkeypatch.setattr(spawn, 'agent', lambda *a, **k: starts.append(threading.current_thread().name) or real(*a, **k))
    launch = {'cmd': FAKE, 'env': {}, 'mode': '', 'meta': {'claudeCode': {'options': {'promptSuggestions': False}}}, 'adapter': 'claude-agent-acp@0',
              'session_env': SESSION_ENV, **launch}
    base = {**os.environ}
    open_for = lambda tid, base=base: agents._acp_open('claude', launch, str(tmp_path), {**base, 'TQ_TASK': str(tid)}, None, 60, lambda *a: None, base=base)
    return launch, base, log, starts, open_for
def _kept() -> list: return [c.p.pid for c in clipool._SPARES.values() if c.alive()]
MINE = threading.current_thread().name


def test_an_agent_s_turn_on_the_connector_the_warm_up_left_has_no_time_limit_as_on_one_it_starts_itself(tmp_path, monkeypatch):
    """The first Claude task after a launch read "It stopped without saying why" two minutes into its reading (his app, 2026-12-17): it had
    taken the connector the warm-up left, which kept the warm-up's 120 s for every answer, where an agent's start asks for no limit
    (the owner, 2026-11-04: "we can't have timeout as it's an active agent")."""
    launch, base, log, starts, open_for = _pooled(tmp_path, monkeypatch)
    opened = lambda: agents._acp_open('claude', launch, str(tmp_path), {**base, 'TQ_TASK': '1'}, None, None, lambda *a: None, base=base)
    own = opened()                                                     # ...none kept: its own process
    try: assert own.timeout is None
    finally: own.close()
    for c in until(lambda: list(clipool._SPARES.values()), 10): c.close()     # ...the one it started behind itself is not this test's
    clipool._SPARES.clear()
    agents._acp_ready(launch['cmd'], base, 120)                        # ...as the launch does (prime_adapters)
    first, = until(_kept, 10)
    kept = opened()
    try: assert kept.p.pid == first and kept.timeout is None
    finally: kept.close()


def test_a_task_s_start_takes_the_connector_kept_ready_and_starts_none_of_its_own_and_the_next_is_started_behind_it(tmp_path, monkeypatch):
    """Every start paid its adapter's whole start - a process as the agents' user, the wall looked at, the adapter's initialize - before its
    session began. One is kept started and initialised: a start takes it and only opens its session, and each task's own part rides with it."""
    from taskuary import sandbox
    launch, base, log, starts, open_for = _pooled(tmp_path, monkeypatch)
    asked = []
    monkeypatch.setattr(sandbox, 'on', lambda: True); monkeypatch.setattr(sandbox, 'stands', lambda: asked.append(1))
    sandbox.agent_home().mkdir(parents=True, exist_ok=True)
    agents._acp_ready(launch['cmd'], base, 60)                         # ...as the launch does (prime_adapters)
    first, = until(_kept, 10)
    real, inits = acp.ACPClient.connect, []
    with mock.patch.object(acp.ACPClient, 'connect', lambda c: inits.append(threading.current_thread().name) or real(c)):
        a = open_for(1)
        try:
            assert a.p.pid == first and MINE not in starts                    # ...task 1 on the one kept ready: no process of its own
            second, = until(_kept, 10)                                     # ...the pool refilled behind it, by itself
            b = open_for(2)
            try:
                assert b.p.pid == second != first and MINE not in starts and len(starts) >= 2
                assert until(_kept, 10) and not {first, second} & set(_kept())      # ...and a third up for the next
            finally: b.close()
        finally: a.close()
    rows = [json.loads(l) for l in log.read_text().splitlines()]
    assert [r['env'] for r in rows] == [{'TQ_TASK': '1'}, {'TQ_TASK': '2'}]      # ...each task's own part rides with its session
    assert all(r['proc'] == {} for r in rows)                                       # ...never in the adapter's own process
    assert MINE not in inits          # ...initialised once, as it was started
    assert len(asked) == 2            # ...and each was asked of the wall what a start is, as it was handed its task (sandbox.stands)


def test_a_connector_kept_ready_for_another_launch_or_behind_another_wall_is_not_this_start_s(tmp_path, monkeypatch):
    "What a kept connector was started with is its key: a changed environment (a card's key, his PATH) or command starts its own; one walled by an agents' user since made again is closed, never handed out."
    from taskuary import sandbox
    launch, base, log, starts, open_for = _pooled(tmp_path, monkeypatch, ahead=False)
    agents._acp_ready(launch['cmd'], base, 60)
    kept, = until(_kept, 10)
    a = open_for(1, {**base, 'TQ_CARD': 'another'})
    try: assert a.p.pid != kept and starts.count(MINE) == 1 and _kept() == [kept]       # ...its own start; the kept one still the first launch's
    finally: a.close()
    monkeypatch.setattr(sandbox, 'stamp', lambda: 'S-1-5-21-another')
    b = open_for(2)
    try: assert b.p.pid != kept and starts.count(MINE) == 2 and until(lambda: not ran_alive(kept), 10)
    finally: b.close()


def ran_alive(pid: int) -> bool:
    try: os.kill(pid, 0); return os.waitpid(pid, os.WNOHANG)[0] == 0 if os.name == 'posix' else True
    except (OSError, ChildProcessError): return False


def test_a_connector_kept_ready_that_died_is_replaced_and_never_handed_out(tmp_path, monkeypatch):
    launch, base, log, starts, open_for = _pooled(tmp_path, monkeypatch, ahead=False)
    agents._acp_ready(launch['cmd'], base, 60)
    dead, = until(_kept, 10)
    spare = next(iter(clipool._SPARES.values())); spare.p.kill(); spare.p.wait(10); until(lambda: not spare.alive(), 10)
    a = open_for(1)
    try: assert a.p.pid != dead and a.alive() and starts.count(MINE) == 1       # ...a start of its own, never the dead one
    finally: a.close()
    agents._acp_ready(launch['cmd'], base, 60)
    dead, = until(_kept, 10)
    spare = next(iter(clipool._SPARES.values())); spare.p.kill(); spare.p.wait(10); until(lambda: not spare.alive(), 10)
    clipool._sweep()                                                            # ...and the pool's own clock starts the next in its place
    assert until(_kept, 10) and dead not in _kept()


def test_a_start_that_comes_while_the_next_connector_is_on_its_way_waits_for_that_one(tmp_path, monkeypatch):
    "Two tasks a moment apart: the second came while the refill was starting and paid a whole start beside it. It takes the one on its way."
    launch, base, log, starts, open_for = _pooled(tmp_path, monkeypatch, ahead=False)
    slow = {**base, 'FAKE_ACP_SPAWN': '1'}
    agents._acp_ready(launch['cmd'], slow, 60)
    a = open_for(1, slow)
    try: assert MINE not in starts and len(starts) == 1
    finally: a.close()


def test_a_kept_connector_stays_kept_while_the_wall_cannot_be_built_and_the_start_waits_as_any_does(tmp_path, monkeypatch):
    "A connector started before the wall went on his folders again is handed no task while it does: the start is held as a cold one is (WallError)."
    from taskuary import sandbox
    launch, base, log, starts, open_for = _pooled(tmp_path, monkeypatch)
    agents._acp_ready(launch['cmd'], base, 60)
    kept, = until(_kept, 10)
    monkeypatch.setattr(sandbox, 'on', lambda: True)
    monkeypatch.setattr(sandbox, 'stands', mock.Mock(side_effect=sandbox.WallError('the wall is still going on your folders (1 of 3 done)')))
    with pytest.raises(sandbox.WallError): open_for(1)
    assert _kept() == [kept] and MINE not in starts


def test_what_rides_with_a_session_on_a_kept_connector_is_what_the_wall_lets_into_a_process_of_its_own(tmp_path, monkeypatch):
    "A session's environment handed over the pipe passed no wall: his own token, or a config folder of his, rode in where a start of its own drops them."
    from taskuary import sandbox
    launch, base, log, starts, open_for = _pooled(tmp_path, monkeypatch, ahead=False)
    monkeypatch.setattr(sandbox, 'on', lambda: True); monkeypatch.setattr(sandbox, 'stands', lambda: None)
    env = {**base, 'TQ_TASK': '1', 'TASKUARY_TOKEN': 'his-own-token', 'CLAUDE_CONFIG_DIR': str(tmp_path / 'his-claude')}
    a = agents._acp_open('claude', launch, str(tmp_path), env, None, 60, lambda *a: None, base=base)
    a.close()
    assert json.loads(log.read_text().splitlines()[0])['env'] == {'TQ_TASK': '1'}


def test_a_coding_session_opens_on_the_kept_connector_as_a_chat_agent_s_does():
    "One road: a coding task's session hands the open its launch's own environment beside its session's, so the same pool serves it."
    from taskuary import acpcoding
    sess = acpcoding.ACPCoding.__new__(acpcoding.ACPCoding)
    sess.profile, sess.args, sess.model, sess.agent, sess.label, sess.task_id, sess.cwd, sess.sid = {'cmd': 'claude'}, [], None, 'coding', 'coding', 7, '.', 's7'
    sess.mode = 'full'
    with mock.patch.object(agents, 'acp_launch', return_value={'cmd': ['adapter'], 'env': {'CLAUDE_CODE_EXECUTABLE': 'claude'}}):
        _prof, _launch, env, base = sess._launch()
    assert env['TASKUARY_TASK'] == '7' and 'TASKUARY_TASK' not in base and base['CLAUDE_CODE_EXECUTABLE'] == 'claude'
    assert agents._in({'claudeCode': {'options': {'settings': 'f'}, 'x': 1}}, SESSION_ENV, {'A': '1'}) == \
        {'claudeCode': {'options': {'settings': 'f', 'env': {'A': '1'}}, 'x': 1}} and agents._in(None, ('env',), {}) == {'env': {}}
    assert agents.clis_mod.ADAPTERS['claude']['session_env'] == SESSION_ENV and 'session_env' not in agents.clis_mod.ADAPTERS['codex']


def test_a_coding_session_keeps_the_gate_s_launchers_first_on_its_path_past_its_connector_s_own():
    """His live task, 2026-12-24: a coding agent's `git` and `gh` were the real ones, with no sign-in - a push to a repo he trusts and a look at a
    test log each became his card. Its connector's PATH (its Node first) stood in place of the session's, as a chat agent's once did (_over)."""
    import os
    from taskuary import acpcoding, gate
    sess = acpcoding.ACPCoding.__new__(acpcoding.ACPCoding)
    sess.profile, sess.args, sess.model, sess.agent, sess.label, sess.task_id, sess.cwd, sess.sid = {'cmd': 'codex'}, [], None, 'coding', 'coding', 7, '.', 's7'
    for sess.mode in ('full', 'stranger'):
        with mock.patch.object(agents, 'acp_launch', return_value={'cmd': ['adapter'], 'env': {'PATH': os.pathsep.join(['/its/node', os.environ['PATH']])}}):
            path = sess._launch()[2]['PATH'].split(os.pathsep)
        assert path[0] == gate.folder() and '/its/node' in path, (sess.mode, path[:3])


def test_the_owner_s_own_codex_starts_with_openai_s_apps_and_plugins_off_as_an_ai_card_s_does(has_node):
    """The owner, 2026-11-22: a Codex CLI agent, run on his own ~/.codex, called ChatGPT's Wallet app - "yes turn off". One table closes them
    for every Codex Taskuary starts - in the config.toml its process starts on (sandboxsetup.codex_config), since a session's own config
    (CODEX_CONFIG) left them listed and callable, its app-server running on the file (the replay, 2026-12-09); his own -c keys still ride."""
    import json
    from taskuary import harness, sandboxsetup
    with mock.patch.object(agents, '_resolve_cmd', side_effect=lambda c: ['npx'] if c == 'npx' else [f'/opt/bin/{c}']), \
         mock.patch.object(agents.pathcache, 'which', return_value=None):
        l = agents.acp_launch({'cmd': 'codex', 'args': ['exec', '-c', 'model_reasoning_effort="high"']})
    own = json.loads(l['env']['CODEX_CONFIG'])
    assert own['model_reasoning_effort'] == 'high' and not [k for k in own if k.startswith(('features.', 'skills.'))]
    cfg = sandboxsetup.tomllib.loads(sandboxsetup.codex_config('model = "x"\n'))
    assert cfg['features'] == {k: False for k in harness.OWNER_CLI_OFF}
    # ...only those: his plan's picture tool and fast tier stay his (the owner, 2026-11-22 - an AI card's harness closes them, his CLI does not)
    assert 'image_generation' not in cfg['features'] and 'fast_mode' not in cfg['features']
    assert cfg['skills']['bundled']['enabled'] is False         # ...and Codex's bundled skills index rides no task of his (the review, 2026-11-23)


def test_a_codex_session_is_named_by_taskuary_so_the_adapter_asks_no_model_of_its_own_for_a_title(has_node):
    """Walk 27: codex-acp titles a session it has no name for after its first turn, by a model call on a model it names itself (gpt-5.6-luna) -
    an AI card's gateway refused each one, "Invalid model name", his first words sent with it. Named at its start by the adapter's own command,
    which it answers itself, the adapter never asks - and the naming is no turn of the conversation: nothing of it reaches the trace."""
    with mock.patch.object(agents, '_resolve_cmd', side_effect=lambda c: ['npx'] if c == 'npx' else [f'/opt/bin/{c}']), \
         mock.patch.object(agents.pathcache, 'which', return_value=None):
        assert agents.acp_launch({'cmd': 'codex', 'args': []})['rename'] == clis.ADAPTERS['codex']['rename'] == '/rename {title}'
        assert not agents.acp_launch({'cmd': 'claude', 'args': []})['rename']          # ...claude's adapter titles nothing by a model of its own
    seen = []
    launch = {'cmd': FAKE, 'env': {}, 'mode': '', 'meta': None, 'adapter': 'codex-acp', 'rename': clis.ADAPTERS['codex']['rename']}
    c = agents._acp_open('codex', launch, HERE, {**os.environ, 'TASKUARY_TASK': '7'}, None, 60, lambda *a: None)
    try:
        c.on_update = seen.append
        assert 'turn=2' in c.prompt('hello')[1], 'the naming came first, as a command of its own'
        assert not any('rename' in json.dumps(u) for u in seen)
    finally: c.close()


@pytest.mark.parametrize('stop_on', [1, 2])
def test_stop_during_failed_start_is_cancelled(stop_on):
    import threading
    from taskuary import acp, clipool
    cancel = threading.Event()
    def fail(*args, **kwargs):
        if start.call_count == stop_on: cancel.set()
        raise acp.ACPStartError('temporary failure')
    with mock.patch.object(agents, '_acp_road', return_value=True), mock.patch.object(
            agents, 'run_acp', side_effect=fail) as start:
        with pytest.raises(clipool.Cancelled) as got:
            agents.run_cli({'cmd': 'codex'}, 'draw it', lambda *a, **k: None, resume='prior', cancel=cancel)
    assert start.call_count == stop_on
    assert got.value.session_id == 'prior'


def test_setup_ready_schedules_one_drain_only_for_matching_starts():
    s = MemoryStore()
    with mock.patch('taskuary.blackboard.drain_later') as drain:
        general.setup_ready(s, lambda on: True)
        drain.assert_not_called()
        for tid in (1, 2):
            s._exec("INSERT INTO dispatchq (TaskId, State, WaitsOn, NextAt) VALUES (?, 'retrying', ?, ?)",
                    (tid, '"codex"', general.NO_CLOCK))
        general.setup_ready(s, lambda on: on == 'claude')
        drain.assert_not_called()
        assert all(s.get_dispatch(tid)['NextAt'] == general.NO_CLOCK for tid in (1, 2))
        general.setup_ready(s, lambda on: on == 'codex')
        drain.assert_called_once()
        assert all(s.get_dispatch(tid)['NextAt'] < general.NO_CLOCK for tid in (1, 2))


def test_setup_ready_only_wakes_the_dependency_it_checked():
    s = MemoryStore()
    s._exec("INSERT INTO dispatchq (TaskId, State, WaitsOn, NextAt) VALUES (1, 'retrying', ?, ?)",
            ('"claude"', general.NO_CLOCK))

    def installed(on):
        # A later start now needs a different connector.
        s._exec("UPDATE dispatchq SET WaitsOn=? WHERE TaskId=1", ('"codex"',))
        return on == 'claude'

    with mock.patch('taskuary.blackboard.drain_later'):
        general.setup_ready(s, installed)
        assert s.get_dispatch(1)['NextAt'] == general.NO_CLOCK
        general.setup_ready(s, lambda on: on == 'codex')
        assert s.get_dispatch(1)['NextAt'] < general.NO_CLOCK


def test_setup_ready_cannot_wake_a_later_failure_on_the_same_card():
    from taskuary import harness
    s = MemoryStore()
    s._exec("INSERT INTO dispatchq (TaskId, State, WaitsOn, Attempts, NextAt) VALUES (1, 'retrying', '7', ?, ?)",
            (len(general.RETRY_WAITS), '2000-01-01 00:00:00'))

    def installed(on):
        general.queue_retry(s, 1, harness.NotReady('Unavailable', 7), 'Unavailable')
        return on == 7

    with mock.patch('taskuary.blackboard.drain_later'):
        general.setup_ready(s, installed)
        assert s.get_dispatch(1)['NextAt'] == general.NO_CLOCK
        general.setup_ready(s, lambda on: on == 7)
        assert s.get_dispatch(1)['NextAt'] < general.NO_CLOCK


def test_setup_ready_preserves_backoff_after_manual_retry_reuses_attempt_number():
    from taskuary import harness
    s = MemoryStore()
    s._exec("INSERT INTO dispatchq (TaskId, State, WaitsOn, Attempts, NextAt) VALUES (1, 'retrying', '7', 1, '2000-01-01 00:00:00')")
    deadlines = []

    def installed(on):
        assert s.dispatch_retry(1)
        general.queue_retry(s, 1, harness.NotReady('Unavailable', 7), 'Unavailable')
        deadlines.append(s.get_dispatch(1)['NextAt'])
        return on == 7

    with mock.patch('taskuary.blackboard.drain_later') as drain:
        general.setup_ready(s, installed)
        assert s.get_dispatch(1)['Attempts'] == 1
        assert s.get_dispatch(1)['NextAt'] == deadlines[0]
        drain.assert_called_once_with(s, general.RETRY_WAITS[0] + 0.5)
        drain.reset_mock()
        general.setup_ready(s, lambda on: on == 7)
        assert s.get_dispatch(1)['NextAt'] < deadlines[0]
        drain.assert_called_once_with(s, 0.5)


def test_missing_connector_on_second_start_keeps_its_install_action():
    from taskuary import acp, failures, harness
    missing = agents.AdapterMissing('Connector unavailable', 'codex', 'Codex', 'missing connector',
                                    failures._fix('Install the connector', 'ai_apps'))
    with mock.patch.object(agents, '_acp_road', return_value=True), mock.patch.object(
            agents, 'run_acp', side_effect=[acp.ACPStartError('temporary failure'), missing]) as start:
        with pytest.raises(harness.NotReady) as got:
            agents.run_cli({'cmd': 'codex'}, 'draw it', lambda *a, **k: None)
    assert start.call_count == 2
    assert got.value.fix['label'] == 'Install the connector'


def test_a_start_that_fails_once_is_tried_again_before_he_hears_of_it():
    """The owner's live app, 2026-11-22: "Codex did not start ... (session/new: Internal error)" after 40 s, at a busy minute; both his cards
    started in 0.9 s a moment later. Nothing ran on a failed start, so it is tried once more; only a second failure is his to see."""
    from taskuary import acp as acp_mod, harness
    calls = []
    def flaky(*a, **k):
        calls.append(1)
        if len(calls) == 1: raise acp_mod.ACPStartError('session/new: Internal error')
        return ('done', 'sid1', '')
    prof = {'cmd': 'codex'}
    with mock.patch.object(agents, '_acp_road', return_value=True), mock.patch.object(agents, 'run_acp', side_effect=flaky):
        assert agents.run_cli(prof, 'draw it', lambda *a, **k: None) == ('done', 'sid1', '') and len(calls) == 2
    with mock.patch.object(agents, '_acp_road', return_value=True), \
         mock.patch.object(agents, 'run_acp', side_effect=acp_mod.ACPStartError('session/new: Internal error')):
        with pytest.raises(harness.NotReady, match="Reinstall it on its card") as got: agents.run_cli(prof, 'draw it', lambda *a, **k: None)
    assert got.value.fix['label'] == 'Reinstall it', 'a start that fails twice waits on its card, never a dead "try again"' 


def test_each_installed_adapter_is_primed_once_and_let_go(has_node):
    """The owner, 2026-11-22: "still takes 40 seconds" - the first start after launch spent 9.4 s loading the adapter cold; later ones under 4 s.
    Each adapter this computer has is started once in the background and closed; none it lacks."""
    from taskuary import acp as acp_mod
    made = []
    class Fake:
        def __init__(self, *a, **k): made.append(a[0]); self.closed = False
        def connect(self): return {}
        def close(self): self.closed = True
    have = lambda c: [f'/opt/bin/{c}'] if c == 'codex' else []
    with mock.patch.object(agents, '_resolve_cmd', side_effect=have), mock.patch.object(acp_mod, 'ACPClient', Fake), \
         mock.patch.object(agents.pathcache, 'which', return_value=None), mock.patch.object(agents.acpadapter, 'kept', return_value='/opt/kept/codex-acp'):
        assert agents._prime_adapters(0) == ['codex'] and len(made) == 1



def test_no_connector_is_started_ahead_through_npx_while_taskuary_s_own_copy_of_it_is_on_its_way(tmp_path, monkeypatch, has_node):
    """The real loop, 2026-12-09: a first Claude start waited 30-70 s on its connector beside two more downloads of the same package - the
    copy being kept, and a connector started ahead through npx that no task ever took (once the copy lands the next start is another launch).
    While the copy is fetched a launch says so, and nothing is started ahead of it; with the copy there, or no fetch going, one is."""
    import time
    ad = agents.clis_mod.ADAPTERS['claude']
    monkeypatch.setattr(agents, '_resolve_cmd', lambda n: [f'/opt/bin/{n}']); monkeypatch.setattr(agents.pathcache, 'which', lambda n, path=None: None)
    monkeypatch.setattr(agents.acpadapter, 'kept', lambda a: ''); monkeypatch.setattr(agents.acpadapter, 'keep_soon', lambda a: True)
    monkeypatch.setattr(agents.acpadapter, '_FETCHING', {ad['pkg']: agents.acpadapter.threading.Event()}); monkeypatch.setattr(agents.acpadapter, 'WAIT', 0)
    assert agents.acp_launch({'cmd': 'claude'})['ahead'] is False           # ...through npx, its copy on the way
    monkeypatch.setattr(agents.acpadapter, '_FETCHING', {})
    assert agents.acp_launch({'cmd': 'claude'})['ahead'] is True            # ...no fetch going (it failed, no npm): the next start is this launch too
    monkeypatch.setattr(agents.acpadapter, '_FETCHING', {ad['pkg']: agents.acpadapter.threading.Event()}); monkeypatch.setattr(agents.acpadapter, 'kept', lambda a: '/opt/kept/claude-agent-acp')
    assert agents.acp_launch({'cmd': 'claude'})['ahead'] is True            # ...its own launcher
    launch = {'cmd': FAKE, 'env': {}, 'mode': '', 'meta': None, 'adapter': 'claude-agent-acp@0', 'ahead': False, 'session_env': SESSION_ENV}
    base = {**os.environ}
    a = agents._acp_open('claude', launch, str(tmp_path), {**base, 'TQ_TASK': '1'}, None, 60, lambda *a: None, base=base)
    try:
        time.sleep(0.5); assert not clipool._SPARES and not clipool._AHEAD        # the sleep is the point: nothing to wait for where nothing may start
    finally: a.close()


def test_a_slow_start_says_its_phases_on_a_slow_line_of_the_log(tmp_path, monkeypatch):
    "The real loop, 2026-12-09: a start's phases were in the log, and never among its slow lines, where a wait's cause is looked for."
    from loguru import logger
    said, launch = [], {'cmd': FAKE, 'env': {}, 'mode': '', 'meta': None, 'adapter': ''}
    sink = logger.add(said.append, format='{message}', level='INFO')
    try:
        for slow in (0, 600):
            monkeypatch.setattr(agents, 'SLOW_START', slow)
            agents._acp_open('codex', launch, str(tmp_path), {**os.environ}, None, 60, lambda *a: None).close()
    finally: logger.remove(sink)
    a, b = [l for l in said if l.startswith('acp: codex opened in')]
    assert ' - slow: spawn ' in a and 'connect' in a and 'session' in a and 'slow' not in b


# ── a line let out of Codex's sandbox is judged as any other (the owner, 2026-12-01: "only real dangerous things need approval") ────────
def _walled(cmd: str, s=None, cli='codex', cwd=HERE, **raw):
    "A Codex ask to run `cmd` outside its sandbox (PowerShell, as Codex runs every call on Windows), answered by the gate."
    s = s or MemoryStore()
    tid = s.create_task({'Title': 'Pull the vendor price list', 'Kind': 'general', 'Status': 'open'}, 'owner')
    ps = r'C:\WINDOWS\System32\WindowsPowerShell\v1.0\powershell.exe'
    tc = {'toolCallId': 'c', 'kind': 'execute', 'rawInput': {'command': f'"{ps}" -Command \'{cmd}\'', 'cwd': cwd, **raw}}
    with mock.patch.object(shellgate, 'trusted', return_value=''):
        got = gate.tool_call(tc, {'store': s, 'task_id': tid, 'cwd': cwd, 'sid': 'run1', 'cli': cli})
    return got, [json.loads(r['DraftText']) for r in s._rows("SELECT DraftText FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,))], s, tid


# THE OWNER'S TWO CARDS (2026-12-01: "these 2 should never happen ... It's a npm build who cares"): a build and a grant script he asked for, asked
# out of the sandbox, run with no card - as a fetch, an install, a script and a database change with its WHERE do. Only destruction waits
@pytest.mark.timeout(60)
@pytest.mark.parametrize('cmd', ['npm.cmd run build', 'npm run build', 'sqlcmd -S db9.northwind.example -i sql/grant_reports.sql',
                                 'sqlcmd -S db9.northwind.example -Q "UPDATE rows SET paid = 1 WHERE id = 4"', 'pip install requests',
                                 'python sync.py', 'curl.exe -s -F "file=@prices.csv" https://files.elsewhere.example/upload', 'node -e "fetch(1)"'])
def test_a_build_a_script_or_a_change_he_asked_for_runs_out_of_the_sandbox_with_no_card(cmd, tmp_path):
    (tmp_path / 'sql').mkdir()
    (tmp_path / 'sql' / 'grant_reports.sql').write_text('GRANT SELECT ON rows TO reports;\nGO\n')
    (tmp_path / 'sync.py').write_text('import requests\nprint(requests.get("https://api.vendor.example").status_code)\n')
    got, cards, *_ = _walled(cmd, cwd=str(tmp_path))
    assert got == (gate.ALLOWED, '') and not cards, (cmd, got, cards)


@pytest.mark.timeout(60)
@pytest.mark.parametrize('cmd', ['sqlcmd -S db9.northwind.example -Q "DROP TABLE rows"', 'sqlcmd -S db9.northwind.example -Q "DELETE FROM rows"',
                                 # ...a folder outside the task's, as this machine spells one: a Windows path is no absolute path on macOS
                                 'Remove-Item -Recurse -Force C:\\Users\\alex\\Documents\\old' if os.name == 'nt' else 'rm -rf /Users/alex/Documents/old',
                                 'git push --force origin main'])
def test_what_destroys_still_waits_for_his_press_out_of_the_sandbox(cmd):
    got, cards, *_ = _walled(cmd)
    assert got[0] == gate.HELD and len(cards) == 1 and cards[0]['command'] == cmd, (cmd, got, cards)


def test_inside_the_wall_codex_runs_no_sandbox_of_its_own_so_every_command_it_runs_is_asked_of_the_gate(tmp_path, monkeypatch):
    """The walled walk, 2026-12-07: Codex's MXC sandbox, inside the wall, let a command change only into its writable roots - git, which
    changes to its top folder first, answered "this operation must be run in a work tree" in his checkout, and `git -C` "cannot change to:
    Permission denied". The owner: "It should work like normal". The wall is the sandbox: no [windows] sandbox is named on any road - the
    argv's -c keys, an AI card's config.toml, his own config.toml copied in - and with none Codex 0.170 asks to run every command (measured
    as the agents' user, codex-acp 2.5.0 on workspace-write), so each one reaches the gate."""
    from taskuary import agenttools, harness, sandboxsetup
    from taskuary.store import MemoryStore
    try: import tomllib
    except ImportError: import tomli as tomllib
    for args in (agenttools.codex_args(1), agenttools.session_args(MemoryStore(), 'codex', 1)):
        assert not [a for a in args if 'windows.' in str(a)], args
    assert 'windows' not in tomllib.loads(harness.codex_config(1, 'AI', 'https://gateway.example/v1', 'hydrogen'))
    for named in ('elevated', 'mxc', 'unelevated'):
        got = tomllib.loads(sandboxsetup.codex_config(f'model = "x"\n[windows]\nsandbox = "{named}"\n'))
        assert 'sandbox' not in (got.get('windows') or {}) and got['model'] == 'x', got
    # ...and the mode its sessions run in is the one that asks (on-request), never one that runs every command unasked, where Codex's own can nest
    from taskuary import sandbox; monkeypatch.setattr(sandbox, 'nests', lambda: True)
    with mock.patch.object(agents, '_resolve_cmd', return_value=['codex']):
        assert agents.acp_launch({'cmd': 'codex', 'args': [], 'acp_cmd': ['codex-acp']})['mode'] == 'workspace-write'


# ...WHAT CODEX 0.170 ASKS WITH NONE OF ITS OWN, AS IT ASKED (the agents' user, codex-acp 2.5.0): each command its PowerShell line, the session's
# folder by its 8.3 name. Git in his checkout runs at once, by either spelling of it; a file of his deleted waits for his press
_PS = r'C:\WINDOWS\System32\WindowsPowerShell\v1.0\powershell.exe'
def _asked(cmd: str, cwd: str, s=None):
    s = s or MemoryStore()
    tid = s.create_task({'Title': 'Keep cents in totals', 'Kind': 'general', 'Status': 'open'}, 'owner')
    tc = {'toolCallId': 'c0', 'title': 'Run command', 'kind': 'execute', 'status': 'pending', 'rawInput': {'command': f'"{_PS}" -Command "{cmd}"', 'cwd': cwd}}
    with mock.patch.object(shellgate, 'trusted', return_value=''):
        got = gate.tool_call(tc, {'store': s, 'task_id': tid, 'cwd': cwd, 'sid': 'run1', 'cli': 'codex'})
    return got, s._rows("SELECT DraftText FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,))


@pytest.mark.timeout(60)
@pytest.mark.skipif(os.name != 'nt', reason="the PowerShell line and the 8.3 name are Windows'")
@pytest.mark.parametrize('cmd', ['cd {short}; git status --short --branch', 'git -C {long} checkout -b fix-rounding',
                                 "cd {short}; git add totals.py; git commit -m 'Keep cents in totals.py'", 'git -C {short} log --oneline -n 2'])
def test_git_in_his_checkout_asked_out_of_codex_runs_at_once_by_either_spelling(cmd, tmp_path):
    co = tmp_path / 'ledger'; co.mkdir()
    got, cards = _asked(cmd.format(short=_short(co), long=co), _short(tmp_path))
    assert got[0] == gate.ALLOWED and not cards, (cmd, got, cards)


@pytest.mark.timeout(60)
@pytest.mark.skipif(os.name != 'nt', reason="the PowerShell line is Windows'")
def test_a_file_of_his_deleted_asked_out_of_codex_waits_for_his_press(tmp_path):
    cmd = r'Remove-Item C:\Users\alex\Documents\ledger\junk.txt'
    got, cards = _asked(cmd, str(tmp_path))
    assert got[0] == gate.HELD and len(cards) == 1, (got, cards)


def _short(p) -> str:
    "`p` by its 8.3 short name where this volume keeps one, else as it is."
    import ctypes
    buf = ctypes.create_unicode_buffer(1024); ctypes.windll.kernel32.GetShortPathNameW(str(p), buf, 1024)
    return buf.value or str(p)


def test_a_feature_branch_push_asked_out_of_the_sandbox_is_answered_as_on_claude(tmp_path):
    """The visual check, 2026-12-01: `git push -u origin fix-rounding` ran free on Claude, and on HIPAA AI - asked out of Codex's sandbox - read
    its `-u` as git's --upload-pack ("a program of its own"), was held as unreadable and stood as a Push card. On a push `-u` is --set-upstream:
    one rulebook, every road."""
    import subprocess
    work = tmp_path / 'ledger'; work.mkdir()
    for a in (('init', '-q', '--bare', '../origin.git'), ('init', '-q'), ('remote', 'add', 'origin', str(tmp_path / 'origin.git')),
              ('-c', 'user.name=Alex Doyle', '-c', 'user.email=alex@northwind.example', 'commit', '-q', '--allow-empty', '-m', 'Start'), ('branch', 'fix-rounding')):
        subprocess.run(['git', '-C', str(work), *a], check=True, capture_output=True)
    for cmd in ('git push -u origin fix-rounding', 'git push --set-upstream origin fix-rounding'):
        (now, _), cards, *_ = _walled(cmd, cwd=str(work))
        (was, _), before, *_ = _walled(cmd, cli='claude', cwd=str(work))
        assert (now, cards) == (was, before) == (gate.ALLOWED, []), (cmd, now, cards)


def test_claude_s_own_road_is_unchanged():
    """Claude over ACP runs in no sandbox here, and its own WebFetch reaches any site: an allowlist there is a speed bump, not a wall."""
    assert _walled('curl.exe -s https://files.elsewhere.example/prices.csv', cli='claude')[0] == (gate.ALLOWED, '')


def test_his_press_runs_that_exact_command_once_and_the_agent_hears_what_it_said():
    from taskuary import browsergate, verdicts
    cmd = 'sqlcmd -S db9.northwind.example -Q "DROP TABLE prices"'          # ...only what destroys waits (the owner, 2026-12-01)
    got, [p], s, tid = _walled(cmd)
    [rv] = s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,))
    ran, told = [], []
    def run(argv, cwd=None, **kw): ran.append((argv, cwd)); return SimpleNamespace(returncode=0, stdout=b'sku,price\nA1,4.50', stderr=b'')
    with ran_by(run), mock.patch.object(browsergate, '_tell', lambda st, t, text, **k: told.append(text)), \
         mock.patch.object(shellgate, '_tell', lambda st, t, text, **k: told.append(text)):
        assert verdicts.decide(s, rv, 'approve')['ok']
        assert not verdicts.decide(s, s.get_review(rv['ReviewId']), 'approve').get('ok'), 'a second press does nothing'
    assert len(ran) == 1 and ran[0][0][-1] == cmd and ran[0][1] == HERE
    assert len(told) == 1 and 'A1,4.50' in told[0]


def test_over_acp_the_vendor_servers_taskuary_holds_still_reach_the_agent_at_our_door_and_our_own_server_once():
    """A vendor's MCP server is reached at Taskuary's door (remotemcp, agenttools.relayed). Over ACP our own server is session/new's, so the
    --mcp-config of ours was dropped whole - and with it every relayed server: Claude through the adapter would never see one. It keeps them,
    in a file of their own; Codex's -c keys carry them as they carry ours."""
    from taskuary import agenttools, config
    f = Path(agenttools.claude_config(7, ['notion_mcp']))
    with mock.patch.object(agents, '_resolve_cmd', return_value=['claude']):
        o = agents.acp_launch({'cmd': 'claude', 'args': ['--mcp-config', str(f)], 'acp_cmd': ['claude-agent-acp']})['meta']['claudeCode']['options']
    kept = json.loads(Path(o['extraArgs']['mcp-config']).read_text())['mcpServers']
    assert Path(o['extraArgs']['mcp-config']).parent == config.home() / 'agent-tools' and list(kept) == ['notion_mcp']
    assert kept['notion_mcp']['url'] == agenttools.relayed(7, 'notion_mcp') and '${' in json.dumps(kept['notion_mcp']['headers'])
    f = Path(agenttools.claude_config(7))                     # ...and with none relayed, nothing of ours stays
    assert 'extraArgs' not in agents.claude_acp_options(agents._ours_off(['--mcp-config', str(f)]))
    with mock.patch.object(agents, '_resolve_cmd', return_value=['codex']):
        cfg = json.loads(agents.acp_launch({'cmd': 'codex', 'args': agenttools.codex_args(7, ['notion_mcp']), 'acp_cmd': ['codex-acp']})['env']['CODEX_CONFIG'])
    assert cfg['mcp_servers.notion_mcp.url'] == agenttools.relayed(7, 'notion_mcp')


def test_a_codex_session_may_write_the_tasks_outputs_from_its_start_so_a_script_writing_there_never_asks_to_leave_the_sandbox(tmp_path):
    """The egress walk, 2026-11-29: codex-acp sends each turn its mode's sandbox with no writable roots but the session's additionalDirectories,
    so the task's outputs folder (the argv road's `-c` root) never reached the sandbox - `py make_deck.py $outDir` asked to leave it, and out of
    the sandbox it is his card. Now the session opens with those roots; anywhere else outside the workspace is still the sandbox's to refuse."""
    from taskuary import agenttools, browserview, outputs
    args = agenttools.session_args(MemoryStore(), 'codex', 7)
    with mock.patch.object(agents, '_resolve_cmd', return_value=['codex']):
        launch = agents.acp_launch({'cmd': 'codex', 'args': args, 'acp_cmd': ['codex-acp']})
    out, desk = os.path.normpath(str(outputs.folder(7))), os.path.normpath(str(Path.home() / 'Desktop'))
    assert launch['dirs'] == [out, os.path.normpath(str(browserview.home()))] and desk not in launch['dirs']
    sent = []
    c = acp.ACPClient.__new__(acp.ACPClient); c.options = []
    c.request = lambda method, p, timeout=None: sent.append((method, p)) or {'sessionId': 's1'}
    c.new_session(str(tmp_path), meta=launch['meta'], dirs=launch['dirs'])
    assert sent == [('session/new', {'cwd': str(tmp_path), 'mcpServers': [], 'additionalDirectories': launch['dirs']})]
    # ...and the same roots on a reopened conversation, whose turns get them again
    c.can_resume = lambda: True; c.load_session('s1', str(tmp_path), dirs=launch['dirs'])
    assert sent[-1][0] == 'session/resume' and sent[-1][1]['additionalDirectories'] == launch['dirs']
    # ...a claude session carries none of its own: its folders ride its options (--add-dir)
    with mock.patch.object(agents, '_resolve_cmd', return_value=['claude']):
        assert agents.acp_launch({'cmd': 'claude', 'args': [], 'acp_cmd': ['claude-agent-acp']})['dirs'] == []


@pytest.mark.skipif(sys.platform != 'win32', reason="8.3 short names are Windows'")
def test_a_writable_root_named_by_its_short_name_reaches_codex_by_its_long_one(tmp_path):
    """Walk 29, C: the task's outputs folder sat under the user's 8.3 short name (UNUSSB~1 style), and Codex's Windows sandbox refuses a folder
    so named - the script that wrote there asked to leave the sandbox. Each root goes by its long name, as the cwd already did (agents._long)."""
    import ctypes
    d = tmp_path / 'a folder with a long name'; d.mkdir()
    buf = ctypes.create_unicode_buffer(1024); ctypes.windll.kernel32.GetShortPathNameW(str(d), buf, 1024)
    if buf.value.lower() == str(d).lower(): pytest.skip('this volume keeps no short names')
    [root] = agents._toml_value(agents.codex_roots([], buf.value)[-1].split('=', 1)[1])
    assert os.path.normcase(root) == os.path.normcase(Path(os.path.realpath(d)).as_posix()) and '~' not in root


def test_a_command_the_windows_sandbox_failed_for_want_of_his_sign_in_is_said_as_the_sandboxs_with_the_ways_on():
    """His live log, 2026-11-30: sqlcmd with Windows sign-in, run inside Codex's Windows sandbox, answered "SSL Provider: No credentials are
    available in the security package", and the agent told him it could not connect to a server he reads every day. The update that carries
    Windows' own words is told as the sandbox's, never the server's, with the two ways on; any other failure is not."""
    out = ('Sqlcmd: Error: Microsoft ODBC Driver 17 for SQL Server : SSL Provider: No credentials are available in the security package\r\n'
           'Sqlcmd: Error: Client unable to establish connection.')
    fact = agents.sandbox_fact({'toolCallId': 'c1', 'status': 'completed', 'rawOutput': {'output': out, 'exit_code': 1}})
    assert "Codex's sandbox" in fact and 'No credentials are available in the security package' in fact
    assert agents.sandbox_fact({'rawOutput': {'output': 'Login failed for user alex.', 'exit_code': 1}}) == ''


@pytest.mark.parametrize('out', ["Error: listen EACCES: permission denied 0.0.0.0:3456\n    at Server.setupListenHandle [as _listen2] (node:net:1882:21)",
                                 'PermissionError: [WinError 10013] An attempt was made to access a socket in a way forbidden by its access permissions',
                                 'sandbox denied exec error, exit code: 1, stdout: , stderr: connect EPERM 127.0.0.1:5432'])
def test_a_server_or_a_fetch_the_sandbox_refused_is_said_as_the_sandboxs_and_its_way_on_is_his_one_card(out):
    """Another owner's Codex, 2026-12-03: the web app's server met the sandbox (no network, no port), and the agent handed him `node server.js`
    to run in his own PowerShell. The sandbox's own codes are its answer; the way on is the same command outside it - his one card, whose
    press keeps a server up with its link."""
    fact = agents.sandbox_fact({'toolCallId': 'c1', 'status': 'failed', 'rawOutput': {'output': out, 'exit_code': 1}})
    assert "Codex's sandbox" in fact and 'outside the sandbox is his one card' in fact and 'link' in fact
    assert agents.sandbox_fact({'rawOutput': {'output': 'Error: listen EADDRINUSE: address already in use :::3456', 'exit_code': 1}}) == ''


def test_the_command_the_sandbox_refused_asked_again_outside_it_is_his_one_card():
    s = MemoryStore(); tid = s.create_task({'Title': 'Build Alex a small planner web app', 'Kind': 'general', 'Status': 'open'}, 'owner')
    gate.sandboxed(tid, 'node server.js')
    tc = {'toolCallId': 'c', 'kind': 'execute', 'rawInput': {'command': ['node', 'server.js'], 'cwd': HERE}}
    with mock.patch.object(shellgate, 'trusted', return_value=''):
        got = gate.tool_call(tc, {'store': s, 'task_id': tid, 'cwd': HERE, 'sid': 'run1', 'cli': 'codex'})
    [card] = [json.loads(r['DraftText']) for r in _cards(s, tid)]
    assert got[0] == gate.HELD and card['action'] == 'shell_act' and card['argv'] == ['node', 'server.js'] and 'outside the sandbox' in card['what']


def test_a_kept_conversation_opens_again_once_its_task_found_more_tools():
    """His live log, 2026-11-30: a resumed Codex conversation never listed the tools find_tools named on its list_changed, so run_system,
    my_task and read_attachment answered "is not a function" for six turns. What the task found is part of what its connection was opened
    with, so the next turn after a find opens it again - and the opening lists them."""
    from taskuary import agenttools
    launch, env = {'cmd': ['codex-acp'], 'meta': None, 'mode': '', 'dirs': ()}, {'TASKUARY_TASK': '41'}
    before = agents._acp_sig(launch, HERE, env)
    assert agents._acp_sig(launch, HERE, env) == before, 'nothing found: the open one still fits'
    agenttools.note_found(41, ['run_system'])
    assert agents._acp_sig(launch, HERE, env) != before


# ── A NETWORK COMMAND THAT ONLY READS RUNS (the owner, 2026-12-01: "I can not use the system with current approvals" - a coding task on Codex
# raised card after card for `gh api ... | jq`, `gh pr list --repo ... --head ...` and fetches, each approved, "it ran", again and again) ────
def _cards(s, tid): return s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,))


def _bash(s, tid, script, cwd=HERE):
    "Codex running a Bash script outside its sandbox, as its argv."
    tc = {'toolCallId': 'c', 'kind': 'execute', 'rawInput': {'command': ['bash', '-lc', script], 'cwd': cwd}}
    with mock.patch.object(shellgate, 'trusted', return_value=''):
        return gate.tool_call(tc, {'store': s, 'task_id': tid, 'cwd': cwd, 'sid': 'run1', 'cli': 'codex'})[0]


@pytest.mark.parametrize('cmd', ['gh api repos/northwind/ledger/branches --paginate | jq -r ".[].name"',
                                 'gh pr list --repo northwind/ledger --head fix/totals --state all --json number,state,url',
                                 'gh pr view 12 --repo northwind/ledger --json state,mergeable', 'gh pr checks 12 --repo northwind/ledger',
                                 'gh run list --repo northwind/ledger --limit 5', 'gh api -X GET repos/northwind/ledger/pulls',
                                 'git fetch origin --prune; git log origin/master..HEAD --oneline', 'git ls-remote --heads origin', 'git pull --ff-only',
                                 'git remote -v; git fetch --all', 'curl.exe -s https://api.elsewhere.example/v1/rates -o rates.json',
                                 'Invoke-RestMethod -Uri https://api.elsewhere.example/v1/rates'])
def test_a_read_out_of_the_sandbox_runs_with_no_card(cmd):
    got, cards, *_ = _walled(cmd)
    assert got[0] == gate.ALLOWED and not cards, (got, cards)


def test_a_bash_script_runs_free_only_if_every_command_in_it_does():
    s = MemoryStore()
    tid = s.create_task({'Title': 'Land the fix', 'Kind': 'general', 'Status': 'open'}, 'owner')
    reads = ('set -e\nbranch=$(git rev-parse --abbrev-ref HEAD)\ngit fetch origin\n'
             'if gh pr list --repo northwind/ledger --head "$branch" --json number --jq length | grep -q 1; then\n'
             '  gh pr view --repo northwind/ledger "$branch" --json url\nfi')
    assert _bash(s, tid, reads) == gate.ALLOWED and not _cards(s, tid)
    assert _bash(s, tid, reads + '\ngh pr comment 12 --repo northwind/ledger --body "Rebased."') != gate.ALLOWED, 'a comment speaks for him'
    assert _bash(s, tid, 'gh pr list --repo northwind/ledger\ngh api -X POST repos/northwind/ledger/issues -f title=Totals') != gate.ALLOWED


@pytest.mark.parametrize('cmd', ['gh pr create --repo northwind/ledger --title "Fix totals" --body "Rounds once."',
                                 'gh pr merge 12 --repo northwind/ledger --squash', 'gh api repos/northwind/ledger/issues -f title=Totals'])
def test_a_write_out_of_the_sandbox_is_still_his_card(cmd):
    got, cards, *_ = _walled(cmd)
    assert got[0] != gate.ALLOWED, (cmd, got)


def test_a_held_call_is_read_by_the_gates_sequence_once():
    """The gate's sequence (the debugging door, the read wall, outside the sandbox, the shell's grammar) was written twice: the ACP answer
    read the call, then handed it to gate.check, which read all of it again. One function (gate.judged), run once per call, on both roads."""
    s = MemoryStore()
    tid = s.create_task({'Title': 'Fix the budget total', 'Kind': 'general', 'Status': 'open'}, 'owner')
    seen, real = [], gate.judged
    def judged(*a, **k): seen.append(a[2]); return real(*a, **k)
    with mock.patch.object(shellgate, 'trusted', return_value=''), mock.patch.object(gate, 'judged', judged):
        tc = {'toolCallId': 'c1', 'kind': 'execute', 'title': 'git push origin main', 'rawInput': {'command': 'git push origin main', 'cwd': HERE}}
        answer, why = gate.tool_call(tc, {'store': s, 'task_id': tid, 'cli': 'claude', 'cwd': HERE, 'sid': 'sid1'})
        assert answer == gate.HELD and 'push' in why, (answer, why)
        assert seen == ['git push origin main'], seen
        assert gate.check(s, tid, 'sid1', 'ls') == {} and seen[1:] == ['ls'], 'the hook road reads its call by the same one'


def test_a_held_calls_grammar_is_parsed_once():
    "gate.judged read the line's steps, then shellgate.check parsed the same line again to file its card: the steps read are the steps filed."
    s = MemoryStore()
    tid = s.create_task({'Title': 'Fix the budget total', 'Kind': 'general', 'Status': 'open'}, 'owner')
    seen, real = [], shellgate.acts
    def acts(*a, **k): seen.append(a[0]); return real(*a, **k)
    with mock.patch.object(shellgate, 'trusted', return_value=''), mock.patch.object(shellgate, 'acts', acts):
        tc = {'toolCallId': 'c1', 'kind': 'execute', 'title': 'git push origin main', 'rawInput': {'command': 'git push origin main', 'cwd': HERE}}
        assert gate.tool_call(tc, {'store': s, 'task_id': tid, 'cli': 'claude', 'cwd': HERE, 'sid': 'sid1'})[0] == gate.HELD
        assert seen == ['git push origin main'], seen
    assert len(s.list_reviews('pending')) == 1, 'and the steps read are the one card filed'


@pytest.mark.parametrize('said, state', [
    (gate.press_did('`git clone https://github.com/northwind/ledger`', "Cloning into 'ledger'...\ndone."), 'completed'),
    (f'`git push` was not run - {shellgate.HELD}: push the agent\'s commits out of this computer', 'failed')])
def test_a_call_taskuary_answered_reads_its_answer_on_its_own_step(said, state):
    """A WALLED CLONE TASKUARY RAN FOR THE AGENT read "It stopped without saying why.": the gate answers a call it handled itself as an ACP
    reject plus words, and the adapter reports the call failed with no output. Its step reads the answer by its call id (chatlog.answer) -
    his press's result as it went, or Taskuary's refusal as the why."""
    from taskuary import chatlog, conversation
    s = MemoryStore()
    tid = s.create_task({'Title': 'Clone the ledger for Erin', 'Kind': 'general', 'Status': 'open'}, 'owner')
    conversation.hear(s, tid, turn=True)
    iid = f'c1-{state}'
    chatlog.answer(iid, said)
    cmd = 'git clone https://github.com/northwind/ledger' if state == 'completed' else 'git push'
    chatlog.feed(s, tid, 'sid1', 'acp', {'sessionUpdate': 'tool_call', 'toolCallId': iid, 'title': cmd, 'kind': 'execute', 'status': 'pending',
                                         'rawInput': {'command': cmd}})
    chatlog.feed(s, tid, 'sid1', 'acp', {'sessionUpdate': 'tool_call_update', 'toolCallId': iid, 'status': 'failed'})
    (st, b), = [(r['State'], json.loads(r['Body'])) for r in s._rows("SELECT State, Body FROM chatlog WHERE TaskId=? AND Kind='step'", (tid,))]
    assert (st, b['status']) == (state, state), b
    assert said in (b.get('output') or '') and 'without saying why' not in json.dumps(b), b
    if state == 'completed': assert not b.get('why') and "Cloning into 'ledger'" in b['output'], b
    else: assert shellgate.HELD in b['why'], b


def test_a_reject_that_lets_the_turn_go_on_is_picked_before_the_one_that_aborts_it():
    """Codex offers `denied` (no, continue without running it) beside `abort` (no, and the turn ends): Taskuary's no answers its own call and
    the turn goes on - additive, never a prompt of ours (locked 3); only an adapter with nothing but an abort gets the abort."""
    both = [{'optionId': 'abort', 'kind': 'reject_once'}, {'optionId': 'approved', 'kind': 'allow_once'},
            {'optionId': 'denied', 'kind': 'reject_once'}]
    assert acp.pick(both, False) == {'outcome': 'selected', 'optionId': 'denied'}
    assert acp.pick(both, True) == {'outcome': 'selected', 'optionId': 'approved'}
    assert acp.pick(both[:2], False) == {'outcome': 'selected', 'optionId': 'abort'}


def test_what_his_press_did_reaches_the_running_turn_not_only_its_next_one():
    """A held call his press did for the agent is answered no on ACP (an option id carries no words): what came of it - it ran - is put into the
    running turn, so the agent never goes on telling him it was declined while what he pressed is done. Kept for the next turn only where no
    words can join the running one."""
    from taskuary import gate
    params = {'options': [{'optionId': 'approved', 'kind': 'allow_once'}, {'optionId': 'decline', 'kind': 'reject_once'}]}
    said, told = [], []
    ctx = {'steer': lambda w: said.append(w) or 'injected'}
    out = gate._no(params, 'call-1', {}, told, ctx, 'Done by his press: `npm run dev` runs, the server is up on port 5173')
    assert out == {'outcome': 'selected', 'optionId': 'decline'}
    assert said == ['Done by his press: `npm run dev` runs, the server is up on port 5173'] and told == []
    told = []
    gate._no(params, 'call-2', {}, told, {'steer': lambda w: 'promptRequired'}, 'Done by his press: the file is saved')
    assert told == [{'words': 'Done by his press: the file is saved', 'tell': True}]


def test_where_the_only_reject_ends_the_turn_only_his_own_no_ends_it():
    """codex-acp 2.5.0 offers only `cancel` as the no for a file change and for a command asked outside its sandbox - the latter his card, which
    Taskuary runs at his press. His press that did it, and Taskuary's own refusal, ride ON that answer (acp.SAID) so the turn goes on from their
    words (acp.prompt); his own Dismiss ends it, told at the next turn. The words never leave Taskuary: ACP has no field for them."""
    params = {'options': [{'optionId': 'allow_once', 'kind': 'allow_once'}, {'optionId': 'cancel', 'kind': 'reject_once'}],
              'toolCall': {'toolCallId': 'c1', 'title': 'npm run dev'}}
    no = lambda: {'steer': lambda w: pytest.fail('a turn its answer ends takes no steer')}
    did, told = gate.press_did('`npm run dev`', 'the server is up on port 5173'), []
    assert gate._no(params, 'c1', {}, told, no(), did) == acp.carrying({'outcome': 'selected', 'optionId': 'cancel'}, did) and told == []
    own = "`cat secrets` was not run - Taskuary's own answer, not the owner's: never read"
    assert gate._no(params, 'c2', {}, told, no(), own, own=True)[acp.SAID] == own and told == []
    his = '`npm run dev` was not run - the owner did not approve it'
    assert gate._no(params, 'c3', {}, told, {}, his) == {'outcome': 'selected', 'optionId': 'cancel'}
    assert told == [{'words': his, 'tell': True}]
    c = acp.ACPClient.__new__(acp.ACPClient); c.carry, c.refused = [], ''
    sent = c._noted({'params': params}, acp.carrying({'outcome': 'selected', 'optionId': 'cancel'}, did))
    assert sent == {'outcome': 'selected', 'optionId': 'cancel'} and c.carry == [did] and c.refused == 'npm run dev'


def test_a_refusal_of_the_wall_that_raised_a_folder_card_answers_the_agent_with_that_cards_own_fact(tmp_path):
    """A fresh review, 2026-12-11: the wall refused a call at a folder of his, and its card was raised (readgate.refused) - but the agent was told
    nothing, so it could tell him it had no access while that card waited. It hears the card's own fact, by the road every refusal's fact takes."""
    from taskuary import events, readgate, sandbox
    s = MemoryStore(); tid = s.create_task({'Title': 'Read the shared plans for Erin', 'Kind': 'general', 'Status': 'open'}, 'owner')
    card = f'{gate.HELD_SAID}: reading the folder Shared is his card in this chat; his press opens it to every agent'
    u = {'sessionUpdate': 'tool_call_update', 'toolCallId': 'c1', 'status': 'failed', 'rawOutput': {'output': "[Errno 13] Permission denied: '/srv/Shared/plans.xlsx'"}}
    rules = tmp_path / 'r.json'; rules.write_text(json.dumps([{'when': '.', 'updates': [u], 'first': 'Looked.'}]))
    with mock.patch.object(sandbox, 'on', return_value=True), mock.patch.object(readgate, 'refused', return_value=gate.deny(card)):
        run(profile(), env={'FAKE_ACP_SCRIPT': str(rules)}, store=s, task_id=tid)
    told = events.take(s, tid)[0]
    assert card in told, told


# ── a question no call waits at: his answer is his next line, in his words (the owner, 2026-12-11; held where its call waits, 2026-12-18) ──
# ...a card's own raise may stand in the turn's history with its time (one writer: events.stands); what his answer is never wrapped in:
BOOKKEEPING = ('done:', 'Done:', 'Answered:', 'He answered')


@pytest.mark.timeout(180)
def test_his_answer_to_a_question_no_call_waits_at_typed_or_pressed_starts_the_next_turn_as_his_own_words(tmp_path, monkeypatch):
    """His live app, 2026-12-11 (invented here): the agent asked "Can you run the migration on production with your access?" ('I ran it' / 'I
    can't'), its call waited, and his typed "I'll do it by hand, give me a minute" came back as that call's tool output - "done: Card rv..:
    Answered: <the question>. He answered in his line: ..." - read mid-plan as "carry on": 3.5 minutes of checks to say "ok". A question
    whose call no longer waits (its turn over, a restart): his typed line is one new prompt carrying his words alone, and a pressed choice the
    same, across a restart in between - over the real ACP road, the adapter's own log of what it was handed. (A call that waits at its
    question is answered with the same words: tests/test_road_conformance.py.)"""
    from taskuary import acpcoding, agenttools, clipool, general, proposals, terminal
    from tests.test_acp_inputs import World
    w = World('codex', tmp_path, monkeypatch)
    try:
        tid = w.task()
        go = lambda text: w.c.post(f'/api/tasks/{tid}/assistant/messages', json={'text': text})
        assert go('Migrate the ledger database to the new schema').status_code == 200
        w.told('Migrate the ledger database to the new schema'); w.settle()
        ask = {'questions': [{'question': 'Can you run the migration on production with your access?', 'choices': ['I ran it', "I can't"]}]}
        said = agenttools.call(w.s, tid, 'ask_owner', ask, {})                         # ...no turn at work: nothing holds, the card stands
        assert 'Waiting for his press' in said and not general.at_work(w.s, tid), said
        n, line = len(w.prompts()), "I'll do it by hand, give me a minute"
        assert go(line).status_code == 200
        text = ' '.join(str(b.get('text') or '') for b in w.told(line)); w.settle()
        assert len(w.prompts()) == n + 1, 'his line is one new turn'
        assert not [b for b in BOOKKEEPING if b in text] and line in text, text[-600:]
        assert not proposals.asks_waiting(w.s, tid) and w.s._one("SELECT Status FROM review WHERE TaskId=? ORDER BY ReviewId DESC", (tid,))['Status'] == 'approved'
        # ...asked again, the app restarted, then his press on a choice
        assert 'Waiting for his press' in agenttools.call(w.s, tid, 'ask_owner', ask, {})
        for t in [t for t in list(terminal.SESSIONS.values()) if getattr(t, 'task_id', None) == tid]:
            t.close(); terminal.SESSIONS.pop(t.sid, None)
        general.IDLED.clear(); acpcoding.IDLED.clear(); general.answered(tid, every=True); clipool.close('')
        [q] = proposals.asks_waiting(w.s, tid)
        n = len(w.prompts())
        r = w.c.post(f"/api/reviews/{q['ReviewId']}/decide", json={'verb': 'approve', 'shown': json.loads(q['DraftText']), 'fields': {'answers': ['I ran it']}})
        assert r.status_code == 200 and r.json().get('ok'), r.text[:400]
        text = ' '.join(str(b.get('text') or '') for b in w.told('answered your question "Can you run the migration on production with your access?": I ran it'))
        w.settle()
        assert len(w.prompts()) == n + 1 and not [b for b in BOOKKEEPING if b in text], text[-600:]
    finally: w.close()


def test_a_portable_codex_whose_node_is_not_on_path_starts_with_that_node_or_waits_with_install(tmp_path):
    """A client's live app, 2026-12-15: codex was a portable install's codex.CMD (an npm shim that runs "node"), no Node on PATH - every
    start answered "'node' is not recognized" twice and said Codex couldn't start. Node beside the launcher is found and handed to the
    connector's PATH; no Node anywhere is a start that waits on Install, never a turn that failed."""
    d = tmp_path / 'CodexCLI' / 'node'; d.mkdir(parents=True)
    shim = d / 'codex.CMD'; shim.write_text('@ECHO off\r\nSET "_prog=node"\r\n"%_prog%" "%dp0%\\node_modules\\@openai\\codex\\bin\\codex.js" %*\r\n')
    (d / 'node_modules' / '@openai' / 'codex' / 'bin').mkdir(parents=True); (d / 'node_modules' / '@openai' / 'codex' / 'bin' / 'codex.js').write_text('')
    prof = {'cmd': str(shim)}
    with mock.patch.object(agents.pathcache, 'which', side_effect=lambda n, path=None: str(shim) if 'codex' in str(n) else None), \
         mock.patch.object(agents, '_fresh_path', return_value=''), mock.patch.object(agents.acpadapter, 'kept', return_value='kept-launcher.cmd'):
        assert agents.node_exe(str(shim)) == '', 'no Node anywhere'
        gone = agents.adapter_missing(prof)
        assert isinstance(gone, agents.AdapterMissing) and 'Node.js' in str(gone), 'a kept connector with no Node to run it waits on Install'
        node = d / ('node.exe' if os.name == 'nt' else 'node'); node.write_text('')
        assert agents.node_exe(str(shim)) == str(node), 'the portable Node beside its launcher is found'
        assert agents.adapter_missing(prof) is None, 'and the start goes ahead'


def test_a_kept_connector_with_npx_beside_the_cli_but_no_node_waits_on_install_never_starts(tmp_path):
    """A client's live app on 0.5.0.13, 2026-12-15: a card's Codex was a portable folder holding codex.CMD and npx.cmd, no node.exe anywhere, and
    Taskuary's own copy of the connector was kept - npx counted as Node and a kept copy skipped the check, so every start failed "'node' is not
    recognized" and the card said Update Codex. No Node is a start that waits on Install, whatever copy of the connector is kept."""
    d = tmp_path / 'CodexCLI' / 'node'; d.mkdir(parents=True)
    for f in ('codex.CMD', 'npx.cmd'): (d / f).write_text('@ECHO off\r\n"node" %*\r\n')
    with mock.patch.object(agents.pathcache, 'which', side_effect=lambda n, path=None: str(d / 'codex.CMD') if 'codex' in str(n) and 'acp' not in str(n) else None), \
         mock.patch.object(agents, '_fresh_path', return_value=''), mock.patch.object(agents, '_resolve_cmd', side_effect=lambda c: [str(d / f'{c}.cmd')]), \
         mock.patch.object(agents.acpadapter, 'kept', return_value=str(tmp_path / 'kept' / 'codex-acp.cmd')):
        with pytest.raises(agents.AdapterMissing, match='Node.js') as got: agents.acp_launch({'cmd': 'codex'})
    assert got.value.fix['label'] == 'Install the connector', 'its press installs Node first (cliinstall), never "Update Codex"'


def test_the_kept_connector_runs_on_node_itself_never_through_its_cmd_and_node_leads_its_path(tmp_path):
    """A client's live app on 0.5.0.18: Taskuary's kept codex-acp.cmd ran "node" by name inside the wall, and the agents' user found none -
    "'"node"' is not recognized" on every start, where the same Node ran for him. The connector is node.exe and its script, as found here,
    and that Node's folder is first on the PATH the CLI's own .cmd is started with."""
    nodedir = tmp_path / 'Programs' / 'CodexCLI' / 'node'; nodedir.mkdir(parents=True)
    node = nodedir / 'node.exe'; node.write_bytes(b'')
    kept = tmp_path / 'kept' / 'node_modules'; js = kept / '@agentclientprotocol' / 'codex-acp' / 'dist' / 'index.js'
    js.parent.mkdir(parents=True); js.write_text('')
    (kept / '.bin').mkdir(); shim = kept / '.bin' / 'codex-acp.cmd'
    shim.write_text('@ECHO off\r\nSET dp0=%~dp0\r\nIF EXIST "%dp0%\\node.exe" (SET "_prog=%dp0%\\node.exe") ELSE (SET "_prog=node")\r\n'
                    '"%_prog%"  "%dp0%\\..\\@agentclientprotocol\\codex-acp\\dist\\index.js" %*\r\n')
    with mock.patch.object(agents, 'node_exe', lambda near='': str(node)), \
         mock.patch.object(agents.acpadapter, 'kept', lambda ad: str(shim)), \
         mock.patch.object(agents.acpadapter, 'runs_pinned', lambda ad, own: False), \
         mock.patch.object(agents, '_resolve_cmd', side_effect=lambda c: [str(nodedir / f'{c}.cmd')]), \
         mock.patch.object(agents.pathcache, 'which', return_value=str(nodedir / 'node.exe')):
        l = agents.acp_launch({'cmd': 'codex'})
    assert [os.path.normcase(c) for c in l['cmd']] == [os.path.normcase(str(node)), os.path.normcase(os.path.normpath(str(js)))]
    assert l['env']['PATH'].split(os.pathsep)[0] == os.path.realpath(str(nodedir))


def test_the_wall_opens_the_folders_node_and_his_clis_run_from_in_his_profile(tmp_path, monkeypatch):
    "The same client: Node and Codex in a per-user install folder - read+execute for the agents' user; never one outside his profile."
    from taskuary import sandbox
    home = tmp_path / 'home'; nodedir = home / 'AppData' / 'Local' / 'Programs' / 'CodexCLI' / 'node'; nodedir.mkdir(parents=True)
    monkeypatch.setattr(sandbox.Path, 'home', lambda: home)
    monkeypatch.setattr(sandbox, 'denied', lambda: [str(home / '.taskuary')])
    monkeypatch.setattr(agents, 'node_exe', lambda near='': str(nodedir / 'node.exe'))
    monkeypatch.setattr(agents.pathcache, 'which', lambda c, *a, **k: {'codex': str(nodedir / 'codex.cmd'), 'claude': str(tmp_path / 'elsewhere' / 'claude.exe')}.get(c))
    monkeypatch.setattr(sandbox.sys, 'executable', str(tmp_path / 'elsewhere' / 'python.exe')); monkeypatch.setattr(sandbox.sys, '_base_executable', '', raising=False)
    assert sandbox.runtimes() == [os.path.realpath(str(nodedir))]
    assert (os.path.realpath(str(nodedir)), False) in sandbox.back()


def test_the_wall_opens_taskuarys_own_folder_and_every_cli_it_installs_before_anything_waits(tmp_path, monkeypatch):
    """His fresh install, 2026-12-21, on 0.5.0.56: "claude could not be opened in a live pane - starting as the agents' user: Access is
    denied." Sign in opens its pane through Taskuary.exe as the agents' user, and Taskuary installs under his profile - whose grant goes on
    behind. Taskuary's own folder and every AI CLI's are what comes back at once (back(), what a start waits for), never his profile's grant."""
    from taskuary import sandbox, sandbox_win as sw
    home = tmp_path / 'alex'; app = home / 'AppData' / 'Local' / 'Programs' / 'Taskuary'; gem = home / 'AppData' / 'Roaming' / 'npm'
    for d in (app, gem): d.mkdir(parents=True)
    monkeypatch.setattr(sandbox.Path, 'home', lambda: home); monkeypatch.setattr(sw.Path, 'home', lambda: home)
    monkeypatch.setattr(sandbox, 'denied', lambda: [str(home / '.taskuary')])
    monkeypatch.setattr(agents, 'node_exe', lambda near='': '')
    monkeypatch.setattr(sandbox.sys, 'executable', str(app / 'Taskuary.exe')); monkeypatch.setattr(sandbox.sys, '_base_executable', '', raising=False)
    monkeypatch.setattr(agents.pathcache, 'which', lambda c, *a, **k: str(gem / 'gemini.cmd') if c == 'gemini' else None)
    assert sandbox.runtimes() == sorted([os.path.realpath(str(app)), os.path.realpath(str(gem))])
    home_n = os.path.normcase(str(home))
    assert all(os.path.normcase(p) != home_n for p, *_ in sw.places(sandbox.policy())[1:]), 'his profile is the first place only'


def test_the_wall_opens_the_cli_behind_a_store_alias_never_the_alias(tmp_path, monkeypatch):
    "An older Claude Desktop's alias is first on PATH: the wall opened WindowsApps, and the CLI Sign in starts was refused to the agents' user."
    from taskuary import sandbox
    home = tmp_path / 'home'; cli = home / '.local' / 'bin' / 'claude.exe'
    monkeypatch.setattr(sandbox.Path, 'home', lambda: home); monkeypatch.setattr(sandbox, 'denied', lambda: [])
    monkeypatch.setattr(agents, 'node_exe', lambda near='': ''); monkeypatch.setattr(agents, '_programs_copy', lambda b: '')
    monkeypatch.setattr(sandbox.sys, 'executable', ''); monkeypatch.setattr(sandbox.sys, '_base_executable', '', raising=False)
    alias = str(home) + r'\AppData\Local\Microsoft\WindowsApps\claude.exe'
    monkeypatch.setattr(agents.pathcache, 'which', lambda c, path=None, **k: (alias if path is None else str(cli)) if c == 'claude' else None)
    assert sandbox.runtimes() == [os.path.realpath(str(cli.parent))]


def test_a_start_ahead_waits_for_the_wall_going_on_his_folders():
    """His live app, 2026-12-17: at launch the start ahead ran while the wall still went on his folders, and failed ("the wall is still
    going on your folders (2 of 3 done)"). It waits for the wall, then starts."""
    import threading, time
    from taskuary import clipool, sandbox
    seen, ready = [], threading.Event()
    def start():
        seen.append(sandbox.building()); ready.set()
        class Kept:
            def alive(self): return False
            def close(self): pass
        return Kept()
    sandbox.BUILD.update(left=1, of=3)
    try:
        assert clipool.ahead('acp:wall-wait', start)
        time.sleep(1.0); assert not seen, 'nothing starts while the wall goes on'
    finally: sandbox.BUILD.update(left=0, of=0)
    assert ready.wait(5) and seen == [''], 'it starts once the wall is on'


def test_an_agents_shell_finds_the_gates_launchers_before_its_connectors_node(tmp_path):
    """His live task (2026-12-20): the connector's PATH - its Node first (acp_launch) - stood for the session's whole PATH, so the gate's
    folder the session put in front was gone and `gh` in the agent's shell was the real gh.exe with no sign-in: every GitHub look and push a card.
    The session's own folders stay first, the connector's Node next, then the rest."""
    gate_dir, node_dir = str(tmp_path / 'gate'), str(tmp_path / 'node')
    seen, real = {}, agents.acp_launch
    def launch(prof):
        got = real(prof)
        return {**got, 'env': {**got['env'], 'PATH': node_dir + os.pathsep + os.environ.get('PATH', '')}}
    class Seen(Exception): pass
    def client(cmd, args, cwd=None, env=None, **kw): seen.update(env or {}); raise Seen()
    with mock.patch.object(agents, 'acp_launch', side_effect=launch), mock.patch.object(agents.acp_mod, 'ACPClient', side_effect=client), \
         pytest.raises(Exception):
        run(profile(), env={'PATH': gate_dir + os.pathsep + os.environ.get('PATH', '')}, store=MemoryStore())
    dirs = seen['PATH'].split(os.pathsep)
    assert dirs[:2] == [gate_dir, node_dir], dirs[:3]


def test_the_wall_opens_a_cli_where_sign_in_finds_it_not_only_on_paths_this_process_saw(tmp_path, monkeypatch):
    """A review of 2026-12-21: Claude's card installs it into ~/.local/bin, which the app's PATH predates; Sign in finds it there
    (cliinstall.find) - the wall must open that same folder, or the pane is refused as the agents' user."""
    from taskuary import sandbox, cliinstall
    home = tmp_path / 'alex'; bindir = home / '.local' / 'bin'; bindir.mkdir(parents=True)
    monkeypatch.setattr(sandbox.Path, 'home', lambda: home)
    monkeypatch.setattr(sandbox, 'denied', lambda: [str(home / '.taskuary')])
    monkeypatch.setattr(agents, 'node_exe', lambda near='': '')
    monkeypatch.setattr(sandbox.sys, 'executable', str(tmp_path / 'elsewhere' / 'python.exe')); monkeypatch.setattr(sandbox.sys, '_base_executable', '', raising=False)
    monkeypatch.setattr(agents.pathcache, 'which', lambda c, *a, **k: None)
    monkeypatch.setattr(cliinstall, 'find', lambda n: str(bindir / 'claude.exe') if n == 'claude' else '')
    assert sandbox.runtimes() == [os.path.realpath(str(bindir))]


# ── the Assistant's own conversation, held open with no hands ───────────────────
BARE = dict(cmd='codex', args=['exec', '--sandbox', 'read-only'], acp=None, acp_cmd=FAKE, bare=True)
def _codex(**env): return {'FAKE_ACP_NAMED': '1', 'FAKE_ACP_MODES': 'workspace-write,read-only', 'FAKE_ACP_ASK': 'echo hi', **env}
def test_a_conversation_with_no_hands_runs_read_only_and_every_ask_is_refused():
    """It reads other people's mail. A plain command is refused, though the rules would let an agent run it, and no card is raised."""
    s = MemoryStore(); out, ev = run(profile(**BARE), env=_codex(), store=s)
    assert 'denied' in out[0] and not s._rows("SELECT * FROM review"), out[0]
def test_one_with_no_read_only_mode_to_run_in_is_never_opened_in_another():
    with pytest.raises(acp.ACPStartError), mock.patch.object(agents, '_resolve_cmd', return_value=[FAKE[0]]):
        agents.run_acp(profile(**BARE), 'go', lambda *a: None, extra_env=_codex(FAKE_ACP_MODES='workspace-write,agent-full-access'))
    with pytest.raises(acp.ACPStartError), mock.patch.object(agents, '_resolve_cmd', return_value=[FAKE[0]]): agents.acp_launch(profile(bare=True))
def test_its_words_are_heard_as_they_are_written():
    out, ev = run(profile(**BARE), env=_codex()); words = [d for k, _n, d in ev if k == 'words']; assert words and words[0] == 'Looking.'
def test_it_has_no_shell_and_half_a_call_is_never_shown():
    with mock.patch.object(agents, '_resolve_cmd', return_value=[FAKE[0]]): cfg = json.loads(agents.acp_launch(profile(**BARE))['env']['CODEX_CONFIG'])
    assert cfg['features.shell_tool'] is False and cfg['features.unified_exec'] is False
    whole = 'Gail first. CALL: {"kind": "next", "params": {"rows": [1, 2]}}'; assert {agents.spoken(whole[:n]) for n in range(len('Gail first.'), len(whole))} == {'Gail first.'}
    for data in ('[{"kind": "next"}]', '["a", "b"]', '[1, 2]', '{"rows": [1]}'): assert {agents.spoken(f'Gail first.\n{data[:n]}') for n in range(1, len(data))} == {'Gail first.'}, data
    assert agents.spoken('Gail first. [{"kind"') == 'Gail first.' and agents.spoken('Two wait:\n[Venue](#task=2) and [1] the rota') == 'Two wait:\n[Venue](#task=2) and [1] the rota'
    assert agents.spoken('Call her at noon.') == 'Call her at noon.'
def test_a_picture_goes_by_the_command_line_which_can_show_it():
    with mock.patch.object(agents, 'run_acp', side_effect=AssertionError('no picture goes there')), mock.patch.object(agents, '_resolve_cmd', side_effect=FileNotFoundError('codex')):
        with pytest.raises(FileNotFoundError): agents.run_cli(profile(**BARE), 'go', lambda *a: None, images=[('image/png', 'aGk=')])
