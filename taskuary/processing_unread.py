"""The Unread presentation of the same canonical roots used by All.

The funnel remains a card/navigation adapter. It no longer supplies membership,
read policy, history windows, or an independent size limit after activation.
"""
import contextlib, json, time, weakref
from .card import waiting_row
import re
from .timewords import plural
from .categories import agent_word
from .kinds import SHOWN, shown as shown_agent
from datetime import date, datetime, timedelta

from . import lanes, processing_all, proposals, waiton

def query_for(store, only=None, *, history=True):
    try:
        days = int(store.get_setting('feed_days') or 14)
    except (TypeError, ValueError):
        days = 14
    filters = {}
    if only and only.startswith('view:'):
        try:
            filters = json.loads(only[5:])
            if not isinstance(filters, dict) or set(filters) - {'channel', 'source'}:
                raise ValueError()
        except (ValueError, TypeError):
            raise ValueError('Invalid shared inventory filter') from None
    return processing_all.normalize_query(filters.get('channel'), filters.get('source'), days if history else 36500)


def _arrived_after_close(task, view) -> bool:
    """Did THEY write after the task was closed? Closing ends the work, it does not deafen the
    thread - so a real reply afterwards is new work and comes back.

    Our OWN line is not that, and it is the common case: the reply is usually the very thing that
    closed the task, filed a second after it. Counting it put every task closed by answering it
    straight back into the work tab and left it there - TQ-0491 closed 18:18:07 with its own sent
    reply stamped 18:18:08, and TQ-0404, four days closed, the same way (the owner, 2026-09-11:
    "why are closed tasks showing up in work??").
    """
    from .ingest import is_ours
    at = processing_all._stamp(task.get('ClosedAt'))
    if not at: return False
    from .autoreply import is_auto
    # ...nor is a line triage FILED with nothing to do: a "thank you!" after the close brought TQ-0942 back under FYI
    # (the owner, 2026-10-05: "it should never be there, i closed it") - the same materiality the stale-draft check reads
    # (store.last_material_inbound_on_task, PW-240). A line still being triaged counts until triage files it.
    return any((processing_all._stamp(m.get('SentAt')) or at) > at
               for m in view.get('messages') or []
               if not is_ours(m) and not is_auto(m) and m.get('Status') not in ('filed', 'skipped', 'ignored'))


# the lanes that are the OWNER's move - every lane whose section is Tasks (lanes.json), a task an agent is working included: an open
# task in one of them stays on the rail, read or not, in its place - Next never takes it off (the walk has one owner, 2026-10-30, rule 4)
OWNER_LANES = lanes.OWNER_LANES
# A goal's CHILD is a task row of its own, whoever holds it (the owner, 2026-10-21): it was folded into the goal's row while
# an agent, a person or a hand-off had it, and a step being worked was nowhere on the rail. The goal's row still names who
# holds which step ("coding on step 5 · Ray owes step 4").
# work that blocks on the owner (lanes.json `waits`)
RAISED_BY_NEW_WALK = lanes.WAITS


def _decided(view, allowed) -> bool:
    """A draft on these messages was decided (sent, rejected, no reply) and nobody has written since."""
    from .ingest import is_ours
    at = [processing_all._stamp(r.get('DecidedAt')) for r in view.get('reviews') or []
          if r.get('Status') != 'pending' and r.get('MessageId') in allowed]
    at = [a for a in at if a]
    if not at: return False
    return not any((processing_all._stamp(m.get('SentAt')) or max(at)) > max(at) for m in view.get('messages') or [] if not is_ours(m))


def _idea_off(store, view, compact, now) -> bool:
    """An Advisor idea that is not work on the rail: put down, asleep until a later day, a meeting's prep (the calendar
    row IS the meeting), one its report's card said is not work, or one a reply you sent has since answered. The old
    rail kept the last four; the canonical road dropped them (I5, 2026-09-27)."""
    target = compact.get('open_target') or {}
    if target.get('kind') != 'idea': return False
    idea = next((i for i in view.get('ideas') or [] if i['IdeaId'] == target.get('id')), {})
    status = str(idea.get('Status') or 'open')
    if status == 'snoozed': return str(idea.get('SnoozeUntil') or '9') > now.strftime('%Y-%m-%d %H:%M:%S')
    if status != 'open' or idea.get('Kind') == 'prep': return True
    try: action = json.loads(idea.get('ActionJson') or '{}')
    except (ValueError, TypeError): action = {}
    if action.get('work') is False: return True
    from .assistant import sent_reply_for
    sent = sent_reply_for(store, {'action': action})
    return bool(sent) and str(sent.get('DecidedAt') or sent.get('CreatedAt') or '') >= str(idea.get('LastSaid') or idea.get('FirstSeen') or '')


def _noise_hidden(store) -> bool:
    return str(store.get_setting('rail_hide_noise', '1')).strip() not in ('0', 'false', 'off')


def _noise(row, view) -> bool:
    """Nobody asking anything: withdrawn, an auto-reply, or a thread whose last word is yours. Not a policy-IGNORED
    line: that one stays, saying so (the rail shows what a rule filed; unjudged is not fyi)."""
    from .autoreply import is_auto
    from .ingest import is_ours
    if row.get('MsgStatus') == 'withdrawn' or is_auto(row): return True
    at = processing_all._stamp(row.get('SentAt'))
    msgs = view.get('messages') or []
    last = max(msgs, key=lambda m: processing_all._stamp(m.get('SentAt')) or datetime.min, default=None)
    return bool(at and last and is_ours(last) and (processing_all._stamp(last.get('SentAt')) or at) >= at)


from .kinds import OWNER_ACTORS             # who acts for the owner - one list (kinds.is_owner)


def finish_evidence(store, tid):
    """{'who', 'summary'} when this task was closed by its agent or its upstream item ending, else None.
    WHOEVER EDITED IT LAST OWNS IT (the owner, 2026-09-25): an edit by the owner - Mark done, sending the reply the
    agent drafted, anything - makes the close theirs, and the result is not shown again. Otherwise the agent's own
    note says who finished it and what it found. A ten-minute window around the close stood in for this and got it
    wrong: sending the drafted reply closed a task seconds after the agent's note, and an answered task came back as
    "agent finished" (TQ-0726, TQ-0734)."""
    from . import channels, checkback
    t = store.get_task(tid) or {}
    if str(t.get('UpdatedBy') or '') in OWNER_ACTORS: return None
    # A routine can reuse the same task. Only its latest run decides whether a result is owed.
    if t.get('Source') == 'workflow':
        from . import general, workflows
        run = store.report_run_of_task(tid)
        show = (run or {}).get('showResult')
        if show is False: return None
        rows = store.list_comments(tid, internal=True) or []
        if show is None:
            # Legacy runs wrote a completion note, sometimes followed by a session cleanup comment.
            since = (run or {}).get('at') or ''
            note = next((c['Body'] for c in reversed(rows) if c.get('Actor') == 'workflow'
                         and c.get('ActorType') == 'agent' and (c.get('CreatedAt') or '') >= since
                         and (c.get('Body') or '').startswith((workflows.TO_READ, workflows.NOTHING_NEW))), '')
            if not note.startswith(workflows.TO_READ): return None
        if run and run['type'] == 'flow' and not any(s.get('kind') == 'agent' for s in run.get('steps') or []):
            return {'who': 'The routine', 'summary': ' '.join((run.get('summary') or '').split())[:300]}
        said = next((str(c.get('Body') or '') for c in reversed(rows) if c.get('ActorType') == general.ASSISTANT_TYPE), '')
        return {'who': 'The agent', 'summary': ' '.join(said.split())[:300]}
    for c in reversed(store.list_comments(tid) or []):
        body = str(c.get('Body') or '')
        if body.startswith(checkback.NOTHING): return None
        if body.startswith(checkback.FOUND): return {'who': 'The agent', 'summary': body[len(checkback.FOUND):]}
        if body.startswith('The agent closed this itself'):
            return {'who': c.get('Actor') if c.get('Actor') not in (None, '', 'assistant', 'agent', 'system') else 'The agent',
                    'summary': body.split(':', 1)[1].strip() if ':' in body else ''}
        if c.get('Actor') == 'router' and ('this task came from was' in body or body.endswith(channels.ENDED_SAID)):
            kind = 'pull request' if 'pull request' in body else 'issue' if 'issue' in body else 'item'
            return {'who': f'Its {kind}', 'summary': body}
    return None


# THE STEPS THAT END THE ITEM A TASK IS ABOUT, in Taskuary's own words for a held shell step (shellgate.GH/GLAB) - never the agent's
ENDING_STEPS = ('merge a pull request', 'close a pull request', 'close an issue', 'merge a merge request')


def owner_ended_at(store, tid):
    """When the OWNER'S OWN YES ran the step that ended this task's item - a held `gh pr merge` or close it approved (shellgate), or
    a close-out merge or close (proposals.CLOSEOUT) - else None: what was on the task by then he had answered, so none of it brings the
    result back once read. Taskuary's record of the review it ran decides, never what the agent said about it."""
    at = []
    for r in store._rows("SELECT DraftText, DecidedAt FROM review WHERE TaskId=? AND Kind='action' AND Status IN ('approved','edited')", (int(tid),)):
        try: p = json.loads(r.get('DraftText') or '{}') or {}
        except (TypeError, ValueError): continue
        steps = [x.strip() for x in str(p.get('what') or '').split(';')]
        if (p.get('action') == 'shell_act' and any(x in ENDING_STEPS for x in steps)) or p.get('action') in proposals.CLOSEOUT: at.append(r.get('DecidedAt'))
    return max((processing_all._stamp(a) for a in at if processing_all._stamp(a)), default=None)


