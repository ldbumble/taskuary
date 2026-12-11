"""A file the agent named that cannot go is said by its name, in words - never the path it wrote (the overnight run, 2026-11-03: "Not attached
to the reply - C:\\Users\\...\\files\\vendors-2026.txt: only a file from the working folder ..." stood on the task)."""
import tempfile
from pathlib import Path

from taskuary import agenttools
from taskuary.store import MemoryStore


def test_a_refused_show_names_the_file_without_its_path():
    s = MemoryStore(); tid = s.create_task({'Title': 'Vendor list', 'Kind': 'general', 'Status': 'open'}, 't')
    outside = str(Path(tempfile.gettempdir()).parent / 'Elsewhere' / 'files' / 'vendors-2026.txt')
    try: agenttools.call(s, tid, 'show', {'files': [outside]}, {})
    except ValueError as e: said = str(e)
    assert 'vendors-2026.txt' in said and 'Elsewhere' not in said and '\\' not in said, said
