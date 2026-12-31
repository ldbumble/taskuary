"""What is FAILING right now - the bell in the top bar. Each item says what broke, the error in its
own words, and where it is fixed. The setup chip covers what is not yet set up; this covers what was
working and is not: a connector whose poll errors (the WhatsApp bridge down, a token expired), the
triage brain not answering, a report whose latest run failed. Quiet when nothing is - the bell is grey.

DISMISSING one is reading it, not fixing it, and the difference matters: a bell that can be emptied
by clicking is a bell nobody believes. So a dismissal is against the exact failure you read - its
text and its timestamp, as a signature - and the moment the same thing fails AGAIN it is a new
signature and the item is back. You can silence what you have decided to live with; you cannot
silence a system that keeps breaking.

A FAILURE IS ONE PER CONNECTION, NOT ONE PER POLL (the owner, 2026-10-26: "errors should be per connection not per
refresh"). A connector re-stamps LastErrorAt on every failing poll, and the dismissal was signed with that stamp,
so a broken chat bridge put down came back thirty seconds later. Now each key's failure is an EPISODE (OPEN): it
opens the first time it is seen and closes when it works again, and a dismissal holds for the whole episode.

ONLY A REAL ONE RINGS (the owner, same day: "the classic whatsapp timeout should not show up. it should just restart
it if it crashes by itself"). A dropped bridge is started again by the poll (wabridge.supervise) and a mailbox that
timed out once reads fine ten minutes later, so a connector's failure shows only once it has lasted GRACE_MINUTES -
and one that healed inside that never rang, so it says no "working again" either. What no retry heals shows at
once: Microsoft signing the owner out, the bridge given up on, a report run that failed or did not go out.

The bell shows each failure for 24 hours from the start of its episode. Retries do not reset
the clock. Diagnostics still see unresolved failures. Recovery starts its own 24-hour window
as a quiet line beside the bell, never a red
one, because the worst part of an outage is not knowing whether it is over. Microsoft signing the owner out and
the triage brain going down say theirs in the assistant's own voice: "Back on. 14 came in, 2 need you."
"""
import hashlib
import json
from datetime import datetime, timedelta

GRACE_MINUTES = 10                    # a connector failing for less than this is a retry still at work, not news
NEWS_HOURS = 6                        # a second hand-over of held mail inside this joins the first (held)
NEWS_KEEP = 20
BELL_SECONDS = 24 * 60 * 60

DISMISSED = 'problems_dismissed'      # {key: signature of the failure the owner read}
NEWS = 'problems:news'                # {key: what ended, and when} - the text is worked out when it is read
THINKING = 'problems:thinking'        # {'at': when the brain went down} for as long as the outage lasts
AWAY = 'problems:mail_away:'          # + connector id: {'at', 'seen'} while Microsoft has the owner signed out
OPEN = 'problems:open'                # {key: the failure as last seen, 'from' its start, 'shown' once it rang} while it lasts
NETWORK, BACK = 'network', 'back:network'      # several things out of reach at once are one line, and so is their end (_folded, _together)
OWN_NEWS = ('signed_out', 'thinking', 'ask')  # the first two say their own end (watch_mail, thinking), and a question's end is its answer


def _now(): return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def _load(raw) -> dict:
    try: return json.loads(raw or '{}') or {}
    except (TypeError, ValueError): return {}


def _when(stamp) -> datetime | None:
    try: return datetime.fromisoformat(str(stamp).replace('T', ' ')[:19])
    except ValueError: return None


def clock(stamp) -> str:
    """'2 pm', '2:05 pm', 'Mon 9 am' - the way a person says when, not an ISO stamp."""
    d = _when(stamp)
    if not d: return ''
    t = f"{d.hour % 12 or 12}{f':{d.minute:02d}' if d.minute else ''} {'am' if d.hour < 12 else 'pm'}"
    return t if d.date() == datetime.now().date() else f"{d:%a} {t}"


