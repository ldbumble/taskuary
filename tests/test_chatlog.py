"""ONE LOG PER TASK (chatlog.py; the owner's approved redesign A, 2026-11-19). A task's chat is appended once, at the place each thing gets
then, and only what can change is updated in place. Invented people only."""
import json, time
from unittest import mock

import pytest

from taskuary import chatlog, turnend
from taskuary.card import drawn as card_drawn
from taskuary.store import MemoryStore
from tests.waiting import until


def words(t) -> str:
    "What turn `t` said: its said rows, each written once (one transcript, pass 4) - a served turn carries no `text` of its own."
    return '\n\n'.join(str(x.get('text') or '') for x in t.get('steps') or [] if x.get('k') == 'said')


def world(kind='general'):
    s = MemoryStore()
    return s, s.create_task({'Title': 'Vendor review for Erin', 'Kind': kind, 'Status': 'in_progress'}, 'owner')


# HIS OWN EMAIL QUEUES LIKE EVERY CARD (the owner, 2026-12-02: "everything should queue"): kept behind the agent's card on his screen, never
# drawn beside it, and at the foot once that one is settled
@pytest.mark.timeout(60)
def test_his_own_email_waits_behind_the_card_on_his_screen_and_comes_at_the_foot():
    from taskuary import conversation, general, proposals
    s, tid = world()
    general.wait_line(s, tid, 'Send Paula the numbers and archive the old sheet', line_id='l-1'); conversation.hear(s, tid, ['l-1'], turn=True)
    proposals.queue(s, tid, {'action': 'shell_act', 'sid': 'run1', 'command': 'rm -rf /srv/northwind/old-sheet', 'cwd': '/w', 'what': 'delete old-sheet',
                             'why': 'outside'}, 'agent')
    mine = s.add_review({'TaskId': tid, 'Kind': 'slot', 'Status': 'pending', 'DraftText': 'Paula - the numbers are attached.',
                         'Reason': 'your email - send it when you are ready', 'Deliver': json.dumps({'channel': 'email', 'to': ['paula@northwind.example'], 'cc': []})})
    chatlog.advance(s, tid)
    drawn = lambda: [c.get('review') for x in conversation.items(s, tid)['items'] for c in ([x] if x['kind'] == 'card' else x.get('cards') or [])]
    [act] = drawn()
    assert act != mine, 'one card on his screen: his email waits behind it'
    s.decide_review(act, 'rejected', None, 'owner'); chatlog.advance(s, tid)
    assert drawn() == [act, mine], 'his email at the foot once the first is settled'


def test_the_note_of_a_run_that_left_is_put_once_splits_no_turn_and_wakes_nobody_when_put_again():
    """The frozen-copy walk (2026-12-08): a turn a gone process left 'starting', and the chat at rest (chatlog.rest) put the run's note on every
    read of the task. The note split that turn - it went on under the note - and that new turn was the next read's newest, so each read put a
    note and a turn more, and woke the page, which read the task and the rail again: eight rail reads in six seconds, for good."""
    s, tid = world('coding')
    chatlog.put(s, tid, 'turn', 't:1', {'started': 1.0}, state='starting')
    rows = lambda: [(r['Key'], r['Kind'], r['State']) for r in s._rows('SELECT Key, Kind, State FROM chatlog WHERE TaskId=? ORDER BY Id', (tid,))]
    with mock.patch.object(s, '_poke') as woke:
        for _ in range(3): chatlog.put(s, tid, 'note', 'n:left:t:1', {'text': 'It stopped before it finished.'}, src='idle')
    assert rows() == [('t:1', 'turn', 'starting'), ('n:left:t:1', 'note', None)], rows()
    assert woke.call_count == 1, f'put again as it stands, the note woke the page {woke.call_count - 1} more times'


def test_an_item_is_appended_once_and_keeps_its_place_through_every_update():
    s, tid = world()
    a = chatlog.put(s, tid, 'line', 'l-1', {'text': 'Send Erin the review', 'at': 100.0})
    t = chatlog.put(s, tid, 'turn', 't:1', {'started': 101.0, 'text': ''}, state='working')
    assert chatlog.put(s, tid, 'line', 'l-1', {'text': 'Send Erin the review', 'at': 100.0}) == a, 'the same key is the same row'
    r0 = chatlog.rev(s, tid)
    chatlog.said_rest(s, tid, t, 'Sent it to Erin.')                   # ...its words, by their one writer
    chatlog.update(s, tid, 't:1', state='done', text='Sent it to Erin.')
    assert chatlog.rev(s, tid) > r0
    got = chatlog.read(s, tid, 'everything')['items']
    assert [(x['id'], x['kind'], x.get('state')) for x in got] == [('l-1', 'line', None), ('t:1', 'turn', 'done')]
    assert words(got[1]) == 'Sent it to Erin.' and got[1]['started'] == 101.0
    assert s._rows('SELECT Id FROM chatlog WHERE Key=?', ('t:1',))[0]['Id'] == t, 'an update never moves it'


def test_what_he_saw_is_frozen_once_written():
    s, tid = world()
    chatlog.put(s, tid, 'line', 'l-1', {'text': 'Send Erin the review', 'at': 100.0})
    chatlog.put(s, tid, 'turn', 't:1', {'started': 101.0}, state='working')
    with pytest.raises(chatlog.Frozen): chatlog.update(s, tid, 'l-1', at=200.0)
    with pytest.raises(chatlog.Frozen): chatlog.update(s, tid, 't:1', started=150.0)
    chatlog.update(s, tid, 't:1', state='done', text='Done.')
    with pytest.raises(chatlog.Frozen): chatlog.update(s, tid, 't:1', text='Something else.')
    assert chatlog.get(s, tid, 't:1')['text'] == 'Done.'


def test_every_card_that_waits_stands_none_held_out_of_sight():
    "The owner, 2026-12-01: \"dont' hide things from the user\". The log keeps no one-card rule: two cards that wait are two rows, each drawn."
    s, tid = world()
    chatlog.put(s, tid, 'turn', 't:1', {'started': 1.0}, state='done')
    chatlog.put(s, tid, 'card', 'r:7', {'review': 7}, parent='t:1', state='pending')
    chatlog.put(s, tid, 'card', 'r:8', {'review': 8}, parent='t:1', state='pending')
    assert [(c['id'], c['state']) for c in chatlog.read(s, tid, 'everything')['items'][0]['cards']] == [('r:7', 'pending'), ('r:8', 'pending')]
    chatlog.update(s, tid, 'r:7', state='sent')
    assert [(c['id'], c['state']) for c in chatlog.read(s, tid, 'everything')['items'][0]['cards']] == [('r:7', 'sent'), ('r:8', 'pending')]


def test_a_card_stands_where_its_turn_raised_it_at_work_and_after_and_never_moves():
    """The owner, 2026-12-01: "card is not hard coded at bottom, it's where the agent needs you". The card stands after the step it came after -
    while its turn works, once it waits at the call, after his press as the agent writes on under it, and once the turn has ended."""
    s, tid = world()
    chatlog.put(s, tid, 'turn', 't:1', {'started': 1.0}, state='working')
    chatlog.step(s, tid, 'sid1', 'm-1', {'k': 'said', 'text': 'The reply to Erin is ready for your Send.'})
    chatlog.step(s, tid, 'sid1', 'call-1', {'k': 'tool', 'name': 'propose', 'what': 'Raise the reply'}, state='in_progress')
    chatlog.put(s, tid, 'card', 'r:7', {'review': 7}, parent='t:1', state='pending')
    def place():
        t = chatlog.read(s, tid, 'everything')['items'][0]
        return [s_['id'] for s_ in t['steps']], [(c['id'], c['after']) for c in t['cards']]
    assert place() == (['s:sid1:m-1', 's:sid1:call-1'], [('r:7', 's:sid1:call-1')]), 'at work: drawn at once, after the call that raised it'
    chatlog.step(s, tid, 'sid1', 'call-1', {'k': 'tool', 'name': 'propose', 'what': 'Raise the reply'}, state='completed')
    assert place()[1] == [('r:7', 's:sid1:call-1')], 'the call answered in place: the card where it stood'
    chatlog.update(s, tid, 'r:7', state='sent')
    chatlog.step(s, tid, 'sid1', 'm-2', {'k': 'said', 'text': 'Sent. Erin has it.'})
    assert place() == (['s:sid1:m-1', 's:sid1:call-1', 's:sid1:m-2'], [('r:7', 's:sid1:call-1')]), 'what it writes after his press goes under it'
    chatlog.update(s, tid, 't:1', state='done', text='Sent. Erin has it.')
    assert place()[1] == [('r:7', 's:sid1:call-1')], 'the turn ended: nothing moved'


CARD_KINDS = {
    'a gate-held shell line': {'Kind': 'action', 'DraftText': {'action': 'shell_act', 'sid': 'sid1', 'command': 'sqlcmd -Q "DELETE FROM t"', 'what': 'Run sqlcmd outside the sandbox'}},
    "Claude's own permission ask": {'Kind': 'action', 'DraftText': {'action': 'shell_act', 'sid': 'sid1', 'command': '', 'what': 'Write C:/work/plan.md', 'kind': 'cli_safety_ask'}},
    'a reply raised through propose': {'Kind': 'draft_reply', 'Channel': 'email', 'DraftText': 'Hi Erin - Thursday works. Alex'},
    'an email raised through propose': {'Kind': 'action', 'DraftText': {'action': 'send_email', 'to': 'erin@northwind.example', 'subject': 'Review', 'text': 'Attached.'}},
    'a post': {'Kind': 'action', 'DraftText': {'action': 'run_tool', 'type': 'linkedin_post', 'text': 'The portal is live.'}},
    'a questions card': {'Kind': 'action', 'DraftText': {'action': 'questions', 'questions': [{'question': 'Which band?', 'choices': ['90-110k']}]}},
    'a hand-over': {'Kind': 'action', 'DraftText': {'action': 'page_step', 'request': 'yourturn:pay', 'what': 'Pay the invoice'}},
    'the landing question': {},              # ...no review row: the landing record (landing.propose)
    'a failure': {},                         # ...a turn's `fail` row
}
@pytest.mark.parametrize('kind', list(CARD_KINDS))
def test_every_kind_of_card_stands_after_the_step_that_raised_it_never_at_the_top(kind):
    """The lead, 2026-12-01: the owner's live app drew EVERY card at the top of its turn. Through the real read (chatlog.advance puts the card,
    chatlog.read places it): each kind of card stands after the step it came after - a gate's held line, Claude's own ask, a reply, an email,
    a post, a question, a hand-over alike."""
    s, tid = world()
    chatlog.put(s, tid, 'turn', 't:1', {'started': 1.0}, state='working')
    chatlog.step(s, tid, 'sid1', 'm-1', {'k': 'said', 'text': 'Looking at the vendor sheet first.'})
    chatlog.step(s, tid, 'sid1', 'call-1', {'k': 'tool', 'name': 'propose', 'what': 'Raise it'}, state='in_progress')
    f = CARD_KINDS[kind]
    if kind == 'the landing question':
        from taskuary import landing
        landing._save(s, tid, {'start': 'abc', 'cwd': '.', 'base': 'master', 'proposal': {'how': 'pr', 'why': 'ship it', 'at': time.strftime('%Y-%m-%d %H:%M:%S'), 'raised': time.time()}})
        rid = 'land'
    elif kind == 'a failure':
        rid = None; chatlog.put(s, tid, 'fail', 'f:1', {'text': 'The push was refused.'}, parent='t:1')
    else: rid = s.add_review({'TaskId': tid, 'Status': 'pending', **f, 'DraftText': f['DraftText'] if isinstance(f['DraftText'], str) else json.dumps(f['DraftText'])})
    # the sleep is the point: the line after his press must carry a later stamp than the question it follows
    if rid == 'land': time.sleep(.05); chatlog.step(s, tid, 'sid1', 'm-2', {'k': 'said', 'text': 'It is set up for you.'})   # ...what it wrote after his press
    chatlog.advance(s, tid)
    [t] = [x for x in chatlog.read(s, tid, 'everything')['items'] if x['kind'] == 'turn']
    assert [(c.get('review'), c['after']) for c in t['cards']] == [(rid, 's:sid1:call-1')], (kind, t['cards'])


def test_a_card_of_a_turn_before_stays_after_its_step_and_one_taskuary_raised_stands_where_it_was_raised_in_time():
    "A card from an earlier turn keeps its place in that turn; a card raised by Taskuary, with no call of the agent's, stands in time order."
    import time
    s, tid = world()
    chatlog.put(s, tid, 'turn', 't:1', {'started': 1.0}, state='working')
    chatlog.step(s, tid, 'sid1', 'call-1', {'k': 'tool', 'name': 'propose', 'what': 'Raise the post'}, state='completed')
    rid = s.add_review({'TaskId': tid, 'Status': 'pending', 'Kind': 'action', 'DraftText': json.dumps({'action': 'run_tool', 'type': 'linkedin_post', 'text': 'Live.'})})
    chatlog.advance(s, tid)
    chatlog.update(s, tid, 't:1', state='done', text='It is set up.')
    s.decide_review(rid, 'rejected', None, 'owner'); chatlog.advance(s, tid)
    chatlog.put(s, tid, 'line', 'l-2', {'text': 'Now the reply to Erin', 'at': time.time()})
    chatlog.put(s, tid, 'turn', 't:2', {'started': time.time()}, state='working')
    chatlog.step(s, tid, 'sid1', 'call-2', {'k': 'tool', 'name': 'Read', 'what': 'Read her mail'}, state='completed')
    own = s.add_review({'TaskId': tid, 'Status': 'pending', 'Kind': 'draft_reply', 'Channel': 'email', 'Origin': 'triage', 'DraftText': 'Hi Erin - yes. Alex'})
    chatlog.advance(s, tid)
    turns = {x['id']: x for x in chatlog.read(s, tid, 'everything')['items'] if x['kind'] == 'turn'}
    assert [(c['review'], c['after']) for c in turns['t:1']['cards']] == [(rid, 's:sid1:call-1')], 'the earlier turn keeps its card where it stood'
    assert [(c['review'], c['after']) for c in turns['t:2']['cards']] == [(own, 's:sid1:call-2')], "Taskuary's own card, in time order - never the top"


def test_a_card_raised_before_any_step_stands_first_and_a_turn_at_work_keeps_its_work_shut():
    s, tid = world()
    chatlog.put(s, tid, 'turn', 't:1', {'started': 1.0}, state='working')
    chatlog.put(s, tid, 'card', 'r:7', {'review': 7}, parent='t:1', state='pending')
    chatlog.step(s, tid, 'sid1', 'call-1', {'k': 'tool', 'what': 'Read the vendor sheet'}, state='completed')
    t = chatlog.read(s, tid, 'everything')['items'][0]
    # ...and nothing is written while it waits (the owner, 2026-12-06: "NOTHING SHOULD BE WRITTEN ABOVE OR BELOW.. EVER EVER EVER.")
    assert t['steps'] == [] and t['level'] == 'live', 'at work: nothing written while the card waits'
    assert [(c['id'], c['after']) for c in t['cards']] == [('r:7', None)], 'it stays where it was raised'


def test_nothing_the_agent_does_while_a_card_waits_is_drawn_under_it_and_nothing_moves_at_his_press():
    """The visual check, 2026-12-01: on HIPAA AI Codex wrote a file in parallel with a held `python -m pytest`, and "wrote totals.py" stood
    under the card for its whole wait. The owner, 2026-12-06: "WHILE CARD AWAITS APPROVAL THE AGENT SHOULD WAIT AND NOTHING SHOULD HAPPEN.
    NOTHING SHOULD BE WRITTEN ABOVE OR BELOW.. EVER EVER EVER." - a step reported while it waits is kept and not drawn (dropped, the agent's
    words were cut mid-sentence on his screen); once he settles the card it stands under it, in its order, with what comes after his press."""
    s, tid = world()
    chatlog.put(s, tid, 'turn', 't:1', {'started': 1.0}, state='working')
    chatlog.step(s, tid, 'sid1', 'call-1', {'k': 'tool', 'name': 'shell', 'what': 'Run python -m pytest'}, state='in_progress')
    rid = s.add_review({'TaskId': tid, 'Status': 'pending', 'Kind': 'action', 'DraftText': json.dumps({'action': 'shell_act', 'sid': 'sid1', 'command': 'python -m pytest', 'what': 'Run the tests'})})
    chatlog.advance(s, tid)
    # the sleep is the point: stamps are whole seconds, and what comes next must be stamped after what stands
    time.sleep(1.1); chatlog.step(s, tid, 'sid1', 'call-2', {'k': 'tool', 'name': 'edit', 'what': 'Wrote totals.py'}, state='completed')
    turn = lambda: next(x for x in chatlog.read(s, tid, 'everything')['items'] if x['kind'] == 'turn')
    place, steps = lambda: [(c['review'], c['after']) for c in turn()['cards']], lambda: [x['id'] for x in turn()['steps']]
    assert place() == [(rid, 's:sid1:call-1')] and steps() == ['s:sid1:call-1'], 'nothing drawn above or below the card that waits'
    assert chatlog.get(s, tid, 's:sid1:call-2'), 'and what its road reported meanwhile is kept, never lost'
    # the sleep is the point: stamps are whole seconds, and what comes next must be stamped after what stands
    time.sleep(1.1); s.decide_review(rid, 'approved', None, 'owner'); chatlog.advance(s, tid)
    # the sleep is the point: stamps are whole seconds, and what comes next must be stamped after what stands
    time.sleep(1.1); chatlog.step(s, tid, 'sid1', 'm-1', {'k': 'said', 'text': 'The tests pass.'})
    assert place() == [(rid, 's:sid1:call-1')], 'his press moved nothing, and what came after it is under the card'
    assert steps() == ['s:sid1:call-1', 's:sid1:call-2', 's:sid1:m-1'], 'what was kept and what came after his press, under the card in their order'


def test_a_call_reported_in_the_beat_before_the_card_is_not_drawn_under_it_either():
    """The owner's live app, 2026-12-25 ("we had rule never ever put text under a waiting card???"): an agent made two calls at once; the second was
    in the log 0.05 s before the first one's card, so it read as work done before it - and was drawn under it, "Awaiting approval"."""
    s, tid = world()
    chatlog.put(s, tid, 'turn', 't:1', {'started': 1.0}, state='working')
    for c in ('call-1', 'call-2'): chatlog.step(s, tid, 'sid1', c, {'k': 'tool', 'name': 'shell', 'what': f'Run {c}'}, state='in_progress')
    rid = s.add_review({'TaskId': tid, 'Status': 'pending', 'Kind': 'action', 'DraftText': json.dumps({'action': 'shell_act', 'sid': 'sid1', 'command': 'python -m pytest', 'what': 'Run the tests'})})
    chatlog.advance(s, tid); chatlog.update(s, tid, f'r:{rid}', call='s:sid1:call-1', after='s:sid1:call-1')
    steps = lambda: [x['id'] for i in chatlog.read(s, tid, 'everything')['items'] if i['kind'] == 'turn' for x in i['steps']]
    assert steps() == ['s:sid1:call-1'], 'nothing of the agent stands under the card that waits'
    n = lambda c: s._one('SELECT Id FROM chatlog WHERE TaskId=? AND Key=?', (tid, f's:sid1:{c}'))['Id']
    assert chatlog.pushed(s, tid, n('call-2')) == {} and chatlog.pushed(s, tid, n('call-1')), 'nor is it pushed to the open chat'
    s.decide_review(rid, 'approved', None, 'owner'); chatlog.advance(s, tid)
    assert steps() == ['s:sid1:call-1', 's:sid1:call-2'], 'it stands under the card once he settled it'


def _screen(s, tid) -> list:
    """The chat top to bottom as the page draws it (chatStream.runsOf): every top row; in a turn each word, view and card its own thing, each
    run of work one fold named by its first step - and what was said under a card that waits, from the step it was raised after, in that fold."""
    chatlog.advance(s, tid); out = []
    for x in chatlog.read(s, tid, 'everything')['items']:
        if x['kind'] != 'turn': out.append(x['id']); continue
        cs, under = x.get('cards') or [], set()
        for c in cs:
            ids = [st['id'] for st in x['steps']]
            if c.get('raised') != c['after'] and c['after'] in ids: under |= set(ids[ids.index(c['raised']) + 1 if c.get('raised') in ids else 0:ids.index(c['after']) + 1])
        things = [c['id'] for c in cs if c['after'] is None]
        for st in x['steps']:
            k = 'show' if st.get('name') == 'show' and st.get('status') != 'failed' else 'said' if st.get('k') == 'said' and st['id'] not in under else 'work'
            if k != 'work' or not str(things[-1:] and things[-1]).startswith('fold:'): things.append(f'{k}:{st["id"]}' if k != 'work' else f'fold:{st["id"]}')
            things += [c['id'] for c in cs if c['after'] == st['id']]
        out += things
    return out


@pytest.mark.timeout(60)
def test_while_a_codex_question_waits_what_it_shows_is_not_done_and_nothing_is_drawn_under_it():
    """The owner's live app, 2026-12-02 (Codex CLI): a page shown; a question card; then the model, its ask_owner answered at once, went on -
    commands, words, a table shown - with no press. Read after each beat, the chat only grows at its foot: the page stands where it was shown,
    its show while the question waits is not done (the question is in front of him, and the agent is told so), and the question is a card
    like every other (locked rule 4; the owner, 2026-12-18: questions hold like a card): nothing of the agent's is drawn under it while it waits."""
    from taskuary import agenttools
    from taskuary.agenttools import FILES_MARK
    s, tid = world()
    chatlog.put(s, tid, 'turn', 't:1', {'started': time.time()}, state='working')
    seen = []
    def grows():
        now = _drawn_order(s, tid)
        assert now[:len(seen)] == seen, f'reordered what was on screen: was {seen}, now {now}'
        seen[:] = now
    assert chatlog.shown(s, tid, f"Shown in the owner's chat at this step: vendor-review.html. {FILES_MARK}" + json.dumps(
        [{'id': 1, 'name': 'vendor-review.html', 'path': 'shown:1', 'kind': 'shown', 'content_type': 'text/html', 'size': 9, 'url': '/api/task-artifacts/1'}]))
    grows()
    chatlog.step(s, tid, 'codex1', 'c-read', {'k': 'tool', 'name': 'Read', 'file': 'notes.md'}, state='completed')
    chatlog.step(s, tid, 'codex1', 'c-ask', {'k': 'tool', 'name': 'mcp__taskuary__ask_owner'}, state='in_progress')
    rid = s.add_review({'TaskId': tid, 'Status': 'pending', 'Kind': 'action', 'DraftText': json.dumps({'action': 'questions', 'questions': [{'question': 'Send it to Erin?'}]})})
    chatlog.step(s, tid, 'codex1', 'c-ask', {'k': 'tool', 'name': 'mcp__taskuary__ask_owner'}, state='completed')
    grows()
    time.sleep(1.1)            # the sleep is the point: stamps are whole seconds, and what comes next must be stamped after what stands
    for ref, st in (('c-sh1', {'k': 'tool', 'name': 'Bash', 'detail': 'ls'}), ('c-m1', {'k': 'said', 'text': 'Checking the clip while you look.'})):
        chatlog.step(s, tid, 'codex1', ref, st, state='completed'); grows()
    table = {'type': 'table', 'title': 'Clip', 'columns': ['Frame', 'Seconds'], 'rows': [{'Frame': 'intro', 'Seconds': 4}]}
    said = agenttools.call(s, tid, 'show', table, {}); grows()
    assert said.startswith(agenttools.NOT_DONE) and 'waits for his press' in said, said
    assert seen[-1] == f'r:{rid}' and 's:codex1:c-m1' not in seen, f'drawn under the question that waits: {seen}'
    chatlog.update(s, tid, 't:1', state='done'); grows()

def _in_turn(s, tid) -> list:
    "The newest turn's steps and cards in the order the page draws them (chatStream.withCards: each card right after the step its row names)."
    t = [x for x in chatlog.read(s, tid, 'everything')['items'] if x['kind'] == 'turn'][-1]
    cs = t.get('cards') or []
    return [c['id'] for c in cs if c['after'] is None] + [i for st in t['steps'] for i in [st['id'], *(c['id'] for c in cs if c['after'] == st['id'])]]


@pytest.mark.timeout(60)
@pytest.mark.parametrize('late', ['after its row', 'after its stamp'])
def test_the_call_that_raised_a_card_reads_above_it_however_late_its_road_tells_of_it(late):
    """The owner's live app, 2026-12-07 (Codex over ACP): its email tool ran and raised a Reply card before the adapter reported the call, and
    "1 step - asked for your yes" stood UNDER the card - "shouldn't this be on top of card??". The call came before the card: logged after the
    card's row was put, or after its stamp and before the row, it stands right above it - while it waits and after his press alike - and
    nothing else the agent does while it waits is drawn until he settles it: kept, it then stands under the card."""
    s, tid = world()
    chatlog.put(s, tid, 'turn', 't:1', {'started': time.time()}, state='working')
    chatlog.step(s, tid, 'codex1', 'c-read', {'k': 'tool', 'name': 'Read', 'file': 'thread.md'}, state='completed')
    with mock.patch.object(chatlog, 'advance_soon'):
        rid = s.add_review({'TaskId': tid, 'Status': 'pending', 'Kind': 'action', 'DraftText': json.dumps(
            {'action': 'send_email', 'to': 'erin@northwind.example', 'subject': 'Re: vendor review', 'text': 'Thanks Erin - attached.'})})
        if late == 'after its row': chatlog.advance(s, tid)
        time.sleep(1.1)            # the sleep is the point: stamps are whole seconds, and the late report must be stamped after the card's
        call = {'k': 'tool', 'name': 'mcp__taskuary__propose_reply', 'text': 'Reply to Erin'}
        chatlog.step(s, tid, 'codex1', 'c-mail', call, state='in_progress')
        chatlog.advance(s, tid)
    assert _in_turn(s, tid) == ['s:codex1:c-read', 's:codex1:c-mail', f'r:{rid}'], _in_turn(s, tid)
    chatlog.step(s, tid, 'codex1', 'c-sh', {'k': 'tool', 'name': 'Bash', 'detail': 'ls'}, state='completed')
    assert _in_turn(s, tid)[-1] == f'r:{rid}', 'nothing else is drawn under the card that waits'
    s.decide_review(rid, 'approved', None, 'owner'); chatlog.advance(s, tid)
    chatlog.step(s, tid, 'codex1', 'c-mail', {**call, 'output': 'asked for your yes - sent'}, state='completed')
    assert _in_turn(s, tid) == ['s:codex1:c-read', 's:codex1:c-mail', f'r:{rid}', 's:codex1:c-sh'], 'its answer after his press stays above the card, what was kept under it'


