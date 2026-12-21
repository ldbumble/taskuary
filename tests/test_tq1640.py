from unittest.mock import patch
import re
import pytest
from taskuary import agents, gate, hooks
from taskuary.store import MemoryStore


def test_claude_tools_match_and_missing_task_refuses():
    for tool in ('Write','Edit','MultiEdit','NotebookEdit'):
        assert re.fullmatch(hooks.BROWSER_MATCH,tool)
        with patch.object(hooks,'_gated',return_value=None):
            assert gate.reason(hooks._browser({'tool_name':tool},own=True))


@pytest.mark.parametrize('strict', [True, False])
def test_muse_cannot_fall_back_to_unreviewed_commands(strict):
    with pytest.raises(RuntimeError, match='permission adapter'):
        agents.run_cli({'cmd':'muse','acp_ok':True,'strict_env':strict},'test',lambda *args:None)


def test_release_only_uses_full_same_revision_checks():
    from pathlib import Path
    workflows_dir = Path(__file__).resolve().parents[1] / '.github' / 'workflows'
    publish = (workflows_dir / 'publish.yml').read_text(encoding='utf8')
    jobs = dict(re.findall(r'^  ([\w-]+):\n((?:    [^\n]*\n|\n)+)', publish.split('jobs:\n',1)[1], re.M))
    assert 'ci-targeted' not in publish
    targeted = (workflows_dir / 'ci-targeted.yml').read_text(encoding='utf8')
    assert 'reject-empty:' in targeted and 'No targeted checks were selected" && exit 1' in targeted
    assert 'uses: ./.github/workflows/ci.yml' in jobs['candidate'] and 'release_candidate: true' in jobs['candidate']
    assert 'uses: ./.github/workflows/sandbox-proof.yml' in jobs['isolation']
    assert 'needs: [candidate, isolation]' in jobs['ci-green']
    for name in ('candidate','isolation'):
        assert 'needs.' + name + '.result' in jobs['ci-green']
    for name in ('pypi','exe','ghcr','release'):
        assert "if: github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v')" in jobs[name]
    assert 'needs: ci-green' in jobs['exe'] and 'unsigned-${{ github.sha }}' in jobs['exe']
    assert all('needs: [build, ci-green]' in jobs[k] for k in ('pypi', 'ghcr'))
    assert 'needs: build' in jobs['testpypi'] and 'needs: [pypi, exe]' in jobs['release']
    assert "if: github.event_name == 'workflow_dispatch'" in jobs['testpypi']
    ci = (workflows_dir / 'ci.yml').read_text(encoding='utf8')
    assert '  test:\n    if: inputs.release_candidate ||' in ci
    assert 'python -m tools.release_tests shard.txt' in ci
    assert "if: github.event_name == 'workflow_dispatch' && inputs.release_candidate" in ci
    assert 'uses: ./.github/workflows/sandbox-proof.yml' in ci and 'uses: ./.github/workflows/publish.yml' not in ci
    assert 'py310, build-exe]' in ci and ci.index('Install, update over it') < ci.index('unsigned-${{ github.sha }}')
    assert 'no sandbox tests found"; exit 1' in (workflows_dir / 'sandbox-proof.yml').read_text(encoding='utf8')


def test_task_identity_is_explicit_and_never_pooled(monkeypatch):
    parent = {name:'synthetic-parent' for name in agents._TASK_ENV}
    for k,v in parent.items(): monkeypatch.setenv(k,v)
    child = {'TASKUARY_TASK':'42','TASKUARY_TOKEN':'synthetic-child'}
    assert not set(agents.spawn_env({})).intersection(parent)
    assert not set(agents.acp_base({'env':parent}, {'env':child})).intersection(parent)
    env = agents.spawn_env({},child)
    assert {k:env[k] for k in parent if k in env} == child


def test_saved_default_muse_is_checked_before_launch():
    with patch.object(agents, 'resolved_command', return_value={'cmd':'muse'}), pytest.raises(RuntimeError, match='permission adapter'):
        agents.run_cli({'acp_ok':True}, 'test', lambda *args:None, store=object())


def test_signed_link_not_copied_to_permission_trace_or_summary():
    url = 'https://example.invalid/file?%73ig=privatefixture&v=3'
    tc = {'kind':'fetch','title':'Fetch '+url,'toolCallId':'fixture','rawInput':{'url':url}}
    trace = []
    assert gate.tool_of(tc)['name'] == 'WebFetch'
    assert 'privatefixture' not in gate.call_words('WebFetch', tc['rawInput'])
    gate.answerer({}, trace=lambda *args:trace.append(args))({'toolCall':tc,'options':[]})
    assert trace and 'privatefixture' not in str(trace)


def test_release_workers_require_exact_coverage():
    from tools.release_tests import verify
    a = dict(collected=['a','b'], started=['a'])
    verify([a, dict(a, started=['b'])])
    for bad in (dict(a, started=[]), a, dict(a, started=['b','b']), dict(a, collected=['b'], started=['b'])):
        with pytest.raises(ValueError): verify([a, bad])


def test_failure_context_stops_at_the_failed_test_in_its_own_worker():
    from tools.release_tests import failure_context
    report = dict(started=['first.py::one', 'first.py::two', 'bad.py::test', 'later.py::test'],
                  failures=[('bad.py::test', 'call', 3)])
    assert list(failure_context(1, report)) == [
        'Worker 1 failed bad.py::test (call), previous test: first.py::two',
        'Worker 1 preceding files: first.py']


def test_release_matrix_covers_each_file_once_per_platform():
    from pathlib import Path
    from tools.test_shard import shard
    root = Path(__file__).resolve().parents[1]
    ci = (root / '.github/workflows/ci.yml').read_text(encoding='utf8').split('\n  test:\n')[1].split('\n  build-web:')[0]
    common = [int(n) for n in re.search(r'part: \[([\d, ]+)\]', ci)[1].split(',')]
    extra = [int(n) for n in re.findall(r'os: windows-latest, python: "3.12", part: (\d+)', ci)]
    assert "matrix.os == 'windows-latest' && 11 || 8" in ci
    files = list((root / 'tests').rglob('test_*.py'))
    for parts, count in ((common, 8), (common + extra, 11)):
        assert sorted(parts) == list(range(1, count + 1))
        groups = [shard(part, count, only=files) for part in parts]
        assert all(groups)
        assert sorted(f for group in groups for f in group) == sorted(f.as_posix() for f in files)


@pytest.mark.parametrize('raw', [{'url': 'https://example.invalid/page'}, {'query': 'synthetic search'}])
def test_a_web_lookup_runs_without_a_card(raw):
    "The owner, 2026-12-21, of a card per web lookup: \"that would have a million cards. remove that.\" A web read is a read: no card."
    s = MemoryStore()
    tid = s.create_task({'Title': 'Check prices', 'Source': 'assistant', 'Status': 'open', 'Kind': 'general'}, 'owner')
    try:
        call = {'name': 'WebFetch' if 'url' in raw else 'WebSearch', 'kind': 'fetch', 'rawInput': raw, 'toolCallId': '1'}
        assert gate.rules(call, dict(store=s, task_id=tid, sid='fixture', cli='claude', waits=True))[0] == gate.ALLOWED
        assert not s._rows("SELECT 1 FROM review WHERE TaskId=?", (tid,))
    finally: s.close()
