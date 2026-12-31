"""MARK DONE ANSWERS AT ONCE, AND WHAT IT CLOSED STAYS CLOSED (the owner, 2026-11-09: "mark done on task until next one opens is still 45
seconds", and a task marked done was back on the rail after the next one was marked done too). The press built the whole rail twice inside
itself - before its close and after it - and on a busy home each build was 20-60 s. It now answers off the rail already known (railwalk._known)
with the closed row taken out, and the rail is read behind the answer. Pinned here: no build inside the press, the row below is the one the
walk said was below, and no rail read after it - nor after a second close - has the closed task, unless a later message reopened it."""
from contextlib import ExitStack
from unittest import mock

import pytest

import walkworld


@pytest.fixture
def world():
    from taskuary import assistant, demo, funnel, server, terminal
    from taskuary.processing_startup import initialize
    from taskuary.store import MemoryStore
    with ExitStack() as st:
        st.enter_context(mock.patch.object(terminal, 'live_sessions', return_value=[]))
        st.enter_context(mock.patch.dict(assistant._AGENDA))
        funnel.invalidate(); funnel.forget_states()
        s = MemoryStore()
        st.enter_context(mock.patch.object(server, 'store', s))
        demo.seed(s); initialize(s, live_state=[])
        yield s, walkworld.build(s)
        funnel.invalidate()


def on_rail(s, tid):
    from taskuary import funnel
    return any(i.get('tid') == tid for i in funnel.pile(s)['items'])


def press_done(s, key):
    """Mark done as the live home meets it: something else wrote since the rail was built (a hook, a poll), so the cache is stale."""
    from taskuary import funnel, railwalk
    s.audit('task', 0, 'poke', 'sync')
    with mock.patch.object(funnel, 'build', side_effect=AssertionError('the press built the rail')):
        return railwalk.leave(s, key, 'done')


def test_mark_done_answers_off_the_known_rail_with_the_row_below(world):
    from taskuary import railwalk
    s, src = world
    t1 = walkworld.key_of(s, src, 'T1')
    railwalk.open(s, t1)
    below = railwalk.peek(s)['below']
    out = press_done(s, t1)
    assert out['item']['key'] == below, 'the row the walk said was below'
    assert s.get_task(src['T1']['tid'])['Status'] == 'done'
    assert not on_rail(s, src['T1']['tid']), 'the next rail read has no closed task'


def test_two_closes_in_a_row_neither_comes_back(world):
    from taskuary import railwalk
    s, src = world
    t1 = walkworld.key_of(s, src, 'T1')
    railwalk.open(s, t1)
    nxt = press_done(s, t1)['item']
    press_done(s, nxt['key'])
    assert not on_rail(s, src['T1']['tid']), 'the first close is not undone by the second'
    assert nxt.get('tid') and not on_rail(s, nxt['tid'])
    # ...and the walk's own line agrees: neither is below the row on screen, nor what Back brings
    walk = railwalk.peek(s)
    assert walk['below'] not in (t1, nxt['key']) and walk['behind'] is None


def test_a_later_message_that_reopens_it_brings_it_back(world):
    from taskuary import railwalk
    s, src = world
    t1, tid = walkworld.key_of(s, src, 'T1'), src['T1']['tid']
    railwalk.open(s, t1)
    press_done(s, t1)
    assert not on_rail(s, tid)
    s.update_task(tid, {'Status': 'open'}, 'router')          # a reply owing the owner an answer reopens it, by rule
    walkworld.reconcile(s)
    assert on_rail(s, tid), 'reopened by rule: back on the rail, nothing on the server hides it'


# ...AND SO DOES A CLICK ON A ROW (a replay of a big home, 2026-12-09: a task open drew in 8-9 s). The walk's open built the rail inside
# itself whenever anything had written since the last build - and on a home where an agent works, something always has - holding the walk
# while it did, so the page's own read of the rail waited behind it too. It answers off the rail already known, as the close above does.
def test_opening_a_row_answers_off_the_known_rail(world):
    from taskuary import funnel, railwalk
    s, src = world
    t1, t2 = walkworld.key_of(s, src, 'T1'), walkworld.key_of(s, src, 'T2')
    railwalk.open(s, t1)
    top = s.rail_top()
    s.update_task(src['T3']['tid'], {'Priority': 'high'}, 'agent')      # an agent at work on another task: written since the rail was built
    assert s.rail_top() != top and railwalk._in_hand(s) is None and not funnel.warm(s), 'the rail in hand is stale, as on a live home'
    with mock.patch.object(funnel, 'build', side_effect=AssertionError('the open built the rail')):
        out = railwalk.open(s, t2)
        walk = railwalk.peek(s)                               # ...and Back and Next light off the same rows, with no build either
    assert out['item']['key'] == t2 and out['walk']['on'] == t2
    assert walk['on'] == t2 and walk['behind']['key'] == t1 and walk['below']


