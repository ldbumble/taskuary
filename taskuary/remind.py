"""Remind me: an open task put away until a day, then back on the work rail that morning.

The owner, 2026-09-25: Tomorrow and Later are gone - Next on open work comes back after a few hours - and
"bring this back in two weeks" is a date on the TASK. Until it, the task is Upcoming (the Tasks tab's own
filter) and off the rail and the walk; on the day it is back at MORNING, saying it was asked for. One
road for the task page's picker, the Assistant's tool (task.defer) and the typed words.
"""
import re, threading
from datetime import datetime, timedelta
from loguru import logger
from . import turnend

MORNING = '07:00:00'
NONE_WORDS = ('', 'none', 'never', 'clear', 'off', 'no')
# the PROTOCOL token for "after my meetings": the model maps whatever she said ("once my calls are done") to it and the
# chip sends it - five exact phrasings used to be the only ones that worked (the owner, 2026-10-11: "everything should be ai")
AFTER_MEETINGS = 'after_meetings'


_SOON = re.compile(r'(?:in\s+)?(\d+|a|an|one|two|three|four|half an?)\s+(hour|hr|minute|min)s?')
_ISO = re.compile(r'\d{4}-\d{2}-\d{2}[t ]\d{2}:\d{2}(?::\d{2}(?:\.\d{3}|\.\d{6})?)?(?:z|[+-]\d{2}:\d{2})?')
ZONES = {'e': 'America/New_York', 'c': 'America/Chicago', 'm': 'America/Denver', 'p': 'America/Los_Angeles', 'u': 'UTC', 'g': 'UTC'}
_ZONED = re.compile(r'(.*(?:\d\s*(?:am|pm|a\.m\.|p\.m\.)|\d:\d{2}))\s*\(?((?:eastern|central|mountain|pacific)(?: (?:standard |daylight )?time)?|[ecmp][sd]?t|utc|gmt)\)?')
_BARE_TIME = re.compile(r'(?:at\s+)?(?:\d{1,2}(?::\d{2})?\s*(?:am|pm|a\.m\.|p\.m\.)|\d{1,2}:\d{2})')


