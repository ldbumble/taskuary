"""The ordinary skill library is also the automatic learner's library."""
import json
from unittest.mock import Mock, patch
import pytest
from taskuary import agenttools, chatlog, skill_learn as learn, skills, turnend
from taskuary.store import MemoryStore

CREATE = dict(action='create', name='reports', description='Find the reports view',
              section='Open reports', procedure='1. Open Reports.', change='Added the reports path')
UPDATE = dict(CREATE, action='update', procedure='1. Choose Insights, then Reports.', change='Moved Reports under Insights')


@pytest.fixture
def job(tmp_path, monkeypatch):
    monkeypatch.setattr(skills, 'folder', lambda: tmp_path)
    store = MemoryStore()
    tid = store.create_task({'Title': 'Check reports', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
    return store, tid


def ask(job, decision=CREATE):
    return learn.learn(*job, None, 'Verified the report.', Mock(return_value=json.dumps(decision)))


def test_create_update_diff_and_undo(job):
    assert ask(job)
    before = skills.read('reports')
    assert ask(job, CREATE) is None
    assert ask(job, dict(UPDATE, section='Export', procedure='1. Choose Export.'))
    key = ask(job, UPDATE)
    note = chatlog.get(*job, key)
    assert before.strip() in note['was']
    assert 'Insights' in note['now'] and 'Choose Export' in note['now']
    assert ask(job, UPDATE) is None
    book, = skills.list_all()
    assert book['updated'] and book['maintained_by'] == 'agent'
    assert book['last_change'] == UPDATE['change']
    assert learn.undo(*job, key)['ok']
    assert skills.read('reports') == note['was']
    assert skills.list_all()[0]['maintained_by'] == 'agent'


@pytest.mark.parametrize('manual', ['editor', 'disk'])
def test_a_human_edit_while_the_model_is_working_wins(job, manual):
    key = ask(job)
    def judge(*a, **kw):
        if manual == 'editor': skills.write('reports', skills.read('reports'))
        else: skills.path_of('reports').write_text(skills.read('reports') + 'My words', encoding='utf-8')
        return json.dumps(UPDATE)
    assert not learn.learn(*job, None, 'Finished', judge)
    assert not learn.undo(*job, key)['ok']
    assert not ask(job, UPDATE)
    assert skills.list_all()[0]['maintained_by'] == 'human'
    assert 'Insights' not in skills.read('reports')


def test_unmarked_and_forged_metadata_are_protected(job):
    skills.write('reports', '---\nname: reports\ndescription: Reports\nmaintained_by: agent\n---\nMy procedure')
    assert not ask(job, UPDATE) and not ask(job)
    assert 'My procedure' in skills.read('reports')
    assert len(skills.list_all()) == 1


def test_disabled_deleted_and_private(job):
    store, tid = job
    for setting in ('skill_learning', 'playbooks_enabled'):
        store.set_setting(setting, '0', 'owner')
        judge = Mock()
        learn.learn(*job, None, 'Finished', judge)
        judge.assert_not_called()
        store.set_setting(setting, '1', 'owner')
    with patch.object(learn.origin, 'of_task', return_value=('stranger', '')):
        assert not ask(job)
    with patch.object(learn.workstreams, 'is_personal', return_value=True):
        assert not ask(job)
    assert not ask(job, dict(CREATE, procedure='Use someone@example.test'))
    assert not ask(job, {})
    assert ask(job)
    skills.set_on('reports', False)
    assert not ask(job, UPDATE)
    skills.delete('reports')
    assert not ask(job)
    assert not skills.read('reports')


def test_explicit_text_updates_and_then_requires_a_card(job):
    text = skills.front('reports', 'Reports') + 'Find the report.'
    with patch.object(agenttools, 'show_files', return_value='shown'):
        assert 'Added' in agenttools.add_skill(*job, {'text': text})
        assert 'Changed' in agenttools.add_skill(*job, {'text': text + ' Export.', 'skill': 'reports'})
        skills.write('reports', text)
        assert 'review' in agenttools.add_skill(*job, {'text': text + ' Change.', 'skill': 'reports'})
    assert 'Change.' not in skills.read('reports')


def test_turn_filing_uses_background_extraction_and_skips_tool_payloads(job):
    store, tid = job
    turn = chatlog.put(store, tid, 'turn', 't:1', {})
    chatlog.put(store, tid, 'step', 's:1', {'k': 'tool', 'name': 'browser', 'did': 'Opened Reports',
                'args': {'text': 'private input'}, 'output': 'private result'}, parent=turn)
    judge = Mock(return_value=json.dumps(CREATE))
    with patch('taskuary.llm.build_llm', return_value=judge), patch('taskuary.demo.enabled', return_value=False):
        turnend.file(store, tid, 'mock', 'api', 'The report is verified.')
        learn._jobs.join()
        learn.after_turn(store, tid, 'The report is verified.')
        learn._jobs.join()
    judge.assert_called_once()
    assert skills.read('reports')
    payload = judge.call_args.args[1]
    assert 'Opened Reports' in payload and 'private' not in payload


@pytest.mark.parametrize('road', ['api', 'acp', 'hook'])
def test_a_handoff_or_pending_card_waits_for_completion(job, road):
    store, tid = job
    with patch.object(learn, 'after_turn') as end, patch('taskuary.browserview.handing', return_value=True):
        turnend.file(store, tid, 'mock', road, 'Waiting for sign-in.')
        end.assert_not_called()
    with patch.object(learn, 'after_turn') as end, patch('taskuary.card.waiting', return_value=[{'id': 'x', 'state': 'pending'}]):
        turnend.file(store, tid, 'mock', road, 'Review this.')
        end.assert_not_called()
    with patch.object(learn, 'after_turn') as end:
        turnend.file(store, tid, 'mock', road, 'Verified.')
        end.assert_called_once_with(store, tid, 'Verified.')
