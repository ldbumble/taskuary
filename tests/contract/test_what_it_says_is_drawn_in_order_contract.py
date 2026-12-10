"""WHAT THE AGENT SAYS IS DRAWN WHERE IT SAID IT, AND AS HE CAN READ IT - LOCKED (the owner, 2026-12-07: "this is for one thing, but all flaws
fix like this and then lock").

Walk 3, Codex: the turn ended on a markdown link to the file it had shown, by its full path in the task's folder; it was then drawn as its
label alone. Rewritten with his written OK, 2026-12-10 ("never reinterpret or mess with agent output ... You can add links to what the canvas
shows but never change the agent output"): a link - to a file on this computer or to the web - is the agent's words, kept as it wrote them
(conversation.clean, the one reader of the agent's words, changes none of them); the page may make it a link, never another text.
Real code, no browser, no model. The people are invented.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
from taskuary import conversation


def test_a_link_to_a_file_on_this_computer_is_kept_as_the_agent_wrote_it():
    for raw in ['Ready.\n\n[Brief.txt](<C:/Users/x/scratch/outputs/TQ-0001/Brief.txt>)', r'See [the plan](C:\work\plan.md).', 'See [notes](/home/x/notes.md).',
                'See [a](file:///C:/a.txt) and [b](~/b.txt).', 'The [rules](https://reddit.example/r/x/wiki/rules) allow it.']:
        assert conversation.clean(raw) == raw, raw
