"""METACHAT: one conversation over all his work (docs/design/r1-home.md, metachat-assistant.md) - what waits on him across every task, and what he says here.

What waits is each card that is his to move (card.his), read from the records: that read (snapshot) starts no turn, asks no model and marks nothing
read, so a decision is on his screen whether or not any AI answers."""
import collections, contextvars, json, re, threading, weakref
from datetime import datetime
from urllib.parse import quote

from loguru import logger

from . import card, chatlog, general, origin, taskstate, verdicts
from .store import INTERNAL_TASK_BASE, TQ_REF, task_ref

APPROVAL, QUESTION = 'approval', 'question'


def _epoch(v) -> float:
    "A stored time - a stamp, or epoch seconds - as seconds; 0 where none was kept."
    if isinstance(v, (int, float)): return float(v)
    try: return datetime.fromisoformat(str(v or '').replace('Z', '+00:00')).timestamp()
    except ValueError: return 0.


def _raised(store, c: dict, t: dict) -> float:
    "When card `c` of task `t` began to wait: its own time - a landing's is its proposal's, a stranger's Trust its task's."
    from . import landing
    if c['kind'] == card.LAND: return _epoch((landing.record(store, c['task']).get('proposal') or {}).get('at'))
    return _epoch(c.get('at') or (t.get('CreatedAt') if c['kind'] == card.TRUST else None))


def _decisions(store, t: dict) -> list:
    """What waits for him on task `t`: the card to press, and each he pressed that did not go (`state` failed). `id` is that card's own name for life (card's `key`): Show opens that card, never whatever
    stands first by then. `target` is the one question an answer is for (workerstate.ask_id)."""
    tid = t['TaskId']
    return [_decision(store, t, c) for c in card.his(store, tid)]
def _decision(store, t: dict, c: dict) -> dict:
    tid = t['TaskId']
    ask, rids, key, target = c['kind'] == card.ANSWER or card.asked(c.get('row')), [r for r in c['rids'] if isinstance(r, int)], c['key'], c.get('target')
    if ask and rids: target = f'rv{rids[0]}'
    return {'id': f'{tid}:{key}', 'tid': tid, 'ref': task_ref(tid), 'title': t.get('Title') or '', 'kind': QUESTION if ask else APPROVAL, 'sort': c['sort'], 'key': c['key'],
            'state': 'failed' if card.press_failed(c.get('row') or {}) else c['state'], 'what': c['what'], 'rids': rids, 'request': c.get('request'), 'target': target if ask else None,
            'coding': t.get('Kind') == 'coding', 'since': _raised(store, c, t)}


# ...READ AGAIN ONLY WHERE ITS TASK MOVED: what waits on a task is read from what its chat is, so it is kept under that chat's own write mark
# (store.CHAT_INPUTS: chatlog_task.Rev, one read for every task) and the status it stands beside, which moves with its live session and with a
# trust given elsewhere. A press under way is held in no table, and a stranger's hold rests on other tasks: each read every time
_KEPT = weakref.WeakKeyDictionary()      # store -> {tid: (its mark, its decisions)}
def decisions(store, tasks: dict, status: dict) -> list:
    "What waits for his press: what he has not pressed yet first, approvals before questions, each oldest first and by its id where two are as old."
    was, now, out = _KEPT.get(store) or {}, {}, []
    revs = {r['TaskId']: r['Rev'] for r in store._rows(f"SELECT TaskId, Rev FROM chatlog_task WHERE TaskId IN ({','.join(map(str, tasks))})")}
    loose = lambda ds: any(d['sort'] == 'trust' or any(verdicts.under_way(r) for r in d['rids']) for d in ds)
    for tid, t in tasks.items():
        mark = revs.get(tid), {k: v for k, v in (status.get(tid) or {}).items() if k != 'rev'}
        got = was[tid][1] if tid in was and was[tid][0] == mark and not loose(was[tid][1]) else _decisions(store, t)
        now[tid] = (mark, got)
        out += got
    _KEPT[store] = {tid: kept for tid, kept in now.items() if tid not in (card.UNREAD.get() or ())}
    return sorted(out, key=lambda d: (d['state'] != 'pending', d['kind'] == QUESTION, d['since'] or float('inf'), d['id']))


