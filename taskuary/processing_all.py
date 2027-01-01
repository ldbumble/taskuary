"""Canonical item presentation: the compact rows the Work pile reads, and one item's whole detail.

This module does not allocate membership or infer canonical read/action state. The
explicit membership reconciler owns writes; an incomplete census cannot be exposed
as a successfully empty inventory. (Its paged All view - the Timeline's /api/processing/all -
was removed with the Timeline, 2026-10-15.)
"""
from datetime import datetime, timedelta
from contextlib import asynccontextmanager
import asyncio
import copy
import functools
import hashlib
import json
import threading
import time
from loguru import logger

from .categories import category_of, team_domains_of
from .kinds import SHOWN, shown as shown_agent
from .processing_order import feed_band


def _preview(body, n: int, wrapper=(), own=None, leads=frozenset()) -> str:
    """What the SENDER wrote this time, cut to n - not the wrapper it arrived in, nor the chain it quoted.

    Every mail from outside the company opens with a security banner, so the Timeline's Message step
    read "This email was sent from outside of Northwind. ** Do not click links..." on every one of them and
    never reached the message (2026-09-15). What is left out is what triage named the message's `wrapper`
    (triage.strip_wrapper) - never a phrase list (the owner, 2026-10-28) - and, read as the chat reads it (general.mail_row,
    the owner 2026-11-09), the mailbox's own cut (`own`, message.OwnText) over the body, then any lead paragraph in `leads`: the lines
    that open many senders' mail in this same snapshot (stamped_leads) - a banner on a message triage named nothing on.

    Only the head of the body is scanned, so running it over every full body does not put that work on every row of a feed.

    Remembered: the answer is a pure function of the scanned head, the cut and the leads, and every rail build asked it again for
    every row - the regexes were about half of the rebuild that rides along each Next (3,770 rows, 2026-10-20).
    """
    text, own = str(body or ''), str(own or '').strip()
    return _preview_of(text[:n * 4], n, tuple(wrapper), own[:n * 4], leads) if text or own else ''


def _wrapper(routes) -> tuple:
    """The wrapper triage named on the message, off its newest route that holds a verdict."""
    import json
    from .triage import wrapper_of
    r = max((r for r in routes if r.get('VerdictJson')), key=lambda r: r['RouteId'], default=None)
    try: return wrapper_of(json.loads(r['VerdictJson'])) if r else ()
    except (TypeError, ValueError): return ()


@functools.lru_cache(maxsize=8192)
def _preview_of(head: str, n: int, wrapper: tuple = (), own: str = '', leads: frozenset = frozenset()) -> str:
    from .triage import drop_lead, read_text
    t = read_text(head, own or None, wrapper) or head        # a preview is shown: the wrapper triage named goes
    return (drop_lead(t, leads.__contains__) if leads else t)[:n]


# The heads stamped_leads reads: what a banner would open, and what general._stamped searches (its line plus 600).
LEAD_HEAD = 1200


@functools.lru_cache(maxsize=8192)
def _lead_lines(head: str) -> frozenset:
    from .triage import LEAD_LONG
    return frozenset(l for l in (l.strip() for l in head.splitlines()) if len(l) >= LEAD_LONG)


def stamped_leads(items) -> frozenset:
    """The lines that open the mail of LEAD_SENDERS different senders among the snapshot's messages - what a mail system stamps
    over everyone's mail, counted where the rail can see it (general._stamped counts the same over the store). A pure function
    of the snapshot, so a preview built from it changes when, and only when, the mail it was counted in does."""
    from .triage import LEAD_SENDERS
    global _OPENINGS
    # ...each item's openings are read once: a root no write touched hands on the very message list it had (store._rail_update), and every
    # rebuild cut and split the head of all ~12,000 bodies again (2026-12-31)
    had, now, seen, who = _OPENINGS, {}, set(), {}
    for item in items:
        ms = (item.get('view') or {}).get('messages') or ()
        got = had.get(id(ms))
        if got is None or got[0] is not ms: got = (ms, _openings(ms))
        now[id(ms)] = got
        for mid, sender, lines in got[1]:
            if mid in seen: continue
            seen.add(mid)
            for l in lines: who.setdefault(l, set()).add(sender)
    _OPENINGS = now
    return frozenset(l for l, s in who.items() if len(s) >= LEAD_SENDERS)
_OPENINGS = {}            # id(a message list) -> (that list, held so its id is its own, its _openings): the last snapshot's, swapped whole


def _openings(messages) -> list:
    "(MessageId, sender, its long lead lines) of each message somebody sent that has such lines."
    return [(m.get('MessageId'), str(m.get('FromEmail') or m.get('FromName') or '').lower(), lines) for m in messages
            if m.get('Direction') != 'out' and m.get('BodyText') and (lines := _lead_lines(str(m['BodyText'])[:LEAD_HEAD]))]


# THE MARK SAYS WHERE THE WORK CAME FROM (the owner, 2026-09-25), not which message is newest. A report run that joined
# an Advisor's task wore the report's icon over the Advisor's work (2026-09-28), and a chat whose platform then mailed a
# "you have a new message" copy wore the envelope over a chat ask (2026-09-29). Only the mark: the reply still goes
# where the message came from. 'manual' names no channel, so a task typed in by hand keeps its message's mark.
# ...and 'assistant' names the ADVISOR only when the task came from one of its ideas (SourceRef assistant:idea:<n>). A hand-off,
# an agent job or a set-up the owner asked for in the chat is the owner's own work, with the same mark as one typed in by hand
# (the owner, 2026-10-01: "why does 930 show advisor when i started it manually?")
def advisor_task(t: dict) -> bool:
    return str(t.get('Source') or '') == 'assistant' and str(t.get('SourceRef') or '').startswith('assistant:idea:')


def task_mark(tasks, messages=()) -> str | None:
    t = next((t for t in tasks or [] if t.get('Source') not in (None, '', 'manual')
              and (t.get('Source') != 'assistant' or advisor_task(t))), None)
    return (advised_item(t, messages) or str(t['Source'])) if t else None


