"""A BURST IS ONE RE-THINK (the owner's stress run, 2026-11-05): five mails landed on the thread within seconds while the agent worked,
and each became its own queued turn - the agent re-thought four times, one line at a time, a summary each. Lines that arrive while
the session is busy wait together and go in as ONE turn once it is free. Paula Vance and Alex Doyle are invented."""
import threading, time
from unittest import mock

from taskuary import general, ingest
from taskuary.store import MemoryStore
from tests.waiting import until


def waiting(tid): return len(ingest._PASSING.get(tid) or ())      # the lines of a burst waiting together for the session


class Ses:
    def __init__(self): self.busy, self.quick, self.alive, self.sent = True, False, True, []
    def send_prompt(self, text, *a, **k): self.sent.append(text)


def mail(words): return {'channel': 'email', 'from_name': 'Paula Vance', 'from_email': 'paula@northwind.example', 'body': words, 'subject': 'Re: badges'}


def test_lines_that_land_while_the_agent_works_go_in_as_one_turn():
    s = MemoryStore(); tid = s.create_task({'Title': 'Badge list', 'Kind': 'general', 'Status': 'open'}, 'router'); ses = Ses()
    with mock.patch.object(general, 'session_for', return_value=ses), mock.patch.object(ingest, 'PASS_GATHER', 0.3):
        ts = [threading.Thread(target=ingest._pass_general, args=(s, tid, mail(w))) for w in ('One more thing.', 'Ideally by today.', 'That is all.')]
        for t in ts: t.start()
        assert until(lambda: waiting(tid) == 3); ses.busy = False
        for t in ts: t.join(5)
    assert len(ses.sent) == 1, ses.sent
    assert all(w in ses.sent[0] for w in ('One more thing.', 'Ideally by today.', 'That is all.'))


def test_a_lone_line_on_an_idle_agent_still_goes_at_once():
    s = MemoryStore(); tid = s.create_task({'Title': 'Badge list', 'Kind': 'general', 'Status': 'open'}, 'router'); ses = Ses(); ses.busy = False
    with mock.patch.object(general, 'session_for', return_value=ses), mock.patch.object(ingest, 'PASS_GATHER', 0.2):
        ingest._pass_general(s, tid, mail('One more thing.'))
    assert len(ses.sent) == 1 and 'One more thing.' in ses.sent[0]


def test_a_line_that_finds_the_session_ended_starts_it_again_instead_of_being_dropped():
    """email-9 of the run: the agent closed its session at the end of its turn while a mail waited for it - "The assistant couldn't take
    Payworth Billing's new message: this assistant session has ended" - and the mail sat unread until a Continue."""
    s = MemoryStore(); tid = s.create_task({'Title': 'Invoice', 'Kind': 'general', 'Status': 'open'}, 'router'); ses = Ses(); ses.busy = False
    def ended(*a, **k): ses.alive = False; raise RuntimeError('this assistant session has ended - reload the page and ask again')
    ses.send_prompt = ended
    again = []
    with mock.patch.object(general, 'session_for', return_value=ses), mock.patch.object(ingest, 'PASS_GATHER', 0.1), \
         mock.patch.object(ingest, '_replan_general', lambda store, t, turn, **k: again.append(turn)):
        ingest._pass_general(s, tid, mail('Following up: a late fee was added.'))
    assert len(again) == 1 and 'late fee' in again[0]
    assert not any("couldn't take" in c['Body'] for c in s.list_comments(tid))


def test_a_change_on_the_thread_is_said_plainly_first():
    """The owner, 2026-11-05: "if i respond myself or user in the channel that takes care of the task that should also trigger the chat to
    say i see you responded there. we are good or whatever they feel like is next steps"."""
    # ...as a fact - that he answered, in his own words; what the agent says of it is its own (the owner, 2026-11-23: the code never tells
    # an agent how to do its job)
    own = ingest.replan_turn(mail('Done - sent it over this morning.'), own=True)
    assert own.startswith("THE THREAD CHANGED: you already answered") and "the owner's own words" in own and 'Done - sent it over' in own


