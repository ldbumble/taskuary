"""A big task opens in a beat: the owner, 2026-11-01 - a rail row clicked drew a spinner with the task's title in an empty frame for
seconds before its page came up ("this still happens"). The task was a long WhatsApp group: many lines, files, agent runs, saved
sessions, drafts. Its read (GET /api/tasks/{id}) judged where the task's words came from (origin.of_task) one line at a time, and for
each line asked the database whether the owner had answered that person - a query that tried every pair of lines in the chat against
the lines between them. 200 lines took 1.4-2 s; 1,500 did not finish in twelve minutes. Here: a synthetic home of that shape, built once.
Invented people throughout."""
import sqlite3, threading
from datetime import datetime, timedelta

import pytest

from taskuary import chatlog, origin, senders, server, terminal
from taskuary.store import MemoryStore, SQLiteStore
from tests.waiting import until

LINES = 1500
# COUNTED, NEVER TIMED (the owner, 2026-12-11: "Test the code not the speed"): an open's reads of the store, never its milliseconds. A warm
# open read 152 (the worked home) and 160 (the heavy one) on 2026-12-11, a first open 221: a read per line or per card is hundreds over
WARM = 190
WHO = [('Erin Blake', '15550001@s.whatsapp.net'), ('Gail Moreno', '15550002@s.whatsapp.net'), ('Ray Colton', '15550003@s.whatsapp.net')]


def _seed(s, n=LINES, conv='grp-site-ops'):
    "One WhatsApp group on one task: three people and the owner, a photo every fifth line, drafts, notes, twenty runs and saved sessions."
    now = datetime.now()
    tid = s.create_task({'Title': 'Site ops: the walk-in cooler', 'Status': 'open', 'Kind': 'general', 'Source': 'whatsapp'}, 'fixture')
    for j in range(n):
        # Erin, Gail, Ray, then the owner: only Ray is answered (somebody speaks between the others and the owner) - so the task is a
        # stranger's, found on its first line
        mine = j % 4 == 3
        name, addr = ('Alex Doyle', 'alex@northwind.example') if mine else WHO[j % 4 % 3]
        mid = s.add_message({'TaskId': tid, 'Status': 'context' if mine else 'routed', 'Channel': 'whatsapp', 'ExternalId': f'wa-{conv}-{j}',
                             'Subject': 'Site ops', 'FromName': name, 'FromEmail': addr, 'SourceName': 'alex@northwind.example',
                             'BodyText': f'line {j} about the walk-in cooler ' * 8, 'SentAt': (now - timedelta(minutes=n - j)).strftime('%Y-%m-%d %H:%M:%S'),
                             'ConversationId': conv, 'Direction': 'out' if mine else 'in'})
        s.add_route(mid, tid, 'create' if j == 0 else 'attach', None, 'same chat', [], 'triage', verdict={'intent': 'task', 'summary': 'the cooler'})
        if j % 5 == 0: s.add_attachment({'MessageId': mid, 'Name': f'photo{j}.jpg', 'ContentType': 'image/jpeg'})
    for k in range(40):
        s.add_review({'TaskId': tid, 'MessageId': mid, 'Status': 'sent' if k else 'pending', 'Kind': 'draft', 'Reason': 'drafted', 'DraftText': 'a draft ' * 50})
    for k in range(150): s.add_comment(tid, 'agent', 'agent', f'note {k} ' * 40)
    for k in range(20):
        rid = s.start_run(tid, 'general', 'go ' * 50, 'fixture'); s.update_run(rid, {'Status': 'done'}, finished=True)
        s.add_transcript(tid, f'sid-{k}', 'turn text ' * 20000, agent='general', ext_id=f'ext-{k}', brain='claude')
    s.save_session(tid, 'cli:claude', '', 'native', 'ctx')
    return tid


@pytest.fixture(scope='module')
def home(tmp_path_factory):
    path = str(tmp_path_factory.mktemp('big-task') / 'home.db')
    s = SQLiteStore(path); s.set_setting('calendar_enabled', '0', 'fixture')
    # ...written as one transaction: a commit per row took 33 s of the first test's minute on a Windows runner, and once all of it (nightly 2026-12-27)
    with s.one_write(): tid = _seed(s)
    s.close()
    return path, tid


@pytest.fixture
def big(home, tmp_path, monkeypatch):
    path = str(tmp_path / 'open.db')
    with sqlite3.connect(home[0]) as src, sqlite3.connect(path) as dst: src.backup(dst)
    s = SQLiteStore(path)
    monkeypatch.setattr(server, 'store', s)
    monkeypatch.setattr(terminal, 'live_sessions', lambda **kw: [])
    yield s, home[1]
    s.close()


def _counted(s):
    "Every read the store makes from here on, counted."
    n, rows = [0], s._rows
    s._rows = lambda *a, **kw: n.__setitem__(0, n[0] + 1) or rows(*a, **kw)
    return n


def test_its_read_asks_the_database_a_bounded_number_of_times(big):
    """No question per line: the files, the verdicts, the senders and the calendar are each read once for the whole task."""
    s, tid = big
    n = _counted(s); server.task_detail(tid)
    # ...a few reads a TASK costs are no read a line costs: what the chat moved past and the line of cards (cardqueue) are asked once a page
    # read, ~20 reads - the bound had been 147 of 150 before them, no room for anything asked once
    # ...raised for the card.view re-read; folded back by storing card state on the row (next change) - 343 on CI, the same at 300 lines and
    # 1,500 (a read per CARD, 40 here, never per line): was LINES / 8
    assert n[0] < 360, f'{n[0]} reads for {LINES} lines'


def test_judging_a_long_group_per_person_says_what_judging_it_per_line_says():
    """origin.of_task asks each person's history once (store._witnessed) and stops at the first stranger. The edge it has to keep: the
    owner answered someone exactly once - that line is not its own witness, every other line of theirs is."""
    s = MemoryStore(); s.set_setting('owner_email', 'alex@northwind.example', 't')
    tid = s.create_task({'Title': 'Site ops', 'Status': 'open', 'Kind': 'reply', 'Source': 'whatsapp'}, 't')
    line = lambda who, **kw: s.add_message({'TaskId': tid, 'Channel': 'whatsapp', 'ConversationId': 'grp', 'SourceName': 'team', 'FromName': who,
                                            'FromEmail': who.split()[0].lower() + '@s.whatsapp.net', 'BodyText': 'y', 'Status': 'routed', **kw})
    mine = lambda: line('Alex Doyle', Status='context', Direction='out')
    once = line('Paula Vance'); mine(); line('Paula Vance'); line('Paula Vance')      # answered once: that line, and only it, proves it
    line('Omar Keller'); mine(); line('Omar Keller'); mine()                            # answered twice
    per_line = {m['MessageId']: origin.of_message(s, m) for m in s.list_messages(tid)}
    memo = {}
    assert {m['MessageId']: origin.of_message(s, m, memo) for m in s.list_messages(tid)} == per_line
    assert per_line[once][0] == 'stranger' and all(v[0] in ('trusted', 'owner') for k, v in per_line.items() if k != once)
    assert origin.of_task(s, tid)[0] == 'stranger'
    # ...and each person is asked once, however many lines they wrote: past Paula's one witness everyone is trusted, every line judged
    # ...counted once the chat log's worker has judged what the lines queued (chatlog._job - origin.judge reads the same store, a beat later)
    from taskuary import chatlog
    assert chatlog.settled(30)
    n = _counted(s); origin.of_task(s, tid, s.list_messages(tid)[1:])
    assert n[0] < 12, f'{n[0]} reads for 7 lines from 2 people'
    line('Omar Keller'); line('Omar Keller'); line('Omar Keller'); mine()
    assert chatlog.settled(30)
    n[0] = 0; origin.of_task(s, tid, s.list_messages(tid)[1:])
    assert n[0] < 12, f'{n[0]} reads for 11 lines from 2 people'