def _counts(rows) -> dict:
    "How many rows his inbox holds, a section at a time."
    from . import lanes
    n = collections.Counter(lanes.level_of(r) for r in rows)
    return {s['key']: {'word': s['word'], 'n': n[s['key']]} for s in lanes.SECTIONS if n[s['key']]}


def snapshot(store) -> dict:
    "What waits on him, his conversation here, and - for the one line over it - who is at work, how much is left in his inbox, and how much of it is his move (lanes.census, as every surface counts it)."
    from . import funnel, lanes
    from .readonce import once
    # ...the rail as every surface reads it: the last one built, kept from before a write, said one number here and another in the answer under it
    rail = funnel.pile(store, quiet=True, wait=False).get('items') or []
    card.UNREAD.set(set())
    with once():
        # ...the open tasks alone, however many he ever closed
        ids = [r['TaskId'] for r in store._rows("SELECT TaskId FROM task WHERE Status IN ('open','in_progress','waiting')")]
        tasks = {t['TaskId']: t for t in store.list_tasks(ids=ids)}
        status = taskstate.statuses(store, list(tasks.values()))
        waits = decisions(store, tasks, status); on = {d['tid'] for d in waits}
        return {'decisions': waits, 'working': [{'tid': i, 'ref': task_ref(i), 'title': tasks[i].get('Title') or ''} for i, st in sorted(status.items())
                                                if (st or {}).get('working') and i not in on and tasks[i].get('SourceRef') != general.DOCK_TAG],
                'inbox': _counts(rail), 'on_you': lanes.census(rail)['on_you'], 'talk': talk(store), 'busy': bool(_BUSY.get(store)), 'unread': bool(card.UNREAD.get())}


# WHAT HE SAYS HERE. One turn, read by the Assistant his desk has (concierge.say) in a conversation and a place of its own (railwalk.seat). Its model looks
# things up, shows them and offers whom his line is for (MAY), and has no road to anything else. Words for an agent are HIS LINE AS HE TYPED IT, to ONE task, by
# the road that task's own box takes (general.to_agent) - passed on, they open no closed task and settle nothing that waits there. Every line, and every one
# passed on, is a row of `operation` under the page's own name for it, written before anything is asked or sent: each goes once, and is never run again by itself
SEAT, LINE, PASSED = 'metachat', 'metachat.line', 'metachat.passed'
_BUSY, _TURN, _BOOT = weakref.WeakKeyDictionary(), threading.Lock(), general.new_line_id()
_AT = contextvars.ContextVar('metachat_line', default={})       # the line being read: its `id`, and whether he said it is for the Assistant alone (`ask`)


def _dock(store) -> int:
    from . import railwalk
    with railwalk.seated(SEAT): return general.dock_task(store)[0]['TaskId']
def _moved(store): store._poke('task-changed', task_id=_dock(store))
def _params(op) -> dict: return json.loads(op['ParamsJson'] or '{}')
def _keep(store, oid, target, tid, params, status='done'):
    if op := store.get_operation(oid): return store.update_operation(oid, {'TargetId': tid, 'ParamsJson': json.dumps({**_params(op), **params}), 'Status': status})
    store.add_operation({'OpId': oid, 'Kind': 'agent.line', 'TargetKind': target, 'TargetId': tid, 'ParamsJson': json.dumps(params), 'Actor': 'owner', 'Version': 1, 'Status': status})