def test_while_a_card_waits_its_agent_waits_and_nothing_it_starts_is_written_or_done():
    """The owner, 2026-12-06: "WHILE CARD AWAITS APPROVAL THE AGENT SHOULD WAIT AND NOTHING SHOULD HAPPEN. NOTHING SHOULD BE WRITTEN ABOVE OR
    BELOW.. EVER EVER EVER." Claude's main call is held at its card; what its subagent reports meanwhile is kept and not drawn, and every call of
    its turn but a card or its end is answered that the card waits."""
    from taskuary import agenttools
    s, tid = world()
    chatlog.put(s, tid, 'turn', 't:1', {'started': time.time()}, state='working')
    chatlog.step(s, tid, 'cl1', 'task-1', {'k': 'tool', 'name': 'Task', 'text': 'read the vendor sheets'}, state='in_progress')
    chatlog.step(s, tid, 'cl1', 'propose-1', {'k': 'tool', 'name': 'mcp__taskuary__propose'}, state='in_progress')
    rid = s.add_review({'TaskId': tid, 'Status': 'pending', 'Kind': 'action', 'DraftText': json.dumps({'action': 'send_email', 'to': 'erin@northwind.example', 'subject': 'Review', 'text': 'Attached.'})})
    was = _screen(s, tid)
    for i in range(3): chatlog.step(s, tid, 'cl1', f'sub-{i}', {'k': 'tool', 'name': 'Read', 'file': f'vendor-{i}.csv', 'parent': 'task-1'}, state='completed')
    assert _screen(s, tid) == was == ['fold:s:cl1:task-1', f'r:{rid}'] and chatlog.get(s, tid, 's:cl1:sub-0'), (was, _screen(s, tid))
    # ...a read waits; a show waits (agenttools.in_line): with no turn at work here to wait in, each is answered that the card waits
    assert agenttools.front(s, tid)['rids'] == [rid]
    for name in ('my_task', 'show'): assert f'rv{rid}' in (said := agenttools.call(s, tid, name, {}, {})) and 'waits for his press' in said, said


def test_a_turns_run_is_to_the_last_thing_it_did_never_only_to_its_answer():
    """The owner, 2026-11-23: a head read "ran 1m 15s" while its steps went on for five minutes. The answer filed at 1m 15s ended the turn, and
    its session went on writing steps under it; a wake after it was a turn of its own, drawn under the same head. Each turn says how long it
    ran, to its last step (chatlog.run_of) - the page adds up the turns under one head (chatStream.ranUnder)."""
    s, tid = world()
    chatlog.put(s, tid, 'turn', 't:1', {'started': 100.0, 'ended': 175.0, 'text': 'Posted it; checking it went up.'}, state='done')
    for i, at in enumerate((150.0, 260.0, 400.0)): chatlog.put(s, tid, 'step', f's:1:{i}', {'k': 'tool', 'name': 'Bash', 'text': 'look'}, parent='t:1', at=at)
    chatlog.said_rest(s, tid, chatlog.put(s, tid, 'turn', 't:2', {'started': 400.0, 'ended': 430.0, 'text': 'It is up.'}, state='done'), 'It is up.', 430.0)
    chatlog.put(s, tid, 'turn', 't:3', {'started': 500.0}, state='working')
    got = {x['id']: x for x in chatlog.read(s, tid, 'everything')['items']}
    assert (got['t:1']['ran'], got['t:2']['ran']) == (300.0, 30.0), 'to its last step, never to the answer alone'
    assert 'ran' not in got['t:3'], 'one at work has its running clock'


def test_a_turn_heard_twice_keeps_the_start_it_was_first_heard_at():
    """CI, 2026-11-22: a press and his line taken in the same beat heard one turn twice, and the second hearing rewrote its start - the
    record of what he saw (chatlog.Frozen). Hearing a turn is append-once."""
    s, tid = world()
    chatlog.heard(s, tid, [('turn', '42')], 100.0)
    chatlog.heard(s, tid, [('turn', '42')], 105.0)
    rows = s.cx.execute("SELECT Body FROM chatlog WHERE TaskId=? AND Key='t:42'", (tid,)).fetchall()
    assert len(rows) == 1 and json.loads(rows[0][0])['started'] == 100.0


def test_a_step_after_his_line_goes_on_in_a_new_turn_under_it_with_its_files():
    """A MID-TURN LINE (the spec's stage 2 shape): Paula's line heard by a running turn - the rest of the turn is a new turn row under her
    line, and the file the step after it made is kept on that step."""
    s, tid = world()
    chatlog.put(s, tid, 'turn', 't:1', {'started': 1.0}, state='working')
    chatlog.step(s, tid, 'sid1', 'call-1', {'k': 'tool', 'what': 'Read the vendor sheet'})
    chatlog.put(s, tid, 'line', 'l-2', {'text': 'Paula says use the March export', 'by': 'Paula Vance', 'at': 5.0})
    chatlog.step(s, tid, 'sid1', 'call-2', {'k': 'tool', 'what': 'Wrote march-totals.csv', 'files': ['march-totals.csv']})
    chatlog.step(s, tid, 'sid1', 'call-1', {'k': 'tool', 'what': 'Read the vendor sheet', 'status': 'completed'})    # ...an update of the first
    items = chatlog.read(s, tid, 'everything')['items']
    assert [(x['kind'], x['id']) for x in items][:2] == [('turn', 't:1'), ('line', 'l-2')]
    assert items[2]['kind'] == 'turn' and items[2]['cont'] == 't:1' and items[2]['started'] > 1.0      # ...from its own time (decided 2026-11-20: never "working 18m" from the turn before)
    assert [x['what'] for x in items[0]['steps']] == ['Read the vendor sheet'] and items[0]['steps'][0]['status'] == 'completed'
    assert items[2]['folded'] == 1 and items[2]['steps'][0]['files'] == ['march-totals.csv'], 'still at work: its work under the count'


def test_the_roads_write_the_log_as_they_hand_over_a_mid_turn_line_and_its_answer():
    """DUAL-WRITE (stage 2): the hand-over (conversation.hear) appends what it took and the turn it began; a step the turn takes after his
    line is heard goes on in a new turn under that line; the answer filed ends that turn in place. Paula's line, invented."""
    from taskuary import conversation, general
    s, tid = world()
    conversation.hear(s, tid, turn=True)
    chatlog.step(s, tid, 'sid1', 'call-1', {'k': 'tool', 'what': 'Read the vendor sheet'})
    general.wait_line(s, tid, 'Paula says use the March export', line_id='l-paula')
    conversation.hear(s, tid, ['l-paula'])
    chatlog.step(s, tid, 'sid1', 'call-2', {'k': 'tool', 'what': 'Wrote march-totals.csv', 'files': ['march-totals.csv']})
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Totals from the March export are in march-totals.csv.')
    items = chatlog.read(s, tid, 'everything')['items']
    assert [(x['kind'], x.get('state')) for x in items] == [('turn', 'done'), ('line', None), ('turn', 'done')]
    assert items[1]['id'] == 'l-paula' and items[1]['text'] == 'Paula says use the March export'
    assert words(items[2]).startswith('Totals from the March export') and items[2]['steps'][0]['files'] == ['march-totals.csv']
    assert conversation.hear(s, tid, ['l-paula']) == 0 and len(chatlog.read(s, tid, 'everything')['items']) == 3, 'told once, written once'


def test_his_press_stands_where_he_made_it_and_his_stop_ends_the_turn_at_work_in_place():
    """A PRESS (the one hook in store.audit): a line of the chat at once, at rest or under a turn at work - his stop ends that turn where it
    stands. A note Taskuary files while a turn works stands above the rest of it."""
    from taskuary import conversation, general
    s, tid = world()
    s.audit('task', tid, 'remind', 'owner', detail={'to': '2026-11-20 09:00:00'})
    conversation.hear(s, tid, turn=True)
    s.audit('task', tid, 'remind', 'owner', detail={})                 # ...pressed while it works: in the chat at once
    s.audit('task', tid, 'stopped_turn', 'owner')
    items = chatlog.read(s, tid, 'everything')['items']
    assert [x['kind'] for x in items] == ['press', 'press', 'press'] and items[2]['stop'], items
    assert chatlog.get(s, tid, items[0]['id'])['text'].startswith('You set a reminder')
    assert [r['State'] for r in s._rows("SELECT State FROM chatlog WHERE TaskId=? AND Kind='turn' ORDER BY Id", (tid,))][-1] == 'stopped', 'the turn at work, stopped in place'


def test_his_trust_on_a_task_reopened_by_mail_draws_his_trust_and_never_an_old_close_at_the_foot():
    """The owner, 2026-12-03: a task he closed two weeks before, reopened by a mail from a sender he had not trusted. He pressed Trust and the chat
    drew "You trusted the sender", then "You marked it done" from two weeks before at the foot, under that mail. His close predates the log
    filing presses as he makes them (pressed), so it was first heard by the turn his Trust began, and appended as news."""
    from taskuary import conversation
    s, tid = world()
    s._exec("INSERT INTO audit (EntityType, EntityId, Action, Actor, Detail, CreatedAt) VALUES ('task', ?, 'close_from_assistant', 'owner', '{}', "
            "'2026-11-17 15:26:00')", (tid,))
    s.audit('task', tid, 'origin_raised', 'owner')
    conversation.hear(s, tid, turn=True)
    items = chatlog.read(s, tid, 'everything')['items']
    said = [chatlog.get(s, tid, x['id'])['text'] for x in items if x['kind'] == 'press']
    assert said == ['You trusted the sender.'], said
    assert items[-1]['kind'] == 'turn', 'the turn his Trust began is the foot'


def test_a_start_his_press_queued_stands_starting_from_the_press_and_is_the_turn_that_begins():
    """The owner, 2026-12-03: he pressed Trust and nothing said the agent was starting for about five seconds - the start ran behind the answer
    and its turn was filed only once it had begun. The turn stands starting from the press, and the start's own hand-over takes it over."""
    from taskuary import conversation
    s, tid = world()
    s.audit('task', tid, 'origin_raised', 'owner')
    turnend.start(s, tid)
    turns = lambda: s._rows("SELECT State FROM chatlog WHERE TaskId=? AND Kind='turn'", (tid,))
    assert [r['State'] for r in turns()] == ['starting'], 'at work under his press from the press'
    conversation.hear(s, tid, turn=True)
    assert [r['State'] for r in turns()] == ['starting'], 'the turn that began is the one his press put up, never a second'
    turnend.start(s, tid)
    assert len(turns()) == 1, 'a second press while it starts puts up nothing more'


def test_a_turns_clock_is_its_rows_from_his_press_through_every_part_and_never_a_turn_before_it():
    """ONE CLOCK, ON THE TURN'S ROW (the owner, 2026-12-08: "no more things stored in different places"): his press's time stood in a dict of
    the process (general.PRESSED) beside the row the same start wrote, and a coding session kept a third copy. The clock is the row's: from
    his press, kept as the turn goes on under a message that came in, and a turn a mail began later runs from its own start, never his old press."""
    from taskuary import conversation, general
    s, tid = world()
    assert not hasattr(general, 'PRESSED'), 'no second copy of the clock in the process'
    pressed = time.time() - 30
    turnend.start(s, tid, at=pressed)
    conversation.hear(s, tid, turn=True)
    assert general.turn_started(s, tid) == pressed, 'from his press'
    chatlog.step(s, tid, 'sid1', 'c1', {'k': 'tool', 'what': 'Read the vendor list'})
    chatlog.put(s, tid, 'arrival', 'm:9', {'at': '2026-12-09 09:00:00', 'text': 'One more vendor'}, src='message:9')
    assert len(s._rows("SELECT 1 FROM chatlog WHERE TaskId=? AND Kind='turn'", (tid,))) == 2 and general.turn_started(s, tid) == pressed, \
        'the turn went on under the arrival, its clock the same'
    turnend.unstart(s, tid); turnend.close_row(s, tid, chatlog.open_turn(s, tid)['Key'], 'done')
    assert general.turn_started(s, tid) is None, 'over: no clock'
    conversation.hear(s, tid, turn=True)
    assert general.turn_started(s, tid) > pressed + 20, "a turn nothing pressed runs from its own start"


def test_his_line_under_a_held_turn_keeps_the_turn_drawn_under_it_when_the_next_turn_begins():
    """The evals' frames, 2026-12-04: a draft to Gail waited, holding its turn at that call; his line "why did you say Friday?" was heard
    while the turn was still at work, so the rest of it went on under his line (a part of its own, at work). That turn then ended with
    nothing more, and the next turn began: the part under his line closed empty - no item - and the new turn stood in its place under
    another key. On his screen the working turn under his line went and another came. The turn that begins takes that part over."""
    from taskuary import conversation, general
    s, tid = world()
    conversation.hear(s, tid, turn=True)
    chatlog.step(s, tid, 'sid1', 'call-1', {'k': 'tool', 'what': 'Drafted the reply to Gail'})
    general.wait_line(s, tid, 'why did you say Friday?', line_id='l-why')
    conversation.hear(s, tid, ['l-why'])
    under = chatlog.read(s, tid, 'everything')['items'][-1]
    assert under['kind'] == 'turn' and under['state'] in chatlog.LIVE, 'at work under his line from his line'
    conversation.hear(s, tid, turn=True)                    # ...the turn his line began
    after = chatlog.read(s, tid, 'everything')['items']
    assert [x['kind'] for x in after] == ['turn', 'line', 'turn'] and after[-1]['id'] == under['id'] and after[-1]['state'] in chatlog.LIVE, \
        'the turn under his line is the one item, from his line to the turn that answers it'
    chatlog.step(s, tid, 'sid2', 'call-1', {'k': 'tool', 'what': 'Drafted the reply to Gail again'})
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Friday is the day Gail asked for.')
    end = chatlog.read(s, tid, 'everything')['items']
    assert [x['kind'] for x in end] == ['turn', 'line', 'turn'] and end[-1]['id'] == under['id'] and words(end[-1]).startswith('Friday is')


def test_a_coding_agents_hand_over_is_at_work_from_the_hand_over_until_its_pass_is_through():
    """The same press on a coding task: its mail went to the agent by the waiting room, and only a general agent's hand-over read as at work -
    the chat hid the turn starting under his Trust until the CLI heard it."""
    import threading
    from taskuary import general, waitroom
    s, tid = world('coding'); s.add_transcript(tid, 'run0', 'it worked the ledger here before')
    go, at, done = threading.Event(), threading.Event(), threading.Event()
    def slow(*a, **k): at.set(); go.wait(10); done.set()
    with mock.patch.object(waitroom, 'add', side_effect=slow):               # ...by the one road (general.to_agent), the waiting room's hand-over slow
        threading.Thread(target=general.to_agent, args=(s, tid, 'Ray Colton wrote again about the ledger', 'router'), kwargs={'event': True}, daemon=True).start()
        assert at.wait(10) and general.starting(s, tid), 'at work from the hand-over'
        go.set(); assert done.wait(10)
        until(lambda: not general.starting(s, tid), 5)
    assert not general.starting(s, tid), 'and no longer once its pass is through'


def test_a_note_of_what_he_did_stands_in_the_chat_at_its_moment_never_by_the_box():
    """The owner, 2026-12-01: "You signed in to <site> - saved for next time" stood on the right by the box like a line he typed, under the
    turn at work - "this card is notification to user which should be on left side card". Taskuary's note of his act is in the chat, in order,
    from the moment he made it; only his typed words wait by the box."""
    from taskuary import conversation, general
    s, tid = world()
    conversation.hear(s, tid, turn=True)
    chatlog.step(s, tid, 'sid1', 'm-1', {'k': 'said', 'text': 'Opening the registrar to check the domain.'})
    s.audit('task', tid, 'offer', 'owner', detail={'offer': 'Renew registrar.example for a year'})       # ...his sign-in is its card's (pagestep.fact)
    with mock.patch.object(general, 'working', return_value=True):
        got = chatlog.serve(s, tid, 'everything')
    note = next(x for x in got['items'] if x['kind'] == 'press')
    assert note['text'].startswith('You accepted the offer: Renew registrar.example'), note
    assert [x['kind'] for x in got['items']].index('press') > [x['kind'] for x in got['items']].index('turn'), 'under the turn it came during'
    assert not [p for p in got['pending'] if p['kind'] == 'press'], got['pending']


# A CLI LOG CUT MID-WAY AND READ AGAIN IS THE UNBROKEN READ (design-gaps 8): its rows were keyed by their place in the list and noted as written
# in the process's memory BEFORE the write - a write that failed was never tried again, and a call had no name of its own.
def test_a_card_raised_after_his_newest_line_stands_under_that_line_never_as_a_tab_of_the_card_above_it():
    """Walk 24 (2026-11-25, all three roads): a post waited; he wrote on (his line greys it - 2026-11-30); the turn his
    line began raised a second card - told "it stands as its card under your answer" - and it became tab 2 of the card that stood ABOVE his
    answer, with nothing to press under his newest line; when the first was pressed the one card came down the chat. A run never crosses his
    line: the second is its own card in the turn that raised it, both wait for his press, and a press moves nothing. Invented posts."""
    import time
    from unittest import mock
    from taskuary import cardqueue, general, proposals
    s, tid = world()
    raised = {}
    def turn(said, raise_, answer):
        "His line and the turn it starts, on the chat's own road: mid-turn the agent's card is raised, then it answers."
        def brain(system, user, **kw):
            time.sleep(1.1)                       # ...a model's answer takes longer than a stamp's one second: the card is raised after his line
            raised[said] = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Origin': 'agent', 'Reason': 'the post you asked for',
                                         'DraftText': json.dumps({'action': 'run_tool', 'type': raise_, 'text': 'Our AP team closed October in four days.'})})
            return answer
        with mock.patch.object(general, '_selected', return_value=('api:test', 'Test', 'm')): sess = general.GeneralSession(s, tid)
        with mock.patch.object(general.llm_mod, 'build_llm', return_value=brain): sess.send_prompt(said)
    turn('Post on LinkedIn that we closed October in four days.', 'linkedin_post', 'The post is set up.')
    post = raised['Post on LinkedIn that we closed October in four days.']
    assert s.get_review(post)['Status'] == 'pending'
    time.sleep(1.1)            # the sleep is the point: stamps are whole seconds, and what comes next must be stamped after what stands
    turn('Yes', 'bluesky_post', 'The Bluesky post is set up.')
    mail = raised['Yes']
    # ...HIS ANSWER MOVES THE CHAT ON (the owner, 2026-11-30: "never have action card open after we moved on.."): the post above it is over
    assert proposals.passed(s.get_review(post)), 'his answer greys the card that waited above it'
    assert [u['rids'] for u in cardqueue.state(s, tid)['units']] == [[mail]] and cardqueue.sets(s, tid) == {}, 'the later card alone - no tabs with the one above'
    items = chatlog.read(s, tid, 'everything')['items']
    order = [(x['kind'], [c['review'] for c in x.get('cards') or []] if x['kind'] == 'turn' else x.get('text')) for x in items if x['kind'] in ('line', 'turn')]
    assert order[-3:] == [('turn', [post]), ('line', 'Yes'), ('turn', [mail])], order
    assert [c['status'] for x in items if x['kind'] == 'turn' for c in x.get('cards') or []] == ['passed', 'pending'], 'the old one greyed, the new one waits'
    told = '\n'.join(map(str, cardqueue.cards(s, tid)))
    assert told.count("'state': 'pending'") == 1 and 'tab of the same card' not in told, told
    # ...AND WHAT IT WAS TOLD IS ON HIS SCREEN (walk 33, 2026-11-30: the page, with no review to draw it by, drew one card of the two)
    from fastapi.testclient import TestClient
    from taskuary import server
    with mock.patch.object(server, 'store', s): d = TestClient(server.app).get(f'/api/tasks/{tid}').json()
    assert mail in {r['ReviewId'] for r in d['reviews']}


def test_a_turn_whose_end_is_recorded_before_its_words_keeps_its_card_and_its_words_in_one_turn():
    """macOS CI, 2026-12-07: a turn raised its card, and its end was recorded (workerstate turn_end) a beat before its answer was filed. The
    chat log's worker wrote the chat at rest in that beat - nothing read at work - and closed the turn with the card in it; the answer then
    stood as a turn of its own under the card. Here the worker gets that beat every time: the answer is filed only once it has run. Invented post."""
    from taskuary import general
    s, tid = world()
    real = general.file_answer
    def late(*a, **k): assert chatlog.settled(10); return real(*a, **k)      # ...the beat a slow runner gave the worker, given here always
    def brain(system, user, **kw):
        s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Origin': 'agent', 'Reason': 'the post you asked for',
                      'DraftText': json.dumps({'action': 'run_tool', 'type': 'linkedin_post', 'text': 'Our AP team closed October in four days.'})})
        assert chatlog.settled(10)                                             # ...its card stands in the turn at work
        return 'The post is set up.'
    with mock.patch.object(general, '_selected', return_value=('api:test', 'Test', 'm')): sess = general.GeneralSession(s, tid)
    with mock.patch.object(general.llm_mod, 'build_llm', return_value=brain), mock.patch.object(general, 'file_answer', late):
        sess.send_prompt('Post on LinkedIn that we closed October in four days.')
    assert chatlog.settled(10)
    items = chatlog.read(s, tid, 'everything')['items']
    turns = [x for x in items if x['kind'] == 'turn']
    assert len(turns) == 1, [(x['id'], [c['review'] for c in x.get('cards') or []]) for x in turns]
    # ...its words are that turn's answer, kept under the card while it waits (waits_from)
    assert len(turns[0].get('cards') or []) == 1 and str(turns[0].get('answer') or '').startswith('comment-'), turns[0]


def _log_rows(s, tid): return [(r['Key'], r['Body'], r['State']) for r in s._rows("SELECT Key, Body, State FROM chatlog WHERE TaskId=? AND Kind='step' ORDER BY Id", (tid,))]
def _log_steps():
    from taskuary import sessionrecord
    st = {'out': []}
    for e in ROADS['claude-log']: sessionrecord._claude_line(st, e)
    return st['out']
def test_a_cli_log_killed_mid_way_and_replayed_is_the_unbroken_run_and_a_call_is_keyed_by_its_own_id():
    from taskuary import conversation
    steps = _log_steps()
    def run(kill, fail=False):
        s = MemoryStore(); tid = s.create_task({'Title': 'Vendor totals', 'Kind': 'coding', 'Status': 'in_progress'}, 'owner')
        conversation.hear(s, tid, turn=True)
        chatlog.steps_of(s, tid, 'sid1', steps[:2])
        if kill: chatlog._feeds(s).clear()                       # ...the process went: what it had noted went with it
        if fail:
            real, n = chatlog.step, [0]
            def once(*a, **k):
                n[0] += 1
                if n[0] == 1: raise RuntimeError('the database is locked')
                return real(*a, **k)
            with mock.patch.object(chatlog, 'step', once), pytest.raises(RuntimeError): chatlog.steps_of(s, tid, 'sid1', steps)
        chatlog.steps_of(s, tid, 'sid1', steps)
        return _log_rows(s, tid)
    whole = run(False)
    assert run(True) == whole, 'a log read again from its start wrote other rows'
    assert run(False, fail=True) == whole, 'a step whose write failed was noted as written and never tried again'
    assert [k for k, _b, _s in whole if k.startswith('s:sid1:call:')] == ['s:sid1:call:c1', 's:sid1:call:c2'], whole


# THE SAME TURN, EVERY ROAD (the owner's addition to the redesign, 2026-11-19): the API agent once showed no steps and Codex "Ran a command".
# One turn - a described command, a file written, an answer - fed as each road records it, reads the same at every level, general and coding.
CMD, DESC, FILE = 'ls vendors', 'List the vendor files', 'totals.csv'
ROADS = {
    'trace': [{'type': 'tool_call', 'name': 'Bash', 'detail': {'tool_call_id': 'c1', 'args': {'command': CMD, 'description': DESC}}},
              {'type': 'tool_result', 'name': 'Bash', 'detail': {'tool_call_id': 'c1', 'result': 'payworth.csv trainly.csv'}},
              {'type': 'tool_call', 'name': 'Write', 'detail': {'tool_call_id': 'c2', 'args': {'file_path': FILE, 'content': 'vendor,total'}}},
              {'type': 'tool_result', 'name': 'Write', 'detail': {'tool_call_id': 'c2', 'result': 'ok'}},
              {'type': 'progress', 'name': 'text', 'detail': 'Two vendor files; the totals are in totals.csv.'}],
    'acp': [{'sessionUpdate': 'tool_call', 'toolCallId': 'c1', 'kind': 'execute', 'title': CMD, 'rawInput': {'command': CMD, 'description': DESC},
             '_meta': {'claudeCode': {'toolName': 'Bash'}}},
            {'sessionUpdate': 'tool_call_update', 'toolCallId': 'c1', 'status': 'completed'},
            {'sessionUpdate': 'tool_call', 'toolCallId': 'c2', 'kind': 'edit', 'title': f'Write {FILE}', 'rawInput': {'file_path': FILE, 'content': 'vendor,total'},
             '_meta': {'claudeCode': {'toolName': 'Write'}}, 'content': [{'type': 'diff', 'path': FILE, 'oldText': '', 'newText': 'vendor,total'}]},
            {'sessionUpdate': 'tool_call_update', 'toolCallId': 'c2', 'status': 'completed'},
            {'sessionUpdate': 'agent_message_chunk', 'messageId': 'm1', 'content': {'type': 'text', 'text': 'Two vendor files; the totals are in totals.csv.'}}],
    'claude-log': [{'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': 'c1', 'name': 'Bash', 'input': {'command': CMD, 'description': DESC}}]}},
                   {'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': 'c1', 'content': 'payworth.csv trainly.csv'}]}},
                   {'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': 'c2', 'name': 'Write', 'input': {'file_path': FILE, 'content': 'vendor,total'}}]}},
                   {'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': 'Two vendor files; the totals are in totals.csv.'}]}}],
}