def test_a_long_chat_everyone_on_it_trusted_is_judged_per_person():
    """No stranger to stop at: every line is judged, and each of the three people is still asked once (the memo), not once a line."""
    s = MemoryStore(); s.set_setting('owner_email', 'alex@northwind.example', 't')
    tid = s.create_task({'Title': 'Site ops', 'Status': 'open', 'Kind': 'reply', 'Source': 'whatsapp'}, 't')
    for j in range(600):
        mine = j % 2
        name, addr = ('Alex Doyle', 'alex@northwind.example') if mine else WHO[j // 2 % 3]
        s.add_message({'TaskId': tid, 'Channel': 'whatsapp', 'ConversationId': 'grp', 'SourceName': 'team', 'FromName': name, 'FromEmail': addr,
                       'BodyText': 'y', 'Status': 'context' if mine else 'routed', 'Direction': 'out' if mine else 'in'})
    from taskuary import chatlog
    assert chatlog.settled(30)          # ...the worker's judging of what the lines queued reads the same store: counted only once it is done
    n = _counted(s)
    assert origin.of_task(s, tid)[0] == 'trusted'
    assert n[0] < 30, f'{n[0]} reads for 600 lines from 3 people'


def test_the_owner_s_first_line_after_theirs_is_the_one_that_counts():
    """talked_with's 'answered', read from the owner's first line after each of theirs, finds what reading every later line found."""
    s = MemoryStore()
    line = lambda who, **kw: s.add_message({'Channel': 'whatsapp', 'ConversationId': 'grp', 'SourceName': 'team', 'FromName': who,
                                            'FromEmail': '', 'BodyText': 'y', 'Status': 'routed', **kw})
    mine = lambda: line('Alex Doyle', Status='context', Direction='out')
    line('Gail Moreno'); line('Erin Blake'); mine(); mine(); line('Ray Colton'); mine()
    assert s.talked_with('whatsapp', 'gail moreno') is None          # Erin spoke between Gail and every line of the owner's after
    assert s.talked_with('whatsapp', 'erin blake') == 'answered'
    assert s.talked_with('whatsapp', 'ray colton') == 'answered'
    assert senders.known(s, {'channel': 'whatsapp', 'from_name': 'Ray Colton', 'conversation_id': 'grp'})[0]


def test_its_read_carries_the_newest_lines_whole_and_the_rest_as_who_and_when(big):
    """The load run, 2026-11-24: a 2,000-line chat's task read was 2 MB and 6-16 s, polled every 3 s beside the conversation its chat is drawn
    from. The newest lines and each conversation's first ride whole; the rest as who, where and when, counted - and all of them on `whole`."""
    import json
    s, tid = big
    cut, whole = server.task_detail(tid), server.task_detail(tid, whole=True)
    full = [m for m in cut['messages'] if not m.get('stub')]
    assert len(cut['messages']) == len(whole['messages']) == LINES and cut['messagesCut'] == LINES - len(full)
    assert len(full) <= server.KEEP_MESSAGES + 2 and full[-1]['MessageId'] == whole['messages'][-1]['MessageId']
    assert full[0]['MessageId'] == whole['messages'][0]['MessageId'], "the conversation's first line, whole: Came from opens on it"
    assert all(set(m) <= {*server._STUB, 'BodyText', 'stub'} for m in cut['messages'] if m.get('stub'))
    assert len(json.dumps(cut, default=str)) < len(json.dumps(whole, default=str)) / 2
    assert (cut['origin'], cut['repeats'], cut['earlier']) == (whole['origin'], whole['repeats'], whole['earlier']), 'facts read off every line'
    assert 'messagesCut' not in whole and len(cut['routes']) < len(whole['routes'])


def test_its_chat_reads_each_line_s_route_by_the_line(big):
    """The chat's mail (general.JOINED) found each line's route through the task's index: every route of the task read for every line, the
    square of the chat - 0.5 s a read at 2,000 lines, on every poll. By the line's own index it is one look a line."""
    from taskuary import general
    s, tid = big
    with s.lock: plan = ' '.join(str(tuple(r)) for r in s.cx.execute('EXPLAIN QUERY PLAN ' + general.JOINED, (tid,)))
    assert 'idx_route_message' in plan and 'idx_route_task' not in plan, plan


def test_its_chat_is_built_with_the_writer_s_lock_free(big):
    """The load run, 2026-11-24: the chat of a 2,000-line task was read and built under the writer's lock on every poll - 243 s of it in 13 min,
    every triage write and press queued behind. Read on one reader snapshot, it is built with the lock free for any other thread."""
    import threading
    from taskuary import chatlog
    s, tid = big
    chatlog.serve(s, tid)
    free, item = [], chatlog._item
    def built(r):
        if not free:
            t = threading.Thread(target=lambda: free.append(s.lock.acquire(blocking=False) and (s.lock.release() or True))); t.start(); t.join()
        return item(r)
    with pytest.MonkeyPatch.context() as mp:
        # ...built again, not the build the first read kept by its name (chatlog.read)
        mp.setattr(chatlog, '_item', built); mp.setattr(chatlog, '_BUILT', {}); got = chatlog.serve(s, tid)
    # ...and every line of the group is in it: the newest as they came, the older ones on the next as its chain (chatlog._chain)
    mids = {m for x in got['items'] if x['kind'] == 'arrival' for m in [x.get('mid'), *[e.get('mid') for e in x.get('earlier') or []]] if m}
    assert free == [True] and len(mids) >= LINES / 2


def test_its_chat_reads_what_came_in_off_the_writer(big):
    """The load run, 2026-11-24 (after the fix above): what came in since was found by reading every arrival of the chat, bodies and all, on
    the writer's connection under its lock - 312 holds, 66 s of it in 15 min with one 2,000-line chat open. None of the chat's reads go there."""
    from taskuary import chatlog
    s, tid = big
    chatlog.serve(s, tid)
    seen, cx = [], s.cx
    class Spy:
        def __getattr__(self, k): return getattr(cx, k)
        def execute(self, q, *a): seen.append(q); return cx.execute(q, *a)
    s.cx = Spy()
    try: chatlog.serve(s, tid)
    finally: s.cx = cx
    assert not [q for q in seen if 'FROM chatlog' in q and q.lstrip().upper().startswith('SELECT') and "Kind='arrival'" in q], seen




# ── OPENING A TASK IS ONE READ (the owner, 2026-12-03: "opening a task is just loading a transcript. There should not be anything else. Design
# of this was terrible obviously.."). Measured on the shape below (300 chat rows, 20 cards, a 30-mail thread) on a running app: a rail click
# asked the task, its chat and its agent's state side by side, then the chat asked both again on mount, with a sign-of-life post and the
# CLI checks beside them - 10 reads of the task, 110-180 ms each queued on the store, the chat drawn ~1.1 s after the press. Now one read.

def _transcript(s):
    """A long-running task as it stands: Erin's 30-mail thread, 20 turns of his line and the agent's work (~300 chat rows), and 20 cards - 19
    pressed or dismissed and settled, the newest waiting on him. Invented people."""
    import time as _t
    from taskuary import chatlog, conversation, general
    s.set_setting('owner_email', 'alex@northwind.example', 'fixture')
    tid = s.create_task({'Title': 'Vendor renewal with Erin', 'Kind': 'general', 'Status': 'in_progress', 'Source': 'email'}, 'owner')
    now, mids = datetime.now() - timedelta(hours=40), []
    for j in range(30):
        mine = not j % 2                   # ...he wrote first: Erin is someone he answers, never a stranger's words held from him
        mids.append(s.add_message({'TaskId': tid, 'ExternalId': f'rn-{j}', 'Channel': 'email', 'ConversationId': 'renewal',
                                   'FromName': 'Alex Doyle' if mine else 'Erin Blake', 'FromEmail': 'alex@northwind.example' if mine else 'erin@vendor.example',
                                   'ToEmail': 'erin@vendor.example' if mine else 'alex@northwind.example', 'Subject': 'Re: Renewal terms',
                                   'BodyText': f'Message {j} about the renewal terms. ' * 12, 'SentAt': (now + timedelta(minutes=80 * j)).strftime('%Y-%m-%d %H:%M:%S'),
                                   'Status': 'context' if mine else 'routed', 'Direction': 'out' if mine else 'in'}))
    for k in range(20):
        conversation.hear(s, tid, turn=True)
        sid, line = f'sid{k}', f'Look at point {k} of the terms and draft what we say to Erin.'
        s.add_comment(tid, 'owner', general.USER_TYPE, line, line_id=f'l-{k}')
        chatlog.put(s, tid, 'line', f'l-{k}', {'text': line, 'at': _t.time()})
        chatlog.put(s, tid, 'turn', f't:{sid}', {'started': _t.time(), 'sid': sid, 'text': ''}, state='working', src=f'sid:{sid}')
        for i in range(9):
            chatlog.step(s, tid, sid, f'c{i}', {'k': 'tool', 'name': 'read', 'what': f'Read the price sheet part {i}'} if i % 3 else
                         {'k': 'said', 'text': f'Point {k}.{i}: the price moves {i} percent.'}, state='completed')
        rid = s.add_review({'TaskId': tid, 'MessageId': mids[-2], 'Kind': 'draft_reply', 'Status': 'pending', 'Channel': 'email', 'Origin': 'agent',
                            'DraftText': f'Hi Erin, on point {k}: we accept the terms as written. Alex'})
        chatlog.advance(s, tid)
        if k < 19:
            s.decide_review(rid, 'sent' if k % 3 else 'rejected', None, 'owner'); chatlog.advance(s, tid)
            chatlog.update(s, tid, f't:{sid}', state='done', text=f'Done with point {k}.')
    return tid


@pytest.fixture
def transcript(tmp_path, monkeypatch):
    s = SQLiteStore(str(tmp_path / 'open.db')); s.set_setting('calendar_enabled', '0', 'fixture')
    tid = _transcript(s)
    monkeypatch.setattr(server, 'store', s)
    monkeypatch.setattr(terminal, 'live_sessions', lambda **kw: [])
    from taskuary import chatlog
    assert chatlog.settled(30)          # ...the pass its writes queued is through: owed still, the first open runs it (chatlog.owed) and is counted with it
    yield s, tid
    s.close()


def test_opening_a_task_is_one_read_of_its_transcript_and_its_waiting_card(transcript, monkeypatch):
    """The open read answers the task's header, its chat and its agent's state at once - reading what was written: it runs no catch-up of the
    log inside it (the pass every write queues), asks no model and no network, works out only the card that still waits - the 19 settled
    ones are drawn as their rows keep them - and, once the task has been read (a first read settles what each turn left on him, for good:
    chatlog.left_on_him), writes nothing at all."""
    import requests
    from taskuary import card, chatlog, llm
    s, tid = transcript
    assert s._one("SELECT COUNT(*) AS n FROM chatlog WHERE TaskId=?", (tid,))['n'] >= 300
    def no(what): return lambda *a, **k: pytest.fail(f'the open read {what}')
    for mod, fn in ((llm, 'build_llm'), (llm, 'make_cli_llm')): monkeypatch.setattr(mod, fn, no('built a model client'))
    monkeypatch.setattr(requests.Session, 'request', no('went to the network'))
    monkeypatch.setattr(chatlog, 'catch_up', no('caught the log up inside it'))
    monkeypatch.setattr(chatlog, '_advance', no('recomputed the cards inside it'))
    asked, view = [], card.view
    monkeypatch.setattr(card, 'view', lambda st, r, *a, **k: asked.append(r.get('ReviewId')) or view(st, r, *a, **k))
    server.task_open(tid)
    asked.clear(); wrote = s._writes
    got = server.task_open(tid)
    assert s._writes == wrote, 'an open of a task read before writes nothing'
    assert got['task']['task']['TaskId'] == tid and got['conversation']['chat'].get('rev')      # ...the agent's state rides the chat's one read (server._chat_read)
    cards = [c for x in got['conversation']['items'] for c in ([x] if x['kind'] == 'card' else x.get('cards') or [])]
    assert len(cards) == 20 and [c['status'] for c in cards].count('pending') == 1, [c['status'] for c in cards]
    waits = next(c['review'] for c in cards if c['status'] == 'pending')
    assert set(asked) <= {waits}, f'cards worked out on open: {sorted(set(asked))} - only the one that waits is live'


def test_opening_a_task_reads_the_store_a_bounded_number_of_times(transcript):
    """One pass for all three: the settings and connections every part asks are read once (held_settings, readonce) - not three reads' worth."""
    from taskuary import chatlog
    s, tid = transcript
    server.task_open(tid); chatlog.settled(5)
    n = _counted(s); server.task_open(tid)
    one = n[0]
    n[0] = 0; server.task_detail(tid); server.conversation_list(tid); server.assistant_state(tid)
    assert one < n[0] and one < 200, f'{one} reads as one, {n[0]} as three'


# ── OPENING A TASK IS INSTANT (the owner, 2026-12-04: "loading of tasks still is not instant"). Measured on a copy of his store: a 664-row task
# with 46 cards opened in 460 ms every time and a 1,748-row one in 1.1 s, answers of 2.2-2.5 MB. Two causes: which AIs can run was worked out
# again by every brain lookup the open made - 124 asks of each AI card's harness, 558 card reads, 372 of its key decrypted to say it was ready -
# and every finished turn carried its command output, drawn shut behind its row, twice (its steps and its fold). Here: ~1,700 rows of that shape.

def _worked(s, turns=46, steps=34):
    """A long-running task on an AI card: 46 turns of his line, the agent's commands and words (each command's log 8 KB), a card each - 45
    settled, the newest waiting on him. Invented people."""
    import json as _j, time as _t
    from taskuary import chatlog, conversation, general
    s.set_setting('owner_email', 'alex@northwind.example', 'fixture')
    for typ, name in (('hipaa_ai', 'Gateway'), ('openai', 'OpenAI'), ('ollama', 'Local')):
        s.save_connector({'Type': typ, 'Name': name, 'ConfigJson': _j.dumps({'model': 'm-1'}), 'Secret': 'sk-not-real', 'Active': 1}, 'fixture')
    tid = s.create_task({'Title': 'Totals for Erin', 'Kind': 'general', 'Status': 'in_progress', 'Source': 'email'}, 'owner')
    mid = s.add_message({'TaskId': tid, 'Channel': 'email', 'FromName': 'Erin Blake', 'FromEmail': 'erin@vendor.example', 'Subject': 'Totals',
                         'BodyText': 'Can you send the totals?', 'Status': 'routed', 'Direction': 'in'})
    for k in range(turns):
        conversation.hear(s, tid, turn=True)
        sid = f'sid{k}'
        chatlog.put(s, tid, 'line', f'l-{k}', {'text': f'Run part {k} and tell Erin.', 'at': _t.time()})
        chatlog.put(s, tid, 'turn', f't:{sid}', {'started': _t.time(), 'sid': sid, 'text': ''}, state='working', src=f'sid:{sid}')
        for i in range(steps):
            chatlog.step(s, tid, sid, f'c{i}', {'k': 'said', 'text': f'Part {k}.{i} is done.'} if not i % 4 else
                         {'k': 'tool', 'name': 'shell', 'args': {'command': f'pytest part{i}'}, 'output': f'line {i} of the run log ' * 400 + '12 passed'},
                         state='completed')
        rid = s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft_reply', 'Status': 'pending', 'Channel': 'email', 'Origin': 'agent',
                            'DraftText': f'Hi Erin, part {k} is done. Alex'})
        chatlog.advance(s, tid)
        if k < turns - 1:
            s.decide_review(rid, 'sent' if k % 3 else 'rejected', None, 'owner'); chatlog.advance(s, tid)
            chatlog.update(s, tid, f't:{sid}', state='done', text=f'Part {k} is done.')
    s.save_session(tid, 'connector:1', '', 'native', 'ctx')
    return tid


