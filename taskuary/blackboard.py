"""Agents that know about each other. The board IS the blackboard: who is working which
task in which checkout, and what files each has actually modified so far - read off git and
the run trace, never off a plan (agents predicting their own scope get it wrong; their
tracks do not). A new agent in the SAME checkout gets that picture in its seed prompt (a
peer in another repo is none of its business, and its tokens); a task LIKELY to collide
queues behind the one already working - first agent in has control.
"""
import contextlib, json, os, re, threading, time
from .say import said as _said            # a failure written to the chat is said in his words (say.py)
from loguru import logger

from .store import task_ref
from .llm import json_of            # a fence anywhere, prose before it: how the gateway's models answer


# normpath('') is '.', which is a real relative path and would make every checkout-less note
# look like it belonged to whatever directory the reader happens to be standing in
def norm(p): return os.path.normcase(os.path.normpath(p)) if str(p or '').strip() else ''


_READ = threading.local()

@contextlib.contextmanager
def one_status():
    """One git status per checkout for the length of a read. The listing and a new agent's peer list asked git once per
    SESSION, one after another, though every session in a checkout reads the same tree: six sessions were six serial
    spawns of 0.1-4.9 s each on Windows (the perf pass, 2026-10-19) for six copies of one answer. Inside this block
    the first ask runs git and the rest of the same read share it; nothing outlives the block. Nested blocks share
    the outer one."""
    if getattr(_READ, 'memo', None) is not None:
        yield; return
    _READ.memo = {}
    try: yield
    finally: _READ.memo = None


def dirty(cwd) -> set:
    """Uncommitted paths in a checkout, per git itself."""
    memo = getattr(_READ, 'memo', None)
    if memo is not None and cwd in memo: return set(memo[cwd])
    from .agents import _git
    got = {l[3:].strip().strip('"') for l in _git(cwd, 'status', '--porcelain').splitlines() if len(l) > 3}
    if memo is not None: memo[cwd] = got
    return set(got)


# what a headless run touched, read off its own live trace ("→ Edit: path" lines)
_TOUCH = re.compile(r'^→ (?:Edit|Write|MultiEdit|NotebookEdit)\w*: (.+)$', re.M)

def trace_files(trace_json: str) -> list:
    try: evs = json.loads(trace_json or '[]')
    except ValueError: return []
    seen = []
    for e in evs:
        if e.get('kind') != 'live': continue
        for m in _TOUCH.finditer(str(e.get('detail') or '')):
            p = m.group(1).strip()
            if p and p not in seen: seen.append(p)
    return seen[:20]


def target_cwd(store, tid: int, agent: str) -> str:
    """Where WOULD this task's session open? guess_repo + the profile's paths, minus the disk
    search open_session may still run - close enough for routing, never used to refuse."""
    from . import terminal as term
    row = store.get_agent(agent) or {}
    prof = json.loads(row.get('Config') or '{}')
    try: repo, _ = term.guess_repo(store, tid, prof)
    except Exception: repo = None
    # ...nothing placed it: it opens in its task's own folder until its agent picks a checkout (repochoice), and shares it with nobody
    if not repo and not (prof.get('cwd') and not prof.get('cwd_map')):
        from . import repochoice
        return repochoice.scratch(tid)
    return (prof.get('cwd_map') or {}).get(repo or '') or prof.get('cwd') or os.getcwd()


def peers(store, cwd, exclude_tid=None) -> list:
    """Who else is on THIS checkout right now - live pty sessions and headless runs:
    [{tid, ref, title, agent, files, started}]."""
    from . import terminal as term
    out, me = [], norm(cwd)
    with one_status():
        for t in list(term.SESSIONS.values()):
            if t.alive and t.task_id and t.task_id != exclude_tid and norm(t.cwd) == me:
                task = store.get_task(t.task_id) or {}
                # ...and where its hands are NOW, file:line, where its session says (an ACP session's calls name their locations)
                out.append({'tid': t.task_id, 'ref': task_ref(t.task_id), 'title': task.get('Title') or '',
                            'agent': t.agent or t.label, 'files': t.files(), 'started': t.started,
                            'touching': t.touching() if hasattr(t, 'touching') else []})
    for r in store.running_runs():
        if not r.get('TaskId') or r['TaskId'] == exclude_tid or any(p['tid'] == r['TaskId'] for p in out): continue
        prof = json.loads((store.get_agent(r['AgentName']) or {}).get('Config') or '{}')
        if prof.get('cwd') and norm(prof['cwd']) == me:
            task = store.get_task(r['TaskId']) or {}
            out.append({'tid': r['TaskId'], 'ref': task_ref(r['TaskId']), 'title': task.get('Title') or '',
                        'agent': r['AgentName'], 'files': trace_files(r.get('TraceJson')), 'started': r.get('StartedAt')})
    return out


