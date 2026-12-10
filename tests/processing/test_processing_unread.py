"""All and Unread share membership; display and ranking cannot create reads."""
from datetime import datetime, timedelta

import pytest

from taskuary import chatlog, funnel, terminal, processing_all, processing_unread
from taskuary import railwalk
from taskuary.store import MemoryStore


@pytest.fixture
def store(monkeypatch):
    s = MemoryStore()
    s.set_setting('calendar_enabled', '0', 'test')
    monkeypatch.setattr(terminal, 'live_sessions', lambda tail=0: [])
    monkeypatch.setattr(funnel, '_agenda', lambda _s, **kw: [])
    s.reconcile_processing_membership()
    s.activate_processing_reads(fixed_now=datetime.now().isoformat(), live_state=[])
    funnel.invalidate()
    yield s
    funnel.invalidate()
    s.close()


def add(s, title, *, tid=None, channel='email', status='filed', sent=None):
    return s.add_message({'ExternalId': title, 'ConversationId': title, 'TaskId': tid,
                          'Channel': channel, 'SourceName': 'fixture@example.test',
                          'FromName': 'Fixture', 'FromEmail': 'sender@example.test',
                          'Subject': title, 'BodyText': title, 'Status': status,
                          'SentAt': sent or datetime.now().isoformat(' ')})


def both(s):
    chatlog.settled()     # ...the chat log's card worker writes on its own time (a review's card, its task's origin): done before the census
    s.reconcile_processing_membership()
    now = datetime.now()
    snapshot = s.processing_inventory_snapshot(fixed_now=now.isoformat(), live_state=[])
    all_rows, _, _ = processing_all.compact_inventory(snapshot, processing_unread.query_for(s))
    unread = funnel.build(s, now=now, live_state=[])
    return all_rows, unread


def line(s):
    """The walk's line over the rail as it stands (railwalk, 2026-10-30)."""
    funnel.invalidate()
    return railwalk.line(funnel.pile(s, force=True)['items'])


def first_up(s):
    """What Walk would put up: the top row of the line, a handful when it is FYI."""
    ln = line(s)
    return railwalk.as_item(s, railwalk._batch(s, ln, 0, True)) if ln else None


def test_uncapped_shared_inventory_keeps_categories_pending_and_old_provider_arrivals(store):
    store.set_setting('funnel_max', '3', 'test')
    store.set_setting('funnel_hours', '1', 'test')
    for index in range(505):
        add(store, f'Arrival {index:03}', status='ignored' if index % 2 else 'filed')
    add(store, 'Still triaging', status='triaging')
    old = add(store, 'Old provider date, new arrival', sent='2020-01-01 12:00:00')
    all_rows, unread = both(store)
    assert len(all_rows) == len(unread['items']) == 507
    assert {r['item_id'] for r in all_rows} == {r['processing_id'] for r in unread['items']}
    assert all(r['row']['Unread'] == 1 for r in all_rows)
    assert unread['hidden'] == 0
    assert next(r for r in unread['items'] if r['mid'] == old)['unread']
    pending = next(r for r in unread['items'] if r['title'] == 'Still triaging')
    assert pending['settling'] and not pending['actionable']
    up = first_up(store)
    members = up.get('members') or [up['key']]
    assert pending['key'] not in members
    assert len(members) == 4


def test_shown_in_chat_is_read_and_leaves_unread_and_next(store):
    """The owner's rule (2026-09-06): once an item has been put in the chat it is read, period.
    Only later/skip keep it unread, until their time."""
    add(store, 'First FYI')
    add(store, 'Second FYI')
    _, unread = both(store)
    first, second = unread['items'][0], unread['items'][1]
    funnel.settle(store, first['key'], 'surfaced', read=True)
    all_rows, displayed = both(store)
    assert [i['key'] for i in displayed['items']] == [second['key']]
    assert line(store)[0]['key'] == second['key']
    assert {r['item_id']: r['row']['Unread'] for r in all_rows} == {first['processing_id']: 0, second['processing_id']: 1}
    assert [r[0] for r in store.cx.execute("SELECT DISTINCT Origin FROM processing_read_receipt")] == ['surfaced']
    # the legacy write (no read flag) still only marks: historical fixtures and direct callers are unchanged
    funnel.settle(store, second['key'], 'surfaced')
    _, still = both(store)
    assert [i['key'] for i in still['items']] == [second['key']]


def test_words_said_about_a_task_do_not_make_it_unread_again_but_an_agents_do(store):
    """Next marked the task read at 21:12:45; the assistant's mirrored introduction landed as a comment
    at 21:12:46 and the task was unread again (2026-09-06)."""
    tid = store.create_task({'Title': 'User changes'}, 'fixture')
    add(store, 'Please change the users', tid=tid, status='routed')
    _, unread = both(store)
    key = unread['items'][0]['key']
    funnel.settle(store, key, 'surfaced', read=True)                         # opened: read
    with store.processing_own_words(tid, 'Taskuary'):
        store.add_comment(tid, 'Taskuary', 'concierge_assistant', 'Your User changes task is still open.')
    rows, after = both(store)
    # an open task stays on the rail in its place, read or not (2026-10-30); the receipt says whether anything is news
    assert [(i['key'], i['actionable']) for i in after['items']] == [(key, True)]
    assert [r['row']['Unread'] for r in rows] == [0], 'the assistant talking about it is not news'
    store.add_comment(tid, 'coding', 'agent', 'Finished: users changed, PR opened.')
    rows, news = both(store)
    assert [i['key'] for i in news['items']] == [key]
    assert [r['row']['Unread'] for r in rows] == [1], 'an agent reporting back IS news'


