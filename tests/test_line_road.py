"""ONE ROAD FOR A LINE THE OWNER TYPES, every agent kind in every state (general.take_line; the owner, 2026-11-10: "coding and general use the
same code when it comes to interactions so there should be no difference. IT should not say waiting on top of the prompt only under it and it
should happen right away"). The line is posted as the page posts it, and the task's chat payload - the read the page polls - is sampled every
50 ms from the post to the answer. In EVERY sample: his line is there exactly once, the turn is at work (`working`), nothing of the new turn
stands before his line, and the turn's clock (`turnStarted`) is the press and never moves. The agents are the fakes the suite already has,
slowed to start in seconds; the people and the work are invented."""
import json, subprocess, sys, threading, time
from pathlib import Path
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import acpcoding, agents, clipool, general, session_artifacts, terminal
from taskuary.store import MemoryStore
from tests.waiting import until

pytestmark = pytest.mark.acp            # the fake adapter is this file's own (conftest.no_real_acp_adapters)
HERE = Path(__file__).parent
FAKE_ACP, FAKE_CLAUDE = [sys.executable, str(HERE / 'fake_acp_server.py')], str(HERE / 'fake_claude.py')
KINDS = ['general', 'api', 'acp', 'pty']
STATES = ['never', 'rest', 'midturn', 'idled', 'ended', 'restart', 'closed']
LINE = 'can you check the totals and then merge it in'


class Brain:
    "An API card's model (apiagent's plain road): slow to answer, its answer naming what it was asked last."
    def __call__(self, system, user, **kw):
        time.sleep(1.5)                                 # the sleep is the point: a model slow enough that a read lands mid-turn
        return f"Answered: {user.strip().splitlines()[-1][:200]}"


@pytest.fixture
def world(tmp_path, monkeypatch, request):
    kind = request.param
    (tmp_path / 'artifacts').mkdir()
    monkeypatch.setattr(session_artifacts, 'root', lambda: tmp_path / 'artifacts')
    s = MemoryStore()
    monkeypatch.setattr(general, 'idle_for', lambda: 3600)
    if kind in ('acp', 'pty'):
        repo = tmp_path / 'ledger'; repo.mkdir()
        (repo / 'totals.py').write_text('def total(a, tax):\n    return a + tax\n', encoding='utf-8')
        git = lambda *a: subprocess.run(['git', '-C', str(repo), *a], check=True, capture_output=True)
        git('init', '-q'); git('config', 'user.name', 'Alex Doyle'); git('config', 'user.email', 'alex@northwind.example')
        git('add', '.'); git('commit', '-qm', 'start')
        s.set_setting(agents.DEV_MODE, '1', 'owner')
        prof = {'cmd': 'claude', 'acp_cmd': FAKE_ACP, 'cwd': str(repo)} if kind == 'acp' else {'cmd': sys.executable, 'args': [str(HERE / 'fake_tui.py')], 'cwd': str(repo)}
        s.upsert_agent('coding', 'coding', 'cli', json.dumps(prof))
        tid = s.create_task({'Title': 'Comment the ledger totals', 'Kind': 'coding', 'Status': 'in_progress'}, 'owner')
        monkeypatch.setattr(agents, '_resolve_cmd', lambda name: [FAKE_ACP[0]])
        monkeypatch.setattr(terminal, 'pretrust', lambda *a, **k: False)
        monkeypatch.setenv('FAKE_ACP_THINK', '1.5')
    else:
        tid = s.create_task({'Title': 'Research the vendor', 'Kind': 'general', 'Status': 'open'}, 'owner')
        if kind == 'general':
            conn = {'cmd': 'claude', 'args': ['-p', '--dangerously-skip-permissions', '--output-format', 'stream-json', '--verbose']}
            s.upsert_agent('claude', 'general', 'cli', json.dumps(conn))
            # ...on the argv road its stand-in speaks (tests/fake_claude.py): this file is marked `acp` for its coding cells, which lifts conftest's
            # no_real_acp_adapters - and a CI runner then started the real claude adapter for the chat, whose connect never answered (CI, 2026-11-10)
            from taskuary import clis
            monkeypatch.setattr(clis, 'ADAPTERS', {})
            monkeypatch.setattr(agents, 'connection_brains', lambda store, cfg=None: [('claude', conn)])
            monkeypatch.setattr(agents, '_resolve_cmd', lambda name: [sys.executable, FAKE_CLAUDE])
            for k, v in (('FAKE_CLAUDE_SPAWN', '1.5'), ('FAKE_CLAUDE_THINK', '1.0'), ('FAKE_CLAUDE_TPS', '2000')):
                monkeypatch.setenv(k, v)
            s.set_setting('assistant_ai', 'cli:claude', 'owner')
        else:
            from taskuary import browserview, llm
            opt = {'pick': 'connector:1', 'label': 'Northwind AI', 'model': '', 'type': 'openai'}
            monkeypatch.setattr(general, 'provider_options', lambda store: [opt])
            monkeypatch.setattr(general, 'default_pick', lambda store, task=None, level=True: 'connector:1')
            monkeypatch.setattr(llm, 'build_llm', lambda *a, **k: Brain())
            monkeypatch.setattr(browserview, 'installed', lambda: False)
            monkeypatch.setattr(browserview, 'can_set_up', lambda: False)
    from taskuary import server
    with mock.patch.dict(terminal.SESSIONS, {}, clear=True), mock.patch.object(server, 'store', s):
        yield kind, s, tid, TestClient(server.app)
        for t in list(terminal.SESSIONS.values()):
            try: t.close()
            except Exception: pass
    general.IDLED.pop(tid, None); acpcoding.IDLED.pop(tid, None); general.answered(tid, every=True)
    clipool.close('')