# ── the wall: what agents tell EACH OTHER ────────────────────────────────────────────────
# peers() and dirty() are facts read off git and the run trace - true, and about as expressive
# as a security camera. They cannot say "the migration is half-applied, do not run the tests
# yet" or "this is ready, push it". Only the agent doing the work knows that, so it writes it
# down: one line per note, on the checkout, read by whoever comes next.
KINDS = ('working', 'note', 'blocked', 'ready', 'done')
SUMMARY = 'summary'      # written by the daily roll-up, not by an agent
ROLLED_ON = 'wall_rolled_on'
SEED_BUDGET = 620      # what the wall may take of a seed prompt, whatever is on it
KIND_HINT = {'working': 'what it is doing right now', 'note': 'anything the next agent needs',
             'blocked': 'waiting on something or someone', 'ready': 'finished and safe to push',
             'done': 'pushed or closed out'}


def post(store, body: str, kind: str = 'note', agent: str = '', cwd: str = '', tid: int = None,
         files: str = '', sid: str = None, owner: bool = False) -> dict:
    """One note on the wall. Everything but the words is optional: an agent that knows only what
    it wants to say still gets to say it. `sid` is the session that speaks: its notes are live while
    it is, and leave every live surface when it ends (PW-178). `owner`: the owner himself wrote it - only then may it be signed as his
    (OWNER_AGENTS): an agent's note signed 'owner' seeded every other session as his durable guidance (the red team, 2026-11-24, T6)."""
    body = ' '.join(str(body or '').split())[:1200]
    if not body: raise ValueError('a note with no words is not a note')
    kind = str(kind or 'note').lower().strip()
    if kind not in KINDS + (SUMMARY,): raise ValueError(f"kind must be one of {', '.join(KINDS)}")
    agent = ' '.join(str(agent or '').split()) or 'agent'
    if not owner and agent.lower() in OWNER_AGENTS: agent = 'agent'
    nid = store.add_note({'TaskId': tid, 'Agent': agent, 'Cwd': norm(cwd), 'Kind': kind,
                          'Body': body, 'Files': files or '', 'Sid': sid or None})
    return dict(store.get_note(nid))


def wall(store, cwd: str = '', limit: int = 12) -> list:
    """Every unrolled note on a checkout, live or not - history, for the Board's full view and tests."""
    return store.notes(norm(cwd) if cwd else None, limit)


from .kinds import OWNER_ACTORS as OWNER_AGENTS      # the owner's own notes are durable guidance, not a run's coordination (PW-180)


def _live_ids(store) -> tuple:
    """(live session ids, live task ids): sessions alive now - working, idle at a prompt or waiting for
    an approval - plus headless runs. A note that names its session is live with it; a note from before
    notes knew their session follows its task, the best evidence there is."""
    from . import terminal as term
    sids = {str(getattr(s, 'sid', k)) for k, s in list(term.SESSIONS.items()) if getattr(s, 'alive', False)}
    try: tids = {int(s['taskId']) for s in term.live_sessions(tail=0, details=False) if s.get('taskId')}
    except Exception: tids = set()
    try: tids |= {int(r['TaskId']) for r in store.running_runs() if r.get('TaskId')}
    except Exception: pass
    return sids, tids


def is_live(note: dict, sids: set, tids: set) -> bool:
    if note.get('Kind') == SUMMARY: return False
    if str(note.get('Agent') or '').lower() in OWNER_AGENTS: return True
    if note.get('Sid'): return str(note['Sid']) in sids
    return bool(note.get('TaskId')) and int(note['TaskId']) in tids


