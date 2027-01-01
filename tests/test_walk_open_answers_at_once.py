"""A ROW CLICKED ANSWERS WITHOUT BUILDING THE RAIL (the owner, 2026-11-04: "i clicked a watching task and there is no next/back thing yet?
took a long time to light up why?"). Back and Next stand greyed until a walk move lands (2026-11-03), and the open's own read of the row's
"+N" emptied the pile cache, so its answer built the whole rail before it went: ~0.5 s of a click on 450 rows, more on a real home. The
answer now carries the cached rail only when nothing moved; else none, and the page reads it after the answer has drawn."""
import json
from unittest import mock

from test_walk_table import world, Walk  # noqa: F401 - the walk table's world


def _open(sym_key):
    from taskuary import server
    return json.loads(server.walk_open(server.RailWalkBody(key=sym_key)).body)


def test_a_watched_row_clicked_answers_with_the_walk_and_builds_no_rail(world):
    from taskuary import funnel, server
    s, src = world
    w = Walk(s, src)
    w.do('start'); w.do('watch T5')
    server._pile_along(force=False)                   # the rail on screen, cached
    key = w.key('T5')
    with mock.patch.object(funnel, 'build', wraps=funnel.build) as built:
        out = _open(key)
    assert out['item']['key'] == key and out['walk']['on'] == key and out['walk']['behind']
    assert built.call_count == 0, 'the open built the rail before answering'
    assert out['pile'] is None, 'a rail the open itself made stale rode along'
    # ...and the rail the page then reads has the row under Watching, with the row below it for Next
    p = server._pile_along(force=False)
    assert p['walk']['on'] == key and p['walk']['below'] == w.key('R1')
    assert next(r for r in p['items'] if r['key'] == key)['watching']


def test_a_section_heading_still_carries_the_rail(world):
    """Only the row click drops it: a heading opens its first row by the rail it reads, as before."""
    from taskuary import server
    s, src = world
    server._pile_along(force=False)
    out = json.loads(server.walk_open(server.RailWalkBody(level='reports')).body)
    assert out['item']['key'] == Walk(s, src).key('R1') and out['pile'] and out['pile']['walk']


# NEXT TURNS BLUE AS SOON AS THE MOVE SAVES (the owner, 2026-11-06): the page's Next, Back and close ask for the light answer - the move
# saved, the walk's word with the row below it, and the rail read behind it
def _walk(route, **body):
    from taskuary import server
    return json.loads(getattr(server, f'walk_{route}')(server.RailWalkBody(light=True, **body)).body)


def test_a_light_next_answers_without_building_the_rail_and_names_the_row_below(world):
    from taskuary import funnel, server
    s, src = world
    w = Walk(s, src)
    first = w.do('start')['item']['key']
    server._pile_along(force=False)
    with mock.patch.object(funnel, 'build', wraps=funnel.build) as built:
        out = _walk('next', from_key=first, press='light-p1')
    assert built.call_count == 0, 'the light Next built the rail before answering'
    on = out['item']['key']
    assert on != first and out['walk']['on'] == on and out['walk']['behind']['key'] == first and out['walk']['below'], out['walk']
    # ...a rail rides only when it cost nothing (the cache, nothing moved since): else none, and the walk's word is whole without it
    assert out['pile'] is None or out['pile']['walk']['on'] == on
    # ...the row it names below is the one the next press brings, and the rail read behind says the same
    p = server._pile_along(force=False)
    assert p['walk']['on'] == on and p['walk']['below'] == out['walk']['below']
    again = _walk('next', from_key=on, press='light-p2')
    assert again['item']['key'] == out['walk']['below'], 'a second press moved from the row on screen, one row on'
    # ...and a repeat of the first press is the same answer, never a second move
    assert _walk('next', from_key=first, press='light-p1')['item']['key'] == on


def test_a_light_back_names_the_row_above_and_below(world):
    from taskuary import server
    s, src = world
    w = Walk(s, src)
    first = w.do('start')['item']['key']; second = w.do('next')['item']['key']
    out = _walk('back', from_key=second, press='light-b1')
    assert out['item']['key'] == first and out['walk']['below'] == second


