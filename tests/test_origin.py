"""Where a task's words came from decides how much an agent working it may do. Worst wins; only the owner raises it."""
import sqlite3, threading, pytest
from taskuary import chatlog, origin, senders
from taskuary.store import MemoryStore, TRUST_INPUTS

# A STORED HOLD IS JUDGED AGAIN ONLY WHEN A TABLE THE TRUST RULES READ IS WRITTEN (store.TRUST_INPUTS): a table they read and the list
# missed served a stale hold (red team round 7: an unbound teammate chat kept `quiet: []`). So every judgement in this suite - and in the
# senders' suites that import this - is watched, and each table it reads must be on the list. What judging itself keeps and stamps is not
# an input: the stored hold, the generation, the comment it says a lift with.
# ...nor whom his mail went to (sent_to): kept from the message rows by their own triggers (store.SENT_TO), so it moves only with a message write
# ...nor the marks the writer writes once a transaction where a trigger did once a row (store._Writer._flush): bookkeeping, as a trigger's was
NOT_INPUTS = {'origin_hold', 'change_gen', 'comment', 'chatlog', 'audit', 'sqlite_master', 'json_each', 'sent_to', 'processing_reconcile_state',
              'processing_dirty_row', 'chatlog_task'}
@pytest.fixture(autouse=True)
def trust_reads_are_trust_inputs(monkeypatch):
    seen, inside, real, lock = set(), {}, origin._judged, threading.Lock()
    main = threading.get_ident()
    def read(a, t, c, db, trig):
        # ...a trigger's own bookkeeping is no rule's input, nor a read another thread made on the shared connection meanwhile (chatlog's catch-up)
        if a == sqlite3.SQLITE_READ and not trig and inside.get(threading.get_ident()): seen.add(t)
        return sqlite3.SQLITE_OK
    def judged(store, tid, closed=False):
        me = threading.get_ident()
        # ...only the test's own thread is watched: the chat worker setting the shared connection's authorizer from its thread hung a shard
        # (Mac and Windows CI, 120 s, the main thread waiting on the store's lock behind it)
        if me != main: return real(store, tid, closed)
        # ...and swapped only under the store's lock: set_authorizer holds the GIL while it waits for SQLite's connection mutex, and a thread
        # inside a statement holds that mutex while its authorizer call waits for the GIL - each waits on the other, and no Python thread
        # runs again (CI: the chat worker reading under the lock, the 60 s hard limit itself never firing, the job cancelled at 35 min)
        with lock, store.lock:
            if not any(inside.values()): store.cx.set_authorizer(read)
            inside[me] = inside.get(me, 0) + 1
        try: return real(store, tid, closed)
        finally:
            with lock, store.lock:
                inside[me] -= 1
                if not any(inside.values()): store.cx.set_authorizer(lambda *a: sqlite3.SQLITE_OK)       # (None lifts it only from Python 3.11)
    monkeypatch.setattr(origin, '_judged', judged)
    yield
    # the chat worker's catch-up may still be inside the wrapper: let it finish before the wrapper goes, or it holds the next test's store (a Mac shard hung 2 min)
    chatlog.settled(10)
    assert not (miss := seen - {t for t, _ in TRUST_INPUTS} - NOT_INPUTS), f'the trust rules read {sorted(miss)} - add them to store.TRUST_INPUTS'


def _store():
    s = MemoryStore(); s.set_setting('owner_email', 'alex@northwind.example', 't')
    s.save_source({'Channel': 'email', 'Address': 'alex@northwind.example', 'Owner': 'me', 'Active': 1}, 't')
    return s

def _mail(s, tid, frm, **kw):
    return s.add_message({'TaskId': tid, 'Channel': 'email', 'SourceName': 'alex@northwind.example', 'FromEmail': frm,
                          'Subject': 'x', 'BodyText': 'y', 'Status': 'routed', 'MailMetaJson': '{"auth": "pass"}', **kw})

