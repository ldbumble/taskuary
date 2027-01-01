"""EPISODES - what the owner DID, written out with its context, for the reflection to learn from (the memory redesign, 2026-10-25).

The memory learned which button was pressed and called it a habit: "On asks from X, presses Next (1 of 1)" (the owner: "a button press
is not a fact about a person"). An episode is one act of the owner's with what surrounded it - who wrote, what they are to the owner,
what it was about, what triage made of it, what the owner did and how soon, and what came of it:

    msg455 2026-10-20 · erin@northwind.example (your manager) · "Q3 budget numbers" · triage: task · you: replied 38 min after it arrived
    fs88 2026-10-21 · renewals@payworth.example · "Renewal notice" · you: put it off to Fri 2026-10-24 09:00, 2h after it arrived
    task91 2026-10-21 · east.manager@northwind.example · "Payroll correction" · you: handed it to ray@northwind.example, the sender on copy
    task93 2026-10-22 · alerts@vendor.example · "License usage report" · you: closed it without replying
    say812 2026-10-22 · gail@northwind.example · "Headcount" · you wrote: "Gail's numbers always go to Ray first" (answering the agent: ...)

Code builds them from rows that already exist and cites them by their ids, so every line the reflection writes can be traced to what
happened. Parsing addresses, times and weekdays is fact, not meaning: no word list decides anything here. What counts:

    acts       a reply (and how soon - evidence of who matters, never a number to keep), a draft edited or rejected (his words against the
               draft's), a put-off with its day, a hand-off, a close with nothing sent, Not ours / Not a task, an idea taken up or
               dismissed, a promise kept week after week (a single one is owed.py's, and over when it is kept)
    words      what the owner typed to a task's agent (say ids) - the agent's line before it rides along only as what they answered
               and the note they closed a task with (Close with a note), on its close
    never      navigation - Next, open, focus: "Next" is "not now, in this walk", never a judgement (Shown is not acted on); and never
               an agent's own summary, lesson or outcome: what an agent concluded is not a fact about the owner (the owner, 2026-11-13)
               ...nor Done on an Advisor idea: it clears the row, and says nothing of the idea (2026-12-22)
    excluded   personal mailboxes (personal), agents' own acts, auto-replies

Evidence ids: msg (a reply to an inbound message, by its id), rv (a review decision), fs (a task put off, by the task's id), task (an
owner act on a task), idea (an Advisor idea's fate), sv (a promise in sent mail, by the sent message's id), say (a line the owner typed
in a task's chat, by its comment id). out (an outcome row) is no longer an episode, but old lines still cite it."""
import json, re
from datetime import datetime, timedelta
from loguru import logger

CAP_N, CAP_CHARS = 40, 10000         # what one reflection reads; the rest waits for the next (learning.unread), never cut
THREAD_DAYS = 90                     # how far back a reply's own mail is looked for
ACTS = ('msg', 'rv', 'fs', 'task', 'idea', 'sv', 'say', 'out', 'mem')   # evidence of something the OWNER did or said (mem: a verdict note)
SAY_CHARS, CONTEXT_CHARS = 400, 160  # an owner's line, and the agent's line it answered (context only)


def _dt(s):
    try: return datetime.strptime(str(s or '')[:19].replace('T', ' '), '%Y-%m-%d %H:%M:%S')
    except ValueError:
        try: return datetime.strptime(str(s or '')[:10], '%Y-%m-%d')
        except ValueError: return None