def test_the_heavy_answer_still_carries_the_rail(world):
    """Without `light` (the phone, an older page) the rail rides as before."""
    from taskuary import server
    s, src = world
    first = Walk(s, src).do('start')['item']['key']
    out = json.loads(server.walk_next(server.RailWalkBody(from_key=first, press='heavy-h1')).body)
    assert out['pile'] and out['pile']['walk']['on'] == out['item']['key']


# INSTANT IS THE GOAL FOR EVERY BUTTON (the owner, 2026-12-14): a move writes nothing to the task it lands on, and sends nothing the page holds
def test_a_press_on_the_desk_keeps_no_line_and_writes_nothing_to_the_task_it_lands_on(world):
    """Next, Back and a row click kept "Next up: TQ-0001." in the Assistant's chat and copied it onto the task: that copy moved the task's
    chat, so the read the page held of it ahead of the press was let go by the press itself."""
    from taskuary import chatlog, concierge, general
    s, src = world
    w = Walk(s, src)
    first = w.do('start')['item']
    dock = general.dock_task(s, 'owner')[0]['TaskId']
    tids = [src[x]['tid'] for x in ('T1', 'T2', 'T5')]
    # ...the chat log's worker is through with what built this world before the stamps are read, and with what the moves left before they are again
    assert chatlog.settled(30)
    lines, stamps, said = len(concierge.history(s, dock)), [chatlog.stamp(s, t) for t in tids], [len(s.list_comments(t)) for t in tids]
    out = _walk('next', from_key=first['key'], press='quiet-1')
    assert out['say'] and out['item']['tid'] == src['T2']['tid'], 'the answer still names the row it brought'
    _walk('back', from_key=out['item']['key'], press='quiet-2'); _open(w.key('T5')); assert chatlog.settled(30)
    assert len(concierge.history(s, dock)) == lines, 'a press on the desk kept a line in the Assistant\'s chat'
    assert [len(s.list_comments(t)) for t in tids] == said, 'a move copied its line onto the task it landed on'
    assert [chatlog.stamp(s, t) for t in tids] == stamps, 'a move moved the chat of the task it landed on: the read held of it was let go'


def test_the_row_on_the_table_is_still_the_chats_last_line_after_a_reload(world):
    "The page draws the table's card as a line of its chat: with no line kept for a press, the chat as read says the row on the table last."
    from taskuary import server
    s, src = world
    w = Walk(s, src)
    on = _walk('next', from_key=w.do('start')['item']['key'], press='reload-1')['item']
    state = server.concierge_state()
    assert state['current']['key'] == on['key'] and state['messages'][-1]['card']['key'] == on['key']
    assert [m['card']['key'] for m in state['messages'] if m.get('card')].count(on['key']) == 1, 'once'


def test_a_move_onto_a_task_the_page_holds_sends_no_open_until_a_write_moves_it(world):
    """Every Next and Back built the whole open of the task it landed on inside the press and sent it, over the read the page had drawn its
    row from. The page says the name of the open it holds (`have`); the answer brings the open only where that is no longer its name."""
    from taskuary import chatlog, server
    s, src = world
    w = Walk(s, src)
    first = w.do('start')['item']; assert chatlog.settled(30)          # ...a row the worker puts moves the open's name
    # ...one nobody has read yet is never built in the press (2027-01-01: 5.7 of a Next's 6.2 s): the answer says so, and the page reads it behind
    with mock.patch.object(server, '_open_read', wraps=server._open_read) as read:
        out = _walk('next', from_key=first['key'], press='have-1')
    tid = out['item']['tid']
    assert out['unread'] == tid and 'open' not in out and not read.call_count, 'the press built the whole task'
    name = json.loads(server.task_open_answer(tid).body)['name']
    assert name
    _walk('back', from_key=out['item']['key'], press='have-2')
    with mock.patch.object(server, '_open_read', wraps=server._open_read) as read:
        again = _walk('next', from_key=first['key'], press='have-3', have={str(tid): name})
    assert again['open'] == {'name': name, 'same': True} and again['item']['tid'] == tid and not read.call_count, 'the page holds it: nothing is read or sent'
    assert 'look' not in again, 'a read just made is not looked at again'
    # ...a read gone old still answers at once, and says so: the look is the page's to ask behind the move, never the press's to wait for
    _walk('back', from_key=again['item']['key'], press='have-3b')
    with mock.patch.object(server, 'OPEN_LOOK', -1.), mock.patch.object(server, '_open_read', wraps=server._open_read) as read:
        old = _walk('next', from_key=first['key'], press='have-3c', have={str(tid): name})
    assert old['open'] == {'name': name, 'same': True} and old['look'] == tid and not read.call_count
    again = old
    # ...a write to the task moves its name: the open the page holds is no longer it, and the page is told to read the new one
    s.add_comment(tid, 'Erin Blake', 'human', 'The file is fixed - resend when you can.')
    _walk('back', from_key=again['item']['key'], press='have-4')
    moved = _walk('next', from_key=first['key'], press='have-5', have={str(tid): name})
    assert moved['unread'] == tid and 'open' not in moved, 'an open a write moved was answered as the one the page holds'
    read = json.loads(server.task_open_answer(tid).body)
    assert read['name'] != name and 'resend when you can' in json.dumps(read), 'and the read carries the write'