def parse(until, now: datetime = None) -> str | None:
    """'2026-10-09', '2 weeks', '3 days', 'tomorrow', 'monday' -> 'YYYY-MM-DD 07:00:00'; None clears it. Later TODAY
    takes a time - 'today 3pm', '3pm', 'in 2 hours' (the owner could only pick tomorrow, 2026-10-06). Raises ValueError
    for anything else, for a day already gone, and for a time today that has passed."""
    now = now or datetime.now()
    s = str(until or '').strip().lower()
    if s in NONE_WORDS: return None
    # A TIME SAID WITH ITS ZONE ("December 24, 2026 at 3:31 AM Eastern" - his agent's check-back, 2026-12): read there, kept as this computer's
    if m := _ZONED.fullmatch(s):
        from zoneinfo import ZoneInfo
        z = ZoneInfo(next(v for k, v in ZONES.items() if m[2].startswith(k)))
        at = datetime.fromisoformat(parse(m[1], now.astimezone(z).replace(tzinfo=None))).replace(tzinfo=z).astimezone(now.tzinfo).replace(tzinfo=None)
        return f"{at:%Y-%m-%d %H:%M:%S}"
    from .agenttools import echo                # ...the value bounded and its cut marked, so the way on is never what a length cut takes
    unreadable = f'"{echo(until)}" is not a day I can read - say a date (2026-10-09, 9 October), "in 2 weeks" or "today 3pm"'
    # AN ISO TIME IS READ AS ONE, its offset an offset (walk 18): "2026-11-27T08:00:00-05:00" met the free-text time rule below, which took
    # the "-05:00" for the hour - every check-back an agent set with an offset stood at 5 AM. A time with no offset is local already
    if _ISO.fullmatch(s):
        try: at = datetime.fromisoformat(s.upper().replace('Z', '+00:00'))
        except ValueError: raise ValueError(unreadable) from None
        if at.tzinfo: at = at.astimezone().replace(tzinfo=None)
        if at <= now: raise ValueError('that time has already gone - pick a later one')
        return f"{at:%Y-%m-%d %H:%M:%S}"
    if m := _SOON.fullmatch(s):
        n = {'a': 1, 'an': 1, 'one': 1, 'two': 2, 'three': 3, 'four': 4}.get(m.group(1)) or (0.5 if m.group(1).startswith('half') else int(m.group(1)))
        if not n: raise ValueError(unreadable)
        back = (now + timedelta(**{'hours' if m.group(2).startswith('h') else 'minutes': n})).replace(second=0, microsecond=0)
        return f"{back:%Y-%m-%d %H:%M:%S}"
    if _BARE_TIME.fullmatch(s): s = 'today ' + re.sub(r'^at\s+', '', s)
    # a time on the end keeps its hour: "tomorrow 9am" was the whole phrase and nothing matched it (2026-10-06)
    at, timed = MORNING, False
    if t := re.fullmatch(r'(.+?)\s*(?:,|\bat\b)?\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)|(.+?)\s*(?:,|\bat\b)?\s*(\d{1,2}):(\d{2})', s):
        g = t.groups()
        s, h, mi, half = (g[0], int(g[1]), int(g[2] or 0), g[3]) if g[0] else (g[4], int(g[5]), int(g[6]), None)
        if half and not 1 <= h <= 12: raise ValueError(unreadable)
        if half: h = h % 12 + (12 if half.startswith('p') else 0)
        if not (0 <= h < 24 and 0 <= mi < 60): raise ValueError(unreadable)
        at, timed = f'{h:02d}:{mi:02d}:00', True
    s = re.sub(r'\s+(morning|in the morning)$', '', s.strip())
    s = re.sub(r'^(?:on|next|this|coming)\s+', '', s)
    m = re.fullmatch(r'(\d{4}-\d{2}-\d{2})(?:[ t].*)?', s)
    if (named := _named(s, now)) is not None: day = named
    elif m:
        try: day = datetime.strptime(m.group(1), '%Y-%m-%d')
        except ValueError: raise ValueError(unreadable) from None     # 2026-02-30 has the shape, not the day
    elif s == 'today': day = now
    elif s == 'tomorrow': day = now + timedelta(days=1)
    elif m := re.fullmatch(r'(?:in\s+)?(\d+|a|an|one|two|three|four)\s+(day|week|month)s?', s):
        n = {'a': 1, 'an': 1, 'one': 1, 'two': 2, 'three': 3, 'four': 4}.get(m.group(1)) or int(m.group(1))
        day = now + timedelta(days=n * {'day': 1, 'week': 7, 'month': 30}[m.group(2)])
    elif s.rstrip('s') in DAYS:
        ahead = (DAYS.index(s.rstrip('s')) - now.weekday()) % 7 or 7
        day = now + timedelta(days=ahead)
    else: raise ValueError(unreadable)
    if day.date() < now.date(): raise ValueError('that day has gone - pick today with a time, or a day after today')
    if day.date() == now.date():
        if not timed: raise ValueError('say a time later today ("today 3pm"), or pick a day after today')
        if f"{day:%Y-%m-%d} {at}" <= f"{now:%Y-%m-%d %H:%M:%S}": raise ValueError('that time has already gone today - pick a later one')
    return f"{day:%Y-%m-%d} {at}"

DAYS = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')
MONTHS = ('january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december')
_WD = r'(?:(mon|tue|wed|thu|fri|sat|sun)[a-z]*\.?,?\s+)?'
_MON, _DAY = r'([a-z]{3,9})\.?', r'(\d{1,2})(?:st|nd|rd|th)?'
_DMY = re.compile(_WD + _DAY + r'\s+(?:of\s+)?' + _MON + r'(?:,?\s+(\d{4}))?')
_MDY = re.compile(_WD + _MON + r'\s+' + _DAY + r'(?:,?\s+(\d{4}))?')

