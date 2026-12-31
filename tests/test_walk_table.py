"""THE WALK TABLE, in process (docs/superpowers/specs/2026-10-30-walk-one-owner-design.md, 6.2): every case of
tests/fixtures/walk_table.json replayed against railwalk on the demo world laid out as the table names it (tests/walkworld.py).
The browser runner (website/browser/walk-table.test.mjs) reads the same file and clicks the same moves."""
import json
from contextlib import ExitStack
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

import pytest

import walkworld


CASES = json.loads((Path(__file__).parent / 'fixtures' / 'walk_table.json').read_text(encoding='utf-8'))['cases']


class Walk:
    """The page, as far as the walk goes: the row it has on screen, and the moves it sends."""

    def __init__(self, store, src):
        self.s, self.src, self.out, self.on, self.page = store, src, None, None, []

    def key(self, sym):
        if '-' in sym and sym.startswith('F'):
            a, b = (int(x[1:]) for x in sym.split('-'))
            return 'fyis:' + ','.join(self.key(f'F{n}') for n in range(a, b + 1))
        return walkworld.key_of(self.s, self.src, sym)

    def land(self, out):
        self.out = out
        if out.get('item'): self.on = out['item']['key']
        elif out.get('over'): self.on = None
        return out

    def lines(self):
        from taskuary import concierge, general
        return len(concierge.history(self.s, general.dock_task(self.s, 'owner')[0]['TaskId']))

    def do(self, step: str):
        from taskuary import concierge, funnel, railwalk
        words = step.split()
        verb, args = words[0], words[1:]
        press = next((a[6:] for a in args if a.startswith('press=')), None)
        args = [a for a in args if not a.startswith('press=')]
        if verb == 'start': return self.land(railwalk.start(self.s, press=press))
        if verb == 'next':
            read, self.page = [self.key(x) for x in self.page], []
            return self.land(railwalk.next(self.s, self.on, press=press, read=read))
        if verb == 'next-to-end':
            for _ in range(40):
                if self.do('next').get('item') is None: return self.out
            raise AssertionError('the walk never reached its end')
        if verb == 'back': return self.land(railwalk.back(self.s, self.on, press=press))
        if verb == 'open': return self.land(railwalk.open(self.s, self.key(args[0]), press=press))
        if verb == 'heading': return self.land(railwalk.section(self.s, args[0], press=press))
        if verb == 'leave':
            how = args[1]
            until = (datetime.now() + timedelta(days=3)).strftime('%Y-%m-%d 08:00') if how == 'remind' else None
            note = 'Sorted with the floor team.' if how == 'note' else None
            return self.land(railwalk.leave(self.s, self.key(args[0]), how, press=press, note=note, until=until))
        if verb == 'send':
            sym, closes, live = args[0], args[1] in ('closes', 'live'), args[1] == 'live'
            if closes and 'rid' in self.src[sym]: self.s.decide_review(self.src[sym]['rid'], 'approved', 'Sent.', 'owner')
            # ...`live`: the reply went with the task's agent still open - Send and close stops it and closes, behind the press (2026-11-11)
            from types import SimpleNamespace
            from taskuary import terminal
            agent = {'w-live': SimpleNamespace(sid='w-live', task_id=self.src[sym].get('tid'), alive=True)} if live else {}
            def job(store, tid, **k): terminal.SESSIONS.pop('w-live', None); concierge.close_task(store, tid, k.get('actor') or 'owner')   # the write-up's close
            with mock.patch.dict(terminal.SESSIONS, agent), mock.patch('taskuary.writeup.start', job):
                return self.land(railwalk.leave(self.s, self.key(sym), 'sent', press=press))
        # ...and the page reads the rail at the arrival's own wake-up (the live FEED): no press builds it (railwalk._known, 2026-12-10)
        if verb == 'arrive': out = walkworld.arrive(self.s, self.src, args[0]); funnel.pile(self.s); return out
        if verb == 'close-elsewhere': return walkworld.close_elsewhere(self.s, self.src, args[0])
        if verb == 'agent-closes': return walkworld.agent_closes(self.s, self.src, args[0])
        if verb == 'watch': return walkworld.watch(self.s, self.src, args[0])
        if verb == 'read':
            funnel.settle(self.s, self.key(args[0]), 'surfaced', 'owner', read=True); return walkworld.reconcile(self.s)
        if verb == 'new-chat': funnel.reset_walk(self.s); self.on = None; return None
        if verb == 'phone':
            # the phone's own roads - its Walk pick and its Next tap - on the phone chat's own walk: the desk keeps its own (railwalk.seat)
            from taskuary import remote_assistant
            with railwalk.seated('whatsapp:phone'):
                if args[0] == 'start': remote_assistant.walk(self.s, 'owner', opener=False)
                else:
                    with concierge.delivering(concierge.PHONE):
                        remote_assistant.run_act(self.s, {'t': 'next'}, {'key': railwalk.on(self.s)} if railwalk.on(self.s) else None, 'owner')
                on = railwalk.on(self.s)
                return self.land({'item': {'key': on} if on else None, 'walk': railwalk.peek(self.s)})
        if verb == 'reload':
            walk = railwalk.peek(self.s)
            self.on = walk['on']
            self.out = {'item': {'key': walk['on']} if walk['on'] else None, 'walk': walk}
            return self.out
        if verb == 'reports-page': self.page.append(args[0]); return None
        if verb == 'peek':
            below = railwalk.peek(self.s).get('below')
            assert below == self.key(args[0]), f'below {below}, wanted {args[0]}'
            return None
        raise ValueError(f'unknown step: {step}')


