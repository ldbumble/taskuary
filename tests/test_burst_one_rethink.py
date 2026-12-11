"""A BURST IS ONE RE-THINK (the owner's stress run, 2026-11-05): five mails landed on the thread within seconds while the agent worked,
and each became its own queued turn - the agent re-thought four times, one line at a time, a summary each. Lines that arrive while
the session is busy wait together and go in as ONE turn once it is free. Paula Vance and Alex Doyle are invented."""
import threading, time
from unittest import mock

from taskuary import general, ingest, turnend
from taskuary.store import MemoryStore
from tests.waiting import until


def waiting(tid): return len(ingest._PASSING.get(tid) or ())      # the lines of a burst waiting together for the session


class Ses:
    def __init__(self): self.busy, self.quick, self.alive, self.sent = True, False, True, []
    def send_prompt(self, text, *a, **k): self.sent.append(text)


def mail(words): return {'channel': 'email', 'from_name': 'Paula Vance', 'from_email': 'paula@northwind.example', 'body': words, 'subject': 'Re: badges'}








def test_a_change_on_the_thread_is_said_plainly_first():
    """The owner, 2026-11-05: "if i respond myself or user in the channel that takes care of the task that should also trigger the chat to
    say i see you responded there. we are good or whatever they feel like is next steps"."""
    # ...as a fact - that he answered, in his own words; what the agent says of it is its own (the owner, 2026-11-23: the code never tells
    # an agent how to do its job)
    own = ingest.replan_turn(mail('Done - sent it over this morning.'), own=True)
    assert own.startswith("THE THREAD CHANGED: you already answered") and "the owner's own words" in own and 'Done - sent it over' in own






