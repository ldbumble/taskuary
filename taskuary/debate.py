"""Two ordinary agents share a task. Only one holds the task turn at a time."""
import json
from . import brainroute, card, chatlog, clipool, continuity, demo, origin, terminal, turnend

LIMIT = 6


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
        # One live CLI slot for the task. Resume only this participant's own conversation
        # within the exchange. After a restart the task's chat supplies the history.
        sessions = turn['sessions']
        if session.cli_sid:
            sessions[(session.pick, session.model)] = (session.cli_sid, session.frozen,
                continuity.context_key(store, session.pick, session.model))
        sid, frozen, key = sessions.get(tuple(target), ('', None, None))
        session.cli_sid, session.frozen = (sid, frozen) if key and key == continuity.context_key(store, *target) else ('', None)
        session.pick, session.model = target
        session.provider = next((o.get('label') or o['pick'] for o in options if o['pick'] == session.pick), session.pick)
        session._remember_session()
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


def exchange(session, turn, text, *args, **kw):
    """Only a filed answer can pass the floor. Owner input already waiting takes precedence."""
    from .general import waiting_lines
    from . import browserview
    store, tid = session.store, session.task_id
    completed = False
    answer = session._send_prompt(text, *args, exchange=turn, **kw)
    while turn.get('reply') and turn.get('key'):
        if (turn['cancel'].is_set() or not session.alive or getattr(session, 'ending', False) or session.busy
                or session.last != turn['at'] or session.waiting_turns or waiting_lines(store, tid)
                or terminal.CLOSING.is_set() or card.front(store, tid) or browserview.handing(store, tid)
                or brainroute.off(store, turn['next'][0])       # ...its failure said why once: no turn is started only to fail again
                or (store.get_task(tid) or {}).get('Status') not in ('open', 'in_progress')):
            break
        # Once the checklist is complete, allow one final response to the completed work.
        items = store.task_checklist(tid)
        done = bool(items) and all(i.get('done') for i in items)
        if completed and done: break
        completed = done
        if turn['number'] >= LIMIT:
            chatlog.update(store, tid, turn['key'], debatePaused=True)
            break
        # The answer is already on the left in the transcript. This wake is never an owner line.
        message = f"Message from {turn['speaker']} in this task\n" + terminal.fence(turn['reply'])
        since, cancel = turn['at'], turn['cancel']
        if cancel.is_set(): break
        turn = {'number': turn['number'] + 1, 'next': turn['next'], 'sessions': turn['sessions']}
        token = origin.OWNER_SPEAKS.set(False)
        try:
            with origin.one_reading(anew=True):      # ...each turn reads whose task it is afresh, as every turn does
                answer = session._send_prompt(message, as_owner=False, echo=False, since=since,
                                              cancel=cancel, exchange=turn) or answer
        finally:
            origin.OWNER_SPEAKS.reset(token)
    return answer
