"""LOOKING OUT FOR YOU (the owner, 2026-11-02: "update the Advisor not to just improve Taskuary but to improve their JOB ... what could they
tell their boss - 'I see pain X and here is a solution'. It has to be truly novel ... not generic 'communicate more'. Someone had an idea
for a consumer assistant that checks anything you bought recently, sees if the price dropped and requests a refund. I want something like
that for your job ... a real proactive thinker looking out for you, trying to get you more credit for your work, solving pain points for
others, or seeing real issues developing").

Once every EVERY_DAYS - a day (the owner, 2026-11-03: "once a week is too inoften ... once a day, but if you said something yesterday
don't say it again") - the Advisor's clock calls `tick` every 15 minutes (server.advisor_pass -> assistant.clock, on the reports' clock);
it is cheap until due. Since 2026-11-23 the afternoon Advisor look runs a second pass when new mail or data arrived (why_not); a skip says
why. The Assistant's advisor.ideas starts one now (`start`). ONE RUN, at most CALLS model calls (the design review, 2026-11-23):

  1. READ      the model reads ONE context (window): JOB.md, SOUL.md, his memory, everything the Advisor raised before and what he did with
               it, leads task agents handed it (note_lead), a light pass (mail in and his sent mail since the last pass, what is owed either
               way, open tasks) and a DEEP look at two areas - a source or a workstream - chosen in turn by plain code (pick) with the angle
               not taken there longest (lens_of)
  2. LOOK      it may ask for READS - search the mail in and out, read a message or its attachment, a task, a report's or system's
               data, the spend and repeats tables code counts over the whole mail (money: charges, price changes, the same amount twice;
               pain: what he sends by hand on a cadence, what keeps arriving, threads that drag), his memory - for a few turns (STEPS),
               read-only, inside RUN_TOKENS, before it answers at most MAX_IDEAS in the FAMILIES
               Where his memory says what he is DRIVING (driving), the first idea is the job that most moves one of those goals forward: it
               names the goal and quotes the words of his that say it
  3. VERIFY    plain code checks every claim against what the run actually read (verify): each quote word for word in the id it cites,
               each count run again, each number in what it cites, and the stake - what it saves, in money or hours - worked out here
               from numbers it read (stake). A claim that fails drops the idea - no second model
  4. LAND      an idea's identity is its subjects and its family (same): one raised before on the same subjects is updated in place when
               the evidence is new, else held as said; a new angle is another family. Each run leaves its line (runs, run_line), and three
               runs with nothing raised say so once on the rail

No word list decides anything: the quality bar is the prompt. Code checks only what is checkable - quotes, counts, numbers, ids, that
nothing rests on a personal workstream, and that a family the owner said No more ideas like this to is not asked for.

This is the Advisor's ONE road for ideas: its twice-a-day post writes none of its own and carries what a look raised (unposted).
What passes lands as the Advisor's ordinary idea row (Key idea:lookout-<slug>, Kind = its family): Do it (Send to agent) hands it to a
task agent briefed with the idea and the words it rests on, which does the job as the job needs; Make a task, Remind me, Not ours, No more ideas like this - the verbs every idea has. The owner's verdicts
(assistant.verdicts) and how each earlier idea graded (ideagrade) are the next pass's evidence, and each family is held to the same 80%
bar as the Advisor's own kinds (ideagrade.quiet_kinds)."""
import json, re, threading
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from loguru import logger
from . import aiusage, mailfiles
from . import shipped

# WHAT IT LOOKS FOR IS HIS FILE (the owner, 2026-11-24): the goals - the families and what each means, the bar, 2-3 a day, never invented,
# never repeated, new angles welcome, how a person is spoken of - are ADVISOR.md (templates/advisor.md), read at every run (goals) by this
# look and by the twice-a-day post (assistant.think). The code keeps only what it checks: the family names an answer may carry (one per
# kind of idea, ideagrade.LOOKOUT), the reads, the evidence rules, the budgets and the answer's shape.
FAMILIES = ('money', 'pitch', 'connection', 'new_idea', 'credit', 'early_warning', 'leverage')
ADVISOR_DOC, ADVISOR_CHARS = 'advisor', 4000
KEY = 'idea:lookout-'
EVERY_DAYS, RETRY_H = 1, 6           # a day between passes (setting lookout_every_days); a pass that got no answer tries again in 6 hours
# FOUR, NOT TWO (the owner, 2026-11-05: "where is the advisor ideas about your pain points ... don't see any in my advisor today"): two
# proposals a day, both held by the check, left the Advisor empty for days. MORNING_H: the day's pass runs from the morning, not 24 hours
# after the last one - it had drifted to 5:53 PM
# 2-3 A DAY (the owner, 2026-11-23: "need 2-3 really good ideas about different parts of your job almost every day"): PER_DAY in a calendar
# day across every road that raises one - the morning pass, the afternoon look, the twice-a-day post (room_today) - never more than MAX_OPEN
# waiting on the rail. It was 3 a pass with 6 waiting, and the post's own on top: he saw "a bunch" at once (his live app, 2026-11-29)
# STEPS: the run's turns - reads, then its ideas; CALLS: those, and a re-ask or two of an answer that was not JSON
DAYS, MAX_IDEAS, PER_DAY, MAX_OPEN, STEPS, CALLS, MORNING_H = 30, 5, 3, 3, 5, 7, 7
NIGHT_H = 1               # ...and from when it builds for his goals, while he sleeps
GROUPS, OWN_GROUPS, PEOPLE, WEEKS = 30, 12, 10, 6
# ...EVERY TASK OF THE MONTH BY ITS TITLE (the owner, 2026-12-28: "imagine you were a user and looked through every email"): what people keep bringing
# is seen across all of them, a line each, and the 15 newest showed a day of it
TASKS_SHOWN, GIST, WINDOW_CHARS, MEMORY_CHARS = 150, 120, 64000, 6000
PROPOSE_TOKENS = 2600
# A RUN HAS A BUDGET (the owner, 2026-11-23: "make sure you are not using a billion tokens each time"): every turn sends the window again,
# so the window is the cost - cut at WINDOW_CHARS, each read at READ_CHARS, MAX_READS in a run - and RUN_TOKENS is the ceiling on what one
# run may send and get back (counted as characters / 4 before each call, the answer's room reserved): a turn that would pass it is the last
# ...ON THE NORMAL MODEL, FOUR TIMES THE ROOM (the owner, 2026-11-24): the look moved off the quick sorting model (brainroute.NORMAL), and
# the window, each read and the ceiling rose together - 16,000/2,500 chars and 30,000 tokens became 64,000/10,000 and 120,000, a turn at
# most ~40,000 tokens, well inside a normal model's context; the answer's room (PROPOSE_TOKENS) is the same answer
RUN_TOKENS, MAX_READS = 120000, 8
LAST_KEY, TRIED_KEY, HELD_KEY, HELD_CAP = 'lookout_last_run', 'lookout_tried_at', 'lookout_held', 20
# ROTATION (the owner, 2026-11-23: "it can't take in all the data from every system ... it should rotate through them"): each pass reads
# DEEP areas whole - the one looked at longest ago, and the one with the most new since its last look (NOTABLE or more) - and only a light
# pass over the rest. AREAS_KEY: when each was last looked at; STAMP_KEY: the newest message a pass read; SKIP_KEY: the last skip and why
DEEP, NOTABLE, AREA_GROUPS, AREA_LATEST, LIGHT_LINES, LIGHT_MAX_DAYS = 2, 10, 14, 5, 30, 4
# ...and an area with nothing new since its own last look is not read deep again for REVISIT_DAYS - a new angle on old data waits a week,
# and a run with nothing new anywhere and no area due asks nothing at all (the owner, 2026-11-23: skip the expensive look when nothing arrived)
REVISIT_DAYS = 7
AREAS_KEY, STAMP_KEY, SKIP_KEY = 'lookout_areas', 'lookout_stamp', 'lookout_skip'
# LEADS: what task agents handed it (note_lead); RUNS: each run's line; QUIET: the one "nothing for three looks" line, said once
LEADS_KEY, LEADS_CAP, RUNS_KEY, RUNS_CAP, QUIET_KEY, QUIET_RUNS, QUIET_CHARS = 'lookout_leads', 30, 'lookout_runs', 14, 'lookout_quiet_said', 3, 300
CLOCK = True               # the suite turns this off (tests/conftest.py): a bare store's Advisor run is not about this pass
_BUSY = threading.Lock()   # one pass at a time: the clock's and one the owner asked for never both pay for the same day
_ID = re.compile(r'^(msg|task|att)(\d+)$')


def _now(): return datetime.now()
def _ts(d): return d.strftime('%Y-%m-%d %H:%M:%S')
def _ago(**k): return _ts(_now() - timedelta(**k))
def _one(s, n): return ' '.join(str(s or '').split())[:n]
def _subj(s): return re.sub(r'\d+', '#', re.sub(r'^\s*((re|fw|fwd|aw)\s*:\s*|\[[^\]]{1,20}\]\s*)+', '', str(s or ''), flags=re.I)).strip().lower()[:80]


READS = {'search_mail': 'search_mail {q, sent, days}: messages in and out whose subject, sender or words hold every word of q - sent true for '
                        "the owner's own sent mail only, false for mail to him only, null for both; days back (default 30). Says how many match",
         'read_message': 'read_message {id}: one message in full, by its id (msg12), with its attachments listed (att3)',
         'read_attachment': 'read_attachment {id}: the text of one attachment - an invoice, a statement, a sheet (att3)',
         'search_tasks': 'search_tasks {q}: past and open tasks on those words, each with how it ended and when',
         'read_task': 'read_task {id}: one task - its title, status, summary and the full transcript of its chat, the newest part where it is long (task7)',
         'read_source': "read_source {name}: a report's, dashboard's or connected system's latest data in full - name as the window gives it after 'source:'",
         'spend': 'spend {q, days}: the money in his mail, counted by code - each sender that states an amount: its charges with dates and ids, '
                  'how often, the latest against the one before, the same amount twice within days, what it comes to a year; q narrows it (default 90 days)',
         'repeats': 'repeats {days}: what happens again and again, counted by code - what the owner sends by hand on a cadence, what keeps arriving '
                    'from one sender (a failure, a complaint, a question), the threads that drag (default 60 days)',
         'memory': "memory {q}: the lines of the owner's memory and JOB.md that hold any word of q",
         'chat_history': "chat_history {q, name, days, page}: live Teams chats and watched rooms. Cite as chat_history.",
         'system': "system {name, q}: a live read of a connected system - name one of its reads as the window lists them, q its arguments as JSON; "
                   "with no q, what it takes. Cite as system",
         'web': "web {q}: a public web search - never a person's name, a customer or anything private in q. Cite as web",
         'mailbox': "mailbox {name, q, sent, days}: the connected mailbox itself, asked directly - mail Taskuary never stored (sent outside "
                    "its sync, older than its first sync): name is the other side (an address or a name), q words in it, sent true "
                    "for the Sent folder, false for the Inbox, null both; days back (default 30). Cite it as mailbox"}
READ_CHARS, READS_PER_STEP, HITS = 10000, 4, 12
CHAT_CHARS = 60000       # ...a task it chose to open is read whole (the owner, 2026-12-28); what a run may spend in all is still RUN_TOKENS
SPEND_DAYS, SPEND_ROWS, SPEND_EACH, TWICE_DAYS, REPEAT_DAYS, REPEAT_MIN, REPEAT_ROWS, DRAG_N, DRAG_DAYS = 90, 20, 6, 10, 60, 3, 8, 4, 10
# what a stake may multiply by beyond what it read: the calendar's own numbers, and a percent
CONVERT = {'12', '52', '4', '7', '30', '365', '24', '60', '100'}

MECHANICS = shipped.prompt('lookout', families=', '.join(FAMILIES), reads_per_step=READS_PER_STEP, max_reads=MAX_READS,
                           reads='\n'.join(f'- {v}' for v in READS.values()))
_COMMENT = re.compile(r'<!--.*?-->', re.S)
GOALS = _COMMENT.sub('', shipped.text(ADVISOR_DOC)).strip()


def goals(store=None) -> str:
    "What the Advisor looks out for: ADVISOR.md as the owner keeps it, comments out, cut at ADVISOR_CHARS - the shipped text when it is empty"
    return (_COMMENT.sub('', str(store.doc(ADVISOR_DOC) or '')).strip()[:ADVISOR_CHARS].strip() if store is not None else '') or GOALS


def prompt(store=None) -> str:
    "The look's instructions: his goals, then what the code checks - the reads, the evidence, the answer's shape"
    return f"WHAT YOU LOOK OUT FOR (the owner's ADVISOR.md):\n{goals(store)}\n\n{MECHANICS}"
SYSTEM = prompt()           # the shipped instructions: what an idea raised before its prompt was kept opens on (asked)
_N = lambda t: {'type': [t, 'null']}
_OBJ = lambda need, props: {'type': 'object', 'additionalProperties': False, 'required': need, 'properties': props}
WANT = {'name': 'lookout', 'schema': _OBJ(['reads', 'ideas'], {
    'reads': {'type': 'array', 'items': _OBJ(['tool', 'q', 'sent', 'days', 'id', 'name'], {
        'tool': {'type': 'string', 'enum': list(READS)}, 'q': _N('string'), 'sent': _N('boolean'), 'days': _N('integer'), 'id': _N('string'), 'name': _N('string')})},
    'ideas': {'type': 'array', 'items': _OBJ(['family', 'title', 'goal', 'goal_quote', 'evidence', 'quotes', 'counts', 'stake', 'why', 'next_step', 'pitch', 'about_person', 'job'], {
        'job': {'anyOf': [{'type': 'null'}, _OBJ(['done', 'constraints', 'moves', 'team', 'needs'], {'done': {'type': 'string'}, **{k: {'type': 'array', 'items': {'type': 'string'}} for k in ('constraints', 'moves', 'needs')},
            'team': {'type': 'array', 'items': _OBJ(['name', 'does', 'model', 'uses'], {'name': {'type': 'string'}, 'does': {'type': 'string'}, 'model': {'type': 'string', 'enum': ['light', 'strong']}, 'uses': {'type': 'string'}})}})]},
        'about_person': _N('string'), 'goal': _N('string'), 'goal_quote': _N('string'),
        'family': {'type': 'string', 'enum': list(FAMILIES)}, **{k: {'type': 'string'} for k in ('title', 'evidence', 'why', 'next_step', 'pitch')},
        'stake': _OBJ(['expr', 'unit', 'assume'], {'expr': {'type': 'string'}, 'unit': {'type': 'string'}, 'assume': {
            'type': 'array', 'items': _OBJ(['n', 'what'], {'n': {'type': 'number'}, 'what': {'type': 'string'}})}}),
        'quotes': {'type': 'array', 'items': _OBJ(['ref', 'quote'], {'ref': {'type': 'string'}, 'quote': {'type': 'string'}})},
        'counts': {'type': 'array', 'items': _OBJ(['search', 'sent', 'days', 'n'], {'search': {'type': 'string'}, 'sent': _N('boolean'),
                                                                                 'days': _N('integer'), 'n': {'type': 'integer'}})}})}})}


