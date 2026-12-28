import base64
from unittest.mock import patch

import pytest

from taskuary import ci, githubroute, shellgate
from taskuary.store import SQLiteStore

REPO = 'dev/public'
URL = 'https://github.com/dev/public.git'
PR = ['gh', 'pr', 'create', '--repo', REPO, '--title', 'Fix']
PUSH = f'git -C "test" push {URL} HEAD:refs/heads/fix'


@pytest.fixture
def cards():
    store = SQLiteStore(':memory:')
    ids = []
    for name in ['Team', 'Personal']:
        cid = store.save_connector(dict(Type='github', Name=name, Active=1, Secret='fake-' + name), 'test')
        ids.append(cid)
        store.save_source(dict(Channel='github', Address=REPO, ConnectorId=cid, Active=1), 'test')
    return store, *ids


def test_no_first_match_or_ambient_login(cards):
    s, first, second = cards
    with pytest.raises(RuntimeError, match='listing this repository'):
        ci._conn(s, 'elsewhere/app')
    with pytest.raises(PermissionError, match='listing this repository'):
        shellgate.host_card(s, None, 'gh', '', ['gh', 'pr', 'create', '-R', 'elsewhere/app'])
    assert s.github_for(REPO) is None
    assert shellgate.repo_card(s, REPO) is None
    with pytest.raises(RuntimeError, match='Choose a connection'):
        ci._conn(s, REPO)
    with pytest.raises(PermissionError, match='Choose a connection'):
        shellgate.host_card(s, None, 'gh', '', PR)
    with pytest.raises(PermissionError, match='Choose a connection'):
        shellgate.sign_in(s, None, URL)
    assert 'Choose a connection' in shellgate.as_him(s, None, PUSH, '')[1]


def test_pr_denial_identifies_actual_connector_without_token(cards, tmp_path):
    s, _, second = cards
    githubroute.choose(s, REPO, second, 0)
    connection = {}
    cmd = ' '.join(PR)
    with patch.object(shellgate, 'his_git', return_value=({}, '')):
        env, why = shellgate.as_him(s, None, cmd, str(tmp_path), connection=connection)
    assert not why and env['GH_TOKEN'] == 'fake-Personal'
    assert connection == {'id': second, 'name': 'Personal'}
    denial = 'GraphQL: Resource not accessible by personal access token (createPullRequest)'
    with pytest.raises(RuntimeError) as exc:
        shellgate._ended(s, 1, {'command': cmd, 'github_connection': connection}, 1, denial, None, False)
    assert f'GitHub connection Personal (#{second})' in str(exc.value)
    assert 'createPullRequest' in str(exc.value) and 'fake-' not in str(exc.value)


def test_owner_choice_routes_api_git_cli_and_trust(cards, tmp_path):
    s, first, second = cards
    githubroute.choose(s, REPO.upper(), second, 0)
    assert ci._conn(s, REPO)['Secret'] == 'fake-Personal'
    assert shellgate.repo_card(s, REPO)['ConnectorId'] == second
    assert shellgate.host_card(s, None, 'gh', '', PR)['Secret'] == 'fake-Personal'
    auth = shellgate.sign_in(s, None, URL)
    expected = base64.b64encode(b'x-access-token:fake-Personal').decode()
    assert expected in str(auth)
    with patch.object(shellgate, 'his_git', return_value=({}, '')) as run:
        shellgate.as_him(s, 1, PUSH, str(tmp_path))
        assert expected in str(run.call_args)
    rows = s.list_sources()
    githubroute.annotate(s, rows)
    assert all(r['GitHubRoute']['selected'] == second for r in rows if r['Address'] == REPO)
    assert 'fake-' not in str(rows)
    with pytest.raises(ValueError, match='changed'):
        githubroute.choose(s, REPO, first, 0)
    githubroute.choose(s, REPO, 0, second)
    assert s.github_for(REPO) is None


