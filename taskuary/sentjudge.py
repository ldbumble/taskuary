"""What the owner's own sent words MEAN: did they ask the other side for something, did they promise something - what,
and by when - and did a later message of theirs deliver an earlier promise. The model reads it; code only validates.

Two regexes used to decide this (assistant._ASKS / _PROMISE, 2026-08-29) and, worse, decided which threads the Advisor
was allowed to SEE: "On it, by EOD" was no promise, "I can have it to you Friday" was nothing at all, and a promise
vanished the moment the other side wrote "Great, thanks!" (the owner, 2026-10-11: "remove all the old garbage code ...
Everything should be ai"). Now each sent message is judged ONCE (sent_verdict, by MessageId), in one batched light-model
call per Advisor run, and a promise stays open until a LATER message of the owner's is judged to deliver it - the judge
sees the thread's open promises when it reads that later message, and the owner's later words when it reads the promise
(so the order messages are judged in never matters).

No brain is not a verdict: nothing is guessed, and the summaries say promises and asks cannot be tracked (blind()).
"""
import threading
from datetime import datetime, timedelta
from loguru import logger
from . import aiusage
from .timewords import plural
from .store import task_ref
from . import shipped

DAYS = 30                  # the Advisor's window (assistant.DAYS): how far back sent words are read
BATCH = 40                 # messages per call - a first run on a full Sent folder catches up over a few runs
SILENT = 6                 # passes one message alone may go unanswered before it is set aside
ROOM = 100                 # answer tokens one verdict may take: the default for a whole answer (llm.MAX_TOKENS) cut a batch of a dozen off mid-list
WORDS = 600                # characters of each message's own words the model reads
LATER = 3                  # later messages of the owner's on the thread shown beside a promise

SYSTEM = shipped.prompt('sentjudge')
WANT = {'type': 'object', 'required': ['verdicts'], 'properties': {'verdicts': {'type': 'array', 'items': {
    'type': 'object', 'required': ['id', 'asks_them', 'promise'],
    'properties': {'id': {'type': 'string'}, 'asks_them': {'type': 'boolean'}, 'promise': {'type': 'boolean'}, 'what': {'type': 'string', 'description': 'One short verb phrase naming the commitment, without commentary.', 'maxLength': 120},
                   'due': {'type': ['string', 'null']}, 'delivered': {'type': 'boolean'}, 'delivers': {'type': 'array', 'items': {'type': 'string'}},
                   'task': {'type': ['integer', 'null']}}}}}}
_LOCK = threading.Lock()   # one judging pass at a time: the Advisor and the digest firing together would pay twice


