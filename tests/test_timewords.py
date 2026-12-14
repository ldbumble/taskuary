"""HOW A TIME AND A COUNT ARE SAID, once (taskuary/timewords.py, website/src/timeWords.js): every "5m ago" the server writes comes from
the one module, the page's twin says the same words, and no file grows its own formatter again - the walk said "5 min ago" beside
the rail's "5m", the wall "47h ago" beside the page's "2d ago", the asks block "yesterday" (the cleanup round, 2026-10-18)."""
import re
from datetime import datetime, timedelta
from pathlib import Path

from taskuary import timewords as tw

ROOT = Path(tw.__file__).resolve().parents[1]
NOW = datetime(2026, 10, 18, 9, 0)
def at(m): return (NOW - timedelta(minutes=m)).strftime('%Y-%m-%d %H:%M:%S')


def test_ago_behind_ahead_and_nowhere():
    assert [tw.ago(at(m), NOW) for m in (0, 0.4, 1, 59, 60, 150, 1439, 1440, 47 * 60, 3 * 1440 + 600)] == \
        ['just now', 'just now', '1m ago', '59m ago', '1h ago', '2h ago', '23h ago', '1d ago', '1d ago', '3d ago']
    assert [tw.ago(at(m), NOW) for m in (-0.4, -5, -150, -3 * 1440)] == ['just now', 'in 5m', 'in 2h', 'in 3d']   # a skewed clock reads forward
    assert [tw.ago(x, NOW) for x in (None, '', 'not a date')] == ['', '', '']
    assert tw.ago(NOW - timedelta(minutes=5), NOW) == '5m ago'                                                       # a datetime too
    assert tw.ago(at(2 * 1440), NOW, long=True) == '2 days ago' and tw.ago(at(60), NOW, long=True) == '1 hour ago'
    assert tw.ago_m(65, exact=True) == '1h05m ago' and tw.span(4, exact=True) == '4m'


def test_until_and_back_in():
    assert [tw.until_m(m) for m in (0, -3, 12, 90, 3000)] == ['now', 'now', 'in 12m', 'in 1h', 'in 2d']
    assert [tw.back_in(at(-m), NOW) for m in (10, 45, 185, 3000, -5)] == ['in 30m', 'in 1h', 'in 3h', 'in 2d', '']
    assert tw.back_in(None, NOW) == '' and tw.back_in('garbage', NOW) == ''


def test_the_page_says_what_the_server_says():
    """The cases in website/test/timeWords.test.mjs, run against this side: one rule, two languages."""
    js = (ROOT / 'website' / 'test' / 'timeWords.test.mjs').read_text(encoding='utf-8')
    cases = re.findall(r'\bago\(at\((-?[\d.]+(?: \* \d+)?)\), now\), "([^"]*)"', js)
    assert len(cases) >= 6, cases
    for expr, want in cases: assert tw.ago(at(eval(expr, {'__builtins__': {}})), NOW) == want, (expr, want)


def test_plural_says_one_and_many():
    assert [tw.plural(1, 'task'), tw.plural(0, 'task'), tw.plural(3, 'reply', 'replies')] == ['1 task', '0 tasks', '3 replies']


def test_one_stamp_reader_and_one_age_for_every_surface():
    """ONE STAMP READER (timewords.stamp): a stamp naming its own zone is turned into this machine's local time, never read as if it were
    local already - timewords, the agent's open-items list (context._age) and the rulebook's line all read it, and say one age."""
    from taskuary import context, rulebook
    now = datetime.now().replace(microsecond=0)
    utc = (now.astimezone() - timedelta(hours=3)).astimezone(__import__('datetime').timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    local = (now - timedelta(hours=3)).strftime('%Y-%m-%d %H:%M:%S')
    assert tw.stamp(utc) == tw.stamp(local) == now - timedelta(hours=3)
    assert tw.ago(utc, now) == tw.ago(local, now) == '3h ago'
    assert context._age(utc) == context._age(local) == tw.ago(local)          # the agent's list said 'today' where the rail said '3h ago'
    assert rulebook.ago(utc, now) == rulebook.ago(local, now) == '3 hours ago'
    assert tw.stamp('not a date') is None and tw.stamp(None) is None


def test_a_return_a_week_off_by_the_calendar_counts_a_week_whatever_the_hour_it_was_set_at():
    """The walk, 2026-11-21: Remind me > Next week keeps 7 days on at 7 AM; pressed in the evening, the rail counted 6.5 days down to "in 6d"."""
    from datetime import datetime
    from taskuary import timewords
    now = datetime(2026, 11, 21, 19, 20)
    assert timewords.back_in('2026-11-28 07:00:00', now) == timewords.back_in('2026-11-28 19:20:00', now)


def test_short_iso_and_compact_offset_stamps_stay_naive_local():
    """Minute-precision and compact-offset ISO strings must resolve to naive local time so ago/mins never mix aware and naive datetimes."""
    from datetime import timezone
    utc_ref = datetime(2026, 10, 18, 9, 0, tzinfo=timezone.utc)
    expected_local = utc_ref.astimezone().replace(tzinfo=None)
    for text in ('2026-10-18T09:00Z', '2026-10-18T09:00+00:00', '2026-10-18T09:00+0000',
                 '2026-10-18T11:00+02:00', '2026-10-18T09:00:00.123456+0000'):
        parsed = tw.stamp(text)
        assert parsed == expected_local, text
        assert parsed.tzinfo is None
        assert tw.ago(text, expected_local + timedelta(minutes=5)) == '5m ago'
        assert tw.ago(text, utc_ref + timedelta(minutes=5)) == '5m ago'


def test_back_in_counts_local_calendar_days_with_aware_now():
    from datetime import timezone
    local_now = datetime(2026, 11, 21, 0, 15)
    aware_now = local_now.astimezone()
    earlier_zone = timezone(aware_now.utcoffset() - timedelta(hours=1))
    same_instant = aware_now.astimezone(earlier_zone)
    assert same_instant.date() < local_now.date()
    assert tw.back_in('2026-11-22 08:00:00', same_instant) == 'in 1d'


def test_stamps_outside_the_conversion_range_return_none():
    from datetime import timezone
    assert tw.stamp('0001-01-01T00:00+23:00') is None
    assert tw.stamp('9999-12-31T23:59-23:00') is None
    assert tw.stamp(datetime.min.replace(tzinfo=timezone(timedelta(hours=23)))) is None
