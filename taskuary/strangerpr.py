"""A STRANGER'S PULL REQUEST IS READ BEFORE HIS TRUST (the owner, 2026-12-05: "I don't want to have to hit trust sender. i want it to tell me if
there is something risky in the PR? how else would i know if i should trust it..." - his written choice: the agent reviews it read-only on
arrival, and any real work still waits for his press).

Where the start of a task's agent is refused for a stranger's hold (ingest.held_start) and what the hold keeps is a pull request, the task's AI
reads it WITH NO HANDS: the pull request's words, GitHub's CI verdict and its diff - fetched here, in plain code - are its material, fenced as
someone else's words, on the floor triage already reads these same items on (llm.make_cli_llm's run with every tool off; an AI card's plain
call), and only on an AI whose floor takes every tool away (clis.TOOLLESS): no shell, no files, no browser, no connector, nothing it can call.
Its answer is filed on the task; the hold stands, Trust stays the way on, and his Trust starts the agent with its full hands as before - in a
run of its own (general.new_run), so the review is never a conversation the working agent resumes."""
import json, re, threading
from loguru import logger
from . import turnend

ASK = 'Is there anything risky in this pull request? Tell me what to check before I trust its author.'      # his ask, in his words' shape
HANDS = 'Words only: this run has no tools - no shell, no files, no network. What you have is below.'
REVIEWED = 'The read-only review before Trust ends here; the agent works in a conversation of its own.'
NO_REVIEW = "No safety review: {cli} cannot be run with every tool off, so it is not handed a stranger's code."
JOB = 'coding'                       # a person's pull request is a coding task whoever opened it (triage.md) - its AI is the coding one
KEY = 'stranger_review:{}'           # the held pull requests (message ids) a review was filed for - once per what is held
_BUSY, _LOCK = set(), threading.Lock()


def held_pulls(store, tid) -> list:
    "The pull requests among the lines a stranger's hold keeps from the task's agent (origin.hold), as stored rows - [] when none."
    from . import origin, proof
    return [m for i in (origin.hold(store, tid) or {}).get('mids') or () if (m := store.get_message(i)) and proof.is_pull(m)]


def not_toolless(store, tid) -> str:
    "'' when every AI the review's call could run on (its pick and the backups a failover walks) reads with no tools at all, else one that does not."
    from . import agents, brainroute, clis, llm
    r = brainroute.choose(store, JOB, task=tid)
    for p in dict.fromkeys([llm.effective_pick(store, r.pick), *r.chain]):
        if not str(p).startswith('cli:'): continue          # an AI card's call is a plain completion: it is offered no tool to call
        try: prof = json.loads((agents.agent_row(store, p[4:]) or {}).get('Config') or '{}')
        except ValueError: prof = {}
        if (cli := agents.cli_of(prof, p[4:])) not in clis.TOOLLESS: return cli
    return ''


PARTIAL = 'Partial review \u2014 only excerpts checked.'


def material(store, tid, pulls: list, partial=None) -> str:
    "What the review reads: each pull request's head, title, words, CI verdict and diff - the contributor's, fenced; the rest Taskuary's facts."
    from . import batch, terminal
    out = [terminal.FENCE_LINE, f'WHAT YOU CAN DO HERE: {HANDS}', f'HIS ASK: {ASK}']
    # Share the diff budget across the newly held items in this review.
    limit = batch.DIFF_CHARS // max(1, len(pulls))
    for m in pulls:
        link = str(m.get('SourceLink') or '')
        d, sha = batch._diff(store, link)
        # ...and the files it changes, kept on its line: what the hold says it would let an agent touch (origin.risk) - the diff's own headers
        if (names := list(dict.fromkeys(re.findall(r'^diff --git a/(\S+) b/', d, re.M)))): store.note_message_meta(m['MessageId'], pr_files=names)
        ci = batch._ci(store, link, sha) if sha else ''
        cut = len(d) > limit
        body = m.get('BodyText') or ''
        if partial is not None and (cut or len(body) > 4000 or len(ci) > 1000 or not d):
            partial.append(m['MessageId'])
        out += [f"PULL REQUEST {link or m.get('Subject') or ''}", f"TITLE: {terminal.fence(m.get('Subject') or '')}",
                f"DESCRIPTION (its first line is GitHub's, naming the author's role on the repository):\n{terminal.fence(body[:4000])}",
                *([f'CI ON GITHUB (its tests ran there, on this head):\n{terminal.fence(ci[:1000])}'] if ci else []),
                (f"DIFF{f' (the first {limit} of {len(d)} characters)' if cut else ''}:\n{terminal.fence(d[:limit])}" if d
                 else 'DIFF: GitHub did not give it - only the words above were read.')]
    return '\n\n'.join(out)