def read(kind, c, tid) -> dict:
    "The payload the page polls, as {lines: [the owner's lines in order], after: [what the agent said after the last of his], working, at}."
    if kind in ('general', 'api'):
        # ...whether a turn works, and its clock, are the chat's one answer - read BEFORE the lines: a turn that ends between the two reads is
        # still at work in this one, its answer not yet in what was read
        w = c.get(f'/api/tasks/{tid}/conversation').json()
        d = c.get(f'/api/tasks/{tid}/assistant').json()
        msgs = d['messages']
        said = [m for m in msgs if m['role'] == 'user' and not m.get('brief')]
        text = lambda m: ''.join(x.get('text', '') for x in m['content'])
        lines = [text(m) for m in said] + [w['text'] for w in d['waiting']]
        last = max((i for i, m in enumerate(msgs) if m['role'] == 'user' and text(m) == LINE), default=None)
        after = [text(m) for m in msgs[last + 1:] if m['role'] == 'assistant'] if last is not None else []
        before = [text(m) for m in msgs[:last] if m['role'] == 'assistant' and str(m.get('createdAt') or '') > str(said[-1].get('createdAt'))] if last is not None else []
    else:
        # ...a coding task's chat is the one list every chat reads (the owner, 2026-11-25): what the log drew, then what waits by the box
        d = c.get(f'/api/tasks/{tid}/conversation', params={'level': 'everything'}).json()
        items = d['items']
        words = lambda t: t.get('text') or ''.join(x.get('text') or '' for x in t.get('steps') or [] if x.get('k') == 'said')
        lines = [x['text'] for x in items if x['kind'] == 'line'] + [p['text'] for p in d['pending'] if p['kind'] == 'line']
        last = max((i for i, x in enumerate(items) if x['kind'] == 'line' and x['text'] == LINE), default=None)
        after = [w for x in items[last + 1:] if x['kind'] == 'turn' and (w := words(x))] if last is not None else []
        before = []
        return {'lines': lines, 'after': after, 'before': before, 'working': d['working'], 'at': d['started']}
    return {'lines': lines, 'after': after, 'before': before, 'working': w['working'], 'at': w['started']}


def answered(r) -> bool: return any(a.strip() and ('heard:' in a or 'Looking.' not in a) for a in r['after'])     # a chat's answer; an ACP turn's last words


def first_turn(kind, s, tid, c, wait=True):
    "A turn before his line, on the same road: the task's agent up and once at work."
    c.post(f'/api/tasks/{tid}/assistant/messages', json={'text': 'look at the totals first'}, timeout=120) if wait else \
        threading.Thread(target=lambda: c.post(f'/api/tasks/{tid}/assistant/messages', json={'text': 'look at the totals first'}), daemon=True).start()
    # ...a setup wait, not the thing under test: a slow runner starting the stand-in adapter for the first time took over a minute (CI's macOS)
    if wait: assert until(lambda: not read(kind, c, tid)['working'], 240), 'the first turn ended'
    else: assert until(lambda: read(kind, c, tid)['working'] and general._live_of(tid) is not None, 30)