def test_a_row_the_known_rail_does_not_have_is_read_alone(world):
    """What he opens by a name, a link, or a task he has just started may have landed since the rail was built: that row is read alone,
    never the whole rail built for it (a replay, 2026-12-09: the open of a task just started waited out a whole build, 5-8 s)."""
    from taskuary import funnel, railwalk
    s, src = world
    t2 = walkworld.key_of(s, src, 'T2')
    known = {'items': [r for r in funnel.pile(s)['items'] if r['key'] != t2]}
    railwalk._HAND.clear(); funnel.invalidate()
    real = funnel.build
    def build(*a, **k):
        assert k.get('keys'), 'the open built the whole rail'
        return real(*a, **k)
    with mock.patch.dict(funnel._KNOWN, store=s, pile=known), mock.patch.object(funnel, 'build', build):
        out = railwalk.open(s, t2)
    assert out['item']['key'] == t2 and out['walk']['on'] == t2 and railwalk.find(railwalk._rows(s), t2)


def test_the_rail_built_behind_a_move_is_the_rail_from_then_on(world):
    """A move answers off the rows it holds; the page reads the rail behind it. Once that read has built one, the walk stands on it - never
    on the older line the move held, for as long as nothing else was written."""
    from taskuary import funnel, railwalk
    s, src = world
    t1 = walkworld.key_of(s, src, 'T1')
    railwalk.open(s, t1)
    held = railwalk._HAND['rows']
    assert railwalk._in_hand(s) is not None
    funnel.pile(s, force=True)                                # the page's read behind the answer
    assert railwalk._in_hand(s) is None and held, 'the built rail is newer than the line in hand'
    with mock.patch.object(funnel, 'build', side_effect=AssertionError('nothing moved: the build stands')):
        assert railwalk.peek(s)['on'] == t1


def test_the_rail_read_builds_once_while_an_agent_writes(world):
    """The page's read of the rail carries the walk beside it. Read off the pile a second time, the walk built the whole rail again
    whenever something was written during the first build - two builds a read, behind one lock."""
    from taskuary import funnel, railwalk, server
    s, src = world
    railwalk._HAND.clear(); funnel.invalidate()
    real, built = funnel.build, []
    def build(*a, **k):
        out = real(*a, **k); built.append(1); s.update_task(src['T3']['tid'], {'Priority': 'high' if len(built) % 2 else 'normal'}, 'agent'); return out
    with mock.patch.object(funnel, 'build', build):
        p = server._pile_payload()
    assert len(built) == 1 and p['walk'] is not None and p['items']


def test_a_warm_check_never_waits_behind_a_build():
    """The walk asks "is the rail warm?" on every press: asked while a build held the lock, it waited the whole build out to hear no. The
    build holds the lock until `free` is set, after the answer: one that waited would hear only once the hold ran out and the build let go."""
    import threading
    from taskuary import funnel
    from taskuary.store import MemoryStore
    s = MemoryStore()
    with mock.patch.object(funnel, 'observe', return_value=[]):
        held = threading.Event(); free = threading.Event()
        def hold():
            with funnel._LOCK: held.set(); free.wait(5)
        th = threading.Thread(target=hold); th.start(); held.wait(5)
        warm = funnel.warm(s); building = th.is_alive()
        free.set(); th.join()
    assert warm is False and building, 'answered while the build still held the lock'


# ...AND WHILE ITS CLOSE IS ON ITS WAY (the owner, 2026-11-09, on the build with the hold above: "i marked task done, the one before came back
# and then disappeared again"): Mark done on an agent's task writes it up first and closes after (writeup.py). The page holds the row off
# until a rail read begun after the press's answer - and that read, built while the write-up ran, still had the task open: drawn again, and
# gone a read later when the close landed. A close under way is as good as closed (railwalk._act says so for the walk); the rail too
def test_a_task_whose_close_is_on_its_way_is_not_on_the_rail(world):
    import threading
    from taskuary import funnel, writeup
    s, src = world
    tid = src['T1']['tid']
    assert on_rail(s, tid)
    job = writeup._begin(tid, 'reading', True)
    with writeup._LOCK: writeup._JOBS[tid] = threading.Event()
    try:
        funnel.invalidate()
        assert not on_rail(s, tid), 'a rail read while the write-up runs has the task marked done'
    finally:
        writeup._JOBS[tid].set(); writeup._set(tid, job, running=False); writeup._JOBS.pop(tid, None); writeup._STATE.pop(tid, None)
    funnel.invalidate()
    assert on_rail(s, tid), 'a write-up that ended without the close leaves the task open, on the rail'


def test_an_fyi_batch_read_says_what_it_read(world):
    "The settle's answer names the rows it read: the page gave back every row an answer did not name, and the batch came back up."
    from taskuary import railwalk
    s, src = world
    rows = railwalk._rows(s)
    fyis = [r['key'] for r in rows if r.get('lane') == 'fyi'][:3]
    assert fyis
    key = 'fyis:' + ','.join(fyis)
    railwalk.open(s, key)
    out = railwalk.leave(s, key, 'settle')
    assert set(fyis) <= set(out.get('read') or []), out.get('read')