def test_later_keeps_it_unread_until_its_time_then_it_comes_back(store):
    add(store, 'Sleep on it')
    _, unread = both(store)
    key = unread['items'][0]['key']
    funnel.settle(store, key, 'later', hours=2)
    _, now = both(store)
    assert now['items'] == []
    later = funnel.build(store, now=datetime.now() + timedelta(hours=3), live_state=[])
    assert [i['key'] for i in later['items']] == [key] and later['items'][0]['unread']
    assert not store.cx.execute('SELECT 1 FROM processing_read_receipt').fetchone()


def test_shown_approval_stays_unread_but_marked_so_next_does_not_bounce_back(store):
    tid = store.create_task({'Title': 'Waiting on a yes'}, 'fixture')
    mid = add(store, 'Please reply', tid=tid, status='routed')
    rid = store.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'reply', 'Status': 'pending', 'DraftText': 'Draft'})
    add(store, 'Plain FYI')
    _, unread = both(store)
    approve = next(i for i in unread['items'] if i.get('rid') == rid)
    assert approve['lane'] == 'approve'
    funnel.settle(store, approve['key'], 'surfaced', read=approve['lane'] not in ('approve', 'blocked'))
    _, shown = both(store)
    kept = next(i for i in shown['items'] if i.get('rid') == rid)
    assert kept['unread'] and not kept.get('surfaced'), 'shown is not acted on, and nothing marks it (2026-10-30)'
    # Next from it, on the table, goes on to the FYI below - it cannot bounce: it measures from the row on screen
    assert railwalk.next(store, approve['key'])['item']['key'] != approve['key'], 'just shown: Next moves to the FYI'
    assert not store.cx.execute('SELECT 1 FROM processing_read_receipt').fetchone()
    # ...and a walk from the top takes it again, in its place, until it is decided
    assert line(store)[0]['key'] == approve['key']


def test_assistant_digest_post_does_not_duplicate_its_own_idea(store):
    """The old funnel hid an Assistant digest whose ideas are cards of their own (the 2026-09-04
    duplicate-Assistant regression). The canonical Unread must do the same."""
    import json
    stamp = datetime.now().isoformat(' ')
    mid = add(store, 'End of day checkup fired on its own', channel='assistant', status='feed')
    idea = store.upsert_idea({'key': 'idea:eod', 'kind': 'idea', 'text': 'End of day checkup fired on its own',
                              'action': {'type': 'message', 'mid': mid, 'section': 'systems'}}, stamp)
    store.set_ideas_message([idea['IdeaId']], mid)
    store.set_brief(mid, json.dumps({'ideas': [{'id': idea['IdeaId']}]}))
    add(store, 'A plain Assistant note', channel='assistant', status='feed')
    all_rows, unread = both(store)
    # All shows one row for it too - the owner saw both there as well (2026-09-06)
    assert sorted(r['open_target']['kind'] for r in all_rows) == ['idea', 'message']
    kinds = sorted((i['kind'], i['title']) for i in unread['items'])
    assert kinds == [('fyi', 'A plain Assistant note'), ('idea', 'End of day checkup fired on its own')], kinds
    # the one row that remains says who is talking - the owner saw "unknown" on it (2026-09-06)
    assert next(i for i in unread['items'] if i['kind'] == 'idea')['who'] == 'Advisor'


def test_the_message_an_idea_rides_into_triage_on_is_never_a_row(store):
    """assistant._idea_message writes one message per idea, external id idea:<n>, so the verdict has
    something to hang off. It is a VEHICLE: showing it beside the idea it carries is one thought as
    two rows, and the one you could open said nothing (the owner, 2026-09-07: "still duplicating
    this in timeline?? and when you click on message it says nothing")."""
    stamp = datetime.now().isoformat(' ')
    source = add(store, 'FW: AI Modus', status='filed')
    idea = store.upsert_idea({'key': 'idea:empty-forward', 'kind': 'idea', 'action': {'type': 'message', 'mid': source},
                              'text': 'Gail forwarded "FW: AI Modus" with nothing but her signature'}, stamp)
    vehicle = store.add_message({'ExternalId': f"idea:{idea['IdeaId']}", 'ConversationId': f"idea:{idea['IdeaId']}",
                                 'Channel': 'assistant', 'SourceName': 'Advisor', 'FromName': 'Advisor',
                                 'Subject': 'Assistant idea: Gail forwarded "FW: AI Modus"',
                                 'BodyText': 'Gail forwarded it with nothing but her signature', 'Status': 'filed',
                                 'SentAt': stamp})
    all_rows, unread = both(store)
    assert vehicle not in {r['row'].get('MessageId') for r in all_rows}, 'the vehicle is not a row in All'
    assert vehicle not in {i.get('mid') for i in unread['items']}, 'nor in work'
    # ...and what it carried still speaks - behind the mail it is about while that is unread (processing_unread.rail_of), then as the row
    [mail] = unread['items']
    assert (mail['kind'], mail['mid']) == ('fyi', source)
    funnel.settle(store, mail['key'], 'surfaced', read=True)
    [line] = [i for i in both(store)[1]['items'] if i['kind'] == 'idea']
    assert line['idea'] == idea['IdeaId']