def lag(a, b) -> str:
    """How long from `a` to `b`, in the words a person uses: "38 min", "3h", "2 days"."""
    x, y = _dt(a), _dt(b)
    if not x or not y or y < x: return ''
    m = int((y - x).total_seconds() // 60)
    return f'{m} min' if m < 90 else f'{round(m / 60)}h' if m < 36 * 60 else f'{round(m / 1440)} days'


def _day(s) -> str:
    d = _dt(s)
    return d.strftime('%a %Y-%m-%d %H:%M') if d else str(s or '')


def _relation(store, email: str) -> str:
    try:
        from . import orgchart
        r = orgchart.relation_of(store, email)
        return f' ({r})' if r else ''
    except Exception: return ''


def _mine(store) -> set:
    from .ingest import owner_addresses
    own = (store.get_setting('owner_email') or '').strip().lower()
    return ({own} if own else set()) | owner_addresses(store)


def personal(store, item: dict | None, m: dict | None = None) -> bool:
    """Mail from a mailbox the owner marked personal ({"personal": true} on its source) teaches nothing (the owner, 2026-10-23:
    "nothing learned from personal mail"). The app has no other mark of personal mail: a mailbox is work unless marked."""
    m = m or {}
    # ...nor anything under a PERSONAL WORKSTREAM, whichever mailbox or chat it came by (workstreams.py, the owner 2026-11-01)
    try:
        from . import workstreams
        if workstreams.is_personal(store, tid=(item or {}).get('tid'), m=m or None): return True
    except Exception: pass
    name, ch = str(m.get('SourceName') or '').lower(), str(m.get('Channel') or (item or {}).get('channel') or '').lower()
    if not name: return False
    try: srcs = store.list_sources(active_only=False)
    except Exception: return False
    for s in srcs:
        if str(s.get('Address') or '').lower() != name or (ch and str(s.get('Channel') or '').lower() not in (ch, '')): continue
        try: cfg = json.loads(s.get('ConfigJson') or '{}') or {}
        except ValueError: cfg = {}
        if cfg.get('personal'): return True
    return False


def _skip(store, m: dict) -> bool:
    """Personal mail, an auto-reply: nothing is learned from either."""
    from .autoreply import is_auto
    return bool(not m or is_auto(m) or personal(store, None, m))


def _triage(store, mid) -> str:
    from .categories import route_intent
    r = store._one("SELECT Reason FROM route WHERE MessageId=? AND RoutedBy!='owner' ORDER BY RouteId LIMIT 1", (mid,))
    return route_intent((r or {}).get('Reason') or '') or ''


def _head(m: dict, store) -> str:
    who = str(m.get('FromEmail') or m.get('FromName') or '?').lower()
    return f"{who}{_relation(store, who)} · \"{' '.join(str(m.get('Subject') or '').split())[:70]}\""


def build(store, since: str) -> list:
    """[(id, when, who, line)] - every episode HE ACTED IN since `since`, oldest first, `when` being when he did it (a reply to old mail, an
    old task put off today are today's: dated by their mail they fell before the window, 2026-12-22). `who` is the address it is about (people lines are held
    back by it, learn._fit). Never raises: an episode that cannot be read is one fewer, not a failed reflection."""
    out, me = [], _mine(store)
    try:
        far = ((_dt(since) or datetime.now()) - timedelta(days=THREAD_DAYS)).strftime('%Y-%m-%d %H:%M:%S')
        his = "(Direction='out' OR Status='context' OR FromName='You')"
        on = f"ConversationId IN (SELECT ConversationId FROM message WHERE {his} AND SentAt>=?) AND SentAt>=?"
        ins = store._rows(f"SELECT * FROM message WHERE IFNULL(Direction,'in')<>'out' AND Status NOT IN ('context','skipped','history') AND {on} "
                          "ORDER BY SentAt", (since, far))
        by_conv, answers = {}, {}
        for o in store._rows(f"SELECT MessageId, ConversationId, SentAt FROM message WHERE {his} AND {on} ORDER BY SentAt", (since, far)):
            by_conv.setdefault(o.get('ConversationId'), []).append(o)
        for m in ins:                                 # ...one reply answers the last mail before it: five in a row are not five answers
            if str(m.get('FromEmail') or '').lower() in me: continue
            nxt = next((o for o in by_conv.get(m.get('ConversationId')) or [] if str(o.get('SentAt') or '') > str(m.get('SentAt') or '')), None)
            if nxt and str(nxt['SentAt']) >= since: answers[nxt['MessageId']] = (m, nxt)
        for m, nxt in answers.values():
            if _skip(store, m): continue
            tri = _triage(store, m['MessageId'])
            out.append((f"msg{m['MessageId']}", nxt['SentAt'], str(m.get('FromEmail') or '').lower(),
                        f"{_head(m, store)}" + (f' · triage: {tri}' if tri else '') + f" · you: replied {lag(m['SentAt'], nxt['SentAt'])} after it arrived"))
        for r in own_verdicts(store, since):
            m = store.get_message(r['MessageId']) if r.get('MessageId') else None
            if m and _skip(store, m): continue
            did = {'edited': 'edited the draft before it went', 'rejected': 'threw the draft away', 'no_reply': 'sent no reply'}[r['Status']]
            from .card import note
            from .learning import card_evidence
            words = ' '.join((card_evidence(r, 400) or '').split()) or (f"owner's note: {n}" if (n := ' '.join(str(note(r) or '').split())[:400]) else '')
            words = f' - {words}' if words else ''
            out.append((f"rv{r['ReviewId']}", r.get('DecidedAt') or r.get('CreatedAt'), str((m or {}).get('FromEmail') or '').lower(),
                        f"{_head(m, store) if m else 'a draft'} · you: {did}{words}"))
        for t in store._rows("SELECT t.TaskId, t.Title, t.RemindAt, t.CreatedAt FROM task t LEFT JOIN funnel_state f ON f.Key='task:' || t.TaskId "
                             "WHERE IFNULL(t.RemindAt,'')<>'' AND COALESCE(f.At, t.CreatedAt)>=?", (since,)):
            m = next(iter(store.list_messages(t['TaskId'])), None)
            if m and _skip(store, m): continue
            st = store._one('SELECT At, Until, By FROM funnel_state WHERE Key=?', (f"task:{t['TaskId']}",)) or {}
            if st.get('By') not in (None, 'owner'): continue
            when = st.get('At') or t['CreatedAt']
            out.append((f"fs{t['TaskId']}", when, str((m or {}).get('FromEmail') or '').lower(),
                        f"{_head(m, store) if m else repr(t['Title'])} · you: put it off to {_day(st.get('Until') or t['RemindAt'])}"
                        + (f", {lag((m or {}).get('SentAt') or t['CreatedAt'], when)} after it arrived" if lag((m or {}).get('SentAt') or t['CreatedAt'], when) else '')))
        for a in store._rows("SELECT * FROM audit WHERE Action IN ('handoff','not_mine_delete','not_a_task_delete','create_from_message') "
                             "AND IFNULL(ActorType,'human')<>'agent' AND CreatedAt>=? ORDER BY Id", (since,)):
            try: d = json.loads(a.get('Detail') or '{}') or {}
            except ValueError: d = {}
            m = next(iter(store.list_messages(a['EntityId'])), None) if a['EntityType'] == 'task' else store.get_message(a['EntityId'])
            if m and _skip(store, m): continue
            did = {'handoff': f"handed it to {d.get('to') or 'someone'}" + (', the sender on copy' if (m or {}).get('FromEmail') and str(m['FromEmail']).lower() in [str(x).lower() for x in d.get('cc') or []] else ''),
                   'not_mine_delete': 'said Not for me (not ours)', 'not_a_task_delete': 'said Not for me (not a task)', 'create_from_message': 'made it a task by hand'}[a['Action']]
            out.append((f"task{a['EntityId']}" if a['EntityType'] == 'task' else f"msg{a['EntityId']}", a['CreatedAt'], str((m or {}).get('FromEmail') or '').lower(),
                        f"{_head(m, store) if m else a['EntityType']} · you: {did}"))
        from .workstreams import is_personal          # ...nothing under a personal workstream, an idea or a promise either (2026-11-01)
        for i in store._rows("SELECT * FROM idea WHERE DecidedBy='owner' AND Status IN ('dismissed','taken','accepted') AND DecidedAt>=?", (since,)):
            if is_personal(store, src=f"idea{i['IdeaId']}"): continue
            out.append((f"idea{i['IdeaId']}", i['DecidedAt'], '', f"Advisor idea \"{' '.join(str(i.get('Text') or '').split())[:90]}\" · you: "
                        + ('dismissed it' if i['Status'] == 'dismissed' else 'took it up') + (f" (raised {i['SaidCount']} times)" if int(i.get('SaidCount') or 0) > 1 else '')))
        # ...and the promises kept ON A SCHEDULE, said once as what they are (slice 5, 2026-10-25): one person, one weekday, three weeks
        # or more - the shape a line is written from ("You send Gail Moreno the headcount sheet every Monday"). One
        # promise is owed.py's to follow, and no memory: thirteen of them stood in use long after their day (2026-12-22)
        every = {}
        for v in store._rows("SELECT v.*, m.SentAt, m.RecipientsJson FROM sent_verdict v JOIN message m ON m.MessageId=v.MessageId "
                             "WHERE v.Promise=1 AND m.SentAt>=? ORDER BY m.SentAt", (since,)):
            if is_personal(store, mid=v['MessageId']): continue
            try: to = (json.loads(v.get('RecipientsJson') or '{}') or {}).get('to') or []
            except ValueError: to = []
            who, d = str(to[0] if to else '').lower(), _dt(v['SentAt'])
            if who and d: every.setdefault((who, d.strftime('%A')), []).append((f"sv{v['MessageId']}", d, v.get('What')))
        for (who, day), xs in every.items():
            if len({d.isocalendar()[:2] for _, d, _w in xs}) < 3: continue
            for eid, d, what in xs[-3:]:              # ...each week is an act of its own, so the habit can rest on them
                out.append((eid, d.strftime('%Y-%m-%d %H:%M:%S'), who, f"you keep a promise to {who}{_relation(store, who)} on {day}s: "
                            f"{len(xs)} weeks" + (f', "{what}"' if what else '')))
        seen = {e[0] for e in out}                    # a Not for me closes the task too: said once, as what the owner said
        out += [e for e in _closed(store, since, me) if e[0] not in seen] + _owner_said(store, since)
    except Exception as e:
        logger.warning(f'episodes: some not read - {e}')
    return sorted(out, key=lambda e: str(e[1] or ''))


def own_verdicts(store, since: str) -> list:
    """The drafts the OWNER gave a verdict on since `since` - edited, thrown away, no reply - oldest first. Never one somebody else put down
    (the reply writer finding nothing to send, an agent saying no reply is owed, a pull request closed upstream: what an agent concluded is
    not a fact about the owner), and never one the task's own close put down with it: that is one act, the close, and it is said once
    (_closed) - it read as a second episode, and its note, Taskuary's words, as the owner's (the audit, 2026-11-13)."""
    from .concierge import CLOSED_TASK
    from .processing_unread import OWNER_ACTORS
    return store.owner_corrections(OWNER_ACTORS, CLOSED_TASK, since)


def _closed(store, since: str, me: set) -> list:
    """A task the owner closed with no reply of theirs after its last inbound (the owner, 2026-11-13: "if i close task without responding
    memory should say seems like issue x is not his problem and that should feed into next triage"). The ledger's close row is the fact;
    what kind of issue it was is the reflection's to read from the task, never a word match here.
    ...AND THE NOTE THEY CLOSED IT WITH, in their words (the audit, 2026-11-13: Close with a note - "Ray owns vendor renewals, not me" - was
    kept on the task and read by nobody; the one line where the owner says WHY reached the memory as a bare "closed it without replying",
    and a task they had answered before closing, not at all). A close with a note is an episode whether or not a reply went."""
    from . import owed
    from .workstreams import is_personal
    out = []
    for r in store._rows("SELECT TargetId, At FROM outcome WHERE Kind='task.closed' AND TargetKind='task' AND Actor IN ('owner','web') AND At>=? ORDER BY Id", (since,)):
        tid = r['TargetId']; m = store.last_inbound_on_task(tid)
        note = ' '.join(next((c['note'] for c in store.closeouts(tid) if c['what'] == 'closed' and c['at'][:19] == str(r['At'])[:19]), '').split())[:SAY_CHARS]
        if (m and (_skip(store, m) or str(m.get('FromEmail') or '').lower() in me)) or (not m and not note) or is_personal(store, tid=tid): continue
        answered = not m or not owed.unanswered(store, m['MessageId'])   # ...whether a reply went before it: his close puts an ask down, answers nothing
        # ...A CLOSE WITH NOTHING SENT ON IT IS HIS "MAIL LIKE THIS NEEDS NO REPLY FROM ME", AS A NOT FOR ME IS (the owner, 2026-12-13)
        sent = store._one("SELECT 1 x FROM message WHERE TaskId=? AND Direction='out' UNION ALL SELECT 1 FROM review WHERE TaskId=? AND Status IN ('approved','edited') LIMIT 1", (tid, tid))
        if answered and sent and not note: continue
        t = store.get_task(tid) or {}
        what = ' '.join(str(t.get('Summary') or t.get('Title') or '').split())[:160]
        out.append((f'task{tid}', r['At'], str((m or {}).get('FromEmail') or '').lower(),
                    (f"{_head(m, store)}" + (f' · the task: {what}' if what else '') if m else repr(what or 'a task of their own'))
                    + ' · you: closed it' + ('' if answered and (sent or not m) else ' without replying') + (f', and wrote: "{note}"' if note else '')))
    return out


def his_words(c) -> str:
    """A line of his chat as he typed it: never its files, nor what Taskuary put under his words for the agent (general.his_line) - the other
    messages of a list are their senders' words - and a password in it taken out."""
    from .concierge import redact
    from .general import his_line
    from .outcomes import owner_words
    return redact(owner_words(his_line(c)['text']))[:SAY_CHARS]


def typed(store, since: str):
    """(the comment, his words, its task's last mail, the agent's line before it) of every line he typed into a task's chat, oldest first
    (general.USER_TYPE by 'owner' - never a brief Taskuary wrote in their voice), none of it personal."""
    from .general import USER_TYPE, ASSISTANT_TYPE
    from .workstreams import is_personal
    last = {}
    for c in store._rows("SELECT * FROM comment WHERE CreatedAt>=? AND ActorType IN (?,?) ORDER BY CommentId", (since, USER_TYPE, ASSISTANT_TYPE)):
        tid = c.get('TaskId')
        if c['ActorType'] == ASSISTANT_TYPE: last[tid] = c.get('Body'); continue
        if c.get('Actor') != 'owner' or not (words := his_words(c)) or (tid and is_personal(store, tid=tid)): continue
        m = store.last_inbound_on_task(tid) if tid else None
        if not (m and _skip(store, m)): yield c, words, m, last.get(tid)


def _owner_said(store, since: str) -> list:
    "Each line he typed (typed), with the agent's line before it as what he was answering: his words are the evidence, the agent's context alone."
    out = []
    for c, words, m, before in typed(store, since):
        tid, ctx = c.get('TaskId'), ' '.join(str(before or '').split())[:CONTEXT_CHARS]
        out.append((f"say{c['CommentId']}", c['CreatedAt'], str((m or {}).get('FromEmail') or '').lower(),
                    f"{_head(m, store) if m else repr((store.get_task(tid) or {}).get('Title') or 'a chat')} · you wrote: \"{words}\""
                    + (f' (answering the agent: "{ctx}")' if ctx else '')))
    return out


def block(store, since: str, cap_n: int = CAP_N, cap_chars: int = CAP_CHARS) -> tuple:
    """(the EPISODES block, the addresses it is about, how many did not fit) - grouped by person, newest people first, within the caps;
    what was left out is counted in the block's last line ("12 more episodes not shown")."""
    shown, left = pick(build(store, since), cap_n, cap_chars)
    return text_of(shown) + (f'\n({left} more episodes not shown)' if left else ''), {e[2] for e in shown if e[2]}, left


def row_of(e) -> str: return f"{e[0]} {str(e[1] or '')[:10]} · {e[3]}"
def text_of(eps) -> str: return '\n'.join(map(row_of, eps))


def pick(eps: list, cap_n: int = CAP_N, cap_chars: int = CAP_CHARS) -> tuple:
    "(the episodes that fit - one always does - grouped by person, newest people first; how many did not)."
    by = {}
    for e in eps: by.setdefault(e[2] or '', []).append(e)
    order = sorted(by, key=lambda w: max(str(e[1]) for e in by[w]), reverse=True)
    shown, used = [], 0
    for w in order:
        for e in by[w]:
            n = len(row_of(e)) + 1
            if len(shown) >= cap_n or (shown and used + n > cap_chars): continue
            shown.append(e); used += n
    return shown, len(eps) - len(shown)


def is_act(ev_id: str) -> bool:
    """An evidence id of something the owner did or said - never a press, never what a sender wrote."""
    return bool(re.match(rf"^({'|'.join(ACTS)})\d+$", str(ev_id or '')))