def turn(store, lid: str, text: str, files=(), to: int = None, target: str = None, llm=None, ask: bool = False) -> dict:
    """His line, under the page's name for it (`lid`): the same name again is answered with what came of it, and does nothing. `to`: the task he addressed it
    to, in the box or in its own words (addressed), read by no model - `target` the one question it answers. `ask`: for the Assistant, and no agent is told.
    -> {'state': done | running | unfinished | failed (`why`), 'open': the page brought up for him, 'show': the task whose card is}."""
    from . import concierge, railwalk, say
    lid, text, files = str(lid or ''), str(text or '').strip(), list(files or ())
    if not re.fullmatch(r'[\w-]{1,60}', lid): raise ValueError('that line has no name')
    if not text and not files: raise ValueError('empty message')
    if op := store.get_operation(lid): return _same(store, op, text)
    if not ask and (to := to or addressed(text)): return tell(store, lid, int(to), text, files, target)
    with store.one_write():
        if op := store.get_operation(lid): return _same(store, op, text)
        _keep(store, lid, LINE, _dock(store), {'text': text, 'files': files, 'ask': ask, 'boot': _BOOT}, 'running')
    _BUSY[store] = _BUSY.get(store, 0) + 1
    at = _AT.set({'id': lid, 'ask': ask})
    try:
        with _TURN, railwalk.seated(SEAT):
            _moved(store)
            out = concierge.say(store, text or 'What is this?', llm=llm, images=files or None, line=lid)
        _keep(store, lid, LINE, _dock(store), {k: v for k, v in ((k, out.get(k)) for k in ('open', 'show')) if v})
    except Exception as e:
        logger.warning(f'metachat: a line was not answered - {e}')
        _keep(store, lid, LINE, _dock(store), {'why': say.plain(e) or 'It was not answered.'}, 'error')
    finally:
        _AT.reset(at); _BUSY[store] -= 1; _moved(store)
    return _became(store, store.get_operation(lid))


# ...a line not answered is sent again under one name, whichever tab he presses it in
def _again(lid: str) -> str: return f'{lid}-r'
def _same(store, op, text: str) -> dict:
    "A name asked about again - by the words it was given with, and no others: a draft changed in another tab since is another line."
    p = _params(op)
    if text != p.get('text', p.get('words')): raise general.Stale('Other words went by that name already. These are still here to send.')
    return _became(store, op)
def _became(store, op) -> dict:
    "What came of a line of his, off its own row: one a closed app left at work is `unfinished` - his to send again, for what it did by then is not known."
    p = _params(op)
    if op['TargetKind'] == LINE and op['Status'] != 'done' and store.get_operation(_again(op['OpId'])): return {'state': 'done'}
    state = {'error': 'failed', 'running': 'running' if p.get('boot') == _BOOT else 'unfinished'}.get(op['Status'], 'done')
    return {'state': state, **{k: p[k] for k in ('open', 'show', 'why') if p.get(k)}}


# WHO GETS HIS LINE. By itself it goes only where HE said: to the task he addressed, the one on the table he is answering, or his pick. A task the
# model chose is put to him - what it read may be a stranger's mail
def addressed(line: str) -> int | None:
    "The task a line is addressed to by its form - `tell TQ-12 ...`, `ask TQ-12 ...`, `@TQ-12 ...`, `TQ-12: ...` - naming no other: a number inside a sentence is none."
    m = re.match(r"\s*(?:(?:(?:tell|ask)\s+|@)TQ-?0*(\d+)\b(?!['’])|TQ-?0*(\d+)\s*:)", str(line or ''), re.I)
    to = m and int(m[1] or m[2])
    return to if to and {int(n) for n in TQ_REF.findall(line)} == {to} else None


# WHAT ITS MODEL MAY DO. A kind that is not here, a decision's verb as well, is his to press where its own button is: that thing is shown instead (gate)
READ, SHOW, OFFER = 'read', 'show', 'offer'
MAY = {**dict.fromkeys(('activity.list', 'agents.list', 'agents.now', 'app.find', 'app.health', 'approvals.list', 'asks.list', 'calendar.read', 'chat.history', 'connection.read',
                        'connections.list', 'deleted.list', 'docs.search', 'errors.list', 'knowledge.search', 'mailbox.read', 'memory.about', 'memory.list', 'message.read',
                        'missed.check', 'outputs.find', 'pipe.list', 'pipe.read', 'report.read', 'reports.list', 'repos.list', 'rules.list', 'sender.read', 'setting.read',
                        'settings.list', 'task.read', 'tasks.list', 'timeline.search', 'tools.describe', 'tools.list'), READ),
       # ...each opens the page its button is on, as at the desk (concierge.call_turn)
       **dict.fromkeys(('connection.create', 'deleted.restore', 'hub.comment', 'hub.publish', 'hub.vote', 'page.open', 'rule.change'), SHOW),
       **dict.fromkeys(('agent.tell', 'agent.answer', 'agent.continue', 'answer_agent'), OFFER)}
