"""Triage got the SHAPE of the work wrong: one task holding two jobs, or two tasks holding
one. Both are the same class of mistake - the AI read the mail and drew the boundary in the
wrong place - and neither was fixable without deleting work and retyping it.

    split  - one task becomes two. The first half KEEPS the task: its ref, its session, its
             report, its history. The second half is a new task, and the messages you tick
             move with it.
    merge  - two tasks become one. The messages move, the ask is appended, and the folded
             task is dropped (never deleted) with a pointer at the survivor, so the trail of
             what triage did - and what you did about it - stays readable.

`ingest.split_message` is a different, narrower move: pull one MESSAGE out of a thread that
was routed onto the wrong task. This module splits by the ASK, inside a single message.
"""
import json, re
from .timewords import plural
from .routing import WEIGHTS, score_candidate
from .store import task_ref
from . import shipped

SPLIT_SYSTEM = shipped.prompt('reshape-split')

MAX_SUMMARY = 4000


def no_split(store, tid: int, why: str) -> dict:
    """No AI connector, or the AI fell over: the task as it stands and an EMPTY second job for the
    owner to name. Never claims a split and never guesses one - a word list used to pick "the
    ask-shaped lines" (please, also, fix, send...) and offered a greeting's neighbour as the second
    job (the owner, 2026-10-11: "everything should be ai"). The message list below it is the help."""
    t = store.get_task(tid) or {}
    return {'two': False, 'why': why, 'first': {'title': (t.get('Title') or '')[:200], 'summary': str(t.get('Summary') or '')[:MAX_SUMMARY]},
            'second': {'title': '', 'summary': ''}}


def propose_split(store, tid: int, llm=None) -> dict:
    """What are the two jobs in here? Nothing is created - this is the drawer's starting text,
    and the owner edits it before anything happens."""
    t = store.get_task(tid)
    if not t: raise ValueError(f'no task {tid}')
    msgs = store.list_messages(tid)
    out = {'ai': False, 'messages': [{'message_id': m['MessageId'], 'subject': m.get('Subject'),
                                      'from': m.get('FromName') or m.get('FromEmail'), 'sent_at': m.get('SentAt'),
                                      'preview': str(m.get('BodyText') or '')[:200]} for m in msgs],
           **no_split(store, tid, 'no AI brain is connected - name the second job yourself; the mail is listed below')}
    if not llm: return out
    try:
        todo = store.task_checklist(tid)
        user = json.dumps({'title': t.get('Title'), 'summary': str(t.get('Summary') or '')[:2000], 'kind': t.get('Kind'),
                           **({'checklist': [{'id': i['id'], 'text': i['text']} for i in todo]} if todo else {}),
                           'messages': [{'from': m.get('FromEmail'), 'subject': m.get('Subject'),
                                         'body': str(m.get('BodyText') or '')[:2500]} for m in msgs[:6]]})
        j = json.loads(re.sub(r'^```(json)?|```$', '', llm(SPLIT_SYSTEM, user, 700).strip(), flags=re.M))
        half = lambda k, d: {'title': str((j.get(k) or {}).get('title') or d)[:200],
                             'summary': str((j.get(k) or {}).get('summary') or '')[:MAX_SUMMARY]}
        # ...and the to-do items the model gave the second job: only ids the checklist has (B13)
        ids = {i['id'] for i in todo}
        items = [str(x) for x in ((j.get('second') or {}).get('items') or []) if str(x) in ids] if isinstance(j.get('second'), dict) else []
        return {**out, 'ai': True, 'two': bool(j.get('two')), 'why': str(j.get('why') or '')[:200],
                'first': half('first', t.get('Title') or ''), 'second': {**half('second', ''), 'items': list(dict.fromkeys(items))}}
    except Exception as e:
        return {**out, 'why': f'the AI could not read it ({str(e)[:60]}) - name the second job yourself'}