@pytest.mark.parametrize('kind', ['general', 'coding'])
@pytest.mark.parametrize('level', ['summary', 'steps', 'everything'])
def test_the_same_turn_reads_the_same_on_every_road_at_every_level(kind, level):
    from taskuary import conversation, general
    seen = {}
    for road, events in ROADS.items():
        s = MemoryStore(); tid = s.create_task({'Title': 'Vendor totals', 'Kind': kind, 'Status': 'in_progress'}, 'owner')
        conversation.hear(s, tid, turn=True)
        if road == 'claude-log':                         # ...a CLI's own log, by its parser, as codingchat reads it (chatlog.logged)
            from taskuary import sessionrecord
            st = {'out': []}
            for e in events: sessionrecord._claude_line(st, e)
            chatlog.steps_of(s, tid, 'sid1', st['out'])
        else:
            for e in events: chatlog.feed(s, tid, 'sid1', road, e)
        s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Two vendor files; the totals are in totals.csv.')
        t = chatlog.read(s, tid, level)['items'][-1]
        core = lambda xs: [(x['k'], x.get('name'), x.get('text'), x.get('detail'), x.get('file')) for x in xs]
        seen[road] = (core(t['steps']), core([x for x in t['steps'] if x['k'] not in chatlog.IN_SIGHT] if 'folded' in t else []), t.get('folded'), t['level'])
    assert seen['acp'] == seen['trace'] == seen['claude-log'], seen
    steps, fold, n, lvl = seen['trace']
    assert ('tool', 'Bash', DESC, CMD, None) in (fold if level == 'summary' else steps), 'its words, the real command beside them'
    assert (n, lvl) == ((2, 'summary') if level == 'summary' else (None, level))


@pytest.mark.parametrize('sent', [[-7, -6, -5, 1, 2], [-5]], ids=['five-three-earlier', 'one-earlier'])
def test_a_thread_joining_under_a_card_that_waits_arrives_as_every_input_its_history_its_chain(sent):
    """A THREAD THAT JOINS ARRIVES LIKE EVERY OTHER INPUT (the owner, 2026-12-02, reversing 2026-11-19's one line: "it should be a pending message
    input on the right side on the bottom like every other input. Why is this different?"): a card waits on him, and Ray's thread joins - five
    with three from last week, or one from last week alone ("1 message, 1 earlier" stood under the card). While the card waits each message
    that came waits by the box, as his own line does, and nothing is written under the card (the owner, 2026-12-03); once the card is settled
    each is an arrival at the foot, as a mail is - the old ones never rows of their own: they ride on the next message as its chain, the
    newest of them carrying the rest where nothing newer came. Found once, and heard once when his press wakes the agent."""
    import time as t_
    from taskuary import conversation, general
    from taskuary.store import set_owner
    s, tid = world()
    set_owner(s, 'Alex Doyle', 'alex@northwind.example')       # Ray is a colleague: a stranger's thread waits behind Trust, never joins the chat
    general.wait_line(s, tid, 'Check what Ray sent about the ledger', line_id='l-1'); conversation.hear(s, tid, ['l-1'], turn=True)
    act = _rv(s, tid, act='Open the ledger export on the vendor portal')
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'The export waits on your press.')
    assert [c['status'] for x in chatlog.read(s, tid)['items'] for c in x.get('cards') or []] == ['pending']
    foot = max(r['At'] for r in s._rows('SELECT At FROM chatlog WHERE TaskId=?', (tid,)))
    stamp = lambda ts: t_.strftime('%Y-%m-%d %H:%M:%S', t_.localtime(ts))
    mids = [s.add_message({'TaskId': tid, 'ExternalId': f'ray-{i}', 'Channel': 'email', 'FromName': 'Ray Colton', 'FromEmail': 'ray@northwind.example',
                           'ToEmail': 'alex@northwind.example', 'Subject': 'Ledger totals', 'ConversationId': 'conv-ray',
                           'SentAt': stamp(foot + d * (86400 if d < 0 else 60)), 'BodyText': f'Ledger note {i}. Ray', 'Status': 'routed'})
            for i, d in enumerate(sent)]
    old, new = [m for m, d in zip(mids, sent) if d < 0], [m for m, d in zip(mids, sent) if d > 0]
    got = chatlog.serve(s, tid)
    assert [x['kind'] for x in got['items']] == ['line', 'turn'] and [c['review'] for c in got['items'][1]['cards']] == [act], 'nothing under the card that waits'
    by_box = [p['id'] for p in got['pending'] if p['kind'] == 'arrival']
    assert f'm:{mids[-1]}' in by_box and set(by_box) <= {f'm:{m}' for m in mids}, f'what came in waits by the box: {by_box}'
    s.decide_review(act, 'approved', None, 'owner')
    items = conversation.items(s, tid)['items']
    came = [x for x in items if x['kind'] == 'arrival']
    assert [x['kind'] for x in items] == ['line', 'turn', *['arrival'] * len(came)] and {x['id'][:2] for x in came} == {'m:'}, items
    assert [c['review'] for c in items[1]['cards']] == [act], 'the card stands where it was raised, the arrivals under it once it is settled'
    assert [x['mid'] for x in came] == (new or old[-1:]) and all(x['who'] == 'Ray Colton' and not x.get('head') for x in came)
    assert [e['mid'] for e in came[0].get('earlier') or []] == (old if new else old[:-1]), 'the old ones ride on the next as its chain'
    assert len(conversation.items(s, tid)['items']) == len(items), 'found once, written once'
    conversation.hear(s, tid, turn=True)
    got = [m for x in chatlog.read(s, tid)['items'] if x['kind'] == 'arrival' for m in [x['mid'], *[e['mid'] for e in x.get('earlier') or []]]]
    assert sorted(got) == sorted(mids), 'heard once: none drawn again on its own'


def test_a_thread_joined_line_a_log_still_holds_becomes_the_arrival_it_stood_for_in_its_place():
    "The road the owner's 2026-12-02 ruling deleted left \"<name>'s thread joined\" rows in kept logs: each is its newest message, the rest its chain."
    s, tid = world()
    with chatlog.filing(s, tid):      # ...as the kept log held it: its line written before any pass put those messages in on their own
        mids = [s.add_message({'TaskId': tid, 'ExternalId': f'ray-{i}', 'Channel': 'email', 'FromName': 'Ray Colton', 'FromEmail': 'ray@northwind.example',
                               'ToEmail': 'alex@northwind.example', 'Subject': 'Ledger totals', 'BodyText': f'Ledger note {i}. Ray', 'Status': 'routed'}) for i in range(2)]
        chatlog.put(s, tid, 'line', 'l-1', {'text': 'Check what Ray sent', 'at': 100.0})
        at = chatlog.put(s, tid, 'arrival', f'j:{mids[1]}', {'thread': {'name': 'Ray Colton', 'n': 2, 'earlier': 2, 'mids': mids},
                                                              'head': "Ray Colton's thread joined (2 messages, 2 earlier)", 'who': 'Ray Colton', 'words': ''})
    came = [x for x in chatlog.read(s, tid)['items'] if x['kind'] == 'arrival']
    assert [(x['id'], x.get('head'), [e['mid'] for e in x['earlier']]) for x in came] == [(f'm:{mids[1]}', None, mids[:1])], came
    assert s._rows('SELECT Id FROM chatlog WHERE Key=?', (f'm:{mids[1]}',))[0]['Id'] == at, 'in its place'


def test_a_thread_joined_line_whose_message_the_log_also_holds_on_its_own_is_never_that_message_twice():
    """A kept log that holds the "thread joined" row AND the arrival of the message it stands for (a pass wrote the message in on its own
    before the line was turned): the row cannot take a key the log already holds - every read of the task failed on it. Each message is in
    the chat once: the row becomes what the chat does not hold yet, and one with nothing left to say goes."""
    s, tid = world()
    with chatlog.filing(s, tid):
        mids = [s.add_message({'TaskId': tid, 'ExternalId': f'ray-{i}', 'Channel': 'email', 'FromName': 'Ray Colton', 'FromEmail': 'ray@northwind.example',
                               'ToEmail': 'alex@northwind.example', 'Subject': 'Ledger totals', 'BodyText': f'Ledger note {i}. Ray', 'Status': 'routed'}) for i in range(3)]
        chatlog.put(s, tid, 'line', 'l-1', {'text': 'Check what Ray sent', 'at': 100.0})
        join = lambda ms: {'thread': {'name': 'Ray Colton', 'n': len(ms), 'earlier': len(ms), 'mids': ms}, 'head': "Ray Colton's thread joined", 'who': 'Ray Colton', 'words': ''}
        at = chatlog.put(s, tid, 'arrival', f'j:{mids[1]}', join(mids[:2]))
        chatlog.put(s, tid, 'arrival', f'm:{mids[1]}', {'mid': mids[1], 'who': 'Ray Colton', 'words': 'Ledger note 1. Ray'})
        chatlog.put(s, tid, 'arrival', f'm:{mids[2]}', {'mid': mids[2], 'who': 'Ray Colton', 'words': 'Ledger note 2. Ray'})
        chatlog.put(s, tid, 'arrival', f'j:{mids[2]}', join(mids[1:]))
    came = [x for x in chatlog.read(s, tid)['items'] if x['kind'] == 'arrival']
    assert sorted(x['id'] for x in came) == sorted(f'm:{m}' for m in mids) and not any(x.get('head') or x.get('earlier') for x in came), came
    assert s._rows('SELECT Id FROM chatlog WHERE Key=?', (f'm:{mids[0]}',))[0]['Id'] == at, 'what the chat did not hold, in the row\'s place'
    assert not s._rows("SELECT 1 FROM chatlog WHERE TaskId=? AND Key LIKE 'j:%'", (tid,)), 'and the row with nothing left to say is gone'


def _rv(s, tid, mid=None, act=None, text='Hi Gail, you are invited. Alex'):
    import json
    if act: return s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Origin': 'agent', 'Reason': f'held before it ran: {act}',
                                 'DraftText': json.dumps({'action': 'browser_act', 'sid': 'fx', 'site': 'portal.vendor.example', 'what': act, 'command': act})})
    return s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft_reply', 'Status': 'pending', 'Channel': 'email', 'DraftText': text})


def test_a_reply_card_carries_its_mails_channel_so_it_draws_whom_it_copies_before_and_after_his_press():
    """THE REAL-DATA WALK (2026-12-08): a reply to a mail, copying a second person, was drawn from the transcript's bare review row - no
    Channel - so the page drew it as no email: To alone, no CC row, no Subject. His Send then went to both. A card's row carries the message
    it answers (its channel, sender, subject), live and as it settled: what he sees is everyone it goes to."""
    from taskuary import cardqueue
    s, tid = world()
    mid = s.add_message({'TaskId': tid, 'ExternalId': 'g2', 'Channel': 'email', 'FromName': 'Gail Moreno', 'FromEmail': 'gail@northwind.example',
                         'ToEmail': 'alex@northwind.example', 'Subject': 'Firewall rules', 'BodyText': 'Can Ray confirm? Gail', 'Status': 'routed'})
    s.update_task(tid, {'TrustedThrough': mid}, 'owner')
    chatlog.put(s, tid, 'turn', 't:1', {'started': time.time()}, state='working')
    rid = s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft_reply', 'Status': 'pending', 'DraftText': 'Ray, can you confirm? Alex',
                        'Deliver': json.dumps({'kind': 'reply', 'mode': 'reply_all', 'to': ['gail@northwind.example'], 'cc': ['ray@northwind.example']})})
    def row():
        cardqueue._SEEN.clear(); chatlog.advance(s, tid)
        return next(c['row'] for x in chatlog.serve(s, tid)['items'] for c in ([x] if x['kind'] == 'card' else x.get('cards') or []) if c.get('review') == rid)
    assert (row().get('Channel'), row().get('Subject'), row().get('FromName')) == ('email', 'Firewall rules', 'Gail Moreno'), 'live: drawn as the email it is'
    s.decide_review(rid, 'approved', None, 'owner'); s._exec("UPDATE review SET DeliveryState='sent' WHERE ReviewId=?", (rid,))
    assert row().get('Channel') == 'email', 'settled: the same card, its CC row still drawn'
    assert s._one("SELECT View FROM chatlog WHERE TaskId=? AND Key=?", (tid, f'r:{rid}'))['View'], 'and drawn as it settled'


def test_a_held_browser_step_and_the_reply_beside_it_each_stand_where_they_were_raised():
    """TQ-1435'S SHAPE (the owner's live task, 2026-11-19): a held browser step and the reply to Gail. Each is its own card with its own
    press, one after another (the owner, 2026-12-02: "never 2 cards waiting"): the step where it was raised, the reply kept behind it and
    drawn at the foot once the step is settled - and a press settles its own card where it stood."""
    from taskuary import conversation, general
    s, tid = world()
    mid = s.add_message({'TaskId': tid, 'ExternalId': 'g1', 'Channel': 'email', 'FromName': 'Gail Moreno', 'FromEmail': 'gail@northwind.example',
                         'ToEmail': 'alex@northwind.example', 'Subject': 'Portal access?', 'BodyText': 'Can you get me in? Gail', 'Status': 'routed'})
    conversation.hear(s, tid, turn=True)
    act, reply = _rv(s, tid, act="Send Gail's invite on the vendor portal"), _rv(s, tid, mid)
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'The invite waits on your press, then the reply to Gail.')
    items = chatlog.read(s, tid)['items']
    cards = [c for x in items for c in x.get('cards') or []]
    assert [(c['review'], c['status']) for c in cards] == [(act, 'pending')]
    s.decide_review(act, 'approved', None, 'owner')
    from taskuary import cardqueue
    cardqueue._SEEN.clear()
    items = chatlog.read(s, tid)['items']
    assert [(c['review'], c['status']) for x in items for c in x.get('cards') or []][0] == (act, 'approved'), 'pressed where it stood'
    assert (items[-1].get('review'), items[-1].get('status')) == (reply, 'pending'), 'the reply comes at the foot'


def test_a_card_pressed_after_later_turns_turns_sent_where_it_stood():
    """A CARD PRESSED AFTER LATER TURNS (stage 5): the reply raised in turn 1; two turns later he presses Send - the card turns sent in turn 1,
    and nothing moves."""
    from taskuary import cardqueue, conversation, general
    s, tid = world()
    mid = s.add_message({'TaskId': tid, 'ExternalId': 'e1', 'Channel': 'email', 'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example',
                         'ToEmail': 'alex@northwind.example', 'Subject': 'Review?', 'BodyText': 'Your review? Erin', 'Status': 'routed'})
    conversation.hear(s, tid, turn=True); rid = _rv(s, tid, mid, text='Hi Erin, the review is attached. Alex')
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Drafted the reply to Erin.')
    chatlog.read(s, tid)
    for n in (2, 3):
        conversation.hear(s, tid, turn=True)                           # ...turns Taskuary woke (a check-back): nothing he wrote past it
        s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, f'Noted {n}.')
    chatlog.read(s, tid)
    where = s._rows("SELECT Id, Parent FROM chatlog WHERE TaskId=? AND Key=?", (tid, f'r:{rid}'))[0]
    s.decide_review(rid, 'approved', 'Hi Erin, the review is attached. Alex', 'owner'); cardqueue._SEEN.clear()
    items = chatlog.read(s, tid, 'everything')['items']
    first = next(x for x in items if x['kind'] == 'turn')
    assert [(c['review'], c['status']) for c in first['cards']] == [(rid, 'approved')]
    assert s._rows("SELECT Id, Parent FROM chatlog WHERE TaskId=? AND Key=?", (tid, f'r:{rid}'))[0] == where, 'nothing moved'


def test_a_card_that_settles_a_beat_after_a_read_is_still_in_the_next_read_of_the_task():
    """The closing walk, 2026-12-06 (HIPAA AI): his Send on the reply, the page read the task, the card settled, and the page's next two reads
    of the task held the reply nowhere - read as settled by the one (kept), and the settled cards as they were a beat before by the other
    (cardqueue.fresh, which only a write through _exec let go). The card stood gone 3.3 s, until the turn's end moved the task again."""
    from taskuary import card
    s, tid = world()
    mid = s.add_message({'TaskId': tid, 'ExternalId': 'e1', 'Channel': 'email', 'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example',
                         'ToEmail': 'alex@northwind.example', 'Subject': 'Slip?', 'BodyText': 'The signed slip? Erin', 'Status': 'routed'})
    rid = _rv(s, tid, mid, text='Hi Erin, the signed slip is attached. Alex'); chatlog.settled(); chatlog.advance(s, tid)
    with mock.patch.object(chatlog, 'advance_soon'): s.decide_review(rid, 'approved', 'Hi Erin, the signed slip is attached. Alex', 'owner')
    assert rid not in {r['ReviewId'] for r in card.kept_rows(s, tid)}         # ...the page's read between his press and the card settling
    chatlog.advance(s, tid)
    live, kept = {r['ReviewId'] for r in s.task_detail(tid, live=True)['reviews']}, {r['ReviewId'] for r in card.kept_rows(s, tid)}
    assert rid in kept and rid not in live, 'the card he pressed is in no read of the task'


def test_a_card_raised_after_its_turn_ended_is_in_the_very_poll_that_says_it_waits_on_him():
    """THE REAL-DATA WALK (2026-12-08, HIPAA AI): a turn was filed ended, its held step became its card 8 s later, and the open page's poll read
    "waiting for your input" from the card's review while the log the worker had not yet caught up held no card - drawn nowhere for 9+ s,
    until a fresh read. A poll that finds a card on his screen with no row yet waits for the worker's pass: the card is in that read. Invented people."""
    from taskuary import conversation, general, proposals
    s, tid = world()
    general.wait_line(s, tid, 'Clear out the old export folder', line_id='l-1'); conversation.hear(s, tid, ['l-1'], turn=True)
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Looking at the export folder now.')
    known = chatlog.serve(s, tid)['rev']                                  # ...the page holds the turn as ended
    job = chatlog._job
    def slow(*a):
        time.sleep(0.6); job(*a)                                           # ...the worker a beat behind the write, as on a loaded machine
    with mock.patch.object(chatlog, '_job', slow):
        rid = proposals.queue(s, tid, {'action': 'shell_act', 'sid': 'run1', 'command': 'rm -rf /srv/northwind/export-old', 'cwd': '/w',
                                       'what': 'delete export-old', 'why': 'outside the task'}, 'agent')['reviewId']
        got = chatlog.serve(s, tid, known=known)            # ...the poll the card's write woke
    cards = [c for x in got['items'] for c in ([x] if x['kind'] == 'card' else x.get('cards') or [])]
    assert got['State']['on_you'] and [c.get('review') for c in cards if (c.get('status') or c.get('state')) == 'pending'] == [rid], (got['State'], cards)


@pytest.mark.no_send  # pins the hand-off road: a composer with no send
def test_the_held_step_of_a_cards_browser_road_is_drawn_on_that_card_as_its_next_press():
    """Walk 22, 2026-11-25, both homes: X and LinkedIn posts; Post via the browser on the X card; he signs in, says "post without the picture",
    and the agent's final Post is held - joined to the X card he had already pressed, whose row read `approved`, so NOTHING could be pressed
    anywhere and both agents said a card waited. The step is that card's next press: the card waits again carrying it, no card of its own
    is drawn for it - held, set aside by his next line, or pressed - and its press ends the card."""
    from unittest import mock
    from taskuary import cardqueue, conversation, general, proposals
    s, tid = world()
    conversation.hear(s, tid, turn=True)
    x, li = [s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Origin': 'agent', 'Reason': 'the post you asked for',
                           'DraftText': json.dumps({'action': 'run_tool', 'type': t, 'text': 'We close the month in four days.'})}) for t in ('x_post', 'linkedin_post')]
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Two posts are set up.')
    chatlog.read(s, tid)
    with mock.patch.object(general, 'to_agent', return_value='woke'): assert proposals.via_browser(s, x, '')['ok']
    cards = lambda: {c['review']: c for i in chatlog.read(s, tid)['items'] for c in ([i] if i['kind'] == 'card' else i.get('cards') or [])}
    cardqueue._SEEN.clear()
    assert cards()[x]['status'] == 'approved' and not cards()[x].get('step'), 'handed: the agent has it, nothing of his to press yet'
    hold = lambda: proposals.queue(s, tid, {'action': 'browser_act', 'sid': 's1', 'args': ['click', '@e20'], 'command': 'agent-browser click @e20',
                                            'site': 'x.example', 'what': 'Publish your post on X', 'why': 'it speaks for you'}, 'agent')['reviewId']
    assert cards()[li]['status'] == 'pending', 'X handed: LinkedIn, kept behind it, is drawn'
    held = hold(); cardqueue._SEEN.clear()
    got = cards()
    # ...one thing asked at a time (locked 5; the owner, 2026-12-02: "never 2 cards waiting"): the step waits behind LinkedIn, on his screen first
    assert not got[x].get('step') and held not in got and held in cardqueue.queued(s, tid), got[x]
    s.decide_review(li, 'rejected', None, 'owner'); cardqueue._SEEN.clear()
    got = cards()
    assert got[x]['status'] == 'pending' and got[x]['step'] == {'review': held, 'what': 'Publish your post on X', 'card': x}, got[x]
    assert held not in got, 'the step is on its card, never beside it'
    said = '\n'.join(map(str, cardqueue.cards(s, tid)))
    assert 'the next press on' in said and 'Publish your post on X' in said and "'state': 'handed'" not in said, said
    # ...his next line sets the step aside as it does every waiting card: the card is handed again, and no greyed card of the step is drawn
    s.decide_review(held, 'superseded', None, 'taskuary', note=proposals.SET_ASIDE); cardqueue._SEEN.clear()      # ...as set_aside_drafts settles it
    got = cards()
    assert s.get_review(held)['Status'] == 'superseded' and held not in got and got[x]['status'] == 'approved' and not got[x].get('step'), got
    # ...the agent presses Post again: held anew, on the same card; his press runs it and the card is done
    again = hold(); cardqueue._SEEN.clear()
    assert again != held and cards()[x]['step']['review'] == again
    s.decide_review(again, 'approved', None, 'owner'); assert cardqueue.done(s, tid, 'Posted on x.example') == [x]; cardqueue._SEEN.clear()
    got = cards()
    assert got[x]['status'] == 'approved' and not got[x].get('step') and again not in got and held not in got, got


def one_call(s, tid, acts) -> list:
    "The posts one call raised together (its `networks`): their rows share a Batch and read as tabs, as agenttools._many files them - one card."
    from taskuary import bulkcard, cardrow
    key, ids = bulkcard.new_key(), []
    with chatlog.filing(s, tid):
        for p in acts:
            ids.append(s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Origin': 'agent', 'Reason': 'the post you asked for', 'DraftText': json.dumps(p)}))
            s._exec('UPDATE review SET Batch=?, Form=? WHERE ReviewId=?', (key, cardrow.TABS, ids[-1]))
    return ids


def test_post_tabs_keep_their_browser_route_when_a_sibling_is_done():
    from taskuary import cardqueue, conversation, proposals
    s, tid = world()
    conversation.hear(s, tid, turn=True)
    li, x, reddit = one_call(s, tid, [
        {'action': 'run_tool', 'type': t, 'text': 'Would you share your logs?'}
        for t in ('linkedin_post', 'x_post', 'reddit_post')])

    def rows():
        card = next(c for item in chatlog.serve(s, tid)['items']
                    for c in ([item] if item['kind'] == 'card' else item.get('cards') or [])
                    if c.get('review') == li)
        return {r['ReviewId']: r for r in [card['row'], *card['rows']]}

    assert rows()[li]['Connect']['label'] == 'Connect LinkedIn'
    s.decide_review(li, 'approved', None, 'owner')
    tabs = rows()
    assert not tabs[li].get('Connect')
    assert tabs[x]['Connect']['label'] == 'Connect X (Twitter)'
    assert tabs[reddit]['Connect']['label'] == 'Connect Reddit'
    assert proposals.via_browser(s, x, '')['posting']
    assert cardqueue.posted(s.get_review(x)), s.get_review(x)['FinalText']
    assert s.get_review(reddit)['Status'] == 'pending'


@pytest.mark.no_send  # pins the hand-off road: a composer with no send
def test_a_step_handed_over_on_one_tab_of_a_set_is_that_tabs_next_press():
    """Walk 25, 2026-11-26: X and LinkedIn posts raised in ONE call - one card, a tab each. LinkedIn posted; Post via the browser on the X tab;
    X wanted a sign-in and the agent handed it over. The step was queued BEHIND the card whose tab it belongs to, which only finishes after
    the step: no I'm done, no browser pane, and the agent told "in line, 2 of 2" - a dead end his own line could not pass. A step on a tab's
    browser road is that tab's next press: drawn on the one card, its page open, and told as waiting for his press now."""
    from unittest import mock
    from taskuary import cardqueue, conversation, general, pagestep, proposals, workerstate as ws
    s, tid = world()
    conversation.hear(s, tid, turn=True)
    x, li = one_call(s, tid, [{'action': 'run_tool', 'type': t, 'text': 'We close the month in four days.'} for t in ('x_post', 'linkedin_post')])
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Two posts, one card.')
    chatlog.read(s, tid)
    s.decide_review(li, 'approved', None, 'owner')
    with mock.patch.object(general, 'to_agent', return_value='woke'): assert proposals.via_browser(s, x, '')['ok']
    ws.record(s, tid, 'run1', 'input_needed', request_id='signin:x.example', text='Sign in to X so the post can go out', source='api')
    cardqueue._SEEN.clear()
    cards = {c['review']: c for i in chatlog.read(s, tid)['items'] for c in ([i] if i['kind'] == 'card' else i.get('cards') or [])}
    step = pagestep.card_of(s, tid, 'signin:x.example')['ReviewId']
    assert list(cards) == [x] and cards[x]['status'] == 'pending', 'one card: the step is on it, never a card of its own behind it'
    assert cards[x]['step']['review'] == step and cards[x]['step']['card'] == x and cards[x]['step']['press'] == 'done', cards[x]['step']
    assert any(step in u['rids'] for u in cardqueue.state(s, tid)['units']) and not cardqueue.row_over(s, tid)
    said = '\n'.join(map(str, cardqueue.cards(s, tid)))
    assert 'the next press on' in said and "'state': 'queued'" not in said, said
    [tabs] = cardqueue.sets(s, tid).values()
    assert [(t['name'], t['done']) for t in tabs] == [('X', False), ('LinkedIn', True)]


def test_a_step_read_on_two_threads_at_once_has_one_card():
    """CI, 2026-11-27: the line was written on one thread while the hand-over read it on another - each found the sign-in with no card and
    each raised one, the second drawn behind the first with no press of its own. The look and the raise are one step."""
    import threading, time
    from unittest import mock
    from taskuary import pagestep, proposals, workerstate as ws
    s, tid = world()
    ws.record(s, tid, 'run1', 'input_needed', request_id='signin:x.example', text='Sign in to X so the post can go out', source='api')
    real, go = proposals.queue, threading.Barrier(2)
    def slow(*a, **k): time.sleep(0.2); return real(*a, **k)       # the sleep is the point: it holds the first sync inside the queue while the second arrives
    with mock.patch.object(proposals, 'queue', side_effect=slow):
        ts = [threading.Thread(target=lambda: (go.wait(), pagestep.sync(s, tid))) for _ in range(2)]
        for x in ts: x.start()
        for x in ts: x.join()
    assert len(pagestep._cards(s, tid)) == 1


def test_each_tab_of_a_set_is_told_by_what_came_of_it_never_by_its_first_rows_fate():
    """Walk 25, 2026-11-26, two roads: three posts in one call - he dismissed X, POSTED LinkedIn and never answered Reddit, which his next,
    unrelated line greyed. Its agent was told "Turned down by him: rv7 + rv8 + rv9" - the first row's fate for the whole card - and said "you
    turned down the X and Reddit posts"; it could not keep the one he never answered, and could have posted the posted one again."""
    from taskuary import card, cardqueue, conversation, general
    s, tid = world()
    conversation.hear(s, tid, turn=True)
    x, li, rd = one_call(s, tid, [{'action': 'run_tool', 'type': t, 'text': 'We shipped the ledger export.'} for t in ('x_post', 'linkedin_post', 'reddit_post')])
    s._exec("UPDATE review SET CreatedAt=datetime(CreatedAt, '-5 seconds') WHERE TaskId=?", (tid,))
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Three posts are set up.')
    chatlog.read(s, tid)
    s.decide_review(x, 'rejected', None, 'owner'); s.decide_review(li, 'approved', None, 'owner'); cardqueue._SEEN.clear()
    # ...each tab by what it is, never its number (walk 31, C: "The X (`rv14`) ... post drafts were turned down")
    told = lambda: {i: next(l for l in '\n'.join(map(str, cardqueue.cards(s, tid))).splitlines() if f'its {n} tab' in l or f'to {n}' in l) for i, n in ((x, 'X'), (li, 'LinkedIn'), (rd, 'Reddit'))}
    got = told()
    v = lambda i: card.view(s, s.get_review(i))['words']
    assert v(x) in got[x] and v(li) in got[li] and "'state': 'pending'" in got[rd], got
    assert not any(f'rv{a} + rv{b}' in l for l in got.values() for a in (x, li, rd) for b in (x, li, rd)), 'each tab alone'
    line = general.new_line_id()
    conversation.hear(s, tid, [line], standing=True); cardqueue._SEEN.clear()
    assert s.get_review(rd)['Status'] == 'superseded'
    got = told()
    assert v(x) in got[x] and v(li) in got[li] and "'state': 'set_aside'" in got[rd] and v(x) not in got[rd], got


def test_a_reply_owed_that_nobody_wrote_is_never_told_to_its_agent_as_a_card():
    """Walk 25, 2026-11-26: a reply was owed and its agent had asked what to say; the card it then raised was told beside "the reply to ..." -
    a box with nothing in it. The owner's ruling, 2026-11-27: no reply box is drawn that the agent did not write, so none is told either:
    what stands on his screen is the card the agent raised."""
    from taskuary import cardqueue, conversation, general
    s, tid = world()
    mid = s.add_message({'TaskId': tid, 'ExternalId': 'p1', 'Channel': 'email', 'FromName': 'Paula Vance', 'FromEmail': 'paula@vendor.example',
                         'ToEmail': 'alex@northwind.example', 'Subject': 'Flour order', 'BodyText': 'Twenty bags as usual? Paula', 'Status': 'routed'})
    conversation.hear(s, tid, turn=True)
    _rv(s, tid, mid, text='')
    act = one_call(s, tid, [{'action': 'run_tool', 'type': 'linkedin_post', 'text': 'We shipped the ledger export.'}])[0]
    s._exec('UPDATE review SET Batch=NULL WHERE ReviewId=?', (act,))
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'How many bags should I confirm?')
    cardqueue._SEEN.clear()
    said = '\n'.join(map(str, cardqueue.cards(s, tid)))
    assert said.count("'state': 'pending'") == 1 and 'paula@vendor.example' not in said and 'reply' not in said.lower(), said