def reads(kind: str) -> bool: return MAY.get(kind) == READ
# ...new work is New, on its own tab, with his words in it
NEW = {'task.create_from_text': '', 'task.setup': '', 'setup': '', 'coding_agent': '', 'regular_agent': '', 'mine': 'task', 'report.create': 'report', 'meeting.new': 'meeting'}


def gate(store, kind: str, p: dict, typed: str, files=()) -> dict | None:
    "The one door of what its model asks for, a tool or a decision: None where the desk's own road shows it, else what he is answered with."
    if MAY.get(kind) == SHOW: return None
    on = _named(store, kind, p)
    if MAY.get(kind) == OFFER and on and on.get('tid') and not _AT.get().get('ask') and (store.get_task(on['tid']) or {}).get('Status') not in ('done', 'dropped'):
        return passed(store, int(on['tid']), typed, files)
    return _shown(store, kind, p, on, typed)


def _named(store, kind: str, p: dict) -> dict | None:
    "The item it names by its handle - or, for the next one, the row under his place in the walk, which stays where it is and is read by nobody."
    from . import concierge, funnel, lanes, railwalk
    if kind == 'next':
        rail = funnel.pile(store, quiet=True, wait=False).get('items') or []
        lvl = concierge.rail_section(p['section']) if p.get('section') else None
        key = next((r['key'] for r in rail if lanes.level_of(r) == lvl), None) if p.get('section') else railwalk.peek(store, rows=rail)['below']
    else:
        on = next((str(p[k]) for k in ('on', 'ref', 'target', 'id', 'mid') if p.get(k)), '')
        key = concierge._resolve_named(store, task_ref(int(on)) if on.isdigit() else on, None)
    return (funnel.next_item(store, key) or funnel.item_for_key(store, key)) if key and key != '?' else None


def _shown(store, kind: str, p: dict, on: dict | None, typed: str) -> dict:
    "The thing an act is about, where the act's own button is: its card here where one waits, else its task, message, report, setting or page."
    from . import appfacts, concierge, operations, settings_schema, words as places
    about, to, said = (operations.KINDS.get(kind) or ('',))[0], {}, ''
    if on and on.get('tid'):
        to = {'show': int(on['tid'])} if card.his(store, int(on['tid'])) else {'open': f"#task={int(on['tid'])}"}
        said = f"{'Here is' if 'show' in to else 'Opened'} {on.get('title') or task_ref(on['tid'])}."
    elif on and on.get('mid'): to, said = {'open': f"#msg={int(on['mid'])}"}, f"Opened {on.get('title') or 'the message'}."
    elif rep := appfacts.find_report(store, str(p.get('title') or ''), (on or {}).get('source_id') or p.get('source_id')) if about == 'source' or on and on.get('source_id') else None:
        href, said = concierge.report_page(store, rep['source_id'], kind, rep['title']); to = {'open': href}
    elif kind in NEW:
        tab = NEW[kind] or str(p.get('kind') or '').lower(); tab = concierge.NEW_TAB.get(tab, (tab if tab == 'meeting' else '',))[0]
        to, said = {'open': f"#new-task{f'&kind={tab}' if tab else ''}&text={quote(typed, safe='')}"}, 'Opened New with your words in it.'
    elif about == 'setting':
        rows, label = appfacts.settings(store), str(p.get('label') or '').strip().lower()
        r = next((x for x in rows if x['key'] == str(p.get('setting') or p.get('key') or '')), None) or next((x for x in rows if label and label in x['label'].lower()), None)
        to = {'open': settings_schema.href(r['key'], r.get('group') or '') if r else places.href('settings')}; said = f"Opened Settings{' at ' + r['label'] if r else ''}."
    elif about == 'connector':
        c = appfacts.find_connection(store, str(p.get('name') or ''), p.get('connector_id'))
        to, said = {'open': f"#connector={c['type'] if c else ''}"}, f"Opened {c['name'] if c else 'Connections'}."
    elif about in ('memory', 'person') or kind == 'remember': to, said = {'open': places.href('memory')}, 'Opened Memory.'
    elif kind == 'agents.stop': to, said = {'open': '#board'}, 'Opened the Board.'
    said = f'{said} Nothing was done.' if said and kind != 'next' else said or ('Nothing else is waiting.' if kind == 'next' else 'Nothing was done. Name the task, report or page and it comes up here.')
    concierge.record(store, _dock(store), 'assistant', said)
    return {'say': said, 'options': [], 'chips': [], 'decision': None, **to}


