"""The owner's calendar, read wherever a reply is drafted.

"Tuesday at 1 works for me too" was drafted with no idea whether Tuesday at 1 was free - the
responder had the thread, the voice and the rules, and not the one fact the question turned
on. So every reply gets the owner's busy slots for the next DAYS days in its prompt - the
drafting model judges whether the thread is about time (a word list did, and missed "the 14th") -
with the rule that a busy slot is never offered and a clash is said out loud with the nearest free alternative.

Two sources, both read-only, both riding credentials already on a connector card:
- Outlook: Microsoft Graph `calendarView` on every mailbox the Outlook card polls, with the
  same app registration the mail comes through - it needs the APPLICATION permission
  Calendars.Read granted once (Test on the card says whether it is).
- Google: an App Password carries no calendar access, so a Google calendar needs the Gmail
  card's "Sign in with Google" (googlecal.py, on the install's own Google client). When the
  card is signed in it is read; when not it is simply not one of the sources.
The same read is a tool (`calendar` in reports.REGISTRY) so an agent can check before it
commits anyone to a time.
"""
import contextvars, json, re, time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as StillOut
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from loguru import logger
from . import net as requests     # pooled Session + (connect, read) timeouts, same call shape

DAYS = 14
MAX_EVENTS = 60
GRAPH = 'https://graph.microsoft.com/v1.0'


def tz_of(store):
    name = (store.get_setting('timezone') or '').strip()
    try: return ZoneInfo(name) if name else datetime.now().astimezone().tzinfo
    except Exception: return datetime.now().astimezone().tzinfo


def tz_name(tz) -> str:
    """What to tell a calendar API: the IANA key when the owner set one (Settings -> Display ->
    Timezone), else the machine's own zone name - on Windows that is "Eastern Standard Time",
    which Graph accepts as-is. Blank was sent as UTC and every meeting read five hours late."""
    return getattr(tz, 'key', None) or (time.tzname[0] if time.tzname and time.tzname[0] else 'UTC')


def _iso(d): return d.strftime('%Y-%m-%dT%H:%M:%S')


def outlook_events(cfg: dict, secret: str, mailboxes: list, start: datetime, end: datetime, tz) -> list:
    """Graph calendarView for each mailbox - the poller's own app, one more permission."""
    from .channels import graph_token
    tok = graph_token(cfg, secret)
    out = []
    for mb in mailboxes:
        r = requests.get(f'{GRAPH}/users/{mb}/calendarView', timeout=20,
                         headers={'Authorization': f'Bearer {tok}', 'Prefer': f'outlook.timezone="{tz_name(tz)}", outlook.body-content-type="text"'},
                         params={'startDateTime': _iso(start), 'endDateTime': _iso(end), '$top': MAX_EVENTS,
                                 '$orderby': 'start/dateTime',
                                 '$select': 'subject,start,end,isAllDay,showAs,location,organizer,attendees,bodyPreview,isOnlineMeeting,onlineMeeting,webLink'})
        if r.status_code == 403:
            raise RuntimeError(f'Graph refused the calendar for {mb} (403) - grant the APPLICATION permission Calendars.Read on the app and consent')
        if r.status_code != 200: raise RuntimeError(f'calendar read failed for {mb} ({r.status_code}): {r.text[:200]}')
        for e in r.json().get('value') or []:
            if (e.get('showAs') or '').lower() == 'free': continue
            org = ((e.get('organizer') or {}).get('emailAddress') or {})
            # the other people: by address, never by name - the owner is excluded whatever they are called
            who = [((a.get('emailAddress') or {}).get('name') or (a.get('emailAddress') or {}).get('address') or '').strip()
                   for a in (e.get('attendees') or [])
                   if (a.get('type') or 'required') != 'resource' and ((a.get('emailAddress') or {}).get('address') or '').lower() != mb.lower()]
            out.append({'start': (e.get('start') or {}).get('dateTime', '')[:16].replace('T', ' '),
                        'end': (e.get('end') or {}).get('dateTime', '')[:16].replace('T', ' '),
                        'subject': e.get('subject') or '(no title)', 'all_day': bool(e.get('isAllDay')),
                        'status': (e.get('showAs') or 'busy').lower(), 'where': ((e.get('location') or {}).get('displayName') or '')[:60],
                        'mailbox': mb, 'organizer': org.get('name') or org.get('address') or '',
                        'who': [w for w in who if w][:12],
                        'about': about_text(e.get('bodyPreview')),
                        'join': ((e.get('onlineMeeting') or {}).get('joinUrl') or '') if e.get('isOnlineMeeting') else '',
                        'link': e.get('webLink') or ''})
    return out


