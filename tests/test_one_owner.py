"""ONE OWNER PER FACT (the one-owner plan, 2026-12-02): each fix added "THE ONE" function and switched only the caller that was wrong, and
nothing failed when a new reader appeared. These guards fail when one does. No allowlist grows: a new reader goes through the owner.
Group B (task state): whether anything runs for a task is taskstate.working's to say - general.working is read there only - and a task's
state words are taskstate.status's (lanes.json through it); no module keeps a table of them of its own."""
import ast, re
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent / 'taskuary'
SRC = Path(__file__).resolve().parent.parent / 'website' / 'src'


def _modules():
    for p in sorted(PKG.rglob('*.py')): yield p, ast.parse(p.read_text(encoding='utf-8'))


def test_general_working_is_read_by_taskstate_only():
    "general.working( - the session's own word - is read only by taskstate.working, which says what runs (task 1536)."
    seen = []
    for p, tree in _modules():
        if p.name in ('taskstate.py', 'general.py'): continue
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'working' and \
                    isinstance(n.func.value, ast.Name) and n.func.value.id == 'general':
                seen.append(f'{p.name}:{n.lineno}')
            if isinstance(n, ast.ImportFrom) and (n.module or '').endswith('general') and any(a.name == 'working' for a in n.names):
                seen.append(f'{p.name}:{n.lineno} (import)')
    assert not seen, f'read taskstate.working instead: {seen}'


def test_no_module_keeps_its_own_task_state_words():
    """A task's state words come from taskstate.status (lanes.json through lanes.word): the phone kept "handed over, not started", the rail
    a LANE_WORDS table, the presentation a _LANE_WORDS one, the Assistant "nobody is on it" - and each drifted from the header."""
    own = re.compile(r"\b_?LANE_WORDS\b|handed over, not started|'nobody is on it'|a reply is drafted and waiting on you")
    bad = [f'{p.name}:{i}' for p in sorted(PKG.rglob('*.py'))
           for i, line in enumerate(p.read_text(encoding='utf-8').splitlines(), 1) if own.search(line.split('#')[0])]
    assert not bad, bad


def test_the_page_never_derives_a_task_state_of_its_own():
    """The page draws the server's State (taskstate.status): the list's chip fell back to a lane of its own off the session and the run, and
    the census was counted again in the browser."""
    ui, lanes_js = (SRC / 'ui.jsx').read_text(encoding='utf-8'), (SRC / 'lanes.js').read_text(encoding='utf-8')
    assert 'taskLane' not in ui and 'busyNow' not in ui, 'ui.jsx reads t.State'
    assert 'export const census' not in lanes_js, 'the server counts (lanes.census, the pile\'s `census`)'
    assert 'COLUMN_OF' not in (SRC / 'BoardView.jsx').read_text(encoding='utf-8'), 'the Board draws State.column (taskstate.column)'
