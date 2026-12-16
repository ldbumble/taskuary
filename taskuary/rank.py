"""Bulk processing - rank it, don't clear it.

A worker clears the mailbox: every task is worked in arrival order until the queue is empty.
An executive is cc'd on most of it, and what matters is how much each item deserves attention
RELATIVE to the others. So a connector can be switched from `clear` (today's behaviour) to
`rank`: its coding tasks stop racing for a session and instead enter one value-ordered queue.
The top K (K = auto_sessions, the same "agents at once" the floor shows) are worked; when one
finishes the highest-valued waiting task slides in; new arrivals re-rank the queue rather than
join its tail. Nothing is dropped - a low value waits, it does not vanish - and the owner can
pin a card to the top or push it back.

Value is two layers, and the split is the point:
  floor()  - deterministic, from what the funnel already knows (addressed to you or cc'd, how
             many people, whether a colleague has replied, urgency, who the author is on a code
             host). Runs on everything, costs nothing, and is never shown as a number: the card
             shows the WORDS it came from.
  rank()   - one small listwise call, and its order IS the rank. Ranking is cheap where
             classifying is not: forty subjects in one call, not forty calls. Debounced, and
             the floor is what answers when no brain is configured.

Two queues are ranked, by the same rule and by two functions:
  rank_pending() - the arrivals waiting to be TRIAGED. Only the head of it is judged, and a
                   slot opens as the owner settles one, so 300 pull requests cost a handful
                   of calls instead of 300. It reads the raw arrival: there is no task yet.
  rerank()       - the tasks waiting for an AGENT, ordered by the same rule.
"""
import json, re, threading, time
from datetime import datetime
from loguru import logger

from .store import task_ref
from .llm import json_of            # a fence anywhere, prose before it: how the gateway's models answer
from . import aiusage, kinds as task_kinds
from . import shipped

BASE = 0.5
HEAD = 40                 # how many of the queue the rerank call sees
RERANK_EVERY = 60         # seconds between rerank calls - arrivals in between ride on the floor
PIN, LATER = 1.0, 0.05    # what the owner's two buttons set
_TEAM = ('OWNER', 'MEMBER', 'COLLABORATOR')
_TYPES = {'email': ('outlook', 'gmail', 'imap')}   # channel -> the connector types behind it
HEAD_JUDGED = 4           # how many of the ranked pool are TRIAGED at once - the rest wait, in order
HEAD_RANGE = (1, 20)
RANK_BATCH = 40           # arrivals per listwise ranking call


def head_size(store, channel: str = None, default: int = None) -> int:
    """How many of THIS input's ranked arrivals are judged at once.

    It belongs to the connector, beside the switch that turned ranking on: a repo firehose and a
    mailbox are not the same appetite (the owner, 2026-09-18: "per connector input you can choose
    how many you want in each batch"). Clamped either way - a 0 would judge nothing and a 500 would
    spend the whole saving this exists to make. A batched input passes its own `default` (batch.cap): the shared
    setting is a mailbox's appetite, not how many pull requests go in one task."""
    lo, hi = HEAD_RANGE
    raw = None
    if channel:
        for c in _rank_connectors(store):
            if channel in _channels_of(c):
                raw = _cfg(c).get('bulk_head')
                break
    if raw in (None, '') and default is None:
        try: raw = store.get_setting('bulk_head')
        except AttributeError: raw = None
    default = HEAD_JUDGED if default is None else default
    try: n = int(str(raw if raw not in (None, '') else default).strip())
    except (TypeError, ValueError): return default
    return max(lo, min(hi, n))


def _cfg(c: dict) -> dict:
    try: return json.loads((c or {}).get('ConfigJson') or '{}')
    except ValueError: return {}


def _channels_of(c: dict) -> set:
    """The channels one connector's messages arrive on - 'email' for any mail connector, else its
    own type, which is what a message row carries."""
    t = c.get('Type')
    return ({ch for ch, types in _TYPES.items() if t in types} | {t}) - {None}


def _rank_connectors(store) -> list:
    """Every ACTIVE connector switched to rank - one read: the list carries each card's config (store._CONN_SAFE), and a second read
    of every card for it was two thirds of a rail build's queries."""
    return [c for c in store.list_connectors() if c.get('Active') and _cfg(c).get('bulk') == 'rank']


def build_rank_llm(store):
    """The ranking brain. Its OWN seam, because ranking is not triage: a small prompt over subjects,
    no soul, no learned doc, no notes, no images - see RANK_SYSTEM."""
    from .llm import build_llm
    return build_llm(store, job='rank')