@pytest.fixture(scope='module')
def worked_home(tmp_path_factory):
    path = str(tmp_path_factory.mktemp('worked') / 'home.db')
    s = SQLiteStore(path); s.set_setting('calendar_enabled', '0', 'fixture')
    tid = _worked(s); s.close()
    return path, tid


@pytest.fixture
def worked(worked_home, tmp_path, monkeypatch):
    from taskuary import harness
    path = str(tmp_path / 'open.db')
    with sqlite3.connect(worked_home[0]) as src, sqlite3.connect(path) as dst: src.backup(dst)
    s = SQLiteStore(path)
    monkeypatch.setattr(server, 'store', s)
    monkeypatch.setattr(terminal, 'live_sessions', lambda **kw: [])
    # ...its AI cards asked as on his computer (conftest turns the harness off): no CLI here, none installed by a test
    monkeypatch.setattr(harness, '_TRIED', set(harness.HARNESSES))
    yield s, worked_home[1]
    s.close()


def test_a_long_task_opens_in_a_beat_with_what_is_drawn_and_no_key_opened(worked, monkeypatch):
    """Which AIs run here is worked out once for the open (readonce), from the cards as listed - no key decrypted to say a card is ready - and
    the answer carries what is drawn: a finished turn's long outputs are fetched when he opens a row (chatlog.turn_outputs), never sent with it."""
    import json
    from taskuary import chatlog, harness, vault
    s, tid = worked
    assert s._one('SELECT COUNT(*) AS n FROM chatlog WHERE TaskId=?', (tid,))['n'] >= 1600
    server.task_open(tid); chatlog.settled(5)
    opened, asked, where = [], [], harness.where
    monkeypatch.setattr(vault, 'unseal', lambda v: opened.append(v) or v)
    monkeypatch.setattr(harness, 'where', lambda *a, **k: asked.append(a) or where(*a, **k))
    got = {**server.task_open(tid), 'conversation': server.conversation_list(tid)}        # ...with the older turns its open leaves to the next read (chatlog._part)
    n = _counted(s); server.task_open(tid); warm = n[0]
    assert not opened, f'{len(opened)} keys decrypted to open a task'
    assert len(asked) <= 3 * 4 * 4, f'each AI card\'s harness asked {len(asked)} times - once per card a page read, not once per brain lookup'
    size = len(json.dumps(got, default=str))
    # ...was 7.5 MB here (2.2 MB for his 664 rows): what is left is each row's own words, a few hundred bytes a row
    assert size < 700_000, f'the open answer is {size // 1024} KB'
    turns = [x for x in got['conversation']['items'] if x['kind'] == 'turn']
    assert all(len(st.get('output') or '') <= chatlog.SHORT for t in turns if t.get('state') not in chatlog.LIVE for st in t['steps']), 'a long output rode'
    assert not any('fold' in t for t in turns), 'the shut work rides once, as its steps'
    # ...and what was left out is the turn's to fetch, whole, by the place it names - the same output a row carried before
    row = int(turns[0]['more'].split('/')[-2])
    out, cut = server.turn_outputs(tid, row)['steps'], [st for st in turns[0]['steps'] if st.get('cut')]
    assert cut and set(out) == {st['id'] for st in cut} and all(len(out[st['id']]) < 3200 and out[st['id']].endswith('12 passed') for st in cut)
    assert server.turn_outputs(tid + 1, row)['steps'] == {}, "another task's turn answers nothing"
    assert warm < WARM, f'a warm open read the store {warm} times'