def _minus(stamp, **kw) -> str:
    d = _when(stamp)
    return (d - timedelta(**kw)).strftime('%Y-%m-%d %H:%M:%S') if d else ''


def _plural(n, one, many): return one if n == 1 else many


def signature(p: dict) -> str:
    """What makes this failure THIS failure: the key and when its episode began. Each failing poll re-stamps `since`
    and may word the error differently; neither is a new failure. Working again, then failing, is."""
    raw = f"{p.get('key')}|{p.get('from') or p.get('since')}"
    return hashlib.sha256(raw.encode('utf-8', 'replace')).hexdigest()[:16]


def _fresh(since, cut) -> bool:
    d = _when(since)
    return bool(d and d >= cut)


def _dismissed(store) -> dict: return _load(store.get_setting(DISMISSED))


# ── news: an outage saying that it is over ───────────────────────────────────────────────────────

def _news_put(store, key, entry):
    got = _load(store.get_setting(NEWS))
    got.pop(key, None); got[key] = {**entry, 'at': _now()}
    got = dict(sorted(got.items(), key=lambda kv: str(kv[1].get('at') or ''))[-NEWS_KEEP:])
    store.set_setting(NEWS, json.dumps(got), 'system')


def _needs_you(store, mids) -> tuple:
    """(how many of these need the owner, how many are still being sorted) - the feed's own band, so this
    agrees with the rail about what "needs you" means."""
    if not mids: return 0, 0
    from .processing_order import feed_band
    rows = store.feed(limit=len(mids) + 10, days=3650, ids=list(mids))
    return sum(1 for r in rows if feed_band(r) <= 2), sum(1 for r in rows if r.get('MsgStatus') == 'triaging')


def _who(store, mids) -> list:
    names = {}
    for start in range(0, len(mids), 400):
        part = mids[start:start + 400]
        rows = store._rows(f"SELECT MessageId, FromName, FromEmail FROM message WHERE MessageId IN ({','.join('?' * len(part))})", part)
        by_id = {r['MessageId']: r for r in rows}
        for mid in part:  # Keep the order in which messages were handed over.
            m = by_id.get(mid) or {}
            n = str(m.get('FromName') or m.get('FromEmail') or '').strip()
            if n: names[n] = None
    return list(names)


def _names(ns) -> str:
    ns = list(dict.fromkeys(n for n in ns if n))
    return ns[0] if len(ns) == 1 else f"{', '.join(ns[:-1])} and {ns[-1]}" if len(ns) < 7 else f"{', '.join(ns[:5])} and {len(ns) - 5} more"


def _folded(ring: list, failing: list) -> list:
    """A CONNECTION FAILURE IS ONE LINE, NOT ONE PER SYSTEM (the owner, 2026-12-29: "for internet failures we got failure per system instead of
    network error. only show item specific error or connection failure specific"). Each keeps its own episode, so none says it works again
    while it does not; what the bell reads is one, naming all that cannot be reached. One alone may be that service: it stays its own."""
    net = [p for p in failing if p.get('net')]
    if len(net) < 2 or not any(p.get('net') for p in ring): return ring
    first, brain = min(net, key=lambda p: p['from']), next((p for p in net if p['key'] == 'triage'), None)
    one = {'key': NETWORK, 'title': f'Connection problem: {len(net)} things cannot be reached', 'since': first['from'], 'from': first['from'],
           'detail': f"{_names(p.get('name') or p['title'] for p in net)}. It is most likely this computer's network. Each is tried again by itself."
                     + (f" {brain['detail']}" if brain else ''), 'where': 'Connections', 'connector': None, 'fix': 'Open Connections'}
    return [one] + [p for p in ring if not p.get('net')]