def _since(days): return (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d %H:%M:%S')
def _ts(s): return str(s or '')[:19].replace('T', ' ')
def _words(m: dict, n: int = WORDS) -> str:
    from .triage import own_words
    return ' '.join(own_words(str(m.get('BodyText') or '')).split())[:n]
def _day(s) -> str:
    try: return datetime.fromisoformat(_ts(s)).strftime('%a %d %b %Y')
    except ValueError: return str(s or '')[:10]
def _date(v) -> str | None:
    try: return datetime.fromisoformat(str(v).strip()[:10]).strftime('%Y-%m-%d') if v else None
    except ValueError: return None


def _brain(store, llm):
    if llm is not None: return llm
    from .llm import build_llm
    try: return build_llm(store, job='triage')
    except Exception as e:
        logger.debug(f'sentjudge: no model - {e}'); return None


def open_work(store, m: dict) -> list:
    """The open tasks a sent message ON NO TASK may be part of: what touches it by thread, subject or a shared id (as triage is shown,
    context.recent_open), and what the owner was working in the hours before they sent it (context.worked_before). A message
    already on a task is its thread's - [] then. Evidence for the judge's `task`; nothing here joins anything."""
    if m.get('TaskId'): return []
    from . import context
    seen, out = set(), []
    msg = {'conversation_id': m.get('ConversationId'), 'subject': m.get('Subject'), 'body': m.get('BodyText'), 'channel': m.get('Channel')}
    for w in context.recent_open(store, msg) + context.worked_before(store, m.get('SentAt')):
        if w['tid'] not in seen: seen.add(w['tid']); out.append(w)
    return out


def _item(store, m: dict, open_: list, later: list, work: list = ()) -> str:
    to = store.last_inbound_in(m['ConversationId']) or {}
    out = [f"[m{m['MessageId']}] sent {_day(m.get('SentAt'))} to {to.get('FromName') or to.get('FromEmail') or 'them'} "
           f"re \"{' '.join(str(m.get('Subject') or '').split())[:90]}\":\n  \"{_words(m)}\""]
    # ...and THE MESSAGE IT ANSWERS (the night run, 2026-11-09): the owner's "sending it tonight" on a chat became a task titled "Send it" -
    # their words alone never say what "it" is, and a chat line has no subject to say it either
    if (q := store.inbound_before(m['ConversationId'], m.get('SentAt'))) and (w := _words(q, 300)):
        out.append(f"  THE MESSAGE IT ANSWERS, from {q.get('FromName') or q.get('FromEmail') or 'them'}: \"{w}\"")
    if open_: out.append('  OPEN PROMISES on this thread: ' + '; '.join(
        f"[m{p['MessageId']}] \"{p.get('PromiseWhat') or _words(p, 120)}\"" + (f" (due {p['PromiseDue']})" if p.get('PromiseDue') else '') for p in open_))
    if later: out.append('  YOUR LATER WORDS on this thread: ' + '; '.join(f"{_day(x.get('SentAt'))}: \"{_words(x, 200)}\"" for x in later))
    if work: out.append('  OPEN WORK (this message is on no task yet): ' + '; '.join(
        f"[task {w['tid']}] \"{w['title'][:120]}\"" + (f" - {w['summary']}" if w.get('summary') else '') + f" ({w['why']})" for w in work))
    return '\n'.join(out)


def kept_done(store, mid: int):
    "A promise kept_on a task was delivered: the check-back set for it there has nothing left to look for (one the agent set is its own)."
    from . import checkback, owed
    m, v = store.get_message(mid) or {}, store.sent_verdict(mid) or {}
    t = store.get_task(m['TaskId']) if m.get('TaskId') else None
    if (c := checkback.of_task(t)) and c['what'] == owed.check_what(store.promisee(m), v.get('What'), v.get('Due')): checkback.cancel(store, t['TaskId'], 'promise')


def _commitment(v):
    # Keep the obligation even when a provider ignores the schema. Never put an
    # overlong explanation or a truncated fragment on the owner's reminder.
    phrase = ' '.join(str(v.get('what') or '').split())
    return phrase if len(phrase) <= 120 else 'follow up on the sent message'


class Unreadable(ValueError): "The model answered, and its answer holds no verdicts: a smaller batch may do - a call that failed is no such thing."


def _ask(llm, items: list) -> list:
    from .llm import MAX_TOKENS, ask_json
    a = ask_json(llm, SYSTEM, f"TODAY: {datetime.now().strftime('%a %d %b %Y')}\n\n" + '\n\n'.join(items), want=WANT, need=('verdicts',),
                 max_tokens=MAX_TOKENS + ROOM * (len(items) - 1))
    got = (a.data or {}).get('verdicts') if isinstance(a.data, dict) else None
    if not isinstance(got, list): raise Unreadable(f"the judge's answer held no verdicts: {(a.error or a.raw)[:160]}")
    return [v for v in got if isinstance(v, dict)]


@aiusage.named('sent.judge')
def judge(store, llm=None, days: int = DAYS) -> int:
    """Read the owner's sent messages in the window that have no verdict yet - ONE call, at most BATCH of them, newest
    first - and keep each answer. Nothing unjudged costs nothing (no model is even built). Returns how many were judged.
    An answer that cannot be read halves the next call's batch, as the reflection's does (learning.reflect), until the one message that breaks
    it is alone, asked once more and set aside, said in the log: asked whole again every pass, one bad batch was paid for all day and nothing was ever judged."""
    with _LOCK:
        from .llm import NoAnswer
        size = int(store.get_setting('sent_judge_batch') or BATCH)
        rows = store.sent_unjudged(_since(days), size)
        if not rows: return 0
        llm = _brain(store, llm)
        if llm is None: return 0
        ctx, items = {}, []
        for m in rows:
            cid, at = m['ConversationId'], _ts(m.get('SentAt'))
            open_ = [p for p in store.open_promises(_since(days), at, cid) if p['MessageId'] != m['MessageId'] and _ts(p.get('SentAt')) < at]
            later = store.own_sent_on_thread(cid, after=at, limit=LATER)
            work = open_work(store, m)
            ctx[f"m{m['MessageId']}"] = (m, {f"m{p['MessageId']}": p['MessageId'] for p in open_}, later, {w['tid'] for w in work})
            items.append(_item(store, m, open_, later, work))
        fits = lambda n: n != size and store.set_setting('sent_judge_batch', str(n), 'sentjudge')
        try:
            got = {}
            for verdict in _ask(llm, items):
                mid = str(verdict.get('id') or '').strip()
                if mid in ctx: got.setdefault(mid, verdict)
            if not got: raise Unreadable('the judge returned no verdicts for the messages it was asked about')
        except (Unreadable, NoAnswer) as e:
            if size > 1: logger.warning(f'sentjudge: {e} - {plural(len(rows), "message")} asked, fewer next time'); fits(max(1, len(rows) // 2))
            else:
                # ...one a model said nothing at all to may be the provider's bad hour: it is read again, SILENT passes long, and no more - it is the
                # newest, so read for ever it was paid for every pass and nothing behind it was judged
                m = rows[0]; was, _, k = str(store.get_setting('sent_judge_silent') or '').partition(':')
                k = int(k) + 1 if was == str(m['MessageId']) else 1
                if isinstance(e, NoAnswer) and k < SILENT: store.set_setting('sent_judge_silent', f"{m['MessageId']}:{k}", 'sentjudge'); return 0
                logger.warning(f"sentjudge: m{m['MessageId']} set aside - {e}")
                store.put_sent_verdict(m['MessageId'], m['ConversationId'], False, False, '', None, 'unread')
            return 0
        except Exception as e:
            logger.warning(f'sentjudge: the sent-words judge failed - {e}'); return 0
        by, n = getattr(llm, 'last_pick', None) or 'model', 0
        fits(min(size * 2, BATCH))
        for mid, v in got.items():
            m, opened, later, shown = ctx[mid]
            promise = v.get('promise') is True
            done = later[-1]['MessageId'] if promise and v.get('delivered') is True and later else None
            what = _commitment(v) if promise else ''
            # PART OF WORK ALREADY OPEN (2026-10-26): a mail the owner sent from their mail app about a task they had made by hand -
            # "the numbers are in the shared folder, done Sunday" - became a promise task of its own, the thread became that task's,
            # and the other side's question about the work joined it there and not the work's task (the owner: "can email add itself
            # to task that I opened?"). A message on no task that the judge reads as part of a
            # task it was SHOWN goes on that task; its thread follows it there, and no second task is made for one job
            try: tid = int(v.get('task')) if v.get('task') is not None else None
            except (TypeError, ValueError): tid = None
            if tid in shown: store.sent_onto_task(m['MessageId'], tid, f"your sent mail - part of {task_ref(tid)}'s work, so its thread is that task's")
            # ...and the reading kept: a promise is then owed, on the task it was made on (store.put_sent_verdict -> owed.promised)
            store.put_sent_verdict(m['MessageId'], m['ConversationId'], v.get('asks_them') is True, promise, what,
                                   _date(v.get('due')) if promise else None, str(by)[:60], done)
            for pid in v.get('delivers') or []:
                if str(pid) not in opened: continue                                        # only a promise it was shown
                store.deliver_promise(opened[str(pid)], m['MessageId']); kept_done(store, opened[str(pid)])
            n += 1
        return n


@aiusage.named('sent.judge')
def judge_text(store, body: str, subject: str = '', to: str = '', llm=None, owed=()) -> dict | None:
    """One sent-mail excerpt from Lookout, judged on its words alone: {'asks_them', 'promise',
    'what', 'due', 'delivers'} or None when there is no brain or it did not answer. Never on a button's thread - callers background it.
    `owed`: the promises still open to whom it goes (owed.rows) - shown as the thread's open promises, so the same one reading says which
    of them this message delivers (`delivers`: their OwedIds)."""
    if not str(body or '').strip() or (llm := _brain(store, llm)) is None: return None       # ...no words, no model built for them
    from .triage import own_words
    item = (f"[m0] sent {datetime.now().strftime('%a %d %b %Y')} to {to or 'them'} re \"{' '.join(str(subject or '').split())[:90]}\":\n"
            f"  \"{' '.join(own_words(str(body)).split())[:WORDS]}\"")
    if owed: item += '\n  OPEN PROMISES on this thread: ' + '; '.join(f"[o{r['OwedId']}] \"{r.get('What') or ''}\"" + (f" (due {r['Due']})" if r.get('Due') else '') for r in owed)
    try: v = next((x for x in _ask(llm, [item]) if str(x.get('id') or '').strip() == 'm0'), None)
    except Exception as e:
        logger.warning(f'sentjudge: could not judge the sent reply - {e}'); return None
    if not v: return None
    shown = {f"o{r['OwedId']}": r['OwedId'] for r in owed}
    return {'asks_them': v.get('asks_them') is True, 'promise': v.get('promise') is True,
            'what': _commitment(v), 'due': _date(v.get('due')),
            'delivers': [shown[str(x)] for x in v.get('delivers') or [] if str(x) in shown]}    # ...only a promise it was shown


def ready(store) -> bool:
    """Is there a brain to judge with at all? (build_llm reads the same pick.)"""
    from . import demo
    if demo.enabled(): return True
    from .llm import brain_status
    try: return bool(brain_status(store).get('ready'))
    except Exception: return False


def blind(store, days: float = DAYS) -> str:
    """What the promise and ask tracking cannot vouch for, in one plain sentence - '' when it can. Never a guess in its
    place: with no AI there is nothing to read the owner's words with, so the summary says so rather than "nothing open"."""
    # said in the calm voice (welcome.py's word rule): a chat line, not a settings page
    if not ready(store): return "Nothing reads your sent mail for me yet, so I can't keep track of what you promised or asked people for."
    rows = store.sent_unjudged(_since(days), 500); n = len(rows)
    # ...by name: "six what messages?" had no answer (the eighteenth new user, 2027-01-01)
    which = list(dict.fromkeys(s for m in rows if (s := ' '.join(str(m.get('Subject') or '').split())[:80])))
    return (f"I haven't read {plural(n, 'of your sent message')} yet, so I can't vouch for any promise or ask in "
            f"{'them' if n != 1 else 'it'}{': ' + '; '.join(which[:6]) + ('; and more' if len(which) > 6 else '') if which else ''}.") if n else ''