@pytest.fixture
def world():
    from loguru import logger
    from taskuary import demo, funnel, server, terminal
    from taskuary.processing_startup import initialize
    from taskuary.store import MemoryStore
    from taskuary import assistant
    with ExitStack() as st:
        st.enter_context(mock.patch.object(terminal, 'live_sessions', return_value=[]))
        st.enter_context(mock.patch.dict(assistant._AGENDA))          # M1 lives in the agenda cache: never past this test
        funnel.invalidate(); funnel.forget_states()
        s = MemoryStore()
        st.enter_context(mock.patch.object(server, 'store', s))
        demo.seed(s)
        initialize(s, live_state=[])
        src = walkworld.build(s)
        yield s, src
        funnel.invalidate()


def check(w: Walk, case: dict, out, before: int):
    from taskuary import lanes, railwalk
    s, src = w.s, w.src
    items = walkworld.rows(s)
    want, rid = case['expect'], case['id']
    shown = (out or {}).get('item') or ({'key': w.on} if w.on and want != 'END' else {})   # Back with nothing behind it moves nothing
    trail = walkworld.dump(s, src)
    if want == 'END':
        assert not shown and (out.get('walk') or {}).get('ended'), f'{rid}: wanted the end, got {shown.get("key")} - rail {trail}'
    elif want == 'NEW':
        tids = {v.get('tid') for v in src.values()}
        assert shown.get('tid') and shown['tid'] not in tids, f'{rid}: wanted a new task, got {shown.get("key")}'
    elif '-' in want:
        assert shown.get('key') == w.key(want), f'{rid}: wanted {want}, got {shown.get("key")} - rail {trail}'
    else:
        got = walkworld.symbol_of(s, src, shown.get('key') or '', walkworld.rows(s, full=True)) if shown else None
        got = got or (walkworld.symbol_of(s, src, shown['key']) if shown else None)
        assert got == want, f'{rid}: wanted {want}, got {got} ({shown.get("key")}) - rail {trail}'
    for sym in case.get('read') or ():
        assert not any(walkworld.matches(r, src[sym]) for r in items), f'{rid}: {sym} should have been read off the rail - {trail}'
    for sym in (case.get('rail') or {}).get('has') or ():
        assert any(walkworld.matches(r, src[sym]) for r in items), f'{rid}: {sym} should be on the rail - {trail}'
    for sym in (case.get('rail') or {}).get('not') or ():
        assert not any(walkworld.matches(r, src[sym]) for r in items), f'{rid}: {sym} should be off the rail - {trail}'
    for sym in case.get('later') or ():
        row = next((r for r in items if walkworld.matches(r, src[sym])), None)
        assert row and lanes.level_of(row) == 'later', f'{rid}: {sym} should be under For later - {trail}'
    for sym in case.get('watching') or ():
        row = next((r for r in items if walkworld.matches(r, src[sym])), None)
        assert row and lanes.level_of(row) == 'watching', f'{rid}: {sym} should be under Watching - {trail}'
    # a task its agent closed stays in Tasks, in its place, until read (the owner, 2026-11-02) - never under Reports
    for sym in case.get('finished') or ():
        row = next((r for r in items if walkworld.matches(r, src[sym])), None)
        assert row and lanes.level_of(row) == 'task' and row.get('kind') == 'agentdone', f'{rid}: {sym} should be an agent-finished task under Tasks - {trail}'
    if case.get('urgent'):
        row = next(r for r in items if walkworld.matches(r, src[case['urgent']]))
        assert lanes.is_urgent(row) and lanes.level_of(row) == 'task', f'{rid}: {case["urgent"]} is urgent, walked in its place'
    if 'lines' in case: assert w.lines() - before == case['lines'], f'{rid}: {w.lines() - before} new chat lines'
    # ...the end offers the walk again on the bar and nothing else: the rows it walks are on the rail, one click each (the owner, 2026-11-10)
    if case.get('again'): assert [(c.get('verb'), c.get('bar')) for c in out.get('chips') or []] == [('walk', True)], f'{rid}: the end offered {out.get("chips")}'
    if case.get('desk'): assert railwalk.on(s) == w.key(case['desk']), f'{rid}: the desk is on {railwalk.on(s)}'
    walk = railwalk.peek(s)
    if 'back' in case: assert (walk.get('behind') is not None) == case['back'], f'{rid}: Back {"on" if walk.get("behind") else "off"} - behind {walk.get("behind")}'
    if walk.get('behind'): assert walk['behind']['title'] and walk['behind']['key'] != walk['on'], f'{rid}: Back names {walk["behind"]}'
    # ONE ORDER: the walk's line is the rail's own drawing order, For later and rows still settling taken out
    assert [r['key'] for r in railwalk.line(items)] == [r['key'] for r in items if lanes.level_of(r) != 'later' and not r.get('settling')]