def _agent_finished(store, tid, active, review, read_at, now):
    """{'who', 'summary', 'unread'} when this task was closed by its agent or its upstream item ending - not the owner.
    NEVER SEEN BY A PERSON STAYS ON THE RAIL (the owner, 2026-09-24): there is no age limit any more - it was
    three days, and a result nobody read simply vanished.
    What the card IS does not turn on the read: putting it on the table reads it, and a read that turned it into
    a closed fyi row took it off the rail under the chat that was showing it (the owner, 2026-09-24). The read
    decides only whether it is still waiting."""
    if not tid or active or review: return None
    t = store.get_task(tid) or {}
    closed_at = processing_all._stamp(t.get('ClosedAt'))
    if t.get('Status') != 'done' or t.get('SourceRef') == 'assistant:dock' or closed_at is None: return None
    ev = finish_evidence(store, tid)
    if not ev: return None
    mine = owner_ended_at(store, tid)
        # ...ENDED BY HIS OWN MERGE OR NOT, IT WAITS FOR HIS NEXT (the owner, 2026-12-25: "i thought only next does that"; 2026-12-29: "It should not have
    # been marked read after it was closed") - until then a merge he approved took its result off the list unread. `owner_at` only says what he had
    # already answered when he pressed: the messages and the card before it
    return {**ev, 'unread': not (read_at and read_at >= closed_at), 'owner_at': mine}


# the lanes an agent's run puts a row in by stopping - blocked (asking, parked), stopped, saved
AGENT_STOPS = ('blocked', 'stopped', 'saved')


def _agent_spoke_at(evs):
    """When the task's run last said anything (a question, a turn ending, a session ending) - the moment its row became
    the owner's again. None with no run word, where the old read stands. `evs`: the task's events, off its record (taskstate)."""
    return processing_all._stamp(evs[-1].get('CreatedAt')) if evs else None


def names(item) -> list:
    """Every key a card for this inventory item answers to: its own first, then its aliases - ONE list for card_for
    and for a keyed build, so a lookup that skips the other items can never disagree with the card about who it is."""
    return ['processing:' + item['item_id'], *[a['Value'] for a in item.get('aliases', []) if a.get('Namespace') == 'legacy_funnel'],
            *['processing:' + root['ItemId'] for root in item.get('item_history', [])]]


def holder_name(assignee: str) -> str:
    """Who holds a step, as a name: 'person:ray.colton@northwind.example' -> 'Ray Colton', 'agent:coding' -> 'coding'."""
    who = str(assignee or '')
    if who.startswith('agent:'): return who.split(':', 1)[1]
    if who.startswith('person:'): return ' '.join(p[:1].upper() + p[1:] for p in re.split(r'[._-]+', who.split(':', 1)[1].split('@')[0]) if p)
    return ''


def goal_facts(store, task, tid, now) -> dict:
    """What the goal's row says (spec 2026-10-12): kind (slipped / on track / not started), news, the count, who holds
    it, its date. Facts, not a progress bar."""
    steps = store.goal_steps(tid)
    done, n = sum(1 for x in steps if x['done']), len(steps)
    today = now.strftime('%Y-%m-%d')
    due = str(task.get('DueAt') or '')[:10] or None
    kids = [x for x in steps if x['child']]
    late = sorted(str(x['child'].get('DueAt'))[:10] for x in kids
                  if x['child'].get('Status') == 'waiting' and str(x['child'].get('DueAt') or '')[:10] and str(x['child'].get('DueAt'))[:10] < today)
    slipped = bool((due and due < today and done < n) or late)
    # ...and the day it SLIPPED: its own date once past, else its first late step's - "slipped Dec 23" on Nov 8 named the goal's date ahead,
    # while a step due Nov 6 was the one late (the product audit, 2026-11-08)
    slipped_at = (due if due and due < today and done < n else late[0] if late else None) if slipped else None
    started = bool(done or any(x['child'].get('Status') != 'open' or x['child'].get('Assignee') for x in kids))
    kind = 'goal_slipped' if slipped else 'goal_fresh' if not started else 'goal'
    # WHEN the news happened, so a read goal comes back only for news newer than the read (card_for): the latest step
    # closed, the day the goal slipped, the day a late step slipped
    stamps = [str(x['child'].get('ClosedAt') or '')[:19].replace('T', ' ') for x in kids if x['child'].get('ClosedAt')]
    if due and due < today and done < n: stamps.append(f'{due} 00:00:00')
    stamps += [f"{str(x['child'].get('DueAt'))[:10]} 00:00:00" for x in kids
               if x['child'].get('Status') == 'waiting' and str(x['child'].get('DueAt') or '')[:10] and str(x['child'].get('DueAt'))[:10] < today]
    news_at = max(stamps) if stamps else None
    bits, holders = [f'{done} of {n}' if n else 'no steps yet'], []
    for k, x in enumerate(steps, 1):
        c = x['child']
        if not c or c.get('Status') in ('done', 'dropped'): continue
        who = str(c.get('Assignee') or ''); name = holder_name(who)
        if who.startswith('agent:'): bits.append(f"{name} on step {k}"); holders.append(name)
        elif who.startswith('person:'): bits.append(f"{name} owes step {k}"); holders.append(name)
        elif c.get('Status') == 'open': bits.append(f'step {k} is on you')
    if slipped and due and due < today: bits.append(f"slipped {(now - datetime.strptime(due, '%Y-%m-%d')).days}d")
    # `who` is the row's person column everywhere else (the day card lists them): for a goal it is who holds it, never its creator
    return {'kind': kind, 'news': bool(news_at), 'news_at': news_at, 'due': due, 'slipped_at': slipped_at, 'steps': n, 'steps_done': done, 'who': holders[0] if holders else '',
            'why': ' · '.join(bits), 'back_at': f'{due} 08:00:00' if due else None, 'folded': False}


def sweep_task(store, idea: dict, action: dict) -> dict | None:
    """The open task a standalone loose-end line names (sweep.py's `task`, set where the task has no row of its own)."""
    if idea.get('Kind') != 'loose' or not action.get('task'): return None
    return store.get_task(int(action['task']))


