"""THE SKELETON HOLDS WHATEVER THE AGENT DOES (tests/coreworld.py): timelines on one task through the real code, each step held to the chat's
invariants - order, each thing once, nothing under a waiting card, one wake a settle, every press answered, reload == live. Each scenario is
the shape of a class of bug the walks kept finding (2026-11-26..12-03), with invented people; each runs in seconds."""
import time

import pytest

import coreworld as W
from coreworld import ERIN, PAULA, RAY

pytestmark = [pytest.mark.timeout(150)]

TASK = {'intent': 'task', 'kind': 'general', 'title': 'Erin asks for the Q3 numbers'}
REPLY = {'intent': 'reply_only', 'kind': 'task', 'title': 'Erin asks if Tuesday works'}
DONE = ('end_turn', {'did': 'The reply waits for your Send.', 'nothing_left': True})
GAIL = dict(from_email='gail@northwind.example', from_name='Gail Moreno')


def kinds(r) -> list: return [k for k, _, _, _ in W.flat(r.conv())]
def tops(r) -> list: return [x['kind'] for x in r.conv()['items']]


# ── ORDER: the chat stands in the order things happened ────────────────────────────────────────────────────────────────────────────
def test_a_message_that_started_the_task_stands_above_the_turn_it_began(tmp_path, monkeypatch):
    """The owner's live task, 2026-12-03: a Teams message made a task, its agent began most of a minute later (the start was queued), and the
    message was drawn under the agent's whole turn - written into the chat only once the turn was over."""
    with W.world(tmp_path, monkeypatch) as r:
        r.s.set_setting('auto_sessions', '0', 'owner')
        r.teams(TASK, body='Can you pull the Q3 numbers for the board deck?', from_email=ERIN, from_name='Erin Blake')
        time.sleep(2.1)                                   # the sleep is the point: stamps a second apart - the start waits its turn: the agent begins seconds after the message came
        # ...and Taskuary says a line of its own on the task before the agent's first turn, as a start on a stand-in AI does ("Running on ...",
        # general.Session) - the chat's ledger then read the task as one from before it, and the message as older than the hand-over
        from taskuary import general, sessionrecord
        r.s.add_comment(r.tid, sessionrecord.NOTE_ACTOR, general.ASSISTANT_TYPE, 'Running on Northwind AI - the usual one is not answering.')
        r.s.set_setting('auto_sessions', '3', 'owner')
        from taskuary import blackboard
        blackboard.drain(r.s)
        r.at_work(label='the turn it began, at work')
        assert tops(r)[0] == 'arrival' and tops(r)[-1] == 'turn', tops(r)
        r.answer('The Q3 numbers: revenue 1.2M, costs 0.9M.')
        assert tops(r)[0] == 'arrival' and tops(r)[-1] == 'turn', tops(r)
        assert r.bad == [], r.bad


def test_what_comes_in_while_a_turn_works_waits_by_the_box_and_is_heard_once(tmp_path, monkeypatch):
    "A second message lands mid-turn: by the box until the agent hears it, then under the turn that was at work, and told to the agent once."
    with W.world(tmp_path, monkeypatch) as r:
        r.arrive(TASK, body='Can you pull the Q3 numbers?')
        r.at_work()
        r.arrive({**TASK, 'refines': False}, body='And the Q2 ones for comparison, please.', label='she writes again mid-turn')
        assert tops(r) == ['arrival', 'turn'] and r.snaps[-1]['working'], (tops(r), r.snaps[-1])
        r.answer('Q3: revenue 1.2M.')
        p = r.turn('Q2 was 1.0M, so Q3 is up 20%.')
        assert 'Q2 ones for comparison' in p and not any('Q2 ones for comparison' in x for x in r.prompts[:-1]), p
        assert tops(r) == ['arrival', 'turn', 'arrival', 'turn'], tops(r)
        assert r.quiet() and r.bad == [], r.bad


# ── WAITING: nothing of the agent's under a card that waits ──────────────────────────────────────────────────────────────────────────
def test_a_card_holds_its_call_and_his_press_answers_it(tmp_path, monkeypatch):
    "Every road blocks at the card's call: nothing is written under it, his press is that call's answer, and nobody is woken for it."
    with W.world(tmp_path, monkeypatch) as r:
        r.arrive(REPLY, body='Are you free Tuesday at 3?')
        r.at_work()
        h = r.held('propose_reply', text='Hi Erin - yes, Tuesday at 3 works.')
        assert h.rid and h.waiting(), ('the call waits at its card', r.bad)
        assert kinds(r)[-1] == 'card', kinds(r)
        r.send(h.rid)
        assert 'Tuesday at 3 works' in str(r.sent), r.sent
        assert 'came_of_it' in h.answer()                 # ...the held call answered by his press: waited for, a slow runner wakes it a beat later
        r.answer('Sent - Tuesday at 3 is confirmed with Erin.')
        assert r.quiet(label='the press was the call\'s answer: no wake'), 'a press a call waited on wakes nobody'
        assert r.wakes == 1 and r.bad == [], (r.wakes, r.bad)


