"""EVERY TOOL ANSWER TELLS THE TRUTH, IN ITS ONE SHAPE - LOCKED (the owner, 2026-12-06: "all flaws fix like this and then lock").

Pinned through the real tools, from tonight's walks:
- a view shown is answered with what it holds, counted, never its spec echoed back (pillar 6: views never repeated in prose);
- one rule at the door for a field under another name: a tool whose one text field is missing takes the one unknown text field given, and
  any other unknown field is refused naming the fields it takes - never dropped unread;
- an answer that read nothing says so, with the way on: no calendar connected is not "looked at your calendar";
- a how-to that is not there is a lookup that found nothing, never a refusal listed at the turn's end;
- a long page read `from` 1 starts at its first character.
No browser, no model. The people and the company are invented.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import pytest

from taskuary import agenttools, apiagent, viewspec
from taskuary.store import MemoryStore


def _task():
    s = MemoryStore()
    return s, s.create_task({'Title': 'Croissant checklist', 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 't')


def test_a_view_is_answered_with_what_it_holds_never_its_spec():
    s, tid = _task()
    items = [{'text': f'Fold the dough, turn {i}', 'done': False} for i in range(8)]
    said = agenttools.call(s, tid, 'show', {'type': 'checklist', 'title': 'Laminating', 'items': items}, {})
    assert viewspec.MARK not in said and 'Fold the dough' not in said, said
    assert 'a checklist of 8 items' in said, said


def test_a_field_under_another_name_is_taken_or_refused_never_dropped():
    s, tid = _task()
    assert agenttools.fit('search_knowledge', {'query': 'oven temperature'}) == {'text': 'oven temperature'}
    assert agenttools.fit('tick', {'id': 'a1b2'})['item'] == 'a1b2'
    with pytest.raises(ValueError, match='`query` is not a field of search_messages[^$]*words'):
        agenttools.fit('search_messages', {'query': 'menu tasting'})
    with pytest.raises(ValueError, match='`item` was not given'):
        agenttools.fit('tick', {})


def test_nothing_read_is_said_not_done_with_the_way_on():
    s, tid = _task()
    said, _ = agenttools.reply('calendar', lambda: agenttools.call(s, tid, 'calendar', {}, {}))
    assert said.startswith(agenttools.NOT_DONE) and 'nothing was read' in said and agenttools.NEXT_STEP in said, said


def test_a_lookup_that_found_nothing_is_no_refusal():
    s, tid = _task()
    said = agenttools.call(s, tid, 'guide', {'topic': 'post'}, {})
    assert said.startswith(agenttools.NOT_DONE) and agenttools.NEXT_STEP in said, said
    assert 'guide' not in agenttools.refused_now(s, tid)


def test_a_page_read_from_one_starts_at_its_first_character():
    page = 'PAGE https://bakery.example/\n' + 'x' * (apiagent.CAP * 2)
    assert apiagent._part(page, {'from': 1}).startswith('PAGE https://')
    first = apiagent._part(page, {})
    a, b = first.split('\n...')[0], apiagent._part(page, {'from': int(first.rsplit('from=', 1)[1].split()[0])}).split('\n...')[0]
    assert a + b == page[:len(a) + len(b)], 'the next part goes on where the cut said, losing nothing'