def card_for(store, item, compact, live_state, now, states=None, noise=None, leads=frozenset()):
    """`noise`: _noise_hidden, read once by a build for all its cards (a setting read per card was 10,000 queries)."""
    from . import funnel
    from .processing_reads import state
    from .funnel_presentation import detach

    view = item['view']
    read = state(item, now)
    row = detach(compact['row'])          # deepcopy's result at a quarter of its cost: 3,842 roots per rebuild (2026-10-20)
    tasks = view.get('tasks') or []
    task = next((t for t in tasks if t['TaskId'] == row.get('TaskId')), tasks[0] if tasks else {})
    tid = task.get('TaskId')
    allowed = set(compact.get('display_message_ids', []))
    pending = [r for r in view.get('reviews', []) if r.get('Status') == 'pending'
               and (r.get('MessageId') in allowed or (not row.get('MessageId') and not r.get('MessageId'))
                    or (r.get('Kind') == 'slot' and tid and r.get('TaskId') == tid))]     # a task's emails have no message
    review = max(pending, key=lambda r: r['ReviewId']) if pending else None
    workers = [w for w in live_state if w.get('taskId') == tid] if tid else []
    worker = workers[-1] if workers else None
    active = task.get('Status') not in ('done', 'dropped')
    # REMIND ME (2026-09-25): put away until a day - held like a deferral until that morning, then back as asked for
    from . import remind
    reminded = str(task.get('RemindAt') or '') if active else ''
    # ...unless its agent is waiting on you: a new question gets through a reminder (A11, the owner, 2026-09-25) -
    # Remind me holds a quiet task, never a question nobody would see until its day
    asking_now = bool(worker and worker.get('waiting'))
    if reminded and remind.waiting(task, now) and not asking_now: read = {**read, 'deferred': True, 'defer_until': reminded}
    persisted_working = active and any(r.get('TaskId') == tid and r.get('Status') == 'running'
                                      for r in view.get('runs', []))
    # handed to an agent and not started: on the rail until it starts, however often it was looked at
    # ...or a regular-agent task nobody has started yet: unassigned when triage named no specialist, it read as the
    # owner's own work (A10, 2026-09-25)
    from .processing_all import _has_conversation
    # NEWS AFTER THE AGENT (the owner, 2026-10-12): a sender wrote again after the agent's last session - the task is that
    # message now, on you, not "handed to an agent" nor "you ended the session" from days before
    # ONE RECORD PER TASK PER CARD (taskstate.TaskState): the news, why it idles, whether its agent left and how its run ended were
    # each asked of the store again by the function that wanted them - the task and its events read three times over for one lane
    from . import taskstate
    recs = {}
    st = lambda t: recs.get(t) or recs.setdefault(t, taskstate.task_state(store, tid=t))
    news = st(tid).news if active and tid and not workers else None
    queued = active and not workers and not persisted_working and not news and (
        str(task.get('Assignee') or '').startswith('agent:') or funnel.general_not_started(task, _has_conversation(view, tid), view.get('routes', []))
        or funnel.held_for_repo(task))    # a start that stopped on "which repository?" is on the rail until you pick one
    # a done task is not work any more - its own row, the assistant's note that became it, AND the mail
    # it was opened from. That last one used to stay in the pipe wearing an fyi face with its task
    # already closed (the owner, 2026-09-07: "it should just go off the unread timeline"), and reading
    # the fact rather than a receipt clears the ones closed before this shipped too. Mail that arrived
    # AFTER the close is new: closing a task ends the work on it, it does not deafen the thread.
    closed = not active and not review and (not row.get('MessageId') or row.get('Channel') == 'assistant'
                                            or not _arrived_after_close(task, view))
    # DECIDED IS OFF, WHEREVER IT WAS DECIDED (R4, 2026-09-25): a draft sent, rejected or answered "no reply" on the
    # Review page, or an idea dismissed in the chat, stayed on the rail as an unread fyi. Off until THEY write again.
    if not tid and not review and not closed: closed = _decided(view, allowed) or _idea_off(store, view, compact, now)
    # ...and the noise the old rail filtered (R5): withdrawn lines, auto-replies, a thread you already answered
    if not tid and not review and not closed and row.get('MessageId') and (_noise_hidden(store) if noise is None else noise): closed = _noise(row, view)
    if row.get('MessageId'):
        if review:
            exact = next(m for m in view['messages'] if m['MessageId'] == (review.get('MessageId') or row['MessageId']))   # a task's email has none
            row = processing_all.message_row(exact, item, processing_all._thread_index([item]), now.strftime('%Y-%m-%d %H:%M:%S'), leads=leads)
            row.update(ReviewId=review['ReviewId'], ReviewStatus='pending', ReviewKind=review.get('Kind'),
                       HasDraft=bool(review.get('DraftText')))
        cards = funnel.from_feed(store, [row], canonical=True)
        card = cards[0]
        card['channel'] = processing_all.task_mark([task], view.get('messages', [])) or card.get('channel')
    else:
        target = compact['open_target']
        kind = target['kind']
        base = dict(tid=tid, when=compact['activity_at'], priority=task.get('Priority'),
                    channel=compact['channel'], category=compact['category'], who=compact['actor'],
                    preview=compact['preview'])
        if kind == 'idea':
            idea = next(i for i in view['ideas'] if i['IdeaId'] == target['id'])
            try: action = json.loads(idea.get('ActionJson') or '{}')
            except (ValueError, TypeError): action = {}
            triage = action.get('triage') or {}
            lane = processing_all.idea_lane(idea)
            slip, late, quiet, day = funnel.slipped_followup(store, action, now)   # a quiet thread past the person's day: the owner's move
            # ...once: a line already done re-marked on every build left a dirty row each time, so the pile's cache never held and every
            # read of the rail - and the walk's peek beside it in the same request - built it again (perf 2026-11-06)
            if slip == 'answered':
                if idea.get('Status') in ('open', 'snoozed'): store.set_idea_status(idea['IdeaId'], 'done', 'funnel')
                late = 0
            elif slip: lane = slip
            from .lookout import asked
            base.update(idea=idea['IdeaId'], idea_kind=idea.get('Kind'), action={k: v for k, v in action.items() if k != 'window'}, asked=asked(action), workstream=idea.get('Workstream') or '',
                        priority=triage.get('priority'), tid=action.get('tid') or tid,
                        mid=action.get('mid'), settling=bool(triage.get('pending')), who_email=action.get('who_email') or '', late_days=late,
                        urgent_request=lane == 'asked' and (bool(triage.get('urgent')) or funnel.priority_rank(triage.get('priority')) == 0))
            card = funnel._item('', 'idea', lane, compact['title'], **base)
            # A LOOSE END ABOUT A TASK THE RAIL DRAWS NO ROW FOR (sweep.loose_tasks: its only mail is your own) is THAT task's row -
            # its own verbs, Close, Remind me, Send to agent - never an idea's: Make a task on it made the same work twice
            about = sweep_task(store, idea, action)
            if about:
                # ...under the task's OWN title and mark: the line is why it is here, never its name ("TQ-1173 has no next step" under
                # the Taskuary logo stood where the task's title and source belonged - the owner, 2026-10-29)
                own = processing_all.task_mark([about], store.list_messages(about['TaskId'])) or (
                    'assistant' if processing_all.advisor_task(about) else 'own')
                card = funnel._item('', 'todo', 'yours', about.get('Title') or compact['title'],
                                    **(base | {'tid': about['TaskId'], 'idea': None, 'idea_kind': None, 'mid': None, 'channel': own,
                                               'priority': about.get('Priority'), 'preview': str(about.get('Summary') or '')[:400]}))
                card.update(loose=True, loose_at=idea.get('LastSaid'), why=idea.get('Text'))
                # closed is closed, and kept open on purpose is a state: off at once, the check puts the line down
                from . import sweep
                if about.get('Status') in ('done', 'dropped') or sweep.kept_open(about): closed = True
        else:
            card = funnel._item('', 'todo' if kind == 'task' else 'action',
                                # a task with no message is YOUR task, like one with mail (R14, 2026-09-25) - not "asked"
                                'queued' if kind == 'task' and queued else 'yours' if kind == 'task' and active else 'fyi',
                                compact['title'], **base)
        if review:
            card.update(kind='action' if review.get('Kind') == 'action' else 'review', lane='approve',
                        rid=review['ReviewId'], mid=review.get('MessageId'), draft=bool(review.get('DraftText')),
                        why='A proposed action is waiting for your approval' if review.get('Kind') == 'action' else 'A reply is waiting for your approval')
            # WHAT THE AGENT DID, between what triggered the task and what you are approving (the owner, 2026-09-28: "the
            # goal is to see what triggered the task, agent action, and what we are reviewing") - the rail knew it only
            # inside the `why` sentence; the older walk (funnel.from_feed) always carried it as `summary`
            if not card.get('summary'): card['summary'] = funnel.agent_found(store, tid)
            # a REPLY whose task also waits on a merge: its Close out runs both (verdicts.decide), so its card says so
            if review.get('Kind') not in ('action', 'slot'):
                from .card import pending as pending_card
                other = pending_card(store, tid, 'closeout')
                if other: card.update(closeout=proposals.CLOSEOUT.get(proposals._action(other)), rides=True)
            # the task's close-out (merge the PR, close the issue): ONE word, Approve - the card's sentence says what it does there
            closeout = proposals.CLOSEOUT.get(proposals._action(review)) if review.get('Kind') == 'action' else None
            if closeout:
                ev = finish_evidence(store, tid)
                # a reply waiting beside it rides WITH it (verdicts reply_text) - the same one button
                rides = bool(store._one("SELECT 1 x FROM review WHERE TaskId=? AND Status='pending' AND Kind NOT IN ('action','slot')", (tid,)))
                card.update(closeout=closeout, rides=rides, why=f"{(ev or {}).get('who') or 'The agent'} finished it - {proposals.CLOSE_WORD} {closeout}"
                                                   + (' and posts your reply' if rides else '')
                                                   + (f": {ev['summary']}" if (ev or {}).get('summary') else ''))
    if review and review.get('Kind') == 'slot':     # the task's emails (slots.py), counted - never called its reply
        n = len([r for r in pending if r.get('Kind') == 'slot'])
        card.update(lane='approve', why=f"{plural(n, 'email')} drafted for you to send")
    # ONE "AGENT FINISHED" (A17, 2026-09-25): a finish that drafted a reply left the task waiting on it, and the owner saw
    # only "reply ready" - never that the agent had finished. The reply is the move, so the card stays the reply to
    # send, and says who finished it.
    if review and task.get('Status') == 'waiting' and review.get('Kind') not in ('action', 'slot'):
        ev = finish_evidence(store, tid)
        if ev: card['why'] = f"{ev['who']} finished it - its reply is ready for your yes" + (f": {ev['summary']}" if ev.get('summary') else '')
    # ...and the row behind it says so too: a mail-backed row read 'asked you' - as if a person were
    # waiting on the owner - while the task under it was already an agent's (the owner, 2026-09-07:
    # "What about all the other tasks?")
    # WAITING ON THEM (the owner, 2026-09-25): a task set to waiting read "on you" here while the Tasks list and the
    # task page said "waiting on them" - the rail had no lane for it. The TASK only: a message from them is their
    # answer, and that is your move again (FollowUpTests)
    if not row.get('MessageId') and task.get('Status') == 'waiting' and not review and card['lane'] == 'yours': card['lane'] = 'theirs'
    # ...and a step a PERSON owes, quiet past its day plus that person's usual day, is SLIPPED: the owner's move (spec 2026-10-12)
    who = str(task.get('Assignee') or '')
    # ...whatever row leads the item (their mail, somebody else's on the thread, none): the step is theirs while it waits, and it
    # has slipped unless THEY have written on it since its day
    if (card['lane'] in ('theirs', 'asked', 'yours', 'fyi') and who.startswith('person:') and task.get('Status') == 'waiting'
            and str(task.get('DueAt') or '')[:10]):
        from . import outcomes
        try: due = date.fromisoformat(str(task['DueAt'])[:10])
        except ValueError: due = None
        if due and store._one("SELECT 1 x FROM message WHERE TaskId=? AND lower(FromEmail)=? AND SentAt>=? LIMIT 1", (tid, who[7:].lower(), due.isoformat())): due = None
        if due:
            day = outcomes.late_after(store, who[7:], int(store.get_setting('slipped_default_days', 5) or 5))
            past = (now.date() - due).days - day
            if past >= 0:
                card.update(lane='forgotten', who_email=who[7:].lower(), late_days=past,
                            why=f"{holder_name(who)} has been quiet {(now.date() - due).days} days past {due:%b %d} - late for them after {day}")
    # ...and a SLIPPED FOLLOW-UP among the item's members is the owner's move whatever row leads the item: on this rail the
    # Advisor's line about a thread joins the thread's own item, so the rule reads the members, not only the target
    if card['lane'] not in ('forgotten', 'blocked', 'approve', 'time'):
        for i in view.get('ideas') or []:
            if i.get('Status') != 'open' or i.get('Kind') != 'followup': continue
            try: a = json.loads(i.get('ActionJson') or '{}')
            except (ValueError, TypeError): a = {}
            slip, late, quiet, day = funnel.slipped_followup(store, a, now)
            if slip == 'answered': store.set_idea_status(i['IdeaId'], 'done', 'funnel'); continue
            if slip:
                card.update(lane=slip, who_email=a.get('who_email') or '', late_days=late, idea=card.get('idea') or i['IdeaId'], action=a,
                            idea_kind=card.get('idea_kind') or i.get('Kind'), why=funnel.slipped_why(a.get('who_email'), quiet, day)); break
    # A GOAL IS ONE ROW (spec 2026-10-12): its kind says its state, its sub line says the count and who is holding it, its
    # date sits where the age goes, and it is never gone while open. Its children are rows of their own, naming it.
    from .store import is_goal
    if is_goal(task) and active and not review and not worker: card.update(**goal_facts(store, task, tid, now))
    elif task.get('ParentId') and active: card.update(goal=funnel.task_ref(task['ParentId']), folded=False)
    if news:
        who = agent_word(task.get('Kind'))                 # what it IS - a profile's name is not a worker
        frm = str(news.get('FromName') or news.get('FromEmail') or 'they').split(' at ')[0]
        card.update(lane='asked' if card['lane'] in ('queued', 'saved', 'stopped') else card['lane'], why=f'{frm} wrote again since {who} finished')
        # ...and when it is the answer the agent said it was waiting on (waiton.py), Continue leads: it hands them the reply first
        if waiton.woke_by(task, news): card['woke'] = True
    # ...and WHY it has not started, which the lane word cannot say. "waiting to start" reads as a
    # queue that clears itself; every cause underneath it needs the owner instead (2026-09-14). The row says
    # which in a few words: "handed to coder, not started yet" sat on a task held for the owner, that
    # nothing would ever start (the owner, 2026-10-16) - held, failed and a real queue are three facts.
    idle = st(card['tid']).idle if card.get('tid') and (card['lane'] == 'queued' or queued and card['lane'] in ('asked', 'yours')) else None
    if queued and card['lane'] in ('asked', 'yours'): card.update(lane='queued', why=(idle or {}).get('row') or 'not started yet')
    if card['lane'] == 'queued' and card.get('tid'):
        card['why_idle'] = idle['line']
        if not card.get('why') or funnel.held_for_repo(task): card['why'] = idle['row'] or 'not started yet'
        # ...unless an agent HAD it and is gone. That is not a queue that will clear itself, it is work
        # that stopped, and the owner is the only one who moves it: `stopped`, wearing the cause as its
        # word (the owner, 2026-09-17: "stopped should stay on stopped and shown to user to handle").
        # ...and a session YOU ended is `session saved`, not `agent stopped` (A1, 2026-09-25): its report is written
        # ...but never over a new sender's hold, below: what is open is the sender to trust, not the work that went before
        if not st(card['tid']).held and (left := st(card['tid']).left): card.update(lane=left, why=card['why_idle'])
    # A NEW SENDER'S HELD TASK wears its own word, `held`, over its lane's (2026-11-17): "waiting to start" read as a start that comes by
    # itself on a task nothing starts until the owner trusts the sender - the state taskstate gives the list, the Board and the page
    if tid and active and not workers and not review and card['lane'] in ('queued', 'asked', 'yours') and st(tid).held: card['hold'] = True
    # HOW ITS LAST RUN ENDED, in the run's own word (workerstate.ended) - the reading the task list and the Board take (taskstate):
    # a run that failed or was stopped read "on you" here and one that finished "waiting to start", whatever the worker had said (G7)
    if tid and active and not workers and not persisted_working and not news and not review and card['lane'] in ('yours', 'queued') and not card.get('hold'):
        from . import workerstate as ws
        end = st(tid).end
        if end in ws.TERMINAL:
            last = st(tid).last(ws.TERMINAL) or {}
            # a failure in plain words (funnel.run_failed): "connect a CLI agent or an AI provider ..." reached the row as it was
            said = ((st(tid).failed or {}).get('sentence') if end == 'failed' else '') or ' '.join(str(last.get('Text') or '').split())
            said = said[:160]
            card.update(lane='saved' if st(tid).saved else 'stopped',
                        why=f"{agent_word(task.get('Kind'))} {'failed' if end == 'failed' else 'stopped'}" + (f': {said}' if said else ''))
        elif end == 'finished' and (waits := waiting_row(store, tid)):
            # ...but a run that finished with a post, an email or another act waiting for the owner's press is that press, not "finished - read
            # what it found" (the owner's render check, 2026-11-08: a LinkedIn post waiting for Post read "agent done") - card.waiting_row
            from .general import handles
            card.update(lane='approve', why=' '.join(str(waits.get('Reason') or 'a step waits for your yes').split())[:160], **({'chat': True} if handles(task) else {}))
        elif end == 'finished':
            last = st(tid).last(('finished',)) or {}
            said = ' '.join(str(last.get('Text') or '').split())[:160]
            # `finished`: what the move reads (funnel_presentation.move_of) - Mark done, not "who should take it?" (the owner, 2026-10-22)
            card.update(lane='yours', finished=True, why=f"{agent_word(task.get('Kind'))} replied" + (f': {said}' if said else ' - read what it found'))
    # THE LATEST ACTION IS THE STATUS (the owner, 2026-09-24). An agent parked or asking already spoke
    # for its task over a draft; one still WORKING did not, so a reply it wrote a minute into the session
    # read "reply ready" through forty more minutes of edits. Working is newer than any draft it made -
    # the reply is back the moment the agent parks or its session ends.
    from .general import starting
    if worker and active:
        agent_cards = funnel.from_agents(store, live_state=[worker], now=now)
        if agent_cards:
            # ...but where it came from stays the row's own: the agent card has no channel, and taking its blank
            # drew every row an agent picked up with a terminal instead of the Advisor, report or mail behind it
            card.update({k: v for k, v in agent_cards[0].items() if k != 'channel' or v})
        # ...A SESSION HE STOPPED READS STOPPED, as the task's header does (walk 5, 2026-11-22: "An agent is working on this" 25 minutes after his
        # Stop - from_agents makes no row for it, and this fell through to working): the one sentence (funnel.live_session_state)
        elif (said := funnel.live_session_state(tid, shown_agent(worker))) and said[1] == lanes.word('stopped'):
            card.update(kind='agent', lane='stopped', agent=shown_agent(worker), sid=worker.get('sid'), mode=worker.get('mode') or 'terminal', why=said[0])
        # ...and "working" only where the task's own state says so (taskstate - walk 35: "An agent is working on this" beside a header's "agent
        # done"): otherwise the task's row stands, and the state every surface reads is laid on it (funnel.one_state)
        elif taskstate.TaskState(store, task, session=worker).key != 'working': pass
        else:
            card.update(kind='agent', lane='working', working=shown_agent(worker), agent=shown_agent(worker), sid=worker.get('sid'),   # Taskuary, never the profile
                        mode=worker.get('mode') or 'terminal', tail=worker.get('tail') or [],
                        why='An agent is working on this; nothing needs your input yet')
    # ...a headless run too, and a START IN FLIGHT (general.starting - the mark taskstate reads the task at work by, 2026-11-17): a reply owed
    # with its agent coming up read "ready to send" over no draft while the task, the list and the Board said it was at work
    elif active and (row.get('Working') or persisted_working or (tid and starting(store, tid))):
        who = row.get('Working') or SHOWN
        card.update(kind='agent', lane='working', working=who, agent=who)
    elif active and not review:
        card = funnel.paused_conversation(store, card, st(card['tid']) if card.get('tid') else None)
    # ...but the reply is still there behind the agent: closing from its card dismisses it, so the card
    # says so ("Close without sending") rather than losing it quietly
    if review and card.get('kind') == 'agent': card.update(rid=None, draft=False, reply_pending=True)
    # ...and what an agent already did on it, for the card's middle part (AgentDid) - the reply card had it, the agent's did not
    if card.get('kind') == 'agent' and not card.get('summary'): card['summary'] = funnel.agent_found(store, tid)
    # WAITING ON A NAMED PERSON (waiton.py): an agent said only they can answer, so until they write the task is theirs - not an
    # agent stopped or saved (whose Continue would only ask again), nor one parked at its prompt reading "waiting on you"
    # ...whoever it waits on as the header says it (waiton.on_them): a reply that asked them is a wait too (walk 20: the row read "real work with
    # nobody on it" under the header's "waiting for Jordan's input")
    them = next((w for w in waiton.on_them(store, task) if not w['answered']), None) if active and not review and not news else None
    if them and (not worker or worker.get('waiting')) and card['lane'] in ('yours', 'queued', 'stopped', 'saved', 'asked', 'blocked'):
        card.update(lane='theirs', waiting_on=them['key'], why=waiton.word('them', them['who']))
    # A LOOSE END (sweep.py): the daily check found this open task in no state that moves it - waiting on nobody named, or with
    # no date - and said so on the task's own row. It is the owner's move until the state is fixed, read live here, so a date or
    # a name put on it takes the line off at once; `lane_was` is what the check reads again tomorrow
    if active and not review and not worker and tid:
        from . import sweep
        loose = sweep.loose_on(store, view.get('ideas'), task, card, deferred=bool(read.get('deferred')), now=now,
                               mids=[m['MessageId'] for m in view.get('messages') or []])
        if loose: card.update(lane_was=card['lane'], lane='yours', why=loose['Text'], loose=True, loose_at=loose.get('LastSaid'))
    read_at = processing_all._stamp(read.get('read_at'))
    # A GOAL COMES BACK ON NEWS, never on the quiet hours (the review, 2026-10-12): a step closed or a day slipped since you
    # last read it is what brings it back as yours; a quiet goal stays read however long it has been quiet - under Tasks, where every
    # goal stays (the owner, 2026-10-22: lanes.level_of)
    back = bool(str(card.get('kind') or '').startswith('goal') and card.get('news_at')
                and (not read_at or read_at <= processing_all._stamp(card['news_at'])))   # same second counts
    # AN OPEN TASK UNDER TASKS STAYS ON THE RAIL, read or not (the walk has one owner, 2026-10-30, rule 4): Next on it writes nothing,
    # opening it reads only its "+N", and only closing it or Remind me takes it off. It used to be "passed" - read, marked, drawn in a
    # band of its own and skipped for the rest of the walk (2026-09-23, 2026-10-21) - and the walk skipped the work it was walking.
    since = _agent_spoke_at(st(tid).events) if tid and card['lane'] in AGENT_STOPS else None
    held = bool(tid and active and not read.get('deferred') and card['lane'] in OWNER_LANES)
    # AN AGENT FINISHED IT (same message: "same for finished agent task?"): a task its agent closed is a
    # result nobody has looked at yet. It is on the rail once until it is read; a task the owner closed stays closed and gone.
    # ...and it STAYS IN TASKS (the owner, 2026-11-02: "when an agent closes a task on its own it should not be in reports - it
    # stays in Tasks until read"): its task lane, at its arrival place, worded "agent finished" - Next reads it and it leaves
    finished = _agent_finished(store, tid, active, review, processing_all._stamp(read.get('last_read_at')) or read_at, now)
    if finished:
        from .wrapup import replies_on
        card.update(kind='agentdone', lane='yours', who=finished['who'], summary=finished['summary'], closed=True,
                    why='the agent finished and closed it - read what it found')
        # work the owner started here has nobody behind it to answer (a brief typed in the chat) - nor has a machine's notice: the one fact
        # every Reply asks (wrapup.replies_on), where the phone read "Reply to <the notifier> with what it found"
        if not replies_on(store, {'tid': tid}): card['mid'] = None
        closed = False
        # ...and READ ONCE IS READ (the owner, 2026-09-24: "make the Next button skip reports that have
        # already been read"). The task unit's fingerprint carries its comments and artifacts, so anything
        # filed on the closed task after the read - a note, the reply going out - made it unread again and
        # Next offered the same finished result a second time. Whether the result was read after the close
        # is finished['unread']'s to say; a new MESSAGE on the task is still news and still brings it back.
        # ...THEIR message, not ours: the owner's reply to the result going out is a message on the task too,
        # and it brought the result they had just answered straight back to Next (the same ask, again)
        from .ingest import is_ours
        # ...and not one triage FILED as nothing new: a report that repeats every run joins the task it repeats
        # (same_as, fyi) and brought the finished result back after every run - read ten times (the owner, 2026-09-25)
        # ...nor one that was there when the owner's own yes ended it (owner_ended_at): they answered the task it is on - and the
        # review they answered is read by answering it (a pending one keeps the card off this road: _agent_finished)
        mine = finished.get('owner_at')
        ours = {str(m['MessageId']) for m in view.get('messages') or [] if is_ours(m) or m.get('Status') == 'filed'
                or (mine and (processing_all._stamp(m.get('CreatedAt')) or mine) <= mine)}
        units = view.get('processing_read', {}).get('units', ())
        # ...nor an Advisor idea about it: the idea is the Advisor's own card, and one never opened kept a result the
        # owner had read on the rail for days (2026-09-25)
        # ...nor a run of its agent: what one found is finished['unread']'s, and a turn that failed while he read the result brought it back at Next (2026-12-30)
        read = read | {'unread': any(not u.get('read') for u in units if u.get('entity_kind') not in ('task', 'idea', 'run', *(('review',) if mine else ()))
                                     and not (u.get('entity_kind') == 'message' and u.get('local_id') in ours))}
    if finished: card['title'] = task.get('Title') or card['title']
    # OUR OWN SEND IS A RECEIPT, NOT AN ARRIVAL. A report's alert files the message it just sent so
    # you can see that it went (reports.send_alert) - Taskuary writing to you, on WhatsApp or
    # Telegram. It arrived on the table wearing a sender's face: "Ignore this sender", "Block them
    # in Settings", offered on Taskuary's own outbound line, where blocking the sender would mean
    # blocking yourself (the owner, 2026-09-17). The funnel has always known this - _feed_skip drops
    # `Direction == 'out'` - but the canonical road asks from_feed to RENDER a row whose membership
    # was already decided, so the rule has to be said again here, where Unread is decided.
    #
    # Only when nothing else is going on: a send on a live task is part of that task's story, and a
    # draft still waiting for a yes is the owner's move whichever way the last line pointed.
    receipt = bool(not tid and not review and row.get('Direction') == 'out')
    # Worker attention is not a read operation. An active worker remains visible.
    # ...and stopped work is on the rail until it is looked at. It used to stay however often it was looked at, with
    # Later the only way to put it down - and Later is gone (R6, the owner, 2026-09-25). Under Tasks it stays in its place like the
    # rest of your work (rule 4, 2026-10-30); closing it or Remind me takes it off.
    stopped = active and card['lane'] in ('stopped', 'saved') and not read.get('deferred') and (read_at is None or bool(since and read_at < since))
    # ...and Remind me puts away a live agent or a paused conversation too, until its day (R7, 2026-09-25)
    away = bool(reminded and remind.waiting(task, now)) and not asking_now
    # ...said since it was last read: on the rail until it is read, like news on the task
    raised = bool(card.get('loose') and (read_at is None or read_at < (processing_all._stamp(card.get('loose_at')) or now)))
    unread = not closed and not receipt and bool((read['unread'] and not read.get('deferred')) or back or held or stopped or raised or (finished and finished['unread']) or
                                                 (active and not away and (worker or row.get('Working') or persisted_working or card.get('paused'))))
    # the arrow means triage moved it up: an idea or a task raised to "asked you", or an urgent ask
    card['promoted'] = bool(card.get('urgent_request')) or (card['lane'] == 'asked' and (card['kind'] == 'idea' or row.get('Channel') == 'assistant'))
    from . import processing_reads
    processing_reads.drawn(store, item['item_id'], item['view_revision'], view.get('processing_read', {}).get('units', ()))
    card.update(key='processing:' + item['item_id'], processing_id=item['item_id'],
                member_ids=list(item['member_ids']), context_revision=item['context_revision'],
                view_revision=item['view_revision'], aliases=names(item)[1:],
                unread=unread, deferred=bool(read.get('deferred')), defer_until=read.get('defer_until'),
                more=max(0, compact['counts'].get('messages', 0) - 1),
                source=row.get('SourceName') or compact['source'], status=row.get('MsgStatus') or compact['status'], order_band=funnel._band(card))
    # ...and on its day it says why it is back
    # ...said off the morning's note: remind.due clears the date as it files the note, so the date alone never said it (R13)
    due = any(c.get('Body') == remind.DUE_NOTE and str(c.get('CreatedAt') or '')[:10] == f'{now:%Y-%m-%d}' for c in view.get('comments') or [])
    if active and not read.get('deferred') and due: card['why'] = 'you asked to be reminded about this today'
    # WATCHING (watch.py, the owner, 2026-11-01): kept open for somebody else to handle - under Watching, walked after Tasks - unless its agent
    # is asking, which gets through as it does through a reminder
    from . import watch
    card['watching'] = bool(active and watch.watching(task) and not asking_now and not read.get('deferred'))
    if card['watching']: card['why'] = watch.line(store, task) or card.get('why')       # ...and says what it waits for (watch.line)
    # FOR LATER SAYS WHEN IT COMES BACK (the canvas redesign, 2026-09-29): the rail's gutter counts down to it - a row put away
    # with Remind me, on its date. Nothing else has a time to say: nothing is "passed" any more (Q7, 2026-10-30)
    card.pop('surfaced', None); card.pop('surfaced_at', None)
    if card.get('deferred'): card['back_at'] = card.get('defer_until')
    if card['lane'] == 'fyi' and not card.get('sig'):
        summaries = [r for r in view.get('processing_summaries', [])
                     if r.get('ContextRevision') == item['context_revision'] and r.get('Summary')
                     and r.get('Key') in [card['key'], *card['aliases']]]
        if summaries:
            card['summary'] = next((r for r in summaries if r['Key'] == card['key']), summaries[-1])['Summary']
    card['actionable'] = bool(unread and not card['deferred'] and not card['watching'] and not card.get('settling') and not funnel._not_yet(card))
    card['arrived_at'] = arrived_at(store, card, task, view, allowed)
    # THE ROW WEARS THE TASK'S OWN NAME, as its page does; its goal stands in only for a name that is still a mail's subject. A reply had renamed the
    # task to what it asks now and the row went on reading by the first goal: he looked for the reply and it had "disappeared" (the owner, 2026-12-31)
    if tid and card.get('tid') == tid and card.get('lane') != 'fyi':
        name, goal = (' '.join(str(task.get(k) or '').split())[:240] for k in ('Title', 'Goal'))
        # ...a mail's: his own request is filed as a message under the task's name, and its row read "send it. two things: i need..." (the thirteenth new user, 2026-12-31)
        subject = any(name == ' '.join(str(m.get('Subject') or '').split())[:240] for m in view.get('messages') or [] if m.get('Channel') != 'own')
        if said := (goal if subject else '') or name: card['task_name'] = said
    card.update(news_since_seen(view, read, allowed))
    return card