def _recent(got: dict) -> dict: return {k: e for k, e in got.items() if (_expires(e.get('at')) or 0) > datetime.now().timestamp()}
def _together(got: dict) -> dict:
    "{the line's key: the ends it covers}: connections that were out of reach over the same time came back as one."
    out, end = {}, None
    for k, e in sorted(((k, e) for k, e in got.items() if e.get('kind') == 'recovered' and e.get('net')), key=lambda x: str(x[1].get('from') or '')):
        if end is None or str(e.get('from') or '') > end: at = f'{BACK}:{k}'; out[at] = []; end = ''
        out[at].append(k); end = max(end, str(e.get('to') or ''))
    return {at: ks for at, ks in out.items() if len(ks) > 1}


def _said(store, key, e) -> dict | None:
    """One news entry in words. Counted now rather than when it ended: mail that came back in is still
    being sorted at that moment, and "2 need you" is only true once it has been."""
    kind = e.get('kind')
    if kind == 'mail':
        seen = [s['Address'] for s in store.list_sources(active_only=False)
                if s.get('Channel') == 'email' and str(s.get('ConnectorId')) == str(e.get('cid'))]
        mids = [r['MessageId'] for r in store._rows(
            f"SELECT MessageId FROM message WHERE Channel='email' AND IFNULL(Direction,'in')<>'out' AND SentAt >= ? AND SentAt <= ? "
            f"AND Status NOT IN ('context','history','skipped') AND SourceName IN ({','.join('?' * len(seen)) or 'NULL'})",
            (e.get('seen') or e.get('out') or '', e.get('at') or '') + tuple(seen))]   # what came in while away - not since
        need, sorting = _needs_you(store, mids)
        n = len(mids)
        text = ("Back on, and your mail is connected again. Nothing new came in while you were signed out." if not n
                else f"Back on. {n} came in while you were signed out - I'm sorting {_plural(n, 'it', 'them')} now." if sorting
                else f"Back on. {n} came in, {need or 'none'} {_plural(need, 'needs', 'need')} you.")
        return {'title': text, 'detail': 'I read everything that arrived while you were signed out.', 'where': 'Timeline', 'fix': 'Show me'}
    if kind == 'thinking':
        mids = [r['MessageId'] for r in store._rows(
            "SELECT DISTINCT MessageId FROM route WHERE ParseError IS NOT NULL AND CreatedAt >= ? AND CreatedAt <= ?",
            (_minus(e.get('out'), minutes=2), e.get('at') or ''))]
        need, _ = _needs_you(store, mids)
        n = len(mids)
        text = ("I'm back. Nothing was waiting on me." if not n
                else f"I'm back. The message I was holding is sorted - {'it needs you' if need else 'nothing for you'}." if n == 1
                else f"I'm back. All {n} sorted, {need or 'none'} {_plural(need, 'needs', 'need')} you.")
        return {'title': text, 'detail': 'Everything that came in while I was stuck has been read.', 'where': 'Timeline', 'fix': 'Show me'}
    if kind == 'recovered':
        span = f"Failed {clock(e.get('from'))} to {clock(e.get('to'))}" if e.get('from') else f"Working again since {clock(e.get('to'))}"
        return {'title': e.get('back') or f"{e.get('title')} - working again", 'detail': f"{span}: {e.get('detail')}"[:400] if e.get('detail') else span,
                'where': e.get('where'), 'connector': e.get('connector'), 'report': e.get('report'),
                'fix': 'Open the report' if e.get('report') else 'Open the card' if e.get('connector') else f"Open {e.get('where') or 'Connections'}"}
    if kind == 'held':
        mids = e.get('mids') or []
        n, names = len(mids), _who(store, mids)
        if not n: return None
        who = ', '.join(names[:5]) + (f' and {len(names) - 5} more' if len(names) > 5 else '')
        return {'title': f"I couldn't make sense of {n} {_plural(n, 'message', 'messages')}, so I put {_plural(n, 'it', 'them')} "
                         f"on your list to be safe.",
                'detail': f"Here's who {_plural(n, 'it is', 'they are')} from: {who}." if who else f"{_plural(n, 'It is', 'They are')} on your list now.",
                'where': 'Timeline', 'fix': 'Show me', 'mids': mids}
    return None


