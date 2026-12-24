import json
from unittest.mock import patch
import pytest
from taskuary import agenttools, outputs, officefiles
from taskuary.store import MemoryStore
from taskuary.testing import Factory


@pytest.mark.parametrize('ext', ['docx', 'xlsx', 'pptx', 'pdf'])
def test_document_from_catalog(tmp_path, ext):
    s = MemoryStore()
    tid = Factory(s).task('Draft the report')
    with patch('taskuary.config.home', return_value=tmp_path):
        assert 'write_document' in agenttools.find(s, tid, ext)
        args = {'filename': 'Report.' + ext, 'text': '# Report\nItem | Total\nSales | 42'}
        out = agenttools.call(s, tid, 'write_document', args, {})
        p = outputs.resolve(tid, args['filename'])
        assert p and p.stat().st_size and p.name in out, out
        original = p.read_bytes()
        with pytest.raises(ValueError, match='already exists'):
            officefiles.for_task(tid, args)
        if ext == 'docx':
            assert 'write_document: ' in agenttools.find(s, tid, 'Word')
            edited = {'filename': 'Copy.docx', 'source': p.name, 'old': 'Sales', 'text': 'Orders'}
            agenttools.call(s, tid, 'write_document', edited, {})
            assert 'Orders' in json.dumps(outputs.previewed(p.with_name('Copy.docx')))
        assert p.read_bytes() == original


@pytest.mark.parametrize('name', ['../x.docx', 'C:\\test.docx', 'sub/x.docx', 'a:b.pdf', 'x.exe', 'CON.docx'])
def test_output_name_is_local(tmp_path, name):
    with patch('taskuary.config.home', return_value=tmp_path), pytest.raises(ValueError):
        officefiles.for_task(1, {'filename': name, 'text': 'Hello'})
