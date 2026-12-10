"""THE OWNER'S OWN HISTORY, FOR AN AGENT: Taskuary's mail and messages, searched by sender, subject, words and date - read-only.

A researcher asked to read a colleague's email about a meeting topic had no way into the history Taskuary already holds, so it wrote
code of its own to go and find the mail (the owner, 2026-10-21: it should look in Taskuary's own history first). This is that way in,
behind `taskuary --search` / `--message` (cli.py) and GET /api/agent/messages (server.py): a session reads it on its OWN task
(guard.owns_task), and a stranger's session never (guard.stranger_denied refuses it, and its brief does not name it).
"""
import re
from datetime import date
from .routing import tokens
from .store import task_ref
from . import textsim
from .agenttools import echo as _echo                 # a value the agent gave, bounded with its cut marked

SNIP = 240


def _who(r: dict) -> str:
    name, mail = str(r.get('FromName') or '').strip(), str(r.get('FromEmail') or '').strip()
    return f'{name} <{mail}>' if name and mail and name != mail else name or mail or '?'


def _hit(r: dict) -> dict:
    body = ' '.join(str(r.get('Preview') or r.get('BodyText') or '').split())
    return {'id': r['MessageId'], 'when': str(r.get('SentAt') or ''), 'from': _who(r), 'subject': str(r.get('Subject') or ''),
            'snippet': body[:SNIP] + ('…' if len(body) > SNIP else ''), 'thread': str(r.get('ConversationId') or ''),
            'channel': str(r.get('Channel') or ''), 'task': task_ref(r['TaskId']) if r.get('TaskId') else ''}


def _day(x, name: str) -> str:
    """A date filter as YYYY-MM-DD, '' when none is given. One it cannot read is a ValueError: compared as text, "yesterday" filtered out
    every message and the agent was told nothing matched - about the mailbox, when the trouble was the date."""
    d = str(x or '').strip()[:10]
    if not d: return ''
    try: return date.fromisoformat(d).isoformat()
    except ValueError: raise ValueError(f'{name} {_echo(x, 40)!r} is not a date - give it as YYYY-MM-DD') from None


class Walled(ValueError):
    "A read of mail in an account of another profile: nothing was read, and its words are what the call is answered with (workstreams.move_card)."


def mine(store, tid, m: dict) -> bool:
    """THE ONE CHECK OF A MAIL READ, for every door an agent reads mail by (a search, a message, its thread, a file on it): the agent on
    task `tid` reads its own task's messages, and mail in an account its task may use (workstreams.may_use). No `tid`: the owner's own read."""
    from .workstreams import may_use
    return not tid or str(m.get('TaskId') or '') == str(tid) or may_use(store, tid, m.get('SourceName'), m.get('Channel') or 'email')


def reader(store, tid):
    "mine, for many rows: one ask per account, however many messages it holds."
    seen = {}
    def ok(r):
        k = (r.get('Channel'), r.get('SourceName'), str(r.get('TaskId') or '') == str(tid))
        if k not in seen: seen[k] = mine(store, tid, r)
        return seen[k]
    return ok


def wall(store, tid, m: dict, act: str):
    "Raise Walled, its move card up on the task with `act` as the agent's next act, when message `m` is not `tid`'s to read (mine)."
    if mine(store, tid, m): return
    from .workstreams import move_card
    mv = move_card(store, tid, m.get('SourceName'), act, m.get('Channel') or 'email')
    raise Walled(mv['says'] if mv else 'that mail is in an account of another profile: nothing was read')


