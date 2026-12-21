"""What happened while you were away, and what was learned this week - two lines under the opening screen's tiles.

The tiles say what WAITS on you; nothing said what already happened without you - the mail that was read and filed, the
reports that ran, the agents that finished - so a quiet morning looked like nothing had been done (the row-bot comparison,
2026-10-07: their Overview's "Since yesterday evening" and "Learned this week"). Counted straight from the store: no model,
so the opening screen never waits on one.
"""
from datetime import datetime, timedelta


def _start(store, now: datetime) -> tuple:
    """(start, word) - welcome.away_window, the one "while you were away" every reader shares. A fixed six-last-evening window
    called a first install's backfill "since last night" and a week away "last night" too (B5, 2026-10-11)."""
    from .welcome import away_window
    return away_window(store, now)


def _clock(d: datetime) -> str: return f"{d.strftime('%a')} {d.hour % 12 or 12}:{d.minute:02d} {'AM' if d.hour < 12 else 'PM'}"


def _n(store, q, p): return int((store._one(q, p) or {}).get('n') or 0)


# AN AGENT FINISHED WHEN ITS TURN ENDED AND NOTHING CAME AFTER (the owner, 2026-12-12: the agent's last words are its answer): a session
# whose newest event - notes aside - is its turn's end (or an older run's own `finished`), his own work only. Nothing waits on him then:
# a question or a card is recorded after the turn's end. It was an agent's `--done`, which is gone.
def _finished(since: str) -> tuple:
    from .general import DOCK_TAG
    from .store import INTERNAL_TASK_BASE
    from .workerstate import NOTES
    return ("SELECT w.TaskId, w.Sid, w.CreatedAt at FROM worker_event w JOIN task t ON t.TaskId=w.TaskId WHERE w.Kind IN ('turn_end','finished') "
            f"AND w.CreatedAt>=? AND w.TaskId<? AND IFNULL(t.SourceRef,'')!=? AND w.Id=(SELECT MAX(Id) FROM worker_event x WHERE x.TaskId=w.TaskId "
            f"AND x.Sid=w.Sid AND x.Kind NOT IN ({','.join('?' * len(NOTES))}))", (since, INTERNAL_TASK_BASE, DOCK_TAG, *NOTES))


from .timewords import plural as _plural


def _counts(store, start):
    from .welcome import came_in
    since = start.strftime('%Y-%m-%d %H:%M:%S')
    mail = came_in(store, start)
    reports = _n(store, "SELECT COUNT(*) n FROM message WHERE CreatedAt>=? AND Channel='report'", (since,))
    # the owner's work only: New chat retires the hidden guide conversation, and that read "1 task closed" on a quiet morning (B16)
    from .general import DOCK_TAG
    from .store import INTERNAL_TASK_BASE
    closed = _n(store, "SELECT COUNT(*) n FROM task WHERE ClosedAt>=? AND Status='done' AND TaskId<? AND IFNULL(SourceRef,'')!=?",
                (since, INTERNAL_TASK_BASE, DOCK_TAG))
    return mail, reports, closed