def mode_for(store, msg_row: dict) -> str:
    """'clear' or 'rank' - the connector the message came through decides. Resolution mirrors
    ingest.source_rules: the message's own source row names its connector, else the channel's
    type-named connector."""
    if not msg_row: return 'clear'
    ch = msg_row.get('Channel')
    src = next((s for s in store.list_sources(active_only=False)
                if s.get('Channel') == ch and s.get('Address') == msg_row.get('SourceName')), None)
    # a channel is not a connector type: 'email' is outlook OR gmail OR imap, so without a source
    # row to name it, any active mail connector in rank mode ranks the mail
    cands = ([store.get_connector(src['ConnectorId'])] if src and src.get('ConnectorId')
             else [c for t in _TYPES.get(ch, (ch,)) for c in store.connectors_by_type(t)])
    for c in cands:
        try:
            if c and c.get('Active') and json.loads(c.get('ConfigJson') or '{}').get('bulk') == 'rank': return 'rank'
        except ValueError: continue
    return 'clear'


def any_rank(store) -> bool:
    """Is any connector in rank mode? Decides whether the Timeline shows the funnel at all."""
    for c in store.list_connectors():
        try:
            if c.get('Active') and json.loads((store.get_connector(c['ConnectorId']) or {}).get('ConfigJson') or '{}').get('bulk') == 'rank': return True
        except ValueError: continue
    return False


def floor(store, task: dict, msg_row: dict = None, mine=()) -> tuple:
    """(value in [0,1], why) from what is already on file. The words are the deliverable - the
    number only orders the pile."""
    from .ingest import others_on_thread
    from .triage import addressed_to_you
    v, why = BASE, []
    if (task or {}).get('Priority') == 'urgent': v += 0.4; why.append('urgent')   # an escalate-policy sender outranks any ordinary signal
    if (task or {}).get('Kind') == 'coding': v += 0.05
    m = msg_row or {}
    rec = json.loads(m.get('RecipientsJson') or 'null') or {}
    how = addressed_to_you({'source_name': m.get('SourceName'), 'to': rec.get('to'), 'cc': rec.get('cc')}, mine)
    n = len(rec.get('to') or []) + len(rec.get('cc') or [])
    if how == 'to': v += 0.2; why.append('to you')
    elif how == 'cc': v -= 0.15; why.append('cc')
    elif how == 'not named': v -= 0.1; why.append('via a group')
    if n > 8: v -= 0.1; why.append(f'{n} people')
    if m.get('ConversationId'):
        th = others_on_thread(store, {'conversation_id': m.get('ConversationId'), 'subject': m.get('Subject'),
                                      'from_email': m.get('FromEmail'), 'from_name': m.get('FromName'),
                                      'source_name': m.get('SourceName')}, mine)
        if th.get('others_replied'): v -= 0.2; why.append('colleague replied')
    if m.get('Channel') == 'github':
        from .batch import association
        assoc = association(m.get('BodyText'))
        if assoc in _TEAM: v += 0.15; why.append('team member')
        elif assoc == 'CONTRIBUTOR': v += 0.05; why.append('contributor')
        else: v -= 0.2; why.append('stranger')
        why.append('pull request' if 'pull request by' in str(m.get('BodyText') or '')[:40].lower() else 'issue')
    if not why: why.append('nothing special about it')
    return max(0.0, min(1.0, round(v, 3))), ' · '.join(why)


def aged(value: float, created_at: str) -> float:
    """A small boost per day waited so nothing starves at the bottom - capped, so it never
    outranks something that matters."""
    try: days = (datetime.now() - datetime.fromisoformat(str(created_at)[:19])).total_seconds() / 86400
    except ValueError: return value
    return min(1.0, value + min(0.1, 0.02 * max(0.0, days)))


RERANK_SYSTEM = shipped.prompt('rank-rerank')

_last = {'at': 0.0}
_lock = threading.Lock()