def _named(s: str, now: datetime) -> datetime | None:
    """A day by its month's name, as people write one - "Thursday 26 November", "Nov 26", "the 3rd of December 2026", "Fri, Dec 4": the
    walk, 2026-11-24, an agent promised "Thursday 26 November" and it was no day this read. With no year it is the next such day; a weekday
    that is not that date's is said back, never guessed past. None where `s` is no such form."""
    s = re.sub(r'^the\s+', '', s)
    if m := _DMY.fullmatch(s): wd, d, mon, y = m.groups()
    elif m := _MDY.fullmatch(s): wd, mon, d, y = m.groups()
    else: return None
    if not (n := next((i for i, x in enumerate(MONTHS, 1) if x.startswith(mon)), 0)): return None
    try: day = datetime(int(y) if y else now.year, n, int(d))
    except ValueError: raise ValueError(f'{MONTHS[n - 1].title()} has no day {d} - say the date again') from None
    if not y and day.date() < now.date(): day = day.replace(year=now.year + 1)
    if wd and DAYS[day.weekday()][:3] != wd:
        raise ValueError(f'{day.day} {day:%B %Y} is a {DAYS[day.weekday()].title()}, not a {next(x for x in DAYS if x.startswith(wd)).title()} - say which day you mean')
    return day


def clock(at: datetime) -> str: return f"{at.hour % 12 or 12}:{at.minute:02d}"


def when(remind_at, now: datetime = None) -> str:
    """'Thu 9 Oct' - the day as the page and the receipt say it; 'today at 2:35' for a reminder later today."""
    try: d = datetime.strptime(str(remind_at)[:10], '%Y-%m-%d')
    except ValueError: return str(remind_at or '')
    if d.date() == (now or datetime.now()).date():
        try: return f"today at {clock(datetime.strptime(str(remind_at)[:16], '%Y-%m-%d %H:%M'))}"
        except ValueError: return 'today'
    return f"{d:%a} {d.day} {d:%b}"


# ── after your meetings: the calendar's busy blocks, where a calendar is connected ────────
GAP_MIN, AFTER_MIN = 10, 5      # meetings this close are one run; back this long after the run ends


def busy_run(events: list, at: datetime, ahead: bool = False):
    """(end, last start) of the run of meetings `at` falls in - or, `ahead`, the next run starting later that same day.
    Meetings closer than GAP_MIN count as one run: nobody does a task in the eight minutes between two calls."""
    def dt(s):
        try: return datetime.strptime(str(s or '')[:16].replace('T', ' '), '%Y-%m-%d %H:%M')
        except ValueError: return None
    spans = sorted((a, b) for a, b in ((dt(e.get('start')), dt(e.get('end'))) for e in events or [] if not e.get('all_day')) if a and b and b > a)
    end = last = None
    for a, b in spans:
        if end is None:
            if a <= at < b or (ahead and at <= a and a.date() == at.date()): end, last = b, a
        elif a <= end + timedelta(minutes=GAP_MIN): end, last = max(end, b), a
        else: break
    return (end, last) if end else None


def agenda(store) -> list:
    """Today's meetings as already read - never a live calendar call in front of a press (assistant._agenda)."""
    from .assistant import _agenda
    try: return _agenda(store, block=False)
    except Exception as e:
        logger.debug(f'no calendar for the reminder: {e}'); return []


def after_meetings(store, now: datetime = None) -> dict | None:
    """The next free moment after the meetings in front of the owner today - {'until', 'label', 'says'} - or None when
    the calendar shows none (or no calendar is connected). What the picker and the Assistant offer as "after your 2:00"."""
    now = now or datetime.now()
    run = busy_run(agenda(store), now, ahead=True)
    if not run: return None
    back = run[0] + timedelta(minutes=AFTER_MIN)
    if back.date() != now.date(): return None
    return {'until': f"{back:%Y-%m-%d %H:%M}", 'label': f"After your {clock(run[1])}",
            'says': f"You're in meetings until {clock(run[0])}. I'll bring it back at {clock(back)}."}