@pytest.mark.parametrize('case', CASES, ids=[c['id'] for c in CASES])
def test_walk_table(world, case):
    s, src = world
    w = Walk(s, src)
    for step in case['steps']: w.do(step)
    before = w.lines()
    out = w.do(case['action'])
    check(w, case, out, before)
    if case.get('then'):
        out = w.do(case['then']['action'])
        check(w, {'id': case['id'] + '+', **case['then']}, out, w.lines())


def test_the_world_is_the_table():
    """The world itself, in the table's order - what every case stands on."""
    from loguru import logger
    from taskuary import assistant, demo, funnel, lanes, terminal
    from taskuary.processing_startup import initialize
    from taskuary.store import MemoryStore
    with mock.patch.object(terminal, 'live_sessions', return_value=[]), mock.patch.dict(assistant._AGENDA):
        funnel.invalidate()
        s = MemoryStore(); demo.seed(s); initialize(s, live_state=[])
        src = walkworld.build(s)
        assert [sym for _, sym in walkworld.dump(s, src)] == list(walkworld.ORDER)
        assert [lv for lv, _ in walkworld.dump(s, src)] == ['task'] * 7 + ['later'] + ['reports'] * 3 + ['ideas'] + ['fyi'] * 7
        funnel.invalidate()


def test_peek_says_what_next_reads(world):
    """`walk.reads` is the page's word, at the press, that the row on screen leaves with Next (rule 4): it takes it off the rail then,
    not when the answer lands (2026-11-01). So it is exactly the rows Next reads off the rail - a task, a meeting stay; a report, the
    idea, an fyi go. An fyi batch put up by Next reads too."""
    from taskuary import railwalk
    s, src = world
    w = Walk(s, src)
    for sym in ('T1', 'M1', 'R1', 'I1', 'F7'):
        w.do(f'open {sym}')
        reads = railwalk.peek(s)['reads']
        w.do('next')
        assert reads == (not any(walkworld.matches(r, src[sym]) for r in walkworld.rows(s))), f'{sym}: peek said reads={reads}'
    w.do('open R3'); w.do('next')
    assert w.on.startswith('fyis:') and railwalk.peek(s)['reads'], 'the batch Next put up is read by the next Next'

