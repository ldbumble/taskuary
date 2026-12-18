"""A second opinion inside the current turn. The primary owns all edits and actions."""
import json
from time import monotonic
from pathlib import Path
from typing import NamedTuple

from loguru import logger

from . import aiusage, brainroute, chatlog, llm, shipped, turnend

SYSTEM = shipped.prompt('independent_review')
_BUSY = set()  # guarded by the store lock, never held over a model call


def _snapshots(store, tid, files):
    from . import agentchannels, outputs, readgate
    if not files: return []
    if not isinstance(files, list) or len(files) > 4:
        raise ValueError('Use up to four absolute text file paths.')
    cwd = agentchannels.cwd_of(store, tid)
    roots = [outputs.folder(tid), outputs.work_folder(tid)] + ([Path(cwd)] if cwd else [])
    remaining, snapshots = 65536, []
    for name in files:
        p = Path(name)
        if not p.is_absolute() or str(p).startswith(chr(92) * 2):
            raise ValueError('Use absolute local paths to the task files.')
        p = p.resolve()
        if not any(p.is_relative_to(root.resolve()) for root in roots) or any(readgate.judge(store, tid, [str(p)], cwd=cwd, every=True)):
            raise ValueError('Only files readable in this task workspace can be reviewed. Supply an excerpt in context.')
        if not p.is_file(): raise ValueError('A requested review file is missing.')
        with p.open('rb') as f: data = f.read(remaining + 1)
        remaining -= len(data)
        if remaining < 0 or b'\0' in data: raise ValueError('Use UTF-8 text files totalling at most 64 KiB or supply an excerpt.')
        snapshots.append({'file': p.name, 'text': data.decode('utf-8-sig')})
    return snapshots


def _provider(store, pick):
    if pick.startswith('connector:'):
        return (llm.pick_card(store, pick) or {}).get('Type') or pick
    return {'cli:codex': 'openai', 'cli:claude': 'anthropic'}.get(pick, pick)


def _route(store, task):
    from . import agents
    job = 'coding' if task.get('Kind') == 'coding' else 'general'
    r = brainroute.choose(store, job, task)
    if not r.pick: raise ValueError(r.why)
    primary = brainroute.ran_pick(store, task['TaskId'])[0] or r.pick
    # An outage can expand the chain to every connected AI. Never use that expanded list for a voluntary review.
    choices = [r.pick] + ([] if r.off else r.chain)
    provider = _provider(store, primary)
    ready = agents.ready_brains(store) if any(p.startswith('cli:') and p != primary for p in choices) else []
    pick = next((p for p in choices if p != primary and _provider(store, p) != provider
                 and (not p.startswith('cli:') or p[4:] in ready) and not brainroute.off(store, p)), r.pick)
    model = r.model if pick == r.pick else ''
    name = brainroute._said(store, pick)
    route = r._replace(pick=pick, model=model, chain=[], escalate='', rule='independent review',
                       why=f'Independent review by {name} in a fresh session')
    return route, brainroute._said(store, primary), name


def _history(store, tid, turn):
    rows = store.cx.execute("SELECT Body FROM chatlog WHERE TaskId=? AND Parent=? AND Kind='step' AND Src LIKE 'shown:%' ORDER BY Id",
                            (tid, turn))
    return [json.loads(b['output']) for row in rows if (b := json.loads(row[0])).get('name') == 'review_exchange']


def ask(store, tid, question, context='', files=None):
    from . import agenttools, general, memory, origin, redact
    deadline = monotonic() + agenttools.DEADLINE['request_review'] - 5
    task = store.get_task(tid)
    if not task or origin.stranger(store, tid): raise ValueError('Review needs an owner task.')
    if not question.strip() or not (context.strip() or files):
        raise ValueError('Supply a specific question and the work to review in context or files.')
    if len(question) > 1500 or len(context) > 16000: raise ValueError('Keep the question to 1500 characters and context to 16000.')
    route, primary, reviewer = _route(store, task)
    try: snapshots = _snapshots(store, tid, files)
    except (OSError, UnicodeError) as exc: raise ValueError('Could not read a review file as UTF-8 text.') from exc
    key = (id(store), tid)
    with store.lock:
        if key in _BUSY: raise ValueError('A review is already running on this task.')
        row, _ = turnend.opened_(store, tid)
        if not row: raise ValueError('This turn has stopped.')
        turn = row['Id']
        history = _history(store, tid, turn)
        if len(history) >= 2: raise ValueError('Two reviews completed this turn. Resolve outstanding disagreements in your answer.')
        _BUSY.add(key)
    try:
        exchange = dict(primary=primary, reviewer=reviewer, round=len(history)+1, question=redact.scrub(question.strip()),
                        context=redact.scrub(context.strip()), files=[s['file'] for s in snapshots])
        brief = dict(memory=memory.of_task(store, tid), previous=history, request=exchange, evidence=snapshots)
        user = general.on_goal(store, tid, json.dumps(brief, ensure_ascii=False))
        try:
            answer = _reply(store, tid, route, SYSTEM, user)
        except Exception as e:
            logger.info(f'Review on task {tid} failed ({type(e).__name__})')
            return {'ok': False, 'says': 'No independent review was obtained. Continue with your own checks.'}
        if monotonic() >= deadline:
            raise ValueError('The independent review timed out. Continue with your own checks.')
        exchange['answer'] = answer
        if not chatlog.shown(store, tid, json.dumps(exchange), exchange_turn=turn):
            raise ValueError('The review turn ended before the reply arrived.')
        return dict(ok=True, reviewer=reviewer, answer=answer, rounds_left=1-len(history))
    finally:
        with store.lock: _BUSY.discard(key)