def test_no_reply_card_stands_until_its_agent_writes_one():
    """The owner, 2026-11-27: "Agents don't just draw boxes unless it needs approval to send email? why would it draw anything before that."
    A colleague's mail leaves a reply owed. Nothing is drawn for it as it arrives or when the turn ends without a draft - a box an older build
    drew goes too - and that a reply is owed reads on the task's state. The card its agent raises is what stands, alone in its line; and the
    reply is a card once its agent has written it, in the turn that wrote it - one card on his screen at a time (the owner, 2026-12-02).
    Invented people."""
    from taskuary import cardqueue, conversation, general, taskstate, wrapup
    from taskuary.store import set_owner
    s, tid = world()
    set_owner(s, 'Alex Doyle', 'alex@northwind.example')
    mid = s.add_message({'TaskId': tid, 'ExternalId': 'g1', 'Channel': 'email', 'FromName': 'Gail Moreno', 'FromEmail': 'gail@northwind.example',
                         'ToEmail': 'alex@northwind.example', 'Subject': 'Flour order', 'BodyText': 'Twenty bags as usual? Gail', 'Status': 'routed'})
    conversation.hear(s, tid, turn=True)
    owed = _rv(s, tid, mid, text='')
    s.set_review_draft_needs(owed, 'the number of bags')                  # ...whatever its record says of why it is empty
    chatlog.put(s, tid, 'card', f'r:{owed}', card_drawn(s.get_review(owed)), state='pending', src=f'review:{owed}')     # ...and an older build's box
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'I will write to Gail once the order is settled.')
    def cards():
        chatlog.settled(); cardqueue._SEEN.clear()
        return {c['review']: c['status'] for x in chatlog.read(s, tid)['items'] for c in ([x] if x['kind'] == 'card' else x.get('cards') or [])}
    assert cards() == {} and cardqueue.state(s, tid)['units'] == [], 'a reply owed is no card: nothing drawn, nothing waits'
    assert taskstate.status(s, s.get_task(tid))['key'] == 'owed', 'that it is owed is the task\'s state'
    conversation.hear(s, tid, [general.new_line_id()], standing=True, turn=True)
    act, then = (_rv(s, tid, act=w) for w in ('move this task to Northwind', 'tell Gail it moved'))
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'The move card is ready.')
    assert cards() == {act: 'pending'} and cardqueue.queued(s, tid) == {then}, 'the cards its agent raised are what stand, one after another'
    assert not cardqueue.row_over(s, tid)
    for r in (act, then): s.decide_review(r, 'approved', None, 'owner'); cardqueue._SEEN.clear(); cards()
    assert cardqueue.row_over(s, tid) and owed not in cards(), 'a reply owed keeps no agent from its next step'
    general.wait_line(s, tid, 'Twenty, yes.', line_id='l-bags'); conversation.hear(s, tid, ['l-bags'], turn=True)
    assert wrapup.agent_reply(s, tid, 'Hi Gail, twenty bags as usual. Alex', to='gail@northwind.example')['review_id'] == owed
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'The reply to Gail is drafted for your Send.')
    assert cards()[owed] == 'pending' and [u['rids'] for u in cardqueue.state(s, tid)['units']] == [[owed]], 'written, it is a card for his press'
    items = chatlog.read(s, tid)['items']
    assert [c['review'] for c in items[-1].get('cards') or []] == [owed] and items[-1]['kind'] == 'turn', 'the last thing of the turn that wrote it'


def _drawn(s, tid) -> list:
    "The chat as it is drawn, flat: (kind, review, status) for his lines, each turn and each card under it, in order."
    chatlog.advance(s, tid); out = []
    for x in chatlog.read(s, tid)['items']:
        out.append((x['kind'], x.get('review'), x.get('status')))
        out += [('card', c['review'], c['status']) for c in x.get('cards') or []]
    return out


def _nothing_of_the_agents_under_a_card_that_waits(drawn: list) -> None:
    "Locked rule 10: nothing of the agent's is drawn after a card that waits; only his own line may come after it."
    for i, (kind, rid, st) in enumerate(drawn):
        if kind == 'card' and st == 'pending': assert not [x for x in drawn[i + 1:] if x[0] == 'turn'], (rid, drawn)


def test_a_step_handed_over_after_his_line_is_a_card_of_its_own_under_the_newest_words():
    """Walk 26, 2026-11-27 (Claude CLI): Post via the browser on a Reddit card; the agent found no form and said so; his line named the address;
    the turn it began handed him the sign-in. The step lit the Reddit card where it stood, two turns up: "I'm done" off the screen above his
    line, and the agent's "Once you press I'm done ..." under a card that waits. A step whose card his line stands under is a card of its
    own, the last thing of the turn that handed it over; the card he pressed stays as it was, where it was. Invented people."""
    from unittest import mock
    from taskuary import cardqueue, conversation, general, pagestep, proposals, workerstate as ws
    s, tid = world()
    conversation.hear(s, tid, turn=True)
    rd = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Origin': 'agent', 'Reason': 'the post you asked for',
                       'DraftText': json.dumps({'action': 'run_tool', 'type': 'reddit_post', 'text': 'We close the month in four days. Ask me anything.'})})
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'The Reddit post is set up.')
    chatlog.read(s, tid)
    with mock.patch.object(general, 'to_agent', return_value='woke'): assert proposals.via_browser(s, rd, '')['ok']
    conversation.hear(s, tid, [general.new_line_id()], standing=True, turn=True)
    ws.record(s, tid, 'run1', 'input_needed', request_id='signin:reddit.example', text='Sign in to Reddit so the post can be put up', source='api')
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, "Once you press I'm done, I will post it.")
    cardqueue._SEEN.clear()
    got = _drawn(s, tid); step = pagestep.card_of(s, tid, 'signin:reddit.example')['ReviewId']
    got = _drawn(s, tid)
    _nothing_of_the_agents_under_a_card_that_waits(got)
    assert got[-1] == ('card', step, 'pending') and [c for c in got if c[1] == rd] == [('card', rd, 'approved')], got
    assert not chatlog.get(s, tid, f'r:{rd}').get('step'), 'the card he pressed carries no step two turns up'
    assert any(step in u['rids'] for u in cardqueue.state(s, tid)['units']), 'it waits on him'
    # ...and a line of his under the step moves the chat past it as past every card (task 1514, 2026-12-02: exempt, the step stood under his
    # line and the call held on it swallowed the line): greyed where it stood, its request closed - never his no
    import time
    time.sleep(1.1)                                                                      # (a stamp is a whole second)
    general.wait_line(s, tid, 'Skip Reddit for now.', line_id='l-skip'); conversation.hear(s, tid, ['l-skip'], standing=True); cardqueue._SEEN.clear()
    assert [c for c in _drawn(s, tid) if c[0] == 'card'] == [('card', rd, 'approved'), ('card', step, 'passed')]
    assert 'signin:reddit.example' not in [r['RequestId'] for r in ws.open_requests(ws.events(s, tid))]


def test_a_tab_he_said_no_to_is_marked_so_never_as_one_that_went():
    """The card gallery, 2026-11-25: one of three sent, the next dropped - and the dropped one's tab was ticked like the sent one. A tab
    settled without going (his no, a press that failed) says so (`no`); one that went, or still waits, does not."""
    from taskuary import cardqueue, conversation, general
    s, tid = world()
    conversation.hear(s, tid, turn=True)
    ids = one_call(s, tid, [{'action': 'run_tool', 'type': t, 'text': 'We shipped the ledger export.'} for t in ('x_post', 'linkedin_post', 'reddit_post')])
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Three posts are set up.')
    chatlog.read(s, tid)
    s.decide_review(ids[0], 'approved', None, 'owner'); s.decide_review(ids[1], 'rejected', None, 'owner'); cardqueue._SEEN.clear()
    [tabs] = cardqueue.sets(s, tid).values()
    assert [(t['name'], t['done'], bool(t.get('no'))) for t in tabs] == [('X', True, False), ('LinkedIn', True, True), ('Reddit', False, False)]


def test_a_card_raised_the_second_before_its_turns_answer_waits_lit_in_that_turn():
    """The card gallery, 2026-11-25: three emails raised as one card at :49.99 by a turn whose answer was filed at :50.01, the task first read
    after (its chat frozen then - migrate). A stamp is a whole second, so the card read as older than its turn: it stood ABOVE the turn,
    and greyed as a version the turn had rewritten - while it still waited. It stands lit, in the turn that raised it; and a bulk card left
    standing alone (raised seconds before) waits lit where it is - it has no words of its own a later turn could rewrite. Invented people."""
    from datetime import datetime, timedelta
    from unittest import mock
    from taskuary import general, server
    from test_bulk_card import call
    def chat(gap):
        s = MemoryStore()
        tid = s.create_task({'Title': 'Tell the three approvers', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
        s.add_comment(tid, general.BRIEF_ACTOR, general.USER_TYPE, 'Tell Erin, Gail and Paula the portal goes live Monday.')
        with mock.patch.object(server, 'store', s):
            call(tid, 'propose', kind='email', why='one note to each approver',
                 items=[{'to': f'{w}@northwind.example', 'subject': 'The ledger portal is live Monday', 'text': f'Hello {w},\n\nIt is live Monday.\n\nAlex'}
                        for w in ('erin', 'gail', 'paula')])
        now = datetime.utcnow(); at = lambda d: f'{now - timedelta(seconds=d):%Y-%m-%d %H:%M:%S}'
        s._exec('UPDATE comment SET CreatedAt=? WHERE TaskId=?', (at(5), tid)); s._exec('UPDATE review SET CreatedAt=? WHERE TaskId=?', (at(gap), tid))
        cid = s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Three emails, one card.')
        s._exec('UPDATE comment SET CreatedAt=? WHERE CommentId=?', (at(0), cid))
        return [(x['kind'], x.get('status'), [c.get('status') for c in x.get('cards') or []]) for x in chatlog.serve(s, tid)['items']]
    # ...under his ask, the line that started the task (the owner's rule 12: his words start the task), lit, in the turn it began (chatlog._own_turn):
    # the answer filed after it ends that turn, its words kept under the card until he settles it (locked rule 10: nothing of the agent's after a
    # card that waits) - never a turn of their own under it, which his press would bring out as a new row (tests/contract: the same rows)
    assert chat(1) == [('line', None, []), ('turn', None, ['pending'])]
    assert chat(3) == [('line', None, []), ('turn', None, ['pending'])]


def test_a_card_raised_during_its_tasks_first_read_stands_in_its_turn():
    """The card gallery, 2026-11-25: a sign-in asked on the agent's page, its turn answered, and the task first read after - its card was raised
    in that read, under the turn noted for it in the log the read then froze afresh, whose Id was the card's own by then: drawn nowhere."""
    from taskuary import general, workerstate as ws
    s = MemoryStore()
    tid = s.create_task({'Title': 'Download the October statement', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
    s.add_comment(tid, general.BRIEF_ACTOR, general.USER_TYPE, 'Get the October statement from the vendor portal.')
    ws.record(s, tid, 'run1', 'input_needed', request_id='signin:portal.vendor.example', text='Sign in to Vendor portal to continue', source='api')
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'The portal wants you signed in before I can download it.')
    assert [(x['kind'], [c.get('status') for c in x.get('cards') or []]) for x in chatlog.serve(s, tid)['items']] == [('line', []), ('turn', ['pending'])]


def test_a_tab_names_a_thing_as_its_card_writes_it():
    """The card gallery, 2026-11-25: the pull request's tab read "Northwind/ledger#31" over a card saying northwind/ledger#31 - a name is
    written as it is; only a phrase in his words ('Push') starts with a capital."""
    from taskuary import cardqueue, conversation, general
    s, tid = world()
    conversation.hear(s, tid, turn=True)
    ids = [s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Origin': 'agent', 'Reason': 'the agent proposes to merge it',
                         'DraftText': json.dumps(p)}) for p in ({'action': 'merge_pr', 'repo': 'northwind/ledger', 'number': 31, 'text': ''},
                                                              {'action': 'push', 'cwd': '.', 'why': 'the fix'})]
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Merge it, then push.')
    chatlog.read(s, tid)
    names = [cardqueue.tab(s, s.get_review(i)) for i in ids]
    assert names[0] == 'northwind/ledger#31' and names[1][:1].isupper(), names


def test_every_tool_call_is_one_row_in_plain_words_and_summary_folds_them_to_one_line():
    """"BETTER SHOWING WHAT TOOLS ARE RUN, BUT NOT A BILLION DETAILS" (the owner, 2026-11-19): each call one row of what it did and on what,
    its outcome in a few words, its output capped behind it; summary - one line that opens. ONE ROW PER CALL, ALWAYS (2026-11-23): the same
    call again is the page's to fold ("(3 times)", agentSteps.group, keyed by its first call) - never a row taken out under its key."""
    big = 'x' * 10000 + '\n4 passed in 0.2s'
    steps = [{'k': 'tool', 'name': 'Bash', 'text': 'pytest tests/test_totals.py', 'output': big},
             {'k': 'tool', 'name': 'Read', 'file': 'C:/work/board-data-asks.txt'},
             {'k': 'tool', 'name': 'Read', 'file': 'C:/work/board-data-asks.txt'},
             {'k': 'tool', 'name': 'Read', 'file': 'C:/work/board-data-asks.txt'},
             {'k': 'tool', 'name': 'WebSearch', 'args': {'query': 'printer prices'}},
             {'k': 'tool', 'name': 'WebFetch', 'args': {'url': 'https://www.uprinting.com/business-cards'}},
             {'k': 'said', 'text': 'Four tests pass; uprinting is cheapest.'}]
    rows = chatlog.tool_rows(steps)
    assert [(r['name'], r.get('outcome')) for r in rows[:6]] == [('Bash', '4 passed'), *[('Read', None)] * 3, ('WebSearch', None), ('WebFetch', None)]
    # ...its words are the page's alone (agentSteps.js): the server writes no line of its own for a call (the design judge, walk 2, 2026-12-07)
    assert not any('line' in r or 'verb' in r for r in rows)
    assert rows[0]['size'] == len(big) and len(rows[0]['output']) < 3200, 'the output capped: its head and tail, and how big it was'
    t = chatlog.detailed({'kind': 'turn', 'state': 'done', 'text': 'Done.', 'steps': steps}, 'summary')
    assert [s['k'] for s in t['steps'] if s['k'] in chatlog.IN_SIGHT] == ['said'] and t['folded'] == 6      # ...its one line is the page's (chatStream.foldLine)
    assert len(chatlog.detailed({'kind': 'turn', 'state': 'done', 'steps': steps}, 'everything')['steps']) == 7


def test_a_finished_turn_leaves_its_long_shut_outputs_to_be_fetched_and_keeps_what_its_rows_are_drawn_from():
    """The owner, 2026-12-04: "loading of tasks still is not instant" - each finished turn rode 100-270 KB of command output drawn shut behind
    its rows. A long output of a finished turn is its size and where the turn's outputs are fetched; a turn at work, a failed call, an own tool's
    refusal and what `show` handed him keep theirs - each row is drawn from it."""
    import json
    log, mail = 'collected 12 items\n' * 60 + '12 passed', json.dumps({'messages': [{'from': 'erin@vendor.example', 'body': 'x' * 300}] * 3})
    refused, shown = json.dumps({'ok': False, 'why': 'not a mailbox of his ' * 30}), 'Shown. ' + 'files ' * 200
    steps = [{'k': 'tool', 'name': 'Bash', 'text': 'pytest', 'output': log, 'id': 'a'}, {'k': 'tool', 'name': 'mail', 'output': mail, 'id': 'b'},
             {'k': 'tool', 'name': 'Bash', 'text': 'pytest', 'output': log, 'status': 'failed', 'id': 'c'},
             {'k': 'tool', 'name': 'mcp__taskuary__mail', 'output': refused, 'id': 'd'}, {'k': 'tool', 'name': 'mcp__taskuary__show', 'output': shown, 'id': 'e'},
             {'k': 'tool', 'name': 'Read', 'output': 'short', 'id': 'f'}]
    t = chatlog.detailed({'kind': 'turn', 'state': 'done', 'steps': steps}, 'summary', '/api/tasks/7/turns/40/outputs')
    by = {x['id']: x for x in t['steps']}
    assert t['more'] == '/api/tasks/7/turns/40/outputs' and t['folded'] == 6
    assert 'output' not in by['a'] and by['a']['cut'] == len(log) and by['a']['outcome'] == '12 passed', 'its words and outcome, not its log'
    assert 'output' not in by['b'] and by['b']['count'] == 3, 'the number of results its row says'
    assert [by[k]['output'] for k in 'cdef'] == [chatlog._capped(log)['output'], refused, shown, 'short'] and not any('cut' in by[k] for k in 'cdef')
    live = chatlog.detailed({'kind': 'turn', 'state': 'working', 'steps': steps}, 'summary', '/api/tasks/7/turns/40/outputs')
    assert 'more' not in live and all('cut' not in x for x in live['steps']), 'a turn at work draws its output as it comes'


def test_the_page_reads_the_log_through_a_timeline_and_nothing_he_saw_moves():
    """THE READER SWITCH (stage 7): what the page reads is the log - a message, a turn with its reply card, his line, a restart in the middle,
    his Send and a second press. Every read keeps what the one before drew in its place (flow_breaks), and the card stands where it stood."""
    from taskuary import cardqueue, conversation, general
    from taskuary.store import set_owner
    s, tid = world()
    set_owner(s, 'Alex Doyle', 'alex@northwind.example')       # Erin is a colleague: a stranger's task draws no card until Trust
    mid = s.add_message({'TaskId': tid, 'ExternalId': 'e1', 'Channel': 'email', 'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example',
                         'ToEmail': 'alex@northwind.example', 'Subject': 'Review?', 'BodyText': 'Your review of the tool? Erin', 'Status': 'routed'})
    reads, was = [], None
    def look():
        nonlocal was
        cardqueue._SEEN.clear()
        got = chatlog.serve(s, tid)
        assert conversation.flow_breaks(got, was) == [], conversation.flow_breaks(got, was)
        was = got; reads.append([x['id'] for x in got['items']]); return got
    look()
    conversation.hear(s, tid, turn=True); look()
    rid = _rv(s, tid, mid, text='Hi Erin, the review is attached. Alex')
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Drafted the reply to Erin.'); got = look()
    assert [c['review'] for x in got['items'] for c in x.get('cards') or [] if c['status'] == 'pending'] == [rid]
    general.wait_line(s, tid, 'Add that the pricing page is out of date', line_id='l-2'); conversation.hear(s, tid, ['l-2'], turn=True); look()
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Noted - the reply says so now.'); look()
    chatlog._FEEDS.clear()                                               # ...a restart in the middle
    look()
    s.decide_review(rid, 'approved', 'Hi Erin, the review is attached. Alex', 'owner'); got = look()
    s.decide_review(rid, 'approved', 'Hi Erin, the review is attached. Alex', 'owner'); look()      # ...pressed twice: nothing moves
    assert all(r[:len(a)] == a for a, r in zip(reads, reads[1:])), reads
    assert len({c['review'] for x in got['items'] for c in x.get('cards') or []}) <= 1


def test_codex_and_a_terminal_cli_log_write_their_steps_as_every_other_road():
    """EVERY BRAIN READS THE SAME (the owner's addition, 2026-11-19: Codex showed "Ran a command"): Codex's own log and a terminal CLI's log
    are written through the one door, each call one row in plain words - the command as he would type it, never a list's repr."""
    events = [{'type': 'response_item', 'payload': {'type': 'function_call', 'name': 'shell', 'arguments': '{"command": ["bash", "-lc", "ls vendors"]}'}},
              {'type': 'response_item', 'payload': {'type': 'message', 'role': 'assistant', 'content': [{'type': 'output_text', 'text': 'Two vendor files.'}]}}]
    from taskuary import conversation, general
    s, tid = world()
    conversation.hear(s, tid, turn=True)
    from taskuary import sessionrecord                   # ...the log's own parser, as codingchat reads a CLI's sessions (chatlog.logged)
    st = {'out': []}
    for e in events: sessionrecord._codex_line(st, e)
    chatlog.steps_of(s, tid, 'cx1', st['out'])
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Two vendor files.')
    t = chatlog.read(s, tid, 'everything')['items'][-1]
    tool = next(x for x in t['steps'] if x['k'] == 'tool')
    assert tool['text'] == 'ls vendors' and 'line' not in tool
    chatlog.steps_of(s, tid, 'pty1', [{'k': 'tool', 'name': 'Bash', 'text': 'pytest -q', 'output': '3 passed in 1s'}, {'k': 'you', 'text': 'his line'}])
    rows = s._rows("SELECT Body FROM chatlog WHERE TaskId=? AND Src LIKE 'pty1:%'", (tid,))
    assert len(rows) == 1, 'his line is the hand-over\'s, never a step'


def test_what_waits_by_the_box_is_read_beside_the_log_never_drawn_twice():
    """STAGE 8: the reader says what waits for the agent itself - his line kept while nothing heard it yet - and an input is in one place:
    waiting, or in the chat once heard. The line of cards and the turn's state ride beside it."""
    from taskuary import conversation, general
    s, tid = world()
    conversation.hear(s, tid, turn=True)
    general.wait_line(s, tid, 'Also the March numbers', line_id='l-wait')
    got = chatlog.serve(s, tid)
    assert [p['id'] for p in got['pending']] == ['l-wait'] and 'l-wait' not in [x['id'] for x in got['items']]
    assert set(got) >= {'rev', 'items', 'pending', 'working', 'asking', 'queue', 'hold', 'letters', 'ran'}
    conversation.hear(s, tid, ['l-wait'])
    got = chatlog.serve(s, tid)
    assert got['pending'] == [] and 'l-wait' in [x['id'] for x in got['items']]


def test_a_card_press_and_a_chat_read_on_two_threads_both_finish():
    """Walk 2, 2026-11-19: the server froze ~20 s after an Approve - a review's write put its card under whatever its caller held, and a read
    of the chat took the same locks the other way. A press and a read with steps written beside it, on two threads, both finish at once."""
    import threading, time as t_
    from taskuary import conversation, general
    s, tid = world()
    general.wait_line(s, tid, 'Send Erin the review', line_id='l-1'); conversation.hear(s, tid, ['l-1'], turn=True)
    done, stop = [], t_.time() + 2
    def press():
        while t_.time() < stop:
            rid = s.add_review({'TaskId': tid, 'Kind': 'draft_reply', 'Status': 'pending', 'Channel': 'email', 'DraftText': 'Hi Erin, attached. Alex'})
            with s.lock: s.decide_review(rid, 'approved', 'Hi Erin, attached. Alex', 'owner')      # ...a press under the store's own lock
        done.append('press')
    def read():
        n = 0
        while t_.time() < stop:
            chatlog.step(s, tid, 'sid1', f'r{n}', {'k': 'said', 'text': f'step {n}'}); conversation.items(s, tid); n += 1
        done.append('read')
    ts = [threading.Thread(target=f, daemon=True) for f in (press, read)]
    for x in ts: x.start()
    for x in ts: x.join(8)
    assert sorted(done) == ['press', 'read'], f'a thread never finished: {done}'
    rest = conversation.items(s, tid)       # ...and at rest, every card the presses left is where it stood (chatlog.missing)
    assert chatlog.missing(s, tid, rest) == []


def test_a_task_search_and_a_chat_read_that_migrates_on_two_threads_both_finish():
    """Walk 3, 2026-11-19 (a py-spy dump of the freeze): a chat read checked `migrated` on the writer's connection without the store's lock,
    holding the GIL, while New's same-work check searched the open tasks on it - a query whose own function (tq_fold) needs the GIL. Neither
    moved. A search over many tasks and chat reads that freeze tasks into the log, on two threads, both finish."""
    import threading, time as t_
    from taskuary import conversation
    s, _ = world()
    tids = [s.create_task({'Title': f'Vendor review {i} for Erin', 'Summary': 'the ledger totals ' * 20, 'Kind': 'general', 'Status': 'open'}, 'owner')
            for i in range(150)]
    done, stop = [], t_.time() + 2
    def search():
        while t_.time() < stop: s.list_tasks(q='ledger totals')
        done.append('search')
    def read():
        for tid in tids:
            if t_.time() > stop: break
            conversation.items(s, tid)
        done.append('read')
    ts = [threading.Thread(target=f, daemon=True) for f in (search, read)]
    for x in ts: x.start()
    for x in ts: x.join(10)
    assert sorted(done) == ['read', 'search'], f'a thread never finished: {done}'


def test_a_reply_raised_empty_and_written_after_his_line_stands_under_the_turn_that_wrote_it():
    """WALK 8 (2026-11-20): Marcus asked for free times; the first turn asked the owner which (its reply raised empty, with what it needs), he
    answered, and the next turn wrote the letter - "drafted for your Send" - but its card stood in the first turn, above his line, where nobody
    looked. The card is the last thing of the turn that wrote its words. Invented people."""
    import time as t_
    from taskuary import conversation, general, wrapup
    from taskuary.store import set_owner
    s, tid = world()
    set_owner(s, 'Alex Doyle', 'alex@northwind.example')
    mid = s.add_message({'TaskId': tid, 'ExternalId': 'mr1', 'Channel': 'email', 'FromName': 'Marcus Reed', 'FromEmail': 'marcus@northwind.example',
                         'ToEmail': 'alex@northwind.example', 'Subject': 'Thursday', 'BodyText': 'Send me your free times Thursday? Marcus', 'Status': 'routed'})
    conversation.hear(s, tid, turn=True)
    rid = s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft', 'Status': 'pending', 'Channel': 'email', 'DraftText': '', 'Origin': 'triage'})
    s._exec('UPDATE review SET DraftNeeds=? WHERE ReviewId=?', ('Which Thursday times are you free?', rid))
    chatlog.advance_soon(s, tid)
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Which Thursday times are you free?')
    chatlog.settled(); chatlog.read(s, tid)
    t_.sleep(1.1)            # the sleep is the point: stamps are whole seconds, and what comes next must be stamped after what stands
    general.wait_line(s, tid, '10-11am or 2-3pm', line_id='l-times'); conversation.hear(s, tid, ['l-times'], turn=True)
    assert wrapup.agent_reply(s, tid, 'Hi Marcus, 10-11am or 2-3pm Thursday. Alex', to='marcus@northwind.example')['review_id'] == rid
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'The reply to Marcus is drafted for your Send.')
    chatlog.settled()
    from taskuary import cardqueue
    cardqueue._SEEN.clear()
    items = chatlog.read(s, tid)['items']
    at = {c['review']: i for i, x in enumerate(items) for c in x.get('cards') or []}
    assert [x['kind'] for x in items] == ['arrival', 'turn', 'line', 'turn'] and at.get(rid) == 3, (at, [x['kind'] for x in items])


