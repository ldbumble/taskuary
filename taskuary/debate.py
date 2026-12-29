"""Two ordinary agents share a task. Only one holds the task turn at a time."""
import json
from . import brainroute, card, clipool, continuity, demo, events, origin, spawn, terminal


def pair(pick, model, other, other_model, options):
    if demo.enabled(): raise ValueError('Debate requires two connected models outside the demo.')
    choices = {(o['pick'], m if isinstance(m, str) else m['id'])
               for o in options if o.get('ready', True) and not o.get('signed_out')
               for m in (o.get('models') or [o.get('model')]) if m}
    agents = [[pick, model], [other, other_model]]
    if agents[0] == agents[1] or not all(tuple(a) in choices for a in agents):
        raise ValueError('Choose two different available models.')
    return agents


def auto(store, options=None) -> list:
    """Dual asked for in words, with no chooser (a phone, the Assistant): the AI his task would open on, and another - a different AI where
    there is one, else another model of the same - each on its first model, as New's chooser offers them. ValueError when there are not two."""
    from . import general
    options = general.brain_options(store) if options is None else options
    ready = [(o['pick'], m if isinstance(m, str) else m['id']) for o in options if o.get('ready', True) and not o.get('signed_out')
             for m in (o.get('models') or [o.get('model')]) if m]
    if not ready: raise ValueError('Dual mode needs two connected models, and none is connected.')
    want = general.opening(store)[0]
    first = next((r for r in ready if r[0] == want), ready[0])
    other = next((r for r in ready if r[0] != first[0]), None) or next((r for r in ready if r != first), None)
    if not other: raise ValueError('Dual mode needs two connected models - connect a second AI, or start it Solo.')
    return pair(*first, *other, options)


def due(store, pair, now, turn=None, pick=None, model=None) -> list:
    """Which of a shared task's two agents runs the turn that begins: the one the answer before it woke (`turn` next), else the one asked
    for (`pick`, `model`), else - for anything but his line (`turn` stays) - the one that had the floor, `now`: a turn that failed is its own
    agent's to try again. His line goes to the agent he started it with, never to whichever spoke last (the owner, 2026-12-20: "shouldn't it be
    the original model that started it")."""
    a, b = pair
    if (target := (turn or {}).get('next')): return target
    asked = [pick, model or now[1]] in pair       # ...an AI or model that is neither of the two (a page's stale pick after a restart) names nobody
    target = [pick, model or now[1]] if asked else list(now) if (turn or {}).get('stays') and list(now) in pair else a
    # A scheduled Dual turn is explicit. An outage alone never hands a subscription turn to its partner.
    other = b if target == a else a
    if brainroute.subscription(store, target[0]): return target
    return other if not asked and brainroute.off(store, target[0]) and not brainroute.off(store, other[0]) else target


def named(store, pair, target, label: str = '') -> dict:
    "How a turn row records the agent `target` of a shared task (turnend.who_): its AI's label and model, and which of the two it is."
    from .general import provider_options
    label = label or next((o.get('label') or o['pick'] for o in provider_options(store) if o['pick'] == target[0]), target[0])
    return {'speaker': f'{label} / {target[1]}', 'seat': pair.index(list(target)) + 1}
def shared(store, tid) -> bool:
    "Was task `tid` started with two agents (its stored pair)?"
    try: return bool(json.loads((store.get_task(int(tid)) or {}).get('AgentPair') or '[]'))
    except (TypeError, ValueError): return False
def kept(store, tid) -> dict:
    "Who takes a shared task's next turn by its stored facts alone - the conversation saved for it (select) - {} for a task with one agent."
    if not (pair := json.loads((store.get_task(int(tid)) or {}).get('AgentPair') or '[]')): return {}
    from .general import waiting_lines
    saved = store.saved_session(int(tid)) or {}
    return named(store, pair, due(store, pair, [saved.get('Pick'), saved.get('Model')], {'stays': not waiting_lines(store, int(tid))}))


