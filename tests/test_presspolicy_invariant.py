"""EVERY GATE'S OUTCOME COMES FROM presspolicy.decide (the owner, 2026-11-30: one rulebook). Read from the code itself, so a gate that decides
on its own - a table of its own, a card filed with no word from the rulebook - fails the build."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'taskuary'
GATES = ('gate', 'shellgate', 'readgate', 'egress', 'browsergate', 'agentdesktop', 'scopes', 'reasonnet', 'flow', 'hooks', 'apiagent')
HELD = {'shell_act', 'browser_act', 'desktop_act', 'outside_tool', 'run_tool', 'REASON_MESSAGE'}
RULEBOOK = {('pp', 'decide'), ('pp', 'held'), ('pp', 'answer'), ('pp', 'wall_of'), ('presspolicy', 'decide'), ('presspolicy', 'held'),
            ('presspolicy', 'answer'), ('scopes', 'reaches')}          # ...scopes.reaches is itself pinned to decide below


def _tree(name): return ast.parse((ROOT / f'{name}.py').read_text(encoding='utf-8'))
def _calls(node): return {(c.func.value.id, c.func.attr) for c in ast.walk(node) if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute)
                          and isinstance(c.func.value, ast.Name)}
def _names(node): return {c.func.id for c in ast.walk(node) if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)}


def _files_a_card(fn) -> bool:
    for c in ast.walk(fn):
        if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute) and c.func.attr == 'queue' and len(c.args) >= 3 and isinstance(c.args[2], ast.Dict):
            for k, v in zip(c.args[2].keys, c.args[2].values):
                if isinstance(k, ast.Constant) and k.value == 'action' and ((isinstance(v, ast.Constant) and v.value in HELD) or (isinstance(v, ast.Name) and v.id in HELD)):
                    return True
    return False


def test_no_gate_keeps_a_table_of_its_own():
    for name in GATES:
        for n in _tree(name).body:
            ts = [t.id for t in getattr(n, 'targets', [getattr(n, 'target', None)]) if isinstance(t, ast.Name)] if isinstance(n, (ast.Assign, ast.AnnAssign)) else []
            assert not {'TABLE', 'BIG4', 'Row'} & set(ts), f'{name}.py keeps a table of what waits - presspolicy.TABLE is the one'
    assert not hasattr(__import__('taskuary.gate', fromlist=['x']), 'TABLE')


def test_every_card_a_gate_files_is_decided_by_the_rulebook():
    """A function that files a held card asks the rulebook itself, or every function of its module that calls it does."""
    bad = []
    for name in GATES:
        fns = {n.name: n for n in ast.walk(_tree(name)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        top = [n for n in _tree(name).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        for f in top:
            if not _files_a_card(f) or _calls(f) & RULEBOOK: continue
            callers = [g for g in top if f.name in _names(g) and g is not f]
            if not callers or any(not (_calls(g) & RULEBOOK) for g in callers): bad.append(f'{name}.{f.name}')
    assert not bad, f'these file a card the rulebook (presspolicy.decide) never decided: {bad}'


def test_the_connector_classifier_answers_through_the_rulebook():
    [f] = [n for n in _tree('scopes').body if isinstance(n, ast.FunctionDef) and n.name == 'reaches']
    assert ('pp', 'decide') in _calls(f)
