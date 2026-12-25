"""SETUP ENDS ON REAL WORK (the owner, 2026-12-25, of "setup ends with one real task from your inbox already worked on, not just confetti": "I like the
number 2 and number 3"). Agents start by themselves on the mail setup reads, so by its last page one has often done something: this finds which task to
show there, and says what came of it. Read from what is already on file - no AI is asked, nothing is started, and nothing here can send."""
from . import card, chatlog, kinds, store as store_mod, taskstate
from .setup import inbound_channels

LOOK = 60                  # the newest tasks looked through for it: a first read brings in days of mail, and one of them is enough
# WHAT IS SHOWN FIRST: work that waits for his press, then work that is finished, an agent's question, one at work, one about to start - and only
# where there is none of these, a task held because its sender is new to him, which he alone can let start
ORDER = ('ready', 'done', 'asks', 'working', 'next', 'held')
SHOWN = ('ready', 'done', 'asks')              # an agent got somewhere on it: his to look at now
STEPS = 40                 # the newest steps sent of its turn: the page draws a few of them


def _where(alias: str = '') -> tuple:
    "A message that came in from a source of his, sorted - the SQL and its arguments."
    p, ch = f'{alias}.' if alias else '', inbound_channels()
    return (f"{p}Channel IN ({','.join('?' for _ in ch)}) AND IFNULL({p}Direction,'in')<>'out' "
            f"AND {p}Status NOT IN ('new','triaging','error','context','history','skipped','withdrawn')", ch)


def stands(store, t: dict, st: dict) -> str:
    "Where task `t` stands for setup's last page (ORDER) - '' for one with nothing to show there. `st`: its one status (taskstate.statuses)."
    k = (st or {}).get('state')
    if k == 'working': return k
    if k == 'queued': return '' if st['key'] == 'start_failed' or _refused(store, t['TaskId']) else 'next'
    if k == 'held': return k
    # ...an agent's own work only: a reply owed, or an invite's answer the calendar set up, is not something an agent did
    if k not in ('approve', 'blocked', 'agentdone') or st['key'] == 'owed' or not _turn(store, t['TaskId']): return ''
    if k == 'agentdone': return 'done'
    r = card.front_review(store, t['TaskId'])
    return 'ready' if r and not card.asked(r) else 'asks'


def _refused(store, tid: int) -> bool:
    "Its start was refused (ingest.not_started) and none is lined up: it is in his day with the reason, and nothing is about to start on it."
    from .ingest import NOT_STARTED
    return not store.get_dispatch(tid) and any(str(c.get('Body') or '').startswith(NOT_STARTED) for c in store.list_comments(tid))


def _turn(store, tid: int) -> dict | None:
    return next((x for x in reversed(chatlog.read(store, tid)['items']) if x['kind'] == 'turn'), None)


def pick(store, tid: int = None) -> tuple:
    """(the task, where it stands, how many others an agent got somewhere on) - (None, '', 0) with none. `tid`: the one the page shows now, kept while it
    still stands somewhere, so what he is reading is never swapped for another."""
    where, ch = _where('m')
    ts = store._rows(f"""SELECT * FROM task t WHERE t.Status<>'dropped' AND t.Kind IN ({','.join('?' for _ in (*kinds.AGENT, 'reply'))})
        AND EXISTS (SELECT 1 FROM message m WHERE m.TaskId=t.TaskId AND {where}) ORDER BY t.TaskId DESC LIMIT {LOOK}""", (*kinds.AGENT, 'reply', *ch))
    sts = taskstate.statuses(store, ts)
    at = {t['TaskId']: s for t in ts if (s := stands(store, t, sts.get(t['TaskId'])))}
    from .processing_order import priority_rank
    best = min((t for t in ts if t['TaskId'] in at), default=None,
               key=lambda t: (t['TaskId'] != tid or at[t['TaskId']] == 'held', ORDER.index(at[t['TaskId']]), priority_rank(t.get('Priority')), -t['TaskId']))
    if not best: return None, '', 0
    return best, at[best['TaskId']], sum(s in SHOWN and k != best['TaskId'] for k, s in at.items())


def read(store, tid: int = None) -> dict:
    """What setup's last page shows: {state, tid, ref, title, more, ask: {who, channel, at, words}, steps, said, card: {kind, to, what, text}} - or, with
    no task to show, {state: 'none', came, waiting, sorting, why}: what came in and was sorted, how much of it waits in his day, how much is still being
    sorted, and why no agent can start where none can."""
    t, state, more = pick(store, tid)
    if not t: return {'state': 'none', **_none(store)}
    tid, m = t['TaskId'], _ask(store, t['TaskId'])
    turn = _turn(store, tid) or {}
    steps = turn.get('steps') or []
    from .assistant import _gist
    out = {'state': state, 'tid': tid, 'ref': store_mod.task_ref(tid), 'title': t['Title'], 'more': more,
           'ask': {'who': m.get('FromName') or m.get('FromEmail') or '', 'channel': m.get('Channel') or '', 'at': m.get('SentAt') or m.get('CreatedAt'),
                   'words': _gist(m.get('BodyText'), 240)},
           'steps': [s for s in steps if s.get('k') == 'tool'][-STEPS:],
           'said': next((s['text'] for s in reversed(steps) if s.get('k') == 'said' and str(s.get('text') or '').strip()), '')}
    if state == 'ready': out['card'] = _card(store, card.front_review(store, tid))
    if state == 'asks': out['card'] = {'kind': 'question', 'what': next((c['what'] for c in card.waiting(store, tid) if c['what']), '')}
    return out


def _ask(store, tid: int) -> dict:
    "The newest message on the task that came in from somebody."
    where, ch = _where()
    return store._one(f'SELECT * FROM message WHERE TaskId=? AND {where} ORDER BY SentAt DESC, MessageId DESC LIMIT 1', (tid, *ch)) or {}


def _card(store, r: dict) -> dict:
    "The card that waits, as his last page names it: a letter by whom it goes to and its words, an act by what it does."
    from . import cardqueue
    if not r: return {}
    kind = 'act' if r.get('Kind') == 'action' else card.sort_of(r)
    return {'kind': kind, 'what': cardqueue.what(store, {'rids': [r['ReviewId']], 'rows': [r]}),
            **({'to': cardqueue.to_whom(store, r), 'text': str(r.get('FinalText') or r.get('DraftText') or '').strip()} if kind in ('reply', 'email') else {})}


def _none(store) -> dict:
    from . import firstrun, ingest
    where, ch = _where()
    n = store._one(f"""SELECT COUNT(*) AS came, COUNT(DISTINCT CASE WHEN (SELECT Status FROM task t WHERE t.TaskId=message.TaskId) NOT IN ('done','dropped')
        THEN TaskId END) AS waiting FROM message WHERE {where}""", ch) or {}
    return {'came': int(n.get('came') or 0), 'waiting': int(n.get('waiting') or 0), 'sorting': firstrun._sorting(store),
            'reading': not firstrun._read_once(store), 'why': firstrun.no_cli_here() or ingest.gate_why(store, 'general')}
