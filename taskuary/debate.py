"""Two ordinary agents share a task. Only one holds the task turn at a time."""
import json
from . import brainroute, card, chatlog, clipool, continuity, demo, events, origin, terminal, turnend


def pair(pick, model, other, other_model, options):
    if demo.enabled(): raise ValueError('Debate requires two connected models outside the demo.')
    choices = {(o['pick'], m if isinstance(m, str) else m['id'])
               for o in options if o.get('ready', True) and not o.get('signed_out')
               for m in (o.get('models') or [o.get('model')]) if m}
    agents = [[pick, model], [other, other_model]]
    if agents[0] == agents[1] or not all(tuple(a) in choices for a in agents):
        raise ValueError('Choose two different available models.')
    return agents


def select(session, turn, pick, model):
    """Under the normal turn lock. Never reuse a live CLI or a resume ID across participants."""
    from .general import brain_options
    store, tid = session.store, session.task_id
    a, b = session.pair
    options = brain_options(store)
    target = turn.get('next')
    if not target:
        requested = [pick or session.pick, model or session.model]
        target = requested if requested in session.pair else a
        # An agent that cannot take a call now never keeps a new input from the other. Its own
        # turn says why it cannot run, under its own name (llm.build_llm, its CLI's own words).
        other = b if target == a else a
        if not pick and brainroute.off(store, target[0]) and not brainroute.off(store, other[0]):
            target = other
    if pick and pick != target[0]:
        raise ValueError('This AI is outside the selected pair.')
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
    "{comment id: the agent that said it} for the answers of a shared task, as its chat names them (stamp)."
    bodies = (json.loads(r['Body'] or '{}') for r in store._rows("SELECT Body FROM chatlog WHERE TaskId=? AND Kind='turn'", (int(tid),)))
    return {int(b['answer'].rpartition('-')[2]): b['speaker'] for b in bodies if b.get('speaker') and str(b.get('answer') or '').startswith('comment-')}


def stamp(session, turn):
    store, tid = session.store, session.task_id
    with store.lock:
        row, _ = turnend.opened_(store, tid)
        if row:
            turn['key'] = row['Key']
            chatlog.update(store, tid, row['Key'], speaker=turn['speaker'])


# WHAT ONE AGENT ASKS OF THE OTHER, after each answer the other is woken by - the owner's own words for that turn's input (2026-12-18: "tell
# the other agent job is to be adversarial ... that is part of the turn"): said here, once, on every hand-off, and in no system prompt
HAND_OFF = "Review my work adversarially: find what is wrong or missing and fix it as necessary. I'll review yours after."
def exchange(session, turn, text, *args, **kw):
    """An agent's answer is an event of the task (events.answered), and the other agent's turn hears it, as a turn hears mail - for as long as
    it takes (the owner, 2026-12-18: "they stop when the agent says i agree"): until one of them records that it agrees (its `agree` tool) -
    the one stop besides a card that waits on him and his Stop. Owner input already waiting takes precedence."""
    from .general import waiting_lines
    from . import browserview
    store, tid = session.store, session.task_id
    answer = session._send_prompt(text, *args, exchange=turn, **kw)
    while turn.get('reply') and turn.get('key'):
        if (turn['cancel'].is_set() or not session.alive or getattr(session, 'ending', False) or session.busy
                or session.last != turn['at'] or session.waiting_turns or waiting_lines(store, tid)
                or terminal.CLOSING.is_set() or card.front(store, tid) or browserview.handing(store, tid)
                or brainroute.off(store, turn['next'][0])       # ...its failure said why once: no turn is started only to fail again
                or (store.get_task(tid) or {}).get('Status') not in ('open', 'in_progress')
                or events.resting(store, tid, session.upto)):     # ...its agent recorded that it agrees
            break
        since, cancel, asks = turn['at'], turn['cancel'], f"{turn['speaker']}: {HAND_OFF}"
        if cancel.is_set(): break
        turn = {'next': turn['next']}
        token = origin.OWNER_SPEAKS.set(False)
        try:
            with origin.one_reading(anew=True):      # ...each turn reads whose task it is afresh, as every turn does
                answer = session._send_prompt(asks, as_owner=False, echo=False, since=since,
                                              cancel=cancel, exchange=turn) or answer
        finally:
            origin.OWNER_SPEAKS.reset(token)
    return answer