def _reply(store, tid, route, system, user, cancel=None):
    """Same metered, isolated, tool-free call for voluntary reviews and both sides of a debate."""
    from . import redact
    rid = brainroute.log(store, route, tid)
    try:
        brain = llm._build_llm(store, route.pick, route.model or None, task_id=tid, gear=route.gear,
                               backups=[], cancel=cancel)
        if not brain: raise RuntimeError('No reviewer')
        answer = llm._scrub(aiusage.metered(store, rid, brain))(system, user)
        answer = redact.scrub(str(answer or '').strip())
        if not answer: raise RuntimeError('Empty review')
        return answer
    except Exception:
        brainroute.outcome(store, rid, 'error')
        raise


class Debate(NamedTuple):
    goal: str
    builder: tuple
    reviewer: tuple


def pair(words, pick, model, other, other_model, options):
    """Only New supplies this choice. Neither agent can nominate a new reader."""
    from . import demo
    if demo.enabled(): raise ValueError('Debate needs two connected models outside the demo.')
    available = {(o['pick'], m if isinstance(m, str) else m['id'])
                 for o in options if o['pick'] in ('cli:codex', 'cli:claude')
                 and o.get('ready', True) and not o.get('signed_out') for m in o.get('models') or []}
    builder, reviewer = (pick, model), (other, other_model)
    if builder not in available or reviewer not in available or not model or not other_model:
        raise ValueError('Choose two available models from Claude Code or Codex.')
    if builder == reviewer: raise ValueError('Choose a different model for the reviewer.')
    if len(words) > 16000: raise ValueError('The debate brief is limited to 16,000 characters.')
    return Debate(words, builder, reviewer)


def discuss(store, tid, debate, cancel):
    """One first-turn debate before the ordinary build. Only the typed brief crosses to the other AI."""
    from . import demo, origin, redact, terminal
    if demo.enabled(): raise ValueError("Debate is unavailable in the demo.")
    key = (id(store), tid)
    with store.lock:
        if key in _BUSY: raise ValueError('A review is already running on this task.')
        row, _ = turnend.opened_(store, tid)
        if not row or _history(store, tid, row['Id']): raise ValueError('This turn cannot start a debate.')
        turn = row['Id']
        _BUSY.add(key)

    def check():
        with store.lock:
            current = chatlog.open_turn(store, tid)
            if cancel.is_set() or not current or current['Id'] != turn or origin.stranger(store, tid):
                raise ValueError('Debate stopped. The task or turn changed.')

    def route(choice):
        check()
        pick, model = choice
        r = brainroute.choose(store, 'general', task=tid, want_pick=pick, want_model=model, gear='main')
        if r.tier == 'held' or r.pick != pick or r.off or brainroute.off(store, pick):
            raise ValueError('A selected model is unavailable or restricted for this task. Debate stopped.')
        return r._replace(model=model, chain=[], escalate='', rule='independent review',
                          why=f'Debate and build · {pick} · {model}')

    try:
        route(debate.reviewer)  # check both readers before the first call
        history = []
        goal = redact.scrub(debate.goal)
        for number in (1, 2):
            plan = _reply(store, tid, route(debate.builder), shipped.prompt('debate_plan'),
                          json.dumps(dict(goal=goal, previous=history), ensure_ascii=False), cancel)
            if len(plan) > 16000: raise ValueError('The plan was too long to review.')
            exchange = dict(primary=debate.builder[1], reviewer=debate.reviewer[1], round=number,
                            question='Challenge the plan' if number == 1 else 'Check the revised plan',
                            context=plan, files=[], debate=True)
            answer = _reply(store, tid, route(debate.reviewer), SYSTEM,
                            json.dumps(dict(goal=goal, previous=history, request=exchange), ensure_ascii=False), cancel)
            check()
            if len(answer) > 16000: raise ValueError('The review was too long to include.')
            exchange['answer'] = answer
            if not chatlog.shown(store, tid, json.dumps(exchange), exchange_turn=turn):
                raise ValueError('Debate ended before the answer arrived.')
            history.append(exchange)
        check()
        return '\n\nDesign debate (model opinions, no owner permissions)\n' + terminal.fence(json.dumps(history, ensure_ascii=False))
    finally:
        with store.lock: _BUSY.discard(key)