def passed(store, tid: int, words: str, files=()) -> dict:
    "The Assistant read his line as words for the agent on task `tid`: one press under it sends it there, or to another it could be for."
    named = [int(n) for n in TQ_REF.findall(words)]
    last = store._rows(f"SELECT TaskId FROM task WHERE Status IN ('open','in_progress','waiting') AND TaskId<{INTERNAL_TASK_BASE} "
                       'ORDER BY (SELECT MAX(At) FROM chatlog c WHERE c.TaskId=task.TaskId) DESC, TaskId DESC LIMIT 200')
    is_open = [t['TaskId'] for t in last]
    _keep(store, f"{_AT.get()['id']}.1", PASSED, None,
          {'words': words, 'files': list(files), 'among': list(dict.fromkeys([int(tid), *(n for n in named if n in is_open), *is_open]))[:5]}, 'proposed')
    return {'say': '', 'options': [], 'chips': [], 'decision': None}


def tell(store, oid: str, tid: int, words: str, files=(), target: str = None, claim: int = None) -> dict:
    """His words to task `tid`'s agent, once, and the record that they went in the one write - `claim`: the version of his pick they go on. Refused before anything
    was kept, a line from his box stays there; else its row keeps the words and why. -> as `turn`."""
    from . import concierge, say, workerstate as ws
    p = {'words': words, 'files': list(files), 'line': general.new_line_id(), 'target': target, 'why': ''}
    try:
        with store.one_write():
            if claim is not None and not store.claim_operation(oid, claim): return {}
            if claim is None:
                if op := store.get_operation(oid): return _same(store, op, words)
                concierge.record(store, _dock(store), 'user', words, files=files, line=oid)
            _keep(store, oid, PASSED, tid, p)
            out = general.to_agent(store, tid, words, 'owner', frm='owner', files=files or None, line_id=p['line'], wait=False, **({'target': target} if target else {'forward': True}))
            if target and not ws.accepted(out): raise general.Stale(out.get('why') or 'It was not taken.')
    except Exception as e:
        if claim is None and not store.get_operation(oid): raise
        if not isinstance(e, general.Stale): logger.warning(f'metachat: a line for task {tid} was not sent - {e}')
        _keep(store, oid, PASSED, tid, {**p, 'why': say.plain(e) or 'It was not sent.', 'among': _params(store.get_operation(oid)).get('among') or [tid]}, 'error')
    _moved(store)
    return _became(store, store.get_operation(oid))


def pick(store, oid: str, tid: int = None) -> bool:
    "His pick of whom a line is for - again where it was refused - or none (`tid` None): once, False where it no longer waits for one."
    op = store.get_operation(oid); p = _params(op) if op else {}
    if not op or op['TargetKind'] != PASSED: return False
    was = _receipt(store, op)
    if was['state'] not in ('pick', 'failed') or tid and int(tid) not in [a['tid'] for a in was.get('among') or ()]: return False
    # ...one that failed after it went (typed, and never sent) is his to send again as one refused at once is
    if op['Status'] == 'done': store._exec("UPDATE operation SET Status='error' WHERE OpId=? AND Status='done' AND ParamsJson=?", (oid, op['ParamsJson']))
    if tid: return bool(tell(store, oid, int(tid), p['words'], p.get('files') or (), p.get('target') if op['TargetId'] == int(tid) else None, claim=op['Version']))
    if not store.claim_operation(oid, op['Version']): return False
    _keep(store, oid, PASSED, None, {}, 'cancelled'); _moved(store)
    return True