def _expires(stamp):
    start = _when(stamp)
    return int(start.timestamp() + BELL_SECONDS) if start else 0


def news(store) -> list:
    """What ended on its own, said quietly: the bell's calm half. Shown for a day or until dismissed."""
    now, got = datetime.now().timestamp(), _recent(_load(store.get_setting(NEWS)))
    for at, ks in _together(got).items():
        es = [got.pop(k) for k in ks]
        got[at] = {'kind': 'recovered', 'back': 'The connection is back', 'from': min(e.get('from') or '' for e in es), 'to': max(e.get('to') or '' for e in es),
                   'at': max(e.get('at') or '' for e in es), 'detail': f"{_names(e.get('name') for e in es)} can be reached again.", 'where': 'Connections'}
    out = []
    for k, e in sorted(got.items(), key=lambda kv: str(kv[1].get('at') or '')):
        expires = _expires(e.get('at'))
        if expires <= now: continue
        said = _said(store, k, e)
        if said: out.append({'key': k, 'kind': 'news', 'expires': expires, 'since': e.get('at'), 'connector': None, **said})
    return out


def _episodes(store, failing: list) -> tuple:
    """Open an episode for what is failing and not yet open, close the ones that are not failing any more, and return
    (what rings now, everything failing). Read when the bell is (collect): the failures' own stamps say when, so a bell read an hour later
    still dates them right. Each item leaves with `from`, its episode's start; a closed episode that rang says so in
    `news`, and one that healed inside its grace says nothing at all."""
    was, now, cut = _load(store.get_setting(OPEN)), _now(), datetime.now() - timedelta(minutes=GRACE_MINUTES)
    got, ring = {}, []
    for p in failing:
        e = was.get(p['key']) or {'from': p.get('since') or now}
        p['from'] = e['from']
        shown = bool(p.pop('now', False) or e.get('shown') or not _fresh(e['from'], cut))
        got[p['key']] = {**{k: p.get(k) for k in ('title', 'back', 'detail', 'where', 'connector', 'report', 'kind', 'net', 'name') if k in p or k not in ('net', 'name')}, 'from': e['from'], 'shown': shown}
        if shown: ring.append(p)
    for k, e in was.items():
        if k in got or not e.get('shown') or e.get('kind') in OWN_NEWS or _off(store, e): continue
        _news_put(store, f'back:{k}', {**e, 'kind': 'recovered', 'to': now})
    if got != was: store.set_setting(OPEN, json.dumps(got), 'system')
    return ring, failing


def _off(store, e) -> bool:
    """The card or report the episode was about is switched off or gone: its failure stopped being read, it did not
    heal, so the episode closes quietly - "working again" for a card the owner just turned off would be untrue."""
    if e.get('connector'): return not (store.get_connector(e['connector']) or {}).get('Active')
    if e.get('report'): return not (store.get_source(e['report']) or {}).get('Active')
    return False


# ── 1. signed out of Microsoft ───────────────────────────────────────────────────────────────────

def signed_out(c: dict) -> bool:
    """A card whose sign-in its system has let lapse: the token is still stored, so "signed in" alone said yes while no mail had
    been read for hours. Decided once, with the card's whole state (connectorcatalog.state) - Outlook's was the only one asked here."""
    from .connectorcatalog import signed_out as out
    return out(c)


def away_since(store, cid):
    return _load(store.get_setting(f'{AWAY}{cid}')).get('at') or ''


def signed_out_by(c) -> str:
    "Who let the sign-in lapse, as the owner knows them: the company that signs them in, else the system itself."
    from .connectorcatalog import by_type
    t = c.get('Type')
    return 'Microsoft' if t in ('outlook', 'teams') else 'Google' if t == 'gmail' else (by_type(t) or {}).get('title') or c.get('Name') or t


