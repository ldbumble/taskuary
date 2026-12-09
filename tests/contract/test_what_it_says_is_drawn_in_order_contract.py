"""WHAT THE AGENT SAYS IS DRAWN WHERE IT SAID IT, AND AS HE CAN READ IT - LOCKED (the owner, 2026-12-07: "this is for one thing, but all flaws
fix like this and then lock").

Walk 3, Codex: the turn ended on a markdown link to the file it had shown, by its full path in the task's folder - the folder and the task's
number on his screen, a link no page opens. A link whose target is a path on this computer is drawn as its label (conversation.clean, the one
cleaner of the agent's words); a web link stays the agent's words.
Real code, no browser, no model. The people are invented.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
from taskuary import conversation


def test_a_link_to_a_file_on_this_computer_is_drawn_as_its_name():
    for raw, want in [('Ready.\n\n[Brief.txt](<C:/Users/x/scratch/outputs/TQ-0001/Brief.txt>)', 'Ready.\n\nBrief.txt'),
                      (r'See [the plan](C:\work\plan.md).', 'See the plan.'), ('See [notes](/home/x/notes.md).', 'See notes.'),
                      ('See [a](file:///C:/a.txt) and [b](~/b.txt).', 'See a and b.'),
                      ('The [rules](https://reddit.example/r/x/wiki/rules) allow it.', 'The [rules](https://reddit.example/r/x/wiki/rules) allow it.')]:
        assert conversation.clean(raw) == want, raw