@aiusage.named('rank.rerank')
def rerank(store, force: bool = False) -> int:
    """One listwise call over the head of the ranked queue; the model's position is blended
    half-and-half with the floor. Returns how many rows were updated. Debounced - a burst of
    arrivals costs one call, not one each."""
    if not force and time.time() - _last['at'] < RERANK_EVERY: return 0
    if not _lock.acquire(blocking=False): return 0
    try:
        _last['at'] = time.time()
        qs = [q for q in store.queued_dispatches() if q.get('Value') is not None][:HEAD]
        if len(qs) < 2: return 0
        from .llm import build_llm
        llm = build_llm(store, job='rank')
        if not llm: return 0
        items = []
        for q in qs:
            t = store.get_task(q['TaskId']) or {}
            items.append(f"{task_ref(q['TaskId'])} | {str(t.get('Title') or '')[:90]} | signals: {q.get('Why') or ''} | "
                         f"{str(t.get('Summary') or '')[:160]}")
        out = llm(RERANK_SYSTEM, 'Items:\n' + '\n'.join(items), max_tokens=900)
        j = json_of(out)
        order = [str(o.get('ref') or '') for o in j.get('order') or []]
        whys = {str(o.get('ref') or ''): str(o.get('why') or '')[:60] for o in j.get('order') or []}
        n, k = 0, len(order)
        for q in qs:
            ref = task_ref(q['TaskId'])
            if ref not in order: continue
            model = 1 - order.index(ref) / max(1, k - 1) if k > 1 else 1.0
            base = float(q.get('Floor') if q.get('Floor') is not None else q['Value'])
            # the model's position IS the value. Blending half the floor into it let a handful of
            # deterministic signals outvote the judgement they were only ever standing in for.
            store.set_dispatch_value(q['TaskId'], round(model, 3),
                                     (q.get('Why') or '').split(' → ')[0] + (f" → {whys[ref]}" if whys.get(ref) else ''), floor_=base)
            n += 1
        return n
    except Exception as e:
        logger.debug(f'rerank skipped: {e}'); return 0
    finally:
        _lock.release()


RANK_SYSTEM = shipped.prompt('rank')
EXCERPT = 400           # characters of each arrival's own text the ranking call reads: a subject alone cannot say what it is
SUSPECT = 0.02          # where an arrival judged dangerous ranks: below everything, even what the owner put off (LATER)


def _arrival_line(r: dict) -> str:
    """What the ranking call is given about one arrival. There is no task yet, so no Title and no
    Summary exist - only the header the message came in with."""
    who = r.get('FromName') or r.get('FromEmail') or ''
    bits = [f"m{r['MessageId']}", str(r.get('Subject') or '(no subject)')[:110], f"{str(who)[:100]} \u00b7 {r.get('Channel') or ''}"]
    if r.get('Channel') == 'github':
        from .batch import association
        bits.append(f"author: {association(r.get('BodyText')).lower()}")
    body = ' '.join(str(r.get('BodyText') or '').split())[:EXCERPT]
    if body: bits.append(f'text: {body}')
    return ' | '.join(bits)


def rank_pending(store, force: bool = False, arrivals=None) -> int:
    """Rank what is waiting to be JUDGED, before any of it is. One listwise call over the batch -
    forty subjects in one call, never forty calls - and the floor when there is no brain to ask.

    This is the whole point of bulk mode: triage is the expensive step, so it must be spent on the
    items that deserve it, which means something has to order them first, cheaply."""
    from . import batch
    cooling = not force and time.time() - _last['at'] < RERANK_EVERY
    # New tracker items skip ordinary triage, even beyond the first page. Comments
    # on existing tasks still go through triage and need no separate screening call.
    def skips_triage(r):
        return batch.batches(r.get('Channel')) and not store.task_for_conversation(r.get('ConversationId'))

    incoming = [r for r in arrivals or () if r.get('RankValue') is None and skips_triage(r)]
    if cooling and not incoming: return 0
    # An unrelated dispatch rerank may be running. New tracker rows are admitted
    # immediately after this call, so skipping a busy lock would lose their check.
    if not _lock.acquire(blocking=bool(incoming)): return 0
    try:
        rows = []
        if not cooling:
            _last['at'] = time.time()
            rows = [r for r in store.pending_triage(RANK_BATCH) if mode_for(store, r) == 'rank']
        seen = {r['MessageId'] for r in rows}
        rows.extend(r for r in incoming if r['MessageId'] not in seen)
        if not rows: return 0
        from .ingest import owner_addresses
        mine = owner_addresses(store)
        # the floor first, so a cold start (or an install with no AI) still has a sane order - for a row with NO rank yet: a pass
        # with no brain floored every row, and the order an earlier call gave fell back to arrival
        for r in rows:
            if r.get('RankValue') is not None: continue
            v, why = floor(store, {}, r, mine)
            store.set_message_rank(r['MessageId'], v, why, 'rank')
        llm = build_rank_llm(store)
        if not llm: return len(rows)
        # A BATCHED input is ranked on its own: a batch is one repository's best, so a value is only ever compared with
        # its own repository's (batch.py). Everything else shares one pool, as before.
        pools = {}
        for r in rows:
            pools.setdefault((r.get('Channel'), r.get('SourceName')) if batch.batches(r.get('Channel')) else None, []).append(r)
        for pool in pools.values():
            # Each new tracker item needs the excerpt check, even alone.
            for i in range(0, len(pool), RANK_BATCH):
                group = pool[i:i + RANK_BATCH]
                if len(group) >= 2 or skips_triage(group[0]): _order(store, llm, group)
        return len(rows)
    finally:
        _lock.release()