def test_the_task_an_ideas_vehicle_carries_is_still_a_row_while_an_agent_works_it(store):
    """The vehicle is not a row - but once triage hangs a task off it, it is the ONLY message the
    item owns, and dropping it dropped the work with it: the Board showed a coding agent busy on an
    assistant idea that appeared on neither timeline (the owner, 2026-09-07: "shows agent working on
    a idea of a assistant but don't see it on the work timeline")."""
    stamp = datetime.now().isoformat(' ')
    tid = store.create_task({'Title': 'Fix the browser CI job on master', 'Kind': 'coding', 'Status': 'in_progress'}, 'fixture')
    idea = store.upsert_idea({'key': 'idea:browser-job', 'kind': 'idea', 'text': 'Four master runs today all fail "browser"',
                              'action': {'type': 'task', 'tid': tid, 'triage': {'intent': 'task'}}}, stamp)
    vehicle = store.add_message({'ExternalId': f"idea:{idea['IdeaId']}", 'ConversationId': f"idea:{idea['IdeaId']}",
                                 'Channel': 'assistant', 'SourceName': 'Advisor', 'FromName': 'Advisor', 'TaskId': tid,
                                 'Subject': 'Assistant idea: four master runs today', 'BodyText': 'all fail "browser"',
                                 'Status': 'routed', 'SentAt': stamp})
    all_rows, unread = both(store)
    assert [r['open_target'] for r in all_rows] == [{'kind': 'task', 'id': tid}], 'the task it became, not the vehicle'
    assert vehicle not in {r['row'].get('MessageId') for r in all_rows}
    assert [(i['kind'], i['lane'], i['tid']) for i in unread['items']] == [('todo', 'yours', tid)]
    working = processing_unread.build(store, live_state=[{'taskId': tid, 'agent': 'claude', 'sid': 'browser-job', 'waiting': False}])
    assert [(i['lane'], i['order_band'], i['tid']) for i in working['items']] == [('working', 2, tid)]   # a task, under Tasks (2026-10-21)


def test_mark_done_is_not_behind_the_census(store, monkeypatch):
    """Mail landing mid-sweep moves the membership census. The press first refused (the owner, 2026-09-07: "what does this mean as
    well when I got it to clear the rest of what was left?"), then ran the whole census inside itself - up to 4.75 s of Mark done on a
    busy home, the writer's lock held (the load run, 2026-11-24). It writes what its card showed; the census is the worker's, behind it."""
    from taskuary import processing_membership
    add(store, 'First FYI')
    _, unread = both(store)
    key = unread['items'][0]['key']
    add(store, 'A late arrival')                       # census dirty; nothing has reconciled it yet
    census = store.processing_reconcile_status()
    assert census['dirty_generation'] > census['reconciled_generation']
    ran, real = [], processing_membership.reconcile_membership
    monkeypatch.setattr(processing_membership, 'reconcile_membership', lambda *a, **k: ran.append(1) or real(*a, **k))
    store.set_funnel_state(key, 'done', 'owner')
    assert store.funnel_states()[key]['Status'] == 'done' and not ran, 'no census inside the press'
    assert store.processing_reconcile_status()['pending'], 'the census is left to the worker'
    assert key not in {i['key'] for i in both(store)[1]['items']}


def test_a_row_whose_own_item_moved_under_the_press_puts_down_only_what_its_card_showed(store):
    """Mail filed onto a task after the card was drawn: the press on the loose FYI reads that mail - what its card showed - and never
    the task it was filed onto, which stays on the rail once the worker files it."""
    mid = add(store, 'Loose FYI')
    both(store)
    tid = store.create_task({'Title': 'Somewhere to file it'}, 'fixture')
    store.place_message(mid, tid, 'routed')            # its item moves into the task's; nothing has reconciled it yet
    store.set_funnel_state(f'msg:{mid}', 'done', 'owner')
    assert store.funnel_states()[f'msg:{mid}']['Status'] == 'done'
    assert tid in {i.get('tid') for i in both(store)[1]['items']}, 'the task was not read by a press on the mail'


def stale_draft(s):
    "A reply draft whose mail was refiled under another task: the draft still names the first one - a census conflict that stays."
    a, b = (s.create_task({'Title': t}, 'fixture') for t in ('First home', 'Second home'))
    mid = add(s, 'Refiled thread', tid=a)
    rid = s.add_review({'TaskId': a, 'MessageId': mid, 'Kind': 'reply', 'Status': 'pending'})
    s.reconcile_processing_membership()
    s.place_message(mid, b, 'routed')
    assert s.reconcile_processing_membership()['status'] == 'conflicted'
    return rid


def test_a_conflict_elsewhere_never_blocks_marking_fyi_read(store):
    """"All read, next" on a pile of FYI failed EVERY time (2026-11-02, a busy mailbox): one conflict anywhere left the census
    pending for good, so each settle re-ran it, met the same unrelated conflict and refused - three tries, then the raw sentence."""
    rid = stale_draft(store)
    fyis = [add(store, f'Notice {i}') for i in range(4)]
    for i, mid in enumerate(fyis):
        if i: add(store, f'Arrived meanwhile {i}')    # mail keeps landing between presses
        funnel.settle(store, f'msg:{mid}', 'done', 'owner')
        assert store.funnel_states()[f'msg:{mid}']['Status'] == 'done'
    st = store.processing_reconcile_status()
    assert st['pending'] and st['conflicts'][0]['local_id'] == str(rid), 'the conflict stays recorded, not hidden'


def test_a_conflict_on_the_row_itself_does_not_refuse_its_press(store):
    """A census conflict is the filing's to resolve, not a reason the owner cannot put a card down: it stays recorded."""
    rid = stale_draft(store)
    add(store, 'Arrived meanwhile')
    store.set_funnel_state(f'review:{rid}', 'done', 'owner')
    assert store.funnel_states()[f'review:{rid}']['Status'] == 'done'
    assert store.processing_reconcile_status()['conflicts'][0]['local_id'] == str(rid)


def test_a_row_that_just_landed_can_be_settled_before_the_worker_reaches_it(store):
    """A report the AI judge turns down is settled off the rail the moment it lands - and its rail item was not
    built yet: "processing target is unavailable", the run was logged as failed and the row the judge had said
    no to stayed on the rail (2026-10-01). The same lag as the census above: reconcile once and settle."""
    mid = add(store, 'Nightly check - all clear', channel='report')
    key = f'report:{mid}'
    with pytest.raises(ValueError, match='processing target is unavailable'):
        store.set_funnel_state(key, 'done', 'report')  # the raw write is what refused
    funnel.settle(store, key, 'done', 'report')        # ...and the pipe's own road settles it anyway
    assert key not in {i['key'] for i in both(store)[1]['items']}


