"""THE REPLAY'S SINK (TASKUARY_SINK=1; the owner, 2026-12-09: "Why doesn't the walk through tests press all the buttons"). The local replay
(tools/realloop/presses.py) presses every card an agent raised - approve, edit, dismiss, twice, after the agent stopped, and a press whose act
fails - and nothing it presses may leave the machine. So in a replay every act a press hands to the outside goes through `out`, at the press's
dispatch (verdicts._deliver_review for a letter, every channel; proposals.execute and close_pr for an act, every connector): it is written
down as what would have gone (sink.jsonl in the home) and answered as the replay chose (plan.json beside it): went, or failed.

Fail closed: an act that writes only Taskuary's own store (OWN) runs as it is; any other act known to the press road is sunk; a step whose
press would let an agent's own waiting call run it (a held command, a live call) has no sink path, and neither does an act this list does not
know - each refuses, and nothing runs."""
import itertools, json, os, threading, time
from pathlib import Path

FLAG, DIR = 'TASKUARY_SINK', 'TASKUARY_SINK_DIR'
# ...the acts whose press writes only Taskuary's own store (a setting, a routine's steps, a task split, a skill, a question's answers): run as they are
OWN = frozenset({'questions', 'settings', 'repair_workflow', 'change_setup', 'break_out', 'forget_memory', 'save_routine', 'start_task', 'use_repo',
                 'switch_ai', 'move_profile', 'add_signature', 'use_desktop', 'page_step', 'change_skill'})
# ...the acts that reach a connector, a site, a repository or a machine: written down, never run
SUNK = frozenset({'letter', 'run_tool', 'land', 'open_pr', 'comment_issue', 'close_issue', 'merge_pr', 'close_pr', 'close_item', 'rerun_report',
                  'reason_message', 'outside_tool', 'browser_act', 'shell_act', 'desktop_act'})
_N, _LOCK = itertools.count(1), threading.Lock()


class Failed(RuntimeError):
    "A press the replay asked to fail: the far side said no (a 400), as a provider that refuses the act does - nothing went."
    status = 400


def enabled() -> bool: return str(os.environ.get(FLAG) or '').strip().lower() in ('1', 'true', 'yes', 'on')


def folder() -> Path:
    from . import config
    return Path(os.environ.get(DIR) or Path(config.home()) / 'sink')


def plan(outcome: str = 'went', why: str = '') -> None:
    "The replay's choice for the presses that follow: 'went' or 'fails' (with the provider's words `why`)."
    folder().mkdir(parents=True, exist_ok=True)
    (folder() / 'plan.json').write_text(json.dumps({'outcome': outcome, 'why': why}), encoding='utf-8')


def _plan() -> dict:
    try: return json.loads((folder() / 'plan.json').read_text(encoding='utf-8'))
    except (OSError, ValueError): return {}


def caught() -> list:
    "Every act the sink took, oldest first."
    try: return [json.loads(l) for l in (folder() / 'sink.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]
    except OSError: return []


def _live_call(what: dict) -> bool:
    "A held step an agent's own call still waits on: his yes would let THAT process run it, where no sink reaches."
    if not what.get('wait'): return False
    from . import presswait
    return bool(presswait.live(what.get('wait')))


def out(act: str, what: dict, run, review: dict = None):
    """THE ONE SEAM a press's act leaves through: `run()` outside a replay; in one, `act` ('letter', or the proposal's action) recorded with
    `what` (the approved snapshot or proposal) and answered as planned - or refused where it has no sink path. -> what `run` would answer."""
    if not enabled(): return run()
    if act in OWN: return run()
    if act not in SUNK or act in ('shell_act', 'browser_act', 'desktop_act') and _live_call(what):
        raise RuntimeError(f'the replay has no sink path for {act!r}, so nothing ran - a replay never lets an act reach past its sink')
    p = _plan()
    row = {'n': next(_N), 'at': time.time(), 'act': act, 'review': (review or {}).get('ReviewId'), 'task': (review or {}).get('TaskId'),
           'outcome': 'failed' if p.get('outcome') == 'fails' else 'went', 'what': what}
    folder().mkdir(parents=True, exist_ok=True)
    with _LOCK, open(folder() / 'sink.jsonl', 'a', encoding='utf-8') as f: f.write(json.dumps(row, default=str, ensure_ascii=False) + '\n')
    if row['outcome'] == 'failed': raise Failed(p.get('why') or 'the provider refused it (400 Bad Request), as the replay asked - nothing went')
    if act == 'letter':
        from .demo import pretend_sent                 # ...what a delivery answers, with nothing delivered (the demo's own receipt)
        return {**pretend_sent(what), 'demo': False, 'sink': row['n']}
    return {'sink': row['n'], 'said': 'Recorded by the replay sink - nothing left this computer.'}