def waiting(task: dict, now: datetime = None) -> bool:
    """Put away and not due yet - Upcoming, off the rail."""
    r = str((task or {}).get('RemindAt') or '')
    return bool(r) and (task or {}).get('Status') not in ('done', 'dropped') and r > f"{now or datetime.now():%Y-%m-%d %H:%M:%S}"


class AgentOpen(ValueError):
    """No longer raised - Remind me acts whatever its agent is doing (rest). Kept for the phone's `except`, which names it."""


# REMIND ME WORKS LIKE SEND (the owner, 2026-11-10: "remind me should be like send. it will show on the card what happened. but yes it should
# show reminded for now and closing for now"): it was refused while an agent's session was open, pointing at a stop button that is gone. Now
# the reminder is set and the task's agent is put to rest by the roads that already do it - a turn at work stopped as the x stops it, the
# session then idled out quietly (general.idle_out: its conversation kept, the next line starts it again); its line in the chat says so
REST_WAIT = 10.0
def rest(store, tid: int) -> None:
    "Task `tid`'s agent put to rest in the background: its turn stopped (the x's road), then its session idled out (the idle road)."
    import threading, time
    from . import general, terminal as term
    def go():
        end, of = time.time() + REST_WAIT, lambda: general.session_for(tid) or term.session_for(tid)
        # ...a start still on its way (turnend.starting) is put to rest once its turn is up: pressed in the seconds an agent took to come up, the
        # press found no session and the turn it was started for ran on (the audit, 2026-11-10)
        while turnend.starting(store, tid) and not getattr(of(), 'busy', False) and time.time() < end: time.sleep(0.1)
        live = of()
        if not live or not getattr(live, 'alive', False): return
        chat = live is general.session_for(tid)
        if not (chat or term.is_acp(live)): return live.write('\x1b')     # a terminal's turn stops on its CLI's own key; it rests at its prompt
        if live.busy: live.stop() if chat else live.cancel()
        while live.busy and time.time() < end: time.sleep(0.1)
        live.idle_out(time.time() + general.idle_for() + 1)
    def safe():
        try: go()
        except Exception as e: logger.debug(f'task {tid}: its agent was not put to rest after Remind me - {e}')
    threading.Thread(target=safe, daemon=True, name=f'remind-rest-{tid}').start()


def set_reminder(store, tid: int, until, actor: str = 'owner', agent: bool = False) -> dict:
    """Put the task away until `until` (or bring it back now with none). The receipt says when it comes back. `agent`: the task's own
    agent sets it on the owner's word (its remind tool) - the session asking is the one open, so it is no reason to refuse."""
    t = store.get_task(tid)
    if not t: raise ValueError('task not found')
    if t.get('Status') in ('done', 'dropped'):
        from .failures import Closed
        raise Closed(tid, 'that task is done - reopen it first')
    # "after my meetings" is the calendar's to answer; with no meetings in front of her there is nothing to wait for
    if str(until or '').strip().lower() == AFTER_MEETINGS:
        free = after_meetings(store)
        if not free:
            from . import calendar
            # with no calendar to read, "your calendar shows no more meetings" was a claim about a calendar nobody connected (2026-10-18)
            if not calendar.reachable(store): raise ValueError('no calendar is connected, so I cannot see your meetings - say a time ("today 3pm")')
            raise ValueError('your calendar shows no more meetings today - say a time ("today 3pm")')
        until = free['until']
    at, prev = parse(until), t.get('RemindAt') or None
    # ...and its agent at rest, whatever it was doing (rest): its own remind tool sets it from inside its turn, which goes on
    if at and not agent: rest(store, tid)
    # ...one road back at a time: a day set ends a watch (watch.py)
    store.update_task(tid, {'RemindAt': at or '', **({'WatchedAt': '', 'WatchBack': ''} if at and (t.get('WatchedAt') or t.get('WatchBack')) else {})}, actor)
    if at:
        from . import asks
        asks.reminder_set(store, tid)       # said at the door it was set from when it comes due
    store.audit('task', tid, 'remind', actor, detail={'from': prev, 'to': at})
    # a day after it is due is set - she may mean it - but said: the due day brings it back first anyway (B2, 2026-10-11)
    due_at = str(t.get('DueAt') or '')[:10]
    ahead = due_at > f"{datetime.now() + timedelta(days=1):%Y-%m-%d}"       # its "due tomorrow" step is still to come
    warn = (f"That is after it is due ({when(due_at)})" + (' - it comes back the day before it is due.' if ahead else '.')
            if at and due_at and at[:10] > due_at else '')
    return {'taskId': tid, 'remindAt': at, 'when': when(at) if at else '', 'warn': warn}