def test_the_pass_that_greys_a_rewritten_card_puts_the_live_one_back():
    """The pass that greyed the earlier version left the live card for the next one: with nothing written after it, no card waited in the chat
    (the demo's rewritten reply, CI 2026-12-25). Invented people."""
    from taskuary import turnend, wrapup
    s, tid = world('general')
    rid = wrapup.agent_reply(s, tid, 'Hi Marcus, the harness hands the model its tools. Alex', to='marcus@northwind.example')['review_id']
    assert chatlog.settled()
    turn = turnend.begin(s, tid, 't:second', {'started': 1.}, state='working')
    s._exec('UPDATE review SET DraftText=? WHERE ReviewId=?', ('Hi Marcus, a menu of tools and skills. Alex', rid))
    chatlog._advance(s, tid)
    cards = s._rows("SELECT Key, Parent, State FROM chatlog WHERE TaskId=? AND Kind='card' ORDER BY Id", (tid,))
    assert [c['State'] for c in cards] == ['passed', 'pending'] and (cards[1]['Key'], cards[1]['Parent']) == (f'r:{rid}', turn), cards


@pytest.mark.parametrize('kind', ['general', 'coding'])
def test_a_reply_rewritten_in_place_by_the_next_turn_stands_under_that_turn(kind):
    """THE OWNER'S LIVE APP (2026-11-25: "why is there text after the card?"): one turn wrote the reply to a sender, the next - the agent going on
    by itself, nothing of his between - rewrote that same card in place, and the card stayed in the first turn with the second's words, the
    turn that wrote them drawn after it. A card whose words a later turn wrote is that turn's last thing - on a coding task exactly as on a chat
    task (the owner, 2026-11-25: "it should be exactly the same"): its chat is the same log. Invented people."""
    import time as t_
    from taskuary import cardqueue, conversation, general, wrapup
    from taskuary.store import set_owner
    s, tid = world(kind)
    set_owner(s, 'Alex Doyle', 'alex@northwind.example')
    s.add_message({'TaskId': tid, 'ExternalId': 'mr2', 'Channel': 'email', 'FromName': 'Marcus Reed', 'FromEmail': 'marcus@northwind.example',
                   'ToEmail': 'alex@northwind.example', 'Subject': 'Harness', 'BodyText': 'How do the tools fit together? Marcus', 'Status': 'routed'})
    conversation.hear(s, tid, turn=True)
    rid = wrapup.agent_reply(s, tid, 'Hi Marcus, the harness hands the model its tools. Alex', to='marcus@northwind.example')['review_id']
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'I drafted the reply to Marcus.')
    chatlog.settled(); chatlog.read(s, tid)
    t_.sleep(1.1)            # the sleep is the point: stamps are whole seconds, and what comes next must be stamped after what stands
    conversation.hear(s, tid, turn=True)
    assert wrapup.agent_reply(s, tid, 'Hi Marcus, the harness hands the model a menu of tools and skills. Alex', to='marcus@northwind.example')['review_id'] == rid
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'I updated the reply to Marcus with the skills.')
    chatlog.settled(); cardqueue._SEEN.clear()
    items = chatlog.read(s, tid)['items']
    at = {c['review']: i for i, x in enumerate(items) for c in x.get('cards') or []}
    assert [x['kind'] for x in items] == ['arrival', 'turn', 'turn'] and at.get(rid) == 2, (at, [x['kind'] for x in items])
    # ...AND WHAT IT SAID BEFORE STAYS IN THE FIRST TURN, greyed with its own words (the owner's plan, 2026-11-25): nothing he saw vanishes
    [old] = items[1].get('cards') or [None]
    assert old and old['review'] == rid and old['status'] == 'passed' and 'a menu of tools' not in old['was']['text'], old
    [new] = items[2]['cards']
    assert new['status'] == 'pending' and 'a menu of tools' in new['was']['text']
    chatlog.settled(); cardqueue._SEEN.clear()
    again = chatlog.read(s, tid)['items']
    assert [(c['id'], c['status']) for x in again for c in x.get('cards') or []] == [(old['id'], 'passed'), (new['id'], 'pending')], 'read again, it stays'
    # ...settled like every card the moment it is made (its View): no pass reads it again, and it holds no review, so the live card is not over
    assert s._one('SELECT View FROM chatlog WHERE TaskId=? AND Key=?', (tid, old['id']))['View'] == '{}'
    assert not s._one('SELECT 1 AS x FROM kept WHERE ReviewId=?', (rid,))


def test_the_mail_he_opens_carries_its_files_in_its_own_row_so_it_draws_whole_at_once():
    """The closing walks, 2026-12-06, every road: the mail he opened stood 155 px, then 212 a beat later - its files came by a read of their own
    after its words were drawn, on every open and every reload. Its row carries them, in the shape that read gives (mailfiles.of_message)."""
    from taskuary import mailfiles
    s, tid = world()
    mid = s.add_message({'TaskId': tid, 'ExternalId': 'gm1', 'Channel': 'email', 'FromName': 'Gail Moreno', 'FromEmail': 'gail@northwind.example',
                         'ToEmail': 'alex@northwind.example', 'Subject': 'Field trip slip', 'BodyText': 'Sign and send back? Gail', 'Status': 'routed'})
    s.add_attachment({'MessageId': mid, 'Name': 'field-trip-slip.pdf', 'ContentType': 'application/pdf', 'Size': 2048, 'Inline': 0, 'Path': ''})
    chatlog.came_in(s, tid)
    [x] = [x for x in chatlog.read(s, tid)['items'] if x['kind'] == 'arrival']
    [want] = mailfiles.of_message(s, s.get_message(mid))
    assert x['files'] == 1 and [{**want, **a} for a in x['atts']] == [want] and x['atts'][0]['name'] == 'field-trip-slip.pdf', x


def test_a_turn_a_message_began_after_another_turn_keeps_why_it_began():
    """The coordinator's live shape (2026-11-25): Marcus's mail came in while nothing worked and was drawn at the foot; the turn begun next never
    heard it - it was typed into the session once that turn ended, and began the second, and nothing said what began it. What is drawn never
    moves (the mail stays where it came), and the turn it began keeps why it began: the message by id (data, drawn nowhere). Invented people."""
    from taskuary import conversation
    s, tid = world()
    mid = s.add_message({'TaskId': tid, 'ExternalId': 'mr9', 'Channel': 'email', 'FromName': 'Marcus Reed', 'FromEmail': 'marcus@northwind.example',
                         'ToEmail': 'alex@northwind.example', 'Subject': 'Harness', 'BodyText': 'One more question. Marcus', 'Status': 'routed'})
    chatlog.came_in(s, tid)
    n = chatlog.put(s, tid, 'turn', 't:first', {'started': 1.0, 'text': 'Looked up the tools.'}, state='done')     # ...a turn that never heard it
    chatlog.said_rest(s, tid, n, 'Looked up the tools.')
    assert [x['kind'] for x in chatlog.read(s, tid)['items']] == ['arrival', 'turn']
    conversation.hear(s, tid, turn=True)
    items = chatlog.read(s, tid)['items']
    assert [x['kind'] for x in items] == ['arrival', 'turn', 'turn'], [x['kind'] for x in items]
    assert items[0]['id'] == f'm:{mid}' and items[2]['why'] == {'mail': [str(mid)]}, items[2]


def test_the_agents_own_words_are_the_question_the_recorded_ask_only_marks_the_wait():
    """WALK 8 (2026-11-20, decided that day): asked in its prose and again in its recorded ask, the turn asked Marcus's times twice. The
    recorded ask sets the wait; its text is drawn only under a turn that said nothing of its own."""
    from unittest import mock
    from taskuary import conversation, general, taskstate
    s, tid = world()
    conversation.hear(s, tid, turn=True)
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'I cannot see your calendar. Which Thursday times work for you?')
    out = chatlog.read(s, tid)['items']
    ask = {'text': 'Which Thursday 26 November times are you free for the call?', 'request_id': 'r1', 'source': 'marker'}
    with mock.patch.object(taskstate, 'asking', return_value=ask):
        assert chatlog.beside(s, tid, out, False, None)['asking'].get('said') is True, 'its own words asked it: the marker text is not drawn again'
        bare = [{**x, 'text': '', 'steps': []} if x['kind'] == 'turn' else x for x in out]
        assert not chatlog.beside(s, tid, bare, False, None)['asking'].get('said'), 'a turn with no words: the marker text is the question'


def test_a_row_written_this_beat_on_another_connection_is_updated_not_lost(tmp_path):
    """CI, three times on macOS 2026-11-22: a card press and a chat read on two threads (two connections) both found the card's row missing;
    the second insert failed on the key, the rest of its write was dropped and the card that waited on him stood nowhere. The key names a
    row for good: written meanwhile, it is updated in place."""
    from unittest import mock
    from taskuary.store import SQLiteStore
    db = str(tmp_path / 'race.db')
    a, b = SQLiteStore(db), SQLiteStore(db)
    tid = a.create_task({'Title': 'Pay the vendor', 'Kind': 'general', 'Status': 'open'}, 'owner')
    chatlog.put(a, tid, 'card', 'r:7', {'review': 7, 'what': 'slot'}, state='pending')
    real, seen = chatlog._row, []
    with mock.patch.object(chatlog, '_row', side_effect=lambda st, t, k: None if not seen and not seen.append(1) else real(st, t, k)):
        n = chatlog.put(b, tid, 'card', 'r:7', {'review': 7, 'what': 'slot', 'line': '1 of 1'}, state='pending')
    rows = [r for r in b.cx.execute("SELECT Id, Body FROM chatlog WHERE TaskId=? AND Key='r:7'", (tid,))]
    assert len(rows) == 1 and rows[0]['Id'] == n and '1 of 1' in rows[0]['Body']


# ── EVERY STEP BY THE AGENT'S OWN ID (the owner, 2026-11-23: adopt the open-source model - Zed, Toad, agent-shell key a row by the tool call) ──
def _rows(s, tid):
    return {r['Key']: (r['Id'], r['Rev'], json.loads(r['Body'])) for r in s._rows("SELECT Key, Id, Rev, Body FROM chatlog WHERE TaskId=? AND Kind='step' ORDER BY Id", (tid,))}


def test_a_step_is_its_agents_own_id_and_an_update_patches_that_row_alone():
    """A call announced with a generic title, words said while it runs, the call's own update, another call: each is ONE row keyed by the id the
    agent gave it - and an update touches its own row and no other (a re-reading of the whole turn by place rewrote them all)."""
    from taskuary import conversation
    s, tid = world()
    conversation.hear(s, tid, turn=True)
    put = lambda u: chatlog.feed(s, tid, 'sid1', 'acp', u)
    put({'sessionUpdate': 'tool_call', 'toolCallId': 'toolu_1', 'kind': 'read', 'title': 'Read File', 'status': 'pending'})
    put({'sessionUpdate': 'agent_message_chunk', 'messageId': 'msg_1', 'content': {'type': 'text', 'text': 'Reading the vendor sheet.'}})
    before = _rows(s, tid)
    put({'sessionUpdate': 'tool_call_update', 'toolCallId': 'toolu_1', 'title': 'Read vendors.csv', 'locations': [{'path': 'C:/work/vendors.csv'}],
         'rawInput': {'file_path': 'C:/work/vendors.csv'}, 'status': 'completed'})
    put({'sessionUpdate': 'tool_call', 'toolCallId': 'toolu_2', 'kind': 'execute', 'title': 'ls vendors', 'rawInput': {'command': 'ls vendors'}})
    after = _rows(s, tid)
    assert list(after) == ['s:sid1:toolu_1', 's:sid1:m:msg_1', 's:sid1:toolu_2'], list(after)
    assert after['s:sid1:m:msg_1'][:2] == before['s:sid1:m:msg_1'][:2], 'the words were not touched by the call\'s update'
    assert after['s:sid1:toolu_1'][0] == before['s:sid1:toolu_1'][0] and after['s:sid1:toolu_1'][2]['title'] == 'Read vendors.csv'
    assert after['s:sid1:toolu_1'][2]['paths'] == ['C:/work/vendors.csv'] and after['s:sid1:toolu_1'][2]['tool_kind'] == 'read'


def test_a_call_that_ends_after_his_line_ends_in_its_own_row_above_it():
    """A command still running when Paula's line is heard: the rest of the turn goes on under her line, and the command's end is ITS row's -
    read again from that point on by place, its completion had nothing to land on and the row above spun for good."""
    from taskuary import conversation, general
    s, tid = world()
    conversation.hear(s, tid, turn=True)
    for e in [{'type': 'prompt', 'name': 'prompt_sent_to_agent', 'detail': 'go'},
              {'type': 'tool_call', 'name': 'Bash', 'detail': {'tool_call_id': 'c1', 'args': {'command': 'pytest -q'}}}]: chatlog.feed(s, tid, 'sid1', 'trace', e)
    general.wait_line(s, tid, 'Paula says use the March export', line_id='l-paula'); conversation.hear(s, tid, ['l-paula'])
    chatlog.feed(s, tid, 'sid1', 'trace', {'type': 'tool_result', 'name': 'c1', 'detail': {'result': '3 passed'}})
    chatlog.feed(s, tid, 'sid1', 'trace', {'type': 'progress', 'name': 'text', 'detail': 'Tests pass; switching to the March export.'})
    items = chatlog.read(s, tid, 'everything')['items']
    assert [x['kind'] for x in items] == ['turn', 'line', 'turn']
    assert [(x['k'], x.get('status')) for x in items[0]['steps']] == [('tool', 'completed')] and items[0]['steps'][0]['output'] == '3 passed'
    assert [x['k'] for x in items[2]['steps']] == ['said']


def test_an_acp_turn_writes_one_row_per_call_keyed_by_its_call_id():
    """ONE RECORD SHAPE FOR EVERY AI (the owner, 2026-11-23): an ACP agent's work writes one row per call keyed by its call id, each with its
    input, its output and - for a file it wrote - its diff, and its words as their own row."""
    from taskuary import conversation, general
    said = 'Two vendor files; the totals are in totals.csv.'
    def acp(s, tid):
        for u in [{'sessionUpdate': 'tool_call', 'toolCallId': 'call_1', 'kind': 'execute', 'title': 'ls vendors', 'rawInput': {'command': 'ls vendors'}},
                  {'sessionUpdate': 'tool_call_update', 'toolCallId': 'call_1', 'status': 'completed',
                   'content': [{'type': 'content', 'content': {'type': 'text', 'text': 'payworth.csv trainly.csv'}}]},
                  {'sessionUpdate': 'tool_call', 'toolCallId': 'call_2', 'kind': 'edit', 'title': 'Write totals.csv', 'locations': [{'path': 'totals.csv'}],
                   'rawInput': {'path': 'totals.csv'}, 'content': [{'type': 'diff', 'path': 'totals.csv', 'oldText': '', 'newText': 'vendor,total'}]},
                  {'sessionUpdate': 'tool_call_update', 'toolCallId': 'call_2', 'status': 'completed', 'content': [{'type': 'content', 'content': {'type': 'text', 'text': 'ok'}}]},
                  {'sessionUpdate': 'agent_message_chunk', 'messageId': 'm1', 'content': {'type': 'text', 'text': said}}]:
            chatlog.feed(s, tid, 'sid1', 'acp', u)
    seen = {}
    for road, run in (('acp', acp),):
        s, tid = world(); conversation.hear(s, tid, turn=True)
        run(s, tid)
        s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, said)
        t = chatlog.read(s, tid, 'everything')['items'][-1]
        seen[road] = ([(x['k'], x.get('status'), x.get('output'), x.get('file'), [p['new'] for p in (x.get('edit') or {}).get('parts') or []]) for x in t['steps']],
                      [k.rsplit('.', 1)[-1].rsplit(':', 1)[-1] for k in _rows(s, tid) if ':m:' not in k])
    assert seen['acp'][1] == ['call_1', 'call_2'], 'each row keyed by its own call id'


# ── WORDS STAY WHERE THEY WERE SAID (the owner, 2026-11-23: "the live layout IS the finished layout") ──────────────────────────────────
def test_the_words_it_streamed_stay_its_rows_once_the_answer_is_filed_and_only_the_rest_of_the_answer_is_drawn():
    """A turn says a line, works, and streams its answer; the answer is filed. Its rows as they stood while it worked are its rows filed -
    nothing taken out of them, nothing moved - and of the filed answer only what they did not say is drawn under them (`tail`): here nothing."""
    from taskuary import conversation, general
    s, tid = world()
    conversation.hear(s, tid, turn=True)
    say = lambda mid, t: chatlog.feed(s, tid, 'sid1', 'acp', {'sessionUpdate': 'agent_message_chunk', 'messageId': mid, 'content': {'type': 'text', 'text': t}})
    say('m1', 'Checking the vendor sheet first.')
    chatlog.feed(s, tid, 'sid1', 'acp', {'sessionUpdate': 'tool_call', 'toolCallId': 'c1', 'kind': 'read', 'title': 'Read vendors.csv', 'status': 'completed'})
    say('m2', 'Payworth is cheapest at $40 a seat.'); say('m2', '\n\nShall I draft the reply to Erin?')
    chatlog.flush(s, tid)
    live = [x['id'] for x in chatlog.read(s, tid, 'summary')['items'][-1]['steps']]
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Payworth is cheapest at $40 a seat.\n\nShall I draft the reply to Erin?')
    t = chatlog.read(s, tid, 'summary')['items'][-1]
    assert [x['id'] for x in t['steps']] == live and [x['k'] for x in t['steps']] == ['said', 'tool', 'said'], 'the same rows, in place'
    assert 'text' not in t and 'tail' not in t, 'the answer is not drawn a second time: its words are the rows it streamed'


def test_words_held_behind_a_first_token_are_written_once_they_settle_while_the_agent_thinks():
    """His live chat, 2026-11-25: "I", then 10-20 s of Thinking, then the rest. The message's first token was written at once, the rest of its
    sentence came a beat later and was held for the next thing the agent did - and it reasoned, then wrote a tool call's input, for seconds."""
    from taskuary import conversation
    s, tid = world()
    conversation.hear(s, tid, turn=True)
    say = lambda u: chatlog.feed(s, tid, 'sid1', 'acp', u)
    say({'sessionUpdate': 'agent_message_chunk', 'messageId': 'm1', 'content': {'type': 'text', 'text': 'I'}})
    say({'sessionUpdate': 'agent_message_chunk', 'messageId': 'm1', 'content': {'type': 'text', 'text': '’ll check the vendor sheet first.'}})
    said = lambda: [x.get('text') for x in chatlog.read(s, tid, 'everything')['items'][-1]['steps'] if x['k'] == 'said']
    assert said() == ['I'], 'the first token is drawn at once'
    until(lambda: said() == ['I’ll check the vendor sheet first.'], 3)
    say({'sessionUpdate': 'agent_thought_chunk', 'content': {'type': 'text', 'text': '**Checking which sheet is newest**'}})
    assert said() == ['I’ll check the vendor sheet first.'], 'nothing else came, and the sentence is whole within a beat'


def test_a_note_written_as_a_thought_is_drawn_whole_and_a_bare_heading_is_not():
    """His live chat, 2026-12-25: "we should never have cut off agent words". The agent said why the page looked old and what to press, as the
    note before its next call - Claude sends those as thinking blocks - and the chat drew only its last line, "I've also set a check-back"."""
    from taskuary import conversation
    s, tid = world()
    conversation.hear(s, tid, turn=True)
    say = lambda u: chatlog.feed(s, tid, 'sid1', 'acp', u)
    think = lambda mid, t: say({'sessionUpdate': 'agent_thought_chunk', 'messageId': mid, 'content': {'type': 'text', 'text': t}})
    call = lambda i: say({'sessionUpdate': 'tool_call', 'toolCallId': i, 'kind': 'read', 'title': 'Read page.html', 'status': 'completed'})
    think('m1', ''); think('m1', 'The old page is still loading in your browser. '); think('m1', 'Press Ctrl+F5.\n\n'); call('c1')
    think('m2', '**Locating'); think('m2', ' account menu**\n\n**Opening the home**'); call('c2')
    think('m3', 'Now the check-back.'); say({'sessionUpdate': 'agent_message_chunk', 'messageId': 'm3', 'content': {'type': 'text', 'text': "I've also set a check-back."}})
    chatlog.flush(s, tid)
    steps = chatlog.read(s, tid, 'everything')['items'][-1]['steps']
    assert [(x['k'], x.get('text')) if x['k'] == 'said' else x['k'] for x in steps] == [
        ('said', 'The old page is still loading in your browser. Press Ctrl+F5.'), 'tool', 'tool',
        ('said', 'Now the check-back.'), ('said', "I've also set a check-back.")]


def test_a_row_pushed_as_it_streams_never_takes_the_writers_lock(tmp_path):
    """The walk of 2026-12-10: several agents streaming, a task's open took 3 s with nothing logged - each step pushed to the open chat was read
    on the writer under its lock, three times a step, and every open, triage write and press queued behind them. Counted on a store on disk
    (a memory store has one connection): another thread holds the writer's lock, and the push still reads its row."""
    import threading
    from taskuary import conversation
    from taskuary.store import SQLiteStore
    s = SQLiteStore(str(tmp_path / 't.db'))
    try:
        tid = s.create_task({'Title': 'Vendor review for Erin', 'Kind': 'general', 'Status': 'in_progress'}, 'owner')
        conversation.hear(s, tid, turn=True)
        chatlog.feed(s, tid, 'sid1', 'acp', {'sessionUpdate': 'agent_message_chunk', 'messageId': 'm1', 'content': {'type': 'text', 'text': 'Erin confirmed 2 p.m.'}})
        chatlog.flush(s, tid)
        n = s._one("SELECT Id FROM chatlog WHERE TaskId=? AND Key=?", (tid, 's:sid1:m:m1'))['Id']
        held, go, out = threading.Event(), threading.Event(), {}
        def sit():
            with s.lock: held.set(); go.wait(10)
        threading.Thread(target=sit, daemon=True).start(); assert held.wait(5)
        t = threading.Thread(target=lambda: out.update(p=chatlog.pushed(s, tid, n)), daemon=True); t.start(); t.join(5)
        waited = t.is_alive(); go.set(); t.join(5)
        assert not waited, 'a pushed row waited for the writer\'s lock'
        assert out['p']['step']['text'] == 'Erin confirmed 2 p.m.'
    finally: s.close()


