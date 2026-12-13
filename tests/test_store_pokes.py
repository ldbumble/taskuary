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


def test_a_batch_on_one_thread_never_holds_another_threads_wake_up():
    """Item 5 of the design review, 2026-12-13 (traced on Windows): the agent's call waited at its card inside its request's own batch, and
    his no on another thread was poked into THAT batch - the waiting call never heard it until it gave up 30 s later. A batch holds its own
    thread's wake-ups; another thread's go out at once."""
    import threading
    from unittest import mock
    from taskuary import presswait
    from taskuary.store import MemoryStore
    s = MemoryStore()
    tid = s.create_task({'Title': 'Launch post', 'Kind': 'general', 'Status': 'open'}, 'owner')
    told, inside, done = [], threading.Event(), threading.Event()
    def waiting_call():
        with s.one_poke(): inside.set(); done.wait(5)
    t = threading.Thread(target=waiting_call); t.start(); inside.wait(5)
    try:
        with mock.patch.object(presswait, 'moved', lambda st=None, tid=None, landed=True: told.append(tid)):
            s._poke('task-changed', task_id=tid)                     # ...his press, on its own thread
        assert told == [tid], 'his press woke the waiting call at once'
    finally: done.set(); t.join(5)