# ── OPENING A TASK IS ONE READ OF ITS STORED TRANSCRIPT (the owner, 2026-12-03, again 2026-12-04: "task loading is still slow"). Measured on a copy
# of his store, a 1,748-row task: the FIRST open 1.5-2.2 s, warm 0.26 s, 1.6 MB. The open asked which AI would run the task - and whether an AI
# card's harness was ready, which started its CLI to read its version and its settings, and wrote its settings files; it worked out, card by
# card, whether each held read was one the gate lets through now (every message's files listed again per card); and some turns still carried
# what their shut rows were drawn from - a Write's whole file, an Edit's old and new text. Here: ~1,700 rows and 60 cards of that shape.

def _heavy(s, turns=60, steps=26):
    """A long task on an AI card whose harness is a CLI: Erin's mail with its files, 60 turns of commands (8 KB logs) and files written and
    edited (each edit the whole file before and after), a card a turn (the newest waiting on him), and 20 held reads of its own mail's files
    his press never answered - ~1,700 rows.
    Invented people."""
    import json as _j, time as _t
    from taskuary import chatlog, conversation
    s.set_setting('owner_email', 'alex@northwind.example', 'fixture')
    card = s.save_connector({'Type': 'openai', 'Name': 'Northwind OpenAI', 'ConfigJson': _j.dumps({'model': 'm-1', 'harness': 'codex'}),
                             'Secret': 'sk-not-real', 'Active': 1}, 'fixture')
    s.save_connector({'Type': 'ollama', 'Name': 'Local', 'ConfigJson': _j.dumps({'model': 'm-1'}), 'Active': 1}, 'fixture')
    s.set_setting('general_agent_brain', f'connector:{card}', 'fixture')
    tid = s.create_task({'Title': 'Totals for Erin', 'Kind': 'general', 'Status': 'in_progress', 'Source': 'email'}, 'owner')
    mids = []
    for j in range(20):
        mids.append(s.add_message({'TaskId': tid, 'Channel': 'email', 'ExternalId': f'hv-{j}', 'FromName': 'Erin Blake', 'FromEmail': 'erin@vendor.example',
                                   'Subject': 'Totals', 'BodyText': f'Message {j}: can you send the totals? ' * 10, 'Status': 'routed', 'Direction': 'in'}))
        for a in range(3): s.add_attachment({'MessageId': mids[-1], 'Name': f'sheet{j}-{a}.xlsx', 'ContentType': 'application/octet-stream',
                                             'Path': f'/var/tmp/hv/{j}/sheet{a}.xlsx'})
    for k in range(turns):
        conversation.hear(s, tid, turn=True)
        sid = f'sid{k}'
        chatlog.put(s, tid, 'line', f'l-{k}', {'text': f'Run part {k} and tell Erin.', 'at': _t.time()})
        chatlog.put(s, tid, 'turn', f't:{sid}', {'started': _t.time(), 'sid': sid, 'text': ''}, state='working', src=f'sid:{sid}')
        for i in range(steps):
            body = ''.join(f'row_{i}_{r} = {r} * {k}\n' for r in range(600))
            st = ({'k': 'said', 'text': f'Part {k}.{i} is done.'} if not i % 5 else
                  # ...each edit as an ACP agent hands it: the whole file before and after (conversation.acp_of_trace)
                  {'k': 'tool', 'name': 'Write', 'args': {'file_path': f'/w/part{i}.py'}, 'file': f'/w/part{i}.py', 'output': 'ok',
                   'edit': {'whole': True, 'parts': [{'old': '', 'new': body}]}} if i % 5 == 1 else
                  {'k': 'tool', 'name': 'Edit', 'args': {'file_path': f'/w/part{i}.py'}, 'file': f'/w/part{i}.py', 'output': 'ok',
                   'edit': {'whole': True, 'parts': [{'old': body, 'new': body.replace(f'row_{i}_7 ', f'row_{i}_7 changed ')}]}} if i % 5 == 2 else
                  {'k': 'tool', 'name': 'shell', 'args': {'command': f'pytest part{i}'}, 'output': f'line {i} of the run log ' * 400 + '12 passed'})
            chatlog.step(s, tid, sid, f'c{i}', st, state='completed')
        rid = s.add_review({'TaskId': tid, 'MessageId': mids[-1], 'Kind': 'draft_reply', 'Status': 'pending', 'Channel': 'email', 'Origin': 'agent',
                            'DraftText': f'Hi Erin, part {k} is done. Alex'})
        chatlog.advance(s, tid)
        if k < turns - 1:
            s.decide_review(rid, 'sent' if k % 3 else 'rejected', None, 'owner'); chatlog.advance(s, tid)
            chatlog.update(s, tid, f't:{sid}', state='done', text=f'Part {k} is done.')
    # ...the held reads of its own mail's files: let through now, so never drawn and never settled - each one worked out on every read
    for j in range(20):
        s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'rejected', 'Origin': 'agent',
                      'DraftText': _j.dumps({'action': 'shell_act', 'sid': 'sid0', 'turn': j, 'command': f'cat /var/tmp/hv/{j}/sheet0.xlsx',
                                             'reads': [f'/var/tmp/hv/{j}/sheet0.xlsx'], 'cwd': '/var/tmp/hv', 'what': f'Read sheet{j}-0.xlsx'})})
    s.save_session(tid, f'connector:{card}', '', 'native', 'ctx')
    return tid


@pytest.fixture(scope='module')
def heavy_home(tmp_path_factory):
    path = str(tmp_path_factory.mktemp('heavy') / 'home.db')
    s = SQLiteStore(path); s.set_setting('calendar_enabled', '0', 'fixture')
    tid = _heavy(s); s.close()
    return path, tid


