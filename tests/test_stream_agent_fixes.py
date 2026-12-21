"""THE AGENT ON A STREAM OF CHAT LINES (the owner, 2026-11-09, after an audit replayed one colleague's afternoon of bug reports in a group chat):
the plumbing around the agent, not the model, made it tiring - a false "your earlier reply may already have gone out", a stale "the owner's
part now", the owner's one phone line wiping a six-point draft, a greeting that left the real asks with no agent, a fresh draft withdrawn as
old, a finished turn woken again, Resume's words on a carry-on nobody pressed, "remind me" setting the agent's alarm. Invented people.
"""
from taskuary.card import waiting_row
import json, shutil
from unittest import mock

from taskuary import agenttools, channels, chatlog, config, general, hooks, ingest, outputs, proposals, server, wrapup, turnend
from taskuary.store import MemoryStore
from test_carry_on import ingested, mail, store
from test_freshness_walk import stamp, teams_task
from test_own_ask_no_reply import own_task
from test_withdraw_any_unsent import call


# ── F1: a reply that took the old one's place is said so, never "nothing to withdraw" ──────────────────────────────────────────────────
def test_a_draft_this_call_superseded_reads_as_replaced():
    s = MemoryStore(); tid = own_task(s, 'general')
    old = s.add_review({'TaskId': tid, 'Kind': 'draft_reply', 'Status': 'pending', 'DraftText': 'Hi Ray - noted.'})
    was = [{'rid': old, 'kind': 'draft_reply', 'to': 'ray@northwind.example', 'what': 'the reply to ray@northwind.example'}]
    s.decide_review(old, 'closed_unsent', None, 'agent', note='superseded - a later turn\'s reply took its place')   # the new reply did it
    doors = {'withdraw': lambda *a, **k: {'ok': False, 'why': 'nothing unsent is waiting on this task, so there is nothing to withdraw'}}
    got = agenttools.replaced(s, doors, tid, was, {'ok': True, 'review_id': old + 1}, str(old), 'the new reply takes its place')
    assert got['replaced'] == old and 'not_replaced' not in got
    # ...and one that is still waiting, or was never there, is still said as not replaced
    assert 'not_replaced' in agenttools.replaced(s, doors, tid, [], {'ok': True, 'review_id': old + 1}, '999', 'x')


def test_the_review_tool_says_replaces():
    assert 'replaces' in agenttools.TOOLS['propose'][2]['properties'] and 'replaces' in agenttools.TOOLS['propose'][1]


# ── F2, F9, F10: the turn's words ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_replan_turn_says_who_did_what_and_no_stale_owners_part():
    follow = {'why': 'another bug on the app', 'thread': {'asking': 'Ray reports a cut-off screen', 'your_part': 'Give Ray your view of the build',
                                                          'others': [{'who': 'Ray Colton', 'did': 'reported the cut-off screen'}]}}
    turn = ingest.replan_turn({'channel': 'whatsapp', 'from_name': 'Ray Colton', 'body': 'the screen is cut off'}, follow)
    assert 'Who did what: Ray Colton - reported the cut-off screen' in turn
    assert "owner's part" not in turn and 'Already handled' not in turn and 'Give Ray your view' not in turn


def test_a_carry_on_turn_is_never_resume():
    # ...a wake on what came in carries no words of Taskuary's at all: the turn reads the task's events (general.to_agent)
    s = MemoryStore(); tid = own_task(s, 'general'); said = []
    from types import SimpleNamespace
    from tests.waiting import until
    ses = SimpleNamespace(send_prompt=lambda text, **k: said.append((text, k)))
    with mock.patch.object(general, 'start_session', return_value=ses):
        assert general.to_agent(s, tid, '', 'router', event=True) == 'woke' and until(lambda: said, 5)
        assert until(lambda: not general.starting(s, tid), 5)         # ...its hand-over through before the next test's world
    assert said[0][0] == '' and said[0][1].get('as_owner') is False


# ── F3: the owner's chat line where no agent may take it (a reply task nothing works) ──────────────────────────────────
def own_line(text): return {'ConversationId': 'teams:robin', 'SentAt': stamp(), 'Channel': 'teams', 'BodyText': text}


