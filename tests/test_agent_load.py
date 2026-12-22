"""Light work on the one width (the owner, 2026-10-30): "it should count like sub agents, 5 of them are one or something like that.
add this in settings." An agent's own subagents count against "Agents at once" at 1/auto_sessions_light each."""
import threading, time
from types import SimpleNamespace as NS
from unittest import mock
from taskuary import blackboard as bb, ingest, terminal
from taskuary.store import MemoryStore
from tests.waiting import until

def home(**kw):
    s = MemoryStore()
    for k, v in kw.items(): s.set_setting(k, v, 't')
    return s

def subs(n, alive=True): return NS(alive=alive, task_id=None, subagents=[{'id': f'a{i}', 'kind': 'agent'} for i in range(n)])

def test_the_setting_defaults_to_five_and_is_clamped():
    assert ingest.light_per_agent(home()) == ingest.LIGHT_PER_AGENT == 5
    for v, want in (('', 5), ('x', 5), ('0', 1), ('-3', 1), ('1', 1), ('12', 12), ('99', 20)): assert ingest.light_per_agent(home(auto_sessions_light=v)) == want, v
    assert MemoryStore().get_setting('auto_sessions_light') == '5'

def test_load_is_sessions_plus_light_work_over_the_setting():
    s = home()
    with mock.patch.dict(terminal.SESSIONS, {'x': subs(2), 'y': subs(3, alive=False)}, clear=True), \
         mock.patch.object(bb, 'live_count', return_value=3):
        assert bb.subagent_count() == 2                                           # an ended session's subagents are gone with it
        assert abs(ingest.agent_load(s) - 3.4) < 1e-9 and not ingest.has_room(s)  # 3 + 2 subagents / 5: no whole slot of four left
        assert ingest.has_room(s, .6)
        s.set_setting('auto_sessions_light', '1', 't'); assert ingest.agent_load(s) == 5

def test_five_light_make_exactly_one():
    s = home(auto_sessions='1')
    with mock.patch.dict(terminal.SESSIONS, {'x': subs(4)}, clear=True), mock.patch.object(bb, 'live_count', return_value=0):
        assert ingest.has_room(s, .2)                                             # 4 x 0.2 + 0.2 is 1, never 1.0000000000000002

def test_light_work_holds_back_a_new_agent_and_says_so_truthfully():
    s = home(); tid = s.create_task({'Title': 'Plan the offsite', 'Kind': 'general'}, 't')
    with mock.patch.dict(terminal.SESSIONS, {'x': subs(5)}, clear=True), mock.patch.object(bb, 'live_count', return_value=3), \
         mock.patch.object(ingest, '_start_general') as start:
        ingest._auto_general(s, tid, 'the brief')
    start.assert_not_called()
    assert s.get_dispatch(tid)['Brief'] == 'the brief'
    said = [c['Body'] for c in s.list_comments(tid) if c['Body'].startswith('Waiting its turn')]
    assert said == ['Waiting its turn: 3 agents plus subagents already fill the 4 agent slots, and it starts by itself when there is room.']
    with mock.patch.dict(terminal.SESSIONS, {}, clear=True), mock.patch.object(bb, 'live_count', return_value=4):
        assert ingest.busy_words(s) == '4 agents are already running'

def test_a_drain_waits_on_light_load_too():
    s = home(auto_sessions='1'); tid = s.create_task({'Title': 'Plan the offsite', 'Kind': 'general'}, 't')
    s.enqueue_dispatch(tid, None, 'assistant', 'full', brief='notes')
    with mock.patch.object(bb, 'live_count', return_value=0), mock.patch.object(ingest, '_start_general', return_value=True) as start:
        with mock.patch.dict(terminal.SESSIONS, {'x': subs(1)}, clear=True): bb.drain(s)
        start.assert_not_called()                                                 # 0.2 + 1 does not fit in 1
        bb.drain(s); assert start.call_args[0][1:] == (tid, 'notes')