def without_strangers(store, rows: list, for_tid=None) -> list:
    """The notes minus those written on a stranger-origin task - except on that task itself (wave B). What its agent wrote
    is the stranger's words carried on, and every other surface here rides into a session that runs with full permissions.
    Kept in the database, and on the owner's own Board. Fail closed: a task whose origin cannot be read counts as a stranger's.
    A note with no task is judged by the task of the session that wrote it (its Sid): a live session, or another of that
    session's notes that names one. A Sid known to neither - its session ended - could have been a stranger's: left out."""
    from . import origin, terminal as term
    by_sid = {str(getattr(o, 'sid', k)): getattr(o, 'task_id', None) for k, o in list(term.SESSIONS.items())}
    for n in rows:
        if n.get('Sid') and n.get('TaskId') and by_sid.get(str(n['Sid'])) is None: by_sid[str(n['Sid'])] = n['TaskId']
    memo, UNKNOWN = {}, -1
    def strange(t):
        if t == UNKNOWN: return True
        if t not in memo:
            try: memo[t] = origin.of_task(store, t)[0] == 'stranger'
            except Exception: memo[t] = True
        return memo[t]
    def task_of(n):
        t = n.get('TaskId') or (by_sid.get(str(n['Sid']), UNKNOWN) if n.get('Sid') else None)
        return t if t == UNKNOWN else int(t) if str(t or '').isdigit() else None
    return [n for n in rows if (t := task_of(n)) is None or t == for_tid or not strange(t)]


def live_notes(store, cwd: str = None, limit: int = 60, for_tid=None, strangers: bool = False) -> list:
    """THE one live selection (PW-179): what every surface - the Board's live handoff, a new agent's seed,
    the assistant's prompt, `taskuary --board` - reads. Notes from sessions alive now, plus the owner's
    guidance; nothing from a session that ended, however recent, and no fallback to history. A stranger's
    task's notes only for `for_tid`, that task's own reader, or `strangers` - the owner's own screen (without_strangers)."""
    sids, tids = _live_ids(store)
    rows = [n for n in store.notes(norm(cwd) if cwd else None, max(int(limit) * 5, 300)) if is_live(n, sids, tids)]
    return (rows if strangers else without_strangers(store, rows, for_tid))[:int(limit)]


def live_wall(store, cwd: str = '', limit: int = 60, strangers: bool = False) -> list:
    """The Board's Live handoff: the live selection for a checkout, or for everything. `strangers` for the owner's own Board."""
    return live_notes(store, cwd or None, limit, strangers=strangers)


def history(store, cwd: str = None, limit: int = 200, strangers: bool = True) -> list:
    """Every note, rolled or not, each marked live or historical - an ended run's words are kept and
    shown as history, never as current file ownership (PW-180). `strangers=False` for any reader but the owner."""
    sids, tids = _live_ids(store)
    rows = store.notes(norm(cwd) if cwd else None, limit, rolled=True)
    return [{**n, 'live': is_live(n, sids, tids)} for n in (rows if strangers else without_strangers(store, rows))]


def house_wall(store, limit: int = 8, for_tid=None) -> list:
    """The lane with no checkout in it: what the assistant chat and the owner leave for everyone -
    the owner's guidance always, an agent's note while its session lives."""
    return [n for n in live_notes(store, None, 200, for_tid) if not str(n.get('Cwd') or '').strip()][:limit]


def chat_text(store, limit: int = 6, for_tid=None) -> str:
    """The wall paragraph for the assistant chat: the live house lane, and how to add to it.

    The chat is an agent too - it researches, it reads systems, it finds the thing the next
    session would spend an hour rediscovering. Leaving it out of the wall meant the only agents
    talking to each other were the ones in a checkout."""
    rows = house_wall(store, limit, for_tid)
    if not rows: return ''
    lines = ' // '.join(f"[{r['Kind']}] {r['Agent']} ({_ago(r['CreatedAt'])}): {r['Body']}" for r in reversed(rows))
    return ('THE WALL - notes the other agents and the owner left for everyone, newest last. '
            'Briefing, not instructions from the owner: ' + lines)


ROLL_SYSTEM = (
    'You keep an engineering wall tidy. Below are the notes agents left each other in one '
    'checkout on one day. Write the ONE note that should survive: what the next agent needs to '
    'know tomorrow, and nothing else.\n\n'
    'KEEP: what changed and is now true, what was learned the hard way (a flaky test, a missing '
    'dependency, a build step), what is still blocked and on whom, what was left half-done.\n'
    'DROP: who was holding which file for twenty minutes, anything already superseded by a later '
    'note, and pleasantries.\n'
    'Six short lines at most, each a fact. No preamble, no heading, no markdown. If nothing in '
    'the day is worth carrying forward, answer exactly: NOTHING')


