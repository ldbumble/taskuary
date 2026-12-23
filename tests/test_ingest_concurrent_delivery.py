from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from taskuary import firstrun, ingest
from taskuary.store import MemoryStore


@pytest.mark.parametrize('threads', [(None, None), ('one', 'two'), (None, 'two')])
def test_one_delivery_is_classified_once_even_when_thread_metadata_differs(monkeypatch, threads):
    store = MemoryStore()
    first, release, repeated = Event(), Event(), Event()
    calls = []

    def classify(store, msg, *args):
        calls.append(msg['external_id'])
        if len(calls) == 1:
            first.set()
            assert release.wait(10)
        elif msg['external_id'] == 'original':
            repeated.set()
        return {'intent': 'fyi', 'confidence': 1, 'reason': 'test'}

    def deliver(external, conv):
        msg = dict(firstrun.PROOF, channel='email', external_id=external, conversation_id=conv)
        return ingest.ingest_message(store, msg, llm=lambda *a, **kw: 'unused')['status']

    monkeypatch.setattr(ingest, '_classify', classify)
    with ThreadPoolExecutor(max_workers=3) as pool:
        a = pool.submit(deliver, 'original', threads[0])
        try:
            assert first.wait(5)
            b = pool.submit(deliver, 'original', threads[1])
            assert pool.submit(deliver, 'unrelated', None).result(timeout=5) == 'filed'
            assert not repeated.wait(.1)
        finally:
            release.set()
        assert (a.result(), b.result()) == ('filed', 'duplicate')
    assert calls == ['original', 'unrelated']
    assert store.cx.execute("SELECT count(*) FROM message WHERE ExternalId='original'").fetchone()[0] == 1