def test_back_onto_a_batch_that_was_read_shows_it_whole_and_reads_nothing(world):
    """All read, next takes the batch off the rail. Back shows the same batch, every FYI of it, and none of them comes back unread."""
    s, src = world
    w = Walk(s, src)
    batch = w.do('open F1-F4')['item']['key']
    w.do('leave F1-F4 all_read')
    out = w.do('back')
    assert out['item']['key'] == batch and len(out['item']['items']) == 4
    assert not any(walkworld.matches(r, src[f'F{n}']) for r in walkworld.rows(s) for n in range(1, 5)), 'Back put a read FYI back on the rail'


def test_a_close_that_lands_after_another_row_was_opened_moves_nothing(world):
    """Mark done on a working agent is answered when its write-up is in, a Send's close a beat after the send. A row the owner opened in
    between is the one on his table: the close runs its act, and the walk - and so the table - stays on that row (`away`). It moved to
    the row below the one closed, and the page drew that over the row he had just opened."""
    from taskuary import railwalk
    s, src = world
    w = Walk(s, src)
    w.do('open T1'); t1 = w.on
    w.do('open T3'); t3 = w.on
    out = railwalk.leave(s, t1, 'done', away=True)
    assert out['item'] is None and out['away'] and t1 in out['read'] and 'kept' not in out
    assert s.get_task(src['T1']['tid'])['Status'] == 'done', 'the act ran'
    assert railwalk.on(s) == t3 == out['walk']['on'], 'the walk stays on the row he opened'
    assert not any(walkworld.matches(r, src['T1']) for r in walkworld.rows(s))
    assert railwalk.leave(s, w.key('T2'), 'next', away=True)['item'] is None and railwalk.on(s) == t3, "a hand-off's walk-on the same"
    assert w.do('next')['item']['key'] == w.key('T4'), 'Next goes on from the row on the table'


def test_next_says_what_it_read(world):
    """`read` on Next's answer: the rail rows that press read - the page took them off at the press and gives back only a row that is not
    there (a read that failed), never on the strength of a rail built before the read (the owner, 2026-11-02: a passed report stayed)."""
    s, src = world
    w = Walk(s, src)
    w.do('open R1'); r1 = w.on
    assert w.do('next')['read'] == [r1], 'Next on a report reads it'
    w.do('open T1')
    assert w.do('next')['read'] == [], 'Next on a task reads nothing'



def test_next_on_the_last_fyi_ends_the_walk_with_news_above(world):
    """The owner, 2026-11-30: Next on his one FYI went back to the task he had open. He had opened T1 and walked on; its sender wrote again
    (a +N on its row - a reply never moves it); he opened the last FYI by its row and pressed its Next. Next went up to T1 - the bottom
    sent the walk to the first row with news (2026-11-18). Next is the row below, and at the bottom the walk's end (rules 2 and 6): the FYI
    is read, nothing above is put up, and T1 keeps its +N on the rail for him to see."""
    from taskuary import railwalk
    from taskuary.testing import Factory
    s, src = world
    w = Walk(s, src)
    w.do('open T1'); w.do('next')
    f = Factory(s); f.actor = 'triage'
    mid = f.message(task_id=src['T1']['tid'], subject='Re: Northwind ledger close - the June variance', from_name='Gail Moreno',
                    from_email='gail@northwind.example', sent_at=walkworld._stamp(walkworld.datetime.now()), body='Any update on this?',
                    conversation_id='walkworld:T1')
    f.route(mid, src['T1']['tid'], 'attach', 'a follow-up')
    walkworld.reconcile(s)
    assert next(r for r in walkworld.rows(s) if walkworld.matches(r, src['T1'])).get('new_n'), 'the reply is not a +N on T1'
    fyi = w.key('F7')
    assert w.do('open F7')['item']['key'] == fyi, 'the last FYI opened by its row is itself'
    assert railwalk.peek(s)['below'] is None, 'the page drew a row above as the one below the last FYI'
    out = w.do('next')
    assert out.get('item') is None and out.get('over'), f'Next on the last FYI went to {(out.get("item") or {}).get("key")}, not the walk\'s end'
    assert fyi in out['read'], 'Next on the last FYI did not read it'
    assert next(r for r in walkworld.rows(s) if walkworld.matches(r, src['T1'])).get('new_n'), 'the walk cleared the +N on a row it never put up'