def split_task(store, tid: int, second: dict, first: dict = None, move_message_ids=None, actor: str = 'owner') -> int:
    """Break one task in two. `first` retitles the task in place (optional); `second` becomes a
    new one. Only messages you name move - the rest stay with the history they belong to - and the to-do items
    `second['items']` names (the proposal's, by id) move with it, ticked or not; the rest stay."""
    t = store.get_task(tid)
    if not t: raise ValueError(f'no task {tid}')
    title = str((second or {}).get('title') or '').strip()
    if not title: raise ValueError('the second job needs a title')
    if first and str(first.get('title') or '').strip():
        keep = {'Title': str(first['title']).strip()[:200]}
        if first.get('summary'): keep['Summary'] = str(first['summary'])[:MAX_SUMMARY]
        store.update_task(tid, keep, actor)
    # An agent is dispatched at a task, so a new task must not inherit one - but work the owner
    # kept for themselves splits into more work for themselves.
    own = t.get('Assignee') if not str(t.get('Assignee') or '').startswith('agent:') else None
    # A SourceRef is what a task IS - the issue it closes, the batch an arrival joins, the meeting Prepare finds again - so it stays here:
    # copied, the part broken out became the newest open batch of its input and its agent could close this task's issue (2026-11-18)
    new = store.create_task({'Title': title[:200], 'Summary': str((second or {}).get('summary') or '')[:MAX_SUMMARY],
                             'Kind': t.get('Kind') or 'general', 'Priority': t.get('Priority') or 'normal',
                             'Source': t.get('Source') or 'manual',
                             'Tags': t.get('Tags'), **({'Assignee': own} if own else {})}, actor)
    moved, going = move_part(store, tid, new, move_message_ids, (second or {}).get('items'), actor)
    said = [plural(len(moved), 'message')] * bool(moved) + [plural(len(going), 'to-do')] * bool(going)
    kind = 'agent' if actor == 'agent' else 'human'
    store.add_comment(tid, actor, kind,
                      f'Broke this in two: "{title[:120]}" is now {task_ref(new)}'
                      + (f' ({" and ".join(said)} moved with it).' if said else '.'))
    store.add_comment(new, actor, kind, f'Broken out of {task_ref(tid)} - triage filed two jobs as one.')
    store.audit('task', new, 'split_from_task', actor, detail={'from_task': tid, 'messages': moved, 'items': [i['id'] for i in going]})
    store.audit('task', tid, 'split_into_task', actor, detail={'new_task': new, 'title': title[:120]})
    return new


def bring(store, tid: int, mids, why: str, actor: str) -> list:
    """The messages of `mids` no task holds yet, made task `tid`'s own - each joined NOW, on its route (general.JOINED reads when from it: with
    none, a thread's replies stood above the mail they answer, by when they were stored). The ones placed."""
    put = [int(m) for m in mids if (x := store.get_message(int(m))) and not x.get('TaskId') and store.arrive(int(m), tid, 'routed')]
    for m in put: store.add_route(m, tid, 'attach', None, why, [], actor)
    return put


def move_part(store, tid: int, dst: int, message_ids, items, actor: str = 'owner', why: str = '') -> tuple:
    """(the messages moved, the to-dos moved) from `tid` to `dst`: only the messages named, and the to-dos by id - a break-out's part, to a
    new task (split_task) or to the open task that is already that work (proposals break_out, ingest.same_work)."""
    mine = {m['MessageId'] for m in store.list_messages(tid)}
    moved = [int(m) for m in (message_ids or []) if int(m) in mine]
    for mid in moved:
        store.arrive(mid, dst, 'routed', decided=True)
        store.add_route(mid, dst, 'split', None, why or f'{task_ref(tid)} was two jobs - this one is {task_ref(dst)}', [], actor)
    # THE TO-DOS GO WITH THEIR JOB (B13, the email walk 2026-10-29): a split left every box on the first task - the second job's
    # own to-do stayed under the first and the new task had none. The boxes keep their ids, ticks and notes
    want = {str(x) for x in (items or [])}
    todo = store.task_checklist(tid)
    going = [i for i in todo if i.get('id') in want]
    if going:
        store._write_checklist(tid, [i for i in todo if i.get('id') not in want], actor)
        have = store.task_checklist(dst); there = {i.get('id') for i in have}
        store._write_checklist(dst, [*have, *(i for i in going if i.get('id') not in there)], actor)
    return moved, going