# invite bodies are mostly plumbing - the Teams block, dial-ins, "join on your computer" - and the one useful sentence, when
# there is one, sits above it. Cut by SHAPE only (the owner, 2026-10-28: no hard-coded words): a meeting service lays its block
# out under a rule line - Teams' underscores, Google's "-::~:~::-" - so the words stop at the first one; a link, a phone number
# and an id ("Meeting ID: 123 456") are data, never a sentence. A list of vendor phrases decided it before, and generic words in
# it deleted real sentences ("Organizer notes: bring the Q3 sheet", 2026-10-11).
_RULE = re.compile(r'^[_\-=~:|*.\s]{5,}$')
_URL = re.compile(r'<?https?://\S+>?')
_DATA = re.compile(r'^([^:\d]{1,30}:\s*)?[+\d\s(),.#*-]{4,}$')        # a number, with at most a short label before it


def about_text(preview: str, limit: int = 240) -> str:
    """The invite's own words about what the meeting is - or '' when the body is only plumbing."""
    lines = str(preview or '').replace('\r', '\n').split('\n')
    rule = next((i for i, l in enumerate(lines) if l.strip() and _RULE.match(l.strip())), len(lines))
    # Teams lays its plumbing out with pipes on one line ("Download Teams | Join on the web") - a pipe is a cell, not a sentence
    cells = [_URL.sub('', p).strip() for l in lines[:rule] for p in l.split(' | ')]
    text = ' '.join(' '.join(c for c in cells if c and not _DATA.match(c)).split())
    return text[:limit].rstrip() + ('…' if len(text) > limit else '')


def google_events(cfg: dict, start: datetime, end: datetime, tz) -> list:
    """Google Calendar with an OAuth refresh token from the card - primary calendar, expanded."""
    from .googlecal import access_token, client     # cached until it expires: today, upcoming and every draft read the same calendar
    if not (cfg.get('google_refresh_token') and all(client(cfg))): return []
    from .googlecal import CAL_READ, granted     # a sign-in whose calendar box was left unticked brings the mail only: nothing to read
    if granted(cfg) and not any(x in granted(cfg) for x in CAL_READ): return []
    r = requests.get('https://www.googleapis.com/calendar/v3/calendars/primary/events', timeout=20,
                     headers={'Authorization': f"Bearer {access_token(cfg)}"},
                     params={'timeMin': start.astimezone(tz).isoformat(), 'timeMax': end.astimezone(tz).isoformat(),
                             'singleEvents': 'true', 'orderBy': 'startTime', 'maxResults': MAX_EVENTS,
                             'timeZone': tz_name(tz)})
    if r.status_code != 200: raise RuntimeError(f'Google calendar read failed ({r.status_code}): {r.text[:200]}')
    out = []
    for e in r.json().get('items') or []:
        if e.get('transparency') == 'transparent' or e.get('status') == 'cancelled': continue
        if any(a.get('self') and a.get('responseStatus') == 'declined' for a in (e.get('attendees') or [])): continue
        s, en = e.get('start') or {}, e.get('end') or {}
        me = (cfg.get('address') or '').lower()
        out.append({'start': (s.get('dateTime') or s.get('date') or '')[:16].replace('T', ' '),
                    'end': (en.get('dateTime') or en.get('date') or '')[:16].replace('T', ' '),
                    'subject': e.get('summary') or '(no title)', 'all_day': 'date' in s, 'status': 'busy',
                    'where': (e.get('location') or '')[:60], 'mailbox': cfg.get('address') or 'google',
                    'organizer': ((e.get('organizer') or {}).get('displayName') or (e.get('organizer') or {}).get('email') or ''),
                    'who': [(a.get('displayName') or a.get('email') or '') for a in (e.get('attendees') or [])
                            if not a.get('resource') and (a.get('email') or '').lower() != me][:12],
                    'about': about_text(e.get('description')), 'join': e.get('hangoutLink') or '', 'link': e.get('htmlLink') or ''})
    return out