# ── WAKES: one wake a settle, by one rule ────────────────────────────────────────────────────────────────────────────
def test_what_the_agent_does_after_the_press_is_the_same_turn_and_nobody_is_woken(tmp_path, monkeypatch):
    "A card that names its agent's next step: his press answers the call, the step is done in the turn that raised it, and no second turn starts."
    with W.world(tmp_path, monkeypatch) as r:
        r.arrive(REPLY, body='Are you free Tuesday at 3? And can you book the room?')
        r.at_work()
        h = r.held('propose_reply', text='Hi Erin - Tuesday at 3 works; I am booking room 4.', after_press='book room 4 for Tuesday 3pm')
        r.send(h.rid)
        assert 'came_of_it' in h.answer()
        r.results += [r.tool(DONE[0], **DONE[1])]
        r.answer('Sent, and room 4 is booked for Tuesday 3pm.')
        assert r.quiet(label='no wake: the call was answered') and r.wakes == 1, r.wakes
        assert len(r.sent) == 1 and r.bad == [], (r.sent, r.bad)


def test_cards_one_after_another_through_a_restart_each_press_does_its_card_and_wakes_at_most_once(tmp_path, monkeypatch):
    "Two emails, one card at a time: a restart while the first waits, his press wakes the agent once, it raises the second, and that press answers its call."
    with W.world(tmp_path, monkeypatch) as r:
        r.task('Tell Paula and Ray the launch moved')
        r.type('tell Paula and Ray the launch moved to Friday')
        r.at_work()
        h = r.held('propose_email', to=PAULA, subject='Launch moved', text='Hi Paula - the launch moved to Friday. Alex')
        r.crash(h)
        n = r.wakes
        r.send(h.rid, label='send the first, after the restart')
        r.at_work()
        assert r.wakes == n + 1, r.wakes
        h2 = r.held('propose_email', to=RAY, subject='Launch moved', text='Hi Ray - the launch moved to Friday. Alex')
        r.send(h2.rid, label='send the second')
        h2.answer(); r.results += [r.tool(DONE[0], **DONE[1])]
        r.answer('Both know: the launch is Friday.')
        assert r.quiet(label='nobody woken for a press a call waited on') and r.wakes == n + 1, r.wakes
        assert len(r.sent) == 2 and r.bad == [], (r.sent, r.bad)


def test_a_press_that_fails_stays_on_its_card_and_wakes_once(tmp_path, monkeypatch):
    with W.world(tmp_path, monkeypatch, blocks=False) as r:
        r.arrive(REPLY, body='Can you send me the agenda?')
        r.turn('', ('propose_reply', {'text': 'Hi Erin - agenda: budget, hiring, offsite.'}), DONE)
        r.fail, n = 'the mail server refused the message (550 relay denied)', r.wakes
        r.send(label='send - it fails')
        r.turn('It did not go: the mail server refused it. The reply still waits above.', DONE)
        assert r.quiet() and r.wakes == n + 1, r.wakes
        r.send(label='send again - it goes')
        assert r.quiet(label='it went: nobody woken') and r.bad == [], r.bad


# ── PRESSES: every press reaches the server and leaves its result ────────────────────────────────────────────────────────────────────
def test_trust_on_a_strangers_message_starts_the_agent_on_what_was_held(tmp_path, monkeypatch):
    with W.world(tmp_path, monkeypatch) as r:
        who = dict(from_email='sales@vendor.example', from_name='Gail Moreno')
        r.teams(TASK, wrote=False, body='Could you send the spring order quantities by Friday?', **who)
        assert r.quiet(label='held: nothing starts by itself')
        r.type('check what we ordered last spring')
        assert r.quiet(label='his line waits behind Trust')
        got = r.press(f'/api/tasks/{r.tid}/trust', label='press Trust').json()
        assert got.get('started'), got
        p = r.turn('Last spring was 40 units.')
        assert all(x in p for x in ('spring order quantities', 'by Friday')), p
        while not r.quiet(secs=.4): r.turn('Still 40 units.')
        assert 'check what we ordered last spring' in ' '.join(r.prompts), 'his line behind Trust reached the agent'
        assert tops(r)[0] == 'arrival' and tops(r).index('line') < tops(r).index('turn'), tops(r)
        r.press(f'/api/tasks/{r.tid}/trust', label='Trust again', ok=False)
        assert r.quiet(label='a second Trust starts nothing') and r.bad == [], r.bad