def undo_split(store, tid: int, key: str) -> dict:
    """His Undo on the line a part its agent moved out left in task `tid`'s chat (proposals.unasked): what moved and is still there comes back, and
    the task made for it closes where nothing else is on it. Refused once either task has moved on - work there would be lost with it, and joining
    two tasks is Merge's. Once; the line says what came of it. {'ok': True} or {'ok': False, 'why': ...}."""
    from . import chatlog, concierge, general, ingest
    with store.one_write():
        x = chatlog.get(store, int(tid), str(key))
        if not x or x.get('kind') != 'note' or not x.get('split'): return {'ok': False, 'why': 'there is no move on this line'}
        if x.get('undone'): return {'ok': True, 'already': True}
        new, back, shut = int(x['split']), task_ref(tid), ('done', 'dropped')
        if not (t := store.get_task(new)): return {'ok': False, 'why': f'{task_ref(new)} is gone - nothing was moved'}
        if store.get_task(tid)['Status'] in shut: return {'ok': False, 'why': f'{back} is closed - reopen it first, then undo'}
        if t['Status'] in shut: return {'ok': False, 'why': f'{task_ref(new)} is closed already - nothing was moved'}
        if ingest.live_agent(store, new) or any(c['CommentId'] > int(x.get('since') or 0) for c in store.list_comments(new)):
            return {'ok': False, 'why': f'{task_ref(new)} has been worked on since - to join the two, merge it into {back}'}
        if store._one("SELECT ReviewId FROM review WHERE TaskId=? AND (Status='held' OR Status='pending' AND Kind<>'slot')", (new,)):
            return {'ok': False, 'why': f'{task_ref(new)} has an action or draft waiting - deal with it before undoing the split'}
        moved, going = move_part(store, new, tid, x.get('messages'), x.get('items'), 'owner', why=f'put back on {back} - your Undo')
        alone = not store.list_messages(new) and not store.task_checklist(new)
        if alone: concierge.close_task(store, new, 'owner', save=False, status='dropped', press=False)
        said = ' and '.join([plural(len(moved), 'message')] * bool(moved) + [plural(len(going), 'to-do')] * bool(going)) or 'nothing was left there to move'
        chatlog.update(store, int(tid), str(key), undone=True, text=f"Undone: {said}{' back from ' + task_ref(new) if moved or going else ''}" + (f', {task_ref(new)} closed' if alone else ''))
        store.audit('task', int(tid), 'split_undone', 'owner', detail={'task': new, 'messages': moved, 'items': [i['id'] for i in going], 'closed': alone})
    general.to_agent(store, tid, f"The owner undid moving part of {back} to {task_ref(new)}: it is {back}'s work again.", 'router', wake=False)
    return {'ok': True}


def _why(sig: dict) -> str:
    if sig['thread']: return 'same email thread'
    bits = (['same subject'] if sig['subject'] else []) + (['same sender'] if sig['sender'] else []) \
        + (['alike in meaning'] if sig['meaning'] else [])
    return ' + '.join(bits) or 'nothing obvious in common'


OPEN = ('open', 'in_progress', 'waiting')
OPEN_EDGE, MAX_CLOSED, MAX_FOUND = 0.05, 200, 20

def _snapshot(store, t: dict) -> dict:
    """A task as the router sees a candidate: its thread, senders and subjects. What it is ABOUT is read off its title and
    summary by embeddings (context.alike), so a task typed in by hand - all of its ask in Summary - still meets its duplicate."""
    ms = store.list_messages(t['TaskId'])
    return {'task_id': t['TaskId'], 'title': t.get('Title'),
            'subjects': [m['Subject'] for m in ms if m['Subject']],
            'senders': [m['FromEmail'] for m in ms if m['FromEmail']],
            'conversation_ids': [m['ConversationId'] for m in ms if m['ConversationId']]}