DUE_NOTE = 'You asked to be reminded about this today.'


def due(store, now: datetime = None) -> int:
    """The morning's reminders, filed on each task as a note - run on every sync. The note is what brings it back:
    it is new activity on the task, so a task put away for longer than the rail looks back still returns, unread.
    The date is cleared with it, so each reminder speaks once."""
    stamp, n = f"{now or datetime.now():%Y-%m-%d %H:%M:%S}", 0
    for t in store._rows("SELECT TaskId, Status FROM task WHERE RemindAt IS NOT NULL AND RemindAt != '' AND RemindAt <= ?", (stamp,)):
        if t.get('Status') not in ('done', 'dropped'):
            store.add_comment(t['TaskId'], 'assistant', 'agent', DUE_NOTE); n += 1
            from . import asks
            try: asks.remind_due(store, t['TaskId'])      # ...and said where it was set: the phone, or the desktop chat
            except Exception as e: logger.warning(f"reminder on {t['TaskId']} not said: {e}")
        store.update_task(t['TaskId'], {'RemindAt': ''}, 'assistant')
    return n


# ── deadlines kept: the day triage read from the mail (triage.DUE), said as it nears ──────
# Triage recorded only urgent yes/no, so "the form is due Friday" was forgotten by Thursday (2026-10-06). The working day before
# it goes to the top of the list; on the day it says so; once it has passed it asks, once. In the app only - the phone
# never speaks first (the owner, 2026-10-02), so none of this reaches a chat she did not open.
STEPS = ('eve', 'today', 'late')


def eve_of(due):
    """The last working day before the due day - a Monday deadline's eve is the Friday, when someone is there to act on it
    (B18, 2026-10-11: counted in calendar days it was warned on the Sunday, or not at all with the PC off)."""
    d = due - timedelta(days=1)
    while d.weekday() >= 5: d -= timedelta(days=1)
    return d


def step(due_at, now: datetime = None) -> str | None:
    """Where a due day stands: 'eve' (from the last working day before it), 'today', 'late' - or None while further off."""
    try: due = datetime.strptime(str(due_at or '')[:10], '%Y-%m-%d').date()
    except ValueError: return None
    today = (now or datetime.now()).date()
    return 'late' if due < today else 'today' if due == today else 'eve' if today >= eve_of(due) else None


def due_line(task: dict, now: datetime = None) -> str:
    """The one sentence for where this task's due day stands ('' when it is not near) - the note on the task, the chat
    line, and what the Assistant says about it."""
    at, now = (task or {}).get('DueAt'), now or datetime.now()
    s = step(at, now)
    if s == 'eve':
        due = datetime.strptime(str(at)[:10], '%Y-%m-%d')
        return f"This one's due {'tomorrow' if (due.date() - now.date()).days == 1 else f'{due:%A}'}, so it's at the top of your list."
    if s == 'today': return "This one's today."
    if s != 'late': return ''
    yday = (now - timedelta(days=1)).strftime('%Y-%m-%d') == str(at)[:10]
    # said as a fact: "Want the note ready?" was a question with nothing under it to press (B18)
    return f"This was due {'yesterday' if yday else when(at, now)} and it's still open."