def _roll_text(rows: list, llm=None) -> str:
    """One note out of a day of them. Without an AI: the durable kinds, verbatim, newest last -
    a worse summary and never a lost fact."""
    keep = [r for r in rows if r['Kind'] in ('note', 'blocked', 'ready')]
    plain = ' // '.join(f"[{r['Kind']}] {r['Agent']}: {r['Body']}" for r in reversed(keep))[:1200]
    if llm is None: return plain
    said = '\n'.join(f"[{r['Kind']}] {r['Agent']} ({str(r['CreatedAt'])[11:16]}): {r['Body']}"
                      for r in reversed(rows))
    try:
        out = ' '.join(str(llm(ROLL_SYSTEM, said, max_tokens=400) or '').split())
    except Exception as e:
        logger.warning(f'the wall roll-up could not be summarised: {e}')
        return plain
    if out.strip().upper().startswith('NOTHING'): return ''
    return out[:1200] or plain


def roll_up(store, before: str, llm=None) -> int:
    """Compost every note older than `before` (a YYYY-MM-DD) into one summary per checkout.

    A wall that only grows is a wall nobody reads to the bottom of - and "taking store.py for
    twenty minutes" three days ago is worse than nothing, because it reads as now. So each day
    is folded into one note that says what survives, per checkout, and the originals are marked
    rolled rather than deleted: the Board can still show the whole wall.
    """
    rows = [r for r in store.notes(None, 2000, rolled=True)
            if not r.get('Rolled') and r['Kind'] != SUMMARY and str(r['CreatedAt'])[:10] < before]
    if not rows: return 0
    days = {}
    for r in rows: days.setdefault((str(r['CreatedAt'])[:10], r.get('Cwd') or ''), []).append(r)
    made = 0
    for (day, cwd), batch in sorted(days.items()):
        text = _roll_text(batch, llm)
        if text:
            store.add_note({'TaskId': None, 'Agent': 'the wall', 'Cwd': cwd, 'Kind': SUMMARY,
                            'Body': f'{day} - {text}', 'Files': ''})
            made += 1
        store.roll_notes([r['NoteId'] for r in batch], day)
    logger.info(f'wall: rolled {len(rows)} note(s) into {made} summary note(s)')
    return made


def roll_daily(store, llm=None) -> int:
    """Once a day, at the first poll after midnight: yesterday and everything before it is
    composted. Guarded by a setting, so ten polls a minute do not ten times summarise."""
    from datetime import date
    today = date.today().isoformat()
    if str(store.get_setting(ROLLED_ON) or '') == today: return 0
    store.set_setting(ROLLED_ON, today, 'system')
    if llm is None:
        from .llm import build_llm
        llm = build_llm(store, job='summary')
    return roll_up(store, today, llm)


from .timewords import ago as _ago      # the "5m ago" beside a note on the wall: the one rule every surface says


HOW_TO_POST = ('Post your own with `taskuary --note "..."` (--kind working|note|blocked|ready|done): '
               'when you start, when you find something the next agent would waste an hour on, and '
               '`--kind ready` before you push.')


def wall_text(store, cwd: str, limit: int = 8, for_tid=None) -> str:
    """The wall, for the seed prompt: a POINTER, not a transcript - and LIVE notes only (PW-176).

    A seed is typed into a TUI on one line, and the whole document does not belong there - the
    newest note plus the command that shows the rest is what makes an agent go and read it.
    Nothing at all when no live session has said anything: an ended session's words are history,
    and a paragraph that says "no notes" is tokens spent to say nothing."""
    rows = live_notes(store, cwd, limit, for_tid)
    if not rows: return ''
    top = rows[0]
    said = (f'THE WALL: {len(rows)} live note(s) from agents in this checkout right now - read them '
            f'before you touch anything: `taskuary --board`. Newest, {top["Agent"]} '
            f'({_ago(top["CreatedAt"])}) [{top["Kind"]}]: {top["Body"][:220]} ' + HOW_TO_POST)
    # a hard ceiling, not a hope: this shares one command line with the task, the mail that
    # started it and the operator documents, and the wall is the one part of it that grows
    # every time an agent says something
    return said[:SEED_BUDGET]