def test_dismiss_is_his_no_the_calls_answer_and_wakes_nobody(tmp_path, monkeypatch):
    with W.world(tmp_path, monkeypatch) as r:
        r.arrive(REPLY, body='Are you free Tuesday at 3?')
        r.at_work()
        h = r.held('propose_reply', text='Hi Erin - Tuesday at 3 works.')
        r.dismiss(h.rid)
        h.answer(); r.results += [r.tool('end_turn', did='You dismissed the reply.', nothing_left=True)]
        r.answer('Understood - nothing was sent.')
        assert r.quiet(label='his no: nobody woken') and not r.sent and r.wakes == 1, (r.sent, r.wakes)
        r.type('say Wednesday instead')
        p = r.at_work()
        assert 'say Wednesday instead' in p
        h = r.held('propose_reply', text='Hi Erin - Wednesday works better.')
        r.send(h.rid); h.answer(); r.results += [r.tool(DONE[0], **DONE[1])]
        r.answer('Sent: Wednesday.')
        assert r.quiet() and 'Wednesday' in str(r.sent) and r.bad == [], (r.sent, r.bad)


# ── ALL OF IT AT ONCE: thirty inputs from every side ───────────────────────────────────────────────────────────────────────────
def test_thirty_messages_from_all_sides_each_stand_once_in_the_order_they_were_heard(tmp_path, monkeypatch):
    """Erin, Gail and a Teams room write while the owner types, answers on the thread himself and presses - at rest, mid-turn and under a card
    that waits. Every input is in the chat once, in an order that never changes, and the agent is told each once."""
    with W.world(tmp_path, monkeypatch) as r:
        said, n = [], [0]
        def mail(body, teams=False, **who):
            n[0] += 1; said.append(body)
            # ...each the same ask going on, as triage reads it (same_problem) - the room's lines too, in the task's own conversation: a chat
            # line never joins on a guess, and each made a task of its own, its agent's turns taken for this one's (the run timed out)
            (r.teams if teams else r.arrive)({**TASK, 'refines': False, 'relationship': 'continues', 'existing_task_id': r.tid, 'same_problem': True} if r.tid else TASK, body=body, label=f'in: {body[:24]}',
                                             conversation_id='conv-1', **who)
        def line(text): said.append(text); r.type(text)
        mail('Q3 numbers 01: can you pull revenue?')
        r.at_work()
        for i in range(2, 6): mail(f'Q3 numbers {i:02d}: and the line for region {i}?', teams=i % 2 == 0, **(GAIL if i % 3 == 0 else {}))
        line('thirty 06: use the audited figures only')
        r.answer('Revenue for Q3 is 1.2M (audited).')
        r.at_work()
        h = r.held('propose_reply', text='Hi Erin - Q3 revenue was 1.2M; the regions follow.')
        for i in range(7, 12): mail(f'Q3 numbers {i:02d}: any update on region {i}?', teams=i % 2 == 1, **(GAIL if i % 4 == 0 else {}))
        r.own_reply('thirty 12: I told Erin on the phone - numbers come tomorrow.'); said.append('thirty 12: I told Erin on the phone')
        h.answer(); r.answer('You answered Erin yourself; I set the draft aside.')
        for i in range(13, 20):
            if i % 3 == 0: line(f'thirty {i}: also add region {i} to the sheet')
            else: mail(f'Q3 numbers {i:02d}: thanks, one more thing about region {i}', teams=i % 2 == 0, **(GAIL if i % 5 == 0 else {}))
        while not r.quiet(secs=.4): r.turn(f'Noted - working through what came in ({r.wakes}).')
        for i in range(20, 31): mail(f'Q3 numbers {i:02d}: closing note {i}', teams=i % 2 == 0, **(GAIL if i % 2 else {}))
        # ...quiet for longer than a burst is gathered (ingest.PASS_GATHER): the turn its last lines wait for has started by then
        from taskuary import ingest
        while not r.quiet(secs=ingest.PASS_GATHER + 1): r.turn(f'All of it is in the sheet now ({r.wakes}).')
        c = r.conv()
        drawn = ' '.join(str(x.get('words') or x.get('text') or '') + ' '.join(str(e.get('words') or '') for e in x.get('earlier') or []) for x in c['items'] if x['kind'] in W.INPUTS)
        assert not c['pending'] and not c['working'], (c['pending'], c['working'])
        assert [s for s in said if drawn.count(s) != 1] == [], 'each input stands in the chat once'
        told = '\n'.join(r.prompts)
        assert [s for s in said if s not in told] == [], 'each input reached the agent'
        assert r.bad == [], r.bad