# ── WHEN ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _every(store) -> float:
    try: return max(1.0, float(store.get_setting('lookout_every_days') or EVERY_DAYS))
    except (TypeError, ValueError): return float(EVERY_DAYS)
def open_ideas(store) -> list: return store._rows("SELECT * FROM idea WHERE Key LIKE ? AND Status IN ('open','snoozed')", (KEY + '%',))


def unposted(store) -> list:
    "What a look raised in the last day that no Advisor post has carried yet - the post's ideas (assistant._run), oldest first."
    from . import factory
    js = {i['IdeaId'] for i, _ in factory.queued(store)} if factory.on(store) else ()         # ...a job the factory starts itself is never posted too: triaged there, it ran twice
    return [i for i in store._rows("SELECT * FROM idea WHERE Key LIKE ? AND Status='open' AND MessageId IS NULL AND FirstSeen>=? ORDER BY IdeaId",
                                   (KEY + '%', _ago(days=1))) if i['IdeaId'] not in js]


def waiting(store) -> list:
    """The open ones the rail still draws - unread, or put away till a later day. WAITING IS ON THE RAIL: an idea the owner opened and
    read leaves the rail but stays open, and four such ideas read on one morning stopped every pass after it - six days without an
    idea for the owner's job (2026-11-12). A rail that cannot be read counts every open one, as before."""
    ids = open_ideas(store)
    if not ids: return []
    try:
        from . import funnel
        on = {x.get('idea') for x in funnel.pile(store, quiet=True)['items']}
    except Exception as e: logger.debug(f'lookout: the rail was not read - {e}'); return ids
    return [i for i in ids if i['IdeaId'] in on or i.get('Status') == 'snoozed']


def is_advisors(key) -> bool:
    "An idea of the Advisor's own - the look's, the post's - never what the hub found (a chase, a report failing)."
    from .store import is_model_idea
    return is_model_idea(key) or str(key or '').startswith('connect:')
def raised_today(store) -> int:
    "The Advisor's ideas raised today, on every road: new today, or an old one said again today (a post reopening it)."
    day = _now().strftime('%Y-%m-%d')
    rows = store._rows('SELECT Key FROM idea WHERE FirstSeen>=? OR (LastSaid>=? AND SaidCount>1)', (day, day))
    return sum(is_advisors(r['Key']) for r in rows)
def room_today(store) -> int:
    "How many more Advisor ideas may be raised today - the one count every road that raises one asks."
    return max(0, min(PER_DAY - raised_today(store), MAX_OPEN - len(waiting(store))))


def stamp(store) -> int:
    "The newest message a pass would read - what moved since the last pass, as one number."
    return int((store._one("SELECT MAX(MessageId) m FROM message WHERE IFNULL(Channel,'') <> 'assistant'") or {}).get('m') or 0)


def why_not(store, look: bool = False) -> str:
    """'' when a pass is due, else why not, in words. Once a calendar day from MORNING_H (or a whole day gone by) whatever moved; `look` (the
    scheduled Advisor look's own call) also when new mail or data arrived since the last pass and RETRY_H have passed - a day passed or new
    data is never skipped for facts that look the same. Never more than MAX_OPEN waiting - the rail read last."""
    last, tried, now = store.get_setting(LAST_KEY) or '', store.get_setting(TRIED_KEY) or '', _ts(_now())
    # ...WHAT HE IS DRIVING WAS JUST LEARNED: it is built for now, in the same turn of the clock - learn, design, start (the owner, 2027-01-01)
    from . import factory, memory
    gs = memory.goals(store) if factory.on(store) else []; builds = bool(gs)
    if builds and max(str(g['UpdatedAt']) for g in gs)[:19] > tried[:19]: return ''
    if tried and tried > _ago(hours=RETRY_H): return f'the last pass started at {tried[11:16]} - the next one {RETRY_H} hours after it'
    # THE FIRST LOOK IS AT A MAILBOX THAT WAS READ (the owner, 2026-12-31: "for first time it should come up with real advisor ideas after seeing their
    # system"): run while setup was still open it saw no mail, and the day's one pass was spent
    if not last:
        from . import firstrun
        if store.get_setting(firstrun.DISMISSED) == '0': return 'setup is not finished'
        if not firstrun.first_read_done(store): return 'the first read of the mail is not in yet'
    # ...WITH A GOAL TO BUILD FOR IT LOOKS AT NIGHT, and a full rail stops only the small ideas: a job is the factory's to start, not one more row
    # to read (the owner, 2027-01-01: three ideas at 08:11 left no room for the job, for good)
    every = _every(store)
    new_day = not last or (last[:10] < now[:10] and (_now().hour >= (NIGHT_H if builds else MORNING_H) or last <= _ago(days=1)) if every <= 1 else last <= _ago(days=every))
    if not new_day:
        moved = stamp(store) > int(store.get_setting(STAMP_KEY) or 0)
        if not look: return f'ran at {last[:16]} - the day\'s pass is done; the next Factory look runs it again when something new arrived'
        if not moved: return f'ran at {last[:16]} and nothing new has arrived since'
    return '' if builds and new_day else full(store)
def full(store) -> str:
    "'' while room is left today, else why not: the day's ideas are raised, or the rail holds its most."
    if (n := len(waiting(store))) >= MAX_OPEN: return f'{n} ideas already wait on the rail (at most {MAX_OPEN})'
    return f'{k} ideas were raised today (at most {PER_DAY} a day)' if (k := raised_today(store)) >= PER_DAY else ''


def due(store, look: bool = False) -> bool: return not why_not(store, look)


# ── WHAT IT READS ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
# WHAT IT READS IS FIRST-HAND (2026-11-29): a report that retells his own mail and tasks (reports.RETELLS_THE_HUB) is never read as his work -
# the mail and tasks it retells are read themselves; a report on one of his own systems is
def _first_hand() -> str:
    from .reports import RETELLS_THE_HUB
    return "MessageId NOT IN (SELECT MessageId FROM report_run WHERE MessageId IS NOT NULL AND Type IN (" + ','.join(f"'{t}'" for t in RETELLS_THE_HUB) + "))"


def _rows(store, days):
    from . import workstreams as W
    ps = W.personal(store)
    rows = store._rows("SELECT MessageId, TaskId, ConversationId, Channel, SourceName, Subject, FromName, FromEmail, RecipientsJson, Direction, "
                       "Status, SentAt, Workstream, substr(BodyText, 1, 400) BodyText, "
                       "(SELECT COUNT(*) FROM attachment a WHERE a.MessageId=message.MessageId) Attached FROM message WHERE SentAt>=? AND IFNULL(Channel,'') <> 'assistant' "
                       f"AND {_first_hand()} ORDER BY SentAt", (_ago(days=days),))
    return [m for m in rows if not (m.get('Workstream') and m['Workstream'] in ps)]       # nothing personal is read, so nothing personal is raised


def groups(store, rows) -> list:
    """The window as groups of the same subject - a recurring report, a thread, a notice that keeps coming - each counted: how many, from
    whom, how many the owner wrote, the first and last day, ids to cite and the last words. The largest, then the ones the owner wrote most on."""
    from .wsboot import _own
    g = defaultdict(lambda: {'n': 0, 'own': 0, 'who': Counter(), 'ids': [], 'first': '', 'last': '', 'gist': '', 'subject': ''})
    for m in rows:
        k = _subj(m.get('Subject')) or f"({m.get('Channel') or 'message'} with {(m.get('FromName') or m.get('FromEmail') or '?')[:40]})"
        x = g[k]; x['n'] += 1; x['ids'].append(m['MessageId']); x['subject'] = _one(m.get('Subject'), 90) or k      # the latest wording
        x['first'], x['last'] = x['first'] or str(m['SentAt'])[:10], str(m['SentAt'])[:10]
        if _own(m): x['own'] += 1
        else: x['who'][(m.get('FromName') or m.get('FromEmail') or '?')[:40]] += 1; x['gist'] = _one(m.get('BodyText'), GIST)
    xs = sorted(g.values(), key=lambda x: -x['n'])
    top, mine = xs[:GROUPS], sorted((x for x in xs[GROUPS:] if x['own']), key=lambda x: -x['own'])[:OWN_GROUPS]
    return top + mine