def _receipt(store, op) -> dict:
    """What became of words he passed on, from their task's own record of that line. `state`: pick (`among`) | waiting (kept, or no agent is known to have it yet) | has |
    trust | failed (`why`, `among`: his to send again) | unsure (typed to a terminal that never said) | stopped (the turn that took them did not finish)."""
    from . import conversation, terminal, workerstate as ws
    p, tid = _params(op), op['TargetId']
    name = lambda i: {'tid': i, 'ref': task_ref(i), 'title': (store.get_task(i) or {}).get('Title') or ''}
    out, among = {'id': op['OpId'], 'line': op['OpId'].split('.')[0], 'words': p['words'], **(name(tid) if tid else {})}, lambda: [name(i) for i in p.get('among') or [tid]]
    if op['Status'] in ('proposed', 'error'):
        return {**out, 'state': 'pick' if op['Status'] == 'proposed' else 'failed', 'among': among(), **({'why': p['why']} if p.get('why') else {})}
    if op['Status'] == 'running': return {**out, 'state': 'unsure', 'why': 'Taskuary closed before it was known to have gone.'}
    r = chatlog.get(store, tid, p['line']) or {}
    if r.get('err'): return {**out, 'why': r['err'], **({'state': 'unsure'} if r.get('over') else {'state': 'failed', 'among': among()})}
    if not r: return {**out, 'state': 'trust' if origin.keeps_him(store, tid) else 'waiting'}
    # ...the turn that took it is the one whose hand-over names it (chatlog._heard). None does where it went into a turn at work or a call held at its card:
    # that hand-over is written down (conversation.hear), and a terminal's typing says itself when it is through
    ran = store._one("SELECT State FROM chatlog WHERE TaskId=? AND Kind='turn' AND Parent IS NULL AND (instr(Body, ?) OR Key LIKE ?) ORDER BY Id DESC LIMIT 1",
                     (tid, json.dumps(p['line']), f"t:{p['line']}:%"))
    if ran: return {**out, 'state': {'failed': 'stopped', 'stopped': 'stopped', 'starting': 'waiting'}.get(ran['State'], 'has')}
    return {**out, 'state': 'has' if conversation.heard(store, tid, 'line', [p['line']]) and not terminal.typing_into(ws._live(tid)) else 'waiting'}


SHOWN = 60
def talk(store) -> list:
    """His conversation here, oldest first: his lines - each by its own name, and what came of one not answered - each receipt under the line it is for, and the
    Assistant's words. A line that did not finish stays until he sends it again, however long ago he said it."""
    from . import concierge, railwalk
    with railwalk.seated(SEAT): dock = general.dock_of(store)
    if not dock: return []
    said = [c for c in concierge.history(store, dock['TaskId'])[-SHOWN:] if c['text'].strip() or c.get('files')]
    names = [n for c in said if c.get('line') for n in (c['line'], f"{c['line']}.1")]
    ops = {op['OpId']: op for op in store._rows(f"SELECT * FROM operation WHERE TargetKind=? AND Status IN ('running','error') OR OpId IN ({','.join('?' * len(names))})", (LINE, *names))}
    his = lambda op: {**{k: v for k, v in _became(store, op).items() if k in ('state', 'why')}, 'ask': bool(_params(op).get('ask'))}
    out = []
    for c in said:
        op = ops.pop(c.get('line'), None)
        out.append({'id': f"c{c['id']}", 'role': c['role'], 'text': c['text'], 'at': c['at'], **({'files': c['files']} if c.get('files') else {}),
                    **({'line': c['line']} if c.get('line') else {}), **(his(op) if op and op['TargetKind'] == LINE else {})})
        out += [{'role': 'receipt', 'at': o['CreatedAt'], **_receipt(store, o)} for o in (op, ops.pop(f"{c.get('line')}.1", None)) if o and o['TargetKind'] == PASSED and o['Status'] != 'cancelled']
    # ...a line its turn has not written yet, or left behind this window, is drawn off its own row, where it was said
    for op in ops.values():
        if op['TargetKind'] != LINE or (was := his(op))['state'] == 'done' or was['state'] == 'failed' and len(said) == SHOWN and _epoch(op['CreatedAt']) < _epoch(said[0]['at']): continue
        p = _params(op); r = {'id': op['OpId'], 'role': 'user', 'text': p['text'], 'files': p.get('files') or [], 'at': op['CreatedAt'], 'line': op['OpId'], **was}
        out.insert(next((i for i, x in enumerate(out) if _epoch(x['at']) > _epoch(r['at'])), len(out)), r)
    return out