def test_fyi_summary_survives_refresh_but_is_dropped_when_its_source_changes(store):
    mid = add(store, 'Summary subject')
    _, initial = both(store)
    key = initial['items'][0]['key']
    funnel.settle(store, key, 'surfaced', note='Summary of the original source')
    _, refreshed = both(store)
    assert refreshed['items'][0]['summary'] == 'Summary of the original source'
    assert refreshed['items'][0]['unread']
    store._exec('UPDATE message SET BodyText=? WHERE MessageId=?', ('New substantive information', mid))
    _, changed = both(store)
    assert changed['items'][0].get('summary') != 'Summary of the original source'
    assert changed['items'][0]['unread']
    assert not store.cx.execute('SELECT 1 FROM processing_read_receipt').fetchone()


def test_pre_cutover_fyi_current_resolves_its_exact_legacy_member_aliases(store):
    first = add(store, 'First preserved FYI')
    second = add(store, 'Second preserved FYI')
    both(store)
    legacy_key = f'fyis:msg:{first},msg:{second}'
    items = line(store)
    before = list(store.cx.iterdump())
    restored = funnel.next_item(store, legacy_key)
    assert restored['key'] == legacy_key
    assert [i['mid'] for i in restored['items']] == [first, second]
    assert all(i['processing_id'] for i in restored['items'])
    place = railwalk.place_of(store, legacy_key, railwalk._blank(), items)
    assert place and railwalk._below(items, place[1]) is None, 'nothing below the batch it names'
    assert list(store.cx.iterdump()) == before


def test_confirmed_done_rejects_new_context_instead_of_reading_unseen_arrival(store):
    from taskuary import operations
    tid = store.create_task({'Title': 'Confirmed target', 'Status': 'open'}, 'test')
    add(store, 'Original confirmed source', tid=tid)
    _, pile = both(store)
    key = pile['items'][0]['key']
    proposal = operations.propose(store, 'item.settle', tid, {'key': key, 'verb': 'done', 'tid': tid})
    add(store, 'Unseen arrival after proposal', tid=tid)
    both(store)
    before = list(store.cx.iterdump())
    result = operations.execute(store, proposal['id'], proposal['version'],
                                lambda: pytest.fail('stale proposal cannot run its handler'))
    assert result['status'] == 'stale'
    assert list(store.cx.iterdump()) == before


def test_a_confirmed_send_leaves_unread_and_stays_in_all(store):
    """PW-149: the reply really left, so the item is answered. It drops out of Unread - its task stays open for Mark
    done (2026-10-18) - and All still carries it - a sent answer is history, not a hole."""
    from taskuary import verdicts
    tid = store.create_task({'Title': 'Please reply', 'Kind': 'reply', 'Status': 'open'}, 'fixture')
    mid = add(store, 'Please reply', tid=tid, status='routed')
    rid = store.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'reply', 'Status': 'pending', 'DraftText': 'Draft'})
    all_rows, unread = both(store)
    assert next(i for i in unread['items'] if i.get('rid') == rid)['lane'] == 'approve'
    assert mid in {r['row']['MessageId'] for r in all_rows}
    from unittest import mock
    from taskuary import outbound
    with mock.patch('taskuary.outbound.reply_to_message', return_value={'channel': 'email', 'to': ['sender@example.test'], 'cc': []}),          mock.patch.object(outbound, 'send_block', return_value=''), mock.patch('taskuary.learning.learn_from'):
        assert verdicts.decide(store, store.get_review(rid), 'approve')['ok']
    assert store.get_task(tid)['Status'] == 'open'
    funnel.invalidate(); _, after = both(store)
    # ...answered, not "asked you": the open task stands as itself, on you, for its Mark done
    assert [(i['kind'], i['lane'], i['why']) for i in after['items'] if i.get('mid') == mid] == [('todo', 'yours', 'you answered - the task is still open')]
    from taskuary import concierge
    concierge.close_task(store, tid, 'owner')
    all_after, after = both(store)
    assert [i for i in after['items'] if i.get('mid') == mid] == [], 'marked done, it is out of Unread'
    assert mid in {r['row']['MessageId'] for r in all_after}, 'and still in All'


def test_closing_a_task_takes_its_row_out_of_unread_and_a_later_reply_brings_it_back(store):
    """The owner closed the task and its mail row stayed in the pipe as an fyi (the owner, 2026-09-07:
    "it should just go off the unread timeline"). The close is the decision; a reply after it is new."""
    from taskuary import concierge
    tid = store.create_task({'Title': 'Proof runners', 'Kind': 'coding', 'Status': 'open'}, 'fixture')
    mid = add(store, 'Proof runners', tid=tid, channel='github', status='routed')
    _, before = both(store)
    assert [i for i in before['items'] if i.get('mid') == mid], 'it starts in Unread'
    assert concierge.close_task(store, tid, 'owner')
    _, after = both(store)
    assert [i for i in after['items'] if i.get('mid') == mid] == [], 'a closed task is off the rail'
    add(store, 'Proof runners follow-up', tid=tid, channel='github', status='routed',
        sent=(datetime.now() + timedelta(minutes=1)).isoformat(' '))
    _, later = both(store)
    assert [i for i in later['items'] if i['tid'] == tid], 'but a new arrival on it is unread again'


def test_a_task_closed_before_this_shipped_also_leaves_unread(store):
    """The row the owner was looking at was closed by a road that wrote no read receipt, so the fix
    has to read the fact rather than wait for the next close. Mail that arrives after the close is
    still new: closing a task ends the work on it, it does not deafen the thread."""
    tid = store.create_task({'Title': 'Already closed', 'Kind': 'coding', 'Status': 'open'}, 'fixture')
    mid = add(store, 'Already closed', tid=tid, status='routed')
    both(store)
    store.update_task(tid, {'Status': 'done'}, 'owner')        # no settle: the close roads before today
    _, after = both(store)
    assert [i for i in after['items'] if i.get('mid') == mid] == []
    add(store, 'They wrote back after it closed', tid=tid, status='routed',
        sent=(datetime.now() + timedelta(minutes=1)).isoformat(' '))
    _, later = both(store)
    assert [i for i in later['items'] if i['tid'] == tid], 'a reply after the close is unread again'