# ── WALK 7b (2026-12-03), each finding as its shape ─────────────────────────────────────────────────────────────────────────────
def test_a_restart_while_the_agent_is_held_at_its_card_leaves_the_card_the_foot_and_his_press_wakes_it_once(tmp_path, monkeypatch):
    """Locked rule 7: the app restarted while a call waited at its card - "Cut short ... type to carry on" was drawn under the waiting card,
    and what came in meanwhile under that. The card stays the chat's foot; her newer mail then ends it (walk 42) and wakes the agent once."""
    with W.world(tmp_path, monkeypatch) as r:
        r.arrive(REPLY, body='Are you free Tuesday at 3?')
        r.at_work()
        h = r.held('propose_reply', text='Hi Erin - yes, Tuesday at 3 works.')
        r.crash(h)
        assert kinds(r)[-1] == 'card', kinds(r)
        n = r.wakes
        # ...and her newer mail on the thread ends the reply that waited for the earlier one (walk 42, the owner 2026-12-03: a draft its sender
        # wrote past is over) - restarted or not: greyed where it stands, and its agent woken once to answer both
        time.sleep(1.1)                                  # the sleep is the point: stamps differ - her mail a second after the reply, as it is written (a stamp is no finer)
        r.arrive({**REPLY, 'refines': False}, body='Or Wednesday at 10, if that is easier.', label='she writes again under the card')
        assert r.s.get_review(h.rid)['Status'] == 'superseded', r.s.get_review(h.rid)['Status']
        p = r.at_work()
        assert 'Wednesday at 10' in p, p
        h2 = r.held('propose_reply', text='Hi Erin - Wednesday at 10 works better, thanks.')
        assert kinds(r)[-1] == 'card' and r.bad == [], (kinds(r), r.bad)
        r.send(h2.rid)
        h2.answer(); r.results += [r.tool(DONE[0], **DONE[1])]
        r.answer('Sent: Wednesday at 10.')
        assert r.quiet(label='one wake for her mail') and r.wakes == n + 1 and 'Wednesday at 10' in str(r.sent), (r.wakes, r.sent)
        assert r.bad == [], r.bad


def test_her_newer_mail_under_her_waiting_reply_greys_it_where_it_stands_and_nothing_is_drawn_under_a_card_that_waits(tmp_path, monkeypatch):
    """Locked rules 3 and 10, and walk 42: her newer mail on the thread is the end of the reply that waited for her earlier one, on every road -
    greyed where it stood, his edits kept, never left lit with her mail drawn under it; the agent hears her (ingest._carry_on: nothing waits)
    and raises the reply that answers both."""
    with W.world(tmp_path, monkeypatch, blocks=False) as r:
        r.arrive(REPLY, body='Are you free Tuesday at 3?')
        r.turn('', ('propose_reply', {'text': 'Hi Erin - Tuesday at 3 works.'}), DONE)
        old = r.card()['id']
        time.sleep(1.1)                                  # the sleep is the point: stamps differ - her mail a second after the reply, as it is written (a stamp is no finer)
        r.arrive({**REPLY, 'refines': False}, body='Also - bring the Q3 deck please.', label='she writes again under the card')
        assert r.s.get_review(old)['Status'] == 'superseded', r.s.get_review(old)['Status']
        assert kinds(r)[-1] != 'card' and r.bad == [], (kinds(r), r.bad)