def test_a_start_queued_behind_agents_that_then_stop_at_their_cards_starts_on_the_clock():
    # a turn's end frees a desk (blackboard.freed); a turn that stops at its card ends nothing, and what was queued behind it waited for good
    from taskuary import waitroom
    s = home(auto_sessions='1'); tid = s.create_task({'Title': 'Plan the offsite', 'Kind': 'general'}, 't')
    s.enqueue_dispatch(tid, None, 'assistant', 'full', brief='notes')
    with mock.patch.dict(terminal.SESSIONS, {}, clear=True), mock.patch.object(ingest, '_start_general', return_value=True) as start, \
         mock.patch.object(bb, 'drain_later', side_effect=lambda st, delay=2.0: bb.drain(st)):     # the suite stops timers: the drain, at once
        with mock.patch.object(bb, 'live_count', return_value=1): waitroom.tick(s)
        start.assert_not_called()                                                 # the house still full: it keeps its place
        waitroom.tick(s)
        assert until(lambda: start.called) and start.call_args[0][1:] == (tid, 'notes')

    # the load run (2026-11-24): 99 starts queued, one at work of four slots - each general start ran its whole first turn on the drain's thread.
    # Cap 4, 12 queued starts, 1 s turns: four at work at a time, all twelve done in about three turns' time
    s = home(auto_sessions='4'); tids = [s.create_task({'Title': f'Job {i}', 'Kind': 'general'}, 't') for i in range(12)]
    for t in tids: s.enqueue_dispatch(t, None, 'assistant', '4 agents are already running')
    peak, ended, lock = [0], [], threading.Lock()
    def turn(st, tid, brief=None, *, queued=None):
        ses = NS(alive=True, task_id=tid, subagents=[], phase=lambda: 'working')
        terminal.SESSIONS[f'general:{tid}'] = ses
        with lock: peak[0] = max(peak[0], bb.live_count())
        time.sleep(1.0)                                                         # the sleep is the point: a turn that holds its slot while the rest queue
        ses.phase = lambda: 'parked'; ended.append(tid); bb.freed(st)           # the turn ends, its slot frees (general.send_prompt)
        return True
    # ...AT ONCE: a freed slot's own drain runs; the slow retry (its seconds-long timer) never fires, so only a start on the free fills a slot
    retries = []
    def later(st, delay=2.0): threading.Thread(target=bb._safe, args=(st,)).start() if delay < 1 else retries.append(delay)
    with mock.patch.dict(terminal.SESSIONS, {}, clear=True), mock.patch.object(ingest, '_start_general', side_effect=turn),          mock.patch.object(bb, 'drain_later', later):
        bb.drain(s); until(lambda: len(ended) == 12, 30)
    assert sorted(ended) == sorted(tids), f'{len(ended)} of 12 ran on freed slots alone (retries asked: {retries})'
    assert peak[0] == 4, peak                                                    # every free slot filled, never one over the cap
    assert not s.queued_dispatches()
    assert all(sum(c['Body'].startswith('Started - ') for c in s.list_comments(t)) == 1 for t in tids)

def test_no_number_of_calls_waiting_on_his_press_holds_up_the_next():
    # 2026-12-22: six agents waiting at their cards filled a pool of six, and every task after them waited in it unsaid (test_clipool). The held
    # calls shared 64 threads the same way: with 64 cards waiting, the next agent's call never ran, so its card was never even raised
    from taskuary import server
    press, up = threading.Event(), threading.Semaphore(0)
    def held(): up.release(); press.wait(30); return 'pressed'
    waits = [server._PERMIT_POOL.submit(held) for _ in range(100)]
    try:
        assert all(up.acquire(timeout=10) for _ in waits), 'every one of them is at its card'
        assert server._PERMIT_POOL.submit(lambda: 'raised').result(5) == 'raised'
    finally: press.set()
    assert [w.result(10) for w in waits] == ['pressed'] * 100
    def broke(): raise ValueError('no')
    assert isinstance(server._PERMIT_POOL.submit(broke).exception(5), ValueError)