def test_his_line_where_no_agent_takes_it_leaves_the_draft_as_it_was_and_asks_no_model():
    # core-strip, 2026-12-10: a second model read the waiting draft against his line and retired or cut it; now nothing but his press touches it
    s = MemoryStore(); tid, _first, rid = teams_task(s)
    with mock.patch('taskuary.llm.build_llm', side_effect=AssertionError('a side read')):
        channels.owner_line(s, tid, {'channel': 'teams'}, None, own_line('voice to text is fixed in 18'))
    assert (s.get_review(rid)['Status'], s.get_review(rid)['DraftText']) == ('pending', 'ok give me 5 mins')


def test_email_keeps_its_retire():
    s = MemoryStore(); tid, _first, rid = teams_task(s, conv='AAQk-x')
    with mock.patch('taskuary.llm.build_llm', side_effect=AssertionError('no model read for a mail')):
        channels.retire_draft_answered_elsewhere(s, tid, {'ConversationId': 'AAQk-x', 'SentAt': stamp(), 'Channel': 'email', 'BodyText': 'Sent.'})
    assert s.get_review(rid)['Status'] == 'superseded'


# ── F4: the first real ask on a watched row starts an agent ────────────────────────────────────────────────────────────────────────
def test_real_work_joining_a_watch_row_starts_its_agent():
    s = store()
    with mock.patch('taskuary.ingest._spawn'), mock.patch('taskuary.senders.wrote_to', return_value=True):
        out = ingest.ingest_message(s, mail(body='Alex!'), llm=lambda *a, **k: json.dumps({'intent': 'watch', 'kind': 'task', 'why': 'Ray will update'}))
    tid = out['task_id']; assert s.get_task(tid)['Kind'] == 'task'
    _out, spawned = ingested(s, mail(external_id='x2', body='The login page errors on the new build', sent_at='2026-10-28 10:00'))
    t = s.get_task(tid)
    assert spawned == ['_auto_general'] and t['Kind'] == 'general' and not t.get('WatchedAt')
    assert not [c for c in s.list_comments(tid) if 'it is your own task' in c['Body']]


# ── F5: a draft written for the newest message is said so ──────────────────────────────────────────────────────────────────────────
def test_a_draft_the_thread_moved_past_is_never_called_written_for_the_newest_message():
    # the owner, 2026-11-10: the agent drafted on a chat, the owner answered there from the phone, a minute later the sender asked something
    # new - the join re-pinned the old draft to the new line (its freshness marker), and the woken agent was told that draft was "written for
    # this message - keep it", so the answer to the first ask stood as the answer to the second
    s = MemoryStore(); s.set_setting('owner_email', 'alex@northwind.example', 't'); s.remember_trust('whatsapp', 'whatsapp:15550001', 'You vouched')
    wa = lambda ext, body, at: {'external_id': ext, 'channel': 'whatsapp', 'subject': 'Erin Blake', 'body': body, 'from_email': 'whatsapp:15550001',
                                'from_name': 'Erin Blake', 'conversation_id': 'wa:erin', 'sent_at': at, 'source_name': 'Erin Blake', 'mail_meta': {'dm': True}}
    llm = lambda sy, u, **k: json.dumps({'intent': 'reply_only', 'kind': 'task', 'why': 'w', 'asks_owner': True, 'title': 'Erin asks'})
    with mock.patch('taskuary.ingest._spawn') as spawn, mock.patch.object(general, 'provider_options', return_value=[{'pick': 'cli:claude'}]):
        tid = ingest.ingest_message(s, wa('w1', 'Are we still on for Thursday?', stamp(-600)), llm=llm)['task_id']
        ingest.reply_to_agent(s, tid)          # the hand-over, as the spawn runs it
        turnend.unstart(s, tid)
        for who, kind, words in ((general.BRIEF_ACTOR, general.USER_TYPE, 'brief'), ('assistant', general.ASSISTANT_TYPE, 'Drafted it.')):
            s._exec('UPDATE comment SET CreatedAt=? WHERE CommentId=?', (stamp(-500), s.add_comment(tid, who, kind, words)))
        rid = wrapup.agent_reply(s, tid, 'Hi Erin - yes, Thursday stands.', 'assistant')['review_id']
        first = s.get_review(rid)['MessageId']
        # ...written before her next line landed, stamped so: on a slow runner it landed a second later, on a fast one in the same second
        s._exec('UPDATE review SET CreatedAt=?, DraftAt=? WHERE ReviewId=?', (stamp(-300), stamp(-300), rid))
        spawn.reset_mock()
        try: ingest.ingest_message(s, wa('w2', 'great - and can you bring the budget sheet?', stamp(-60)), llm=llm)
        finally: turnend.unstart(s, tid)
    # ...HER NEWER LINE WAITS BY THE BOX WHILE THE REPLY WAITS FOR HIS PRESS (the owner, 2026-12-06: while a card awaits approval the agent
    # waits and nothing happens; locked rule 3): the reply stays his to press, still the answer to her first line - never re-pinned to the
    # newer one ("written for this message") - and nobody is woken until he settles it
    rv = s.get_review(rid)
    assert rv['Status'] == 'pending' and (rv.get('AnswersMid') or rv['MessageId']) == first
    assert not spawn.call_args_list