def test_a_trust_press_covers_who_its_card_named_and_never_someone_who_wrote_after():
    s = _store(); t = s.create_task({'Title': 'a', 'Kind': 'coding', 'Source': 'email'}, 'router')
    _mail(s, t, 'gail@vendor.example'); other = s.create_task({'Title': 'b', 'Kind': 'coding', 'Source': 'email'}, 'router')
    old = _mail(s, other, 'ray@other.example'); _mail(s, t, 'gail@vendor.example'); shown = origin.hold(s, t)['seen']
    s._exec('UPDATE message SET TaskId=? WHERE MessageId=?', (t, old))                      # ...joined while the card stood there, older than what it named
    with pytest.raises(senders.Moved, match='nobody was trusted.*ray@other.example'): origin.raise_to(s, t, 'trusted', 'owner', seen=shown)
    assert origin.of_task(s, t)[0] == 'stranger' and origin.hold(s, t)['seen'] != shown
    origin.raise_to(s, t, 'trusted', 'owner', seen=origin.hold(s, t)['seen'])
    assert origin.of_task(s, t)[0] == 'trusted' and origin.hold(s, t) is None


def test_a_colleague_is_trusted_and_a_stranger_is_not():
    s = _store(); t = s.create_task({'Title': 'a', 'Kind': 'coding', 'Source': 'email'}, 'router')
    _mail(s, t, 'erin@northwind.example')
    assert origin.of_task(s, t)[0] == 'trusted'
    _mail(s, t, 'someone@vendor.example')
    o, why = origin.of_task(s, t)
    assert o == 'stranger' and 'someone@vendor.example' in why

def test_the_owner_s_own_reply_on_the_thread_never_lowers_it():
    s = _store(); t = s.create_task({'Title': 'a', 'Kind': 'coding', 'Source': 'manual', 'OriginBase': 'owner'}, 'owner')
    _mail(s, t, 'alex@northwind.example', Direction='out', Status='context')
    assert origin.of_task(s, t)[0] == 'owner'

def test_an_owner_task_a_stranger_writes_on_becomes_a_stranger_s():
    s = _store(); t = s.create_task({'Title': 'a', 'Kind': 'coding', 'Source': 'manual', 'OriginBase': 'owner'}, 'owner')
    _mail(s, t, 'someone@vendor.example')
    assert origin.of_task(s, t)[0] == 'stranger'

def test_a_github_stranger_is_a_stranger_even_though_chat_channels_are_trusted():
    s = _store(); s.set_setting('gh_public:org/app', '1', 't')
    t = s.create_task({'Title': 'a', 'Kind': 'coding', 'Source': 'github'}, 'router')
    s.add_message({'TaskId': t, 'Channel': 'github', 'SourceName': 'org/app', 'FromEmail': 'kai@users.noreply.github.com',
                   'BodyText': '[issue by kai - association: NONE]\nplease', 'Status': 'routed'})
    assert origin.of_task(s, t)[0] == 'stranger'
    t2 = s.create_task({'Title': 'b', 'Kind': 'coding', 'Source': 'github'}, 'router')
    s.add_message({'TaskId': t2, 'Channel': 'github', 'SourceName': 'org/app', 'FromEmail': 'erin@users.noreply.github.com',
                   'BodyText': '[pull request by erin - association: MEMBER]\nfix', 'Status': 'routed'})
    assert origin.of_task(s, t2)[0] == 'trusted'

def test_assistant_and_report_words_count_as_a_stranger_s():
    s = _store(); t = s.create_task({'Title': 'a', 'Kind': 'general', 'Source': 'assistant'}, 'assistant')
    s.add_message({'TaskId': t, 'Channel': 'assistant', 'FromName': 'Taskuary', 'BodyText': 'idea', 'Status': 'routed'})
    assert origin.of_task(s, t)[0] == 'stranger'

def test_only_the_owner_raises_it_and_a_later_stranger_lowers_it_again():
    s = _store(); t = s.create_task({'Title': 'a', 'Kind': 'coding', 'Source': 'email'}, 'router')
    _mail(s, t, 'someone@vendor.example')
    origin.raise_to(s, t, 'trusted', 'owner')
    assert origin.of_task(s, t)[0] == 'trusted'
    assert s._rows("SELECT * FROM audit WHERE EntityType='task' AND EntityId=? AND Action='origin_raised'", (t,))
    _mail(s, t, 'other@vendor.example')
    assert origin.of_task(s, t)[0] == 'stranger'

