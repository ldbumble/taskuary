"""HOW A TIME AND A COUNT ARE SAID, once - "5m ago", "in 12m", "just now", "2 days ago", "1 task" / "3 tasks". Every sentence the
server writes about when, or about how many, asks here; website/src/timeWords.js is the page's twin and a test holds the two to
the same words. Each surface had grown its own: the wall said "47h ago" where the page said "2d ago", the walk "5 min ago" beside
the rail's "5m", the asks block "yesterday" for anything a day old, and a stamp a minute ahead read "-1 min ago" (2026-10-18)."""
import re
from datetime import datetime


def plural(n, one: str, many: str = None) -> str:
    """'1 task', '3 tasks' - the count and its noun, never "1 tasks"."""
    return f"{n} {one if n == 1 else many or one + 's'}"


_STAMP = re.compile(r'^(\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}(?::\d{2})?)?)(?:\.\d+)?(Z|[+-]\d\d:?\d\d)?$', re.I)


def _norm_tz(tz: str) -> str:
    if tz.upper() == 'Z': return '+00:00'
    return f'{tz[:3]}:{tz[3:]}' if len(tz) == 5 else tz


def stamp(s) -> datetime | None:
    """ONE STAMP READER: a stored stamp as this machine's local, naive time - what every stamp is kept in (store.norm_stamp) - and one that
    names its own zone ('...Z', '+02:00') turned into it, never read as if it were local already. None when it is no time at all."""
    if isinstance(s, datetime): return _local_naive(s)
    t = str(s or '').strip().replace('T', ' ')
    m = _STAMP.match(t)
    try:
        if m:
            d = datetime.fromisoformat(m[1] + (_norm_tz(m[2]) if m[2] else ''))
        else:
            z = re.search(r'(Z|[+-]\d\d:?\d\d)$', t[19:], re.I) if len(t) > 19 else None
            d = datetime.fromisoformat(t[:19] + (_norm_tz(z[1]) if z else ''))
        return _local_naive(d)
    except (TypeError, ValueError): return None


def _local_naive(d: datetime) -> datetime | None:
    try:
        return d.astimezone().replace(tzinfo=None) if d.utcoffset() is not None else d
    except (OverflowError, ValueError):
        return None


def clock(at) -> str:
    """ONE CLOCK (the real-Claude walk, 2026-11-19: "04:15 PM", "16:26" and "4:14 PM" in one chat): '4:15 PM', as the page says it
    (dates.fmtTime12). '' for a time nothing can read."""
    d = stamp(at)
    return '' if d is None else f"{d.hour % 12 or 12}:{d.minute:02d} {'AM' if d.hour < 12 else 'PM'}"


def mins(at, now: datetime = None):
    """Minutes from `at` to `now` - past is positive, ahead negative. None when it is no time at all."""
    d = stamp(at)
    n = _local_naive(now) if now is not None else datetime.now()
    return None if d is None or n is None else (n - d).total_seconds() / 60


def span(m, long: bool = False, exact: bool = False) -> str:
    """How long `m` minutes is: '5m' / '3h' / '2d' in whole units, '5 minutes' / '3 hours' / '2 days' long, '1h05m' exact (the
    uptime line, where the minutes past the hour are the point)."""
    m = max(0, int(m))
    if exact: return f'{m // 60}h{m % 60:02d}m' if m >= 60 else f'{m}m'
    n, u = (m, 'minute') if m < 60 else (m // 60, 'hour') if m < 1440 else (m // 1440, 'day')
    return plural(n, u) if long else f'{n}{u[0]}'


def ago_m(m, long: bool = False, exact: bool = False) -> str:
    """'just now' inside a minute either way, '5m ago' behind, 'in 5m' ahead - a stamp a clock wrote ahead is not an age."""
    m = round(m)
    return 'just now' if abs(m) < 1 else f'{span(m, long, exact)} ago' if m > 0 else f'in {span(-m, long, exact)}'


def ago(stamp, now: datetime = None, long: bool = False, exact: bool = False) -> str:
    """ago_m of a stamp - '' when it is no time at all."""
    m = mins(stamp, now)
    return '' if m is None else ago_m(m, long, exact)


def until_m(m) -> str:
    """'now' once it is due, else 'in 12m' / 'in 2h' / 'in 3d' - `m` minutes from now (a meeting's start)."""
    m = round(m)
    return 'now' if m < 1 else f'in {span(m)}'


def back_in(stamp, now: datetime = None) -> str:
    """'in 30m', 'in 1h', 'in 3h', 'in 2d' until a For later row comes back - "< 30m" read as an age (the owner, 2026-09-30), so it
    reads forward as a meeting's does. '' once due, or for no time. funnelPile.railBack (timeWords.bandUntil) is the rail's live copy."""
    at = _stamp(stamp)
    n = _local_naive(now) if now is not None else datetime.now()
    if at is None or n is None: return ''
    m = round((at - n).total_seconds() / 60)
    # ...a day off or more is counted BY THE CALENDAR (the walk, 2026-11-21: Next week, kept as 7 days on at 7 AM, read "in 6d" that evening)
    if m >= 1440: return f'in {(at.date() - n.date()).days}d'
    return '' if m <= 0 else 'in 30m' if m < 30 else 'in 1h' if m < 60 else f'in {span(m)}'
_stamp = stamp