def _match(t: dict, q: str) -> bool:
    """The owner's search: a number is the task's ("1182", "TQ-1182"), anything else is words in its title, all of them."""
    n = re.fullmatch(r'(?:tq-?)?\s*0*(\d+)', q.strip().lower())
    if n: return t['TaskId'] == int(n.group(1))
    return all(w in str(t.get('Title') or '').lower() for w in q.lower().split())


def merge_candidates(store, tid: int, limit: int = 8, q: str = '') -> list:
    """Which task is this one a duplicate of? The router's own signals, run backwards - the same scoring that decided
    to open a second task in the first place. A CLOSED one too (the owner, 2026-10-26: "we can't merge this with other
    tasks only open tasks?"): the real original is often last week's task on the same thread, already done. One ranking,
    open ahead on a near-tie: a closed task on the same thread outranks an unrelated open one, but between two alike the
    live one is the likelier home. Dropped ones never - they are folded away already. Unasked, only the latest closed
    are scored (each is a read of its mail); `q` reaches any task by number or title words."""
    t = store.get_task(tid)
    if not t: raise ValueError(f'no task {tid}')
    mine = _snapshot(store, t)
    me = {'subject': mine['title'], 'from_email': next(iter(mine['senders']), None),
          'conversation_id': next(iter(mine['conversation_ids']), None)}
    pool = [o for o in store.list_tasks() if o['TaskId'] != tid and (o.get('Status') in OPEN or o.get('Status') == 'done')]
    if q.strip(): pool = sorted((o for o in pool if _match(o, q)), key=lambda o: -o['TaskId'])[:MAX_FOUND]
    else:
        shut = sorted((o for o in pool if o.get('Status') == 'done'), key=lambda o: str(o.get('ClosedAt') or o.get('UpdatedAt') or ''))
        pool = [o for o in pool if o.get('Status') in OPEN] + shut[-MAX_CLOSED:]
    # how alike in MEANING, off embeddings (textsim) - {} with no embedder, and the thread, the sender and the subject rank alone
    from .context import alike
    near = alike(store, f"{t.get('Title') or ''}\n{t.get('Summary') or ''}", pool)
    out = []
    for other in pool:
        s = _snapshot(store, other)
        sig = score_candidate(me, s, near.get(other['TaskId'], 0.0))
        score, closed = round(min(1.0, sum(WEIGHTS[k] * v for k, v in sig.items())), 4), other.get('Status') == 'done'
        out.append({'task_id': s['task_id'], 'ref': task_ref(s['task_id']), 'title': s['title'], 'closed': closed,
                    'score': score, 'why': _why(sig), '_rank': score - (OPEN_EDGE if closed else 0)})
    out.sort(key=lambda c: -c['_rank'])
    return [{k: v for k, v in c.items() if k != '_rank'} for c in out[:MAX_FOUND if q.strip() else limit]]