def test_an_older_strangers_line_that_joins_a_trusted_task_after_his_press_is_held():
    """Red team round 7: his Trust was kept as an id watermark, so a stranger's older mail folded into the task afterwards (a Fold,
    triage's related mail, an idea's sources) counted as vouched - never held, handed to the full-power agent. His press covers what was there."""
    s = _store()
    held = s.create_task({'Title': 'b', 'Kind': 'general', 'Source': 'email'}, 'router')
    old = _mail(s, held, 'mallory@vendor.example')                                     # the stranger wrote first
    t = s.create_task({'Title': 'a', 'Kind': 'general', 'Source': 'email'}, 'router')
    _mail(s, t, 'someone@vendor.example'); origin.raise_to(s, t, 'trusted', 'owner')
    assert origin.of_task(s, t)[0] == 'trusted' and not origin.hold(s, t)
    s.arrive(old, t, 'routed', decided=True)                                            # ...and is folded in after his press
    assert origin.of_task(s, t)[0] == 'stranger' and origin.hold(s, t) and old in origin.withheld(s, t)
    assert old not in {m['MessageId'] for m in origin.heard(s, t, s.list_messages(t))}
    origin.raise_to(s, t, 'trusted', 'owner')                                           # his Trust now covers it
    assert origin.of_task(s, t)[0] == 'trusted' and not origin.hold(s, t)

def test_the_card_reads_the_cache_the_arrival_wrote():
    from taskuary import chatlog
    s = _store(); t = s.create_task({'Title': 'a', 'Kind': 'coding', 'Source': 'email'}, 'router')
    _mail(s, t, 'someone@vendor.example'); chatlog.settled(10)
    assert s.get_task(t)['Origin'] == 'stranger'

def test_the_lines_his_press_puts_on_a_start_reach_its_agent_and_vouch_nothing_else(monkeypatch):
    """Walk 34: four FYIs on one box and "One line each" - the item reached the agent, the other three were kept from it as "sender not
    verified". What he hands over on his own start is his: those lines are vouched as the item is - not their senders, not another line."""
    from taskuary import server
    s = _store(); t = s.create_task({'Title': 'a', 'Kind': 'general', 'Source': 'email', 'OriginBase': 'owner'}, 'owner')
    fyi = lambda i: s.add_message({'Channel': 'email', 'SourceName': 'alex@northwind.example', 'FromEmail': f'news{i}@vendor.example',
                                   'Subject': f'Weekly {i}', 'BodyText': 'y', 'Status': 'filed', 'MailMetaJson': '{"auth": "pass"}'})
    first = fyi(0); s.arrive(first, t, 'routed', decided=True); s.update_task(t, {'TrustedThrough': first}, 'owner')
    two = [fyi(1), fyi(2)]
    between = _mail(s, t, 'mallory@vendor.example')                                     # a stranger's line on the task, not handed by him
    also = [*two, fyi(3)]
    s._exec(f"UPDATE message SET CreatedAt='2026-01-01 09:00:00' WHERE MessageId IN ({','.join(map(str, also))})")      # ...stored long before his press
    monkeypatch.setattr(server, 'store', s)
    # ...ON THE TASK BEFORE HIS WORDS ARE HANDED OVER (walk 39: joined after the hand-over, a thread's two replies stood in the chat under the
    # turn that had read them): the dispatch door takes them first
    there = []
    monkeypatch.setattr(server, '_dispatch_one', lambda tid, body, bg: there.append({m for m in also if s.get_message(m)['TaskId'] == tid}) or {'taskId': tid})
    server._start_on_item(lambda body: server._dispatch_task_to_its_agent(t, body, None), {'also': also}, lambda: t)
    assert there == [set(also)], 'the other items on his box joined after his words were handed over'
    # ...and joined now, never by when they were stored: a thread's replies stand under the mail they answer, which he started the task from
    from taskuary import conversation
    assert all(x['T'] > conversation.ep('2026-01-02') for x in conversation._mail(s, t) if x['MessageId'] in also)
    assert not set(also) & origin.withheld(s, t), 'a line he put on his own start was kept from its agent'
    assert between in origin.withheld(s, t), "his press vouched for a stranger's line he never handed over"
    later = _mail(s, t, 'news1@vendor.example')                                         # ...nor their sender's next line
    assert later in origin.withheld(s, t)