def reachable(store) -> bool:
    """Whether any card can read a calendar at all - the switch on, and an Outlook card with a mailbox or a Google card signed in.
    No network: agenda() is the read."""
    if store.get_setting('calendar_enabled', '1') != '1': return False
    boxes = [s for s in store.list_sources() if s.get('Channel') == 'email' and s.get('Address')]
    if any(c.get('Active') and boxes for c in store.connectors_by_type('outlook')): return True
    return any(c.get('Active') and json.loads(c.get('ConfigJson') or '{}').get('google_refresh_token')
               for c in store.connectors_by_type('gmail', with_secret=True))


def unread_mail(store) -> list:
    """The live mail cards whose calendar NO read reaches: Gmail over IMAP without its Google calendar fields, and plain IMAP.
    Said beside every calendar answer - "is this on my calendar?" was answered off the one calendar the cards could read,
    not the Gmail one the owner meant, and asked which, the answer could only say it did not know (2026-10-26)."""
    out = []
    for t in ('gmail', 'imap'):
        for c in store.connectors_by_type(t, with_secret=True):
            cfg = json.loads(c.get('ConfigJson') or '{}')
            if c.get('Active') and not (t == 'gmail' and cfg.get('google_refresh_token')):
                out.append(f"{t}: {cfg.get('address') or c.get('Name') or t}")
    return out


_OFFLINE = re.compile(r'Max retries exceeded|Failed to establish a new connection|Connection aborted|ConnectionError', re.I)

def unreadable(e) -> str:
    """Why a calendar could not be read, in words: the opener shows it to the owner, a draft reads it. The raw error went
    straight onto My Day ("HTTPSConnectionPool(host='login.microsoftonline...' ... NameRes") when the machine was offline."""
    from .say import plain_failure, _DNS, _TIMEOUT
    raw = str(e); logger.info(f'calendar: could not be read - {raw[:300]}')
    if _DNS.search(raw) or _TIMEOUT.search(raw) or _OFFLINE.search(raw):
        return 'The calendar service could not be reached - this computer may be offline. It tries again in a few minutes.'
    return plain_failure(e)[:240]


# EVERY CALENDAR AT THE SAME TIME (the owner, 2026-11-26: "pull up my calendar for Monday" waited 30 s and more): each mailbox and each
# Google account was read after the one before it, up to 20 s apiece, and one mailbox that failed took its card's others with it
READ_WAIT = 25      # seconds the calendars are waited on together: one read's own connect-and-read time, and a little
READERS = 8         # calendars read at once

def read_all(jobs: list) -> tuple:
    """(events, errors) of `jobs` - [(name, read)], one per calendar - all read at once, their events in the order given. A calendar that
    fails, or is still out when the wait is over, is named in errors and holds nothing else up."""
    if not jobs: return [], []
    ex = ThreadPoolExecutor(min(READERS, len(jobs)), thread_name_prefix='calendar')
    futs = [ex.submit(contextvars.copy_context().run, read) for _, read in jobs]
    until, events, errors = time.monotonic() + READ_WAIT, [], []
    for (name, _), fu in zip(jobs, futs):
        try: events += fu.result(max(0., until - time.monotonic()))
        except StillOut: errors.append(f'{name}: no answer within {READ_WAIT} seconds')
        except Exception as e: errors.append(f'{name}: {unreadable(e)}')
    ex.shutdown(wait=False, cancel_futures=True)        # a read still out is left to its own timeout, never waited on
    return events, errors