def live(store, now=None):
    """The home screen uses the dashboard's billing rules and only today's route rows."""
    from . import aiusage, welcome
    now = now or datetime.now()
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    mail, reports, closed = _counts(store, start)
    costs, equivalent, memo = {}, {}, {}
    # Group by both IDs so historical substitutions remain visible. Unpriced rows still have tokens.
    models = {}
    activity, hipaa = {}, {}
    hourly = [0] * 24
    unknown, plan_unknown, estimated = 0, 0, False
    for r in store.brain_routes_since(start.isoformat(sep=' '), limit=-1):
        if r.get('Pick') == 'demo' and r.get('TokensIn') is None: continue
        amount, billing = aiusage.cost(store, r, memo)
        # Provider-reported amounts (including zero) win. Only unbilled plan rows
        # receive an equivalent, so a metered API behind cli:card-* is counted once.
        basis = aiusage.usage_basis(store, r, billing, memo)
        who = aiusage.who(r.get('Job'), r.get('Caller'))
        tokens = aiusage.total_tokens(r) or 0
        if tokens:
            breakdown = activity.setdefault(basis, {})
            breakdown[who] = breakdown.get(who, 0) + tokens
        hour = str(r.get('At') or '')[11:13]
        if hour.isdigit() and int(hour) < 24:
            hourly[int(hour)] += tokens
        asked = (r.get('Model') or '').split('@')[0]
        ran = r.get('Ran') or ''
        # An inferred route and an explicit selection of the same model share a line.
        requested = asked if asked != ran else ''
        key = (basis, requested, ran)
        group = models.setdefault(key, dict(basis=basis, requested=requested, model=ran, input=0, output=0,
                                            cached=0, writes=0, missing=0, unpriced=0, amount=0))
        for field, col in [('input', 'TokensIn'), ('output', 'TokensOut'), ('cached', 'Cached'), ('writes', 'CacheWrite')]:
            group[field] += r.get(col) or 0
        if r.get('TokensIn') is None and r.get('TokensOut') is None: group['missing'] += 1
        if billing == 'local': continue
        if basis == 'hipaa':
            # Only the gateway knows the organisation's rate.
            if billing != 'reported': continue
            bucket = hipaa
        elif billing == 'plan':
            amount, _ = aiusage.list_cost(r)
            if amount is None:
                group['unpriced'] += 1
                plan_unknown += 1
                continue
            bucket = equivalent
        else:
            if amount is None:
                group['unpriced'] += 1
                unknown += 1
                continue
            estimated |= billing == 'priced'
            bucket = costs
        group['amount'] = round(group['amount'] + amount, 6)
        bucket[who] = round(bucket.get(who, 0) + amount, 6)
    return {'reading': welcome.mail_reading(), 'mail': mail, 'reports': reports, 'closed': closed,
            'spend': costs, 'hipaa_reported': hipaa, 'estimated': estimated, 'unknown': unknown,
            'plan_equivalent': equivalent, 'plan_unknown': plan_unknown, 'usage_models': sorted(models.values(), key=lambda m: -m['amount']),
            'tokens_by_activity': activity, 'tokens_by_start_hour': hourly}


def overnight(store, now: datetime = None) -> dict:
    """{line, heading, mail, reports, closed, sessions} since the owner was last here. line is '' when nothing happened. Mail is
    counted the way the greeting counts it (welcome.came_in: by when it was SENT, history and context left out), so the
    opening screen and the greeting say one number."""
    now = now or datetime.now()
    start, word = _start(store, now)
    since = start.strftime('%Y-%m-%d %H:%M:%S')
    mail, reports, closed = _counts(store, start)
    # FINISHED IS THE RUN'S OWN RECORD (_finished), never a transcript row: one is filed the moment a hook names the CLI's session id,
    # and again when a close kills the pane - so sessions the window's X cut off read "finished" (B3, 2026-10-11). The ones whose run
    # ended any other way before a turn of theirs ended are said apart.
    q, p = _finished(since)
    sessions = _n(store, f"SELECT COUNT(*) n FROM ({q})", p)
    cut = _n(store, "SELECT COUNT(DISTINCT TaskId || ':' || Sid) n FROM worker_event w WHERE Kind IN ('disconnected','failed','stopped') "
                    "AND CreatedAt>=? AND NOT EXISTS (SELECT 1 FROM worker_event f WHERE f.TaskId=w.TaskId AND f.Sid=w.Sid "
                    "AND f.Kind IN ('finished','turn_end'))", (since,))
    parts = [p for n, p in ((mail, _plural(mail, 'message') + ' read'), (reports, _plural(reports, 'report') + ' ran'),
                            (sessions, _plural(sessions, 'agent') + ' finished'), (cut, (f'{cut}' if sessions else _plural(cut, 'agent')) + ' stopped before finishing'),
                            (closed, _plural(closed, 'task') + ' closed')) if n]
    return {'line': (f'{word}: ' + ', '.join(parts) + '.') if parts else '', 'heading': word if word.startswith('Since') else f'{word} · since {_clock(start)}',
            'mail': mail, 'reports': reports, 'closed': closed, 'sessions': sessions, 'stopped': cut}


def learned(store, now: datetime = None) -> dict:
    """{line, n, latest} - the lines that went INTO USE in the last seven days and are in use still: what he said, and what he confirmed
    of what was learned (memory.week) - never a guess still waiting on his word (the Advisor and memory design, 2026-10-23: "This week:
    N now in use")."""
    from .memory import week
    rows = week(store, now)
    n = len(rows)
    return {'line': f'This week: {n} now in use' if n else '', 'n': n, 'latest': rows[-1]['Text'] if rows else ''}


CARDS = 3