def merge_tasks(store, src: int, dst: int, actor: str = 'owner') -> dict:
    """Fold `src` into `dst`: the messages move, the ask is appended, and src is DROPPED with a
    pointer at dst. Dropped rather than deleted - what triage did, and what you did about it,
    is the part you want to be able to read later."""
    if src == dst: raise ValueError('a task cannot be folded into itself')
    a, b = store.get_task(src), store.get_task(dst)
    if not a: raise ValueError(f'no task {src}')
    if not b: raise ValueError(f'no task {dst}')
    if b.get('Status') == 'dropped': raise ValueError(f'{task_ref(dst)} was dropped - fold into the task it went to')
    if any(r['Status'] == 'running' for r in store.list_runs(src)):
        raise ValueError(f'{task_ref(src)} has an agent working on it - stop that session first')
    # FOLDED INTO A CLOSED TASK, IT REOPENS (the owner, 2026-10-26): it now carries mail that is owed an answer - the same rule
    # as a line on a closed thread (ingest._reopen, "a closed task reopens on what triage says is owed"), and the same reopen
    # as the page's button (task.reopen: open, an old Remind me cleared). Said on it, so its history reads why it came back.
    reopened = b.get('Status') == 'done'
    if reopened:
        store.update_task(dst, {'Status': 'open', 'RemindAt': ''}, actor)
        store.add_comment(dst, actor, 'human', f'Reopened - {task_ref(src)} was folded in, and its mail is still owed an answer.')
        store.audit('task', dst, 'reopen', actor, detail={'why': f'{task_ref(src)} folded in'})
    msgs = store.list_messages(src)
    for m in msgs:
        store.arrive(m['MessageId'], dst, 'routed', decided=True)
        store.add_route(m['MessageId'], dst, 'merge', None, f'folded {task_ref(src)} into {task_ref(dst)} - one job, two tasks', [], actor)
    ask = str(a.get('Summary') or '').strip()
    if ask and ask not in str(b.get('Summary') or ''):
        store.update_task(dst, {'Summary': f"{str(b.get('Summary') or '').strip()}\n\n--- folded in from "
                                           f"{task_ref(src)}: {a.get('Title')}\n{ask}"[:MAX_SUMMARY]}, actor)
    notes = [c for c in store.list_comments(src) if c['ActorType'] == 'human']
    store.add_comment(dst, actor, 'human',
                      f'Folded {task_ref(src)} in: "{str(a.get("Title") or "")[:120]}" - the same job, filed twice. '
                      f'{plural(len(msgs), "message")} moved over'
                      + (f'; {plural(len(notes), "note")} stayed on {task_ref(src)}.' if notes else '.'))
    store.add_comment(src, actor, 'human', f'Folded into {task_ref(dst)} - same job as that one. Nothing to do here.')
    # A's agent's result rides into B's agent as plain text (ingest.folded_in) - its drafts are dropped here, never left with a Send on
    # a dropped task: a held one too, which the drop's own sweep (pending only) leaves
    from . import ingest, verdicts
    result, drafts = agent_result(store, src)
    # ...every one still open on it (an empty draft, a card too) is superseded by the fold, never 'no reply' by the close below
    for r in store._rows("SELECT ReviewId FROM review WHERE TaskId=? AND Status IN ('pending','held')", (src,)):
        verdicts.settle(store, r['ReviewId'], 'superseded', None, actor, note=f'folded into {task_ref(dst)}')
    from . import concierge
    concierge.close_task(store, src, actor, save=False, status='dropped', press=False)       # the one close: an agent still on it stops with it
    store.audit('task', src, 'merged_into_task', actor, detail={'into': dst, 'messages': [m['MessageId'] for m in msgs]})
    store.audit('task', dst, 'merged_from_task', actor, detail={'from_task': src, 'messages': len(msgs)})
    told = ingest.folded_in(store, dst, src, str(a.get('Title') or ''), msgs, result, drafts, actor)
    return {'task_id': dst, 'ref': task_ref(dst), 'dropped': src, 'moved': len(msgs), 'reopened': reopened, 'agent_told': told}


def agent_result(store, tid) -> tuple[str, list]:
    """What the task's agent left, as plain text: its newest answer cut short, with where the task stands now - and the words of each unsent
    draft. Never its transcript."""
    from . import general, verdicts
    from .taskstate import said, standing
    last = next((c for c in reversed(store.list_comments(tid, internal=True)) if c.get('ActorType') == general.ASSISTANT_TYPE), None)
    st = standing(store, tid)                          # ...where it stands now: a press of his since is newer than those words
    result = ' '.join(x for x in [str((last or {}).get('Body') or '')[:1500], f'Now {said(st)}.' if last and st['waits_on'] in ('you', 'them') else ''] if x)
    drafts = [str((store.get_review(r['rid']) or {}).get('DraftText') or '') for r in verdicts.unsent(store, tid) if r['kind'] != 'action']
    return result.strip(), [d for d in drafts if d.strip()]
