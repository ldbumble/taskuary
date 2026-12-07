"""A QUESTION CARD IS BUILT FROM WHAT WAS ASKED, NEVER A PICK MADE UP - LOCKED (the owner, 2026-12-06: "this is for one thing, but all flaws fix
like this and then lock"; locked rule 1: Taskuary builds one valid card).

The walks, 2026-12-07: a `recommend` that was none of the choices became pick 1 ("1. Tell me the bakery's name and where it posts"), and an
`other` with no choices drew a lone "1. Other", twice. Pinned through the real ask_owner tool and the card it files:
- the suggested answer only marks one of the choices, first; one that is none of them is ignored;
- a question with no real choices is a free-text question: no pick list, no lone own-words pick.
No browser, no model. The people and the company are invented.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import json

from taskuary import agenttools, proposals
from taskuary.store import MemoryStore


def _filed(*questions) -> list:
    s = MemoryStore()
    tid = s.create_task({'Title': "Today's post for the bakery", 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 't')
    agenttools.call(s, tid, 'ask_owner', {'questions': list(questions)}, {})
    [r] = proposals.asks_waiting(s, tid)
    return json.loads(r['DraftText'])[proposals.ASKS]


def test_the_suggested_answer_only_marks_one_of_the_choices():
    named, made_up = _filed({'question': 'Does 11 work for the tasting?', 'choices': ['Keep 10', 'Yes, 11 works'], 'recommend': 'Yes, 11 works'},
                            {'question': 'Which page is the post for?', 'choices': ['Facebook', 'Instagram'], 'recommend': "Tell me the bakery's page"})
    assert named['choices'] == ['Yes, 11 works', 'Keep 10'], named
    assert made_up['choices'] == ['Facebook', 'Instagram'], made_up


def test_a_question_with_no_real_choices_is_answered_in_his_own_words():
    for q in _filed({'question': "What is the bakery's name?", 'other': 'Other'}, {'question': "What are today's specials?", 'choices': ['Other'], 'other': 'Other'}):
        assert q['choices'] == [] and not q.get('other'), q