def search(store, sender: str = '', subject: str = '', words: str = '', since: str = '', until: str = '', limit: int = 20, tid: int = None) -> list:
    """Messages matching every filter given, best match first when there are words, else newest first. `since`/`until` are dates
    (YYYY-MM-DD) on when it was SENT, `until` inclusive. The Assistant's own chat is not mail and is never a hit - nor, for the agent
    on task `tid`, is mail in an account of another profile (workstreams.may_use) - nor that task's own lines, which its agent has already: the
    walks, 2026-12-07, every search's first hit was the task's own opening line, and "nothing known" never read as nothing."""
    may, own = reader(store, tid), str(tid or '')
    ok = lambda r: may(r) and not (own and str(r.get('TaskId') or '') == own)
    who, subj = str(sender or '').strip().lower(), tokens(subject)       # ...a subject by its words, any order: a phrase to the letter missed "FW: Payroll Accruals - November"
    want = tokens(f'{subject or ""} {words or ""}')
    lo, hi = _day(since, 'since'), _day(until, 'until')
    try: limit = max(1, min(int(limit or 20), 100))
    except (TypeError, ValueError): raise ValueError(f'limit {_echo(limit, 20)!r} is not a number - give how many messages, like 20') from None
    # ...AND WHEN NOTHING HAS EVERY WORD, THE MESSAGES WITH THE MOST OF THEM (walk 34, 2026-11-30): mail about a bakery's sourdough never
    # named the bakery, the search for both answered "No message matches", and the agent wrote a post from nothing it had read. A partial
    # hit carries the words it has and the ones it lacks, and says() calls it partial
    got = _found(store, want, who, subj, lo, hi, limit, ok) or (_found(store, want, who, subj, lo, hi, limit, ok, part=True) if len(want) > 1 else [])
    # ...BUT NEVER "NO MESSAGE MATCHES" OVER ITS OWN (the real-AI walk, 2026-12-08: a name searched alone was answered no match while the task's own
    # opening message held it, and the agent told him nobody had written of her): where nothing else has the words, its own that do, said as its own
    return got or ([{**h, 'own': True} for h in _found(store, want, who, subj, lo, hi, limit, may)] if own else [])


def _found(store, want, who, subj, lo, hi, limit, ok, part=False) -> list:
    """Hits with every word of `want` in the index's order - or, `part`, with any of them: most words first, then a word in the sender, then newest.
    A word a partial hit "has" is the WHOLE word, as the index holds it and the full match reads it - asked of the index word by word: a
    replay, 2026-12-09, had a three-letter word answered with every mail of a colleague whose first name began with it, pages of it."""
    idx = {w: store.message_search([w], who, 3650) for w in want} if part else {}
    if part: ids = None if None in idx.values() else list(dict.fromkeys(i for v in idx.values() for i in v))
    else: ids = store.message_search(want, who, 3650) if (want or who) else None
    if ids is None:                                  # no index (or nothing to match on): the newest, scanned
        from .concierge import newest_rows
        rows = newest_rows(store, 3650)
    else:
        rank = {i: n for n, i in enumerate(ids)}
        # ...every one the index found, whatever list shows it (`every`): history, his own sent copy and one skipped at the first sync are saved mail too
        rows = sorted(store.feed(limit=len(ids) or 1, days=3650, ids=ids, live_state=(), every=True), key=lambda r: rank[r['MessageId']])
    out = []
    for r in rows:
        if r.get('Channel') == 'assistant' or not ok(r): continue
        if who and who not in f"{r.get('FromName') or ''} {r.get('FromEmail') or ''}".lower(): continue
        if subj and not all(w in str(r.get('Subject') or '').lower() for w in subj): continue
        has = set(tokens(f"{r.get('Subject') or ''} {r.get('Preview') or ''} {r.get('BodyText') or ''} {_who(r)}"))
        got = [w for w in want if (w in has if ids is None else r['MessageId'] in idx[w])] if part else [w for w in want if w in has]
        if part and not got or not part and ids is None and want and len(got) < len(want): continue
        sent = str(r.get('SentAt') or '')[:10]
        if (lo and sent < lo) or (hi and sent > hi): continue
        out.append({**_hit(r), 'matched': got, 'missing': [w for w in want if w not in got]} if part else _hit(r))
        if not part and len(out) >= limit: break
    if not part: return out
    return sorted(out, key=lambda h: (len(h['matched']), any(w in h['from'].lower() for w in h['matched']), h['when']), reverse=True)[:limit]