def test_next_on_a_batch_reads_it_after_the_other_surface_moved_the_walk(world):
    """A second window on the desk moved its walk. The desk has an FYI batch on its table; the other window opens a task, so the stored walk is
    on that task; then the desk's Next names its batch. The batch was not the walk's held row and no rail row carries a batch's key, so its
    kind read as `none`: nothing was read, the answer said so, and the page gave the batch back unread under a walk that had moved on."""
    from taskuary import railwalk
    s, src = world
    w = Walk(s, src)
    w.do('open I1'); w.do('next')
    batch = w.on
    assert batch == w.key('F1-F4')
    railwalk.open(s, w.key('T1'))                     # ...the other window's pick: the walk now stands on T1
    out = railwalk.next(s, batch)
    assert sorted(out['read']) == sorted(railwalk.members_of(batch)), f'the batch Next left was not read: {out["read"]}'
    assert not any(walkworld.matches(r, src[f'F{n}']) for r in walkworld.rows(s) for n in range(1, 5))


# ...ONE RULE FOR EVERY KIND (the owner, 2026-12-01: "for search if you click on it, it should put it back on rail like it never left for all
# items. one rule for all correct?"): an FYI, a report, a dashboard, an idea, a task its agent closed (D1) and a task HE closed (C1, never on it)
@pytest.mark.parametrize('sym', ['F7', 'R1', 'R3', 'I1', 'D1', 'C1', 'W1'])
def test_a_search_pick_brings_it_back_until_he_reads_it(world, sym):
    """Search reopens tasks. Other picks remain unread until Next on that result."""
    from taskuary import lanes, railwalk
    from taskuary.testing import Factory
    s, src = world
    if sym == 'W1':
        f = Factory(s); tid = f.task(title='Northwind social post drafts', status='in_progress', kind='general', Source='workflow')
        s._exec("UPDATE task SET CreatedAt=datetime('now', '-60 days') WHERE TaskId=?", (tid,))
        f.review(tid, status='no_reply', kind='action', reason='What idea should the posts lead with?', draft='{}')
        s.update_task(tid, {'Status': 'done'}, 'owner'); src['W1'] = {'tid': tid}; walkworld.reconcile(s)
    w = Walk(s, src)
    on = lambda: any(walkworld.matches(r, src[sym]) for r in walkworld.rows(s))
    seen = lambda: next((lanes.level_of(r), r['title']) for r in walkworld.rows(s) if walkworld.matches(r, src[sym]))
    was = ('task', s.get_task(src[sym]['tid'])['Title']) if sym in ('C1', 'W1') else seen()
    if sym not in ('C1', 'W1'): w.do(f'open {sym}'); w.do('next')
    assert not on(), f'{sym}: Next did not read it off the rail'
    key = (f"idea:{src[sym]['idea']}" if 'idea' in src[sym] else f"task:{src[sym]['tid']}" if 'tid' in src[sym]
           else f"msg:{src[sym]['mid']}")                                                   # the key a search hit opens by
    assert railwalk.open(s, key)['item'] and (walkworld.reconcile(s) or not on()), f'{sym}: a plain open brought it back'
    picked = w.land(railwalk.open(s, key, back=True))['item']['key']
    walkworld.reconcile(s)
    assert on(), f'{sym}: the search pick did not bring it back onto the rail'
    row = next(r for r in walkworld.rows(s) if walkworld.matches(r, src[sym]))
    assert row.get('unread'), f'{sym}: back on the rail but not unread'
    assert seen() == was, f'{sym}: back as {seen()}, it was {was}'
    if 'tid' in src[sym]: assert s.get_task(src[sym]['tid'])['Status'] == 'open'
    w.do('open T1'); w.do('next'); walkworld.reconcile(s)
    assert on(), f'{sym}: opening another task and its Next took it off the rail again'
    out = railwalk.next(s, picked); walkworld.reconcile(s)
    if 'tid' in src[sym]:
        assert picked not in out['read'] and on(), 'Next must leave the reopened task in Tasks'
    else:
        assert picked in out['read'] and not on(), f'{sym}: his own read of it did not take it off'