def test_our_own_reply_filed_after_the_close_does_not_reopen_the_row(store):
    """The reply IS usually what closed the task, and it is filed a second later - so counting it as
    "mail that arrived after the close" put every task closed by answering it straight back into the
    work tab, and left it there for ever.

    The owner, 2026-09-11: "why are closed tasks showing up in work??" - TQ-0491 closed 18:18:07 with
    its own sent reply stamped 18:18:08, and TQ-0404, closed four days earlier, the same way.
    """
    tid = store.create_task({'Title': 'central', 'Kind': 'coding', 'Status': 'open'}, 'fixture')
    mid = add(store, 'RE: central', tid=tid, status='routed')
    both(store)
    store.update_task(tid, {'Status': 'done'}, 'owner')
    closed_at = store.get_task(tid)['ClosedAt']
    a_second_later = (datetime.fromisoformat(str(closed_at)[:19]) + timedelta(seconds=1)).isoformat(' ')
    # every shape the owner's own line arrives in: read back out of Sent (`context`), and one
    # Taskuary sent itself (`Direction: out`) - ingest.is_ours knows all three
    store.add_message({'ExternalId': 'own-reply', 'ConversationId': 'RE: central', 'TaskId': tid,
                       'Channel': 'email', 'SourceName': 'fixture@example.test', 'FromName': 'You',
                       'Subject': 'RE: central', 'BodyText': 'sent it', 'Status': 'context',
                       'Direction': 'out', 'SentAt': a_second_later})
    _, after = both(store)
    assert [i for i in after['items'] if i['tid'] == tid] == [], 'our own reply is not new mail'
    # ...and a real reply from THEM after the close is still new work
    add(store, 'They wrote back', tid=tid, status='routed',
        sent=(datetime.now() + timedelta(minutes=1)).isoformat(' '))
    _, later = both(store)
    assert [i for i in later['items'] if i['tid'] == tid], 'a reply from them reopens it'


def test_grouped_root_identity_survives_review_and_new_member_activity(store):
    tid = store.create_task({'Title': 'Shared task', 'Kind': 'general', 'Status': 'open'}, 'test')
    mid = add(store, 'Original request', tid=tid, status='routed')
    _, initial = both(store)
    key = initial['items'][0]['key']
    funnel.settle(store, key, 'done')
    add(store, 'New request on same task', tid=tid, status='routed')
    _, fresh = both(store)
    assert len(fresh['items']) == 1 and fresh['items'][0]['key'] == key
    rid = store.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'reply', 'Status': 'pending', 'DraftText': 'Draft'})
    _, pending = both(store)
    assert pending['items'][0]['key'] == key
    assert pending['items'][0]['rid'] == rid and pending['items'][0]['order_band'] == 2
    assert funnel.next_item(store, f'review:{rid}')['key'] == key
    assert pending['items'][0]['mid'] == mid, 'review target remains its exact older message'
    ln = line(store)
    assert railwalk._below(ln, funnel.order_key(ln[0])) is None, 'one root, one row: nothing below it'


def test_source_filter_is_shared_with_the_rail_and_common_history(store):
    """A view: filter reads the same membership on the rail as in common history. (The walk itself is not scoped by it yet -
    railwalk walks the whole rail; the scoped walk of spec 3.1 is a known gap, 2026-10-30.)"""
    add(store, 'Email')
    add(store, 'Chat', channel='teams')
    both(store)
    scope = 'view:{"channel":"teams"}'
    scoped = processing_unread.build(store, only=scope, live_state=[])['items']
    snapshot = store.processing_inventory_snapshot(fixed_now=datetime.now().isoformat(), live_state=[])
    rows, _, _ = processing_all.compact_inventory(snapshot, processing_unread.query_for(store, scope))
    assert {r['item_id'] for r in rows} == {r['processing_id'] for r in scoped}
    assert [i['title'] for i in scoped] == ['Chat']


def test_temporary_skip_is_shared_and_expires_without_becoming_a_read(store):
    add(store, 'Deferred information')
    _, pile = both(store)
    key = pile['items'][0]['key']
    funnel.settle(store, key, 'later', hours=1)
    all_rows, pile = both(store)
    assert len(all_rows) == 1 and not all_rows[0]['row']['Unread']
    assert all_rows[0]['row']['Deferred'] and not pile['items']
    later = datetime.now() + timedelta(hours=2)
    assert processing_unread.build(store, now=later, live_state=[])['items'][0]['key'] == key


def test_standing_sender_rule_filters_members_identically_without_hiding_other_members(store):
    import json
    tid = store.create_task({'Title': 'Mixed task', 'Kind': 'general', 'Status': 'open'}, 'test')
    muted_mid = add(store, 'Muted member', tid=tid)
    other_mid = add(store, 'Other member', tid=tid)
    store._exec('UPDATE message SET FromEmail=? WHERE MessageId=?', ('different@example.test', other_mid))
    store.set_setting('funnel_mutes', json.dumps([{'sender': 'sender@example.test'}]), 'test')
    all_rows, pile = both(store)
    assert len(all_rows) == len(pile['items']) == 1
    assert all_rows[0]['row']['MessageId'] == pile['items'][0]['mid'] == other_mid
    assert f'message:{muted_mid}' in all_rows[0]['member_ids']