def test_a_message_pushed_as_it_streams_reads_as_the_turn_reads_it_every_word_as_said():
    """Walk 21 (S7, Codex): a sentence, a step, then a message opening on that sentence again. The pushed row and a read of the turn are the same
    words - each message as the agent wrote it, its repeat kept (the owner, 2026-12-10: "never reinterpret or mess with agent output")."""
    from taskuary import conversation
    s, tid = world()
    conversation.hear(s, tid, turn=True)
    said = 'I see you confirmed 2 p.m. with Erin and told her you’d move the invite.'
    say = lambda mid, t: chatlog.feed(s, tid, 'sid1', 'acp', {'sessionUpdate': 'agent_message_chunk', 'messageId': mid, 'content': {'type': 'text', 'text': t}})
    say('m1', said)
    chatlog.feed(s, tid, 'sid1', 'acp', {'sessionUpdate': 'tool_call', 'toolCallId': 'c1', 'kind': 'other', 'title': 'Marked the reply as not needed', 'status': 'completed'})
    say('m2', f'{said}\n\nI marked the reply as no longer needed.')
    chatlog.flush(s, tid)
    n = s._one("SELECT Id FROM chatlog WHERE TaskId=? AND Key=?", (tid, 's:sid1:m:m2'))['Id']
    assert chatlog.pushed(s, tid, n)['step']['text'] == f'{said}\n\nI marked the reply as no longer needed.'
    assert [x.get('text') for x in chatlog.read(s, tid, 'everything')['items'][-1]['steps'] if x['k'] == 'said'] == [said, f'{said}\n\nI marked the reply as no longer needed.']
    rev = chatlog.pushed(s, tid, n)['step']['wordRev']
    say('m2', ' Done.')
    chatlog.flush(s, tid)
    pushed = chatlog.pushed(s, tid, n)['step']
    assert pushed['wordRev'] > rev
    assert chatlog.read(s, tid, 'everything')['items'][-1]['steps'][-1]['wordRev'] == pushed['wordRev']


def test_the_answer_draws_only_what_its_words_did_not_say():
    from taskuary.conversation import unsaid
    path = 'C:\\Users\\alex\\AppData\\Local\\Temp\\home\\scratch\\outputs\\TQ-0003\\Wellness_Flyer.pdf'
    said = [{'k': 'said', 'text': f'Created the one-page flyer at `{path}` and showed it in the chat.'}]
    assert unsaid(said[0]['text'], said) == ''
    report, after, draft = 'My recommendation is to send Erin alone.', "If you'd rather send both, tell me.", 'Hi Erin,\n\nYes, we should go.\n\nAlex Doyle'
    assert unsaid(f'{report}\n\n{draft}\n\n{after}', [{'k': 'said', 'text': f'{report}\n\n{after}'}]) == draft, 'only what the stream left out'
    assert unsaid('Two vendor files.', []) == 'Two vendor files.' and unsaid('Two vendor files.', [{'k': 'tool'}]) == 'Two vendor files.'


def test_a_permission_asked_fills_its_calls_gaps_and_is_never_a_row_of_its_own():
    """THE ASK BELONGS TO THE CALL'S ROW (the ACP spec: a request_permission's toolCall IS that call's update): Codex announces a read with no
    input and asks for it with the input and its own kind - the ask fills only what the call left out. gate.check answers every ask, so nothing
    of it is drawn: an ask for a call the agent never announced (Codex's MCP approval) stood as a row "MCP tool call approval"."""
    from taskuary import acp, conversation
    s, tid = world()
    conversation.hear(s, tid, turn=True)
    put = lambda u: chatlog.feed(s, tid, 'sid1', 'acp', u)
    opts = [{'optionId': 'ok', 'name': 'Yes', 'kind': 'allow_once'}, {'optionId': 'no', 'name': 'No', 'kind': 'reject_once'}]
    put({'sessionUpdate': 'tool_call', 'toolCallId': 'call_9', 'kind': 'read', 'title': 'Read', 'status': 'pending'})
    put(acp.asked_update({'toolCall': {'toolCallId': 'call_9', 'kind': 'execute', 'title': "powershell.exe -Command 'Get-Content notes.md'",
                                       'rawInput': {'command': ['powershell.exe', '-Command', 'Get-Content notes.md']}}, 'options': opts}))
    put(acp.asked_update({'toolCall': {'toolCallId': 'mcp_elicit_1', 'title': 'MCP tool call approval', 'kind': 'other'}, 'options': opts}))
    # ...and one asked before its call said anything is that call's row once the call's own update comes (a push held, then failed)
    put(acp.asked_update({'toolCall': {'toolCallId': 'k-held', 'title': 'git push origin main', 'kind': 'execute'}, 'options': opts}))
    put({'sessionUpdate': 'tool_call_update', 'toolCallId': 'k-held', 'status': 'failed'})
    rows = [x for x in chatlog.read(s, tid, 'everything')['items'][-1]['steps'] if x['k'] == 'tool']
    assert [(r['title'], r['tool_kind'], r['call']) for r in rows] == [('Read', 'read', 'call_9'), ('git push origin main', 'execute', 'k-held')],         'what the call said stands; an ask alone is no row'
    assert rows[0]['text'] == 'Get-Content notes.md' and 'ask' not in rows[0], rows[0]


def test_a_plan_is_one_row_replaced_whole_and_the_sessions_state_is_no_row():
    """THE PLAN IS ONE OBJECT (the ACP spec: every plan update carries the whole list, and the client replaces it): a run's plans - an ACP
    agent's, or claude's TodoWrite on the argv road - are one row, replaced in place where it first stood; the newer plan_update by its planId.
    Commands, mode and usage are the session's state (acp.ACPClient.state), never a line of the chat."""
    from taskuary import acp, conversation
    s, tid = world()
    conversation.hear(s, tid, turn=True)
    entries = lambda *st: [{'content': c, 'status': x} for c, x in zip(('Read the ledger', 'Fix the tax line'), st)]
    chatlog.feed(s, tid, 'sid1', 'acp', {'sessionUpdate': 'plan', 'entries': entries('in_progress', 'pending')})
    chatlog.feed(s, tid, 'sid1', 'acp', {'sessionUpdate': 'agent_message_chunk', 'messageId': 'm1', 'content': {'type': 'text', 'text': 'Reading.'}})
    chatlog.feed(s, tid, 'sid1', 'acp', {'sessionUpdate': 'plan', 'entries': entries('completed', 'in_progress')})
    for k in ('available_commands_update', 'current_mode_update', 'usage_update'): chatlog.feed(s, tid, 'sid1', 'acp', {'sessionUpdate': k, 'availableCommands': []})
    for todo in ('pending', 'completed'):
        chatlog.feed(s, tid, 'sid2', 'trace', {'type': 'tool_call', 'name': 'TodoWrite', 'detail': {'tool_call_id': f't-{todo}', 'args': {'todos': [{'content': 'Send it', 'status': todo}]}}})
    chatlog.feed(s, tid, 'sid1', 'acp', {'sessionUpdate': 'plan_update', 'planId': 'pl-1', 'entries': entries('pending', 'pending')})
    chatlog.feed(s, tid, 'sid1', 'acp', {'sessionUpdate': 'plan_update', 'planId': 'pl-1', 'entries': entries('completed', 'completed')})
    steps = chatlog.read(s, tid, 'everything')['items'][-1]['steps']
    assert [x['k'] for x in steps] == ['plan', 'said', 'plan', 'plan'], 'one row per plan, where it first stood; no row of the session\'s state'
    assert [i['status'] for i in steps[0]['items']] == ['completed', 'in_progress'] and steps[2]['items'] == [{'text': 'Send it', 'status': 'completed'}]
    assert [i['status'] for i in steps[3]['items']] == ['completed', 'completed']
    c = object.__new__(acp.ACPClient); c.state, c.options, c.on_update = {}, [], None
    c._notified({'method': 'session/update', 'params': {'update': {'sessionUpdate': 'available_commands_update', 'availableCommands': [{'name': 'compact'}]}}})
    c._notified({'method': 'session/update', 'params': {'update': {'sessionUpdate': 'current_mode_update', 'currentModeId': 'plan'}}})
    c._notified({'method': 'session/update', 'params': {'update': {'sessionUpdate': 'usage_update', 'used': 1200, 'size': 200000}}})
    assert c.state == {'commands': [{'name': 'compact'}], 'mode': 'plan', 'usage': {'used': 1200, 'size': 200000}}


def test_a_plan_updated_after_his_line_is_drawn_under_it_and_the_turn_above_keeps_its_own():
    """A PLAN IS THE TURN'S THAT LAST UPDATED IT: one ACP session keeps its plan across turns, and its next update - after his line - redrew the
    row where it first stood, ABOVE that line. The newest plan stands in the newest turn; the turn above keeps the plan as it stood there."""
    from taskuary import conversation, general
    s, tid = world()
    conversation.hear(s, tid, turn=True)
    plan = lambda *st: chatlog.feed(s, tid, 'sid1', 'acp', {'sessionUpdate': 'plan', 'entries': [
        {'content': c, 'status': x} for c, x in zip(('Read the ledger', 'Fix the tax line'), st)]})
    plan('in_progress', 'pending'); plan('completed', 'in_progress')
    general.wait_line(s, tid, 'Gail says the tax line is fine', line_id='l-gail'); conversation.hear(s, tid, ['l-gail'])
    plan('completed', 'completed'); plan('completed', 'completed')
    items = chatlog.read(s, tid, 'everything')['items']
    assert [x['kind'] for x in items] == ['turn', 'line', 'turn'], [x['kind'] for x in items]
    st = lambda t: [[i['status'] for i in x['items']] for x in t['steps'] if x['k'] == 'plan']
    assert st(items[0]) == [['completed', 'in_progress']], 'the turn above keeps the plan as it stood there, replaced in place within it'
    assert st(items[2]) == [['completed', 'completed']], 'the newest plan is under his line, once'
    # ...and the same rule on a session's own record read whole (conversation.acp_steps)
    up = lambda x: {'sessionUpdate': 'plan', 'entries': [{'content': 'Fix the tax line', 'status': x}]}
    got = conversation.acp_steps([up('pending'), up('in_progress'), {'sessionUpdate': 'user_message_chunk', 'content': {'type': 'text', 'text': 'Gail says fine'}},
                                  up('completed'), up('completed')])
    assert [(x['k'], x.get('items', [{}])[0].get('status')) for x in got] == [('plan', 'in_progress'), ('you', None), ('plan', 'completed')]


def test_a_row_is_pushed_to_the_open_chat_as_it_is_written():
    """THE WORDS STREAM INTO THEIR ROW (the owner, 2026-11-23): each write of a row goes out on the task's run-tail with the row as a read
    serves it and the turn it stands in - the page patches it in place (chatStream.patchSteps), never waiting on a 600 ms read."""
    from taskuary import conversation, live
    s, tid = world()
    conversation.hear(s, tid, turn=True)
    tab = object(); live.attach(tab)
    try:
        chatlog.feed(s, tid, 'sid1', 'acp', {'sessionUpdate': 'tool_call', 'toolCallId': 'c1', 'kind': 'execute', 'title': 'pytest -q', 'status': 'in_progress'})
        chatlog.feed(s, tid, 'sid1', 'acp', {'sessionUpdate': 'agent_message_chunk', 'messageId': 'm1', 'content': {'type': 'text', 'text': 'Running the suite.'}})
        got = live._pending['run-tail']['steps']
    finally: live.reset()
    turn = chatlog.read(s, tid, 'everything')['items'][-1]
    assert [(p['tid'], p['turn'], p['step']['id']) for p in got] == [(tid, turn['id'], 's:sid1:c1'), (tid, turn['id'], 's:sid1:m:m1')]
    assert got[0]['step']['k'] == 'tool' and got[1]['step']['text'] == 'Running the suite.', 'in the read\'s own shape'


def test_an_answer_filed_is_never_read_without_its_turn():
    """Windows CI, 2026-11-24: an answer's comment was written, and its turn's row a beat later (chatlog.answered) - a read at rest in that
    beat held an answer filed in no turn (chatlog.missing). Filing one is one step under the store's lock: a read waits for both."""
    import threading
    from unittest import mock
    from taskuary import conversation, general
    s, tid = world()
    general.wait_line(s, tid, 'Send Erin the review', line_id='l-1'); conversation.hear(s, tid, ['l-1'], turn=True)
    conversation.items(s, tid)                  # ...read once: its log is the record from here
    real, between, go, gaps = chatlog.answered, threading.Event(), threading.Event(), []
    def slow(*a, **k): between.set(); go.wait(5); return real(*a, **k)
    def read(): gaps.extend(chatlog.missing(s, tid, conversation.items(s, tid)))
    with mock.patch.object(chatlog, 'answered', slow):
        w = threading.Thread(target=lambda: s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Sent Erin the review.'), daemon=True); w.start()
        assert between.wait(5)
        r = threading.Thread(target=read, daemon=True); r.start(); r.join(0.5)
        go.set(); w.join(5); r.join(5)
    assert not r.is_alive() and gaps == [], gaps


def test_an_answer_filed_a_beat_after_a_read_ended_its_turn_is_that_turns_words_said_once():
    """Walk 35, every Claude task: the turn said its words as a step, its session read idle a beat before their answer was filed, and a read
    ended the turn (chat_of). The answer then stood as a turn of its own under it - every paragraph drawn twice. One text, one turn: the answer
    is the words of the turn that said them, while nothing was heard after it. Invented people."""
    from taskuary import conversation, general
    s, tid = world()
    general.wait_line(s, tid, 'Post the weekend baker job', line_id='l-1'); conversation.hear(s, tid, ['l-1'], turn=True)
    conversation.items(s, tid)
    w = 'I drafted the post as one card with a tab each.\n\nThe X version is shortened to fit.'
    chatlog.step(s, tid, 'sid1', 'm1', {'k': 'said', 'text': w})
    chatlog.update(s, tid, chatlog.open_turn(s, tid)['Key'], state='done')       # ...the read that found its session idle
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, w)
    got = chatlog.read(s, tid, 'everything')['items']
    assert [x['kind'] for x in got] == ['line', 'turn'], [x['id'] for x in got]
    assert words(got[1]).count('shortened to fit') == 1 and 'text' not in got[1]
    # ...a later answer, after his next line, is still a turn of its own
    general.wait_line(s, tid, 'Thanks', line_id='l-2'); conversation.hear(s, tid, ['l-2'])
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'The X version is shortened to fit.')
    assert [x['kind'] for x in chatlog.read(s, tid, 'everything')['items']][-1] == 'turn'


def test_a_turn_whose_end_is_recorded_before_its_words_keeps_its_card_and_its_words_in_one_turn():
    """macOS CI, 2026-12-07: a turn raised its card, and its end was recorded (workerstate turn_end) a beat before its answer was filed. The
    chat log's worker wrote the chat at rest in that beat - nothing read at work - and closed the turn with the card in it; the answer then
    stood as a turn of its own under the card. Here the worker gets that beat every time: the answer is filed only once it has run. Invented post."""
    from taskuary import general
    s, tid = world()
    real = general.file_answer
    def late(*a, **k): assert chatlog.settled(10); return real(*a, **k)      # ...the beat a slow runner gave the worker, given here always
    def brain(system, user, **kw):
        s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Origin': 'agent', 'Reason': 'the post you asked for',
                      'DraftText': json.dumps({'action': 'run_tool', 'type': 'linkedin_post', 'text': 'Our AP team closed October in four days.'})})
        assert chatlog.settled(10)                                             # ...its card stands in the turn at work
        return 'The post is set up. Shall I put it on Bluesky too?'
    with mock.patch.object(general, '_selected', return_value=('api:test', 'Test', 'm')): sess = general.GeneralSession(s, tid)
    with mock.patch.object(general.llm_mod, 'build_llm', return_value=brain), mock.patch.object(general, 'file_answer', late):
        sess.send_prompt('Post on LinkedIn that we closed October in four days.')
    assert chatlog.settled(10)
    items = chatlog.read(s, tid, 'everything')['items']
    turns = [x for x in items if x['kind'] == 'turn']
    assert len(turns) == 1, [(x['id'], [c['review'] for c in x.get('cards') or []]) for x in turns]
    # ...its words are that turn's answer, kept under the card while it waits (waits_from)
    assert len(turns[0].get('cards') or []) == 1 and str(turns[0].get('answer') or '').startswith('comment-'), turns[0]


def test_an_email_card_raised_blank_and_written_in_the_same_turn_carries_its_words():
    """Walk 33 (HIPAA AI, 2026-11-30): the agent's email was raised blank and its words written a beat later, in the same turn; the card's row
    kept the blank it was raised with, so the log said a card waited that held nothing. A card's row reads its review as it is now. Invented mail."""
    from taskuary import conversation
    s, tid = world()
    conversation.hear(s, tid, turn=True)
    rid = s.add_review({'TaskId': tid, 'Kind': 'slot', 'Status': 'pending', 'Origin': 'agent', 'DraftText': ''})
    chatlog.advance(s, tid)
    assert not chatlog.get(s, tid, f'r:{rid}'), 'raised blank: no card yet - a box with no words is none'
    assert s.update_review_draft(rid, 'Hi Gail, the October close is attached.', 'run-1')
    chatlog.advance(s, tid)
    row = chatlog.get(s, tid, f'r:{rid}')
    assert (row['state'], (row.get('was') or {}).get('text')) == ('pending', 'Hi Gail, the October close is attached.'), row


@pytest.mark.no_send  # pins the hand-off road: a composer with no send
def test_a_step_held_on_a_cards_road_that_the_agent_went_on_without_ends_with_the_card_nothing_stays_pending_with_no_button():
    """Walk 24 (2026-11-25, the real Claude CLI): Post via the browser on the X card; on the way a look at the page was held, then the final
    Post; the Post stood as the card's step, he approved it and the post went up - and the look stayed pending for good, a row of a card that
    read "Posted": no button anywhere, and the task's header and rail said the agent waited on him. A step held on a card's road ends with
    that road, with its one true line. Invented posts."""
    from unittest import mock
    from taskuary import cardqueue, conversation, general, proposals, taskstate, verdicts
    s, tid = world()
    conversation.hear(s, tid, turn=True)
    x = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Origin': 'agent', 'Reason': 'the post you asked for',
                      'DraftText': json.dumps({'action': 'run_tool', 'type': 'x_post', 'text': 'We close the month in four days.'})})
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'The post is set up.')
    chatlog.read(s, tid)
    with mock.patch.object(general, 'to_agent', return_value='woke'): assert proposals.via_browser(s, x, '')['ok']
    hold = lambda what, **p: proposals.queue(s, tid, {'action': 'browser_act', 'sid': 's1', 'site': 'x.example', 'what': what, 'why': 'it is his to allow', **p}, 'agent')['reviewId']
    look = hold('Run a script on the page', args=['eval', 'document.title'], command='agent-browser eval document.title')
    post = hold('Publish your post on X', args=['click', '@e20'], command='agent-browser click @e20')
    # ...his Approve on the Post, in the order a press runs: claimed, run on the page - the card is done - and only then marked (verdicts.decide)
    assert verdicts._claim_act(s, post)
    try: assert cardqueue.done(s, tid, 'Posted on x.example') == [x]
    finally: verdicts._RUNNING.discard(post)
    assert s.get_review(post)['Status'] == 'pending', 'the press that is running is never one the card went without'
    s.decide_review(post, 'approved', None, 'owner'); cardqueue._SEEN.clear()
    rv = s.get_review(look)
    assert s.get_review(post)['Status'] == 'approved' and proposals.passed(rv) and rv['DecideNote'] == proposals.NOT_NEEDED, 'the look it went on without is over with the card'
    assert not s._rows("SELECT 1 AS x FROM review WHERE TaskId=? AND Status='pending'", (tid,)) and cardqueue.row_over(s, tid)
    assert taskstate.standing(s, tid)['waits_on'] != 'you', 'nothing waits on him'


def posts_world():
    "Alex asked for three posts; the agent raised them in one call - one card with a tab each (cardqueue.sets) - and said so."
    from taskuary import general
    s = MemoryStore()
    tid = s.create_task({'Title': 'Announce the ledger portal', 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 'owner')
    s.add_message({'TaskId': tid, 'ExternalId': 'own-1', 'Channel': 'own', 'Subject': 'Announce the ledger portal', 'FromName': 'You',
                   'BodyText': 'post about the portal on X, Reddit and LinkedIn', 'Status': 'routed'})
    ids = one_call(s, tid, [{'action': 'run_tool', 'type': t, 'text': 'The ledger portal is live.'} for t in ('x_post', 'reddit_post', 'linkedin_post')])
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Three posts are set up.')
    return s, tid, ids


def chat(s, tid):
    "The chat as the page is served it, top to bottom: each row's words, or the cards at a turn's foot as (review, status)."
    from taskuary import cardqueue
    cardqueue._SEEN.clear()
    out = []
    for x in chatlog.serve(s, tid)['items']:
        if x['kind'] == 'card': out.append([(x['review'], x['status'])]); continue
        out.append(x.get('text') or ' '.join(st.get('text') or '' for st in x.get('steps') or []))
        if x.get('cards'): out.append([(c['review'], c['status']) for c in x['cards']])
    return out


def test_a_card_stays_where_it_was_raised_whatever_comes_after_it():
    """The owner, 2026-12-01: "just cards should show where the agent needs the user" - "don't do gymnastics". X, Reddit and LinkedIn stood as
    one card in the turn that raised them. Whatever comes after - a turn's words, a turn at work, the card settled - goes under it in the order
    it came; the card is never set down anywhere else, and the next read is the same."""
    from unittest import mock
    from taskuary import general
    s, tid, (x, reddit, li) = posts_world()
    ask, card = 'post about the portal on X, Reddit and LinkedIn', lambda st: [(x, st)]       # ...the one card of the three, by its first item
    assert chat(s, tid) == [ask, 'Three posts are set up.', card('pending')]
    chatlog.put(s, tid, 'turn', 't:9', {'started': 2e9}, state='working')
    chatlog.step(s, tid, 'sid1', 'm-1', {'k': 'said', 'text': 'Looking at Reddit again.'})
    with mock.patch.object(general, 'working', return_value=True): got = chat(s, tid)
    # ...locked rules 3 and 10: while a card waits nothing of the agent's is drawn, above it or below (kept in the log, never lost)
    assert got == [ask, 'Three posts are set up.', card('pending')] and chatlog.get(s, tid, 's:sid1:m-1'), got
    chatlog.update(s, tid, 't:9', state='done')
    for r in (x, reddit, li): s.decide_review(r, 'rejected', None, 'owner')
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'All three were turned down.')
    got = chat(s, tid)
    assert got == [ask, 'Three posts are set up.', card('rejected'), 'Looking at Reddit again.', 'All three were turned down.'], got       # ...what was kept, under it
    assert chat(s, tid) == got, 'and the same on the next read: a refresh, the phone'


def test_a_card_that_waits_never_crosses_his_line_and_nothing_comes_back_over_it():
    "The 11-25 ruling holds: his line ends what is above it - a card raised before it stays above it, and the turn it starts is under the line."
    from taskuary import cardqueue, general
    s, tid, (x, reddit, li) = posts_world()
    chat(s, tid)
    chatlog.put(s, tid, 'line', 'l-2', {'text': 'Leave the posts for now - what is on my calendar?', 'at': 2e9})
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Nothing today.')
    got = chat(s, tid)
    at = got.index('Leave the posts for now - what is on my calendar?')
    assert [g for g in got[:at] if isinstance(g, list)] and got[at + 1:] == ['Nothing today.'], got


# ── A TURN'S LAST WORDS ARE ITS ANSWER (the owner, 2026-12-09: its own loop runs the turn) ─────────────────────────────────────────────
OPENING = "I'll check which calendars can be combined and whether the screenshot shows where Erin's request got stuck."
def _acp_turn(closing=''):
    "The recorded shape: one opening message, the work, the reply card raised - and its closing words, where it wrote any."
    said = lambda i, w: {'sessionUpdate': 'agent_message_chunk', 'messageId': i, 'content': {'type': 'text', 'text': w}}
    call = lambda i, name, **a: [{'sessionUpdate': 'tool_call', 'toolCallId': i, 'title': name, 'status': 'in_progress', 'rawInput': a, '_meta': {'taskuary': {'tool': name}}},
                                 {'sessionUpdate': 'tool_call_update', 'toolCallId': i, 'status': 'completed'}]
    return [said('m1', OPENING), *call('c1', 'Bash', command='pytest -q tests/test_calendar.py'), *call('c2', 'Read', file_path='shot.png'),
            *([said('m2', closing)] if closing else []), *call('c3', 'mcp__taskuary__propose_reply', text='Hi Erin - which calendar did it stop on?')]
def _trace_turn(closing=''):
    said = lambda w: {'type': 'progress', 'name': 'text', 'detail': w}
    call = lambda i, name, **a: [{'type': 'tool_call', 'name': name, 'detail': {'tool_call_id': i, 'args': a}}, {'type': 'tool_result', 'name': i, 'detail': {'tool_call_id': i, 'result': 'ok'}}]
    return [{'type': 'prompt', 'name': 'prompt_sent_to_agent', 'detail': 'go'}, said(OPENING), *call('c1', 'run', command='pytest -q tests/test_calendar.py'),
            *call('c2', 'read_file', path='shot.png'), *([said(closing)] if closing else []), *call('c3', 'propose_reply', text='Hi Erin - which calendar did it stop on?')]


def _filed(road, events, handed):
    "The turn `events` record, filed as its road files it (general._file) with what that road hands over as the answer: the turn as the chat reads it."
    import time
    from unittest import mock
    from taskuary import conversation, general
    s, tid = world()
    conversation.hear(s, tid, turn=True)
    with mock.patch.object(general, '_selected', return_value=('api:test', 'Test', 'm')): sess = general.GeneralSession(s, tid)
    try:
        for e in events: chatlog.feed(s, tid, sess.sid or '', road, e)
        sess._file(handed, [], time.time())
    finally: sess.close()
    return chatlog.read(s, tid, 'summary')['items'][-1]


@pytest.mark.parametrize('road,turn', [('acp', _acp_turn), ('trace', _trace_turn)])
def test_a_turns_own_words_are_its_answer_each_drawn_once(road, turn):
    """A turn ends when its model stops, and what it said is its answer - drawn once, where it said it. Words after its work began stand under
    the opening; a road that hands over both keeps both; and an opening with nothing after it is all it said: nothing is put in its mouth."""
    closing = 'Two calendars combine today, and the draft asks Erin which one it stopped on.'
    assert words(_filed(road, turn(closing), closing)).count(closing) == 1
    assert words(_filed(road, turn(closing), f'{OPENING}\n\n{closing}')) == f'{OPENING}\n\n{closing}', 'a road that hands over both keeps both'
    assert words(_filed(road, turn(), OPENING)) == OPENING, 'nothing else was said: its words are never thrown away, and none are added'
    said_only = [e for e in turn() if e.get('sessionUpdate') == 'agent_message_chunk' or e.get('name') == 'text']
    assert words(_filed(road, said_only, OPENING)) == OPENING, 'a turn that did no work said its answer'