def group_line(x) -> str:
    ids = x['ids'] if len(x['ids']) <= 3 else [x['ids'][0], x['ids'][len(x['ids']) // 2], x['ids'][-1]]
    who = ', '.join(f"{w} x{n}" if n > 1 else w for w, n in x['who'].most_common(4))
    return (f"- \"{x['subject']}\": {x['n']} message(s) {x['first']}..{x['last']}" + (f", the owner wrote {x['own']}" if x['own'] else '')
            + (f"; from {who}" if who else '') + f"; ids {' '.join(f'msg{i}' for i in ids)}" + (f"; last said: {x['gist']}" if x['gist'] else ''))


NEW_DAYS, PAST_GROUPS, PAST_CHARS = 14, 40, 14000
def past(store, rows: list) -> list:
    """WHAT HIS MAILBOX HELD BEFORE TASKUARY (2026-12-31): a new install stores three days of mail, and nobody's real pains show in three
    days. While its oldest message is under NEW_DAYS old, the mailboxes' own six months are read (wsboot's one read of them) and counted by
    subject, his own first. Not stored, so cited as `mailbox`. Nothing personal, as everywhere."""
    if rows and str(rows[0]['SentAt']) < _ago(days=NEW_DAYS): return []
    from . import workstreams as W
    from .wsboot import DAYS as SIX_MONTHS, _mailbox_rows, _own, _recipients
    ps, ws = W.personal(store), W.streams(store)
    ms = sorted((m for m in _mailbox_rows(store, SIX_MONTHS) if not (ps and W.by_signals(ws, m)[0] in ps)), key=lambda m: m['SentAt'])
    to, said = defaultdict(Counter), {}
    for m in ms:
        if _own(m): k = _subj(m['Subject']); to[k].update(_recipients(m)); said[k] = _one(m.get('BodyText'), GIST)
    def line(x):
        k = _subj(x['subject'])
        return (f"- mailbox \"{x['subject']}\": {x['n']} message(s) {x['first']}..{x['last']}" + (f", the owner wrote {x['own']}" if x['own'] else '')
                + (f"; from {', '.join(f'{w} x{n}' for w, n in x['who'].most_common(3))}" if x['who'] else '')
                + (f"; to {', '.join(a for a, _ in to[k].most_common(3))}" if to[k] else '') + (f"; he last wrote: {said[k]}" if said.get(k) else ''))
    out, room = [], PAST_CHARS
    for l in map(line, sorted(groups(store, ms), key=lambda x: (-x['own'], -x['n']))[:PAST_GROUPS]):
        if (room := room - len(l)) < 0: break
        out.append(l)
    return out


def people(store, rows) -> list:
    """The people the owner writes to most, with how many messages came from each in each of the last WEEKS weeks (oldest first) - the
    counts a changed pattern shows in. Counted, never read."""
    from .wsboot import _own, _recipients, _mine
    me, sent, names = _mine(store), Counter(), {}
    for m in rows:
        if _own(m): sent.update(a for a in _recipients(m) if a not in me)
        elif m.get('FromEmail'): names[m['FromEmail'].lower()] = m.get('FromName') or m['FromEmail']
    start, out = _now() - timedelta(weeks=WEEKS), []
    for a, n in sent.most_common(PEOPLE):
        wk = [0] * WEEKS
        for m in rows:
            if (m.get('FromEmail') or '').lower() == a and not _own(m):
                i = int((datetime.fromisoformat(str(m['SentAt'])[:19]) - start).days // 7)
                if 0 <= i < WEEKS: wk[i] += 1
        out.append(f"- {names.get(a, a)}: the owner wrote to them {n} time(s); from them each week, oldest first: {' '.join(map(str, wk))}")
    return out


def tasks(store) -> tuple:
    """(lines, the task ids they show): how many closed in the window by kind, the latest closed, and what is open."""
    since = _ago(days=DAYS)
    done = store._rows("SELECT TaskId, Title, Kind, Status, COALESCE(ClosedAt, UpdatedAt, CreatedAt) At FROM task WHERE Status IN ('done','dropped') AND "
                       "COALESCE(ClosedAt, UpdatedAt, CreatedAt)>=? ORDER BY At DESC", (since,))
    live = store._rows("SELECT TaskId, Title, Kind, Status, CreatedAt, UpdatedAt FROM task WHERE Status NOT IN ('done','dropped') ORDER BY TaskId DESC LIMIT ?", (TASKS_SHOWN,))
    kinds, ids = Counter(t.get('Kind') or 'task' for t in done), {f"task{t['TaskId']}" for t in done[:TASKS_SHOWN] + live}
    # ...AND WHICH OF THEM AN AGENT IS ON (walk 27: an idea about a task its agent was already working, within fifteen minutes) - a fact of his day
    from .funnel import working_tids
    try: busy = working_tids(store)
    except Exception: busy = set()
    return ([f"Closed in the window: {len(done)} ({', '.join(f'{k} {n}' for k, n in kinds.most_common())})"]
            + [f"- task{t['TaskId']} closed {str(t['At'])[:10]}: {_one(t['Title'], 100)}" for t in done[:TASKS_SHOWN]]
            + ([f"Open now: {len(live)}"] + [f"- task{t['TaskId']} {t.get('Status')} since {str(t['CreatedAt'])[:10]}, last moved {str(t.get('UpdatedAt') or t['CreatedAt'])[:10]}: "
                                       f"{_one(t['Title'], 100)}" + (' - its agent is working on it now' if t['TaskId'] in busy else '') for t in live] if live else [])), ids


def _verdicts(store, every: bool = False) -> dict:
    from .assistant import verdicts
    return {r.get('key'): r for r in verdicts(store) if every or str(r.get('key') or '').startswith(KEY)}


def turned_down(store) -> set:
    """The families the owner said No more ideas like this to - never asked for again."""
    v = _verdicts(store)
    return {i.get('Kind') for i in store._rows('SELECT Key, Kind FROM idea WHERE Key LIKE ?', (KEY + '%',))
            if (v.get(i['Key']) or {}).get('verdict') == 'dismiss_kind'}


def families(store) -> list:
    """The families it may raise now: not one the owner turned down, nor one under the 80% bar (ideagrade) that raised its one today."""
    from . import ideagrade
    try: quiet = ideagrade.spent_today(store, ideagrade.quiet_kinds(store))
    except Exception: quiet = set()
    return [f for f in FAMILIES if f not in turned_down(store) and f not in quiet]


def before(store) -> list:
    """What it raised before and what the owner did with each - and what the code held back and why - as evidence for the next run. An
    idea he left without a verdict says so, nothing more: walking past is not an answer (ideagrade, 2026-11-23)."""
    from . import ideagrade
    from .assistant import VERDICT_WORD
    v, now = _verdicts(store, every=True), _ts(_now())
    word = {'taken': 'took it up', 'handled': 'handled it', 'wrong': 'turned it down', 'walked': 'no answer', 'pending': 'not answered yet'}
    out = []
    # ...EVERY line the Advisor raised, not only this pass's own: a chase or a promise its twice-a-day look raised is not a "reminder" to raise again
    for i in store._rows("SELECT * FROM idea WHERE Key NOT LIKE 'report:%' ORDER BY IdeaId DESC LIMIT 40"):
        said = VERDICT_WORD.get((v.get(i['Key']) or {}).get('verdict')) or word.get(ideagrade.grade(store._rows, i, now), 'not answered yet')
        out.append(f"- [{i.get('Kind')}] {_one(i.get('Text'), 110)} - the owner: {said}")
    out += [f"- [{h.get('family')}] {_one(h.get('title'), 140)} - held back: {_one(h.get('why'), 120)}" for h in held(store)]
    return out


def held(store) -> list:
    try: return json.loads(store.get_setting(HELD_KEY) or '[]') or []
    except ValueError: return []


def _line(m) -> str:
    "One message for the light pass: its id, day, who wrote whom, the subject and its first words."
    who = (f"the owner wrote to {', '.join(_to(m)[:3]) or 'someone'}" if (m.get('Direction') or 'in') == 'out'
           else f"from {(m.get('FromName') or m.get('FromEmail') or '?')[:40]}")
    # ...and WHAT CAME WITH IT (walk 27: "the quotes are missing" of a mail whose quotes were attached - the line showed its first words alone)
    att = f" (+{n} attachment{'s' * (n > 1)})" if (n := int(m.get('Attached') or 0)) else ''
    return f"- msg{m['MessageId']} {str(m['SentAt'])[:16]} {who} [{m.get('Channel') or 'message'}]: \"{_one(m.get('Subject'), 90)}\"{att} - {_one(m.get('BodyText'), GIST)}"


def _to(m) -> list:
    try: r = json.loads(m.get('RecipientsJson') or '{}') or {}
    except ValueError: r = {}
    return [str(a) for a in (r.get('to') or []) if a] if isinstance(r, dict) else []


def light(store, rows: list) -> tuple:
    """(lines, ids) of what came and went since the last pass - at least the last day, at most LIGHT_MAX_DAYS when the app was shut - the
    owner's own sent mail first (his promises and asks are in it), then the newest arrivals, LIGHT_LINES in all."""
    last = store.get_setting(LAST_KEY) or ''
    since = max(min(last or _ago(days=1), _ago(days=1)), _ago(days=LIGHT_MAX_DAYS))
    xs = [m for m in rows if str(m['SentAt']) >= since]
    out = [m for m in xs if (m.get('Direction') or 'in') == 'out'][-LIGHT_LINES // 2:]
    mine = {m['MessageId'] for m in out}
    xs = sorted(out + [m for m in xs if m['MessageId'] not in mine][-(LIGHT_LINES - len(out)):], key=lambda m: str(m['SentAt']))
    return [_line(m) for m in xs], {f"msg{m['MessageId']}" for m in xs}


def _back(days: int) -> str: return (_now() - timedelta(days=days)).date().isoformat()
def areas(store, rows: list) -> dict:
    """{area id: its rows} - the parts of the owner's work the window holds: each source the mail and data came by (a mailbox, a chat, a
    connected system, a recurring report or feed) and each workstream of JOB.md its messages were placed under."""
    out = defaultdict(list)
    for m in rows:
        if (src := m.get('SourceName') or m.get('Channel')): out[f'source:{src}'].append(m)
        if m.get('Workstream'): out[f"workstream:{m['Workstream']}"].append(m)
    return dict(out)


# ── MONEY AND PAIN, COUNTED BY CODE (the owner, 2026-11-23: "really useful ... especially giving ideas to save money or pain points") ──────
# What a model cannot see from a digest - the same charge twice, a price that rose, a sheet built by hand every Monday - is arithmetic over
# the whole mail, so plain code counts it and the run reads the table (spend, repeats), never the mailbox. An amount is structure (a
# currency sign and its number); what a charge IS - a duplicate tool, an unused seat, a late fee - is the model's to read from the table.
_AMT = re.compile(r'(?:\b(?:USD|EUR|GBP)\s?|[$€£]\s?)(\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)(?![\d,])'
                  r'|(?<![\w.,])(\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)\s?(?:USD|EUR|GBP)\b')
def amounts(s) -> list: return [float((a or b).replace(',', '')) for a, b in _AMT.findall(str(s or ''))]
def _cash(v) -> str: return f'${v:,.2f}'.removesuffix('.00')
def _gaps(ms) -> list: return [(datetime.fromisoformat(str(b['SentAt'])[:19]) - datetime.fromisoformat(str(a['SentAt'])[:19])).days for a, b in zip(ms, ms[1:])]
def _every_days(ms) -> int | None: return sorted(g)[len(g) // 2] if (g := _gaps(ms)) else None
def _payee(m) -> str: return _one(m.get('FromName') or (m.get('FromEmail') or '?').split('@')[-1], 40)


def charges(store, days: int = SPEND_DAYS, reader=None) -> dict:
    """{payee: [(message, amount)]} oldest first - every message to the owner that states an amount, at the largest amount it states (a
    total is never under its parts), by who sent it. Read off the database with one filter; nothing personal, none of the Advisor's own.
    `reader`: the task whose agent reads them - mail it may not read is not counted (mailsearch.reader; red team round 7)."""
    from . import mailsearch, workstreams as W
    ps, out, ok = W.personal(store), defaultdict(list), mailsearch.reader(store, reader)
    like = ' OR '.join(f"(IFNULL(Subject,'') || ' ' || IFNULL(BodyText,'')) LIKE '%{c}%'" for c in ('$', '€', '£', 'USD', 'EUR', 'GBP'))
    for m in store._rows("SELECT MessageId, TaskId, Subject, FromName, FromEmail, Direction, Status, SentAt, Workstream, SourceName, Channel, "
                         f"substr(BodyText, 1, 3000) BodyText FROM message WHERE SentAt>=? AND IFNULL(Channel,'') <> 'assistant' AND ({like}) "
                         "ORDER BY SentAt", (_ago(days=days),)):
        if (m.get('Direction') or 'in') == 'out' or (m.get('Workstream') and m['Workstream'] in ps) or not ok(m): continue
        if (xs := amounts(f"{m.get('Subject') or ''} {m.get('BodyText') or ''}")): out[_payee(m)].append((m, max(xs)))
    return dict(out)


def payee_lines(store, who: str, cs: list, rows: list = None) -> list:
    """One payee as the run reads it: a head line with what code can say of it - how often, the latest against the one before, the same
    amount twice within TWICE_DAYS, what it comes to a year at its cadence - then its charges, each with its id."""
    ms, (last, a) = [m for m, _ in cs], cs[-1]
    every = _every_days(ms)
    head = f"- {who} ({ms[-1].get('FromEmail') or '?'}): {len(cs)} charge(s) {str(ms[0]['SentAt'])[:10]}" + (f"..{str(last['SentAt'])[:10]}" if len(cs) > 1 else '')
    if every: head += f", about every {every} days"
    head += f"; latest {_cash(a)} (msg{last['MessageId']})"
    if len(cs) > 1:
        (pm, p) = cs[-2]
        head += f"; the one before {_cash(p)} (msg{pm['MessageId']})"
        if p and a != p: head += f" - {'up' if a > p else 'down'} {_cash(abs(a - p))} ({abs(a - p) / p * 100:.1f}%)"
    for (x, v), d in _twice(cs)[-2:]: head += f"; the same {_cash(v)} twice in {d} days (msg{x[0]['MessageId']}, msg{x[1]['MessageId']})"
    if every and 25 <= every <= 35: head += f"; at this rate {_cash(a * 12)} a year (12 x {_cash(a)})"
    files = [f"{x.get('Name')} (att{x['AttachmentId']})" for m in ms[-2:] for x in mailfiles.sent(store, m)][:3]
    # ...or, given `rows`, each charge added there as a record (viewspec.records: the shape a view's table and chart take as they are)
    if rows is not None: rows += [{'payee': who, 'date': str(m['SentAt'])[:10], 'amount': v, 'message': f"msg{m['MessageId']}",
                                   'subject': _one(m.get('Subject'), 70)} for m, v in cs[-SPEND_EACH:]]
    each = [] if rows is not None else [f"  - msg{m['MessageId']} {str(m['SentAt'])[:10]} {_cash(v)} \"{_one(m.get('Subject'), 70)}\"" for m, v in cs[-SPEND_EACH:]]
    return [head + (f"; attached: {', '.join(files)}" if files else '')] + each


def _twice(cs) -> list:
    "[((first, second), amount), days apart] - the same amount from one payee twice within TWICE_DAYS."
    return [(((x, y), v), g) for (x, v), (y, w) in zip(cs, cs[1:]) if v == w and 0 <= (g := _gaps([x, y])[0]) <= TWICE_DAYS]


def _signal(cs) -> bool:
    "A payee worth a pointer: a changed amount, or the same amount twice within days - counted, never judged."
    return len(cs) > 1 and (cs[-1][1] != cs[-2][1] or bool(_twice(cs)))


def spend(store, q: str = '', days: int = SPEND_DAYS, rows: list = None, reader=None) -> list:
    "The spend table: payees with a pointer first, then by what they took; `q` keeps the payees whose name, address or subjects hold every word of it."
    ws, out = _norm(q).split(), []
    for who, cs in sorted(charges(store, days, reader).items(), key=lambda kv: (not _signal(kv[1]), -sum(v for _, v in kv[1]))):
        if ws and not all(w in _norm(' '.join([who, cs[-1][0].get('FromEmail') or ''] + [m.get('Subject') or '' for m, _ in cs])) for w in ws): continue
        out += payee_lines(store, who, cs, rows)
        if len(out) > SPEND_ROWS * 4: break
    return out


# ── PAST FIGURES, FOR A TASK'S AGENT (the owner, 2026-11-24): what the app already knows of a vendor or a person in numbers - the spend
# table above, the figures their mail states, and what the record holds - so a renewal's agent reads last year's price and seat count here
# instead of asking him. One reader for the Advisor's spend read and the agent's tool (agenttools past_figures)
FIG_DAYS, FIG_MSGS, FIG_EACH = 365, 15, 3
_CLAUSE = re.compile(r'(?<=[.!?;])\s+|\n+')


def stated(store, q: str, days: int = FIG_DAYS, reader=None) -> list:
    """The figures the mail from or to `q` states - a seat count, a price, a total, a date - each sentence that holds a number, with its
    message id and date, newest first. A number is structure; what it counts is the reader's. Nothing personal, none of the Advisor's own."""
    from . import mailsearch, workstreams as W
    ws, ps, ok = _norm(q).split(), W.personal(store), mailsearch.reader(store, reader)
    if not ws: return []
    hay = "lower(IFNULL(FromName,'') || ' ' || IFNULL(FromEmail,'') || ' ' || IFNULL(RecipientsJson,'') || ' ' || IFNULL(Subject,'')) LIKE ?"
    out = []
    for m in store._rows("SELECT MessageId, TaskId, Channel, SourceName, Subject, FromName, FromEmail, Direction, SentAt, Workstream, substr(BodyText, 1, 6000) BodyText FROM message "
                         f"WHERE SentAt>=? AND IFNULL(Channel,'') <> 'assistant' AND {' AND '.join([hay] * len(ws))} ORDER BY SentAt DESC LIMIT ?",
                         (_ago(days=days), *[f'%{w}%' for w in ws], FIG_MSGS)):
        if (m.get('Workstream') and m['Workstream'] in ps) or not ok(m): continue
        cs = [c for c in (_one(x, 160) for x in _CLAUSE.split(f"{m.get('Subject') or ''}\n{m.get('BodyText') or ''}")) if re.search(r'\d', c)][:FIG_EACH]
        who = 'the owner' if (m.get('Direction') or 'in') == 'out' else _payee(m)
        out += [f"- msg{m['MessageId']} {str(m['SentAt'])[:10]} {who}: {c}" for c in cs]
    return out


def figures(store, who: str, days: int = FIG_DAYS, reader=None) -> str:
    "What the app knows of `who` in figures: its charges (spend), the figures its mail states (stated) and what the record holds (ledger.find)."
    from . import ledger
    q = _one(who, 80)
    rows = []
    money, said, rec = spend(store, q, days, rows, reader), stated(store, q, days, reader), ledger.find(store, q.split(), reader=reader)
    if not (money or said or rec): return f'Nothing in {days} days of saved mail or the record states a figure for "{q}" - try their address, or another name for them.'
    return '\n\n'.join(x for x in (f'CHARGES ({days} days, counted from the amounts their mail states):\n' + '\n'.join(money) if money else '',
                                   'EACH CHARGE, AS ROWS:\n' + json.dumps(rows, ensure_ascii=False) if rows else '',
                                   'FIGURES THEIR MAIL STATES (newest first):\n' + '\n'.join(said) if said else '',
                                   'ON RECORD:\n' + '\n'.join(f'- {x}' for x in rec) if rec else '') if x)


def repeats(store, days: int = REPEAT_DAYS, each: int = REPEAT_ROWS) -> list:
    """What happens again and again, counted: the same subject the owner SENDS on a cadence (a manual step he repeats), the same subject
    ARRIVING from one sender (a failure, a complaint, a question that comes back), and threads that DRAG - DRAG_N or more messages over
    DRAG_DAYS or more with him in them. Each line with its ids; what any of it means is the run's to read."""
    from .wsboot import _own
    own, back, th = defaultdict(list), defaultdict(list), defaultdict(list)
    for m in _rows(store, days):
        k = _subj(m.get('Subject'))
        if k: (own[k] if _own(m) else back[(k, _payee(m))]).append(m)
        if m.get('ConversationId'): th[m['ConversationId']].append(m)
    ids = lambda ms: ' '.join(f"msg{m['MessageId']}" for m in (ms if len(ms) <= 3 else [ms[0], ms[len(ms) // 2], ms[-1]]))
    span = lambda ms: f"{str(ms[0]['SentAt'])[:10]}..{str(ms[-1]['SentAt'])[:10]}" + (f", about every {e} days" if (e := _every_days(ms)) is not None else '')
    top = lambda g: sorted((x for x in g.items() if len(x[1]) >= REPEAT_MIN), key=lambda x: -len(x[1]))[:each]
    subj, long = (lambda ms: _one(ms[-1].get('Subject'), 80)), (lambda ms: _gaps([ms[0], ms[-1]])[0])
    out = ['What the owner sends again and again:'] + [f"- \"{subj(ms)}\": he sent it {len(ms)} times {span(ms)}; {ids(ms)}" for k, ms in top(own)]
    out += ['What keeps arriving from one sender:'] + [f"- \"{subj(ms)}\" from {w}: {len(ms)} times {span(ms)}; last said: {_one(ms[-1].get('BodyText'), 120)}; "
                                                       f"{ids(ms)}" for (k, w), ms in top(back)]
    drag = sorted((ms for ms in th.values() if len(ms) >= DRAG_N and any(map(_own, ms)) and long(ms) >= DRAG_DAYS), key=lambda ms: -len(ms))[:each]
    out += ['Threads that drag:'] + [f"- \"{subj(ms)}\": {len(ms)} messages over {long(ms)} days, the owner wrote {sum(map(_own, ms))}; the last from "
                                     f"{'the owner' if _own(ms[-1]) else _payee(ms[-1])} on {str(ms[-1]['SentAt'])[:10]}; {ids(ms)}" for ms in drag]
    return out


def pointers(store) -> list:
    "The window's few lines of it, so the run knows where to look without paying for a read: the payees with a pointer, the top repeats."
    cs = charges(store)
    ps = [payee_lines(store, w, c)[0] for w, c in cs.items() if _signal(c)][:6]
    return ([f"Money in his mail: {len(cs)} sender(s) stated amounts in {SPEND_DAYS} days; the ones whose amount changed or came twice:"] + (ps or ['- none'])
            + ['What repeats, the top two of each (the spend and repeats reads give the whole tables):'] + repeats(store, each=2))


# THE ANGLES (the owner, 2026-11-23: "it should not say the same thing twice but there is usually another angle to explore"): a deep look
# at an area is told which of these it took there before and which it has not taken longest - the question, never what to conclude
LENSES = {'money': 'what is paid here - twice, late, for nothing; what renews and when',
          'time': 'what is done by hand here, how often, how long',
          'failure': 'what breaks here again and again, and what would stop it',
          'people': 'who waits on whom here, who asks the same thing, who went quiet',
          'credit': 'what the owner did here that leadership has not seen, in numbers',
          'comparison': 'this month against last, one vendor or system against another',
          'absence': 'what should be here and is not - a report that stopped, a renewal with no thread'}


def coverage(store) -> dict:
    "{area: {'at': its last deep look, 'lens': {lens: when it was taken there}}} - an older record's bare time read as its look."
    try: c = json.loads(store.get_setting(AREAS_KEY) or '{}') or {}
    except ValueError: c = {}
    return {a: v if isinstance(v, dict) else {'at': str(v), 'lens': {}} for a, v in c.items()}


def looked(store) -> dict: return {a: v.get('at') or '' for a, v in coverage(store).items()}


def lens_of(store, aid: str) -> str:
    "The angle not taken on this area for longest: never taken first, in LENSES' order."
    used = (coverage(store).get(aid) or {}).get('lens') or {}
    return min(LENSES, key=lambda l: (used.get(l, ''), list(LENSES).index(l)))


def record_looks(store, deep: list):
    c, now = coverage(store), _ts(_now())
    for a in deep:
        v = c.setdefault(a, {'at': '', 'lens': {}})
        v['lens'][lens_of(store, a)] = now; v['at'] = now
    store.set_setting(AREAS_KEY, json.dumps(c), 'advisor')


def due_areas(store, xs: dict) -> list:
    "The areas worth a deep look now: never looked at, something new since their own last look, or REVISIT_DAYS since it."
    seen, old = looked(store), _ago(days=REVISIT_DAYS)
    return [a for a in xs if not seen.get(a) or seen[a] <= old or any(str(m['SentAt']) > seen[a] for m in xs[a])]


def pick(store, xs: dict, due_only: bool = False) -> list:
    """The DEEP areas this pass reads whole, by plain code: the one looked at longest ago (never first, then by name), then the one with the
    most new since its own last look when that is NOTABLE or more, else the next longest ago. Over a week every area has its turn.
    `due_only` (the clock's pass): only areas due_areas names - a look the owner asked for reads the longest ago whatever moved."""
    seen = looked(store)
    if due_only: xs = {a: xs[a] for a in due_areas(store, xs)}
    order = sorted(xs, key=lambda a: (seen.get(a, ''), a))
    if not order: return []
    first, rest = order[0], [a for a in order[1:]]
    new = {a: sum(1 for m in xs[a] if str(m['SentAt']) > seen.get(a, '')) for a in rest}
    busy = sorted(rest, key=lambda a: (-new[a], seen.get(a, ''), a))
    second = busy[0] if busy and new[busy[0]] >= NOTABLE else (rest[0] if rest else None)
    return [a for a in (first, second) if a][:DEEP]


def area_name(store, aid: str) -> str:
    """An area as the owner knows it - a workstream by its title in JOB.md, a source by its own name - never its id ('source:...',
    'workstream:...'): the deep look, the run lines and the rail say it the same way."""
    from . import workstreams as W
    kind, _, name = str(aid).partition(':')
    return (W.names(store).get(name) or name if kind == 'workstream' else name) if store is not None else name


def area_block(store, aid: str, ms: list) -> tuple:
    "(the deep look at one area, the ids it shows): its JOB.md section for a workstream, its subjects counted, its latest messages in words."
    from . import workstreams as W
    kind, name = aid.split(':', 1)
    at = looked(store).get(aid, '')
    head = (f"=== {kind} {area_name(store, aid)}: {len(ms)} message(s) in {DAYS} days; "
            + (f"you last looked closely on {at[:10]}, {sum(1 for m in ms if str(m['SentAt']) > at)} new since" if at else 'never looked at closely before') + ' ===')
    sec = W.section(store, name) if kind == 'workstream' else ''
    used, lens = (coverage(store).get(aid) or {}).get('lens') or {}, lens_of(store, aid)
    head += ('\nAngles taken here before: ' + (', '.join(f'{l} ({t[:10]})' for l, t in sorted(used.items(), key=lambda x: x[1])) or 'none')
             + f'. The one not taken longest: {lens} - {LENSES[lens]}.')
    gs, latest = groups(store, ms)[:AREA_GROUPS], ms[-AREA_LATEST:]
    text = '\n'.join([head] + ([f"What JOB.md says about it:\n{_one(sec, 1500)}"] if sec else []) + ['Its subjects, counted:']
                     + [group_line(x) for x in gs] + ['Its latest messages:'] + [_line(m) for m in latest])
    return text, {f'msg{i}' for x in gs for i in x['ids']} | {f"msg{m['MessageId']}" for m in latest}


# WHAT HE IS DRIVING (memory.goals), each goal with words of his that say it - what the first idea is chosen from, and quotes
GOAL_WORDS, GOAL_QUOTE = 2, 200
def goal_words(store, r) -> list:
    "His own words behind a goal: the goal itself where he wrote it, else the newest lines of his it rests on."
    from . import episodes, memory
    from .workstreams import is_personal
    if r['Kind'] == memory.SAID: return [r['Text']]
    cs = (store._one('SELECT * FROM comment WHERE CommentId=?', (n,)) for n in sorted((int(e[3:]) for e in r['ev'] if re.fullmatch(r'say\d+', e)), reverse=True) if not is_personal(store, src=f'say{n}'))
    return [w[:GOAL_QUOTE] for c in cs if c and (w := episodes.his_words(c))][:GOAL_WORDS]
def jobs(store, subject: str, n: int = 8) -> list:
    "The jobs raised for one goal, newest first, as [(idea row, its action)]: a goal stands for weeks, and each job starts from what the ones before it left."
    rows = ((i, json.loads(i.get('ActionJson') or '{}') or {}) for i in store._rows("SELECT * FROM idea WHERE Key LIKE ? ORDER BY IdeaId DESC LIMIT 200", (KEY + '%',)))
    return [(i, a) for i, a in rows if a.get('job') and a.get('goal') == subject][:n]
def job_line(store, i: dict, a: dict) -> str:
    "What became of one job: not started, or its task, whether it is closed, and the last thing its agent said."
    t = store.get_task(a['tid']) if a.get('took') in ('task', 'agent') and a.get('tid') else None
    if not t: return f"  - \"{_one(i['Text'], 120)}\": " + ('waits for the owner' if i['Status'] in ('open', 'snoozed') else 'not taken up')
    said = next((c['Body'] for c in store._rows("SELECT Body FROM comment WHERE TaskId=? AND ActorType='assistant_agent' ORDER BY CommentId DESC LIMIT 1", (t['TaskId'],))), '')
    return f"  - \"{_one(i['Text'], 120)}\": task{t['TaskId']}, {'closed' if t['Status'] in ('done', 'dropped') else 'open'}" + (f". Its agent ended: {_one(said, 700)}" if said else '')
def driving(store) -> str:
    from . import memory, workstreams as W
    ns = W.names(store)
    return '\n'.join(f"- goal{r['Id']}" + (f" ({ns[r['Workstream']]})" if r['Workstream'] in ns else '') + f": {r['Text']} In his words: "
                     + ' / '.join(f'"{w}"' for w in ws)
                     + (('\n  Jobs for it so far:\n' + '\n'.join(job_line(store, *j) for j in js)) if (js := jobs(store, r['Subject'])) else '') for r in memory.goals(store) if (ws := goal_words(store, r)))


def window(store, days: int = DAYS, due_only: bool = False) -> tuple:
    """(the prompt's user text, the ids it shows, the areas it read deep). ONE context, facts only: the owner (JOB, SOUL, his memory), what
    was raised before and what he did with it, the light pass (since the last pass, people, tasks), what already runs for him
    (his routines, reports and dashboards), the money and repeats
    code counted (pointers) and the deep look at the areas `pick` chose. Each block bounded; the whole cut at WINDOW_CHARS from the end,
    the deep look and the people last."""
    from .triage import job_doc
    from .workflows import setups
    wide = _rows(store, max(days, WEEKS * 7))                     # the people's weeks reach further back than the window
    rows = [m for m in wide if str(m['SentAt']) >= _ago(days=days)]
    (ll, _), (tl, _) = light(store, rows), tasks(store)
    xs = areas(store, rows)
    deep = pick(store, xs, due_only)
    blocks = [area_block(store, a, xs[a]) for a in deep]
    soul = re.sub(r'<!--.*?-->|_\([^)]*\)_', '', str(store.doc('soul') or ''), flags=re.S).strip()        # comments and the template's placeholders
    memory = re.sub(r'<!--.*?-->', '', str(store.doc('learned') or ''), flags=re.S).strip()
    job, fams = job_doc(store, 3000), families(store)
    others = sorted(set(xs) - set(deep))
    parts = [f"TODAY: {_now():%A %Y-%m-%d %H:%M}",
             f"FAMILIES YOU MAY RAISE NOW: {', '.join(fams)}" + (f" (the owner turned down or does not use: {', '.join(f for f in FAMILIES if f not in fams)})"
                                                                 if len(fams) < len(FAMILIES) else ''),
             f"THE OWNER'S JOB (JOB.md):\n{job}" if job else '', f"WHO THE OWNER IS (SOUL.md):\n{soul[:1500]}" if soul else '',
             f"WHAT THE OWNER IS DRIVING:\n{goals_}" if (goals_ := driving(store)) else '',
             f"WHAT THE OWNER ASKED YOU TO REMEMBER (his memory):\n{memory[:MEMORY_CHARS]}" if memory else '',
             (said := "BEFORE - what you raised and how the owner answered (raise more like what they took up, nothing like what they turned down):\n"
                      + ('\n'.join(before(store)) or '- nothing yet')), (lead := _leads_block(store)),
             f"SINCE YOUR LAST LOOK - mail in and the owner's own sent mail ({len(ll)}):\n" + ('\n'.join(ll) or '- nothing'),
             ("HIS MAILBOX'S LAST SIX MONTHS, from before Taskuary was here, by subject (cite as mailbox; the mailbox read opens one):\n" + '\n'.join(old)
              if (old := past(store, wide)) else ''),
             "TASKS:\n" + '\n'.join(tl),
             # ...and what already runs for him, as every list of them says it (workflows.setups) - the window named none, so a report he has was
             # a thing to build (his live app, 2026-12-07)
             "HIS ROUTINES, REPORTS AND DASHBOARDS:\n" + ('\n'.join(f"- {x['line']}" for x in setups(store)) or '- none'),
             "CONNECTED SYSTEMS you may read live:\n" + ('\n'.join(systems(store)) or '- none'),
             "MONEY AND WHAT REPEATS, COUNTED BY CODE over his whole mail:\n" + '\n'.join(pointers(store)),
             f"THE DEEP LOOK THIS TIME ({len(deep)} of {len(xs)} parts of the work; the rest get theirs on later passes"
             + (f": {', '.join(others[:30])}" if others else '') + "):\n" + ('\n\n'.join(t for t, _ in blocks) or '- nothing in the window'),
             "THE PEOPLE THE OWNER WRITES TO MOST:\n" + ('\n'.join(people(store, wide)) or '- none')]
    text = '\n\n'.join(p for p in parts if p)[:WINDOW_CHARS]
    # ...and what the run may cite is what it was SHOWN of each id - never an id named only in what it said before or in a lead
    return text, seen_of(text.replace(said, '').replace(lead, '\n') if lead else text.replace(said, '')), deep


# ── THE RUN: ONE AGENT, READ-ONLY TOOLS ────────────────────────────────────────────────────────────────────────────────────────────────
# ONE ENGINE (the design review, 2026-11-23): a proposal, then a second model judging it, read only what the window showed - the check held
# ideas on counts it could not see, and nothing could look a step further. The run now investigates for itself with tools that only read
# (READS), and what it claims is checked in plain code against what it actually read (verify) - a failing claim is dropped, no second model.

_DATE = re.compile(r'\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}(?::\d{2})?)?|\b\d{1,2}:\d{2}\b|\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b|'
                   r'\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? \d{1,2}(?:st|nd|rd|th)?\b|'
                   r'\b\d{1,2}(?:st|nd|rd|th)? (?:of )?(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b', re.I)
_NUM = re.compile(r'(?<![\w.])\d{1,3}(?:,\d{3})+(?:\.\d+)?|(?<![\w.,])\d+(?:\.\d+)?')
_REF = re.compile(r'\b((?:msg|task)\d+|mailbox)\b')
_SPAN = re.compile(r'\b(\d+)[- ]days?\b', re.I)          # a number said as a span of days


def _norm(s) -> str: return ' '.join(re.sub(r'[‘’]', "'", re.sub(r'[“”]', '"', str(s or ''))).lower().split())
def numbers(s) -> set:
    "The numbers a text states, dates and times left out (a date is its structure, not a count), each as plain digits."
    return {n.replace(',', '').rstrip('0').rstrip('.') if '.' in n else n.replace(',', '') for n in _NUM.findall(_DATE.sub(' ', str(s or '')))}


def seen_of(text: str) -> dict:
    "{ref: the lines that showed it} - what a run was shown about each id, parsed from the markers the app itself wrote (msg12, task7)."
    out = defaultdict(str)
    for l in text.splitlines():
        for r in dict.fromkeys(_REF.findall(l)): out[r] += l + '\n'
    return dict(out)


def _all(store, days: int = DAYS) -> list:
    "The window's messages with their whole words, nothing personal and none of the Advisor's own."
    from . import workstreams as W
    ps = W.personal(store)
    rows = store._rows("SELECT MessageId, Channel, SourceName, Subject, FromName, FromEmail, RecipientsJson, Direction, SentAt, Workstream, BodyText "
                       f"FROM message WHERE SentAt>=? AND IFNULL(Channel,'') <> 'assistant' AND {_first_hand()} ORDER BY SentAt", (_ago(days=days),))
    return [m for m in rows if not (m.get('Workstream') and m['Workstream'] in ps)]


def count(store, q: str, sent=None, days: int = DAYS) -> list:
    "The messages a search_mail finds - what a claimed count is recomputed from."
    ws = _norm(q).split()
    def hit(m): return all(w in _norm(' '.join(str(m.get(k) or '') for k in ('Subject', 'FromName', 'FromEmail', 'BodyText'))) for w in ws)
    def side(m): return sent is None or ((m.get('Direction') or 'in') == 'out') == bool(sent)
    return [m for m in _all(store, max(1, min(int(days or DAYS), 365))) if ws and side(m) and hit(m)]


def _days(d) -> int:
    try: return max(1, min(int(d or DAYS), 365))
    except (TypeError, ValueError): return DAYS


def read(store, r: dict, seen: dict, counts: dict) -> str:
    """One read-only tool call: its answer in words, and what it showed added to `seen` (per id) and `counts` (per search). Nothing moves."""
    from .workstreams import is_personal
    t = str(r.get('tool') or '')
    if t == 'search_mail':
        q, sent, days = _one(r.get('q'), 120), r.get('sent'), _days(r.get('days'))
        if not q: return 'search_mail: say what to search for'
        ms = count(store, q, sent, days)
        counts[(_norm(q), sent if sent is None else bool(sent), days)] = len(ms)
        head = f'search_mail "{q}" ({"his sent mail" if sent else "mail to him" if sent is False else "in and out"}, {days} days): {len(ms)} match'
        lines = [_line(m) for m in ms[-HITS:]]
        for l in lines: seen_add(seen, l)
        return '\n'.join([head + (f', the newest {HITS} shown' if len(ms) > HITS else '')] + lines)
    if t in ('read_message', 'read_task', 'read_attachment'):
        ref = str(r.get('id') or '').strip().lower()
        if not (hit := _ID.match(ref)) or hit.group(1) != {'read_message': 'msg', 'read_task': 'task', 'read_attachment': 'att'}[t]:
            return f'{t}: no such id "{_one(ref, 30)}"'
        if is_personal(store, src=_owner_ref(store, ref)): return f'{t} {ref}: personal - not read'
        if t == 'read_message':
            m = store.get_message(int(hit.group(2)))
            if not m or m.get('Channel') == 'assistant': return f'read_message {ref}: no such message'
            att = [f"{x.get('Name')} (att{x['AttachmentId']})" for x in mailfiles.sent(store, m)][:8]
            # ...AND WHO IT WENT TO (his live app, 2026-12-07: an idea to show his manager a weekly report's overdue items, the manager on
            # that report's own list) - by the one road every surface says recipients (ingest.row_recipients)
            from .ingest import recipients_said, row_recipients
            to = recipients_said(row_recipients(store, m))
            text = (f"{ref} {str(m.get('SentAt'))[:16]} " + ('the owner wrote' if (m.get('Direction') or 'in') == 'out' else f"from {m.get('FromName') or m.get('FromEmail') or '?'}")
                    + f" [{m.get('SourceName') or m.get('Channel') or 'message'}]" + (f"\nSent {to}" if to else '')
                    + f"\nSubject: {m.get('Subject') or ''}\n{str(m.get('BodyText') or '')[:READ_CHARS]}"
                    + (f"\nAttachments: {', '.join(att)}" if att else ''))
        elif t == 'read_attachment':
            text = f'{ref}: ' + _attachment(store, int(hit.group(2)))
        else:
            k = store.get_task(int(hit.group(2)))
            if not k: return f'read_task {ref}: no such task'
            head = f"{ref} {k.get('Status')}: {k.get('Title')}\n{str(k.get('Summary') or '')[:1500]}"
            text = head + (f'\nIts chat:\n{said}' if (said := transcript(store, k['TaskId'], CHAT_CHARS - len(head) - 40)) else '')
        seen[ref] = seen.get(ref, '') + text + '\n'
        return text
    if t == 'search_tasks':
        from . import search
        q = _one(r.get('q'), 120)
        if not q: return 'search_tasks: say what to search for'
        hits = [h for h in search.outcomes(store, q, limit=HITS, loose=True) if not is_personal(store, tid=h['tid'])]
        lines = [f"task{h['tid']} {h['status']}: {_one(h['title'], 100)} - on {h['when']} it said: {_one(h['settled'], 400)}" for h in hits]
        for l in lines: seen_add(seen, l)
        return '\n'.join([f'search_tasks "{q}": {len(hits)} found', *lines])
    if t == 'read_source':
        name = _one(r.get('name'), 80).removeprefix('source:')
        ms = [m for m in _all(store) if name and name in (m.get('SourceName'), m.get('Channel'))][-3:]
        if not ms: return f'read_source "{name}": nothing from it in {DAYS} days'
        out = []
        for m in ms:
            text = f"msg{m['MessageId']} {str(m['SentAt'])[:16]} {m.get('Subject') or ''}\n{str(m.get('BodyText') or '')[:READ_CHARS // 2]}"
            seen[f"msg{m['MessageId']}"] = seen.get(f"msg{m['MessageId']}", '') + text + '\n'; out.append(text)
        return f'read_source "{name}", its latest {len(ms)}:\n' + '\n\n'.join(out)
    if t in ('spend', 'repeats'):
        days = _days(r.get('days') or (SPEND_DAYS if t == 'spend' else REPEAT_DAYS))
        ls = spend(store, _one(r.get('q'), 80), days) if t == 'spend' else repeats(store, days)
        for l in ls: seen_add(seen, l)
        return f'{t} ({days} days):\n' + ('\n'.join(ls) if ls else 'nothing')
    if t == 'memory':
        from .triage import job_doc
        ws = set(_norm(r.get('q')).split())
        ls = [l.strip() for l in (str(store.doc('learned') or '') + '\n' + str(job_doc(store, 20000) or '')).splitlines()
              if l.strip() and ws & set(_norm(l).split())][:20]
        text = '\n'.join(ls) or 'nothing'
        if ls: seen['memory'] = seen.get('memory', '') + text + '\n'
        return f'memory "{_one(r.get("q"), 60)}" (cite it as memory):\n{text}'
    if t == 'chat_history':
        from . import chatread
        if not (r.get('q') or r.get('name') or r.get('page')): return 'chat_history needs words, a sender or a page'
        said = chatread.owner_read(store, {'query': r.get('q'), 'sender': r.get('name'), 'since': _back(_days(r.get('days'))), 'page': r.get('page')})
        seen['chat_history'] = seen.get('chat_history', '') + said + '\n'
        return 'chat_history (cite as chat_history)\n' + said
    if t == 'system':
        name = _one(r.get('name'), 80)
        if not str(r.get('q') or '').strip():
            from .agenttools import find
            return find(store, None, name)
        try: said = system(store, name, json.loads(r['q']) if isinstance(r['q'], str) else dict(r['q']))
        except Exception as e: return f'system {name}: {_one(e, 400)}'
        seen['system'] = seen.get('system', '') + said + '\n'
        return f'system {name} (cite as system):\n{said}'
    if t == 'web':
        # ...the one search every agent's web_search takes (webtools.search), held where a HIPAA profile holds it
        from . import webtools
        q = _one(r.get('q'), 200)
        if not q: return 'web: say what to search for'
        said = webtools.search(store, 0, q, None, lambda x: system(store, x.pop('type'), x), lambda url: webtools.fetch(store, {'url': url}))
        seen['web'] = seen.get('web', '') + said + '\n'
        return f'web "{q}" (cite as web):\n{said}'
    if t == 'mailbox':
        # ...BY THE ONE READ EVERY ROAD TAKES (mailboxread.read, said by mailboxread.says): a task agent's read_mailbox, the Assistant's too
        from . import mailboxread
        who, q, sent, days = _one(r.get('name'), 120), _one(r.get('q'), 120), r.get('sent'), _days(r.get('days'))
        if not (who or q): return 'mailbox: say whose mail (name) or what words (q) to look for'
        said = mailboxread.says(mailboxread.read(store, '' if sent is None else 'sent' if sent else 'inbox', _back(days), who=who, words=q, per=HITS))
        for l in said.splitlines():
            if l.startswith('- mailbox '): seen_add(seen, l)
        return f'mailbox "{who or q}" ({days} days, cite it as mailbox):\n{said}'
    return f'no tool "{_one(t, 30)}" - the tools are {", ".join(READS)}'


def transcript(store, tid: int, most: int) -> str:
    """A task's chat as it was said - his lines, each message, each agent's words and what it called - the newest `most` characters (the owner,
    2026-12-28: "It should see full transcript of every task"). What a tool answered is left to the tool: it is the bulk of a chat."""
    from . import chatlog
    out = []
    for x in chatlog.read(store, int(tid), 'everything')['items']:
        k = x.get('kind')
        if k == 'turn':
            out += [f"AGENT: {_one(s.get('text'), 1200)}" if s.get('k') == 'text' else f"AGENT CALLED {_one(s.get('title') or s.get('name'), 60)}: {_one(s.get('text'), 120)}"
                    for s in x.get('steps') or [] if s.get('text')]
            out += [f"CARD {_one(c.get('what'), 60)}: {c.get('status') or ''}" for c in x.get('cards') or []]
            if x.get('fail'): out.append(f"FAILED: {_one(x['fail'], 200)}")
        elif k == 'card': out.append(f"CARD {_one(x.get('what'), 60)}: {x.get('status') or ''}")
        elif words := _one(x.get('words') or x.get('text'), 1200): out.append(f"{'OWNER' if k == 'line' or x.get('own') else x.get('who') or 'NOTE'}: {words}")
    text = '\n'.join(out)
    return text if len(text) <= most else '...\n' + text[-most:]


def systems(store) -> list:
    "The connected systems it may query, a line each with the names of their reads - what `system` takes."
    from .docsync import tool_cards
    return [f"- {c.get('Name') or c['Type']}: {', '.join(ks)}" for c, kinds in tool_cards(store) if (ks := [k for k in kinds if _reads(store, k, {})])]
def _reads(store, t: str, cfg: dict) -> bool:
    from . import scopes
    return scopes.kind_of(t, cfg, store=store) == 'read'


def system(store, t: str, args: dict) -> str:
    """One read of a connected system, run as an agent's call is (scopes.kind_of, reports.query_only) and never as a write: the Advisor holds no
    card and has no press, so what is not a read is refused here."""
    from .docsync import tool_cards
    from .reports import pair, query_only, ran, resolve_cfg
    want = args.get('connector_id')
    card = next((c for c, kinds in tool_cards(store) if t in kinds and (not want or str(c['ConnectorId']) == str(want))), None)
    if not card: raise ValueError(f"no connected system has {t} - they are: {'; '.join(systems(store)) or 'none'}")
    cfg = {**query_only(args), 'type': t, 'connector_id': card['ConnectorId'], '_write': False}
    if not _reads(store, t, cfg): raise ValueError(f'{t} with these arguments is not a read')
    head, out = pair(ran(t, resolve_cfg(store, cfg)))
    return f'{head}\n{out}'[:READ_CHARS]


def _owner_ref(store, ref: str) -> str:
    "An attachment's message id (att3 -> msg12) - what is personal, and what an idea is about, is its message's."
    k, n = _ID.match(ref).groups() if _ID.match(ref) else ('', 0)
    return f"msg{(store.get_attachment(int(n)) or {}).get('MessageId') or 0}" if k == 'att' else ref


def _attachment(store, aid: int) -> str:
    "One attachment's text, cut at READ_CHARS - or why there is none."
    from pathlib import Path
    from . import attachtext
    x = store.get_attachment(aid)
    if not x or (store.get_message(x.get('MessageId')) or {}).get('Channel') in (None, 'assistant'): return 'no such attachment'
    p = Path(x['Path']) if x.get('Path') else None
    if not p or not p.is_file(): return f"{x.get('Name')}: the file is not kept"
    got = attachtext.read(x.get('Name'), p.read_bytes())
    return f"{x.get('Name')} (on msg{x['MessageId']})\n" + (str(got.get('text') or '')[:READ_CHARS] or got.get('note') or '(no text in it)')


def seen_add(seen: dict, line: str):
    for r in dict.fromkeys(_REF.findall(line)): seen[r] = seen.get(r, '') + line + '\n'


def _age(store, ref: str) -> set:
    "How many days (and weeks) ago a cited message was sent or a task was opened - the ages a claim may state."
    k, n = _ID.match(ref).groups() if _ID.match(ref) else ('', 0)
    row = (store.get_message(int(n)) or {}).get('SentAt') if k == 'msg' else (store.get_task(int(n)) or {}).get('CreatedAt') if k == 'task' else None
    try: d = (_now() - datetime.fromisoformat(str(row)[:19])).days
    except ValueError: return set()
    return {str(x) for x in (d - 1, d, d + 1, d // 7, (d + 6) // 7) if x >= 0}


def verify(store, d: dict, seen: dict, counts: dict, fams: list) -> tuple:
    """(the idea as the code checked it, None) or (None, why it was dropped). Every quote must stand word for word in what the run read of
    the id it cites; every count it claims is run again and must match; every number it states must be in what it cites, a count that
    held, or a cited item's age. Checked in code - no second model - and anything that fails drops the idea."""
    from .workstreams import is_personal
    if not isinstance(d, dict) or d.get('family') not in fams: return None, 'not a family it may raise now'
    x = {k: _one(d.get(k), 600) for k in ('title', 'evidence', 'why', 'next_step', 'pitch')}
    if (empty := [k.replace('_', ' ') for k, v in x.items() if not v]): return None, f"its {' and '.join(empty)} {'was' if len(empty) == 1 else 'were'} left empty"
    qs = [{'ref': str(q.get('ref') or '').strip().lower(), 'quote': _one(q.get('quote'), 300)} for q in d.get('quotes') or [] if isinstance(q, dict)]
    if not qs: return None, 'it quotes nothing it read'
    for q in qs:
        if q['ref'] not in seen: return None, f"it cites {q['ref'] or 'nothing'}, which the run never read"
        if len(q['quote']) < 8 or _norm(q['quote']) not in _norm(seen[q['ref']]): return None, f"the words \"{_one(q['quote'], 60)}\" are not in {q['ref']} as read"
    refs = list(dict.fromkeys(q['ref'] for q in qs))[:6]
    if any(is_personal(store, src=_owner_ref(store, r)) for r in refs): return None, 'it rests on something personal'
    held = set()
    for c in d.get('counts') or []:
        if not isinstance(c, dict): continue
        k = (_norm(c.get('search')), c.get('sent') if c.get('sent') is None else bool(c.get('sent')), _days(c.get('days')))
        n = len(count(store, c.get('search') or '', k[1], k[2]))
        if k not in counts: return None, f"it counts \"{_one(c.get('search'), 40)}\", a search the run never made"
        if str(c.get('n')) != str(n): return None, f"it says {c.get('n')} for \"{_one(c.get('search'), 40)}\"; the mail holds {n}"
        held.add(str(n))
    # ABOUT A PERSON, ONLY THE PATTERN (ADVISOR.md): an idea the model says is about someone stands on counts or dates - a count that held, or
    # a number or date in what it quotes - never on a line read for what it may say about them (the real-model check, 2026-11-27)
    if _one(d.get('about_person'), 80) and not (held or any(numbers(q['quote']) or _DATE.search(q['quote']) for q in qs)):
        return None, 'it is about a person and rests on no count or date'
    # ...AND THE LENGTH OF EVERY WINDOW IT READ OVER (2026-11-29: "944 failures in 30 days" and "chased it 2 days ago, 30 days of mail" were
    # dropped as "the number 30 is not in what it cites" - the days the code read, or a search it ran, span is a fact this code set itself)
    # ...stated AS a span of days ("in the last 30 days", "a 30-day window") - the same number as a count of anything else still needs its evidence
    spans = {str(x) for x in (DAYS, SPEND_DAYS, REPEAT_DAYS, FIG_DAYS)} | {str(k[2]) for k in counts}
    backed = held | {str(len(refs))} | {n for r in refs for n in numbers(seen[r]) | _age(store, r)}
    st, why = stake(d.get('stake'), backed)
    if why: return None, why
    goal = None
    if (g := _one(d.get('goal'), 20).lower()):
        from . import memory
        said, r = _one(d.get('goal_quote'), 300), next((r for r in memory.goals(store) if g == f"goal{r['Id']}"), None)
        if r and memory.goal_of(r) != 'driving': return None, 'a factory works on what the owner is driving; what good means and what they will not trade are its constraints'
        if not r or len(said) < 8 or not any(_norm(said) in _norm(w) for w in goal_words(store, r)): return None, "the words it gives for its goal are not the owner's"
        if (on := standing(store, r['Workstream'])): return None, f"a factory already works on that (TQ-{on['TaskId']:04d})"
        goal = {'text': r['Text'], 'quote': said, 'subject': r['Subject']}
    job, why = team(d.get('job'), goal['text'], [k['Text'] for k in memory.goals(store) if k['Workstream'] == r['Workstream'] and memory.goal_of(k) != 'driving']) if goal else (None, '')
    if why: return None, why
    if d['family'] == 'money' and not st: return None, 'a money idea says what it saves or costs, as arithmetic on what it read'
    said_ = _SPAN.sub(lambda m: ' ' if m[1] in spans else m[0], ' '.join((x['title'], x['evidence'], x['why'], x['pitch'])))
    if (loose := sorted(numbers(said_) - backed - (st or {}).get('backs', set()))):
        return None, f"the number {loose[0]} is not in what it cites"
    return x | {'family': d['family'], 'title': x['title'][:140], 'refs': refs, 'quotes': [q for q in qs if q['ref'] in refs],
                **({'goal': goal, 'job': job} if goal else {}), **({'stake': {k: v for k, v in st.items() if k != 'backs'}} if st else {})}, None


def _calc(expr: str) -> float:
    "The value of + - * / and brackets over plain numbers - nothing else is arithmetic here."
    import ast, operator as op
    ops = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv}
    def ev(n):
        if isinstance(n, ast.Constant) and type(n.value) in (int, float): return float(n.value)
        if isinstance(n, ast.BinOp) and type(n.op) in ops: return ops[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub): return -ev(n.operand)
        raise ValueError('not arithmetic')
    return ev(ast.parse(expr.replace(',', '').replace('x', '*').replace('×', '*'), mode='eval').body)


def _shown(v: float) -> str: return f'{v:,.0f}' if abs(v) >= 10 or v == int(v) else f'{v:,.1f}'


def stake(s, backed: set) -> tuple:
    """({expr, value, unit, assume, line, backs}, None), (None, None) when it states none, or (None, why it was dropped). The stake's
    arithmetic is worked out HERE, never taken from the model: each number in it is one the run read (backed), a calendar factor
    (CONVERT), or an estimate it says is its own (assume); its result - and that result rounded - may then be stated in the idea."""
    if not isinstance(s, dict) or not (expr := _one(s.get('expr'), 120)): return None, None
    mine = {numbers(str(a['n'])).pop(): _one(a.get('what'), 80) for a in s.get('assume') or []
            if isinstance(a, dict) and isinstance(a.get('n'), (int, float)) and numbers(str(a['n']))}
    try: v = _calc(expr)
    except (ValueError, SyntaxError, ZeroDivisionError, TypeError): return None, f'its stake "{_one(expr, 40)}" is not arithmetic'
    if (loose := sorted(numbers(expr.replace('x', ' ').replace('×', ' ')) - backed - CONVERT - set(mine))):
        return None, f"the number {loose[0]} in its stake is not in what it cites"
    unit = _one(s.get('unit'), 30) or ''
    money = '$' in unit
    show = (_cash(round(v)) if money else _shown(v)) + (f" {unit.replace('$', '').strip()}" if unit.replace('$', '').strip() else '')
    est = f" ({'; '.join(f'{n}: {w}' for n, w in mine.items())} - an estimate)" if mine else ''
    # ...ITS WORDS ARE THE RESULT, THE FORMULA IS THE WORKING (walk 17, K7: "$2,550 recoverable if the duplicate = 2550" on his card): `said` is
    # what the card and the Advisor's line say; `line`, with the arithmetic, what the agent it is handed to reads (brief)
    said, line = f'{show}{est}', f'{show} = {expr}{est}'
    backs = numbers(f'{v:.2f} {round(v)} {_shown(v)}') | {str(int(round(v, -k))) for k in (1, 2, 3) if abs(v) >= 10 ** k} | set(mine)
    return {'expr': expr, 'value': round(v, 2), 'unit': unit, 'assume': [{'n': n, 'what': w} for n, w in mine.items()], 'said': said, 'line': line,
            'backs': backs}, None


# ── IDENTITY: THE SAME SUBJECTS IN THE SAME FAMILY ARE ONE IDEA ─────────────────────────────────────────────────────────────────────────
def subjects(store, refs) -> list:
    "What an idea is about, as a set: each message's thread subject (or its conversation), each task, the memory."
    out = set()
    for r in (_owner_ref(store, x) for x in refs):
        k, n = _ID.match(r).groups() if _ID.match(r) else (r, '')
        if k == 'msg':
            m = store.get_message(int(n)) or {}
            out.add('s:' + (_subj(m.get('Subject')) or str(m.get('ConversationId') or r)))
        else: out.add(r)
    return sorted(out)


def same(store, family: str, subs: list) -> dict | None:
    """The idea raised before on these subjects in this family - half or more of the subjects shared - or None. A new angle on the same
    subjects is another family, and a new idea."""
    b = set(subs)
    for i in store._rows('SELECT * FROM idea WHERE Key LIKE ? AND Kind=? ORDER BY IdeaId DESC', (KEY + '%', family)):
        try: a = json.loads(i.get('ActionJson') or '{}') or {}
        except ValueError: a = {}
        was = set(a.get('subjects') or subjects(store, [e.get('ref') for e in a.get('evidence') or [] if e.get('ref')]))
        if was and b and len(was & b) * 2 >= len(was | b): return i | {'act': a}
    return None


def ref_line(store, ref: str) -> str:
    """What one cited id is, for the card: a message's day, sender and subject, a task's title."""
    if ref == 'memory': return "the owner's memory"
    if ref == 'mailbox': return 'the connected mailbox, asked directly'
    if ref == 'chat_history': return 'connected chat history'
    k, n = _ID.match(ref).groups()
    if k == 'att': return f"{(store.get_attachment(int(n)) or {}).get('Name') or 'an attachment'} on {ref_line(store, _owner_ref(store, ref))}"
    if k == 'msg':
        m = store.get_message(int(n)) or {}
        who = 'the owner' if (m.get('Direction') or 'in') == 'out' else (m.get('FromName') or m.get('FromEmail') or 'someone')
        return f"{str(m.get('SentAt') or '')[:10]} {who}: {_one(m.get('Subject'), 90)}"
    t = store.get_task(int(n)) or {}
    return f"task {t.get('Status') or ''}: {_one(t.get('Title'), 90)}"


@aiusage.named('advisor.lookout')
def investigate(store, llm, user: str, seen: dict, system: str = None) -> dict | None:
    """The run: the model reads the window, asks for reads (STEPS turns, MAX_READS reads at most), and answers its ideas - all inside
    RUN_TOKENS. None when it never answered; else {'ideas': as checked, 'dropped': [(idea, why)], 'reads': what it read, 'tokens'}.
    WHAT THE CHECK HELD IS ITS ANSWER, as a read's is (the owner's live app, 2026-12-13: "Verify the next payroll posts automatically" and
    five more held for a part left empty, never seen again): where a turn is left, the next one is told which ideas held and why, once, and
    what it answers again is checked the same way - an idea that held twice is dropped."""
    from .llm import ask_json
    SYS = system or prompt(store)
    LAST = '\n\nThis is your last turn: answer your ideas now, no reads.'
    counts, reads, said, fams, tok = {}, [], user, families(store), {'in': 0, 'out': 0, 'calls': 0, 'budget': RUN_TOKENS}
    ok, held_ = [], []               # what passed the check, and what it held: kept across a turn the check's answer was told
    def cost(text): return (len(SYS) + len(text)) // 4 + PROPOSE_TOKENS        # a turn: its prompt, and the room to answer
    def spent(): return tok['in'] + tok['out']
    def ask(text):
        # ...the meter wraps the brain, so a re-ask for JSON inside ask_json is counted - and refused, past the ceiling - too
        def metered(system, user_, **kw):
            if spent() + (len(system) + len(user_)) // 4 + PROPOSE_TOKENS > RUN_TOKENS: return ''
            tok['in'] += (len(system) + len(user_)) // 4; tok['calls'] += 1
            a = llm(system, user_, **kw); tok['out'] += len(str(a or '')) // 4
            return a
        metered.takes_want = getattr(llm, 'takes_want', None)
        return ask_json(metered, SYS, text, want=WANT, max_tokens=PROPOSE_TOKENS)
    def done(**k):
        if (real := real_tokens(store, getattr(aiusage.asked(), 'rids', None))): tok['real'] = real
        return {'ideas': [], 'dropped': [], 'reads': reads, 'tokens': tok} | k
    for step in range(STEPS):
        # THE CEILING: a turn after which another (with its reads) would not fit is the last; one that does not fit with what was read
        # drops the reads; one that does not fit at all is not asked
        now_ = cost(said + LAST)
        last = (step == STEPS - 1 or len(reads) >= MAX_READS
                or spent() + now_ + now_ + READS_PER_STEP * READ_CHARS // 4 > RUN_TOKENS)
        if spent() + now_ > RUN_TOKENS:
            said = user + '\n\n(what you read this run is left out: the run is at its budget)'
            if spent() + cost(said + LAST) > RUN_TOKENS: return done()
        got = ask(said + (LAST if last else ''))
        if not isinstance(got.data, dict):
            logger.info(f'lookout: no answer - {got.error}')
            return None if step == 0 else done()
        asks = [r for r in got.data.get('reads') or [] if isinstance(r, dict)][:min(READS_PER_STEP, MAX_READS - len(reads))]
        if asks and not last:
            out = []
            for r in asks:
                reads.append(f"{r.get('tool')} {_one(r.get('q') or r.get('id') or r.get('name'), 60)}".strip())
                out.append(read(store, r, seen, counts)[:CHAT_CHARS if r.get('tool') == 'read_task' else READ_CHARS])
            said += f'\n\nWHAT YOU READ (turn {step + 1}):\n' + '\n\n'.join(out)
            continue
        told, now_held = bool(held_), []
        for d in (got.data.get('ideas') or [])[:MAX_IDEAS * 2]:
            x, why = verify(store, d, seen, counts, fams)
            if x:
                if _norm(x['title']) not in {_norm(o['title']) for o in ok}: ok.append(x)
            elif isinstance(d, dict) and d.get('title'): now_held.append(({'family': d.get('family'), 'title': _one(d.get('title'), 140)}, why))
        # ...an idea held before and answered again is the answer's: held once more, or passed
        held_ = [h for h in held_ if _norm(h[0]['title']) not in {_norm(o['title']) for o in ok} | {_norm(n[0]['title']) for n in now_held}] + now_held
        if now_held and not told and not last:
            said += (f'\n\nWHAT THE CHECK HELD (turn {step + 1}):\n' + '\n'.join(f"- \"{x['title']}\": {w}" for x, w in now_held)
                     + (f"\nWHAT IT KEPT: {'; '.join(repr(o['title']) for o in ok)}" if ok else ''))
            continue
        return done(ideas=ok[:MAX_IDEAS], dropped=held_)
    return done(ideas=ok[:MAX_IDEAS], dropped=held_)


# ── WHERE IT LANDS ────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def asked(action) -> str:
    """The prompt the look that raised this idea was sent - its instructions and the window it read, lenses and all - the line its chat on the
    Agent tab opens with (the owner, 2026-11-23: "anything that comes in on the Agent tab shows the input prompt that created it"; 2026-11-24:
    "shouldn't the input show the whole thing"); one raised before the window was kept shows the instructions alone; '' for any other line."""
    a = action or {}
    if a.get('type') != 'lookout': return ''
    from .redact import shown                   # ...shown, so without a password his mail or a task's title put in the window (walk 19)
    return shown(a['window'] if a.get('whole') else '\n\n'.join(x for x in (SYSTEM, a.get('window')) if x))


def key_of(x: dict) -> str:
    from .workstreams import slugify
    return KEY + slugify(x['title'])


def _evidence(store, x) -> list:
    "Each id it cites, said - an attachment with its message beside it (`link`), the one the page opens."
    q = {}
    for c in x.get('quotes') or []: q.setdefault(c['ref'], c['quote'])
    return [{'ref': r, 'label': ref_line(store, r), **({'quote': q[r]} if r in q else {}),
             **({'link': o} if (o := _owner_ref(store, r)) != r and o != 'msg0' else {})} for r in x['refs']]


def _about(store, refs) -> dict:
    """WHO AND WHICH THREAD AN IDEA IS ABOUT, off what it cites (the owner, 2026-11-25: "Draft a reply on the existing thread" with no word of
    whose thread or to whom): {'on': {mid, who}} of the newest message among its refs - an attachment's by its message - its sender, or for one
    of his own the people it went to. Kept apart from an idea's own `mid` (the mail it was raised ON, whose task its work joins). {} where it
    cites no message."""
    ms = [m for r in refs if (o := _owner_ref(store, r)).startswith('msg') and o != 'msg0' and (m := store.get_message(int(o[3:])))]
    if not ms: return {}
    m = max(ms, key=lambda m: str(m.get('SentAt') or ''))
    who = ', '.join(_to(m)[:2]) if (m.get('Direction') or 'in') == 'out' else (m.get('FromName') or m.get('FromEmail') or '')
    return {'on': {'mid': m['MessageId'], **({'who': _one(who, 80)} if who else {})}}


def team(j, aim: str, keeps=()) -> tuple:
    """(a goal's factory as kept, '') or (None, what it lacks): the outcome it optimizes for, how that is seen, what it never trades away, its first moves, its team
    and what it must reach. `aim` and `keeps` are the dreaming's own statements, word for word: designed again they shrank to one report of three, and a rule
    he never gave came in (the trial, 2027-01-01). One thing to make is an agent's task (the owner, 2027-01-01, of a lookup page: "great but more a single agent idea")."""
    j = j if isinstance(j, dict) else {}
    ts = [{'name': _one(t.get('name'), 60).replace(':', ' -'), 'does': _one(t.get('does'), 400).rstrip('.') + '.', 'model': 'light' if t.get('model') == 'light' else 'strong', 'uses': _one(t.get('uses'), 120)} for t in j.get('team') or [] if isinstance(t, dict) and t.get('name') and t.get('does')][:8]
    done, ls = _one(j.get('done'), 900), lambda k, n, c: [_one(x, c) for x in j.get(k) or [] if str(x or '').strip()][:n]
    cs, ms = [*keeps, *ls('constraints', 6, 240)], ls('moves', 6, 300)
    if not (aim and done and cs) or len(ms) < 2 or len(ts) < 2: return None, 'a factory has the outcome it works toward, how that is seen, its constraints, more than one move, and the team that makes and checks them'
    return {'aim': aim, 'done': done, 'constraints': cs, 'moves': ms, 'team': ts, 'needs': ls('needs', 8, 80)}, ''


def standing(store, slug: str) -> dict:
    "The task of the factory that works on this profile's ambition now, {} when none does: one stands until the owner closes it, and is never doubled."
    from . import memory
    of = {r['Subject'] for r in memory.goals(store) if (r['Workstream'] or '') == (slug or '')}
    return next((t for s in of for _, a in jobs(store, s) if a['job'].get('aim') and (t := store.get_task(a.get('tid') or 0)) and t['Status'] not in ('done', 'dropped')), {})


def _said(x: dict) -> dict:
    "What the card says of a checked idea: the title, the next step and the pitch apart, why - with the stake the code worked out."
    st, g = x.get('stake'), x.get('goal')
    return {'title': x['title'], 'suggest': f"{x['next_step']}\nPitch: \"{x['pitch']}\"", 'next_step': x['next_step'], 'pitch': x['pitch'],
            'why': (f"The goal it serves: {g['text']} You wrote: \"{g['quote']}\"\n" if g else '') + f"{x['evidence']} {x['why']}" + (f"\nWhat it comes to: {st.get('said') or st['line']}" if st else ''), **({'stake': st} if st else {}), **({'goal': g['subject'], 'job': x['job']} if g else {})}


def land(store, x: dict, window: str = '') -> tuple:
    """(what happened, the row): 'raised' a new idea row, 'updated' the one already on these subjects in this family when new evidence came
    (in place, never said twice), or 'repeat' with the earlier row when nothing is new or it was already put down. `window`: the run's whole prompt
    as sent - his goals as they stood, then the window - kept on the idea for its chat (asked)."""
    subs, was = subjects(store, x['refs']), None
    # ...a goal's next job rests on the same tasks as its last for weeks: said before only where it is the same job
    if (old := None if x.get('job') else same(store, x['family'], subs)) or (was := store._one('SELECT * FROM idea WHERE Key=?', (key_of(x),))):
        old = old or was | {'act': json.loads(was.get('ActionJson') or '{}') or {}}
        a, new = old['act'], [r for r in x['refs'] if r not in {e.get('ref') for e in old['act'].get('evidence') or []}]
        if old.get('Status') not in ('open', 'snoozed') or not new: return 'repeat', old
        ev = (a.get('evidence') or []) + [e for e in _evidence(store, x) if e['ref'] in new]
        # ...WHAT IT IS ABOUT STAYS WHAT IT WAS RAISED ON (his live app, 2026-12-07): the subjects grew with each update, so an idea on a
        # recurring failure that once cited a weekly report matched the next look's idea on that report alone - a different idea, landed
        # on the old row and shown weeks old. New evidence adds to an idea; it never widens what later ideas are matched against (same)
        own = a.get('subjects') or subjects(store, [e['ref'] for e in a.get('evidence') or [] if e.get('ref')]) or subs
        act = a | _said(x) | {'evidence': ev, 'subjects': own, 'window': window, 'whole': True} \
            | _about(store, [e['ref'] for e in ev])
        store._exec('UPDATE idea SET Text=?, ActionJson=?, LastSaid=? WHERE IdeaId=?', (x['title'], json.dumps(act), _ts(_now()), old['IdeaId']))
        store.audit('idea', old['IdeaId'], 'lookout_updated', 'advisor', 'agent', {'family': x['family'], 'new': new})
        return 'updated', store.get_idea(old['IdeaId'])
    # ...the pitch on a line of its own, apart from the next step (the owner, 2026-11-02)
    act = {'type': 'lookout', 'family': x['family'], 'whose': 'yours - nobody asked for it', **_said(x), 'evidence': _evidence(store, x), 'subjects': subs,
           'window': window, 'whole': True, **_about(store, x['refs'])}
    r = store.upsert_idea({'key': key_of(x), 'kind': x['family'], 'text': x['title'], 'sig': key_of(x), 'action': act}, _ts(_now()))
    store.audit('idea', r['IdeaId'], 'lookout_raised', 'advisor', 'agent', {'family': x['family'], 'refs': x['refs']})
    return 'raised', r


def brief(a: dict) -> str:
    """What Do it (Send to agent) adds to the agent's brief for one of these: the next step, the pitch, and what it rests on - each id with
    the words the Advisor read there - to read first. How the agent's turn ends is its own call."""
    job = a.get('job') or {}
    return ((f"\n\nThe next step it suggested: {a['next_step']}" if a.get('next_step') else '')
            + (f"\nThe outcome it works toward: {job['aim']}" if job.get('aim') else '') + (f"\nDone means: {job['done']}" if job else '') + (f"\nIt needs: {', '.join(job['needs'])}" if job.get('needs') else '')
            + (f"\nWhat it comes to, as the code worked it out: {a['stake']['line']}" if (a.get('stake') or {}).get('line') else '')
            + (f"\nThe one line for the owner's boss: {a['pitch']}" if a.get('pitch') else '')
            + ('\n\nWhat it rests on (read these first): ' + '; '.join(f"{e['ref']} - {e.get('label') or ''}" + (f" (\"{e['quote']}\")" if e.get('quote') else '')
                                                                  for e in a['evidence']) if a.get('evidence') else ''))


def _hold(store, held_: list):
    if not held_: return
    rows = [{'family': x.get('family'), 'title': x.get('title'), 'why': w, 'at': _ts(_now())} for x, w in held_]
    store.set_setting(HELD_KEY, json.dumps((rows + held(store))[:HELD_CAP]), 'advisor')


def _skipped(store, why: str, loud: bool):
    "A pass that did not run says why - at INFO from a scheduled look, and once per new reason from the clock's quarter-hour tick."
    try: was = (json.loads(store.get_setting(SKIP_KEY) or '{}') or {}).get('why')
    except ValueError: was = None
    if loud or was != why:
        (logger.info if loud else logger.debug)(f'lookout: skipped - {why}')
        store.set_setting(SKIP_KEY, json.dumps({'at': _ts(_now()), 'why': why}), 'advisor')


# ── LEADS: WHAT A TASK'S AGENT NOTICED, HANDED TO THE ADVISOR ───────────────────────────────────────────────────────────────────────────
def leads(store, fresh: bool = True) -> list:
    try: ls = json.loads(store.get_setting(LEADS_KEY) or '[]') or []
    except ValueError: ls = []
    return [l for l in ls if not (fresh and l.get('used'))]


def note_lead(store, tid: int, text: str, refs=()) -> dict:
    """A task's agent hands the Advisor something it noticed beyond its own task (agenttools note_lead). Kept for the next run to look
    into - a pointer, never evidence: the run reads what it points at before it may cite it."""
    text = _one(text, 400)
    if len(text) < 12: raise ValueError('say what you noticed in a sentence - what, where, and why it may matter')
    refs = [r for r in (str(x).strip().lower() for x in refs or []) if _ID.match(r)][:6]
    ls = leads(store, fresh=False)
    if any(_norm(l.get('text')) == _norm(text) for l in ls): return {'kept': True, 'already': True}
    store.set_setting(LEADS_KEY, json.dumps(([{'at': _ts(_now()), 'tid': tid, 'text': text, 'refs': refs}] + ls)[:LEADS_CAP]), 'advisor')
    return {'kept': True}


def _leads_block(store) -> str:
    ls = leads(store)
    return ("LEADS FROM THE OWNER'S TASK AGENTS - things they noticed beyond their own task; pointers only: read what one points at before "
            "you cite it:\n" + '\n'.join(f"- from task {l['tid']} ({l['at'][:10]}): {l['text']}" + (f" (points at {', '.join(r.replace('msg', 'message ').replace('task', 'task ') for r in l['refs'])})" if l.get('refs') else '')
                                         for l in ls[:10])) if ls else ''


def _used_leads(store):
    ls = leads(store, fresh=False)
    if any(not l.get('used') for l in ls): store.set_setting(LEADS_KEY, json.dumps([l | {'used': True} for l in ls]), 'advisor')


# ── THE RUN LINE: WHAT IT LOOKED AT, WHAT IT HELD AND WHY ───────────────────────────────────────────────────────────────────────────────
def runs(store) -> list:
    try: return json.loads(store.get_setting(RUNS_KEY) or '[]') or []
    except ValueError: return []


def run_line(r: dict, store=None) -> str:
    "One run in words - what the owner opens to see what the Advisor looked at and why it held what it held."
    said = (f"raised {len(r['raised'])}" if r.get('raised') else 'raised nothing') + (f", updated {len(r['updated'])}" if r.get('updated') else '')
    return (f"{r['at'][:16]}: looked closely at {', '.join(f'{area_name(store, a)} ({l})' for a, l in r.get('deep') or []) or 'nothing new'}"
            + (f"; read {len(r['reads'])} more ({'; '.join(r['reads'][:6])})" if r.get('reads') else '') + f" - {said}"
            + (f"; held {'; '.join(f'{h[0]!r}: {h[1]}' for h in r['held'][:5])}" if r.get('held') else '')
            + (f" - {tokens_line(t)}" if (t := r.get('tokens')) else ''))


def tokens_line(t: dict) -> str:
    "What a run used, in words: the provider's own count where it gave one, else the run's own estimate - and its ceiling."
    n, how = (t['real']['in'] + t['real']['out'], 'counted') if t.get('real') else (t.get('in', 0) + t.get('out', 0), 'about')
    return (f"{how} {n:,} tokens in {t.get('calls', 0)} call(s)" + (f", {t['real']['cached']:,} of them cached" if (t.get('real') or {}).get('cached') else '')
            + f" (ceiling {t.get('budget', RUN_TOKENS):,})")


def real_tokens(store, rids) -> dict | None:
    "The provider's own counts for a run's calls (its brainroute rows) - None when the brain gave none."
    if not rids: return None
    try: rs = store._rows(f"SELECT TokensIn, Cached, TokensOut FROM brainroute WHERE Id IN ({','.join('?' * len(rids))})", tuple(rids))
    except Exception: return None
    if not any(r.get('TokensIn') for r in rs): return None
    return {k: sum(int(r.get(c) or 0) for r in rs) for k, c in (('in', 'TokensIn'), ('cached', 'Cached'), ('out', 'TokensOut'))}


def quiet_line(store, rs: list) -> str:
    """The one line for looks that raised nothing, in his words: what they held and why where they held any - never "found nothing" over
    ideas the check held (the owner, 2026-12-14: "why are you saying you found nothing???") - and the parts of his work they looked at."""
    held_ = [h for x in rs for h in x.get('held') or []]
    looked_ = sorted({area_name(store, a) for x in rs for a, _ in x.get('deep') or []}, key=str.lower)
    at = f"I looked closely at {', '.join(looked_[:-1]) + ' and ' + looked_[-1] if len(looked_) > 1 else looked_[0]}." if looked_ else ''
    if not held_: return f"My last {len(rs)} looks for ideas about your job found nothing worth your time. {at}".strip()
    head = f"My last {len(rs)} looks for ideas about your job raised none: {len(held_)} idea{'s' if len(held_) > 1 else ''} held back"
    out = head + f' - "{held_[0][0]}": {held_[0][1]}.'
    for t, w in held_[1:]:
        if len(more := f'{out[:-1]}; "{t}": {w}.') > QUIET_CHARS - len(at) - 1: break
        out = more
    return f'{out} {at}'.strip() if len(out) + len(at) < QUIET_CHARS else out[:QUIET_CHARS]


def _record_run(store, r: dict):
    rs = ([r] + runs(store))[:RUNS_CAP]
    store.set_setting(RUNS_KEY, json.dumps(rs), 'advisor')
    _resay_quiet(store, rs)
    if r.get('raised') or r.get('updated'): store.set_setting(QUIET_KEY, '', 'advisor'); return
    # ...and THREE LOOKS WITH NOTHING RAISED, SAID ONCE (the design review, 2026-11-23): the owner reads silence as nothing looking - one line
    # says what the Advisor looked at and what it held, with the looks behind it, and is not said again until something is raised
    if len(rs) >= QUIET_RUNS and not any(x.get('raised') or x.get('updated') for x in rs[:QUIET_RUNS]) and not store.get_setting(QUIET_KEY):
        i = store.upsert_idea({'key': f'advisor:lookout-quiet:{r["at"][:10]}', 'kind': 'lookout_quiet', 'text': quiet_line(store, rs[:QUIET_RUNS]),
                               'sig': 'quiet', 'action': {'type': 'note', 'section': 'ideas', 'whose': 'nobody yet',
                                                          'why': '\n'.join(run_line(x, store) for x in rs[:QUIET_RUNS])}}, _ts(_now()))
        store.set_setting(QUIET_KEY, str(i['IdeaId']), 'advisor')


def _resay_quiet(store, rs: list):
    """The quiet line still on his rail, said again in place as quiet_line says it - the same row, its status as he left it: one said
    before as "found nothing" over ideas it had held, with raw lens ids, reads true (the owner, 2026-12-14: "Don't delete it from my rail")."""
    try: i = store.get_idea(int(store.get_setting(QUIET_KEY) or 0))
    except (TypeError, ValueError): return
    if not i or i.get('Kind') != 'lookout_quiet' or i.get('Status') not in ('open', 'snoozed'): return
    behind = [x for x in rs if str(x.get('at') or '') <= str(i.get('FirstSeen') or '')][:QUIET_RUNS]
    if len(behind) < QUIET_RUNS or (text := quiet_line(store, behind)) == i.get('Text'): return
    try: a = json.loads(i.get('ActionJson') or '{}') or {}
    except ValueError: a = {}
    store.set_idea_text(i['IdeaId'], text, a | {'why': '\n'.join(run_line(x, store) for x in behind)})


def brain(store):
    """The Advisor's brain, or None: no AI chosen at first run, or none connected - a pass never runs without one."""
    try:
        from .firstrun import unchosen
        if unchosen(store): return None
        from .llm import build_llm
        return build_llm(store, job='advisor')
    except Exception as e:
        logger.info(f'lookout: no brain - {e}'); return None


def tick(store, llm=None, force: bool = False, wait: bool = False) -> dict:
    """One pass when due (or `force`): {ran, raised: [idea ids], updated, held: [titles], calls}. At most CALLS model calls. Never raises.
    `wait`: the scheduled Advisor look's own call (assistant.job_ideas) - a pass already running is waited for, and it runs again later in
    the day when something new arrived (why_not's `look`). A skip says why: in the log, and on SKIP_KEY."""
    from . import factory, memory
    out = {'ran': False, 'raised': [], 'held': [], 'calls': 0}
    if not _BUSY.acquire(blocking=wait): return out
    try:
        # ...his own ask runs whatever the day's clock says, never past the day's ideas (full): a pass then would only pay to hold them
        if (why := why_not(store, look=wait) if not force else '' if memory.goals(store) else full(store)):
            _skipped(store, why, loud=wait); return out | {'skipped': why}
        if llm is None: llm = brain(store)
        if llm is None: return out
        n = [0]
        def counted(system, user, **kw):
            if n[0] >= CALLS: raise RuntimeError(f'the lookout pass is at most {CALLS} calls')
            n[0] += 1
            return llm(system, user, **kw)
        counted.takes_want = getattr(llm, 'takes_want', None)       # ask_json hands the schema to a brain that carries one
        mark, (user, seen, deep) = stamp(store), window(store, due_only=not force)
        # NOTHING NEW, NOTHING DUE: no mail since the last pass, no lead, and every area looked at since its own last news - no call, and
        # the day's pass is done (a new arrival runs the next look's, why_not) - but for a goal of his, built for on a quiet night too
        if not force and not (factory.on(store) and memory.goals(store)) and not deep and mark <= int(store.get_setting(STAMP_KEY) or 0) and not leads(store):
            store.set_setting(LAST_KEY, _ts(_now()), 'advisor')
            why = f'nothing new since the last pass and every part of the work was looked at within {REVISIT_DAYS} days of its own last news'
            _skipped(store, why, loud=True); return out | {'skipped': why}
        store.set_setting(TRIED_KEY, _ts(_now()), 'advisor')
        lenses, sys_ = [(a, lens_of(store, a)) for a in deep], prompt(store)
        try: got = investigate(store, counted, user, seen, sys_)
        except RuntimeError as e: logger.info(f'lookout: {e}'); got = {'ideas': [], 'dropped': [], 'reads': [], 'tokens': None}
        out |= {'ran': True, 'deep': deep}
        if got is None: return out | {'calls': n[0]}
        store.set_setting(LAST_KEY, _ts(_now()), 'advisor'); store.set_setting(STAMP_KEY, str(mark), 'advisor')
        record_looks(store, deep); _used_leads(store)
        # ...and a family under the 80% bar raises one a day (ideagrade.spent_today)
        from . import ideagrade
        quiet, once_, held_ = ideagrade.quiet_kinds(store), set(), list(got['dropped'])
        room, raised, updated, built = room_today(store), [], [], bool(factory.queued(store))
        for x in sorted(got['ideas'], key=lambda x: 'goal' not in x):          # ...the one that serves a goal of his is first, before the day's room is spent
            # ...A JOB TAKES NO ROOM FROM THE DAY'S IDEAS: one a run, and none while one still waits to start
            if (j := bool(x.get('job'))) and built: held_.append((x, 'a job already waits to start')); continue
            if not j and x['family'] in quiet and x['family'] in once_: held_.append((x, 'its kind raises one a day while under the bar')); continue
            if not j and len(raised) - built >= room: held_.append((x, full(store) or 'the day\'s ideas are raised')); continue
            what, r = land(store, x, f'{sys_}\n\n{user}')
            if what == 'repeat': held_.append((x, f"said before as \"{_one(r.get('Text'), 80)}\" - nothing new since")); continue
            (raised if what == 'raised' else updated).append(r['IdeaId'])
            if j: built = True
            else: once_.add(x['family'])
        _hold(store, held_)
        if raised:
            from .learning import _woke
            _woke(store)
        _record_run(store, {'at': _ts(_now()), 'deep': lenses, 'reads': got['reads'], 'proposed': len(got['ideas']) + len(got['dropped']),
                            'raised': [store.get_idea(i)['Text'] for i in raised], 'updated': [store.get_idea(i)['Text'] for i in updated],
                            'held': [(x.get('title'), w) for x, w in held_], 'tokens': got.get('tokens')})
        logger.info(f"lookout: read {', '.join(deep) or 'no area'} deep, {len(got['reads'])} reads - {len(raised)} raised, {len(updated)} updated, "
                    f"{len(held_)} held" + (f" - {tokens_line(got['tokens'])}" if got.get('tokens') else ''))
        return out | {'raised': raised, 'updated': updated, 'held': [x.get('title') for x, _ in held_], 'calls': n[0]}
    except Exception as e:
        logger.opt(exception=True).warning(f'lookout: the pass failed - {e}'); return out
    finally: _BUSY.release()


# ── NOW, WHEN THE OWNER ASKS ──────────────────────────────────────────────────────────────────────────────────────────────────────────
# "look for ideas for my job now" (the owner, 2026-11-03: the daily pass had never run, and they wanted a way to start one) - the
# Assistant's advisor.ideas. Every guard but the day's clock still holds: the rail full, the day's ideas raised, no AI, one pass at a time.
def start(store, said) -> tuple:
    """(started, the line said at once). Started, the pass runs on a thread of its own and `said(line)` is handed what it raised."""
    from .words import name
    from . import demo
    if demo.enabled(): return False, "Nothing started: the demo world runs no Factory passes - in your own Taskuary this starts one."
    from . import memory
    n, builds = len(waiting(store)), bool(memory.goals(store))       # ...a job for a goal needs no room
    if n >= MAX_OPEN and not builds:
        return False, (f"Nothing started: {n} ideas for your job already wait under Factory, and it keeps at most {MAX_OPEN} at once. "
                       "Answer one of them and ask again.")
    if (k := raised_today(store)) >= PER_DAY and not builds:
        return False, f"Nothing started: {k} ideas for your job were raised today, and it raises at most {PER_DAY} a day - the next pass is tomorrow."
    if _BUSY.locked(): return False, 'Nothing started: a pass for ideas for your job is already running - what it raises lands under Factory.'
    llm = brain(store)
    if llm is None: return False, f"Nothing started: no AI is connected. Connect one under {name('ai')} and ask again."
    def go():
        before = store.get_setting(LAST_KEY) or ''
        out = tick(store, llm, force=True)
        try: said(outcome(out, (store.get_setting(LAST_KEY) or '') != before))
        except Exception as e: logger.warning(f'lookout: the outcome was not said - {e}')
    threading.Thread(target=go, daemon=True, name='lookout-now').start()
    return True, 'Started a pass for ideas for your job - I will say here what it raised.'


def outcome(out: dict, answered: bool) -> str:
    "What a pass the owner asked for came to, in one line."
    if not out.get('ran'): return 'The pass for ideas for your job did not run - nothing raised.'
    if not answered: return 'The pass for ideas for your job got no answer from the AI - nothing raised. Ask again in a while.'
    k, h = len(out.get('raised') or []), len(out.get('held') or [])
    held_ = f", {h} held back - its evidence did not hold or it was said before" if h else ''
    if not k: return f"The pass for ideas for your job raised nothing{held_} - nothing cleared the bar today."
    return f"The pass for ideas for your job raised {k} idea{'s' if k > 1 else ''}{held_} - under Factory."