# ── F6, F11: the to-do list and the owner's reminder ───────────────────────────────────────────────────────────────────────────────
def test_the_todos_tool_adds_rewords_and_folds_duplicates():
    s = MemoryStore(); tid = own_task(s, 'general')
    a, b = s.set_task_checklist(tid, ['Login error', 'Login page error on build 17'], 'triage')
    with mock.patch.object(server, 'store', s):
        got = json.loads(call(tid, 'todos', add=['Voice to text drops words'], merge=[{'ids': [a['id'], b['id']], 'text': 'Login page errors'}])[0])
        assert got['ok']
        said, bad = call(tid, 'todos', reword={'nope': 'x'})
        assert '"ok": false' in said and 'no to-do nope' in said
    assert [i['text'] for i in s.task_checklist(tid)] == ['Login page errors', 'Voice to text drops words']


def test_remind_sets_the_owners_reminder_not_the_agents_check_back():
    import datetime as dt
    day = (dt.date.today() + dt.timedelta(days=3)).isoformat()       # ...a day ahead of whenever the suite runs: a fixed date became today
    s = MemoryStore(); tid = own_task(s, 'general')
    with mock.patch.object(server, 'store', s):
        got = json.loads(call(tid, 'remind', when=day)[0])
    t = s.get_task(tid)
    assert got['ok'] and str(t['RemindAt']).startswith(day) and not t.get('CheckBackAt')
    assert 'remind tool' in agenttools.TOOLS['check_back'][1]

# ── F7: a finished turn is never woken ─────────────────────────────────────────────────────────────────────────────────────────────
# ── F13: the calendar's Connect link, the chat file in the task folder ─────────────────────────────────────────────────────────────
def test_no_calendar_gives_the_connect_link():
    s = MemoryStore(); tid = own_task(s, 'general')
    with mock.patch.object(server, 'store', s), mock.patch('taskuary.calendar.reachable', return_value=False):
        said, bad = call(tid, 'calendar')
    assert not bad and '[Connect a calendar](' in said


def test_the_calendar_switched_off_is_his_card_to_switch_it_on():
    # it answered "No calendar is connected" over a connected one, its Connect link no way past a switch: the call raises the card, once
    s = MemoryStore(); tid = own_task(s, 'general'); s.set_setting('calendar_enabled', '0', 'owner')
    with mock.patch.object(server, 'store', s), mock.patch('taskuary.calendar.reachable', return_value=True):
        said, bad = call(tid, 'calendar'); again, _ = call(tid, 'calendar')
    assert not bad and 'not connected' not in said and 'switched off' in said and "the owner's to press" in said
    cards = s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,))
    assert len(cards) == 1 and json.loads(cards[0]['DraftText'])['changes'][0]['name'] == 'calendar_enabled'
    proposals.execute(s, cards[0], 'owner')
    assert s.get_setting('calendar_enabled') == '1'


def test_a_file_sent_in_the_chat_lands_in_the_task_folder():
    tid = 9871
    up = config.home() / 'attachments' / 'prompt' / '202611' / '20261108-210300-a1b2c3-permission slip.pdf'
    up.parent.mkdir(parents=True, exist_ok=True); up.write_bytes(b'%PDF-1.4 slip')
    try:
        got = outputs.take_in(tid, [str(up), 'C:/elsewhere/not-ours.txt'])
        assert got == [str(outputs.folder(tid) / 'permission slip.pdf')]          # ...and a path that is no upload is no file of his
        assert outputs.named(tid, 'permission slip.pdf').read_bytes() == b'%PDF-1.4 slip'
        assert outputs.take_in(tid, [str(up)]) == got[:1]                    # the same file twice is one copy
    finally: shutil.rmtree(outputs.folder(tid), True); up.unlink()


