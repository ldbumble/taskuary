"""ONE OWNER PER FACT (the one-owner plan, 2026-12-02): each fix added "THE ONE" function and switched only the caller that was wrong, and
nothing failed when a new reader appeared. These guards fail when one does. No allowlist grows: a new reader goes through the owner.
Group A (card truth): where a review's card stands - set aside, failed, taken back, sent - is read in card.py and the few modules that write
it; every other module and every component reads card.view / cardView.js, so the raw columns that say it are guarded by symbol.
Group B (task state): whether anything runs for a task is taskstate.working's to say - general.working is read there only - and a task's
state words are taskstate.status's (lanes.json through it); no module keeps a table of them of its own."""
import ast, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG, SRC = ROOT / 'taskuary', ROOT / 'website' / 'src'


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


def test_a_tasks_status_is_carried_as_the_one_object():
    """Every surface carries the one status object (taskstate.statuses / status_of): the list, the task's read, its chat, the rail and the phone
    each called taskstate.status with a session and a moment of their own, and the page arbitrated between them by when each was read (the code
    judge, round 3)."""
    seen = [f'{p.name}:{n.lineno}' for p, tree in _modules() if p.name != 'taskstate.py' for n in ast.walk(tree)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'status' and isinstance(n.func.value, ast.Name)
            and n.func.value.id == 'taskstate']
    assert not seen, f'carry taskstate.status_of / statuses instead: {seen}'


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


# ── group A ──
OWNERS = {'card.py', 'cardqueue.py', 'verdicts.py', 'proposals.py', 'store.py'}
COLS = re.compile(r'\b(DecideNote|ActError|DeliveryState|DeliveryClaim)\b')


def _docs(tree) -> set:
    "The ids of every docstring's node: a docstring may name a column in prose."
    return {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and n.body and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}


def _py():
    for p in sorted((ROOT / 'taskuary').rglob('*.py')):
        yield p, ast.parse(p.read_text(encoding='utf-8'))


def test_the_raw_columns_of_a_cards_state_are_read_only_by_its_owners():
    bad = []
    for p, t in _py():
        if p.name in OWNERS: continue
        docs = _docs(t)
        bad += [f'{p.name}:{n.lineno} {COLS.search(n.value)[0]}' for n in ast.walk(t)
                if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs and COLS.search(n.value)]
    assert not bad, f'read through card.view / card.delivery / card.note, not the raw column: {bad}'


def test_a_card_set_aside_or_taken_back_is_told_apart_only_by_its_owners():
    """A review's Status compared against 'superseded' - set aside, failed, moved or taken back alike - is the state machine's (card.state_of),
    nobody else's. (An event's own stored `status` is its record, not the row.)"""
    sup = lambda x: isinstance(x, ast.Constant) and x.value == 'superseded' or isinstance(x, (ast.Tuple, ast.List, ast.Set)) and any(sup(e) for e in x.elts)
    col = lambda x: (isinstance(x, ast.Subscript) and isinstance(x.slice, ast.Constant) and x.slice.value == 'Status'
                     or isinstance(x, ast.Call) and getattr(x.func, 'attr', '') == 'get' and x.args and isinstance(x.args[0], ast.Constant) and x.args[0].value == 'Status')
    bad = []
    for p, t in _py():
        if p.name in OWNERS: continue
        bad += [f'{p.name}:{n.lineno}' for n in ast.walk(t) if isinstance(n, ast.Compare)
                and any(map(sup, [n.left, *n.comparators])) and any(map(col, [n.left, *n.comparators]))]
    assert not bad, f'ask card.state_of (or card.retired), not the raw status: {bad}'


def test_whether_a_card_waits_on_him_is_asked_of_card_alone():
    bad = [f'{p.name}:{n.lineno}' for p, t in _py() if p.name != 'card.py' for n in ast.walk(t) if isinstance(n, ast.Call)
           and (getattr(n.func, 'attr', None) or getattr(n.func, 'id', None)) in ('waiting_on_owner', '_waiting_on_owner')]
    assert not bad, f'ask card.waiting_row / card.waiting: {bad}'


def _strip_comments(js: str) -> str:
    js = re.sub(r'/\*.*?\*/', '', js, flags=re.S)
    return re.sub(r'(^|[^:"\'`\\])//[^\n]*', r'\1', js)


def test_no_component_reads_a_cards_raw_columns():
    src = ROOT / 'website' / 'src'
    bad = [f'{p.name}: {m[0]}' for p in sorted([*src.rglob('*.js'), *src.rglob('*.jsx')]) if p.name != 'cardView.js'
           for m in [COLS.search(_strip_comments(p.read_text(encoding='utf-8')))] if m]
    assert not bad, f'read row.view through website/src/cardView.js: {bad}'