def signed_out_line(store, c) -> tuple:
    """(title, detail) - the one thing to say about it, on the bell and on the rail alike."""
    at = clock(away_since(store, c['ConnectorId']) or c.get('LastErrorAt'))
    what = ("I can't see your mail, so I can't watch for answers" if c.get('Type') in ('outlook', 'gmail', 'imap')
            else f"I can't reach {c.get('Name') or signed_out_by(c)}")
    return f"{signed_out_by(c)} signed you out{f' at {at}' if at else ''}", f"{what}. Sign in here and I'll catch up."


def watch_mail(store, c: dict, err=None):
    """After every Outlook poll: remember when the sign-in lapsed, and say so when it is back."""
    if (c or {}).get('Type') != 'outlook': return
    from .msauth import lapsed
    key = f"{AWAY}{c['ConnectorId']}"
    was = _load(store.get_setting(key))
    if err and lapsed(err):
        if not was: store.set_setting(key, json.dumps({'at': _now(), 'seen': c.get('LastSyncAt') or ''}), 'system')
    elif not err and was:
        store.set_setting(key, '', 'system')
        _news_put(store, f"back:mail:{c['ConnectorId']}", {'kind': 'mail', 'cid': c['ConnectorId'], 'out': was.get('at'), 'seen': was.get('seen')})


# ── 4. the brain is down, and nothing waits ──────────────────────────────────────────────────────

def unsorted(store) -> int:
    """Mail triage FAILED on that the sweep will still try - what "I'm holding it" is about. A row it gave up
    on is on the owner's list instead (ingest.give_up), and is not held any more."""
    from . import ingest
    try: after = int(store.get_setting('triage_recovered_route') or 0)
    except (TypeError, ValueError): after = 0
    since = (datetime.now() - timedelta(hours=ingest.RETRY_HOURS)).strftime('%Y-%m-%d %H:%M:%S')
    return len(store.stranded_triage_failures(1000, since=since, tries_after=after, tries=ingest.RETRY_TRIES, failed_only=True))


def thinking(store) -> dict | None:
    """The brain's state in one place: None when it is fine, else the line to say. Opening and closing the outage
    happen here too, so the bell, the Timeline caption and the sweep all see one story."""
    s = store.get_settings()
    err, n = str(s.get('triage_last_error') or '').strip(), unsorted(store)
    out = _load(s.get(THINKING))
    if not (err or n):
        if out.get('at'):
            store.set_setting(THINKING, '', 'system')
            _news_put(store, 'back:thinking', {'kind': 'thinking', 'out': out['at']})
        return None
    if not out.get('at'):
        out = {'at': s.get('triage_last_error_at') or _now()}
        store.set_setting(THINKING, json.dumps(out), 'system')
    held = f" {n} {_plural(n, 'message is', 'messages are')} waiting to be sorted." if n else ''
    # a spent budget is said as itself, once: never as "something went wrong", and not again as the error under it (llm.BudgetSpent)
    from .llm import budget_said
    if err and (spent := budget_said(err)):
        return {'title': spent, 'detail': f"Mail is still coming in and I'm holding all of it.{held} Nothing is lost.", 'since': out['at'],
                'error': '', 'held': n}
    # ONE SHORT LINE, HERE ONLY (the owner, 2026-12-23: "error notification are on top right corner. It should just say something went wrong.
    # Trying again soon"): the AI down, or mail it failed on still waiting for its retry
    return {'title': 'Something went wrong. Trying again soon.', 'detail': f"Mail is still coming in.{held} Nothing is lost.",
            'since': out['at'], 'error': err, 'held': n}


# ── 5. nothing lost when the retry gives up ──────────────────────────────────────────────────────