def test_the_owners_own_line_is_drawn_at_the_time_they_wrote_it():
    s = MemoryStore()
    tid = s.create_task({'Title': 'Northwind app feedback', 'Kind': 'general', 'Status': 'open'}, 'router')
    at = lambda table, key, rid, t: s._exec(f'UPDATE {table} SET CreatedAt=? WHERE {key}=?', (t, rid))
    ray = s.add_message({'TaskId': tid, 'ExternalId': 'wa1', 'ConversationId': 'wa:ops', 'Channel': 'whatsapp', 'FromName': 'Ray Colton',
                         'SentAt': '2026-11-08 21:00:00', 'BodyText': 'The login page errors', 'Status': 'routed'})
    at('message', 'MessageId', ray, '2026-11-08 21:00:00')
    at('comment', 'CommentId', s.add_comment(tid, general.BRIEF_ACTOR, general.USER_TYPE, 'Ray wrote'), '2026-11-08 21:01:00')
    at('comment', 'CommentId', s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'A workaround is to reload.'), '2026-11-08 21:05:00')
    late = s.add_message({'TaskId': tid, 'ExternalId': 'wa2', 'ConversationId': 'wa:ops', 'Channel': 'whatsapp', 'FromName': 'Ray Colton',
                          'SentAt': '2026-11-08 21:30:00', 'BodyText': 'Downloads pop up too', 'Status': 'routed'})
    at('message', 'MessageId', late, '2026-11-08 21:30:00')
    mine = s.add_message({'TaskId': tid, 'ExternalId': 'wa0', 'ConversationId': 'wa:ops', 'Channel': 'whatsapp', 'FromName': 'You',
                          'SentAt': '2026-11-08 21:00:30', 'BodyText': 'Ray, which build?', 'Status': 'context', 'Direction': 'out'})
    at('message', 'MessageId', mine, '2026-11-08 21:40:00')                  # filed on the task late, written early
    order = [w['words'] for m in general.shown_history(s, tid) for w in m.get('mail') or []]
    assert order.index('Ray, which build?') < order.index('Downloads pop up too')


# ── the owner's line on a chat: the agent's to re-plan, never a side read in its name (the owner, 2026-11-09 and 2026-11-10) ──────────────
CONV = 'wa:erin'


def chat_task(s, live=False):
    "A general task on a WhatsApp chat: Erin asked, the agent answered and left a draft; `live`: its next turn is already at work."
    tid = s.create_task({'Title': 'Budget meeting today?', 'Kind': 'general', 'Status': 'open'}, 'router')
    mid = s.add_message({'TaskId': tid, 'ExternalId': 'wa1', 'ConversationId': CONV, 'Channel': 'whatsapp', 'FromName': 'Erin Blake',
                         'FromEmail': 'whatsapp:15550001', 'SentAt': stamp(-600), 'BodyText': 'still on for 3pm? and is the room booked?', 'Status': 'routed'})
    from taskuary import senders
    senders.vouch(s, s.list_messages(tid))                     # ...Erin is someone he knows: a stranger's task draws no card until Trust
    for who, kind, words in ((general.BRIEF_ACTOR, general.USER_TYPE, 'brief'), ('assistant', general.ASSISTANT_TYPE, 'Drafted the answer.')):
        s._exec('UPDATE comment SET CreatedAt=? WHERE CommentId=?', (stamp(-500), s.add_comment(tid, who, kind, words)))
    rid = s.add_review({'TaskId': tid, 'MessageId': mid, 'ConversationId': CONV, 'Kind': 'draft_reply', 'Status': 'pending', 'SentAt': stamp(-600),
                        'DraftText': 'Hi Erin - yes, 3pm stands, and the room is booked till 4.'})
    if live: turnend.start(s, tid)
    return tid, rid


def say_on_chat(s, text='yes 3pm, same room', at=None):
    "-> each hand-over to an agent it made, by the one road (general.to_agent): (the task, its keywords)"
    with mock.patch('taskuary.ingest._spawn'), mock.patch.object(general, 'to_agent', return_value='told') as told, \
         mock.patch.object(general, 'provider_options', return_value=[{'pick': 'cli:claude'}]):
        channels.ingest_own_message(s, {'external_id': 'me1', 'channel': 'whatsapp', 'conversation_id': CONV, 'sent_at': at or stamp(-60), 'body': text,
                                        'from_email': 'me'}, 'your line in the chat')
    return [(c.args[1], c.kwargs) for c in told.call_args_list]