def cards(store, now: datetime = None) -> list:
    """What CHANGED while you were away, as up to three cards above what waits (the owner picked "A +", 2026-10-08): agents that
    finished, then the reports that ran with something in them. Each names the row it opens."""
    from .store import task_ref
    since = _start(store, now or datetime.now())[0].strftime('%Y-%m-%d %H:%M:%S')
    out = []
    q, p = _finished(since)
    for r in store._rows(f"SELECT TaskId, MAX(at) at FROM ({q}) GROUP BY TaskId ORDER BY at DESC LIMIT 2", p):
        t = store.get_task(int(r['TaskId'])) or {}
        if t: out.append({'kind': 'agent', 'label': f"Agent finished · {task_ref(t['TaskId'])}", 'text': t.get('Title') or '',
                          'key': f"task:{t['TaskId']}", 'at': r['at']})
    # a report that SAID something - one with a row to open; the digest is not a card, it is the line under them
    for r in store._rows("SELECT SourceId, MAX(RunId) rid FROM report_run WHERE At>=? AND MessageId IS NOT NULL AND IFNULL(Type,'')!='digest' "
                         "GROUP BY SourceId ORDER BY rid DESC", (since,)):
        if len(out) >= CARDS: break
        run = store.get_report_run(int(r['rid'])) or {}
        title, subj = run.get('title') or 'Report', str(run.get('subject') or '')
        said = subj.split(' — ', 1)[1] if ' — ' in subj else subj.split(' - ', 1)[1] if subj.startswith(f'{title} - ') else subj
        # a subject that is only a heading ("Errors:") says nothing on a card - its first real line does
        if not said.strip() or said.rstrip().endswith(':'):
            said = next((l.strip().lstrip('-•* ').strip() for l in str(run.get('summary') or '').splitlines()
                         if l.strip() and not l.strip().endswith(':')), said)
        out.append({'kind': 'report', 'label': f"{'Report failed' if run.get('failed') else 'Report ran'} · {str(run.get('at') or '')[11:16]}",
                    'text': f"{title}: {said}" if said and said != title else title, 'key': f"report:{run['messageId']}", 'at': run.get('at')})
    # what was LEARNED is not a card: it lost its slot to agents and reports on any busy morning (the owner, 2026-10-08: "did you remove
    # the memory section?") - it is its own line on the opening card, always (summary's `learned`)
    return out[:CARDS]


def digest(store) -> dict:
    """The newest Morning digest, whole, and when it was written - shown folded on the opening screen, opened in place; `source_id`
    is what "Write a fresh one" reruns (reports.run_one through /api/reports/{sid}/rerun)."""
    import json
    from . import reports, welcome
    cfg_of = lambda r: (lambda t: json.loads(t) if t else {})(r.get('ConfigJson') or '')
    src = next((r for r in store._rows("SELECT SourceId, ConfigJson, LastPolledAt FROM source WHERE Channel='report' AND Active=1")
                if (lambda c: c.get('type') == 'digest' or 'digest' in {x.get('type') for x in c.get('sources') or []})(cfg_of(r))), None)
    if not src: return {}
    run = next((r for r in store.report_runs(src['SourceId'], 5) if not r.get('failed') and r.get('messageId')), None)
    # BEING WRITTEN: running now, or owed a run the launch's own pass is about to make - the opening card says so and waits
    # for it, instead of showing yesterday's or "not written yet" for the minute after launch (the owner, 2026-10-14)
    today = bool(run and str(run.get('at') or '')[:10] == datetime.now().strftime('%Y-%m-%d'))
    writing = src['SourceId'] in reports._RUNNING or (not today and reports.is_due(cfg_of(src), src.get('LastPolledAt'), welcome.startup_reports_pending()))
    # ...or queued by Finish setup, waiting on the mail it will read (firstrun.first_digest): said as that, with how many are left
    from .firstrun import digest_waiting
    waiting = digest_waiting(store, src['SourceId'])
    writing = writing or waiting is not None
    if not run: return {'source_id': src['SourceId'], 'at': None, 'text': '', 'writing': writing, 'waiting': waiting}
    m = store.get_message(run['messageId']) or {}
    # the brief, not the evidence the model was handed under it (reports.RAW_MARK): a failed run's evidence IS its body
    return {'source_id': src['SourceId'], 'at': run.get('at'), 'today': today, 'writing': writing, 'waiting': waiting,
            'text': str(m.get('BodyText') or '').split(reports.RAW_MARK)[0].strip()}


def summary(store, now: datetime = None) -> dict:
    from .welcome import mail_reading
    return {'overnight': overnight(store, now), 'learned': learned(store, now), 'cards': cards(store, now), 'digest': digest(store),
            'reading': mail_reading()}