def news_since_seen(view, read, allowed) -> dict:
    """+N ON THE ROW (the owner, 2026-10-23): a reply on an item does not move its row nor change its age - both stay its arrival -
    so the row says what landed since the owner last opened it: `new_n`, the messages from others they have not been shown since,
    `latest` the newest message for the line under the title, `last_at` its time for the age's hover. A burst is one row and one "+3".
    Not shown is the message's own receipt (processing_reads), not "sent after the open": a mail polled minutes after its SentAt
    landed after an open it predates. Never opened, nothing is new on it - the whole row is."""
    from .ingest import is_ours
    from .autoreply import is_auto
    units = {u['local_id']: u for u in view.get('processing_read', {}).get('units', ()) if u.get('entity_kind') == 'message'}
    msgs = sorted((m for m in view.get('messages') or [] if m.get('SentAt') and (not allowed or m.get('MessageId') in allowed)),
                  key=lambda m: funnel_time(str(m['SentAt'])))
    seen = read.get('last_read_at') or read.get('read_at')
    new = [m for m in msgs if seen and not is_ours(m) and not is_auto(m) and not (units.get(str(m['MessageId'])) or {'read': True})['read']]
    out = {'new_n': len(new)} if new else {}
    if len(msgs) > 1:
        m = msgs[-1]
        from .triage import person_name
        out.update(last_at=str(m['SentAt']), latest={'who': 'You' if is_ours(m) else person_name(m.get('FromName')) or m.get('FromName') or m.get('FromEmail') or '',
                                                     'text': ' '.join(str(m.get('BodyText') or m.get('Subject') or '').split())[:160]})
    return out