@pytest.fixture
def heavy(heavy_home, tmp_path, monkeypatch):
    """A copy of the home, opened as on his computer: harnesses on, the card's CLI installed here (a stand-in path), and every process start
    a failure - an open that starts one fails the test."""
    from taskuary import cliinstall, harness, spawn
    path = str(tmp_path / 'open.db')
    with sqlite3.connect(heavy_home[0]) as src, sqlite3.connect(path) as dst: src.backup(dst)
    s = SQLiteStore(path)
    monkeypatch.setattr(server, 'store', s)
    monkeypatch.setattr(terminal, 'live_sessions', lambda **kw: [])
    monkeypatch.setattr(harness, '_TRIED', set(harness.HARNESSES))
    monkeypatch.setattr(cliinstall, 'find', lambda name, *a, **k: str(tmp_path / name))
    # ...each card looked at as the app's start leaves it (harness.look_all_soon): what it found is kept
    for c in s.list_connectors():
        if harness._card(s, f"connector:{c['ConnectorId']}"): monkeypatch.setitem(harness._KNOWN, c['ConnectorId'], (harness._seen_as(s, c['ConnectorId'])[1], ''))
    started = []
    monkeypatch.setattr(spawn, '_started', lambda *a, **k: started.append((threading.current_thread().name, a)) or pytest.fail(f'a process was started: {a}'))
    # ...and the chat as no read in this process built it yet (chatlog.read keeps what it built by its name)
    monkeypatch.setattr(chatlog, '_BUILT', {})
    yield s, heavy_home[1], started
    s.close()


def _warm_imports():
    "What a running app has loaded already: a first open is the task's, not the process's (a small task opened first)."
    other = server.store.create_task({'Title': 'Warm', 'Kind': 'general', 'Status': 'open'}, 'owner')
    server.task_open(other)


def test_the_first_open_of_a_long_task_is_one_read_and_starts_nothing(heavy):
    """The first open answers from what is stored: no process started (an AI card's harness is read from its kept readiness, never asked), no
    routing worked out, the held reads judged once for the task, a finished turn's rows without what they wrote or ran - and in a beat."""
    import json
    from taskuary import chatlog
    s, tid, started = heavy
    assert s._one('SELECT COUNT(*) AS n FROM chatlog WHERE TaskId=?', (tid,))['n'] >= 1600
    _warm_imports(); chatlog.settled(5)
    n = _counted(s)
    got = server.task_open(tid)
    reads = n[0]
    chatlog.settled(5)
    n = _counted(s); server.task_open(tid); warm = n[0]
    got = {**got, 'conversation': server.conversation_list(tid)}        # ...with the older turns its open leaves to the next read (chatlog._part)
    size = len(json.dumps(got, default=str))
    assert not started
    # ...was 12.9 MB: what is left is each row's own words, ~130 bytes a finished row (the rows behind a shut fold still ride: their one line is
    # the page's, said from them)
    assert size < 400_000, f'the open answer is {size // 1024} KB: ' + ', '.join(f'{k} {len(json.dumps(v, default=str)) // 1024} KB' for k, v in got.items())
    turns = [x for x in got['conversation']['items'] if x['kind'] == 'turn']
    big = max(len(json.dumps(t, default=str)) for t in turns)
    assert big < 8_000, f'a finished turn rode with {big // 1024} KB'
    assert reads < 350, f'{reads} reads of the store for one open'
    assert warm < WARM and not started, f'a warm open read the store {warm} times'
    # ...and an edit's diff is its row's to fetch, whole, by the place its turn names - with the counts its row was drawn with
    t = next(t for t in turns if any((st.get('edit') or {}).get('cut') for st in t['steps']))
    cut = {st['id']: st['edit'] for st in t['steps'] if (st.get('edit') or {}).get('cut')}
    edits = server.turn_outputs(tid, int(t['more'].split('/')[-2]))['edits']
    assert set(edits) == set(cut) and all(edits[k].get('parts') and (cut[k]['plus'], cut[k]['minus']) == chatlog.edit_stat(edits[k])[:2] for k in cut)
    assert {(e['plus'], e['minus'], e.get('wrote', False)) for e in cut.values()} == {(600, 0, True), (1, 1, False)}


def test_a_card_never_looked_at_is_looked_at_on_the_clock_never_by_the_open(heavy, monkeypatch):
    """A card this run has not looked at yet (or changed since): the open answers at once from what is on disk and starts nothing (the owner,
    2026-12-08: a read starts nothing); the look - which asks its CLI - is the kept lists' clock's (harness.look_all_soon), on a thread of
    its own, its answer kept for the next read (harness.known)."""
    from taskuary import harness
    s, tid, started = heavy
    monkeypatch.setattr(harness, '_KNOWN', {})
    looked = []
    monkeypatch.setattr(harness, '_why_not', lambda st, cid: looked.append(threading.current_thread().name) or 'outdated:0.1')
    server.task_open(tid)
    assert not looked and not harness._LOOKING, 'the open started a look'
    harness.look_all_soon(s)
    until(lambda: harness._KNOWN)
    assert looked and all(n.startswith('harness-look-') for n in looked) and not started
    card = next(iter(harness._KNOWN))
    assert harness.ready(s, f'connector:{card}') == '', 'what the look found is what the next read says'


# ── THE OPEN'S READ MODEL (the owner, 2026-12-14: "Instant is the goal for every freaking button. Get this right once and for all"): a task at
# rest was read from nothing at every ask - the rail's read ahead, the pointer over its row, the press, and inside every Next and Back
def test_a_task_at_rest_is_read_once_and_answered_from_that_read_until_a_write_moves_it(transcript, monkeypatch):
    """Its open is read once and answered from that read, in the bytes it was encoded to, while its name stands (server._open_name) - and every
    write that an open reads moves the name: a line on the task, a mail, its card, its own row, a setting, a connection card. Never kept
    while anything of it is live."""
    import json
    s, tid = transcript
    server.task_open(tid); chatlog.settled(5)
    built, read = [], server._open_read
    monkeypatch.setattr(server, '_open_read', lambda t: built.append(t) or read(t))
    first = server.task_open(tid)
    assert first['name'] and len(built) <= 1, 'a task at rest is read, and named'
    built.clear()
    assert server.task_open(tid) == first and server.task_open(tid, ahead=True) == first and not built, 'read again with nothing written'
    assert json.loads(server.task_open_answer(tid, ahead=True).body) == first and not built, 'the page is answered in the bytes kept'
    rid = s._one("SELECT ReviewId FROM review WHERE TaskId=? AND Status='pending'", (tid,))['ReviewId']
    writes = {'a line on it': lambda: s.add_comment(tid, 'Erin Blake', 'human', 'The cooler is fixed.'),
              'a mail on it': lambda: s.add_message({'TaskId': tid, 'Status': 'routed', 'Channel': 'email', 'ExternalId': 'kept-1', 'Subject': 'Re: the cooler',
                                                     'FromName': 'Gail Moreno', 'FromEmail': 'gail@northwind.example', 'BodyText': 'Thanks - seen.', 'Direction': 'in'}),
              'its card': lambda: s.update_review_draft(rid, 'A new draft of the reply.', None),
              'its own row': lambda: s.update_task(tid, {'Title': 'Site ops: the walk-in cooler, fixed'}, 'owner'),
              'a setting': lambda: s.set_setting('owner_email', 'alex@northwind.example', 'owner'),
              'a connection card': lambda: s._exec("INSERT INTO connector (Type, Name, ConfigJson, Active) VALUES ('imap', 'Mail', '{}', 1)")}
    for what, write in writes.items():
        was, n = server.task_open(tid)['name'], len(built)
        write(); chatlog.settled(5)
        got = server.task_open(tid)
        assert len(built) > n and got['name'] and got['name'] != was, f'{what} was written and the open was answered from the read before it'
        n = len(built)
        assert server.task_open(tid) == got and len(built) == n, f'after {what}: read once more, then kept'
    assert 'The cooler is fixed.' in json.dumps(server.task_open(tid)) and server.task_open(tid)['task']['task']['Title'].endswith('fixed')
    # ...and a task with a start that waits its turn has no name - every ask reads it - until the queue lets it go
    s._exec("INSERT INTO dispatchq (TaskId, Agent, Reason, CreatedAt) VALUES (?, 'general', 'waits its turn', '2026-12-14 09:00:00')", (tid,))
    n = len(built); server.task_open(tid)
    assert len(built) == n + 1 and 'name' not in server.task_open(tid), 'a task with a start waiting its turn was answered from a kept read'
    s._exec('DELETE FROM dispatchq WHERE TaskId=?', (tid,))
    assert server.task_open(tid)['name']
    # ...nor one with a session live on it
    monkeypatch.setattr(chatlog, '_moment', lambda t: 'at-work')
    n = len(built); server.task_open(tid); server.task_open(tid)
    assert len(built) == n + 2 and 'name' not in server.task_open(tid), 'a task with a live session was answered from a kept read'


