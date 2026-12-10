"""THE FIRST SCREEN, COUNTED - NEVER TIMED (the load walk, 2026-12-10: a filled home "drawn in 5745 ms, its reads back in 7916 ms"). What
the page asks as it loads - the rail, the Assistant's chat, the bar - is run through the real routes on the cold rail's synthetic home
(tests/processing/test_cold_rail_after_restart.py) and every SQL statement counted, on every connection. Each is asked ONCE: the socket's
hello sent every one of them round a second time (website/test/live.test.mjs pins that it no longer does), which is this count twice.
The bound is today's count (53: the rail 12, setup 8 and 7, since 9, the bell 6, the chat 4) plus a margin: a read per rail row or per
task under any of them breaks it by hundreds. Invented people only."""
import pytest

from tests.processing.test_cold_rail_after_restart import _traced, home, restarted  # noqa: F401 - the shared home
from tests.processing.test_presses_count_statements import _count, c, desk  # noqa: F401

pytestmark = pytest.mark.timeout(300)

# ...in the order the page asks them (index.html's rail first, then the bundle's)
LOAD = ['/api/funnel/pile?fyi=50', '/api/settings', '/api/agents', '/api/build', '/api/problems', '/api/whoami', '/api/capabilities',
        '/api/voice/status?builtin=true', '/api/calendar/today', '/api/concierge', '/api/setup/first-run', '/api/demo', '/api/setup',
        '/api/runs/live?lines=4', '/api/calendar/upcoming?hours=1', '/api/ingest/status', '/api/since']
BOUND = 70


def test_the_first_screen_reads_no_row_per_rail_row(desk, monkeypatch):
    s, *_ = desk
    load = lambda: [c.get(p).raise_for_status() for p in LOAD]
    load()                                                       # ...what a first read makes once (the dock's task, a kept catalogue)
    n = _count(s, monkeypatch, load)
    assert n < BOUND, f'the {len(LOAD)} reads of the first screen ran {n} statements'