def unreviewed(store, t: dict) -> dict:
    """The newest answer on shared task `t` when the other agent has neither answered it nor recorded that it agrees - {who, other, seat, why}, `why`
    what keeps the other's AI from its turn now (brainroute.off) - else {}: read off the task's events, so a restart or an AI that was out never
    leaves it reading as agreed."""
    if not (pair := json.loads((t or {}).get('AgentPair') or '[]')): return {}
    said = store._rows("SELECT Id, Body FROM event WHERE TaskId=? AND Kind='agent' ORDER BY Id DESC LIMIT 2", (int(t['TaskId']),))
    # ...an agent agrees in its turn, before that turn's own answer: a rest counts from the answer before the newest on
    if not said or events.resting(store, t['TaskId'], said[1]['Id'] if len(said) > 1 else 0): return {}
    names = [named(store, pair, a)['speaker'] for a in pair]
    if (who := json.loads(said[0]['Body'] or '{}').get('who')) not in names: return {}
    i = 1 - names.index(who)
    return {'who': who, 'other': names[i], 'seat': pair[i], 'why': brainroute.off(store, pair[i][0])}
def not_agreed(store, t: dict) -> dict:
    "How that stands as task `t`'s state says it (taskstate._status): {word, hint}, {} where nothing is owed a review."
    if not (u := unreviewed(store, t)): return {}
    who, other = (u[k].replace(' / ', ' \u00b7 ') for k in ('who', 'other'))
    return {'word': 'not reviewed yet', 'hint': f"{who} answered and {other} has not reviewed it" + (f": it {u['why']}" if u['why'] else '')}


def select(session, turn, pick, model):
    """Under the normal turn lock. Never reuse a live CLI or a resume ID across participants."""
    from .general import brain_options
    store, tid = session.store, session.task_id
    a, b = session.pair
    options = brain_options(store)
    target = due(store, session.pair, [session.pick, session.model], turn, pick, model)
    if origin.stranger(store, tid):
        raise ValueError('Debate is paused pending trust.')
    if target != [session.pick, session.model]:
        clipool.close(session.keep())
        # One live CLI slot for the task. Each agent keeps its own conversation and its own place in
        # the task's events while the other has the floor, through a restart too (session_resume.Parked).
        parked = json.loads((store.saved_session(tid) or {}).get('Parked') or '{}')
        mine = parked.pop('|'.join(target), {})
        f = session.frozen
        parked[f'{session.pick}|{session.model}'] = {
            'sid': session.cli_sid, 'frozen': f and [f[0], f[1], sorted(f[2])], 'at': events.swap(store, tid, mine.get('at') or (0, ())),
            'key': continuity.context_key(store, session.pick, session.model) if session.pick else ''}
        kept = mine.get('sid') and mine.get('key') == continuity.context_key(store, *target)
        f = kept and mine.get('frozen')
        session.cli_sid, session.frozen = (mine['sid'] if kept else ''), ((f[0], f[1], set(f[2])) if f else None)
        session.pick, session.model = target
        session.provider = next((o.get('label') or o['pick'] for o in options if o['pick'] == session.pick), session.pick)
        session._remember_session()
        store.save_parked(tid, json.dumps(parked))
    turn['next'] = b if target == a else a
    turn['speaker'] = f'{session.provider} / {session.model}'


def speakers(store, tid) -> dict:
    "{comment id: the agent that said it} for the answers of a shared task, as its turn rows record them (turnend.who_)."
    bodies = (json.loads(r['Body'] or '{}') for r in store._rows("SELECT Body FROM chatlog WHERE TaskId=? AND Kind='turn'", (int(tid),)))
    return {int(b['answer'].rpartition('-')[2]): b['speaker'] for b in bodies if b.get('speaker') and str(b.get('answer') or '').startswith('comment-')}


# WHAT ONE AGENT ASKS OF THE OTHER, after each answer the other is woken by - the owner's own words for that turn's input (2026-12-18: "tell
# the other agent job is to be adversarial ... that is part of the turn"): said here, once, on every hand-off, and in no system prompt
HAND_OFF = "Review my work adversarially: find what is wrong or missing and fix it as necessary. I'll review yours after."
def handed(session, text) -> list | None:
    "The agent a hand-over `text` is for when it was kept in the start queue (exchange) - the one whose review is owed - None for any other input."
    return unreviewed(session.store, session.store.get_task(session.task_id)).get('seat') if HAND_OFF in str(text or '') else None