def _reviewed(store, tid, mark):
    return bool(mark and store._one("SELECT 1 FROM audit WHERE EntityType='task' AND EntityId=? AND Action='stranger_review' "
                                    "AND json_valid(Detail) AND json_extract(Detail, '$.mids')=? AND json_extract(Detail, '$.ok')=1", (tid, mark)))


def unavailable(store, tid, mids):
    """Expose a recorded refusal only for the PRs it actually covered, including older holds."""
    mark = store.get_setting(KEY.format(tid))
    if not mark or not set(str(mark).split(',')).issubset(map(str, mids)): return ''
    # A later successful review on the same task supersedes any earlier refusal.
    if _reviewed(store, tid, mark):
        return ''
    note = store._one("SELECT Body FROM comment WHERE TaskId=? AND Actor='router' AND Body LIKE 'No safety review:%' "
                      "ORDER BY CommentId DESC LIMIT 1", (tid,))
    return (note or {}).get('Body', '')


def review(store, tid) -> bool:
    """Read the stranger's held pull requests on task `tid` with no hands and file what the AI said - once per what is held. True when filed."""
    from . import chatlog, general, llm
    pulls = held_pulls(store, tid)
    if not pulls: return False
    mark = ','.join(str(m['MessageId']) for m in pulls)
    with _LOCK:
        previous = store.get_setting(KEY.format(tid))
        if tid in _BUSY or previous == mark: return False
        _BUSY.add(tid)
    try:
        if (cli := not_toolless(store, tid)):
            store.add_comment(tid, 'router', 'agent', NO_REVIEW.format(cli=cli))
            store.set_setting(KEY.format(tid), mark, 'router')
            for m in pulls: store.note_message_meta(m['MessageId'], review_blocked=cli)
            return False
        # A newly added PR must not cause every earlier diff to be fetched again.
        # A refusal also writes KEY, so only a successful review counts.
        done = set(previous.split(',')) if _reviewed(store, tid, previous) else set()
        fresh = [m for m in pulls if str(m['MessageId']) not in done]
        if not fresh: return False
        brain = llm.build_llm(store, job='coding', task_id=tid)      # no cwd, no cli_tools: the run with every tool off
        if not brain: return False
        turnend.start(store, tid)
        partial = []
        try: said, ok = str(brain(str(store.doc('soul') or ''), material(store, tid, fresh, partial)) or '').strip(), True
        except Exception as e:
            logger.warning(f'task {tid}: the read-only review failed - {e}')
            said, ok = f'{general.FAILED_MARK}The safety review could not run: {" ".join(str(e).split())[:200]}', False
        # ...his Trust while it read started the agent with its hands (its start took this turn over): nothing of the review is filed under it
        if not (now := held_pulls(store, tid)): return False
        if ok and said and partial:
            said = f'{PARTIAL}\n\n{said}'
        store.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, said or f'{general.FAILED_MARK}The safety review came back empty.')
        general.new_run(store, tid, 'router', said=REVIEWED)
        if ok and said: store.set_setting(KEY.format(tid), mark, 'router')        # ...a failure is read again at the next refused start
        store.audit('task', tid, 'stranger_review', 'router', 'agent', {'mids': mark, 'ok': bool(ok and said), 'read': [m['MessageId'] for m in fresh], 'partial': partial})
        again = [m['MessageId'] for m in now] != [m['MessageId'] for m in pulls]   # ...a new commit came in while it read: that one is read too
    except Exception as e:
        logger.warning(f'task {tid}: the read-only review was not filed - {e}'); return False
    finally:
        with _LOCK: _BUSY.discard(tid)
        turnend.unstart(store, tid)
    if again: review(store, tid)
    return True