def arrived_at(store, card, task, view, allowed):
    """WHEN THE ROW ARRIVED, its place on the rail (funnel.order_key): its task's creation, else its idea's, else its first message.
    The card's own time is its NEWEST activity - the last mail on the thread, its agent's start or question - and ordering by it moved
    a row each time one of those happened (the owner, 2026-10-22: "set by time, oldest to newest and then never move")."""
    tid = card.get('tid')
    msgs = [m for m in view.get('messages') or [] if not allowed or m.get('MessageId') in allowed]
    if tid: return arrival(store, task if task.get('TaskId') == tid else store.get_task(tid) or {'TaskId': tid}, msgs) \
        or card.get('sort_at') or card.get('since') or card.get('when')
    idea = next((i for i in view.get('ideas') or [] if i.get('IdeaId') == card.get('idea')), None) if card.get('idea') else None
    # ...an idea the Advisor wrote arrived when its words did: new evidence rewrites it in place (lookout.land), and it read "52d" beside "7h ago"
    # (the owner, 2026-12-28). One the hub finds is said again as it stands, and keeps its first day
    from .store import is_model_idea
    at = (idea.get('LastSaid') if is_model_idea(idea.get('Key') or '') else None) or idea.get('CreatedAt') or idea.get('FirstSeen') if idea else None
    return _first([at] if at else [], msgs) or card.get('sort_at') or card.get('since') or card.get('when')


