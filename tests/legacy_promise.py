"""A task made from the owner's promise BEFORE 2026-12-12, when a promise was a task of its own (store.task_for_promise, gone: a promise is owed
on the task it was made on now - taskuary/owed.py). Homes still hold such tasks open, so what reads them (Came from, Reply, delivery) is kept
and tested on this shape."""


def promise_task(s, mid: int, what: str, due=None) -> int:
    m = s.get_message(mid) or {}
    other = s.last_inbound_in(m['ConversationId']) if m.get('ConversationId') else None
    subj = ' '.join(str(m.get('Subject') or '').split())
    tid = s.create_task({'Title': what[:1].upper() + what[1:], 'Kind': 'task', 'Status': 'open', 'Assignee': 'owner', 'Source': m.get('Channel') or 'email',
                         'Summary': f"You told {(other or {}).get('FromName') or 'them'} on {str(m.get('SentAt') or '')[:10]}" + (f' re "{subj}"' if subj else '') + f' you would {what}.',
                         'SourceRef': f'promise:{mid}', 'DueAt': due}, 'promise')
    s.arrive(mid, tid, free=True)
    return tid
