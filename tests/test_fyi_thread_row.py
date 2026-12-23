"""ONE FYI ROW PER EMAIL THREAD (trust audit P2, 2026-10-28): three FYI mails on one thread with no task were three rows on the rail. They
are one row - the newest mail speaking, "+2" for the rest - and a press on it settles every mail it speaks for. A chat's lines are combined
by triage already, and a mail on a task is the task's row. Invented Northwind people only."""
from unittest import mock
from taskuary import funnel, processing_unread


def fyi(key, cid, when, channel='email', **kw):
    return {'key': key, 'kind': 'fyi', 'lane': 'fyi', 'cid': cid, 'when': when, 'channel': channel, 'unread': True, 'aliases': [], **kw}


def test_fyi_mails_on_one_thread_are_one_row_the_newest_speaking():
    cards = [fyi('processing:a', 'email:newsletter', '2026-10-28 07:00:00', unread=False),
             fyi('processing:b', 'email:newsletter', '2026-10-28 09:00:00'),
             fyi('processing:c', 'email:newsletter', '2026-10-28 08:00:00'),
             fyi('processing:d', 'email:other', '2026-10-28 08:30:00'),
             fyi('processing:e', 'teams:standup', '2026-10-28 08:00:00', channel='teams'),
             fyi('processing:f', 'teams:standup', '2026-10-28 09:00:00', channel='teams'),
             fyi('processing:g', 'email:newsletter', '2026-10-28 09:30:00', tid=7, kind='task', lane='asked')]
    got = {c['key']: c for c in processing_unread.fold_fyi_threads(cards)}
    assert set(got) == {'processing:b', 'processing:d', 'processing:e', 'processing:f', 'processing:g'}
    head = got['processing:b']
    assert (head['thread_n'], sorted(head['thread']), head['unread']) == (1, ['processing:a', 'processing:c'], True)      # ...a is read: not counted
    assert 'thread' not in got['processing:d'] and 'thread' not in got['processing:e'], 'a lone mail and a chat stay as they were'


def test_a_press_on_the_row_settles_every_mail_it_speaks_for():
    from taskuary.store import MemoryStore
    s, said = MemoryStore(), []
    head = fyi('processing:b', 'email:newsletter', '2026-10-28 09:00:00', thread=['processing:a', 'processing:c'])
    real = funnel.settle
    def spy(store, key, verb, *a, **kw):
        said.append(key)
        return real(store, key, verb, *a, **kw) if key == 'processing:b' else {}
    with mock.patch.dict(funnel._CACHE, {'store': s, 'pile': {'items': [head]}, 'full': None}), \
         mock.patch.object(funnel, 'settle', side_effect=spy), mock.patch.object(funnel, 'invalidate'), \
         mock.patch.object(s, 'set_funnel_state'):
        assert funnel.thread_of(s, 'processing:b') == ['processing:a', 'processing:c']
        funnel.settle(s, 'processing:b', 'surfaced', read=True)
    assert said == ['processing:b', 'processing:a', 'processing:c']


def test_a_batch_reads_the_thread_under_every_row_not_only_the_first():
    """A walk's FYI batch read only the FIRST row's folded thread (2026-11-03): each settle empties the rail cache `thread_of` reads, so
    from the second row on the mails under it stayed unread, and a "+3" row came back on the rail after the walk said it was done."""
    from taskuary import railwalk
    from taskuary.store import MemoryStore
    s, key = MemoryStore(), 'fyis:processing:b,processing:d'
    heads = [fyi('processing:b', 'email:audit', '2026-10-28 09:00:00', thread=['processing:a']),
             fyi('processing:d', 'email:payroll', '2026-10-28 09:30:00', thread=['processing:c', 'processing:e'])]
    every = {'processing:a', 'processing:b', 'processing:c', 'processing:d', 'processing:e'}
    for road in ('batch', 'walk'):
        said = []
        with mock.patch.dict(funnel._CACHE, {'store': s, 'pile': {'items': heads}, 'full': None}), \
             mock.patch.object(s, 'set_funnel_state', side_effect=lambda k, *a, **kw: said.append(k)), mock.patch('taskuary.concierge._stamp_next'):
            if road == 'batch': funnel.settle(s, key, 'surfaced', read=True)
            else: railwalk._effect(s, {'on': key, 'members': ['processing:b', 'processing:d'], 'kind': 'reads'}, heads, key, 'owner', 1)
        assert set(said) == every, f'{road}: {sorted(every - set(said))} never read'


def test_clearing_fyi_row_by_row_reads_every_thread_under_them():
    """"Clear the FYI" took the FYI to zero, then the rows came back with "+N" (TQ-1300): the Assistant's sweep settles row by row, each
    settle empties the rail cache, and from the second row on its folded mails were never read. The drawn threads outlive the cache."""
    from taskuary import concierge
    from taskuary.store import MemoryStore
    s, said = MemoryStore(), []
    heads = [fyi('processing:b', 'email:audit', '2026-10-28 09:00:00', thread=['processing:a']),
             fyi('processing:d', 'email:payroll', '2026-10-28 09:30:00', thread=['processing:c', 'processing:e'])]
    with mock.patch.dict(funnel._THREADS, {'store': None, 'by': {}}):
        funnel._keep_threads(s, heads)
        with mock.patch.dict(funnel._CACHE, {'store': s, 'pile': {'items': heads}, 'full': None}), \
             mock.patch.object(s, 'set_funnel_state', side_effect=lambda k, *a, **kw: said.append(k)):
            for h in heads: assert concierge._clear_one(s, h['key'], 'owner', 'cleared by the owner')
        assert set(said) == {'processing:a', 'processing:b', 'processing:c', 'processing:d', 'processing:e'}
        funnel._keep_threads(s, [fyi('processing:d', 'email:payroll', '2026-10-28 09:30:00')])
        assert funnel.thread_of(s, 'processing:d') == [], 'a row drawn alone forgets the thread it had'


def test_a_folded_mail_settles_alone_and_never_its_own_remembered_thread():
    """The walk table's world went 0.6s, 1, 3, 10, 48, 300s and CI timed out (2026-11-04): each mail under a row was settled with its OWN
    remembered thread (_THREADS keeps them past a read), which named the row above it again - mails on one thread settled each other on and
    on. A folded mail is settled once, alone."""
    from taskuary.store import MemoryStore
    s, said = MemoryStore(), []
    with mock.patch.dict(funnel._THREADS, {'store': s, 'by': {'processing:a': ['processing:b'], 'processing:b': ['processing:a']}}), \
         mock.patch.dict(funnel._CACHE, {'store': None, 'pile': None, 'full': None}), \
         mock.patch.object(s, 'set_funnel_state', side_effect=lambda k, *a, **kw: said.append(k)):
        funnel.settle(s, 'processing:a', 'surfaced', read=True)
    assert said == ['processing:a', 'processing:b']