def agenda(store, days: int = DAYS, start: datetime = None, tid: int = None, end: datetime = None) -> dict:
    """{events, errors, sources, start, end, tz} - every calendar the cards can reach, from `start`
    (now, unless a caller wants the whole day) for `days` days. `tid`: read for the agent on that task - its own profile's calendars
    and the untagged ones (workstreams.may_use)."""
    from .workstreams import may_use
    tz = tz_of(store)
    now = datetime.now(tz).replace(second=0, microsecond=0)
    start = start or now
    end = end or start + timedelta(days=days)
    sources, jobs = [], []
    # ...THE DEMO'S OWN WEEK (demo.agenda, as Find times reads it): its Outlook card is a prop, and read it went to Microsoft and drew a real
    # sign-in refusal, trace ids and all, on the demo's day card (the overnight fix round, 2026-11-12)
    from . import demo
    if demo.enabled():
        return {'events': demo.agenda()[:MAX_EVENTS], 'errors': [], 'sources': ['demo'], 'start': _iso(start), 'end': _iso(end), 'tz': tz_name(tz)}
    for ol in store.connectors_by_type('outlook', with_secret=True):
        if not ol.get('Active'): continue
        boxes = [s['Address'] for s in store.list_sources() if s.get('Channel') == 'email' and s.get('Address')
                 and (not s.get('ConnectorId') or s['ConnectorId'] == ol['ConnectorId']) and may_use(store, tid, s['Address'])]
        if boxes:
            sources.append(f"outlook: {', '.join(boxes)}")
            cfg = json.loads(ol.get('ConfigJson') or '{}')
            jobs += [(mb, lambda cfg=cfg, sec=ol.get('Secret'), mb=mb: outlook_events(cfg, sec, [mb], start, end, tz)) for mb in boxes]
    for gm in store.connectors_by_type('gmail', with_secret=True):
        if not gm.get('Active') or not may_use(store, tid, gm['ConnectorId']): continue
        cfg = json.loads(gm.get('ConfigJson') or '{}')
        if cfg.get('google_refresh_token'):
            sources.append(f"google: {cfg.get('address') or 'primary'}")
            jobs.append((sources[-1], lambda cfg=cfg: google_events(cfg, start, end, tz)))
    events, errors = read_all(jobs)
    events.sort(key=lambda e: e['start'])
    return {'events': events[:MAX_EVENTS], 'errors': errors, 'sources': sources, 'start': _iso(start), 'end': _iso(end),
            'tz': tz_name(tz)}


def _h12(hhmm: str, meridiem: bool = True) -> str:
    """'13:30' -> '1:30 PM' (or '1:30' when the span's other end carries the PM). The digest copied
    the prompt's 24-hour times into what the owner reads; nobody here tells time that way."""
    try: h, m = int(hhmm[:2]), int(hhmm[3:5])
    except ValueError: return hhmm
    return f"{h % 12 or 12}:{m:02d}" + (f" {'AM' if h < 12 else 'PM'}" if meridiem else '')


def span(start: str, end: str) -> str:
    """'2026-08-28 13:30', '2026-08-28 14:00' -> '1:30-2:00 PM'; the AM/PM is written once when both ends share it."""
    a, b = (start or '')[11:16], (end or '')[11:16]
    if not b: return _h12(a)
    same = (int(a[:2]) < 12) == (int(b[:2]) < 12) if a and b else False
    return f"{_h12(a, not same)}-{_h12(b)}"


def prep_ref(start, subject) -> str: return f"calendar:{start or ''}:{(subject or 'the meeting').strip()[:120]}"[:200]


def prep_task(store, start, subject) -> int | None:
    "The open task an agent is getting this meeting ready on - what its Prepare opens, and what its page says."
    return (store._one("SELECT TaskId FROM task WHERE SourceRef=? AND Status NOT IN ('done','dropped') ORDER BY TaskId DESC LIMIT 1",
                       (prep_ref(start, subject),)) or {}).get('TaskId')


def prep_brief(e: dict) -> str:
    """Everything the invite knows, as the opening context of a "get me ready for this" task.

    The panel already has the event, so the brief is built from what it sends rather than read
    back off Graph - the meeting may be on any of several mailboxes and a second lookup would
    have to find it again. Nothing here is the ask; the owner's own prompt is that.
    """
    e = e or {}
    day = str(e.get('start') or '')[:10]
    when = 'all day' if e.get('all_day') else span(str(e.get('start') or ''), str(e.get('end') or ''))
    lines = [f"MEETING: {e.get('subject') or '(no title)'}",
             f"WHEN: {day} {when}".rstrip()]
    if e.get('where'): lines.append(f"WHERE: {e['where']}")
    if e.get('status') and e['status'] not in ('busy', ''): lines.append(f"MY RSVP: {e['status']}")
    if e.get('organizer'): lines.append(f"ORGANIZER: {e['organizer']}")
    who = [w for w in (e.get('who') or []) if w]
    lines.append(f"WHO ELSE IS IN IT: {', '.join(who)}" if who else 'WHO ELSE IS IN IT: nobody else is listed on the invite')
    lines.append(f"WHAT THE INVITE SAYS: {e['about']}" if e.get('about')
                 else 'WHAT THE INVITE SAYS: nothing beyond the title')
    if e.get('link'): lines.append(f"IN THE CALENDAR: {e['link']}")
    return '\n'.join(lines)