def _order(store, llm, rows: list):
    """One listwise call over these arrivals; its order IS their rank."""
    try:
        out = llm(RANK_SYSTEM, 'Arrivals:\n' + '\n'.join(_arrival_line(r) for r in rows), max_tokens=max(900, 36 * len(rows)))
        j = json_of(out)
        order = [str(o.get('ref') or '') for o in j.get('order') or []]
        whys = {str(o.get('ref') or ''): str(o.get('why') or '')[:60] for o in j.get('order') or []}
        bad = {str(o.get('ref') or ''): ' '.join(str(o.get('danger') or '').split())[:160] for o in j.get('order') or []
               if isinstance(o, dict) and str(o.get('danger') or '').strip().lower() not in ('', 'null', 'none')}
        checked = {o.get('ref') for o in j.get('order') or [] if isinstance(o, dict) and 'danger' in o and o['danger'] is None}
        clean = [x for x in order if x not in bad]     # a dangerous one is not a place in the order: it goes below all of it
        k = len(clean)
        for r in rows:
            ref = f"m{r['MessageId']}"
            if ref not in order: continue
            store.set_message_danger(r['MessageId'], bad.get(ref), 'agent')     # ranking reads only text that steers the agent
            if ref in checked:
                store.note_message_meta(r['MessageId'], rank_danger_read=True)
            # judged dangerous: last, with the warning as its reason - a warning, not a gate (the owner, 2026-10-15)
            if ref in bad: store.set_message_rank(r['MessageId'], SUSPECT, f'judged dangerous - {bad[ref]}'[:200], 'rank'); continue
            # the MODEL's position IS the rank here. The floor is the fallback, not half of it:
            # what deserves attention is a judgement, and a handful of deterministic signals
            # cannot make it (the owner, 2026-09-18: "rank has to be ai").
            store.set_message_rank(r['MessageId'], round(1 - clean.index(ref) / max(1, k - 1), 3) if k > 1 else 1.0,
                                   whys.get(ref) or (store.get_message(r['MessageId']) or {}).get('RankWhy') or '', 'rank')
    except Exception as e:
        logger.debug(f'the ranking call did not answer, the floor stands: {e}')


def waiting(store) -> dict:
    """What is ranked and still waiting to be judged - the rail's "296 up next". A count and the
    subjects, straight off the arrivals: looking at them costs no model call."""
    rows = [r for r in store.pending_triage(500, ranked=True) if mode_for(store, r) == 'rank']
    return {'count': len(rows),
            'items': [{'mid': r['MessageId'], 'subject': r.get('Subject') or '(no subject)',
                       'who': r.get('FromName') or r.get('FromEmail') or '', 'channel': r.get('Channel') or '',
                       'value': r.get('RankValue'), 'why': r.get('RankWhy') or '', 'when': r.get('SentAt')}
                      for r in rows]}


def rank_channels(store) -> set:
    """The channels whose connector is in rank mode - worked out once, so marking a rail of sixty
    rows does not resolve the same connector sixty times."""
    out = set()
    for c in _rank_connectors(store): out |= _channels_of(c)
    return {c for c in out if c}