def put_in(state, kind, s, tid, c, monkeypatch):
    if state == 'never': return
    first_turn(kind, s, tid, c, wait=state != 'midturn')
    t = general._live_of(tid)
    if state == 'idled':
        monkeypatch.setattr(general, 'idle_for', lambda: 0); t.last -= 100
        # ...once the first turn's permission ask is settled on a busy machine: a session asking is never idled out (idle_why)
        assert until(lambda: t.idle_why() == '', 15) and t.idle_out(), t.idle_why()
        monkeypatch.setattr(general, 'idle_for', lambda: 3600)
    if state in ('ended', 'restart', 'closed'):
        t.close(); general.drop_session(tid); terminal.SESSIONS.pop(t.sid, None)
    if state == 'restart':                    # a new process: nothing in memory but the store
        general.IDLED.clear(); acpcoding.IDLED.clear(); general.answered(tid, every=True)
    if state == 'closed': s.update_task(tid, {'Status': 'done'}, 'owner')


@pytest.mark.parametrize('state', STATES)
@pytest.mark.parametrize('world', KINDS, indirect=True)
def test_a_typed_line_is_his_once_and_at_work_from_the_press_to_the_answer(world, state, monkeypatch):
    kind, s, tid, c = world
    if kind == 'pty': pytest.skip("a pane's turns are read from its CLI's own log, which the stand-in TUI does not write: see the report")
    put_in(state, kind, s, tid, c, monkeypatch)
    pressed = time.time()
    posted = threading.Thread(target=lambda: c.post(f'/api/tasks/{tid}/assistant/messages', json={'text': LINE}, timeout=120), daemon=True)
    posted.start()
    assert until(lambda: LINE in read(kind, c, tid)['lines'], 5), 'his line is kept by the time a read comes'
    bad, ats, end = [], [], time.time() + 60
    while time.time() < end:
        r = read(kind, c, tid)
        if answered(r): break
        # ...mid-turn, the turn at work finishes first, its answer over his line: what may never stand there is the turn HE asked for
        if r['lines'].count(LINE) != 1 or not r['working'] or (r['before'] and state != 'midturn'): bad.append((round(time.time() - pressed, 2), r['lines'].count(LINE), r['working'], r['before']))
        if r['at']: ats.append(r['at'])
        time.sleep(0.05)                                # the sleep is the point: the beat between samples of every payload from press to answer
    assert answered(r), f'the line was answered: {r}'
    assert bad == [], f'from the press to the answer the payload said (s, times his line, working, new turn before it): {bad[:6]}'
    if state != 'midturn':
        assert ats and len(set(ats)) == 1 and abs(ats[0] - pressed) < 3.0, f'the turn runs from the press, its clock never moving: {sorted(set(ats))[:4]} vs {pressed}'
    else: assert ats == sorted(ats), 'the clock never runs backwards'
    assert s.get_task(tid)['Status'] in ('open', 'in_progress')
    if state == 'closed':
        acts = [r['Action'] for r in s._rows("SELECT Action FROM audit WHERE EntityType='task' AND EntityId=?", (tid,))]
        assert 'reopened_by_typing' in acts and 'continue-session' not in acts, acts     # one reopen, by one rule, whichever agent


@pytest.mark.parametrize('world', ['acp'], indirect=True)
def test_a_coding_line_waiting_is_named_by_the_page_s_own_id_wherever_it_waits(world, monkeypatch):
    # the browser walk, 2026-11-10: a line typed after a coding session ended stood twice on the page, both "held" - while the session held it for
    # its next turn the payload named it by its kept row's id (`line`: 6), where the page knows a line by the name it sent it under (line_id)
    kind, s, tid, c = world
    put_in('ended', kind, s, tid, c, monkeypatch)
    threading.Thread(target=lambda: c.post(f'/api/tasks/{tid}/assistant/messages', json={'text': LINE, 'line_id': 'held-7'}, timeout=120), daemon=True).start()
    seen, end = [], time.time() + 60
    while time.time() < end and not answered(r := read(kind, c, tid)):
        d = c.get(f'/api/tasks/{tid}/conversation').json()
        seen += [p for p in d['items'] + d['pending'] if p['kind'] == 'line' and p['text'] == LINE]
        time.sleep(0.05)                                # the sleep is the point: the beat between samples of his line while it waits
    assert seen and all(p['id'] == 'held-7' for p in seen), {p['id'] for p in seen}