def render(ag: dict) -> str:
    """The agenda as a prompt reads it: one line per event, grouped by day, free days named."""
    if not ag['sources']: return ''
    by_day = {}
    for e in ag['events']: by_day.setdefault(e['start'][:10], []).append(e)
    start = datetime.fromisoformat(ag['start'][:19])
    lines = [f"Busy times, {ag['tz']}, {ag['start'][:10]} to {ag['end'][:10]} (from {'; '.join(ag['sources'])}):"]
    for i in range((datetime.fromisoformat(ag['end'][:19]) - start).days + 1):
        d = (start + timedelta(days=i)).strftime('%Y-%m-%d'); dow = (start + timedelta(days=i)).strftime('%a')
        evs = by_day.get(d) or []
        if not evs: lines.append(f'  {dow} {d}: free all day'); continue
        lines.append(f'  {dow} {d}:')
        for e in evs:
            when = 'all day' if e.get('all_day') else span(e['start'], e['end'])
            st, at = e.get('status') or '', e.get('where') or ''     # a reader that has no RSVP or place leaves them out
            lines.append(f"    {when} · {e.get('subject') or '(no title)'}" + (f" ({st})" if st not in ('busy', '') else '') + (f" · {at}" if at else ''))
    for err in ag['errors']: lines.append(f'  COULD NOT READ: {err}')
    return '\n'.join(lines)


_REPLY = {'at': 0.0, 'data': None}
REPLY_TTL = 300             # seconds - every draft carries the agenda, so drafts share one read instead of one Graph call each

def context_for(store) -> str:
    """The paragraph every reply draft gets - or '' when the switch is off or no card can reach a calendar.

    A word list used to decide whether the thread was "about time", and "Are you around on the 14th for a quick
    sync?" was not, so the draft said "the 14th works" without looking (the owner, 2026-10-11). Now the agenda
    always rides along and the drafting model judges whether it matters; the read is cached for REPLY_TTL so that
    costs no network call per draft, and render() is bounded by MAX_EVENTS over DAYS days. A fetch that fails still
    returns a paragraph: it says the calendar could not be read, so the draft does not claim a free slot."""
    if store.get_setting('calendar_enabled', '1') != '1': return ''
    if _REPLY['data'] is None or time.time() - _REPLY['at'] >= REPLY_TTL:
        try: ag = agenda(store)
        except Exception as e:
            logger.warning(f'calendar: {e}'); return ''
        _REPLY.update(at=time.time(), data=ag)
    body = render(_REPLY['data'])
    if not body: return ''
    return '\n\nYOUR CALENDAR - your busy times:\n' + body


_UPCOMING = {'at': 0.0, 'data': None}
UPCOMING_TTL = 300          # seconds - the Timeline polls for the countdown far more often than Graph should be asked

AHEAD = 96                  # hours of meetings kept for the 'coming up' band - a read of fewer trims what is kept