def set_due(store, tid: int, day: str, actor: str = 'triage'):
    """The day this work is due ('' clears it). A new day starts its steps again; a closed task is left alone. Moved out
    of the window, the urgent the due day raised goes back to what it was - only that one: DueRaised is cleared by any
    other write of Priority, so an urgent from triage or the owner stays (B18, 2026-10-11: moved to the 30th, it sat at
    the top of the list for two weeks)."""
    t = store.get_task(tid) or {}
    if not t or day is None or t.get('Status') in ('done', 'dropped') or str(t.get('DueAt') or '') == day: return
    store.update_task(tid, {'DueAt': day}, actor)
    store._exec('UPDATE task SET DueSaid=NULL WHERE TaskId=?', (tid,))
    if t.get('DueRaised') and t.get('Priority') == 'urgent' and not (day and step(day)):
        store.update_task(tid, {'Priority': t['DueRaised']}, 'assistant')         # update_task reads an older word as its new one


def deadlines(store, now: datetime = None) -> int:
    """Each open task whose due day is near, said once per step: a note on the task (new activity, so it is back on the
    rail unread). From the eve on it is urgent - shaded on the rail - and late too: a task
    first seen past its day (the app off over it, or a date triage read that had gone) never reached the top (B18)."""
    now, n = now or datetime.now(), 0
    for t in store._rows("SELECT * FROM task WHERE IFNULL(DueAt,'')<>'' AND Status NOT IN ('done','dropped')"):
        s = step(t['DueAt'], now)
        if not s or (t.get('DueSaid') in STEPS and STEPS.index(t['DueSaid']) >= STEPS.index(s)): continue
        line = due_line(t, now)
        # ...and a Remind me date further off gives way: "at the top of your list" while the row stayed under For later
        # until the remind day, and the due day passed unseen (B2, 2026-10-11). Once per step, so a reminder set again
        # after this note holds until the next step.
        if t.get('RemindAt'): store.update_task(t['TaskId'], {'RemindAt': ''}, 'assistant')
        if t.get('Priority') != 'urgent':
            # ...remembering what it was, so a day moved out puts it back (set_due); written after, as update_task clears it
            store.update_task(t['TaskId'], {'Priority': 'urgent'}, 'assistant')
            from .processing_order import level
            store._exec('UPDATE task SET DueRaised=? WHERE TaskId=?', (level(t.get('Priority')), t['TaskId']))
        store.add_comment(t['TaskId'], 'assistant', 'agent', line)      # the note IS the saying: the desktop chat hears nothing (asks._say)
        store._exec('UPDATE task SET DueSaid=? WHERE TaskId=?', (s, t['TaskId'])); n += 1
    return n


_TICK = threading.Lock()


def tick(store, now: datetime = None) -> int:
    """Reminders and due days together - on app start, at the head of every sync (before the mail is read, so a slow
    catch-up never makes a reminder late) and on the asks watcher's five-minute sweep, so "today at 2:35" is not left
    for a sync half an hour off. One at a time: two lanes reading the same due row would file its note twice."""
    with _TICK:
        n = due(store, now)
        try: n += deadlines(store, now)
        except Exception as e: logger.warning(f'due days not checked: {e}')
        # ...and a watch a quiet week old comes back once on the same clock (watch.py)
        from . import watch
        try: n += watch.due(store, now)
        except Exception as e: logger.warning(f'quiet watches not checked: {e}')
        # ...and the check-backs agents set on their own tasks, on this clock too - no daemon of their own (the owner, 2026-11-05)
        from . import checkback
        try: n += checkback.due(store, now)
        except Exception as e: logger.warning(f'check-backs not checked: {e}')
    return n