def message_id(x) -> int:
    """A message's id as Taskuary writes it anywhere an agent reads one: 1073, '1073', 'm1073' (the Assistant's and the brief's own
    spelling), '[1073]' or '#1073'. The agent was handed "message m1073" and read_message and `--message` both refused it as no number,
    twice each, before it gave up on the mail (2026-10-28). Structure only - an id, never words."""
    if isinstance(x, bool): raise ValueError(f'{x!r} is not a message id - one looks like m1073 or 1073')
    if isinstance(x, int): return x
    m = re.fullmatch(r'\s*[\[#(]?\s*[mM]?\s*(\d+)\s*[\])]?\s*', str(x if x is not None else ''))
    if not m:
        from .agenttools import refusal
        raise ValueError(refusal(f'{_echo(x, 40)!r} is not a message id - one looks like m1073 or 1073', see=('search_messages', 'lists them')))
    return int(m.group(1))


def message(store, mid, tid=None) -> dict | None:
    """One message in full, with the thread it is on (oldest first, the owner's own replies included) and its attachments by the ids
    read_attachment and sign_form take, by either door - None when there is none. `tid`: read for the agent on that task - Walled when
    it is mail of another profile, and the thread shown is the part of it in accounts the task may use (mine)."""
    m = store.get_message(message_id(mid))
    if not m or m.get('Channel') == 'assistant': return None
    wall(store, tid, m, f"read message m{m['MessageId']}")
    thread = list(filter(reader(store, tid), store.thread_messages(m.get('ConversationId'), m.get('Subject'), 40) or [m]))
    # ...with the addresses its words carry (channels.kept_links): "pay at the link below" was read whole and still had no link in it
    from .channels import kept_links
    from . import linkdocs, mailfiles
    return {**_hit(m), 'body': str(m.get('BodyText') or ''), 'to': str(m.get('RecipientsJson') or ''), 'links': kept_links(m),
            'messages': [_hit(x) for x in thread if x.get('Channel') != 'assistant'],
            'attachments': [{'id': x['AttachmentId'], 'name': x.get('Name'), 'bytes': x.get('Size')} for x in mailfiles.sent(store, m)],
            # ...and the documents its words link to (linkdocs), read by read_attachment `document` - a shared sheet is the mail's file too
            'documents': [{'document': f"m{m['MessageId']}/{d['id']}", 'name': linkdocs.name_of(d, linkdocs.peek(d)), 'url': d['url']}
                          for d in linkdocs.of_msg(m)]}


def says(hits: list, store=None, tid=None) -> str:
    """The hits as an agent reads them at its prompt: one block each, the id first - what `taskuary --message ID` opens - and, with the
    `store` to ask, how far the saved mail reaches in each folder (reach): an empty mailbox read "try fewer words" to an agent searching
    mail that was never there, and it searched on and told the owner nothing was found."""
    far = reach(store, tid) if store is not None else ''
    if not hits:
        return 'No message in Taskuary matches that. ' + (far if far.startswith('Taskuary holds no') else
                                                          f'{far} Try fewer words, only the sender, or a wider date range.'.strip())
    # ...partial hits said as partial, each with the words it has and lacks: near the ask, not the thing asked for - and the task's own as its own
    part = ('No message outside this task matches that - only these of its own:\n\n' if hits[0].get('own') else
            'No message has every one of those words. These are PARTIAL matches, the most words first:\n\n' if hits[0].get('missing') else '')
    return part + '\n\n'.join(f"[{h['id']}] {h['when']} - {h['from']}\n{h['subject']}" + (f"  ({h['task']})" if h['task'] else '')
                       + (f"\nhas {', '.join(h['matched'])} - not {', '.join(h['missing'])}" if h.get('missing') else '')
                       + (f"\nthread {h['thread']}" if h['thread'] else '') + (f"\n{h['snippet']}" if h['snippet'] else '') for h in hits) + (f'\n\n{far}' if far else '')


