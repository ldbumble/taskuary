"""UI wake-ups (store._poke / one_poke): batched, deduplicated by content, and never a way to crash the poker."""
def test_a_nested_payload_poked_inside_a_batch_does_not_crash_the_poker():
    """The chat lane's poll ran while a settle held one_poke() on another thread. Its
    ingest-status poke carries a dict, and the held key was tuple(sorted(payload.items())) -
    a dict inside a dict key. The poll died with "unhashable type: 'dict'" and read nothing
    (whatsapp 2026-09-16, teams and telegram 2026-09-17); the traceback only appeared once the
    catch logged it. Held pokes are keyed by content, so the batch still shouts once per distinct
    wake-up, and content may nest."""
    from unittest import mock
    from taskuary.store import MemoryStore
    s = MemoryStore()
    sent = []
    with mock.patch('taskuary.live.emit', side_effect=lambda k, **p: sent.append((k, p))):
        with s.one_poke():
            s._poke('ingest-status', ingest={'state': 'running', 'what': 'syncing', 'lane': 'quick'})
            s._poke('ingest-status', ingest={'state': 'running', 'what': 'syncing', 'lane': 'quick'})   # same content: once
            s._poke('feed-changed', message_id=7)
    kinds = sorted(k for k, _ in sent)
    assert kinds == ['feed-changed', 'ingest-status'], sent
    assert next(p for k, p in sent if k == 'ingest-status')['ingest']['lane'] == 'quick'


def test_forgetting_a_funnel_state_nobody_had_wakes_no_tab():
    """The pile's own read clears an agent's notice on every transition it announces (funnel.announce); a stop or a finish had
    none, and the poke rebuilt every open tab's pile a second time 1.5 s after the read that caused it (the intake walk,
    2026-10-26: one mail arriving, two full rail reloads). A state that was there and went is still news."""
    from unittest import mock
    from taskuary.store import MemoryStore
    s = MemoryStore()
    sent = []
    with mock.patch('taskuary.live.emit', side_effect=lambda k, **p: sent.append(k)):
        s.clear_funnel_state('notice:404')
        s.clear_funnel_states(('ack',))
        assert sent == [], sent
        s.set_funnel_state('notice:7', 'ack', 'owner')
        sent.clear()
        s.clear_funnel_states(('ack',))
        assert sent == ['feed-changed'], sent
        s.set_funnel_state('notice:8', 'notice', 'owner')
        sent.clear()
        s.clear_funnel_state('notice:8')
        assert sent == ['feed-changed'], sent


def test_a_wake_up_written_on_one_thread_is_never_held_in_another_threads_batch():
    """A walk, 2026-12-13: his no on a card a call waited at was written while the chat's worker held one_poke() on another thread - the
    batch was one attribute of the store, so his no's wake-up went into that batch and the call held at the card heard nothing until the
    worker's batch ended (30 s here, 116 s on CI). Each thread's batch is its own: a write on another thread wakes what waits at once."""
    import threading
    from unittest import mock
    from taskuary import presswait
    from taskuary.store import MemoryStore
    s, moved, inside, done = MemoryStore(), [], threading.Event(), threading.Event()
    def worker():
        with s.one_poke(): inside.set(); done.wait(5)
    t = threading.Thread(target=worker, daemon=True); t.start(); inside.wait(5)
    with mock.patch('taskuary.live.emit'), mock.patch.object(presswait, 'moved', side_effect=lambda *a, **k: moved.append(a[1])):
        s._poke('task-changed', task_id=7)
        assert moved == [7], 'his no wakes the held call now, not when another thread\'s batch ends'
        done.set(); t.join(5)
