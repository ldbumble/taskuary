from unittest.mock import patch

import pytest

from taskuary import browsergate as bg, browserview, docsync, signin, webtools
from taskuary.store import MemoryStore
from taskuary.testing import Factory


@pytest.mark.parametrize('kind, title, url', [
    ('gohighlevel', 'Check GHL contacts', 'https://app.gohighlevel.com/login'),
    ('gohighlevel', 'Check Go High Level contacts', 'https://app.leadconnectorhq.com/'),
    ('pipedrive', 'Check Pipedrive deals', 'https://app.pipedrive.com/login'),
])
def test_connected_tool_before_owner_or_vault(kind, title, url):
    s = MemoryStore()
    tid = Factory(s).task(title)
    cid = s.get_connector_by_type(kind)['ConnectorId']
    assert not bg.connected_tools(s, tid, url)
    s.save_connector({'ConnectorId': cid, 'Active': 1, 'Secret': 'fixture', 'ConfigJson': '{"location_id":"demo"}'}, 't')
    assert cid in [c['ConnectorId'] for c, _ in docsync.systems_of(s, tid)]
    assert not bg.connected_tools(s, tid, url.split('/login')[0].rstrip('/') + '.unrelated.example')
    with patch('taskuary.workstreams.may_use', return_value=False):
        assert not bg.connected_tools(s, tid, url)
    with patch.object(signin, 'fields_of', return_value={'top': True, 'password': True, 'href': url}):
        guidance = signin.ready(s, tid, 'test')
        assert kind + '_read' in guidance
        if kind == 'gohighlevel': assert 'gohighlevel_write' in guidance
    with patch.object(browserview, 'state', return_value={'open': True, 'url': url}), \
            patch.object(bg, 'page_error', return_value=''), patch.object(signin, 'needs', return_value={'auto': True}) as vault:
        got = browserview.hand_over(s, tid, sid='test', sign_in=True)
        assert not got['ok'] and kind + '_read' in got['why']
        vault.assert_not_called()
        assert not browserview.handing(s, tid)
        result = browserview.hand_over(s, tid, sid='test', sign_in=True, browser_reason='This export is only in the web UI')
        # ...a step its tools cannot do is his sign-in like any other, whichever connection it is
        vault.assert_called_once()
        assert not bg.login_route(s, tid, url, 'This export is only in the web UI')
        assert not bg.login_route(s, tid, url.split('/login')[0].rstrip('/') + '/settings/pipelines')


def test_only_explicit_username_first_login_goes_to_vault():
    f = dict(top=True, user=True, named=True)
    assert not signin.login_step(f)
    f.update(usernameFirst=True)
    assert signin.login_step(f)
    assert not signin.login_step(dict(f, top=False))
    assert not signin.login_step(dict(f, fresh=True))


def test_approved_picker_resolves_relative_path_and_never_retries_timeout(tmp_path):
    doc = tmp_path / 'sample form.pdf'
    doc.write_bytes(b'fixture')
    args = ['upload', '@e3', doc.name]
    with patch.object(bg, '_run', return_value=(1, 'Node is not a file input element')) as run, \
            patch.object(bg, 'picked', return_value=(0, 'ok')) as picker:
        assert bg.run_act('s', args, 60, 'act', str(tmp_path)) == (0, 'ok')
        picker.assert_called_once_with('s', '@e3', [str(doc.resolve())])
        run.return_value = (124, 'timeout')
        assert bg.run_act('s', args, 60, 'act', str(tmp_path))[0] == 124
        assert picker.call_count == 1


def test_upload_resolves_task_attachment_before_approval(tmp_path):
    doc = tmp_path / 'sample.pdf'
    with patch.object(browserview, 'installed', return_value=True), patch.object(browserview, 'state', return_value={'open': True}), \
            patch('taskuary.agenttools.mail_file', return_value=(doc.name, doc)) as lookup, patch.object(webtools, '_act') as act:
        webtools._browser(None, 3, 's', 'browser_upload', {'ref': 'e4', 'files': 'attachment 12'})
        lookup.assert_called_once_with(None, 3, '12')
        act.assert_called_once_with(None, 3, 's', ['upload', '@e4', str(doc.resolve())])
        lookup.side_effect = ValueError('not on this task')
        with pytest.raises(ValueError, match='not on this task'):
            webtools._browser(None, 3, 's', 'browser_upload', {'ref': 'e4', 'files': ['attachment 19']})
        assert act.call_count == 1


def test_a_fill_replaces_what_a_rich_text_box_held():
    "2026-12-30: in a box of words the page makes editable the driver put the new words in front of the old and said Done. A plain box is only filled."
    for value, text, first in (('', 'Old words', [['focus', '@e1'], ['press', 'Control+a'], ['press', 'Delete']]), ('Old words', '', []), ('', '', [])):
        ran = []
        def run(sid, args, *a, **k):
            if args[0] == 'get': return 0, value if args[1] == 'value' else text
            ran.append(args); return 0, 'Done'
        with patch.object(bg, '_run', side_effect=run): assert bg.run_act('s', ['fill', '@e1', 'New words'], 60, 'api') == (0, 'Done')
        assert ran == [*first, ['fill', '@e1', 'New words']]
