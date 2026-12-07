"""A REFUSED CALL SHOWS A CALL THAT WORKS - LOCKED (the owner, 2026-12-06: "this is for one thing, but all flaws fix like this and then lock").

The walks, 2026-12-07: half the failed calls were a search sent with its words under another name. `search_messages {"query": "bakery"}` was
answered "Next: call search_messages {}", and HIPAA AI took that step and searched with no words at all; Codex sent `{"query": "bakery", "text":
"bakery"}` to be sure, and was refused for both. Pinned through the real tools:
- a refusal's next step is a call the tool takes, carrying the text the agent gave - for every read tool;
- the one text under several names at once is that one text.
No browser, no model. The people and the company are invented.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import json

import pytest

from taskuary import agenttools


def _next_call(said: str) -> tuple:
    "(tool, arguments) of a refusal's step 'call <tool> {...}'."
    step = said.rsplit(agenttools.NEXT_STEP, 1)[1].strip()
    assert step.startswith('call '), said
    name, _, args = step[5:].partition(' ')
    return name, json.loads(args)


def test_a_search_under_another_name_is_answered_with_the_call_that_searches_those_words():
    with pytest.raises(ValueError) as e: agenttools.fit('search_messages', {'query': 'menu tasting'})
    name, args = _next_call(str(e.value))
    assert name == 'search_messages' and 'menu tasting' in args.values(), str(e.value)
    agenttools.fit(name, args)


@pytest.mark.parametrize('name', [n for n, t in agenttools.TOOLS.items() if t[0] == 'read' and n not in agenttools.OWN_CHECKS
                                  and not t[2].get('additionalProperties')])
def test_every_read_tools_refusal_names_a_call_it_takes(name):
    try: agenttools.fit(name, {'nonesuch_field': 'Gail Moreno', 'another_field': 7})
    except ValueError as e: agenttools.fit(*_next_call(str(e)))
    else: pytest.fail(f'{name} took two fields it has not')


def test_the_one_text_under_several_names_is_that_text():
    assert agenttools.fit('search_tasks', {'query': 'bakery', 'text': 'bakery'}) == {'words': 'bakery'}
    assert agenttools.fit('past_work', {'query': 'bakery', 'text': 'bakery'}) == {'query': 'bakery'}
    with pytest.raises(ValueError): agenttools.fit('search_tasks', {'query': 'bakery', 'text': 'rye loaf'})
