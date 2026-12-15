"""Closing work and reflecting on memory must leave skill files alone."""
from unittest.mock import patch
from taskuary import chatlog, learning, skill_learn, skills
from taskuary.store import MemoryStore


def test_memory_cannot_create_or_change_a_skill(tmp_path, monkeypatch):
    monkeypatch.setattr(skills, 'folder', lambda: tmp_path)
    s = MemoryStore()
    s.set_setting('playbooks_enabled', '1', 'test')
    s.set_setting('skill_learn_after', '0', 'test')
    page = '# Invoices\n\nFind the invoice and verify the payment date.\n'
    skills.write('invoices', page)
    before = {f: f.read_bytes() for f in tmp_path.rglob('*') if f.is_file()}
    for i in range(2):
        tid = s.create_task({'Title': f'Invoice {i}', 'Status': 'open', 'Tags': skills.tag('invoices')}, 'owner')
        s.add_comment(tid, 'agent', 'agent', 'Prepared a reply.')
        s.add_comment(tid, 'owner', 'human', 'Please include the payment date.')
        s.update_task(tid, {'Status': 'done'}, 'owner')
    with patch.object(skills, 'write') as write, patch.object(learning, 'reflect', return_value=False):
        learning.reflect_if_due(s)
        write.assert_not_called()
    assert before == {f: f.read_bytes() for f in tmp_path.rglob('*') if f.is_file()}
    assert s.get_setting('skill_learn_after') == '0'


def test_historical_undo_is_explicit_and_respects_later_edits(tmp_path, monkeypatch):
    monkeypatch.setattr(skills, 'folder', lambda: tmp_path)
    s = MemoryStore()
    tid = s.create_task({'Title': 'Invoice', 'Status': 'open'}, 'owner')
    old = '# Invoices\n\nVerify the date first.\n'
    new = '# Invoices\n\nFind the payment.\n'
    skills.write('invoices', new)
    key = 'n:skill:old'
    chatlog.put(s, tid, 'note', key, {'skill': 'invoices', 'was': old, 'now': skills.read('invoices'), 'text': 'Changed'})
    skills.write('invoices', old)
    assert not skill_learn.undo(s, tid, key)['ok']
    skills.write('invoices', new)
    assert skill_learn.undo(s, tid, key)['ok']
    assert skills.read('invoices') == old
    assert skill_learn.undo(s, tid, key)['already']