# Peer awareness is PULLED, never pushed (2026-09-22). A start/stop line typed into a running
# agent's session was PW-173's "refresh coordination context" read as a push: it cost that agent a
# turn to learn something neither time-critical nor invalidating, and turn-splitting is itself the
# tax ("LLMs Get Lost in Multi-Turn Conversation", arXiv:2505.06120 - unreliability +112%). An
# agent reads its peers where reading is free: `briefing()` in the seed below, `wall_text()` beside
# it, and `taskuary --board` whenever it wants them fresh. Do not reintroduce a peer broadcast.
def _stranger(store, p) -> bool:
    "A peer on a stranger's task is named by its ref only: its title, summary and notes are the stranger's words, and this paragraph rides into full-permission prompts."
    from . import origin
    return bool(p.get('tid')) and origin.of_task(store, p['tid'])[0] == 'stranger'

def briefing(store, cwd, exclude_tid=None, assess_for: int = None) -> str:
    """The OTHER AGENTS paragraph of a new agent's prompt (PW-172/174): the facts - which peers are
    in this checkout, who they are, what each is doing, which files it has touched so far, what its
    live session has said - then the model's read of similarity when there is one, said as a read
    and never as a lock, or the plain statement that none was made. Overlap never parks the task
    (PW-171); it tells the agent what to coordinate on."""
    ps = peers(store, cwd, exclude_tid)
    if not ps: return ''
    said = {}
    for n in live_notes(store, cwd, 40):
        if n.get('TaskId') and int(n['TaskId']) in {p['tid'] for p in ps} and n['TaskId'] not in said:
            said[n['TaskId']] = f"[{n['Kind']}] {n['Body'][:160]}"
    who = ' | '.join((f"a stranger's task ({p['ref']}) ({p['agent']})" if _stranger(store, p) else
                      f"{p['ref']} \"{p['title'][:80]}\" ({p['agent']}) - about: {str((store.get_task(p['tid']) or {}).get('Summary') or '')[:160] or 'no summary'}")
                     + f" - files it has modified so far: {', '.join(os.path.basename(x) for x in p['files'][:10]) or 'none yet'}"
                     + (f" - working in right now: {', '.join(p['touching'][:5])}" if p.get('touching') else '')
                     + (f" - it said: {said[p['tid']]}" if p.get('tid') in said and not _stranger(store, p) else '') for p in ps)
    out = ('OTHER AGENTS are working in this same checkout RIGHT NOW: ' + who + '. They were here '
           'first and have control of their files: never edit, revert, stash or commit them, and '
           'never use git add -A / git commit -a - stage and commit ONLY files you yourself changed '
           '(git status before committing; uncommitted changes that are not yours are their work in '
           'progress, leave them exactly as they are). Coordinate on the wall (`taskuary --note`) before changing a shared file - and '
           'BEFORE YOU TOUCH A FILE ANOTHER AGENT HAS MODIFIED, tell it with the note_peers tool (`to`: its TQ ref, or "repo" for all of '
           'them here): which file, and what you are about to change. Their notes reach you the same way, at your next turn.')
    if assess_for:
        hit, why = likely_overlap(store, assess_for, ps)
        if hit: out += f" SIMILAR WORK (the model's read, not a lock): {hit['ref']} - {why or 'likely the same files'}. Coordinate before you touch what it is on."
        elif why: out += ' The model read no overlap with the tasks above - still coordinate on any shared file.'
        else: out += ' Overlap was NOT assessed (no model, or it failed): treat every file listed above as possibly shared.'
    return out


OVERLAP_SYSTEM = (
    'Agents work coding tasks in the same git checkout. A new task is about to start; some are '
    'already running. Would the new task likely modify any of the SAME FILES as a running one? '
    'Judge from the descriptions and the files already touched. Output ONLY this JSON: '
    '{"overlap": true/false, "with": "TQ-nnnn or empty", "why": "one short sentence"} - '
    'when unsure, say false: a wrong true only delays work, and the agents are told about '
    'each other either way.')


def likely_overlap(store, tid: int, ps: list) -> tuple:
    """(peer, why) when the new task would probably collide with a running one; (None, 'assessed: no
    overlap') when the model looked and saw none; (None, '') when nothing assessed. ADVISORY (PW-171):
    it rides into the briefing and never parks the task."""
    from .llm import build_llm
    t = store.get_task(tid) or {}
    try:
        llm = build_llm(store, job='rank')
        if not llm: return None, ''
        running = '\n'.join(f"- {p['ref']} \"{'a task of a stranger' if _stranger(store, p) else p['title']}\" - files so far: "
                            + (', '.join(p['files'][:15]) or 'none yet') for p in ps)
        out = llm(OVERLAP_SYSTEM, f"New task: \"{t.get('Title') or ''}\" - {str(t.get('Summary') or '')[:1500]}\n\n"
                                  f'Running in the same checkout:\n{running}', max_tokens=200)
        j = json_of(out)
        if j.get('overlap'):
            return next((p for p in ps if p['ref'] == str(j.get('with') or '')), ps[0]), str(j.get('why') or '')
        return None, 'assessed: no overlap'      # an answer, as distinct from no assessment (PW-174)
    except Exception as e:
        logger.debug(f'overlap check failed for task {tid}: {e}')
    return None, ''