def held(store, mids):
    """The sweep handed these to the owner (ingest.give_up). One line for all of them: a second hand-over while the
    first is still on show joins it, so the bell never says "3" and "2" side by side."""
    was = _load(store.get_setting(NEWS)).get('held') or {}
    fresh = _fresh(was.get('at'), datetime.now() - timedelta(hours=NEWS_HOURS))
    _news_put(store, 'held', {'kind': 'held', 'mids': list(dict.fromkeys(((was.get('mids') or []) if fresh else []) + list(mids)))})


# ── the bell ─────────────────────────────────────────────────────────────────────────────────────

def dismiss(store, key: str, actor: str = 'owner') -> dict:
    """Put this one down. Unknown key = nothing to dismiss, said plainly rather than silently."""
    got = _load(store.get_setting(NEWS))
    if key in got:                                                           # news is read once and gone
        got.pop(key); store.set_setting(NEWS, json.dumps(got), actor)
        return {'ok': True, 'key': key, 'remaining': len(collect(store))}
    if ks := _together(_recent(got)).get(key):
        store.set_setting(NEWS, json.dumps({k: e for k, e in got.items() if k not in ks}), actor)
        return {'ok': True, 'key': key, 'remaining': len(collect(store))}
    live = {p['key']: p for p in collect(store, all_of_them=True)}
    net = [p for p in live.values() if p.get('net')] if key == NETWORK else []
    p = next(iter(_folded(net, net)), None) if len(net) > 1 else live.get(key)
    if not p: raise ValueError(f'nothing failing under {key!r} - it may have already cleared')
    keep = {k: v for k, v in _dismissed(store).items() if k in live}      # forget what has gone away
    keep |= {x['key']: signature(x) for x in (p, *net)}                   # ...the line and all it covers: the last one left is not news either
    store.set_setting(DISMISSED, json.dumps(keep), actor)
    store.audit('problem', 0, 'dismissed', actor, detail={'key': key, 'title': p.get('title')})
    return {'ok': True, 'key': key, 'remaining': len(collect(store))}