def test_what_no_write_names_is_looked_at_again_behind_a_move_never_inside_an_answer(transcript, monkeypatch):
    """A file in its folder, a CLI installed: no write names them. A kept read older than OPEN_LOOK still answers at once, reading nothing;
    the look is a read the page asks for behind the move (task_open_answer `look`). Where it says the same the read stands; where it no
    longer does, the kept one is dropped under a name never given again."""
    import json
    s, tid = transcript
    server.task_open(tid); chatlog.settled(5)
    was = server.task_open(tid)
    monkeypatch.setattr(server, 'OPEN_LOOK', -1.)                      # ...every kept read is old enough to look at again
    built, read = [], server._open_read
    monkeypatch.setattr(server, '_open_read', lambda t: built.append(t) or read(t))
    assert server._open_old(tid) and server.task_open(tid) == was and not built, 'an answer read the task again because its read was old'
    assert json.loads(server.task_open_answer(tid, ahead=True, look=True).body) == was and built == [tid], 'a look that found the same: the read stands'
    monkeypatch.setattr(server, '_open_read', lambda t: (o := read(t)) and {**o, 'task': {**o['task'], 'checkout': 'moved on disk'}})
    assert server.task_open(tid) == was, 'the answer waits for no look'
    got = json.loads(server.task_open_answer(tid, ahead=True, look=True).body)
    assert got['task']['checkout'] == 'moved on disk', 'the look answers what it read'
    now = server.task_open(tid)
    assert now['task']['checkout'] == 'moved on disk' and now['name'] != was['name'], 'the read a look found changed was answered again'


def test_what_a_chat_stands_on_is_kept_across_its_steps_and_read_afresh_after_any_other_change(transcript, monkeypatch):
    """THE KEPT READ IS THE FRESH ONE, ALWAYS (Fable on busy-server, 2026-12-15): what a working task's chat stands on beside its rows - the task's
    read and its agent's state (server._stood) - is kept across the steps its agent streams, and after every other change it reads exactly what
    a fresh read says: a card raised and settled, his line, the agent's question, a start standing behind the turn at work, a write-up running
    and moving through its stages, the turn's end, a file filed, the session ended. Kept across those, it said "agent done" while one worked."""
    import threading, time as _t
    from taskuary import turnend, writeup
    s, tid = transcript
    monkeypatch.setattr(chatlog, '_moment', lambda t: 'at-work')           # ...its agent at work
    chatlog.settled(5)
    fresh = lambda: (server._revisioned(server._task_read(tid))['rev'], server._revisioned(server._assistant_payload(tid))['rev'])
    kept = lambda: (server._task_detail(tid)['rev'], server._stood('chat', tid, lambda: server._revisioned(server._assistant_payload(tid)))['rev'])
    kept()
    made, real = [], server._task_read
    monkeypatch.setattr(server, '_task_read', lambda t, *a, **k: made.append(t) or real(t, *a, **k))
    for i in range(3):
        chatlog.step(s, tid, 'sid19', f'go{i}', {'k': 'tool', 'name': 'edit', 'what': f'Draft part {i}'}, state='completed'); chatlog.settled(5)
        kept()
    assert not made, f'the task was read again {len(made)} times for three streamed steps'
    rid = []
    def writeup_on(stage):
        def go():
            with writeup._LOCK: writeup._JOBS[tid] = threading.Event()
            writeup._begin(tid, stage, False)
        return go
    changes = {
        'a card raised': lambda: rid.append(s.add_review({'TaskId': tid, 'Kind': 'draft_reply', 'Status': 'pending', 'Channel': 'email', 'Origin': 'agent',
                                                          'DraftText': 'Hi Erin, the new terms. Alex'})) or chatlog.advance(s, tid),
        'the card settled': lambda: s.decide_review(rid[-1], 'rejected', None, 'owner') or chatlog.advance(s, tid),
        'his line': lambda: (s.add_comment(tid, 'owner', 'human', 'And the sheet, please', line_id='l-new'),
                             chatlog.put(s, tid, 'line', 'l-new', {'text': 'And the sheet, please', 'at': _t.time()})),
        "the agent's question": lambda: s.add_worker_event({'TaskId': tid, 'Sid': 'sid19', 'Kind': 'question', 'Text': 'Which sheet?'}),
        'a start behind the turn at work': lambda: turnend.start(s, tid, behind=True),
        'the start through': lambda: turnend.unstart(s, tid),
        'a write-up running': writeup_on('reading'),
        'its next stage': lambda: writeup._set(tid, writeup._STATE[tid]['job'], stage='writing'),
        'the write-up over': lambda: writeup._JOBS[tid].set(),
        "the turn's end": lambda: chatlog.update(s, tid, 't:sid19', state='done', text='Done with point 19.'),
        'a file filed': lambda: s._exec('INSERT INTO task_file (TaskId, Path, Turn, Size) VALUES (?, ?, 20, 10)', (tid, 'terms.md')),
        'a difficulty judged': lambda: s.judge_task(tid, {'difficulty': 'hard'}, 'owner'),
        'a batch item added': lambda: s.add_batch_item(tid, 'conv-1', None, 1, 'Item one', 'https://example.com/1'),
        'its state': lambda: s.update_batch_item(tid, 'conv-1', {'State': 'done', 'Result': 'ok'}),
        'a session saved to resume': lambda: s.save_session(tid, 'claude', 'm', 'native-1', 'ctx'),
        'a route chosen': lambda: s.add_brain_route({'TaskId': tid, 'At': '2026-12-15 09:00:00', 'Why': 'because'}),
        'the task closed': lambda: __import__('taskuary.outcomes', fromlist=['record']).record(s, 'task.closed', 'task', tid, facts={'why': 'done'}),
        'the session ended': lambda: monkeypatch.setattr(chatlog, '_moment', lambda t: ''),
    }
    try:
        for what, change in changes.items():
            kept(); change(); chatlog.settled(5)
            assert kept() == fresh(), f'after {what} the kept read is not what a fresh read says'
    finally:
        turnend._BEHIND.get(s, {}).pop(tid, None)
        with writeup._LOCK: writeup._JOBS.pop(tid, None)
        writeup._STATE.pop(tid, None)