def test_pending_review_on_a_filtered_out_member_cannot_be_approved_from_another_source(store):
    tid = store.create_task({'Title': 'Two sources', 'Status': 'open'}, 'test')
    mid = add(store, 'Mail requiring approval', tid=tid)
    other = add(store, 'Chat on same task', tid=tid, channel='teams')
    store.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'reply', 'Status': 'pending', 'DraftText': 'Mail draft'})
    both(store)
    scoped = processing_unread.build(store, only='view:{"channel":"teams"}', live_state=[])['items'][0]
    assert scoped['mid'] == other and scoped.get('rid') is None


@pytest.mark.parametrize('agent', ['codex', 'claude'])
def test_working_to_waiting_uses_same_root_and_never_writes_read_state(store, agent):
    tid = store.create_task({'Title': 'Worker task', 'Kind': 'general', 'Status': 'open'}, 'test')
    add(store, 'Work source', tid=tid, status='routed')
    both(store)
    worker = {'taskId': tid, 'agent': agent, 'sid': 'synthetic-worker', 'waiting': False}
    # ...where the task came from is stamped once, as its mail's arrival does, before the reads (the row asks the task's one state - walk 36)
    from taskuary import origin
    origin.hold(store, tid)
    dump = lambda: list(store.cx.iterdump())
    before = dump()
    working = processing_unread.build(store, live_state=[worker])['items'][0]
    waiting = processing_unread.build(store, live_state=[{**worker, 'waiting': True}])['items'][0]
    assert working['key'] == waiting['key']
    # one level working or waiting, and walked either way: the row never moves when its agent asks (the owner, 2026-10-21)
    assert working['order_band'] == 2 and working['actionable']
    assert waiting['order_band'] == 2 and waiting['actionable']
    # an agent on it does not change where it came from: the row keeps its source's mark (2026-09-25)
    assert working['kind'] == 'agent' and working['channel'] == waiting['channel'] == 'email'
    assert dump() == before


def test_waiting_selection_ignores_idle_clock_but_retains_worker_facts(store, monkeypatch):
    tid = store.create_task({'Title': 'Stable waiting worker', 'Kind': 'general', 'Status': 'open'}, 'test')
    add(store, 'Waiting worker source', tid=tid, status='routed')
    both(store)
    now = datetime.now()
    base = {'taskId': tid, 'agent': 'codex', 'sid': 'isolated-waiter',
            'started': now.timestamp(), 'waiting': True, 'phase': 'parked',
            'idle': 100, 'tail': ['Waiting for approval'],
            'request': {'request_id': 'question-1', 'kind': 'input_needed',
                        'text': 'Approve the change?', 'choices': ['yes', 'no'], 'at': now.isoformat()}}
    worker = dict(base)
    monkeypatch.setattr(terminal, 'live_sessions', lambda tail=0: [dict(worker)])
    monkeypatch.setattr(terminal, 'asking_lines', lambda sid, lines: [])
    def row():
        funnel.invalidate()
        r = next(i for i in funnel.build(store, now=now, live_state=terminal.live_sessions())['items'] if i.get('tid') == tid)
        return funnel._present_one(store, r)
    before = list(store.cx.iterdump())
    initial = row()
    assert initial['lane'] == 'blocked'
    worker['idle'] = 101
    elapsed = row()
    assert elapsed['view_revision'] == initial['view_revision']
    assert elapsed['presentation_revision'] == initial['presentation_revision']
    for changed in ({'waiting': False}, {'phase': 'working'},
                    {'request': base['request'] | {'text': 'Approve the revised change?'}},
                    {'tail': ['Different substantive output']}, {'sid': 'replacement-session'}):
        worker.clear()
        worker.update(base | changed)
        assert row()['presentation_revision'] != initial['presentation_revision'], changed
    worker.clear()
    worker.update(base)
    worker.pop('waiting')
    assert row()['presentation_revision'] == initial['presentation_revision']
    worker['idle'] = terminal.IDLE_WAITING - 1
    working = row()
    # ...and working, it is still the walk's item - the same row, now the agent's pane (2026-10-21)
    assert working['key'] == initial['key'] and working['lane'] == 'working'
    worker['idle'] = terminal.IDLE_WAITING
    waiting = row()
    assert waiting['key'] == initial['key']
    assert waiting['presentation_revision'] != working['presentation_revision']
    assert list(store.cx.iterdump()) == before


def test_startup_backup_contains_legacy_reads_and_owner_documents(tmp_path):
    import sqlite3
    from pathlib import Path
    from taskuary.store import SQLiteStore
    from taskuary.processing_startup import initialize
    s = SQLiteStore(tmp_path / 'synthetic.sqlite')
    mid = add(s, 'Historical displayed item')
    s.set_funnel_state(f'msg:{mid}', 'surfaced', note='existing historical result')
    s._exec("UPDATE doc SET Content='Owner custom text', UpdatedBy='owner' WHERE Name='counsel'")
    result = initialize(s, live_state=[])
    with sqlite3.connect(result['backup']) as backup:
        assert backup.execute('SELECT Status FROM funnel_state WHERE Key=?', (f'msg:{mid}',)).fetchone()[0] == 'surfaced'
        assert backup.execute("SELECT Content FROM doc WHERE Name='counsel'").fetchone()[0] == 'Owner custom text'
    assert Path(result['backup']).with_suffix('.attachments.json').exists()
    assert not funnel.build(s, live_state=[])['items']
    assert initialize(s, live_state=[]) == {'status': 'already_active'}
    s.close()


def test_window_and_full_history_snapshots_stay_cached_side_by_side(store):
    """One click alternates the Unread window with the named-item history lookup; a single-entry
    cache made each evict the other, so every build was cold (2026-09-06: "why does this take 15 seconds")."""
    add(store, 'Recent')
    store.reconcile_processing_membership()
    now = datetime.now()
    processing_unread.build(store, now=now, live_state=[])
    processing_unread.build(store, now=now, live_state=[], include_read=True, full_history=True)
    assert len(store._processing_display_cache) == 2
    calls = []
    orig = store.processing_inventory_snapshot
    def spy(**kw):
        before = dict(store._processing_display_cache); out = orig(**kw)
        calls.append(dict(store._processing_display_cache) == before); return out
    store.processing_inventory_snapshot = spy
    processing_unread.build(store, now=now, live_state=[])
    processing_unread.build(store, now=now, live_state=[], include_read=True, full_history=True)
    assert calls == [True, True], 'both windows were served from the cache'