_REOPENED = object()
def arrival(store, t: dict, msgs, reopened=_REOPENED) -> str | None:
    """WHEN TASK `t` ARRIVED - THE ONE CLOCK OF ITS AGE, on the rail (its place, funnel.order_key), the Tasks list and a task opened by name:
    the earlier of its creation and its first message (`msgs`: its mail) - triage makes a task a little after the mail that asked for it.
    A CLOSED task that new mail or chat reopened arrives again, with the line that reopened it: its creation is not its arrival. TQ-0021,
    made two months before, came back on a chat this morning and the rail read "68d" on the row on the table. The line is the newest one in
    before the reopen (its SentAt, the rail's clock); the reopen's own time when none is. Later replies are +N, never a move. `reopened`: when
    it was last reopened where the caller read it (store.reopens), else it is read here."""
    at = (store.reopened_at(int(t['TaskId'])) if hasattr(store, 'reopened_at') else None) if reopened is _REOPENED else reopened
    if not at: return _first([t.get('CreatedAt')], msgs)
    cut = funnel_time(str(at))
    ins = [m for m in msgs if m.get('SentAt') and m.get('Direction', 'in') != 'out' and funnel_time(str(m.get('CreatedAt') or m['SentAt'])) <= cut]
    line = str(max(ins, key=lambda m: funnel_time(str(m['SentAt'])))['SentAt']) if ins else ''
    return line if line and funnel_time(line) <= cut else str(at)        # a Date header ahead of the reopen is the sender's clock
def _first(own, msgs) -> str | None:
    "The earliest of `own` and of each message by its Date header and by when it reached us - a header set ahead of the clock is not when it arrived (not_ahead)."
    from .funnel import not_ahead
    seen = [str(x) for x in own if x] + [str(x) for m in msgs for x in (m.get('SentAt'), m.get('CreatedAt')) if x]
    return min(not_ahead(seen), key=funnel_time) if seen else None


def funnel_time(stamp):
    from .funnel import _activity_time
    return _activity_time(stamp) or datetime.max


def on_rail(card) -> bool:
    """What the rail holds: the unread, a task put away with Remind me - still open work, in For later with its day
    (the canvas redesign, 2026-09-29) - and a goal, never gone while open (spec 2026-10-12); a goal's child folded into
    its row is not a row. ONE rule for the builder and for funnel.pile, the road the page is served - the builder alone
    kept put-away rows that pile() then dropped (the final review)."""
    if card.get('folded'): return False
    if str(card.get('kind') or '').startswith('goal') and card.get('tid') and not card.get('closed'): return True
    # ...and a task under Watching, open and walked after Tasks until its thread moves (watch.py)
    return bool(card.get('unread') or ((card.get('deferred') or card.get('watching')) and card.get('tid') and not card.get('closed')))


def rail_of(cards: list) -> list:
    """The rows of a build that are ON THE RAIL (on_rail) - less an Advisor idea about a mail whose own row is still unread on it. The
    mail's row is the line until it is read, then the idea's: the two stood one under the other, the Advisor's row saying again what
    the mail's row said (one thing, one place - railcheck names it). The builder's unread rail and funnel.pile both read this."""
    on = [c for c in cards if on_rail(c)]
    mail = {c['mid'] for c in on if c.get('mid') and c.get('kind') != 'idea' and c.get('unread')}
    return [c for c in on if not (c.get('kind') == 'idea' and c.get('mid') in mail)]


def _fyi_mail(c) -> bool:
    return (c.get('lane') == 'fyi' and c.get('kind') == 'fyi' and not c.get('tid') and bool(c.get('cid'))
            and str(c.get('channel') or '').lower() == 'email')


def fold_fyi_threads(cards: list) -> list:
    """ONE FYI ROW PER EMAIL THREAD (trust audit P2, 2026-10-28): three FYI mails on one thread with no task were three rows. They are one -
    the newest mail speaking, `thread` the keys of the rest (a press on the row settles them too, funnel.settle) and `thread_n` their count
    for the row's "+N", as a task's burst is one row; `thread_items` the rest for Came from, which opens on all of them. A chat's lines are combined by triage already; a mail on a task is the task's."""
    by = {}
    for c in cards:
        if _fyi_mail(c): by.setdefault(c['cid'], []).append(c)
    gone = set()
    for cs in by.values():
        if len(cs) < 2: continue
        cs = sorted(cs, key=lambda c: funnel_time(str(c.get('last_at') or c.get('when') or '')))
        head, rest = cs[-1], cs[:-1]
        head['thread'] = [k for c in rest for k in (c['key'], *c.get('thread', ()))]
        # ...counting the UNREAD ones alone (the owner, 2026-12-23: "Why does it say 6 more when they are not new ones"): the build folds the read ones
        # too, and a daily notice counted every day he had already marked done
        head['thread_n'] = sum(bool(c.get('unread')) for c in rest)
        # ...and the mails it speaks for, oldest first, for Came from to show them all with it
        head['thread_items'] = [{k: c.get(k) for k in ('key', 'mid', 'who', 'when', 'title', 'subject', 'danger', 'danger_aim', 'channel', 'source')} for c in rest]
        head['unread'] = any(c.get('unread') for c in cs)
        gone |= {id(c) for c in rest}
    return [c for c in cards if id(c) not in gone]


# NEWS FILED ONTO A TASK IS STILL NEWS (the owner, 2026-11-24: a colleague's Teams line, read as nothing new and filed onto a task he had closed
# that morning, showed nowhere - "he thought it never came in"; "if a message is FYI on a task it should show up in the FYI section, not
# disappear"). The task's item keeps it, closed or open, and stays what it is; the rail gets one FYI row per task for what was filed onto it,
# the newest line speaking, until he walks past it. `filed:<mid>` is that row's key: walked past (or put down) at a message, every line
# filed onto its task up to it is read. Only what triage read is news - not his own lines, an auto-reply, a notice come again unchanged, or what Taskuary
# wrote itself (a report's run, an Advisor line joined to its task: the task's row speaks for it).
# ...ONLY ON A CLOSED TASK (the owner, 2026-11-27: "if it gets brought into a task and a agent looks at it we don't need it again in fyi"): a
# colleague's Teams line filed onto his OPEN task was drawn in its chat, its agent read it and answered - and an FYI row said it again, and Next
# opened the task he was on. Triage's one decision is whether a line belongs to a task; where it does and the task is open, the task's row and
# its agent have it - no second row. A closed task has no row on the rail and no agent on it, so this row is the only place it shows.
# ...and only what came AFTER it closed (his live app, 2026-12-28: a mail his agent had read and answered on the open task came back as an FYI the
# moment he marked the task done).
FILED = 'filed:'
FILED_SINCE = 'fyi_filed_since'     # what was filed before this shipped is not raised now: 84 rows on the owner's rail at once