def test_the_owners_line_over_a_waiting_draft_wakes_the_agent_and_nothing_else_touches_the_draft():
    # the owner, 2026-11-09: "if we respond show on left side and then agent reevaluates if action still required" - a second model retired or
    # cut the agent's draft in its name, and the agent never heard the line until something else woke it
    s = MemoryStore(); tid, rid = chat_task(s)
    try: went = say_on_chat(s)
    finally: turnend.unstart(s, tid)
    assert went == [(tid, {'event': True, 'drawn': True})], 'his line outside the app is an event its agent is woken on, once'
    rv = s.get_review(rid)
    assert rv['Status'] == 'pending' and rv['DraftText'] == 'Hi Erin - yes, 3pm stands, and the room is booked till 4.'     # the agent's to keep or withdraw
    from taskuary import events
    lb = events.take(s, tid)[0]
    assert "The owner's own message on the thread" in lb and 'yes 3pm, same room' in lb and f'Card rv{rid} ' in lb


def test_the_owners_line_while_a_turn_works_is_its_next_turn():
    # the night run, 2026-11-09: a turn started a second before the owner's "yes 3pm, same room" ended "check your calendar before Send" - its
    # closing words were re-read by a side model; now the line is the agent's own next turn, queued behind the one at work
    s = MemoryStore(); tid, _ = chat_task(s, live=True)
    try: went = say_on_chat(s)
    finally: turnend.unstart(s, tid)
    assert went == [(tid, {'event': True, 'drawn': True})]
    from taskuary import events
    assert 'yes 3pm, same room' in events.take(s, tid)[0], 'the turn it is owed reads his line from the events'


def test_a_line_with_no_draft_and_no_turn_at_work_stays_context_for_the_next_turn():
    # the owner, 2026-11-08: "it should show what i sent ... even if it does not trigger as a prompt"
    s = MemoryStore(); tid, rid = chat_task(s); s.decide_review(rid, 'sent', None, 'owner')
    from taskuary import events
    assert say_on_chat(s) == [] and 'yes 3pm, same room' in events.take(s, tid)[0]


def test_where_no_agent_may_take_the_line_no_model_settles_the_draft_for_it():
    s = MemoryStore(); s.set_setting('answer_to_agent', 'off', 't'); tid, rid = chat_task(s)
    with mock.patch('taskuary.llm.build_llm', side_effect=AssertionError('a side read')), mock.patch('taskuary.ingest._spawn') as spawn:
        channels.ingest_own_message(s, {'external_id': 'me1', 'channel': 'whatsapp', 'conversation_id': CONV, 'sent_at': stamp(-60),
                                        'body': 'yes 3pm, same room', 'from_email': 'me'}, 'your line in the chat')
    assert not spawn.called and s.get_review(rid)['Status'] == 'pending'


def test_a_draft_rewritten_in_a_later_turn_is_that_turns_card_and_the_old_one_its_record():
    # the owner, 2026-11-10 ("terrible bug?? why did this not create the draft email action card?"): a reply already waited - written before
    # any turn of the agent's - and his line asked for a short one with a file. The agent's new letter was written INTO that old review, so its
    # card stayed at the old draft's place far above, and the new turn drew no card at all
    s = MemoryStore(); tid = s.create_task({'Title': 'Vendor review', 'Status': 'in_progress'}, 't')
    mid = s.add_message({'TaskId': tid, 'ExternalId': 'm1', 'Channel': 'email', 'FromName': 'Paula Vance', 'FromEmail': 'paula@vendor.example',
                         'SentAt': '2026-11-10 08:00:00', 'BodyText': 'Your review of the tool?', 'Status': 'routed'})
    old = s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft_reply', 'Status': 'pending', 'DraftText': 'A long review of every flaw.'})
    s._exec("UPDATE review SET CreatedAt='2026-11-10 08:01:00' WHERE ReviewId=?", (old,))
    for at, who, kind, words in (('2026-11-10 08:02:00', 'assistant', general.ASSISTANT_TYPE, 'Read it.'),
                                 ('2026-11-10 09:00:00', 'owner', general.USER_TYPE, 'reply with the file attached, short, keep the real flaws')):
        s._exec('UPDATE comment SET CreatedAt=? WHERE CommentId=?', (at, s.add_comment(tid, who, kind, words)))
    new = wrapup.agent_reply(s, tid, 'Short version: two real flaws, sheet attached.', 'assistant')['review_id']
    assert new != old, 'a new review - its card stands in the turn that wrote it'
    assert s.get_review(old)['Status'] == 'closed_unsent' and s.get_review(old)['DecideNote'] == wrapup.REPLACED
    turn = s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Replaced the waiting draft with the short one.')
    assert s.snap_draft(new, turn)