def test_a_card_his_question_set_aside_gives_one_way_on_his_answer_first():
    # live shape: he asked "did you use the key in Downloads?" under the waiting reply; the call's answer said both "propose puts it in front of
    # him again" and "answer his line in your words" - the agent re-raised the reply with its answer only in the card's note
    import json, time
    from taskuary import agenttools, chatlog, general, proposals
    from taskuary.store import MemoryStore
    s = MemoryStore()
    tid = s.create_task({'Title': 'Vendor upload', 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 'owner')
    s.add_review({'TaskId': tid, 'Kind': 'draft_reply', 'Status': 'pending', 'Origin': 'agent', 'Reason': 'r', 'DraftText': 'Which username should we use?'})
    s.add_comment(tid, 'owner', general.USER_TYPE, 'did you use the key in Downloads?')
    proposals.set_aside_drafts(s, tid, before=time.time() + 1)
    chatlog.logged(s, tid)
    [r] = s._rows('SELECT * FROM review WHERE TaskId=?', (tid,))
    got = json.loads(agenttools.came(s, [r['ReviewId']], 'He wrote: did you use the key in Downloads?'))
    assert set(got) == {'not_done', 'next', 'review'} and 'set aside by his line: "did you use the key in Downloads?"' in got['not_done'], got


def test_his_long_line_answering_a_question_card_reaches_the_call_whole_once():
    # live shape (a HIPAA AI walk): he answered a question card with a long typed line; the call's answer cut it near 300 characters with "…",
    # and the agent raised a new card asking him again for what he had said
    import json, threading
    from taskuary import agenttools, events, presswait, proposals
    from taskuary.store import MemoryStore
    s = MemoryStore()
    tid = s.create_task({'Title': "Today's post", 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 't')
    agenttools.call(s, tid, 'ask_owner', {'questions': [{'question': 'What idea would you like to post about?'}]}, {})
    [r] = proposals.asks_waiting(s, tid); rid = r['ReviewId']
    th = threading.Thread(target=presswait.hold, args=([rid], lambda: (s.get_review(rid) or {}).get('Status') != 'pending'), kwargs={'timeout': 10, 'at': (s, tid)})
    th.start(); until(lambda: presswait.holding(rid), 5)
    line = ' '.join(f'Point {i}: the team at Northwind said the review took too long because there were too many commits in one go.' for i in range(1, 9))
    assert proposals.by_line(s, tid, line) == [rid]; th.join(10)
    got = json.loads(agenttools.came(s, [rid], events.render(events.pending(s, tid), fresh=True)))
    told = json.dumps(got, ensure_ascii=False)
    assert line in got['done'] and told.count(line) == 1 and '…' not in told, got


def test_a_file_in_his_answer_to_a_held_question_card_reaches_the_call_that_waits(monkeypatch):
    # the call that waits is answered by the review's kept result; the kept line, with its file, is told to nobody besides
    import json, threading
    from fastapi.testclient import TestClient
    from taskuary import agenttools, config, events, general, presswait, proposals, server
    from taskuary.store import MemoryStore
    s = MemoryStore(); monkeypatch.setattr(server, 'store', s)
    tid = s.create_task({'Title': "Today's post", 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 't')
    agenttools.call(s, tid, 'ask_owner', {'questions': [{'question': 'What idea would you like to post about?'}]}, {})
    [r] = proposals.asks_waiting(s, tid); rid = r['ReviewId']; c = TestClient(server.app)
    d = config.home() / 'attachments'; d.mkdir(parents=True, exist_ok=True); f = d / 'review-notes.txt'; f.write_text('Too long.')
    th = threading.Thread(target=presswait.hold, args=([rid], lambda: (s.get_review(rid) or {}).get('Status') != 'pending'), kwargs={'timeout': 10, 'at': (s, tid)})
    th.start(); until(lambda: presswait.holding(rid), 5)
    shown = c.get(f'/api/tasks/{tid}/conversation').json()['answers']; assert shown == f'rv{rid}', 'what his box says it answers'
    monkeypatch.setattr(general, 'say_line', lambda *a, **k: None)
    assert c.post(f'/api/tasks/{tid}/assistant/messages', json={'text': 'The review took too long', 'target': shown, 'attachments': [str(f)], 'line_id': 'l-f'}).status_code == 200
    th.join(10); told = agenttools.came(s, [rid], events.render(events.pending(s, tid), fresh=True))
    assert 'The review took too long' in told and 'review-notes' in told, told
