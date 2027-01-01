"""'N ARRIVED TODAY' COUNTS ARRIVALS (trust audit F2, 2026-10-28): the rail's header counted the unread cards, so it fell 16 -> 11 -> 9 as the
owner read them. The pile carries when each recent message came in, read or not; the page counts the ones on its own today."""
from datetime import datetime, timedelta
from taskuary import processing_unread
from taskuary.store import MemoryStore
from taskuary.testing import Factory


def test_arrivals_are_every_recent_inbound_message_read_or_not():
    s, now = MemoryStore(), datetime.now()
    f, at = Factory(s), lambda h: (now - timedelta(hours=h)).strftime('%Y-%m-%d %H:%M:%S')
    a = f.message(subject='Badge access', from_email='erin@northwind.example', sent_at=at(1))
    f.message(subject='Badge access', from_email='erin@northwind.example', sent_at=at(2), status='ignored')     # read and put away
    f.message(subject='RE: Badge access', direction='out', from_email='alex@northwind.example', sent_at=at(0.5))   # the owner's own
    f.message(subject='Old thread', from_email='ray@northwind.example', sent_at=at(60))                          # days ago
    f.message(subject='Standup', channel='teams', from_email='gail@northwind.example', sent_at=at(3))
    q = processing_unread.query_for(s)
    got = processing_unread.arrived(s, now, q)
    assert sorted(got) == sorted([at(1), at(2), at(3)])
    s._exec("UPDATE message SET Status='filed' WHERE MessageId=?", (a,))
    assert len(processing_unread.arrived(s, now, q)) == 3, 'reading or filing a message never takes it out of what arrived'
    assert processing_unread.arrived(s, now, {**q, 'channel': ['teams']}) == [at(3)], 'a filtered rail counts only what it shows'


def test_a_report_run_that_found_nothing_is_not_an_arrival():
    """A scheduled check that came back with nothing (0 rows), held off the Timeline by its own line, landed as a row put down at once -
    and still counted one more in "arrived today", on a day nothing came in. A run that found something still counts."""
    import json
    from unittest import mock
    from taskuary import reports
    s, now = MemoryStore(), datetime.now()
    sid = s.save_source({'Channel': 'report', 'Address': 'Overdue invoices', 'Active': 1, 'ConfigJson': json.dumps(
        {'title': 'Overdue invoices', 'route': {'timeline': {'how': 'rule', 'rule': 'something_came_back'}}})}, 't')
    run = lambda head, rows: mock.patch.object(reports, 'render_report', return_value=(head, rows))
    with run('0 rows', ''): reports.run_report_source(s, s.get_source(sid), None)
    q = processing_unread.query_for(s)
    assert processing_unread.arrived(s, now, q) == [], 'nothing found is nothing arrived'
    with run('2 rows', '{"invoice": "INV-1001"}\n{"invoice": "INV-1002"}'): reports.run_report_source(s, s.get_source(sid), None)
    assert len(processing_unread.arrived(s, now, q)) == 1, 'a run with something in it reached the Timeline and is an arrival'


def test_a_tasks_row_carries_its_goal_as_the_title_to_draw():
    "A task's row reads by its Goal - what it is for - not the subject of the mail that opened it, on one line."
    from taskuary import funnel
    s, now = MemoryStore(), datetime.now()
    def opened(title, **kw):
        t = s.create_task({'Title': title, 'Status': 'open', 'OriginBase': 'owner', **kw}, 'owner')
        s.add_message({'TaskId': t, 'ExternalId': f'e{t}', 'Channel': 'email', 'Subject': title, 'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example',
                       'SentAt': (now - timedelta(hours=1)).strftime('%Y-%m-%d %H:%M:%S'), 'BodyText': 'Could you?', 'Status': 'routed'})
        return t
    with_goal = opened('RE: Badge access', Goal='Get Erin a  badge\nby Friday')
    s.reconcile_processing_membership(fixed_now=now.strftime('%Y-%m-%d %H:%M:%S')); funnel.invalidate()
    cards = {c['tid']: c for c in processing_unread.build(s, live_state=[], include_read=True)['items'] if c.get('tid')}
    assert cards[with_goal]['task_name'] == 'Get Erin a badge by Friday', cards[with_goal]
    assert cards[with_goal]['title'] != cards[with_goal]['task_name'], 'the mail\'s own subject is still the row\'s title for every other reader'
    # ...and renamed by a reply that asks for something else, it wears that name, as its page does - never the goal it was opened with
    s.update_task(with_goal, {'Title': 'Try the sign-in after the password reset'}, 'router'); funnel.invalidate()
    cards = {c['tid']: c for c in processing_unread.build(s, live_state=[], include_read=True)['items'] if c.get('tid')}
    assert cards[with_goal]['task_name'] == 'Try the sign-in after the password reset', cards[with_goal]


def test_what_he_asked_for_himself_is_called_by_its_name_and_finished_is_his_to_mark_done():
    "His row read 'send it. two things: i need a list...', and its card said Send to agent over the finished list (the thirteenth new user, 2026-12-31)."
    from taskuary import buttons, funnel, funnel_presentation
    s, now = MemoryStore(), datetime.now(); said = 'send it. two things: a list for the Leeds depot, and remind me friday'
    t = s.create_task({'Title': 'Opening a small depot in Leeds', 'Summary': said, 'Goal': said, 'Status': 'open', 'OriginBase': 'owner', 'Source': 'assistant', 'SourceRef': 'assistant:agent'}, 'owner')
    s.add_message({'TaskId': t, 'ExternalId': f'own:{t}', 'Channel': 'own', 'Subject': 'Opening a small depot in Leeds', 'FromName': 'You', 'SentAt': now.strftime('%Y-%m-%d %H:%M:%S'), 'BodyText': said, 'Status': 'routed'})
    s.reconcile_processing_membership(fixed_now=now.strftime('%Y-%m-%d %H:%M:%S')); funnel.invalidate()
    card, = [c for c in processing_unread.build(s, live_state=[], include_read=True)['items'] if c.get('tid') == t]
    assert card['task_name'] == 'Opening a small depot in Leeds'
    assert funnel_presentation.move_of({'kind': 'wrapup', 'lane': 'yours'}) == buttons.label('close')