def test_unavailable_choice_cannot_redirect_to_first(cards):
    s, first, second = cards
    with pytest.raises(ValueError):
        githubroute.choose(s, REPO, 999999, 0)
    githubroute.choose(s, REPO, second, 0)
    s.save_connector(dict(ConnectorId=second, Active=0), 'test')
    with pytest.raises(PermissionError, match='unavailable'):
        shellgate.host_card(s, None, 'gh', '', PR)
    with pytest.raises(RuntimeError, match='unavailable'):
        ci._conn(s, REPO)


def test_settings_round_trip_and_stale_browser(cards, monkeypatch):
    from fastapi.testclient import TestClient
    from taskuary import server
    s, first, second = cards
    monkeypatch.setattr(server, 'store', s)
    client = TestClient(server.app)
    body = {'repo': REPO, 'connector_id': second, 'previous': 0}
    response = client.post('/api/github/route', json=body)
    assert response.status_code == 200, response.text
    rows = client.get('/api/sources').json()['data']
    assert [r['GitHubRoute']['preferred'] for r in rows if r['Address'] == REPO] == [second, second]
    assert client.post('/api/github/route', json={**body, 'connector_id': first}).status_code == 409
    assert ci._conn(s, REPO)['Secret'] == 'fake-Personal'


def test_separate_owners_do_not_share_a_cli_process(cards):
    s, first, second = cards
    githubroute.choose(s, REPO, second, 0)
    s.save_source(dict(Channel='github', Address='team/app', ConnectorId=first, Active=1), 'test')
    assert ci._conn(s, 'team/app')['Secret'] == 'fake-Team'
    with pytest.raises(PermissionError, match='separately'):
        shellgate.host_env(s, 1, 'gh pr list -R team/app && gh pr create --repo dev/public')


def test_distinguish_branch_conflict_from_access_denial():
    push = shellgate.failed('! [rejected] hash -> fix (non-fast-forward)\nerror: failed to push some refs', 1, 'push')
    denied = shellgate.failed('GraphQL: Resource not accessible by personal access token (createPullRequest)', 1, 'open PR')
    assert 'non-fast-forward' in push and 'token' not in push
    assert 'createPullRequest' in denied


def test_a_push_to_a_contributors_fork_goes_by_the_connection_of_the_repo_it_was_checked_out_of(cards):
    "His approved push to the fork a pull request came from was refused - no connection lists a fork - and nothing showed him a way past it."
    s, first, second = cards
    githubroute.choose(s, REPO, second, 0)
    fork, mine = 'https://github.com/contributor/public.git', base64.b64encode(b'x-access-token:fake-Personal').decode()
    push = f'git -C "test" push {fork} HEAD:refs/heads/fix'
    with patch.object(shellgate, 'repo_of', return_value=REPO), patch.object(shellgate, 'his_git', return_value=({}, '')) as run:
        assert not shellgate.as_him(s, 1, push, '')[1]
        assert mine in str(run.call_args)
    with patch.object(shellgate, 'repo_of', return_value='somebody/else'):          # ...a checkout of a repo he chose nothing for still asks
        assert 'listing this repository' in shellgate.as_him(s, 1, push, '')[1]


def test_a_gh_write_to_a_contributors_fork_goes_by_the_same_connection_as_a_push_to_it(cards):
    "The loop audit, 2026-12-27: from one checkout a push to the fork raised his card, and a gh write to that fork was refused with none."
    s, first, second = cards
    githubroute.choose(s, REPO, second, 0)
    write = ['gh', 'api', '-X', 'PATCH', 'repos/contributor/public/pulls/7', '-f', 'title=Fix']
    with patch.object(shellgate, 'repo_of', return_value=REPO):
        assert shellgate.host_card(s, None, 'gh', 'work', write)['Secret'] == 'fake-Personal'
        assert shellgate.host_card(s, None, 'gh', 'work', ['gh', 'pr', 'view', '7', '-R', 'contributor/public'])['Secret'] == 'fake-Personal'
    with patch.object(shellgate, 'repo_of', return_value='somebody/else'), pytest.raises(PermissionError, match='listing this repository'):
        shellgate.host_card(s, None, 'gh', 'work', write)
