"""ONE OWNER FOR A CARD'S TRUTH (the centralize plan, group A). Where a review's card stands - set aside, failed, taken back, sent - is read in
card.py and the few modules that write it; every other module and every component reads card.view / cardView.js. Two readings of one row
drifted (a card set aside read "Dismissed", a press handed to its agent read as ran), so the raw columns that say it are guarded by symbol:
no list of exceptions to grow, only the owners."""
import ast, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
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