def more_markers(store, rows: list) -> list:
    """Which rows wear a "250 more" pill, and what each says. Empty when there is nothing to say.

    One per ranked INPUT, because each has its own queue and its own batch size - and each hangs off
    that input's LAST row on screen, which is where reading stopped. (The fyi pill sits under a whole
    band, which is a different fact about a different thing.)

    Empty for an owner who ranks nothing, which is most of them: no rank-mode connector, no waiting
    arrivals, or no ranked row drawn means no pill anywhere.
    """
    if not rows: return []
    chans = rank_channels(store)
    if not chans: return []
    counts = {}
    for w in waiting(store)['items']:
        ch = str(w.get('channel') or '')
        counts[ch] = counts.get(ch, 0) + 1
    # ...on the LAST ONE THAT MADE IT: the lowest-ranked of the head that was judged, wherever its row sits - the queue
    # carries on after it (the owner, 2026-09-28: "on the fourth and final one that made it"). It had hung off whichever
    # row of the input came last on the rail, which put it in Agents working under an unrelated task. With no head row
    # on screen, the input's last row is where reading stopped.
    out = []
    for ch in sorted(chans):
        if not counts.get(ch): continue
        head = store.ranked_head(ch)
        last = head[-1] if head else None
        row = next((r for r in rows if last and ((r or {}).get('tid') == last['TaskId'] or (r or {}).get('mid') == last['MessageId'])), None)
        row = row or next((r for r in reversed(rows) if str((r or {}).get('channel') or '') == ch), None)
        if row: out.append({'key': row.get('key'), 'channel': ch, 'count': counts[ch]})
    return out


def rank_numbers(store, rows: list) -> dict:
    """{row key: its place in its input's batch} - the circled 1, 2, 3, 4 a ranked row wears on the rail, in the order
    the batch let them in (the owner, 2026-09-28: "if they are processed in bulk we should write numbers on it like
    circle 1 rank"). Empty on an install that ranks nothing."""
    from . import batch
    out = {}
    # a batched input's order is its batch's own (batch_item.Place), on the task page - one row, nothing to number
    for ch in rank_channels(store) - batch.CHANNELS:
        for n, h in enumerate(store.ranked_head(ch), 1):
            row = next((r for r in rows if (r or {}).get('tid') == h['TaskId'] or (r or {}).get('mid') == h['MessageId']), None)
            if row: out[row['key']] = n
    return out


def top_up(store, n: int = 1) -> int:
    """A slot opened - judge the next most valuable arrivals. Every settling verb opens one, `later`
    included: it holds the ITEM, it does not hold the queue behind it (the owner, 2026-09-18)."""
    from . import ingest
    from .llm import build_llm
    # ...WITH the brain. This drained with none, and triage without a model can only say "awaiting AI triage": each
    # arrival a settle let in was marked failed, freed its place again, and the next one followed it down (the owner,
    # 2026-09-28: four waiting pull requests all read "triage failed"). No brain, the place stays open for the next one.
    try: llm = build_llm(store, job='rank')
    except Exception: llm = None
    if llm is None: return 0
    return ingest.drain(store, llm=llm, limit=max(0, int(n)), wait=False)


def enqueue(store, tid: int, agent: str) -> dict:
    """Put a task into the ranked queue with its floor value. The caller drains afterwards."""
    from .ingest import owner_addresses
    t = store.get_task(tid) or {}
    msgs = store.list_messages(tid)
    v, why = floor(store, t, msgs[0] if msgs else None, owner_addresses(store))
    store.enqueue_dispatch(tid, None, agent, 'ranked with the rest of the queue', value=v, why=why)
    store.add_comment(tid, 'router', 'agent', f'Ranked: {why}. It starts when it is the most valuable thing waiting and a slot is free.')
    return {'value': v, 'why': why}


def funnel(store) -> dict:
    """What the Timeline's funnel bar shows: who is being worked, what waits and in what order."""
    from . import terminal as term
    from .ingest import auto_sessions
    working = [{'tid': t['taskId'], 'ref': task_ref(t['taskId']), 'agent': task_kinds.shown(t), 'idle': t.get('idle'),
                'title': (store.get_task(t['taskId']) or {}).get('Title') or ''}
               for t in term.live_sessions() if t.get('taskId')]
    seen = {w['tid'] for w in working}
    for r in store.running_runs():
        if r.get('TaskId') and r['TaskId'] not in seen:
            working.append({'tid': r['TaskId'], 'ref': task_ref(r['TaskId']), 'agent': r.get('AgentName'), 'idle': 0,
                            'title': (store.get_task(r['TaskId']) or {}).get('Title') or ''})
    queued = []
    for q in store.queued_dispatches():
        t = store.get_task(q['TaskId']) or {}
        if t.get('Status') not in ('open', 'in_progress'): continue
        queued.append({'tid': q['TaskId'], 'ref': task_ref(q['TaskId']), 'title': t.get('Title') or '',
                       'value': q.get('Value'), 'why': q.get('Why') or q.get('Reason') or '',
                       'behind': task_ref(q['BehindTaskId']) if q.get('BehindTaskId') else None, 'since': q.get('CreatedAt')})
    return {'mode': 'rank' if any_rank(store) else 'clear', 'width': auto_sessions(store), 'working': working, 'queued': queued}
