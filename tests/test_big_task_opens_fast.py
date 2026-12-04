"""A big task opens in a beat: the owner, 2026-11-01 - a rail row clicked drew a spinner with the task's title in an empty frame for
seconds before its page came up ("this still happens"). The task was a long WhatsApp group: many lines, files, agent runs, saved
sessions, drafts. Its read (GET /api/tasks/{id}) judged where the task's words came from (origin.of_task) one line at a time, and for
each line asked the database whether the owner had answered that person - a query that tried every pair of lines in the chat against
the lines between them. 200 lines took 1.4-2 s; 1,500 did not finish in twelve minutes. Here: a synthetic home of that shape, built once.
Invented people throughout."""
import os, sqlite3
from datetime import datetime, timedelta

import pytest

from taskuary import origin, senders, server, terminal
from taskuary.store import MemoryStore, SQLiteStore

CI = bool(os.environ.get('CI'))
LINES = 1500
# a guard against a read that grows with the square of the chat (minutes), not against a busy machine: ~0.6 s on a desk (2026-11-01)
OPEN = 8.0 if CI else 3.0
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
    tid = _seed(s); s.close()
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
    n = _counted(s); origin.of_task(s, tid, s.list_messages(tid)[1:])
    assert n[0] < 12, f'{n[0]} reads for 7 lines from 2 people'
    line('Omar Keller'); line('Omar Keller'); line('Omar Keller'); mine()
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
        mp.setattr(chatlog, '_item', built); got = chatlog.serve(s, tid)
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
    assert got['task']['task']['TaskId'] == tid and got['chat'].get('rev')
    cards = [c for x in got['conversation']['items'] for c in ([x] if x['kind'] == 'card' else x.get('cards') or [])]
    assert len(cards) == 20 and [c['status'] for c in cards].count('pending') == 1, [c['status'] for c in cards]
    waits = next(c['review'] for c in cards if c['status'] == 'pending')
    assert set(asked) <= {waits}, f'cards worked out on open: {sorted(set(asked))} - only the one that waits is live'


def test_opening_a_task_reads_the_store_a_bounded_number_of_times(transcript):
    """One pass for all three: the settings and connections every part asks are read once (held_settings, readonce) - not three reads' worth."""
    s, tid = transcript
    server.task_open(tid)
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
    monkeypatch.setattr(harness, 'ON', True); monkeypatch.setattr(harness, '_TRIED', set(harness.HARNESSES))
    yield s, worked_home[1]
    s.close()


def test_a_long_task_opens_in_a_beat_with_what_is_drawn_and_no_key_opened(worked, monkeypatch):
    """Which AIs run here is worked out once for the open (readonce), from the cards as listed - no key decrypted to say a card is ready - and
    the answer carries what is drawn: a finished turn's long outputs are fetched when he opens a row (chatlog.turn_outputs), never sent with it."""
    import json, time
    from taskuary import chatlog, harness, vault
    s, tid = worked
    assert s._one('SELECT COUNT(*) AS n FROM chatlog WHERE TaskId=?', (tid,))['n'] >= 1600
    server.task_open(tid); chatlog.settled(5)
    opened, asked, where = [], [], harness.where
    monkeypatch.setattr(vault, 'unseal', lambda v: opened.append(v) or v)
    monkeypatch.setattr(harness, 'where', lambda *a, **k: asked.append(a) or where(*a, **k))
    got = server.task_open(tid)
    took = min(t1 - t0 for t0, _, t1 in [(time.perf_counter(), server.task_open(tid), time.perf_counter()) for _ in range(3)])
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
    assert took < (0.6 if CI else 0.2), f'a warm open took {took * 1000:.0f} ms'