def filed_news(store, now, *, include_read=False, keys=None, days=14, through=None) -> list:
    "One FYI card per CLOSED task that had a line filed onto it (ingest's filed road), the newest speaking, `more` the rest unread."
    from . import funnel
    from .ingest import filed_is_news, own_addresses
    from .store import OWN_CHANNELS
    from .wrapup import no_one_behind, reads_reply_row
    # app start stamps it (processing_startup.initialize): a read writes nothing, and a home not started yet raises nothing older than now
    since = store.get_setting(FILED_SINCE) or now.strftime('%Y-%m-%d %H:%M:%S')
    floor = max(str(since), (now - timedelta(days=days)).strftime('%Y-%m-%d %H:%M:%S'))
    bound = ' AND m.TaskId=(SELECT TaskId FROM message WHERE MessageId=?) AND m.MessageId<=?' if through else ''
    rows = store._rows("""SELECT m.*, t.Title AS TaskTitle,
            (SELECT r.VerdictJson FROM route r WHERE r.MessageId=m.MessageId AND r.VerdictJson IS NOT NULL ORDER BY r.RouteId DESC LIMIT 1) AS Verdict
        FROM message m JOIN task t ON t.TaskId=m.TaskId
        WHERE m.Status='filed' AND t.Status IN ('done','dropped') AND IFNULL(m.Direction,'in')='in' AND IFNULL(m.Channel,'') NOT IN (%s) AND replace(m.CreatedAt,'T',' ')>=?
          AND replace(m.CreatedAt,'T',' ')>=replace(IFNULL(t.ClosedAt,''),'T',' ')
        %s ORDER BY m.MessageId""" % (','.join('?' * len(OWN_CHANNELS)), bound), (*OWN_CHANNELS, floor, *((through, through) if through else ())))
    own = own_addresses(store)
    rows = [r for r in rows if filed_is_news(store, r, own)]
    if not rows: return []
    states = {k: v for k, v in store.funnel_states().items() if k.startswith(FILED)}
    tid_of = {r['MessageId']: r['TaskId'] for r in rows}
    read_to, held = {}, {}
    for k, v in states.items():
        try: mid = int(k[len(FILED):])
        except ValueError: continue
        tid = tid_of.get(mid) or (store.get_message(mid) or {}).get('TaskId')
        if not tid: continue
        if v.get('Status') in ('surfaced', 'done'): read_to[tid] = max(read_to.get(tid, 0), mid)
        elif v.get('Status') in ('later', 'skip') and str(v.get('Until') or '9') > now.strftime('%Y-%m-%d %H:%M:%S'): held[tid] = max(held.get(tid, 0), mid)
    by = {}
    for r in rows: by.setdefault(r['TaskId'], []).append(r)
    out = []
    for tid, rs in by.items():
        fresh = [r for r in rs if r['MessageId'] > read_to.get(tid, 0)]
        if not fresh and not include_read: continue
        r = (fresh or rs)[-1]
        key = f"{FILED}{r['MessageId']}"
        if keys is not None and key not in keys: continue
        who = r.get('FromName') or r.get('FromEmail') or r.get('SourceName') or r.get('Channel') or 'Someone'
        # ...ITS TITLE IS THE MAIL'S OWN SUBJECT (the owner, 2026-12-11: "more clear what is this email and subject looks weird"): it read
        # "<who> wrote on <task> (closed): <first line>" - sender, an old task's title and the body's opening in one headline, the subject
        # faint under it and that first line again in the body. Who is the row's `who`; the task it stays on is `kept_title`, a line apart
        line = next((x.strip() for x in str(r.get('BodyText') or '').splitlines() if x.strip()), '')
        said = (r.get('Subject') or '').strip() or funnel._cut(line, 160)
        deferred = held.get(tid, 0) >= r['MessageId']
        # ...IT IS THE MESSAGE, NOT ITS TASK (the owner, 2026-11-29: "it opens as message combined with the other ones if applicable instead of
        # opening the agent screen"): carrying the task's id it was drawn as the closed task's view - no Reply, no Send to agent - and walked
        # alone. The task it was kept on is a fact on it (`kept_on`), as every FYI's own Reply and Send to agent are its moves
        card = funnel._item(key, 'fyi', 'fyi', said, who=who, when=r.get('SentAt'), mid=r['MessageId'], channel=r.get('Channel') or '',
                            category='info', preview=r.get('BodyText') or '', why='kept on its task - nothing new to do on it, which stays closed',
                            email=r.get('FromEmail') or '', cid=r.get('ConversationId'), subject=funnel._short(r.get('Subject') or '', 140),
                            danger=funnel._short(r.get('Danger') or '', 200) or None, danger_aim=(r.get('DangerAim') or 'agent') if r.get('Danger') else None,
                            replies=reads_reply_row(store, r, own), own_reply=not no_one_behind(r.get('Channel')), kept_on=tid,
                            kept_title=funnel._short(r.get('TaskTitle') or funnel.task_ref(tid), 140))
        unread = bool(fresh) and not deferred
        card.update(filed=True, unread=unread, deferred=deferred, more=max(0, len(fresh) - 1), aliases=[],
                    member_ids=[f"message:{x['MessageId']}" for x in fresh or [r]], arrived_at=str(r.get('SentAt') or r.get('CreatedAt') or ''),
                    status='filed', source=r.get('SourceName') or '')
        card.update(order_band=funnel._band(card), actionable=unread and not funnel._not_yet(card))
        out.append(card)
    return out


def arrived(store, now, query) -> list:
    """When each message of the last day and a half came in - ARRIVALS, read or not (trust audit F2, 2026-10-28): "16 arrived today"
    counted the unread cards, so it fell to 11 and 9 as the owner read them. The page counts the ones on its own today (its zone).
    A report run its own Timeline line held back (a check that found nothing, put down by the run as it landed - reports._run_report_source)
    is not one: it counted "1 arrived" on a day nothing came in."""
    since = now.replace(tzinfo=None) - timedelta(hours=36)            # stamps are the server's own clock, as SentAt is kept
    try: rows = store._rows("SELECT m.SentAt, m.Channel, m.SourceName FROM message m LEFT JOIN funnel_state f ON f.Key='report:' || m.MessageId "
                            "WHERE IFNULL(m.Direction,'in')<>'out' AND IFNULL(m.Status,'')<>'context' AND replace(m.SentAt,'T',' ')>=? "
                            "AND NOT (m.Channel='report' AND IFNULL(f.By,'')='report') ORDER BY m.SentAt DESC LIMIT 2000",
                            (since.strftime('%Y-%m-%d %H:%M:%S'),))
    except Exception: return []
    return [r['SentAt'] for r in rows if processing_all._matches(r.get('Channel') or '', r.get('SourceName') or '', query)]


# ONE CARD MADE PER CHANGE (the owner, 2026-11-29: "every part of the app is snappy"). Every write rebuilt the rail and every row's card was
# made again - 3,600 on a full home, ~2 s of a 2.5 s rebuild behind each Next, All read, Send and Dismiss - though the write had moved one
# row. A card is kept by what it was made from: its item's view_revision (its messages, tasks, reviews, states, receipts and settings), its
# compact row, its read state and the stamped leads. A task's card reads its task's state beyond its item, so it is made again when a write
# touches that task (store.rail_touched_tasks - the rule funnel._kept_states keeps task states by); a write to a setting or a connector,
# what every card reads, drops them all; and each is kept for PILE_EVERY at most, the age a cached pile may have.
# ...an Advisor's line, a report's run, a row of several tasks read beyond their item (a thread's later mail, a source, a sent reply), so
# they are kept only across writes that move nothing but one task's own card - a comment, a transcript, a run (processing_rail.CARD_ONLY):
# an agent at work writes one every few seconds, and each made all ~125 of them again on his home (perf, 2026-12-02). Never kept: a row
# with a live agent, a goal, the Assistant's or the calendar's - what they read moves without a write to them.
_CARDS = weakref.WeakKeyDictionary()     # store -> {'mark': dirty-row top, 'by': {item_id: (key, made at, card, tid, tids if kept on calm only)}}
_ALWAYS_MADE = ('assistant', 'calendar')
# ...and what each card of the last whole build reads, by its key (funnel._patched): the tasks it was made from, or None - made again whatever
# moved (a live agent's, a goal's, the Assistant's). A write that moves only some tasks' own cards makes again only the cards that read them.
_READS = weakref.WeakKeyDictionary()     # store -> {card key: frozenset of task ids | None}


def reads_of(store) -> dict | None: return _READS.get(store)


def _reads(eligibility):
    keep, tid, reads = eligibility
    return None if not keep else frozenset({tid} if tid else reads or ())