def advised_item(t: dict, messages=()) -> str | None:
    """...and an Advisor idea ABOUT something already here - "review these two pull requests" - points at the work, it is
    not where the work came from: the item it read was in before the task was opened, so its mark is the item's (the
    owner, 2026-10-12: "why does number 1 show advisor not github pr?" - the row wore the PR's rank under the Advisor's
    icon). Anything that joined AFTER the Advisor opened it still wears the Advisor's (the report run of 2026-09-28)."""
    if not advisor_task(t): return None
    from .wrapup import no_one_behind
    opened = str(t.get('CreatedAt') or '')
    before = [m for m in messages or () if m.get('TaskId') in (None, t.get('TaskId')) and m.get('Direction') != 'out'
              and not no_one_behind(m.get('Channel')) and opened and str(m.get('CreatedAt') or '') <= opened]
    return str(min(before, key=lambda m: str(m.get('CreatedAt') or ''))['Channel']) if before else None


def idea_lane(idea: dict) -> str:
    """An idea's lane from its own triage - the same rule the unread pile applies (processing_unread.card_for)."""
    try: action = json.loads(idea.get('ActionJson') or '{}')
    except (ValueError, TypeError): action = {}
    triage = action.get('triage') or {}
    # ...and ONLY from it: a 'systems' section used to make an unjudged idea look like a report, which
    # is a verdict nothing had reached (the owner, 2026-09-07: "assistant ideas and slipped stuff
    # should be fyi unless triage turns it into task")
    return 'asked' if triage.get('intent') in ('task', 'reply_only') else 'fyi'


def idea_reason(idea: dict) -> str:
    """An idea's verdict in the app's one triage vocabulary - the same sentence a message's route
    row carries, so the detail pane can show WHY under Triage instead of "Not routed."

    An idea is triaged like anything else, but the row never repeated the verdict, and a screen that
    cannot show one reads as a screen where none was reached (the owner, 2026-09-15: "from timeline
    it seems like assistant ideas don't go through triage but they do no?"). A verdict that FAILED
    is not a road it chose, and gets no line - `unjudged` is the word for that, not 'fyi'."""
    try: action = json.loads(idea.get('ActionJson') or '{}')
    except (ValueError, TypeError): action = {}
    triage = action.get('triage') or {}
    intent = triage.get('intent')
    from .triage import INTENTS
    if triage.get('error') or triage.get('pending') or intent not in INTENTS: return ''
    why = str(triage.get('why') or '').strip()
    from .categories import route_head
    return f"triage: {route_head(intent, triage.get('kind') or '')}" + (f' - {why}' if why else '')


def _has_conversation(view, tid) -> bool:
    from .general import ASSISTANT_TYPE, USER_TYPE
    return any(c.get('TaskId') in (tid, None) and c.get('ActorType') in (USER_TYPE, ASSISTANT_TYPE) for c in view.get('comments', []))


def row_lane(row: dict) -> str:
    """The pile's word for a feed row, so All and unread say the same thing about one item."""
    if row.get('ReportFailed'): return 'broken'
    # nothing judged this one: the AI was down or answered unusably. It stays in the quiet band -
    # it is not work until somebody decides it is - but it must not wear 'fyi', the word for a
    # verdict that was actually reached (the owner, 2026-09-15: "that's a bad bug").
    if row.get('MsgStatus') == 'error': return 'unjudged'
    idle = row.get('TaskStatus') in ('open', 'in_progress') and not row.get('Working') and not row.get('AgentWaiting')
    # an agent HAD it and is gone (saved by you, or stopped) - the rail's own rule, from the same facts (A16)
    if idle and row.get('AgentLeft'): return row['AgentLeft']
    if idle and (str(row.get('Assignee') or '').startswith('agent:') or row.get('GeneralNotStarted')): return 'queued'
    band = feed_band(row)
    # one level for everything that is the owner's task: the lane still says WHICH kind it is
    if band == 2:
        # ...and an agent that stopped and is waiting on you is not a drafted reply awaiting a
        # yes. The lane table has always had a word for it - `blocked`, the 👋 - and this never
        # returned it, so a parked agent wore "needs your yes", the same pill as a draft (the
        # owner, 2026-09-11: "can't see the hand waving"). Both stay band 2, so the rail files
        # them together under "your task"; only the word on the row changes.
        if row.get('AgentWaiting'): return 'blocked'
        if row.get('ReviewStatus') == 'pending': return 'approve'
        # ...and an agent WORKING it is in the same level now (the owner, 2026-10-21): the lane says so, the band does not
        return 'working' if row.get('Working') else 'asked'
    return {1: 'time', 3: 'report', 4: 'fyi'}[band]


MEMBERSHIP_RULES = 'idea-joins-the-task-its-mail-became-3'   # bump when reconcile_membership groups entities differently -
# reconcile returns already_current while nothing is dirty, so a RULE change leaves a graph nothing marks stale until this moves
PRESENTATION_VERSION = 1
HIDDEN_MESSAGES = {'context', 'history', 'skipped', 'autoreply'}


class AllError(Exception):   # not a ValueError: the routes that map ValueError to 422 must not swallow it
    def __init__(self, code, message, status=409, **extra):
        super().__init__(message)
        self.status = status
        self.detail = {'code': code, 'message': message, **extra}


SETTLE_WAIT, SETTLE_TICK = 1.5, 0.05
def wait_settled(store, wait: float = SETTLE_WAIT) -> bool:
    """A read that lands inside the membership worker's lag waits for it instead of failing: every
    write bumps the dirty generation, so without this each chat line and each shown item made the
    next read say "All items are not ready yet". Conflicted membership is a real refusal, not a race."""
    status, worker = getattr(store, 'processing_reconcile_status', None), getattr(store, 'membership_worker', None)
    if status is None or worker is None: return True   # nobody to wait for: tests, bare stores
    # ...and woken, not waited for: asleep between ticks, it cost every build after a write ~half its 0.25 s interval (perf 2026-11-06)
    if (st := status())['dirty_generation'] <= st['reconciled_generation'] or st.get('status') == 'conflicted': return True
    # ...FOR WHAT WAS WRITTEN BEFORE THIS READ, never for what goes on being written: two agents at work wrote faster than the worker caught up, so every
    # rail waited out SETTLE_WAIT twice - 3.4 s at the median, 150 reads in 50 minutes ("my taskuary is really slow now", the owner, 2026-12-31)
    asked = st['dirty_generation']
    if (kick := getattr(worker, 'kick', None)): kick()
    deadline, tick = time.monotonic() + wait, 0.002              # a woken reconcile takes milliseconds: look again soon, then less often
    while True:
        st = status()
        if asked <= st['reconciled_generation'] or st.get('status') == 'conflicted': return True
        if time.monotonic() >= deadline: return False
        time.sleep(tick); tick = min(SETTLE_TICK, tick * 2)


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _digest(value):
    return hashlib.sha256(_json(value).encode()).hexdigest()