def test_a_draft_the_agent_keeps_after_the_owner_prompted_is_raised_again_as_the_new_turn_s_card():
    # the owner, 2026-11-10: "The second you write ptompt on email action it should go gray and then it should generate new email action box under
    # it" - the page greys the old card for good once he has prompted past it, so a letter the agent files again unchanged (its own, from an
    # earlier turn) is a new card in this turn - written into the old review it stayed grey, and no card was live
    s = MemoryStore(); tid = s.create_task({'Title': 'Vendor review', 'Status': 'in_progress'}, 't')
    mid = s.add_message({'TaskId': tid, 'ExternalId': 'm1', 'Channel': 'email', 'FromName': 'Paula Vance', 'FromEmail': 'paula@vendor.example',
                         'SentAt': '2026-11-10 08:00:00', 'BodyText': 'Your review of the tool?', 'Status': 'routed'})
    old = wrapup.agent_reply(s, tid, 'Two real flaws, details below.', 'assistant')['review_id']
    s._exec("UPDATE review SET CreatedAt='2026-11-10 08:01:00' WHERE ReviewId=?", (old,))
    s._exec('UPDATE comment SET CreatedAt=? WHERE CommentId=?', ('2026-11-10 09:00:00', s.add_comment(tid, 'owner', general.USER_TYPE, 'is that the right tone?')))
    new = wrapup.agent_reply(s, tid, 'Two real flaws, details below.', 'assistant')['review_id']
    assert new != old and s.get_review(old)['Status'] == 'closed_unsent' and s.get_review(old)['DecideNote'] == wrapup.REPLACED
    assert s.get_review(old)['DraftText'] == 'Two real flaws, details below.', 'the old card keeps its words'
    # ...and saved twice in the turn that wrote it, it is one card, rewritten in place
    assert wrapup.agent_reply(s, tid, 'Two real flaws - and one small one.', 'assistant')['review_id'] == new


# ── a coding agent on a chat, after a restart: the owner answers outside, then the sender writes again (the owner, 2026-11-13: "why does it
# say ready to send when there is no email and the ai never processed the final prompt" - "if a new message comes in, it's like typing,
# which should restart the agent"). The live order: the agent drafted a reply at 21:11; Taskuary restarted at 21:24 (the session ended,
# nothing idled in memory); at 21:52 the owner answered on the phone; at 21:53 the sender wrote on, which triage read as an fyi ──────────
def test_after_a_restart_the_owners_outside_answer_and_the_next_line_reach_the_coding_agent_once():
    from taskuary import acpcoding, origin, proposals, senders, waitroom
    s, conv = store(), 'whatsapp:ray@c.us'
    tid = s.create_task({'Title': 'Website build feedback', 'Kind': 'coding', 'Status': 'open', 'Source': 'whatsapp'}, 'router')
    first = s.add_message({'TaskId': tid, 'ExternalId': 'wa:1', 'ConversationId': conv, 'Channel': 'whatsapp', 'FromName': 'Ray Colton',
                           'SentAt': '2026-11-12 21:10:38', 'BodyText': 'The menu is cut off on my phone, can you look?', 'Status': 'routed'})
    s.add_transcript(tid, 'sid-1', 'looked at the menu', agent='coding', cwd='.', ext_id='conv-1', brain='claude')
    rid = s.add_review({'TaskId': tid, 'MessageId': first, 'Kind': 'draft_reply', 'Status': 'pending', 'DraftText': 'Fixed the menu - try now.'})
    s._exec("UPDATE review SET CreatedAt='2026-11-12 21:11:36' WHERE ReviewId=?", (rid,))
    general.IDLED.pop(tid, None); acpcoding.IDLED.pop(tid, None)          # the restart: nothing in memory but the store
    reopened = []
    run = lambda f, *a, **k: f(*a, **k)
    with mock.patch('taskuary.ingest._spawn', side_effect=run), mock.patch.object(senders, 'known', return_value=(True, '')), \
         mock.patch.object(senders, 'wrote_to', return_value=True), mock.patch('taskuary.ingest.has_room', return_value=True), \
         mock.patch.object(origin, 'hold', return_value=None), mock.patch.object(waitroom, 'reopen_coding', side_effect=lambda store, t, notes, said, actor='router': reopened.append(said) or 'resumed'):
        channels.ingest_own_message(s, {'external_id': 'wa:own', 'conversation_id': conv, 'channel': 'whatsapp', 'source_name': 'Ray Colton',
                                        'sent_at': '2026-11-12 21:52:58', 'body': "let's talk it over tomorrow"}, 'your line in this chat - kept for context')
        # ...his answer is the agent's to hear, and the draft he answered past is no longer one to send - in the store, so every surface agrees
        assert len(reopened) == 1 and "let's talk it over tomorrow" in reopened[0]
        assert proposals.passed(s.get_review(rid)) and not s.pending_review(tid, kind='draft')
        ingest.ingest_message(s, {'external_id': 'wa:2', 'conversation_id': conv, 'channel': 'whatsapp', 'from_name': 'Ray Colton',
                                  'from_email': 'ray@c.us', 'source_name': 'Ray Colton', 'sent_at': '2026-11-12 21:53:41',
                                  'body': 'Okay, deal. I will keep testing the site build tonight and send what I find.', 'mail_meta': {'dm': True}},
                              llm=lambda *a, **k: json.dumps({'intent': 'fyi', 'kind': 'coding', 'why': 'he carries on testing',
                                                              'relationship': 'continues', 'existing_task_id': tid}))
    # ...the sender's next line, read as an fyi, reaches the agent all the same - once
    assert len(reopened) == 2 and 'keep testing the site build' in reopened[1]
    assert sum('keep testing the site build' in x for x in reopened) == 1
    assert not s.pending_review(tid, kind='draft')