def _kept_cards(store) -> dict | None:
    from . import funnel
    top = funnel._rail_top(store)
    if top is None: return None
    was = _CARDS.get(store)
    if was is None or was['mark'] is None: was = _CARDS[store] = {'mark': top, 'by': {}}
    elif top != was['mark']:
        try: rows = store.rail_written(was['mark'], top)
        except Exception: rows = None
        if rows is None or any(k in ('setting', 'connector') for k, _ in rows): was['by'] = {}
        elif any(v[3] or v[4] is not None for v in was['by'].values()):
            try: touched = store.rail_touched_tasks(was['mark'], top)
            except Exception: touched = None
            calm = touched is not None and any(v[4] is not None for v in was['by'].values()) and store.rail_cards_only(was['mark'], top)
            gone = lambda v: (v[4] is not None and (not calm or bool(v[4] & touched))) or (v[3] and (touched is None or v[3] in touched))
            for k in [k for k, v in was['by'].items() if gone(v)]: was['by'].pop(k, None)
        was['mark'] = top
    old = time.time() - funnel.PILE_EVERY
    for k in [k for k, v in was['by'].items() if v[1] < old]: was['by'].pop(k, None)
    return was['by']


def _keepable(item, live_state) -> tuple:
    """(kept?, its task, every task it reads when it is kept only across writes to one task's own card - else None): a row whose card is made
    from its item and its one task's stored facts alone is kept until a write touches that task."""
    from .store import is_goal
    v = item['view']
    tasks = v.get('tasks') or ()
    tids = {t['TaskId'] for t in tasks}
    if any(m.get('Channel') in _ALWAYS_MADE for m in v.get('messages') or ()) or any(is_goal(t) for t in tasks): return False, None, None
    reads = tids | {r.get('TaskId') for k in ('reviews', 'runs', 'transcripts') for r in v.get(k) or ()}
    for i in v.get('ideas') or ():
        try: a = json.loads(i.get('ActionJson') or '{}')
        except (ValueError, TypeError): a = {}
        reads |= {a.get('tid'), a.get('task')}
    reads = frozenset(int(t) for t in reads if str(t or '').isdigit())
    if any(w.get('taskId') in reads for w in live_state or ()): return False, None, None
    if (v.get('ideas') or any(m.get('Channel') == 'report' for m in v.get('messages') or ()) or len(tids) > 1
            or not tids and any(v.get(k) for k in ('reviews', 'runs', 'transcripts'))): return True, None, reads
    return True, next(iter(tids), None), None


def _card(store, kept, item, compact, live_state, now, states, noise, leads, eligibility):
    "card_for, or the card made from exactly these inputs before (_CARDS) - a copy, since the rail folds threads into its cards."
    from .funnel_presentation import detach
    from .processing_reads import state, drawn
    keep, tid, reads = (False, None, None) if kept is None else eligibility
    if not keep: return card_for(store, item, compact, live_state, now, states, noise, leads)
    key = (item['view_revision'], leads, compact, state(item, now), noise)         # ...compared, never encoded: a row not made again is the same object
    got = kept.get(item['item_id'])
    if got and got[0] == key:
        drawn(store, item['item_id'], item['view_revision'], item['view'].get('processing_read', {}).get('units', ()))
        return detach(got[2])
    card = card_for(store, item, compact, live_state, now, states, noise, leads)
    kept[item['item_id']] = (key, time.time(), detach(card), tid, reads)
    return card


def build(store, *, now=None, live_state=None, include_read=False, only=None,
          full_history=False, keys=None, rail=False):
    """`keys`: a LOOKUP, not a rail - only the items answering to one of these keys are compacted and carded (calendar
    and broken connections as ever). Looking up Current carded every root to keep one: ~300 ms in the window, ~3 s
    over the whole history (P4, 2026-10-12). The kept cards are the ones the whole build makes; counts are theirs."""
    from . import checkback, funnel, terminal
    now = now or datetime.now()
    keep = None if keys is None else (lambda item, want=frozenset(keys): not want.isdisjoint(names(item)))
    # the light road (funnel.observe): a card reads a session's state and its last lines, never its files - `git status` ran once per
    # live session on every build
    live_state = funnel.observe() if live_state is None else live_state
    query = query_for(store, only, history=not full_history)
    # ...and a lookup past the window reads the window with the named roots beside it (store._rail_lookup), never a rail of the whole history
    looked = full_history and keys is not None
    window = query_for(store, only)['days'] if looked else query['days']
    # ...A LOOKUP NEVER WAITS ON ANOTHER WRITER'S CENSUS (the owner, 2026-12-14: "all buttons instant"; a row opened or a task put away read
    # its one row here, and while an agent wrote every few milliseconds the membership worker was never caught up: each press waited out
    # SETTLE_WAIT twice, 3 s, for writes on some other task). The rows it names are read as they stand, their membership as last reconciled -
    # a projection is read from the store as it is now - and only a lookup that finds none of them waits for the worker, as a rail does.
    # `rail`: the rail's own rows made again by their keys (funnel._patched) - a rail, which waits: read before the census lands, the next read
    # found the census's own writes and built the rail again (3x the statements of a rail read under an agent)
    for attempt in ((0, 1, 2) if keys is not None and not rail else (1, 2)):
        # ...settled for this read, what is still pending was written after it: one build, never two (the owner's slow rail, 2026-12-31)
        settled = bool(attempt) and processing_all.wait_settled(store)
        snapshot = store.processing_inventory_snapshot(
            fixed_now=now.isoformat(), live_state=live_state, display_only=True,
            history_days=window, lookup=(query['days'], keys) if looked else None)
        # ...and the SECOND attempt takes what there is. A write landing between the settle check and
        # the snapshot deserves one more try; a census that is still unsettled after it is a state
        # the rail has to live in, not a reason to have no rail (processing_all.compact_inventory).
        # The pile then carries coverage.degraded and says so rather than disappearing.
        leads = processing_all.stamped_leads(snapshot['items'])     # one count serves the rows and the review cards (card_for)
        try:
            rows, coverage, counts = processing_all.compact_inventory(
                snapshot, query, include_excluded=include_read, degraded_ok=settled or attempt != 1, keep=keep, leads=leads)
            # ...and waits only where the census was behind: settled, nothing found is the answer, never a second read of the same rows
            if attempt == 0 and not rows and (snapshot['coverage'].get('processing_reconciliation') or {}).get('pending', True): continue
            break
        except processing_all.AllError as e:      # a write landed between the settle check and the snapshot: once more
            if attempt == 2 or e.detail.get('code') != 'processing_coverage_pending': raise
    by_id = {item['item_id']: item for item in snapshot['items']}
    states = store.funnel_states()
    noise = _noise_hidden(store)
    # ...each setting a card reads, read once for all of them (store.held_settings): ~1,000 queries a build on the owner's rail
    kept = _kept_cards(store) if keys is None else None       # ...a lookup cards its few rows afresh: the item on the table is read as it is
    with (store.held_settings() if hasattr(store, 'held_settings') else contextlib.nullcontext()):
        cards, dependencies = [], {}
        for row in rows:
            item = by_id[row['item_id']]
            # The card and its invalidation map use the same snapshot. Inspect each item once.
            eligibility = _keepable(item, live_state) if keys is None else None
            card = _card(store, kept, item, row, live_state, now, states, noise, leads, eligibility)
            cards.append(card)
            if keys is None: dependencies[card['key']] = _reads(eligibility)
    if keys is None: _READS[store] = dependencies
    # ...and a task put away with Remind me stays on the rail, in For later, saying its day - it is still open work, and
    # the rail is where open work lives (2026-09-29). It is never actionable, so the walk does not offer it early.
    # ...a goal's child told by the goal's row is not a row, read or unread (on_rail)
    cards = [card for card in cards if not card.get('folded')]
    if not include_read: cards = rail_of(cards)
    cards += [c for c in filed_news(store, now, include_read=include_read, keys=None if keys is None else set(keys), days=query['days'])
              if processing_all._matches(c.get('channel') or '', c.get('source') or '', query)]
    # Calendar keeps its established adapter; source filtering applies to it too.
    query = query_for(store, only)
    if processing_all._matches('calendar', '', query):
        calendar_states = store.processing_calendar_states()
        for card in funnel.from_calendar(store, now):
            receipt = calendar_states.get(card['key'], {})
            until = processing_all._stamp(receipt.get('until'))
            deferred = receipt.get('status') in ('later', 'skip') and (until is None or until > now)
            if not include_read and (receipt.get('read') or deferred):
                continue
            card.update(unread=True, deferred=False, actionable=not funnel._not_yet(card), order_band=funnel._band(card))
            card.update(unread=not receipt.get('read') and not deferred, deferred=deferred,
                        actionable=not receipt.get('read') and not deferred and not funnel._not_yet(card))
            cards.append(card)
    # A FAILING CONNECTION IS THE BELL'S, NOT A ROW (the owner, 2026-10-26: "it should be only in errors logo in corner"):
    # the "stopped answering" row said again what the bell says, with no grace for a retry still at work (problems.py).
    cards = funnel._order(fold_fyi_threads(cards))
    # ...a task he closed is off his list while its agent's check of it runs (checkback.quiet)
    if checkback.marks(store): cards = [c for c in cards if not (c.get('tid') and checkback.quiet(store, c['tid']))]
    return {'rev': snapshot['snapshot_revision'], 'items': cards, 'hidden': 0, 'muted': 0,
            'rules': [], 'canonical': True, 'coverage': coverage, 'arrived': arrived(store, now, query),
            'counts': {'all': counts['total'], 'unread': sum(c['unread'] for c in cards),
                       'actionable': sum(c['actionable'] for c in cards)},
            'lanes': [{'lane': lane, 'word': lanes.word(lane), 'role': lanes.LANE[lane]['role'],
                       'n': sum(c['lane'] == lane for c in cards)} for lane in funnel.LANES]}