def upcoming(store, hours: int = 36, force: bool = False, fetch: bool = True) -> dict:
    """The next events for the Timeline's 'coming up' band: {events, tz, errors, fetched}. Events
    already running (started within the last 15 min) stay so a meeting you are late for still shows.
    `fetch`: read the calendars where what is kept is stale (the kept lists' clock); a page's read passes False - what is kept, never a
    call to Microsoft or Google inside its request (2026-12-08)."""
    if store.get_setting('calendar_enabled', '1') != '1': return {'events': [], 'tz': tz_name(tz_of(store)), 'errors': [], 'fetched': None}
    if fetch and (force or not _UPCOMING['data'] or time.time() - _UPCOMING['at'] >= UPCOMING_TTL):
        ag = agenda(store, days=AHEAD // 24)
        _UPCOMING.update(at=time.time(), data={'events': ag['events'], 'tz': ag['tz'], 'errors': ag['errors'], 'fetched': datetime.now().isoformat(timespec='seconds')})
    data = _UPCOMING['data'] or {'events': [], 'tz': tz_name(tz_of(store)), 'errors': [], 'fetched': None}
    now, keep = datetime.now(tz_of(store)).replace(tzinfo=None), []
    for e in data['events']:
        try: st = datetime.fromisoformat(e['start']); en = datetime.fromisoformat(e['end']) if e.get('end') else st
        except ValueError: continue
        if e['all_day'] and st.date() >= now.date() or (en >= now - timedelta(minutes=15) and st <= now + timedelta(hours=hours)):
            keep.append(e)
    return {**data, 'events': keep[:10]}


_TODAY = {'at': 0.0, 'day': '', 'data': None}
_AROUND = {'at': 0.0, 'data': None}


def refresh(store) -> None:
    "Today's, the coming days' and the weeks around them read again where what is kept is stale - on the kept lists' clock (keptlists), never a request."
    today(store); upcoming(store, AHEAD); around(store)

def around(store, fetch: bool = True) -> list:
    """Meetings a week back and two ahead (what a sender's dossier looks through, counsel._calendar), kept as today's are. `fetch` False:
    what is kept, never a call out - an agent's prompt reads it (the replay, 2026-12-11: a new task's first turn waited 2.2 s on this read)."""
    if store.get_setting('calendar_enabled', '1') != '1': return []
    if fetch and time.time() - _AROUND['at'] >= UPCOMING_TTL:
        start = datetime.now(tz_of(store)).replace(second=0, microsecond=0) - timedelta(days=7)
        _AROUND.update(at=time.time(), data=agenda(store, days=21, start=start)['events'])
    return list(_AROUND['data'] or [])

def today(store, fetch: bool = True) -> dict:
    """Today's meetings, ALL of them - the ones already over included - in order, with who is in
    them and what they are about: the digest's calendar section, the Timeline's band, the panel's
    strip. Read from midnight, not from now: a band that emptied as the day went on read as "the
    calendar broke". Cached five minutes, per day. `fetch` False: what is kept, never a call out - a page's read (the kept lists' clock
    reads it again: refresh); nothing kept yet is said as `pending`, never as no calendar."""
    tz = tz_of(store); now = datetime.now(tz)
    d = now.strftime('%Y-%m-%d')
    if _TODAY['data'] and _TODAY['day'] == d and (not fetch or time.time() - _TODAY['at'] < UPCOMING_TTL): return _TODAY['data']
    if store.get_setting('calendar_enabled', '1') != '1':
        return {'date': d, 'now': now.strftime('%H:%M'), 'events': [], 'tz': tz_name(tz), 'errors': [], 'sources': [], 'off': True}
    if not fetch: return {'date': d, 'now': now.strftime('%H:%M'), 'events': [], 'tz': tz_name(tz), 'errors': [], 'sources': [], 'pending': True}
    ag = agenda(store, days=1, start=now.replace(hour=0, minute=0, second=0, microsecond=0))
    evs = [e for e in ag['events'] if e['start'][:10] == d]
    # `sources`: the calendars it could reach - none says "not connected" on the opener, where no meetings is a real empty day
    data = {'date': d, 'now': now.strftime('%H:%M'), 'events': evs, 'tz': ag['tz'], 'errors': ag['errors'], 'sources': ag['sources']}
    _TODAY.update(at=time.time(), day=d, data=data)
    return data


def state(e: dict, now: datetime) -> str:
    """'done', 'in progress' or 'upcoming' at `now` (naive, the calendar's own clock) - all day is in progress all day."""
    if e.get('all_day'): return 'in progress'
    try: st = datetime.fromisoformat(e['start'][:16]); en = datetime.fromisoformat(e['end'][:16]) if e.get('end') else st
    except Exception: return 'upcoming'
    return 'done' if en <= now else 'in progress' if st <= now else 'upcoming'


def render_today(t: dict, now: datetime = None, tomorrow: dict = None) -> list:
    """One line per meeting, the way the digest prompt reads it: time, title, who, what it is about - and, given `now`,
    only the ones still ahead or under way, each with its state. A digest written at 22:12 listed the 10:00 and the 16:00
    as if they were coming (2026-11-02): what already happened is one count line, never a meeting to prepare for, and
    with nothing left today the line says so and names `tomorrow`'s first meeting when one is known."""
    out, evs = [], t.get('events') or []
    if now is not None:
        done = [e for e in evs if state(e, now) == 'done']
        evs = [e for e in evs if state(e, now) != 'done']
        if done: out.append(f"  ALREADY HAPPENED (not ahead - leave them out): {len(done)} meeting(s) earlier today")
        if not evs:
            out.append('  NOTHING STILL AHEAD TODAY' + (f" - tomorrow's first: {span(tomorrow['start'], tomorrow.get('end') or '')}"
                                                        f" · {tomorrow['subject']}" if tomorrow else ''))
    for e in evs:
        when = ('all day' if e.get('all_day') else span(e['start'], e.get('end') or '')) + (f" [{state(e, now)}]" if now is not None else '')
        who = ', '.join(e.get('who') or [])
        out.append(f"  {when} · {e['subject']}" + (f" · with {who}" if who else '') + (f" · where: {e['where']}" if e.get('where') else '')
                   + (f" · about: {e['about']}" if e.get('about') else '') + (' · online' if e.get('join') else ''))
    return out


def run_calendar(cfg: dict):
    """{"days": 7} - the owner's busy times for the next N days (default 14), every calendar the
    cards can reach. Read-only."""
    st = cfg.get('store')
    if st is None: raise RuntimeError('the calendar tool reads the connector cards - it needs the store')
    from .reports import days_of
    days = days_of(cfg, DAYS)
    ag = agenda(st, days, tid=cfg.get('_task'))
    head = f"{len(ag['events'])} event(s) in the next {days} days" + (f" · {len(ag['errors'])} calendar(s) unreadable" if ag['errors'] else '')
    return head, (render(ag) or 'no calendar is connected - the Outlook card reads calendars once Calendars.Read is granted')


# ONE CALENDAR READ, ANY DATES (2026-12-02): the agents' `calendar` took only days ahead and the Assistant's calendar.read a start day - an
# agent could not read last week's meetings. Both are this, from `since` through `until`.
def day_of(store, v, default):
    "'today', 'tomorrow', 'yesterday' or YYYY-MM-DD as the start of that day in his zone; `default` for none; None for what is no day."
    w, today = str(v or '').strip().lower(), datetime.now(tz_of(store)).replace(hour=0, minute=0, second=0, microsecond=0)
    if not w: return default
    if w in (rel := {'today': 0, 'tomorrow': 1, 'yesterday': -1}): return today + timedelta(days=rel[w])
    try: return today.replace(year=int(w[:4]), month=int(w[5:7]), day=int(w[8:10])) if re.fullmatch(r'\d{4}-\d{2}-\d{2}', w) else None
    except ValueError: return None


def read(store, since=None, until=None, tid: int = None) -> str:
    """His meetings from the day `since` (today by default) through the day `until` (DAYS on by default), every calendar the cards reach -
    one line each, with who and where, and which calendars were read and which not. `tid`: an agent's read, its own profile's calendars."""
    start = day_of(store, since, day_of(store, 'today', None))
    if start is None: raise ValueError(f'{since!r} is not a day - since: today, tomorrow, yesterday or YYYY-MM-DD')
    last = day_of(store, until, start + timedelta(days=DAYS - 1))
    if last is None: raise ValueError(f'{until!r} is not a day - until: today, tomorrow, yesterday or YYYY-MM-DD')
    if last < start: raise ValueError(f'until ({last:%Y-%m-%d}) is before since ({start:%Y-%m-%d})')
    ag = agenda(store, start=start, end=last + timedelta(days=1), tid=tid)
    # WHICH calendars, said every time (2026-10-26): asked "what calendar did you check?" the model could only say the read did not name one
    blind = unread_mail(store)
    unread = (f"NOT read - no calendar comes with these cards: {'; '.join(blind)} (a Gmail card reads its calendar only once Sign in with "
              f"Google is done on it; IMAP carries none). An event there is not in this answer either way." if blind else '')
    if not ag['sources']: return '\n'.join(['No calendar is connected - an Outlook card brings its calendar with it, a Gmail card once '
                                            'Sign in with Google is done on it.'] + ([unread] if unread else []))
    ev = [f"{e['start']}{'-' + e['end'][11:] if e.get('end') and not e.get('all_day') else ''} {'(all day) ' if e.get('all_day') else ''}"
          f"{e['subject']}{' @ ' + e['where'] if e.get('where') else ''}{' with ' + ', '.join(e['who'][:5]) if e.get('who') else ''}"
          for e in ag['events']]
    cut = [f'the first {MAX_EVENTS} only - a narrower since and until reads the rest'] if len(ev) >= MAX_EVENTS else []
    return '\n'.join([f"{ag['start'][:10]} to {last:%Y-%m-%d} ({ag['tz']}), read from {'; '.join(ag['sources'])}:"] + (ev or ['nothing booked'])
                     + cut + [f'could not read one calendar: {x}' for x in ag['errors']] + ([unread] if unread else []))