def test_two_mails_of_one_poll_go_in_in_the_order_they_came_whichever_thread_wakes_first():
    """Two mails of one poll on a task whose turn was still opening: each line's thread polled for the session on its own beat, and the
    one that woke first took the head of the burst - the second mail went in above the first, under "in the order they came"."""
    s = MemoryStore(); tid = s.create_task({'Title': 'Badge list', 'Kind': 'general', 'Status': 'open'}, 'router'); ses = Ses()
    general.OPENING.add(tid)                               # ...the opening turn has the session (busy)
    try:
        with mock.patch.object(general, 'session_for', return_value=ses), mock.patch.object(ingest, 'PASS_GATHER', 0.3):
            first = threading.Thread(target=ingest._pass_general, args=(s, tid, {**mail('The first mail.'), 'message_id': 11}))
            second = threading.Thread(target=ingest._pass_general, args=(s, tid, {**mail('The second mail.'), 'message_id': 12}))
            second.start(); assert until(lambda: waiting(tid) == 1)      # the second line's beat comes round first: it heads the burst
            first.start(); assert until(lambda: waiting(tid) == 2)
            ses.busy = False
            first.join(5); second.join(5)
    finally: general.OPENING.discard(tid)
    assert len(ses.sent) == 1, ses.sent
    assert ses.sent[0].index('The first mail.') < ses.sent[0].index('The second mail.'), ses.sent[0]


def test_a_mail_a_turn_heard_meanwhile_is_not_said_again_by_the_burst_it_waited_in():
    """Two mails waited together behind a working turn; the owner's line began the next turn first, and that turn heard (and was told) the
    first mail - the second came after it began. The burst only stood down when it had heard ALL of them, so it said both: the first mail
    reached the agent twice."""
    from taskuary import conversation
    s = MemoryStore(); tid = s.create_task({'Title': 'Badge list', 'Kind': 'general', 'Status': 'open'}, 'router'); ses = Ses()
    with mock.patch.object(general, 'session_for', return_value=ses), mock.patch.object(ingest, 'PASS_GATHER', 0.2):
        a = threading.Thread(target=ingest._pass_general, args=(s, tid, {**mail('The first mail.'), 'message_id': 11}))
        b = threading.Thread(target=ingest._pass_general, args=(s, tid, {**mail('The second mail.'), 'message_id': 12}))
        a.start(); assert until(lambda: waiting(tid) == 1)
        b.start(); assert until(lambda: waiting(tid) == 2)
        s._exec('INSERT INTO heard (TaskId,Kind,Ref,At,Grp,Seq,Sid) VALUES (?,?,?,?,?,?,?)', (tid, 'mail', '11', time.time(), 1, 0, ''))
        ses.busy = False
        a.join(5); b.join(5)
    assert conversation.heard(s, tid, 'mail', [11])
    assert len(ses.sent) == 1 and 'The second mail.' in ses.sent[0] and 'The first mail.' not in ses.sent[0], ses.sent


def test_a_mail_the_opening_turn_heard_is_not_said_to_be_the_next_turn():
    """Two mails of one poll on an ended conversation: the first started the turn, and the second waited for that turn to open - the turn
    heard it when it began, and answered it. Its pass then wrote "Passed ... it is the assistant's next turn" under that answer, and no
    turn came: a line saying something was being done when nothing was."""
    s = MemoryStore(); tid = s.create_task({'Title': 'Badge list', 'Kind': 'general', 'Status': 'open'}, 'router'); ses = Ses(); ses.busy = False
    general.OPENING.add(tid)
    try:
        with mock.patch.object(general, 'session_for', return_value=ses) as looked, mock.patch.object(ingest, 'PASS_GATHER', 0.1):
            t = threading.Thread(target=ingest._pass_general, args=(s, tid, {**mail('The second mail.'), 'message_id': 12})); t.start()
            assert until(lambda: looked.called)    # ...it waits for the turn that is opening (its first look for the session)
            s._exec('INSERT INTO heard (TaskId,Kind,Ref,At,Grp,Seq,Sid) VALUES (?,?,?,?,?,?,?)', (tid, 'mail', '12', time.time(), 1, 0, ''))
            general.OPENING.discard(tid)           # the opening turn heard it, answered, and let go
            t.join(5)
    finally: general.OPENING.discard(tid)
    assert ses.sent == []
    assert not [c['Body'] for c in s.list_comments(tid) if 'Passed' in c['Body']]