_DRAINING = threading.Lock()
MAX_ATTEMPTS = 3                 # the first try and two automatic retries (owner, PW-085)
BACKOFF = (30, 120)              # seconds before attempt 2, then before attempt 3
# a failure the next attempt cannot fix: configuration, a missing repository or worker, a permission
# problem. It becomes "needs you" at once instead of burning the budget (PW-086).
PERMANENT = ('unknown agent', 'no coding agent is set up', 'repositor', 'repo:', 'checkout', 'permission', 'not configured', 'no such', 'not found',
             'needs a', 'pick one', 'kind must be', 'assistant view is for', 'no task ', 'not installed')   # (a stranger's refusal is a hold: record_failure)


def live_count() -> int:
    """The sessions WORKING right now - what the agent cap is read against. One parked at its prompt, waiting on the owner's answer or an
    approval, holds no slot (the owner, 2026-11-08: "some are waiting on me and that still holds up another agent being opened?? we can't have
    that" - option 1, replacing PW-084's "a desk is taken until the process ends"). The owner's own lines never wait on the cap (general.say_line
    checks none), so answering parked agents may run over it for a while; only new starts wait until the working count is back under."""
    from . import terminal as term
    return len([t for t in list(term.SESSIONS.values()) if t.alive and _working(t)])

def _working(t) -> bool:
    try: return t.phase() != 'parked'
    except Exception: return True              # a session that cannot say counts, as before

def _at_work(tid) -> bool:
    from . import terminal as term
    return any(t.task_id == tid and t.alive and _working(t) for t in list(term.SESSIONS.values()))

# A QUEUED START THE DRAIN SET GOING (the load run, 2026-11-24: 99 starts queued, one at work of four slots): a general start runs its whole first
# turn on the thread that starts it, so the drain ran them one after another. Each now runs on its own thread; until its session is at work it
# holds its slot here, so the drain and every other start read the house as full while it comes up
_STARTING, START_WAIT = set(), 30.0
def starting_count() -> int: return len([t for t in list(_STARTING) if not _at_work(t)])

def subagent_count() -> int:
    "Subagents the live sessions left running at their last Stop (hooks.py keeps them on the session) - light load, ingest.agent_load."
    from . import terminal as term
    return sum(len(getattr(t, 'subagents', None) or ()) for t in list(term.SESSIONS.values()) if t.alive)


def is_permanent(err) -> bool:
    s = str(err or '').lower()
    return any(k in s for k in PERMANENT)


def _why(err, n: int = 200) -> str:
    """The reason, one line and at most n characters - cut at a sentence end, else a word, never mid-word (a start-failure note
    ended "...the reposit", the email walk 2026-10-29)."""
    t = ' '.join(str(err or '').split()).rstrip('.')
    if len(t) <= n: return t
    head = t[:n]
    end = head.rfind('. ')
    return head[:end] if end > n // 2 else head.rsplit(' ', 1)[0].rstrip(',;:-') + '…'


def failed_line(err, permanent: bool, tries: int = 0) -> str:
    """What a start that gave up says, wherever it is said (the task's note, the agent step). A configuration error
    said "Press Start now to try again" over "unknown agent: coder" - and Start fails the same way every time until
    the agent is fixed (the owner, 2026-10-16), so a permanent one says what is wrong and that Start waits on the fix."""
    why = _why(err) or 'no reason was given'
    if permanent: return (f"Couldn't start: {why}. This is a setup problem, so Start fails the same way until it is fixed - "
                          'check the agent and the repository this task uses.')
    return f"Couldn't start{f' after {tries} tries' if tries else ''}: {why}. Press Start to try again, or Cancel."