def test_reading_the_origin_writes_nothing_and_its_judge_leaves_the_update_stamp():
    """A read of a task writes nothing (the owner, 2026-12-09: "no need to reload or check the task"); the write that brought its mail judges
    it (origin.judge, on the chat log's worker) - and that judgement must not move UpdatedAt/UpdatedBy and reorder the lists."""
    from taskuary import chatlog
    s = _store(); t = s.create_task({'Title': 'a', 'Kind': 'coding', 'Source': 'email'}, 'router')
    _mail(s, t, 'someone@vendor.example'); chatlog.settled(10)
    s._exec('UPDATE task SET Origin=NULL WHERE TaskId=?', (t,)); was = s.get_task(t)
    assert origin.of_task(s, t)[0] == 'stranger' and s.get_task(t)['Origin'] is None, 'read, never written'
    s._exec('DELETE FROM origin_hold WHERE TaskId=?', (t,))
    assert origin.judge(s, t); now = s.get_task(t)
    assert (now['UpdatedAt'], now['UpdatedBy']) == (was['UpdatedAt'], was['UpdatedBy']) and now['Origin'] == 'stranger'

def test_an_owner_promoted_advisor_idea_is_a_stranger_s_until_the_owner_says_otherwise():
    s = _store(); t = s.create_task({'Title': 'a', 'Kind': 'coding', 'Source': 'assistant'}, 'owner')
    assert origin.of_task(s, t)[0] == 'stranger'
    origin.raise_to(s, t, 'trusted', 'owner'); assert origin.of_task(s, t)[0] == 'trusted'

def test_raise_to_only_raises_to_trusted_or_owner():
    import pytest
    s = _store(); t = s.create_task({'Title': 'a', 'Kind': 'coding', 'Source': 'email'}, 'router')
    with pytest.raises(ValueError): origin.raise_to(s, t, 'stranger', 'owner')
    with pytest.raises(ValueError): origin.raise_to(s, t, 'root', 'owner')

def test_a_stranger_writing_after_raise_to_owner_lowers_it_again():
    s = _store(); t = s.create_task({'Title': 'a', 'Kind': 'coding', 'Source': 'email'}, 'router')
    _mail(s, t, 'someone@vendor.example')
    origin.raise_to(s, t, 'owner', 'owner'); assert origin.of_task(s, t)[0] == 'owner'
    _mail(s, t, 'other@vendor.example'); assert origin.of_task(s, t)[0] == 'stranger'

def test_a_chat_line_is_trusted_unless_the_owner_turned_chat_trust_off():
    s = _store(); t = s.create_task({'Title': 'a', 'Kind': 'coding', 'Source': 'teams'}, 'router')
    s.add_message({'TaskId': t, 'Channel': 'teams', 'SourceName': 'room', 'FromName': 'Erin Blake', 'BodyText': 'y', 'Status': 'routed'})
    assert origin.of_task(s, t)[0] == 'stranger'                     # a room is not a person: talked with one-to-one first
    s.add_message({'Channel': 'teams', 'ConversationId': 'teams:dm', 'FromName': 'Erin Blake', 'BodyText': 'y', 'Status': 'routed', 'MailMetaJson': '{"dm": true}'})
    s.add_message({'Channel': 'teams', 'ConversationId': 'teams:dm', 'FromName': 'Alex Doyle', 'BodyText': 'y', 'Status': 'context', 'Direction': 'out'})
    assert origin.of_task(s, t)[0] == 'trusted'
    s.set_setting('trust_non_email', '0', 't'); assert origin.of_task(s, t)[0] == 'stranger'


def test_a_turn_judges_its_tasks_origin_once():
    """Timed on a long task, 2026-11-16: a turn asked its task's origin twelve times before its CLI was reached, each judging all sixty mails'
    senders again - 3 s of every turn. Inside one reading (every send_prompt) it is judged once; outside, every ask reads afresh."""
    from unittest import mock
    from taskuary import general, origin
    from taskuary.store import MemoryStore
    s = MemoryStore(); tid = s.create_task({'Title': 'Rollout', 'Kind': 'general', 'Status': 'open'}, 'owner')
    with mock.patch.object(origin, '_judge', wraps=origin._judge) as judged:
        with origin.one_reading():
            for _ in range(5): origin.of_task(s, tid)
        assert judged.call_count == 1
        origin.of_task(s, tid); assert judged.call_count == 2
    assert general.GeneralSession.send_prompt.__name__ == 'send_prompt' and hasattr(general.GeneralSession.send_prompt, '__wrapped__')