def test_every_table_a_kept_read_reads_moves_its_name(transcript, monkeypatch):
    """WHAT THE KEPT READS READ, THE NAME COVERS (Fable, 2026-12-15: a hand-picked list of changes passed while a batch item, a judged
    difficulty, a saved session and a route each left the kept task read stale). Every table the task's read and its agent's state read is a
    table whose write moves the task's name: its chat's inputs (store.CHAT_INPUTS), what moves who is trusted (store.TRUST_INPUTS: change_gen
    'trust'), or what the name reads itself (server._open_name). A new read of a new table fails here until it is named."""
    import re
    from taskuary import store as sm
    s, tid = transcript
    monkeypatch.setattr(chatlog, '_moment', lambda t: 'at-work'); chatlog.settled(5)
    names = {r[0] for r in s.cx.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    read = set()
    for cx in (s.cx, s._rail_cx, *s._readers):
        if cx is not None: cx.set_trace_callback(lambda q: read.update(x for x in re.findall(r'\b(?:FROM|JOIN)\s+(\w+)', q, re.I) if x in names))
    try: server._task_read(tid); server._assistant_payload(tid)
    finally:
        for cx in (s.cx, s._rail_cx, *s._readers):
            if cx is not None: cx.set_trace_callback(None)
    named = {t for t, *_ in sm.CHAT_INPUTS} | {t for t, *_ in sm.BESIDE_INPUTS} | set(sm.BESIDE_WRITERS) | {t for t, _ in sm.TRUST_INPUTS} | {
        'chatlog_task', 'change_gen', 'dispatchq', 'connector',                 # ...read by the name itself (chatlog.stood, _open_name)
        'processing_dirty_row',                     # ...the mark store.funnel_states keeps its rows by: funnel_state, a chat input
        'ledger'}               # ...only as the mark of everyone known (peoplesearch._mark); a mail sent from this task settles its card
    assert read and read <= named, f'read beside the chat and never named: {sorted(read - named)}'


def test_a_walk_s_mark_on_a_row_moves_what_stands_beside_the_chat_never_the_open_it_lands_on(transcript):
    """A FEED ROW'S HANDLED STATE IS READ BESIDE THE CHAT, NOT BY IT (Fable, 2026-12-15): a walk move marks the row it lands on surfaced
    (railwalk), and were that mark one of the chat's inputs, the move would throw away the kept open of the very task it lands on - a full
    read on the Next path. It moves the name of what stands beside the chat (store.BESIDE_INPUTS), and never the open's."""
    from taskuary import funnel
    s, tid = transcript
    chatlog.settled(5)
    mid = s._one("SELECT MessageId FROM message WHERE TaskId=? ORDER BY MessageId DESC LIMIT 1", (tid,))['MessageId']
    opened, beside = server._open_name(tid), server._open_name(tid, steps=False)
    assert opened and beside
    funnel.settle(s, f'msg:{mid}', 'surfaced', read=True); chatlog.settled(5)
    assert server._open_name(tid) == opened, "a walk's mark on a row threw away the open it lands on"
    assert server._open_name(tid, steps=False) != beside, "the row's handled state moved and what stands beside the chat kept its name"


def test_what_he_types_into_a_card_is_kept_and_wakes_no_read_of_the_chat(transcript, monkeypatch):
    """Typing into a waiting card (the owner, 2026-12-15: typing in a card is slow on a long task): each pause kept his words (the /held press),
    and that write told every page the task changed - its chat, its task, the rail - so the whole chat was read and drawn again at every pause,
    the first key also twice (the draft made his, _owners). His words are kept and the next open of the task reads them; no page is woken."""
    import json
    from fastapi.testclient import TestClient
    s, tid = transcript
    rid = s._one("SELECT ReviewId FROM review WHERE TaskId=? AND Status='pending'", (tid,))['ReviewId']
    server.task_open(tid); chatlog.settled(5)
    pokes, poke = [], s._poke
    monkeypatch.setattr(s, '_poke', lambda *k, **kw: pokes.append(k) or poke(*k, **kw))
    c = TestClient(server.app)
    for typed in ('Hi Erin', 'Hi Erin, the cooler', 'Hi Erin, the cooler is fixed.'):
        assert c.post(f'/api/reviews/{rid}/held', json={'edit': {'text': typed}}).json()['ok']
    chatlog.settled(5)
    assert s.get_review(rid)['OwnerEdit'] and json.loads(s.get_review(rid)['OwnerEdit'])['text'] == 'Hi Erin, the cooler is fixed.'
    assert len([k for k in pokes if 'task-changed' in k]) <= 1, f'his typing woke the chat: {pokes}'
    assert 'Hi Erin, the cooler is fixed.' in json.dumps(server.task_open(tid)), 'the next open did not read what he typed'
    told = s._one("SELECT * FROM event WHERE TaskId=? AND Kind='card' ORDER BY Id DESC LIMIT 1", (tid,))
    assert 'Hi Erin, the cooler is fixed.' in json.dumps(told, default=str), 'what the agent is told of its card kept an earlier pause of his words'


# ── THE NEWEST PART FIRST (the owner's task of 2,850 rows, 2027-01-01: its first open was 5.7 s, every step of every turn read, built and sent
# before its first line was drawn). Here ~3,000 rows of that shape: his lines, mail with pictures, turns of commands and words, cards, files shown.

def _long(s, turns=80, steps=34):
    """One task of ~3,000 chat rows: `turns` turns of his line and its agent's steps - words, commands with their logs, a picture, a clip, a table or a page shown
    every fourth turn - a card a turn (every tenth a call's set of three under one Batch, the newest waiting on him) and Erin's mail, a picture on each.
    Invented people."""
    import json as _j, time as _t
    from taskuary import conversation
    s.set_setting('owner_email', 'alex@northwind.example', 'fixture'); s.set_setting('owner_name', 'Alex Doyle', 'fixture')
    tid = s.create_task({'Title': 'Site photos for Erin', 'Kind': 'general', 'Status': 'in_progress', 'Source': 'email'}, 'owner')
    from taskuary import origin
    origin.raise_to(s, tid, 'trusted', 'owner')
    draft = lambda k: s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft_reply', 'Status': 'pending', 'Channel': 'email', 'Origin': 'agent',
                                          'DraftText': f'Hi Erin, part {k} is done. Alex'})
    t0 = datetime.now() - timedelta(days=3)
    for k in range(turns):
        if not k % 2:
            mid = s.add_message({'TaskId': tid, 'Channel': 'email', 'ExternalId': f'lg-{k}', 'ConversationId': 'site-photos', 'FromName': 'Erin Blake',
                                 'FromEmail': 'erin@vendor.example', 'Subject': 'Site photos', 'BodyText': f'Photo {k} of the site is attached. ' * 6,
                                 'Status': 'routed', 'Direction': 'in', 'SentAt': (t0 + timedelta(minutes=30 * k)).strftime('%Y-%m-%d %H:%M:%S')})
            s.add_attachment({'MessageId': mid, 'Name': f'site{k}.png', 'ContentType': 'image/png', 'Size': 90_000, 'Path': f'/var/tmp/lg/site{k}.png'})
        conversation.hear(s, tid, turn=True)
        sid = f'sid{k}'
        s.add_comment(tid, 'owner', 'human', f'Sort part {k} and tell Erin.', line_id=f'l-{k}')
        chatlog.put(s, tid, 'line', f'l-{k}', {'text': f'Sort part {k} and tell Erin.', 'at': _t.time()})
        chatlog.put(s, tid, 'turn', f't:{sid}', {'started': _t.time(), 'sid': sid, 'text': '', 'speaker': 'Claude Code / Opus'}, state='working', src=f'sid:{sid}')
        for i in range(steps):
            if i == 5 and not k % 4:
                ext, kind, how = (('png', 'image/png', 'picture'), ('mp4', 'video/mp4', 'video'), ('csv', 'text/csv', 'table'), ('html', 'text/html', 'page'))[k // 4 % 4]
                chatlog.shown(s, tid, 'Shown to him. TASKUARY-FILES ' + _j.dumps([{'id': f'output:part{k}.{ext}', 'name': f'part{k}.{ext}', 'path': f'part{k}.{ext}',
                    'kind': 'output', 'size': 90_000, 'content_type': kind, 'url': f'/api/task-outputs/{tid}/part{k}.{ext}', 'preview': how,
                    **({'dims': [1280, 720]} if k // 4 % 4 < 2 else {})}]))
                continue
            chatlog.step(s, tid, sid, f'c{i}', {'k': 'said', 'text': f'Part {k}.{i}: the picture is named and filed with the others.'} if not i % 4 else
                         {'k': 'tool', 'name': 'shell', 'args': {'command': f'python sort.py --part {k} --step {i}'}, 'output': f'line {i} of the run log ' * 60 + '12 passed'},
                         state='completed')
        bulk = k % 10 == 9 and k < turns - 1
        rids = [draft(k) for _ in range(3 if bulk else 1)]
        if bulk: s._exec(f"UPDATE review SET Batch='set-{k}' WHERE ReviewId IN ({','.join(map(str, rids))})")
        chatlog.advance(s, tid)
        if k < turns - 1:
            for rid in rids: s.decide_review(rid, 'sent' if k % 3 else 'rejected', None, 'owner')
            chatlog.advance(s, tid)
            chatlog.update(s, tid, f't:{sid}', state='done', text=f'Part {k} is done.')
    return tid


@pytest.fixture(scope='module')
def long_home(tmp_path_factory):
    path = str(tmp_path_factory.mktemp('long') / 'home.db')
    s = SQLiteStore(path); s.set_setting('calendar_enabled', '0', 'fixture')
    tid = _long(s); assert chatlog.settled(30); s.close()
    return path, tid


@pytest.fixture
def long_(long_home, tmp_path, monkeypatch):
    path = str(tmp_path / 'open.db')
    with sqlite3.connect(long_home[0]) as src, sqlite3.connect(path) as dst: src.backup(dst)
    s = SQLiteStore(path)
    monkeypatch.setattr(server, 'store', s); monkeypatch.setattr(terminal, 'live_sessions', lambda **kw: [])
    monkeypatch.setattr(chatlog, '_BUILT', {})
    yield s, long_home[1]
    s.close()


def _queries(s, f) -> list:
    "What `f` asks the database, statement by statement, on every connection."
    seen, cxs = [], [cx for cx in (s.cx, s._rail_cx, *s._readers) if cx is not None]
    for cx in cxs: cx.set_trace_callback(seen.append)
    try: f()
    finally:
        for cx in cxs: cx.set_trace_callback(None)
    return seen


def test_a_long_chat_opens_on_its_newest_part_and_the_next_read_brings_the_rest(long_, monkeypatch):
    """The open reads and sends the steps of the newest turns alone (chatlog.PART rows); every older row stands in its place, its cards whole, the turn
    saying its steps are still to come (`unread`). The page's next poll, by that part's name, is answered with those turns and nothing else - and
    what it then holds is the whole chat, row for row."""
    import json
    s, tid = long_
    rows = s._one('SELECT COUNT(*) AS n FROM chatlog WHERE TaskId=?', (tid,))['n']
    assert rows >= 3000
    built, item = [], chatlog._item
    monkeypatch.setattr(chatlog, '_item', lambda r: built.append(r['Kind']) or item(r))
    got = server.task_open(tid)['conversation']
    steps = built.count('step')
    assert steps < 2 * chatlog.PART, f'{steps} steps of {rows} rows read to open it'
    left = [x['id'] for x in got['items'] if x.get('unread')]
    assert got['unread'] == len(left) > 50 and not any(x['steps'] for x in got['items'] if x.get('unread'))
    assert not any(x.get('unread') for x in got['items'][-chatlog.PART_ITEMS:]), "what he opens on is whole"
    # ...the next poll: what the part left out, said against it
    built.clear()
    more = server.conversation_list(tid, got['rev'])
    assert more['since'] == got['rev'] and 'unread' in more['drop'] and set(more['items']) == {'rows'} and set(more['items']['rows']) == set(left)
    assert built.count('step') < rows - steps, 'the steps the open read were read again'
    whole = server.conversation_list(tid)
    assert [more['items']['rows'].get(x['id'], x) for x in got['items']] == whole['items'], 'a row stands elsewhere, or says less, than in the chat read whole'
    assert 'unread' not in whole and sum(len(x.get('steps') or []) for x in whole['items']) > 2500
    # ...nothing a card shows is missing from the first answer
    cards = lambda c: {x['id']: x['cards'] for x in c['items'] if x.get('cards')}
    assert cards(got) == cards(whole) and len(cards(got)) == 80
    assert len(json.dumps(got, default=str)) < 0.5 * len(json.dumps(whole, default=str))
    assert server.conversation_list(tid, whole['rev'])['same'], 'the whole chat read is the newest word'


def test_a_long_chat_is_read_in_the_statements_a_short_one_is(long_, tmp_path, monkeypatch):
    """No read a row, a turn or a card: twenty turns or eighty, sets among them, the chat's one road asks the same number of statements - each set's rows
    were read apart, one statement a bulk card. (A later read of its steps is one statement too, however many moved.)"""
    import re
    from taskuary import cardqueue
    monkeypatch.setattr(cardqueue, 'FRESH', 3600.)            # ...what is kept a moment is kept for the count: the read's work, never how long the machine took
    s, tid = long_
    short = SQLiteStore(str(tmp_path / 'short.db')); short.set_setting('calendar_enabled', '0', 'fixture')
    try:
        few = _long(short, turns=20); assert chatlog.settled(30)
        short.close(); short = SQLiteStore(str(tmp_path / 'short.db'))
        def anew(st, t, **kw): chatlog._BUILT.clear(); st.__dict__.pop('_chat_rows', None); return chatlog.serve(st, t, **kw)
        read = lambda st, t, **kw: anew(st, t, **kw) and [q for q in _queries(st, lambda: anew(st, t, **kw)) if not re.match(r'BEGIN|ROLLBACK', q)]
        for kw in ({}, {'newest': True}):
            a, b = read(short, few, **kw), read(s, tid, **kw)
            assert len(b) <= len(a) + 2, f'{len(b)} statements for 80 turns, {len(a)} for 20 ({kw})'
            assert sum('rv.Batch' in q for q in b) <= 1, 'a read a set'
    finally: short.close()


def test_what_waits_on_him_is_whole_on_the_open_wherever_it_stands(long_, monkeypatch):
    """A card that waits, a turn at work and the turn that asks him are never left for the next read, however far above the foot they stand."""
    s, tid = long_
    names = [dict(r) for r in s._rows(f"SELECT {', '.join(chatlog._NAMED)} FROM chatlog WHERE TaskId=? ORDER BY Id", (tid,))]
    first = [next(r for r in names if r['Id'] == i) for i in sorted(chatlog._part(names))[:3]]
    names = [dict(r) for r in names]
    for r in names:
        if r['Id'] == first[0]['Id']: r['State'] = 'working'
        if r['Parent'] == first[1]['Id'] and r['Kind'] == 'card': r['State'] = 'pending'
    assert not {first[0]['Id'], first[1]['Id']} & chatlog._part(names) and first[2]['Id'] in chatlog._part(names)
    beside = chatlog.beside
    monkeypatch.setattr(chatlog, 'beside', lambda *a, **k: {**beside(*a, **k), 'asking': {'turn': first[2]['Key'], 'text': 'Which site?'}})
    got = chatlog.serve(s, tid, newest=True)
    assert 'unread' not in got and next(x for x in got['items'] if x['id'] == first[2]['Key'])['steps'], 'the turn that asks him opened without its words'


def test_a_step_streamed_onto_a_part_is_read_with_the_rest(long_):
    """Between the open and the next read its chat moves - his line, a turn's step: the poll by the part's name brings the older turns and what moved."""
    import time as _t
    s, tid = long_
    got = server.task_open(tid)['conversation']
    s.add_comment(tid, 'owner', 'human', 'And the gate.', line_id='l-new'); chatlog.put(s, tid, 'line', 'l-new', {'text': 'And the gate.', 'at': _t.time()}); chatlog.settled(5)
    more, whole = server.conversation_list(tid, got['rev']), server.conversation_list(tid)
    was, out = got['items'], []
    for o in more['items'].get('order') or [[0, len(was)]]:
        out += [more['items']['rows'].get(x['id'], x) for x in was[o[0]:o[0] + o[1]]] if isinstance(o, list) else [more['items']['rows'][o]]
    assert out == whole['items'] and any(x['id'] == 'l-new' for x in out)


def test_a_picture_of_a_message_says_its_shape(tmp_path, monkeypatch):
    "The room a picture takes is known before it loads (mailfiles.att_row `dims`): loaded as it nears the screen, it moves nothing."
    import struct
    from taskuary import mailfiles
    p = tmp_path / 'site.png'; p.write_bytes(b'\x89PNG\r\n\x1a\n' + struct.pack('>I', 13) + b'IHDR' + struct.pack('>II', 1200, 800) + b'\x08\x02\0\0\0')
    monkeypatch.setattr(mailfiles, 'attachment_path', lambda raw: p if raw else None)
    row = lambda name, kind, path=str(p): mailfiles.att_row({'AttachmentId': 1, 'Name': name, 'ContentType': kind, 'Size': 9, 'Inline': 0, 'Path': path})
    assert row('site.png', 'image/png')['dims'] == [1200, 800] and 'dims' not in row('gone.png', 'image/png', None) and 'dims' not in row('notes.txt', 'text/plain')