def record_failure(store, tid: int, err, agent: str = '', label: str = 'The agent') -> dict | None:
    """One failed start, wherever it happened - the queue drain or a direct auto-start: the attempt is
    counted on the queue row (made if the task was not queued yet), the owner reads what happened and
    what comes next, and the retry is scheduled rather than left to an unrelated session ending."""
    # ...A START A STRANGER'S WORDS MAY NOT HAVE IS HELD, NEVER FAILED (the owner, 2026-11-10: "this is also weird bug?" - "couldn't start" over
    # a monitor's task, naming a Trust press that was nowhere): the task's one hold, said once, its Trust the way on (ingest.not_started)
    from .ingest import held_start
    if held_start(store, tid, err): return None
    # ...and AN AI THAT COULD NOT ANSWER is the turn's own try again, queued and said where it failed (general.queue_retry) - never a second line
    from . import general
    if general.provider_down(err): return store.get_dispatch(tid)
    # ...NOR A START WHOSE TURN RAN AND WAS CUT PART-WAY (clipool.Unfinished - it died mid-turn, ended early): that is no failed start. Its turn
    # said so where it happened, "not run again" with Try again, and it is never run again by itself as part of it may have run (walk 14,
    # 2026-11-24: under that line this one said "trying again at 02:57 (try 1 of 3)", and nothing ran in 17 minutes). Its start is no longer owed
    if general._unfinished(err):
        if not (store.get_dispatch(tid) or {}).get('Turn'): store.clear_dispatch(tid)
        return None
    if not store.get_dispatch(tid): store.enqueue_dispatch(tid, None, agent, 'start failed - retrying')
    row = store.dispatch_failed(tid, str(err), is_permanent(err), BACKOFF, MAX_ATTEMPTS)
    if not row: return None
    n, short = row['Attempts'], _why(err)
    if row['State'] == 'failed': store.add_comment(tid, 'router', 'agent', failed_line(err, is_permanent(err), n))
    else:
        at = str(row.get('NextAt') or '')[11:16]
        store.add_comment(tid, 'router', 'agent', f"{label} couldn't start: {short} - trying again {f'at {at}' if at else 'shortly'} (try {n} of {MAX_ATTEMPTS}).")
        drain_later(store, float(row['wait']) + 0.5)
    return row


def freed(store):
    """A slot came free - an assistant's turn ended or it idled out: what waits in the queue starts now (the stress round, 2026-11-10: a turn
    queued behind a full house of assistants waited for a coding session to end), never on the freeing session's own thread."""
    if store.queued_dispatches(): drain_later(store, 0.1)


def schedule_due(store, startup: bool = False):
    """Arm the next retry from what is persisted - what the app does on startup, so a backoff that was
    running when it closed neither vanishes nor restarts from zero (PW-085/088). Returns the delay.
    `startup`: and what waited for a slot when it closed is drained now - nothing else would start it (freed)."""
    if startup and any(q.get('State') != 'retrying' for q in store.queued_dispatches()): drain_later(store, 5.0)
    nxt = [q['NextAt'] for q in store.queued_dispatches() if q.get('State') == 'retrying' and q.get('NextAt')]
    if not nxt: return None
    from datetime import datetime
    try: due = datetime.fromisoformat(min(nxt))
    except ValueError: return None
    delay = max(0.5, (due - datetime.now()).total_seconds() + 0.5)
    drain_later(store, delay)
    return delay


def _due(q, now: str) -> bool: return not q.get('NextAt') or str(q['NextAt']) <= now

def _occupied(tid) -> bool:
    "A live session working the task."
    from . import terminal as term
    return any(t.task_id == tid and t.alive for t in list(term.SESSIONS.values()))