_FOLDER = "CASE WHEN COALESCE(Direction, 'in') = 'out' THEN 'sent' ELSE 'inbox' END"
_SAVED = "COALESCE(Channel, '') != 'assistant' AND COALESCE(SentAt, '') != ''"
def reach(store, tid=None) -> str:
    """HOW FAR THE SAVED MAIL REACHES, FOLDER BY FOLDER, FROM WHAT IS STORED (his live task, 2026-12-02: "runs from 2024" sent an agent
    after six months of mail the store held little of before August - its first day was one old thread's): each account's Inbox and Sent
    (a chat by its channel) with how many are saved, the first and last day, and the day the newest nine in ten begin - or that there are
    none. Where a mailbox the agent on task `tid` may use is connected, that it is read itself with mailboxread.TOOL."""
    from . import words
    from .mailboxread import TOOL, boxes
    try: box = bool(boxes(store, tid))
    except Exception: box = False
    own = f' The connected mailbox itself, past what is saved: {TOOL}.' if box else ''
    rows = store._rows(f"SELECT COALESCE(SourceName, '') AS src, COALESCE(Channel, '') AS ch, {_FOLDER} AS f, COUNT(*) AS n, MIN(SentAt) AS lo, "
                       f"MAX(SentAt) AS hi FROM message WHERE {_SAVED} GROUP BY src, ch, f ORDER BY n DESC") or []
    if not rows:
        return ("Taskuary holds no saved mail or messages at all yet - no mailbox has been read, so searching again finds nothing." + own if box else
                f"Taskuary holds no saved mail or messages at all yet - no mailbox has been read, so searching again finds nothing. Tell "
                f"the owner, with the place a mailbox is connected: {words.link('mail')}.")
    def most(r) -> str:
        if r['n'] < 10: return ''
        x = store._one(f"SELECT SentAt FROM message WHERE {_SAVED} AND COALESCE(SourceName, '') = ? AND COALESCE(Channel, '') = ? AND {_FOLDER} = ? "
                       "ORDER BY SentAt LIMIT 1 OFFSET ?", (r['src'], r['ch'], r['f'], r['n'] // 10)) or {}
        d = str(x.get('SentAt') or '')[:10]
        return f', nine in ten since {d}' if d > str(r['lo'])[:10] else ''
    name = lambda r: f"{r['src']} {r['f']}" if r['ch'] == 'email' else ' '.join(x for x in (r['ch'], r['src'] and f"({r['src']})") if x)
    return ('Its saved mail, by folder: ' + '; '.join(f"{name(r)} {r['n']:,} saved, {str(r['lo'])[:10]} to {str(r['hi'])[:10]}{most(r)}" for r in rows[:8])
            + (f'; and {len(rows) - 8} more' if len(rows) > 8 else '') + '.' + own)


def meeting_reads(store, who: list, subject: str, per: int = 3, cap: int = 12, tid=None) -> list:
    """What the saved mail already says about a meeting's people and its subject - the opening reads of Prepare (the owner,
    2026-10-25: "an agent to research about person and topic through your mails"). Handed to the agent in its brief, so a brain
    with no shell starts from the same history a CLI would search; the agent searches on from there. `tid`: the task whose brief it is (mine)."""
    out, seen = [], set()
    def safe(f, *a, **k):
        try: return f(*a, **k)
        except Exception: return []
    reads = [safe(search, store, sender=w, limit=per, tid=tid) for w in (who or [])[:6] if str(w or '').strip()] + [safe(on_subject, store, subject, per + 2, tid=tid)]
    for hits in reads:
        for h in hits:
            if h['id'] in seen: continue
            seen.add(h['id']); out.append(h)
    return out[:cap]


def on_subject(store, subject: str, k: int, days: int = 365, pool: int = 400, tid=None) -> list:
    """Saved mail ALIKE IN MEANING to `subject` (a task's title), nearest first - textsim over the recent mail. No embedder: none, never
    a word match standing in for meaning (a title's 'brief me before the' is not what the mail is about)."""
    if not str(subject or '').strip(): return []
    from .concierge import newest_rows
    ok = reader(store, tid)
    try: rows = [r for r in newest_rows(store, days, cap=pool) if r.get('Channel') != 'assistant' and ok(r)]
    except Exception: return []
    got = textsim.rank(store, subject, [(r['MessageId'], f"{r.get('Subject') or ''}. {r.get('Preview') or ''}") for r in rows], k=k)
    by = {r['MessageId']: r for r in rows}
    return [_hit(by[i]) for i, _ in (got or []) if i in by]