def test_a_reply_answers_the_message_its_agent_named_whatever_came_after_it(tmp_path, monkeypatch):
    """The agent proposed a reply-all to a mail (cc two colleagues) and its card drew "Reply on Teams" to one person: a Teams line had come
    after the mail, and three readers took the thread's newest message for the one the card answers. One field says it (continuity.answers)."""
    from taskuary import capabilities
    with W.world(tmp_path, monkeypatch, blocks=False) as r:
        r.arrive(REPLY, body='Are you free Tuesday at 3?', cc='gail@northwind.example, paula@northwind.example')
        mail = r.s._one('SELECT MAX(MessageId) AS m FROM message')['m']
        r.teams({**REPLY, 'refines': False}, body='ping - did you see my mail?', from_email=ERIN, from_name='Erin Blake')
        ping = r.s._one('SELECT MAX(MessageId) AS m FROM message')['m']
        if (r.s.get_message(ping) or {}).get('TaskId') != r.tid: r.s.arrive(ping, r.tid)          # ...her Teams line is on the task: the thread's newest
        assert ping != mail and (r.s.get_message(ping) or {}).get('TaskId') == r.tid
        r.turn('', ('propose_reply', {'text': 'Hi Erin - Tuesday at 3 works.', 'answers': mail}), DONE)
        rid = r.card()['id']
        row = r.s.get_review(rid)
        assert (row.get('AnswersMid') or row.get('MessageId')) == mail, (row.get('AnswersMid'), row.get('MessageId'))
        assert capabilities.draft_channel(r.s, rid) == 'email', capabilities.draft_channel(r.s, rid)
        card = next(c for x in r.conv()['items'] if x['kind'] == 'turn' for c in x.get('cards') or [] if c.get('review') == rid)
        assert 'teams' not in str(card).lower(), card
        r.send(rid)
        assert 'teams' not in str(r.sent).lower() and r.bad == [], (r.sent, r.bad)


def test_two_messages_of_one_second_stand_in_the_order_they_came(tmp_path, monkeypatch):
    "A mail, then a Teams line the same second: the chat holds them in that order whichever of them triage finished first."
    from taskuary import chatlog
    with W.world(tmp_path, monkeypatch) as r:
        r.arrive(TASK, body='Can you pull the Q3 numbers?')
        r.turn('Q3 revenue was 1.2M.', DONE)
        monkeypatch.setattr(chatlog, 'came_in', lambda *a, **k: None)          # ...nobody reads the task while the two land
        monkeypatch.setattr(chatlog, 'advance_soon', lambda *a, **k: None)
        r.s.set_setting('auto_sessions', '0', 'owner')
        a = r.s.add_message({'TaskId': r.tid, 'Channel': 'email', 'FromEmail': ERIN, 'FromName': 'Erin Blake', 'Subject': 'Question', 'BodyText': 'first: the mail', 'ExternalId': 'x1', 'SourceName': W.ME})
        b = r.s.add_message({'TaskId': r.tid, 'Channel': 'teams', 'FromEmail': ERIN, 'FromName': 'Erin Blake', 'BodyText': 'second: the Teams line', 'ExternalId': 'x2', 'SourceName': W.ME})
        at = r.s.get_message(a)['CreatedAt']
        r.s._exec('UPDATE message SET CreatedAt=?, SentAt=? WHERE MessageId IN (?,?)', (at, at, a, b))          # ...one second, to the store
        from taskuary import conversation
        conversation.hear(r.s, r.tid, [], turn=True)
        got = [x.get('mid') for x in r.conv()['items'] if x['kind'] == 'arrival'][-2:]
        assert got == [a, b], (got, a, b)


def test_a_held_click_that_went_up_is_kept_in_one_shape_and_every_reader_of_the_posts_reads_it(tmp_path, monkeypatch):
    "A click the agent's browser was held on, approved and settled as posted: the task's posts are read without a TypeError (142 in one walk)."
    import json
    from taskuary import card, cardqueue, chatlog
    with W.world(tmp_path, monkeypatch, blocks=False) as r:
        r.task('Post the launch note'); r.type('post the launch note on the forum')
        r.at_work()
        act = {'action': 'browser_act', 'sid': 'fx', 'site': 'forum.vendor.example', 'what': 'click Post', 'command': 'click @e3'}
        rid = r.s.add_review({'TaskId': r.tid, 'Kind': 'action', 'Status': 'pending', 'Origin': 'agent', 'Reason': 'held before it ran: click Post', 'DraftText': json.dumps(act)})
        r.answer('')
        r.s.decide_review(rid, 'approved', None, 'owner')
        r.s.review_result(rid, json.dumps({**act, 'result': cardqueue.went_result('https://forum.vendor.example/t/1')}))
        chatlog.advance(r.s, r.tid); r.type('thanks'); r.turn('Glad it is up.', DONE)
        kept = card._kept(r.s, r.tid).get(rid)
        assert kept and not isinstance(kept.get('card'), str), kept
        assert isinstance(card.posts(r.s, r.tid), list)
        assert r.bad == [], r.bad