def test_named_lookup_reads_the_unread_window_first_and_only_then_the_whole_history(store):
    recent = add(store, 'Recent named item')
    old = add(store, 'Ancient named item', sent='2020-01-01 09:00:00')
    store._exec('UPDATE message SET CreatedAt=? WHERE MessageId=?', ('2020-01-01 09:00:00', old))
    store.reconcile_processing_membership()
    windows = []
    orig = store.processing_inventory_snapshot
    def spy(**kw): windows.append(kw.get('history_days')); return orig(**kw)
    store.processing_inventory_snapshot = spy
    item = funnel.next_item(store, f'msg:{recent}')
    assert item and item['mid'] == recent
    assert windows and all(w < 36500 for w in windows), windows
    windows.clear()
    item = funnel.next_item(store, f'msg:{old}')
    assert item and item['mid'] == old
    assert windows and all(w < 36500 for w in windows), 'a named item past the window is looked up by its name (_rail_lookup)'


def test_a_lookup_past_the_window_projects_its_own_thread_and_never_the_whole_history(store, monkeypatch):
    """A task opened from search past the window built a rail of the whole history to keep one card: every root projected, ~7,800 on
    a real home, 9-12 s (2026-12-08). The lookup projects the named root and the roots on its conversation, and the card is the one
    the whole-history build gives - its thread's later reply on another root included."""
    old = '2020-01-01 09:00:00'
    for n in range(30): add(store, f'Old {n}', sent=old)
    tid = store.create_task({'Title': 'Old task', 'Kind': 'task', 'Status': 'done'}, 'fixture')
    asked = add(store, 'Thread', tid=tid, status='routed', sent=old)
    store.add_message({'ExternalId': 'reply', 'ConversationId': 'Thread', 'Channel': 'email', 'SourceName': 'fixture@example.test',
                       'FromName': 'Alex Doyle', 'FromEmail': 'alex@northwind.example', 'Subject': 'Re: Thread', 'BodyText': 'Done.',
                       'Status': 'context', 'Direction': 'out', 'SentAt': '2020-01-02 09:00:00'})
    store._exec("UPDATE message SET CreatedAt=SentAt")
    add(store, 'Recent')
    store.reconcile_processing_membership()
    projected, orig = [], store._processing_snapshot_cursor
    monkeypatch.setattr(store, '_processing_snapshot_cursor', lambda cur, root, **kw: projected.append(root) or orig(cur, root, **kw))
    for key in (f'task:{tid}', f'msg:{asked}'):
        funnel.build(store, keep_surfaced=True)          # the rail, as the page holds it
        projected.clear()
        got = funnel.next_item(store, key, include_surfaced=True)
        assert got and got.get('tid') == tid, key
        assert len(set(projected)) <= 2, f'{len(set(projected))} roots projected to look up {key}'
        assert got == funnel._present_one(store, _whole(store, key, full_history=True)), key


def _whole(store, key, **kw):
    """The pre-P4 lookup: every root carded, the first answering to `key` kept."""
    return next((i for i in funnel.build(store, keep_surfaced=True, **kw)['items'] if i['key'] == key or key in i.get('aliases', [])), None)


def test_a_keyed_lookup_finds_the_card_the_whole_build_finds_and_cards_nothing_else(store, monkeypatch):
    """GET /api/concierge restores Current on every chat read and every 30 s tick, and the lookup carded every root to keep
    one: ~300 ms in the window, ~3 s outside it, each time (P4, 2026-10-12). A keyed build must return the SAME card -
    same key, aliases, lane, revision - for every name a card answers to, in either window, and card nothing else."""
    tid = store.create_task({'Title': 'Open task', 'Kind': 'task', 'Status': 'open'}, 'fixture')
    add(store, 'Recent', tid=tid, status='routed')
    add(store, 'Recent reply', sent=(datetime.now() + timedelta(minutes=1)).isoformat(' '))
    shown = add(store, 'Shown already')
    old = add(store, 'Ancient', sent='2020-01-01 09:00:00')
    store._exec('UPDATE message SET CreatedAt=? WHERE MessageId=?', ('2020-01-01 09:00:00', old))
    # ...reconciled once the chat log's worker has judged the task its mail queued (origin.judge writes it a beat later)
    from taskuary import chatlog
    assert chatlog.settled(30); store.reconcile_processing_membership()
    funnel.settle(store, f'msg:{shown}', 'surfaced', read=True)
    carded, orig = [], processing_unread.card_for
    monkeypatch.setattr(processing_unread, 'card_for', lambda s, item, *a, **k: carded.append(item['item_id']) or orig(s, item, *a, **k))
    for history in (False, True):
        cards = funnel.build(store, keep_surfaced=True, full_history=history)['items']
        assert any(c.get('mid') == old for c in cards) == history
        for card in cards:
            for key in [card['key'], *card['aliases']]:
                carded.clear()
                got = next(i for i in funnel.build(store, keep_surfaced=True, full_history=history, keys=[key])['items']
                           if i['key'] == key or key in i['aliases'])
                assert carded and set(carded) == {card['processing_id']}, (key, carded)
                assert got == _whole(store, key, full_history=history), key
    # ...and next_item returns what the whole-build lookup returned, outside the window included
    for key in (f'msg:{old}', f'msg:{shown}', f'task:{tid}', 'processing:nothing-here'):
        whole = _whole(store, key) or _whole(store, key, full_history=True)
        assert funnel.next_item(store, key, include_surfaced=True) == funnel._present_one(store, whole), key