def collect(store, all_of_them: bool = False) -> list:
    out = []
    from .connectorcatalog import needs_model
    from .failures import unreached
    from .llm import needs_model as named_only
    for c in store.list_connectors():
        # an AI card on with no model (saved before setup asked for one) runs nothing: said once, here, with where to pick it - since
        # when this time, its stamp cleared once a model is picked
        k = f"needs_model_since:{c['ConnectorId']}"
        if not (c.get('Active') and needs_model(c)):
            if named_only(c.get('Type') or '') and store.get_setting(k): store.set_setting(k, '', 'problems')
        else:
            if not (since := store.get_setting(k)): store.set_setting(k, since := datetime.now().isoformat(sep=' ', timespec='seconds'), 'problems')
            out.append({'key': f"connector:{c['ConnectorId']}", 'title': f"{c.get('Name') or c['Type']} needs its model",
                        'detail': 'It is on with no model chosen, so nothing it is picked for runs. Pick one of the models it lists on its card.',
                        'since': since, 'where': 'Connections', 'connector': str(c['ConnectorId']), 'fix': 'Open the card', 'now': True})
            continue
        err = str(c.get('LastError') or '').strip()
        if not (c.get('Active') and err): continue
        if signed_out(c):
            title, detail = signed_out_line(store, c)
            out.append({'key': f"connector:{c['ConnectorId']}", 'title': title, 'detail': detail,
                        'since': away_since(store, c['ConnectorId']) or c.get('LastErrorAt') or '', 'where': 'Connections',
                        'connector': str(c['ConnectorId']), 'fix': 'Sign in', 'kind': 'signed_out', 'now': True})
            continue
        from .channels import card_error
        # a bridge this machine runs is started again from the bell itself - its error says "Restart bridge starts it"
        from . import wabridge
        restart = c.get('Type') == 'whatsapp' and wabridge.managed(c)
        # ...and the bridge it stopped starting again is past any retry (wabridge.supervise's give-up line)
        gave_up = restart and bool(wabridge._SUP.get('gave_up'))
        # ...a read that worked but has not been handed everything says so, not "failed" (channels.behind_line)
        from .channels import BEHIND
        late = err.startswith(BEHIND)
        out.append({'key': f"connector:{c['ConnectorId']}", 'title': f"{c.get('Name') or c['Type']}: {'messages are behind' if late else 'the last poll failed'}",
                    'back': f"{c.get('Name') or c['Type']} is working again",
                    'net': unreached(err, slow=True) and not restart, 'name': c.get('Name') or c['Type'],
                    'detail': card_error(c)[:400], 'since': c.get('LastErrorAt') or '', 'where': 'Connections', 'connector': str(c['ConnectorId']),
                    'fix': 'Open the card', **({'restart': True} if restart else {}), **({'now': True} if gave_up else {})})
    s = store.get_settings()
    brain = thinking(store)
    if brain:
        pick = str(s.get('triage_ai') or '')
        out.append({'key': 'triage', 'title': brain['title'], 'detail': brain['detail'], 'since': brain['since'], 'error': brain['error'][:400],
                    'net': unreached(brain['error'], slow=True), 'name': 'the AI that sorts your mail',
                    'now': True, 'where': 'Connections', 'connector': pick[10:] if pick.startswith('connector:') else None,
                    'fix': 'Check my setup', 'kind': 'thinking'})
    # ...and an AI card answered by ANOTHER model than the one asked for (brainroute.heard): its own episode, said at once - working, so
    # not a red poll failure, but the owner is told which model is really answering until the one asked for answers again
    from .brainroute import fell_back, fell_line
    from .llm import words
    for pick, e in fell_back(store).items():
        c = store.get_connector(int(pick[10:])) if pick.startswith('connector:') and pick[10:].isdigit() else None
        name = (c or {}).get('Name') or (c or {}).get('Type') or pick
        out.append({'key': f'fell_back:{pick}', 'title': f'{name}: {fell_line(store, pick)}', 'detail': 'Every call still gets an answer - '
                    'from the model the gateway fell back to.', 'back': f"{name}: {words(e.get('asked'))} answers again", 'since': e.get('from') or '',
                    'now': True, 'where': 'Connections', 'connector': pick[10:] if c else None, 'fix': 'Open the card'})
    # ...AND THE AI FAILING ON HIS TASKS (the Hydrogen walk, 2026-11-19: "Nothing is failing" over three turns that failed): every open task whose
    # newest turn failed, read off the chat's own record of it - one line, its newest failure in his words, gone once a turn answers
    try:
        failed = store._rows("SELECT c.TaskId, c.Body, c.At FROM chatlog c JOIN task t ON t.TaskId=c.TaskId WHERE c.Kind='turn' AND c.Parent IS NULL "
                             "AND c.State='failed' AND t.Status NOT IN ('done','dropped') AND c.Id=(SELECT MAX(x.Id) FROM chatlog x WHERE x.TaskId=c.TaskId "
                             "AND x.Kind='turn' AND x.Parent IS NULL) ORDER BY c.Id DESC")
    except Exception: failed = []
    if failed:
        from .timewords import plural
        newest = json.loads(failed[0].get('Body') or '{}').get('fail') or ''
        out.append({'key': 'ai_turns', 'title': f"The AI failed on {plural(len(failed), 'task')}", 'detail': str(newest)[:400],
                    'net': unreached(newest), 'name': f"the AI on {plural(len(failed), 'task')}",
                    'since': datetime.fromtimestamp(float(failed[0].get('At') or 0)).strftime('%Y-%m-%d %H:%M:%S') if failed[0].get('At') else '',
                    'back': 'The AI is answering on your tasks again', 'now': True, 'where': 'Connections', 'fix': 'Open the task',
                    'task': failed[0]['TaskId']})
    # ...and the day's ceiling for AI work nobody asked for, while it holds: one line, gone tomorrow or when the limit is raised
    from .brainroute import auto_held
    if held := auto_held(store):
        out.append({'key': 'auto_ai_cap', 'title': 'Automatic AI work is paused for today', 'detail': held[0].upper() + held[1:] + '.',
                    'since': datetime.now().strftime('%Y-%m-%d'), 'now': True, 'where': 'Settings', 'fix': 'Open Settings'})
    # ...and the one question a start may not answer for the owner: which AI is the default, with several connected (agents.default_ask).
    # Asked once - put down, it stays down; answered in Settings, it is gone and says no "working again"
    from .agents import default_ask
    if ask := default_ask(store):
        out.append({'key': 'default_ai', 'title': ask['title'], 'detail': ask['detail'], 'since': datetime.now().strftime('%Y-%m-%d'),
                    'now': True, 'where': 'Settings', 'fix': 'Open Settings', 'kind': 'ask'})
    # A REPORT'S FAILURE LIVES HERE AND NOWHERE ELSE (the owner, 2026-09-28): a failed run files no row, so
    # this reads each report's latest run - failed, or run without one of its sources - and clears itself
    # the moment a run works again
    from .reports import failed_sources
    for src in store.list_sources():
        if src.get('Channel') != 'report' or not src.get('Active'): continue
        last = (store.report_runs(src['SourceId'], 1) or [None])[0]
        if not last: continue
        name, gone = last.get('title') or src.get('Address'), [] if last.get('failed') else failed_sources(last.get('subject'))
        if not (last.get('failed') or gone): continue
        out.append({'key': f"report:{src['SourceId']}", 'title': (f"Routine did not do its job: {name}" if last.get('type') == 'agent' else f"Report failed: {name}") if last.get('failed') else f"{name} ran without {', '.join(gone)}",
                    'detail': str(last.get('error') or last.get('subject') or '')[:400], 'since': last.get('at') or '', 'where': 'Reports',
                    'back': f"{name} ran cleanly again", 'net': bool(last.get('failed')) and unreached(last.get('error')), 'name': f'the report {name}',
                    'connector': None, 'report': src['SourceId'], 'fix': 'Open the report', 'now': True})
    # ...and a report that ran but whose send or alert did not go (reports.send_failed)
    from .reports import SEND_FAILED
    for src in store.list_sources():
        if src.get('Channel') != 'report' or not src.get('Active'): continue
        for kind, says in (('send', 'was not sent out'), ('alert', 'alert did not reach you')):
            try: f = json.loads(store.get_setting(f"{SEND_FAILED}{kind}:{src['SourceId']}") or '{}')
            except ValueError: continue
            if not f: continue
            out.append({'key': f"report_{kind}:{src['SourceId']}", 'title': f"{src.get('Address')}: {says}",
                        'back': f"{src.get('Address')}: {'sent out' if kind == 'send' else 'its alert reached you'} again",
                        'detail': f"{f.get('what')}. {f.get('error')}"[:400], 'since': f.get('at') or '', 'where': 'Reports',
                        'connector': None, 'report': src['SourceId'], 'fix': 'Open the report', 'now': True})
    seen, uniq = set(), []
    for p in out:
        if p['key'] in seen or not _when(p['since']): continue
        seen.add(p['key']); uniq.append(p)
    ring, uniq = _episodes(store, uniq)
    if all_of_them: return uniq          # the troubleshooter and the facts see a retry still at work too
    now = datetime.now().timestamp()
    uniq = [{**p, 'expires': end} for p in _folded(ring, uniq) if (end := _expires(p['from'])) > now]
    # ...minus the ones the owner has read, and only while they are the SAME failure
    put_down = _dismissed(store)
    # ...and the bell he reads says each in his words (say.plain) - the troubleshooter and the facts above keep the raw text
    from .say import plain
    return [{**p, **{k: plain(p[k], 'service') for k in ('title', 'detail') if p.get(k)}} for p in uniq if put_down.get(p['key']) != signature(p)]