def test_every_turn_set_done_says_when_it_ended():
    """His live task, 2026-12-02: a turn ended by the next one, or split by what came in while it worked, stood done with no `ended` - every
    writer that ends a turn row stamps when."""
    from taskuary import conversation
    s, tid = world()
    conversation.hear(s, tid, turn=True)
    first = chatlog._live(s, tid)
    chatlog.put(s, tid, 'arrival', 'm:1', {'at': time.time() + 1, 'text': 'a mail came in while it worked'})       # ...the turn goes on under it
    conversation.hear(s, tid, turn=True)                                                                       # ...and the next turn begins
    rows = s._rows("SELECT Key, State, Body FROM chatlog WHERE TaskId=? AND Kind='turn' ORDER BY Id", (tid,))
    done = [r for r in rows if r['State'] == 'done']
    # ...the part that went on under the mail did nothing there: the turn that begins is that part (_heard), at work under the mail
    assert first['Key'] in [r['Key'] for r in done] and rows[-1]['State'] in chatlog.LIVE and len(rows) == 2, rows
    assert all(json.loads(r['Body']).get('ended') for r in done), rows


def test_two_turns_begun_in_one_tick_of_the_clock_are_two(monkeypatch):
    """Windows CI (Python 3.12, a clock that ticks in milliseconds): the next turn began in the tick the first did, its key was the first's,
    and it was never heard - the turn split by an arrival stood "starting" for good."""
    from taskuary import conversation
    s, tid = world()
    monkeypatch.setattr(time, 'time_ns', lambda: 1_796_265_092_033_513_700)
    conversation.hear(s, tid, turn=True)
    chatlog.put(s, tid, 'arrival', 'm:1', {'at': time.time() + 1, 'text': 'a mail came in while it worked'})
    conversation.hear(s, tid, turn=True)
    rows = s._rows("SELECT State FROM chatlog WHERE TaskId=? AND Kind='turn' ORDER BY Id", (tid,))
    assert [r['State'] for r in rows][-1] in ('starting', 'working') and [r['State'] for r in rows][0] == 'done', rows


def test_the_card_queued_behind_the_first_comes_at_the_foot_of_the_same_turn_never_under_a_new_one():
    """The fold walk, 2026-12-02 (the owner: "no typing above or below cards while waiting"): the agent raised a letter to Erin, then one to
    Gail queued behind it; his Don't send on Erin's brought Gail's to the foot - and the turn at work was closed there and went on in a new row
    under Gail's card, "working · Thinking..." under a card that waited. The turn is one turn: the card it raised comes at its foot, in it."""
    from taskuary import cardqueue
    s, tid = world()
    chatlog.put(s, tid, 'turn', 't:1', {'started': 1.0}, state='working')
    chatlog.step(s, tid, 'sid1', 'call-1', {'k': 'tool', 'name': 'propose', 'what': 'Write Erin'}, state='in_progress')
    mail = lambda who: {'TaskId': tid, 'Status': 'pending', 'Kind': 'action', 'Origin': 'agent',
                        'DraftText': json.dumps({'action': 'send_email', 'to': f'{who}@northwind.example', 'subject': 'Plans', 'text': f'Hi {who}, the plans.'})}
    one = s.add_review(mail('erin')); chatlog.advance(s, tid)
    chatlog.step(s, tid, 'sid1', 'call-2', {'k': 'tool', 'name': 'propose', 'what': 'Write Gail'}, state='in_progress')
    two = s.add_review(mail('gail')); cardqueue.keep_queued(s, cardqueue.state(s, tid)); chatlog.advance(s, tid)
    assert cardqueue.waited(s, tid, two), 'the second waited behind the first'
    s.decide_review(one, 'rejected', None, 'owner'); chatlog.advance(s, tid)
    items = chatlog.read(s, tid, 'everything')['items']
    assert [x['kind'] for x in items] == ['turn'], [(x['kind'], x.get('id'), x.get('state')) for x in items]
    assert [(c['review'], c['status']) for c in items[0]['cards']] == [(one, 'rejected'), (two, 'pending')], items[0]['cards']
    assert items[0]['id'] == 't:1' and items[0].get('state') in ('working', 'starting', None), 'the turn at work is still the turn at work'


def test_the_chats_read_says_the_tasks_status_with_the_card_it_draws():
    """The recorded re-walk, 2026-12-02: for 0.4 s after a card was raised the chat drew it waiting while the rail and the header, read apart,
    said "agent working". The chat's read carries the task's status as that same read finds it: a card it draws waiting is his move in it."""
    from taskuary import conversation, general
    s, tid = world()
    conversation.hear(s, tid, turn=True)
    held = chatlog.serve(s, tid, 'everything')                # ...the list his page holds, the turn at work
    assert 'State' not in held, 'a first read rides with the task read, which says the status'
    one_call(s, tid, [{'action': 'run_tool', 'type': 'x_post', 'text': 'We close the month in four days.'}])
    chatlog.advance(s, tid)                                   # ...a filed card no call waits at is drawn by the filing's own pass (advance_soon)
    s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'One post, on its card.')
    got = chatlog.serve(s, tid, 'everything', held['rev'])
    assert any(c.get('status') == 'pending' for x in got['items'] for c in ([x] if x['kind'] == 'card' else x.get('cards') or [])), got['items']
    assert got['State']['on_you'] and not got['State']['working'], got['State']


def test_a_tabs_sign_in_step_settled_with_its_card_is_never_drawn_again_as_a_card_of_its_own():
    """Walk 4 (2026-12-03): the Mastodon tab's sign-in step was pressed on the card; once its last tab settled, the step was drawn again under it
    as its own "Done" card. A step stands on the card it belongs to - a tab of a settled card too - never as a card of its own."""
    s, tid = world()
    tabs = one_call(s, tid, [{'action': 'run_tool', 'type': t, 'text': 'The export rounds to cents.'} for t in ('x_post', 'mastodon_post')])
    chatlog.advance(s, tid)
    step = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Origin': 'agent', 'Reason': 'Sign in to Mastodon',
                         'DraftText': json.dumps({'action': 'page_step', 'card': tabs[1], 'text': 'Sign in to Mastodon'})})
    for r in tabs: s.decide_review(r, 'approved', None, 'owner')
    s.decide_review(step, 'approved', None, 'owner')
    chatlog.advance(s, tid); chatlog.advance(s, tid)
    assert not chatlog.get(s, tid, f'r:{step}'), [(x['kind'], x['id']) for x in chatlog.read(s, tid, 'everything')['items']]


def test_a_card_come_up_from_the_queue_after_the_turn_began_leaves_the_turn_whole_above_it():
    """CI under load, 2026-12-04: his line set aside the card that waited; the one queued behind it came up, and the chatlog worker wrote its
    row a beat after the turn his line began. The turn was cut there and went on under the card - where nothing of the agent's is drawn - so
    his line read with no turn at work under it. Written before or after the turn's row, the card stands under the whole turn. Invented people."""
    from taskuary import cardqueue
    s, tid = world()
    chatlog.put(s, tid, 'line', 'l-two', {'text': 'Actually, the Quay.', 'at': time.time()})
    chatlog.put(s, tid, 'turn', 't:1', {'started': time.time(), 'ended': None, 'text': ''}, state='working')
    rid = s.add_review({'TaskId': tid, 'Kind': 'slot', 'Status': 'pending', 'DraftText': 'Ray - call me about the Quay.', 'Reason': 'your email',
                        'Deliver': json.dumps({'channel': 'email', 'to': ['ray@northwind.example'], 'cc': [], 'subject': 'Venues'})})
    assert chatlog.settled()                                                                 # ...the pass its raise queued is through: the worker writes nothing under the rest
    chatlog.forget(s, tid, f'r:{rid}')                                                       # ...not on his screen: it waited behind another
    s.audit('review', rid, cardqueue.QUEUED, 'taskuary', 'system', {'behind': None})        # ...which is settled now, so it comes up
    chatlog.put(s, tid, 'card', f'r:{rid}', {'id': f'r:{rid}', 'kind': 'card', 'review': rid, 'what': 'slot'}, state='pending', src=f'review:{rid}')
    turns = s._rows("SELECT Key, State FROM chatlog WHERE TaskId=? AND Kind='turn' ORDER BY Id", (tid,))
    assert [(t['Key'], t['State']) for t in turns] == [('t:1', 'working')], turns
    assert [r['Key'] for r in s._rows("SELECT Key FROM chatlog WHERE TaskId=? AND Parent IS NULL ORDER BY Id", (tid,))] == ['l-two', 't:1', f'r:{rid}']


def test_a_card_and_the_turn_written_beside_it_never_split_that_turn_whatever_the_interleaving():
    """CI, 2026-12-04, a routine's run: the card its step raised was placed by the chatlog's advance while the run wrote its turn's row - its
    place read as no turn begun, the turn's row written, then the card went in loose under the turn at work, cutting it there: its words stood
    under the card and its first part said nothing. Where a card stands and its row are one step. Invented people."""
    import threading
    s, tid = world()
    rid = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Reason': 'write the AP export for Erin',
                        'DraftText': json.dumps({'action': 'run_tool', 'type': 'smb_write', 'path': 'exports/ap.csv'})})
    chatlog.forget(s, tid, f'r:{rid}')
    real, ran = chatlog._foot_turn, []
    def foot(*a, **k):
        got = real(*a, **k)                         # ...its place read: no turn yet; the run writes its turn's row on another thread now
        ran.append(t := threading.Thread(target=lambda: chatlog.put(s, tid, 'turn', 'run:1:1', {'started': time.time(), 'ended': None, 'text': ''},
                                                                    state='working'), daemon=True))
        t.start(); t.join(.3)
        return got
    with mock.patch.object(chatlog, '_foot_turn', foot): chatlog.advance(s, tid)
    for t in ran: t.join(5)
    turns = s._rows("SELECT Key, State FROM chatlog WHERE TaskId=? AND Kind='turn' ORDER BY Id", (tid,))
    assert [(t['Key'], t['State']) for t in turns] == [('run:1:1', 'working')], turns


@pytest.mark.timeout(60)
def test_his_press_reads_under_way_on_its_card_from_its_claim_until_its_act_comes_back():
    """Eval round 2, both engines: a restart between a held Submit and his press - its press opened the page again before it clicked, and the
    card stood waiting, lit, until the act came back. His press is under way on its card from the moment it is claimed, on whatever road it
    came (the desk, the phone), and the task is told then - not only once the act is over (locked rule 2: working while it runs)."""
    import threading
    from taskuary import browsergate, conversation, general, proposals, verdicts
    s, tid = world()
    rid = proposals.queue(s, tid, {'action': 'browser_act', 'sid': 's1', 'site': 'portal.vendor.example', 'what': 'Submit the registration',
                                   'why': 'he asked to review it first', 'args': ['click', '@e9'], 'command': 'agent-browser click @e9'}, 'agent')['reviewId']
    chatlog.advance(s, tid)
    def state():
        cards = [c for x in conversation.items(s, tid)['items'] for c in ([x] if x['kind'] == 'card' else x.get('cards') or [])]
        return next(((c.get('view') or {}).get('state') for c in cards if c.get('review') == rid), None)
    assert state() == 'pending'
    running, let_go, told = threading.Event(), threading.Event(), []
    def perform(store, t, p, run=None): running.set(); let_go.wait(10); return {'performed': 'clicked Submit registration'}
    poke = s._poke
    with mock.patch.object(browsergate, 'perform', perform), mock.patch.object(general, 'to_agent', return_value='woke'), \
         mock.patch.object(s, '_poke', side_effect=lambda *k, **kw: (told.append(kw.get('review_id')), poke(*k, **kw))):
        press = threading.Thread(target=lambda: verdicts.decide(s, s.get_review(rid), 'approve', None, None, 'owner'), daemon=True)
        press.start()
        assert running.wait(10), 'the act never ran'
        try:
            assert rid in told, 'the task was not told his press began'
            assert state() == 'pressed', 'his press is not drawn under way on its card while its act runs'
        finally: let_go.set(); press.join(10)
    assert not verdicts.pressing(rid) and state() != 'pressed'


# A VIEW WHOSE ANSWER IS LONG IS DRAWN WHOLE (the bakery demo, 2026-12-05): `show`'s answer was capped like any tool's output - its head and
# tail around "…" - so a plot of more than 3,000 characters (a heatmap's 84 cells) lost the middle of its spec and stood as a folded step
def test_a_long_view_rides_whole_in_the_chat_while_its_turn_works_and_once_it_is_done():
    from taskuary import viewspec
    s, tid = world()
    rows = [{'day': d, 'hour': h, 'orders': 10 + i} for i, (d, h) in enumerate((d, h) for d in 'MTWRFSU' for h in range(7, 19))]
    said = viewspec.shown({'root': 'a', 'elements': {'a': {'type': 'plot', 'props': {'title': 'Orders by day and hour', 'spec': {
        'data': {'values': rows}, 'mark': 'rect', 'encoding': {'x': {'field': 'hour', 'type': 'ordinal'}, 'y': {'field': 'day', 'type': 'ordinal'},
                                                              'opacity': {'field': 'orders', 'type': 'quantitative'}}}}}}})
    assert len(said) > 2 * chatlog.OUT_N
    chatlog.put(s, tid, 'turn', 't:1', {'started': time.time()}, state='working')
    assert chatlog.shown(s, tid, said)
    def drawn():
        [t] = [x for x in chatlog.read(s, tid, 'summary')['items'] if x['kind'] == 'turn']
        [st] = [x for x in t['steps'] if x.get('name') == 'show']
        return json.loads(st['output'].partition(viewspec.MARK)[2])      # ...as the page reads it (viewSpec.specIn)
    assert drawn()['elements']['a']['props']['spec']['data']['values'] == rows, 'at work'
    s.add_comment(tid, 'assistant', 'assistant_agent', 'The busiest hour is Saturday morning.')
    assert drawn()['elements']['a']['props']['spec']['data']['values'] == rows, 'its turn over'


def test_a_card_in_the_chat_carries_its_own_rows_so_the_page_draws_it_from_the_chat_alone():
    """One transcript, pass 1 (the closing walk, 2026-12-05: a settled card was gone from the chat for 3.3 s - the page drew it from the
    task's reviews, a second read that lagged the chat's): every card the chat lists carries its reviews as they stand, each with its view,
    waiting and settled alike. Invented people."""
    s, tid = world()
    chatlog.put(s, tid, 'turn', 't:1', {'started': time.time()}, state='working')
    rid = s.add_review({'TaskId': tid, 'Status': 'pending', 'Kind': 'action', 'DraftText': json.dumps({'action': 'send_email', 'to': 'gail@northwind.example', 'subject': 'Agenda', 'text': 'Below.'})})
    def card():
        from taskuary import cardqueue
        cardqueue._SEEN.clear(); chatlog.advance(s, tid)
        return next(c for x in chatlog.serve(s, tid)['items'] for c in ([x] if x['kind'] == 'card' else x.get('cards') or []) if c.get('review') == rid)
    c = card()
    assert (c['row']['ReviewId'], c['row']['Status'], c['view']['state']) == (rid, 'pending', 'pending') and c['rows'] == [], c
    s.decide_review(rid, 'rejected', None, 'owner')
    c = card()
    assert (c['status'], c['row']['Status'], c['view']['mark']) == ('rejected', 'rejected', 'dismissed'), c


@pytest.mark.parametrize('road', ['claude log', 'acp'])
@pytest.mark.parametrize('went', [True, False])
def test_a_held_call_his_press_did_reads_as_his_press_went_never_as_the_hook_error(road, went):
    """The coordinator's live shape, 2026-12-06: his press pushed the branch, Taskuary answered the held `git push` with its own "Not run by you -"
    (gate.press_did), the CLI flagged that answer an error - and the chat drew the push that went as FAILED. Read at the one place a step's
    state is written (chatlog.step), on every road: done where his press went, failed only where the act failed."""
    from taskuary import gate
    s, tid = world()
    chatlog.put(s, tid, 'turn', 't:1', {'started': 1.0}, state='working')
    said = gate.press_did('`git push -u origin fix`', ' * [new branch] fix -> fix' if went else 'remote: denied', failed=not went)
    if road == 'claude log':
        chatlog.steps_of(s, tid, 'sid1', [{'k': 'tool', 'name': 'Bash', 'args': {'command': 'git push -u origin fix'}, 'status': 'failed',
                                          'output': f'PreToolUse:Bash hook error: {said}'}])
    else:
        chatlog.feed(s, tid, 'sid1', 'acp', {'sessionUpdate': 'tool_call', 'toolCallId': 'c1', 'title': 'git push -u origin fix', 'kind': 'execute', 'status': 'pending'})
        chatlog.feed(s, tid, 'sid1', 'acp', {'sessionUpdate': 'tool_call_update', 'toolCallId': 'c1', 'status': 'failed',
                                             'content': [{'type': 'content', 'content': {'type': 'text', 'text': said}}]})
    [st] = chatlog.read(s, tid, 'everything')['items'][0]['steps']
    assert st['status'] == ('completed' if went else 'failed'), st


def test_a_read_of_a_task_writes_nothing_a_handed_step_raises_no_card_there_and_what_came_in_is_the_writers():
    """One transcript, pass 2 (AGENT-MATRIX flaw 13): reading a task wrote its chat - the first open caught the log up, and that pass raised the
    card of a step handed to him on a page (pagestep.sync) and appended mail. A read draws what was written; the card of a step is raised where
    the step is asked (workerstate.record), and what came in is written by the one worker its own write queued."""
    from taskuary import browserview, workerstate
    s, tid = world()
    chatlog.put(s, tid, 'turn', 't:1', {'started': 1.0}, state='done')
    # ...a step on a page recorded on its own (an older build, another process) - its card was never raised where it was asked
    s.add_worker_event({'TaskId': tid, 'Sid': 'sid1', 'Kind': 'input_needed', 'RequestId': f'{browserview.TURN_PREFIX}pay', 'Text': 'Pay the invoice', 'Source': 'api'})
    reviews = lambda: s._rows('SELECT ReviewId FROM review WHERE TaskId=?', (tid,))
    rows = lambda: s._rows('SELECT Id, State, Body FROM chatlog WHERE TaskId=? ORDER BY Id', (tid,))
    before = rows()
    chatlog.serve(s, tid); chatlog.serve(s, tid, 'everything')
    assert reviews() == [] and rows() == before, 'a read wrote nothing: no card raised, no row written'
    # ...where the step IS asked, its card is raised once
    workerstate.record(s, tid, 'sid1', 'input_needed', f'{browserview.TURN_PREFIX}fill', 'Fill the form', source='taskuary')
    assert len(reviews()) == 2, 'each step asked has its card, raised where it was asked'


def test_the_landing_card_is_a_row_written_where_it_was_raised_and_stays_there_on_every_read():
    """One transcript, pass 2 (flaw 11): the landing question had no row - every read placed it again by the clock (chatlog._land), in the
    newest turn begun by its second, so his line and the turn it began within that second took the card down into the next turn on a reload."""
    from taskuary import landing
    s, tid = world()
    t0 = time.time()
    chatlog.put(s, tid, 'turn', 't:1', {'started': t0 - 5}, state='working', at=t0 - 5)
    chatlog.step(s, tid, 'sid1', 'call-1', {'k': 'tool', 'name': 'propose_land', 'what': 'Raise the landing'}, state='completed')
    landing._save(s, tid, {'start': 'abc', 'cwd': '.', 'base': 'master', 'proposal': {'how': 'pr', 'why': 'ship it', 'at': time.strftime('%Y-%m-%d %H:%M:%S'), 'raised': time.time()}})
    chatlog.advance(s, tid)
    where = lambda: [(x['id'], c['after']) for x in chatlog.read(s, tid, 'everything', catch=False)['items'] if x['kind'] == 'turn' for c in x['cards'] if c.get('what') == 'land']
    assert where() == [('t:1', 's:sid1:call-1')], 'a row of its own, in the turn that raised it'
    landing.pass_over(s, tid, time.time() + 1)                   # ...his line moved the chat past it, and the turn it began came that same second
    chatlog.put(s, tid, 'line', 'l-2', {'text': 'Leave it for now, Erin will look first'})
    chatlog.put(s, tid, 'turn', 't:2', {'started': time.time()}, state='working')
    chatlog.advance(s, tid)
    assert where() == [('t:1', 's:sid1:call-1')], 'on every read after, where it was raised - never moved into the next turn'
    [c] = [c for x in chatlog.read(s, tid, catch=False)['items'] if x['kind'] == 'turn' for c in x['cards']]
    assert c['status'] == 'passed', 'and its state is its own row, written in place'


def test_a_cards_place_is_written_on_its_row_once_and_never_changes():
    """One transcript, pass 3: a card's place was worked out at every read from steps and clocks (chatlog._read `after`), a card that came up
    from the queue was deleted and put again under the turn written after it (_under_it), and one raised before its turn's row was taken into
    that turn when its answer was filed (_adopt). Its place is written on its row as it is put; its row never moves - the store refuses it."""
    import sqlite3
    s, tid = world()
    chatlog.put(s, tid, 'turn', 't:1', {'started': 1.0}, state='working')
    chatlog.step(s, tid, 'sid1', 'call-1', {'k': 'tool', 'name': 'shell', 'what': 'Run the deploy'}, state='in_progress')
    rid = s.add_review({'TaskId': tid, 'Status': 'pending', 'Kind': 'action', 'DraftText': json.dumps({'action': 'shell_act', 'sid': 'sid1', 'command': 'fly deploy', 'what': 'Deploy the portal'})})
    chatlog.advance(s, tid)
    row = lambda: s._one('SELECT Id, Parent, Body FROM chatlog WHERE TaskId=? AND Key=?', (tid, f'r:{rid}'))
    first = row()
    assert json.loads(first['Body'])['after'] == 's:sid1:call-1', 'its place is on its row, written as it was put'
    with pytest.raises(sqlite3.DatabaseError):
        with s.lock: s.cx.execute('UPDATE chatlog SET Parent=NULL WHERE Id=?', (first['Id'],))
    s.decide_review(rid, 'approved', None, 'owner'); chatlog.advance(s, tid)
    chatlog.update(s, tid, 't:1', state='done', text='Deployed.')
    assert (row()['Id'], row()['Parent']) == (first['Id'], first['Parent']), 'pressed and the turn ended: the same row, the same place'
    # ...a card raised before any turn row (the API road), then the answer filed: the card stays where it was raised, loose at the foot
    loose = s.add_review({'TaskId': tid, 'Status': 'pending', 'Kind': 'action', 'DraftText': json.dumps({'action': 'send_email', 'to': 'erin@northwind.example', 'subject': 'Live', 'text': 'It is live.'})})
    chatlog.put(s, tid, 'line', 'l-2', {'text': 'Tell Erin it is live'})
    chatlog.advance(s, tid)
    before = s._one('SELECT Id, Parent FROM chatlog WHERE TaskId=? AND Key=?', (tid, f'r:{loose}'))
    chatlog.answered(s, tid, 91, 'assistant', 'The email to Erin is ready for your Send.', time.strftime('%Y-%m-%d %H:%M:%S'))
    assert s._one('SELECT Id, Parent FROM chatlog WHERE TaskId=? AND Key=?', (tid, f'r:{loose}')) == before, 'never taken into the turn filed after it'


@pytest.mark.parametrize('road', ['streamed', 'filed only', 'more filed than streamed'])
def test_the_agents_words_are_written_once_and_a_step_is_never_its_prose_said_again(road):
    """One transcript, pass 4 (a Claude-road task, live: the turn's closing words "The branch is now on GitHub ... nothing is left on this
    task." were the turn's `text` AND its last step's text in /conversation - drawn twice). Each word the agent says is one row, written once:
    what streamed as it came, and of the filed answer only what that did not say - never the answer again beside its steps."""
    from taskuary import conversation
    s, tid = world()
    closing = 'The `ledger-fix` branch is now on GitHub, and Erin has the link. Nothing is left on this task.'
    chatlog.put(s, tid, 'turn', 't:1', {'started': 1.0}, state='working')
    chatlog.step(s, tid, 'sid1', 'call-1', {'k': 'tool', 'name': 'shell', 'what': 'git push origin ledger-fix', 'status': 'completed'})
    if road != 'filed only': chatlog.step(s, tid, 'sid1', 'm-1', {'k': 'said', 'text': closing})
    filed = closing + ('\n\nThe review is on Gail.' if road == 'more filed than streamed' else '')
    chatlog.answered(s, tid, 91, 'assistant', filed, time.strftime('%Y-%m-%d %H:%M:%S'))
    [t] = [x for x in conversation.items(s, tid)['items'] if x['kind'] == 'turn']
    said = [st['text'] for st in t['steps'] if st.get('k') == 'said']
    served = json.dumps(t)
    assert served.count('Nothing is left on this task.') == 1, f'said once, as one row: {served}'
    assert 'text' not in t and 'tail' not in t, 'the turn carries no second copy of its words'
    assert ''.join(said).count('The review is on Gail.') == (road == 'more filed than streamed'), 'what only the answer said is its own row'
    assert all(st.get('k') != 'said' for st in t['steps'][:1]), 'a step is a tool call'


# ── ONE PRESS, ONE PASS OF THE WORKER ─────────────────────────────────────────────────────────────────────────────────────────────────────
from tests.processing.test_presses_count_statements import OWNER, c as _client, desk, home, restarted  # noqa: E402,F401 - the shared home


@pytest.mark.timeout(300)              # ...the press-count file's filled home, as its own tests mark it (~20-60 s on Windows)
@pytest.mark.parametrize('verb', ['send', 'approve'])
def test_a_card_press_is_one_pass_of_the_chat_log_worker(desk, monkeypatch, verb):
    """His press writes its card three times (the claim, the settle, the filing's end): each queued the chat log's worker as it landed, so the
    worker took the first before the press had committed - judging what was not written yet - and ran again for the rest, reading it all twice."""
    s, tid, rids, *_ = desk
    assert chatlog.settled(30)
    passes, job = [], chatlog._job
    monkeypatch.setattr(chatlog, '_job', lambda st, t, whole: (passes.append((t, whole)), job(st, t, whole))[1])
    body = {'verb': 'approve', **({'final_text': 'Hi Erin - the close is done. Alex'} if verb == 'send' else {})}
    _client.post(f'/api/reviews/{rids[verb]}/decide', headers=OWNER, json=body).raise_for_status()
    assert chatlog.settled(30)
    assert [p for p in passes if p[0] == tid] == [(tid, True)], f'one press ran the worker {passes}'