def keep(store, tid, pick: str, asks: str) -> None:
    """THE OTHER AGENT'S REVIEW IS OWED WHILE ITS AI IS OUT, in the queue's stored row as any wake is - due at the hour that AI's rest is over, or as
    it is signed in or its card turned on (general.setup_ready): dropped, the task said "not reviewed yet" for good and nothing ever ran it. A turn
    already owed there owes the review itself, at its own end."""
    from . import blackboard
    from .general import NO_CLOCK, _owe
    with store.lock:
        if store.get_dispatch(tid): return
        _owe(store, tid, brief=asks)
        at, on = brainroute.cooldowns(store).get(pick), pick.partition(':')[2]
        store._exec("UPDATE dispatchq SET State='retrying', NextAt=?, LastError=?, WaitsOn=? WHERE TaskId=?",
                    (at.isoformat(sep=' ', timespec='seconds') if at else NO_CLOCK, brainroute.off(store, pick), json.dumps(int(on) if on.isdigit() else on), tid))
    blackboard.schedule_due(store)
def exchange(session, turn, text, *args, **kw):
    """An agent's answer is an event of the task (events.answered), and the other agent's turn hears it, as a turn hears mail - for as long as
    it takes (the owner, 2026-12-18: "they stop when the agent says i agree"): until one of them records that it agrees (its `agree` tool) -
    the one stop besides a card that waits on him and his Stop. Owner input already waiting takes precedence."""
    from .general import AND_THEN, Ended, _owe, _through, ended_by_him, waiting_lines
    from . import browserview
    store, tid = session.store, session.task_id
    # ...A REVIEW KEPT OVER A RESTART IS THIS EXCHANGE'S TO HAND OVER once another input starts it: the queue ran its copy beside this one, and the
    # other agent reviewed the same answer twice (2026-12-28). A turn that gave no answer, not by his Stop, owes it again
    kept = [] if HAND_OFF in str(text or '') else [x for x in ((store.get_dispatch(tid) or {}).get('Brief') or '').split(AND_THEN) if HAND_OFF in x]
    for x in kept: _through(store, tid, x)
    # ...and a review whose own turn failed is asked again as that agent's next turn begins: its words went with the turn that was told them
    if turn.get('stays') and not turn.get('next') and (u := unreviewed(store, store.get_task(tid))).get('seat') == [session.pick, session.model]:
        text = '\n\n'.join(x for x in (f"{u['who']}: {HAND_OFF}", str(text or '')) if x)
    try: answer = session._send_prompt(text, *args, exchange=turn, **kw)
    finally:
        if not turn.get('reply') and not (turn.get('cancel') and turn['cancel'].is_set()):
            for x in kept: _owe(store, tid, brief=x)
    while turn.get('reply'):
        asks = f"{turn['speaker']}: {HAND_OFF}"
        if (turn['cancel'].is_set() or not session.alive or getattr(session, 'ending', False) or session.busy
                or session.last != turn['at'] or session.waiting_turns or waiting_lines(store, tid)
                or card.front(store, tid) or browserview.handing(store, tid)
                or (store.get_task(tid) or {}).get('Status') not in ('open', 'in_progress')
                or events.resting(store, tid, session.upto)):     # ...its agent recorded that it agrees
            break
        # ...its AI is out: no turn is started only to fail again
        if brainroute.off(store, turn['next'][0]): keep(store, tid, turn['next'][0], asks); break
        # ...THE APP CLOSED BETWEEN THE TWO: the other's turn is owed, in the queue's stored row as any wake's is, and the next start runs it
        if terminal.CLOSING.is_set() or spawn.closing():
            _owe(store, tid, brief=asks); break
        since, cancel = turn['at'], turn['cancel']
        if cancel.is_set(): break
        turn = {'next': turn['next']}
        token = origin.OWNER_SPEAKS.set(False)
        try:
            with origin.one_reading(anew=True):      # ...each turn reads whose task it is afresh, as every turn does
                answer = session._send_prompt(asks, as_owner=False, echo=False, since=since,
                                              cancel=cancel, exchange=turn) or answer
        # ...THE SESSION ENDED BETWEEN THE TWO: the first agent's turn is done, so only the other's is owed - the whole hand-over was said again
        except Ended:
            if not ended_by_him(store, tid, session): _owe(store, tid, brief=asks)
            break
        finally:
            origin.OWNER_SPEAKS.reset(token)
    return answer