def test_a_batch_key_looks_up_its_members_without_carding_the_rail(store, monkeypatch):
    """The fyi batch the page holds as Current: the same handful, by key or alias, in the same order - from its members' cards alone."""
    for title in ('One', 'Two', 'Three', 'Four'): add(store, title)
    store.reconcile_processing_membership()
    rail = funnel.build(store, keep_surfaced=True)['items']
    key = 'fyis:' + ','.join([rail[0]['key'], rail[1]['aliases'][0], rail[2]['key'], 'processing:gone'])
    build = funnel.build
    monkeypatch.setattr(funnel, 'build', lambda s, *a, keys=None, **k: build(s, *a, **k))
    whole = funnel.batch_item(store, key)
    monkeypatch.setattr(funnel, 'build', build)
    carded, orig = [], processing_unread.card_for
    monkeypatch.setattr(processing_unread, 'card_for', lambda s, item, *a, **k: carded.append(item['item_id']) or orig(s, item, *a, **k))
    got = funnel.batch_item(store, key)
    assert got == whole and [i['key'] for i in got['items']] == [i['key'] for i in rail[:3]]
    assert sorted(carded) == sorted(i['processing_id'] for i in rail[:3])


def test_an_interrupted_agent_task_is_stopped_work_that_a_look_does_not_clear(store):
    """A restart killed the coding agent's session on TQ-0616. The task list said interrupted / needs you; the
    rail said `queued` "handed to coding agent, not started yet", and one look in chat cleared it from work for
    an hour (2026-09-17). An agent that had it and is gone is `stopped`: the owner's to handle, on the
    rail until they do - a look is not handling it."""
    tid = store.create_task({'Title': 'User Management', 'Assignee': 'agent:coding', 'Kind': 'coding'}, 'fixture')
    store.add_transcript(tid, 'sid-1', 'worked on it for a while', agent='coding')
    store.tag_task(tid, terminal.INTERRUPTED, True, 'shutdown')
    _, unread = both(store)
    card = next(i for i in unread['items'] if i.get('tid') == tid)
    assert card['lane'] == 'stopped' and 'closed while the coding agent had this' in card['why'], card
    funnel.settle(store, card['key'], 'surfaced', read=True)
    _, after = both(store)
    kept = next(i for i in after['items'] if i.get('tid') == tid)
    assert kept['unread'] and kept['lane'] == 'stopped' and kept['actionable'], 'shown, and still on the rail in its place'
    # ...and a task nothing ever started is still the queue it always was
    fresh = store.create_task({'Title': 'Never started', 'Assignee': 'agent:coding', 'Kind': 'coding'}, 'fixture')
    _, more = both(store)
    assert next(i for i in more['items'] if i.get('tid') == fresh)['lane'] == 'queued'


def test_a_thank_you_triage_filed_after_the_close_does_not_bring_the_task_back(store):
    """A task closed in the morning came back under FYI in the afternoon because its sender wrote "thank you!" -
    triage judged it fyi (no new ask) and filed it, yet any line of theirs after the close counted as new work
    (the owner, 2026-10-05: "why is task 942 in FYI?? it should never be there, i closed it"). A filed line is not
    an arrival: only one triage kept as work brings a closed task back."""
    tid = store.create_task({'Title': 'Adjust a time entry', 'Kind': 'task', 'Status': 'open'}, 'fixture')
    add(store, 'Time entry', tid=tid, status='routed')
    both(store)
    store.update_task(tid, {'Status': 'done'}, 'owner')
    add(store, 'Time entry', tid=tid, status='filed', sent=(datetime.now() + timedelta(minutes=1)).isoformat(' '))
    _, after = both(store)
    assert [i for i in after['items'] if i['tid'] == tid] == [], 'a filed thank-you is not new work'
    add(store, 'Time entry', tid=tid, status='routed', sent=(datetime.now() + timedelta(minutes=2)).isoformat(' '))
    _, later = both(store)
    assert [i for i in later['items'] if i['tid'] == tid], 'a real ask after the close still comes back'


def test_a_start_held_for_a_repository_stays_on_the_rail_saying_so(store):
    """Nobody on it and no repository: the start answered "which repository?" on a sheet that closed at once, and the task
    read as the owner's own quiet todo (the owner, 2026-10-12: "if i don't fill it out it should warn me at least?")."""
    tid = store.create_task({'Title': 'Go through the budget inputs', 'Kind': 'coding', 'Status': 'open'}, 'owner')
    funnel.hold_for_repo(store, tid, 'I could not tell which checkout this belongs in')
    _, unread = both(store)
    card = next(i for i in unread['items'] if i.get('tid') == tid)
    assert card['lane'] == 'queued' and 'needs to know where the code is' in card['why'], card    # a state, never a button the row may not show
    assert 'needs to know where the code is' in card['why_idle']


def test_a_sender_writing_again_after_the_agent_is_on_you_saying_so(store):
    """Not "you ended the session" from days before, and not "handed to coding agent" (the owner, 2026-10-12)."""
    old = (datetime.now() - timedelta(days=5)).isoformat(' ')
    tid = store.create_task({'Title': 'Access list review', 'Kind': 'coding', 'Status': 'open', 'Assignee': 'agent:coding'}, 'router')
    store.add_transcript(tid, 's1', 'screen', agent='coding')
    store._exec('UPDATE transcript SET CreatedAt=? WHERE TaskId=?', (old, tid))
    store.tag_task(tid, terminal.SAVED, True, 'owner')
    add(store, 'Re: access list', tid=tid, status='routed')
    _, unread = both(store)
    card = next(i for i in unread['items'] if i.get('tid') == tid)
    assert card['lane'] == 'asked' and card['why'] == 'Fixture wrote again since the coding agent finished', card