def test_every_line_triage_read_as_nothing_new_still_reaches_the_agent_a_persons_and_a_notices_alike():
    # the owner, 2026-12-10: triage only routes - whatever lands on a task is its agent's input, an automated notice's repeat too
    from taskuary import acpcoding, origin, senders, waitroom
    s, conv = MemoryStore(), 'whatsapp:ray@c.us'
    tid = s.create_task({'Title': 'Website build feedback', 'Kind': 'coding', 'Status': 'open', 'Source': 'whatsapp'}, 'router')
    s.add_message({'TaskId': tid, 'ExternalId': 'wa:1', 'ConversationId': conv, 'Channel': 'whatsapp', 'FromName': 'Ray Colton',
                   'SentAt': '2026-11-12 21:10:38', 'BodyText': 'The menu is cut off on my phone, can you look?', 'Status': 'routed'})
    s.add_transcript(tid, 'sid-1', 'looked at the menu', agent='coding', cwd='.', ext_id='conv-1', brain='claude')
    general.IDLED.pop(tid, None); acpcoding.IDLED.pop(tid, None)
    reopened, run = [], lambda f, *a, **k: f(*a, **k)
    line = lambda ext, body, cls: ingest.ingest_message(
        s, {'external_id': ext, 'conversation_id': conv, 'channel': 'whatsapp', 'from_name': 'Ray Colton', 'from_email': 'ray@c.us', 'source_name': 'Ray Colton',
            'sent_at': '2026-11-12 21:53:41', 'body': body, 'mail_meta': {'dm': True}},
        llm=lambda *a, **k: json.dumps({'intent': 'fyi', 'kind': 'coding', 'why': 'the same again', 'repeat': 'same', 'sender_class': cls,
                                        'relationship': 'continues', 'existing_task_id': tid}))
    with mock.patch('taskuary.ingest._spawn', side_effect=run), mock.patch.object(senders, 'known', return_value=(True, '')), \
         mock.patch.object(senders, 'wrote_to', return_value=True), mock.patch('taskuary.ingest.has_room', return_value=True), \
         mock.patch.object(origin, 'hold', return_value=None), mock.patch.object(waitroom, 'reopen_coding', side_effect=lambda store, t, notes, said, actor='router': reopened.append(said) or 'resumed'):
        line('wa:2', 'It is still cut off on my phone.', 'person')
        assert len(reopened) == 1 and 'still cut off' in reopened[0]
        line('wa:3', 'Build 41 failed again.', 'automated')
    assert len(reopened) == 2 and 'Build 41' in reopened[1]