def test_search_picks_unread_agent_finish_already_on_rail(world):
    from taskuary import railwalk
    s, src = world
    tid = src['D1']['tid']
    row = next(r for r in walkworld.rows(s) if r.get('tid') == tid)
    assert row['kind'] == 'agentdone'
    picked = railwalk.open(s, row['key'], back=True)
    assert s.get_task(tid)['Status'] == 'open'
    assert not picked['walk']['reads']
    railwalk.next(s, picked['item']['key'])
    walkworld.reconcile(s)
    assert any(r.get('tid') == tid and r['kind'] != 'agentdone' for r in walkworld.rows(s))


KINDS = ('T1', 'T3', 'T4', 'T5', 'D1', 'R1', 'R3', 'I1', 'F1', 'F1-F4')
SINCE = ('nothing', 'agent working', 'agent failed', 'agent stopped', 'closed', 'reopened', 'card', 'question')
@pytest.mark.parametrize('sym,since', [(k, x) for k in KINDS for x in (SINCE if k[0] in 'TD' else SINCE[:1])])
def test_what_the_page_takes_off_at_next_stays_off_unless_it_waits_for_him(world, monkeypatch, sym, since):
    '''Every kind of row, in every state its task can reach while he looks at it (2026-12-30: "this should never freaking happen"). The page takes a row off at
    his press on the walk's own word (`reads`): the read must land, or the row comes back. The one reason to stay is a move that is his.'''
    from taskuary import general, railwalk, testing
    s, src = world; tid = src.get(sym, {}).get('tid'); w = Walk(s, src); key = w.key(sym)
    takes_off = railwalk.open(s, key)['walk']['reads']; before = {r['key'] for r in walkworld.rows(s)}; mine = {w.key(f'F{n}') for n in range(1, 5)} if '-' in sym else {key}
    if since == 'agent working': monkeypatch.setattr(general, 'working', lambda st, t: t == tid)
    if since in ('agent failed', 'agent stopped'): testing.Factory(s).run(tid, agent='general', status='failed' if since == 'agent failed' else 'stopped')
    if since in ('closed', 'reopened'): s.update_task(tid, {'Status': 'done' if since == 'closed' else 'open'}, 'owner')
    if since in ('card', 'question'): s.add_review({'TaskId': tid, 'Kind': 'question' if since == 'question' else 'action', 'Status': 'pending', 'DraftText': 'Which month?'})
    read = set(railwalk.next(s, key, rows=railwalk._known(s))['read']); walkworld.reconcile(s); left = {r['key'] for r in walkworld.rows(s)}
    his = since in ('reopened', 'card', 'question')
    if takes_off and not his: assert mine <= read and not mine & left, 'taken off the page, and back a moment later'
    if his: assert not mine & read and any(r.get('tid') == tid for r in walkworld.rows(s)), 'what waits for him was read behind his back'
    if not takes_off and since != 'closed': assert mine & before <= left, 'left by the page, and gone all the same'


