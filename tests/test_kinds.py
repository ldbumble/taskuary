"""WHO DOES A TASK, once (taskuary/kinds.json, read by kinds.py and website/src/kinds.js): the kinds, which an agent works, which
triage may name and every kind's words come from the one file - `('coding', 'general', 'task')` was typed in ten modules and the
picker's labels twice in the page with different hints (the cleanup round, 2026-10-18)."""
import json
from pathlib import Path

from taskuary import categories, kinds

ROOT = Path(kinds.__file__).resolve().parents[1]
J = json.loads((ROOT / 'taskuary' / 'kinds.json').read_text(encoding='utf-8'))


def test_the_json_is_the_table():
    assert kinds.KINDS == ('task', 'general', 'coding', 'reply') == tuple(k['key'] for k in J['kinds'])
    assert set(kinds.AGENT) == {'general', 'coding'} and set(kinds.TRIAGE) == {'task', 'general', 'coding'}
    assert [kinds.label(k) for k in kinds.KINDS] == [k['label'] for k in J['kinds']] and kinds.label('setup') == 'setup'
    assert (kinds.worker('coding'), kinds.worker('general'), kinds.worker(None)) == ('the coding agent', 'the agent', 'the agent')
    assert categories.agent_word is kinds.worker
    assert [kinds.triage_kind(k) for k in ('coding', 'GENERAL', 'reply', 'nonsense', None)] == ['coding', 'general', 'task', 'task', 'task']