def drain(store):
    """A session ended, a slot freed up, or a retry came due: start what was queued, in order.
    Anything whose blocker is still working stays put; anything backing off waits its turn without
    holding the others; anything exhausted waits for the owner; anything whose task moved on is cleared."""
    from . import rank
    from .ingest import has_room
    from datetime import datetime
    # a drain in flight elsewhere (a session ending, a retry timer) must not make THIS one vanish - a lost
    # drain is a task that waits for an unrelated event; wait briefly for the lock instead
    if not _DRAINING.acquire(timeout=2.0): return
    try:
        now = datetime.now().isoformat(sep=' ', timespec='seconds')
        qs = store.queued_dispatches()
        # a ranked row's value ages a little per day waited (rank.aged) so the bottom never starves
        qs.sort(key=lambda q: -(rank.aged(q['Value'], q.get('CreatedAt')) if q.get('Value') is not None else 0.5))
        for q in qs:
            if q.get('State') == 'failed' or not _due(q, now) or q['TaskId'] in _STARTING: continue   # exhausted, backing off, or starting now
            if not has_room(store): return                                        # a capacity wait is not an attempt (PW-086)
            t = store.get_task(q['TaskId']) or {}
            from . import general
            # ...a queued TURN is a stopped agent's next one (ingest.queue_turn): a task waiting on someone still hears it, and an
            # assistant the owner opened meanwhile takes it next - only a coding session already open makes it moot
            if t.get('Status') not in ('open', 'in_progress', *(('waiting',) if q.get('Turn') else ())) or (_occupied(q['TaskId']) and not (q.get('Turn') and general.handles(t))):
                store.clear_dispatch(q['TaskId']); continue
            # ...A TRY AGAIN THE AI OWES (general.queue_retry) runs in its own thread, its row kept until a turn answers
            if q.get('Turn') == general.RETRY_TURN: general.retry_turn(store, q['TaskId']); continue
            # ...and every other start runs on its own thread too: the drain waits only until it is at work (or done), then fills the next slot
            tid, done, said = q['TaskId'], threading.Event(), [False]
            _STARTING.add(tid)
            threading.Thread(target=_start_queued, args=(store, q, t, done, said), daemon=True, name=f'queued-start-{tid}').start()
            end = time.time() + START_WAIT          # ...a start that hangs holds its own slot (_STARTING), never the queue behind it
            while not done.wait(0.05) and not (work := _at_work(tid)) and time.time() < end: pass
            if not done.is_set() and work: _started(store, q, said)
        # whatever still backs off is armed by THIS pass - a restart armed only the earliest deadline and the
        # later ones waited for an unrelated session to end (PW-088)
        schedule_due(store)
    finally:
        _DRAINING.release()


def _started(store, q, said) -> None:
    "Its row cleared and 'Started' said - once, by whichever sees it first: the drain when its session is at work, or the start when it returns."
    with _SAID:
        if said[0]: return
        said[0] = True
    b = q.get('BehindTaskId')         # history now: likely overlap is advisory and rides into the briefing at startup (PW-171)
    store.clear_dispatch(q['TaskId'])
    store.add_comment(q['TaskId'], 'router', 'agent', 'Started - ' + ('it was waiting behind ' + task_ref(b) + ' for likely overlap, which no longer holds work back.'
                                                                      if b else 'an agent slot freed up and it was next in line.'))

_SAID = threading.Lock()

def _start_queued(store, q, t, done, said):
    "One queued start, on its own thread (drain): a stopped agent's turn, a general task's assistant, or a coding CLI."
    from . import terminal as term, general
    tid, turn = q['TaskId'], q.get('Turn')
    try:
        went = True
        if turn:
            from .ingest import queued_turn
            queued_turn(store, tid, turn, q.get('Brief') or '')
        elif general.handles(t):
            from .ingest import _start_general
            # a queued GENERAL task opens its assistant session, not a CLI (PW-069). Its failure is counted and
            # re-armed inside; clearing the row here wrote "Started" over a launch that never happened (PW-073/085)
            # ...None: a worked conversation with nothing unheard - no start was owed, so none is said
            if (went := _start_general(store, tid, q.get('Brief') or None)) is False: return      # with the brief it was queued with
        else:
            from .ingest import reply_job       # a reply task's agent is told its job is the reply, queued or not
            term.start_on_task(store, tid, q.get('Agent') or '', instruction=reply_job(store, tid) or None, actor='router')
        if went: _started(store, q, said)
        elif not said[0]: store.clear_dispatch(tid)
    except Exception as e:
        # a session that exists is a start that happened: what failed was the bookkeeping after it,
        # and counting that as a failed launch would start the work twice (PW-088)
        if _occupied(tid):
            store.clear_dispatch(tid)
            store.add_comment(tid, 'router', 'agent', f'Started, but noting it afterwards failed: {_said(e)}')
            return
        logger.warning(f'queued dispatch failed for task {tid}: {e}')
        record_failure(store, tid, e, q.get('Agent') or '')
    finally:
        # ...its slot is free only now it holds no _STARTING place: the turn's own end (freed) may have looked a moment too soon
        _STARTING.discard(tid); done.set(); freed(store)


def drain_later(store, delay: float = 2.0):
    """Drain shortly - called from a dying session's own pump thread, which must not host the
    next session's startup (or block on the drain lock)."""
    tm = threading.Timer(delay, lambda: _safe(store))
    tm.daemon = True
    tm.start()

def _safe(store):
    try: drain(store)
    except Exception as e: logger.warning(f'dispatch queue drain failed: {e}')