# ── ...and where NO agent may take that line yet - the switch off, no AI, every slot taken - the draft's row still reads pending: its agent
# decides about its own draft once it hears the line. Until then the chat greyed it while the header's pill, the rail and the board said
# "ready to send" off the row. One rule says a draft is written past (proposals.written_past), and every surface reads it ──────────────────
def test_a_draft_the_thread_moved_past_reads_the_same_on_the_pill_the_rail_and_the_chat_before_any_agent_hears_it():
    from taskuary import conversation, proposals, taskstate
    s = MemoryStore(); tid, rid = chat_task(s)
    s._exec('UPDATE message SET CreatedAt=? WHERE TaskId=?', (stamp(-600), tid)); s._exec('UPDATE review SET CreatedAt=? WHERE ReviewId=?', (stamp(-400), rid))
    lit = lambda: [c['status'] for x in conversation.items(s, tid)['items'] for c in ([x] if x['kind'] == 'card' else x.get('cards') or [])]
    from taskuary import funnel
    rail = lambda: [(i.get('lane'), i.get('rid')) for i in funnel.build(s)['items'] if i.get('tid') == tid and i.get('rid')]
    chatlog.settled(); assert waiting_row(s, tid)['ReviewId'] == rid and taskstate.state(s, s.get_task(tid)) == 'approve' and lit() == ['pending']
    assert rail() == [('approve', rid)] and [r['ReviewId'] for r in s.waiting_reviews()] == [rid]
    # his own answer on the phone, a minute ago; nothing starts (no agent may), so nothing hears it
    s.add_message({'TaskId': tid, 'ExternalId': 'me1', 'ConversationId': CONV, 'Channel': 'whatsapp', 'FromName': 'You', 'SentAt': stamp(-60),
                   'BodyText': 'yes 3pm, same room', 'Status': 'context', 'Direction': 'out'})
    assert s.get_review(rid)['Status'] == 'pending' and proposals.written_past(s, tid) == {rid}          # the agent's to decide, once it hears
    chatlog.settled(); assert waiting_row(s, tid) is None and lit() == ['passed']
    assert rail() == [] and s.waiting_reviews() == []                                                    # the rail's row (and the pill that reads it), every list of what waits
    for row in (s.get_task(tid), {**s.get_task(tid), 'ReviewStatus': 'pending'}):                       # the list's row carries its ReviewStatus
        assert taskstate.state(s, row) != 'approve', taskstate.state(s, row)
    # ...and a draft written AFTER that line is its answer: lit everywhere
    new = s.add_review({'TaskId': tid, 'ConversationId': CONV, 'Kind': 'draft_reply', 'Status': 'pending', 'DraftText': 'Erin - 3pm, same room.'})
    chatlog.settled(); assert proposals.written_past(s, tid) == {rid} and waiting_row(s, tid)['ReviewId'] == new


def test_a_strangers_message_held_behind_trust_never_takes_send_off_the_reply_that_waits(monkeypatch):
    """Recorded on the real CLI, 2026-11-15: a stranger wrote on a trusted thread. Their words are handed to no agent until Trust - and the
    reply waiting for the colleague turned to "Earlier draft - not sent; set aside when you moved on" with no Send, the header "agent done":
    he could not answer her without trusting the stranger. A message held behind Trust has not moved the conversation on."""
    from taskuary import conversation, origin, proposals, taskstate
    s = MemoryStore(); tid, rid = chat_task(s)
    s._exec('UPDATE message SET CreatedAt=? WHERE TaskId=?', (stamp(-600), tid)); s._exec('UPDATE review SET CreatedAt=? WHERE ReviewId=?', (stamp(-400), rid))
    origin.raise_to(s, tid, 'trusted', 'owner')                       # he trusted Erin's thread; the agent drafted her answer
    mid = s.add_message({'TaskId': tid, 'ExternalId': 'wa2', 'ConversationId': CONV, 'Channel': 'whatsapp', 'FromName': 'Omar Keller',
                         'FromEmail': 'whatsapp:15559999', 'SentAt': stamp(-60), 'BodyText': 'Hello, Omar here - can I join?', 'Status': 'routed'})
    lit = lambda: [c['status'] for x in conversation.items(s, tid)['items'] for c in ([x] if x['kind'] == 'card' else x.get('cards') or [])]
    assert (origin.hold(s, tid) or {}).get('mids') == [mid], 'the stranger is held, by the one function that says so'
    assert proposals.written_past(s, tid) == set()
    chatlog.settled(); assert waiting_row(s, tid)['ReviewId'] == rid and lit() == ['pending'] and taskstate.state(s, s.get_task(tid)) == 'approve'