def test_a_run_that_ended_is_over_and_taskuary_says_nothing_of_its_job_under_it():
    """The owner, 2026-12-09, of "ran on this and left without finishing it": "we should never ever have that". A coding run that stopped, and one
    a restart cut, are at rest with no note of Taskuary's under them - the cut's own line is the one thing said, once."""
    from taskuary import general
    from taskuary.sessionrecord import NOTE_ACTOR
    from taskuary.store import MemoryStore
    from taskuary.testing import Factory
    def notes(cut):
        s = MemoryStore(); tid = Factory(s).task('Comment the totals function', kind='coding')
        s.update_run(s.start_run(tid, 'codex', 'Comment the totals function', 'owner'), {'Status': 'stopped'}, finished=True)
        if cut: s.add_comment(tid, NOTE_ACTOR, general.ASSISTANT_TYPE, general.CUT_ON.strip('_'))
        chatlog.rest(s, tid)
        return [r['Key'] for r in s._rows("SELECT Key FROM chatlog WHERE TaskId=? AND Kind='note'", (tid,))]
    assert notes(False) == [] and len(notes(True)) == 1


def test_the_status_and_the_drawn_cards_agree_on_a_task_a_strangers_words_hold():
    """A chat line from a number he never wrote to: its agent drafted a reply, the chat drew no card (a stranger's hold draws none until
    Trust, by origin's judgement) and the header read "waiting for your input" (the state asked the hold tag instead) - a status with nothing
    of his to press under it. Both read the one fact now: held."""
    from taskuary import agenttools, capabilities, origin, taskstate, wrapup
    from taskuary.store import MemoryStore
    s = MemoryStore()
    tid = s.create_task({'Title': 'How you feeling?', 'Kind': 'general', 'Status': 'in_progress'}, 'triage')
    s.add_message({'ExternalId': 'w-1', 'ConversationId': 'whatsapp:15550100100@s.whatsapp.net', 'Channel': 'whatsapp', 'SourceName': 'WhatsApp',
                   'FromName': 'Erin Blake', 'FromEmail': '15550100100@s.whatsapp.net', 'SentAt': '2026-12-09 09:00:00', 'BodyText': 'How you feeling?',
                   'Status': 'routed', 'TaskId': tid})
    doors = {'reply': lambda t, text, to='', files=(), **who: wrapup.agent_reply(s, t, text, files=files, to=to, **who)}
    agenttools.call(s, tid, 'propose', {'kind': 'reply', 'text': 'Doing well, thanks - you?'}, doors)
    chatlog.advance(s, tid)
    assert origin.keeps_him(s, tid) and not s.get_task(tid).get('Tags')             # held by who wrote, with no tag saying so
    drawn = [c for x in chatlog.serve(s, tid)['items'] for c in ([x] if x['kind'] == 'card' else x.get('cards') or [])
             if (c.get('status') or c.get('state')) in ('pending', 'offer')]
    with mock.patch.object(capabilities, 'can_send_draft', lambda *a: True): key = taskstate.status(s, s.get_task(tid))['key']
    assert (drawn, key) == ([], 'held'), (drawn, key)


# THE CHAT IS A PIPE FOR THE AGENT'S WORDS (the owner, 2026-12-10: "never reinterpret or mess with agent output"): on every road - an ACP
# stream (Codex, OpenCode), a trace stream (Claude CLI stream-json, Codex JSONL, the API loop: GeneralSession._remember_trace), an answer
# filed with no stream, an answer comment - what it said is stored once and served byte for byte: no path rewritten, no sentence it repeated
# dropped, no code block reflowed, nothing cut at a length. Invented people.
PIPED = '\n\n'.join([
    r'The brief is at C:\Users\alex\AppData\Local\Temp\home\scratch\outputs\TQ-0001\Brief.txt and the plan at C:\work\plan.md.',
    'Everything else is under /home/alex/.taskuary/scratch/outputs/TQ-0001/ and /home/alex/notes.md.',
    'Open [the brief](<C:/Users/alex/scratch/outputs/TQ-0001/Brief.txt>) or read https://payworth.example/pricing?plan=team#tiers.',
    "Run this:\n\n```powershell\n& 'C:\\Users\\alex\\scratch\\outputs\\TQ-0001\\run_once.ps1'\n    \ncat /home/alex/notes.md   # [x](y)\n```",
    'Payworth is cheaper. Payworth is cheaper.', 'Payworth is cheaper. Trainly has more seats.', 'Payworth is cheaper. Trainly has more seats.',
    ' '.join(f'Line {i} of the vendor comparison for Erin, kept whole.' for i in range(120))])


def _acp_road(s, tid):
    for i in range(0, len(PIPED), 700):
        chatlog.feed(s, tid, 'r1', 'acp', {'sessionUpdate': 'agent_message_chunk', 'messageId': 'm1', 'content': {'type': 'text', 'text': PIPED[i:i + 700]}})
    turnend.file(s, tid, 'r1', 'acp', PIPED, answer=True)
def _trace_road(s, tid):
    from types import SimpleNamespace
    from taskuary.general import GeneralSession
    me = SimpleNamespace(store=s, task_id=tid, sid='r1', trace=[], trace_revision=0, busy=False, _trace_detail=GeneralSession._trace_detail)
    GeneralSession._remember_trace(me, 'prompt', '', 'Compare the vendors')
    GeneralSession._remember_trace(me, 'progress', 'text', PIPED)
    turnend.file(s, tid, 'r1', 'api', PIPED, answer=True)
def _filed_road(s, tid): turnend.file(s, tid, 'r1', 'api', PIPED, answer=True)
def _comment_road(s, tid):
    from taskuary import general
    s.add_comment(tid, 'agent', general.ASSISTANT_TYPE, PIPED); chatlog.logged(s, tid)


@pytest.mark.parametrize('road', (_acp_road, _trace_road, _filed_road, _comment_road), ids=lambda f: f.__name__.strip('_'))
def test_what_the_agent_said_is_stored_once_and_served_byte_for_byte(road):
    from taskuary import conversation
    s, tid = world(); conversation.hear(s, tid, turn=True)
    road(s, tid); chatlog.flush(s, tid)
    said = [x['text'] for t in chatlog.serve(s, tid, 'everything')['items'] if t['kind'] == 'turn' for x in t['steps'] if x['k'] == 'said']
    assert said == [PIPED], [len(x) for x in said]


# F3 (docs/plans/plan-check.md): THE CARD WORKER HELD THE STORE'S ONE LOCK FOR ITS WHOLE PASS - a pass on any task stalled every task's read
# for as long as it ran (a pass of 8 s made GET /conversation take 8 s). A pass takes the lock per write; a read never waits on it. The pass is
# held on an Event until every read has answered - one that waited on it would answer only once the hold ran out and the pass went on
@pytest.mark.timeout(60)
def test_a_read_and_the_rail_walk_never_wait_on_a_worker_pass(monkeypatch):
    import threading
    from fastapi.testclient import TestClient
    from taskuary import cardqueue, server
    s = MemoryStore()
    a, b = (s.create_task({'Title': f'Vendor review for {n}', 'Kind': 'general', 'Status': 'in_progress'}, 'owner') for n in ('Erin', 'Gail'))
    in_pass, release, went_on, state = threading.Event(), threading.Event(), threading.Event(), cardqueue.state
    def stalled(store, tid, *x, **k):
        if threading.current_thread() is chatlog._SOON_T[0] and int(tid) == a and not in_pass.is_set():
            in_pass.set(); release.wait(10); went_on.set()
        return state(store, tid, *x, **k)
    with mock.patch.object(server, 'store', s):
        c = TestClient(server.app)
        for t in (a, b): c.get(f'/api/tasks/{t}/conversation')
        c.post('/api/walk/next', json={'light': True}); assert chatlog.settled()
        monkeypatch.setattr(cardqueue, 'state', stalled)
        chatlog.advance_soon(s, a); assert in_pass.wait(5), 'the worker never began its pass'
        try:
            for name, go in (('another task', lambda: c.get(f'/api/tasks/{b}/conversation')), ('its own task, polled', lambda: c.get(f'/api/tasks/{a}/conversation', params={'rev': 'x'})),
                             ('the rail walk', lambda: c.post('/api/walk/next', json={'light': True}))):
                r = go()
                assert r.status_code == 200, (name, r.text[:200])
                assert not went_on.is_set(), f'{name} waited on the worker pass'
        finally: release.set()
    assert chatlog.settled(5)


# F1 (docs/plans/plan-check.md): THE WORKER SURVIVES AN ERROR AND KEEPS ITS JOB - a pass that raised was a log line (_safe) and its job, already
# taken off the queue, was gone: the review stood pending, the header said "approve", and no card was ever drawn
@pytest.mark.timeout(60)
def test_a_pass_that_fails_is_run_again_and_the_worker_lives(monkeypatch):
    s, tid = world()
    assert chatlog.settled()
    real, calls = chatlog._advance, []
    def once(store, t):
        calls.append(t)
        if len(calls) == 1: raise RuntimeError('the pass broke under its first card')
        return real(store, t)
    monkeypatch.setattr(chatlog, '_advance', once)
    rid = s.add_review({'TaskId': tid, 'Kind': 'slot', 'Status': 'pending', 'DraftText': 'Paula - the numbers are attached.',
                        'Reason': 'your email - send it when you are ready', 'Deliver': json.dumps({'channel': 'email', 'to': ['paula@northwind.example'], 'cc': []})})
    assert chatlog.settled(5) and len(calls) >= 2, f'the pass that failed was never run again: {len(calls)} pass(es)'
    assert chatlog._SOON_T[0].is_alive(), 'the worker died of one error'
    assert chatlog.get(s, tid, f'r:{rid}'), 'the card of the review has no row'
    # ...and a job that fails every time is given up, never spun: the worker is there for the next task
    monkeypatch.setattr(chatlog, '_advance', lambda *a: (_ for _ in ()).throw(RuntimeError('poison')))
    del calls[:]; chatlog.advance_soon(s, tid); assert chatlog.settled(5) and chatlog._SOON_T[0].is_alive() and not chatlog._TRIES
    # ...AND SAID IN ITS CHAT, ONCE (gap-review-3: a log line only - his card stood undrawn and nothing said why): Taskuary's note, with the way on
    said = lambda: [c['Body'] for c in s.list_comments(tid) if 'poison' in str(c['Body'])]
    assert said() and "cards" in said()[0] and 'tries again' in said()[0], f'a pass given up is only logged: {said()}'
    chatlog.advance_soon(s, tid); assert chatlog.settled(5) and len(said()) == 1, f'one line per give-up, never a line each time: {said()}'


def test_the_turn_on_its_way_under_his_line_has_the_name_his_page_drew_it_by_so_it_is_never_drawn_again():
    """A walk, 2026-12-13: he sent a line, his page drew the turn under it as t:<his line>:0 (chatStream.withMine) - the server filed the same
    turn under a name from the clock, and the page dropped its row for the server's and drew it again ~300 px lower. One name, from the line."""
    from taskuary import conversation, general
    s, tid = world()
    general.wait_line(s, tid, 'Pull the payroll runs from Payworth', line_id='l-pull')
    conversation.hear(s, tid, ['l-pull'])
    items = chatlog.read(s, tid, 'everything')['items']
    assert [(x['kind'], x['id']) for x in items][-2:] == [('line', 'l-pull'), ('turn', 't:l-pull:0')], items
    conversation.hear(s, tid, turn=True)                    # ...the turn that answers it takes that row over: the same name, the same place
    after = chatlog.read(s, tid, 'everything')['items']
    assert [x['id'] for x in after if x['kind'] == 'turn'] == ['t:l-pull:0'] and after[-1]['state'] in chatlog.LIVE, after


def test_a_press_on_a_card_still_being_raised_waits_for_it_and_is_its_calls_answer_once():
    """The blank-slate review, 2026-12-13 (reproduced 3/3): the agent's call raised its card inside its filing, so the review was pending with
    no chat row and no Held mark yet; his press by review id landed in that beat (its own filing on its own thread kept the call's card
    unwritten), found no call waiting, ran the act AND woke the agent - and the call answered too: he was heard twice. The press waits out
    the raise; the card stands with its call held at it, and the press is that call's answer alone - nobody is woken."""
    import threading
    from taskuary import cardrow, general, presswait, verdicts
    from unittest import mock
    s, tid = world()
    chatlog.put(s, tid, 'turn', 't:1', {'started': 1.0}, state='working')
    def ran(st, rv, *a, **k):          # ...the act itself, as it would go: approved, and said
        st.decide_review(rv['ReviewId'], 'approved', None, 'owner'); return {'ok': True, 'status': 'approved', 'sent': True}
    got, held = {}, {}
    def press(rid):
        with chatlog.filing(s, tid): got.update(verdicts.decide(s, s.get_review(rid), 'approve'))     # ...as the server's press files
    with mock.patch.object(verdicts, '_decide', ran), mock.patch.object(general, 'to_agent', return_value='told') as woke:
        tok = presswait.RAISED.set([])
        try:
            with chatlog.filing(s, tid):
                rid = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Origin': 'agent',
                                    'DraftText': json.dumps({'action': 'run_tool', 'type': 'x_post', 'text': 'Doors open at nine.'})})
                t = threading.Thread(target=press, args=(rid,)); t.start(); time.sleep(.2)
                assert s.get_review(rid)['Status'] == 'pending', 'nothing runs while its card is still being raised'
        finally: presswait.RAISED.reset(tok)
        r = cardrow.row(s, tid, rid); held.update(r or {})
        t.join(10)
    assert held.get('Held') == cardrow.WAITS, 'its card stood with its call held at it before the press ran'
    assert got.get('ok') and s.get_review(rid)['Status'] == 'approved', got
    assert not [c for c in woke.call_args_list if c.kwargs.get('start')], 'his press was the held call\'s answer: no turn was started for it'


def test_a_card_is_still_raising_until_its_row_and_its_waiter_are_written():
    """Codex's review, 2026-12-13: a filing's end took its call's card off the raising list BEFORE writing its row and its Held mark - a press
    in that beat saw nothing raising and nothing waiting, ran the act and woke the agent. Seen from another thread, the card is raising until
    its row stands held."""
    import threading
    from taskuary import cardrow, presswait
    from unittest import mock
    s, tid = world()
    chatlog.put(s, tid, 'turn', 't:1', {'started': 1.0}, state='working')
    seen, real = [], chatlog.raise_card
    def look(store, t, rid, *a, **k):                       # ...the beat before the row is written, looked at as a press on its own thread would
        if k.get('filed'):
            th = threading.Thread(target=lambda: seen.append(chatlog.raising(store, t, rid) or presswait.holding(rid, at=(store, t)))); th.start(); th.join(5)
        return real(store, t, rid, *a, **k)
    tok = presswait.RAISED.set([])
    try:
        with mock.patch.object(chatlog, 'raise_card', look), chatlog.filing(s, tid):
            rid = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Origin': 'agent',
                                'DraftText': json.dumps({'action': 'run_tool', 'type': 'x_post', 'text': 'Doors open at nine.'})})
    finally: presswait.RAISED.reset(tok)
    assert seen and all(seen), 'a press in that beat finds the card raising or its call held at it'
    assert (cardrow.row(s, tid, rid) or {}).get('Held') == cardrow.WAITS


def test_a_card_raised_beside_another_threads_filing_is_written_at_once():
    """Codex's review, 2026-12-13: a held card raised on a thread that was not filing, while another thread filed on the same task, was kept
    for a filing of its own thread that never came - raising for good, its card never drawn."""
    import threading
    from taskuary import cardrow, presswait
    s, tid = world()
    chatlog.put(s, tid, 'turn', 't:1', {'started': 1.0}, state='working')
    out, inside, done = {}, threading.Event(), threading.Event()
    def other():
        with chatlog.filing(s, tid): inside.set(); done.wait(5)
    t = threading.Thread(target=other); t.start(); inside.wait(5)
    try:
        tok = presswait.RAISED.set([])
        try: out['rid'] = rid = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Origin': 'agent',
                                              'DraftText': json.dumps({'action': 'run_tool', 'type': 'x_post', 'text': 'Doors open at nine.'})})
        finally: presswait.RAISED.reset(tok)
    finally: done.set(); t.join(5)
    assert not chatlog.raising(s, tid, rid) and not any(rid in v for v in chatlog._RAISED.values()), 'nothing is left raising'
    assert (cardrow.row(s, tid, rid) or {}).get('Held') == cardrow.WAITS, 'its card stands, its call held at it'


def _drawn_order(s, tid) -> list:
    "Top to bottom as the page draws it (chatStream.withCards): every top row, and in a turn each step with each card right after the step it came after."
    chatlog.advance(s, tid); out = []
    for x in chatlog.read(s, tid, 'everything')['items']:
        if x['kind'] != 'turn': out.append(x['id']); continue
        cs, ids = x.get('cards') or [], [st['id'] for st in x['steps']]
        out += [c['id'] for c in cs if c.get('after') is None]
        for st in x['steps']: out += [st['id'], *[c['id'] for c in cs if c.get('after') == st['id']]]
        out += [c['id'] for c in cs if c.get('after') is not None and c['after'] not in ids]
    return out


def _sent(s: dict) -> dict:
    "A step as Report a problem sends it (bugreport): the one place a chat's commands are scrubbed."
    from taskuary import bugreport
    return {**s, **bugreport._shown(s)}


def test_his_own_chat_shows_a_command_as_it_ran_and_only_the_report_hides_its_keys():
    """The owner, 2026-12-28: "password scrubbing is only when you hit report a problem"."""
    from taskuary import bugreport
    c = 'curl -s -H "Authorization: Bearer hunter2hunter2hunter2" https://api.northwind.example/v2/sites'
    s, tid = world('coding')
    chatlog.put(s, tid, 'turn', 't:1', {'started': 1.0}, state='working')
    chatlog.step(s, tid, 'sid', 'c1', chatlog.one_step({'k': 'tool', 'id': 'c1', 'name': 'Bash', 'status': 'completed', 'args': {'command': c}}), state='completed')
    [row] = next(x for x in chatlog.read(s, tid, 'everything')['items'] if x['kind'] == 'turn')['steps']
    assert row['args']['command'] == c
    said = bugreport.script(s, tid)
    assert 'curl' in said and 'hunter2' not in said


def test_a_reported_row_shows_its_command_without_its_keys():
    from taskuary import chatlog
    step = lambda **x: {'k': 'tool', 'name': 'Bash', 'tool_kind': 'execute', 'status': 'completed', 'output': 'ok', **x}
    c = 'curl -s -H "Authorization: Bearer hunter2hunter2hunter2" https://api.northwind.example/v2/sites'
    row = _sent(step(title=c, args={'command': c, 'description': 'Read the sites'}))
    assert 'hunter2' not in json.dumps(row) and row['args']['command'].endswith('https://api.northwind.example/v2/sites') and row['args']['description'] == 'Read the sites'
    assert 'hunter2' not in json.dumps(_sent(step(title='mytool --token hunter2', args={})))                       # ...an agent whose title is all it gives
    assert _sent(step(args={'command': ['bash', '-lc', 'git status']}))['args']['command'] == ['bash', '-lc', 'git status']
    assert 'hunter2' not in json.dumps(_sent(step(args={'command': ['mytool', '--token', 'hunter2']})))


def test_a_row_redacts_the_complete_command_credential():
    from taskuary import chatlog

    for cmd in (
        "tool --password='dummy-first dummy-last' --dry-run",
        "tool --password='dummy-first'dummy-last --dry-run",
        'tool --password="dummy-first \\"dummy-last\\"" --dry-run',
        ['tool', '--token', 'dummy-first dummy-last', '--dry-run'],
        ['tool', '--token=dummy-first dummy-last', '--dry-run'],
        ['bash', '-lc', "tool --password='dummy-first dummy-last' --dry-run"],
        'curl -H "Authorization: Digest username=dummy-first, response=dummy-last" https://example.invalid',
        ['curl', '-H', 'Authorization: Digest username=dummy-first, response=dummy-last', 'https://example.invalid'],
        ['curl', '-H', 'X-Api-Key: dummy-first dummy-last', 'https://example.invalid'],
    ):
        row = _sent({'k': 'tool', 'tool_kind': 'execute', 'args': {'command': cmd}})
        shown = row['args']['command']
        assert '[redacted:' in shown
        assert 'dummy-first' not in shown and 'dummy-last' not in shown
        assert ('--dry-run' if '--dry-run' in str(cmd) else 'https://example.invalid') in shown

    cmd = ['git', 'commit', '-m', 'two ordinary words']
    row = _sent({'k': 'tool', 'tool_kind': 'execute', 'args': {'command': cmd}})
    assert row['args']['command'] == cmd


def test_a_script_in_a_list_keeps_all_but_its_key():
    from taskuary import chatlog
    shown = lambda c: _sent({'k': 'tool', 'tool_kind': 'execute', 'args': {'command': c}})['args']['command']

    # quoted a second time, the header's end was lost, and the address or the next line with it
    assert shown(['bash', '-lc', 'curl -H "Authorization: Bearer dummy-key" https://example.invalid/x']) == 'bash -lc curl -H "Authorization: [redacted:secret]" https://example.invalid/x'
    assert shown(['bash', '-lc', 'export API_TOKEN=dummy-key\ncd app\nnpm test']) == 'bash -lc export API_TOKEN=[redacted:secret]\ncd app\nnpm test'
    assert shown(['mysql', '-pdummy key', '-e', 'select 1']) == 'mysql -p[redacted:secret] -e select 1'
    for c in (['docker', 'run', '-u', '1000:1000', '-p', '80:80', 'img'], ['mkdir', '-p', 'a:b'], ['git', 'push', '-u', 'origin', 'main']): assert shown(c) == c
    assert shown('grep -n "password:" a.yml') == 'grep -n "password:" a.yml'      # a label with nothing after it hides nothing


def test_reported_command_copies_and_curl_sign_ins_are_scrubbed():
    from taskuary import chatlog
    from taskuary.sessionrecord import _target

    for cmd in (
        "curl -u 'dana:dummy-first dummy-last' https://example.invalid",
        'curl --user="dana:dummy-first dummy-last" https://example.invalid',
        ['curl', '--proxy-user', 'dana:dummy-first dummy-last', 'https://example.invalid'],
        ['tool', '--token', 'dummy-first dummy-last'],
    ):
        a = {'command': cmd}
        full = ' '.join(cmd) if isinstance(cmd, list) else cmd
        row = _sent({'k': 'tool', 'text': _target(a), 'detail': full, 'title': full, 'args': a})
        assert 'dummy-first' not in json.dumps(row) and 'dummy-last' not in json.dumps(row)
        if 'example.invalid' in full:
            assert row['detail'].split()[-1] == 'https://example.invalid'
            if isinstance(cmd, str): assert 'dana:' in row['detail']

    cmd = "curl -u 'dana:dummy-first dummy-last" + 'x' * 4000
    row = _sent({'k': 'tool', 'tool_kind': 'execute', 'text': cmd[:160] + '?', 'detail': cmd[:4000] + '?'})
    assert 'dummy-first' not in json.dumps(row) and 'dummy-last' not in json.dumps(row)


def test_a_saved_argv_is_scrubbed_in_the_report():
    from taskuary import chatlog

    for args in (
        {'command': ['tool', '--token', 'dummy-first dummy-last', '--dry-run']},
        {'command': ['tool', '--token', 'dummy-first dummy-last', '--dry-run'], 'description': 'Check preview'},
        {'command': 'curl -u "dana:dummy-first dummy-last" https://example.invalid'},
    ):
        saved = chatlog.one_step({'k': 'tool', 'name': 'Bash', 'args': args})
        text = json.dumps(_sent(saved))
        assert 'dummy-first' not in text and 'dummy-last' not in text
        assert ('example.invalid' if isinstance(args['command'], str) else '[redacted:') in text      # ...a list saved as one line cannot say where its value ends: hidden whole

    old = _sent({'k': 'tool', 'name': 'shell', 'text': 'tool --token dummy-first dummy-last'})
    assert old['text'] == '[redacted:command]'


def test_a_new_step_in_a_long_chat_reads_that_step_and_not_the_chat_again():
    """The owner's live app, 2026-12-28 ("why are tasks being reread"): one new step in a 2,400-step chat read and built every row of it again,
    and his Next waited behind it. What the last read holds is drawn as it stands - the same chat a first read draws, whatever moved."""
    s, tid = world('coding'); body = lambda n: json.dumps({'k': 'tool', 'id': n, 'name': 'Bash', 'status': 'completed', 'args': {'command': f'ls {n}'}, 'output': 'ok'})
    for t in range(4):
        chatlog.put(s, tid, 'line', f'l-{t}', {'text': f'Part {t}', 'at': 10. * t + 1})
        n = chatlog.put(s, tid, 'turn', f't:{t}', {'started': 10. * t + 2, 'ended': 10. * t + 9}, state='done' if t < 3 else 'working')
        with s.lock:
            s.cx.executemany('INSERT INTO chatlog (TaskId, Key, Kind, Parent, At, Body, State) VALUES (?,?,?,?,?,?,?)',
                             [(tid, f's:sid:{t}-{i}', 'step', n, 10. * t + 3, body(f'{t}-{i}'), 'completed') for i in range(600)]); s.cx.commit()
    read = lambda: chatlog.read(s, tid, 'everything', catch=False)['items']
    def first(): s.__dict__.pop('_chat_rows', None); return read()
    def moved(sql, *a):
        with s.lock: s.cx.execute(sql, a); s.cx.commit()
        with mock.patch.object(chatlog, '_item', wraps=chatlog._item) as built: got = read()
        assert got == first(); read()
        return built.call_count
    read()
    assert moved('INSERT INTO chatlog (TaskId, Key, Kind, Parent, At, Body, State) VALUES (?,?,?,?,?,?,?)', tid, 's:sid:new', 'step', n, 40., body('new'), 'running') < 20
    assert moved("UPDATE chatlog SET State='completed', Rev=Rev+1 WHERE Key='s:sid:new'") < 20
    assert moved("DELETE FROM chatlog WHERE Key='s:sid:new'") < 20
    assert moved("UPDATE chatlog SET Body=?, Rev=Rev+1 WHERE Key='s:sid:1-7'", body('changed')) < 20     # ...in a turn long over
    assert moved("UPDATE chatlog SET State='done', Rev=Rev+1 WHERE Key='t:3'") < 20
    assert read()[-1]['state'] == 'done' and len(read()[-1]['steps']) == 600
