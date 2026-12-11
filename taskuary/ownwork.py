"""The timeline rows for work that did not arrive from outside.

The Timeline is built from `message`, which made it an inbox: a task the owner started from the
Board or the Tasks tab had no message, so it had no row, so an agent could work for forty minutes
and the page that is supposed to be the record of the day said nothing about it. Half the day was
missing from the one screen the owner watches - and the half that was missing is the half they
started themselves.

So work that begins inside Taskuary gets a row too, on channel `own`, stamped at the moment it
actually began (not the moment we noticed). Two makers:

- `ensure` - a session is opening on a task nothing has ever written about. Called from the two
  places a session can start, so wherever the click was, the rail shows it.
- `note` - the one row that is genuinely YOURS rather than something that happened to you: a
  reminder, an idea, a thing to come back to. Kind `note`, so nothing triages it, nothing
  dispatches an agent at it, and nothing drafts a reply to anybody.

A note's row is stamped with WHEN IT IS FOR, not when it was typed. The timeline is a clock, so
"chase this Tuesday" is a row that sits in Tuesday - out of the way until Tuesday, and then at
the top of the day, which is the whole behaviour a reminder needs and none of the machinery a
due-date column would have cost.
"""
from datetime import datetime
from loguru import logger

CHANNEL = 'own'
KIND = 'note'                      # the task kind a note-to-self creates
SOURCE = 'you'                     # what the row says it came from
def is_own(m) -> bool: return str((m or {}).get('ExternalId') or '').startswith(f'{CHANNEL}:')    # ...the task's own row: his ask from New (own_row)


def _stamp(when=None) -> str:
    if isinstance(when, datetime): return when.strftime('%Y-%m-%d %H:%M:%S')
    s = str(when or '').strip()
    return s[:19].replace('T', ' ') if s else datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def row_for(store, tid: int):
    """The own-row already on this task, if any."""
    return next((m for m in store.list_messages(tid) if (m.get('Channel') or '') == CHANNEL), None)


# A ROW SIGNED "YOU" CARRIES ONLY WHAT YOU SAID (the owner, 2026-10-21). A task Taskuary opened for you can carry its own brief in
# Summary - a skill built with AI holds the setup instructions and the example email's raw record there - and the row showed that
# under "You" in The conversation. Such a task's row reads the owner's own first words instead.
BRIEFED = ('assistant:skill',)


def his(store, t: dict) -> str:
    """THE WORDS HE TYPED THAT MADE TASK `t` - '' where he typed none. Only a task he made himself, and never what a sender wrote: the task he
    makes of a mail is his too, and keeps the sender's own words as its Summary (ingest.task_from_message) - read by OriginBase alone, an
    address in a vendor's mail was one he had given (ledger), its folder one he had named (readgate), its link one he had sent (linkdocs).
    The one reader of whose words a Summary is."""
    s = str((t or {}).get('Summary') or '').strip()
    if not s or t.get('OriginBase') != 'owner': return ''
    from .ingest import own_ask
    return '' if any(own_ask(m).strip() == s for m in store.list_messages(t['TaskId'])) else s


def yours(store, t: dict) -> str:
    if str(t.get('SourceRef') or '') not in BRIEFED: return str(t.get('Summary') or '').strip()
    from . import general
    said = next((c for c in store.list_comments(t['TaskId']) if c.get('ActorType') == general.USER_TYPE), None)
    return str((said or {}).get('Body') or t.get('Title') or '').strip()


def ask(store, t: dict, row: dict = None) -> dict | None:
    """HIS OWN WORDS THAT OPENED TASK `t` - what its chat begins with (conversation.items): {'text', 'files'}, as a line of his is read
    (general.his_line) - None where something else opened it: a workflow's run, the dock's conversation, a task with no owner's words at all.
    `row`: its own row, where one is filed already (ensure)."""
    if not t or t.get('SourceRef') == 'assistant:dock' or t.get('Source') == 'workflow': return None
    if not row and (t.get('OriginBase') != 'owner' or (t.get('Summary') and not his(store, t))): return None        # ...no row yet: only his own words (his)
    # ...his words, and the files he attached to them - the task's own Files field (store.files_of): the row holds the words, the task the files
    from .store import files_of
    words = str((row or {}).get('BodyText') or '').strip() or yours(store, t) or str(t.get('Title') or '').strip()
    return {'text': words, 'files': files_of(t)} if words else None


def ensure(store, tid: int, when=None, why: str = '', actor: str = 'owner'):
    """Give a task a timeline row if nothing else already speaks for it. Returns the message id,
    or None when the task already has one (from mail, chat, a report, or an earlier session).

    Never raises: a missing timeline row is a cosmetic loss and must not stop a session from
    opening. That is the whole reason this is a separate function and not an inline insert."""
    try:
        t = store.get_task(tid)
        if not t: return None
        if t.get('SourceRef') == 'assistant:dock': return None
        # a workflow's run already says where it came from (workflows.of_task) - its brief is no message from anybody
        if t.get('Source') == 'workflow': return None
        if [m for m in store.list_messages(tid) if m.get('Status') != 'context']: return None
        at = _stamp(when)
        mid = store.add_message({
            'TaskId': tid, 'ExternalId': f'own:{tid}', 'ConversationId': f'own:{tid}',
            'Channel': CHANNEL, 'SourceName': SOURCE, 'Subject': t.get('Title') or 'Untitled',
            # ...his WORDS: the files he attached are named on his line in the chat (ask), never read out as a path in his message
            'FromName': 'You', 'SentAt': at, 'BodyText': yours(store, t),
            'Status': 'routed'})
        store.add_route(mid, tid, 'own', None,
                        why or 'you started this yourself - no message came in, so the timeline '
                               'carries the work instead', [], actor)
        return mid
    except Exception as e:
        logger.warning(f'could not put task {tid} on the timeline: {e}')
        return None


def note(store, title: str, body: str = '', when=None, actor: str = 'owner') -> dict:
    """A note to yourself: a reminder, an idea, a thing to come back to.

    It is a task so it can be found, listed and closed like everything else - but kind `note`,
    which is outside every routing rule in the app: triage never sees it (nothing arrived),
    auto_start_ok starts only coding and general work, and general.handles does not claim it,
    so it never opens a chat either. Nothing works it. That is the point."""
    title = ' '.join(str(title or '').split())[:300]
    if not title: raise ValueError('a note with no words is not a note')
    at = _stamp(when)
    tid = store.create_task({'Title': title, 'Summary': str(body or '').strip(), 'Kind': KIND,
                             'Status': 'open', 'Priority': 'normal', 'Source': CHANNEL,
                             'OriginBase': 'owner'}, actor)
    mid = store.add_message({'TaskId': tid, 'ExternalId': f'own:note:{tid}', 'ConversationId': f'own:{tid}',
                             'Channel': CHANNEL, 'SourceName': SOURCE, 'Subject': title,
                             'FromName': 'You', 'SentAt': at, 'BodyText': str(body or '').strip(),
                             'Status': 'routed'})
    store.add_route(mid, tid, 'own', None, 'a note you left yourself - nothing is working it, and nothing will', [], actor)
    store.audit('task', tid, 'note', actor, detail={'at': at})
    return {'taskId': tid, 'messageId': mid, 'at': at}