def test_next_on_a_done_task_takes_it_off_while_its_agent_says_its_last_words(world, monkeypatch):
    "His Dismiss woke the agent of a closed task; Next took the row off the page, the server had not read it, and it was back in half a second."
    from taskuary import general, railwalk
    s, src = world; tid = src['D1']['tid']; key = next(r['key'] for r in walkworld.rows(s) if r.get('tid') == tid); assert railwalk.open(s, key)['walk']['reads']
    monkeypatch.setattr(general, 'working', lambda st, t: t == tid)
    assert key in railwalk.next(s, key, rows=railwalk._known(s))['read']; walkworld.reconcile(s); assert not any(r.get('tid') == tid for r in walkworld.rows(s))
@pytest.mark.parametrize('since', ['reopened', 'card', 'question'])
def test_moving_on_from_a_finished_task_that_is_his_move_again_reads_nothing(world, since):
    """The table keeps the row as it was put up; its agent asked again while he stood on it, and Next marked the task read and took its row off."""
    from taskuary import railwalk
    s, src = world
    tid = src['D1']['tid']; key = next(r['key'] for r in walkworld.rows(s) if r.get('tid') == tid)
    assert railwalk.open(s, key)['walk']['reads'], 'a finished task is read by moving on'
    if since == 'reopened': s.update_task(tid, {'Status': 'open'}, 'triage')
    if since != 'reopened': s.add_review({'TaskId': tid, 'Kind': 'question' if since == 'question' else 'action', 'Status': 'pending', 'DraftText': 'Which month?'})
    out = railwalk.next(s, key, rows=railwalk._known(s))
    assert key not in out['read'] and not s._one("SELECT 1 x FROM funnel_state WHERE Key=? AND Status='surfaced'", (key,))
    walkworld.reconcile(s); assert any(r.get('tid') == tid for r in walkworld.rows(s))


def test_the_fyi_heading_opens_the_handful_next_reads(world):
    "The heading rang six FYIs on the rail and opened the first alone (2026-12-31)."
    from taskuary import railwalk
    s, src = world; w = Walk(s, src); four = [w.key(f'F{n}') for n in range(1, 5)]; out = railwalk.section(s, 'fyi')
    assert railwalk.members_of(out['item']['key']) == four and set(railwalk.next(s, out['item']['key'])['read']) == set(four)


@pytest.mark.parametrize('by', ['name', 'row', 'back'])
def test_next_off_a_closed_task_reads_the_mail_that_came_on_it(world, by):
    """A mail came on a task he had closed: its news is a row of its own, and Next off the task read nothing - the row stood there after every
    press, under a button saying Reopen task (2026-12-31). The mail was in the chat he had just read."""
    from taskuary import railwalk
    from taskuary.testing import Factory
    s, src = world; s.set_setting('fyi_filed_since', '2026-01-01 00:00:00', 'test'); tid = src['C1']['tid']; f = Factory(s); f.actor = 'triage'; at = walkworld._stamp(datetime.now() + timedelta(seconds=2))
    mid = f.message(task_id=tid, status='filed', subject='Trainly seats: one more', from_name='Erin Blake', from_email='erin@northwind.example', sent_at=at, body='The seats are on.', conversation_id='walkworld:C1')
    f.route(mid, tid, 'file', 'nothing new to do'); s._exec('UPDATE route SET VerdictJson=? WHERE MessageId=?', ('{"verdict": "fyi"}', mid)); s._exec('UPDATE message SET CreatedAt=? WHERE MessageId=?', (at, mid)); walkworld.reconcile(s)
    news = f'filed:{mid}'; on = lambda: {r['key'] for r in walkworld.rows(s)}
    assert news in on()
    key = railwalk.open(s, news if by == 'row' else f'task:{tid}')['item']['key']
    if by == 'back': railwalk.open(s, Walk(s, src).key('T1')); key = railwalk.open(s, f'task:{tid}')['item']['key']
    others = on() - {news}
    assert railwalk.next(s, key, rows=railwalk._known(s))['read'] == [news]
    walkworld.reconcile(s); assert on() == others
