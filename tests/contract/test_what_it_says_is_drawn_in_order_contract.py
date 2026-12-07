"""WHAT THE AGENT SAYS IS DRAWN WHERE IT SAID IT, AND AS HE CAN READ IT - LOCKED (the owner, 2026-12-07: "this is for one thing, but all flaws
fix like this and then lock").

Walk 3, 2026-12-07, HIPAA AI: the post was written in the same answer as end_turn - its words were traced after the calls, so end_turn read
nothing on his screen and failed a turn that had done its job. The words of a model's answer are a step BEFORE the calls of that answer, as a CLI
streams them (apiagent.turn); an answer with no words is no step - never its calls' arguments.
Walk 3, Codex: the turn ended on a markdown link to the file it had shown, by its full path in the task's folder - the folder and the task's
number on his screen, a link no page opens. A link whose target is a path on this computer is drawn as its label (conversation.clean, the one
cleaner of the agent's words); a web link stays the agent's words.
Real code, no browser, no model. The people are invented.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
from unittest import mock

from taskuary import apiagent, conversation
from taskuary.store import MemoryStore


def _call(i, url): return {'id': i, 'type': 'function', 'function': {'name': 'browser_open', 'arguments': f'{{"url": "{url}"}}'}}


def test_words_beside_a_call_are_drawn_before_it_and_a_call_alone_draws_no_words():
    answers = iter([{'role': 'assistant', 'content': 'Fresh out of the oven: our new rye loaf.', 'tool_calls': [_call('c1', 'a.example')]},
                    {'role': 'assistant', 'content': None, 'tool_calls': [_call('c2', 'b.example')]},
                    {'role': 'assistant', 'content': 'Done.'}])
    class Brain:
        def chat(self, msgs, tools, max_tokens, **kw): return next(answers)
    trace = []
    with mock.patch.object(apiagent, 'run_tool', return_value='PAGE'):
        apiagent.turn(Brain(), MemoryStore(), 1, 's', 'sys', 'Write the post', 500, trace=lambda *e: trace.append(e[:3]))
    assert [e[0] for e in trace] == ['progress', 'tool_call', 'tool_result', 'tool_call', 'tool_result']
    assert trace[0] == ('progress', 'agent', 'Fresh out of the oven: our new rye loaf.')


def test_a_link_to_a_file_on_this_computer_is_drawn_as_its_name():
    for raw, want in [('Ready.\n\n[Brief.txt](<C:/Users/x/scratch/outputs/TQ-0001/Brief.txt>)', 'Ready.\n\nBrief.txt'),
                      (r'See [the plan](C:\work\plan.md).', 'See the plan.'), ('See [notes](/home/x/notes.md).', 'See notes.'),
                      ('See [a](file:///C:/a.txt) and [b](~/b.txt).', 'See a and b.'),
                      ('The [rules](https://reddit.example/r/x/wiki/rules) allow it.', 'The [rules](https://reddit.example/r/x/wiki/rules) allow it.')]:
        assert conversation.clean(raw) == want, raw
