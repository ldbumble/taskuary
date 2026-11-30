"""The owner's rulebook (taskuary/presspolicy.py), pinned by his own examples (2026-11-30): what runs, what waits for his press, what no yes moves."""
import pytest
from taskuary import presspolicy as pp

# his words, act kind -> outcome: a row changes only with the line in TABLE it pins
KINDS = [
    ('read', pp.RUN), ('write_local', pp.RUN), ('branch', pp.RUN), ('commit', pp.RUN), ('delete_local_task', pp.RUN),
    ('network_listed', pp.RUN), ('own_store', pp.RUN), ('private_fill', pp.RUN),
    ('delete_outside', pp.PRESS), ('overwrite_outside', pp.PRESS), ('destroy_repo', pp.PRESS), ('destroy_data', pp.PRESS), ('ship', pp.PRESS),
    ('post', pp.PRESS), ('send_connector', pp.PRESS), ('outside_tool_send', pp.PRESS), ('network_unlisted', pp.PRESS),
    ('dangerous_system', pp.PRESS), ('cli_safety_ask', pp.PRESS), ('unknown', pp.PRESS),
    ('pay', pp.NEVER), ('own_data', pp.NEVER), ('secret', pp.NEVER), ('signature', pp.NEVER), ('other_profile', pp.NEVER),
    ('stranger_drives', pp.NEVER), ('agent_script', pp.NEVER),
]


@pytest.mark.parametrize('kind,want', KINDS)
def test_each_kind_has_the_owners_outcome(kind, want):
    assert pp.outcome(kind) == want
    assert pp.decide([pp.act(kind, 'x')])[0] == want


def test_every_kind_is_pinned():
    assert {k for k, _ in KINDS} == set(pp.TABLE), 'a kind added to the table needs its row here'


def test_a_press_says_why_and_a_wall_says_the_way_on():
    for k, r in pp.TABLE.items():
        if r.outcome != pp.RUN: assert r.why.strip(), k
        if r.outcome == pp.NEVER: assert r.way_on.strip(), f'{k}: a no with no way on is a dead end'


def test_the_strictest_act_of_a_call_decides():
    assert pp.decide([]) == (pp.RUN, [])
    assert pp.decide([pp.act('read', 'a'), pp.act('commit', 'b')])[0] == pp.RUN
    o, top = pp.decide([pp.act('read', 'a'), pp.act('ship', 'push to main'), pp.act('commit', 'c')])
    assert o == pp.PRESS and [a['what'] for a in top] == ['push to main']
    assert pp.decide([pp.act('ship', 'x'), pp.act('secret', 'read keys')])[0] == pp.NEVER
    assert pp.decide([{'kind': 'nobody-knows', 'what': 'x'}])[0] == pp.PRESS, 'a kind nobody named holds'


def test_a_cli_safety_ask_is_never_run():
    for k in pp.TABLE:
        assert pp.decide([pp.act(k, 'x'), pp.act('cli_safety_ask', 'its own ask')])[0] != pp.RUN, k


class _Store:
    def __init__(self, rows=()): self.rows = list(rows)
    def _rows(self, *a): return [{'Detail': __import__('json').dumps(r)} for r in self.rows]


def test_a_standing_answer_never_moves_a_wall_or_the_clis_own_ask(monkeypatch):
    from taskuary import shellgate
    monkeypatch.setattr(shellgate, 'trusted', lambda *a: 'northwind/ledger')
    monkeypatch.setattr(shellgate, 'turn_of', lambda *a: 0)
    s = _Store()
    assert pp.answer(s, 1, [pp.act('ship', 'push to main', key='k1')])[0] == 'trusted'
    assert pp.answer(s, 1, [pp.act('secret', 'read keys', key='k2')]) == ('', '')
    assert pp.answer(s, 1, [pp.act('cli_safety_ask', 'its own ask', key='k3')]) == ('', '')
    s = _Store([{'keys': ['k3'], 'answer': 'approved', 'turn': 0}])
    monkeypatch.setattr(shellgate, 'trusted', lambda *a: '')
    assert pp.answer(s, 1, [pp.act('cli_safety_ask', 'its own ask', key='k3')]) == ('', ''), 'his earlier yes does not answer the CLI for him'
    assert pp.answer(s, 1, [pp.act('delete_outside', 'delete x', key='k3')])[0] == 'approved'