def test_mark_done_reads_only_the_ideas_still_open_and_the_chat_once(world):
    """Mark done read every idea the Advisor ever raised, whole, to find the open ones about its task - and every line of the Assistant's
    chat twice, parsing each card, to ask whether the chat had proposed the close."""
    from taskuary import general
    s, src = world
    w = Walk(s, src)
    w.do('start')
    asked, chats, ideas, rows = [], [], s.list_ideas, general.chat_rows
    with mock.patch.object(s, 'list_ideas', lambda status=None, mid=None: asked.append(status) or ideas(status, mid)), \
         mock.patch.object(general, 'chat_rows', lambda st, tid, *a, **k: chats.append(tid) or rows(st, tid, *a, **k)):
        out = _walk('leave', key=w.key('T1'), how='done', press='done-1')
    assert out['item'] and s.get_task(src['T1']['tid'])['Status'] == 'done'
    assert asked and None not in asked, f'the close read every idea, of any status: {asked}'
    dock = general.dock_task(s, 'owner')[0]['TaskId']
    assert chats.count(dock) <= 2, f'the close read the Assistant\'s chat {chats.count(dock)} times'


# THE WALK'S END PAGE (the owner's live app, 2026-12-15): Back from "Good morning" stood a blank canvas for 15.7 s, Walk me through greyed over it.
# The end's walk word names both rows, so the page draws each at its press: `behind` is what Back from the end brings, `top` what the start does
def test_the_end_page_names_the_rows_back_and_walk_me_through_bring(world):
    s, src = world
    w = Walk(s, src)
    w.do('start'); end = w.do('next-to-end')
    word = end['walk']
    assert word['ended'] and not word['on'] and word['behind'] and word['top'], word
    back = _walk('back', from_key=None, press='end-b1')
    assert back['item']['key'] == word['behind']['key'], 'Back from the end brought another row than the end page named'
    assert back['walk']['top'] == word['top']
    assert _walk('start', press='end-s1')['item']['key'] == word['top'], 'Walk me through brought another row than the end page named'


def test_a_move_onto_a_task_the_page_holds_builds_no_open_even_where_none_is_kept(world):
    """A long chat's open is built in the press wherever the server keeps none of it (a restart, a write since let it go): Back from the end page
    onto such a task was 1.2 s. The page holds it by name - the name alone answers."""
    from taskuary import chatlog, server
    s, src = world
    w = Walk(s, src)
    first = w.do('start')['item']; assert chatlog.settled(30)          # ...a row the worker puts moves the open's name
    out = _walk('next', from_key=first['key'], press='kept-1')
    tid = out['item']['tid']; name = json.loads(server.task_open_answer(tid).body)['name']
    _walk('back', from_key=out['item']['key'], press='kept-2')
    server._opens()[0].clear()
    with mock.patch.object(server, '_open_read', wraps=server._open_read) as read:
        again = _walk('next', from_key=first['key'], press='kept-3', have={str(tid): name})
    assert again['open'] == {'name': name, 'same': True} and not read.call_count, 'the open was built for a page that holds it'