def _stamp(value):
    """Keep legacy stored-local chronology explicit; never invent a UTC offset."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace('Z', '+00:00'))
    except ValueError:
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone().replace(tzinfo=None)
    return parsed


def _time_key(value):
    parsed = _stamp(value)
    return ((parsed.year, parsed.month, parsed.day, parsed.hour, parsed.minute,
             parsed.second, parsed.microsecond) if parsed else None)


def _newest(rows, field, id_field):
    return max(rows, key=lambda r: (_time_key(r.get(field)) or (), r.get(id_field) or 0)) if rows else None


def _owned(item, kind, id_field, collection):
    ids = {mid.split(':', 1)[1] for mid in item.get('member_ids', [])
           if mid.startswith(kind + ':')}
    return [r for r in item.get('view', {}).get(collection, []) if str(r.get(id_field)) in ids]


def normalize_query(channel=None, source=None, days=14):
    if isinstance(days, bool) or not isinstance(days, int) or not 0 <= days <= 36500:
        raise AllError('processing_query_invalid', 'Invalid history interval', 422)
    if channel is not None and not isinstance(channel, str):
        raise AllError('processing_query_invalid', 'Invalid channel', 422)
    if source is not None and not isinstance(source, str):
        raise AllError('processing_query_invalid', 'Invalid source', 422)
    return {'channel': sorted({part.strip() for part in (channel or '').split(',') if part.strip()}),
            'source': source or '', 'days': days, 'order': 'stored_local_newest',
            'presentation_version': PRESENTATION_VERSION}


def _matches(channel, source, query):
    return ((not query['channel'] or channel in query['channel'])
            and (not query['source'] or source == query['source']))


def _in_history(value, cutoff):
    stamp = _stamp(value)
    return stamp is None or stamp >= cutoff


def _thread_index(items):
    messages = {}
    for item in items:
        for message in item.get('view', {}).get('messages', []):
            messages[message['MessageId']] = message
    threads = {}
    for message in messages.values():
        if message.get('ConversationId'):
            threads.setdefault(message['ConversationId'], []).append(message)
    return threads


def message_row(message, item, threads, now, *, full=False, leads=frozenset()):
    """The existing All status presentation, from the same captured inventory.

    NeedsYou here remains the legacy display chip, not canonical eligibility/read
    state. Bare-conversation reply presentation retains the existing feed contract;
    it does not create membership or claim account-scoped chain completion.
    """
    view = item['view']
    mid, tid = message['MessageId'], message.get('TaskId')
    task = next((t for t in view.get('tasks', []) if t['TaskId'] == tid), {})
    reviews = [r for r in view.get('reviews', []) if r.get('MessageId') == mid]
    review = max(reviews, key=lambda r: r['ReviewId']) if reviews else {}
    routes = [r for r in view.get('routes', []) if r.get('MessageId') == mid]
    # A JOIN THE MAIL HAS LEFT IS NOT ITS REASON (2026-10-28): a mail the router attached to a closed task went back to the feed
    # when the owner pressed Not a task on it, and its FYI row still said "same conversation thread as TQ-n, which was closed"
    # about a task that was gone. The attach - and the queue entry it settled - speak for a task the mail is no longer on.
    left = [r['RouteId'] for r in routes if r.get('Decision') == 'attach' and (tid is None or r.get('TaskId') != tid)]   # deleting a task nulls both
    if left: routes = [r for r in routes if r['RouteId'] not in left and not (r.get('Decision') == 'queued' and r['RouteId'] < max(left))]
    route = max(routes, key=lambda r: r['RouteId']) if routes else {}
    thread = threads.get(message.get('ConversationId'), [])
    sent = message.get('SentAt') or ''
    answered = max((m.get('SentAt') or '' for m in thread
                    if message.get('SentAt') is not None and m.get('Status') == 'context'
                    and (m.get('SentAt') or '') > sent), default=None)
    from .autoreply import is_auto
    last = _newest([m for m in thread if m.get('Status') is not None and m.get('Status') != 'skipped' and not is_auto(m)],
                   'SentAt', 'MessageId') or {}
    yours = last.get('Status') == 'context' or last.get('Direction') == 'out'
    decision_at = review.get('DecidedAt') if review.get('DecidedAt') is not None else review.get('CreatedAt')
    sent_unanswered = (review.get('Status') in {'approved', 'edited', 'sent'}
                       and review.get('Kind') is not None and review.get('Kind') != 'action' and not any(
                           m.get('Status') is not None and m.get('Status') not in HIDDEN_MESSAGES
                           and m.get('Direction') != 'out' and decision_at is not None
                           and m.get('SentAt') is not None and m['SentAt'] > decision_at for m in thread))
    active_task = bool(tid) and task.get('Status') not in {'done', 'dropped'}
    theirs = bool(active_task and (yours or sent_unanswered))
    running = [r for r in view.get('runs', []) if r.get('TaskId') == tid and r.get('Status') == 'running']
    needs = review.get('Status') == 'pending' or (
        active_task and not running and (task.get('Kind') != 'note' or (message.get('SentAt') is not None and sent <= now))
        and message.get('Status') is not None and message.get('Status') != 'withdrawn' and answered is None and not theirs)
    row = {key: message.get(key) for key in (
        'MessageId', 'Channel', 'SourceName', 'Subject', 'FromName', 'FromEmail', 'SentAt',
        'ConversationId', 'SourceLink', 'TaskId', 'Direction',
        # what triage named it and what it read the words as trying to make an AI do (message.Danger): the rail and card say both -
        # a phishing mail triage caught wore its own subject and no warning (B3, 2026-10-29)
        'TriageTitle', 'Danger', 'DangerAim',
        # ...and who sent it, as stored (categories.automated): whether a reply is read on it is asked of this row (funnel's `replies`)
        'SenderClass')}
    row.update(IngestedAt=message.get('CreatedAt'), Preview=_preview(message.get('BodyText'), 4000 if full else 400, _wrapper(routes),
                                                                 message.get('OwnText'), leads),
               MsgStatus=message.get('Status'), Title=task.get('Title'), TaskStatus=task.get('Status'), Assignee=task.get('Assignee'),
               Priority=task.get('Priority'), TaskKind=task.get('Kind'), TaskTags=task.get('Tags'),
               NeedsYou=int(needs), ChainSize=sum(m.get('Status') not in {'context', 'history'}
                                                for m in view.get('messages', [])) if tid else 0,
               Decision=route.get('Decision'), RouteReason=route.get('Reason'),
               ReviewId=review.get('ReviewId'), ReviewStatus=review.get('Status'),
               ReviewKind=review.get('Kind'), HasDraft=int(bool(review.get('DraftText'))),
               DraftError=review.get('DraftError'), DraftNeeds=review.get('DraftNeeds'),
               Attachments=sum(a.get('MessageId') == mid for a in view.get('attachments', [])),
               AnsweredAt=answered, TheirTurn=int(theirs))
    workers = [r for r in view.get('worker_attention', [])
               if str(r.get('taskId', r.get('task_id'))) == str(tid)] if tid else []
    working = SHOWN if running else None                 # the name a chip says: Taskuary, never the profile (kinds.shown)
    waiting, line = False, ''
    for worker in workers:
        working = shown_agent(worker)
        waiting, line = waiting or bool(worker.get('waiting')), line or str(worker.get('line') or '')
    if working and active_task:
        row.update(Working=working, AgentWaiting=waiting, AgentLine=line if waiting else '')
        if review.get('Status') != 'pending':
            row['NeedsYou'] = int(waiting)
    if active_task and not working:
        from .funnel import general_not_started, left_by_facts
        task_runs = [r for r in view.get('runs', []) if r.get('TaskId') == tid]
        row['AgentLeft'] = left_by_facts(task.get('Tags'), task_runs)
        row['GeneralNotStarted'] = general_not_started(task, _has_conversation(view, tid), view.get('routes', []))
    # who sent it is the row's stored SenderClass (the verdict's, else the headers') - never a reading of the body
    row['Category'] = category_of({**row, 'SenderClass': message.get('SenderClass')}, team_domains_of(view.get('settings', {})))
    if row.get('Channel') == 'report':
        from .funnel import _FAILED
        row['ReportFailed'] = view.get('report_outcomes', {}).get(row.get('MessageId'),
                                                                bool(_FAILED.search(str(row.get('Subject') or ''))))
    if full:
        row.update(BodyText=message.get('BodyText'), Brief=message.get('Brief'))
    row['Lane'] = row_lane(row)          # after ReportFailed and NeedsYou: the pile's word for this row
    return row


def _muted_candidate(item, row, lane=None):
    """Existing standing rules apply to candidate members in both views."""
    from .funnel import muted, MUTED_LANES
    from .processing_order import feed_band
    try:
        rules = json.loads(item['view'].get('settings', {}).get('funnel_mutes') or '[]')
    except (ValueError, TypeError):
        rules = []
    if not isinstance(rules, list):
        return False
    lane = lane or row_lane(row)
    if lane not in MUTED_LANES:
        return False
    if row.get('ReportFailed'):
        return False
    candidate = {'email': row.get('FromEmail'), 'who': row.get('FromName'),
                 'title': row.get('Subject') or row.get('Title'), 'lane': lane}
    return any(isinstance(rule, dict) and muted(rule, candidate) for rule in rules)


def open_work(item) -> bool:
    "The item holds an open task: on the rail whatever the history window says (Store._rail_selected)."
    return any(t.get('Status') not in ('done', 'dropped') and t.get('SourceRef') != 'assistant:dock' for t in item['view'].get('tasks') or [])


def _generic_target(item, query, cutoff, include_excluded=False, vehicles_only=False):
    # `vehicles_only`: every message this item owns is an assistant VEHICLE, which is never a row of
    # its own - so the task or idea it carries is the item, and generic work is exactly right here.
    if item['view'].get('messages') and not vehicles_only:
        return None  # Hidden or filtered message roots must not reappear as generic work.
    for kind, id_field, collection, stamp_field in (
            ('task', 'TaskId', 'tasks', 'CreatedAt'),
            ('idea', 'IdeaId', 'ideas', 'LastSaid'),
            ('review', 'ReviewId', 'reviews', 'CreatedAt')):
        rows = _owned(item, kind, id_field, collection)
        # A filtered-out message-backed task must not reappear as an unfiltered task.
        if kind == 'task' and item['view'].get('messages') and not vehicles_only:
            continue
        candidates = []
        for entity in rows:
            if kind == 'task' and entity.get('SourceRef') == 'assistant:dock':
                continue  # Existing task-list boundary: persistent application chrome, not work.
            source = str(entity.get('Source') or '')
            # an Advisor idea that became a task is still the Advisor's: it wore the grey "your own note" mark, which
            # nobody could see (the owner, 2026-09-28: "advisor should be more prominent")
            channel = 'assistant' if kind == 'idea' or (kind == 'task' and advisor_task(entity)) else 'own'
            stamp = entity.get(stamp_field) or entity.get('FirstSeen') or entity.get('CreatedAt')
            candidate = {'Subject': entity.get('Title') or entity.get('Text') or entity.get('Reason'),
                         'FromName': entity.get('CreatedBy'), 'Channel': channel}
            lane = 'asked' if kind == 'task' else 'approve' if kind == 'review' else idea_lane(entity)
            if (_matches(channel, source, query) and (_in_history(stamp, cutoff) or (kind == 'task' and open_work(item)))
                    and (include_excluded or not _muted_candidate(item, candidate, lane))):
                candidates.append((entity, stamp, channel, source))
        if candidates:
            entity, stamp, channel, source = max(candidates, key=lambda x: (_time_key(x[1]) or (), x[0][id_field]))
            return kind, entity, stamp, channel, source
    return None


def _degraded(coverage, reconciliation) -> dict:
    """What is NOT in this page, named precisely - the manifest that lets a caller keep reading.

    `missing` is the honest number: entities with no membership row cannot appear as items at all,
    so a page carrying any is INCOMPLETE and the caller must say so or go elsewhere. It counts every
    uncatalogued entity, including ones the query would not have shown anyway, because deciding that
    per entity needs the membership this state is missing - conservative in the safe direction.
    """
    uncatalogued = {kind: n for kind, n in (coverage.get('uncatalogued') or {}).items() if n}
    return {'reason': 'conflicted' if reconciliation.get('status') == 'conflicted' else 'reconciling',
            'missing': sum(uncatalogued.values()), 'uncatalogued': uncatalogued,
            'conflicts': (reconciliation.get('conflicts') or [])[:20],
            'dirty_generation': reconciliation.get('dirty_generation'),
            'reconciled_generation': reconciliation.get('reconciled_generation')}


TOMBSTONE, ROWS_ASKED = 'tombstone', 4
_ROWS = {}                # what was asked -> {item_id: (what its row was made from, when, until when it holds, the row)} (compact_inventory)


def _until(item, query, now):
    "How long the item's row stands with nothing written: until something in the window leaves it, a note's time comes or a deferral ends."
    view, days = item.get('view') or {}, timedelta(days=query['days'])
    if (view.get('processing_read') or {}).get('deferrals') or any(t.get('Kind') == 'note' for t in view.get('tasks') or ()): return now
    ends = [at + days for k, fields in (('messages', ('CreatedAt',)), ('tasks', ('CreatedAt',)), ('reviews', ('CreatedAt',)),
                                        ('ideas', ('LastSaid', 'FirstSeen', 'CreatedAt'))) for r in view.get(k) or () for f in fields if (at := _stamp(r.get(f)))]
    return min((e for e in ends if e >= now), default=datetime.max)


def _compact(item, query, include_excluded, now, cutoff, threads, leads):
    "One item's compact row - TOMBSTONE for one with no members left, None for one that is not presented. What it returns is kept: read, never written."
    members = item.get('member_ids', [])
    if not members:
        return TOMBSTONE
    view = item['view']
    # an Assistant digest post is only the container for its ideas, which are roots of their own; in both
    # views it is not presented (the duplicate-Assistant regression of 2026-09-04, back on 2026-09-06)
    from .funnel import _assistant_wrapper
    shown = [m for m in view.get('messages', []) if m.get('Status') not in HIDDEN_MESSAGES and not _assistant_wrapper(m)]
    live = open_work(item)          # ...its messages are its task's, however old (open_work)
    candidates = [m for m in shown if _matches(m.get('Channel'), m.get('SourceName'), query)
                  and (live or _in_history(m.get('CreatedAt'), cutoff))]
    if (view.get('processing_read') or {}).get('active') and not include_excluded:
        candidates = [m for m in candidates if not _muted_candidate(
            item, message_row(m, item, threads, now.strftime('%Y-%m-%d %H:%M:%S'), leads=leads))]
    # an auto-reply never speaks for the item (autoreply.py) - one already filed on a task spoke for it, and the card
    # read "This is an out-of-office auto-reply" over an urgent ask (2026-09-25)
    from .autoreply import is_auto
    message = _newest([m for m in candidates if not is_auto(m)] or candidates, 'SentAt', 'MessageId')
    if message:
        legacy = message_row(message, item, threads, now.strftime('%Y-%m-%d %H:%M:%S'), leads=leads)
        target = {'kind': 'message', 'id': message['MessageId']}
        title = message.get('Subject') or legacy.get('Title') or 'Message'
        from .triage import person_name         # ...the sender as they are called: Outlook's "Blake, Erin at Partner Co" is Erin Blake
        actor, stamp = person_name(message.get('FromName')) or message.get('FromName') or message.get('FromEmail') or '', message.get('SentAt') or message.get('CreatedAt')
        channel, source, status = message.get('Channel') or '', message.get('SourceName') or '', message.get('Status') or ''
        channel = task_mark(view.get('tasks', []), view.get('messages', [])) or channel
        preview, category = legacy['Preview'], legacy['Category']
    else:
        generic = _generic_target(item, query, cutoff, vehicles_only=not shown,
                                  include_excluded=include_excluded or not (view.get('processing_read') or {}).get('active'))
        if not generic:
            return None
        kind, entity, stamp, channel, source = generic
        id_field = {'task': 'TaskId', 'idea': 'IdeaId', 'review': 'ReviewId'}[kind]
        target = {'kind': kind, 'id': entity[id_field]}
        title = entity.get('Title') or entity.get('Subject') or entity.get('Text') or entity.get('Reason') or kind.title()
        # an idea is the assistant's own word; idea rows carry no author field, and the fallback read "unknown"
        actor, status = (entity.get('CreatedBy') or ('Advisor' if kind == 'idea' else '')), entity.get('Status') or ''
        preview = str(entity.get('Summary') or entity.get('Text') or entity.get('Reason') or '')[:400]
        category = 'todo' if kind == 'task' else kind
        open_task = kind == 'task' and status in ('open', 'in_progress', 'waiting')
        legacy = {'Channel': channel, 'SourceName': source, 'Subject': str(title)[:240],
                  'SentAt': stamp, 'IngestedAt': entity.get('CreatedAt') or entity.get('FirstSeen'),
                  'Preview': preview, 'MsgStatus': status, 'Category': category,
                  'Lane': ('queued' if str(entity.get('Assignee') or '').startswith('agent:') else 'asked') if open_task
                          else 'approve' if kind == 'review' else idea_lane(entity) if kind == 'idea' else 'fyi'}
        # ...and the verdict that chose that lane, in words, so the pane under it can say why
        if kind == 'idea' and (reason := idea_reason(entity)): legacy['RouteReason'] = reason
        # ...and for a task, the LIVE AGENT's word, exactly as a message-backed row takes it above. A task
        # with no message - the owner's own todo, a Board card - read `queued` ("waiting to start") over a
        # agent that was mid-turn, and still `queued` once it stopped on a question (measured 2026-09-20);
        # the pile beside it said "the agent asked you", so one item wore two words.
        if kind == 'task':
            tid = entity.get('TaskId')
            legacy.update(TaskId=tid, Title=entity.get('Title'), TaskStatus=status, Assignee=entity.get('Assignee'), TaskKind=entity.get('Kind'))
            workers = [w for w in view.get('worker_attention', []) if str(w.get('taskId', w.get('task_id'))) == str(tid)]
            running = [r for r in view.get('runs', []) if r.get('TaskId') == tid and r.get('Status') == 'running']
            working = SHOWN if running else None
            waiting, line = False, ''
            for w in workers:
                working = shown_agent(w)
                waiting, line = waiting or bool(w.get('waiting')), line or str(w.get('line') or '')
            if working and open_task:
                legacy.update(Working=working, AgentWaiting=waiting, AgentLine=line if waiting else '', NeedsYou=int(waiting),
                              Lane='blocked' if waiting else 'working')
    counts = {kind: sum(mid.startswith(prefix + ':') for mid in members) for kind, prefix in (
        ('messages', 'message'), ('tasks', 'task'), ('ideas', 'idea'), ('reviews', 'review'))}
    counts.update(members=len(members), attachments=len(view.get('attachments', [])))
    if (view.get('processing_read') or {}).get('active'):
        from .processing_reads import state
        read = state(item, now)
        active_tasks = {t['TaskId'] for t in view.get('tasks', []) if t.get('Status') not in ('done', 'dropped')}
        working = bool((legacy.get('Working') and legacy.get('TaskStatus') not in ('done', 'dropped'))
                       or any(w.get('taskId') in active_tasks for w in view.get('worker_attention', []))
                       or any(r.get('TaskId') in active_tasks and r.get('Status') == 'running' for r in view.get('runs', [])))
        legacy.update(Unread=int((read['unread'] and not read.get('deferred')) or working), Deferred=bool(read.get('deferred')),
                      DeferUntil=read.get('defer_until'), FunnelKey='processing:' + item['item_id'])
    return {'item_id': item['item_id'], 'member_ids': list(members),
            'display_message_ids': [m['MessageId'] for m in candidates],
            'context_revision': item['context_revision'], 'view_revision': item['view_revision'],
            'activity_at': stamp if _stamp(stamp) else None,
            'activity_basis': 'stored_local_wall_clock' if _stamp(stamp) else 'unknown',
            'title': str(title)[:240], 'actor': str(actor)[:240], 'preview': preview,
            'channel': channel, 'source': source, 'category': category, 'status': status,
            'counts': counts, 'open_target': target, 'row': legacy}


def compact_inventory(snapshot, query, *, include_excluded=False, degraded_ok=False, keep=None, leads=None):
    """`keep`: compact only the items it accepts. The thread index is still taken from EVERY item - a row
    reads its conversation across roots - so a kept item's row is byte-for-byte what the whole pass gives it.
    `leads`: stamped_leads of the snapshot, when the caller already counted them (also from EVERY item)."""
    coverage = copy.deepcopy(snapshot['coverage'])
    reconciliation = coverage.get('processing_reconciliation') or {}
    if (reconciliation.get('pending', True) or reconciliation.get('status') == 'conflicted'
            or any(coverage.get('uncatalogued', {}).values())):
        # REFUSING IS NOT A DEGRADED MODE. This raised 409 with no rows, so a `conflicted` census -
        # which persists until somebody resolves it, and which wait_settled deliberately does not
        # wait out - meant the canonical All served NOTHING, and every page fell back to the legacy
        # /api/feed. A page that says what it is missing is more useful than no page: the caller
        # reads `coverage.degraded` and decides (the owner, 2026-09-15).
        if not degraded_ok:
            raise AllError('processing_coverage_pending', 'All items are not ready yet', coverage=coverage)
        coverage['degraded'] = _degraded(coverage, reconciliation)
    now = _stamp(snapshot['as_of'])
    if now is None:
        raise AllError('processing_query_invalid', 'Invalid snapshot time', 422)
    cutoff = now - timedelta(days=query['days'])
    threads = _thread_index(snapshot['items'])
    leads = stamped_leads(snapshot['items']) if leads is None else leads
    rows, hidden, tombstones = [], 0, 0
    # ...A ROW IS MADE AGAIN ONLY WHERE WHAT IT IS MADE FROM MOVED (2026-12-31: every write made all ~2,000 again, a third of a rail's rebuild):
    # its item's view (view_revision is the hash of all of it), its conversations, the banner lines and the question asked - and where the
    # clock alone can change it (_until), only until then
    kept, asked = _ROWS.setdefault(ask := _json([query, include_excluded]), {}), set()
    for item in snapshot['items']:
        if keep is not None and not keep(item): continue
        asked.add(item['item_id'])
        made = (item['view_revision'], item['context_revision'], leads, [threads.get(c) for m in item.get('view', {}).get('messages', ()) if (c := m.get('ConversationId'))])
        got = kept.get(item['item_id'])
        if got is None or got[0] != made or not got[1] <= now < got[2]:
            got = kept[item['item_id']] = (made, now, _until(item, query, now), _compact(item, query, include_excluded, now, cutoff, threads, leads))
        if got[3] == TOMBSTONE: tombstones += 1
        elif got[3] is None: hidden += 1
        else: rows.append(got[3])
    if keep is None:                       # ...a whole pass keeps its own rows and no more, and the few questions last asked
        for gone in kept.keys() - asked: kept.pop(gone, None)
        while len(_ROWS) > ROWS_ASKED: _ROWS.pop(next((k for k in list(_ROWS) if k != ask), None), None)
    rows.sort(key=lambda row: (0, tuple(-v for v in _time_key(row['activity_at'])), row['item_id'])
              if _time_key(row['activity_at']) else (1, (), row['item_id']))
    today = [row for row in rows if (_stamp(row['activity_at']) or datetime.min).date() == now.date()]
    return rows, coverage, {'total': len(rows),
                            'canonical_roots': coverage.get('canonical_item_count', len(snapshot['items'])),
                            'tombstones': tombstones, 'not_presented': hidden,
                            'today': len(today), 'today_info': sum(r['category'] == 'info' for r in today),
                            'today_promo': sum(r['category'] == 'promo' for r in today),
                            'today_ignored': sum(r['status'] == 'ignored' for r in today)}



# AT MOST ONE CENSUS PER CENSUS_EVERY WHILE MAIL IS LANDING (2026-10-28): every census-input write - a message filed, then triaged,
# then put on its task - asked for a census of its own, ~1 s each on a real mailbox, back to back. A write that no census reads
# still settles on the next tick. A census waits for its inputs to hold still for one tick (a census read while they move is
# planned again - store.reconcile_processing_membership) and for CENSUS_EVERY since the last one began, and never longer than
# CENSUS_EVERY after it was first due: a burst is counted once, and a new message still reaches the rail within ~2 s.
# ...and it is OFF (0) by default, measured: every pile read waits for the census to settle (wait_settled), so holding the
# census back held the pile back with it - p50 0.6 s with no wait, 1.1 s at 1 s, 1.5 s at 2 s, on a copy of a real store with
# mail landing every 3 s. With the census read and planned off the writer (store._census_plan) a back-to-back census costs CPU, not
# the lock: 2 s of writer lock in 30 s with no wait, against 9-15 s before. Set it when nothing reads the rail while mail lands.
CENSUS_EVERY = 0.0
WHOLE_EVERY = 600.0      # seconds between looks that what the cut censuses left is what a full one would (store.processing_membership_whole)


class MembershipWorker:
    """One explicitly owned reconciliation loop; external SQL writes also wake All."""
    def __init__(self, store, *, interval=0.25, notify=None, census_every=None):
        self.store, self.interval, self.notify = store, interval, notify
        self.census_every = CENSUS_EVERY if census_every is None else census_every
        self.stop, self.wake = threading.Event(), threading.Event()
        self.thread = None
        self.census_at = None       # monotonic: when the last census began
        self.due_since, self.due_gen = None, None   # since when one has been due, and the generation it saw last tick
        self.whole_at, self.whole, self.moved = time.monotonic(), None, False   # when the whole was last looked at, on which thread, a census since

    def reconcile(self):
        state = self.store.processing_reconcile_status()
        if state['dirty_generation'] <= state['attempted_generation']:
            return
        due = getattr(self.store, 'processing_census_due', None) if self.census_every else None
        gen = due() if due is not None else None
        if gen is not None:
            now = time.monotonic()
            if self.due_since is None: self.due_since = now
            moving, self.due_gen = gen != self.due_gen, gen
            soon = self.census_at is not None and now - self.census_at < self.census_every
            if (soon or moving) and now - self.due_since < self.census_every: return
            self.census_at, self.due_since = now, None
        result, self.moved = self.store.reconcile_processing_membership(), True
        if self.notify:
            self.notify(result)

    def look_whole(self):
        "The whole looked at on a thread of its own, where a census ran since the last look: seconds on a big home, and every read waits on this one."
        if not self.moved or time.monotonic() - self.whole_at < WHOLE_EVERY or self.whole and self.whole.is_alive(): return
        def look():
            try: self.store.processing_membership_whole()
            except Exception as exc: logger.warning(f'processing membership was not looked at whole: {exc}')
        self.whole_at, self.moved = time.monotonic(), False
        self.whole = threading.Thread(target=look, name='processing-whole', daemon=True); self.whole.start()

    def start(self):
        def run():
            # the grouping rule changed (an idea joins its task): every existing install reconciles once.
            # The setting is in PROCESSING_DIRTY_SETTINGS, so writing it is what makes the loop below work.
            try:
                if self.store.get_setting('processing_membership_rules') != MEMBERSHIP_RULES:
                    self.store.set_setting('processing_membership_rules', MEMBERSHIP_RULES, 'system')
            except Exception as exc: logger.warning(f'processing membership rule stamp failed: {exc}')
            while not self.stop.is_set():
                try:
                    self.reconcile(); self.look_whole()
                except Exception as exc:
                    logger.warning(f'processing membership refresh failed: {exc}')
                    # ...A FAILING TICK BACKS OFF, and a reader's kick does not cut that short - it would retry a broken store as fast as
                    # the rail asks (only stop ends the wait)
                    if self.stop.wait(max(self.interval, 5.0)): break
                    continue
                self.wake.wait(self.interval); self.wake.clear()
                if self.stop.is_set(): break
        self.thread = threading.Thread(target=run, name='processing-membership', daemon=True)
        self.thread.start()
        self.store.membership_worker = self       # readers wait for a worker that exists (wait_settled)

    def kick(self): self.wake.set()                      # a reader is waiting on this tick: run it now

    def close(self):
        self.stop.set(); self.wake.set()
        self.store.membership_worker = None
        for t in (self.thread, self.whole):
            if t: t.join()      # Do not close its store or abandon a transaction during shutdown.


@asynccontextmanager
async def membership_lifecycle(store):
    from . import live
    # a tick that reconciled nothing is not news: it made every open Assistant tab force a rebuild
    changed = lambda r: any(r.get(k) for k in ('created_items', 'created_members', 'moved_members', 'retired_members',
                                                'redirected_items', 'created_aliases', 'created_relations', 'retired_relations'))
    worker = MembershipWorker(store, notify=lambda r: changed(r) and live.emit('feed-changed'))
    worker.start()
    try:
        yield
    finally:
        closing = asyncio.create_task(asyncio.to_thread(worker.close))
        try:
            await asyncio.shield(closing)
        except asyncio.CancelledError:
            await closing
            raise


CHAT_WINDOW = 5    # how much conversation opens with an ask before the reader has to ask for more


def item_detail(store, item_id, *, kind=None, local_id=None, view_revision=None, live_state=None):
    """Hydrate exactly the selected member under one read transaction.

    Moving that member to another item is a conflict, not permission to silently
    show another task's draft. Full drafts are hydrated only here, never in leases.
    """
    live_state = None if live_state is None else copy.deepcopy(tuple(live_state))
    with store._processing_read() as cur:
        state = store._processing_reconcile_status_cursor(cur)
        if state['pending']:
            raise AllError('processing_coverage_pending', 'Membership is being reconciled; refresh All')
        resolved = store._processing_follow(cur, str(item_id))
        if not resolved:
            raise AllError('processing_item_missing', 'Item no longer exists', 404)
        item = store._processing_snapshot_cursor(cur, resolved, live_state=live_state)
        members = item.get('member_ids', [])
        if kind is None:
            target = next((mid for prefix in ('message:', 'task:', 'idea:', 'review:')
                           for mid in members if mid.startswith(prefix)), None)
            if not target:
                raise AllError('processing_item_missing', 'Item has no current members', 404)
            kind, local_id = target.split(':', 1)
        if kind not in {'message', 'task', 'idea', 'review'}:
            raise AllError('processing_query_invalid', 'Unknown detail target', 422)
        try:
            if isinstance(local_id, bool):
                raise ValueError()
            local_id = int(local_id)
        except (TypeError, ValueError):
            raise AllError('processing_query_invalid', 'Invalid detail target', 422) from None
        if f'{kind}:{local_id}' not in members:
            raise AllError('processing_target_moved', 'This item changed; refresh All and select it again')
        view, row = item['view'], None
        if kind == 'message':
            message = next(m for m in view['messages'] if m['MessageId'] == local_id)
            conversation = message.get('ConversationId')
            # Existing thread display compatibility, never an identity merge. Read all stored
            # records for this detail rather than reusing a list's compact preview.
            thread = ([dict(r) for r in cur.execute(
                'SELECT * FROM message WHERE ConversationId=? ORDER BY SentAt,MessageId', (conversation,))]
                if conversation else [message])
            row = message_row(message, item, {conversation: thread} if conversation else {},
                              datetime.now().strftime('%Y-%m-%d %H:%M:%S'), full=True)
            task = next((t for t in view.get('tasks', []) if t['TaskId'] == message.get('TaskId')), None)
            if task:
                tid = message['TaskId']
                checklist = _checklist(task)
                detail = {key: copy.deepcopy(view.get(key, [])) for key in (
                    'messages', 'attachments', 'artifacts', 'routes', 'comments', 'runs')}
                # Projection order is hash-stable, not presentation chronology.
                # ReviewCanvas reverses messages/comments to locate the latest reply/report.
                detail['messages'].sort(key=lambda m: (m.get('SentAt') or '', m['MessageId']))
                for collection, field, descending in (
                        ('comments', 'CommentId', False), ('routes', 'RouteId', False),
                        ('runs', 'RunId', True), ('artifacts', 'ArtifactId', True)):
                    detail[collection].sort(key=lambda r: r[field], reverse=descending)
                detail.update(task={**task, 'ChecklistMd': '\n'.join(
                    f"- [{'x' if i.get('done') else ' '}] {i['text']}" for i in checklist)},
                    ref=f'TQ-{tid:04d}', checklist=checklist,
                    session=next((copy.deepcopy(s) for s in (live_state or ())
                                  if str(s.get('taskId', s.get('task_id'))) == str(tid)), None),
                    session_available=live_state is not None)
                transcript = next((tr for tr in view.get('transcripts', []) if tr['TaskId'] == tid), None)
                detail['transcript'] = ({key: value for key, value in transcript.items() if key != 'TaskId'}
                                        if transcript else None)
            else:
                # THE ROOM IS NOT THE ASK. A chat's conversation id names a ROOM - whatsapp:<jid>
                # is a relationship, not a topic - so handing the whole thread over put 131 lines
                # of a group chat behind one "Budgeting" message (owner, 2026-09-07: "there are
                # not 130 messages related to one topic"). Triage already ruled on which lines are
                # THIS ask (ingest.py: "a chat room is not a task"), and the item's own members
                # are that ruling written down, so they are what the panel opens on. The rest of
                # the room is still one request away on /api/messages/{id}/thread.
                scoped = sorted(copy.deepcopy(view.get('messages') or [message]),
                                key=lambda m: (m.get('SentAt') or '', m['MessageId']))
                # ...but a one-line ask is still part of a conversation. Scoping alone left
                # "Budgeting" as a single bubble with nothing said around it - the owner,
                # 2026-09-07: "now you just cut it off?" - so the lines said immediately BEFORE it
                # come along as context. They are named, not merged: `ask_ids` says which of these
                # this item is about, and the panel recedes the rest rather than passing them off
                # as the ask. (A task's detail is left exactly as it was: it must stay equal to
                # store.task_detail(), and its own messages already are the exchange.)
                own = {m['MessageId'] for m in scoped}
                edge = min((m.get('SentAt') or '', m['MessageId']) for m in scoped)
                # ...but a REPORT is not a conversation. Nobody sent it, each run is self-contained,
                # and its conversation id names the recurring job rather than a topic - so there is
                # nothing to read past. The End of day checkup opened on four earlier days of itself,
                # receded to 58%, with today's below the fold: every bubble on the screen was context
                # (the owner, 2026-09-15: "why does this look so faded?").
                conversational = len(own) < CHAT_WINDOW and message.get('Channel') != 'report'
                lead = ([m for m in thread if m['MessageId'] not in own
                         and (m.get('SentAt') or '', m['MessageId']) < edge][len(own) - CHAT_WINDOW:]
                        if conversational else [])
                detail = {'task': None, 'messages': [dict(m) for m in lead] + scoped,
                          'ask_ids': sorted(own), 'comments': [], 'runs': [],
                          'attachments': view.get('attachments', []),
                          'routes': [r for r in view.get('routes', []) if r.get('MessageId') == local_id]}
            # ...and how much of the conversation is STILL not on screen, so the panel can offer it
            # rather than pretending the ask is all there ever was.
            detail['thread_total'] = len(thread)
            # ReviewCanvas's first pending draft is an action target. Bind it to this message,
            # especially when a source filter selects an older member of a shared task.
            detail['reviews'] = sorted((r for r in view.get('reviews', []) if r.get('MessageId') == local_id),
                                       key=lambda r: r['ReviewId'], reverse=True)
        else:
            collection, id_field = {'task': ('tasks', 'TaskId'), 'idea': ('ideas', 'IdeaId'),
                                    'review': ('reviews', 'ReviewId')}[kind]
            entity = next(r for r in view[collection] if r[id_field] == local_id)
            title = entity.get('Title') or entity.get('Subject') or (f'Review {local_id}' if kind == 'review' else 'Idea')
            body = entity.get('Summary') or entity.get('Text') or entity.get('Reason') or ''
            if kind == 'review':
                review_text = entity.get('FinalText') if entity.get('FinalText') is not None else entity.get('DraftText')
                if review_text:
                    body += ('\n\n' if body else '') + review_text
            links = []
            if kind == 'task':
                links.append({'kind': 'task', 'id': local_id, 'label': f'Open TQ-{local_id:04d}'})
            for link_kind, field in (('task', 'TaskId'), ('message', 'MessageId')):
                if kind != link_kind and entity.get(field):
                    links.append({'kind': link_kind, 'id': entity[field], 'label': f'Open {link_kind}'})
            detail = {'title': title, 'body': body, 'status': entity.get('Status') or '',
                      'checklist': _checklist(entity) if kind == 'task' else [],
                      'history': [{'at': c.get('CreatedAt'), 'actor': c.get('Author') or c.get('Actor') or '',
                                   'text': c.get('Body') or c.get('Text') or ''}
                                  for c in view.get('comments', [])], 'links': links}
        result = {'item_id': resolved, 'context_revision': item['context_revision'],
                  'view_revision': item['view_revision'], 'requested_view_revision': view_revision,
                  'view_changed': view_revision is not None and view_revision != item['view_revision'],
                  'open_target': {'kind': kind, 'id': local_id}, 'row': row, 'detail': detail}
        result['detail_revision'] = _digest(result)
        return result


def _checklist(task):
    try:
        items = json.loads(task.get('Checklist') or '[]')
    except (TypeError, ValueError):
        return []
    return [i for i in items if isinstance(i, dict) and i.get('text')] if isinstance(items, list) else []
